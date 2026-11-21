"""Tests for tools/por_coverage_matrix.py (per-file inventory of a PoR install).

Synthetic fixtures only, written under tmp_path. The real-install test runs only
when the retail folder is present and reads it; it writes nothing under it.
The fixture DAX layout is the one in GoldBox docs/dax-format.md sections 1-2:
2-byte TOC size, 9-byte TOC entries, contiguous data chain, signed-byte RLE.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_coverage_matrix as pcm  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")


# --------------------------------------------------------------------------
# Synthetic fixtures
# --------------------------------------------------------------------------

def rle_literal(raw: bytes) -> bytes:
    """Signed-byte RLE using literal runs only (control = run length - 1)."""
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(items) -> bytes:
    """items: list of (block_id, raw_size, comp_bytes). comp_bytes may be
    deliberately malformed to exercise the per-block failure path."""
    toc = bytearray()
    data = bytearray()
    for bid, raw_size, comp in items:
        toc += struct.pack("<BIHH", bid, len(data), raw_size, len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def good(bid: int, raw: bytes):
    return (bid, len(raw), rle_literal(raw))


def geo_raw(size_field: int = 1024) -> bytes:
    return struct.pack("<H", size_field) + bytes(1024)


def frame_8x8(item_count: int = 1) -> bytes:
    header = struct.pack("<HHHH", 8, 1, 0, 0) + bytes([item_count]) + bytes(8)
    return header + bytes(32 * item_count)


def make_install(root: Path) -> Path:
    inst = root / "POOLRAD"
    inst.mkdir()
    (inst / "GEO1.DAX").write_bytes(make_dax([
        good(20, geo_raw()),           # valid Gen1 GEO block
        good(21, geo_raw(size_field=7)),  # decodes, fails the GEO family check
    ]))
    (inst / "8X8D1.DAX").write_bytes(make_dax([
        good(1, frame_8x8(1)),         # standard 8x8 frame: family check passes
        good(201, b"\x00" * 20),       # decodes, not an 8x8 frame
    ]))
    (inst / "ECL1.DAX").write_bytes(make_dax([good(1, b"ABCDEFGH")]))
    (inst / "WALLDEF1.DAX").write_bytes(make_dax([
        good(1, b"\x11" * 40),
        (3, 10, b"\x09\x01\x02"),      # literal run overruns its block: RLE failure
    ]))
    (inst / "JUNK.DAX").write_bytes(b"\x07\x00garbage-not-a-dax-container")
    (inst / "SAVGAMA.DAT").write_bytes(bytes(range(256)) * 2)
    (inst / "POOL.CFG").write_bytes(b"config line one\r\n")
    (inst / "GAME.OVR").write_bytes(b"\x90" * 64)
    (inst / "START.EXE").write_bytes(b"MZ" + b"\x00" * 62)
    (inst / "CHRDATA1.SAV").write_bytes(b"\x01" * 285)
    (inst / "EMPTY").mkdir()
    sub = inst / "SUB"
    sub.mkdir()
    (sub / "PIC1.DAX").write_bytes(make_dax([good(5, b"\x22" * 16)]))
    deep = sub / "DEEP"
    deep.mkdir()
    (deep / "PIC2.DAX").write_bytes(make_dax([good(5, b"\x22" * 16)]))
    return inst


def tree_digest(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_file():
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest()
        else:
            out[rel] = "<dir>"
    return out


def rows_by_path(doc: dict) -> dict:
    return {r["path"]: r for r in doc["files"]}


# --------------------------------------------------------------------------
# Inventory
# --------------------------------------------------------------------------

def test_inventory_lists_top_level_and_one_subdir_level(tmp_path):
    inst = make_install(tmp_path)
    doc = pcm.build_matrix(inst)
    rows = rows_by_path(doc)
    assert "SUB/PIC1.DAX" in rows
    assert "SUB/DEEP/PIC2.DAX" not in rows
    assert "EMPTY" not in rows  # empty folder contributes no rows, no crash
    assert doc["summary"]["files"] == len(doc["files"]) == 11


def test_kinds_and_sizes_and_sha256(tmp_path):
    inst = make_install(tmp_path)
    rows = rows_by_path(pcm.build_matrix(inst))
    assert rows["GEO1.DAX"]["kind"] == "DAX archive"
    assert rows["SAVGAMA.DAT"]["kind"] == "DAT"
    assert rows["GAME.OVR"]["kind"] == "OVR"
    assert rows["START.EXE"]["kind"] == "EXE"
    assert rows["POOL.CFG"]["kind"] == "CFG"
    assert rows["CHRDATA1.SAV"]["kind"] == "other"
    raw = (inst / "GAME.OVR").read_bytes()
    assert rows["GAME.OVR"]["size"] == len(raw)
    assert rows["GAME.OVR"]["sha256"] == hashlib.sha256(raw).hexdigest()


def test_undecodable_block_is_flagged_and_scan_continues(tmp_path):
    inst = make_install(tmp_path)
    dax = rows_by_path(pcm.build_matrix(inst))["WALLDEF1.DAX"]["dax"]
    assert dax["container_ok"] is True
    assert dax["failing_block_ids"] == [3]
    assert dax["blocks_ok"] == 1
    bad = [b for b in dax["blocks"] if b["block_id"] == 3][0]
    assert bad["decoded"] is False
    assert bad["error"] and "RLE" in bad["error"]
    good_block = [b for b in dax["blocks"] if b["block_id"] == 1][0]
    assert good_block["decoded"] is True and good_block["decoded_size"] == 40


def test_container_failure_is_recorded_not_raised(tmp_path):
    inst = make_install(tmp_path)
    dax = rows_by_path(pcm.build_matrix(inst))["JUNK.DAX"]["dax"]
    assert dax["container_ok"] is False
    assert dax["container_error"]
    assert dax["blocks"] == []


def test_family_checks_use_imported_decoders(tmp_path):
    inst = make_install(tmp_path)
    doc = pcm.build_matrix(inst)
    geo = rows_by_path(doc)["GEO1.DAX"]["dax"]["blocks"]
    assert [b["family_check"]["ok"] for b in geo] == [True, False]
    frame = rows_by_path(doc)["8X8D1.DAX"]["dax"]["blocks"]
    assert frame[0]["family_check"]["ok"] is True
    assert frame[1]["family_check"]["ok"] is False
    assert doc["summary"]["family_checks_failed"] == 2


def test_static_rows_carry_decoder_status_doc_target_milestone(tmp_path):
    inst = make_install(tmp_path)
    rows = rows_by_path(pcm.build_matrix(inst))
    geo = rows["GEO1.DAX"]
    assert (geo["status"], geo["target"], geo["milestone"]) == ("decoded", "geometry", "M4")
    assert geo["status_doc"] == "docs/por-converter.md"
    wall = rows["WALLDEF1.DAX"]
    assert (wall["target"], wall["milestone"]) == ("wall art", "M2")
    assert rows["SAVGAMA.DAT"]["status"] == "hypothesis"
    assert rows["POOL.CFG"]["target"] == "not decided"
    assert rows["SUB/PIC1.DAX"]["target"] == "not decided"
    assert rows["GAME.OVR"]["target"] == "n/a (program code)"


def test_rule_table_is_consistent():
    for rule in pcm.FAMILY_RULES:
        assert rule["status"] in pcm.STATUS_VALUES
        assert rule["milestone"] in pcm.MILESTONES
        assert "verified" not in rule["status"].lower()
        if rule["status"] != "unknown":
            assert rule["status_doc"].startswith("docs/")
            assert (REPO_ROOT / rule["status_doc"]).is_file(), rule["status_doc"]
    assert pcm.FALLBACK_ROW["status"] == "unknown"
    assert pcm.FALLBACK_ROW["target"] == "not decided"


# --------------------------------------------------------------------------
# Read-only and output rules
# --------------------------------------------------------------------------

def test_run_never_modifies_the_install(tmp_path):
    inst = make_install(tmp_path)
    before = tree_digest(inst)
    out = tmp_path / "out"
    pcm.run(inst, out)
    assert tree_digest(inst) == before


def test_refuses_output_inside_install(tmp_path):
    inst = make_install(tmp_path)
    with pytest.raises(PorSourceError):
        pcm.run(inst, inst / "matrix-out")
    assert not (inst / "matrix-out").exists()
    assert pcm.main(["--install", str(inst), "--out", str(inst / "matrix-out")]) == 2


def test_missing_install_is_a_named_refusal(tmp_path, capsys):
    rc = pcm.main(["--install", str(tmp_path / "absent"), "--out", str(tmp_path / "o")])
    assert rc == 2
    assert "install folder not found" in capsys.readouterr().err


def test_outputs_are_json_and_markdown_with_status_line(tmp_path):
    inst = make_install(tmp_path)
    out = tmp_path / "out"
    rc = pcm.main(["--install", str(inst), "--out", str(out)])
    assert rc == 0
    doc = json.loads((out / "por_coverage_matrix.json").read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["status"] == "inventory-only"
    md = (out / "por_coverage_matrix.md").read_text(encoding="utf-8")
    assert "Status: inventory only. playable: false." in md
    assert "| GEO1.DAX |" in md
    assert "| WALLDEF1.DAX |" in md and "| 1/2 | 3 |" in md


def test_output_is_deterministic(tmp_path):
    inst = make_install(tmp_path)
    a = json.dumps(pcm.build_matrix(inst), sort_keys=True)
    b = json.dumps(pcm.build_matrix(inst), sort_keys=True)
    assert a == b


# --------------------------------------------------------------------------
# Real install (skipped when the retail folder is absent)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not REAL_INSTALL.is_dir(),
                    reason="retail PoR install not present at %s" % REAL_INSTALL)
def test_real_install_inventory_read_only(tmp_path):
    before = sorted(p.name for p in REAL_INSTALL.iterdir())
    doc = pcm.run(REAL_INSTALL, tmp_path / "real")
    assert sorted(p.name for p in REAL_INSTALL.iterdir()) == before
    s = doc["summary"]
    assert s["files"] >= 150
    assert s["dax_container_failures"] == 0
    rows = rows_by_path(doc)
    geo_blocks = sum(len(rows["GEO%d.DAX" % n]["dax"]["blocks"]) for n in range(1, 9))
    assert geo_blocks == 29  # the GEO census in docs/por-converter.md
    failing = [(p, b) for p, r in rows.items() if r["dax"]
               for b in r["dax"]["failing_block_ids"]]
    assert failing == []
    checks = [(p, b["block_id"]) for p, r in rows.items() if r["dax"]
              for b in r["dax"]["blocks"]
              if b["family_check"] is not None and not b["family_check"]["ok"]]
    assert checks == [("8X8D1.DAX", 201)]  # docs/por-8x8d-blocks.md, unsupported block
    assert (tmp_path / "real" / "por_coverage_matrix.json").is_file()
