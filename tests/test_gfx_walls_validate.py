"""Tests for tools/gfx_walls_validate.py (G-ART P5b). Synthetic masters are built here; the stock
DISK2/8X8DC.TLB test runs only when the Unlimited Adventures install is present. Run:
    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" python -m pytest tests/test_gfx_walls_validate.py -q"""
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_walls_validate as V  # noqa: E402

DOS = Path(os.environ.get("OPENUA_FRUA_DOS", "G:/Games/Unlimited Adventures"))
STOCK_DC = DOS / "DISK2" / "8X8DC.TLB"


def _piece(w=8, h=8, vofs=0, hofs=0, method=21):
    body = bytes((i * 7) % 16 for i in range(w * h))
    return struct.pack("<HHHBB", h, vofs & 0xFFFF, hofs & 0xFFFF, w // 4, method) + body


def _palette(ncol=37, first=32):
    body = struct.pack("<HHHBB", 1, first, ncol, 0, 24) + bytes(3 * ncol)
    return body + (b"\x00" if len(body) % 2 else b"")


def _set(pieces=47, pal=None, tail_extra=0):
    items = [pal if pal is not None else _palette()] + [_piece() for _ in range(pieces)]
    n = len(items)
    head_len = 16 + 4 * (n + 1)
    ptrs, off = [], head_len
    for it in items:
        ptrs.append(off)
        off += len(it)
    ptrs.append(off + tail_extra)                        # EOF
    total = off + tail_extra
    body = b"".join(items) + b"\x00" * tail_extra
    hdr = b"HLIB" + struct.pack("<IHBB", total, n, 0, 0) + b"TILE"
    return hdr + struct.pack("<%dI" % len(ptrs), *ptrs) + body


def _master(sets):
    """sets: list of (set_id, set_bytes). Pointer 0 is the id table, 1.. are the sets, last is EOF."""
    idt = struct.pack("<H", len(sets)) + b"".join(struct.pack("<HH", sid, k + 1) for k, (sid, _) in enumerate(sets))
    entries = [idt] + [s for _, s in sets]
    n_ptr = len(entries) + 1
    head_len = 16 + 4 * n_ptr
    ptrs, off, body = [], head_len, b""
    for e in entries:
        ptrs.append(off)
        off += len(e)
        body += e
    ptrs.append(off)
    hdr = b"HLIB" + struct.pack("<IH", off, n_ptr - 1) + bytes([0, 1]) + b"HLIB"
    return hdr + struct.pack("<%dI" % len(ptrs), *ptrs) + body


def test_synthetic_master_is_clean():
    rep = V.validate(_master([(14, _set())]))
    assert rep["problems"] == []
    assert rep["ids"] == [14]
    s = rep["sets"][14]
    assert s["items"] == 48
    assert s["max_h"] == 8 and s["max_w"] == 8
    assert s["methods"] == {"21": 47}


def test_bad_eof_pointer_is_reported():
    buf = bytearray(_master([(14, _set())]))
    n = struct.unpack_from("<H", buf, 8)[0] + 1
    struct.pack_into("<I", buf, 16 + 4 * (n - 1), len(buf) - 2)
    probs, _, _ = V.check_master(bytes(buf))
    assert any("EOF pointer" in p for p in probs)


def test_piece_span_mismatch_is_reported():
    bad = bytearray(_set(pieces=47))
    # item 1's header claims width 16 (width/4 byte = 4) but its data is still 8 x 8: the span check fails
    p1 = struct.unpack_from("<I", bad, 16 + 4 * 1)[0]
    bad[p1 + 6] = 4
    probs, _ = V.check_set(bytes(bad), "set 14")
    assert any("span" in p for p in probs), probs


def test_wrong_piece_count_is_reported():
    probs, info = V.check_set(_set(pieces=46), "set 14")
    assert any("48" in p for p in probs)
    assert info["items"] == 47


def test_id_table_pointer_out_of_range_is_reported():
    buf = bytearray(_master([(14, _set())]))
    idt = struct.unpack_from("<I", buf, 16)[0]
    struct.pack_into("<H", buf, idt + 2 + 2, 9)        # set 14's pointer number -> 9 (only 1 set)
    probs, _, _ = V.check_master(bytes(buf))
    assert any("points at pointer" in p for p in probs)


def test_beyond_stock_lists_pieces_larger_than_the_stock_maximum():
    stock = V.validate(_master([(14, _set())]), "stock")
    big = V.validate(_master([(14, _set(pieces=47))]), "build")
    stock["sets"][14]["max_h"] = 4                     # pretend the stock never exceeds height 4
    rows = V.beyond_stock(big, stock)
    assert rows and all("h 8 > stock 4" in r["why"][0] for r in rows)


@pytest.mark.skipif(not STOCK_DC.exists(), reason="stock DISK2/8X8DC.TLB not present")
def test_stock_master_validates_clean():
    rep = V.validate(STOCK_DC.read_bytes(), str(STOCK_DC))
    assert rep["problems"] == []
    assert len(rep["sets"]) == 7
    assert all(s["items"] == 48 for s in rep["sets"].values())
