#!/usr/bin/env python3
"""Pool of Radiance: caller/entry path into the overlay fixup routine, and ES at its delta store.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false, mappings: [], no events.

Question (narrow): can START.EXE's own bytes establish
  (a) the caller / entry path into the loader at START file 0xA97E (the routine whose fixup loop
      adds DI = word[DS:0x4422] + 0x10 to the GAME.OVR fixup words), and
  (b) the value of ES at the sole DS-direct store ``mov [0x4422],es`` at file 0xAC7B?

Builds on tools/por_ecl_fixup_probe.py (imported read-only: linear sweep, DS-direct writers and
readers, the fixup-loop shape). That probe found the loop and the delta's form; this one asks where
the loop is entered from and what ES is there.

Every file offset is a file offset in START.EXE (MZ image base 0x200). A ``seg:off`` pair is
written as seg:off and its file position is never assumed; each candidate position is labelled by
the model that produced it:

  * CONTIG   a paragraph-aligned, contiguous DOS load of the image. For a code address seg:off,
             the file offset F satisfies F mod 16 == off mod 16, whatever seg is (the load segment
             cancels). This is checked as a residue law and needs no runtime value.
  * WINDOW   the runtime-quoted routine placements used by tools/por_ecl_fixup_probe.py
             (runtime 12C6:0000 = file 0xA716; runtime 131C:0000 = file 0xAC76). These are QUOTED
             from earlier runtime capture, not derived from bytes.

Named chain under test (all offsets are file offsets; bytes are checked in ``NAMED``):

  1. install      0xA7CB mov [0x8504],0x0268 ; 0xA7D1 mov [0x8506],cs   (far pointer, offset 0x268)
                  0xA7E9 mov dx,0x02E6 ; 0xA7EE mov ax,253Fh ; 0xA7F1 int 21h   (INT 3Fh vector)
  2. INT 3Fh      vector CS:0x02E6 -> handler at 0xA9FC (window)
  3. handler      0xAA0D les bx,[bp+2] (ES = interrupted CS) ; 0xAA2A call near 0xAA4E
  4. helper H     0xAA4E ... 0xAABE push es ; 0xAABF push es ; 0xAAC0 callf [0x8504]
  5. loader       CS:0x0268 = 0xA97E (window): ss mov es,[bx+4] takes the pushed ES as its argument

Verdict fields (never promoted here without a closed, model-independent chain):

  * loader_target_established_by_bytes  false: the segment origin of routine A is quoted. Under a
                                        contiguous load the pointer offset 0x268 addresses a file
                                        offset = 8 (mod 16); the loader's bytes start at 0xA97E = E (mod 16),
                                        so the loader is not the contiguous target (see residue law)
  * loader_callers_established         false: the chain's first hop (the install routine's own entry)
                                        and the INT 3Fh raiser are not closed in the bytes
  * es_at_b_store_established           false: the store's routine has no byte-level entry edge
  * psp_candidate                       hypothesis only; the bytes give ES = D after the entry copy
  * delta_value_established             always false here (needs a runtime ES or [0x4422])

Usage
  python3 tools/por_ecl_fixup_entry_probe.py --install "PATH/TO/POOLRAD" \\
      -o data/work/por-ecl-fixup-entry-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_fixup_entry_probe.json       schema openua.por-ecl-fixup-entry-probe, playable: false
  por_ecl_fixup_entry_probe_report.md  the facts, the models, the blocking evidence

Exit codes
  0  ES at the store is established AND the delta value is established (never true today)
  1  output written; the question is open (the expected result on retail bytes)
  2  named refusal: bad install, a file not matching its pin (without --allow-unpinned), or
     unsafe output location
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_farcall_resolve as frs  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402
import por_ecl_fixup_probe as fx  # noqa: E402  (read-only reuse: sweep, writers/readers)

SCHEMA = "openua.por-ecl-fixup-entry-probe"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_ecl_fixup_entry_probe.py"

IMAGE_BASE = 0x200                  # START image base (cparhdr 0x20)
PSP_QUOTED = 0x0814                 # runtime capture (docs/por-int3f-runtime-capture.md, via the fixup probe)
LOAD_SEG_QUOTED = 0x0824            # PSP + 0x10; entry CS 0x1796 less file entry CS 0x0F72

# Runtime-quoted routine placements (WINDOW model). Runtime segment -> file offset of its offset 0.
# Quoted from the fixup probe's runtime notes; NOT derived from the bytes.
WINDOW_ORIGINS_QUOTED = {0x12C6: 0xA716, 0x131C: 0xAC76}

LOADER = 0xA97E
LOADER_PRE_RET = 0xA97D
HANDLER = 0xA9FC
HANDLER_LES = 0xAA0D
HANDLER_CALL_A = 0xAA19
HANDLER_CALL_B = 0xAA2A
H_ENTRY = 0xAA4E
H_CALLF = 0xAAC0
H_PUSH_ES_ARG = 0xAABE
H_POP_ES = 0xAAB6
H_PUSH_ES_FRAME = 0xAA67
DISPATCH_DEFAULT_CALLF = 0xAA40
INSTALL_PTR_OFF = 0xA7CB
INSTALL_PTR_SEG = 0xA7D1
INSTALL_DEFAULT_OFF = 0xA7DE
INSTALL_DEFAULT_SEG = 0xA7E4
INSTALL_VECTOR_DX = 0xA7E9
INSTALL_INT21 = 0xA7EE
B_PRE_RET = 0xAC74
B_ENTRY = 0xAC76
B_STORE = 0xAC7B
B_PTR_OFF = 0xACAD
B_PTR_SEG = 0xACB3
B_CALLF_1 = 0xB02D
B_CALLF_2 = 0xB039
STUB_206 = 0x206
ENTRY_FILE = 0xF932
COPY_CS0 = 0xF920
COPY_ENTRY = 0xF958
TAIL_BX0 = 0xFA15
TAIL_JMPF = 0xFA1E
ECL_CALL_OVR = 0x0E63B
DELTA_BASE_DISP = 0x4422
VECTOR_INT3F_OFF = 0x0FC            # IVT offset of INT 3Fh (3Fh * 4); runtime check only

# (name, file offset, expected bytes, file: "start" or "ovr")
NAMED = [
    ("loader_pre_ret", LOADER_PRE_RET, "c3", "start"),
    ("loader_entry_mov_bx_sp", LOADER, "8b dc", "start"),
    ("loader_ss_mov_es_bx4", LOADER + 2, "36 8e 47 04", "start"),
    ("handler_prologue", HANDLER, "55 8b ec 50 53", "start"),
    ("handler_les_bx_bp2", HANDLER_LES, "c4 5e 02", "start"),
    ("handler_call_H_a", HANDLER_CALL_A, "e8 32 00", "start"),
    ("handler_call_H_b", HANDLER_CALL_B, "e8 21 00", "start"),
    ("H_entry", H_ENTRY, "ff 06 e0 43", "start"),
    ("H_push_es_frame", H_PUSH_ES_FRAME, "06", "start"),
    ("H_pop_es", H_POP_ES, "07", "start"),
    ("H_push_es_arg_1", H_PUSH_ES_ARG, "06", "start"),
    ("H_push_es_arg_2", H_PUSH_ES_ARG + 1, "06", "start"),
    ("H_callf_8504", H_CALLF, "ff 1e 04 85", "start"),
    ("dispatch_default_callf_43F0", DISPATCH_DEFAULT_CALLF, "ff 1e f0 43", "start"),
    ("install_mov_ptr_off_8504", INSTALL_PTR_OFF, "c7 06 04 85 68 02", "start"),
    ("install_mov_ptr_seg_8506_cs", INSTALL_PTR_SEG, "8c 0e 06 85", "start"),
    ("install_mov_default_off_43F0", INSTALL_DEFAULT_OFF, "c7 06 f0 43 e5 02", "start"),
    ("install_mov_default_seg_43F2_cs", INSTALL_DEFAULT_SEG, "8c 0e f2 43", "start"),
    ("install_mov_dx_vector", INSTALL_VECTOR_DX, "ba e6 02", "start"),
    ("install_int21_AX_253F", INSTALL_INT21, "b8 3f 25 cd 21", "start"),
    ("B_pre_ret", B_PRE_RET, "c3", "start"),
    ("B_entry_mov_dx_c7c", B_ENTRY, "ba 7c 0c 8e da", "start"),
    ("B_store_mov_4422_es", B_STORE, "8c 06 22 44", "start"),
    ("B_mov_ptr_off_4414", B_PTR_OFF, "c7 06 14 44 a9 00", "start"),
    ("B_mov_ptr_seg_4416_cs", B_PTR_SEG, "8c 0e 16 44", "start"),
    ("entry_mov_ax_es", ENTRY_FILE, "8c c0 05 10 00", "start"),
    ("tail_mov_bx_0", TAIL_BX0, "bb 00 00", "start"),
    ("tail_cs_jmpf_bx", TAIL_JMPF, "2e ff 2f", "start"),
    ("stub_206_callf_0AF8_0000", STUB_206, "9a 00 00 f8 0a", "start"),
    ("ecl_call_gameovr_0E63B", ECL_CALL_OVR, "9a 3f 02 f8 0a", "ovr"),
]

CHAIN_SITES = ("loader_entry_mov_bx_sp", "loader_ss_mov_es_bx4", "handler_les_bx_bp2",
               "handler_call_H_b", "H_callf_8504", "install_mov_ptr_off_8504",
               "install_mov_ptr_seg_8506_cs", "install_mov_dx_vector", "install_int21_AX_253F")

REG16 = ("ax", "cx", "dx", "bx", "sp", "bp", "si", "di")
SEG_ES = 0x26


def _u16(data: bytes, off: int) -> int:
    return struct.unpack_from("<H", data, off)[0]


def _dec(data: bytes, off: int) -> Optional[dec.Insn]:
    if off < 0 or off >= len(data):
        return None
    try:
        return dec.decode(data, off)
    except Exception:  # noqa: BLE001 - an undecodable byte is reported as such
        return None


def _want(hexs: str) -> bytes:
    return bytes.fromhex(hexs)


# ---------------------------------------------------------------------------------------------
# 1. Named sites: bytes, and whether a decoded instruction starts exactly there
# ---------------------------------------------------------------------------------------------

def named_sites(start: bytes, ovr: bytes, sweep_starts: set[int]) -> list[dict]:
    rows = []
    for name, off, hexs, where in NAMED:
        blob = ovr if where == "ovr" else start
        want = _want(hexs)
        got = blob[off:off + len(want)]
        rows.append({
            "name": name,
            "file": where,
            "offset": off,
            "expected": hexs,
            "actual": got.hex(" "),
            "ok": got == want,
            "instruction_boundary": (off in sweep_starts) if where == "start" else None,
        })
    return rows


def imm_of_store(start: bytes, at: int) -> Optional[dict]:
    """A ``mov [disp16], imm16`` (C7 06) or ``mov dx, imm16`` (BA) at ``at``, read from the bytes."""
    if start[at:at + 2] == b"\xc7\x06":
        return {"disp": _u16(start, at + 2), "imm": _u16(start, at + 4), "kind": "mov-mem-imm"}
    if start[at:at + 1] == b"\xba":
        return {"disp": None, "imm": _u16(start, at + 1), "kind": "mov-dx-imm"}
    return None


# ---------------------------------------------------------------------------------------------
# 2. Far pointers and the CONTIG residue law
# ---------------------------------------------------------------------------------------------

def pointer_edges(start: bytes) -> list[dict]:
    """The far pointers the chain builds, with offset and segment source read from the bytes.

    The segment word of each pointer is ``mov [seg_disp], cs`` at the site given, so its value is
    the CS of the code that runs the store (a runtime value, origin not in the bytes). Each edge's
    WINDOW target is the quoted origin of that routine plus the offset."""
    out = []

    def add(eid, set_off_at, seg_at, callf_at, routine, seg_disp, off_disp, note):
        imm = imm_of_store(start, set_off_at)
        disp_ok = imm is not None and (off_disp is None or imm["disp"] == off_disp)
        seg_ok = start[seg_at:seg_at + 1] == b"\x8c"
        origin = WINDOW_ORIGINS_QUOTED[{"A": 0x12C6, "B": 0x131C}[routine]]
        off = imm["imm"] if imm else None
        out.append({
            "id": eid,
            "set_offset_at": set_off_at,
            "seg_store_at": seg_at,
            "callf_at": callf_at,
            "routine": routine,
            "store_bytes_ok": bool(disp_ok and seg_ok),
            "offset_imm": off,
            "seg_disp": seg_disp,
            "seg_source": "CS of the code at %s (runtime value; origin not in the bytes)" % hex(seg_at),
            "window_routine_origin": origin,
            "window_target": (origin + off) if off is not None else None,
            "contig_target": None,
            "contig_note": "CONTIG needs the origin of the CS value at the store; not in the bytes",
            "note": note,
        })

    add("loader_8504", INSTALL_PTR_OFF, INSTALL_PTR_SEG, H_CALLF, "A", 0x8506, 0x8504,
        "far pointer read by H at 0xAAC0; target is the loader")
    add("default_43F0", INSTALL_DEFAULT_OFF, INSTALL_DEFAULT_SEG, DISPATCH_DEFAULT_CALLF, "A",
        0x43F2, 0x43F0, "default INT 3Fh dispatch, written only if [43F0]|[43F2] == 0 (0xA7D5)")
    add("dispatch_4414", B_PTR_OFF, B_PTR_SEG, B_CALLF_1, "B", 0x4416, 0x4414,
        "second far pointer; its callf sites are 0xB02D and 0xB039 (second site not modelled)")
    # INT 3Fh vector: offset from the immediate at 0xA7E9; segment is the CS at 0xA7EE (routine A)
    v = imm_of_store(start, INSTALL_VECTOR_DX)
    out.append({
        "id": "int3f_vector",
        "set_offset_at": INSTALL_VECTOR_DX,
        "seg_store_at": INSTALL_INT21,
        "callf_at": None,
        "routine": "A",
        "store_bytes_ok": v is not None and start[INSTALL_INT21:INSTALL_INT21 + 3] == b"\xb8\x3f\x25",
        "offset_imm": v["imm"] if v else None,
        "seg_disp": None,
        "seg_source": "CS of the install code (DS=CS by push cs/pop ds, DX=offset): runtime value",
        "window_routine_origin": WINDOW_ORIGINS_QUOTED[0x12C6],
        "window_target": WINDOW_ORIGINS_QUOTED[0x12C6] + (v["imm"] if v else 0),
        "contig_target": None,
        "contig_note": "CONTIG needs the origin of the CS value at the install; not in the bytes",
        "note": "INT 3Fh vector, set by DOS AH=25h; handler at the window target",
    })
    return out


def residue_rows(start: bytes, edges: list[dict]) -> list[dict]:
    """The CONTIG residue law: F mod 16 must equal off mod 16 for any paragraph-aligned load.

    Control row: the entry CS:IP 0F72:0012 (file 0xF932), which the bytes fix and the law must match.
    Each other row is a window target against the offset the bytes give it."""
    rows = [{"label": "control: entry CS:IP (F72:0012)", "kind": "control", "file": ENTRY_FILE,
             "offset": _u16(start, 0x14), "consistent": (ENTRY_FILE % 16) == (_u16(start, 0x14) % 16)}]
    for e in edges:
        if e["window_target"] is None or e["offset_imm"] is None:
            continue
        F = e["window_target"]
        off = e["offset_imm"]
        rows.append({"label": e["id"], "kind": "pointer-window", "file": F, "offset": off,
                     "consistent": (F % 16) == (off % 16)})
    return rows


# ---------------------------------------------------------------------------------------------
# 3. Edges into the targets (near, far literal, pointer)
# ---------------------------------------------------------------------------------------------

def near_edges(start: bytes, sweep: list[dec.Insn], targets: set[int]) -> dict:
    decoded = []
    for i in sweep:
        if i.flow in ("jcc", "jmp", "call") and i.target in targets:
            decoded.append({"at": i.off, "flow": i.flow, "target": i.target, "bytes": i.raw.hex(" ")})
    raw = []
    for o in range(IMAGE_BASE, len(start) - 2):
        op = start[o]
        if op in (0xE8, 0xE9, 0xEB) and o + 3 <= len(start):
            if op == 0xEB:
                tgt = o + 2 + struct.unpack_from("<b", start, o + 1)[0]
            else:
                tgt = o + 3 + struct.unpack_from("<h", start, o + 1)[0]
            if tgt in targets:
                raw.append({"at": o, "op": "%02x" % op, "target": tgt})
    return {"decoded_at_boundary": decoded, "raw_pattern_candidates": raw}


def far_literal_edges(start: bytes, ovr: bytes, sweep_starts: set[int]) -> dict:
    """Every 9A literal in START and GAME.OVR (byte pattern at every offset), with both models.

    CONTIG (START only): file = 0x200 + seg*16 + off. The literal seg is link-relative, relocated by
    the load segment (the entry's relocation pass adds L to seg words), so this is L-independent.
    WINDOW (START only): runtime seg = seg + L; file = quoted origin + off for the two quoted segs.
    GAME.OVR literals are overlay-relative (their seg words are fixed by the overlay fixup delta, which
    is not in the bytes), so they are listed without a START target."""
    start_rows, ovr_rows = [], []
    for o in range(IMAGE_BASE, len(start) - 4):
        if start[o] == 0x9A:
            off, seg = struct.unpack_from("<HH", start, o + 1)
            contig = IMAGE_BASE + seg * 16 + off
            run = (seg + LOAD_SEG_QUOTED) & 0xFFFF
            win = (WINDOW_ORIGINS_QUOTED[run] + off) if run in WINDOW_ORIGINS_QUOTED else None
            start_rows.append({"at": o, "literal": "%04x:%04x" % (seg, off), "decoded": o in sweep_starts,
                               "contig_file": contig, "window_runtime_seg": "%04x" % run,
                               "window_file": win})
    for o in range(0, len(ovr) - 4):
        if ovr[o] == 0x9A:
            off, seg = struct.unpack_from("<HH", ovr, o + 1)
            ovr_rows.append({"at": o, "literal": "%04x:%04x" % (seg, off)})
    return {"start": start_rows, "gameovr_count": len(ovr_rows), "gameovr_sites": ovr_rows}


def edges_summary(start: bytes, ovr: bytes, sweep: list[dec.Insn], sweep_starts: set[int]) -> dict:
    targets = {LOADER, B_ENTRY, B_STORE, STUB_206, HANDLER, H_ENTRY}
    near = near_edges(start, sweep, targets)
    far = far_literal_edges(start, ovr, sweep_starts)
    by_target: dict[str, dict] = {}
    for name, t in (("loader", LOADER), ("B_entry", B_ENTRY), ("B_store", B_STORE), ("stub_206", STUB_206),
                    ("handler", HANDLER), ("H_entry", H_ENTRY)):
        contig = [r for r in far["start"] if r["contig_file"] == t]
        window = [r for r in far["start"] if r["window_file"] == t]
        by_target[name] = {
            "file": t,
            "near_decoded": [r for r in near["decoded_at_boundary"] if r["target"] == t],
            "near_raw_candidates": [r for r in near["raw_pattern_candidates"] if r["target"] == t],
            "far_literal_contig": contig,
            "far_literal_window": window,
        }
    return {"targets": by_target, "near_all": near, "far_literal_start_count": len(far["start"]),
            "far_literal_start_decoded": sum(1 for r in far["start"] if r["decoded"]),
            "far_literal_gameovr_count": far["gameovr_count"]}


# ---------------------------------------------------------------------------------------------
# 4. Closures (bounded, with named pointer/literal edges added under a stated model)
# ---------------------------------------------------------------------------------------------

def closure(start: bytes, root: int, block: Optional[tuple], extra: dict, limit: int = 20000) -> dict:
    """Direct flow from ``root``. ``extra`` maps a far-call site (9A or FF /3) to its file target,
    under a named model; those edges are followed as calls. Stops at ret/retf."""
    lo, hi = block if block else (IMAGE_BASE, len(start))
    seen: set[int] = set()
    work = [root]
    far_unfollowed: list[int] = []
    indirect_unfollowed: list[int] = []
    followed_extra: list[int] = []
    stop = "exhausted"
    while work:
        a = work.pop()
        if a in seen or not (lo <= a < hi):
            continue
        if len(seen) >= limit:
            stop = "limit %d" % limit
            break
        ins = _dec(start, a)
        if ins is None:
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
        elif f == "call_far":
            if a in extra:
                followed_extra.append(a)
                work.append(extra[a])
            else:
                far_unfollowed.append(a)
            work.append(nxt)
        elif f == "indirect_callf":
            if a in extra:
                followed_extra.append(a)
                work.append(extra[a])
            else:
                indirect_unfollowed.append(a)
            work.append(nxt)
        elif f in ("jmp_far", "indirect_jmp", "indirect_jmpf", "indirect_call"):
            (far_unfollowed if f == "jmp_far" else indirect_unfollowed).append(a)
        elif f in ("ret", "retf"):
            pass
        else:
            work.append(nxt)
    return {"root": root, "block": [lo, hi], "visited": len(seen), "stop": stop,
            "visited_offsets": sorted(seen), "far_not_followed": sorted(set(far_unfollowed)),
            "indirect_not_followed": sorted(set(indirect_unfollowed)),
            "followed_named_edges": sorted(set(followed_extra))}


def model_extra(start: bytes, edges: list[dict], model: str) -> dict:
    """The named edge set for a model: {site: target}. CONTIG has no pointer targets (the CS origin
    is not in the bytes); WINDOW uses the quoted origins. Literal 9A sites are added in both models."""
    extra: dict[int, int] = {}
    for e in edges:
        if model == "WINDOW" and e["callf_at"] is not None and e["window_target"] is not None:
            extra[e["callf_at"]] = e["window_target"]
    lit = far_literal_edges(start, b"", set())["start"]
    for r in lit:
        if model == "CONTIG":
            extra[r["at"]] = r["contig_file"]
        elif model == "WINDOW" and r["window_file"] is not None:
            extra[r["at"]] = r["window_file"]
    return extra


WATCH = {"loader": LOADER, "handler": HANDLER, "H_entry": H_ENTRY, "install_store_8504": INSTALL_PTR_OFF,
         "B_entry": B_ENTRY, "B_store": B_STORE, "stub_206": STUB_206}


def closures(start: bytes, edges: list[dict]) -> list[dict]:
    """Closures from the named roots, under each model. A root is an entry the bytes name (the MZ
    entry, the copied tail's entry) or a routine reached only by a named edge (flagged as such).
    ``in`` records which watched sites the closure visits; the sets are not kept in the output."""
    out = []
    roots = [
        ("mz_entry", ENTRY_FILE, None, "entry (MZ CS:IP)"),
        ("copy_tail", COPY_ENTRY, (COPY_CS0, COPY_CS0 + 0x5AF), "entry copy retf to D:0x38"),
        ("int3f_handler", HANDLER, None, "named edge: INT 3Fh vector (window) or none (contig)"),
        ("H_entry", H_ENTRY, None, "named: near call from the handler"),
        ("B_entry", B_ENTRY, None, "named: no byte entry edge (presumed routine start)"),
        ("loader", LOADER, None, "named: pointer target (window) or none"),
    ]
    unions: dict[str, set[int]] = {"CONTIG": set(), "WINDOW": set()}
    for model in ("CONTIG", "WINDOW"):
        extra = model_extra(start, edges, model)
        for name, root, block, basis in roots:
            c = closure(start, root, block, extra)
            seen = set(c.pop("visited_offsets"))
            unions[model] |= seen
            c["name"] = name
            c["model"] = model
            c["root_basis"] = basis
            c["in"] = {k: (t in seen) for k, t in WATCH.items()}
            c["loader_in"] = c["in"]["loader"]
            c["B_entry_in"] = c["in"]["B_entry"]
            c["B_store_in"] = c["in"]["B_store"]
            out.append(c)
    return out, unions


def seq_decode(start: bytes, lo: int, n: int) -> list[tuple[int, str]]:
    """Sequential decode from ``lo`` (assumes ``lo`` is a boundary; the caller says so)."""
    out, p = [], lo
    for _ in range(n):
        ins = _dec(start, p)
        if ins is None:
            break
        out.append((p, ins.text()))
        p = ins.end
    return out


# ---------------------------------------------------------------------------------------------
# 5. ES: writes between an entry and the store; the loader's ES argument; the copy's ES
# ---------------------------------------------------------------------------------------------

def es_writes(start: bytes, lo: int, hi: int) -> list[dict]:
    """Instructions in [lo, hi) (decoded sequentially from lo) that write ES."""
    out = []
    p = lo
    while p < hi:
        ins = _dec(start, p)
        if ins is None:
            out.append({"at": p, "text": "undecodable"})
            break
        writes = False
        if ins.op == 0x8E and ins.modrm is not None and ins.modrm[1] == 0:
            writes = True            # mov es, r/m16
        if ins.op == 0x07:
            writes = True            # pop es
        if ins.op == 0xC4:
            writes = True            # les
        if writes:
            out.append({"at": p, "bytes": ins.raw.hex(" "), "text": ins.text()})
        p = ins.end
    return out


def es_chain(start: bytes) -> dict:
    """ES at the store, and ES as the loader's argument, as byte chains with their sources."""
    b_writes = es_writes(start, B_ENTRY, B_STORE)
    # The loader's ES argument: pushed twice at 0xAABE/0xAABF from ES restored by pop es at 0xAAB6;
    # the frame push is at 0xAA67; ES at H's entry is ES at the call 0xAA2A; the handler sets it by
    # les bx,[bp+2] at 0xAA0D, which loads ES from the interrupt frame's CS (runtime).
    return {
        "store": {"at": B_STORE, "bytes": start[B_STORE:B_STORE + 4].hex(" "),
                  "text": "mov [0x4422], es"},
        "es_writes_between_entry_and_store": b_writes,
        "es_at_store_equals_es_at_routine_entry": not b_writes,
        "routine_entry": B_ENTRY,
        "routine_entry_es_source": "not in the bytes: no byte-level entry edge into 0xAC76 (see closures)",
        "loader_arg": {
            "pushed_es_at": [H_PUSH_ES_ARG, H_PUSH_ES_ARG + 1],
            "restored_by_pop_es_at": H_POP_ES,
            "frame_push_es_at": H_PUSH_ES_FRAME,
            "es_at_H_entry_source": "les bx,[bp+2] at %s loads ES from the INT 3Fh frame CS (runtime)"
                                    % hex(HANDLER_LES),
            "assumption": "the loop between 0xAA67 and 0xAAB6 is stack-balanced (its near calls are not "
                          "checked here)",
        },
        "copy_es": {"after_copy_es_is": "D = L + [CS0+0x0C] (mov es,ax at 0xF940)",
                    "entry_es_is": "PSP (DOS entry convention; before 0xF940)"},
    }


def relocation_words(start: bytes, limit: int = 512) -> list[int]:
    """The copy's relocation table at CS0+0x12D, read until 0xFFFF or ``limit`` words. Each word is an
    image offset whose word the entry's pass adds the load segment to (BX = [0x0004] = L)."""
    words = []
    q = COPY_CS0 + 0x12D
    while len(words) < limit and q + 2 <= len(start):
        w = _u16(start, q)
        words.append(w)
        q += 2
        if w == 0xFFFF:
            break
    return words


def entry_facts(start: bytes) -> dict:
    cs0 = COPY_CS0
    copy_count = _u16(start, cs0 + 0x06)
    dst_word = _u16(start, cs0 + 0x0C)
    rel = relocation_words(start)
    stub_seg_field = STUB_206 + 3 - IMAGE_BASE          # image offset of the stub's seg word (0x9)
    return {
        "entry_file": ENTRY_FILE,
        "cs0_file": cs0,
        "entry_cs_ip": "%04x:%04x" % (_u16(start, 0x16), _u16(start, 0x14)),
        "copy_count_CS06": copy_count,
        "copy_dst_word_CS0C": dst_word,
        "copy_dst_if_load_quoted": (LOAD_SEG_QUOTED + dst_word) & 0xFFFF,
        "relocation_table_CS012D_file": cs0 + 0x12D,
        "relocation_words_read": len(rel),
        "relocation_table_terminated": 0xFFFF in rel,
        "relocation_lists_stub_206_seg_field": stub_seg_field in rel,
        "tail_exit": {"bx_zero_at": TAIL_BX0, "jmpf_at": TAIL_JMPF,
                      "cs0_dword": start[cs0:cs0 + 4].hex(" "),
                      "status": "anomaly: cs:[0000] reads off 0x0006 seg 0x0000 unless relocated; not used"},
    }


def psp_candidate() -> dict:
    return {
        "id": "es-at-store-equals-psp",
        "formula": "delta = PSP + 0x10 = 0x0824 when ES at 0xAC7B = PSP 0x0814",
        "status": "hypothesis-only",
        "reason": "the bytes give ES = D (= L + dst) after the entry copy and no byte-level path that "
                  "restores PSP into ES before routine B; the value of PSP is quoted, not in the bytes",
        "promoted": False,
    }


# ---------------------------------------------------------------------------------------------
# 6. Analysis, verdicts, the output document
# ---------------------------------------------------------------------------------------------

def analyze(start: bytes, ovr: bytes) -> dict:
    sweep = fx.linear_sweep(start, IMAGE_BASE, len(start))
    sweep_starts = {i.off for i in sweep}
    covered = sum(i.length for i in sweep if IMAGE_BASE <= i.off < len(start))
    named = named_sites(start, ovr, sweep_starts)
    edges = pointer_edges(start)
    residue = residue_rows(start, edges)
    edges_sum = edges_summary(start, ovr, sweep, sweep_starts)
    clo, unions = closures(start, edges)
    chain_ok = all(r["ok"] for r in named if r["name"] in CHAIN_SITES)
    stores = fx.writers_and_readers(sweep, DELTA_BASE_DISP)["stores"]
    store_ok = [s["at"] for s in stores] == [B_STORE]
    raw_22_44 = [o for o in range(IMAGE_BASE, len(start) - 1) if start[o:o + 2] == b"\x22\x44"]
    es = es_chain(start)

    def closed(model: str, root: str, watch: str) -> bool:
        return any(c["in"][watch] for c in clo if c["model"] == model and c["name"] == root)

    # Reachability (closures from named roots), per model. Only WINDOW reaches the loader, and only
    # through the quoted origin of the pointer's routine.
    loader_in_contig_handler = closed("CONTIG", "int3f_handler", "loader")
    loader_in_window_handler = closed("WINDOW", "int3f_handler", "loader")
    install_reached_by_roots = any(c["in"]["install_store_8504"] for c in clo
                                   if c["name"] in ("mz_entry", "copy_tail", "int3f_handler", "H_entry",
                                                    "B_entry", "loader"))
    residue_chain_consistent = all(r["consistent"] for r in residue if r["kind"] == "pointer-window")

    # Edges into routine B's entry, and whether any of their source sites is visited from a root.
    b_edges = edges_sum["targets"]["B_entry"]
    b_edge_sources = sorted({r["at"] for r in (b_edges["far_literal_window"] + b_edges["far_literal_contig"]
                                               + b_edges["near_decoded"] + b_edges["near_raw_candidates"])})
    # A source is closed when a root's direct flow (under either model) visits that site.
    b_entry_closed_from_roots = bool(b_edge_sources) and all(
        any(s in unions[m] for m in ("CONTIG", "WINDOW")) for s in b_edge_sources)
    stub_has_caller = bool(edges_sum["targets"]["stub_206"]["near_decoded"]
                           or edges_sum["targets"]["stub_206"]["far_literal_contig"]
                           or edges_sum["targets"]["stub_206"]["far_literal_window"]
                           or edges_sum["targets"]["stub_206"]["near_raw_candidates"])
    b_seq = [(o, t) for o, t in seq_decode(start, B_ENTRY, 4)]

    origin_from_bytes = False          # the window origins are quoted; no byte gives a CS origin
    loader_target_established = bool(origin_from_bytes and residue_chain_consistent)
    loader_callers_established = False  # the install routine's own entry and the INT 3Fh raiser are open
    es_store_established = False       # no closed entry edge (and no ES value in the bytes)
    delta_value_established = False

    verdict = {
        "int3f_chain_sites_bytes_ok": chain_ok,
        "b_store_is_sole_ds_direct_store_4422": store_ok,
        "install_store_reached_from_roots": install_reached_by_roots,
        "loader_reached_from_handler_under_CONTIG": loader_in_contig_handler,
        "loader_reached_from_handler_under_WINDOW_quoted": loader_in_window_handler,
        "residue_law_consistent_for_chain": residue_chain_consistent,
        "loader_target_established_by_bytes": loader_target_established,
        "loader_callers_established": loader_callers_established,
        "b_entry_edge_sources": sorted(b_edge_sources),
        "b_entry_edge_sources_closed_from_roots": b_entry_closed_from_roots,
        "b_entry_boundary_in_linear_sweep": (B_ENTRY in sweep_starts),
        "b_entry_sequential_decode_from_candidate": b_seq,
        "stub_206_has_byte_caller": stub_has_caller,
        "es_at_store_equals_es_at_routine_entry": es["es_at_store_equals_es_at_routine_entry"],
        "es_at_b_store_established": es_store_established,
        "es_value_established": False,
        "delta_value_established": delta_value_established,
        "psp_candidate": psp_candidate(),
        "blocking_evidence": [
            "Residue law: the pointer offsets 0x02E6 (INT 3Fh vector), 0x0268 (loader pointer), 0x02E5 (default "
            "dispatch) and 0x00A9 (second pointer) do not match the file offsets of the code they name under "
            "any contiguous paragraph-aligned load (see residue rows). The window placements need a 0x50A "
            "displacement, which is not a multiple of 16 and cannot be a segment origin choice.",
            "No byte-level entry into routine B at 0xAC76: the only far literal that reaches it under WINDOW is the "
            "stub at 0x206, and no byte in START or GAME.OVR calls that stub.",
            "Routine B's start 0xAC76 is a convention, not a sweep boundary: the linear sweep decodes 0xAC75 "
            "(byte 0x00) as the start of a 4-byte instruction that spans 0xAC76. The ret at 0xAC74 is the only "
            "bytes-level boundary before it.",
            "The INT 3Fh raiser (the overlay stubs) and the install routine's own entry are not closed in the bytes "
            "(the install store at 0xA7CB is not visited from any root's direct flow).",
        ],
        "needed_runtime_evidence": [
            "The INT 3Fh vector at IVT 0000:00FC/00FE after the install (runtime), and the bytes at that CS:IP, to "
            "settle the handler's placement.",
            "ES at the store 0xAC7B (or at the entry of the routine containing it) and the caller's CS:IP at the "
            "first execution of the store; a debugger stop at the store with the stack.",
            "Whether the stub at 0x206 is ever executed (a stop on it), and the caller of that stub.",
        ],
    }

    rel = relocation_words(start)
    return {
        "mechanisms": {
            "startup_self_relocation": {
                "entry_file": ENTRY_FILE,
                "entry_es": "PSP (DOS entry convention; the bytes do not contain PSP)",
                "bytes": ["0xF932 mov ax,es ; add ax,0x10  -> AX = L (PSP+0x10)",
                          "0xF939 mov [0x0004],ax  (BX source for the relocation pass)",
                          "0xF93C add ax,[0x000C] ; 0xF940 mov es,ax  -> ES = D = L + dst",
                          "0xF94C rep movsb  (CX = [0x0006] bytes from CS:0 to D:0; the file tail)",
                          "0xF958 retf to D:0x38 (file 0xF958)"],
                "relocation_pass": {"at": 0xF9B0, "adds": "BX (= L) to each listed word of the head image",
                                    "table_file": COPY_CS0 + 0x12D,
                                    "first_words": ["0x%X" % w for w in rel[:8]],
                                    "words_read": len(rel),
                                    "words_that_are_9A_seg_fields": sum(
                                        1 for w in rel if IMAGE_BASE + w - 3 >= IMAGE_BASE
                                        and w >= 3 and start[IMAGE_BASE + w - 3] == 0x9A),
                                    "words_not_classified": "the rest are not classified by this probe",
                                    "lists_image_offset_0x9_stub_seg": (STUB_206 + 3 - IMAGE_BASE) in rel},
                "effect_on_head": "literal seg words only (the 9A seg fields); code bytes are not moved",
            },
            "vroomm_overlay_load": {
                "trigger": "INT 3Fh (stub bytes CD 3F in GAME.OVR); vector installed at 0xA7EE with CS:0x02E6",
                "handler": HANDLER,
                "helper": H_ENTRY,
                "loader_callf": H_CALLF,
                "loader": LOADER,
                "delta": "DI = word[DS:0x4422] + 0x10, added to the GAME.OVR fixup words (not in the bytes)",
            },
            "not_the_same": "startup relocation edits the head's literal segs once, before any INT 3Fh; the "
                            "loader's delta edits the overlay's fixup words, on every overlay load",
        },
        "named_sites": named,
        "pointer_edges": edges,
        "residue_rows": residue,
        "edges": edges_sum,
        "closures": clo,
        "es": es,
        "entry": entry_facts(start),
        "delta_store_writers": [{"at": s["at"], "text": s["text"]} for s in stores],
        "delta_store_raw_22_44_offsets": raw_22_44,
        "coverage": {
            "image_bytes": len(start) - IMAGE_BASE,
            "sweep_instructions": len(sweep),
            "bytes_covered_by_decoded_sweep": covered,
            "sweep_note": "linear sweep from 0x200 crosses data tables; instruction-level results are used "
                          "only at the named sites, which are checked byte-for-byte",
            "far_literal_scan": "every offset (byte pattern), not only decoded boundaries",
            "pointer_store_scan": "DS-direct displacement (decoded) only; pointer-register stores not searched",
        },
        "verdict": verdict,
    }


def _pins(install: Path, allow_unpinned: bool) -> tuple[bytes, bytes, dict]:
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
            raise PorSourceError("%s does not match its pinned size and SHA-256 (use --allow-unpinned to "
                                 "probe it anyway; the output will not be retail evidence)" % name)
    return start, ovr, pins


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    start, ovr, pins = _pins(install, allow_unpinned)
    result = analyze(start, ovr)
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "mappings": [],
        "source": {"pins": pins, "all_pins_match": all(v["pin_match"] for v in pins.values())},
        "question": "caller/entry path into START 0xA97E, and ES at the sole DS-direct store to [0x4422] (0xAC7B)",
        "assumptions": [
            "The DOS EXE loader places the image paragraph-aligned at PSP+0x10 (the residue law). The PSP 0x0814 and "
            "load segment 0x0824 are quoted from runtime capture, not derived from the bytes.",
            "WINDOW origins (runtime 12C6:0000 = file 0xA716; 131C:0000 = file 0xAC76) are quoted; they are used "
            "only as a named model, never as bytes.",
            "The INT 3Fh vector is the DOS AH=25h installation at 0xA7EE with DS:DX = CS:offset (push cs; pop ds).",
            "The loop between 0xAA67 and 0xAAB6 is stack-balanced (its near calls are not analysed).",
            "DOS INT 21h preserves ES across the install (DOS convention; not checked in the bytes).",
        ],
        "not_established": [
            "The segment origin of routine A and of routine B (no byte gives it; the window is quoted).",
            "Any entry edge into routine B at 0xAC76, and so ES at the store 0xAC7B.",
            "Who raises INT 3Fh at run time, and the install routine's own caller.",
            "The value of the delta: [DS:0x4422] = ES at 0xAC7B, which is not in the bytes.",
        ],
        **result,
    }
    write_outputs(doc, out)
    v = doc["verdict"]
    if not doc["source"]["all_pins_match"]:
        return doc, 1
    if v["es_at_b_store_established"] and v["delta_value_established"]:
        return doc, 0
    return doc, 1


def render_report(doc: dict) -> str:
    v = doc["verdict"]
    L = [
        "# PoR fixup entry probe: callers of START 0xA97E, and ES at the store 0xAC7B",
        "",
        "Status: %s, playable: %s, mappings: %d, events: none. Read-only; no live address is mapped."
        % (doc["status"], str(doc["playable"]).lower(), len(doc["mappings"])),
        "",
        "## Pins",
        "",
    ]
    for name, pv in sorted(doc["source"]["pins"].items()):
        L.append("- `%s`: %d bytes, sha256 `%s`, pin match %s" % (name, pv["size"], pv["sha256"], str(pv["pin_match"]).lower()))
    L += ["", "## Named sites (bytes checked; boundary = a decoded instruction starts there)", ""]
    for r in doc["named_sites"]:
        L.append("- `%s` %s `0x%X`: expected `%s`, actual `%s`, ok %s, boundary %s"
                 % (r["name"], r["file"], r["offset"], r["expected"], r["actual"], str(r["ok"]).lower(),
                    "n/a" if r["instruction_boundary"] is None else str(r["instruction_boundary"]).lower()))
    L += ["", "## Residue law (CONTIG: F mod 16 == off mod 16 for a paragraph-aligned load)", ""]
    for r in doc["residue_rows"]:
        L.append("- %s: file `0x%05X` (mod 16 = %X), offset `0x%04X` (mod 16 = %X): consistent %s"
                 % (r["label"], r["file"], r["file"] % 16, r["offset"], r["offset"] % 16, str(r["consistent"]).lower()))
    L += ["", "## Pointers (offset from the bytes; segment = CS of the store, runtime)", ""]
    for e in doc["pointer_edges"]:
        L.append("- `%s`: store at `0x%X` (off imm `%s`), seg from `0x%X`, callf at `%s`; WINDOW target `%s`; CONTIG target: unresolved (CS origin not in bytes)"
                 % (e["id"], e["set_offset_at"], ("0x%04X" % e["offset_imm"]) if e["offset_imm"] is not None else "-",
                    e["seg_store_at"], ("0x%X" % e["callf_at"]) if e["callf_at"] is not None else "-",
                    ("0x%X" % e["window_target"]) if e["window_target"] is not None else "-"))
    L += ["", "## Edges into the targets", ""]
    for name, t in sorted(doc["edges"]["targets"].items()):
        L.append("- `%s` (0x%X): near decoded %d, near raw candidates %d, far literal (CONTIG) %d, far literal (WINDOW) %d"
                 % (name, t["file"], len(t["near_decoded"]), len(t["near_raw_candidates"]),
                    len(t["far_literal_contig"]), len(t["far_literal_window"])))
    L.append("- far literals in the START image (0x200 on): %d (decoded at a boundary: %d); GAME.OVR literals: %d (overlay-relative, no START target)"
             % (doc["edges"]["far_literal_start_count"], doc["edges"]["far_literal_start_decoded"],
                doc["edges"]["far_literal_gameovr_count"]))
    L += ["", "## Closures (bounded direct flow; named edges followed only as stated)", ""]
    for c in doc["closures"]:
        L.append("- `%s` [%s] root `0x%X`: visited %d, loader in %s, B entry in %s, B store in %s; far not followed %d; indirect not followed %d"
                 % (c["name"], c["model"], c["root"], c["visited"], str(c["loader_in"]).lower(),
                    str(c["B_entry_in"]).lower(), str(c["B_store_in"]).lower(),
                    len(c["far_not_followed"]), len(c["indirect_not_followed"])))
    L += ["", "## ES", ""]
    es = doc["es"]
    L.append("- store `0x%X` `%s` (%s); ES writes between routine B entry and the store: %d (equal to entry ES: %s)"
             % (es["store"]["at"], es["store"]["bytes"], es["store"]["text"], len(es["es_writes_between_entry_and_store"]),
                str(es["es_at_store_equals_es_at_routine_entry"]).lower()))
    L.append("- routine B entry ES: %s" % es["routine_entry_es_source"])
    L.append("- loader argument: pushed ES at `%s`/`%s`, from the frame at `%s`; H entry ES: %s"
             % (hex(es["loader_arg"]["pushed_es_at"][0]), hex(es["loader_arg"]["pushed_es_at"][1]),
                hex(es["loader_arg"]["frame_push_es_at"]), es["loader_arg"]["es_at_H_entry_source"]))
    L.append("- entry: CS:IP `%s`, copy count `0x%X`, dst word `0x%04X`; tail exit: %s"
             % (doc["entry"]["entry_cs_ip"], doc["entry"]["copy_count_CS06"], doc["entry"]["copy_dst_word_CS0C"],
                doc["entry"]["tail_exit"]["status"]))
    L += ["", "## Verdict", ""]
    for k in ("int3f_chain_sites_bytes_ok", "b_store_is_sole_ds_direct_store_4422", "install_store_reached_from_roots",
              "loader_reached_from_handler_under_CONTIG", "loader_reached_from_handler_under_WINDOW_quoted",
              "residue_law_consistent_for_chain", "loader_target_established_by_bytes", "loader_callers_established",
              "b_entry_edge_sources_closed_from_roots", "b_entry_boundary_in_linear_sweep", "stub_206_has_byte_caller",
              "es_at_store_equals_es_at_routine_entry", "es_at_b_store_established", "es_value_established",
              "delta_value_established"):
        L.append("- `%s`: %s" % (k, str(v[k]).lower()))
    L.append("- B entry edge sources: %s; sequential decode from 0xAC76 (candidate, not a sweep boundary): %s"
             % ([hex(x) for x in v["b_entry_edge_sources"]],
                "; ".join("%s `%s`" % (hex(o), t) for o, t in v["b_entry_sequential_decode_from_candidate"])))
    L.append("- candidate `%s`: %s; %s; promoted %s" % (v["psp_candidate"]["id"], v["psp_candidate"]["formula"],
                                                        v["psp_candidate"]["status"], str(v["psp_candidate"]["promoted"]).lower()))
    m = doc["mechanisms"]
    L += ["", "## Two mechanisms, kept apart", ""]
    sr = m["startup_self_relocation"]
    L.append("- startup self-relocation (entry, once): %s" % "; ".join(sr["bytes"]))
    L.append("  - relocation pass at `0x%X` adds BX (= L) to listed head words; table at file `0x%X`, first words %s; "
             "of the first %d words, %d are the seg field of a 9A literal (word - 3 is 9A); the rest are not classified; "
             "lists the stub 0x206 seg field (image 0x9): %s"
             % (sr["relocation_pass"]["at"], sr["relocation_pass"]["table_file"],
                ", ".join(sr["relocation_pass"]["first_words"]),
                sr["relocation_pass"]["words_read"], sr["relocation_pass"]["words_that_are_9A_seg_fields"],
                str(sr["relocation_pass"]["lists_image_offset_0x9_stub_seg"]).lower()))
    vr = m["vroomm_overlay_load"]
    L.append("- VROOMM overlay load (per load): trigger %s; handler `0x%X`, helper `0x%X`, loader callf `0x%X` -> loader `0x%X`; delta %s"
             % (vr["trigger"], vr["handler"], vr["helper"], vr["loader_callf"], vr["loader"], vr["delta"]))
    L.append("- %s" % m["not_the_same"])
    L += ["", "## Blocking evidence", ""] + ["- %s" % x for x in v["blocking_evidence"]]
    L += ["", "## Needed runtime evidence", ""] + ["- %s" % x for x in v["needed_runtime_evidence"]]
    L += ["", "## Assumptions", ""] + ["- %s" % x for x in doc["assumptions"]]
    L += ["", "## Not established", ""] + ["- %s" % x for x in doc["not_established"]]
    return "\n".join(L) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_fixup_entry_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_ecl_fixup_entry_probe_report.md").write_text(render_report(doc), encoding="utf-8")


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
        print("por_ecl_fixup_entry_probe: error: %s" % exc, file=sys.stderr)
        return 2
    v = doc["verdict"]
    print("wrote %s and %s (static-probe-only, playable=false; loader reached under quoted window %s, under "
          "contig %s; ES at store established %s; delta value established %s)"
          % (out / "por_ecl_fixup_entry_probe.json", out / "por_ecl_fixup_entry_probe_report.md",
             str(v["loader_reached_from_handler_under_WINDOW_quoted"]).lower(),
             str(v["loader_reached_from_handler_under_CONTIG"]).lower(),
             str(v["es_at_b_store_established"]).lower(), str(v["delta_value_established"]).lower()))
    return code


if __name__ == "__main__":
    sys.exit(main())
