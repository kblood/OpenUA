"""Tests for tools/por_pic_decode.py (DAX picture size relation, EGA contact sheets).

Synthetic DAX files are built in tmp_path with a test-local RLE packer (the inverse of
the signed-byte RLE in docs/dax-format.md section 2). Nothing is written under an install
folder. The one real-install test runs only when the retail install exists.
"""
from __future__ import annotations

import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_pic_decode as ppd  # noqa: E402

REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")


# --------------------------------------------------------------------------
# Test-local packers
# --------------------------------------------------------------------------


def rle_pack(raw: bytes) -> bytes:
	"""Signed-byte RLE: literal runs up to 128 (control = n-1); repeats of 3..128 bytes."""
	out = bytearray()
	lits = bytearray()

	def flush():
		while lits:
			chunk = bytes(lits[:128])
			out.append(len(chunk) - 1)
			out.extend(chunk)
			del lits[:128]

	i = 0
	while i < len(raw):
		run = 1
		while i + run < len(raw) and raw[i + run] == raw[i] and run < 128:
			run += 1
		if run >= 3:
			flush()
			out += bytes([256 - run, raw[i]])
			i += run
		else:
			lits.append(raw[i])
			i += 1
	flush()
	return bytes(out)


def dax_file(blocks):
	"""blocks: list of (block_id, raw_bytes). Returns DAX container bytes."""
	toc = bytearray()
	data = bytearray()
	for bid, raw in blocks:
		comp = rle_pack(raw)
		toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
		data += comp
	return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def frame17(h, wdiv8, pixels_rows, item_count=1, x=0, y=0):
	"""17-byte header plus packed pixel rows (each row = list of palette indices, even width)."""
	hdr = struct.pack("<HHHH", h, wdiv8, x, y) + bytes([item_count]) + bytes(range(8))
	body = bytearray()
	for item in pixels_rows:
		for row in item:
			for i in range(0, len(row), 2):
				body.append((row[i] << 4) | row[i + 1])
	return hdr + bytes(body)


def anim_frame(h, wdiv8, rows, delay=0):
	hdr = struct.pack("<IHHHH", delay, h, wdiv8, 0, 0) + bytes([0]) + bytes(range(8))
	body = bytearray()
	for row in rows:
		for i in range(0, len(row), 2):
			body.append((row[i] << 4) | row[i + 1])
	return hdr + bytes(body)


def anim_block(frames):
	return bytes([len(frames)]) + b"".join(frames)


def ega_grid(w, h, seed):
	return [[(x * 3 + y * 5 + seed) % 16 for x in range(w)] for y in range(h)]


def parse_png(png: bytes):
	assert png[:8] == b"\x89PNG\r\n\x1a\n"
	pos = 8
	chunks = {}
	idat = b""
	while pos < len(png):
		n = struct.unpack(">I", png[pos:pos + 4])[0]
		tag = png[pos + 4:pos + 8]
		body = png[pos + 8:pos + 8 + n]
		crc = struct.unpack(">I", png[pos + 8 + n:pos + 12 + n])[0]
		assert crc == zlib.crc32(tag + body) & 0xFFFFFFFF
		if tag == b"IDAT":
			idat += body
		else:
			chunks[tag] = body
		pos += 12 + n
	w, h, depth, ctype, _, _, _ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
	raw = zlib.decompress(idat)
	rows = []
	stride = w * 3
	for y in range(h):
		assert raw[y * (stride + 1)] == 0          # filter 0 everywhere
		rows.append(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
	return w, h, depth, ctype, raw, rows


def pixel(rows, x, y):
	return tuple(rows[y][3 * x:3 * x + 3])


def make_install(tmp_path: Path, files: dict) -> Path:
	inst = tmp_path / "install"
	inst.mkdir()
	for name, blob in files.items():
		(inst / name).write_bytes(blob)
	return inst


def out_dir(tmp_path: Path) -> Path:
	return tmp_path / "data" / "por-pics"


# --------------------------------------------------------------------------
# Pixel decoding
# --------------------------------------------------------------------------


def test_nibble_order_high_nibble_is_left_pixel():
	pix = bytes([0x1F, 0xA0])
	assert ppd._nibbles(pix, 4, 1) == bytes([1, 15, 10, 0])


def test_frame17_roundtrip_exact_pixels():
	grid = ega_grid(8, 3, seed=2)
	raw = frame17(3, 1, [[grid[0], grid[1], grid[2]]])
	frames = ppd.LAYOUT_CANDIDATES[0].decode(raw)
	assert len(frames) == 1
	f = frames[0]
	assert (f.width, f.height) == (8, 3)
	assert list(f.indices) == [v for row in grid for v in row]


def test_frame17_pixels_start_at_byte_17():
	grid = [[1, 2, 3, 4, 5, 6, 7, 8], [9, 10, 11, 12, 13, 14, 15, 0]]
	raw = frame17(2, 1, [grid])
	assert raw[17] == 0x12 and raw[18] == 0x34   # first pixel pair starts at byte 17
	assert len(raw) == 17 + 2 * 1 * 4
	assert list(ppd._decode_frame17(raw)[0].indices) == [v for row in grid for v in row]


def test_anim_plain_roundtrip_two_frames_different_sizes():
	g0 = ega_grid(8, 2, seed=1)
	g1 = ega_grid(16, 3, seed=7)
	raw = anim_block([anim_frame(2, 1, g0), anim_frame(3, 2, g1)])
	frames = ppd._anim_plain_decode(raw)
	assert [(f.width, f.height) for f in frames] == [(8, 2), (16, 3)]
	assert list(frames[0].indices) == [v for row in g0 for v in row]
	assert list(frames[1].indices) == [v for row in g1 for v in row]


def test_anim_xor_recovers_later_frames():
	g0 = ega_grid(8, 2, seed=3)
	g1 = ega_grid(8, 2, seed=9)
	p0 = bytes((r[i] << 4 | r[i + 1]) for r in g0 for i in range(0, 8, 2))
	p1 = bytes((r[i] << 4 | r[i + 1]) for r in g1 for i in range(0, 8, 2))
	stored1 = bytes(a ^ b for a, b in zip(p1, p0))
	# frame 1 is stored with its pixel bytes XORed against frame 0
	hdr1 = struct.pack("<IHHHH", 0, 2, 1, 0, 0) + bytes([0]) + bytes(range(8))
	raw = bytes([2]) + anim_frame(2, 1, g0) + hdr1 + stored1
	frames = ppd._anim_xor_decode(raw)
	assert list(frames[0].indices) == [v for row in g0 for v in row]
	assert list(frames[1].indices) == [v for row in g1 for v in row]


def test_tileset_roundtrip_three_items():
	tiles = [ega_grid(8, 8, seed=s) for s in (1, 4, 9)]
	raw = frame17(8, 1, tiles, item_count=3)
	frames = ppd._decode_frame17(raw)
	assert len(frames) == 3
	for f, t in zip(frames, tiles):
		assert list(f.indices) == [v for row in t for v in row]


# --------------------------------------------------------------------------
# Size relation
# --------------------------------------------------------------------------


def test_size_relation_passes_for_exact_frame17():
	raw = frame17(2, 1, [[[0] * 8, [0] * 8]])
	c = ppd._frame17_check(raw, single=True)
	assert c.ok and c.expected == len(raw)


def test_size_relation_fails_for_one_extra_byte():
	raw = frame17(2, 1, [[[0] * 8, [0] * 8]]) + b"\x00"
	c = ppd._frame17_check(raw, single=True)
	assert not c.ok and c.expected == len(raw) - 1


def test_single_check_refuses_item_count_two():
	raw = frame17(2, 1, [[[0] * 8, [0] * 8], [[0] * 8, [0] * 8]], item_count=2)
	c = ppd._frame17_check(raw, single=True)
	assert not c.ok and "item_count 2" in c.note


def test_anim_size_relation_passes_and_fails():
	raw = anim_block([anim_frame(2, 1, ega_grid(8, 2, 0))])
	assert ppd._anim_check(raw).ok
	assert not ppd._anim_check(raw + b"\x00").ok


def test_anim_header_past_block_is_reported_not_raised():
	c = ppd._anim_check(bytes([2]) + b"\x00" * 5)
	assert not c.ok and c.expected is None
	assert "runs past" in c.note


def test_walldef_size_rule():
	assert ppd._walldef_check(b"\x00" * 780).ok
	assert ppd._walldef_check(b"\x00" * 1560).ok
	assert not ppd._walldef_check(b"\x00" * 779).ok
	assert not ppd.candidate_by_name("walldef-780").renderable


def test_gateway_size_rule():
	raw = struct.pack("<HHHH", 2, 1, 0, 0) + bytes([1]) + bytes(8) + bytes(33) + bytes(2 * 5 * 1)
	assert ppd._gateway_check(raw).ok
	assert not ppd.candidate_by_name("gateway-vga-planar5").renderable


def test_zero_height_frame_fails_cleanly():
	raw = struct.pack("<HHHH", 0, 1, 0, 0) + bytes([1]) + bytes(8) + bytes(16)
	assert not ppd._frame17_check(raw, single=True).ok


def test_candidate_table_names_and_sources():
	names = [c.name for c in ppd.LAYOUT_CANDIDATES]
	assert names == ["frame17-single", "frame17-tileset", "anim-plain", "anim-xor",
		"walldef-780", "gateway-vga-planar5"]
	for c in ppd.LAYOUT_CANDIDATES:
		assert c.source and c.size_rule


# --------------------------------------------------------------------------
# Palette and PNG
# --------------------------------------------------------------------------


def test_palette_is_standard_ega_sixteen():
	pal = ppd.EGA_STANDARD_PALETTE
	assert len(pal) == 16
	assert pal[0] == (0, 0, 0) and pal[6] == (170, 85, 0) and pal[15] == (255, 255, 255)


def test_encode_png_valid_signature_dimensions_and_length():
	w, h = 5, 3
	rgb = bytes((i * 7) % 256 for i in range(w * h * 3))
	png = ppd.encode_png(w, h, rgb)
	pw, ph, depth, ctype, raw, rows = parse_png(png)
	assert (pw, ph, depth, ctype) == (5, 3, 8, 2)
	assert len(raw) == h * (1 + 3 * w)
	assert b"".join(rows) == rgb


def test_encode_png_rejects_bad_buffer():
	with pytest.raises(ValueError):
		ppd.encode_png(2, 2, b"\x00" * 5)


def test_contact_sheet_gutter_and_cell_pixels():
	a = (2, 2, bytes([255, 0, 0]) * 4)          # red 2x2
	b = (3, 1, bytes([0, 255, 0]) * 3)          # green 3x1
	w, h, rgb = ppd.contact_sheet([a, b])
	# two cells: cell width = max(2,3) = 3, gutter 4 -> width 3+4+3 = 10; height = max(2,1) = 2
	assert (w, h) == (3 + ppd.GUTTER + 3, 2)
	png = ppd.encode_png(w, h, rgb)
	pw, ph, _, _, raw, rows = parse_png(png)
	assert (pw, ph) == (w, h)
	assert pixel(rows, 0, 0) == (255, 0, 0)
	assert pixel(rows, 2, 0) == ppd.BACKGROUND       # padding inside the first cell
	assert pixel(rows, 3, 0) == ppd.BACKGROUND       # gutter
	assert pixel(rows, 7, 0) == (0, 255, 0)          # second cell


def test_block_image_places_items_side_by_side_with_gap():
	f1 = ppd.Frame(2, 1, bytes([15, 15]))
	f2 = ppd.Frame(2, 1, bytes([0, 0]))
	w, h, rgb = ppd.block_image([f1, f2])
	assert (w, h) == (2 + ppd.ITEM_GAP + 2, 1)
	assert pixel(_rows(w, h, rgb), 0, 0) == (255, 255, 255)
	assert pixel(_rows(w, h, rgb), 2 + ppd.ITEM_GAP, 0) == (0, 0, 0)


def _rows(w, h, rgb):
	return [rgb[y * w * 3:(y + 1) * w * 3] for y in range(h)]


# --------------------------------------------------------------------------
# End-to-end on synthetic files
# --------------------------------------------------------------------------


def test_planted_frame17_file_renders_exact_pixels(tmp_path):
	grid = ega_grid(16, 4, seed=5)
	raw = frame17(4, 2, [[grid[0], grid[1], grid[2], grid[3]]])
	blob = dax_file([(7, raw)])
	inst = make_install(tmp_path, {"TEST1.DAX": blob})
	out = out_dir(tmp_path)
	rep = ppd.run(inst, out, ["TEST1.DAX"], [7], None)
	rec = rep["files"][0]
	assert rec["rendering"]["layout"] == "frame17-single"
	assert rec["verdicts"]["frame17-single"]["verdict"] == "EVERY"
	png = (out / "TEST1-7.png").read_bytes()
	pw, ph, _, _, _, rows = parse_png(png)
	assert (pw, ph) == (16, 4)
	for y in range(4):
		for x in range(16):
			r, g, b = ppd.EGA_STANDARD_PALETTE[grid[y][x]]
			assert pixel(rows, x, y) == (r, g, b)


def test_planted_anim_file_is_rendered_under_anim_plain(tmp_path):
	g0 = ega_grid(8, 2, seed=1)
	raw = anim_block([anim_frame(2, 1, g0)])
	inst = make_install(tmp_path, {"SPRIT9.DAX": dax_file([(3, raw)])})
	rep = ppd.run(inst, out_dir(tmp_path), ["SPRIT9.DAX"], [], None)
	rec = rep["files"][0]
	assert rec["rendering"]["layout"] == "anim-plain"
	assert rec["verdicts"]["anim-plain"]["verdict"] == "EVERY"
	assert rec["verdicts"]["frame17-single"]["verdict"] == "NONE"


def test_wrong_size_block_is_reported_not_crashed(tmp_path):
	good = frame17(2, 1, [[[1] * 8, [2] * 8]])
	bad = good + b"\x00\x00"
	inst = make_install(tmp_path, {"HEAD9.DAX": dax_file([(1, good), (2, bad)])})
	rep = ppd.run(inst, out_dir(tmp_path), ["HEAD9.DAX"], [], None)
	rec = rep["files"][0]
	assert rec["verdicts"]["frame17-single"]["verdict"] == "SOME"
	assert rec["verdicts"]["frame17-single"]["blocks_satisfied"] == 1
	bad_rec = next(b for b in rec["blocks"] if b["block_id"] == 2)
	assert bad_rec["satisfies"] == []
	assert rec["rendering"]["blocks_rendered"] == 1


def test_verdict_every_some_none(tmp_path):
	a = frame17(2, 1, [[[0] * 8, [0] * 8]])
	inst = make_install(tmp_path, {"HEAD8.DAX": dax_file([(1, a), (2, a)]),
		"HEAD7.DAX": dax_file([(1, a), (2, a + b"\x00")]),
		"HEAD6.DAX": dax_file([(1, a + b"\x00")])})
	rep = ppd.run(inst, out_dir(tmp_path), ["HEAD8.DAX", "HEAD7.DAX", "HEAD6.DAX"], [], None)
	verdicts = {f["file"]: f["verdicts"]["frame17-single"]["verdict"] for f in rep["files"]}
	assert verdicts == {"HEAD6.DAX": "NONE", "HEAD7.DAX": "SOME", "HEAD8.DAX": "EVERY"}


def test_rle_error_block_is_reported(tmp_path):
	good = frame17(2, 1, [[[0] * 8, [0] * 8]])
	blob = bytearray(dax_file([(1, good)]))
	# corrupt raw_size in the TOC so the RLE output disagrees with the declared size
	struct.pack_into("<H", blob, 2 + 5, len(good) + 4)
	inst = make_install(tmp_path, {"HEAD5.DAX": bytes(blob)})
	rep = ppd.run(inst, out_dir(tmp_path), ["HEAD5.DAX"], [], None)
	rec = rep["files"][0]
	assert rec["rle_errors"] == 1
	assert rec["blocks"][0]["rle"].startswith("error")
	assert rec["rendering"]["blocks_rendered"] == 0


def test_layout_flag_overrides_primary(tmp_path):
	g0 = ega_grid(8, 2, seed=1)
	raw = anim_block([anim_frame(2, 1, g0)])
	inst = make_install(tmp_path, {"PIC7.DAX": dax_file([(1, raw)])})
	rep = ppd.run(inst, out_dir(tmp_path), ["PIC7.DAX"], [], "anim-plain")
	assert rep["files"][0]["rendering"]["layout"] == "anim-plain"
	assert rep["files"][0]["rendering"]["reason"] == "--layout"


def test_unknown_layout_refused(tmp_path):
	inst = make_install(tmp_path, {"HEAD4.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	with pytest.raises(ppd.Refusal):
		ppd.run(inst, out_dir(tmp_path), ["HEAD4.DAX"], [], "no-such-layout")


def test_size_only_layout_cannot_be_rendered(tmp_path):
	inst = make_install(tmp_path, {"HEAD3.DAX": dax_file([(1, b"\x00" * 780)])})
	with pytest.raises(ppd.Refusal):
		ppd.run(inst, out_dir(tmp_path), ["HEAD3.DAX"], [], "walldef-780")


def test_contact_sheet_is_valid_png_with_expected_length(tmp_path):
	blocks = [(i + 1, frame17(4, 1, [ega_grid(8, 4, seed=i)])) for i in range(5)]
	inst = make_install(tmp_path, {"ICON8.DAX": dax_file(blocks)})
	rep = ppd.run(inst, out_dir(tmp_path), ["ICON8.DAX"], [], None)
	sheet = out_dir(tmp_path) / "ICON8-contact.png"
	pw, ph, depth, ctype, raw, rows = parse_png(sheet.read_bytes())
	assert (depth, ctype) == (8, 2)
	assert len(raw) == ph * (1 + 3 * pw)
	s = rep["files"][0]["rendering"]["sheets"][0]
	assert (s["width"], s["height"]) == (pw, ph)
	assert s["blocks"] == [1, 2, 3, 4, 5]


def test_contact_sheet_splits_at_48_images(tmp_path):
	blocks = [(i + 1, frame17(2, 1, [[[i % 16] * 8, [i % 16] * 8]])) for i in range(50)]
	inst = make_install(tmp_path, {"TEST2.DAX": dax_file(blocks)})
	rep = ppd.run(inst, out_dir(tmp_path), ["TEST2.DAX"], [], None)
	sheets = rep["files"][0]["rendering"]["sheets"]
	assert [len(s["blocks"]) for s in sheets] == [48, 2]
	assert sheets[0]["file"] == "TEST2-contact.png"
	assert sheets[1]["file"] == "TEST2-contact-2.png"
	assert (out_dir(tmp_path) / "TEST2-contact-2.png").exists()


def test_single_block_for_missing_or_unrenderable_id_is_non_fatal(tmp_path):
	inst = make_install(tmp_path, {"TEST4.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	rep = ppd.run(inst, out_dir(tmp_path), ["TEST4.DAX"], [1, 99], None)
	singles = {s["block_id"]: s for s in rep["files"][0]["rendering"]["singles"]}
	assert singles[1]["status"] == "written"
	assert singles[99]["status"] == "refused"


def test_first8_headers_report_numbers(tmp_path):
	raw = frame17(3, 2, [ega_grid(16, 3, 0)], x=5, y=6)
	inst = make_install(tmp_path, {"BODY9.DAX": dax_file([(1, raw)])})
	rep = ppd.run(inst, out_dir(tmp_path), ["BODY9.DAX"], [], None)
	h = rep["files"][0]["first8_headers"][0]["headers"]["frame17"]
	assert (h["height"], h["width_div8"], h["x"], h["y"], h["item_count"]) == (3, 2, 5, 6, 1)


# --------------------------------------------------------------------------
# Report and determinism
# --------------------------------------------------------------------------


def test_report_schema_and_claims(tmp_path):
	inst = make_install(tmp_path, {"TITLE9.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	out = out_dir(tmp_path)
	assert ppd.main(["--install", str(inst), "--out", str(out), "--file", "TITLE9.DAX"]) == 0
	rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
	assert rep["schema"] == "openua.por-pic-decode" and rep["schema_version"] == 1
	assert rep["status"] == "HYPOTHESIS DECODER (images)" and rep["playable"] is False
	assert rep["claims"]["size_relation"] == "necessary, not sufficient"
	assert rep["palette"]["name"] == "EGA_STANDARD_PALETTE" and rep["palette"]["standard"] is True
	md = (out / "report.md").read_text(encoding="utf-8")
	assert "necessary, not sufficient" in md
	assert "Visual confirmation is left to the orchestrator" in md


def test_output_is_deterministic(tmp_path):
	blob = dax_file([(1, frame17(4, 1, [ega_grid(8, 4, 2)])), (2, frame17(4, 1, [ega_grid(8, 4, 6)]))])
	inst = make_install(tmp_path, {"ICON7.DAX": blob})
	a = tmp_path / "data" / "a"
	b = tmp_path / "data" / "b"
	ppd.run(inst, a, ["ICON7.DAX"], [1], None)
	ppd.run(inst, b, ["ICON7.DAX"], [1], None)
	for name in ("report.json", "report.md", "ICON7-contact.png", "ICON7-1.png"):
		assert (a / name).read_bytes() == (b / name).read_bytes()


def test_rerun_overwrites_own_outputs(tmp_path):
	inst = make_install(tmp_path, {"ICON6.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	out = out_dir(tmp_path)
	ppd.run(inst, out, ["ICON6.DAX"], [], None)
	ppd.run(inst, out, ["ICON6.DAX"], [], None)
	assert (out / "report.json").exists()


def test_install_is_never_written(tmp_path):
	inst = make_install(tmp_path, {"ICON5.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inst.iterdir()}
	mtimes = {p.name: p.stat().st_mtime_ns for p in inst.iterdir()}
	ppd.run(inst, out_dir(tmp_path), ["ICON5.DAX"], [1], None)
	after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inst.iterdir()}
	assert before == after
	assert mtimes == {p.name: p.stat().st_mtime_ns for p in inst.iterdir()}
	assert sorted(p.name for p in inst.iterdir()) == ["ICON5.DAX"]


# --------------------------------------------------------------------------
# Refusals
# --------------------------------------------------------------------------


def test_refuses_out_without_data_ancestor(tmp_path):
	inst = make_install(tmp_path, {"ICON4.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	with pytest.raises(ppd.Refusal, match="data"):
		ppd.run(inst, tmp_path / "out", ["ICON4.DAX"], [], None)


def test_refuses_out_inside_install(tmp_path):
	inst = make_install(tmp_path, {"ICON3.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	with pytest.raises(ppd.Refusal):
		ppd.run(inst, inst / "data" / "x", ["ICON3.DAX"], [], None)


def test_refuses_foreign_files_in_out(tmp_path):
	inst = make_install(tmp_path, {"ICON2.DAX": dax_file([(1, frame17(2, 1, [[[0] * 8, [0] * 8]]))])})
	out = out_dir(tmp_path)
	out.mkdir(parents=True)
	(out / "notes.txt").write_text("mine", encoding="utf-8")
	with pytest.raises(ppd.Refusal, match="notes.txt"):
		ppd.run(inst, out, ["ICON2.DAX"], [], None)


def test_refuses_non_dax_file_name(tmp_path):
	inst = make_install(tmp_path, {"ICON1.TXT": b"hello"})
	with pytest.raises(ppd.Refusal):
		ppd.run(inst, out_dir(tmp_path), ["ICON1.TXT"], [], None)


def test_refuses_path_traversal_name(tmp_path):
	inst = make_install(tmp_path, {})
	with pytest.raises(ppd.Refusal):
		ppd.run(inst, out_dir(tmp_path), ["../x.DAX"], [], None)


def test_refuses_non_container_dax(tmp_path):
	inst = make_install(tmp_path, {"JUNK.DAX": b"\x05\x00garbage"})
	with pytest.raises(ppd.Refusal):
		ppd.run(inst, out_dir(tmp_path), ["JUNK.DAX"], [], None)


def test_main_returns_2_on_refusal(tmp_path, capsys):
	inst = make_install(tmp_path, {})
	rc = ppd.main(["--install", str(inst), "--out", str(tmp_path / "bad"), "--file", "X.DAX"])
	assert rc == 2
	assert "refused" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Real install (skipped when absent)
# --------------------------------------------------------------------------


@pytest.mark.skipif(not REAL_INSTALL.is_dir(), reason="retail Pool of Radiance install not present")
def test_real_install_report_structure(tmp_path):
	out = out_dir(tmp_path)
	rep = ppd.run(REAL_INSTALL, out, ["PIC1.DAX"], [1], None)
	assert rep["schema"] == "openua.por-pic-decode"
	rec = rep["files"][0]
	assert rec["file"] == "PIC1.DAX"
	assert set(rec["verdicts"]) == set(ppd.CANDIDATE_NAMES)
	assert rec["toc_entries"] == len(rec["blocks"])
	assert len(rec["first8_headers"]) == min(8, rec["toc_entries"])
	assert rec["rendering"]["blocks_rendered"] == rec["verdicts"][rec["rendering"]["layout"]]["blocks_satisfied"]
	assert (out / "report.json").exists() and (out / "report.md").exists()
