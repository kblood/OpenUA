#!/usr/bin/env python3
"""Pool of Radiance overlay-fixup applier probe: which code applies a delta to GAME.OVR's fixup words?

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false.

The ECL far call at GAME.OVR:0x0E63B (``9A 3F 02 F8 0A``, literal 0x0AF8:0x023F) carries a
segment word at GAME.OVR:0x0E63E. The overlay that holds it (descriptor 0xE5D3) lists that
word in its FBOV fixup table. This probe asks which PoR code, if any, adds a delta to the
words that table names, and what the bytes establish about that delta. It does not decide
the value of the delta, does not map any live address, and emits no module.

Kept apart in every output (each value is labelled with one of these):

  * MZ relocations         START.EXE header nreloc (START says 0); no MZ relocation is applied
                           to GAME.OVR, which is not an MZ image.
  * overlay fixup entries  the 16-bit words in the FBOV table after an overlay's code
                           (GAME.OVR bytes). Each names a code word that holds a segment value.
  * selectors              the literal seg word (0x0AF8) and the segment the code runs at.
  * load segment           the image's runtime segment. Quoted 0x0824 (entry CS 0x1796 less
                           the file entry CS 0x0F72), derived from PSP+0x10 by the entry bytes.
  * file offsets           byte positions in START.EXE or GAME.OVR.

What is checked:

  1. Overlay facts. The descriptor covering 0x0E63B, its fixup table, whether the word at
     0x0E63E is listed (and the offset word at 0x0E63C is not), and the literal there.
  2. Fixup-apply loops in START.EXE. A linear sweep of the image finds the shape
     ``lodsw ; mov R,ax ; [short cmp/jz] ; add es:[ptr],D ; loop`` (fixup-table shape) and
     reports, for each site, the source of the delta register D, found by a bounded backward
     scan inside the same straight-line code. The value of D is reported only as a chain of
     bytes-level steps (for example ``[DS:0x4422] + 0x10``), never evaluated.
  3. The loader routine's DOS read context: a ``mov ah,3Fh ; int 21h`` before the loop, and the
     count check against the overlay's fixupsz. These are bytes-level context, not proof.
  4. Writers and readers of the DS-absolute words the loader uses (0x4422 the delta base,
     0x43FC the file handle, 0x43E8/0x43EA the seek base). A store is classified only by its
     opcode; a store's source value is reported as the chain the bytes show.
  5. Bounded direct-flow closures from named roots (MZ entry, the entry's copy, the INT 3Fh
     handler, the loader start). Near jumps, near calls and conditional jumps are followed;
     far calls, far jumps, indirect transfers and INT are NOT followed and are counted; the
     walk stops at ret/retf. Each closure states its root, block and limit. A byte-pattern hit
     outside a closure is not reachability proof.
  6. Entry copy facts. The MZ entry computes AX = ES + 0x10 (ES = PSP under the DOS entry
     convention), stores it at DS:0004, adds CS:[0x0C], copies CS:[0x06] bytes from CS:0 to
     that segment, and retfs to D:0x0038. The copied block is the file tail. This is recorded
     as bytes, with the PSP value quoted from the runtime capture, not re-derived.

Verdict fields (never promoted by this tool without a closed chain):

  * fixup_apply_loop_found        a fixup-table-shaped loop exists in START's bytes;
  * delta_chain_resolved          the delta register's source chain is closed by bytes alone;
  * delta_value_established       always false here: [DS:0x4422] is written from ES at
                                  0xAC7B, and ES at that point is the caller's (not in the
                                  bytes). A runtime observation of ES or of [0x4422] would be
                                  needed;
  * formula_candidates            the formulas the bytes allow, each marked conditional.

Usage
  python3 tools/por_ecl_fixup_probe.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-ecl-fixup-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_fixup_probe.json        schema openua.por-ecl-fixup-probe, playable: false
  por_ecl_fixup_probe_report.md   the facts, the candidate loops, the closures and the verdict

Exit codes
  0  every structural check passed and the delta value is established (never true today)
  1  output written; the question is not closed (the expected result on retail bytes), or a
     structural check failed (no fixup-shaped loop, or the overlay word is not listed)
  2  named refusal: bad install, a file not matching its pin (without --allow-unpinned), or
     unsafe output location
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_farcall_resolve as frs  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402

SCHEMA = "openua.por-ecl-fixup-probe"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_ecl_fixup_probe.py"

CALL_SITE = 0x0E63B                 # GAME.OVR offset of the 9A
SEG_WORD = 0x0E63E                  # GAME.OVR offset of the literal segment word
OFF_WORD = 0x0E63C                  # GAME.OVR offset of the literal offset word
LIT_SEG = 0x0AF8
LIT_OFF = 0x023F

# Runtime facts quoted from docs/por-int3f-runtime-capture.md (not re-derived here).
PSP_QUOTED = 0x0814
LOAD_SEG_QUOTED = 0x0824            # PSP + 0x10; entry CS 0x1796 less file entry CS 0x0F72

SWEEP_START = 0x200                 # START image base (cparhdr 32)
SWEEP_BACK = 40                     # bounded backward scan for a delta source
LOOP_WINDOW = 6                     # instructions searched after lodsw for the add and the loop
DOS_READ_WINDOW = 40                # instructions searched before the loop for mov ah,3Fh; int 21h

# DS-absolute words the loader reads or writes (static, from the loop's context).
LOADER_WORDS = {0x4422: "delta base (DI = [0x4422] + 0x10 in the fixup loop)",
                0x43FC: "file handle used by the loader's INT 21h reads and seeks",
                0x43E8: "seek base, low word (added to the descriptor's fileofs)",
                0x43EA: "seek base, high word"}

REG16 = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di")
RM_FOR_PTR = {3: 7, 7: 5}           # register holding a lodsw word -> rm code of [reg] (bx, di)

ROUTINE_A_LOADER_CANDIDATE = 0xA97E  # file offset after the ret at 0xA97D; retf 2 at 0xA9F8
INT3F_HANDLER_FILE = 0xA9FC          # routine A, window-placed (runtime 12C6:02E6)


def _u16(data: bytes, off: int) -> int:
    return struct.unpack_from("<H", data, off)[0]


def _dec(data: bytes, p: int) -> Optional[dec.Insn]:
    """Decode one instruction, or None. Any decoder failure is a non-instruction here."""
    if p < 0 or p >= len(data):
        return None
    try:
        return dec.decode(data, p)
    except Exception:  # noqa: BLE001 - decoder failures are reported as undecodable
        return None


def linear_sweep(data: bytes, lo: int = SWEEP_START, hi: Optional[int] = None) -> list[dec.Insn]:
    """Linear sweep (no flow). Undecodable bytes are skipped one at a time and counted by caller."""
    hi = len(data) if hi is None else hi
    out: list[dec.Insn] = []
    p = lo
    while p < hi - 1:
        ins = _dec(data, p)
        if ins is None:
            p += 1
            continue
        out.append(ins)
        p = ins.off + ins.length
    return out


def _is_lodsw(i: dec.Insn) -> bool:
    return i.op == 0xAD and i.name == "lodsw"


def _is_es_add_mem(i: dec.Insn) -> bool:
    return (i.op == 0x01 and 0x26 in i.prefixes and i.modrm is not None and i.modrm[0] == 0)


def fixup_apply_sites(sweep: list[dec.Insn]) -> list[dict]:
    """Find ``lodsw ; mov R,ax ; [<=3 insns] ; add es:[R'],D ; loop lodsw`` shapes.

    R is the pointer register (bx or di) and must be loaded from the lodsw word; the add
    writes the delta register D through ES; the loop returns to the lodsw. Shape only. The
    caller decides whether the list is GAME.OVR's table (see the loader context fields).
    """
    sites: list[dict] = []
    index = {i.off: k for k, i in enumerate(sweep)}
    for k, ld in enumerate(sweep):
        if not _is_lodsw(ld) or k + 2 >= len(sweep):
            continue
        mv = sweep[k + 1]
        if mv.name != "mov" or mv.op != 0x8B or mv.modrm is None:
            continue
        mod, reg, rm = mv.modrm
        if mod != 3 or rm != 0 or reg not in RM_FOR_PTR:  # mov R,ax with R in {bx, di}
            continue
        ptr = reg
        add_k = None
        for j in range(k + 2, min(k + 2 + LOOP_WINDOW, len(sweep))):
            cand = sweep[j]
            if _is_es_add_mem(cand) and cand.modrm[2] == RM_FOR_PTR[ptr]:
                add_k = j
                break
        if add_k is None:
            continue
        add = sweep[add_k]
        delta = add.modrm[1]
        loop_k = None
        for j in range(add_k + 1, min(add_k + 1 + 3, len(sweep))):
            cand = sweep[j]
            if cand.name == "loop" and cand.target == ld.off:
                loop_k = j
                break
        if loop_k is None:
            continue
        sites.append({
            "lodsw": ld.off,
            "ptr_mov": mv.off,
            "add": add.off,
            "loop": sweep[loop_k].off,
            "ptr_reg": REG16[ptr],
            "delta_reg": REG16[delta],
            "shape": "lodsw-mov-add-loop" if add_k == k + 2 else "lodsw-mov-check-add-loop",
            "bytes": {"lodsw": ld.raw.hex(" "), "add": add.raw.hex(" "), "loop": sweep[loop_k].raw.hex(" ")},
        })
        _ = index  # kept for future callers that need random access
    return sites


def _writes_reg(i: dec.Insn, reg: int) -> Optional[str]:
    """Classify how ``i`` writes 16-bit register ``reg``: None (no write), 'mov-imm', 'mov-mem',
    'add-imm', 'other' (a write the backward scan does not model)."""
    if 0xB8 <= i.op <= 0xBF and i.op - 0xB8 == reg:
        return "mov-imm"
    if i.modrm is None:
        if i.name == "pop" and i.op == 0x58 + reg:
            return "other"
        return None
    mod, r, rm = i.modrm
    if i.op == 0x8B and r == reg:
        if mod == 0 and rm == 6:
            return "mov-mem"
        return "other"
    if i.op in (0x83, 0x81) and mod == 3 and rm == reg and r == 0 and i.imm is not None:
        return "add-imm"
    if i.op in (0x03, 0x2B, 0x33, 0x0B, 0x23, 0x13, 0x1B, 0x8D) and r == reg:
        return "other"
    if i.op in (0x83, 0x81) and mod == 3 and rm == reg:
        return "other"
    return None


UNCOND = ("ret", "retf", "jmp", "jmp_far", "call", "call_far", "indirect_jmp",
          "indirect_jmpf", "indirect_call", "indirect_callf")


def branch_sources(sweep: list[dec.Insn]) -> dict[int, list[int]]:
    """Map each near branch/call target to the offsets of the instructions that name it."""
    out: dict[int, list[int]] = {}
    for i in sweep:
        if i.flow in ("jcc", "jmp", "call") and i.target is not None:
            out.setdefault(i.target, []).append(i.off)
    return out


def delta_chain(sweep: list[dec.Insn], at: int, reg: int, sources: dict[int, list[int]],
                loop_span: Optional[tuple[int, int]] = None) -> dict:
    """Backward straight-line scan for the source of 16-bit register ``reg`` at offset ``at``.

    Returns the chain from the use back to its source, e.g. ``[mem 0x4422, add-imm 0x10]``
    (value = memory word plus 0x10). Conditional branches are passed through (their fall-through
    is straight-line). The scan stops at an unconditional transfer, at a join point that has a
    branch source outside ``loop_span`` (the loop's own back edge is allowed only if the loop body
    never writes ``reg``), or at an unmodelled write. INT instructions are crossed and listed
    (DOS preserves DI by convention, not checked in the bytes).
    """
    idx = next((k for k, i in enumerate(sweep) if i.off == at), None)
    if idx is None:
        return {"status": "unresolved", "reason": "site not in sweep", "steps": [], "crossed_int": []}
    steps: list[dict] = []
    crossed: list[int] = []
    body_writes = False
    if loop_span is not None:
        body = [i for i in sweep if loop_span[0] <= i.off <= loop_span[1]]
        body_writes = any(_writes_reg(i, reg) is not None for i in body)
    for k in range(idx - 1, max(-1, idx - 1 - SWEEP_BACK), -1):
        i = sweep[k]
        nxt = sweep[k + 1]
        ext = []
        for s in sources.get(nxt.off, []):
            internal = loop_span is not None and loop_span[0] <= nxt.off <= loop_span[1] \
                and loop_span[0] <= s <= loop_span[1] and not body_writes
            if not internal:
                ext.append(s)
        if ext:
            return {"status": "unresolved", "reason": "join point at 0x%x with branch source(s) %s"
                    % (nxt.off, ", ".join("0x%x" % s for s in ext)), "steps": steps, "crossed_int": crossed}
        if i.flow in UNCOND:
            return {"status": "unresolved", "reason": "unconditional transfer at 0x%x (%s)" % (i.off, i.name),
                    "steps": steps, "crossed_int": crossed}
        if i.name == "int":
            crossed.append(i.off)
        w = _writes_reg(i, reg)
        if w is None:
            continue
        if w == "add-imm":
            steps.append({"kind": "add-imm", "at": i.off, "imm": i.imm})
            continue
        if w == "mov-mem":
            steps.append({"kind": "mem", "at": i.off, "disp": i.direct})
            return {"status": "resolved-to-memory", "reason": "source is a DS-direct word", "steps": steps,
                    "crossed_int": crossed}
        if w == "mov-imm":
            steps.append({"kind": "imm", "at": i.off, "value": int.from_bytes(i.raw[1:3], "little")})
            return {"status": "resolved-to-immediate", "reason": "source is an immediate", "steps": steps,
                    "crossed_int": crossed}
        return {"status": "unresolved", "reason": "unmodelled write at 0x%x (%s)" % (i.off, i.name),
                "steps": steps, "crossed_int": crossed}
    return {"status": "unresolved", "reason": "no write within %d instructions" % SWEEP_BACK, "steps": steps,
            "crossed_int": crossed}


def dos_read_context(sweep: list[dec.Insn], loop_off: int) -> dict:
    """A ``mov ah,3Fh ; int 21h`` before the loop (bytes-level context, not proof)."""
    idx = next((k for k, i in enumerate(sweep) if i.off == loop_off), None)
    if idx is None:
        return {"found": False}
    for k in range(max(0, idx - DOS_READ_WINDOW), idx):
        i = sweep[k]
        if i.op == 0xB4 and i.raw[1:2] == b"\x3f" and k + 1 < idx and sweep[k + 1].op == 0xCD \
                and sweep[k + 1].raw[1:2] == b"\x21":
            return {"found": True, "mov_ah_3f": i.off, "int21": sweep[k + 1].off}
    return {"found": False}


def loader_routine_candidate(sweep: list[dec.Insn], loop_off: int) -> dict:
    """The routine that holds the loop, by the nearest preceding ret/retf and the next retf.

    Structural only: a ret/retf before a routine is a routine boundary, not a proof that
    the bytes after it are one routine (so the result is named a candidate)."""
    idx = next((k for k, i in enumerate(sweep) if i.off == loop_off), None)
    if idx is None:
        return {"start": None, "end": None}
    start = None
    for k in range(idx - 1, -1, -1):
        if sweep[k].flow in ("ret", "retf"):
            start = sweep[k + 1].off if k + 1 < len(sweep) else None
            break
    end = None
    for k in range(idx, len(sweep)):
        if sweep[k].flow == "retf":
            end = sweep[k].off
            break
    return {"start": start, "end": end, "basis": "nearest preceding ret/retf and next retf (candidate)"}


def far_literal_hits(data: bytes, seg: int, off: int) -> list[int]:
    """Offsets where ``9A off16 seg16`` (a far call literal) appears in ``data``. Byte pattern only."""
    pat = bytes([0x9A]) + struct.pack("<HH", off, seg)
    hits: list[int] = []
    i = data.find(pat)
    while i != -1:
        hits.append(i)
        i = data.find(pat, i + 1)
    return hits


def window_literal(file_base: int, live_cs: int, load_seg: int, file_off: int) -> Optional[dict]:
    """The far-call literal that would address ``file_off`` if the window placement holds.

    The window places live CS:0000 at ``file_base`` (runtime capture). A literal in the image is
    image-relative (live CS less the load segment), so the literal seg is ``live_cs - load_seg``
    and the offset is the byte distance from the window's CS:0000. Byte-level conversion only."""
    ip = file_off - file_base
    if ip < 0 or ip > 0xFFFF:
        return None
    return {"seg": (live_cs - load_seg) & 0xFFFF, "off": ip, "live_cs": live_cs, "live_ip": ip}


def loader_literal_check(start: bytes, ovr: bytes, loader_file: int) -> dict:
    """Byte-pattern check: does any far-call literal encode the loader under the routine-A window?
    Hits are byte matches only; a hit is not a caller and is not reachability."""
    lit = window_literal(0xA716, 0x12C6, LOAD_SEG_QUOTED, loader_file)
    if lit is None:
        return {"status": "no-window-literal"}
    return {
        "status": "byte-pattern-only",
        "assumption": "routine A window (file 0xA716 = 12C6:0000) and load segment 0x0824",
        "literal": {"seg": lit["seg"], "off": lit["off"], "bytes": "9a %02x %02x %02x %02x" % (
            lit["off"] & 0xFF, lit["off"] >> 8, lit["seg"] & 0xFF, lit["seg"] >> 8)},
        "hits_start": far_literal_hits(start, lit["seg"], lit["off"]),
        "hits_gameovr": far_literal_hits(ovr, lit["seg"], lit["off"]),
    }


def writers_and_readers(sweep: list[dec.Insn], disp: int) -> dict:
    """DS-direct references to a word, classified by opcode only (store vs read)."""
    stores: list[dict] = []
    reads: list[dict] = []
    for i in sweep:
        d = i.direct
        if d is None and i.op in (0xA3, 0xA1):
            d = int.from_bytes(i.raw[1:3], "little")
        if d != disp:
            continue
        seg = {0x26: "es", 0x2E: "cs", 0x36: "ss", 0x3E: "ds"}
        pref = [seg[p] for p in i.prefixes if p in seg]
        row = {"at": i.off, "bytes": i.raw.hex(" "), "text": i.text(), "prefix": pref[0] if pref else None}
        is_store = (i.op in (0xA3, 0x89, 0x88, 0x8C, 0xC7)) or \
                   (i.op in (0x81, 0x83, 0xFF) and i.modrm is not None and i.modrm[1] in (0, 1, 5))
        if i.op in (0x8E,):
            is_store = False
        (stores if is_store else reads).append(row)
    return {"stores": stores, "reads": reads}


def es_source_at(sweep: list[dec.Insn], at: int, sources: Optional[dict] = None) -> dict:
    """ES at a store, searched back in straight-line code for an ES write (8E /r reg=0, pop es,
    les). Caller-supplied ES is reported as unresolved when no write is found."""
    idx = next((k for k, i in enumerate(sweep) if i.off == at), None)
    if idx is None:
        return {"status": "unresolved", "reason": "site not in sweep", "writes": []}
    writes: list[dict] = []
    sources = sources or {}
    for k in range(idx - 1, max(-1, idx - 1 - SWEEP_BACK), -1):
        i = sweep[k]
        if sources.get(sweep[k + 1].off):
            return {"status": "unresolved", "reason": "join point at 0x%x (branch sources %s)"
                    % (sweep[k + 1].off, ", ".join("0x%x" % s for s in sources[sweep[k + 1].off])),
                    "writes": writes}
        if i.flow in UNCOND:
            return {"status": "unresolved", "reason": "control-flow boundary at 0x%x (%s), ES is not written in the bytes before it"
                    % (i.off, i.name), "writes": writes}
        if (i.op == 0x8E and i.modrm is not None and i.modrm[1] == 0) or i.op == 0x07 or i.op == 0xC4:
            writes.append({"at": i.off, "text": i.text()})
            return {"status": "resolved-in-routine", "reason": "last ES write before the store", "writes": writes}
    return {"status": "unresolved", "reason": "no ES write within %d instructions" % SWEEP_BACK, "writes": writes}


def closure(data: bytes, roots: list[dict], limit: int = 20000) -> dict:
    """Bounded direct-flow closure. Each root: {name, file, block: (lo, hi) or None}."""
    out: list[dict] = []
    for root in roots:
        lo, hi = root.get("block") or (0, len(data))
        seen: set[int] = set()
        far: list[dict] = []
        indirect: list[dict] = []
        out_of_block: list[int] = []
        undecodable: list[int] = []
        work = [root["file"]]
        stop_reason = "exhausted"
        while work:
            a = work.pop()
            if a in seen:
                continue
            if not (lo <= a < hi):
                out_of_block.append(a)
                continue
            if len(seen) >= limit:
                stop_reason = "limit %d" % limit
                break
            ins = _dec(data, a)
            if ins is None:
                undecodable.append(a)
                continue
            seen.add(a)
            nxt = ins.off + ins.length
            f = ins.flow
            if f == "seq":
                work.append(nxt)
            elif f == "jcc":
                work.append(nxt)
                if ins.target is not None:
                    work.append(ins.target)
            elif f == "jmp":
                if ins.target is not None:
                    work.append(ins.target)
            elif f == "call":
                work.append(nxt)
                if ins.target is not None:
                    work.append(ins.target)
            elif f in ("call_far", "jmp_far"):
                far.append({"at": ins.off, "kind": f, "bytes": ins.raw.hex(" ")})
                if f == "call_far":
                    work.append(nxt)
            elif f.startswith("indirect"):
                indirect.append({"at": ins.off, "kind": f})
                if f.endswith("callf") or f.endswith("call"):
                    work.append(nxt)
            elif f in ("ret", "retf"):
                pass
            else:
                work.append(nxt)
        out.append({
            "root": root["name"],
            "file": root["file"],
            "block": [lo, hi],
            "limit": limit,
            "visited": len(seen),
            "stop_reason": stop_reason,
            "visited_offsets": sorted(seen),
            "far_transfers_not_followed": far,
            "indirect_not_followed": indirect,
            "out_of_block_targets": sorted(set(out_of_block)),
            "undecodable": sorted(set(undecodable)),
            "rules": "follows seq, jcc (both arms), jmp, near call (target and fallthrough), call_far "
                     "fallthrough only; stops at ret/retf; INT is an opaque seq",
        })
    return {"closures": out}


def overlay_facts(ovr: bytes, start: bytes, at: int = CALL_SITE) -> dict:
    """Overlay descriptor covering the call at ``at``, its fixup table, and the literal words.

    The seg word is at ``at + 3`` and the off word at ``at + 1`` (the 9A operands). The retail
    call site is GAME.OVR 0x0E63B; the synthetic tests pass their own ``at``."""
    if at < 0 or at + 5 > len(ovr):
        raise PorSourceError("call site 0x%x is outside GAME.OVR (%d bytes)" % (at, len(ovr)))
    seg_at, off_at = at + 3, at + 1
    groups = frs.scan_groups(start, ovr)
    grp = frs.group_containing_code(groups, at)
    got = ovr[at:at + 5]
    facts: dict = {"call_site": at, "call_bytes": got.hex(" "), "call_bytes_match": got == bytes.fromhex("9a 3f 02 f8 0a"),
                   "seg_word_at": seg_at, "off_word_at": off_at,
                   "seg_word": _u16(ovr, seg_at), "off_word": _u16(ovr, off_at),
                   "seg_word_is_literal": _u16(ovr, seg_at) == LIT_SEG,
                   "off_word_is_literal": _u16(ovr, off_at) == LIT_OFF}
    if grp is None:
        facts["descriptor"] = None
        return facts
    table = frs.fixup_table(ovr, grp)
    base = grp["fileofs"] + grp["codesz"]
    n = grp["fixupsz"] // 2
    words = list(struct.unpack_from("<%dH" % n, ovr, base)) if n else []
    facts["descriptor"] = {
        "header_offset": grp["header_offset"],
        "fileofs": grp["fileofs"],
        "codesz": grp["codesz"],
        "fixupsz": grp["fixupsz"],
        "fixup_count": n,
        "fixup_table_file": [base, base + grp["fixupsz"]],
        "table_within_file": base + grp["fixupsz"] <= len(ovr),
        "prologue_hits": grp["prologue_hits"],
        "prologue_total": grp["prologue_total"],
    }
    rel_seg = seg_at - grp["fileofs"]
    rel_off = off_at - grp["fileofs"]
    facts["seg_word_rel"] = rel_seg
    facts["seg_word_listed"] = rel_seg in table
    facts["off_word_rel"] = rel_off
    facts["off_word_listed"] = rel_off in table
    facts["table_descents"] = sum(1 for a, b in zip(words, words[1:]) if b < a)
    facts["table_entries_beyond_codesz"] = sum(1 for w in words if w >= grp["codesz"])
    return facts


def entry_facts(start: bytes) -> dict:
    """MZ entry, the entry's copy and its self-relocation delta, as bytes."""
    hdr = frs.mz_image_base(start)
    ip = _u16(start, 0x14)
    cs = _u16(start, 0x16)
    entry_f = hdr + cs * 16 + ip
    cs0 = hdr + cs * 16                     # file offset of the initial CS:0000
    expect = [(0x8C, 0xC0), (0x05, 0x10, 0x00), (0x0E,), (0x1F,), (0xA3, 0x04, 0x00),
              (0x03, 0x06, 0x0C, 0x00), (0x8E, 0xC0), (0x8B, 0x0E, 0x06, 0x00)]
    seq = []
    p = entry_f
    for want in expect:
        ins = _dec(start, p)
        if ins is None:
            seq.append({"at": p, "ok": False})
            break
        seq.append({"at": p, "bytes": ins.raw.hex(" "), "text": ins.text(),
                    "ok": ins.raw == bytes(want)})
        p = ins.off + ins.length
    copy_count = _u16(start, cs0 + 0x06) if cs0 + 0x08 <= len(start) else None
    dst_word = _u16(start, cs0 + 0x0C) if cs0 + 0x0E <= len(start) else None
    retf_word = _u16(start, cs0 + 0x0E) if cs0 + 0x10 <= len(start) else None
    return {
        "mz_image_base": hdr,
        "nreloc": _u16(start, 0x06),
        "entry_ip": ip,
        "entry_cs": cs,
        "entry_file": entry_f,
        "cs0_file": cs0,
        "entry_sequence": seq,
        "entry_sequence_ok": all(s.get("ok") for s in seq) and len(seq) == len(expect),
        "copy_count_bytes": copy_count,
        "copy_block_file": [cs0, cs0 + copy_count] if copy_count is not None else None,
        "copy_block_within_file": (copy_count is not None and cs0 + copy_count <= len(start)),
        "copy_dst_word_CS0C": dst_word,
        "copy_dst_if_load_quoted": (LOAD_SEG_QUOTED + dst_word) & 0xFFFF if dst_word is not None else None,
        "retf_word_CS0E": retf_word,
        "copy_entry_file": cs0 + 0x38,
        "load_seg_quoted": LOAD_SEG_QUOTED,
        "load_seg_derivation": "PSP + 0x10 under the DOS entry convention (ES = PSP); PSP quoted 0x0814",
        "psp_quoted": PSP_QUOTED,
        "delta_store_offset": 0x0004,
    }


def analyze(install_ovr: bytes, install_start: bytes, at: int = CALL_SITE) -> dict:
    ovr, start = install_ovr, install_start
    sweep = linear_sweep(start)
    sites = fixup_apply_sites(sweep)
    sources = branch_sources(sweep)
    site_rows: list[dict] = []
    for s in sites:
        chain = delta_chain(sweep, s["add"], REG16.index(s["delta_reg"]), sources,
                            loop_span=(s["lodsw"], s["loop"]))
        ctx = dos_read_context(sweep, s["loop"])
        routine = loader_routine_candidate(sweep, s["loop"])
        row = dict(s)
        row["delta_chain"] = chain
        row["dos_read_context"] = ctx
        row["routine_candidate"] = routine
        if chain.get("steps"):
            row["delta_source_mem"] = next((x["disp"] for x in chain["steps"] if x["kind"] == "mem"), None)
        site_rows.append(row)

    loader_sites = [r for r in site_rows if r["dos_read_context"].get("found")]
    primary = loader_sites[0] if loader_sites else (site_rows[0] if site_rows else None)

    writers: dict = {}
    for disp, meaning in LOADER_WORDS.items():
        wr = writers_and_readers(sweep, disp)
        writers["0x%04X" % disp] = {"meaning": meaning, **wr}
    es_at = None
    if primary is not None and writers["0x4422"]["stores"]:
        st = writers["0x4422"]["stores"][0]
        es_at = {"store_at": st["at"], "store_text": st["text"],
                 "es_source": es_source_at(sweep, st["at"], sources)}

    entry = entry_facts(start)
    ovl = overlay_facts(ovr, start, at)
    loader_file = primary["routine_candidate"]["start"] if primary else ROUTINE_A_LOADER_CANDIDATE
    lit_check = loader_literal_check(start, ovr, loader_file if loader_file is not None else ROUTINE_A_LOADER_CANDIDATE)
    ecl_literal_window_b = window_literal(0xAC76, 0x131C, LOAD_SEG_QUOTED, 0xAC76 + LIT_OFF)

    roots = [
        {"name": "mz_entry", "file": entry["entry_file"], "block": None},
        {"name": "entry_copy_CS0038", "file": entry["copy_entry_file"],
         "block": tuple(entry["copy_block_file"]) if entry["copy_block_file"] else None},
        {"name": "int3f_handler_routine_A", "file": INT3F_HANDLER_FILE, "block": None},
    ]
    if primary is not None:
        roots.append({"name": "loader_routine_candidate", "file": primary["routine_candidate"]["start"]
                      or ROUTINE_A_LOADER_CANDIDATE, "block": None})
    clo = closure(start, roots)
    loop_hits: list[dict] = []
    for r in site_rows:
        loop_hits.append({"loop": r["loop"], "in_closure": {c["root"]: (r["loop"] in c["visited_offsets"])
                                                              for c in clo["closures"]}})

    delta_resolved = bool(primary and primary["delta_chain"]["status"].startswith("resolved"))
    es_established = bool(es_at and es_at["es_source"]["status"] == "resolved-in-routine")
    value_established = False  # no closed chain to a value: ES at the store is caller-supplied here

    candidates = []
    if primary is not None and delta_resolved:
        steps = primary["delta_chain"]["steps"]
        add_total = sum(x["imm"] for x in steps if x["kind"] == "add-imm")
        candidates.append({
            "id": "di-from-ds-4422-plus-10",
            "formula": "delta = word[DS:0x4422] + 0x%X" % add_total,
            "status": "bytes-level chain; word[DS:0x4422] not established",
            "value_if_word_is_0x0814_psp": (0x0814 + add_total) & 0xFFFF,
            "conditional_on": "ES at the store at 0x%X equals PSP 0x0814 (not in the bytes)" % es_at["store_at"]
            if es_at else "the writer of [0x4422] is not found",
        })
    fixup_listed = bool(ovl.get("seg_word_listed"))
    seg_post = None
    if candidates:
        seg_post = (LIT_SEG + candidates[0]["value_if_word_is_0x0814_psp"]) & 0xFFFF

    verdict = {
        "fixup_apply_loop_found": bool(site_rows),
        "fixup_table_shaped_loop_with_dos_read": bool(loader_sites),
        "seg_word_listed_in_overlay_fixup_table": fixup_listed,
        "delta_chain_resolved": delta_resolved,
        "es_at_delta_store_resolved": es_established,
        "delta_value_established": value_established,
        "loader_callers_established": False,
        "formula_candidates": candidates,
        "conditional_seg_after_fixup_if_candidate_value": seg_post,
        "conditional_seg_note": "0x0AF8 + the candidate delta; equals routine B's live CS 131C only if the "
                                "candidate delta is 0x0824. Conditional, not promoted.",
        "not_inferred": [
            "The delta value is not 0x0824 unless a verified runtime observation or a closed byte chain shows it.",
            "No live address is mapped: routine A/B placements are window-based and disagree with the MZ direct map by 0x50A.",
            "The loader's callers (far call or callf) are not established; the closure roots are named, not proven callers.",
        ],
    }

    return {
        "overlay": ovl,
        "entry": entry,
        "fixup_apply_sites": site_rows,
        "loop_closure_membership": loop_hits,
        "primary_site": primary["loop"] if primary else None,
        "loader_words": writers,
        "es_at_delta_store": es_at,
        "closures": clo,
        "verdict": verdict,
        "sweep_instructions": len(sweep),
        "loader_literal_check": lit_check,
        "ecl_literal_vs_window_b": {"window_base": 0xAC76, "live_cs": 0x131C,
                                    "literal_seg_at_0x0AF8_expected": ecl_literal_window_b["seg"],
                                    "ecl_literal_seg": LIT_SEG, "ecl_literal_off": LIT_OFF,
                                    "agrees": ecl_literal_window_b["seg"] == LIT_SEG
                                    and ecl_literal_window_b["off"] == LIT_OFF},
    }


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    ovr_path = install / frs.OVR_NAME
    exe_path = install / frs.EXE_NAME
    for p in (ovr_path, exe_path):
        if not p.is_file():
            raise PorSourceError("%s not found in the install folder" % p.name)
    ovr = ovr_path.read_bytes()
    start = exe_path.read_bytes()
    pins = {}
    for name, data in ((frs.OVR_NAME, ovr), (frs.EXE_NAME, start)):
        size, sha = frs.PINNED[name]
        ok = len(data) == size and frs._sha(data) == sha
        pins[name] = {"size": len(data), "sha256": frs._sha(data), "pin_match": ok}
        if not ok and not allow_unpinned:
            raise PorSourceError("%s does not match its pinned size and SHA-256 "
                                 "(use --allow-unpinned to probe it anyway; the output "
                                 "will not be retail evidence)" % name)
    result = analyze(ovr, start)
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "source": {"pins": pins, "all_pins_match": all(v["pin_match"] for v in pins.values())},
        "assumptions": [
            "PSP quoted 0x0814 (runtime capture); the entry computes AX = ES + 0x10 with ES = PSP by the DOS entry convention.",
            "The fixup loop's ES is the overlay buffer segment (descriptor es:[0x10]); its DI is the delta.",
            "DOS INT 21h AH=3Fh and AH=42h preserve DI (DOS convention, not checked in the bytes).",
        ],
        "established_by_bytes": [
            "The overlay descriptor covering GAME.OVR:0x0E63B and its FBOV fixup table (count, bounds, membership).",
            "The START entry's copy sequence (AX = ES + 0x10; store at DS:0004; copy CS:[0x06] bytes; retf to CS0:0x38).",
            "A fixup-table-shaped loop (lodsw ; mov bx,ax ; add es:[bx],di ; loop) and its DI source chain, if found.",
        ],
        "not_established": [
            "The value of the delta: [DS:0x4422] is written from ES at 0xAC7B, and ES there is not in the bytes.",
            "That the loader's loop is reached at run time for the overlay that holds 0x0E63B.",
            "Which live segment the ECL call runs at (no live CS:IP for it).",
        ],
        **result,
    }
    write_outputs(doc, out)
    v = doc["verdict"]
    if not doc["source"]["all_pins_match"]:
        return doc, 1
    if v["delta_value_established"] and v["fixup_apply_loop_found"] and v["seg_word_listed_in_overlay_fixup_table"]:
        return doc, 0
    return doc, 1


def _fmt_chain(ch: dict) -> str:
    if not ch.get("steps"):
        return ch.get("status", "?")
    parts = []
    for s in reversed(ch["steps"]):
        if s["kind"] == "mem":
            parts.append("[DS:0x%04X]" % s["disp"])
        elif s["kind"] == "imm":
            parts.append("0x%04X" % s["value"])
        elif s["kind"] == "add-imm":
            parts.append("+ 0x%X" % s["imm"])
    return " ".join(parts) + " (" + ch["status"] + ")"


def render_report(doc: dict) -> str:
    ovl = doc["overlay"]
    d = ovl.get("descriptor") or {}
    ent = doc["entry"]
    v = doc["verdict"]
    lines = [
        "# PoR ECL fixup-applier probe (GAME.OVR:0x0E63B overlay fixup table)",
        "",
        "Status: %s, playable: %s. Read-only; no live address is mapped." % (doc["status"], str(doc["playable"]).lower()),
        "",
        "## Pins",
        "",
    ]
    for name, pv in sorted(doc["source"]["pins"].items()):
        lines.append("- `%s`: %d bytes, sha256 `%s`, pin match %s"
                     % (name, pv["size"], pv["sha256"], str(pv["pin_match"]).lower()))
    lines += ["", "## Overlay facts (GAME.OVR bytes; fixup entries)", ""]
    lines.append("- call bytes at 0x0E63B: `%s` (match %s); seg word at 0x0E63E = `0x%04X`, off word at 0x0E63C = `0x%04X`"
                 % (ovl["call_bytes"], str(ovl["call_bytes_match"]).lower(), ovl["seg_word"], ovl["off_word"]))
    if d:
        lines += [
            "- descriptor `0x%X`: codesz `0x%X`, fixupsz `0x%X` (%d words), table file `0x%X..0x%X`, prologue hits %d/%d"
            % (d["fileofs"], d["codesz"], d["fixupsz"], d["fixup_count"], d["fixup_table_file"][0],
               d["fixup_table_file"][1], d["prologue_hits"], d["prologue_total"]),
            "- seg word listed (rel 0x%X): %s; off word listed (rel 0x%X): %s"
            % (ovl["seg_word_rel"], str(ovl["seg_word_listed"]).lower(), ovl["off_word_rel"],
               str(ovl["off_word_listed"]).lower()),
            "- table descents (not globally sorted): %d; entries >= codesz: %d"
            % (ovl["table_descents"], ovl["table_entries_beyond_codesz"]),
        ]
    lines += ["", "## START entry and copy (bytes; MZ nreloc = %d)" % ent["nreloc"], ""]
    lines.append("- entry CS:IP `%04X:%04X` at file `0x%X`; CS:0 at file `0x%X`; entry sequence ok: %s"
                 % (ent["entry_cs"], ent["entry_ip"], ent["entry_file"], ent["cs0_file"],
                    str(ent["entry_sequence_ok"]).lower()))
    lines.append("- copy count CS:[0x06] = `0x%X` bytes, file block `%s`; dst word CS:[0x0C] = `0x%04X`; "
                 "dst if load = 0x0824 (quoted): `0x%04X`; copy entry = file `0x%X` (CS0:0x0038)"
                 % (ent["copy_count_bytes"], [hex(x) for x in ent["copy_block_file"]] if ent["copy_block_file"] else None,
                    ent["copy_dst_word_CS0C"], ent["copy_dst_if_load_quoted"], ent["copy_entry_file"]))
    lines += ["", "## Fixup-apply loops (START linear sweep)", ""]
    if not doc["fixup_apply_sites"]:
        lines.append("- none found")
    for r in doc["fixup_apply_sites"]:
        lines.append("- loop `lodsw` 0x%X, add 0x%X (es:[%s], %s), loop 0x%X; shape %s; delta chain %s"
                     % (r["lodsw"], r["add"], r["ptr_reg"], r["delta_reg"], r["loop"], r["shape"],
                        _fmt_chain(r["delta_chain"])))
        ctx = r["dos_read_context"]
        lines.append("  - DOS read before loop: %s; routine candidate start 0x%s, end 0x%s (%s)"
                     % (str(ctx.get("found")).lower(),
                        "%X" % r["routine_candidate"]["start"] if r["routine_candidate"]["start"] is not None else "?",
                        "%X" % r["routine_candidate"]["end"] if r["routine_candidate"]["end"] is not None else "?",
                        r["routine_candidate"].get("basis", "")))
    for m in doc["loop_closure_membership"]:
        roots = [k for k, v in sorted(m["in_closure"].items()) if v]
        lines.append("- loop 0x%X in direct-flow closure of: %s" % (m["loop"], ", ".join(roots) or "none of the named roots"))
    lines += ["", "## Writers and readers of the loader's DS words", ""]
    for key, row in doc["loader_words"].items():
        lines.append("- `%s` (%s): stores %s; reads %d"
                     % (key, row["meaning"],
                        ", ".join("0x%X `%s`" % (s["at"], s["text"]) for s in row["stores"]) or "none",
                        len(row["reads"])))
    es = doc["es_at_delta_store"]
    if es:
        lines.append("- ES at the store (0x%X): %s; ES source: %s"
                     % (es["store_at"], es["store_text"], es["es_source"]["reason"]))
    lines += ["", "## Direct-flow closures (bounded)", ""]
    for c in doc["closures"]["closures"]:
        lines.append("- root `%s` at file `0x%X`, block `[0x%X, 0x%X)`, limit %d: visited %d, stop %s; "
                     "far transfers not followed %d; indirect not followed %d; out-of-block targets %d; undecodable %d"
                     % (c["root"], c["file"], c["block"][0], c["block"][1], c["limit"], c["visited"],
                        c["stop_reason"], len(c["far_transfers_not_followed"]),
                        len(c["indirect_not_followed"]), len(c["out_of_block_targets"]), len(c["undecodable"])))
    lit = doc["loader_literal_check"]
    lines += ["", "## Byte-only checks (not reachability)", ""]
    lines.append("- loader literal under the routine-A window (%s): %s; hits START %s, GAME.OVR %s"
                 % (lit["literal"]["bytes"] if "literal" in lit else "-", lit["status"],
                    lit.get("hits_start"), lit.get("hits_gameovr")))
    eb = doc["ecl_literal_vs_window_b"]
    lines.append("- ECL literal 0x%04X:0x%04X vs routine-B window (live CS 0x%04X at file 0x%X): literal seg %s, agrees %s"
                 % (eb["ecl_literal_seg"], eb["ecl_literal_off"], eb["live_cs"], eb["window_base"],
                    "0x%04X" % eb["literal_seg_at_0x0AF8_expected"], str(eb["agrees"]).lower()))
    lines += ["", "## Verdict", ""]
    for k in ("fixup_apply_loop_found", "fixup_table_shaped_loop_with_dos_read",
              "seg_word_listed_in_overlay_fixup_table", "delta_chain_resolved",
              "es_at_delta_store_resolved", "delta_value_established", "loader_callers_established"):
        lines.append("- `%s`: %s" % (k, str(v[k]).lower()))
    for c in v["formula_candidates"]:
        lines.append("- candidate `%s`: %s (%s); if word = 0x0814 the delta is 0x%04X; conditional on %s"
                     % (c["id"], c["formula"], c["status"], c["value_if_word_is_0x0814_psp"], c["conditional_on"]))
    lines += ["", "## Not established", ""] + ["- %s" % x for x in doc["not_established"]]
    lines += ["", "## Not inferred", ""] + ["- %s" % x for x in v["not_inferred"]]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_fixup_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_ecl_fixup_probe_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--install", required=True, help="user-supplied PoR install folder (read-only)")
    ap.add_argument("-o", "--out", required=True, help="output folder (outside the install)")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match the pinned size/SHA-256 (not retail evidence)")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), out, allow_unpinned=args.allow_unpinned)
    except PorSourceError as exc:
        print("por_ecl_fixup_probe: error: %s" % exc, file=sys.stderr)
        return 2
    v = doc["verdict"]
    print("wrote %s and %s (static-probe-only, playable=false; fixup loops %d; seg listed %s; "
          "delta chain resolved %s; delta value established %s)"
          % (out / "por_ecl_fixup_probe.json", out / "por_ecl_fixup_probe_report.md",
             len(doc["fixup_apply_sites"]), str(v["seg_word_listed_in_overlay_fixup_table"]).lower(),
             str(v["delta_chain_resolved"]).lower(), str(v["delta_value_established"]).lower()))
    return code


if __name__ == "__main__":
    sys.exit(main())
