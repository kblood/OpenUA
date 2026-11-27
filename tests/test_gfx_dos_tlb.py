"""Tests for tools/gfx_dos_tlb.py (G-ART A2: DOS HLIB wall master writer).

Real-data tests read the retail DISK2/8X8DC.TLB through OPENUA_FRUA_DOS (read only) and skip
when it is absent. Output is written only under pytest's tmp_path.
"""
import os
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import art_convert as ac  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS", "")
DC = Path(FRUA) / "DISK2" / "8X8DC.TLB" if FRUA else None
A1_SET_14 = REPO / "data" / "work" / "gfx-a1" / "build" / "perid" / "8x8d1014.ctl"


def _need_dc():
	if DC is None or not DC.is_file():
		pytest.skip("OPENUA_FRUA_DOS DISK2/8X8DC.TLB not available")
	return DC.read_bytes()


def test_round_trip_with_no_replacements_is_identical():
	base = _need_dc()
	assert dt.build_master(base, {}) == base


def test_read_master_lists_ids_10_to_16_and_seven_sets():
	base = _need_dc()
	ids, sets, ptrs = dt.read_master(base)
	assert [i for i, _ in ids] == [10, 11, 12, 13, 14, 15, 16]
	assert len(sets) == 7
	assert ptrs[-1] == len(base)


def test_replacing_set_14_keeps_every_other_entry_byte_identical():
	base = _need_dc()
	donor = dt.set_for_id(base, 15)                  # any HLIB TILE set of 48 items
	out = dt.build_master(base, {14: donor})
	ids, sets, ptrs = dt.read_master(out)
	assert dt.set_for_id(out, 14) == donor
	for sid in (10, 11, 12, 13, 15, 16):
		assert dt.set_for_id(out, sid) == dt.set_for_id(base, sid), sid
	assert ptrs[-1] == len(out)
	assert struct.unpack_from("<I", out, 4)[0] == len(out)


def test_unknown_set_id_is_refused():
	base = _need_dc()
	with pytest.raises(dt.Refusal):
		dt.build_master(base, {99: dt.set_for_id(base, 15)})


def test_glib_source_is_converted_and_verified(tmp_path):
	base = _need_dc()
	if not A1_SET_14.is_file():
		pytest.skip("A1 per-id set not built (data/work/gfx-a1)")
	src = A1_SET_14.read_bytes()
	out = dt.build_master(base, {14: src})
	assert dt.verify(base, out, {14: src}) == []
	# the written set decodes back to the GLIB source, item by item
	got = ac.convert(dt.set_for_id(out, 14), to=ac.GLIB)
	want = src
	for idx in range(dt.NPIECE):
		a = dt.we.piece(want, idx)
		b = dt.we.piece(got, idx)
		assert (a["h"], a["w"], a["yb"], a["xb"]) == (b["h"], b["w"], b["yb"], b["xb"])
		assert a["px"] == b["px"]


def test_verify_detects_a_changed_untouched_set():
	base = _need_dc()
	donor = dt.set_for_id(base, 15)
	out = bytearray(dt.build_master(base, {14: donor}))
	ids, sets, ptrs = dt.read_master(bytes(out))
	pno = dict(ids)[10]
	pos = ptrs[pno] + 40                              # a byte inside set 10
	out[pos] ^= 0xFF
	problems = dt.verify(base, bytes(out), {14: donor})
	assert any("untouched set" in p for p in problems)


def test_not_hlib_master_is_refused():
	with pytest.raises(dt.Refusal):
		dt.pointers(b"GLIB" + b"\x00" * 40)


def test_cli_refuses_output_outside_data(tmp_path):
	base = tmp_path / "BASE.TLB"
	base.write_bytes(b"HLIB" + b"\x00" * 60)
	rc = dt.main(["--base", str(base), "--out", str(tmp_path / "x.TLB")])
	assert rc == 2
