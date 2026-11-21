"""Tests for tools/por_text_event.py (Tier A: one text event on one design area).

Synthetic inputs only, except the one real-install test, which skips unless the
retail Pool of Radiance install and data/work/por-to-frua/area2-b20 are present.
The design comes from tools/por_to_frua.py (via test_por_to_frua's install), the
ECL block and 6-bit encoder from test_por_ram_text_diff, and the gate JSON is
written in the test. Every output goes under a folder named `data`, as the tool
requires. Nothing is written under the repository or the install.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import geo as G  # noqa: E402
import por_dsn_load_smoke as pls  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import por_text_event as pte  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import Geo  # noqa: E402
from test_por_ram_text_diff import enc, make_block, make_dax  # noqa: E402
from test_por_to_frua import make_install, tree  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
RETAIL = Path("G:/Games/Pool of Radiance")
REAL_DESIGN = REPO / "data" / "work" / "por-to-frua" / "area2-b20"
REAL_GATE = REPO / "data" / "work" / "por-text" / "gate-reload1" / "text-gate.json"
DESIGN_NAME = "POR2B20.DSN"
GEO_NAME = "GEO002.DAT"
GAME_NAME = "GAME001.DAT"

TEXT_A = "YOU INTERRUPT SOME FEEDING KOBOLDS."
TEXT_B = "PRESS <RETURN> OR BUTTON TO CONTINUE"
TEXT_C = "THIS LARGE ROOM IS APPARENTLY EMPTY."
LONG = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 20)[:339]   # 339 chars: over the FRUA limit
TEXTS = [TEXT_A, TEXT_B, TEXT_C, LONG]

# Byte layout of a 12962-byte GEO (geo.py build): FORM+AMOD 16, then four chunks,
# each an 8-byte tag+size header before its body.
HDR_AT, MAP_AT, ENCR_AT, STRG_AT = 24, 322, 3786, 5794
MAP_CELL_SIZE = 6


# ---- fixtures ------------------------------------------------------------------

def build_install(root: Path, texts=TEXTS) -> Path:
	"""A POOLRAD folder with GEO1..8.DAX and an ECL2.DAX whose block 20 holds one
	inline string per text, in order."""
	inst = make_install(root)
	(inst / "ECL2.DAX").write_bytes(
		make_dax([(20, make_block([enc(t) for t in texts]))]))
	return inst


def offsets_of(inst: Path) -> dict:
	"""text -> operand offset, from the census walk (the gate's own coordinate)."""
	_prov, payloads = rtd.block_payloads(inst, 2, 20)
	return {p["candidates"]["6bit-zero-skip"]: p["operand_offset"] for p in payloads}


def record(cell, x, y, texts, facing=0, status="ok", ecl="ECL2.DAX/20"):
	return {"cell": cell, "x": x, "y": y, "texts": list(texts), "facing": facing,
			"status": status, "ecl": ecl}


def gate_doc(records, offsets) -> dict:
	cells, by_text = [], {}
	for i, r in enumerate(records):
		cells.append({"block": "GEO2.DAX/20", "cell": r["cell"], "run": "ev-test",
					  "ecl_block": r["ecl"], "ecl_mapping": "default",
					  "exact_strings": list(r["texts"]), "facing": r["facing"],
					  "index": i + 1, "x": r["x"], "y": r["y"], "status": r["status"],
					  "gate_eligible": True, "gate_excluded": None, "reason": None,
					  "skipped": None, "compared": True, "exact_hits": len(r["texts"]),
					  "ci_hits": 0, "ci_strings": [], "changed_runs": 3,
					  "dumps": {"before": True, "after": True}})
		for t in r["texts"]:
			by_text.setdefault(t, []).append(r["cell"])
	strings = []
	for t, cell_ids in by_text.items():
		strings.append({"text": t, "text_length": len(t), "cells": cell_ids,
						"cell_count": len(cell_ids), "framing": "conservative",
						"framings": ["conservative"], "framing_note": None,
						"sources": [{"archive": "ECL2.DAX", "block_id": 20,
									 "operand_offset": offsets[t],
									 "framing": "conservative",
									 "framings": ["conservative"], "overlap": len(t),
									 "variant": "6bit-zero-skip"}]})
	return {"schema": "openua.por-text-gate", "version": 1,
			"tool": "tools/por_text_gate.py", "status": "observation-only",
			"playable": False, "accepted": False,
			"gate": {"result": "gate-not-met", "distinct_exact_strings": len(strings),
					 "required_strings": 20, "required_cells": 5},
			"cells": cells, "strings": strings}


def write_json(path: Path, doc) -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


class Case:
	"""One install, one generated design (tools/por_to_frua) and one gate JSON."""

	def __init__(self, tmp: Path, records=None, texts=TEXTS):
		self.tmp = tmp
		self.inst = build_install(tmp, texts)
		self.offsets = offsets_of(self.inst)
		self.design = tmp / "data" / "design"
		pf.generate(self.inst, self.design, area=2, block=20, start_text="15,4,6")
		recs = records if records is not None else [
			record("ev-test#1", 7, 0, [TEXT_A])]
		self.doc = gate_doc(recs, self.offsets)
		self.gate = write_json(tmp / "gate" / "text-gate.json", self.doc)

	def argv(self, out, cell="7,0", extra=(), design=None, gate=None):
		# --cell=VALUE, so a leading minus is not read as an option.
		return ["--design", str(design or self.design),
				"--gate-json", str(gate or self.gate),
				"--install", str(self.inst), "--cell=" + cell,
				"--out", str(out)] + list(extra)


def out_of(tmp: Path, name="out") -> Path:
	return tmp / "data" / name


def read_geo(out: Path) -> Geo:
	return Geo.parse((out / DESIGN_NAME / GEO_NAME).read_bytes())


def report(out: Path) -> dict:
	return json.loads((out / pte.REPORT_JSON).read_text(encoding="utf-8"))


def check_status(doc, cid):
	return next(c["status"] for c in doc["checks"] if c["id"] == cid)


# ---- the happy path ---------------------------------------------------------------

def test_adds_one_message_event_that_reads_back_with_the_text(tmp_path, capsys):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	g = read_geo(out)
	assert g.event_type(0) == pte.EVENT_MESSAGE == 2
	assert g.message(0)["lines"] == [1]
	assert g.strg_read()[0] == TEXT_A
	# PoR (7,0) -> FRUA col 0, row 7 (por_map: cell(col=y, row=x)).
	assert g.cell_special(0, 7) == 1
	assert "tier-a: pass" in capsys.readouterr().out


def test_cell_mapping_is_col_y_row_x_for_another_cell(tmp_path):
	case = Case(tmp_path, records=[record("ev-test#1", 2, 9, [TEXT_C])])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out, cell="2,9")) == 0
	g = read_geo(out)
	assert g.cell_special(9, 2) == 1          # col = y = 9, row = x = 2
	assert g.cell_special(2, 9) == 0
	assert report(out)["cell"]["frua"] == {"col": 9, "row": 2}


def test_string_is_read_from_the_install_decode(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["string"]["text"] == TEXT_A
	assert rep["string"]["gate_copy_equals_install_decode"] is True
	assert rep["string"]["source"]["archive"] == "ECL2.DAX"
	assert rep["string"]["source"]["block_id"] == 20
	assert rep["string"]["source"]["operand_offset"] == case.offsets[TEXT_A]


def test_punctuation_and_angle_brackets_are_kept_exactly(tmp_path):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [TEXT_B])])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["string"]["text"] == TEXT_B
	assert rep["transformations"] == []
	assert read_geo(out).strg_read()[0] == TEXT_B


def test_report_json_carries_schema_observation_and_playable_false(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["schema"] == "openua.por-text-event"
	assert rep["schema_version"] == 1
	assert rep["playable"] is False and rep["runtime_loaded"] is False
	assert rep["engine_executed"] is False
	assert rep["tier_a"] == "pass"
	assert "NOT a decoded ECL trigger" in rep["observation"]
	assert "OBSERVATION" in rep["observation"]


def test_markdown_report_states_the_observation_caveat_and_tier(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	md = (out / pte.REPORT_MD).read_text(encoding="utf-8")
	assert "NOT a decoded ECL trigger" in md
	assert "Nothing here was loaded or run by OpenUA" in md
	assert "tier-a: pass" in md
	assert "unvalidated" in md or "NOT independently validated" in md


def test_report_names_the_cell_placement_and_the_string_source(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert "por_map.build_openua_geo" in rep["cell"]["mapping"]
	assert "NOT independently validated" in rep["cell"]["mapping"]
	src = rep["string"]["source"]
	assert src["payload_index"] >= 0 and len(src["payload_sha256"]) == 64
	assert "conservative" in src["framings"]      # this payload walks under both


# ---- byte-level: only the event, the string and one hook change ------------------

def test_design_files_other_than_geo_are_byte_identical(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	folder = out / DESIGN_NAME
	assert sorted(os.listdir(folder)) == [GAME_NAME, GEO_NAME]
	assert (folder / GAME_NAME).read_bytes() == (case.design / DESIGN_NAME / GAME_NAME).read_bytes()


def test_geo_changes_only_in_the_event_string_and_one_hook_byte(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	before = (case.design / DESIGN_NAME / GEO_NAME).read_bytes()
	after = (out / DESIGN_NAME / GEO_NAME).read_bytes()
	assert len(before) == len(after) == G.GEO_SIZE
	# PoR (7,0) -> FRUA col 0, row 7; cell index = height*col + row = 7 (height 16).
	target = 7 * MAP_CELL_SIZE + 4
	allowed = set(range(ENCR_AT, ENCR_AT + G.ENCR_SIZE)) \
		| set(range(STRG_AT, STRG_AT + G.STRG_SIZE)) | {MAP_AT + target}
	changed = {i for i in range(len(before)) if before[i] != after[i]}
	assert changed, "the event must change something"
	assert changed <= allowed
	# HDR and the rest of MAP are byte-identical.
	assert before[HDR_AT:HDR_AT + G.HDR_SIZE] == after[HDR_AT:HDR_AT + G.HDR_SIZE]
	map_b, map_a = before[MAP_AT:MAP_AT + G.MAP_SIZE], after[MAP_AT:MAP_AT + G.MAP_SIZE]
	assert [i for i in range(G.MAP_SIZE) if map_b[i] != map_a[i]] == [target]


def test_only_event_slot_zero_changes_in_encr(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	before = (case.design / DESIGN_NAME / GEO_NAME).read_bytes()[ENCR_AT:ENCR_AT + G.ENCR_SIZE]
	after = (out / DESIGN_NAME / GEO_NAME).read_bytes()[ENCR_AT:ENCR_AT + G.ENCR_SIZE]
	diff = [i for i in range(len(before)) if before[i] != after[i]]
	assert diff and all(i < G.EVENT_SIZE for i in diff)


def test_geo_round_trips_through_geo_py(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	raw = (out / DESIGN_NAME / GEO_NAME).read_bytes()
	assert Geo.parse(raw).build() == raw


def test_hdr_is_unchanged(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	a = Geo.parse((case.design / DESIGN_NAME / GEO_NAME).read_bytes())
	b = read_geo(out)
	assert bytes(a.hdr) == bytes(b.hdr)


def test_loader_equivalent_smoke_passes_on_the_output(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	assert pls.validate_folder(out / DESIGN_NAME)["verdict"] == "pass"
	assert check_status(report(out), "loader-smoke") == "pass"


def test_every_readback_check_passes(tmp_path):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["checks"] and all(c["status"] == "pass" for c in rep["checks"])
	ids = {c["id"] for c in rep["checks"]}
	for cid in ("cell-reference", "string-text-readback", "event-lines-reference-string",
				"hooks-only-target-added", "text-matches-install-decode"):
		assert cid in ids


# ---- the source and the install are never written ------------------------------

def test_source_design_folder_is_not_modified(tmp_path):
	case = Case(tmp_path)
	before = tree(case.design)
	assert pte.main(case.argv(out_of(tmp_path))) == 0
	assert tree(case.design) == before


def test_install_is_not_modified(tmp_path):
	case = Case(tmp_path)
	before = tree(case.inst)
	assert pte.main(case.argv(out_of(tmp_path))) == 0
	assert tree(case.inst) == before


def test_gate_json_is_not_modified(tmp_path):
	case = Case(tmp_path)
	before = case.gate.read_bytes()
	assert pte.main(case.argv(out_of(tmp_path))) == 0
	assert case.gate.read_bytes() == before


def test_report_is_deterministic_and_path_free(tmp_path):
	case = Case(tmp_path)
	a, b = out_of(tmp_path, "a"), out_of(tmp_path, "b")
	assert pte.main(case.argv(a)) == 0
	assert pte.main(case.argv(b)) == 0
	for name in (pte.REPORT_JSON, pte.REPORT_MD):
		assert (a / name).read_bytes() == (b / name).read_bytes()
	assert (a / DESIGN_NAME / GEO_NAME).read_bytes() == (b / DESIGN_NAME / GEO_NAME).read_bytes()
	text = (a / pte.REPORT_JSON).read_text(encoding="utf-8")
	assert str(tmp_path) not in text and "C:" not in text
	assert "generated_at" not in text and "timestamp" not in text


# ---- string limits and transformations -----------------------------------------

def test_frua_limit_is_337_characters_from_the_254_byte_index():
	assert pte.FRUA_MAX_CHARS == 337
	assert pte.max_text_chars() == 337
	assert pte.packed_len(337) == 254 and pte.packed_len(338) == 255


@pytest.mark.parametrize("n", [0, 1, 2, 3, 4, 5, 36, 337, 338])
def test_packed_len_agrees_with_geo_pack(n):
	assert pte.packed_len(n) == len(G._pack6([1] * (n + 1)))


def test_strg_accepts_337_characters_and_refuses_338():
	g = Geo.blank(16, 16)
	g.strg_write(["A" * 337])
	with pytest.raises(G.GeoError):
		Geo.blank(16, 16).strg_write(["A" * 338])


def test_string_over_the_limit_is_refused_without_the_flag(tmp_path, capsys):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [LONG])])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 2
	assert "--allow-truncate" in capsys.readouterr().err
	assert not out.exists()


def test_string_over_the_limit_is_truncated_and_reported_with_the_flag(tmp_path):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [LONG])])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out, extra=["--allow-truncate"])) == 0
	rep = report(out)
	assert rep["transformations"] == [{"kind": "truncated", "from_chars": 339,
									   "to_chars": 337,
									   "reason": "FRUA string limit, 254 packed bytes "
												 "(geo.strg_write index byte)"}]
	assert rep["string"]["chars"] == 337 and rep["string"]["decoded_chars"] == 339
	assert read_geo(out).strg_read()[0] == LONG[:337]
	assert rep["tier_a"] == "pass"


def test_fit_text_folds_lower_case_and_reports_it():
	text, tr = pte.fit_text("abc def", False)
	assert text == "ABC DEF"
	assert tr == [{"kind": "case-folded", "characters": 6,
				   "reason": "STRG stores upper case only (geo.py)"}]


def test_fit_text_refuses_a_character_outside_the_6bit_alphabet():
	with pytest.raises(pte.Refusal):
		pte.fit_text("A{B", False)


def test_fit_text_keeps_exact_text_when_nothing_needs_changing():
	assert pte.fit_text(TEXT_B, False) == (TEXT_B, [])


# ---- gate selection ---------------------------------------------------------------

def test_first_record_in_file_order_is_used_and_others_are_counted(tmp_path):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [TEXT_C], facing=2),
								   record("ev-test#2", 7, 0, [TEXT_A], facing=0)])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["string"]["text"] == TEXT_C
	assert rep["gate"]["record"]["cell_id"] == "ev-test#1"
	assert rep["gate"]["record"]["records_for_cell"] == 2


def test_record_with_a_non_ok_status_is_not_used(tmp_path):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [TEXT_C], status="abnormal-stuck"),
								   record("ev-test#2", 7, 0, [TEXT_A])])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	assert report(out)["string"]["text"] == TEXT_A


def test_first_string_in_the_record_is_used_and_the_rest_are_reported(tmp_path):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [TEXT_B, TEXT_A])])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["string"]["text"] == TEXT_B
	assert rep["string"]["other_strings_in_record_not_used"] == [TEXT_A]


def test_decoded_text_wins_over_a_truncated_gate_copy(tmp_path):
	case = Case(tmp_path)
	doc = case.doc
	for s in doc["strings"]:
		if s["text"] == TEXT_A:
			s["text"] = TEXT_A[:10]
	for c in doc["cells"]:
		c["exact_strings"] = [TEXT_A[:10]]
	write_json(case.gate, doc)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 0
	rep = report(out)
	assert rep["string"]["text"] == TEXT_A
	assert rep["string"]["gate_copy_is_prefix_of_install_decode"] is True
	assert rep["string"]["gate_copy_equals_install_decode"] is False


def test_gate_copy_that_disagrees_with_the_install_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	doc = case.doc
	wrong = "NOT WHAT THE INSTALL SAYS AT ALL."
	for s in doc["strings"]:
		if s["text"] == TEXT_A:
			s["text"] = wrong
	for c in doc["cells"]:
		c["exact_strings"] = [wrong]
	write_json(case.gate, doc)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 2
	assert "disagrees with the install" in capsys.readouterr().err
	assert not out.exists()


def test_no_gate_record_for_the_cell_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out, cell="5,5")) == 2
	assert "no record for PoR cell (5,5)" in capsys.readouterr().err
	assert not out.exists()


def test_string_not_in_the_gate_for_that_cell_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	doc = case.doc
	for s in doc["strings"]:
		s["cells"] = ["ev-test#99"]
	write_json(case.gate, doc)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 2
	assert "not in the gate JSON for cell" in capsys.readouterr().err
	assert not out.exists()


def test_gate_source_in_another_archive_is_refused(tmp_path, capsys):
	case = Case(tmp_path, records=[record("ev-test#1", 7, 0, [TEXT_A], ecl="ECL3.DAX/20")])
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 2
	assert "no source" in capsys.readouterr().err
	assert not out.exists()


def test_gate_that_is_not_a_text_gate_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	bad = write_json(tmp_path / "bad.json", {"schema": "openua.por-event-probe"})
	out = out_of(tmp_path)
	assert pte.main(case.argv(out, gate=bad)) == 2
	assert "openua.por-text-gate" in capsys.readouterr().err


def test_malformed_gate_json_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	bad = tmp_path / "bad.json"
	bad.write_text("{not json", encoding="utf-8")
	assert pte.main(case.argv(out_of(tmp_path), gate=bad)) == 2
	assert "cannot be read as JSON" in capsys.readouterr().err


# ---- the cell -------------------------------------------------------------------

@pytest.mark.parametrize("cell", ["16,0", "0,16", "-1,3", "a,b", "1", "1,2,3", "1.5,2"])
def test_cell_outside_the_16x16_grid_or_malformed_is_refused(tmp_path, cell, capsys):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out, cell=cell)) == 2
	assert not out.exists()


# ---- the design folder ----------------------------------------------------------

def test_design_with_two_dsn_folders_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	(case.design / "POR2B21.DSN").mkdir()
	assert pte.main(case.argv(out_of(tmp_path))) == 2
	assert "exactly one *.DSN" in capsys.readouterr().err


def test_design_without_a_dsn_folder_is_refused(tmp_path, capsys):
	empty = tmp_path / "data" / "empty"
	empty.mkdir(parents=True)
	case = Case(tmp_path)
	assert pte.main(case.argv(out_of(tmp_path), design=empty)) == 2
	assert "exactly one *.DSN" in capsys.readouterr().err


def test_design_without_game001_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	(case.design / DESIGN_NAME / GAME_NAME).unlink()
	assert pte.main(case.argv(out_of(tmp_path))) == 2
	assert "no GAME001.DAT" in capsys.readouterr().err


def test_design_without_a_geo_file_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	(case.design / DESIGN_NAME / GEO_NAME).unlink()
	assert pte.main(case.argv(out_of(tmp_path))) == 2
	assert "exactly one GEO file" in capsys.readouterr().err


def test_design_name_that_is_not_por_area_block_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	gen = tmp_path / "data" / "gen"
	(gen / "GENAREA.DSN").mkdir(parents=True)
	for name in (GAME_NAME, GEO_NAME):
		(gen / "GENAREA.DSN" / name).write_bytes(
			(case.design / DESIGN_NAME / name).read_bytes())
	assert pte.main(case.argv(out_of(tmp_path), design=gen)) == 2
	assert "POR<area>B<block>" in capsys.readouterr().err


# ---- the output folder ---------------------------------------------------------

def test_output_folder_must_be_new_or_empty(tmp_path, capsys):
	case = Case(tmp_path)
	out = out_of(tmp_path)
	out.mkdir(parents=True)
	(out / "keep.txt").write_text("x")
	assert pte.main(case.argv(out)) == 2
	assert "not empty" in capsys.readouterr().err


def test_output_outside_a_data_folder_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	assert pte.main(case.argv(tmp_path / "elsewhere")) == 2
	assert "named 'data'" in capsys.readouterr().err


def test_output_inside_the_install_is_refused(tmp_path, capsys):
	case = Case(tmp_path)
	assert pte.main(case.argv(case.inst / "data" / "x")) == 2
	assert "install" in capsys.readouterr().err


# ---- an area that already has events --------------------------------------------

def test_area_with_an_event_is_refused_unless_allow_existing(tmp_path, capsys):
	first = Case(tmp_path)
	out1 = out_of(tmp_path, "first")
	assert pte.main(first.argv(out1)) == 0
	gate2 = write_json(tmp_path / "gate" / "second.json",
					   gate_doc([record("ev-test#3", 3, 3, [TEXT_C])], first.offsets))
	out2 = out_of(tmp_path, "second")
	assert pte.main(first.argv(out2, cell="3,3", design=out1, gate=gate2)) == 2
	assert "already holds events" in capsys.readouterr().err
	assert not out2.exists()


def test_allow_existing_adds_a_second_event_and_string(tmp_path):
	first = Case(tmp_path)
	out1 = out_of(tmp_path, "first")
	assert pte.main(first.argv(out1)) == 0
	gate2 = write_json(tmp_path / "gate" / "second.json",
					   gate_doc([record("ev-test#3", 3, 3, [TEXT_C])], first.offsets))
	out2 = out_of(tmp_path, "second")
	assert pte.main(first.argv(out2, cell="3,3", design=out1, gate=gate2,
							   extra=["--allow-existing"])) == 0
	g = Geo.parse((out2 / DESIGN_NAME / GEO_NAME).read_bytes())
	assert g.message(0)["lines"] == [1] and g.message(1)["lines"] == [2]
	strings = g.strg_read()
	assert strings[0] == TEXT_A and strings[1] == TEXT_C
	assert g.cell_special(0, 7) == 1 and g.cell_special(3, 3) == 2
	assert report(out2)["design"]["existing_events"] == [0]


def test_a_cell_that_is_already_hooked_is_refused_even_with_allow_existing(tmp_path, capsys):
	first = Case(tmp_path)
	out1 = out_of(tmp_path, "first")
	assert pte.main(first.argv(out1)) == 0
	out2 = out_of(tmp_path, "second")
	assert pte.main(first.argv(out2, design=out1, extra=["--allow-existing"])) == 2
	assert "already has an event hook" in capsys.readouterr().err


# ---- the real install ------------------------------------------------------------

@pytest.mark.skipif(not RETAIL.is_dir(),
					reason="retail Pool of Radiance install not present")
@pytest.mark.skipif(not (REAL_DESIGN / DESIGN_NAME).is_dir() or not REAL_GATE.is_file(),
					reason="data/work area2-b20 design or text gate not present")
def test_real_install_cell_7_0_end_to_end(tmp_path):
	out = out_of(tmp_path, "real")
	rc = pte.main(["--design", str(REAL_DESIGN), "--gate-json", str(REAL_GATE),
				   "--install", str(RETAIL), "--cell", "7,0", "--out", str(out)])
	assert rc == 0
	rep = report(out)
	assert rep["tier_a"] == "pass"
	assert rep["string"]["text"] == "YOU INTERRUPT SOME FEEDING KOBOLDS."  # most specific, not the generic prompt
	assert rep["string"]["source"]["operand_offset"] == 3033
	assert rep["cell"]["frua"] == {"col": 0, "row": 7}
	g = Geo.parse((out / DESIGN_NAME / GEO_NAME).read_bytes())
	assert g.message(0)["lines"] == [1]
	assert g.strg_read()[0] == "YOU INTERRUPT SOME FEEDING KOBOLDS."
	assert g.cell_special(0, 7) == 1


# ---- the module contract -----------------------------------------------------------

def test_module_docstring_states_status_and_playable_false():
	assert "Status: TIER-A TEXT-EVENT ADDER" in pte.__doc__
	assert "playable: false" in pte.__doc__


def test_status_line_is_printed(tmp_path, capsys):
	case = Case(tmp_path)
	assert pte.main(case.argv(out_of(tmp_path))) == 0
	assert "TIER-A TEXT-EVENT ADDER" in capsys.readouterr().out


def test_smoke_failure_is_tier_a_fail_with_exit_1(tmp_path, monkeypatch, capsys):
	case = Case(tmp_path)
	real = pls.validate_folder

	def fake(folder):
		doc = real(folder)
		doc["verdict"] = "fail"
		return doc

	monkeypatch.setattr(pls, "validate_folder", fake)
	out = out_of(tmp_path)
	assert pte.main(case.argv(out)) == 1
	assert report(out)["tier_a"] == "fail"
	assert (out / pte.REPORT_JSON).is_file()
