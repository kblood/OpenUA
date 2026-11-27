"""Tests for tools/gfx_design_area.py (G-ART A3g). Synthetic folders under tmp_path only."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import gfx_design_area as gda  # noqa: E402


def _design(root: Path, area: int = 3) -> Path:
    d = root / "POR3B14.DSN"
    d.mkdir(parents=True)
    rec = bytearray(388)
    rec[gda.START_AREA_OFFSET] = area
    rec[49] = 1
    (d / "GAME001.DAT").write_bytes(bytes(rec))
    (d / ("GEO%03d.DAT" % area)).write_bytes(b"\x01\x02\x03")
    return d


def test_renumber_sets_start_area_and_renames_geo(tmp_path):
    src = _design(tmp_path / "data", area=3)
    out = tmp_path / "data" / "out" / "POR3B14.DSN"
    res = gda.renumber(src, out, 5)
    assert res == {"old_area": 3, "new_area": 5, "geo": "GEO005.DAT", "game001_bytes": 388}
    game = (out / "GAME001.DAT").read_bytes()
    assert game[gda.START_AREA_OFFSET] == 5
    assert game[49] == 1                      # start entry kept
    assert (out / "GEO005.DAT").read_bytes() == b"\x01\x02\x03"
    assert not (out / "GEO003.DAT").exists()
    # source untouched
    assert (src / "GEO003.DAT").exists()
    assert (src / "GAME001.DAT").read_bytes()[gda.START_AREA_OFFSET] == 3


def test_refuses_area_below_five(tmp_path):
    src = _design(tmp_path / "data")
    with pytest.raises(gda.Refusal):
        gda.renumber(src, tmp_path / "data" / "o" / "x", 4)


def test_refuses_output_outside_data(tmp_path):
    src = _design(tmp_path / "data")
    with pytest.raises(gda.Refusal):
        gda.renumber(src, tmp_path / "elsewhere" / "x", 5)


def test_refuses_existing_output(tmp_path):
    src = _design(tmp_path / "data")
    out = tmp_path / "data" / "o"
    out.mkdir()
    with pytest.raises(gda.Refusal):
        gda.renumber(src, out, 5)


def test_refuses_two_geo_files(tmp_path):
    src = _design(tmp_path / "data")
    (src / "GEO007.DAT").write_bytes(b"x")
    with pytest.raises(gda.Refusal):
        gda.renumber(src, tmp_path / "data" / "o", 5)


def test_main_exit_codes(tmp_path):
    src = _design(tmp_path / "data")
    assert gda.main(["--design", str(src), "--area", "5",
                     "--out", str(tmp_path / "data" / "ok")]) == 0
    assert gda.main(["--design", str(src), "--area", "2",
                     "--out", str(tmp_path / "data" / "bad")]) == 2
