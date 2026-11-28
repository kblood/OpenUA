#!/usr/bin/env python3
"""G-ART D5-4: PoR's title screen as the DOS FRUA whole-file TITLE.TLB (one set replaced).

Source. PoR `TITLE.DAX` block 2 is the 'POOL OF RADIANCE' screen: 320x200, 4 bits per pixel, one
frame (17-byte header, item_count 1). Block 1 is the SSI / AD&D logo screen, not the title; it is not
converted here.

Target. The stock DOS `TITLE.TLB` (stock install `DISK1\\TITLE.TLB`, read only) is an HLIB master with
7 items: item 0 is a 26-byte screen-order table, items 1..6 are one HLIB sub-library per screen (each
with item 0 = palette and item 1 = 8-bit picture). Items 2..6 are also the Training Hall portraits
(docs/gfx-frua-portrait-targets.md, TITLE row), so only ONE set is replaced here: set 1, the first
entry of the screen order (MEAS, the order table at item 0). The master is rebuilt with the same
layout (HLIB tag, magic 1, WORD = item count) and the other items are copied byte for byte.

Palette. The new set's palette item is the EGA rule of gfx_pic_dos.py (start 32, count 16, RGB EGA),
the same form the verified per-id pictures use. ASSUME: the PoR title uses the EGA palette; OBSERVED
only if a DOS run shows it (docs/gfx-d5d-title-portrait-dos.md).

Checks (in the tool, before any file is written):
  * the stock master rebuilds byte for byte from its own items (the writer matches the stock layout);
  * the new set reads back to the PoR frame 0 (gfx_pic_dos.verify) and the other six items are equal.

Usage:
    python tools/gfx_title_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" \
        --stock-title "G:/Games/Unlimited Adventures/DISK1/TITLE.TLB" --out data/work/gfx-d5d/title

`--out` must be new or empty, sit under a folder named `data`, and be outside both installs. Both
inputs are read only. The output is `TITLE.TLB` and `meta.json`.
"""
import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art_convert  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import gfx_pic_dos as gpd  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_title_convert.py"
TITLE_BLOCK = 2                 # PoR TITLE.DAX block id: 'POOL OF RADIANCE'
TITLE_W, TITLE_H = 320, 200
SET_INDEX = 1                   # item index of the replaced set (item 0 is the order table)
TOP_TAG = b"HLIB"               # the master's own tag (stock bytes 12..15)
TOP_MAGIC = 1                   # the master's magic byte (stock byte 11)


class Refusal(Exception):
	pass


def sha256(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def title_frame(install: Path) -> ppd.Frame:
	data, entries, base = gpc.load_dax(gpc.resolve_source(install, "TITLE"))
	hits = [e for e in entries if e.block_id == TITLE_BLOCK]
	if not hits:
		raise Refusal("TITLE.DAX has no block %d" % TITLE_BLOCK)
	raw = gpc.raw_of(data, base, hits[0])
	cand = ppd.candidate_by_name("frame17-single")
	chk = cand.check(raw)
	if not chk.ok:
		raise Refusal("TITLE block %d is not a single 17-byte frame: %s" % (TITLE_BLOCK, chk.note))
	frames = cand.decode(raw)
	f = frames[0]
	if (f.width, f.height) != (TITLE_W, TITLE_H):
		raise Refusal("TITLE block %d is %dx%d, expected 320x200" % (TITLE_BLOCK, f.width, f.height))
	return f


def stock_items(master: bytes) -> List[bytes]:
	if master[:4] != b"HLIB":
		raise Refusal("stock TITLE.TLB is not an HLIB master")
	return [master[o:o + l] for o, l in a4e.items_of(master)]


def stock_set_palette(stock_set: bytes) -> bytes:
	"""Item 0 of the stock set (the palette item), bytes as stored."""
	io, il = a4e.items_of(stock_set)[0]
	return stock_set[io:io + il]


def title_palette_item(stock_pal: bytes) -> bytes:
	"""Set 1's stock palette item (flags 0, 256 entries from 0) with entries 0..15 = the PoR EGA RGB.

	Why this layout (MEAS): set 1's stock palette item has flags 0 and 256 entries from index 0, and
	its pictures use CLUT 0..255 directly. Sets 2..6 use an explicit window at 32 instead. The
	first attempt wrote the window-32 form into set 1 and the boot screen showed the stock orange
	at 32..47 (OBSERVED, docs/gfx-d5d-title-portrait-dos.md), so set 1 keeps its own layout."""
	if len(stock_pal) != 8 + 3 * 256:
		raise Refusal("stock set-1 palette item is %d bytes, expected 776" % len(stock_pal))
	out = bytearray(stock_pal)
	for i, c in enumerate(ppd.EGA_STANDARD_PALETTE):
		out[8 + 3 * i:11 + 3 * i] = bytes(c)
	return bytes(out)


def title_picture_item(frame: ppd.Frame) -> bytes:
	"""DOS 8-bit picture item, pixels = the PoR EGA index 0..15 (CLUT 0..15, no +32 offset)."""
	if frame.width % 8 or max(frame.indices) > 15:
		raise Refusal("title frame must have width % 8 == 0 and indices 0..15")
	rows = []
	for y in range(frame.height):
		rows.append(art_convert.packbits_row(bytes(frame.indices[y * frame.width:(y + 1) * frame.width])))
	body = b"".join(rows)
	if len(body) % 2:
		body += b"\x00"
	mac = struct.pack(">HhhBB", frame.height, 0, 0, frame.width // 8, gpc.PICTURE_FLAGS) + body
	return gpd.dos_picture_item(mac, frame.width, frame.height)


def set_bytes(frame: ppd.Frame, stock_set: bytes) -> bytes:
	"""One HLIB sub-library: [set 1 palette item with EGA at 0..15, 8-bit picture item]."""
	pal = title_palette_item(stock_palette_of(stock_set))
	return a4e.build_glib([pal, title_picture_item(frame)])


def stock_palette_of(stock_set: bytes) -> bytes:
	return stock_set_palette(stock_set)


def check_set(new_set: bytes, frame: ppd.Frame, stock_set: bytes) -> None:
	"""Read back: palette = stock except 0..15 (EGA); picture = the frame's indices (0..15)."""
	items = a4e.items_of(new_set)
	if len(items) != 2:
		raise Refusal("new set has %d items, expected 2" % len(items))
	pal = new_set[items[0][0]:items[0][0] + items[0][1]]
	spal = stock_palette_of(stock_set)
	if pal[:8] != spal[:8]:
		raise Refusal("palette header differs from the stock set-1 header")
	rgb = [tuple(pal[8 + 3 * i:11 + 3 * i]) for i in range(256)]
	if rgb[:16] != [tuple(c) for c in ppd.EGA_STANDARD_PALETTE]:
		raise Refusal("palette entries 0..15 are not the PoR EGA colours")
	if pal[8 + 48:] != spal[8 + 48:]:
		raise Refusal("palette entries 16..255 changed")
	pic = new_set[items[1][0]:items[1][0] + items[1][1]]
	mac = art_convert._convert_entry(pic, True)
	want = struct.pack(">HhhBB", frame.height, 0, 0, frame.width // 8, gpc.PICTURE_FLAGS)
	if mac[:8] != want:
		raise Refusal("picture header does not read back")
	rows = []
	for y in range(frame.height):
		rows.append(art_convert.packbits_row(bytes(frame.indices[y * frame.width:(y + 1) * frame.width])))
	body = b"".join(rows)
	if mac[8:8 + len(body)] != body:
		raise Refusal("picture pixels do not read back to the PoR frame 0 indices")


def build(install: Path, stock: Path) -> Tuple[bytes, dict]:
	"""-> (new master bytes, meta). Raises Refusal before returning anything unchecked."""
	master = stock.read_bytes()
	items = stock_items(master)
	if len(items) != 7:
		raise Refusal("stock master has %d items, expected 7" % len(items))
	if a4e.build_glib(items, tag=TOP_TAG, magic=TOP_MAGIC) != master:
		raise Refusal("stock master does not rebuild byte for byte: the writer does not match the layout")
	frame = title_frame(install)
	new_set = set_bytes(frame, items[SET_INDEX])
	check_set(new_set, frame, items[SET_INDEX])
	new_items = list(items)
	new_items[SET_INDEX] = new_set
	new_master = a4e.build_glib(new_items, tag=TOP_TAG, magic=TOP_MAGIC)
	# read back: every other item equal, the new set equal to its own bytes, the picture equal to frame 0
	back = stock_items(new_master)
	if len(back) != 7:
		raise Refusal("new master has %d items" % len(back))
	for k in range(7):
		if k != SET_INDEX and back[k] != items[k]:
			raise Refusal("item %d changed although it was not replaced" % k)
	if back[SET_INDEX] != new_set:
		raise Refusal("set %d does not read back" % SET_INDEX)
	check_set(back[SET_INDEX], frame, items[SET_INDEX])
	meta = {"tool": TOOL, "name": "TITLE.TLB", "source": {"file": "TITLE.DAX", "block": TITLE_BLOCK},
			"replaced_item": SET_INDEX, "screen_order_item": 0,
			"stock_sha256": sha256(master), "stock_bytes": len(master),
			"out_sha256": sha256(new_master), "out_bytes": len(new_master),
			"new_set_bytes": len(new_set), "unchanged_items": [k for k in range(7) if k != SET_INDEX],
			"palette_rule": "set 1 stock palette layout (flags 0, 256 entries); entries 0..15 = PoR EGA RGB; "
							"pixels = PoR index 0..15 (CLUT 0..15)",
			"picture": "320x200, method 0x12, w/4 = 80",
			"status": "MEAS (file and readback); ASSUME (the engine uses set 1's palette item for the boot title)"}
	return new_master, meta


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--install", required=True, type=Path, help="PoR POOLRAD folder (read only)")
	ap.add_argument("--stock-title", required=True, type=Path, help="stock DISK1\\TITLE.TLB (read only)")
	ap.add_argument("--out", required=True, type=Path)
	args = ap.parse_args(argv)
	try:
		out = gpc.validate_out_dir(args.install, args.out)
		new_master, meta = build(args.install, args.stock_title)
		out.mkdir(parents=True, exist_ok=True)
		(out / "TITLE.TLB").write_bytes(new_master)
		(out / "meta.json").write_text(json.dumps(meta, indent=2) + "\n")
	except (Refusal, gpc.Refusal, gpd.Refusal, a4e.Refusal) as e:
		print("REFUSED: %s" % e, file=sys.stderr)
		return 2
	print("wrote %s (%d bytes, sha256 %s)" % (out / "TITLE.TLB", len(new_master), meta["out_sha256"]))
	return 0


if __name__ == "__main__":
	sys.exit(main())
