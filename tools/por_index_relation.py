#!/usr/bin/env python3
"""Pool of Radiance WALLDEF -> 8X8D index relation comparison (slice 7).

Status: HYPOTHESIS-COMPARISON-UNVERIFIED. This tool scores several plausible
readings of a WALLDEF byte as an 8X8D item index and reports, for each one,
how many cells would land in a valid item of the paired block. It does NOT
select an interpretation, does NOT bind a PoR wall slot to a tile, does NOT
produce art, and does NOT claim a playable module. Read-only on the install;
it writes only to an explicit output folder.

Why a comparison and not a decision: a range count is a property of the
reading, not evidence that the reading is the one the engine uses. Several
readings here are satisfiable by construction (a band-shifted reading always
lands inside a 70-item block for the cells it routes there), so the counts
say which readings are arithmetically possible for this data, nothing more.

Readings compared (per WALLDEF record r of a block with k records, loaded by
a call with set S; the record's bank is b = S + r):

  raw            idx = v. The paired 8X8D block is indexed directly.
  cok-setS       CoK LoadWalldef + Put8x8Symbol, cited from
                 docs/engine/research/firstperson-wall-walk-cok.md 3.1-3.2
                 (research, outside this repo; unverified for PoR):
                   off  = symbol_set_fix[S] - symbol_set_fix[1]
                   v1   = (v + off) mod 256 if v >= 0x2D else v   (Offset)
                   bank = band(v1)   (0x01..0x2D->0, 0x2E..0x73->1,
                                      0x74..0xB9->2, 0xBA..0xFF->3)
                   idx  = v1 - symbol_set_fix[bank]
                 valid only when bank == b and idx < N(paired block).
  subtract-setS  idx = v - symbol_set_fix[b]. No Offset step. This is the
                 naive reading that subtracts the set's base directly; it is
                 included to show the effect of skipping the Offset step.

symbol_set_fix = (0x0001, 0x002E, 0x0074, 0x00BA, 0x0100) as cited. It is a
research constant, not a PoR-verified value.

Population rules:
  * a call with set S may load a block with k records only when S + k <= 4
    (CoK's FATAL check). So cok/subtract candidates for S apply only to
    records of blocks with S + k <= 4. raw applies to every record.
  * a record whose paired 8X8D block is absent, ambiguous, RLE-broken or
    unsupported is counted as pairing-unavailable and is not scored.
  * pairing is the documented B*10+r+1 (k>1) or B (k==1); no alternative
    pairing is tried.

Provenance:
  * each block row carries its archive hash, TOC index, block id, record
    count, the permitted call sets, and any LOAD_PIECES census occurrences
    that name the block (set and branch, hypothesis-unverified). The ECL <->
    area match is an assumption carried from por_wall_candidates.

Usage
  python3 tools/por_index_relation.py --install "G:/Games/Pool of Radiance/POOLRAD" \\
      -o data/work/por-index-relation/retail \\
      --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_index_relation.json           schema openua.por-index-relation, playable: false
  por_index_relation_report.md      comparison table, assumptions, limits
No preview images are written: a rendered reading would look like a binding.

Exit codes: 0 analysis complete, no archive/block diagnostic, every record
scored; 1 output written but a diagnostic or a record had no paired 8X8D block;
2 named refusal (bad install, refused output location, bad argument, bad census
file, source changed). Out-of-range counts are findings and do not change the
exit code. The source is opened "rb", hashed before and after, never written.
Stdlib only, plus the helpers in por_wall_candidates.py and its imports.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError
from por_wall_candidates import (LOADPIECES_SCHEMA, _family, _pair_status,
                                 _read_8x8d, _read_walldef, load_links,
                                 paired_8x8d_ids, CandidateError)
from por_walls import WALLDEF_COLS, WALLDEF_ROWS

SCHEMA = "openua.por-index-relation"
SCHEMA_VERSION = 1
STATUS = "hypothesis-comparison-unverified"
TOOL = "tools/por_index_relation.py"
AREAS = tuple(range(1, 9))
DEFAULT_AREAS = AREAS
CELLS_PER_RECORD = WALLDEF_ROWS * WALLDEF_COLS      # 780
CALL_SETS = (1, 2, 3)                              # CoK LoadWalldef: sets 1..3
MAX_SLOT = 4                                       # CoK: (k) + symbolSet > 4 is FATAL

# CoK research constants (docs/engine/research/firstperson-wall-walk-cok.md, Gbl.cs).
SYMBOL_SET_FIX = (0x0001, 0x002E, 0x0074, 0x00BA, 0x0100)
OFFSET_FROM = 0x2D                                 # Offset adds to cells >= 0x2D
BANDS = ((0, 0x01, 0x2D), (1, 0x2E, 0x73), (2, 0x74, 0xB9), (3, 0xBA, 0xFF),
         (4, 0x100, 0x127))

# Candidate ids (see the module docstring for each reading's assumption).
RAW = "raw"
COK = "cok-set%d"
SUB = "subtract-set%d"
CANDIDATE_IDS = ([RAW] + [COK % s for s in CALL_SETS]
                 + [SUB % s for s in CALL_SETS])

# Reason codes, one per scored cell.
R_VALID = "valid"
R_OOR = "out-of-range"                 # index >= paired item count
R_BELOW = "below-zero"                 # subtract reading goes negative
R_OTHER = "other-set-bank"             # CoK routes the cell to a different set
R_FIXED = "fixed-bank-0"               # CoK routes the cell to the fixed set-0 bank
R_UNROUTED = "unrouted-zero"           # CoK: value 0 is no band (exception)
REASONS = (R_VALID, R_OOR, R_BELOW, R_OTHER, R_FIXED, R_UNROUTED)

BAND_LABELS = ("zero-0x00", "band-0x01-0x2D", "band-0x2E-0x73",
               "band-0x74-0xB9", "band-0xBA-0xFF")

LIMITS = [
    "no PoR wall slot is bound to any 8X8D tile, texture group or OpenUA art",
    "no candidate is selected; the coverage counts do not choose one reading",
    "a band-shifted reading is satisfiable by construction for the cells it "
    "routes to its own bank; its valid count is not evidence for the rule",
    "the CoK constants are a research source for Gbl.cs, not verified for PoR",
    "cells that CoK routes to another set's bank or to the fixed bank 0 need that "
    "bank's 8X8D block, which is not loaded for this record; they are not validated",
    "the set of a call is a census hypothesis (ECL <-> area assumed); no set is assumed here",
    "a valid index does not show the intended tile; there is no screen or DOS capture",
    "no visual equivalence with the DOS game and no playable module",
]
NEXT_EVIDENCE = [
    "a decoded PoR LOAD_PIECES operand table that fixes the set of each WALLDEF call",
    "the PoR loader's Offset step, or a PoR capture of a known WALLDEF cell drawn on screen",
    "the PoR 8X8D bank layout for each set (which block a set-0 or set-4 bank draws from)",
    "a screen or DOS capture that distinguishes raw, cok-setS and subtract-setS for at "
    "least one cell with a value in each band",
]


class RelationError(PorMapError):
    """A named error for one archive or block; the run continues."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def band_of(v: int) -> Optional[int]:
    """CoK Put8x8Symbol band for a value, or None (value 0 and anything past 0xFF)."""
    for bank, lo, hi in BANDS:
        if lo <= v <= hi:
            return bank
    return None


def band_label(v: int) -> str:
    """Descriptive label for a WALLDEF value (0, one of the CoK bands, or other)."""
    if v == 0:
        return "zero-0x00"
    b = band_of(v)
    if b is None:
        return "other"
    return "band-0x%02X-0x%02X" % (BANDS[b][1], BANDS[b][2])


def permitted_sets(k: int) -> list[int]:
    """Call sets S with S + k <= 4 (CoK's FATAL check). k==1 gives 1,2,3."""
    return [s for s in CALL_SETS if s + k <= MAX_SLOT]


# --------------------------------------------------------------------------
# Pure scoring
# --------------------------------------------------------------------------

def cok_cell(v: int, call_set: int, own_bank: int, n_items: int) -> str:
    """CoK composite for one WALLDEF value under a call with set `call_set`."""
    off = SYMBOL_SET_FIX[call_set] - SYMBOL_SET_FIX[1]
    v1 = ((v + off) & 0xFF) if v >= OFFSET_FROM else v
    bank = band_of(v1)
    if bank is None:
        return R_UNROUTED
    if bank == 0:
        return R_FIXED
    if bank != own_bank:
        return R_OTHER
    return R_VALID if (v1 - SYMBOL_SET_FIX[bank]) < n_items else R_OOR


def subtract_cell(v: int, bank: int, n_items: int) -> str:
    idx = v - SYMBOL_SET_FIX[bank]
    if idx < 0:
        return R_BELOW
    return R_VALID if idx < n_items else R_OOR


def raw_cell(v: int, n_items: int) -> str:
    return R_VALID if v < n_items else R_OOR


def score_record(grid: list[list[int]], k: int, r: int, n_items: int) -> dict:
    """Reason counts per applicable candidate for one record with a known paired N."""
    cells = [v for row in grid for v in row]
    out: dict[str, Counter] = {RAW: Counter(raw_cell(v, n_items) for v in cells)}
    for s in permitted_sets(k):
        bank = s + r                              # record r of a set-s call sits in set s+r
        out[COK % s] = Counter(cok_cell(v, s, bank, n_items) for v in cells)
        out[SUB % s] = Counter(subtract_cell(v, bank, n_items) for v in cells)
    return {cid: {code: c[code] for code in REASONS if c[code]}
            for cid, c in out.items()}


def walldef_value_histogram(blocks_records: list[list[list[list[int]]]]) -> list[int]:
    hist = [0] * 256
    for records in blocks_records:
        for grid in records:
            for row in grid:
                for v in row:
                    hist[v] += 1
    return hist


# --------------------------------------------------------------------------
# Whole run
# --------------------------------------------------------------------------

def _census_sets(links: Optional[dict], area: int, block_id: int) -> list[dict]:
    if not links:
        return []
    return [{"set": o["set"], "branch": o["branch"], "ecl_archive": o["ecl_archive"],
             "toc_index": o["toc_index"], "instruction_offset": o["instruction_offset"],
             "status": "hypothesis-unverified-for-por"}
            for o in links.get((area, block_id), [])]


def _load_census(loadpieces: Optional[Path]):
    if loadpieces is None:
        return None, None
    if not loadpieces.is_file():
        raise CandidateError("LOAD_PIECES census file not found")
    raw_census = loadpieces.read_bytes()
    try:
        census = json.loads(raw_census.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CandidateError("LOAD_PIECES census is not readable JSON: %s" % exc)
    if census.get("schema") != LOADPIECES_SCHEMA:
        raise CandidateError("LOAD_PIECES census has an unexpected schema")
    prov = {"file": loadpieces.name, "sha256": _sha(raw_census), "schema": LOADPIECES_SCHEMA}
    return load_links(census), prov


def run(install: Path, out: Path, areas: tuple[int, ...],
        loadpieces: Optional[Path]) -> dict:
    if not install.is_dir():
        raise PorSourceError("install folder not found")
    out = validate_output_dir(install, out)
    links, census_prov = _load_census(loadpieces)

    reads: list[dict] = []
    diags: list[dict] = []
    absent: list[dict] = []
    archives: list[dict] = []
    blocks: list[dict] = []
    all_walldef_records: list[list[list[list[int]]]] = []
    for n in areas:
        wd_state, wd, file_wd = _family(install, "WALLDEF", n, reads, diags, _read_walldef)
        x8_state, x8, file_x8 = _family(install, "8X8D", n, reads, diags, _read_8x8d)
        for fam, st in (("WALLDEF", wd_state), ("8X8D", x8_state)):
            if st == "absent":
                absent.append({"area": n, "family": fam, "file": "%s%d.DAX" % (fam, n)})
        archives.append({"area": n, "walldef": wd_state, "8x8d": x8_state})
        if wd is None:
            continue
        for blk in wd["blocks"]:
            if blk["status"] != "ok":
                continue
            k = len(blk["records"])
            all_walldef_records.append(blk["records"])
            if k not in (1, 2, 3):
                diags.append({"code": "record-count-outside-documented-range", "area": n,
                              "file": file_wd, "toc_index": blk["toc_index"],
                              "block_id": blk["block_id"], "records": k,
                              "message": "WALLDEF block has %d records; CoK documents 1..3" % k})
            pids = paired_8x8d_ids(blk["block_id"], k)
            recs = []
            for r, grid in enumerate(blk["records"]):
                pid = pids[r]
                err, e = _pair_status(x8, x8_state, pid)
                n_items = e["item_count"] if (err is None and e and e.get("status") == "ok") else None
                row = {"record": r, "paired_8x8d": {
                    "block_id": pid, "file": file_x8,
                    "status": err or "ok",
                    "toc_index": e["toc_index"] if e else None,
                    "item_count": n_items}}
                row["walldef_bands"] = dict(sorted(Counter(
                    band_label(v) for rr in grid for v in rr).items()))
                if n_items is not None:
                    row["by_candidate"] = score_record(grid, k, r, n_items)
                recs.append(row)
            blocks.append({"area": n, "walldef": {"file": file_wd, "toc_index": blk["toc_index"],
                                                  "block_id": blk["block_id"], "records": k},
                           "permitted_call_sets": permitted_sets(k),
                           "census_sets": _census_sets(links, n, blk["block_id"]),
                           "records": recs})

    # The source must be byte-identical after the whole read.
    for rd in reads:
        if _sha(rd["path"].read_bytes()) != rd["sha256"]:
            raise PorSourceError("%s changed while it was being read" % rd["file"])

    return {"out": out, "blocks": blocks, "diagnostics": diags, "absent": absent,
            "reads": reads, "archives": archives, "census": census_prov, "areas": areas,
            "walldef_histogram": walldef_value_histogram(all_walldef_records)}


def _applies(cid: str, k: int) -> bool:
    """A raw reading applies to every record; a set-S reading needs S + k <= 4."""
    if cid == RAW:
        return True
    return int(cid[-1]) + k <= MAX_SLOT


def _flatten(result: dict) -> list[dict]:
    """One row per WALLDEF record, with its block's record count and census set
    provenance. Provenance only: census_set_match never selects a candidate."""
    flat = []
    for b in result["blocks"]:
        k = b["walldef"]["records"]
        census_sets = {c["set"] for c in b["census_sets"]}
        for rec in b["records"]:
            row = dict(rec)
            row["_k"] = k
            row["census_set_match"] = {cid: int(cid[-1]) in census_sets
                                       for cid in CANDIDATE_IDS if cid != RAW}
            flat.append(row)
    return flat


def _aggregate(flat: list[dict], population: str) -> dict:
    """Totals per candidate over one population: 'all' records, or 'k1' records
    of single-record blocks (a population every set-S reading shares)."""
    rows = [r for r in flat if population == "all" or r["_k"] == 1]
    out = {}
    for cid in CANDIDATE_IDS:
        pop = scored = census = 0
        reasons: Counter = Counter()
        for rec in rows:
            if not _applies(cid, rec["_k"]):
                continue
            pop += 1
            if "by_candidate" not in rec:
                continue
            scored += 1
            reasons.update(rec["by_candidate"][cid])
            if rec["census_set_match"].get(cid):
                census += 1
        scored_cells = scored * CELLS_PER_RECORD
        valid = reasons.get(R_VALID, 0)
        out[cid] = {
            "population_records": pop,
            "scored_records": scored,
            "scored_cells": scored_cells,
            "valid": valid,
            "valid_fraction": round(valid / scored_cells, 4) if scored_cells else None,
            "reasons": {code: reasons[code] for code in REASONS if reasons.get(code)},
            "census_linked_records": census,
        }
    unscored = sum(CELLS_PER_RECORD for r in rows if "by_candidate" not in r)
    return {"candidates": out, "unscored_cells": unscored}


def _candidate_table():
    yield (RAW, "none (no relocation, no set)",
           "raw index into the paired 8X8D block")
    for s in CALL_SETS:
        yield (COK % s,
               "call set %d; Offset = fix[%d]-fix[1]; bank = band(v+Offset); "
               "idx = v1 - fix[bank]; own bank = %d + record" % (s, s, s),
               "CoK LoadWalldef + Put8x8Symbol (research constants, unverified for PoR)")
    for s in CALL_SETS:
        yield (SUB % s,
               "call set %d; no Offset; bank = %d + record; idx = v - fix[bank]" % (s, s),
               "naive subtraction of the set base, no Offset step")


def _census_limit_check(blocks: list[dict]) -> dict:
    """Provenance check only: does any census set break CoK's S + k <= 4 limit?"""
    entries = violations = 0
    for b in blocks:
        k = b["walldef"]["records"]
        for c in b["census_sets"]:
            entries += 1
            if c["set"] + k > MAX_SLOT:
                violations += 1
    return {"entries": entries, "violations": violations}


def build_manifest(result: dict) -> dict:
    flat = _flatten(result)
    provenance = [{"area": r["area"], "family": r["family"], "file": r["file"],
                   "sha256": r["sha256"], "bytes": r["bytes"]} for r in result["reads"]]
    item_counts: Counter = Counter()
    pair_err: Counter = Counter()
    for b in result["blocks"]:
        for rec in b["records"]:
            p = rec["paired_8x8d"]
            if p["item_count"] is not None:
                item_counts[p["item_count"]] += 1
            else:
                pair_err[p["status"]] += 1
    hist = result["walldef_histogram"]
    band_counts: Counter = Counter()
    for v, c in enumerate(hist):
        if c:
            band_counts[band_label(v)] += c
    return {
        "schema": SCHEMA, "version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "tool": TOOL,
        "areas": list(result["areas"]),
        "constants": {
            "symbol_set_fix": ["0x%04X" % v for v in SYMBOL_SET_FIX],
            "offset_threshold": "0x%02X" % OFFSET_FROM,
            "bands": [{"bank": b, "lo": "0x%02X" % lo, "hi": "0x%02X" % hi,
                       "width": hi - lo + 1} for b, lo, hi in BANDS],
            "source": "docs/engine/research/firstperson-wall-walk-cok.md 3.1-3.2 "
                      "(research, outside this repo; unverified for PoR)",
        },
        "candidates": [{"id": cid, "assumption": assumption, "description": desc}
                       for cid, assumption, desc in _candidate_table()],
        "comparison": {"all_applicable": _aggregate(flat, "all"),
                       "single_record_blocks": _aggregate(flat, "k1")},
        "walldef_value_histogram": {str(v): hist[v] for v in range(256) if hist[v]},
        "walldef_value_bands": {k: band_counts[k] for k in sorted(band_counts)},
        "paired_8x8d_item_counts": {str(k): item_counts[k] for k in sorted(item_counts)},
        "paired_8x8d_unavailable": {k: pair_err[k] for k in sorted(pair_err)},
        "census_call_limit": _census_limit_check(result["blocks"]),
        "loadpieces_census": result["census"],
        "provenance": provenance,
        "absent": result["absent"],
        "archives": result["archives"],
        "diagnostics": result["diagnostics"],
        "blocks": [{"area": b["area"], "walldef": b["walldef"],
                    "permitted_call_sets": b["permitted_call_sets"],
                    "census_sets": b["census_sets"],
                    "records": b["records"]} for b in result["blocks"]],
        "limits": LIMITS,
        "next_evidence_needed": NEXT_EVIDENCE,
    }


def render_report(man: dict) -> str:
    comp = man["comparison"]
    lines = [
        "# Pool of Radiance WALLDEF -> 8X8D index relation (slice 7)", "",
        "**HYPOTHESIS-COMPARISON-UNVERIFIED. `playable: false`.** These are counts for "
        "several readings of a WALLDEF byte. No reading is selected, no PoR wall slot is "
        "bound, and no tile is drawn.", "",
        "## Candidates", "",
        "| Candidate | Assumption | Description |", "| --- | --- | --- |",
    ]
    for c in man["candidates"]:
        lines.append("| `%s` | %s | %s |" % (c["id"], c["assumption"], c["description"]))
    lines += ["", "CoK constants (research source, unverified for PoR): symbol_set_fix = "
              + ", ".join(man["constants"]["symbol_set_fix"]) + "; Offset applies to values >= "
              + man["constants"]["offset_threshold"] + " with a byte wrap.", ""]
    titles = (("all_applicable", "All applicable records"),
              ("single_record_blocks", "Common population: single-record blocks (k = 1)"))
    for key, title in titles:
        t = comp[key]
        lines += ["## " + title, "",
                  "| Candidate | Records | Scored cells | Valid | Valid % | Out of range | "
                  "Below zero | Other set bank | Fixed bank 0 | Unrouted zero | "
                  "Census-linked records |",
                  "| --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |"]
        for cid in CANDIDATE_IDS:
            c = t["candidates"][cid]
            rs = c["reasons"]
            pct = "-" if c["valid_fraction"] is None else "%.1f%%" % (100.0 * c["valid_fraction"])
            census = "-" if cid == RAW else str(c["census_linked_records"])
            lines.append("| `%s` | %d | %d | %d | %s | %d | %d | %d | %d | %d | %s |" % (
                cid, c["population_records"], c["scored_cells"], c["valid"], pct,
                rs.get(R_OOR, 0), rs.get(R_BELOW, 0), rs.get(R_OTHER, 0),
                rs.get(R_FIXED, 0), rs.get(R_UNROUTED, 0), census))
        lines += ["", "Cells not scored (paired 8X8D unavailable): %d." % t["unscored_cells"], ""]
    lines += ["## Value bands and item counts", "",
              "WALLDEF value bands over all WALLDEF cells (descriptive only): "
              + ", ".join("%s %d" % (k, v) for k, v in man["walldef_value_bands"].items()) + ".",
              "",
              "Paired 8X8D item counts used: "
              + (", ".join("%s x%d" % (k, v) for k, v in man["paired_8x8d_item_counts"].items())
                 or "none") + ".",
              "",
              "CoK band widths: " + ", ".join("bank %d = %d" % (b["bank"], b["width"])
                                              for b in man["constants"]["bands"]) + ".",
              ""]
    cl = man["census_call_limit"]
    lines += ["Census set assignments checked against the S + k <= 4 call limit: "
              "%d entries, %d violations (provenance check only)." % (
                  cl["entries"], cl["violations"]), ""]
    lines += ["## Diagnostics", ""]
    if man["diagnostics"]:
        for d in man["diagnostics"]:
            lines.append("- `%s` area %s %s: %s" % (d["code"], d.get("area"),
                                                   d.get("file", d.get("family", "")),
                                                   d["message"]))
    else:
        lines.append("- none")
    if man["paired_8x8d_unavailable"]:
        lines.append("- records without a usable paired 8X8D block: " + ", ".join(
            "`%s` x%d" % (k, v) for k, v in man["paired_8x8d_unavailable"].items()))
    lines += ["", "## Limits", ""] + ["- " + x for x in man["limits"]]
    lines += ["", "## Next evidence needed", ""] + ["- " + x for x in man["next_evidence_needed"]]
    lines.append("")
    return "\n".join(lines)


def write_outputs(result: dict) -> tuple[Path, Path]:
    out = result["out"]
    out.mkdir(parents=True, exist_ok=True)
    man = build_manifest(result)
    mpath = out / "por_index_relation.json"
    rpath = out / "por_index_relation_report.md"
    mpath.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n",
                     encoding="utf-8", newline="\n")
    rpath.write_text(render_report(man), encoding="utf-8", newline="\n")
    return mpath, rpath


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance WALLDEF -> 8X8D index relation comparison (slice 7). "
                    "Compares readings; selects none; playable: false.")
    ap.add_argument("--install", type=Path, required=True,
                    help="explicit PoR DOS folder (or its POOLRAD subfolder); read-only")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the source; under data/ in the repo)")
    ap.add_argument("--area", type=int, choices=AREAS, action="append",
                    help="limit to one area (repeatable); default all 1..8")
    ap.add_argument("--loadpieces", type=Path, default=None,
                    help="optional por_loadpieces.json census for set provenance")
    args = ap.parse_args(argv)
    areas = tuple(sorted(set(args.area))) if args.area else DEFAULT_AREAS
    try:
        result = run(args.install, args.out, areas, args.loadpieces)
    except (PorMapError, PorSourceError) as exc:
        print("por_index_relation: error: %s" % exc, file=sys.stderr)
        return 2
    mpath, rpath = write_outputs(result)
    man = build_manifest(result)
    allc = man["comparison"]["all_applicable"]["candidates"]
    print("por_index_relation: wrote %s and %s" % (mpath.name, rpath.name))
    for cid in CANDIDATE_IDS:
        c = allc[cid]
        print("por_index_relation: %-14s scored %6d cells, valid %6d, out of range %6d"
              % (cid, c["scored_cells"], c["valid"], c["reasons"].get(R_OOR, 0)))
    print("por_index_relation: no candidate selected; "
          "HYPOTHESIS-COMPARISON-UNVERIFIED, playable: false")
    for d in man["diagnostics"]:
        print("por_index_relation: diagnostic %s: %s" % (d["code"], d["message"]),
              file=sys.stderr)
    unavailable = sum(man["paired_8x8d_unavailable"].values())
    return 1 if (man["diagnostics"] or unavailable) else 0


if __name__ == "__main__":
    sys.exit(main())
