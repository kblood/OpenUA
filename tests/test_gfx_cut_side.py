"""Tests for tools/gfx_cut_side.py (task C3, docs/gfx-cut-side.md).

Synthetic tests run everywhere: exact crop, index mapping, header and anchor values from a fake PoR frame, the
spec and writer round trip, and the refusals. The real-install test renders a retail slot and SKIPS when the
Pool of Radiance install is absent (or the path is not set by OPENUA_POR_INSTALL).
"""
import os
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import gfx_cut_side as gcs   # noqa: E402
import gfx_glib_writer as gw  # noqa: E402
import gfx_por_region as gpr  # noqa: E402
import gfx_view_assemble as gva  # noqa: E402
import wall_extract as we    # noqa: E402

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))


def _fake_frame():
    """88x88 frame: opaque index (x + y) % 16 everywhere, except None and key 13 at a few cells."""
    f = [[(x + y) % 16 for x in range(88)] for y in range(88)]
    f[0][0] = None       # nothing drawn
    f[1][1] = 13         # key with nothing under it
    f[2][3] = 15         # opaque
    f[10][15] = None     # last pixel of the H rect
    f[0][72] = 13        # top-left pixel of the I rect
    return f


# --- rectangles, mapping, anchors (no install needed) --------------------------------------------

def test_run_rect_h_and_i_match_documented_rectangles():
    assert gcs.run_rect("H") == (0, 0, 16, 88)
    assert gcs.run_rect("I") == (72, 0, 16, 88)


def test_run_rect_refuses_non_side_runs():
    with pytest.raises(gcs.Refusal):
        gcs.run_rect("G")


def test_mapping_rows_for_each_cut_slice():
    rows0 = gcs.mapping_for_slice(0)
    assert [(r["idx"], r["run"], r["side"]) for r in rows0] == [(9, "H", "left"), (10, "I", "right")]
    assert [r["idx"] for r in gcs.mapping_for_slice(1)] == [19, 20]
    assert [r["idx"] for r in gcs.mapping_for_slice(3)] == [37, 38]
    assert [r["idx"] for r in gcs.mapping_for_slice(4)] == [46, 47]


def test_slice_two_has_no_exact_side_piece_and_refuses():
    with pytest.raises(gcs.Refusal, match="no exact side piece"):
        gcs.mapping_for_slice(2)


def test_pane_anchors_round_trip_through_jt1135():
    # Pane (0,0) is screen (24,24): top = 8000 + 12 = 8012 (boot.c:15476 passes 8012 to jt199).
    assert gcs.pane_anchor((0, 0, 16, 88)) == (8012, 8012)
    # Pane x = 72 is screen 96: top = 8000 + 48.
    assert gcs.pane_anchor((72, 0, 16, 88)) == (8048, 8012)
    for x in (0, 72):
        top, _left = gcs.pane_anchor((x, 0, 16, 88))
        assert gva.jt1135(top) == gva.PANE_LO + x


# --- crop, index mapping and header (synthetic) --------------------------------------------------

def test_index_byte_mapping_and_transparency():
    assert gcs.index_byte(None) == 255          # nothing drawn
    assert gcs.index_byte(13) == 255            # key with nothing under it
    assert gcs.index_byte(0) == 32              # EGA 0 -> CLUT 32
    assert gcs.index_byte(15) == 47             # EGA 15 -> CLUT 47
    with pytest.raises(gcs.Refusal):
        gcs.index_byte(16)
    with pytest.raises(gcs.Refusal):
        gcs.index_byte(True)


def test_crop_exact_values_from_fake_frame():
    f = _fake_frame()
    rows = gcs.crop(f, (0, 0, 16, 88))
    assert len(rows) == 88 and all(len(r) == 16 for r in rows)
    assert rows[0][0] == 255                    # frame (0,0) is None
    assert rows[1][1] == 255                    # frame (1,1) is key 13 with nothing under it
    assert rows[2][3] == 32 + 15                # frame (2,3) = 15 opaque
    assert rows[10][15] == 255                  # frame (10,15) is None
    assert rows[5][7] == 32 + ((7 + 5) % 16)    # ordinary opaque pixel
    # the I rect is taken from x = 72..87
    rows_i = gcs.crop(f, (72, 0, 16, 88))
    assert rows_i[0][0] == 255                  # frame (0,72) is key 13
    assert rows_i[5][1] == 32 + ((73 + 5) % 16)


def test_crop_refuses_bad_rect_and_frame():
    f = _fake_frame()
    with pytest.raises(gcs.Refusal):
        gcs.crop(f, (80, 0, 16, 88))            # runs past the right edge
    with pytest.raises(gcs.Refusal):
        gcs.crop([[0] * 87 for _ in range(88)], (0, 0, 16, 88))


def test_header_fields_and_encoded_piece_bytes():
    hf = gcs.header_fields((72, 0, 16, 88))
    assert hf == {"height": 88, "width": 16, "y_bearing": 0, "x_bearing": 0}
    rows = gcs.crop(_fake_frame(), (72, 0, 16, 88))
    data = gcs.encode_side_piece(rows, (72, 0, 16, 88))
    # 8-byte header: height u16, y s16, x s16, width/8 u8, flags 0xC5 (gfx_glib_writer.PIECE_FLAGS)
    assert data[:8] == struct.pack(">HhhBB", 88, 0, 0, 2, 0xC5)
    body = data[8:]
    assert len(body) == 88 * 16
    assert body[0] == 255                        # frame (0,72) is key 13
    assert body[1] == 32 + ((73 + 0) % 16)       # frame (0,73) = (73+0)%16 opaque


def test_cut_frames_gives_exactly_the_mapped_pieces():
    f = _fake_frame()
    cut = gcs.cut_frames({"H": f, "I": f}, 0)
    assert sorted(cut) == [9, 10]
    assert gva.Piece.from_bytes(cut[9]).width == 16
    assert gva.Piece.from_bytes(cut[10]).height == 88


# --- spec, writer and read-back (synthetic) -----------------------------------------------------

def test_spec_has_47_items_with_placeholders_and_round_trips_through_writer(tmp_path):
    f = _fake_frame()
    cut = gcs.cut_frames({"H": f, "I": f}, 0)
    spec = gcs.build_spec(cut)
    assert len(spec["sets"]) == 1
    pieces = spec["sets"][0]["pieces"]
    assert len(pieces) == gcs.SET_PIECES
    assert pieces[9 - 1]["height"] == 88 and pieces[10 - 1]["height"] == 88
    assert pieces[1 - 1]["height"] == 0          # placeholder: height 0, width 8 (A7)
    base = tmp_path
    sets = gw._load_sets(spec, str(base))
    lib = sets[0]
    gla = we.glib_entries(lib)
    assert len(gla) == 48                        # palette + 47 pieces
    p9 = we.piece(lib, 9)
    assert (p9["h"], p9["w"], p9["yb"], p9["xb"]) == (88, 16, 0, 0)
    assert p9["px"][:16 * 88] == gva.Piece.from_bytes(cut[9]).pixels
    p10 = we.piece(lib, 10)
    assert p10["px"][:16 * 88] == gva.Piece.from_bytes(cut[10]).pixels
    assert we.piece(lib, 1)["h"] == 0


def test_assembled_pane_places_side_pieces_at_documented_positions():
    f = _fake_frame()
    cut = gcs.cut_frames({"H": f, "I": f}, 0)
    pieces = [None] * 48
    blits = []
    for row in gcs.mapping_for_slice(0):
        pieces[row["idx"]] = gva.Piece.from_bytes(cut[row["idx"]])
        top, left = gcs.pane_anchor(tuple(row["rect"]))
        blits.append(gva.Blit(0, 0, row["idx"], top, left, "near", 114, row["facet"], row["depth_label"]))
    pane = gva.assemble_view(pieces, blits=blits)
    # pane (x, y) of the H piece is frame (x, y) of H: value 32 + ((x + y) % 16) where the piece is opaque
    assert pane[5][7] == 32 + ((7 + 5) % 16)
    assert pane[0][0] is None                    # transparent in the piece
    assert pane[2][3] == 32 + 15
    assert pane[0][72] is None                   # the I piece's key pixel at pane (72,0)
    assert pane[5][72 + 1] == 32 + ((73 + 5) % 16)


# --- write refusals (no render, no install) -----------------------------------------------------

def test_out_must_be_under_a_data_folder(tmp_path):
    with pytest.raises(gcs.Refusal, match="under a folder named data"):
        gcs.write_cut(tmp_path, 1, 1, 0, 1, tmp_path / "out")


def test_out_must_be_new_or_empty(tmp_path):
    out = tmp_path / "data" / "out"
    out.mkdir(parents=True)
    (out / "stale.txt").write_text("x")
    with pytest.raises(gcs.Refusal, match="new or empty"):
        gcs._check_out(out, tmp_path / "install")


def test_slice_two_write_refused_before_anything_is_written(tmp_path):
    out = tmp_path / "data" / "out"
    with pytest.raises(gcs.Refusal, match="no exact side piece"):
        gcs.write_cut(tmp_path / "install", 1, 1, 0, 3, out)   # slot 3 = slice 2
    assert not out.exists()


# --- real install: SKIPS when the Pool of Radiance install is absent ----------------------------

@pytest.mark.skipif(not (REAL_INSTALL / "WALLDEF1.DAX").exists(),
                    reason="Pool of Radiance install not present (set OPENUA_POR_INSTALL)")
def test_real_install_area1_slot1_cut_validates_and_reads_back(tmp_path):
    out = tmp_path / "data" / "area1-slot1"
    doc = gcs.write_cut(REAL_INSTALL, 1, 1, 0, 1, out)
    assert doc["readback"]["mismatch"] == []
    assert doc["readback"]["items"] == 48
    pieces = doc["validation"]["pieces"]
    assert [p["idx"] for p in pieces] == [9, 10]
    # Isolated run vs cut piece: crop, palette and placement only. Must be exact.
    assert all(p["isolated"]["diff"] == 0 for p in pieces)
    # Uniform scene vs the cut: exact for this slot (the run is the whole wall here).
    assert all(p["scene"]["diff"] == 0 for p in pieces)
    assert (out / "per_id" / "8x8d1001.ctl").exists()
    assert (out / "spec.json").exists()
