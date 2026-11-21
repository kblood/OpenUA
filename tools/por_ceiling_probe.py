#!/usr/bin/env python3
"""Status: OBSERVATION-ONLY ceiling-colour probe. Binds no wall slot; playable: false.

The first-person view's sky (view cell rows 0-4, flat colour) is cyan (EGA 11) in most captured
views and white (EGA 15) in some. tools/por_background_model.py assumes one sky colour per area;
explore1 (GEO2.DAX block 20) shows both colours inside area 2. This tool asks what the colour
depends on. It measures the original sky colour of every captured view that the renderer can
load, tabulates it by position, facing and explorer order, and searches the GEO block for a
per-cell feature that separates the white views from the cyan ones.

What it does
  * Sky colour per view, two labellings (LABELLINGS):
      mode: the most common colour of the 40 pixel rows (cell rows 0-4, all 88 columns) of the
        88x88 original view (the spec's definition). Cells are cut with
        tools/por_view_geo_correlate.packed_grid and unpacked with tools/por_h2_orphans.unpack_cell,
        as the renderer does. flat = one colour over the whole sky area.
      row0: the colour of the top pixel row, when that row is one colour. The sky area is not one
        colour in any explore1 view (the walls of the perspective cut into it), but the top pixel
        row is, so the white/cyan split of the task shows in this labelling.
  * Survey plan: explore1 (area 2, WALLDEF 2,4,1) plus the ten surveys of
    tools/por_background_model.SURVEYS. Each is loaded with tools/por_render_view.load_inputs,
    so only views the renderer can load are used.
  * Tabulations: colour by survey, by facing, by (x, y); whether the colour is a function of
    (x, y) alone; the explore1 table in explorer (seq) order.
  * Feature search (each survey with both colours under a labelling). Features are
    per-cell values of the party's cell and its four neighbours (off the 16x16 grid: -1):
      - window@o: the 256-cell array body[(o + i) mod 1024], o = 0..1023 (body = GEO bytes after
        the uint16 size field; cell index i = y*16+x as in por_map.decode_gen1_geo);
      - stride4@o: body[(4*i + o) mod 1024], o = 0..1023 (1024 bytes = 256 cells x 4 bytes);
      - plane0..plane3: the decoder's own planes, body[256*k + i];
      - edge.D.slot / edge.D.door / edge.D.pair for D in N,E,S,W (pair = slot*4 + door), from
        the decoder's edge tuples;
      Position features (x, y, facing) are not searched: a cell identifier separates any
      cell-level labelling, so it would make the permutation control meaningless. (x, y) is
      tabulated separately.
    Identical value vectors are merged (aliases listed). A feature's accuracy is its best
    per-value lookup: each value predicts its majority label (a tie predicts cyan). A feature
    separates the views exactly when its accuracy is 1.0. Permutation controls, PERM_SHUFFLES
    shuffles each with a fixed seed: 'permutation' moves whole cell label blocks among cells of
    equal view count (primary); 'view_level' shuffles single views (for comparison). For each, the
    fraction of shuffles whose best feature scores at least as well as the real best. The top
    feature is also tested alone under the cell-block shuffles. A cardinality caveat: with about
    20 explore1 cells, a feature with a distinct value per cell fits any cell-level labelling, so
    the best-of-search fraction can be 1.0 whatever the labels; the top-feature-alone fraction
    does not have that problem.
  * A candidate needs exact separation of explore1 AND no mispredicted view in any synthetic
    survey, using the explore1 value-to-colour map (a survey counts only where its feature values
    occur in the map).
  * Game state: the explorer record's events, locked doors, anomaly and area change, matched to
    the views by (x, y, facing). Views carry no timestamps, so the order of events against views
    is only what the positions say.

NOT CLAIMED
  * That any feature causes the sky colour. A candidate here is a correlation in one explore run
    that also holds in the other surveys; most of those surveys sit on other GEO blocks.
  * That the explorer events cause the colour. The events are listed with the views they match.

Usage
  python tools/por_ceiling_probe.py --install "G:/Games/Pool of Radiance/POOLRAD" \\
      --surveys data/work/por-survey --out data/work/por-ceiling

Output: OUT/ceiling-probe.json (schema openua.por-ceiling-probe v1) and OUT/ceiling-probe.md.
OUT must have an ancestor folder named data and sit outside the install and outside every
survey folder. Exit codes: 0 ok; 2 refused. Output is deterministic: sorted keys, no timestamps,
no absolute paths. Stdlib only, plus the renderer and the modules it imports.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple

import por_background_model as pbm
import por_h2_orphans as h2o
import por_map as pm
import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_tiles as pvt

SCHEMA = "openua.por-ceiling-probe"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_ceiling_probe.py"
JSON_NAME = "ceiling-probe.json"
MD_NAME = "ceiling-probe.md"
VIEW = prv.VIEW                        # 88
CELL = prv.CELL                        # 8
CELLS = prv.CELLS                      # 11
SKY_VIEW_ROWS = 5                      # view cell rows 0..4
SKY_PIXELS = SKY_VIEW_ROWS * CELL * VIEW   # 3520
WHITE = 15
CYAN = 11
LABEL_COLOURS = {WHITE: 1, CYAN: 0}
LABELLINGS = (
	("mode", "most common colour of the top five cell rows (the spec's definition)"),
	("row0", "colour of the top pixel row, when that row is one colour (flat in every explore1 view)"),
)
GRID_W = pm.GRID_W                     # 16
BODY = pm.GEO_BLOCK_RAW - 2            # 1024 bytes after the uint16 size field
PLANE = pm.PLANE_BYTES                 # 256
PERM_SHUFFLES = 200
PERM_SEED = 20261120
TOP_N = 10
NO_SEPARATING = "no separating feature found"
CANDIDATE_PREFIX = "candidate separating feature: "
EXPLORE1 = ("explore1", 2, (2, 4, 1), False)
SURVEY_PLAN: Tuple[Tuple[str, int, Tuple[int, int, int], bool], ...] = (EXPLORE1,) + tuple(pbm.SURVEYS)
ROLES = ("self", "N", "E", "S", "W")
DIRS = ("N", "E", "S", "W")
ROLE_FACING = {"N": 0, "E": 2, "S": 4, "W": 6}
STATEMENT = ("OBSERVATION ONLY. Correlations in one explore run and the ten surveys of the background "
             "model. Nothing here is a rule of the game, and no feature is claimed to cause the sky colour. "
             "Binds no wall slot; playable: false.")
NOTES = [
    "mode sky colour: most common colour of the 40 pixel rows (cell rows 0-4, all 88 columns); a tie goes to the smaller index.",
    "row0 sky colour: colour of pixel row 0 when that row is one colour (else not labelled).",
    "flat: one colour over the whole sky area (all 3520 pixels). row0 is flat in every explore1 view.",
    "Feature accuracy: per-value lookup, each value predicts its majority label (tie: cyan). Accuracy 1.0 = exact separation.",
    "Permutation 'permutation' (primary): cell label blocks shuffled among cells of equal view count; 'view_level': single views; "
    "'top_feature': the top-ranked feature alone under the cell-block shuffles. Fraction = shuffles at or above the real best, out of PERM_SHUFFLES.",
    "Off-grid neighbour features read -1. Identical value vectors are merged; aliases list the merged names.",
    "Position features are not searched (see the module docstring); (x, y) is tabulated.",
    "Explorer events are matched to views by (x, y, facing) only; views carry no timestamps.",
]


class Refusal(prv.Refusal):
	"""A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Sky colour of one view (renderer's own cell cutting)
# ---------------------------------------------------------------------------

def sky_stats(raw: bytes) -> Dict[str, Any]:
	"""Sky colour (mode of the top five cell rows), flatness, and the colour of pixel row 0.

	row0 is the colour of the frame's top pixel row when that row is one colour, else None. It is a
	second labelling (see LABELLINGS): the top five cell rows are not one colour in any explore1
	view, while pixel row 0 is."""
	if len(raw) != VIEW * VIEW:
		raise Refusal(f"view is {len(raw)} bytes, expected {VIEW * VIEW}")
	grid = pvg.packed_grid(raw)
	total: Counter = Counter()
	row_distinct: List[int] = []
	for cy in range(SKY_VIEW_ROWS):
		row: Counter = Counter()
		for cx in range(CELLS):
			row.update(h2o.unpack_cell(grid[cy][cx]))
		row_distinct.append(len(row))
		total.update(row)
	colour = min(total, key=lambda c: (-total[c], c))
	top = set(raw[0:VIEW])
	return {"colour": colour, "share": round(total[colour] / SKY_PIXELS, 6), "flat": len(total) == 1,
	        "distinct": len(total), "row_distinct": row_distinct,
	        "row0": next(iter(top)) if len(top) == 1 else None}


def label_of(view: Dict[str, Any], key: str) -> Optional[int]:
	"""The sky colour of a view under one labelling: 'mode' (the spec) or 'row0' (flat top pixel row)."""
	return view["sky"]["colour"] if key == "mode" else view["sky"]["row0"]


# ---------------------------------------------------------------------------
# Survey loading (renderer's own loaders)
# ---------------------------------------------------------------------------

def read_explore(path: Path) -> Dict[str, Any]:
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"cannot read {path.name}: {exc}")
	if not isinstance(data, dict):
		raise Refusal(f"{path.name} is not a JSON object")
	return data


def load_survey(surveys_dir: Path, install: Path, folder: str, area: int, wd: Tuple[int, int, int],
                spill: bool) -> Dict[str, Any]:
	folder_path = surveys_dir / folder
	if not folder_path.is_dir():
		raise Refusal(f"survey folder {folder} is missing under {surveys_dir.name}")
	wd_sets = {1: wd[0], 2: wd[1], 3: wd[2]}
	inp = prv.load_inputs(folder_path, install, area, wd_sets, spill)
	raw_geo, cells = pvg.load_geo_block(install, inp["block"])
	views = sorted(inp["views"], key=lambda v: v["seq"])
	for v in views:
		v["sky"] = sky_stats(v["raw"])
	return {"survey": folder, "area": area, "wd_sets": {str(s): wd_sets[s] for s in (1, 2, 3)},
	        "spill": spill, "geo_block": inp["block"], "geo_body_sha256": inp["geo_body_sha256"],
	        "views": views, "raw_geo": raw_geo, "cells": cells,
	        "explore": read_explore(folder_path / "explore.json")}


# ---------------------------------------------------------------------------
# Per-cell features
# ---------------------------------------------------------------------------

def role_indexes(x: int, y: int) -> Dict[str, Optional[int]]:
	"""Cell index (y*16+x) of the party's cell and its four neighbours; None off the grid."""
	out: Dict[str, Optional[int]] = {"self": y * GRID_W + x}
	for role, facing in ROLE_FACING.items():
		dx, dy = pvg.VECTORS[facing]
		nx, ny = x + dx, y + dy
		out[role] = ny * GRID_W + nx if 0 <= nx < GRID_W and 0 <= ny < GRID_W else None
	return out


def iter_features(views: Sequence[Dict[str, Any]], raw_geo: bytes, cells: Sequence[Dict[str, Any]],
                  wanted: Optional[set] = None) -> Iterator[Tuple[str, List[int]]]:
	"""(name, value per view) for every candidate feature. wanted limits the output to those names."""
	body = raw_geo[2:]
	if len(body) != BODY:
		raise Refusal(f"GEO body is {len(body)} bytes, expected {BODY}")
	idx = [role_indexes(v["x"], v["y"]) for v in views]

	def emit(name: str, fn) -> Iterator[Tuple[str, List[int]]]:
		if wanted is None or name in wanted:
			yield name, [-1 if i is None else fn(i) for i in ids]

	for role in ROLES:
		ids = [r[role] for r in idx]
		for o in range(BODY):
			yield from emit(f"window@{o}:{role}", lambda i, o=o: body[(o + i) % BODY])
			yield from emit(f"stride4@{o}:{role}", lambda i, o=o: body[(4 * i + o) % BODY])
		for k in range(4):
			yield from emit(f"plane{k}:{role}", lambda i, k=k: body[k * PLANE + i])
		for d in DIRS:
			yield from emit(f"edge.{d}.slot:{role}", lambda i, d=d: cells[i]["edges"][d][0])
			yield from emit(f"edge.{d}.door:{role}", lambda i, d=d: cells[i]["edges"][d][1])
			yield from emit(f"edge.{d}.pair:{role}",
			                lambda i, d=d: cells[i]["edges"][d][0] * 4 + cells[i]["edges"][d][1])


def unique_features(views: Sequence[Dict[str, Any]], raw_geo: bytes,
                    cells: Sequence[Dict[str, Any]]) -> Tuple[int, List[Dict[str, Any]]]:
	"""(features generated, merged features). Identical value vectors merge; the name is the least."""
	groups: Dict[Tuple[int, ...], List[str]] = {}
	generated = 0
	for name, vals in iter_features(views, raw_geo, cells):
		generated += 1
		groups.setdefault(tuple(vals), []).append(name)
	out = []
	for vals, names in groups.items():
		names.sort()
		out.append({"name": names[0], "aliases": names[1:], "values": vals, "distinct": len(set(vals))})
	out.sort(key=lambda f: f["name"])
	return generated, out


# ---------------------------------------------------------------------------
# Accuracy of a per-value lookup, on bitmasks over the views
# ---------------------------------------------------------------------------

def _popcount(m: int) -> int:
	return m.bit_count() if hasattr(int, "bit_count") else bin(m).count("1")


def value_groups(values: Sequence[int]) -> List[Tuple[int, int]]:
	"""[(bitmask of the views with this value, number of such views)] for each distinct value."""
	masks: Dict[int, int] = {}
	for i, val in enumerate(values):
		masks[val] = masks.get(val, 0) | (1 << i)
	return [(m, _popcount(m)) for m in masks.values()]


def label_mask(labels: Sequence[int]) -> int:
	m = 0
	for i, lab in enumerate(labels):
		if lab:
			m |= 1 << i
	return m


def lookup_split(groups: Sequence[Tuple[int, int]], white: int) -> Tuple[int, int]:
	"""(white views predicted white, cyan views predicted cyan) for the per-value majority lookup.

	A value predicts white only when white views outnumber cyan views; a tie predicts cyan."""
	wc = cc = 0
	for m, n in groups:
		w = _popcount(m & white)
		c = n - w
		if w > c:
			wc += w
		else:
			cc += c
	return wc, cc


def block_shuffle(labels: Sequence[int], blocks: Dict[Tuple[int, int], List[int]],
                  rng: random.Random) -> List[int]:
	"""Permute whole cell label blocks among the cells that have the same number of views.

	A cell's views keep their labels together, so the null keeps the cell-level clustering of the
	real labels (white views come in blocks of one cell) and each cell keeps its view count."""
	new = list(labels)
	by_size: Dict[int, List[Tuple[int, int]]] = {}
	for key in sorted(blocks):
		by_size.setdefault(len(blocks[key]), []).append(key)
	for size in sorted(by_size):
		keys = by_size[size]
		vecs = [[labels[i] for i in blocks[k]] for k in keys]
		rng.shuffle(vecs)
		for k, vec in zip(keys, vecs):
			for i, lab in zip(blocks[k], vec):
				new[i] = lab
	return new


def _null_summary(real_best: int, null: Sequence[int], unit: str, n: int) -> Dict[str, Any]:
	ordered = sorted(null)
	at_least = sum(1 for b in null if b >= real_best)
	return {"unit": unit, "shuffles": len(null), "seed": PERM_SEED,
	        "shuffles_at_or_above_real_best": at_least,
	        "fraction": round(at_least / len(null), 6) if null else None,
	        "shuffle_best_min": ordered[0] if ordered else None,
	        "shuffle_best_median": ordered[len(ordered) // 2] if ordered else None,
	        "shuffle_best_max": ordered[-1] if ordered else None, "views": n}


def search(views: Sequence[Dict[str, Any]], labels: Sequence[int], raw_geo: bytes,
           cells: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	"""Rank every merged feature by exact lookup accuracy, then run the permutation controls.

	Two nulls, both PERM_SHUFFLES shuffles with the same seed: 'permutation' shuffles whole cell
	label blocks among cells of equal view count (the primary control); 'view_level' shuffles single
	views, which breaks the cell clustering of the real labels and is reported only for comparison."""
	n = len(labels)
	n_white = sum(labels)
	generated, feats = unique_features(views, raw_geo, cells)
	white = label_mask(labels)
	scored = []
	for f in feats:
		groups = value_groups(f["values"])
		wc, cc = lookup_split(groups, white)
		scored.append({"feature": f["name"], "aliases": f["aliases"], "distinct": f["distinct"],
		               "groups": groups, "correct": wc + cc, "white_correct": wc, "cyan_correct": cc,
		               "accuracy": round((wc + cc) / n, 6) if n else None})
	ranked = sorted(scored, key=lambda r: (-r["correct"], r["distinct"], r["feature"]))
	real_best = ranked[0]["correct"] if ranked else 0

	def best_for(mask: int) -> int:
		best = 0
		for r in scored:
			wc, cc = lookup_split(r["groups"], mask)
			if wc + cc > best:
				best = wc + cc
		return best

	blocks: Dict[Tuple[int, int], List[int]] = {}
	for i, v in enumerate(views):
		blocks.setdefault((v["x"], v["y"]), []).append(i)
	rng = random.Random(PERM_SEED)
	cell_null: List[int] = []
	top_null: List[int] = []
	for _ in range(PERM_SHUFFLES):
		m = label_mask(block_shuffle(labels, blocks, rng))
		cell_null.append(best_for(m))
		if ranked:
			wc, cc = lookup_split(ranked[0]["groups"], m)
			top_null.append(wc + cc)
	rng = random.Random(PERM_SEED)
	lab = list(labels)
	view_null = []
	for _ in range(PERM_SHUFFLES):
		rng.shuffle(lab)
		view_null.append(best_for(label_mask(lab)))
	top = []
	for r in ranked[:TOP_N]:
		top.append({k: r[k] for k in ("feature", "aliases", "accuracy", "correct", "white_correct",
		                              "cyan_correct", "distinct")})
	perfect = [r["feature"] for r in ranked if n and r["correct"] == n]
	return {"views": n, "white_views": n_white, "cyan_views": n - n_white,
	        "cells": len(blocks),
	        "majority_baseline_accuracy": round(max(n_white, n - n_white) / n, 6) if n else None,
	        "features_generated": generated, "features_unique": len(feats),
	        "layouts": ["window@o (body[(o+i) mod 1024], o 0..1023)",
	                    "stride4@o (body[(4i+o) mod 1024], o 0..1023)",
	                    "plane0..plane3 (body[256k+i], the decoder's planes)",
	                    "edge slot/door/pair per direction (decoder edge tuples)"],
	        "roles": list(ROLES), "top": top, "perfect": perfect,
	        "best_correct": real_best, "best_accuracy": round(real_best / n, 6) if n else None,
	        "permutation": _null_summary(real_best, cell_null, "cell block", n),
	        "view_level": _null_summary(real_best, view_null, "single view", n),
	        "top_feature": {"feature": ranked[0]["feature"] if ranked else None,
	                        "distinct": ranked[0]["distinct"] if ranked else None,
	                        "null": _null_summary(real_best, top_null, "cell block, top feature alone", n)}}


def feature_mapping(name: str, views: Sequence[Dict[str, Any]], raw_geo: bytes,
                    cells: Sequence[Dict[str, Any]]) -> Optional[List[int]]:
	"""The feature's value per view (None if the name is not produced)."""
	for n, vals in iter_features(views, raw_geo, cells, wanted={name}):
		return vals
	return None


def consistency(name: str, key: str, explore_views: Sequence[Dict[str, Any]], explore_geo: Dict[str, Any],
                others: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	"""Apply the explore1 value -> colour map of a feature to every other survey.

	explore_views are the explore1 views labelled under key. The map is the explore1 majority colour
	per value (a perfect feature has one colour per value). A covered view of another survey is a
	labelled view whose feature value occurs in the explore1 map. Consistent: no covered view is
	mispredicted, and at least one view is covered."""
	vals = feature_mapping(name, explore_views, explore_geo["raw_geo"], explore_geo["cells"])
	if vals is None:
		raise Refusal(f"feature {name} is not produced")
	by_value: Dict[int, Counter] = {}
	for v, view in zip(vals, explore_views):
		by_value.setdefault(v, Counter())[label_of(view, key)] += 1
	mapping = {v: min(c, key=lambda k: (-c[k], k)) for v, c in by_value.items()}
	rows = []
	for s in others:
		sv = feature_mapping(name, s["views"], s["raw_geo"], s["cells"])
		covered = wrong = 0
		for val, view in zip(sv, s["views"]):
			lab = label_of(view, key)
			if lab not in LABEL_COLOURS or val not in mapping:
				continue
			covered += 1
			if lab != mapping[val]:
				wrong += 1
		rows.append({"survey": s["survey"], "covered_views": covered, "mismatched_views": wrong})
	return {"feature": name, "labelling": key, "surveys": rows,
	        "consistent": all(r["mismatched_views"] == 0 for r in rows)
	        and sum(r["covered_views"] for r in rows) > 0}


# ---------------------------------------------------------------------------
# Tabulations
# ---------------------------------------------------------------------------

def colour_counts(views: Sequence[Dict[str, Any]]) -> Dict[str, int]:
	c = Counter(str(v["sky"]["colour"]) for v in views)
	return {k: c[k] for k in sorted(c, key=int)}


def by_facing(views: Sequence[Dict[str, Any]]) -> Dict[str, Dict[str, int]]:
	out: Dict[str, Dict[str, int]] = {}
	for v in views:
		key = pvg.FACE_NAME[v["facing"]]
		out.setdefault(key, {})
		col = str(v["sky"]["colour"])
		out[key][col] = out[key].get(col, 0) + 1
	return {k: {c: out[k][c] for c in sorted(out[k], key=int)} for k in sorted(out)}


def xy_check(views: Sequence[Dict[str, Any]], key: str = "mode") -> Dict[str, Any]:
	"""Is the colour a function of (x, y) alone? Also: do repeated visits of one pose agree?

	Views with no label under key (row0 not flat) are left out."""
	by_xy: Dict[Tuple[int, int], List[Tuple[int, int]]] = {}
	by_pose: Dict[Tuple[int, int, int], List[int]] = {}
	for v in views:
		lab = label_of(v, key)
		if lab is None:
			continue
		by_xy.setdefault((v["x"], v["y"]), []).append((v["facing"], lab))
		by_pose.setdefault((v["x"], v["y"], v["facing"]), []).append(lab)
	multi = {k: v for k, v in by_xy.items() if len(v) > 1}
	conflicts = sorted(k for k, v in multi.items() if len({c for _, c in v}) > 1)
	pose_conflicts = sorted(k for k, v in by_pose.items() if len(set(v)) > 1)
	return {"cells": len(by_xy), "cells_with_repeats": len(multi),
	        "function_of_xy": not conflicts,
	        "xy_conflicts": [list(k) for k in conflicts],
	        "repeat_poses": sum(1 for v in by_pose.values() if len(v) > 1),
	        "pose_conflicts": [list(k) for k in pose_conflicts]}


def xy_table(views: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
	"""One row per (x, y): colour per facing ('-' for a facing not visited)."""
	rows: Dict[Tuple[int, int], Dict[str, str]] = {}
	for v in views:
		row = rows.setdefault((v["x"], v["y"]), {})
		row[pvg.FACE_NAME[v["facing"]]] = str(v["sky"]["colour"])
	out = []
	for (x, y) in sorted(rows, key=lambda k: (k[1], k[0])):
		row = rows[(x, y)]
		out.append({"x": x, "y": y, **{f: row.get(f, "-") for f in ("N", "E", "S", "W")}})
	return out


def white_runs(views: Sequence[Dict[str, Any]], key: str) -> List[Tuple[int, int]]:
	"""[(first seq, last seq)] of runs of consecutive seq numbers whose sky colour is white."""
	runs: List[Tuple[int, int]] = []
	for v in views:
		if label_of(v, key) != WHITE:
			continue
		if runs and runs[-1][1] == v["seq"] - 1:
			runs[-1] = (runs[-1][0], v["seq"])
		else:
			runs.append((v["seq"], v["seq"]))
	return runs


def explorer_facts(explore: Dict[str, Any], views: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	"""Explorer record facts, each matched to the views at its (x, y, facing)."""
	at: Dict[Tuple[int, int, int], List[int]] = {}
	for v in views:
		at.setdefault((v["x"], v["y"], v["facing"]), []).append(v["seq"])

	def match(x: int, y: int, f: int) -> List[int]:
		return at.get((x, y, f), [])

	events = []
	for e in explore.get("events") or []:
		if not isinstance(e, dict):
			continue
		x, y, f = e.get("x"), e.get("y"), e.get("facing")
		seqs = match(x, y, f) if all(isinstance(t, int) for t in (x, y, f)) else []
		events.append({"event": e.get("event"), "x": x, "y": y, "facing": f, "n": e.get("n"),
		               "matched_seqs": seqs})
	locked = []
	for d in explore.get("locked_doors") or []:
		if isinstance(d, list) and len(d) == 3:
			locked.append({"x": d[0], "y": d[1], "facing": d[2], "matched_seqs": match(*d)})
	anomaly = explore.get("anomaly")
	anom = None
	if isinstance(anomaly, dict):
		anom = {"description": anomaly.get("description"),
		        "last_positions": [{"x": p.get("x"), "y": p.get("y"), "facing": p.get("facing"),
		                            "matched_seqs": match(p.get("x"), p.get("y"), p.get("facing"))}
		                           for p in anomaly.get("last_positions") or [] if isinstance(p, dict)]}
	runs: Dict[str, List[Dict[str, Any]]] = {}
	for key, _text in LABELLINGS:
		runs[key] = []
		for a, b in white_runs(views, key):
			before = [e for e in events if e["matched_seqs"] and min(e["matched_seqs"]) < a]
			before.sort(key=lambda e: min(e["matched_seqs"]))
			inside = [f"{e['event']} n={e['n']}" for e in events
			          if e["matched_seqs"] and any(a <= s <= b for s in e["matched_seqs"])]
			runs[key].append({"first_seq": a, "last_seq": b, "views": b - a + 1,
			                  "events_matched_before_first_seq": [
			                      {"event": e["event"], "n": e["n"], "x": e["x"], "y": e["y"],
			                       "facing": e["facing"], "matched_seqs": e["matched_seqs"]} for e in before],
			                  "events_matched_inside_run": inside})
	edges = {}
	for e in explore.get("edges") or []:
		if isinstance(e, list) and len(e) == 4:
			edges[(e[0], e[1], e[2])] = e[3]
	return {"events": events, "locked_doors": locked, "anomaly": anom,
	        "retry_events": len(explore.get("retry_events") or []),
	        "area_change": explore.get("area_change"), "status": explore.get("status"),
	        "white_runs": runs, "explorer_edges": len(edges),
	        "view_edges": {str(v["seq"]): edges.get((v["x"], v["y"], v["facing"]))
	                       for v in views if (v["x"], v["y"], v["facing"]) in edges}}


# ---------------------------------------------------------------------------
# Output location and the run
# ---------------------------------------------------------------------------

def _is_within(child: Path, parent: Path) -> bool:
	try:
		child.relative_to(parent)
		return True
	except ValueError:
		return False


def check_out(out: Path, install: Path, surveys_dir: Path, folders: Sequence[str]) -> Path:
	"""Refuse unless OUT has an ancestor named data and sits outside the install and every survey."""
	resolved = out.resolve()
	if "data" not in [p.name for p in resolved.parents]:
		raise Refusal(f"refusing to write outputs: {out.name} has no ancestor folder named data")
	if _is_within(resolved, install.resolve()):
		raise Refusal("refusing to write outputs inside the install folder")
	for f in folders:
		if _is_within(resolved, (surveys_dir / f).resolve()):
			raise Refusal(f"refusing to write outputs inside survey folder {f}")
	return resolved


def descriptor_table(views: Sequence[Dict[str, Any]], raw_geo: bytes) -> List[Dict[str, Any]]:
	"""Views by the party cell's plane-2 descriptor byte, with the row-0 and mode colours seen there."""
	body = raw_geo[2:]
	c: Counter = Counter()
	for v in views:
		c[(body[2 * PLANE + v["y"] * GRID_W + v["x"]], str(v["sky"]["row0"]), v["sky"]["colour"])] += 1
	return [{"plane2": k[0], "row0": k[1], "mode": k[2], "views": n} for k, n in sorted(c.items())]


def same_block_cells(loaded: Dict[str, Dict[str, Any]], folders: Sequence[str]) -> List[Dict[str, Any]]:
	"""Cells visited by two surveys on the same GEO block: the sky colours each survey saw there."""
	out = []
	for i, a in enumerate(folders):
		for b in folders[i + 1:]:
			sa, sb = loaded[a], loaded[b]
			if sa["geo_block"] != sb["geo_block"]:
				continue
			ca: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
			cb: Dict[Tuple[int, int], List[Dict[str, Any]]] = {}
			for v in sa["views"]:
				ca.setdefault((v["x"], v["y"]), []).append(v)
			for v in sb["views"]:
				cb.setdefault((v["x"], v["y"]), []).append(v)
			for cell in sorted(set(ca) & set(cb), key=lambda k: (k[1], k[0])):
				row0a = sorted({str(v["sky"]["row0"]) for v in ca[cell]})
				row0b = sorted({str(v["sky"]["row0"]) for v in cb[cell]})
				moda = sorted({v["sky"]["colour"] for v in ca[cell]})
				modb = sorted({v["sky"]["colour"] for v in cb[cell]})
				out.append({"geo_block": sa["geo_block"], "a": a, "b": b, "x": cell[0], "y": cell[1],
				            "a_row0": row0a, "b_row0": row0b, "a_mode": moda, "b_mode": modb,
				            "row0_agrees": row0a == row0b})
	return out


def _survey_entry(s: Dict[str, Any], plan_surveys: Dict[str, Any]) -> Dict[str, Any]:
	views = s["views"]
	labelled: Dict[str, List[Dict[str, Any]]] = {}
	searches: Dict[str, Optional[Dict[str, Any]]] = {}
	for key, _text in LABELLINGS:
		lab = [v for v in views if label_of(v, key) in LABEL_COLOURS]
		labelled[key] = lab
		both = any(label_of(v, key) == WHITE for v in lab) and any(label_of(v, key) == CYAN for v in lab)
		searches[key] = None
		if both:
			labels = [LABEL_COLOURS[label_of(v, key)] for v in lab]
			searches[key] = search(lab, labels, s["raw_geo"], s["cells"])
			searches[key]["labelled_seqs"] = [v["seq"] for v in lab]
	entry: Dict[str, Any] = {
		"survey": s["survey"], "area": s["area"], "wd_sets": s["wd_sets"], "spill": s["spill"],
		"geo_block": s["geo_block"], "geo_body_sha256": s["geo_body_sha256"],
		"views": len(views), "colours": colour_counts(views),
		"row0_colours": {k: n for k, n in sorted(Counter(
			str(v["sky"]["row0"]) for v in views).items(), key=lambda kv: kv[0])},
		"labelled": {key: {"views": len(labelled[key]),
		                   "white": sum(1 for v in labelled[key] if label_of(v, key) == WHITE),
		                   "cyan": sum(1 for v in labelled[key] if label_of(v, key) == CYAN)}
		             for key, _t in LABELLINGS},
		"flat": sum(1 for v in views if v["sky"]["flat"]),
		"non_flat": sum(1 for v in views if not v["sky"]["flat"]),
		"by_facing": by_facing(views), "xy": xy_check(views), "xy_row0": xy_check(views, "row0"),
		"explorer": explorer_facts(s["explore"], views),
		"search": searches,
		"plane2": descriptor_table(views, s["raw_geo"]),
	}
	plan_surveys[s["survey"]] = s
	return entry


def run(surveys_dir: Path, install: Path, plan=SURVEY_PLAN) -> Dict[str, Any]:
	"""Measure and search every survey in the plan. Writes nothing."""
	folders = [p[0] for p in plan]
	missing = [f for f in folders if not (surveys_dir / f).is_dir()]
	if missing:
		raise Refusal(f"survey folders missing under {surveys_dir.name}: {', '.join(missing)}")
	loaded: Dict[str, Dict[str, Any]] = {}
	entries = []
	for folder, area, wd, spill in plan:
		s = load_survey(surveys_dir, install, folder, area, wd, spill)
		entries.append(_survey_entry(s, loaded))
	candidates: List[Dict[str, Any]] = []
	perfect: Dict[str, List[str]] = {}
	e1 = next((e for e in entries if e["survey"] == "explore1"), None)
	if e1 is not None:
		explore1 = loaded["explore1"]
		others = [loaded[f] for f in folders if f != "explore1"]
		for key, _text in LABELLINGS:
			s1 = e1["search"][key]
			perfect[key] = s1["perfect"] if s1 is not None else []
			lab = [v for v in explore1["views"] if label_of(v, key) in LABEL_COLOURS]
			for name in perfect[key]:
				candidates.append(consistency(name, key, lab, explore1, others))
	per_labelling = {}
	for key, text in LABELLINGS:
		winners = [c["feature"] for c in candidates if c["labelling"] == key and c["consistent"]]
		per_labelling[key] = {"text": text, "perfect_explore1": perfect.get(key, []),
		                      "candidates": winners,
		                      "conclusion": (CANDIDATE_PREFIX + ", ".join(winners) + f" ({key} labels)")
		                      if winners else NO_SEPARATING}
	all_winners = [f"{c['feature']} ({c['labelling']} labels)" for c in candidates if c["consistent"]]
	conclusion = (CANDIDATE_PREFIX + ", ".join(all_winners)) if all_winners else NO_SEPARATING
	view_rows = []
	for s in (loaded[f] for f in folders):
		for v in s["views"]:
			view_rows.append({"survey": s["survey"], "seq": v["seq"], "area": s["area"],
			                  "geo_block": s["geo_block"], "x": v["x"], "y": v["y"],
			                  "facing": pvg.FACE_NAME[v["facing"]], "ceiling_colour": v["sky"]["colour"],
			                  "row0_colour": v["sky"]["row0"], "share": v["sky"]["share"],
			                  "flat": v["sky"]["flat"], "distinct": v["sky"]["distinct"]})
	return {"entries": entries, "views": view_rows, "candidates": candidates, "conclusion": conclusion,
	        "same_block": same_block_cells(loaded, folders),
	        "per_labelling": per_labelling,
	        "xy_table_explore1": xy_table(loaded["explore1"]["views"]) if e1 is not None else [],
	        "explore1_views": ([{"seq": v["seq"], "x": v["x"], "y": v["y"], "facing": pvg.FACE_NAME[v["facing"]],
	                             "colour": v["sky"]["colour"], "row0": v["sky"]["row0"], "flat": v["sky"]["flat"]}
	                            for v in loaded["explore1"]["views"]] if e1 is not None else [])}


def build_report(result: Dict[str, Any], plan) -> Dict[str, Any]:
	totals = Counter()
	for e in result["entries"]:
		for k, n in e["colours"].items():
			totals[k] += n
	return {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"observation_only": True, "playable": False, "binds_wall_slot": False,
		"statement": STATEMENT,
		"plan": [{"survey": f, "area": a, "wd_sets": {str(s): w[s - 1] for s in (1, 2, 3)}, "spill": sp}
		         for f, a, w, sp in plan],
		"constants": {"sky_view_rows": SKY_VIEW_ROWS, "sky_pixels": SKY_PIXELS, "white": WHITE, "cyan": CYAN,
		              "permutation_shuffles": PERM_SHUFFLES, "permutation_seed": PERM_SEED, "top_n": TOP_N},
		"surveys": result["entries"],
		"colour_totals": {k: totals[k] for k in sorted(totals, key=int)},
		"views": result["views"],
		"explore1": {"xy_table": result["xy_table_explore1"], "views": result["explore1_views"]},
		"candidates": result["candidates"],
		"same_block": result["same_block"],
		"per_labelling": result["per_labelling"],
		"conclusion": result["conclusion"],
		"notes": list(NOTES),
	}


def _dash(v: Any) -> str:
	return "-" if v is None else str(v)


def render_markdown(rep: Dict[str, Any]) -> str:
	lines = [
		"# Pool of Radiance view: sky (ceiling) colour probe (observation-only)",
		"",
		f"Status: {rep['status']}. playable: false, observation_only: true, binds_wall_slot: false.",
		"",
		rep["statement"],
		"",
		f"Conclusion: {rep['conclusion']}",
		"",
	]
	for key, text in LABELLINGS:
		pl = rep["per_labelling"][key]
		lines.append(f"- {key} labels ({text}): {pl['conclusion']}; perfect explore1 separators: "
		             f"{len(pl['perfect_explore1'])}.")
	lines += [
		"",
		"## Sky colour per survey",
		"",
		"mode = the spec's measure (most common colour of the top five cell rows). row0 = the colour of the top pixel row, "
		"when that row is one colour (a dash = not flat).",
		"",
		"| survey | area | GEO block | views | mode colours (EGA index: views) | row0 colours | flat (5 rows) | non-flat | function of (x,y): mode | function of (x,y): row0 |",
		"|---|---:|---|---:|---|---|---:|---:|---|---|",
	]
	for e in rep["surveys"]:
		cols = ", ".join(f"{k}: {n}" for k, n in e["colours"].items()) or "none"
		r0 = ", ".join(f"{k}: {n}" for k, n in e["row0_colours"].items()) or "none"
		lines.append(f"| {e['survey']} | {e['area']} | {e['geo_block']} | {e['views']} | {cols} | {r0} | "
		             f"{e['flat']} | {e['non_flat']} | {'yes' if e['xy']['function_of_xy'] else 'no'} | "
		             f"{'yes' if e['xy_row0']['function_of_xy'] else 'no'} |")
	lines += ["", "## Labelled views (white and cyan) per labelling", "",
	          "| survey | mode: views (white, cyan) | row0: views (white, cyan) |", "|---|---|---|"]
	for e in rep["surveys"]:
		m, r = e["labelled"]["mode"], e["labelled"]["row0"]
		lines.append(f"| {e['survey']} | {m['views']} ({m['white']}, {m['cyan']}) | {r['views']} ({r['white']}, {r['cyan']}) |")
	lines += ["", "## Colour by facing (mode)", "", "| survey | facing | colours |", "|---|---|---|"]
	for e in rep["surveys"]:
		for f, cols in e["by_facing"].items():
			lines.append(f"| {e['survey']} | {f} | " + ", ".join(f"{k}: {n}" for k, n in cols.items()) + " |")
	lines += ["", "## (x,y) and repeats (mode)", "",
	          "| survey | cells | cells with repeats | repeat poses | function of (x,y) | (x,y) with conflicting colours |",
	          "|---|---:|---:|---:|---|---|"]
	for e in rep["surveys"]:
		x = e["xy"]
		conf = " ".join(f"({a},{b})" for a, b in x["xy_conflicts"]) or "none"
		lines.append(f"| {e['survey']} | {x['cells']} | {x['cells_with_repeats']} | {x['repeat_poses']} | "
		             f"{'yes' if x['function_of_xy'] else 'no'} | {conf} |")
	lines += ["", "## explore1 by (x,y): colour per facing (a dash = not visited)", "",
	          "| x | y | N | E | S | W |", "|---:|---:|---|---|---|---|"]
	lines += [f"| {r['x']} | {r['y']} | {r['N']} | {r['E']} | {r['S']} | {r['W']} |" for r in rep["explore1"]["xy_table"]]
	lines += ["", "## explore1 in explorer (seq) order", "",
	          "| seq | x | y | facing | mode colour | row0 colour | flat (5 rows) |", "|---:|---:|---:|---|---:|---:|---|"]
	lines += [f"| {v['seq']} | {v['x']} | {v['y']} | {v['facing']} | {v['colour']} | "
	          f"{v['row0'] if v['row0'] is not None else '-'} | {'yes' if v['flat'] else 'no'} |"
	          for v in rep["explore1"]["views"]]
	lines += ["", "## Feature search", ""]
	for key, text in LABELLINGS:
		lines += [f"### Labelling: {key} ({text})", ""]
		for e in rep["surveys"]:
			s = e["search"][key]
			if s is None:
				lines.append(f"- {e['survey']}: search not run (one colour, or no labelled views).")
				continue
			p = s["permutation"]
			lines += [f"#### {e['survey']}", "",
			          f"{s['views']} labelled views ({s['white_views']} white, {s['cyan_views']} cyan); majority baseline "
			          f"{s['majority_baseline_accuracy']}. Features generated {s['features_generated']}, merged to "
			          f"{s['features_unique']} distinct vectors. Perfect separators: {len(s['perfect'])}."
			          + (" The minority class has fewer than 5 views, so perfect separators here are not informative."
			             if min(s["white_views"], s["cyan_views"]) < 5 else ""),
			          "",
			          "| rank | feature | aliases | accuracy | correct | white right | cyan right | distinct values |",
			          "|---:|---|---:|---:|---:|---:|---:|---:|"]
			for i, t in enumerate(s["top"], 1):
				lines.append(f"| {i} | {t['feature']} | {len(t['aliases'])} | {t['accuracy']} | {t['correct']} | "
				             f"{t['white_correct']} | {t['cyan_correct']} | {t['distinct']} |")
			v = s["view_level"]
			lines += ["",
			          f"Permutation control ({p['unit']} shuffles, {p['shuffles']}, seed {p['seed']}): "
			          f"{p['shuffles_at_or_above_real_best']} of {p['shuffles']} shuffles reach the real best "
			          f"(fraction {p['fraction']}). Shuffle best: min {p['shuffle_best_min']}, median "
			          f"{p['shuffle_best_median']}, max {p['shuffle_best_max']} correct of {s['views']}.",
			          f"For comparison, single-view shuffles (which break the cell clustering): "
			          f"{v['shuffles_at_or_above_real_best']} of {v['shuffles']} reach the real best "
			          f"(fraction {v['fraction']}; shuffle best max {v['shuffle_best_max']}).",
			          f"Top feature alone ({s['top_feature']['feature']}, {s['top_feature']['distinct']} distinct values), "
			          f"cell-block shuffles: {s['top_feature']['null']['shuffles_at_or_above_real_best']} of "
			          f"{s['top_feature']['null']['shuffles']} reach its real score "
			          f"(fraction {s['top_feature']['null']['fraction']}).",
			          ""]
	lines += ["## Same GEO block, same cell, different surveys (row0 and mode colours)", ""]
	if not rep["same_block"]:
		lines.append("No two surveys share a GEO block.")
	else:
		lines += ["| GEO block | cell (x,y) | survey A row0 | survey B row0 | row0 agrees | survey A mode | survey B mode |",
		          "|---|---|---|---|---|---|---|"]
		for r in rep["same_block"]:
			lines.append(f"| {r['geo_block']} | ({r['x']},{r['y']}) | {','.join(r['a_row0'])} ({r['a']}) | "
			             f"{','.join(r['b_row0'])} ({r['b']}) | {'yes' if r['row0_agrees'] else 'no'} | "
			             f"{','.join(str(c) for c in r['a_mode'])} | {','.join(str(c) for c in r['b_mode'])} |")
	lines += ["", "## Plane-2 descriptor byte of the party cell vs colour (explore1 and each survey)", "",
	          "| survey | plane2 | row0 | mode | views |", "|---|---:|---|---:|---:|"]
	for e in rep["surveys"]:
		for r in e["plane2"]:
			lines.append(f"| {e['survey']} | {r['plane2']} | {r['row0'] if r['row0'] != 'None' else '-'} | {r['mode']} | {r['views']} |")
	lines += ["", "## Candidates (explore1 perfect separators, checked on every synthetic survey)", ""]
	if not rep["candidates"]:
		lines.append("No feature separates every explore1 view exactly, under either labelling.")
	else:
		lines += ["| labelling | feature | consistent | surveys: covered views / mismatched views |",
		          "|---|---|---|---|"]
		for c in rep["candidates"]:
			cov = "; ".join(f"{r['survey']} {r['covered_views']}/{r['mismatched_views']}" for r in c["surveys"])
			lines.append(f"| {c['labelling']} | {c['feature']} | {'yes' if c['consistent'] else 'no'} | {cov} |")
	lines += ["", "## Game state: explorer events and white runs (explore1)", ""]
	ex = next((e["explorer"] for e in rep["surveys"] if e["survey"] == "explore1"), None)
	if ex is not None:
		lines += ["| event | n | x | y | facing | views at that position (seq) |", "|---|---:|---:|---:|---|---|"]
		for e in ex["events"]:
			pos = [_dash(e[k]) for k in ("x", "y")]
			face = _dash(pvg.FACE_NAME.get(e["facing"], e["facing"]) if e["facing"] is not None else None)
			lines.append(f"| {e['event']} | {_dash(e['n'])} | {pos[0]} | {pos[1]} | {face} | "
			             f"{', '.join(str(s) for s in e['matched_seqs']) or '-'} |")
		locked = "; ".join(f"({d['x']},{d['y']}) facing {pvg.FACE_NAME.get(d['facing'], d['facing'])}"
		                   f" at seq {', '.join(str(s) for s in d['matched_seqs']) or '-'}"
		                   for d in ex["locked_doors"]) or "none"
		lines += ["", f"Locked doors: {locked}.",
		          f"Retry events: {ex['retry_events']}. Area change: {ex['area_change'] or 'none'}. "
		          f"Explorer status: {ex['status']}."]
		if ex["anomaly"]:
			pos = "; ".join(f"({p['x']},{p['y']}) facing {pvg.FACE_NAME.get(p['facing'], p['facing'])} seq "
			                f"{', '.join(str(s) for s in p['matched_seqs']) or '-'}" for p in ex["anomaly"]["last_positions"])
			lines.append(f"Anomaly: {ex['anomaly']['description']}. Last positions: {pos}.")
		for key, text in LABELLINGS:
			lines += ["", f"White runs ({key} labels):", "",
			          "| white run (seq) | views | events matched before the run (latest first) | events matched inside the run |",
			          "|---|---:|---|---|"]
			for r in ex["white_runs"][key]:
				before = "; ".join(f"{b['event']} n={b['n']} at ({b['x']},{b['y']}) facing "
				                    f"{pvg.FACE_NAME.get(b['facing'], b['facing'])} seq {', '.join(str(s) for s in b['matched_seqs'])}"
				                    for b in reversed(r["events_matched_before_first_seq"])) or "none"
				inside = "; ".join(r["events_matched_inside_run"]) or "none"
				lines.append(f"| {r['first_seq']}-{r['last_seq']} | {r['views']} | {before} | {inside} |")
	lines += ["", "## Notes", ""] + [f"- {n}" for n in rep["notes"]] + ["", rep["statement"], ""]
	return "\n".join(lines)


def write_outputs(rep: Dict[str, Any], out: Path) -> List[Path]:
	out.mkdir(parents=True, exist_ok=True)
	jp = out / JSON_NAME
	mp = out / MD_NAME
	jp.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	mp.write_text(render_markdown(rep) + "\n", encoding="utf-8", newline="\n")
	return [jp, mp]


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance POOLRAD folder; read-only")
	ap.add_argument("--surveys", type=Path, required=True, help="folder holding the captured survey folders; read-only")
	ap.add_argument("--out", type=Path, required=True,
	                help="output folder; must have an ancestor folder named data, outside the install and the surveys")
	args = ap.parse_args(argv)
	try:
		folders = [p[0] for p in SURVEY_PLAN]
		out = check_out(args.out, args.install, args.surveys, folders)
		result = run(args.surveys, args.install)
		rep = build_report(result, SURVEY_PLAN)
		paths = write_outputs(rep, out)
	except (Refusal, pvg.Refusal, pvt.PorViewError, pm.PorMapError, OSError, ValueError) as exc:
		print(f"por_ceiling_probe: refused: {exc}", file=sys.stderr)
		return 2
	t = rep["colour_totals"]
	print(f"por_ceiling_probe: {len(rep['surveys'])} surveys, {len(rep['views'])} views; sky colours "
	      + ", ".join(f"{k}: {n}" for k, n in t.items())
	      + f"; observation only, playable: false")
	print(f"por_ceiling_probe: {rep['conclusion']}")
	for p in paths:
		print(f"por_ceiling_probe: wrote {p.name}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
