#!/usr/bin/env python3
"""Pool of Radiance 0x80 inline-string codec: static + executed evidence from retail bytes.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, ``playable: false``. The probe
reads the retail GAME.OVR and START.EXE bytes (pinned), locates the code that
turns an ECL ``0x80`` string operand into characters, and EXECUTES that code
with a small 8086 subset interpreter over synthetic payloads. It compares the
result with a reference bit layout. Nothing here is taken from GoldBox sources.

What the retail bytes establish (see docs/por-ecl-codec-static-probe.md):

  * GAME.OVR:0x8626 is a four-state unpacker. It reads one packed byte per
    state from the ECL stream (far pointer at DGROUP:0x49DE, index DGROUP:0x49ED,
    bytes at ES:[index+0x6700]) and emits 6-bit values: state 1 ``b1>>2``,
    state 2 ``((b1&3)<<4)|(b2>>4)``, state 3 ``((b2&0xF)<<2)|(b3>>6)``, state 4
    ``b3&0x3F``. This is the standard MSB-first 6-bit split of 3 bytes into 4 values.
  * A 6-bit value 0 is SKIPPED (``cmp [bp-5],0 / jz``), not used as a terminator.
  * GAME.OVR:0x7BA6 maps a value to a character: ``v+0x40`` for ``v <= 0x1F``,
    otherwise ``v`` unchanged. It is arithmetic, not a lookup table.
  * The loop bound is the caller's byte count ``[bp+8]``: the unpacker consumes
    exactly that many stream bytes (one ``inc [0x49ED]`` per byte read).

The byte count is read from the DGROUP column at ``[di+0x7085]``. Its writer is
GAME.OVR:0x07526, found by the cross-reference search in
``tools/por_ecl_length_xref.py`` (see docs/por-ecl-length-xref.md): the count is the
stream byte after the 0x80 operand's high byte. What it does NOT establish: that the
ECL walk reaches the parser at run time (its caller is a far call), and the census
framing. Overlay far calls that append output are not emulated. See
``not_established`` in the JSON.

Usage
  python3 tools/por_ecl_codec_static.py --install "PATH/TO/POOLRAD" \\
      -o data/work/por-ecl-codec-static/retail [--vectors 2000] [--seed 1]

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_codec_static.json          schema openua.por-ecl-codec-static, playable: false
  por_ecl_codec_static_report.md     human-readable summary of the same

Exit codes: 0 every check passed; 1 outputs written but a check failed (listed in
the JSON); 2 named refusal (missing or unpinned install file, unsafe output).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_loadpieces_handler as handler  # noqa: E402

SCHEMA = "openua.por-ecl-codec-static"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_ecl_codec_static.py"
OVR_NAME = "GAME.OVR"
EXE_NAME = "START.EXE"
PINNED = {
    OVR_NAME: (206105, "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614"),
    EXE_NAME: (65231, "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd"),
}

# File offsets (GAME.OVR unless noted). Code addresses are overlay file offsets.
OPERAND_PARSER = 0x74D3          # far-return operand dispatcher (retf 2)
ARM_CMP_80 = 0x7569              # cmp al,0x80 ; jnz 0x75a6
ARM_CALL_SITE = 0x758E           # push cs ; call 0x8626 (near call, push-cs form)
UNPACK = 0x8626                  # four-state 6-bit unpacker
UNPACK_LOOP_TEST = 0x8645        # mov al,[bp-1] ; cmp al,[bp+8] ; jb
STREAM_READ = 0x8656             # inc [0x49ed] ... les/add/es:[di+0x6700]
ZERO_SKIP = 0x8701               # cmp [bp-5],0 ; jz 0x875c   (value 0 is skipped)
EMIT_V_LOOP = 0x8707             # mov al,[bp-5] before the char call
EMIT_RET_LOOP = 0x870F           # mov [bp-7],al after the char call
LOOP_JMP = 0x875C                # jmp 0x8645
FLUSH_TEST = 0x875F              # cmp [bp-6],4 ; jnz end
FLUSH_V = 0x8773                 # mov al,[bp-5] before the char call (flush)
FLUSH_RET = 0x877B               # mov [bp-7],al after the char call (flush)
UNPACK_END = 0x87C8              # epilogue target of every no-emit exit
CHAR_MAP = 0x7BA6                # v<=0x1f -> v+0x40, else v (retf 2)
CHAR_MAP_ADD = 0x7BBF            # add ax,0x40
COLUMN_LEN = 0x7085              # DGROUP column read into [bp-6] (count source)
COLUMN_TYPE = 0x7005             # DGROUP column compared to 0x80 at 0x7569
COLUMN_AUX = 0x7045
STREAM_PTR = 0x49ED
STREAM_FAR = 0x49DE
STREAM_DISP = 0x6700

# Emulation layout. Real DS/ES values never affect the result: every memory
# operand is segment-relative and the test writes its own bytes into the frame.
SEG_DS = 0x1000
SEG_SS = 0x2000
SEG_CS = 0x3000
SEG_STREAM = 0x3800
STREAM_OFF = 0x0100
RET_IP = 0x7592                  # return address of the caller's near call
STACK_TOP = 0xF000
MAX_STEPS = 100000

AX, CX, DX, BX, SP, BP, SI, DI = range(8)
SEG_PREFIX = {0x26: "es", 0x2E: "cs", 0x36: "ss", 0x3E: "ds"}


class Fault(Exception):
    """Unsupported instruction or path. The probe reports it; it never guesses."""


def _s8(b: int) -> int:
    return b - 256 if b & 0x80 else b


class Cpu:
    """Interpreter for the 8086 subset used by the unpacker and the char map.

    Code is fetched from the file bytes at ``ip`` (file-offset space, as the
    existing PoR probes assume for near branches). Memory is a flat 1 MiB
    bytearray addressed as (segment << 4) + offset with 16-bit offset wrap.
    """

    def __init__(self, code: bytes):
        self.code = code
        self.mem = bytearray(1 << 20)
        self.r = [0] * 8
        self.seg = {"es": 0, "cs": SEG_CS, "ss": SEG_SS, "ds": SEG_DS}
        self.cf = self.zf = self.sf = self.of = 0
        self.ip = 0
        self.iend: Optional[int] = None
        self.override: Optional[str] = None
        self.length_mismatch: list[dict] = []
        self.executed: set[int] = set()

    # memory -----------------------------------------------------------
    @staticmethod
    def _lin(seg: int, off: int) -> int:
        return ((seg << 4) + (off & 0xFFFF)) & 0xFFFFF

    def rd8(self, seg: int, off: int) -> int:
        return self.mem[self._lin(seg, off)]

    def wr8(self, seg: int, off: int, v: int) -> None:
        self.mem[self._lin(seg, off)] = v & 0xFF

    def rd16(self, seg: int, off: int) -> int:
        return self.rd8(seg, off) | (self.rd8(seg, off + 1) << 8)

    def wr16(self, seg: int, off: int, v: int) -> None:
        self.wr8(seg, off, v)
        self.wr8(seg, off + 1, (v >> 8) & 0xFF)

    def push(self, v: int) -> None:
        self.r[SP] = (self.r[SP] - 2) & 0xFFFF
        self.wr16(self.seg["ss"], self.r[SP], v)

    def pop(self) -> int:
        v = self.rd16(self.seg["ss"], self.r[SP])
        self.r[SP] = (self.r[SP] + 2) & 0xFFFF
        return v

    # fetch ------------------------------------------------------------
    def fb(self) -> int:
        if self.ip >= len(self.code):
            raise Fault("fetch past end of file at 0x%05x" % self.ip)
        b = self.code[self.ip]
        self.ip += 1
        return b

    def fw(self) -> int:
        lo = self.fb()
        return lo | (self.fb() << 8)

    # registers --------------------------------------------------------
    def get8(self, i: int) -> int:
        return (self.r[i] & 0xFF) if i < 4 else ((self.r[i - 4] >> 8) & 0xFF)

    def set8(self, i: int, v: int) -> None:
        v &= 0xFF
        if i < 4:
            self.r[i] = (self.r[i] & 0xFF00) | v
        else:
            self.r[i - 4] = (self.r[i - 4] & 0x00FF) | (v << 8)

    def modrm(self):
        """Return (mod, reg, rm, ea); ea is (seg, off) or None for a register operand."""
        m = self.fb()
        mod, reg, rm = m >> 6, (m >> 3) & 7, m & 7
        if mod == 3:
            return mod, reg, rm, None
        r = self.r
        seg_default = self.seg["ds"]
        if rm == 0:
            ea = r[BX] + r[SI]
        elif rm == 1:
            ea = r[BX] + r[DI]
        elif rm == 2:
            ea = r[BP] + r[SI]
            seg_default = self.seg["ss"]
        elif rm == 3:
            ea = r[BP] + r[DI]
            seg_default = self.seg["ss"]
        elif rm == 4:
            ea = r[SI]
        elif rm == 5:
            ea = r[DI]
        elif rm == 6:
            if mod == 0:
                ea = self.fw()
            else:
                ea = r[BP]
                seg_default = self.seg["ss"]
        else:
            ea = r[BX]
        if mod == 1:
            ea += _s8(self.fb())
        elif mod == 2:
            ea += self.fw()
        ea &= 0xFFFF
        seg = self.seg[self.override] if self.override else seg_default
        return mod, reg, rm, (seg, ea)

    def get_rm8(self, m) -> int:
        return self.get8(m[2]) if m[3] is None else self.rd8(*m[3])

    def get_rm16(self, m) -> int:
        return self.r[m[2]] if m[3] is None else self.rd16(*m[3])

    def set_rm8(self, m, v: int) -> None:
        if m[3] is None:
            self.set8(m[2], v)
        else:
            self.wr8(m[3][0], m[3][1], v)

    def set_rm16(self, m, v: int) -> None:
        if m[3] is None:
            self.r[m[2]] = v & 0xFFFF
        else:
            self.wr16(m[3][0], m[3][1], v)

    # flags ------------------------------------------------------------
    def _logic(self, res: int, bits: int) -> int:
        mask = (1 << bits) - 1
        res &= mask
        self.cf = self.of = 0
        self.zf = int(res == 0)
        self.sf = (res >> (bits - 1)) & 1
        return res

    def _sub(self, a: int, b: int, bits: int) -> int:
        mask = (1 << bits) - 1
        a &= mask
        b &= mask
        res = (a - b) & mask
        self.cf = int(a < b)
        self.of = (((a ^ b) & (a ^ res)) >> (bits - 1)) & 1
        self.zf = int(res == 0)
        self.sf = (res >> (bits - 1)) & 1
        return res

    def _add(self, a: int, b: int, bits: int) -> int:
        mask = (1 << bits) - 1
        a &= mask
        b &= mask
        full = a + b
        res = full & mask
        self.cf = (full >> bits) & 1
        self.of = ((~(a ^ b) & (a ^ res)) >> (bits - 1)) & 1
        self.zf = int(res == 0)
        self.sf = (res >> (bits - 1)) & 1
        return res

    def alu(self, k: int, a: int, b: int, bits: int) -> Optional[int]:
        """k: 0 add, 1 or, 4 and, 5 sub, 6 xor, 7 cmp (no write). Others fault."""
        if k == 0:
            return self._add(a, b, bits)
        if k == 1:
            return self._logic(a | b, bits)
        if k == 4:
            return self._logic(a & b, bits)
        if k == 5:
            return self._sub(a, b, bits)
        if k == 6:
            return self._logic(a ^ b, bits)
        if k == 7:
            self._sub(a, b, bits)
            return None
        raise Fault("unsupported ALU group %d" % k)

    def shift(self, kind: int, v: int, count: int, bits: int) -> int:
        mask = (1 << bits) - 1
        v &= mask
        count &= 0x1F
        if count == 0:
            return v
        if kind == 4:                       # shl
            res = (v << count) & mask
            self.cf = (v >> (bits - count)) & 1 if count <= bits else 0
        elif kind == 5:                     # shr
            res = v >> count
            self.cf = (v >> (count - 1)) & 1
        else:
            raise Fault("unsupported shift group %d" % kind)
        self.zf = int(res == 0)
        self.sf = (res >> (bits - 1)) & 1
        self.of = 0
        return res

    def cond(self, cc: int) -> int:
        cf, zf, sf, of = self.cf, self.zf, self.sf, self.of
        table = {
            0x0: of, 0x1: 1 - of, 0x2: cf, 0x3: 1 - cf, 0x4: zf, 0x5: 1 - zf,
            0x6: cf | zf, 0x7: (1 - cf) & (1 - zf), 0x8: sf, 0x9: 1 - sf,
            0xC: sf ^ of, 0xD: 1 - (sf ^ of), 0xE: zf | (sf ^ of),
            0xF: (1 - zf) & (1 - (sf ^ of)),
        }
        if cc not in table:
            raise Fault("unsupported condition code %x" % cc)
        return table[cc]

    # execution --------------------------------------------------------
    def step(self) -> None:
        start = self.ip
        self.override = None
        self.iend = None
        self.executed.add(start)
        op = self.fb()
        while op in SEG_PREFIX:
            self.override = SEG_PREFIX[op]
            op = self.fb()
        self._exec(op, start)
        length = (self.iend if self.iend is not None else self.ip) - start
        try:
            ref_len = handler.decode(self.code, start).length
        except handler.DecodeError:
            ref_len = None
        if ref_len is not None and ref_len != length:
            self.length_mismatch.append({"at": start, "emulated": length, "decoder": ref_len})

    def _exec(self, op: int, start: int) -> None:
        r = self.r
        if op < 0x40 and (op & 7) <= 5:
            k, form = op >> 3, op & 7
            if form == 0:
                m = self.modrm()
                res = self.alu(k, self.get_rm8(m), self.get8(m[1]), 8)
                if res is not None:
                    self.set_rm8(m, res)
            elif form == 1:
                m = self.modrm()
                res = self.alu(k, self.get_rm16(m), r[m[1]], 16)
                if res is not None:
                    self.set_rm16(m, res)
            elif form == 2:
                m = self.modrm()
                res = self.alu(k, self.get8(m[1]), self.get_rm8(m), 8)
                if res is not None:
                    self.set8(m[1], res)
            elif form == 3:
                m = self.modrm()
                res = self.alu(k, r[m[1]], self.get_rm16(m), 16)
                if res is not None:
                    r[m[1]] = res
            elif form == 4:
                res = self.alu(k, self.get8(AX), self.fb(), 8)
                if res is not None:
                    self.set8(AX, res)
            else:
                res = self.alu(k, r[AX], self.fw(), 16)
                if res is not None:
                    r[AX] = res
            return
        if 0x40 <= op <= 0x4F:                       # inc/dec r16 (CF kept)
            i = op & 7
            a = r[i]
            res = (a + 1 if op < 0x48 else a - 1) & 0xFFFF
            self.of = int(a == (0x7FFF if op < 0x48 else 0x8000))
            self.zf = int(res == 0)
            self.sf = res >> 15
            r[i] = res
            return
        if 0x50 <= op <= 0x57:
            self.push(r[op & 7])
            return
        if 0x58 <= op <= 0x5F:
            r[op & 7] = self.pop()
            return
        if op == 0x0E:
            self.push(self.seg["cs"])
            return
        if op == 0x16:
            self.push(self.seg["ss"])
            return
        if op == 0x1E:
            self.push(self.seg["ds"])
            return
        if 0x70 <= op <= 0x7F:
            d = _s8(self.fb())
            self.iend = self.ip
            if self.cond(op & 0xF):
                self.ip = (self.ip + d) & 0xFFFF
            return
        if op == 0x80:
            m = self.modrm()
            res = self.alu(m[1], self.get_rm8(m), self.fb(), 8)
            if res is not None:
                self.set_rm8(m, res)
            return
        if op == 0x81:
            m = self.modrm()
            res = self.alu(m[1], self.get_rm16(m), self.fw(), 16)
            if res is not None:
                self.set_rm16(m, res)
            return
        if op == 0x83:
            m = self.modrm()
            imm = _s8(self.fb()) & 0xFFFF
            res = self.alu(m[1], self.get_rm16(m), imm, 16)
            if res is not None:
                self.set_rm16(m, res)
            return
        if op == 0x88:
            m = self.modrm()
            self.set_rm8(m, self.get8(m[1]))
            return
        if op == 0x89:
            m = self.modrm()
            self.set_rm16(m, r[m[1]])
            return
        if op == 0x8A:
            m = self.modrm()
            self.set8(m[1], self.get_rm8(m))
            return
        if op == 0x8B:
            m = self.modrm()
            r[m[1]] = self.get_rm16(m)
            return
        if op == 0x8D:
            m = self.modrm()
            if m[3] is None:
                raise Fault("lea with register operand at 0x%05x" % start)
            r[m[1]] = m[3][1]
            return
        if op == 0x98:                                # cbw
            al = r[AX] & 0xFF
            r[AX] = (al - 256 if al & 0x80 else al) & 0xFFFF
            return
        if op in (0xA0, 0xA1, 0xA2, 0xA3):            # mov with moffs16
            off = self.fw()
            seg = self.seg[self.override] if self.override else self.seg["ds"]
            if op == 0xA0:
                self.set8(AX, self.rd8(seg, off))
            elif op == 0xA1:
                r[AX] = self.rd16(seg, off)
            elif op == 0xA2:
                self.wr8(seg, off, self.get8(AX))
            else:
                self.wr16(seg, off, r[AX])
            return
        if 0xB0 <= op <= 0xB7:
            self.set8(op - 0xB0, self.fb())
            return
        if 0xB8 <= op <= 0xBF:
            r[op - 0xB8] = self.fw()
            return
        if op == 0xC3:                                # ret (near)
            self.iend = self.ip
            self.ip = self.pop()
            return
        if op in (0xCA, 0xCB):                        # retf [imm16]
            imm = self.fw() if op == 0xCA else 0
            self.iend = self.ip
            self.ip = self.pop()
            self.pop()                                # CS (value is not used for fetch)
            r[SP] = (r[SP] + imm) & 0xFFFF
            return
        if op == 0xC4:                                # les r16, m16:16
            m = self.modrm()
            if m[3] is None:
                raise Fault("les with register operand at 0x%05x" % start)
            seg, off = m[3]
            r[m[1]] = self.rd16(seg, off)
            self.seg["es"] = self.rd16(seg, off + 2)
            return
        if op == 0xC6:
            m = self.modrm()
            self.set_rm8(m, self.fb())
            return
        if op == 0xC7:
            m = self.modrm()
            self.set_rm16(m, self.fw())
            return
        if op in (0xD0, 0xD1, 0xD2, 0xD3):            # shifts by 1 or by CL
            m = self.modrm()
            bits = 8 if op in (0xD0, 0xD2) else 16
            count = 1 if op in (0xD0, 0xD1) else (r[CX] & 0xFF)
            if bits == 8:
                res = self.shift(m[1], self.get_rm8(m), count, 8)
                self.set_rm8(m, res)
            else:
                res = self.shift(m[1], self.get_rm16(m), count, 16)
                self.set_rm16(m, res)
            return
        if op == 0xE8:                                # call near rel16
            rel = self.fw()
            self.iend = self.ip
            self.push(self.ip)
            self.ip = (self.ip + rel) & 0xFFFF
            return
        if op == 0xE9:                                # jmp near rel16
            rel = self.fw()
            self.iend = self.ip
            self.ip = (self.ip + rel) & 0xFFFF
            return
        if op == 0xEB:                                # jmp short
            d = _s8(self.fb())
            self.iend = self.ip
            self.ip = (self.ip + d) & 0xFFFF
            return
        if op == 0xFE:                                # inc/dec r/m8
            m = self.modrm()
            a = self.get_rm8(m)
            if m[1] not in (0, 1):
                raise Fault("unsupported 0xFE /%d at 0x%05x" % (m[1], start))
            res = (a + 1 if m[1] == 0 else a - 1) & 0xFF
            self.zf = int(res == 0)
            self.sf = res >> 7
            self.set_rm8(m, res)
            return
        if op == 0xFF:                                # inc/dec r/m16
            m = self.modrm()
            if m[1] not in (0, 1):
                raise Fault("unsupported 0xFF /%d at 0x%05x" % (m[1], start))
            a = self.get_rm16(m)
            res = (a + 1 if m[1] == 0 else a - 1) & 0xFFFF
            self.zf = int(res == 0)
            self.sf = res >> 15
            self.set_rm16(m, res)
            return
        if op == 0x9A:
            raise Fault("far call reached at 0x%05x (overlay stub, not emulated)" % start)
        raise Fault("unsupported opcode 0x%02x at 0x%05x" % (op, start))


# --------------------------------------------------------------------------
# Executed harness: run the retail unpacker on one payload
# --------------------------------------------------------------------------

def run_unpack(code: bytes, payload: bytes, dest: int = 0) -> dict:
    """Execute GAME.OVR:0x8626 on ``payload`` and return what it emitted.

    The caller is emulated only as far as its pushes: count (``[bp+8]``), dest
    (``[bp+6]``), push cs, near call. Hooks record each emitted 6-bit value and
    the character the retail char map returns for it. The overlay far calls that
    append to the output buffer are skipped (see docs limitations).
    """
    cpu = Cpu(code)
    cpu.r[SP] = STACK_TOP
    cpu.seg["es"] = 0
    cpu.wr16(SEG_DS, STREAM_PTR, 0xFFFF)          # pre-incremented: first read at index 0
    cpu.wr16(SEG_DS, STREAM_FAR, STREAM_OFF)
    cpu.wr16(SEG_DS, STREAM_FAR + 2, SEG_STREAM)
    for i, b in enumerate(payload):
        cpu.wr8(SEG_STREAM, STREAM_OFF + STREAM_DISP + i, b)
    cpu.push(len(payload))                        # caller pushes [bp-6] first (-> [bp+8])
    cpu.push(dest)                                # then [bp-2] (-> [bp+6])
    cpu.push(SEG_CS)                              # push cs ; call near
    cpu.push(RET_IP)
    cpu.ip = UNPACK
    values: list[int] = []
    chars: list[int] = []
    bp = None
    steps = 0
    while cpu.ip != UNPACK_END:
        steps += 1
        if steps > MAX_STEPS:
            raise Fault("step limit reached")
        if cpu.ip == EMIT_V_LOOP:
            values.append(cpu.rd8(SEG_SS, cpu.r[BP] - 5))
        elif cpu.ip == EMIT_RET_LOOP:
            cpu.executed.add(EMIT_RET_LOOP)
            chars.append(cpu.get8(AX))
            cpu.ip = LOOP_JMP
            continue
        elif cpu.ip == FLUSH_V:
            values.append(cpu.rd8(SEG_SS, cpu.r[BP] - 5))
        elif cpu.ip == FLUSH_RET:
            cpu.executed.add(FLUSH_RET)
            chars.append(cpu.get8(AX))
            break
        cpu.step()
    cpu.executed.add(UNPACK_END)
    consumed = (cpu.rd16(SEG_DS, STREAM_PTR) + 1) & 0xFFFF
    return {
        "values": values,
        "chars": chars,
        "consumed": consumed,
        "steps": steps,
        "length_mismatch": cpu.length_mismatch,
        "executed": sorted(cpu.executed),
    }


# --------------------------------------------------------------------------
# Reference model (pure bit layout; not taken from any retail routine)
# --------------------------------------------------------------------------

def ref_values(payload: bytes) -> list[int]:
    """Packed 6-bit values, MSB-first, floor(8*len/6) of them."""
    total = 8 * len(payload)
    big = int.from_bytes(payload, "big")
    return [(big >> (total - 6 * (k + 1))) & 0x3F for k in range(total // 6)]


def char_of(v: int) -> int:
    """Retail char map (GAME.OVR:0x7BA6): v+0x40 for v <= 0x1F, else v."""
    return v + 0x40 if v <= 0x1F else v


def expected_skip_zero(payload: bytes) -> tuple[list[int], list[int]]:
    vals = [v for v in ref_values(payload) if v != 0]
    return vals, [char_of(v) for v in vals]


def terminator_reading(payload: bytes) -> list[int]:
    """GoldBox 'stop at first zero' reading, for contrast only."""
    vals = ref_values(payload)
    cut = vals.index(0) if 0 in vals else len(vals)
    return vals[:cut]


EDGE_VECTORS = [
    b"",
    b"\x00\x00\x00",
    b"\xff\xff\xff",
    b"\x01",
    b"\x04\x00",
    b"\x04\x00\x00\x04\x00\x00",           # zero mid-stream: skip (PoR) vs stop (terminator)
    b"\x01\x02\x03",
    b"\x80\x40\x20\x10\x08\x04",
    b"\x3f\x7f\xff\x00\x41\x42",
]


def make_vectors(n: int, seed: int) -> list[bytes]:
    rng = random.Random(seed)
    out = list(EDGE_VECTORS)
    for _ in range(n):
        ln = rng.randint(0, 12)
        out.append(bytes(0 if rng.random() < 0.2 else rng.randrange(256) for _ in range(ln)))
    return out


def mutate(code: bytes, off: int, old: bytes, new: bytes) -> bytes:
    if code[off:off + len(old)] != old:
        raise PorSourceError("mutation site 0x%05x does not hold the expected bytes" % off)
    return code[:off] + new + code[off + len(new):]


# (name, offset, old, new, what it changes)
MUTATIONS = [
    ("state1-shift-count", 0x8680, b"\xb9\x02\x00", b"\xb9\x03\x00",
     "state-1 shr count 2 -> 3"),
    ("zero-skip-inverted", 0x8705, b"\x74\x55", b"\x75\x55",
     "jz -> jnz on the zero test"),
    ("char-map-threshold", 0x7BAC, b"\x80\x7e\x06\x1f", b"\x80\x7e\x06\x3f",
     "char map threshold 0x1f -> 0x3f"),
    ("state4-mask", 0x86ED, b"\x24\x3f", b"\x24\x1f",
     "state-4 and 0x3f -> 0x1f"),
]


def _mut_detected(code: bytes, vectors: list[bytes]) -> int:
    """Number of vectors on which the mutated code disagrees with the reference."""
    bad = 0
    for v in vectors:
        try:
            got = run_unpack(code, v)
        except Fault:
            bad += 1
            continue
        _, want_chars = expected_skip_zero(v)
        if got["chars"] != want_chars:
            bad += 1
    return bad


# --------------------------------------------------------------------------
# Static byte checks (exact file offsets and bytes)
# --------------------------------------------------------------------------

STATIC_FACTS = [
    ("operand-parser-prologue", OPERAND_PARSER, b"\x55\x89\xe5"),
    ("arm-cmp-0x80", ARM_CMP_80, b"\x3c\x80\x75\x39"),
    ("arm-push-cs-call-unpack", ARM_CALL_SITE, b"\x0e\xe8\x94\x10"),
    ("unpack-prologue", UNPACK, b"\x55\x89\xe5\x81\xec\x08\x02"),
    ("loop-bound-test", UNPACK_LOOP_TEST, b"\x8a\x46\xff\x3a\x46\x08\x72\x03"),
    ("stream-index-inc", STREAM_READ, b"\xff\x06\xed\x49"),
    ("stream-far-read", 0x8660, b"\xa1\xed\x49\xc4\x3e\xde\x49\x03\xf8\x26\x8a\x85\x00\x67"),
    ("zero-skip-test", ZERO_SKIP, b"\x80\x7e\xfb\x00\x74\x55"),
    ("state1-shr2", 0x8680, b"\xb9\x02\x00\xd3\xe8"),
    ("state2-shl6", 0x869F, b"\xb9\x06\x00\xd3\xe0"),
    ("state2-shr2-after", 0x86AE, b"\xb9\x02\x00\xd3\xe8"),
    ("state3-shr4", 0x86C1, b"\xb9\x04\x00\xd3\xe8"),
    ("state3-shl4", 0x86CD, b"\xb9\x04\x00\xd3\xe0"),
    ("state3-shr2-after", 0x86DC, b"\xb9\x02\x00\xd3\xe8"),
    ("state4-mask", 0x86ED, b"\x24\x3f"),
    ("flush-test", FLUSH_TEST, b"\x80\x7e\xfa\x04\x75\x63"),
    ("flush-mask", 0x8768, b"\x24\x3f"),
    ("char-map-prologue", CHAR_MAP, b"\x55\x89\xe5\x83\xec\x02\x80\x7e\x06\x1f\x76\x08"),
    ("char-map-add-0x40", CHAR_MAP_ADD, b"\x05\x40\x00"),
]


def static_checks(ovr: bytes) -> list[dict]:
    rows = []
    for name, off, want in STATIC_FACTS:
        got = ovr[off:off + len(want)]
        rows.append({"name": name, "offset": off, "bytes": want.hex(" "),
                     "ok": got == want})
    return rows


def column_refs(data: bytes, disp: int) -> dict:
    """Direct DGROUP accesses to [di+disp] by byte/word store, load and immediate store.

    Byte-pattern search only: it does not decode boundaries or address other registers.
    """
    lo = disp & 0xFF
    hi = disp >> 8
    pats = {
        "store8": bytes([0x88, 0x85, lo, hi]),
        "store16": bytes([0x89, 0x85, lo, hi]),
        "load8": bytes([0x8A, 0x85, lo, hi]),
        "load16": bytes([0x8B, 0x85, lo, hi]),
        "imm8": bytes([0xC6, 0x85, lo, hi]),
    }
    out = {}
    for k, p in pats.items():
        hits = []
        i = data.find(p)
        while i >= 0:
            hits.append(i)
            i = data.find(p, i + 1)
        out[k] = hits
    return out


def column_survey(ovr: bytes, exe: bytes) -> dict:
    res = {}
    for name, disp in (("len-column", COLUMN_LEN), ("type-column", COLUMN_TYPE),
                       ("aux-column", COLUMN_AUX)):
        res[name] = {"disp": disp,
                     "GAME.OVR": column_refs(ovr, disp),
                     "START.EXE": column_refs(exe, disp)}
    return res


# --------------------------------------------------------------------------
# Probe
# --------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_file(install: Path, name: str) -> Path:
    for cand in (install / name, install / "POOLRAD" / name):
        if cand.is_file():
            return cand
    raise PorSourceError("%s not found in the install folder (or its POOLRAD subfolder)" % name)


def read_pinned(install: Path, name: str) -> bytes:
    p = find_file(install, name)
    data = p.read_bytes()
    size, digest = PINNED[name]
    if len(data) != size or _sha(data) != digest:
        raise PorSourceError("%s does not match its pinned size and SHA-256" % name)
    return data


def analyze(ovr: bytes, exe: bytes, vectors: list[bytes]) -> dict:
    static = static_checks(ovr)
    callers = handler.near_call_candidates(ovr, UNPACK)
    char_callers = handler.near_call_candidates(ovr, CHAR_MAP)
    code_hits = {"unpack_near_calls": callers, "charmap_near_calls": char_callers}

    runs = []
    failures: list[dict] = []
    por_vs_term_diff = 0
    consumed_bad = 0
    length_mismatch_total = 0
    coverage: set[int] = set()
    for v in vectors:
        want_vals, want_chars = expected_skip_zero(v)
        try:
            got = run_unpack(ovr, v)
        except Fault as exc:
            failures.append({"payload": v.hex(), "fault": str(exc)})
            continue
        coverage.update(got["executed"])
        length_mismatch_total += len(got["length_mismatch"])
        ok_chars = got["chars"] == want_chars and got["values"] == want_vals
        if not ok_chars:
            failures.append({"payload": v.hex(), "got_chars": got["chars"],
                             "want_chars": want_chars})
        if got["consumed"] != len(v):
            consumed_bad += 1
            failures.append({"payload": v.hex(), "consumed": got["consumed"], "len": len(v)})
        if terminator_reading(v) != want_vals:
            por_vs_term_diff += 1
        runs.append({"len": len(v), "emitted": len(got["chars"]), "ok": ok_chars})

    key_offsets = {
        "unpack-entry": UNPACK, "loop-test": UNPACK_LOOP_TEST, "stream-read": STREAM_READ,
        "zero-skip": ZERO_SKIP, "emit-v-loop": EMIT_V_LOOP, "emit-ret-loop": EMIT_RET_LOOP,
        "flush-test": FLUSH_TEST, "flush-v": FLUSH_V, "flush-ret": FLUSH_RET,
        "char-map": CHAR_MAP, "unpack-end": UNPACK_END,
    }
    coverage_rows = {k: (o in coverage) for k, o in key_offsets.items()}

    mutation_rows = []
    base_bad = _mut_detected(ovr, vectors)
    for name, off, old, new, what in MUTATIONS:
        mut = mutate(ovr, off, old, new)
        mutation_rows.append({"name": name, "offset": off, "change": what,
                              "vectors_disagreeing": _mut_detected(mut, vectors)})

    checks = {
        "static_bytes_match": all(r["ok"] for r in static),
        "unpacker_matches_reference": not failures,
        "consumed_equals_length": consumed_bad == 0,
        "decoder_length_agrees": length_mismatch_total == 0,
        "unmutated_disagrees_zero": base_bad == 0,
        "every_mutation_detected": all(m["vectors_disagreeing"] > 0 for m in mutation_rows),
        "zero_skip_differs_from_terminator_on_some_vector": por_vs_term_diff > 0,
        "key_paths_executed": all(coverage_rows.values()),
    }
    return {
        "static_checks": static,
        "code_call_sites": code_hits,
        "executed": {
            "vectors": len(vectors), "vectors_run": len(runs),
            "failures": failures[:20], "failure_count": len(failures),
            "length_decoder_mismatches": length_mismatch_total,
            "consumed_mismatch_count": consumed_bad,
            "por_vs_terminator_differs_count": por_vs_term_diff,
            "coverage": coverage_rows,
            "covered_offsets_total": len(coverage),
        },
        "mutations": mutation_rows,
        "columns": column_survey(ovr, exe),
        "checks": checks,
        "passed": all(checks.values()),
    }


def census_crosscheck(ovr: bytes, census_path: Path) -> dict:
    """Run the emulator on every census 0x80 payload (read-only input under data/).

    The census records each payload's bytes and declared length. A frame agrees
    when the emulated characters equal the reference skip-zero text and the
    unpacker consumes exactly the declared length.
    """
    import json as _json
    doc = _json.loads(census_path.read_text(encoding="utf-8"))
    frames = doc.get("string_frames")
    if not isinstance(frames, list):
        raise PorSourceError("census has no string_frames list")
    total = ran = bad = zero_len = nonzero_mid = 0
    for fr in frames:
        total += 1
        payload = bytes.fromhex(fr["payload_hex"])
        if len(payload) != int(fr["declared_length"]):
            bad += 1
            continue
        if not payload:
            zero_len += 1
        try:
            got = run_unpack(ovr, payload)
        except Fault:
            bad += 1
            continue
        ran += 1
        _, want = expected_skip_zero(payload)
        if got["chars"] != want or got["consumed"] != len(payload):
            bad += 1
        vals = ref_values(payload)
        if 0 in vals and any(v for v in vals[vals.index(0):]):
            nonzero_mid += 1
    return {"frames": total, "run": ran, "disagreeing": bad,
            "zero_length": zero_len, "zero_then_nonzero": nonzero_mid}


def probe(install: Path, out: Path, vectors_n: int = 2000, seed: int = 1,
          census: Optional[Path] = None) -> tuple[dict, int]:
    ovr = read_pinned(install, OVR_NAME)
    exe = read_pinned(install, EXE_NAME)
    validate_output_dir(install, out)
    vectors = make_vectors(vectors_n, seed)
    res = analyze(ovr, exe, vectors)
    if census is not None:
        res["census_crosscheck"] = census_crosscheck(ovr, census)
        res["checks"]["census_frames_agree"] = res["census_crosscheck"]["disagreeing"] == 0 \
            and res["census_crosscheck"]["run"] > 0
        res["passed"] = all(res["checks"].values())
    doc = {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "tool": TOOL,
        "playable": False,
        "sources": {
            OVR_NAME: {"size": len(ovr), "sha256": _sha(ovr)},
            EXE_NAME: {"size": len(exe), "sha256": _sha(exe)},
        },
        "seed": seed,
        "claim": ("GAME.OVR:0x8626 with its char map 0x7BA6 emits the MSB-first 6-bit "
                  "split of the payload, skips value 0, and consumes exactly the stated "
                  "byte count. Executed on synthetic payloads."),
        "not_established": [
            "source of the byte count: the caller reads it from DGROUP column 0x7085, "
            "whose only reached writer is GAME.OVR:0x07526 (static cross-reference, "
            "docs/por-ecl-length-xref.md). That is code evidence, not an executed trace "
            "of the ECL walk",
            "overlay far calls after each emit (0x0AF8 stubs that append to the output "
            "buffer) are skipped, not emulated; their effect on the loop state is assumed "
            "absent, not proven",
            "the 0x80 arm is reached through column 0x7005 compare; its reached writer is "
            "GAME.OVR:0x0750B, in the same parser, filled from the stream byte after the "
            "operand pointer (static cross-reference only)",
            "runtime reachability of 0x74D3 from the ECL interpreter (its caller is a far "
            "call); no emulator run of the ECL walk or on-screen text",
            "playable conversion, FRUA equivalence, and any string-to-message mapping",
        ],
        "passed": res["passed"],
        "result": res,
    }
    write_outputs(doc, out)
    return doc, 0 if doc["passed"] else 1


def render_report(doc: dict) -> str:
    r = doc["result"]
    ex = r["executed"]
    lines = [
        "# Pool of Radiance 0x80 codec: static and executed probe",
        "",
        "**Status: static-probe-only. `playable: false`.** Read-only. Retail bytes only.",
        "",
        "## Sources (pinned)",
        "",
    ]
    for name, meta in doc["sources"].items():
        lines.append("- `%s`: %d bytes, sha256 `%s`" % (name, meta["size"], meta["sha256"]))
    lines += ["", "## Static byte checks", "", "| Name | Offset | Bytes | OK |", "| --- | --- | --- | --- |"]
    for row in r["static_checks"]:
        lines.append("| %s | 0x%05x | `%s` | %s |" % (row["name"], row["offset"], row["bytes"],
                                                      "yes" if row["ok"] else "NO"))
    lines += ["", "## Executed unpacker (GAME.OVR:0x8626)", "",
              "- vectors: %d (run %d), failures: %d" % (ex["vectors"], ex["vectors_run"], ex["failure_count"]),
              "- consumed != length: %d" % ex["consumed_mismatch_count"],
              "- decoder length disagreements: %d" % ex["length_decoder_mismatches"],
              "- vectors where zero-skip and stop-at-zero differ: %d" % ex["por_vs_terminator_differs_count"],
              "- covered offsets: %d" % ex["covered_offsets_total"],
              "", "| Path | Covered |", "| --- | --- |"]
    for k, v in ex["coverage"].items():
        lines.append("| %s | %s |" % (k, "yes" if v else "NO"))
    lines += ["", "## Falsification (mutated copies, in memory only)", "",
              "| Mutation | Offset | Change | Vectors disagreeing |", "| --- | --- | --- | --- |"]
    for m in r["mutations"]:
        lines.append("| %s | 0x%05x | %s | %d |" % (m["name"], m["offset"], m["change"], m["vectors_disagreeing"]))
    if "census_crosscheck" in r:
        cc = r["census_crosscheck"]
        lines += ["", "## Census cross-check (0x80 payloads from the census)", "",
                  "- frames: %d, run: %d, disagreeing: %d" % (cc["frames"], cc["run"], cc["disagreeing"]),
                  "- zero-length payloads: %d" % cc["zero_length"],
                  "- payloads with a nonzero value after a zero: %d" % cc["zero_then_nonzero"]]
    lines += ["", "## Checks", ""]
    for k, v in r["checks"].items():
        lines.append("- %s: %s" % (k, "pass" if v else "FAIL"))
    lines += ["", "## Not established", ""]
    for item in doc["not_established"]:
        lines.append("- " + item)
    lines.append("")
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_codec_static.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_ecl_codec_static_report.md").write_text(
        render_report(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--install", required=True, type=Path, help="POOLRAD folder (read-only)")
    ap.add_argument("-o", "--out", required=True, type=Path, help="output folder")
    ap.add_argument("--vectors", type=int, default=2000, help="random payloads (plus edge cases)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--census", type=Path, default=None,
                    help="optional por_ecl_strings.json (under data/) to cross-check payloads")
    args = ap.parse_args(argv)
    try:
        doc, code = probe(args.install, args.out, args.vectors, args.seed, args.census)
    except PorSourceError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("passed" if code == 0 else "checks failed", "-", args.out)
    return code


if __name__ == "__main__":
    sys.exit(main())
