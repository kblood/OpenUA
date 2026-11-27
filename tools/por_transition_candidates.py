#!/usr/bin/env python3
"""Pool of Radiance area-transition candidates from the ECL scripts (T12.6a).

Status: CANDIDATE CENSUS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.
Every candidate here is a STATIC reading of one ECL instruction. No transition is shown to
fire, no trigger cell is shown, and no FRUA module is written. The one live check that could
confirm a candidate is listed in the shortlist, and it is not run here.

Question: which ECL instructions in areas 1..8 could change the area, and what do the
nearby instructions say about the destination and the party position?

Candidate types (opcode names are the decoder's GoldBox-derived labels, unverified):
  * ``load-geo``      opcode 0x21 LOAD_FILES. Read as a BLOCK LOAD (hypothesis, see
                      BLOCK_LOAD_READING): operand 1 is the GEO block id, the file is this ECL's
                      area (GEO<area>.DAX), and operand 2 is a type code (2 in nearly every site).
                      The GEO target is NOT established (docs/por-ecl-21-dispatch-probe.md).
  * ``new-ecl``       opcode 0x20 NEWECL. Switches to another ECL block; it may stay in the area.
                      Reported with the destination block only if the same archive holds it.
  * ``position-set``  a write-class instruction (SAVE, ADD, SUBTRACT, MULTIPLY, DIVIDE, RANDOM,
                      AND, OR, SAVE_TABLE) whose address operand is an ECL word of the party
                      position: 0xC04B x, 0xC04C y, 0xC04D facing (docs/por-ecl-var-refs.md, a
                      hypothesis). Which operand slot is the destination is NOT established, so
                      every such reference is labelled "direction unverified".

Walks: each block is walked under both framings (``conservative`` and ``spec-menus``,
tools/por_ecl.py). Candidate records come from the union of the two walks. Nearby-instruction
windows use the ``spec-menus`` walk. Walk coverage is reported per block; candidates past a walk
stop are not in the census.

Pairing: ECL<n>.DAX/<id> is assumed to run with GEO<n>.DAX/<id> (the notes confirm this for
2/20 only, docs/por-ecl-event-dispatch.md). It is used only to name the source map.

Plane-2 trigger: for every candidate the trigger status is ``unknown``. The map from a GEO
plane-2 value to an ECL entry is hypothesis D in docs/por-ecl-event-dispatch.md, not established.

Global ids (T12.6c): block ids are resolved across the archives. The install is checked once
(``static_id_check``): every ECL id must occur in exactly one of ECL1..8.DAX and every GEO id in
exactly one of GEO1..8.DAX. A NEWECL or LOAD_FILES target is resolved first in the source
archive (as before), then in the single other archive that holds the id. An id held by more
than one archive is REFUSED for global resolution (``refused-duplicate``); the edge is not
followed. Block id 0 is a real block (live observation, docs/por-transition-live.md), not a
sentinel. Literal 255 is the filler operand of the block-load pattern and of other loads; it is
never looked up (no block 255 exists in the install). ``sentinel`` is reported for it.

Static graph: nodes are ECL blocks. A same-archive NEWECL costs 0. A cross-archive NEWECL
(unique id, other archive) is followed as a HYPOTHESIS edge at cost 1, so same-archive routes rank
first. A block load to a block with a script costs 1 (Dijkstra from ECL2/20); a load into another
archive is a hypothesis edge. Every followed edge records whether it is a hypothesis. Edges that
are not followed (sentinel, refused duplicate, absent, variable) are listed in
``static_graph.frontier``.

Party-word ties (T12.6c): for each NEWECL / LOAD_FILES, the COMPARE / COMPARE_AND instructions
within WINDOW of it that read 0xC04B, 0xC04C or 0xC04D give literal values. The tie is a
``static-candidate``. The facing value is given under both readings (byte code N=0,E=2,S=4,W=6
and index code N=0,E=1,S=2,W=3); neither is chosen. The instruction offsets are listed.

Live route probes (T12.6c): from the saved start (15,4) facing W the observed gateway is
``left, left, up`` (into GEO3/0 at (0,4) facing E). Routes inside GEO3/0 are searched over the
same unconditional passability rule (slot 0 or door 1), with keys ``left`` (turn left) and ``up``
(forward). ``next_live_probes`` lists at most eight. A predicted destination is given only when a
party-word tie in the GEO3/0 script matches the exit cell and facing.

Shortlist: up to five block-load candidates whose GEO block exists and differs from the source,
ordered by static cost from the start (2/20, slums; docs/por-runtime-observations.md), then by a
known destination script, then by nearby party-word writes. A shortfall is reported when fewer than
five meet the rule. The trigger cell of a candidate is unknown; no probe is derived from the
shortlist.

Inputs: ``--install DIR`` (ECL1..8.DAX and GEO1..8.DAX in DIR or DIR/POOLRAD), read only.
Outputs: ``-o OUT`` writes ``por_transition_candidates.json`` and ``.md``. OUT must be inside a
folder named ``data`` (git-ignored) and must not be inside the install.
Deterministic: no timestamps, no absolute paths.

Usage:
  python tools/por_transition_candidates.py --install "PATH/TO/POOLRAD" -o data/work/por-transitions

Exit: 0 written; 2 named refusal (bad container, bad arguments, unsafe output folder).
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import sys
from collections import Counter, deque
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_map as pm  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

SCHEMA = "openua.por-transition-candidates"
SCHEMA_VERSION = 1
STATUS = "candidate-census (static; playable: false)"
JSON_NAME = "por_transition_candidates.json"
MD_NAME = "por_transition_candidates.md"
AREAS = tuple(range(1, 9))
FRAMINGS = E.FRAMINGS  # ("conservative", "spec-menus")
WINDOW = 12            # instructions either side of a candidate, on the spec-menus walk
SHORTLIST_N = 5
START = {"area": 2, "block_id": 20, "x": 15, "y": 4, "facing": 6}

OP_LOAD_GEO = 0x21
OP_NEWECL = 0x20
TEXT_OPCODES = (0x11, 0x12, 0x33)     # PRINT, PRINTCLEAR, PRINT_RETURN
MENU_OPCODES = (0x15, 0x2B)           # VERTICAL_MENU, HORIZONTAL_MENU (spec-menus names)
WRITE_MNEMONICS = ("SAVE", "ADD", "SUBTRACT", "MULTIPLY", "DIVIDE", "RANDOM", "AND", "OR",
                   "SAVE_TABLE")
PARTY_WORDS = {0xC04B: "x", 0xC04C: "y", 0xC04D: "facing"}
ADDRESS_CODES = (0x01, 0x03, 0x81)   # memory-ref-3byte (x2) and runtime-pointer: a word address
OPERAND_KIND = {0x00: "literal-imm8", 0x02: "literal-imm16", 0x01: "memory-ref-3byte",
                0x03: "memory-ref-3byte", 0x7F: "memory-ref-2byte", 0x81: "runtime-pointer",
                0x80: "string"}

# Facing codes (docs/por-runtime-observations.md): N=0, E=2, S=4, W=6. Compass labels for the
# edges come from por_map.decode_gen1_geo, which the notes accept for the one observed cell.
FACING_NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
DELTA = {"N": (0, -1), "E": (1, 0), "S": (0, 1), "W": (-1, 0)}
FACING_OF = {"N": 0, "E": 2, "S": 4, "W": 6}

# Live observations cited in the notes. Used only to label fields "observed-live".
OBSERVED_TEXT = [
    ("YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN", 128, "docs/por-ecl-event-dispatch.md"),
    ("SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", 129, "docs/por-ecl-event-dispatch.md"),
    ("A HEALTHY-LOOKING GOBLIN IS INSTRUCTING", 130, "docs/por-ecl-entry-table.md"),
    ("A LARGE ORC RAISES HIS HEAD AND SNARLS,", 137, "docs/por-ecl-event-dispatch.md"),
    ("GUARDS RUN TO INTERCEPT YOU.", 141, "docs/por-ecl-event-dispatch.md"),
    ("YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS.", "gateway", "docs/por-transition-live.md"),
]
OBSERVED_PLANE2_IN_2_20 = [128, 129, 130, 137, 141]
OBSERVED_POSITIONS = [
    {"geo": 2, "block_id": 20, "x": 15, "y": 4, "facing": 6,
     "source": "docs/por-runtime-observations.md (one session; start cell)"},
    {"geo": 2, "block_id": 20, "x": 14, "y": 10, "facing": 6,
     "source": "docs/por-geo-door-semantics.md (GoldBox DOSBox-X trace, cited, not re-run)"},
]

# Live observation (docs/por-transition-live.md, one run, both directions). Only these two
# exact pairs are observed-live. The instruction that ran is NOT observed.
OBSERVED_TRANSITIONS = [
    {"from": {"area": 2, "block_id": 20, "x": 15, "y": 4, "facing": "E"},
     "to": {"area": 3, "block_id": 0, "x": 0, "y": 4, "facing": "E"},
     "source": "docs/por-transition-live.md (step 'up' from 15,4 E; facing kept)"},
    {"from": {"area": 3, "block_id": 0, "x": 0, "y": 4, "facing": "W"},
     "to": {"area": 2, "block_id": 20, "x": 15, "y": 4, "facing": "W"},
     "source": "docs/por-transition-live.md (step 'up' from 0,4 W; facing kept)"},
]
SAVE_START_KEYS = ["left", "left", "up"]   # docs/por-transition-live.md, the observed gateway
SENTINEL_BLOCK_IDS = {255}                 # operand filler; not a block id (see docstring)
IF_OPCODES = (0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B)   # IF_EQ .. IF_GE (test the last compare)
COMPARE_MNEMONICS = ("COMPARE", "COMPARE_AND")
PROBE_N = 8

NOT_CLAIMED = [
    "no candidate is shown to change the area in the game, except the two observed-live pairs",
    "no trigger cell and no plane-2 value is shown for any candidate",
    "no opcode semantics: names are GoldBox-derived hypotheses",
    "no destination GEO block is shown to be the one the game loads",
    "the instruction that ran for the observed gateway is not shown (ECL2/20 0x005F is a hypothesis)",
    "no FRUA module, event or passage is written",
]

LABEL_STATIC = "static"
LABEL_CANDIDATE = "static-candidate"
LABEL_OBSERVED = "observed-live"
LABEL_UNKNOWN = "unknown"


class ToolError(Exception):
    """A named refusal: bad source, malformed archive, or unsafe output folder."""


# --------------------------------------------------------------------------
# Output policy
# --------------------------------------------------------------------------

def check_outdir(install: Path, out: Path) -> Path:
    resolved = Path(out).resolve()
    if not any(p.name.lower() == "data" for p in resolved.parents):
        raise ToolError("output %s is not inside a folder named 'data'; nothing written" % out)
    inst = Path(install).resolve()
    if resolved == inst or inst in resolved.parents:
        raise ToolError("output is inside the install folder; refusing to write there")
    if resolved.exists() and not resolved.is_dir():
        raise ToolError("output path exists and is not a folder")
    return resolved


# --------------------------------------------------------------------------
# Archive readers
# --------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_ecl(path: Path, name: str, area: int) -> tuple[dict, list[dict]]:
    """Return (archive record, block records). A block that does not decode is kept with a
    status, so the census still covers the rest of the archive."""
    data = path.read_bytes()
    try:
        entries, base = E.parse_dax(data)
    except E.EclError as exc:
        raise ToolError("%s container error: %s" % (name, exc))
    ids = Counter(e.block_id for e in entries)
    blocks: list[dict] = []
    for e in entries:
        rec = {"archive": name, "area": area, "toc_index": e.index, "block_id": e.block_id,
               "block_id_repeated": ids[e.block_id] > 1, "status": "ok", "block": None}
        comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
        try:
            block = E.rle_decode(comp, e.raw_size)
            E.parse_header(block)
            rec["block"] = block
        except E.EclError as exc:
            rec["status"] = "undecodable"
            rec["detail"] = str(exc)
        blocks.append(rec)
    arch = {"archive": name, "area": area, "present": True, "file_bytes": len(data),
            "sha256": _sha(data), "blocks_total": len(entries)}
    return arch, blocks


def read_geo(path: Path, name: str, area: int) -> tuple[dict, list[dict]]:
    data = path.read_bytes()
    try:
        entries, base = pm.parse_dax(data)
    except pm.PorMapError as exc:
        raise ToolError("%s container error: %s" % (name, exc))
    ids = Counter(e.block_id for e in entries)
    blocks: list[dict] = []
    for e in entries:
        rec = {"archive": name, "area": area, "toc_index": e.index, "block_id": e.block_id,
               "block_id_repeated": ids[e.block_id] > 1, "status": "ok", "cells": None}
        comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
        try:
            raw = pm.rle_decode(comp, e.raw_size)
            rec["cells"] = pm.decode_gen1_geo(raw)
        except pm.PorMapError as exc:
            rec["status"] = "undecodable"
            rec["detail"] = str(exc)
        blocks.append(rec)
    arch = {"archive": name, "area": area, "present": True, "file_bytes": len(data),
            "sha256": _sha(data), "blocks_total": len(entries)}
    return arch, blocks


# --------------------------------------------------------------------------
# Operand helpers (dict form from por_ecl.operand_dict)
# --------------------------------------------------------------------------

def literal_value(o: dict) -> Optional[int]:
    if o["code"] == 0x00:
        return o["high"]
    if o["code"] == 0x02:
        return o["word"]
    return None


def address_word(o: dict) -> Optional[int]:
    if o["code"] in ADDRESS_CODES:
        return o["word"]
    return None


def operand_view(slot: str, o: dict) -> dict:
    kind = OPERAND_KIND.get(o["code"], "other-code-0x%02X" % o["code"])
    value = literal_value(o)
    if value is None and o["code"] in ADDRESS_CODES:
        value = o["word"]
    if o["code"] == 0x7F:
        value = o["high"]
    return {"slot": slot, "code": "0x%02X" % o["code"], "kind": kind, "value": value,
            "offset": o["offset"]}


def _short_text(block: bytes, opd: dict) -> Optional[str]:
    """Candidate text of a complete 0x80 operand (pinned-retail static codec, not accepted)."""
    if opd["code"] != 0x80 or "string_len" not in opd:
        return None
    rec = E.por_string_record(block, SimpleNamespace(code=0x80, string_len=opd["string_len"],
                                                     offset=opd["offset"]))
    return rec.get("candidate_text") if rec.get("status") in ("candidate", "empty") else None


def _observed_text_match(text: Optional[str]) -> Optional[dict]:
    """Observed-live label for a candidate's nearest text. Only the ECL2/20 texts (integer ids)
    label a candidate. The gateway text is kept for reference: it is observed on screen, but
    its instruction is not located, so it must not label any candidate observed-live."""
    if not text:
        return None
    for prefix, text_id, source in OBSERVED_TEXT:
        if isinstance(text_id, int) and text.startswith(prefix):
            return {"observed_id": text_id, "source": source}
    return None


# --------------------------------------------------------------------------
# Walk one block and collect the candidate records
# --------------------------------------------------------------------------

def walk_both(block: bytes) -> tuple[list, list, dict]:
    """Return (spec-menus instruction list, union of instructions by offset, stops)."""
    walks = {}
    stops = {}
    for fr in FRAMINGS:
        insts, _edges, stop = E.walk_block(block, fr)
        walks[fr] = insts
        stops[fr] = {"kind": stop.kind, "offset": stop.offset,
                     "opcode": None if stop.opcode is None else "0x%02X" % stop.opcode}
    spec = walks["spec-menus"]
    by_off: dict[int, dict] = {}
    for fr in FRAMINGS:
        for ins in walks[fr]:
            rec = by_off.setdefault(ins.offset, {"ins": ins, "framings": []})
            rec["framings"].append(fr)
    return spec, by_off, stops


def party_refs(ins) -> list[dict]:
    out = []
    for group, ops in (("op", ins.operands), ("cnt", ins.count_operands)):
        for k, o in enumerate(ops):
            w = address_word(o)
            if w in PARTY_WORDS:
                out.append({"slot": "%s%d" % (group, k + 1), "word": "0x%04X" % w,
                            "field": PARTY_WORDS[w], "offset": o["offset"]})
    return out


def _all_ops(ins) -> list[dict]:
    return list(ins.operands) + list(ins.count_operands)


def nearby_position_writes(spec: list, k: int) -> list[dict]:
    """Write-class instructions within WINDOW of spec[k] that reference a party word."""
    out = []
    lo, hi = max(0, k - WINDOW), min(len(spec), k + WINDOW + 1)
    for j in range(lo, hi):
        if j == k:
            continue
        ins = spec[j]
        if ins.mnemonic not in WRITE_MNEMONICS:
            continue
        for ref in party_refs(ins):
            others = [literal_value(o) for o in _all_ops(ins) if address_word(o) is None
                      and literal_value(o) is not None]
            out.append({"offset": ins.offset, "offset_hex": "0x%04X" % ins.offset,
                        "mnemonic": ins.mnemonic, "delta_instructions": j - k,
                        "field": ref["field"], "word": ref["word"], "slot": ref["slot"],
                        "other_literals": others, "direction": "unverified"})
    return out


def nearest(spec: list, k: int, pred) -> Optional[tuple[int, object]]:
    best = None
    for j, ins in enumerate(spec):
        if j == k or not pred(ins):
            continue
        d = j - k
        key = (abs(d), d > 0)
        if best is None or key < best[0]:
            best = (key, j, ins)
    if best is None:
        return None
    return best[1] - k, best[2]


def nearest_text(block: bytes, spec: list, k: int) -> Optional[dict]:
    def is_text(ins):
        return ins.opcode in TEXT_OPCODES and bool(ins.operands) and ins.operands[0]["code"] == 0x80
    hit = nearest(spec, k, is_text)
    if hit is None:
        return None
    d, ins = hit
    text = _short_text(block, ins.operands[0])
    match = _observed_text_match(text)
    return {"offset": ins.offset, "offset_hex": "0x%04X" % ins.offset, "mnemonic": ins.mnemonic,
            "delta_instructions": d, "candidate_text": text,
            "observed_match": match}


def nearest_menu(block: bytes, spec: list, k: int) -> Optional[dict]:
    hit = nearest(spec, k, lambda ins: ins.opcode in MENU_OPCODES)
    if hit is None:
        return None
    d, ins = hit
    items = []
    for o in ins.count_operands:
        if o["code"] == 0x80:
            items.append(_short_text(block, o))
    return {"offset": ins.offset, "offset_hex": "0x%04X" % ins.offset, "mnemonic": ins.mnemonic,
            "delta_instructions": d, "items": items[:8], "item_count": len(items)}


BLOCK_LOAD_READING = ("hypothesis: operand 1 is the GEO block id, the file is this ECL's area "
                      "(GEO<area>.DAX, pairing ECL n/b <-> GEO n/b); operand 2 is a type code "
                      "(2 in nearly every site), not a file number")


def resolve_id(kind: str, area: int, bid: int, by_area: dict, by_id: dict) -> dict:
    """Resolve one block id of ``kind`` ("ECL" or "GEO") referenced from ``area``.

    Order: the source archive first (``exists`` / ``ambiguous-block-id``); then the global
    reading. A global reading exists only when the id is held by exactly one archive, which is
    then a HYPOTHESIS (``exists-cross-archive``). An id held by more than one archive is refused
    (``refused-duplicate``). 255 is never looked up (``sentinel``). Block 0 is an ordinary id."""
    if bid in SENTINEL_BLOCK_IDS:
        return {"status": "sentinel", "kind": kind, "block_id": bid,
                "why": "255 is the filler operand, not a block id; no block 255 is in the install"}
    same = by_area.get((area, bid), [])
    if len(same) > 1:
        return {"status": "ambiguous-block-id", "kind": kind, "block_id": bid,
                "toc_indices": [r["toc_index"] for r in same]}
    if len(same) == 1:
        r = same[0]
        return {"status": "exists", "kind": kind, "block_id": bid, "archive": r["archive"],
                "toc_index": r["toc_index"], "area_of": r["area"]}
    everywhere = by_id.get(bid, [])
    archives = sorted({r["archive"] for r in everywhere})
    if not everywhere:
        return {"status": "absent", "kind": kind, "block_id": bid}
    if len(everywhere) > 1:
        return {"status": "refused-duplicate", "kind": kind, "block_id": bid, "archives": archives,
                "why": "id is held by %d entries in %s; global resolution refused"
                       % (len(everywhere), ", ".join(archives))}
    r = everywhere[0]
    return {"status": "exists-cross-archive", "kind": kind, "block_id": bid,
            "archive": r["archive"], "toc_index": r["toc_index"], "area_of": r["area"],
            "why": "HYPOTHESIS: absent from the source archive; the only archive holding this id is %s"
                   % r["archive"]}


def static_id_check(ecl_all: list[dict], geo_all: list[dict]) -> dict:
    """Verify the static fact: each ECL id in one archive only, each GEO id in one archive only.
    Uses every TOC entry (decoded or not). Refusals are per id; this only reports them."""
    out = {}
    for kind, recs in (("ECL", ecl_all), ("GEO", geo_all)):
        per: dict[int, list[dict]] = {}
        for r in recs:
            per.setdefault(r["block_id"], []).append(r)
        across = sorted(b for b, rs in per.items() if len({r["archive"] for r in rs}) > 1)
        within = sorted(b for b, rs in per.items() if len(rs) > len({r["archive"] for r in rs}))
        out[kind] = {"ids": len(per), "min_id": min(per) if per else None,
                     "max_id": max(per) if per else None,
                     "ids_in_more_than_one_archive": across,
                     "ids_repeated_within_one_archive": within,
                     "each_id_in_exactly_one_archive": not across and not within}
    out["static_fact_holds"] = (out["ECL"]["each_id_in_exactly_one_archive"]
                                and out["GEO"]["each_id_in_exactly_one_archive"])
    return out


def dest_geo_block(ins, area: int, source_block: int, ctx) -> dict:
    """Destination under the block-load reading (BLOCK_LOAD_READING), resolved globally.

    The target map's area is the archive that holds the id (the source area when it is there).
    The script is the ECL block with the same id in that same area (pairing hypothesis)."""
    op1, op2, op3 = (ins.operands + [None, None, None])[:3]
    v1 = literal_value(op1) if op1 is not None else None
    v2 = literal_value(op2) if op2 is not None else None
    v3 = literal_value(op3) if op3 is not None else None
    pattern = "block-load" if (v2 == 2 and v3 == 255) else "other-operand-pattern"
    rec = {"reading": BLOCK_LOAD_READING, "pattern": pattern,
           "operand_values": [v1, v2, v3], "block_id": v1, "file": area}
    if v1 is None:
        rec.update(status="variable-block-id", geo={"status": "not-static"},
                   same_block=None, script={"status": "not-static"}, target_area=None)
        return rec
    geo = resolve_id("GEO", area, v1, ctx.geo_index, ctx.geo_global)
    tgt_area = geo.get("area_of", area) if geo["status"] in ("exists", "exists-cross-archive") else None
    if tgt_area is not None:
        srecs = ctx.ecl_index.get((tgt_area, v1), [])
        script = ({"status": "exists", "archive": srecs[0]["archive"], "toc_index": srecs[0]["toc_index"]}
                  if len(srecs) == 1 else {"status": "absent"})
        if len(srecs) > 1:
            script = {"status": "ambiguous-block-id"}
    else:
        script = {"status": "not-applicable"}
    same_block = (tgt_area == area and v1 == source_block) if tgt_area is not None else None
    rec.update(status=geo["status"], geo=geo, same_block=same_block, script=script,
               target_area=tgt_area)
    return rec


def dest_ok(c: dict) -> bool:
    """A load-geo destination counts when the GEO block exists (same area or the one global
    archive) and is a different block (a different area, or a different id)."""
    d = c["destination"]
    return d["status"] in ("exists", "exists-cross-archive") and d["same_block"] is False


def dest_ecl_for_newecl(ins, area: int, ctx) -> dict:
    lits = [literal_value(o) for o in ins.operands]
    b = lits[0] if lits and lits[0] is not None else None
    if b is None:
        return {"status": "not-literal", "block_id": None, "same_archive": None, "any_archive": []}
    rec = resolve_id("ECL", area, b, ctx.ecl_index, ctx.ecl_global)
    rec["same_archive"] = ({"archive": rec["archive"], "toc_index": rec["toc_index"]}
                           if rec["status"] == "exists" else None)
    rec["any_archive"] = sorted({r["archive"] for r in ctx.ecl_global.get(b, [])})
    return rec


def landing_from(writes: list[dict]) -> Optional[dict]:
    out = {"x": None, "y": None, "facing": None}
    for w in writes:
        if len(w["other_literals"]) == 1 and out.get(w["field"]) is None:
            out[w["field"]] = w["other_literals"][0]
    if all(v is None for v in out.values()):
        return None
    return dict(out, evidence=LABEL_CANDIDATE,
                basis="nearest literal store to the party word; value slot and direction unverified")


def geo_source_status(geo_index: dict, area: int, block_id: int) -> dict:
    recs = geo_index.get((area, block_id), [])
    if not recs:
        return {"status": "absent", "boundary_open_exits": None, "plane2_nonzero": None}
    if len(recs) > 1:
        return {"status": "ambiguous-block-id", "boundary_open_exits": None,
                "plane2_nonzero": None}
    cells = recs[0]["cells"]
    open_exits = 0
    for c in cells:
        for k, (dx, dy) in DELTA.items():
            nx, ny = c["x"] + dx, c["y"] + dy
            if not (0 <= nx < pm.GRID_W and 0 <= ny < pm.GRID_H) and c["edges"][k][0] == 0:
                open_exits += 1
    return {"status": "bound", "boundary_open_exits": open_exits,
            "plane2_nonzero": sum(1 for c in cells if c["planes"][2])}


def plane2_trigger() -> dict:
    return {"status": LABEL_UNKNOWN,
            "reason": "GEO plane-2 value -> ECL entry map is hypothesis D in "
                      "docs/por-ecl-event-dispatch.md, not established; no static path shown"}


def compare_pairs(ins) -> list[tuple[dict, dict]]:
    """(variable, literal) pairs of a COMPARE (one pair) or COMPARE_AND (two pairs)."""
    ops = list(ins.operands)
    return [(ops[i], ops[i + 1]) for i in range(0, len(ops) - 1, 2)]


def guard_window(spec: list, k: int) -> dict:
    """Party-word compares and IF_* branches within WINDOW of spec[k] (spec-menus walk).

    Only literal compare values are kept; a variable compared with a variable is not a tie."""
    compares: list[dict] = []
    branches: list[dict] = []
    lo, hi = max(0, k - WINDOW), min(len(spec), k + WINDOW + 1)
    for j in range(lo, hi):
        if j == k:
            continue
        ins = spec[j]
        d = j - k
        if ins.opcode in IF_OPCODES:
            branches.append({"offset_hex": "0x%04X" % ins.offset, "mnemonic": ins.mnemonic,
                             "delta_instructions": d})
        if ins.mnemonic not in COMPARE_MNEMONICS:
            continue
        for var, lit in compare_pairs(ins):
            w = address_word(var)
            v = literal_value(lit)
            if w in PARTY_WORDS and v is not None:
                compares.append({"offset_hex": "0x%04X" % ins.offset, "mnemonic": ins.mnemonic,
                                 "field": PARTY_WORDS[w], "word": "0x%04X" % w, "literal": v,
                                 "delta_instructions": d})
    return {"compares": compares, "branches": branches, "window_instructions": WINDOW,
            "governing": governing_compare(spec, k), "immediate_branch": immediate_branch(spec, k)}


SENSE = {0x16: "equal", 0x17: "not-equal", 0x18: "less", 0x19: "greater", 0x1A: "less-or-equal",
         0x1B: "greater-or-equal"}


def immediate_branch(spec: list, k: int) -> Optional[dict]:
    """The IF_* instruction directly before spec[k], with the sense in which it lets k run."""
    if k == 0 or spec[k - 1].opcode not in IF_OPCODES:
        return None
    ins = spec[k - 1]
    return {"offset_hex": "0x%04X" % ins.offset, "mnemonic": ins.mnemonic,
            "sense": SENSE[ins.opcode]}


def governing_compare(spec: list, k: int) -> Optional[dict]:
    """The nearest COMPARE / COMPARE_AND before spec[k] within WINDOW, with its party pairs.

    Flags are only set by compares, so this is the compare an IF_* before spec[k] tests. It is
    reported even when it reads no party word (``pairs`` then empty)."""
    for j in range(k - 1, max(-1, k - WINDOW - 1), -1):
        ins = spec[j]
        if ins.mnemonic not in COMPARE_MNEMONICS:
            continue
        pairs = []
        for var, lit in compare_pairs(ins):
            w = address_word(var)
            v = literal_value(lit)
            if w in PARTY_WORDS and v is not None:
                pairs.append({"field": PARTY_WORDS[w], "literal": v})
        return {"offset_hex": "0x%04X" % ins.offset, "mnemonic": ins.mnemonic,
                "delta_instructions": j - k, "pairs": pairs}
    return None


def cell_tie(guard: Optional[dict]) -> Optional[dict]:
    """A static-candidate tie for one NEWECL / LOAD_FILES.

    x and y are the literal values of the party-word compares in WINDOW (branch sense not
    checked). The FACING tie needs the governing compare (the nearest compare before the
    instruction) to read the facing word, and the immediate IF_* to say the instruction runs on
    EQUAL. Only then is a (cell, facing) edge given. Facing is shown under the byte reading (N0
    E2 S4 W6) and the index reading (N0 E1 S2 W3); neither is chosen. A not-equal branch gives no
    edge: the instruction runs for every facing except that one."""
    if guard is None:
        return None
    comp = guard["compares"]
    by = {f: sorted({c["literal"] for c in comp if c["field"] == f}) for f in ("x", "y")}
    offs = sorted({c["offset_hex"] for c in comp})
    gov = guard.get("governing")
    imm = guard.get("immediate_branch")
    sense = imm["sense"] if imm else "no-immediate-branch"
    gov_facing = [p["literal"] for p in gov["pairs"] if p["field"] == "facing"] if gov else []
    fl = gov_facing[0] if len(gov_facing) == 1 else None
    fb = FACING_NAME.get(fl) if fl in (0, 2, 4, 6) else None
    fi = FACING_NAME.get(2 * fl) if fl in (0, 1, 2, 3) else None
    ambiguous = [f for f in by if len(by[f]) > 1]
    x = by["x"][0] if len(by["x"]) == 1 else None
    y = by["y"][0] if len(by["y"]) == 1 else None
    edges = []
    if sense == "equal" and fl is not None and (fb or fi):
        for reading, name in (("byte", fb), ("index", fi)):
            if name and x is not None and y is not None:
                edges.append({"x": x, "y": y, "facing": name, "reading": reading})
    if ambiguous or len(gov_facing) > 1:
        status = "ambiguous-literals"
    elif edges:
        status = "cell"
    elif sense == "equal" and fl is not None:
        status = "facing-only"
    elif sense == "not-equal" and fl is not None:
        status = "not-equal-facing"
    elif x is not None or y is not None or fl is not None:
        status = "partial"
    else:
        status = "unbound"
    return {"status": status, "label": LABEL_CANDIDATE, "x": x, "y": y,
            "x_values": by["x"], "y_values": by["y"], "branch_sense": sense,
            "governing_compare": gov["offset_hex"] if gov else None,
            "facing_literal": fl,
            "facing_byte_reading": fb if sense == "equal" else None,
            "facing_index_reading": fi if sense == "equal" else None,
            "facing_not_equal_reading": (fb, fi) if sense == "not-equal" else None,
            "edges": edges, "compare_offsets": offs,
            "basis": "x, y: party-word compares within WINDOW (sense not checked). facing: governing "
                     "compare must read 0xC04D and the immediate IF_* must say equal. Hypothesis "
                     "mapping 0xC04B x, 0xC04C y, 0xC04D facing (docs/por-ecl-var-refs.md); the "
                     "instruction is not shown to run"}


def tie_matches_exit(tie: Optional[dict], x: int, y: int, facing: str) -> bool:
    """True when a tie's (cell, facing) edge is this exit. Only 'equal'-sense edges count."""
    if not tie:
        return False
    return any(e["x"] == x and e["y"] == y and e["facing"] == facing for e in tie["edges"])


# --------------------------------------------------------------------------
# Walks inside one map (keys: left = turn left, up = forward)
# --------------------------------------------------------------------------

def _door_label(door: int) -> str:
    return "door-1 (secret/auto door; passable by the rule)" if door == 1 else "open (slot 0)"


def _state_label(st: tuple) -> str:
    return "(%d,%d) %s" % (st[0], st[1], FACING_NAME[st[2]])


def route_search(cells: list[dict], start: tuple[int, int, int]) -> dict:
    """Shortest key sequences from ``start`` = (x, y, facing code) under the unconditional rule.

    Moves: ``left`` turns the party left (facing code - 2, mod 8: W->S->E->N->W); ``up`` steps
    forward when the edge is passable (slot 0 or door 1, pm._passable_unconditionally). Breadth-
    first, so each key sequence is the shortest under this rule. Deterministic: ``left`` is tried
    before ``up``.

    Returns {"reached_cells", "exits", "bumps"}:
      exits  - a passable edge that leaves the map (its key sequence ends with ``up``);
      bumps  - a blocked forward edge whose far side is off the map or not reached (a separator
               of the reached region). Pressing ``up`` there is a TEST of the blocked edge: the
               rule says nothing happens. Walls inside the reached region are not listed."""
    by_xy = {(c["x"], c["y"]): c for c in cells}
    parent: dict[tuple, Optional[tuple]] = {start: None}
    q = deque([start])
    while q:
        st = q.popleft()
        x, y, f = st
        turned = (x, y, (f - 2) % 8)
        if turned not in parent:
            parent[turned] = (st, "left")
            q.append(turned)
        name = FACING_NAME[f]
        dx, dy = DELTA[name]
        slot, door = by_xy[(x, y)]["edges"][name]
        if not pm._passable_unconditionally(slot, door):
            continue
        nxt = (x + dx, y + dy, f)
        if (nxt[0], nxt[1]) in by_xy and nxt not in parent:
            parent[nxt] = (st, "up")
            q.append(nxt)
    reached = {(st[0], st[1]) for st in parent}
    exits: list[dict] = []
    bumps: list[dict] = []
    for st in parent:
        x, y, f = st
        name = FACING_NAME[f]
        dx, dy = DELTA[name]
        slot, door = by_xy[(x, y)]["edges"][name]
        far = (x + dx, y + dy)
        off = far not in by_xy
        if pm._passable_unconditionally(slot, door):
            if off:
                keys, states = _unwind(parent, st)
                exits.append({"x": x, "y": y, "facing": name, "facing_code": f,
                              "keys": keys + ["up"], "keys_count": len(keys) + 1,
                              "cells": [_state_label(s_) for s_ in states],
                              "doors_on_path": _doors_on_path(parent, st, by_xy),
                              "edge": _door_label(door), "slot": slot, "door": door})
        elif off or far not in reached:
            keys, states = _unwind(parent, st)
            bumps.append({"x": x, "y": y, "facing": name, "facing_code": f,
                          "keys": keys + ["up"], "keys_count": len(keys) + 1,
                          "cells": [_state_label(s_) for s_ in states],
                          "doors_on_path": _doors_on_path(parent, st, by_xy),
                          "edge": "blocked: slot %d door %d (%s)" % (
                              slot, door, "map edge" if off else "separates the reached region"),
                          "slot": slot, "door": door, "map_edge": off})
    events: dict[tuple[int, int], dict] = {}
    for st in parent:
        x, y, f = st
        if (x, y) == (start[0], start[1]) or not by_xy[(x, y)]["planes"][2]:
            continue
        keys, states = _unwind(parent, st)
        rec = {"x": x, "y": y, "facing": FACING_NAME[f], "facing_code": f,
               "plane2": by_xy[(x, y)]["planes"][2], "keys": keys, "keys_count": len(keys),
               "cells": [_state_label(s_) for s_ in states],
               "doors_on_path": _doors_on_path(parent, st, by_xy)}
        if (x, y) not in events or rec["keys_count"] < events[(x, y)]["keys_count"]:
            events[(x, y)] = rec
    key = lambda e: (e["keys_count"], e["y"], e["x"], e["facing_code"])
    exits.sort(key=key)
    bumps.sort(key=lambda e: (not e["map_edge"],) + key(e))
    event_list = sorted(events.values(), key=key)
    return {"reached_cells": len(reached), "exits": exits, "bumps": bumps, "events": event_list}


def _doors_on_path(parent: dict, st: tuple, by_xy: dict) -> list[dict]:
    keys, states = _unwind(parent, st)
    out = []
    for i in range(len(states) - 1):
        if keys[i] != "up":
            continue
        x, y, f = states[i]
        slot, door = by_xy[(x, y)]["edges"][FACING_NAME[f]]
        if door == 1:
            out.append({"from": _state_label(states[i]), "edge": _door_label(door)})
    return out


def _unwind(parent: dict, st: tuple) -> tuple[list, list]:
    """Keys and states from the start to ``st`` (both in order)."""
    keys: list[str] = []
    states = [st]
    cur = st
    while parent[cur] is not None:
        prev, key = parent[cur]
        keys.append(key)
        states.append(prev)
        cur = prev
    keys.reverse()
    states.reverse()
    return keys, states


def next_live_probes(geo_cells: list[dict], script_ties: list[dict]) -> dict:
    """Probes from the saved start through the observed gateway into GEO3/0, then onward.

    The prefix ``left, left, up`` is the observed step (docs/por-transition-live.md). The search
    covers GEO3/0 from the arrival (0,4) facing E under the unconditional rule. The observed exit
    back to GEO2/20 (0,4) W is excluded: it is already observed. Under the rule the arrival region
    has no other passable exit, so the probe kinds are:
      exit   - a passable edge off the map (none expected: the rule gives none besides the gateway);
      event  - walk onto a reached cell whose plane-2 value is not 0 (the notes read plane 2 as an
               event id: hypothesis D, not established). The gateway cell (0,4) itself is the
               observed arrival and is not probed;
      bump   - a blocked edge that separates the reached region (the rule says blocked; a move, a
               transition or a menu would falsify the rule for that edge).
    Order: exits, then the nearest event walks, then bump tests; PROBE_N in total, the event walks
    taking at most half. A predicted destination is set only when a party-word tie of the GEO3/0
    script (ECL3/0) matches the exit cell and facing, and only for an equal-sense edge."""
    arrival = (0, 4, 2)
    found = route_search(geo_cells, arrival)
    rows: list[tuple[str, dict]] = []
    for e in found["exits"]:
        if (e["x"], e["y"], e["facing"]) != (0, 4, "W"):
            rows.append(("exit", e))
    events = [("event", e) for e in found["events"]]
    bumps = [("bump", e) for e in found["bumps"]]
    half = PROBE_N // 2
    chosen = rows[:PROBE_N]
    chosen += events[:max(0, min(half, PROBE_N - len(chosen)))]
    chosen += bumps[:max(0, PROBE_N - len(chosen))]
    probes = []
    for kind, e in chosen:
        pred = None
        for t in script_ties:
            if tie_matches_exit(t["tie"], e["x"], e["y"], e["facing"]):
                pred = {"status": "candidate", "block": t["block"], "offset_hex": t["offset_hex"],
                        "mnemonic": t["mnemonic"], "tie_offsets": t["tie"]["compare_offsets"]}
                break
        assumptions = [
            "the observed gateway step (left, left, up) puts the party at (0,4) facing E in GEO3/0",
            "GEO3/0 is the map that step loads (observed for the gateway step only)",
            "passability is the unconditional rule: slot 0 or door 1 passable; other edges blocked",
            "plane-2 events on the walked cells are not modelled (a text may appear and wait)",
        ]
        if kind == "bump":
            what = ("tests the blocked edge: the rule says it is blocked (%s)" % e["edge"])
            assumptions.append("the blocked edge is a solid wall under the rule (MAP_RULES 'solid', "
                               "an assumption, not observed)")
            row = {"exit": {"x": e["x"], "y": e["y"], "facing": e["facing"], "edge": e["edge"],
                            "slot": e["slot"], "door": e["door"], "map_edge": e["map_edge"]}}
        elif kind == "event":
            what = ("walks onto a cell with plane-2 value %d; tests whether that event (hypothesis D) "
                    "changes the map or the party. The observed gateway cell had 25 and printed text"
                    % e["plane2"])
            assumptions.append("plane-2 value %d is an event id (hypothesis D, not established)"
                               % e["plane2"])
            row = {"exit": {"x": e["x"], "y": e["y"], "facing": e["facing"],
                            "edge": "event cell: plane-2 %d (no exit)" % e["plane2"],
                            "slot": None, "door": None, "map_edge": False}}
        else:
            what = "passable exit under the rule (no blocked edge is tested)"
            row = {"exit": {"x": e["x"], "y": e["y"], "facing": e["facing"], "edge": e["edge"],
                            "slot": e["slot"], "door": e["door"], "map_edge": True}}
        if e.get("doors_on_path"):
            assumptions.append("door-1 edges on the route are passable by the rule, not observed")
        keys = e["keys"]   # exits and bumps end with the 'up' that tests the edge; events end on arrival
        probes.append({
            "rank": len(probes) + 1, "kind": kind, "map": "GEO3/0", "script": "ECL3/0",
            "keys_from_save": SAVE_START_KEYS + keys,
            "keys_in_map": keys,
            "cell_path": e["cells"],
            "doors_on_path": e["doors_on_path"],
            **row,
            "what_the_probe_tests": what,
            "predicted_destination": pred,
            "prediction_basis": ("none: no equal-sense party-word tie in ECL3/0 at this cell and facing"
                                 if pred is None else
                                 "static-candidate party-word tie in ECL3/0 at the offsets listed"),
            "observed_live": False,
            "assumptions": assumptions,
        })
    return {"start": {"map": "GEO2/20", "x": 15, "y": 4, "facing": "W"},
            "prefix_keys": SAVE_START_KEYS,
            "arrival": {"map": "GEO3/0", "x": 0, "y": 4, "facing": "E", "observed_live": True},
            "reached_cells": found["reached_cells"],
            "passable_exits_besides_gateway": len(found["exits"]) - 1,
            "event_cells_reached": len(found["events"]),
            "bump_tests_available": len(found["bumps"]),
            "probes": probes,
            "keys": "left = turn left (W->S->E->N->W); up = forward"}


# --------------------------------------------------------------------------
# Census
# --------------------------------------------------------------------------

def census_blocks(ecl_blocks: list[dict], ctx) -> tuple[list, list, list]:
    """Return (candidate records, block summaries, position-word reference summaries)."""
    candidates: list[dict] = []
    summaries: list[dict] = []
    refs_read = 0
    for rec in ecl_blocks:
        area, bid = rec["area"], rec["block_id"]
        summary = {"archive": rec["archive"], "area": area, "toc_index": rec["toc_index"],
                   "block_id": bid, "block_id_repeated": rec["block_id_repeated"],
                   "status": rec["status"]}
        if rec["status"] != "ok":
            summary["detail"] = rec.get("detail")
            summaries.append(summary)
            continue
        block = rec["block"]
        spec, by_off, stops = walk_both(block)
        spec_index = {ins.offset: k for k, ins in enumerate(spec)}
        summary["walk_stops"] = stops
        body = len(block) - E.ECL_HEADER_LEN
        summary["walk_coverage"] = {
            fr: round(max(0, stops[fr]["offset"] - E.ECL_HEADER_LEN) / body, 3) if body else 0.0
            for fr in FRAMINGS}
        summary["walk_reached_end"] = {fr: stops[fr]["kind"] == "end-of-block" for fr in FRAMINGS}
        summary["instructions_spec_menus"] = len(spec)
        summary["instructions_union"] = len(by_off)
        summary["body_bytes"] = len(block) - E.ECL_HEADER_LEN
        n_cand = 0
        for ins in spec:
            if ins.mnemonic not in WRITE_MNEMONICS:
                refs_read += len(party_refs(ins))
        for off in sorted(by_off):
            ins = by_off[off]["ins"]
            framings = by_off[off]["framings"]
            k = spec_index.get(off)
            in_spec = k is not None
            ctype = None
            if ins.opcode == OP_LOAD_GEO:
                ctype = "load-geo"
            elif ins.opcode == OP_NEWECL:
                ctype = "new-ecl"
            elif ins.mnemonic in WRITE_MNEMONICS and party_refs(ins):
                ctype = "position-set"
            if ctype is None:
                continue
            n_cand += 1
            cand = {"id": "%s#%d/%d@0x%04X" % (rec["archive"], rec["toc_index"], bid, off),
                    "type": ctype, "area": area, "archive": rec["archive"],
                    "toc_index": rec["toc_index"], "block_id": bid,
                    "block_id_repeated": rec["block_id_repeated"],
                    "offset": off, "offset_hex": "0x%04X" % off,
                    "opcode": "0x%02X" % ins.opcode, "mnemonic": ins.mnemonic,
                    "framings": framings,
                    "in_spec_menus_walk": in_spec,
                    "operands": [operand_view("op%d" % (i + 1), o)
                                 for i, o in enumerate(ins.operands)],
                    "count_operands": [operand_view("cnt%d" % (i + 1), o)
                                       for i, o in enumerate(ins.count_operands)],
                    }
            if ctype == "position-set":
                refs = party_refs(ins)
                cand["field"] = refs[0]["field"]
                cand["party_refs"] = refs
                cand["other_literals"] = [literal_value(o) for o in _all_ops(ins)
                                          if address_word(o) is None
                                          and literal_value(o) is not None]
                cand["direction"] = "unverified"
                cand["evidence"] = {"party_word": LABEL_CANDIDATE, "opcode": LABEL_STATIC,
                                    "source_block": LABEL_OBSERVED if (area, bid) == (2, 20)
                                    else LABEL_STATIC}
                candidates.append(cand)
                continue
            if ctype == "load-geo":
                cand["destination"] = dest_geo_block(ins, area, bid, ctx)
            else:
                cand["destination"] = {"ecl": dest_ecl_for_newecl(ins, area, ctx)}
            if in_spec:
                writes = nearby_position_writes(spec, k)
                cand["position_writes_nearby"] = writes
                cand["landing"] = landing_from(writes)
                cand["nearest_text"] = nearest_text(block, spec, k)
                cand["nearest_menu"] = nearest_menu(block, spec, k)
            else:
                cand["position_writes_nearby"] = []
                cand["landing"] = None
                cand["nearest_text"] = None
                cand["nearest_menu"] = None
            cand["source_geo"] = geo_source_status(ctx.geo_index, area, bid)
            cand["guard"] = guard_window(spec, k) if in_spec else None
            cand["tie"] = cell_tie(cand["guard"]) if in_spec else None
            cand["plane2_trigger"] = plane2_trigger()
            txt = cand["nearest_text"]
            cand["evidence"] = {
                "opcode": LABEL_STATIC,
                "operands": LABEL_STATIC,
                "destination": LABEL_CANDIDATE if ctype == "load-geo" else LABEL_STATIC,
                "party_position_writes": LABEL_CANDIDATE,
                "landing": LABEL_CANDIDATE,
                "nearest_text": (LABEL_OBSERVED if txt and txt["observed_match"] else LABEL_STATIC)
                if txt else LABEL_UNKNOWN,
                "nearest_menu": LABEL_STATIC if cand["nearest_menu"] else LABEL_UNKNOWN,
                "source_block": LABEL_OBSERVED if (area, bid) == (2, 20) else LABEL_STATIC,
                "plane2_trigger": LABEL_UNKNOWN,
                "transition_observed": LABEL_UNKNOWN,
            }
            candidates.append(cand)
        summary["candidates"] = n_cand
        summaries.append(summary)
    return candidates, summaries, [{"party_word_reads_outside_writes": refs_read}]


def frontier_edges(candidates: list[dict], cost: dict) -> list[dict]:
    """Edges leaving a reached node that the static graph does NOT follow, with the reason.

    Followed (not frontier): same-archive NEWECL; cross-archive NEWECL with a unique global id
    (hypothesis); load-geo to an existing GEO with a script (hypothesis when cross-archive).
    Not followed: 255 (sentinel), an id held by several archives (refused), an id held nowhere,
    a variable target, and a GEO with no ECL script at the target."""
    out = []
    for c in candidates:
        node = (c["area"], c["block_id"])
        if node not in cost:
            continue
        if c["type"] == "new-ecl":
            d = c["destination"]["ecl"]
            if d["status"] in ("exists", "exists-cross-archive"):
                continue
            if d["status"] == "not-literal":
                out.append({"from": c["id"], "kind": "new-ecl", "why": "target not literal"})
            elif d["status"] == "sentinel":
                out.append({"from": c["id"], "kind": "new-ecl", "why": "sentinel 255 (not a block id)"})
            elif d["status"] == "refused-duplicate":
                out.append({"from": c["id"], "kind": "new-ecl-refused",
                            "why": "refused: block id %d is held by %s; global resolution refused"
                                   % (d["block_id"], ", ".join(d["archives"]))})
            else:
                out.append({"from": c["id"], "kind": "new-ecl",
                            "why": "%s: block id %s" % (d["status"], d.get("block_id"))})
        elif c["type"] == "load-geo":
            d = c["destination"]
            if d["status"] == "refused-duplicate":
                out.append({"from": c["id"], "kind": "load-geo-refused",
                            "why": "refused: GEO block id %d is held by %s"
                                   % (d["block_id"], ", ".join(d["geo"]["archives"]))})
            elif d["status"] == "variable-block-id":
                out.append({"from": c["id"], "kind": "load-geo", "why": "block id not literal"})
            elif dest_ok(c) and d["script"]["status"] != "exists":
                out.append({"from": c["id"], "kind": "load-geo",
                            "to": {"geo": "GEO%d/%d" % (d["target_area"], d["block_id"])},
                            "why": "GEO block exists but has no ECL script (%s)"
                                   % d["script"]["status"]})
    return out


def build_hops(candidates: list[dict], ecl_index: dict) -> tuple[dict, dict, dict]:
    """Static cost over ECL nodes (area, block) from the start (2, 20).

    Edges: same-archive NEWECL cost 0; cross-archive NEWECL (unique id) cost 1, HYPOTHESIS;
    load-geo to an existing GEO with a script cost 1 (HYPOTHESIS when the GEO is in another area).
    Returns (document, {node: cost}, {node: {"hypothesis": bool, "path": [...]}})."""
    adj: dict[tuple[int, int], list] = {}
    for c in candidates:
        node = (c["area"], c["block_id"])
        if c["type"] == "new-ecl":
            d = c["destination"]["ecl"]
            if d["status"] == "exists":
                adj.setdefault(node, []).append(((c["area"], d["block_id"]), 0, "new-ecl",
                                                 c["id"], False))
            elif d["status"] == "exists-cross-archive":
                adj.setdefault(node, []).append(((d["area_of"], d["block_id"]), 1,
                                                 "new-ecl-cross-archive", c["id"], True))
        elif c["type"] == "load-geo" and dest_ok(c) and c["destination"]["script"]["status"] == "exists":
            tgt_area = c["destination"]["target_area"]
            cross = tgt_area != c["area"]
            kind = "load-geo-cross-archive" if cross else "load-geo"
            adj.setdefault(node, []).append(((tgt_area, c["destination"]["block_id"]), 1, kind,
                                             c["id"], cross))
    start = (START["area"], START["block_id"])
    cost: dict[tuple[int, int], int] = {}
    parent: dict[tuple[int, int], Optional[tuple]] = {}
    if start in ecl_index:
        cost[start] = 0
        parent[start] = None
        heap = [(0, start)]
        while heap:
            d, n = heapq.heappop(heap)
            if d > cost[n]:
                continue
            for tgt, w, kind, cid, hyp in adj.get(n, []):
                nd = d + w
                if nd < cost.get(tgt, nd + 1):
                    cost[tgt] = nd
                    parent[tgt] = (n, kind, cid, hyp)
                    heapq.heappush(heap, (nd, tgt))
    reach_info: dict[tuple[int, int], dict] = {}
    for n in cost:
        path = []
        cur = n
        while parent.get(cur) is not None:
            prev, kind, cid, hyp = parent[cur]
            path.append({"from": "ECL%d/%d" % prev, "to": "ECL%d/%d" % cur, "kind": kind,
                         "candidate": cid, "hypothesis": hyp})
            cur = prev
        path.reverse()
        reach_info[n] = {"hypothesis": any(p["hypothesis"] for p in path), "path": path}
    kinds = Counter(k for lst in adj.values() for _t, _w, k, _c, _h in lst)
    frontier = frontier_edges(candidates, cost)
    doc = {"start": {"area": START["area"], "block_id": START["block_id"]}, "frontier": frontier,
           "rule": "cost: same-archive new-ecl 0; cross-archive new-ecl 1 (HYPOTHESIS); load-geo "
                   "block change to a block with a script 1 (HYPOTHESIS when the GEO is in another "
                   "area). Edges not followed are in frontier.",
           "edges_by_kind": dict(sorted(kinds.items())),
           "reached": {"%d/%d" % n: d for n, d in sorted(cost.items())},
           "reached_hypothesis": {"%d/%d" % n: reach_info[n]["hypothesis"] for n in sorted(cost)}}
    return doc, cost, reach_info


def start_exits(geo_index: dict) -> list[dict]:
    """Map-edge exits reachable from the start cell over unconditionally passable edges
    (por_map._passable_unconditionally: slot 0, or door 1). Both kinds are listed."""
    recs = geo_index.get((START["area"], START["block_id"]), [])
    if len(recs) != 1:
        return []
    cells = recs[0]["cells"]
    by_xy = {(c["x"], c["y"]): c for c in cells}
    dist = {(START["x"], START["y"]): 0}
    q = deque([(START["x"], START["y"])])
    while q:
        x, y = q.popleft()
        for k, (dx, dy) in DELTA.items():
            slot, door = by_xy[(x, y)]["edges"][k]
            if not pm._passable_unconditionally(slot, door):
                continue
            nxt = (x + dx, y + dy)
            if nxt in by_xy and nxt not in dist:
                dist[nxt] = dist[(x, y)] + 1
                q.append(nxt)
    exits = []
    for (x, y), d in dist.items():
        for k, (dx, dy) in DELTA.items():
            nx, ny = x + dx, y + dy
            if (nx, ny) in by_xy:
                continue
            slot, door = by_xy[(x, y)]["edges"][k]
            if slot == 0 or door == 1:
                exits.append({"x": x, "y": y, "facing": k, "facing_code": FACING_OF[k],
                              "bfs_steps": d,
                              "edge": "open (slot 0)" if slot == 0 else "door-1 (secret/auto door)",
                              "slot": slot, "door": door})
    exits.sort(key=lambda e: (e["bfs_steps"], e["y"], e["x"], e["facing_code"]))
    return exits


def dest_label(c: dict) -> str:
    d = c["destination"]
    if c["type"] == "load-geo":
        if d.get("target_area") is None:
            return "none"
        return "GEO%d/%d" % (d["target_area"], d["block_id"])
    e = d["ecl"]
    if e["status"] == "exists":
        return "ECL%d/%d" % (c["area"], e["block_id"])
    if e["status"] == "exists-cross-archive":
        return "ECL%d/%d" % (e["area_of"], e["block_id"])
    return "none (%s)" % e["status"]


def shortlist(candidates: list[dict], cost: dict, reach: dict) -> list[dict]:
    """Load-geo candidates that change the block to a GEO that exists. Ordered by static cost
    from the start, then by a known script at the destination, then by nearby party-word writes.
    No probe is derived here: the trigger cell is unknown. Probes are in next_live_probes."""
    pool = []
    for c in candidates:
        if c["type"] != "load-geo" or not dest_ok(c) or c["destination"]["pattern"] != "block-load":
            continue
        d = cost.get((c["area"], c["block_id"]))
        pool.append(((d if d is not None else 10 ** 6),
                     0 if c["destination"]["script"]["status"] == "exists" else 1,
                     0 if c["position_writes_nearby"] else 1,
                     c["area"], c["block_id"], c["offset"], c))
    pool.sort(key=lambda t: t[:6])
    out = []
    for rank, (d, _s, _w, _a, _b, _o, c) in enumerate(pool[:SHORTLIST_N], start=1):
        node = (c["area"], c["block_id"])
        dst = c["destination"]
        out.append({
            "rank": rank, "id": c["id"], "archive": c["archive"], "block_id": c["block_id"],
            "offset_hex": c["offset_hex"],
            "cost_from_start": None if d >= 10 ** 6 else d,
            "hypothesis_on_route": bool(reach.get(node, {}).get("hypothesis")) if d < 10 ** 6 else None,
            "operands": [o["value"] for o in c["operands"]],
            "destination": {"geo": "GEO%d/%d" % (dst["target_area"], dst["block_id"]),
                            "script": dst["script"]["status"], "reading": "block-load hypothesis",
                            "cross_archive": dst["target_area"] != c["area"]},
            "landing": c["landing"],
            "position_writes_nearby": len(c["position_writes_nearby"]),
            "probe": None,
            "probe_note": ("trigger cell unknown; no probe from this candidate. The walk-out routes "
                           "from the gateway are in next_live_probes"
                           if d < 10 ** 6 else "not reached from the start by the static graph"),
        })
    return out


def reached_table(candidates: list[dict], cost: dict, reach: dict) -> list[dict]:
    """Per reached ECL block: its outgoing NEWECL / LOAD_FILES edges, each with the nearby
    party-word compares and branches and the candidate tie (offsets listed)."""
    rows = []
    by_node: dict[tuple[int, int], list] = {}
    for c in candidates:
        by_node.setdefault((c["area"], c["block_id"]), []).append(c)
    for node in sorted(cost, key=lambda n: (cost[n], n)):
        edges = []
        for c in sorted(by_node.get(node, []), key=lambda c: c["offset"]):
            if c["type"] == "position-set":
                continue
            d = c["destination"]
            if c["type"] == "new-ecl":
                status = d["ecl"]["status"]
                followed = status in ("exists", "exists-cross-archive")
                hyp = status == "exists-cross-archive"
            else:
                status = d["status"]
                followed = dest_ok(c) and d["script"]["status"] == "exists"
                hyp = followed and d["target_area"] != c["area"]
            tie = c["tie"]
            edges.append({
                "id": c["id"], "offset_hex": c["offset_hex"], "mnemonic": c["mnemonic"],
                "operands": [o["value"] for o in c["operands"]],
                "target": dest_label(c), "status": status, "followed": followed,
                "hypothesis": hyp,
                "nearby": None if c["guard"] is None else {
                    "compares": [{"offset_hex": x["offset_hex"], "field": x["field"],
                                  "literal": x["literal"], "delta_instructions": x["delta_instructions"]}
                                 for x in c["guard"]["compares"]],
                    "branches": [b["offset_hex"] for b in c["guard"]["branches"]]},
                "tie": None if tie is None else {
                    "status": tie["status"], "label": LABEL_CANDIDATE, "x": tie["x"], "y": tie["y"],
                    "branch_sense": tie["branch_sense"], "governing_compare": tie["governing_compare"],
                    "facing_literal": tie["facing_literal"],
                    "facing_byte_reading": tie["facing_byte_reading"],
                    "facing_index_reading": tie["facing_index_reading"],
                    "edges": tie["edges"], "compare_offsets": tie["compare_offsets"]},
            })
        rows.append({"node": "ECL%d/%d" % node, "cost": cost[node],
                     "hypothesis_on_route": reach[node]["hypothesis"],
                     "route": ["%s -> %s (%s%s)" % (s["from"], s["to"], s["kind"],
                                                  ", HYPOTHESIS" if s["hypothesis"] else "")
                               for s in reach[node]["path"]],
                     "edges": edges})
    return rows


def run(install: Path) -> dict:
    archives: list[dict] = []
    ecl_blocks: list[dict] = []
    geo_blocks: list[dict] = []
    sources = []
    for area in AREAS:
        ep = resolve_archive(install, "ECL", area)
        gp = resolve_archive(install, "GEO", area)
        if ep is not None:
            arch, blocks = read_ecl(ep, "ECL%d.DAX" % area, area)
            archives.append(arch)
            ecl_blocks.extend(blocks)
            sources.append({"file": arch["archive"], "sha256": arch["sha256"]})
        else:
            archives.append({"archive": "ECL%d.DAX" % area, "area": area, "present": False})
        if gp is not None:
            arch, blocks = read_geo(gp, "GEO%d.DAX" % area, area)
            archives.append(arch)
            geo_blocks.extend(blocks)
            sources.append({"file": arch["archive"], "sha256": arch["sha256"]})
        else:
            archives.append({"archive": "GEO%d.DAX" % area, "area": area, "present": False})
    id_check = static_id_check(ecl_blocks, geo_blocks)
    geo_index: dict = {}
    geo_global: dict = {}
    for r in geo_blocks:
        geo_global.setdefault(r["block_id"], []).append(r)
        if r["status"] == "ok":
            geo_index.setdefault((r["area"], r["block_id"]), []).append(r)
    ecl_index: dict = {}
    ecl_global: dict = {}
    for r in ecl_blocks:
        ecl_global.setdefault(r["block_id"], []).append(r)
        if r["status"] == "ok":
            ecl_index.setdefault((r["area"], r["block_id"]), []).append(r)
    ctx = SimpleNamespace(geo_index=geo_index, geo_global=geo_global,
                          ecl_index=ecl_index, ecl_global=ecl_global)

    candidates, summaries, extra = census_blocks(ecl_blocks, ctx)
    hop_doc, hop, reach = build_hops(candidates, ecl_index)
    exits = start_exits(geo_index)
    short = shortlist(candidates, hop, reach)
    shortfall = None
    if len(short) < SHORTLIST_N:
        shortfall = {"wanted": SHORTLIST_N, "got": len(short),
                     "why": "only these load-geo candidates change the block to an existing GEO "
                            "block (block-load pattern, destination GEO exists, a different block or "
                            "area). The others are self-loads, non-block patterns, refused, or have "
                            "a variable block id (not statically derivable)."}

    # Probes: GEO3/0 is the map the observed gateway loads; ECL3/0 is its pairing script.
    gate = geo_index.get((3, 0), [])
    script_ties = [{"block": dest_label(c), "offset_hex": c["offset_hex"], "mnemonic": c["mnemonic"],
                    "id": c["id"], "tie": c["tie"]}
                   for c in candidates
                   if c["area"] == 3 and c["block_id"] == 0 and c.get("tie") is not None
                   and c["type"] in ("new-ecl", "load-geo")]
    if len(gate) == 1:
        probes = next_live_probes(gate[0]["cells"], script_ties)
    else:
        probes = {"probes": [], "why": "GEO3/0 is not a single block in the install"}

    by_type = Counter(c["type"] for c in candidates)
    with_dest = sum(1 for c in candidates if c["type"] == "load-geo" and dest_ok(c))
    newecl_dest = sum(1 for c in candidates if c["type"] == "new-ecl"
                      and c["destination"]["ecl"]["status"] in ("exists", "exists-cross-archive"))
    newecl_cross = sum(1 for c in candidates if c["type"] == "new-ecl"
                       and c["destination"]["ecl"]["status"] == "exists-cross-archive")
    newecl_refused = sum(1 for c in candidates if c["type"] == "new-ecl"
                         and c["destination"]["ecl"]["status"] == "refused-duplicate")
    newecl_block0 = sum(1 for c in candidates if c["type"] == "new-ecl"
                        and c["destination"]["ecl"].get("block_id") == 0
                        and c["destination"]["ecl"]["status"] in ("exists", "exists-cross-archive"))
    ties_cell = sum(1 for c in candidates if c.get("tie") and c["tie"]["status"] == "cell")
    with_writes = sum(1 for c in candidates if c["type"] == "load-geo"
                      and c["position_writes_nearby"])
    with_text = sum(1 for c in candidates if c["type"] == "load-geo"
                    and c["nearest_text"] is not None)
    per_area = {}
    for a in AREAS:
        per_area[str(a)] = {
            "ecl_blocks_ok": sum(1 for s in summaries if s["area"] == a and s["status"] == "ok"),
            "ecl_blocks_total": sum(1 for s in summaries if s["area"] == a),
            "load_geo": sum(1 for c in candidates if c["area"] == a and c["type"] == "load-geo"),
            "new_ecl": sum(1 for c in candidates if c["area"] == a and c["type"] == "new-ecl"),
            "position_set": sum(1 for c in candidates if c["area"] == a
                                and c["type"] == "position-set"),
        }
    doc = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "accepted": False, "runtime_verified": False,
        "tool": "tools/por_transition_candidates.py",
        "sources": sources,
        "archives": archives,
        "framings": list(FRAMINGS),
        "window_instructions": WINDOW,
        "static_id_check": id_check,
        "observed_live_transitions": OBSERVED_TRANSITIONS,
        "summary": {
            "candidates_total": len(candidates),
            "by_type": {t: by_type.get(t, 0) for t in ("load-geo", "new-ecl", "position-set")},
            "load_geo_with_existing_geo_dest": with_dest,
            "new_ecl_with_existing_ecl_dest": newecl_dest,
            "new_ecl_cross_archive_hypothesis": newecl_cross,
            "new_ecl_refused_duplicate": newecl_refused,
            "new_ecl_to_block_0": newecl_block0,
            "candidates_with_cell_tie": ties_cell,
            "load_geo_with_nearby_party_writes": with_writes,
            "load_geo_with_nearest_text": with_text,
            "reached_from_start": len(hop),
            "reached_hypothesis": sum(1 for n in hop if reach[n]["hypothesis"]),
            "start_exits": len(exits),
            "per_area": per_area,
            "party_word_reads_outside_writes": extra[0]["party_word_reads_outside_writes"],
            "walk_blocks_ok": sum(1 for s_ in summaries if s_["status"] == "ok"),
            "walk_reached_end": {fr: sum(1 for s_ in summaries if s_.get("walk_reached_end", {}).get(fr))
                                 for fr in FRAMINGS},
            "walk_mean_coverage": {fr: round(sum(s_["walk_coverage"][fr] for s_ in summaries
                                                 if "walk_coverage" in s_)
                                             / max(1, sum(1 for s_ in summaries if "walk_coverage" in s_)), 3)
                                   for fr in FRAMINGS},
        },
        "static_graph": hop_doc,
        "reached_blocks": reached_table(candidates, hop, reach),
        "start_exits": exits[:20],
        "next_live_probes": probes,
        "shortlist": short,
        "shortlist_shortfall": shortfall,
        "blocks": summaries,
        "candidates": candidates,
        "observed_live_reference": {
            "texts": [{"text": t, "id": i, "source": s} for t, i, s in OBSERVED_TEXT],
            "plane2_in_2_20": OBSERVED_PLANE2_IN_2_20,
            "positions": OBSERVED_POSITIONS,
        },
        "not_claimed": NOT_CLAIMED,
    }
    return doc


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------

def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    s = doc["summary"]
    idc = doc["static_id_check"]
    lines = [
        "# Pool of Radiance area-transition candidates (T12.6a, global ids T12.6c)", "",
        "Status: %s. `playable: false`, `accepted: false`, `runtime_verified: false`." % doc["status"],
        "",
        "Generated by `%s`. Static, except the two observed-live pairs below. No other candidate is "
        "shown to fire, and no trigger cell is known." % doc["tool"], "",
        "## Observed live (exact pairs only)", "",
    ]
    for t in doc["observed_live_transitions"]:
        f, t2 = t["from"], t["to"]
        lines.append("- GEO%d/%d (%d,%d) %s -> GEO%d/%d (%d,%d) %s. %s"
                     % (f["area"], f["block_id"], f["x"], f["y"], f["facing"],
                        t2["area"], t2["block_id"], t2["x"], t2["y"], t2["facing"], t["source"]))
    lines += ["", "The instruction that ran for these steps is NOT observed. Every instruction-level "
              "edge below is a static hypothesis.", "",
              "## Static id check (global resolution)", "",
              "| Kind | ids | min..max | ids in more than one archive | ids repeated in one archive | each id in one archive |",
              "|---|---:|---|---|---|---|"]
    for kind in ("ECL", "GEO"):
        v = idc[kind]
        lines.append("| %s | %d | %s..%s | %s | %s | %s |"
                     % (kind, v["ids"], v["min_id"], v["max_id"], v["ids_in_more_than_one_archive"] or "none",
                        v["ids_repeated_within_one_archive"] or "none",
                        "yes" if v["each_id_in_exactly_one_archive"] else "NO"))
    lines += ["", "Static fact holds: **%s**. A duplicated id is refused for global resolution "
              "(`refused-duplicate`), not resolved." % ("yes" if idc["static_fact_holds"] else "NO"), "",
              "## Counts", "",
              "| Item | Count |", "|---|---:|",
              "| Candidates (all types) | %d |" % s["candidates_total"],
              "| load-geo (opcode 0x21) | %d |" % s["by_type"]["load-geo"],
              "| new-ecl (opcode 0x20) | %d |" % s["by_type"]["new-ecl"],
              "| position-set writes | %d |" % s["by_type"]["position-set"],
              "| load-geo with an existing GEO destination (same or other area) | %d |" % s["load_geo_with_existing_geo_dest"],
              "| new-ecl with an existing ECL target (same or other archive) | %d |" % s["new_ecl_with_existing_ecl_dest"],
              "| new-ecl to a cross-archive id (HYPOTHESIS) | %d |" % s["new_ecl_cross_archive_hypothesis"],
              "| new-ecl refused (id held by several archives) | %d |" % s["new_ecl_refused_duplicate"],
              "| new-ecl to block 0 (followed, not a sentinel) | %d |" % s["new_ecl_to_block_0"],
              "| candidates with a single cell tie (x and y compared, static-candidate) | %d |" % s["candidates_with_cell_tie"],
              "| ECL blocks reached from ECL2/20 by the static graph | %d |" % s["reached_from_start"],
              "| of which reached through a hypothesis edge | %d |" % s["reached_hypothesis"],
              "| Map-edge exits reachable from the start, GEO2/20 | %d |" % s["start_exits"],
              "| ECL blocks whose walk reached the block end: conservative / spec-menus | %d / %d of %d |"
              % (s["walk_reached_end"]["conservative"], s["walk_reached_end"]["spec-menus"],
                 s["walk_blocks_ok"]),
              "| Mean share of each block body walked: conservative / spec-menus | %.3f / %.3f |"
              % (s["walk_mean_coverage"]["conservative"], s["walk_mean_coverage"]["spec-menus"]),
              "", "### Per area", "",
              "| Area | ECL blocks ok/total | load-geo | new-ecl | position-set |", "|---:|---:|---:|---:|---:|"]
    for a, v in s["per_area"].items():
        lines.append("| %s | %d/%d | %d | %d | %d |" % (a, v["ecl_blocks_ok"], v["ecl_blocks_total"],
                                                        v["load_geo"], v["new_ecl"], v["position_set"]))
    lines += ["", "## Static graph from ECL2/20", "",
              "| Node | Cost | Route (hypothesis edges marked) |", "|---|---:|---|"]
    for r in doc["reached_blocks"]:
        route = "; ".join(r["route"][:3]) if r["route"] else "start"
        if len(r["route"]) > 3:
            route += "; ... (%d hops in total; full route in JSON)" % len(r["route"])
        lines.append("| %s | %d | %s |" % (r["node"], r["cost"], _md(route)))
    lines += ["", "Frontier (edges from reached blocks that are not followed):", ""]
    for f in doc["static_graph"]["frontier"]:
        lines.append("- `%s` %s: %s" % (f["from"], f["kind"], f["why"]))
    lines += ["", "## Per-block edges (reached blocks)", "",
              "Nearby party-word compares (0xC04B x, 0xC04C y, 0xC04D facing; hypothesis mapping) and "
              "IF_* branches within %d instructions. A tie is a `static-candidate`; the facing is "
              "given under the byte reading (N0 E2 S4 W6) and the index reading (N0 E1 S2 W3)."
              % WINDOW, ""]
    for r in doc["reached_blocks"]:
        lines += ["### %s (cost %d%s)" % (r["node"], r["cost"],
                                          ", hypothesis route" if r["hypothesis_on_route"] else ""), ""]
        if not r["edges"]:
            lines += ["No NEWECL or LOAD_FILES edge in the walked part.", ""]
            continue
        lines += ["| Offset | Instruction | Target | Status | Followed | Hyp | Compares (literal) | Branches | Tie |",
                  "|---|---|---|---|---|---|---|---|---|"]
        for e in r["edges"]:
            if e["nearby"]:
                comp = ", ".join("%s=%s@%s" % (c["field"], c["literal"], c["offset_hex"])
                                 for c in e["nearby"]["compares"]) or "none"
                brs = ", ".join(e["nearby"]["branches"]) or "none"
            else:
                comp, brs = "not in spec walk", "-"
            if e["tie"]:
                t = e["tie"]
                tie = "%s; sense %s; x=%s y=%s; facing byte=%s index=%s" % (
                    t["status"], t["branch_sense"], t["x"], t["y"],
                    t["facing_byte_reading"], t["facing_index_reading"])
            else:
                tie = "-"
            lines.append("| %s | %s %s | %s | %s | %s | %s | %s | %s | %s |" % (
                e["offset_hex"], e["mnemonic"], _md(e["operands"]), _md(e["target"]), e["status"],
                "yes" if e["followed"] else "no", "HYP" if e["hypothesis"] else "-",
                _md(comp), _md(brs), _md(tie)))
        lines.append("")
    p = doc["next_live_probes"]
    lines += ["## Next live probes (at most %d; the orchestrator runs them)" % PROBE_N, ""]
    if not p.get("probes"):
        lines += ["No probe: %s" % p.get("why", "no exits"), ""]
    else:
        lines += ["Keys: %s. Prefix from the save: `%s` (observed gateway; observed-live for that pair)."
                  % (p["keys"], ", ".join(p["prefix_keys"])), "",
                  "| # | Map | Keys in map (after the prefix) | Cell path (arrival first) | Exit | Predicted destination | Assumptions |",
                  "|---:|---|---|---|---|---|---|"]
        for pr in p["probes"]:
            ex = pr["exit"]
            dest = ("%s (%s)" % (pr["predicted_destination"]["block"], pr["predicted_destination"]["offset_hex"])
                    if pr["predicted_destination"] else "none")
            lines.append("| %d | %s | %s | %s | (%d,%d) %s, %s | %s | %s |" % (
                pr["rank"], pr["map"], _md(", ".join(pr["keys_in_map"])),
                _md(" > ".join(pr["cell_path"])), ex["x"], ex["y"], ex["facing"], ex["edge"],
                dest, _md("; ".join(pr["assumptions"]))))
        n_doors = sum(len(pr["doors_on_path"]) for pr in p["probes"])
        lines += ["", "Full keys from the save (prefix included) are in JSON `next_live_probes.probes[]."
                  "keys_from_save`. Door-1 edges crossed on these routes: %d (listed in JSON `doors_on_path`)."
                  % n_doors,
                  "", "Under the unconditional rule the arrival region has %d reached cells and %d passable "
                  "exit(s) besides the gateway, so no walk-out route exists. The probes are bump tests of "
                  "its separating edges (%d in total; %d are in the probe list)."
                  % (p["reached_cells"], p["passable_exits_besides_gateway"],
                     p["bump_tests_available"], sum(1 for pr in p["probes"] if pr["kind"] == "bump")), ""]
    lines += ["## Shortlist (load-geo block changes, ordered by static cost)", "",
              "| # | Block | Offset | Cost | Operands | Destination | Hyp route | Landing | Writes |",
              "|---:|---|---|---:|---|---|---|---|---:|"]
    for r in doc["shortlist"]:
        ld = r["landing"]
        land = ("x=%s y=%s f=%s" % (ld["x"], ld["y"], ld["facing"])) if ld else "unknown"
        dest = "%s (script %s)" % (r["destination"]["geo"], r["destination"]["script"])
        lines.append("| %d | %s /%s | %s | %s | %s | %s | %s | %s | %d |" % (
            r["rank"], _md(r["archive"]), r["block_id"], r["offset_hex"],
            "-" if r["cost_from_start"] is None else r["cost_from_start"],
            _md(r["operands"]), _md(dest), "-" if r["hypothesis_on_route"] is None
            else ("yes" if r["hypothesis_on_route"] else "no"), _md(land), r["position_writes_nearby"]))
    if doc.get("shortlist_shortfall"):
        sf = doc["shortlist_shortfall"]
        lines += ["", "Shortlist shortfall: %d of %d. %s" % (sf["got"], sf["wanted"], sf["why"]), ""]
    lines += ["", "## Evidence labels", "",
              "- `static`: decoded directly from the bytes.",
              "- `static-candidate`: an interpretation (GEO pair, ECL word map, party-word tie, landing) "
              "with its basis named in the JSON. Not confirmed.",
              "- `hypothesis`: an edge that crosses archives, or a pairing rule. Not confirmed.",
              "- `observed-live`: the two exact pairs above, and the cited texts.",
              "- `unknown`: not determinable statically.", "",
              "## Not claimed", ""]
    for t in doc["not_claimed"]:
        lines.append("- %s" % t)
    lines += ["- The meaning of operands in opcode 0x21 is not established.",
              "- The destination slot of each position-set write is not established.",
              "- Walk coverage: the spec-menus walk of ECL3/0 stops at 0x074C (unknown opcode). Ties in "
              "the unwalked part are not in this census.",
              ""]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance area-transition candidates from "
                                             "ECL1..8 (T12.6a; playable: false).")
    ap.add_argument("--install", required=True, help="PoR install folder, read only")
    ap.add_argument("-o", "--out", required=True, help="output folder (inside data/)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    try:
        if not install.is_dir():
            raise ToolError("install folder not found")
        out = check_outdir(install, Path(args.out))
        doc = run(install)
    except (ToolError, E.EclError, pm.PorMapError) as exc:
        print("por_transition_candidates: error: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("wrote %s and %s (%s); %d candidates, %d shortlisted"
          % (JSON_NAME, MD_NAME, STATUS, doc["summary"]["candidates_total"], len(doc["shortlist"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
