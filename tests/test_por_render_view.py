"""Tests for tools/por_render_view.py (hypothesis renderer of the first-person view).

Every fixture is synthetic: GEO, WALLDEF and 8X8D DAX containers and explore directories
written to pytest's tmp_path, plus in-memory frames. No retail data is read and no process
is spawned. The tests pin the renderer's own behaviour (cell placement, bank routing, the
0xD underlay, draw order, the learned background, mismatch classes, PNG output, determinism
and refusals). They do not show that H1-H4 hold for Pool of Radiance; the survey runs do that.
"""
import hashlib
import json
import struct
import zlib
from pathlib import Path

import pytest

import test_por_view_predict as tpp  # helpers only (its test_ functions are not imported)
import por_background_model as pbm
import por_render_view as prv
import por_view_predict as pp
import por_view_tiles as pvt

GEO_BLOCK = "GEO2.DAX/20"
VALS = [c for c in range(16) if c != prv.KEY]          # 15 opaque palette indices (no 0xD)


# ---- synthetic data (test-only) ----------------------------------------------

def dense_geo():
    """Every cell of the 16x16 map has a wall slot on each edge (1..15), so most cells draw."""
    cells = {}
    for x in range(16):
        for y in range(16):
            cells[(x, y)] = {"N": 1 + (x + 2 * y) % 15, "E": 1 + (3 * x + y) % 15,
                             "S": 1 + (x + 5 * y) % 15, "W": 1 + (2 * x + 3 * y) % 15}
    return tpp.geo_map(cells)


def opaque_tile(v: int):
    """64 opaque EGA indices, none equal to 0xD, derived from the id."""
    return [VALS[(v + i) % 15] for i in range(prv.PIXELS)]


def opaque_banks():
    return {v: opaque_tile(v) for v in range(1, 256)}


def flat_background():
    """Row cy is flat at VALS[cy]; no row is the same as its neighbour."""
    return [[VALS[cy % 15]] * prv.PIXELS for cy in range(prv.CELLS)]


def drawn_cells(grid):
    return [(cx, cy) for cy in range(prv.CELLS) for cx in range(prv.CELLS) if grid[cy][cx] > 0]


def expected_frame(grid, banks, background):
    """Independent restatement for opaque banks: a drawn cell shows its last id's tile."""
    frame = [[0] * prv.VIEW for _ in range(prv.VIEW)]
    for cy in range(prv.CELLS):
        for cx in range(prv.CELLS):
            px = banks[grid[cy][cx]] if grid[cy][cx] > 0 else background[cy]
            for r in range(prv.CELL):
                for c in range(prv.CELL):
                    frame[cy * prv.CELL + r][cx * prv.CELL + c] = px[r * prv.CELL + c]
    return frame


def flatten(frame):
    return bytes(v for row in frame for v in row)


def find_multi_write(geo, tables, banks):
    """(x, y, facing, cx, cy, ids, last): a cell with two or more resolved writes with distinct ids.

    `last` is the predictor's own final id for the cell (pp.predict_ids keeps the last draw),
    so a test that checks the final draw does not depend on the renderer's write order."""
    for x in range(2, 14):
        for y in range(2, 14):
            for f in prv.pp.FACINGS:
                grid = pp.predict_ids(geo, x, y, f, prv.OFFMAP, wd=tables, piece9_start=prv.PIECE9)
                _, cells = prv.render_view_detail(geo, x, y, f, tables, banks, flat_background())
                for cy in range(prv.CELLS):
                    for cx in range(prv.CELLS):
                        ids = [w["id"] for w in cells[cy][cx]["writes"] if w["resolved"]]
                        if len(ids) >= 2 and len(set(ids)) == len(ids):
                            assert grid[cy][cx] in ids     # the predictor's last draw is one of the writes
                            return x, y, f, cx, cy, ids, grid[cy][cx]
    raise AssertionError("no cell with two distinct resolved writes; fixture is too sparse")


@pytest.fixture(scope="module")
def tables():
    return tpp.wd_tables()


@pytest.fixture(scope="module")
def geo():
    return dense_geo()


# ---------------------------------------------------------------------------
# Tile routing (H2)
# ---------------------------------------------------------------------------

def _archive(blocks):
    """The pp.load_8x8d shape: {'file', 'blocks': {id: [record]}} with packed tiles."""
    return {"file": "x", "skipped": {}, "blocks": {
        bid: [{"toc_index": 0, "status": "ok", "tiles": tiles}] for bid, tiles in blocks.items()}}


def test_id_tiles_routes_each_set_by_range_and_set0_by_block_203():
    own_tiles = [bytes([0x11]) * 32, bytes([0x22]) * 32]
    set0_tiles = [bytes([0x30 + i]) * 32 for i in range(45)]
    own = _archive({4: own_tiles})
    own["file"] = "8X8D2.DAX"
    set0 = _archive({203: set0_tiles})
    set0["file"] = "8X8D1.DAX"
    tiles, status = prv.id_tiles({2: {"bank_block": 4}}, own, set0)
    # set 2 has fix 0x74: index 0 -> id 0x74, index 1 -> id 0x75
    assert tiles[0x74] == prv.h2o.unpack_cell(own_tiles[0])
    assert tiles[0x75] == prv.h2o.unpack_cell(own_tiles[1])
    assert 0x2E not in tiles and 0x76 not in tiles
    # set 0: index id - 1 in block 203, ids 0x01..0x2D only
    assert tiles[1] == prv.h2o.unpack_cell(set0_tiles[0])
    assert tiles[0x2D] == prv.h2o.unpack_cell(set0_tiles[44])
    assert status["0"]["status"] == "ok" and status["0"]["tiles"] == 45
    assert status["2"]["status"] == "ok" and status["2"]["tiles"] == 2
    assert status["1"]["status"] == "empty-set" and status["3"]["status"] == "empty-set"


def test_id_tiles_missing_bank_block_draws_nothing_and_says_so():
    own = _archive({4: [bytes(32)]})
    own["file"] = "8X8D2.DAX"
    set0 = _archive({})
    set0["file"] = "8X8D1.DAX"
    tiles, status = prv.id_tiles({2: {"bank_block": 9}}, own, set0)
    assert not [v for v in tiles if pp.symbol_set_of(v) == 2]
    assert status["2"]["status"] == "bank-missing"
    assert status["0"]["status"] == "bank-missing"


# ---------------------------------------------------------------------------
# Render: placement, underlay (0xD), draw order, background, zero draws
# ---------------------------------------------------------------------------

def test_known_tile_is_drawn_at_its_cell(geo, tables):
    banks = opaque_banks()
    bg = flat_background()
    grid = pp.predict_ids(geo, 7, 7, 0, prv.OFFMAP, wd=tables, piece9_start=prv.PIECE9)
    frame = prv.render_view(geo, 7, 7, 0, tables, banks, bg)
    assert frame == expected_frame(grid, banks, bg)
    cells = drawn_cells(grid)
    assert len(cells) > 20, "fixture must draw many cells to mean anything"
    cx, cy = cells[0]
    v = grid[cy][cx]
    block = [frame[cy * 8 + r][cx * 8 + c] for r in range(8) for c in range(8)]
    assert block == banks[v]                       # the tile for that id sits at cell (cx, cy)


def test_colour_0xd_keeps_the_underlay_pixel(geo, tables):
    """Single-write cells: a 0xD pixel shows the background, every other pixel shows the tile."""
    bg = flat_background()
    banks = {v: [prv.KEY if i < 32 else VALS[(v + i) % 15] for i in range(64)] for v in range(1, 256)}
    frame, cells = prv.render_view_detail(geo, 7, 7, 0, tables, banks, bg)
    checked = 0
    for cy in range(prv.CELLS):
        for cx in range(prv.CELLS):
            info = cells[cy][cx]
            if len(info["writes"]) != 1 or not info["writes"][0]["resolved"]:
                continue
            tile = banks[info["writes"][0]["id"]]
            want = [bg[cy][i] if tile[i] == prv.KEY else tile[i] for i in range(64)]
            got = [frame[cy * 8 + r][cx * 8 + c] for r in range(8) for c in range(8)]
            assert got == want
            checked += 1
    assert checked > 10


def test_draw_order_later_write_overwrites_earlier(geo, tables):
    x, y, f, cx, cy, ids, last = find_multi_write(geo, tables, opaque_banks())
    banks = opaque_banks()
    bg = flat_background()
    frame = prv.render_view(geo, x, y, f, tables, banks, bg)
    got = [frame[cy * 8 + r][cx * 8 + c] for r in range(8) for c in range(8)]
    assert got == banks[last]                      # the predictor's last draw shows, the earlier one does not


def test_keyed_last_draw_shows_the_earlier_draw_not_the_background(geo, tables):
    """H3 with a previous draw underneath: the later tile's 0xD pixel shows the earlier tile."""
    x, y, f, cx, cy, ids, last = find_multi_write(geo, tables, opaque_banks())
    banks = opaque_banks()
    bg = flat_background()
    assert ids[-1] == last                          # the renderer's final write is the predictor's last draw
    earlier = ids[-2]                               # the draw immediately before it
    keyed = list(banks[last])
    keyed[0] = prv.KEY                              # only pixel 0 is transparent
    banks[last] = keyed
    frame = prv.render_view(geo, x, y, f, tables, banks, bg)
    got = [frame[cy * 8 + r][cx * 8 + c] for r in range(8) for c in range(8)]
    assert got[0] == banks[earlier][0]              # the earlier draw, not the background
    assert got[1:] == banks[last][1:]


def test_background_rows_fill_cells_with_no_draw_including_a_pattern_row():
    empty = tpp.geo_map({})                         # every edge is slot 0: nothing is drawn
    tables = [[0] * pp.WALLDEF_RECORD for _ in range(3)]
    pattern = [i % 4 for i in range(64)]
    bg = [[VALS[cy % 15]] * 64 for cy in range(prv.CELLS)]
    bg[5] = pattern                                 # one non-flat cell in row 5 (the horizon)
    frame = prv.render_view(empty, 5, 5, 2, tables, opaque_banks(), bg)
    for cy in range(prv.CELLS):
        for cx in range(prv.CELLS):
            got = [frame[cy * 8 + r][cx * 8 + c] for r in range(8) for c in range(8)]
            assert got == bg[cy]


def test_id_zero_and_missing_banks_draw_nothing(geo):
    bg = flat_background()
    zero_tables = [[0] * pp.WALLDEF_RECORD for _ in range(3)]
    frame, cells = prv.render_view_detail(geo, 7, 7, 0, zero_tables, opaque_banks(), bg)
    assert all(not c["writes"] for row in cells for c in row)
    assert frame == expected_frame([[0] * 11 for _ in range(11)], opaque_banks(), bg)
    tables = tpp.wd_tables()
    frame2, cells2 = prv.render_view_detail(geo, 7, 7, 0, tables, {}, bg)   # no bank tile at all
    unresolved = [w for row in cells2 for c in row for w in c["writes"] if not w["resolved"]]
    assert unresolved and all(not c["writes"] or c["last_id"] is None for row in cells2 for c in row)
    assert frame2 == expected_frame([[0] * 11 for _ in range(11)], opaque_banks(), bg)


def test_render_refuses_a_malformed_background(geo, tables):
    with pytest.raises(ValueError):
        prv.render_view(geo, 7, 7, 0, tables, opaque_banks(), [[0] * 64] * 10)
    with pytest.raises(ValueError):
        prv.render_view(geo, 7, 7, 0, tables, opaque_banks(), [[16] * 64] * 11)


def test_trace_matches_predictor_for_both_offmap_modes(geo, tables):
    for mode in pp.OFFMAP_MODES:
        for x, y in ((0, 0), (15, 15), (7, 3)):
            ctx = prv.trace_walk(geo, x, y, 6, mode, tables, prv.PIECE9)
            assert ctx.grid == pp.predict_ids(geo, x, y, 6, mode, wd=tables, piece9_start=prv.PIECE9)


# ---------------------------------------------------------------------------
# Background learning (H4)
# ---------------------------------------------------------------------------

def _pack(px):
    return pvt.pack_cell(tuple(px))


def _half_geo():
    """Walls only on the west half (x < 8); the east half is open, so every row has empty cells."""
    cells = {k: v for k, v in dense_geo_cells().items() if k[0] < 8}
    return tpp.geo_map(cells)


def test_learn_background_recovers_the_rows_it_was_rendered_with(tables):
    geo = _half_geo()
    bg = [[VALS[cy % 15]] * 64 for cy in range(prv.CELLS)]
    bg[5] = [i % 4 for i in range(64)]
    banks = opaque_banks()
    views = []
    seq = 0
    for x in range(0, 16, 3):
        for y in range(0, 16, 3):
            for f in pp.FACINGS:
                frame = prv.render_view(geo, x, y, f, tables, banks, bg)
                views.append({"seq": seq, "x": x, "y": y, "facing": f, "raw": flatten(frame)})
                seq += 1
    learned = prv.learn_background(views, geo, tables)
    assert all(r["candidates"] > 0 for r in learned), "fixture needs predicted-empty cells in every row"
    for r in learned:
        assert r["pixels"] == bg[r["row"]]          # every predicted-empty cell showed the row background
        assert r["share"] == 1.0
    assert learned[5]["flat"] is False and learned[0]["flat"] is True


def test_learn_background_with_no_views_flags_every_row():
    learned = prv.learn_background([], _half_geo(), tpp.wd_tables())
    assert len(learned) == prv.CELLS
    for r in learned:
        assert r["candidates"] == 0 and r["pixels"] == [0] * 64 and "no predicted-empty" in r["note"]


# ---------------------------------------------------------------------------
# Comparison and mismatch classes
# ---------------------------------------------------------------------------

def _cell_pixels(frame, cx, cy):
    return [(cy * 8 + r, cx * 8 + c) for r in range(8) for c in range(8)]


def test_exact_frame_has_no_mismatch(geo, tables):
    banks, bg = opaque_banks(), flat_background()
    frame, cells = prv.render_view_detail(geo, 7, 7, 0, tables, banks, bg)
    cmp = prv.compare_frame(frame, cells, flatten(frame))
    assert cmp["exact"] and cmp["cells_ok"] == 121 and cmp["pixels_ok"] == 88 * 88 and not cmp["mismatch"]


def test_mismatch_classes_predicted_empty_opaque_and_underlay(geo, tables):
    banks, bg = opaque_banks(), flat_background()
    frame, cells = prv.render_view_detail(geo, 7, 7, 0, tables, banks, bg)
    empty = next((cx, cy) for cy in range(11) for cx in range(11) if not cells[cy][cx]["writes"])
    drawn = next((cx, cy) for cy in range(11) for cx in range(11) if cells[cy][cx]["writes"])
    raw = bytearray(flatten(frame))

    def poke(cx, cy, r, c):
        raw[(cy * 8 + r) * 88 + cx * 8 + c] ^= 1

    poke(*empty, 0, 0)
    cmp = prv.compare_frame(frame, cells, bytes(raw))
    assert [m["class"] for m in cmp["mismatch"]] == ["predicted-empty"]
    assert cmp["mismatch"][0]["pixels"] == 1 and cmp["mismatch"][0]["key_pixels"] == 0

    raw = bytearray(flatten(frame))
    poke(*drawn, 3, 3)
    cmp = prv.compare_frame(frame, cells, bytes(raw))
    assert [m["class"] for m in cmp["mismatch"]] == ["drawn-opaque"]
    assert cmp["mismatch"][0]["id"] is not None and cmp["mismatch"][0]["set"] == pp.symbol_set_of(cmp["mismatch"][0]["id"])


def test_mismatch_on_a_key_pixel_is_underlay_dependent(geo, tables):
    banks = {v: [prv.KEY] + opaque_tile(v)[1:] for v in range(1, 256)}    # pixel 0 always keyed
    bg = flat_background()
    frame, cells = prv.render_view_detail(geo, 7, 7, 0, tables, banks, bg)
    cx, cy = next((cx, cy) for cy in range(11) for cx in range(11) if cells[cy][cx]["last_key_mask"])
    raw = bytearray(flatten(frame))
    raw[(cy * 8) * 88 + cx * 8] ^= 1                # the keyed pixel 0 of that cell
    cmp = prv.compare_frame(frame, cells, bytes(raw))
    assert len(cmp["mismatch"]) == 1
    m = cmp["mismatch"][0]
    assert m["class"] == "underlay-dependent" and m["key_pixels"] == 1 and m["opaque_pixels"] == 0


def test_unresolved_only_cell_is_its_own_class(geo, tables):
    frame, cells = prv.render_view_detail(geo, 7, 7, 0, tables, {}, flat_background())
    cx, cy = next((cx, cy) for cy in range(11) for cx in range(11) if cells[cy][cx]["writes"])
    raw = bytearray(flatten(frame))
    raw[(cy * 8) * 88 + cx * 8 + 1] ^= 1
    cmp = prv.compare_frame(frame, cells, bytes(raw))
    assert [m["class"] for m in cmp["mismatch"]] == ["unresolved-only"]


# ---------------------------------------------------------------------------
# PNG output
# ---------------------------------------------------------------------------

def _png_chunks(data):
    assert data[:8] == prv.PNG_SIG
    pos, out = 8, {}
    while pos < len(data):
        n = struct.unpack(">I", data[pos:pos + 4])[0]
        tag = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + n]
        crc = struct.unpack(">I", data[pos + 8 + n:pos + 12 + n])[0]
        assert crc == zlib.crc32(tag + body) & 0xFFFFFFFF
        out.setdefault(tag, b"")
        out[tag] += body
        pos += 12 + n
    return out


def test_side_by_side_png_has_three_panels_and_the_palette(geo, tables):
    frame, _ = prv.render_view_detail(geo, 7, 7, 0, tables, opaque_banks(), flat_background())
    raw = flatten(frame)
    chunks = _png_chunks(prv.side_by_side_png(raw, frame))
    w, h, depth, ctype = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
    assert (w, h, depth, ctype) == (3 * 88 * 2 + 2 * prv.PNG_GAP, 88 * 2, 8, 2)
    pixels = zlib.decompress(chunks[b"IDAT"])
    assert len(pixels) == h * (1 + 3 * w)
    first_row = pixels[1:1 + 3 * w]
    assert first_row[0:3] == bytes(prv.EGA_PALETTE[raw[0]])      # original panel, first pixel
    # panels are 176 px wide with an 8 px gap: the diff panel starts at pixel 2*(176+8) = 368
    diff_px = 2 * (88 * 2 + prv.PNG_GAP)
    assert first_row[diff_px * 3:diff_px * 3 + 3] == bytes(prv.DIFF_MATCH_RGB)   # identical: grey


def test_png_diff_panel_marks_mismatch_red(geo, tables):
    frame, _ = prv.render_view_detail(geo, 7, 7, 0, tables, opaque_banks(), flat_background())
    raw = bytearray(flatten(frame))
    raw[0] ^= 1                                      # pixel (0,0) differs
    chunks = _png_chunks(prv.side_by_side_png(bytes(raw), frame))
    w = 3 * 88 * 2 + 2 * prv.PNG_GAP
    pixels = zlib.decompress(chunks[b"IDAT"])
    row0 = pixels[1:1 + 3 * w]
    diff_px = 2 * (88 * 2 + prv.PNG_GAP)            # first pixel of the diff panel (368)
    assert row0[diff_px * 3:diff_px * 3 + 3] == bytes(prv.DIFF_MISMATCH_RGB)


# ---------------------------------------------------------------------------
# Whole run: determinism, no paths, refusals, PNG files
# ---------------------------------------------------------------------------

def _synthetic_survey(tmp_path: Path):
    """A GEO2 block-20 install from tpp.build_install and two deterministic views."""
    install, geo_bytes, _ = tpp.build_install(tmp_path, dense_geo_cells())
    sha = hashlib.sha256(geo_bytes[2:]).hexdigest()
    views = []
    for seq, (x, y, f) in enumerate(((7, 7, 0), (4, 9, 2), (10, 3, 4), (6, 6, 6)), 1):
        raw = bytes((seq * 31 + i) % 16 for i in range(88 * 88))     # arbitrary: forces mismatches
        views.append((seq, x, y, f, raw))
    explore = tpp.explore_dir(tmp_path / "survey", views, geo_block=GEO_BLOCK, geo_sha=sha)
    return install, explore


def dense_geo_cells():
    return {(x, y): {"N": 1 + (x + 2 * y) % 15, "E": 1 + (3 * x + y) % 15,
                     "S": 1 + (x + 5 * y) % 15, "W": 1 + (2 * x + 3 * y) % 15}
            for x in range(16) for y in range(16)}


WD = {1: 2, 2: 4, 3: 1}


def test_run_is_deterministic_and_writes_no_absolute_paths(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    a = prv.run(explore, install, 2, WD, False)
    b = prv.run(explore, install, 2, WD, False)
    ja = json.dumps(prv._public(a), indent=2, sort_keys=True)
    jb = json.dumps(prv._public(b), indent=2, sort_keys=True)
    assert ja == jb
    assert str(tmp_path) not in ja and str(install) not in ja
    assert a["schema"] == "openua.por-render-view" and a["hypothesis"] is True and a["playable"] is False
    assert a["totals"]["views"] == 4
    assert a["totals"]["mismatch_cells"] > 0                       # arbitrary views do not match
    assert a["inputs"]["banks"]["0"]["status"] == "bank-missing"  # the fixture has no 8X8D1 block 203
    assert sum(a["histogram"].values()) == 4


def test_cli_writes_json_md_and_worst_pngs(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    out_json, out_md = tmp_path / "r.json", tmp_path / "r.md"
    png_dir = tmp_path / "png"
    rc = prv.main([str(explore), "--install", str(install), "--area", "2", "--wd-set1", "2",
                   "--wd-set2", "4", "--wd-set3", "1", "--out-json", str(out_json), "--out-md", str(out_md),
                   "--png-dir", str(png_dir), "--max-png", "2"])
    assert rc == 0
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.por-render-view"
    assert "Worst 10 views" in out_md.read_text(encoding="utf-8")
    pngs = sorted(p.name for p in png_dir.iterdir())
    assert len(pngs) == min(2, len(rep["worst"])) and all(n.endswith(".png") for n in pngs)
    assert _png_chunks((png_dir / pngs[0]).read_bytes())[b"IEND"] == b""


def test_run_is_byte_identical_across_two_cli_invocations(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    args = [str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]
    outs = []
    for name in ("a.json", "b.json"):
        assert prv.main(args + ["--out-json", str(tmp_path / name)]) == 0
        outs.append((tmp_path / name).read_bytes())
    assert outs[0] == outs[1]


def test_refuses_missing_explore_file(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    (explore / "views.jsonl").unlink()
    rc = prv.main([str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"])
    assert rc == 2
    assert "missing file views.jsonl" in capsys.readouterr().err


def test_refuses_missing_explore_directory(tmp_path, capsys):
    install, _ = _synthetic_survey(tmp_path)
    rc = prv.main([str(tmp_path / "nope"), "--install", str(install), "--wd-set1", "2",
                   "--wd-set2", "4", "--wd-set3", "1"])
    assert rc == 2 and "is not a folder" in capsys.readouterr().err


def test_refuses_missing_walldef_file(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    (install / "WALLDEF2.DAX").unlink()
    rc = prv.main([str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"])
    assert rc == 2 and "WALLDEF2.DAX is not in the install folder" in capsys.readouterr().err


def test_refuses_missing_8x8d_bank_file(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    (install / "8X8D2.DAX").unlink()
    rc = prv.main([str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"])
    assert rc == 2 and "8X8D2.DAX is not in the install folder" in capsys.readouterr().err


def test_refuses_geo_sha_mismatch(tmp_path, capsys):
    install, _ = _synthetic_survey(tmp_path)
    views = [(1, 7, 7, 0, bytes(88 * 88))]
    bad = tpp.explore_dir(tmp_path / "bad", views, geo_block=GEO_BLOCK, geo_sha="0" * 64)
    rc = prv.main([str(bad), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"])
    assert rc == 2 and "does not match explore.json" in capsys.readouterr().err


def test_refuses_bad_area_and_output_inside_install(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    base = [str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]
    assert prv.main(base + ["--area", "9"]) == 2
    assert "--area must be 1..8" in capsys.readouterr().err
    assert prv.main(base + ["--out-json", str(install / "x.json")]) == 2
    assert "inside the install folder" in capsys.readouterr().err
    assert prv.main(base + ["--png-dir", str(install / "png")]) == 2


def test_refuses_multi_record_walldef_without_spill(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    two = tpp.make_dax([(7, tpp.wd_raw(lambda i: 0x2E + i % 70) + tpp.wd_raw(lambda i: 0x2E + i % 70))])
    (install / "WALLDEF2.DAX").write_bytes(two)
    rc = prv.main([str(explore), "--install", str(install), "--wd-set1", "7", "--wd-set2", "none",
                   "--wd-set3", "none"])
    err = capsys.readouterr().err
    assert rc == 2 and "one 780-byte record" in err


# ---- background mode: learned (default) or the procedural model (--sky) -------------
# The model is a hypothesis derived from the same captures; these tests pin the wiring
# (mode, sky, refusals, wording), not that the game draws the background that way.

MODEL_SKY = 11


def _fake_learned_rows(table):
    """Rows shaped like learn_background's output, holding the given 11 x 64 table."""
    return [{"row": cy, "packed": None, "pixels": list(px), "count": 1, "candidates": 1, "share": 1.0,
             "distinct": 1, "flat": len(set(px)) == 1, "colours": sorted(set(px)), "note": ""}
            for cy, px in enumerate(table)]


def test_default_background_is_learned_and_the_report_has_no_model_keys(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    default = prv.run(explore, install, 2, WD, False)
    explicit = prv.run(explore, install, 2, WD, False, background="learned")
    assert json.dumps(prv._public(default), sort_keys=True) == json.dumps(prv._public(explicit), sort_keys=True)
    assert "learned" in default["background"] and "mode" not in default["background"]
    assert default["holdout"]["available"] is True and "reason" not in default["holdout"]
    assert not any("MODEL" in n for n in default["notes"])


def test_model_mode_matches_learned_mode_when_the_learned_background_equals_the_model(tmp_path, monkeypatch):
    install, explore = _synthetic_survey(tmp_path)
    table = pbm.model_background(MODEL_SKY)
    monkeypatch.setattr(prv, "learn_background", lambda *a, **k: _fake_learned_rows(table))
    learned = prv.run(explore, install, 2, WD, False, background="learned")
    model = prv.run(explore, install, 2, WD, False, background="model", sky=MODEL_SKY)
    for key in ("views", "totals", "classes", "histogram", "causes", "unresolved_ids", "worst", "_worst_seqs"):
        assert learned[key] == model[key], key
    assert model["totals"]["mismatch_cells"] > 0       # the comparison is not trivially all-exact


def test_model_report_records_the_mode_the_sky_and_the_table(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    rep = prv.run(explore, install, 2, WD, False, background="model", sky=MODEL_SKY)
    bg = rep["background"]
    assert bg["mode"] == "model" and bg["sky"] == MODEL_SKY and bg["hypothesis"] is True
    assert "learned" not in bg
    assert [r["pixels_hex"] for r in bg["rows"]] == ["".join("%x" % p for p in row)
                                                      for row in pbm.model_background(MODEL_SKY)]
    assert rep["holdout"]["available"] is False and "model" in rep["holdout"]["reason"]
    assert rep["notes"][1] == prv.MODEL_NOTE and "not an independent prediction" in prv.MODEL_NOTE


def test_model_mode_without_sky_is_refused(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    with pytest.raises(prv.Refusal, match="needs --sky"):
        prv.run(explore, install, 2, WD, False, background="model")
    base = [str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]
    assert prv.main(base + ["--background", "model"]) == 2
    assert "needs --sky" in capsys.readouterr().err


def test_sky_without_model_mode_is_refused(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    with pytest.raises(prv.Refusal, match="only valid with --background model"):
        prv.run(explore, install, 2, WD, False, background="learned", sky=MODEL_SKY)
    base = [str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]
    assert prv.main(base + ["--sky", "11"]) == 2
    assert "only valid with --background model" in capsys.readouterr().err


@pytest.mark.parametrize("bad", [-1, 16, True, "11"])
def test_sky_out_of_range_or_wrong_type_is_refused(tmp_path, bad):
    install, explore = _synthetic_survey(tmp_path)
    with pytest.raises(prv.Refusal, match="EGA index 0..15"):
        prv.run(explore, install, 2, WD, False, background="model", sky=bad)


def test_unknown_background_mode_is_refused(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    with pytest.raises(prv.Refusal, match="--background must be one of learned, model"):
        prv.run(explore, install, 2, WD, False, background="fable")


def test_cli_model_writes_mode_sky_and_hypothesis_wording(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    out_json, out_md = tmp_path / "m.json", tmp_path / "m.md"
    rc = prv.main([str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4",
                   "--wd-set3", "1", "--background", "model", "--sky", "11",
                   "--out-json", str(out_json), "--out-md", str(out_md)])
    assert rc == 0
    rep = json.loads(out_json.read_text(encoding="utf-8"))
    assert rep["background"]["mode"] == "model" and rep["background"]["sky"] == 11
    md = out_md.read_text(encoding="utf-8")
    assert "Background: MODEL (hypothesis), sky 11." in md
    assert "derived from the same captures it is scored on, not an independent prediction" in md
    assert "## Background model (hypothesis)" in md and "## Learned background (H4)" not in md
    assert "not available (the background is the model" in md
    assert "background MODEL (hypothesis, sky 11), not learned" in capsys.readouterr().out


def test_cli_default_markdown_keeps_the_learned_wording(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    out_md = tmp_path / "d.md"
    assert prv.main([str(explore), "--install", str(install), "--wd-set1", "2", "--wd-set2", "4",
                     "--wd-set3", "1", "--out-md", str(out_md)]) == 0
    md = out_md.read_text(encoding="utf-8")
    assert "## Learned background (H4)" in md and "MODEL" not in md and "Background model" not in md


def test_model_pngs_use_the_model_background(tmp_path, monkeypatch):
    install, explore = _synthetic_survey(tmp_path)
    table = pbm.model_background(MODEL_SKY)
    monkeypatch.setattr(prv, "learn_background", lambda *a, **k: _fake_learned_rows(table))
    rep = prv.run(explore, install, 2, WD, False)
    args = (explore, install, 2, WD, False, rep, None, 2)
    a, b = tmp_path / "learned-png", tmp_path / "model-png"
    prv.write_pngs(*args[:6], a, 2)
    prv.write_pngs(*args[:6], b, 2, background="model", sky=MODEL_SKY)
    names = sorted(p.name for p in a.iterdir())
    assert names and names == sorted(p.name for p in b.iterdir())
    assert all((a / n).read_bytes() == (b / n).read_bytes() for n in names)
