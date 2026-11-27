#!/usr/bin/env python3
"""Status: CONVERTER, frame 0 only, playable: false.

Pool of Radiance event pictures (PIC1-8 DAX blocks, 4bpp EGA indices) ->
the FRUA design-local picture format (one per-id GLIB file per picture).

Read only from the install (opened "rb"). Output goes to a new or empty
folder with a `data` ancestor, outside the install.

Only FRAME 0 of each PoR block is converted. Frames 1.. are NOT verified
(docs/gfx-pic-frame-check.md: no capture shows a frame beyond 0), so they
are not written. Frame 0 is identical under anim-plain and anim-xor, so the
choice of layout does not change the output; the anim-xor check is used to
accept a block (it is the layout the family hint names for PIC).

FRUA picture container (the layout tools/artview.py and
tools/prequant.py read; the existing data/work/.../PICA.ctl sample is the
same shape):

    per-id file = a big-endian GLIB leaf with TWO items
      item 0  type-8 palette block: u16 height=1 (low byte bit 0 = explicit
              window), i16 start, i16 count, u8 w8=0, u8 flags=0xC8, then
              count*3 RGB bytes
      item 1  the picture: u16 height, i16 ybear=0, i16 xbear=0, u8 W/8,
              u8 flags=0xC2 (colour, mode 2 = PackBits per row), then the
              rows, each an independent PackBits stream (art_convert.packbits_row)
              and an even pad at the end of the body

Palette rule (docs/gfx-palette-model.md, sections 0.3 and 2.2): EGA index i
is stored as the absolute CLUT index 32 + i, the picture's window is 32..47
(count 16), and the RGB is the IBM EGA default (EGA_STANDARD_PALETTE from
tools/por_pic_decode.py). The IBM palette is NOT verified as PoR's own
palette (docs/gfx-palette-model.md 1a: HYPOTHESIS).

Design file name: per id, the engine probes PIC[A-F]1<id:03>. The letter is
chosen from the id band in l541a (boot.c, the PIC branch, 'A' <76, 'B' <138,
'C' <164, 'D' <193, 'E' <227, 'F' otherwise). The name is produced by
art_convert.mac_name, e.g. pica1003.ctl.

Which FRUA picture id a PoR block answers to is NOT established (see the
notes in docs/gfx-pic-convert.md). The default id here is the PoR block id,
and --id overrides it.

Usage
  python tools/gfx_pic_convert.py --install DIR --pic-file PIC1 --list
  python tools/gfx_pic_convert.py --install DIR --pic-file PIC1 --block 4 \\
      --out DIR [--id N]
"""
from __future__ import annotations

import argparse
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import art_convert  # noqa: E402
import por_ecl as pe  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_pic_convert.py"
FRUA_BASE = 32                 # first CLUT index of the picture window (l3f3c(32,255))
EGA_COUNT = 16                 # EGA indices 0..15 -> CLUT 32..47
PALETTE_FLAGS = 0xC8           # type-8 palette block (low nibble 8), Mac high nibble
PICTURE_FLAGS = 0xC2           # colour (0x40), mode 2 = PackBits per row
ID_MAX = 255
DAX_SUFFIX = ".DAX"


class Refusal(Exception):
    """Bad input, bad request or unsafe output location."""


@dataclass(frozen=True)
class BlockInfo:
    index: int
    block_id: int
    raw_size: int
    comp_size: int
    picture_ok: bool       # the anim-xor size relation holds for this block
    frames: int            # number of frames when picture_ok, else 0
    width: int             # frame 0 width when picture_ok, else 0
    height: int            # frame 0 height when picture_ok, else 0
    note: str


# --------------------------------------------------------------------------
# Palette and container
# --------------------------------------------------------------------------


def ega_to_clut(index: int) -> int:
    """EGA index 0..15 -> absolute FRUA CLUT index 32..47."""
    if not 0 <= index < EGA_COUNT:
        raise Refusal("EGA index %d outside 0..15" % index)
    return FRUA_BASE + index


def palette_item() -> bytes:
    """Type-8 palette block: the IBM EGA RGB at CLUT 32..47 (count 16)."""
    body = b"".join(bytes(c) for c in ppd.EGA_STANDARD_PALETTE)
    header = struct.pack(">HhhBB", 1, FRUA_BASE, EGA_COUNT, 0, PALETTE_FLAGS)
    return header + body


def picture_item(frame: ppd.Frame) -> bytes:
    """Mode-2 PackBits picture item. Pixels are the absolute CLUT indices."""
    if frame.width % 8:
        raise Refusal("frame width %d is not a multiple of 8" % frame.width)
    if frame.width // 8 > 255 or frame.height > 65535:
        raise Refusal("frame %dx%d exceeds the GLIB header fields" % (frame.width, frame.height))
    rows = []
    for y in range(frame.height):
        row = frame.indices[y * frame.width:(y + 1) * frame.width]
        rows.append(art_convert.packbits_row(bytes(ega_to_clut(v) for v in row)))
    body = b"".join(rows)
    if len(body) % 2:
        body += b"\x00"
    header = struct.pack(">HhhBB", frame.height, 0, 0, frame.width // 8, PICTURE_FLAGS)
    return header + body


def glib_leaf(entries: Sequence[bytes]) -> bytes:
    """Big-endian GLIB leaf around raw entries (16-byte header, u32 offsets)."""
    n = len(entries)
    offsets = []
    off = 16 + 4 * (n + 1)
    for e in entries:
        offsets.append(off)
        off += len(e)
    offsets.append(off)
    if off % 2:
        raise Refusal("GLIB leaf would be odd-sized")
    out = bytearray(b"GLIB")
    out += struct.pack(">IH", off, n)
    out += b"\x00\x00"                  # unused byte, id-table magic (0: no id table)
    out += b"TILE"
    out += struct.pack(">%dI" % (n + 1), *offsets)
    for e in entries:
        out += e
    return bytes(out)


def picture_glib(frame: ppd.Frame) -> bytes:
    """The whole per-id file: [palette, picture]."""
    return glib_leaf([palette_item(), picture_item(frame)])


def pic_letter(picture_id: int) -> str:
    """PIC[A-F] library letter by id band (boot.c l541a, PIC branch)."""
    if not 0 <= picture_id <= ID_MAX:
        raise Refusal("picture id %d outside 0..%d" % (picture_id, ID_MAX))
    for limit, letter in ((76, "A"), (138, "B"), (164, "C"), (193, "D"), (227, "E")):
        if picture_id < limit:
            return letter
    return "F"


def design_name(picture_id: int) -> str:
    """Per-id design file name, e.g. pica1003.ctl (art_convert.mac_name rule)."""
    return art_convert.mac_name("PIC%s1%03d.TLB" % (pic_letter(picture_id), picture_id))


# --------------------------------------------------------------------------
# Reading the install
# --------------------------------------------------------------------------


def frame0(raw: bytes) -> ppd.Frame:
    """Frame 0 of an anim picture block, via the anim-xor layout."""
    cand = ppd.candidate_by_name("anim-xor")
    chk = cand.check(raw)
    if not chk.ok:
        raise Refusal("block is not an anim picture: %s" % chk.note)
    return cand.decode(raw)[0]


def resolve_source(install: Path, pic_file: str) -> Path:
    name = pic_file if pic_file.upper().endswith(DAX_SUFFIX) else pic_file + DAX_SUFFIX
    if Path(name).name != name:
        raise Refusal("--pic-file must be a bare name, got %r" % pic_file)
    if not install.is_dir():
        raise Refusal("--install is not a folder: %s" % install)
    for child in install.iterdir():
        if child.name.upper() == name.upper():
            if not child.is_file():
                raise Refusal("%s is not a file" % child.name)
            return child
    raise Refusal("%s not found in the install folder" % name)


def load_dax(path: Path):
    data = path.read_bytes()
    try:
        entries, base = pe.parse_dax(data)
    except pe.EclError as exc:
        raise Refusal("%s: not a DAX container: %s" % (path.name, exc))
    return data, entries, base


def raw_of(data: bytes, base: int, entry: pe.TocEntry) -> bytes:
    comp = data[base + entry.data_offset:base + entry.data_offset + entry.comp_size]
    try:
        return pe.rle_decode(comp, entry.raw_size)
    except pe.EclError as exc:
        raise Refusal("block %d: RLE failed: %s" % (entry.block_id, exc))


def list_blocks(install: Path, pic_file: str) -> List[BlockInfo]:
    data, entries, base = load_dax(resolve_source(install, pic_file))
    rows = []
    for e in entries:
        raw = raw_of(data, base, e)
        try:
            f = frame0(raw)
            cand = ppd.candidate_by_name("anim-xor")
            frames = len(cand.decode(raw))
            rows.append(BlockInfo(e.index, e.block_id, e.raw_size, e.comp_size,
                                  True, frames, f.width, f.height, "ok"))
        except Refusal as exc:
            rows.append(BlockInfo(e.index, e.block_id, e.raw_size, e.comp_size,
                                  False, 0, 0, 0, str(exc)))
    return rows


def select_block(entries, block_id: Optional[int], index: Optional[int]):
    if index is not None:
        if not 0 <= index < len(entries):
            raise Refusal("TOC index %d out of range (0..%d)" % (index, len(entries) - 1))
        return entries[index]
    if block_id is None:
        raise Refusal("give --block ID or --index I")
    matches = [e for e in entries if e.block_id == block_id]
    if not matches:
        raise Refusal("no block with id %d" % block_id)
    if len(matches) > 1:
        raise Refusal("block id %d repeats in this file; use --index" % block_id)
    return matches[0]


def convert_block(install: Path, pic_file: str, block_id: Optional[int] = None,
                  index: Optional[int] = None, picture_id: Optional[int] = None):
    """-> (design file name, GLIB bytes, source frame 0)."""
    data, entries, base = load_dax(resolve_source(install, pic_file))
    entry = select_block(entries, block_id, index)
    frame = frame0(raw_of(data, base, entry))
    pid = entry.block_id if picture_id is None else picture_id
    return design_name(pid), picture_glib(frame), frame


# --------------------------------------------------------------------------
# Reading our own output back (repo reader: tools/artview.py)
# --------------------------------------------------------------------------


def decode_picture(glib: bytes) -> Tuple[int, int, List[int], List[Tuple[int, int, int]]]:
    """-> (width, height, EGA indices row-major, RGB of CLUT 32..47 as read back).

    Uses the repo reader tools/artview.py (piece_pixels, clut_of) so the round
    trip goes through code that is not this converter."""
    import artview
    import prequant

    top = prequant.parse_glib(glib)
    if top is None:
        raise Refusal("output is not a GLIB container")
    count, offs = top
    if count != 2:
        raise Refusal("output has %d items, expected 2" % count)
    pic = glib[offs[1]:offs[2]]
    height, ybear, xbear, w8, flags = struct.unpack(">HhhBB", pic[:8])
    width = w8 * 8
    px = artview.piece_pixels(glib, 1)
    if len(px) != width * height:
        raise Refusal("reader returned %d pixels, expected %d" % (len(px), width * height))
    out = []
    for y in range(height):
        for x in range(width):
            v = px.get((x, y))
            if v is None:
                raise Refusal("reader has no pixel at (%d,%d)" % (x, y))
            out.append(v - FRUA_BASE)
    clut, _ = artview.clut_of(glib)
    rgb = [tuple(clut[FRUA_BASE + i]) for i in range(EGA_COUNT)]
    return width, height, out, rgb


def verify(glib: bytes, frame: ppd.Frame) -> None:
    """Raise Refusal unless the output reads back to the source frame 0."""
    w, h, idx, rgb = decode_picture(glib)
    if (w, h) != (frame.width, frame.height):
        raise Refusal("round trip size %dx%d, source %dx%d" % (w, h, frame.width, frame.height))
    if idx != list(frame.indices):
        raise Refusal("round trip pixels differ from source frame 0")
    if rgb != [tuple(c) for c in ppd.EGA_STANDARD_PALETTE]:
        raise Refusal("round trip palette differs from the EGA rule")


# --------------------------------------------------------------------------
# Output location and CLI
# --------------------------------------------------------------------------


def _within(child: Path, parent: Path) -> bool:
    return child == parent or parent in child.parents


def validate_out_dir(install: Path, out: Path) -> Path:
    out_abs = out.resolve()
    install_abs = install.resolve()
    if not any(p.name.lower() == "data" for p in out_abs.parents):
        raise Refusal("--out %s must have an ancestor folder named data" % out)
    if _within(out_abs, install_abs):
        raise Refusal("--out must not be inside the install folder")
    if out_abs.exists():
        if not out_abs.is_dir():
            raise Refusal("--out exists and is not a folder")
        if any(out_abs.iterdir()):
            raise Refusal("--out is not empty; use a new or empty folder")
    return out_abs


def format_list(rows: List[BlockInfo]) -> str:
    lines = ["idx  block  raw     comp    frames  frame0      status"]
    for r in rows:
        dims = "%dx%d" % (r.width, r.height) if r.picture_ok else "-"
        status = "ok" if r.picture_ok else "refused: " + r.note
        lines.append("%3d  %5d  %6d  %6d  %6d  %-10s  %s"
                     % (r.index, r.block_id, r.raw_size, r.comp_size, r.frames, dims, status))
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PoR event pictures (frame 0) -> FRUA picture file")
    ap.add_argument("--install", required=True, help="Pool of Radiance install folder (read only)")
    ap.add_argument("--pic-file", required=True, help="PIC1 .. PIC8 (DAX)")
    ap.add_argument("--list", action="store_true", help="list the blocks and exit")
    ap.add_argument("--block", type=int, help="PoR block id")
    ap.add_argument("--index", type=int, help="PoR TOC index (when a block id repeats)")
    ap.add_argument("--id", type=int, dest="picture_id",
                    help="FRUA picture id for the file name (default: the block id)")
    ap.add_argument("--out", help="output folder (new or empty, under a folder named data)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    try:
        if args.list:
            print(format_list(list_blocks(install, args.pic_file)))
            return 0
        if args.out is None:
            raise Refusal("--out is required when converting")
        out = validate_out_dir(install, Path(args.out))
        name, glib, frame = convert_block(install, args.pic_file, args.block,
                                          args.index, args.picture_id)
        verify(glib, frame)
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(glib)
        print("wrote %s (%dx%d, frame 0 of %s, %d bytes); round trip OK"
              % (out / name, frame.width, frame.height, args.pic_file, len(glib)))
        return 0
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
