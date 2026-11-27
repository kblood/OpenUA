"""Tests for the G-ART A2d changes: the region0 bearing mode (call row 0 at call line 0) and
tools/gfx_manifest_swap.py (the 11<->14 swap carried into the manifests).

Synthetic data only. The stock-set evidence test reads data/work (git-ignored) and is skipped when absent.
Run: python -m pytest tests/test_gfx_a2d_variants.py -q"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_wallset_build as wb  # noqa: E402
import gfx_manifest_swap as ms  # noqa: E402
import wall_extract as we  # noqa: E402

STOCK_REF = ROOT / "data" / "work" / "por-openua-areatest-20261117a" / "8X8DB.ctl"
IDENTITY_AREA2 = {"art_sets": [14, 15, 16], "wall_bindings": {str(s): s for s in range(1, 16)}}


# ----------------------------------------------------------------------------- region0 bearing

def test_default_and_region_modes_unchanged():
    # blit ignores the region; region is F1 for every region top (call line region top + 8)
    assert wb.bearing_for(wb.BEARING_BLIT, 88, 88, 0, 0) == 0
    assert wb.bearing_for(wb.BEARING_REGION, 88, 88, 0, 0) == 8
    assert wb.bearing_for(wb.BEARING_REGION, 88, 88, 0, 8) == 8
    assert wb.bearing_for(wb.BEARING_REGION, 56, 88, 0, 16) == 56 + 8 - 88


def test_region0_call_row_zero_is_h_minus_region():
    # call row 0 (region top 0): y-bearing = h - region height, i.e. call line 0
    assert wb.bearing_for(wb.BEARING_REGION0, 88, 88, 0, 0) == 0
    assert wb.bearing_for(wb.BEARING_REGION0, 78, 88, 1, 0) == -10
    assert wb.bearing_for(wb.BEARING_REGION0, 59, 88, 0, 0) == 59 - 88


def test_region0_other_rows_keep_f1():
    # any region top other than 0 keeps the F1 rule (call line region top + 8)
    assert wb.bearing_for(wb.BEARING_REGION0, 88, 88, 0, 8) == 8
    assert wb.bearing_for(wb.BEARING_REGION0, 56, 88, 0, 16) == 56 + 8 - 88


def test_call_offset_only_row_zero_changes():
    assert wb.call_offset_of(wb.BEARING_REGION0, 0) == wb.CALL_LINE_OFFSET_ROW0 == 0
    assert wb.call_offset_of(wb.BEARING_REGION0, 8) == wb.CALL_LINE_OFFSET == 8
    assert wb.call_offset_of(wb.BEARING_REGION, 0) == wb.CALL_LINE_OFFSET == 8
    assert wb.call_offset_of(wb.BEARING_BLIT, 0) == 8


def test_region0_is_a_listed_mode_and_unknown_modes_refused():
    assert wb.BEARING_REGION0 in wb.BEARING_MODES
    with pytest.raises(wb.Refusal):
        wb.bearing_for("sideways", 8, 88, 0, 0)


def test_region0_engine_top_is_bottom_aligned_for_row_zero():
    # the engine top = region top + call offset - ybear must give region bottom - h (bottom-aligned cut)
    for h in (88, 78, 67, 59):
        yb = wb.bearing_for(wb.BEARING_REGION0, h, 88, 0, 0)
        engine_top = 0 + wb.call_offset_of(wb.BEARING_REGION0, 0) - yb
        assert engine_top == 88 - h
        assert engine_top + h == 88


def test_region0_bearing_is_written_into_the_set_for_runs_h_and_i():
    # the stored y-bearing of a region0 piece reads back through wall_extract unchanged (synthetic set)
    rows = [[1] * 8 for _ in range(8)]
    piece = {"h": 8, "w": 8, "rows": rows, "ybear": wb.bearing_for(wb.BEARING_REGION0, 8, 88, 0, 0)}
    enc = wb.gw.encode_piece(piece["h"], piece["ybear"], 0, piece["w"], piece["rows"], transparent=True)
    got = we.piece(wb.gw.build_set([enc], (32, [(0, 0, 0)] * 16)), 1)
    assert got["yb"] == 8 - 88


# ----------------------------------------------------------------------------- stock evidence

@pytest.mark.skipif(not STOCK_REF.exists(), reason="stock reference set (data/work) absent")
def test_stock_set5_facet0_h88_bearing_is_zero_not_eight():
    # facet 0 depths 7 and 8 (idx 9, 10) are 16x88 in stock set 5 with y-bearing 0: region0 gives 0, F1 gave 8
    buf = STOCK_REF.read_bytes()
    o, e = we.glib_entries(buf)[5]
    s = buf[o:e]
    for idx in (9, 10):
        p = we.piece(s, idx)
        assert p["h"] == 88 and p["yb"] == 0
        assert wb.bearing_for(wb.BEARING_REGION0, p["h"], 88, 0, 0) == p["yb"]
        assert wb.bearing_for(wb.BEARING_REGION, p["h"], 88, 0, 0) == 8   # F1 differs by 8


@pytest.mark.skipif(not STOCK_REF.exists(), reason="stock reference set (data/work) absent")
def test_stock_set5_facet1_idx19_20_do_not_fit_region0():
    # facet 1 depths 7 and 8 (idx 19, 20) are 16x78 with stock y-bearing 0; region0 gives h - 88 = -10.
    # Neither the stock value nor region0 is 'h - 88' for them: recorded, not forced (see gfx-a2d docs).
    buf = STOCK_REF.read_bytes()
    o, e = we.glib_entries(buf)[5]
    s = buf[o:e]
    for idx in (19, 20):
        p = we.piece(s, idx)
        assert p["h"] == 78 and p["yb"] == 0
        assert wb.bearing_for(wb.BEARING_REGION0, 78, 88, 0, 0) == -10


# ----------------------------------------------------------------------------- manifest swap

def test_area2_identity_gets_the_11_14_swap():
    new, rep = ms.remap_manifest(IDENTITY_AREA2, [(11, 14)])
    w = {int(k): v for k, v in new["wall_bindings"].items()}
    assert w[11] == 14 and w[14] == 11
    assert all(w[s] == s for s in range(1, 16) if s not in (11, 14))
    assert rep["changed"] and rep["touched_sets"] == [16]


def test_area8_manifest_values_are_remapped_through_the_swap():
    # A1 area 8: art sets [5,10,16]; PoR slot 10 -> nibble 11 (set 16); slots 11..15 unbound (identity)
    area8 = {"art_sets": [5, 10, 16], "door_bindings": {"1": 5, "10": 15},
             "wall_bindings": {"1": 6, "10": 11, "8": 1, "2": 6}}
    new, rep = ms.remap_manifest(area8, [(11, 14)])
    w = {int(k): v for k, v in new["wall_bindings"].items()}
    assert w[10] == 14          # old nibble 11 (set 16) -> 14, so PoR slot 10 keeps the art it drew before
    assert w[11] == 14 and w[14] == 11
    assert w[1] == 6 and w[8] == 1 and w[2] == 6       # set 10 and set 5 nibbles untouched
    assert new["door_bindings"] == {"1": 5, "10": 15}   # door nibble 15 is not swapped
    assert rep["changed"]


def test_nibbles_of_sets_not_swapped_are_untouched():
    # art sets without 16: nibble 11 is set 13's position, so the swap must not touch it
    man = {"art_sets": [5, 10, 13], "wall_bindings": {"15": 11, "4": 11}}
    new, rep = ms.remap_manifest(man, [(11, 14)])
    assert new["wall_bindings"]["15"] == 11 and new["wall_bindings"]["4"] == 11
    assert rep["changed"] is False and "variant" not in new and "door_bindings" not in new


def test_swap_preserves_the_art_each_pora_slot_draws():
    # position P of the swapped set holds the art of source slot perm[P]; so PoR slot s draws
    # art(position new[s]) after the swap, which must equal art(position old[s]) before it.
    touched, perm = ms.swapped_sets([(11, 14)])
    for old in range(1, 16):
        new = ms.remap_nibble(old, [14, 15, 16], perm, [16])
        before_art = old
        after_art = perm[new]
        assert after_art == before_art


def test_swap_is_an_involution():
    man = {"art_sets": [5, 10, 16], "wall_bindings": {"10": 11, "3": 14}}
    once, _ = ms.remap_manifest(man, [(11, 14)])
    twice, _ = ms.remap_manifest(once, [(11, 14)])
    assert {k: v for k, v in twice["wall_bindings"].items()} == {str(s): man["wall_bindings"].get(str(s), s)
                                                                  for s in range(1, 16)}


def test_out_folder_must_be_under_data(tmp_path):
    rc = ms.main(["--manifests", str(tmp_path), "--swap", "11:14", "--out", str(tmp_path / "x")])
    assert rc == 2


def test_cli_writes_manifests_and_report(tmp_path):
    src = tmp_path / "man"
    src.mkdir()
    (src / "area-2.json").write_text(json.dumps(IDENTITY_AREA2), encoding="utf-8")
    (src / "area-1.json").write_text(json.dumps({"art_sets": [5, 10, 13], "wall_bindings": {"1": 6}}),
                                     encoding="utf-8")
    out = tmp_path / "data" / "out"
    assert ms.main(["--manifests", str(src), "--swap", "11:14", "--out", str(out)]) == 0
    rep = json.loads((out / "manifest_swap.json").read_text(encoding="utf-8"))
    assert rep["areas"]["area-2"]["changed"] is True and rep["areas"]["area-1"]["changed"] is False
    a2 = json.loads((out / "area-2.json").read_text(encoding="utf-8"))
    assert a2["wall_bindings"]["11"] == 14 and set(a2) == {"art_sets", "wall_bindings"}
    assert rep["swaps"] == [[11, 14]]
