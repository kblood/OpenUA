"""Tests for tools/por_encounter_events.py (T12.5: combat events from encounter manifests).

Synthetic designs and manifests only, except the real-data tests at the end. Those read
the observed-events design (data/work/por-observed-events/area2-b20/POR2B20.DSN, made from
the retail Pool of Radiance install) and skip unless OPENUA_POR_INSTALL is set and the
design exists. The monster-bank test skips unless the FRUA install's DISK2/MONST.GLB is
found (OPENUA_FRUA_DOS, or the default install folder). Every output goes under a folder
named `data` inside pytest's tmp_path. Nothing is written under the repository or an
install.
"""
import copy
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_encounter_events as pee  # noqa: E402
from geo import Geo, MAX_EVENTS  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
OBSERVED = REPO / "data" / "work" / "por-observed-events" / "area2-b20" / "POR2B20.DSN"
FRUA_INSTALL = Path(os.environ.get(pee.ENV_INSTALL, "G:/Games/Unlimited Adventures"))
PLANE_MSG = "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS."


# ---- fixtures --------------------------------------------------------------------

def make_design(tmp: Path, *, area: int = 2, name: str = "SYNTH.DSN") -> Path:
	"""An 8x8 area: message event 0 (text 1) hooked on FRUA (col 1, row 2) = PoR (2, 1);
	a walled cell at FRUA (3, 3) with no hook. GEO<area>.DAT and a dummy GAME001.DAT."""
	g = Geo.blank(8, 8)
	strings = [""] * 400
	strings[0] = PLANE_MSG
	g.strg_write(strings)
	g.set_message(0, text_ids=[1])
	g.set_cell(1, 2, walls=(0x10, 0x21, 0x30, 0x40), special=1, zone=2, flags=0x01)
	g.set_cell(3, 3, walls=(0x11, 0x00, 0x00, 0x22), zone=1)
	d = tmp / name
	d.mkdir(parents=True)
	(d / ("GEO%03d.DAT" % area)).write_bytes(g.build())
	(d / "GAME001.DAT").write_bytes(b"GAME" * 97)
	return d


def evidence_file(tmp: Path) -> Path:
	p = tmp / "evidence.txt"
	if not p.exists():
		p.write_bytes(b"evidence")
	return p


def enc(tmp: Path, *, eid="t-1", por=(3, 3), value=129, intro="A HUGE ROOM IS EMPTY.",
		monsters=None, replaces=False, count_label="hypothesis"):
	return {
		"id": eid, "por_cell": list(por), "facing": 0, "plane2_value": value,
		"intro_text": intro,
		"monsters": monsters or [{"id": 3, "name": "ORC", "count": 4}],
		"count_label": count_label, "count_basis": "test basis",
		"evidence": [{"path": str(evidence_file(tmp)), "role": "supports", "label": "test"}],
		"replaces_message_hook": replaces, "label": "hypothesis",
	}


def manifest(encs):
	return {"schema": pee.MANIFEST_SCHEMA, "schema_version": pee.MANIFEST_VERSION,
			"encounters": encs}


def out_dir(tmp: Path, name: str = "run") -> Path:
	return tmp / "data" / name


# ---- manifest --------------------------------------------------------------------

def test_default_manifest_is_valid_and_evidenced_only():
	encs = pee.validate_manifest(pee.DEFAULT_MANIFEST)
	assert [e["id"] for e in encs] == ["orc-129-11-0", "kobold-134-7-0"]
	orc, kob = encs
	assert orc["por_cell"] == [11, 0] and orc["plane2_value"] == 129
	assert orc["monsters"] == [{"id": 3, "name": "ORC", "count": 4}]
	assert orc["count_label"] == "observed-lower-bound"
	assert kob["por_cell"] == [7, 0] and kob["plane2_value"] == 134
	assert kob["monsters"] == [{"id": 1, "name": "KOBOLD", "count": 12}]
	assert kob["count_label"] == "observed-lower-bound"
	assert all(e["label"] == "hypothesis" for e in encs)
	assert all(e["replaces_message_hook"] for e in encs)
	# every evidence path is named in the manifest with its role
	assert any(x["path"].endswith("ev-full2/shots/abnormal-01-after-e3.png")
			   and x["role"] == "supports" for x in kob["evidence"])


@pytest.mark.parametrize("mutate, word", [
	(lambda e: e.update(monsters=[{"id": 3, "name": "ORC", "count": 0}]), "count"),
	(lambda e: e.update(monsters=[{"id": 3, "name": "ORC", "count": 32}]), "count"),
	(lambda e: e.update(monsters=[{"id": 0, "name": "X", "count": 1}]), "monster id"),
	(lambda e: e.update(monsters=[{"id": 3, "name": "", "count": 1}]), "no name"),
	(lambda e: e.update(monsters=[{"id": i + 1, "name": "M", "count": 1} for i in range(7)]),
	 "groups"),
	(lambda e: e.update(count_label="guess"), "count_label"),
	(lambda e: e.update(facing=3), "facing"),
	(lambda e: e.update(plane2_value=0), "plane2_value"),
	(lambda e: e.update(intro_text="   "), "intro_text"),
	(lambda e: e.update(intro_text="X" * 338), "limit"),
	(lambda e: e.update(intro_text="A ~ B"), "alphabet"),
	(lambda e: e.update(evidence=[]), "evidence"),
	(lambda e: e.update(evidence=[{"path": "x", "role": "maybe", "label": "l"}]), "role"),
	(lambda e: e.update(replaces_message_hook="yes"), "replaces_message_hook"),
	(lambda e: e.update(label="observed"), "label"),
	(lambda e: e.update(id="Bad Id"), "id"),
	(lambda e: e.update(por_cell=[11]), "por_cell"),
	(lambda e: e.update(extra_key=1), "keys"),
])
def test_manifest_refuses_bad_encounter(mutate, word):
	man = copy.deepcopy(pee.DEFAULT_MANIFEST)
	mutate(man["encounters"][0])
	with pytest.raises(pee.Refusal) as exc:
		pee.validate_manifest(man)
	assert word in str(exc.value)


def test_manifest_refuses_duplicate_cell_and_id():
	man = copy.deepcopy(pee.DEFAULT_MANIFEST)
	man["encounters"][1]["por_cell"] = list(man["encounters"][0]["por_cell"])
	with pytest.raises(pee.Refusal, match="used by another"):
		pee.validate_manifest(man)
	man = copy.deepcopy(pee.DEFAULT_MANIFEST)
	man["encounters"][1]["id"] = man["encounters"][0]["id"]
	with pytest.raises(pee.Refusal, match="duplicate id"):
		pee.validate_manifest(man)


def test_manifest_file_roundtrip_and_bad_json(tmp_path):
	p = tmp_path / "m.json"
	p.write_text(json.dumps(pee.DEFAULT_MANIFEST), encoding="utf-8")
	encs, src = pee.load_manifest(p)
	assert len(encs) == 2 and src == str(p)
	bad = tmp_path / "bad.json"
	bad.write_text("{not json", encoding="utf-8")
	with pytest.raises(pee.Refusal, match="not readable JSON"):
		pee.load_manifest(bad)
	encs, src = pee.load_manifest(None)
	assert src == "built-in DEFAULT_MANIFEST" and len(encs) == 2


def test_missing_evidence_file_is_refused(tmp_path):
	encs = pee.validate_manifest(manifest([enc(tmp_path)]))
	encs[0]["evidence"][0]["path"] = str(tmp_path / "nope.png")
	with pytest.raises(pee.Refusal, match="evidence file not found"):
		pee.resolve_evidence(encs)


def test_evidence_is_hashed(tmp_path):
	encs = pee.validate_manifest(manifest([enc(tmp_path)]))
	got = pee.resolve_evidence(encs)
	assert got[str(evidence_file(tmp_path))]["sha256"] == pee.sha256_hex(b"evidence")


# ---- placement and folders --------------------------------------------------------

def test_por_cell_maps_to_frua_col_row():
	assert pee._cell_of((11, 0)) == (0, 11)
	assert pee._cell_of((7, 0)) == (0, 7)
	assert pee._cell_of((2, 5)) == (5, 2)


def test_out_must_be_inside_a_data_folder(tmp_path):
	d = make_design(tmp_path)
	with pytest.raises(pee.Refusal, match="named 'data'"):
		pee.check_out(tmp_path / "run", d, None)


def test_out_must_be_new_or_empty(tmp_path):
	d = make_design(tmp_path)
	o = out_dir(tmp_path)
	o.mkdir(parents=True)
	(o / "stale.txt").write_text("x")
	with pytest.raises(pee.Refusal, match="not empty"):
		pee.check_out(o, d, None)


def test_out_must_not_be_inside_design_or_install(tmp_path):
	d = make_design(tmp_path)
	with pytest.raises(pee.Refusal, match="design folder"):
		pee.check_out(d / "data" / "x", d, None)
	inst = tmp_path / "install"
	inst.mkdir()
	with pytest.raises(pee.Refusal, match="install folder"):
		pee.check_out(inst / "data" / "x", d, inst)


def test_design_without_the_area_file_is_refused(tmp_path):
	d = make_design(tmp_path)
	with pytest.raises(pee.Refusal, match="GEO005.DAT"):
		pee.run(d, out_dir(tmp_path), area=5, manifest=None)


# ---- applying encounters -----------------------------------------------------------

def _apply(tmp_path, encs, design=None):
	d = design or make_design(tmp_path)
	src = (d / "GEO002.DAT").read_bytes()
	validated = pee.validate_manifest(manifest(encs))
	return d, src, pee.apply_encounters(src, validated)


def test_adds_combat_event_and_hook_on_free_cell(tmp_path):
	_, src, ap = _apply(tmp_path, [enc(tmp_path, intro="A HUGE ROOM IS EMPTY.")])
	g = Geo.parse(ap["bytes"])
	rec = ap["records"][0]
	assert rec["index"] == 1                       # event 0 is the existing message
	assert rec["frua_cell"] == [3, 3] and rec["hook"] == 2
	assert g.cell_special(3, 3) == 2
	info = g.event_info(1)
	assert info["type"] == 1 and info["name"].startswith("Combat")
	cb = g.combat(1)
	assert cb["groups"] == [(3, 4)] and cb["random"] is False and cb["picture"] == 0
	assert g.strg_read()[cb["text_id"] - 1] == "A HUGE ROOM IS EMPTY."
	assert rec["string_added"] is True


def test_walls_zone_and_flags_of_the_cell_are_kept(tmp_path):
	_, src, ap = _apply(tmp_path, [enc(tmp_path)])
	gs, go = Geo.parse(src), Geo.parse(ap["bytes"])
	assert gs.cell(3, 3)[0:4] == go.cell(3, 3)[0:4]
	assert gs.cell(3, 3)[5] == go.cell(3, 3)[5]
	assert gs.wall(3, 3, 0) == 1 and gs.wall(3, 3, 3) == 2


def test_existing_string_is_reused_not_added(tmp_path):
	_, src, ap = _apply(tmp_path, [enc(tmp_path, intro=PLANE_MSG, replaces=False,
									   por=(3, 3))])
	rec = ap["records"][0]
	assert rec["text_id"] == 1 and rec["string_added"] is False
	assert ap["added_slots"] == []


def test_string_table_changes_only_in_added_slots(tmp_path):
	_, src, ap = _apply(tmp_path, [enc(tmp_path, intro="A HUGE ROOM IS EMPTY.")])
	before = Geo.parse(src).strg_read()
	after = Geo.parse(ap["bytes"]).strg_read()
	changed = [i for i in range(400) if before[i] != after[i]]
	assert changed == ap["added_slots"] == [1]


def test_message_hook_refused_without_replace_flag(tmp_path):
	with pytest.raises(pee.Refusal, match="replaces_message_hook"):
		_apply(tmp_path, [enc(tmp_path, por=(2, 1), intro=PLANE_MSG, replaces=False)])


def test_message_hook_replaced_when_flag_and_text_match(tmp_path):
	d, src, ap = _apply(tmp_path, [enc(tmp_path, por=(2, 1), intro=PLANE_MSG, replaces=True)])
	g, gs = Geo.parse(ap["bytes"]), Geo.parse(src)
	rec = ap["records"][0]
	assert rec["replaced"] == {"por_cell": [2, 1], "frua_cell": [1, 2], "event": 0,
							   "special_before": 1, "text_id": 1}
	assert g.cell_special(1, 2) == rec["index"] + 1
	assert g.event(0) == gs.event(0)                 # the message event is untouched
	assert g.event_info(0)["type"] == 2


def test_replacement_refused_when_text_differs(tmp_path):
	with pytest.raises(pee.Refusal, match="not the intro text"):
		_apply(tmp_path, [enc(tmp_path, por=(2, 1), intro="A HUGE ROOM IS EMPTY.",
							  replaces=True)])


def test_combat_hook_cannot_be_replaced(tmp_path):
	d = make_design(tmp_path, name="COMBAT.DSN")
	g = Geo.parse((d / "GEO002.DAT").read_bytes())
	g.set_combat(0, [(3, 2)], text_id=1)
	g.set_cell(1, 2, walls=(0x10, 0x21, 0x30, 0x40), special=1, zone=2, flags=0x01)
	(d / "GEO002.DAT").write_bytes(g.build())
	with pytest.raises(pee.Refusal, match="not a one-line message"):
		_apply(tmp_path, [enc(tmp_path, por=(2, 1), intro=PLANE_MSG, replaces=True)], design=d)


def test_off_grid_cell_refused(tmp_path):
	with pytest.raises(pee.Refusal, match="off the"):
		_apply(tmp_path, [enc(tmp_path, por=(0, 9))])


def test_event_slots_skip_used_ones(tmp_path):
	_, src, ap = _apply(tmp_path, [enc(tmp_path)])
	gs, go = Geo.parse(src), Geo.parse(ap["bytes"])
	assert gs.event(0) == go.event(0)                # the existing event is byte-identical
	assert not any(gs.event(1))                      # the new slot was empty
	assert ap["records"][0]["index"] == 1


def test_no_free_event_slot_refused(tmp_path):
	d = make_design(tmp_path)
	g = Geo.parse((d / "GEO002.DAT").read_bytes())
	for i in range(MAX_EVENTS):
		g.set_event(i, bytes([2]) + bytes(19))
	(d / "GEO002.DAT").write_bytes(g.build())
	with pytest.raises(pee.Refusal, match="no free event slot"):
		_apply(tmp_path, [enc(tmp_path)], design=d)


def test_two_encounters_get_two_slots(tmp_path):
	encs = [enc(tmp_path, eid="a-1", por=(3, 3), intro="A HUGE ROOM IS EMPTY."),
			enc(tmp_path, eid="b-1", por=(5, 5), intro="A SECOND ROOM.",
				monsters=[{"id": 1, "name": "KOBOLD", "count": 2}])]
	_, src, ap = _apply(tmp_path, encs)
	g = Geo.parse(ap["bytes"])
	assert [r["index"] for r in ap["records"]] == [1, 2]
	assert g.combat(2)["groups"] == [(1, 2)]
	assert g.cell_special(5, 5) == 3 and g.cell_special(3, 3) == 2


# ---- monsters -----------------------------------------------------------------------

def monst_record(name: bytes) -> bytes:
	"""A raw 450-byte design monster record: the name is the C string at +96."""
	rec = bytearray(450)
	rec[96:96 + len(name)] = name
	return bytes(rec)


def test_monster_resolves_from_design_file(tmp_path):
	d = make_design(tmp_path)
	(d / "MONST003.DAT").write_bytes(monst_record(b"ORC"))
	mon = pee.resolve_monsters(pee.validate_manifest(manifest([enc(tmp_path)])), d, None)
	row = mon["rows"][3]
	assert row["status"] == "pass" and row["source"] == "design MONST003.DAT"


def test_monster_name_mismatch_in_design_is_refused(tmp_path):
	d = make_design(tmp_path)
	(d / "MONST003.DAT").write_bytes(monst_record(b"GOBLIN"))
	with pytest.raises(pee.Refusal, match="GOBLIN"):
		pee.resolve_monsters(pee.validate_manifest(manifest([enc(tmp_path)])), d, None)


def test_monster_not_claimed_without_a_bank(tmp_path):
	d = make_design(tmp_path)
	mon = pee.resolve_monsters(pee.validate_manifest(manifest([enc(tmp_path)])), d, None)
	assert mon["rows"][3]["status"] == "not-claimed"
	assert mon["bank"] is None


def test_install_without_bank_is_refused(tmp_path):
	d = make_design(tmp_path)
	inst = tmp_path / "empty-install"
	inst.mkdir()
	with pytest.raises(pee.Refusal, match="MONST.GLB"):
		pee.resolve_monsters(pee.validate_manifest(manifest([enc(tmp_path)])), d, inst)


# ---- end to end and verification ------------------------------------------------------

def test_run_writes_a_verified_copy(tmp_path):
	d = make_design(tmp_path)
	o = out_dir(tmp_path)
	man = tmp_path / "m.json"
	man.write_text(json.dumps(manifest([enc(tmp_path)])), encoding="utf-8")
	doc = pee.run(d, o, area=2, manifest=man, install=None)
	assert doc["verdict"] == "pass" and doc["playable"] is False
	assert (o / "SYNTH.DSN" / "GEO002.DAT").is_file()
	assert (o / "SYNTH.DSN" / "GAME001.DAT").read_bytes() == (d / "GAME001.DAT").read_bytes()
	assert (o / pee.OUT_JSON).is_file() and (o / pee.OUT_MD).is_file()
	disk = Geo.parse((o / "SYNTH.DSN" / "GEO002.DAT").read_bytes())
	assert disk.combat(1)["groups"] == [(3, 4)]
	statuses = {c["id"]: c["status"] for c in doc["checks"]}
	assert statuses["monster-3-resolves"] == "not-claimed"
	assert all(v == "pass" for k, v in statuses.items() if not k.startswith("monster-"))
	assert doc["hooks"]["before"] == 1 and doc["hooks"]["after"] == 2


def test_report_carries_labels_and_loss_items(tmp_path):
	d = make_design(tmp_path)
	man = tmp_path / "m.json"
	man.write_text(json.dumps(manifest([enc(tmp_path, count_label="observed-lower-bound")])),
				   encoding="utf-8")
	doc = pee.run(d, out_dir(tmp_path), manifest=man, install=None)
	js = json.loads((out_dir(tmp_path) / pee.OUT_JSON).read_text(encoding="utf-8"))
	assert js["encounters"][0]["count_label"] == "observed-lower-bound"
	assert js["label"] == "hypothesis"
	md = (out_dir(tmp_path) / pee.OUT_MD).read_text(encoding="utf-8")
	assert md.startswith("# Encounter events (T12.5)")
	assert "Status: " in md
	for needle in ("Monster stats", "Positions and formation", "Surprise", "Treasure",
				   "Once-only", "Engine:"):
		assert needle in md, needle
	assert doc["loss_report"] == js["loss_report"]


def test_verify_catches_a_changed_wall(tmp_path):
	d, src, ap = _apply(tmp_path, [enc(tmp_path)])
	bad = Geo.parse(ap["bytes"])
	bad.set_cell(3, 3, walls=(0x77, 0, 0, 0x22), special=2, zone=1)
	checks = pee.verify(src, bad.build(), ap, {"rows": {3: {"status": "pass", "detail": "x"}}},
						{"t-1": "A HUGE ROOM IS EMPTY."})
	status = {c["id"]: c["status"] for c in checks}
	assert status["walls-unchanged"] == "fail"


def test_verify_catches_an_overwritten_event(tmp_path):
	d, src, ap = _apply(tmp_path, [enc(tmp_path)])
	bad = Geo.parse(ap["bytes"])
	bad.set_event(0, bytes([2]) + bytes(19))      # rewrite the existing message slot
	checks = pee.verify(src, bad.build(), ap, {"rows": {3: {"status": "pass", "detail": "x"}}},
						{"t-1": "A HUGE ROOM IS EMPTY."})
	assert {c["id"]: c["status"] for c in checks}["events-preserved"] == "fail"


def test_cli_exit_codes(tmp_path, capsys):
	d = make_design(tmp_path)
	man = tmp_path / "m.json"
	man.write_text(json.dumps(manifest([enc(tmp_path)])), encoding="utf-8")
	rc = pee.main(["--design", str(d), "--out", str(out_dir(tmp_path, "cli")),
				   "--manifest", str(man)])
	assert rc == 0
	assert "verdict pass" in capsys.readouterr().out
	rc = pee.main(["--design", str(d), "--out", str(out_dir(tmp_path, "cli")),
				   "--manifest", str(man)])
	assert rc == 2                                  # not empty: refused, nothing written


def test_cli_refuses_missing_manifest_with_code_2(tmp_path, capsys):
	d = make_design(tmp_path)
	rc = pee.main(["--design", str(d), "--out", str(out_dir(tmp_path, "c2")),
				   "--manifest", str(tmp_path / "absent.json")])
	assert rc == 2
	assert "REFUSED" in capsys.readouterr().err


# ---- real data (skipped without the observed design and the PoR install) ---------------

needs_real = pytest.mark.skipif(
	not (OBSERVED / "GEO002.DAT").is_file() or not os.environ.get("OPENUA_POR_INSTALL"),
	reason="needs data/work/por-observed-events design and OPENUA_POR_INSTALL")


@needs_real
def test_real_design_gets_orc_and_kobold_events(tmp_path):
	o = out_dir(tmp_path, "real")
	doc = pee.run(OBSERVED, o, area=2, manifest=None, install=None)
	assert doc["verdict"] == "pass"
	g = Geo.parse((o / OBSERVED.name / "GEO002.DAT").read_bytes())
	orc, kob = doc["encounters"]
	assert g.cell_special(0, 11) == orc["hook"] and g.cell_special(0, 7) == kob["hook"]
	assert g.combat(orc["index"])["groups"] == [(3, 4)]
	assert g.combat(kob["index"])["groups"] == [(1, 12)]
	# the other value-129 cells keep the observed message (6 cells in all, one replaced)
	assert sum(1 for c in range(g.width) for r in range(g.height)
			   if g.cell_special(c, r) == 3) == 5
	assert doc["hooks"]["before"] == doc["hooks"]["after"] == 141


@needs_real
@pytest.mark.skipif(not (FRUA_INSTALL / pee.ec.ROOT_MONST_REL).is_file(),
					reason="needs the FRUA install's DISK2/MONST.GLB")
def test_real_monsters_resolve_from_the_bank(tmp_path):
	doc = pee.run(OBSERVED, out_dir(tmp_path, "real-bank"), area=2, manifest=None,
				  install=FRUA_INSTALL)
	names = {m["id"]: m["resolved_name"] for m in doc["monsters"]}
	assert names == {3: "ORC", 1: "KOBOLD"}
	assert all(m["status"] == "pass" for m in doc["monsters"])


# ---- T12.21: one combat event on several cells (also_por_cells), and the slice manifest ----------

def enc_multi(tmp: Path, *, also, por=(3, 3), intro="A HUGE ROOM IS EMPTY.", replaces=False,
			  eid="m-1"):
	e = enc(tmp, eid=eid, por=por, intro=intro, replaces=replaces)
	e["also_por_cells"] = [list(c) for c in also]
	return e


def _two_hook_design(tmp: Path, *, second_text=None, name="TWO.DSN"):
	"""make_design's area (8x8, message event 0 on PoR (2,1) = FRUA (1,2)), plus a second hook of
	event 0 on PoR (1,4) = FRUA (4,1). With second_text, that second hook is a different message
	(event 1 holds second_text) instead."""
	g = Geo.blank(8, 8)
	strings = [""] * 400
	strings[0] = PLANE_MSG
	if second_text is not None:
		strings[1] = second_text
	g.strg_write(strings)
	g.set_message(0, text_ids=[1])
	if second_text is not None:
		g.set_message(1, text_ids=[2])
	g.set_cell(1, 2, walls=(0x10, 0x21, 0x30, 0x40), special=1, zone=2, flags=0x01)
	hook_ev = 2 if second_text is not None else 1
	g.set_cell(4, 1, walls=(0, 0, 0, 0), special=hook_ev, zone=0, flags=0)
	d = tmp / name
	d.mkdir(parents=True)
	(d / "GEO002.DAT").write_bytes(g.build())
	(d / "GAME001.DAT").write_bytes(b"GAME" * 97)
	return d


def test_also_por_cells_hook_one_combat_event_on_every_listed_cell(tmp_path):
	encs = [enc_multi(tmp_path, por=(3, 3), also=[(5, 5), (6, 6)])]
	_, src, ap = _apply(tmp_path, encs)
	g = Geo.parse(ap["bytes"])
	rec = ap["records"][0]
	assert rec["frua_cells"] == [[3, 3], [5, 5], [6, 6]]
	assert rec["por_cells"] == [[3, 3], [5, 5], [6, 6]]
	assert [g.cell_special(c, r) for c, r in rec["frua_cells"]] == [rec["hook"]] * 3
	assert rec["index"] == 1 and rec["hook"] == 2          # one event, one slot
	assert g.combat(1)["groups"] == [(3, 4)]
	assert rec["replaced_hooks"] == [] and rec["replaced"] is None


def test_also_por_cells_replace_each_message_hook_on_its_own_cell(tmp_path):
	d = _two_hook_design(tmp_path)
	encs = [enc_multi(tmp_path, por=(2, 1), also=[(1, 4)], intro=PLANE_MSG, replaces=True)]
	_, src, ap = _apply(tmp_path, encs, design=d)
	rec = ap["records"][0]
	assert [h["frua_cell"] for h in rec["replaced_hooks"]] == [[1, 2], [4, 1]]
	assert all(h["event"] == 0 for h in rec["replaced_hooks"])
	assert rec["replaced"] == rec["replaced_hooks"][0]     # the first one, for compatibility
	assert ap["still_hooked"] == {0: 0}                    # the message fires on no cell now
	g = Geo.parse(ap["bytes"])
	assert g.event(0) == Geo.parse(src).event(0) and g.event_info(0)["type"] == 2


def test_also_por_cell_hooked_by_another_message_is_refused(tmp_path):
	d = _two_hook_design(tmp_path, second_text="ANOTHER TEXT.")
	encs = [enc_multi(tmp_path, por=(2, 1), also=[(1, 4)], intro=PLANE_MSG, replaces=True)]
	with pytest.raises(pee.Refusal, match="not the intro text"):
		_apply(tmp_path, encs, design=d)


def test_also_por_cell_hooked_by_the_intro_message_needs_the_replace_flag(tmp_path):
	d = _two_hook_design(tmp_path)
	encs = [enc_multi(tmp_path, por=(2, 1), also=[(1, 4)], intro=PLANE_MSG, replaces=False)]
	with pytest.raises(pee.Refusal, match="replaces_message_hook"):
		_apply(tmp_path, encs, design=d)


@pytest.mark.parametrize("also, word", [
	("x", "also_por_cells"),
	([[3]], "also_por_cells"),
	([[3, 300]], "also_por_cells"),
	([[3, 3]], "listed twice"),
])
def test_also_por_cells_refuses_a_bad_list(tmp_path, also, word):
	man = manifest([enc_multi(tmp_path, por=(3, 3), also=[])])
	man["encounters"][0]["also_por_cells"] = also
	with pytest.raises(pee.Refusal) as exc:
		pee.validate_manifest(man)
	assert word in str(exc.value)


def test_also_por_cells_cannot_reuse_another_encounters_cell(tmp_path):
	a = enc_multi(tmp_path, por=(3, 3), also=[(5, 5)], eid="a-1")
	b = enc_multi(tmp_path, por=(5, 5), also=[], eid="b-1")
	with pytest.raises(pee.Refusal, match="used by another"):
		pee.validate_manifest(manifest([a, b]))


def test_unknown_key_is_still_refused_with_the_optional_key_present(tmp_path):
	e = enc_multi(tmp_path, por=(3, 3), also=[(5, 5)])
	e["extra_key"] = 1
	with pytest.raises(pee.Refusal, match="keys"):
		pee.validate_manifest(manifest([e]))


def test_slice_manifest_hooks_the_orc_on_all_six_value_129_cells():
	encs = pee.validate_manifest(pee.SLICE_MANIFEST)
	by_id = {e["id"]: e for e in encs}
	assert set(by_id) == {"orc-129", "kobold-134-7-0"}
	orc = by_id["orc-129"]
	cells = {tuple(c) for c in pee.encounter_cells(orc)}
	assert cells == {(13, 1), (11, 0), (12, 0), (13, 0), (11, 1), (12, 1)}
	assert orc["plane2_value"] == 129 and orc["replaces_message_hook"] is True
	assert orc["monsters"] == [{"id": 3, "name": "ORC", "count": 4}]
	assert by_id["kobold-134-7-0"]["por_cell"] == [7, 0]
	assert "also_por_cells" not in by_id["kobold-134-7-0"]


def test_default_manifest_is_unchanged_by_the_slice_manifest():
	encs = pee.validate_manifest(pee.DEFAULT_MANIFEST)
	orc = next(e for e in encs if e["id"] == "orc-129-11-0")
	assert orc["por_cell"] == [11, 0] and "also_por_cells" not in orc
	assert pee.DEFAULT_MANIFEST is not pee.SLICE_MANIFEST


def test_slice_manifest_applies_to_a_16_by_16_area(tmp_path):
	g = Geo.blank(16, 16)
	(tmp_path / "d").mkdir()
	src = g.build()
	ap = pee.apply_encounters(src, pee.validate_manifest(pee.SLICE_MANIFEST))
	out = Geo.parse(ap["bytes"])
	orc, kob = ap["records"]
	assert len(orc["frua_cells"]) == 6 and len(kob["frua_cells"]) == 1
	for col, row in orc["frua_cells"]:
		assert out.cell_special(col, row) == orc["hook"]
	assert out.cell_special(*kob["frua_cells"][0]) == kob["hook"]
	assert orc["hook"] != kob["hook"]


def test_loss_report_names_random_encounters_and_the_multi_cell_limits(tmp_path):
	encs = [enc_multi(tmp_path, por=(3, 3), also=[(5, 5)], eid="m-1")]
	recs = [{"id": "m-1", "index": 1, "groups": [(3, 4)], "text_id": 1, "string_added": False,
			 "string_slot": 0, "por_cells": [[3, 3], [5, 5]], "frua_cells": [[3, 3], [5, 5]],
			 "facing": 0, "plane2_value": 129, "intro_text": "A HUGE ROOM IS EMPTY.",
			 "count_label": "hypothesis", "monsters": [], "hook": 2,
			 "replaced": None, "replaced_hooks": []}]
	mon = {"rows": {3: {"status": "pass", "detail": "ok"}}}
	lines = pee.loss_lines(encs, recs, mon)
	text = "\n".join(lines)
	assert "Random encounters: observed on plane-2 value 0 cells (goblins, kobolds); not converted" in text
	assert "trigger, odds and monster lists not established" in text
	assert "One combat event on 2 cells" in text and "hypothesis" in text
	assert "Repeated fights: the event fires on each of its 2 cells on every entry" in text
	assert "once-only bit is left off" in text
