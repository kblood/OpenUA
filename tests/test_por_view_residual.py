"""Tests for tools/por_view_residual.py (residuals of the H1 walk test).

Every fixture is synthetic: a GEO block, WALLDEF and 8X8D DAX containers and an explore
directory, written to pytest's tmp_path with the helpers of tests/test_por_view_predict.py.
No retail data is read and no process is spawned.

These tests pin: the traced walk agreeing with the predictor (both off-map modes), the
owner bookkeeping (piece, slot, table index), the wildcard bank check, the background
categories and their order, the purity ranking (a distance-dependent id reports
`distance` at purity 1.0), determinism, and the named refusals. They do not show that
the key explanation holds for Pool of Radiance; that is what the tool measures on real data.
"""
import hashlib
import json
import random
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import por_view_predict as pp  # noqa: E402
import por_view_residual as pr  # noqa: E402
import test_por_view_predict as tpp  # noqa: E402

WD_BLOCKS = tpp.WD_BLOCKS
GEO_REF = tpp.GEO_REF


def _cells_map(cells):
    """GEO cells as the decoded-block dicts the tool expects (edges as (slot, door))."""
    out = {}
    for (x, y), c in cells.items():
        edges = {k: (c.get(k, 0), 0) for k in ("N", "E", "S", "W")}
        out[(x, y)] = {"x": x, "y": y, "edges": edges, "planes": [0, 0, 0, 0]}
    for y in range(16):
        for x in range(16):
            out.setdefault((x, y), {"x": x, "y": y, "edges": {k: (0, 0) for k in ("N", "E", "S", "W")},
                                    "planes": [0, 0, 0, 0]})
    return out


def _geo_cells(seed=7):
    rnd = random.Random(seed)
    return {(x, y): {"N": rnd.randrange(16), "E": rnd.randrange(16), "S": rnd.randrange(16),
                     "W": rnd.randrange(16)} for y in range(16) for x in range(16)}


def _banks_of(install):
    return {s: pp.bank_for(pp.load_8x8d(install / "8X8D2.DAX"), WD_BLOCKS[s]) for s in (1, 2, 3)}


def _cell(v: int, k: int = 0) -> bytes:
    """A 32-byte packed cell whose 64 pixels are all colour v & 15 (flat) plus a distinguishing byte."""
    b = bytearray([(v & 15) << 4 | (v & 15)] * 32)
    b[0] = (b[0] & 0xF0) | (k & 15)
    return bytes(b)


# ---------------------------------------------------------------------------
# Traced walk agrees with the predictor
# ---------------------------------------------------------------------------

def test_traced_walk_equals_predict_ids_for_both_modes():
    drawn = 0
    cells = _geo_cells(3)
    geo = tpp.geo_map(cells)
    cbx = _cells_map(cells)
    wd = [pp.relocate(tpp.wd_raw(lambda i, s=s: 0x2E + ((i * (s + 2)) % 70)), s)[0] for s in (1, 2, 3)]
    for mode in pp.OFFMAP_MODES:
        for x in (0, 1, 7, 8, 14, 15):
            for y in (0, 5, 15):
                for f in pp.FACINGS:
                    ctx = pr.trace_predict(geo, cbx, x, y, f, mode, wd, pp.PIECE9_START_TABLE)
                    ref = pp.predict_ids(geo, x, y, f, mode, wd=wd)
                    assert ctx.grid == ref, (mode, x, y, f)
                    drawn += sum(1 for row in ref for v in row if v)
    assert drawn > 1000


def test_underlay_is_the_id_under_the_final_write():
    cells = _geo_cells(11)
    geo = tpp.geo_map(cells)
    cbx = _cells_map(cells)
    wd = [pp.relocate(tpp.wd_raw(lambda i, s=s: 0x2E + ((i * (s + 4)) % 70)), s)[0] for s in (1, 2, 3)]
    ctx = pr.trace_predict(geo, cbx, 8, 8, 0, "wrap", wd, pp.PIECE9_START_TABLE)
    multi = 0
    for r in range(pr.CELLS):
        for c in range(pr.CELLS):
            o = ctx.owner[r][c]
            if o is None:
                continue
            assert o["underlay"] in range(0, 256)
            if ctx.writes[r][c] == 1:
                assert o["underlay"] == 0
            else:
                multi += 1
    assert multi > 0


def test_owner_bookkeeping_reproduces_each_drawn_id():
    cells = _geo_cells(11)
    geo = tpp.geo_map(cells)
    cbx = _cells_map(cells)
    wd = [pp.relocate(tpp.wd_raw(lambda i, s=s: 0x2E + ((i * (s + 4)) % 70)), s)[0] for s in (1, 2, 3)]
    checked = 0
    for x, y, f in ((8, 8, 0), (5, 9, 2), (3, 3, 4), (12, 6, 6)):
        ctx = pr.trace_predict(geo, cbx, x, y, f, "wrap", wd, pp.PIECE9_START_TABLE)
        for r in range(pr.CELLS):
            for c in range(pr.CELLS):
                v = ctx.grid[r][c]
                if v == 0:
                    assert ctx.owner[r][c] is None
                    continue
                o = ctx.owner[r][c]
                slot = o["slot"]
                table = wd[(slot - 1) // 5]
                # the table entry at the recorded index must be the drawn id
                assert table[((slot - 1) % 5) * pp.WALL_COLS + o["table_index"]] == v
                assert o["pass"] in ("Far", "Mid", "Near")
                assert o["distance"] == {"Far": 2, "Mid": 1, "Near": 0}[o["pass"]]
                checked += 1
    assert checked > 0


def test_wildcard_match_needs_a_non_key_pixel_and_respects_the_key():
    obs = [6] * 64
    tile = [pr.KEY] * 64
    assert pr._wild(tile, obs) is False                    # all-key tile is uninformative
    tile[10] = 6
    assert pr._wild(tile, obs) is True                     # one matching non-key pixel
    tile[11] = 7
    assert pr._wild(tile, obs) is False                    # a non-key pixel that differs
    assert pr._wild([pr.KEY] * 63 + [6], [0] * 64) is False
    assert pr._wild([pr.KEY] * 63 + [6], [0] * 63 + [6]) is True


# ---------------------------------------------------------------------------
# Background categories
# ---------------------------------------------------------------------------

def _grid_with(points):
    g = [[0] * 11 for _ in range(11)]
    for (x, y) in points:
        g[y][x] = 9
    return g


def test_background_category_order_and_rules():
    g = _grid_with([(3, 4)])
    assert pr.classify_background(5, 5, g, True) == "tile-with-key"       # key match wins everything
    assert pr.classify_background(4, 4, g, False) == "near-predicted-drawn"
    assert pr.classify_background(3, 5, g, False) == "near-predicted-drawn"
    assert pr.classify_background(8, 4, g, False) == "other"
    assert pr.classify_background(5, 0, g, False) == "ceiling-floor-edge"
    assert pr.classify_background(5, 10, g, False) == "ceiling-floor-edge"
    # near beats edge: a drawn cell next to the top row
    g2 = _grid_with([(5, 1)])
    assert pr.classify_background(5, 0, g2, False) == "near-predicted-drawn"
    # edge beats other, but the middle rows are 'other'
    assert pr.classify_background(0, 0, _grid_with([]), False) == "ceiling-floor-edge"
    assert pr.classify_background(0, 5, _grid_with([]), False) == "other"


# ---------------------------------------------------------------------------
# Purity ranking
# ---------------------------------------------------------------------------

def _occ(i, distance, observed, **extra):
    base = {f: 0 for f in pr.FEATURES}
    base.update({"distance": distance, "pass": {2: "Far", 1: "Mid", 0: "Near"}[distance],
                 "facing": (i % 4) * 2, "piece": chr(65 + i % 7), "slot": 1 + (i // 2) % 3,
                 "table_index": i % 11, "cell_col": i % 11, "cell_row": (i // 11) % 11,
                 "party_x": 3, "party_y": 4, "geo_side": "N", "geo_slot": 1, "geo_door": 0,
                 "geo_desc": 0, "observed": observed})
    base.update(extra)
    return base


def test_distance_dependent_id_reports_distance_at_purity_one():
    occ = []
    for i in range(30):
        d = (2, 1, 0)[i % 3]
        occ.append(_occ(i, d, "c%d" % (d + 1)))
    ranked = pr.rank_features(occ)
    best = ranked[0]
    assert best["feature"] == "distance" and best["purity"] == 1.0 and best["is_function"] is True
    assert best["groups"] == 3
    purity_one = {r["feature"] for r in ranked if r["is_function"]}
    assert {"distance", "pass"} <= purity_one
    # features that do not track distance are not functions
    assert all(not r["is_function"] for r in ranked if r["feature"] in ("facing", "piece", "slot"))


def test_purity_of_mixed_observations_is_the_top_share():
    occ = [_occ(i, 2, "c1") for i in range(6)] + [_occ(i, 2, "c2") for i in range(2)]
    r = pr.feature_purity(occ, "distance")
    assert r["groups"] == 1 and r["purity"] == 0.75 and r["is_function"] is False


# ---------------------------------------------------------------------------
# End to end on synthetic data
# ---------------------------------------------------------------------------

POSITIONS = [(3, 3, 0), (4, 5, 4), (7, 2, 6), (8, 8, 2), (9, 6, 0), (10, 9, 6), (6, 6, 4), (2, 8, 2),
             (5, 12, 0), (12, 4, 6), (11, 11, 2), (1, 2, 4)]


def _find_distance_case():
    """Search deterministic GEO seeds (in memory, no files) for one where an id is drawn at >= 2 passes.

    WALLDEF tables are constant, so each wallset draws one id at every pass it reaches."""
    wd = [pp.relocate(tpp.wd_raw(lambda i: 0x40), s)[0] for s in (1, 2, 3)]
    for seed in range(1, 80):
        cells = _geo_cells(seed)
        geo = tpp.geo_map(cells)
        cbx = _cells_map(cells)
        per_id = {}
        for x, y, f in POSITIONS:
            ctx = pr.trace_predict(geo, cbx, x, y, f, "wrap", wd, pp.PIECE9_START_TABLE)
            for r in range(11):
                for c in range(11):
                    if ctx.grid[r][c]:
                        per_id.setdefault(ctx.grid[r][c], set()).add(ctx.owner[r][c]["distance"])
        multi = [v for v, ds in per_id.items() if len(ds) >= 2]
        if multi:
            return seed, max(multi, key=lambda v: (len(per_id[v]), -v))
    raise AssertionError("no seed in 1..79 draws an id at two passes")


def test_end_to_end_distance_id_and_determinism(tmp_path):
    seed, target = _find_distance_case()
    cells = _geo_cells(seed)
    const = {s: tpp.wd_raw(lambda i: 0x40) for s in (1, 2, 3)}
    install, geo, _ = tpp.build_install(tmp_path, cells, wd_raws=const)
    geo_full = tpp.geo_map(cells)
    cbx = _cells_map(cells)
    wd = [pp.load_wallset(install, 2, WD_BLOCKS[s], s)[0] for s in (1, 2, 3)]
    views = []
    for seq, (x, y, f) in enumerate(POSITIONS, 1):
        ctx = pr.trace_predict(geo_full, cbx, x, y, f, "wrap", wd, pp.PIECE9_START_TABLE)
        packed = [[tpp.cell_of(0) for _ in range(11)] for _ in range(11)]
        for r in range(11):
            for c in range(11):
                v = ctx.grid[r][c]
                if v == target:
                    packed[r][c] = _cell(200 + ctx.owner[r][c]["distance"], 1)  # observed depends on distance
                elif v:
                    packed[r][c] = _cell(v, 0)
        views.append((seq, x, y, f, tpp.view_from_packed(packed)))
    ex = tpp.explore_dir(tmp_path / "explore", views, geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    out1 = (tmp_path / "a.json", tmp_path / "a.md")
    out2 = (tmp_path / "b.json", tmp_path / "b.md")
    args = [str(ex), "--install", str(install), "--ids", str(target)]
    assert pr.main(args + ["--out-json", str(out1[0]), "--out-md", str(out1[1])]) == 0
    assert pr.main(args + ["--out-json", str(out2[0]), "--out-md", str(out2[1])]) == 0
    assert out1[0].read_bytes() == out2[0].read_bytes()
    assert out1[1].read_bytes() == out2[1].read_bytes()
    rep = json.loads(out1[0].read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.por-view-residual" and rep["hypothesis"] is True
    assert rep["playable"] is False and rep["binds_wall_slot"] is False
    row = rep["ids"][str(target)]
    assert row["best_feature"] in ("distance", "pass") and row["best_purity"] == 1.0
    assert "distance" in row["features_with_purity_1"]
    assert row["occurrences"] == len(row["occurrence_list"]) > 0
    assert len({o["distance"] for o in row["occurrence_list"]}) >= 2
    assert str(tmp_path) not in out1[0].read_text(encoding="utf-8") + out1[1].read_text(encoding="utf-8")


def test_background_classification_end_to_end(tmp_path):
    """Empty GEO: every cell is predicted empty. Plant one tile-with-key cell (row 3), one
    off-tile pattern in row 0 and one in row 5, and flat fills everywhere else."""
    install, geo_raw, _ = tpp.build_install(tmp_path, {})
    # bank tile 3 of every 8X8D2 block: colour 0xD (the key) at even x, colour 3 at odd x
    tiles = [bytes(((t + 1) * 13 + k) & 0xFF for k in range(32)) for t in range(70)]
    tiles[3] = bytes(((0xD << 4) | 0x3) for _ in range(32))
    (install / "8X8D2.DAX").write_bytes(tpp.make_dax([(WD_BLOCKS[1], tpp.tile_block(tiles)),
                                                      (WD_BLOCKS[2], tpp.tile_block(tiles)),
                                                      (WD_BLOCKS[3], tpp.tile_block(tiles))]))
    flat = bytes([0x66] * 32)                                   # colour 6 in every pixel
    key_observed = bytes(((0x6 << 4) | 0x3) for _ in range(32))   # even x free, odd x = 3: matches tile 3
    pattern_row0 = bytes(((0x1 << 4) | 0x2) if i % 3 == 0 else 0x04 for i in range(32))
    pattern_row5 = bytes(((0x7 << 4) | 0x8) if i % 2 else 0x09 for i in range(32))
    grid = [[flat] * 11 for _ in range(11)]
    grid[0][2] = pattern_row0          # ceiling-floor-edge
    grid[5][4] = pattern_row5          # other
    grid[3][7] = key_observed          # tile-with-key
    ex = tpp.explore_dir(tmp_path / "explore", [(1, 8, 8, 0, tpp.view_from_packed(grid))],
                         geo_sha=hashlib.sha256(geo_raw[2:]).hexdigest())
    rep = pr.run(ex, install, 2, {1: WD_BLOCKS[1], 2: WD_BLOCKS[2], 3: WD_BLOCKS[3]}, "wrap")
    bg = rep["background"]
    assert bg["cells_predicted_empty"] == 121
    assert bg["nonuniform"] == 3 and bg["flat"] == 118
    assert bg["categories"] == {"tile-with-key": 1, "near-predicted-drawn": 0,
                                "ceiling-floor-edge": 1, "other": 1}
    assert sum(bg["categories"].values()) == bg["nonuniform"]
    assert rep["inputs"]["ids_analysed"] == []
    tops = {t["observed"]: t for t in bg["top"]}
    assert sum(t["count"] for t in bg["top"]) == 3
    assert any(t["tile_key_match"] is not None for t in bg["top"])


def test_run_analyses_requested_id_with_no_occurrences(tmp_path):
    install, geo_raw, _ = tpp.build_install(tmp_path, _geo_cells(5))
    geo = geo_raw
    ex = tpp.explore_dir(tmp_path / "explore", [(1, 8, 8, 0, bytes(88 * 88))],
                         geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    rep = pr.run(ex, install, 2, {1: 2, 2: 4, 3: 1}, "wrap", ids_req=[0xFE])
    row = rep["ids"]["254"]
    assert row["occurrences"] == 0 and row["best_feature"] is None
    assert rep["inputs"]["ids_source"] == "requested"


# ---------------------------------------------------------------------------
# Refusals
# ---------------------------------------------------------------------------

def test_refusals_exit_2(tmp_path):
    cells = {(8, 7): {"N": 4}}
    install, geo, _ = tpp.build_install(tmp_path, cells)
    good = tpp.explore_dir(tmp_path / "good", [(1, 8, 8, 0, bytes(88 * 88))],
                           geo_sha=hashlib.sha256(geo[2:]).hexdigest())
    base = [str(good), "--install", str(install)]
    assert pr.main(base) == 0

    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "explore.json").write_text((good / "explore.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert pr.main([str(empty), "--install", str(install)]) == 2          # missing views.jsonl
    noexp = tmp_path / "noexp"
    noexp.mkdir()
    (noexp / "views.jsonl").write_text((good / "views.jsonl").read_text(encoding="utf-8"), encoding="utf-8")
    assert pr.main([str(noexp), "--install", str(install)]) == 2          # missing explore.json
    assert pr.main([str(good), "--install", str(tmp_path / "nowhere")]) == 2   # missing install
    (install / "8X8D2.DAX").rename(install / "8X8D2.DAX.bak")
    try:
        assert pr.main(base) == 2                                          # missing 8X8D archive
    finally:
        (install / "8X8D2.DAX.bak").rename(install / "8X8D2.DAX")
    assert pr.main(base + ["--area", "0"]) == 2
    assert pr.main(base + ["--wd-set2", "300"]) == 2
    assert pr.main(base + ["--ids", "zz"]) == 2
    assert pr.main(base + ["--ids", "0"]) == 2
    assert pr.main(base + ["--ids", "256"]) == 2
    assert pr.main(base + ["--out-json", str(install / "x.json")]) == 2
    with pytest.raises(pr.Refusal):
        pr.run(good, install, 2, {1: 2, 2: 4, 3: 1}, "clamp")
    with pytest.raises(pr.Refusal):
        pr.run(good, install, 2, {1: 2, 2: 4, 3: 1}, "wrap", piece9=5)
