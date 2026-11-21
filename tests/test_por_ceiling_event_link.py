"""Tests for tools/por_ceiling_event_link.py (T9.1).

Synthetic reports only, built in tmp_path: a ceiling-walked report, a text-gate output and an
observed-screen-class output with the same key shapes as the real files. The one real-data
test skips when the data folders are absent. It only reads them and writes under tmp_path.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import por_ceiling_event_link as pcel

REPO = Path(__file__).resolve().parents[1]
REAL_WALKED = [
	REPO / "data" / "work" / "por-ceiling-walked" / "ceiling-walked.json",
	REPO / "data" / "work" / "por-ceiling-walked-oos" / "ceiling-walked.json",
]
REAL_GATES = [
	REPO / "data" / "work" / "por-text" / "gate-reload12" / "text-gate.json",
	REPO / "data" / "work" / "por-text" / "gate-oos-ecl2" / "text-gate.json",
]
REAL_SCREEN = REPO / "data" / "work" / "por-observed-screen-class" / "observed-screen-class.json"

ORC = "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS."
ROOM = "THIS LARGE ROOM IS APPARENTLY EMPTY."
SLUMS = "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN.  SMALL, UGLY THINGS SCURRY FROM BENEATH YOUR FEET."
PRESS = pcel.PRESS
WHAT = pcel.WHAT


def after(label, colour=None, measurable=None, file="shots/cell001-after.png"):
	if measurable is None:
		measurable = label not in ("not-a-map-view", "view-covered")
	return {"label": label, "label_colour": colour, "measurable": measurable, "file": file}


def cell(run, index, plane2, aft, x=0, y=0, facing=0, status="ok", abnormal=False, block="GEO2.DAX/20"):
	return {"run": run, "index": index, "plane2": plane2, "block": block, "x": x, "y": y,
	        "facing": facing, "status": status, "events_abnormal_after": abnormal, "after": aft}


def gate_cell(run, index, exact, x=0, y=0, facing=0, block="GEO2.DAX/20", status="ok"):
	return {"run": run, "index": index, "block": block, "x": x, "y": y, "facing": facing,
	        "status": status, "exact_strings": list(exact)}


def shot(run, file, cls, bar, reason="", kind="after"):
	return {"run": run, "file": file, "kind": kind, "class": cls, "bar": bar, "reason": reason}


def write(path: Path, doc):
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


def fixture(tmp_path: Path, cells, gates, shots, walked_schema=pcel.WALKED_SCHEMA):
	"""Write the three inputs under tmp_path/data/work and return their paths and the out folder."""
	base = tmp_path / "data" / "work"
	w = write(base / "walked" / "w.json", {"schema": walked_schema, "cells": cells})
	g = write(base / "gate" / "g.json", {"schema": pcel.GATE_SCHEMA, "cells": gates})
	s = write(base / "screen" / "s.json", {"schema": pcel.SCREEN_SCHEMA, "shots": shots})
	return [w], [g], s, tmp_path / "data" / "out"


def run(tmp_path, cells, gates, shots, **kw):
	walked, gs, s, out = fixture(tmp_path, cells, gates, shots, **kw)
	return pcel.run_link(walked, gs, s, out)


# ---------- unit helpers ----------

@pytest.mark.parametrize("aft,expected", [
	(after("row0-colour", 8), "dark"),
	(after("row0-colour", 4), "other-colour"),
	(after("white", 15), "white"),
	(after("cyan", 11), "cyan"),
	(after("not-a-map-view"), "unmeasurable"),
	(after("view-covered"), "unmeasurable"),
	({"label": "row0-colour", "label_colour": 8, "measurable": False}, "unmeasurable"),
])
def test_colour_class_mapping(aft, expected):
	assert pcel.colour_class(aft) == expected


@pytest.mark.parametrize("shot_,expected", [
	(shot("r", "f", "map-view", "AREA", "empty-pane"), "map-view-empty-pane"),
	(shot("r", "f", "message", "AREA", "text-in-pane"), "map-view-with-text"),
	(shot("r", "f", "message", "PRESS", "press-prompt"), "event-prompt-screen"),
	(shot("r", "f", "combat", "MOVE", "grey-battlefield-move-bar"), "combat-or-menu"),
	(shot("r", "f", "menu", "CMD", "encounter-command-bar"), "combat-or-menu"),
	(None, "no-screen"),
])
def test_screen_kind_mapping(shot_, expected):
	assert pcel.screen_kind(shot_) == expected


def test_prompts_are_not_event_text():
	exact = [PRESS, ORC, WHAT, ORC]
	assert pcel.specific_strings(exact) == [ORC]
	assert pcel.prompt_strings(exact) == [PRESS, WHAT]
	assert pcel.specific_strings(None) == []


def test_tag_of_known_and_unknown_text():
	assert pcel.tag_of(ORC) == "encounter"
	assert pcel.tag_of(ROOM) == "interior"
	assert pcel.tag_of(SLUMS) == "outdoor"
	assert pcel.tag_of("SOMETHING NEW AND UNLISTED.") == "unclassified"


def test_scene_of():
	assert pcel.scene_of([]) == "no-event-text"
	assert pcel.scene_of(["interior", "encounter"]) == "interior-or-encounter"
	assert pcel.scene_of(["outdoor"]) == "outdoor"
	assert pcel.scene_of(["outdoor", "interior"]) == "other-or-mixed"


def test_colour_and_screen_kind_are_not_mixed_up():
	# A measurable view is a map view with text or empty pane; the colour alone says nothing about the pane.
	a = after("row0-colour", 8)
	assert pcel.colour_class(a) == "dark"
	assert pcel.screen_kind(shot("r", "f", "message", "AREA", "text-in-pane")) == "map-view-with-text"


# ---------- end to end, synthetic ----------

def test_contradicted_when_interior_text_is_white(tmp_path):
	cells = [
		cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1),
		cell("ev-a", 2, 146, after("white", 15, file="shots/c2.png"), x=2),
		cell("ev-a", 3, 128, after("white", 15, file="shots/c3.png"), x=3),
	]
	gates = [gate_cell("ev-a", 1, [PRESS, ORC], x=1), gate_cell("ev-a", 2, [PRESS, ROOM], x=2),
	         gate_cell("ev-a", 3, [PRESS, SLUMS], x=3)]
	shots = [shot("ev-a", "shots/c1.png", "message", "AREA", "text-in-pane"),
	         shot("ev-a", "shots/c2.png", "message", "AREA", "text-in-pane"),
	         shot("ev-a", "shots/c3.png", "map-view", "AREA", "empty-pane")]
	rep = run(tmp_path, cells, gates, shots)
	h = rep["hypothesis"]
	assert h["verdict"] == "contradicted"
	ie = rep["interior_encounter_test"]
	assert ie["nondark_measurable_records"] == 1
	assert ie["nondark_measurable_by_text"] == {ROOM: {"white": 1}}
	assert rep["dark"]["records"] == 1
	assert rep["dark"]["with_pane_text"] == 1
	assert rep["dark"]["screen_kind"]["map-view-with-text"] == 1


def test_supported_when_interior_or_encounter_is_exactly_the_dark_set(tmp_path):
	cells = [
		cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1),
		cell("ev-a", 2, 137, after("row0-colour", 8, file="shots/c2.png"), x=2),
		cell("ev-a", 3, 128, after("white", 15, file="shots/c3.png"), x=3),
		cell("ev-a", 4, 149, after("white", 15, file="shots/c4.png"), x=4),
	]
	gates = [gate_cell("ev-a", 1, [PRESS, ORC], x=1),
	         gate_cell("ev-a", 2, [PRESS, "A LARGE ORC RAISES HIS HEAD AND SNARLS, 'HOW DARE YOU BREAK INTO OUR HOME?'"], x=2),
	         gate_cell("ev-a", 3, [PRESS, SLUMS], x=3),
	         gate_cell("ev-a", 4, [PRESS], x=4)]
	shots = [shot("ev-a", "shots/c1.png", "message", "AREA", "text-in-pane"),
	         shot("ev-a", "shots/c2.png", "message", "AREA", "text-in-pane"),
	         shot("ev-a", "shots/c3.png", "map-view", "AREA", "empty-pane"),
	         shot("ev-a", "shots/c4.png", "map-view", "AREA", "empty-pane")]
	rep = run(tmp_path, cells, gates, shots)
	assert rep["hypothesis"]["verdict"] == "supported"
	assert rep["interior_encounter_test"]["nondark_measurable_records"] == 0
	assert rep["interior_encounter_test"]["dark_not_interior_or_encounter"] == 0


def test_inconclusive_without_measurable_interior_or_encounter(tmp_path):
	cells = [cell("ev-a", 1, 128, after("white", 15, file="shots/c1.png"), x=1)]
	gates = [gate_cell("ev-a", 1, [PRESS, SLUMS], x=1)]
	shots = [shot("ev-a", "shots/c1.png", "map-view", "AREA", "empty-pane")]
	rep = run(tmp_path, cells, gates, shots)
	assert rep["hypothesis"]["verdict"] == "inconclusive"


def test_dark_shot_without_any_text_contradicts(tmp_path):
	cells = [cell("ev-a", 1, 149, after("row0-colour", 8, file="shots/c1.png"), x=1)]
	gates = [gate_cell("ev-a", 1, [PRESS], x=1)]
	shots = [shot("ev-a", "shots/c1.png", "map-view", "AREA", "empty-pane")]
	rep = run(tmp_path, cells, gates, shots)
	assert rep["dark"]["without_any_text"] == 1
	assert rep["interior_encounter_test"]["dark_without_any_text"] == 1
	assert rep["hypothesis"]["verdict"] == "contradicted"


def test_unmeasurable_event_screen_is_not_counted_as_map_view(tmp_path):
	cells = [cell("ev-a", 1, 141, after("view-covered", None, file="shots/c1.png"), x=1, abnormal=True)]
	gates = [gate_cell("ev-a", 1, [PRESS, "GUARDS RUN TO INTERCEPT YOU."], x=1)]
	shots = [shot("ev-a", "shots/c1.png", "message", "PRESS", "press-prompt")]
	rep = run(tmp_path, cells, gates, shots)
	row = rep["records"][0]
	assert row["colour"] == "unmeasurable"
	assert row["screen_kind"] == "event-prompt-screen"
	assert row["pane_text"] is True
	assert rep["dark"]["records"] == 0


def test_missing_screen_shot_is_no_screen_not_a_refusal(tmp_path):
	cells = [cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1)]
	gates = [gate_cell("ev-a", 1, [ORC], x=1)]
	rep = run(tmp_path, cells, gates, [])
	assert rep["records"][0]["screen_kind"] == "no-screen"
	assert rep["joins"]["screen_joined"] == 0


def test_record_without_gate_is_kept_with_no_text(tmp_path):
	cells = [cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1)]
	shots = [shot("ev-a", "shots/c1.png", "message", "AREA", "text-in-pane")]
	rep = run(tmp_path, cells, [], shots)
	assert rep["joins"]["gate_joined"] == 0
	assert rep["records"][0]["ram_text"] == []


# ---------- refusals ----------

def test_gate_geometry_mismatch_refuses(tmp_path):
	cells = [cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1)]
	gates = [gate_cell("ev-a", 1, [ORC], x=2)]
	with pytest.raises(pcel.Refusal, match="disagrees"):
		run(tmp_path, cells, gates, [shot("ev-a", "shots/c1.png", "message", "AREA", "text-in-pane")])


def test_duplicate_gate_key_with_different_content_refuses(tmp_path):
	walked, _gs, s, out = fixture(tmp_path, [cell("ev-a", 1, 129, after("white", 15, file="f.png"))], [], [])
	g1 = write(tmp_path / "data" / "work" / "gate" / "g1.json",
	           {"schema": pcel.GATE_SCHEMA, "cells": [gate_cell("ev-a", 1, [ORC])]})
	g2 = write(tmp_path / "data" / "work" / "gate" / "g2.json",
	           {"schema": pcel.GATE_SCHEMA, "cells": [gate_cell("ev-a", 1, [ROOM])]})
	with pytest.raises(pcel.Refusal, match="appears twice"):
		pcel.run_link(walked, [g1, g2], s, out)


def test_wrong_schema_refuses(tmp_path):
	cells = [cell("ev-a", 1, 129, after("white", 15, file="f.png"))]
	walked, gs, s, out = fixture(tmp_path, cells, [], [], walked_schema="openua.something-else")
	with pytest.raises(pcel.Refusal, match="not schema"):
		pcel.run_link(walked, gs, s, out)


def test_out_folder_needs_data_ancestor(tmp_path):
	cells = [cell("ev-a", 1, 129, after("white", 15, file="f.png"))]
	walked, gs, s, _out = fixture(tmp_path, cells, [gate_cell("ev-a", 1, [ORC])], [])
	with pytest.raises(pcel.Refusal, match="ancestor folder named data"):
		pcel.run_link(walked, gs, s, tmp_path / "out")


def test_main_returns_2_on_refusal(tmp_path, capsys):
	cells = [cell("ev-a", 1, 129, after("white", 15, file="f.png"))]
	walked, gs, s, _out = fixture(tmp_path, cells, [gate_cell("ev-a", 1, [ORC])], [])
	rc = pcel.main(["--walked", str(walked[0]), "--gate", str(gs[0]), "--screen", str(s),
	                "--out", str(tmp_path / "out")])
	assert rc == 2
	assert "refused" in capsys.readouterr().err


# ---------- outputs ----------

def test_main_writes_json_and_markdown_without_absolute_paths(tmp_path):
	cells = [
		cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1),
		cell("ev-a", 2, 132, after("white", 15, file="shots/c2.png"), x=2),
	]
	gates = [gate_cell("ev-a", 1, [PRESS, ORC], x=1), gate_cell("ev-a", 2, [PRESS, "THE ROOM IS DIRTY AND HAS A STRONG AND UNPLEASANT ODOR."], x=2)]
	shots = [shot("ev-a", "shots/c1.png", "message", "AREA", "text-in-pane"),
	         shot("ev-a", "shots/c2.png", "message", "AREA", "text-in-pane")]
	walked, gs, s, _out = fixture(tmp_path, cells, gates, shots)
	out = tmp_path / "data" / "out"
	rc = pcel.main(["--walked", str(walked[0]), "--gate", str(gs[0]), "--screen", str(s), "--out", str(out)])
	assert rc == 0
	jtext = (out / pcel.JSON_NAME).read_text(encoding="utf-8")
	mtext = (out / pcel.MD_NAME).read_text(encoding="utf-8")
	doc = json.loads(jtext)
	assert doc["schema"] == pcel.SCHEMA
	assert doc["playable"] is False
	assert doc["status"] == "HYPOTHESIS"
	assert doc["hypothesis"]["label"] == "hypothesis"
	assert doc["hypothesis"]["verdict"] == "contradicted"
	assert str(tmp_path) not in jtext and str(tmp_path) not in mtext
	assert not re.search(r"[A-Za-z]:[\\/]", jtext) and not re.search(r"[A-Za-z]:[\\/]", mtext)
	assert "CONTRADICTED" in mtext


def test_output_is_deterministic(tmp_path):
	cells = [cell("ev-a", 1, 129, after("row0-colour", 8, file="shots/c1.png"), x=1)]
	gates = [gate_cell("ev-a", 1, [ORC], x=1)]
	shots = [shot("ev-a", "shots/c1.png", "message", "AREA", "text-in-pane")]
	a = run(tmp_path / "a", cells, gates, shots)
	b = run(tmp_path / "b", cells, gates, shots)
	assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


# ---------- real data (skipped when absent; read only) ----------

@pytest.mark.skipif(not all(p.is_file() for p in REAL_WALKED + REAL_GATES + [REAL_SCREEN]),
                    reason="real ceiling-walked, text-gate and screen-class outputs are not present")
def test_real_data_dark_shots_all_have_text_and_hypothesis_c_is_contradicted(tmp_path):
	out = tmp_path / "data" / "out"
	rep = pcel.run_link(REAL_WALKED, REAL_GATES, REAL_SCREEN, out)
	assert rep["totals"]["records"] == 131
	assert rep["joins"]["gate_joined"] == 131 and rep["joins"]["screen_joined"] == 131
	assert rep["joins"]["gate_geometry_checked"] == 131
	dk = rep["dark"]
	assert dk["records"] == 23
	assert dk["screen_kind"]["map-view-with-text"] == 23
	assert dk["screen_kind"]["map-view-empty-pane"] == 0
	assert dk["without_any_text"] == 0
	assert set(dk["by_plane2"].items()) >= {("129", 12), ("137", 9), ("141", 2)}
	assert rep["interior_encounter_test"]["nondark_measurable_records"] == 34
	assert rep["hypothesis"]["verdict"] == "contradicted"
	assert rep["playable"] is False
	assert (out / pcel.JSON_NAME).is_file() and (out / pcel.MD_NAME).is_file()
