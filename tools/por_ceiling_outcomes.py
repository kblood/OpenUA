#!/usr/bin/env python3
"""Status: HYPOTHESIS. playable: false. Observation-derived; binds no wall slot.

Tabulates the outcome of the ceiling colour after walking into a cell (from the existing
ceiling-walked report, tools/por_ceiling_walked.py) against attributes of that cell: its GEO
plane-2 descriptor, the facing, the GEO block, and whether the cell has a wall or door in front.

Question (T2.8): what distinguishes the shots whose top row turns dark (EGA 8) after the walk
from the shots that turn white or stay cyan?

What it does
  * Reads the ceiling-walked report JSON (schema openua.por-ceiling-walked). Each cell record
    carries the BEFORE and AFTER labels, plane-2, facing, block and target (x, y).
  * Gives every record one outcome class, from the AFTER shot (BEFORE is checked separately):
      cyan-to-white   after: top row white (EGA 15)
      stays-cyan      after: top row cyan (EGA 11)
      dark-top-row    after: top row flat-ish EGA 8
      other-colour    after: top row another EGA colour (not 8, 11 or 15)
      unmeasurable    after: not-a-map-view, view-covered, row0-mixed, undecodable or no-shot
  * Reads the target cell's GEO walls from the install (read only): for the record's facing
    the wall slot and door flag of the edge in front (N=0, E=2, S=4, W=6), plus the number of
    walled edges of the cell. The install folder is found through the run's events.json
    (the install path is never written to the output; only its folder name is).
  * Tabulates each attribute value against the five classes, gives the share of dark-top-row
    shots per value, and a one-sided hypergeometric (Fisher) p-value for "this value has at
    least this many dark shots", over the measurable shots. With many values and few dark
    shots these p-values are descriptive, not corrected for multiple comparisons.

What it does NOT establish
  * No cause of the colour is asserted. The attributes are only tested for association.
  * Cells are not independent: the same cell can appear in more than one run or record, so
    counts are per shot; distinct-cell counts are reported next to them.
  * The GEO wall reading uses the Gen1 edge model of tools/por_map.py (N/E/S/W nibbles), which
    the repo itself marks as not established as Pool of Radiance compass semantics.
  * The direction of "in front" assumes the party faces the way the record's facing says, from
    the target cell.

Output: OUT/por-ceiling-outcomes.json (schema openua.por-ceiling-outcomes v1) and
OUT/por-ceiling-outcomes.md. OUT must have an ancestor folder named data. Output is
deterministic: sorted keys, no timestamps, no absolute paths. Exit codes: 0 ok; 2 refused.
Stdlib only, plus tools/por_map.py and tools/por_view_geo_correlate.py for the GEO read.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

import por_map as pm
import por_view_geo_correlate as pvg

SCHEMA = "openua.por-ceiling-outcomes"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
TOOL = "tools/por_ceiling_outcomes.py"
INPUT_SCHEMA = "openua.por-ceiling-walked"
EVENTS_SCHEMA = "openua.por-event-probe"
JSON_NAME = "por-ceiling-outcomes.json"
MD_NAME = "por-ceiling-outcomes.md"
DEFAULT_REPORT = "data/work/por-ceiling-walked/ceiling-walked.json"
DEFAULT_RUNS_ROOT = "data/work/por-text"
CYAN = 11
WHITE = 15
DARK = 8
FACING_DIR = {0: "N", 2: "E", 4: "S", 6: "W"}
CLASSES = ("cyan-to-white", "stays-cyan", "dark-top-row", "other-colour", "unmeasurable")
NOT_MEASURABLE = ("view-covered", "not-a-map-view", "row0-mixed", "undecodable", "no-shot")
NOTES = [
    "HYPOTHESIS. playable: false. Binds no wall slot and asserts no cause of the ceiling colour.",
    "Outcome classes come from the AFTER shot of each walked cell; BEFORE is at the approach cell.",
    "Attributes are tested for association only. Counts are per shot; distinct cells are shown too.",
    "Wall and door in front use the Gen1 edge model of tools/por_map.py (not established compass semantics).",
    "p-values are one-sided hypergeometric, uncorrected for the number of values tested.",
]


class Refusal(Exception):
	"""A named refusal: the report, a run, the install, the output or an argument."""


# ---------------------------------------------------------------------------
# Outcome class
# ---------------------------------------------------------------------------

def outcome_class(cell: Dict[str, Any]) -> str:
	"""One of CLASSES, from the AFTER shot of a walked cell."""
	after = cell.get("after") or {}
	if not after.get("file") or not after.get("measurable"):
		return "unmeasurable"
	label = after.get("label")
	if label == "white":
		return "cyan-to-white"
	if label == "cyan":
		return "stays-cyan"
	colour = after.get("label_colour")
	if label == "row0-colour" and colour == DARK:
		return "dark-top-row"
	return "other-colour"


# ---------------------------------------------------------------------------
# GEO walls in front
# ---------------------------------------------------------------------------

def walls_of(geo_cells: Sequence[Dict[str, Any]], x: int, y: int, facing: int) -> Dict[str, Any]:
	"""Wall slot and door flag of the edge in front of cell (x, y) for the given facing, plus the
	number of walled edges of the cell. Refuses on a facing that is not N/E/S/W or a bad cell."""
	if facing not in FACING_DIR:
		raise Refusal(f"facing {facing!r} is not one of {sorted(FACING_DIR)}")
	if not (0 <= x < pm.GRID_W and 0 <= y < pm.GRID_H) or len(geo_cells) != pm.GRID_W * pm.GRID_H:
		raise Refusal(f"cell ({x},{y}) is outside the GEO grid")
	edges = geo_cells[y * pm.GRID_W + x]["edges"]
	slot, door = edges[FACING_DIR[facing]]
	return {"front_slot": int(slot), "front_door": int(door), "front_wall": slot != 0,
	        "front_door_flag": door != 0,
	        "walls_total": sum(1 for (s, _d) in edges.values() if s != 0)}


def install_of_run(runs_root: Path, run: str) -> str:
	"""The install path from a run's events.json (read only). Refuses when it cannot be read."""
	ev = runs_root / run / "events.json"
	if not ev.is_file():
		raise Refusal(f"run {run} has no events.json under {runs_root.name}")
	try:
		data = json.loads(ev.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"cannot read events.json of run {run}: {exc}")
	if not isinstance(data, dict) or data.get("schema") != EVENTS_SCHEMA:
		raise Refusal(f"events.json of run {run} is not schema {EVENTS_SCHEMA}")
	inst = data.get("install")
	if not isinstance(inst, str) or not inst:
		raise Refusal(f"events.json of run {run} has no install path")
	return inst


def geo_cells_from_install(install: str, block: str) -> List[Dict[str, Any]]:
	"""The 256 decoded GEO cells of a block, read from the install. Read only."""
	try:
		_raw, cells = pvg.load_geo_block(Path(install), block)
	except (pvg.Refusal, OSError) as exc:
		raise Refusal(f"cannot read GEO block {block} from the install: {exc}")
	return cells


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def fisher_ge(N: int, K: int, n: int, k: int) -> float:
	"""P(X >= k) for X ~ hypergeometric(N population, K successes, n draws): the one-sided Fisher
	exact p-value that a value with n shots holds k or more dark shots out of K in N."""
	if N <= 0 or n <= 0 or K <= 0 or k <= 0:
		return 1.0
	total = math.comb(N, n)
	acc = 0
	for i in range(k, min(K, n) + 1):
		if n - i <= N - K and n - i >= 0:
			acc += math.comb(K, i) * math.comb(N - K, n - i)
	return min(1.0, acc / total)


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def _rows(report: Dict[str, Any], geo_for: Callable[[str, str], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
	cells = report.get("cells")
	if not isinstance(cells, list) or not cells:
		raise Refusal("the report has no cells")
	geo_cache: Dict[tuple, List[Dict[str, Any]]] = {}
	rows = []
	for c in cells:
		run, block = c.get("run"), c.get("block")
		if not isinstance(run, str) or not isinstance(block, str):
			raise Refusal(f"cell {c.get('index')} has no run or block")
		key = (run, block)
		if key not in geo_cache:
			geo_cache[key] = geo_for(run, block)
		x, y, facing = int(c["x"]), int(c["y"]), int(c["facing"])
		w = walls_of(geo_cache[key], x, y, facing)
		cls = outcome_class(c)
		before = c.get("before") or {}
		rows.append({"run": run, "index": c.get("index"), "x": x, "y": y, "block": block,
		             "plane2": int(c["plane2"]), "facing": facing,
		             "facing_name": FACING_DIR[facing], "class": cls,
		             "before_label": before.get("label"), "before_cyan": before.get("label") == "cyan",
		             "after_label": (c.get("after") or {}).get("label"), **w})
	return rows


def _attr_values(row: Dict[str, Any]) -> Dict[str, str]:
	return {
		"plane2": str(row["plane2"]),
		"facing": f"{row['facing_name']} ({row['facing']})",
		"block": row["block"],
		"run": row["run"],
		"front_wall": "yes" if row["front_wall"] else "no",
		"front_door_flag": "yes" if row["front_door_flag"] else "no",
		"front_door": str(row["front_door"]),
		"front_slot": str(row["front_slot"]),
		"walls_total": str(row["walls_total"]),
	}


ATTRIBUTES = ("plane2", "facing", "block", "run", "front_wall", "front_door_flag", "front_door",
              "front_slot", "walls_total")


def _table(rows: List[Dict[str, Any]], attr: str) -> Dict[str, Any]:
	measurable = [r for r in rows if r["class"] != "unmeasurable"]
	N = len(measurable)
	K = sum(1 for r in measurable if r["class"] == "dark-top-row")
	by_val: Dict[str, Counter] = {}
	distinct: Dict[str, set] = {}
	for r in rows:
		v = _attr_values(r)[attr]
		by_val.setdefault(v, Counter())[r["class"]] += 1
		distinct.setdefault(v, set()).add((r["block"], r["x"], r["y"]))
	out = []
	for v in sorted(by_val, key=lambda s: (len(s), s)):
		cnt = by_val[v]
		meas = sum(cnt[c] for c in CLASSES if c != "unmeasurable")
		dark = cnt["dark-top-row"]
		n_meas = meas
		p = fisher_ge(N, K, n_meas, dark) if dark else None
		out.append({"value": v, "shots": sum(cnt.values()), "distinct_cells": len(distinct[v]),
		            "classes": {c: cnt[c] for c in CLASSES}, "measurable": n_meas,
		            "dark_share": round(dark / n_meas, 4) if n_meas else None,
		            "p_dark_ge": round(p, 6) if p is not None else None})
	return {"attribute": attr, "values": out}


def _plane2_split(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
	"""The plane-2 values that carry at least one dark shot, and how the measurable shots split on
	them. The values are chosen FROM the dark shots, so this split is in-sample: it has no test."""
	meas = [r for r in rows if r["class"] != "unmeasurable"]
	vals = sorted({r["plane2"] for r in meas if r["class"] == "dark-top-row"})
	inside = [r for r in meas if r["plane2"] in vals]
	outside = [r for r in meas if r["plane2"] not in vals]
	def split(group: List[Dict[str, Any]]) -> Dict[str, int]:
		return {"measurable": len(group), "dark": sum(1 for r in group if r["class"] == "dark-top-row")}

	# Within each run: the same split, so a run-level difference cannot pass as a value effect.
	by_run = {run: {"inside": split([r for r in inside if r["run"] == run]),
	                "outside": split([r for r in outside if r["run"] == run])}
	          for run in sorted({r["run"] for r in meas})}
	return {"values": vals, "inside": split(inside), "outside": split(outside), "by_run": by_run,
	        "chosen_from_dark_shots": True}


def _dark_members(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	return [{"run": r["run"], "index": r["index"], "x": r["x"], "y": r["y"], "plane2": r["plane2"],
	         "facing": r["facing_name"], "block": r["block"], "front_wall": r["front_wall"],
	         "front_door": r["front_door"], "walls_total": r["walls_total"]}
	        for r in rows if r["class"] == "dark-top-row"]


def analyse(report: Dict[str, Any], geo_for: Callable[[str, str], List[Dict[str, Any]]]) -> Dict[str, Any]:
	if not isinstance(report, dict) or report.get("schema") != INPUT_SCHEMA:
		raise Refusal(f"the report is not schema {INPUT_SCHEMA}")
	rows = _rows(report, geo_for)
	cls_counts = Counter(r["class"] for r in rows)
	by_class_cells = {c: len({(r["block"], r["x"], r["y"]) for r in rows if r["class"] == c}) for c in CLASSES}
	before_cyan = Counter((r["class"], r["before_cyan"]) for r in rows)
	meas = [r for r in rows if r["class"] != "unmeasurable"]
	tables = [_table(rows, a) for a in ATTRIBUTES]
	# The question, stated as one comparison: dark-top-row against the other measurable shots,
	# and the stays-cyan group against the cyan-to-white group (the two small groups).
	stay_white = [r for r in meas if r["class"] in ("stays-cyan", "cyan-to-white")]
	return {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"playable": False, "hypothesis": True, "notes": NOTES,
		"input": {"schema": INPUT_SCHEMA, "tool": report.get("tool"), "records": len(rows),
		          "runs": sorted({r["run"] for r in rows})},
		"classes": list(CLASSES),
		"totals": {"records": len(rows), "measurable": len(meas),
		           "classes": {c: cls_counts.get(c, 0) for c in CLASSES},
		           "distinct_cells": by_class_cells,
		           "before_cyan_by_class": {f"{c}|{'cyan' if b else 'not-cyan'}": before_cyan[(c, b)]
		                                    for c in CLASSES for b in (True, False)
		                                    if before_cyan[(c, b)]}},
		"dark_vs_rest": {"dark": cls_counts.get("dark-top-row", 0), "measurable": len(meas)},
		"stays_vs_white": {"stays_cyan": cls_counts.get("stays-cyan", 0),
		                   "cyan_to_white": cls_counts.get("cyan-to-white", 0),
		                   "stays_cyan_plane2": sorted({r["plane2"] for r in stay_white if r["class"] == "stays-cyan"})},
		"attributes": tables,
		"plane2_split": _plane2_split(rows),
		"dark_members": _dark_members(rows),
		"rows": [{k: r[k] for k in ("run", "index", "x", "y", "block", "plane2", "facing_name", "class",
		                            "before_label", "after_label", "front_wall", "front_door",
		                            "front_slot", "front_door_flag", "walls_total")} for r in rows],
	}


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def _fmt_classes(d: Dict[str, int]) -> str:
	return ", ".join(f"{c} {d[c]}" for c in CLASSES if d.get(c))


def render_markdown(rep: Dict[str, Any]) -> str:
	t = rep["totals"]
	L = ["# Ceiling outcome after walking in, against the cell's walls and descriptor (hypothesis)", "",
	     "Status: HYPOTHESIS. playable: false. Association only; no cause is claimed.", ""]
	L += ["## Totals", "",
	      f"- records: {t['records']}; measurable (AFTER): {t['measurable']}",
	      f"- classes: {_fmt_classes(t['classes'])}",
	      f"- distinct cells per class: {_fmt_classes(t['distinct_cells'])}",
	      f"- BEFORE top row by class: " + (", ".join(f"{k} {v}" for k, v in sorted(t['before_cyan_by_class'].items()))
	                                        or "none"),
	      f"- runs: {', '.join(rep['input']['runs'])}", ""]
	L += ["## Attribute tables", "",
	      "Each row: shots per class, the dark share among measurable shots, and the one-sided "
	      "hypergeometric p-value that a value holds at least this many dark shots (uncorrected).", ""]
	for tab in rep["attributes"]:
		L += [f"### {tab['attribute']}", "",
		      "| value | shots | cells | cyan-to-white | stays-cyan | dark-top-row | other | unmeas. | dark share | p (dark >=) |",
		      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
		for v in tab["values"]:
			c = v["classes"]
			ds = "" if v["dark_share"] is None else f"{v['dark_share']:.2f}"
			p = "" if v["p_dark_ge"] is None else f"{v['p_dark_ge']:.4g}"
			L.append(f"| {v['value']} | {v['shots']} | {v['distinct_cells']} | {c['cyan-to-white']} | "
			         f"{c['stays-cyan']} | {c['dark-top-row']} | {c['other-colour']} | {c['unmeasurable']} | "
			         f"{ds} | {p} |")
		L.append("")
	ps = rep["plane2_split"]
	L += ["## Plane-2 split (in-sample)", "",
	      f"- plane-2 values with a dark shot: {', '.join(str(v) for v in ps['values']) or 'none'}",
	      f"- measurable shots on those values: {ps['inside']['measurable']}, of which dark {ps['inside']['dark']}",
	      f"- measurable shots on other values: {ps['outside']['measurable']}, of which dark {ps['outside']['dark']}",
	      "- Within each run (same split):"]
	for run, g in ps["by_run"].items():
		L.append(f"  - {run}: on those values {g['inside']['dark']} dark of {g['inside']['measurable']}; "
		         f"on other values {g['outside']['dark']} dark of {g['outside']['measurable']}")
	L += ["- The values were chosen from the dark shots themselves, so this split has no held-out test.",
	      ""]
	L += ["## Dark-top-row shots", "",
	      "| run | index | x | y | plane 2 | facing | block | front wall | front door | walls in cell |",
	      "|---|---:|---:|---:|---:|---|---|---|---:|---:|"]
	for m in rep["dark_members"]:
		L.append(f"| {m['run']} | {m['index']} | {m['x']} | {m['y']} | {m['plane2']} | {m['facing']} | "
		         f"{m['block']} | {'yes' if m['front_wall'] else 'no'} | {m['front_door']} | {m['walls_total']} |")
	L.append("")
	L += ["## What this does not establish", "",
	      f"- No cause of the ceiling colour. These are associations in {t['measurable']} measurable shots, "
	      f"{t['classes']['dark-top-row']} of them dark.",
	      "- Shots are not independent: the same cell can be counted in more than one run. See distinct cells.",
	      "- The wall reading uses the Gen1 edge model (tools/por_map.py); its compass labels are unverified.",
	      "- p-values are not corrected for the number of values tested; treat small ones as leads only.",
	      ""]
	return "\n".join(L)


def validate_out(out: Path, inputs: Sequence[Path]) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("the output folder must have an ancestor folder named data")
	for p in inputs:
		if p.resolve() in out.parents or p.resolve() == out:
			raise Refusal(f"the output folder is inside input folder {p.name}")
	return out


def write_outputs(rep: Dict[str, Any], out: Path) -> List[Path]:
	out.mkdir(parents=True, exist_ok=True)
	jp, mp = out / JSON_NAME, out / MD_NAME
	jp.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	mp.write_text(render_markdown(rep), encoding="utf-8", newline="\n")
	return [jp, mp]


def run_outcomes(report_path: Path, runs_root: Path, out: Path,
                 geo_for: Optional[Callable[[str, str], List[Dict[str, Any]]]] = None) -> Dict[str, Any]:
	if not report_path.is_file():
		raise Refusal(f"report {report_path.name} is missing")
	try:
		report = json.loads(report_path.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"cannot read the report: {exc}")
	if not isinstance(report, dict) or report.get("schema") != INPUT_SCHEMA:
		raise Refusal(f"the report is not schema {INPUT_SCHEMA}")
	runs = sorted({str(c.get("run")) for c in report.get("cells", []) if isinstance(c, dict)})
	if geo_for is None:
		installs: Dict[str, str] = {}

		def _from_install(run: str, block: str) -> List[Dict[str, Any]]:
			if run not in installs:
				installs[run] = install_of_run(runs_root, run)
			return geo_cells_from_install(installs[run], block)

		geo_for = _from_install
	out_dir = validate_out(out, [runs_root / r for r in runs])
	rep = analyse(report, geo_for)
	write_outputs(rep, out_dir)
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Ceiling outcome after walking in, against GEO walls and "
	                                         "plane-2 (hypothesis; playable: false).")
	ap.add_argument("--report", default=DEFAULT_REPORT, metavar="JSON",
	                help="ceiling-walked report JSON (default: %(default)s)")
	ap.add_argument("--runs-root", default=DEFAULT_RUNS_ROOT, metavar="DIR",
	                help="folder holding the event-probe run folders named in the report; their "
	                     "events.json gives the install (default: %(default)s)")
	ap.add_argument("--out", default="data/work/por-ceiling-outcomes", metavar="OUTDIR",
	                help="output folder (needs an ancestor named data; default: %(default)s)")
	args = ap.parse_args(argv)
	try:
		rep = run_outcomes(Path(args.report), Path(args.runs_root), Path(args.out))
	except Refusal as exc:
		print(f"refused: {exc}", file=sys.stderr)
		return 2
	t = rep["totals"]
	print(f"ok: {t['records']} records; measurable {t['measurable']}; dark {t['classes']['dark-top-row']}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
