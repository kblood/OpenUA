"""Tests for tools/gfx_portrait_check.py (G-ART D5e): the portrait PIC file and the binding index.

Synthetic tests need no retail data. Real-data tests read the PoR install (OPENUA_POR_INSTALL, the folder
that holds POOLRAD) and the staged walls-build GEO010 under data/work, and SKIP when either is absent.
Outputs go to a temporary folder under a folder named data; nothing is written to an install.
"""
import os
import random
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_portrait_check as gpk  # noqa: E402
import gfx_pic_dos as gpd  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_ENV = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance")
REAL_INSTALL = Path(_ENV) / "POOLRAD"
NEEDS_INSTALL = pytest.mark.skipif(not (REAL_INSTALL / "HEAD2.DAX").is_file(),
                                   reason="PoR install not present (OPENUA_POR_INSTALL)")
WALLS_GEO = REPO / "data" / "work" / "frua-dos-backup-D5e" / "PORSLICE.DSN" / "GEO010.DAT"
NEEDS_GEO = pytest.mark.skipif(not WALLS_GEO.is_file(), reason="walls-build GEO010 (data/work) absent")
ORC_TLB = REPO / "data" / "work" / "gfx-p2" / "run1" / "PICF1235.TLB"
NEEDS_ORC = pytest.mark.skipif(not ORC_TLB.is_file(), reason="known-good orc PICF1235 (data/work) absent")


def _out(tmp_path, name):
    p = tmp_path / "data" / name
    p.mkdir(parents=True)
    return p / "out"


# --------------------------------------------------------------------------
# Synthetic: the independent codec
# --------------------------------------------------------------------------


def _random_picture(seed, w=88, h=12):
    rng = random.Random(seed)
    pix = bytearray()
    for _ in range(h):
        row = []
        while len(row) < w:
            v = rng.randrange(0, 4) + 32
            n = rng.choice([1, 1, 2, 3, 5, 40])
            row += [v] * n
        pix += bytes(row[:w])
    return bytes(pix)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_codec_round_trip_on_synthetic_rows(seed):
    w, h = 88, 12
    pix = _random_picture(seed, w, h)
    payload = gpk.encode_m18(pix, w, h)
    assert gpk.decode_m18(payload, w, h) == pix


def test_plane_interleave_is_its_own_inverse_per_row():
    row = bytes(range(88))
    assert gpk.deinterleave_row(gpk.interleave_row(row, 88), 88) == row


def test_decoder_refuses_a_run_that_crosses_the_row():
    # a 128-byte repeat in a row of 88 bytes: the run would cross the row boundary
    with pytest.raises(gpk.Refusal):
        gpk.decode_row_stream(bytes([257 - 128, 7]), 0, 88)
    # a literal of 90 bytes in a row of 88
    with pytest.raises(gpk.Refusal):
        gpk.decode_row_stream(bytes([89]) + bytes(90), 0, 88)
    # a row that is exactly 88 bytes is accepted and ends on the boundary
    row, pos = gpk.decode_row_stream(bytes([257 - 88, 5]), 0, 88)
    assert row == bytes([5]) * 88 and pos == 2


def test_repack_keeps_the_wrapper_header():
    pix = _random_picture(9, 88, 88)
    wrapper = bytes.fromhex("5800000000001612") + b"\x00" * 4
    item = gpk.repack_with_wrapper(wrapper, pix, 88, 88)
    assert item[:8] == wrapper[:8]
    assert gpk.pixels_of_pic_item(item)[2] == pix


def test_bad_method_is_refused():
    item = bytes.fromhex("5800000000001613") + b"\x00" * 8
    with pytest.raises(gpk.Refusal):
        gpk.pixels_of_pic_item(item)


# --------------------------------------------------------------------------
# Real data: composite vs source, and the binding index
# --------------------------------------------------------------------------


@NEEDS_INSTALL
def test_composite_pixels_decode_to_the_source_frames(tmp_path):
    comp = gpd.build_dos_pic(gpk.ppd_frame(REAL_INSTALL, 8))
    w, h, pix = gpk.pixels_of_pic_item(gpk.items_of(comp)[1])
    src = bytes(gpk.FRUA_BASE + v for v in gpk.composite_pixels(REAL_INSTALL, 8))
    assert (w, h) == (88, 88)
    assert pix == src


@NEEDS_INSTALL
@NEEDS_ORC
def test_composite_and_orc_share_wrapper_and_palette():
    comp = gpd.build_dos_pic(gpk.ppd_frame(REAL_INSTALL, 8))
    ci = gpk.items_of(comp)
    oi = gpk.items_of(ORC_TLB.read_bytes())
    assert oi[0] == ci[0]
    assert oi[1][:8] == ci[1][:8]


@NEEDS_INSTALL
@NEEDS_ORC
def test_second_encoder_reproduces_the_composite_pixels():
    comp = gpd.build_dos_pic(gpk.ppd_frame(REAL_INSTALL, 8))
    ci = gpk.items_of(comp)
    _, _, pix = gpk.pixels_of_pic_item(ci[1])
    alt = gpk.repack_with_wrapper(gpk.items_of(ORC_TLB.read_bytes())[1], pix, 88, 88)
    assert gpk.pixels_of_pic_item(alt)[2] == pix


@NEEDS_GEO
def test_walked_orc_combat_is_index_17_hooked_at_col1_row13():
    hooks = gpk.hooks_by_event(WALLS_GEO.read_bytes())
    assert (1, 13) in hooks[17]
    assert (1, 13) not in hooks.get(18, [])


@NEEDS_GEO
def test_d5d_bindings_were_not_the_walked_event():
    # D5d (T15.19) bound 0-based 2 and 18; the walk fires 0-based 17 (routes.json R_A3: fires event 17)
    hooks = gpk.hooks_by_event(WALLS_GEO.read_bytes())
    assert (1, 13) not in hooks.get(2, [])
    assert (1, 13) not in hooks.get(18, [])
    assert hooks[18] == [(0, 7)]
    assert (9, 12) in hooks[3]


@NEEDS_GEO
def test_variant_changes_only_the_two_picture_bytes(tmp_path):
    pic = b"x" * 10          # the variant builder does not read the picture bytes
    out = _out(tmp_path, "gfx-test")
    src_before = WALLS_GEO.read_bytes()
    gpk.build_variant(WALLS_GEO.parent, "GEO010.DAT", 17, 235, "PICF1235.TLB", pic, out)
    a = src_before
    b = (out / "GEO010.DAT").read_bytes()
    diffs = [i for i in range(len(a)) if a[i] != b[i]]
    assert len(diffs) == 2 and len(a) == len(b)
    assert (b[diffs[0]], b[diffs[1]]) == (235, 128)       # byte 6 = id, byte 7 = PIC arm
    assert (out / "PICF1235.TLB").read_bytes() == pic
    assert WALLS_GEO.read_bytes() == src_before           # the source design is untouched


@NEEDS_GEO
def test_start_variant_moves_entry_onto_the_hook(tmp_path):
    comp_tlb = b"x" * 10
    out = _out(tmp_path, "gfx-test")
    meta = gpk.build_start_variant(WALLS_GEO.parent, "GEO010.DAT", 3, 233, "PICF1233.TLB", comp_tlb,
                                   out, (12, 9, 6))
    assert meta["entry_point0"] == {"row": 12, "col": 9, "facing": 6}
    assert len(meta["entry_diff_offsets"]) == 2          # the entry row and column only (bytes 6-7 are bound before)
    assert (9, 12) in [tuple(x) for x in meta["hooks_of_event"]]


@NEEDS_GEO
def test_start_variant_refuses_an_entry_off_the_hook(tmp_path):
    out = _out(tmp_path, "gfx-test")
    with pytest.raises(gpk.Refusal):
        gpk.build_start_variant(WALLS_GEO.parent, "GEO010.DAT", 3, 233, "PICF1233.TLB", b"x",
                                out, (4, 15, 6))


def test_validate_out_refuses_a_path_outside_data(tmp_path):
    with pytest.raises(gpk.Refusal):
        gpk.validate_out(tmp_path / "not-under-a-data-folder")
