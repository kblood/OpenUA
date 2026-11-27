"""P11/D3b: the DOS-vs-survey scorer (tools/gfx_p11_dos_score.py). The real check reproduces the recorded
T15d numbers (data/work/gfx-T15d/scores.json); it skips when the recorded survey or screenshots are absent."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_p11_dos_score as sc  # noqa: E402

POR = os.environ.get("OPENUA_POR_INSTALL", "")


def test_boxes_and_pane_size_are_the_recorded_ones():
	assert sc.SCANNED_BOX == (56, 107, 232, 320)
	assert sc.FIXED_BOX == (56, 107, 234, 322)
	assert sc.PANE_PIXELS == 88 * 88


def test_case_argument_is_checked():
	assert sc.parse_case("0,5,6|x.png") == ((0, 5, 6), Path("x.png"))
	for bad in ("0,5|x.png", "0,5,5|x.png", "a,b,6|x.png", "0,5,6"):
		with pytest.raises(sc.Refusal):
			sc.parse_case(bad)


@pytest.mark.skipif(not (POR and Path(POR, "POOLRAD").is_dir()), reason="needs OPENUA_POR_INSTALL")
def test_reproduces_recorded_t15d_numbers():
	rec = ROOT / "data" / "work" / "gfx-T15d" / "scores.json"
	if not rec.is_file():
		pytest.skip("recorded T15d scores not present")
	doc = json.loads(rec.read_text(encoding="utf-8"))
	cases = {"T15d-area5-0-5-W": (5, "24,24,1", True), "T15d-area7-7-4-S": (7, "7,8,23", False)}
	for label, (area, wd, spill) in cases.items():
		row = doc[label]
		png = ROOT / row["png"].replace("\\", "/")
		survey = ROOT / row["survey"]
		if not (png.is_file() and survey.is_dir()):
			pytest.skip("recorded screenshot or survey not present")
		key = tuple(row["key"])
		wd_sets = {1: int(wd.split(",")[0]), 2: int(wd.split(",")[1]), 3: int(wd.split(",")[2])}
		frames = sc.survey_frames(survey, Path(POR), area, wd_sets, spill, [key])
		r = sc.score_png(png, frames[key])
		assert r["scanned_share"] == row["scanned_share"], label
		assert r["fixed_share"] == row["fixed_share"], label
