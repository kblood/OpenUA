"""Tests for tools/gfx_q3_hang_compare.py (G-ART round Q, T-Q3). Synthetic masters are built here; the
real full-size, cropped and design tests run only when the data folders and the stock install are present:
    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" \
        python -m pytest tests/test_gfx_q3_hang_compare.py -q
The install is read only. Nothing here starts DOS or writes outside a tmp folder."""
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_q3_hang_compare as Q  # noqa: E402

DOS = Path(os.environ.get("OPENUA_FRUA_DOS", "G:/Games/Unlimited Adventures"))
STOCK_DC = DOS / "DISK2" / "8X8DC.TLB"
DATA = ROOT / "data" / "work"
FULL = {n: DATA / "gfx-a3h" / ("area%d" % n) / "full-r0" / "8X8DC.TLB" for n in (2, 3, 6, 8)}
CROPPED2 = DATA / "gfx-a3h" / "area2" / "cropped-r0" / "8X8DC.TLB"
PORSLICE = DATA / "frua-dos" / "game" / "PORSLICE.DSN"
P11_AREA2 = DATA / "gfx-p11" / "2" / "POR2B20.DSN"
P11_AREA3 = DATA / "gfx-p11" / "3" / "POR3B14.DSN"


def _piece(w=8, h=8, vofs=0, hofs=0, method=21):
    body = bytes((i * 7) % 16 for i in range(w * h))
    return struct.pack("<HHHBB", h, vofs & 0xFFFF, hofs & 0xFFFF, w // 4, method) + body


def _palette(ncol=37, first=32):
    body = struct.pack("<HHHBB", 1, first, ncol, 0, 24) + bytes(3 * ncol)
    return body + (b"\x00" if len(body) % 2 else b"")


def _set(pieces=47, pieces_list=None):
    """One HLIB/TILE set with 48 items: palette + 47 pieces (CW_NPIECE 48)."""
    items = [_palette()] + (pieces_list if pieces_list is not None else [_piece() for _ in range(pieces)])
    n = len(items)
    head_len = 16 + 4 * (n + 1)
    ptrs, off = [], head_len
    for it in items:
        ptrs.append(off)
        off += len(it)
    ptrs.append(off)
    body = b"".join(items)
    hdr = b"HLIB" + struct.pack("<IHBB", off, n, 0, 0) + b"TILE"
    return hdr + struct.pack("<%dI" % len(ptrs), *ptrs) + body


def _master(sets):
    """sets: list of (set_id, set_bytes). Pointer 0 is the id table, 1.. the sets, last the EOF."""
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


def _two_set_master(second_piece_w=8):
    s14 = _set()
    s15 = _set(pieces_list=[_piece() for _ in range(46)] + [_piece(w=second_piece_w)])
    return _master([(14, s14), (15, s15)])


# ---- arithmetic and field decoding -------------------------------------------------------------

def test_reads_for_counts_chunks_of_the_engine_read():
    assert Q.READ_CHUNK == 32766                       # boot.c:41583
    assert Q.reads_for(50244) == 2
    assert Q.reads_for(35220) == 2
    assert Q.reads_for(32766) == 1
    assert Q.reads_for(32767) == 2
    assert Q.reads_for(0) == 0


def test_last_read_bytes_is_the_remainder():
    assert Q.last_read_bytes(50244) == 50244 - 32766
    assert Q.last_read_bytes(32766) == 32766
    assert Q.last_read_bytes(0) == 0


def test_wall_byte_fields_follow_geogrids():
    # GEOGRIDS.TXT: slot = low nibble (1-15), type = high nibble (16 secret, 224 blocked, 240 false door)
    assert Q.wall_byte_fields(0) == (0, 0)
    assert Q.wall_byte_fields(17) == (1, 16)
    assert Q.wall_byte_fields(228) == (4, 224)
    assert Q.wall_byte_fields(255) == (15, 240)


# ---- master profile on synthetic bytes ----------------------------------------------------------

def test_master_profile_reads_header_ids_and_spans():
    buf = _two_set_master()
    prof = Q.master_profile(buf, "synthetic")
    assert prof["problems"] == []
    assert prof["header"]["size_field"] == len(buf)
    assert prof["header"]["tag12"] == "HLIB"
    assert prof["header"]["magic11"] == 1
    assert prof["header"]["eof_pointer"] == len(buf)
    assert prof["ids"] == [14, 15]
    s14 = prof["sets"]["14"]
    assert s14["items"] == 48
    assert s14["n_pieces"] == 47
    assert s14["span"] + s14["offset"] == s14["end"]
    assert s14["reads_at_chunk"] == 1
    assert len(s14["piece_headers"]) == 47
    assert prof["converted_span_total"] == prof["sets"]["14"]["span"] + prof["sets"]["15"]["span"]


def test_piece_header_diff_finds_one_changed_item():
    a = Q.master_profile(_two_set_master(second_piece_w=8), "a")
    b = Q.master_profile(_two_set_master(second_piece_w=16), "b")
    assert Q.piece_header_diff(a, a, "14") == []
    assert Q.piece_header_diff(a, a, "15") == []
    assert Q.piece_header_diff(a, b, "14") == []
    assert Q.piece_header_diff(a, b, "15") == [47]     # the 47th piece (item 47) changed width


def test_beyond_stock_count_is_zero_against_itself():
    prof = Q.master_profile(_two_set_master(), "a")
    assert Q.beyond_stock_count(prof, prof) == 0
    assert Q.beyond_stock_count(prof, None) is None


def test_build_report_and_cli_write_only_into_out(tmp_path):
    buf = _two_set_master()
    f = tmp_path / "m.TLB"
    f.write_bytes(buf)
    out = tmp_path / "out"
    rc = Q.main(["--master", "one=%s" % f, "--master", "two=%s" % f, "--ref", "one", "--out", str(out)])
    assert rc == 0
    assert (out / "gfx_q3_hang_compare.json").is_file()
    assert (out / "gfx_q3_hang_compare.md").is_file()
    assert sorted(p.name for p in out.iterdir()) == ["gfx_q3_hang_compare.json", "gfx_q3_hang_compare.md"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["m.TLB", "out"]


def test_design_profile_on_a_missing_geo_reports_a_problem(tmp_path):
    prof = Q.design_profile(tmp_path, "empty")
    assert "no GEO*.DAT" in prof["problems"]
    assert "no GAME001.DAT" in prof["problems"]


# ---- real data (skipped when absent) ------------------------------------------------------------

needs_full = pytest.mark.skipif(not all(p.exists() for p in FULL.values()),
                                reason="data/work/gfx-a3h full-size masters not present")


@needs_full
def test_area2_full_has_the_same_structure_as_the_working_full_builds():
    """MEAS: the hung area-2 master and the full builds of areas 3, 6, 8 agree in ids, sizes and headers."""
    prof = {n: Q.master_profile(FULL[n].read_bytes(), "full%d" % n) for n in FULL}
    for n, p in prof.items():
        assert p["problems"] == [], n
        assert p["ids"] == [10, 11, 12, 13, 14, 15, 16], n
        assert [p["sets"][k]["span"] for k in ("14", "15", "16")] == [50244, 50244, 50244], n
        assert p["converted_span_total"] == 150732, n
    for n in (3, 6, 8):
        for sid in ("14", "15", "16"):
            assert Q.piece_header_diff(prof[2], prof[n], sid) == [], (n, sid)


@needs_full
@pytest.mark.skipif(not STOCK_DC.exists(), reason="stock DISK2/8X8DC.TLB not present")
def test_stock_sets_10_to_13_are_unchanged_in_the_full_builds():
    stock = Q.master_profile(STOCK_DC.read_bytes(), "stock")
    full = Q.master_profile(FULL[2].read_bytes(), "full2")
    for sid in ("10", "11", "12", "13"):
        assert full["sets"][sid]["sha12"] == stock["sets"][sid]["sha12"], sid


@pytest.mark.skipif(not CROPPED2.exists(), reason="cropped area-2 master not present")
def test_cropped_area2_sets_are_35220_bytes():
    prof = Q.master_profile(CROPPED2.read_bytes(), "cropped2")
    assert [prof["sets"][k]["span"] for k in ("14", "15", "16")] == [35220, 35220, 35220]


@pytest.mark.skipif(not PORSLICE.is_dir(), reason="data/work/frua-dos/game/PORSLICE.DSN not present")
def test_porslice_start_area_10_binds_the_converted_sets():
    d = Q.design_profile(PORSLICE, "slice")
    assert d["start_area"] == 10
    assert d["geos"]["GEO010.DAT"]["hdr_sets"] == [14, 15, 16]
    # the slice has 29 GEO files; GEO028..033 bind set 16 with stock 5 and 10
    assert d["geos"]["GEO028.DAT"]["hdr_sets"] == [5, 10, 16]
    assert len(d["geos"]) == 29


@pytest.mark.skipif(not P11_AREA2.is_dir(), reason="data/work/gfx-p11/2/POR2B20.DSN not present")
def test_p11_single_area2_design_is_renumbered_to_start_area_5():
    d = Q.design_profile(P11_AREA2, "p11-2")
    assert d["start_area"] == 5
    assert d["geos"]["GEO005.DAT"]["hdr_sets"] == [14, 15, 16]
    assert d["problems"] == []


@pytest.mark.skipif(not (P11_AREA3.is_dir() and PORSLICE.is_dir()),
                    reason="P11 area-3 design or PORSLICE not present")
def test_slice_area10_and_p11_area3_have_the_same_header_and_load_shape():
    s = Q.design_profile(PORSLICE, "slice")
    p3 = Q.design_profile(P11_AREA3, "p11-3")
    assert s["geos"]["GEO010.DAT"]["hdr_sets"] == p3["geos"]["GEO005.DAT"]["hdr_sets"] == [14, 15, 16]
    assert s["geos"]["GEO010.DAT"]["size"] == p3["geos"]["GEO005.DAT"]["size"]
