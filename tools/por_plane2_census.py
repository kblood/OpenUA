#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. playable: false.

Plane-2 census of every GEO block in a retail Pool of Radiance install. For each GEO<n>.DAX
(in the install's POOLRAD subfolder, else the install folder) and each block in it, the block is
RLE-decoded and split into its 256 cells with tools/por_map.py (decode_gen1_geo). The cells are
grouped by their raw plane-2 byte, and every group is listed as (x, y), y 0 = north.

Question it serves: the "dark top row" lead in docs/por-ceiling-outcomes.md rests on plane-2
values 129, 137 and 141, chosen from in-sample shots. This census lists which GEO blocks hold
cells on those values, and how many, so that an out-of-sample walk can pick cells from it. It
does not test the lead, and it does not say what plane 2 does.

What it does
  * Reads the install (read only). Lists GEO<n>.DAX files, sorted by n. Parses each DAX with
    por_map.parse_dax and decodes each block with por_map.rle_decode and decode_gen1_geo. A block
    that does not decode (wrong size, bad RLE, bad TOC) is recorded with its error and skipped; it
    does not stop the census.
  * Per block: the cells, and for each distinct plane-2 value its count and (x, y) list.
  * Highlights plane-2 values 129, 137 and 141 (the values of the lead): the blocks that hold them
    and the number of cells on each.

What it does NOT claim
  * Hypothesis only. A block that holds a highlighted value is a candidate for the out-of-sample
    walk, nothing more. No cell is walked, no rule is proven, and the plane-2 meaning is unknown.
  * Counts are cells in the GEO data, not party-visible cells. Reachability is not checked.

Output: OUT/plane2-census.json (schema openua.por-plane2-census v1) and OUT/plane2-census.md.
OUT must have an ancestor folder named data and must not be inside the install. It is created if
missing. Output is deterministic: sorted keys, no timestamps, no absolute paths.
Exit codes: 0 ok; 2 refused. Stdlib only, plus tools/por_map.py.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import por_map as pm

SCHEMA = "openua.por-plane2-census"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS, observation-only. playable: false."
TOOL = "tools/por_plane2_census.py"
HIGHLIGHT = (129, 137, 141)
GEO_NAME_RE = re.compile(r"^GEO(\d+)\.DAX$", re.IGNORECASE)
JSON_NAME = "plane2-census.json"
MD_NAME = "plane2-census.md"
DEFAULT_OUT = "data/work/por-plane2-census"
EXIT_OK, EXIT_REFUSED = 0, 2


class Refusal(Exception):
	"""Refused before anything is written (exit 2): the install or the output folder."""


def find_geo_files(install: Path) -> List[Path]:
	"""The GEO<n>.DAX files, from POOLRAD if present (else the install folder), sorted by n."""
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	found: Dict[str, Path] = {}
	for folder in (install / "POOLRAD", install):
		if not folder.is_dir():
			continue
		for entry in sorted(folder.iterdir()):
			if entry.is_file() and GEO_NAME_RE.match(entry.name) and entry.name.upper() not in found:
				found[entry.name.upper()] = entry
	if not found:
		raise Refusal("no GEO<n>.DAX file in the install folder or its POOLRAD subfolder")
	return sorted(found.values(), key=lambda p: int(GEO_NAME_RE.match(p.name).group(1)))


def census_file(path: Path) -> Dict[str, Any]:
	"""Decode every block of one GEO DAX. A bad block is recorded with its error, not raised."""
	name = path.name.upper()
	data = path.read_bytes()
	try:
		entries, base = pm.parse_dax(data)
	except pm.PorMapError as exc:
		return {"file": name, "error": str(exc), "blocks": []}
	blocks: List[Dict[str, Any]] = []
	for e in entries:
		rec: Dict[str, Any] = {"file": name, "block_id": e.block_id, "toc_index": e.index}
		start = base + e.data_offset
		try:
			raw = pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
			cells = pm.decode_gen1_geo(raw)
		except pm.PorMapError as exc:
			rec["error"] = str(exc)
			blocks.append(rec)
			continue
		by_value: Dict[int, List[List[int]]] = defaultdict(list)
		for c in cells:
			by_value[c["planes"][2]].append([c["x"], c["y"]])
		rec["cells"] = len(cells)
		rec["values"] = [{"value": v, "count": len(by_value[v]), "highlight": v in HIGHLIGHT,
		                  "cells": by_value[v]} for v in sorted(by_value)]
		blocks.append(rec)
	return {"file": name, "error": None, "blocks": blocks}


def build_report(files: List[Dict[str, Any]]) -> Dict[str, Any]:
	blocks = [b for f in files for b in f["blocks"]]
	decoded = [b for b in blocks if "error" not in b]
	highlights: Dict[str, Any] = {}
	for v in HIGHLIGHT:
		hits = []
		for b in decoded:
			for val in b["values"]:
				if val["value"] == v:
					hits.append({"file": b["file"], "block_id": b["block_id"], "count": val["count"]})
		highlights[str(v)] = {"blocks": hits, "block_count": len(hits),
		                      "cells": sum(h["count"] for h in hits)}
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"hypothesis": True,
		"highlight_values": list(HIGHLIGHT),
		"totals": {"files": len(files), "blocks": len(blocks), "decoded_blocks": len(decoded),
		           "undecodable_blocks": len(blocks) - len(decoded),
		           "cells": sum(b["cells"] for b in decoded)},
		"highlights": highlights,
		"files": [{"file": f["file"], "error": f["error"]} for f in files],
		"blocks": blocks,
	}


def _cells_text(cells: List[List[int]]) -> str:
	return " ".join(f"({x},{y})" for x, y in cells)


def render_markdown(rep: Dict[str, Any]) -> str:
	t = rep["totals"]
	L = ["# Pool of Radiance plane-2 census (GEO blocks)", "",
	     f"Status: {STATUS} Tool: `{TOOL}`. Schema {SCHEMA} v{SCHEMA_VERSION}.", "",
	     "Plane 2 is the per-cell descriptor that `tools/por_map.py` keeps raw (\"event/backdrop "
	     "byte\"). Its meaning is not established. This census counts and lists cells by that byte. "
	     "It claims no rule, and no cell was walked.", "",
	     f"Totals: {t['files']} GEO files, {t['blocks']} blocks, {t['decoded_blocks']} decoded, "
	     f"{t['undecodable_blocks']} undecodable, {t['cells']} cells.", "",
	     "## Highlighted values (the 'dark top row' lead)", "",
	     "| plane-2 value | blocks holding it | cells | blocks (file/block: cells) |",
	     "| --- | --- | --- | --- |"]
	for v in rep["highlight_values"]:
		h = rep["highlights"][str(v)]
		where = ", ".join(f"{b['file']}/{b['block_id']}: {b['count']}" for b in h["blocks"]) or "none"
		L.append(f"| {v} | {h['block_count']} | {h['cells']} | {where} |")
	L += ["", "These blocks are candidates for an out-of-sample walk (see "
	      "`docs/por-ceiling-outcomes.md`). They are not a result.", "",
	      "## Blocks", "", "| file | block | cells | distinct values | highlighted |",
	      "| --- | --- | --- | --- | --- |"]
	for b in rep["blocks"]:
		if "error" in b:
			L.append(f"| {b['file']} | {b['block_id']} | undecodable | - | {b['error']} |")
			continue
		hl = [str(v["value"]) for v in b["values"] if v["highlight"]]
		L.append(f"| {b['file']} | {b['block_id']} | {b['cells']} | {len(b['values'])} | "
		         f"{', '.join(hl) or '-'} |")
	L += ["", "## Cells by plane-2 value", "",
	      "(x, y), y 0 = north. `*` marks a highlighted value.", ""]
	for b in rep["blocks"]:
		if "error" in b:
			continue
		L += [f"### {b['file']} / block {b['block_id']}", "",
		      "| plane-2 value | count | cells (x,y) |", "| --- | --- | --- |"]
		for v in b["values"]:
			mark = "*" if v["highlight"] else ""
			L.append(f"| {v['value']}{mark} | {v['count']} | {_cells_text(v['cells'])} |")
		L.append("")
	return "\n".join(L)


def validate_out(out: Path, install: Path) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("the output folder must have an ancestor folder named data")
	inst = install.resolve()
	if inst == out or inst in out.parents:
		raise Refusal("the output folder is inside the install")
	return out


def run_census(install: Path, out: Path) -> Dict[str, Any]:
	out = validate_out(out, install)
	files = [census_file(p) for p in find_geo_files(install)]
	rep = build_report(files)
	out.mkdir(parents=True, exist_ok=True)
	(out / JSON_NAME).write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n",
	                             encoding="utf-8", newline="\n")
	(out / MD_NAME).write_text(render_markdown(rep), encoding="utf-8", newline="\n")
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Plane-2 census of the GEO blocks in a retail Pool of "
	                                         "Radiance install (hypothesis; playable: false).")
	ap.add_argument("--install", required=True, metavar="INSTALL",
	                help="retail Pool of Radiance folder (read only)")
	ap.add_argument("--out", default=DEFAULT_OUT, metavar="OUT",
	                help="output folder (needs an ancestor named data; default: %(default)s)")
	args = ap.parse_args(argv)
	try:
		rep = run_census(Path(args.install), Path(args.out))
	except Refusal as exc:
		print(f"refused: {exc}", file=sys.stderr)
		return EXIT_REFUSED
	t = rep["totals"]
	h = rep["highlights"]
	print(f"ok: {t['files']} files, {t['blocks']} blocks ({t['undecodable_blocks']} undecodable), "
	      f"{t['cells']} cells; highlight blocks 129:{h['129']['block_count']} "
	      f"137:{h['137']['block_count']} 141:{h['141']['block_count']}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
