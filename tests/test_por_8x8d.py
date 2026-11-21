"""Tests for tools/por_8x8d.py (Pool of Radiance 8X8D block check, slice 5).

All fixtures are synthetic and written to pytest's tmp_path. No retail data is
needed. The one retail anchor test is skipped unless OPENUA_POR_INSTALL is set.

These pin the format check and the palette-index decode. They do not prove that
any 8X8D tile matches a PoR screen, and they bind nothing to a WALLDEF slot.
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
import por_8x8d as p8  # noqa: E402


# ---- synthetic writers (test-only) -----------------------------------------

def literal_rle(data: bytes) -> bytes:
    """Signed-byte RLE with literal runs only: control c < 0x80 copies c+1 bytes."""
    out = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def std_block(count, pixels=None, height=8, width_div8=1, x=0, y=0,
              field9=b"\x00\x11\x22\x12\x00\x21\x20\x33"):
    """A standard-frame 8X8D block: 17-byte header, then count*32 pixel bytes."""
    if pixels is None:
        pixels = bytes(count * 32)
    head = struct.pack("<HHHH", height, width_div8, x, y) + bytes((count,)) + field9
    return head + pixels


def make_dax(blocks):
    """blocks: list of (block_id, raw_bytes, comp_override_or_None)."""
    comps = []
    for bid, raw, comp_override in blocks:
        comps.append((bid, raw, comp_override if comp_override is not None
                      else literal_rle(raw)))
    toc = bytearray()
    data = bytearray()
    for bid, raw, comp in comps:
        toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def pixel_pattern(count):
    """Packed pixels whose palette indices are (tile + x + y) % 16, so the
    decode order is checkable. High nibble = left pixel."""
    out = bytearray()
    for t in range(count):
        for y in range(8):
            for xb in range(4):
                left = (t + 2 * xb + y) % 16
                right = (t + 2 * xb + 1 + y) % 16
                out.append((left << 4) | right)
    return bytes(out)


def write_archive(tmp_path, name, data):
    """Archives live in tmp_path/src so outputs under tmp_path are outside the source."""
    src = tmp_path / "src"
    src.mkdir(exist_ok=True)
    path = src / name
    path.write_bytes(data)
    return path


# ---- format check ----------------------------------------------------------

def test_standard_block_accepted():
    hdr, reasons = p8.check_block(std_block(3))
    assert reasons == []
    assert hdr["item_count"] == 3
    assert hdr["height"] == 8 and hdr["width_div8"] == 1
    assert hdr["field_9_hex"] == "0011221200212033"


def test_length_is_exact_17_plus_32_per_tile():
    raw = std_block(5)
    assert len(raw) == 17 + 5 * 32
    _, reasons = p8.check_block(raw)
    assert reasons == []


@pytest.mark.parametrize("extra", [1, -1])
def test_length_mismatch_rejected(extra):
    raw = std_block(4)
    if extra > 0:
        raw += b"\x00"
    else:
        raw = raw[:-1]
    _, reasons = p8.check_block(raw)
    assert reasons == [p8.R_LENGTH]


def test_wrong_height_rejected_like_retail_block_201():
    # Retail 8X8D1 block 201 reads height 0xFDFF (65023): not an 8-row tile.
    raw = std_block(15, height=0xFDFF, width_div8=0xF5C5)
    _, reasons = p8.check_block(raw)
    assert p8.R_HEIGHT in reasons and p8.R_WIDTH in reasons


def test_width_not_one_rejected():
    _, reasons = p8.check_block(std_block(2, width_div8=2, pixels=bytes(2 * 32)))
    assert reasons == [p8.R_WIDTH]


def test_nonzero_placement_rejected():
    _, reasons = p8.check_block(std_block(2, x=8))
    assert reasons == [p8.R_PLACEMENT]
    _, reasons = p8.check_block(std_block(2, y=1))
    assert reasons == [p8.R_PLACEMENT]


def test_zero_item_count_rejected():
    raw = std_block(0)
    _, reasons = p8.check_block(raw)
    assert reasons == [p8.R_ZERO_COUNT]


def test_short_block_rejected():
    hdr, reasons = p8.check_block(b"\x08\x00\x01\x00")
    assert hdr is None and reasons == [p8.R_SHORT_HEADER]


def test_all_failures_reported_together():
    raw = std_block(2, height=7, width_div8=3, x=1, pixels=bytes(10))
    _, reasons = p8.check_block(raw)
    assert set(reasons) == {p8.R_HEIGHT, p8.R_WIDTH, p8.R_PLACEMENT, p8.R_LENGTH}


# ---- decode ----------------------------------------------------------------

def test_decode_nibble_order_and_tile_layout():
    count = 2
    raw = std_block(count, pixels=pixel_pattern(count))
    idx = p8.decode_tiles(raw, count)
    assert len(idx) == count * 64
    for t in range(count):
        for y in range(8):
            for x in range(8):
                expect = (t + x + y) % 16
                assert idx[t * 64 + y * 8 + x] == expect, (t, y, x)


def test_decode_high_nibble_is_left_pixel():
    raw = std_block(1, pixels=bytes([0xA5]) + bytes(31))
    idx = p8.decode_tiles(raw, 1)
    assert idx[0] == 0xA and idx[1] == 0x5


def test_index_values_stay_in_nibble_range():
    raw = std_block(3, pixels=bytes(range(96)))
    idx = p8.decode_tiles(raw, 3)
    assert max(idx) <= 15


def test_preview_png_signature_and_dimensions():
    count = 12
    idx = p8.decode_tiles(std_block(count, pixels=pixel_pattern(count)), count)
    png = p8.render_preview(idx, count)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    cols = p8.PREVIEW_COLUMNS
    rows = (count + cols - 1) // cols
    cell = 8 * p8.PREVIEW_SCALE + p8.PREVIEW_GAP
    assert w == cols * cell + p8.PREVIEW_GAP
    assert h == rows * cell + p8.PREVIEW_GAP


# ---- archive and output ----------------------------------------------------

def _build_mixed_archive(tmp_path):
    good = std_block(3, pixels=pixel_pattern(3))
    bad_len = std_block(3)[:-1]
    bad_h = std_block(2, height=0xFDFF)
    data = make_dax([(1, good, None), (2, bad_len, None), (3, bad_h, None)])
    return write_archive(tmp_path, "8X8D1.DAX", data)


def test_scan_classifies_blocks_and_writes_only_passing(tmp_path):
    _build_mixed_archive(tmp_path)
    res = p8.scan(tmp_path / "src", tmp_path / "out", (1,), want_png=True)
    blocks = res["archives"][0]["blocks"]
    by_id = {b["block_id"]: b for b in blocks}
    assert by_id[1]["status"] == "ok" and by_id[1]["tile_count"] == 3
    assert by_id[2]["status"] == "unsupported" and by_id[2]["reasons"] == [p8.R_LENGTH]
    assert by_id[3]["status"] == "unsupported" and p8.R_HEIGHT in by_id[3]["reasons"]
    files = sorted(os.listdir(tmp_path / "out" / "blocks"))
    assert sorted(files) == ["8X8D1_t00_b001.idx", "8X8D1_t00_b001.png"], files


def test_scan_summary_and_exit_codes(tmp_path):
    _build_mixed_archive(tmp_path)
    res = p8.scan(tmp_path / "src", None, (1,), want_png=False)
    s = p8.summarize(res)
    assert s["blocks"] == 3 and s["ok"] == 1 and s["unsupported"] == 2 and s["error"] == 0
    assert s["tiles"] == 3
    # unsupported-only archive: exit 0 (expected finding, not an error)
    rc = p8.main(["--install", str(tmp_path / "src"), "-o", str(tmp_path / "out0"),
                  "--area", "1", "--no-png"])
    assert rc == 0


def test_rle_failure_is_error_exit_1(tmp_path):
    raw = std_block(2)
    bad_comp = b"\x10\x00"  # literal run claims 17 bytes, only 1 present
    data = make_dax([(1, raw, bad_comp)])
    write_archive(tmp_path, "8X8D1.DAX", data)
    rc = p8.main(["--install", str(tmp_path / "src"), "-o", str(tmp_path / "out1"),
                  "--area", "1", "--no-png"])
    assert rc == 1
    manifest = json.loads((tmp_path / "out1" / "8x8d_manifest.json").read_text("utf-8"))
    assert manifest["summary"]["error"] == 1


def test_absent_archive_is_error_exit_1(tmp_path):
    write_archive(tmp_path, "8X8D1.DAX", make_dax([(1, std_block(1), None)]))
    rc = p8.main(["--install", str(tmp_path / "src"), "-o", str(tmp_path / "out2"),
                  "--area", "1", "--area", "2", "--no-png"])
    assert rc == 1
    manifest = json.loads((tmp_path / "out2" / "8x8d_manifest.json").read_text("utf-8"))
    statuses = {a["file"]: a["status"] for a in manifest["archives"]}
    assert statuses["8X8D2.DAX"] == "absent"


def test_output_inside_source_refused(tmp_path):
    write_archive(tmp_path, "8X8D1.DAX", make_dax([(1, std_block(1), None)]))
    rc = p8.main(["--install", str(tmp_path / "src"), "-o", str(tmp_path / "src" / "inside"),
                  "--area", "1"])
    assert rc == 2
    assert not (tmp_path / "src" / "inside").exists()


def test_source_folder_must_exist(tmp_path):
    rc = p8.main(["--install", str(tmp_path / "missing"), "-o", str(tmp_path / "o")])
    assert rc == 2


def test_deterministic_output_and_no_absolute_paths(tmp_path):
    _build_mixed_archive(tmp_path)
    a = tmp_path / "runA"
    b = tmp_path / "runB"
    assert p8.main(["--install", str(tmp_path / "src"), "-o", str(a), "--area", "1"]) == 0
    assert p8.main(["--install", str(tmp_path / "src"), "-o", str(b), "--area", "1"]) == 0
    for rel in ("8x8d_manifest.json", "8x8d_report.md",
                "blocks/8X8D1_t00_b001.idx", "blocks/8X8D1_t00_b001.png"):
        assert (a / rel).read_bytes() == (b / rel).read_bytes(), rel
    text = (a / "8x8d_manifest.json").read_text("utf-8")
    assert str(tmp_path) not in text
    assert "playable" in text and '"playable": false' in text


def test_source_bytes_unchanged_by_scan(tmp_path):
    arc = _build_mixed_archive(tmp_path)
    before = hashlib.sha256(arc.read_bytes()).hexdigest()
    p8.main(["--install", str(tmp_path / "src"), "-o", str(tmp_path / "outS"), "--area", "1"])
    assert hashlib.sha256(arc.read_bytes()).hexdigest() == before


def test_unlisted_output_files_are_preserved_on_rerun(tmp_path):
    out = tmp_path / "outR"
    write_archive(tmp_path, "8X8D1.DAX", make_dax([(1, std_block(2), None)]))
    p8.main(["--install", str(tmp_path / "src"), "-o", str(out), "--area", "1"])
    (out / "blocks" / "stale_leftover.idx").write_bytes(b"x")
    p8.main(["--install", str(tmp_path / "src"), "-o", str(out), "--area", "1"])
    assert (out / "blocks" / "stale_leftover.idx").read_bytes() == b"x"


# ---- retail anchor (opt-in) ------------------------------------------------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="set OPENUA_POR_INSTALL to the PoR POOLRAD folder")
def test_retail_anchor_counts():
    res = p8.scan(Path(RETAIL), None, p8.DEFAULT_AREAS, want_png=False)
    s = p8.summarize(res)
    assert s["error"] == 0
    assert s["blocks"] == 45 and s["ok"] == 44 and s["unsupported"] == 1
    assert s["tiles"] == 3016
    bad = [(u["file"], u["block_id"]) for u in s["unsupported_list"]]
    assert bad == [("8X8D1.DAX", 201)]
