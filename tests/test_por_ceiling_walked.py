"""Tests for tools/por_ceiling_walked.py.

Synthetic event-probe runs: events.json in the real schema, window PNGs written with the repo's
encoder (por_render_view.encode_png) at the DOSBox client geometry (656x459, client origin (8, 51),
pixel-doubled). The one real-data test skips when the run folders or the install are absent.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import por_ceiling_walked as pcw
import por_explore as ex
import por_render_view as prv
import por_view_tiles as vt

REPO = Path(__file__).resolve().parents[1]
REAL_RUNS = [REPO / "data" / "work" / "por-text" / "ev-reload1", REPO / "data" / "work" / "por-text" / "ev-reload2"]
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
FAKE_INSTALL = "C:/fake-install/POOLRAD"
W, H = 656, 459
_RGB = {idx: bytes(rgb) for rgb, idx in vt.EGA_RGB_TO_INDEX.items()}


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def frame(ceiling=11, floor=6, sky=None, picture=None, menu_ok=True):
	"""A 200x320 EGA frame: a map view (ceiling in row 0 and the sky above row 44, floor below) at the
	view origin (24, 24), and the exploration menu in rows 192..199 (or a different ink pattern)."""
	f = [[0] * 320 for _ in range(200)]
	for y in range(88):
		for x in range(88):
			if picture is not None:
				c = picture
			elif y == 0:
				c = ceiling
			elif y < 44:
				c = ceiling if sky is None else sky
			else:
				c = floor
			f[24 + y][24 + x] = c
	for k in range(8):
		for x in range(320):
			ink = ((x // 8 + k) % 2 == 0) if menu_ok else ((x // 8 + k) % 2 == 1)
			f[192 + k][x] = 15 if ink else 0
	return f


def window_png(fr) -> bytes:
	"""Build the DOSBox window PNG of a frame: 2x pixel-doubled at client origin (8, 51)."""
	lines = []
	for row in fr:
		line = bytearray(3 * W)
		for fx, c in enumerate(row):
			x0 = 8 + 2 * fx
			line[3 * x0:3 * x0 + 3] = _RGB[c]
			line[3 * (x0 + 1):3 * (x0 + 1) + 3] = _RGB[c]
		lines.append(bytes(line))
	blank = bytes(3 * W)
	rows = []
	for y in range(H):
		rows.append(lines[(y - 51) // 2] if 51 <= y < 451 else blank)
	return prv.encode_png(W, H, rows)


def body_of(values):
	"""A GEO body (after the 2-byte header): plane 2 at 2*256 is a 16x16 grid of descriptor bytes."""
	b = bytearray(3 * pcw.PLANE)
	for (x, y), v in values.items():
		b[2 * pcw.PLANE + y * pcw.GRID_W + x] = v
	return bytes(b)


def body_for_values(values):
	body = body_of(values)
	return lambda install, block: body


def _write_shot(run: Path, name: str, data: bytes) -> dict:
	(run / "shots").mkdir(parents=True, exist_ok=True)
	(run / "shots" / name).write_bytes(data)
	return {"file": f"shots/{name}", "bytes": len(data), "sha256": _sha(data)}


def spec(index, x, y, facing, before, after, p2=128, approach=None, abnormal=False, note=True,
         before_png=None, after_png=None, block="GEO2.DAX/20"):
	return {"index": index, "x": x, "y": y, "facing": facing, "before": before, "after": after,
	        "p2": p2, "approach": approach or (x, y, facing), "abnormal": abnormal, "note": note,
	        "before_png": before_png, "after_png": after_png, "block": block}


def make_run(root: Path, name: str, specs, install: str = FAKE_INSTALL, schema: str = pcw.EVENTS_SCHEMA):
	run = root / name
	run.mkdir(parents=True, exist_ok=True)
	records = []
	for s in specs:
		n = s["index"]
		bpng = s["before_png"] if s["before_png"] is not None else window_png(s["before"])
		baseline = {"pos": {"x": s["approach"][0], "y": s["approach"][1], "facing": s["approach"][2]},
		            "png": _write_shot(run, f"cell{n:03d}-before.png", bpng), "abnormal": False}
		after = None
		if s["after"] is not None or s["after_png"] is not None:
			apng = s["after_png"] if s["after_png"] is not None else window_png(s["after"])
			after = {"pos": {"x": s["x"], "y": s["y"], "facing": s["facing"]},
			         "png": _write_shot(run, f"cell{n:03d}-after.png", apng),
			         "abnormal": s["abnormal"], "moved": True, "reached": True}
		records.append({
			"index": n, "block": s["block"], "x": s["x"], "y": s["y"], "facing": s["facing"],
			"note": f"plane2={s['p2']}" if s["note"] else "no note",
			"status": "ok", "approach": {"x": s["approach"][0], "y": s["approach"][1], "facing": s["approach"][2]},
			"baseline": baseline, "after": after, "after_keys": None, "recovery": None})
	events = {"schema": schema, "schema_version": 1, "tool": "por_event_probe/1", "playable": False,
	          "observation_only": True, "install": install, "records": records,
	          "counts": {"cells": len(records), "ok": len(records)}}
	(run / "events.json").write_text(json.dumps(events, indent=2), encoding="utf-8")
	return run


def _snapshot(folder: Path):
	return {str(p.relative_to(folder)): _sha(p.read_bytes()) for p in sorted(folder.rglob("*")) if p.is_file()}


# ---------------------------------------------------------------------------
# Classification of one view
# ---------------------------------------------------------------------------

def _view(ceiling=11, floor=6, sky=None, picture=None, menu_ok=True):
	return pcw.ex.view_bytes(frame(ceiling, floor, sky, picture, menu_ok))


def test_cyan_map_view_is_cyan():
	r = pcw.classify(_view(11), True)
	assert r["label"] == "cyan" and r["measurable"] and r["row0_colour"] == 11


def test_white_map_view_is_white():
	r = pcw.classify(_view(15), True)
	assert r["label"] == "white" and r["measurable"] and r["label_colour"] == 15


def test_other_flat_ceiling_is_row0_colour():
	r = pcw.classify(_view(8), True)
	assert r["label"] == "row0-colour" and r["label_colour"] == 8 and r["measurable"]


def test_menu_missing_is_view_covered_even_with_a_cyan_top_row():
	r = pcw.classify(_view(11), False)
	assert r["label"] == "view-covered" and not r["measurable"]


def test_picture_in_view_is_not_a_map_view():
	r = pcw.classify(_view(11, picture=4), True)
	assert r["label"] == "not-a-map-view" and not r["measurable"]


def test_top_row_split_evenly_is_row0_mixed():
	v = bytearray(_view(11))
	for x in range(44):
		v[x] = 15               # half the top row white, half cyan: no colour covers 90 per cent
	r = pcw.classify(bytes(v), True)
	assert r["label"] == "row0-mixed" and not r["measurable"]


def test_one_stray_edge_pixel_still_reads_as_cyan():
	v = bytearray(_view(11))
	v[0] = 6                    # 87 of 88 top-row pixels cyan
	r = pcw.classify(bytes(v), True)
	assert r["label"] == "cyan" and r["row0_share"] == round(87 / 88, 4) and not r["row0_flat"]


def test_map_share_cut_is_between_the_observed_groups():
	# the cut separates picture views (<= 0.849 on the two runs) from map views (>= 0.893)
	assert 0.849 < pcw.PICTURE_SHARE_CUT < 0.893


def test_shot_result_none_is_no_shot():
	r = pcw.shot_result(None, None, b"")
	assert r["label"] == "no-shot" and r["file"] is None and not r["measurable"]


def test_undecodable_digest_is_undecodable():
	r = pcw.shot_result({"error": "not a PNG file (bad signature)"}, "shots/x.png", b"")
	assert r["label"] == "undecodable" and r["error"] and not r["measurable"]


# ---------------------------------------------------------------------------
# Menu reference and plane-2 descriptor
# ---------------------------------------------------------------------------

def test_menu_reference_is_the_most_common_before_mask():
	normal = ex.menu_mask(frame())
	covered = ex.menu_mask(frame(menu_ok=False))
	assert pcw.menu_reference([{"menu": normal}, {"menu": normal}, {"menu": covered}]) == normal


def test_menu_reference_tie_does_not_depend_on_order():
	a = ex.menu_mask(frame())
	b = ex.menu_mask(frame(menu_ok=False))
	one = pcw.menu_reference([{"menu": a}, {"menu": b}])
	two = pcw.menu_reference([{"menu": b}, {"menu": a}])
	assert one == two


def test_menu_reference_refuses_without_a_decodable_before_shot():
	with pytest.raises(pcw.Refusal):
		pcw.menu_reference([{"error": "bad"}])


def test_plane2_reads_the_grid_at_the_plane_offset():
	body = body_of({(3, 5): 141})
	assert pcw.plane2_of(body, 3, 5) == 141


def test_plane2_outside_the_grid_refuses():
	with pytest.raises(pcw.Refusal):
		pcw.plane2_of(body_of({}), 16, 0)


def test_note_plane2_parses_the_probe_note():
	assert pcw._note_plane2("plane2=134") == 134
	assert pcw._note_plane2("no note") is None
	assert pcw._note_plane2(None) is None


# ---------------------------------------------------------------------------
# Runs: loading, shots, refusals
# ---------------------------------------------------------------------------

def test_load_run_refuses_a_missing_events_file(tmp_path):
	(tmp_path / "run").mkdir()
	with pytest.raises(pcw.Refusal):
		pcw.load_run(tmp_path / "run")


def test_load_run_refuses_a_wrong_schema(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(), frame())], schema="openua.other")
	with pytest.raises(pcw.Refusal):
		pcw.load_run(run)


def test_load_run_refuses_no_records(tmp_path):
	run = tmp_path / "r"
	run.mkdir()
	(run / "events.json").write_text(json.dumps({"schema": pcw.EVENTS_SCHEMA, "records": [],
	                                             "install": FAKE_INSTALL}))
	with pytest.raises(pcw.Refusal):
		pcw.load_run(run)


def test_shot_hash_mismatch_refuses(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(), frame())])
	(run / "shots" / "cell001-after.png").write_bytes(window_png(frame(15)))   # changed after the probe
	with pytest.raises(pcw.Refusal, match="sha256"):
		pcw.analyse([run], body_for_values({(1, 1): 128}))


def test_missing_shot_refuses(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(), frame())])
	(run / "shots" / "cell001-after.png").unlink()
	with pytest.raises(pcw.Refusal, match="missing"):
		pcw.analyse([run], body_for_values({(1, 1): 128}))


def test_shot_path_outside_the_run_refuses(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(), frame())])
	data = json.loads((run / "events.json").read_text())
	data["records"][0]["after"]["png"]["file"] = "../escape.png"
	(run / "events.json").write_text(json.dumps(data))
	with pytest.raises(pcw.Refusal):
		pcw.analyse([run], body_for_values({(1, 1): 128}))


def test_undecodable_shot_is_recorded_not_fatal(tmp_path):
	bad = b"not a png at all"
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(), frame(), after_png=bad)])
	rep = pcw.analyse([run], body_for_values({(1, 1): 128}))
	assert rep["cells"][0]["after"]["label"] == "undecodable"
	assert rep["cells"][0]["before"]["label"] == "cyan"


def test_all_before_shots_undecodable_refuses(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, None, frame(), before_png=b"junk")])
	with pytest.raises(pcw.Refusal, match="reference"):
		pcw.analyse([run], body_for_values({(1, 1): 128}))


def test_record_without_after_shot_is_no_shot(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(), None)])
	rep = pcw.analyse([run], body_for_values({(1, 1): 128}))
	assert rep["cells"][0]["after"]["label"] == "no-shot"
	assert rep["totals"]["after_shots"] == 0


# ---------------------------------------------------------------------------
# Analysis and tabulation
# ---------------------------------------------------------------------------

def _mixed_run(tmp_path, name="ev-a"):
	specs = [
		spec(1, 9, 2, 0, frame(11), frame(15), p2=128),              # cyan -> white
		spec(2, 10, 2, 2, frame(11), frame(15), p2=128),             # cyan -> white
		spec(3, 4, 5, 0, frame(11), frame(11), p2=130),              # cyan -> cyan
		spec(4, 5, 5, 0, frame(11), frame(11, picture=4), p2=130),   # cyan -> not-a-map-view
		spec(5, 6, 6, 4, frame(11), frame(15, menu_ok=False), p2=131, abnormal=True),   # view-covered
		spec(6, 7, 6, 4, frame(11), frame(8), p2=131),               # cyan -> row0-colour-8
	]
	return make_run(tmp_path, name, specs)


def test_tabulates_by_plane2_value(tmp_path):
	run = _mixed_run(tmp_path)
	rep = pcw.analyse([run], body_for_values({(9, 2): 128, (10, 2): 128, (4, 5): 130, (5, 5): 130,
	                                           (6, 6): 131, (7, 6): 131}))
	by = {e["plane2"]: e for e in rep["by_plane2"]}
	assert by[128]["cells"] == 2
	assert by[128]["after"] == {"white": 2}
	assert by[130]["after"] == {"cyan": 1, "not-a-map-view": 1}
	assert by[131]["after"] == {"row0-colour-8": 1, "view-covered": 1}


def test_transitions_count_only_measurable_pairs(tmp_path):
	run = _mixed_run(tmp_path)
	rep = pcw.analyse([run], body_for_values({(9, 2): 128, (10, 2): 128, (4, 5): 130, (5, 5): 130,
	                                           (6, 6): 131, (7, 6): 131}))
	assert rep["h_state"]["transitions"] == {"cyan>cyan": 1, "cyan>row0-colour-8": 1, "cyan>white": 2}
	assert rep["h_state"]["plane2_128"]["after"] == {"white": 2}
	assert rep["h_state"]["plane2_128"]["before"] == {"cyan": 2}


def test_plane2_128_focus_absent_when_no_such_cell(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(11), frame(15), p2=130)])
	rep = pcw.analyse([run], body_for_values({(1, 1): 130}))
	assert rep["h_state"]["plane2_128"] is None


def test_plane2_note_mismatch_is_counted(tmp_path):
	run = make_run(tmp_path, "r", [spec(1, 1, 1, 0, frame(11), frame(15), p2=128)])
	rep = pcw.analyse([run], body_for_values({(1, 1): 99}))
	assert rep["plane2_note_mismatches"] == 1
	assert rep["cells"][0]["plane2"] == 99


def test_per_cell_and_repeated_targets_across_runs(tmp_path):
	a = make_run(tmp_path, "ev-a", [spec(1, 9, 2, 0, frame(11), frame(15), p2=128)])
	b = make_run(tmp_path, "ev-b", [spec(1, 9, 2, 2, frame(11), frame(11), p2=128)])
	rep = pcw.analyse([a, b], body_for_values({(9, 2): 128}))
	assert rep["per_cell"][0]["visits"] == 2
	assert rep["per_cell"][0]["after"] == {"cyan": 1, "white": 1}
	assert len(rep["repeated_targets"]) == 1
	assert rep["repeated_targets"][0]["runs"] == ["ev-a", "ev-b"]


def test_approach_cell_seen_as_target_is_listed(tmp_path):
	# record 2's approach cell (5,5) is record 1's target: seen teleported (BEFORE) and walked in (AFTER)
	specs = [spec(1, 5, 5, 0, frame(11), frame(15), p2=128, approach=(5, 4, 0)),
	         spec(2, 4, 4, 2, frame(11), frame(11), p2=128, approach=(5, 5, 0))]
	run = make_run(tmp_path, "r", specs)
	rep = pcw.analyse([run], body_for_values({(5, 5): 128, (4, 4): 128}))
	both = {(r["x"], r["y"]): r for r in rep["approach_and_target"]}
	assert set(both) == {(5, 5)}
	assert both[(5, 5)]["as_approach"] == [{"run": "r", "facing": 0, "label": "cyan"}]
	assert both[(5, 5)]["as_target"] == [{"run": "r", "facing": 0, "label": "white"}]
	assert rep["h_state"]["same_view_pairs"] == {"pairs": 1, "transitions": {"cyan>white": 1}}


def test_view_covered_agrees_with_events_abnormal_flag(tmp_path):
	run = _mixed_run(tmp_path)
	rep = pcw.analyse([run], body_for_values({(9, 2): 128, (10, 2): 128, (4, 5): 130, (5, 5): 130,
	                                           (6, 6): 131, (7, 6): 131}))
	assert rep["events_abnormal_vs_menu"]["abnormal_and_view_covered"] == 1
	assert rep["events_abnormal_vs_menu"]["normal_and_menu_ok"] == 5


def test_report_has_observation_flags_and_schema(tmp_path):
	run = _mixed_run(tmp_path)
	rep = pcw.analyse([run], body_for_values({(9, 2): 128}))
	assert rep["schema"] == "openua.por-ceiling-walked" and rep["schema_version"] == 1
	assert rep["playable"] is False and rep["observation_only"] is True and rep["binds_wall_slot"] is False
	assert rep["status"] == "observation-only"


def test_markdown_states_the_counts(tmp_path):
	run = _mixed_run(tmp_path)
	rep = pcw.analyse([run], body_for_values({(9, 2): 128, (10, 2): 128, (4, 5): 130, (5, 5): 130,
	                                           (6, 6): 131, (7, 6): 131}))
	md = pcw.render_markdown(rep)
	assert "Status: observation-only. playable: false" in md
	assert "| 128 | 2 |" in md and "cyan>white: 2" in md


# ---------------------------------------------------------------------------
# Output, determinism, read-only runs, refusals in the CLI
# ---------------------------------------------------------------------------

def test_outputs_are_written_and_deterministic(tmp_path):
	run = _mixed_run(tmp_path)
	body = body_for_values({(9, 2): 128, (10, 2): 128, (4, 5): 130, (5, 5): 130, (6, 6): 131, (7, 6): 131})
	out1 = tmp_path / "data" / "one"
	out2 = tmp_path / "data" / "two"
	pcw.write_outputs(pcw.analyse([run], body), out1)
	pcw.write_outputs(pcw.analyse([run], body), out2)
	assert (out1 / "ceiling-walked.json").read_bytes() == (out2 / "ceiling-walked.json").read_bytes()
	assert (out1 / "ceiling-walked.md").read_bytes() == (out2 / "ceiling-walked.md").read_bytes()
	text = (out1 / "ceiling-walked.json").read_text(encoding="utf-8")
	assert str(tmp_path) not in text                       # no absolute paths in the output
	assert json.loads(text)["schema"] == "openua.por-ceiling-walked"


def test_runs_are_never_written(tmp_path):
	run = _mixed_run(tmp_path)
	before = _snapshot(run)
	out = tmp_path / "data" / "walked"
	pcw.run_walked([run], out, body_for_values({(9, 2): 128}))
	assert _snapshot(run) == before
	assert not (run / "ceiling-walked.json").exists()


def test_out_without_a_data_ancestor_refuses(tmp_path):
	run = _mixed_run(tmp_path)
	with pytest.raises(pcw.Refusal, match="data"):
		pcw.run_walked([run], tmp_path / "elsewhere", body_for_values({(9, 2): 128}))


def test_out_inside_a_run_folder_refuses(tmp_path):
	run = _mixed_run(tmp_path)
	with pytest.raises(pcw.Refusal, match="run folder"):
		pcw.run_walked([run], run / "data" / "walked", body_for_values({(9, 2): 128}))


def test_main_returns_two_on_refusal(tmp_path, capsys):
	run = _mixed_run(tmp_path)
	rc = pcw.main(["--runs", str(run), "--out", str(tmp_path / "elsewhere")])
	assert rc == 2
	assert "refused" in capsys.readouterr().err


def test_main_requires_runs_and_out():
	with pytest.raises(SystemExit):
		pcw.main(["--out", "x"])


def test_main_refuses_a_missing_run(tmp_path, capsys):
	rc = pcw.main(["--runs", str(tmp_path / "nope"), "--out", str(tmp_path / "data" / "o")])
	assert rc == 2



# ---------------------------------------------------------------------------
# Real runs (structure only; skipped when the run folders or the install are absent)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not all(r.is_dir() for r in REAL_RUNS) or not REAL_INSTALL.is_dir(),
                    reason="real event-probe runs or the retail install are absent")
def test_real_runs_structure(tmp_path):
	out = tmp_path / "data" / "walked"
	before = [_snapshot(r) for r in REAL_RUNS]
	rep = pcw.run_walked(REAL_RUNS, out)
	assert [_snapshot(r) for r in REAL_RUNS] == before
	assert rep["schema"] == "openua.por-ceiling-walked"
	assert rep["totals"]["records"] == len(rep["cells"]) > 0
	assert all(isinstance(k, str) for k in rep["totals"]["after_labels"])
	assert (out / "ceiling-walked.json").is_file() and (out / "ceiling-walked.md").is_file()
