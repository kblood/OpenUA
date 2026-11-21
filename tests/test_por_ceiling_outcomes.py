"""Tests for tools/por_ceiling_outcomes.py.

Synthetic ceiling-walked reports and GEO blocks built in memory (the GEO block is encoded with the
Gen1 plane layout that tools/por_map.decode_gen1_geo reads). The one real-data test skips when the
ceiling-walked report, the event-probe runs or the retail install are absent. It only reads them.
"""
from __future__ import annotations

import hashlib
import json
import struct
from pathlib import Path

import pytest

import por_ceiling_outcomes as pco
import por_map as pm

REPO = Path(__file__).resolve().parents[1]
REAL_REPORT = REPO / "data" / "work" / "por-ceiling-walked" / "ceiling-walked.json"
REAL_RUNS_ROOT = REPO / "data" / "work" / "por-text"
REAL_RUNS = ["ev-reload1", "ev-reload2"]
FAKE_INSTALL = "C:/fake-install/POOLRAD"


def geo_cells(edges=None):
	"""256 decoded GEO cells. `edges` maps (x, y) to {"N": (slot, door), "E": ..., "S": ..., "W": ...};
	unnamed edges are (0, 0). Built as the raw Gen1 block and decoded with the repo's own decoder."""
	edges = edges or {}
	p0 = bytearray(256)
	p1 = bytearray(256)
	p3 = bytearray(256)
	for (x, y), e in edges.items():
		i = y * 16 + x
		n, ea, s, w = (e.get(k, (0, 0)) for k in ("N", "E", "S", "W"))
		p0[i] = (n[0] << 4) | ea[0]
		p1[i] = (s[0] << 4) | w[0]
		p3[i] = n[1] | (ea[1] << 2) | (s[1] << 4) | (w[1] << 6)
	raw = struct.pack("<H", 1024) + bytes(p0) + bytes(p1) + bytes(256) + bytes(p3)
	return pm.decode_gen1_geo(raw)


def cell(run="r1", index=1, x=0, y=0, facing=0, plane2=128, block="GEO2.DAX/20",
         before="cyan", after_label="white", after_colour=None, measurable=True, file=True):
	after = {"file": f"shots/cell{index:03d}-after.png" if file else None, "label": after_label,
	         "label_colour": after_colour, "measurable": measurable, "error": None}
	return {"run": run, "index": index, "x": x, "y": y, "facing": facing, "plane2": plane2,
	        "block": block, "before": {"label": before, "measurable": True},
	        "after": after, "approach": {"x": x, "y": y + 1, "facing": facing}}


def report(cells):
	return {"schema": pco.INPUT_SCHEMA, "tool": "tools/por_ceiling_walked.py", "cells": cells}


def dark(**kw):
	kw.setdefault("after_label", "row0-colour")
	kw.setdefault("after_colour", 8)
	return cell(**kw)


# ---------------------------------------------------------------------------
# Outcome class
# ---------------------------------------------------------------------------

def test_white_after_is_cyan_to_white():
	assert pco.outcome_class(cell(after_label="white")) == "cyan-to-white"


def test_cyan_after_is_stays_cyan():
	assert pco.outcome_class(cell(after_label="cyan")) == "stays-cyan"


def test_colour_8_top_row_is_dark():
	assert pco.outcome_class(dark()) == "dark-top-row"


def test_other_top_row_colour_is_other():
	assert pco.outcome_class(cell(after_label="row0-colour", after_colour=9)) == "other-colour"


@pytest.mark.parametrize("label", ["not-a-map-view", "view-covered", "row0-mixed", "undecodable"])
def test_unmeasurable_labels_are_unmeasurable(label):
	c = cell(after_label=label, measurable=False)
	assert pco.outcome_class(c) == "unmeasurable"


def test_no_after_shot_is_unmeasurable():
	assert pco.outcome_class(cell(file=False, measurable=False, after_label="no-shot")) == "unmeasurable"


# ---------------------------------------------------------------------------
# Walls in front
# ---------------------------------------------------------------------------

def test_front_edge_follows_the_facing():
	# Four different slots, one per edge, so a swapped direction shows up.
	g = geo_cells({(3, 4): {"N": (1, 0), "E": (2, 1), "S": (3, 2), "W": (4, 3)}})
	assert pco.walls_of(g, 3, 4, 0)["front_slot"] == 1
	assert pco.walls_of(g, 3, 4, 2)["front_slot"] == 2
	assert pco.walls_of(g, 3, 4, 4)["front_slot"] == 3
	assert pco.walls_of(g, 3, 4, 6)["front_slot"] == 4


def test_front_door_flag_and_walls_total():
	g = geo_cells({(3, 4): {"E": (2, 1), "W": (4, 0)}})
	w = pco.walls_of(g, 3, 4, 2)
	assert (w["front_wall"], w["front_door"], w["front_door_flag"]) == (True, 1, True)
	assert pco.walls_of(g, 3, 4, 6)["front_door_flag"] is False
	assert w["walls_total"] == 2


def test_open_front_is_no_wall():
	w = pco.walls_of(geo_cells(), 5, 5, 0)
	assert (w["front_wall"], w["front_slot"], w["walls_total"]) == (False, 0, 0)


def test_bad_facing_refuses():
	with pytest.raises(pco.Refusal):
		pco.walls_of(geo_cells(), 0, 0, 1)


def test_cell_outside_grid_refuses():
	with pytest.raises(pco.Refusal):
		pco.walls_of(geo_cells(), 16, 0, 0)


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------

def test_fisher_exact_small_table():
	# 4 measurable shots, 2 dark; a value with 2 shots that are both dark: 1 / C(4,2) = 1/6.
	assert pco.fisher_ge(4, 2, 2, 2) == pytest.approx(1 / 6)


def test_fisher_pmf_sums_to_one():
	N, K, n = 20, 7, 6
	total = sum(pco.fisher_ge(N, K, n, k) - pco.fisher_ge(N, K, n, k + 1) for k in range(0, K + 1))
	assert total == pytest.approx(1.0)


def test_fisher_zero_counts_are_one():
	assert pco.fisher_ge(10, 3, 0, 0) == 1.0
	assert pco.fisher_ge(10, 3, 4, 0) == 1.0


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def _geo_for(*_):
	return geo_cells({(0, 0): {"N": (5, 1)}})


def test_analyse_counts_classes_and_dark_members():
	cells = [cell(index=1, plane2=128, after_label="white"),
	         cell(index=2, plane2=128, after_label="cyan"),
	         dark(index=3, plane2=129, x=1),
	         cell(index=4, plane2=130, after_label="not-a-map-view", measurable=False)]
	rep = pco.analyse(report(cells), _geo_for)
	assert rep["totals"]["classes"]["cyan-to-white"] == 1
	assert rep["totals"]["classes"]["stays-cyan"] == 1
	assert rep["totals"]["classes"]["dark-top-row"] == 1
	assert rep["totals"]["classes"]["unmeasurable"] == 1
	assert rep["totals"]["measurable"] == 3
	assert [m["plane2"] for m in rep["dark_members"]] == [129]


def test_plane2_split_is_chosen_from_dark_shots():
	cells = [cell(index=1, plane2=128), cell(index=2, plane2=128, x=1),
	         dark(index=3, plane2=129, x=2), dark(index=4, plane2=137, x=3),
	         cell(index=5, plane2=146, x=4)]
	ps = pco.analyse(report(cells), _geo_for)["plane2_split"]
	assert ps["values"] == [129, 137]
	assert ps["inside"] == {"measurable": 2, "dark": 2}
	assert ps["outside"] == {"measurable": 3, "dark": 0}
	assert ps["by_run"] == {"r1": {"inside": {"measurable": 2, "dark": 2},
	                               "outside": {"measurable": 3, "dark": 0}}}
	assert ps["chosen_from_dark_shots"] is True


def test_attribute_table_gives_dark_share_and_p():
	cells = [cell(index=1, plane2=128, x=0), cell(index=2, plane2=128, x=1),
	         dark(index=3, plane2=129, x=2), dark(index=4, plane2=129, x=3)]
	rep = pco.analyse(report(cells), _geo_for)
	tab = next(t for t in rep["attributes"] if t["attribute"] == "plane2")
	row = {v["value"]: v for v in tab["values"]}
	assert row["129"]["dark_share"] == 1.0
	assert row["129"]["p_dark_ge"] == pytest.approx(pco.fisher_ge(4, 2, 2, 2), rel=1e-5)
	assert row["128"]["dark_share"] == 0.0 and row["128"]["p_dark_ge"] is None


def test_distinct_cells_are_counted_apart_from_shots():
	# The same cell walked in two runs is two shots but one cell; two cells are two.
	cells = [cell(run="a", index=1, x=2, y=2), cell(run="b", index=1, x=2, y=2),
	         cell(run="a", index=2, x=3, y=2)]
	rep = pco.analyse(report(cells), _geo_for)
	tab = next(t for t in rep["attributes"] if t["attribute"] == "plane2")
	v = tab["values"][0]
	assert (v["shots"], v["distinct_cells"]) == (3, 2)


def test_front_wall_comes_from_the_cell_geo():
	geo = geo_cells({(7, 7): {"N": (9, 1)}})
	cells = [cell(index=1, x=7, y=7, facing=0, plane2=141), dark(index=2, x=7, y=7, facing=2, plane2=141)]
	rep = pco.analyse(report(cells), lambda r, b: geo)
	rows = {r["index"]: r for r in rep["rows"]}
	assert rows[1]["front_wall"] is True and rows[1]["front_door_flag"] is True
	assert rows[2]["front_wall"] is False


def test_wrong_schema_refuses():
	with pytest.raises(pco.Refusal):
		pco.analyse({"schema": "nope", "cells": []}, _geo_for)


def test_empty_cells_refuse():
	with pytest.raises(pco.Refusal):
		pco.analyse(report([]), _geo_for)


def test_report_flags_are_hypothesis_and_not_playable():
	rep = pco.analyse(report([cell()]), _geo_for)
	assert rep["schema"] == pco.SCHEMA
	assert rep["status"] == "hypothesis" and rep["hypothesis"] is True and rep["playable"] is False


# ---------------------------------------------------------------------------
# Inputs and outputs (files)
# ---------------------------------------------------------------------------

def _write_run(root: Path, name: str, install: str = FAKE_INSTALL):
	d = root / name
	d.mkdir(parents=True)
	(d / "events.json").write_text(json.dumps({"schema": pco.EVENTS_SCHEMA, "install": install}), encoding="utf-8")
	return d


def test_install_of_run_reads_events_json(tmp_path):
	_write_run(tmp_path, "ev1")
	assert pco.install_of_run(tmp_path, "ev1") == FAKE_INSTALL


def test_install_of_run_refuses_missing_events(tmp_path):
	(tmp_path / "ev1").mkdir()
	with pytest.raises(pco.Refusal):
		pco.install_of_run(tmp_path, "ev1")


def test_install_of_run_refuses_wrong_schema(tmp_path):
	d = tmp_path / "ev1"
	d.mkdir()
	(d / "events.json").write_text(json.dumps({"schema": "other", "install": FAKE_INSTALL}), encoding="utf-8")
	with pytest.raises(pco.Refusal):
		pco.install_of_run(tmp_path, "ev1")


def test_install_of_run_refuses_no_install(tmp_path):
	_write_run(tmp_path, "ev1", install="")
	with pytest.raises(pco.Refusal):
		pco.install_of_run(tmp_path, "ev1")


def test_run_outcomes_writes_deterministic_outputs(tmp_path):
	data = tmp_path / "data"
	runs = data / "runs"
	_write_run(runs, "r1")
	rep_path = data / "ceiling-walked.json"
	rep_path.write_text(json.dumps(report([cell(run="r1", index=1), dark(run="r1", index=2, x=1, plane2=129)])),
	                    encoding="utf-8")
	out = data / "out"
	pco.run_outcomes(rep_path, runs, out, geo_for=_geo_for)
	first = {p.name: p.read_bytes() for p in out.iterdir()}
	pco.run_outcomes(rep_path, runs, out, geo_for=_geo_for)
	assert {p.name: p.read_bytes() for p in out.iterdir()} == first
	assert set(first) == {pco.JSON_NAME, pco.MD_NAME}
	j = json.loads(first[pco.JSON_NAME].decode("utf-8"))
	assert j["playable"] is False and j["status"] == "hypothesis"


def test_outputs_contain_no_absolute_paths(tmp_path):
	data = tmp_path / "data"
	runs = data / "runs"
	_write_run(runs, "r1", install="D:/secret/install/POOLRAD")
	rep_path = data / "ceiling-walked.json"
	rep_path.write_text(json.dumps(report([dark(run="r1", index=2, plane2=129)])), encoding="utf-8")
	out = data / "out"
	pco.run_outcomes(rep_path, runs, out, geo_for=_geo_for)
	text = "".join(p.read_text(encoding="utf-8") for p in out.iterdir())
	assert "secret" not in text and str(tmp_path) not in text


def test_markdown_states_hypothesis_and_counts(tmp_path):
	rep = pco.analyse(report([cell(index=1), dark(index=2, x=1, plane2=129)]), _geo_for)
	md = pco.render_markdown(rep)
	assert "HYPOTHESIS" in md and "playable: false" in md
	assert "Plane-2 split (in-sample)" in md
	assert "No cause of the ceiling colour" in md


def test_out_without_a_data_ancestor_refuses(tmp_path):
	rep_path = tmp_path / "ceiling-walked.json"
	rep_path.write_text(json.dumps(report([cell()])), encoding="utf-8")
	with pytest.raises(pco.Refusal):
		pco.run_outcomes(rep_path, tmp_path, tmp_path / "out", geo_for=_geo_for)


def test_out_inside_a_run_folder_refuses(tmp_path):
	data = tmp_path / "data"
	runs = data / "runs"
	_write_run(runs, "r1")
	rep_path = data / "ceiling-walked.json"
	rep_path.write_text(json.dumps(report([cell(run="r1")])), encoding="utf-8")
	with pytest.raises(pco.Refusal):
		pco.run_outcomes(rep_path, runs, runs / "r1" / "out", geo_for=_geo_for)


def test_missing_report_refuses(tmp_path):
	with pytest.raises(pco.Refusal):
		pco.run_outcomes(tmp_path / "data" / "nope.json", tmp_path, tmp_path / "data" / "out", geo_for=_geo_for)


def test_main_returns_two_on_refusal(tmp_path, capsys):
	rc = pco.main(["--report", str(tmp_path / "missing.json"), "--runs-root", str(tmp_path),
	               "--out", str(tmp_path / "out")])
	assert rc == 2
	assert "refused" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Real evidence (skipped when the data is absent; read only)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not REAL_REPORT.is_file() or not all((REAL_RUNS_ROOT / r / "events.json").is_file()
                                                         for r in REAL_RUNS),
                    reason="ceiling-walked report or event-probe runs are absent (data/ is git-ignored)")
def test_real_evidence_separates_plane2_not_walls(tmp_path):
	install_ok = all(Path(pco.install_of_run(REAL_RUNS_ROOT, r)).is_dir() for r in REAL_RUNS)
	if not install_ok:
		pytest.skip("retail install named in events.json is absent")
	before = hashlib.sha256(REAL_REPORT.read_bytes()).hexdigest()
	data = tmp_path / "data"
	out = data / "out"
	data.mkdir()
	rep = pco.run_outcomes(REAL_REPORT, REAL_RUNS_ROOT, out)
	assert hashlib.sha256(REAL_REPORT.read_bytes()).hexdigest() == before
	t = rep["totals"]
	assert t["records"] == 103
	assert t["measurable"] == 83
	assert t["classes"] == {"cyan-to-white": 69, "stays-cyan": 4, "dark-top-row": 10,
	                        "other-colour": 0, "unmeasurable": 20}
	ps = rep["plane2_split"]
	assert ps["values"] == [129, 137, 141]
	assert ps["inside"] == {"measurable": 10, "dark": 10}
	assert ps["outside"] == {"measurable": 73, "dark": 0}
	# Every dark shot is in ev-reload1; within that run the split still holds (10/10 vs 0/16).
	assert ps["by_run"]["ev-reload1"] == {"inside": {"measurable": 10, "dark": 10},
	                                      "outside": {"measurable": 16, "dark": 0}}
	assert ps["by_run"]["ev-reload2"]["inside"] == {"measurable": 0, "dark": 0}
	assert all(m["plane2"] in (129, 137, 141) for m in rep["dark_members"])
	assert (out / pco.JSON_NAME).is_file() and (out / pco.MD_NAME).is_file()
