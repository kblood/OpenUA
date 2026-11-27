"""Tests for tools/gfx_pic_convert.py: PoR event pictures (frame 0) -> FRUA picture.

Synthetic tests build their own DAX containers and EGA grids (no retail data).
The real-install test converts every PIC block of PIC1-8 from the retail
Pool of Radiance install and reads each output back through tools/artview.py.
It SKIPS when the install is absent, and it never writes to the install.
"""
import random
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
import prequant  # noqa: E402

REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")


# --------------------------------------------------------------------------
# Synthetic builders
# --------------------------------------------------------------------------


def ega_grid(width, height, seed):
    rng = random.Random(seed)
    return [[rng.randrange(16) for _ in range(width)] for _ in range(height)]


def nibble_rows(grid):
    out = bytearray()
    for row in grid:
        for i in range(0, len(row), 2):
            out.append((row[i] << 4) | row[i + 1])
    return bytes(out)


def anim_block(frames):
    """frames: list of grids (rows of EGA indices, even width). PoR anim layout."""
    out = bytearray([len(frames)])
    for grid in frames:
        h, w = len(grid), len(grid[0])
        out += struct.pack("<IHHHH", 0, h, w // 8, 0, 0) + bytes([0]) + bytes(8)
        out += nibble_rows(grid)
    return bytes(out)


def literal_rle(raw):
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def dax(blocks):
    """blocks: list of (block_id, raw bytes) -> DAX container (literal RLE)."""
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = literal_rle(raw)
        toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def install_with(tmp_path, name, blob):
    inst = tmp_path / "install"
    inst.mkdir(exist_ok=True)
    (inst / name).write_bytes(blob)
    return inst


def frame_of(grid):
    h, w = len(grid), len(grid[0])
    return ppd.Frame(w, h, bytes(v for row in grid for v in row))


# --------------------------------------------------------------------------
# Palette, letters, names, container
# --------------------------------------------------------------------------


def test_ega_to_clut_is_offset_32():
    assert [gpc.ega_to_clut(i) for i in (0, 1, 15)] == [32, 33, 47]


@pytest.mark.parametrize("bad", [-1, 16, 255])
def test_ega_to_clut_refuses_out_of_range(bad):
    with pytest.raises(gpc.Refusal):
        gpc.ega_to_clut(bad)


def test_palette_item_window_and_rgb():
    item = gpc.palette_item()
    assert prequant.pal_window(item) == (32, 16, 0)
    rgb = [tuple(item[8 + 3 * i:8 + 3 * i + 3]) for i in range(16)]
    assert rgb == [tuple(c) for c in ppd.EGA_STANDARD_PALETTE]


@pytest.mark.parametrize("pid,letter", [
    (0, "A"), (75, "A"), (76, "B"), (137, "B"), (138, "C"), (163, "C"),
    (164, "D"), (192, "D"), (193, "E"), (226, "E"), (227, "F"), (255, "F"),
])
def test_pic_letter_bands_follow_l541a(pid, letter):
    assert gpc.pic_letter(pid) == letter


def test_pic_letter_refuses_out_of_range():
    with pytest.raises(gpc.Refusal):
        gpc.pic_letter(256)


def test_design_name_is_per_id_lowercase_ctl():
    assert gpc.design_name(4) == "pica1004.ctl"
    assert gpc.design_name(200) == "pice1200.ctl"
    assert gpc.design_name(255) == "picf1255.ctl"


def test_glib_leaf_is_big_endian_even_and_parses():
    items = [b"\x00" * 8, b"\x11" * 10]
    leaf = gpc.glib_leaf(items)
    count, offs = prequant.parse_glib(leaf)
    assert count == 2
    assert len(leaf) % 2 == 0
    assert struct.unpack(">I", leaf[4:8])[0] == len(leaf)
    assert leaf[offs[0]:offs[1]] == items[0]
    assert leaf[offs[1]:offs[2]] == items[1]


# --------------------------------------------------------------------------
# Round trip through the repo reader (tools/artview.py)
# --------------------------------------------------------------------------


def test_round_trip_small_grid():
    frame = frame_of(ega_grid(8, 3, seed=1))
    glib = gpc.picture_glib(frame)
    gpc.verify(glib, frame)
    w, h, idx, _rgb = gpc.decode_picture(glib)
    assert (w, h) == (8, 3)
    assert idx == list(frame.indices)


def test_round_trip_88x88_random_grid():
    frame = frame_of(ega_grid(88, 88, seed=2))
    gpc.verify(gpc.picture_glib(frame), frame)


def test_round_trip_long_runs_and_all_sixteen_colours():
    # long runs exercise PackBits repeat codes; the 16 colours exercise the window.
    grid = [[(y // 5) % 16] * 88 for y in range(88)]
    grid[7] = [i % 16 for i in range(88)]
    frame = frame_of(grid)
    gpc.verify(gpc.picture_glib(frame), frame)


def test_picture_width_must_be_multiple_of_eight():
    frame = ppd.Frame(12, 2, bytes(24))
    with pytest.raises(gpc.Refusal):
        gpc.picture_glib(frame)


def test_verify_detects_a_different_picture():
    a = frame_of(ega_grid(16, 4, seed=3))
    b = frame_of(ega_grid(16, 4, seed=4))
    with pytest.raises(gpc.Refusal):
        gpc.verify(gpc.picture_glib(a), b)


# --------------------------------------------------------------------------
# Frame 0 extraction
# --------------------------------------------------------------------------


def test_frame0_is_the_first_frame_only():
    f0 = ega_grid(16, 4, seed=5)
    f1 = ega_grid(16, 4, seed=6)
    got = gpc.frame0(anim_block([f0, f1]))
    assert (got.width, got.height) == (16, 4)
    assert list(got.indices) == [v for row in f0 for v in row]


def test_frame0_refuses_non_anim_bytes():
    with pytest.raises(gpc.Refusal):
        gpc.frame0(b"\x00" * 5)


# --------------------------------------------------------------------------
# Synthetic install: block selection, listing, conversion
# --------------------------------------------------------------------------


def test_convert_block_by_id_writes_pica_name(tmp_path):
    f_a = ega_grid(16, 8, seed=7)
    f_b = ega_grid(16, 8, seed=8)
    blob = dax([(7, anim_block([f_a, f_b])), (9, anim_block([f_b]))])
    inst = install_with(tmp_path, "PIC1.DAX", blob)
    name, glib, frame = gpc.convert_block(inst, "PIC1", block_id=7)
    assert name == "pica1007.ctl"
    gpc.verify(glib, frame)
    assert list(frame.indices) == [v for row in f_a for v in row]


def test_convert_block_id_override(tmp_path):
    grid = ega_grid(16, 8, seed=9)
    inst = install_with(tmp_path, "PIC2.DAX", dax([(3, anim_block([grid]))]))
    name, _glib, _frame = gpc.convert_block(inst, "PIC2.DAX", block_id=3, picture_id=77)
    assert name == "picb1077.ctl"


def test_repeated_block_id_needs_index(tmp_path):
    g = ega_grid(16, 8, seed=10)
    inst = install_with(tmp_path, "PIC3.DAX", dax([(5, anim_block([g])), (5, anim_block([g]))]))
    with pytest.raises(gpc.Refusal):
        gpc.convert_block(inst, "PIC3", block_id=5)
    name, _glib, _frame = gpc.convert_block(inst, "PIC3", index=1)
    assert name == "pica1005.ctl"


def test_missing_block_and_missing_file_are_refused(tmp_path):
    inst = install_with(tmp_path, "PIC1.DAX", dax([(1, anim_block([ega_grid(8, 2, 11)]))]))
    with pytest.raises(gpc.Refusal):
        gpc.convert_block(inst, "PIC1", block_id=99)
    with pytest.raises(gpc.Refusal):
        gpc.convert_block(inst, "PIC8", block_id=1)


def test_list_marks_non_anim_block_refused(tmp_path):
    inst = install_with(tmp_path, "PIC1.DAX",
                        dax([(1, anim_block([ega_grid(16, 4, 12)])), (2, b"\x00" * 7)]))
    rows = gpc.list_blocks(inst, "PIC1")
    assert rows[0].picture_ok and (rows[0].width, rows[0].height) == (16, 4)
    assert not rows[1].picture_ok
    text = gpc.format_list(rows)
    assert "refused" in text and "16x4" in text


def test_out_dir_must_sit_under_data_and_outside_install(tmp_path):
    inst = install_with(tmp_path, "PIC1.DAX", dax([]))
    with pytest.raises(gpc.Refusal):
        gpc.validate_out_dir(inst, tmp_path / "out")
    with pytest.raises(gpc.Refusal):
        gpc.validate_out_dir(inst, inst / "data" / "x")
    assert gpc.validate_out_dir(inst, tmp_path / "data" / "new").name == "new"


def test_out_dir_must_be_empty(tmp_path):
    inst = install_with(tmp_path, "PIC1.DAX", dax([]))
    out = tmp_path / "data" / "full"
    out.mkdir(parents=True)
    (out / "stray.txt").write_text("x")
    with pytest.raises(gpc.Refusal):
        gpc.validate_out_dir(inst, out)


def test_main_end_to_end_writes_and_refuses(tmp_path, capsys):
    grid = ega_grid(16, 8, seed=13)
    inst = install_with(tmp_path, "PIC4.DAX", dax([(6, anim_block([grid]))]))
    out = tmp_path / "data" / "pic4"
    rc = gpc.main(["--install", str(inst), "--pic-file", "PIC4", "--block", "6", "--out", str(out)])
    assert rc == 0
    written = (out / "pica1006.ctl").read_bytes()
    frame = frame_of(grid)
    gpc.verify(written, frame)
    rc = gpc.main(["--install", str(inst), "--pic-file", "PIC4", "--block", "6"])
    assert rc == 2
    assert "refused" in capsys.readouterr().err


def test_main_list_exits_zero(tmp_path, capsys):
    inst = install_with(tmp_path, "PIC1.DAX", dax([(1, anim_block([ega_grid(8, 2, 14)]))]))
    assert gpc.main(["--install", str(inst), "--pic-file", "PIC1", "--list"]) == 0
    assert "8x2" in capsys.readouterr().out


# --------------------------------------------------------------------------
# Real install (skipped when absent)
# --------------------------------------------------------------------------


@pytest.mark.skipif(not REAL_INSTALL.is_dir(), reason="retail Pool of Radiance install not present")
def test_real_install_every_pic_block_round_trips(tmp_path):
    files = sorted(p.name for p in REAL_INSTALL.iterdir()
                   if p.name.upper() in {"PIC%d.DAX" % n for n in range(1, 9)})
    assert files, "no PIC1-8 DAX files in the install"
    converted = 0
    for name in files:
        pic = name.rsplit(".", 1)[0]
        for row in gpc.list_blocks(REAL_INSTALL, pic):
            assert row.picture_ok, "%s block %d: %s" % (name, row.block_id, row.note)
            assert (row.width, row.height) == (88, 88), "%s block %d" % (name, row.block_id)
            data, entries, base = gpc.load_dax(gpc.resolve_source(REAL_INSTALL, pic))
            entry = gpc.select_block(entries, row.block_id, None)
            frame = gpc.frame0(gpc.raw_of(data, base, entry))
            out_name, glib, _ = gpc.convert_block(REAL_INSTALL, pic, index=row.index)
            assert out_name == gpc.design_name(row.block_id)
            gpc.verify(glib, frame)
            converted += 1
    assert converted >= 92
