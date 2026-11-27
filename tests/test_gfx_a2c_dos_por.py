"""Tests for tools/gfx_a2c_dos_por.py (G-ART A2c): DOS screenshot against the PoR capture, pixel by pixel.
Synthetic 88x88 grids only; the PNG test writes under tmp_path. Run: python -m pytest tests/test_gfx_a2c_dos_por.py -q"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_a2c_dos_por as dp  # noqa: E402

GREY = (170, 170, 170)
CYAN = (85, 255, 255)


def _grid(colour=GREY):
    return [[colour] * 88 for _ in range(88)]


def test_tolerance_is_the_view_diff_tolerance_30():
    assert dp.TOL == 30


def test_identical_grids_match_everywhere():
    res = dp.compare(_grid(), _grid())
    assert res["pixels"] == 88 * 88 and res["within_tol"] == 88 * 88 and res["mismatch"] == 0
    assert res["share"] == 1.0


def test_within_tolerance_counts_and_beyond_does_not():
    a = _grid(GREY)
    b = _grid((GREY[0] + 30, GREY[1], GREY[2]))           # exactly 30 on one channel: same
    assert dp.compare(a, b)["mismatch"] == 0
    c = _grid((GREY[0] + 31, GREY[1], GREY[2]))           # 31: different everywhere
    assert dp.compare(a, c)["mismatch"] == 88 * 88


def test_region_bands_count_each_mismatch_once():
    a = _grid(GREY)
    b = _grid(GREY)
    b[20][40] = CYAN                                       # wall band, centre column band
    b[60][2] = CYAN                                        # floor band, left column band
    b[3][80] = CYAN                                        # ceiling band, right column band
    res = dp.compare(a, b)
    assert res["mismatch"] == 3
    regions = res["regions"]
    assert regions["wall_rows_16_55|centre_cols_16_71"]["mismatch"] == 1
    assert regions["floor_rows_56_87|left_cols_0_15"]["mismatch"] == 1
    assert regions["ceiling_rows_0_15|right_cols_72_87"]["mismatch"] == 1
    assert sum(v["mismatch"] for v in regions.values()) == 3
    assert sum(v["pixels"] for v in regions.values()) == 88 * 88


def test_diff_grid_is_red_where_the_two_disagree():
    a = _grid(GREY)
    b = _grid(GREY)
    b[5][5] = CYAN
    d = dp.diff_grid(a, b)
    assert d[5][5] == dp.RED
    assert d[5][6] == GREY


def test_side_by_side_png_has_three_panes(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    out = tmp_path / "data" / "sbs.png"
    out.parent.mkdir(parents=True)
    dp.write_side_by_side(out, _grid(GREY), _grid(CYAN))
    img = Image.open(out)
    assert img.size == (3 * 88 * dp.SCALE + 2 * dp.GAP, 88 * dp.SCALE)


def test_output_must_be_under_a_data_folder(tmp_path):
    with pytest.raises(dp.Refusal):
        dp._check_out(tmp_path / "out")
    ok = tmp_path / "data" / "out"
    assert dp._check_out(ok) == ok and ok.is_dir()


def test_main_refuses_output_outside_data(tmp_path, capsys):
    code = dp.main(["--out", str(tmp_path / "nodata")])
    assert code == 2
    assert "refused" in capsys.readouterr().err
