"""Tests for tools/por_slice_route.py (T12.15): the scripted route through the M4 slice.

Synthetic tests build tiny GEO areas in memory (tools/geo.py) and run no process. The real-data
tests read the final design and the observed-events sidecar, read only; they are skipped unless
both exist (data/ is git-ignored). Nothing here starts DOSBox-X, OpenUA or an emulator.
"""
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOLS = REPO / "tools"
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

import por_slice_route as sr  # noqa: E402
from geo import Geo  # noqa: E402

DESIGN = REPO / "data" / "work" / "por-slice" / "run-corrected-sets" / "final" / "PORSLICE.DSN"
EVIDENCE = sr.DEFAULT_EVIDENCE

OPEN = 0x00
SOLID = 0xE1   # class 14 (solid), slot 1
DOOR1 = 0x12   # class 1 (door 1, passable), slot 2
BLOCKED = 0xF3  # class 15 (door 2 or 3: the Blocked-menu edge), slot 3


def make_geo(w, h, walls=None, hooks=None):
	"""walls: {(col,row): (N,E,S,W)}; hooks: {(col,row): event index}; events are set by the caller."""
	g = Geo.blank(w, h)
	walls = walls or {}
	hooks = hooks or {}
	for c in range(w):
		for r in range(h):
			wl = walls.get((c, r), (OPEN, OPEN, OPEN, OPEN))
			special = hooks[(c, r)] + 1 if (c, r) in hooks else 0
			g.set_cell(c, r, walls=wl, special=special)
	return g


def area(number, geo):
	return sr.Area(number, geo)


def at(cell):
	"""A plain goal: the walk ends on `cell` (synthetic cells carry no hook)."""
	return lambda a, c, r, f, ev: (c, r) == cell


def line_geo(n_cells, walls=None, hooks=None):
	"""A 1 x n corridor (col 0, rows 0..n-1): a straight line for the walk rules."""
	return make_geo(1, n_cells, walls=walls, hooks=hooks)


# --------------------------------------------------------------------------
# Walls and coordinates
# --------------------------------------------------------------------------

def test_wall_classes_follow_the_layout_map_edge_writes():
	assert sr.wall_class(OPEN) == "open"
	assert sr.wall_class(SOLID) == "solid"
	assert sr.wall_class(DOOR1) == "door1"
	assert sr.wall_class(BLOCKED) == "blocked"
	assert sr.wall_class(0x21) == "unknown"


def test_wall_passable_is_por_maps_unconditional_rule():
	assert sr.wall_passable(OPEN) is True
	assert sr.wall_passable(DOOR1) is True       # slot 2, door 1
	assert sr.wall_passable(SOLID) is False      # door 0, slot 1
	assert sr.wall_passable(BLOCKED) is False    # door 2/3
	assert sr.wall_passable(0x21) is False       # unknown class is never passable


def test_pox_transposes_the_frua_cell():
	# FRUA (col, row) = (y, x): the PoR start (15, 4) is FRUA (col 4, row 15)
	assert sr.pox(4, 15) == [15, 4]
	assert sr.pox(0, 11) == [11, 0]


def test_facing_steps_match_the_frua_convention():
	# N (0) is col-1, E (2) is row+1, S (4) is col+1, W (6) is row-1 (geo.py, por_map.EDGES)
	assert sr.STEP == {0: (-1, 0), 2: (0, 1), 4: (1, 0), 6: (0, -1)}
	assert sr.FACE_NAME == {0: "N", 2: "E", 4: "S", 6: "W"}


# --------------------------------------------------------------------------
# Search: keys, turns, blocked edges, transit rules
# --------------------------------------------------------------------------

def test_one_step_west_is_a_single_up():
	a = area(10, make_geo(3, 3))
	steps = sr.search(a, (1, 1, 6), at((1, 0)))
	assert [s["key"] for s in steps] == ["up"]
	assert steps[0]["to"] == (1, 0, 6)


def test_left_turns_anticlockwise_and_then_steps():
	# facing N, the goal is east of the party: left,left,left (N->W->S->E), then up
	a = area(10, make_geo(3, 3))
	steps = sr.search(a, (1, 0, 0), at((1, 1)))
	assert [s["key"] for s in steps] == ["left", "left", "left", "up"]
	assert steps[-1]["to"] == (1, 1, 2)


def test_blocked_edge_is_refused_unless_allowed():
	# column 0, rows 0..2: the edge between rows 1 and 2 is class 15 on both sides
	g = line_geo(3, walls={(0, 1): (OPEN, OPEN, OPEN, BLOCKED), (0, 2): (OPEN, OPEN, OPEN, BLOCKED)})
	a = area(10, g)
	start = (0, 0, 2)
	assert sr.search(a, start, at((0, 2))) is None
	steps = sr.search(a, start, at((0, 2)), allow_blocked=True)
	assert steps is not None and steps[-1]["blocked"] is True


def test_asymmetric_edge_is_blocked():
	# (0,0) E open, but (0,1) W is solid: one side is not enough
	g = line_geo(2, walls={(0, 0): (OPEN, OPEN, OPEN, OPEN), (0, 1): (OPEN, OPEN, OPEN, SOLID)})
	assert sr.search(area(10, g), (0, 0, 2), at((0, 1))) is None


def test_a_passage_cell_cannot_be_transited():
	# the only corridor passes the passage cell (0,1): a walk may end on it, not pass it
	g = line_geo(3, hooks={(0, 1): 0})
	a_geo = g
	a_geo.set_passage(0, 11, 0, 0, facing=2, cond_type=8, cond_param=0x02)
	a = area(10, a_geo)
	assert sr.search(a, (0, 0, 2), at((0, 2))) is None
	goal = sr.goal_passage((0, 1), 2)
	steps = sr.search(a, (0, 0, 2), goal)
	assert steps is not None and steps[-1]["fires"] == 0


def test_a_message_cell_may_be_transited_and_is_reported():
	g = line_geo(3, hooks={(0, 1): 0})
	g.set_message(0, [5])
	a = area(10, g)
	steps = sr.search(a, (0, 0, 2), at((0, 2)))
	assert steps is not None
	fired = [s["fires"] for s in steps if s["fires"] is not None]
	assert fired == [0]          # the message at (0,1) fires once and is reported, not avoided


def test_search_is_deterministic():
	g = make_geo(4, 4, walls={(1, 1): (SOLID, OPEN, OPEN, OPEN)})
	a = area(10, g)
	s1 = sr.search(a, (0, 0, 2), at((3, 3)))
	s2 = sr.search(a, (0, 0, 2), at((3, 3)))
	assert s1 == s2


def test_replay_reproduces_the_search_states():
	g = make_geo(4, 4, walls={(1, 1): (SOLID, OPEN, OPEN, OPEN)})
	a = area(10, g)
	start = (0, 0, 2)
	steps = sr.search(a, start, at((3, 2)))
	keys = [s["key"] for s in steps]
	got = sr.replay(a, start, keys, allow_blocked=False)
	ups = [s for s in steps if s["key"] == "up"]
	assert [st for st, _, _ in got] == [s["to"] for s in ups]


def test_replay_refuses_an_impassable_up():
	a = area(10, make_geo(2, 2, walls={(0, 0): (OPEN, SOLID, OPEN, OPEN)}))
	with pytest.raises(sr.Refusal):
		sr.replay(a, (0, 0, 2), ["up"], allow_blocked=False)


def test_passage_step_reports_the_transfer():
	g = line_geo(2, hooks={(0, 1): 0})
	g.set_passage(0, 11, 4, 9, facing=2, cond_type=8, cond_param=0x02)
	a = area(10, g)
	steps = sr.search(a, (0, 0, 2), sr.goal_passage((0, 1), 2))
	assert steps[-1]["key"] == "up" and steps[-1]["fires"] == 0
	assert g.passage(0)["dest_area"] == 11


# --------------------------------------------------------------------------
# Gate, passages, dismissals, sidecar, output folder
# --------------------------------------------------------------------------

def test_fires_on_arrival_uses_the_facing_mask():
	gate = {"mask": 0x02}           # facing E only
	assert sr.fires_on_arrival(gate, 2) is True
	assert sr.fires_on_arrival(gate, 6) is False
	assert sr.fires_on_arrival(gate, 0) is False


def test_dismiss_records_one_enter_per_line():
	recs = [{"n": 1, "route": "A", "segment": "A1", "area": 10, "key": "up",
			 "cell_por": [15, 4], "cell_frua": [4, 15], "facing": "E", "blocked_edge": False,
			 "fires": {"kind": "message", "lines": 2}, "flags": []}]
	out, n = sr.dismiss_records(recs, {}, None, 1)
	enters = [r for r in out if r["key"] == "enter"]
	assert len(enters) == 2 and n == 3


def test_message_slot_needs_exactly_one_event_for_a_value():
	with pytest.raises(sr.Refusal):
		sr.message_slot({0: {"value": 128}, 1: {"value": 128}}, 128)
	assert sr.message_slot({0: {"value": 17}, 1: {"value": 128}}, 128) == 1


def test_check_out_needs_data_new_and_outside_the_design(tmp_path):
	design = tmp_path / "data" / "design"
	design.mkdir(parents=True)
	with pytest.raises(sr.Refusal):
		sr.check_out(design, tmp_path / "out")               # no folder named data
	(tmp_path / "data" / "full").mkdir()
	(tmp_path / "data" / "full" / "x.txt").write_text("x", encoding="utf-8")
	with pytest.raises(sr.Refusal):
		sr.check_out(design, tmp_path / "data" / "full")     # not empty
	with pytest.raises(sr.Refusal):
		sr.check_out(design, design / "inner")               # inside the design
	ok = sr.check_out(design, tmp_path / "data" / "new")
	assert ok.name == "new"


def test_main_refuses_an_out_outside_data_and_writes_nothing(tmp_path):
	rc = sr.main(["--design", str(tmp_path), "--out", str(tmp_path / "out")])
	assert rc == 2
	assert not (tmp_path / "out").exists()


def test_not_converted_list_names_the_claimed_content():
	cats = {c for c, _, _ in sr.NOT_CONVERTED}
	for needed in ("monsters", "menus", "text", "scripts", "art", "encounters"):
		assert needed in cats
	assert any("temple" in item for _, item, _ in sr.NOT_CONVERTED)


# --------------------------------------------------------------------------
# Real data (skipped unless the final design and the sidecar exist)
# --------------------------------------------------------------------------

real = pytest.mark.skipif(not (DESIGN.is_dir() and EVIDENCE.is_file()),
						  reason="final design (data/work/por-slice/run1) or evidence sidecar not on disk")


@real
def test_real_route_passes_its_structural_checks():
	doc = sr.build(DESIGN, EVIDENCE)
	assert doc["verdict"] == "pass", [c for c in doc["checks"] if c["status"] != "pass"]
	assert doc["playable"] is False


@real
def test_real_route_a_fights_last_on_the_first_value_129_cell_and_fires_no_message():
	doc = sr.build(DESIGN, EVIDENCE)
	recs = [r for s in doc["routes"]["A"]["segments"] for r in s["records"]]
	fires = [r for r in recs if r["fires"]]
	combat = [r for r in fires if r["fires"]["kind"] == "combat"]
	assert len(combat) == 1 and recs[-1] is combat[0]
	assert combat[0]["cell_por"] == [13, 1]
	assert not [r for r in recs if r["fires"] and r["fires"]["kind"] == "message"]
	# the route's passages: the east gateway into area 11, then the west return with the slums text
	gw = [r for r in fires if r["fires"]["kind"] == "passage"]
	assert [r["fires"]["dest_area"] for r in gw] == [11, 10]
	assert gw[1]["fires"]["arrival"]["text"].startswith(sr.COMMITTED_QUOTES[128])


@real
def test_real_route_b_reaches_the_kobold_cell():
	doc = sr.build(DESIGN, EVIDENCE)
	seg = doc["routes"]["B"]["segments"][0]
	assert seg["end_por"][:2] == [7, 0]
	assert any(r["blocked_edge"] for r in seg["records"])


@real
def test_real_build_is_deterministic():
	d1 = sr.build(DESIGN, EVIDENCE)
	d2 = sr.build(DESIGN, EVIDENCE)
	assert json.dumps(d1, sort_keys=True) == json.dumps(d2, sort_keys=True)


# ---- T12.21: the corrected route (value 128 expects nothing; the fight on the first value-129 cell;
# the slums text on the west return). Synthetic: a 16 x 16 pair of areas, open walls, the events
# placed by the test. The real-data tests above read the corrected final design. ----------------

GATEWAY_TEXT = sr.GATEWAY_QUOTE + ". THE CITY WATCH EYES YOU SUSPICIOUSLY."
SLUMS_TEXT = sr.COMMITTED_QUOTES[128] + ".  SMALL, UGLY THINGS SCURRY FROM BENEATH YOUR FEET."
ENTRY_CELLS_POR = [(14, 0), (15, 0), (15, 2)]        # value-128 cells, PoR (x, y): unhooked
ORC_CELLS_POR = [(13, 1), (11, 0), (12, 0), (13, 0), (11, 1), (12, 1)]


def _slice_geo(tmp_strings):
	g = Geo.blank(16, 16)
	strings = [""] * 400
	for i, t in enumerate(tmp_strings):
		strings[i] = t
	g.strg_write(strings)
	return g


def _slice_evidence(tmp: Path, events: list) -> Path:
	p = tmp / "data" / "synth" / "observed.json"
	p.parent.mkdir(parents=True, exist_ok=True)
	doc = {"schema": sr.EVIDENCE_SCHEMA, "events": events, "not_converted": []}
	p.write_text(json.dumps(doc), encoding="utf-8")
	return p


def _slice_design(tmp: Path, *, extra_hook_por=None, name="design") -> tuple:
	"""A synthetic corrected slice: GEO010 (start entry row 15, col 4, facing W; the east passage on
	PoR (15,4); the orc combat on the six value-129 cells; the kobold combat on PoR (7,0)) and GEO011
	(the west return passage on PoR (0,4)). extra_hook_por: a PoR cell that gets a message hook (the
	negative test: a value-128 cell with a hook)."""
	g10 = _slice_geo([GATEWAY_TEXT, "ORC", "KOBOLD", SLUMS_TEXT])
	g10.set_entry_point(0, row=15, col=4, facing=6)
	g10.set_passage(0, dest_area=11, x=4, y=0, facing=2, cond_type=8, cond_param=0x02)  # FRUA (4,15)
	ev = bytearray(g10.event(0))
	ev[10], ev[11] = 1, 0                                       # arrival text id 1 (gateway)
	g10.set_event(0, bytes(ev))
	g10.set_cell(4, 15, walls=(0, 0, 0, 0), special=1, zone=0, flags=0)
	g10.set_combat(1, [(3, 4)], text_id=2)
	for x, y in ORC_CELLS_POR:
		g10.set_cell(y, x, walls=(0, 0, 0, 0), special=2, zone=0, flags=0)
	g10.set_combat(2, [(1, 12)], text_id=3)
	g10.set_cell(0, 7, walls=(0, 0, 0, 0), special=3, zone=0, flags=0)  # PoR (7, 0)
	if extra_hook_por is not None:
		x, y = extra_hook_por
		g10.set_message(3, text_ids=[1])
		g10.set_cell(y, x, walls=(0, 0, 0, 0), special=4, zone=0, flags=0)
	g11 = _slice_geo([SLUMS_TEXT])
	g11.set_passage(0, dest_area=10, x=15, y=4, facing=6, cond_type=8, cond_param=0x08)
	ev = bytearray(g11.event(0))
	ev[10], ev[11] = 1, 0                                       # arrival text id 1 (slums)
	g11.set_event(0, bytes(ev))
	g11.set_cell(4, 0, walls=(0, 0, 0, 0), special=1, zone=0, flags=0)
	d = tmp / "data" / "synth" / name
	d.mkdir(parents=True, exist_ok=True)
	(d / "GEO010.DAT").write_bytes(g10.build())
	(d / "GEO011.DAT").write_bytes(g11.build())
	events = [{"index": 0, "value": 128, "string": SLUMS_TEXT.split("  ")[0] + ".",
			   "text_id": 1, "chars": 56, "por_cells": [list(c) for c in ENTRY_CELLS_POR],
			   "cells_hooked": 0, "ok_walks": 0}]
	return d, _slice_evidence(tmp, events)


def _check(doc, cid):
	return [c["status"] for c in doc["checks"] if c["id"] == cid]


def test_synthetic_corrected_slice_passes_the_route_checks(tmp_path):
	d, ev = _slice_design(tmp_path)
	doc = sr.build(d, ev)
	assert doc["verdict"] == "pass", [c for c in doc["checks"] if c["status"] != "pass"]
	assert _check(doc, "area-entry-unhooked") == ["pass"]
	assert _check(doc, "value-128-cells-expect-nothing") == ["pass"]
	assert _check(doc, "route-A-no-message") == ["pass"]
	assert _check(doc, "arrival-text-return") == ["pass"]
	assert _check(doc, "orc-cell-is-the-observed-walk") == ["pass"]
	recs = [r for s in doc["routes"]["A"]["segments"] for r in s["records"]]
	assert recs[-1]["fires"]["kind"] == "combat" and recs[-1]["cell_por"] == [13, 1]


def test_a_value_128_cell_with_a_hook_fails_the_area_entry_check(tmp_path):
	d, ev = _slice_design(tmp_path, extra_hook_por=(14, 0), name="hooked")
	doc = sr.build(d, ev)
	assert doc["verdict"] == "fail"
	assert _check(doc, "area-entry-unhooked") == ["fail"]


def test_a_second_value_128_hook_also_fails_the_check(tmp_path):
	d, ev = _slice_design(tmp_path, extra_hook_por=(15, 0), name="hooked2")
	doc = sr.build(d, ev)
	assert _check(doc, "area-entry-unhooked") == ["fail"]
	assert doc["verdict"] == "fail"


def test_map_sidecar_matches_by_text_and_marks_the_area_entry_value():
	g = _slice_geo(["A HUGE ROOM IS EMPTY."])
	g.set_message(0, text_ids=[1])
	area = sr.Area(10, g)
	obs = {0: {"index": 0, "value": 17, "string": "A HUGE ROOM IS EMPTY.", "chars": 21},
		   1: {"index": 1, "value": 128, "string": SLUMS_TEXT, "chars": len(SLUMS_TEXT),
			   "por_cells": [[14, 0]]}}
	mapped, rows = sr.map_sidecar(area, obs)
	assert mapped == {0: obs[0]}
	assert rows == [(0, "ok"), (1, "area-entry")]
	assert sr.entry_cells_of(obs) == [(0, 14)]               # FRUA (col 0, row 14)


def test_map_sidecar_refuses_a_text_it_cannot_match_and_a_length_it_cannot_confirm():
	g = _slice_geo(["SAME TEXT.", "SAME TEXT."])
	g.set_message(0, text_ids=[1])
	g.set_message(1, text_ids=[2])
	area = sr.Area(10, g)
	ambiguous = {0: {"index": 0, "value": 17, "string": "SAME TEXT.", "chars": 10}}
	assert sr.map_sidecar(area, ambiguous)[1] == [(0, "ambiguous")]
	absent = {0: {"index": 0, "value": 17, "string": "OTHER TEXT.", "chars": 11}}
	assert sr.map_sidecar(area, absent)[1] == [(0, "unmatched")]
	g2 = _slice_geo(["ONE TEXT."])
	g2.set_message(0, text_ids=[1])
	short = {0: {"index": 0, "value": 17, "string": "ONE TEXT.", "chars": 99}}
	assert sr.map_sidecar(sr.Area(10, g2), short)[1] == [(0, "length")]


def test_arrival_of_reads_the_passage_word_from_the_areas_own_table():
	g = _slice_geo(["", "", "THE SLUMS."])
	g.set_passage(0, dest_area=10, x=15, y=4, facing=6, cond_type=8, cond_param=0x08)
	ev = bytearray(g.event(0))
	ev[10], ev[11] = 3, 0
	g.set_event(0, bytes(ev))
	assert sr.arrival_of(sr.Area(11, g), 0) == {"text_id": 3, "text": "THE SLUMS.", "string_area": 11}
	g.set_passage(1, dest_area=10, x=15, y=4, facing=6)
	assert sr.arrival_of(sr.Area(11, g), 1) is None


def test_encounter_cells_of_the_slice_manifest_need_one_combat_event_per_fight(tmp_path):
	d, _ = _slice_design(tmp_path, name="enc")
	area10 = sr.load_design(d)["areas"][10]
	enc = sr.encounter_cells(area10)
	assert set(enc) == {"orc-129", "kobold-134-7-0"}
	assert sorted(enc["orc-129"]["cells"]) == sorted((y, x) for x, y in ORC_CELLS_POR)
	assert enc["orc-129"]["event"] == 1 and enc["kobold-134-7-0"]["cell"] == (0, 7)
