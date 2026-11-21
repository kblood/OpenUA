#!/usr/bin/env python3
"""Status: observation-only. Binds no wall slot; playable: false.

Pool of Radiance first-person view: DOSBox-X window screenshot -> 320x200
EGA index frame -> 11x11 cells of the 88x88 view -> 8X8D tile hits.

What it does
  * Reads one PNG (8-bit, non-interlaced, RGB or RGBA; anything else is
    refused). Chunk CRCs are checked; every scanline filter is undone.
  * Samples the pixel-doubled client area: frame pixel (x, y) is the screenshot
    pixel at (ox + 2x, oy + 2y), default origin (8, 51). Every sampled pixel
    must be one of the 16 standard EGA colours, and each 2x2 block it came from
    must be uniform. An off-palette pixel is refused and named; a screenshot
    that is not pixel-doubled is refused.
  * Cuts the view (default origin (24, 24), size 88x88) into 11x11 cells of
    8x8 pixels and packs each cell to the 8X8D tile layout: 32 bytes, row-major,
    4 bits per pixel, high nibble = even x (tools/por_8x8d.py decode_tiles).
  * Builds a tile index from every 8X8D*.DAX in an explicit install folder
    (opened "rb", never written). Blocks whose header is not 08 00 01 00 or
    whose length does not match their item count, and blocks or files that fail
    to decode, are counted and reported, not fatal.
  * Reports, per DISTINCT cell pattern, the colour set, the grid positions, the
    exact tile hits (capped at 6, sorted by file/block/tile), and with --ram the
    first 4 linear offsets where the packed 32 bytes occur in a RAM dump.
    Cells that match nothing are listed as unmatched, never dropped.

What it does NOT claim
  * Observation only. A hit says only that the cell's 32 packed bytes equal a
    tile's 32 packed bytes in that DAX block. It binds no wall slot, asserts no
    WALLDEF or 8X8D mapping, and does not establish the palette or tile order
    of the screen.
  * A uniform or flat cell (one colour, or a near-empty pattern) can match many
    tiles, or the same tile in several blocks. Such hits are NOT evidence of a
    binding. The report marks flat cells and gives the total hit count.

Usage
  python3 tools/por_view_tiles.py SCREENSHOT.png --install "G:/Games/Pool of Radiance/POOLRAD" \\
      [--ram RAM.bin] [--out report.json] [--origin X,Y] [--view X,Y]

Output (deterministic: sorted keys, no timestamps, no absolute paths): schema
openua.por-view-tiles, playable: false. Exit 0 on success; 2 on a named refusal.

Stdlib only. Tile and DAX helpers come from tools/por_map.py and
tools/por_8x8d.py; nothing is copied from them.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Optional

from por_8x8d import HEADER_SIZE, TILE_BYTES, parse_header
from por_map import PorMapError, parse_dax, rle_decode

SCHEMA = "openua.por-view-tiles"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_view_tiles.py"

FRAME_W = 320
FRAME_H = 200
CLIENT_W = 2 * FRAME_W          # 640: the pixel-doubled client area
CLIENT_H = 2 * FRAME_H          # 400
DEFAULT_ORIGIN = (8, 51)        # DOSBox-X client origin in the window PNG
DEFAULT_VIEW = (24, 24)         # first-person view origin in the 320x200 frame
VIEW_SIZE = 88
CELL = 8
CELLS = VIEW_SIZE // CELL       # 11 x 11 cells
TILE_HEADER_HEIGHT = b"\x08\x00\x01\x00"   # height 8, width_div8 1 (LE u16 pair)
TILE_HIT_CAP = 6
RAM_OFFSET_CAP = 4
DAX_NAME_RE = re.compile(r"^8X8D\d*\.DAX$", re.IGNORECASE)

# The 16 standard EGA colours (same table as the probe in data/work/por-survey).
EGA_RGB_TO_INDEX = {
    (0, 0, 0): 0, (0, 0, 170): 1, (0, 170, 0): 2, (0, 170, 170): 3,
    (170, 0, 0): 4, (170, 0, 170): 5, (170, 85, 0): 6, (170, 170, 170): 7,
    (85, 85, 85): 8, (85, 85, 255): 9, (85, 255, 85): 10, (85, 255, 255): 11,
    (255, 85, 85): 12, (255, 85, 255): 13, (255, 255, 85): 14, (255, 255, 255): 15,
}

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


class PorViewError(Exception):
    """A named refusal: the screenshot, the install, the output or an argument.
    The message says which."""


# --------------------------------------------------------------------------
# PNG reader (8-bit, non-interlaced, RGB or RGBA)
# --------------------------------------------------------------------------

def _unfilter(raw: bytes, w: int, h: int, bpp: int) -> bytes:
    """Undo the per-scanline PNG filters (types 0..4) and return the pixel bytes."""
    stride = w * bpp
    if len(raw) != h * (1 + stride):
        raise PorViewError("PNG image data is %d bytes, expected %d for %dx%d"
                           % (len(raw), h * (1 + stride), w, h))
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        line = bytearray(raw[p + 1:p + 1 + stride])
        p += 1 + stride
        if f == 0:
            pass
        elif f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif f == 3:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                pa = abs(b - c)
                pb = abs(a - c)
                pc = abs(a + b - 2 * c)
                if pa <= pb and pa <= pc:
                    pr = a
                elif pb <= pc:
                    pr = b
                else:
                    pr = c
                line[x] = (line[x] + pr) & 0xFF
        else:
            raise PorViewError("PNG scanline %d has unknown filter type %d" % (y, f))
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return bytes(out)


def read_png(path) -> tuple[int, int, list[list[tuple[int, int, int]]]]:
    """Return (width, height, rows) with rows[y][x] = (r, g, b). Alpha is dropped.
    Refuses, with PorViewError, anything but an 8-bit, non-interlaced RGB or RGBA
    PNG, and any PNG whose chunks, CRCs or image data do not check out."""
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:8] != PNG_SIGNATURE:
        raise PorViewError("not a PNG file (bad signature)")
    pos = 8
    ihdr = None
    idat = bytearray()
    seen_end = False
    while pos < len(data):
        if pos + 12 > len(data):
            raise PorViewError("PNG chunk header truncated at byte %d" % pos)
        (length,) = struct.unpack_from(">I", data, pos)
        tag = data[pos + 4:pos + 8]
        body_end = pos + 8 + length
        if body_end + 4 > len(data):
            raise PorViewError("PNG chunk %r truncated at byte %d" % (tag, pos))
        body = data[pos + 8:body_end]
        (crc,) = struct.unpack_from(">I", data, body_end)
        if zlib.crc32(tag + body) & 0xFFFFFFFF != crc:
            raise PorViewError("PNG chunk %r has a bad CRC" % tag)
        pos = body_end + 4
        if tag == b"IHDR":
            if ihdr is not None or length != 13:
                raise PorViewError("PNG IHDR is duplicated or malformed")
            ihdr = struct.unpack(">IIBBBBB", body)
        elif tag == b"IDAT":
            if ihdr is None:
                raise PorViewError("PNG IDAT precedes IHDR")
            idat += body
        elif tag == b"IEND":
            seen_end = True
            break
    if ihdr is None:
        raise PorViewError("PNG has no IHDR chunk")
    if not seen_end or not idat:
        raise PorViewError("PNG has no image data or no IEND chunk")
    w, h, depth, ctype, comp, filt, interlace = ihdr
    if depth != 8:
        raise PorViewError("PNG bit depth is %d; only 8-bit is supported" % depth)
    if ctype not in (2, 6):
        raise PorViewError("PNG colour type %d is not RGB (2) or RGBA (6)" % ctype)
    if interlace != 0:
        raise PorViewError("PNG is interlaced; only non-interlaced images are supported")
    if comp != 0 or filt != 0:
        raise PorViewError("PNG compression or filter method is not 0")
    if w == 0 or h == 0:
        raise PorViewError("PNG has zero width or height")
    try:
        raw = zlib.decompress(bytes(idat))
    except zlib.error as exc:
        raise PorViewError("PNG image data does not inflate: %s" % exc)
    bpp = 3 if ctype == 2 else 4
    pix = _unfilter(raw, w, h, bpp)
    stride = w * bpp
    rows = []
    for y in range(h):
        row = pix[y * stride:(y + 1) * stride]
        rows.append([tuple(row[x * bpp:x * bpp + 3]) for x in range(w)])
    return w, h, rows


# --------------------------------------------------------------------------
# Frame, view, cells, packing
# --------------------------------------------------------------------------

def to_ega_frame(px, origin: tuple[int, int] = DEFAULT_ORIGIN) -> list[list[int]]:
    """Return the 200 x 320 EGA index frame. Frame pixel (x, y) is screenshot
    pixel (ox + 2x, oy + 2y). Raises PorViewError on an off-palette sample (the
    first one in row-major order, named with its frame and screenshot position
    and RGB) or on a 2x2 block that is not uniform (not pixel-doubled)."""
    ox, oy = origin
    if ox < 0 or oy < 0:
        raise PorViewError("client origin %d,%d is negative" % (ox, oy))
    h = len(px)
    w = len(px[0]) if h else 0
    if ox + CLIENT_W > w or oy + CLIENT_H > h:
        raise PorViewError("screenshot is %dx%d; a %dx%d client area at origin %d,%d does not fit"
                           % (w, h, CLIENT_W, CLIENT_H, ox, oy))
    frame = []
    for y in range(FRAME_H):
        sy = oy + 2 * y
        row = []
        for x in range(FRAME_W):
            sx = ox + 2 * x
            rgb = px[sy][sx]
            idx = EGA_RGB_TO_INDEX.get(rgb)
            if idx is None:
                raise PorViewError(
                    "off-palette pixel at frame (x=%d, y=%d) = screenshot (%d, %d), RGB %s; "
                    "not a standard EGA colour" % (x, y, sx, sy, rgb))
            if px[sy][sx + 1] != rgb or px[sy + 1][sx] != rgb or px[sy + 1][sx + 1] != rgb:
                raise PorViewError(
                    "2x2 block at screenshot (%d, %d) is not uniform (frame x=%d, y=%d); "
                    "the screenshot is not pixel-doubled from origin %d,%d"
                    % (sx, sy, x, y, ox, oy))
            row.append(idx)
        frame.append(row)
    return frame


def cells(frame: list[list[int]], view: tuple[int, int] = DEFAULT_VIEW) -> list[list[tuple[int, ...]]]:
    """Cut the 88x88 view at `view` into an 11x11 grid. Returns grid[cy][cx], each
    entry a 64-tuple of EGA indices, row-major (index = y*8 + x)."""
    vx, vy = view
    if vx < 0 or vy < 0 or vx + VIEW_SIZE > FRAME_W or vy + VIEW_SIZE > FRAME_H:
        raise PorViewError("view origin %d,%d with size %d does not fit the %dx%d frame"
                           % (vx, vy, VIEW_SIZE, FRAME_W, FRAME_H))
    grid = []
    for cy in range(CELLS):
        row = []
        for cx in range(CELLS):
            x0 = vx + CELL * cx
            y0 = vy + CELL * cy
            row.append(tuple(frame[y0 + r][x0 + c] for r in range(CELL) for c in range(CELL)))
        grid.append(row)
    return grid


def pack_cell(cell) -> bytes:
    """Pack a 64-tuple of EGA indices (0..15) into the 32-byte 8X8D tile layout:
    4 bytes per row, high nibble = even x, as in tools/por_8x8d.py decode_tiles."""
    if len(cell) != CELL * CELL:
        raise PorViewError("cell has %d pixels, expected 64" % len(cell))
    out = bytearray(TILE_BYTES)
    for y in range(CELL):
        for x in range(0, CELL, 2):
            hi = cell[y * CELL + x]
            lo = cell[y * CELL + x + 1]
            if not (0 <= hi <= 15 and 0 <= lo <= 15):
                raise PorViewError("cell pixel outside 0..15: %d, %d" % (hi, lo))
            out[y * (CELL // 2) + x // 2] = (hi << 4) | lo
    return bytes(out)


# --------------------------------------------------------------------------
# Tile index over the install's 8X8D archives
# --------------------------------------------------------------------------

def build_tile_index(install_dir, stats: Optional[dict] = None) -> dict[bytes, list[tuple[str, int, int]]]:
    """Map each 32-byte packed tile to [(file_name, block_id, tile_index), ...],
    sorted. Scans every 8X8D*.DAX in `install_dir` (opened "rb"). Blocks with a
    bad header (first 4 bytes not 08 00 01 00), a length that does not match
    their item count, or an RLE/container error are skipped and recorded in
    `stats` (if given) with a reason code; a file that cannot be parsed is
    recorded in stats["files_failed"]. Neither is fatal."""
    root = Path(install_dir)
    if not root.is_dir():
        raise PorViewError("install folder not found or not a directory: %s" % install_dir)
    st = stats if stats is not None else {}
    st.setdefault("files", [])
    st.setdefault("files_failed", [])
    st.setdefault("blocks_total", 0)
    st.setdefault("blocks_indexed", 0)
    st.setdefault("tiles_indexed", 0)
    st.setdefault("blocks_skipped", [])
    index: dict[bytes, list[tuple[str, int, int]]] = {}
    names = sorted(n for n in os.listdir(root) if DAX_NAME_RE.match(n))
    for name in names:
        st["files"].append(name)
        try:
            with open(root / name, "rb") as fh:
                data = fh.read()
            entries, base = parse_dax(data)
        except (OSError, PorMapError, struct.error) as exc:
            st["files_failed"].append({"file": name, "detail": str(exc)})
            continue
        for e in entries:
            st["blocks_total"] += 1
            res = _decode_block(data, base, e)
            if isinstance(res, tuple):
                st["blocks_skipped"].append({"file": name, "toc_index": e.index,
                                             "block_id": e.block_id,
                                             "reason": res[0], "detail": res[1]})
                continue
            raw = res
            count = parse_header(raw)["item_count"]
            st["blocks_indexed"] += 1
            for t in range(count):
                tile = raw[HEADER_SIZE + t * TILE_BYTES:HEADER_SIZE + (t + 1) * TILE_BYTES]
                index.setdefault(tile, []).append((name, e.block_id, t))
                st["tiles_indexed"] += 1
    st["blocks_skipped"].sort(key=lambda s: (s["file"], s["toc_index"]))
    for hits in index.values():
        hits.sort()
    return index


def _decode_block(data: bytes, base: int, e):
    """Decode one TOC entry. Returns the raw block bytes, or (reason, detail)."""
    try:
        comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
        raw = rle_decode(comp, e.raw_size)
    except (PorMapError, struct.error, IndexError, ValueError) as exc:
        return ("rle-error", str(exc))
    if raw[:4] != TILE_HEADER_HEIGHT:
        return ("bad-header", "first 4 bytes %s, expected 08 00 01 00" % raw[:4].hex(" "))
    if len(raw) < HEADER_SIZE:
        return ("bad-length", "block is %d bytes, shorter than the header" % len(raw))
    count = raw[8]
    if len(raw) != HEADER_SIZE + count * TILE_BYTES:
        return ("bad-length", "block is %d bytes, item count %d needs %d"
                % (len(raw), count, HEADER_SIZE + count * TILE_BYTES))
    return raw


# --------------------------------------------------------------------------
# RAM search
# --------------------------------------------------------------------------

def find_offsets(data: bytes, needle: bytes, cap: int = RAM_OFFSET_CAP) -> tuple[list[int], int]:
    """Return (first `cap` offsets, total count) of `needle` in `data`, overlapping
    matches included, ascending."""
    offsets: list[int] = []
    total = 0
    pos = data.find(needle)
    while pos != -1:
        total += 1
        if len(offsets) < cap:
            offsets.append(pos)
        pos = data.find(needle, pos + 1)
    return offsets, total


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

NOTES = [
    "Observation only. Binds no wall slot, asserts no WALLDEF or 8X8D mapping, "
    "and is not a playable artifact (playable: false).",
    "A hit means the cell's 32 packed bytes equal the tile's 32 packed bytes in that "
    "DAX block. Palette and tile order of the screen are assumed, not established.",
    "Uniform or flat cells (flat: true) can match many tiles; such hits are NOT "
    "evidence of a binding.",
]


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def analyse(screenshot: Path, install: Path, origin: tuple[int, int], view: tuple[int, int],
            ram_path: Optional[Path]) -> dict:
    """Run the full observation and return the report dict (not yet written)."""
    shot_bytes = Path(screenshot).read_bytes()
    w, h, px = read_png(screenshot)
    frame = to_ega_frame(px, origin)
    grid = cells(frame, view)

    ram_data = None
    ram_info = None
    if ram_path is not None:
        ram_data = Path(ram_path).read_bytes()
        ram_info = {"file": Path(ram_path).name, "bytes": len(ram_data), "sha256": _sha(ram_data)}

    tile_stats: dict = {}
    index = build_tile_index(install, tile_stats)

    # Group grid positions by distinct packed cell, in first-appearance (row-major) order.
    groups: dict[bytes, dict] = {}
    unmatched_positions: list[list[int]] = []
    for cy in range(CELLS):
        for cx in range(CELLS):
            cell = grid[cy][cx]
            packed = pack_cell(cell)
            g = groups.get(packed)
            if g is None:
                g = {"packed": packed, "cell": cell, "positions": []}
                groups[packed] = g
            g["positions"].append([cx, cy])

    cell_entries = []
    matched_positions = 0
    for packed, g in groups.items():
        hits = index.get(packed, [])
        colours = sorted(set(g["cell"]))
        entry = {
            "packed_hex": packed.hex(),
            "colours": colours,
            "flat": len(colours) == 1,
            "positions": g["positions"],
            "status": "matched" if hits else "unmatched",
            "tile_hit_count": len(hits),
            "tile_hits": [{"file": f, "block": b, "tile": t} for (f, b, t) in hits[:TILE_HIT_CAP]],
        }
        if hits:
            matched_positions += len(g["positions"])
        else:
            unmatched_positions.extend(g["positions"])
        if ram_data is not None:
            offs, total = find_offsets(ram_data, packed)
            entry["ram_match_count"] = total
            entry["ram_offsets"] = offs
        cell_entries.append(entry)
    unmatched_positions.sort(key=lambda p: (p[1], p[0]))
    n_matched = sum(1 for c in cell_entries if c["status"] == "matched")

    skipped = Counter(s["reason"] for s in tile_stats["blocks_skipped"])
    report = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "binds_wall_slot": False,
        "notes": NOTES,
        "screenshot": {"file": Path(screenshot).name, "width": w, "height": h,
                       "sha256": _sha(shot_bytes)},
        "install": {"folder": Path(install).name},
        "origin": list(origin),
        "view": list(view),
        "view_size": VIEW_SIZE,
        "frame": [FRAME_W, FRAME_H],
        "grid": {"cells_x": CELLS, "cells_y": CELLS, "positions": CELLS * CELLS,
                 "distinct_cells": len(cell_entries),
                 "distinct_matched": n_matched,
                 "distinct_unmatched": len(cell_entries) - n_matched,
                 "positions_matched": matched_positions,
                 "positions_unmatched": len(unmatched_positions)},
        "tile_index": {
            "files_scanned": tile_stats["files"],
            "files_failed": tile_stats["files_failed"],
            "blocks_total": tile_stats["blocks_total"],
            "blocks_indexed": tile_stats["blocks_indexed"],
            "blocks_skipped": len(tile_stats["blocks_skipped"]),
            "skipped_by_reason": dict(sorted(skipped.items())),
            "skipped_list": tile_stats["blocks_skipped"],
            "tiles_indexed": tile_stats["tiles_indexed"],
            "distinct_tile_patterns": len(index),
        },
        "cells": cell_entries,
        "unmatched_positions": unmatched_positions,
    }
    if ram_info is not None:
        report["ram"] = ram_info
    return report


def write_report(report: dict, out: Path) -> None:
    text = json.dumps(report, sort_keys=True, indent=2) + "\n"
    with open(out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def _parse_xy(text: str, what: str) -> tuple[int, int]:
    parts = text.split(",")
    if len(parts) != 2:
        raise PorViewError("%s must be X,Y, got %r" % (what, text))
    try:
        x, y = int(parts[0]), int(parts[1])
    except ValueError:
        raise PorViewError("%s must be two integers, got %r" % (what, text))
    if x < 0 or y < 0:
        raise PorViewError("%s must be non-negative, got %r" % (what, text))
    return x, y


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance view screenshot -> 8X8D tile hits (observation only, playable: false).")
    ap.add_argument("screenshot", type=Path, help="DOSBox-X window PNG")
    ap.add_argument("--install", type=Path, required=True,
                    help="explicit PoR POOLRAD folder; read-only")
    ap.add_argument("--ram", type=Path, default=None,
                    help="optional 1 MiB guest RAM dump to search for the packed cells")
    ap.add_argument("--out", type=Path, default=None,
                    help="optional JSON report path (must be outside the install folder)")
    ap.add_argument("--origin", default="%d,%d" % DEFAULT_ORIGIN,
                    help="client origin X,Y in the PNG (default 8,51)")
    ap.add_argument("--view", default="%d,%d" % DEFAULT_VIEW,
                    help="first-person view origin X,Y in the 320x200 frame (default 24,24)")
    args = ap.parse_args(argv)
    try:
        origin = _parse_xy(args.origin, "--origin")
        view = _parse_xy(args.view, "--view")
        if args.out is not None and _is_within(args.out.resolve(), args.install.resolve()):
            raise PorViewError("refusing to write the report inside the install folder")
        report = analyse(args.screenshot, args.install, origin, view, args.ram)
        if args.out is not None:
            write_report(report, args.out)
    except (PorViewError, PorMapError) as exc:
        print("por_view_tiles: error: %s" % exc, file=sys.stderr)
        return 2
    except OSError as exc:
        print("por_view_tiles: error: %s" % exc, file=sys.stderr)
        return 2

    g = report["grid"]
    ti = report["tile_index"]
    print("por_view_tiles: %s origin %d,%d view %d,%d (%dx%d, %dx%d cells)"
          % (report["screenshot"]["file"], origin[0], origin[1], view[0], view[1],
             VIEW_SIZE, VIEW_SIZE, CELLS, CELLS))
    print("por_view_tiles: tile index: %d files, %d blocks indexed (%d tiles, %d distinct), "
          "%d blocks skipped, %d files failed"
          % (len(ti["files_scanned"]), ti["blocks_indexed"], ti["tiles_indexed"],
             ti["distinct_tile_patterns"], ti["blocks_skipped"], len(ti["files_failed"])))
    print("por_view_tiles: %d distinct cells from %d positions: %d matched, %d unmatched "
          "(positions %d matched, %d unmatched); observation only, binds no wall slot, playable: false"
          % (g["distinct_cells"], g["positions"], g["distinct_matched"], g["distinct_unmatched"],
             g["positions_matched"], g["positions_unmatched"]))
    for c in report["cells"]:
        pos = " ".join("(%d,%d)" % (x, y) for x, y in c["positions"])
        if c["status"] == "matched":
            hits = ", ".join("%s block %d tile %d" % (h["file"], h["block"], h["tile"])
                             for h in c["tile_hits"])
            more = "" if c["tile_hit_count"] <= TILE_HIT_CAP else " (+%d more)" % (c["tile_hit_count"] - TILE_HIT_CAP)
            line = "  matched   %s colours %s%s: %s%s" % (pos, c["colours"],
                                                         " flat" if c["flat"] else "", hits, more)
        else:
            line = "  unmatched %s colours %s%s" % (pos, c["colours"], " flat" if c["flat"] else "")
        if "ram_offsets" in c:
            line += "; ram %d match(es) %s" % (c["ram_match_count"], c["ram_offsets"])
        print(line)
    if args.out is not None:
        print("por_view_tiles: wrote %s" % args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
