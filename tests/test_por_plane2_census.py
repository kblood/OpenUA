"""Tests for tools/por_plane2_census.py.

Synthetic GEO DAX files are built in memory (literal-only RLE, the Gen1 plane layout that
tools/por_map.decode_gen1_geo reads). The real-install test skips when the retail install is absent;
it only reads it.
"""
from __future__ import annotations

import json
import struct
from pathlib import Path

import pytest

import por_plane2_census as ppc

REPO = Path(__file__).resolve().parents[1]
REAL_INSTALL = Path("G:/Games/Pool of Radiance")


def literal_rle(raw: bytes) -> bytes:
	"""Encode as literal runs only: control byte c copies c+1 bytes (c < 0x80)."""
	out = bytearray()
	for i in range(0, len(raw), 128):
		chunk = raw[i:i + 128]
		out.append(len(chunk) - 1)
		out += chunk
	return bytes(out)


def geo_raw(plane2=None, size_field=1024):
	"""A 1026-byte Gen1 GEO block. `plane2` maps cell index (y*16+x) to the plane-2 byte."""
	raw = bytearray(1026)
	struct.pack_into("<H", raw, 0, size_field)
	for i, v in (plane2 or {}).items():
		raw[2 + 2 * 256 + i] = v
	return bytes(raw)


def dax(blocks):
	"""A DAX container: u16 TOC size, 9-byte entries (u8 id, u32 offset, u16 raw, u16 comp), data."""
	toc = bytearray()
	data = bytearray()
	for bid, raw in blocks:
		comp = literal_rle(raw)
		toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
		data += comp
	return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def fake_install(tmp_path: Path, files: dict) -> Path:
	"""files: {"GEO1.DAX": bytes}. Written under tmp_path/install/POOLRAD."""
	install = tmp_path / "install"
	pool = install / "POOLRAD"
	pool.mkdir(parents=True)
	for name, blob in files.items():
		(pool / name).write_bytes(blob)
	return install


def cell(x, y):
	return y * 16 + x


def test_plane2_cells_are_grouped_by_value_with_xy(tmp_path):
	raw = geo_raw({cell(3, 5): 129, cell(0, 0): 129, cell(15, 15): 7})
	install = fake_install(tmp_path, {"GEO1.DAX": dax([(18, raw)])})
	files = [ppc.census_file(p) for p in ppc.find_geo_files(install)]
	b = files[0]["blocks"][0]
	assert b["cells"] == 256 and b["block_id"] == 18
	by = {v["value"]: v for v in b["values"]}
	assert by[129]["count"] == 2 and by[129]["cells"] == [[0, 0], [3, 5]]
	assert by[7]["cells"] == [[15, 15]]
	assert by[0]["count"] == 253
	assert by[129]["highlight"] is True and by[0]["highlight"] is False


def test_highlight_blocks_counted_across_files(tmp_path):
	g1 = dax([(1, geo_raw({cell(1, 1): 137})), (2, geo_raw({cell(2, 2): 141, cell(4, 4): 141}))])
	g2 = dax([(9, geo_raw({cell(0, 3): 129}))])
	install = fake_install(tmp_path, {"GEO1.DAX": g1, "GEO2.DAX": g2})
	rep = ppc.build_report([ppc.census_file(p) for p in ppc.find_geo_files(install)])
	assert rep["totals"]["blocks"] == 3 and rep["totals"]["decoded_blocks"] == 3
	assert rep["totals"]["cells"] == 768
	assert rep["highlights"]["129"]["block_count"] == 1
	assert rep["highlights"]["129"]["blocks"] == [{"file": "GEO2.DAX", "block_id": 9, "count": 1}]
	assert rep["highlights"]["137"]["cells"] == 1
	assert rep["highlights"]["141"]["cells"] == 2
	assert rep["highlights"]["141"]["blocks"][0]["block_id"] == 2


def test_geo_files_sorted_numerically(tmp_path):
	blob = dax([(0, geo_raw())])
	install = fake_install(tmp_path, {"GEO10.DAX": blob, "GEO2.DAX": blob, "GEO1.DAX": blob})
	names = [p.name for p in ppc.find_geo_files(install)]
	assert names == ["GEO1.DAX", "GEO2.DAX", "GEO10.DAX"]


def test_bad_block_is_recorded_not_fatal(tmp_path):
	bad = geo_raw(size_field=1000)
	install = fake_install(tmp_path, {"GEO1.DAX": dax([(5, bad), (6, geo_raw({cell(0, 0): 129}))])})
	rep = ppc.build_report([ppc.census_file(p) for p in ppc.find_geo_files(install)])
	assert rep["totals"]["undecodable_blocks"] == 1
	assert "size field" in rep["blocks"][0]["error"]
	assert rep["highlights"]["129"]["block_count"] == 1


def test_refuses_install_without_geo_files(tmp_path):
	install = tmp_path / "empty"
	install.mkdir()
	(install / "CHRDATA1.SAV").write_bytes(b"x")
	with pytest.raises(ppc.Refusal):
		ppc.find_geo_files(install)
	with pytest.raises(ppc.Refusal):
		ppc.find_geo_files(tmp_path / "missing")


def test_output_needs_data_ancestor_and_not_inside_install(tmp_path):
	install = fake_install(tmp_path, {"GEO1.DAX": dax([(1, geo_raw())])})
	assert ppc.main(["--install", str(install), "--out", str(tmp_path / "plain")]) == 2
	assert ppc.main(["--install", str(install), "--out", str(install / "data" / "x")]) == 2


def test_outputs_are_marked_and_have_no_absolute_paths(tmp_path):
	install = fake_install(tmp_path, {"GEO1.DAX": dax([(1, geo_raw({cell(2, 3): 129}))])})
	out = tmp_path / "data" / "census"
	assert ppc.main(["--install", str(install), "--out", str(out)]) == 0
	js = (out / "plane2-census.json").read_text(encoding="utf-8")
	md = (out / "plane2-census.md").read_text(encoding="utf-8")
	rep = json.loads(js)
	assert rep["playable"] is False and rep["hypothesis"] is True
	assert "HYPOTHESIS" in md and "playable: false" in md
	for text in (js, md):
		assert str(tmp_path) not in text
		assert str(tmp_path).replace("\\", "/") not in text
		assert "C:/" not in text and "G:/" not in text and "C:\\" not in text


def test_output_is_deterministic(tmp_path):
	install = fake_install(tmp_path, {"GEO1.DAX": dax([(1, geo_raw({cell(2, 3): 129}))])})
	a = tmp_path / "data" / "a"
	b = tmp_path / "data" / "b"
	ppc.main(["--install", str(install), "--out", str(a)])
	ppc.main(["--install", str(install), "--out", str(b)])
	for name in (ppc.JSON_NAME, ppc.MD_NAME):
		assert (a / name).read_bytes() == (b / name).read_bytes()


def test_real_install_census_if_present(tmp_path):
	if not (REAL_INSTALL / "POOLRAD").is_dir():
		pytest.skip("retail Pool of Radiance install not present")
	out = tmp_path / "data" / "census"
	assert ppc.main(["--install", str(REAL_INSTALL), "--out", str(out)]) == 0
	rep = json.loads((out / ppc.JSON_NAME).read_text(encoding="utf-8"))
	t = rep["totals"]
	assert t["blocks"] > 0 and t["undecodable_blocks"] == 0
	assert t["cells"] == 256 * t["decoded_blocks"]
	assert rep["playable"] is False
	assert set(rep["highlights"]) == {"129", "137", "141"}
