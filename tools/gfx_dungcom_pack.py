#!/usr/bin/env python3
"""G-ART D5 (plan P, P8 D5-2 and D5-3): the combat ROOM tiles (DUNGCOM) from Pool of Radiance.

Status: OFFLINE TOOL, playable: false. READ ONLY on the Pool of Radiance install (DUNGCOM.DAX) and on the
stock Unlimited Adventures DISK2\\DUNGCOM.TLB. It writes new files only under a folder named data.

What the two files are
  PoR  DUNGCOM.DAX, block 1: one 17-byte frame17-tileset header (height 24, width_div8 3, item_count 25) and
       25 tiles of 24x24 4bpp CHUNKY pixels, high nibble first (288 bytes each). MEAS: 17 + 25*288 = 7217.
       The tiles use only EGA indices 0, 7, 8 and 15 (MEAS, this tool's census).
  FRUA DUNGCOM.TLB: an HLIB master of 5 nested TILE sub-libraries (DungCom1..5). Each sub has 27 items:
       item 0 = a palette item (first 32, count 224: entries 32..255), items 1..26 = 26 tiles (MEAS).
       A tile item is an 8-byte header (u16 height 24, u16 0, u16 0, u8 width/4 = 6, u8 method 0x10) and
       576 payload bytes, read here as one byte per pixel, row-major, 24 per row (ASSUME, see the test
       in docs/gfx-d5-dungcom.md section 3). The FRUA set has 26 tiles per sub, PoR 25: one extra FRUA tile.

Mapping (decided here; labels in docs/gfx-d5-dungcom.md section 4)
  * PoR tile k (0..24) -> FRUA item k+1 (ASSUME order; the D5-3 screenshot is the test). FRUA item 26 stays stock.
  * PoR index -> absolute FRUA entry: 0 -> 255 (key entry; written black, see below), 7 -> 228, 8 -> 0,
    15 -> 236. 228, 236 and the rest of the P3 window come from tools/gfx_p3_palette_plan.py
    (palette-patch.json, MEAS: identical numbers in data/work/gfx-p3/run1/palette-patch.json, cross-checked by
    the tests when that file exists).
  * Entry 0 is NOT in any DUNGCOM palette item (they cover 32..255), so PoR 8 (stone) is not given an RGB
    here: the colour the combat screen gives entry 0 decides it, and the D5-3 screenshot shows it
    (OBSERVED, not set by this tool).
  * Entry 255 is the CPIC key in monster pictures (transparent there, never drawn). The stock tiles never use
    255 (MEAS: 0 pixels in all five subs), so writing black into it changes PoR colour 0 tiles only.
    This is the one entry written outside the P3 window, and it is documented as a deviation.

Per-id names (the set id and the design-local rule are D5-2, OBSERVED in DOS, not decided here)
  DUNG1<set:03>.TLB: an 8.3 name, the form docs/gfx-a8-other-classes.md section 8 expects. Three files are
  built: `perid-markers/` (five solid markers, one per set: entries 65, 66, 68, 69, 71, identical in all subs,
  unused by stock tiles) for D5-2, and `perid-tiles/` (the PoR tiles in every set) for D5-3. Each per-id file is a
  TILE container with 27 items (the stock layout: palette item copied from its stock sub, 26 tiles).
  DOS ignores a design-local palette (A4f, OBSERVED): the colours always come from the root DUNGCOM palette.

Root palette: `palette/DUNGCOM.TLB` = the stock master with the P3 entries and entry 255 written into
the palette item of every sub (the same bytes the orc test used, plus 255 black). Nothing else changes; the
writer verifies this (verify_palette_only). Written only under the output folder.

Usage:
    python tools/gfx_dungcom_pack.py --install "G:/Games/Pool of Radiance/POOLRAD" \
        --frua-disk2 "G:/Games/Unlimited Adventures/DISK2" --out data/work/gfx-d5/pack
`--out` must sit under a folder named data, must be new or empty, and must not be inside either install.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_dungcom_pack.py"
SCHEMA = "openua.gfx-dungcom-pack"
SCHEMA_VERSION = 1

POR_DAX = "DUNGCOM"
POR_BLOCK = 1
POR_TILES = 25
TILE_W = 24
TILE_H = 24
POR_TILE_BYTES = 288            # 24 x 24 at 4 bits per pixel
POR_HDR = 17

FRUA_TILE_FIRST = 1             # items 1..26 of a sub are tiles; item 0 is the palette
FRUA_TILES = 26
TILE_METHOD = 0x10              # the method byte of the stock tile items (MEAS)

# P3 window (tools/gfx_p3_palette_plan.py, palette-patch.json; ASSUME the EGA standard RGB). MEAS: these 13 entries
# are the same in every DUNGCOM sub and in CPIC.
P3_POR_TO_ENTRY = {1: 254, 2: 193, 3: 194, 4: 202, 5: 174, 6: 252, 7: 228, 9: 247,
                   10: 179, 11: 226, 12: 199, 14: 181, 15: 236}
P3_ENTRY_RGB = {174: (170, 0, 170), 179: (85, 255, 85), 181: (255, 255, 85), 193: (0, 170, 0),
                194: (0, 170, 170), 199: (255, 85, 85), 202: (170, 0, 0), 226: (85, 255, 255),
                228: (170, 170, 170), 236: (255, 255, 255), 247: (85, 85, 255), 252: (170, 85, 0),
                254: (0, 0, 170)}
KEY_ENTRY = 255

# PoR tile index -> absolute FRUA entry. DEFAULT (ega): identity on the EGA indices. MEAS (D5-3 probe E, OBSERVED on
# screen): the combat screen's entries 0, 7, 8 and 15 are black, (170,170,170), (85,85,85) and white, i.e. the EGA
# standard colours, so a PoR tile index can name its own entry and no palette write is needed.
TILE_ENTRY_EGA = {0: 0, 7: 7, 8: 8, 15: 15}
# The earlier P3-based variant (run C), kept so that run can be reproduced: the P3 window and the swap rule 0->255, 8->0.
TILE_ENTRY_P3 = {0: KEY_ENTRY, 7: P3_POR_TO_ENTRY[7], 8: 0, 15: P3_POR_TO_ENTRY[15]}
TILE_ENTRY = TILE_ENTRY_EGA
# D5b swap (HYPOTHESIS, to be settled in DOS): the PoR battlefield is tile 22 (all index 0) and on the PoR screen it is
# dark grey (85,85,85) (OBSERVED on the PoR shot ev-t228p abnormal-01-after-e3.png: 61.5% of the box),
# so PoR index 0 may be entry 8 and PoR index 8 entry 0 (black). Writes no palette, like ega.
TILE_ENTRY_SWAP = {0: 8, 7: 7, 8: 0, 15: 15}
TILE_VARIANTS = {"ega": TILE_ENTRY_EGA, "p3": TILE_ENTRY_P3, "swap": TILE_ENTRY_SWAP}
# Entries written into the root palette: the P3 window plus entry 255 (black).
ROOT_PATCH_RGB: Dict[int, Tuple[int, int, int]] = dict(P3_ENTRY_RGB)
ROOT_PATCH_RGB[KEY_ENTRY] = (0, 0, 0)

# Marker entries for the five sets (D5-2). Identical in all five subs, unused by stock tiles, not in the window.
MARKER_ENTRY = {1: 65, 2: 66, 3: 68, 4: 69, 5: 71}


class Refusal(Exception):
	pass


def sha256(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def ega_rgb(index: int) -> Tuple[int, int, int]:
	return tuple(ppd.EGA_STANDARD_PALETTE[index])  # type: ignore[return-value]


# --------------------------------------------------------------------------
# PoR side
# --------------------------------------------------------------------------


def por_tiles(dax_bytes: bytes) -> List[bytes]:
	"""The 25 PoR tiles as palette-index bytes (24x24, row-major). Refuses anything else."""
	if len(dax_bytes) < POR_HDR:
		raise Refusal("DUNGCOM block shorter than its header")
	h, wdiv8, _x, _y = struct.unpack_from("<HHHH", dax_bytes, 0)
	count = dax_bytes[8]
	if (h, wdiv8, count) != (TILE_H, TILE_W // 8, POR_TILES):
		raise Refusal("DUNGCOM header %r: want 24x24, %d tiles" % ((h, wdiv8, count), POR_TILES))
	if len(dax_bytes) != POR_HDR + POR_TILES * POR_TILE_BYTES:
		raise Refusal("DUNGCOM block is %d bytes, want %d" % (len(dax_bytes), POR_HDR + POR_TILES * POR_TILE_BYTES))
	cand = ppd.candidate_by_name("frame17-tileset")
	chk = cand.check(dax_bytes)
	if not chk.ok:
		raise Refusal("frame17-tileset check failed: %s" % chk.note)
	frames = cand.decode(dax_bytes)
	out: List[bytes] = []
	for f in frames:
		if (f.width, f.height) != (TILE_W, TILE_H):
			raise Refusal("tile is %dx%d" % (f.width, f.height))
		out.append(bytes(f.indices))
	if len(out) != POR_TILES:
		raise Refusal("%d tiles decoded, want %d" % (len(out), POR_TILES))
	used = set()
	for t in out:
		used.update(t)
	extra = used - set(TILE_ENTRY)
	if extra:
		raise Refusal("tiles use EGA indices %s that the map does not cover" % sorted(extra))
	return out


def read_por_tiles(install: Path) -> Tuple[List[bytes], dict]:
	src = gpc.resolve_source(install, POR_DAX)
	data, entries, base = gpc.load_dax(src)
	ent = gpc.select_block(entries, POR_BLOCK, None)
	raw = gpc.raw_of(data, base, ent)
	tiles = por_tiles(raw)
	return tiles, {"file": src.name, "block": POR_BLOCK, "raw_bytes": len(raw), "sha256": sha256(raw)}


def census(tiles: Sequence[bytes]) -> Dict[int, int]:
	c: Dict[int, int] = {}
	for t in tiles:
		for v in t:
			c[v] = c.get(v, 0) + 1
	return dict(sorted(c.items()))


# --------------------------------------------------------------------------
# FRUA side: sub-library items
# --------------------------------------------------------------------------


def payload_len(item: bytes) -> int:
	h, _yb, _xb, w4, _m = struct.unpack_from("<HHHBB", item, 0)
	return h * 4 * w4


def tile_items(sub: bytes) -> List[bytes]:
	items = a4e.read_glib(sub)
	if len(items) != FRUA_TILES + 1:
		raise Refusal("sub has %d items, want %d (palette + %d tiles)" % (len(items), FRUA_TILES + 1, FRUA_TILES))
	return items


def frua_payload(tile: bytes) -> bytes:
	"""A 24x24 row-major index tile in the FRUA tile payload order (MEAS, D5-3 screen match, docs section 3):
	byte[(x % 4) * 144 + y * 6 + x // 4] holds pixel (x, y). Four planes of 24 rows x 6 bytes (w4 = width / 4)."""
	if len(tile) != TILE_W * TILE_H:
		raise Refusal("tile is %d pixels, want 576" % len(tile))
	out = bytearray(TILE_W * TILE_H)
	for y in range(TILE_H):
		for x in range(TILE_W):
			out[(x % 4) * 144 + y * 6 + x // 4] = tile[y * TILE_W + x]
	return bytes(out)


def frua_pixels(payload: bytes) -> bytes:
	"""The inverse of frua_payload: the row-major pixels of a FRUA tile payload."""
	if len(payload) != TILE_W * TILE_H:
		raise Refusal("payload is %d bytes, want 576" % len(payload))
	out = bytearray(TILE_W * TILE_H)
	for y in range(TILE_H):
		for x in range(TILE_W):
			out[y * TILE_W + x] = payload[(x % 4) * 144 + y * 6 + x // 4]
	return bytes(out)


def map_tile(por: bytes, variant: str = "ega") -> bytes:
	"""The PoR tile as FRUA payload bytes (entries from TILE_VARIANTS[variant], planar order)."""
	table = TILE_VARIANTS[variant]
	out = bytearray()
	for v in por:
		if v not in table:
			raise Refusal("PoR index %d has no FRUA entry" % v)
		out.append(table[v])
	return frua_payload(bytes(out))


def with_palette(item0: bytes, rgb_of: Dict[int, Tuple[int, int, int]]) -> bytes:
	"""A palette item (header + 3 bytes per entry) with rgb_of written into its entries."""
	io, first, count = 0, *struct.unpack_from("<HH", item0, 2)
	out = bytearray(item0)
	for a, rgb in sorted(rgb_of.items()):
		if not (first <= a < first + count):
			raise Refusal("entry %d outside the palette item %d..%d" % (a, first, first + count - 1))
		o = io + a4e.PAL_HDR + 3 * (a - first)
		out[o:o + 3] = bytes(rgb)
	return bytes(out)


def por_tile_sub(stock_sub: bytes, por: Sequence[bytes],
				 palette_rgb: Optional[Dict[int, Tuple[int, int, int]]] = None, variant: str = "ega") -> bytes:
	"""A stock sub with items 1..25 replaced by the PoR tiles (mapped); item 0 and item 26 are kept.

	palette_rgb (optional) is written into item 0 (the palette item). D5-3 MEAS: a per-id DUNGCOM design file
	commits its OWN item 0 palette in DOS, so the PoR colours must be in the per-id file itself."""
	items = tile_items(stock_sub)
	if palette_rgb:
		items[0] = with_palette(items[0], palette_rgb)
	new = [items[0]]
	for j in range(1, len(items)):
		hdr = items[j][:8]
		k = j - FRUA_TILE_FIRST
		if k < len(por):
			payload = map_tile(por[k], variant)
			if len(payload) != payload_len(hdr):
				raise Refusal("tile %d payload %d != header %d" % (k, len(payload), payload_len(hdr)))
			new.append(hdr + payload)
		else:
			new.append(items[j])
	return a4e.build_glib(new, tag=b"TILE", magic=0)


def marker_sub(stock_sub: bytes, index: int) -> bytes:
	"""A stock sub with every tile a solid block of one FRUA entry (the D5-2 marker)."""
	items = tile_items(stock_sub)
	new = [items[0]]
	for j in range(1, len(items)):
		hdr = items[j][:8]
		new.append(hdr + bytes([index]) * payload_len(hdr))
	return a4e.build_glib(new, tag=b"TILE", magic=0)


PROBE_FIRST_ENTRY = 64          # entries 64..89: unused by stock tiles (MEAS: stock tiles use 0..61 in sub 1)


def probe_rgb(j: int) -> Tuple[int, int, int]:
	"""A distinct 6-bit-friendly colour for FRUA tile item j (1..26): the screen shows which item a cell draws."""
	v6 = ((j * 9) % 64, (j * 23) % 64, (j * 41) % 64)
	return tuple((c << 2) | (c >> 4) for c in v6)  # type: ignore[return-value]


def probe_sub(stock_sub: bytes) -> bytes:
	"""D5-3 probe: tile item j is solid entry 63+j, and the per-id palette item gives entry 63+j probe_rgb(j).

	Used once, to read which FRUA item each combat cell draws (the screen colour names the item)."""
	items = tile_items(stock_sub)
	pal = items[0]
	rgb_of = {PROBE_FIRST_ENTRY - 1 + j: probe_rgb(j) for j in range(1, FRUA_TILES + 1)}
	new = [with_palette(pal, rgb_of)]
	for j in range(1, len(items)):
		hdr = items[j][:8]
		new.append(hdr + bytes([PROBE_FIRST_ENTRY - 1 + j]) * payload_len(hdr))
	return a4e.build_glib(new, tag=b"TILE", magic=0)


def solid_overrides(per_id: bytes, overrides: Dict[int, int]) -> bytes:
	"""A per-id tile file with some items replaced by a solid block of one entry (the D5-3 index probe).

	Every other item, and the palette item, is kept. Used to read how DOS shows the entries the PoR map writes."""
	items = a4e.read_glib(per_id)
	for j, idx in overrides.items():
		if not (1 <= j < len(items)):
			raise Refusal("item %d is not a tile" % j)
		hdr = items[j][:8]
		items[j] = hdr + bytes([idx]) * payload_len(hdr)
	return a4e.build_glib(items, tag=b"TILE", magic=0)


def sub_stock_tiles_usage(master: bytes) -> Dict[int, int]:
	"""Pixels of the stock tile items (items 1..26) of every sub, by entry."""
	c: Dict[int, int] = {}
	for off, ln in a4e.subs_of(master):
		for j, (io, il) in enumerate(a4e.items_of(master[off:off + ln])):
			if j == 0:
				continue
			for v in master[off + io + 8:off + io + il]:
				c[v] = c.get(v, 0) + 1
	return dict(sorted(c.items()))


# --------------------------------------------------------------------------
# Root palette
# --------------------------------------------------------------------------


def write_root_palette(master: bytes, rgb_of: Dict[int, Tuple[int, int, int]] = ROOT_PATCH_RGB) -> bytes:
	"""Write rgb_of into the palette item of every sub. Only these entries are allowed (the P3 window + 255)."""
	allowed = set(ROOT_PATCH_RGB)
	if any(a not in allowed for a in rgb_of):
		raise Refusal("entry outside the DUNGCOM patch set")
	out = bytearray(master)
	for off, ln in a4e.subs_of(master):
		sub = master[off:off + ln]
		io, first, count = a4e.palette_item(sub)
		for a, rgb in sorted(rgb_of.items()):
			if not (first <= a < first + count):
				raise Refusal("entry %d outside the sub palette %d..%d" % (a, first, first + count - 1))
			o = off + io + a4e.PAL_HDR + 3 * (a - first)
			out[o:o + 3] = bytes(rgb)
	return bytes(out)


def root_patch_changes(stock: bytes, patched: bytes) -> Dict[str, object]:
	"""Per sub: which entries change RGB, and how many stock pixels of the sub's TILES use a changed entry."""
	per_sub = []
	for k, (off, ln) in enumerate(a4e.subs_of(stock)):
		s = stock[off:off + ln]
		io, first, count = a4e.palette_item(s)
		changed = []
		for a in sorted(ROOT_PATCH_RGB):
			o = io + a4e.PAL_HDR + 3 * (a - first)
			old = tuple(s[o:o + 3])
			new = tuple(patched[off + o:off + o + 3])
			if old != new:
				changed.append({"entry": a, "stock_rgb": list(old), "new_rgb": list(new)})
		items = a4e.items_of(s)
		px = 0
		for j, (ii, il) in enumerate(items):
			if j == 0:
				continue
			for v in s[ii + 8:ii + il]:
				if v in {c["entry"] for c in changed}:
					px += 1
		per_sub.append({"sub": k + 1, "changed_entries": changed, "stock_tile_pixels_on_changed_entries": px})
	return {"per_sub": per_sub}


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _within(child: Path, parent: Path) -> bool:
	try:
		child.resolve().relative_to(parent.resolve())
		return True
	except ValueError:
		return False


def validate_out_dir(out: Path, installs: Sequence[Path]) -> Path:
	out = out.resolve()
	if "data" not in [p.lower() for p in out.parts]:
		raise Refusal("--out must be inside a folder named data: %s" % out)
	for inst in installs:
		if _within(out, inst):
			raise Refusal("--out is inside an install folder: %s" % inst)
	if out.exists() and any(out.iterdir()):
		raise Refusal("--out exists and is not empty: %s" % out)
	return out


def write_contact(tiles: Sequence[bytes], path: Path) -> None:
	from PIL import Image, ImageDraw  # local: only the CLI needs it
	cols = 5
	rows = (len(tiles) + cols - 1) // cols
	pad = 8
	cell = TILE_W + pad
	img = Image.new("RGB", (cols * cell + pad, rows * (cell + 14) + pad), (32, 32, 32))
	d = ImageDraw.Draw(img)
	for i, t in enumerate(tiles):
		x0 = pad + (i % cols) * cell
		y0 = pad + (i // cols) * (cell + 14)
		for y in range(TILE_H):
			for x in range(TILE_W):
				img.putpixel((x0 + x, y0 + y), ega_rgb(t[y * TILE_W + x]))
		d.text((x0, y0 + TILE_H + 2), "PoR %d" % i, fill=(220, 220, 220))
	img.save(path)


def build(install: Path, frua_disk2: Path, out: Path, variant: str = "ega") -> dict:
	out = validate_out_dir(out, [install, frua_disk2])
	tiles, por_meta = read_por_tiles(install)
	stock_path = frua_disk2 / "DUNGCOM.TLB"
	stock = stock_path.read_bytes()
	subs = a4e.subs_of(stock)
	if len(subs) != 5:
		raise Refusal("DUNGCOM has %d subs, want 5" % len(subs))
	patched = write_root_palette(stock)
	verify = a4e.verify_palette_only(stock, patched, ROOT_PATCH_RGB)
	if verify:
		raise Refusal("root palette write failed verification: %s" % verify)
	files: Dict[str, bytes] = {}
	for k in range(5):
		off, ln = subs[k]
		sub = stock[off:off + ln]
		# the p3 variant also writes the P3 window into the per-id palette item (run C); ega writes no palette
		files["perid-tiles/DUNG1%03d.TLB" % (k + 1)] = por_tile_sub(
			sub, tiles, palette_rgb=(ROOT_PATCH_RGB if variant == "p3" else None), variant=variant)
		files["perid-markers/DUNG1%03d.TLB" % (k + 1)] = marker_sub(sub, MARKER_ENTRY[k + 1])
		files["probe/DUNG1%03d.TLB" % (k + 1)] = probe_sub(sub)
	files["palette/DUNGCOM.TLB"] = patched
	out.mkdir(parents=True, exist_ok=True)
	for rel, data in files.items():
		p = out / rel
		p.parent.mkdir(parents=True, exist_ok=True)
		p.write_bytes(data)
	write_contact(tiles, out / "por-tiles-contact.png")
	rep = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "playable": False,
		"por": por_meta, "por_census": {str(k): v for k, v in census(tiles).items()},
		"stock": {"file": "DISK2/DUNGCOM.TLB", "sha256": sha256(stock), "subs": 5,
				  "tile_pixels_by_entry_sample": {str(k): v for k, v in list(sub_stock_tiles_usage(stock).items())[:8]},
				  "tile_pixels_on_255": sub_stock_tiles_usage(stock).get(255, 0)},
		"map": {"variant": variant, "tile_item_order": "PoR tile k -> FRUA item k+1 (ASSUME); FRUA item 26 stock",
				"payload_order": "planar by 4: byte[(x%4)*144 + y*6 + x//4] (MEAS, docs section 3)",
				"por_index_to_entry": {str(k): v for k, v in TILE_VARIANTS[variant].items()},
				"por_index_to_rgb_written": {str(k): list(ROOT_PATCH_RGB[v]) if v in ROOT_PATCH_RGB else None
											 for k, v in TILE_VARIANTS[variant].items()}},
		"marker_entries": {str(k): v for k, v in MARKER_ENTRY.items()},
		"root_patch": {"entries": {str(a): list(rgb) for a, rgb in sorted(ROOT_PATCH_RGB.items())},
					   "verify_problems": verify, "sha256": sha256(patched),
					   "changes": root_patch_changes(stock, patched)},
		"files": {rel: {"bytes": len(data), "sha256": sha256(data)} for rel, data in sorted(files.items())},
		"labels": "MEAS: the census, header, sizes and the stock tile usage. ASSUME: row-major 8bpp tile payload and "
				  "the tile order. HYPOTHESIS: DOS reads the per-id names (D5-2, not decided here).",
	}
	(out / "report.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART D5: PoR DUNGCOM combat-room tiles in FRUA DUNGCOM form.")
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance POOLRAD folder (read only)")
	ap.add_argument("--frua-disk2", type=Path, required=True, help="Unlimited Adventures DISK2 folder (read only)")
	ap.add_argument("--out", type=Path, required=True, help="new or empty folder under data/")
	ap.add_argument("--variant", choices=sorted(TILE_VARIANTS), default="ega",
	                help="ega (default): PoR index = EGA entry; p3: the run C map (0->255, 8->0, P3 window)")
	args = ap.parse_args(argv)
	try:
		rep = build(args.install, args.frua_disk2, args.out, args.variant)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	print(json.dumps({"out": str(args.out), "files": len(rep["files"]),
					  "por_census": rep["por_census"]}, indent=2))
	return 0


if __name__ == "__main__":
	sys.exit(main())
