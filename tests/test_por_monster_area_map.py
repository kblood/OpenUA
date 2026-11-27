"""Tests for tools/por_monster_area_map.py (T12.11: PoR monsters per area, ECL LOAD_MONSTER map).

Synthetic data only, except the real-data tests at the end. Those run the tool on the retail
Pool of Radiance install (OPENUA_POR_INSTALL) and the FRUA install (OPENUA_FRUA_DOS) and skip
unless both are set. Every output goes under a folder named `data` inside pytest's tmp_path.
Nothing is written under the repository, and no process is launched.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
import por_monster_area_map as pmam  # noqa: E402
import por_monster_decode as md  # noqa: E402

POR_ENV = "OPENUA_POR_INSTALL"
FRUA_ENV = "OPENUA_FRUA_DOS"


# ---- synthetic DAX / ECL / MON / GLIB builders ------------------------------------

def rle_literal(raw: bytes) -> bytes:
	"""Signed-byte RLE using literal runs only (control = run length - 1, at most 128)."""
	out = bytearray()
	for i in range(0, len(raw), 128):
		chunk = raw[i:i + 128]
		out.append(len(chunk) - 1)
		out += chunk
	return bytes(out)


def make_dax(blocks: list) -> bytes:
	"""blocks: [(block_id, raw bytes)]. TOC entry = id, data offset (4), raw size (2), comp size (2)."""
	comps = [rle_literal(raw) for _bid, raw in blocks]
	toc = bytearray()
	off = 0
	for (bid, raw), comp in zip(blocks, comps):
		toc.append(bid)
		toc += off.to_bytes(4, "little")
		toc += len(raw).to_bytes(2, "little")
		toc += len(comp).to_bytes(2, "little")
		off += len(comp)
	return len(toc).to_bytes(2, "little") + bytes(toc) + b"".join(comps)


HEADER = b"\x88\x13" + (b"\x01\x01\x14\x99" * 5)  # magic 0x1388, five 0x0101 segments, 22 bytes


def lit(v: int) -> bytes:
	"""A literal operand (code 0x00, one byte)."""
	return bytes([0x00, v])


def load_monster(mon_id: int, count: int, pic: int) -> bytes:
	return b"\x0b" + lit(mon_id) + lit(count) + lit(pic)


def setup_monster(pic: int) -> bytes:
	return b"\x0c" + lit(pic) + lit(1) + lit(pic)


CLEAR = b"\x1c"
COMBAT = b"\x24"
EXIT = b"\x00"
VARIABLE_LOAD = b"\x0b" + bytes([0x01, 0x10, 0x20]) + lit(1) + lit(0)  # 3-byte code 0x01: a variable


def ecl_raw(body: bytes) -> bytes:
	return HEADER + body


def mon_record(name: str) -> bytes:
	b = name.encode("ascii")
	assert 1 <= len(b) <= 15
	return bytes([len(b)]) + b + bytes(285 - 1 - len(b))


def packbits(raw: bytes) -> bytes:
	"""Mac PackBits encoder (the inverse of jt1171): repeats for runs of 3+, literal runs otherwise."""
	out, lit, i = bytearray(), bytearray(), 0

	def flush():
		while lit:
			chunk = bytes(lit[:128])
			del lit[:128]
			out.append(len(chunk) - 1)
			out.extend(chunk)

	while i < len(raw):
		j = i
		while j < len(raw) and raw[j] == raw[i] and j - i < 128:
			j += 1
		if j - i >= 3:
			flush()
			out.append(257 - (j - i))
			out.append(raw[i])
			i = j
		else:
			lit.append(raw[i])
			i += 1
	flush()
	return bytes(out)


def frua_item(name: str) -> bytes:
	"""A FRUA root item as the census reads it: big-endian 450, then PackBits of a 450-byte
	record whose NUL-terminated name sits at +96 (the layout in docs/decompilation.md)."""
	rec = bytearray(450)
	rec[96:96 + len(name)] = name.encode("ascii")
	return struct.pack(">H", 450) + packbits(bytes(rec))


def make_glib(path: Path, monsters: dict) -> None:
	"""A minimal little-endian HLIB bank with a DATA tag: item 0 is the [id, index] directory,
	items 1..n are the monster records (frua_item), as tools/por_frua_event_census.py reads them."""
	ids = sorted(monsters)
	items = [struct.pack("<H", len(ids)) + b"".join(struct.pack("<HH", mid, i + 1) for i, mid in enumerate(ids))]
	for mid in ids:
		items.append(frua_item(monsters[mid]))
	count = len(items)
	head = b"HLIB" + b"\x00" * 4 + struct.pack("<H", count) + b"\x00\x00" + b"DATA"
	pos = len(head) + 4 * (count + 1)
	offs = []
	for it in items:
		offs.append(pos)
		pos += len(it)
	offs.append(pos)
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_bytes(head + struct.pack("<%dI" % (count + 1), *offs) + b"".join(items))


# A small synthetic PoR install: eight ECL archives and eight MON archives (area n = archive n).
MON_SYNTH = {
	1: {2: "GOBLIN", 5: "ORC LEADER"},
	2: {0: "KOBOLD", 99: "OGRE"},
	3: {1: "SWORDSMAN"}, 4: {1: "SKELETON"}, 5: {1: "TROLL"}, 6: {1: "CENTAUR"}, 7: {1: "BANDIT"}, 8: {1: "WYVERN"},
}
FRUA_SYNTH = {1: "KOBOLD", 2: "GOBLIN", 8: "OGRE", 9: "ORC CHIEFTAIN", 10: "WARRIOR", 11: "WARRIOR",
              12: "HOBGOBLIN LEADER", 13: "LIZARD MAN", 14: "SKELETON"}


def make_install(root: Path) -> Path:
	pool = root / "POOLRAD"
	pool.mkdir(parents=True)
	ecl_bodies = {
		1: {5: setup_monster(4) + CLEAR + load_monster(2, 3, 4) + load_monster(99, 1, 9)
		       + load_monster(7, 1, 0) + COMBAT + EXIT},
		2: {9: load_monster(0, 4, 0) + VARIABLE_LOAD + COMBAT + EXIT},
	}
	for n in range(1, 9):
		blocks = []
		for bid, body in sorted(ecl_bodies.get(n, {30 + n: EXIT}).items()):
			blocks.append((bid, ecl_raw(body)))
		(pool / ("ECL%d.DAX" % n)).write_bytes(make_dax(blocks))
		recs = [(bid, mon_record(name)) for bid, name in sorted(MON_SYNTH[n].items())]
		(pool / ("MON%dCHA.DAX" % n)).write_bytes(make_dax(recs))
	return root


def make_frua(root: Path) -> Path:
	make_glib(root / "DISK2" / "MONST.GLB", FRUA_SYNTH)
	return root


def tree_hashes(root: Path) -> dict:
	return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
	        for p in sorted(root.rglob("*")) if p.is_file()}


# ---- operands and the join --------------------------------------------------------

def test_literal_and_variable_operands():
	assert pmam.operand_kind({"code": 0, "high": 7}) == "literal"
	assert pmam.operand_value({"code": 0, "high": 7}) == 7
	assert pmam.operand_kind({"code": 2, "high": 0x34, "val": 0x12, "word": 0x1234}) == "literal"
	assert pmam.operand_value({"code": 2, "high": 0x34, "val": 0x12, "word": 0x1234}) == 0x1234
	assert pmam.operand_kind({"code": 1, "high": 5, "val": 0, "word": 5}) == "variable"
	assert pmam.operand_value({"code": 1, "high": 5, "val": 0, "word": 5}) is None
	assert pmam.operand_kind({"code": 0x80, "high": 3}) == "string"


def test_resolve_rule_order():
	ids = {1: {2, 5}, 2: {9, 99}, 3: {99}}
	assert pmam.resolve(2, 1, ids) == (1, "same-area")
	assert pmam.resolve(9, 1, ids) == (2, "other-area")
	assert pmam.resolve(99, 1, ids) == (None, "ambiguous-other-areas")
	assert pmam.resolve(77, 1, ids) == (None, "unresolved")
	assert pmam.resolve(None, 1, ids) == (None, "not-literal")


def test_hit_rate_counts_same_area_and_global():
	ids = {1: {2}, 2: {7}}
	r = pmam.hit_rate([(1, 2), (1, 7), (2, 7), (1, None)], ids)
	assert r["total"] == 4
	assert r["same_area"] == 2          # (1,2) and (2,7)
	assert r["global_any_rate"] == 0.75  # (1,2), (1,7), (2,7); None excluded from hits, kept in total


def _site(area, vals):
	return {"framing": "synthetic", "area": area, "archive": "ECL%d.DAX" % area, "block_id": 1,
	        "toc_index": 0, "offset": 0, "values": vals, "kinds": ["literal"] * len(vals)}


def test_verdict_supported_when_only_operand0_is_an_id():
	ids = {1: set(range(0, 40))}
	sites = []
	for i in range(30):
		# operand 0 is an id in area 1; operand 2 is a picture block outside the id range (100..104)
		sites.append(_site(1, [i % 40, 1, 100 + (i % 5)]))
	r = pmam.operand_reading(sites, ids)
	assert r["verdict"] == "SUPPORTED"
	assert r["positions"]["pos0"]["observed"]["same_area_rate"] == 1.0
	assert r["differing_sites"]["count"] > 0


def test_verdict_not_established_when_operand0_does_not_resolve():
	ids = {1: {1, 2, 3}}
	sites = [_site(1, [200 + i, 1, 2]) for i in range(20)]
	r = pmam.operand_reading(sites, ids)
	assert r["verdict"] == "NOT ESTABLISHED"


def test_controls_are_deterministic():
	ids = {1: set(range(10)), 2: set(range(50, 60))}
	sites = [_site(1, [i % 10, 2, 3]) for i in range(15)]
	a = pmam.operand_reading(sites, ids)
	b = pmam.operand_reading(sites, ids)
	assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ---- FRUA names -------------------------------------------------------------------

FRUA_T = {1: "KOBOLD", 2: "GOBLIN", 3: "LIZARD MAN", 4: "ORC CHIEFTAIN", 5: "ORC", 6: "WARRIOR",
          7: "WARRIOR", 8: "HOBGOBLIN LEADER"}


def test_frua_exact_normalised_match():
	by_name, by_id = pmam.frua_index(FRUA_T)
	assert pmam.frua_match("KOBOLD", by_name, by_id) == (1, "mapped", [])
	assert pmam.frua_match("  orc   chieftain ", by_name, by_id) == (4, "mapped", [])


def test_frua_shared_name_is_ambiguous_not_applied():
	by_name, by_id = pmam.frua_index(FRUA_T)
	fid, status, sugg = pmam.frua_match("WARRIOR", by_name, by_id)
	assert fid is None and status == "ambiguous"
	assert sorted(s["frua_id"] for s in sugg) == [6, 7]


def test_frua_near_miss_is_suggested_never_applied():
	by_name, by_id = pmam.frua_index(FRUA_T)
	fid, status, sugg = pmam.frua_match("LIZARDMAN", by_name, by_id)
	assert fid is None and status == "unmapped"
	assert any(s["frua_id"] == 3 and s["how"].startswith("close match") for s in sugg)
	fid2, status2, sugg2 = pmam.frua_match("HOBGOBLIN LDR", by_name, by_id)
	assert fid2 is None and status2 == "unmapped"
	assert any(s["frua_id"] == 8 and s["how"] == "abbreviation-expanded match" for s in sugg2)


def test_frua_no_match_is_unmapped_without_suggestion():
	by_name, by_id = pmam.frua_index(FRUA_T)
	assert pmam.frua_match("MEDUSA", by_name, by_id) == (None, "unmapped", [])


def _cat(**names):
	"""catalogue shaped like load_catalogue: {area: {poR id: {"name": ...}}}; names are 'area_id'."""
	cat = {a: {} for a in pmam.AREAS}
	for key, nm in names.items():
		area, bid = key.split("_")
		cat[int(area)][int(bid)] = {"name": nm}
	return cat


def test_review_table_ranks_expansion_then_ratio_and_is_never_applied():
	cat = _cat(**{"1_3": "HOBGOBLIN LDR", "1_4": "LIZARDMAN", "1_5": "MEDUSA", "2_1": "WARRIOR", "2_2": "KOBOLD"})
	rows = pmam.unmapped_review(cat, FRUA_T, loaded={"HOBGOBLIN LDR"})
	by = {r["poR_name"]: r for r in rows}
	assert sorted(by) == ["HOBGOBLIN LDR", "LIZARDMAN", "MEDUSA"]   # WARRIOR is ambiguous, KOBOLD mapped
	assert all(r["reviewed"] is False for r in rows)
	hob = by["HOBGOBLIN LDR"]
	assert hob["loaded_in_map"] is True and hob["poR_records"] == [{"area": 1, "poR_id": 3}]
	assert hob["suggestions"][0]["frua_id"] == 8
	assert hob["suggestions"][0]["reason"].startswith("same name after abbreviation expansion")
	assert hob["suggestions"][0]["reason"].endswith("shares HOBGOBLIN")
	liz = by["LIZARDMAN"]
	assert liz["loaded_in_map"] is False
	assert liz["suggestions"][0]["frua_id"] == 3 and liz["suggestions"][0]["ratio"] >= pmam.SUGGEST_CUTOFF
	assert "at or above the 0.8 cutoff" in liz["suggestions"][0]["reason"]
	assert len(hob["suggestions"]) <= pmam.REVIEW_TOP
	assert by["MEDUSA"]["suggestions"] == []                  # nothing close: no invented candidate
	assert FRUA_T[3] == "LIZARD MAN"                          # the input names are not changed


def test_frua_name_is_plus_96_not_a_longer_run_at_the_start(tmp_path):
	# a long printable run at the start of the expanded record must not become the name
	rec = bytearray(450)
	rec[0:12] = b"GEBGEBGEBGEB"
	rec[96:100] = b"ORC\x00"
	item = struct.pack(">H", 450) + packbits(bytes(rec))
	directory = struct.pack("<HHH", 1, 3, 1)                 # n = 1; (id 3, index 1)
	head = b"HLIB" + b"\x00" * 4 + struct.pack("<H", 2) + b"\x00\x00" + b"DATA"
	pos = len(head) + 4 * 3
	offs = [pos, pos + len(directory), pos + len(directory) + len(item)]
	path = tmp_path / "DISK2" / "MONST.GLB"
	path.parent.mkdir(parents=True)
	path.write_bytes(head + struct.pack("<3I", *offs) + directory + item)
	names, meta = pmam.load_frua_names(tmp_path)
	assert names == {3: "ORC"} and meta["unnamed"] == 0


# ---- observed-fight groups --------------------------------------------------------

def _mi(op, operands=()):
	return {"op": op, "opcode": "0x%02X" % op, "offset": 0, "operands": [{"value": v} for v in operands],
	        "count_operands": []}


def test_fight_group_takes_loads_after_last_clear_before_combat():
	seq = [_mi(0x0C, [4, 1, 4]), _mi(0x1C), _mi(0x0B, [2, 3, 4]), _mi(0x0B, [99, 1, 9]),
	       _mi(0x24), _mi(0x0C, [4, 1, 4]), _mi(0x0B, [0, 2, 4])]
	seq[0]["offset"], seq[1]["offset"], seq[2]["offset"] = 10, 20, 30
	seq[3]["offset"], seq[4]["offset"], seq[5]["offset"], seq[6]["offset"] = 40, 50, 60, 70
	w = {"monster_instructions": seq}
	fight = {"id": "f", "area": 1, "block_id": 5, "picture_block": 4, "observed_lower_bound": 4,
	         "observed_name": "ORC"}
	cat = {1: {2: {"name": "GOBLIN"}, 99: {"name": "OGRE"}, 5: {"name": "ORC LEADER"}},
	       2: {99: {"name": "OGRE"}, 0: {"name": "KOBOLD"}}}
	out = pmam.fight_groups({(1, 5): w}, fight, cat)
	assert out["status"] == "walked"
	first = out["candidates"][0]
	assert first["setup_offset"] == 10 and first["combat_offset"] == 50
	assert [m["offset"] for m in first["loads"]] == [30, 40]
	assert first["total_count"] == 4          # 3 + 1
	assert first["names"] == ["GOBLIN", "OGRE"]
	assert first["name_match"] is False        # no ORC in this group
	second = out["candidates"][1]
	assert second["setup_offset"] == 60 and second["combat_offset"] is None
	assert second["status"] == "no COMBAT after SETUP"


def test_fight_group_reports_missing_block():
	out = pmam.fight_groups({}, {"id": "f", "area": 9, "block_id": 9, "picture_block": 1,
	                             "observed_lower_bound": 1, "observed_name": "ORC"}, {})
	assert out == {"status": "block-not-walked", "candidates": []}


# ---- end to end on a synthetic install ----------------------------------------------

def test_end_to_end_synthetic_run(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	out = tmp_path / "data" / "run"
	assert pmam.main(["--install", str(install), "--frua", str(frua), "--out", str(out)]) == 0
	res = json.loads((out / "monster-area-map.json").read_text(encoding="utf-8"))
	assert res["schema"] == pmam.SCHEMA and res["playable"] is False and res["status"] == pmam.STATUS
	assert sum(f["blocks"] for f in res["inputs"]["ecl_files"]) == 8  # eight archives, one block each here
	for framing in pmam.FRAMINGS:
		sites = res["framings"][framing]["load_sites"]
		# area 1: LOAD(2,3,4) same-area GOBLIN -> FRUA 2; LOAD(99,1,9) other-area OGRE -> FRUA 8;
		# LOAD(7,1,0) not in any archive
		goblin = [s for s in sites if s["area"] == 1 and s["id"] == 2][0]
		assert goblin["name"] == "GOBLIN" and goblin["frua_id"] == 2 and goblin["frua_status"] == "mapped"
		ogre = [s for s in sites if s["area"] == 1 and s["id"] == 99][0]
		assert ogre["resolution"] == "other-area" and ogre["resolved_archive"] == 2
		assert ogre["frua_id"] == 8
		lost = [s for s in sites if s["area"] == 1 and s["id"] == 7][0]
		assert lost["resolution"] == "unresolved" and lost["frua_status"] == "unresolved"
	spec = res["framings"]["spec-menus"]
	area2 = [t for t in spec["area_totals"] if t["area"] == 2][0]
	assert area2["load_sites"] == 2                  # the literal LOAD and the one with a variable id
	assert area2["resolution"].get("not-literal") == 1
	assert area2["count_variable_sites"] == 0        # the variable is operand 0, the count is literal
	kobold = [s for s in spec["load_sites"] if s["area"] == 2][0]
	assert kobold["name"] == "KOBOLD" and kobold["frua_id"] == 1
	assert "loss_report" in res and res["not_claimed"]
	review = res["unmapped_review"]
	assert review["reviewed"] is False and review["rows"]
	assert all(r["reviewed"] is False for r in review["rows"])
	# MON_SYNTH names not in FRUA_SYNTH; GOBLIN, KOBOLD, OGRE, SKELETON are exact matches
	assert sorted(r["poR_name"] for r in review["rows"]) == sorted(
	    ["ORC LEADER", "SWORDSMAN", "TROLL", "CENTAUR", "BANDIT", "WYVERN"])
	assert res["inputs"]["frua"]["unnamed"] == 0
	md_text = (out / "monster-area-map.md").read_text(encoding="utf-8")
	assert md_text.startswith("# Pool of Radiance monsters")
	assert "(reviewed: false)" in md_text


def test_outputs_are_deterministic(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	a = tmp_path / "data" / "a"
	b = tmp_path / "data" / "b"
	pmam.run(str(install), str(frua), str(a))
	pmam.run(str(install), str(frua), str(b))
	for name in (pmam.OUT_JSON, pmam.OUT_MD):
		assert (a / name).read_bytes() == (b / name).read_bytes()


def test_install_is_not_written(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	before = (tree_hashes(install), tree_hashes(frua))
	pmam.run(str(install), str(frua), str(tmp_path / "data" / "run"))
	assert (tree_hashes(install), tree_hashes(frua)) == before


def test_refuses_output_outside_data(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	with pytest.raises(md.Refusal):
		pmam.run(str(install), str(frua), str(tmp_path / "notdata" / "run"))


def test_refuses_nonempty_output(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	out = tmp_path / "data" / "busy"
	out.mkdir(parents=True)
	(out / "keep.txt").write_text("x", encoding="utf-8")
	with pytest.raises(pmam.Refuse):
		pmam.run(str(install), str(frua), str(out))


def test_refuses_output_inside_install(tmp_path):
	install = make_install(tmp_path / "data" / "pool")
	frua = make_frua(tmp_path / "frua")
	with pytest.raises(md.Refusal):
		pmam.run(str(install), str(frua), str(install / "POOLRAD" / "data" / "x"))


def test_refuses_missing_ecl_file(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	(install / "POOLRAD" / "ECL4.DAX").unlink()
	with pytest.raises(pmam.Refuse):
		pmam.run(str(install), str(frua), str(tmp_path / "data" / "run"))


def test_refuses_missing_frua_bank(tmp_path):
	install = make_install(tmp_path / "pool")
	frua = tmp_path / "frua"
	frua.mkdir()
	with pytest.raises(pmam.Refuse):
		pmam.run(str(install), str(frua), str(tmp_path / "data" / "run"))


def test_main_returns_2_on_refusal(tmp_path, capsys):
	install = make_install(tmp_path / "pool")
	frua = make_frua(tmp_path / "frua")
	rc = pmam.main(["--install", str(install), "--frua", str(frua), "--out", str(tmp_path / "bad")])
	assert rc == 2
	assert "REFUSED" in capsys.readouterr().err


# ---- real data (skipped unless both installs are named) ---------------------------------

REAL = pytest.mark.skipif(not (os.environ.get(POR_ENV) and os.environ.get(FRUA_ENV)),
                          reason="needs OPENUA_POR_INSTALL and OPENUA_FRUA_DOS")


@REAL
def test_real_run_numbers(tmp_path):
	out = tmp_path / "data" / "real"
	pmam.run(os.environ[POR_ENV], os.environ[FRUA_ENV], str(out))
	res = json.loads((out / "monster-area-map.json").read_text(encoding="utf-8"))
	assert sum(f["blocks"] for f in res["inputs"]["ecl_files"]) == 29
	assert sum(f["records"] for f in res["inputs"]["mon_files"]) == 172
	for framing in pmam.FRAMINGS:
		assert res["operand_reading"][framing]["verdict"] == "SUPPORTED"
	spec = res["framings"]["spec-menus"]
	pos0 = res["operand_reading"]["spec-menus"]["positions"]["pos0"]["observed"]
	assert pos0["same_area"] == pos0["total"] == 206
	fights = {f["id"]: f for f in spec["observed_fights"]}
	orc = [c for c in fights["orc-129-11-0"]["candidates"] if c.get("setup_offset") == 1316][0]
	assert orc["total_count"] == 4 and orc["names"] == ["ORC"]
	kob = [c for c in fights["kobold-134-7-0"]["candidates"] if c.get("setup_offset") == 3023][0]
	assert kob["total_count"] == 16 and kob["meets_lower_bound"] is True
	cons = res["framings"]["conservative"]["observed_fights"]
	assert [f for f in cons if f["id"] == "kobold-134-7-0"][0]["candidates"] == []
