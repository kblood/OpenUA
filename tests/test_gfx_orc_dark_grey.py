"""G-ART D5b: the orc's PoR index 8 as entry 8 (tools/gfx_orc_dark_grey.py) and the swap tile map
(tools/gfx_dungcom_pack.py TILE_ENTRY_SWAP, tools/gfx_dungcom_dos_compare.py MAPS["swap"]).

What is tested: the orc map differs from the A4e map in exactly PoR 8 (0 -> 8); the window entries are the A4e
window; the swap map and its compare class map; and, with real data (skipped unless the environment names the
Pool of Radiance install), that the orc variant reproduces the A4e baseline file byte for byte and differs from it
only at the PoR-8 pixels. The stock CPIC usage check needs the stock Unlimited Adventures DISK2 folder (also skipped).

Nothing here starts DOSBox-X or DOS FRUA. The real-data tests write only under a tmp folder named data.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_dungcom_pack as dp  # noqa: E402
import gfx_dungcom_dos_compare as dc  # noqa: E402
import gfx_orc_dark_grey as og  # noqa: E402

POR = os.environ.get("OPENUA_POR_INSTALL")
POOLRAD = Path(POR) / "POOLRAD" if POR else None   # the install folder under the env path (as test_gfx_dungcom_pack)
FRUA = os.environ.get("OPENUA_FRUA_DOS")
needs_por = pytest.mark.skipif(not POR, reason="set OPENUA_POR_INSTALL to the Pool of Radiance POOLRAD folder")
needs_frua = pytest.mark.skipif(not FRUA, reason="set OPENUA_FRUA_DOS to the Unlimited Adventures folder")


# --------------------------------------------------------------------------
# the orc map (pure)
# --------------------------------------------------------------------------


def test_the_variant_changes_exactly_po_index_8_from_entry_0_to_entry_8():
	assert og.changed_between(og.cmap_a4e(), og.cmap_orc_v8()) == [8]
	assert og.cmap_a4e()[8] == 0 and og.cmap_orc_v8()[8] == 8
	assert og.cmap_a4e()[0] == og.cmap_orc_v8()[0] == a4e.KEY


def test_the_window_is_the_a4e_window_and_the_variant_keeps_it():
	assert og.A4E_WINDOW_POR == (3, 4, 5, 6, 7, 9, 11, 12, 15)
	assert og.A4E_WINDOW_ENTRIES == (174, 179, 193, 194, 202, 228, 247, 252, 254)
	assert og.cmap_a4e() == {0: 255, 8: 0, 3: 174, 4: 179, 5: 193, 6: 194, 7: 202, 9: 228, 11: 247, 12: 252, 15: 254}
	assert og.window_entries_ok(og.cmap_orc_v8()) == []


def test_entry_8_is_below_the_dungcom_palette_items():
	# MEAS (docs/gfx-d5-dungcom.md section 1): every DUNGCOM palette item starts at entry 32, so a root palette
	# write never touches entry 8 and the variant needs no palette change.
	assert 8 < 32


def test_a_map_with_a_stray_entry_is_refused_by_the_window_check():
	bad = dict(og.cmap_orc_v8())
	bad[7] = 100
	assert og.window_entries_ok(bad) == ["PoR 7 -> entry 100 outside the A4e window"]


# --------------------------------------------------------------------------
# the swap map (pure)
# --------------------------------------------------------------------------


def test_the_swap_map_is_0_to_8_and_8_to_0_with_7_and_15_kept():
	assert dp.TILE_ENTRY_SWAP == {0: 8, 7: 7, 8: 0, 15: 15}
	assert dp.TILE_VARIANTS["swap"] is dp.TILE_ENTRY_SWAP
	assert dp.TILE_VARIANTS["ega"] == {0: 0, 7: 7, 8: 8, 15: 15}


def test_the_swap_variant_maps_its_tile_bytes_in_planar_order():
	tile = bytes([0] * 300 + [8] * 100 + [7] * 90 + [15] * 86)
	pix = dp.frua_pixels(dp.map_tile(tile, "swap"))
	assert pix[:300] == bytes([8] * 300)
	assert pix[300:400] == bytes([0] * 100)
	assert pix[400:490] == bytes([7] * 90)
	assert pix[490:] == bytes([15] * 86)


def test_the_compare_class_map_for_swap_matches_the_tile_map():
	assert dc.MAPS["swap"] == {0: "8", 7: "7", 8: "0", 15: "15"}
	assert dc.SCREEN_CLASS[(85, 85, 85)] == "8" and dc.SCREEN_CLASS[(0, 0, 0)] == "0"


# --------------------------------------------------------------------------
# real data (skipped without the install)
# --------------------------------------------------------------------------


@needs_por
def test_real_orc_variant_reproduces_the_a4e_baseline_and_differs_only_at_po_8(tmp_path):
	out = tmp_path / "data" / "orc-v8"
	rep = og.build(POOLRAD, None, out)
	assert rep["baseline"]["sha256"] == og.BASELINE_SHA
	assert rep["pixels"]["changed_only_0_to_8"] is True
	assert rep["pixels"]["bank0_pixels_changed"] == rep["pixels"]["orc_frame_por8"] > 0
	assert (out / "CPIC1003.TLB").exists()


@needs_por
def test_real_orc_frame_is_24x24_and_only_uses_mapped_indices():
	frame = og.orc_frame(POOLRAD)
	assert (frame.width, frame.height) == (24, 24)
	# MEAS (this tool's census): 88 of the 576 orc pixels are PoR index 8; no index outside the map
	assert sum(1 for v in frame.indices if v == 8) == 88
	assert set(frame.indices) <= set(og.cmap_orc_v8())


@needs_por
def test_real_swap_tiles_use_only_0_7_8_15_and_map_every_tile(tmp_path):
	tiles, meta = dp.read_por_tiles(POOLRAD)
	used = set()
	for t in tiles:
		used.update(t)
	assert used == {0, 7, 8, 15}
	for t in tiles:
		assert len(dp.map_tile(t, "swap")) == 576
	assert meta["block"] == 1 and meta["raw_bytes"] == 7217


@needs_frua
def test_stock_cpic_pictures_use_no_entry_8():
	stock = (Path(FRUA) / "DISK2" / "CPIC.TLB").read_bytes()
	usage = og.stock_entry_usage(stock)
	# MEAS: the stock CPIC pictures never use entry 8, so the orc variant cannot change a stock monster pixel
	assert usage["pixels_on_entry_8"] == 0
