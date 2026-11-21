#!/usr/bin/env python3
"""Status: CANDIDATE TABLE, observation-linked. hypothesis: true; playable: false;
binds_wall_slot: false. This is a candidate table, not a decision.

Purpose (M2 exit): turn the observed WALLDEF -> 8X8D rule into one explicit,
reviewable table over EVERY WALLDEF record of areas 1-8, with honest coverage.

Candidate rule (one row per area, block, record, set position s in {1,2,3}, slot 0..779):
  * relocation: a raw byte >= 0x2D becomes (raw + SYMBOL_SET_FIX[s] - SYMBOL_SET_FIX[1]) mod 256;
    smaller bytes are kept. The relocated id is N. (por_view_predict.relocate.)
  * N == 0 is empty: nothing is drawn.
  * tile index = N - SYMBOL_SET_FIX[s], s being the SET POSITION the block is loaded as.
  * bank = the 8X8D{area}.DAX block paired with the record: block B for a single-record
    block; B*10+i+1 for record i of a k>1 block (HYPOTHESIS, CoK note line 346, as used by
    por_view_predict; not a Pool of Radiance fact).
  * rule_status: empty (N == 0); no-bank (the bank block is absent or not a standard
    8x8 block); in-bank (0 <= index < the bank's tile count); out-of-bank (otherwise).
  * range_set = the symbol set whose id range holds N (informational); range_matches_set
    says whether that equals the set position s.

Observation status (a separate field, from surveys). A row is observed in a survey only when
its (block, record, set position) was LOADED in that survey (the final table of that set,
per por_view_predict.plan_wallsets) AND its id N was drawn there. Then:
  * observed-consistent: the id has a function/mostly verdict and the observed cell equals
    the rule's bank tile, with colour 0xD in the tile as a wildcard (hypothesis: 0xD is a
    transparent key; por-m2-first-view-analysis.md);
  * observed-mismatch: the id is drawn (function/mostly) but the cell differs, or the rule
    gives no tile to compare (note says why);
  * observed-inconsistent: the id maps to more than one observed cell (verdict inconsistent);
  * unobserved: not loaded in any survey, not drawn, or empty.
A row observed in several surveys takes the first of: observed-mismatch, observed-inconsistent,
observed-consistent; every survey's status is listed in observed_in.

Surveys: --survey DIR:AREA:S1,S2,S3[:spill]. Each DIR holds views.jsonl and explore.json. The
verdicts come from por_view_predict.run (wrap mode, piece-9 start 154). A survey whose own
checks refuse it (for example an explore.json area sha mismatch) is recorded as refused with its
reason, and contributes no observations; the evidence is not edited.

What it does NOT claim: no WALLDEF slot is bound, no playability, and no rule for set 0
(ids 0x01..0x2D): such bytes are out-of-bank under the position rule and are listed as residuals.

Usage
  python tools/por_wall_binding.py --install DIR --out-dir DIR [--survey DIR:AREA:S1,S2,S3[:spill] ...] [--dry-run]

Outputs (deterministic, no timestamps, no absolute paths):
  OUT/por-wall-binding.json  schema openua.por-wall-binding: rows, block x set summary, area coverage,
                             surveys, flagged blocks.
  OUT/por-wall-binding.md    readable summary with the exact residual lists.

Exit codes: 0 ok (including surveys recorded as refused); 2 refused (missing files, bad --survey
syntax, out-dir inside the install, unreadable DAX). --dry-run writes nothing.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_map as pm
import por_view_geo_correlate as pvg
import por_view_predict as pvp

SCHEMA = "openua.por-wall-binding"
SCHEMA_VERSION = 1
STATUS = "candidate-table-observation-linked"
TOOL = "tools/por_wall_binding.py"
STATEMENT = ("Candidate table, not a decision: hypothesis true, playable false, binds_wall_slot false. "
             "Rule-level and observation-level statuses are separate fields.")

AREAS = tuple(range(1, 9))
SET_POSITIONS = (1, 2, 3)
LAST_SET = pvp.LAST_SET
RECORD = pvp.WALLDEF_RECORD                  # 780 bytes = one record
SLOTS = RECORD
FIX = pvp.SYMBOL_SET_FIX
RELOC_THRESHOLD = pvp.RELOC_THRESHOLD
WILDCARD = 0xD                               # hypothesis: transparent key in 8X8D tiles
PRIMARY = "wrap"
PIECE9_START = pvp.PIECE9_START_TABLE
SURVEY_SYNTAX = "DIR:AREA:S1,S2,S3[:spill]"
SPILL_SUFFIX = ":spill"
OUT_JSON = "por-wall-binding.json"
OUT_MD = "por-wall-binding.md"

RULE_EMPTY = "empty"
RULE_IN = "in-bank"
RULE_OUT = "out-of-bank"
RULE_NOBANK = "no-bank"
RULE_STATUSES = (RULE_EMPTY, RULE_IN, RULE_OUT, RULE_NOBANK)

OBS_CONS = "observed-consistent"
OBS_MIS = "observed-mismatch"
OBS_INC = "observed-inconsistent"
OBS_UNOBS = "unobserved"
OBS_PRECEDENCE = (OBS_MIS, OBS_INC, OBS_CONS)
OBS_STATUSES = (OBS_CONS, OBS_MIS, OBS_INC, OBS_UNOBS)


class Refusal(pvg.Refusal):
    """A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Surveys: argument syntax and file checks
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Survey:
    directory: Path
    area: int
    sets: Tuple[int, int, int]
    spill: bool

    @property
    def name(self) -> str:
        return self.directory.name

    def check_files(self) -> None:
        for fname in ("views.jsonl", "explore.json"):
            if not (self.directory / fname).is_file():
                raise Refusal(f"survey {self.name}: missing {fname} in the survey folder")


def parse_survey(text: str) -> Survey:
    """DIR:AREA:S1,S2,S3 with an optional ':spill'. DIR may itself contain colons."""
    body, spill = text, False
    if body.endswith(SPILL_SUFFIX):
        body, spill = body[:-len(SPILL_SUFFIX)], True
    parts = body.rsplit(":", 2)
    if len(parts) != 3 or not parts[0]:
        raise Refusal(f"bad --survey {text!r}: expected {SURVEY_SYNTAX}")
    dir_text, area_text, sets_text = parts
    try:
        area = int(area_text)
    except ValueError:
        raise Refusal(f"bad --survey {text!r}: area {area_text!r} is not an integer")
    if area not in AREAS:
        raise Refusal(f"bad --survey {text!r}: area must be 1..8, not {area}")
    fields = sets_text.split(",")
    if len(fields) != LAST_SET:
        raise Refusal(f"bad --survey {text!r}: need three set block ids S1,S2,S3")
    sets: List[int] = []
    for f in fields:
        try:
            v = int(f)
        except ValueError:
            raise Refusal(f"bad --survey {text!r}: set block id {f!r} is not an integer")
        if not 0 <= v <= 255:
            raise Refusal(f"bad --survey {text!r}: set block id {v} is outside 0..255")
        sets.append(v)
    return Survey(Path(dir_text), area, (sets[0], sets[1], sets[2]), spill)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


# ---------------------------------------------------------------------------
# Inventory: every block of WALLDEF{1..8}.DAX and its 8X8D banks
# ---------------------------------------------------------------------------

def read_walldef_blocks(install: Path, area: int) -> List[Dict[str, Any]]:
    """Every TOC block of WALLDEF{area}.DAX, decoded. Flags, never silently skips.

    A block whose size is not a whole number of 780-byte records, whose RLE fails, or whose
    id is duplicated gets a flag and no rows. Its raw bytes are kept only when rowed."""
    path = pvg.find_dax(install, f"WALLDEF{area}.DAX")
    try:
        data = path.read_bytes()
        entries, base = pm.parse_dax(data)
    except (OSError, pm.PorMapError) as exc:
        raise Refusal(f"{path.name}: {exc}")
    counts = Counter(e.block_id for e in entries)
    blocks: List[Dict[str, Any]] = []
    for e in entries:
        start = base + e.data_offset
        raw: Optional[bytes] = None
        flag: Optional[str] = None
        if counts[e.block_id] > 1:
            flag = "ambiguous-block-id"
        else:
            try:
                decoded = pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
            except pm.PorMapError:
                flag = "rle-failed"
            else:
                if not decoded or len(decoded) % RECORD:
                    flag = "not-whole-records"
                else:
                    raw = decoded
        blocks.append({"area": area, "block": e.block_id, "toc_index": e.index,
                       "raw_bytes": e.raw_size, "records": (len(raw) // RECORD) if raw else 0,
                       "flag": flag, "raw": raw})
    return blocks


def _bank_block(block: int, k: int, i: int) -> int:
    """8X8D block paired with record i of a k-record block (single: the same id)."""
    return block if k == 1 else block * 10 + i + 1


def rule_rows(area: int, blk: Dict[str, Any], archive: Dict[str, Any],
              bank_cache: Dict[Tuple[int, int], Tuple[str, Optional[List[bytes]]]]) -> List[Dict[str, Any]]:
    """Every (record, set position, slot) row of one rowed block, rule-level fields only."""
    raw = blk["raw"]
    k = len(raw) // RECORD
    rows: List[Dict[str, Any]] = []
    for i in range(k):
        rec = raw[i * RECORD:(i + 1) * RECORD]
        bank_block = _bank_block(blk["block"], k, i)
        key = (area, bank_block)
        if key not in bank_cache:
            bank_cache[key] = pvp.bank_for(archive, bank_block)
        bstatus, tiles = bank_cache[key]
        ntiles = len(tiles) if tiles is not None else 0
        for s in SET_POSITIONS:
            table, _wraps = pvp.relocate(rec, s)
            off = FIX[s] - FIX[1]
            loadable = s + k - 1 <= LAST_SET
            for slot in range(SLOTS):
                rb = rec[slot]
                nid = table[slot]
                if nid == 0:
                    rule, idx = RULE_EMPTY, None
                else:
                    idx = nid - FIX[s]
                    if bstatus != "ok":
                        rule = RULE_NOBANK
                    elif 0 <= idx < ntiles:
                        rule = RULE_IN
                    else:
                        rule = RULE_OUT
                rows.append({
                    "area": area, "block": blk["block"], "record": i, "set_pos": s, "slot": slot,
                    "raw": rb, "relocated_id": nid,
                    "range_set": pvp.symbol_set_of(nid) if nid else None,
                    "range_matches_set": (pvp.symbol_set_of(nid) == s) if nid else None,
                    "tile_index": idx,
                    "bank_archive": f"8X8D{area}.DAX", "bank_block": bank_block, "bank_status": bstatus,
                    "rule_status": rule, "loadable_as_set": loadable,
                    "wrapped": bool(rb >= RELOC_THRESHOLD and rb + off > 0xFF),
                    "observed_status": OBS_UNOBS, "observed_in": [],
                })
    return rows


# ---------------------------------------------------------------------------
# Surveys: ADAPTER. Every call into por_view_predict is here (one place to fix a rename).
# ---------------------------------------------------------------------------

def survey_facts(sv: Survey, install: Path) -> Dict[str, Any]:
    """Verdicts, the loaded (block, record, set, dest) tuples and the observed cells of one survey."""
    wd_sets = {1: sv.sets[0], 2: sv.sets[1], 3: sv.sets[2]}
    rep = pvp.run(sv.directory, install, sv.area, wd_sets, PRIMARY, PIECE9_START, sv.spill)
    _tables, filled, _calls = pvp.plan_wallsets(install, sv.area, wd_sets, sv.spill)
    views = pvg.load_views(sv.directory / "views.jsonl")
    for v in views:
        v["packed"] = pvg.packed_grid(v["raw"])
    _cid_of, bytes_of = pvp.assign_cell_ids(views)
    if len(bytes_of) != rep["cell_ids"]["distinct_cells"]:
        raise Refusal(f"survey {sv.name}: cell-id count differs from the view report")
    verdicts = {r["id"]: {"verdict": r["verdict"], "cell": bytes_of[r["top_observed"]],
                          "occurrences": r["occurrences"]}
                for r in rep["modes"][PRIMARY]["ids"]}
    loaded = [{"block": e["block"], "record": e.get("record", 0), "set": e.get("call_set", d),
               "dest": d} for d, e in sorted(filled.items())]
    h2 = rep["h2"][PRIMARY]["sets"]
    return {"views": rep["inputs"]["views"], "geo_block": rep["inputs"]["geo_block"],
            "verdicts": verdicts, "loaded": loaded,
            "h2_hit_rate": {s: h2[s]["hit_rate"] for s in ("1", "2", "3")}}


# ---------------------------------------------------------------------------
# Observation
# ---------------------------------------------------------------------------

def cell_matches(tile: bytes, observed: bytes) -> bool:
    """Packed 8x8 cells, nibble by nibble. Colour 0xD in the tile matches anything."""
    if len(tile) != len(observed):
        return False
    for t, o in zip(tile, observed):
        for tn, on in ((t >> 4, o >> 4), (t & 15, o & 15)):
            if tn != WILDCARD and tn != on:
                return False
    return True


def observe_row(row: Dict[str, Any], verdict: Optional[Dict[str, Any]],
                bank_cache: Dict[Tuple[int, int], Tuple[str, Optional[List[bytes]]]]) -> Tuple[str, Optional[str]]:
    if row["relocated_id"] == 0:
        return OBS_UNOBS, "empty"
    if verdict is None:
        return OBS_UNOBS, "not-drawn"
    if verdict["verdict"] == "inconsistent":
        return OBS_INC, None
    if row["rule_status"] != RULE_IN:
        return OBS_MIS, f"no-tile:{row['rule_status']}"
    _status, tiles = bank_cache[(row["area"], row["bank_block"])]
    if cell_matches(tiles[row["tile_index"]], verdict["cell"]):
        return OBS_CONS, None
    return OBS_MIS, None


def combine(statuses: Sequence[str]) -> str:
    for s in OBS_PRECEDENCE:
        if s in statuses:
            return s
    return OBS_UNOBS


# ---------------------------------------------------------------------------
# Whole run
# ---------------------------------------------------------------------------

def build(install: Path, surveys: Sequence[Survey]) -> Dict[str, Any]:
    """Compute the whole document in memory (nothing written)."""
    archives = {a: pvp.load_8x8d(pvg.find_dax(install, f"8X8D{a}.DAX")) for a in AREAS}
    bank_cache: Dict[Tuple[int, int], Tuple[str, Optional[List[bytes]]]] = {}
    blocks: List[Dict[str, Any]] = []
    rows: List[Dict[str, Any]] = []
    for a in AREAS:
        for blk in read_walldef_blocks(install, a):
            blocks.append(blk)
            if blk["flag"] is None:
                rows.extend(rule_rows(a, blk, archives[a], bank_cache))
    rows.sort(key=lambda r: (r["area"], r["block"], r["record"], r["set_pos"], r["slot"]))
    by_key = {(r["area"], r["block"], r["record"], r["set_pos"], r["slot"]): r for r in rows}

    survey_docs: List[Dict[str, Any]] = []
    for sv in sorted(surveys, key=lambda s: (s.name, s.area, s.sets, s.spill)):
        doc: Dict[str, Any] = {"name": sv.name, "area": sv.area, "sets": list(sv.sets), "spill": sv.spill}
        try:
            facts = survey_facts(sv, install)
        except (pvg.Refusal, ValueError, OSError, pm.PorMapError) as exc:
            doc.update({"status": "refused", "reason": str(exc), "loaded": [], "observed": {}})
            survey_docs.append(doc)
            continue
        counts: Counter = Counter()
        for ld in facts["loaded"]:
            for slot in range(SLOTS):
                key = (sv.area, ld["block"], ld["record"], ld["set"], slot)
                row = by_key.get(key)
                if row is None:
                    raise Refusal(f"survey {sv.name}: loaded block {ld['block']} record {ld['record']} "
                                  f"has no rule rows (internal)")
                status, note = observe_row(row, facts["verdicts"].get(row["relocated_id"]), bank_cache)
                if status != OBS_UNOBS:
                    row["observed_in"].append({"survey": sv.name, "status": status, "note": note})
                    counts[status] += 1
        doc.update({"status": "ok", "reason": None, "views": facts["views"], "geo_block": facts["geo_block"],
                    "loaded": facts["loaded"], "h2_hit_rate_wrap": facts["h2_hit_rate"],
                    "verdicts": dict(Counter(v["verdict"] for v in facts["verdicts"].values())),
                    "observed": {k: counts[k] for k in (OBS_CONS, OBS_MIS, OBS_INC)}})
        survey_docs.append(doc)

    for r in rows:
        r["observed_in"].sort(key=lambda o: (o["survey"], o["status"]))
        r["observed_status"] = combine([o["status"] for o in r["observed_in"]])

    return _document(install, blocks, rows, survey_docs)


def _document(install: Path, blocks: List[Dict[str, Any]], rows: List[Dict[str, Any]],
              survey_docs: List[Dict[str, Any]]) -> Dict[str, Any]:
    block_docs = []
    for b in blocks:
        bdoc = {k: b[k] for k in ("area", "block", "toc_index", "raw_bytes", "records", "flag")}
        bdoc["status"] = "rowed" if b["flag"] is None else "flagged"
        if b["flag"] is None:
            k = b["records"]
            bdoc["bank_blocks"] = [_bank_block(b["block"], k, i) for i in range(k)]
        block_docs.append(bdoc)

    groups: Dict[Tuple[int, int, int], List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(r["area"], r["block"], r["set_pos"])].append(r)
    block_set = []
    for (a, b, s) in sorted(groups):
        g = groups[(a, b, s)]
        block_set.append({
            "area": a, "block": b, "set_pos": s,
            "records": len({r["record"] for r in g}),
            "loadable_records": len({r["record"] for r in g if r["loadable_as_set"]}),
            "rows": len(g),
            "distinct_ids": len({r["relocated_id"] for r in g if r["relocated_id"]}),
            **_rule_counts(g), **_obs_counts(g)})

    loaded_combos: Dict[int, set] = defaultdict(set)
    for sdoc in survey_docs:
        if sdoc["status"] == "ok":
            for ld in sdoc["loaded"]:
                loaded_combos[sdoc["area"]].add((ld["block"], ld["record"], ld["set"]))
    coverage = []
    for a in AREAS:
        ab = [b for b in block_docs if b["area"] == a]
        ar = [r for r in rows if r["area"] == a]
        records = sum(b["records"] for b in ab if b["status"] == "rowed")
        coverage.append({
            "area": a, "blocks": len(ab),
            "rowed_blocks": sum(1 for b in ab if b["status"] == "rowed"),
            "flagged_blocks": sum(1 for b in ab if b["status"] == "flagged"),
            "records": records, "rows": len(ar),
            "combos_total": records * LAST_SET, "combos_loaded": len(loaded_combos[a]),
            **_rule_counts(ar), **_obs_counts(ar)})

    flagged = [{"area": b["area"], "block": b["block"], "raw_bytes": b["raw_bytes"], "flag": b["flag"]}
               for b in blocks if b["flag"] is not None]
    surveys_out = [{k: v for k, v in s.items()} for s in survey_docs]
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
        "hypothesis": True, "playable": False, "binds_wall_slot": False,
        "statement": STATEMENT,
        "rule": {
            "relocation": "raw >= 0x2D: (raw + SYMBOL_SET_FIX[s] - SYMBOL_SET_FIX[1]) mod 256; s = set position",
            "tile_index": "relocated id N - SYMBOL_SET_FIX[s]; s = set position the block is loaded as",
            "bank": ("8X8D{area}.DAX block B (single record) or B*10+i+1 (record i of a k>1 block): "
                     "HYPOTHESIS as used by por_view_predict"),
            "empty": "N == 0", "statuses": list(RULE_STATUSES),
            "observation": ("row observed only where (block, record, set) was loaded in a survey and N was drawn; "
                            "tile colour 0xD is a wildcard (hypothesis)"),
            "observed_statuses": list(OBS_STATUSES),
        },
        "inputs": {"install_folder": install.name, "areas": list(AREAS), "primary_offmap": PRIMARY,
                   "piece9_start": PIECE9_START, "set_positions": list(SET_POSITIONS),
                   "surveys": len(survey_docs),
                   "surveys_refused": sum(1 for s in survey_docs if s["status"] == "refused")},
        "blocks": block_docs,
        "flagged_blocks": flagged,
        "block_set_summary": block_set,
        "area_coverage": coverage,
        "surveys": surveys_out,
        "rows": rows,
    }


def _rule_counts(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    c = Counter(r["rule_status"] for r in rows)
    return {"in_bank": c[RULE_IN], "out_of_bank": c[RULE_OUT], "empty": c[RULE_EMPTY], "no_bank": c[RULE_NOBANK]}


def _obs_counts(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    c = Counter(r["observed_status"] for r in rows)
    return {"observed_consistent": c[OBS_CONS], "observed_mismatch": c[OBS_MIS],
            "observed_inconsistent": c[OBS_INC], "unobserved": c[OBS_UNOBS]}


# ---------------------------------------------------------------------------
# Rendering and writing
# ---------------------------------------------------------------------------

def _id_ranges(ids: Sequence[int]) -> str:
    vals = sorted(set(ids))
    spans: List[Tuple[int, int]] = []
    for v in vals:
        if spans and v == spans[-1][1] + 1:
            spans[-1] = (spans[-1][0], v)
        else:
            spans.append((v, v))
    parts = [f"0x{a:02X}" if a == b else f"0x{a:02X}-0x{b:02X}" for a, b in spans]
    return ", ".join(parts) if parts else "none"


def dump_json(doc: Dict[str, Any]) -> str:
    """Deterministic JSON with one row per line (the rows list is large)."""
    lines = ["{"]
    keys = sorted(doc)
    for i, k in enumerate(keys):
        comma = "," if i < len(keys) - 1 else ""
        if k == "rows":
            body = ",\n".join("    " + json.dumps(r, sort_keys=True, separators=(",", ":"))
                              for r in doc[k])
            lines.append(f'  "rows": [\n{body}\n  ]{comma}' if doc[k] else f'  "rows": []{comma}')
        else:
            text = json.dumps(doc[k], indent=2, sort_keys=True).replace("\n", "\n  ")
            lines.append(f"  {json.dumps(k)}: {text}{comma}")
    return "\n".join(lines) + "\n}\n"


def render_markdown(doc: Dict[str, Any]) -> str:
    L: List[str] = [
        "# Pool of Radiance WALLDEF -> 8X8D candidate binding table (M2)",
        "",
        f"Status: {doc['status']}. hypothesis: true, playable: false, binds_wall_slot: false.",
        "",
        doc["statement"],
        "",
        "Rule (candidate): relocated id N = raw byte, moved by SYMBOL_SET_FIX[s] - SYMBOL_SET_FIX[1] when raw >= 0x2D; "
        "tile index = N - SYMBOL_SET_FIX[s] (s = set position); bank = the 8X8D{area} block paired with the record "
        "(B, or B*10+i+1 for multi-record blocks, hypothesis). Colour 0xD in a tile is a wildcard (hypothesis).",
        "",
        "Rows are kept for every set position 1..3, so a block is covered for every set it could be loaded as.",
        f"Rows: {len(doc['rows'])}. Blocks: {len(doc['blocks'])} ({sum(1 for b in doc['blocks'] if b['status'] == 'rowed')} rowed, "
        f"{len(doc['flagged_blocks'])} flagged).",
        "",
        "## Surveys",
        "",
        "| survey | area | sets | spill | status | views | loaded combos | function / mostly / inconsistent | observed consistent / mismatch / inconsistent |",
        "|---|---:|---|---|---|---:|---:|---|---|",
    ]
    for s in doc["surveys"]:
        sets = ",".join(str(x) for x in s["sets"])
        if s["status"] == "ok":
            v = s["verdicts"]
            o = s["observed"]
            L.append(f"| {s['name']} | {s['area']} | {sets} | {'yes' if s['spill'] else 'no'} | ok | {s['views']} | "
                     f"{len(s['loaded'])} | {v.get('function', 0)} / {v.get('mostly', 0)} / {v.get('inconsistent', 0)} | "
                     f"{o[OBS_CONS]} / {o[OBS_MIS]} / {o[OBS_INC]} |")
        else:
            L.append(f"| {s['name']} | {s['area']} | {sets} | {'yes' if s['spill'] else 'no'} | REFUSED: {s['reason']} | "
                     f"- | - | - | - |")
    L += ["", "## Coverage per area", "",
          "| area | blocks | rowed | flagged | records | rows | in-bank | out-of-bank | empty | no-bank | "
          "combos loaded / total | obs consistent | obs mismatch | obs inconsistent | unobserved |",
          "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|"]
    for c in doc["area_coverage"]:
        L.append(f"| {c['area']} | {c['blocks']} | {c['rowed_blocks']} | {c['flagged_blocks']} | {c['records']} | "
                 f"{c['rows']} | {c['in_bank']} | {c['out_of_bank']} | {c['empty']} | {c['no_bank']} | "
                 f"{c['combos_loaded']} / {c['combos_total']} | {c['observed_consistent']} | {c['observed_mismatch']} | "
                 f"{c['observed_inconsistent']} | {c['unobserved']} |")
    L += ["", "## Per (area, block, set position)", "",
          "| area | block | set | records (loadable) | rows | distinct ids | in-bank | out-of-bank | empty | no-bank | "
          "obs consistent | obs mismatch | obs inconsistent | unobserved |",
          "|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for g in doc["block_set_summary"]:
        L.append(f"| {g['area']} | {g['block']} | {g['set_pos']} | {g['records']} ({g['loadable_records']}) | {g['rows']} | "
                 f"{g['distinct_ids']} | {g['in_bank']} | {g['out_of_bank']} | {g['empty']} | {g['no_bank']} | "
                 f"{g['observed_consistent']} | {g['observed_mismatch']} | {g['observed_inconsistent']} | {g['unobserved']} |")
    rows = doc["rows"]
    L += ["", "## Residual: out-of-bank (every (area, block, record, set position) with out-of-bank rows)", ""]
    groups: Dict[Tuple[int, int, int, int], List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(r["area"], r["block"], r["record"], r["set_pos"])].append(r)
    any_oob = False
    for key in sorted(groups):
        oob = [r for r in groups[key] if r["rule_status"] == RULE_OUT]
        if oob:
            any_oob = True
            a, b, rec, s = key
            L.append(f"- area {a} block {b} record {rec} set {s}: {len(oob)} slots; relocated ids "
                     f"{_id_ranges([r['relocated_id'] for r in oob])}")
    if not any_oob:
        L.append("none")
    nob = [r for r in rows if r["rule_status"] == RULE_NOBANK]
    L += ["", "## Residual: no-bank", ""]
    L.append("none" if not nob else "\n".join(
        f"- area {r['area']} block {r['block']} record {r['record']} set {r['set_pos']} slot {r['slot']}: "
        f"bank {r['bank_block']} {r['bank_status']}" for r in nob[:500]) + ("" if len(nob) <= 500 else
                                                                           f"\n- ... {len(nob) - 500} more"))
    L += ["", "## Residual: observed-mismatch", ""]
    _row_list(L, [r for r in rows if r["observed_status"] == OBS_MIS])
    L += ["", "## Residual: observed-inconsistent", ""]
    _row_list(L, [r for r in rows if r["observed_status"] == OBS_INC])
    L += ["", "## Flagged blocks (no rows)", ""]
    L.append("none" if not doc["flagged_blocks"] else "\n".join(
        f"- area {f['area']} block {f['block']}: {f['raw_bytes']} bytes, {f['flag']}" for f in doc["flagged_blocks"]))
    L += ["", "## Notes", "",
          "- Set 0 (relocated ids 0x01..0x2D, raw bytes below 0x2D at any set position) has no tile under this rule: "
          "index = N - SYMBOL_SET_FIX[s] is negative. por_view_predict's H2 routes those ids to set 0 (index = id - 1) "
          "and resolves 43-63 % of them; this table does not.",
          "- An observed id is attributed to every loaded row that produces it; ids produced by two loaded records of one "
          "survey are not disentangled.",
          "- Observations come from the wrap off-map mode only.",
          "- Empty = relocated id 0 (raw 0, or a wrap that lands on 0).",
          "", STATEMENT, ""]
    return "\n".join(L)


def _row_list(L: List[str], rows: List[Dict[str, Any]]) -> None:
    if not rows:
        L.append("none")
        return
    for r in rows:
        notes = "; ".join(f"{o['survey']}: {o['status']}" + (f" ({o['note']})" if o["note"] else "")
                          for o in r["observed_in"])
        tile = "null" if r["tile_index"] is None else str(r["tile_index"])
        L.append(f"- area {r['area']} block {r['block']} record {r['record']} set {r['set_pos']} slot {r['slot']}: "
                 f"raw 0x{r['raw']:02X}, id 0x{r['relocated_id']:02X}, tile {tile}, bank {r['bank_block']} "
                 f"({r['rule_status']}); {notes}")


def write_outputs(doc: Dict[str, Any], out_dir: Path) -> Tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pj = out_dir / OUT_JSON
    pm_ = out_dir / OUT_MD
    pj.write_text(dump_json(doc), encoding="utf-8", newline="\n")
    pm_.write_text(render_markdown(doc) + "\n", encoding="utf-8", newline="\n")
    return pj, pm_


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
    ap.add_argument("--out-dir", type=Path, required=True, help="output folder (created); must lie outside the install")
    ap.add_argument("--survey", action="append", default=[], metavar=SURVEY_SYNTAX,
                    help="a survey: views folder, its area and the three set block ids; ':spill' for multi-record "
                         "loads (repeatable)")
    ap.add_argument("--dry-run", action="store_true", help="compute and print the plan; write nothing")
    args = ap.parse_args(argv)
    try:
        if _is_within(args.out_dir, args.install):
            raise Refusal(f"refusing to write inside the install folder: {args.out_dir.name}")
        if args.out_dir.exists() and not args.out_dir.is_dir():
            raise Refusal(f"--out-dir {args.out_dir.name} exists and is not a folder")
        surveys = [parse_survey(t) for t in args.survey]
        for sv in surveys:
            sv.check_files()
        if not args.install.is_dir():
            raise Refusal(f"--install {args.install.name} is not a folder")
        doc = build(args.install, surveys)
        if args.dry_run:
            per_area = {c["area"]: c["rows"] for c in doc["area_coverage"]}
            print(f"por_wall_binding: dry run, nothing written. Would write {OUT_JSON} and {OUT_MD} "
                  f"to the out-dir.")
            print(f"por_wall_binding: plan: {len(doc['rows'])} rows over "
                  f"{sum(1 for b in doc['blocks'] if b['status'] == 'rowed')} rowed blocks; "
                  f"flagged blocks {len(doc['flagged_blocks'])}; rows per area "
                  + ", ".join(f"{a}={per_area[a]}" for a in AREAS))
            print(f"por_wall_binding: plan: surveys {len(doc['surveys'])} "
                  f"(refused {doc['inputs']['surveys_refused']}): "
                  + ("; ".join(f"{s['name']} area {s['area']} sets {','.join(map(str, s['sets']))}"
                               + (" spill" if s["spill"] else "") for s in doc["surveys"]) or "none"))
            return 0
        write_outputs(doc, args.out_dir)
    except (pvg.Refusal, OSError, pm.PorMapError, ValueError) as exc:
        print(f"por_wall_binding: refused: {exc}", file=sys.stderr)
        return 2
    print(f"por_wall_binding: {len(doc['rows'])} rows; surveys {len(doc['surveys'])} "
          f"(refused {doc['inputs']['surveys_refused']}); wrote {OUT_JSON} and {OUT_MD}; "
          f"hypothesis, candidate table, binds no wall slot, playable: false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
