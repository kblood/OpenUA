"""Tests for tools/gfx_cut_front.py (FRUA facet-0 front-wall cutter from PoR wall slices).

Synthetic frames (fake slices, built in the test) cover the exact crop, the conversion rules, the header and
blit values, the validation diff rule and the read-back. The real-install test reads the Pool of Radiance
install and SKIPS when it is absent. Nothing under the install is written; outputs go to tmp_path.
"""
import os
from pathlib import Path

import pytest

import gfx_cut_front as cf
import gfx_por_region as g
import gfx_view_assemble as va
import wall_extract as we

REPO = Path(__file__).resolve().parent.parent
REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))


def _blank():
    return [[None] * cf.PANE for _ in range(cf.PANE)]


def _pattern(y, x):
    return (y * 5 + x) % 16


def _spec(idx):
    return next(s for s in cf.all_specs() if s["idx"] == idx)


# ---- geometry and headers (no install needed) ----------------------------------------------------

def test_sizes_match_p2_section4_set5():
    specs = cf.all_specs()
    cf.check_geometry(specs)                       # raises if any cut size differs from P2
    got = {s["idx"]: (s["width"], s["height"]) for s in specs}
    assert got == {1: (8, 8), 2: (8, 8), 3: (8, 24), 4: (8, 24), 5: (24, 24), 6: (16, 56),
                   7: (16, 56), 8: (56, 56), 9: (16, 88), 10: (16, 88)}


def test_rects_and_blits_are_exact():
    j = _spec(1)
    assert j["rect"] == [32, 40, 8, 8] and j["region"] == [4, 4, 2, 1] and j["dropped_rows"] == [4]
    assert cf.blit_for(j) == (8028, 8032)           # top = 8000 + (32+24)/2, left = 8000 + (40+24)/2
    d = _spec(5)
    assert d["rect"] == [32, 32, 24, 24] and d["dropped_rows"] == [3]
    assert cf.blit_for(d) == (8028, 8028)
    h = _spec(9)
    assert h["rect"] == [0, 0, 16, 88] and h["dropped_rows"] == []     # exact: nothing cut
    assert cf.blit_for(h) == (8012, 8012)


def test_blit_places_the_rect_with_gfx_view_assemble():
    """The blit from blit_for lands the piece's first pixel at the rect's pane position (place() chain)."""
    for s in cf.all_specs():
        top, left = cf.blit_for(s)
        x0, y0 = va.piece_origin(va.Piece(s["height"], 0, 0, s["width"], 0xC5, b"\0" * 0), top, left)
        assert (x0 - cf.PANE_OFF, y0 - cf.PANE_OFF) == (s["rect"][0], s["rect"][1])


def test_walk_has_every_call_the_table_uses():
    calls = set(cf._calls_facing0())
    for idx, _k, run, col, _cut, _size in cf.FRONT_ROWS:
        assert (run, g.pp.ROW_BASE[run], col) in calls, idx
    with pytest.raises(cf.Refusal):
        cf.cut_spec(1, 9, 5, 1)                      # J has no call at col 5


def test_trace_positions_agree_with_the_table():
    """All 23 P2 trace positions: row = cut top, column = a walk call of the same run."""
    rows = cf.trace_consistency(cf.all_specs())
    assert len(rows) == sum(len(v) for v in cf.TRACE_OBS.values()) == 23
    assert all(r["col_is_walk_call"] and r["row_matches_cut_top"] for r in rows)


# ---- conversion --------------------------------------------------------------------------------

def test_index_conversion_rules():
    assert cf.convert(None) == 255                   # nothing drawn: transparent
    assert cf.convert(13) == 255                     # key: nothing under it in an isolated run
    assert cf.convert(0) == 32 and cf.convert(15) == 47 and cf.convert(14) == 46
    with pytest.raises(cf.Refusal):
        cf.convert(16)
    with pytest.raises(cf.Refusal):
        cf.convert(True)


# ---- crop of a synthetic slice ----------------------------------------------------------------

def test_fake_slice_crop_and_header_are_exact():
    frame = _blank()
    for y in range(cf.PANE):
        for x in range(cf.PANE):
            frame[y][x] = _pattern(y, x)
    frame[41][33] = None                             # undrawn inside the J rect
    frame[42][34] = cf.KEY                           # key inside the J rect
    s = _spec(1)
    h, w, rows = cf.cut_from_frame(frame, s)
    assert (h, w) == (8, 8) and len(rows) == 8 and all(len(r) == 8 for r in rows)
    for r in range(8):
        for c in range(8):
            y, x = 40 + r, 32 + c
            key = (y, x) in {(41, 33), (42, 34)} or _pattern(y, x) == cf.KEY
            want = 255 if key else 32 + _pattern(y, x)
            assert rows[r][c] == want, (r, c)


def test_cut_keeps_only_the_bottom_rows_of_a_run():
    """Piece D (idx 5): the region is rows 3..6 at col 4; the cut keeps rows 4..6 (24 px)."""
    frame = _blank()
    for y in range(cf.PANE):
        for x in range(cf.PANE):
            frame[y][x] = (y // 8) % 16              # value = the cell row, so the kept rows are visible
    h, w, rows = cf.cut_from_frame(frame, _spec(5))
    assert (h, w) == (24, 24)
    assert rows[0][0] == 32 + (32 // 8)             # view row 32 = cell row 4
    assert rows[-1][-1] == 32 + (55 // 8)           # view row 55 = cell row 6


def test_validate_flags_drawn_dropped_row_and_nothing_else():
    frame = _blank()
    s = _spec(1)                                     # J: region rows 4..5, col 4; cut drops row 4
    for r in range(8):
        for c in range(8):
            frame[32 + r][32 + c] = 3                # the dropped cell row (row 4): drawn
            frame[40 + r][32 + c] = 5                # the kept cell row (row 5): drawn
    h, w, rows = cf.cut_from_frame(frame, s)
    val = cf.validate(frame, s, h, w, rows)
    assert val["diff_count"] == 64 and val["diff_in_dropped_rows"] == 64
    assert val["all_diffs_in_dropped_rows"] and val["dropped_row_drawn_in_ref"] == 64
    clean = _blank()
    for r in range(8):
        for c in range(8):
            clean[40 + r][32 + c] = 5
    h2, w2, rows2 = cf.cut_from_frame(clean, s)
    val2 = cf.validate(clean, s, h2, w2, rows2)
    assert val2["diff_count"] == 0 and val2["dropped_row_drawn_in_ref"] == 0


def test_readback_through_wall_extract_matches(tmp_path):
    frame = _blank()
    for y in range(cf.PANE):
        for x in range(cf.PANE):
            frame[y][x] = _pattern(y, x) if (y + x) % 3 else None
    pieces = []
    for s in cf.all_specs():
        h, w, rows = cf.cut_from_frame(frame, s)
        pieces.append({**s, "height": h, "width": w, "y_bearing": 0, "x_bearing": 0, "rows": rows})
    rep = {"pieces": pieces}
    path = tmp_path / "perid.ctl"
    path.write_bytes(cf.build_set_bytes(rep))
    rb = cf.readback(path, rep)
    assert all(r["readback_match"] for r in rb) and len(rb) == 10
    # the set holds the palette at entry 0 and the ten pieces at 1..10
    data = path.read_bytes()
    assert len(we.glib_entries(data)) == 11


# ---- end to end on a synthetic install (no retail data) -----------------------------------------

def test_write_outputs_on_a_synthetic_install(tmp_path):
    import test_gfx_por_region as tgp  # helpers only: the synthetic install writer
    install = tgp.build_install(tmp_path)
    out = tmp_path / "data" / "out"
    doc = cf.write_outputs(install, tgp.AREA, 2, 0, 1, out, wall_id=5)
    assert len(doc["pieces"]) == 10
    assert all(p["readback_match"] for p in doc["pieces"])
    assert (out / "spec.json").is_file() and (out / "cut_report.json").is_file()
    assert [p.name for p in (out / "perid").iterdir()] == ["8x8d1005.ctl"]


def test_out_must_be_under_data_and_new(tmp_path):
    import test_gfx_por_region as tgp
    install = tgp.build_install(tmp_path)
    with pytest.raises(g.Refusal):
        cf.write_outputs(install, tgp.AREA, 2, 0, 1, tmp_path / "nodata")
    busy = tmp_path / "data" / "busy"
    busy.mkdir(parents=True)
    (busy / "x").write_text("x")
    with pytest.raises(g.Refusal):
        cf.write_outputs(install, tgp.AREA, 2, 0, 1, busy)


# ---- real install (SKIPS when absent) --------------------------------------------------------------

REAL = REAL_INSTALL.is_dir() and (REAL_INSTALL / "WALLDEF1.DAX").is_file() and (REAL_INSTALL / "WALLDEF6.DAX").is_file()


@pytest.mark.skipif(not REAL, reason="Pool of Radiance install not found (set OPENUA_POR_INSTALL)")
def test_real_install_clean_slot_and_dropped_row_slot():
    rep = cf.cut_slot(REAL_INSTALL, 1, 1, 0, 1)      # area 1, block 1: the dropped rows are empty
    assert all(p["validation"]["diff_count"] == 0 for p in rep["pieces"])
    assert all(p["validation"]["all_diffs_in_dropped_rows"] for p in rep["pieces"])
    rep6 = cf.cut_slot(REAL_INSTALL, 6, 6, 0, 6)     # area 6, block 6: D and G draw in the dropped row
    diffs = {p["idx"]: p["validation"]["diff_count"] for p in rep6["pieces"]}
    assert diffs == {1: 0, 2: 0, 3: 0, 4: 0, 5: 24, 6: 0, 7: 0, 8: 168, 9: 0, 10: 0}
    assert all(p["validation"]["all_diffs_in_dropped_rows"] for p in rep6["pieces"])
