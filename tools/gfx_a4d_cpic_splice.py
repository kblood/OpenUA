#!/usr/bin/env python3
"""G-ART A4d: splice a PoR combat picture into the stock DOS FRUA DISK2/CPIC.TLB.

Status: OFFLINE WRITER. playable: false. Nothing is run in DOS or DOSBox-X here; the
output is for a work copy only. The stock install is read only.

What it writes (one new folder under a folder named data):
  OUT/CPIC.TLB     the stock file with two pictures and some palette entries changed
  OUT/report.json  the numbers behind it (sha256 of stock and output, the colour map,
                   the palette entries used, the stock pixels those entries touch,
                   and the read-back checks)

Stock layout (MEAS, docs/gfx-a4c-combat-art.md section 3; re-read here):
  * HLIB master, magic 1, tag TILE (not HLIB: gfx_dos_tlb refuses it). 257 pointers.
  * id table at ptr[0]: 254 ids. id 3 (ORC) -> ptr 6, id 131 -> ptr 7.
  * ptr 1 is the palette item: 8-byte header (first colour LE16 at +2 = 144, count LE16 at
    +4 = 112), then 112 RGB triples (8-bit), entries 144..255.
  * every picture entry is one bare item: LE header (height, 0, 0, width/4, method 0x15),
    then height*width raw bytes, row-major, absolute palette indices, key 255 skipped.
    The header and payload match art_convert's HLIB writer byte for byte (checked in the
    tests against gfx_a4c's converted leaf).

The PoR picture is keyed the A4c way (gfx_cpic_convert.keyed_index): PoR 0 -> key 255,
PoR 8 -> index 0, other EGA indices kept. Because the stock palette is one shared item,
a PoR colour can only take an absolute index whose RGB we may change, and every stock
picture that uses that index changes colour. This tool therefore does NOT use the
contiguous window 144..159 by default: it picks the palette entries the stock pictures
use LEAST (fewest pixels), then reports exactly which stock pixels and pictures change.
--contiguous-base N forces a window (e.g. 144) for comparison.

Labels: MEAS = read from a file here; ASSUME = a stated reading not checked here.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import art_convert as ac  # noqa: E402
import gfx_cpic_convert as gcc  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_a4d_cpic_splice.py"
MASTER_TAG_OK = (b"TILE", b"HLIB")
METHOD_RAW = 0x15            # stock method (MEAS: all 254 stock entries)
KEY = 255                    # stock transparency key (MEAS)
PAL_HDR = 8
PAL_FIRST_DEFAULT = 144      # stock palette first colour (MEAS)
ORC_IDS = (3, 131)           # stock ids whose pictures this splice replaces (MEAS, id table)
ORC_PTRS = (6, 7)            # their pointer numbers (MEAS)
DEFAULT_BLOCK = ("CPIC2", 4)  # PoR ORC picture (MEAS, docs/gfx-a4c-combat-art.md)


class Refusal(Exception):
	pass


# --------------------------------------------------------------------------
# Master container
# --------------------------------------------------------------------------


def parse_master(buf: bytes) -> dict:
	"""Read the master: pointers, id table, palette item. Refuses anything else."""
	if buf[:4] != b"HLIB" or buf[12:16] not in MASTER_TAG_OK or buf[11] != 1:
		raise Refusal("not a magic-1 HLIB master with a TILE or HLIB tag")
	n = struct.unpack_from("<H", buf, 8)[0] + 1
	ptrs = list(struct.unpack_from("<%dI" % n, buf, 16))
	if ptrs[-1] != len(buf):
		raise Refusal("EOF pointer %d != file size %d" % (ptrs[-1], len(buf)))
	idt = buf[ptrs[0]:ptrs[1]]
	count = struct.unpack_from("<H", idt, 0)[0]
	ids = {}
	for i in range(count):
		sid, pno = struct.unpack_from("<HH", idt, 2 + 4 * i)
		ids[sid] = pno
	pal = buf[ptrs[1]:ptrs[2]]
	first, ncol = struct.unpack_from("<HH", pal, 2)
	if len(pal) != PAL_HDR + 3 * ncol:
		raise Refusal("palette item length %d does not match %d entries" % (len(pal), ncol))
	return {"ptrs": ptrs, "ids": ids, "pal_first": first, "pal_count": ncol, "pal_off": ptrs[1],
			"n_ptr": n}


def entry(buf: bytes, ptrs: Sequence[int], k: int) -> bytes:
	return buf[ptrs[k]:ptrs[k + 1]]


def picture_pixels(e: bytes) -> Tuple[int, int, bytes]:
	"""-> (height, width, payload) of one stock picture entry; refuses other methods."""
	h, yb, xb, w4, meth = struct.unpack_from("<HHHBB", e, 0)
	if meth != METHOD_RAW or yb or xb:
		raise Refusal("entry header %r is not method 0x15 with zero offsets" % (e[:8],))
	width = 4 * w4
	payload = e[8:]
	if len(payload) != h * width:
		raise Refusal("entry payload %d bytes, expected %dx%d" % (len(payload), width, h))
	return h, width, payload


# --------------------------------------------------------------------------
# Stock usage and choice of palette entries
# --------------------------------------------------------------------------


def stock_usage(buf: bytes, m: dict, skip_ptrs: Sequence[int] = ()) -> Tuple[Counter, Dict[int, set]]:
	"""Pixels per absolute index over the stock pictures, and the pointer numbers using each."""
	px: Counter = Counter()
	users: Dict[int, set] = defaultdict(set)
	ptrs = m["ptrs"]
	for k in range(2, m["n_ptr"] - 1):
		if k in skip_ptrs:
			continue
		_, _, payload = picture_pixels(entry(buf, ptrs, k))
		for v, c in Counter(payload).items():
			px[v] += c
			users[v].add(k)
	return px, users


def choose_entries(px: Counter, first: int, count: int, need: int, exclude: Sequence[int] = (KEY,)) -> List[int]:
	"""The `need` palette indices with the fewest stock pixels (ties: lower index first).

	Candidates are palette indices in first..first+count-1 that are not excluded.
	Index 0..143 are not in the palette item and are never chosen here."""
	cands = [i for i in range(first, first + count) if i not in exclude]
	cands.sort(key=lambda i: (px[i], i))
	if len(cands) < need:
		raise Refusal("need %d palette entries, only %d candidates" % (need, len(cands)))
	return sorted(cands[:need])


def colour_map(frame: ppd.Frame, entries: Sequence[int]) -> Dict[int, int]:
	"""PoR EGA index -> absolute index.

	PoR 0 -> 255 (key), PoR 8 -> 0 (the A4c keyed rule). Every other EGA index the frame uses
	gets one palette entry from `entries`, in ascending PoR order."""
	used = sorted(set(frame.indices) - {0, 8})
	if len(used) > len(entries):
		raise Refusal("frame uses %d colours, %d entries given" % (len(used), len(entries)))
	cmap = {0: KEY, 8: 0}
	for v, a in zip(used, entries):
		cmap[v] = a
	return cmap


def hlib_item(frame: ppd.Frame, cmap: Dict[int, int]) -> bytes:
	"""One stock-form picture entry: LE header (h, 0, 0, width/4, 0x15) + Mode-X planar pixels.

	MEAS (2026-11-27, this run): method 0x15 is Mode-X plane-major (4 planes over the whole
	picture), not row-major. art_convert.planarize is the DOS writer. A row-major payload
	reads back as scrambled noise in DOS FRUA (the first root test, 08-combat-root-test.png)."""
	if frame.width % 4:
		raise Refusal("frame width %d is not a multiple of 4" % frame.width)
	if frame.width // 4 > 255 or frame.height > 65535:
		raise Refusal("frame %dx%d exceeds the header fields" % (frame.width, frame.height))
	linear = bytes(cmap[v] for v in frame.indices)
	body = ac.planarize(linear, frame.width, frame.height)
	return struct.pack("<HHHBB", frame.height, 0, 0, frame.width // 4, METHOD_RAW) + body


def decode_item(e: bytes, inv: Dict[int, int]) -> Tuple[int, int, List[Optional[int]]]:
	"""Read back one entry (DOS planar -> linear) -> (height, width, PoR indices, None = key)."""
	h, w, payload = picture_pixels(e)
	out: List[Optional[int]] = []
	for a in ac.deplanarize(payload, w, h):
		if a == KEY:
			out.append(None)
		elif a in inv:
			out.append(inv[a])
		else:
			raise Refusal("read-back index %d is not in the colour map" % a)
	return h, w, out


# --------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------


def ega_rgb(v: int) -> Tuple[int, int, int]:
	return tuple(ppd.EGA_STANDARD_PALETTE[v])  # type: ignore[return-value]


def set_palette(buf: bytearray, m: dict, cmap: Dict[int, int], por_of: Dict[int, int]) -> Dict[int, Tuple[int, int, int]]:
	"""Write EGA RGB into the palette entries the colour map uses (not 0, not the key)."""
	written = {}
	for v, a in cmap.items():
		if a in (0, KEY):
			continue
		rgb = ega_rgb(por_of[a])
		off = m["pal_off"] + PAL_HDR + 3 * (a - m["pal_first"])
		buf[off:off + 3] = bytes(rgb)
		written[a] = rgb
	return written


# --------------------------------------------------------------------------
# Splice, verify, harm
# --------------------------------------------------------------------------


def splice(stock: bytes, frame: ppd.Frame, entries: Sequence[int]) -> Tuple[bytes, Dict[int, int], Dict[int, Tuple[int, int, int]]]:
	m = parse_master(stock)
	cmap = colour_map(frame, entries)
	por_of = {a: v for v, a in cmap.items() if a not in (0, KEY)}
	item = hlib_item(frame, cmap)
	ptrs = m["ptrs"]
	out = bytearray(stock)
	for k in ORC_PTRS:
		old = entry(stock, ptrs, k)
		if len(old) != len(item):
			raise Refusal("ptr %d is %d bytes, new item %d: size must match" % (k, len(old), len(item)))
		out[ptrs[k]:ptrs[k + 1]] = item
	written = set_palette(out, m, cmap, por_of)
	return bytes(out), cmap, written


def verify(stock: bytes, out: bytes, frame: ppd.Frame, cmap: Dict[int, int], written: Dict[int, Tuple[int, int, int]]) -> List[str]:
	problems: List[str] = []
	ms, mo = parse_master(stock), parse_master(out)
	if ms["ptrs"] != mo["ptrs"]:
		problems.append("pointer list changed")
	if ms["ids"] != mo["ids"]:
		problems.append("id table changed")
	if len(out) != len(stock):
		problems.append("file size changed")
	changed_entries = set(ORC_PTRS)
	for k in range(1, ms["n_ptr"] - 1):
		if k in changed_entries or k == 1:
			continue
		if entry(stock, ms["ptrs"], k) != entry(out, mo["ptrs"], k):
			problems.append("untouched entry %d changed" % k)
	pal_s = stock[ms["pal_off"]:ms["ptrs"][2]]
	pal_o = out[mo["pal_off"]:mo["ptrs"][2]]
	if pal_s[:PAL_HDR] != pal_o[:PAL_HDR]:
		problems.append("palette header changed")
	for i in range(mo["pal_count"]):
		a = mo["pal_first"] + i
		s_rgb = pal_s[PAL_HDR + 3 * i:PAL_HDR + 3 * i + 3]
		o_rgb = pal_o[PAL_HDR + 3 * i:PAL_HDR + 3 * i + 3]
		if a in written:
			if tuple(o_rgb) != written[a]:
				problems.append("palette %d RGB %r != written %r" % (a, tuple(o_rgb), written[a]))
		elif s_rgb != o_rgb:
			problems.append("palette %d changed but not chosen" % a)
	# read-back: abs index -> PoR index (abs 0 reads back as PoR 8; the key reads back as None).
	# Expected: PoR 0 -> None (key), every other PoR index comes back unchanged.
	inv = {a: v for v, a in cmap.items()}
	want = [None if v == 0 else v for v in frame.indices]
	for k in ORC_PTRS:
		h, w, px = decode_item(entry(out, mo["ptrs"], k), inv)
		if (h, w) != (frame.height, frame.width):
			problems.append("ptr %d size %dx%d, want %dx%d" % (k, w, h, frame.width, frame.height))
			continue
		if px != want:
			problems.append("ptr %d read-back pixels differ from the PoR frame" % k)
	return problems


def harm(stock: bytes, cmap: Dict[int, int], written: Dict[int, Tuple[int, int, int]]) -> dict:
	m = parse_master(stock)
	px, users = stock_usage(stock, m, skip_ptrs=ORC_PTRS)
	changed = sorted(written)
	pics = set()
	for a in changed:
		pics |= users.get(a, set())
	pixels = sum(px[a] for a in changed)
	id_of = {p: s for s, p in m["ids"].items()}
	return {
		"changed_palette_entries": changed,
		"stock_pixels_on_changed_entries": pixels,
		"stock_pictures_touched": len(pics),
		"stock_pictures_touched_ids": sorted(id_of.get(p, -1) for p in pics),
		"per_entry": {str(a): {"pixels": px[a], "pictures": len(users.get(a, set()))} for a in changed},
	}


def sha256(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def smooth_share(linear: bytes, w: int, h: int) -> float:
	"""Share of horizontally adjacent equal pixels: a crude 'is this a picture' measure."""
	return round(sum(1 for y in range(h) for x in range(w - 1)
					 if linear[y * w + x] == linear[y * w + x + 1]) / (h * (w - 1)), 3)


def layout_check(stock: bytes, out: bytes) -> dict:
	"""Stock id 3 (ptr 6) and the new ptr 6, both read as DOS planar: smoothness of each."""
	ms, mo = parse_master(stock), parse_master(out)
	hs, ws, ps = picture_pixels(entry(stock, ms["ptrs"], ORC_PTRS[0]))
	ho, wo, po = picture_pixels(entry(out, mo["ptrs"], ORC_PTRS[0]))
	return {"stock_ptr6_planar_smooth": smooth_share(ac.deplanarize(ps, ws, hs), ws, hs),
			"stock_ptr6_row_major_smooth": smooth_share(ps, ws, hs),
			"new_ptr6_planar_smooth": smooth_share(ac.deplanarize(po, wo, ho), wo, ho),
			"new_ptr6_row_major_smooth": smooth_share(po, wo, ho)}


def run(stock_path: Path, install: Path, pic_file: str, block: int, out_dir: Path,
		contiguous_base: Optional[int] = None) -> dict:
	stock = stock_path.read_bytes()
	m = parse_master(stock)
	data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
	ent = gpc.select_block(entries, block, None)
	frame = gcc.frame0(gpc.raw_of(data, base, ent))
	used = sorted(set(frame.indices) - {0, 8})
	px, _ = stock_usage(stock, m, skip_ptrs=ORC_PTRS)
	if contiguous_base is None:
		chosen = choose_entries(px, m["pal_first"], m["pal_count"], len(used))
	else:
		chosen = list(range(contiguous_base, contiguous_base + len(used)))
		if chosen[-1] >= KEY:
			raise Refusal("contiguous window runs into the key")
	out, cmap, written = splice(stock, frame, chosen)
	problems = verify(stock, out, frame, cmap, written)
	if problems:
		raise Refusal("read-back failed: " + "; ".join(problems[:5]))
	if out_dir.exists() and any(out_dir.iterdir()):
		raise Refusal("output folder not empty: %s" % out_dir)
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / "CPIC.TLB").write_bytes(out)
	report = {
		"schema": "openua.gfx-a4d-cpic-splice",
		"schema_version": 1,
		"tool": TOOL,
		"source": {"file": pic_file, "block": block, "height": frame.height, "width": frame.width,
				   "por_indices_used": used, "por_index_0_share": frame.indices.count(0) / len(frame.indices)},
		"stock": {"path_label": "DISK2/CPIC.TLB", "bytes": len(stock), "sha256": sha256(stock)},
		"output": {"bytes": len(out), "sha256": sha256(out), "file": str((out_dir / "CPIC.TLB").as_posix())},
		"ids_replaced": {str(i): p for i, p in zip(ORC_IDS, ORC_PTRS)},
		"colour_map": {str(v): a for v, a in sorted(cmap.items())},
		"palette_entries": {str(a): list(rgb) for a, rgb in sorted(written.items())},
		"window": "contiguous %d" % contiguous_base if contiguous_base is not None else "least-used",
		"harm": harm(stock, cmap, written),
		"layout": layout_check(stock, out),
		"verify": "ok",
	}
	(out_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
	return report


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART A4d: splice a PoR combat picture into DISK2/CPIC.TLB (work copy).")
	ap.add_argument("--stock", required=True, type=Path, help="stock DISK2/CPIC.TLB (read only)")
	ap.add_argument("--install", required=True, type=Path, help="Pool of Radiance folder (read only)")
	ap.add_argument("--file", dest="pic_file", default=DEFAULT_BLOCK[0])
	ap.add_argument("--block", type=int, default=DEFAULT_BLOCK[1])
	ap.add_argument("--contiguous-base", type=int, default=None,
					help="use a contiguous window at N (e.g. 144) instead of the least-used entries")
	ap.add_argument("--out", required=True, type=Path, help="new folder under a folder named data")
	args = ap.parse_args(argv)
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	try:
		rep = run(args.stock, args.install, args.pic_file, args.block, args.out,
				  contiguous_base=args.contiguous_base)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	h = rep["harm"]
	print("wrote %s (%d bytes, sha256 %s)" % (args.out / "CPIC.TLB", rep["output"]["bytes"], rep["output"]["sha256"][:16]))
	print("colour map (PoR -> abs):", rep["colour_map"])
	print("palette entries written:", sorted(int(a) for a in rep["palette_entries"]), rep["window"])
	print("stock pixels on changed entries: %d in %d pictures" % (h["stock_pixels_on_changed_entries"], h["stock_pictures_touched"]))
	return 0


if __name__ == "__main__":
	sys.exit(main())
