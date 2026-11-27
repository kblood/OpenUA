"""G-ART A4e: combat palette source and per-id container (tools/gfx_a4e_combat_palette.py).

What is tested: the HLIB reader, the window map (key, black, ascending order), the EGA RGB
of the window, the palette write (only palette bytes change; read-back), the verifier (it must
catch a changed picture byte and a wrong palette byte), the per-id container layout (WORD is
the item count, the rule that the failed T14n window broke), and the marker picture. Synthetic
masters are built here (no retail data).

The real-data tests read the stock DISK2 DUNGCOM.TLB, WILDCOM.TLB and CPIC.TLB, the stock
CKIT.EXE strings and the Pool of Radiance CPIC2 block 4, read only. They skip unless
OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set, and they write only under pytest's tmp_path.
Nothing here runs DOS FRUA or DOSBox-X.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a4e_combat_palette as t  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
REPO = Path(__file__).resolve().parent.parent
WINDOW = [174, 179, 193, 194, 202, 228, 247, 252, 254]


def palette_item(first, rgbs, magic=24):
	return struct.pack("<HHHBB", 0, first, len(rgbs), 0, magic) + bytes(c for rgb in rgbs for c in rgb)


def picture_item(h, w, fill):
	return struct.pack("<HHHBB", h, 0, 0, w // 4, 0x10) + bytes([fill]) * (h * w)


def make_master(subs):
	"""A synthetic magic-1 master: ptr 0 = a non-HLIB id table, then one HLIB sub per entry."""
	idt = struct.pack("<H", 1) + struct.pack("<HH", 3, 1)
	return t.build_glib([idt] + subs, tag=b"TILE", magic=1)


def make_sub(first, rgbs, pictures):
	return t.build_glib([palette_item(first, rgbs)] + list(pictures), tag=b"TILE", magic=0)


def tiny_master():
	rgbs = [(i, i, i) for i in range(32, 256)]
	pics = [picture_item(4, 4, 150), picture_item(4, 4, 200)]
	return make_master([make_sub(32, rgbs, pics), make_sub(32, rgbs, pics)]), rgbs


# --------------------------------------------------------------------------
# Container and reader (synthetic)
# --------------------------------------------------------------------------


def test_build_glib_word_is_item_count_and_reads_back():
	items = [b"AAAA", b"BBBBBBBB", b"C"]
	buf = t.build_glib(items)
	assert buf[:4] == b"HLIB"
	assert struct.unpack_from("<I", buf, 4)[0] == len(buf)
	assert struct.unpack_from("<H", buf, 8)[0] == len(items)     # WORD = items, not items-1
	assert buf[11] == 0 and buf[12:16] == b"TILE"
	assert t.read_glib(buf) == items


def test_one_item_word_would_hide_item_one():
	"""The T14n window 19484 bug: a count-1 WORD made the game read a one-item library."""
	buf = t.build_glib([b"x" * 8, b"y" * 8])
	assert struct.unpack_from("<H", buf, 8)[0] == 2
	assert len(t.items_of(buf)) == 2


def test_subs_and_palette_item_of_synthetic_master():
	m, rgbs = tiny_master()
	subs = t.subs_of(m)
	assert len(subs) == 2
	sub = m[subs[0][0]:subs[0][0] + subs[0][1]]
	io, first, count = t.palette_item(sub)
	assert (first, count) == (32, 224)
	assert t.sub_palette(m, 0)[100] == rgbs[100 - 32]


def test_picture_payloads_skip_the_palette_and_check_size():
	m, _ = tiny_master()
	subs = t.subs_of(m)
	pics = t.picture_payloads(m[subs[0][0]:subs[0][0] + subs[0][1]])
	assert len(pics) == 2 and all(len(p) == 16 for p in pics)
	assert set(pics[0]) == {150} and set(pics[1]) == {200}


def test_usage_counts_pixels_over_all_subs():
	m, _ = tiny_master()
	c = t.usage_of_subs(m)
	assert c[150] == 2 * 16 and c[200] == 2 * 16 and c[0] == 0


# --------------------------------------------------------------------------
# Window, RGB, write and verify (synthetic)
# --------------------------------------------------------------------------


def test_window_map_key_black_and_ascending_order():
	cmap = t.window_map([3, 4, 5, 6, 7, 8, 9, 11, 12, 15, 0], WINDOW)
	assert cmap[0] == 255 and cmap[8] == 0
	assert [cmap[v] for v in [3, 4, 5, 6, 7, 9, 11, 12, 15]] == WINDOW


def test_window_map_refuses_too_few_entries():
	with pytest.raises(t.Refusal):
		t.window_map([3, 4, 5], [174, 179])


def test_rgb_map_is_standard_ega_for_the_mapped_colour():
	cmap = t.window_map([3, 4, 15], [174, 179, 254])
	rgb = t.rgb_map(cmap)
	assert rgb[174] == (0, 170, 170) and rgb[179] == (170, 0, 0) and rgb[254] == (255, 255, 255)
	assert 0 not in rgb and 255 not in rgb


def test_write_palette_changes_only_palette_slots_and_reads_back():
	m, _ = tiny_master()
	rgb_of = {174: (1, 2, 3), 254: (250, 251, 252)}
	out, info = t.write_palette(m, rgb_of)
	assert info["subs"] == 2 and info["bytes_written"] == 2 * 2 * 3
	assert t.verify_palette_only(m, out, rgb_of) == []
	for k in range(2):
		assert t.sub_palette(out, k)[174] == (1, 2, 3)


def test_write_palette_refuses_the_key_and_out_of_band_entries():
	m, _ = tiny_master()
	with pytest.raises(t.Refusal):
		t.write_palette(m, {255: (0, 0, 0)})
	with pytest.raises(t.Refusal):
		t.write_palette(m, {100: (0, 0, 0)})


def test_verify_catches_a_changed_picture_byte():
	m, _ = tiny_master()
	rgb_of = {174: (1, 2, 3)}
	out, _ = t.write_palette(m, rgb_of)
	subs = t.subs_of(out)
	i = subs[0][0] + t.items_of(out[subs[0][0]:subs[0][0] + subs[0][1]])[1][0] + 8   # a picture byte
	bad = bytearray(out)
	bad[i] ^= 1
	problems = t.verify_palette_only(m, bytes(bad), rgb_of)
	assert any("outside the palette slots" in p for p in problems)


def test_verify_catches_a_wrong_palette_byte():
	m, _ = tiny_master()
	rgb_of = {174: (1, 2, 3)}
	out, _ = t.write_palette(m, rgb_of)
	bad = bytearray(out)
	subs = t.subs_of(bad)
	io, first, count = t.palette_item(bad[subs[1][0]:subs[1][0] + subs[1][1]])
	o = subs[1][0] + io + t.PAL_HDR + 3 * (174 - first)
	bad[o] = 9
	problems = t.verify_palette_only(m, bytes(bad), rgb_of)
	assert problems and any("reads back" in p for p in problems)


def test_marker_item_is_one_solid_entry():
	cmap = t.window_map([3, 4, 5, 6, 7, 9, 11, 12, 15], WINDOW)   # the full orc colour list, as the CLI uses
	buf, meta = t.build_marker_per_id(3, cmap)
	items = t.read_glib(buf)
	assert len(items) == 2
	assert meta["marker_entry"] == 254 and meta["name"] == "CPIC1003.TLB"
	assert len(items[0]) == 8 + 24 * 24


# --------------------------------------------------------------------------
# Real data (skip unless both env vars are set)
# --------------------------------------------------------------------------

needs_real = pytest.mark.skipif(not (FRUA and POR), reason="needs OPENUA_FRUA_DOS and OPENUA_POR_INSTALL")


def _disk2(name):
	return Path(FRUA) / "DISK2" / name


@needs_real
def test_real_every_combat_palette_matches_stock_cpic_over_144_to_254():
	cpic = _disk2("CPIC.TLB").read_bytes()
	m = a4d.parse_master(cpic)
	pal = cpic[m["pal_off"]:m["ptrs"][2]]
	stock = {144 + i: tuple(pal[8 + 3 * i:11 + 3 * i]) for i in range(112)}
	for fn in ("DUNGCOM.TLB", "WILDCOM.TLB"):
		b = _disk2(fn).read_bytes()
		assert t.subs_of(b), fn
		for k in range(len(t.subs_of(b))):
			sp = t.sub_palette(b, k)
			for a in range(144, 255):
				assert sp[a] == stock[a], (fn, k + 1, a)


@needs_real
def test_real_window_is_unused_by_wildcom_pictures_and_dungcom_pictures():
	for fn in ("WILDCOM.TLB", "DUNGCOM.TLB"):
		c = t.usage_of_subs(_disk2(fn).read_bytes())
		assert all(c[a] == 0 for a in WINDOW), fn


@needs_real
def test_real_dungcom_sub3_uses_entry_206_outside_the_window():
	c = t.usage_of_subs(_disk2("DUNGCOM.TLB").read_bytes())
	assert c[206] == 87
	assert 206 not in WINDOW


@needs_real
def test_real_stock_sub_header_word_is_its_item_count():
	b = _disk2("DUNGCOM.TLB").read_bytes()
	off, ln = t.subs_of(b)[0]
	sub = b[off:off + ln]
	assert struct.unpack_from("<H", sub, 8)[0] == len(t.items_of(sub)) == 27


@needs_real
def test_real_cycle_ranges_sit_below_the_window():
	b = _disk2("DUNGCOM.TLB").read_bytes()
	for k, (off, ln) in enumerate(t.subs_of(b)):
		sub = b[off:off + ln]
		io, first, count = t.palette_item(sub)
		tail = sub[io + t.PAL_HDR + 3 * count: io + t.items_of(sub)[0][1]]
		if tail:
			assert tail[1] < 144 and tail[2] < 144, (k + 1, tail.hex())


@needs_real
def test_real_ckit_has_the_combat_name_formats():
	ckit = (Path(FRUA) / "CKIT.EXE").read_bytes()
	for s in (b"CPIC1%03d.tlb", b"WildCom1", b"DungCom1"):
		assert s in ckit, s


@needs_real
def test_real_window_build_verifies_and_stock_is_untouched(tmp_path):
	stock = _disk2("DUNGCOM.TLB").read_bytes()
	rgb_of = t.rgb_map(t.window_map([3, 4, 5, 6, 7, 9, 11, 12, 15], WINDOW))
	out, info = t.write_palette(stock, rgb_of)
	assert t.verify_palette_only(stock, out, rgb_of) == []
	assert info["subs"] == 5 and info["bytes_written"] == 5 * 9 * 3
	assert _disk2("DUNGCOM.TLB").read_bytes() == stock


@needs_real
def test_real_per_id_container_has_two_orc_banks():
	cmap = t.window_map([3, 4, 5, 6, 7, 9, 11, 12, 15], WINDOW)
	buf, meta = t.build_per_id(Path(POR) / "POOLRAD", "CPIC2", 4, cmap, 3)
	items = t.read_glib(buf)
	assert len(items) == 2 and items[0] == items[1] and len(items[0]) == 8 + 24 * 24
	assert struct.unpack_from("<H", buf, 8)[0] == 2 and meta["name"] == "CPIC1003.TLB"


@needs_real
def test_real_cli_refuses_an_out_folder_outside_data(tmp_path):
	rc = t.main(["--master", str(_disk2("DUNGCOM.TLB")), "--orc-report",
				 str(REPO / "data" / "work" / "gfx-a4d" / "least-planar" / "report.json"),
				 "--out", str(tmp_path / "x")])
	assert rc == 2
