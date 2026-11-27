#!/usr/bin/env python3
"""G-ART A4g: one PoR event picture in the DOS per-id form, PICx1NNN.TLB.

Why a second writer: `tools/gfx_pic_convert.py` writes the Mac-form per-id leaf (big-endian GLIB,
file `pica1004.ctl`). DOS FRUA reads a per-id name `PIC%c1%03d.TLB` from the design folder (the
CKIT.EXE format string; docs/gfx-picture-item-layout.md, docs/gfx-a4e-combat-palette-dos.md).
The DOS container is little-endian HLIB with the tag TILE and a WORD item count (the same form
tools/gfx_a4e_combat_palette.py `build_glib` writes for CPIC1nnn.TLB).

DOS item forms, MEAS from the stock install `DISK2\\PICA.TLB` (read only), sub 0:
  item 0 (palette): u16 1, i16 start, i16 count, u8 0, u8 0x18  (low nibble 8 = palette), RGB x count
  item 1 (picture): u16 height, i16 0, i16 0, u8 width/4, u8 0x12 (method 18 = per-row run codec)
  stock values: start 32, count 224, height 88, width/4 22 (88 px), payload 7720 bytes.

The picture item is made by `art_convert._convert_entry` from the Mac item that gfx_pic_convert
writes (same pixels, method 0xC2 <-> DOS 0x12). The transcode is checked here by an exact round trip
back to the Mac item, and that item is checked against the source frame 0.

Labels: the DOS form is MEAS (stock bytes above). That this file is READ by DOS for an event picture,
and what colours it shows, is OBSERVED only in a DOS run (docs/gfx-a4g-event-pictures.md).

Usage:
    python tools/gfx_pic_dos.py --install "G:/Games/Pool of Radiance/POOLRAD" --pic-file PIC1 \
        --block 4 --out data/work/gfx-a4g/pica1004

`--out` must be new or empty, sit under a folder named `data`, and be outside the install. The install
is read only. The output is `PICA1004.TLB` (the id letter from the band rule, gfx_pic_convert.pic_letter).
"""
import argparse
import hashlib
import struct
import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_pic_dos.py"
PALETTE_FLAGS_DOS = 0x18        # stock DOS palette item (Mac 0xC8)
PICTURE_METHOD_DOS = 0x12       # stock DOS picture item, method 18 (Mac 0xC2)
FRUA_BASE = gpc.FRUA_BASE       # 32
EGA_COUNT = gpc.EGA_COUNT       # 16


class Refusal(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def design_name(picture_id: int) -> str:
    """The DOS per-id name, `PIC%c1%03d.TLB` (CKIT.EXE format), e.g. PICA1004.TLB."""
    return "PIC%s1%03d.TLB" % (gpc.pic_letter(picture_id), picture_id)


def dos_palette_item(rgb: Sequence[Tuple[int, int, int]], start: int = FRUA_BASE) -> bytes:
    """DOS palette item: explicit window (u16 1), start, count, RGB (3 bytes each)."""
    if len(rgb) != EGA_COUNT:
        raise Refusal("palette needs %d entries, got %d" % (EGA_COUNT, len(rgb)))
    head = struct.pack("<HhhBB", 1, start, len(rgb), 0, PALETTE_FLAGS_DOS)
    return head + b"".join(bytes(c) for c in rgb)


def dos_picture_item(mac_item: bytes, width: int, height: int) -> bytes:
    """Transcode the Mac picture item to the DOS form and check its header."""
    dos = ac._convert_entry(mac_item, False)
    h, _, _, w4, method = struct.unpack("<HhhBB", dos[:8])
    if (h, w4, method) != (height, width // 4, PICTURE_METHOD_DOS):
        raise Refusal("DOS picture header %r != (h %d, w/4 %d, method 0x12)"
                      % (dos[:8].hex(), height, width // 4))
    return dos


def build_items(frame: ppd.Frame) -> List[bytes]:
    """[DOS palette item, DOS picture item] for one source frame 0."""
    if frame.width % 8:
        raise Refusal("frame width %d is not a multiple of 8" % frame.width)
    mac_pic = gpc.picture_item(frame)
    return [dos_palette_item(ppd.EGA_STANDARD_PALETTE),
            dos_picture_item(mac_pic, frame.width, frame.height)]


def build_dos_pic(frame: ppd.Frame) -> bytes:
    """The whole per-id DOS file: HLIB/TILE, WORD = 2 items."""
    return a4e.build_glib(build_items(frame))


def verify(buf: bytes, frame: ppd.Frame) -> None:
    """Raise Refusal unless the DOS file reads back to the source frame 0 and the EGA palette.

    Reads through the Mac form again (the inverse transcode), so the picture check does not
    depend on this module's writer."""
    items = a4e.read_glib(buf)
    if len(items) != 2:
        raise Refusal("DOS file has %d items, expected 2" % len(items))
    pal = items[0]
    start, count = struct.unpack("<hh", pal[2:6])
    if (start, count, pal[7]) != (FRUA_BASE, EGA_COUNT, PALETTE_FLAGS_DOS & 0xFF):
        raise Refusal("palette item window/flags %r" % pal[:8].hex())
    rgb = [tuple(pal[8 + 3 * i:11 + 3 * i]) for i in range(count)]
    if rgb != [tuple(c) for c in ppd.EGA_STANDARD_PALETTE]:
        raise Refusal("palette item RGB differs from the EGA rule")
    try:
        mac_pic = ac._convert_entry(items[1], True)
    except Exception as e:  # a bad run code or a short payload: refuse, do not crash
        raise Refusal("DOS picture item does not decode: %s" % e)
    if mac_pic != gpc.picture_item(frame):
        raise Refusal("DOS picture does not read back to the source frame 0")
    w8 = mac_pic[6]
    if (w8 * 8, struct.unpack(">H", mac_pic[:2])[0]) != (frame.width, frame.height):
        raise Refusal("DOS picture size does not match the source")


def build_for_block(install: Path, pic_file: str, block: int,
                    picture_id: Optional[int] = None) -> Tuple[str, bytes, dict]:
    """-> (DOS design name, file bytes, meta). The id defaults to the block id."""
    data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
    ent = gpc.select_block(entries, block, None)
    frame = gpc.frame0(gpc.raw_of(data, base, ent))
    pid = ent.block_id if picture_id is None else picture_id
    name = design_name(pid)
    buf = build_dos_pic(frame)
    verify(buf, frame)
    meta = {"tool": TOOL, "name": name, "picture_id": pid, "source": {"file": pic_file, "block": block},
            "width": frame.width, "height": frame.height, "items": 2, "bytes": len(buf),
            "sha256": sha256(buf), "palette_rule": "EGA index i -> CLUT 32+i (count 16, RGB EGA)",
            "picture_method": "0x12 (DOS method 18; Mac 0xC2)"}
    return name, buf, meta


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", required=True, type=Path)
    ap.add_argument("--pic-file", required=True, help="PIC1..PIC8")
    ap.add_argument("--block", required=True, type=int, help="DAX block id")
    ap.add_argument("--id", type=int, default=None, help="FRUA picture id (default: the block id)")
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        out = gpc.validate_out_dir(args.install, args.out)
        name, buf, meta = build_for_block(args.install, args.pic_file, args.block, args.id)
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(buf)
        (out / "meta.json").write_text(__import__("json").dumps(meta, indent=2) + "\n")
    except (Refusal, gpc.Refusal, a4e.Refusal) as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 2
    print("wrote %s (%d bytes, sha256 %s)" % (out / name, len(buf), meta["sha256"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
