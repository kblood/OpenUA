"""Tests for tools/por_dos_orientation_fit.py. Synthetic data only.

Run: python -m pytest tests/test_por_dos_orientation_fit.py -q -p no:cacheprovider
"""
import os
import random
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import geo  # noqa: E402
import por_dos_orientation_fit as F  # noqa: E402


def _random_area(n, seed):
    rng = random.Random(seed)
    g = geo.Geo.blank(n, n)
    for col in range(n):
        for row in range(n):
            walls = tuple(rng.choice([0x00, 0x13, 0xE6, 0x11, 0xED, 0x16, 0x1A, 0x00])
                          for _ in range(4))
            g.set_cell(col, row, walls=walls)
    return g


def _planted_panels(grid, sym, perm, lr, n_panels, seed):
    rng = random.Random(seed)
    h = F.Hyp(sym, perm, lr, "own")
    panels = []
    n = grid.n
    for _ in range(n_panels):
        a, b = rng.randrange(n), rng.randrange(n)
        f = rng.choice(F.DIRS)
        p = {"area": 11, "a": a, "b": b, "facing": f}
        pred = F.predict(grid, p, h, "vis")
        for side in ("F", "L", "R"):
            p[side] = "W" if pred[side] else "O"
        panels.append(p)
    return panels


# -- byte classes -----------------------------------------------------------

def test_prereg_rule_is_in_docstring_before_any_run():
    doc = F.__doc__
    assert "PRE-REGISTERED SCORING RULE" in doc
    assert "VIS (PRIMARY)" in doc and "BLK (SENSITIVITY)" in doc


def test_vis_rule_is_nonzero_texture_slot():
    assert F.vis(0x00, "vis") is False
    assert F.vis(0xE0, "vis") is False      # blocking edge with a blank texture is not drawn
    assert F.vis(0x13, "vis") is True
    assert F.vis(0x05, "vis") is True       # open type with a texture is drawn
    assert F.vis(0xF0, "vis") is False


def test_blk_rule_is_nonzero_high_nibble_including_false_door():
    assert F.vis(0x00, "blk") is False
    assert F.vis(0xE0, "blk") is True
    assert F.vis(0xF0, "blk") is True       # False door (GEOGRIDS 240) counts as a wall
    assert F.vis(0x05, "blk") is False      # open type with texture is not a wall here


def test_wall_group_boundaries_follow_engine_comment():
    assert F.wall_group(0x00) == "none"
    assert F.wall_group(0x01) == 0
    assert F.wall_group(0x05) == 0
    assert F.wall_group(0x06) == 1
    assert F.wall_group(0x0A) == 1
    assert F.wall_group(0x0B) == 2
    assert F.wall_group(0x0F) == 2


# -- display -> cell mapping ------------------------------------------------

def test_h0_display_a_is_row_and_b_is_col():
    g = geo.Geo.blank(4, 4)
    g.set_cell(col=2, row=1, walls=(1, 2, 3, 4))
    grid = F.Grid(g)
    # display (a=row=1, b=col=2) must read cell(col=2,row=1)
    assert grid.edges(1, 2, "id") == (1, 2, 3, 4)
    assert grid.edges(2, 1, "id") != (1, 2, 3, 4)


def test_transpose_symmetry_swaps_row_and_col():
    g = geo.Geo.blank(4, 4)
    g.set_cell(col=1, row=3, walls=(9, 8, 7, 6))
    grid = F.Grid(g)
    # T(a,b)=(b,a) then col=B, row=A, so display (a,b) reads cell(col=a, row=b)
    assert grid.edges(1, 3, "T") == (9, 8, 7, 6)
    assert grid.edges(3, 1, "T") != (9, 8, 7, 6)


def test_non_square_area_is_refused():
    with pytest.raises(ValueError):
        F.Grid(geo.Geo.blank(4, 3))


def test_out_of_area_display_gives_none():
    grid = F.Grid(geo.Geo.blank(4, 4))
    assert grid.edges(-1, 0, "id") is None
    assert grid.edges(0, 4, "id") is None


# -- facing, left/right, own vs neighbour -----------------------------------

def test_left_right_standard_and_mirror():
    g = geo.Geo.blank(4, 4)
    g.set_cell(col=2, row=2, walls=(0, 0, 0, 0))
    grid = F.Grid(g)
    p = {"area": 11, "a": 2, "b": 2, "facing": "N"}
    h_std = F.Hyp("id", ("N", "E", "S", "W"), "std", "own")
    h_mir = F.Hyp("id", ("N", "E", "S", "W"), "mirror", "own")
    # facing N: standard left is W, right is E; the mirror swaps them. The
    # prediction dict is keyed by side; check the directions via the function.
    assert F.LEFT["N"] == "W" and F.RIGHT["N"] == "E"
    assert F.predict(grid, p, h_std, "vis") == {"F": 0, "L": 0, "R": 0}
    assert F.predict(grid, p, h_mir, "vis") == {"F": 0, "L": 0, "R": 0}


def test_side_directions_depend_on_standard_vs_mirror():
    # byte N=0 and W=0x11 (drawn): facing N, std L=W -> drawn, R=E -> not
    g = geo.Geo.blank(4, 4)
    g.set_cell(col=2, row=2, walls=(0x00, 0x00, 0x00, 0x11))
    grid = F.Grid(g)
    p = {"area": 11, "a": 2, "b": 2, "facing": "N"}
    std = F.predict(grid, p, F.Hyp("id", ("N", "E", "S", "W"), "std", "own"), "vis")
    mir = F.predict(grid, p, F.Hyp("id", ("N", "E", "S", "W"), "mirror", "own"), "vis")
    assert std["L"] == 1 and std["R"] == 0
    assert mir["L"] == 0 and mir["R"] == 1


def test_neighbour_variant_is_or_of_own_and_back_edge():
    g = geo.Geo.blank(4, 4)
    # display N of (a=1,b=2) is (a=1,b=1) = cell(col=1,row=1); its S edge (index 2) faces back
    g.set_cell(col=2, row=1, walls=(0x00, 0x00, 0x00, 0x00))
    g.set_cell(col=1, row=1, walls=(0x00, 0x00, 0x11, 0x00))
    grid = F.Grid(g)
    p = {"area": 11, "a": 1, "b": 2, "facing": "N"}
    own = F.predict(grid, p, F.Hyp("id", ("N", "E", "S", "W"), "std", "own"), "vis")
    nb = F.predict(grid, p, F.Hyp("id", ("N", "E", "S", "W"), "std", "nb"), "vis")
    assert own["F"] == 0
    assert nb["F"] == 1


def test_permutation_moves_the_byte_for_each_direction():
    g = geo.Geo.blank(4, 4)
    g.set_cell(col=2, row=2, walls=(0x00, 0x00, 0x00, 0x13))  # byte index 3 is drawn
    grid = F.Grid(g)
    p = {"area": 11, "a": 2, "b": 2, "facing": "N"}
    # the drawn byte is assigned to direction W under the identity perm; under a
    # perm that puts W at index 0 instead, facing N's left (W) reads byte 0 (= 0)
    h_id = F.Hyp("id", ("N", "E", "S", "W"), "std", "own")
    h_p = F.Hyp("id", ("W", "E", "S", "N"), "std", "own")
    assert F.predict(grid, p, h_id, "vis")["L"] == 1
    assert F.predict(grid, p, h_p, "vis")["L"] == 0


# -- scoring, planted recovery, p-values ------------------------------------

def test_planted_member_is_recovered_with_full_score():
    grid = F.Grid(_random_area(8, seed=3))
    panels = _planted_panels(grid, "T", ("E", "N", "W", "S"), "mirror", 40, seed=5)
    hyps = F.family()
    scored = F.score_family({11: grid}, panels, hyps, "vis")
    n = scored[hyps[0].name][1]
    full = {name for name, (m, _, _) in scored.items() if m == n}
    planted = F.Hyp("T", ("E", "N", "W", "S"), "mirror", "own").name
    assert planted in full
    assert max(m for (m, _, _) in scored.values()) == n


def test_family_size_is_768():
    assert len(F.family()) == 8 * 24 * 2 * 2


def test_permutation_pvalue_small_for_planted_and_valid_range():
    grid = F.Grid(_random_area(8, seed=11))
    panels = _planted_panels(grid, "id", ("N", "E", "S", "W"), "std", 30, seed=2)
    res = F.permutation_pvalues(panels, {11: grid}, F.family(), "vis", 300, seed=7)
    assert res["best"] == res["n_items"]
    assert 0 < res["p_family_max"] <= 1
    assert res["p_family_max"] < 0.05


def test_exploratory_group_model_recovers_group_visibility():
    # visibility decided by wall group only: group 1 (slots 6-10) is never drawn
    rng = random.Random(4)
    g = geo.Geo.blank(8, 8)
    bytes_pool = [0x00, 0x13, 0x16, 0x1A, 0x11, 0xED]
    for col in range(8):
        for row in range(8):
            g.set_cell(col, row, walls=tuple(rng.choice(bytes_pool) for _ in range(4)))
    grid = F.Grid(g)
    panels = []
    for _ in range(30):
        a, b = rng.randrange(8), rng.randrange(8)
        f = rng.choice(F.DIRS)
        p = {"area": 11, "a": a, "b": b, "facing": f}
        h = F.Hyp("id", ("N", "E", "S", "W"), "std", "own")
        for side in ("F", "L", "R"):
            d = {"F": f, "L": F.LEFT[f], "R": F.RIGHT[f]}[side]
            byte = grid.edges(a, b, "id")[h.perm.index(d)]
            drawn = byte & 0x0F and ((byte & 0x0F) - 1) // 5 != 1
            p[side] = "W" if drawn else "O"
        panels.append(p)
    # under the group model the planted member is perfect; the VIS model is not
    items = F.slotclass_items_raw({11: grid}, panels, F.Hyp("id", ("N", "E", "S", "W"), "std", "own"))
    best_group = F.slotclass_score([(F.wall_group(b), o) for (b, o) in items])
    assert best_group == len(items)


def test_observation_table_is_well_formed():
    assert len(F.OBSERVATIONS) >= 15
    for p in F.OBSERVATIONS:
        assert p["area"] in (10, 11)
        assert p["facing"] in F.DIRS
        assert 0 <= p["a"] < 16 and 0 <= p["b"] < 16
        for side in ("F", "L", "R"):
            assert p.get(side) in ("O", "W", None)
        assert p["src"]


def test_run_smoke_on_synthetic_geo_dir(tmp_path):
    for area in (10, 11):
        data = geo.Geo.blank(16, 16).build()
        (tmp_path / ("GEO%03d.DAT" % area)).write_bytes(data)
    out = F.run(str(tmp_path), perms=20, seed=1, rule="vis")
    assert out["n_members"] == 768
    assert out["n_items"] == sum(
        1 for p in F.OBSERVATIONS for s in ("F", "L", "R") if p.get(s) is not None)
    assert out["verdict"].startswith(("fit", "no consistent rule"))
    assert out["exploratory_groupclass"]["label"] == "group"
    assert out["all_open_baseline"] + out["all_wall_baseline"] == out["n_items"]
