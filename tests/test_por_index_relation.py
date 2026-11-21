"""Tests for tools/por_index_relation.py (Pool of Radiance WALLDEF -> 8X8D index
relation comparison, slice 7).

All fixtures are synthetic and written to pytest's tmp_path. Retail data is
read only by the optional anchor test at the bottom, which is skipped unless
OPENUA_POR_INSTALL names a user-supplied install. The DAX container layout
follows tests/test_por_wall_candidates.py; the literal-only RLE writer below is
test-only.

These tests pin the arithmetic of each compared reading, the population rules,
provenance handling, determinism, source immutability and refusals. They do not
prove that any reading is the one PoR uses.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_index_relation as ir  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---- synthetic writers (test-only) -----------------------------------------

def literal_rle(data: bytes) -> bytes:
    """Signed-byte RLE using literal runs only: control c < 0x80 copies c+1 bytes."""
    out = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(entries):
    """entries: list of (block_id, raw_bytes). Returns a DAX container."""
    comps = [literal_rle(raw) for _, raw in entries]
    toc = bytearray()
    off = 0
    for (bid, raw), comp in zip(entries, comps):
        toc += struct.pack("<BIHH", bid, off, len(raw), len(comp))
        off += len(comp)
    return struct.pack("<H", len(toc)) + bytes(toc) + b"".join(comps)


def tile_block(n_tiles, height=8):
    """8X8D standard frame with n_tiles tiles."""
    tiles = b"".join(bytes([((t % 16) << 4) | (t % 16)]) * 32 for t in range(n_tiles))
    return struct.pack("<HHHH", height, 1, 0, 0) + bytes([n_tiles]) + bytes(8) + tiles


def walldef_record(fill=0, value_at=None):
    """One 780-byte WALLDEF record: 5 rows x 156 columns, row-major."""
    rec = bytearray([fill]) * 780
    for (r, c), v in (value_at or {}).items():
        rec[r * 156 + c] = v
    return bytes(rec)


def write(path: Path, data: bytes):
    path.write_bytes(data)


def census(load_pieces):
    return {"schema": "openua.por-loadpieces-census", "version": 1,
            "playable": False, "load_pieces": load_pieces}


def occ(archive, toc, block, set_to_label):
    return {"archive": archive, "toc_index": toc, "block_id": block,
            "framing": "conservative", "instruction_offset": 122,
            "hypothesis": {"sets_if_normal_three_set": set_to_label,
                           "sets_if_two_set": {}}}


@pytest.fixture
def install(tmp_path):
    """POOL folder.
    WALLDEF1: block 2 (k=1): all 0x30 (band 1) with one 0x80 (band 2) cell.
              block 3 (k=2): record 0 all 0x30, record 1 all 0x80.
              block 4 (k=3): all 0x30; 8X8D 41..43 are absent -> pairing unavailable.
    8X8D1:    blocks 2, 31, 32 each with 70 tiles (paired for blocks 2 and 3)."""
    folder = tmp_path / "POOL"
    folder.mkdir()
    b2 = walldef_record(fill=0x30, value_at={(0, 0): 0x80})
    b3a = walldef_record(fill=0x30)
    b3b = walldef_record(fill=0x80)
    b4 = walldef_record(fill=0x30) * 3
    write(folder / "WALLDEF1.DAX", make_dax([(2, b2), (3, b3a + b3b), (4, b4)]))
    write(folder / "8X8D1.DAX", make_dax([(2, tile_block(70)), (31, tile_block(70)),
                                          (32, tile_block(70))]))
    return folder


def run_main(install, out, *extra):
    return ir.main(["--install", str(install), "-o", str(out)] + list(extra))


def load_manifest(out):
    return json.loads((out / "por_index_relation.json").read_text(encoding="utf-8"))


def _tree_bytes(folder):
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


# ---- the readings' arithmetic ----------------------------------------------

def test_cok_values_in_band_one_net_to_v_minus_0x2e_in_bank_s():
    # Offset then Put8x8Symbol (CoK 3.1-3.2): for v in 0x2E..0x73 every call set
    # s shifts v into bank s, and the net index is v - 0x2E. Only the bank
    # changes with the set; the index does not.
    for s in (1, 2, 3):
        off = ir.SYMBOL_SET_FIX[s] - ir.SYMBOL_SET_FIX[1]
        for v in range(0x2E, 0x74):
            v1 = v + off
            assert ir.band_of(v1) == s
            assert v1 - ir.SYMBOL_SET_FIX[s] == v - 0x2E
            assert ir.cok_cell(v, s, s, 70) == ir.R_VALID
    # Concrete: set 2 maps 0x30 to 0x76 (band 2), index 2.
    assert ir.cok_cell(0x30, 2, 2, 70) == ir.R_VALID
    assert ir.cok_cell(0x30, 2, 2, 2) == ir.R_OOR      # index 2 >= a 2-item bank
    assert ir.cok_cell(0x30, 3, 3, 70) == ir.R_VALID   # 0x30 + 0x8C = 0xBC, index 2


def test_cok_values_below_offset_threshold_go_to_fixed_bank_zero():
    for s in (1, 2, 3):
        assert ir.cok_cell(0x10, s, s, 70) == ir.R_FIXED
        assert ir.cok_cell(0x2C, s, s, 70) == ir.R_FIXED


def test_cok_offset_threshold_is_inclusive_at_0x2d():
    # The inclusive boundary stays in bank 0 for set 1 but shifts into the
    # preceding set's bank for sets 2 and 3. This matters to the histogram
    # narrative even though the retail corpus contains only seven such cells.
    assert ir.cok_cell(0x2D, 1, 1, 70) == ir.R_FIXED
    assert ir.cok_cell(0x2D, 2, 2, 70) == ir.R_OTHER
    assert ir.cok_cell(0x2D, 3, 3, 70) == ir.R_OTHER


def test_cok_zero_and_byte_wrap_are_unrouted():
    assert ir.cok_cell(0x00, 1, 1, 70) == ir.R_UNROUTED
    # 0x74 + 0x8C = 0x100, which wraps to 0 under the byte wrap: no band.
    assert ir.cok_cell(0x74, 3, 3, 70) == ir.R_UNROUTED


def test_cok_routes_to_another_set_bank_and_counts_it_separately():
    # Set 1 leaves 0x80 unshifted: band 2, not the own bank 1.
    assert ir.cok_cell(0x80, 1, 1, 70) == ir.R_OTHER


def test_cok_own_bank_index_past_item_count_is_out_of_range():
    # 0x70 - 0x2E = 66: valid for 70 items, out of range for 60.
    assert ir.cok_cell(0x70, 1, 1, 70) == ir.R_VALID
    assert ir.cok_cell(0x70, 1, 1, 60) == ir.R_OOR


def test_subtract_reading_below_zero_and_out_of_range():
    assert ir.subtract_cell(0x10, 2, 70) == ir.R_BELOW     # 0x10 - 0x74 < 0
    assert ir.subtract_cell(0x80, 1, 70) == ir.R_OOR       # 0x80 - 0x2E = 82
    assert ir.subtract_cell(0x40, 1, 70) == ir.R_VALID     # 0x40 - 0x2E = 18


def test_raw_reading_is_direct_index():
    assert ir.raw_cell(69, 70) == ir.R_VALID
    assert ir.raw_cell(70, 70) == ir.R_OOR


def test_band_constants_match_cok_research_source():
    assert ir.SYMBOL_SET_FIX == (0x0001, 0x002E, 0x0074, 0x00BA, 0x0100)
    assert ir.band_of(0x00) is None
    assert ir.band_of(0x2D) == 0 and ir.band_of(0x2E) == 1
    assert ir.band_of(0x73) == 1 and ir.band_of(0x74) == 2
    assert ir.band_of(0xB9) == 2 and ir.band_of(0xBA) == 3


# ---- population rules --------------------------------------------------------

def test_permitted_call_sets_follow_the_fatal_check():
    assert ir.permitted_sets(1) == [1, 2, 3]
    assert ir.permitted_sets(2) == [1, 2]
    assert ir.permitted_sets(3) == [1]
    assert ir._applies(ir.RAW, 3) is True
    assert ir._applies(ir.COK % 2, 3) is False
    assert ir._applies(ir.SUB % 1, 3) is True


def test_record_bank_is_call_set_plus_record_index():
    # Record 1 of a 2-record block loaded by set 1 lives in set 2's bank.
    grid = [[0x80] * 156 for _ in range(5)]    # all band 2
    scored = ir.score_record(grid, 2, 1, 70)
    assert ir.COK % 1 in scored                 # set 1 permitted for k=2
    assert scored[ir.COK % 1] == {ir.R_VALID: 780}   # own bank is 2 for record 1
    assert ir.COK % 3 not in scored             # 3 + 2 > 4


def test_record_scoring_omits_candidates_outside_population():
    grid = [[0x30] * 156 for _ in range(5)]
    scored = ir.score_record(grid, 3, 0, 70)
    assert set(scored) == {ir.RAW, ir.COK % 1, ir.SUB % 1}


# ---- whole run on the synthetic install -------------------------------------

def test_run_reports_each_candidate_on_synthetic_install(install, tmp_path):
    out = tmp_path / "out"
    assert run_main(install, out) == 1          # block 4 has no paired 8X8D
    man = load_manifest(out)
    assert man["playable"] is False
    assert man["status"] == "hypothesis-comparison-unverified"
    cand = man["comparison"]["all_applicable"]["candidates"]
    # Block 2 (k=1) + block 3 (2 records) + block 4 (3 records, unscored).
    # raw population: 6 records; 3 scored (block 2 + block 3 pair).
    assert cand["raw"]["population_records"] == 6
    assert cand["raw"]["scored_records"] == 3
    # raw: block 2 has one 0x80 out of range; block 3 record 1 (0x80) out of range.
    assert cand["raw"]["reasons"]["out-of-range"] == 1 + 780
    # cok-set1 on block 2: 0x30 -> own bank 1 valid; 0x80 -> other set bank 2.
    b2 = [b for b in man["blocks"] if b["walldef"]["block_id"] == 2][0]
    cok1 = b2["records"][0]["by_candidate"][ir.COK % 1]
    assert cok1 == {ir.R_VALID: 779, ir.R_OTHER: 1}


def test_unscored_records_are_counted_not_guessed(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    man = load_manifest(out)
    # Block 4 (k=3) pairs 8X8D 41, 42, 43, none of which exist: three records.
    assert man["paired_8x8d_unavailable"] == {"8x8d-block-missing": 3}
    b4 = [b for b in man["blocks"] if b["walldef"]["block_id"] == 4][0]
    assert all("by_candidate" not in r for r in b4["records"])
    assert man["comparison"]["all_applicable"]["unscored_cells"] == 3 * 780


def test_call_limit_population_is_enforced_in_manifest(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    man = load_manifest(out)
    b3 = [b for b in man["blocks"] if b["walldef"]["block_id"] == 3][0]
    assert b3["permitted_call_sets"] == [1, 2]
    assert ir.COK % 3 not in b3["records"][0]["by_candidate"]


def test_census_is_provenance_only_and_does_not_change_counts(install, tmp_path):
    lp = tmp_path / "por_loadpieces.json"
    lp.write_text(json.dumps(census([
        occ("ECL1.DAX", 0, 2, {"1": "load-walldef-block-2"})])), encoding="utf-8")
    a, b = tmp_path / "a", tmp_path / "b"
    run_main(install, a)
    run_main(install, b, "--loadpieces", str(lp))
    ma, mb = load_manifest(a), load_manifest(b)
    for key in ("all_applicable", "single_record_blocks"):
        for cid in ir.CANDIDATE_IDS:
            ca = ma["comparison"][key]["candidates"][cid]
            cb = mb["comparison"][key]["candidates"][cid]
            assert ca["valid"] == cb["valid"]
            assert ca["reasons"] == cb["reasons"]
    assert mb["comparison"]["all_applicable"]["candidates"][ir.COK % 1]["census_linked_records"] == 1
    assert ma["comparison"]["all_applicable"]["candidates"][ir.COK % 1]["census_linked_records"] == 0


def test_census_limit_violation_is_reported_not_enforced(tmp_path, install):
    lp = tmp_path / "por_loadpieces.json"
    # Block 3 has k=2; a census claim of set 3 breaks S + k <= 4.
    lp.write_text(json.dumps(census([
        occ("ECL1.DAX", 0, 3, {"3": "load-walldef-block-3"})])), encoding="utf-8")
    out = tmp_path / "out"
    run_main(install, out, "--loadpieces", str(lp))
    man = load_manifest(out)
    assert man["census_call_limit"] == {"entries": 1, "violations": 1}


def test_wrong_census_schema_is_refused(install, tmp_path):
    lp = tmp_path / "bad.json"
    lp.write_text(json.dumps({"schema": "openua.other", "load_pieces": []}), encoding="utf-8")
    assert run_main(install, tmp_path / "out", "--loadpieces", str(lp)) == 2


def test_report_has_no_winner_and_names_limits(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    text = (out / "por_index_relation_report.md").read_text(encoding="utf-8")
    assert "HYPOTHESIS-COMPARISON-UNVERIFIED" in text
    assert "no candidate is selected" in text.lower()
    assert "## Limits" in text and "## Next evidence needed" in text


def test_no_preview_images_are_written(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    assert sorted(p.name for p in out.iterdir()) == [
        "por_index_relation.json", "por_index_relation_report.md"]


# ---- determinism, immutability, path hygiene, refusals ----------------------

def test_output_is_deterministic(install, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    run_main(install, a)
    run_main(install, b)
    assert _tree_bytes(a) == _tree_bytes(b)


def test_source_bytes_unchanged_by_run(install, tmp_path):
    before = _tree_bytes(install)
    run_main(install, tmp_path / "out")
    assert _tree_bytes(install) == before


def test_no_absolute_paths_in_outputs(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    text = (out / "por_index_relation.json").read_text(encoding="utf-8")
    text += (out / "por_index_relation_report.md").read_text(encoding="utf-8")
    assert str(install) not in text
    assert str(tmp_path) not in text
    assert "C:" not in text and "/tmp" not in text


def test_refuses_output_inside_source(install):
    assert run_main(install, install / "sub") == 2


def test_refuses_repo_output_outside_data():
    target = REPO_ROOT / "tests" / "should-not-exist"
    assert run_main(REPO_ROOT / "tests", target) == 2
    assert not target.exists()


def test_missing_install_is_refused(tmp_path):
    assert run_main(tmp_path / "nope", tmp_path / "out") == 2


# ---- optional retail anchor (skipped unless a user install is named) --------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="set OPENUA_POR_INSTALL to a user-supplied PoR install")
def test_retail_anchor_raw_matches_candidate_tool(tmp_path):
    out = tmp_path / "retail"
    ir.main(["--install", RETAIL, "-o", str(out)])
    man = load_manifest(out)
    raw = man["comparison"]["all_applicable"]["candidates"]["raw"]
    assert raw["scored_cells"] == 31980
    assert raw["reasons"]["out-of-range"] == 8071
