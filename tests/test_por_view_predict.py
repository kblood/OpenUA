"""Tests for tools/por_view_predict.py (CoK wall-walk hypothesis vs PoR views).

Every fixture is synthetic: a GEO block with known slot nibbles, WALLDEF and 8X8D
DAX containers with known bytes, and an explore directory, all written to pytest's
tmp_path. No retail data is read and no process is spawned.

These tests pin the transcription of the walk (direction helpers, off-map reads,
the piece rectangles, painter order, the far side-cap carry, clipping, slot routing),
the relocation and symbol-set routing, the consistency verdicts, the H2 routing
checks, determinism and the named refusals. They do not show that the CoK rules hold
for Pool of Radiance; that is what the tool measures on real data.
"""
import base64
import hashlib
import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import por_view_predict as pp  # noqa: E402
import por_view_tiles as pvt  # noqa: E402

GEO_REF = "GEO2.DAX/20"


# ---- synthetic writers (test-only) -------------------------------------------

def rle_encode(data: bytes) -> bytes:
    """Signed-byte RLE: literal runs (control n-1) and repeat runs (control 256-n)."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        run = 1
        while i + run < n and data[i + run] == data[i] and run < 128:
            run += 1
        if run >= 3:
            out += bytes((256 - run, data[i]))
            i += run
            continue
        j = i
        while j < n and j - i < 128 and not (j + 2 < n and data[j] == data[j + 1] == data[j + 2]):
            j += 1
        out += bytes((j - i - 1,)) + data[i:j]
        i = j
    return bytes(out)


def make_dax(blocks) -> bytes:
    toc = bytearray()
    body = bytearray()
    off = 0
    for bid, raw in blocks:
        comp = rle_encode(raw)
        toc += struct.pack("<BIHH", bid, off, len(raw), len(comp))
        body += comp
        off += len(comp)
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(body)


def geo_raw(cells=None) -> bytes:
    """1026-byte Gen1 GEO block. cells: {(x, y): {'N','E','S','W': slot}}; others 0."""
    p0 = bytearray(256)
    p1 = bytearray(256)
    for (x, y), c in (cells or {}).items():
        i = y * 16 + x
        p0[i] = (c.get("N", 0) << 4) | c.get("E", 0)
        p1[i] = (c.get("S", 0) << 4) | c.get("W", 0)
    return struct.pack("<H", 1024) + bytes(p0) + bytes(p1) + bytes(256) + bytes(256)


def geo_map(cells=None) -> dict:
    """The (x, y) -> {N,E,S,W} map the tool builds from a decoded GEO block."""
    out = {(x, y): {"N": 0, "E": 0, "S": 0, "W": 0} for y in range(16) for x in range(16)}
    for xy, vals in (cells or {}).items():
        out[xy].update(vals)
    return out


def wd_raw(fn) -> bytes:
    """780 raw WALLDEF bytes: fn(i) for i in 0..779."""
    return bytes(fn(i) & 0xFF for i in range(pp.WALLDEF_RECORD))


def wd_tables(seed_shift=(0, 97, 194)):
    """Three relocated wallset tables with distinct, nonzero values."""
    return [[((i + s) % 250) + 1 for i in range(pp.WALLDEF_RECORD)] for s in seed_shift]


def tile_block(tiles) -> bytes:
    """8X8D block: 17-byte standard frame (h 8, width/8 1, x 0, y 0, count, 8 pad) + tiles."""
    hdr = struct.pack("<HHHH", 8, 1, 0, 0) + bytes([len(tiles)]) + bytes(8)
    return hdr + b"".join(tiles)


def view_from_packed(grid) -> bytes:
    """88x88 EGA index bytes from an 11x11 grid of 32-byte packed cells."""
    raw = bytearray(88 * 88)
    for cy in range(11):
        for cx in range(11):
            p = grid[cy][cx]
            for y in range(8):
                for x in range(8):
                    b = p[y * 4 + x // 2]
                    raw[(cy * 8 + y) * 88 + cx * 8 + x] = (b >> 4) if x % 2 == 0 else (b & 15)
    return bytes(raw)


def explore_dir(path: Path, views, geo_block=GEO_REF, geo_sha=None, sha_override=None) -> Path:
    """views: list of (seq, x, y, facing, raw88x88). Writes views.jsonl and explore.json."""
    path.mkdir(parents=True, exist_ok=True)
    lines = []
    for seq, x, y, f, raw in views:
        sha = hashlib.sha256(raw).hexdigest()
        if sha_override is not None and seq == sha_override[0]:
            sha = sha_override[1]
        lines.append(json.dumps({"seq": seq, "x": x, "y": y, "facing": f, "geo_block": geo_block,
                                 "view_b64": base64.b64encode(zlib.compress(raw)).decode("ascii"),
                                 "view_sha256": sha}, sort_keys=True))
    (path / "views.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    exp = {"status": "ok",
           "measured_deltas": [{"facing": 0, "dx": 0, "dy": -1}, {"facing": 2, "dx": 1, "dy": 0},
                               {"facing": 4, "dx": 0, "dy": 1}, {"facing": 6, "dx": -1, "dy": 0}],
           "edges": [], "locked_doors": [],
           "area": {"block": geo_block, "block_sha256": geo_sha}}
    (path / "explore.json").write_text(json.dumps(exp, sort_keys=True), encoding="utf-8")
    return path


def cell_of(v: int) -> bytes:
    return bytes(v & 0xFF for _ in range(32))


# ---------------------------------------------------------------------------
# Direction helpers and off-map reads
# ---------------------------------------------------------------------------

def test_direction_helpers_and_deltas():
    assert (pp.left_of(0), pp.right_of(0), pp.behind_of(0)) == (6, 2, 4)
    assert (pp.left_of(2), pp.right_of(2), pp.behind_of(2)) == (0, 4, 6)
    assert (pp.left_of(4), pp.right_of(4), pp.behind_of(4)) == (2, 6, 0)
    assert (pp.left_of(6), pp.right_of(6), pp.behind_of(6)) == (4, 0, 2)
    # N=(0,-1) E=(+1,0) S=(0,+1) W=(-1,0), indexed by the compass direction
    assert (pp.XD[0], pp.YD[0]) == (0, -1)
    assert (pp.XD[2], pp.YD[2]) == (1, 0)
    assert (pp.XD[4], pp.YD[4]) == (0, 1)
    assert (pp.XD[6], pp.YD[6]) == (-1, 0)


def test_piece_table_matches_the_note():
    # run lengths partition the 156-column pool and start where idxOffset says
    runs = [r * c for r, c in zip(pp.ROW_COUNT, pp.COL_COUNT)]
    assert runs[:9] == [2, 4, 4, 12, 16, 16, 56, 22, 22]
    assert runs[9] == 2 and sum(runs) == 156
    cum = [0]
    for r in runs[:-1]:
        cum.append(cum[-1] + r)
    assert list(pp.IDX_OFFSET) == cum


def test_wall_type_wrap_and_open_offmap():
    geo = geo_map({(15, 3): {"W": 7}, (0, 3): {"E": 5}})
    # west of x=0 -> x=15 under wrap; open returns 0 off-map
    assert pp.get_map_wall_type(geo, 6, 3, -1, "wrap") == 7
    assert pp.get_map_wall_type(geo, 6, 3, -1, "open") == 0
    # east of x=15 -> x=0 under wrap
    assert pp.get_map_wall_type(geo, 2, 3, 16, "wrap") == 5
    assert pp.get_map_wall_type(geo, 2, 3, 16, "open") == 0
    # in-map reads are the same in both modes
    assert pp.get_map_wall_type(geo, 2, 3, 0, "open") == 5
    # the note's clamp is literal: -2 -> 15 (not 14)
    assert pp.get_map_wall_type(geo, 6, 3, -2, "wrap") == 7
    assert not pp.is_valid(16, 0) and pp.is_valid(15, 15)


def test_wall_type_refuses_bad_arguments():
    geo = geo_map()
    with pytest.raises(ValueError):
        pp.get_map_wall_type(geo, 1, 0, 0, "wrap")
    with pytest.raises(ValueError):
        pp.get_map_wall_type(geo, 0, 0, 0, "clamp")


# ---------------------------------------------------------------------------
# Piece drawing, slot routing, relocation
# ---------------------------------------------------------------------------

def test_slot_selects_wallset_and_slice():
    wd = wd_tables()
    # piece 0 (far front): rows 4..5, col 5, idx 0 and 1
    for slot, w, s in ((7, 1, 1), (11, 2, 0), (15, 2, 4), (1, 0, 0), (5, 0, 4), (6, 1, 0)):
        grid = [[0] * 11 for _ in range(11)]
        pp.draw_3d_8x8_titles(grid, wd, 0, slot, 4, 5)
        assert grid[4][5] == wd[w][s * 156 + 0], slot
        assert grid[5][5] == wd[w][s * 156 + 1], slot


def test_slot_zero_draws_nothing():
    grid = [[0] * 11 for _ in range(11)]
    pp.draw_3d_8x8_titles(grid, wd_tables(), 6, 0, 1, 2)
    assert all(v == 0 for row in grid for v in row)


def test_relocation_only_moves_ids_at_or_above_0x2d():
    raw = bytes([0x00, 0x01, 0x2C, 0x2D, 0x2E, 0xFF])
    t1, w1 = pp.relocate(raw, 1)
    assert t1 == list(raw) and w1 == 0
    t2, w2 = pp.relocate(raw, 2)          # +0x46
    assert t2 == [0x00, 0x01, 0x2C, 0x73, 0x74, 0x45] and w2 == 1
    t3, w3 = pp.relocate(raw, 3)          # +0x8C
    assert t3 == [0x00, 0x01, 0x2C, 0xB9, 0xBA, 0x8B] and w3 == 1


def test_symbol_set_routing_ranges():
    assert pp.symbol_set_of(0x01) == 0 and pp.symbol_set_of(0x2D) == 0
    assert pp.symbol_set_of(0x2E) == 1 and pp.symbol_set_of(0x73) == 1
    assert pp.symbol_set_of(0x74) == 2 and pp.symbol_set_of(0xB9) == 2
    assert pp.symbol_set_of(0xBA) == 3 and pp.symbol_set_of(0xFF) == 3
    assert pp.SYMBOL_SET_FIX[1] + 0x45 == 0x73 and pp.SYMBOL_SET_FIX[3] + 0x45 == 0xFF


def test_doc_worked_example_section7():
    """Party (8,8) facing N, one north wall of slot 1 on (8,7): a 4x3 mid front."""
    wd = wd_tables()
    grid = pp.predict_ids(geo_map({(8, 7): {"N": 1}}), 8, 8, 0, "wrap", wd=wd)
    for r in range(11):
        for c in range(11):
            inside = 3 <= r <= 6 and 4 <= c <= 6
            if inside:
                assert grid[r][c] == wd[0][10 + (r - 3) * 3 + (c - 4)], (r, c)
            else:
                assert grid[r][c] == 0, (r, c)


def test_painter_order_mid_over_far_and_near_over_mid():
    wd = wd_tables()
    # far (8,6) and mid (8,7) north walls: the mid rect (rows 3..6, cols 4..6) overwrites
    # the far front (rows 4..5, col 5) on the cells they share
    grid = pp.predict_ids(geo_map({(8, 6): {"N": 1}, (8, 7): {"N": 1}}), 8, 8, 0, "wrap", wd=wd)
    assert grid[4][5] == wd[0][10 + 1 * 3 + 1]
    assert grid[5][5] == wd[0][10 + 2 * 3 + 1]
    # add a near front (8,8) with slot 2: it covers the whole mid rect and overwrites it
    grid = pp.predict_ids(geo_map({(8, 6): {"N": 1}, (8, 7): {"N": 1}, (8, 8): {"N": 2}}),
                          8, 8, 0, "wrap", wd=wd)
    assert grid[4][5] == wd[0][156 + 54 + (4 - 1) * 7 + (5 - 2)]
    assert grid[3][4] == wd[0][156 + 54 + (3 - 1) * 7 + (4 - 2)]
    assert grid[1][2] == wd[0][156 + 54]


def test_far_side_cap_fires_on_run_continue():
    wd = wd_tables()
    # (8,6) front slot 1 and (7,6) front slot 2: the cap (piece 9, slot 1) sits between
    # them at Column_J + Col + 1 = 4, rows 4..5, with idx 154 and 155
    grid = pp.predict_ids(geo_map({(8, 6): {"N": 1}, (7, 6): {"N": 2}}), 8, 8, 0, "wrap", wd=wd)
    assert grid[4][4] == wd[0][154]
    assert grid[5][4] == wd[0][155]
    # the second front (piece 0, slot 2, Col -2) sits at col 3
    assert grid[4][3] == wd[0][156 + 0]
    assert grid[5][3] == wd[0][156 + 1]


def test_far_side_cap_absent_when_side_wall_is_open():
    wd = wd_tables()
    # (8,6) front only: the run ends at (7,6) with no front and the look-behind side
    # (W edge of (8,6)) open, so no cap is drawn at col 4
    grid = pp.predict_ids(geo_map({(8, 6): {"N": 1}}), 8, 8, 0, "wrap", wd=wd)
    assert grid[4][4] == 0 and grid[5][4] == 0


def test_clipping_at_left_edge():
    wd = wd_tables()
    # (7,8) front slot 1: the near front starts at col -5, so only cols 0 and 1 show
    grid = pp.predict_ids(geo_map({(7, 8): {"N": 1}}), 8, 8, 0, "wrap", wd=wd)
    assert grid[1][0] == wd[0][54 + 5]
    assert grid[1][1] == wd[0][54 + 6]
    assert all(v == 0 for v in grid[0])
    assert all(grid[r][c] == 0 for r in range(11) for c in range(2, 11))


def test_fully_clipped_piece_draws_nothing():
    wd = wd_tables()
    # (9,8) east wall: the near right piece sits at col 9 + 7 = 16, entirely off the grid
    grid = pp.predict_ids(geo_map({(9, 8): {"E": 1}}), 8, 8, 0, "wrap", wd=wd)
    assert all(v == 0 for row in grid for v in row)


def test_offmap_mode_changes_prediction_for_edge_party():
    wd = wd_tables()
    # party at the west edge facing W: the wrap mode reads the east edge of x=15
    cells = {(15, 8): {"W": 3}}
    g_wrap = pp.predict_ids(geo_map(cells), 0, 8, 6, "wrap", wd=wd)
    g_open = pp.predict_ids(geo_map(cells), 0, 8, 6, "open", wd=wd)
    assert g_wrap != g_open
    assert any(v for row in g_wrap for v in row)
    assert all(v == 0 for row in g_open for v in row)


def test_predict_refuses_bad_options():
    wd = wd_tables()
    with pytest.raises(ValueError):
        pp.predict_ids(geo_map(), 8, 8, 1, "wrap", wd=wd)
    with pytest.raises(ValueError):
        pp.predict_ids(geo_map(), 8, 8, 0, "wrap", wd=wd, piece9_start=5)


def test_piece9_start_switch_changes_only_the_cap():
    wd = wd_tables()
    cells = {(8, 6): {"N": 1}, (7, 6): {"N": 2}}
    g154 = pp.predict_ids(geo_map(cells), 8, 8, 0, "wrap", wd=wd, piece9_start=154)
    g1 = pp.predict_ids(geo_map(cells), 8, 8, 0, "wrap", wd=wd, piece9_start=1)
    assert g154[4][4] == wd[0][154] and g1[4][4] == wd[0][1]


# ---------------------------------------------------------------------------
# Cell ids, verdicts and the tally
# ---------------------------------------------------------------------------

def test_verdict_function_mostly_inconsistent():
    assert pp.verdict_of(Counter({"c1": 5}))["verdict"] == "function"
    m = pp.verdict_of(Counter({"c1": 9, "c2": 1}))
    assert m["verdict"] == "mostly" and m["top_share"] == 0.9
    i = pp.verdict_of(Counter({"c1": 5, "c2": 5}))
    assert i["verdict"] == "inconsistent" and i["top_observed"] == "c1"


def test_tally_counts_explained_and_mispredictions():
    A, B, NU = bytes(cell_of(0x11)), bytes(cell_of(0x22)), bytes([0x12] + [0x11] * 31)
    packed = [[A] * 11 for _ in range(11)]
    packed[0][2] = B
    packed[5][5] = NU                      # non-uniform, will be predicted background
    views = [{"seq": 1, "packed": packed}]
    cid_of, bytes_of = pp.assign_cell_ids(views)
    assert cid_of[A] == "c1" and cid_of[B] == "c2" and cid_of[NU] == "c3"
    pred = [[0] * 11 for _ in range(11)]
    pred[0][0] = 5
    pred[0][1] = 5
    pred[0][2] = 6
    t = pp.tally_mode({1: pred}, views, cid_of, bytes_of)
    s = t["summary"]
    assert s["predicted_drawn_cells"] == 3
    assert s["explained_cells"] == 3 and s["explained_fraction"] == 1.0
    assert s["verdicts"] == {"function": 2, "mostly": 0, "inconsistent": 0}
    assert s["mispredicted_nonuniform_background"] == 1
    assert t["mispredictions_first"] == [[1, 5, 5]]
    assert t["background_observed"] == {"c1": 117, "c3": 1}


def test_h2_routing_match_mismatch_and_unresolved():
    bank1 = [cell_of(i + 1) for i in range(70)]
    bytes_of = {"c1": bank1[5], "c2": bank1[6], "c3": bank1[0], "c4": cell_of(0xEE)}
    banks = {1: ("ok", bank1), 2: ("bank-missing", None), 3: ("ok", [cell_of(9)])}
    consistent = [
        {"id": 0x2E + 5, "set": 1, "occurrences": 3, "top_observed": "c1"},   # index 5 -> match
        {"id": 0x2E + 7, "set": 1, "occurrences": 2, "top_observed": "c2"},   # index 7 != c2 -> mismatch
        {"id": 0x74 + 1, "set": 2, "occurrences": 4, "top_observed": "c3"},   # bank missing
    ]
    search = {bank1[0]: [("8X8D2.DAX", 3, 0)]}
    consistent += [
        {"id": 1, "set": 0, "occurrences": 1, "top_observed": "c3"},          # index 0 == id-1 -> hit
        {"id": 2, "set": 0, "occurrences": 1, "top_observed": "c3"},          # expects index 1 -> no
    ]
    h = pp.run_h2(consistent, bytes_of, banks, search)
    assert h["sets"]["1"]["matches"] == 1 and h["sets"]["1"]["mismatches"] == 1
    assert h["sets"]["1"]["hit_rate"] == 0.5
    assert h["sets"]["1"]["occurrence_weighted_hit_rate"] == round(3 / 5, 4)
    assert h["sets"]["2"]["unresolved"] == {"bank-missing": 1}
    assert h["sets"]["0"]["hypothesis_hits"] == 1 and h["sets"]["0"]["ids_with_candidates"] == 2


def test_h2_set1_index_mismatch_is_reported():
    bank1 = [cell_of(i + 1) for i in range(70)]
    bytes_of = {"c1": bank1[5]}
    rows = pp.run_h2([{"id": 0x2E + 5, "set": 1, "occurrences": 1, "top_observed": "c1"}], bytes_of,
                     {1: ("ok", bank1), 2: ("ok", bank1), 3: ("ok", bank1)}, {})
    assert rows["sets"]["1"]["matches"] == 1
    off = pp.run_h2([{"id": 0x2E + 5, "set": 1, "occurrences": 1, "top_observed": "c1"}],
                    {"c1": bank1[4]}, {1: ("ok", bank1), 2: ("bank-missing", None), 3: ("bank-missing", None)}, {})
    assert off["sets"]["1"]["mismatches"] == 1


# ---------------------------------------------------------------------------
# End-to-end on a synthetic install and explore directory
# ---------------------------------------------------------------------------

WD_BLOCKS = {1: 2, 2: 4, 3: 1}


def build_install(root: Path, geo_cells, wd_raws=None):
    """GEO2.DAX (block 20), WALLDEF2.DAX (blocks 2,4,1), 8X8D2.DAX (same ids, 70 tiles),
    8X8D1.DAX (block 9, 2 tiles). The set-s WALLDEF raw values are chosen so that they
    land inside set s's range after relocation (0x2E..0x73 before the offset)."""
    install = root / "install"
    install.mkdir(parents=True, exist_ok=True)
    geo = geo_raw(geo_cells)
    (install / "GEO2.DAX").write_bytes(make_dax([(20, geo)]))
    if wd_raws is None:
        wd_raws = {1: wd_raw(lambda i: 0x2E + (i % 70)),
                   2: wd_raw(lambda i: 0x2E + ((i * 3) % 70)),
                   3: wd_raw(lambda i: 0x2E + ((i * 5) % 70))}
    (install / "WALLDEF2.DAX").write_bytes(make_dax([(WD_BLOCKS[1], wd_raws[1]),
                                                     (WD_BLOCKS[2], wd_raws[2]),
                                                     (WD_BLOCKS[3], wd_raws[3])]))
    # 70 distinct 32-byte packed tiles per bank (a block of 8X8D tiles, one per index)
    banks = [tile_block([bytes(((t + b) * 13 + k) & 0xFF for k in range(32)) for t in range(70)])
             for b in range(3)]
    (install / "8X8D2.DAX").write_bytes(make_dax([(WD_BLOCKS[1], banks[0]), (WD_BLOCKS[2], banks[1]),
                                                  (WD_BLOCKS[3], banks[2])]))
    (install / "8X8D1.DAX").write_bytes(make_dax([(9, tile_block([bytes(32), bytes([1] * 32)]))]))
    return install, geo, wd_raws


def _bank_list(raw_block: bytes):
    count = raw_block[8]
    return [raw_block[17 + t * 32: 17 + (t + 1) * 32] for t in range(count)]


def test_end_to_end_wrap_prediction_matches_its_own_observations(tmp_path):
    cells = {}
    for x in range(16):
        for y in range(16):
            cells[(x, y)] = {"N": (x * 5 + y * 3) % 16, "E": (x * 7 + y) % 16,
                             "S": (x * 3 + y * 7 + 2) % 16, "W": (x + y * 5 + 9) % 16}
    install, geo, wd_raws = build_install(tmp_path, cells)
    wd = [pp.relocate(wd_raws[s], s)[0] for s in (1, 2, 3)]
    banks = {s: _bank_list(decoded_bank_block(install, WD_BLOCKS[s])) for s in (1, 2, 3)}

    def tile_for(v):
        """The 8x8 cell the observed view should show for predicted id v (test-side routing)."""
        s = pp.symbol_set_of(v)
        return banks[s][v - pp.SYMBOL_SET_FIX[s]]

    geo_full = geo_map(cells)
    positions = [(3, 3, 0), (3, 3, 2), (4, 5, 4), (7, 2, 6), (8, 8, 0), (9, 9, 2), (6, 6, 4), (10, 7, 6)]
    views = []
    for seq, (x, y, f) in enumerate(positions, 1):
        grid = pp.predict_ids(geo_full, x, y, f, "wrap", wd=wd)
        packed = [[(cell_of(0) if grid[cy][cx] == 0 else tile_for(grid[cy][cx]))
                   for cx in range(11)] for cy in range(11)]
        views.append((seq, x, y, f, view_from_packed(packed)))
    ex = explore_dir(tmp_path / "explore", views, geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    rep = pp.run(ex, install, 2, WD_BLOCKS, "wrap")
    w = rep["modes"]["wrap"]["summary"]
    assert w["explained_fraction"] == 1.0
    assert w["mispredicted_nonuniform_background"] == 0
    assert w["predicted_drawn_cells"] > 0
    h = rep["h2"]["wrap"]["sets"]
    for s in ("1", "2", "3"):
        assert h[s]["bank_status"] == "ok"
        assert h[s]["mismatches"] == 0 and h[s]["matches"] > 0, s
    assert rep["schema"] == pp.SCHEMA and rep["hypothesis"] is True
    assert rep["playable"] is False and rep["binds_wall_slot"] is False
    o = rep["modes"]["open"]["summary"]
    assert o["explained_fraction"] is None or 0.0 <= o["explained_fraction"] <= 1.0
    assert rep["mode_comparison"]["more_explained"] in ("wrap", "open", "tie")
    assert rep["mode_comparison"]["explained_exact"]["wrap"] == 1.0


def decoded_bank_block(install: Path, block: int) -> bytes:
    """Decoded 8X8D2.DAX block (the test's own reading, for expected bank tiles)."""
    data = (install / "8X8D2.DAX").read_bytes()
    entries, base = pp.pm.parse_dax(data)
    e = [x for x in entries if x.block_id == block][0]
    return pp.pm.rle_decode(data[base + e.data_offset: base + e.data_offset + e.comp_size], e.raw_size)


def test_run_is_deterministic_and_writes_no_paths(tmp_path):
    cells = {(8, 7): {"N": 4}, (8, 6): {"N": 1}, (7, 8): {"N": 9}}
    install, geo, _ = build_install(tmp_path, cells)
    ex = explore_dir(tmp_path / "explore", [(1, 8, 8, 0, bytes(88 * 88)), (2, 8, 8, 2, bytes(88 * 88))],
                     geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    out1 = (tmp_path / "a.json", tmp_path / "a.md")
    out2 = (tmp_path / "b.json", tmp_path / "b.md")
    assert pp.main([str(ex), "--install", str(install), "--out-json", str(out1[0]),
                    "--out-md", str(out1[1])]) == 0
    assert pp.main([str(ex), "--install", str(install), "--out-json", str(out2[0]),
                    "--out-md", str(out2[1])]) == 0
    assert out1[0].read_bytes() == out2[0].read_bytes()
    assert out1[1].read_bytes() == out2[1].read_bytes()
    text = out1[0].read_text(encoding="utf-8") + out1[1].read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    md = out1[1].read_text(encoding="utf-8")
    assert "Hypothesis test, observation-only. A match on this one area does not prove the rule for other areas." in md
    rep = json.loads(out1[0].read_text(encoding="utf-8"))
    assert rep["status"] == "hypothesis-test-observation-only"
    assert set(rep["modes"]) == {"wrap", "open"} and set(rep["h2"]) == {"wrap", "open"}


def test_refusals_exit_2(tmp_path):
    cells = {(8, 7): {"N": 4}}
    install, geo, _ = build_install(tmp_path, cells)
    good = explore_dir(tmp_path / "good", [(1, 8, 8, 0, bytes(88 * 88))],
                       geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    base = [str(good), "--install", str(install)]

    # missing views.jsonl
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "explore.json").write_text((good / "explore.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert pp.main([str(empty), "--install", str(install)]) == 2
    # bad area and bad block ids
    assert pp.main(base + ["--area", "0"]) == 2
    assert pp.main(base + ["--wd-set2", "300"]) == 2
    # mixed GEO blocks
    mixed = explore_dir(tmp_path / "mixed", [(1, 8, 8, 0, bytes(88 * 88)), (2, 8, 8, 2, bytes(88 * 88))],
                        geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    lines = (mixed / "views.jsonl").read_text(encoding="utf-8").splitlines()
    rec = json.loads(lines[1])
    rec["geo_block"] = "GEO2.DAX/21"
    (mixed / "views.jsonl").write_text(lines[0] + "\n" + json.dumps(rec) + "\n", encoding="utf-8")
    assert pp.main([str(mixed), "--install", str(install)]) == 2
    # view sha mismatch
    shabad = explore_dir(tmp_path / "sha", [(1, 8, 8, 0, bytes(88 * 88))],
                         geo_sha=hashlib.sha256(geo[2:]).hexdigest(), sha_override=(1, "0" * 64))
    assert pp.main([str(shabad), "--install", str(install)]) == 2
    # WALLDEF block that is not one 780-byte record
    bad_install, _, _ = build_install(tmp_path / "bad", cells,
                                      wd_raws={1: bytes(779), 2: bytes(780), 3: bytes(780)})
    assert pp.main([str(good), "--install", str(bad_install)]) == 2
    # outputs inside the install folder
    assert pp.main(base + ["--out-json", str(install / "x.json")]) == 2
    # a missing 8X8D archive is a named refusal too
    (install / "8X8D2.DAX").rename(install / "8X8D2.DAX.bak")
    try:
        assert pp.main(base) == 2
    finally:
        (install / "8X8D2.DAX.bak").rename(install / "8X8D2.DAX")


# ---------------------------------------------------------------------------
# --wd-spill (HYPOTHESIS, CoK note section 3.2): a k-record WALLDEF block fills k sets
# ---------------------------------------------------------------------------

def bank_tiles(bank_id: int):
    """70 distinct 32-byte tiles for one 8X8D block id (the test's own reading)."""
    return [bytes(((t + bank_id) * 13 + k) & 0xFF for k in range(32)) for t in range(70)]


def spill_ids(block_id: int, k: int):
    """The 8X8D ids a block pairs with: one for k == 1, B*10+1 .. B*10+k for k > 1."""
    return [block_id] if k == 1 else [block_id * 10 + i + 1 for i in range(k)]


def build_spill_install(root: Path, geo_cells, wd_blocks):
    """GEO2.DAX (block 20), WALLDEF2.DAX from [(block_id, raw_bytes)], one 70-tile bank per
    8X8D id that a block pairs with, and 8X8D1.DAX (block 9) for the search side."""
    install = root / "install"
    install.mkdir(parents=True, exist_ok=True)
    geo = geo_raw(geo_cells)
    (install / "GEO2.DAX").write_bytes(make_dax([(20, geo)]))
    (install / "WALLDEF2.DAX").write_bytes(make_dax(wd_blocks))
    bank_ids = []
    for bid, raw in wd_blocks:
        for b in spill_ids(bid, len(raw) // pp.WALLDEF_RECORD):
            if b not in bank_ids:
                bank_ids.append(b)
    banks = [(b, tile_block(bank_tiles(b))) for b in bank_ids]
    (install / "8X8D2.DAX").write_bytes(make_dax(banks))
    (install / "8X8D1.DAX").write_bytes(make_dax([(9, tile_block([bytes(32), bytes([1] * 32)]))]))
    return install, geo


def spill_cells():
    cells = {}
    for x in range(16):
        for y in range(16):
            cells[(x, y)] = {"N": (x * 5 + y * 3) % 16, "E": (x * 7 + y) % 16,
                             "S": (x * 3 + y * 7 + 2) % 16, "W": (x + y * 5 + 9) % 16}
    return cells


# block 24: record 0 holds set-1 ids (0x2E..0x73), record 1 set-2 ids (0x74..0xB9) before any
# offset; block 1 holds set-3 ids after the set-3 offset (0x2E..0x73 + 0x8C = 0xBA..0xFF).
REC0 = bytes(0x2E + (i % 70) for i in range(780))
REC1 = bytes(0x74 + (i % 70) for i in range(780))
BLK1 = bytes(0x2E + (i % 70) for i in range(780))


def test_multi_record_refused_when_spill_is_off(tmp_path, capsys):
    install, geo = build_spill_install(tmp_path, spill_cells(), [(24, REC0 + REC1), (1, BLK1)])
    ex = explore_dir(tmp_path / "ex", [(1, 8, 8, 0, bytes(88 * 88))],
                     geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    with pytest.raises(pp.Refusal, match="multi-record blocks are not handled"):
        pp.run(ex, install, 2, {1: 24, 2: None, 3: 1}, "wrap")
    assert pp.main([str(ex), "--install", str(install), "--area", "2", "--wd-set1", "24",
                    "--wd-set2", "none", "--wd-set3", "1"]) == 2
    err = capsys.readouterr().err
    assert "WALLDEF2.DAX block 24 is 1560 bytes" in err and "multi-record blocks are not handled" in err


def test_spill_fills_two_sets_with_the_doc_offsets_and_banks(tmp_path):
    install, _ = build_spill_install(tmp_path, spill_cells(), [(24, REC0 + REC1), (1, BLK1)])
    tables, filled, calls = pp.plan_wallsets(install, 2, {1: 24, 2: None, 3: 1}, True)
    # set 1 <- record 0 of 24, set 2 <- record 1 of 24 (both relocated by the CALL's set-1 offset, 0)
    assert tables[0] == list(REC0)
    assert tables[1] == list(REC1)          # per-slot offset (+0x46) would have given 0xBA.. instead
    # set 3 <- block 1 relocated by its own set-3 offset
    assert tables[2] == [(b + 0x8C) & 0xFF for b in BLK1]
    assert filled[1]["block"] == 24 and filled[1]["record"] == 0 and filled[1]["source"] == "call"
    assert filled[1]["bank_block"] == 241
    assert filled[2]["block"] == 24 and filled[2]["record"] == 1 and filled[2]["source"] == "spill"
    assert filled[2]["bank_block"] == 242 and filled[2]["call_set"] == 1
    assert filled[3]["block"] == 1 and filled[3]["bank_block"] == 1
    assert [c["block"] for c in calls] == [24, 1]
    assert [w["dest_set"] for w in calls[0]["writes"]] == [1, 2]


def test_spill_ids_route_through_the_spilled_set_and_its_bank(tmp_path):
    cells = spill_cells()
    install, geo = build_spill_install(tmp_path, cells, [(24, REC0 + REC1), (1, BLK1)])
    _, filled, _ = pp.plan_wallsets(install, 2, {1: 24, 2: None, 3: 1}, True)
    tables = [pp.relocate(REC0, 1)[0], pp.relocate(REC1, 1)[0], pp.relocate(BLK1, 3)[0]]
    banks = {1: bank_tiles(241), 2: bank_tiles(242), 3: bank_tiles(1)}

    geo_full = geo_map(cells)
    positions = [(3, 3, 0), (3, 3, 2), (4, 5, 4), (7, 2, 6), (8, 8, 0), (9, 9, 2), (6, 6, 4), (10, 7, 6)]
    views = []
    for seq, (x, y, f) in enumerate(positions, 1):
        grid = pp.predict_ids(geo_full, x, y, f, "wrap", wd=tables)
        packed = []
        for cy in range(11):
            row = []
            for cx in range(11):
                v = grid[cy][cx]
                if v == 0:
                    row.append(cell_of(0))
                else:
                    s = pp.symbol_set_of(v)
                    row.append(banks[s][v - pp.SYMBOL_SET_FIX[s]])
            packed.append(row)
        views.append((seq, x, y, f, view_from_packed(packed)))
    ex = explore_dir(tmp_path / "explore", views, geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    rep = pp.run(ex, install, 2, {1: 24, 2: None, 3: 1}, "wrap", wd_spill=True)
    w = rep["modes"]["wrap"]["summary"]
    assert w["explained_fraction"] == 1.0 and w["mispredicted_nonuniform_background"] == 0
    assert any(pp.symbol_set_of(r["id"]) == 2 for r in rep["modes"]["wrap"]["ids"]), "no set-2 id predicted"
    h = rep["h2"]["wrap"]["sets"]
    for s in ("1", "2", "3"):
        assert h[s]["bank_status"] == "ok" and h[s]["mismatches"] == 0, s
    # a set-2 id must have been checked against bank 242 (the spilled record's pair), not 241
    assert h["2"]["matches"] > 0
    assert rep["inputs"]["wallset_blocks"]["2"]["source"] == "spill"
    assert rep["inputs"]["bank_blocks"]["2"]["block"] == 242
    assert rep["inputs"]["wd_spill"] is True


def test_double_load_of_block_24_overwrites_set_2_with_record_0(tmp_path):
    install, _ = build_spill_install(tmp_path, spill_cells(), [(24, REC0 + REC1), (1, BLK1)])
    tables, filled, calls = pp.plan_wallsets(install, 2, {1: 24, 2: 24, 3: 1}, True)
    # call 2 (block 24 as set 2): record 0 -> set 2 relocated by offset 0x46; record 1 -> set 3,
    # then call 3 (block 1 as set 3) overwrites set 3
    assert tables[1] == [(b + 0x46) & 0xFF for b in REC0]
    assert filled[2]["call_set"] == 2 and filled[2]["record"] == 0 and filled[2]["bank_block"] == 241
    assert filled[3]["block"] == 1
    overwritten = [w for w in calls[1]["writes"] if w["dest_set"] == 3]
    assert overwritten and overwritten[0]["record"] == 1 and overwritten[0]["bank_block"] == 242


def test_wrong_record_counts_are_refused_with_spill_on(tmp_path):
    cells = spill_cells()
    three = REC0 + REC1 + REC0                       # 3 records
    odd = REC0 + bytes(100)                          # not a whole number of records
    cases = [
        ([(24, REC0 + REC1), (1, BLK1)], {1: 1, 2: 24, 3: None}),   # 2 records as set 2 -> sets 2,3: ok
        ([(24, REC0 + REC1), (1, BLK1)], {1: 1, 2: None, 3: 24}),   # 2 records as set 3 -> set 4: refused
        ([(24, three), (1, BLK1)], {1: 1, 2: 24, 3: None}),         # 3 records as set 2 -> set 4: refused
        ([(24, odd), (1, BLK1)], {1: 24, 2: None, 3: 1}),           # 1 record + 100 bytes: refused
    ]
    expect_ok = [True, False, False, False]
    for i, ((wd_blocks, sets), ok) in enumerate(zip(cases, expect_ok)):
        install, geo = build_spill_install(tmp_path / f"c{i}", cells, wd_blocks)
        ex = explore_dir(tmp_path / f"e{i}", [(1, 8, 8, 0, bytes(88 * 88))],
                         geo_sha=hashlib.sha256(geo[2:]).hexdigest())
        if ok:
            pp.run(ex, install, 2, sets, "wrap", wd_spill=True)
        else:
            with pytest.raises(pp.Refusal):
                pp.run(ex, install, 2, sets, "wrap", wd_spill=True)


def test_refusal_text_names_the_spill_overflow(tmp_path):
    install, _ = build_spill_install(tmp_path, spill_cells(),
                                     [(24, REC0 + REC1), (5, REC0 + REC1 + REC0), (7, REC0 + bytes(100))])
    with pytest.raises(pp.Refusal, match="would fill sets 3..4, past set 3"):
        pp.load_walldef_records(install, 2, 24, 3, True)
    with pytest.raises(pp.Refusal, match="has 3 records"):
        pp.load_walldef_records(install, 2, 5, 2, True)
    with pytest.raises(pp.Refusal, match="not a whole number"):
        pp.load_walldef_records(install, 2, 7, 1, True)
    # with the option off the same 2-record block gets the legacy message, not the spill one
    with pytest.raises(pp.Refusal, match="multi-record blocks are not handled"):
        pp.load_walldef_records(install, 2, 24, 1, False)


def test_spill_off_with_single_records_matches_spill_on(tmp_path):
    cells = {(8, 7): {"N": 4}, (8, 6): {"N": 1}, (7, 8): {"N": 9}, (9, 9): {"E": 6}}
    install, geo, _ = build_install(tmp_path, cells)
    ex = explore_dir(tmp_path / "explore", [(1, 8, 8, 0, bytes(88 * 88)), (2, 8, 8, 2, bytes(88 * 88))],
                     geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    off = pp.run(ex, install, 2, WD_BLOCKS, "wrap")
    on = pp.run(ex, install, 2, WD_BLOCKS, "wrap", wd_spill=True)
    assert on["modes"] == off["modes"] and on["h2"] == off["h2"]
    assert "wd_spill" not in off["inputs"] and "wd_calls" not in off["inputs"]
    assert on["inputs"]["wd_spill"] is True
    assert on["inputs"]["wallset_blocks"]["1"]["source"] == "call"


def test_none_set_is_empty_and_draws_nothing(tmp_path):
    cells = {(8, 7): {"N": 1}, (8, 6): {"N": 2}, (7, 8): {"N": 6}}
    install, geo, _ = build_install(tmp_path, cells)
    ex = explore_dir(tmp_path / "explore", [(1, 8, 8, 0, bytes(88 * 88))],
                     geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    rep = pp.run(ex, install, 2, {1: 2, 2: None, 3: 1}, "wrap")
    assert rep["inputs"]["wallset_blocks"]["2"] == {"block": None, "set": 2, "status": "empty"}
    assert rep["inputs"]["bank_blocks"]["2"] == {"block": None, "status": "empty-set", "tiles": None}
    assert rep["h2"]["wrap"]["sets"]["2"]["bank_status"] == "empty-set"
    assert "Empty set ('none')" in " ".join(rep["notes"])
    tables, _, _ = pp.plan_wallsets(install, 2, {1: 2, 2: None, 3: 1}, False)
    assert tables[1] == [0] * pp.WALLDEF_RECORD
    # the empty set adds no id to any prediction
    grid = pp.predict_ids(geo_map(cells), 8, 8, 0, "wrap", wd=tables)
    assert all(pp.symbol_set_of(v) != 2 for row in grid for v in row if v)


def test_cli_none_and_spill_flag_parse(tmp_path, capsys):
    assert pp._wd_set_arg("none") is None and pp._wd_set_arg("NONE") is None
    assert pp._wd_set_arg("24") == 24
    with pytest.raises(Exception):
        pp._wd_set_arg("x")
    install, geo = build_spill_install(tmp_path, spill_cells(), [(24, REC0 + REC1), (1, BLK1)])
    ex = explore_dir(tmp_path / "ex", [(1, 8, 8, 0, bytes(88 * 88))],
                     geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    out = tmp_path / "o.json"
    rc = pp.main([str(ex), "--install", str(install), "--area", "2", "--wd-set1", "24",
                  "--wd-set2", "none", "--wd-set3", "1", "--wd-spill", "--out-json", str(out)])
    assert rc == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["inputs"]["wallset_blocks"]["2"]["source"] == "spill"
    assert [c["call_set"] for c in rep["inputs"]["wd_calls"]] == [1, 3]


def test_spill_run_is_deterministic_and_writes_no_paths(tmp_path):
    install, geo = build_spill_install(tmp_path, spill_cells(), [(24, REC0 + REC1), (1, BLK1)])
    ex = explore_dir(tmp_path / "explore", [(1, 8, 8, 0, bytes(88 * 88)), (2, 8, 8, 2, bytes(88 * 88))],
                     geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    args = [str(ex), "--install", str(install), "--area", "2", "--wd-set1", "24", "--wd-set2", "none",
            "--wd-set3", "1", "--wd-spill"]
    outs = []
    for name in ("a", "b"):
        jp, mp = tmp_path / f"{name}.json", tmp_path / f"{name}.md"
        assert pp.main(args + ["--out-json", str(jp), "--out-md", str(mp)]) == 0
        outs.append((jp.read_bytes(), mp.read_bytes()))
    assert outs[0] == outs[1]
    text = outs[0][0].decode("utf-8") + outs[0][1].decode("utf-8")
    assert str(tmp_path) not in text
    md = outs[0][1].decode("utf-8")
    assert "WALLDEF spill: ON" in md and "| 1 | 24 | 2 | 2 | 1 | 242 |" in md
