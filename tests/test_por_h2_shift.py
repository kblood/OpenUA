"""Tests for tools/por_h2_shift.py (H2 shift hypothesis over the predictor's ids).

Every fixture is synthetic and written to pytest's tmp_path: a GEO block, WALLDEF2 and
8X8D2/8X8D1 DAX containers, and an explore directory. The DAX and view writers are
imported from tests/test_por_view_predict.py. No retail data is read, no process is
spawned, and nothing is written outside tmp_path.

The synthetic world is built so that the TRUE shift of each set is a parameter. The
observed cell of a routed id v in set s is bank_s[v - TRUE_s], with a packed tile that
is unique per (bank, index), so the tool must recover TRUE_s exactly. These tests pin
the histogram and the modal shift, the predictor-shift comparison, the in-bank,
out-of-bank and no-candidate classes, a missing bank, determinism, the no-write
printing path, and the named refusals. They do not show what the real shifts are.
"""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TESTS))
import por_h2_shift as h2  # noqa: E402
import por_view_predict as pp  # noqa: E402
import test_por_view_predict as tp  # noqa: E402  (synthetic DAX/view writers)

AREA = 2
GEO_REF = tp.GEO_REF                      # "GEO2.DAX/20"
WD_BLOCK = {1: 2, 2: 4, 3: 1}             # WALLDEF2.DAX blocks, as in the predictor tests
UNPAIRED_BLOCK = 9                        # an 8X8D2 block no set pairs with
BANK_TILES = 200                          # enough tiles for every index the shifts reach
DEFAULT_TRUE = {1: 0x2E, 2: 0x74, 3: 0xBA}
POSITIONS = [(x, y, f) for x in (3, 5, 7, 9, 11) for y in (3, 5, 7, 9, 11) for f in (0, 2, 4, 6)]


# ---- synthetic world ----------------------------------------------------------

def pattern(tag: int, k: int) -> bytes:
    """A 32-byte packed tile unique to (tag, k) for k < 65536 and tag < 256 (never all zero)."""
    return bytes([tag & 0xFF, k & 0xFF, (k >> 8) & 0xFF]) + bytes((tag * 7 + k + j) & 0xFF for j in range(29))


def cells_full():
    """The same full 16x16 GEO pattern the predictor's end-to-end test uses."""
    cells = {}
    for x in range(16):
        for y in range(16):
            cells[(x, y)] = {"N": (x * 5 + y * 3) % 16, "E": (x * 7 + y) % 16,
                             "S": (x * 3 + y * 7 + 2) % 16, "W": (x + y * 5 + 9) % 16}
    return cells


def default_wd_raws():
    return {1: tp.wd_raw(lambda i: 0x2E + (i % 70)),
            2: tp.wd_raw(lambda i: 0x2E + ((i * 3) % 70)),
            3: tp.wd_raw(lambda i: 0x2E + ((i * 5) % 70))}


def build_world(root: Path, true_shift=None, *, bank_present=(1, 2, 3), wd_raws=None,
                wd_block_override=None):
    """Install + explore directory. Returns (install, explore, geo_raw, wd_raws).

    The bank for set s is 8X8D2 block WD_BLOCK[s] holding pattern(s, k) at index k. A set
    whose bank is not in bank_present has no such block. A routed id v of set s is shown
    as pattern(s, v - true_shift[s]); if that index is outside the bank the id is shown as
    a tile no archive holds (a no-candidate id)."""
    true = dict(DEFAULT_TRUE if true_shift is None else true_shift)
    wd_raws = wd_raws or default_wd_raws()
    install = root / "install"
    install.mkdir(parents=True, exist_ok=True)
    geo = tp.geo_raw(cells_full())
    (install / "GEO2.DAX").write_bytes(tp.make_dax([(20, geo)]))
    (install / "WALLDEF2.DAX").write_bytes(tp.make_dax(
        wd_block_override or [(WD_BLOCK[1], wd_raws[1]), (WD_BLOCK[2], wd_raws[2]),
                              (WD_BLOCK[3], wd_raws[3])]))
    blocks = [(WD_BLOCK[s], tp.tile_block([pattern(s, k) for k in range(BANK_TILES)]))
              for s in (1, 2, 3) if s in bank_present]
    blocks.append((UNPAIRED_BLOCK, tp.tile_block([pattern(9, k) for k in range(8)])))
    (install / "8X8D2.DAX").write_bytes(tp.make_dax(blocks))
    (install / "8X8D1.DAX").write_bytes(tp.make_dax([(9, tp.tile_block([pattern(0x51, k) for k in range(2)]))]))
    return install, root / "explore", geo, wd_raws, true


def observe(v: int, true: dict, overrides: dict) -> bytes:
    """The packed cell the view shows for predicted id v (the test's own routing)."""
    if v in overrides:
        return overrides[v]
    s = pp.symbol_set_of(v)
    if s == 0:
        return pattern(0x60, v)              # not in any archive
    k = v - true[s]
    if not 0 <= k < BANK_TILES:
        return pattern(0xEE, v)              # outside the bank: no archive holds it
    return pattern(s, k)


def write_views(root: Path, install: Path, geo: bytes, wd_raws: dict, true: dict,
                overrides: dict = None) -> Path:
    overrides = overrides or {}
    wd = [pp.relocate(wd_raws[s], s)[0] for s in (1, 2, 3)]
    geo_full = tp.geo_map(cells_full())
    views = []
    for seq, (x, y, f) in enumerate(POSITIONS, 1):
        grid = pp.predict_ids(geo_full, x, y, f, "wrap", wd=wd)
        packed = [[(tp.cell_of(0) if grid[cy][cx] == 0 else observe(grid[cy][cx], true, overrides))
                   for cx in range(11)] for cy in range(11)]
        views.append((seq, x, y, f, tp.view_from_packed(packed)))
    return tp.explore_dir(root / "explore", views, geo_block=GEO_REF,
                          geo_sha=hashlib.sha256(geo[2:]).hexdigest())


def predicted_ids_in_set(wd_raws: dict, s: int):
    wd = [pp.relocate(wd_raws[k], k)[0] for k in (1, 2, 3)]
    geo_full = tp.geo_map(cells_full())
    seen = set()
    for x, y, f in POSITIONS:
        for row in pp.predict_ids(geo_full, x, y, f, "wrap", wd=wd):
            for pid in row:
                if pid > 0 and pp.symbol_set_of(pid) == s:
                    seen.add(pid)
    return sorted(seen)


def world(tmp_path: Path, true_shift=None, *, overrides=None, **kw):
    """Build the install and the explore directory under tmp_path. Returns (install, explore)."""
    install, _, geo, wd_raws, true = build_world(tmp_path, true_shift, **kw)
    explore = write_views(tmp_path, install, geo, wd_raws, true, overrides)
    return install, explore


def run_tool(explore, install):
    return h2.run(explore, install, AREA, dict(WD_BLOCK))


def set_rows(rep, mode, s):
    return rep["modes"][mode][str(s)]


# ---- tests ----------------------------------------------------------------------

def test_known_shift_0x46_is_recovered_and_differs_from_predictor(tmp_path):
    install, explore = world(tmp_path, {1: 0x2E, 2: 0x46, 3: 0xBA})
    rep = run_tool(explore, install)
    s2 = set_rows(rep, "wrap", 2)
    assert s2["bank_status"] == "ok"
    assert s2["in_bank_ids"] > 0
    assert s2["modal_shift"] == 0x46 and s2["modal_shift_hex"] == "0x46"
    assert s2["predictor_shift"] == 0x74
    assert s2["modal_differs_from_predictor"] is True
    assert s2["histogram"] == [[0x46, s2["in_bank_ids"]]]
    assert s2["ids_agreeing_with_modal"] == s2["in_bank_ids"]
    assert s2["ids_agreeing_with_predictor"] == 0
    assert s2["ids_with_multiple_shifts"] == 0 and s2["modal_tied"] is False
    # the sets built at their predictor shift agree with it
    for s, shift in ((1, 0x2E), (3, 0xBA)):
        x = set_rows(rep, "wrap", s)
        assert x["in_bank_ids"] > 0, s
        assert x["modal_shift"] == shift and x["modal_differs_from_predictor"] is False, s
        assert x["ids_agreeing_with_predictor"] == x["in_bank_ids"], s
    # both off-map modes are reported and the bank counts line is complete
    assert set(rep["modes"]) == {"wrap", "open"}
    assert rep["bank_tile_counts"]["2"] == {"block": 4, "status": "ok", "tiles": BANK_TILES,
                                            "earlier_sets_tiles": BANK_TILES}
    assert rep["bank_tile_counts"]["3"]["earlier_sets_tiles"] == 2 * BANK_TILES


def test_a_different_shift_is_recovered_when_the_bank_is_built_that_way(tmp_path):
    install, explore = world(tmp_path, {1: 0x2E, 2: 0x74, 3: 0x90})
    rep = run_tool(explore, install)
    s3 = set_rows(rep, "wrap", 3)
    assert s3["in_bank_ids"] > 0
    assert s3["modal_shift"] == 0x90 and s3["predictor_shift"] == 0xBA
    assert s3["modal_differs_from_predictor"] is True
    assert s3["histogram"] == [[0x90, s3["in_bank_ids"]]]
    # set 2 was built at the predictor shift and still agrees with it
    s2 = set_rows(rep, "wrap", 2)
    assert s2["modal_shift"] == 0x74 and s2["modal_differs_from_predictor"] is False
    assert s2["ids_agreeing_with_predictor"] == s2["in_bank_ids"] > 0


def test_out_of_bank_and_no_candidate_ids_are_classified_apart(tmp_path):
    # Build once to learn which set-2 ids the views hold, then override two of them.
    _, _, _, wd_raws, _ = build_world(tmp_path / "probe")
    ids2 = predicted_ids_in_set(wd_raws, 2)
    assert len(ids2) >= 3
    v_out, v_none = ids2[0], ids2[-1]
    overrides = {v_out: pattern(9, 0),       # held only by the unpaired 8X8D2 block 9
                 v_none: pattern(0xEE, 1)}   # held by no archive
    install, explore = world(tmp_path / "w", None, overrides=overrides)
    rep = run_tool(explore, install)
    s2 = set_rows(rep, "wrap", 2)
    out_ids = [r["id"] for r in s2["out_of_bank"]]
    none_ids = [r["id"] for r in s2["no_candidate"]]
    assert out_ids == [v_out]
    assert none_ids == [v_none]
    assert s2["out_of_bank"][0]["first_candidates"] == ["8X8D2.DAX/9/0"]
    assert s2["no_candidate"][0]["candidates"] == 0
    assert s2["in_bank_ids"] + s2["out_of_bank_ids"] + s2["no_candidate_ids"] == s2["function_ids"]
    # the two excluded ids never vote in the histogram
    assert sum(n for _, n in s2["histogram"]) == s2["in_bank_ids"]
    assert s2["modal_shift"] == 0x74 and s2["in_bank_ids"] == s2["function_ids"] - 2


def test_missing_bank_is_reported_not_guessed(tmp_path):
    install, explore = world(tmp_path, None, bank_present=(1, 3))
    rep = run_tool(explore, install)
    s2 = set_rows(rep, "wrap", 2)
    assert s2["bank_status"] == "bank-missing"
    assert s2["in_bank_ids"] == 0
    assert s2["modal_shift"] is None and s2["modal_shift_hex"] is None
    assert s2["modal_differs_from_predictor"] is None
    assert s2["histogram"] == []
    assert rep["bank_tile_counts"]["2"]["status"] == "bank-missing"
    assert rep["bank_tile_counts"]["2"]["tiles"] is None
    assert rep["bank_tile_counts"]["3"]["earlier_sets_tiles"] == BANK_TILES
    # the other sets still carry their in-bank evidence
    assert set_rows(rep, "wrap", 1)["in_bank_ids"] > 0


def test_modal_shift_ties_and_empty_histogram():
    assert h2.modal_shift(Counter({0x74: 3, 0x46: 3, 0x80: 1})) == (0x46, True)
    assert h2.modal_shift(Counter({0x80: 2})) == (0x80, False)
    assert h2.modal_shift(Counter()) == (None, False)
    assert h2.shift_text(0x46) == "0x46" and h2.shift_text(-14) == "-0x0E" and h2.shift_text(None) is None


def test_determinism_and_no_writes_when_only_printing(tmp_path, capsys):
    install, explore = world(tmp_path, {1: 0x2E, 2: 0x46, 3: 0xBA})
    base = [str(explore), "--install", str(install), "--area", str(AREA),
            "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]
    before = set(tmp_path.rglob("*"))
    assert h2.main(base) == 0
    printed = capsys.readouterr().out
    assert set(tmp_path.rglob("*")) == before, "printing must write nothing"
    assert "hypothesis, observation only" in printed and "set 2 modal 0x46" in printed

    a = (tmp_path / "a.json", tmp_path / "a.md")
    b = (tmp_path / "b.json", tmp_path / "b.md")
    assert h2.main(base + ["--out-json", str(a[0]), "--out-md", str(a[1])]) == 0
    assert h2.main(base + ["--out-json", str(b[0]), "--out-md", str(b[1])]) == 0
    assert a[0].read_bytes() == b[0].read_bytes()
    assert a[1].read_bytes() == b[1].read_bytes()
    text = a[0].read_text(encoding="utf-8") + a[1].read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    rep = json.loads(a[0].read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.por-h2-shift"
    assert rep["hypothesis"] is True and rep["playable"] is False and rep["binds_wall_slot"] is False
    md = a[1].read_text(encoding="utf-8")
    assert "bank_tile_counts:" in md and "hypothesis" in md.lower()


def test_refusals_exit_2(tmp_path, capsys):
    def cli(explore, install, *extra):
        args = [str(explore), "--install", str(install), "--area", str(AREA),
                "--wd-set1", "2", "--wd-set2", "4", "--wd-set3", "1"]
        return h2.main(args + list(extra))

    install, explore = world(tmp_path / "ok", None)

    # missing explore.json and views.jsonl
    empty = tmp_path / "empty"
    empty.mkdir()
    assert cli(empty, install) == 2
    no_views = tmp_path / "noviews"
    no_views.mkdir()
    (no_views / "explore.json").write_text((explore / "explore.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert cli(no_views, install) == 2
    # bad area
    assert cli(explore, install, "--area", "0") == 2
    # outputs inside the install folder
    assert cli(explore, install, "--out-json", str(install / "x.json")) == 2
    # a WALLDEF block that is not one 780-byte record: the predictor's own refusal
    two_records = [(WD_BLOCK[1], tp.wd_raw(lambda i: 0x2E)), (WD_BLOCK[2], tp.wd_raw(lambda i: 0x2E) * 2),
                   (WD_BLOCK[3], tp.wd_raw(lambda i: 0x2E))]
    bad_install, bad_explore = world(tmp_path / "multi", None, wd_block_override=two_records)
    capsys.readouterr()
    assert cli(bad_explore, bad_install) == 2
    assert "multi-record" in capsys.readouterr().err
    # a missing 8X8D archive is a named refusal too
    gone_install, gone_explore = world(tmp_path / "gone", None)
    (gone_install / "8X8D2.DAX").unlink()
    capsys.readouterr()
    assert cli(gone_explore, gone_install) == 2
    assert "8X8D2.DAX" in capsys.readouterr().err
    # refusals raise a named error through run() as well
    with pytest.raises(pp.Refusal):
        h2.run(explore, install, 9, {1: 2, 2: 4, 3: 1})
