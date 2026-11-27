"""G-ART P1: converter picture fixes (tests/test_gfx_p1_converter.py).

Covers: geo.set_message / set_combat write byte 6 = picture and byte 7 bit 7 (PIC arm) only when
a picture is given (default unchanged); the binding table tools/gfx_pic_binding.py (schema,
refusals, resolve, stock-id and per-id-file warnings); the --pic-bindings option of
tools/por_text_event.py and tools/por_encounter_events.py; and the por_to_frua split of the PoR
DAX number and the FRUA area number with the overland guard (FRUA areas 1..4).

All data is synthetic (built under pytest's tmp_path). The one real-data test skips unless the
FRUA install's DISK2\\PICA.TLB is present (OPENUA_FRUA_DOS, default G:/Games/Unlimited Adventures).
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)

import gfx_dos_tlb as gdt  # noqa: E402
import gfx_pic_binding as gpb  # noqa: E402
import por_encounter_events as pee  # noqa: E402
import por_game001 as pg  # noqa: E402
import por_text_event as pte  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import ART_PIC_BIT, Geo, art_byte_for_picture  # noqa: E402
from test_por_encounter_events import enc as enc_one  # noqa: E402
from test_por_encounter_events import make_design as make_enc_design  # noqa: E402
from test_por_encounter_events import manifest as enc_manifest  # noqa: E402
from test_por_text_event import TEXT_A, Case, out_of, read_geo, report  # noqa: E402
from test_por_to_frua import make_install  # noqa: E402

FRUA_DOS = Path(os.environ.get(gpb.ENV_FRUA, "G:/Games/Unlimited Adventures"))


# ---- helpers --------------------------------------------------------------------------

def make_master(ids):
	"""A minimal HLIB master whose id table holds (set_id, pointer 1) for each id. Enough for
	gfx_dos_tlb.read_master: two pointers (id table, EOF), magic 1, tag HLIB at 12."""
	idt = struct.pack("<H", len(ids)) + b"".join(struct.pack("<HH", i, 1) for i in ids)
	body = b"\x00" * 8
	ptr0 = gdt.HDR_LEN + 8
	eof = ptr0 + len(idt) + len(body)
	hdr = bytearray(gdt.HDR_LEN)
	hdr[0:4] = b"HLIB"
	struct.pack_into("<H", hdr, 8, 1)          # stored count = pointers - 1
	hdr[11] = 1                                # id table present
	hdr[12:16] = b"HLIB"
	return bytes(hdr) + struct.pack("<II", ptr0, eof) + idt + body


def make_frua(root: Path, pica=(4, 9), picf=(235,)) -> Path:
	d = root / "frua" / "DISK2"
	d.mkdir(parents=True)
	(d / "PICA.TLB").write_bytes(make_master(pica))
	(d / "PICF.TLB").write_bytes(make_master(picf))
	return d.parent


def table(bindings, **top):
	doc = {"schema": gpb.SCHEMA, "version": gpb.SCHEMA_VERSION, "bindings": bindings}
	doc.update(top)
	return doc


def write(path: Path, doc) -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


# ---- geo: byte 6 = picture, byte 7 bit 7 = PIC arm -----------------------------------------

def test_art_byte_keeps_bits_0_to_6_and_sets_bit_7_for_a_pic_id():
	assert art_byte_for_picture(5, 0x21) == 0x21 | ART_PIC_BIT
	assert art_byte_for_picture(1, 0) == 0x80
	assert art_byte_for_picture(239, 0) == 0x80


def test_no_picture_leaves_byte_7_as_before():
	assert art_byte_for_picture(0, 0) == 0
	assert art_byte_for_picture(0, 0x21) == 0x21
	assert art_byte_for_picture(240, 0) == 0          # a bigpic does not take the PIC bit here


@pytest.mark.parametrize("setter", ["message", "combat"])
def test_setter_with_picture_changes_only_bytes_6_and_7(setter):
	def build(picture):
		g = Geo.blank(4, 4)
		if setter == "message":
			g.set_message(0, text_ids=[1], picture=picture)
		else:
			g.set_combat(0, [(3, 4)], text_id=2, picture=picture)
		return g.event(0)
	plain, pic = build(0), build(4)
	assert plain[6] == 0 and plain[7] == 0
	assert pic[6] == 4 and pic[7] == ART_PIC_BIT
	assert [i for i in range(20) if plain[i] != pic[i]] == [6, 7]


def test_default_setter_call_is_byte_identical_to_an_explicit_zero_picture():
	a, b = Geo.blank(4, 4), Geo.blank(4, 4)
	a.set_message(0, text_ids=[1])
	b.set_message(0, text_ids=[1], picture=0)
	assert a.build() == b.build()
	c, d = Geo.blank(4, 4), Geo.blank(4, 4)
	c.set_combat(0, [(3, 4)], text_id=2)
	d.set_combat(0, [(3, 4)], text_id=2, picture=0)
	assert c.build() == d.build()


def test_picture_above_239_is_a_bigpic_and_does_not_set_the_pic_bit():
	g = Geo.blank(4, 4)
	g.set_message(0, text_ids=[1], picture=245)
	assert g.event(0)[6] == 245 and g.event(0)[7] == 0


# ---- the binding table: schema, refusals, resolve ----------------------------------------

BASE = table([{"text": "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", "pic": 235, "note": "x"},
			  {"encounter": "orc-1", "pic": 236},
			  {"event": 7, "pic": 237}])


def test_valid_table_parses_and_resolves_each_key_kind():
	t = gpb.parse_doc(BASE, "t.json")
	assert [b["kind"] for b in t["bindings"]] == ["text", "encounter", "event"]
	assert gpb.resolve(t, text="  several orcs are arguing\tover some papers. ")["pic"] == 235
	assert gpb.resolve(t, encounter="orc-1")["pic"] == 236
	assert gpb.resolve(t, event=7) == {"pic": 237, "binding": 2}
	assert gpb.resolve(t, text="SOMETHING ELSE", event=8) == {"pic": 0, "binding": None}
	assert gpb.resolve(None, event=7) == {"pic": 0, "binding": None}


@pytest.mark.parametrize("mutate, pattern", [
	(lambda d: d.update(schema="other"), "schema"),
	(lambda d: d.update(version=2), "version"),
	(lambda d: d.update(extra=1), "unknown top-level"),
	(lambda d: d.update(bindings={"text": "x"}), "must be a list"),
	(lambda d: d["bindings"].append({"text": "A", "event": 1, "pic": 4}), "exactly one"),
	(lambda d: d["bindings"].append({"pic": 4}), "exactly one"),
	(lambda d: d["bindings"].append({"text": "A", "pic": 4, "bogus": 1}), "unknown key"),
	(lambda d: d["bindings"].append({"text": "", "pic": 4}), "non-empty"),
	(lambda d: d["bindings"].append({"encounter": 3, "pic": 4}), "non-empty string"),
	(lambda d: d["bindings"].append({"event": 100, "pic": 4}), "event must be"),
	(lambda d: d["bindings"].append({"event": True, "pic": 4}), "event must be"),
	(lambda d: d["bindings"].append({"event": 3, "pic": 0}), "means no picture"),
	(lambda d: d["bindings"].append({"event": 3, "pic": 240}), "bigpic"),
	(lambda d: d["bindings"].append({"event": 3, "pic": 255}), "bigpic"),
	(lambda d: d["bindings"].append({"event": 3, "pic": 300}), "outside"),
	(lambda d: d["bindings"].append({"event": 3, "pic": -1}), "outside"),
	(lambda d: d["bindings"].append({"event": 3, "pic": True}), "integer"),
	(lambda d: d["bindings"].append({"event": 3, "pic": "4"}), "integer"),
	(lambda d: d["bindings"].append({"event": 3, "pic": 4.0}), "integer"),
	(lambda d: d["bindings"].append({"event": 3, "pic": 4, "note": 9}), "note must be"),
	(lambda d: d["bindings"].append({"event": 3}), "integer"),
])
def test_bad_tables_are_refused_by_name(mutate, pattern):
	doc = json.loads(json.dumps(BASE))
	mutate(doc)
	with pytest.raises(gpb.Refusal, match=pattern):
		gpb.parse_doc(doc)


def test_duplicate_key_is_refused():
	doc = table([{"event": 1, "pic": 4}, {"event": 1, "pic": 5}])
	with pytest.raises(gpb.Refusal, match="duplicate"):
		gpb.parse_doc(doc)


def test_top_level_must_be_an_object():
	with pytest.raises(gpb.Refusal, match="JSON object"):
		gpb.parse_doc([1, 2])


def test_conflicting_pictures_for_one_event_are_refused():
	t = gpb.parse_doc(table([{"event": 2, "pic": 4}, {"text": "HI", "pic": 5}]))
	with pytest.raises(gpb.Refusal, match="different pictures"):
		gpb.resolve(t, event=2, text="HI")


def test_same_picture_from_two_bindings_is_accepted():
	t = gpb.parse_doc(table([{"event": 2, "pic": 4}, {"text": "HI", "pic": 4}]))
	assert gpb.resolve(t, event=2, text="HI")["pic"] == 4


def test_load_bindings_reads_the_file_and_hashes_it(tmp_path):
	p = write(tmp_path / "pics.json", BASE)
	t = gpb.load_bindings(p)
	assert t["file"] == "pics.json" and len(t["sha256"]) == 64
	assert len(t["bindings"]) == 3


def test_load_bindings_refuses_missing_and_bad_json(tmp_path):
	with pytest.raises(gpb.Refusal, match="not found"):
		gpb.load_bindings(tmp_path / "nope.json")
	bad = tmp_path / "bad.json"
	bad.write_text("{not json", encoding="utf-8")
	with pytest.raises(gpb.Refusal, match="not valid UTF-8 JSON"):
		gpb.load_bindings(bad)


def test_coerce_accepts_none_path_and_parsed_table(tmp_path):
	assert gpb.coerce(None) is None
	p = write(tmp_path / "p.json", BASE)
	assert gpb.coerce(p)["file"] == "p.json"
	parsed = gpb.load_bindings(p)
	assert gpb.coerce(parsed) is parsed
	with pytest.raises(gpb.Refusal):
		gpb.coerce(42)


# ---- stock ids and per-id file names ---------------------------------------------------

def test_per_id_file_name_uses_the_band_letter():
	assert gpb.per_id_file_name(235) == "PICF1235.TLB"
	assert gpb.per_id_file_name(4) == "PICA1004.TLB"
	assert gpb.design_has_pic_file(["picf1235.tlb", "GEO002.DAT"], 235)
	assert not gpb.design_has_pic_file(["GEO002.DAT"], 235)


def test_stock_pic_ids_reads_each_master_id_table(tmp_path):
	frua = make_frua(tmp_path, pica=(4, 9), picf=(235,))
	ids = gpb.stock_pic_ids(frua)
	assert ids == {4: "PICA", 9: "PICA", 235: "PICF"}


def test_stock_pic_ids_without_an_install_is_none(tmp_path):
	assert gpb.stock_pic_ids(None) is None
	assert gpb.stock_pic_ids(tmp_path / "missing") is None


def test_check_bindings_warns_on_stock_ids_and_missing_per_id_files(tmp_path):
	t = gpb.parse_doc(table([{"event": 1, "pic": 4}, {"event": 2, "pic": 235},
							 {"event": 3, "pic": 236}]))
	used = [{"event": 1, "pic": 4, "binding": 0}, {"event": 2, "pic": 235, "binding": 1},
			{"event": 3, "pic": 236, "binding": 2}]
	stock = {4: "PICA"}
	rep = gpb.check_bindings(t, used, stock=stock, stock_note="",
							 design_names=["GEO002.DAT", "PICF1235.TLB"])
	text = " | ".join(rep["warnings"])
	assert "picture 4 is also a stock id in PICA" in text
	# 236 is in band F (>= 227): its per-id file would be PICF1236.TLB, which is absent here
	assert "picture 236 is not a stock id and the design has no PICF1236.TLB" in text
	assert not any("235" in w for w in rep["warnings"])      # its per-id file is present
	assert rep["unused"] == []


def test_check_bindings_lists_unused_rows_and_skipped_stock_check():
	t = gpb.parse_doc(table([{"event": 1, "pic": 4}, {"encounter": "z", "pic": 9}]))
	rep = gpb.check_bindings(t, [{"event": 1, "pic": 4, "binding": 0}], stock=None,
							 stock_note="no install", design_names=None)
	assert rep["stock_check"] == "skipped: no install"
	assert [u["kind"] for u in rep["unused"]] == ["encounter"]
	assert rep["warnings"] == []


@pytest.mark.skipif(not (FRUA_DOS / "DISK2" / "PICA.TLB").is_file(),
					reason="needs the FRUA install's DISK2\\PICA.TLB (OPENUA_FRUA_DOS)")
def test_real_stock_picture_master_holds_id_4():
	ids = gpb.stock_pic_ids(FRUA_DOS)
	assert ids is not None and ids.get(4) == "PICA"     # MEAS: docs/gfx-a4h-event-picture-arm.md


# ---- por_text_event: --pic-bindings ---------------------------------------------------------

def test_text_event_default_run_writes_no_picture(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path, "plain")
	assert pte.main(case.argv(out)) == 0
	g = read_geo(out)
	assert g.event(0)[6] == 0 and g.event(0)[7] == 0
	assert "pic_binding" not in report(out)


def test_text_event_binding_by_text_sets_byte_6_and_7_only(tmp_path):
	case = Case(tmp_path)
	plain_out, bound_out = out_of(tmp_path, "plain"), out_of(tmp_path, "bound")
	assert pte.main(case.argv(plain_out)) == 0
	bfile = write(tmp_path / "pics.json", table([{"text": TEXT_A, "pic": 235}]))
	assert pte.main(case.argv(bound_out, extra=["--pic-bindings", str(bfile)])) == 0
	ga, gb = read_geo(plain_out), read_geo(bound_out)
	# the only bytes that differ are event 0's byte 6 (picture) and byte 7 (PIC arm bit)
	assert [i for i in range(len(ga.encr)) if ga.encr[i] != gb.encr[i]] == [6, 7]
	assert ga.strg_read() == gb.strg_read()
	assert gb.event(0)[6] == 235 and gb.event(0)[7] == ART_PIC_BIT
	assert (plain_out / DESIGN_NAME / GEO_NAME).read_bytes() != \
		(bound_out / DESIGN_NAME / GEO_NAME).read_bytes()
	doc = report(bound_out)
	assert doc["pic_binding"]["bound"] == [{"event": 0, "pic": 235, "binding": 0}]
	assert doc["event"]["picture"] == 235
	assert any(c["id"] == "picture-bytes" and c["status"] == "pass" for c in doc["checks"])
	assert doc["tier_a"] == "pass"


def test_text_event_binding_that_matches_nothing_keeps_the_geo_identical(tmp_path):
	case = Case(tmp_path)
	plain_out, miss_out = out_of(tmp_path, "plain"), out_of(tmp_path, "miss")
	assert pte.main(case.argv(plain_out)) == 0
	bfile = write(tmp_path / "pics.json", table([{"text": "SOMETHING ELSE", "pic": 235}]))
	assert pte.main(case.argv(miss_out, extra=["--pic-bindings", str(bfile)])) == 0
	assert (plain_out / DESIGN_NAME / GEO_NAME).read_bytes() == \
		(miss_out / DESIGN_NAME / GEO_NAME).read_bytes()
	doc = report(miss_out)
	assert doc["pic_binding"]["bound"] == [] and len(doc["pic_binding"]["unused"]) == 1


def test_text_event_stock_id_and_missing_per_id_file_are_warnings(tmp_path):
	case = Case(tmp_path)
	frua = make_frua(tmp_path, pica=(4,), picf=())
	bfile = write(tmp_path / "pics.json", table([{"event": 0, "pic": 4}]))
	out = out_of(tmp_path, "warn")
	doc = pte.run(case.design, case.gate, case.inst, "7,0", out, pic_bindings=bfile,
				  frua_install=frua)
	assert doc["tier_a"] == "pass"
	warn = " | ".join(doc["pic_binding"]["warnings"])
	assert "picture 4 is also a stock id in PICA" in warn
	assert doc["pic_binding"]["stock_check"].startswith("checked against")


def test_text_event_refuses_a_bad_table_and_writes_nothing(tmp_path):
	case = Case(tmp_path)
	bfile = write(tmp_path / "pics.json", table([{"text": TEXT_A, "pic": 240}]))
	out = out_of(tmp_path, "bad")
	assert pte.main(case.argv(out, extra=["--pic-bindings", str(bfile)])) == 2
	assert not out.exists()


def test_text_event_report_markdown_has_the_picture_section(tmp_path):
	case = Case(tmp_path)
	bfile = write(tmp_path / "pics.json", table([{"text": TEXT_A, "pic": 235}]))
	out = out_of(tmp_path, "md")
	assert pte.main(case.argv(out, extra=["--pic-bindings", str(bfile)])) == 0
	md = (out / pte.REPORT_MD).read_text(encoding="utf-8")
	assert "## Picture binding (--pic-bindings)" in md
	assert "event 0 -> picture 235" in md


# ---- por_encounter_events: --pic-bindings ---------------------------------------------------

def _enc_bytes(tmp_path):
	"""The synthetic encounter design's GEO bytes (no picture yet)."""
	d = make_enc_design(tmp_path)
	return d, (d / "GEO002.DAT").read_bytes()


def test_apply_encounters_default_and_bound(tmp_path):
	_d, src = _enc_bytes(tmp_path)
	encs = [enc_one(tmp_path, eid="t-1")]
	plain = pee.apply_encounters(src, encs)
	rec = plain["records"][0]
	assert rec["picture"] == 0 and rec["picture_binding"] is None
	g = Geo.parse(plain["bytes"])
	assert g.event(rec["index"])[6] == 0 and g.event(rec["index"])[7] == 0

	t = gpb.parse_doc(table([{"encounter": "t-1", "pic": 236}]))
	bound = pee.apply_encounters(src, encs, t)
	rb = bound["records"][0]
	assert rb["picture"] == 236 and rb["picture_binding"] == 0
	gb = Geo.parse(bound["bytes"])
	assert gb.event(rb["index"])[6] == 236 and gb.event(rb["index"])[7] == ART_PIC_BIT
	assert gb.combat(rb["index"])["picture"] == 236


def test_encounter_run_with_bindings_verifies_and_reports(tmp_path, monkeypatch):
	monkeypatch.delenv(gpb.ENV_FRUA, raising=False)
	d = make_enc_design(tmp_path)
	man = tmp_path / "m.json"
	man.write_text(json.dumps(enc_manifest([enc_one(tmp_path, eid="t-1")])), encoding="utf-8")
	pics = write(tmp_path / "pics.json", table([{"encounter": "t-1", "pic": 236},
												{"encounter": "nobody", "pic": 9}]))
	o = tmp_path / "data" / "enc"
	doc = pee.run(d, o, area=2, manifest=man, install=None, pic_bindings=pics)
	assert doc["verdict"] == "pass"
	disk = Geo.parse((o / "SYNTH.DSN" / "GEO002.DAT").read_bytes())
	assert disk.combat(1)["picture"] == 236 and disk.event(1)[7] == ART_PIC_BIT
	assert doc["pic_binding"]["bound"][0]["pic"] == 236
	assert [u["key"] for u in doc["pic_binding"]["unused"]] == ["nobody"]
	assert "bound to a PIC id by --pic-bindings" in "\n".join(doc["loss_report"])
	assert doc["pic_binding"]["stock_check"].startswith("skipped")


def test_encounter_run_without_bindings_has_no_pic_key_and_default_loss_line(tmp_path):
	d = make_enc_design(tmp_path)
	man = tmp_path / "m.json"
	man.write_text(json.dumps(enc_manifest([enc_one(tmp_path, eid="t-1")])), encoding="utf-8")
	doc = pee.run(d, tmp_path / "data" / "plain", area=2, manifest=man, install=None)
	assert "pic_binding" not in doc
	assert any(line.startswith("Picture: picture = 0") for line in doc["loss_report"])


def test_encounter_run_refuses_a_bad_table(tmp_path):
	d = make_enc_design(tmp_path)
	man = tmp_path / "m.json"
	man.write_text(json.dumps(enc_manifest([enc_one(tmp_path, eid="t-1")])), encoding="utf-8")
	pics = write(tmp_path / "pics.json", table([{"encounter": "t-1", "pic": 0}]))
	with pytest.raises(pee.Refusal):
		pee.run(d, tmp_path / "data" / "bad", area=2, manifest=man, install=None,
				pic_bindings=pics)
	assert not (tmp_path / "data" / "bad").exists()


# ---- por_to_frua: DAX number and FRUA area number ----------------------------------------------

def _gen(install, out, **kw):
	kw.setdefault("block", 20)
	return pf.generate(install, out, **kw)


def test_split_writes_the_design_as_the_frua_area(tmp_path):
	inst = make_install(tmp_path)
	out = tmp_path / "data" / "split"
	ctx = _gen(inst, out, area=2, frua_area=6, start_text="3,5,2")
	folder = out / "POR6B20.DSN"
	assert folder.is_dir() and not (out / "POR2B20.DSN").exists()
	assert (folder / "GEO006.DAT").is_file() and not (folder / "GEO002.DAT").exists()
	fields = pg.parse_game001((folder / "GAME001.DAT").read_bytes())
	assert fields["start_area"] == 6 and fields["start_entry"] == 1
	assert ctx["area"] == 6 and ctx["dax_area"] == 2
	assert all(c["status"] != pf.FAIL for c in ctx["checks"])
	used = json.loads((out / pf.USED_NAME).read_text())
	assert used["area"] == 6 and used["dax_area"] == 2
	assert "area numbers: PoR GEO2.DAX is written as FRUA area 6" in (out / pf.LOSS_NAME).read_text()


def test_split_title_names_both_numbers(tmp_path):
	inst = make_install(tmp_path)
	ctx = _gen(inst, tmp_path / "data" / "t", area=2, frua_area=6)
	assert ctx["design"] == "POR6B20"
	fields = pg.parse_game001((tmp_path / "data" / "t" / "POR6B20.DSN" / "GAME001.DAT").read_bytes())
	assert fields["title"] == "PoR GEO2 block 20 as area 6"


@pytest.mark.parametrize("frua", [1, 2, 3, 4])
def test_split_refuses_overland_frua_areas_and_writes_nothing(tmp_path, frua):
	inst = make_install(tmp_path)
	out = tmp_path / "data" / ("ov%d" % frua)
	with pytest.raises(pf.Refusal, match="overland"):
		_gen(inst, out, area=2, frua_area=frua)
	assert not out.exists()


def test_split_overland_is_written_only_with_allow_overland(tmp_path):
	inst = make_install(tmp_path)
	out = tmp_path / "data" / "allowed"
	ctx = _gen(inst, out, area=2, frua_area=3, allow_overland=True)
	assert (out / "POR3B20.DSN" / "GEO003.DAT").is_file()
	assert any("allow-overland" in o for o in ctx["overrides"])


@pytest.mark.parametrize("bad", [0, 1000, -2])
def test_split_refuses_a_frua_area_outside_1_999(tmp_path, bad):
	with pytest.raises(pf.Refusal, match="--frua-area must be 1..999"):
		_gen(make_install(tmp_path), tmp_path / "data" / "x", area=2, frua_area=bad)


def test_legacy_area_output_is_unchanged_for_area_2(tmp_path):
	inst = make_install(tmp_path)
	out = tmp_path / "data" / "legacy"
	ctx = _gen(inst, out, area=2)
	assert (out / "POR2B20.DSN" / "GEO002.DAT").is_file()
	assert ctx["area"] == 2 and not ctx.get("frua_split")
	used = json.loads((out / pf.USED_NAME).read_text())
	assert "dax_area" not in used
	assert "area number: the design's area number is the PoR GEO number (2)" in \
		(out / pf.LOSS_NAME).read_text()


def test_legacy_area_1_to_4_still_writes_but_warns_on_stderr(tmp_path, capsys):
	inst = make_install(tmp_path)
	code = pf.main(["--install", str(inst), "--area", "3", "--block", "20",
					"--out", str(tmp_path / "data" / "legacy3")])
	err = capsys.readouterr().err
	assert "overland" in err and "Output unchanged" in err
	assert code in (0, 1)
	assert (tmp_path / "data" / "legacy3" / "POR3B20.DSN" / "GEO003.DAT").is_file()


def test_main_split_options(tmp_path, capsys):
	inst = make_install(tmp_path)
	base = ["--install", str(inst), "--block", "20"]
	assert pf.main(base + ["--area", "2", "--dax-area", "2", "--frua-area", "6",
						   "--out", str(tmp_path / "data" / "m1")]) == 2
	assert pf.main(base + ["--dax-area", "2", "--out", str(tmp_path / "data" / "m2")]) == 2
	assert pf.main(base + ["--frua-area", "6", "--out", str(tmp_path / "data" / "m3")]) == 2
	assert pf.main(base + ["--out", str(tmp_path / "data" / "m4")]) == 2
	assert pf.main(base + ["--dax-area", "2", "--frua-area", "2",
						   "--out", str(tmp_path / "data" / "m5")]) == 2
	err = capsys.readouterr().err
	assert "not both" in err and "both --dax-area and --frua-area" in err
	assert "overland" in err
	code = pf.main(base + ["--dax-area", "2", "--frua-area", "6",
						   "--out", str(tmp_path / "data" / "m6")])
	assert code in (0, 1)
	assert (tmp_path / "data" / "m6" / "POR6B20.DSN" / "GEO006.DAT").is_file()


DESIGN_NAME = "POR2B20.DSN"
GEO_NAME = "GEO002.DAT"
