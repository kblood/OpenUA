"""G-ART A4c: keyed CPIC variant (tools/gfx_cpic_convert.py, --keyed) and the contact sheet.

What is tested: the converter's arithmetic and round trips (synthetic frames, and when the
installs are present the real ORC picture, CPIC2 block 4). Nothing here runs DOS FRUA or
OpenUA. The keyed form is opt-in; the default output is unchanged (checked below).

Real-install tests are skipped unless the env variables are set. They never write into an
install. OPENUA_POR_INSTALL = the Pool of Radiance folder (contains POOLRAD).
OPENUA_FRUA_DOS = the Unlimited Adventures folder (contains DISK2).
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import art_convert as ac  # noqa: E402
import gfx_a4c_contact as ct  # noqa: E402
import gfx_cpic_convert as gcc  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
import prequant  # noqa: E402
from test_gfx_cpic_convert import _cpic_install, ega_grid  # noqa: E402

POR = os.environ.get("OPENUA_POR_INSTALL")
DOS = os.environ.get("OPENUA_FRUA_DOS")
POR_DIR = Path(POR) if POR else None
need_por = pytest.mark.skipif(not (POR_DIR and (POR_DIR / "POOLRAD" / "CPIC2.DAX").exists()),
                              reason="OPENUA_POR_INSTALL not set or POOLRAD/CPIC2.DAX not found")
need_dos = pytest.mark.skipif(not (DOS and (Path(DOS) / "DISK2" / "CPIC.TLB").exists()),
                              reason="OPENUA_FRUA_DOS not set or DISK2/CPIC.TLB not found")


def frame(width, height, values):
    assert len(values) == width * height
    return ppd.Frame(width, height, bytes(values))


def flat(grid):
    return [v for row in grid for v in row]


# --------------------------------------------------------------------------
# Mapping
# --------------------------------------------------------------------------


def test_keyed_index_maps_zero_to_key_and_eight_to_zero_only():
    assert gcc.KEY_INDEX == 255
    assert gcc.keyed_index(0) == 255
    assert gcc.keyed_index(8) == 0
    for v in range(16):
        if v not in (0, 8):
            assert gcc.keyed_index(v) == v


def test_keyed_frame_adds_clut_base_and_keeps_key():
    f = frame(4, 1, [0, 8, 5, 15])
    assert gcc.keyed_frame(f, 32) == [255, 32, 37, 47]
    assert gcc.keyed_frame(f, 144) == [255, 144, 149, 159]


def test_clut_base_must_leave_room_below_the_key():
    f = frame(2, 1, [1, 2])
    with pytest.raises(gcc.Refusal):
        gcc.keyed_frame(f, 245)           # 245 + 15 = 260 > 254
    with pytest.raises(gcc.Refusal):
        gcc.keyed_frame(f, -1)
    gcc.keyed_frame(f, 239)               # 239 + 15 = 254: top of the usable range


# --------------------------------------------------------------------------
# Item and leaf layout
# --------------------------------------------------------------------------


def test_keyed_item_header_is_raw_8bpp_keyed_flags():
    f = frame(16, 2, [(x + 3 * y) % 16 for y in range(2) for x in range(16)])
    item = gcc.keyed_picture_item(f, 32)
    h, yb, xb, w8, flags = struct.unpack(">HhhBB", item[:8])
    assert (h, yb, xb, w8, flags) == (2, 0, 0, 2, 0xC5)
    assert len(item) == 8 + 32            # raw rows, one byte per pixel, even length
    assert item[8] == 255                 # first pixel is PoR 0 -> key


def test_keyed_leaf_has_two_identical_picture_items_and_no_palette():
    f = frame(8, 8, [(x + 3 * y) % 16 for y in range(8) for x in range(8)])
    leaf = gcc.keyed_leaf(f, 32)
    count, offs = prequant.parse_glib(leaf)
    assert count == 2
    a = leaf[offs[0]:offs[1]]
    b = leaf[offs[1]:offs[2]]
    assert a == b
    assert (a[7] & 15) != 8               # not a palette block


def test_decode_keyed_reads_back_transparency_as_none():
    f = frame(8, 1, [0, 1, 8, 2, 3, 0, 15, 8])     # width must be a multiple of 8
    items = gcc.decode_keyed(gcc.keyed_leaf(f, 32))
    assert len(items) == 2
    w, h, px = items[0]
    assert (w, h) == (8, 1)
    assert px == [None, 33, 32, 34, 35, None, 47, 32]
    with pytest.raises(gcc.Refusal):
        gcc.keyed_leaf(frame(4, 2, [0] * 8), 32)  # width 4 is refused


def test_verify_keyed_accepts_its_own_leaf_and_refuses_another_frame():
    grid = ega_grid(8, 8, seed=3)
    f = frame(8, 8, flat(grid))
    leaf = gcc.keyed_leaf(f, 32)
    gcc.verify_keyed(leaf, f, 32)
    other = frame(8, 8, [(v + 1) % 16 for v in flat(grid)])
    with pytest.raises(gcc.Refusal):
        gcc.verify_keyed(leaf, other, 32)


def test_decode_keyed_refuses_the_opaque_flags():
    f = frame(8, 8, [(x + 3 * y) % 16 for y in range(8) for x in range(8)])
    opaque = gpc.glib_leaf([gpc.picture_item(f), gpc.picture_item(f)])
    with pytest.raises(gcc.Refusal):
        gcc.decode_keyed(opaque)


def test_default_leaf_is_still_opaque_packbits_0xC2():
    # The default output is unchanged by A4c: flags 0xC2 (PackBits, opaque), CLUT 32..47.
    f = frame(8, 8, [(x + 3 * y) % 16 for y in range(8) for x in range(8)])
    leaf, _out = gcc.convert_frame(f, swap=False)
    count, offs = prequant.parse_glib(leaf)
    assert count == 2
    assert leaf[offs[0] + 7] == 0xC2
    assert leaf[offs[1] + 7] == 0xC2


def test_convert_block_keyed_on_a_synthetic_install(tmp_path):
    grid = ega_grid(8, 8, seed=5)
    inst = _cpic_install(tmp_path, {"CPIC2": [(3, grid)]})
    name, glib, src = gcc.convert_block(inst, "CPIC2", block_id=3, keyed=True)
    assert name == "cpic1003.ctl"
    px = gcc.decode_keyed(glib)[0][2]
    assert px == [None if v == 0 else (0 + 32 if v == 8 else v + 32) for v in flat(grid)]
    assert src.width == 8 and src.height == 8


def test_clut_base_is_passed_through_convert_block(tmp_path):
    grid = ega_grid(8, 8, seed=9)
    inst = _cpic_install(tmp_path, {"CPIC2": [(1, grid)]})
    _n, glib, _f = gcc.convert_block(inst, "CPIC2", block_id=1, keyed=True, clut_base=144)
    px = gcc.decode_keyed(glib)[0][2]
    assert all(v is None or 144 <= v <= 159 for v in px)


# --------------------------------------------------------------------------
# CLI guards
# --------------------------------------------------------------------------


def test_cli_refuses_keyed_with_swap_and_with_all(tmp_path):
    with pytest.raises(SystemExit):
        gcc.main(["--install", str(tmp_path), "--file", "CPIC2", "--block", "4", "--keyed",
                  "--swap-0-8", "--out", str(tmp_path / "data" / "x")])
    with pytest.raises(SystemExit):
        gcc.main(["--install", str(tmp_path), "--file", "CPIC2", "--all", "--keyed",
                  "--out", str(tmp_path / "data" / "x")])


# --------------------------------------------------------------------------
# Contact sheet (pure drawing; the PNG is a real PNG)
# --------------------------------------------------------------------------


def test_render_panel_transparent_uses_background_colour():
    # 2x1 panel, SCALE columns per pixel: the first pixel is None (background), the second is 15.
    rgb = ct.render_panel(2, 1, [None, 15], bg_ega=8)
    px = [tuple(rgb[i:i + 3]) for i in range(0, len(rgb), 3)]
    assert px[0] == ct.ega_rgb(8)
    assert px[ct.SCALE] == ct.ega_rgb(15)


def test_compose_and_png_signature():
    p = ct.render_panel(2, 2, [0, 1, 2, 3], None)
    W, H, rgb = ct.compose([(2, 2, p), (2, 2, p)])
    assert len(rgb) == W * H * 3
    png = ppd.encode_png(W, H, rgb)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


# --------------------------------------------------------------------------
# Real installs (skipped unless the env variables are set)
# --------------------------------------------------------------------------


@need_por
def test_real_orc_block_keyed_counts_match_the_swap_test():
    # CPIC2 block 4 is the ORC picture of the orc-129 fight. Its counts are the ones the swap
    # test found: 306 pixels of index 0 and 88 of index 8.
    _n, glib, src = gcc.convert_block(POR_DIR / "POOLRAD", "CPIC2", block_id=4, picture_id=3, keyed=True)
    px = gcc.decode_keyed(glib)[0][2]
    assert px.count(None) == 306
    assert sum(1 for v in px if v == 32) == 88          # PoR 8 -> index 0 -> CLUT 32
    assert len(px) == 24 * 24
    assert (src.width, src.height) == (24, 24)


@need_por
def test_real_orc_contact_sheet_writes_png_and_round_trips(tmp_path):
    out = tmp_path / "data" / "orc"
    rep = ct.run(POR_DIR / "POOLRAD", out, "CPIC2", 4, 3)
    assert rep["round_trip"]["opaque_pixels_equal_source_after_swap"] is True
    assert rep["round_trip"]["keyed_pixels_equal_source_mapping"] is True
    assert rep["counts"]["por_index_0"] == 306 and rep["counts"]["por_index_8"] == 88
    assert (out / "contact.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (out / "orc" / "cpic1003.ctl").exists() and (out / "keyed" / "cpic1003.ctl").exists()


@need_dos
def test_dos_stock_cpic_uses_no_index_8_and_key_255_is_magenta():
    # Read only: the stock FRUA CPIC.TLB, converted to GLIB in memory by art_convert.
    raw = (Path(DOS) / "DISK2" / "CPIC.TLB").read_bytes()
    glib = ac.convert(raw, to=b"GLIB")
    count, offs = prequant.parse_glib(glib)
    ents = [glib[offs[i]:offs[i + 1]] for i in range(count)]
    pics = [e for e in ents[2:] if len(e) >= 8 and (e[7] & 15) == 5]
    hist = [0] * 256
    for e in pics:
        h = struct.unpack(">H", e[0:2])[0]
        for v in e[8:8 + e[6] * 8 * h]:
            hist[v] += 1
    assert hist[8] == 0                    # the stock file never uses index 8
    assert hist[255] > hist[0] > 0         # the key is the most used index
    pal = ents[1]
    off = 8 + 3 * (255 - 144)              # palette: first_col 144, 112 entries
    assert tuple(pal[off:off + 3]) == (255, 0, 227)
