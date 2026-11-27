"""G-ART A4d: splice a PoR combat picture into the stock DOS DISK2/CPIC.TLB (tools/gfx_a4d_cpic_splice.py).

What is tested: the master reader, the palette choice (least-used entries), the colour map,
the Mode-X planar item (checked against art_convert's own HLIB writer), the splice (same-size
replacement, pointers unchanged), the read-back verifier (it must catch a tampered byte), and
the harm report. Synthetic masters are built here (no retail data). The real-data tests read
the stock DISK2/CPIC.TLB and the Pool of Radiance CPIC2 block 4 read only, and skip unless
OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set. They write only under pytest's tmp_path.
Nothing here runs DOS FRUA or DOSBox-X.
"""
from __future__ import annotations

import os
import random
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import art_convert as ac  # noqa: E402
import gfx_a4d_cpic_splice as sp  # noqa: E402
import gfx_cpic_convert as gcc  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
REPO = Path(__file__).resolve().parent.parent


def frame_of(indices, w=24, h=24):
    return ppd.Frame(width=w, height=h, indices=bytes(indices))


def rand_frame(seed, w=24, h=24):
    rnd = random.Random(seed)
    return frame_of([rnd.choice([0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 15]) for _ in range(w * h)], w, h)


def picture_entry(frame):
    """A stock-form entry (LE header + Mode-X planar pixels) with identity indices."""
    linear = bytes(frame.indices)
    return struct.pack("<HHHBB", frame.height, 0, 0, frame.width // 4, 0x15) + ac.planarize(linear, frame.width, frame.height)


def make_master(pictures, palette_rgb, first=144, ids=None):
    """A synthetic magic-1 master with tag TILE. ptr 0 = id table, ptr 1 = palette item,
    then the picture entries in order (ptr 2, 3, ...). ids: {id: ptr} (default: 3->6, 131->7)."""
    if ids is None:
        ids = {3: 6, 131: 7}
    idt = struct.pack("<H", len(ids)) + b"".join(struct.pack("<HH", sid, pno) for sid, pno in ids.items())
    pal = struct.pack("<HHHH", 1, first, len(palette_rgb), 0x1800) + bytes(c for rgb in palette_rgb for c in rgb)
    entries = [idt, pal] + list(pictures)
    n_ptr = len(entries) + 1
    body = b"".join(entries)
    head = bytearray(16)
    head[0:4] = b"HLIB"
    struct.pack_into("<I", head, 4, 16 + 4 * n_ptr + len(body))
    struct.pack_into("<H", head, 8, len(entries))
    head[11] = 1
    head[12:16] = b"TILE"
    off = 16 + 4 * n_ptr
    ptrs = []
    for e in entries:
        ptrs.append(off)
        off += len(e)
    ptrs.append(off)
    return bytes(head) + struct.pack("<%dI" % len(ptrs), *ptrs) + body


def synthetic_stock(seed=1):
    rnd = random.Random(seed)
    palette = [tuple(rnd.randrange(256) for _ in range(3)) for _ in range(112)]
    # entries 2..7: pictures; ptr 6 and 7 are the ORC pair (same size as the new leaf)
    pics = [picture_entry(rand_frame(seed + k)) for k in range(6)]
    return make_master(pics, palette)


# --------------------------------------------------------------------------
# master and palette
# --------------------------------------------------------------------------


def test_parse_master_reads_ids_and_palette():
    buf = synthetic_stock()
    m = sp.parse_master(buf)
    assert m["ids"] == {3: 6, 131: 7}
    assert (m["pal_first"], m["pal_count"]) == (144, 112)
    assert m["n_ptr"] == 9          # id table, palette, six pictures, and the EOF pointer


def test_parse_master_refuses_non_master():
    with pytest.raises(sp.Refusal):
        sp.parse_master(b"HLIB" + b"\x00" * 60)


def test_choose_entries_takes_least_used_and_never_the_key():
    from collections import Counter
    px = Counter({144: 100, 145: 1, 146: 50, 147: 0, 148: 2})
    # window 144..148 only: the three least used are 147 (0), 145 (1), 148 (2)
    assert sp.choose_entries(px, 144, 5, 3) == [145, 147, 148]
    # the key 255 is never a candidate, even when it is the least used entry
    got = sp.choose_entries(Counter(), 250, 6, 3)
    assert 255 not in got and got == sorted(got) and len(got) == 3


def test_choose_entries_refuses_when_too_few_candidates():
    from collections import Counter
    with pytest.raises(sp.Refusal):
        sp.choose_entries(Counter(), 250, 6, 9)   # 250..255, key excluded: 5 candidates


# --------------------------------------------------------------------------
# colour map and item encoding
# --------------------------------------------------------------------------


def test_colour_map_key_black_and_order():
    f = frame_of([0, 8, 3, 3, 5, 15] + [0] * (24 * 24 - 6))
    cmap = sp.colour_map(f, [174, 193, 194])
    assert cmap[0] == 255          # PoR 0 is the key
    assert cmap[8] == 0            # PoR 8 is index 0 (the A4c keyed rule)
    assert cmap[3] == 174 and cmap[5] == 193 and cmap[15] == 194   # ascending PoR order


def test_colour_map_refuses_too_many_colours():
    f = frame_of([1, 2, 3, 4] + [0] * (24 * 24 - 4))
    with pytest.raises(sp.Refusal):
        sp.colour_map(f, [174, 193])


def test_planar_item_matches_art_convert_writer():
    """MEAS check: our item = the HLIB item art_convert writes for the same keyed pixels."""
    f = rand_frame(7)
    # the A4c keyed mapping at clut 32: PoR 0 -> key 255, PoR 8 -> index 0 -> 32, else 32 + v
    cmap = {v: 32 + v for v in range(16)}
    cmap[0], cmap[8] = 255, 32
    linear = bytes(cmap[v] for v in f.indices)
    item = sp.hlib_item(f, cmap)
    assert item[:8] == struct.pack("<HHHBB", 24, 0, 0, 6, 0x15)
    assert item[8:] == ac.planarize(linear, 24, 24)
    # and the planar payload is what art_convert's own writer emits for a GLIB leaf
    glib = gpc.glib_leaf([gcc.keyed_picture_item(f, 32), gcc.keyed_picture_item(f, 32)])
    hl = ac.convert(glib, to=ac.HLIB)
    off0 = struct.unpack_from("<I", hl, 16)[0]
    off1 = struct.unpack_from("<I", hl, 20)[0]
    assert hl[off0:off1] == item


def test_decode_item_round_trips_pixels():
    rnd = random.Random(11)
    f = frame_of([rnd.choice([0, 0, 8, 3, 5, 15, 9]) for _ in range(24 * 24)])   # 4 colours besides 0 and 8
    cmap = sp.colour_map(f, [174, 193, 194, 202, 206, 228, 247, 252, 254])
    e = sp.hlib_item(f, cmap)
    inv = {a: v for v, a in cmap.items()}
    h, w, px = sp.decode_item(e, inv)
    assert (h, w) == (24, 24)
    assert px == [None if v == 0 else v for v in f.indices]


def test_layout_is_planar_not_row_major():
    """A row-major payload of a picture reads back as a different picture: the layout matters."""
    f = rand_frame(3)
    lin = bytes(f.indices)
    assert ac.planarize(lin, 24, 24) != lin
    assert ac.deplanarize(ac.planarize(lin, 24, 24), 24, 24) == lin


# --------------------------------------------------------------------------
# splice, verify and harm (synthetic)
# --------------------------------------------------------------------------


def test_splice_keeps_size_and_pointers_and_verifies():
    stock = synthetic_stock(seed=5)
    f = rand_frame(21)
    m = sp.parse_master(stock)
    px, _ = sp.stock_usage(stock, m, skip_ptrs=sp.ORC_PTRS)
    need = len(set(f.indices) - {0, 8})
    entries = sp.choose_entries(px, m["pal_first"], m["pal_count"], need)
    out, cmap, written = sp.splice(stock, f, entries)
    assert len(out) == len(stock)
    assert sp.parse_master(out)["ptrs"] == m["ptrs"]
    assert sp.verify(stock, out, f, cmap, written) == []
    assert set(written) == set(entries)


def test_verify_catches_a_changed_untouched_entry():
    stock = synthetic_stock(seed=6)
    f = rand_frame(22)
    m = sp.parse_master(stock)
    px, _ = sp.stock_usage(stock, m, skip_ptrs=sp.ORC_PTRS)
    entries = sp.choose_entries(px, m["pal_first"], m["pal_count"], len(set(f.indices) - {0, 8}))
    out, cmap, written = sp.splice(stock, f, entries)
    bad = bytearray(out)
    bad[m["ptrs"][3] + 9] ^= 0x40           # one pixel byte of an untouched picture (ptr 3)
    problems = sp.verify(stock, bytes(bad), f, cmap, written)
    assert any("untouched entry 3" in p for p in problems)


def test_verify_catches_an_unchosen_palette_change():
    stock = synthetic_stock(seed=8)
    f = rand_frame(23)
    m = sp.parse_master(stock)
    px, _ = sp.stock_usage(stock, m, skip_ptrs=sp.ORC_PTRS)
    entries = sp.choose_entries(px, m["pal_first"], m["pal_count"], len(set(f.indices) - {0, 8}))
    out, cmap, written = sp.splice(stock, f, entries)
    unchosen = next(a for a in range(144, 255) if a not in written)
    bad = bytearray(out)
    bad[m["pal_off"] + sp.PAL_HDR + 3 * (unchosen - 144)] ^= 0x01
    problems = sp.verify(stock, bytes(bad), f, cmap, written)
    assert any("changed but not chosen" in p for p in problems)


def test_harm_counts_only_changed_entries():
    stock = synthetic_stock(seed=9)
    f = rand_frame(24)
    m = sp.parse_master(stock)
    px, users = sp.stock_usage(stock, m, skip_ptrs=sp.ORC_PTRS)
    entries = sp.choose_entries(px, m["pal_first"], m["pal_count"], len(set(f.indices) - {0, 8}))
    out, cmap, written = sp.splice(stock, f, entries)
    h = sp.harm(stock, cmap, written)
    assert h["changed_palette_entries"] == sorted(written)
    assert h["stock_pixels_on_changed_entries"] == sum(px[a] for a in written)
    assert h["stock_pictures_touched"] == len({p for a in written for p in users.get(a, set())})


def test_planar_smooth_share_is_a_layout_probe():
    """A flat picture is smooth in its own layout; the planar read of a row-major stream is not."""
    flat = bytes([5] * 576)
    assert sp.smooth_share(flat, 24, 24) == 1.0
    assert sp.smooth_share(ac.planarize(flat, 24, 24), 24, 24) == 1.0
    rnd = random.Random(2)
    noisy = bytes(rnd.randrange(16) for _ in range(576))
    assert sp.smooth_share(noisy, 24, 24) < 0.2


# --------------------------------------------------------------------------
# real data (skipped unless the installs are set)
# --------------------------------------------------------------------------


@pytest.mark.skipif(not FRUA, reason="OPENUA_FRUA_DOS not set")
def test_real_stock_cpic_is_master_with_orc_ids():
    buf = (Path(FRUA) / "DISK2" / "CPIC.TLB").read_bytes()
    m = sp.parse_master(buf)
    assert m["ids"][3] == 6 and m["ids"][131] == 7
    assert (m["pal_first"], m["pal_count"]) == (144, 112)
    for k in sp.ORC_PTRS:
        h, w, _ = sp.picture_pixels(sp.entry(buf, m["ptrs"], k))
        assert (h, w) == (24, 24)


@pytest.mark.skipif(not (FRUA and POR), reason="OPENUA_FRUA_DOS and OPENUA_POR_INSTALL not set")
def test_real_splice_verifies_and_reports_the_least_harm(tmp_path):
    stock_path = Path(FRUA) / "DISK2" / "CPIC.TLB"
    install = Path(POR) / "POOLRAD"
    rep = sp.run(stock_path, install, "CPIC2", 4, tmp_path / "out")
    assert rep["verify"] == "ok"
    assert rep["window"] == "least-used"
    assert rep["colour_map"]["0"] == 255 and rep["colour_map"]["8"] == 0
    assert len(rep["palette_entries"]) == 9
    assert 255 not in [int(a) for a in rep["palette_entries"]]
    assert rep["layout"]["new_ptr6_planar_smooth"] > rep["layout"]["stock_ptr6_row_major_smooth"]
    assert (tmp_path / "out" / "CPIC.TLB").stat().st_size == stock_path.stat().st_size


@pytest.mark.skipif(not (FRUA and POR), reason="OPENUA_FRUA_DOS and OPENUA_POR_INSTALL not set")
def test_real_contiguous_window_harms_more_than_least_used(tmp_path):
    stock_path = Path(FRUA) / "DISK2" / "CPIC.TLB"
    install = Path(POR) / "POOLRAD"
    least = sp.run(stock_path, install, "CPIC2", 4, tmp_path / "least")
    contig = sp.run(stock_path, install, "CPIC2", 4, tmp_path / "contig", contiguous_base=144)
    assert contig["harm"]["stock_pixels_on_changed_entries"] > least["harm"]["stock_pixels_on_changed_entries"]
    assert contig["harm"]["stock_pictures_touched"] > least["harm"]["stock_pictures_touched"]


@pytest.mark.skipif(not (POR and (REPO / "data" / "work" / "gfx-a4c" / "orc-run1" / "keyed" / "cpic1003.ctl").exists()),
                    reason="needs OPENUA_POR_INSTALL and the A4c keyed leaf")
def test_real_planar_item_matches_a4c_leaf():
    """The A4c keyed leaf (clut 32) is an art_convert HLIB leaf; its item is the DOS planar form."""
    glib = (REPO / "data" / "work" / "gfx-a4c" / "orc-run1" / "keyed" / "cpic1003.ctl").read_bytes()
    hl = ac.convert(glib, to=ac.HLIB)
    off0 = struct.unpack_from("<I", hl, 16)[0]
    off1 = struct.unpack_from("<I", hl, 20)[0]
    item = hl[off0:off1]
    assert item[:8] == struct.pack("<HHHBB", 24, 0, 0, 6, 0x15)
    # the keyed clut-32 linear pixels, as the A4c writer made them, read back from the leaf
    linear = gcc.decode_keyed(glib)[0][2]
    lin_abs = [255 if v is None else v for v in linear]
    assert ac.deplanarize(item[8:], 24, 24) == bytes(lin_abs)
