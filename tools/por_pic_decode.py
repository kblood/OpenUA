#!/usr/bin/env python3
"""Status: HYPOTHESIS DECODER (images). playable: false.

Pool of Radiance DAX picture blocks (PIC, CPIC, HEAD, BODY, SPRIT, ICON, TITLE and
any other DAX name in the install). Read only, stdlib only.

What it does
  * Reads each named DAX file from an explicit install folder (opened "rb", never
    written). Container and RLE come from tools/por_ecl.py parse_dax / rle_decode
    (docs/dax-format.md sections 1-2).
  * Tries every layout in LAYOUT_CANDIDATES on every block. Each candidate derives
    an expected byte size from the block's own header(s) and compares it exactly
    with the TOC raw size. Per file: EVERY, SOME or NONE blocks satisfy it.
  * Renders the blocks of ONE candidate per file (the renderable candidate with the
    most satisfying blocks, or --layout) with EGA_STANDARD_PALETTE into contact
    sheets (up to 48 images per sheet, 4 px gutter) and, on request, single-block
    PNGs. Items inside one block (frames, tiles) sit side by side.
  * Writes report.json (schema openua.por-pic-decode v1) and report.md into OUTDIR.
    OUTDIR must sit under a folder named data, must be outside the install, and may
    already hold only this tool's own outputs.

What it does NOT claim
  * A size match is NECESSARY, NOT SUFFICIENT. Nothing here checks that an image is
    correct. Visual confirmation is left to the orchestrator.
  * EGA_STANDARD_PALETTE is the standard IBM EGA default palette, not the game's
    own palette. The CPIC combat-palette swap (colours 0 and 8) noted in the GoldBox
    amiga-format-research notes is NOT applied.
  * Layout sources are cited per candidate in LAYOUT_CANDIDATES. Where a source
    describes a variant that is the same rule as another candidate, the duplicate is
    not listed separately (see the notes on the candidate table).

Usage
  python tools/por_pic_decode.py --install DIR --out OUTDIR --file PIC1.DAX \\
      [--file CPIC1.DAX ...] [--block ID ...] [--layout NAME]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import por_ecl as pe  # noqa: E402


SCHEMA = "openua.por-pic-decode"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS DECODER (images)"
TOOL = "tools/por_pic_decode.py"

# Standard IBM EGA default palette, indices 0-15 (docs/dax-format.md section 5, with the
# corrected brown at index 6). This is the public EGA default, NOT the game's palette.
EGA_STANDARD_PALETTE: Tuple[Tuple[int, int, int], ...] = (
	(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
	(170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
	(85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
	(255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
)

GUTTER = 4                 # px between contact-sheet cells
SHEET_MAX_IMAGES = 48      # images per contact sheet
SHEET_COLUMNS = 8          # grid columns (fewer when a sheet holds fewer images)
ITEM_GAP = 4               # px between items (frames / tiles) inside one block image
BACKGROUND = (48, 48, 48)  # gutter and empty area; not an EGA index

FRAME17_HEADER = 17        # height, width_div8, x, y (u16 each), item_count (u8), field_9 (8 bytes)
ANIM_FRAME_HEADER = 21     # delay u32, height u16, width_div8 u16, x u16, y u16, pad u8, field_9 8 bytes
WALLDEF_RECORD = 780       # 5 rows x 156 columns of tile ids (not graphics)
GATEWAY_PREFIX = 33        # Gateway VGA picture: 33-byte metadata prefix after the 17-byte header
GATEWAY_PLANES = 5

PNG_SIG = b"\x89PNG\r\n\x1a\n"
OWN_OUTPUT_RE = re.compile(
	r"^(report\.json|report\.md|[A-Za-z0-9_]+-contact(-[0-9]+)?\.png|[A-Za-z0-9_]+-[0-9]+\.png)$")
DAX_NAME_RE = re.compile(r"\.dax$", re.IGNORECASE)


class Refusal(Exception):
	"""A named refusal: bad input, bad request, or unsafe output location."""


class _Bad(Exception):
	"""Internal: a block does not fit a layout (reported, never fatal)."""


@dataclass(frozen=True)
class Frame:
	width: int
	height: int
	indices: bytes          # width*height palette indices 0-15, row-major


@dataclass(frozen=True)
class Check:
	ok: bool                # the size relation holds exactly
	expected: Optional[int] # size derived from the header(s); None when a header cannot be read
	actual: int             # TOC raw size
	note: str


@dataclass(frozen=True)
class Candidate:
	name: str
	source: str
	header: str
	size_rule: str
	render_rule: str
	check: Callable[[bytes], Check]
	decode: Optional[Callable[[bytes], List[Frame]]]
	size_group: str = ""    # candidates sharing a group share one size rule (e.g. anim-xor = anim-plain)

	@property
	def renderable(self) -> bool:
		return self.decode is not None

	@property
	def group(self) -> str:
		return self.size_group or self.name


# --------------------------------------------------------------------------
# Pixel helpers
# --------------------------------------------------------------------------


def _nibbles(pix: bytes, width: int, height: int) -> bytes:
	"""Chunky 4bpp, two pixels per byte, HIGH nibble = left pixel (docs/dax-format.md section 3)."""
	row_bytes = width // 2
	out = bytearray(width * height)
	for y in range(height):
		row = pix[y * row_bytes:(y + 1) * row_bytes]
		base = y * width
		for i, b in enumerate(row):
			out[base + 2 * i] = b >> 4
			out[base + 2 * i + 1] = b & 0x0F
	return bytes(out)


# --------------------------------------------------------------------------
# Layout 1 and 2: 17-byte frame header, one frame or a tile array
# --------------------------------------------------------------------------


def _parse_frame17(raw: bytes) -> dict:
	if len(raw) < FRAME17_HEADER:
		raise _Bad("block is %d bytes, shorter than the 17-byte header" % len(raw))
	height, wdiv8, x, y = struct.unpack_from("<HHHH", raw, 0)
	return {
		"height": height,
		"width_div8": wdiv8,
		"width": wdiv8 * 8,
		"x": x,
		"y": y,
		"item_count": raw[8],
		"field_9": list(raw[9:17]),
	}


def _frame17_check(raw: bytes, single: bool) -> Check:
	try:
		hdr = _parse_frame17(raw)
	except _Bad as exc:
		return Check(False, None, len(raw), str(exc))
	h, wd, n = hdr["height"], hdr["width_div8"], hdr["item_count"]
	if h == 0 or wd == 0:
		return Check(False, None, len(raw), "zero height or width_div8")
	if single and n != 1:
		return Check(False, None, len(raw), "item_count %d (a single frame needs 1)" % n)
	if not single and n < 2:
		return Check(False, None, len(raw), "item_count %d (a tile array needs at least 2)" % n)
	expected = FRAME17_HEADER + n * h * wd * 4
	return Check(expected == len(raw), expected, len(raw),
		"17 + item_count*height*width_div8*4 = 17 + %d*%d*%d*4 = %d" % (n, h, wd, expected))


def _decode_frame17(raw: bytes) -> List[Frame]:
	hdr = _parse_frame17(raw)
	h, wd, n = hdr["height"], hdr["width_div8"], hdr["item_count"]
	width = wd * 8
	item = h * wd * 4
	frames = []
	for i in range(n):
		start = FRAME17_HEADER + i * item
		frames.append(Frame(width, h, _nibbles(raw[start:start + item], width, h)))
	return frames


# --------------------------------------------------------------------------
# Layout 3 and 4: animated multi-frame picture (numFrames, then 21-byte frame records)
# --------------------------------------------------------------------------


def _anim_walk(raw: bytes) -> Tuple[int, List[dict]]:
	"""Walk the frame headers only. Returns (header-derived size, frame records)."""
	if len(raw) < 1:
		raise _Bad("empty block")
	n = raw[0]
	if n == 0:
		raise _Bad("numFrames is 0")
	off = 1
	derived = 1
	frames: List[dict] = []
	for f in range(n):
		if off + ANIM_FRAME_HEADER > len(raw):
			raise _Bad("frame %d header runs past the block (%d bytes)" % (f, len(raw)))
		delay, height, width8, x, y = struct.unpack_from("<IHHHH", raw, off)
		if height == 0 or width8 == 0:
			raise _Bad("frame %d has zero height or width_div8" % f)
		nbytes = height * width8 * 4
		frames.append({
			"delay": delay,
			"height": height,
			"width_div8": width8,
			"width": width8 * 8,
			"x": x,
			"y": y,
			"pad": raw[off + 12],
			"field_9": list(raw[off + 13:off + 21]),
			"start": off + ANIM_FRAME_HEADER,
			"nbytes": nbytes,
		})
		off += ANIM_FRAME_HEADER + nbytes
		derived += ANIM_FRAME_HEADER + nbytes
	return derived, frames


def _anim_check(raw: bytes) -> Check:
	try:
		derived, frames = _anim_walk(raw)
	except _Bad as exc:
		return Check(False, None, len(raw), str(exc))
	return Check(derived == len(raw), derived, len(raw),
		"1 + sum(21 + height*width_div8*4) over %d frame(s) = %d" % (len(frames), derived))


def _anim_pixels(raw: bytes) -> Tuple[List[dict], List[bytes]]:
	_, frames = _anim_walk(raw)
	pix = [raw[f["start"]:f["start"] + f["nbytes"]] for f in frames]
	return frames, pix


def _anim_plain_decode(raw: bytes) -> List[Frame]:
	frames, pix = _anim_pixels(raw)
	return [Frame(f["width"], f["height"], _nibbles(p, f["width"], f["height"]))
		for f, p in zip(frames, pix)]


def _anim_xor_check(raw: bytes) -> Check:
	base = _anim_check(raw)
	if not base.ok:
		return base
	_, pix = _anim_pixels(raw)
	if any(len(p) != len(pix[0]) for p in pix):
		return Check(False, base.expected, base.actual,
			"size relation holds, but XOR delta needs equal frame pixel sizes")
	return base


def _anim_xor_decode(raw: bytes) -> List[Frame]:
	frames, pix = _anim_pixels(raw)
	if any(len(p) != len(pix[0]) for p in pix):
		raise _Bad("XOR delta needs equal frame pixel sizes")
	base = pix[0]
	xored = [base] + [bytes(a ^ b for a, b in zip(p, base)) for p in pix[1:]]
	return [Frame(f["width"], f["height"], _nibbles(p, f["width"], f["height"]))
		for f, p in zip(frames, xored)]


# --------------------------------------------------------------------------
# Layout 5: WALLDEF index table (size only; not graphics)
# --------------------------------------------------------------------------


def _walldef_check(raw: bytes) -> Check:
	whole = WALLDEF_RECORD * (len(raw) // WALLDEF_RECORD)
	ok = len(raw) > 0 and whole == len(raw)
	return Check(ok, whole, len(raw),
		"whole number of 780-byte records (%d record(s))" % (len(raw) // WALLDEF_RECORD))


# --------------------------------------------------------------------------
# Layout 6: Gateway VGA picture (size only here: 32 colours, 5 planes)
# --------------------------------------------------------------------------


def _gateway_check(raw: bytes) -> Check:
	try:
		hdr = _parse_frame17(raw)
	except _Bad as exc:
		return Check(False, None, len(raw), str(exc))
	h, wd = hdr["height"], hdr["width_div8"]
	if h == 0 or wd == 0:
		return Check(False, None, len(raw), "zero height or width_div8")
	expected = FRAME17_HEADER + GATEWAY_PREFIX + h * GATEWAY_PLANES * wd
	return Check(expected == len(raw), expected, len(raw),
		"17 + 33 + height*5*width_div8 = %d" % expected)


# --------------------------------------------------------------------------
# Layout table
# --------------------------------------------------------------------------

_GB = "GoldBox docs"

LAYOUT_CANDIDATES: Tuple[Candidate, ...] = (
	Candidate(
		name="frame17-single",
		source=("docs/dax-format.md section 4a (17-byte standard frame, item_count == 1); "
			"GoldBox tools/dax_decode.py lines 26-39; "
			+ _GB + " docs/engine/research/dax-complex-subframe.md section D (same header)"),
		header="u16 height, u16 width_div8, u16 x, u16 y, u8 item_count, u8[8] field_9; pixels at byte 17",
		size_rule="17 + height*width_div8*4 == block length (item_count == 1)",
		render_rule="one frame, width = width_div8*8, chunky 4bpp, high nibble left",
		check=lambda raw: _frame17_check(raw, single=True),
		decode=_decode_frame17,
	),
	Candidate(
		name="frame17-tileset",
		source=(_GB + " docs/engine/research/dax-complex-subframe.md section D "
			"(DUNGCOM 17 + 25*288 = 7217 exact); docs/dax-format.md section 4b (8x8 tile arrays)"),
		header="same 17-byte header; item_count >= 2 identical items",
		size_rule="17 + item_count*height*width_div8*4 == block length (item_count >= 2)",
		render_rule="item_count frames of equal size, shown side by side",
		check=lambda raw: _frame17_check(raw, single=False),
		decode=_decode_frame17,
	),
	Candidate(
		name="anim-plain",
		source=(_GB + " docs/engine/research/dax-complex-subframe.md section B and B.4 "
			"(worked SPRIT1 block 1: 1 + 3*21 + 2240 + 1040 + 684 = 4028); "
			+ _GB + " tools/dax_complex_decode.py lines 18-26 and 51-95 (parse_anim_frames); "
			"docs/dax-format.md section 4c (PoR SPRIT1/PIC1 header words)"),
		header="u8 numFrames; per frame: u32 delay, u16 height, u16 width_div8, u16 x, u16 y, u8 pad, u8[8] field_9 (21 bytes), then height*width_div8*4 pixel bytes",
		size_rule="1 + sum(21 + height*width_div8*4) == block length",
		render_rule="each frame decoded independently, shown side by side",
		check=_anim_check,
		decode=_anim_plain_decode,
	),
	Candidate(
		name="anim-xor",
		source=(_GB + " docs/engine/research/dax-complex-subframe.md section B.1 "
			"(frames 1..n-1 XOR frame 0; PIC1 block 12); " + _GB + " tools/dax_complex_decode.py --xor"),
		header="same as anim-plain",
		size_rule="same as anim-plain; additionally needs equal frame pixel sizes to apply the XOR",
		render_rule="frame 0 as stored; frames 1..n-1 XORed byte-wise with frame 0's pixel bytes",
		check=_anim_xor_check,
		decode=_anim_xor_decode,
		size_group="anim-plain",
	),
	Candidate(
		name="walldef-780",
		source=(_GB + " docs/engine/research/dax-complex-subframe.md section C "
			"(WALLDEF 780-byte records, 5 x 156 tile ids; NOT graphics)"),
		header="none: block is a sequence of 780-byte records",
		size_rule="block length is a positive multiple of 780",
		render_rule="not rendered (tile-id table, not pixels)",
		check=_walldef_check,
		decode=None,
	),
	Candidate(
		name="gateway-vga-planar5",
		source=(_GB + " docs/dax-format.md section 4d (Gateway to the Savage Frontier VGA frames: "
			"17-byte header, 33-byte prefix, five 1-bit planes per row)"),
		header="17-byte standard header, then 33 metadata bytes, then planes",
		size_rule="17 + 33 + height*5*width_div8 == block length",
		render_rule="not rendered (32-colour, 5-plane; no 32-colour palette in this tool)",
		check=_gateway_check,
		decode=None,
	),
)

CANDIDATE_NAMES = tuple(c.name for c in LAYOUT_CANDIDATES)

# GoldBox docs/engine/research/dax-complex-subframe.md section B.1: multi-frame PIC* portraits
# are XOR-delta animations; SPRIT* frames are verbatim view sizes (no XOR). Used ONLY to break
# a tie between renderable layouts that both satisfy the same number of blocks.
FAMILY_LAYOUT_HINT = {"PIC": "anim-xor", "SPRIT": "anim-plain"}
_FAMILY_RE = re.compile(r"^(PIC|SPRIT)\d*$", re.IGNORECASE)


def family_of(stem: str) -> Optional[str]:
	m = _FAMILY_RE.match(stem)
	return m.group(1).upper() if m else None


def candidate_by_name(name: str) -> Candidate:
	for c in LAYOUT_CANDIDATES:
		if c.name == name:
			return c
	raise Refusal("unknown layout %r (known: %s)" % (name, ", ".join(CANDIDATE_NAMES)))


# --------------------------------------------------------------------------
# Images
# --------------------------------------------------------------------------

def _chunk(tag: bytes, data: bytes) -> bytes:
	body = tag + data
	return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def encode_png(width: int, height: int, rgb: bytes) -> bytes:
	"""8-bit RGB PNG, filter 0 on every row, zlib level 9. Stdlib only."""
	if len(rgb) != width * height * 3:
		raise ValueError("RGB buffer does not match %dx%d" % (width, height))
	row = width * 3
	raw = b"".join(b"\x00" + rgb[y * row:(y + 1) * row] for y in range(height))
	ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
	return PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def _paste(dst: bytearray, dst_w: int, src_w: int, src_h: int, src: bytes, ox: int, oy: int) -> None:
	row = src_w * 3
	for y in range(src_h):
		d = ((oy + y) * dst_w + ox) * 3
		dst[d:d + row] = src[y * row:(y + 1) * row]


def _rgb_of(indices: bytes) -> bytes:
	out = bytearray(len(indices) * 3)
	for i, v in enumerate(indices):
		out[3 * i:3 * i + 3] = bytes(EGA_STANDARD_PALETTE[v])
	return bytes(out)


def block_image(frames: Sequence[Frame]) -> Tuple[int, int, bytes]:
	"""All items of one block, side by side with ITEM_GAP px between them."""
	width = sum(f.width for f in frames) + ITEM_GAP * (len(frames) - 1)
	height = max(f.height for f in frames)
	canvas = bytearray(bytes(BACKGROUND) * (width * height))
	x = 0
	for f in frames:
		_paste(canvas, width, f.width, f.height, _rgb_of(f.indices), x, 0)
		x += f.width + ITEM_GAP
	return width, height, bytes(canvas)


def contact_sheet(images: Sequence[Tuple[int, int, bytes]]) -> Tuple[int, int, bytes]:
	"""Grid of images, top-left aligned in cells of the largest size, GUTTER px apart."""
	n = len(images)
	cols = min(SHEET_COLUMNS, n)
	rows = -(-n // cols)
	cw = max(w for w, _, _ in images)
	ch = max(h for _, h, _ in images)
	width = cols * cw + (cols - 1) * GUTTER
	height = rows * ch + (rows - 1) * GUTTER
	canvas = bytearray(bytes(BACKGROUND) * (width * height))
	for i, (w, h, rgb) in enumerate(images):
		cx = (i % cols) * (cw + GUTTER)
		cy = (i // cols) * (ch + GUTTER)
		_paste(canvas, width, w, h, rgb, cx, cy)
	return width, height, bytes(canvas)


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _header_numbers(raw: Optional[bytes]) -> dict:
	"""The first headers as numbers, under both the frame17 and the animated reading."""
	if raw is None:
		return {"frame17": None, "anim": None}
	try:
		f17 = _parse_frame17(raw)
	except _Bad:
		f17 = None
	try:
		derived, frames = _anim_walk(raw)
		anim = {
			"num_frames": raw[0],
			"header_derived_size": derived,
			"frames": [{"delay": f["delay"], "height": f["height"], "width_div8": f["width_div8"],
				"x": f["x"], "y": f["y"], "pad": f["pad"], "field_9": f["field_9"]} for f in frames],
		}
	except _Bad:
		anim = None
	return {"frame17": f17, "anim": anim}


def analyse_file(name: str, data: bytes, layout: Optional[str], block_requests: Sequence[int]) -> dict:
	"""Returns {'record': JSON-able dict, 'images': {filename: png bytes}}."""
	try:
		entries, base = pe.parse_dax(data)
	except pe.EclError as exc:
		raise Refusal("%s: not a DAX container: %s" % (name, exc))
	stem = Path(name).stem
	blocks: List[dict] = []
	raws: Dict[int, Optional[bytes]] = {}
	rle_errors = 0
	for e in entries:
		comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
		raw: Optional[bytes]
		try:
			raw = pe.rle_decode(comp, e.raw_size)
			rle = "ok"
		except pe.EclError as exc:
			raw = None
			rle = "error: %s" % exc
			rle_errors += 1
		raws[e.index] = raw
		checks: Dict[str, dict] = {}
		satisfies: List[str] = []
		if raw is not None:
			for c in LAYOUT_CANDIDATES:
				res = c.check(raw)
				checks[c.name] = {"ok": res.ok, "expected": res.expected, "actual": res.actual, "note": res.note}
				if res.ok:
					satisfies.append(c.name)
		else:
			for c in LAYOUT_CANDIDATES:
				checks[c.name] = {"ok": False, "expected": None, "actual": e.raw_size,
					"note": "RLE failed, no block bytes"}
		blocks.append({
			"index": e.index,
			"block_id": e.block_id,
			"raw_size": e.raw_size,
			"comp_size": e.comp_size,
			"rle": rle,
			"satisfies": satisfies,
			"checks": checks,
		})

	total = len(blocks)
	verdicts: Dict[str, dict] = {}
	for c in LAYOUT_CANDIDATES:
		sat = sum(1 for b in blocks if c.name in b["satisfies"])
		verdict = "EVERY" if total and sat == total else ("SOME" if sat else "NONE")
		verdicts[c.name] = {"blocks_satisfied": sat, "blocks_total": total, "verdict": verdict,
			"renderable": c.renderable}

	ambiguous = sum(1 for b in blocks
		if len({candidate_by_name(n).group for n in b["satisfies"]
			if candidate_by_name(n).renderable}) > 1)

	if layout is not None:
		chosen = candidate_by_name(layout)
		if not chosen.renderable:
			raise Refusal("layout %r is size-only and cannot be rendered" % layout)
		primary_reason = "--layout"
	else:
		renderable = [c for c in LAYOUT_CANDIDATES if c.renderable]
		best_n = max((verdicts[c.name]["blocks_satisfied"] for c in renderable), default=0)
		tied = [c for c in renderable if verdicts[c.name]["blocks_satisfied"] == best_n] if best_n else []
		hinted = FAMILY_LAYOUT_HINT.get(family_of(stem))
		if hinted and any(c.name == hinted for c in tied):
			chosen = candidate_by_name(hinted)
			primary_reason = "most satisfying blocks; tie broken by family hint (%s)" % hinted
		else:
			chosen = tied[0] if tied else None
			primary_reason = ("most satisfying blocks among renderable layouts" if tied
				else "no renderable layout satisfied any block")

	images: Dict[str, bytes] = {}
	rendered_ids: List[int] = []
	render_errors: List[dict] = []
	sheet_list: List[dict] = []
	rendered_images: List[Tuple[int, Tuple[int, int, bytes]]] = []
	if chosen is not None:
		for b in blocks:
			if chosen.name not in b["satisfies"]:
				continue
			try:
				frames = chosen.decode(raws[b["index"]])
				rendered_images.append((b["block_id"], block_image(frames)))
				rendered_ids.append(b["block_id"])
			except (_Bad, struct.error, ValueError) as exc:
				render_errors.append({"block_id": b["block_id"], "error": str(exc)})

	for k in range(0, len(rendered_images), SHEET_MAX_IMAGES):
		part = rendered_images[k:k + SHEET_MAX_IMAGES]
		fname = "%s-contact.png" % stem if k == 0 else "%s-contact-%d.png" % (stem, k // SHEET_MAX_IMAGES + 1)
		w, h, rgb = contact_sheet([img for _, img in part])
		images[fname] = encode_png(w, h, rgb)
		sheet_list.append({"file": fname, "blocks": [bid for bid, _ in part],
			"width": w, "height": h})

	singles: List[dict] = []
	for bid in sorted(set(block_requests)):
		match = next((b for b in blocks if b["block_id"] == bid), None)
		if match is None:
			singles.append({"block_id": bid, "status": "refused", "reason": "no block with this id"})
			continue
		if chosen is None or chosen.name not in match["satisfies"]:
			singles.append({"block_id": bid, "status": "refused",
				"reason": "block does not satisfy the rendering layout %s" % (chosen.name if chosen else "(none)")})
			continue
		img = next((im for rid, im in rendered_images if rid == bid), None)
		if img is None:
			singles.append({"block_id": bid, "status": "refused", "reason": "render failed"})
			continue
		fname = "%s-%d.png" % (stem, bid)
		images[fname] = encode_png(img[0], img[1], img[2])
		singles.append({"block_id": bid, "status": "written", "file": fname})

	first8 = []
	for e in entries[:8]:
		raw = raws[e.index]
		first8.append({"index": e.index, "block_id": e.block_id, "raw_size": e.raw_size,
			"headers": _header_numbers(raw)})

	record = {
		"file": name,
		"stem": stem,
		"sha256": _sha(data),
		"size_bytes": len(data),
		"toc_entries": total,
		"rle_errors": rle_errors,
		"verdicts": verdicts,
		"ambiguous_blocks": ambiguous,
		"rendering": {
			"layout": chosen.name if chosen else None,
			"reason": primary_reason,
			"blocks_rendered": len(rendered_ids),
			"rendered_block_ids": rendered_ids,
			"render_errors": render_errors,
			"sheets": sheet_list,
			"singles": singles,
		},
		"first8_headers": first8,
		"blocks": blocks,
	}
	return {"record": record, "images": images}


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------


def build_report(files: List[dict]) -> dict:
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"status": STATUS,
		"playable": False,
		"tool": TOOL,
		"claims": {
			"size_relation": "necessary, not sufficient",
			"image_correctness": "not claimed",
			"visual_confirmation": "left to the orchestrator",
		},
		"palette": {
			"name": "EGA_STANDARD_PALETTE",
			"standard": True,
			"note": "standard IBM EGA default palette (docs/dax-format.md section 5); not the game's own palette; CPIC combat swap not applied",
			"rgb": [list(c) for c in EGA_STANDARD_PALETTE],
		},
		"sheet": {"max_images": SHEET_MAX_IMAGES, "columns": SHEET_COLUMNS, "gutter_px": GUTTER},
		"candidates": [
			{"name": c.name, "source": c.source, "header": c.header, "size_rule": c.size_rule,
				"render_rule": c.render_rule, "renderable": c.renderable}
			for c in LAYOUT_CANDIDATES
		],
		"files_tried": [f["file"] for f in files],
		"files": files,
	}


def _cell(v) -> str:
	return "-" if v is None else str(v)


def render_markdown(rep: dict) -> str:
	lines: List[str] = []
	lines.append("# Pool of Radiance picture-block decoder (size relation)")
	lines.append("")
	lines.append("Status: **%s**, `playable: false`. Schema `%s` v%d." % (STATUS, SCHEMA, SCHEMA_VERSION))
	lines.append("")
	lines.append("A size match is **necessary, not sufficient**. Nothing here shows that any image is")
	lines.append("correct. Visual confirmation is left to the orchestrator. Palette: %s, the standard IBM"
		% rep["palette"]["name"])
	lines.append("EGA default, not the game's own palette. The CPIC combat-palette swap is not applied.")
	lines.append("")
	lines.append("Files tried: %s" % (", ".join(rep["files_tried"]) or "(none)"))
	lines.append("")
	lines.append("## Layout candidates")
	lines.append("")
	lines.append("| candidate | renderable | size rule | source |")
	lines.append("|---|---|---|---|")
	for c in rep["candidates"]:
		lines.append("| `%s` | %s | %s | %s |" % (c["name"], "yes" if c["renderable"] else "no",
			c["size_rule"], c["source"]))
	lines.append("")
	for f in rep["files"]:
		r = f["rendering"]
		lines.append("## %s" % f["file"])
		lines.append("")
		lines.append("- SHA-256 `%s`, %d bytes, %d TOC entries, RLE errors %d, blocks where renderable layouts with different size rules both hold %d"
			% (f["sha256"], f["size_bytes"], f["toc_entries"], f["rle_errors"], f["ambiguous_blocks"]))
		lines.append("- Rendering layout: `%s` (%s). Blocks rendered: %d"
			% (r["layout"] or "(none)", r["reason"], r["blocks_rendered"]))
		lines.append("")
		lines.append("| candidate | blocks satisfying the size relation | verdict |")
		lines.append("|---|---:|---|")
		for name in CANDIDATE_NAMES:
			v = f["verdicts"][name]
			lines.append("| `%s` | %d / %d | %s |" % (name, v["blocks_satisfied"], v["blocks_total"], v["verdict"]))
		lines.append("")
		if r["sheets"]:
			lines.append("Contact sheets: " + ", ".join("`%s` (%d images)" % (s["file"], len(s["blocks"]))
				for s in r["sheets"]))
			lines.append("")
		for s in r["singles"]:
			if s["status"] == "written":
				lines.append("- Single block %d: `%s`" % (s["block_id"], s["file"]))
			else:
				lines.append("- Single block %d refused: %s" % (s["block_id"], s["reason"]))
		if r["render_errors"]:
			lines.append("- Render errors: %d" % len(r["render_errors"]))
		lines.append("")
		lines.append("First 8 headers (numbers):")
		lines.append("")
		lines.append("| index | block_id | raw_size | frame17 h / wdiv8 / x / y / item_count | anim num_frames / frames (h, wdiv8) |")
		lines.append("|---:|---:|---:|---|---|")
		for h in f["first8_headers"]:
			f17 = h["headers"]["frame17"]
			an = h["headers"]["anim"]
			f17s = "-" if f17 is None else "%d / %d / %d / %d / %d" % (
				f17["height"], f17["width_div8"], f17["x"], f17["y"], f17["item_count"])
			ans = "-" if an is None else "%d / %s" % (an["num_frames"],
				", ".join("(%d, %d)" % (fr["height"], fr["width_div8"]) for fr in an["frames"]))
			lines.append("| %d | %d | %d | %s | %s |" % (h["index"], h["block_id"], h["raw_size"], f17s, ans))
		lines.append("")
	return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Paths and outputs
# --------------------------------------------------------------------------


def _within(child: Path, parent: Path) -> bool:
	return child == parent or parent in child.parents


def validate_out_dir(install: Path, out: Path) -> Path:
	out_abs = out.resolve()
	install_abs = install.resolve()
	if not any(p.name.lower() == "data" for p in out_abs.parents):
		raise Refusal("OUTDIR %s must have an ancestor folder named data" % out)
	if _within(out_abs, install_abs):
		raise Refusal("OUTDIR must not be inside the install folder")
	if out_abs.exists():
		if not out_abs.is_dir():
			raise Refusal("OUTDIR exists and is not a folder")
		for child in out_abs.iterdir():
			if not child.is_file() or not OWN_OUTPUT_RE.match(child.name):
				raise Refusal("OUTDIR holds %r, which this tool did not write; use an empty or new folder" % child.name)
	return out_abs


def resolve_source(install: Path, name: str) -> Path:
	if Path(name).name != name or not DAX_NAME_RE.search(name):
		raise Refusal("--file must be a bare DAX file name, got %r" % name)
	if not install.is_dir():
		raise Refusal("--install is not a folder: %s" % install)
	for child in install.iterdir():
		if child.name.upper() == name.upper():
			if not child.is_file():
				raise Refusal("%s is not a file" % child.name)
			return child
	raise Refusal("%s not found in the install folder" % name)


def write_outputs(rep: dict, images: Dict[str, bytes], out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	for fname, png in sorted(images.items()):
		(out / fname).write_bytes(png)
	(out / "report.json").write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	(out / "report.md").write_text(render_markdown(rep), encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def run(install: Path, out: Path, files: Sequence[str], blocks: Sequence[int], layout: Optional[str]) -> dict:
	if not files:
		raise Refusal("at least one --file is required")
	if layout is not None:
		candidate_by_name(layout)
	out_abs = validate_out_dir(install, out)
	names = sorted(set(files))
	results = []
	all_images: Dict[str, bytes] = {}
	for name in names:
		src = resolve_source(install, name)
		data = src.read_bytes()
		res = analyse_file(src.name, data, layout, blocks)
		results.append(res["record"])
		for fname in res["images"]:
			if fname in all_images:
				raise Refusal("output name clash: %s" % fname)
		all_images.update(res["images"])
	rep = build_report(results)
	write_outputs(rep, all_images, out_abs)
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Hypothesis DAX picture decoder: size relation per layout, EGA contact sheets. playable: false.")
	ap.add_argument("--install", required=True, help="read-only install folder holding the DAX files")
	ap.add_argument("--out", required=True, help="output folder (must sit under a folder named data)")
	ap.add_argument("--file", action="append", required=True, help="DAX file name in the install (repeatable)")
	ap.add_argument("--block", action="append", type=int, default=[],
		help="block id to render as a single PNG (repeatable; the sparse TOC block_id, not the index)")
	ap.add_argument("--layout", default=None, help="render this layout instead of the primary one")
	args = ap.parse_args(argv)
	try:
		rep = run(Path(args.install), Path(args.out), args.file, args.block, args.layout)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	for f in rep["files"]:
		r = f["rendering"]
		print("%s: layout=%s rendered=%d sheets=%d" % (f["file"], r["layout"] or "(none)",
			r["blocks_rendered"], len(r["sheets"])))
		for name in CANDIDATE_NAMES:
			v = f["verdicts"][name]
			print("  %-20s %3d / %3d  %s" % (name, v["blocks_satisfied"], v["blocks_total"], v["verdict"]))
	return 0


if __name__ == "__main__":
	sys.exit(main())
