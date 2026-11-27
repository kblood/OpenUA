"""gfx_glib_writer — the inverse of tools/wall_extract.py.

Every build is round-tripped through wall_extract.glib_entries / piece, so the
reader that the engine notes depend on is the oracle. All data is synthetic.
"""
import json
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gfx_glib_writer as gw  # noqa: E402
import wall_extract as we  # noqa: E402


def _rows(w, h, seed=0):
    return [[(seed + y * w + x) % 255 for x in range(w)] for y in range(h)]


# --- piece encoding -------------------------------------------------------

def test_piece_header_fields_byte_exact():
    b = gw.encode_piece(5, -2, 3, 16, _rows(16, 5))
    assert b[:8] == bytes([0x00, 0x05,      # height u16 BE
                           0xFF, 0xFE,      # y-bearing s16 BE (-2)
                           0x00, 0x03,      # x-bearing s16 BE (3)
                           0x02,            # bpp_w = 16 / 8
                           0xC5])           # flags: raw 8bpp
    assert len(b) == 8 + 16 * 5
    assert b[8:] == bytes(v for row in _rows(16, 5) for v in row)


def test_piece_flat_pixels_equal_rows():
    rows = _rows(8, 3, seed=7)
    flat = [v for r in rows for v in r]
    assert gw.encode_piece(3, 0, 0, 8, rows) == gw.encode_piece(3, 0, 0, 8, flat)


def test_piece_bytes_input_accepted():
    raw = bytes(range(8)) * 2
    assert gw.encode_piece(2, 0, 0, 8, raw)[8:] == raw


def test_piece_transparent_index_needs_flag():
    px = [[255] * 8]
    with pytest.raises(ValueError, match="transparent"):
        gw.encode_piece(1, 0, 0, 8, px)
    b = gw.encode_piece(1, 0, 0, 8, px, transparent=True)
    assert b[8:] == b"\xff" * 8


@pytest.mark.parametrize("width", [1, 7, 9, 12, 0, -8])
def test_piece_width_must_be_multiple_of_8(width):
    with pytest.raises(ValueError):
        gw.encode_piece(1, 0, 0, width, [[0] * max(width, 1)])


def test_piece_width_upper_bound():
    w = gw.MAX_WIDTH + 8
    with pytest.raises(ValueError, match="width"):
        gw.encode_piece(1, 0, 0, w, [[0] * w])


@pytest.mark.parametrize("bad", [-1, 256, 1.5, True])
def test_piece_rejects_bad_index(bad):
    with pytest.raises(ValueError):
        gw.encode_piece(1, 0, 0, 8, [[0] * 7 + [bad]])


def test_piece_rejects_ragged_rows():
    with pytest.raises(ValueError, match="row 1"):
        gw.encode_piece(2, 0, 0, 8, [[0] * 8, [0] * 7])


def test_piece_rejects_wrong_row_count():
    with pytest.raises(ValueError, match="rows"):
        gw.encode_piece(3, 0, 0, 8, [[0] * 8, [0] * 8])


def test_piece_rejects_wrong_flat_length():
    with pytest.raises(ValueError, match="pixel count"):
        gw.encode_piece(2, 0, 0, 8, [0] * 15)


def test_piece_rejects_out_of_range_bearings_and_height():
    with pytest.raises(ValueError, match="y_bearing"):
        gw.encode_piece(1, 40000, 0, 8, [[0] * 8])
    with pytest.raises(ValueError, match="x_bearing"):
        gw.encode_piece(1, 0, -40000, 8, [[0] * 8])
    with pytest.raises(ValueError, match="height"):
        gw.encode_piece(70000, 0, 0, 8, [])


def test_zero_height_piece_is_header_only():
    b = gw.encode_piece(0, 0, 0, 8, [])
    assert len(b) == 8
    p = we.piece(_set_with([b]), 1)
    assert p["h"] == 0 and p["w"] == 8


# --- set / library round trips --------------------------------------------

def _set_with(pieces, palette=None):
    return gw.build_set(pieces, palette)


def _pieces_ref():
    return [
        gw.encode_piece(8, 0, 0, 8, _rows(8, 8, seed=1)),
        gw.encode_piece(56, -2, 0, 16, _rows(16, 56, seed=9)),
        gw.encode_piece(56, 1, -4, 56, _rows(56, 56, seed=3), transparent=True),
    ]


def test_set_round_trip_header_and_pixels():
    pieces = _pieces_ref()
    s = gw.build_set(pieces, palette=[(0, 0, 0), (255, 255, 255)])
    assert s[:4] == b"GLIB"
    assert s[12:16] == b"TILE"
    ents = we.glib_entries(s)
    assert len(ents) == 1 + len(pieces)
    for i, raw in enumerate(pieces, start=1):
        o, e = ents[i]
        assert s[o:e] == raw
        p = we.piece(s, i)
        assert p["h"] == struct.unpack_from(">H", raw, 0)[0]
        assert p["w"] == raw[6] * 8
        assert p["flags"] == 0xC5
        assert p["px"][: p["w"] * p["h"]] == raw[8:]
        assert p["nitems"] == len(ents)


def test_set_piece_bearings_read_back_signed():
    pieces = [gw.encode_piece(8, -7, 12, 8, _rows(8, 8))]
    s = gw.build_set(pieces)
    p = we.piece(s, 1)
    assert (p["yb"], p["xb"]) == (-7, 12)


def test_palette_entry_is_item_zero():
    colors = [(1, 2, 3), (4, 5, 6), (7, 8, 9)]
    s = gw.build_set([], palette=(32, colors), pad=False)
    ents = we.glib_entries(s)
    o, e = ents[0]
    blk = s[o:e]
    assert struct.unpack_from(">HHH", blk, 0) == (1, 32, 3)
    assert blk[8:8 + 9] == bytes([1, 2, 3, 4, 5, 6, 7, 8, 9])
    assert len(blk) % 2 == 0


# --- band padding (docs/gfx-depth-remap-check.md) -------------------------

def _item0(s):
    o, e = we.glib_entries(s)[0]
    return s[o:e]


def _pal(n):
    return [(i, 255 - i, (3 * i) % 256) for i in range(n)]


def test_pad_16_entry_palette_to_37_repeats_last_colour():
    pal = _pal(16)
    padded = gw.pad_band_palette(pal)
    assert len(padded) == 37
    assert padded[:16] == pal
    assert padded[16:] == [pal[-1]] * 21


def test_pad_37_entry_palette_is_unchanged():
    pal = _pal(37)
    assert gw.pad_band_palette(pal) == pal


def test_pad_38_entry_palette_is_an_error():
    with pytest.raises(ValueError, match="38 colours.*at most 37"):
        gw.pad_band_palette(_pal(38))


def test_pad_empty_palette_is_an_error():
    with pytest.raises(ValueError, match="empty"):
        gw.pad_band_palette([])


def test_pad_rejects_bad_triple():
    with pytest.raises(ValueError, match="RGB"):
        gw.pad_band_palette([(1, 2)])
    with pytest.raises(ValueError, match="RGB"):
        gw.pad_band_palette([(1, 2, 256)])


def test_build_set_pads_16_entry_palette_by_default():
    pal = _pal(16)
    s = gw.build_set([], palette=(0, pal))
    blk = _item0(s)
    # header: cycle 1, first_col 0, count 37, nranges 0, cmagic 0xC8
    assert struct.unpack_from(">HHH", blk, 0) == (1, 0, 37)
    body = [tuple(blk[8 + 3 * k: 11 + 3 * k]) for k in range(37)]
    assert body == pal + [pal[-1]] * 21


def test_padded_item0_round_trips_through_wall_extract_reader():
    pal = _pal(16)
    s = gw.build_set([gw.encode_piece(1, 0, 0, 8, [[3] * 8])], palette=(0, pal))
    blk = _item0(s)
    o, e = we.glib_entries(s)[0]
    # The reader gives the item-0 extent; the piece after it is still intact.
    assert e - o == len(blk)
    assert we.piece(s, 1)["px"][:8] == bytes([3] * 8)
    assert struct.unpack_from(">H", blk, 4)[0] == 37


def test_pad_false_keeps_old_16_entry_layout():
    pal = _pal(16)
    s = gw.build_set([], palette=(0, pal), pad=False)
    blk = _item0(s)
    assert struct.unpack_from(">HHH", blk, 0) == (1, 0, 16)
    assert len(blk) == 8 + 16 * 3


def test_padded_item0_block_gives_37_entries_by_engine_formula():
    """boot.c:13069 pe = (p1 - p0 - 8) / 3, with p0 = item 0 and p1 = item 1.
    The item-0 extent from the reader is p1 - p0 (the block, even-padded)."""
    for n in (1, 16, 36, 37):
        s = gw.build_set([gw.encode_piece(1, 0, 0, 8, [[0] * 8])],
                         palette=_pal(n))
        o, e = we.glib_entries(s)[0]
        p0, p1 = o, e
        assert (p1 - p0 - 8) // 3 == 37, n
        assert struct.unpack_from(">H", s, p0 + 4)[0] == 37, n


def test_cli_pads_by_default_and_no_pad_flag_keeps_palette(tmp_path):
    spec = {"sets": [{"palette": {"colors": [[1, 1, 1], [2, 2, 2]]}}]}
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "PAD.CTL"
    assert gw.main(["--spec", str(sp), "--out", str(out)]) == 0
    blk = _item0(_lib_set(out.read_bytes()))
    assert struct.unpack_from(">H", blk, 4)[0] == 37

    out2 = tmp_path / "RAW.CTL"
    assert gw.main(["--spec", str(sp), "--out", str(out2), "--no-pad"]) == 0
    blk2 = _item0(_lib_set(out2.read_bytes()))
    assert struct.unpack_from(">H", blk2, 4)[0] == 2


def _lib_set(data):
    o, e = we.glib_entries(data)[0]
    return data[o:e]


def test_palette_accepts_bare_list_and_tuple_forms():
    colors = [(0, 0, 0)]
    assert gw.build_set([], colors) == gw.build_set([], (0, colors))


def test_empty_set_no_pieces_no_palette():
    s = gw.build_set([])
    assert s[:4] == b"GLIB"
    assert len(we.glib_entries(s)) == 1
    assert len(s) % 2 == 0
    assert we.piece(s, 1) is None
    assert we.piece(s, 0) is None


def test_empty_set_with_palette_only():
    s = gw.build_set([], palette=[(9, 9, 9)])
    ents = we.glib_entries(s)
    assert len(ents) == 1
    assert ents[0][1] - ents[0][0] > 0


def test_max_pieces_boundary():
    pieces = [gw.encode_piece(1, 0, 0, 8, [[i] * 8]) for i in range(gw.MAX_PIECES)]
    s = gw.build_set(pieces)
    ents = we.glib_entries(s)
    assert len(ents) == 48           # item 0 + 47 pieces, as observed in 8X8DB
    assert we.piece(s, 47)["px"][0] == gw.MAX_PIECES - 1


def test_too_many_pieces_is_an_error():
    pieces = [gw.encode_piece(1, 0, 0, 8, [[0] * 8])] * (gw.MAX_PIECES + 1)
    with pytest.raises(ValueError, match="at most 47"):
        gw.build_set(pieces)


def test_odd_sized_piece_and_odd_total_padding():
    # 8x3 piece: entry is 8+24=32 bytes; a 1-byte-odd palette forces padding.
    s = gw.build_set([gw.encode_piece(3, 0, 0, 8, _rows(8, 3))],
                     palette=[(1, 1, 1)])
    assert len(s) % 2 == 0
    assert struct.unpack_from(">I", s, 4)[0] == len(s)
    assert we.piece(s, 1)["h"] == 3


def test_library_round_trip_of_several_sets():
    sets = [
        gw.build_set(_pieces_ref(), palette=[(10, 20, 30)]),
        gw.build_set([], palette=None),
        gw.build_set([gw.encode_piece(8, 0, 0, 8, _rows(8, 8))]),
    ]
    lib = gw.build_library(sets)
    assert lib[:4] == b"GLIB"
    assert lib[12:16] == b"GLIB"
    assert struct.unpack_from(">I", lib, 4)[0] == len(lib)
    assert lib[10] == 0 and lib[11] == 0          # stored, no id table
    top = we.glib_entries(lib)
    assert len(top) == len(sets)
    for (o, e), s in zip(top, sets):
        assert lib[o:e] == s
        assert we.glib_entries(lib[o:e]) == we.glib_entries(s)
    # the sub-set reader must still resolve pieces through the library
    o, e = top[0]
    assert we.piece(lib[o:e], 2)["w"] == 16
    assert we.piece(lib[o:e], 3)["xb"] == -4


def test_empty_library():
    lib = gw.build_library([])
    assert len(lib) == 16 + 4
    assert we.glib_entries(lib) == []
    assert struct.unpack_from(">H", lib, 8)[0] == 0


def test_library_rejects_non_glib_member():
    with pytest.raises(ValueError, match="not a GLIB"):
        gw.build_library([b"XXXX" + b"\x00" * 12])


def test_glib_offsets_are_consistent():
    lib = gw.build_library([gw.build_set(_pieces_ref())])
    n = struct.unpack_from(">H", lib, 8)[0]
    offs = struct.unpack_from(">%dI" % (n + 1), lib, 16)
    assert offs[0] == 16 + 4 * (n + 1)
    assert offs[-1] == len(lib) or offs[-1] + 1 == len(lib)
    for a, b in zip(offs, offs[1:]):
        assert b >= a


# --- CLI --------------------------------------------------------------------

def test_cli_writes_library_readable_by_wall_extract(tmp_path):
    (tmp_path / "piece.bin").write_bytes(bytes(range(16)) * 2)
    spec = {
        "sets": [
            {"palette": {"first_col": 0, "colors": [[0, 0, 0], [255, 0, 0]]},
             "pieces": [
                 {"height": 8, "y_bearing": 0, "x_bearing": 0,
                  "pixels": [[i % 4] * 8 for i in range(8)]},
                 {"height": 2, "y_bearing": -1, "x_bearing": 2, "width": 16,
                  "pixels_file": "piece.bin", "transparent": False},
             ]},
            {"pieces": []},
        ]
    }
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    out = tmp_path / "OUT.CTL"
    rc = gw.main(["--spec", str(sp), "--out", str(out)])
    assert rc == 0
    data = out.read_bytes()
    top = we.glib_entries(data)
    assert len(top) == 2
    s0 = data[top[0][0]:top[0][1]]
    p = we.piece(s0, 2)
    assert (p["h"], p["w"], p["yb"], p["xb"]) == (2, 16, -1, 2)
    assert p["px"][:32] == bytes(range(16)) * 2
    assert we.piece(s0, 1)["px"][:8] == bytes([0] * 8)


def test_cli_reports_errors_with_nonzero_exit(tmp_path, capsys):
    spec = {"sets": [{"pieces": [{"height": 1, "width": 7, "pixels": [[0] * 7]}]}]}
    sp = tmp_path / "bad.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    rc = gw.main(["--spec", str(sp), "--out", str(tmp_path / "x.CTL")])
    assert rc == 2
    assert "multiple of 8" in capsys.readouterr().err
    assert not (tmp_path / "x.CTL").exists()


def test_cli_missing_pixels_file_is_an_error(tmp_path, capsys):
    spec = {"sets": [{"pieces": [{"height": 1, "width": 8,
                                  "pixels_file": "nope.bin"}]}]}
    sp = tmp_path / "m.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    assert gw.main(["--spec", str(sp), "--out", str(tmp_path / "m.CTL")]) == 2


# --- per-id output (--per-id-dir) -----------------------------------------
# Naming and single-set content follow the binder in src/engine/boot.c
# (l33ac override probe, cw_setglib_load). See the gfx_glib_writer docstring.

@pytest.mark.parametrize("wall_id, digit, long_name, name_83", [
    (1, 1, "8x8db1001.ctl", "8x8d1001.ctl"),
    (8, 2, "8x8db2008.ctl", "8x8d2008.ctl"),
    (9, 1, "8x8db1009.ctl", "8x8d1009.ctl"),    # last 'b' id
    (10, 1, "8x8dc1010.ctl", "8x8d1010.ctl"),   # first 'c' id
    (16, 3, "8x8dc3016.ctl", "8x8d3016.ctl"),   # last id, last digit
])
def test_per_id_names_edge_ids(wall_id, digit, long_name, name_83):
    assert gw.per_id_names(wall_id, digit) == (long_name, name_83)


def test_per_id_83_is_the_engine_clip_of_the_long_name():
    # boot.c:86237-86242 clips the base to four characters ("8x8db" -> "8x8d").
    for wid in range(gw.WALL_ID_MIN, gw.WALL_ID_MAX + 1):
        for d in gw.PER_ID_DIGITS:
            long_name, name_83 = gw.per_id_names(wid, d)
            assert name_83 == long_name[:4] + long_name[5:]
            assert len(name_83.split(".")[0]) <= 8


def test_per_id_tlb_extension_is_passed_through():
    assert gw.per_id_names(12, 1, ".tlb") == ("8x8dc1012.tlb", "8x8d1012.tlb")


@pytest.mark.parametrize("wall_id", [0, 17, 255, -1, True, "9", 9.0])
def test_per_id_names_rejects_bad_ids(wall_id):
    with pytest.raises(ValueError, match="wall id"):
        gw.per_id_names(wall_id, 1)


@pytest.mark.parametrize("digit", [0, 4, True, "1"])
def test_per_id_names_rejects_bad_digit(digit):
    with pytest.raises(ValueError, match="digit"):
        gw.per_id_names(1, digit)


def test_per_id_names_rejects_bad_ext():
    with pytest.raises(ValueError, match="ext"):
        gw.per_id_names(1, 1, ".bin")


def test_per_id_file_from_pieces_is_a_single_set_not_a_library():
    data = gw.build_per_id_file(_pieces_ref(), (0, [(1, 2, 3)]))
    assert data[:4] == b"GLIB" and data[12:16] == b"TILE"
    top = we.glib_entries(data)
    assert len(top) == 1 + len(_pieces_ref())   # palette + pieces, no wrapper
    assert we.piece(data, 0)["nitems"] == 1 + len(_pieces_ref())
    p = we.piece(data, 2)
    assert (p["h"], p["w"], p["yb"], p["xb"]) == (56, 16, -2, 0)
    assert p["px"] == bytes((9 + y * 16 + x) % 255 for y in range(56) for x in range(16))


def test_per_id_file_from_set_bytes_is_passed_through():
    s = gw.build_set(_pieces_ref())
    assert gw.build_per_id_file(s) == s


def test_per_id_file_rejects_library_and_junk_bytes():
    lib = gw.build_library([gw.build_set(_pieces_ref())])
    with pytest.raises(ValueError, match="TILE"):
        gw.build_per_id_file(lib)
    with pytest.raises(ValueError, match="TILE"):
        gw.build_per_id_file(b"\x00" * 20)
    with pytest.raises(ValueError, match="palette"):
        gw.build_per_id_file(gw.build_set([]), (0, [(0, 0, 0)]))


def test_per_id_file_rejects_size_field_mismatch():
    s = bytearray(gw.build_set(_pieces_ref()))
    s[4:8] = struct.pack(">I", len(s) + 2)
    with pytest.raises(ValueError, match="size field"):
        gw.build_per_id_file(bytes(s))


def test_write_per_id_dir_round_trip_for_edge_ids(tmp_path):
    ids = [1, 9, 10, 16]
    sets = [gw.build_per_id_file(_pieces_ref()) for _ in ids]
    out = tmp_path / "over"
    written = gw.write_per_id_dir(sets, ids, str(out), digit=2)
    assert sorted(Path(p).name for p in written) == sorted(
        ["8x8d2001.ctl", "8x8d2009.ctl", "8x8d2010.ctl", "8x8d2016.ctl"])
    assert sorted(p.name for p in out.iterdir()) == sorted(Path(p).name for p in written)
    for sid, data_expected in zip(ids, sets):
        got = (out / gw.per_id_names(sid, 2)[1]).read_bytes()
        assert got == data_expected
        assert len(we.glib_entries(got)) == 1 + len(_pieces_ref())
        assert we.piece(got, 2)["h"] == 56


def test_write_per_id_dir_accepts_missing_and_empty_dirs(tmp_path):
    s = [gw.build_per_id_file([])]
    gw.write_per_id_dir(s, [5], str(tmp_path / "new"))
    (tmp_path / "empty").mkdir()
    gw.write_per_id_dir(s, [5], str(tmp_path / "empty"))
    assert (tmp_path / "empty" / "8x8d1005.ctl").exists()


def test_write_per_id_dir_refuses_non_empty_dir_and_leaves_it_alone(tmp_path):
    out = tmp_path / "over"
    out.mkdir()
    keep = out / "keep.txt"
    keep.write_bytes(b"do not touch")
    with pytest.raises(FileExistsError, match="not empty"):
        gw.write_per_id_dir([gw.build_per_id_file([])], [1], str(out))
    assert sorted(p.name for p in out.iterdir()) == ["keep.txt"]
    assert keep.read_bytes() == b"do not touch"


def test_write_per_id_dir_refuses_a_plain_file_path(tmp_path):
    f = tmp_path / "not_a_dir"
    f.write_bytes(b"x")
    with pytest.raises(FileExistsError, match="not a directory"):
        gw.write_per_id_dir([gw.build_per_id_file([])], [1], str(f))


def test_write_per_id_dir_validates_before_touching_disk(tmp_path):
    out = tmp_path / "never"
    good = gw.build_per_id_file([])
    with pytest.raises(ValueError, match="more than once"):
        gw.write_per_id_dir([good, good], [3, 3], str(out))
    with pytest.raises(ValueError, match="wall id"):
        gw.write_per_id_dir([good, good], [3, 17], str(out))
    with pytest.raises(ValueError, match="sets but"):
        gw.write_per_id_dir([good], [3, 4], str(out))
    assert not out.exists()


def _per_id_spec(tmp_path, ids):
    (tmp_path / "piece.bin").write_bytes(bytes(range(16)) * 2)
    spec = {"sets": []}
    for sid in ids:
        s = {"pieces": [{"height": 2, "width": 16, "pixels_file": "piece.bin"}]}
        if sid is not None:
            s["id"] = sid
        spec["sets"].append(s)
    sp = tmp_path / "spec.json"
    sp.write_text(json.dumps(spec), encoding="utf-8")
    return sp


def test_cli_per_id_dir_writes_expected_files(tmp_path):
    sp = _per_id_spec(tmp_path, [1, 10, 16])
    out = tmp_path / "design"
    rc = gw.main(["--spec", str(sp), "--per-id-dir", str(out)])
    assert rc == 0
    assert sorted(p.name for p in out.iterdir()) == [
        "8x8d1001.ctl", "8x8d1010.ctl", "8x8d1016.ctl"]
    got = (out / "8x8d1010.ctl").read_bytes()
    assert got[12:16] == b"TILE"
    p = we.piece(got, 1)
    assert (p["h"], p["w"]) == (2, 16)
    assert p["px"][:32] == bytes(range(16)) * 2


def test_cli_per_id_digit_and_ext_are_forwarded(tmp_path):
    sp = _per_id_spec(tmp_path, [9])
    out = tmp_path / "d2"
    assert gw.main(["--spec", str(sp), "--per-id-dir", str(out),
                    "--digit", "3", "--ext", ".tlb"]) == 0
    assert [p.name for p in out.iterdir()] == ["8x8d3009.tlb"]


def test_cli_per_id_needs_an_id_on_every_set(tmp_path, capsys):
    sp = _per_id_spec(tmp_path, [1, None])
    out = tmp_path / "noid"
    assert gw.main(["--spec", str(sp), "--per-id-dir", str(out)]) == 2
    assert "needs \"id\"" in capsys.readouterr().err
    assert not out.exists()


def test_cli_per_id_duplicate_id_writes_nothing(tmp_path, capsys):
    sp = _per_id_spec(tmp_path, [4, 4])
    out = tmp_path / "dup"
    assert gw.main(["--spec", str(sp), "--per-id-dir", str(out)]) == 2
    assert "more than once" in capsys.readouterr().err
    assert not out.exists()


def test_cli_per_id_refuses_non_empty_dir(tmp_path, capsys):
    sp = _per_id_spec(tmp_path, [2])
    out = tmp_path / "full"
    out.mkdir()
    (out / "old.ctl").write_bytes(b"old")
    assert gw.main(["--spec", str(sp), "--per-id-dir", str(out)]) == 2
    assert "refusing to overwrite" in capsys.readouterr().err
    assert [p.name for p in out.iterdir()] == ["old.ctl"]


def test_cli_out_and_per_id_dir_are_mutually_exclusive(tmp_path):
    sp = _per_id_spec(tmp_path, [1])
    with pytest.raises(SystemExit) as ei:
        gw.main(["--spec", str(sp), "--out", str(tmp_path / "a.CTL"),
                 "--per-id-dir", str(tmp_path / "d")])
    assert ei.value.code == 2


def test_cli_digit_or_ext_without_per_id_dir_is_an_error(tmp_path):
    sp = _per_id_spec(tmp_path, [1])
    with pytest.raises(SystemExit) as ei:
        gw.main(["--spec", str(sp), "--out", str(tmp_path / "a.CTL"), "--digit", "2"])
    assert ei.value.code == 2
