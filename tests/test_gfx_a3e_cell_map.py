"""Synthetic tests for tools/gfx_a3e_cell_map.py (G-ART A3e). No install, no data folder: every input is built in
memory or in tmp_path. The real-data runs are CLI runs documented in docs/gfx-a3e-cell-map.md."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_a3e_cell_map as t  # noqa: E402

PANE = t.PANE
NPIX = t.NPIX
EGA = t.EGA


def half_plane(left: int, right: int):
    """88x88 flat list: columns 0..43 hold `left`, columns 44..87 hold `right`."""
    return [left if (i % PANE) < 44 else right for i in range(NPIX)]


def wall_pred(flat):
    return t.WallPred(list(flat), calls=0, written={})


# ----------------------------------------------------------------- parsing

def test_parse_cells_and_facing():
    assert t.parse_cells("8,11;4,7") == [(8, 11), (4, 7)]
    assert t.parse_cells(" 14,4 ;") == [(14, 4)]
    with pytest.raises(t.Refusal):
        t.parse_cells("16,0")
    with pytest.raises(t.Refusal):
        t.parse_cells("3")
    assert t.parse_facing("s") == 4 and t.parse_facing("W") == 6
    assert t.parse_facing("2") == 2 and t.parse_facing("N") == 0
    with pytest.raises(t.Refusal):
        t.parse_facing("X")


def test_transposed_key_is_an_involution_and_matches_the_walker_tables():
    # por_view_predict XD/YD: N = y-1, E = x+1, S = y+1, W = x-1. Swapping x and y: N<->W, E<->S.
    assert t.transposed_key(8, 11, 4) == (11, 8, 2)
    assert t.transposed_key(7, 4, 0) == (4, 7, 6)
    for f in t.FACINGS:
        for x, y in ((0, 0), (3, 15), (14, 4)):
            assert t.transposed_key(*t.transposed_key(x, y, f)) == (x, y, f)


def test_parse_capture_spec_and_recolour():
    cell, f, path, x0 = t.parse_capture_spec("11,8,S=data/a.png@270")
    assert cell == (11, 8) and f == 4 and x0 == 270 and path.name == "a.png"
    cell, f, path, x0 = t.parse_capture_spec("7,4,W=data/b.png")
    assert cell == (7, 4) and f == 6 and x0 is None
    with pytest.raises(t.Refusal):
        t.parse_capture_spec("11,8=data/a.png")
    with pytest.raises(t.Refusal):
        t.parse_capture_spec("16,8,S=data/a.png")
    rc = t.parse_recolour(["85,255,255=255,255,255"])
    assert rc == {(85, 255, 255): (255, 255, 255)}
    with pytest.raises(t.Refusal):
        t.parse_recolour(["1,2=3,4,5"])


# ----------------------------------------------------------------- output guard

def test_check_out_refuses_outside_data_and_inside_install(tmp_path):
    with pytest.raises(t.Refusal):
        t.check_out(tmp_path / "plain", None)
    inst = tmp_path / "data" / "install"
    with pytest.raises(t.Refusal):
        t.check_out(inst / "inside", inst)
    ok = t.check_out(tmp_path / "data" / "out", inst)
    assert ok.is_dir()


# ----------------------------------------------------------------- background and backdrop

def test_bg_index_flat_uses_one_8x8_pattern_per_cell_row():
    rows = []
    for cy in range(11):
        pat = [cy * 10 + k for k in range(64)]
        rows.append({"row": cy, "pixels": pat})
    flat = t.bg_index_flat(rows)
    assert len(flat) == NPIX
    # pane (r, c) -> pattern of cell row r//8 at (r%8)*8 + c%8
    assert flat[0] == 0 and flat[7] == 7 and flat[8] == 0      # column 8 restarts the 8x8 pattern
    assert flat[8 * PANE + 0] == 10 * 1 + 0                    # row 8 uses cell row 1
    assert flat[87 * PANE + 87] == 10 * 10 + 63
    with pytest.raises(t.Refusal):
        t.bg_index_flat([{"row": 0, "pixels": [0] * 63}] + rows[1:])


def test_horizon_row_is_first_all_floor_cell_row():
    rows = [{"row": cy, "pixels": [11] * 64 if cy < 6 else [6] * 64} for cy in range(11)]
    assert t.horizon_row(rows) == 6 * 8


def test_ua_backdrop_mapping_and_zone_pick_as_boot_c_states():
    assert t.ua_backdrop_to_back(8) == 8
    assert t.ua_backdrop_to_back(14) == 14
    assert t.ua_backdrop_to_back(36) == 18          # 32..37 -> id - 18
    assert t.ua_backdrop_to_back(0) == 1            # anything else -> 1
    assert t.ua_backdrop_to_back(40) == 1
    assert t.ua_backdrop_to_back(36, back_max=13) == 13   # clamp to the picture count
    assert t.dos_backdrop_for_zone([8, 1, 36, 3], 0) == (8, 8)
    assert t.dos_backdrop_for_zone([8, 1, 36, 3], 2) == (36, 18)


# ----------------------------------------------------------------- scoring

def _view_inputs():
    por = half_plane(6, 7)          # right half is wall colour 7, left half is background 6
    bg = [6] * NPIX                 # learned background is 6 everywhere
    rgbw = {7: EGA[7], 3: EGA[3], 6: EGA[6]}
    backdrop = [EGA[6]] * NPIX      # the as-built backdrop is brown everywhere
    bgm = t.masks_of(bg)
    return por, bg, rgbw, backdrop, bgm


def test_score_geom_and_raw_on_correct_and_wrong_walls():
    por, bg, rgbw, backdrop, bgm = _view_inputs()
    vm = t.ViewMasks(por, rgbw, bgm, backdrop)
    right = wall_pred([7 if (i % PANE) >= 44 else None for i in range(NPIX)])
    s = t.score(vm, right)
    assert s["geom"] == 1.0 and s["raw"] == 1.0 and s["wall_agree"] == 1.0
    wrong = wall_pred([3 if (i % PANE) >= 44 else None for i in range(NPIX)])
    s = t.score(vm, wrong)
    # left half: no wall, PoR is background -> counts on geom; right half: wrong colour -> does not count
    assert s["geom"] == 0.5 and s["wall_agree"] == 0.0
    assert s["raw"] == 0.5          # brown backdrop matches the background 6 on the left only
    nothing = wall_pred([None] * NPIX)
    s = t.score(vm, nothing)
    assert s["geom"] == 0.5 and s["wall_px"] == 0 and s["wall_agree"] is None


def test_error_split_partitions_every_pixel():
    por, bg, rgbw, backdrop, bgm = _view_inputs()
    wrong = wall_pred([3 if (i % PANE) >= 44 else None for i in range(NPIX)])
    es = t.error_split(wrong, por, bg)
    assert sum(es.values()) == NPIX
    assert es == {"wall_ok": 0, "colour": 3872, "over": 0, "under": 0, "bg_ok": 3872}
    overdraw = wall_pred([7 if (i % PANE) < 44 else None for i in range(NPIX)])   # wall where PoR is floor
    es = t.error_split(overdraw, por, bg)
    assert es["over"] == 3872 and sum(es.values()) == NPIX


def test_wall_pairs_count_dos_index_against_por_index():
    por, _bg, _rgbw, _backdrop, _bgm = _view_inputs()
    wp = wall_pred([3 if (i % PANE) >= 44 else None for i in range(NPIX)])
    pairs = t.wall_pairs(wp, por, top=4)
    assert pairs[0]["dos_index"] == 3 and pairs[0]["por_index"] == 7 and pairs[0]["px"] == 3872


def test_rank_cells_identity_rank_and_ties():
    geoms = {(1, 1, 4): 0.9, (2, 2, 0): 0.9, (3, 3, 2): 0.5, (4, 4, 6): 0.7}
    r = t.rank_cells(geoms, (4, 4, 6))
    assert r["best_geom"] == 0.9 and r["ties"] == 2
    assert r["best_key"] == (1, 1, 4)                    # ties are ordered by key
    assert r["identity_rank"] == 3 and r["identity_is_best"] is False
    r = t.rank_cells(geoms, (1, 1, 4))
    assert r["identity_is_best"] is True and r["identity_rank"] == 1
    r = t.rank_cells(geoms, None)
    assert r["identity_rank"] == 1 and r["identity_is_best"] is False


def test_masks_of_skips_nothing_drawn():
    m = t.masks_of([None, 2, 2, 5])
    assert m == {2: 0b0110, 5: 0b1000}


# ----------------------------------------------------------------- report

def test_render_md_smoke_with_minimal_report():
    rep = {
        "area": 9, "module": "m.DAT", "tlb": "t.TLB", "back": "b.TLB", "backdrop_id": 8, "survey": "s",
        "predictions": 1024,
        "summary": {"views": 1, "identity_geom_mean": 0.5, "identity_raw_mean": 0.5,
                    "transposed_geom_mean": 0.4, "transposed_raw_mean": 0.4, "best_grid_geom_mean": 0.6,
                    "best_is_identity": 0, "identity_is_among_best": 0, "views_with_tied_best_cells": 0,
                    "identity_geom_ge_transposed": 1, "best_is_transposed": 0,
                    "identity_error_split_px": {"wall_ok": 1, "colour": 0, "over": 0, "under": 0, "bg_ok": 2},
                    "identity_wall_pairs_top": [{"dos_name": "lgrey", "por_name": "brown", "px": 4}]},
        "views": [],
        "dos_checks": [],
        "colours": {"learned_background": [{"cell_row": 0, "colours": [{"name": "white"}]}],
                    "non_background_wall_palette": [{"name": "lgrey", "share": 0.5}],
                    "header_backdrops_HDR8_11": [8, 1, 36, 3], "backdrop_picture_as_built": 8,
                    "survey_cells_backdrop_picture_counts": {"8": 1},
                    "backdrop_rgb_as_built": {"row0_mid": [85, 255, 255], "row87_mid": [170, 85, 0]},
                    "zone_note": "note"},
    }
    md = t.render_md(rep)
    assert "G-ART A3e cell map, area 9" in md
    assert "| identity (same key), geom mean | 0.5 |" in md
    assert "lgrey->brown 4" in md
    assert "Learned background" in md


def test_horizon_and_colour_report_without_module():
    rows = [{"row": cy, "pixels": [15] * 64 if cy < 6 else [6] * 64} for cy in range(11)]
    views = [{"raw": [6] * NPIX}]
    bg_flat = t.bg_index_flat(rows)
    rep = t.colours_report(rows, views, bg_flat, None)
    assert rep["horizon_pane_row"] == 48
    assert rep["learned_background"][0]["colours"][0]["name"] == "white"
    assert "header_backdrops_HDR8_11" not in rep
