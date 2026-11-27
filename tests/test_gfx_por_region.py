"""Tests for tools/gfx_por_region.py (isolated wall-slice renders from the PoR view renderer).

Synthetic fixtures (tmp_path) for everything except the last test, which reads the retail install and
the captured surveys and SKIPS when either is absent. Fixture writers are imported from the predictor's
test module (helpers only). Nothing is written outside tmp_path, and nothing under the install is written.
"""
import json
import os
import struct
import zlib
from pathlib import Path

import pytest

import test_por_view_predict as tpp  # helpers only (its test_ functions are not imported)
import gfx_por_region as g
import por_render_view as prv
import por_view_predict as pp

GEO_BLOCK = 20
AREA = 2
BANK_SET1 = 2          # WALLDEF2 block 2 (one record) pairs with 8X8D2 block 2
MULTI_BLOCK = 5        # WALLDEF2 block 5 holds two records: banks 51 and 52
REPO = Path(__file__).resolve().parent.parent
REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))
REAL_SURVEY = REPO / "data" / "work" / "por-survey" / "synth-a-GEO2_9"


# ---- synthetic writers (test-only) ---------------------------------------------

def _bank_tiles(bid: int):
    """70 packed 32-byte tiles. Values cycle through 0..15 so some pixels are the key 0xD."""
    return [bytes((((t + bid + k) % 16) * 17) & 0xFF for k in range(32)) for t in range(70)]


def _wd_single():
    """780 raw bytes that land in set 1's id range (0x2E..0x73), with some empty (0) entries."""
    return tpp.wd_raw(lambda i: 0 if i % 9 == 0 else 0x2E + (i % 70))


def _wd_record(seed: int):
    return tpp.wd_raw(lambda i: 0 if i % 11 == 0 else 0x2E + ((i * seed) % 70))


def build_install(root: Path) -> Path:
    """GEO2.DAX (block 20: a dense map), WALLDEF2.DAX (block 2: one record; block 5: two records),
    8X8D2.DAX (blocks 2, 51, 52: 70 tiles each), 8X8D1.DAX (block 9, set-0 archive)."""
    install = root / "install"
    install.mkdir(parents=True)
    cells = {(x, y): {"N": 1 + (x + 2 * y) % 15, "E": 1 + (3 * x + y) % 15,
                      "S": 1 + (x + 5 * y) % 15, "W": 1 + (2 * x + 3 * y) % 15}
             for y in range(16) for x in range(16)}
    (install / "GEO2.DAX").write_bytes(tpp.make_dax([(GEO_BLOCK, tpp.geo_raw(cells))]))
    (install / "WALLDEF2.DAX").write_bytes(tpp.make_dax([
        (2, _wd_single()), (MULTI_BLOCK, _wd_record(3) + _wd_record(7))]))
    (install / "8X8D2.DAX").write_bytes(tpp.make_dax([
        (2, tpp.tile_block(_bank_tiles(2))), (51, tpp.tile_block(_bank_tiles(51))),
        (52, tpp.tile_block(_bank_tiles(52)))]))
    (install / "8X8D1.DAX").write_bytes(tpp.make_dax([(9, tpp.tile_block([bytes(32), bytes([1] * 32)]))]))
    return install


def _png_rows(data: bytes):
    """(width, height, rows of RGB bytes) of a PNG written by encode_png (8-bit RGB, filter 0)."""
    assert data[:8] == prv.PNG_SIG
    pos, idat, width, height = 8, b"", 0, 0
    while pos < len(data):
        (n,) = struct.unpack(">I", data[pos:pos + 4])
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            width, height = struct.unpack(">II", body[:8])
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    raw = zlib.decompress(idat)
    stride = 3 * width + 1
    rows = [raw[y * stride + 1:(y + 1) * stride] for y in range(height)]
    return width, height, rows


# ---- slot, run and table arithmetic ---------------------------------------------

def test_slot_mapping_matches_the_renderer_rule():
    assert g.slot_of(1, 0) == 1 and g.slot_of(1, 4) == 5
    assert g.slot_of(2, 0) == 6 and g.slot_of(3, 4) == 15
    for s in (1, 2, 3):
        for k in range(5):
            slot = g.slot_of(s, k)
            assert (slot - 1) // 5 == s - 1 and (slot - 1) % 5 == k


@pytest.mark.parametrize("set_slot, slice_no", [(0, 0), (4, 0), (1, 5), (1, -1), (True, 0), (1.0, 0)])
def test_slot_refuses_bad_set_or_slice(set_slot, slice_no):
    with pytest.raises(g.Refusal):
        g.slot_of(set_slot, slice_no)


def test_depth_run_is_0_to_9_only():
    assert g.check_run(0) == 0 and g.check_run(9) == 9
    for bad in (-1, 10, True, "A"):
        with pytest.raises(g.Refusal):
            g.check_run(bad)


def test_run_rectangles_are_the_renderer_tables_and_tile_the_slice():
    runs = g.run_rectangles()
    assert len(runs) == 10
    for p, r in enumerate(runs):
        assert r["run"] == "ABCDEFGHIJ"[p] and r["name"] == pp.PIECE_NAME[p]
        assert r["row_base"] == pp.ROW_BASE[p] and r["col_base"] == pp.COLUMN_BASE[p]
        assert r["rows"] == pp.ROW_COUNT[p] and r["cols"] == pp.COL_COUNT[p]
        assert r["table_entries"] == pp.ROW_COUNT[p] * pp.COL_COUNT[p]
    # the ten runs read the 156 columns of one slice exactly once each (J starts at the piece-9 start)
    spans = []
    for p, r in enumerate(runs):
        spans.append(set(range(r["table_start"], r["table_start"] + r["table_entries"])))
    assert set().union(*spans) == set(range(pp.WALL_COLS))
    assert sum(len(s) for s in spans) == pp.WALL_COLS
    assert runs[9]["table_start"] == pp.PIECE9_START_TABLE == 154
    assert g.run_rectangles(pp.PIECE9_START_ALT)[9]["table_start"] == 1


# ---- the walk: scene calls, minimal scene ---------------------------------------

def _dense():
    return tpp.geo_map({(x, y): {"N": 1 + (x + 2 * y) % 15, "E": 1 + (3 * x + y) % 15,
                                 "S": 1 + (x + 5 * y) % 15, "W": 1 + (2 * x + 3 * y) % 15}
                        for y in range(16) for x in range(16)})


def _tables(seed=0):
    return [[((i + s + seed) % 250) + 1 for i in range(pp.WALLDEF_RECORD)] for s in (0, 97, 194)]


@pytest.mark.parametrize("facing", [0, 2, 4, 6])
@pytest.mark.parametrize("offmap", ["wrap", "open"])
@pytest.mark.parametrize("xy", [(2, 2), (8, 8), (0, 0), (15, 15), (1, 14)])
def test_recorded_calls_reproduce_the_predictors_grid(facing, offmap, xy):
    """The recorder's calls, placed by the renderer's own draw_3d_8x8_titles, give predict_ids exactly."""
    geo, tables = _dense(), _tables()
    x, y = xy
    calls = g.scene_calls(geo, x, y, facing, offmap)
    grid = [[0] * 11 for _ in range(11)]
    for piece, slot, row, col in calls:
        pp.draw_3d_8x8_titles(grid, tables, piece, slot, row, col, pp.PIECE9_START_TABLE)
    assert grid == pp.predict_ids(geo, x, y, facing, offmap, wd=tables)


@pytest.mark.parametrize("facing", [0, 2, 4, 6])
@pytest.mark.parametrize("offmap", ["wrap", "open"])
def test_minimal_scene_walks_the_same_calls(facing, offmap):
    """A sparse map with only the cells the walk reads yields the identical call list."""
    geo = _dense()
    for x, y in [(2, 2), (0, 15), (15, 0)]:
        sparse = g.minimal_geo(geo, x, y, facing, offmap)
        assert len(sparse) < 256
        assert g.scene_calls(sparse, x, y, facing, offmap) == g.scene_calls(geo, x, y, facing, offmap)


# ---- paint, layers and composition ----------------------------------------------

def _one_cell_seq(tile, cell=(3, 4)):
    seq = [[[] for _ in range(11)] for _ in range(11)]
    seq[cell[0]][cell[1]].append((tile, 0, 0, 1))
    return seq


def test_paint_places_tile_pixels_in_their_cell_and_keeps_key_over_background():
    tile = [(i % 13) for i in range(64)]           # 0..12: no key
    keyed = [13 if i % 2 else 7 for i in range(64)]
    banks = {5: tile, 6: keyed}
    frame, last = g.paint(_one_cell_seq(5), banks, None)
    assert [frame[3 * 8 + r][4 * 8 + c] for r in range(8) for c in range(8)] == tile
    assert frame[0][0] is None and last[3][4] == 0 and last[0][0] is None
    bg = [[9] * 64 for _ in range(11)]
    frame2, _ = g.paint(_one_cell_seq(6), banks, bg)
    cell = [frame2[3 * 8 + r][4 * 8 + c] for r in range(8) for c in range(8)]
    assert cell == [7 if i % 2 == 0 else 9 for i in range(64)]     # key keeps the background
    frame3, _ = g.paint(_one_cell_seq(6), banks, None)
    cell3 = [frame3[3 * 8 + r][4 * 8 + c] for r in range(8) for c in range(8)]
    assert cell3 == [7 if i % 2 == 0 else 13 for i in range(64)]   # isolated: key shows as 13


def test_unresolved_tile_paints_nothing_and_leaves_last_unset():
    frame, last = g.paint(_one_cell_seq(99), {5: [1] * 64}, None)
    assert all(v is None for row in frame for v in row)
    assert last[3][4] is None


def test_scene_equals_composed_layers_on_a_synthetic_scene():
    """The composition rule (layers ordered per cell by their last call) reproduces the scene's own paint."""
    geo, tables = _dense(), _tables(5)
    banks = {v: [((v * 7 + i * 3) % 16) if (i + v) % 5 else 13 for i in range(64)] for v in range(1, 256)}
    bg = [[(cy * 3 + i) % 15 for i in range(64)] for cy in range(11)]
    for facing in (0, 2, 4, 6):
        for xy in [(2, 2), (9, 6), (13, 12)]:
            x, y = xy
            scene = g.scene_frame(geo, x, y, facing, tables, banks, bg)
            layers = list(g.scene_layers(geo, x, y, facing, tables, banks).values())
            assert g.diff_count(g.compose(bg, layers), scene) == 0


def test_render_slice_is_the_isolated_layer_of_the_uniform_scene(tmp_path):
    install = build_install(tmp_path)
    for set_slot, slice_no, run in [(1, 0, 6), (1, 3, 2), (2, 1, 9), (3, 4, 0)]:
        frame = g.render_slice(install, AREA, 2 if set_slot == 1 else MULTI_BLOCK, 0 if set_slot == 1 else 1,
                               set_slot, slice_no, run)
        assert len(frame) == 88 and all(len(row) == 88 for row in frame)
        vals = {v for row in frame for v in row}
        assert vals <= set(range(16)) | {None, 13}
        drawn = sum(1 for row in frame for v in row if v is not None)
        assert drawn > 0


def test_render_slice_matches_scene_layer_for_the_slot_and_run(tmp_path):
    install = build_install(tmp_path)
    tables, banks, _ = g.slice_inputs(install, AREA, 2, 0, 1)
    uniform = g.uniform_geo(g.slot_of(1, 2))
    layers = g.scene_layers(uniform, g.DEFAULT_X, g.DEFAULT_Y, g.DEFAULT_FACING, tables, banks)
    for run in (0, 4, 6, 9):
        frame = g.render_slice(install, AREA, 2, 0, 1, 2, run)
        assert frame == layers[(g.slot_of(1, 2), run)][0]


def test_render_slice_refuses_bad_run_slice_and_record(tmp_path):
    install = build_install(tmp_path)
    with pytest.raises(g.Refusal):
        g.render_slice(install, AREA, 2, 0, 1, 0, 10)
    with pytest.raises(g.Refusal):
        g.render_slice(install, AREA, 2, 0, 1, 5, 0)
    with pytest.raises(g.Refusal):
        g.render_slice(install, AREA, MULTI_BLOCK, 2, 1, 0, 0)     # two records: 0..1 only


def test_multi_record_block_names_its_banks_as_the_spill_hypothesis(tmp_path):
    install = build_install(tmp_path)
    _t, info = g.slice_table(install, AREA, MULTI_BLOCK, 1, 2)
    assert info["records_in_block"] == 2 and info["bank_block"] == MULTI_BLOCK * 10 + 1 + 1 == 52
    assert info["naming"] == "spill (hypothesis)"
    _t, one = g.slice_table(install, AREA, 2, 0, 1)
    assert one["bank_block"] == 2 and one["naming"] == "single-record" and one["records_in_block"] == 1


# ---- output ---------------------------------------------------------------------

def test_png_uses_the_ega_table_and_magenta_for_the_key(tmp_path):
    frame = [[None] * 88 for _ in range(88)]
    frame[0][0] = 4          # EGA 4 = (170, 0, 0)
    frame[0][1] = 13         # key
    w, h, rows = _png_rows(g.frame_png(frame, scale=1))
    assert (w, h) == (88, 88)
    assert tuple(rows[0][0:3]) == (170, 0, 0)
    assert tuple(rows[0][3:6]) == g.KEY_RGB
    assert tuple(rows[0][6:9]) == g.UNDRAWN_RGB


def test_write_slice_writes_ten_pngs_and_json_and_no_paths(tmp_path):
    install = build_install(tmp_path)
    out = tmp_path / "data" / "slice-out"
    doc = g.write_slice(install, AREA, 2, 0, 6, out)
    names = sorted(p.name for p in out.iterdir())
    assert names == sorted([f"run_{c}.png" for c in "ABCDEFGHIJ"] + ["runs.json"])
    data = json.loads((out / "runs.json").read_text(encoding="utf-8"))
    assert data["playable"] is False and data["binds_wall_slot"] is False
    assert data["set"] == 2 and data["slice"] == 0 and data["wall_slot"] == 6
    assert len(data["runs"]) == 10
    text = (out / "runs.json").read_text(encoding="utf-8")
    assert str(install) not in text and str(tmp_path) not in text
    assert doc["runs"] == data["runs"]


def test_out_must_be_under_data_new_or_empty_and_outside_the_install(tmp_path, capsys):
    install = build_install(tmp_path)
    assert g.main(["--install", str(install), "--area", "2", "--block", "2", "--record", "0", "--slot", "1",
                   "--out", str(tmp_path / "nodata")]) == 2
    occupied = tmp_path / "data" / "occupied"
    occupied.mkdir(parents=True)
    (occupied / "x.txt").write_text("x")
    assert g.main(["--install", str(install), "--area", "2", "--block", "2", "--record", "0", "--slot", "1",
                   "--out", str(occupied)]) == 2
    inside = install / "data" / "in-install"
    assert g.main(["--install", str(install), "--area", "2", "--block", "2", "--record", "0", "--slot", "1",
                   "--out", str(inside)]) == 2
    assert "refused" in capsys.readouterr().err


def test_cli_slot_range_is_checked(tmp_path, capsys):
    install = build_install(tmp_path)
    for bad in ("0", "16"):
        assert g.main(["--install", str(install), "--area", "2", "--block", "2", "--record", "0",
                       "--slot", bad, "--out", str(tmp_path / "data" / f"s{bad}")]) == 2
    capsys.readouterr()


def test_cli_writes_the_slice_and_reports(tmp_path, capsys):
    install = build_install(tmp_path)
    out = tmp_path / "data" / "cli"
    rc = g.main(["--install", str(install), "--area", "2", "--block", "2", "--record", "0", "--slot", "7",
                 "--out", str(out)])
    assert rc == 0
    text = capsys.readouterr().out
    assert "set 2, slice 1" in text and "binds no wall slot" in text
    assert (out / "run_J.png").read_bytes()[:8] == prv.PNG_SIG


# ---- real install (skips when absent) --------------------------------------------

@pytest.mark.skipif(not (REAL_INSTALL / "GEO2.DAX").exists() or not REAL_SURVEY.is_dir(),
                    reason="Pool of Radiance install or the captured survey is absent")
def test_real_install_scene_and_composition_match_the_renderer_on_every_captured_view():
    """Check 1: a minimal synthetic scene (only the GEO cells the walk reads) renders each captured view exactly
    as the renderer does. Check 2: the isolated layers composed over the learned background give the same
    frame. Both on all 134 views of synth-a-GEO2_9 (WALLDEF set 1 = block 2, set 2 = block 4, set 3 = block 1)."""
    inp = prv.load_inputs(REAL_SURVEY, REAL_INSTALL, 2, {1: 2, 2: 4, 3: 1}, False)
    geo, tables, banks = inp["geo"], inp["tables"], inp["banks"]
    bg = [r["pixels"] for r in prv.learn_background(inp["views"], geo, tables)]
    bad1 = bad2 = 0
    for v in inp["views"]:
        x, y, f = v["x"], v["y"], v["facing"]
        tool = prv.render_view_detail(geo, x, y, f, tables, banks, bg)[0]
        assert [list(r) for r in tool] == [list(bytes(v["raw"][i * 88:(i + 1) * 88])) for i in range(88)]
        sparse = g.minimal_geo(geo, x, y, f)
        bad1 += g.diff_count(g.scene_frame(sparse, x, y, f, tables, banks, bg), tool)
        bad2 += g.diff_count(g.compose(bg, list(g.scene_layers(sparse, x, y, f, tables, banks).values())), tool)
    assert bad1 == 0 and bad2 == 0
