#!/usr/bin/env python3
"""Status: OBSERVATION-ONLY HYPOTHESIS CHECK. Binds no wall slot; playable: false.

A tiny explicit model of the background that tools/por_render_view.py LEARNS per survey
(H4), checked against the same captured views. This is a HYPOTHESIS CHECK, not an
independent prediction: the model was written from the learned rows of the ten surveys
below, and the same views are then used to score it.

Structure of the model (the hypothesis)
  * view rows 0..4 (the sky): every pixel is the sky colour.
  * view row 5 (the stripe): 8 pixel rows of 8 pixels, top to bottom:
        pixel rows 0-2  sky colour
        pixel row  3    horizon_line colour (a single line)
        pixel rows 4-5  band colour
        pixel rows 6-7  floor colour
  * view rows 6..10 (the floor): every pixel is the floor colour.
  Free parameter per survey: the sky colour only. horizon_line, band and floor are
  the same in every survey observed here, so they are keyword parameters with those
  observed values as defaults, not fitted per survey. The model is a description of
  the learned rows; the sky colour is whatever best reproduces them.

What it does
  * model_background(sky, horizon_line=15, band=7, floor=6) -> 11 rows of 64 EGA indices.
  * best_sky(learned) searches sky 0..15 for the model that differs least from a learned
    table (count of differing pixels out of 11 x 64).
  * For each of the ten captured surveys (folders under --surveys, named as in SURVEYS):
    loads the survey with tools/por_render_view.load_inputs, learns the background with
    learn_background, finds the best sky, and re-scores every captured view with the
    model background (score_view) and with the learned background. The learned-background
    score is cross-checked against run() of the renderer.
  * Writes OUT/background-model.json (schema openua.por-background-model v1) and .md.
    Output must sit under a folder named data and outside the install; nothing is
    written to the install.

NOT CLAIMED
  * That the game draws the background this way. The sky colour is not explained by any
    data field checked here (see the "correlation" entry of the report; one area differs,
    so no correlation can be tested).
  * That the model is a rule. A match on a survey is evidence for the model on that
    survey only; it is scored on the views it was derived from.

Usage
  python tools/por_background_model.py --install "G:/Games/Pool of Radiance/POOLRAD" \\
      --surveys data/work/por-survey --out data/work/por-background-model

Exit codes: 0 ok; 2 refused (bad output place, missing survey folder, bad inputs).
Output is deterministic: sorted keys, no timestamps, no absolute paths. Stdlib only, plus
the renderer and the modules it imports.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_map as pm
import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_tiles as pvt

SCHEMA = "openua.por-background-model"
SCHEMA_VERSION = 1
STATUS = "observation-only-hypothesis-check"
TOOL = "tools/por_background_model.py"
JSON_NAME = "background-model.json"
MD_NAME = "background-model.md"

CELLS = prv.CELLS                    # 11 view rows
CELL = prv.CELL                      # 8 pixels per cell side
PIXELS = prv.PIXELS                  # 64 pixels per cell
MAX_COLOUR = 15                      # EGA index range 0..15

SKY_VIEW_ROWS = 5                    # view rows 0..4 are flat sky
STRIPE_VIEW_ROW = 5                  # view row 5 holds the stripe
FLOOR_VIEW_ROWS = CELLS - SKY_VIEW_ROWS - 1   # view rows 6..10 are flat floor
SKY_PIXEL_ROWS = 3                   # stripe pixel rows 0-2 are sky
HORIZON_PIXEL_ROW = 3                # stripe pixel row 3 is the horizon line
BAND_PIXEL_ROWS = 2                  # stripe pixel rows 4-5
FLOOR_PIXEL_ROWS = 2                 # stripe pixel rows 6-7
DEFAULT_HORIZON = 15
DEFAULT_BAND = 7
DEFAULT_FLOOR = 6

# The ten captured surveys: (folder under --surveys, area, (set-1, set-2, set-3) WALLDEF
# blocks, wd_spill). Taken from the renderer's own reports (data/work/por-survey/
# render-*.json, inputs.wallsets and inputs.wd_spill) and the area-5 spill note in
# docs/por-m2-first-view-analysis.md. The three area-2 folders share one WALLDEF set tuple.
SURVEYS: Tuple[Tuple[str, int, Tuple[int, int, int], bool], ...] = (
	("synth-a-GEO2_9", 2, (2, 4, 1), False),
	("synth-a-GEO2_15", 2, (2, 4, 1), False),
	("synth-a-GEO2_20", 2, (2, 4, 1), False),
	("synth-area1-GEO1_18", 1, (1, 3, 5), False),
	("synth-area3-GEO3_14", 3, (1, 3, 5), False),
	("synth-area4-GEO4_21", 4, (1, 5, 9), False),
	("synth-area5-GEO5_4", 5, (24, 24, 1), True),
	("synth-area6-GEO6_1", 6, (2, 6, 6), False),
	("synth-area7-GEO7_17", 7, (7, 8, 23), False),
	("synth-area8-GEO8_16", 8, (9, 20, 23), False),
)


class Refusal(pvg.Refusal):
	"""A named refusal (exit 2)."""


# --------------------------------------------------------------------------
# The model
# --------------------------------------------------------------------------

def _check_colour(name: str, value: Any) -> None:
	if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_COLOUR:
		raise ValueError(f"{name} must be an EGA index 0..{MAX_COLOUR} (int), got {value!r}")


def model_background(sky: int, horizon_line: int = DEFAULT_HORIZON, band: int = DEFAULT_BAND,
                     floor: int = DEFAULT_FLOOR) -> List[List[int]]:
	"""The 11 x 64 background table of the hypothesis (see the module docstring).

	Rows 0..4 flat sky; row 5 = sky x3 pixel rows, horizon_line x1, band x2, floor x2
	(8 pixels per pixel row); rows 6..10 flat floor. Every argument is an EGA index 0..15;
	anything else (a bool, a float, a string, an out-of-range int) raises ValueError.
	Returns fresh lists on every call."""
	_check_colour("sky", sky)
	_check_colour("horizon_line", horizon_line)
	_check_colour("band", band)
	_check_colour("floor", floor)
	stripe = ([sky] * (SKY_PIXEL_ROWS * CELL) + [horizon_line] * CELL
	          + [band] * (BAND_PIXEL_ROWS * CELL) + [floor] * (FLOOR_PIXEL_ROWS * CELL))
	rows = [[sky] * PIXELS for _ in range(SKY_VIEW_ROWS)]
	rows.append(stripe)
	rows.extend([floor] * PIXELS for _ in range(FLOOR_VIEW_ROWS))
	prv._check_background(rows)
	return rows


def differing_pixels(a: Sequence[Sequence[int]], b: Sequence[Sequence[int]]) -> int:
	"""Number of differing pixels between two 11 x 64 tables."""
	return sum(1 for ra, rb in zip(a, b) for x, y in zip(ra, rb) if x != y)


def best_sky(learned: Sequence[Sequence[int]]) -> Dict[str, Any]:
	"""Search sky 0..15 for the model that differs least from a learned table.

	Returns the first best sky, every sky tied at the best count, that count, and the
	count for each sky. Other parameters are the model defaults."""
	prv._check_background(learned)
	per = [(s, differing_pixels(model_background(s), learned)) for s in range(MAX_COLOUR + 1)]
	best = min(d for _, d in per)
	ties = [s for s, d in per if d == best]
	return {"sky": ties[0], "differing_pixels": best, "ties": ties,
	        "per_sky": {str(s): d for s, d in per}}


def hex_rows(table: Sequence[Sequence[int]]) -> List[str]:
	return ["".join("%x" % p for p in row) for row in table]


# --------------------------------------------------------------------------
# Per-survey evaluation (renderer's public functions only)
# --------------------------------------------------------------------------

def _geo_header_hex(install: Path, block: str) -> str:
	raw_geo, _cells = pvg.load_geo_block(install, block)
	return raw_geo[:2].hex()


def evaluate_survey(surveys_dir: Path, install: Path, folder: str, area: int,
                    wd: Tuple[int, int, int], spill: bool) -> Dict[str, Any]:
	"""Learn, search the sky, and re-score one survey with the learned and the model background."""
	wd_sets = {1: wd[0], 2: wd[1], 3: wd[2]}
	inp = prv.load_inputs(surveys_dir / folder, install, area, wd_sets, spill)
	views, geo, tables, banks = inp["views"], inp["geo"], inp["tables"], inp["banks"]
	learned_rows = prv.learn_background(views, geo, tables)
	learned = [r["pixels"] for r in learned_rows]
	found = best_sky(learned)
	model = model_background(found["sky"])
	learned_pv = [prv.score_view(v, geo, tables, banks, learned) for v in views]
	model_pv = [prv.score_view(v, geo, tables, banks, model) for v in views]
	run_rep = prv.run(surveys_dir / folder, install, area, wd_sets, spill)
	n = len(views)
	learned_exact = sum(1 for p in learned_pv if p["exact"])
	model_exact = sum(1 for p in model_pv if p["exact"])
	diff = differing_pixels(model, learned)
	return {
		"survey": folder,
		"area": area,
		"wd_sets": {"1": wd[0], "2": wd[1], "3": wd[2]},
		"wd_spill": spill,
		"geo_block": inp["block"],
		"geo_header_hex": _geo_header_hex(install, inp["block"]),
		"views": n,
		"run_exact_views": run_rep["totals"]["exact_views"],
		"learned_exact_views": learned_exact,
		"model_exact_views": model_exact,
		"learned_rows": [{"row": r["row"], "flat": r["flat"], "colours": r["colours"],
		                  "pixels_hex": hex_rows([r["pixels"]])[0]} for r in learned_rows],
		"best_sky": found,
		"model_differing_pixels": diff,
		"model_equals_learned": diff == 0,
	}


def sky_by_area(surveys: Sequence[Dict[str, Any]]) -> Dict[str, List[int]]:
	"""Area -> sorted list of the best skies found for its surveys (one entry if they agree)."""
	by_area: Dict[int, set] = {}
	for s in surveys:
		by_area.setdefault(int(s["area"]), set()).add(int(s["best_sky"]["sky"]))
	return {str(a): sorted(by_area[a]) for a in sorted(by_area)}


def correlation_note(surveys: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	"""What the data says about the sky colour. Groups only; no cause is claimed."""
	areas_by_sky: Dict[int, set] = {}
	for s in surveys:
		areas_by_sky.setdefault(int(s["best_sky"]["sky"]), set()).add(int(s["area"]))
	groups = {str(k): sorted(v) for k, v in sorted(areas_by_sky.items())}
	geo_headers = sorted({s["geo_header_hex"] for s in surveys})
	return {
		"areas_by_sky": groups,
		"geo_header_values": geo_headers,
		"checked": ["area number", "GEO block header bytes (first two bytes)",
		            "WALLDEF set block ids"],
		"not_checked": ["outdoor/indoor", "WALLDEF header bytes"],
		"statement": ("Sky colour as listed by area. The GEO header bytes take the values listed (one value "
		              "means no variation to correlate). Only one group of areas differs from the rest, so no "
		              "correlation can be tested. No cause is claimed."),
	}


def check_out(out_dir: Path, install: Path) -> Path:
	"""Refuse unless the output folder has a parent folder named data and is outside the install."""
	resolved = out_dir.resolve()
	if "data" not in [p.name for p in resolved.parents]:
		raise Refusal(f"refusing to write outputs: {out_dir.name} has no parent folder named data")
	if _is_within(resolved, install.resolve()):
		raise Refusal("refusing to write outputs inside the install folder")
	return resolved


def _is_within(child: Path, parent: Path) -> bool:
	try:
		child.relative_to(parent)
		return True
	except ValueError:
		return False


def build_report(surveys: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	total_views = sum(s["views"] for s in surveys)
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"hypothesis": True,
		"observation_only": True,
		"playable": False,
		"binds_wall_slot": False,
		"statement": ("OBSERVATION-ONLY HYPOTHESIS CHECK. The model was derived from the learned rows of these "
		              "surveys and is scored on the same views. A match is not an independent prediction and "
		              "not a rule of the game."),
		"model": {
			"description": ("rows 0..4 flat sky; row 5 = sky x3 pixel rows, horizon_line x1, band x2, floor x2 "
			                "(8 px per pixel row); rows 6..10 flat floor"),
			"free_per_survey": ["sky"],
			"observed_constant": {"horizon_line": DEFAULT_HORIZON, "band": DEFAULT_BAND, "floor": DEFAULT_FLOOR},
		},
		"surveys": list(surveys),
		"sky_by_area": sky_by_area(surveys),
		"correlation": correlation_note(surveys),
		"totals": {
			"surveys": len(surveys),
			"views": total_views,
			"learned_exact_views": sum(s["learned_exact_views"] for s in surveys),
			"model_exact_views": sum(s["model_exact_views"] for s in surveys),
			"surveys_model_equals_learned": sum(1 for s in surveys if s["model_equals_learned"]),
		},
		"notes": [
			"learned: the background learn_background derives (H4 of tools/por_render_view.py).",
			"model: model_background(sky) with the defaults horizon_line 15, band 7, floor 6.",
			"run_exact_views: prv.run() on the same survey, as a cross-check of learned_exact_views.",
			"Sky is searched over 0..15; differing pixels are counted out of 11 x 64.",
		],
	}


def render_markdown(rep: Dict[str, Any]) -> str:
	t = rep["totals"]
	lines = [
		"# Pool of Radiance first-view background: model check (hypothesis)",
		"",
		f"Status: {rep['status']}. playable: false, binds_wall_slot: false, observation_only: true.",
		"",
		rep["statement"],
		"",
		f"Model: {rep['model']['description']}. Free per survey: sky. Observed constant in every survey: "
		f"horizon_line {DEFAULT_HORIZON}, band {DEFAULT_BAND}, floor {DEFAULT_FLOOR}.",
		"",
		"## Per survey",
		"",
		"| survey | area | WALLDEF sets | spill | GEO header | views | sky needed | differing px vs learned | "
		"equal | views matched (model) | views matched (learned) | run() exact |",
		"| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
	]
	for s in rep["surveys"]:
		ws = s["wd_sets"]
		lines.append(
			f"| {s['survey']} | {s['area']} | {ws['1']},{ws['2']},{ws['3']} | {'yes' if s['wd_spill'] else 'no'} | "
			f"{s['geo_header_hex']} | {s['views']} | {s['best_sky']['sky']} | {s['model_differing_pixels']} | "
			f"{'yes' if s['model_equals_learned'] else 'no'} | {s['model_exact_views']} | "
			f"{s['learned_exact_views']} | {s['run_exact_views']} |")
	lines += [
		"",
		f"Totals: {t['surveys']} surveys, {t['views']} views; model matches {t['model_exact_views']} views, "
		f"learned matches {t['learned_exact_views']}; model equals learned exactly on "
		f"{t['surveys_model_equals_learned']} of {t['surveys']} surveys.",
		"",
		"## Sky colour by area",
		"",
		"| area | sky (best fit) |",
		"| --- | --- |",
	]
	for area, skies in rep["sky_by_area"].items():
		lines.append(f"| {area} | {', '.join(str(x) for x in skies)} |")
	c = rep["correlation"]
	lines += [
		"",
		"Areas by sky: " + "; ".join(f"sky {k}: areas {', '.join(str(a) for a in v)}"
		                              for k, v in c["areas_by_sky"].items()) + ".",
		c["statement"],
		f"GEO header values across surveys: {', '.join(c['geo_header_values'])}.",
		f"Checked: {'; '.join(c['checked'])}. Not checked: {'; '.join(c['not_checked'])}.",
		"",
		"## Notes",
		"",
	]
	lines += [f"- {n}" for n in rep["notes"]]
	lines.append("")
	return "\n".join(lines)


def write_outputs(rep: Dict[str, Any], out_dir: Path) -> List[Path]:
	out_dir.mkdir(parents=True, exist_ok=True)
	jp = out_dir / JSON_NAME
	mp = out_dir / MD_NAME
	jp.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	mp.write_text(render_markdown(rep), encoding="utf-8", newline="\n")
	return [jp, mp]


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def run_all(surveys_dir: Path, install: Path) -> List[Dict[str, Any]]:
	missing = [f for f, _a, _w, _s in SURVEYS if not (surveys_dir / f).is_dir()]
	if missing:
		raise Refusal(f"survey folders missing under {surveys_dir.name}: {', '.join(missing)}")
	return [evaluate_survey(surveys_dir, install, f, a, w, s) for f, a, w, s in SURVEYS]


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance POOLRAD folder; read-only")
	ap.add_argument("--surveys", type=Path, required=True, help="folder holding the captured survey folders")
	ap.add_argument("--out", type=Path, required=True,
	                help="output folder; must sit under a folder named data and outside the install")
	args = ap.parse_args(argv)
	try:
		out_dir = check_out(args.out, args.install)
		surveys = run_all(args.surveys, args.install)
		rep = build_report(surveys)
		paths = write_outputs(rep, out_dir)
	except (Refusal, pvg.Refusal, pvt.PorViewError, pm.PorMapError, OSError, ValueError) as exc:
		print(f"por_background_model: refused: {exc}", file=sys.stderr)
		return 2
	t = rep["totals"]
	print(f"por_background_model: {t['surveys']} surveys, {t['views']} views; model matches {t['model_exact_views']}, "
	      f"learned matches {t['learned_exact_views']}; model equals learned on "
	      f"{t['surveys_model_equals_learned']}/{t['surveys']} surveys; observation only, playable: false")
	for p in paths:
		print(f"por_background_model: wrote {p.name}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
