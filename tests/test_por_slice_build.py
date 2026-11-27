"""Tests for tools/por_slice_build.py (T12.10: the M4 vertical slice in one design; T12.18: the New
Phlan message events on area 11 as a stage).

Synthetic by default: the module stage is a synthetic folder handed in through run_slice's
module_stage seam, and the New Phlan stage is a synthetic runner handed in through newphlan_runner
(it stands in for por_newphlan_events.run, which needs the install's ECL3/GEO3 to decode texts), so
no install is read. The real-data test at the end needs OPENUA_POR_INSTALL (the Pool of Radiance
folder); it is skipped without it. Everything is written under a folder named `data` inside
pytest's tmp_path. No process is started, and nothing is written under the repository or an install.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_slice_build as psb  # noqa: E402
import por_encounter_events as pe  # noqa: E402
import por_game001 as pg  # noqa: E402
import por_observed_events as oe  # noqa: E402
import por_game_module as pgm  # noqa: E402
import por_text_event as ptxt  # noqa: E402
import por_transition_events as pte  # noqa: E402
from geo import Geo, MAX_EVENTS  # noqa: E402

PASS = psb.PASS
FAIL = psb.FAIL
REAL_ENV = os.environ.get("OPENUA_POR_INSTALL")
NPH_TEXT = "NEW PHLAN TEXT"
NPH_CELL = (8, 9)                # PoR (x, y): FRUA (col 9, row 8) on area 11
GEO11 = psb.GEO_AREA_NAME
GEO10 = psb.GEO_START_NAME


# ---- synthetic module stage and New Phlan stand-in -----------------------------------

def _game001(area: int = 10, entry: int = 1) -> bytes:
	raw = bytearray(pg.GAME_SIZE)
	title = b"SYNTH"
	raw[0:len(title)] = title
	raw[pg.OFF_AREA] = area
	raw[pg.OFF_ENTRY] = entry
	return bytes(raw)


def make_module_folder(tmp: Path, name: str = "module") -> Path:
	"""A module-stage-like design: GAME001, GEO010 (the start, entry (row 15, col 4) facing W),
	GEO011 (the gateway's far side) and GEO005 (untouched). Blank open maps, no hooks."""
	d = tmp / "data" / "synth" / name / "PORGAME.DSN"
	d.mkdir(parents=True)
	g10 = Geo.blank(16, 16)
	g10.set_entry_point(0, row=15, col=4, facing=6)
	(d / "GAME001.DAT").write_bytes(_game001())
	(d / "GEO010.DAT").write_bytes(g10.build())
	(d / "GEO011.DAT").write_bytes(Geo.blank(16, 16).build())
	(d / "GEO005.DAT").write_bytes(Geo.blank(8, 8).build())
	return d


def module_stage(folder: Path) -> dict:
	return {"folder": folder, "verdict": PASS, "checks": [], "rows": [], "observed": None,
			"wall": None}


def synth_newphlan(design: Path, out: Path) -> dict:
	"""Stands in for por_newphlan_events.run: writes a copy of the design into out/<design name>
	with one message event on area 11, hooked on PoR NPH_CELL, and returns the tool's shape."""
	out.mkdir(parents=True, exist_ok=False)
	dst = out / design.name
	dst.mkdir()
	src = _read(design)
	new, ev, s_idx = oe.write_event(src[GEO11], NPH_TEXT, [NPH_CELL])
	for name, data in src.items():
		(dst / name).write_bytes(new if name == GEO11 else data)
	return {"verdict": PASS, "checks": [], "loss": ["synthetic New Phlan run"],
			"events": [{"index": ev, "string_index": s_idx, "text_id": s_idx + 1, "string": NPH_TEXT,
						"por_cells": [list(NPH_CELL)],
						"frua_cells": [[NPH_CELL[1], NPH_CELL[0]]]}]}


def failing_newphlan(design: Path, out: Path) -> dict:
	"""A New Phlan stand-in that fails its own checks: it creates its stage folder, writes no design."""
	out.mkdir(parents=True, exist_ok=False)
	return {"verdict": FAIL, "checks": [{"id": "forced-nph", "status": FAIL, "detail": "test"}],
			"loss": [], "events": []}


def fake_runs(tmp: Path) -> Path:
	"""A transition live runs folder that exists (the stand-in runner never reads it)."""
	d = tmp / "data" / "synth" / "runs"
	d.mkdir(parents=True, exist_ok=True)
	return d


def run_synthetic(tmp: Path, name: str = "run", *, gateway: bool = True,
				  newphlan: bool = True) -> dict:
	mod = make_module_folder(tmp, "module-" + name)
	out = tmp / "data" / "synth" / name
	return psb.run_slice(tmp / "por", out, gateway=gateway, smoke=False,
						 module_stage=module_stage(mod), newphlan=newphlan,
						 newphlan_runs=fake_runs(tmp), newphlan_runner=synth_newphlan)


def _install(tmp: Path) -> Path:
	p = tmp / "por"
	p.mkdir(exist_ok=True)
	return p


def _read(folder: Path) -> dict:
	return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


# ---- refusals (before anything is written) -------------------------------------------

def test_out_outside_a_data_folder_is_refused(tmp_path):
	mod = make_module_folder(tmp_path)
	with pytest.raises(psb.SliceRefusal, match="inside a folder named 'data'"):
		psb.run_slice(_install(tmp_path), tmp_path / "slice", smoke=False,
					  module_stage=module_stage(mod), newphlan_runner=synth_newphlan,
					  newphlan_runs=fake_runs(tmp_path))
	assert not (tmp_path / "slice").exists()


def test_out_that_is_not_empty_is_refused(tmp_path):
	mod = make_module_folder(tmp_path)
	out = tmp_path / "data" / "busy"
	out.mkdir(parents=True)
	(out / "old.txt").write_bytes(b"x")
	with pytest.raises(psb.SliceRefusal, match="not empty"):
		psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
					  newphlan_runner=synth_newphlan, newphlan_runs=fake_runs(tmp_path))
	assert not (out / psb.STAGE_FINAL).exists()


def test_out_inside_the_install_is_refused(tmp_path):
	mod = make_module_folder(tmp_path)
	install = tmp_path / "data" / "por"
	install.mkdir(parents=True)
	with pytest.raises(psb.SliceRefusal, match="inside the install"):
		psb.run_slice(install, install / "out", smoke=False, module_stage=module_stage(mod),
					  newphlan_runner=synth_newphlan, newphlan_runs=fake_runs(tmp_path))


def test_missing_install_is_refused_by_main(tmp_path, capsys):
	code = psb.main(["--install", str(tmp_path / "nope"), "--out", str(tmp_path / "data" / "x")])
	assert code == 2
	assert "refused" in capsys.readouterr().err


def test_missing_newphlan_runs_is_refused_before_anything_is_written(tmp_path):
	mod = make_module_folder(tmp_path)
	out = tmp_path / "data" / "synth" / "nph-missing"
	with pytest.raises(psb.SliceRefusal, match="New Phlan runs folder is not a folder"):
		psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
					  newphlan_runs=tmp_path / "data" / "nope")
	assert not out.exists()


def test_missing_newphlan_runs_is_refused_by_main_and_no_newphlan_is_the_way_out(tmp_path, capsys):
	out = tmp_path / "data" / "synth" / "main-missing"
	code = psb.main(["--install", str(_install(tmp_path)), "--out", str(out),
					 "--newphlan-runs", str(tmp_path / "data" / "nope")])
	assert code == 2
	err = capsys.readouterr().err
	assert "refused" in err and "--no-newphlan" in err
	assert not out.exists()


def test_newphlan_runs_without_records_is_refused_before_any_stage(tmp_path):
	"""The real New Phlan run reads records.json; a runs folder without it is refused up front."""
	mod = make_module_folder(tmp_path)
	runs = tmp_path / "data" / "synth" / "empty-runs"
	runs.mkdir(parents=True)
	out = tmp_path / "data" / "synth" / "no-records"
	with pytest.raises(psb.SliceRefusal, match="not usable"):
		psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
					  newphlan_runs=runs)
	assert not out.exists()


def test_encounter_refusal_writes_no_final(tmp_path):
	"""A message hook on an encounter cell whose text is not the intro text is refused by the
	encounter tool; the slice stops there and writes no final folder."""
	mod = make_module_folder(tmp_path)
	g10 = Geo.parse((mod / "GEO010.DAT").read_bytes())
	g10.strg_write(["SOMETHING ELSE ENTIRELY"])
	g10.set_message(0, [1])
	g10.set_cell(0, 11, walls=(0, 0, 0, 0), special=1, zone=0, flags=0)
	(mod / "GEO010.DAT").write_bytes(g10.build())
	out = tmp_path / "data" / "synth" / "refused"
	with pytest.raises(pe.Refusal):
		psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
					  newphlan_runner=synth_newphlan, newphlan_runs=fake_runs(tmp_path))
	assert not (out / psb.STAGE_FINAL).exists()


def test_main_passes_the_newphlan_flags_to_run_slice(tmp_path, monkeypatch):
	seen = {}

	def fake(install, out, **kw):
		seen.update(kw)
		return {"verdict": PASS, "stages": {}, "gate": [], "final_checks": [],
				"inputs": {"newphlan": bool(kw.get("newphlan", True))},
				"final": {"written": False, "note": "test"}}

	monkeypatch.setattr(psb, "run_slice", fake)
	psb.main(["--install", str(tmp_path), "--out", str(tmp_path / "data" / "x"), "--no-newphlan",
			  "--newphlan-runs", str(tmp_path / "elsewhere")])
	assert seen["newphlan"] is False and seen["newphlan_runs"] == tmp_path / "elsewhere"
	psb.main(["--install", str(tmp_path), "--out", str(tmp_path / "data" / "y")])
	assert seen["newphlan"] is True and seen["newphlan_runs"] == psb.DEFAULT_NPH_RUNS


# ---- the arrival text layer (pure) ---------------------------------------------------

def _passage_geo() -> bytes:
	g = Geo.blank(16, 16)
	g.set_passage(0, dest_area=11, x=0, y=4, facing=2, cond_type=8, cond_param=0x02)
	return g.build()


def test_arrival_text_writes_the_string_and_the_one_based_id():
	raw = _passage_geo()
	new, info = psb.add_arrival_text(raw, 0, "gateway text")
	g = Geo.parse(new)
	assert info == {"text": "GATEWAY TEXT", "text_id": 1, "string_added": True, "string_slot": 0,
					"index": 0}
	assert g.event(0)[10:12] == bytes([1, 0])
	assert g.strg_read()[0] == "GATEWAY TEXT"
	# nothing else in the passage moved: the passage still reads as before
	pz = g.passage(0)
	assert (pz["dest_area"], pz["x"], pz["y"], pz["facing"]) == (11, 0, 4, 2)


def test_arrival_text_reuses_a_string_the_table_already_holds():
	g = Geo.parse(_passage_geo())
	g.strg_write(["SOMETHING", "GATEWAY TEXT"])
	new, info = psb.add_arrival_text(g.build(), 0, "GATEWAY TEXT")
	assert info["text_id"] == 2 and info["string_added"] is False and info["string_slot"] is None
	assert Geo.parse(new).event(0)[10] == 2


def test_arrival_text_refuses_a_slot_that_is_not_a_passage():
	g = Geo.blank(16, 16)
	g.set_message(0, [])
	with pytest.raises(psb.SliceRefusal, match="not a passage"):
		psb.add_arrival_text(g.build(), 0, "TEXT")
	with pytest.raises(psb.SliceRefusal, match="not a passage"):
		psb.add_arrival_text(Geo.blank(16, 16).build(), 3, "TEXT")


def test_arrival_text_refuses_a_passage_that_already_has_one():
	raw = _passage_geo()
	new, _ = psb.add_arrival_text(raw, 0, "TEXT")
	with pytest.raises(psb.SliceRefusal, match="already carries"):
		psb.add_arrival_text(new, 0, "OTHER")


def test_set_passage_zeroes_arrival_bytes_so_the_layer_is_the_only_writer():
	# geo.set_passage zeroes ev[10..11]; the tool's layer is therefore the only writer of them.
	g = Geo.parse(_passage_geo())
	assert g.event(0)[10:12] == bytes([0, 0])


# ---- the whole chain on synthetic areas ----------------------------------------------

def test_full_synthetic_run_passes_every_final_check(tmp_path):
	doc = run_synthetic(tmp_path)
	assert doc["verdict"] == PASS, [c for c in doc["final_checks"] if c["status"] != PASS]
	final = tmp_path / "data" / "synth" / "run" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	assert final.is_dir() and final.name == "PORSLICE.DSN"
	ids = {c["id"]: c["status"] for c in doc["final_checks"]}
	for cid in ("final-files-exact", "game001-bytes-equal-module", "game001-start-readback",
				"start-readback", "untouched-geo-equal-module", "hooks-exact",
				"hooks-overwrite-declared", "events-new-slots-only", "strg-only-added-slots",
				"encounter-combat-readback", "encounter-text-readback", "passage-readback",
				"approach-open", "arrival-no-fire", "arrival-text-only-gateway",
				"arrival-text-readback", "final-equals-previous-stage-except-gateway",
				"newphlan-events-readback", "newphlan-keeps-transition-events",
				"newphlan-stage-changes-area-11-only"):
		assert ids.get(cid) == PASS, (cid, ids.get(cid))


def test_full_synthetic_run_has_both_combat_events_and_both_passages(tmp_path):
	run_synthetic(tmp_path)
	final = tmp_path / "data" / "synth" / "run" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	g10 = Geo.parse((final / GEO10).read_bytes())
	g11 = Geo.parse((final / GEO11).read_bytes())
	# the two combat events: hooks at the encounter cells (FRUA col = PoR y, row = PoR x)
	combat = [g10.cell_special(0, 11), g10.cell_special(0, 7)]
	assert all(combat), combat
	for h in combat:
		assert g10.event_type(h - 1) == 1
	assert [g10.combat(h - 1)["groups"] for h in combat] == [[(3, 4)], [(1, 12)]]
	# the east passage: area 10 cell (col 4, row 15) -> area 11 landing (col 4, row 0)
	assert g10.cell_special(4, 15) and g10.passage(g10.cell_special(4, 15) - 1)["dest_area"] == 11
	# the west passage: area 11 cell (col 4, row 0) -> area 10 landing (col 4, row 15)
	assert g11.cell_special(4, 0) and g11.passage(g11.cell_special(4, 0) - 1)["dest_area"] == 10
	# the start, read back: row 15, col 4, facing 6 (PoR (15, 4) facing W)
	assert g10.entry_point(0) == (15, 4, 6)


def test_arrival_text_is_on_the_east_passage_and_the_west_return_only(tmp_path):
	doc = run_synthetic(tmp_path)
	gw = doc["arrival_text"]
	assert gw is not None and gw["area"] == 10 and gw["text"] == (
		"YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS. THE CITY WATCH EYES YOU SUSPICIOUSLY.")
	final = tmp_path / "data" / "synth" / "run" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	g10 = Geo.parse((final / GEO10).read_bytes())
	ev = g10.event(gw["index"])
	assert ev[10] | (ev[11] << 8) == gw["text_id"]
	assert g10.strg_read()[gw["text_id"] - 1] == gw["text"]
	# T12.21: the west return carries the slums text, in area 11's own table (its source area).
	ret = doc["arrival_text_return"]
	assert ret["area"] == 11 and ret["text"] == "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN."
	g11 = Geo.parse((final / GEO11).read_bytes())
	assert g11.event(ret["index"])[10] | (g11.event(ret["index"])[11] << 8) == ret["text_id"]
	assert g11.strg_read()[ret["text_id"] - 1] == ret["text"]
	# no other passage carries an arrival text id
	assert [i for i in range(MAX_EVENTS) if g10.event_type(i) == pte.PASSAGE_TYPE
			and g10.event(i)[10:12] != bytes([0, 0]) and i != gw["index"]] == []


def test_no_gateway_leaves_arrival_bytes_zero(tmp_path):
	doc = run_synthetic(tmp_path, "nogw", gateway=False)
	assert doc["verdict"] == PASS
	assert doc["arrival_text"] is None
	final = tmp_path / "data" / "synth" / "nogw" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	g10 = Geo.parse((final / GEO10).read_bytes())
	for i in range(MAX_EVENTS):
		if g10.event_type(i) == pte.PASSAGE_TYPE:
			assert g10.event(i)[10:12] == bytes([0, 0])
	statuses = {c["id"]: c["status"] for c in doc["final_checks"]}
	assert statuses["arrival-text-readback"] == psb.NOT_CLAIMED


def test_new_phlan_event_is_written_on_area_11_and_nothing_else_changes(tmp_path):
	run_synthetic(tmp_path, "with")
	run_synthetic(tmp_path, "without", newphlan=False)
	with_dir = tmp_path / "data" / "synth" / "with" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	without_dir = tmp_path / "data" / "synth" / "without" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	fw, fo = _read(with_dir), _read(without_dir)
	assert sorted(fw) == sorted(fo)
	# GEO010 is byte-identical to the --no-newphlan build (the New Phlan stage does not touch area 10)
	assert fw[GEO10] == fo[GEO10]
	# the only other difference is area 11, and it holds exactly the one New Phlan message event
	assert [n for n in fw if fw[n] != fo[n]] == [GEO11]
	nph = _newphlan_of(fw)
	assert len(nph["events"]) == 1 and nph["events"][0]["string"] == NPH_TEXT
	assert nph["events"][0]["frua_cells"] == [[NPH_CELL[1], NPH_CELL[0]]]
	assert not _newphlan_of(fo)["events"]


def test_no_newphlan_skips_the_stage_and_needs_no_runs_folder(tmp_path):
	mod = make_module_folder(tmp_path)
	out = tmp_path / "data" / "synth" / "skipped"
	doc = psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
						newphlan=False, newphlan_runs=tmp_path / "data" / "absent")
	assert doc["verdict"] == PASS
	assert psb.STAGE_NPH not in doc["stages"]
	assert doc["loss_nph"] is None
	ids = {c["id"] for c in doc["final_checks"]}
	assert "newphlan-stage-changes-area-11-only" not in ids
	assert "Not written (--no-newphlan)" in (out / psb.LOSS_MD).read_text(encoding="utf-8")
	assert "skipped" in (out / psb.REPORT_MD).read_text(encoding="utf-8")


def test_failed_new_phlan_stage_writes_no_final(tmp_path):
	mod = make_module_folder(tmp_path)
	out = tmp_path / "data" / "synth" / "nph-fail"
	doc = psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
						newphlan_runs=fake_runs(tmp_path), newphlan_runner=failing_newphlan)
	assert doc["verdict"] == FAIL
	assert doc["stages"][psb.STAGE_NPH]["verdict"] == FAIL
	assert "forced-nph" in doc["stages"][psb.STAGE_NPH]["detail"]
	assert doc["final"]["written"] is False and "not built" in doc["final"]["note"]
	assert not (out / psb.STAGE_FINAL / psb.FINAL_FOLDER).exists()
	assert (out / psb.STAGE_NPH).is_dir()          # the stage folder is kept for diagnosis


def test_run_is_deterministic_on_the_final_bytes(tmp_path):
	a = run_synthetic(tmp_path, "one")
	b = run_synthetic(tmp_path, "two")
	fa = tmp_path / "data" / "synth" / "one" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	fb = tmp_path / "data" / "synth" / "two" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	assert _read(fa) == _read(fb)
	assert a["final"]["files"] == b["final"]["files"]
	ja = (tmp_path / "data" / "synth" / "one" / psb.REPORT_JSON).read_text(encoding="utf-8")
	jb = (tmp_path / "data" / "synth" / "two" / psb.REPORT_JSON).read_text(encoding="utf-8")
	assert ja == jb


def test_gate_table_names_every_row_and_keeps_runtime_not_run(tmp_path):
	doc = run_synthetic(tmp_path)
	names = [r["gate"] for r in doc["gate"]]
	assert names == ["geometry", "wall art", "text", "encounter", "transition", "GAME001 start",
					 "runtime view"]
	runtime = doc["gate"][-1]
	assert runtime["status"] == psb.RUNTIME
	assert doc["playable"] is False and doc["tier_c"] == psb.RUNTIME
	assert all(r["label"] for r in doc["gate"])
	text = [r for r in doc["gate"] if r["gate"] == "text"][0]
	assert text["status"] == PASS and "newphlan-events-readback" in text["evidence"]


def test_report_files_are_written_next_to_the_final_folder(tmp_path):
	run_synthetic(tmp_path)
	out = tmp_path / "data" / "synth" / "run"
	for name in (psb.REPORT_JSON, psb.REPORT_MD, psb.LOSS_MD):
		assert (out / name).is_file(), name
	assert "runtime view" in (out / psb.REPORT_MD).read_text(encoding="utf-8")
	loss = (out / psb.LOSS_MD).read_text(encoding="utf-8")
	assert "Arrival text" in loss and "Encounter events" in loss and "Transition events" in loss
	assert "New Phlan events" in loss and "synthetic New Phlan run" in loss
	stages = (out / psb.REPORT_MD).read_text(encoding="utf-8")
	assert "| newphlan | pass |" in stages


# ---- tamper detection on the final bytes ---------------------------------------------

def _final_inputs(tmp: Path):
	"""The clean run's final bytes and the records the tools returned (read back from disk)."""
	run_synthetic(tmp)
	out = tmp / "data" / "synth" / "run"
	final = out / psb.STAGE_FINAL / psb.FINAL_FOLDER
	module = _read(tmp / "data" / "synth" / "module-run" / "PORGAME.DSN")
	enc = json.loads((out / psb.STAGE_ENC / "encounter-events.json")
					 .read_text(encoding="utf-8"))["encounters"]
	tr = json.loads((out / psb.STAGE_TR / "transition-events.json")
					.read_text(encoding="utf-8"))["transitions"]
	trf = _read(out / psb.STAGE_TR / "PORGAME.DSN")
	clean = _read(final)
	return clean, module, enc, tr, _newphlan_of(clean), trf


def _newphlan_of(final: dict) -> dict:
	"""The New Phlan events as the final bytes hold them (read back, not assumed)."""
	g = Geo.parse(final[GEO11])
	strings = g.strg_read()
	events = []
	for i in range(MAX_EVENTS):
		if g.event_type(i) == ptxt.EVENT_MESSAGE and any(g.event(i)):
			tid = g.message(i)["lines"][0]
			cells = [[c, r] for c in range(g.width) for r in range(g.height)
					 if g.cell_special(c, r) == i + 1]
			events.append({"index": i, "string_index": tid - 1, "text_id": tid,
						   "string": strings[tid - 1], "frua_cells": cells})
	return {"events": events}


def _gateway_of(clean: dict, tr: list) -> dict:
	"""The gateway's fields as the final bytes hold them (the test reads them back, it does not
	assume them): the verifier is then asked about every other layer."""
	idx = [t["index"] for t in tr if t["src_area"] == 10 and t["step"] == "E"][0]
	g10 = Geo.parse(clean[GEO10])
	tid = g10.event(idx)[10] | (g10.event(idx)[11] << 8)
	return {"area": 10, "index": idx, "text": g10.strg_read()[tid - 1], "text_id": tid,
			"string_added": True, "string_slot": tid - 1}


def _return_of(clean: dict, tr: list) -> dict:
	"""The west return's fields as the final bytes hold them (T12.21), read back the same way."""
	idx = [t["index"] for t in tr if t["src_area"] == 11 and t["step"] == "W"][0]
	g11 = Geo.parse(clean[GEO11])
	tid = g11.event(idx)[10] | (g11.event(idx)[11] << 8)
	return {"area": 11, "index": idx, "text": g11.strg_read()[tid - 1], "text_id": tid,
			"string_added": True, "string_slot": tid - 1}


def _verify(final_files, module, enc, tr, nph, trf=None):
	gw = _gateway_of(final_files, tr)
	ret = _return_of(final_files, tr)
	return psb.verify_final(final_files, module, enc_area=10, enc=enc, tr=tr, gateway=gw,
							returns=ret, observed=None, walls=None, newphlan=nph,
							transition_files=trf)


def test_clean_final_bytes_verify_then_each_tamper_is_caught(tmp_path):
	clean, module, enc, tr, nph, trf = _final_inputs(tmp_path)
	checks = _verify(clean, module, enc, tr, nph, trf)
	assert all(c["status"] in (PASS, psb.NOT_CLAIMED) for c in checks), checks
	got = {c["id"]: c["status"] for c in checks}
	assert got["newphlan-events-readback"] == PASS and got["newphlan-keeps-transition-events"] == PASS

	# (a) a wall nibble changed in area 11
	bad = dict(clean)
	g11 = Geo.parse(bad[GEO11])
	walls = bytearray(g11.cell(3, 3))
	walls[0] ^= 0x10
	g11.set_cell(3, 3, walls=tuple(walls[0:4]), special=g11.cell_special(3, 3),
				 zone=g11.cell_zone(3, 3), flags=walls[5])
	bad[GEO11] = g11.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["walls-zone-flags-equal-module"] == FAIL

	# (b) an undeclared hook in area 10
	bad = dict(clean)
	g10 = Geo.parse(bad[GEO10])
	g10.set_cell(9, 9, walls=(0, 0, 0, 0), special=1, zone=0, flags=0)
	bad[GEO10] = g10.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["hooks-exact"] == FAIL

	# (c) an extra event slot filled
	bad = dict(clean)
	g10 = Geo.parse(bad[GEO10])
	g10.set_event(MAX_EVENTS - 1, bytes([2]) + bytes(19))
	bad[GEO10] = g10.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["events-new-slots-only"] == FAIL

	# (d) a string slot changed that no tool added
	bad = dict(clean)
	g10 = Geo.parse(bad[GEO10])
	strings = g10.strg_read()
	strings[399] = "EDITED"
	g10.strg_write(strings)
	bad[GEO10] = g10.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["strg-only-added-slots"] == FAIL

	# (e) the start moved
	bad = dict(clean)
	g10 = Geo.parse(bad[GEO10])
	g10.set_entry_point(0, row=15, col=5, facing=6)
	bad[GEO10] = g10.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["start-readback"] == FAIL

	# (f) the New Phlan event's hook removed on area 11 (the recorded event still says it is there)
	bad = dict(clean)
	g11 = Geo.parse(bad[GEO11])
	w = bytes(g11.cell(NPH_CELL[1], NPH_CELL[0]))
	g11.set_cell(NPH_CELL[1], NPH_CELL[0], walls=tuple(w[0:4]), special=0,
				 zone=g11.cell_zone(NPH_CELL[1], NPH_CELL[0]), flags=w[5])
	bad[GEO11] = g11.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["newphlan-events-readback"] == FAIL

	# (g) the transition stage's passage event on area 11 changed by the New Phlan stage
	bad = dict(clean)
	g11 = Geo.parse(bad[GEO11])
	ev = bytearray(g11.event(0))
	ev[4] ^= 1
	g11.set_event(0, bytes(ev))
	bad[GEO11] = g11.build()
	got = {c["id"]: c["status"] for c in _verify(bad, module, enc, tr, nph, trf)}
	assert got["newphlan-keeps-transition-events"] == FAIL


def test_failed_final_check_removes_the_final_folder(tmp_path, monkeypatch):
	mod = make_module_folder(tmp_path)

	def failing(*_a, **_k):
		return [{"id": "forced", "status": FAIL, "detail": "test", "area": None}]

	monkeypatch.setattr(psb, "verify_final", failing)
	out = tmp_path / "data" / "synth" / "failed"
	doc = psb.run_slice(_install(tmp_path), out, smoke=False, module_stage=module_stage(mod),
						newphlan_runs=fake_runs(tmp_path), newphlan_runner=synth_newphlan)
	assert doc["verdict"] == FAIL
	assert not (out / psb.STAGE_FINAL / psb.FINAL_FOLDER).exists()
	assert not (out / psb.STAGE_FINAL).exists()
	assert (out / psb.REPORT_JSON).is_file()          # the report says why
	assert doc["final"]["written"] is False


def test_gate_row_status_fails_when_any_check_fails():
	checks = [{"id": "walls-mapped", "status": PASS, "detail": "", "area": 10},
			  {"id": "final-walls-mapped", "status": FAIL, "detail": "", "area": None}]
	rows = psb.gate_table(checks, [], [])
	wall = [r for r in rows if r["gate"] == "wall art"][0]
	assert wall["status"] == FAIL and "final-walls-mapped" in wall["evidence"]


# ---- real data (skipped without the Pool of Radiance install) ------------------------

@pytest.mark.skipif(not REAL_ENV, reason="OPENUA_POR_INSTALL is not set")
def test_real_install_builds_and_passes(tmp_path):
	install = Path(REAL_ENV)
	out = tmp_path / "data" / "real" / "run"
	code = psb.main(["--install", str(install), "--out", str(out)])
	assert code == 0
	doc = json.loads((out / psb.REPORT_JSON).read_text(encoding="utf-8"))
	assert doc["verdict"] == PASS and doc["final"]["written"] is True
	assert doc["playable"] is False and doc["runtime_view"] == psb.RUNTIME
	assert doc["stages"][psb.STAGE_NPH]["verdict"] == PASS
	ids = {c["id"]: c["status"] for c in doc["final_checks"]}
	assert ids["newphlan-events-readback"] == PASS
	assert ids["newphlan-stage-changes-area-11-only"] == PASS


def test_combined_loss_does_not_say_the_gateway_text_is_missing(tmp_path):
	doc = run_synthetic(tmp_path, "loss")
	loss = (tmp_path / "data" / "synth" / "loss" / psb.LOSS_MD).read_text(encoding="utf-8")
	gw = doc["arrival_text"]["passage"]
	assert "Observed text not reproduced (%s)" % gw not in loss
	assert "Observed text not reproduced (%s)" % doc["arrival_text_return"]["passage"] not in loss
	assert "corrected by this slice" in loss
	assert "Slums text, corrected by this slice" in loss
	assert "the slums text is the west return's arrival text" in loss


def test_not_claimed_is_never_counted_as_a_pass():
	checks = [{"id": "start-readback", "status": PASS, "detail": "", "area": 10},
			  {"id": "start-readback", "status": psb.NOT_CLAIMED, "detail": "", "area": 5}]
	st, detail = psb._status_of(checks, {"start-readback"}, area=(10,))
	assert st == PASS and "1 check(s)" in detail
	st, _ = psb._status_of(checks, {"start-readback"}, area=(5,))
	assert st == psb.NOT_CLAIMED
	st, _ = psb._status_of(checks, {"absent-id"})
	assert st == psb.NOT_CLAIMED


# ---- T12.21: the corrected design (value 128 has no hook; orc on every 129 cell; slums on return) ---

def test_return_record_is_the_slums_passage_and_refuses_without_its_text():
	tr_doc = {"transitions": [
		{"id": psb.GATEWAY_ID, "observed_text": "GATEWAY", "index": 19, "src_area": 10},
		{"id": psb.RETURN_ID, "observed_text": "YOU HAVE ENTERED", "index": 0, "src_area": 11}]}
	assert psb.return_record(tr_doc)["src_area"] == 11
	tr_doc["transitions"][1]["observed_text"] = ""
	with pytest.raises(psb.SliceRefusal):
		psb.return_record(tr_doc)
	with pytest.raises(psb.SliceRefusal):
		psb.return_record({"transitions": [tr_doc["transitions"][0]]})


def test_slice_orc_fight_is_one_combat_event_on_all_six_value_129_cells(tmp_path):
	_final_inputs(tmp_path)
	out = tmp_path / "data" / "synth" / "run" / psb.STAGE_ENC / "encounter-events.json"
	enc = {e["id"]: e for e in json.loads(out.read_text(encoding="utf-8"))["encounters"]}
	orc = enc[psb.ENCOUNTER_ORC_ID]
	assert len(orc["frua_cells"]) == 6 and orc["por_cells"][0] == [13, 1]
	assert sorted(map(tuple, orc["por_cells"])) == sorted(
		[(11, 0), (12, 0), (13, 0), (11, 1), (12, 1), (13, 1)])
	final = tmp_path / "data" / "synth" / "run" / psb.STAGE_FINAL / psb.FINAL_FOLDER
	g10 = Geo.parse((final / GEO10).read_bytes())
	for col, row in orc["frua_cells"]:
		assert g10.cell_special(col, row) == orc["hook"]
	assert g10.event_type(orc["index"]) in (1, 33)
	kob = enc[psb.ENCOUNTER_KOBOLD_ID]
	assert kob["frua_cells"] == [[0, 7]] and kob["replaced"] is None   # blank synthetic map: nothing hooked


def test_area_entry_cell_with_a_hook_in_the_final_fails_the_check(tmp_path):
	clean, module, enc, tr, nph, trf = _final_inputs(tmp_path)
	obs = {10: {"events": [], "not_converted": [
		{"value": 128, "reason": pgm.R_AREA_ENTRY, "cells": 1, "cells_por": [[14, 0]]}]}}
	gw, ret = _gateway_of(clean, tr), _return_of(clean, tr)

	def run(files):
		return psb.verify_final(files, module, enc_area=10, enc=enc, tr=tr, gateway=gw,
								returns=ret, observed=obs, walls=None, newphlan=nph,
								transition_files=trf)

	def status(checks, cid):
		return [c["status"] for c in checks if c["id"] == cid]

	assert status(run(clean), "area-entry-unhooked") == [PASS]
	g10 = Geo.parse(clean[GEO10])
	c6 = g10.cell(0, 14)                       # PoR (14, 0): FRUA (col 0, row 14)
	g10.set_cell(0, 14, walls=tuple(c6[0:4]), special=5, zone=g10.cell_zone(0, 14), flags=c6[5])
	hooked = dict(clean)
	hooked[GEO10] = g10.build()
	assert status(run(hooked), "area-entry-unhooked") == [FAIL]


def test_area_entry_check_is_absent_without_area_entry_values(tmp_path):
	clean, module, enc, tr, nph, trf = _final_inputs(tmp_path)
	checks = _verify(clean, module, enc, tr, nph, trf)
	assert [c["status"] for c in checks if c["id"] == "area-entry-unhooked"] == [psb.NOT_CLAIMED]
	assert psb.SLICE_AREA_ENTRY_VALUES == (128,)
