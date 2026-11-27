#!/usr/bin/env python3
"""G-ART A2: recolour the sky and floor of one DOS backdrop picture (BACK.TLB) to PoR's colours.

WHERE THE CEILING AND FLOOR COME FROM (OBSERVED on screen + docs/dungeon-view-wall.md, boot.c):
the 3-D view's ceiling and floor are NOT wall pieces. They are the backdrop picture selected for the
zone (`load_backdrop`, `L6ea2` -> `back1<id>` from BACK.TLB / BACK.CTL, 88x88, palette 144..175).
In the DOS run at 14,4 the picture shown is backdrop id 8 (gold beams over grey brick), matched by eye
against the 19 stock backdrops (docs/gfx-a2-dos-check.md). Night variants (ids 32..37) do not apply
to id 8 (the night nudge only moves ids >= 32).

WHAT THIS DOES: copies BACK.TLB, and in one picture (default id 8) sets two palette entries (144 =
sky, 145 = floor) to given RGB values and paints the top `ceiling_rows` rows with entry 144 and the rows
from `floor_row` down with entry 145. Rows in between keep the stock pixels. Every other entry is
byte-identical (gfx_dos_tlb.build_master).

PoR COLOURS: measured from the PoR screen capture data/work/por-shots/turn1.png (14,4 S), not from a
table: ceiling (85,255,255), floor (170,85,0), walls (170,170,170), edge lines (0,170,170). The shape
rows are an assumption (HYPOTHESIS): they come from where the PoR cyan band and brown floor meet the
walls in that capture, scaled from the 180-px PoR pane to 88 backdrop rows.

Usage:
    python tools/gfx_dos_backdrop.py --base <DISK2/BACK.TLB> --out data/work/gfx-a2/BACK.TLB \
        --id 8 --sky-rgb 85,255,255 --floor-rgb 170,85,0 --ceiling-rows 17 --floor-row 71
"""
import argparse
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402

PIC_W = 88
PIC_H = 88
SKY_INDEX = 144
FLOOR_INDEX = 145


class Refusal(Exception):
	pass


def _parse_rgb(text):
	parts = [int(p) for p in text.split(",")]
	if len(parts) != 3 or any(not (0 <= p <= 255) for p in parts):
		raise Refusal("RGB must be three values 0..255: %r" % text)
	return tuple(parts)


def leaf_entries(leaf_glib):
	"""(offsets, entries) of a GLIB leaf (tag TILE): entry 0 palette, entry 1 picture."""
	count = struct.unpack_from(">H", leaf_glib, 8)[0]
	offs = list(struct.unpack_from(">%dI" % (count + 1), leaf_glib, 16))
	return [leaf_glib[offs[i]:offs[i + 1]] for i in range(count)]


def build_glib_leaf(entries):
	"""A GLIB leaf (magic GLIB, tag TILE, flags 0) holding `entries` (bytes each, even-padded)."""
	body = bytearray()
	offs = []
	base = 16 + 4 * (len(entries) + 1)
	for e in entries:
		offs.append(base + len(body))
		body += e
		if len(body) % 2:
			body += b"\x00"
	total = base + len(body)
	offs.append(total)
	head = b"GLIB" + struct.pack(">IHH", total, len(entries), 0) + b"TILE"
	return head + struct.pack(">%dI" % len(offs), *offs) + bytes(body)


def patch_palette(pal_entry, sky_rgb, floor_rgb):
	"""Set RGB of palette entries SKY_INDEX and FLOOR_INDEX. Returns new GLIB palette bytes."""
	first = struct.unpack_from(">H", pal_entry, 2)[0]
	ncol = struct.unpack_from(">H", pal_entry, 4)[0]
	out = bytearray(pal_entry)
	for index, rgb in ((SKY_INDEX, sky_rgb), (FLOOR_INDEX, floor_rgb)):
		if not (first <= index < first + ncol):
			raise Refusal("palette %d..%d does not hold index %d" % (first, first + ncol - 1, index))
		off = 8 + 3 * (index - first)
		out[off:off + 3] = bytes(rgb)
	return bytes(out)


def patch_picture(pic_entry, ceiling_rows, floor_row):
	"""Paint the top rows with SKY_INDEX and the rows from floor_row with FLOOR_INDEX."""
	rows, xh, yh, stride, flags = struct.unpack_from(">HhhBB", pic_entry, 0)
	if (rows, stride * 8) != (PIC_H, PIC_W):
		raise Refusal("picture is %dx%d, expected %dx%d" % (stride * 8, rows, PIC_W, PIC_H))
	if not (0 <= ceiling_rows <= floor_row <= PIC_H):
		raise Refusal("need 0 <= ceiling_rows <= floor_row <= %d" % PIC_H)
	px = bytearray(pic_entry[8:8 + rows * PIC_W])
	for y in range(rows):
		if y < ceiling_rows:
			px[y * PIC_W:(y + 1) * PIC_W] = bytes([SKY_INDEX]) * PIC_W
		elif y >= floor_row:
			px[y * PIC_W:(y + 1) * PIC_W] = bytes([FLOOR_INDEX]) * PIC_W
	return pic_entry[:8] + bytes(px)


def build_backdrop_master(base, pic_id, sky_rgb, floor_rgb, ceiling_rows, floor_row):
	"""Return the new HLIB master bytes with picture `pic_id` replaced."""
	ids, _sets, _ptrs = dt.read_master(base)
	pno = dict(ids).get(pic_id)
	if pno is None:
		raise Refusal("picture id %d not in the id table %s" % (pic_id, [i for i, _ in ids]))
	stock = dt.set_for_id(base, pic_id)                  # HLIB leaf (TILE)
	leaf = ac.convert(stock, to=ac.GLIB)                 # GLIB leaf: palette, picture
	pal, pic = leaf_entries(leaf)
	new_pal = patch_palette(pal, sky_rgb, floor_rgb)
	new_pic = patch_picture(pic, ceiling_rows, floor_row)
	new_leaf = build_glib_leaf([new_pal, new_pic])
	return dt.build_master(base, {pic_id: new_leaf})


def verify(base, out, pic_id, sky_rgb, floor_rgb, ceiling_rows, floor_row):
	"""Read back: other pictures byte-identical; the target's palette and rows as set. -> [problems]."""
	problems = []
	b_ids, b_sets, _ = dt.read_master(base)
	w_ids, w_sets, _ = dt.read_master(out)
	if b_ids != w_ids:
		problems.append("id table changed")
	pno = dict(b_ids)[pic_id]
	for k, (bs, ws) in enumerate(zip(b_sets, w_sets), start=1):
		if k != pno and bs != ws:
			problems.append("untouched picture at pointer %d changed" % k)
	leaf = ac.convert(w_sets[pno - 1], to=ac.GLIB)
	pal, pic = leaf_entries(leaf)
	first = struct.unpack_from(">H", pal, 2)[0]
	for index, rgb in ((SKY_INDEX, sky_rgb), (FLOOR_INDEX, floor_rgb)):
		off = 8 + 3 * (index - first)
		if tuple(pal[off:off + 3]) != tuple(rgb):
			problems.append("palette %d is %s, want %s" % (index, tuple(pal[off:off + 3]), rgb))
	rows, _xh, _yh, stride, _f = struct.unpack_from(">HhhBB", pic, 0)
	if (rows, stride * 8) != (PIC_H, PIC_W):
		problems.append("picture size %dx%d" % (stride * 8, rows))
	else:
		px = pic[8:]
		if any(v != SKY_INDEX for v in px[:ceiling_rows * PIC_W]):
			problems.append("ceiling rows not all sky index")
		if any(v != FLOOR_INDEX for v in px[floor_row * PIC_W:]):
			problems.append("floor rows not all floor index")
	return problems


def main(argv=None):
	ap = argparse.ArgumentParser(description="Recolour the sky/floor of one DOS backdrop picture (G-ART A2).")
	ap.add_argument("--base", required=True, type=Path)
	ap.add_argument("--out", required=True, type=Path)
	ap.add_argument("--id", type=int, default=8, help="backdrop picture id (default 8)")
	ap.add_argument("--sky-rgb", default="85,255,255")
	ap.add_argument("--floor-rgb", default="170,85,0")
	ap.add_argument("--ceiling-rows", type=int, default=17)
	ap.add_argument("--floor-row", type=int, default=71)
	args = ap.parse_args(argv)
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	if args.out.exists():
		print("refused: --out exists", file=sys.stderr)
		return 2
	try:
		sky = _parse_rgb(args.sky_rgb)
		floor = _parse_rgb(args.floor_rgb)
		base = args.base.read_bytes()
		out = build_backdrop_master(base, args.id, sky, floor, args.ceiling_rows, args.floor_row)
	except (Refusal, dt.Refusal) as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	args.out.parent.mkdir(parents=True, exist_ok=True)
	args.out.write_bytes(out)
	print("wrote %s (%d bytes; base %d)" % (args.out, len(out), len(base)))
	problems = verify(base, out, args.id, sky, floor, args.ceiling_rows, args.floor_row)
	for p in problems:
		print("VERIFY FAIL:", p, file=sys.stderr)
	if problems:
		return 1
	print("verify: ok (other pictures byte-identical; palette %d/%d and rows set)" % (SKY_INDEX, FLOOR_INDEX))
	return 0


if __name__ == "__main__":
	sys.exit(main())
