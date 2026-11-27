#!/usr/bin/env python3
"""G-ART P3: contact sheets for every packed monster: PoR raw | the packed file keyed over EGA 8.

Status: OFFLINE, playable: false. Reads the packed CPIC1<id>.TLB files from disk (read back, not from
memory), decodes bank 0 (planar Mode-X, method 0x15) and renders each pixel with the RGB that the FILE's
own palette item gives its absolute entry. Key 255 is drawn as the EGA 8 battlefield grey (the PoR combat
screen, docs/gfx-cpic-convert.md). Entry 0 (PoR 8, the swap rule) is not in the palette item; it is drawn
as EGA 8 and counted separately (ASSUME).

Outputs: contact/<name>.png per monster, contact/contact-all.png (all monsters stacked), contact.json
(per monster: the mismatch count between the file palette and the EGA RGB of the PoR colour it stands for).

Labels: MEAS = decoded from the written files; ASSUME = EGA_STANDARD_PALETTE is the PoR palette.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4c_contact as a4c  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import art_convert as ac  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_p3_contact.py"
KEY = a4e.KEY
BATTLEFIELD = 8
SWAP_ENTRY = 0                      # PoR 8 (MEAS: the window_map rule)
SWAP_POR = 8


def _rgb_panel(width: int, height: int, rgbs: Sequence[Optional[Tuple[int, int, int]]]) -> bytes:
	"""RGB bytes at a4c.SCALE; None = the battlefield colour (EGA 8)."""
	bg = ppd.EGA_STANDARD_PALETTE[BATTLEFIELD]
	rows = []
	for y in range(height):
		line = bytearray()
		for x in range(width):
			v = rgbs[y * width + x]
			line += bytes(tuple(bg) if v is None else tuple(v)) * a4c.SCALE
		rows.append(bytes(line))
	out = bytearray()
	for r in rows:
		out += r * a4c.SCALE
	return bytes(out)


def file_rgbs(buf: bytes) -> Tuple[int, int, List[Optional[Tuple[int, int, int]]], List[int], int]:
	"""-> (height, width, per-pixel RGB (None = key), absolute entries, pixels that stand for PoR 8)."""
	items = a4e.read_glib(buf)
	if len(items) != 3:
		raise ValueError("expected 3 items, found %d" % len(items))
	h, w, payload = a4d.picture_pixels(items[0])
	pal = items[2]
	first, count = struct.unpack_from("<HH", pal, 2)
	entries = list(ac.deplanarize(payload, w, h))
	rgbs: List[Optional[Tuple[int, int, int]]] = []
	swap = 0
	for a in entries:
		if a == KEY:
			rgbs.append(None)
		elif a == SWAP_ENTRY:
			rgbs.append(tuple(ppd.EGA_STANDARD_PALETTE[SWAP_POR]))
			swap += 1
		else:
			if not (first <= a < first + count):
				raise ValueError("entry %d is not in the palette item %d..%d" % (a, first, first + count - 1))
			o = a4e.PAL_HDR + 3 * (a - first)
			rgbs.append(tuple(pal[o:o + 3]))
	return h, w, rgbs, entries, swap


def por_rgb_mismatches(por: Sequence[int], rgbs: Sequence[Optional[Tuple[int, int, int]]]) -> int:
	"""Non-key pixels whose file RGB is not the EGA RGB of the PoR colour they stand for (PoR 0 is the key)."""
	bad = 0
	for p, rgb in zip(por, rgbs):
		if p == 0:
			continue                 # PoR 0 is the key; it is drawn as the battlefield
		if rgb is None or tuple(rgb) != tuple(ppd.EGA_STANDARD_PALETTE[p]):
			bad += 1
	return bad


def contact_for(name: str, por_frame, buf: bytes) -> Tuple[int, int, bytes, dict]:
	"""PoR raw | the packed file keyed over EGA 8, for one monster read back from its written bytes."""
	h, w, rgbs, entries, swap = file_rgbs(buf)
	if (h, w) != (por_frame.height, por_frame.width):
		raise ValueError("%s: file is %dx%d, PoR is %dx%d" % (name, h, w, por_frame.height, por_frame.width))
	por = list(por_frame.indices)
	p1 = a4c.render_panel(w, h, por, None)
	p2 = _rgb_panel(w, h, rgbs)
	W, H, rgb = a4c.compose([(w, h, p1), (w, h, p2)])
	info = {"name": name, "size": [w, h], "pixels": w * h, "key_pixels": sum(1 for v in rgbs if v is None),
	        "pixels_on_swap_entry": swap, "file_rgb_mismatch_pixels": por_rgb_mismatches(por, rgbs)}
	return W, H, rgb, info


def stack(panels: List[Tuple[int, int, bytes]]) -> Tuple[int, int, bytes]:
	W = max(w for w, _h, _ in panels)
	H = sum(h for _w, h, _ in panels) + a4c.GAP * (len(panels) + 1)
	canvas = bytearray(bytes(a4c.BG) * (W * H))
	y0 = a4c.GAP
	for w, h, rgb in panels:
		x0 = (W - w) // 2
		for y in range(h):
			dst = ((y0 + y) * W + x0) * 3
			canvas[dst:dst + w * 3] = rgb[y * w * 3:(y + 1) * w * 3]
		y0 += h + a4c.GAP
	return W, H, bytes(canvas)


def write_sheets(out: Path, items: List[Tuple[str, int, int, bytes, dict]]) -> dict:
	"""items: (name, W, H, rgb, info) per monster. Writes contact/<name>.png and contact-all.png."""
	d = out / "contact"
	d.mkdir(parents=True, exist_ok=True)
	for name, W, H, rgb, _info in items:
		(d / (name + ".png")).write_bytes(ppd.encode_png(W, H, rgb))
	if items:
		W, H, rgb = stack([(W, H, rgb) for _n, W, H, rgb, _i in items])
		(d / "contact-all.png").write_bytes(ppd.encode_png(W, H, rgb))
	return {"sheets": [n + ".png" for n, *_ in items], "all": "contact-all.png" if items else None}
