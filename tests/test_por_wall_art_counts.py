"""Tests for tools/por_wall_art_counts.py (static wall-art counts, Pool of Radiance).

Synthetic fixtures only, written to pytest's tmp_path: a DAX container writer with literal-only
RLE, a Gen1 GEO block, WALLDEF records and 8X8D frames. The real-install test runs only when
OPENUA_POR_INSTALL names the local Pool of Radiance folder (or its POOLRAD subfolder) and is skipped
otherwise. Nothing is written under an install, and no process is spawned.
"""
import io
import json
import os
import struct
import sys
from contextlib import redirect_stdout
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import por_wall_art_counts as pwac  # noqa: E402
import por_view_geo_correlate as pvg  # noqa: E402

ENV = "OPENUA_POR_INSTALL"
RETAIL = os.environ.get(ENV)
needs_retail = pytest.mark.skipif(not RETAIL, reason="set %s to the PoR install" % ENV)


# ---------------------------------------------------------------------------
# Synthetic writers
# ---------------------------------------------------------------------------

def rle_literal(raw: bytes) -> bytes:
    """Signed-byte RLE with literal runs only: control c copies c+1 bytes (c < 0x80)."""
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks) -> bytes:
    """A DAX container: u16 TOC size, 9-byte TOC entries (block id, data offset, raw size,
    comp size), then the contiguous compressed data."""
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = rle_literal(raw)
        toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def gen1_raw(edges) -> bytes:
    """A 1026-byte Gen1 GEO block. `edges` maps (x, y) to (N, E, S, W) slot numbers 0..15.
    Plane 0 holds N (high nibble) and E (low); plane 1 holds S and W. Planes 2 and 3 stay zero."""
    p0 = bytearray(256)
    p1 = bytearray(256)
    for (x, y), (n, e, s, w) in edges.items():
        i = y * 16 + x
        p0[i] = (n << 4) | e
        p1[i] = (s << 4) | w
    return struct.pack("<H", 1024) + bytes(p0) + bytes(p1) + bytes(256) + bytes(256)


def walldef_record(ids) -> bytes:
    """One 780-byte WALLDEF record (5 rows of 156 ids), filled from `ids` and then zero."""
    rec = bytearray(780)
    for i, v in enumerate(ids):
        rec[i] = v
    return bytes(rec)


def tile_frame(count: int) -> bytes:
    """An 8X8D standard frame: height 8, width/8 = 1, zero placement, item count, 8 more header
    bytes, then `count` tiles of 32 packed bytes."""
    head = struct.pack("<HHHH", 8, 1, 0, 0) + bytes((count,)) + bytes(8)
    return head + bytes((i * 7) & 0xFF for i in range(count * 32))


def write_install(root: Path, files: dict) -> Path:
    inst = root / "POOLRAD"
    inst.mkdir(parents=True)
    for name, data in files.items():
        (inst / name).write_bytes(data)
    return inst


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def test_geo_block_slots_counts_each_named_edge_and_skips_zero():
    cells = pwac.pm.decode_gen1_geo(gen1_raw({(0, 0): (3, 0, 3, 0), (1, 0): (0, 5, 0, 5)}))
    counts = pwac.geo_block_slots(cells)
    assert counts[3] == 2          # N and S of cell (0,0)
    assert counts[5] == 2          # E and W of cell (1,0)
    assert 0 not in counts         # slot 0 is no wall
    assert sum(counts.values()) == 4


def test_walldef_record_ids_drop_zero():
    assert pwac.walldef_record_ids(walldef_record([0, 1, 1, 115, 0, 255])) == {1, 115, 255}


def test_pieces_triples_keep_only_literal_triples_and_group_by_framing():
    lit = lambda v: {"class": "literal", "value": v}
    occs = [
        {"framing": "conservative", "operands": [lit(1), lit(3), lit(5)]},
        {"framing": "conservative", "operands": [lit(1), {"class": "non-literal"}, lit(5)]},
        {"framing": "spec-menus", "operands": [lit(127), lit(127), lit(127)]},
        {"framing": "spec-menus", "operands": [lit(127), lit(127), lit(127)]},
    ]
    out = pwac.pieces_triples(occs)
    cons, spec = out["conservative"], out["spec-menus"]
    assert cons["occurrences"] == 2 and cons["non_literal"] == 1
    assert cons["literal_triples"] == [{"ids": [1, 3, 5], "count": 1}]
    assert cons["distinct_walldef_ids"] == [1, 3, 5]
    assert spec["literal_triples"] == [{"ids": [127, 127, 127], "count": 2}]


# ---------------------------------------------------------------------------
# A synthetic install: area 1 only, areas 2..8 absent
# ---------------------------------------------------------------------------

def _synthetic_install(root: Path) -> Path:
    geo = make_dax([(20, gen1_raw({(0, 0): (2, 0, 4, 0)})),
                    (21, gen1_raw({(5, 5): (15, 1, 0, 0)}))])
    walldef = make_dax([
        (1, walldef_record([1, 2, 0, 115])),                       # one record
        (2, walldef_record([9]) + walldef_record([200])),          # two records
        (3, bytes(781)),                                           # not whole records
    ])
    bank = make_dax([
        (1, tile_frame(2)),                                        # good: 2 tiles
        (2, tile_frame(3)[:-5]),                                   # length mismatch
    ])
    return write_install(root, {"GEO1.DAX": geo, "WALLDEF1.DAX": walldef, "8X8D1.DAX": bank})


def test_synthetic_install_counts_one_area(tmp_path):
    inst = _synthetic_install(tmp_path)
    doc = pwac.count_install(inst)
    assert doc["playable"] is False and doc["binds_wall_slot"] is False
    a1 = doc["per_area"]["1"]

    g = a1["geo"]
    assert g["present"] and g["blocks"] == 2 and g["decoded_gen1_blocks"] == 2
    assert g["cells"] == 512
    assert sorted(g["distinct_slots"]) == [1, 2, 4, 15]
    assert g["slot_edge_counts"]["4"] == 1 and g["slot_edge_counts"]["15"] == 1

    w = a1["walldef"]
    assert w["blocks"] == 3 and w["rowed_blocks"] == 2 and w["records"] == 3
    assert w["flagged"] == {"not-whole-records": 1}
    assert w["distinct_nonzero_ids"] == 5          # {1, 2, 115, 9, 200}
    assert w["max_nonzero_id"] == 200

    b = a1["8x8d"]
    assert b["blocks"] == 2 and b["ok_blocks"] == 1 and b["tiles"] == 2
    assert b["flagged"].get("length-mismatch") == 1

    assert doc["per_area"]["2"]["geo"] == {"present": False}
    assert doc["per_area"]["2"]["ecl_pieces"] == {"present": False}
    assert doc["totals"]["walldef_records"] == 3
    assert doc["totals"]["bank_tiles"] == 2


def test_absent_install_is_refused(tmp_path):
    with pytest.raises(pwac.Refusal):
        pwac.count_install(tmp_path / "missing")


def test_main_refuses_json_inside_the_install(tmp_path):
    inst = _synthetic_install(tmp_path)
    target = inst / "counts.json"
    with redirect_stdout(io.StringIO()):
        rc = pwac.main(["--install", str(inst), "--json", str(target)])
    assert rc == 2
    assert not target.exists()


def test_json_output_is_deterministic_and_pathless(tmp_path):
    inst = _synthetic_install(tmp_path)
    first = tmp_path / "out" / "a.json"
    second = tmp_path / "out" / "b.json"
    with redirect_stdout(io.StringIO()):
        assert pwac.main(["--install", str(inst), "--json", str(first)]) == 0
        assert pwac.main(["--install", str(inst), "--json", str(second)]) == 0
    assert first.read_bytes() == second.read_bytes()
    text = first.read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    doc = json.loads(text)
    assert doc["schema"] == "openua.por-wall-art-counts"


# ---------------------------------------------------------------------------
# Real install (skipped without OPENUA_POR_INSTALL)
# ---------------------------------------------------------------------------

@needs_retail
def test_real_install_totals_match_the_catalogue():
    # The catalogue (data/work/por-catalog/catalog.md, 2026-11-20) counts 29 GEO blocks,
    # 38 WALLDEF blocks holding 42 records (32760 / 780), and 45 8X8D blocks.
    inst = Path(RETAIL)
    doc = pwac.count_install(inst)
    geo_blocks = sum(a["geo"]["blocks"] for a in doc["per_area"].values())
    bank_blocks = sum(a["8x8d"]["blocks"] for a in doc["per_area"].values())
    assert geo_blocks == 29
    assert doc["totals"]["walldef_blocks"] == 38
    assert doc["totals"]["walldef_records"] == 42
    assert bank_blocks == 45
    assert doc["totals"]["geo_distinct_wall_slots"] == list(range(1, 16))
