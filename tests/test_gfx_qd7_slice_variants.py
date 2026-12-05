"""Q-D7 slice variants: synthetic designs only."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import geo  # noqa: E402
import gfx_qd7_slice_variants as qd7  # noqa: E402


def _geo(sets):
	g = geo.Geo.blank(16, 16)
	g.hdr[4:7] = bytes(sets)
	return g.build()


def _design(tmp_path):
	src = tmp_path / "SRC.DSN"
	src.mkdir()
	(src / "GAME001.DAT").write_bytes(b"g" * 64)
	(src / "SAVE").mkdir()
	(src / "SAVE" / "GENA.CCH").write_bytes(b"p")
	for n in (10, 27, 28, 33):
		(src / ("GEO%03d.DAT" % n)).write_bytes(_geo([5, 10, 16] if n >= 28 else [14, 15, 16]))
	return src


def test_variants(tmp_path):
	src = _design(tmp_path)
	rep = qd7.build(src, tmp_path / "out", "SA", "SB")
	a, b = rep["variants"]["A"], rep["variants"]["B"]
	assert sorted(a["geos"]) == ["GEO010.DAT", "GEO027.DAT"]
	assert b["geo_count"] == 4
	assert b["geos"]["GEO028.DAT"]["hdr_sets"] == [5, 10, 13]
	assert b["geos"]["GEO010.DAT"]["hdr_sets"] == [14, 15, 16]      # outside the range: untouched
	assert not b["geos"]["GEO010.DAT"]["changed"]
	for d in ("SA.DSN", "SB.DSN"):
		assert (tmp_path / "out" / d / "SAVE" / "GENA.CCH").read_bytes() == b"p"
		assert (tmp_path / "out" / d / "GAME001.DAT").read_bytes() == b"g" * 64
	old = (src / "GEO028.DAT").read_bytes()
	new = (tmp_path / "out" / "SB.DSN" / "GEO028.DAT").read_bytes()
	assert len(old) == len(new) and sum(x != y for x, y in zip(old, new)) == 1


def test_refuses_overwrite(tmp_path):
	src = _design(tmp_path)
	qd7.build(src, tmp_path / "out", "SA", "SB")
	with pytest.raises(qd7.Refusal):
		qd7.build(src, tmp_path / "out", "SA", "SB")


def test_refuses_non_design(tmp_path):
	with pytest.raises(qd7.Refusal):
		qd7.build(tmp_path, tmp_path / "out", "SA", "SB")


def test_single_area(tmp_path):
	src = _design(tmp_path)
	base = tmp_path / "BASE.DSN"
	base.mkdir()
	(base / "GAME001.DAT").write_bytes(b"b" * 64)
	(base / "GEO005.DAT").write_bytes(_geo([14, 15, 16]))
	body = geo.Geo.parse(_geo([14, 15, 16]))
	body.map[0] = 7
	(src / "GEO010.DAT").write_bytes(body.build())
	r = qd7.single_area(base, src / "GEO010.DAT", src, tmp_path / "out", "SC")
	d = tmp_path / "out" / "SC.DSN"
	assert sorted(p.name for p in d.iterdir()) == ["GAME001.DAT", "GEO005.DAT", "SAVE"]
	assert (d / "GEO005.DAT").read_bytes() == body.build()
	assert (d / "GAME001.DAT").read_bytes() == b"b" * 64
	assert r["geo"] == "GEO005.DAT"


def test_single_area_refuses_hdr_change(tmp_path):
	src = _design(tmp_path)
	base = tmp_path / "BASE.DSN"
	base.mkdir()
	(base / "GAME001.DAT").write_bytes(b"b" * 64)
	(base / "GEO005.DAT").write_bytes(_geo([5, 10, 13]))
	with pytest.raises(qd7.Refusal):
		qd7.single_area(base, src / "GEO010.DAT", src, tmp_path / "out", "SC")


def test_clear_hooks(tmp_path):
	g = geo.Geo.parse(_geo([14, 15, 16]))
	g.set_cell(4, 15, walls=(0xeb, 0, 0xeb, 0), special=16, zone=0)
	g.set_cell(3, 15, walls=(0xeb, 0, 0, 0), special=5, zone=2)
	g.encr[0] = 2
	raw = g.build()
	new, n = qd7.clear_hooks(raw)
	assert n == 2
	h = geo.Geo.parse(new)
	assert h.cell_special(4, 15) == 0 and h.cell_special(3, 15) == 0
	assert h.cell(4, 15)[:4] == bytes([0xeb, 0, 0xeb, 0])
	assert h.cell_zone(3, 15) == 2
	assert h.encr == g.encr and h.hdr == g.hdr and h.strg == g.strg
	assert sum(x != y for x, y in zip(raw, new)) == 2


def test_hooks_cleared_design(tmp_path):
	g = geo.Geo.parse(_geo([14, 15, 16]))
	g.set_cell(1, 1, special=3)
	d = tmp_path / "C.DSN"
	(d / "SAVE").mkdir(parents=True)
	(d / "GAME001.DAT").write_bytes(b"g")
	(d / "GEO005.DAT").write_bytes(g.build())
	r = qd7.hooks_cleared_design(d, tmp_path / "out", "SD")
	assert r["cleared"] == 1
	assert (tmp_path / "out" / "SD.DSN" / "SAVE").is_dir()
	with pytest.raises(qd7.Refusal):
		qd7.hooks_cleared_design(tmp_path / "out" / "SD.DSN", tmp_path / "out2", "SE")   # nothing to clear
