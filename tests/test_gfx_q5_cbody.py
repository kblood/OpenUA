"""Tests for tools/gfx_q5_cbody.py (G-ART wave 2, T-Q5: party-icon CBODY, static, read only).

Synthetic cases build tiny files under tmp_path. The real-install case reads the FRUA and PoR CBODY
files named by OPENUA_FRUA_DOS / OPENUA_POR_INSTALL and SKIPS when they are absent. Outputs go only
to tmp_path; main() refuses any output outside the repository's data folder.
"""
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_q5_cbody as q5  # noqa: E402

FRUA_ROOT = os.environ.get("OPENUA_FRUA_DOS", "G:/Games/Unlimited Adventures")
POR_ROOT = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance")


def planarize(px, w, rows):
    """Test-side inverse of q5.modex_to_linear (same plane-major rule as tools/art_convert.py)."""
    out = bytearray(w * rows)
    k = 0
    for p in range(4):
        for y in range(rows):
            for x in range(p, w, 4):
                out[k] = px[y * w + x]
                k += 1
    return bytes(out)


def test_modex_roundtrip_small():
    w, h = 8, 3
    px = bytes((i * 7) % 256 for i in range(w * h))
    assert q5.modex_to_linear(planarize(px, w, h), w, h) == px


def test_modex_rejects_wrong_size():
    with pytest.raises(q5.BadFile):
        q5.modex_to_linear(b"\0" * 10, 8, 3)


def test_nibbles_high_first():
    # one row of 4 pixels in 2 bytes: 0x12 0x34 -> 1,2,3,4
    assert q5.nibbles_to_linear(bytes([0x12, 0x34]), 4, 1) == bytes([1, 2, 3, 4])


def test_rle_literal_and_repeat():
    # 0x01 -> literal of 2 bytes (aa bb); 0xFD -> repeat next byte 256-0xFD = 3 times (cc)
    comp = bytes([0x01, 0xAA, 0xBB, 0xFD, 0xCC])
    assert q5.rle_decode(comp, 5) == bytes([0xAA, 0xBB, 0xCC, 0xCC, 0xCC])


def test_rle_wrong_raw_size_refused():
    with pytest.raises(q5.BadFile):
        q5.rle_decode(bytes([0x01, 0xAA, 0xBB]), 3)


def test_mask_iou_basic():
    a = bytes([0, 1, 1, 0])
    b = bytes([0, 1, 0, 0])
    assert q5.mask_iou(a, b) == pytest.approx(0.5)
    # FRUA transparency is 255, PoR is 0: same opaque shape gives IoU 1.0
    assert q5.mask_iou(bytes([255, 3, 3]), bytes([0, 9, 9]), q5.FRUA_TRANSPARENT,
                       q5.POR_TRANSPARENT) == pytest.approx(1.0)


def _tlb_bytes(images):
    """Magic-1 TILE: ptr0 = id table, ptr1 = colour table, ptr2.. = images."""
    ids = [(0, 2), (128, 3)][:len(images)]
    id_tab = struct.pack("<H", len(ids)) + b"".join(struct.pack("<HH", i, p) for i, p in ids)
    colour = struct.pack("<HHHBB", 1, 0, 1, 0, 0x18) + bytes([1, 2, 3])
    blobs = [id_tab, colour] + images
    count = len(blobs)  # stored count = number of items (pointers = count + 1)
    head = 16 + 4 * (count + 1)
    ptrs = []
    pos = head
    for b in blobs:
        ptrs.append(pos)
        pos += len(b)
    ptrs.append(pos)
    hdr = bytearray(16)
    hdr[0:4] = b"HLIB"
    struct.pack_into("<I", hdr, 4, pos)
    struct.pack_into("<H", hdr, 8, count)
    hdr[11] = 1
    hdr[12:16] = b"TILE"
    return bytes(hdr) + struct.pack("<%dI" % (count + 1), *ptrs) + b"".join(blobs)


def _image24_method21(seed):
    px = bytes((seed + i) % 256 for i in range(24 * 24))
    return struct.pack("<Hhh", 24, 0, 0) + bytes([24 // 4, 21]) + planarize(px, 24, 24), px


def test_tlb_synthetic_decodes_images():
    img0, px0 = _image24_method21(3)
    img1, px1 = _image24_method21(9)
    data = _tlb_bytes([img0, img1])
    tlb = q5.parse_tlb(data)
    assert tlb["count"] == 4 and tlb["pointers"] == 5
    assert [e["id"] for e in tlb["id_table"]] == [0, 128]
    assert tlb["colour"]["first"] == 0 and tlb["colour"]["count"] == 1
    assert len(tlb["images"]) == 2
    dec = q5.decode_tlb_image(data, tlb["images"][0])
    assert dec["kind"] == "single" and dec["width"] == 24 and dec["height"] == 24
    assert dec["grids"][0] == px0


def test_tlb_refuses_bad_tag():
    data = bytearray(_tlb_bytes([_image24_method21(1)[0]]))
    data[12:16] = b"HLIB"
    with pytest.raises(q5.BadFile):
        q5.parse_tlb(bytes(data))


def _dax_bytes(blocks):
    """DAX: u16 TOC size (9 per entry), entries (id, u32 offset, u16 raw, u16 comp), data."""
    toc = b""
    data = b""
    for bid, raw_blob in blocks:
        comp = bytes([len(raw_blob) - 1]) + raw_blob  # one literal run covers the whole block
        toc += struct.pack("<BIHH", bid, len(data), len(raw_blob), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + toc + data


def test_dax_synthetic_block_decodes():
    # 17-byte frame header: height 2, width_div8 1 (width 8), x 0, y 0, count 1, 8 filler bytes
    header = struct.pack("<HHHH", 2, 1, 0, 0) + bytes([1]) + bytes(8)
    pix = bytes([0x12, 0x34, 0x56, 0x78, 0x9A, 0xBC, 0xDE, 0xF0])  # 8 px wide, 2 rows, 4bpp
    raw = header + pix
    data = _dax_bytes([(5, raw)])
    entries = q5.parse_dax(data)
    assert entries[0]["block_id"] == 5 and entries[0]["blob"] == raw
    blk = q5.decode_por_block(entries[0]["blob"])
    assert blk["width"] == 8 and blk["height"] == 2
    assert blk["grid"] == bytes(range(1, 9)) + bytes([9, 10, 11, 12, 13, 14, 15, 0])


def test_dax_rejects_bad_toc():
    with pytest.raises(q5.BadFile):
        q5.parse_dax(struct.pack("<H", 8) + b"\0" * 20)


def test_main_refuses_output_outside_data(tmp_path, capsys):
    rc = q5.main(["--frua", str(tmp_path / "x.tlb"), "--por", str(tmp_path / "y.dax"),
                  "--out", str(tmp_path / "out")])
    assert rc == 2
    assert "refused" in capsys.readouterr().err


def test_real_install_counts(tmp_path):
    frua = Path(FRUA_ROOT) / "DISK3" / "CBODY.TLB"
    por = Path(POR_ROOT) / "POOLRAD" / "CBODY.DAX"
    if not (frua.is_file() and por.is_file()):
        pytest.skip("CBODY.TLB / CBODY.DAX not found under the install roots")
    rep = q5.run(frua, por, tmp_path)
    f, p, c = rep["frua"], rep["por"], rep["coverage"]
    # FRUA (MEAS): header count 100 = 2 table slots + 98 images; ids 0-48 and 128-176
    assert f["count_field"] == 100 and f["images"] == 98 and f["id_table_entries"] == 98
    assert len(f["ids_below_128"]) == 49 and len(f["ids_128_up"]) == 49
    assert f["colour_table"]["first"] == 96 and f["colour_table"]["count"] == 48
    assert set(f["widths"]) == {"24"} and set(f["heights"]) == {"24"}
    # PoR (MEAS): 128 blocks, all compressed, all decode to 24x24
    assert p["blocks"] == 128 and p["blocks_ok"] == 128 and p["block_errors"] == []
    assert p["raw_neq_comp"] == 128
    # Mapping covers all 128 PoR rows and the 100 FRUA slots (mapping is HYPOTHESIS)
    assert c["por_rows"] == 128
    assert c["por_mapped"] + c["por_dropped_candidates"] == 128
    assert c["frua_slots"] == 100 and c["frua_images"] == 98
    assert (tmp_path / "report.json").is_file() and (tmp_path / "mapping.csv").is_file()
