"""Tests for tools/gfx_q2_residuals.py (G-ART round Q wave 2, T-Q2). Static; no DOS run.

Real-data tests need the PoR install (OPENUA_POR_INSTALL), the survey folders, the gfx-p4 packages and the DOS
screenshots, and skip when one is missing. Nothing under data/work/frua-dos is read (the tool refuses it).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_q2_residuals as q2  # noqa: E402

INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
RESULTS = ROOT / "data" / "work" / "gfx-q2" / "t-q2" / "gfx_q2_residuals.json"


def _need_install():
    if not INSTALL.is_dir():
        pytest.skip("PoR install not present: %s" % INSTALL)


def _need_inputs(view):
    for key in ("survey", "module", "tlb", "back", "shot"):
        if not Path(view[key]).exists():
            pytest.skip("input missing: %s" % view[key])


# ---------- pure tests (no real data) ----------

def test_band_constants():
    assert q2.BAND == (44, 45, 46, 47)
    assert q2.ROW16 == 16
    assert q2.PANE == 88


def test_refuses_live_dos_work_copy(tmp_path):
    with pytest.raises(q2.Refusal):
        q2._check_in(Path("C:/x/data/work/frua-dos/PORSLICE.DSN/GEO010.DAT"))
    with pytest.raises(q2.Refusal):
        q2._check_in(Path("C:/x/data/work/frua-dos-backup-T15e/DISK2/8X8DC.TLB"))


def test_allows_shots_and_d5e_backup_family(tmp_path):
    shot_dir = tmp_path / "frua-dos-shots" / "T15e"
    shot_dir.mkdir(parents=True)
    f = shot_dir / "a.png"
    f.write_bytes(b"x")
    assert q2._check_in(f) == f
    d5e = tmp_path / "frua-dos-backup-D5e" / "DISK2"
    d5e.mkdir(parents=True)
    g = d5e / "BACK.TLB"
    g.write_bytes(b"x")
    assert q2._check_in(g) == g


def test_output_must_be_under_data(tmp_path):
    with pytest.raises(q2.Refusal):
        q2._check_out(tmp_path / "out")
    assert q2._check_out(ROOT / "data" / "work" / "gfx-q2" / "t-q2").name == "t-q2"


def test_main_refuses_output_outside_data(tmp_path):
    assert q2.main(["--install", str(INSTALL), "--out", str(tmp_path)]) == 2


def test_near_tolerance():
    assert q2._near((10, 10, 10), (40, 10, 10)) is True
    assert q2._near((10, 10, 10), (41, 10, 10)) is False
    assert q2._near((0, 0, 0), None) is False


def test_views_cover_four_cells_in_three_areas():
    cells = {(v["area"], v["x"], v["y"], v["f"]) for v in q2.VIEWS}
    assert cells == {(1, 4, 7, 4), (6, 5, 9, 4), (7, 7, 4, 4), (7, 8, 1, 4)}


# ---------- real-data tests (skip when the inputs are absent) ----------

@pytest.fixture(scope="module")
def analysed():
    _need_install()
    for v in q2.VIEWS:
        _need_inputs(v)
    return {v["id"]: q2.analyse_view(v, INSTALL) for v in q2.VIEWS}


def test_survey_scores_reproduce_recorded_values(analysed):
    for v in q2.VIEWS:
        assert analysed[v["id"]]["survey_vs_dos_scanned_share"] == pytest.approx(v["recorded"], abs=0.01)


def test_por_and_module_walks_are_equal_per_area(analysed):
    for rec in analysed.values():
        assert rec["walk_calls_equal"] is True
        assert rec["por_calls_missing_in_module"] == []
        assert rec["module_calls_missing_in_por"] == []


def test_area1_uncovered_band_is_six_or_seven_and_dos_backdrop(analysed):
    u = analysed["A1 4,7 S"]["uncovered_band"]
    assert u["n"] == 64
    assert u["survey_ega_index"] == {"6": 32, "7": 32}
    assert u["dos_eq_backdrop"] == 64
    # area 1's BACK sky is white (EGA 15), not cyan (EGA 11): the EGA-11 count is 0 here by construction
    assert u["dos_sky"] == 0


def test_area7_band_mismatch_equals_uncovered_set(analysed):
    for cid in ("A7 7,4 S", "A7 8,1 S"):
        rec = analysed[cid]
        assert rec["survey_vs_dos_by_band"]["band"]["mismatch"] == rec["uncovered_band"]["n"]
        assert rec["uncovered_band"]["dos_eq_backdrop"] == rec["uncovered_band"]["n"]


def test_area6_row16_model_walls_are_all_sky_in_dos(analysed):
    mv = analysed["A6 5,9 S"]["model_wall_vs_dos"]
    assert mv["row16_wall_px"] == 72
    assert mv["row16_wall_dos_sky"] == 72
    assert analysed["A6 5,9 S"]["uncovered_band"]["n"] == 0


def test_band_union_has_no_sky_conflict_for_area1_and_7():
    _need_install()
    for v in (q2.VIEWS[0], q2.VIEWS[2]):
        _need_inputs(v)
    if not RESULTS.is_file():
        pytest.skip("tool output not present; run tools/gfx_q2_residuals.py first")
    rep = json.loads(RESULTS.read_text(encoding="utf-8"))
    for u in rep["band_union"]:
        assert u["sky_conflict_px_total"] == 0
        assert u["views"] == 60
        assert u["union_px"] == 352


def test_candidate_backs_written_and_carry_band_index():
    if not RESULTS.is_file():
        pytest.skip("tool output not present")
    rep = json.loads(RESULTS.read_text(encoding="utf-8"))
    cand = rep["backdrop_candidates"][0]["candidates"]["B_band_consensus"]
    path = Path(cand["path"])
    if not path.is_file():
        pytest.skip("candidate BACK not present")
    assert q2.file_sha(path) == cand["sha256"]
    assert cand["band_pixels_set"] == 352
    import art_convert as ac  # noqa: E402
    import gfx_dos_backdrop as bd  # noqa: E402
    import struct  # noqa: E402
    leaf = ac.convert(q2.dt.set_for_id(path.read_bytes(), 8), to=ac.GLIB)
    _pal, pic = bd.leaf_entries(leaf)
    px = pic[8:]
    assert px[44 * 88 + 0] in (145, 146)
    assert px[43 * 88 + 0] == 144          # row 43 keeps the stock sky
    assert px[48 * 88 + 0] == 145          # row 48 keeps the stock floor
    assert struct.unpack_from(">HhhBB", pic, 0)[0] == 88


def test_stock_pair_pane_identical():
    if not RESULTS.is_file():
        pytest.skip("tool output not present")
    rep = json.loads(RESULTS.read_text(encoding="utf-8"))
    assert rep["stock_pair"]["pane_mismatch_tol30"] == 0
