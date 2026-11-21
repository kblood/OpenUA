"""Tests for tools/por_wall_binding.py (candidate WALLDEF -> 8X8D table, observation-linked).

Every fixture is synthetic: a GEO block, WALLDEF{1..8}.DAX and 8X8D{1..8}.DAX containers with known
bytes, and survey folders with views.jsonl and explore.json, all written to pytest's tmp_path. No
retail data is read and no process is spawned. The DAX and view writers are reused from
tests/test_por_view_predict.py.

These tests pin the candidate rule (relocation by set position, tile index, bank pairing, the four
rule statuses), the multi-record and flagged-block handling, the observation statuses from a tiny
survey (consistent, mismatch, inconsistent, unobserved, overwritten spill records), the named
refusals, determinism and dry-run. They do not establish the rule for Pool of Radiance.
"""
import hashlib
import io
import sys
from collections import Counter, defaultdict
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_wall_binding as pwb  # noqa: E402
import por_view_predict as pvp  # noqa: E402
from test_por_view_predict import (cell_of, explore_dir, geo_map, geo_raw, make_dax,  # noqa: E402
                                   tile_block, view_from_packed)

GEO_REF = "GEO2.DAX/20"
FIX = pvp.SYMBOL_SET_FIX
POS_WALK = [(3, 3, 0), (3, 3, 2), (4, 5, 4), (7, 2, 6), (8, 8, 0), (9, 9, 2),
            (6, 6, 4), (10, 7, 6), (5, 5, 0), (5, 5, 2), (6, 2, 4), (2, 9, 6)]


# ---- synthetic writers --------------------------------------------------------

def walldef_bytes(mul, overrides=None) -> bytes:
    """One 780-byte record with raw values 0x2E..0x73 (set 1's natural range), then overrides."""
    raw = bytearray(0x2E + ((i * mul) % 70) for i in range(pwb.RECORD))
    for slot, value in (overrides or {}).items():
        raw[slot] = value
    return bytes(raw)


def bank_tiles(bid: int):
    """70 distinct 32-byte packed tiles for one 8X8D block id (the test's own reading)."""
    return [bytes(((t + bid) * 13 + k) & 0xFF for k in range(32)) for t in range(70)]


def flip(tile: bytes) -> bytes:
    """A cell that differs from the tile at every non-0xD nibble (never colour 0xD)."""
    return bytes((((b >> 4) + 1) % 13) << 4 | (((b & 15) + 1) % 13) for b in tile)


def cells_default():
    cells = {}
    for x in range(16):
        for y in range(16):
            cells[(x, y)] = {"N": (x * 5 + y * 3) % 16, "E": (x * 7 + y) % 16,
                             "S": (x * 3 + y * 7 + 2) % 16, "W": (x + y * 5 + 9) % 16}
    return cells


def build_install(root: Path, overrides=None) -> Path:
    """Install with all eight areas. Area 2 carries the multi-record, flagged and set-triple blocks."""
    install = root / "install"
    install.mkdir(parents=True)
    ov = overrides or {}
    geo = geo_raw(cells_default())
    (install / "GEO2.DAX").write_bytes(make_dax([(20, geo)]))
    wd2 = [(2, walldef_bytes(3, ov.get(2))), (4, walldef_bytes(5)), (1, walldef_bytes(7)),
           (9, walldef_bytes(11) + walldef_bytes(13)),          # two records: 91, 92 (spill pairing)
           (6, bytes(100))]                                      # wrong size: flagged, no rows
    (install / "WALLDEF2.DAX").write_bytes(make_dax(wd2))
    (install / "8X8D2.DAX").write_bytes(make_dax([(b, tile_block(bank_tiles(b)))
                                                  for b in (2, 4, 1, 91, 92)]))
    for a in (1, 3, 4, 5, 6, 7):
        (install / f"WALLDEF{a}.DAX").write_bytes(make_dax([(1, walldef_bytes(3))]))
        (install / f"8X8D{a}.DAX").write_bytes(make_dax([(1, tile_block(bank_tiles(1)))]))
    # area 8: its only block has no bank (8X8D8 holds block 99 only)
    (install / "WALLDEF8.DAX").write_bytes(make_dax([(1, walldef_bytes(3))]))
    (install / "8X8D8.DAX").write_bytes(make_dax([(99, tile_block(bank_tiles(99)))]))
    return install


def rows_of(doc, area, block, record, set_pos):
    return [r for r in doc["rows"] if (r["area"], r["block"], r["record"], r["set_pos"]) == (area, block, record, set_pos)]


def run_cli(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = pwb.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def load_doc(out_dir: Path):
    import json
    return json.loads((out_dir / "por-wall-binding.json").read_text(encoding="utf-8"))


def make_survey(tmp_path: Path, install: Path, sets, spill, name, mutate=None):
    """A survey folder (views.jsonl, explore.json) whose observed cells are the tiles of the bank
    that the final tables pair with. Returns (folder, spec, filled, grids)."""
    wd_sets = {1: sets[0], 2: sets[1], 3: sets[2]}
    tables, filled, _calls = pvp.plan_wallsets(install, 2, wd_sets, spill)
    bank_by_set = {d: bank_tiles(e["bank_block"]) for d, e in filled.items()}
    geo_full = geo_map(cells_default())
    geo_sha = hashlib.sha256(geo_raw(cells_default())[2:]).hexdigest()
    grids = [(seq, pvp.predict_ids(geo_full, x, y, f, "wrap", wd=tables))
             for seq, (x, y, f) in enumerate(POS_WALK, 1)]
    # which ids are drawn in views of both parities (for the inconsistent case)
    occ, parity = Counter(), defaultdict(set)
    for seq, g in grids:
        for row in g:
            for v in row:
                if v:
                    occ[v] += 1
                    parity[v].add(seq % 2)
    both = [v for v in occ if parity[v] == {0, 1}]
    inc_id = max(both, key=lambda v: (occ[v], -v)) if both else None
    rest = sorted((v for v in occ if v != inc_id), key=lambda v: (-occ[v], v))
    mis_id = rest[0] if rest else None
    flags = {"inc": inc_id, "mis": mis_id}

    def cell_for(v, seq):
        if v == 0:
            return cell_of(0)
        r = pvp.symbol_set_of(v)
        tile = bank_by_set[r][v - FIX[r]]
        if v == inc_id:
            return flip(tile) if seq % 2 == 0 else tile
        if v == mis_id:
            return flip(tile)
        return tile

    views = []
    for seq, g in grids:
        packed = [[cell_for(g[cy][cx], seq) for cx in range(11)] for cy in range(11)]
        x, y, f = POS_WALK[seq - 1]
        views.append((seq, x, y, f, view_from_packed(packed)))
    folder = explore_dir(tmp_path / name, views, geo_sha=(mutate or geo_sha))
    spec = f"{folder}:2:{sets[0]},{sets[1]},{sets[2]}" + (":spill" if spill else "")
    return folder, spec, filled, grids, flags


# ---- candidate rule on a fake bank --------------------------------------------

def test_rule_statuses_on_a_fake_bank(tmp_path):
    ov = {2: {0: 0x00, 1: 0x2E, 2: 0x73, 3: 0x05, 4: 0x74, 5: 0x80, 6: 0x2D}}
    install = build_install(tmp_path, ov)
    code, _o, _e = run_cli(["--install", install, "--out-dir", tmp_path / "out"])
    assert code == 0
    doc = load_doc(tmp_path / "out")
    r = {row["slot"]: row for row in rows_of(doc, 2, 2, 0, 1)}
    assert r[0]["rule_status"] == "empty" and r[0]["relocated_id"] == 0 and r[0]["tile_index"] is None
    assert r[1]["rule_status"] == "in-bank" and r[1]["tile_index"] == 0
    assert r[2]["rule_status"] == "in-bank" and r[2]["tile_index"] == 0x73 - 0x2E == 69
    assert r[3]["rule_status"] == "out-of-bank" and r[3]["tile_index"] == 5 - 0x2E and r[3]["range_set"] == 0
    assert r[4]["rule_status"] == "out-of-bank" and r[4]["tile_index"] == 0x74 - 0x2E == 70
    assert r[5]["rule_status"] == "out-of-bank" and r[5]["tile_index"] == 0x80 - 0x2E
    assert r[6]["rule_status"] == "out-of-bank" and r[6]["tile_index"] == -1
    assert r[1]["bank_archive"] == "8X8D2.DAX" and r[1]["bank_block"] == 2
    assert r[1]["bank_status"] == "ok" and r[1]["loadable_as_set"] is True


def test_relocation_per_set_position(tmp_path):
    ov = {2: {1: 0x2E, 2: 0x73, 5: 0x80, 6: 0x2D}}
    install = build_install(tmp_path, ov)
    run_cli(["--install", install, "--out-dir", tmp_path / "out"])
    doc = load_doc(tmp_path / "out")
    for pos, want in ((1, 0x2E), (2, 0x74), (3, 0xBA)):
        r = [x for x in rows_of(doc, 2, 2, 0, pos) if x["slot"] == 1][0]
        assert r["relocated_id"] == want and r["tile_index"] == 0 and r["rule_status"] == "in-bank"
        assert r["range_matches_set"] is True and r["wrapped"] is False
    r = [x for x in rows_of(doc, 2, 2, 0, 3) if x["slot"] == 2][0]          # raw 0x73 -> 0xFF
    assert r["relocated_id"] == 0xFF and r["tile_index"] == 69 and r["rule_status"] == "in-bank"
    r = [x for x in rows_of(doc, 2, 2, 0, 2) if x["slot"] == 6][0]          # raw 0x2D -> 0x73 (set 1 range)
    assert r["relocated_id"] == 0x73 and r["range_set"] == 1 and r["range_matches_set"] is False
    assert r["tile_index"] == 0x73 - 0x74 and r["rule_status"] == "out-of-bank"
    r = [x for x in rows_of(doc, 2, 2, 0, 3) if x["slot"] == 5][0]          # raw 0x80 wraps: 0x80+0x8C
    assert r["relocated_id"] == 0x0C and r["wrapped"] is True and r["range_set"] == 0
    assert r["rule_status"] == "out-of-bank"


def test_multi_record_block_banks_and_loadability(tmp_path):
    install = build_install(tmp_path)
    run_cli(["--install", install, "--out-dir", tmp_path / "out"])
    doc = load_doc(tmp_path / "out")
    for rec, bank in ((0, 91), (1, 92)):
        rs = rows_of(doc, 2, 9, rec, 1)
        assert rs and all(x["bank_block"] == bank for x in rs)
        assert all(x["rule_status"] == "in-bank" for x in rs if x["relocated_id"])
    loadable = {pos: {x["loadable_as_set"] for x in rows_of(doc, 2, 9, 0, pos)} for pos in (1, 2, 3)}
    assert loadable == {1: {True}, 2: {True}, 3: {False}}
    single = rows_of(doc, 2, 4, 0, 3)
    assert single and all(x["loadable_as_set"] is True and x["bank_block"] == 4 for x in single)


def test_flagged_blocks_and_no_bank(tmp_path):
    install = build_install(tmp_path)
    run_cli(["--install", install, "--out-dir", tmp_path / "out"])
    doc = load_doc(tmp_path / "out")
    assert {"area": 2, "block": 6, "raw_bytes": 100, "flag": "not-whole-records"} in doc["flagged_blocks"]
    assert not [x for x in doc["rows"] if x["area"] == 2 and x["block"] == 6]
    b6 = [b for b in doc["blocks"] if (b["area"], b["block"]) == (2, 6)][0]
    assert b6["status"] == "flagged" and "bank_blocks" not in b6
    nob = [x for x in doc["rows"] if x["area"] == 8 and x["block"] == 1 and x["relocated_id"]]
    assert nob and all(x["rule_status"] == "no-bank" and x["bank_status"] == "bank-missing" for x in nob)


def test_every_rowed_record_has_three_set_positions_and_full_coverage(tmp_path):
    install = build_install(tmp_path)
    run_cli(["--install", install, "--out-dir", tmp_path / "out"])
    doc = load_doc(tmp_path / "out")
    rowed = [b for b in doc["blocks"] if b["status"] == "rowed"]
    records = sum(b["records"] for b in rowed)
    assert len(doc["rows"]) == records * 3 * pwb.RECORD
    assert {c["area"] for c in doc["area_coverage"]} == set(range(1, 9))
    assert {(g["area"], g["block"], g["set_pos"]) for g in doc["block_set_summary"]} == \
        {(b["area"], b["block"], s) for b in rowed for s in (1, 2, 3)}
    for row in doc["rows"]:
        assert row["rule_status"] in pwb.RULE_STATUSES
        assert row["observed_status"] in pwb.OBS_STATUSES


def test_cell_matches_treats_bank_d_as_wildcard():
    tile = bytes([0xD1, 0x23] + [0x44] * 30)
    assert pwb.cell_matches(tile, bytes([0x71, 0x23] + [0x44] * 30))          # 0xD matches anything
    assert pwb.cell_matches(tile, bytes([0xE1, 0x23] + [0x44] * 30))
    assert not pwb.cell_matches(tile, bytes([0x70, 0x23] + [0x44] * 30))      # a non-D nibble differs
    assert not pwb.cell_matches(tile, bytes([0xD1, 0x23] + [0x44] * 29))      # length


# ---- observation from a tiny survey -------------------------------------------

def test_observed_statuses_from_a_tiny_survey(tmp_path):
    install = build_install(tmp_path)
    folder, spec, filled, grids, flags = make_survey(tmp_path, install, (2, 4, 1), False, "surveyA")
    assert flags["inc"] is not None and flags["mis"] is not None
    code, _o, _e = run_cli(["--install", install, "--out-dir", tmp_path / "out", "--survey", spec])
    assert code == 0
    doc = load_doc(tmp_path / "out")
    s = doc["surveys"][0]
    assert s["status"] == "ok" and s["loaded"] == [
        {"block": 2, "record": 0, "set": 1, "dest": 1},
        {"block": 4, "record": 0, "set": 2, "dest": 2},
        {"block": 1, "record": 0, "set": 3, "dest": 3}]
    loaded = {(x["block"], x["record"], x["set"]) for x in s["loaded"]}
    drawn = {v for _seq, g in grids for row in g for v in row if v}
    for r in doc["rows"]:
        combo = (r["block"], r["record"], r["set_pos"])
        if r["area"] != 2 or combo not in loaded:
            assert r["observed_status"] == "unobserved" and r["observed_in"] == [], r
            continue
        if r["relocated_id"] not in drawn:
            assert r["observed_status"] == "unobserved", r
        elif r["relocated_id"] == flags["inc"]:
            assert r["observed_status"] == "observed-inconsistent", r
        elif r["relocated_id"] == flags["mis"]:
            assert r["observed_status"] == "observed-mismatch" and r["observed_in"][0]["note"] is None, r
        else:
            assert r["observed_status"] == "observed-consistent", r
    stats = Counter(r["observed_status"] for r in doc["rows"])
    assert stats["observed-consistent"] > 0 and stats["observed-mismatch"] > 0 and stats["observed-inconsistent"] > 0
    assert s["observed"]["observed-consistent"] > 0


def test_spill_survey_overwrite_leaves_record_unobserved(tmp_path):
    """Sets 9,4,1 with spill: block 9 (two records) first fills sets 1 and 2; block 4 then overwrites
    set 2, so record 1 of block 9 is never loaded and no observation may name it."""
    install = build_install(tmp_path)
    folder, spec, filled, grids, flags = make_survey(tmp_path, install, (9, 4, 1), True, "surveySpill")
    code, _o, _e = run_cli(["--install", install, "--out-dir", tmp_path / "out", "--survey", spec])
    assert code == 0
    doc = load_doc(tmp_path / "out")
    s = doc["surveys"][0]
    assert s["status"] == "ok", s
    assert {(x["block"], x["record"], x["set"]) for x in s["loaded"]} == {(9, 0, 1), (4, 0, 2), (1, 0, 3)}
    assert all(r["observed_status"] == "unobserved" for r in rows_of(doc, 2, 9, 1, 1) + rows_of(doc, 2, 9, 1, 2))
    assert any(r["observed_status"] != "unobserved" for r in rows_of(doc, 2, 9, 0, 1))


# ---- refusals and recording ---------------------------------------------------

def test_survey_with_sha_mismatch_is_recorded_refused_not_fatal(tmp_path):
    install = build_install(tmp_path)
    folder, _spec, _f, _g, _fl = make_survey(tmp_path, install, (2, 4, 1), False, "surveyBad",
                                             mutate="0" * 64)
    code, _o, _e = run_cli(["--install", install, "--out-dir", tmp_path / "out",
                            "--survey", f"{folder}:2:2,4,1"])
    assert code == 0
    doc = load_doc(tmp_path / "out")
    assert doc["surveys"][0]["status"] == "refused"
    assert "area.block_sha256" in doc["surveys"][0]["reason"]
    assert doc["inputs"]["surveys_refused"] == 1
    assert all(r["observed_status"] == "unobserved" for r in doc["rows"])


@pytest.mark.parametrize("spec", ["nonsense", "x:9:2,4,1", "x:2:2,4", "x:2:2,4,300", "x:two:2,4,1", ":2:2,4,1"])
def test_bad_survey_syntax_is_refused(tmp_path, spec):
    install = build_install(tmp_path)
    code, _o, err = run_cli(["--install", install, "--out-dir", tmp_path / "out", "--survey", spec])
    assert code == 2 and "bad --survey" in err
    assert not (tmp_path / "out").exists()


def test_survey_missing_a_file_is_refused(tmp_path):
    install = build_install(tmp_path)
    folder = tmp_path / "half"
    folder.mkdir()
    (folder / "explore.json").write_text("{}", encoding="utf-8")
    code, _o, err = run_cli(["--install", install, "--out-dir", tmp_path / "out", "--survey", f"{folder}:2:2,4,1"])
    assert code == 2 and "missing views.jsonl" in err


def test_out_dir_inside_install_is_refused(tmp_path):
    install = build_install(tmp_path)
    code, _o, err = run_cli(["--install", install, "--out-dir", install / "wallbinding"])
    assert code == 2 and "inside the install folder" in err
    assert not (install / "wallbinding").exists()


def test_missing_walldef_file_is_refused(tmp_path):
    install = build_install(tmp_path)
    (install / "WALLDEF5.DAX").unlink()
    code, _o, err = run_cli(["--install", install, "--out-dir", tmp_path / "out"])
    assert code == 2 and "WALLDEF5.DAX is not in the install folder" in err


def test_missing_install_is_refused(tmp_path):
    code, _o, err = run_cli(["--install", tmp_path / "nope", "--out-dir", tmp_path / "out"])
    assert code == 2 and "is not a folder" in err


def test_parse_survey_keeps_colons_in_the_folder_name():
    sv = pwb.parse_survey("C:/work/synth-x:5:24,24,1:spill")
    assert sv.directory == Path("C:/work/synth-x") and sv.area == 5
    assert sv.sets == (24, 24, 1) and sv.spill is True


# ---- determinism and dry-run --------------------------------------------------

def test_output_is_deterministic_and_has_no_absolute_paths(tmp_path):
    install = build_install(tmp_path)
    folder, spec, _f, _g, _fl = make_survey(tmp_path, install, (2, 4, 1), False, "surveyDet")
    for name in ("o1", "o2"):
        code, _o, _e = run_cli(["--install", install, "--out-dir", tmp_path / name, "--survey", spec])
        assert code == 0
    for fname in ("por-wall-binding.json", "por-wall-binding.md"):
        a = (tmp_path / "o1" / fname).read_bytes()
        assert a == (tmp_path / "o2" / fname).read_bytes()
        assert str(tmp_path).encode() not in a and str(tmp_path).replace("\\", "/").encode() not in a
    doc = load_doc(tmp_path / "o1")
    assert doc["schema"] == "openua.por-wall-binding"
    assert doc["hypothesis"] is True and doc["playable"] is False and doc["binds_wall_slot"] is False
    md = (tmp_path / "o1" / "por-wall-binding.md").read_text(encoding="utf-8")
    for heading in ("## Residual: out-of-bank", "## Residual: observed-mismatch",
                    "## Residual: observed-inconsistent", "## Flagged blocks"):
        assert heading in md


def test_dry_run_writes_nothing_and_prints_the_plan(tmp_path):
    install = build_install(tmp_path)
    code, out, _e = run_cli(["--install", install, "--out-dir", tmp_path / "out", "--dry-run"])
    assert code == 0 and "dry run" in out and "nothing written" in out
    assert not (tmp_path / "out").exists()
    total = int(out.split("plan: ")[1].split(" rows")[0])
    assert total > 0 and total % (3 * pwb.RECORD) == 0
