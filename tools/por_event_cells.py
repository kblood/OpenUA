#!/usr/bin/env python3
"""Select the next batch of event cells for tools/por_event_probe.py (the M3 text gate).

Status: PLANNING TOOL, observation only. playable: false. Read-only against the install; it starts
nothing and writes only the two files it is asked for.

Purpose: the M3 text gate needs at least 20 distinct on-screen event strings. A previous batch of cells
(--exclude files) produced too few. This tool picks cells likely to show NEW text: cells whose GEO
plane-2 descriptor (the per-cell event/backdrop byte, por_map's `planes[2]`) is non-zero, that are not
already in an --exclude cells file, and that the party can actually enter.

Selection rules, in order:
  1. Candidates are the cells of --block whose plane-2 byte is non-zero (the decoder keeps the raw byte;
     `por_map.decode_gen1_geo`, row-major, y 0 = north).
  2. Exclusion compares (block, x, y) only; facing and note are ignored. Each --exclude file is a cells
     file ({"cells": [...]}). The plane-2 values of the excluded cells are read from the install, so
     "seen" means the decoded byte, not the note text.
  3. Approach rule. The approach cell is the target minus the facing vector (N (0,-1), E (+1,0),
     S (0,+1), W (-1,0)); it must lie on the 16x16 map. The edge crossed is the approach cell's edge in
     the direction of travel (N, E, S or W), and it must be passable by por_map's unconditional rule
     (`_passable_unconditionally`: slot 0 = open, or door 1 = auto-door). A solid wall (door 0) and an
     interaction-gated edge (door 2 or 3) are not passable, so `up` could not enter. A cell with no
     facing that qualifies counts as `no-passable-approach` and is dropped.
     When several facings qualify, an OPEN edge (slot 0) beats an auto-door edge; ties are broken by
     the order N, E, S, W. The chosen facing is the one written to the cells file.
  4. Ordering: plane-2 values NOT seen among the excluded cells come first, then values already seen.
     Within each group the values are taken round-robin in ascending value order (one cell of each
     value, then a second cell of each, and so on), so a short batch spreads over distinct descriptors.
     Within one value, cells are taken in row-major order (y, then x). The output is deterministic.
  5. The first --max-cells (default 60, hard cap 120, the probe's limit) are written.

Outputs (both must be NEW files):
  OUT.json          {"cells": [{"block", "x", "y", "facing", "note"}, ...]}, the format of
                    tools/por_event_probe.py --cells. The note reads `plane2=<decimal> new-value|repeat`.
  OUT.report.md     counts: candidates, excluded, no-passable-approach, eligible, selected, new values
                    versus repeats, and the selected plane-2 values.

OUT must not exist, must sit under a folder named `data` (the cells file is a work product), and must not
be inside the install. Nothing is written into the install.

Usage
  python tools/por_event_cells.py --install "G:/Games/Pool of Radiance/POOLRAD" --block GEO2.DAX/20 \
      --exclude data/work/por-survey/cells-ev1.json [--exclude MORE.json ...] \
      --out data/work/por-text/cells-ev2.json [--max-cells 60]

Exit codes: 0 written; 2 refused (arguments, install, exclude files, output paths); 1 error.
"""

from __future__ import annotations

import argparse
import json
import os
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import por_map as pm
import por_synth_survey as ss

TOOL = "tools/por_event_cells.py"
GRID = 16
DEFAULT_MAX_CELLS = 60
HARD_MAX_CELLS = 120                      # tools/por_event_probe.py MAX_CELLS
NOTE_MAX = 200
GEO_BODY_LENGTH = 1024                    # the probe's block size (no 2-byte size field)
FACING_ORDER = (0, 2, 4, 6)               # N, E, S, W (engine compass codes)
FACING_VECTOR = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}
FACING_EDGE = {0: "N", 2: "E", 4: "S", 6: "W"}
EXIT_OK, EXIT_ERROR, EXIT_REFUSED = 0, 1, 2


class Refusal(Exception):
	"""Refused before anything is written (exit 2): arguments, the install, exclude files, output paths."""


@dataclass(frozen=True)
class Candidate:
	block: str
	x: int
	y: int
	plane2: int
	facing: int
	approach: Tuple[int, int]
	open_edge: bool


def normalise_block(text: object) -> str:
	"""'geo2.dax/20' -> 'GEO2.DAX/20', the name the probe and geo_bodies use."""
	match = ss.GEO_FILE_LABEL.match(text) if isinstance(text, str) else None
	if match is None:
		raise Refusal(f"Refusal: block {text!r} is not DAXNAME/ID (e.g. GEO2.DAX/20)")
	return f"{match.group(1).upper()}/{int(match.group(2))}"


def decode_block(body: bytes) -> List[dict]:
	"""The 256 cell records of one 1024-byte GEO body (row-major, index = y * 16 + x)."""
	return pm.decode_gen1_geo(struct.pack("<H", GEO_BODY_LENGTH) + body)


def approach_for(cells: List[dict], x: int, y: int, facing: int) -> Optional[Tuple[int, int, bool]]:
	"""(ax, ay, open_edge) when `up` can enter (x, y) with this facing from a passable approach edge,
	else None."""
	dx, dy = FACING_VECTOR[facing]
	ax, ay = x - dx, y - dy
	if not (0 <= ax < GRID and 0 <= ay < GRID):
		return None
	slot, door = cells[ay * GRID + ax]["edges"][FACING_EDGE[facing]]
	if not pm._passable_unconditionally(slot, door):
		return None
	return ax, ay, slot == 0


def choose_facing(cells: List[dict], x: int, y: int) -> Optional[Tuple[int, Tuple[int, int], bool]]:
	"""The facing to write for (x, y): an open approach edge beats an auto-door; ties go N, E, S, W."""
	options = []
	for facing in FACING_ORDER:
		found = approach_for(cells, x, y, facing)
		if found is not None:
			options.append((facing, (found[0], found[1]), found[2]))
	for facing, approach, is_open in options:
		if is_open:
			return facing, approach, True
	if options:
		facing, approach, is_open = options[0]
		return facing, approach, is_open
	return None


def read_exclusions(path: Path, known: Set[str]) -> List[Tuple[str, int, int]]:
	"""(block, x, y) of every cell in one cells file. Facing and note are ignored."""
	try:
		doc = json.loads(path.read_bytes().decode("utf-8"))
	except OSError as exc:
		raise Refusal(f"Refusal: cannot read --exclude {path}: {exc}") from exc
	except ValueError as exc:
		raise Refusal(f"Refusal: --exclude {path} is not valid JSON: {exc}") from exc
	if not isinstance(doc, dict) or not isinstance(doc.get("cells"), list):
		raise Refusal(f"Refusal: --exclude {path} must be an object with a 'cells' list")
	out = []
	for number, item in enumerate(doc["cells"]):
		where = f"Refusal: --exclude {path.name} cells[{number}]"
		if not isinstance(item, dict):
			raise Refusal(f"{where} must be an object")
		block = normalise_block(item.get("block"))
		if block not in known:
			raise Refusal(f"{where}: block {block!r} is not a GEO block of the install")
		x, y = item.get("x"), item.get("y")
		for key, value in (("x", x), ("y", y)):
			if not ss.is_int(value) or not 0 <= value < GRID:
				raise Refusal(f"{where}: {key} must be an integer 0..{GRID - 1}, not {value!r}")
		out.append((block, x, y))
	return out


def round_robin(values: Sequence[int], groups: Dict[int, List[Candidate]]) -> List[Candidate]:
	"""One cell of each value in turn, then a second of each, and so on."""
	out: List[Candidate] = []
	rounds = max((len(groups[v]) for v in values), default=0)
	for r in range(rounds):
		for v in values:
			if r < len(groups[v]):
				out.append(groups[v][r])
	return out


def select(cells_by_block: Dict[str, List[dict]], block: str, excluded: Set[Tuple[str, int, int]],
           seen_values: Set[int], max_cells: int) -> Tuple[List[Tuple[Candidate, str]], Dict[str, int]]:
	"""The ordered selection and the counts. Pure: no I/O."""
	target = cells_by_block[block]
	nonzero = [(i % GRID, i // GRID, c["planes"][2]) for i, c in enumerate(target) if c["planes"][2]]
	excluded_here = [(x, y) for x, y, _v in nonzero if (block, x, y) in excluded]
	eligible: List[Candidate] = []
	no_approach = 0
	for x, y, value in nonzero:
		if (block, x, y) in excluded:
			continue
		choice = choose_facing(target, x, y)
		if choice is None:
			no_approach += 1
			continue
		facing, approach, is_open = choice
		eligible.append(Candidate(block, x, y, value, facing, approach, is_open))
	groups: Dict[int, List[Candidate]] = {}
	for cand in eligible:
		groups.setdefault(cand.plane2, []).append(cand)
	new_values = sorted(v for v in groups if v not in seen_values)
	repeat_values = sorted(v for v in groups if v in seen_values)
	ordered = round_robin(new_values, groups) + round_robin(repeat_values, groups)
	chosen = ordered[:max_cells]
	picked = [(c, "new-value" if c.plane2 not in seen_values else "repeat") for c in chosen]
	counts = {
		"candidates": len(nonzero),
		"excluded": len(excluded_here),
		"no_passable_approach": no_approach,
		"eligible": len(eligible),
		"selected": len(picked),
		"selected_new_value": sum(1 for _c, kind in picked if kind == "new-value"),
		"selected_repeat": sum(1 for _c, kind in picked if kind == "repeat"),
		"distinct_selected_values": len({c.plane2 for c, _k in picked}),
		"seen_values": len(seen_values),
		"eligible_new_values": len(new_values),
		"eligible_repeat_values": len(repeat_values),
	}
	return picked, counts


def cells_doc(picked: Iterable[Tuple[Candidate, str]]) -> dict:
	"""The cells file in the format tools/por_event_probe.py accepts."""
	cells = []
	for cand, kind in picked:
		note = f"plane2={cand.plane2} {kind}"
		cells.append({"block": cand.block, "x": cand.x, "y": cand.y, "facing": cand.facing, "note": note[:NOTE_MAX]})
	return {"cells": cells}


def render_report(out_name: str, block: str, counts: Dict[str, int], picked: List[Tuple[Candidate, str]],
                  exclude_names: List[str], exclude_total: int) -> str:
	by_value: Dict[int, List[str]] = {}
	for cand, kind in picked:
		by_value.setdefault(cand.plane2, []).append(kind)
	lines = [
		f"# Event-cell selection: {out_name}",
		"",
		f"Generated by `{TOOL}` (planning tool, observation only, playable: false). Block `{block}`.",
		"",
		f"Exclude files: {', '.join(exclude_names) if exclude_names else 'none'} ({exclude_total} cells listed).",
		"",
		"| measure | count |",
		"| --- | ---: |",
		f"| candidates (non-zero plane-2 cells in the block) | {counts['candidates']} |",
		f"| excluded (listed in an --exclude file) | {counts['excluded']} |",
		f"| no-passable-approach (no facing with an enterable approach edge) | {counts['no_passable_approach']} |",
		f"| eligible | {counts['eligible']} |",
		f"| selected | {counts['selected']} |",
		f"| selected, new-value | {counts['selected_new_value']} |",
		f"| selected, repeat | {counts['selected_repeat']} |",
		f"| distinct plane-2 values among selected | {counts['distinct_selected_values']} |",
		f"| plane-2 values seen among excluded cells | {counts['seen_values']} |",
		f"| eligible values not seen (new) | {counts['eligible_new_values']} |",
		f"| eligible values already seen (repeat) | {counts['eligible_repeat_values']} |",
		"",
		"## Selected plane-2 values",
		"",
		"| value | decimal | hex | selected cells | kind |",
		"| --- | ---: | --- | ---: | --- |",
	]
	for value in sorted(by_value):
		kinds = by_value[value]
		kind = "new-value" if "new-value" in kinds else "repeat"
		lines.append(f"| {value} | {value} | 0x{value:02X} | {len(kinds)} | {kind} |")
	return "\n".join(lines) + "\n"


def check_outputs(out: Path, install: Path) -> Tuple[Path, Path]:
	"""Refuse an existing output, a missing `data` ancestor, or an output inside the install."""
	out = Path(os.path.abspath(out))
	report = out.with_name(out.stem + ".report.md")
	for path in (out, report):
		if os.path.lexists(path):
			raise Refusal(f"Refusal: {path} already exists; choose a new name")
	if not any(parent.name == "data" for parent in out.parents):
		raise Refusal("Refusal: --out must sit under a folder named data (the cells file is a work product)")
	try:
		common = os.path.commonpath([os.path.normcase(str(out)), os.path.normcase(str(install.resolve()))])
	except ValueError:  # different drives: cannot be inside the install
		common = None
	if common == os.path.normcase(str(install.resolve())):
		raise Refusal("Refusal: --out must not be inside the install")
	return out, report


def build(install: Path, block_text: str, exclude_paths: List[Path], max_cells: int):
	if not install.is_dir():
		raise Refusal(f"Refusal: --install {install} is not a folder")
	if not (1 <= max_cells <= HARD_MAX_CELLS):
		raise Refusal(f"Refusal: --max-cells must be 1..{HARD_MAX_CELLS}, not {max_cells}")
	bodies = ss.geo_bodies(install)
	known = set(bodies)
	block = normalise_block(block_text)
	if block not in known:
		raise Refusal(f"Refusal: block {block!r} is not a 1024-byte GEO block of the install")
	cells_by_block: Dict[str, List[dict]] = {}

	def cells_of(name: str) -> List[dict]:
		if name not in cells_by_block:
			cells_by_block[name] = decode_block(bodies[name])
		return cells_by_block[name]

	excluded: Set[Tuple[str, int, int]] = set()
	seen_values: Set[int] = set()
	exclude_total = 0
	for path in exclude_paths:
		for name, x, y in read_exclusions(path, known):
			exclude_total += 1
			excluded.add((name, x, y))
			seen_values.add(cells_of(name)[y * GRID + x]["planes"][2])
	seen_values.discard(0)
	cells_of(block)
	picked, counts = select(cells_by_block, block, excluded, seen_values, max_cells)
	return block, picked, counts, exclude_total


def main(argv: Optional[Sequence[str]] = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	parser.add_argument("--install", type=Path, required=True, help="the Pool of Radiance folder (read-only)")
	parser.add_argument("--block", required=True, help="GEO block, e.g. GEO2.DAX/20")
	parser.add_argument("--exclude", type=Path, action="append", default=[],
						help="a cells file whose cells are left out (repeatable)")
	parser.add_argument("--out", type=Path, required=True, help="new cells JSON under a data folder")
	parser.add_argument("--max-cells", type=int, default=DEFAULT_MAX_CELLS,
						help=f"cells to select, 1..{HARD_MAX_CELLS} (default {DEFAULT_MAX_CELLS})")
	args = parser.parse_args(argv)
	try:
		install = Path(os.path.abspath(args.install))
		out, report = check_outputs(args.out, install)
		exclude_paths = [Path(os.path.abspath(p)) for p in args.exclude]
		block, picked, counts, exclude_total = build(install, args.block, exclude_paths, args.max_cells)
	except Refusal as exc:
		print(str(exc), file=sys.stderr)
		return EXIT_REFUSED
	except (OSError, pm.PorMapError) as exc:
		print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
		return EXIT_ERROR
	out.parent.mkdir(parents=True, exist_ok=True)
	out.write_text(json.dumps(cells_doc(picked), indent=1) + "\n", encoding="utf-8")
	report.write_text(render_report(out.name, block, counts, picked,
									[p.name for p in exclude_paths], exclude_total), encoding="utf-8")
	print(json.dumps({"out": str(out), "report": str(report), "block": block, "counts": counts}, indent=2))
	return EXIT_OK


if __name__ == "__main__":
	sys.exit(main())
