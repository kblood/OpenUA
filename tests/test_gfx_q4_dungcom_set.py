"""G-ART Q2 T-Q4: combat sets 2-5 and the orc palette source (tools/gfx_q4_dungcom_set.py).

What is tested
  * synthetic: the GEO HDR layout (tag at 16, BE size 290 at 20, ds[12] = file byte 36), the one-byte
    set edit and its refusals, the orc structure check (no palette item), the output-folder refusals.
  * real data (skip unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set): the D5e backup GEO010 header
    byte (1), the orc file sha (80e70be8), the stock DUNGCOM sha on the install (d3b1eaa7), the five
    marker sets (one entry each: 65, 66, 68, 69, 71), and a full build into a temporary data folder with
    the variant read-back checks.

Nothing here starts DOSBox-X or DOS FRUA, and nothing reads data/work/frua-dos. The real-data tests read
the D5e backup and the install's DISK2 read-only and write only under pytest's temporary folder.
"""
from __future__ import annotations

import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_q4_dungcom_set as q4  # noqa: E402
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_dungcom_pack as dcp  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
REPO = Path(__file__).resolve().parent.parent
BACKUP = REPO / "data" / "work" / "frua-dos-backup-D5e"
ORC = REPO / "data" / "work" / "gfx-a4e" / "design-copies" / "CPIC1003.TLB"
MARKERS = REPO / "data" / "work" / "gfx-d5" / "pack5" / "perid-markers"
RESULTS = REPO / "data" / "work" / "gfx-q2" / "t-q4"

needs_real = pytest.mark.skipif(not (FRUA and POR), reason="needs OPENUA_FRUA_DOS and OPENUA_POR_INSTALL")


def fake_geo(lib_id=1, byte264=0):
	"""A minimal GEO-shaped buffer: FORM/AMOD prefix, 'HDR ' tag at 16, BE size 290, ds[0] at 24."""
	buf = bytearray(16 + 8 + 290 + 16)
	buf[0:4] = b"FORM"
	buf[8:12] = b"AMOD"
	buf[16:20] = b"HDR "
	buf[20:24] = struct.pack(">I", 290)
	buf[24 + 12] = lib_id
	buf[24 + 264] = byte264
	return bytes(buf)


def picture_item(fill=0):
	"""A 24x24 method-0x15 picture item: 8-byte header (h 24, w/4 6) and 576 payload bytes."""
	return struct.pack("<HHHBB", 24, 0, 0, 6, 0x15) + bytes([fill]) * 576


# --------------------------------------------------------------------------
# synthetic
# --------------------------------------------------------------------------


def test_header_offset_is_ds12_at_file_36():
	assert q4.HDR_DATA == 24
	assert q4.LIB_ID_OFF == 36
	assert q4.LIB_ID_OFF_264 == 288


def test_lib_id_read_and_one_byte_edit():
	geo = fake_geo(lib_id=1)
	assert q4.lib_id_of(geo) == 1
	edited = q4.with_lib_id(geo, 5, expect_old=1)
	assert q4.lib_id_of(edited) == 5
	diff = [i for i, (a, b) in enumerate(zip(geo, edited)) if a != b]
	assert diff == [36], "exactly one byte (file 36, ds[12]) may change"


def test_lib_id_refusals():
	geo = fake_geo(lib_id=1)
	with pytest.raises(q4.Refusal):
		q4.with_lib_id(geo, 2, expect_old=3)          # old value mismatch
	with pytest.raises(q4.Refusal):
		q4.with_lib_id(geo, 256, expect_old=1)        # out of range
	bad = bytearray(geo)
	bad[16:20] = b"XXXX"
	with pytest.raises(q4.Refusal):
		q4.lib_id_of(bytes(bad))                      # no HDR tag
	bad2 = bytearray(geo)
	bad2[20:24] = struct.pack(">I", 291)
	with pytest.raises(q4.Refusal):
		q4.lib_id_of(bytes(bad2))                     # wrong HDR size


def test_orc_structure_has_no_palette_item():
	orc = a4e.build_glib([picture_item(0), picture_item(0)])
	s = q4.orc_structure(orc)
	assert s["item_count"] == 2
	assert s["has_palette_item"] is False
	assert all(r["payload_ok"] and r["height"] == 24 for r in s["items"])


def test_orc_structure_sees_a_palette_item():
	# A palette item (item 0) has no 24-row picture header; a non-picture item marks the file as having one.
	pal = struct.pack("<HH", 0, 32) + bytes(3 * 32)
	orc = a4e.build_glib([pal, picture_item(0)])
	assert q4.orc_structure(orc)["has_palette_item"] is True


def test_marker_tiles_round_trip_through_frua_payload():
	tile = bytes(range(256)) + bytes(320)
	assert len(tile) == 576
	assert dcp.frua_pixels(dcp.frua_payload(tile)) == tile


def test_out_refusals(tmp_path):
	with pytest.raises(q4.Refusal):
		q4.validate_out(tmp_path / "results", [])          # no folder named data in the path
	out = tmp_path / "data" / "t4"
	out.mkdir(parents=True)
	(out / "x.txt").write_text("x")
	with pytest.raises(q4.Refusal):
		q4.validate_out(out, [])                           # not empty
	with pytest.raises(q4.Refusal):
		q4.validate_out(tmp_path / "data" / "inside", [tmp_path / "data"])  # inside a read-only input


# --------------------------------------------------------------------------
# real data (read only, skipped without the two env vars)
# --------------------------------------------------------------------------


@needs_real
def test_real_d5e_header_byte_is_set_1():
	geo = (BACKUP / "PORSLICE.DSN" / "GEO010.DAT").read_bytes()
	assert q4.sha8(geo) == "63ef63de"
	assert q4.lib_id_of(geo) == 1
	assert geo[q4.LIB_ID_OFF_264] == 0


@needs_real
def test_real_orc_file_and_stock_root():
	orc = ORC.read_bytes()
	assert q4.sha8(orc) == "80e70be8"
	assert q4.orc_structure(orc)["has_palette_item"] is False
	stock = (Path(FRUA) / "DISK2" / "DUNGCOM.TLB").read_bytes()
	assert q4.sha8(stock) == "d3b1eaa7"


@needs_real
def test_real_marker_sets_have_one_entry_each():
	for k in range(1, 6):
		items = a4e.read_glib((MARKERS / ("DUNG100%d.TLB" % k)).read_bytes())
		seen = set()
		for it in items[1:]:
			seen.update(dcp.frua_pixels(it[8:]))
		assert seen == {q4.MARKER_ENTRY[k]}, k


@needs_real
def test_real_build_read_back(tmp_path):
	out = tmp_path / "data" / "t4"
	roots = {name: REPO / rel for name, rel, _s, _d in q4.ROOTS}
	rep = q4.build(BACKUP, Path(FRUA) / "DISK2" / "DUNGCOM.TLB", ORC, MARKERS, out, roots, REPO)
	by = {v["variant"]: v for v in rep["variants"]}
	assert by["set2"]["lib_id_read_back"] == 2
	assert by["set5"]["lib_id_read_back"] == 5
	assert by["orc"]["lib_id_read_back"] == 1
	assert by["set2"]["changed_vs_backup"] == ["GEO010.DAT"]
	assert by["set5"]["changed_vs_backup"] == ["GEO010.DAT"]
	assert by["orc"]["changed_vs_backup"] == []
	assert by["orc"]["extra_sha8"] == {"CPIC1003.TLB": "80e70be8"}
	assert sorted(by["set2"]["extra_sha8"]) == ["DUNG1001.TLB", "DUNG1002.TLB", "DUNG1003.TLB",
	                                           "DUNG1004.TLB", "DUNG1005.TLB"]
	# The orc prediction: entry 0 is not in the stock item (black by probe E, not set here); 255 is the key.
	stock = rep["orc_prediction"]["roots"]["stock"]
	assert 0 in stock["entries_missing_from_item0"]
	assert rep["orc_prediction"]["orc_entries_used"]["255"] == 306
	assert sum(rep["orc_prediction"]["orc_entries_used"].values()) == 576
	# Each marker set paints one entry (MEAS) and its predicted colour is the stock sub's entry.
	for k in range(1, 6):
		assert rep["marker_prediction"][str(k)]["single_entry"] is True
	assert rep["marker_prediction"]["1"]["predicted_rgb_stock_sub"] == [43, 87, 211]


@needs_real
def test_real_results_folder_when_present():
	report = RESULTS / "report.json"
	if not report.exists():
		pytest.skip("results not built yet")
	import json
	rep = json.loads(report.read_text(encoding="utf-8"))
	by = {v["variant"]: v for v in rep["variants"]}
	assert by["set2"]["lib_id_read_back"] == 2
	assert by["set5"]["lib_id_read_back"] == 5
	assert by["orc"]["lib_id_read_back"] == 1
	for name in ("set2", "set5"):
		assert (RESULTS / "variants" / name / "PORSLICE.DSN" / q4.LABEL_NAME).exists()
	assert (RESULTS / "variants" / "orc" / "PORSLICE.DSN" / "CPIC1003.TLB").exists()
