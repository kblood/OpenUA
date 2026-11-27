"""Tests for tools/gfx_a0_slot_proof.py (task A0: one PoR wall slot, FRUA pieces vs PoR walk views).

Synthetic tests run everywhere. The real-install tests skip when the Pool of Radiance install is absent
(set OPENUA_POR_INSTALL to point elsewhere). They read the install only and write nothing outside tmp_path.
"""
from __future__ import annotations

import os
import struct
from pathlib import Path

import pytest

import gfx_a0_slot_proof as a0
import gfx_por_region as gpr
import gfx_view_assemble as gva

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))
REAL = REAL_INSTALL.is_dir()


def _blank():
    return [[None] * 88 for _ in range(88)]


# ---------------------------------------------------------------- facet table

def test_facet_table_covers_47_indices_with_the_geometry_doc_wraps():
    t = a0.facet_table()
    assert sorted(t) == list(range(1, 48))
    assert sum(len(v) for v in t.values()) == 50          # 5 facets x 10 depths, 3 wrap duplicates
    assert t[1] == [(0, -1)]
    assert t[10] == [(0, 8)]
    assert t[11] == [(1, -1)]
    assert sorted(t[20]) == [(1, 8), (2, -1)]             # wrap: f1 k=8 and f2 k=-1
    assert sorted(t[29]) == [(2, 8), (3, -1)]
    assert sorted(t[38]) == [(3, 8), (4, -1)]
    assert t[47] == [(4, 8)]


# ---------------------------------------------------------------- pixel rules

def test_classify_truth_table():
    assert a0.classify(None, None) == "both_transparent"
    assert a0.classify(None, 255) == "both_transparent"
    assert a0.classify(gpr.KEY, None) == "both_transparent"      # PoR key with nothing under it
    assert a0.classify(3, 32 + 3) == "match"
    assert a0.classify(3, 32 + 4) == "colour_mismatch"
    assert a0.classify(3, None) == "missing_in_frua"
    assert a0.classify(None, 32 + 3) == "extra_in_frua"


def test_frua_byte_outside_the_band_is_refused():
    with pytest.raises(a0.Refusal):
        a0.frua_value(7)
    with pytest.raises(a0.Refusal):
        a0.frua_value(48)


def test_dropped_pixel_rows():
    assert a0.dropped_pixel_rows([4]) == set(range(32, 40))
    assert a0.dropped_pixel_rows([]) == set()


def test_diff_frames_counts_each_class_and_dropped_rows():
    por = _blank()
    pane = _blank()
    por[0][0] = 5
    pane[0][0] = None                 # missing in FRUA, row 0
    por[40][3] = 2
    pane[40][3] = 32 + 9              # colour mismatch, row 40
    pane[41][3] = 32 + 1              # extra in FRUA, row 41
    d = a0.diff_frames(por, pane, dropped_rows={0})
    assert d["counts"]["missing_in_frua"] == 1
    assert d["counts"]["colour_mismatch"] == 1
    assert d["counts"]["extra_in_frua"] == 1
    assert d["total_diff"] == 3
    assert d["diff_in_dropped_rows"] == 1
    assert d["diff_bbox_xyXY"] == [0, 0, 3, 41]
    assert d["por_opaque"] == 2 and d["frua_opaque"] == 2


def test_identical_frames_have_zero_diff():
    por = _blank()
    por[10][10] = 4
    pane = _blank()
    pane[10][10] = 36
    d = a0.diff_frames(por, pane, set())
    assert d["total_diff"] == 0 and d["diff_bbox_xyXY"] is None


# ---------------------------------------------------------------- assembly

def _solid_piece(h, w, v):
    return gva.Piece(h, 0, 0, w, 0, bytes([32 + v]) * (h * w))


def test_assemble_blits_at_every_call_position_in_walk_order():
    # run J (9) at walk calls (row 4, col 2) and (row 4, col 5), cut with no top row dropped.
    pieces = {1: (_solid_piece(8, 8, 6), 9, 0)}
    calls = [(9, 14, 4, 2), (9, 14, 4, 5), (3, 14, 3, 1)]      # last call is run D, not in the view
    pane, blits = a0.assemble(pieces, [1], calls, 14, (9,))
    assert blits == 2
    assert pane[32][16] == 38 and pane[39][23] == 38            # col 2 -> x 16..23, row 4 -> y 32..39
    assert pane[32][40] == 38 and pane[39][47] == 38            # col 5 -> x 40..47
    assert pane[32][24] is None                                 # between the two calls: not drawn


def test_assemble_drops_the_cut_top_row_at_its_call():
    pieces = {2: (_solid_piece(8, 8, 1), 9, 1)}                 # one cell row cut from the top
    calls = [(9, 14, 4, 2)]
    pane, _ = a0.assemble(pieces, [2], calls, 14, (9,))
    assert pane[32][16] is None                                 # top cell row (y 32..39) is not blitted
    assert pane[40][16] == 33                                   # piece row 0 lands at y = 8*(4+1) = 40


def test_assemble_refuses_a_call_off_the_run_row():
    pieces = {1: (_solid_piece(8, 8, 0), 9, 0)}
    with pytest.raises(a0.Refusal):
        a0.assemble(pieces, [1], [(9, 14, 3, 2)], 14, (9,))     # run J's row is 4


# ---------------------------------------------------------------- coverage

def test_coverage_counts_sources_and_reasons():
    run_to_idx = {9: 1, 0: 2}
    side = [{"idx": 37, "run": "H", "facet": 3}]
    rows = a0.coverage_table(run_to_idx, side, {}, 3)
    assert len(rows) == 47
    assert sum(1 for r in rows if r["status"] == "SOURCED") == 3
    assert all(r["reason"] for r in rows if r["status"] == "NO SOURCE")
    idx11 = next(r for r in rows if r["idx"] == 11)
    assert "slice 1" in idx11["reason"] and "slice 3" in idx11["reason"]


# ---------------------------------------------------------------- PNG

def test_side_by_side_png_has_three_panels_and_gaps():
    png = a0.side_by_side_png(_blank(), _blank(), scale=3)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    assert png[12:16] == b"IHDR"
    w, h = struct.unpack(">II", png[16:24])
    assert (w, h) == (3 * 88 * 3 + 2 * a0.GAP, 88 * 3)


def test_classify_colours_all_five_classes_are_distinct():
    rgb = {a0._diff_rgb(*pair) for pair in [(None, None), (1, 33), (1, 34), (1, None), (None, 33)]}
    assert len(rgb) == 5


# ---------------------------------------------------------------- refusals

def test_out_must_be_under_a_data_folder(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    with pytest.raises(a0.Refusal):
        a0._check_out(tmp_path / "scratch", install)


def test_out_must_not_be_inside_the_install(tmp_path):
    install = tmp_path / "data" / "install"
    install.mkdir(parents=True)
    with pytest.raises(a0.Refusal):
        a0._check_out(install / "out", install)


def test_out_must_be_new_or_empty(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    out = tmp_path / "data" / "out"
    out.mkdir(parents=True)
    (out / "stale.txt").write_text("x")
    with pytest.raises(a0.Refusal):
        a0._check_out(out, install)


def test_slot_must_be_a_wall_slot(tmp_path):
    with pytest.raises(a0.Refusal):
        a0.run_proof(tmp_path, 2, 1, 0, 16)


# ---------------------------------------------------------------- real install (read only)

@pytest.mark.skipif(not REAL, reason="Pool of Radiance install not found (set OPENUA_POR_INSTALL)")
def test_real_slot14_proof_structure_and_guard():
    rep = a0.run_proof(REAL_INSTALL, a0.DEFAULT_AREA, a0.DEFAULT_BLOCK, a0.DEFAULT_RECORD, a0.DEFAULT_SLOT)
    assert rep["set"] == 3 and rep["slice"] == 3
    assert [v["id"] for v in rep["views"]] == [v["id"] for v in a0.VIEWS]
    for v in rep["views"]:
        c = v["counts"]
        assert v["total_diff"] == c["missing_in_frua"] + c["extra_in_frua"] + c["colour_mismatch"]
        assert v["diff_in_dropped_rows"] <= v["total_diff"]
        assert v["frua_blits"] >= len(v["frua_idx"])
    # regression guard for this slot, observed 2026-11-27 (see docs/gfx-a0-slot-proof.md)
    corridor = next(v for v in rep["views"] if v["id"] == "V1-corridor")
    assert corridor["total_diff"] == 0
    assert sum(1 for r in rep["coverage"] if r["status"] == "SOURCED") == 12


@pytest.mark.skipif(not REAL, reason="Pool of Radiance install not found (set OPENUA_POR_INSTALL)")
def test_real_negative_control_one_cell_shift_is_visible():
    """The zero diff of V1 is only meaningful if the comparison can see a misplaced piece."""
    slot, runs = a0.DEFAULT_SLOT, tuple(range(10))
    set_slot = (slot - 1) // gpr.SLOTS_PER_SET + 1
    front = a0.gcf.cut_slot(REAL_INSTALL, a0.DEFAULT_AREA, a0.DEFAULT_BLOCK, a0.DEFAULT_RECORD, slot)
    tables, banks, _info = gpr.slice_inputs(REAL_INSTALL, a0.DEFAULT_AREA, a0.DEFAULT_BLOCK, a0.DEFAULT_RECORD, set_slot)
    calls = gpr.scene_calls(gpr.uniform_geo(slot), gpr.DEFAULT_X, gpr.DEFAULT_Y, gpr.DEFAULT_FACING)
    por = a0._por_view(tables, banks, calls, slot, runs)
    pieces = a0.build_front_pieces(front)
    pane, _ = a0.assemble(pieces, sorted(pieces), calls, slot, runs)
    assert a0.diff_frames(por, pane, set())["total_diff"] == 0
    shifted = [(p, s, r, c + 1) for p, s, r, c in calls]
    pane_shift, _ = a0.assemble(pieces, sorted(pieces), shifted, slot, runs)
    assert a0.diff_frames(por, pane_shift, set())["total_diff"] > 0


@pytest.mark.skipif(not REAL, reason="Pool of Radiance install not found (set OPENUA_POR_INSTALL)")
def test_real_outputs_write_pngs_under_data(tmp_path):
    rep = a0.run_proof(REAL_INSTALL, a0.DEFAULT_AREA, a0.DEFAULT_BLOCK, a0.DEFAULT_RECORD, a0.DEFAULT_SLOT)
    out = tmp_path / "data" / "gfx-a0"
    paths = a0.write_outputs(rep, out)
    assert len(paths) == len(a0.VIEWS)
    for p in paths.values():
        assert Path(p).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (out / "a0_report.json").is_file()
    assert "| V1-corridor |" in (out / "a0_diff_table.md").read_text(encoding="utf-8")
