#!/usr/bin/env python3
"""Status: HYPOTHESIS, out-of-sample test set. playable: false.

Chooses the cells for an out-of-sample test of the lead in docs/por-ceiling-outcomes.md: "after walking in,
the top row of the view is dark only on plane-2 values 129, 137 and 141". The lead came from shots on
GEO2.DAX/20 only. This tool picks cells on OTHER blocks, with control cells of other plane-2 values on the
same blocks, so the contrast is within-block. The walk itself is run by tools/por_event_probe.py --cells.
This tool walks nothing and claims nothing about what plane 2 does.

Inputs
  --census JSON  the census written by tools/por_plane2_census.py (schema openua.por-plane2-census v1).
                 Every cell's plane-2 value is taken from it.
  --install DIR  the retail install, read only (GEO<n>.DAX in POOLRAD, else the folder). Its blocks are
                 decoded (tools/por_event_cells.decode_block) to read the edges of each cell and to check the
                 census cell by cell. A census that disagrees with the install is refused.

Selection rule (deterministic, no randomness)
  1. GEO2.DAX/20 is never used: it is the block the walked shots came from, so it is not out of sample.
  2. Test cells: census plane-2 value 129, 137 or 141. Control cells: the same block, a NON-ZERO value that
     is not 129, 137 or 141. Zero is not used as a control.
  3. Open approach: a cell qualifies only if some facing, tried in N, E, S, W order, has its approach cell on
     the 16x16 map (target minus the facing vector, as tools/por_event_probe.py Cell.approach) AND the edge
     crossed from the approach cell is OPEN: wall slot 0 and door code 0. Any door code, auto-door (1) and
     gated (2, 3) included, is not used, so the walk is not confounded by a door prompt. This is stricter than
     por_event_cells' passable rule (which takes slot 0 with any door code, or door 1). The first open facing
     is written.
  4. Eligible block: at least one open test cell and at least one open control cell. Eligible blocks are
     ordered by (most distinct open test values first, rank among the eligible blocks of their GEO file, file
     number, block id). The first 7 are used. So blocks that hold more of 129, 137, 141 come first, and the
     tie-break spreads the choice over GEO files rather than one large block. Fewer than 6 eligible blocks is
     a refusal.
  5. Per chosen block: up to 2 test cells and 2 control cells. Each list is taken round-robin over its values
     in ascending order (one cell of each value per round), row-major (y, then x) within a value.
  The total is at most 7 blocks x 4 = 28 cells (the cap is 30).

Outputs (both written together; deterministic, sorted, no timestamps, no absolute paths)
  OUT                          {"cells": [{"block", "x", "y", "facing", "note"}, ...]}, the format of
                               tools/por_event_probe.py --cells. Validated with the probe's own parse_cells.
                               The note reads "test plane2=V ..." or "control plane2=V ...".
  cells-oos-report.json        schema openua.por-ceiling-cells v1: counts per block and per class.
OUT must have an ancestor folder named data and must not be inside the install. Nothing is written into the
install. Exit codes: 0 written; 2 refused (arguments, install, census, selection).

Usage
  python tools/por_ceiling_cells.py --census data/work/por-plane2-census/plane2-census.json \
      --install "G:/Games/Pool of Radiance" [--out data/work/por-ceiling-cells/cells-oos.json]

Caveats: the census counts cells in the GEO data, not party-visible cells. The open-edge test uses the Gen1
compass model of tools/por_map.py, which is not established for Pool of Radiance. Reachability beyond the
one step into the cell is not checked.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_event_cells as pec
import por_event_probe as pe
import por_explore as ex
import por_synth_survey as ss

TOOL = "tools/por_ceiling_cells.py"
SCHEMA = "openua.por-ceiling-cells"
SCHEMA_VERSION = 1
CENSUS_SCHEMA = "openua.por-plane2-census"
CENSUS_SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS, out-of-sample test set. playable: false."
TEST_VALUES = (129, 137, 141)
EXCLUDED_BLOCK = "GEO2.DAX/20"
MAX_CELLS = 30
MIN_BLOCKS = 6
MAX_BLOCKS = 7
PER_ROLE = 2
GRID = 16
DEFAULT_OUT = "data/work/por-ceiling-cells/cells-oos.json"
REPORT_NAME = "cells-oos-report.json"
BLOCK_RE = re.compile(r"^GEO(\d+)\.DAX/(\d+)$")
EXIT_OK, EXIT_REFUSED = 0, 2
CAVEATS = [
	"Counts are cells in the GEO data, not party-visible cells; reachability beyond the one step is not checked.",
	"The open-edge test uses the Gen1 compass model of tools/por_map.py, not established for Pool of Radiance.",
	"Plane 2 is the raw per-cell byte; its meaning is not established. Nothing here is a result.",
]


class Refusal(Exception):
	"""Refused before anything is written (exit 2)."""


def block_key(name: str) -> Tuple[int, int]:
	match = BLOCK_RE.match(name)
	return int(match.group(1)), int(match.group(2))


def load_census(path: Path) -> Dict[str, Any]:
	try:
		doc = json.loads(path.read_bytes().decode("utf-8"))
	except (OSError, UnicodeDecodeError, ValueError) as exc:
		raise Refusal(f"Refusal: cannot read --census as JSON: {exc}") from exc
	if not isinstance(doc, dict) or doc.get("schema") != CENSUS_SCHEMA \
			or doc.get("schema_version") != CENSUS_SCHEMA_VERSION or not isinstance(doc.get("blocks"), list):
		raise Refusal(f"Refusal: --census is not an {CENSUS_SCHEMA} v{CENSUS_SCHEMA_VERSION} file")
	return doc


def census_by_block(doc: Dict[str, Any]) -> Dict[str, Dict[Tuple[int, int], int]]:
	"""{'GEO2.DAX/20': {(x, y): plane2}} for every decoded census block."""
	out: Dict[str, Dict[Tuple[int, int], int]] = {}
	for rec in doc["blocks"]:
		if "error" in rec:
			continue
		name = f"{str(rec['file']).upper()}/{int(rec['block_id'])}"
		if name in out:
			raise Refusal(f"Refusal: census lists {name} twice")
		pos: Dict[Tuple[int, int], int] = {}
		for entry in rec["values"]:
			for x, y in entry["cells"]:
				if (x, y) in pos:
					raise Refusal(f"Refusal: census lists {name} ({x},{y}) twice")
				pos[(x, y)] = int(entry["value"])
		out[name] = pos
	return out


def decode_install(install: Path) -> Dict[str, List[dict]]:
	"""Every 1024-byte GEO block of the install, decoded with por_event_cells.decode_block. Read only."""
	if not install.is_dir():
		raise Refusal("Refusal: --install is not a folder")
	try:
		bodies = ss.geo_bodies(install)
	except (OSError, ex.ExploreRefused) as exc:
		raise Refusal(f"Refusal: cannot read the install: {exc}") from exc
	return {name: pec.decode_block(body) for name, body in bodies.items()}


def check_against_install(census: Dict[str, Dict[Tuple[int, int], int]], decoded: Dict[str, List[dict]]) -> None:
	"""Every census block must be a decoded block of the install, with the same plane-2 value in every cell."""
	for name, pos in census.items():
		if name not in decoded:
			raise Refusal(f"Refusal: census block {name} is not a GEO block of the install")
		if len(pos) != GRID * GRID:
			raise Refusal(f"Refusal: census block {name} lists {len(pos)} cells, expected {GRID * GRID}")
		for i, cell in enumerate(decoded[name]):
			xy = (i % GRID, i // GRID)
			if pos.get(xy) != cell["planes"][2]:
				raise Refusal(f"Refusal: census disagrees with the install at {name} {xy}: "
				              f"census {pos.get(xy)}, install {cell['planes'][2]}")


def open_approach(cells: List[dict], x: int, y: int) -> Optional[Tuple[int, Tuple[int, int]]]:
	"""(facing, approach) for the first facing (N, E, S, W) whose approach cell is on the map and whose
	crossed edge is open (wall slot 0). The approach cell is the probe's (Cell.approach). None if none."""
	for facing in pec.FACING_ORDER:
		found = pec.approach_for(cells, x, y, facing)
		if found is None:
			continue
		ax, ay = found[0], found[1]
		slot, door = cells[ay * GRID + ax]["edges"][pec.FACING_EDGE[facing]]
		if slot != 0 or door != 0:                  # open = no wall and no door code (stricter than passable)
			continue
		probe = pe.Cell(index=1, block=EXCLUDED_BLOCK, x=x, y=y, facing=facing, note=None).approach()
		if probe != (ax, ay):
			raise Refusal(f"Refusal: approach disagrees with tools/por_event_probe at ({x},{y}) facing {facing}")
		return facing, (ax, ay)
	return None


def block_pool(name: str, cells: List[dict]) -> Dict[str, Any]:
	"""The test and control candidates of one block, with the counts the report needs. Pure."""
	tests: Dict[int, List[pec.Candidate]] = defaultdict(list)
	controls: Dict[int, List[pec.Candidate]] = defaultdict(list)
	census = {"test": 0, "control": 0}
	opened = {"test": 0, "control": 0}
	closed = {"test": 0, "control": 0}
	for i, cell in enumerate(cells):
		value = cell["planes"][2]
		if value in TEST_VALUES:
			role = "test"
		elif value:
			role = "control"
		else:
			continue
		census[role] += 1
		x, y = i % GRID, i // GRID
		choice = open_approach(cells, x, y)
		if choice is None:
			closed[role] += 1
			continue
		facing, approach = choice
		cand = pec.Candidate(name, x, y, value, facing, approach, True)
		(tests if role == "test" else controls)[value].append(cand)
		opened[role] += 1
	return {"tests": dict(tests), "controls": dict(controls), "census": census, "open": opened,
	        "closed": closed, "eligible": opened["test"] > 0 and opened["control"] > 0}


def select(pools: Dict[str, Dict[str, Any]]) -> Tuple[List[Tuple[pec.Candidate, str]], List[str]]:
	"""The ordered (candidate, role) list and the chosen block names. Pure: no I/O."""
	eligible = sorted((n for n, p in pools.items() if p["eligible"]), key=block_key)
	if len(eligible) < MIN_BLOCKS:
		raise Refusal(f"Refusal: only {len(eligible)} eligible blocks; {MIN_BLOCKS} are needed")
	rank_in_file: Dict[int, int] = defaultdict(int)
	ranked = []
	for name in eligible:
		file_no, block_id = block_key(name)
		values = len(pools[name]["tests"])          # distinct open test values (more first)
		ranked.append((-values, rank_in_file[file_no], file_no, block_id, name))
		rank_in_file[file_no] += 1
	ranked.sort()
	chosen = [name for _v, _r, _f, _b, name in ranked[:MAX_BLOCKS]]
	picks: List[Tuple[pec.Candidate, str]] = []
	for name in chosen:
		pool = pools[name]
		for cand in pec.round_robin(sorted(pool["tests"]), pool["tests"])[:PER_ROLE]:
			picks.append((cand, "test"))
		for cand in pec.round_robin(sorted(pool["controls"]), pool["controls"])[:PER_ROLE]:
			picks.append((cand, "control"))
	if len(picks) > MAX_CELLS:
		raise Refusal(f"Refusal: {len(picks)} cells exceeds the cap of {MAX_CELLS}")
	return picks, chosen


def cell_record(cand: pec.Candidate, role: str) -> Dict[str, Any]:
	if role == "test":
		note = (f"test plane2={cand.plane2} (dark-top-row lead, out of sample); "
		        "hypothesis, playable:false")
	else:
		note = (f"control plane2={cand.plane2} (other non-zero value, same block); "
		        "hypothesis, playable:false")
	return {"block": cand.block, "x": cand.x, "y": cand.y, "facing": cand.facing, "note": note}


def build_report(pools: Dict[str, Dict[str, Any]], picks: List[Tuple[pec.Candidate, str]],
                 chosen: List[str], census_doc: Dict[str, Any]) -> Dict[str, Any]:
	by_block = []
	for name in sorted(pools, key=block_key):
		p = pools[name]
		mine = [(c, r) for c, r in picks if c.block == name]
		sel_t = [c for c, r in mine if r == "test"]
		sel_c = [c for c, r in mine if r == "control"]
		by_block.append({
			"block": name,
			"eligible": p["eligible"],
			"selected": name in chosen,
			"census_cells": {"test": p["census"]["test"], "control": p["census"]["control"]},
			"open_approach": {"test": p["open"]["test"], "control": p["open"]["control"]},
			"no_open_approach": {"test": p["closed"]["test"], "control": p["closed"]["control"]},
			"selected_cells": {"test": len(sel_t), "control": len(sel_c)},
			"selected_values": {"test": {str(v): sum(1 for c in sel_t if c.plane2 == v)
			                             for v in sorted({c.plane2 for c in sel_t})},
			                    "control": {str(v): sum(1 for c in sel_c if c.plane2 == v)
			                                for v in sorted({c.plane2 for c in sel_c})}},
		})
	by_value = {"test": {str(v): 0 for v in TEST_VALUES}, "control": {}}
	for cand, role in picks:
		key = str(cand.plane2)
		by_value[role][key] = by_value[role].get(key, 0) + 1
	by_value["control"] = dict(sorted(by_value["control"].items(), key=lambda kv: int(kv[0])))
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"hypothesis": True,
		"source": {"census_schema": CENSUS_SCHEMA, "census_schema_version": CENSUS_SCHEMA_VERSION,
		           "census_blocks": len(census_doc["blocks"])},
		"rule": ("test = plane-2 129/137/141; control = other non-zero plane-2 value, same block; "
		         f"open approach required; {EXCLUDED_BLOCK} excluded; <= {MAX_BLOCKS} blocks, "
		         f"<= {PER_ROLE} test and {PER_ROLE} control cells per block; <= {MAX_CELLS} cells"),
		"totals": {"blocks_considered": len(pools), "blocks_eligible": sum(1 for p in pools.values() if p["eligible"]),
		           "blocks_selected": len(chosen), "cells": len(picks),
		           "test_cells": sum(1 for _c, r in picks if r == "test"),
		           "control_cells": sum(1 for _c, r in picks if r == "control"),
		           "excluded_block": EXCLUDED_BLOCK},
		"by_class": by_value,
		"blocks": by_block,
		"caveats": CAVEATS,
	}


def validate_out(out: Path, install: Path) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("Refusal: the output folder must have an ancestor folder named data")
	inst = install.resolve()
	if inst == out.parent or inst in out.parents:
		raise Refusal("Refusal: the output folder is inside the install")
	return out


def run(census_path: Path, install: Path, out: Path) -> Dict[str, Any]:
	out = validate_out(out, install)
	census_doc = load_census(census_path)
	census = census_by_block(census_doc)
	decoded = decode_install(install)
	check_against_install(census, decoded)
	pools = {name: block_pool(name, decoded[name]) for name in census if name != EXCLUDED_BLOCK}
	picks, chosen = select(pools)
	doc = {"cells": [cell_record(c, r) for c, r in picks]}
	raw = (json.dumps(doc, indent=2) + "\n").encode("utf-8")
	try:
		pe.parse_cells(raw, set(decoded))
	except pe.CellRefused as exc:
		raise Refusal(f"Refusal: the cells file fails the probe's own check: {exc}") from exc
	report = build_report(pools, picks, chosen, census_doc)
	out.parent.mkdir(parents=True, exist_ok=True)
	out.write_bytes(raw)
	(out.parent / REPORT_NAME).write_text(json.dumps(report, sort_keys=True, indent=2) + "\n",
	                                      encoding="utf-8", newline="\n")
	return report


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Out-of-sample cells for the plane-2 dark-top-row lead "
	                                         "(hypothesis; playable: false). Walks nothing.")
	ap.add_argument("--census", required=True, metavar="JSON",
	                help="plane-2 census JSON from tools/por_plane2_census.py")
	ap.add_argument("--install", required=True, metavar="INSTALL",
	                help="retail Pool of Radiance folder (read only)")
	ap.add_argument("--out", default=DEFAULT_OUT, metavar="OUT",
	                help="cells file to write (needs an ancestor named data; default: %(default)s)")
	args = ap.parse_args(argv)
	try:
		report = run(Path(args.census), Path(args.install), Path(args.out))
	except Refusal as exc:
		print(str(exc), file=sys.stderr)
		return EXIT_REFUSED
	t = report["totals"]
	print(f"ok: {t['cells']} cells ({t['test_cells']} test, {t['control_cells']} control) "
	      f"on {t['blocks_selected']} blocks; {t['blocks_eligible']} eligible of {t['blocks_considered']}")
	return EXIT_OK


if __name__ == "__main__":
	sys.exit(main())
