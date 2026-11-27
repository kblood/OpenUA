#!/usr/bin/env python3
"""gfx_p11_dos_score.py -- score DOS screenshots against the PoR survey render (the D3 / D3b metric).

For each (screenshot, view key) pair:
  survey   the PoR survey render of the key (tools/por_render_view.py: load_inputs, learn_background,
           render_view_detail) with the area's WALLDEF sets (and spill, if the area needs it), as EGA
           indices mapped through the standard EGA palette (gfx_a2b_view_diff.EGA, ASSUME)
  scanned  the DOS pane sampled from box 56,107,232,320 (88x88, nearest centre)
  fixed    the DOS pane sampled from box 56,107,234,322 (gfx_a2b_view_diff.PANE_BOX_DOS)
  share    pixels within TOL = 30 per channel / 7744 (gfx_a2b_view_diff.match_dos)
The survey render is a MODEL of the PoR view, not a PoR capture (say so in every report).

Usage:
  python tools/gfx_p11_dos_score.py --survey data/work/por-survey/synth-area5-GEO5_4 --area 5 \
      --wd-sets 24,24,1 --spill --case "0,5,6|data/work/frua-dos-shots/T15d/13-W5r-leg1-retry.png" \
      --out data/work/gfx-T15e/scores.json
  --case "X,Y,F|PNG" may repeat. --install defaults to OPENUA_POR_INSTALL.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gfx_a2b_view_diff as a2b  # noqa: E402
import por_render_view as prv  # noqa: E402

SCANNED_BOX = (56, 107, 232, 320)
FIXED_BOX = a2b.PANE_BOX_DOS            # (56, 107, 234, 322)
PANE_PIXELS = a2b.PANE * a2b.PANE       # 7744


class Refusal(Exception):
	pass


def survey_frames(survey: Path, install: Path, area: int, wd_sets: Dict[int, Optional[int]],
                  spill: bool, keys: Sequence[Tuple[int, int, int]]) -> Dict[Tuple[int, int, int], List[List[Tuple[int, int, int]]]]:
	"""The survey render of each key, as RGB (EGA standard palette). Loads the survey once."""
	inp = prv.load_inputs(survey, install, area, wd_sets, spill)
	views = inp["views"]
	bg = [r["pixels"] for r in prv.learn_background(views, inp["geo"], inp["tables"])]
	out = {}
	for k in keys:
		frame, _cells = prv.render_view_detail(inp["geo"], k[0], k[1], k[2], inp["tables"], inp["banks"], bg)
		out[k] = [[a2b.EGA[v] if v is not None else (255, 0, 255) for v in row] for row in frame]
	return out


def score_png(png: Path, pred: List[List[Tuple[int, int, int]]]) -> Dict[str, object]:
	if not png.is_file():
		raise Refusal("screenshot not found: %s" % png)
	res: Dict[str, object] = {"png": str(png)}
	for name, box in (("scanned", SCANNED_BOX), ("fixed", FIXED_BOX)):
		cap = a2b.sample_dos(png, box)
		within = sum(1 for r in range(a2b.PANE) for c in range(a2b.PANE)
		             if all(abs(pred[r][c][k] - cap[r][c][k]) <= a2b.TOL for k in range(3)))
		res[name + "_box"] = list(box)
		res[name + "_within"] = within
		res[name + "_share"] = round(100.0 * within / PANE_PIXELS, 2)
	return res


def parse_case(text: str) -> Tuple[Tuple[int, int, int], Path]:
	try:
		key_text, png = text.split("|", 1)
		x, y, f = (int(v) for v in key_text.split(","))
	except ValueError:
		raise Refusal("--case must be X,Y,F|PNG: %r" % text)
	if f not in (0, 2, 4, 6):
		raise Refusal("facing must be 0, 2, 4 or 6: %r" % text)
	return (x, y, f), Path(png)


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--survey", type=Path, required=True)
	ap.add_argument("--install", type=Path, default=Path(os.environ.get("OPENUA_POR_INSTALL", "")))
	ap.add_argument("--area", type=int, required=True)
	ap.add_argument("--wd-sets", required=True, help="three WALLDEF blocks, e.g. 24,24,1")
	ap.add_argument("--spill", action="store_true")
	ap.add_argument("--case", action="append", required=True, help="X,Y,F|PNG (repeatable)")
	ap.add_argument("--out", type=Path, default=None)
	args = ap.parse_args(argv)
	try:
		wd = [int(v) for v in args.wd_sets.split(",")]
		if len(wd) != 3:
			raise Refusal("--wd-sets needs three values")
		wd_sets = {1: wd[0], 2: wd[1], 3: wd[2]}
		cases = [parse_case(c) for c in args.case]
		keys = sorted({k for k, _ in cases})
		frames = survey_frames(args.survey, args.install, args.area, wd_sets, args.spill, keys)
		rows = []
		for k, png in cases:
			r = score_png(png, frames[k])
			r.update(key=list(k), survey=str(args.survey), area=args.area, wd_sets=wd,
			         spill=bool(args.spill), tol=a2b.TOL, label_model="survey render (por_render_view), not a PoR capture")
			rows.append(r)
	except (Refusal, prv.Refusal) as exc:
		print("gfx_p11_dos_score: refused: %s" % exc, file=sys.stderr)
		return 2
	for r in rows:
		print("key %s  scanned %6.2f  fixed %6.2f  %s" % (tuple(r["key"]), r["scanned_share"], r["fixed_share"],
		                                              r["png"]))
	if args.out:
		args.out.parent.mkdir(parents=True, exist_ok=True)
		args.out.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8", newline="\n")
	return 0


if __name__ == "__main__":
	sys.exit(main())
