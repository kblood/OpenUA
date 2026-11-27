"""Tests for tools/gfx_dos_backdrop.py (G-ART A2: sky and floor colours of one DOS backdrop).

Real-data tests read the retail DISK2/BACK.TLB through OPENUA_FRUA_DOS (read only) and skip when
it is absent. Synthetic tests build a small GLIB leaf in memory.
"""
import os
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import art_convert as ac  # noqa: E402
import gfx_dos_backdrop as bd  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS", "")
BACK = Path(FRUA) / "DISK2" / "BACK.TLB" if FRUA else None


def _synthetic_leaf():
	"""A GLIB leaf like a stock backdrop: palette 144..175 (32 entries) and an 88x88 picture."""
	pal = bytearray(8 + 3 * 32)
	struct.pack_into(">HHHBB", pal, 0, 1, 144, 32, 0, 0xC8)
	for i in range(32):
		pal[8 + 3 * i:8 + 3 * i + 3] = bytes([i, i, i])
	px = bytes((144 + (y * 88 + x) % 32) for y in range(88) for x in range(88))
	pic = struct.pack(">HhhBB", 88, 0, 0, 11, 0xC0) + px
	return bd.build_glib_leaf([bytes(pal), pic])


def test_leaf_builder_round_trips_entries():
	leaf = _synthetic_leaf()
	pal, pic = bd.leaf_entries(leaf)
	assert struct.unpack_from(">HH", pal, 2) == (144, 32)
	assert struct.unpack_from(">HhhBB", pic, 0)[0] == 88
	assert len(pic) == 8 + 88 * 88


def test_patch_palette_sets_only_sky_and_floor_entries():
	pal = _synthetic_leaf()
	pal, _pic = bd.leaf_entries(pal)
	new = bd.patch_palette(pal, (85, 255, 255), (170, 85, 0))
	assert new[8 + 3 * 0:8 + 3 * 0 + 3] == bytes((85, 255, 255))     # entry 144
	assert new[8 + 3 * 1:8 + 3 * 1 + 3] == bytes((170, 85, 0))       # entry 145
	assert new[8 + 3 * 2:] == pal[8 + 3 * 2:]                        # the rest unchanged


def test_patch_palette_refuses_index_outside_window():
	pal = bytearray(8 + 3 * 4)
	struct.pack_into(">HHHBB", pal, 0, 1, 32, 4, 0, 0)                # holds 32..35 only
	with pytest.raises(bd.Refusal):
		bd.patch_palette(bytes(pal), (1, 2, 3), (4, 5, 6))


def test_patch_picture_paints_top_and_bottom_rows():
	_pal, pic = bd.leaf_entries(_synthetic_leaf())
	new = bd.patch_picture(pic, 17, 57)
	px = new[8:]
	assert set(px[:17 * 88]) == {bd.SKY_INDEX}
	assert set(px[57 * 88:]) == {bd.FLOOR_INDEX}
	# rows in between keep the synthetic pattern
	assert px[17 * 88:57 * 88] == pic[8 + 17 * 88:8 + 57 * 88]


def test_patch_picture_refuses_bad_bounds_and_size():
	_pal, pic = bd.leaf_entries(_synthetic_leaf())
	with pytest.raises(bd.Refusal):
		bd.patch_picture(pic, 60, 10)
	small = struct.pack(">HhhBB", 8, 0, 0, 1, 0xC0) + bytes(64)
	with pytest.raises(bd.Refusal):
		bd.patch_picture(small, 2, 4)


def test_backdrop_master_changes_only_the_target_picture():
	if BACK is None or not BACK.is_file():
		pytest.skip("OPENUA_FRUA_DOS DISK2/BACK.TLB not available")
	base = BACK.read_bytes()
	out = bd.build_backdrop_master(base, 8, (85, 255, 255), (170, 85, 0), 17, 57)
	assert bd.verify(base, out, 8, (85, 255, 255), (170, 85, 0), 17, 57) == []
	ids, sets, _ = dt.read_master(out)
	bids, bsets, _ = dt.read_master(base)
	assert ids == bids and len(sets) == len(bsets)
	untouched = [s for s, p in bids if s != 8]
	for sid in untouched:
		assert dt.set_for_id(out, sid) == dt.set_for_id(base, sid), sid


def test_backdrop_unknown_id_refused():
	if BACK is None or not BACK.is_file():
		pytest.skip("OPENUA_FRUA_DOS DISK2/BACK.TLB not available")
	with pytest.raises(bd.Refusal):
		bd.build_backdrop_master(BACK.read_bytes(), 99, (1, 2, 3), (4, 5, 6), 1, 2)


def test_cli_refuses_output_outside_data(tmp_path):
	base = tmp_path / "BACK.TLB"
	base.write_bytes(b"HLIB" + b"\x00" * 60)
	assert bd.main(["--base", str(base), "--out", str(tmp_path / "x.TLB")]) == 2


def test_cli_refuses_bad_rgb(tmp_path):
	base = tmp_path / "BACK.TLB"
	base.write_bytes(b"HLIB" + b"\x00" * 60)
	rc = bd.main(["--base", str(base), "--out", str(tmp_path / "data" / "x.TLB"),
				  "--sky-rgb", "1,2"])
	assert rc == 2
