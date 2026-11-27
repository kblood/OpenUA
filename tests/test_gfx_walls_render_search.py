"""Tests for tools/gfx_walls_render_search.py (G-ART P5a): the exhaustive WALLDEF triple search. The
real-survey checks run only when the PoR install and the saved survey folders are present.
Run: OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python -m pytest tests/test_gfx_walls_render_search.py -q"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_walls_render_search as S  # noqa: E402

INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))
SURVEY5 = ROOT / "data" / "work" / "por-survey" / "synth-area5-GEO5_4"
SURVEY7 = ROOT / "data" / "work" / "por-survey" / "synth-area7-GEO7_17"
HAVE_REAL = (INSTALL / "WALLDEF5.DAX").exists() and (SURVEY5 / "views.jsonl").exists()


def test_assignments_cover_every_block_or_none_for_each_set():
    got = S.assignments([1, 24])
    assert len(got) == 3 ** 3
    assert (24, 24, 1) in got and (None, None, None) in got
    assert len(set(got)) == len(got)


def test_missing_survey_is_a_refusal_not_an_exception(tmp_path):
    row = S.score(tmp_path / "no-such-survey", INSTALL, 5, (1, None, None), False)
    assert "refused" in row and "exact_views" not in row


@pytest.mark.skipif(not HAVE_REAL, reason="PoR install or saved area-5 survey not present")
def test_area5_winner_is_24_24_1_with_spill():
    row = S.score(SURVEY5, INSTALL, 5, (24, 24, 1), True)
    assert row["exact_views"] == 60 and row["views"] == 60
    assert row["pixel_pct"] == 100.0


@pytest.mark.skipif(not HAVE_REAL or not SURVEY7.exists(), reason="saved area-7 survey not present")
def test_area7_winner_is_7_8_23_and_the_next_best_is_not_exact():
    best = S.score(SURVEY7, INSTALL, 7, (7, 8, 23), False)
    near = S.score(SURVEY7, INSTALL, 7, (7, 8, None), False)
    assert best["exact_views"] == 60
    assert near["exact_views"] < 60
