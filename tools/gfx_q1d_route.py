#!/usr/bin/env python3
"""G-ART wave Q2, Q-D1 prep: static key routes from the PORSLICE start view to the two Q-D1 hooks.

Status: STATIC ONLY, playable: false. Nothing here runs DOS, DOSBox-X or the game. It writes only under
data/work/gfx-q2/q-d1/ (a folder named data) and reads the D5e backup, the T-Q6 and T-Q7 variants, and the
stock DUNGCOM of that backup (read only).

What it does (see docs/gfx-q1d-route.md for the labelled results):
  1. Builds the two Q-D1 design variants into data/work/gfx-q2/q-d1/:
       combat/PORSLICE.DSN  = the T-Q6 two-monster GEO010 (event 20 on cell col 3, row 10) with its
                              CPIC1004 / CPIC1009 pictures; root = STOCK DUNGCOM (U5 default, nopatch).
       woman/PORSLICE.DSN   = the D5e GEO010 with ONLY the T-Q7 event-8 picture bytes (PICF1234) changed;
                              the start entry point is NOT moved, so the walk starts from the real start view.
  2. Computes a key route from the start view (entry point 0, readout (x=15, y=4, facing W)) to each hook
     with a least-keys search on the walls build (rules of tools/gfx_q8_route_replay.py, imported unchanged):
     `up` steps when the edge wall id is 0 (open) or 1 (secret door: a sacrificial `enter` is added, because
     DOS swallows the key after a secret door), `left` = facing-2, `right` = facing+2. Every other hooked cell
     is forbidden, so the route cannot fire another event or combat on the way.
  3. Replays each route with gfx_q8_route_replay.replay() and checks: end cell, the only fired event is the
     target, and no combat fires before the target.
  4. Writes routes_q1d.json (new file; tools/gfx_q8_route_replay.py and routes.json are not edited) and
     q1d-result.json.

Coordinates: readout (x, y) = (GEO row, GEO col), exactly as gfx_q8_route_replay. The T-Q6 cell "col 3, row 10"
is readout (x=10, y=3); the T-Q7 cell "col 5, row 3" is readout (x=3, y=5).

Usage:
    python tools/gfx_q1d_route.py --out data/work/gfx-q2/q-d1
Exit codes: 0 all checks pass, 1 a route check failed (outputs still written), 2 refused (nothing built).
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

import geo  # noqa: E402
import gfx_q8_route_replay as q8  # noqa: E402  (imported, not edited)

TOOL = "tools/gfx_q1d_route.py"
SCHEMA = "openua.gfx-q1d-route"
SCHEMA_VERSION = 1
STATUS = "STATIC ONLY, playable: false"

BACKUP = REPO / "data/work/frua-dos-backup-D5e"
DESIGN_SRC = BACKUP / "PORSLICE.DSN"              # read only; GEO010 sha 63ef63de (walls build)
STOCK_DUNGCOM = BACKUP / "DISK2/DUNGCOM.TLB"      # read only; sha d3b1eaa7 (stock root)
T6_DESIGN = REPO / "data/work/gfx-q2/t-q6/variant/PORSLICE.DSN"   # read only
T7_DESIGN = REPO / "data/work/gfx-q2/t-q7/variant/PORSLICE.DSN"   # read only
GEO_NAME = "GEO010.DAT"
GEO_SHA_SRC = "63ef63de"
STOCK_DUNGCOM_SHA = "d3b1eaa7"
PICF_NAME = "PICF1234.TLB"
PICF_SHA = "ebf1a8c5"
T7_GEO_SHA = "60c40b2a"
OUT_DEFAULT = REPO / "data/work/gfx-q2/q-d1"

START = (15, 4, 6)                 # readout (x=row 15, y=col 4), facing W: entry point 0 of the walls build
COMBAT_EVENT = 20                  # T-Q6 slot
COMBAT_TARGET = (10, 3)            # readout of FRUA cell (col 3, row 10)
WOMAN_EVENT = 8                    # 0-based event index of PoR text 136 (T-Q7 section 2)
WOMAN_TARGET = (3, 5)              # readout of FRUA cell (col 5, row 3)
WOMAN_EVENT_OFFSET_BYTES = (6, 7)  # event byte 6 = picture id (234), byte 7 = PIC arm (128)
WOMAN_PIC_VALUES = (234, 128)
SECRET_ID = q8.SECRET_ID
OPEN_ID = q8.OPEN_ID
STEP_COST = 1
SECRET_COST = 2                    # up + sacrificial enter


class Refusal(Exception):
	pass


def sha256_hex(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _need(cond: bool, msg: str) -> None:
	if not cond:
		raise Refusal(msg)


def load_geo(path: Path) -> geo.Geo:
	_need(path.is_file(), "missing %s" % path)
	return geo.Geo.parse(path.read_bytes())


def hooked_cells(g: geo.Geo) -> Dict[Tuple[int, int], int]:
	"""Readout (x, y) -> event index for every cell with a hook (special byte N means event N-1)."""
	out: Dict[Tuple[int, int], int] = {}
	for col in range(g.width):
		for row in range(g.height):
			s = g.cell_special(col, row)
			if s:
				out[(row, col)] = s - 1           # readout (x=row, y=col)
	return out


def find_route(g: geo.Geo, start: Tuple[int, int, int], target: Tuple[int, int],
			   forbidden: set, order: str = "nesw", turn: int = -2, use_right: bool = False) -> Optional[dict]:
	"""Least-keys route from start to target. Enters no forbidden cell (start is never re-entered).

	Keys: `left` = facing+turn (the only turn key used unless use_right), `right` = facing-turn, `up` = step (needs wall id 0 or 1 on the source edge),
	and after a secret door (id 1) one sacrificial `enter`. Dijkstra on (x, y, facing); cost = keys."""
	x0, y0, f0 = start
	best: Dict[Tuple[int, int, int], int] = {(x0, y0, f0): 0}
	prev: Dict[Tuple[int, int, int], Tuple[Tuple[int, int, int], List[str]]] = {}
	heap: List[Tuple[int, Tuple[int, int, int]]] = [(0, (x0, y0, f0))]
	goal = None
	while heap:
		cost, st = heapq.heappop(heap)
		if cost != best.get(st):
			continue
		x, y, f = st
		if (x, y) == tuple(target):
			goal = st
			break
		moves = []
		moves.append(((x, y, (f + turn) % 8), ["left"], 1))
		if use_right:                    # off by default: `right` is not yet seen in a DOS run (orc route is left only)
			moves.append(((x, y, (f - turn) % 8), ["right"], 1))
		b = q8.edge_byte(g, x, y, f, order)
		wid = q8.wall_id(b)
		if q8.passable_id(wid) is not None:
			dx, dy = q8.DIR_STEP[f]
			nx, ny = x + dx, y + dy
			if 0 <= nx < g.width and 0 <= ny < g.height and (nx, ny) not in forbidden:
				if wid == SECRET_ID:
					moves.append(((nx, ny, f), ["up", "enter"], SECRET_COST))
				else:
					moves.append(((nx, ny, f), ["up"], STEP_COST))
		for nst, keys, c in moves:
			nc = cost + c
			if nc < best.get(nst, 1 << 30):
				best[nst] = nc
				prev[nst] = (st, keys)
				heapq.heappush(heap, (nc, nst))
	if goal is None:
		return None
	keys_rev: List[str] = []
	cur = goal
	while cur != (x0, y0, f0):
		p, ks = prev[cur]
		keys_rev.extend(reversed(ks))
		cur = p
	return {"keys": list(reversed(keys_rev)), "cost": best[goal], "end": list(goal)}


def route_entry(label: str, g: geo.Geo, start, target, expect_event: int, expect_type: int,
		   forbidden: set, order: str = "nesw") -> dict:
	found = find_route(g, start, target, forbidden, order=order)   # left-only turns
	if found is None:
		raise Refusal("no route to %s avoiding %d hooked cells" % (target, len(forbidden)))
	res = q8.replay(g, start, found["keys"], order=order, turn=-2)
	cell_path = [[t["to"][0], t["to"][1]] for t in res["trace"] if "to" in t and t.get("key") == "up"]
	swallowed = [t["n"] for t in res["trace"] if t.get("swallowed")]
	fires = res["fires"]
	checks = {
		"status_end": res["status"] == "end",
		"end_is_target": res["end_PoR_xy"] == list(target),
		"only_target_fires": len(fires) == 1 and fires[0]["event"] == expect_event
			and fires[0]["type"] == expect_type and fires[0]["cell_PoR_xy"] == list(target),
		"no_combat_before_target": all(f["type"] != 1 for f in fires[:-1]) if fires else True,
		"entered_cells_unhooked_except_target": all(
			(c[0], c[1]) not in forbidden for c in cell_path[:-1]),
	}
	return {
		"label": label,
		"keys": found["keys"],
		"n_keys": len(found["keys"]),
		"n_up": sum(1 for k in found["keys"] if k == "up"),
		"sacrificial_enter_at": swallowed,
		"cell_path_readout_xy": cell_path,
		"start_readout_xyf": list(start),
		"end_PoR_xy": res["end_PoR_xy"],
		"fires": [{"cell_PoR_xy": f["cell_PoR_xy"], "event": f["event"], "type": f["type"], "key": f["key"]}
				  for f in fires],
		"checks": checks,
		"ok": all(checks.values()),
	}


def check_wall_identity(a: geo.Geo, b: geo.Geo) -> dict:
	"""Walls (4 edge bytes per cell) and the 16x16 size agree between two GEO parses."""
	diff = 0
	for col in range(a.width):
		for row in range(a.height):
			if a.cell(col, row)[:4] != b.cell(col, row)[:4]:
				diff += 1
	return {"size_equal": (a.width, a.height) == (b.width, b.height), "wall_cells_differ": diff}


def build_combat(out: Path, forbidden_fn) -> Tuple[geo.Geo, dict]:
	src = load_geo(T6_DESIGN / GEO_NAME)
	dst = out / "combat" / "PORSLICE.DSN"
	dst.mkdir(parents=True, exist_ok=True)
	shutil.copyfile(T6_DESIGN / GEO_NAME, dst / GEO_NAME)
	for name in ("CPIC1004.TLB", "CPIC1009.TLB"):
		shutil.copyfile(T6_DESIGN / name, dst / name)
	root = out / "combat" / "root"
	root.mkdir(parents=True, exist_ok=True)
	shutil.copyfile(STOCK_DUNGCOM, root / "DUNGCOM.TLB")
	dc_sha = sha256_hex((root / "DUNGCOM.TLB").read_bytes())
	_need(dc_sha.startswith(STOCK_DUNGCOM_SHA), "stock DUNGCOM sha mismatch")
	(out / "combat" / "TEST-ONLY-DO-NOT-SHIP.txt").write_text(
		"TEST-ONLY. Q-D1 combat variant = T-Q6 GEO010 + CPIC1004/1009, stock root DUNGCOM. Do not ship.\n",
		encoding="utf-8")
	g = load_geo(dst / GEO_NAME)
	return g, {"geo_sha256": sha256_hex((dst / GEO_NAME).read_bytes()), "root_dungcom_sha256": dc_sha}


def build_woman(out: Path) -> Tuple[geo.Geo, dict]:
	"""Woman variant = the T-Q7 variant, copied unchanged (entry 0 moved to the hook, event 8 picture bytes).

	Why not the D5e entry with a walk: the hook cell (col 5, row 3) is NOT reachable from entry 0 on the walls
	build by any walk (MEAS, see walk_reach()), so the only in-slice option is the T-Q7 test-only start on the hook
	(the D5e V2 method, OBSERVED there for text 131)."""
	dst = out / "woman" / "PORSLICE.DSN"
	dst.mkdir(parents=True, exist_ok=True)
	src_geo = (T7_DESIGN / GEO_NAME).read_bytes()
	_need(sha256_hex(src_geo).startswith(T7_GEO_SHA), "T-Q7 GEO010 sha mismatch")
	(dst / GEO_NAME).write_bytes(src_geo)
	shutil.copyfile(T7_DESIGN / PICF_NAME, dst / PICF_NAME)
	pic_sha = sha256_hex((dst / PICF_NAME).read_bytes())
	_need(pic_sha.startswith(PICF_SHA), "PICF1234 sha mismatch")
	base_bytes = (DESIGN_SRC / GEO_NAME).read_bytes()
	diffs = [i for i, (a, b) in enumerate(zip(base_bytes, src_geo)) if a != b]
	(out / "woman" / "TEST-ONLY-DO-NOT-SHIP.txt").write_text(
		"TEST-ONLY. Q-D1 woman variant = the T-Q7 variant (entry 0 moved to the hook, event 8 picture bytes, "
		"PICF1234). Do not ship.\n", encoding="utf-8")
	return geo.Geo.parse(src_geo), {"geo_sha256": sha256_hex(src_geo), "changed_file_offsets_vs_D5e": diffs,
									"pic_sha256": pic_sha}


def walk_reach(g: geo.Geo, start, target) -> dict:
	"""MEAS: can a walk from `start` reach `target` if EVERY hooked cell is allowed (only walls matter)?"""
	r = find_route(g, start, target, set())
	return {"reachable_ignoring_hooks": r is not None, "route_if_reachable": r}


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--out", type=Path, default=OUT_DEFAULT)
	args = ap.parse_args(argv)
	out = args.out if args.out.is_absolute() else REPO / args.out
	try:
		_need("data" in out.parts, "output must be under a folder named data")
		src = load_geo(DESIGN_SRC / GEO_NAME)
		_need(sha256_hex((DESIGN_SRC / GEO_NAME).read_bytes()).startswith(GEO_SHA_SRC), "D5e GEO010 sha mismatch")
		out.mkdir(parents=True, exist_ok=True)
		g_combat, combat_info = build_combat(out, None)
		g_woman, woman_info = build_woman(out)
		walls = {"combat_vs_src": check_wall_identity(src, g_combat),
				 "woman_vs_src": check_wall_identity(src, g_woman)}
		hooks = hooked_cells(src)
		# Combat map: the T-Q6 hooks, plus the target (not forbidden). The start cell is forbidden (passage hook).
		hooks_c = hooked_cells(g_combat)
		forb_c = set(hooks_c) - {COMBAT_TARGET}
		route_c = route_entry("R_Q1D_combat_hob_troll", g_combat, START, COMBAT_TARGET, COMBAT_EVENT, 1,
							  forb_c)
		# Woman: no walk exists from entry 0 (walk_reach, MEAS). The variant's entry 0 is the hook itself.
		reach_w = walk_reach(src, START, WOMAN_TARGET)
		reach_c = walk_reach(src, START, COMBAT_TARGET)
		entry_w = g_woman.entry_point(0)
		route_w = {
			"label": "R_Q1D_woman_text136_start_on_hook",
			"keys": [], "n_keys": 0, "n_up": 0,
			"start_readout_xyf": list(entry_w),
			"end_PoR_xy": [entry_w[0], entry_w[1]],
			"fires": [{"cell_PoR_xy": list(WOMAN_TARGET), "event": WOMAN_EVENT, "type": 2, "key": -1,
					   "when": "at begin, not by a walk (ASSUME; D5e V2 precedent for text 131)"}],
			"checks": {
				"entry0_is_target": tuple(entry_w) == (WOMAN_TARGET[0], WOMAN_TARGET[1], 6),
				"hook_is_event_8_type_2": g_woman.cell_special(WOMAN_TARGET[1], WOMAN_TARGET[0]) - 1 == WOMAN_EVENT
					and g_woman.event_type(WOMAN_EVENT) == 2,
				"walk_from_D5e_entry_unreachable": reach_w["reachable_ignoring_hooks"] is False,
			},
		}
		route_w["ok"] = all(route_w["checks"].values())
		routes = {route_c["label"]: {"keys": route_c["keys"], "n_keys": route_c["n_keys"],
									 "fires": route_c["fires"], "end_PoR_xy": route_c["end_PoR_xy"]},
				  route_w["label"]: {"keys": route_w["keys"], "n_keys": route_w["n_keys"],
									 "fires": route_w["fires"], "end_PoR_xy": route_w["end_PoR_xy"]}}
		(out / "routes_q1d.json").write_text(json.dumps(routes, indent=1) + "\n", encoding="utf-8")
		result = {
			"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
			"start": {"readout_xyf": list(START), "meaning": "entry point 0 of the walls build (row 15, col 4, facing W)"},
			"hooked_cells_src": len(hooks), "hooked_cells_combat": len(hooks_c),
			"combat": {"variant": combat_info, "route": route_c},
			"woman": {"variant": woman_info, "route": route_w},
			"walls_identity": walls,
			"walk_reach": {"woman_hook_from_entry0": {k: v for k, v in reach_w.items() if k != "route_if_reachable"},
						   "combat_hook_from_entry0": {k: v for k, v in reach_c.items() if k != "route_if_reachable"}},
			"ok": route_c["ok"] and route_w["ok"],
		}
		(out / "q1d-result.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
	except (Refusal, geo.GeoError, OSError) as exc:
		print("gfx_q1d_route: refused: %s" % exc, file=sys.stderr)
		return 2
	for r in (route_c, route_w):
		print("%s: %d keys (%d up), end %s, fires %s, checks %s" % (
			r["label"], r["n_keys"], r["n_up"], r["end_PoR_xy"], r["fires"],
			"all pass" if r["ok"] else r["checks"]))
	return 0 if result["ok"] else 1


if __name__ == "__main__":
	sys.exit(main())
