"""G-ART round Q, T-Q1: tests for tools/gfx_q1_area7_diag.py (static area-7 residual diagnosis).

Synthetic tests always run. The real-data test runs only when the PoR install, the recorded survey and the
T15e screenshots exist; it reproduces the recorded T15e scanned scores (docs/gfx-p11-area-designs.md)."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_a2b_view_diff as a2b  # noqa: E402
import gfx_q1_area7_diag as q1  # noqa: E402

POR = os.environ.get("OPENUA_POR_INSTALL", "")
SURVEY = ROOT / "data" / "work" / "por-survey" / "synth-area7-GEO7_17"
SHOTS = ROOT / "data" / "work" / "frua-dos-shots" / "T15e"


def _grey_pane(ega_index: int):
    rgb = a2b.EGA[ega_index]
    return [[rgb for _ in range(a2b.PANE)] for _ in range(a2b.PANE)]


def test_cell_table_and_facing_codes():
    assert [c[0] for c in q1.CELLS] == ["7,4 S", "6,9 S", "10,4 N", "8,1 S", "14,4 N"]
    facing = {c[0]: c[3] for c in q1.CELLS}
    assert facing["7,4 S"] == 4 and facing["10,4 N"] == 0
    assert q1.RECORDED["7,4 S"] == (95.82, 89.50)
    assert len(q1.RECORDED) == 5


def test_ega_index_round_trip():
    for i in range(16):
        assert q1._ega_index_of(a2b.EGA[i]) == i
    assert q1._ega_index_of((1, 2, 3)) is None


def test_shift_box_moves_all_corners():
    assert q1._shift_box((56, 107, 232, 320), -1, 2) == (55, 109, 231, 322)


def test_classes_counts_wall_drawn_as_sky():
    survey = [[q1.WALL_EGA[0] for _ in range(a2b.PANE)] for _ in range(a2b.PANE)]   # all brown walls
    cap = _grey_pane(q1.SKY_EGA)                                                      # all sky in DOS
    out = q1.classes(survey, cap)
    assert out["mismatch_pixels"] == 88 * 88
    assert out["sky_on_wall_pixels"] == 88 * 88
    assert out["mismatch_rows_44_47"] == 4 * 88
    assert out["dos_off_palette_pixels"] == 0
    assert out["top_mismatch_pairs"][0] == {"survey_ega": "6", "dos_ega": 11, "pixels": 88 * 88}


def test_classes_matching_pane_has_no_mismatch():
    survey = [[2 for _ in range(a2b.PANE)] for _ in range(a2b.PANE)]
    cap = _grey_pane(2)
    out = q1.classes(survey, cap)
    assert out["mismatch_pixels"] == 0 and out["sky_on_wall_pixels"] == 0
    assert out["mismatch_band_grid_8px"] == [[0] * 11 for _ in range(11)]


def test_off_palette_pixels_are_counted():
    survey = [[None for _ in range(a2b.PANE)] for _ in range(a2b.PANE)]
    cap = [[(170, 146, 146) for _ in range(a2b.PANE)] for _ in range(a2b.PANE)]
    out = q1.classes(survey, cap)
    assert out["dos_off_palette_pixels"] == 88 * 88
    assert out["mismatch_by_survey_ega"] == {"none": 88 * 88}


def test_out_must_be_under_data(tmp_path):
    with pytest.raises(q1.Refusal):
        q1._check_out(tmp_path / "not-a-data-folder")
    assert q1._check_out(ROOT / "data" / "work" / "gfx-q1").name == "gfx-q1"


def test_main_refuses_missing_survey(tmp_path):
    rc = q1.main(["--survey", str(tmp_path / "missing"), "--out", str(ROOT / "data" / "work" / "gfx-q1-test"),
                  "--install", str(tmp_path)])
    assert rc == 2


@pytest.mark.skipif(not (POR and SURVEY.is_dir() and (SHOTS / "D02-area7-7-4-S.png").is_file()),
                    reason="needs OPENUA_POR_INSTALL, the area-7 survey and the T15e screenshots")
def test_real_scores_reproduce_the_recorded_t15e_numbers(tmp_path):
    out = tmp_path / "data" / "gfx-q1"
    rc = q1.main(["--install", POR, "--survey", str(SURVEY), "--wd-sets", "7,8,23",
                  "--a2b-diag-dir", str(ROOT / "data" / "work" / "gfx-T15e" / "diag-area7"), "--out", str(out)])
    assert rc == 0
    rep = json.loads((out / "gfx_q1_area7_diag.json").read_text(encoding="utf-8"))
    for c in rep["cells"]:
        assert abs(c["spill_off"]["scanned_share"] - c["recorded_t15e"]["scanned"]) < 0.01, c["cell"]
        assert c["spill_off"]["scanned_share"] == c["spill_on"]["scanned_share"], c["cell"]
        assert c["offset_best"]["dx"] == 0 and c["offset_best"]["dy"] == 0, c["cell"]
    # the a2b diag run read the 7,4 S capture for both of its views (8,1 S is not an independent measurement)
    srcs = [v.get("exact_source") for v in rep["views"]["views"]]
    assert srcs == [["7,4 S"], ["7,4 S"]]
