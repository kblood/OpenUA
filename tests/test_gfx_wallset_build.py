"""Synthetic tests for tools/gfx_wallset_build.py (G-ART A1). No PoR install and no FRUA file is read:
frames are generated here, and build() is run with slice_report monkeypatched and a synthetic reference
library. Run: python -m pytest tests/test_gfx_wallset_build.py -q"""
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_wallset_build as wb  # noqa: E402
import gfx_glib_writer as gw  # noqa: E402
import gfx_cut_front as gcf  # noqa: E402
import gfx_por_region as gpr  # noqa: E402
import gfx_view_assemble as gva  # noqa: E402
import wall_extract as we  # noqa: E402


def _frame(run, salt=0):
    """A synthetic 88x88 run frame: opaque 0..15 almost everywhere, some None and some key (13)."""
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
    """idx -> (h, w) equal to the PoR region of the depth that owns idx: no cropping at all."""
    ref = {}
    for idx, (_f, d) in wb.owners().items():
        reg = wb.region_for(d)
        ref[idx] = (reg["rect"][3], reg["rect"][2])
    return ref


# ----------------------------------------------------------------- index arithmetic

def test_facet_ranges_match_boot_c_arithmetic():
    # boot.c:14785-14796: facets 0,1 near = 10f + sub + 1; facets 2..4 near = 9f + sub + 2 (sub = d + 1).
    assert [wb.near_index(0, d) for d in (-1, 0, 8)] == [1, 2, 10]
    assert [wb.near_index(1, d) for d in (-1, 8)] == [11, 20]
    assert [wb.near_index(2, d) for d in (-1, 8)] == [20, 29]
    assert [wb.near_index(3, d) for d in (-1, 8)] == [29, 38]
    assert [wb.near_index(4, d) for d in (-1, 8)] == [38, 47]


def test_all_47_pieces_have_a_claimant_and_three_are_shared():
    c = wb.claims()
    assert all(len(v) >= 1 for v in c.values())
    assert wb.collisions() == {20: [(1, 8), (2, -1)], 29: [(2, 8), (3, -1)], 38: [(3, 8), (4, -1)]}
    own = wb.owners()
    assert own[20] == (1, 8) and own[29] == (2, 8) and own[38] == (3, 8)
    assert own[1] == (0, -1) and own[47] == (4, 8)


def test_far_cap_is_facet0_piece_of_same_depth():
    assert [wb.far_index(d) for d in (-1, 0, 8)] == [1, 2, 10]


def test_slot_group_facet_roundtrip():
    assert wb.group_facet_of(1) == (1, 0)
    assert wb.group_facet_of(14) == (3, 3)
    assert wb.group_facet_of(15) == (3, 4)
    for g in range(1, 4):
        for f in range(5):
            assert wb.group_facet_of(wb.slot_of(g, f)) == (g, f)


def test_depth_to_run_is_J_then_A_to_I():
    assert wb.run_for_depth(-1) == 9 and wb.RUN_LETTERS[9] == "J"
    assert wb.run_for_depth(0) == 0 and wb.RUN_LETTERS[0] == "A"
    assert wb.run_for_depth(8) == 8 and wb.RUN_LETTERS[8] == "I"


def test_bad_facet_or_depth_is_refused():
    with pytest.raises(wb.Refusal):
        wb.near_index(5, 0)
    with pytest.raises(wb.Refusal):
        wb.near_index(0, 9)


# ----------------------------------------------------------------- geometry and placement

def test_blit_even_and_odd_rows():
    top, left, yb = wb.blit_for(32, 40)          # even: no bearing
    assert yb == 0 and top == 8000 + (32 + 24) // 2 and left == 8000 + (40 + 24) // 2
    top, left, yb = wb.blit_for(0, 41)           # odd: bearing 1 puts the top row on pane row 41
    assert yb == 1
    assert 2 * (left - 8000) - yb == 41 + gva.PANE_LO


def test_piece_geometry_is_bottom_aligned_and_refuses_oversize():
    g = wb.piece_geometry(7, 78, 16)             # depth 7 is run H, region 16x88 at (0,0)
    assert g["region"] == [0, 0, 16, 88]
    assert g["rect"] == [0, 10, 16, 78]
    assert g["dropped_top_rows"] == 10 and g["dropped_right_cols"] == 0 and not g["exact"]
    assert wb.piece_geometry(8, 88, 16)["exact"]
    with pytest.raises(wb.Refusal):
        wb.piece_geometry(-1, 78, 16)            # run J region is 16 tall, 8 wide: a 78-tall piece never fits


def test_cut_piece_placement_matches_frame_exactly():
    frame = _frame(9)
    geom = wb.piece_geometry(-1, 8, 8)           # run J, 8x8 out of the 8x16 region, bottom rows
    cut = wb.cut_piece(frame, geom, 1, 8, 8)
    assert cut["validation"]["diff_count"] == 0
    assert cut["validation"]["extra_drawn"] == 0
    assert cut["h"] == 8 and cut["w"] == 8 and cut["ybear"] == 0
    x, y, w, h = geom["rect"]
    expect = [[gcf.convert(frame[y + r][x + c]) for c in range(w)] for r in range(h)]
    assert cut["rows"] == expect
    assert cut["transparent"] == sum(1 for row in expect for v in row if v == 255)


def test_cut_piece_odd_height_uses_bearing_and_still_matches():
    frame = _frame(4)
    geom = wb.piece_geometry(1, 15, 8)           # 8x15 inside the 8x24 region (odd top row)
    cut = wb.cut_piece(frame, geom, 22, 15, 8)
    assert cut["ybear"] == 1 and cut["validation"]["diff_count"] == 0


# ----------------------------------------------------------------- per-slot and per-group

def test_lost_claims_are_not_cut_and_winners_are_exact_here():
    slot_cuts = {s: wb.cut_slot(_frames(s), s, _exact_ref()) for s in range(1, 16)}
    lost = [(s, d) for s in slot_cuts for d, c in slot_cuts[s]["cuts"].items() if c["lost"]]
    assert sorted(lost) == sorted([(s, -1) for s in (3, 8, 13)] + [(s, -1) for s in (4, 9, 14)]
                                  + [(s, -1) for s in (5, 10, 15)])
    for s in slot_cuts:
        for c in slot_cuts[s]["cuts"].values():
            if not c["lost"]:
                assert c["validation"]["diff_count"] == 0


def test_group_set_reads_back_48_items_with_palette():
    slot_cuts = {s: wb.cut_slot(_frames(s), s, _exact_ref()) for s in range(1, 16)}
    set_bytes, sources, pieces = wb.build_group(3, slot_cuts, _exact_ref())
    rb = wb._check_readback(set_bytes, pieces)
    assert rb["items"] == 48 and rb["pieces_read_back"] == 47 and rb["mismatch_idx"] == []
    assert rb["palette_item0_ok"]
    assert [s["idx"] for s in sources] == list(range(1, 48))
    assert all(not s["placeholder"] for s in sources)
    # idx 20 in group 3 is slot 13's (facet 1 slot is 12); facet 2 slot 13's depth -1 claim is lost
    s20 = [s for s in sources if s["idx"] == 20][0]
    assert s20["slot"] == 12 and s20["depth"] == 8
    assert s20["lost_claimants"] == [{"slot": 13, "facet": 2, "depth": -1}]


def test_palette_is_padded_band_from_32():
    item0 = wb._item0(gw.build_set([], (wb.BAND_BASE, wb.EGA)))
    assert item0 == gw.encode_palette(gw.pad_band_palette(wb.EGA), 32)
    assert len(gw.pad_band_palette(wb.EGA)) == 37


def test_palette_index_is_32_plus_por_value():
    assert wb._pane_to_rgb(32) == wb.EGA[0]
    assert wb._pane_to_rgb(32 + 7) == wb.EGA[7]
    assert wb._pane_to_rgb(None) == gva.BACKGROUND_RGB
    assert wb._por_to_rgb(gpr.KEY) == gpr.KEY_RGB


def test_corridor_pane_draws_something_and_uses_slot_facet():
    slot_cuts = {s: wb.cut_slot(_frames(s), s, _exact_ref()) for s in range(1, 16)}
    _b, _s, pieces = wb.build_group(1, slot_cuts, _exact_ref())
    pane = wb.corridor_pane(pieces, 4)          # facet 3 of group 1
    drawn = sum(1 for row in pane for v in row if v is not None)
    assert drawn > 0
    blits = [b for b in gva.trace25_blits() if b.role == "near"]
    assert blits and all(wb.near_index(3, b.depth) in range(1, 48) for b in blits)


# ----------------------------------------------------------------- coverage and manifest

def test_coverage_codes_and_totals_on_exact_reference():
    slot_cuts = {s: wb.cut_slot(_frames(s), s, _exact_ref()) for s in range(1, 16)}
    group_info = []
    for g in range(1, 4):
        _b, sources, _p = wb.build_group(g, slot_cuts, _exact_ref())
        group_info.append({"group": g, "sources": sources})
    cov = wb.coverage_table(slot_cuts, group_info)
    t = cov["totals"]
    assert t["own_lost"] == 9 and t["placeholders"] == 0 and t["empty_pieces"] == 0
    assert t["own_written_exact"] + t["own_written_cropped"] == 141
    row1 = [r for r in cov["rows"] if r["idx"] == 1][0]["cells"]
    assert row1["1"] == "E" and row1["3"] == "F" and row1["2"] == "."
    row20 = [r for r in cov["rows"] if r["idx"] == 20][0]["cells"]
    assert row20["12"] == "E" and row20["13"] == "L"
    md = wb.coverage_md(cov)
    assert md.startswith("# G-ART A1 coverage") and "Totals:" in md


def test_checkout_refuses_non_data_and_install(tmp_path):
    with pytest.raises(wb.Refusal):
        wb._check_out(tmp_path / "out", tmp_path / "install")          # no 'data' in the path
    data = tmp_path / "data"
    inst = data / "install"
    with pytest.raises(wb.Refusal):
        wb._check_out(inst / "x", inst)                                  # inside the install
    fresh = data / "fresh"
    wb._check_out(fresh, tmp_path / "install")                           # new folder: accepted
    fresh.mkdir(parents=True)
    (fresh / "stale.txt").write_text("x")
    with pytest.raises(wb.Refusal):
        wb._check_out(fresh, tmp_path / "install")                       # not empty


def _write_ref(path, exact):
    pieces = []
    for idx in range(1, 48):
        h, w = exact[idx]
        pieces.append(gw.encode_piece(h, 0, 0, w, [[1] * w for _ in range(h)], transparent=True))
    sets = [gw.build_set(pieces, (32, wb.EGA)) for _ in range(6)]
    path.write_bytes(gw.build_library(sets))


def test_build_end_to_end_with_synthetic_inputs(tmp_path, monkeypatch):
    exact = _exact_ref()
    ref_path = tmp_path / "data" / "ref.ctl"
    ref_path.parent.mkdir(parents=True)
    _write_ref(ref_path, exact)

    def fake_slice_report(install, area, block, record, set_slot, slice_no, **kw):
        slot = (set_slot - 1) * 5 + slice_no + 1
        return {"frames": _frames(slot), "runs": [], "info": {"walldef_file": "WALLDEF2.DAX",
                                                              "bank_block": 1, "record_sha256": "00",
                                                              "naming": "single-record",
                                                              "relocation_wraps": 0}, "slot": slot}

    monkeypatch.setattr(gpr, "slice_report", fake_slice_report)
    out = tmp_path / "data" / "out"
    doc = wb.build(tmp_path / "install", 2, 1, 0, ref_path, 0, out)
    assert doc["playable"] is False and doc["binds_wall_slot"] is False
    assert [g["items"] for g in doc["groups"]] == [48, 48, 48]
    assert all(g["readback"]["pieces_read_back"] == 47 for g in doc["groups"])
    names = sorted(p.name for p in (out / "perid").iterdir())
    assert names == ["8x8d1014.ctl", "8x8d1015.ctl", "8x8d1016.ctl"]
    for n in names:
        data = (out / "perid" / n).read_bytes()
        assert data[:4] == b"GLIB"
        assert we.piece(data, 1)["h"] == exact[1][0]
    lib = (out / "lib-14-16.glib").read_bytes()
    assert lib[:4] == b"GLIB" and len(we.glib_entries(lib)) == 3
    man = json.loads((out / "manifest.json").read_text())
    assert man["wall_bindings"] == {str(s): s for s in range(1, 16)}
    assert man["art_sets"] == [14, 15, 16]
    assert "door_bindings" not in man
    for png in ("corridor-sheet.png", "por-runs-sheet.png", "corridor/slot-01.png"):
        assert (out / png).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    cov = json.loads((out / "coverage.json").read_text())
    assert cov["totals"]["own_lost"] == 9
    cut_rows = json.loads((out / "cut_report.json").read_text())["rows"]
    assert len(cut_rows) == 150


def test_build_refuses_out_outside_data(tmp_path):
    with pytest.raises(wb.Refusal):
        wb.build(tmp_path / "install", 2, 1, 0, tmp_path / "ref.ctl", 0, tmp_path / "out")


def test_load_ref_sizes_reads_set_index(tmp_path):
    exact = _exact_ref()
    ref_path = tmp_path / "ref.ctl"
    _write_ref(ref_path, exact)
    sizes = wb.load_ref_sizes(ref_path, 2)
    assert sizes[9] == exact[9] and len(sizes) == 47
    with pytest.raises(wb.Refusal):
        wb.load_ref_sizes(ref_path, 9)


# ----------------------------------------------------------------- A3h: --fullsize (whole PoR region, no crop)

def test_fullsize_cut_is_the_whole_region_with_region0_bearing_and_places_exactly():
    frames = _frames(3)
    sc = wb.cut_slot(frames, 14, _exact_ref(), wb.BEARING_REGION0, fullsize=True)   # group 3, facet 3 (slot 14)
    written = [c for c in sc["cuts"].values() if not c["lost"]]
    assert len(written) == 10 - 1                      # one lost claim (facet 3 d=-1, shared idx 29)
    for c in written:
        reg = wb.region_for(c["depth"])
        rx, ry, rw, rh = reg["rect"]
        assert (c["h"], c["w"]) == (rh, rw) and c["exact"] is True and c["dropped_top_rows"] == 0
        assert c["ybear"] == wb.call_offset_of(wb.BEARING_REGION0, ry)   # A-G, J: 8; H, I: 0
        assert c["validation"]["diff_count"] == 0 and c["validation"]["extra_drawn"] == 0
        assert c["validation"]["engine_top_ok"] is True and c["validation"]["engine_bottom_ok"] is True


def test_fullsize_bearing_is_region_origin_minus_call_origin_for_every_depth():
    for d in wb.DEPTHS:
        ry = wb.region_for(d)["rect"][1]
        h = wb.region_for(d)["rect"][3]
        # the engine top = call line - ybear must be the region top (ry), for every depth
        assert ry + wb.call_offset_of(wb.BEARING_REGION0, ry) - wb.bearing_for(wb.BEARING_REGION0, h, h, 0, ry) == ry


def test_fullsize_needs_region0_bearing(tmp_path):
    with pytest.raises(wb.Refusal, match="fullsize needs bearing region0"):
        wb.build(tmp_path / "install", 2, 1, 0, tmp_path / "ref.ctl", 0, tmp_path / "data" / "out",
                 wb.BEARING_BLIT, fullsize=True)


def test_default_cut_is_unchanged_by_the_fullsize_option():
    ref = _exact_ref()
    frames = _frames(1)
    a = wb.cut_slot(frames, 2, ref)
    b = wb.cut_slot(frames, 2, ref, wb.BEARING_BLIT, fullsize=False)
    assert a == b


def test_build_end_to_end_fullsize_writes_region_sizes(tmp_path, monkeypatch):
    exact = _exact_ref()
    ref_path = tmp_path / "data" / "ref.ctl"
    ref_path.parent.mkdir(parents=True)
    _write_ref(ref_path, exact)

    def fake_slice_report(install, area, block, record, set_slot, slice_no, **kw):
        slot = (set_slot - 1) * 5 + slice_no + 1
        return {"frames": _frames(slot), "runs": [], "info": {"walldef_file": "WALLDEF2.DAX",
                                                              "bank_block": 1, "record_sha256": "00",
                                                              "naming": "single-record",
                                                              "relocation_wraps": 0}, "slot": slot}

    monkeypatch.setattr(gpr, "slice_report", fake_slice_report)
    out = tmp_path / "data" / "out-full"
    doc = wb.build(tmp_path / "install", 2, 1, 0, ref_path, 0, out, wb.BEARING_REGION0, fullsize=True)
    assert doc["variant"]["cut"] == "fullsize" and doc["playable"] is False
    lib = (out / "lib-14-16.glib").read_bytes()
    items = we.glib_entries(lib)
    assert len(items) == 3
    set1 = lib[items[0][0]:items[0][1]]
    # idx 1 = facet 0 depth -1 (run J, 16x8); idx 9 = facet 0 depth 7 (run H, 88x16); idx 8 = depth 6 (G, 64x56)
    for idx, d in ((1, -1), (8, 6), (9, 7)):
        reg = wb.region_for(d)
        p = we.piece(set1, idx)
        assert (p["h"], p["w"]) == (reg["rect"][3], reg["rect"][2])
    assert we.piece(set1, 9)["yb"] == 0 and we.piece(set1, 8)["yb"] == 8
