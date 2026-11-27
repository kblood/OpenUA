#!/usr/bin/env python3
"""G-ART A4e: which combat palette supplies the orc's colours, and two DOS packagings for it.

Status: OFFLINE TOOL. playable: false. It reads the stock DISK2 files and writes copies
into a folder under a folder named data. It never writes an install.

Static facts this tool measures (MEAS, from the stock DOS install):
  * DISK2\\DUNGCOM.TLB and DISK2\\WILDCOM.TLB are HLIB masters whose entries are nested
    TILE sub-libraries (DungCom1..5, WildCom1..4). Item 0 of each sub is a palette item
    (first colour 32, count 224 = entries 32..255). Items 1.. are 24x24 pictures.
  * Every combat palette item (all nine sub-libraries) equals the stock CPIC.TLB palette
    item (ptr 1, entries 144..255) over entries 144..254. Only entry 255 differs (the key).
  * WILDCOM's pictures use NO pixel in 144..254. DUNGCOM sub 3 uses 141 px there.
  * DUNGCOM sub 3 and sub 5 carry a colour-cycle range at 30..61 (none in 144..254);
    WILDCOM's palette items carry none.
  * CKIT.EXE carries the strings "WildCom1", "DungCom1" and the name formats
    "CPIC1%03d.tlb" and "%s%d%03d.tlb".

What this tool writes (on request):
  * a copy of a stock palette master (DUNGCOM.TLB or WILDCOM.TLB) with EGA RGB written into
    the palette item of every sub-library at a chosen window of absolute entries;
  * a per-id picture container CPIC1<id>.TLB (a TILE GLIB with two picture items, bank 0 and
    bank 1) for the orc, planar (method 0x15), keyed with the same window.

Window: a list of absolute entries (144..254) in ascending PoR EGA colour order. PoR 0 -> 255
(the key) and PoR 8 -> 0, as in gfx_a4d_cpic_splice.colour_map.

Labels: MEAS = read from a file here; ASSUME = a stated reading not checked here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_a4e_combat_palette.py"
PAL_HDR = 8
KEY = 255
BAND = range(144, 255)           # entries 144..254 (255 is the key, never written)
DEFAULT_WINDOW = (174, 179, 193, 194, 202, 228, 247, 252, 254)   # least-used in DUNGCOM + stock CPIC (MEAS)


class Refusal(Exception):
	pass


def sha256(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------
# HLIB masters and nested sub-libraries
# --------------------------------------------------------------------------


def _pointers(buf: bytes) -> Tuple[int, int, List[int]]:
	"""(magic, count_of_items, pointer list incl. EOF) of an HLIB-form file."""
	if buf[:4] != b"HLIB":
		raise Refusal("not an HLIB-form file")
	n = struct.unpack_from("<H", buf, 8)[0] + 1
	ptrs = list(struct.unpack_from("<%dI" % n, buf, 16))
	if ptrs[-1] != len(buf):
		raise Refusal("EOF pointer %d != size %d" % (ptrs[-1], len(buf)))
	return buf[11], n - 1, ptrs


def items_of(buf: bytes) -> List[Tuple[int, int]]:
	"""(offset, length) of every item of an HLIB-form file."""
	_, count, ptrs = _pointers(buf)
	return [(ptrs[k], ptrs[k + 1] - ptrs[k]) for k in range(count)]


def subs_of(master: bytes) -> List[Tuple[int, int]]:
	"""(offset, length) of each nested HLIB sub-library of a master."""
	return [(off, ln) for off, ln in items_of(master) if master[off:off + 4] == b"HLIB"]


def palette_item(sub: bytes) -> Tuple[int, int, int]:
	"""(item offset within sub, first colour, count) of item 0 of a sub-library."""
	io, il = items_of(sub)[0]
	first, count = struct.unpack_from("<HH", sub, io + 2)
	if il < PAL_HDR + 3 * count:
		raise Refusal("item 0 of sub is too short for %d colours" % count)
	return io, first, count


def sub_palette(master: bytes, k: int) -> Dict[int, Tuple[int, int, int]]:
	off, ln = subs_of(master)[k]
	sub = master[off:off + ln]
	io, first, count = palette_item(sub)
	return {first + i: tuple(sub[io + PAL_HDR + 3 * i: io + PAL_HDR + 3 * i + 3]) for i in range(count)}


# --------------------------------------------------------------------------
# Usage (harm) and writing the palette
# --------------------------------------------------------------------------


def picture_payloads(sub: bytes) -> List[bytes]:
	"""Payloads of the pictures of a sub-library (every item but item 0, the palette)."""
	out = []
	for j, (io, il) in enumerate(items_of(sub)):
		if j == 0:
			continue
		it = sub[io:io + il]
		h, _yb, _xb, w4, _m = struct.unpack_from("<HHHBB", it, 0)
		if len(it) - 8 != h * 4 * w4:
			raise Refusal("sub item %d: payload %d != %dx%d" % (j, len(it) - 8, h, 4 * w4))
		out.append(it[8:])
	return out


def usage_of_subs(master: bytes) -> Counter:
	c: Counter = Counter()
	for off, ln in subs_of(master):
		for p in picture_payloads(master[off:off + ln]):
			c.update(p)
	return c


def window_map(used: Sequence[int], entries: Sequence[int]) -> Dict[int, int]:
	"""PoR EGA index -> absolute entry: 0 -> key, 8 -> 0, the rest in ascending order -> entries."""
	used = sorted(set(used) - {0, 8})
	if len(used) > len(entries):
		raise Refusal("%d colours, %d entries" % (len(used), len(entries)))
	cmap = {0: KEY, 8: 0}
	for v, a in zip(used, entries):
		cmap[v] = a
	return cmap


def rgb_map(cmap: Dict[int, int]) -> Dict[int, Tuple[int, int, int]]:
	"""Absolute entry -> EGA standard RGB for the PoR colour mapped there (not 0, not the key)."""
	out = {}
	for v, a in cmap.items():
		if a in (0, KEY):
			continue
		out[a] = tuple(ppd.EGA_STANDARD_PALETTE[v])  # type: ignore[assignment]
	return out


def write_palette(master: bytes, rgb_of: Dict[int, Tuple[int, int, int]]) -> Tuple[bytes, dict]:
	"""Write rgb_of (absolute entry -> RGB) into the palette item of every sub-library of master."""
	if any(a not in BAND for a in rgb_of):
		raise Refusal("entries outside 144..254 are not written by this tool")
	out = bytearray(master)
	n = 0
	for off, ln in subs_of(master):
		sub = master[off:off + ln]
		io, first, count = palette_item(sub)
		for a, rgb in sorted(rgb_of.items()):
			if not (first <= a < first + count):
				raise Refusal("entry %d outside the sub palette %d..%d" % (a, first, first + count - 1))
			o = off + io + PAL_HDR + 3 * (a - first)
			out[o:o + 3] = bytes(rgb)
			n += 3
	return bytes(out), {"subs": len(subs_of(master)), "bytes_written": n}


def verify_palette_only(stock: bytes, out: bytes, rgb_of: Dict[int, Tuple[int, int, int]]) -> List[str]:
	problems = []
	if len(out) != len(stock):
		problems.append("size changed")
	if items_of(out) != items_of(stock):
		problems.append("item layout changed")
	allowed = set()
	for off, ln in subs_of(stock):
		io, first, count = palette_item(stock[off:off + ln])
		for a in rgb_of:
			o = off + io + PAL_HDR + 3 * (a - first)
			allowed.update(range(o, o + 3))
	bad = [i for i in range(min(len(stock), len(out))) if stock[i] != out[i] and i not in allowed]
	if bad:
		problems.append("%d bytes changed outside the palette slots" % len(bad))
	for k in range(len(subs_of(out))):
		sp = sub_palette(out, k)
		for a, rgb in rgb_of.items():
			if sp.get(a) != tuple(rgb):
				problems.append("sub %d entry %d reads back %r, want %r" % (k + 1, a, sp.get(a), rgb))
	return problems


# --------------------------------------------------------------------------
# Per-id picture container (CPIC1<id>.TLB): TILE GLIB, items = banks
# --------------------------------------------------------------------------


def build_glib(items: Sequence[bytes], tag: bytes = b"TILE", magic: int = 0) -> bytes:
	"""A TILE HLIB layout (the form of the DUNGCOM/WILDCOM subs when magic is 0, and of a master when 1):
	'HLIB', LE size, WORD = number of ITEMS, byte 10 zero, byte 11 magic, tag, (items+1) pointers, items.

	The WORD is the item count, not count-1: the DUNGCOM sub-library at ptr 1 has WORD 27 and
	27 items (MEAS). Writing count-1 made the game read a one-item library and fail with
	"Invalid item (1/1)" when it asked for item 1 (OBSERVED, T14n window 19484)."""
	n = len(items)
	if n < 1:
		raise Refusal("no items")
	ptrs = [16 + 4 * (n + 1)]
	for it in items:
		ptrs.append(ptrs[-1] + len(it))
	buf = bytearray(b"HLIB" + struct.pack("<I", ptrs[-1]) + struct.pack("<H", n) + bytes([0, magic]) + tag)
	buf += struct.pack("<%dI" % (n + 1), *ptrs)
	for it in items:
		buf += it
	return bytes(buf)


def build_per_id(install: Path, pic_file: str, block: int, cmap: Dict[int, int], monster_id: int) -> Tuple[bytes, dict]:
	"""CPIC<monster_id>.TLB: a TILE GLIB with bank 0 and bank 1 = the same orc picture.

	The stock CPIC pairs id a with a+128 (id 3 -> bank 1 is id 131); both banks get the orc here."""
	import gfx_cpic_convert as gcc  # noqa: E402
	import gfx_pic_convert as gpc  # noqa: E402
	data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
	ent = gpc.select_block(entries, block, None)
	frame = gcc.frame0(gpc.raw_of(data, base, ent))
	item = a4d.hlib_item(frame, cmap)
	buf = build_glib([item, item])
	meta = {"name": "CPIC1%03d.TLB" % monster_id, "items": 2, "bytes": len(buf), "sha256": sha256(buf),
			"source": {"file": pic_file, "block": block, "height": frame.height, "width": frame.width}}
	return buf, meta


class _Flat:
	"""A solid frame (every pixel one PoR colour): the marker picture for the name tests."""
	def __init__(self, width: int, height: int, por_index: int):
		self.width, self.height = width, height
		self.indices = [por_index] * (width * height)


def build_marker_per_id(monster_id: int, cmap: Dict[int, int], por_index: int = 15) -> Tuple[bytes, dict]:
	"""CPIC<id>.TLB holding a solid 24x24 block of one PoR colour (default 15 = white, entry 254).

	Used only to tell a root per-id file from a design-local one: the marker looks nothing like
	the orc or the stock spear-carrier, and it uses only the same palette window."""
	frame = _Flat(24, 24, por_index)
	item = a4d.hlib_item(frame, cmap)
	buf = build_glib([item, item])
	return buf, {"name": "CPIC1%03d.TLB" % monster_id, "items": 2, "bytes": len(buf), "sha256": sha256(buf),
				 "marker_por_index": por_index, "marker_entry": cmap[por_index]}


def read_glib(buf: bytes) -> List[bytes]:
	return [buf[o:o + l] for o, l in items_of(buf)]


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART A4e: combat palette write (DUNGCOM or WILDCOM) and CPIC1<id>.")
	ap.add_argument("--master", type=Path, default=None, help="stock DISK2/DUNGCOM.TLB or WILDCOM.TLB (read only)")
	ap.add_argument("--stock-cpic", type=Path, default=None, help="stock DISK2/CPIC.TLB (read only, usage only)")
	ap.add_argument("--orc-report", required=True, type=Path, help="A4d report.json (source and PoR indices)")
	ap.add_argument("--entries", default=",".join(map(str, DEFAULT_WINDOW)),
					help="comma list of absolute entries 144..254, ascending PoR colour order")
	ap.add_argument("--per-id-install", type=Path, default=None,
					help="Pool of Radiance folder (read only): also write CPIC1003.TLB")
	ap.add_argument("--out", required=True, type=Path, help="new folder under a folder named data")
	ap.add_argument("--marker", action="store_true",
					help="with --per-id-install: write the solid marker CPIC1003.TLB instead of the orc")
	args = ap.parse_args(argv)
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	if args.out.exists() and any(args.out.iterdir()):
		print("refused: output folder not empty: %s" % args.out, file=sys.stderr)
		return 2
	rep_a4d = json.loads(args.orc_report.read_text(encoding="utf-8"))
	used = [int(v) for v in rep_a4d["source"]["por_indices_used"]]
	entries = [int(x) for x in args.entries.split(",") if x.strip()]
	cmap = window_map(used, entries)
	rgb_of = rgb_map(cmap)
	report: dict = {
		"schema": "openua.gfx-a4e-combat-palette",
		"schema_version": 1,
		"tool": TOOL,
		"window": {"por_to_abs": {str(v): a for v, a in sorted(cmap.items())}},
		"entries_rgb": {str(a): list(v) for a, v in sorted(rgb_of.items())},
	}
	args.out.mkdir(parents=True, exist_ok=True)
	if args.master is not None:
		stock = args.master.read_bytes()
		out_bytes, info = write_palette(stock, rgb_of)
		problems = verify_palette_only(stock, out_bytes, rgb_of)
		if problems:
			print("refused: " + "; ".join(problems[:5]), file=sys.stderr)
			return 2
		name = args.master.name.upper()
		(args.out / name).write_bytes(out_bytes)
		u = usage_of_subs(stock)
		report["master"] = {
			"name": name, "stock_sha256": sha256(stock), "out_sha256": sha256(out_bytes),
			"write": info, "read_back": "ok",
			"stock_pixels_on_entries": {str(a): u[a] for a in sorted(rgb_of)},
		}
		if args.stock_cpic is not None:
			c = args.stock_cpic.read_bytes()
			m = a4d.parse_master(c)
			px, _ = a4d.stock_usage(c, m, skip_ptrs=a4d.ORC_PTRS)
			report["stock_cpic_pixels_on_entries"] = {str(a): px[a] for a in sorted(rgb_of)}
	if args.per_id_install is not None:
		if args.marker:
			pid, meta = build_marker_per_id(3, cmap)
		else:
			pid, meta = build_per_id(args.per_id_install, rep_a4d["source"]["file"], rep_a4d["source"]["block"], cmap, 3)
		(args.out / "CPIC1003.TLB").write_bytes(pid)
		report["per_id"] = meta
	(args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
	print("window:", entries, "rgb:", {a: v for a, v in sorted(rgb_of.items())})
	if "master" in report:
		print("wrote %s sha256 %s" % (report["master"]["name"], report["master"]["out_sha256"][:16]))
	if "per_id" in report:
		print("wrote CPIC1003.TLB sha256 %s" % report["per_id"]["sha256"][:16])
	return 0


if __name__ == "__main__":
	sys.exit(main())
