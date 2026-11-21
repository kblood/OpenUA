"""Tests for tools/por_h2_orphans.py (orphan colour-key hypothesis over the H2 orphans).

Every fixture is synthetic and written to pytest's tmp_path. The world (GEO block,
WALLDEF2 and 8X8D2/8X8D1 DAX, explore directory) comes from tests/test_por_h2_shift.py,
which itself imports the writers of tests/test_por_view_predict.py. No retail data is
read, no process is spawned, and nothing is written outside tmp_path.

An orphan here is a set-2 id whose observed cell is an override built on purpose: the
bank tile at the predictor index with some pixels changed. The tests pin the key
explanation (every differing pixel has one tile colour), the unexplained case (a
differing pixel of a non-key colour), the best-key choice, the key-position colours,
the flat background, the zero-difference control, determinism, and the named refusals.
They do not show what the real keys or shifts are.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import por_h2_orphans as ho  # noqa: E402
import por_view_predict as pp  # noqa: E402
import por_view_tiles as pvt  # noqa: E402
import test_por_h2_shift as th  # noqa: E402  (synthetic world and writers)

AREA = th.AREA
SHIFT2 = pp.SYMBOL_SET_FIX[2]            # 0x74: the predictor's shift for set 2
WD = dict(th.WD_BLOCK)


# ---- helpers -------------------------------------------------------------------

def colours_of(packed: bytes) -> set:
    return set(ho.unpack_cell(packed))


def modify(packed: bytes, changes: dict) -> bytes:
    """A copy of a packed cell with pixel index -> new colour applied, repacked."""
    pix = ho.unpack_cell(packed)
    for i, c in changes.items():
        pix[i] = c
    return pvt.pack_cell(tuple(pix))


def pixels_of_colour(packed: bytes, colour: int) -> list:
    return [i for i, c in enumerate(ho.unpack_cell(packed)) if c == colour]


def tile_for(v: int) -> bytes:
    """The predictor's bank tile for set-2 id v in the synthetic world (default shifts)."""
    return th.pattern(2, v - SHIFT2)


def key_world(tmp_path, overrides_by_id):
    return th.world(tmp_path, None, overrides=overrides_by_id)


def run_h2o(explore, install):
    return ho.run(explore, install, AREA, dict(WD))


def set2_rows(rep, mode="wrap"):
    return rep["modes"][mode]["sets"]["2"]


def orphan_row(rep, v, mode="wrap"):
    rows = [r for r in set2_rows(rep, mode)["orphan_list"] if r["id"] == v]
    assert len(rows) == 1, v
    return rows[0]


def pick_ids(n):
    """n set-2 ids the world's views hold (from the shift tests' own id list)."""
    ids = th.predicted_ids_in_set(th.default_wd_raws(), 2)
    assert len(ids) >= n
    return ids[:n]


# ---- pure helpers ----------------------------------------------------------------

def test_unpack_is_the_inverse_of_pack_cell():
    grid = tuple((i * 7 + 3) % 16 for i in range(64))
    packed = pvt.pack_cell(grid)
    assert ho.unpack_cell(packed) == list(grid)
    assert ho.unpack_cell(th.tp.cell_of(0)) == [0] * 64


def test_compare_cell_lists_every_differing_pixel():
    tile = th.pattern(2, 5)
    same = ho.compare_cell(tile, tile)
    assert same["equal"] == 64 and same["diffs"] == [] and same["tile_colours"] == []
    t = ho.unpack_cell(tile)
    changed = modify(tile, {10: (t[10] + 1) % 16, 63: (t[63] + 1) % 16})
    c = ho.compare_cell(tile, changed)
    assert c["equal"] == 62
    assert [(x, y) for x, y, _, _ in c["diffs"]] == [(2, 1), (7, 7)]
    assert c["tile_colours"] == sorted({t[10], t[63]})


def test_best_key_picks_most_explained_and_flags_ties():
    def row(cols):
        return {"tile_colours": cols}
    key, tied, counts = ho.best_key([row([3]), row([3]), row([7]), row([3, 7])])
    assert key == 3 and tied is False and counts[3] == 2 and counts[7] == 1
    key, tied, _ = ho.best_key([row([9]), row([4])])
    assert key == 4 and tied is True          # smallest on a tie, flagged
    assert ho.best_key([row([1, 2])])[0] is None
    assert ho.best_key([])[0] is None


def test_summarise_with_no_rows_is_empty_and_safe():
    s = ho.summarise([], {0: 5})
    assert s["orphans_compared"] == 0 and s["best_key"] is None and s["explained"] == 0
    assert s["unexplained"] == 0 and s["key_positions"] == 0 and s["tile_colour_histogram"] == []


# ---- synthetic world ---------------------------------------------------------------

def test_key_explained_and_unexplained_orphans(tmp_path):
    ids = pick_ids(3)
    t = [ho.unpack_cell(tile_for(v)) for v in ids]
    common = sorted(set(t[0]) & set(t[1]) & set(t[2]))
    assert common, "fixture needs a colour common to the three tiles"
    K = common[0]
    X = (K + 1) % 16
    # two orphans explained by K: every K-pixel of the tile shows X, nothing else changes
    explained = {v: modify(tile_for(v), {i: X for i in pixels_of_colour(tile_for(v), K)}) for v in ids[:2]}
    # one orphan with a single differing pixel of a NON-key colour J
    v_bad = ids[2]
    J = sorted(c for c in set(t[2]) if c != K)[0]
    j_pix = pixels_of_colour(tile_for(v_bad), J)[0]
    bad = {v_bad: modify(tile_for(v_bad), {j_pix: (J + 1) % 16})}
    install, explore = key_world(tmp_path, {**explained, **bad})
    rep = run_h2o(explore, install)
    s2 = set2_rows(rep)
    assert s2["bank_status"] == "ok" and s2["orphans"] == 3 and s2["orphans_compared"] == 3
    assert s2["best_key"] == K and s2["best_key_tied"] is False
    assert s2["explained"] == 2 and s2["unexplained"] == 1
    for v in ids[:2]:
        r = orphan_row(rep, v)
        assert r["tile_colours"] == [K] and r["explained_by"] == K
        assert r["differing_total"] == len(pixels_of_colour(tile_for(v), K))
    r_bad = orphan_row(rep, v_bad)
    assert r_bad["tile_colours"] == [J] and r_bad["explained_by"] is None
    assert r_bad["differing_total"] == 1 and r_bad["differing"][0][2:] == [J, (J + 1) % 16]
    # the other sets hold no orphans in this world
    assert rep["modes"]["wrap"]["sets"]["1"]["orphans"] == 0
    assert rep["modes"]["wrap"]["sets"]["3"]["orphans"] == 0
    # pooled equals set 2 here
    assert rep["modes"]["wrap"]["pooled"]["best_key"] == K
    assert rep["modes"]["wrap"]["pooled"]["explained"] == 2


def test_key_positions_show_the_background_colour(tmp_path):
    ids = pick_ids(2)
    t = [ho.unpack_cell(tile_for(v)) for v in ids]
    X = 0                                   # equals the flat background of the empty cells
    K = sorted(set(t[0]) & set(t[1]) - {X})[0]   # the key must differ from what shows through
    over = {v: modify(tile_for(v), {i: X for i in pixels_of_colour(tile_for(v), K)}) for v in ids}
    install, explore = key_world(tmp_path, over)
    rep = run_h2o(explore, install)
    s2 = set2_rows(rep)
    expected_key_positions = sum(len(pixels_of_colour(tile_for(v), K)) for v in ids)
    assert s2["explained"] == 2 and s2["best_key"] == K
    assert s2["key_positions"] == expected_key_positions
    assert s2["key_positions_observed"] == [[X, expected_key_positions]]
    assert 0 in s2["flat_background_colours"]
    assert s2["key_positions_in_flat_background"] == expected_key_positions
    assert s2["key_positions_not_in_flat_background"] == 0
    assert s2["key_positions_equal_to_key"] == 0   # the key colour itself never shows


def test_control_in_bank_ids_show_zero_differing_pixels(tmp_path):
    ids = pick_ids(1)
    over = {ids[0]: modify(tile_for(ids[0]), {0: (ho.unpack_cell(tile_for(ids[0]))[0] + 1) % 16})}
    install, explore = key_world(tmp_path, over)
    rep = run_h2o(explore, install)
    c = set2_rows(rep)["control"]
    assert c["in_bank_predicted_shift_ids"] > 0
    assert c["control_nonzero_differing"] == 0
    assert c["control_zero_differing"] == c["in_bank_predicted_shift_ids"]
    assert c["control_equal_pixels_total"] == 64 * c["in_bank_predicted_shift_ids"]
    assert c["in_bank_other_shift_ids"] == 0


def test_no_orphans_gives_an_empty_report(tmp_path):
    install, explore = key_world(tmp_path, {})
    rep = run_h2o(explore, install)
    for mode in ("wrap", "open"):
        for s in ("1", "2", "3"):
            x = rep["modes"][mode]["sets"][s]
            assert x["orphans"] == 0 and x["best_key"] is None and x["explained"] == 0
        assert rep["modes"][mode]["pooled"]["orphans_compared"] == 0
    assert rep["modes"]["wrap"]["sets"]["2"]["control"]["control_nonzero_differing"] == 0


def test_flags_and_schema(tmp_path):
    install, explore = key_world(tmp_path, {})
    rep = run_h2o(explore, install)
    assert rep["schema"] == "openua.por-h2-orphans"
    assert rep["hypothesis"] is True and rep["playable"] is False and rep["binds_wall_slot"] is False
    assert set(rep["modes"]) == {"wrap", "open"}


# ---- CLI, writing, determinism -----------------------------------------------------

def _cli_args(explore, install):
    return [str(explore), "--install", str(install), "--area", str(AREA),
            "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]


def test_determinism_and_no_writes_when_only_printing(tmp_path, capsys):
    ids = pick_ids(3)
    t = [ho.unpack_cell(tile_for(v)) for v in ids]
    K = sorted(set(t[0]) & set(t[1]) & set(t[2]))[0]
    over = {v: modify(tile_for(v), {i: (K + 1) % 16 for i in pixels_of_colour(tile_for(v), K)})
            for v in ids}
    install, explore = key_world(tmp_path, over)
    base = _cli_args(explore, install)
    before = set(tmp_path.rglob("*"))
    assert ho.main(base) == 0
    printed = capsys.readouterr().out
    assert set(tmp_path.rglob("*")) == before, "printing must write nothing"
    assert "hypothesis, observation only" in printed and "set 2 orphans" in printed

    a = (tmp_path / "a.json", tmp_path / "a.md")
    b = (tmp_path / "b.json", tmp_path / "b.md")
    assert ho.main(base + ["--out-json", str(a[0]), "--out-md", str(a[1])]) == 0
    assert ho.main(base + ["--out-json", str(b[0]), "--out-md", str(b[1])]) == 0
    assert a[0].read_bytes() == b[0].read_bytes()
    assert a[1].read_bytes() == b[1].read_bytes()
    text = a[0].read_text(encoding="utf-8") + a[1].read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    rep = json.loads(a[0].read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.por-h2-orphans"
    assert rep["hypothesis"] is True and rep["playable"] is False and rep["binds_wall_slot"] is False
    assert rep["modes"]["wrap"]["sets"]["2"]["best_key"] == K
    md = a[1].read_text(encoding="utf-8")
    assert "hypothesis" in md.lower() and "best key" in md and "Off-map mode: wrap" in md


def test_refusals_exit_2(tmp_path, capsys):
    install, explore = th.world(tmp_path / "ok", None)

    empty = tmp_path / "empty"
    empty.mkdir()
    assert ho.main(_cli_args(empty, install)) == 2
    assert "missing file" in capsys.readouterr().err

    no_views = tmp_path / "noviews"
    no_views.mkdir()
    (no_views / "explore.json").write_text((explore / "explore.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert ho.main(_cli_args(no_views, install)) == 2
    assert ho.main(_cli_args(explore, install) + ["--area", "0"]) == 2
    assert ho.main(_cli_args(explore, install) + ["--out-json", str(install / "x.json")]) == 2
    assert "inside the install folder" in capsys.readouterr().err

    gone_install, gone_explore = th.world(tmp_path / "gone", None)
    (gone_install / "8X8D2.DAX").unlink()
    capsys.readouterr()
    assert ho.main(_cli_args(gone_explore, gone_install)) == 2
    assert "8X8D2.DAX" in capsys.readouterr().err

    with pytest.raises(pp.Refusal):
        ho.run(explore, install, 9, {1: 2, 2: 4, 3: 1})
