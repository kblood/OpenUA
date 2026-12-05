"""G-ART wave Q2, Q-D1 prep: tests for tools/gfx_q1d_route.py (static routes to the two Q-D1 hooks).

Synthetic: the route search on blank 16x16 grids (walls, secret doors, forbidden cells, left-only turns).
Real data (skipped unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set and the D5e backup, the T-Q6 and T-Q7
variants exist): build the Q-D1 folders into a tmp folder named data, replay the routes with the unchanged
tools/gfx_q8_route_replay.py rules, check the woman variant's changed offsets. Never touches data/work/frua-dos.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import geo  # noqa: E402
import gfx_q1d_route as q1d  # noqa: E402
import gfx_q8_route_replay as q8  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
needs_real = pytest.mark.skipif(
	not (FRUA and POR and (q1d.DESIGN_SRC / q1d.GEO_NAME).is_file() and (q1d.T6_DESIGN / q1d.GEO_NAME).is_file()
		 and (q1d.T7_DESIGN / q1d.PICF_NAME).is_file() and q1d.STOCK_DUNGCOM.is_file()),
	reason="needs OPENUA_FRUA_DOS, OPENUA_POR_INSTALL, the D5e backup and the T-Q6 / T-Q7 variants")

SOLID = 0xF0      # id 15, blocked
SECRET = 0x10     # id 1, secret door (the attribute nibble is 0 here)


def blank(width: int = 16, height: int = 16) -> geo.Geo:
	return geo.Geo.blank(width, height)


def replay_on(g: geo.Geo, start, keys):
	return q8.replay(g, start, keys, order="nesw", turn=-2)


def test_straight_line_north_uses_up_only():
	g = blank()
	r = q1d.find_route(g, (5, 5, 0), (5, 2), set())
	assert r["keys"] == ["up", "up", "up"]
	assert r["cost"] == 3


def test_turn_to_east_uses_three_lefts_not_right():
	g = blank()
	r = q1d.find_route(g, (5, 5, 0), (8, 5), set())
	assert r["keys"] == ["left", "left", "left", "up", "up", "up"]
	assert "right" not in r["keys"]


def test_only_left_and_up_and_enter_appear_on_every_route():
	g = blank()
	g.set_cell(col=5, row=4, walls=(SOLID, SOLID, SOLID, SOLID))
	r = q1d.find_route(g, (5, 5, 0), (7, 1), set())
	assert r is not None
	assert set(r["keys"]) <= {"left", "up", "enter"}


def test_solid_wall_forces_a_detour_and_replays_to_target():
	g = blank()
	g.set_cell(col=5, row=5, walls=(SOLID, 0, 0, 0))     # blocks (x=5,y=5) going north (col=y, row=x)
	r = q1d.find_route(g, (5, 5, 0), (5, 2), set())
	assert r is not None and r["keys"] != ["up", "up", "up"]
	res = replay_on(g, (5, 5, 0), r["keys"])
	assert res["status"] == "end"
	assert res["end_PoR_xy"] == [5, 2]


def test_secret_door_adds_one_sacrificial_enter():
	g = blank()
	g.set_cell(col=5, row=5, walls=(SECRET, 0, 0, 0))     # north edge of (x=5,y=5) is a secret door
	r = q1d.find_route(g, (5, 5, 0), (5, 2), set())
	assert r["keys"] == ["up", "enter", "up", "up"]
	res = replay_on(g, (5, 5, 0), r["keys"])
	assert res["status"] == "end" and res["end_PoR_xy"] == [5, 2]
	assert [t["n"] for t in res["trace"] if t.get("swallowed")] == [1]


def test_forbidden_cell_is_never_entered():
	g = blank()
	r = q1d.find_route(g, (5, 5, 0), (5, 2), {(5, 4)})
	assert r is not None
	res = replay_on(g, (5, 5, 0), r["keys"])
	entered = [tuple(t["to"][:2]) for t in res["trace"] if t.get("key") == "up" and "to" in t]
	assert (5, 4) not in entered
	assert res["end_PoR_xy"] == [5, 2]


def test_target_behind_forbidden_ring_is_unreachable():
	g = blank()
	ring = {(5, 1), (4, 2), (6, 2), (5, 3)}               # the four neighbours of (5,2)
	assert q1d.find_route(g, (5, 5, 0), (5, 2), ring) is None


def test_start_cell_is_not_reentered_by_a_walk_back():
	g = blank()
	r = q1d.find_route(g, (5, 5, 0), (5, 3), {(5, 5)})     # start forbidden as a hook; route must not revisit it
	assert r is not None
	res = replay_on(g, (5, 5, 0), r["keys"])
	entered = [tuple(t["to"][:2]) for t in res["trace"] if t.get("key") == "up" and "to" in t]
	assert (5, 5) not in entered


def test_hooked_cells_reports_readout_xy():
	g = blank()
	g.set_cell(col=3, row=10, special=21)                 # event 20 hooked at FRUA cell (col 3, row 10)
	assert q1d.hooked_cells(g) == {(10, 3): 20}


def test_refuses_output_outside_a_data_folder(tmp_path):
	assert q1d.main(["--out", str(tmp_path / "x")]) == 2


@needs_real
def test_real_build_routes_pass_and_replay(tmp_path):
	out = tmp_path / "data" / "q1d"
	rc = q1d.main(["--out", str(out)])
	assert rc == 0
	res = json.loads((out / "q1d-result.json").read_text(encoding="utf-8"))
	assert res["ok"] is True
	c = res["combat"]["route"]
	assert c["end_PoR_xy"] == [10, 3]
	assert c["fires"] == [{"cell_PoR_xy": [10, 3], "event": 20, "type": 1, "key": c["n_keys"] - 1}]
	assert set(c["keys"]) <= {"left", "up", "enter"}
	assert c["checks"] == {"status_end": True, "end_is_target": True, "only_target_fires": True,
						   "no_combat_before_target": True, "entered_cells_unhooked_except_target": True}


@needs_real
def test_real_combat_route_replays_with_unchanged_q8_rules(tmp_path):
	out = tmp_path / "data" / "q1d"
	assert q1d.main(["--out", str(out)]) == 0
	routes = json.loads((out / "routes_q1d.json").read_text(encoding="utf-8"))
	g = geo.Geo.parse((out / "combat" / "PORSLICE.DSN" / q1d.GEO_NAME).read_bytes())
	start = tuple(json.loads((out / "q1d-result.json").read_text(encoding="utf-8"))["start"]["readout_xyf"])
	res = replay_on(g, start, routes["R_Q1D_combat_hob_troll"]["keys"])
	assert res["status"] == "end"
	assert res["end_PoR_xy"] == [10, 3]
	assert [(f["event"], f["type"]) for f in res["fires"]] == [(20, 1)]


@needs_real
def test_real_variants_change_only_the_intended_bytes(tmp_path):
	out = tmp_path / "data" / "q1d"
	assert q1d.main(["--out", str(out)]) == 0
	base = (q1d.DESIGN_SRC / q1d.GEO_NAME).read_bytes()
	woman = (out / "woman" / "PORSLICE.DSN" / q1d.GEO_NAME).read_bytes()
	diff = [i for i, (a, b) in enumerate(zip(base, woman)) if a != b]
	assert diff == [38, 39, 3952, 3953]                    # entry 0 row/col, event 8 picture bytes (T-Q7)
	walls_base = geo.Geo.parse(base)
	walls_combat = geo.Geo.parse((out / "combat" / "PORSLICE.DSN" / q1d.GEO_NAME).read_bytes())
	for col in range(16):
		for row in range(16):
			assert walls_base.cell(col, row)[:4] == walls_combat.cell(col, row)[:4]
	assert walls_combat.event_type(q1d.COMBAT_EVENT) == 1


@needs_real
def test_real_woman_hook_is_not_walkable_from_entry_zero(tmp_path):
	out = tmp_path / "data" / "q1d"
	assert q1d.main(["--out", str(out)]) == 0
	res = json.loads((out / "q1d-result.json").read_text(encoding="utf-8"))
	assert res["walk_reach"]["woman_hook_from_entry0"]["reachable_ignoring_hooks"] is False
	assert res["walk_reach"]["combat_hook_from_entry0"]["reachable_ignoring_hooks"] is True
	assert res["woman"]["route"]["keys"] == []
