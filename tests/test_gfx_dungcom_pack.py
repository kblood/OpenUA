"""G-ART D5: the PoR combat-room tiles in FRUA DUNGCOM form (tools/gfx_dungcom_pack.py).

What is tested: the PoR DUNGCOM block reader (synthetic and real), the index map (0->255, 7->228,
8->0, 15->236) and its EGA RGB, the FRUA tile item layout (header kept, 576 payload bytes, item 0 and item 26
kept), the marker sub, the root palette write (only the 14 entries, read back, verifier), the stock
round trip of the five subs, and the output-folder refusals.

Synthetic data is built here. The real-data tests read the Pool of Radiance DUNGCOM.DAX and the stock
Unlimited Adventures DISK2\\DUNGCOM.TLB, read only. They skip unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL
are set. Nothing here starts DOSBox-X or DOS FRUA.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_dungcom_pack as dp  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
REPO = Path(__file__).resolve().parent.parent
P3_JSON = REPO / "data" / "work" / "gfx-p3" / "run1" / "palette-patch.json"

needs_real = pytest.mark.skipif(not (FRUA and POR), reason="needs OPENUA_FRUA_DOS and OPENUA_POR_INSTALL")


# --------------------------------------------------------------------------
# synthetic builders
# --------------------------------------------------------------------------


def por_block(indices_per_tile):
	"""A DUNGCOM.DAX block: 17-byte header, then 4bpp chunky tiles, high nibble first."""
	hdr = struct.pack("<HHHH", 24, 3, 0, 0) + bytes([25]) + bytes(8)
	body = bytearray()
	for tile in indices_per_tile:
		assert len(tile) == 576
		for i in range(0, 576, 2):
			body.append((tile[i] << 4) | tile[i + 1])
	return hdr + bytes(body)


def stock_item(payload):
	return struct.pack("<HHHBB", 24, 0, 0, 6, 0x10) + payload


def fake_sub(seed):
	"""A stock-shaped sub: palette item (32..255) + 26 tile items of 576 bytes (values 0..61)."""
	pal = struct.pack("<HHHBB", 1, 32, 224, 0, 0x18) + bytes(
		(c * 7 + seed) & 255 for c in range(224 * 3))
	items = [pal]
	for t in range(26):
		items.append(stock_item(bytes((seed * 5 + t * 3 + i) % 62 for i in range(576))))
	return a4e.build_glib(items, tag=b"TILE", magic=0)


def fake_master(seeds=(1, 2, 3, 4, 5)):
	subs = [fake_sub(s) for s in seeds]
	return a4e.build_glib(subs, tag=b"HLIB", magic=1)


# --------------------------------------------------------------------------
# PoR side
# --------------------------------------------------------------------------


def test_tile_map_is_the_ega_identity_and_the_p3_variant_is_kept():
	# D5-3 probe E (OBSERVED): entries 0, 7, 8, 15 show black, (170,170,170), (85,85,85), white.
	assert dp.TILE_ENTRY == {0: 0, 7: 7, 8: 8, 15: 15}
	assert dp.TILE_ENTRY_P3 == {0: 255, 7: 228, 8: 0, 15: 236}
	assert dp.P3_POR_TO_ENTRY[7] == 228 and dp.P3_POR_TO_ENTRY[15] == 236
	assert dp.ROOT_PATCH_RGB[255] == (0, 0, 0)
	assert len(dp.ROOT_PATCH_RGB) == 14


def test_ega_entries_are_the_ega_standard_colours():
	for e in (0, 7, 8, 15):
		assert dp.ega_rgb(e) == {0: (0, 0, 0), 7: (170, 170, 170), 8: (85, 85, 85), 15: (255, 255, 255)}[e]


def test_planar_payload_order_round_trips_and_has_the_measured_position():
	tile = bytes((i * 7) % 256 for i in range(576))
	payload = dp.frua_payload(tile)
	assert dp.frua_pixels(payload) == tile
	# pixel (x=5, y=2) is byte (5 % 4) * 144 + 2 * 6 + 5 // 4 = 157 (MEAS, docs/gfx-d5-dungcom.md section 3)
	assert payload[157] == tile[2 * 24 + 5]
	assert dp.frua_payload(bytes(576)) == bytes(576)
	with pytest.raises(dp.Refusal):
		dp.frua_payload(bytes(10))


def test_window_rgb_is_the_ega_standard_colour():
	assert dp.P3_ENTRY_RGB[228] == dp.ega_rgb(7) == (170, 170, 170)
	assert dp.P3_ENTRY_RGB[236] == dp.ega_rgb(15) == (255, 255, 255)
	assert dp.ega_rgb(0) == (0, 0, 0)


def test_p3_constants_match_the_palette_patch_file_when_present():
	if not P3_JSON.exists():
		pytest.skip("data/work/gfx-p3/run1/palette-patch.json not present")
	import json
	p = json.loads(P3_JSON.read_text(encoding="utf-8"))
	assert {int(k): v for k, v in p["por_colour_to_entry"].items()} == dp.P3_POR_TO_ENTRY
	assert {int(k): tuple(v) for k, v in p["entries"].items()} == dp.P3_ENTRY_RGB


def test_por_tiles_synthetic_high_nibble_first():
	tiles = []
	for t in range(25):
		px = [[0, 7, 8, 15][(t + i) % 4] for i in range(576)]
		tiles.append(px)
	out = dp.por_tiles(por_block(tiles))
	assert len(out) == 25
	assert list(out[3]) == tiles[3]
	assert all(len(t) == 576 for t in out)


def test_por_tiles_refuses_an_unmapped_index():
	tiles = [[0] * 576 for _ in range(25)]
	tiles[5][10] = 3
	with pytest.raises(dp.Refusal, match="use EGA indices"):
		dp.por_tiles(por_block(tiles))


def test_por_tiles_refuses_a_wrong_header():
	tiles = [[0] * 576 for _ in range(25)]
	bad = bytearray(por_block(tiles))
	bad[8] = 24  # 24 tiles, not 25
	with pytest.raises(dp.Refusal, match="header"):
		dp.por_tiles(bytes(bad))


def test_por_tiles_refuses_a_short_block():
	with pytest.raises(dp.Refusal):
		dp.por_tiles(por_block([[0] * 576 for _ in range(25)])[:-1])


# --------------------------------------------------------------------------
# FRUA side
# --------------------------------------------------------------------------


def test_tile_sub_keeps_palette_and_item26_and_maps_items_1_to_25():
	sub = fake_sub(7)
	por = [[[0, 7, 8, 15][(t + i) % 4] for i in range(576)] for t in range(25)]
	out = dp.por_tile_sub(sub, por)
	before = a4e.read_glib(sub)
	after = a4e.read_glib(out)
	assert len(after) == len(before) == 27
	assert after[0] == before[0]                 # palette item kept
	assert after[26] == before[26]               # the 26th FRUA tile stays stock
	for k in range(25):
		hdr = before[k + 1][:8]
		assert after[k + 1][:8] == hdr           # header kept
		assert after[k + 1][8:] == dp.frua_payload(bytes(dp.TILE_ENTRY[v] for v in por[k]))


def test_marker_sub_is_solid_on_every_tile():
	sub = fake_sub(3)
	out = a4e.read_glib(dp.marker_sub(sub, 69))
	assert out[0] == a4e.read_glib(sub)[0]
	for item in out[1:]:
		assert item[8:] == bytes([69]) * 576


def test_stock_shape_round_trip_of_a_synthetic_sub():
	sub = fake_sub(11)
	assert a4e.build_glib(a4e.read_glib(sub), tag=b"TILE", magic=0) == sub


def test_root_palette_write_changes_only_palette_slots_and_verifies():
	stock = fake_master()
	out = dp.write_root_palette(stock)
	assert a4e.verify_palette_only(stock, out, dp.ROOT_PATCH_RGB) == []
	for k in range(5):
		sp = a4e.sub_palette(out, k)
		assert sp[255] == (0, 0, 0)
		assert sp[228] == (170, 170, 170)


def test_markers_are_palette_independent_and_not_in_the_window():
	assert set(dp.MARKER_ENTRY.values()) == {65, 66, 68, 69, 71}
	assert not (set(dp.MARKER_ENTRY.values()) & set(dp.ROOT_PATCH_RGB))


# --------------------------------------------------------------------------
# output folder refusals
# --------------------------------------------------------------------------


def test_out_must_be_under_a_data_folder(tmp_path):
	with pytest.raises(dp.Refusal, match="folder named data"):
		dp.validate_out_dir(tmp_path / "pack", [])


def test_out_must_be_new_or_empty(tmp_path):
	d = tmp_path / "data" / "pack"
	d.mkdir(parents=True)
	(d / "x.txt").write_text("x")
	with pytest.raises(dp.Refusal, match="not empty"):
		dp.validate_out_dir(d, [])


def test_out_must_not_be_inside_an_install(tmp_path):
	inst = tmp_path / "data" / "install"
	inst.mkdir(parents=True)
	with pytest.raises(dp.Refusal, match="inside an install"):
		dp.validate_out_dir(inst / "out", [inst])


# --------------------------------------------------------------------------
# real data (read only)
# --------------------------------------------------------------------------


@needs_real
def test_real_por_dungcom_census_is_the_recorded_one():
	tiles, meta = dp.read_por_tiles(Path(POR) / "POOLRAD")
	assert len(tiles) == 25
	assert dp.census(tiles) == {0: 5403, 7: 5712, 8: 2669, 15: 616}
	assert meta["raw_bytes"] == 7217


@needs_real
def test_real_stock_subs_round_trip_byte_identically():
	master = (Path(FRUA) / "DISK2" / "DUNGCOM.TLB").read_bytes()
	subs = a4e.subs_of(master)
	assert len(subs) == 5
	for off, ln in subs:
		sub = master[off:off + ln]
		assert a4e.build_glib(a4e.read_glib(sub), tag=b"TILE", magic=0) == sub


@needs_real
def test_real_stock_tiles_never_use_255_and_patch_touches_no_tile_pixel():
	master = (Path(FRUA) / "DISK2" / "DUNGCOM.TLB").read_bytes()
	usage = dp.sub_stock_tiles_usage(master)
	assert usage.get(255, 0) == 0
	out = dp.write_root_palette(master)
	assert a4e.verify_palette_only(master, out, dp.ROOT_PATCH_RGB) == []
	changes = dp.root_patch_changes(master, out)
	assert len(changes["per_sub"]) == 5
	for s in changes["per_sub"]:
		assert len(s["changed_entries"]) == 14
		assert s["stock_tile_pixels_on_changed_entries"] == 0


@needs_real
def test_real_build_writes_the_expected_files(tmp_path):
	out = tmp_path / "data" / "pack"
	rep = dp.build(Path(POR) / "POOLRAD", Path(FRUA) / "DISK2", out)
	assert rep["playable"] is False
	assert sorted(p.name for p in (out / "perid-tiles").iterdir()) == [
		"DUNG1001.TLB", "DUNG1002.TLB", "DUNG1003.TLB", "DUNG1004.TLB", "DUNG1005.TLB"]
	for k in range(1, 6):
		assert len(a4e.read_glib((out / "perid-markers" / ("DUNG1%03d.TLB" % k)).read_bytes())) == 27
	assert (out / "palette" / "DUNGCOM.TLB").stat().st_size == 80034


def test_per_id_tile_file_carries_the_patched_palette_item_and_nothing_else():
	# D5-3 MEAS: a per-id DUNGCOM design file commits its own item 0 palette in DOS, so the PoR colours go into it.
	sub = fake_sub(9)
	por = [[[0, 7, 8, 15][(t + i) % 4] for i in range(576)] for t in range(25)]
	before = a4e.read_glib(dp.por_tile_sub(sub, por))
	after = a4e.read_glib(dp.por_tile_sub(sub, por, palette_rgb=dp.ROOT_PATCH_RGB))
	for a, rgb in dp.ROOT_PATCH_RGB.items():
		o = 8 + 3 * (a - 32)
		assert after[0][o:o + 3] == bytes(rgb)
	changed = [i for i in range(len(before[0])) if before[0][i] != after[0][i]]
	allowed = set()
	for a in dp.ROOT_PATCH_RGB:
		o = 8 + 3 * (a - 32)
		allowed.update(range(o, o + 3))
	assert set(changed) <= allowed
	assert after[1:] == before[1:]


def test_probe_colours_are_distinct_and_each_item_is_its_own_entry():
	rgbs = [dp.probe_rgb(j) for j in range(1, 27)]
	assert len(set(rgbs)) == 26
	sub = fake_sub(5)
	out = a4e.read_glib(dp.probe_sub(sub))
	pal = out[0]
	for j in range(1, 27):
		entry = dp.PROBE_FIRST_ENTRY - 1 + j
		o = 8 + 3 * (entry - 32)
		assert pal[o:o + 3] == bytes(dp.probe_rgb(j))
		assert set(out[j][8:]) == {entry}
	assert len(out) == 27


def test_solid_overrides_replace_only_the_named_items():
	base = dp.por_tile_sub(fake_sub(4), [[0] * 576 for _ in range(25)], palette_rgb=dp.ROOT_PATCH_RGB)
	out = a4e.read_glib(dp.solid_overrides(base, {6: 228, 23: 0}))
	before = a4e.read_glib(base)
	assert out[6][8:] == bytes([228]) * 576 and out[6][:8] == before[6][:8]
	assert out[23][8:] == bytes([0]) * 576
	for j in range(len(before)):
		if j not in (6, 23):
			assert out[j] == before[j]
	with pytest.raises(dp.Refusal):
		dp.solid_overrides(base, {0: 5})
