"""Tests for the G-ART A2c options of tools/gfx_wallset_build.py: --bearing region (F1) and --swap A:B (F2).

Synthetic frames and a synthetic reference only, except the one test that reads the stock reference set 5
(data/work, git-ignored; skipped when absent). No PoR install and no FRUA file is read. The default A1
output is checked separately, by rebuilding it and comparing the tree (not a pytest).
Run: python -m pytest tests/test_gfx_a2c_variants.py -q"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_wallset_build as wb  # noqa: E402
import gfx_glib_writer as gw  # noqa: E402
import gfx_por_region as gpr  # noqa: E402
import wall_extract as we  # noqa: E402

STOCK_REF = ROOT / "data" / "work" / "por-openua-areatest-20261117a" / "8X8DB.ctl"


def _frame(run, salt=0):
    rows = []
    for y in range(88):
        line = []
        for x in range(88):
            if (x + y) % 7 == 0:
                line.append(None)
            elif (x * y + salt) % 11 == 0:
                line.append(13)
            else:
                line.append((x * 3 + y * 5 + run + salt) % 16)
        rows.append(line)
    return rows


def _frames(salt=0):
    return {run: _frame(run, salt) for run in range(10)}


def _exact_ref():
    ref = {}
    for idx, (_f, d) in wb.owners().items():
        reg = wb.region_for(d)
        ref[idx] = (reg["rect"][3], reg["rect"][2])
    return ref


def _cut_flat(cut):
    return [v for row in cut["rows"] for v in row]


# ----------------------------------------------------------------- options and their refusals

def test_default_bearing_is_the_a1_blit_and_modes_are_named():
    assert wb.BEARING_MODES == ("blit", "region", "region0")   # A2d adds region0 (A2c tests unchanged otherwise)
    assert wb.CALL_LINE_OFFSET == 8
    with pytest.raises(wb.Refusal):
        wb.bearing_for("bottom", 8, 16, 0)


def test_parse_swap_and_source_map_are_an_exchange():
    assert wb.parse_swap("11:14") == (11, 14)
    for bad in ("11-14", "11:", "a:b", "11:14:2"):
        with pytest.raises(wb.Refusal):
            wb.parse_swap(bad)
    perm = wb.source_map([(11, 14)])
    assert perm[11] == 14 and perm[14] == 11
    assert all(perm[s] == s for s in range(1, 16) if s not in (11, 14))
    binding = wb.wall_bindings_of(perm)
    # PoR slot 11's art sits at position 14, so its module nibble is 14; and the reverse for slot 14
    assert binding[11] == 14 and binding[14] == 11
    assert all(binding[s] == s for s in range(1, 16) if s not in (11, 14))
    assert wb.wall_bindings_of(wb.source_map([])) == {s: s for s in range(1, 16)}


def test_swap_refuses_same_slot_out_of_range_and_reuse():
    with pytest.raises(wb.Refusal):
        wb.source_map([(11, 11)])
    with pytest.raises(wb.Refusal):
        wb.source_map([(0, 3)])
    with pytest.raises(wb.Refusal):
        wb.source_map([(11, 14), (14, 2)])


# ----------------------------------------------------------------- F1: the bearing convention

@pytest.mark.parametrize("depth", list(wb.DEPTHS))
def test_region_bearing_places_the_cut_where_it_was_taken_from(depth):
    """F1 identity: engine top = region top + CALL_LINE_OFFSET - ybear must be the crop's own top row,
    and the piece must end at the region's bottom when it is bottom-aligned (A2b section 6)."""
    reg = wb.region_for(depth)
    rx, ry, rw, rh = reg["rect"]
    h = rh                                    # full region: exact cut
    geom = wb.piece_geometry(depth, h, rw)
    cut = wb.cut_piece(_frames(depth + 3)[wb.run_for_depth(depth)], geom, 1, h, rw, wb.BEARING_REGION)
    assert cut["ybear"] == h + wb.CALL_LINE_OFFSET - rh
    assert cut["validation"]["engine_top_ok"] is True
    assert cut["validation"]["engine_bottom_ok"] is True
    assert cut["validation"]["diff_count"] == 0
    assert cut["bearing"] == "region" and "blit_ybear" in cut


@pytest.mark.parametrize("depth", list(wb.DEPTHS))
def test_region_bearing_for_cropped_pieces_keeps_the_pixels(depth):
    reg = wb.region_for(depth)
    rh = reg["rect"][3]
    h = max(1, rh - 8)                        # one cell shorter, as the FRUA ladder mostly is
    geom = wb.piece_geometry(depth, h, reg["rect"][2])
    frame = _frames(5)[wb.run_for_depth(depth)]
    cut = wb.cut_piece(frame, geom, 1, h, reg["rect"][2], wb.BEARING_REGION)
    assert cut["ybear"] == h + wb.CALL_LINE_OFFSET - rh
    assert cut["validation"]["engine_top_ok"] is True
    assert cut["validation"]["diff_count"] == 0
    # bottom-aligned crop: the piece's top row is the region's top plus (region height - h)
    rx, ry, rw, _rh = geom["region"]
    assert geom["rect"][1] == ry + rh - h


def test_blit_bearing_output_has_no_engine_keys_so_default_rows_are_unchanged():
    reg = wb.region_for(3)
    geom = wb.piece_geometry(3, 24, 24)
    cut = wb.cut_piece(_frames(1)[3], geom, 5, 24, 24)
    assert "bearing" not in cut and "blit_ybear" not in cut
    assert set(cut["validation"]) == {"diff_count", "pane_drawn", "extra_drawn"}
    _top, _left, yb = wb.blit_for(geom["rect"][0], geom["rect"][1])
    assert cut["ybear"] == yb
    assert reg["letter"] == "D"


# ----------------------------------------------------------------- stock evidence (real data, skipped if absent)

@pytest.mark.skipif(not STOCK_REF.exists(), reason="stock reference set 5 not in data/work")
def test_stock_facet0_bearings_agree_with_f1_except_depths_7_and_8():
    """MEAS (A2c): stock set 5 facet 0 has ybear 0 for every piece. F1 gives 0 for depths -1..6 (the piece
    bottom is the region bottom) and 8 for depths 7 and 8 (the 88-row region). The stock H and I pieces are
    88 rows with ybear 0, so the stock places them 8 rows lower than the 88-row region."""
    buf = STOCK_REF.read_bytes()
    ents = we.glib_entries(buf)
    o, e = ents[5]
    s = buf[o:e]
    for idx in range(1, 11):
        p = we.piece(s, idx)
        f, d = 0, idx - 2
        assert p["yb"] == 0
        f1 = p["h"] + wb.CALL_LINE_OFFSET - wb.region_for(d)["rect"][3]
        if d <= 6:
            assert f1 == 0, (idx, d, f1)
        else:
            assert f1 == 8, (idx, d, f1)


@pytest.mark.skipif(not STOCK_REF.exists(), reason="stock reference set 5 not in data/work")
def test_stock_row0_bearings_fit_a_call_line_of_zero_for_eight_of_ten():
    """MEAS (A2c, stock set 5). Runs H and I are called at pane row 0 (region top 0). For their ten pieces the
    stock ybear equals h - region height (the call line at pane 0) for 8 of 10: facet 0 (idx 9, 10), facet 2
    (28, 29), facet 3 (37, 38) and facet 4 (46, 47). Facet 1 (19, 20; stock 0) is the exception. This is the
    HYPOTHESIS behind the 8-row door offset seen in the DOS W view (run H); not yet tested by a build."""
    buf = STOCK_REF.read_bytes()
    o, e = we.glib_entries(buf)[5]
    s = buf[o:e]
    hit, rows = 0, []
    for idx in range(1, 48):
        f, d = next((ff, idx - wb.NEAR_BASE[ff]) for ff in range(5)
                    if idx - wb.NEAR_BASE[ff] in wb.DEPTHS and wb.near_index(ff, idx - wb.NEAR_BASE[ff]) == idx)
        if d not in (7, 8):
            continue
        p = we.piece(s, idx)
        rh = wb.region_for(d)["rect"][3]
        rows.append(idx)
        if p["yb"] == p["h"] - rh:
            hit += 1
    assert rows == [9, 10, 19, 20, 28, 29, 37, 38, 46, 47]
    assert hit == 8


# ----------------------------------------------------------------- end to end, synthetic

def _write_ref(path, exact):
    pieces = []
    for idx in range(1, 48):
        h, w = exact[idx]
        pieces.append(gw.encode_piece(h, 0, 0, w, [[1] * w for _ in range(h)], transparent=True))
    sets = [gw.build_set(pieces, (32, wb.EGA)) for _ in range(6)]
    path.write_bytes(gw.build_library(sets))


def _fake_slice_report(monkeypatch):
    def fake(install, area, block, record, set_slot, slice_no, **kw):
        source = (set_slot - 1) * 5 + slice_no + 1      # the PoR slot whose art is asked for
        return {"frames": _frames(source), "runs": [], "info": {"walldef_file": "WALLDEF2.DAX",
                                                              "bank_block": 1, "record_sha256": "00",
                                                              "naming": "single-record",
                                                              "relocation_wraps": 0}, "slot": source}
    monkeypatch.setattr(gpr, "slice_report", fake)


def test_build_region_and_swap_end_to_end(tmp_path, monkeypatch):
    exact = _exact_ref()
    ref_path = tmp_path / "data" / "ref.ctl"
    ref_path.parent.mkdir(parents=True)
    _write_ref(ref_path, exact)
    _fake_slice_report(monkeypatch)
    out = tmp_path / "data" / "out-f1f2"
    doc = wb.build(tmp_path / "install", 2, 1, 0, ref_path, 0, out, wb.BEARING_REGION, [(11, 14)])
    assert doc["variant"]["bearing"] == "region"
    assert doc["variant"]["swaps"] == [[11, 14]]
    assert doc["variant"]["source_of_position"]["11"] == 14
    man = json.loads((out / "manifest.json").read_text())
    assert man["wall_bindings"]["11"] == 14 and man["wall_bindings"]["14"] == 11
    assert man["wall_bindings"]["12"] == 12
    set16 = (out / "perid" / "8x8d1016.ctl").read_bytes()
    # set 16 facet 0 (idx 1..10) is drawn from PoR slot 14's art; facet 3 (idx 30..38) from slot 11's
    cut_pos11 = wb.cut_slot(_frames(14), 11, exact)["cuts"]      # position 11 draws slot 14's frames
    cut_pos14 = wb.cut_slot(_frames(11), 14, exact)["cuts"]      # position 14 draws slot 11's frames
    assert _piece_bytes(set16, 1) == _cut_flat(cut_pos11[-1])    # facet 0, depth -1 (idx 1)
    assert _piece_bytes(set16, 30) == _cut_flat(cut_pos14[0])    # facet 3, depth 0 (idx 30)
    for d in wb.DEPTHS:
        p = we.piece(set16, wb.near_index(0, d))
        assert p["yb"] == p["h"] + wb.CALL_LINE_OFFSET - wb.region_for(d)["rect"][3]


def test_build_default_has_no_variant_block_and_identity_manifest(tmp_path, monkeypatch):
    exact = _exact_ref()
    ref_path = tmp_path / "data" / "ref.ctl"
    ref_path.parent.mkdir(parents=True)
    _write_ref(ref_path, exact)
    _fake_slice_report(monkeypatch)
    out = tmp_path / "data" / "out-default"
    doc = wb.build(tmp_path / "install", 2, 1, 0, ref_path, 0, out)
    assert "variant" not in doc
    man = json.loads((out / "manifest.json").read_text())
    assert man["wall_bindings"] == {str(s): s for s in range(1, 16)}


def _piece_bytes(set_bytes, idx):
    p = we.piece(set_bytes, idx)
    return list(p["px"])
