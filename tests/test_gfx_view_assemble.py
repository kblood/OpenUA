"""gfx_view_assemble — host model of the FRUA first-person pane.

Synthetic pieces with known pixels pin the placement arithmetic (jt1135,
the jt114 top/left swap, bearings, the 24..112 clip, transparency, overwrite
order). The real-data smoke test reads data/work/por-openua-areatest-20261117a
/8X8DB.ctl and skips when that file is absent.
"""
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gfx_view_assemble as gva  # noqa: E402
from gfx_view_assemble import Piece, place, piece_origin, jt1135, new_pane  # noqa: E402

CTL = ROOT / "data" / "work" / "por-openua-areatest-20261117a" / "8X8DB.ctl"


def solid(w, h, rows=None, yb=0, xb=0):
    """Piece of width w, height h. `rows` (list of lists) overrides pixels."""
    if rows is None:
        px = bytes((r * w + c) % 200 + 1 for r in range(h) for c in range(w))
    else:
        px = bytes(v for row in rows for v in row)
    return Piece(h, yb, xb, w, 0xC5, px)


def pane_val(pane, X, Y):
    """Pane value at SCREEN coordinate (X, Y)."""
    return pane[Y - 24][X - 24]


# --- jt1135 ----------------------------------------------------------------

def test_jt1135_doubles_above_6000_and_passes_below():
    assert jt1135(8016, 2) == 32
    assert jt1135(8000, 2) == 0
    assert jt1135(7992, 2) == -16
    assert jt1135(6000, 2) == 6000      # <= 6000 passes through unscaled
    assert jt1135(8016, 3) == 48        # scale 3 when g_a5_2347 == 0


# --- origin: top -> X, left -> Y, bearings subtracted ----------------------

def test_origin_top_drives_x_left_drives_y():
    p = solid(8, 2)
    assert piece_origin(p, 8016, 8020) == (32, 40)
    assert piece_origin(p, 8020, 8016) == (40, 32)


def test_origin_matches_geometry_doc_idx30_example():
    # docs/gfx-frua-piece-geometry.md finding 2: idx 30 at left 8032 with
    # ybear -2 gives Y0 = 66.
    p = solid(8, 8, yb=-2)
    assert piece_origin(p, 8032, 8032)[1] == 66


def test_negative_bearings_shift_the_origin_the_other_way():
    p = solid(8, 8, yb=-2, xb=-3)
    # X0 = 2*(8016-8000) - (-3) = 35 ; Y0 = 2*(8016-8000) - (-2) = 34
    assert piece_origin(p, 8016, 8016) == (35, 34)
    pane = place(new_pane(), p, 8016, 8016)
    assert pane[34 - 24][35 - 24] == p.at(0, 0)
    assert pane[34 - 24][34 - 24] is None  # one column left of X0 is untouched


def test_positive_bearing_moves_piece_left_and_up():
    p = solid(8, 8, yb=2, xb=3)
    assert piece_origin(p, 8016, 8016) == (29, 30)


def test_pixel_rc_lands_at_origin_plus_rc():
    p = solid(4, 3)
    pane = place(new_pane(), p, 8016, 8016)
    for r in range(3):
        for c in range(4):
            assert pane_val(pane, 32 + c, 32 + r) == p.at(r, c)


# --- clipping to the 24..112 hole ------------------------------------------

def test_clip_right_edge():
    # X0 = 2*(8052-8000) = 104; width 16 -> screen 104..119, visible 104..111
    p = solid(16, 2)
    pane = place(new_pane(), p, 8052, 8016)    # Y0 = 32 -> pane row 8
    assert pane[8][80] == p.at(0, 0)           # screen 104 = pane col 80
    assert pane[8][87] == p.at(0, 7)           # screen 111 = pane col 87
    assert sum(1 for x in range(88) if pane[8][x] is not None) == 8


def test_clip_left_edge():
    # X0 = 2*(8008-8000) = 16; width 16 -> screen 16..31, visible 24..31
    p = solid(16, 2)
    pane = place(new_pane(), p, 8008, 8016)
    assert pane[8][0] == p.at(0, 8)            # screen 24 = piece col 8
    assert pane[8][7] == p.at(0, 15)
    assert sum(1 for x in range(88) if pane[8][x] is not None) == 8


def test_clip_bottom_and_top_edges():
    # Y0 = 2*(8052-8000) = 104; height 16 -> rows 104..119, visible 104..111
    p = solid(2, 16)
    # X0 = 24 (top 8012) -> pane col 0. Y0 = 104 -> rows 104..119, visible 104..111
    pane = place(new_pane(), p, 8012, 8052)
    assert pane[87][0] == p.at(7, 0)           # screen row 111
    assert sum(1 for y in range(88) if pane[y][0] is not None) == 8
    # Y0 = 16 -> rows 16..31, visible 24..31 = piece rows 8..15
    pane = place(new_pane(), p, 8012, 8008)
    assert pane[0][0] == p.at(8, 0)
    assert sum(1 for y in range(88) if pane[y][0] is not None) == 8


def test_fully_outside_draws_nothing():
    p = solid(8, 8)
    pane = place(new_pane(), p, 8000, 8000)    # origin (0,0): 8x8 at 0..7 is clipped
    assert gva.drawn_count(pane) == 0
    pane = place(new_pane(), p, 8200, 8200)    # origin (400,400)
    assert gva.drawn_count(pane) == 0


def test_below_6000_is_not_scaled():
    # jt1135 passes top=5000 through, so X0 = 5000 - xb: far off the pane.
    p = solid(8, 8)
    assert piece_origin(p, 5000, 5000) == (5000, 5000)
    assert gva.drawn_count(place(new_pane(), p, 5000, 5000)) == 0


# --- transparency and overwrite order --------------------------------------

def test_index_255_is_transparent_and_keeps_earlier_pixels():
    rows = [[7, 255], [255, 9]]
    p = solid(2, 2, rows=rows)
    pane = new_pane()
    pane[8][9] = 4          # screen (33,32): under a 255 pixel, must survive
    pane[9][8] = 5          # screen (32,33): under a 255 pixel, must survive
    place(pane, p, 8016, 8016)  # origin (32,32)
    assert pane[8][8] == 7      # screen (32,32) = piece (0,0)
    assert pane[8][9] == 4
    assert pane[9][8] == 5
    assert pane[9][9] == 9      # screen (33,33) = piece (1,1)


def test_transparent_leaves_existing_value():
    p = solid(2, 1, rows=[[255, 9]])
    pane = new_pane()
    pane[8][8] = 42
    place(pane, p, 8016, 8016)
    assert pane[8][8] == 42
    assert pane[8][9] == 9


def test_later_blit_overwrites_earlier_and_order_matters():
    a = solid(4, 4, rows=[[1] * 4] * 4)      # origin X 32..35, Y 32..35
    b = solid(4, 4, rows=[[2] * 4] * 4)      # top 8017 -> X0 = 34: overlap X 34..35
    ab = new_pane()
    place(ab, a, 8016, 8016)
    place(ab, b, 8017, 8016)                 # b later: b wins
    ba = new_pane()
    place(ba, b, 8017, 8016)
    place(ba, a, 8016, 8016)                 # a later: a wins
    assert ab[8][10] == 2 and ba[8][10] == 1  # screen (34,32) in the overlap
    assert ab[8][8] == 1 and ba[8][8] == 1    # non-overlap pixels are unchanged


# --- piece bytes and the wall set reader -----------------------------------

def test_piece_bytes_round_trip_and_truncation():
    p = solid(16, 3, yb=-5, xb=-7)
    q = Piece.from_bytes(p.to_bytes())
    assert q == p
    with pytest.raises(ValueError):
        Piece.from_bytes(p.to_bytes()[:-1])
    with pytest.raises(ValueError):
        Piece.from_bytes(b"\x00\x01")


def test_piece_header_is_big_endian_signed_bearings():
    raw = struct.pack(">Hhh", 1, -2, -3) + bytes([1, 0xC5]) + bytes([5, 6, 7, 8, 9, 10, 11, 12])
    p = Piece.from_bytes(raw)
    assert (p.height, p.y_bearing, p.x_bearing, p.width) == (1, -2, -3, 8)
    assert p.pixels == bytes([5, 6, 7, 8, 9, 10, 11, 12])


# --- documented 25-slot frame ----------------------------------------------

def test_trace25_blit_list_matches_doc_counts():
    bl = gva.corridor_blits()
    assert len(bl) == 31                       # 25 slots, 6 with a far cap
    assert len({b.slot for b in bl}) == 25
    slot_group = {}
    for b in bl:
        slot_group.setdefault(b.slot, b.group)
    counts = {}
    for g in slot_group.values():
        counts[g] = counts.get(g, 0) + 1
    assert counts == {0: 7, 1: 15, 2: 3}       # the doc's group histogram
    assert all(1 <= b.idx <= 47 for b in bl if b.role == "near")


def test_near_facet_depth_matches_geometry_doc_base_table():
    assert gva.near_facet_depth(1) == (0, -1)
    assert gva.near_facet_depth(2) == (0, 0)
    assert gva.near_facet_depth(10) == (0, 8)
    assert gva.near_facet_depth(11) == (1, -1)
    assert gva.near_facet_depth(30) == (3, 0)
    assert gva.near_facet_depth(42) == (4, 3)
    assert gva.near_facet_depth(47) == (4, 8)


def test_assemble_walls_filter_keeps_only_listed_facet_depth():
    pieces = [None] + [solid(8, 8) for _ in range(47)]
    all_pane = gva.assemble_view(pieces, None)
    none_pane = gva.assemble_view(pieces, set())
    assert gva.drawn_count(none_pane) == 0
    assert gva.drawn_count(all_pane) > 0
    one = gva.assemble_view(pieces, {(0, 0)})
    assert 0 < gva.drawn_count(one) < gva.drawn_count(all_pane)


def test_assemble_missing_piece_raises():
    blits = [gva.Blit(0, 0, 5, 8016, 8016, "near", 114, 0, 0)]
    with pytest.raises(ValueError):
        gva.assemble_view([None, solid(8, 8)], None, blits=blits)


# --- PNG output -------------------------------------------------------------

def _decode(png):
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, w, h = 8, b"", None, None
    while pos < len(png):
        n, = struct.unpack_from(">I", png, pos)
        tag = png[pos + 4:pos + 8]
        body = png[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            w, h = struct.unpack_from(">II", body, 0)
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    rows = []
    stride = 1 + w * 3
    for y in range(h):
        assert raw[y * stride] == 0
        rows.append(raw[y * stride + 1:(y + 1) * stride])
    return w, h, rows


def test_png_dimensions_and_gray_ramp():
    pane = new_pane()
    pane[0][0] = 10
    png = gva.to_png(pane, None)
    w, h, rows = _decode(png)
    assert (w, h) == (88, 88)
    assert tuple(rows[0][0:3]) == (40, 40, 40)            # v*4
    assert tuple(rows[1][0:3]) == gva.BACKGROUND_RGB       # undrawn


def test_png_ega_and_missing_palette_colours():
    pane = new_pane()
    pane[0][0], pane[0][1], pane[0][2] = 15, 1, 200
    _, _, rows = _decode(gva.to_png(pane, "ega"))
    assert tuple(rows[0][0:3]) == (255, 255, 255)
    assert tuple(rows[0][3:6]) == (0, 0, 170)
    assert tuple(rows[0][6:9]) == gva.MISSING_RGB


def test_png_sequence_palette_and_scale():
    pane = new_pane()
    pane[0][0] = 2
    pal = [(0, 0, 0), (1, 2, 3), (9, 8, 7)]
    w, h, rows = _decode(gva.to_png(pane, pal, scale=2))
    assert (w, h) == (176, 176)
    assert tuple(rows[0][0:3]) == (9, 8, 7)
    assert tuple(rows[0][3:6]) == (9, 8, 7)                # scale 2 duplicates


# --- real data (skips when the install-derived library is absent) ----------

@pytest.mark.skipif(not CTL.exists(), reason="8X8DB.ctl not present (data/ is git-ignored)")
def test_real_set5_geometry_and_corridor_render():
    pieces = gva.load_set(CTL, 5)
    assert len(pieces) == 48 and pieces[0] is None
    p42 = pieces[42]
    # docs/gfx-frua-piece-geometry.md table, set 5 idx 42: 24x17
    assert (p42.width, p42.height) == (24, 17)
    pal = gva.set_palette(CTL, 5)
    assert sum(1 for c in pal if c is not None) == 37
    corridor = gva.assemble_view(pieces, None)
    assert gva.drawn_count(corridor) > 0
    png = gva.to_png(corridor, pal, scale=4)
    assert _decode(png)[:2] == (352, 352)
