"""Tests for tools/por_geo_manifest.py (GEO TOC enumeration and plan).

Synthetic fixtures for the logic. The retail anchor runs only when the local
install is present and is skipped otherwise. Writers come from test_por_map.py,
so the DAX/GEO layout is the one that file pins.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_geo_manifest as gm  # noqa: E402
import por_map as pm  # noqa: E402
from test_por_map import geo_raw, make_dax, _fixture_cells, rle_encode, _tree_hashes  # noqa: E402

RETAIL = Path("G:/Games/Pool of Radiance")
RETAIL_COUNTS = {1: 3, 2: 3, 3: 2, 4: 3, 5: 5, 6: 3, 7: 4, 8: 6}


def _default_blocks(n):
    """Distinct ids per archive, two or three blocks each, all 1026 bytes."""
    base = 10 * n
    return [(base + k, geo_raw(_fixture_cells)) for k in range(1 + n % 3)]


def make_install(root: Path, blocks_by_geo=None, *, sub="POOLRAD", skip=()) -> Path:
    """GOG-shaped synthetic install with GEO1..GEO8.DAX."""
    install = root / "install"
    folder = install / sub if sub else install
    folder.mkdir(parents=True)
    for n in range(1, 9):
        if n in skip:
            continue
        blocks = (blocks_by_geo or {}).get(n, _default_blocks(n))
        (folder / ("GEO%d.DAX" % n)).write_bytes(make_dax(blocks))
    return install


def run(argv, tmp_path=None):
    return gm.main([str(a) for a in argv])


def _manifest(out: Path) -> dict:
    return json.loads((out / "por_geo_manifest.json").read_text(encoding="utf-8"))


# ---- pure helpers -----------------------------------------------------------

def test_control_profile_envelope_sanity():
    # Writer-envelope data: no 0x7E/0x7F/0x80 controls, max literal 0x7D.
    raw = bytes(range(256)) * 4 + b"\x00" * 300
    prof = gm.control_profile(rle_encode(raw))
    assert prof["probed_controls"] == {"0x7e": 0, "0x7f": 0, "0x80": 0}
    assert prof["max_literal_control"] is not None and prof["max_literal_control"] <= 0x7D
    assert prof["min_repeat_control"] is not None and prof["min_repeat_control"] >= 0x81


def test_control_profile_sees_probed_controls():
    # 0x7F: a 128-byte literal run; 0x80: a 128-byte repeat run.
    lit = bytes([0x7F]) + b"A" * 128
    rep = bytes([0x80, 0x41])
    p1 = gm.control_profile(lit)
    p2 = gm.control_profile(rep)
    assert p1["probed_controls"]["0x7f"] == 1 and p1["max_literal_control"] == 0x7F
    assert p2["probed_controls"]["0x80"] == 1 and p2["min_repeat_control"] == 0x80


def test_control_profile_empty_stream():
    prof = gm.control_profile(b"")
    assert prof["max_literal_control"] is None and prof["min_repeat_control"] is None


def test_parse_test_entry_accepts_and_refuses():
    assert gm.parse_test_entry("13,8,east") == (13, 8, pm.FACINGS["east"])
    assert gm.parse_test_entry(" 0 , 15 , North ") == (0, 15, pm.FACINGS["north"])
    for bad in ("16,0,north", "0,0", "0,0,up", "a,0,north", "-1,0,south"):
        with pytest.raises(gm.PorGeoManifestError):
            gm.parse_test_entry(bad)


# ---- enumeration over synthetic installs -----------------------------------

def test_enumerates_every_toc_block_in_order(tmp_path):
    install = make_install(tmp_path)
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out]) == 0
    m = _manifest(out)
    expect = [(n, k) for n in range(1, 9) for k in range(len(_default_blocks(n)))]
    got = [(b["geo"], b["index"]) for b in m["blocks"]]
    assert got == expect
    assert m["summary"]["blocks_total"] == len(expect)
    assert m["summary"]["blocks_decoded"] == len(expect)
    assert m["scope"] == "all-geo"
    assert m["summary"]["plan_rows"] == len(expect)


def test_plan_entries_are_unresolved_and_no_dsn_written(tmp_path):
    install = make_install(tmp_path)
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out]) == 0
    m = _manifest(out)
    assert m["dsn_batch"]["emitted"] == 0 and m["summary"]["dsn_emitted"] == 0
    for row in m["plan"]["rows"]:
        assert row["plan_status"] == "entry-unresolved"
        assert row["area"] is None
        assert row["entry"] == {"status": "unresolved", "x": None, "y": None,
                                "facing": None, "basis": None}
    assert sorted(p.name for p in out.iterdir()) == [
        "por_geo_manifest.json", "por_geo_manifest_report.md"]


def test_test_entry_marks_every_row_test_only(tmp_path):
    install = make_install(tmp_path)
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out, "--test-entry", "13,8,east"]) == 0
    m = _manifest(out)
    assert m["plan"]["test_entry"] == {"x": 13, "y": 8, "facing": "east"}
    assert m["summary"]["entries_test_only"] == m["summary"]["plan_rows"] > 0
    for row in m["plan"]["rows"]:
        assert row["plan_status"] == "test-entry-only"
        assert row["entry"]["status"] == "test-only"
        assert (row["entry"]["x"], row["entry"]["y"], row["entry"]["facing"]) == (13, 8, "east")
        assert "not recovered" in row["entry"]["basis"]
    assert m["dsn_batch"]["emitted"] == 0


def test_bad_test_entry_is_refused_exit_2(tmp_path, capsys):
    install = make_install(tmp_path)
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out, "--test-entry", "16,0,north"]) == 2
    assert not out.exists()
    assert "out of range" in capsys.readouterr().err


def test_refused_block_is_recorded_and_others_still_decode(tmp_path):
    bad = (99, b"\x00" * 100)                       # not a 1026-byte GEO block
    install = make_install(tmp_path, {2: [(20, geo_raw(_fixture_cells)), bad]})
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out]) == 1
    m = _manifest(out)
    by_key = {b["key"]: b for b in m["blocks"]}
    refused = by_key["geo2-i01-b099"]
    assert refused["status"] == "refused"
    assert "1026" in refused["reason"]
    assert by_key["geo2-i00-b020"]["status"] == "decoded"
    assert m["summary"]["blocks_refused"] == 1
    assert all(r["geo"] != 2 or r["block_id"] != 99 for r in m["plan"]["rows"])
    assert m["archives"][1]["status"] == "ok"


def test_duplicate_block_id_within_archive_is_flagged_and_kept(tmp_path):
    install = make_install(tmp_path, {3: [(14, geo_raw(_fixture_cells)),
                                          (14, geo_raw(_fixture_cells))]})
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out]) == 0
    m = _manifest(out)
    rows = [b for b in m["blocks"] if b["geo"] == 3]
    assert [b["key"] for b in rows] == ["geo3-i00-b014", "geo3-i01-b014"]
    assert all(b["duplicate_block_id"] for b in rows)
    assert m["summary"]["blocks_duplicate_id_within_archive"] == 2


def test_block_id_repeated_across_archives_is_reported(tmp_path):
    install = make_install(tmp_path, {1: [(7, geo_raw(_fixture_cells))],
                                      2: [(7, geo_raw(_fixture_cells))]})
    out = tmp_path / "out"
    run(["--install", install, "-o", out])
    m = _manifest(out)
    assert 7 in m["summary"]["block_ids_repeated_across_archives"]
    assert not any(b["duplicate_block_id"] for b in m["blocks"] if b["geo"] in (1, 2))


def test_container_refusal_is_per_archive_and_run_continues(tmp_path):
    install = make_install(tmp_path)
    # GEO4: TOC word not a multiple of 9 -> container refused.
    (install / "POOLRAD" / "GEO4.DAX").write_bytes(struct.pack("<H", 10) + b"\x00" * 40)
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out]) == 1
    m = _manifest(out)
    arc4 = [a for a in m["archives"] if a["geo"] == 4][0]
    assert arc4["status"] == "refused" and arc4["reason"]
    assert not any(b["geo"] == 4 for b in m["blocks"])
    assert m["summary"]["archives_refused"] == 1
    assert sum(1 for a in m["archives"] if a["status"] == "ok") == 7


def test_missing_archive_is_refused_exit_2(tmp_path, capsys):
    install = make_install(tmp_path, skip=(5,))
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out]) == 2
    assert not out.exists()
    assert "GEO5.DAX" in capsys.readouterr().err


def test_partial_scope_is_labelled(tmp_path):
    install = make_install(tmp_path)
    out = tmp_path / "out"
    assert run(["--install", install, "-o", out, "--geo", "2", "--geo", "5"]) == 0
    m = _manifest(out)
    assert m["scope"] == "partial"
    assert [a["geo"] for a in m["archives"]] == [2, 5]


def test_geo_argument_out_of_range_exit_2(tmp_path):
    install = make_install(tmp_path)
    assert run(["--install", install, "-o", tmp_path / "out", "--geo", "9"]) == 2


def test_output_inside_install_is_refused(tmp_path):
    install = make_install(tmp_path)
    assert run(["--install", install, "-o", install / "out"]) == 2
    assert not (install / "out").exists()


def test_install_is_byte_identical_and_run_is_deterministic(tmp_path):
    install = make_install(tmp_path)
    before = _tree_hashes(install)
    out1, out2 = tmp_path / "o1", tmp_path / "o2"
    assert run(["--install", install, "-o", out1, "--test-entry", "1,2,south"]) == 0
    assert run(["--install", install, "-o", out2, "--test-entry", "1,2,south"]) == 0
    assert _tree_hashes(install) == before
    for name in ("por_geo_manifest.json", "por_geo_manifest_report.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()


def test_manifest_has_no_absolute_paths(tmp_path):
    install = make_install(tmp_path)
    out = tmp_path / "out"
    run(["--install", install, "-o", out])
    text = (out / "por_geo_manifest.json").read_text(encoding="utf-8")
    assert str(tmp_path).replace("\\", "/") not in text
    assert str(tmp_path) not in text
    assert ":\\" not in text and ":/" not in text


def test_decoded_hash_is_the_decoded_block(tmp_path):
    raw = geo_raw(_fixture_cells)
    install = make_install(tmp_path, {1: [(18, raw)]})
    out = tmp_path / "out"
    run(["--install", install, "-o", out])
    row = [b for b in _manifest(out)["blocks"] if b["geo"] == 1][0]
    assert row["decoded_sha256"] == hashlib.sha256(raw).hexdigest()
    assert row["raw_size"] == 1026 and row["status"] == "decoded"


# ---- retail anchor (skipped without the local install) ---------------------

@pytest.mark.skipif(not (RETAIL / "POOLRAD" / "GEO1.DAX").is_file(),
                    reason="retail Pool of Radiance install not present")
def test_retail_anchor_enumerates_29_blocks(tmp_path):
    out = tmp_path / "out"
    assert run(["--install", RETAIL, "-o", out]) == 0
    m = _manifest(out)
    counts = {}
    for b in m["blocks"]:
        counts[b["geo"]] = counts.get(b["geo"], 0) + 1
    assert counts == RETAIL_COUNTS
    assert m["summary"]["blocks_total"] == 29
    assert m["summary"]["blocks_decoded"] == 29
    assert m["summary"]["blocks_duplicate_id_within_archive"] == 0
    assert m["summary"]["block_ids_repeated_across_archives"] == []
    by_key = {b["key"]: b for b in m["blocks"]}
    # Hashes already recorded in docs/por-converter.md (retail check 2026-11-16).
    assert by_key["geo2-i02-b020"]["decoded_sha256"].startswith("8fc67126")
    assert by_key["geo8-i03-b029"]["decoded_sha256"].startswith("e18ececf")
    assert m["dsn_batch"]["emitted"] == 0
