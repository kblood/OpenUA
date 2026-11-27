"""Tests for tools/por_route_compare.py (T12.20): the original-vs-design table for route A.

Synthetic tests write tiny PNGs (zlib + struct, 656 x 459 window with the 640 x 400 client at
(8, 51), pixel-doubled, like the DOSBox-X shots) and a tiny route and records file. They run no
process. The real-data test reads the run folder under data/ (git-ignored) and is skipped when it
is absent. Nothing here starts DOSBox-X, OpenUA or an emulator, and no key is sent.
"""
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

import por_route_compare as pc  # noqa: E402
import por_view_tiles as vt  # noqa: E402

REAL_RUN = REPO / "data" / "work" / "por-route-live" / "run1"
REAL_ROUTE = REPO / "data" / "work" / "por-slice-route" / "run1" / "route.json"
REAL_RECORDS = REAL_RUN / "records.jsonl"

EGA_TO_RGB = {v: k for k, v in vt.EGA_RGB_TO_INDEX.items()}


# --------------------------------------------------------------------------
# Synthetic PNG and frames
# --------------------------------------------------------------------------

def frame_with(bar=None, pane=None, combat=False):
	"""A 320x200 EGA frame. bar: None, 'map', 'encounter', 'press', 'combat' or 'unknown'.
	pane: None, 'text' (about 950 green pixels) or 'few' (one green pixel)."""
	f = [[0] * 320 for _ in range(200)]
	if combat:
		for y in range(4, 120):
			for x in range(160, 316):
				f[y][x] = 8
		for y in range(192, 200):
			for x in range(320):
				f[y][x] = 8
	if pane == "text":
		for y in range(140, 150):
			for x in range(10, 200, 2):
				f[y][x] = 10
	elif pane == "few":
		f[140][10] = 10
	if bar == "map":
		f[195][1] = 10
		f[195][263] = 15
	elif bar == "encounter":
		f[195][1] = 10
		f[195][183] = 15
	elif bar == "press":
		f[195][1] = 15
		f[195][271] = 15
	elif bar == "combat":
		f[195][1] = 10
		f[195][263] = 15
	elif bar == "unknown":
		f[195][1] = 9
		f[195][50] = 9
	return f


def write_png(path, frame):
	w, h = 656, 459
	canvas = [[(0, 0, 0)] * w for _ in range(h)]
	for fy, row in enumerate(frame):
		for fx, idx in enumerate(row):
			rgb = EGA_TO_RGB[idx]
			for dy in (0, 1):
				for dx in (0, 1):
					canvas[51 + 2 * fy + dy][8 + 2 * fx + dx] = rgb
	raw = b"".join(b"\x00" + bytes(c for px in row for c in px) for row in canvas)

	def chunk(tag, body):
		return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)

	data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
	        + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
	path.write_bytes(data)


# --------------------------------------------------------------------------
# Synthetic route and records
# --------------------------------------------------------------------------

def dres(n, cell, facing, fires=None):
	return {"n": n, "key": "up", "cell_por": list(cell), "facing": facing, "fires": fires, "flags": []}


MESSAGE_128 = {"kind": "message", "value": 128, "text_id": 2, "lines": 1}
PASSAGE_11 = {"kind": "passage", "event": 20, "dest_area": 11, "landing_por": [0, 4], "landing_facing": "E"}
COMBAT_18 = {"kind": "combat", "event": 18, "encounter": "orc", "text_id": 3}


def basic_route(keys=7):
	recs = [
		dres(1, (14, 4), "W"),
		dres(2, (14, 3), "W", MESSAGE_128),
		dres(3, (14, 2), "W"),
		dres(4, (14, 1), "W", PASSAGE_11),
		dres(5, (14, 0), "W"),
		dres(6, (13, 0), "W", COMBAT_18),
		dres(7, (12, 0), "W"),
	][:keys]
	seg = {"id": "S1", "keys_por": ["up"] * keys, "keys_design": ["up"] * keys, "records": recs}
	return {"routes": {"A": {"id": "A", "segments": [seg]}}}


def line(index, pos, shot, plane2=0, mp=(2, 20), match=True, key="up"):
	return {"index": index, "segment": "S1", "key": key, "pos": list(pos), "map": list(mp),
	        "shot": shot, "cell_plane2": plane2, "match": match}


def write_scenario(root, route, rows, shots):
	"""route: dict; rows: records; shots: {name: frame}. Returns (route, records, shots_dir)."""
	root.mkdir(parents=True, exist_ok=True)
	shots_dir = root / "shots"
	shots_dir.mkdir(exist_ok=True)
	route_path = root / "route.json"
	route_path.write_text(json.dumps(route), encoding="utf-8")
	records_path = root / "records.jsonl"
	records_path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
	for name, frame in shots.items():
		write_png(shots_dir / (name + ".png"), frame)
	return route_path, records_path, shots_dir


def basic_scenario(root):
	rows = [
		line(0, (14, 4, 6), "a0"),
		line(1, (14, 3, 6), "a1", plane2=128),
		line(2, (14, 2, 6), "a2"),
		line(3, (14, 1, 6), "a3"),
		line(4, (0, 4, 6), "a4", mp=(3, 0)),
		line(5, (13, 0, 6), "a5", mp=(3, 0)),
	]
	rows[4]["map"] = [3, 0]
	rows[5]["map"] = [3, 0]
	shots = {
		"start": frame_with(),
		"a0": frame_with(bar="map"),
		"a1": frame_with(bar="map"),
		"a2": frame_with(bar="map", pane="text"),
		"a3": frame_with(bar="map"),
		"a4": frame_with(bar="map", pane="text"),
		"a5": frame_with(combat=True, bar="combat"),
	}
	return write_scenario(root, basic_route(), rows, shots)


def verdicts(doc):
	return {r["index"]: r["verdict"] for r in doc["indexes"]}


# --------------------------------------------------------------------------
# Classifier (frames)
# --------------------------------------------------------------------------

def test_classifier_map_view_empty_pane_and_map_bar():
	c = pc.classify_frame(frame_with(bar="map"))
	assert (c["view"], c["bar"], c["pane"], c["class"]) == ("map", "map-command", "empty", "map")


def test_classifier_text_with_encounter_bar_is_encounter():
	c = pc.classify_frame(frame_with(bar="encounter", pane="text"))
	assert (c["bar"], c["pane"], c["class"]) == ("encounter-choice", "text", "encounter")


def test_classifier_combat_view_and_combat_bar():
	c = pc.classify_frame(frame_with(bar="combat", combat=True))
	assert (c["view"], c["bar"], c["class"]) == ("combat", "combat-command", "combat")


def test_classifier_press_enter_bar_with_text():
	c = pc.classify_frame(frame_with(bar="press", pane="text"))
	assert (c["bar"], c["pane"], c["class"]) == ("press-enter", "text", "map")


def test_classifier_unknown_bar_colour_is_unknown_not_guessed():
	c = pc.classify_frame(frame_with(bar="unknown"))
	assert c["bar"] == "unknown"
	assert c["class"] == "unknown"


def test_classifier_few_text_pixels_are_unknown_pane():
	c = pc.classify_frame(frame_with(bar="map", pane="few"))
	assert c["pane"] == "unknown"


def test_classifier_reads_a_written_png(tmp_path):
	p = tmp_path / "x.png"
	write_png(p, frame_with(bar="map", pane="text"))
	c = pc.classify_shot(p)
	assert c["class"] == "map" and c["pane"] == "text"


# --------------------------------------------------------------------------
# Join and verdicts
# --------------------------------------------------------------------------

def test_basic_scenario_verdicts(tmp_path):
	route, records, shots = basic_scenario(tmp_path / "s")
	doc = pc.build(route, "A", records, shots)
	v = verdicts(doc)
	assert v[0] == "agree"
	assert v[1] == "design-only"          # value-128 hook, the original shows nothing
	assert v[2] == "original-only"        # text the design does not fire
	assert v[3] == "agree (one step offset)"  # design passage one step early
	assert v[4] == "agree (one step offset)"  # the transfer; the gateway text is the arrival text
	assert v[5] == "agree"                # combat on both sides
	assert v[6] == "not-sent"             # no record for index 6
	assert doc["summary"]["verdicts"]["not-sent"] == 1


def test_pair_position_is_recorded_as_mismatch(tmp_path):
	route, records, shots = basic_scenario(tmp_path / "s")
	doc = pc.build(route, "A", records, shots)
	row = [p for p in doc["positions"] if p["index"] == 4][0]
	assert row["status"] == "mismatch"    # the design expects the cell, the original shows the landing
	assert doc["summary"]["position"]["records"] == 6


def test_unknown_observed_class_is_not_comparable(tmp_path):
	rows = [line(0, (14, 4, 6), "u0")]
	route = basic_route(keys=1)
	path_route, path_rec, shots = write_scenario(tmp_path / "u", route, rows, {"u0": frame_with(bar="unknown")})
	doc = pc.build(path_route, "A", path_rec, shots)
	assert verdicts(doc)[0] == "not-comparable"
	assert "observed class unknown" in doc["indexes"][0]["notes"][0]


def test_resend_keeps_both_lines_and_uses_the_last(tmp_path):
	rows = [
		line(0, (14, 4, 6), "a0"),
		line(1, (14, 3, 6), "a1", plane2=128, match=False, key="up"),  # first send: menu ate it
		line(1, (14, 3, 6), "a1", plane2=128),                          # resend
	]
	rows[1]["pos"] = [14, 4, 6]
	route, records, shots = write_scenario(
		tmp_path / "d", basic_route(keys=2), rows, {"start": frame_with(), "a0": frame_with(bar="map"),
		                                           "a1": frame_with(bar="map")})
	doc = pc.build(route, "A", records, shots)
	assert doc["records"]["lines"] == 3
	first = [p for p in doc["positions"] if p["line"] == 2][0]
	assert first["status"] == "mismatch" and "superseded" in first["reason"]
	assert verdicts(doc)[1] == "design-only"


def test_extra_flee_shot_is_attached_before_the_resend(tmp_path):
	rows = [line(0, (14, 4, 6), "a0"), line(1, (14, 3, 6), "a1", plane2=128)]
	shots = {"start": frame_with(), "a0": frame_with(bar="map"),
	         "a1": frame_with(bar="map"), "x001-flee": frame_with(bar="map", pane="text")}
	route, records, shots_dir = write_scenario(tmp_path / "f", basic_route(keys=2), rows, shots)
	seq, unattached = pc.build_sequence(pc.load_records(records), shots_dir)
	assert unattached == []
	names = [it["shot"] for it in seq]
	assert names.index("x001-flee") < names.index("a1")


def test_shot_chain_carry_over_is_not_a_new_message(tmp_path):
	rows = [line(0, (14, 4, 6), "a0"), line(1, (14, 3, 6), "a1", plane2=128)]
	shots = {"start": frame_with(), "a0": frame_with(bar="map", pane="text"),
	         "a1": frame_with(bar="map", pane="text")}
	route, records, shots_dir = write_scenario(tmp_path / "c", basic_route(keys=2), rows, shots)
	doc = pc.build(route, "A", records, shots_dir)
	v = verdicts(doc)
	assert v[0] == "original-only"        # the first text is new
	assert v[1] == "design-only"          # the same text carried over is not a new firing


# --------------------------------------------------------------------------
# Named refusals
# --------------------------------------------------------------------------

def test_missing_shot_is_refused(tmp_path):
	rows = [line(0, (14, 4, 6), "a0"), line(1, (14, 3, 6), "nope")]
	route, records, shots = write_scenario(tmp_path / "m", basic_route(keys=2), rows,
	                                       {"start": frame_with(), "a0": frame_with(bar="map")})
	with pytest.raises(pc.PorRouteCompareError, match="missing shot: nope"):
		pc.build(route, "A", records, shots)


def test_duplicate_index_with_different_key_is_refused(tmp_path):
	rows = [line(0, (14, 4, 6), "a0"), line(0, (14, 4, 6), "a0", key="left")]
	route, records, shots = write_scenario(tmp_path / "dup", basic_route(keys=1), rows,
	                                       {"start": frame_with(), "a0": frame_with(bar="map")})
	with pytest.raises(pc.PorRouteCompareError, match="duplicate index 0 with different keys"):
		pc.load_records(records)


def test_truncated_records_line_is_refused(tmp_path):
	route, records, shots = basic_scenario(tmp_path / "t")
	text = records.read_text(encoding="utf-8")
	records.write_text(text[:-25], encoding="utf-8")
	with pytest.raises(pc.PorRouteCompareError, match="not valid JSON \\(truncated\\?\\)"):
		pc.load_records(records)


def test_missing_route_is_refused(tmp_path):
	with pytest.raises(pc.PorRouteCompareError, match="missing input: route not found"):
		pc.load_route(tmp_path / "absent.json", "A")


def test_missing_records_is_refused(tmp_path):
	with pytest.raises(pc.PorRouteCompareError, match="missing input: records not found"):
		pc.load_records(tmp_path / "absent.jsonl")


def test_output_inside_install_is_refused(tmp_path):
	install = tmp_path / "data" / "GAME"
	install.mkdir(parents=True)
	with pytest.raises(pc.PorRouteCompareError, match="inside the game install"):
		pc.check_out(install / "out", install)


def test_output_must_be_under_a_data_folder(tmp_path):
	with pytest.raises(pc.PorRouteCompareError, match="under a folder named data"):
		pc.check_out(tmp_path / "out", None)


def test_cli_refuses_missing_input_with_code_2(tmp_path, capsys):
	rc = pc.main(["--route", str(tmp_path / "no.json"), "--records", str(tmp_path / "no.jsonl"),
	              "--shots", str(tmp_path), "-o", str(tmp_path / "data" / "out")])
	assert rc == 2
	assert "missing input" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Determinism and outputs
# --------------------------------------------------------------------------

def test_outputs_are_deterministic(tmp_path):
	route, records, shots = basic_scenario(tmp_path / "s")
	a = pc.build(route, "A", records, shots)
	b = pc.build(route, "A", records, shots)
	pc.write_outputs(a, tmp_path / "data" / "one")
	pc.write_outputs(b, tmp_path / "data" / "two")
	for name in (pc.JSON_NAME, pc.MD_NAME):
		assert (tmp_path / "data" / "one" / name).read_bytes() == (tmp_path / "data" / "two" / name).read_bytes()


def test_outputs_carry_playable_false_and_no_absolute_paths(tmp_path):
	route, records, shots = basic_scenario(tmp_path / "s")
	doc = pc.build(route, "A", records, shots)
	assert doc["playable"] is False
	text = json.dumps(doc)
	assert str(tmp_path) not in text
	assert doc["inputs"]["route"]["name"] == "route.json"


# --------------------------------------------------------------------------
# Real data (skipped unless the run folder exists)
# --------------------------------------------------------------------------

real = pytest.mark.skipif(not (REAL_RUN.is_dir() and REAL_ROUTE.is_file() and REAL_RECORDS.is_file()),
                          reason="data/work/por-route-live/run1 or the route is absent (git-ignored)")


@real
def test_real_run_verdicts_and_validation(tmp_path):
	doc = pc.build(REAL_ROUTE, "A", REAL_RECORDS, REAL_RUN)
	v = verdicts(doc)
	assert len(v) == 92
	assert v[20] == "design-only" and v[69] == "design-only"
	assert v[44] == "agree (one step offset)" and v[45] == "agree (one step offset)"
	assert v[48] == "original-only"
	assert v[83] == "original-only"
	assert v[4] == "original-only" and v[57] == "original-only"
	assert v[82] == "agree"
	assert v[46] == "not-comparable" and v[47] == "not-comparable"
	assert doc["validation"]["agree"] == doc["validation"]["total"] == 19
	assert doc["summary"]["position"]["match"] == 74
	assert sum(doc["summary"]["verdicts"].values()) == 92
	pc.write_outputs(doc, tmp_path / "data" / "real")
	assert (tmp_path / "data" / "real" / pc.MD_NAME).is_file()
