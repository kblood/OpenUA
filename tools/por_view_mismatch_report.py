#!/usr/bin/env python3
"""Status: OBSERVATION-ONLY, classifier and report. Binds no wall slot; playable: false.

Re-renders every view of one survey folder with tools/por_render_view.py and reports every
view that is not an exact match: one classification record per such view (pose, differing
pixels and cells, the renderer's own cell class and last-drawn id and set for each differing
cell, the pixel-diff bounding box, a screen-state label), a side-by-side PNG (original | render
| diff, at most 40), the frequency map of differing cells, and the facing and 4x4-region split
of the exact and the mismatching views. With --cross DIR it also says whether the same pose
rendered exactly in another survey of the same GEO block.

It classifies and reports only. It proposes no rule and applies none. The causes printed are
the renderer's labels (its H1-H4 hypotheses, see tools/por_render_view.py), not established
facts. A recurring differing cell points at a place to look; it does not name the cause.

Screen state. A survey's views are captured only while the exploration menu is on screen
(tools/por_explore.py refuses an abnormal screen), but views.jsonl keeps only the 88x88 view.
Where a window screenshot exists under shots/ (x{XX}y{YY}f{F}.png, the first view of a cell),
its ink mask of the menu rows is compared with the start pose's screenshot with
por_explore.menu_mask / menu_mask_diff. Otherwise the menu state is "not-rechecked". A view
whose differing cells exceed half of the 11x11 grid is labelled non-map-screen? (a hypothesis
from the cell count alone); one whose menu ink mask differs is labelled non-map-screen.

Usage
  python tools/por_view_mismatch_report.py --install DIR --explore DIR --area N \
      --wd-sets A,B,C --out OUTDIR [--spill] [--cross DIR]

OUTDIR must have an ancestor folder named data and must not be inside the survey or the
install folder. Writes OUTDIR/mismatch.json, OUTDIR/mismatch.md and OUTDIR/png/ (at most 40
PNGs). Exit codes: 0 ok; 2 refused.

Output is deterministic: sorted keys, no timestamps, no absolute paths. Stdlib only, plus the
tools named above.

NOT CLAIMED: that any label is the cause of a mismatch. Nothing here is a Pool of Radiance fact.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_explore as pe
import por_map as pm
import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_predict as pp
import por_view_tiles as pvt

SCHEMA = "openua.por-view-mismatch"
SCHEMA_VERSION = 1
TOOL = "tools/por_view_mismatch_report.py"
STATUS = "observation-only"
VIEW = prv.VIEW
CELLS = prv.CELLS
GRID_CELLS = CELLS * CELLS
MAX_PNG = 40
PNG_DIR = "png"
JSON_NAME = "mismatch.json"
MD_NAME = "mismatch.md"
REGION = 4                                  # regions are 4x4 map cells
NON_MAP_HYPOTHESIS = "non-map-screen?"
NON_MAP_MEASURED = "non-map-screen"
SCREENS = ("map", NON_MAP_HYPOTHESIS, NON_MAP_MEASURED)
MENU_STATES = ("match", "differs", "unreadable", "not-rechecked")
CROSS_STATES = ("exact", "mismatch", "pose-absent")
STATEMENT = ("Observation-only classification of the views that do not match the hypothesis renderer "
             "(tools/por_render_view.py). The causes are the renderer's labels (H1-H4), not established "
             "facts; nothing here proposes or applies a rule. Binds no wall slot; playable: false.")
NOTES = [
    "Background (H4) is learned from the same views it is scored on, as tools/por_render_view.py does.",
    "Cause labels are the renderer's: predicted-empty (H1), unresolved-only (H2), underlay-dependent (H3), "
    "drawn-opaque. A label is a hypothesis about the cell, not a verified cause.",
    "Menu state is checked only where a shots/ screenshot exists (one per cell, the first view); "
    "views.jsonl keeps only the 88x88 view.",
    "non-map-screen? is a hypothesis from the differing-cell count alone (more than half of the 121 cells).",
    "The cross-check compares a pose with the same pose in another survey of the same GEO block; "
    "a pose-absent result means that survey did not visit the pose.",
]


class Refusal(prv.Refusal):
	"""A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Options and output location
# ---------------------------------------------------------------------------

def parse_wd_sets(text: str) -> Dict[int, Optional[int]]:
	"""'A,B,C' -> {1: A, 2: B, 3: C}; each a WALLDEF block id or 'none'."""
	parts = [p.strip() for p in text.split(",")]
	if len(parts) != 3:
		raise Refusal(f"--wd-sets takes three values A,B,C (block ids or 'none'), not {text!r}")
	try:
		vals = [pp._wd_set_arg(p) for p in parts]
	except argparse.ArgumentTypeError as exc:
		raise Refusal(str(exc)) from exc
	return {1: vals[0], 2: vals[1], 3: vals[2]}


def check_out(out: Path, survey: Path, install: Path) -> Path:
	"""Refuse an OUTDIR that has no ancestor named data, or that sits inside the survey or the install."""
	resolved = out.resolve()
	if not any(p.name == "data" for p in resolved.parents):
		raise Refusal(f"OUTDIR must have an ancestor folder named data; {out.name!r} does not")
	if prv._is_within(out, survey):
		raise Refusal("refusing to write inside the survey folder")
	if prv._is_within(out, install):
		raise Refusal("refusing to write inside the install folder")
	return resolved


# ---------------------------------------------------------------------------
# Screen state (the menu ink mask of por_explore, where a screenshot exists)
# ---------------------------------------------------------------------------

def shot_name(x: int, y: int, facing: int) -> str:
	return f"x{x:02d}y{y:02d}f{facing}.png"


def _ega_menu_mask(path: Path) -> bytes:
	_, _, rows = pvt.read_png(path)
	return pe.menu_mask(pvt.to_ega_frame(rows))


def menu_reference(survey: Path) -> Optional[bytes]:
	"""The menu ink mask of the start pose's screenshot, or None when it is not available."""
	try:
		start = json.loads((survey / "explore.json").read_text(encoding="utf-8"))["start"]
		path = survey / "shots" / shot_name(start["x"], start["y"], start["facing"])
	except (OSError, ValueError, KeyError, TypeError):
		return None
	if not path.is_file():
		return None
	try:
		return _ega_menu_mask(path)
	except (pvt.PorViewError, OSError, ValueError, zlib.error, struct.error):
		return None


def menu_state(survey: Path, ref: Optional[bytes], v: Dict[str, Any]) -> str:
	"""match / differs / unreadable / not-rechecked for the view's own screenshot, if it has one."""
	if ref is None:
		return "not-rechecked"
	path = survey / "shots" / shot_name(v["x"], v["y"], v["facing"])
	if not path.is_file():
		return "not-rechecked"
	try:
		mask = _ega_menu_mask(path)
	except (pvt.PorViewError, OSError, ValueError, zlib.error, struct.error):
		return "unreadable"
	return "match" if pe.menu_mask_diff(ref, mask) <= pe.MENU_MASK_TOLERANCE else "differs"


# ---------------------------------------------------------------------------
# Cross-check: the same pose in another survey of the same GEO block
# ---------------------------------------------------------------------------

def cross_poses(cross: Path, install: Path, area: int, wd_sets, spill: bool
                ) -> Tuple[str, str, Dict[Tuple[int, int, int], bool]]:
	"""(survey name, GEO block, {(x, y, facing): exact}). A pose visited twice is exact only if both are."""
	inp = prv.load_inputs(cross, install, area, wd_sets, spill)
	table = [r["pixels"] for r in prv.learn_background(inp["views"], inp["geo"], inp["tables"])]
	poses: Dict[Tuple[int, int, int], bool] = {}
	for v in inp["views"]:
		frame, cells = prv.render_view_detail(inp["geo"], v["x"], v["y"], v["facing"],
		                                      inp["tables"], inp["banks"], table)
		key = (v["x"], v["y"], v["facing"])
		poses[key] = poses.get(key, True) and prv.compare_frame(frame, cells, v["raw"])["exact"]
	return cross.name, inp["block"], poses


# ---------------------------------------------------------------------------
# Per-view analysis
# ---------------------------------------------------------------------------

def diff_bbox(frame: List[List[int]], raw: bytes) -> Optional[List[int]]:
	"""[x0, y0, x1, y1] over the differing pixels of the 88x88 view, or None when there are none."""
	xs: List[int] = []
	ys: List[int] = []
	for y in range(VIEW):
		row = frame[y]
		for x in range(VIEW):
			if row[x] != raw[y * VIEW + x]:
				xs.append(x)
				ys.append(y)
	if not xs:
		return None
	return [min(xs), min(ys), max(xs), max(ys)]


def region_key(x: int, y: int) -> str:
	rx, ry = (x // REGION) * REGION, (y // REGION) * REGION
	return f"x{rx}-{rx + REGION - 1} y{ry}-{ry + REGION - 1}"


def facing_key(facing: int) -> str:
	return pe.FACING_NAMES.get(facing, str(facing))


def _tally(table: Dict[str, Dict[str, int]], key: str, exact: bool) -> None:
	row = table.setdefault(key, {"exact": 0, "mismatch": 0})
	row["exact" if exact else "mismatch"] += 1


def _cell_key(cell: Sequence[int]) -> str:
	return f"{cell[0]},{cell[1]}"


def run(explore: Path, install: Path, area: int, wd_sets, spill: bool = False,
        cross: Optional[Path] = None, max_png: int = MAX_PNG
        ) -> Tuple[Dict[str, Any], Dict[str, Tuple[List[List[int]], bytes]]]:
	"""Render and classify every view of one survey. Returns (report, {png name: (frame, raw)}).

	Writes nothing. The PNG frames are returned for the first max_png mismatching views (by seq)."""
	inp = prv.load_inputs(explore, install, area, wd_sets, spill)
	views = sorted(inp["views"], key=lambda v: v["seq"])
	geo, tables, banks = inp["geo"], inp["tables"], inp["banks"]
	table = [r["pixels"] for r in prv.learn_background(views, geo, tables)]

	cross_name: Optional[str] = None
	cross_seen: Dict[Tuple[int, int, int], bool] = {}
	if cross is not None:
		cross_name, cross_block, cross_seen = cross_poses(cross, install, area, wd_sets, spill)
		if cross_block != inp["block"]:
			raise Refusal(f"cross survey is on block {cross_block!r}, not {inp['block']!r}")
	ref = menu_reference(explore)

	records: List[Dict[str, Any]] = []
	frames: Dict[str, Tuple[List[List[int]], bytes]] = {}
	facing: Dict[str, Dict[str, int]] = {}
	region: Dict[str, Dict[str, int]] = {}
	classes: Counter = Counter()
	cause_cells: Counter = Counter()
	cause_views: Counter = Counter()
	freq_views: Counter = Counter()
	freq_cells: Counter = Counter()
	screens: Counter = Counter()
	menus: Counter = Counter()
	cross_counts: Counter = Counter()
	exact = 0
	cells_total = 0
	pixels_total = 0

	for v in views:
		frame, cells = prv.render_view_detail(geo, v["x"], v["y"], v["facing"], tables, banks, table)
		cmp = prv.compare_frame(frame, cells, v["raw"])
		_tally(facing, facing_key(v["facing"]), cmp["exact"])
		_tally(region, region_key(v["x"], v["y"]), cmp["exact"])
		if cross is not None:
			pose = (v["x"], v["y"], v["facing"])
			cross_state = "pose-absent" if pose not in cross_seen else ("exact" if cross_seen[pose] else "mismatch")
		if cmp["exact"]:
			exact += 1
			continue

		mism = cmp["mismatch"]
		n_cells = len(mism)
		n_pixels = sum(m["pixels"] for m in mism)
		cells_total += n_cells
		pixels_total += n_pixels
		menu = menu_state(explore, ref, v)
		menus[menu] += 1
		if menu == "differs":
			screen = NON_MAP_MEASURED
		elif 2 * n_cells > GRID_CELLS:
			screen = NON_MAP_HYPOTHESIS
		else:
			screen = "map"
		screens[screen] += 1
		if cross is not None:
			cross_counts[cross_state] += 1

		detail = []
		view_causes: Counter = Counter()
		view_classes: Counter = Counter()
		for m in mism:
			label = prv._cause_label(m)
			detail.append({"cell": m["cell"], "class": m["class"], "cause": label, "pixels": m["pixels"],
			               "key_pixels": m["key_pixels"], "opaque_pixels": m["opaque_pixels"],
			               "id": m["id"], "set": m["set"]})
			classes[m["class"]] += 1
			cause_cells[label] += 1
			view_causes[label] += 1
			view_classes[m["class"]] += 1
			freq_cells[_cell_key(m["cell"])] += 1
			freq_views[_cell_key(m["cell"])] += 1
		for label in view_causes:
			cause_views[label] += 1

		seq = v["seq"]
		png = None
		if len(frames) < max_png:
			png = f"seq{seq:03d}-x{v['x']:02d}y{v['y']:02d}f{v['facing']}.png"
			frames[png] = (frame, v["raw"])
		rec: Dict[str, Any] = {
			"seq": seq, "x": v["x"], "y": v["y"], "facing": v["facing"], "facing_name": facing_key(v["facing"]),
			"region": region_key(v["x"], v["y"]), "pixels": n_pixels, "cells": n_cells,
			"bbox": diff_bbox(frame, v["raw"]), "screen": screen, "menu": menu,
			"classes": dict(sorted(view_classes.items())), "causes": dict(sorted(view_causes.items())),
			"cell_detail": detail, "png": png,
		}
		if cross is not None:
			rec["cross"] = cross_state
		records.append(rec)

	n = len(views)
	mismatch_views = len(records)
	poses = [{"seq": r["seq"], "x": r["x"], "y": r["y"], "facing": r["facing"]} for r in records]
	causes = [{"cause": k, "cells": cause_cells[k], "views": cause_views[k]}
	          for k in sorted(cause_cells, key=lambda k: (-cause_cells[k], k))]
	frequency = [{"cell": [int(k.split(",")[0]), int(k.split(",")[1])], "views": freq_views[k]}
	             for k in sorted(freq_views, key=lambda k: (-freq_views[k], int(k.split(",")[1]), int(k.split(",")[0])))]
	grid = [[freq_views.get(f"{cx},{cy}", 0) for cx in range(CELLS)] for cy in range(CELLS)]

	rep: Dict[str, Any] = {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"observation_only": True,
		"playable": False,
		"hypothesis": True,
		"statement": STATEMENT,
		"survey": explore.name,
		"cross": cross_name,
		"inputs": {
			"area": area,
			"geo_block": inp["block"],
			"geo_body_sha256": inp["geo_body_sha256"],
			"explore_status": inp["status"],
			"wd_sets": {str(s): wd_sets[s] for s in (1, 2, 3)},
			"spill": spill,
			"background": "learned",
			"offmap": prv.OFFMAP,
			"piece9_start": prv.PIECE9,
			"menu_reference": "start-shot" if ref is not None else "none",
		},
		"totals": {"views": n, "exact_views": exact, "mismatch_views": mismatch_views,
		           "mismatch_cells": cells_total, "differing_pixels": pixels_total,
		           "grid_cells": GRID_CELLS, "png_written": len(frames)},
		"classes": {k: classes.get(k, 0) for k in prv.CLASSES},
		"screens": {k: screens.get(k, 0) for k in SCREENS},
		"menu_checks": {k: menus.get(k, 0) for k in MENU_STATES},
		"cross_checks": ({k: cross_counts.get(k, 0) for k in CROSS_STATES} if cross is not None else None),
		"causes": causes,
		"cell_frequency": frequency,
		"cell_frequency_grid": grid,
		"poses": poses,
		"facing": {k: facing[k] for k in sorted(facing)},
		"regions": {k: region[k] for k in sorted(region)},
		"records": records,
		"notes": list(NOTES),
	}
	return rep, frames


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def _pct(part: int, whole: int) -> str:
	return "n/a" if not whole else f"{100.0 * part / whole:.2f}%"


def _cell_text(cell: Sequence[int]) -> str:
	return f"({cell[0]},{cell[1]})"


def render_markdown(rep: Dict[str, Any]) -> str:
	inp, t = rep["inputs"], rep["totals"]
	wd = ", ".join(f"set {s} = {'none' if inp['wd_sets'][s] is None else inp['wd_sets'][s]}" for s in ("1", "2", "3"))
	lines = [
		"# Pool of Radiance view: mismatch report (observation-only)",
		"",
		f"Status: {rep['status']}. playable: false, observation_only: true, hypothesis: true.",
		"",
		rep["statement"],
		"",
		f"Survey {rep['survey']}: {t['views']} views on {inp['geo_block']} (area {inp['area']}). "
		f"WALLDEF: {wd}. Spill: {'on (hypothesis)' if inp['spill'] else 'off'}. "
		f"Background: learned from these views (H4). Menu reference: {inp['menu_reference']}. "
		f"Explore status: {inp['explore_status']}."
		+ (f" Cross-check survey: {rep['cross']}." if rep["cross"] else ""),
		"",
		"## Score",
		"",
		"| measure | count | share of views |",
		"|---|---:|---:|",
		f"| exact views | {t['exact_views']} | {_pct(t['exact_views'], t['views'])} |",
		f"| mismatching views | {t['mismatch_views']} | {_pct(t['mismatch_views'], t['views'])} |",
		f"| mismatching cells | {t['mismatch_cells']} | of {GRID_CELLS} per view |",
		f"| differing pixels | {t['differing_pixels']} | |",
		"",
		"## Cells by class (renderer labels)",
		"",
		"| class | cells |",
		"|---|---:|",
	]
	lines += [f"| {k} | {rep['classes'][k]} |" for k in prv.CLASSES]
	lines += ["", "## Screen state", "", "| state | views |", "|---|---:|"]
	lines += [f"| {k} | {rep['screens'][k]} |" for k in SCREENS]
	lines += ["", "| menu check | views |", "|---|---:|"]
	lines += [f"| {k} | {rep['menu_checks'][k]} |" for k in MENU_STATES]
	if rep["cross_checks"] is not None:
		lines += ["", f"Cross-check against {rep['cross']} (mismatching views only):", "",
		          "| cross state | views |", "|---|---:|"]
		lines += [f"| {k} | {rep['cross_checks'][k]} |" for k in CROSS_STATES]
	lines += ["", "## Causes (renderer label, last-drawn id and set)", "",
	          "| cause | differing cells | views |", "|---|---:|---:|"]
	lines += [f"| {c['cause']} | {c['cells']} | {c['views']} |" for c in rep["causes"]] or ["| none | 0 | 0 |"]
	lines += ["", "## Mismatching views", "",
	          "| seq | x | y | facing | pixels | cells | bbox x0,y0-x1,y1 | screen | menu | cross | png | classes |",
	          "|---:|---:|---:|---|---:|---:|---|---|---|---|---|---|"]
	for r in rec_rows(rep):
		lines.append(r)
	lines += ["", "## Frequency of differing cells (cx,cy): views in which the cell differs", "",
	          "| cx,cy | views |", "|---|---:|"]
	lines += [f"| {_cell_text(f['cell'])} | {f['views']} |" for f in rep["cell_frequency"]] or ["| none | 0 |"]
	lines += ["", "Grid (row = cy, column = cx), views in which each cell differs:", "", "```"]
	lines += [" ".join(f"{n:3d}" for n in row) for row in rep["cell_frequency_grid"]]
	lines += ["```", "", "## Facing and region: exact vs mismatching views", "",
	          "| facing | exact | mismatching |", "|---|---:|---:|"]
	lines += [f"| {k} | {v['exact']} | {v['mismatch']} |" for k, v in rep["facing"].items()]
	lines += ["", "| region (4x4 map cells) | exact | mismatching |", "|---|---:|---:|"]
	lines += [f"| {k} | {v['exact']} | {v['mismatch']} |" for k, v in rep["regions"].items()]
	lines += ["", "## Notes", ""] + [f"- {x}" for x in rep["notes"]] + ["", rep["statement"], ""]
	return "\n".join(lines)


def rec_rows(rep: Dict[str, Any]) -> List[str]:
	rows = []
	for r in rep["records"]:
		bbox = "-" if r["bbox"] is None else f"{r['bbox'][0]},{r['bbox'][1]}-{r['bbox'][2]},{r['bbox'][3]}"
		classes = ", ".join(f"{k} {n}" for k, n in r["classes"].items()) or "none"
		rows.append(f"| {r['seq']} | {r['x']} | {r['y']} | {facing_key(r['facing'])} | {r['pixels']} | "
		            f"{r['cells']} | {bbox} | {r['screen']} | {r['menu']} | {r.get('cross', '-')} | "
		            f"{r['png'] or '-'} | {classes} |")
	return rows


def write_outputs(rep: Dict[str, Any], frames: Dict[str, Tuple[List[List[int]], bytes]], out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / JSON_NAME).write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
	(out / MD_NAME).write_text(render_markdown(rep) + "\n", encoding="utf-8", newline="\n")
	png_dir = out / PNG_DIR
	if png_dir.is_dir():
		for old in png_dir.glob("*.png"):
			old.unlink()
	if frames:
		png_dir.mkdir(exist_ok=True)
	for name in sorted(frames):
		frame, raw = frames[name]
		(png_dir / name).write_bytes(prv.side_by_side_png(raw, frame))


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
	ap.add_argument("--explore", type=Path, required=True,
	                help="survey folder with views.jsonl and explore.json; read-only")
	ap.add_argument("--area", type=int, required=True, help="game area digit for WALLDEF{n}/8X8D{n}")
	ap.add_argument("--wd-sets", required=True,
	                help="WALLDEF block ids for symbol sets 1,2,3 as A,B,C ('none' for an empty set)")
	ap.add_argument("--out", type=Path, required=True,
	                help="output folder; must have an ancestor folder named data")
	ap.add_argument("--spill", action="store_true",
	                help="HYPOTHESIS (as tools/por_render_view.py): a k-record WALLDEF block fills sets s..s+k-1")
	ap.add_argument("--cross", type=Path, default=None,
	                help="another survey of the same GEO block, for the same-pose check; read-only")
	args = ap.parse_args(argv)
	try:
		wd_sets = parse_wd_sets(args.wd_sets)
		out = check_out(args.out, args.explore, args.install)
		rep, frames = run(args.explore, args.install, args.area, wd_sets, args.spill, args.cross)
		write_outputs(rep, frames, out)
	except (pvg.Refusal, OSError, pvt.PorViewError, pm.PorMapError, ValueError) as exc:
		print(f"por_view_mismatch_report: refused: {exc}", file=sys.stderr)
		return 2
	t = rep["totals"]
	print(f"por_view_mismatch_report: {rep['survey']} {t['views']} views; exact {t['exact_views']}; "
	      f"mismatching {t['mismatch_views']}; observation only, binds no wall slot, playable: false")
	print(f"por_view_mismatch_report: wrote {JSON_NAME} and {MD_NAME}"
	      + (f", {t['png_written']} PNG(s) in {PNG_DIR}/" if t["png_written"] else ""))
	return 0


if __name__ == "__main__":
	sys.exit(main())
