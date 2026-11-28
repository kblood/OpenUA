"""Tests for tools/gfx_title_convert.py: PoR TITLE block 2 -> the DOS whole-file TITLE.TLB (set 1).

Synthetic tests build their own palette, picture and HLIB sub-library (no retail data). The
real-install tests read the stock DOS TITLE.TLB and the PoR TITLE.DAX; they SKIP when those are
absent. Nothing is written to any install.
"""
import os
import random
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import art_convert as ac  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_title_convert as gtc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

_ENV = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance")
REAL_INSTALL = Path(_ENV) / "POOLRAD"
REAL_STOCK = Path(os.environ.get("OPENUA_FRUA_DOS", "G:/Games/Unlimited Adventures")) / "DISK1" / "TITLE.TLB"
NEEDS_REAL = pytest.mark.skipif(not ((REAL_INSTALL / "TITLE.DAX").is_file() and REAL_STOCK.is_file()),
                                reason="PoR install or stock TITLE.TLB not present")


def _stock_set(seed=1):
    """A synthetic stock set 1: flags-0 palette item (776 bytes) and a picture item."""
    rng = random.Random(seed)
    pal = bytearray(b"\x00\x00\x00\x00\x00\x01\x00\x18")
    for i in range(256):
        pal += bytes([(i * 5) & 255, (i * 3) & 255, (i * 7) & 255])
    dummy_pic = struct.pack("<HhhBB", 2, 0, 0, 1, 0x12) + bytes([0x01, 0x00, 0x00, 0x00])
    return a4e.build_glib([bytes(pal), dummy_pic]), rng


def _frame(seed=2):
    rng = random.Random(seed)
    return ppd.Frame(320, 200, bytes(rng.randrange(16) for _ in range(320 * 200)))


# --------------------------------------------------------------------------
# Synthetic
# --------------------------------------------------------------------------


def test_palette_item_keeps_stock_header_and_sets_ega_at_0_to_15():
    stock = bytes([0, 0, 0, 0, 0, 1, 0, 0x18]) + bytes(range(256)) * 0 + bytes(3 * 256)
    out = gtc.title_palette_item(stock)
    assert out[:8] == stock[:8]
    for i, c in enumerate(ppd.EGA_STANDARD_PALETTE):
        assert out[8 + 3 * i:11 + 3 * i] == bytes(c)
    assert out[8 + 48:] == stock[8 + 48:]


def test_palette_item_refuses_wrong_size():
    with pytest.raises(gtc.Refusal):
        gtc.title_palette_item(bytes(100))


def test_title_picture_item_round_trips_to_the_indices():
    frame = _frame()
    dos = gtc.title_picture_item(frame)
    h, _, _, w4, method = struct.unpack("<HhhBB", dos[:8])
    assert (h, w4, method) == (200, 80, 0x12)
    mac = ac._convert_entry(dos, True)
    rows = b"".join(ac.packbits_row(bytes(frame.indices[y * 320:(y + 1) * 320])) for y in range(200))
    assert mac[8:8 + len(rows)] == rows     # the Mac body is the PoR rows, indices 0..15 (no +32)


def test_title_picture_item_refuses_index_above_15():
    bad = ppd.Frame(320, 200, bytes([16]) * (320 * 200))
    with pytest.raises(gtc.Refusal):
        gtc.title_picture_item(bad)


def test_set_bytes_reads_back_and_keeps_palette_entries_16_up():
    stock, _ = _stock_set()
    frame = _frame()
    new = gtc.set_bytes(frame, stock)
    gtc.check_set(new, frame, stock)        # raises unless palette and picture read back
    pal = a4e.items_of(new)
    spal = a4e.items_of(stock)
    assert len(pal) == 2 and len(spal) == 2


def test_check_set_refuses_a_changed_picture():
    stock, _ = _stock_set()
    frame = _frame()
    new = gtc.set_bytes(frame, stock)
    other = _frame(seed=9)
    with pytest.raises(gtc.Refusal):
        gtc.check_set(new, other, stock)


def test_stock_master_rebuilds_from_its_own_items_on_a_synthetic_master():
    stock, _ = _stock_set()
    items = [b"\x00" * 26] + [stock] * 6
    master = a4e.build_glib(items, tag=gtc.TOP_TAG, magic=gtc.TOP_MAGIC)
    assert a4e.build_glib(gtc.stock_items(master), tag=gtc.TOP_TAG, magic=gtc.TOP_MAGIC) == master
    assert len(gtc.stock_items(master)) == 7


# --------------------------------------------------------------------------
# Real install (read only)
# --------------------------------------------------------------------------


@NEEDS_REAL
def test_real_stock_title_master_rebuilds_byte_for_byte():
    master = REAL_STOCK.read_bytes()
    items = gtc.stock_items(master)
    assert len(items) == 7
    assert a4e.build_glib(items, tag=gtc.TOP_TAG, magic=gtc.TOP_MAGIC) == master


@NEEDS_REAL
def test_real_build_changes_only_set_1(tmp_path):
    new_master, meta = gtc.build(REAL_INSTALL, REAL_STOCK)
    stock = gtc.stock_items(REAL_STOCK.read_bytes())
    back = gtc.stock_items(new_master)
    assert len(back) == 7
    assert [back[k] == stock[k] for k in range(7)] == [k != 1 for k in range(7)]
    assert meta["replaced_item"] == 1
    assert meta["unchanged_items"] == [0, 2, 3, 4, 5, 6]
    gtc.check_set(back[1], gtc.title_frame(REAL_INSTALL), stock[1])


@NEEDS_REAL
def test_real_main_refuses_out_outside_data(tmp_path):
    bad = tmp_path / "nodata" / "title"
    rc = gtc.main(["--install", str(REAL_INSTALL), "--stock-title", str(REAL_STOCK), "--out", str(bad)])
    assert rc == 2
    assert not bad.exists()
