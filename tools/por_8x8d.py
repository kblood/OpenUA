#!/usr/bin/env python3
"""Pool of Radiance 8X8D wall-art banks: block format check and tile decode,
slice 5. Read-only on the install; writes only ignored output folders.

Format rule under test (docs/dax-format.md section 4a, "standard frame" with
item_count >= 1, the same block layout section 4b says 8X8D uses):

    raw[0:2]   u16 LE  height       must be 8
    raw[2:4]   u16 LE  width_div8   must be 1      (width = 8 px per item)
    raw[4:6]   u16 LE  x_pos        must be 0      (every retail 8X8D block)
    raw[6:8]   u16 LE  y_pos        must be 0
    raw[8]     u8      item_count   tile count N, must be >= 1
    raw[9:17]  8 bytes field_9      editor metadata; recorded as hex, not decoded
    raw[17:]   N tiles, each 8 rows x 4 bytes, chunky 4 bpp, high nibble = left px
    len(raw) == 17 + N * 32  exactly

A block that fails any check is reported as "unsupported" with stable reason
codes. Its bytes are never reinterpreted under another layout.

The DAA layout (docs/daa-format.md section 7: 9-byte header, 4 planes) is NOT
applied. For PoR 8X8D1 block 1 (N = 70, raw 2257) it would need a 2249-byte
block, which does not match, so it is not a valid reading of these DAX blocks.

Indices are palette indices 0..15, not colours. The PNG previews use the IBM
EGA default palette (docs/dax-format.md section 5) as an assumption for review
only. Nothing here establishes that the palette or the tile order matches the
PoR screens, and nothing binds a tile to a WALLDEF slot.

Usage
  python3 tools/por_8x8d.py --install PATH/TO/POOLRAD -o data/work/por-8x8d/retail
  python3 tools/por_8x8d.py --install PATH/TO/POOLRAD -o OUT --area 1 --no-png

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  8x8d_manifest.json   schema openua.por-8x8d, version 1, playable: false
  8x8d_report.md       human-readable summary, reason codes, hashes
  blocks/<archive>_t<toc>_b<id>.idx  N*64 palette-index bytes, passing blocks only
  blocks/<archive>_t<toc>_b<id>.png  contact sheet preview, passing blocks only

Exit codes: 0 scan complete, no archive or RLE errors (unsupported blocks are
expected findings and do not change the code); 1 scan complete but at least one
archive or block is an error or an archive is absent; 2 named refusal (bad
install folder, refused output location, source changed during the run).

The source is opened "rb" and never written. Stdlib only, plus the DAX helpers
in tools/por_map.py, the archive resolver in tools/por_walls.py, and the output
guard in tools/por_convert.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Optional

from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError, parse_dax, rle_decode
from por_walls import resolve_archive

SCHEMA = "openua.por-8x8d"
SCHEMA_VERSION = 1
STATUS = "format-check-and-decode-candidate"
TOOL = "tools/por_8x8d.py"
FORMAT_RULE = "dax-standard-frame-item-array (docs/dax-format.md 4a)"

HEADER_SIZE = 17
TILE_H = 8
TILE_W = 8
TILE_ROW_BYTES = TILE_W // 2
TILE_BYTES = TILE_H * TILE_ROW_BYTES        # 32 bytes of packed pixels per tile
INDEX_BYTES_PER_TILE = TILE_H * TILE_W      # 64 palette-index bytes per tile
ARCHIVE_STEM = "8X8D"
AREAS = tuple(range(1, 9))
DEFAULT_AREAS = AREAS
PREVIEW_COLUMNS = 10
PREVIEW_SCALE = 3
PREVIEW_GAP = 2

# Stable reason codes. Each is a single explicit structural check.
R_SHORT_HEADER = "short-header"
R_HEIGHT = "height-not-8"
R_WIDTH = "width-not-8px"
R_PLACEMENT = "nonzero-placement"
R_ZERO_COUNT = "zero-item-count"
R_LENGTH = "length-mismatch"
R_RLE = "rle-decode-failed"
REASONS = (R_SHORT_HEADER, R_HEIGHT, R_WIDTH, R_PLACEMENT, R_ZERO_COUNT, R_LENGTH)

# IBM EGA default palette, docs/dax-format.md section 5. Preview colour only.
EGA_PALETTE = (
    (0x00, 0x00, 0x00), (0x00, 0x00, 0xAA), (0x00, 0xAA, 0x00), (0x00, 0xAA, 0xAA),
    (0xAA, 0x00, 0x00), (0xAA, 0x00, 0xAA), (0xAA, 0x55, 0x00), (0xAA, 0xAA, 0xAA),
    (0x55, 0x55, 0x55), (0x55, 0x55, 0xFF), (0x55, 0xFF, 0x55), (0x55, 0xFF, 0xFF),
    (0xFF, 0x55, 0x55), (0xFF, 0x55, 0xFF), (0xFF, 0xFF, 0x55), (0xFF, 0xFF, 0xFF),
)

UNSUPPORTED = [
    {"code": "no-binding",
     "message": "No 8X8D tile is bound to a WALLDEF slot, LOAD_PIECES operand, or "
                "PoR screen position. Candidate LOAD_PIECES results are hypotheses "
                "(docs/por-loadpieces-census.md)."},
    {"code": "palette-assumed",
     "message": "Preview colours use the IBM EGA default palette, which is assumed "
                "for PoR and not verified. Palette indices are the decoded output."},
    {"code": "tile-order-unverified",
     "message": "Tile order within a bank is the item order of the block. It is not "
                "checked against any PoR screenshot."},
    {"code": "field-9-undecoded",
     "message": "Header bytes 9..16 are recorded as hex only and are not interpreted."},
    {"code": "no-visual-equivalence",
     "message": "No visual equivalence with the DOS game is claimed. The output is "
                "not a playable module."},
]


class Por8x8dError(PorMapError):
    """A named error for a single archive or block. The scan continues."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# Format check and decode (pure functions over one decompressed block)
# --------------------------------------------------------------------------

def parse_header(raw: bytes) -> dict:
    """Read the 17-byte standard-frame header. Raises if the block is too short."""
    if len(raw) < HEADER_SIZE:
        raise Por8x8dError("block is %d bytes, shorter than the %d-byte header"
                           % (len(raw), HEADER_SIZE))
    height, width_div8, x_pos, y_pos = struct.unpack_from("<HHHH", raw, 0)
    return {
        "height": height,
        "width_div8": width_div8,
        "x_pos": x_pos,
        "y_pos": y_pos,
        "item_count": raw[8],
        "field_9_hex": raw[9:HEADER_SIZE].hex(),
    }


def check_block(raw: bytes) -> tuple[Optional[dict], list[str]]:
    """Apply every structural check. Returns (header or None, failed reason codes).
    All checks run, so a block can report several reasons at once."""
    if len(raw) < HEADER_SIZE:
        return None, [R_SHORT_HEADER]
    hdr = parse_header(raw)
    reasons = []
    if hdr["height"] != TILE_H:
        reasons.append(R_HEIGHT)
    if hdr["width_div8"] != TILE_W // 8:
        reasons.append(R_WIDTH)
    if hdr["x_pos"] != 0 or hdr["y_pos"] != 0:
        reasons.append(R_PLACEMENT)
    count = hdr["item_count"]
    if count == 0:
        reasons.append(R_ZERO_COUNT)
    elif len(raw) != HEADER_SIZE + count * TILE_BYTES:
        reasons.append(R_LENGTH)
    return hdr, reasons


def decode_tiles(raw: bytes, count: int) -> bytes:
    """Unpack N tiles to palette indices, tile-major, 64 bytes per tile,
    row-major inside a tile. Pixel x is the high nibble of packed byte x//2
    when x is even (docs/dax-format.md section 3)."""
    out = bytearray(count * INDEX_BYTES_PER_TILE)
    for t in range(count):
        tile_base = HEADER_SIZE + t * TILE_BYTES
        for y in range(TILE_H):
            row = tile_base + y * TILE_ROW_BYTES
            for x in range(TILE_W):
                b = raw[row + x // 2]
                out[t * INDEX_BYTES_PER_TILE + y * TILE_W + x] = (
                    (b >> 4) if x % 2 == 0 else (b & 0x0F))
    return bytes(out)


def _png_chunk(tag: bytes, body: bytes) -> bytes:
    return (struct.pack(">I", len(body)) + tag + body
            + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))


def render_preview(indices: bytes, count: int) -> bytes:
    """Contact sheet PNG: tiles in a grid of PREVIEW_COLUMNS, scaled, with a
    gap. Colours come from EGA_PALETTE, an assumption (see module docstring)."""
    cols = min(PREVIEW_COLUMNS, max(1, count))
    rows = (count + cols - 1) // cols
    cell = TILE_W * PREVIEW_SCALE + PREVIEW_GAP
    width = cols * cell + PREVIEW_GAP
    height = rows * cell + PREVIEW_GAP
    bg = bytes((0x40, 0x40, 0x40))
    canvas = bytearray(bg * (width * height))
    for t in range(count):
        ox = PREVIEW_GAP + (t % cols) * cell
        oy = PREVIEW_GAP + (t // cols) * cell
        for y in range(TILE_H):
            for x in range(TILE_W):
                rgb = EGA_PALETTE[indices[t * INDEX_BYTES_PER_TILE + y * TILE_W + x] & 0x0F]
                for sy in range(PREVIEW_SCALE):
                    py = oy + y * PREVIEW_SCALE + sy
                    for sx in range(PREVIEW_SCALE):
                        px = ox + x * PREVIEW_SCALE + sx
                        p = (py * width + px) * 3
                        canvas[p:p + 3] = bytes(rgb)
    scan = b"".join(b"\x00" + bytes(canvas[y * width * 3:(y + 1) * width * 3])
                    for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(scan, 9))
            + _png_chunk(b"IEND", b""))


# --------------------------------------------------------------------------
# Per-archive scan
# --------------------------------------------------------------------------

def scan_archive(path: Path, n: int, blocks_dir: Optional[Path],
                 want_png: bool) -> dict:
    """Scan every TOC block of one 8X8D archive. Writes .idx/.png only for
    blocks that pass every check. Raises Por8x8dError on archive-level failure."""
    data = path.read_bytes()
    sha_before = _sha(data)
    entries, base = parse_dax(data)
    stem = "%s%d" % (ARCHIVE_STEM, n)
    blocks = []
    for e in entries:
        rec = {"toc_index": e.index, "block_id": e.block_id,
               "raw_size": e.raw_size, "comp_size": e.comp_size}
        start = base + e.data_offset
        comp = data[start:start + e.comp_size]
        try:
            raw = rle_decode(comp, e.raw_size)
        except PorMapError as exc:
            rec["status"] = "error"
            rec["reasons"] = [R_RLE]
            rec["message"] = str(exc)
            blocks.append(rec)
            continue
        rec["decoded_sha256"] = _sha(raw)
        hdr, reasons = check_block(raw)
        rec["header"] = hdr
        if reasons:
            rec["status"] = "unsupported"
            rec["reasons"] = reasons
            blocks.append(rec)
            continue
        count = hdr["item_count"]
        idx = decode_tiles(raw, count)
        hist = Counter(idx)
        rec["status"] = "ok"
        rec["reasons"] = []
        rec["tile_count"] = count
        rec["tile_pixels"] = TILE_W * TILE_H
        rec["index_sha256"] = _sha(idx)
        rec["index_histogram"] = {str(v): hist.get(v, 0) for v in range(16)}
        if blocks_dir is not None:
            base_name = "%s_t%02d_b%03d" % (stem, e.index, e.block_id)
            (blocks_dir / (base_name + ".idx")).write_bytes(idx)
            rec["index_file"] = "blocks/" + base_name + ".idx"
            if want_png:
                (blocks_dir / (base_name + ".png")).write_bytes(
                    render_preview(idx, count))
                rec["preview_file"] = "blocks/" + base_name + ".png"
        blocks.append(rec)
    sha_after = _sha(path.read_bytes())
    if sha_after != sha_before:
        raise PorSourceError("%s changed while it was being read" % path.name)
    return {"file": path.name, "sha256_before": sha_before,
            "sha256_after": sha_after, "bytes": len(data),
            "toc_entries": len(entries), "blocks": blocks}


def scan(install: Path, out: Optional[Path], areas: tuple[int, ...],
         want_png: bool) -> dict:
    """Scan the requested 8X8D archives. When ``out`` is None, nothing is
    written. Refuses a source folder that is not a folder."""
    if not install.is_dir():
        raise PorSourceError("install folder not found: %s" % install.name)
    if out is not None:
        out = validate_output_dir(install, out)
        blocks_dir = out / "blocks"
        # Keep existing files. A caller may place their own notes or previews
        # under the chosen output folder; never prune user data. The manifest
        # identifies exactly which generated files belong to this scan.
    archives = []
    for n in areas:
        path = resolve_archive(install, ARCHIVE_STEM, n)
        if path is None:
            archives.append({"file": "%s%d.DAX" % (ARCHIVE_STEM, n),
                             "status": "absent"})
            continue
        try:
            blocks_dir = None
            if out is not None:
                blocks_dir = out / "blocks"
                blocks_dir.mkdir(parents=True, exist_ok=True)
            rec = scan_archive(path, n, blocks_dir, want_png)
            rec["status"] = "ok"
        except PorMapError as exc:
            rec = {"file": path.name, "status": "error", "message": str(exc),
                   "blocks": []}
        archives.append(rec)
    return {"archives": archives, "out": out, "areas": areas}


def summarize(result: dict) -> dict:
    """Totals and the list of error or absent archives. Pure function."""
    total = Counter()
    unsupported = []
    errors = []
    for arc in result["archives"]:
        if arc["status"] != "ok":
            errors.append({"file": arc["file"], "status": arc["status"],
                           "message": arc.get("message", "")})
            continue
        for b in arc["blocks"]:
            total["blocks"] += 1
            total[b["status"]] += 1
            if b["status"] == "unsupported":
                unsupported.append({"file": arc["file"], "toc_index": b["toc_index"],
                                    "block_id": b["block_id"], "reasons": b["reasons"]})
            elif b["status"] == "error":
                errors.append({"file": arc["file"], "block_id": b["block_id"],
                               "status": "error", "reasons": b["reasons"]})
            else:
                total["tiles"] += b["tile_count"]
    return {"blocks": total["blocks"], "ok": total["ok"],
            "unsupported": total["unsupported"], "error": total["error"],
            "tiles": total["tiles"], "unsupported_list": unsupported,
            "errors": errors}


def manifest(result: dict) -> dict:
    s = summarize(result)
    return {
        "schema": SCHEMA, "version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "tool": TOOL, "format_rule": FORMAT_RULE,
        "areas": list(result["areas"]),
        "reason_codes": list(REASONS) + [R_RLE],
        "unsupported_notes": UNSUPPORTED,
        "summary": {k: s[k] for k in ("blocks", "ok", "unsupported", "error", "tiles")},
        "archives": result["archives"],
    }


def render_report(result: dict) -> str:
    s = summarize(result)
    lines = ["# Pool of Radiance 8X8D block check (slice 5)", "",
             "**Status: format check and per-tile palette-index decode. `playable: false`.**", "",
             "No PoR 8X8D tile is bound to a wall slot, a LOAD_PIECES operand, or a screen. "
             "No visual equivalence with the DOS game is claimed.", "",
             "## Format rule", "",
             "`docs/dax-format.md` 4a standard frame with item count: header 17 bytes, "
             "height 8, width_div8 1, placement 0, item_count N >= 1, and length "
             "`17 + N*32` exactly. Pixels are chunky 4 bpp, high nibble left.", "",
             "## Summary", "",
             "| blocks | ok | unsupported | error | tiles decoded |",
             "|---|---|---|---|---|",
             "| %d | %d | %d | %d | %d |" % (s["blocks"], s["ok"], s["unsupported"],
                                             s["error"], s["tiles"]), ""]
    lines += ["## Archives", "",
              "| file | sha256 before | sha256 after | TOC | ok | unsupported | error |",
              "|---|---|---|---|---|---|---|"]
    for arc in result["archives"]:
        if arc["status"] != "ok":
            lines.append("| %s | - | - | - | - | - | %s |" % (arc["file"], arc["status"]))
            continue
        bl = arc["blocks"]
        lines.append("| %s | %s | %s | %d | %d | %d | %d |" % (
            arc["file"], arc["sha256_before"], arc["sha256_after"], arc["toc_entries"],
            sum(1 for b in bl if b["status"] == "ok"),
            sum(1 for b in bl if b["status"] == "unsupported"),
            sum(1 for b in bl if b["status"] == "error")))
    lines.append("")
    lines += ["## Blocks", "",
              "| file | toc | block | raw | h | w/8 | N | status | reasons |",
              "|---|---|---|---|---|---|---|---|---|"]
    for arc in result["archives"]:
        if arc["status"] != "ok":
            continue
        for b in arc["blocks"]:
            h = b.get("header") or {}
            lines.append("| %s | %d | %d | %d | %s | %s | %s | %s | %s |" % (
                arc["file"], b["toc_index"], b["block_id"], b["raw_size"],
                h.get("height", "-"), h.get("width_div8", "-"),
                h.get("item_count", "-") if b["status"] != "error" else "-",
                b["status"], ", ".join(b.get("reasons", [])) or "-"))
    lines.append("")
    lines += ["## Not claimed", ""]
    lines += ["- %s: %s" % (u["code"], u["message"]) for u in UNSUPPORTED]
    lines.append("")
    return "\n".join(lines)


def write_outputs(result: dict) -> tuple[Path, Path]:
    out = result["out"]
    out.mkdir(parents=True, exist_ok=True)
    mpath = out / "8x8d_manifest.json"
    rpath = out / "8x8d_report.md"
    mpath.write_text(json.dumps(manifest(result), indent=2, sort_keys=True) + "\n",
                     encoding="utf-8", newline="\n")
    rpath.write_text(render_report(result), encoding="utf-8", newline="\n")
    return mpath, rpath


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance 8X8D block format check and tile decode (slice 5).")
    ap.add_argument("--install", type=Path, required=True,
                    help="explicit PoR DOS folder (or its POOLRAD subfolder); read-only")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the source; under data/ in the repo)")
    ap.add_argument("--area", type=int, choices=AREAS, action="append",
                    help="limit to one area (repeatable); default all 1..8")
    ap.add_argument("--no-png", action="store_true",
                    help="write .idx files only, no PNG previews")
    args = ap.parse_args(argv)
    areas = tuple(sorted(set(args.area))) if args.area else DEFAULT_AREAS
    try:
        result = scan(args.install, args.out, areas, want_png=not args.no_png)
    except (PorMapError, PorSourceError) as exc:
        print("por_8x8d: error: %s" % exc, file=sys.stderr)
        return 2
    mpath, rpath = write_outputs(result)
    s = summarize(result)
    print("por_8x8d: wrote %s and %s" % (mpath, rpath))
    print("por_8x8d: %d blocks: %d ok (%d tiles), %d unsupported, %d error; playable: false"
          % (s["blocks"], s["ok"], s["tiles"], s["unsupported"], s["error"]))
    for u in s["unsupported_list"]:
        print("por_8x8d: unsupported %s toc %d block %d: %s"
              % (u["file"], u["toc_index"], u["block_id"], ", ".join(u["reasons"])))
    for e in s["errors"]:
        print("por_8x8d: error: %s %s" % (e["file"], e.get("message", e.get("reasons", ""))),
              file=sys.stderr)
    return 1 if s["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
