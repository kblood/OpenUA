#!/usr/bin/env python3
"""Pool of Radiance wall-art counts across areas 1-8: read-only, static.

Status: COUNT-ONLY. playable: false. binds_wall_slot: false. This tool counts bytes
and blocks that the retail install's own files contain. It does not decide which
PoR wall art a FRUA design should use (docs/por-wall-art-delivery.md, options A/B),
and it does not claim any WALLDEF block is drawn by any area.

What it counts, per area 1..8 (reads only; nothing is written under the install)
  GEO<n>.DAX        blocks, blocks that decode to a 1026-byte Gen1 GEO, cells, and
                    the wall slots 1..15 named by the four edges of every cell
                    (decoded with tools/por_map.decode_gen1_geo).
  WALLDEF<n>.DAX    blocks, flagged blocks (by reason), 780-byte records, and the
                    distinct non-zero WALLDEF ids those records hold
                    (tools/por_wall_binding.read_walldef_blocks).
  8X8D<n>.DAX       blocks that pass the 8X8D standard-frame check, and the tiles
                    they hold (tools/por_8x8d.check_block).
  ECL<n>.DAX        LOAD_PIECES (0x37) occurrences with three literal operands,
                    read through tools/por_loadpieces_census.census_archive. The
                    three operands are the WALLDEF block ids the census names as a
                    CoK-style hypothesis (por-m2-first-view-analysis.md, "Pieces").
                    The census does not say which area owns which ECL block, so
                    these are per ECL archive, not per area.

Evidence labels
  OBSERVED-STATIC  a count of bytes or blocks read from the install's own files.
  HYPOTHESIS       the WALLDEF ids named by a literal LOAD_PIECES operand are the
                   wall sets that area loads. This link is the M2 hypothesis, not a
                   verified fact. Walks that did not reach the end of the ECL block
                   (walk "complete": false) are counted separately, because an
                   absent 0x37 there is not established.

Usage
  python tools/por_wall_art_counts.py --install INSTALL [--json FILE]

  --install INSTALL  the Pool of Radiance folder (or its POOLRAD subfolder). Read only.
  --json FILE        also write the counts as JSON. FILE must not be inside INSTALL.
                     Without it the counts go to stdout as a short text summary.

Exit codes: 0 counts written; 2 refusal (missing install folder, FILE inside the install).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import por_8x8d as p8
import por_loadpieces_census as plc
import por_map as pm
import por_view_geo_correlate as pvg
import por_wall_binding as pwb
from por_walls import resolve_archive

SCHEMA = "openua.por-wall-art-counts"
SCHEMA_VERSION = 0
TOOL = "tools/por_wall_art_counts.py"
STATUS = "COUNT-ONLY (static; playable: false; binds_wall_slot: false)"
AREAS = tuple(range(1, 9))
EDGES = ("N", "E", "S", "W")
WALLDEF_RECORD = pwb.RECORD                 # 780 bytes = 5 rows x 156 ids
TILE_BYTES = p8.TILE_BYTES                  # 32 packed bytes per 8x8 tile (4 bpp)
PIECE_OPCODE = plc.OPCODE                   # 0x37, LOAD_PIECES
REFUSE_INSTALL = "install folder not found: %s"


class Refusal(Exception):
    """A named refusal (exit 2). Nothing is written when it is raised."""


# ---------------------------------------------------------------------------
# Pure helpers (no I/O): unit-tested on synthetic values
# ---------------------------------------------------------------------------

def geo_block_slots(cells: Iterable[dict]) -> Counter:
    """Count, per wall slot 1..15, the cell edges that name it. Slot 0 is no wall."""
    counts: Counter = Counter()
    for cell in cells:
        for d in EDGES:
            slot = cell["edges"][d][0]
            if slot:
                counts[slot] += 1
    return counts


def walldef_record_ids(record: bytes) -> set:
    """The distinct non-zero WALLDEF ids in one 780-byte record."""
    return set(record) - {0}


def pieces_triples(occurrences: Iterable[dict]) -> Dict[str, Any]:
    """Group LOAD_PIECES occurrences by framing. Only occurrences with three literal
    operands give a triple; the rest are counted as non-literal and never guessed."""
    by_framing: Dict[str, Dict[str, Any]] = {}
    for occ in occurrences:
        f = occ["framing"]
        slot = by_framing.setdefault(f, {"occurrences": 0, "literal_triples": Counter(),
                                         "non_literal": 0, "ids": set()})
        slot["occurrences"] += 1
        ops = occ.get("operands", [])
        if len(ops) == 3 and all(o.get("class") == "literal" for o in ops):
            triple = tuple(int(o["value"]) for o in ops)
            slot["literal_triples"][triple] += 1
            slot["ids"].update(triple)
        else:
            slot["non_literal"] += 1
    out: Dict[str, Any] = {}
    for f, s in by_framing.items():
        out[f] = {"occurrences": s["occurrences"],
                  "non_literal": s["non_literal"],
                  "literal_triples": [{"ids": list(t), "count": c}
                                      for t, c in sorted(s["literal_triples"].items())],
                  "distinct_walldef_ids": sorted(s["ids"])}
    return out


# ---------------------------------------------------------------------------
# Per-family readers (read only)
# ---------------------------------------------------------------------------

def _find(install: Path, fname: str) -> Optional[Path]:
    try:
        return pvg.find_dax(install, fname)
    except pvg.Refusal:
        return None


def geo_counts(install: Path, n: int) -> Dict[str, Any]:
    path = _find(install, f"GEO{n}.DAX")
    if path is None:
        return {"present": False}
    data = path.read_bytes()
    entries, base = pm.parse_dax(data)
    flags: Counter = Counter()
    slots: Counter = Counter()
    ok = cells = max_slots_block = 0
    for e in entries:
        comp = data[base + e.data_offset: base + e.data_offset + e.comp_size]
        try:
            raw = pm.rle_decode(comp, e.raw_size)
            if len(raw) != pm.GEO_BLOCK_RAW:
                flags["not-1026-bytes"] += 1
                continue
            block_cells = pm.decode_gen1_geo(raw)
        except pm.PorMapError as exc:
            flags["decode-failed"] += 1
            continue
        ok += 1
        cells += len(block_cells)
        bc = geo_block_slots(block_cells)
        slots.update(bc)
        max_slots_block = max(max_slots_block, len(bc))
    return {"present": True, "blocks": len(entries), "decoded_gen1_blocks": ok,
            "flagged": dict(sorted(flags.items())), "cells": cells,
            "slot_edge_counts": {str(k): slots[k] for k in sorted(slots)},
            "distinct_slots": sorted(slots), "max_distinct_slots_per_block": max_slots_block}


def walldef_counts(install: Path, n: int) -> Dict[str, Any]:
    path = _find(install, f"WALLDEF{n}.DAX")
    if path is None:
        return {"present": False}
    blocks = pwb.read_walldef_blocks(install, n)
    flags: Counter = Counter()
    records = 0
    ids: set = set()
    for b in blocks:
        if b["flag"]:
            flags[b["flag"]] += 1
            continue
        raw = b["raw"]
        for i in range(0, len(raw), WALLDEF_RECORD):
            rec = raw[i:i + WALLDEF_RECORD]
            records += 1
            ids |= walldef_record_ids(rec)
    return {"present": True, "blocks": len(blocks),
            "rowed_blocks": sum(1 for b in blocks if not b["flag"]),
            "flagged": dict(sorted(flags.items())), "records": records,
            "distinct_nonzero_ids": len(ids),
            "max_nonzero_id": max(ids) if ids else 0}


def bank_counts(install: Path, n: int) -> Dict[str, Any]:
    path = _find(install, f"8X8D{n}.DAX")
    if path is None:
        return {"present": False}
    data = path.read_bytes()
    entries, base = pm.parse_dax(data)
    flags: Counter = Counter()
    ok = tiles = 0
    for e in entries:
        comp = data[base + e.data_offset: base + e.data_offset + e.comp_size]
        try:
            raw = pm.rle_decode(comp, e.raw_size)
        except pm.PorMapError:
            flags["rle-failed"] += 1
            continue
        hdr, reasons = p8.check_block(raw)
        if reasons:
            for reason in reasons:           # every failed check, not only the first
                flags[reason] += 1
            continue
        ok += 1
        tiles += hdr["item_count"]
    return {"present": True, "blocks": len(entries), "ok_blocks": ok,
            "flagged": dict(sorted(flags.items())), "tiles": tiles}


def pieces_counts(install: Path, n: int) -> Dict[str, Any]:
    path = resolve_archive(install, "ECL", n)
    if path is None:
        return {"present": False}
    name = path.name
    rec, occs, _diags = plc.census_archive(path, name)
    incomplete = Counter()
    for blk in rec["blocks"]:
        for framing, w in blk.get("walks", {}).items():
            if not w.get("complete"):
                incomplete[framing] += 1
    return {"present": True, "blocks": len(rec["blocks"]),
            "incomplete_walks": dict(sorted(incomplete.items())),
            "blocks_with_load_pieces": len({o["toc_index"] for o in occs}),
            "by_framing": pieces_triples(occs)}


# ---------------------------------------------------------------------------
# Whole-install summary and output
# ---------------------------------------------------------------------------

def count_install(install: Path) -> Dict[str, Any]:
    if not install.is_dir():
        raise Refusal(REFUSE_INSTALL % install.name)
    per_area = {}
    for n in AREAS:
        per_area[str(n)] = {"geo": geo_counts(install, n),
                            "walldef": walldef_counts(install, n),
                            "8x8d": bank_counts(install, n),
                            "ecl_pieces": pieces_counts(install, n)}
    total_slots: set = set()
    total_walldef_blocks = total_walldef_recs = total_tiles = 0
    all_ids: Dict[str, set] = {}
    for n in AREAS:
        a = per_area[str(n)]
        g, w, b, p = a["geo"], a["walldef"], a["8x8d"], a["ecl_pieces"]
        if g.get("present"):
            total_slots.update(g["distinct_slots"])
        if w.get("present"):
            total_walldef_blocks += w["blocks"]
            total_walldef_recs += w["records"]
        if b.get("present"):
            total_tiles += b["tiles"]
        if p.get("present"):
            for f, d in p["by_framing"].items():
                all_ids.setdefault(f, set()).update(d["distinct_walldef_ids"])
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
            "status": STATUS, "playable": False, "binds_wall_slot": False,
            "record_bytes": WALLDEF_RECORD, "tile_bytes": TILE_BYTES,
            "per_area": per_area,
            "totals": {
                "geo_distinct_wall_slots": sorted(total_slots),
                "walldef_blocks": total_walldef_blocks,
                "walldef_records": total_walldef_recs,
                "bank_tiles": total_tiles,
                "pieces_distinct_ids_by_framing": {f: sorted(v) for f, v in sorted(all_ids.items())},
            }}


def render_text(doc: Dict[str, Any]) -> str:
    lines = ["%s  (%s)" % (doc["schema"], doc["status"]), ""]
    for n, a in doc["per_area"].items():
        g, w, b, p = a["geo"], a["walldef"], a["8x8d"], a["ecl_pieces"]
        lines.append("area %s: GEO blocks %s (decoded %s), WALLDEF blocks %s (records %s), "
                     "8X8D blocks %s (tiles %s), ECL archive %s" % (
                         n, g.get("blocks", "absent"), g.get("decoded_gen1_blocks", "-"),
                         w.get("blocks", "absent"), w.get("records", "-"),
                         b.get("blocks", "absent"), b.get("tiles", "-"),
                         "present" if p.get("present") else "absent"))
    t = doc["totals"]
    lines.append("")
    lines.append("totals: WALLDEF blocks %d, records %d, 8X8D tiles %d" % (
        t["walldef_blocks"], t["walldef_records"], t["bank_tiles"]))
    lines.append("GEO wall slots named by any edge: %s" % t["geo_distinct_wall_slots"])
    for f, ids in t["pieces_distinct_ids_by_framing"].items():
        lines.append("LOAD_PIECES ids (hypothesis, framing %s): %d distinct" % (f, len(ids)))
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Count PoR wall art across areas 1-8 (read only).")
    ap.add_argument("--install", required=True, help="PoR install folder (read only)")
    ap.add_argument("--json", dest="json_out", default=None,
                    help="also write the counts here (not inside the install)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    try:
        doc = count_install(install)
        if args.json_out:
            out = Path(args.json_out).resolve()
            if out == install.resolve() or out.is_relative_to(install.resolve()):
                raise Refusal("--json must not be inside the install folder")
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except (Refusal, pvg.Refusal, pm.PorMapError) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    sys.stdout.write(render_text(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
