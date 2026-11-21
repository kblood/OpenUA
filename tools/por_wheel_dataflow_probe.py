#!/usr/bin/env python3
"""Pool of Radiance wheel routine: static dataflow probe (GAME.OVR 0x0AA9, stride-0x15 records).

Status: STATIC-PROBE-ONLY. playable: false. Read-only and stdlib-only. It reads the pinned retail
GAME.OVR and START.EXE (and, only if asked, one RAM dump through tools/por_overlay_group_map.py) and
writes only under data/work/. It never runs DOSBox, GameLink, codewheel.exe, or the game.

Every result is tagged with the layer it comes from:
  file_bytes          - what the pinned file bytes say, decoded linearly from a verified start;
  memory_present      - what a caller-named RAM dump holds, via the overlay group map (optional);
  reachability        - a static control-flow walk over the decoded bytes. It is NOT execution.

What it traces:
  1. Routine listing 0x0AA9..0x0D05 with each memory operand classified by its OPCODE (store, load,
     read, rmw), not by the disassembly text.
  2. Record addressing. DI is tracked from the stride idiom `mov dx,0x15 ; mul dx ; mov di,ax`
     (AX = index * 21), then through `add di,imm`, `mov di,imm`, and `lea di,[bp+d]`. Each DI-relative
     access under a known record base is reported as a field offset (record + disp).
  3. Writes to record fields 9..12. Searched in the routine and at every stride-idiom site found in
     either pinned file. Each site's window is decoded from a boundary-verified start.
  4. Pointer arguments pushed before each far call (push seg; push di), so the record string that
     reaches the far call at GAME.OVR 0x0CD3 is visible.
  5. The far-call target 0AF8:0C10. Its file-byte operand is checked, and its START.EXE 0xB886 shape
     is listed. The segment-to-START mapping is NOT derivable from file bytes; it is only
     memory-present when a dump is given (the overlay map does that check).
  6. A static CFG walk from 0x0AA9: is the 0x0CD3 call reachable, and is the loop tail 0x0CDC..0x0CF9
     reachable from the entry?
  7. Record-table location. The DS base is reported as not established (see the MZ fields).

Usage:
  python tools/por_wheel_dataflow_probe.py --install "PATH/TO/POOLRAD" -o data/work/por-wheel-dataflow-probe
  [--dump data/work/por-wheel-live-capture/ram-000000-100000.bin]

Exit 0 every static check holds; 1 a check fails (reported); 2 a named refusal (unpinned input, bad
output folder, or a dump the overlay map refuses).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402
import por_overlay_group_map as gm  # noqa: E402

SCHEMA = "openua.por-wheel-dataflow-probe"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_wheel_dataflow_probe.py"

PINS = {
    "GAME.OVR": {"size": 206105,
                 "sha256": "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614"},
    "START.EXE": {"size": 65231,
                  "sha256": "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd"},
}

ROUTINE_START = 0x0AA9       # GAME.OVR file offset of push bp (the prompt routine)
ROUTINE_END = 0x0D05         # exclusive: RETF at 0x0D04
FAR_SITE = 0x0CD3            # GAME.OVR file offset of the CALL FAR whose target is 0AF8:0C10
ENTRY_TARGET = (0x0AF8, 0x0C10)
TAIL_START, TAIL_END = 0x0CDC, 0x0D01   # the bytes after the unconditional JMP at 0x0CDA
START_TARGET = 0xB886        # START.EXE file offset the overlay map links to 235E:0C10
GROUP_DESCRIPTOR = 0x39E     # START.EXE offset of the accepted overlay group header
STRIDE = 0x15
FIELDS = (9, 10, 11, 12)
MAX_TARGET_INSNS = 40
MAX_WINDOW_INSNS = 40        # decoded after each verified stride-idiom start
PROLOGUE = bytes([0x55, 0x89, 0xE5])

SEG_OVERRIDE = {0x26: "es", 0x2E: "cs", 0x36: "ss", 0x3E: "ds"}
PUSH_SEG = {0x06: "es", 0x0E: "cs", 0x16: "ss", 0x1E: "ds"}
CALL_FLOWS = ("call", "call_far", "indirect_call", "indirect_callf")
DI_MEM = re.compile(r"\[di(?:([+-])(\d+))?\]")

CLAIMS = {
    "file_bytes": "pinned GAME.OVR / START.EXE bytes, decoded linearly from a stated start",
    "memory_present": "bytes present in a caller-named RAM dump (only with --dump); not execution",
    "reachability": "static CFG walk over decoded bytes; NOT executed, NOT run-time evidence",
}

NOT_ESTABLISHED = [
    "the DS value (DGROUP paragraph) the routine runs with; the MZ header has no relocation records "
    "(e_crlc = 0), so the record table cannot be placed in the file image from relocations",
    "whether the 13 x 21-byte record table is file-resident (static) or built at run time; no store "
    "into fields 9..12 is found at any stride-idiom site, but that is not proof of no writer",
    "the contents of any record; the bytes at record+2 are read as a Pascal string only by the call "
    "pattern, not by the record's meaning",
    "the segment-to-START mapping of 0AF8 (the loader's live segment); only a dump shows it",
    "what START.EXE 0xB886 returns or tests, beyond its static shape (see the overlay map doc)",
    "whether the byte compared against the input is the random index's record, at run time",
    "whether the routine is executed, which pass runs, or the value of the wheel's index at run time",
    "any answer to the wheel: nothing here derives an expected code word",
]


# --------------------------------------------------------------------------------------------
# Small byte helpers
# --------------------------------------------------------------------------------------------

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _u16(data: bytes, off: int) -> int:
    return struct.unpack_from("<H", data, off)[0]


def _s8(b: int) -> int:
    return b - 256 if b >= 128 else b


def check_pin(name: str, data: bytes) -> None:
    pin = PINS[name]
    if len(data) != pin["size"] or sha256(data) != pin["sha256"]:
        raise PorSourceError("%s does not match its pin (size or SHA-256); refusing" % name)


# --------------------------------------------------------------------------------------------
# Decoding helpers (linear sweep and opcode-based direction)
# --------------------------------------------------------------------------------------------

def linear(data: bytes, start: int, end: int, max_insns: Optional[int] = None):
    """Linear decode from `start` up to `end`. Returns (insns, decode_error or None)."""
    out, err, off = [], None, start
    while off < end and off < len(data) and (max_insns is None or len(out) < max_insns):
        try:
            ins = dec.decode(data, off)
        except dec.DecodeError as exc:
            err = {"off": off, "reason": exc.reason}
            break
        out.append(ins)
        off = ins.end
    return out, err


def direction(ins) -> str:
    """Memory-operand direction from the primary opcode byte (verified: 8A = load, 88 = store)."""
    op = ins.op
    reg = ins.modrm[1] if ins.modrm else None
    if op in (0x88, 0x89, 0xC6, 0xC7, 0x8F):
        return "store"
    if op in (0x8A, 0x8B):
        return "load"
    if op in (0x84, 0x85, 0x38, 0x39, 0x3A, 0x3B, 0xC4, 0xC5):
        return "read"
    if op in (0x86, 0x87):
        return "rmw"
    if op in (0x80, 0x81, 0x83):
        return "read" if reg == 7 else "rmw"          # /7 is CMP; the others write
    if op in (0xFE, 0xFF):
        return "rmw" if reg in (0, 1) else "read"     # inc/dec write; push/call/jmp read
    if op in (0xF6, 0xF7):
        return "rmw" if reg in (2, 3) else "read"     # not/neg write; test/mul/div read
    if op in (0xC0, 0xC1, 0xD0, 0xD1, 0xD2, 0xD3):
        return "rmw"
    if op == 0x8D:
        return "address"
    if op < 0x40 and (op & 7) in (0, 1):
        return "rmw"                                  # ALU r/m, reg form
    if op < 0x40 and (op & 7) in (2, 3):
        return "load"                                 # ALU reg, r/m form
    return "other"


def di_disp(mem: Optional[str]) -> Optional[int]:
    """Displacement of a DI-based operand text such as [di+9] or [di]; None if not DI-based."""
    if not mem:
        return None
    m = DI_MEM.fullmatch(mem)
    if m is None:
        return None
    if m.group(1) is None:
        return 0
    return int(m.group(2)) if m.group(1) == "+" else -int(m.group(2))


def _seg_of(ins) -> str:
    seg = "ds"
    for p in ins.prefixes:
        if p in SEG_OVERRIDE:
            seg = SEG_OVERRIDE[p]
    return seg


def _di_text(di) -> str:
    if di[0] == "rec":
        return "rec+%d" % di[1]
    if di[0] == "const":
        return "const 0x%04x" % di[1]
    if di[0] == "bp":
        return "bp%+d" % di[1]
    return "unknown"


def track(insns) -> dict:
    """Straight-line DI tracking over a decoded sequence (branch targets are not merged)."""
    acc, ptrs, calls = [], [], []
    di = ("unk", 0)
    ax_rec = False
    prev = None
    seg_push = None
    pending: list = []
    for ins in insns:
        raw = ins.raw
        consume = ax_rec
        ax_rec = False
        d = di_disp(ins.mem)
        if d is not None:
            seg = _seg_of(ins)
            row = {"site": ins.off, "text": ins.text(), "dir": direction(ins), "seg": seg,
                   "di": _di_text(di)}
            if seg == "ds" and di[0] == "rec":
                row["field"] = di[1] + d
            acc.append(row)
        # pointer pushes: push <seg> ; push di  -> far pointer seg:DI
        if seg_push is not None and raw == b"\x57":
            ptr = {"site": prev.off, "seg": seg_push, "di": _di_text(di)}
            ptrs.append(ptr)
            pending.append(ptr)
        seg_push = PUSH_SEG.get(raw[0]) if len(raw) == 1 and raw[0] in PUSH_SEG else None
        # DI state
        if raw == b"\x8b\xf8":                                   # mov di,ax
            di = ("rec", 0) if consume else ("unk", 0)
        elif raw[:2] == b"\x81\xc7" and len(raw) == 4:            # add di,imm16
            di = ("rec", di[1] + _u16(raw, 2)) if di[0] == "rec" else ("unk", 0)
        elif raw[0] == 0xBF and len(raw) == 3:                    # mov di,imm16
            di = ("const", _u16(raw, 1))
        elif raw[:2] == b"\x8d\x7e" and len(raw) == 3:            # lea di,[bp+disp8]
            di = ("bp", _s8(raw[2]))
        elif raw == b"\x5f":                                      # pop di
            di = ("unk", 0)
        elif ins.flow in CALL_FLOWS:
            far = ("%04X:%04X" % ins.far) if ins.far is not None else None
            calls.append({"site": ins.off, "kind": ins.flow, "target": far,
                          "near_target": ins.target, "pointer_args": list(pending)})
            pending = []
            di = ("unk", 0)
        if raw == b"\xf7\xe2" and prev is not None and prev.raw == b"\xba\x15\x00":
            ax_rec = True                                          # AX = index * 0x15
        prev = ins
    return {"accesses": acc, "pointers": ptrs, "calls": calls}


def _flow_successors(ins):
    f = ins.flow
    if f in ("ret", "retf", "jmp_far", "indirect_jmp", "indirect_jmpf"):
        return []
    if f == "jmp":
        return [ins.target] if ins.target is not None else []
    if f == "jcc":
        return [t for t in (ins.target, ins.end) if t is not None]
    return [ins.end]


def reach(insns, entry: int) -> tuple[set, set]:
    """Static reachability over the linear instruction starts. Returns (reached, missing targets)."""
    by = {i.off: i for i in insns}
    seen, missing, work = set(), set(), [entry]
    while work:
        o = work.pop()
        if o in seen:
            continue
        if o not in by:
            missing.add(o)
            continue
        seen.add(o)
        work.extend(_flow_successors(by[o]))
    return seen, missing


# --------------------------------------------------------------------------------------------
# Stride-idiom census (both files), with boundary verification
# --------------------------------------------------------------------------------------------

def stride_sites(data: bytes) -> list[int]:
    """Offsets of `mov r16,0x15` followed within 5 bytes by `mul r16` (F7 E0+r)."""
    sites = []
    for i in range(len(data) - 6):
        if 0xB8 <= data[i] <= 0xBF and data[i + 1:i + 3] == bytes([STRIDE, 0x00]):
            r = data[i] - 0xB8
            for j in range(i + 3, i + 6):
                if j + 1 < len(data) and data[j] == 0xF7 and data[j + 1] == 0xE0 + r:
                    sites.append(i)
                    break
    return sites


def census(name: str, data: bytes) -> list[dict]:
    rows = []
    for s in stride_sites(data):
        first, _ = linear(data, s, s + 3, max_insns=1)
        verified = bool(first) and first[0].raw == data[s:s + 3]
        insns, err = linear(data, s, len(data), max_insns=MAX_WINDOW_INSNS)
        t = track(insns)
        rows.append({"file": name, "site": s, "boundary_verified": verified,
                     "decode_error": err,
                     "accesses": t["accesses"], "pointers": t["pointers"], "calls": t["calls"]})
    return rows


def store_candidates(data: bytes) -> list[dict]:
    """Byte-pattern only: store-like encodings with a DI base and disp 9..12. NOT attributed."""
    out = []
    for i in range(1, len(data) - 4):
        op = data[i]
        if op not in (0x88, 0x89, 0xC6, 0xC7, 0x80, 0x81, 0x83, 0xFE, 0xFF):
            continue
        m = data[i + 1]
        mod, reg, rm = m >> 6, (m >> 3) & 7, m & 7
        if rm != 5 or mod not in (1, 2):
            continue
        if mod == 1:
            disp = data[i + 2]
            width = 3
        else:
            disp = _u16(data, i + 2)
            width = 4
        if disp not in FIELDS:
            continue
        if op in (0x80, 0x81, 0x83) and reg == 7:
            continue
        if op in (0xC6, 0xC7) and reg != 0:
            continue
        if op in (0xFE, 0xFF) and reg not in (0, 1):
            continue
        out.append({"site": i, "op": "0x%02X" % op, "modrm": "0x%02X" % m, "disp": disp,
                    "width": width})
    return out


def far_callers(data: bytes, target: tuple) -> list[dict]:
    """Byte-pattern candidates for `9A off16 seg16` equal to the raw operand seg:off. NOT resolved."""
    pat = struct.pack("<HH", target[1], target[0])
    out = []
    for i in range(len(data) - 4):
        if data[i] == 0x9A and data[i + 1:i + 5] == pat:
            out.append({"site": i, "seg_raw": "0x%04X" % target[0]})
    return out


def ds_load_candidates(data: bytes) -> list[dict]:
    """`mov ax,imm16 ; mov ds,ax` candidates. Listed only; none is tied to this routine's DS."""
    out = []
    for i in range(len(data) - 4):
        if data[i] == 0xB8 and data[i + 3:i + 5] == b"\x8e\xd8":
            out.append({"site": i, "imm": "0x%04X" % _u16(data, i + 1)})
    return out


def mz_header(exe: bytes) -> dict:
    return {"signature": exe[:2].decode("ascii", "replace"),
            "relocation_count": _u16(exe, 6),
            "header_paragraphs": _u16(exe, 8),
            "reloc_table_offset": "0x%04X" % _u16(exe, 0x18),
            "ip": "0x%04X" % _u16(exe, 0x14), "cs": "0x%04X" % _u16(exe, 0x16),
            "ss": "0x%04X" % _u16(exe, 0x0E), "sp": "0x%04X" % _u16(exe, 0x10)}


# --------------------------------------------------------------------------------------------
# Far-call target (START.EXE 0xB886) and memory-present classification
# --------------------------------------------------------------------------------------------

def target_listing(exe: bytes, off: int) -> dict:
    """Shape of the far-call target. Leaf routine: no push bp frame (the bytes begin CLD)."""
    insns, err = linear(exe, off, len(exe), max_insns=MAX_TARGET_INSNS)
    stop = next((k for k, i in enumerate(insns) if i.flow in ("ret", "retf")), None)
    listing = insns[:stop + 1] if stop is not None else insns
    term = listing[-1] if listing else None
    retf_imm = None
    if term is not None and term.flow == "retf":
        retf_imm = _u16(term.raw, 1) if term.raw[0] == 0xCA else 0
    # Pascal string equality shape: a REP CMPSB before the RETF, with the RETF popping 8 bytes.
    shape = any(i.raw == b"\xf3\xa6" for i in listing) and retf_imm == 8
    return {"offset": "0x%05X" % off,
            "prologue_push_bp": exe[off:off + 3] == PROLOGUE,
            "bytes_first_16": exe[off:off + 16].hex(" "),
            "terminal": term.text() if term is not None else None,
            "terminal_flow": term.flow if term is not None else None,
            "retf_imm": retf_imm,
            "string_compare_shape": shape,
            "decode_error": err,
            "listing": [{"off": i.off, "bytes": exe[i.off:i.end].hex(" "), "text": i.text()}
                        for i in listing]}


def group_facts(ovr: bytes, exe: bytes, group_off: int) -> dict:
    """The prompt group's fixup words (file bytes), reusing the overlay map's static parser."""
    grp = gm.parse_descriptor(exe, ovr, group_off)
    fix = gm.read_fixups(ovr, grp)
    code = ovr[grp["fileofs"]:grp["fileofs"] + grp["codesz"]]
    sites, others = gm.far_call_sites(code, fix)
    seg_word_file = {(grp["fileofs"] + s["seg_word"]) for s in sites}
    return {"descriptor_offset": "0x%X" % grp["descriptor_offset"],
            "fileofs": "0x%X" % grp["fileofs"], "codesz": grp["codesz"],
            "fixup_count": len(fix),
            "far_call_seg_word_files": sorted(seg_word_file),
            "far_call_sites": sorted(grp["fileofs"] + s["site"] for s in sites),
            "non_far_fixup_count": len(others)}


def classify_memory_target(row: Optional[dict]) -> dict:
    """Map one overlay-map far-call row to a memory-present status. Pure; no inference beyond it."""
    if row is None:
        return {"status": "no-row", "start_offset": None}
    w = row.get("window") or {}
    status = w.get("status")
    hits = w.get("hits") or {}
    start_hits = hits.get("START.EXE", [])
    if status == "unique-START.EXE" and start_hits == ["0x%X" % START_TARGET]:
        return {"status": "memory-present-START-0xB886", "start_offset": "0x%X" % START_TARGET}
    if status == "unique-START.EXE":
        return {"status": "memory-present-other-START-offset", "start_offset": start_hits[0]}
    if status == "unique-GAME.OVR":
        return {"status": "memory-present-GAME.OVR-only", "start_offset": None}
    if status == "ambiguous":
        return {"status": "ambiguous", "start_offset": None}
    if status == "absent":
        return {"status": "absent", "start_offset": None}
    return {"status": "unresolved", "start_offset": None}


def memory_check(ovr: bytes, exe: bytes, dump_path: Path) -> dict:
    data = dump_path.read_bytes()
    try:
        base = gm.resolve_dump_base(dump_path.name, len(data), None)
        res = gm.analyze(ovr, exe, data, base, GROUP_DESCRIPTOR, dump_name=dump_path.name)
    except gm.Refusal as exc:
        raise PorSourceError("overlay map refused the dump: %s" % exc)
    row = None
    for r in res["far_call_sites"]:
        if int(r["site_file_offset"], 16) == FAR_SITE:
            row = r
            break
    out = {"dump": {"name": dump_path.name, "sha256": sha256(data), "base": "0x%X" % base},
           "group_base_linear": res["group"]["base_linear"],
           "far_call_row": row,
           "classification": classify_memory_target(row)}
    if row is not None:
        out["live_segment"] = row.get("seg_live")
    return out


# --------------------------------------------------------------------------------------------
# Main analysis
# --------------------------------------------------------------------------------------------

def analyze(ovr: bytes, exe: bytes, *, routine_start: int = ROUTINE_START,
            routine_end: int = ROUTINE_END, far_site: int = FAR_SITE,
            entry_target: tuple = ENTRY_TARGET, start_target: int = START_TARGET,
            tail: tuple = (TAIL_START, TAIL_END), group_off: Optional[int] = GROUP_DESCRIPTOR,
            dump: Optional[Path] = None) -> dict:
    insns, err = linear(ovr, routine_start, routine_end)
    by_off = {i.off: i for i in insns}
    routine_t = track(insns)
    reached, missing = reach(insns, routine_start)
    last = insns[-1] if insns else None

    # The stride idiom in GAME.OVR (census) and in START.EXE. Every hit is a candidate writer.
    cen_ovr = census("GAME.OVR", ovr)
    cen_exe = census("START.EXE", exe)
    all_census = cen_ovr + cen_exe
    # One row per (file, site): the routine and the census windows overlap, so a write seen from
    # several windows is listed once, with every window that reached it.
    writes_by_site: dict = {}
    sources = [("GAME.OVR", "routine", routine_t["accesses"])]
    sources += [(c["file"], "census 0x%05X" % c["site"], c["accesses"]) for c in all_census]
    for fname, where, accs in sources:
        for a in accs:
            if a.get("seg") == "ds" and a.get("field") in FIELDS and a["dir"] in ("store", "rmw"):
                key = (fname, a["site"])
                row = writes_by_site.setdefault(key, dict(a, file=fname, where=[]))
                row["where"].append(where)
    writes = [writes_by_site[k] for k in sorted(writes_by_site)]

    far_insn = by_off.get(far_site)
    far_ok = (far_insn is not None and far_insn.flow == "call_far"
              and far_insn.far == entry_target)
    far_args = next((c["pointer_args"] for c in routine_t["calls"] if c["site"] == far_site), [])

    tgt = target_listing(exe, start_target)
    if group_off is None:
        grp, seg_word_files = None, set()
    else:
        try:
            grp = group_facts(ovr, exe, group_off)
        except gm.Refusal as exc:
            raise PorSourceError("prompt group refused: %s" % exc)
        seg_word_files = set(grp["far_call_seg_word_files"])
    callers = ([dict(c, file="GAME.OVR", in_prompt_group_fixups=(c["site"] + 3) in seg_word_files)
                for c in far_callers(ovr, entry_target)]
               + [dict(c, file="START.EXE", in_prompt_group_fixups=False)
                  for c in far_callers(exe, entry_target)])
    # Branches from OUTSIDE the tail into it (the tail's own internal branch is not an entry).
    targets_into_tail = sorted(
        {i.off for i in insns if i.flow in ("jcc", "jmp") and i.target is not None
         and tail[0] <= i.target < tail[1] and not (tail[0] <= i.off < tail[1])})

    memory = None
    if dump is not None:
        memory = memory_check(ovr, exe, dump)

    checks = {
        "routine_decode_clean": err is None and last is not None and last.end == routine_end,
        "routine_prologue": ovr[routine_start:routine_start + 3] == PROLOGUE,
        "routine_ends_retf": last is not None and last.flow == "retf",
        "far_site_is_entry_target": far_ok,
        "far_site_statically_reachable": far_site in reached,
        "target_string_compare_shape": tgt["string_compare_shape"],
        "far_site_seg_word_is_group_fixup": (far_site + 3) in seg_word_files,
        "census_stride_sites_inside_routine": all(
            routine_start <= c["site"] < routine_end for c in cen_ovr),
        "census_boundaries_verified": all(c["boundary_verified"] for c in all_census),
    }
    doc = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
        "playable": False, "claims": dict(CLAIMS),
        "inputs": {"GAME.OVR": {"size": len(ovr), "sha256": sha256(ovr)},
                   "START.EXE": {"size": len(exe), "sha256": sha256(exe)}},
        "routine": {"start": "0x%05X" % routine_start, "end_exclusive": "0x%05X" % routine_end,
                    "decode_error": err,
                    "listing": [{"off": i.off, "bytes": ovr[i.off:i.end].hex(" "), "text": i.text(),
                                 "dir": direction(i) if i.mem is not None else None}
                                for i in insns]},
        "record_accesses_routine": routine_t["accesses"],
        "pointer_args_at_far_site": far_args,
        "record_field_writes": writes,
        "stride_census": {"GAME.OVR": cen_ovr, "START.EXE": cen_exe},
        "store_candidates_disp_9_12": {"GAME.OVR": store_candidates(ovr),
                                       "START.EXE": store_candidates(exe),
                                       "attributed": False},
        "far_call_target": {
            "raw_operand": "0x%04X:0x%04X" % entry_target,
            "far_site": "0x%05X" % far_site,
            "static_resolution": "not established from file bytes (loader-assigned segment)",
            "start_offset": "0x%05X" % start_target,
            "start_listing": tgt,
            "callers_of_0AF8_0C10_byte_candidates": callers,
        },
        "cfg": {"entry": "0x%05X" % routine_start,
                "reached_site_count": len(reached),
                "missing_branch_targets": sorted(missing),
                "far_site_reached": far_site in reached,
                "tail_reached": sorted(o for o in reached if tail[0] <= o < tail[1]),
                "branches_into_tail": ["0x%05X" % o for o in targets_into_tail],
                "unreached_linear_sites": [i.off for i in insns if i.off not in reached]},
        "record_table": {
            "index_source": "AL = [bp-42] (stored after CALL 0AF8:11C0, argument 13)",
            "stride_idiom": "mov dx,0x15 ; mul dx ; mov di,ax  (DI = index*21, no base)",
            "base_in_routine": "DS:0 with the caller's DS (value not established)",
            "second_base_in_start": "START.EXE 0x1291: add di,0x10A7 before a Pascal append "
                                    "(a different base; relation to the first table not established)",
            "mz": mz_header(exe),
            "ds_load_candidates_b8_8ed8": {"GAME.OVR": ds_load_candidates(ovr),
                                           "START.EXE": ds_load_candidates(exe)},
            "static_or_constructed": "not established",
        },
        "prompt_group": grp,
        "memory_present": memory,
        "checks": checks,
        "not_established": list(NOT_ESTABLISHED),
    }
    return doc


# --------------------------------------------------------------------------------------------
# Files, CLI, output
# --------------------------------------------------------------------------------------------

def find_files(install: Path) -> tuple[Optional[Path], Optional[Path]]:
    for base in (install, install / "POOLRAD"):
        g, s = base / "GAME.OVR", base / "START.EXE"
        if g.is_file() and s.is_file():
            return g, s
    return None, None


def probe(install: Path, dump: Optional[Path]) -> tuple[dict, int]:
    g, s = find_files(install)
    if g is None:
        raise PorSourceError("GAME.OVR and START.EXE not found under %s" % install)
    ovr, exe = g.read_bytes(), s.read_bytes()
    check_pin("GAME.OVR", ovr)
    check_pin("START.EXE", exe)
    doc = analyze(ovr, exe, dump=dump)
    doc["pinned_inputs"] = True
    return doc, (0 if all(doc["checks"].values()) else 1)


def render_report(doc: dict) -> str:
    lines = ["# PoR wheel routine: static dataflow probe", "",
             "Status: static-probe-only. playable: false. Retail bytes only.", "",
             "Claim layers: file bytes (decoded from a stated start), memory-present (only with a dump),"
             " reachability (a static walk, not execution).", "",
             "## Checks", ""]
    lines += ["- %s: %s" % (k, v) for k, v in doc["checks"].items()]
    rt = doc["routine"]
    lines += ["", "## Routine listing (%s to %s, file bytes)" % (rt["start"], rt["end_exclusive"]), "",
              "The Bytes column is authoritative. The instruction text is the decoder's coarse rendering "
              "(for example `mov r5` is `mov bp,sp`); the Mem dir comes from the opcode byte.", "",
              "| Offset | Bytes | Instruction | Mem dir |", "| --- | --- | --- | --- |"]
    lines += ["| 0x%05X | %s | %s | %s |" % (r["off"], r["bytes"], r["text"], r["dir"] or "")
              for r in rt["listing"]]
    lines += ["", "## Pointer arguments pushed before the far site (DI-tracked)", ""]
    lines += ["- 0x%05X push %s; DI %s" % (p["site"], p["seg"], p["di"])
              for p in doc["pointer_args_at_far_site"]]
    lines += ["", "## Record accesses in the routine (DI-tracked)", ""]
    lines += ["- 0x%05X %s: %s, field %s (DI %s)"
              % (a["site"], a["text"], a["dir"], a.get("field", "n/a"), a["di"])
              for a in doc["record_accesses_routine"]]
    lines += ["", "## Writes to record fields 9..12", ""]
    lines += ["- none" if not doc["record_field_writes"] else
              "- " + "; ".join("0x%05X %s" % (w["site"], w["text"]) for w in doc["record_field_writes"])]
    lines += ["", "## Stride-idiom census", ""]
    for c in doc["stride_census"]["GAME.OVR"] + doc["stride_census"]["START.EXE"]:
        recs = ["0x%05X %s %s" % (a["site"], a["text"], a["dir"] + (" field %d" % a["field"] if "field" in a else ""))
                for a in c["accesses"] if "di" in a and a.get("di", "").startswith("rec")]
        ptrs = ["push %s DI %s (site 0x%05X)" % (p["seg"], p["di"], p["site"]) for p in c["pointers"]]
        lines.append("- %s 0x%05X (verified %s): %s; pointers: %s"
                     % (c["file"], c["site"], c["boundary_verified"],
                        "; ".join(recs) or "no record-relative access", "; ".join(ptrs) or "none"))
    ft = doc["far_call_target"]
    lines += ["", "## Far call and target (file bytes; memory-present only with a dump)", "",
              "- site %s calls %s; static segment resolution: %s" % (ft["far_site"], ft["raw_operand"],
                                                                     ft["static_resolution"]),
              "- START.EXE %s: leaf (push bp frame: %s), string-compare shape (REP CMPSB + RETF 8): %s, "
              "terminal %s" % (ft["start_offset"], ft["start_listing"]["prologue_push_bp"],
                               ft["start_listing"]["string_compare_shape"], ft["start_listing"]["terminal"]),
              "- 0x%05X is a group fixup segment word: %s; prompt group file offset %s, codesz %d, "
              "%d fixup words" % (int(ft["far_site"], 16) + 3, doc["checks"]["far_site_seg_word_is_group_fixup"],
                                  doc["prompt_group"]["fileofs"], doc["prompt_group"]["codesz"],
                                  doc["prompt_group"]["fixup_count"]),
              "- 0AF8:0C10 call sites by byte pattern (any file): %d total, %d in the prompt group's fixups"
              % (len(ft["callers_of_0AF8_0C10_byte_candidates"]),
                 sum(1 for c in ft["callers_of_0AF8_0C10_byte_candidates"] if c["in_prompt_group_fixups"]))]
    lines += ["", "## Static CFG from the entry", ""]
    cfg = doc["cfg"]
    lines += ["- reached linear sites: %d; far site reached: %s; tail reached: %s"
              % (cfg["reached_site_count"], cfg["far_site_reached"], cfg["tail_reached"] or "none"),
              "- branches into the tail: %s" % (", ".join(cfg["branches_into_tail"]) or "none"),
              "- linear sites not reached: %s" % (", ".join("0x%05X" % o for o in cfg["unreached_linear_sites"])
                                                 or "none")]
    rtab = doc["record_table"]
    lines += ["", "## Record table", "",
              "- stride idiom: %s" % rtab["stride_idiom"],
              "- DS base: not established (MZ relocation count %d)" % rtab["mz"]["relocation_count"],
              "- static or constructed: %s" % rtab["static_or_constructed"]]
    if doc["memory_present"]:
        mp = doc["memory_present"]
        lines += ["", "## Memory-present (dump, overlay-map check)", "",
                  "- dump %s base %s; far-call status: %s"
                  % (mp["dump"]["name"], mp["dump"]["base"], mp["classification"]["status"])]
    lines += ["", "## Not established", ""] + ["- " + n for n in doc["not_established"]]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_wheel_dataflow_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_wheel_dataflow_probe_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--install", required=True, help="PoR install folder (or its POOLRAD subfolder)")
    ap.add_argument("-o", "--out", required=True, help="output folder under data/work/")
    ap.add_argument("--dump", help="optional RAM dump ram-LO-HI.bin, read-only (memory-present check)")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), Path(args.dump) if args.dump else None)
    except PorSourceError as e:
        print("refused: %s" % e, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("wrote %s (checks: %s)" % (out, "all ok" if code == 0 else "some failed"))
    return code


if __name__ == "__main__":
    sys.exit(main())
