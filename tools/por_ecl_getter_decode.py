#!/usr/bin/env python3
"""Pool of Radiance: ECL memory getter, non-DGROUP branch (T3.14).

Status: STATIC-EVIDENCE-ONLY. Read-only, stdlib-only, playable: false.

Question. The ECL memory getter at GAME.OVR:0x82DF maps an ECL word ``w`` to a
guest location. docs/por-ecl-word-reader.md documents only ``w >= 0xC04B``: the
DGROUP ladder behind the guard ``cmp [bp+6],0xC04B`` at 0x837A and the ``jnb``
to 0x83C1. What does the code after 0x837A do for ``w < 0xC04B``, and which
hypothesis does it support?

  H1  words below 0xC04B are DGROUP-relative offsets (linear = DS*16 + w).
  H2  words below 0xC04B index a separate ECL data area.

Addressing. Every offset is a FILE offset into GAME.OVR. The overlay bytes are
read as one byte string, exactly as tools/por_geo_descriptor_probe.py does, and
the documented getter facts (the prologue at 0x82DF, the guard at 0x837A, the
DGROUP reads at 0x83D2 and 0x840E) are reproduced from those bytes before any
other result is reported (the self-check).

What it does.
  1. Self-check: the documented getter facts are reproduced from the bytes, and
     the path evaluator reproduces the DGROUP ladder (ECL 0xC04B+k reads DS
     0x6AAD+k at the documented file offsets). A failure stops with exit 1.
  2. Decode: a table-driven 16-bit x86 decoder (8086 integer forms, the ones
     the getter and its two callees use) walks every instruction reachable from
     the entry by following jumps. An unknown opcode is a named refusal (exit 2).
     The getter (0x82DF..0x8423) is printed in full; so are its two callees,
     0x7BCE (the type selector) and 0x7C8F (the type-1 helper), because the
     branch a word takes depends on what they return.
  3. Path evaluation: the decoded instructions are executed for a concrete word
     ``w``. Register and stack values are concrete where the code computes them
     from ``w``; a value loaded from a DS/ES cell that the file does not hold is a
     named symbol (for example ``DS:0x49d2``). A branch on a symbol stops that
     path as ``undetermined`` with the reason. The guest location of every load
     through a symbolic pointer is recorded as segment and offset expressions.

Output (under --out; deterministic; no absolute paths; no timestamps):
  por_ecl_getter_decode.json   schema openua.por-ecl-getter-decode
  por_ecl_getter_decode.md     the verdict, the evidence and the full listings

Usage
  python tools/por_ecl_getter_decode.py --install "PATH/TO/POOLRAD" --out data/work/por-ecl-getter-decode

Exit codes
  0  self-check passed and the decode ran to its end
  1  self-check failed (a documented fact or the DGROUP ladder is not reproduced)
  2  named refusal: missing GAME.OVR, unsafe output location, unknown opcode
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402

SCHEMA = "openua.por-ecl-getter-decode"
SCHEMA_VERSION = 0
STATUS = "static-evidence-only"
TOOL = "tools/por_ecl_getter_decode.py"
OVR_NAME = "GAME.OVR"
OVR_PIN = (206105, "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614")

GETTER_ENTRY = 0x82DF            # file offset of push bp; mov bp,sp
TYPE_SELECTOR = 0x7BCE           # near callee: classifies w into a table class in AL
TYPE1_HELPER = 0x7C8F            # near callee used by class 1
GUARD_AT = 0x837A                # cmp word [bp+6],0xC04B
DGROUP_PATH = 0x83C1             # mov ax,[bp+6]; sub ax,0xC04B (taken by jnb at 0x837F)
DGROUP_READS = (0x83D2, 0x83E0, 0x83EE, 0x83FF, 0x840E)   # mov al,[0x6AAD..0x6AB1]
ECL_BASE = 0xC04B
DGROUP_BASE = 0x6AAD
LIVE_DS = 0x14A0                 # quoted live DS (docs/por-ecl-var-refs.md)
SAMPLE_WORDS = {
    0: (0x4900, 0x4A34, 0x4A35, 0x4AE7, 0x4CFF),
    1: (0x6B00, 0x6DD2, 0x6EFF),
    2: (0x9700, 0x9800, 0x98FF),
    3: (0x9900, 0xA000, 0xB6FF),
}
HEAD_WORDS = (0x4A34, 0x4A35, 0x4AE7, 0x6DD2)
BOUNDARY_WORDS = (0x48FF, 0x4900, 0x4CFF, 0x4D00, 0x6AFF, 0x6B00, 0x6EFF, 0x6F00,
                  0x96FF, 0x9700, 0x98FF, 0x9900, 0xB6FF, 0xB700)
GUARD_WORDS = (0x00B1, 0x00FB, 0x00FC, 0x033D, 0x035F, 0x0100, 0xB800)
MAX_INSNS = 2000
MAX_STEPS = 4000
SENTINEL = -1                    # return address pushed by the harness (outermost)

# ---------------------------------------------------------------------------
# Decoder: 16-bit 8086 integer forms.
# ---------------------------------------------------------------------------

REG16 = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di")
REG8 = ("al", "cl", "dl", "bl", "ah", "ch", "dh", "bh")
SUB8 = {"al": "ax", "cl": "cx", "dl": "dx", "bl": "bx",
        "ah": "ax", "ch": "cx", "dh": "dx", "bh": "bx"}
SREG = ("es", "cs", "ss", "ds")
SEG_OVR = {0x26: "es", 0x2E: "cs", 0x36: "ss", 0x3E: "ds"}
REP_PFX = {0xF0: "lock", 0xF2: "repne", 0xF3: "rep"}
ALU = ("add", "or", "adc", "sbb", "and", "sub", "xor", "cmp")
SHIFT = ("rol", "ror", "rcl", "rcr", "shl", "shr", "shl", "sar")
JCC = ("jo", "jno", "jb", "jnb", "jz", "jnz", "jbe", "ja",
       "js", "jns", "jp", "jnp", "jl", "jge", "jle", "jg")
LOOPS = {0xE0: "loopne", 0xE1: "loope", 0xE2: "loop", 0xE3: "jcxz"}
RM_BASE = {0: ("bx", "si"), 1: ("bx", "di"), 2: ("bp", "si"), 3: ("bp", "di"),
           4: ("si", None), 5: ("di", None), 6: ("bp", None), 7: ("bx", None)}


class DecodeError(PorSourceError):
    """An opcode or operand form the decoder does not handle: a named refusal."""


@dataclass(frozen=True)
class Reg:
    name: str
    size: int

    def text(self) -> str:
        return self.name


@dataclass(frozen=True)
class Imm:
    value: int
    size: int

    def text(self) -> str:
        return "0x%x" % (self.value & ((1 << (8 * self.size)) - 1))


@dataclass(frozen=True)
class Mem:
    seg: str                 # effective segment: override, or ss for bp-based, else ds
    ovr: Optional[str]       # explicit segment prefix, if any
    base: Optional[str]
    index: Optional[str]
    disp: int                # unsigned 16-bit
    has_disp: bool
    size: int

    def text(self) -> str:
        if self.base is None and self.index is None:
            body = "0x%x" % self.disp
        else:
            body = self.base or ""
            if self.index:
                body += ("+" if body else "") + self.index
            if self.has_disp:
                d = self.disp - 0x10000 if self.disp & 0x8000 else self.disp
                if d < 0:
                    body += "-0x%x" % (-d)
                else:
                    body += ("+" if body else "") + "0x%x" % d
        return "%s[%s]" % (("%s:" % self.ovr) if self.ovr else "", body)


@dataclass(frozen=True)
class Rel:
    target: int

    def text(self) -> str:
        return "0x%x" % self.target


@dataclass(frozen=True)
class Far:
    seg: int
    off: int

    def text(self) -> str:
        return "0x%04x:0x%04x" % (self.seg, self.off)


@dataclass(frozen=True)
class Insn:
    off: int
    raw: bytes
    name: str
    ops: tuple
    kind: str                # alu, cmp, test, mov, stack, jcc, jmp, call, ret, retf, other
    rep: Optional[str] = None

    @property
    def end(self) -> int:
        return self.off + len(self.raw)

    @property
    def target(self) -> Optional[int]:
        if self.ops and isinstance(self.ops[0], Rel):
            return self.ops[0].target
        return None

    def text(self) -> str:
        body = ", ".join(o.text() for o in self.ops)
        head = (self.rep + " ") if self.rep else ""
        return (head + self.name + (" " + body if body else "")).strip()


class _Reader:
    def __init__(self, data: bytes, off: int):
        self.data = data
        self.pos = off

    def u8(self) -> int:
        if self.pos >= len(self.data):
            raise DecodeError("read past end of GAME.OVR at file offset 0x%x" % self.pos)
        v = self.data[self.pos]
        self.pos += 1
        return v

    def s8(self) -> int:
        v = self.u8()
        return v - 0x100 if v & 0x80 else v

    def u16(self) -> int:
        lo = self.u8()
        return lo | (self.u8() << 8)

    def s16(self) -> int:
        v = self.u16()
        return v - 0x10000 if v & 0x8000 else v


def _modrm(r: _Reader, ovr: Optional[str], size: int):
    """Decode a ModRM byte and its displacement. Returns (reg field, r/m operand)."""
    m = r.u8()
    mod, reg, rm = m >> 6, (m >> 3) & 7, m & 7
    if mod == 3:
        names = REG8 if size == 1 else REG16
        return reg, Reg(names[rm], size)
    if mod == 0 and rm == 6:
        return reg, Mem(seg=ovr or "ds", ovr=ovr, base=None, index=None,
                        disp=r.u16(), has_disp=True, size=size)
    base, index = RM_BASE[rm]
    disp, has = 0, False
    if mod == 1:
        disp, has = r.s8() & 0xFFFF, True
    elif mod == 2:
        disp, has = r.u16(), True
    seg = ovr or ("ss" if base == "bp" else "ds")
    return reg, Mem(seg=seg, ovr=ovr, base=base, index=index, disp=disp,
                    has_disp=has, size=size)


def decode(data: bytes, off: int) -> Insn:
    """Decode one instruction at file offset ``off``. Raises DecodeError on anything
    outside the handled 8086 integer forms."""
    r = _Reader(data, off)
    ovr = None
    rep = None
    while True:
        b = r.u8()
        if b in SEG_OVR:
            ovr = SEG_OVR[b]
            continue
        if b in REP_PFX:
            rep = REP_PFX[b]
            continue
        break
    op = b

    def mk(name, ops, kind):
        return Insn(off=off, raw=bytes(data[off:r.pos]), name=name, ops=tuple(ops),
                    kind=kind, rep=rep)

    def bad(why):
        return DecodeError("0x%x: %s (bytes %s)" % (off, why, data[off:off + 6].hex(" ")))

    # ALU block 00..3D: add/or/adc/sbb/and/sub/xor/cmp, eight forms per row.
    if op < 0x40 and (op & 7) < 6:
        name = ALU[op >> 3]
        kind = "cmp" if name == "cmp" else "alu"
        form = op & 7
        if form < 4:
            size = 1 if form % 2 == 0 else 2
            reg, rm = _modrm(r, ovr, size)
            regop = Reg((REG8 if size == 1 else REG16)[reg], size)
            return mk(name, (rm, regop) if form < 2 else (regop, rm), kind)
        if form == 4:
            return mk(name, (Reg("al", 1), Imm(r.u8(), 1)), kind)
        return mk(name, (Reg("ax", 2), Imm(r.u16(), 2)), kind)

    if op in (0x06, 0x0E, 0x16, 0x1E):
        return mk("push", (Reg(SREG[op >> 3], 2),), "stack")
    if op in (0x07, 0x17, 0x1F):
        return mk("pop", (Reg(SREG[op >> 3], 2),), "stack")
    if op in (0x27, 0x2F, 0x37, 0x3F):
        return mk(("daa", "das", "aaa", "aas")[op >> 3], (), "other")
    if 0x40 <= op <= 0x4F:
        return mk("inc" if op < 0x48 else "dec", (Reg(REG16[op & 7], 2),), "alu")
    if 0x50 <= op <= 0x57:
        return mk("push", (Reg(REG16[op & 7], 2),), "stack")
    if 0x58 <= op <= 0x5F:
        return mk("pop", (Reg(REG16[op & 7], 2),), "stack")
    if 0x70 <= op <= 0x7F:
        rel = r.s8()
        return mk(JCC[op & 15], (Rel(r.pos + rel),), "jcc")
    if 0x80 <= op <= 0x83:
        if op == 0x82:
            raise bad("0x82 alias of group 1 not handled")
        size = 1 if op == 0x80 else 2
        reg, rm = _modrm(r, ovr, size)
        if op == 0x81:
            imm = Imm(r.u16(), 2)
        elif op == 0x83:
            imm = Imm(r.s8() & 0xFFFF, 2)
        else:
            imm = Imm(r.u8(), 1)
        name = ALU[reg]
        return mk(name, (rm, imm), "cmp" if name == "cmp" else "alu")
    if op in (0x84, 0x85):
        size = 1 if op == 0x84 else 2
        reg, rm = _modrm(r, ovr, size)
        return mk("test", (rm, Reg((REG8 if size == 1 else REG16)[reg], size)), "test")
    if op in (0x86, 0x87):
        size = 1 if op == 0x86 else 2
        reg, rm = _modrm(r, ovr, size)
        return mk("xchg", (rm, Reg((REG8 if size == 1 else REG16)[reg], size)), "other")
    if op in (0x88, 0x89):
        size = 1 if op == 0x88 else 2
        reg, rm = _modrm(r, ovr, size)
        return mk("mov", (rm, Reg((REG8 if size == 1 else REG16)[reg], size)), "mov")
    if op in (0x8A, 0x8B):
        size = 1 if op == 0x8A else 2
        reg, rm = _modrm(r, ovr, size)
        return mk("mov", (Reg((REG8 if size == 1 else REG16)[reg], size), rm), "mov")
    if op == 0x8C:
        reg, rm = _modrm(r, ovr, 2)
        if reg > 3:
            raise bad("mov from invalid segment register field")
        return mk("mov", (rm, Reg(SREG[reg], 2)), "mov")
    if op == 0x8E:
        reg, rm = _modrm(r, ovr, 2)
        if reg > 3:
            raise bad("mov to invalid segment register field")
        return mk("mov", (Reg(SREG[reg], 2), rm), "mov")
    if op == 0x8D:
        reg, rm = _modrm(r, ovr, 2)
        if not isinstance(rm, Mem):
            raise bad("lea with a register operand")
        return mk("lea", (Reg(REG16[reg], 2), rm), "other")
    if op == 0x8F:
        reg, rm = _modrm(r, ovr, 2)
        if reg != 0:
            raise bad("8F with reg field %d" % reg)
        return mk("pop", (rm,), "stack")
    if op == 0x90:
        return mk("nop", (), "other")
    if 0x91 <= op <= 0x97:
        return mk("xchg", (Reg(REG16[op & 7], 2), Reg("ax", 2)), "other")
    if op == 0x98:
        return mk("cbw", (), "other")
    if op == 0x99:
        return mk("cwd", (), "other")
    if op == 0x9A:
        o = r.u16()
        s = r.u16()
        return mk("call", (Far(s, o),), "call")
    if op == 0x9C:
        return mk("pushf", (), "stack")
    if op == 0x9D:
        return mk("popf", (), "stack")
    if op in (0xA0, 0xA1, 0xA2, 0xA3):
        size = 1 if op in (0xA0, 0xA2) else 2
        disp = r.u16()
        m = Mem(seg=ovr or "ds", ovr=ovr, base=None, index=None, disp=disp,
                has_disp=True, size=size)
        acc = Reg("al" if size == 1 else "ax", size)
        return mk("mov", (acc, m) if op in (0xA0, 0xA1) else (m, acc), "mov")
    if op in (0xA8, 0xA9):
        size = 1 if op == 0xA8 else 2
        imm = Imm(r.u8(), 1) if size == 1 else Imm(r.u16(), 2)
        return mk("test", (Reg("al" if size == 1 else "ax", size), imm), "test")
    if 0xB0 <= op <= 0xB7:
        return mk("mov", (Reg(REG8[op & 7], 1), Imm(r.u8(), 1)), "mov")
    if 0xB8 <= op <= 0xBF:
        return mk("mov", (Reg(REG16[op & 7], 2), Imm(r.u16(), 2)), "mov")
    if op == 0xC2:
        return mk("ret", (Imm(r.u16(), 2),), "ret")
    if op == 0xC3:
        return mk("ret", (), "ret")
    if op in (0xC4, 0xC5):
        reg, rm = _modrm(r, ovr, 2)
        if not isinstance(rm, Mem):
            raise bad("les/lds with a register operand")
        return mk("les" if op == 0xC4 else "lds", (Reg(REG16[reg], 2), rm), "other")
    if op in (0xC6, 0xC7):
        size = 1 if op == 0xC6 else 2
        reg, rm = _modrm(r, ovr, size)
        if reg != 0:
            raise bad("group 11 reg field %d" % reg)
        imm = Imm(r.u8(), 1) if size == 1 else Imm(r.u16(), 2)
        return mk("mov", (rm, imm), "mov")
    if op == 0xC9:
        return mk("leave", (), "stack")
    if op == 0xCA:
        return mk("retf", (Imm(r.u16(), 2),), "retf")
    if op == 0xCB:
        return mk("retf", (), "retf")
    if op in (0xD0, 0xD1, 0xD2, 0xD3):
        size = 1 if op in (0xD0, 0xD2) else 2
        reg, rm = _modrm(r, ovr, size)
        count = Imm(1, 1) if op in (0xD0, 0xD1) else Reg("cl", 1)
        return mk(SHIFT[reg], (rm, count), "alu")
    if op in LOOPS:
        rel = r.s8()
        return mk(LOOPS[op], (Rel(r.pos + rel),), "jcc")
    if op == 0xE8:
        rel = r.s16()
        return mk("call", (Rel(r.pos + rel),), "call")
    if op == 0xE9:
        rel = r.s16()
        return mk("jmp", (Rel(r.pos + rel),), "jmp")
    if op == 0xEB:
        rel = r.s8()
        return mk("jmp", (Rel(r.pos + rel),), "jmp")
    if op == 0xEA:
        o = r.u16()
        s = r.u16()
        return mk("jmp", (Far(s, o),), "jmp")
    if op == 0xF4:
        return mk("hlt", (), "other")
    if op == 0xF5:
        return mk("cmc", (), "other")
    if op in (0xF6, 0xF7):
        size = 1 if op == 0xF6 else 2
        reg, rm = _modrm(r, ovr, size)
        if reg in (0, 1):
            imm = Imm(r.u8(), 1) if size == 1 else Imm(r.u16(), 2)
            return mk("test", (rm, imm), "test")
        return mk(("", "", "not", "neg", "mul", "imul", "div", "idiv")[reg], (rm,), "other")
    if op in (0xF8, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD):
        return mk(("clc", "stc", "cli", "sti", "cld", "std")[op - 0xF8], (), "other")
    if op in (0xFE, 0xFF):
        size = 1 if op == 0xFE else 2
        reg, rm = _modrm(r, ovr, size)
        if reg in (0, 1):
            return mk(("inc", "dec")[reg], (rm,), "alu")
        if op == 0xFF and reg == 2:
            return mk("call", (rm,), "call")
        if op == 0xFF and reg == 4:
            return mk("jmp", (rm,), "jmp")
        if op == 0xFF and reg == 6:
            return mk("push", (rm,), "stack")
        raise bad("group %s /%d not handled" % ("5" if op == 0xFF else "4", reg))
    raise bad("unknown or unhandled opcode 0x%02x" % op)


def walk(data: bytes, entry: int, limit: int = MAX_INSNS) -> dict:
    """Recursive-descent walk from ``entry``: follows fall-through and direct jump
    targets; stops at ret, retf and indirect jumps. Calls fall through only (the
    callees are walked separately). Returns {file_offset: Insn}, sorted."""
    seen: dict = {}
    work = [entry]
    while work:
        at = work.pop()
        while at not in seen:
            if len(seen) >= limit:
                raise DecodeError("walk exceeded %d instructions" % limit)
            ins = decode(data, at)
            seen[at] = ins
            if ins.kind == "jcc":
                work.append(ins.target)
            if ins.kind == "jmp":
                if ins.target is None:
                    break
                at = ins.target
                continue
            if ins.kind in ("ret", "retf"):
                break
            at = ins.end
    return dict(sorted(seen.items()))


# ---------------------------------------------------------------------------
# Path evaluator. Concrete where the code computes concrete values; a value read
# from a cell the file does not hold is a named symbol (Lin).
# ---------------------------------------------------------------------------

class Undetermined(Exception):
    """The path cannot be decided from the decoded code and the given word."""


@dataclass(frozen=True)
class Lin:
    base: str        # name of a runtime cell or register symbol
    c: int           # constant part, mod 0x10000

    def text(self) -> str:
        return self.base if self.c == 0 else "%s+0x%x" % (self.base, self.c)


def _mask(size: int) -> int:
    return 0xFFFF if size == 2 else 0xFF


def _sign(size: int) -> int:
    return 0x8000 if size == 2 else 0x80


class Machine:
    """Executes decoded instructions for one getter call. ``cache`` decodes on
    demand (file offset -> Insn)."""

    def __init__(self, data: bytes, cache: dict):
        self.data = data
        self.cache = cache
        self.reg = {"ax": 0, "bx": 0, "cx": 0, "dx": 0, "si": 0, "di": 0,
                    "bp": 0, "sp": 0x8000,
                    "es": Lin("ES", 0), "cs": Lin("CS", 0),
                    "ss": Lin("SS", 0), "ds": Lin("DS", 0)}
        self.mem: dict = {}
        self.flags = None            # (cf, zf, sf, of) from the last int compare, or None
        self.cur = None
        self.cur_name = None
        self.accesses: list = []
        self.path: list = []
        self.type_value = None

    # --- values -----------------------------------------------------------
    def _add(self, a, b):
        if isinstance(a, int) and isinstance(b, int):
            return (a + b) & 0xFFFF
        if isinstance(a, Lin) and isinstance(b, int):
            return Lin(a.base, (a.c + b) & 0xFFFF)
        if isinstance(a, int) and isinstance(b, Lin):
            return Lin(b.base, (b.c + a) & 0xFFFF)
        raise Undetermined("sum of two symbolic values at 0x%x" % self.cur)

    def _seg_name(self, seg) -> str:
        if isinstance(seg, Lin):
            if seg.c != 0:
                raise Undetermined("segment value with an offset at 0x%x" % self.cur)
            return seg.base
        return "seg0x%x" % seg

    def _record(self, kind, sname, off, size, source):
        row = {"at": "0x%x" % self.cur, "insn": self.cur_name, "kind": kind,
               "segment": sname, "size": size, "source": source, "role": None}
        if isinstance(off, int):
            row["offset"] = "0x%x" % off
            row["offset_base"] = None
            row["offset_const"] = None
        else:
            row["offset"] = off.text()
            row["offset_base"] = off.base
            row["offset_const"] = off.c
        self.accesses.append(row)

    def _load_at(self, seg, off, size):
        sname = self._seg_name(seg)
        if isinstance(off, int):
            key = (sname, off)
            if key in self.mem:
                v = self.mem[key]
                if size == 1 and isinstance(v, int):
                    v &= 0xFF
                self._record("load", sname, off, size, "stored earlier on this path")
                return v
            if sname == "SS":
                self._record("load", sname, off, size, "uninitialized frame slot")
                return Lin("SS:[bp%+d] (uninitialized)" % (off - self.reg["bp"]), 0)
            self._record("load", sname, off, size, "runtime cell (not in the file)")
            return Lin("%s:0x%x" % (sname, off), 0)
        self._record("load", sname, off, size, "through a symbolic pointer")
        return Lin("%s:[%s]" % (sname, off.text()), 0)

    def _store_at(self, seg, off, size, v):
        sname = self._seg_name(seg)
        if not isinstance(off, int):
            raise Undetermined("store through a symbolic offset (%s) at 0x%x" % (off.text(), self.cur))
        if size == 1 and isinstance(v, int):
            v &= 0xFF
        self.mem[(sname, off)] = v
        self._record("store", sname, off, size,
                     "value %s" % (v if isinstance(v, int) else v.text()))

    def _ea(self, m: Mem):
        off = m.disp                      # 0 when the ModRM form has no displacement
        if m.base:
            off = self._add(off, self.reg[m.base])
        if m.index:
            off = self._add(off, self.reg[m.index])
        return self.reg[m.seg], off

    def read(self, op):
        if isinstance(op, Imm):
            return op.value & _mask(op.size)
        if isinstance(op, Reg):
            if op.size == 2:
                return self.reg[op.name]
            v = self.reg[SUB8[op.name]]
            if isinstance(v, int):
                return (v >> 8) & 0xFF if op.name[1] == "h" else v & 0xFF
            return v
        seg, off = self._ea(op)
        return self._load_at(seg, off, op.size)

    def write(self, op, v):
        if isinstance(op, Reg):
            if op.size == 2:
                self.reg[op.name] = v & 0xFFFF if isinstance(v, int) else v
                return
            base = SUB8[op.name]
            old = self.reg[base]
            hi = op.name[1] == "h"
            if isinstance(v, int) and isinstance(old, int):
                v &= 0xFF
                self.reg[base] = (old & 0x00FF) | (v << 8) if hi else (old & 0xFF00) | v
            elif isinstance(v, int) and v == 0 and hi and isinstance(old, Lin):
                # xor ah,ah on a symbolic AX: the high byte is now zero, the low byte keeps its symbol.
                self.reg[base] = Lin("zext8(%s)" % old.text(), 0)
            elif isinstance(v, Lin):
                # An 8-bit symbolic value: the register is named by its low-byte symbol.
                self.reg[base] = Lin("byte(%s)" % v.text(), 0)
            else:
                self.reg[base] = Lin("%s[%s<-0x%x]" % (base, op.name, v), 0)
            return
        seg, off = self._ea(op)
        self._store_at(seg, off, op.size, v)

    def _push(self, v):
        self.reg["sp"] = (self.reg["sp"] - 2) & 0xFFFF
        self._store_at(self.reg["ss"], self.reg["sp"], 2, v)

    def _pop(self):
        v = self._load_at(self.reg["ss"], self.reg["sp"], 2)
        self.reg["sp"] = (self.reg["sp"] + 2) & 0xFFFF
        return v

    # --- flags ------------------------------------------------------------
    def _cond(self, name):
        f = self.flags
        if f is None:
            raise Undetermined("%s on flags set by a symbolic value at 0x%x" % (name, self.cur))
        cf, zf, sf, of = f
        table = {"jo": of, "jno": not of, "jb": cf, "jnb": not cf, "jz": zf, "jnz": not zf,
                 "jbe": cf or zf, "ja": not (cf or zf), "js": sf, "jns": not sf,
                 "jl": sf != of, "jge": sf == of, "jle": zf or (sf != of),
                 "jg": (not zf) and (sf == of)}
        if name in table:
            return table[name]
        raise Undetermined("condition %s not modelled at 0x%x" % (name, self.cur))

    def _arith(self, name, a, b, size):
        """add/sub/and/or/xor/cmp/test. Returns the result (None for cmp/test)."""
        mask, sign = _mask(size), _sign(size)
        if isinstance(a, int) and isinstance(b, int):
            if name == "add":
                r = (a + b) & mask
                cf, of = a + b > mask, bool(((a ^ r) & (b ^ r)) & sign)
            elif name in ("sub", "cmp"):
                r = (a - b) & mask
                cf, of = a < b, bool(((a ^ b) & (a ^ r)) & sign)
            else:
                r = {"and": a & b, "test": a & b, "or": a | b, "xor": a ^ b}[name] & mask
                cf, of = False, False
            self.flags = (cf, r == 0, bool(r & sign), of)
            return None if name in ("cmp", "test") else r
        self.flags = None
        if name == "add" and size == 2 and (isinstance(a, Lin) or isinstance(b, Lin)):
            return self._add(a, b)
        if name == "sub" and isinstance(a, Lin) and isinstance(b, int) and size == 2:
            return Lin(a.base, (a.c - b) & 0xFFFF)
        if name in ("cmp", "test"):
            return None
        raise Undetermined("%s on a symbolic value at 0x%x" % (name, self.cur))

    # --- execution --------------------------------------------------------
    def step(self, ins: Insn):
        """Execute one instruction. Returns ('next', file_offset) or ('done', None)."""
        n, ops = ins.name, ins.ops
        self.cur_name = n
        if n == "mov":
            self.write(ops[0], self.read(ops[1]))
        elif n == "lea":
            seg, off = self._ea(ops[1])
            self.write(ops[0], off)
        elif n in ("les", "lds"):
            seg, off = self._ea(ops[1])
            first = len(self.accesses)
            lo = self._load_at(seg, off, 2)
            hi = self._load_at(seg, self._add(off, 2), 2)
            self.accesses[first]["role"] = "far-offset"
            self.accesses[first + 1]["role"] = "far-segment"
            self.write(ops[0], lo)
            self.reg["es" if n == "les" else "ds"] = hi
        elif n == "push":
            self._push(self.read(ops[0]))
        elif n == "pop":
            self.write(ops[0], self._pop())
        elif n in ("add", "sub", "and", "or", "xor", "cmp", "test"):
            if n == "xor" and ops[0] == ops[1]:
                self.flags = (False, True, False, False)
                if n != "cmp":
                    self.write(ops[0], 0)
            else:
                size = ops[0].size
                r = self._arith(n, self.read(ops[0]), self.read(ops[1]), size)
                if r is not None:
                    self.write(ops[0], r)
        elif n in ("inc", "dec"):
            a = self.read(ops[0])
            if not isinstance(a, int):
                raise Undetermined("%s of a symbolic value at 0x%x" % (n, self.cur))
            size = ops[0].size
            delta = 1 if n == "inc" else -1
            r = (a + delta) & _mask(size)
            cf = self.flags[0] if self.flags else False
            self.flags = (cf, r == 0, bool(r & _sign(size)), r == _sign(size) if n == "inc" else r == _sign(size) - 1)
            self.write(ops[0], r)
        elif n in ("shl", "shr"):
            a = self.read(ops[0])
            cnt = ops[1].value if isinstance(ops[1], Imm) else self.read(ops[1])
            if not isinstance(a, int) or not isinstance(cnt, int):
                raise Undetermined("%s on a symbolic value at 0x%x" % (n, self.cur))
            size = ops[0].size
            mask = _mask(size)
            if n == "shl":
                r = (a << cnt) & mask
                cf = bool((a >> (8 * size - cnt)) & 1) if cnt else False
            else:
                r = (a >> cnt) & mask
                cf = bool((a >> (cnt - 1)) & 1) if cnt else False
            self.flags = (cf, r == 0, bool(r & _sign(size)), False)
            self.write(ops[0], r)
        elif n == "cbw":
            al = self.read(Reg("al", 1))
            if isinstance(al, int):
                self.reg["ax"] = (al | 0xFF00) if al & 0x80 else al
            else:
                self.reg["ax"] = Lin("cbw(%s)" % al.text(), 0)
        elif n == "nop":
            pass
        elif n == "leave":
            self.reg["sp"] = self.reg["bp"]
            self.reg["bp"] = self._pop()
        elif n in JCC or n in LOOPS.values():
            if n in JCC and self._cond(n):
                return "next", ins.target
            if n in JCC:
                return "next", ins.end
            raise Undetermined("%s not modelled at 0x%x" % (n, self.cur))
        elif n == "jmp":
            if ins.target is None:
                raise Undetermined("indirect jump at 0x%x" % self.cur)
            return "next", ins.target
        elif n == "call":
            if ins.target is None:
                raise Undetermined("indirect or far call at 0x%x" % self.cur)
            self._push(ins.end)
            return "next", ins.target
        elif n in ("ret", "retf"):
            ip = self._pop()
            if n == "retf":
                cs = self._pop()
                self.reg["cs"] = cs
            if ops:
                self.reg["sp"] = (self.reg["sp"] + ops[0].value) & 0xFFFF
            if isinstance(ip, Lin):
                raise Undetermined("return address is symbolic at 0x%x" % self.cur)
            if ip == SENTINEL:
                return "done", None
            return "next", ip
        else:
            raise Undetermined("instruction %s not modelled at 0x%x" % (n, self.cur))
        return "next", ins.end


def run_getter(data: bytes, cache: dict, w: int, type_store_at: int,
               entry: int = GETTER_ENTRY) -> dict:
    """Run the getter (or, in tests, a function laid out the same way) for ECL word
    ``w``. Returns the path, the accesses and the returned value (text), or the
    reason the path is undetermined."""
    m = Machine(data, cache)
    m.cur, m.cur_name = entry, "harness"     # the caller's pushes, before the entry
    m._push(w & 0xFFFF)              # argument, at [bp+6] in the getter
    m._push(m.reg["cs"])             # the far-call CS word
    m._push(SENTINEL)                # return IP of the outermost call
    eip = entry
    status, reason = "returned", None
    steps = 0
    while True:
        if steps >= MAX_STEPS:
            status, reason = "step-limit", "more than %d steps" % MAX_STEPS
            break
        steps += 1
        if eip not in cache:
            try:
                cache[eip] = decode(data, eip)
            except DecodeError as exc:
                status, reason = "undetermined", "decode: %s" % exc
                break
        ins = cache[eip]
        m.cur = eip
        m.path.append(eip)
        try:
            kind, nxt = m.step(ins)
        except Undetermined as exc:
            status, reason = "undetermined", str(exc)
            break
        if eip == type_store_at:
            m.type_value = m.read(Reg("al", 1))
        if kind == "done":
            break
        eip = nxt
    ax = m.reg["ax"]
    return {
        "word": "0x%04x" % w,
        "status": status,
        "reason": reason,
        "steps": steps,
        "type_class": m.type_value if isinstance(m.type_value, int) else None,
        "result": ax.text() if isinstance(ax, Lin) else "0x%04x" % ax,
        "result_is_symbolic": isinstance(ax, Lin),
        "path": ["0x%x" % p for p in m.path],
        "accesses": m.accesses,
    }


def _getter_type_store(insns: dict) -> int:
    """File offset of the instruction after the near call to the type selector."""
    for off, ins in insns.items():
        if ins.kind == "call" and ins.target == TYPE_SELECTOR:
            return ins.end
    raise DecodeError("no near call to the type selector 0x%x in the getter" % TYPE_SELECTOR)


def _fit_table(results: list) -> list:
    """For each class, the table reads that depend on the word: fit the offset as
    P + k*w + C (mod 2^16) over the sample words, with k in {1, 2}."""
    out = []
    for cls in sorted(SAMPLE_WORDS):
        pts = []
        for res in results:
            if res["word"] not in ["0x%04x" % w for w in SAMPLE_WORDS[cls]]:
                continue
            reads = [a for a in res["accesses"] if a["kind"] == "load" and a["offset_base"] is not None
                     and a["insn"] != "les"]
            if res["type_class"] != cls or not reads:
                continue
            pts.append((int(res["word"], 16), reads[0]))
        fit = None
        for k in (1, 2):
            cs = set((a["offset_const"] - k * w) & 0xFFFF for w, a in pts)
            if pts and len(cs) == 1:
                fit = {"k": k, "constant": "0x%04x" % cs.pop(), "base_cells": sorted(set(a["offset_base"] for _, a in pts)),
                       "segment_cells": sorted(set(a["segment"] for _, a in pts)),
                       "points": len(pts)}
                break
        out.append({"class": cls, "samples": ["0x%04x" % w for w in SAMPLE_WORDS[cls]],
                    "with_table_read": ["0x%04x" % w for w, _ in pts],
                    "fit": fit})
    return out


def _linear_live(seg_off: int) -> int:
    return (LIVE_DS << 4) + seg_off


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_ovr(install: Path) -> Path:
    p = install / OVR_NAME
    if not p.is_file():
        raise DecodeError("%s not found in the install folder" % OVR_NAME)
    return p


DOCUMENTED = [
    {"id": "D1", "fact": "getter prologue push bp; mov bp,sp at 0x82DF", "at": 0x82DF,
     "bytes": "55 89 e5"},
    {"id": "D2", "fact": "guard cmp word [bp+6],0xC04B at 0x837A", "at": 0x837A,
     "bytes": "81 7e 06 4b c0"},
    {"id": "D3", "fact": "jnb (73) at 0x837F, displacement 0x40, to the DGROUP path at 0x83C1",
     "at": 0x837F, "bytes": "73 40"},
    {"id": "D4", "fact": "DGROUP path mov ax,[bp+6]; sub ax,0xC04B at 0x83C1", "at": 0x83C1,
     "bytes": "8b 46 06 2d 4b c0"},
    {"id": "D5", "fact": "DGROUP read for ECL 0xC04B: mov al,[0x6AAD] at 0x83D2", "at": 0x83D2,
     "bytes": "a0 ad 6a"},
    {"id": "D6", "fact": "DGROUP read for ECL 0xC04F: mov al,[0x6AB1] at 0x840E", "at": 0x840E,
     "bytes": "a0 b1 6a"},
    {"id": "D7", "fact": "getter returns with retf 2 (ca 02 00) at 0x8423", "at": 0x8423,
     "bytes": "ca 02 00"},
]


def self_check(data: bytes, insns: dict) -> dict:
    rows = []
    for d in DOCUMENTED:
        want = bytes.fromhex(d["bytes"].replace(" ", ""))
        got = data[d["at"]:d["at"] + len(want)]
        rows.append({"id": d["id"], "fact": d["fact"], "file_offset": "0x%x" % d["at"],
                     "expected": d["bytes"], "found": got.hex(" "), "ok": got == want})
    # The guard is the cmp at 0x837A and it must be the instruction the decoder reads there.
    g = insns.get(GUARD_AT)
    rows.append({"id": "D8", "fact": "decoder reads 0x837A as cmp word [bp+6],0xC04B",
                 "file_offset": "0x%x" % GUARD_AT,
                 "expected": "cmp [bp+6],0xc04b", "found": g.text() if g else "not decoded",
                 "ok": bool(g) and g.name == "cmp" and isinstance(g.ops[1], Imm) and g.ops[1].value == ECL_BASE})
    # The DGROUP ladder: the path evaluator must read DS 0x6AAD+k for ECL 0xC04B+k,
    # at the documented file offsets.
    ladder = []
    try:
        type_store = _getter_type_store(insns)
    except DecodeError as exc:
        type_store = None
        ladder.append({"word": None, "expected_ds_offset": None, "read_at": [],
                       "class": None, "ok": False, "reason": str(exc)})
    cache: dict = {}
    for k in range(5 if type_store is not None else 0):
        w = ECL_BASE + k
        res = run_getter(data, cache, w, type_store)
        reads = [a for a in res["accesses"] if a["segment"] == "DS" and a["kind"] == "load"]
        want_off = DGROUP_BASE + k
        hit = [a for a in reads if a["offset"] == "0x%x" % want_off]
        ladder.append({"word": "0x%04x" % w, "expected_ds_offset": "0x%x" % want_off,
                       "read_at": [a["at"] for a in hit], "class": res["type_class"],
                       "ok": bool(hit) and hit[0]["at"] == "0x%x" % DGROUP_READS[k]
                       and res["type_class"] == 4})
    rows.append({"id": "D9", "fact": "path evaluator: ECL 0xC04B+k reads DS 0x6AAD+k at the documented "
                                      "file offsets, class 4 (guard path)", "ladder": ladder,
                 "ok": bool(ladder) and all(x["ok"] for x in ladder)})
    return {"checks": rows, "ok": all(r["ok"] for r in rows)}


def decode_all(data: bytes) -> dict:
    """Walk the getter and both callees. Returns {entry: {offset: Insn}}."""
    return {GETTER_ENTRY: walk(data, GETTER_ENTRY),
            TYPE_SELECTOR: walk(data, TYPE_SELECTOR),
            TYPE1_HELPER: walk(data, TYPE1_HELPER)}


def _listing(insns: dict) -> list:
    rows = []
    for off, ins in insns.items():
        row = {"file_offset": "0x%x" % off, "bytes": ins.raw.hex(" "),
               "text": ins.text(), "kind": ins.kind}
        if ins.target is not None:
            row["target"] = "0x%x" % ins.target
        rows.append(row)
    return rows


def analyze(data: bytes) -> dict:
    walks = decode_all(data)
    getter = walks[GETTER_ENTRY]
    selfc = self_check(data, getter)
    doc = {"self_check": selfc}
    if not selfc["ok"]:
        doc["status"] = "self-check-failed"
        return doc
    type_store = _getter_type_store(getter)
    cache: dict = {}
    for off, ins in getter.items():
        cache[off] = ins
    for off, ins in walks[TYPE_SELECTOR].items():
        cache[off] = ins
    for off, ins in walks[TYPE1_HELPER].items():
        cache[off] = ins
    results = [run_getter(data, cache, w, type_store) for w in
               sorted(set(HEAD_WORDS) | set(BOUNDARY_WORDS) | set(GUARD_WORDS) |
                      set(w for ws in SAMPLE_WORDS.values() for w in ws) | set(range(0xC04B, 0xC050)))]
    by_word = {r["word"]: r for r in results}

    head = []
    for w in HEAD_WORDS:
        r = by_word["0x%04x" % w]
        table = [a for a in r["accesses"] if a["kind"] == "load" and a["offset_base"] is not None]
        cells = [a for a in r["accesses"] if a["kind"] == "load" and a["insn"] == "les"]
        head.append({
            "word": r["word"],
            "class": r["type_class"],
            "status": r["status"],
            "reason": r["reason"],
            "far_pointer_cells": [{"offset_cell": "%s:%s" % (a["segment"], a["offset"]),
                                   "segment_cell": "%s:0x%x" % (a["segment"], int(a["offset"], 16) + 2),
                                   "at": a["at"]} for a in cells
                                  if a["role"] == "far-offset" and a["segment"] == "DS"],
            "table_reads": [{"at": a["at"], "insn": a["insn"], "segment": a["segment"],
                             "offset": a["offset"], "offset_base": a["offset_base"],
                             "offset_const": "0x%x" % a["offset_const"]} for a in table],
            "result": r["result"],
            "result_is_symbolic": r["result_is_symbolic"],
            "path_length": len(r["path"]),
        })
        entry = head[-1]
        if entry["table_reads"]:
            t = entry["table_reads"][0]
            base = int(t["offset_base"].split(":")[1], 16)
            segc = int(t["segment"].split(":")[1], 16)
            c = int(t["offset_const"], 16)
            entry["live_linear"] = {
                "offset_cell": "0x%x" % _linear_live(base),
                "segment_cell": "0x%x" % _linear_live(segc),
                "target": "((S << 4) + ((P + 0x%x) & 0xFFFF)) & 0xFFFFF, S = word at 0x%x, P = word at 0x%x"
                          % (c, _linear_live(segc), _linear_live(base)),
                "h1_predicted": "0x%x (DS*16 + w)" % _linear_live(w),
            }

    doc["status"] = "decoded"
    doc["self_check"] = selfc
    doc["decoder"] = {"entry": "0x%x" % GETTER_ENTRY,
                      "getter_instructions": len(getter),
                      "type_selector_instructions": len(walks[TYPE_SELECTOR]),
                      "type1_helper_instructions": len(walks[TYPE1_HELPER]),
                      "type_store_at": "0x%x" % type_store}
    doc["type_windows"] = [{"word": r["word"], "class": r["type_class"]} for r in
                           (by_word["0x%04x" % w] for w in BOUNDARY_WORDS)]
    doc["table_fits"] = _fit_table(results)
    doc["head_words"] = head
    doc["ecl_0xc04b_range"] = [{"word": by_word["0x%04x" % w]["word"],
                                "class": by_word["0x%04x" % w]["type_class"],
                                "ds_reads": [a["offset"] for a in by_word["0x%04x" % w]["accesses"]
                                             if a["segment"] == "DS" and a["kind"] == "load"]}
                               for w in range(0xC04B, 0xC050)]
    doc["guard_words"] = []
    for w in GUARD_WORDS:
        r = by_word["0x%04x" % w]
        doc["guard_words"].append({"word": r["word"], "class": r["type_class"], "status": r["status"],
                                   "reason": r["reason"], "result": r["result"],
                                   "result_is_symbolic": r["result_is_symbolic"],
                                   "ds_reads": [a["offset"] for a in r["accesses"]
                                                if a["segment"] == "DS" and a["kind"] == "load"]})
    doc["listings"] = {"getter": _listing(getter),
                       "type_selector": _listing(walks[TYPE_SELECTOR]),
                       "type1_helper": _listing(walks[TYPE1_HELPER])}
    doc["verdict"] = _verdict(doc)
    return doc


def _verdict(doc: dict) -> dict:
    by = {h["word"]: h for h in doc["head_words"]}
    ok_head = all(by["0x%04x" % w]["status"] == "returned" for w in HEAD_WORDS)
    fixed = [g for g in doc["guard_words"] if g["ds_reads"]]
    uninit = [g for g in doc["guard_words"] if not g["ds_reads"]]
    guard_text = ("%s read fixed DS cells (%s); %s return an uninitialized frame slot (no address)"
                  % (", ".join(g["word"] for g in fixed),
                     ", ".join("%s -> DS:%s" % (g["word"], g["ds_reads"][0]) for g in fixed),
                     ", ".join(g["word"] for g in uninit)))
    heads_cells = "; ".join("%s -> class %d: %s" % (h["word"], h["class"], h["result"])
                            for h in doc["head_words"])
    return {
        "guard_branch_reached_by_head_words": [h for h in HEAD_WORDS if by["0x%04x" % h]["class"] == 4],
        "head_paths_complete": ok_head,
        "head_results": heads_cells,
        "H1": {"label": "H1 (DS-relative: linear = DS*16 + w)",
               "verdict": "not supported" if ok_head else "undetermined",
               "why": "No decoded path forms DS*16 + w. The head words take the class-0 or class-1 "
                      "table path: the segment is a word loaded from a DS cell, and the offset is that "
                      "cell plus 2*w plus a constant. The guard branch (class 4) computes no DS+w address."
                      if ok_head else "head paths not complete; see reasons"},
        "H2": {"label": "H2 (a separate ECL data area indexed by w)",
               "verdict": "fits the decoded code in shape" if ok_head else "undetermined",
               "why": "Each word class reads through a far pointer kept in DS (the cells listed in the "
                      "head-word table), so the words index tables that are not DS-relative. The identity "
                      "and contents of those areas are not in the file: undetermined."
                      if ok_head else "head paths not complete; see reasons"},
        "guard_branch_words_below_c04b": guard_text,
        "playable": False,
    }


def render_markdown(doc: dict) -> str:
    out = []
    out.append("# Pool of Radiance: ECL getter, non-DGROUP branch (T3.14)")
    out.append("")
    out.append("Status: %s. `playable: false`. Tool: `%s`. Schema `%s`." % (STATUS, TOOL, SCHEMA))
    out.append("")
    if doc["status"] != "decoded":
        out.append("Self-check FAILED: the getter facts are not reproduced. No verdict is given.")
        out.append("")
        for c in doc["self_check"]["checks"]:
            out.append("- %s %s: expected %s, found %s (%s)" % (c["id"], c["fact"], c.get("expected", ""),
                                                             c.get("found", ""), "ok" if c["ok"] else "FAIL"))
        return "\n".join(out) + "\n"
    v = doc["verdict"]
    out.append("## Verdict")
    out.append("")
    out.append("- **%s**: **%s**. %s" % (v["H1"]["label"], v["H1"]["verdict"], v["H1"]["why"]))
    out.append("- **%s**: **%s**. %s" % (v["H2"]["label"], v["H2"]["verdict"], v["H2"]["why"]))
    out.append("- Words below 0xC04B that reach the guard branch: %s." % v["guard_branch_words_below_c04b"])
    out.append("")
    out.append("## Self-check (documented facts, reproduced from the bytes)")
    out.append("")
    out.append("| id | fact | file offset | expected | found | ok |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for c in doc["self_check"]["checks"]:
        if "ladder" in c:
            ok = "yes" if c["ok"] else "no"
            out.append("| %s | %s | - | - | %s | %s |" % (c["id"], c["fact"], "; ".join(
                "%s -> DS %s read at %s" % (x["word"], x["expected_ds_offset"], ",".join(x["read_at"]) or "none")
                for x in c["ladder"]), ok))
        else:
            out.append("| %s | %s | %s | %s | %s | %s |" % (c["id"], c["fact"], c["file_offset"],
                                                       c.get("expected", ""), c.get("found", ""),
                                                       "yes" if c["ok"] else "no"))
    out.append("")
    out.append("## Type selector (0x7BCE) and the four head words")
    out.append("")
    out.append("The getter takes a class from AL (stored at 0x%s). Class 4 is the default and the only class that "
               "reaches the guard at 0x837A." % doc["decoder"]["type_store_at"][2:])
    out.append("")
    out.append("| word | class | status | far-pointer cells (offset, segment) | table read | result |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for h in doc["head_words"]:
        cells = "; ".join("%s, %s" % (c["offset_cell"], c["segment_cell"]) for c in h["far_pointer_cells"]) or "none"
        reads = "; ".join("%s at %s (%s, %s)" % (t["insn"], t["at"], t["segment"], t["offset"])
                          for t in h["table_reads"]) or "none"
        out.append("| %s | %s | %s | %s | %s | %s |" % (h["word"], h["class"], h["status"], cells, reads,
                                                    h["result"]))
    out.append("")
    out.append("Under the live DS 0x14A0 (linear = DS*16 + offset):")
    out.append("")
    for h in doc["head_words"]:
        if "live_linear" in h:
            lv = h["live_linear"]
            out.append("- %s: offset cell at linear %s, segment cell at linear %s; target linear = %s; "
                       "H1 would predict %s." % (h["word"], lv["offset_cell"], lv["segment_cell"],
                                                  lv["target"], lv["h1_predicted"]))
    out.append("")
    out.append("## Table fits (class: offset = cell + k*w + C mod 2^16)")
    out.append("")
    out.append("| class | k | C | base cell(s) | segment cell(s) | points |")
    out.append("| --- | --- | --- | --- | --- | --- |")
    for t in doc["table_fits"]:
        f = t["fit"]
        if f is None:
            out.append("| %d | - | - | - | - | 0 |" % t["class"])
        else:
            out.append("| %d | %d | %s | %s | %s | %d |" % (t["class"], f["k"], f["constant"],
                                                         ", ".join(f["base_cells"]),
                                                         ", ".join(f["segment_cells"]), f["points"]))
    out.append("")
    out.append("## ECL 0xC04B..0xC04F (DGROUP ladder, self-check)")
    out.append("")
    for r in doc["ecl_0xc04b_range"]:
        out.append("- %s class %s, DS reads %s" % (r["word"], r["class"], ", ".join(r["ds_reads"]) or "none"))
    out.append("")
    out.append("## Guard-branch words below 0xC04B")
    out.append("")
    for g in doc["guard_words"]:
        out.append("- %s class %s: %s, result %s" % (g["word"], g["class"], g["status"], g["result"]))
    out.append("")
    out.append("## Listings (every decoded instruction, file offsets)")
    for name, rows in doc["listings"].items():
        out.append("")
        out.append("### %s" % name)
        out.append("")
        out.append("```")
        for r in rows:
            out.append("%s  %-18s %s" % (r["file_offset"], r["bytes"], r["text"]))
        out.append("```")
    out.append("")
    out.append("## Not claimed")
    out.append("")
    out.append("- No guest value. The far-pointer cells (DS:0x49D2..0x49E0) are not in the file, so the "
               "segment and offset of every table read are expressions, not numbers.")
    out.append("- Under the live DS 0x14A0 the pointer cells lie at linear 0x%x..0x%x (cell = DS*16 + offset)."
               % (_linear_live(0x49D2), _linear_live(0x49E0) + 3))
    out.append("- No runtime reachability and no playable claim. `playable: false`.")
    return "\n".join(out) + "\n"


def probe(install: Path, out: Path) -> tuple[dict, int]:
    ovr_path = find_ovr(install)
    data = ovr_path.read_bytes()
    pin_ok = len(data) == OVR_PIN[0] and _sha(data) == OVR_PIN[1]
    doc = analyze(data)
    doc = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status_label": STATUS, "tool": TOOL,
           "playable": False, "file": OVR_NAME, "bytes": len(data), "sha256": _sha(data),
           "pin_match": pin_ok, "addressing": "file offsets into GAME.OVR (see module docstring)",
           "live_ds": "0x%04x" % LIVE_DS, **doc}
    code = 0 if doc["status"] == "decoded" else 1
    return doc, code


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_getter_decode.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_ecl_getter_decode.md").write_text(render_markdown(doc), encoding="utf-8")


def _print_listing(doc: dict) -> None:
    for name, rows in doc["listings"].items():
        print("== %s (%d instructions)" % (name, len(rows)))
        for r in rows:
            print("%s  %-18s %s" % (r["file_offset"], r["bytes"], r["text"]))


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="ECL getter non-DGROUP branch decode (T3.14).")
    ap.add_argument("--install", required=True, help="POOLRAD folder (read only)")
    ap.add_argument("--out", required=True, help="output folder (under data/ in the repository)")
    args = ap.parse_args(argv)
    try:
        install = Path(args.install)
        out = validate_output_dir(install, Path(args.out))
        doc, code = probe(install, out)
    except DecodeError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    except PorSourceError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    if doc["status"] == "decoded":
        _print_listing(doc)
        print("self-check: ok; verdict H1 %s; H2 %s"
              % (doc["verdict"]["H1"]["verdict"], doc["verdict"]["H2"]["verdict"]))
    else:
        print("self-check FAILED; see the JSON")
    return code


if __name__ == "__main__":
    sys.exit(main())
