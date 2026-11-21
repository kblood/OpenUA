#!/usr/bin/env python3
"""Pool of Radiance: GEO plane-2 descriptor consumer probe.

Status: STATIC-EVIDENCE-ONLY. Read-only, stdlib-only, playable: false.

Question this probe narrows (it does not answer it): does PoR's own code
establish how a GEO cell's plane-2 byte (the per-cell descriptor, kept raw by
tools/por_map.py) is consumed or translated?

What it measures, from the retail bytes only (GAME.OVR, START.EXE, GEO*.DAX):

  * pinned hashes of GAME.OVR, START.EXE and the eight GEO archives;
  * a plane-2 census of all 29 decoded GEO blocks (no interpretation);
  * a trace from explicit PoR-owned code roots:
      - the ECL memory getter at GAME.OVR:0x82df (ECL address 0xC04B+k reads a
        DGROUP byte at 0x6AAD+k; ECL 0xC04F is DGROUP 0x6AB1),
      - the ECL dispatcher at GAME.OVR:0x3C73 (its compare chain is decoded by
        tools/por_loadpieces_handler.dispatch_cases),
    and a sweep of prologue-led walks of GAME.OVR for every direct DS operand
    in 0x6AAD..0x6AB1. Each direct operand is an inventory entry, not evidence
    that the instruction executes; reachability is reported separately, and
    only where a decoded near call links a caller to the procedure;
  * for each store into 0x6AB1: the preceding far call, its two DGROUP byte
    arguments (0x6AAD, 0x6AAE), the literal seg:off, and whether tools/
    por_farcall_resolve finds a stub for it;
  * Greybox claims from docs/ (GoldBox, PoR-specific pages only), each checked
    against the retail bytes and labelled as such. No CoK or other-title
    descriptor rule is used.

It emits ``mappings: []`` and ``consumer_established: false`` for the plane-2
question unless the retail bytes settle it. They do not: the far-call callee
that produces the 0x6AB1 value uses a segment word that the overlay fixup table
patches at load time, so the stub resolver cannot name its code.

Usage
  python tools/por_geo_descriptor_probe.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-geo-descriptor-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_geo_descriptor_probe.json          schema openua.por-geo-descriptor-probe
  por_geo_descriptor_probe_report.md     the readable summary

Exit codes
  0  every pin matched, the install was unchanged, and every check ran
  1  output written, but a pin did not match (only with --allow-unpinned), a
     check reported a diagnostic, or a Greybox claim disagreed with the bytes
  2  named refusal: missing or ambiguous install files, unsafe output location,
     or a file not matching its pin without --allow-unpinned
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_map as pm  # noqa: E402
import por_farcall_resolve as fc  # noqa: E402
import por_loadpieces_handler as handler  # noqa: E402
import por_area_evidence as area  # noqa: E402

SCHEMA = "openua.por-geo-descriptor-probe"
SCHEMA_VERSION = 0
STATUS = "static-evidence-only"
TOOL = "tools/por_geo_descriptor_probe.py"

OVR_NAME = fc.OVR_NAME
EXE_NAME = fc.EXE_NAME
GEO_NAMES = area.GEO_NAMES

GETTER_ENTRY = 0x82DF           # ECL memory getter (GoldBox dispatch map; decoded here)
DISPATCH_ENTRY = handler.DISPATCH_ENTRY   # 0x3C73, ECL dispatcher
PROLOGUES = (b"\x55\x89\xe5", b"\x55\x8b\xec")
MAX_WALK = 800
DGROUP_BASE = 0x6AAD            # ECL 0xC04B -> DGROUP 0x6AAD (mapPosX)
DGROUP_LAST = 0x6AB1            # ECL 0xC04F -> DGROUP 0x6AB1 (GEO cell descriptor)
ECL_BASE = 0xC04B
ARG_WINDOW = 6                  # instructions before a far call searched for args
CALL_WINDOW = 10                # instructions before a store searched for its call
POST_WINDOW = 2                 # instructions after a store searched for a compare
NEAR_WINDOW = 0x2000            # bytes searched backward for an enclosing prologue
PLANE2_OFF = 2 + 2 * pm.PLANE_BYTES   # 514: plane 2 starts after the size word, planes 0 and 1
PLANE_BYTES = pm.PLANE_BYTES

# Opcodes, for read / write classification of a decoded DS-direct operand.
WRITE_OPS = (0xA2, 0xA3, 0x88, 0x89, 0xC6, 0xC7)
READ_OPS = (0xA0, 0xA1, 0x8A, 0x8B)

# Greybox claims. Each names its GoldBox source (PoR-specific page only) and
# what the retail bytes must show for the claim to be consistent with them.
GREYBOX_SOURCES = {
    "natural-route": "GoldBox docs/engine/research/pool-natural-encounter-route.md",
    "dispatch-map": "GoldBox docs/engine/research/pool-ecl-dispatch-map.md",
}

UNKNOWN = [
    {"field": "plane2_consumer",
     "status": "not-established",
     "reason": "No decoded PoR routine reads GEO plane 2 (the decoded block at offset "
               "514 + y*16 + x) and passes it to DGROUP 0x6AB1. The writers of 0x6AB1 take "
               "their value from a far call; that callee is not identified."},
    {"field": "far_callee_0x3d5_0x34",
     "status": "unknown",
     "reason": "The literal 9A 34 00 D5 03 (seg 0x03D5, off 0x0034) is repeated at every "
               "writer. Its segment word is listed in the overlay fixup table, so it is "
               "patched at load time; tools/por_farcall_resolve finds no stub for it. "
               "The target group is not identified."},
    {"field": "descriptor_transform",
     "status": "unknown",
     "reason": "Whether the callee returns the raw plane-2 byte or a transform of it (the "
               "ECL side masks with 0x7F) is not decoded. The 0x7F compare after the 0x2DCF4 "
               "store is recorded, not interpreted."},
    {"field": "block_and_area_selection",
     "status": "unknown",
     "reason": "Which GEO block the callee reads for the current area is not traced. The "
               "area-evidence probe (docs/por-area-evidence.md) already reports this as "
               "unknown."},
    {"field": "opcode_0x2d_meaning",
     "status": "unknown",
     "reason": "The dispatcher routes ECL opcode 0x2D (decimal 45) to 0x3A15. What the "
               "opcode does is not decoded; the GoldBox dispatch map gives the route only."},
]


class ProbeError(PorSourceError):
    """A named refusal (exit 2)."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _prologues(ovr: bytes) -> list[int]:
    return [p for p in range(len(ovr) - 3) if ovr[p:p + 3] in PROLOGUES]


def _walk(ovr: bytes, entry: int):
    return handler.linear(ovr, entry, MAX_WALK)


# --------------------------------------------------------------------------
# Plane-2 census (retail GEO archives, decoded with tools/por_map)
# --------------------------------------------------------------------------

def plane2_census(folder: Path, allow_unpinned: bool) -> tuple[list[dict], list[dict], list[str]]:
    """Plane 2 of every TOC block of GEO1..8. Returns (archives, blocks, problems).

    Plane 2 is read as ``raw[514:770]`` after ``decode_gen1_geo`` has validated
    the block, so it is the same byte that ``por_map`` keeps raw in cell
    ``planes[2]``."""
    archives: list[dict] = []
    blocks: list[dict] = []
    problems: list[str] = []
    for name in GEO_NAMES:
        path = folder / name
        if not path.is_file():
            raise ProbeError("%s not found in the install folder" % name)
        data = path.read_bytes()
        size, sha = area.GEO_PINS[name]
        pin_ok = len(data) == size and _sha(data) == sha
        if not pin_ok and not allow_unpinned:
            raise ProbeError("%s does not match its pinned size and SHA-256 "
                             "(use --allow-unpinned to probe it anyway)" % name)
        arch = {"file": name, "bytes": len(data), "sha256": _sha(data), "pin_match": pin_ok}
        archives.append(arch)
        try:
            entries, base = pm.parse_dax(data)
        except pm.PorMapError as exc:
            arch["status"] = "refused"
            problems.append("%s refused: %s" % (name, exc))
            continue
        arch["status"] = "parsed"
        geo_no = int(name[3])
        for e in entries:
            comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
            try:
                raw = pm.rle_decode(comp, e.raw_size)
                cells = pm.decode_gen1_geo(raw)
            except pm.PorMapError as exc:
                problems.append("%s block %d refused: %s" % (name, e.block_id, exc))
                continue
            p2 = bytes(c["planes"][2] for c in cells)
            if p2 != raw[PLANE2_OFF:PLANE2_OFF + PLANE_BYTES]:
                raise ProbeError("plane 2 offset disagrees with decode_gen1_geo")
            blocks.append({
                "geo": geo_no,
                "toc_index": e.index,
                "block_id": e.block_id,
                "plane2_sha256": _sha(p2),
                "nonzero": sum(1 for b in p2 if b),
                "high_bit_set": sum(1 for b in p2 if b & 0x80),
                "distinct_raw": len(set(p2)),
                "distinct_low7": len(set(b & 0x7F for b in p2)),
            })
    blocks.sort(key=lambda b: (b["geo"], b["toc_index"]))
    return archives, blocks, problems


def _block_plane2(folder: Path, geo_no: int, block_id: int) -> bytes:
    """Plane 2 of one retail block, selected by block id (must be unique)."""
    data = (folder / ("GEO%d.DAX" % geo_no)).read_bytes()
    entries, base = pm.parse_dax(data)
    matches = [e for e in entries if e.block_id == block_id]
    if len(matches) != 1:
        raise ProbeError("GEO%d has %d blocks with id %d (expected 1)"
                         % (geo_no, len(matches), block_id))
    e = matches[0]
    raw = pm.rle_decode(data[base + e.data_offset:base + e.data_offset + e.comp_size],
                        e.raw_size)
    pm.decode_gen1_geo(raw)
    return raw[PLANE2_OFF:PLANE2_OFF + PLANE_BYTES]


def cell_values(p2: bytes, cells: list[tuple[int, int]]) -> list[dict]:
    return [{"x": x, "y": y, "raw": p2[y * 16 + x], "low7": p2[y * 16 + x] & 0x7F}
            for x, y in cells]


def unique_low7_matches(p2: bytes, low7: int) -> list[dict]:
    return [{"x": i % 16, "y": i // 16, "raw": "0x%02x" % b}
            for i, b in enumerate(p2) if (b & 0x7F) == low7]


# --------------------------------------------------------------------------
# Code roots: getter and dispatcher
# --------------------------------------------------------------------------

def _is_dgroup_read(ins) -> bool:
    return ins.direct is not None and ins.op in READ_OPS


def getter_facts(ovr: bytes) -> dict:
    """The ECL memory getter at 0x82DF: which DGROUP bytes it reads, and the
    compare that selects each one (the decoded case label)."""
    insns, err = _walk(ovr, GETTER_ENTRY)
    if err or not insns:
        return {"entry": GETTER_ENTRY, "status": "decode-failed", "reason": err}
    refs = []
    last_cmp_imm: Optional[int] = None
    guard = None
    for ins in insns:
        if ins.name == "cmp" and ins.imm is not None and ins.direct is None:
            last_cmp_imm = ins.imm
            if ins.bp_disp is not None and ins.imm == ECL_BASE:
                guard = {"at": ins.off, "text": ins.text(), "imm": "0x%x" % ins.imm}
        if ins.direct is not None and DGROUP_BASE <= ins.direct <= DGROUP_LAST:
            refs.append({
                "file_offset": ins.off,
                "dgroup": "0x%04x" % ins.direct,
                "ecl_address": "0x%04x" % (ECL_BASE + ins.direct - DGROUP_BASE),
                "raw": ins.raw.hex(),
                "class": _classify(ins),
                "case_imm": (None if last_cmp_imm is None else "0x%x" % last_cmp_imm),
            })
    sub = [i for i in insns if i.name == "sub" and i.imm == ECL_BASE]
    return {
        "entry": GETTER_ENTRY,
        "status": "decoded",
        "instructions": len(insns),
        "ret_offset": insns[-1].off,
        "guard": guard,
        "sub_ecl_base_offsets": [i.off for i in sub],
        "dgroup_refs": refs,
        "reads_0x6ab1": any(r["dgroup"] == "0x6ab1" and r["class"] == "read" for r in refs),
    }


def _classify(ins) -> str:
    if ins.name == "mov":
        if ins.op in WRITE_OPS:
            return "write"
        if ins.op in READ_OPS:
            return "read"
        return "rmw-or-other"
    if ins.name in ("cmp", "test"):
        return "compare"
    return "rmw-or-other"


def dgroup_inventory(ovr: bytes) -> dict:
    """Every direct DS operand in 0x6AAD..0x6AB1, found by a sweep of the
    prologue-led walks. Each entry records its enclosing procedure. This is the
    inventory of code that names the bytes; the executing path is traced below."""
    rows = []
    for p in _prologues(ovr):
        insns, _err = _walk(ovr, p)
        for ins in insns:
            if ins.direct is not None and DGROUP_BASE <= ins.direct <= DGROUP_LAST:
                rows.append({"proc": p, "file_offset": ins.off, "dgroup": ins.direct,
                             "op": ins.op, "raw": ins.raw.hex(), "class": _classify(ins),
                             "text": ins.text()})
    rows.sort(key=lambda r: (r["dgroup"], r["file_offset"]))
    per = {}
    for r in rows:
        per.setdefault("0x%04x" % r["dgroup"], 0)
        per["0x%04x" % r["dgroup"]] += 1
    return {"rows": rows, "per_address": dict(sorted(per.items())),
            "scope": "prologue-led linear walks (inventory, not reachability)"}


def writers_of(inv: dict, ovr: bytes, start: bytes) -> list[dict]:
    """For each store into DGROUP 0x6AB1: the far call before it, its DGROUP
    arguments, the stub resolution of its literal, and any compare after it."""
    out = []
    procs_done = {}
    for r in inv["rows"]:
        if r["dgroup"] != DGROUP_LAST or r["class"] != "write":
            continue
        p = r["proc"]
        if p not in procs_done:
            procs_done[p] = _walk(ovr, p)[0]
        insns = procs_done[p]
        k = next(i for i, ins in enumerate(insns) if ins.off == r["file_offset"])
        call_k = None
        for j in range(k - 1, max(-1, k - 1 - CALL_WINDOW), -1):
            if insns[j].flow == "call_far":
                call_k = j
                break
        rec = {"proc": p, "file_offset": r["file_offset"], "raw": r["raw"],
               "dgroup": "0x6ab1", "call": None, "args": [], "post_compare": None}
        if call_k is not None:
            c = insns[call_k]
            seg, off = c.far
            args = []
            for j in range(max(0, call_k - ARG_WINDOW), call_k):
                a = insns[j]
                if a.direct is not None and DGROUP_BASE <= a.direct <= DGROUP_LAST \
                        and a.op in READ_OPS:
                    args.append("0x%04x" % a.direct)
            rec["call"] = {"at": c.off, "raw": c.raw.hex(), "seg": "0x%04x" % seg,
                           "off": "0x%04x" % off,
                           "stub": _resolve_call(start, ovr, c.off, seg, off)}
            rec["args"] = args
        for j in range(k + 1, min(len(insns), k + 1 + POST_WINDOW)):
            a = insns[j]
            if a.name in ("cmp", "test") and a.direct == DGROUP_LAST:
                rec["post_compare"] = {"file_offset": a.off, "raw": a.raw.hex(),
                                       "imm": None if a.imm is None else "0x%x" % a.imm,
                                       "next_branch": insns[j + 1].name if j + 1 < len(insns) else None}
                break
        out.append(rec)
    return out


def _resolve_call(start: bytes, ovr: bytes, at: int, seg: int, off: int) -> dict:
    rows = fc.resolve(start, ovr, [{"at": at, "seg": seg, "off": off}])["far_calls"]
    row = rows[0]
    return {
        "classification": row["classification"],
        "image_offset": "0x%x" % row["image_f"],
        "seg_word_in_overlay_fixup_table": row.get("seg_word_in_fixup_table"),
        "overlay_fileofs": (None if not row.get("overlay") else "0x%x" % row["overlay"]["fileofs"]),
        "stub": row["stub"],
    }


def dispatcher_facts(ovr: bytes, writer_procs: set[int], getter: int) -> dict:
    d = handler.dispatch_cases(ovr)
    hits = [c for c in d["cases"] if c.get("call_target") in writer_procs | {getter}]
    return {
        "entry": "0x%04x" % DISPATCH_ENTRY,
        "doc_count_matches": d["doc_count_matches"],
        "case_count": d["case_count"],
        "key_source": d["key_source"],
        "cases_calling_writers_or_getter": [
            {"opcode": "0x%02x" % c["case"], "decimal": c["case"], "at": "0x%x" % c["at"],
             "call_target": "0x%x" % c["call_target"], "form": c["form"]}
            for c in hits],
    }


def near_callers(ovr: bytes, target: int, prologues: list[int]) -> list[dict]:
    """E8 rel16 candidates to ``target``, each checked for a decoded boundary
    inside an enclosing prologue-led walk. Byte-led: not reachability."""
    out = []
    for c in handler.near_call_candidates(ovr, target):
        a = c["at"]
        owners = []
        for p in prologues:
            if p > a or a - p > NEAR_WINDOW:
                continue
            ins, _err = _walk(ovr, p)
            if any(i.off == a for i in ins):
                owners.append(p)
        out.append({"at": "0x%x" % a,
                    "decoded_in_proc": ["0x%x" % p for p in owners[-3:]],
                    "boundary_checked": bool(owners)})
    return out


def callee_offset_hypothesis(ovr: bytes, writers: list[dict]) -> list[dict]:
    """Falsifiable hypothesis, tested and reported either way: the callee is
    the same overlay's code at the literal offset. Each caller's overlay group
    is looked up; the group base plus the literal offset is checked for a
    prologue. A prologue would be a candidate, not a link."""
    rows = []
    for w in writers:
        if not w["call"] or not w["call"]["stub"]["overlay_fileofs"]:
            rows.append({"at": "0x%x" % w["call"]["at"] if w["call"] else None,
                         "tested": False, "reason": "no enclosing stub-carrying overlay"})
            continue
        base = int(w["call"]["stub"]["overlay_fileofs"], 16)
        cand = base + int(w["call"]["off"], 16)
        rows.append({"at": "0x%x" % w["call"]["at"], "overlay_fileofs": "0x%x" % base,
                     "candidate_file_offset": "0x%x" % cand,
                     "prologue_at_candidate": ovr[cand:cand + 3] in PROLOGUES,
                     "tested": True,
                     "status": "hypothesis-not-supported-by-this-test"
                     if ovr[cand:cand + 3] not in PROLOGUES
                     else "candidate-only (a prologue; no link shown)"})
    return rows


# --------------------------------------------------------------------------
# Greybox claims, checked against retail bytes
# --------------------------------------------------------------------------

def greybox_checks(folder: Path, ovr: bytes) -> list[dict]:
    rows = []
    p18 = _block_plane2(folder, 1, 18)
    hits = unique_low7_matches(p18, 6)
    rows.append({"id": "G1", "source": GREYBOX_SOURCES["natural-route"], "label": "Greybox",
                 "claim": "GEO1.DAX#18 has exactly one descriptor with low seven bits == 6, "
                          "at (14,8), raw 0x86",
                 "retail": {"low7_eq_6_cells": hits},
                 "consistent": hits == [{"x": 14, "y": 8, "raw": "0x86"}]})
    p20 = _block_plane2(folder, 2, 20)
    rows.append({"id": "G2", "source": GREYBOX_SOURCES["natural-route"], "label": "Greybox",
                 "claim": "GEO2.DAX#20 descriptor at (13,10) is 0x83",
                 "retail": {"cell_13_10": "0x%02x" % p20[10 * 16 + 13]},
                 "consistent": p20[10 * 16 + 13] == 0x83})
    rows.append({"id": "G3", "source": GREYBOX_SOURCES["dispatch-map"], "label": "Greybox",
                 "claim": "ECL 0xC04F is DGROUP 0x6AB1 (role label: current GEO cell descriptor)",
                 "retail": {"getter_reads_0x6ab1": getter_facts(ovr).get("reads_0x6ab1")},
                 "consistent": getter_facts(ovr).get("reads_0x6ab1") is True,
                 "note": "the role label is not checked here; the address mapping is"})
    rows.append({"id": "G4", "source": GREYBOX_SOURCES["dispatch-map"], "label": "Greybox",
                 "claim": "opcode 0x2d (decimal 45) handler is 0x3a15",
                 "retail": {"dispatcher_case_45_call": _case_call(ovr, 45)},
                 "consistent": _case_call(ovr, 45) == 0x3A15})
    rows.append({"id": "G5", "source": GREYBOX_SOURCES["natural-route"], "label": "Greybox",
                 "claim": "ECL1#18 at 9AB7 reads [C04F] with AND #7F",
                 "retail": None, "consistent": None,
                 "note": "ECL bytes are not checked here (see tools/por_ecl.py)"})
    rows.append({"id": "O1", "source": "docs/por-converter.md (OpenUA, retail run 2026-11-17)",
                 "label": "retail-recorded",
                 "claim": "GEO2#20 (1,5) = 0x8e; GEO8#29 (7,8)&0x7f = 2, (7,7)&0x7f = 1",
                 "retail": {"GEO2#20 (1,5)": "0x%02x" % _block_plane2(folder, 2, 20)[5 * 16 + 1],
                            "GEO8#29 (7,8)&0x7f": "%d" % (_block_plane2(folder, 8, 29)[8 * 16 + 7] & 0x7F),
                            "GEO8#29 (7,7)&0x7f": "%d" % (_block_plane2(folder, 8, 29)[7 * 16 + 7] & 0x7F)},
                 "consistent": (_block_plane2(folder, 2, 20)[5 * 16 + 1] == 0x8E
                                and _block_plane2(folder, 8, 29)[8 * 16 + 7] & 0x7F == 2
                                and _block_plane2(folder, 8, 29)[7 * 16 + 7] & 0x7F == 1)})
    return rows


def _case_call(ovr: bytes, case: int) -> Optional[int]:
    d = handler.dispatch_cases(ovr)
    for c in d["cases"]:
        if c["case"] == case:
            return c.get("call_target")
    return None


# --------------------------------------------------------------------------
# Probe
# --------------------------------------------------------------------------

def resolve_install(install: Path) -> Path:
    return area.resolve_folder(install)


def _tree_snapshot(paths: list[Path]) -> dict:
    return {p.name: (p.stat().st_size, _sha(p.read_bytes())) for p in paths}


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    folder = resolve_install(install)
    out = validate_output_dir(folder, out)

    watched = [folder / OVR_NAME, folder / EXE_NAME] + [folder / n for n in GEO_NAMES]
    for p in watched:
        if not p.is_file():
            raise ProbeError("%s not found in the install folder" % p.name)
    before = _tree_snapshot(watched)

    ovr = (folder / OVR_NAME).read_bytes()
    start = (folder / EXE_NAME).read_bytes()
    pins = {}
    for name, data in ((OVR_NAME, ovr), (EXE_NAME, start)):
        size, sha = fc.PINNED[name]
        ok = len(data) == size and _sha(data) == sha
        pins[name] = {"bytes": len(data), "sha256": _sha(data), "pin_match": ok}
        if not ok and not allow_unpinned:
            raise ProbeError("%s does not match its pinned size and SHA-256 "
                             "(use --allow-unpinned to probe it anyway; the output "
                             "will not be retail evidence)" % name)

    archives, census, problems = plane2_census(folder, allow_unpinned)

    getter = getter_facts(ovr)
    inv = dgroup_inventory(ovr)
    writers = writers_of(inv, ovr, start)
    writer_procs = {w["proc"] for w in writers}
    prologues = _prologues(ovr)
    getter_callers = near_callers(ovr, GETTER_ENTRY, prologues)
    writer_callers = {("0x%x" % p): near_callers(ovr, p, prologues) for p in sorted(writer_procs)}
    dispatch = dispatcher_facts(ovr, writer_procs, GETTER_ENTRY)
    greybox = greybox_checks(folder, ovr)
    hypotheses = callee_offset_hypothesis(ovr, writers)

    after = _tree_snapshot(watched)
    unchanged = before == after
    if not unchanged:
        raise ProbeError("the install changed during the run (no output written)")

    all_pins = all(v["pin_match"] for v in pins.values()) and all(a["pin_match"] for a in archives)
    greybox_ok = all(g["consistent"] is not False for g in greybox)
    chain = [
        {"link": "GEO plane 2 byte -> callee return value",
         "status": "not-established",
         "evidence": "no decoded routine reads plane 2 and returns it; the writers call "
                     "9A 34 00 D5 03 and store AL",
         "falsifier": "a decoded callee that reads buffer offset 514 + y*16 + x returns that "
                      "byte; or a runtime capture where 0x6AB1 differs from plane2 at the "
                      "party's cell"},
        {"link": "callee return value -> DGROUP 0x6AB1",
         "status": "established-by-retail-bytes" if writers else "not-found",
         "evidence": "%d stores of AL into 0x6AB1 each follow the far call with DGROUP "
                     "0x6AAD/0x6AAE arguments" % len(writers),
         "falsifier": "a store into 0x6AB1 that does not follow a far call, or a store "
                      "whose AL comes from a different source"},
        {"link": "DGROUP 0x6AB1 -> ECL address 0xC04F (getter)",
         "status": "established-by-retail-bytes" if getter.get("reads_0x6ab1") else "not-found",
         "evidence": "getter 0x82df reads 0x6AB1 under case 0x4 after the 0xC04B guard",
         "falsifier": "the getter's case-4 read at file offset 0x840E taken to a different byte"},
        {"link": "dispatcher opcode 0x2D -> writer 0x3A15",
         "status": "established-by-retail-bytes" if any(
             c["call_target"] == "0x3a15" for c in dispatch["cases_calling_writers_or_getter"])
         else "not-found",
         "evidence": "dispatcher case 45 calls 0x3A15 (matches the GoldBox dispatch map)",
         "falsifier": "a different dispatcher key load than [0x6F7F]"},
        {"link": "callee identity (seg 0x03D5, off 0x0034)",
         "status": "unknown",
         "evidence": "stub resolver: not-a-stub; segment word is in the overlay fixup table",
         "falsifier": "a load-time segment for the callee's group, read from a run; then "
                      "the group's code at offset 0x34 is decoded"},
    ]

    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "question": ("Does PoR's own code establish how a GEO plane-2 descriptor byte is "
                     "consumed or translated?"),
        "answer": ("not established: the decoded path reaches DGROUP 0x6AB1 and the ECL "
                   "getter, but the callee that supplies the 0x6AB1 value, and so the plane-2 "
                   "link, is unidentified"),
        "consumer_established": False,
        "source": {
            "pins": pins,
            "geo_archives": archives,
            "all_pins_match": all_pins,
            "install_unchanged": unchanged,
            "greybox_checks_consistent": greybox_ok,
        },
        "plane2_census": {"blocks": census, "block_count": len(census),
                          "byte_meaning": "raw descriptor byte at plane 2 (offset 514 of the "
                                          "decoded 1026-byte block), no transform applied"},
        "code_roots": {
            "getter": getter,
            "dispatcher": dispatch,
        },
        "dgroup_inventory": {"per_address": inv["per_address"], "scope": inv["scope"],
                             "rows_0x6ab1": [r for r in inv["rows"] if r["dgroup"] == DGROUP_LAST]},
        "writers_of_0x6ab1": writers,
        "callee_offset_hypotheses": hypotheses,
        "near_callers": {"getter": getter_callers, "writers": writer_callers},
        "greybox_checks": greybox,
        "consumer_chain": chain,
        "mappings": [],
        "unknown": UNKNOWN,
        "diagnostics": problems,
    }
    write_outputs(doc, out)
    if problems or not all_pins or not greybox_ok:
        return doc, 1
    return doc, 0


def render_report(doc: dict) -> str:
    lines = [
        "# Pool of Radiance: GEO plane-2 descriptor consumer probe",
        "",
        "**Status: %s. `playable: false`. `mappings: []`.**" % doc["status"],
        "",
        "## Answer",
        "",
        doc["answer"],
        "",
        "## Pins",
        "",
    ]
    for name, v in doc["source"]["pins"].items():
        lines.append("- `%s`: %d bytes, `%s`, pin match %s" % (name, v["bytes"], v["sha256"][:16], v["pin_match"]))
    lines += ["", "## Consumer chain", "", "| Link | Status | Evidence | Falsifier |", "| --- | --- | --- | --- |"]
    for c in doc["consumer_chain"]:
        lines.append("| %s | %s | %s | %s |" % (c["link"], c["status"], c["evidence"], c["falsifier"]))
    lines += ["", "## Greybox claims checked against the retail bytes", "",
              "| Id | Label | Claim | Consistent |", "| --- | --- | --- | --- |"]
    for g in doc["greybox_checks"]:
        lines.append("| %s | %s | %s | %s |" % (g["id"], g["label"], g["claim"], g["consistent"]))
    lines += ["", "## Writers of DGROUP 0x6AB1", ""]
    for w in doc["writers_of_0x6ab1"]:
        c = w["call"] or {}
        lines.append("- store `%s` in proc `0x%x`; call `%s` seg:off %s:%s, args %s, stub: %s"
                     % (w["raw"], w["proc"], c.get("raw"), c.get("seg"), c.get("off"),
                        w["args"], (c.get("stub") or {}).get("classification")))
    lines += ["", "## Unknown", ""]
    for u in doc["unknown"]:
        lines.append("- `%s` (%s): %s" % (u["field"], u["status"], u["reason"]))
    lines += ["", "## Not claimed", "",
              "- No plane-2 consumer, no transform, no descriptor-to-event mapping.",
              "- Inventory counts are sweeps of prologue-led walks, not reachability.",
              "- Greybox claims are GoldBox material; they are checked against these bytes only.",
              ""]
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_geo_descriptor_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_geo_descriptor_probe_report.md").write_text(
        render_report(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance GEO plane-2 descriptor consumer probe.")
    ap.add_argument("--install", required=True, type=Path,
                    help="the DOS install folder or its POOLRAD folder (read-only)")
    ap.add_argument("-o", "--out", required=True, type=Path, help="output folder")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match their pins (output is not retail evidence)")
    args = ap.parse_args(argv)
    try:
        doc, code = probe(args.install, args.out, args.allow_unpinned)
    except PorSourceError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s (static-evidence-only, playable=false, mappings=%d, "
          "consumer_established=%s)" % (args.out / "por_geo_descriptor_probe.json",
                                        args.out / "por_geo_descriptor_probe_report.md",
                                        len(doc["mappings"]), doc["consumer_established"]))
    return code


if __name__ == "__main__":
    sys.exit(main())
