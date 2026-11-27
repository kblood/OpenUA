#!/usr/bin/env python3
"""G-ART A2: write a DOS HLIB wall master (8X8DB.TLB / 8X8DC.TLB) with some wall sets replaced.

A DOS wall master is an HLIB "master" (tag HLIB, magic 1): a pointer list, a set-id table at
ptr[0] (WORD count, then WORD id + WORD pointer-# per set, pointer-# 1-based), and one leaf
HLIB/TILE sub-container per set at ptr[1..]. Each set is self-contained (its own pointers).
This tool splices a replacement set in place of the set with a given id and leaves every other
entry byte-identical. The replacement is a GLIB set (the A1 per-id form) converted to HLIB by
`tools/art_convert.py` (a DOS->GLIB->DOS round trip of the stock DC file is byte-identical).

Usage:
    python tools/gfx_dos_tlb.py --base <DISK2/8X8DC.TLB> --set 14=<8x8d1014.ctl> \
        --set 15=<8x8d1015.ctl> --set 16=<8x8d1016.ctl> --out data/work/gfx-a2/8X8DC.TLB

`--out` must be inside a folder named data and must not already exist (or be empty). The base file
is read only. `--verify` (default on) reads the written file back: every id and every untouched
entry must match the base, and each replaced set must decode (wall_extract.piece) to the same 48
items as its GLIB source.

Labels: container layout is read from tools/art_convert.py's header and from docs/hlib-format.md
section 1; the drawing method 21 of the stock pieces is measured (see docs/gfx-a2-dos-check.md).
"""
import argparse
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402
import wall_extract as we  # noqa: E402

HDR_LEN = 16
NPIECE = 48          # item-0 palette + 47 pieces (CW_NPIECE 48, boot.c:12415)


class Refusal(Exception):
	pass


def pointers(buf):
	"""The master's pointer list (count = stored WORD + 1, the last one is EOF)."""
	if buf[:4] != b"HLIB" or buf[12:16] != b"HLIB":
		raise Refusal("not an HLIB master (need magic HLIB and tag HLIB at 12)")
	if buf[11] != 1:
		raise Refusal("master magic must be 1 (id table present); got %d" % buf[11])
	n = struct.unpack_from("<H", buf, 8)[0] + 1
	ptrs = list(struct.unpack_from("<%dI" % n, buf, HDR_LEN))
	if ptrs[-1] != len(buf):
		raise Refusal("EOF pointer %d != file size %d" % (ptrs[-1], len(buf)))
	return ptrs


def read_master(buf):
	"""-> (id_table [(set_id, pointer_no)], sets [bytes], ptrs). sets[k] is the k-th pointer entry."""
	ptrs = pointers(buf)
	idt = buf[ptrs[0]:ptrs[1]]
	count = struct.unpack_from("<H", idt, 0)[0]
	ids = [struct.unpack_from("<HH", idt, 2 + 4 * i) for i in range(count)]
	sets = [buf[ptrs[i]:ptrs[i + 1]] for i in range(1, len(ptrs) - 1)]
	return ids, sets, ptrs


def _as_hlib_set(data, label):
	"""Accept a GLIB or HLIB set container and return HLIB bytes (tag TILE, 48 items)."""
	if data[:4] == b"GLIB":
		data = ac.convert(data, to=ac.HLIB)
	if data[:4] != b"HLIB":
		raise Refusal("%s: not an HLIB/GLIB set" % label)
	if data[12:16] != b"TILE":
		raise Refusal("%s: set tag must be TILE, got %r" % (label, data[12:16]))
	if len(data) % 2:
		data = data + b"\x00"
	return data


def build_master(base, replacements):
	"""Return the new master bytes.

	replacements: {set_id: set_bytes (GLIB or HLIB TILE)}. Every key must be a set id in the base
	id table. Entries not replaced are copied byte for byte; the id table is copied as is.
	"""
	ids, sets, ptrs = read_master(base)
	ptr_no_of = {sid: pno for sid, pno in ids}
	for sid in replacements:
		if sid not in ptr_no_of:
			raise Refusal("set id %d is not in the base id table %s" % (sid, [s for s, _ in ids]))
	entries = [base[ptrs[0]:ptrs[1]]]           # id table, unchanged
	for k, s in enumerate(sets):
		entries.append(s)
	for sid, data in replacements.items():
		pno = ptr_no_of[sid]                     # 1-based index into `sets`
		entries[pno] = _as_hlib_set(data, "set %d" % sid)
	# rebuild the pointer list: entries[0] = id table, entries[1..] = sets
	n_ptr = len(ptrs)
	head = bytearray(base[:HDR_LEN])
	off = HDR_LEN + 4 * n_ptr
	new_ptrs = []
	body = bytearray()
	for e in entries:
		new_ptrs.append(off + len(body))
		body += e
	# the first pointer must be where the id table starts
	if new_ptrs[0] != ptrs[0]:
		raise Refusal("id table moved (%d != %d): layout not supported" % (new_ptrs[0], ptrs[0]))
	new_ptrs.append(off + len(body))             # EOF
	total = off + len(body)
	struct.pack_into("<I", head, 4, total)       # file size
	out = bytearray(head)
	out += struct.pack("<%dI" % len(new_ptrs), *new_ptrs)
	out += body
	assert len(out) == total
	return bytes(out)


def set_for_id(buf, sid):
	ids, sets, _ = read_master(buf)
	pno = dict(ids)[sid]
	return sets[pno - 1]


def glib_items(hlib_set):
	"""Items of a set as GLIB entries (decoded via art_convert), for wall_extract."""
	return ac.convert(hlib_set, to=ac.GLIB) if hlib_set[:4] == b"HLIB" else hlib_set


def verify(base, out, replacements):
	"""Read the written master back. Returns a list of problem strings (empty = ok)."""
	problems = []
	written = out
	b_ids, b_sets, _ = read_master(base)
	w_ids, w_sets, _ = read_master(written)
	if b_ids != w_ids:
		problems.append("id table changed: %s -> %s" % (b_ids, w_ids))
	if len(b_sets) != len(w_sets):
		problems.append("set count changed: %d -> %d" % (len(b_sets), len(w_sets)))
	pno_of = dict(b_ids)
	replaced_pnos = {pno_of[sid]: sid for sid in replacements}
	for k, (bs, ws) in enumerate(zip(b_sets, w_sets), start=1):
		if k in replaced_pnos:
			continue
		if bs != ws:
			problems.append("untouched set at pointer %d (id %s) changed" %
							(k, [s for s, p in b_ids if p == k]))
	for sid, data in replacements.items():
		got = w_sets[pno_of[sid] - 1]
		src_glib = ac.convert(data, to=ac.GLIB) if data[:4] == b"HLIB" else data
		got_glib = ac.convert(got, to=ac.GLIB)
		n_src = len(we.glib_entries(src_glib))
		n_got = len(we.glib_entries(got_glib))
		if n_got != NPIECE or n_src != NPIECE:
			problems.append("set %d: items src=%d written=%d (want %d)" % (sid, n_src, n_got, NPIECE))
		for idx in range(NPIECE):
			a = we.piece(src_glib, idx)
			b = we.piece(got_glib, idx)
			if a is None or b is None:
				problems.append("set %d item %d missing" % (sid, idx))
				break
			if (a["h"], a["w"], a["yb"], a["xb"]) != (b["h"], b["w"], b["yb"], b["xb"]):
				problems.append("set %d item %d geometry differs" % (sid, idx))
				break
			if a["px"] != b["px"] and idx > 0:
				problems.append("set %d item %d pixels differ" % (sid, idx))
				break
	return problems


def main(argv=None):
	ap = argparse.ArgumentParser(description="Write a DOS HLIB wall master with replaced sets (G-ART A2).")
	ap.add_argument("--base", required=True, type=Path, help="stock 8X8DB.TLB / 8X8DC.TLB (read only)")
	ap.add_argument("--set", action="append", default=[], metavar="ID=FILE",
					help="replace set id ID with the GLIB/HLIB set in FILE (repeatable)")
	ap.add_argument("--out", required=True, type=Path, help="output file under a folder named data")
	ap.add_argument("--no-verify", action="store_true")
	args = ap.parse_args(argv)
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	if args.out.exists():
		print("refused: --out exists (write a new file)", file=sys.stderr)
		return 2
	base = args.base.read_bytes()
	repl = {}
	for spec in args.set:
		if "=" not in spec:
			print("refused: --set wants ID=FILE, got %r" % spec, file=sys.stderr)
			return 2
		sid_s, fname = spec.split("=", 1)
		repl[int(sid_s)] = Path(fname).read_bytes()
	try:
		out = build_master(base, repl)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	args.out.parent.mkdir(parents=True, exist_ok=True)
	args.out.write_bytes(out)
	print("wrote %s (%d bytes; base %d bytes); replaced ids %s" %
		  (args.out, len(out), len(base), sorted(repl)))
	if not args.no_verify:
		problems = verify(base, out, repl)
		if problems:
			for p in problems:
				print("VERIFY FAIL:", p, file=sys.stderr)
			return 1
		print("verify: ok (untouched sets byte-identical; replaced sets decode to %d items)" % NPIECE)
	return 0


if __name__ == "__main__":
	sys.exit(main())
