"""G-ART A4g tests: the DOS per-id event picture writer and the event-picture binder.

Synthetic tests run everywhere. Real-data tests read the retail Pool of Radiance install (read only,
OPENUA_POR_INSTALL = the game folder or its POOLRAD folder), the stock Unlimited Adventures DISK2
(OPENUA_FRUA_DOS), and a converted design under data/ (skipped when absent). Nothing is written
outside tmp_path.
"""
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import art_convert as ac  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_event_picture as gep  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import gfx_pic_dos as gpd  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_POR = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
REAL_INSTALL = _POR / "POOLRAD" if (_POR / "POOLRAD").is_dir() else _POR
_FRUA = Path(os.environ.get("OPENUA_FRUA_DOS", "G:/Games/Unlimited Adventures"))
STOCK_PICA = _FRUA / "DISK2" / "PICA.TLB"
GEO_SRC = REPO / "data" / "work" / "por-slice" / "run-por-art-v2" / "final" / "PORSLICE.DSN" / "GEO010.DAT"


def _frame(w=88, h=88):
    """A synthetic frame 0: EGA indices 0..15 in a pattern that uses every index."""
    idx = bytes((x * 3 + y * 5) % 16 for y in range(h) for x in range(w))
    return ppd.Frame(width=w, height=h, indices=idx)


# ---------------------------------------------------------------- names and bands

@pytest.mark.parametrize("pid,name", [(4, "PICA1004.TLB"), (75, "PICA1075.TLB"), (76, "PICB1076.TLB"),
                                      (137, "PICB1137.TLB"), (138, "PICC1138.TLB"), (163, "PICC1163.TLB"),
                                      (164, "PICD1164.TLB"), (192, "PICD1192.TLB"), (193, "PICE1193.TLB"),
                                      (226, "PICE1226.TLB"), (227, "PICF1227.TLB"), (255, "PICF1255.TLB")])
def test_design_name_follows_the_band_rule(pid, name):
    assert gpd.design_name(pid) == name


def test_design_name_refuses_out_of_range():
    with pytest.raises(gpc.Refusal):
        gpd.design_name(256)


# ---------------------------------------------------------------- DOS item forms

def test_dos_palette_item_header_matches_stock_form():
    pal = gpd.dos_palette_item(ppd.EGA_STANDARD_PALETTE)
    # stock form: u16 1, i16 start, i16 count, u8 0, u8 0x18 (low nibble 8 = palette)
    assert pal[:8] == bytes([0x01, 0x00, 0x20, 0x00, 0x10, 0x00, 0x00, 0x18])
    assert len(pal) == 8 + 3 * 16


def test_dos_picture_item_header_is_stock_88x88_method_18():
    f = _frame()
    mac = gpc.picture_item(f)
    dos = gpd.dos_picture_item(mac, 88, 88)
    # stock DOS PICA sub 0, item 1: 58 00 00 00 00 00 16 12
    assert dos[:8] == bytes([0x58, 0x00, 0x00, 0x00, 0x00, 0x00, 0x16, 0x12])
    assert ac._convert_entry(dos, True) == mac


def test_dos_picture_item_refuses_a_wrong_size():
    mac = gpc.picture_item(_frame())
    with pytest.raises(gpd.Refusal):
        gpd.dos_picture_item(mac, 80, 88)


def test_build_verify_round_trip_and_tamper_is_refused():
    f = _frame()
    buf = gpd.build_dos_pic(f)
    items = a4e.read_glib(buf)
    assert len(items) == 2
    assert buf[:4] == b"HLIB" and buf[12:16] == b"TILE"
    assert struct.unpack("<H", buf[8:10])[0] == 2            # WORD = item count
    gpd.verify(buf, f)
    bad = bytearray(buf)
    pic_start = 16 + 4 * 3 + len(items[0])                   # header 16, 3 pointers, then item 0
    bad[pic_start + 8 + 20] ^= 0x01                          # a payload byte of the picture item
    with pytest.raises(gpd.Refusal):
        gpd.verify(bytes(bad), f)


def test_verify_refuses_a_palette_that_is_not_the_ega_rule():
    f = _frame()
    buf = bytearray(gpd.build_dos_pic(f))
    items = a4e.read_glib(bytes(buf))
    off = buf.find(items[0])                                 # the palette item starts here
    buf[off + 8] ^= 0x10                                     # first RGB byte
    with pytest.raises(gpd.Refusal):
        gpd.verify(bytes(buf), f)


# ---------------------------------------------------------------- real install

@pytest.mark.skipif(not (REAL_INSTALL / "PIC1.DAX").exists(), reason="Pool of Radiance install not found")
def test_real_block4_converts_and_reads_back():
    name, buf, meta = gpd.build_for_block(REAL_INSTALL, "PIC1", 4)
    assert name == "PICA1004.TLB"
    assert meta["width"] == 88 and meta["height"] == 88 and meta["items"] == 2
    assert meta["picture_method"].startswith("0x12")


@pytest.mark.skipif(not STOCK_PICA.exists(), reason="stock Unlimited Adventures DISK2\\PICA.TLB not found")
def test_stock_pica_sub_has_the_form_we_write():
    b = STOCK_PICA.read_bytes()
    off, length = a4e.subs_of(b)[0]
    sub = b[off:off + length]
    items = a4e.read_glib(sub)
    assert items[0][:8] == bytes([0x01, 0x00, 0x20, 0x00, 0xE0, 0x00, 0x00, 0x18])   # 32..255, flags 0x18
    assert items[1][:8] == bytes([0x58, 0x00, 0x00, 0x00, 0x00, 0x00, 0x16, 0x12])   # 88 x 88, method 18
    assert a4e.build_glib(items)[:4] == b"HLIB"


# ---------------------------------------------------------------- the event binder (synthetic + real)

def _event_offset(i):
    return i * 20 + 6


@pytest.mark.skipif(not GEO_SRC.exists(), reason="converted slice design not present under data/")
def test_bind_changes_exactly_one_byte_of_one_event():
    src = GEO_SRC.read_bytes()
    out, meta = gep.bind_bytes(src, 17, 4)
    assert len(out) == len(src)
    diffs = [i for i in range(len(src)) if src[i] != out[i]]
    assert len(diffs) == 2                                    # picture id, and byte 7 bit 7
    assert meta["event_type"] == 1 and meta["file_offset"] == diffs[0]
    # the GEO event table starts at 3786 (GEOEVENT.TXT): event 17 byte 6 is 3786 + 17*20 + 6
    assert diffs[0] == 3786 + _event_offset(17)
    assert out[diffs[0]] == 4 and src[diffs[0]] == 0
    # byte 7 (the arm selector) goes to 128 = PIC arm in l442e; bits 0-6 untouched
    assert diffs[1] == diffs[0] + 1
    assert src[diffs[1]] & 0x7F == 0 and out[diffs[1]] == 128


@pytest.mark.skipif(not GEO_SRC.exists(), reason="converted slice design not present under data/")
def test_bind_refuses_overwrite_wrong_type_and_bad_ids():
    src = GEO_SRC.read_bytes()
    out, _ = gep.bind_bytes(src, 17, 4)
    with pytest.raises(gep.Refusal):
        gep.bind_bytes(out, 17, 5)                           # already bound
    with pytest.raises(gep.Refusal):
        gep.bind_bytes(src, 19, 4)                           # type 11, a passage
    with pytest.raises(gep.Refusal):
        gep.bind_bytes(src, 17, 240)                         # a bigpic id, not a pic
    with pytest.raises(gep.Refusal):
        gep.bind_bytes(src, 17, 0)                           # 0 is no picture


@pytest.mark.skipif(not GEO_SRC.exists(), reason="converted slice design not present under data/")
def test_bind_design_copies_folder_and_writes_only_the_geo(tmp_path):
    design = tmp_path / "PORSLICE.DSN"
    design.mkdir()
    (design / "GEO010.DAT").write_bytes(GEO_SRC.read_bytes())
    (design / "GAME001.DAT").write_bytes(b"x")
    add = tmp_path / "PICA1004.TLB"
    add.write_bytes(b"y" * 8)
    out = tmp_path / "data" / "run" / "PORSLICE.DSN"
    meta = gep.bind_design(design, "GEO010.DAT", 17, 4, out, [add])
    assert (out / "PICA1004.TLB").read_bytes() == b"y" * 8
    assert (out / "GAME001.DAT").read_bytes() == b"x"
    assert (out / "GEO010.DAT").read_bytes() != GEO_SRC.read_bytes()
    assert (design / "GEO010.DAT").read_bytes() == GEO_SRC.read_bytes()   # source untouched
    assert meta["added"][0]["name"] == "PICA1004.TLB"


def test_bind_design_refuses_an_output_outside_data(tmp_path):
    design = tmp_path / "d"
    design.mkdir()
    (design / "GEO010.DAT").write_bytes(b"\x00" * 10)
    with pytest.raises(gep.Refusal):
        gep.validate_out(tmp_path / "not-under-data")
