"""Tests for tools/por_wall_candidates.py (Pool of Radiance WALLDEF candidate
previews under the CoK pairing hypothesis, slice 6).

All fixtures are synthetic and written to pytest's tmp_path. No retail data is
read. The DAX container layout follows tests/test_por_walls.py; the literal-only
RLE writer below is test-only.

These pin the tool's behaviour: pairing arithmetic, index validation, error
codes, provenance, determinism and source immutability. They do not prove that
any PoR WALLDEF index draws the intended tile.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_wall_candidates as pc  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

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
    """8X8D standard frame. Tile t is uniform palette index t % 16."""
    tiles = b"".join(bytes([((t % 16) << 4) | (t % 16)]) * 32 for t in range(n_tiles))
    return struct.pack("<HHHH", height, 1, 0, 0) + bytes([n_tiles]) + bytes(8) + tiles


def walldef_record(value_at=None, fill=0):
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


def occ(archive, toc, block, set_to_label, two_set=None, offset=122):
    return {"archive": archive, "toc_index": toc, "block_id": block,
            "framing": "conservative", "instruction_offset": offset,
            "hypothesis": {"sets_if_normal_three_set": set_to_label,
                           "sets_if_two_set": two_set or {}}}


@pytest.fixture
def install(tmp_path):
    """POOL folder with WALLDEF1 (blocks 2 k=1; 3 k=2; 4 bad length) and
    8X8D1 (block 2 with 3 tiles, block 31 with 5 tiles; no 32)."""
    folder = tmp_path / "POOL"
    folder.mkdir()
    # block 2, one record: all 1 (in range for N=3) except one cell = 9 (out of range)
    rec2 = walldef_record(value_at={(0, 0): 9}, fill=1)
    # block 3, two records: record 0 all zero, record 1 all 1
    rec3a = walldef_record(fill=0)
    rec3b = walldef_record(fill=1)
    write(folder / "WALLDEF1.DAX", make_dax([
        (2, rec2), (3, rec3a + rec3b), (4, b"\x00" * 700)]))
    write(folder / "8X8D1.DAX", make_dax([
        (2, tile_block(3)), (31, tile_block(5))]))
    return folder


def run_main(install, out, *extra):
    argv = ["--install", str(install), "-o", str(out)] + list(extra)
    return pc.main(argv)


def load_manifest(out):
    return json.loads((out / "por_wall_candidates.json").read_text(encoding="utf-8"))


# ---- pairing and index arithmetic -------------------------------------------

def test_pairing_rule_k1_and_multi_record():
    assert pc.paired_8x8d_ids(7, 1) == [7]
    assert pc.paired_8x8d_ids(2, 3) == [21, 22, 23]
    assert pc.paired_8x8d_ids(0, 3) == [1, 2, 3]
    assert pc.paired_8x8d_ids(24, 2) == [241, 242]
    assert pc.paired_8x8d_ids(5, 0) == []


def test_walldef_decode_splits_records_and_rows():
    rec0 = walldef_record(value_at={(4, 155): 7}, fill=0)
    rec1 = walldef_record(fill=2)
    records = pc.split_records(rec0 + rec1)
    assert len(records) == 2
    assert len(records[0]) == 5 and all(len(row) == 156 for row in records[0])
    assert records[0][4][155] == 7
    assert records[1][0][0] == 2


def test_value_stats_counts_out_of_range_and_never_indexes():
    grid = [[0] * 156 for _ in range(5)]
    grid[0][0] = 2          # in range for N = 3
    grid[1][0] = 3          # first out-of-range value for N = 3
    grid[2][5] = 200        # far out of range
    grid[2][6] = 200
    s = pc.value_stats(grid, 3)
    assert s["requested"] == 780
    assert s["out_of_range"] == 3
    assert s["in_range"] == 777
    assert s["out_of_range_values"] == {"200": 2, "3": 1}
    assert s["rows"][2]["out_of_range"] == 2
    assert s["rows"][2]["max"] == 200


def test_render_is_png_with_facet_grid_dimensions():
    indices = bytes(3 * 64)
    grid = [[0] * 156 for _ in range(5)]
    grid[0][0] = 9
    png = pc.render_candidate(indices, 3, grid)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", png[16:24])
    assert width == 156 * (8 * pc.PREVIEW_SCALE + pc.PREVIEW_GAP) + pc.PREVIEW_GAP
    assert height == 5 * (8 * pc.PREVIEW_SCALE + pc.PREVIEW_GAP) + pc.PREVIEW_GAP


# ---- synthetic end-to-end run ---------------------------------------------

def test_candidates_pairing_validation_and_missing_block(install, tmp_path):
    out = tmp_path / "out"
    rc = run_main(install, out)
    assert rc == 1   # the 8X8D for WALLDEF block 3 record 1 (block 32) is missing; block 4 is bad
    man = load_manifest(out)
    by_id = {c["id"]: c for c in man["candidates"]}
    assert set(by_id) == {"a1-t00-b002-r0", "a1-t01-b003-r0", "a1-t01-b003-r1"}

    c2 = by_id["a1-t00-b002-r0"]
    assert c2["paired_8x8d"]["block_id"] == 2
    assert c2["status"] == "preview-written-with-out-of-range"
    assert c2["tile_validation"]["out_of_range"] == 1
    assert c2["tile_validation"]["out_of_range_values"] == {"9": 1}
    assert c2["preview_file"] == "candidates/a1-t00-b002-r0.png"

    c3a = by_id["a1-t01-b003-r0"]
    assert c3a["paired_8x8d"]["block_id"] == 31
    assert c3a["status"] == "preview-written"
    assert c3a["tile_validation"]["out_of_range"] == 0

    c3b = by_id["a1-t01-b003-r1"]
    assert c3b["paired_8x8d"]["block_id"] == 32
    assert c3b["status"] == "no-preview"
    assert c3b["error"] == "8x8d-block-missing"
    assert c3b["preview_file"] is None

    assert man["summary"]["error_codes"] == {"8x8d-block-missing": 1}
    # only the two previewable candidates are validated; the missing-8X8D one is not
    assert man["summary"]["requested_indices"] == 780 * 2
    assert man["summary"]["out_of_range_indices"] == 1
    assert man["playable"] is False
    assert man["status"] == "hypothesis-unverified"


def test_bad_length_walldef_block_is_a_diagnostic_not_a_candidate(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    man = load_manifest(out)
    codes = [d["code"] for d in man["diagnostics"]]
    assert "walldef-block-error" in codes
    assert all(c["walldef"]["block_id"] != 4 for c in man["candidates"])


def test_only_written_pngs_are_listed_and_exist(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    names = sorted(p.name for p in (out / "candidates").iterdir())
    assert names == ["a1-t00-b002-r0.png", "a1-t01-b003-r0.png"]


def test_absent_8x8d_archive_is_recorded_per_candidate(tmp_path):
    folder = tmp_path / "POOL"
    folder.mkdir()
    write(folder / "WALLDEF1.DAX", make_dax([(2, walldef_record(fill=1))]))
    out = tmp_path / "out"
    rc = run_main(folder, out)
    assert rc == 1
    man = load_manifest(out)
    assert man["candidates"][0]["error"] == "8x8d-archive-absent"
    assert man["candidates"][0]["status"] == "no-preview"
    assert not (out / "candidates").exists()


def test_ambiguous_and_unsupported_8x8d_blocks_are_named(tmp_path):
    folder = tmp_path / "POOL"
    folder.mkdir()
    write(folder / "WALLDEF1.DAX", make_dax([(2, walldef_record(fill=1)),
                                            (3, walldef_record(fill=0)) ]))
    # two 8X8D entries with id 2 (ambiguous); id 3 is wrong height (unsupported)
    write(folder / "8X8D1.DAX", make_dax([(2, tile_block(3)), (2, tile_block(3)),
                                          (3, tile_block(3, height=16))]))
    out = tmp_path / "out"
    run_main(folder, out)
    man = load_manifest(out)
    by_id = {c["id"]: c for c in man["candidates"]}
    assert by_id["a1-t00-b002-r0"]["error"] == "8x8d-block-ambiguous"
    assert by_id["a1-t01-b003-r0"]["error"] == "8x8d-block-unsupported"
    assert by_id["a1-t01-b003-r0"]["paired_8x8d"]["status"] == "8x8d-block-unsupported"


def test_shared_8x8d_reference_is_reported_not_resolved(tmp_path):
    folder = tmp_path / "POOL"
    folder.mkdir()
    # block 0 with 3 records pairs with 8X8D 1, 2, 3; block 1 (k=1) pairs with 8X8D 1
    write(folder / "WALLDEF1.DAX", make_dax([(0, walldef_record() * 3), (1, walldef_record())]))
    write(folder / "8X8D1.DAX", make_dax([(1, tile_block(2)), (2, tile_block(2)),
                                          (3, tile_block(2))]))
    out = tmp_path / "out"
    run_main(folder, out)
    man = load_manifest(out)
    by_id = {c["id"]: c for c in man["candidates"]}
    assert by_id["a1-t01-b001-r0"]["paired_8x8d"]["shared_with"] == ["a1-t00-b000-r0"]
    assert by_id["a1-t00-b000-r0"]["paired_8x8d"]["shared_with"] == ["a1-t01-b001-r0"]


# ---- ECL provenance and selection ------------------------------------------

def test_ecl_occurrence_links_same_area_only_and_records_branch(install, tmp_path):
    cfile = tmp_path / "por_loadpieces.json"
    cfile.write_text(json.dumps(census([
        occ("ECL1.DAX", 5, 18, {"1": "load-walldef-block-2", "2": "load-walldef-block-3",
                                "3": "skipped"},
            two_set={"1": "load-walldef-block-2"}),
        occ("ECL2.DAX", 7, 9, {"1": "load-walldef-block-2"}),
    ])), encoding="utf-8")
    out = tmp_path / "out"
    run_main(install, out, "--loadpieces", str(cfile))
    man = load_manifest(out)
    c2 = {c["id"]: c for c in man["candidates"]}["a1-t00-b002-r0"]
    assert c2["source"]["kind"] == "ecl-occurrence"
    occs = c2["source"]["occurrences"]
    assert len(occs) == 2                       # normal-three-set and two-set branches
    assert {o["branch"] for o in occs} == {"normal-three-set", "two-set"}
    assert all(o["ecl_archive"] == "ECL1.DAX" for o in occs)
    assert all(o["status"] == "hypothesis-unverified-for-por" for o in occs)
    assert man["loadpieces_census"]["file"] == "por_loadpieces.json"
    assert len(man["loadpieces_census"]["sha256"]) == 64
    # block 3 is set 2 in ECL1 only under the normal branch; still a link
    c3 = {c["id"]: c for c in man["candidates"]}["a1-t01-b003-r0"]
    assert c3["source"]["kind"] == "ecl-occurrence"


def test_select_ecl_linked_drops_unlinked_candidates(install, tmp_path):
    cfile = tmp_path / "por_loadpieces.json"
    cfile.write_text(json.dumps(census([
        occ("ECL1.DAX", 5, 18, {"1": "load-walldef-block-2"})])), encoding="utf-8")
    out = tmp_path / "out"
    run_main(install, out, "--loadpieces", str(cfile), "--select", "ecl-linked")
    man = load_manifest(out)
    assert [c["id"] for c in man["candidates"]] == ["a1-t00-b002-r0"]


def test_no_census_means_walldef_block_only(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    man = load_manifest(out)
    assert man["loadpieces_census"] is None
    assert all(c["source"]["kind"] == "walldef-block-only" for c in man["candidates"])


def test_wrong_census_schema_is_refused(install, tmp_path):
    cfile = tmp_path / "bad.json"
    cfile.write_text(json.dumps({"schema": "something-else"}), encoding="utf-8")
    assert run_main(install, tmp_path / "out", "--loadpieces", str(cfile)) == 2


# ---- determinism, immutability, path hygiene, refusals --------------------

def _tree_bytes(folder):
    return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


def test_output_is_deterministic(install, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    run_main(install, a)
    run_main(install, b)
    assert (a / "por_wall_candidates.json").read_bytes() == (b / "por_wall_candidates.json").read_bytes()
    assert (a / "por_wall_candidates_report.md").read_bytes() == (b / "por_wall_candidates_report.md").read_bytes()
    assert _tree_bytes(a / "candidates") == _tree_bytes(b / "candidates")


def test_source_bytes_unchanged_by_run(install, tmp_path):
    before = _tree_bytes(install)
    run_main(install, tmp_path / "out")
    assert _tree_bytes(install) == before


def test_no_absolute_paths_in_outputs(install, tmp_path):
    out = tmp_path / "out"
    run_main(install, out)
    text = (out / "por_wall_candidates.json").read_text(encoding="utf-8")
    text += (out / "por_wall_candidates_report.md").read_text(encoding="utf-8")
    assert str(install) not in text
    assert str(tmp_path) not in text
    assert "C:" not in text and "/tmp" not in text


def test_refuses_output_inside_source(install, tmp_path):
    assert run_main(install, install / "sub") == 2


def test_refuses_repo_output_outside_data(install):
    assert run_main(install, REPO_ROOT / "tests" / "should-not-exist") == 2
    assert not (REPO_ROOT / "tests" / "should-not-exist").exists()


def test_missing_install_is_refused(tmp_path):
    assert run_main(tmp_path / "nope", tmp_path / "out") == 2


def test_documented_pairing_is_the_only_pairing_used():
    # A WALLDEF block whose documented 8X8D ids are missing must not be
    # re-paired to some other id: the candidate reports the documented id.
    assert pc.paired_8x8d_ids(3, 2) == [31, 32]
    assert pc.paired_8x8d_ids(3, 1) == [3]
