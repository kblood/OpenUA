"""Tests for tools/por_observed_events.py (Tier A: observed-text message events on
area 2 block 20).

Synthetic inputs only, except the one real-install test, which skips unless the
retail Pool of Radiance POOLRAD folder and data/work/por-observed-text-table are
present. The base design comes from tools/por_to_frua.py (via test_por_to_frua's
install), the ECL block and 6-bit encoder from test_por_ram_text_diff, and the
observed-text table JSON is written in each test. Every output goes under a folder
named `data`, as the tool requires. Nothing is written under the repository or the
install.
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
import por_observed_events as poe  # noqa: E402
import por_text_event as pte  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import Geo  # noqa: E402
from test_por_map import geo_raw  # noqa: E402
from test_por_ram_text_diff import enc, make_block, make_dax  # noqa: E402
from test_por_to_frua import dax, make_install  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
RETAIL = Path("G:/Games/Pool of Radiance")
REAL_TABLE = REPO / "data" / "work" / "por-observed-text-table" / "observed-text-table.json"
GENERIC = "PRESS <RETURN> OR BUTTON TO CONTINUE"
WHAT = "(WHAT DO YOU DO?)"


# ---- fixtures ------------------------------------------------------------------

def plane2_raw(values: dict) -> bytes:
	"""A GEO2 block whose plane-2 byte is values[(x, y)] (0 elsewhere)."""
	return geo_raw(lambda x, y: ((0, 0), (0, 0), (0, 0), (0, 0), values.get((x, y), 0)))


def make_case(root: Path, values: dict, texts: list) -> Path:
	"""POOLRAD folder: GEO2 block 20 with plane-2 `values`, ECL2 block 20 with one
	inline string per text, in order."""
	inst = make_install(root, geo2=dax(raw=plane2_raw(values)))
	(inst / "ECL2.DAX").write_bytes(make_dax([(20, make_block([enc(t) for t in texts]))]))
	return inst


def block_sha(inst: Path) -> str:
	return pf.read_source_block(inst, 2, 20)["decoded_sha256"]


def ent(value, cells, texts=(), walks=None, ok=None, generic=(), runs=("ev-test",)):
	"""One table value. `texts` are specific strings, `generic` the generic prompts.
	`ok` defaults to `cells` (every cell walked); `walks` to the specific ok walks."""
	ok = cells if ok is None else ok
	walks = ok if walks is None else walks
	strings = [{"text": t, "generic_prompt": False, "cells": cells} for t in texts]
	strings += [{"text": g, "generic_prompt": True, "cells": cells} for g in generic]
	return {"value": value, "geo_cells": cells, "ok_cells": ok,
			"specific_cells": walks if texts else 0, "strings": strings,
			"runs": list(runs) if ok else [], "facings": [0] if ok else [],
			"status": ("specific" if texts else ("generic-only" if ok else "no-ok-cell")),
			"thin": bool(texts) and walks < 3}


def write_table(path: Path, inst: Path, entries: list, *, sha=None, nonzero=None,
				schema=poe.TABLE_SCHEMA) -> Path:
	nz = sum(e["geo_cells"] for e in entries) if nonzero is None else nonzero
	doc = {"schema": schema, "schema_version": 1, "label": "hypothesis",
		   "playable": False, "inputs": [],
		   "blocks": {"GEO2.DAX/20": {"geo_raw_sha256": sha or block_sha(inst),
									  "nonzero_cells": nz, "zero_cells": 256 - nz,
									  "values": entries}}}
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


def out_of(tmp: Path, name="out") -> Path:
	"""An output folder inside a folder named `data` (the tool's rule)."""
	return tmp / "data" / name


def run_case(tmp: Path, values: dict, texts: list, entries: list, *,
			 sharing: str = poe.SHARED, **kw) -> dict:
	inst = make_case(tmp, values, texts)
	table = write_table(tmp / "table.json", inst, entries, **kw)
	return poe.run(inst, table, out_of(tmp), sharing=sharing)


def big_values(counts: list) -> dict:
	"""Plane-2 values on the 16x16 block: `counts` is [(value, cells), ...]. Cells are
	handed out in row-major (x, y) order from the top-left, value after value."""
	positions = [(x, y) for y in range(16) for x in range(16)]
	values, i = {}, 0
	for v, n in counts:
		for _ in range(n):
			values[positions[i]] = v
			i += 1
	return values


def geo_of(doc_out: Path) -> Geo:
	return Geo.parse((doc_out / "POR2B20.DSN" / "GEO002.DAT").read_bytes())


def check(doc: dict, cid: str) -> dict:
	return [c for c in doc["checks"] if c["id"] == cid][0]


# ---- the table rules -----------------------------------------------------------

def test_one_specific_string_with_an_ok_walk_is_converted():
	d = poe.classify(ent(128, 4, texts=["A"]))
	assert d["decision"] == "convert" and d["text"] == "A"
	assert d["thin"] is False and d["ok_walks"] == 4 and d["specific_walks"] == 4


def test_fewer_than_three_specific_walks_is_thin_but_still_converted():
	d = poe.classify(ent(17, 1, texts=["A"]))
	assert d["decision"] == "convert" and d["thin"] is True
	assert poe.classify(ent(133, 3, texts=["A"], walks=2))["thin"] is True


def test_generic_fragment_next_to_the_full_text_is_not_a_second_string():
	entry = ent(131, 6, texts=["FULL TEXT " + WHAT], generic=[WHAT])
	d = poe.classify(entry)
	assert d["decision"] == "convert" and d["text"] == "FULL TEXT " + WHAT


def test_two_distinct_specific_strings_are_a_conflict():
	d = poe.classify(ent(147, 1, texts=["ONE", "TWO"]))
	assert d["decision"] == poe.R_CONFLICT and d["strings"] == ["ONE", "TWO"]


def test_only_the_generic_prompt_is_generic_only():
	assert poe.classify(ent(149, 13, generic=[GENERIC]))["decision"] == poe.R_GENERIC


def test_no_ok_walk_is_no_ok_cell_even_with_strings_present():
	assert poe.classify(ent(140, 1, ok=0))["decision"] == poe.R_NO_OK
	assert poe.classify(None)["decision"] == poe.R_NOT_IN_TABLE


# ---- placement, events and loss report -----------------------------------------

def test_events_are_one_per_converted_value_in_value_order(tmp_path):
	values = {(1, 0): 17, (2, 0): 128, (3, 0): 128, (4, 0): 128, (5, 0): 131,
			  (6, 0): 147, (0, 1): 149, (1, 1): 140}
	texts = ["ONE ROOM.", "MANY ORCS.", "A WHAT ROOM. " + WHAT, "TWO A.", "TWO B.", GENERIC, "X"]
	entries = [
		ent(17, 1, texts=["ONE ROOM."]),
		ent(128, 3, texts=["MANY ORCS."]),
		ent(131, 1, texts=["A WHAT ROOM. " + WHAT], generic=[WHAT]),
		ent(147, 1, texts=["TWO A.", "TWO B."]),
		ent(149, 1, generic=[GENERIC]),
		ent(140, 1, ok=0),
	]
	doc = run_case(tmp_path, values, texts, entries)
	assert doc["tier_a"] == "pass"
	assert [e["value"] for e in doc["events"]] == [17, 128, 131]
	assert [e["index"] for e in doc["events"]] == [0, 1, 2]
	assert doc["counts"]["cells_hooked"] == 5
	reasons = {(n["value"], n["reason"]) for n in doc["not_converted"]}
	assert reasons == {(147, poe.R_CONFLICT), (149, poe.R_GENERIC), (140, poe.R_NO_OK)}
	assert doc["counts"]["cells_not_converted"] == 3
	assert [t["value"] for t in doc["kept_thin"]] == [17, 131]


def test_cell_hook_is_at_frua_col_y_row_x_with_event_plus_one(tmp_path):
	values = {(5, 2): 128, (2, 7): 128}
	entries = [ent(128, 2, texts=["SLUMS."])]
	doc = run_case(tmp_path, values, ["SLUMS."], entries)
	g = geo_of(out_of(tmp_path))
	assert g.cell_special(2, 5) == 1 and g.cell_special(7, 2) == 1
	assert g.cell_special(5, 2) == 0 and g.cell_special(0, 0) == 0
	assert doc["events"][0]["frua_cells"] == [[2, 5], [7, 2]]
	assert doc["events"][0]["por_cells"] == [[5, 2], [2, 7]]


def test_every_event_reads_back_its_string_and_hooks_resolve(tmp_path):
	values = {(0, 0): 128, (1, 0): 129}
	entries = [ent(128, 1, texts=["ALPHA."]), ent(129, 1, texts=["BRAVO."])]
	run_case(tmp_path, values, ["ALPHA.", "BRAVO."], entries)
	g = geo_of(out_of(tmp_path))
	strings = g.strg_read()
	assert strings[0] == "ALPHA." and strings[1] == "BRAVO."
	assert g.message(0)["lines"] == [1] and g.message(1)["lines"] == [2]
	assert g.cell_special(0, 0) == 1 and g.cell_special(0, 1) == 2


def test_string_is_the_install_decode_not_a_copy_of_the_table(tmp_path):
	values = {(0, 0): 128}
	inst = make_case(tmp_path, values, ["INSTALL TEXT."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["TABLE TEXT."])])
	doc = poe.run(inst, table, out_of(tmp_path))
	assert doc["events"] == [] and doc["not_converted"][0]["reason"] == poe.R_DECODE
	assert "no ECL2.DAX block 20 payload" in doc["not_converted"][0]["detail"]


def test_sidecar_labels_every_event_observed_only_and_playable_false(tmp_path):
	doc = run_case(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])])
	assert doc["playable"] is False and doc["tier_c"] == "not-run"
	assert doc["hypothesis"] is True and doc["label"] == "observed-only"
	for e in doc["events"]:
		assert e["label"] == "observed-only" and e["hypothesis"] is True
		assert set(["value", "string", "source_runs", "ok_walks", "thin"]) <= set(e)
	assert doc["runtime_loaded"] is False and doc["engine_executed"] is False


def test_base_design_is_the_tier_a_design_and_only_events_differ(tmp_path):
	run_case(tmp_path, {(0, 0): 128, (3, 3): 129}, ["ONE.", "TWO."],
			 [ent(128, 1, texts=["ONE."]), ent(129, 1, texts=["TWO."])])
	out = out_of(tmp_path)
	base = (out / "base" / "POR2B20.DSN" / "GEO002.DAT").read_bytes()
	new = (out / "POR2B20.DSN" / "GEO002.DAT").read_bytes()
	assert base != new
	assert (out / "base" / "POR2B20.DSN" / "GAME001.DAT").read_bytes() == \
		(out / "POR2B20.DSN" / "GAME001.DAT").read_bytes()
	assert Geo.parse(base).encr == bytes(len(Geo.parse(base).encr))
	assert (out / "base" / "loss-report.md").is_file()


def test_report_is_deterministic(tmp_path):
	values, texts = {(0, 0): 128, (1, 0): 129}, ["ONE.", "TWO."]
	entries = [ent(128, 1, texts=["ONE."]), ent(129, 1, texts=["TWO."])]
	a = run_case(tmp_path / "a", values, texts, entries)
	b = run_case(tmp_path / "b", values, texts, entries)
	ja = (out_of(tmp_path / "a") / poe.OUT_JSON).read_bytes()
	jb = (out_of(tmp_path / "b") / poe.OUT_JSON).read_bytes()
	assert ja == jb and a["events"] == b["events"]


def test_outputs_hold_no_absolute_paths(tmp_path):
	import re
	run_case(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])])
	for name in (poe.OUT_JSON, poe.OUT_MD):
		text = (out_of(tmp_path) / name).read_text(encoding="utf-8")
		assert not re.search(r"[A-Za-z]:[\\/]", text), name
		assert str(tmp_path) not in text and "Pool of Radiance" not in text.replace(
			"Pool of Radiance (POOLRAD)", "")


# ---- limits: stop in observed-value order, report, no truncation ----------------

def test_a_string_over_the_frua_limit_stops_the_sequence_and_is_reported(tmp_path):
	long_text = ("ABCDEFGHIJKLMNOPQRSTUVWXYZ" * 20)[:339]     # over 337 characters
	values = {(0, 0): 1, (1, 0): 2, (2, 0): 3}
	texts = ["SHORT ONE.", long_text, "SHORT TWO."]
	entries = [ent(1, 1, texts=["SHORT ONE."]), ent(2, 1, texts=[long_text]),
			   ent(3, 1, texts=["SHORT TWO."])]
	doc = run_case(tmp_path, values, texts, entries)
	assert [e["value"] for e in doc["events"]] == [1]
	reasons = {n["value"]: n["reason"] for n in doc["not_converted"]}
	assert reasons == {2: poe.R_SIZE, 3: poe.R_SIZE}
	assert doc["limits"]["stopped_on_limit"] is True
	assert doc["strings_not_fitted"][0]["value"] == 2
	assert "337" in doc["strings_not_fitted"][0]["detail"]
	assert doc["tier_a"] == "pass"


def test_the_strg_body_cap_stops_in_value_order_and_nothing_is_truncated(tmp_path):
	n = 30
	texts = ["ROOM %02d. " % i + ("ABCDEFGHIJ" * 40)[:320] for i in range(n)]
	values = {(i % 16, i // 16): i + 1 for i in range(n)}       # values 1..30, one cell each
	entries = [ent(i + 1, 1, texts=[texts[i]]) for i in range(n)]
	doc = run_case(tmp_path, values, texts, entries)
	kept = len(doc["events"])
	assert 0 < kept < n
	assert [e["value"] for e in doc["events"]] == list(range(1, kept + 1))
	used = sum(e["packed_bytes"] for e in doc["events"])
	assert used <= 6762
	nxt = pte.packed_len(len(texts[kept]))
	assert used + nxt > 6762                                    # the next one really does not fit
	assert doc["limits"]["stopped_on_limit"] is True
	assert "body" in doc["strings_not_fitted"][0]["detail"]
	for e in doc["events"]:
		assert e["chars"] == len(texts[e["value"] - 1])         # nothing truncated
	later = [n_ for n_ in doc["not_converted"] if n_["value"] > kept + 1]
	assert later and all(n_["reason"] == poe.R_SIZE for n_ in later)


# ---- refusals: the table and the install must agree ----------------------------

def test_census_that_disagrees_with_the_install_is_refused(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst,
						[ent(128, 2, texts=["ALPHA."])])
	with pytest.raises(poe.Refusal, match="census disagrees"):
		poe.run(inst, table, out_of(tmp_path))


def test_table_for_another_block_is_refused(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])],
						sha="00" * 32)
	with pytest.raises(poe.Refusal, match="not this install's block"):
		poe.run(inst, table, out_of(tmp_path))


def test_a_file_that_is_not_the_table_schema_is_refused(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])],
						schema="openua.something-else")
	with pytest.raises(poe.Refusal, match="not a openua.por-observed-text-table"):
		poe.run(inst, table, out_of(tmp_path))


def test_output_inside_the_install_is_refused(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])])
	with pytest.raises(poe.Refusal, match="inside the install"):
		poe.run(inst, table, inst / "data" / "out")


def test_output_outside_a_data_folder_is_refused(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])])
	with pytest.raises(poe.Refusal, match="named 'data'"):
		poe.run(inst, table, tmp_path / "out")


def test_output_must_be_new_or_empty(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])])
	out = out_of(tmp_path)
	out.mkdir(parents=True)
	(out / "keep.txt").write_text("x", encoding="utf-8")
	with pytest.raises(poe.Refusal, match="not empty"):
		poe.run(inst, table, out)


def test_main_exit_codes_and_summary(tmp_path, capsys):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])])
	assert poe.main(["--install", str(inst), "--table", str(table),
					 "--out", str(out_of(tmp_path))]) == 0
	text = capsys.readouterr().out
	assert "tier-a: pass" in text and "tier-c: not-run" in text and "playable: false" in text
	assert "events built: 1; cells hooked: 1" in text
	code = poe.main(["--install", str(inst), "--table", str(tmp_path / "missing.json"),
					 "--out", str(out_of(tmp_path, "other"))])
	assert code == 2
	assert "refused:" in capsys.readouterr().err


def test_every_check_passes_on_a_synthetic_run(tmp_path):
	doc = run_case(tmp_path, {(0, 0): 128, (1, 0): 129}, ["ONE.", "TWO."],
				   [ent(128, 1, texts=["ONE."]), ent(129, 1, texts=["TWO."])])
	assert all(c["status"] == "pass" for c in doc["checks"]), doc["checks"]
	assert {c["id"] for c in doc["checks"]} >= {"hooks-read-back", "strg-round-trip-bytes",
												"loader-smoke", "base-tier-a"}
	assert check(doc, "loader-smoke")["status"] == "pass"


# ---- sharing: shared (default) and per-cell -------------------------------------

def test_default_sharing_is_shared_one_event_per_value(tmp_path):
	values = {(0, 0): 128, (1, 0): 128, (2, 0): 128, (3, 0): 129}
	doc = run_case(tmp_path, values, ["ONE.", "TWO."],
				   [ent(128, 3, texts=["ONE."]), ent(129, 1, texts=["TWO."])])
	assert doc["sharing"] == "shared" and doc["tier_a"] == "pass"
	assert [e["value"] for e in doc["events"]] == [128, 129]
	assert [e["cells_hooked"] for e in doc["events"]] == [3, 1]
	md = (out_of(tmp_path) / poe.OUT_MD).read_text(encoding="utf-8")
	assert "Sharing: per-cell" not in md and "event cap" not in md


def test_explicit_shared_writes_the_same_outputs_as_the_default(tmp_path):
	values, texts = {(0, 0): 128, (1, 0): 129, (2, 0): 129}, ["ONE.", "TWO."]
	entries = [ent(128, 1, texts=["ONE."]), ent(129, 2, texts=["TWO."])]
	inst = make_case(tmp_path, values, texts)
	table = write_table(tmp_path / "table.json", inst, entries)
	poe.run(inst, table, out_of(tmp_path))
	poe.run(inst, table, out_of(tmp_path, "explicit"), sharing="shared")
	for name in (poe.OUT_JSON, poe.OUT_MD):
		assert (out_of(tmp_path) / name).read_bytes() == \
			(out_of(tmp_path, "explicit") / name).read_bytes(), name
	a = (out_of(tmp_path) / "POR2B20.DSN" / "GEO002.DAT").read_bytes()
	b = (out_of(tmp_path, "explicit") / "POR2B20.DSN" / "GEO002.DAT").read_bytes()
	assert a == b


def test_default_sidecar_carries_the_sharing_field(tmp_path):
	doc = run_case(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])])
	assert doc["sharing"] == "shared"
	text = (out_of(tmp_path) / poe.OUT_JSON).read_text(encoding="utf-8")
	assert json.loads(text)["sharing"] == "shared"
	assert '"sharing": "shared",' in text


def test_per_cell_gives_one_event_per_cell_and_one_text_id_per_value(tmp_path):
	values = {(0, 0): 128, (1, 0): 128, (2, 0): 128, (3, 0): 129}
	doc = run_case(tmp_path, values, ["ONE.", "TWO."],
				   [ent(128, 3, texts=["ONE."]), ent(129, 1, texts=["TWO."])],
				   sharing=poe.PER_CELL)
	assert doc["tier_a"] == "pass" and doc["sharing"] == "per-cell"
	assert [e["value"] for e in doc["events"]] == [128, 128, 128, 129]
	assert [e["index"] for e in doc["events"]] == [0, 1, 2, 3]
	assert [e["string_index"] for e in doc["events"]] == [0, 0, 0, 1]
	assert [e["text_id"] for e in doc["events"]] == [1, 1, 1, 2]
	assert all(e["cells_hooked"] == 1 for e in doc["events"])
	assert doc["counts"]["events_built"] == 4 and doc["counts"]["cells_hooked"] == 4
	assert doc["limits"]["strg_slots_used"] == 2
	assert doc["limits"]["strg_body_used_bytes"] == \
		pte.packed_len(len("ONE.")) + pte.packed_len(len("TWO."))
	g = geo_of(out_of(tmp_path))
	assert g.strg_read()[:3] == ["ONE.", "TWO.", ""]
	for i, want in enumerate([1, 1, 1, 2]):
		assert g.message(i)["lines"] == [want]
	# PoR (x, y) -> FRUA cell (col=y, row=x), hook byte = event index + 1
	assert [g.cell_special(0, x) for x in range(4)] == [1, 2, 3, 4]
	assert g.cell_special(0, 4) == 0 and g.cell_special(1, 0) == 0
	assert all(c["status"] == "pass" for c in doc["checks"]), doc["checks"]


def test_per_cell_events_keep_the_observed_only_labels(tmp_path):
	doc = run_case(tmp_path, {(0, 0): 128, (1, 0): 128}, ["ALPHA."],
				   [ent(128, 2, texts=["ALPHA."])], sharing=poe.PER_CELL)
	assert doc["playable"] is False and doc["tier_c"] == "not-run"
	assert doc["hypothesis"] is True and doc["label"] == "observed-only"
	for e in doc["events"]:
		assert e["label"] == "observed-only" and e["hypothesis"] is True
	assert doc["runtime_loaded"] is False and doc["engine_executed"] is False
	assert any("Per-cell sharing" in t for t in doc["limitations"])


def test_per_cell_cap_stops_at_100_events_in_value_then_row_major_order(tmp_path):
	values = big_values([(1, 60), (2, 50)])          # 110 eligible cells
	texts = ["ALPHA.", "BRAVO."]
	entries = [ent(1, 60, texts=["ALPHA."]), ent(2, 50, texts=["BRAVO."])]
	doc = run_case(tmp_path, values, texts, entries, sharing=poe.PER_CELL)
	assert doc["tier_a"] == "pass"
	assert doc["counts"]["events_built"] == 100
	assert doc["counts"]["cells_hooked"] == 100
	assert doc["counts"]["cells_not_converted"] == 10
	assert doc["counts"]["not_converted_by_reason"] == {poe.R_CAP: 10}
	assert [e["value"] for e in doc["events"]].count(1) == 60
	v2 = sorted((p for p, v in values.items() if v == 2), key=lambda xy: (xy[1], xy[0]))
	hooked_v2 = [tuple(e["por_cells"][0]) for e in doc["events"] if e["value"] == 2]
	assert hooked_v2 == v2[:40]
	capped = [(n["value"], n["cells"]) for n in doc["not_converted"] if n["reason"] == poe.R_CAP]
	assert capped == [(2, 10)]
	g = geo_of(out_of(tmp_path))
	for x, y in v2[40:]:
		assert g.cell_special(y, x) == 0
	assert sum(1 for c in range(16) for r in range(16) if g.cell_special(c, r)) == 100
	assert "event cap" in (out_of(tmp_path) / poe.OUT_MD).read_text(encoding="utf-8")


def test_the_same_fixture_in_shared_mode_is_not_capped(tmp_path):
	values = big_values([(1, 60), (2, 50)])
	texts = ["ALPHA.", "BRAVO."]
	entries = [ent(1, 60, texts=["ALPHA."]), ent(2, 50, texts=["BRAVO."])]
	inst = make_case(tmp_path, values, texts)
	table = write_table(tmp_path / "table.json", inst, entries)
	doc = poe.run(inst, table, out_of(tmp_path), sharing="shared")
	assert doc["tier_a"] == "pass" and doc["counts"]["events_built"] == 2
	assert doc["counts"]["cells_hooked"] == 110 and doc["not_converted"] == []


def test_per_cell_report_and_sidecar_are_deterministic(tmp_path):
	values = big_values([(1, 60), (2, 50)])
	texts = ["ALPHA.", "BRAVO."]
	entries = [ent(1, 60, texts=["ALPHA."]), ent(2, 50, texts=["BRAVO."])]
	run_case(tmp_path / "a", values, texts, entries, sharing=poe.PER_CELL)
	run_case(tmp_path / "b", values, texts, entries, sharing=poe.PER_CELL)
	for name in (poe.OUT_JSON, poe.OUT_MD):
		assert (out_of(tmp_path / "a") / name).read_bytes() == \
			(out_of(tmp_path / "b") / name).read_bytes(), name


def test_unknown_sharing_mode_is_refused(tmp_path):
	inst = make_case(tmp_path, {(0, 0): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])])
	with pytest.raises(poe.Refusal, match="--sharing must be one of"):
		poe.run(inst, table, out_of(tmp_path), sharing="grouped")


def test_main_per_cell_flag_prints_the_cap_line(tmp_path, capsys):
	values = big_values([(1, 60), (2, 50)])
	inst = make_case(tmp_path, values, ["ALPHA.", "BRAVO."])
	table = write_table(tmp_path / "table.json", inst,
						[ent(1, 60, texts=["ALPHA."]), ent(2, 50, texts=["BRAVO."])])
	code = poe.main(["--install", str(inst), "--table", str(table),
					 "--out", str(out_of(tmp_path)), "--sharing", "per-cell"])
	assert code == 0
	text = capsys.readouterr().out
	assert "events built: 100; cells hooked: 100" in text
	assert "sharing: per-cell; cells unhooked by the event cap: 10" in text


# ---- classification of the real table (skipped without the install) ------------

@pytest.mark.skipif(not (RETAIL / "POOLRAD").is_dir() or not REAL_TABLE.is_file(),
					reason="needs the retail POOLRAD folder and the observed-text table")
def test_real_install_builds_eighteen_events_and_passes_tier_a(tmp_path):
	doc = poe.run(RETAIL / "POOLRAD", REAL_TABLE, out_of(tmp_path))
	assert doc["tier_a"] == "pass"
	assert doc["counts"]["events_built"] == 18
	assert doc["counts"]["cells_hooked"] == 141
	assert doc["counts"]["cells_not_converted"] == 17
	assert sorted(n["value"] for n in doc["not_converted"]) == [140, 143, 147, 149]
	assert [e["value"] for e in doc["events"]][:3] == [17, 128, 129]
	assert doc["playable"] is False and doc["tier_c"] == "not-run"
	assert [t["value"] for t in doc["kept_thin"]] == [17, 133, 136, 137, 138, 139, 141, 142, 148]


@pytest.mark.skipif(not (RETAIL / "POOLRAD").is_dir() or not REAL_TABLE.is_file(),
					reason="needs the retail POOLRAD folder and the observed-text table")
def test_real_install_per_cell_builds_the_cap_of_one_hundred_events(tmp_path):
	doc = poe.run(RETAIL / "POOLRAD", REAL_TABLE, out_of(tmp_path), sharing=poe.PER_CELL)
	assert doc["tier_a"] == "pass" and doc["sharing"] == "per-cell"
	assert doc["counts"]["events_built"] == 100
	assert doc["counts"]["cells_hooked"] == 100
	lost = {n["value"]: n["cells"] for n in doc["not_converted"] if n["reason"] == poe.R_CAP}
	assert lost == {146: 40, 148: 1}
	assert doc["playable"] is False and doc["tier_c"] == "not-run"


# ---- --start: the Tier A start cell, passed through to tools/por_to_frua --------
#
# The default run (no --start) is pinned to the sha256 of its outputs as the tool wrote
# them before --start existed, captured on the two fixtures below. A change to any
# default output on either sharing mode fails the pin.

import hashlib  # noqa: E402
import por_game001 as pg  # noqa: E402

START = "15,4,6"
PINNED_DEFAULT = {
	poe.SHARED: {
		"observed-events.json": "4dc309d8466794896bbedf77c2831608d629269ad0dd4157da5d005d3bd46dae",
		"observed-events.md": "e359b50974d7a9e6ba9c3d3001f3d101df3a6567b0b50f98edaac8f6345f91a0",
		"POR2B20.DSN/GEO002.DAT": "fdebfd9bc3665a6e63f82fdd4177fef308dd26e60673dbe13580eddabb732e89",
		"POR2B20.DSN/GAME001.DAT": "10afd76e52b82238248caec6c2d38b155019f58e53226322fb1d2e7c5ca972de",
		"base/POR2B20.DSN/GEO002.DAT": "1286f76798a6ae20211c5f9fb17f596823f687a55132544a637ef0c41591cadf",
	},
	poe.PER_CELL: {
		"observed-events.json": "feb19d232dd6f6e06f787ff76ed36434c8c894376d7148c0f88a539bc686fa24",
		"observed-events.md": "da83502418fb28f61fb95012a5c63d943e1d1f14bda6e1893953dc22fcba330d",
		"POR2B20.DSN/GEO002.DAT": "aefe7bc052f0bf4013070878081f3fd8070ce8db7f545de0145d00b9d7b06154",
		"POR2B20.DSN/GAME001.DAT": "10afd76e52b82238248caec6c2d38b155019f58e53226322fb1d2e7c5ca972de",
		"base/POR2B20.DSN/GEO002.DAT": "1286f76798a6ae20211c5f9fb17f596823f687a55132544a637ef0c41591cadf",
	},
}


def pin_case(tmp: Path, sharing: str) -> dict:
	"""The two fixtures the pins were captured on (one per sharing mode)."""
	if sharing == poe.SHARED:
		values = {(0, 0): 128, (1, 0): 129, (2, 0): 128}
		entries = [ent(128, 2, texts=["ONE."]), ent(129, 1, texts=["TWO."])]
	else:
		values = {(0, 0): 128, (1, 0): 128, (2, 0): 128, (3, 0): 129}
		entries = [ent(128, 3, texts=["ONE."]), ent(129, 1, texts=["TWO."])]
	return run_case(tmp, values, ["ONE.", "TWO."], entries, sharing=sharing)


@pytest.mark.parametrize("sharing", [poe.SHARED, poe.PER_CELL])
def test_flag_absent_is_byte_identical_to_the_explicit_unbound_baseline(tmp_path, sharing):
	pin_case(tmp_path, sharing)
	out = out_of(tmp_path)
	for name, want in PINNED_DEFAULT[sharing].items():
		assert hashlib.sha256((out / name).read_bytes()).hexdigest() == want, name
	# The explicit baseline: tools/por_to_frua called directly on the same install, no start.
	inst = tmp_path / "install" / "POOLRAD"
	direct = pf.generate(inst, tmp_path / "data" / "direct", area=2, block=20)
	assert direct["start"] is None
	for name in ("GAME001.DAT", "GEO002.DAT"):
		assert (out / "base" / "POR2B20.DSN" / name).read_bytes() == \
			(tmp_path / "data" / "direct" / "POR2B20.DSN" / name).read_bytes(), name
	doc = json.loads((out / poe.OUT_JSON).read_text(encoding="utf-8"))
	assert doc["base_design"]["start"] is None and "start_cell" not in doc["base_design"]
	assert not any(c["id"].endswith("start-readback") for c in doc["checks"])
	assert Geo.parse((out / "base" / "POR2B20.DSN" / "GEO002.DAT").read_bytes()).entry_point(0) \
		== (0, 0, 0)


def start_run(tmp: Path, values: dict, texts: list, entries: list, *,
			  start=START, sharing: str = poe.SHARED, allow: bool = False,
			  walls: dict = None) -> dict:
	"""run() with --start. `walls` maps (x, y) to the four (slot, door) edges, N E S W."""
	raw = geo_raw(lambda x, y: (*((walls or {}).get((x, y), ((0, 0),) * 4)),
								values.get((x, y), 0)))
	inst = make_install(tmp, geo2=dax(raw=raw))
	(inst / "ECL2.DAX").write_bytes(make_dax([(20, make_block([enc(t) for t in texts]))]))
	table = write_table(tmp / "table.json", inst, entries)
	return poe.run(inst, table, out_of(tmp), sharing=sharing, start_text=start,
				   allow_hooked_start=allow)


@pytest.mark.parametrize("sharing", [poe.SHARED, poe.PER_CELL])
def test_start_flag_is_recorded_and_read_back(tmp_path, sharing):
	doc = start_run(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])],
					sharing=sharing)
	assert doc["tier_a"] == "pass" and doc["sharing"] == sharing
	assert doc["base_design"]["start"] == [15, 4, 6]
	sc = doc["base_design"]["start_cell"]
	assert (sc["x"], sc["y"], sc["facing"]) == (15, 4, 6)
	assert sc["hooked"] is False and sc["hooked_event_indexes"] == []
	assert sc["plane2_value"] == 0 and sc["allow_hooked_start"] is False
	assert sc["policy"] == "start cell unhooked" and sc["start_source"] == "cli"
	assert check(doc, "start-readback")["status"] == "pass"
	assert check(doc, "base-start-readback")["status"] == "pass"
	assert all(c["status"] == "pass" for c in doc["checks"]), doc["checks"]
	out = out_of(tmp_path)
	assert geo_of(out).entry_point(0) == (15, 4, 6)
	base_geo = Geo.parse((out / "base" / "POR2B20.DSN" / "GEO002.DAT").read_bytes())
	assert base_geo.entry_point(0) == (15, 4, 6)
	game = pg.parse_game001((out / "POR2B20.DSN" / "GAME001.DAT").read_bytes())
	assert game["start_area"] == 2 and game["start_entry"] == 1
	assert geo_of(out).cell_special(0, 0) == 1          # the event hook is still written
	md = (out / poe.OUT_MD).read_text(encoding="utf-8")
	assert "- Start: bound at x=15, y=4, facing west (code 6)" in md
	assert "Whether the engine places the party on a hooked start cell" in \
		" ".join(doc["limitations"])


@pytest.mark.parametrize("text", ["16,0,2", "0,16,2", "3,3,1", "3,3", "a,b,c"])
def test_bad_start_is_refused_and_nothing_is_written(tmp_path, text):
	with pytest.raises(poe.Refusal):
		start_run(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])],
				  start=text)
	assert not out_of(tmp_path).exists()


def test_enclosed_start_is_refused_and_nothing_is_written(tmp_path):
	solid = ((5, 0), (5, 0), (5, 0), (5, 0))
	with pytest.raises(poe.Refusal, match="enclosed"):
		start_run(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])],
				  start="7,7,2", walls={(7, 7): solid})
	assert not out_of(tmp_path).exists()


@pytest.mark.parametrize("sharing", [poe.SHARED, poe.PER_CELL])
def test_hooked_start_is_refused_unless_allowed(tmp_path, sharing):
	with pytest.raises(poe.Refusal, match="--allow-hooked-start"):
		start_run(tmp_path, {(15, 4): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])],
				  sharing=sharing)
	assert not (out_of(tmp_path) / "base").exists()     # the base folder is removed again
	assert not (out_of(tmp_path) / "POR2B20.DSN").exists()


@pytest.mark.parametrize("sharing", [poe.SHARED, poe.PER_CELL])
def test_hooked_start_is_built_and_recorded_when_allowed(tmp_path, sharing):
	doc = start_run(tmp_path, {(15, 4): 128}, ["ALPHA."],
					[ent(128, 1, texts=["ALPHA."])], sharing=sharing, allow=True)
	assert doc["tier_a"] == "pass"
	sc = doc["base_design"]["start_cell"]
	assert sc["hooked"] is True and sc["hooked_event_indexes"] == [0]
	assert sc["plane2_value"] == 128 and sc["allow_hooked_start"] is True
	assert sc["policy"] == "hooked; allowed by --allow-hooked-start"
	assert doc["base_design"]["start"] == [15, 4, 6]
	assert check(doc, "hooks-read-back")["status"] == "pass"
	assert check(doc, "start-readback")["status"] == "pass"
	g = geo_of(out_of(tmp_path))
	assert g.cell_special(4, 15) == 1                   # FRUA (col=y, row=x) hook, event 0
	assert g.entry_point(0) == (15, 4, 6)


def test_unconverted_value_on_the_start_cell_is_not_a_hook(tmp_path):
	# One converted value elsewhere keeps the event list non-empty (a zero-event run
	# fails strg-round-trip-bytes with or without --start; not this test's subject).
	doc = start_run(tmp_path, {(15, 4): 149, (0, 0): 128}, [GENERIC, "ALPHA."],
					[ent(149, 1, generic=[GENERIC]), ent(128, 1, texts=["ALPHA."])])
	assert doc["tier_a"] == "pass" and [e["value"] for e in doc["events"]] == [128]
	sc = doc["base_design"]["start_cell"]
	assert sc["plane2_value"] == 149 and sc["hooked"] is False
	assert geo_of(out_of(tmp_path)).cell_special(4, 15) == 0    # FRUA (col=y, row=x)


def test_allow_hooked_start_needs_a_start(tmp_path):
	with pytest.raises(poe.Refusal, match="needs --start"):
		start_run(tmp_path, {(0, 0): 128}, ["ALPHA."], [ent(128, 1, texts=["ALPHA."])],
				  start=None, allow=True)


def test_main_start_flag_prints_the_start_line_and_refusal_exits_2(tmp_path, capsys):
	inst = make_case(tmp_path, {(15, 4): 128}, ["ALPHA."])
	table = write_table(tmp_path / "table.json", inst, [ent(128, 1, texts=["ALPHA."])])
	args = ["--install", str(inst), "--table", str(table), "--out", str(out_of(tmp_path))]
	assert poe.main(args + ["--start", "15,4,6"]) == 2
	assert "--allow-hooked-start" in capsys.readouterr().err
	assert not (out_of(tmp_path) / "base").exists()
	assert poe.main(args + ["--start", "15,4,6", "--allow-hooked-start"]) == 0
	text = capsys.readouterr().out
	assert "start: bound x=15 y=4 facing west (from --start); hooked: yes" in text
	assert "tier-a: pass" in text


@pytest.mark.skipif(not (RETAIL / "POOLRAD").is_dir() or not REAL_TABLE.is_file(),
					reason="needs the retail POOLRAD folder and the observed-text table")
def test_real_install_with_start_15_4_6_is_bound_and_unhooked(tmp_path):
	doc = poe.run(RETAIL / "POOLRAD", REAL_TABLE, out_of(tmp_path), start_text=START)
	assert doc["tier_a"] == "pass" and doc["base_design"]["start"] == [15, 4, 6]
	assert doc["base_design"]["start_cell"]["hooked"] is False
	assert doc["counts"]["events_built"] == 18 and doc["counts"]["cells_hooked"] == 141


# ---- --screen-class: labels per event and loss-report lines (T4.14) -------------
#
# Labelling only. The events, hooks and checks must be the same with or without the
# JSON. The screen JSON is written by hand here (schema, tool and label as the
# screen-class tool writes them); no real screenshot is read.

LOSS = poe.LOSS_SCREEN


def screen_row(value, classes=None, after_combat=0, after_menu=0):
	counts = {c: 0 for c in poe.SCREEN_CLASSES}
	counts.update(classes or {})
	return {"value": value, "classes": counts, "after_combat": after_combat,
			"after_menu": after_menu, "shots": sum(counts.values()),
			"flag": after_combat > 0 or after_menu > 0, "string": ""}


def write_screen(path: Path, rows: list, **over) -> Path:
	doc = {"schema": poe.SCREEN_SCHEMA, "schema_version": 1,
		   "tool": poe.SCREEN_TOOL, "label": "hypothesis", "playable": False,
		   "values": rows}
	doc.update(over)
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


def flag_rows() -> list:
	"""128: a menu after-screen; 129: a combat after-screen; 130: message only."""
	return [screen_row(128, {"menu": 1, "map-view": 2}, after_menu=1),
			screen_row(129, {"combat": 18, "map-view": 10}, after_combat=4),
			screen_row(130, {"message": 4})]


FLAG_VALUES = {(0, 0): 128, (1, 0): 129, (2, 0): 130}
FLAG_TEXTS = ["ALPHA.", "BRAVO.", "CHARLIE."]
FLAG_ENTRIES = [ent(128, 1, texts=["ALPHA."]), ent(129, 1, texts=["BRAVO."]),
				ent(130, 1, texts=["CHARLIE."])]


def flag_case(tmp: Path, rows=None):
	"""(install, table, screen-json path) for the three-value fixture."""
	inst = make_case(tmp, FLAG_VALUES, FLAG_TEXTS)
	table = write_table(tmp / "table.json", inst, FLAG_ENTRIES)
	screen = write_screen(tmp / "screen.json", flag_rows() if rows is None else rows)
	return inst, table, screen


def side_json(tmp: Path) -> dict:
	return json.loads((out_of(tmp) / poe.OUT_JSON).read_text(encoding="utf-8"))


def side_md(tmp: Path) -> str:
	return (out_of(tmp) / poe.OUT_MD).read_text(encoding="utf-8")


def test_flag_absent_adds_no_screen_fields(tmp_path):
	inst, table, _ = flag_case(tmp_path)
	doc = poe.run(inst, table, out_of(tmp_path))
	assert all("screen_class" not in e for e in doc["events"])
	assert "screen_class" not in doc["inputs"] and "screen_class" not in doc
	side = side_json(tmp_path)
	assert all("screen_class" not in e for e in side["events"])
	assert "screen_class" not in side["inputs"] and "screen_class" not in side
	md = side_md(tmp_path)
	assert "Observed screen class" not in md and "Loss report: observed" not in md
	assert LOSS not in md


def test_flag_present_adds_screen_class_per_event(tmp_path):
	inst, table, screen = flag_case(tmp_path)
	doc = poe.run(inst, table, out_of(tmp_path), screen_class_path=screen)
	by = {e["value"]: e["screen_class"] for e in doc["events"]}
	assert by[128] == {"classes": {"message": 0, "menu": 1, "combat": 0, "map-view": 2,
								   "other": 0},
					   "after_combat": 0, "after_menu": 1,
					   "starts_combat_observed": False, "menu_or_encounter_observed": True}
	assert by[129]["starts_combat_observed"] is True
	assert by[129]["menu_or_encounter_observed"] is False
	assert by[129]["classes"]["combat"] == 18
	assert by[130]["starts_combat_observed"] is False
	assert by[130]["menu_or_encounter_observed"] is False
	assert doc["screen_class"]["flagged_values"] == [128, 129]
	side = side_json(tmp_path)
	assert side["inputs"]["screen_class"]["schema"] == poe.SCREEN_SCHEMA
	assert side["inputs"]["screen_class"]["sha256"] == \
		hashlib.sha256(screen.read_bytes()).hexdigest()
	assert [e["screen_class"]["starts_combat_observed"] for e in side["events"]] == \
		[False, True, False]


def test_flag_present_writes_one_loss_line_per_combat_or_menu_value(tmp_path):
	inst, table, screen = flag_case(tmp_path)
	doc = poe.run(inst, table, out_of(tmp_path), screen_class_path=screen)
	assert [n["value"] for n in doc["screen_class"]["loss_report"]] == [128, 129]
	md = side_md(tmp_path)
	assert "- value 128 (event 0): %s." % LOSS in md
	assert "- value 129 (event 1): %s." % LOSS in md
	assert md.count(LOSS) == 2
	assert ("observed screen includes a combat/menu: the converted message is only the first "
			"screen; the engine behaviour of this value is not converted") in md
	assert "| 1 | 129 | 0 | 0 | 18 | 10 | 0 | yes | no |" in md


def test_flag_does_not_change_events_hooks_or_design_bytes(tmp_path):
	a, b = tmp_path / "a", tmp_path / "b"
	inst, table, _ = flag_case(a)
	plain = poe.run(inst, table, out_of(a))
	inst_b, table_b, screen_b = flag_case(b)
	flagged = poe.run(inst_b, table_b, out_of(b), screen_class_path=screen_b)
	stripped = [{k: v for k, v in e.items() if k != "screen_class"} for e in flagged["events"]]
	assert stripped == plain["events"]
	assert flagged["checks"] == plain["checks"] and flagged["tier_a"] == plain["tier_a"]
	for name in ("GEO002.DAT", "GAME001.DAT"):
		assert (out_of(a) / "POR2B20.DSN" / name).read_bytes() == \
			(out_of(b) / "POR2B20.DSN" / name).read_bytes(), name


def test_per_cell_loss_line_names_every_event_of_the_value(tmp_path):
	values = {(0, 0): 129, (1, 0): 129, (2, 0): 128}
	entries = [ent(128, 1, texts=["ALPHA."]), ent(129, 2, texts=["BRAVO."])]
	inst = make_case(tmp_path, values, ["ALPHA.", "BRAVO."])
	table = write_table(tmp_path / "table.json", inst, entries)
	screen = write_screen(tmp_path / "screen.json",
						  [screen_row(129, {"combat": 3}, after_combat=1)])
	doc = poe.run(inst, table, out_of(tmp_path), sharing=poe.PER_CELL,
				  screen_class_path=screen)
	ev129 = [e["index"] for e in doc["events"] if e["value"] == 129]
	assert len(ev129) == 2
	md = side_md(tmp_path)
	assert "- value 129 (event %s): %s." % (", ".join(map(str, ev129)), LOSS) in md
	assert md.count(LOSS) == 1
	assert doc["screen_class"]["flagged_values"] == [129]


def test_value_absent_from_the_json_gets_null(tmp_path):
	inst, table, _ = flag_case(tmp_path)
	screen = write_screen(tmp_path / "screen.json", [flag_rows()[1]])  # only 129
	doc = poe.run(inst, table, out_of(tmp_path), screen_class_path=screen)
	by = {e["value"]: e["screen_class"] for e in doc["events"]}
	assert by[128] is None and by[130] is None
	assert by[129]["starts_combat_observed"] is True
	side = side_json(tmp_path)
	assert side["events"][0]["screen_class"] is None
	assert "| 0 | 128 | - | - | - | - | - | not in JSON | not in JSON |" in side_md(tmp_path)
	assert doc["screen_class"]["flagged_values"] == [129]


def test_a_value_with_no_combat_or_menu_is_not_in_the_loss_report(tmp_path):
	inst, table, _ = flag_case(tmp_path)
	screen = write_screen(tmp_path / "screen.json", [flag_rows()[2]])  # 130: message only
	doc = poe.run(inst, table, out_of(tmp_path), screen_class_path=screen)
	assert doc["screen_class"] == {"loss_report": [], "flagged_values": []}
	md = side_md(tmp_path)
	assert LOSS not in md
	assert "- none: no plane-2 value of this install has a combat or menu after-screen." in md


@pytest.mark.parametrize("case", ["not-json", "schema", "tool", "label", "version",
								  "no-values", "missing-class", "duplicate", "bool-count"])
def test_bad_screen_class_json_is_refused_and_nothing_is_written(tmp_path, case):
	inst, table, _ = flag_case(tmp_path)
	path = tmp_path / "screen.json"
	rows = flag_rows()
	if case == "not-json":
		path.write_text("{not json", encoding="utf-8")
	elif case == "schema":
		write_screen(path, rows, schema="openua.por-observed-text-table")
	elif case == "tool":
		write_screen(path, rows, tool="tools/por_observed_text_table.py")
	elif case == "label":
		write_screen(path, rows, label="observed")
	elif case == "version":
		write_screen(path, rows, schema_version=2)
	elif case == "no-values":
		write_screen(path, rows, values="not a list")
	elif case == "missing-class":
		bad = flag_rows()
		del bad[1]["classes"]["combat"]
		write_screen(path, bad)
	elif case == "duplicate":
		write_screen(path, rows + [rows[0]])
	elif case == "bool-count":
		bad = flag_rows()
		bad[0]["classes"]["menu"] = True
		write_screen(path, bad)
	with pytest.raises(poe.Refusal):
		poe.run(inst, table, out_of(tmp_path), screen_class_path=path)
	assert not out_of(tmp_path).exists()


def test_refused_screen_class_names_the_error_and_main_exits_2(tmp_path, capsys):
	inst, table, _ = flag_case(tmp_path)
	path = write_screen(tmp_path / "screen.json", flag_rows(), tool="tools/other.py")
	assert poe.main(["--install", str(inst), "--table", str(table), "--out",
					 str(out_of(tmp_path)), "--screen-class", str(path)]) == 2
	err = capsys.readouterr().err
	assert "refused: --screen-class was not written by tools/por_observed_screen_class.py" in err
	assert not out_of(tmp_path).exists()


def test_main_screen_class_prints_the_flagged_values(tmp_path, capsys):
	inst, table, screen = flag_case(tmp_path)
	assert poe.main(["--install", str(inst), "--table", str(table), "--out",
					 str(out_of(tmp_path)), "--screen-class", str(screen)]) == 0
	out = capsys.readouterr().out
	assert ("screen class: 3 value(s) in the JSON; flagged values: 128, 129 "
			"(loss-report lines: 2)") in out


REAL_SCREEN = REPO / "data" / "work" / "por-observed-screen-class" / "observed-screen-class.json"


@pytest.mark.skipif(not (RETAIL / "POOLRAD").is_dir() or not REAL_TABLE.is_file()
					or not REAL_SCREEN.is_file(),
					reason="needs the retail POOLRAD folder, the observed-text table and the "
						   "observed-screen-class JSON")
def test_real_install_start_15_4_6_with_screen_class_flags_128_and_129(tmp_path):
	doc = poe.run(RETAIL / "POOLRAD", REAL_TABLE, out_of(tmp_path), start_text=START,
				  screen_class_path=REAL_SCREEN)
	assert doc["tier_a"] == "pass" and doc["counts"]["events_built"] == 18
	flagged = {e["value"]: e["screen_class"] for e in doc["events"]
			   if e["screen_class"] and (e["screen_class"]["starts_combat_observed"]
										 or e["screen_class"]["menu_or_encounter_observed"])}
	assert sorted(flagged) == [128, 129]
	assert flagged[129]["starts_combat_observed"] is True
	assert flagged[128]["menu_or_encounter_observed"] is True
	assert doc["screen_class"]["flagged_values"] == [128, 129]


# ---- --pictures: the observed picture per event and loss-report lines (T4.15) ---
#
# A hint only. The events, hooks and checks must be the same with or without the JSON.
# The picture JSON is written by hand here (schema, status and shot_rows as
# tools/por_event_picture_match.py writes them); no real screenshot is read.

PIC_LINE = "observed picture %s block %d: " + poe.LOSS_PICTURE


def pic(digest, identities, shots):
	return {"digest": digest, "size": [88, 88], "shots": shots, "identities": identities}


def pval(plane2, pictures, status=None):
	return {"plane2": plane2, "status": status or ("picture" if pictures else "no-picture"),
			"shots": 1, "decoded": 1, "matched": 1 if pictures else 0,
			"distinct_pictures": len(pictures), "pictures": pictures}


def shot(plane2, digest, agree=1.0, match=True):
	return {"plane2": plane2, "best": {"digest": digest, "agree": agree, "match": match,
									  "family": "PIC", "file": "PIC1.DAX", "block_id": 4}}


PICTURE_ROWS = [
	pval(128, []),                                                      # in JSON, no picture
	pval(129, [pic("d129", [["PIC1.DAX", 4, 6], ["PIC2.DAX", 4, 12]], 12)]),
	pval(130, [pic("d130a", [["PIC1.DAX", 2, 3], ["PIC2.DAX", 2, 4]], 13),
			   pic("d130b", [["PIC1.DAX", 4, 6], ["PIC2.DAX", 4, 12]], 2)], status="conflict"),
]
PICTURE_SHOTS = [shot(129, "d129", 1.0), shot(129, "d129", 0.99), shot(129, "d129", 0.5, False),
				 shot(130, "d130a", 1.0), shot(130, "d130b", 0.995)]


def write_pictures(path: Path, rows: list, shot_rows=None, **over) -> Path:
	doc = {"schema": poe.PICTURE_SCHEMA, "schema_version": 1, "status": "hypothesis",
		   "playable": False, "accepted": False,
		   "hypothesis": {"id": "Q", "label": "hypothesis"}, "values": rows,
		   "shot_rows": PICTURE_SHOTS if shot_rows is None else shot_rows}
	doc.update(over)
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


def picture_case(tmp: Path, rows=None):
	"""(install, table, picture-json path) for the three-value flag fixture."""
	inst = make_case(tmp, FLAG_VALUES, FLAG_TEXTS)
	table = write_table(tmp / "table.json", inst, FLAG_ENTRIES)
	pics = write_pictures(tmp / "pictures.json", PICTURE_ROWS if rows is None else rows)
	return inst, table, pics


def test_pictures_flag_absent_adds_no_picture_fields(tmp_path):
	inst, table, _ = picture_case(tmp_path)
	doc = poe.run(inst, table, out_of(tmp_path))
	assert all("observed_picture" not in e for e in doc["events"])
	assert "pictures" not in doc["inputs"] and "observed_picture" not in doc
	side = side_json(tmp_path)
	assert all("observed_picture" not in e for e in side["events"])
	assert "pictures" not in side["inputs"] and "observed_picture" not in side
	md = side_md(tmp_path)
	assert "Observed picture" not in md and "Loss report: observed picture" not in md
	assert "observed picture " not in md


def test_pictures_flag_present_adds_observed_picture_per_event(tmp_path):
	inst, table, pics = picture_case(tmp_path)
	doc = poe.run(inst, table, out_of(tmp_path), pictures_path=pics)
	by = {e["value"]: e["observed_picture"] for e in doc["events"]}
	assert by[128] is None                       # in the JSON, no picture
	assert by[129] == {"status": "picture", "family": "PIC", "block_id": 4,
					   "match_score": 0.99, "shots": 12}
	assert by[130]["status"] == "conflict"
	assert by[130]["candidates"] == [
		{"family": "PIC", "block_id": 2, "match_score": 1.0, "shots": 13},
		{"family": "PIC", "block_id": 4, "match_score": 0.995, "shots": 2}]
	side = side_json(tmp_path)
	assert side["inputs"]["pictures"]["schema"] == poe.PICTURE_SCHEMA
	assert side["inputs"]["pictures"]["sha256"] == hashlib.sha256(pics.read_bytes()).hexdigest()
	assert side["inputs"]["pictures"]["values_listed"] == [128, 129, 130]
	assert [e["observed_picture"] is not None for e in side["events"]] == [False, True, True]
	assert side["observed_picture"]["events_with_picture"] == [1, 2]
	md = side_md(tmp_path)
	assert "| 1 | 129 | PIC block 4 | 0.9900 | 12 |" in md
	assert "| 2 | 130 | conflict: PIC block 2 (13 shots) / PIC block 4 (2 shots) | - | 15 |" in md
	assert "| 0 | 128 | none | - | - |" in md


def test_pictures_absent_values_are_null_and_not_in_json_is_shown(tmp_path):
	inst, table, _ = picture_case(tmp_path)
	pics = write_pictures(tmp_path / "pictures.json", [PICTURE_ROWS[1]])  # only 129
	doc = poe.run(inst, table, out_of(tmp_path), pictures_path=pics)
	by = {e["value"]: e["observed_picture"] for e in doc["events"]}
	assert by[128] is None and by[130] is None
	assert by[129]["block_id"] == 4
	side = side_json(tmp_path)
	assert side["events"][0]["observed_picture"] is None
	md = side_md(tmp_path)
	assert "| 0 | 128 | not in JSON | - | - |" in md
	assert "| 2 | 130 | not in JSON | - | - |" in md


def test_pictures_one_loss_line_per_event_with_a_picture(tmp_path):
	inst, table, pics = picture_case(tmp_path)
	doc = poe.run(inst, table, out_of(tmp_path), pictures_path=pics)
	loss = doc["observed_picture"]["loss_report"]
	assert [(n["event"], n["value"]) for n in loss] == [(1, 129), (2, 130)]
	md = side_md(tmp_path)
	assert "- event 1 (value 129): %s." % (PIC_LINE % ("PIC", 4)) in md
	assert ("- event 2 (value 130): observed picture conflict: PIC block 2 and PIC block 4: %s."
			% poe.LOSS_PICTURE) in md
	assert md.count(poe.LOSS_PICTURE) == 2
	assert "- none: no event of this build has an observed picture" not in md


def test_pictures_no_loss_line_for_a_value_without_a_picture(tmp_path):
	inst, table, _ = picture_case(tmp_path)
	pics = write_pictures(tmp_path / "pictures.json", [PICTURE_ROWS[0]])  # 128: no picture
	doc = poe.run(inst, table, out_of(tmp_path), pictures_path=pics)
	assert doc["observed_picture"] == {"loss_report": [], "events_with_picture": []}
	md = side_md(tmp_path)
	assert poe.LOSS_PICTURE not in md
	assert "- none: no event of this build has an observed picture in the JSON." in md


def test_pictures_do_not_change_events_hooks_or_design_bytes(tmp_path):
	a, b = tmp_path / "a", tmp_path / "b"
	inst, table, _ = flag_case(a)
	plain = poe.run(inst, table, out_of(a))
	inst_b, table_b, _ = flag_case(b)
	pics = write_pictures(b / "pictures.json", PICTURE_ROWS)
	flagged = poe.run(inst_b, table_b, out_of(b), pictures_path=pics)
	stripped = [{k: v for k, v in e.items() if k != "observed_picture"} for e in flagged["events"]]
	assert stripped == plain["events"]
	assert flagged["checks"] == plain["checks"] and flagged["tier_a"] == plain["tier_a"]
	for name in ("GEO002.DAT", "GAME001.DAT"):
		assert (out_of(a) / "POR2B20.DSN" / name).read_bytes() == \
			(out_of(b) / "POR2B20.DSN" / name).read_bytes(), name


@pytest.mark.parametrize("sharing", [poe.SHARED, poe.PER_CELL])
def test_pictures_per_cell_gives_one_loss_line_per_event(tmp_path, sharing):
	values = {(0, 0): 129, (1, 0): 129, (2, 0): 128}
	entries = [ent(128, 1, texts=["ALPHA."]), ent(129, 2, texts=["BRAVO."])]
	inst = make_case(tmp_path, values, ["ALPHA.", "BRAVO."])
	table = write_table(tmp_path / "table.json", inst, entries)
	pics = write_pictures(tmp_path / "pictures.json", [PICTURE_ROWS[1]])
	doc = poe.run(inst, table, out_of(tmp_path), sharing=sharing, pictures_path=pics)
	ev129 = [e["index"] for e in doc["events"] if e["value"] == 129]
	assert len(ev129) == (2 if sharing == poe.PER_CELL else 1)
	assert [n["event"] for n in doc["observed_picture"]["loss_report"]] == ev129
	assert side_md(tmp_path).count(poe.LOSS_PICTURE) == len(ev129)
	assert all(e["observed_picture"]["block_id"] == 4
			   for e in doc["events"] if e["value"] == 129)


@pytest.mark.parametrize("sharing", [poe.SHARED, poe.PER_CELL])
def test_pictures_combined_with_screen_class_keeps_both_and_changes_neither(tmp_path, sharing):
	a, b = tmp_path / "a", tmp_path / "b"
	inst, table, screen = flag_case(a)
	screen_only = poe.run(inst, table, out_of(a), sharing=sharing, screen_class_path=screen)
	inst_b, table_b, screen_b = flag_case(b)
	pics = write_pictures(b / "pictures.json", PICTURE_ROWS)
	both = poe.run(inst_b, table_b, out_of(b), sharing=sharing, screen_class_path=screen_b,
				   pictures_path=pics)
	for e in both["events"]:
		assert "screen_class" in e and "observed_picture" in e
	assert [{k: v for k, v in e.items() if k != "observed_picture"}
			for e in both["events"]] == screen_only["events"]
	assert both["screen_class"] == screen_only["screen_class"]
	assert [n["value"] for n in both["screen_class"]["loss_report"]] == [128, 129]
	md = side_md(b)
	assert md.count(LOSS) == 2 and md.count(poe.LOSS_PICTURE) == 2
	assert md.index("## Observed screen class") < md.index("## Observed picture (--pictures)")
	assert md.index("## Observed picture (--pictures)") < md.index("## Not converted")


def test_pictures_non_json_is_refused_and_nothing_is_written(tmp_path):
	inst, table, _ = picture_case(tmp_path)
	path = tmp_path / "pictures.json"
	path.write_text("{not json", encoding="utf-8")
	with pytest.raises(poe.Refusal, match="--pictures cannot be read as JSON"):
		poe.run(inst, table, out_of(tmp_path), pictures_path=path)
	assert not out_of(tmp_path).exists()


@pytest.mark.parametrize("case", ["schema", "tool", "version", "label", "no-shot-rows",
								  "no-values", "duplicate", "no-identities", "missing-block",
								  "string-block", "bool-block", "negative-block", "mixed-blocks",
								  "no-digest", "bad-shots", "not-a-picture"])
def test_bad_pictures_json_is_refused_and_nothing_is_written(tmp_path, case):
	inst, table, _ = picture_case(tmp_path)
	path = tmp_path / "pictures.json"
	rows = [dict(r, pictures=[dict(p) for p in r["pictures"]]) for r in PICTURE_ROWS]
	first = rows[1]["pictures"][0]
	if case == "schema":
		write_pictures(path, rows, schema="openua.por-observed-text-table")
	elif case == "tool":
		write_pictures(path, rows, tool="tools/por_observed_text_table.py")
	elif case == "version":
		write_pictures(path, rows, schema_version=2)
	elif case == "label":
		write_pictures(path, rows, status="measured", hypothesis={"id": "Q", "label": "x"})
	elif case == "no-shot-rows":
		doc = {"schema": poe.PICTURE_SCHEMA, "schema_version": 1, "status": "hypothesis",
			   "hypothesis": {"id": "Q", "label": "hypothesis"}, "values": rows}
		path.write_text(json.dumps(doc), encoding="utf-8")
	elif case == "no-values":
		write_pictures(path, "not a list")
	elif case == "duplicate":
		write_pictures(path, rows + [rows[0]])
	elif case == "no-identities":
		first["identities"] = []
		write_pictures(path, rows)
	elif case == "missing-block":
		first["identities"] = [["PIC1.DAX"]]
		write_pictures(path, rows)
	elif case == "string-block":
		first["identities"] = [["PIC1.DAX", "4"]]
		write_pictures(path, rows)
	elif case == "bool-block":
		first["identities"] = [["PIC1.DAX", True]]
		write_pictures(path, rows)
	elif case == "negative-block":
		first["identities"] = [["PIC1.DAX", -1]]
		write_pictures(path, rows)
	elif case == "mixed-blocks":
		first["identities"] = [["PIC1.DAX", 4], ["PIC2.DAX", 5]]
		write_pictures(path, rows)
	elif case == "no-digest":
		del first["digest"]
		write_pictures(path, rows)
	elif case == "bad-shots":
		first["shots"] = "12"
		write_pictures(path, rows)
	elif case == "not-a-picture":
		rows[1]["pictures"] = ["PIC1.DAX"]
		write_pictures(path, rows)
	with pytest.raises(poe.Refusal):
		poe.run(inst, table, out_of(tmp_path), pictures_path=path)
	assert not out_of(tmp_path).exists()


def test_refused_pictures_names_the_error_and_main_exits_2(tmp_path, capsys):
	inst, table, _ = picture_case(tmp_path)
	path = write_pictures(tmp_path / "pictures.json", PICTURE_ROWS, tool="tools/other.py")
	assert poe.main(["--install", str(inst), "--table", str(table), "--out",
					 str(out_of(tmp_path)), "--pictures", str(path)]) == 2
	err = capsys.readouterr().err
	assert "refused: --pictures was not written by tools/por_event_picture_match.py" in err
	assert not out_of(tmp_path).exists()


def test_main_pictures_prints_the_events_with_a_picture(tmp_path, capsys):
	inst, table, pics = picture_case(tmp_path)
	assert poe.main(["--install", str(inst), "--table", str(table), "--out",
					 str(out_of(tmp_path)), "--pictures", str(pics)]) == 0
	out = capsys.readouterr().out
	assert ("pictures: 3 value(s) in the JSON; events with a picture: 1, 2 "
			"(loss-report lines: 2)") in out


REAL_PICTURES = REPO / "data" / "work" / "por-event-picture-match" / "por_event_picture_match.json"


@pytest.mark.skipif(not (RETAIL / "POOLRAD").is_dir() or not REAL_TABLE.is_file()
					or not REAL_SCREEN.is_file() or not REAL_PICTURES.is_file(),
					reason="needs the retail POOLRAD folder, the observed-text table, the "
						   "observed-screen-class JSON and the event-picture-match JSON")
def test_real_install_start_screen_class_and_pictures(tmp_path):
	doc = poe.run(RETAIL / "POOLRAD", REAL_TABLE, out_of(tmp_path), start_text=START,
				  screen_class_path=REAL_SCREEN, pictures_path=REAL_PICTURES)
	assert doc["tier_a"] == "pass" and doc["counts"]["events_built"] == 18
	with_pic = {e["value"]: e["observed_picture"]["block_id"] for e in doc["events"]
				if e["observed_picture"] is not None and
				e["observed_picture"]["status"] == "picture"}
	assert with_pic[129] == 4 and with_pic[137] == 4 and with_pic[141] == 4
	assert with_pic[138] == 6 and with_pic[142] == 6
	assert [e["observed_picture"]["status"] for e in doc["events"]
			if e["value"] == 130] == ["conflict"]
	assert doc["screen_class"]["flagged_values"] == [128, 129]
