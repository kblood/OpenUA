#!/usr/bin/env python3
"""Status: OBSERVATION-ONLY. Binds no wall slot; playable: false.

Ceiling colour of the first-person view, before and after the party walks into a cell, from
the event-probe runs (tools/por_event_probe.py). Question: is the white/cyan sky of the view
set by walking into a cell (H-state), or is it a per-cell constant?

What it does
  * Reads each run's events.json (schema openua.por-event-probe). For every record it takes
    the BEFORE shot (shots/cellNNN-before.png: the party teleported to the approach cell), the
    AFTER shot (shots/cellNNN-after.png: the party walked up into the target cell) and, when
    the probe took one, the AFTER-KEYS shot. Each PNG's SHA-256 is checked against events.json.
  * Decodes each window PNG with tools/por_view_tiles (read_png, to_ega_frame at the client
    origin (8, 51)) and cuts the 88x88 first-person view at (24, 24) with tools/por_explore
    (view_bytes). The exploration menu (EGA rows 192..199) is compared with a reference ink mask
    (tools/por_explore menu_mask / menu_matches). The reference is the most common mask among
    the BEFORE shots, which are on the normal screen by construction.
  * Labels each shot, in this order:
      view-covered     the exploration menu is not on the screen (an event text or an
                       encounter screen is up): the view is not read as a map.
      not-a-map-view   the map-palette share of the view (0, 6, 7, 8, 11, 15) is below
                       PICTURE_SHARE_CUT: the view holds an encounter picture, a portrait or text.
      row0-mixed       the most common colour of the top pixel row covers less than
                       ROW0_SHARE_MIN of it.
      cyan / white     the most common colour of the top pixel row is EGA 11 or 15.
      row0-colour-N    the most common colour of the top pixel row is EGA N (not 11 or 15).
      no-shot / undecodable   no PNG in events.json, or the PNG does not decode.
  * Decodes the target cell's plane-2 descriptor from the GEO block the record names (read from
    the install with tools/por_view_geo_correlate.load_geo_block; the install is never written):
    body[2*256 + y*16 + x]. It checks the value against the "plane2=N" note the probe wrote.
  * Tabulates by plane-2 value, by target cell (x, y), by (before, after) transition, and lists
    target cells visited more than once (across runs or in one run) with their labels.

What it does NOT claim
  * Observation only. A label is what the screenshot shows. No cause of the colour is asserted.
    The fitted PICTURE_SHARE_CUT separates the two groups on these two runs only; it is not a
    general constant. Labels are counts, not a rule of the game.
  * The BEFORE shot is at the approach cell, not at the target cell, so a before label says
    what the party saw before the step, not the target cell's own constant.

Output: OUT/ceiling-walked.json (schema openua.por-ceiling-walked v1) and OUT/ceiling-walked.md.
OUT must have an ancestor folder named data, must not be inside a run folder or the install, and
is created if missing. The runs are read only. Output is deterministic: sorted keys, no timestamps,
no absolute paths. Exit codes: 0 ok; 2 refused. Stdlib only, plus the repo's own tools/ modules.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import por_explore as ex
import por_map as pm
import por_view_geo_correlate as pvg
import por_view_tiles as vt

SCHEMA = "openua.por-ceiling-walked"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_ceiling_walked.py"
EVENTS_SCHEMA = "openua.por-event-probe"
JSON_NAME = "ceiling-walked.json"
MD_NAME = "ceiling-walked.md"
CYAN = 11
WHITE = 15
VIEW = ex.VIEW_SIZE                     # 88
PLANE = pm.PLANE_BYTES                  # 256: plane 2 starts after plane 0 and plane 1
GRID_W = pm.GRID_W                      # 16
MAP_PALETTE = (0, 6, 7, 8, 11, 15)      # colours of the walls, floors and skies of a map view
# A fitted cut, not a constant of the game: on the two runs the largest map-palette share of a
# picture, portrait or text view is 0.849 and the smallest of a map view is 0.893. Any value in
# that gap separates the two groups on this data.
PICTURE_SHARE_CUT = 0.87
# The ceiling is the most common colour of pixel row 0. A stray edge pixel (87 of 88 cyan) still
# reads as cyan; row0-mixed needs the most common colour to cover less than this share.
ROW0_SHARE_MIN = 0.9
NOT_MEASURABLE = ("view-covered", "not-a-map-view", "row0-mixed", "undecodable", "no-shot")
NOTES = [
    "Observation only. Binds no wall slot and asserts no cause of the sky colour; playable: false.",
    "A label is what the screenshot shows. BEFORE is at the approach cell (teleported), AFTER at the "
    "target cell (walked in); the two are not the same view.",
    "not-a-map-view is a fitted share cut on these runs (PICTURE_SHARE_CUT), not a rule of the game.",
    "view-covered: the exploration menu is not on the screen. The view under an event overlay is "
    "reported as view-covered and its top-row colour is shown for information only.",
]


class Refusal(Exception):
	"""A named refusal: a run, a shot, the install, the output or an argument. The message says which."""


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _is_within(child: Path, parent: Path) -> bool:
	try:
		child.resolve().relative_to(parent.resolve())
		return True
	except ValueError:
		return False


# ---------------------------------------------------------------------------
# Runs and shots
# ---------------------------------------------------------------------------

def load_run(run: Path) -> Dict[str, Any]:
	"""Read and check one run folder's events.json. Refuses on a missing folder or file, a wrong
	schema, no records, or no install path."""
	if not run.is_dir():
		raise Refusal(f"run {run.name} is not a folder")
	ev = run / "events.json"
	if not ev.is_file():
		raise Refusal(f"run {run.name} has no events.json")
	try:
		data = json.loads(ev.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"cannot read events.json of run {run.name}: {exc}")
	if not isinstance(data, dict) or data.get("schema") != EVENTS_SCHEMA:
		raise Refusal(f"events.json of run {run.name} is not schema {EVENTS_SCHEMA}")
	records = data.get("records")
	if not isinstance(records, list) or not records:
		raise Refusal(f"events.json of run {run.name} has no records")
	install = data.get("install")
	if not isinstance(install, str) or not install:
		raise Refusal(f"events.json of run {run.name} has no install path")
	return data


def _shot_path(run: Path, rel: str) -> Path:
	if not isinstance(rel, str) or not rel or rel.startswith(("/", "\\")) or ".." in Path(rel).parts:
		raise Refusal(f"run {run.name} names a shot outside its folder: {rel!r}")
	return run / rel


def _png_of(rec: Dict[str, Any], key: str) -> Optional[Dict[str, Any]]:
	"""The png dict of a record's shot ('baseline', 'after' or 'after_keys'), or None."""
	shot = rec.get(key)
	if not isinstance(shot, dict):
		return None
	png = shot.get("png")
	return png if isinstance(png, dict) and png.get("file") else None


def read_shot(run: Path, png: Dict[str, Any]) -> Dict[str, Any]:
	"""Load one shot's bytes and check its SHA-256 against events.json. Refuses when the file is
	missing or its hash differs: the run folder has changed since the probe wrote it."""
	rel = png["file"]
	path = _shot_path(run, rel)
	if not path.is_file():
		raise Refusal(f"run {run.name}: shot {rel} listed in events.json is missing")
	data = path.read_bytes()
	want = png.get("sha256")
	if want is not None and _sha(data) != want:
		raise Refusal(f"run {run.name}: shot {rel} does not match its sha256 in events.json")
	return {"file": rel, "path": path}


def digest_shot(path: Path) -> Dict[str, Any]:
	"""Decode one window PNG to its 88x88 view and its menu ink mask. A PNG that does not decode
	(the decoder's PorViewError) is returned as undecodable with the reason."""
	try:
		_, _, px = vt.read_png(path)
		frame = vt.to_ega_frame(px, vt.DEFAULT_ORIGIN)
	except (vt.PorViewError, ValueError, IndexError, OSError) as exc:
		return {"error": str(exc)}
	return {"view": ex.view_bytes(frame), "menu": ex.menu_mask(frame)}


def menu_reference(digests: Sequence[Dict[str, Any]]) -> bytes:
	"""The most common menu ink mask among the given (BEFORE) digests. Ties go to the mask whose
	SHA-256 is smaller, so the choice does not depend on file order."""
	masks = Counter(d["menu"] for d in digests if "menu" in d)
	if not masks:
		raise Refusal("no BEFORE shot decodes, so there is no exploration-menu reference")
	return min(masks.items(), key=lambda kv: (-kv[1], _sha(kv[0])))[0]


def classify(view: bytes, menu_ok: bool) -> Dict[str, Any]:
	"""Label one decoded view (see the module docstring for the order of the tests)."""
	row0 = view[0:VIEW]
	counts = Counter(row0)
	colour = min(counts, key=lambda c: (-counts[c], c))
	row0_share = counts[colour] / float(VIEW)
	flat = len(counts) == 1
	share = sum(1 for c in view if c in MAP_PALETTE) / float(len(view))
	if not menu_ok:
		label = "view-covered"
	elif share < PICTURE_SHARE_CUT:
		label = "not-a-map-view"
	elif row0_share < ROW0_SHARE_MIN:
		label = "row0-mixed"
	elif colour == CYAN:
		label = "cyan"
	elif colour == WHITE:
		label = "white"
	else:
		label = "row0-colour"
	return {"label": label, "row0_colour": colour, "row0_flat": flat, "row0_share": round(row0_share, 4),
	        "map_share": round(share, 4), "measurable": label not in NOT_MEASURABLE,
	        "label_colour": colour if label in ("cyan", "white", "row0-colour") else None}


def _empty_shot(file: Optional[str], label: str, error: Optional[str] = None) -> Dict[str, Any]:
	return {"file": file, "label": label, "measurable": False, "menu_ok": None, "map_share": None,
	        "row0_colour": None, "row0_flat": None, "row0_share": None, "label_colour": None,
	        "error": error}


def shot_result(digest: Optional[Dict[str, Any]], file: Optional[str], ref: bytes) -> Dict[str, Any]:
	if file is None:
		return _empty_shot(None, "no-shot")
	if digest is None or "error" in digest:
		return _empty_shot(file, "undecodable", None if digest is None else digest["error"])
	menu_ok = ex.menu_mask_diff(ref, digest["menu"]) <= ex.MENU_MASK_TOLERANCE
	out = classify(digest["view"], menu_ok)
	out.update({"file": file, "menu_ok": menu_ok, "error": None})
	return out


# ---------------------------------------------------------------------------
# Plane-2 descriptor
# ---------------------------------------------------------------------------

def geo_body(install: str, block: str) -> bytes:
	"""The GEO block body (after the 2-byte header) from the install. Read only."""
	try:
		raw, _ = pvg.load_geo_block(Path(install), block)
	except (pvg.Refusal, OSError) as exc:
		raise Refusal(f"cannot read GEO block {block} from the install: {exc}")
	return raw[2:]


def plane2_of(body: bytes, x: int, y: int) -> int:
	idx = 2 * PLANE + y * GRID_W + x
	if not (0 <= x < GRID_W) or idx >= len(body):
		raise Refusal(f"cell ({x},{y}) is outside the GEO block plane-2 grid")
	return body[idx]


def _approach_of(rec: Dict[str, Any]) -> Optional[Dict[str, int]]:
	ap = rec.get("approach")
	if isinstance(ap, dict) and all(isinstance(ap.get(k), int) for k in ("x", "y", "facing")):
		return {"x": ap["x"], "y": ap["y"], "facing": ap["facing"]}
	return None


def _note_plane2(note: Any) -> Optional[int]:
	if not isinstance(note, str) or "plane2=" not in note:
		return None
	tail = note.split("plane2=", 1)[1]
	digits = ""
	for ch in tail:
		if not ch.isdigit():
			break
		digits += ch
	return int(digits) if digits else None


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def _tally(counter: Counter) -> Dict[str, int]:
	return {k: counter[k] for k in sorted(counter)}


def _shot_key(shot: Dict[str, Any]) -> str:
	lab = shot["label"]
	if lab in ("cyan", "white"):
		return lab
	if lab == "row0-colour":
		return f"row0-colour-{shot['label_colour']}"
	return lab


def analyse(run_dirs: Sequence[Path], body_for: Callable[[str, str], bytes] = geo_body) -> Dict[str, Any]:
	runs = []
	loaded = []
	for run in run_dirs:
		data = load_run(run)
		loaded.append((run, data))
	# Pass 1: read and digest every shot; the menu reference is taken from the BEFORE shots.
	digests: Dict[Tuple[str, str], Dict[str, Any]] = {}
	before_digests: List[Dict[str, Any]] = []
	for run, data in loaded:
		for rec in data["records"]:
			for key in ("baseline", "after", "after_keys"):
				png = _png_of(rec, key)
				if png is None:
					continue
				shot = read_shot(run, png)
				d = digest_shot(shot["path"])
				digests[(run.name, png["file"])] = d
				if key == "baseline":
					before_digests.append(d)
	ref = menu_reference(before_digests)
	ref_masks = Counter(d["menu"] for d in before_digests if "menu" in d)
	# Pass 2: label, plane-2, tabulate.
	cells: List[Dict[str, Any]] = []
	note_mismatch = 0
	bodies: Dict[str, bytes] = {}
	for run, data in loaded:
		install = data["install"]
		runs.append({"name": run.name, "install": Path(install).name,
		             "records": len(data["records"]),
		             "counts": data.get("counts") if isinstance(data.get("counts"), dict) else {}})
		for rec in data["records"]:
			block = rec.get("block")
			if not isinstance(block, str) or not block:
				raise Refusal(f"run {run.name}: record {rec.get('index')} names no GEO block")
			if block not in bodies:
				bodies[block] = body_for(install, block)
			x, y = int(rec["x"]), int(rec["y"])
			p2 = plane2_of(bodies[block], x, y)
			note = _note_plane2(rec.get("note"))
			if note is not None and note != p2:
				note_mismatch += 1
			after = rec.get("after")
			events_abnormal = after.get("abnormal") if isinstance(after, dict) else None
			shots = {}
			for key in ("baseline", "after", "after_keys"):
				png = _png_of(rec, key)
				if png is None:
					shots[key] = None if key == "after_keys" else shot_result(None, None, ref)
					continue
				shots[key] = shot_result(digests[(run.name, png["file"])], png["file"], ref)
			cells.append({"run": run.name, "index": rec.get("index"), "x": x, "y": y,
			              "facing": rec.get("facing"), "plane2": p2, "plane2_note": note,
			              "block": block, "status": rec.get("status"),
			              "approach": _approach_of(rec),
			              "events_abnormal_after": events_abnormal,
			              "before": shots["baseline"], "after": shots["after"],
			              "after_keys": shots["after_keys"]})
	cells.sort(key=lambda c: (c["run"], c["index"] if isinstance(c["index"], int) else 0))
	return _report(runs, cells, ref, ref_masks, note_mismatch)


def _report(runs, cells, ref, ref_masks, note_mismatch) -> Dict[str, Any]:
	by_p2: Dict[int, Dict[str, Any]] = {}
	for c in cells:
		e = by_p2.setdefault(c["plane2"], {"cells": 0, "before": Counter(), "after": Counter(),
		                                   "transitions": Counter()})
		e["cells"] += 1
		b = _shot_key(c["before"])
		a = _shot_key(c["after"])
		e["before"][b] += 1
		e["after"][a] += 1
		if c["before"]["measurable"] and c["after"]["measurable"]:
			e["transitions"][f"{b}>{a}"] += 1
	by_plane2 = [{"plane2": p, "cells": e["cells"], "before": _tally(e["before"]),
	              "after": _tally(e["after"]), "transitions": _tally(e["transitions"])}
	             for p, e in sorted(by_p2.items())]
	trans = Counter()
	for c in cells:
		if c["before"]["measurable"] and c["after"]["measurable"]:
			trans[f"{_shot_key(c['before'])}>{_shot_key(c['after'])}"] += 1
	by_xy: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
	for c in cells:
		by_xy.setdefault((c["x"], c["y"]), []).append(c)
	per_cell = []
	for (x, y), group in sorted(by_xy.items(), key=lambda kv: (kv[0][1], kv[0][0])):
		per_cell.append({"x": x, "y": y, "plane2": group[0]["plane2"], "visits": len(group),
		                 "before": _tally(Counter(_shot_key(g["before"]) for g in group)),
		                 "after": _tally(Counter(_shot_key(g["after"]) for g in group)),
		                 "runs": sorted({g["run"] for g in group})})
	repeated = [{"x": r["x"], "y": r["y"], "plane2": r["plane2"], "visits": r["visits"],
	             "after": r["after"], "before": r["before"], "runs": r["runs"]}
	            for r in per_cell if r["visits"] > 1]
	# Cells seen both ways: as an approach cell (teleported there, BEFORE shot) and as a target
	# (walked into, AFTER shot). Facings are listed because a view depends on the facing.
	both = []
	for (x, y), group in sorted(by_xy.items(), key=lambda kv: (kv[0][1], kv[0][0])):
		seen_as_approach = [c for c in cells if c["approach"] and (c["approach"]["x"], c["approach"]["y"]) == (x, y)]
		if not seen_as_approach:
			continue
		both.append({"x": x, "y": y,
		             "as_approach": [{"run": c["run"], "facing": c["approach"]["facing"],
		                              "label": _shot_key(c["before"])} for c in seen_as_approach],
		             "as_target": [{"run": g["run"], "facing": g["facing"], "label": _shot_key(g["after"])}
		                           for g in group]})
	# The same view (same cell, same facing) seen teleported (BEFORE) and walked into (AFTER).
	same_view = Counter()
	same_pairs = 0
	for r in both:
		for a in r["as_approach"]:
			for t in r["as_target"]:
				if a["facing"] == t["facing"]:
					same_pairs += 1
					same_view[f"{a['label']}>{t['label']}"] += 1
	after_counts = Counter(_shot_key(c["after"]) for c in cells)
	before_counts = Counter(_shot_key(c["before"]) for c in cells)
	focus = None
	if 128 in by_p2:
		e = by_p2[128]
		focus = {"plane2": 128, "cells": e["cells"], "before": _tally(e["before"]),
		         "after": _tally(e["after"]), "transitions": _tally(e["transitions"])}
	after_keys_shots = sum(1 for c in cells if c["after_keys"] is not None)
	agree = Counter()
	for c in cells:
		if c["after"]["file"] is None or c["events_abnormal_after"] is None:
			continue
		agree[(bool(c["events_abnormal_after"]), c["after"]["label"] == "view-covered")] += 1
	report = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"playable": False, "observation_only": True, "binds_wall_slot": False,
		"notes": NOTES,
		"constants": {"cyan": CYAN, "white": WHITE, "view_size": VIEW, "view_origin": list(vt.DEFAULT_VIEW),
		              "window_origin": list(vt.DEFAULT_ORIGIN), "plane_bytes": PLANE, "grid_w": GRID_W,
		              "map_palette": list(MAP_PALETTE), "picture_share_cut": PICTURE_SHARE_CUT,
		              "row0_share_min": ROW0_SHARE_MIN,
		              "menu_top": ex.MENU_TOP, "menu_rows": ex.MENU_ROWS},
		"menu_reference": {"sha256": _sha(ref), "distinct_before_masks": len(ref_masks),
		                   "before_shots_with_reference": sum(ref_masks.values())},
		"runs": runs,
		"totals": {"records": len(cells), "before_shots": sum(1 for c in cells if c["before"]["file"]),
		           "after_shots": sum(1 for c in cells if c["after"]["file"]),
		           "after_keys_shots": after_keys_shots,
		           "after_measurable": sum(1 for c in cells if c["after"]["measurable"]),
		           "before_measurable": sum(1 for c in cells if c["before"]["measurable"]),
		           "before_labels": _tally(before_counts), "after_labels": _tally(after_counts)},
		"plane2_note_mismatches": note_mismatch,
		"events_abnormal_vs_menu": {"abnormal_and_view_covered": agree[(True, True)],
		                            "abnormal_and_menu_ok": agree[(True, False)],
		                            "normal_and_view_covered": agree[(False, True)],
		                            "normal_and_menu_ok": agree[(False, False)]},
		"h_state": {"plane2_128": focus, "transitions": _tally(trans),
		            "repeated_targets": len(repeated),
		            "same_view_pairs": {"pairs": same_pairs, "transitions": _tally(same_view)}},
		"by_plane2": by_plane2,
		"per_cell": per_cell,
		"repeated_targets": repeated,
		"approach_and_target": both,
		"cells": cells,
	}
	return report


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def _fmt_counts(d: Dict[str, int]) -> str:
	if not d:
		return "none"
	return ", ".join(f"{k}: {v}" for k, v in sorted(d.items()))


def render_markdown(rep: Dict[str, Any]) -> str:
	L = ["# Pool of Radiance view: ceiling colour before and after walking in (observation-only)", "",
	     "Status: observation-only. playable: false, observation_only: true, binds_wall_slot: false.", "",
	     "OBSERVATION ONLY. Labels are what each screenshot shows. The question is whether the white sky "
	     "is set by walking into a cell (H-state) or is a per-cell constant. Counts only; no cause is claimed.", "",
	     "## Runs", "", "| run | install | records | counts (events.json) |", "|---|---|---:|---|"]
	for r in rep["runs"]:
		cnt = ", ".join(f"{k} {v}" for k, v in sorted(r["counts"].items())) or "none"
		L.append(f"| {r['name']} | {r['install']} | {r['records']} | {cnt} |")
	m = rep["menu_reference"]
	L += ["", f"Menu reference: the most common exploration-menu mask of the BEFORE shots "
	      f"({m['before_shots_with_reference']} shots, {m['distinct_before_masks']} distinct masks, "
	      f"sha256 {m['sha256'][:16]}...).", ""]
	t = rep["totals"]
	L += ["## Totals", "",
	      f"- records: {t['records']}; BEFORE shots: {t['before_shots']}; AFTER shots: {t['after_shots']}; "
	      f"AFTER-KEYS shots: {t['after_keys_shots']}",
	      f"- measurable BEFORE shots: {t['before_measurable']}; measurable AFTER shots: {t['after_measurable']}",
	      f"- BEFORE labels: {_fmt_counts(t['before_labels'])}",
	      f"- AFTER labels: {_fmt_counts(t['after_labels'])}",
	      f"- plane-2 note mismatches (decoded value vs the probe's note): {rep['plane2_note_mismatches']}",
	      f"- events.json abnormal flag vs menu check (AFTER shots): {_fmt_counts(rep['events_abnormal_vs_menu'])}",
	      ""]
	L += ["## Colour by plane-2 value", "",
	      "| plane 2 | cells | BEFORE labels | AFTER labels | transitions (before>after, both measurable) |",
	      "|---:|---:|---|---|---|"]
	for e in rep["by_plane2"]:
		L.append(f"| {e['plane2']} | {e['cells']} | {_fmt_counts(e['before'])} | {_fmt_counts(e['after'])} | "
		         f"{_fmt_counts(e['transitions'])} |")
	L.append("")
	h = rep["h_state"]
	L += ["## H-state facts", ""]
	if h["plane2_128"]:
		f = h["plane2_128"]
		L.append(f"- plane 2 = 128: {f['cells']} cells; AFTER: {_fmt_counts(f['after'])}; "
		         f"BEFORE: {_fmt_counts(f['before'])}; transitions: {_fmt_counts(f['transitions'])}")
	else:
		L.append("- plane 2 = 128: no target cell in these runs.")
	L.append(f"- transitions over all cells with both shots measurable: {_fmt_counts(h['transitions'])}")
	L.append(f"- target cells visited more than once: {h['repeated_targets']}")
	sv = h["same_view_pairs"]
	L.append(f"- same view (same cell and facing) seen teleported (BEFORE) and walked into (AFTER): "
	         f"{sv['pairs']} pairs; {_fmt_counts(sv['transitions'])}")
	L.append("")
	L += ["## Per cell (x, y)", "", "| x | y | plane 2 | visits | BEFORE | AFTER | runs |", "|---:|---:|---:|---:|---|---|---|"]
	for r in rep["per_cell"]:
		L.append(f"| {r['x']} | {r['y']} | {r['plane2']} | {r['visits']} | {_fmt_counts(r['before'])} | "
		         f"{_fmt_counts(r['after'])} | {', '.join(r['runs'])} |")
	L.append("")
	if rep["repeated_targets"]:
		L += ["## Target cells visited more than once", ""]
		for r in rep["repeated_targets"]:
			L.append(f"- ({r['x']},{r['y']}) plane 2 {r['plane2']}: AFTER {_fmt_counts(r['after'])} "
			         f"over {r['visits']} visits in {', '.join(r['runs'])}")
		L.append("")
	if rep["approach_and_target"]:
		L += ["## Cells seen both ways (approach, teleported, and target, walked in)", "",
		      "| x | y | as approach (run, facing, BEFORE label) | as target (run, facing, AFTER label) |",
		      "|---:|---:|---|---|"]
		for r in rep["approach_and_target"]:
			a = "; ".join(f"{q['run']} f{q['facing']} {q['label']}" for q in r["as_approach"])
			t = "; ".join(f"{q['run']} f{q['facing']} {q['label']}" for q in r["as_target"])
			L.append(f"| {r['x']} | {r['y']} | {a} | {t} |")
		L.append("")
	L += ["## Limits", "",
	      "- The BEFORE shot is at the approach cell, not at the target; it is not the target's constant.",
	      "- not-a-map-view uses a fitted share cut (PICTURE_SHARE_CUT); it separates these runs only.",
	      "- view-covered is decided by the exploration-menu check, not by the event text itself.", ""]
	return "\n".join(L)


def validate_out(out: Path, runs: Sequence[Path], install_paths: Sequence[str]) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("the output folder must have an ancestor folder named data")
	for run in runs:
		if _is_within(out, run):
			raise Refusal(f"the output folder is inside run folder {run.name}")
	for inst in install_paths:
		if _is_within(out, Path(inst)):
			raise Refusal("the output folder is inside the install")
	return out


def write_outputs(rep: Dict[str, Any], out: Path) -> List[Path]:
	out.mkdir(parents=True, exist_ok=True)
	jp = out / JSON_NAME
	mp = out / MD_NAME
	jp.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	mp.write_text(render_markdown(rep), encoding="utf-8", newline="\n")
	return [jp, mp]


def run_walked(run_dirs: Sequence[Path], out: Path,
               body_for: Callable[[str, str], bytes] = geo_body) -> Dict[str, Any]:
	runs = [Path(r) for r in run_dirs]
	installs = []
	for r in runs:
		if not r.is_dir():
			raise Refusal(f"run {r.name} is not a folder")
		installs.append(str(load_run(r)["install"]))
	out_dir = validate_out(Path(out), runs, installs)
	rep = analyse(runs, body_for)
	write_outputs(rep, out_dir)
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Ceiling colour before and after walking into a cell "
	                                         "(observation-only; playable: false).")
	ap.add_argument("--runs", nargs="+", required=True, metavar="RUN",
	                help="event-probe run folders (each holds events.json and shots/)")
	ap.add_argument("--out", required=True, metavar="OUTDIR",
	                help="output folder (needs an ancestor named data; not inside a run folder)")
	args = ap.parse_args(argv)
	try:
		rep = run_walked([Path(r) for r in args.runs], Path(args.out))
	except Refusal as exc:
		print(f"refused: {exc}", file=sys.stderr)
		return 2
	print(f"ok: {rep['totals']['records']} records; AFTER measurable {rep['totals']['after_measurable']}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
