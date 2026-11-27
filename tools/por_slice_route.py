#!/usr/bin/env python3
"""Pool of Radiance M4 slice: one scripted route through the assembled design (T12.15).

Status: SCRIPTED ROUTE, structural only. playable: false. Not run: nothing here starts DOSBox-X,
OpenUA, the 68k engine or any emulator. The key lists are for the orchestrator to run later, in
the two harnesses (tools/por_frua_dos.py keys, tools/por_dosbox_run.py / por_event_probe.py), and
this tool does not know whether either harness reproduces them.

What it does
  1. Reads the assembled design (read only): GEO010.DAT (area 10, the PoR start area) and
     GEO011.DAT (area 11, the slums side of the gateway) with tools/geo.py. The start, hooks,
     events and strings are read from those bytes.
  2. Reads the observed-events sidecar (tools/por_observed_events.py output, read only) for the
     observed text of each message event: value, text id, walked cells, runs, and the
     screen-class flags (after-screens that show the encounter bar or combat).
  3. Searches each walk with Dijkstra over (cell, facing) states. Keys: `left` turns 90 degrees
     anticlockwise (W -> S -> E -> N -> W), `up` steps forward. Those are the PoR keys observed in
     docs/por-transition-live.md, and the same mapping is the OpenUA engine's arrow-key table
     (src/engine/boot.c, the scancode switch: Up = forward, Left = turn left). The DOS FRUA key
     semantics are NOT read here.
     Walls: the design's own wall bytes. A wall byte is passable under the unconditional rule of
     tools/por_map.py (`_passable_unconditionally`: slot 0, or door 1). Class 15 (door 2 or door 3,
     the Blocked-menu edge in por_map) is blocked. A step needs both sides of the edge passable,
     so an asymmetric edge is blocked.
     A transit through a passage or combat cell is forbidden, so a walk cannot end a run by
     accident. Each message cell costs a little extra, so a walk avoids firing messages where it can.
  4. Route A (the main route): start -> two value-128 message cells -> the east gateway into
     area 11 -> the return -> a third value-128 message cell -> the orc fight cell (PoR (11,0)),
     which is last because a fight ends the run. Route B: the kobold fight cell (PoR (7,0)). It is
     NOT reachable under the rule; route B allows class-15 edges at a large cost and records each
     one it crosses.
  5. Replays every key list on the same model and checks that it reaches the recorded states and
     events. Writes route.json, route.md and one key file per segment.

Labels: every design effect is `design` (read from the bytes, the engine not run). Every original
effect is `observed` (cited to a run or doc, or limited to the sidecar's per-value counts) or
`not observed`. Quotes are only the short texts already in committed docs, and only where the
sidecar's text starts with them; otherwise the output gives text ids and lengths.

Inputs
  --design DIR     the assembled design folder (holds GEO010.DAT, GEO011.DAT). Read only.
  --evidence JSON  observed-events sidecar, schema openua.por-observed-events. Default:
                   data/work/por-observed-events/area2-b20-start-screens-pics/observed-events.json
  --out DIR        new or empty folder, inside a folder named `data`, not inside the design.
                   Written: route.json, route.md, keys/*.txt.

Coordinates: PoR (x, y) is FRUA (col = y, row = x), as the other PoR tools place cells. The
PoR side uses facings N0 E2 S4 W6 (the engine's codes). N is y-1, E is x+1, S is y+1, W is x-1
(docs/por-transition-candidates.md, route search: (0,4) N goes to (0,3)).

Exit codes: 0 pass; 1 a check failed (the outputs are still written); 2 refused (nothing written).
"""
import argparse
import hashlib
import heapq
import json
import sys
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

from geo import Geo, GeoError, MAX_EVENTS  # noqa: E402
import por_encounter_events as pe  # noqa: E402
import por_map as pm  # noqa: E402
import por_slice_build as psb  # noqa: E402

SCHEMA = "openua.por-slice-route"
SCHEMA_VERSION = 0
TOOL = "tools/por_slice_route.py"
STATUS = "SCRIPTED ROUTE (structural; playable: false; not run)"
# The PoR start (x, y, facing) = (15, 4, W). The same value is tools/por_slice_build.START; that module
# is not imported, because it was mid-edit by another agent when this tool was written (its import
# failed on START_AREA). The start-entry check reads entry 0 from the design bytes and must agree.
START = (15, 4, 6)
PASS = "pass"
FAIL = "fail"
ROUTE_JSON = "route.json"
ROUTE_MD = "route.md"
KEYS_DIR = "keys"
DEFAULT_EVIDENCE = (REPO / "data" / "work" / "por-observed-events"
					/ "area2-b20-start-screens-pics" / "observed-events.json")
EVIDENCE_SCHEMA = "openua.por-observed-events"
DESIGN_FILES = {10: "GEO010.DAT", 11: "GEO011.DAT"}
GAME_FILE = "GAME001.DAT"

# FRUA cell (col, row) steps per facing (N0 E2 S4 W6); the wall byte index is facing // 2
# (geo.py `Geo.wall`: direction 0..3 = edge/2; the edge order is N, E, S, W as in por_map.EDGES).
STEP = {0: (-1, 0), 2: (0, 1), 4: (1, 0), 6: (0, -1)}
FACE_NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
MESSAGE_TYPES = (2, 14)
COMBAT_TYPES = (1, 33)
PASSAGE_TYPES = (5, 11, 34)

KEY_LEFT = "left"
KEY_FWD = "up"
KEY_OK = "enter"
SETUP_POR = ["l", "a"]          # the retail save A load used by docs/por-transition-live.md
MSG_COST = 4                    # a route prefers cells with no message firing
BLOCKED_COST = 60               # class-15 edges: only route B may cross them, and at a cost

# Short quotes already in committed docs (the only text this tool writes out). Each is used only
# when the design's text starts with it.
COMMITTED_QUOTES = {
	128: "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN",     # docs/por-transition-live.md
	129: "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.",              # docs/por-conversion-plan.md (T2.14)
	135: "YOU ARE WELCOMED BY PRIESTESS JOY OF SUNE",               # docs/por-transition-live.md
}
GATEWAY_QUOTE = "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS"    # docs/por-transition-live.md

# Value 128 may be the area-entry text, not a per-cell event (docs/por-conversion-plan.md T3.16 and
# T3.17, a live run on GEO1/18: the first step after a fresh entry showed the entry text, and later
# 128 cells showed none). The per-cell reload runs cannot separate the two readings, because every
# reload is a fresh entry. The route's continuous run from the save can.
H_ENTRY_VALUE = 128
# T12.21: the slice writes no per-cell hook for these values (por_slice_build.SLICE_AREA_ENTRY_VALUES).
# Their cells are walked and expect nothing; their text reaches the player as the west return's
# arrival text, observed on re-entry only (the area-entry reading is a hypothesis).
ENTRY_VALUES = frozenset(psb.SLICE_AREA_ENTRY_VALUES)
# The first value-129 cell that the continuous walk entered, and where its fight opened (observed).
OBSERVED_ORC_WALK_POR = (13, 1)
H_ENTRY_NOTE = ("two readings not separated by the reload runs: per-cell (the text belongs to this cell) "
				"and H-entry (value 128 is the area-entry text, plan T3.16/T3.17). This route's continuous "
				"run from the save tests them: per-cell expects this text here, H-entry expects none")

EVIDENCE_EAST = ("observed: PoR (15,4) facing E, step east -> GEO3/0 (0,4) facing E; the gateway "
				 "text shown (docs/por-transition-live.md, run1 03-after)")
EVIDENCE_WEST = ("observed: GEO3/0 (0,4) facing W, step west -> GEO2/20 (15,4) facing W; the "
				 "slums text shown (docs/por-transition-live.md, run1 07-after)")
EVIDENCE_ORC = ("observed: value 129 text on entering (13,1), then the combat screen after the dismiss "
				"key (docs/por-route-live.md, run1 s082/s083); the same text was seen at (11,0) in "
				"docs/por-conversion-plan.md T2.28, run ev-t228p")
EVIDENCE_KOBOLD = ("observed: 12 monster sprites on the combat screen after the step onto (7,0) "
				   "(docs/por-encounter-events.md, run ev-full2)")
EVIDENCE_NONE = "not observed (no event in the design on this cell)"
EVIDENCE_DISMISS = ("PoR dismiss key `enter`: observed on the value-129 text (T2.28, run ev-t228p) "
					"and on the 'PRESS <ENTER>/<RETURN>' screens (T9.7); not checked for value 128")
EVIDENCE_RETURN_PATH = ("observed: GEO3/0 landing (0,4) facing E, keys left, left, up -> GEO2/20 "
						"(15,4) facing W (docs/por-transition-live.md, run1)")

NOT_CONVERTED = [
	("monsters", "combat events: orc at the six value-129 cells (PoR (13,1) observed; the other five "
	 "a hypothesis) and kobold at PoR (7,0)",
	 "group counts are observed lower bounds (ORC 4, KOBOLD 12); stats, pictures, positions, "
	 "treasure and the monster-party composition are not converted"),
	("monsters", "random encounters on plane-2 value 0 cells (goblins, kobolds)",
	 "not converted; trigger, odds and monster lists not established (docs/por-route-live.md)"),
	("text", "value 128 per-cell messages (16 cells)",
	 "not hooked in the slice: observed on re-entry only; the area-entry reading is a hypothesis, and "
	 "a one-time or flag-gated per-cell message is not excluded"),
	("menus", "temple YES/NO (value 135, PoR (1,3))",
	 "the design holds a plain message; the YES/NO question and its answer paths are not converted"),
	("menus", "press-return bars", "the design pauses after each line (confirm mask 0x1f); the "
	 "FRUA key for that pause is not established"),
	("text", "arrival texts (gateway on the area 11 landing; slums on the PoR (15,4) return)",
	 "written as passage arrival text (gateway id 18 in the area 10 table; slums id 5 in the area 11 "
	 "table, from the slice build); whether the engine shows either is not run"),
	("scripts", "ECL logic (triggers, branches, variables, monsters' turns)",
	 "only observed message texts are converted; the translated fraction is 9.3 % of walked "
	 "instructions (docs/por-opcode-coverage.md)"),
	("pictures", "event pictures", "the observed picture hints in the sidecar are not bound"),
	("art", "wall art", "automatic manifest suggestions, not visually verified (docs/por-slice-build.md)"),
	("transitions", "other edges and areas", "only the east and west gateway of area 10/11 exist; "
	 "the N and S edges and the other passages are absent"),
	("encounters", "kobold fight on route A", "not reachable under the walk rule (route B only)"),
	("state", "clock, experience, treasure, quest flags, party", "not converted"),
	("sound", "message and combat sound bytes", "not converted (written as 0)"),
	("repeat", "once-only and repeat behaviour", "every converted event fires on every entry; the "
	 "PoR behaviour is not established"),
]

DIFFERENCES = [
	("D1", "passage fires one step early",
	 "design: the passage fires on entering its cell (the start cell (15,4)) facing E, from (14,4). "
	 "PoR: the party stands on (15,4) and the step off the map is the transfer. Source: "
	 "docs/por-transition-events.md H1 (not verified)."),
	("D2", "gateway and return need one extra `up`",
	 "design gateway: `up` from (14,4). PoR gateway: `up` from (15,4) to the map edge, so the PoR "
	 "key list is the design list plus one `up`. Return: the design landing is the passage cell "
	 "itself, so the design needs `up` off the landing first (up, left, left, up); PoR needs left, "
	 "left, up (observed)."),
	("D3", "facing gate on the passages",
	 "design: a passage fires only when entering facing its step direction (condition 8, mask). "
	 "PoR: only E and W on row 4 were walked; other facings are not observed."),
	("D4", "start cell is a passage cell in the design",
	 "design: the start (15,4) holds the east passage, so fresh placement runs its event (gated "
	 "off by facing W). PoR: (15,4) is an ordinary cell. Source: docs/por-transition-events.md E4, H5."),
	("D5", "arrival text",
	 "design: the gateway and slums arrival texts are written (passage arrival ids). PoR: both texts "
	 "are observed on the landing; the design's display is not run."),
	("D6", "value 128 and value 129 cells can start an encounter in PoR",
	 "sidecar screen-class flags: value 128 has 2 after-screens showing the encounter command bar; "
	 "value 129 has 16 after-screens in combat. Which cells is not established. A PoR walk can end "
	 "early at a 128 or 129 cell; the design does not."),
	("D7", "message sharing and dismissal",
	 "design: one message event per value, hooked on every cell of the value (shared mode). PoR: "
	 "per-cell text. Whether the engine accepts many hooks on one event is not established "
	 "(docs/por-observed-events.md, Doubt 3). The design's dismiss key is not established."),
	("D8", "class-15 (blocked) edges",
	 "design: not passable in route A. PoR: a locked door gives the Bash/pick menu (one report, "
	 "tools/por_map.py, RULE_EVIDENCE 'locked'); FRUA behaviour is not established. Route B crosses "
	 "them. The kobold pocket (PoR (7,0)) was entered in PoR by a per-cell probe, so this reading is "
	 "not reconciled with that observation (see the doc)."),
	("D9", "once-only and repeat",
	 "design: every event fires on every entry (no once-only bit). PoR: not established "
	 "(docs/por-encounter-events.md, Once-only)."),
	("D10", "movement keys",
	 "PoR: left = turn left, up = forward (observed, docs/por-transition-live.md). Engine source: "
	 "src/engine/boot.c scancode switch (Up forward, Left turn left). DOS FRUA: not read; the "
	 "same key names are assumed, not shown."),
	("D11", "map edge",
	 "design: every cell is inside the grid, so a walk never steps off it. PoR: stepping off the "
	 "map is the gateway. The two passage cells stand in for the two edges."),
	("D12", "wall rule",
	 "the walk uses the unconditional rule of por_map (slot 0 or door 1 passable). PoR's rule for "
	 "other wall classes and for the edge cells is not observed."),
]

SETUP_NOTE = ("PoR: load retail save A (`l`, `a`, docs/por-transition-live.md). FRUA: how the game "
			  "selects PORSLICE.DSN and starts a fresh game is not established (docs/por-frua-dos.md, "
			  "unknown 2); no setup keys are given for FRUA.")


class Refusal(Exception):
	"""A named refusal (nothing is written)."""


def _rel(path) -> str:
	try:
		return Path(path).resolve().relative_to(REPO).as_posix()
	except ValueError:
		return "(outside the repository)"


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def pox(c: int, r: int) -> list:
	"""PoR (x, y) of a FRUA cell (col, row): x = row, y = col."""
	return [r, c]


def face(f: int) -> str:
	return FACE_NAME[f]


# --------------------------------------------------------------------------
# Walls (the design's own bytes)
# --------------------------------------------------------------------------

DOOR_OF_CLASS = {"open": 0, "door1": 1, "solid": 0, "blocked": 2}


def wall_class(b: int) -> str:
	"""The class in the high nibble of a wall byte (the layout `por_map.map_edge` writes)."""
	if b == 0:
		return "open"
	return {1: "door1", 14: "solid", 15: "blocked"}.get(b >> 4, "unknown")


def wall_passable(b: int) -> bool:
	"""por_map's unconditional rule, applied to the design's byte: slot 0 or door 1."""
	cls = wall_class(b)
	if cls == "unknown":
		return False
	slot = 0 if cls == "open" else (b & 15)
	return bool(pm._passable_unconditionally(slot, DOOR_OF_CLASS[cls]))


class Area:
	"""One area's bytes as the movement model sees them (read only)."""

	def __init__(self, number: int, geo: Geo):
		self.number = number
		self.geo = geo
		self.w = geo.width
		self.h = geo.height
		self.strings = geo.strg_read()

	def in_grid(self, c: int, r: int) -> bool:
		return 0 <= c < self.w and 0 <= r < self.h

	def hook(self, c: int, r: int) -> Optional[int]:
		"""The event index of the cell's hook (byte 4 = event index + 1), or None."""
		h = self.geo.cell_special(c, r)
		return h - 1 if h else None

	def etype(self, idx: int) -> int:
		return self.geo.event(idx)[0]

	def edge(self, c: int, r: int, f: int) -> Optional[dict]:
		"""The step from (c, r) facing f. None off the grid. Both sides of the edge are read."""
		dc, dr = STEP[f]
		c2, r2 = c + dc, r + dr
		if not self.in_grid(c2, r2):
			return None
		e = f // 2
		a = self.geo.cell(c, r)[e]
		b = self.geo.cell(c2, r2)[(e + 2) % 4]
		ka, kb = wall_class(a), wall_class(b)
		pa, pb = wall_passable(a), wall_passable(b)
		known = "unknown" not in (ka, kb)
		return {"to": (c2, r2),
				"strict": pa and pb,
				"relaxed": known and (pa or ka == "blocked") and (pb or kb == "blocked"),
				"asym": known and pa != pb}


def is_message(area: Area, idx: int) -> bool:
	return area.etype(idx) in MESSAGE_TYPES


def forbidden_transit(area: Area, idx: Optional[int]) -> bool:
	"""A passage or combat cell can end a run, so a walk may only end on one (as its goal)."""
	return idx is not None and not is_message(area, idx)


# --------------------------------------------------------------------------
# Search: Dijkstra over (cell, facing); `left` = turn, `up` = step
# --------------------------------------------------------------------------

def search(area: Area, start: tuple, goal, *, allow_blocked: bool = False) -> Optional[list]:
	"""The cheapest key list from `start` (c, r, f) to the first `up` whose destination satisfies
	goal(area, c, r, f, event). Ties are broken by the key text, so the result is deterministic."""
	inf = float("inf")
	heap = [(0, "", False, start, ())]
	best = {start: 0}
	while heap:
		cost, kt, hit, st, steps = heapq.heappop(heap)
		if hit:
			return list(steps)
		if best.get(st, inf) < cost:
			continue
		c, r, f = st
		ns = (c, r, (f - 2) % 8)
		if cost + 1 < best.get(ns, inf):
			best[ns] = cost + 1
			step = {"key": KEY_LEFT, "from": st, "to": ns, "fires": None, "blocked": False}
			heapq.heappush(heap, (cost + 1, kt + "L", False, ns, steps + (step,)))
		e = area.edge(c, r, f)
		if e is None or not (e["strict"] or (allow_blocked and e["relaxed"])):
			continue
		c2, r2 = e["to"]
		ev = area.hook(c2, r2)
		blocked = not e["strict"]
		step = {"key": KEY_FWD, "from": st, "to": (c2, r2, f), "fires": ev, "blocked": blocked}
		if goal(area, c2, r2, f, ev):
			heapq.heappush(heap, (cost + 1 + (BLOCKED_COST if blocked else 0), kt + "U", True,
								  (c2, r2, f), steps + (step,)))
			continue
		if forbidden_transit(area, ev):
			continue
		extra = (MSG_COST if ev is not None else 0) + (BLOCKED_COST if blocked else 0)
		ns = (c2, r2, f)
		nc = cost + 1 + extra
		if nc < best.get(ns, inf):
			best[ns] = nc
			heapq.heappush(heap, (nc, kt + "U", False, ns, steps + (step,)))
	return None


def reachable(area: Area, start: tuple, allow_blocked: bool = False) -> set:
	"""Cells reachable from `start` under the walk rule (any facing), with no transit rules."""
	seen = {(start[0], start[1])}
	stack = [(start[0], start[1], f) for f in (0, 2, 4, 6)]
	while stack:
		c, r, f = stack.pop()
		e = area.edge(c, r, f)
		if e is None or not (e["strict"] or (allow_blocked and e["relaxed"])):
			continue
		c2, r2 = e["to"]
		if (c2, r2) not in seen:
			seen.add((c2, r2))
			stack.extend((c2, r2, g) for g in (0, 2, 4, 6))
	return seen


def replay(area: Area, start: tuple, keys: list, allow_blocked: bool) -> list:
	"""Apply the key tokens to the model. Returns [(state, fires, blocked)] for each movement key
	(`enter` is a dismiss and does not move). Raises Refusal if an `up` is not passable."""
	st = start
	out = []
	for k in keys:
		if k == KEY_LEFT:
			st = (st[0], st[1], (st[2] - 2) % 8)
		elif k == KEY_FWD:
			e = area.edge(st[0], st[1], st[2])
			if e is None or not (e["strict"] or (allow_blocked and e["relaxed"])):
				raise Refusal("replay: `up` from %s is not passable" % (st,))
			c2, r2 = e["to"]
			st = (c2, r2, st[2])
			out.append((st, area.hook(c2, r2), not e["strict"]))
	return out


# --------------------------------------------------------------------------
# Design and evidence
# --------------------------------------------------------------------------

def load_design(folder: Path) -> dict:
	if not folder.is_dir():
		raise Refusal("--design is not a folder: %s" % folder)
	areas = {}
	files = {}
	for n, name in DESIGN_FILES.items():
		p = folder / name
		if not p.is_file():
			raise Refusal("design folder lacks %s" % name)
		raw = p.read_bytes()
		try:
			areas[n] = Area(n, Geo.parse(raw))
		except GeoError as exc:
			raise Refusal("%s does not parse: %s" % (name, exc))
		files[name] = raw
	game = folder / GAME_FILE
	if game.is_file():
		files[GAME_FILE] = game.read_bytes()
	return {"areas": areas, "files": files, "folder": folder.name}


def load_evidence(path: Path) -> dict:
	if not path.is_file():
		raise Refusal("evidence sidecar not found: %s (pass --evidence)" % path)
	raw = path.read_bytes()
	try:
		doc = json.loads(raw.decode("utf-8"))
	except (UnicodeDecodeError, json.JSONDecodeError) as exc:
		raise Refusal("evidence is not JSON: %s" % exc)
	if doc.get("schema") != EVIDENCE_SCHEMA:
		raise Refusal("evidence schema is %r, not %s" % (doc.get("schema"), EVIDENCE_SCHEMA))
	obs = {}
	for e in doc.get("events", []):
		obs[int(e["index"])] = e
	if not obs:
		raise Refusal("evidence has no events")
	return {"doc": doc, "obs": obs, "sha256": _sha(raw), "path": _rel(path)}


def passages_of(area: Area) -> list:
	out = []
	for c in range(area.w):
		for r in range(area.h):
			idx = area.hook(c, r)
			if idx is None or area.etype(idx) not in PASSAGE_TYPES:
				continue
			info = area.geo.passage(idx)
			ev = area.geo.event(idx)
			mask = ev[2]
			if (ev[1] >> 3) != 8:
				raise Refusal("passage %d in area %d is not facing-gated; the route needs the gate"
							  % (idx, area.number))
			bits = [i for i in range(4) if mask & (1 << i)]
			if len(bits) != 1:
				raise Refusal("passage %d gate mask %#x is not one facing" % (idx, mask))
			out.append({"area": area.number, "cell": (c, r), "event": idx,
						"dest": info["dest_area"], "landing": (info["y"], info["x"], info["facing"]),
						"entry_facing": bits[0] * 2, "mask": mask})
	return out


def fires_on_arrival(passage: dict, arrival_facing: int) -> bool:
	return bool(passage["mask"] & (1 << (arrival_facing // 2)))


def encounter_cells(area10: Area) -> dict:
	"""manifest id -> {'cell': anchor FRUA cell, 'cells': every FRUA cell, 'event', 'monsters', 'por'},
	from the slice manifest (pe.SLICE_MANIFEST, T12.21). Every cell must hook the same combat event."""
	out = {}
	for enc in pe.SLICE_MANIFEST["encounters"]:
		cells = []
		for x, y in pe.encounter_cells(enc):
			c, r = y, x
			idx = area10.hook(c, r)
			if idx is None or area10.etype(idx) not in COMBAT_TYPES:
				raise Refusal("encounter %s: the design has no combat event on PoR (%d,%d)"
							  % (enc["id"], x, y))
			cells.append((c, r, idx))
		events = {idx for _, _, idx in cells}
		if len(events) != 1:
			raise Refusal("encounter %s: its cells hook %d combat events, not one" % (enc["id"], len(events)))
		out[enc["id"]] = {"cell": (cells[0][0], cells[0][1]), "cells": [(c, r) for c, r, _ in cells],
						  "event": cells[0][2], "monsters": enc.get("monsters", []),
						  "por": [enc["por_cell"][0], enc["por_cell"][1]]}
	return out


def design_text(area: Area, idx: int) -> Optional[str]:
	"""The text of a message event of the design (its first line), or None for another event."""
	if area.etype(idx) not in MESSAGE_TYPES:
		return None
	lines = area.geo.message(idx)["lines"]
	if not lines:
		return ""
	return area.strings[lines[0] - 1] if 1 <= lines[0] <= len(area.strings) else ""


def arrival_of(area: Area, idx: int) -> Optional[dict]:
	"""A passage's arrival text: ev[10..11] (little-endian id) read from the area's own string
	table, as the slice writes it (T12.21). None when the passage has no arrival text."""
	ev = area.geo.event(idx)
	tid = ev[10] | (ev[11] << 8)
	if not tid:
		return None
	text = area.strings[tid - 1] if 1 <= tid <= len(area.strings) else ""
	return {"text_id": tid, "text": text, "string_area": area.number}


def map_sidecar(area10: Area, obs: dict) -> tuple:
	"""The sidecar's events, keyed by the design's event slots (T12.21). The design holds fewer
	message events than the sidecar: the area-entry value (value 128) has no event, so the
	sidecar's events are matched to the design's by their text, not by index. Returns
	({design slot: sidecar entry}, [(sidecar index, status)]). A status is 'ok', 'area-entry',
	'unmatched', 'ambiguous' or 'length'."""
	by_text = {}
	for idx in range(MAX_EVENTS):
		t = design_text(area10, idx)
		if t:
			by_text.setdefault(t, []).append(idx)
	mapped, rows = {}, []
	for sidx in sorted(obs):
		e = obs[sidx]
		if int(e["value"]) in ENTRY_VALUES:
			rows.append((sidx, "area-entry"))
			continue
		cands = by_text.get(e["string"], [])
		if not cands:
			rows.append((sidx, "unmatched"))
		elif len(cands) > 1:
			rows.append((sidx, "ambiguous"))
		elif len(e["string"]) != int(e["chars"]):
			rows.append((sidx, "length"))
		else:
			mapped[cands[0]] = e
			rows.append((sidx, "ok"))
	return mapped, rows


def entry_cells_of(obs: dict) -> list:
	"""The FRUA cells of the area-entry values in the sidecar (its PoR cells, (x, y) -> (y, x))."""
	out = []
	for sidx in sorted(obs):
		e = obs[sidx]
		if int(e["value"]) in ENTRY_VALUES:
			out.extend((int(y), int(x)) for x, y in e["por_cells"])
	return out


def goal_combat(cells: set):
	def g(area, c, r, f, ev):
		return (c, r) in cells and ev is not None and area.etype(ev) in COMBAT_TYPES
	return g


def message_slot(obs: dict, value: int) -> int:
	slots = [i for i, e in obs.items() if e.get("value") == value]
	if len(slots) != 1:
		raise Refusal("evidence: value %d must be exactly one message event" % value)
	return slots[0]


def message_cells(area10: Area, slot: int) -> set:
	cells = set()
	for c in range(area10.w):
		for r in range(area10.h):
			if area10.hook(c, r) == slot:
				cells.add((c, r))
	return cells


# --------------------------------------------------------------------------
# Segments: goals, annotation, key lists
# --------------------------------------------------------------------------

def goal_cells(cells: set, facing=None):
	def g(area, c, r, f, ev):
		return (c, r) in cells and (facing is None or f == facing)
	return g


def goal_passage(cell: tuple, facing: int):
	def g(area, c, r, f, ev):
		return (c, r) == cell and f == facing and ev is not None and area.etype(ev) in PASSAGE_TYPES
	return g


def goal_event(cell: tuple):
	def g(area, c, r, f, ev):
		return (c, r) == cell and ev is not None
	return g


def message_effect(area: Area, idx: int, obs: dict) -> dict:
	e = obs.get(idx, {})
	lines = area.geo.message(idx)["lines"]
	value = e.get("value")
	return {"kind": "message", "event": idx, "value": value,
			"text_id": lines[0] if lines else None, "lines": len(lines),
			"text_len": [len(area.strings[t - 1]) for t in lines if 1 <= t <= len(area.strings)]}


def message_evidence(area: Area, idx: int, obs: dict) -> str:
	e = obs.get(idx)
	if e is None:
		return "not observed (no sidecar entry for this message event)"
	v = e["value"]
	cells = int(e["cells_hooked"])
	ok = int(e["ok_walks"])
	runs = ",".join(e.get("source_runs", []))
	if cells and ok >= cells:
		parts = ["observed: value %d text on entering this cell (per-cell probe: all %d cells of the "
				 "value probed; sidecar runs %s; a poked approach pose and one step, not a map walk)"
				 % (v, cells, runs)]
	else:
		parts = ["observed (value level): value %d text seen on %d of %d cells; this cell is not "
				 "confirmed (sidecar runs %s)" % (v, ok, cells, runs)]
	if v == H_ENTRY_VALUE:
		parts.append("H-entry test: " + H_ENTRY_NOTE)
	sc = e.get("screen_class")
	if sc and sc.get("menu_or_encounter_observed"):
		parts.append("CAUTION: value %d after-screens show the encounter command bar "
					 "(screen-class flag; which cell is not established)" % v)
	if sc and sc.get("starts_combat_observed"):
		parts.append("CAUTION: value %d after-screens include combat (screen-class flag; which "
					 "cell is not established)" % v)
	return "; ".join(parts)


def message_quote(area: Area, idx: int, obs: dict) -> Optional[str]:
	e = obs.get(idx)
	if e is None:
		return None
	quote = COMMITTED_QUOTES.get(e["value"])
	if quote is None:
		return None
	lines = area.geo.message(idx)["lines"]
	text = area.strings[lines[0] - 1] if lines and 1 <= lines[0] <= len(area.strings) else ""
	return quote if text.startswith(quote) else None


def annotate(area: Area, area_no: int, sid: str, steps: list, goal_kind: str, goal_name: str,
			 obs: dict, enc: dict, route_id: str, start_n: int, gate_cell: Optional[tuple]) -> tuple:
	"""Turn search steps into route records. Returns (records, next_n)."""
	recs = []
	n = start_n
	last = len(steps) - 1
	for i, s in enumerate(steps):
		n += 1
		c2, r2, f2 = s["to"]
		rec = {"n": n, "route": route_id, "segment": sid, "area": area_no, "key": s["key"],
			   "cell_por": pox(c2, r2), "cell_frua": [c2, r2], "facing": face(f2), "to_frua": [c2, r2, f2],
			   "blocked_edge": bool(s["blocked"]), "fires": None, "intended": False, "flags": [],
			   "design": "no event (plain cell)", "por": EVIDENCE_NONE}
		if s["key"] == KEY_LEFT:
			rec["cell_por"] = pox(s["from"][0], s["from"][1])
			rec["cell_frua"] = [s["from"][0], s["from"][1]]
			rec["design"] = "turn left (no move)"
			rec["por"] = "turn left: observed (docs/por-transition-live.md)"
			recs.append(rec)
			continue
		if s["blocked"]:
			rec["flags"].append("blocked-edge")
		ev = s["fires"]
		is_goal = i == last and goal_kind != "none"
		if ev is not None:
			t = area.etype(ev)
			if t in MESSAGE_TYPES:
				mi = message_effect(area, ev, obs)
				rec["fires"] = mi
				rec["design"] = ("message event %d, value %s, text id %s (%d line%s, length %s)"
								 % (ev, mi["value"], mi["text_id"], mi["lines"],
									"" if mi["lines"] == 1 else "s", ",".join(map(str, mi["text_len"]))))
				q = message_quote(area, ev, obs)
				if q:
					rec["quote"] = q
				rec["por"] = message_evidence(area, ev, obs)
				if mi["value"] == H_ENTRY_VALUE:
					rec["flags"].append("h-entry-test")
				rec["intended"] = is_goal
				if not is_goal:
					rec["flags"].append("unintended-fire")
				sc = obs.get(ev, {}).get("screen_class") or {}
				if sc.get("menu_or_encounter_observed") or sc.get("starts_combat_observed"):
					rec["flags"].append("may-start-combat-in-PoR")
			elif t in COMBAT_TYPES:
				key = next((k for k, v in enc.items() if v["event"] == ev), None)
				cinfo = {"kind": "combat", "event": ev, "encounter": key,
						 "monsters": enc[key]["monsters"] if key else [], "text_id": area.geo.combat(ev)["text_id"]}
				cinfo["groups"] = [list(g) for g in area.geo.combat(ev)["groups"]]
				rec["fires"] = cinfo
				rec["design"] = "combat event %d (encounter %s), intro text id %d" % (
					ev, key, cinfo["text_id"])
				rec["por"] = EVIDENCE_ORC if key and "orc" in key else (EVIDENCE_KOBOLD if key else EVIDENCE_NONE)
				rec["intended"] = is_goal
				if not is_goal:
					rec["flags"].append("unintended-fire")
				if is_goal:
					rec["flags"].append("combat-ends-run")
			elif t in PASSAGE_TYPES:
				p = area.geo.passage(ev)
				arr = arrival_of(area, ev)
				rec["fires"] = {"kind": "passage", "event": ev, "dest_area": p["dest_area"],
								"landing_por": [p["x"], p["y"]], "landing_facing": face(p["facing"]),
								"arrival": arr}
				rec["design"] = ("passage event %d: transfer to area %d, landing PoR (%d,%d) facing %s%s"
								 % (ev, p["dest_area"], p["x"], p["y"], face(p["facing"]),
									"" if arr is None else "; arrival text id %d (%s)"
									% (arr["text_id"], arr["text"][:40])))
				rec["por"] = EVIDENCE_EAST if area_no == 10 else EVIDENCE_WEST
				rec["intended"] = is_goal
				if not is_goal:
					rec["flags"].append("unintended-fire")
				if gate_cell is not None and (c2, r2) == gate_cell:
					rec["flags"].append("passage-one-step-early (D1)")
		recs.append(rec)
	return recs, n


def dismiss_records(recs: list, obs: dict, area: Area, n: int) -> tuple:
	"""One `enter` after each message firing (the design pauses after every line)."""
	out = []
	for rec in recs:
		out.append(rec)
		fires = rec.get("fires")
		if fires and fires.get("kind") == "message":
			for _ in range(fires["lines"]):
				n += 1
				out.append({"n": n, "route": rec["route"], "segment": rec["segment"], "area": rec["area"],
							"key": KEY_OK, "cell_por": rec["cell_por"], "cell_frua": rec["cell_frua"],
							"facing": rec["facing"], "blocked_edge": False, "fires": None,
							"intended": False, "flags": ["dismiss"],
							"design": "dismiss the message pause (design: confirm mask 0x1f)",
							"por": EVIDENCE_DISMISS})
	return out, n


def build_routes(area10: Area, area11: Area, obs: dict, enc: dict, entry_cells: list) -> dict:
	"""Route A (main) and route B (kobold). Returns {'A': {...}, 'B': {...}, 'facts': {...}}.
	T12.21: value 128 has no per-cell hook, so route A walks through its cells and expects nothing
	there. Route A is: the east gateway, the west return (its arrival text is the slums text), then
	the first value-129 cell, where the fight is the route's last record."""
	start = (START[1], START[0], START[2])   # (col = y, row = x, facing) = (4, 15, 6)
	gate10 = next(p for p in passages_of(area10) if p["dest"] == area11.number)
	gate11 = next(p for p in passages_of(area11) if p["dest"] == area10.number)
	orc_cells = set(enc["orc-129"]["cells"])
	kob_cell = enc["kobold-134-7-0"]["cell"]
	facts = {"start_frua": list(start), "start_por": [START[0], START[1], face(START[2])],
			 "gate_area10": {"cell_por": pox(*gate10["cell"]), "entry_facing": face(gate10["entry_facing"]),
						  "dest": gate10["dest"], "landing_por": [gate10["landing"][1], gate10["landing"][0]]},
			 "gate_area11": {"cell_por": pox(*gate11["cell"]), "entry_facing": face(gate11["entry_facing"]),
							 "dest": gate11["dest"], "landing_por": [gate11["landing"][1], gate11["landing"][0]]},
			 "value128_cells": sorted(pox(*c) for c in entry_cells),
			 "value129_cells": sorted(pox(*c) for c in orc_cells),
			 "orc_cell_por": pox(*enc["orc-129"]["cell"]), "kobold_cell_por": pox(*kob_cell)}
	reach_strict = reachable(area10, start)
	facts["reachable_strict_cells"] = len(reach_strict)
	facts["reachable_strict_kobold"] = kob_cell in reach_strict
	facts["reachable_strict_orc"] = any(c in reach_strict for c in orc_cells)
	facts["hooked_unreached_strict"] = sorted(
		pox(c, r) for c in range(area10.w) for r in range(area10.h)
		if area10.hook(c, r) is not None and (c, r) not in reach_strict)

	def run(sid, area, area_no, s_state, goal, goal_kind, goal_name, route_id, n, allow_blocked=False,
			gate=None):
		steps = search(area, s_state, goal, allow_blocked=allow_blocked)
		if steps is None:
			raise Refusal("segment %s: no walk to %s under the rule" % (sid, goal_name))
		recs, n2 = annotate(area, area_no, sid, steps, goal_kind, goal_name, obs, enc, route_id, n, gate)
		recs, n2 = dismiss_records(recs, obs, area, n2)
		end = steps[-1]["to"]
		return {"id": sid, "area": area_no, "route": route_id, "goal": goal_name,
				"start_frua": list(s_state), "end_frua": list(end),
				"start_por": pox(s_state[0], s_state[1]) + [face(s_state[2])],
				"end_por": pox(end[0], end[1]) + [face(end[2])],
				"allow_blocked": allow_blocked, "records": recs}, n2, end

	n = 0
	segs = []
	state = start
	seg, n, state = run("A1", area10, 10, state, goal_passage(gate10["cell"], gate10["entry_facing"]),
						"passage", "the east gateway, entered facing E", "A", n, gate=gate10["cell"])
	segs.append(seg)
	# The east gateway lands on area 11 at gate10's landing (that is the west passage's cell).
	state = tuple(gate10["landing"])
	seg, n, state = run("A2", area11, 11, state, goal_passage(gate11["cell"], gate11["entry_facing"]),
						"passage", "the west return, entered facing W", "A", n, gate=gate11["cell"])
	segs.append(seg)
	# The return lands on area 10 at gate11's landing: PoR (15,4) facing W.
	state = tuple(gate11["landing"])
	seg, n, state = run("A3", area10, 10, state, goal_combat(orc_cells), "combat",
						"the first value-129 cell (any of the six; the fight ends the run)", "A", n)
	segs.append(seg)
	route_a = {"id": "A", "segments": segs}
	n = 0
	bseg, bn, bend = run("B1", area10, 10, start, goal_event(kob_cell), "combat",
						 "the kobold fight cell PoR (7,0) (crosses class-15 edges)", "B", 0,
						 allow_blocked=True)
	route_b = {"id": "B", "segments": [bseg]}
	for route in (route_a, route_b):
		k = 0
		for seg in route["segments"]:
			for rec in seg["records"]:
				k += 1
				rec["n"] = k          # dismiss records are inserted after their message: renumber
	return {"A": route_a, "B": route_b, "facts": facts, "gate10": gate10, "gate11": gate11,
			"start": start, "orc_cells": sorted(orc_cells), "kob_cell": kob_cell}


def por_keys(seg: dict) -> list:
	"""The PoR key list for a segment: the design's keys, with the two PoR differences."""
	design = design_keys(seg)
	if seg["id"] == "A2":
		return [KEY_LEFT, KEY_LEFT, KEY_FWD]          # observed return: EVIDENCE_RETURN_PATH
	if seg["id"] == "A1":
		return design + [KEY_FWD]                     # the step off the edge
	return design


def design_keys(seg: dict) -> list:
	return [r["key"] for r in seg["records"]]


def replay_check(area10: Area, area11: Area, routes: dict) -> list:
	"""Replay each segment's keys on the model and compare with the recorded states and fires."""
	rows = []
	areas = {10: area10, 11: area11}
	for rid in ("A", "B"):
		for seg in routes[rid]["segments"]:
			a = areas[seg["area"]]
			start = tuple(seg["start_frua"])
			allow = seg["allow_blocked"]
			got = replay(a, start, design_keys(seg), allow)
			ups = [r for r in seg["records"] if r["key"] == KEY_FWD]
			ok = len(got) == len(ups)
			mism = []
			for r, (st, fires, blocked) in zip(ups, got):
				rec_ev = r["fires"]["event"] if r["fires"] else None
				if list(st) != r["to_frua"] or fires != rec_ev or blocked != r["blocked_edge"]:
					mism.append(r["n"])
			end_ok = bool(got) and list(got[-1][0]) == seg["end_frua"]
			rows.append({"segment": seg["id"], "route": rid, "keys": len(design_keys(seg)),
						 "replayed_moves": len(got), "mismatches": mism, "end_ok": end_ok,
						 "ok": ok and not mism and end_ok})
	return rows


def build(design_dir: Path, evidence_path: Path) -> dict:
	design = load_design(design_dir)
	ev = load_evidence(evidence_path)
	area10 = design["areas"][10]
	area11 = design["areas"][11]
	raw_obs = ev["obs"]
	obs, srows = map_sidecar(area10, raw_obs)
	entry_cells = entry_cells_of(raw_obs)
	enc = encounter_cells(area10)
	checks = []

	def chk(cid, ok, detail, status=None):
		checks.append({"id": cid, "status": status or (PASS if ok else FAIL), "detail": detail})

	chk("design-files", True, "GEO010.DAT and GEO011.DAT parse (%d bytes each)" % len(design["files"]["GEO010.DAT"]))
	start_entry = area10.geo.entry_point(0)
	chk("start-entry", start_entry == (START[0], START[1], START[2]),
		"entry 0 reads row %d, col %d, facing %s (PoR x %d, y %d, %s)" % (
			start_entry[0], start_entry[1], face(start_entry[2]), START[0], START[1], face(START[2])))
	stat = {}
	for _, s in srows:
		stat[s] = stat.get(s, 0) + 1
	bad = [i for i, s in srows if s not in ("ok", "area-entry")]
	chk("sidecar-matches-design", not bad,
		"%d sidecar events matched to the design by text (id, length); %d area-entry event(s) with no "
		"design event%s" % (stat.get("ok", 0), stat.get("area-entry", 0),
							"" if not bad else "; mismatch at %s" % bad))
	entry_hooked = [c for c in entry_cells if area10.hook(*c) is not None]
	entry_texts = {raw_obs[s]["string"] for s in raw_obs if int(raw_obs[s]["value"]) in ENTRY_VALUES}
	entry_ev = [i for i in range(MAX_EVENTS) if design_text(area10, i) in entry_texts]
	chk("area-entry-unhooked", not entry_hooked and not entry_ev,
		"%d cells of the area-entry value (value 128) carry no hook; %d design message event(s) "
		"hold its text%s" % (len(entry_cells), len(entry_ev),
							 "" if not entry_hooked else "; hooked: %s" % entry_hooked[:4]))
	unk = 0
	slot0 = 0
	for n_, a in ((10, area10), (11, area11)):
		for c in range(a.w):
			for r in range(a.h):
				for b in a.geo.cell(c, r)[:4]:
					if wall_class(b) == "unknown":
						unk += 1
					if b and (b & 15) == 0:
						slot0 += 1
	chk("wall-classes-known", unk == 0, "%d wall bytes of unknown class in areas 10 and 11" % unk)
	chk("wall-slot0-consistent", slot0 == 0,
		"%d nonzero wall bytes with slot 0 (por_map writes slot 0 as the bare zero byte)" % slot0)
	routes = build_routes(area10, area11, obs, enc, entry_cells)
	segsA = routes["A"]["segments"]
	allA = [r for s in segsA for r in s["records"]]
	fights = [r for r in allA if r["fires"] and r["fires"]["kind"] == "combat"]
	chk("fights-last", len(fights) == 1 and allA[-1] is fights[0],
		"route A has %d combat firing(s); it is the route's last record: %s"
		% (len(fights), bool(fights) and allA[-1] is fights[0]))
	orc_set = set(routes["orc_cells"])
	first_orc = next((r for r in allA if (r["cell_frua"][0], r["cell_frua"][1]) in orc_set), None)
	fight_por = fights[0]["cell_por"] if fights else None
	chk("orc-first-value-129-cell", bool(fights) and first_orc is fights[0],
		"route A's first entry into a value-129 cell is its fight cell (PoR %s), and the fight is "
		"its last record" % (fight_por,))
	chk("orc-cell-is-the-observed-walk", fight_por == list(OBSERVED_ORC_WALK_POR),
		"the route's fight cell is PoR %s; the continuous walk entered PoR %s first and fought there "
		"(docs/por-route-live.md)" % (fight_por, OBSERVED_ORC_WALK_POR))
	msg_on_a = [r for r in allA if r["fires"] and r["fires"]["kind"] == "message"]
	chk("route-A-no-message", not msg_on_a,
		"route A fires %d message event(s) before the fight (value 128 and 129 expect none here)"
		% len(msg_on_a))
	entry_set = set(entry_cells)
	expect_bad = [r["n"] for s in (routes["A"]["segments"] + routes["B"]["segments"])
				  for r in s["records"] if (r["cell_frua"][0], r["cell_frua"][1]) in entry_set
				  and r["fires"] is not None]
	chk("value-128-cells-expect-nothing", not expect_bad,
		"%d route step(s) on the %d value-128 cells fire nothing%s"
		% (sum(1 for s in (routes["A"]["segments"] + routes["B"]["segments"]) for r in s["records"]
			   if (r["cell_frua"][0], r["cell_frua"][1]) in entry_set), len(entry_set),
		   "" if not expect_bad else "; firing at steps %s" % expect_bad))
	gw = [r for r in allA if r["fires"] and r["fires"].get("kind") == "passage"]
	chk("gateway-east", len(gw) == 2 and gw[0]["fires"]["dest_area"] == 11
		and gw[1]["fires"]["dest_area"] == 10, "east passage fires into area 11; the return fires into area 10")
	arrivals = [
		("start (area 10 (15,4) facing W)", fires_on_arrival(routes["gate10"], 6)),
		("gateway landing (area 11 (0,4) facing E)", fires_on_arrival(routes["gate11"], 2)),
		("return landing (area 10 (15,4) facing W)", fires_on_arrival(routes["gate10"], 6)),
	]
	ev_arr = area10.geo.event(routes["gate10"]["event"])
	arrival_id = ev_arr[10] | (ev_arr[11] << 8)          # little-endian word, as the slice wrote it
	arr_text = area10.strings[arrival_id - 1] if 1 <= arrival_id <= len(area10.strings) else ""
	chk("arrival-text-quote", arr_text.startswith(GATEWAY_QUOTE),
		"gateway arrival text id %d (area 10 table, %d chars) starts with the observed quote"
		% (arrival_id, len(arr_text)))
	ret_arr = arrival_of(area11, routes["gate11"]["event"])
	slums_quote = COMMITTED_QUOTES[H_ENTRY_VALUE]
	chk("arrival-text-return", bool(ret_arr) and ret_arr["text"].startswith(slums_quote),
		"west return arrival text id %s (area 11 table): %s"
		% (ret_arr and ret_arr["text_id"], "starts with the slums quote" if ret_arr
		   and ret_arr["text"].startswith(slums_quote) else "not the slums text"))
	chk("arrivals-no-fire", not any(f for _, f in arrivals),
		"%d arrivals checked by the facing gate; %d would fire" % (len(arrivals), sum(1 for _, f in arrivals if f)))
	rp = replay_check(area10, area11, routes)
	chk("route-keys-replay", all(r["ok"] for r in rp),
		"%d segments replayed on the model; %d ok" % (len(rp), sum(1 for r in rp if r["ok"])))
	chk("route-A-no-blocked-edge", not any(r["blocked_edge"] for s in segsA for r in s["records"]),
		"no route A step crosses a class-15 edge")
	bseg = routes["B"]["segments"][0]
	bblk = [r for r in bseg["records"] if r["blocked_edge"]]
	chk("route-B-reaches-kobold", tuple(bseg["end_frua"][:2]) == tuple(routes["kob_cell"]),
		"route B ends on the kobold fight cell after %d class-15 crossing(s) (not reachable under the "
		"rule; see D8)" % len(bblk))
	chk("playable-false", True, "playable: false (this route was not run)")
	ok = all(c["status"] == PASS for c in checks)
	doc = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		   "playable": False, "run": "not-run", "verdict": PASS if ok else FAIL,
		   "design": {"folder": design["folder"],
					  "files": {k: {"bytes": len(v), "sha256": _sha(v)} for k, v in sorted(design["files"].items())}},
		   "evidence": {"path": ev["path"], "sha256": ev["sha256"], "schema": EVIDENCE_SCHEMA},
		   "facts": routes["facts"], "routes": {"A": _route_doc(routes["A"]), "B": _route_doc(routes["B"])},
		   "replay": rp, "checks": checks,
		   "not_converted": [{"category": c, "item": i, "detail": d} for c, i, d in NOT_CONVERTED],
		   "differences": [{"id": i, "title": t, "detail": d} for i, t, d in DIFFERENCES],
		   "setup": {"por": SETUP_POR, "frua": [], "note": SETUP_NOTE},
		   "sidecar_not_converted": ev["doc"].get("not_converted"),
		   "established": ESTABLISHED, "not_established": NOT_ESTABLISHED}
	return doc


def _route_doc(route: dict) -> dict:
	out = {"id": route["id"], "segments": []}
	for seg in route["segments"]:
		d = design_keys(seg)
		p = por_keys(seg)
		note = {"A1": "PoR: the same walk, then one more `up` (the step off the map)",
				"A2": EVIDENCE_RETURN_PATH}.get(seg["id"])
		out["segments"].append({
			"id": seg["id"], "area": seg["area"], "goal": seg["goal"], "por_note": note,
			"start_por": seg["start_por"], "end_por": seg["end_por"],
			"start_frua": seg["start_frua"], "end_frua": seg["end_frua"],
			"allow_blocked": seg["allow_blocked"],
			"moves": sum(1 for k in d if k in (KEY_LEFT, KEY_FWD)),
			"keys_design": d, "keys_por": p,
			"records": seg["records"]})
	return out


ESTABLISHED = [
	"The design's bytes give the start (PoR (15,4) facing W), the 17 observed message events "
	"(matched to the sidecar by text), no hook on the 16 value-128 cells, the orc combat event on "
	"all six value-129 cells, the kobold combat event on PoR (7,0), the east and west passages with "
	"their facing gates, and both arrival text ids (gateway and slums).",
	"Under the stated walk rule (por_map's unconditional rule on the design's own wall bytes), "
	"route A is reachable: the east gateway, the west return (slums arrival text), then the first "
	"value-129 cell (PoR (13,1)), where the fight is the last record. Route A fires no message.",
	"The key lists reach the recorded states and events on the model (replay check).",
	"The PoR gateway and return key sequences are observed (docs/por-transition-live.md, run1).",
	"The orc fight is reached by a combat screen after value-129 text (T2.28, ev-t228p).",
]

NOT_ESTABLISHED = [
	"That OpenUA or the DOS FRUA engine loads this design, places the party at (15,4) and runs any "
	"of these events (playable: false; nothing was run).",
	"That the design's walk matches the PoR walk cell by cell (the transposed walls are assumed "
	"identical in meaning; D12).",
	"That a message or a passage fires on entry in the engine (H1, Doubt 2 in the event docs).",
	"Whether value-128 or value-129 cells start an encounter in PoR (D6), and which cells. The five "
	"value-129 cells other than (13,1) are a hypothesis (same value, same text): only (13,1) was walked.",
	"Whether value 128 is the area-entry text (observed on re-entry only). A one-time or flag-gated "
	"per-cell message is not excluded; the slice writes no per-cell hook for it.",
	"Whether the fight repeats on a later entry: the once-only bit is left off (its meaning is not "
	"evidenced), and PoR's repeat behaviour is not observed.",
	"The FRUA keys for message dismissal, and whether the DOS engine reads `left` and `up` as PoR does (D10).",
	"The kobold route (route B): the class-15 edge's behaviour in either game (D8).",
	"Once-only and repeat behaviour of any event (D9).",
]


def _md_table(rows: list, head: list) -> list:
	out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
	for r in rows:
		out.append("| " + " | ".join(str(x) for x in r) + " |")
	return out


def render_md(doc: dict) -> str:
	L = []
	L.append("# Pool of Radiance slice: scripted route (T12.15)")
	L.append("")
	L.append("**Status: %s.** playable: false. run: not-run. Verdict (structural checks): **%s**." % (
		doc["status"], doc["verdict"]))
	L.append("")
	L.append("Design: `%s` (read only). Evidence sidecar: `%s` (sha256 %s)." % (
		doc["design"]["folder"], doc["evidence"]["path"], doc["evidence"]["sha256"][:16]))
	L.append("")
	L.append("## Checks")
	L.append("")
	L += _md_table([(c["id"], c["status"], c["detail"]) for c in doc["checks"]], ["check", "status", "detail"])
	L.append("")
	for rid in ("A", "B"):
		route = doc["routes"][rid]
		L.append("## Route %s" % rid)
		L.append("")
		L += _md_table([(s["id"], s["area"], s["goal"], "PoR (%d,%d) %s" % tuple(s["start_por"]),
						 "PoR (%d,%d) %s" % tuple(s["end_por"]), s["moves"], len(s["keys_design"]),
						 len(s["keys_por"])) for s in route["segments"]],
					   ["segment", "area", "goal", "start", "end", "moves", "keys (design)", "keys (PoR)"])
		L.append("")
		for s in route["segments"]:
			L.append("### %s (area %d): %s" % (s["id"], s["area"], s["goal"]))
			L.append("")
			L.append("Design keys: `%s`" % " ".join(s["keys_design"]))
			L.append("")
			L.append("PoR keys: `%s`" % " ".join(s["keys_por"]))
			L.append("")
			rows = []
			for r in s["records"]:
				fires = r.get("fires")
				f_txt = "-"
				if fires:
					if fires["kind"] == "message":
						f_txt = "msg %d (value %s, text %s, %d line)" % (fires["event"], fires["value"],
																		 fires["text_id"], fires["lines"])
					elif fires["kind"] == "combat":
						f_txt = "combat %d (%s)" % (fires["event"], fires.get("encounter"))
					elif fires["kind"] == "passage":
						f_txt = "passage %d -> area %d" % (fires["event"], fires["dest_area"])
				rows.append((r["n"], r["key"], "(%d,%d) %s" % (r["cell_por"][0], r["cell_por"][1], r["facing"]),
							 f_txt, r["design"], r["por"], " ".join(r["flags"]) or "-"))
			L += _md_table(rows, ["n", "key", "PoR cell after", "fires", "design", "original (PoR)", "flags"])
			L.append("")
	L.append("## Not converted (claimed content)")
	L.append("")
	L += _md_table([(x["category"], x["item"], x["detail"]) for x in doc["not_converted"]],
				   ["category", "item", "detail"])
	L.append("")
	L.append("## Differences PoR / FRUA")
	L.append("")
	L += _md_table([(x["id"], x["title"], x["detail"]) for x in doc["differences"]], ["id", "difference", "detail"])
	L.append("")
	L.append("## Setup")
	L.append("")
	L.append(doc["setup"]["note"])
	L.append("")
	L.append("## Established")
	L.append("")
	L += ["- " + x for x in doc["established"]]
	L.append("")
	L.append("## Not established")
	L.append("")
	L += ["- " + x for x in doc["not_established"]]
	L.append("")
	return "\n".join(L)


def check_out(design: Path, out: Path) -> Path:
	out_abs = out.resolve()
	if "data" not in out_abs.parts:
		raise Refusal("--out must be inside a folder named data: %s" % out)
	if out_abs.exists() and (not out_abs.is_dir() or any(out_abs.iterdir())):
		raise Refusal("--out must be new or empty: %s" % out)
	d = design.resolve()
	if out_abs == d or d in out_abs.parents or out_abs in d.parents:
		raise Refusal("--out must not be inside the design folder")
	return out_abs


def write_outputs(out_dir: Path, doc: dict) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / ROUTE_JSON).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(out_dir / ROUTE_MD).write_text(render_md(doc), encoding="utf-8")
	kd = out_dir / KEYS_DIR
	kd.mkdir(exist_ok=True)
	(kd / "setup.por.txt").write_text(" ".join(SETUP_POR) + "\n", encoding="utf-8")
	(kd / "setup.frua.txt").write_text("\n", encoding="utf-8")
	for rid in ("A", "B"):
		for s in doc["routes"][rid]["segments"]:
			(kd / ("%s.design.txt" % s["id"])).write_text(" ".join(s["keys_design"]) + "\n", encoding="utf-8")
			(kd / ("%s.por.txt" % s["id"])).write_text(" ".join(s["keys_por"]) + "\n", encoding="utf-8")
		allkeys = [k for s in doc["routes"][rid]["segments"] for k in s["keys_design"]]
		allpor = [k for s in doc["routes"][rid]["segments"] for k in s["keys_por"]]
		(kd / ("route-%s.design.txt" % rid)).write_text(" ".join(allkeys) + "\n", encoding="utf-8")
		(kd / ("route-%s.por.txt" % rid)).write_text(" ".join(allpor) + "\n", encoding="utf-8")


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description="Scripted route through the M4 slice (structural; not run).")
	ap.add_argument("--design", required=True, type=Path)
	ap.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE)
	ap.add_argument("--out", required=True, type=Path)
	args = ap.parse_args(argv)
	try:
		out = check_out(args.design, args.out)
		doc = build(args.design, args.evidence)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	write_outputs(out, doc)
	for c in doc["checks"]:
		print("%-28s %s  %s" % (c["id"], c["status"], c["detail"]))
	print("verdict: %s (playable: false; not run)  out: %s" % (doc["verdict"], _rel(out)))
	return 0 if doc["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
