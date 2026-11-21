"""Tests for tools/por_observed_events_a1.py (Tier A: observed-text message events on
area 1 block 18, GEO1.DAX).

Synthetic inputs only, except the real-install tests, which skip unless the retail
Pool of Radiance POOLRAD folder and data/work/por-observed-text-table-a1 are present. The
base design comes from tools/por_to_frua.py (via test_por_to_frua's install), the ECL block
and 6-bit encoder from test_por_ram_text_diff, and the GEO1/18 table JSON is written in each
test. Every output goes under a folder named `data`, as the tool requires. Nothing is
written under the repository or the install.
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
import por_observed_events_a1 as poa  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import Geo  # noqa: E402
from test_por_map import geo_raw  # noqa: E402
from test_por_ram_text_diff import enc, make_block, make_dax  # noqa: E402
from test_por_to_frua import dax, make_install  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
RETAIL = Path("G:/Games/Pool of Radiance")
REAL_TABLE = REPO / "data" / "work" / "por-observed-text-table-a1" / "observed-text-table-a1.json"
ENTRY_TEXTS = [
	"THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?",
	"STRIDE BOLDLY FORWARD!",
	"SNEAK, REMAINING UNSEEN",
	"DISGUISE PARTY AS MONSTERS.",
]
PITT = "OVER THIS DOOR IS A CRUDE SIGN SAYING, 'THE PITT.'"
SHRINE = "THIS IS A SMALL SHRINE. SYMBOLS OF BANE HAVE REPLACED THOSE OF ILMATER."


# ---- fixtures ------------------------------------------------------------------

def plane1_raw(values: dict) -> bytes:
	"""A GEO1 block whose plane-2 byte is values[(x, y)] (0 elsewhere)."""
	return geo_raw(lambda x, y: ((0, 0), (0, 0), (0, 0), (0, 0), values.get((x, y), 0)))


def make_case(root: Path, values: dict, texts: list) -> Path:
	"""POOLRAD folder: GEO1 block 18 with plane-2 `values`, ECL1 block 18 with one inline
	string per text, in order. The other GEO files are the make_install defaults."""
	inst = make_install(root)
	(inst / "GEO1.DAX").write_bytes(dax(block=18, raw=plane1_raw(values)))
	(inst / "ECL1.DAX").write_bytes(make_dax([(18, make_block([enc(t) for t in texts]))]))
	return inst


def block_sha(inst: Path) -> str:
	return pf.read_source_block(inst, 1, 18)["decoded_sha256"]


def a1(value, cells, texts=(), own=None, masked=0, failed=(), entry_in=0):
	"""One table value in the shape tools/por_observed_text_table_a1.py writes. `texts` are the
	OWN specific strings, `own` the OK OWN walks (default 1 when there is text, else 0),
	`masked` the ENTRY-masked ok walks, `failed` the failed OWN records."""
	own = (1 if texts else 0) if own is None else own
	ok = own + masked
	return {"value": value, "geo_cells": cells, "ok_walks": ok, "own_walks": own,
			"own_specific_walks": own if texts else 0,
			"own_no_text_walks": 0 if texts else own, "own_generic_only_walks": 0,
			"entry_masked_walks": masked, "entry_text_in_own": entry_in,
			"failed_own_walks": list(failed),
			"strings": [{"text": t, "cells": 1} for t in texts],
			"conflict": len(texts) > 1, "thin": bool(texts) and own < 3,
			"unclassified_walks": 0, "runs": ["ev-test"] if ok else [],
			"status": "x", "ok": ok}


def write_table(path: Path, inst: Path, entries: list, *, sha=None, nonzero=None,
				schema=poa.TABLE_SCHEMA, block=18, ecl="ECL1.DAX/18", label="hypothesis",
				playable=False) -> Path:
	nz = sum(e["geo_cells"] for e in entries) if nonzero is None else nonzero
	doc = {"schema": schema, "schema_version": 1, "tool": poa.TABLE_TOOL, "label": label,
		   "playable": playable, "ecl_block": ecl, "inputs": [],
		   "geo": {"file": "GEO1.DAX", "block": block, "raw_sha256": sha or block_sha(inst),
				   "geo_cells": 256, "nonzero_cells": nz, "zero_cells": 256 - nz,
				   "distinct_values": len(entries)},
		   "rules": {"entry_text": list(ENTRY_TEXTS), "entry_value": 128},
		   "values": entries}
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


def out_of(tmp: Path, name="out") -> Path:
	"""An output folder inside a folder named `data` (the tool's rule)."""
	return tmp / "data" / name


def run_case(tmp: Path, values: dict, texts: list, entries: list, **kw) -> dict:
	inst = make_case(tmp, values, texts)
	table = write_table(tmp / "table.json", inst, entries, **kw.pop("table_kw", {}))
	return poa.run(inst, table, out_of(tmp), **kw)


def geo_of(doc_out: Path) -> Geo:
	return Geo.parse((doc_out / "POR1B18.DSN" / "GEO001.DAT").read_bytes())


def check(doc: dict, cid: str) -> dict:
	return [c for c in doc["checks"] if c["id"] == cid][0]


def not_conv(doc: dict, value: int) -> dict:
	return [n for n in doc["not_converted"] if n["value"] == value][0]


# A plane-2 layout used by most tests: value 3 at (2,1), value 5 at (4,1), the entry value
# 128 at (6,1) and (6,2), and the other kinds of value at the cells named in each test.
BASE_VALUES = {(2, 1): 3, (4, 1): 5, (6, 1): 128, (6, 2): 128}
BASE_TEXTS = [PITT, SHRINE] + ENTRY_TEXTS
BASE_ENTRIES = [
	a1(3, 1, texts=[PITT], own=1, masked=1),
	a1(5, 1, texts=[SHRINE], own=1, masked=1),
	a1(128, 2, texts=ENTRY_TEXTS, own=3, masked=0),
]


# ---- the table rules -----------------------------------------------------------

def test_one_own_specific_string_with_an_own_walk_is_converted():
	entry = a1(3, 1, texts=[PITT], own=1)
	d = poa.classify(3, entry)
	assert d["decision"] == "convert" and d["text"] == PITT
	assert d["thin"] is True and d["own_walks"] == 1


def test_no_own_walk_but_entry_masked_walks_is_entry_masked_only():
	d = poa.classify(132, a1(132, 1, masked=1))
	assert d["decision"] == poa.R_MASKED


def test_own_walk_with_no_text_is_no_text_observed():
	assert poa.classify(1, a1(1, 3, own=1, masked=4))["decision"] == poa.R_NO_TEXT


def test_two_distinct_own_strings_are_a_conflict():
	d = poa.classify(9, a1(9, 2, texts=["ALPHA.", "BRAVO."], own=2))
	assert d["decision"] == poa.R_CONFLICT and d["strings"] == ["ALPHA.", "BRAVO."]


def test_failed_record_text_is_not_counted_and_is_named():
	failed = [{"index": 6, "reason": "abnormal-stuck", "run": "ev-t316",
			   "texts": ["YOU OPENED THE DOOR INTO A DRUNK BUCCANEER."]}]
	d = poa.classify(130, a1(130, 1, masked=1, failed=failed))
	assert d["decision"] == poa.R_FAILED and d["failed"] == failed


def test_no_walk_of_any_kind_is_unknown():
	assert poa.classify(140, a1(140, 2, own=0, masked=0))["decision"] == poa.R_UNKNOWN


def test_value_not_in_table_is_not_in_table():
	assert poa.classify(141, None)["decision"] == poa.R_NOT_IN_TABLE


def test_entry_text_in_a_non_entry_value_is_refused():
	with pytest.raises(poa.Refusal):
		poa.classify(3, a1(3, 1, texts=[PITT], own=1, entry_in=1))


# ---- the events and hooks ------------------------------------------------------

def test_two_own_specific_values_give_two_events_in_value_order(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert doc["tier_a"] == "pass"
	assert [e["value"] for e in doc["events"]] == [3, 5]
	assert [e["string"] for e in doc["events"]] == [PITT, SHRINE]
	assert doc["counts"]["events_built"] == 2 and doc["counts"]["cells_hooked"] == 2


def test_cell_hook_is_at_frua_col_y_row_x_with_event_plus_one(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	e3 = [e for e in doc["events"] if e["value"] == 3][0]
	assert e3["por_cells"] == [[2, 1]] and e3["frua_cells"] == [[1, 2]]
	g = geo_of(out_of(tmp_path))
	assert g.cell_special(1, 2) == e3["index"] + 1


def test_hooks_read_back_and_no_other_cell_is_hooked(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert check(doc, "hooks-read-back")["status"] == "pass"
	assert "2 hooked cells" in check(doc, "hooks-read-back")["detail"]


def test_strg_round_trip_and_string_readback_pass(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert check(doc, "strg-round-trip-bytes")["status"] == "pass"
	assert check(doc, "strg-text-readback")["status"] == "pass"


def test_loader_smoke_and_base_design_checks_pass(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert check(doc, "loader-smoke")["status"] == "pass"
	assert check(doc, "base-tier-a")["status"] == "pass"
	assert check(doc, "game001-unchanged")["status"] == "pass"
	assert doc["base_design"]["tier_a"] == "pass"


def test_the_string_is_the_install_decode_from_ecl1_block_18(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	doc = poa.run(inst, table, out_of(tmp_path))
	src = [e for e in doc["events"] if e["value"] == 5][0]["source"]
	assert src["archive"] == "ECL1.DAX" and src["block_id"] == 18


def test_a_convertible_string_the_install_does_not_decode_is_reported_not_converted(tmp_path):
	# SHRINE (value 5) is not in ECL1: that value is reported as decode, as in the area-2 tool.
	inst = make_case(tmp_path, BASE_VALUES, [PITT] + ENTRY_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	doc = poa.run(inst, table, out_of(tmp_path))
	assert [e["value"] for e in doc["events"]] == [3]
	assert not_conv(doc, 5)["reason"] == poa.R_DECODE


def test_entry_decode_failure_is_refused_before_anything_is_written(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, [PITT, SHRINE])  # the entry strings are absent
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	with pytest.raises(poa.Refusal):
		poa.run(inst, table, out_of(tmp_path))
	assert not out_of(tmp_path).exists()


def test_labels_are_observed_only_hypothesis_playable_false_tier_c_not_run(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert all(e["label"] == "observed-only" and e["hypothesis"] is True for e in doc["events"])
	assert doc["label"] == "observed-only" and doc["hypothesis"] is True
	assert doc["playable"] is False and doc["tier_c"] == "not-run"
	assert doc["schema"] == poa.SCHEMA


def test_outputs_hold_no_absolute_paths(tmp_path):
	run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	for name in ("observed-events.json", "observed-events.md"):
		text = (out_of(tmp_path) / name).read_text(encoding="utf-8")
		assert str(tmp_path) not in text
		assert str(REPO) not in text


def test_report_is_deterministic(tmp_path):
	a = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	first = (out_of(tmp_path) / "observed-events.md").read_bytes()
	again = poa.run(tmp_path / "install" / "POOLRAD", tmp_path / "table.json",
					out_of(tmp_path, "out2"))
	assert again["counts"] == a["counts"]
	assert (out_of(tmp_path, "out2") / "observed-events.md").read_bytes() == first


# ---- the entry event (value 128): recorded, never hooked -----------------------

def test_entry_event_is_recorded_and_its_cells_are_not_hooked(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	ent = doc["entry_event"]
	assert ent["value"] == 128 and ent["hooked"] is False
	assert ent["cells"] == 2 and ent["por_cells"] == [[6, 1], [6, 2]]
	assert ent["plaza_text"] == ENTRY_TEXTS[0]
	assert sorted(ent["menu_strings"]) == sorted(ENTRY_TEXTS[1:])
	assert ent["line"] == poa.ENTRY_LINE
	g = geo_of(out_of(tmp_path))
	assert not g.cell_special(6, 1) and not g.cell_special(2, 6)
	assert check(doc, "entry-cells-unhooked")["status"] == "pass"


def test_entry_event_is_in_the_loss_report_as_entry_event(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	n = not_conv(doc, 128)
	assert n["reason"] == poa.R_ENTRY and n["cells"] == 2
	assert "fires first on a fresh entry, not converted" in n["detail"]


def test_entry_event_strings_must_decode_from_the_install(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, [PITT, SHRINE])  # the entry strings are absent
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	with pytest.raises(poa.Refusal):
		poa.run(inst, table, out_of(tmp_path))


def test_a_table_without_the_four_entry_strings_is_refused(tmp_path):
	entries = [a1(3, 1, texts=[PITT], own=1), a1(128, 2, texts=[ENTRY_TEXTS[0]], own=2)]
	with pytest.raises(poa.Refusal):
		run_case(tmp_path, {(2, 1): 3, (6, 1): 128, (6, 2): 128}, BASE_TEXTS, entries)


# ---- the loss report -----------------------------------------------------------

def test_every_nonzero_cell_not_converted_is_listed_with_a_reason(tmp_path):
	values = dict(BASE_VALUES)
	values[(8, 1)] = 1          # own walk, no text
	values[(9, 1)] = 11         # own walk, no text, 2 cells
	values[(9, 2)] = 11
	values[(10, 1)] = 132       # entry-masked only
	values[(10, 2)] = 130       # failed record text only
	entries = BASE_ENTRIES + [
		a1(1, 1, own=1, masked=2),
		a1(11, 2, own=1, masked=1),
		a1(132, 1, masked=1),
		a1(130, 1, masked=1,
		   failed=[{"index": 6, "reason": "abnormal-stuck", "run": "ev-t316",
					"texts": ["YOU OPENED THE DOOR INTO A DRUNK BUCCANEER."]}]),
	]
	doc = run_case(tmp_path, values, BASE_TEXTS, entries)
	# value 3 (1), 5 (1), 128 (2), 1 (1), 11 (2), 132 (1), 130 (1)
	assert doc["counts"]["nonzero_plane2_cells"] == 1 + 1 + 2 + 1 + 2 + 1 + 1
	assert not_conv(doc, 1)["reason"] == poa.R_NO_TEXT
	assert not_conv(doc, 11)["cells"] == 2 and not_conv(doc, 11)["reason"] == poa.R_NO_TEXT
	assert not_conv(doc, 132)["reason"] == poa.R_MASKED
	assert not_conv(doc, 130)["reason"] == poa.R_FAILED
	assert "YOU OPENED THE DOOR" in not_conv(doc, 130)["detail"]
	assert doc["counts"]["cells_hooked"] + doc["counts"]["cells_not_converted"] == \
		doc["counts"]["nonzero_plane2_cells"]


def test_loss_report_counts_by_reason_sum_to_the_cells_not_converted(tmp_path):
	values = dict(BASE_VALUES)
	values[(8, 1)] = 132
	entries = BASE_ENTRIES + [a1(132, 1, masked=1)]
	doc = run_case(tmp_path, values, BASE_TEXTS, entries)
	by = doc["counts"]["not_converted_by_reason"]
	assert sum(by.values()) == doc["counts"]["cells_not_converted"]
	assert by[poa.R_ENTRY] == 2 and by[poa.R_MASKED] == 1


def test_per_value_census_lists_every_install_value(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert [p["value"] for p in doc["per_value"]] == [3, 5, 128]
	assert {p["value"]: p["install_cells"] for p in doc["per_value"]} == {3: 1, 5: 1, 128: 2}


def test_thin_events_are_kept_and_flagged(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES)
	assert [t["value"] for t in doc["kept_thin"]] == [3, 5]
	assert all(e["thin"] for e in doc["events"])


# ---- the census and the table are refused, by name -----------------------------

def test_census_that_disagrees_with_the_install_is_refused(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	entries = [dict(BASE_ENTRIES[0], geo_cells=2), BASE_ENTRIES[1], BASE_ENTRIES[2]]
	table = write_table(tmp_path / "table.json", inst, entries)
	with pytest.raises(poa.Refusal, match="plane-2 census disagrees"):
		poa.run(inst, table, out_of(tmp_path))
	assert not out_of(tmp_path).exists()


def test_table_block_sha_that_is_not_this_install_is_refused(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES, sha="0" * 64)
	with pytest.raises(poa.Refusal, match="sha256"):
		poa.run(inst, table, out_of(tmp_path))


def test_table_for_another_block_is_refused(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES, block=20)
	with pytest.raises(poa.Refusal, match="GEO1.DAX block 18"):
		poa.run(inst, table, out_of(tmp_path))


def test_table_for_the_area_two_block_is_refused_by_schema(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	bad = tmp_path / "table.json"
	bad.write_text(json.dumps({"schema": "openua.por-observed-text-table", "blocks": {}}),
				   encoding="utf-8")
	with pytest.raises(poa.Refusal, match="is not a openua.por-observed-text-table-a1"):
		poa.run(inst, bad, out_of(tmp_path))


def test_table_not_labelled_hypothesis_or_not_playable_is_refused(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES, playable=True)
	with pytest.raises(poa.Refusal, match="playable false"):
		poa.run(inst, table, out_of(tmp_path))


def test_output_inside_the_install_is_refused(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	with pytest.raises(poa.Refusal, match="inside the install"):
		poa.run(inst, table, inst / "data" / "out")


def test_output_outside_a_data_folder_is_refused(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	with pytest.raises(poa.Refusal, match="named 'data'"):
		poa.run(inst, table, tmp_path / "out")


def test_output_must_be_new_or_empty(tmp_path):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	out_of(tmp_path).mkdir(parents=True)
	(out_of(tmp_path) / "stale.txt").write_text("x", encoding="utf-8")
	with pytest.raises(poa.Refusal, match="not empty"):
		poa.run(inst, table, out_of(tmp_path))


# ---- --start -------------------------------------------------------------------

START = "15,4,6"


def test_start_is_bound_unhooked_and_read_back(tmp_path):
	doc = run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES, start_text=START)
	assert doc["base_design"]["start"] == [15, 4, 6]
	assert doc["base_design"]["start_cell"]["hooked"] is False
	assert check(doc, "start-readback")["status"] == "pass"
	assert check(doc, "base-start-readback")["status"] == "pass"
	assert doc["tier_a"] == "pass"
	assert geo_of(out_of(tmp_path)).entry_point(0) == (15, 4, 6)


def test_hooked_start_is_refused_and_the_base_is_removed(tmp_path):
	values = dict(BASE_VALUES)
	values[(15, 4)] = 3
	entries = [a1(3, 2, texts=[PITT], own=1, masked=1)] + BASE_ENTRIES[1:]
	with pytest.raises(poa.Refusal, match="hooked by event"):
		run_case(tmp_path, values, BASE_TEXTS, entries, start_text=START)
	assert not (out_of(tmp_path) / poa.BASE_DIR).exists()


def test_hooked_start_is_built_and_recorded_when_allowed(tmp_path):
	values = dict(BASE_VALUES)
	values[(15, 4)] = 3
	entries = [a1(3, 2, texts=[PITT], own=1, masked=1)] + BASE_ENTRIES[1:]
	doc = run_case(tmp_path, values, BASE_TEXTS, entries, start_text=START,
				   allow_hooked_start=True)
	sc = doc["base_design"]["start_cell"]
	assert sc["hooked"] is True and sc["allow_hooked_start"] is True
	assert sc["plane2_value"] == 3


def test_allow_hooked_start_needs_a_start(tmp_path):
	with pytest.raises(poa.Refusal, match="needs --start"):
		run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES, allow_hooked_start=True)


def test_bad_start_is_refused_and_nothing_is_written(tmp_path):
	with pytest.raises(poa.Refusal):
		run_case(tmp_path, BASE_VALUES, BASE_TEXTS, BASE_ENTRIES, start_text="99,4,6")
	assert not out_of(tmp_path).exists()


# ---- main ----------------------------------------------------------------------

def test_main_exit_codes_and_summary(tmp_path, capsys):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES)
	rc = poa.main(["--install", str(inst), "--table", str(table),
				   "--out", str(out_of(tmp_path))])
	text = capsys.readouterr().out
	assert rc == 0
	assert "events built: 2; cells hooked: 2; not converted: 2 cells" in text
	assert "tier-c: not-run" in text and "playable: false" in text
	rc2 = poa.main(["--install", str(inst), "--table", str(table),
					"--out", str(out_of(tmp_path))])
	assert rc2 == 2


def test_main_refusal_names_the_error_and_exits_2(tmp_path, capsys):
	inst = make_case(tmp_path, BASE_VALUES, BASE_TEXTS)
	table = write_table(tmp_path / "table.json", inst, BASE_ENTRIES, block=20)
	rc = poa.main(["--install", str(inst), "--table", str(table),
				   "--out", str(out_of(tmp_path))])
	assert rc == 2
	assert "refused:" in capsys.readouterr().err


# ---- the real install (skipped without it) --------------------------------------

@pytest.mark.skipif(not (RETAIL / "POOLRAD").is_dir() or not REAL_TABLE.is_file(),
					reason="needs the retail POOLRAD folder and the GEO1/18 observed-text table")
def test_real_install_builds_two_events_and_passes_tier_a(tmp_path):
	doc = poa.run(RETAIL / "POOLRAD", REAL_TABLE, out_of(tmp_path))
	assert doc["tier_a"] == "pass"
	assert doc["counts"]["events_built"] == 2
	assert doc["counts"]["cells_hooked"] == 2
	assert doc["counts"]["nonzero_plane2_cells"] == 179
	assert doc["counts"]["cells_not_converted"] == 177
	assert [e["value"] for e in doc["events"]] == [3, 5]
	assert [e["string"] for e in doc["events"]] == [PITT, SHRINE]
	assert doc["entry_event"]["hooked"] is False
	assert doc["playable"] is False and doc["tier_c"] == "not-run"
	assert doc["counts"]["not_converted_by_reason"] == {
		"entry event": 2, "entry-masked only": 116, "no text observed": 57,
		"observed only in a failed record": 2}
	assert sorted(n["value"] for n in doc["not_converted"]) == [1, 11, 128, 130, 132, 134,
																135, 136, 137, 138]
