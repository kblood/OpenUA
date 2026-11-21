"""Tests for tools/por_item_layout_check.py (Pool of Radiance item layout hypothesis check).

Fixtures are synthetic. Records are written into ITEMn.DAX / MONnITM.DAX containers (9-byte TOC
entries, signed-byte RLE; GoldBox docs/dax-format.md) with a made-up 63-byte record that follows
the documented CoK offsets (name length @0, NUL-padded name @1..41, base type @42, type @46,
quantity @57). A small made-up 12-byte layout exercises --layout. The packers are copied here so
this test file does not depend on the monster test. These tests pin the tool's arithmetic,
refusals and determinism. They do not prove any layout against retail data. The one real-data
test asserts structure only and skips without the install.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_item_layout_check as pi  # noqa: E402

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))


# ---- synthetic writers (test-only) -----------------------------------------

def rle_literal(raw: bytes) -> bytes:
	"""Encode as signed-byte RLE literal runs (control = run length - 1, max 128 per run)."""
	out = bytearray()
	for i in range(0, len(raw), 128):
		chunk = raw[i:i + 128]
		out.append(len(chunk) - 1)
		out += chunk
	return bytes(out)


def make_dax(blocks: list[bytes]) -> bytes:
	"""A DAX container: 2-byte TOC size, 9-byte entries, contiguous data chain to EOF."""
	toc = bytearray()
	data = bytearray()
	for i, raw in enumerate(blocks):
		comp = rle_literal(raw)
		toc.append(i + 1)                                   # block id
		toc += len(data).to_bytes(4, "little")              # data offset
		toc += len(raw).to_bytes(2, "little")               # raw size
		toc += len(comp).to_bytes(2, "little")              # comp size
		data += comp
	return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def cok_record(name: bytes = b"Long Sword", base: int = 10, itype: int = 0, count: int = 0,
               fill: int = 0xC5) -> bytes:
	"""Made-up 63-byte record on the documented CoK offsets. Filler bytes are high (>= 0x80)."""
	r = bytearray([fill]) * 63
	r[0] = len(name)
	r[1:1 + len(name)] = name
	for i in range(1 + len(name), 42):   # NUL padding up to the base-type byte
		r[i] = 0
	r[42] = base
	r[46] = itype
	r[57] = count
	return bytes(r)


def make_install(root: Path, item_blocks: dict | None = None, mon_blocks: dict | None = None,
                 items_bytes: bytes | None = None, chr_files: dict | None = None,
                 skip: str | None = None) -> Path:
	"""Write the install files into root/POOLRAD. Defaults give one plausible block per file."""
	pool = root / "POOLRAD"
	pool.mkdir(parents=True, exist_ok=True)
	item_blocks = item_blocks or {}
	mon_blocks = mon_blocks or {}
	for n in range(1, 9):
		name = "ITEM%d.DAX" % n
		if name != skip:
			blocks = item_blocks.get(name, [cok_record(b"Long Sword", 10, 0, 0) * 2])
			(pool / name).write_bytes(make_dax(blocks))
		name = "MON%dITM.DAX" % n
		if name != skip:
			blocks = mon_blocks.get(name, [cok_record(b"", 0, 0, 0)])
			(pool / name).write_bytes(make_dax(blocks))
	if "ITEMS" != skip:
		(pool / "ITEMS").write_bytes(items_bytes if items_bytes is not None else bytes(2050))
	if chr_files is None:
		chr_files = {"CHRDATA1.ITM": cok_record(b"Dagger", 3, 0, 0) * 2}
	for name, data in chr_files.items():
		(pool / name).write_bytes(data)
	return pool


def snapshot(folder: Path) -> dict:
	"""name -> (sha256, size, mtime_ns) for every file under folder. Used to prove no writes."""
	out = {}
	for p in sorted(folder.rglob("*")):
		if p.is_file():
			st = p.stat()
			out[str(p.relative_to(folder))] = (hashlib.sha256(p.read_bytes()).hexdigest(),
			                                   st.st_size, st.st_mtime_ns)
	return out


def out_dir(tmp_path: Path) -> Path:
	return tmp_path / "data" / "work" / "por-items"


def run_tool(install: Path, out: Path, layout: Path | None = None) -> dict:
	argv = ["--install", str(install), "--out", str(out)]
	if layout is not None:
		argv += ["--layout", str(layout)]
	assert pi.main(argv) == 0
	return json.loads((out / "item-layout-check.json").read_text(encoding="utf-8"))


def layout_file(tmp_path: Path, obj: dict, name: str = "layout.json") -> Path:
	p = tmp_path / name
	p.write_text(json.dumps(obj), encoding="utf-8")
	return p


# A made-up 12-byte record: name 8 bytes NUL-padded, base u8, count u8, flag u8, pad u8.
TWELVE_BYTE_LAYOUT = {
	"record_size": 12,
	"fields": [
		{"name": "name", "offset": 0, "size": 8, "type": "ascii", "role": "name"},
		{"name": "base", "offset": 8, "size": 1, "type": "u8", "role": "base_type"},
		{"name": "count", "offset": 9, "size": 1, "type": "u8", "role": "count"},
		{"name": "flag", "offset": 10, "size": 1, "type": "u8", "role": "flag"},
	],
}


def twelve(name: bytes, base: int, count: int, flag: int = 0) -> bytes:
	return name.ljust(8, b"\0")[:8] + bytes([base, count, flag, 0])


def field_row(result: dict, layout_id: str, family: str, field: str) -> dict:
	lay = next(l for l in result["layouts"] if l["id"] == layout_id)
	rows = lay["families"][family]["fields"]
	return next(r for r in rows if r["field"] == field)


# ---- divisibility and gcd --------------------------------------------------

def test_item_blocks_gcd_63_and_63_candidate_divides(tmp_path):
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM1.DAX": [cok_record() * 1, cok_record() * 3],   # 63 and 189
	})
	res = run_tool(inst, out_dir(tmp_path))
	fam = next(f for f in res["families"] if f["id"] == "ITEM")
	f1 = next(f for f in fam["files"] if f["file"] == "ITEM1.DAX")
	assert f1["distinct_lengths"] == [63, 189]
	assert f1["gcd"] == 63
	assert "size-63" in f1["divides_all_blocks"]


def test_gcd_reflects_non_multiple_block_and_no_candidate_divides(tmp_path):
	# A 60-byte block (not a 63-multiple) pulls the gcd down to 3 and drops size-63.
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM2.DAX": [cok_record(), bytes(60)],
	})
	res = run_tool(inst, out_dir(tmp_path))
	f2 = next(fr for f in res["families"] for fr in f["files"] if fr["file"] == "ITEM2.DAX")
	assert f2["gcd"] == 3
	assert f2["divides_all_blocks"] == []


def test_across_family_gcd_is_gcd_of_all_blocks(tmp_path):
	# Every ITEM block is a 126-multiple except one 63 block in ITEM3: family gcd 63.
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM1.DAX": [cok_record() * 2],
		"ITEM3.DAX": [cok_record()],
	})
	res = run_tool(inst, out_dir(tmp_path))
	fam = next(f for f in res["families"] if f["id"] == "ITEM")
	assert fam["gcd"] == 63
	assert fam["per_file_gcds"] == [63, 126]
	assert "size-63" in fam["divides_all_blocks"]


def test_items_flat_file_prefix_two_fits_16_byte_table(tmp_path):
	# 2050 = 2-byte prefix + 128 x 16-byte definitions (cok-item-format.md correction).
	inst = make_install(tmp_path / "Pool", items_bytes=bytes(2050))
	res = run_tool(inst, out_dir(tmp_path))
	fam = next(f for f in res["families"] if f["id"] == "ITEMS")
	f = fam["files"][0]
	assert f["block_lengths"] == [2050]
	assert f["gcd"] == 2050
	assert f["divisors_of_length"] == [1, 2, 5, 10, 25, 41, 50, 82, 205, 410, 1025, 2050]
	assert f["divides_all_blocks"] == ["size-16-prefix-2"]


def test_items_flat_file_wrong_length_fits_nothing(tmp_path):
	inst = make_install(tmp_path / "Pool", items_bytes=bytes(2049))
	res = run_tool(inst, out_dir(tmp_path))
	f = next(f for fam in res["families"] if fam["id"] == "ITEMS" for f in fam["files"])
	assert f["divides_all_blocks"] == []


def test_monster_item_family_divides_63(tmp_path):
	inst = make_install(tmp_path / "Pool", mon_blocks={
		"MON1ITM.DAX": [cok_record() * 2, cok_record()],
	})
	res = run_tool(inst, out_dir(tmp_path))
	fam = next(f for f in res["families"] if f["id"] == "MONITM")
	assert fam["block_count"] == 9   # MON1 has two blocks, MON2..MON8 one each
	assert "size-63" in fam["divides_all_blocks"]


def test_chrdata_itm_files_found_by_glob_and_sized(tmp_path):
	inst = make_install(tmp_path / "Pool", chr_files={
		"CHRDATA1.ITM": bytes(126),
		"CHRDATA2.ITM": bytes(63),
	})
	res = run_tool(inst, out_dir(tmp_path))
	fam = next(f for f in res["families"] if f["id"] == "CHRDATA-ITM")
	assert [f["file"] for f in fam["files"]] == ["CHRDATA1.ITM", "CHRDATA2.ITM"]
	assert [f["gcd"] for f in fam["files"]] == [126, 63]
	assert "size-63" in fam["divides_all_blocks"]


def test_no_chrdata_files_reports_family_with_no_files(tmp_path):
	inst = make_install(tmp_path / "Pool", chr_files={})
	res = run_tool(inst, out_dir(tmp_path))
	fam = next(f for f in res["families"] if f["id"] == "CHRDATA-ITM")
	assert fam["files"] == []
	assert "CHRDATA-ITM: no files" in res["verdict"]


def test_candidate_ids_unique_and_documented(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path))
	ids = [c["id"] for c in res["candidate_sizes"]]
	assert len(ids) == len(set(ids))
	for c in res["candidate_sizes"]:
		assert c["source"].startswith("GoldBox:") or c["source"].startswith("--layout")


# ---- plausibility, control and fractions -----------------------------------

def test_name_fraction_counts_bad_names_exactly(tmp_path):
	good = [cok_record(b"Long Sword")] * 8
	bad = [cok_record(b"Bad\x01Name")] * 2            # control byte 0x01 is not printable
	inst = make_install(tmp_path / "Pool", item_blocks={"ITEM1.DAX": [b"".join(good + bad)]})
	res = run_tool(inst, out_dir(tmp_path))
	row = field_row(res, "cok-item-63", "ITEM", "name")
	assert row["records"] >= 10
	# The ITEM family pools all eight ITEM files; ITEM1's ten records are a subset.
	# Fraction must be plausible/records exactly.
	assert row["fraction"] == round(row["plausible"] / row["records"], 4)
	assert row["plausible"] < row["records"]


def test_name_field_separates_from_shuffled_control(tmp_path):
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM1.DAX": [b"".join([cok_record(b"Long Sword", 10, 0, 1)] * 20)],
	})
	res = run_tool(inst, out_dir(tmp_path))
	row = field_row(res, "cok-item-63", "ITEM", "name")
	assert row["fraction"] == 1.0 or row["fraction"] > 0.9   # default ITEM files add a few records
	assert row["control_fraction"] is not None and row["control_fraction"] < 0.2
	assert row["separation"] > 0.5


def test_numeric_fields_report_control_and_separation_fields_present(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path))
	row = field_row(res, "cok-item-63", "ITEM", "count")
	assert row["plausible"] == row["records"]          # counts 0 are within 0..99
	assert row["control_fraction"] is not None
	assert row["status"].startswith("candidate (from ")


def test_unscored_field_is_listed_not_scored(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path))
	row = field_row(res, "cok-item-63", "ITEM", "item_type")
	assert row["fraction"] is None and row["plausible"] is None


def test_consistent_verdict_for_name_only_custom_layout(tmp_path):
	# A layout whose only scored field is a name should be consistent when names are real.
	lay = {"record_size": 63, "fields": [
		{"name": "name", "offset": 1, "size": 41, "type": "ascii", "role": "name"},
		{"name": "junk", "offset": 42, "size": 1, "type": "u8", "role": "none"},
	]}
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM1.DAX": [b"".join([cok_record(b"Long Sword")] * 6)],
	})
	res = run_tool(inst, out_dir(tmp_path), layout_file(tmp_path, lay))
	custom = next(l for l in res["layouts"] if l["id"].startswith("custom-"))
	assert custom["families"]["ITEM"]["verdict"].startswith("consistent-with-hypothesis")


def test_no_candidate_layout_fits_garbage_names(tmp_path):
	garbage = [cok_record(b"\x01\x02\x03\x04\x05") for _ in range(4)]
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM1.DAX": [b"".join(garbage)],
	}, mon_blocks={})
	res = run_tool(inst, out_dir(tmp_path))
	assert "no candidate layout fits" in res["verdict"]
	md = (out_dir(tmp_path) / "item-layout-check.md").read_text(encoding="utf-8")
	assert "no candidate layout fits" in md


def test_builtin_verdict_names_weak_fields_when_not_consistent(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path))
	lay = next(l for l in res["layouts"] if l["id"] == "cok-item-63")
	v = lay["families"]["ITEM"]["verdict"]
	assert v.startswith("not-consistent-with-hypothesis")
	assert "below threshold" in v
	# The name field itself passes on this data; the weak fields are the numeric bounds.
	assert "name" not in v.split("below threshold:")[1].split(",")


# ---- anchors and samples ---------------------------------------------------

def test_anchor_counts_match_type_and_name(tmp_path):
	recs = [cok_record(b"6 Leather Holy Symbol"[:40], itype=74), cok_record(b"Brass Key", itype=75),
	        cok_record(b"Brass Key", itype=0)]
	inst = make_install(tmp_path / "Pool", item_blocks={"ITEM4.DAX": [b"".join(recs)]})
	res = run_tool(inst, out_dir(tmp_path))
	a74 = next(a for a in res["anchors"] if a["type"] == 74)
	a75 = next(a for a in res["anchors"] if a["type"] == 75)
	assert a74["records_with_both"] >= 1
	assert a75["records_with_type"] >= 1 and a75["records_with_name"] >= 1
	assert a75["records_with_both"] >= 1


def test_sample_names_capped_at_eight_per_item_file(tmp_path):
	names = [b"Name%02d" % i for i in range(20)]
	inst = make_install(tmp_path / "Pool", item_blocks={
		"ITEM1.DAX": [b"".join(cok_record(n) for n in names)],
	})
	res = run_tool(inst, out_dir(tmp_path))
	assert len(res["sample_names"]["ITEM1.DAX"]) == 8
	assert res["sample_names"]["ITEM1.DAX"][0] == "Name00"
	assert set(res["sample_names"]) == {"ITEM%d.DAX" % n for n in range(1, 9)}


def test_markdown_has_no_raw_dump_longer_than_16_bytes(tmp_path):
	inst = make_install(tmp_path / "Pool")
	run_tool(inst, out_dir(tmp_path))
	md = (out_dir(tmp_path) / "item-layout-check.md").read_text(encoding="utf-8")
	assert not re.search(r"[0-9a-fA-F]{34,}", md)


# ---- --layout override -----------------------------------------------------

def test_layout_override_adds_candidate_and_evaluates_on_its_size(tmp_path):
	# 12-byte records: the 63-byte ITEM blocks are not 12-multiples, so the custom layout is
	# "not divisible" for ITEM; every MONITM block is a 48-byte (four-record) block, so it fits.
	mon = {"MON%dITM.DAX" % n: [twelve(b"ORC", 10, 2, 1) * 4] for n in range(1, 9)}
	inst = make_install(tmp_path / "Pool", mon_blocks=mon)
	res = run_tool(inst, out_dir(tmp_path), layout_file(tmp_path, TWELVE_BYTE_LAYOUT))
	cand = next(c for c in res["candidate_sizes"] if c["id"].startswith("custom-"))
	assert cand["size"] == 12 and cand["source"] == "--layout layout.json"
	lay = next(l for l in res["layouts"] if l["id"].startswith("custom-"))
	assert lay["record_size"] == 12 and lay["kind"] == "custom"
	assert "ITEM" in lay["families_not_divisible"]
	assert lay["families"]["MONITM"]["records_evaluated"] >= 4


def test_layout_prefix_applied_to_flat_items_file(tmp_path):
	lay = {"record_size": 16, "prefix": 2, "fields": [
		{"name": "flag", "offset": 0, "size": 1, "type": "u8", "role": "flag"}]}
	inst = make_install(tmp_path / "Pool", items_bytes=bytes(2050))
	res = run_tool(inst, out_dir(tmp_path), layout_file(tmp_path, lay))
	custom = next(l for l in res["layouts"] if l["id"].startswith("custom-"))
	assert custom["prefix"] == 2
	assert custom["families"]["ITEMS"]["records_evaluated"] == 128


def test_layout_record_size_and_prefix_reach_candidate_list(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path), layout_file(tmp_path, TWELVE_BYTE_LAYOUT))
	cids = [c["id"] for c in res["candidate_sizes"]]
	assert any(cid.startswith("custom-") for cid in cids)


# ---- refusals --------------------------------------------------------------

def test_refuse_output_without_data_ancestor(tmp_path):
	inst = make_install(tmp_path / "Pool")
	assert pi.main(["--install", str(inst), "--out", str(tmp_path / "out")]) == 2
	assert not (tmp_path / "out" / "item-layout-check.json").exists()


def test_refuse_output_inside_install(tmp_path):
	# An output under the install folder (which has a data ancestor) must be refused.
	inst = make_install(tmp_path / "data" / "Pool")
	assert pi.main(["--install", str(inst), "--out", str(inst / "data" / "x")]) == 2
	assert not (inst / "data" / "x").exists()


def test_refuse_missing_install_file_names_it(tmp_path, capsys):
	inst = make_install(tmp_path / "Pool", skip="ITEM3.DAX")
	assert pi.main(["--install", str(inst), "--out", str(out_dir(tmp_path))]) == 2
	err = capsys.readouterr().err
	assert "REFUSED" in err and "ITEM3.DAX" in err


def test_refuse_missing_install_folder(tmp_path):
	assert pi.main(["--install", str(tmp_path / "nope"), "--out", str(out_dir(tmp_path))]) == 2


def test_refuse_dax_that_does_not_parse(tmp_path):
	inst = make_install(tmp_path / "Pool")
	(inst / "ITEM2.DAX").write_bytes(b"\x05\x00garbage")
	assert pi.main(["--install", str(inst), "--out", str(out_dir(tmp_path))]) == 2


def test_refuse_malformed_layout_json(tmp_path):
	inst = make_install(tmp_path / "Pool")
	bad = tmp_path / "bad.json"
	bad.write_text("{not json", encoding="utf-8")
	assert pi.main(["--install", str(inst), "--out", str(out_dir(tmp_path)),
	                "--layout", str(bad)]) == 2


@pytest.mark.parametrize("layout", [
	{"record_size": 0, "fields": []},
	{"record_size": 8, "fields": [{"name": "x", "offset": 6, "size": 4, "type": "u8"}]},
	{"record_size": 8, "fields": [{"name": "x", "offset": 0, "size": 1, "type": "float"}]},
	{"record_size": 8, "fields": [{"name": "x", "offset": 0, "size": 1, "type": "u8", "role": "hp"}]},
	{"record_size": 8, "fields": [{"name": "x", "offset": 0, "size": 1, "type": "u8",
	                               "role": "name"}]},
	{"record_size": 8, "fields": [{"name": "x", "offset": 0, "size": 1, "type": "u8",
	                               "inverted": True}]},
	{"record_size": 8, "prefix": -1, "fields": []},
])
def test_refuse_bad_layout_shapes(tmp_path, layout):
	inst = make_install(tmp_path / "Pool")
	p = layout_file(tmp_path, layout)
	assert pi.main(["--install", str(inst), "--out", str(out_dir(tmp_path)), "--layout", str(p)]) == 2


# ---- determinism, read-only install, schema --------------------------------

def test_outputs_are_deterministic(tmp_path):
	inst = make_install(tmp_path / "Pool")
	a = out_dir(tmp_path / "a")
	b = out_dir(tmp_path / "b")
	run_tool(inst, a)
	run_tool(inst, b)
	for name in ("item-layout-check.json", "item-layout-check.md"):
		assert (a / name).read_bytes() == (b / name).read_bytes()


def test_install_is_never_written(tmp_path):
	inst = make_install(tmp_path / "Pool")
	before = snapshot(tmp_path / "Pool")
	run_tool(inst, out_dir(tmp_path), layout_file(tmp_path, TWELVE_BYTE_LAYOUT))
	assert snapshot(tmp_path / "Pool") == before


def test_schema_status_and_playable_false(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path))
	assert res["schema"] == "openua.por-item-layout-check"
	assert res["schema_version"] == 1
	assert res["status"] == "HYPOTHESIS-CHECK"
	assert res["playable"] is False
	md = (out_dir(tmp_path) / "item-layout-check.md").read_text(encoding="utf-8")
	assert "HYPOTHESIS-CHECK" in md and "playable: false" in md


def test_every_layout_source_is_a_candidate_never_verified(tmp_path):
	inst = make_install(tmp_path / "Pool")
	res = run_tool(inst, out_dir(tmp_path))
	text = json.dumps(res)
	assert "verified" not in text.replace("not verified", "").replace("never verified", "") \
		.replace("unverified", "")
	for lay in res["layouts"]:
		for fam in lay["families"].values():
			for row in fam["fields"]:
				assert row["status"].startswith("candidate (from ")


def test_out_dir_written_under_data_ancestor(tmp_path):
	inst = make_install(tmp_path / "Pool")
	out = out_dir(tmp_path)
	assert pi.main(["--install", str(inst), "--out", str(out)]) == 0
	assert (out / "item-layout-check.json").is_file()
	assert (out / "item-layout-check.md").is_file()


# ---- real data (structure only; skipped without the install) --------------

@pytest.mark.skipif(not (REAL_INSTALL / "POOLRAD" / "ITEM1.DAX").exists()
                    and not (REAL_INSTALL / "ITEM1.DAX").exists(),
                    reason="Pool of Radiance install not present")
def test_real_install_structure_only(tmp_path):
	out = tmp_path / "data" / "work" / "por-items"
	assert pi.main(["--install", str(REAL_INSTALL), "--out", str(out)]) == 0
	res = json.loads((out / "item-layout-check.json").read_text(encoding="utf-8"))
	assert res["playable"] is False
	fams = {f["id"]: f for f in res["families"]}
	assert set(fams) == {"ITEM", "MONITM", "ITEMS", "CHRDATA-ITM"}
	assert [f["file"] for f in fams["ITEM"]["files"]] == ["ITEM%d.DAX" % n for n in range(1, 9)]
	assert [f["file"] for f in fams["MONITM"]["files"]] == ["MON%dITM.DAX" % n for n in range(1, 9)]
	assert fams["ITEMS"]["files"][0]["block_lengths"] == [2050]
	assert all(len(v) <= 8 for v in res["sample_names"].values())
