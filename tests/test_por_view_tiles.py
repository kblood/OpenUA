"""Tests for tools/por_view_tiles.py (Pool of Radiance view screenshot -> 8X8D tile hits).

All fixtures are synthetic: PNGs and 8X8D DAX files are written to pytest's
tmp_path. No retail data is read, and no process is spawned; main(argv) is
called directly.

These pin the PNG reader, the EGA frame sampling, the cell packing and the
tile lookup. They do not prove that any cell is a wall or that any tile binds to
a WALLDEF slot: the tool is observation only.
"""
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import por_view_tiles as pvt  # noqa: E402
import por_8x8d as p8  # noqa: E402

ORIGIN = (8, 51)
VIEW = (24, 24)
CLIENT_W = 640
CLIENT_H = 400
SHOT_W = ORIGIN[0] + CLIENT_W + 8     # 656
SHOT_H = ORIGIN[1] + CLIENT_H + 8     # 459

# Three non-zero synthetic tiles (packed 4-bpp, 32 bytes each).
TILE_A = bytes((i * 37 + 11) & 0xFF for i in range(32))
TILE_B = bytes((i * 91 + 5) & 0xFF for i in range(32))
TILE_C = bytes((i * 13 + 200) & 0xFF for i in range(32))

# Known cell placements in view-cell coordinates (cx, cy).
CELL_A = (2, 3)   # holds TILE_A; TILE_A is also in a second archive
CELL_B = (4, 5)   # holds TILE_B
CELL_DIAG = (6, 6)  # a diagonal ramp that no tile matches


# ---- synthetic PNG writer (test-only) ---------------------------------------

def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def encode_png(rows, ctype=2, depth=8, interlace=0, filters=(0,)) -> bytes:
    """Encode rows of (r, g, b) tuples. Filter types cycle through `filters`
    per scanline. Filter 0 takes a fast path, so large fixtures stay quick."""
    h = len(rows)
    w = len(rows[0])
    bpp = 3 if ctype == 2 else 4
    raw = bytearray()
    prev = bytearray(w * bpp)
    for y, row in enumerate(rows):
        line = bytearray()
        for rgb in row:
            line += bytes(rgb) if ctype == 2 else bytes(rgb) + b"\xff"
        f = filters[y % len(filters)]
        if f == 0:
            out = line
        else:
            out = bytearray(len(line))
            for x in range(len(line)):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                pred = {1: a, 2: b, 3: (a + b) >> 1, 4: _paeth(a, b, c)}[f]
                out[x] = (line[x] - pred) & 0xFF
        raw.append(f)
        raw += out
        prev = line
    ihdr = struct.pack(">IIBBBBB", w, h, depth, ctype, 0, 0, interlace)

    def chunk(tag: bytes, body: bytes) -> bytes:
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


# ---- synthetic DAX writer (test-only) ---------------------------------------

def literal_rle(data: bytes) -> bytes:
    """Signed-byte RLE with literal runs only: control c < 0x80 copies c+1 bytes."""
    out = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def tile_block(tiles) -> bytes:
    """A standard-frame 8X8D block: height 8, width_div8 1, x 0, y 0, item count,
    8 bytes of editor metadata, then the tiles."""
    header = struct.pack("<HHHH", 8, 1, 0, 0) + bytes([len(tiles)]) + bytes(8)
    assert len(header) == 17
    return header + b"".join(tiles)


def dax_bytes(blocks) -> bytes:
    """blocks: list of (block_id, comp_bytes, raw_size). Builds the 2-byte TOC size,
    9-byte TOC entries (u8 id, u32 offset, u16 raw, u16 comp) and a contiguous
    data section."""
    toc = bytearray()
    data = bytearray()
    for bid, comp, raw_size in blocks:
        toc += struct.pack("<BIHH", bid, len(data), raw_size, len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def write_install(root: Path) -> Path:
    """A synthetic POOLRAD folder with two 8X8D archives and an unrelated DAX."""
    root.mkdir(parents=True, exist_ok=True)
    good = tile_block([TILE_A, TILE_B, TILE_C])
    corrupt = b"\x80"                      # repeat run with no value byte
    bad_header = b"\x08\x00\x02\x00" + good[4:]   # width_div8 = 2
    bad_length = tile_block([TILE_A, TILE_B])[:-1]  # 1 byte short of its count
    # 8X8D1.DAX: block 5 holds the three tiles; block 9 is corrupt RLE; block 7 a
    # bad header; block 8 a length mismatch.
    (root / "8X8D1.DAX").write_bytes(dax_bytes([
        (5, literal_rle(good), len(good)),
        (9, corrupt, 17),
        (7, literal_rle(bad_header), len(bad_header)),
        (8, literal_rle(bad_length), len(bad_length)),
    ]))
    # 8X8D2.DAX: TILE_A again, as its tile 2, so CELL_A has two hits.
    other = tile_block([TILE_B, TILE_C, TILE_A])
    (root / "8X8D2.DAX").write_bytes(dax_bytes([(1, literal_rle(other), len(other))]))
    # A DAX that the scanner must ignore.
    (root / "GEO1.DAX").write_bytes(dax_bytes([(1, literal_rle(b"xyz"), 3)]))
    return root


# ---- frame and screenshot helpers -------------------------------------------

EGA_RGB = {v: k for k, v in pvt.EGA_RGB_TO_INDEX.items()}


def tile_indices(tile: bytes) -> list[int]:
    """Unpack a 32-byte packed tile to 64 palette indices, row-major."""
    out = []
    for y in range(8):
        for x in range(8):
            b = tile[y * 4 + x // 2]
            out.append((b >> 4) if x % 2 == 0 else (b & 0x0F))
    return out


def make_frame() -> list[list[int]]:
    """A 320x200 index frame: black, with TILE_A at CELL_A, TILE_B at CELL_B and
    a diagonal ramp at CELL_DIAG (matches nothing)."""
    frame = [[0] * 320 for _ in range(200)]

    def put(cell, indices):
        cx, cy = cell
        x0 = VIEW[0] + 8 * cx
        y0 = VIEW[1] + 8 * cy
        for r in range(8):
            for c in range(8):
                frame[y0 + r][x0 + c] = indices[r * 8 + c]

    put(CELL_A, tile_indices(TILE_A))
    put(CELL_B, tile_indices(TILE_B))
    put(CELL_DIAG, [(x + y) & 7 for y in range(8) for x in range(8)])
    return frame


def frame_to_rgb(frame, w=SHOT_W, h=SHOT_H, origin=ORIGIN):
    """Screenshot rows with each frame pixel doubled to a 2x2 block at the origin."""
    ox, oy = origin
    rows = [[(0, 0, 0)] * w for _ in range(h)]
    for y in range(200):
        for x in range(320):
            rgb = EGA_RGB[frame[y][x]]
            for dy in (0, 1):
                for dx in (0, 1):
                    rows[oy + 2 * y + dy][ox + 2 * x + dx] = rgb
    return rows


def write_shot(path: Path, rows, ctype=2, **kw) -> Path:
    path.write_bytes(encode_png(rows, ctype=ctype, **kw))
    return path


def make_install_and_shot(tmp_path: Path, frame=None, ctype=6):
    install = write_install(tmp_path / "POOLRAD")
    shot = write_shot(tmp_path / "start.png", frame_to_rgb(frame or make_frame()), ctype=ctype)
    return install, shot


def run_main(argv, capsys=None):
    code = pvt.main([str(a) for a in argv])
    out = capsys.readouterr() if capsys is not None else None
    return code, out


# ---- PNG reader --------------------------------------------------------------

def test_read_png_round_trip_all_filter_types(tmp_path):
    rows = [[((x * 37 + y * 11) & 0xFF, (x * 5) & 0xFF, (y * 29) & 0xFF) for x in range(7)]
            for y in range(6)]
    for ctype in (2, 6):
        p = tmp_path / ("f%d.png" % ctype)
        p.write_bytes(encode_png(rows, ctype=ctype, filters=(0, 1, 2, 3, 4)))
        w, h, px = pvt.read_png(p)
        assert (w, h) == (7, 6)
        assert px == rows


def test_read_png_refuses_interlaced(tmp_path):
    p = tmp_path / "il.png"
    p.write_bytes(encode_png([[(0, 0, 0)] * 4] * 4, interlace=1))
    with pytest.raises(pvt.PorViewError, match="interlaced"):
        pvt.read_png(p)


def test_read_png_refuses_non_8bit_and_palette(tmp_path):
    p = tmp_path / "d16.png"
    p.write_bytes(encode_png([[(0, 0, 0)] * 4] * 4, depth=16))
    with pytest.raises(pvt.PorViewError, match="bit depth"):
        pvt.read_png(p)
    p2 = tmp_path / "pal.png"
    p2.write_bytes(encode_png([[(0, 0, 0)] * 4] * 4, ctype=3))
    with pytest.raises(pvt.PorViewError, match="colour type"):
        pvt.read_png(p2)


def test_read_png_refuses_bad_signature(tmp_path):
    p = tmp_path / "x.png"
    p.write_bytes(b"GIF89a" + bytes(20))
    with pytest.raises(pvt.PorViewError, match="signature"):
        pvt.read_png(p)


# ---- frame sampling ----------------------------------------------------------

def test_frame_round_trip_known_cells():
    frame = make_frame()
    rows = frame_to_rgb(frame)
    assert pvt.to_ega_frame(rows, ORIGIN) == frame


def test_off_palette_pixel_is_named(tmp_path):
    rows = frame_to_rgb(make_frame())
    # Frame pixel (x=3, y=7) -> screenshot (8+6, 51+14). Paint its 2x2 block off-palette.
    sx, sy = ORIGIN[0] + 6, ORIGIN[1] + 14
    for dy in (0, 1):
        for dx in (0, 1):
            rows[sy + dy][sx + dx] = (1, 2, 3)
    with pytest.raises(pvt.PorViewError) as exc:
        pvt.to_ega_frame(rows, ORIGIN)
    msg = str(exc.value)
    assert "frame (x=3, y=7)" in msg
    assert "screenshot (14, 65)" in msg
    assert "(1, 2, 3)" in msg


def test_non_doubled_image_is_refused(tmp_path):
    rows = frame_to_rgb(make_frame())
    # Break one 2x2 block: the sample at frame (5,5) stays on-palette, a neighbour differs.
    rows[ORIGIN[1] + 2 * 5 + 1][ORIGIN[0] + 2 * 5] = (255, 255, 255)
    with pytest.raises(pvt.PorViewError, match="not pixel-doubled"):
        pvt.to_ega_frame(rows, ORIGIN)


def test_screenshot_too_small_is_refused():
    rows = [[(0, 0, 0)] * 100 for _ in range(100)]
    with pytest.raises(pvt.PorViewError, match="does not fit"):
        pvt.to_ega_frame(rows, ORIGIN)


# ---- cells and packing -------------------------------------------------------

def test_cells_shape_and_pack_matches_8x8d_layout(tmp_path):
    grid = pvt.cells(make_frame(), VIEW)
    assert len(grid) == 11 and all(len(r) == 11 for r in grid)
    assert all(len(c) == 64 for r in grid for c in r)
    cx, cy = CELL_A
    assert pvt.pack_cell(grid[cy][cx]) == TILE_A
    # Cross-check against the repo's own tile decoder: pack(decode(tile)) == tile.
    raw = tile_block([TILE_A])
    decoded = p8.decode_tiles(raw, 1)
    assert list(decoded) == tile_indices(TILE_A)
    assert pvt.pack_cell(tuple(decoded)) == TILE_A


def test_view_out_of_bounds_is_refused():
    with pytest.raises(pvt.PorViewError, match="does not fit"):
        pvt.cells(make_frame(), (300, 0))


# ---- tile index --------------------------------------------------------------

def test_build_tile_index_counts_skips_and_ignores_other_dax(tmp_path):
    install = write_install(tmp_path / "POOLRAD")
    stats: dict = {}
    index = pvt.build_tile_index(install, stats)
    assert index[TILE_A] == [("8X8D1.DAX", 5, 0), ("8X8D2.DAX", 1, 2)]
    assert index[TILE_B] == [("8X8D1.DAX", 5, 1), ("8X8D2.DAX", 1, 0)]
    assert TILE_C in index
    assert stats["files"] == ["8X8D1.DAX", "8X8D2.DAX"]
    reasons = sorted(s["reason"] for s in stats["blocks_skipped"])
    assert reasons == ["bad-header", "bad-length", "rle-error"]
    assert stats["blocks_indexed"] == 2
    assert stats["files_failed"] == []


def test_corrupt_dax_file_is_counted_not_fatal(tmp_path):
    install = write_install(tmp_path / "POOLRAD")
    (install / "8X8D3.DAX").write_bytes(b"\x09\x00" + bytes(20))  # TOC size not a multiple of 9
    stats: dict = {}
    index = pvt.build_tile_index(install, stats)
    assert TILE_A in index
    assert [f["file"] for f in stats["files_failed"]] == ["8X8D3.DAX"]


def test_build_tile_index_refuses_missing_install(tmp_path):
    with pytest.raises(pvt.PorViewError, match="not found"):
        pvt.build_tile_index(tmp_path / "nowhere")


# ---- main: report ------------------------------------------------------------

def test_round_trip_matched_unmatched_and_multi_hit(tmp_path, capsys):
    install, shot = make_install_and_shot(tmp_path)
    out = tmp_path / "report.json"
    code, cap = run_main(["--install", install, "--out", out, shot], capsys)
    assert code == 0, cap.err
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.por-view-tiles"
    assert rep["playable"] is False
    assert rep["binds_wall_slot"] is False
    by_hex = {c["packed_hex"]: c for c in rep["cells"]}
    a = by_hex[TILE_A.hex()]
    assert a["status"] == "matched"
    assert a["positions"] == [list(CELL_A)]
    assert a["tile_hit_count"] == 2
    assert a["tile_hits"] == [
        {"file": "8X8D1.DAX", "block": 5, "tile": 0},
        {"file": "8X8D2.DAX", "block": 1, "tile": 2},
    ]
    b = by_hex[TILE_B.hex()]
    assert b["status"] == "matched" and b["positions"] == [list(CELL_B)]
    assert b["tile_hits"][0] == {"file": "8X8D1.DAX", "block": 5, "tile": 1}


def test_unmatched_cells_are_listed_not_dropped(tmp_path, capsys):
    install, shot = make_install_and_shot(tmp_path)
    out = tmp_path / "report.json"
    run_main(["--install", install, "--out", out, shot], capsys)
    rep = json.loads(out.read_text(encoding="utf-8"))
    diag = [c for c in rep["cells"] if c["positions"] == [list(CELL_DIAG)]]
    assert len(diag) == 1
    assert diag[0]["status"] == "unmatched"
    assert diag[0]["tile_hits"] == [] and diag[0]["tile_hit_count"] == 0
    assert list(CELL_DIAG) in rep["unmatched_positions"]
    grid = rep["grid"]
    assert grid["positions"] == 121
    assert grid["positions_matched"] == 2
    assert grid["positions_unmatched"] == 119
    assert grid["positions_matched"] + grid["positions_unmatched"] == 121
    # Flat black cells are marked as flat, and are not counted as matches.
    black = [c for c in rep["cells"] if c["colours"] == [0]]
    assert black and all(c["flat"] and c["status"] == "unmatched" for c in black)


def test_tile_index_summary_reports_skips(tmp_path, capsys):
    install, shot = make_install_and_shot(tmp_path)
    out = tmp_path / "report.json"
    run_main(["--install", install, "--out", out, shot], capsys)
    rep = json.loads(out.read_text(encoding="utf-8"))
    ti = rep["tile_index"]
    assert ti["blocks_skipped"] == 3
    assert ti["skipped_by_reason"] == {"bad-header": 1, "bad-length": 1, "rle-error": 1}
    assert ti["files_failed"] == []


def test_ram_search_finds_planted_tile(tmp_path, capsys):
    install, shot = make_install_and_shot(tmp_path)
    ram = bytearray(b"\x5a" * 4096)
    ram[1234:1234 + 32] = TILE_A
    ram[3000:3000 + 32] = TILE_A
    ram_path = tmp_path / "ram.bin"
    ram_path.write_bytes(bytes(ram))
    out = tmp_path / "report.json"
    code, _ = run_main(["--install", install, "--ram", ram_path, "--out", out, shot], capsys)
    assert code == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    a = [c for c in rep["cells"] if c["packed_hex"] == TILE_A.hex()][0]
    assert a["ram_offsets"] == [1234, 3000]
    assert a["ram_match_count"] == 2
    b = [c for c in rep["cells"] if c["packed_hex"] == TILE_B.hex()][0]
    assert b["ram_match_count"] == 0 and b["ram_offsets"] == []


def test_find_offsets_caps_at_four_and_counts_all():
    data = bytes(3) + TILE_A * 1 + bytes(2) + TILE_A * 5
    offs, total = pvt.find_offsets(data, TILE_A)
    assert total == 6
    assert len(offs) == pvt.RAM_OFFSET_CAP == 4
    assert offs == sorted(offs)


def test_json_is_deterministic_and_has_no_absolute_paths(tmp_path, capsys):
    install, shot = make_install_and_shot(tmp_path)
    out1 = tmp_path / "r1.json"
    out2 = tmp_path / "r2.json"
    run_main(["--install", install, "--out", out1, shot], capsys)
    run_main(["--install", install, "--out", out2, shot], capsys)
    assert out1.read_bytes() == out2.read_bytes()
    text = out1.read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert str(install) not in text
    assert "POOLRAD" in text  # folder name only


def test_refusals_exit_2_and_stderr_names_them(tmp_path, capsys):
    install, shot = make_install_and_shot(tmp_path)
    interlaced = tmp_path / "il.png"
    interlaced.write_bytes(encode_png(frame_to_rgb(make_frame()), interlace=1))
    code, cap = run_main(["--install", install, interlaced], capsys)
    assert code == 2 and "interlaced" in cap.err

    code, cap = run_main(["--install", install, shot, "--view", "300,0"], capsys)
    assert code == 2 and "does not fit" in cap.err

    code, cap = run_main(["--install", install, shot, "--origin", "x"], capsys)
    assert code == 2 and "--origin" in cap.err

    code, cap = run_main(["--install", install, shot,
                          "--out", install / "report.json"], capsys)
    assert code == 2 and "inside the install" in cap.err
    assert not (install / "report.json").exists()


def test_cli_origin_and_view_flags_are_honoured(tmp_path, capsys):
    frame = make_frame()
    install = write_install(tmp_path / "POOLRAD")
    shifted = [[(0, 0, 0)] * (SHOT_W + 16) for _ in range(SHOT_H + 10)]
    src = frame_to_rgb(frame)
    for y in range(SHOT_H):
        for x in range(SHOT_W):
            shifted[y + 10][x + 16] = src[y][x]
    shot = write_shot(tmp_path / "shifted.png", shifted, ctype=2)
    out = tmp_path / "r.json"
    code, _ = run_main(["--install", install, "--origin", "24,61", "--out", out, shot], capsys)
    assert code == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["grid"]["positions_matched"] == 2


def test_pack_cell_rejects_out_of_range_index():
    with pytest.raises(pvt.PorViewError):
        pvt.pack_cell(tuple([16] + [0] * 63))
