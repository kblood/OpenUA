"""Synthetic tests for tools/gfx_a2b_view_diff.py (G-ART A2b). No install, no data folder: every input is
built in tmp_path or in memory. The real-data run is a CLI run documented in docs/gfx-a2b-view-diff.md."""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_a2b_view_diff as t  # noqa: E402
import gfx_dos_backdrop as gdb  # noqa: E402
import geo as geomod  # noqa: E402
import gfx_por_region as gpr  # noqa: E402


def piece_bytes(h: int, yb: int, xb: int, w: int, px) -> bytes:
    """A wall piece entry: 8-byte header (h u16, ybear s16, xbear s16, width in cells u8, flags u8) + pixels."""
    assert len(px) == h * w
    return struct.pack(">HhhBB", h, yb, xb, w // 8, 0) + bytes(px)


def glib_set(pieces: dict) -> bytes:
    """A GLIB TILE leaf with 48 entries; pieces maps idx -> bytes (entry 0 is a dummy palette)."""
    entries = [b"\x00" * 8] + [pieces.get(i, b"\x00" * 8) for i in range(1, 48)]
    return gdb.build_glib_leaf(entries)


def solid(h: int, w: int, v: int) -> bytes:
    return piece_bytes(h, 0, 0, w, [v] * (h * w))


def _module(cells):
    """{(a,b): {N/E/S/W: (nibble, passability)}} with every edge open unless given."""
    base = {(a, b): {k: (0, 0) for k in "NESW"} for a in range(16) for b in range(16)}
    for key, edges in cells.items():
        base[key].update(edges)
    return base


def _plain(mod):
    """A module-shaped map {(a,b): {k: (nibble, passability)}} as PoR-style {k: (slot, door)}."""
    return {k: {e: (v[0], v[1]) for e, v in d.items()} for k, d in mod.items()}


# ----------------------------------------------------------------- slot and facet rules

def test_fold_nibble_groups_and_facets():
    assert t.fold_nibble(1) == (0, 0)
    assert t.fold_nibble(5) == (0, 4)
    assert t.fold_nibble(6) == (1, 0)
    assert t.fold_nibble(14) == (2, 3)
    assert t.fold_nibble(15) == (2, 4)
    assert t.fold_nibble(0) is None


def test_fold_nibble_refuses_out_of_range():
    with pytest.raises(t.Refusal):
        t.fold_nibble(16)


def test_depth_of_run_maps_a_to_0_and_j_to_minus_1():
    assert t.depth_of_run(0) == 0
    assert t.depth_of_run(8) == 8
    assert t.depth_of_run(9) == -1
    with pytest.raises(t.Refusal):
        t.depth_of_run(10)


def test_dos_pieces_facet0_has_no_far_cap_and_facets_2_to_4_do():
    # facet 0 (nibble 1) at depth 0 (run A): one near piece, idx 2
    assert t.dos_pieces_for(1, 0) == [{"role": "near", "group": 0, "facet": 0, "idx": 2}]
    # facet 3 (nibble 14, group 2) at depth 8 (run I): far cap facet-0 idx 10 first, then near idx 38
    got = t.dos_pieces_for(14, 8)
    assert [p["role"] for p in got] == ["far-cap", "near"]
    assert got[0] == {"role": "far-cap", "group": 2, "facet": 0, "idx": 10}
    assert got[1] == {"role": "near", "group": 2, "facet": 3, "idx": 38}
    # facet 4 at depth -1 (run J): far cap idx 1, near idx 38 (39 + (-1))
    got = t.dos_pieces_for(15, 9)
    assert got[0]["idx"] == 1 and got[1]["idx"] == 38


def test_dos_pieces_empty_for_open_edge():
    assert t.dos_pieces_for(0, 3) == []


# ----------------------------------------------------------------- placement (the bearing question)

@pytest.mark.parametrize("h, rows", [(42, 8), (56, 8), (8, 2), (24, 4), (88, 11), (63, 8)])
def test_fixed_bearing_reproduces_the_bottom_aligned_cut(h, rows):
    """The fix: ybear = h + 8 - 8*rows makes the engine's top-anchored line (pane y = 8*row + 8 - ybear)
    land the piece where the bottom-aligned cut takes it (pane y = 8*row + 8*rows - h)."""
    call = (0, 4, 1, 2)
    yb_fix = h + 8 - 8 * rows
    assert t.piece_origin("stored", call, h, yb_fix, 0, rows) == t.piece_origin("bottom", call, h, 0, 0, rows)


def test_as_built_bearing_puts_the_door_14_rows_high():
    """A1 wrote ybear 0 for a 42-row piece cut from the 64-row G region: the engine draws it from the call
    line (pane y 16) while the cut's door sits at the bottom (pane y 30). Difference 22 - 8 = 14 rows."""
    call = (6, 15, 1, 2)                      # run G (depth 6), slot 15, row 1, col 2
    as_built = t.piece_origin("stored", call, 42, 0, 0, 8)
    bottom = t.piece_origin("bottom", call, 42, 0, 0, 8)
    assert as_built == (16, 16)
    assert bottom == (16, 30)
    assert bottom[1] - as_built[1] == 14


def test_facet0_stock_convention_has_zero_bearing():
    """Facet 0 pieces are one cell shorter than their region (h = 8*rows - 8): the fixed ybear is 0, which is
    the stock value (every stock facet 0 and facet 1 piece has ybear 0)."""
    call = (0, 0, 1, 0)
    for rows in (2, 4, 8, 11):
        h = 8 * rows - 8
        assert h + 8 - 8 * rows == 0
        assert t.piece_origin("stored", call, h, 0, 0, rows) == t.piece_origin("bottom", call, h, 0, 0, rows)


def test_unknown_placement_mode_refused():
    with pytest.raises(t.Refusal):
        t.piece_origin("sideways", (0, 0, 0, 0), 8, 0, 0, 2)


def test_row0_line_default_is_the_original_model_and_only_row0_moves():
    """A3h: the original model put a row-0 call on line 8. The stock TLB puts it on line 0 (H/I overlays end
    exactly at pane row 88 only then). Default unchanged; rows 1..4 do not depend on the option."""
    row0 = (7, 2, 0, 0)                       # run H, slot 2, call row 0, col 0
    assert t.piece_origin("stored", row0, 88, 0, 0, 11) == (0, 8)
    assert t.piece_origin("stored", row0, 88, 0, 0, 11, row0_line=8) == (0, 8)
    assert t.piece_origin("stored", row0, 88, 0, 0, 11, row0_line=0) == (0, 0)
    for row in (1, 3, 4):
        call = (3, 2, row, 1)
        assert t.piece_origin("stored", call, 24, 0, 0, 4, row0_line=0) == t.piece_origin("stored", call, 24, 0, 0, 4)


def test_stock_overlay_bottoms_on_row88_only_with_row0_line_zero():
    """Stock set 5 facet 2..4 overlays of run H (call row 0): top = line - ybear, bottom = top + h. Six of six
    end on pane row 88 with line 0 (A3h section 2); with line 8 they would end on 96."""
    stock_h_yb = [(67, -21), (67, -21), (62, -26), (63, -25), (59, -29)]
    for h, yb in stock_h_yb:
        y0 = t.piece_origin("stored", (7, 2, 0, 0), h, yb, 0, 11, row0_line=0)[1]
        assert y0 + h == 88
        assert t.piece_origin("stored", (7, 2, 0, 0), h, yb, 0, 11)[1] + h == 96


def test_predict_walls_passes_row0_line_through():
    """One run-H call on row 0 (slot 1 = facet 0, depth 7 = idx 9, an 88-row piece). With line 8 its top row is
    pane row 8; with line 0 (the stock value) it is pane row 0. EGA 9 = DOS byte 41."""
    sets = {14: glib_set({9: solid(88, 16, 41)})}
    calls = [(7, 1, 0, 0)]
    base = t.predict_walls(calls, [14, 15, 16], sets)
    zero = t.predict_walls(calls, [14, 15, 16], sets, row0_line=0)
    assert base["frame"][0][0] is None and base["frame"][8][0] == 9
    assert zero["frame"][0][0] == 9


# ----------------------------------------------------------------- drawing

def test_place_piece_skips_transparent_and_clips():
    canvas = [[None] * 88 for _ in range(88)]
    src = [[1, None], [None, 3]]
    n = t.place_piece(canvas, src, 86, 87)     # (86,87) written; the rest is transparent or off the pane
    assert n == 1
    assert canvas[87][86] == 1
    assert canvas[87][87] is None
    assert t.place_piece([[None] * 88 for _ in range(88)], [[5]], -1, -1) == 0


def test_predict_walls_far_cap_then_near_and_last_writer():
    """One call, facet 3 of group 0 (slot 4) at run A (depth 0): far cap = set 14 idx 2 (value 9), near =
    set 14 idx 30 (value 6). The near piece is written last, so it is the visible writer."""
    # pieces hold DOS bytes (32 + EGA index): far cap EGA 9 = byte 41, near EGA 6 = byte 38
    sets = {14: glib_set({2: solid(8, 8, 41), 30: solid(8, 8, 38)})}
    calls = [(0, 4, 1, 2)]                     # (run, slot, row, col)
    pred = t.predict_walls(calls, [14, 15, 16], sets, placement="bottom")
    # run A region is 2 cells (16 px): bottom-aligned 8-px piece at pane (8*col, 8*row + 16 - 8) = (16, 16)
    assert pred["frame"][16][16] == 6
    assert pred["written"]["far-cap-facet0"] == 64
    assert pred["written"]["near-facet3"] == 64
    assert "near" in pred["last"][16][16]


def test_predict_walls_drop_far_caps_removes_far_cap_pixels():
    # near piece: top 4 rows transparent, bottom 4 rows EGA 6 (byte 38); stored ybear 0 puts its top at pane y 16
    sets = {14: glib_set({2: solid(8, 8, 41), 30: piece_bytes(8, 0, 0, 8, [255] * 32 + [38] * 32)})}
    calls = [(0, 4, 1, 2)]
    with_caps = t.predict_walls(calls, [14, 15, 16], sets, placement="stored")
    without = t.predict_walls(calls, [14, 15, 16], sets, placement="stored", drop_far_caps=True)
    assert with_caps["written"].get("far-cap-facet0", 0) > 0
    assert without["written"].get("far-cap-facet0", 0) == 0
    assert with_caps["frame"][16][16] == 9     # transparent near row: the far cap shows
    assert without["frame"][16][16] is None


def test_compose_puts_walls_over_backdrop():
    back = [[(1, 2, 3)] * 88 for _ in range(88)]
    walls = [[None] * 88 for _ in range(88)]
    walls[5][6] = 7
    out = t.compose(back, walls, {7: (170, 170, 170)})
    assert out[5][6] == (170, 170, 170)
    assert out[0][0] == (1, 2, 3)


# ----------------------------------------------------------------- edges and walk

def test_module_vs_por_counts_slot_differences_and_rule_misses():
    por = _plain(_module({(14, 4): {"S": (15, 1), "W": (14, 0)}}))
    # the slice byte rule: door flag 1 -> passability 0 (door1=0), solid -> passability 14
    module = _module({(14, 4): {"S": (15, 0), "W": (14, 14)}})
    rep = t.module_vs_por(module, por, door1=0)
    assert rep["edges"] == 16 * 16 * 4
    assert rep["slot_differs"] == 0
    assert rep["byte_differs_from_slice_rule"] == 0
    module_bad = _module({(14, 4): {"S": (13, 0), "W": (14, 14)}})
    assert t.module_vs_por(module_bad, por, door1=0)["slot_differs"] == 1


def test_neighbour_consistency_reports_shared_edges_that_disagree():
    module = _module({(14, 4): {"S": (15, 0)}, (14, 5): {"N": (10, 0)}})
    mism = t.neighbour_consistency(module)
    assert {"cell": [14, 4], "edge": "S", "nibble": 15, "neighbour": [14, 5],
            "neighbour_edge": "N", "neighbour_nibble": 10} in mism


def test_edge_rows_flags_slice_rule_and_binding():
    module = _module({(14, 4): {"S": (15, 0), "W": (14, 14)}})
    por = _plain(_module({(14, 4): {"S": (15, 1), "W": (14, 0)}}))
    rows = t.edge_rows([(14, 4)], module, por, {15: 15, 14: 14}, [14, 15, 16])
    s = [r for r in rows if r["edge"] == "S"][0]
    assert s["byte"] == "0f" and s["group"] == 2 and s["facet"] == 4 and s["set_id"] == 16
    assert s["por_rule"] == "auto-door" and s["byte_matches_slice_rule"] is True
    assert s["bound_por_slot"] == 15


def test_walk_calls_depend_on_the_front_wall_slot():
    """The walk reads the wall slot of the cell's own edge (facing S: the S edge). Changing that slot changes
    the calls; an identical map gives identical calls."""
    base = {(a, b): {"N": 0, "E": 0, "S": 0, "W": 0} for a in range(16) for b in range(16)}
    with_wall = {k: dict(v) for k, v in base.items()}
    with_wall[(14, 4)]["S"] = 15
    a = gpr.scene_calls(with_wall, 14, 4, 4)
    assert a == gpr.scene_calls({k: dict(v) for k, v in with_wall.items()}, 14, 4, 4)
    assert a != gpr.scene_calls(base, 14, 4, 4)
    assert any(slot == 15 for (_run, slot, _r, _c) in a)


# ----------------------------------------------------------------- inputs

def test_load_module_reads_geo_bytes_in_display_order(tmp_path):
    g = geomod.Geo.blank(16, 16)
    g.set_cell(col=4, row=14, walls=(0xEE, 0x00, 0x0F, 0xEE))   # display (14,4): N, E, S, W bytes
    path = tmp_path / "GEO010.DAT"
    path.write_bytes(g.build())
    mod = t.load_module(path)
    assert mod[(14, 4)]["N"] == (14, 14)
    assert mod[(14, 4)]["S"] == (15, 0)
    assert mod[(14, 4)]["W"] == (14, 14)
    assert mod[(14, 4)]["E"] == (0, 0)


def test_load_manifest_identity_and_refusals(tmp_path):
    good = tmp_path / "m.json"
    good.write_text(json.dumps({"wall_bindings": {"1": 1, "14": 14}, "art_sets": [14, 15, 16]}), encoding="utf-8")
    m = t.load_manifest(good)
    assert m["art_sets"] == [14, 15, 16]
    assert m["binding"][14] == 14
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"wall_bindings": {"1": 1}, "art_sets": [14, 15]}), encoding="utf-8")
    with pytest.raises(t.Refusal):
        t.load_manifest(bad)
    with pytest.raises(t.Refusal):
        t.load_manifest(tmp_path / "missing.json")


def test_nibble_to_por_slot_refuses_duplicate_nibble():
    assert t.nibble_to_por_slot({1: 1, 2: 2}) == {1: 1, 2: 2}
    with pytest.raises(t.Refusal):
        t.nibble_to_por_slot({1: 5, 2: 5})


def test_check_out_requires_a_data_folder(tmp_path):
    with pytest.raises(t.Refusal):
        t._check_out(tmp_path / "plain", None)
    assert t._check_out(tmp_path / "data" / "gfx-a2b", None).is_dir()


def test_check_out_refuses_the_install(tmp_path):
    install = tmp_path / "data" / "POOLRAD"
    install.mkdir(parents=True)
    with pytest.raises(t.Refusal):
        t._check_out(install, install)


# ----------------------------------------------------------------- screenshots (PIL)

def _write_png(path: Path, w: int, h: int, px):
    from PIL import Image
    im = Image.new("RGB", (w, h))
    im.putdata(px)
    im.save(path)


def test_sample_capture_reads_an_88_pane_of_ega_indices(tmp_path):
    pytest.importorskip("PIL")
    ega = t.EGA
    img = [ega[(x + y) % 16] for y in range(88) for x in range(88)]
    path = tmp_path / "cap.png"
    _write_png(path, 88, 88, img)
    frame, stats = t.sample_capture(path, origin=(0, 0), scale=1)
    assert frame[0][0] == 0 and frame[1][1] == 2
    assert frame[87][87] == (174 % 16)
    assert stats == {"nonuniform_blocks": 0, "colours_outside_ega": 0}


def test_sample_capture_counts_colours_outside_the_palette(tmp_path):
    pytest.importorskip("PIL")
    path = tmp_path / "odd.png"
    _write_png(path, 88, 88, [(1, 2, 3)] * (88 * 88))
    frame, stats = t.sample_capture(path, origin=(0, 0), scale=1)
    assert stats["colours_outside_ega"] == 88 * 88
    assert frame[0][0] is None


def test_sample_dos_samples_box_centres(tmp_path):
    pytest.importorskip("PIL")
    from PIL import Image
    im = Image.new("RGB", (176, 88))
    px = im.load()
    for x in range(176):
        for y in range(88):
            px[x, y] = (x, y, 0)
    path = tmp_path / "dos.png"
    im.save(path)
    s = t.sample_dos(path, (0, 0, 176, 88))
    assert len(s) == 88 and len(s[0]) == 88
    assert s[0][0] == (1, 0, 0)                 # x = 2*0 + 1, y = 0
    assert s[87][87] == (175, 87, 0)            # x = 2*87 + 1, y = 87


def test_match_dos_counts_within_tolerance():
    pred = [[(10, 10, 10)] * 88 for _ in range(88)]
    cap = [[(10, 10, 10)] * 88 for _ in range(88)]
    for c in range(88):
        cap[0][c] = (200, 0, 0)
    m = t.match_dos(pred, cap)
    assert m["within_tol"] == 88 * 87 and m["pixels"] == 88 * 88


def test_diff_pane_counts_and_kinds():
    a = [[1] * 88 for _ in range(88)]
    b = [[1] * 88 for _ in range(88)]
    b[3][4] = 7
    d = t.diff_pane(a, b)
    assert d["differ"] == 1 and d["top_kinds"] == [("1->7", 1)]


def test_render_md_has_labels_and_no_crash():
    rep = {"manifest": {"art_sets": [14, 15, 16], "identity_binding": True, "door_bindings": None},
           "whole_map": {"edges": 1024, "slot_differs": 0, "byte_differs_from_slice_rule": 0},
           "shared_edge_mismatch_count": 0, "edges": [],
           "views": [{"x": 14, "y": 4, "facing": "S", "walk_calls_equal": True, "calls": []}]}
    md = t.render_md(rep)
    assert "MEAS whole map" in md and "View (14,4) facing S" in md


def test_main_refuses_a_missing_manifest_with_exit_2(tmp_path):
    rc = t.main(["--install", str(tmp_path), "--module", str(tmp_path / "nope.DAT"),
                 "--manifest", str(tmp_path / "m.json"), "--survey", str(tmp_path),
                 "--tlb", str(tmp_path / "a"), "--back", str(tmp_path / "b"),
                 "--out", str(tmp_path / "data" / "o")])
    assert rc == 2


# ----------------------------------------------------------------- A3h: the jt200 wrap rule (run J, facets 2..4)

def test_wrap_rule_default_off_and_changes_only_run_J_facets_2_to_4():
    for slot in range(1, 16):
        for run in range(10):
            base = t.dos_pieces_for(slot, run)
            assert base == t.dos_pieces_for(slot, run, wrap_rule=False)
            wrapped = t.dos_pieces_for(slot, run, wrap_rule=True)
            fold = t.fold_nibble(slot)
            if run == t.WRAP_RUN and fold[1] >= 2:
                assert wrapped == [{"role": "near", "group": fold[0], "facet": 0, "idx": 1}]
            else:
                assert wrapped == base


def test_wrap_rule_facet0_and_facet1_at_run_J_keep_their_own_pieces():
    assert t.dos_pieces_for(1, 9, wrap_rule=True)[-1]["idx"] == 1      # facet 0, depth -1
    assert t.dos_pieces_for(2, 9, wrap_rule=True)[-1]["idx"] == 11     # facet 1, depth -1 (no collision)


def test_wrap_rule_removes_the_shared_index_draw_in_predict_walls():
    """A run-J call of slot 4 (facet 3): default draws the near idx 29 (the facet-2 I piece it shares); with the
    wrap rule it draws idx 1 (facet 0's J piece) and nothing from idx 29."""
    sets = {14: glib_set({29: solid(8, 8, 41), 1: solid(8, 8, 38)})}
    calls = [(9, 4, 4, 4)]                       # run J, slot 4, row 4, col 4
    default = t.predict_walls(calls, [14, 15, 16], sets)
    wrapped = t.predict_walls(calls, [14, 15, 16], sets, wrap_rule=True)
    assert default["frame"][40][32] == 9 and "near-facet3" in default["written"]
    assert wrapped["frame"][40][32] == 6 and "near-facet0" in wrapped["written"]
