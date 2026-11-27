"""Tests for tools/por_random_encounters.py (T12.23; playable: false).

Synthetic blocks (built here, byte by byte) cover the shape, the negative cases and the arithmetic.
The real-install tests skip unless OPENUA_POR_INSTALL is set (and use OPENUA_FRUA_DOS for names).
They write only under pytest's tmp_path, never into the install or the repository.
"""
from __future__ import annotations

import filecmp
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import por_ecl as pe  # noqa: E402
import por_ecl_cell_dispatch as cd  # noqa: E402
import por_monster_area_map as mam  # noqa: E402
import por_random_encounters as pr  # noqa: E402

VBASE = pe.POR_VBASE
ENV_INSTALL = "OPENUA_POR_INSTALL"
ENV_FRUA = "OPENUA_FRUA_DOS"


# ---------------------------------------------------------------------------
# Synthetic block assembler (2-byte literals, 3-byte addresses, PoR 6-bit strings)
# ---------------------------------------------------------------------------
def L(v: int) -> bytes:
	return bytes([0x00, v & 0xFF])


def A(w: int) -> bytes:
	return bytes([0x01, w & 0xFF, (w >> 8) & 0xFF])


def _pay(text: str) -> bytes:
	vals = []
	for ch in text:
		c = ord(ch)
		v = c - 0x40 if 0x40 <= c <= 0x5F else c
		assert v != 0 and 0x20 <= c <= 0x5F, "test text must use letters, space and punctuation"
		vals.append(v)
	total = 6 * len(vals)
	big = 0
	for v in vals:
		big = (big << 6) | v
	pad = (-total) % 8
	full = (total + pad) // 8
	return (big << pad).to_bytes(full, "big")


def S(text: str) -> bytes:
	payload = _pay(text)
	return bytes([0x80, len(payload)]) + payload


def ref(name: str):
	return ("ref", name)


def label(name: str):
	return ("label", name)


def assemble(items: list, base: int = 22) -> tuple:
	pos = base
	labels = {}
	for it in items:
		if isinstance(it, tuple) and it[0] == "label":
			labels[it[1]] = pos
		elif isinstance(it, tuple) and it[0] == "ref":
			pos += 3
		else:
			pos += len(it)
	out = bytearray()
	for it in items:
		if isinstance(it, tuple) and it[0] == "label":
			continue
		if isinstance(it, tuple) and it[0] == "ref":
			w = (labels[it[1]] + VBASE) & 0xFFFF
			out += bytes([0x01, w & 0xFF, w >> 8])
		else:
			out += it
	return bytes(out), labels


def header(first_vaddr: int) -> bytes:
	h = bytearray(b"\x88\x13")
	for _ in range(5):
		h += bytes([0x01, 0x01]) + first_vaddr.to_bytes(2, "little")
	assert len(h) == pe.ECL_HEADER_LEN
	return bytes(h)


def make_block(items: list) -> tuple:
	body, labels = assemble(items)
	first = (VBASE + pe.ECL_HEADER_LEN) & 0xFFFF
	return header(first) + body, labels


def encounter_items(opener: bool = True, selector: int = 0x6E7F, roll_dest: int = 0x6E7F) -> list:
	"""A block with the encounter shape: RANDOM 2 -> roll var, ON_GOTO on the kind (three SAVE names),
	GETTABLE by the kind, an opener SAVE into the menu prefix, and an ENCOUNTER_MENU. Items are flat
	parts (bytes, label, ref); the assembler concatenates them."""
	items = [
		bytes([0x08]), L(2), A(roll_dest),                       # RANDOM 2 -> roll var
		bytes([0x25]), A(selector), L(3), ref("t0"), ref("t1"), ref("t2"),
		label("t0"), bytes([0x09]), S("KOBOLDS."), A(0x9890), bytes([0x01]), ref("join"),
		label("t1"), bytes([0x09]), S("GOBLINS."), A(0x9890), bytes([0x01]), ref("join"),
		label("t2"), bytes([0x09]), S("ORCS."), A(0x9890),
		label("join"),
		bytes([0x2A]), ref("tab"), A(0x6E7F), A(0x9827),         # GETTABLE: id row
	]
	if opener:
		items += [bytes([0x09]), S("YOU SPY A GROUP OF"), A(0x982C)]
	items += [
		bytes([0x29]), A(0x9827), A(0x6DC1), A(0x6E80), A(0x9802),
		L(0), L(0), L(0), L(1), L(0), A(0x982C), S(""), S(""), A(0x9805), A(0x9806),
		bytes([0x00]),                                           # EXIT
		label("tab"), bytes([0x00, 0x02, 0x04]),                 # kind -> monster id 0 / 2 / 4
	]
	return items


def scan_of(block: bytes) -> dict:
	prog = cd.Program(block, "spec-menus")
	return pr.scan_block(prog)


# ---------------------------------------------------------------------------
# Shape (synthetic)
# ---------------------------------------------------------------------------
def test_pack6_matches_decoder_values():
	# the packed bytes give the 6-bit values back, and decode to the text through the PoR codec
	text = "KOBOLDS."
	expected = [(ord(c) - 0x40) if 0x40 <= ord(c) <= 0x5F else ord(c) for c in text]
	assert pe.por_6bit_values(_pay(text))[:len(text)] == expected
	assert cd.decode_text(_pay(text)) == text


def test_same_shape_block_is_found():
	block, _ = make_block(encounter_items(opener=True))
	sc = scan_of(block)
	assert sc["verdict"] == "same-shape"
	assert [o["text"] for o in sc["openers"]] == ["YOU SPY A GROUP OF"]
	assert sc["openers"][0]["via"] == "SAVE-prefix"
	assert sc["kind_names"] == ["GOBLINS.", "KOBOLDS.", "ORCS."]
	assert len(sc["name_dispatches"]) == 1
	pair = sc["random_into_name_dispatch"][0]
	assert pair["literal"] == 2 and pair["entries"] == 3 and pair["entries_is_literal_plus_one"]
	assert len(sc["encounter_menus"]) == 1
	assert len(sc["gettables_by_kind"]) == 1


def test_string_absent_is_not_same_shape():
	block, _ = make_block(encounter_items(opener=False))
	sc = scan_of(block)
	assert sc["openers"] == []
	assert sc["verdict"] == "partial"
	assert sc["features"]["name_dispatch"] and sc["features"]["encounter_menu"]


def test_unresolved_selector_gives_no_roll_pair():
	# the ON selects 0x6E80, but RANDOM writes 0x6E7F: no kind roll reaches the dispatch
	block, _ = make_block(encounter_items(selector=0x6E80))
	sc = scan_of(block)
	assert sc["random_into_name_dispatch"] == []
	assert sc["verdict"] == "partial"


def test_roll_into_a_different_variable_is_not_paired():
	block, _ = make_block(encounter_items(roll_dest=0x6E81))
	sc = scan_of(block)
	assert sc["random_into_name_dispatch"] == []
	assert sc["verdict"] == "partial"


def test_gettable_table_in_block_is_read():
	block, labels = make_block(encounter_items())
	sc = scan_of(block)
	g = sc["gettables_by_kind"][0]
	rd = pr.read_table(block, g["table"], 3)
	assert rd == {"status": "read", "offset": labels["tab"], "values": [0, 2, 4]}


def test_table_out_of_block_is_refused():
	block, _ = make_block(encounter_items())
	far = (VBASE + len(block) + 10) & 0xFFFF
	rd = pr.read_table(block, far, 3)
	assert rd["status"] == "refused: table out of block"


def test_table_in_header_is_refused():
	block, _ = make_block(encounter_items())
	rd = pr.read_table(block, (VBASE + 5) & 0xFFFF, 3)
	assert rd["status"] == "refused: table in header"


def test_join_maps_exact_names_and_refuses_the_rest():
	frua = {1: "KOBOLD", 2: "GOBLIN", 3: "ORC"}
	by_name, by_id = mam.frua_index(frua)
	catalogue = {0: "KOBOLD", 2: "GOBLIN GUARD", 4: "ORC"}
	rows = pr.join_values([0, 2, 4, 9], ["KOBOLDS.", "GOBLINS.", "ORCS.", "X."], True,
	                      catalogue, by_name, by_id)
	assert (rows[0]["por_name"], rows[0]["frua_id"], rows[0]["frua_status"]) == ("KOBOLD", 1, "mapped")
	# GOBLIN GUARD is not an exact FRUA name (GOBLIN is): unmatched, id stays None
	assert (rows[1]["por_name"], rows[1]["frua_id"]) == ("GOBLIN GUARD", None)
	assert rows[1]["frua_status"] != "mapped"
	assert rows[2]["frua_id"] == 3
	assert rows[3]["frua_status"] == "no-catalogue-record"


def test_join_without_id_role_does_not_name_the_value():
	by_name, by_id = mam.frua_index({1: "KOBOLD"})
	rows = pr.join_values([0, 2], ["KOBOLDS.", "GOBLINS."], False, {0: "KOBOLD"}, by_name, by_id)
	assert all(r["por_name"] is None and r["frua_status"] == "not-a-monster-id-role" for r in rows)


def test_name_pattern_accepts_monster_words_only():
	assert pr.is_kind_text("KOBOLDS.")
	assert pr.is_kind_text("ORCS.")
	assert pr.is_kind_text("LIZARDMEN.")
	assert not pr.is_kind_text("YOU SPY A GROUP OF")
	assert not pr.is_kind_text(None)


def test_stem_agrees_with_first_word_only():
	assert pr.text_agrees("KOBOLDS.", "KOBOLD") is True
	assert pr.text_agrees("GOBLINS.", "GOBLIN GUARD") is True
	assert pr.text_agrees("ORCS.", "HOBGOBLIN") is False


def test_raw_hits_finds_packed_text_and_rejects_short_or_absent():
	payload = _pay("YOU SPY A GROUP OF")
	block = b"\x00" * 9 + payload + b"\x00" * 7
	assert pr.raw_hits(block, "YOU SPY A GROUP OF") == [9]
	assert pr.raw_hits(block, "YOU SURPRISED A PARTY OF") == []
	assert pr.raw_hits(block, "ORC") is None   # too short to mean anything


def test_roll_odds_two_readings_and_bonuses():
	bonuses = [{"var": 0x6DCA, "value": 1, "adds": 4}, {"var": 0x4A0B, "value": 0xFF, "adds": 5}]
	odds = pr.roll_odds(13, 12, bonuses)
	inc = odds["inclusive"]["rows"]
	exc = odds["exclusive"]["rows"]
	assert inc["no bonus"]["p"] == "1/14"
	assert inc["both bonuses"]["p"] == "5/7"
	assert exc["no bonus"]["p"] == "0"
	assert exc["both bonuses"]["p"] == "9/13"


def test_roll_check_refuses_when_the_roll_is_not_there():
	block, _ = make_block(encounter_items())
	prog = cd.Program(block, "spec-menus")
	res = pr.verify_roll(prog)
	assert res["status"].startswith("shape-mismatch")


def test_output_inside_install_or_repo_is_refused(tmp_path):
	install = tmp_path / "install"
	install.mkdir()
	with pytest.raises(pr.Refuse):
		pr.validate_out(install, install / "out")
	with pytest.raises(pr.Refuse):
		pr.validate_out(tmp_path / "other", REPO / "tools" / "not-data")


def test_output_folder_refuses_foreign_files(tmp_path):
	out = tmp_path / "out"
	out.mkdir()
	(out / "notes.txt").write_text("x", encoding="utf-8")
	with pytest.raises(pr.Refuse):
		pr.validate_out(tmp_path / "install", out)


def test_frua_citations_still_match_the_source():
	# each cited line still holds the expected text (the files live in the repository, so no skip)
	rows = pr.frua_mechanisms()
	missing = [r["id"] for r in rows if not r["found"]]
	assert missing == [], "stale FRUA citations: %s" % missing


# ---------------------------------------------------------------------------
# Real install (skipped unless OPENUA_POR_INSTALL is set)
# ---------------------------------------------------------------------------
REAL = os.environ.get(ENV_INSTALL)
needs_install = pytest.mark.skipif(not REAL, reason="%s not set" % ENV_INSTALL)


def _run(tmp: Path, name: str):
	frua = os.environ.get(ENV_FRUA) or None
	res, out_dir = pr.run(REAL, frua, str(tmp / name))
	pr.write_outputs(res, out_dir)
	return res, out_dir


@needs_install
def test_real_ecl2_20_shape_and_trace(tmp_path):
	res, out = _run(tmp_path, "a")
	assert res["install_unchanged"] is True
	assert res["playable"] is False
	row = [b for b in res["blocks"] if b["archive"] == "ECL2.DAX" and b["block_id"] == 20][0]
	assert row["verdict"] == "same-shape"
	assert {o["text"] for o in row["openers"]} == {
		"YOU ARE BEING APPROACHED BY SOME ANGRY", "YOU BUMP INTO SOME",
		"YOU SPY A GROUP OF SEEDY-LOOKING", "YOU HAVE SURPRISED A PARTY OF"}
	t = res["trace_ecl2_20"]
	assert t["status"] == "ok"
	assert t["k0_entry"]["offset"] == 0x01A7
	assert t["roll"]["status"] == "verified-by-offset"
	assert t["kind_roll"]["random_offset"] == 0x028C and t["kind_roll"]["on_offset"] == 0x0292
	assert res["plane2_block20"] == {"value_0": 98, "value_128": 16, "k0_total": 114}
	mon = [g for g in t["group_tables"] if g["dest"] == 0x9827][0]
	assert mon["role"] == "monster-id-candidate"
	assert [v["value"] for v in mon["values_by_kind"]] == [0, 2, 4]
	assert [v["por_name"] for v in mon["values_by_kind"]] == ["KOBOLD", "GOBLIN GUARD", "ORC"]
	if os.environ.get(ENV_FRUA):
		assert [v["frua_id"] for v in mon["values_by_kind"]] == [1, None, 3]
	man = res["manifest"]
	assert man["design_changed"] is False and man["playable"] is False
	assert (out / "manifest.json").is_file()


@needs_install
def test_real_two_runs_are_byte_identical(tmp_path):
	_run(tmp_path, "a")
	_run(tmp_path, "b")
	for name in pr.OUT_NAMES:
		assert filecmp.cmp(tmp_path / "a" / name, tmp_path / "b" / name, shallow=False), name


@needs_install
def test_real_refuses_output_inside_install(tmp_path):
	inst = Path(REAL)
	target = inst / "por-random-encounters-probe"
	before = sorted(p.name for p in inst.iterdir()) if inst.is_dir() else []
	with pytest.raises(pr.Refuse):
		pr.run(REAL, None, str(target))
	assert not target.exists()
	assert sorted(p.name for p in inst.iterdir()) == before
