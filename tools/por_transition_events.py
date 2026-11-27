#!/usr/bin/env python3
"""Pool of Radiance first observed area transition -> FRUA passage events (T12.6b).

Status: TRANSITION EVENT GENERATOR (passage events, observed transition; playable: false).
Nothing here runs OpenUA, the 68k engine or an emulator. `verdict: pass` means the structural
and static checks passed on the written bytes, and nothing more.

What it does
  Reads a transition manifest (JSON; default: DEFAULT_MANIFEST, the GEO2/20 <-> GEO3/0 pair
  the live run observed in docs/por-transition-live.md) and adds one FRUA passage event
  (type 11, tools/geo.py set_passage) per transition to the whole-game module, plus the cell
  hook (byte 4 of the source cell = event index + 1). Each event:
    - lands in the destination area at the PoR landing cell, facing kept (N0 E2 S4 W6);
    - carries a party-facing condition (type 8, geo.py / boot.c l694e): it fires only when the
      party is facing the step direction. This is the loop guard. See LOOP GUARD below.
    - is not once-only, has no prompt (confirm bit clear), no picture, no marker landing.
  Walls, zone and flag bits of every cell are kept. Every other event slot and every string
  is kept byte for byte.

LOOP GUARD (the hard point)
  FRUA hooks a cell, and an event fires when the party ENTERS that cell (boot.c E7). A PoR step
  OFF the edge has no FRUA cell to hook, so each passage sits on the PoR edge cell and fires on
  entry. Two unguarded passages would loop: the landing cell of each is the source cell of the
  other, and fresh entry runs the landing cell's event (boot.c L4b56). The start cell is the
  source of the east passage, so an unguarded one would also fire on placement.
  The guard: each passage has condition type 8 with the mask of the step direction (E = 0x02,
  W = 0x08; bit1 = E, bit3 = W, boot.c l694e). The landing keeps the step facing, and the
  return passage wants the opposite facing, so an arrival never fires the partner, and the
  start (facing W) never fires the east passage.
  A manifest that asks for gate "always" is refused by name. Every arrival (each landing and the
  start cell) is also checked statically on the written bytes: a transfer hook that would fire
  there is a refusal, whatever the manifest says.

Inputs
  --design DIR   a folder holding GEO<area>.DAT for the areas used. Read only. Every other file
                 is copied unchanged. Default: the run-events design of por_game_module.py.
  --manifest F   a transition manifest, schema openua.por-transition-manifest (see
                 docs/por-transition-events.md). Default: DEFAULT_MANIFEST.
  --out DIR      new or empty folder, inside a folder named `data`, and not inside the design.
                 Written: OUT/<design folder>/ (the copy with the changed GEO files),
                 OUT/transition-events.json and OUT/transition-events.md.

Coordinates
  A PoR cell (x, y) is placed at FRUA cell (col = y, row = x), as tools/por_observed_events and
  tools/por_encounter_events place cells, and as por_game_module writes the start. That is the
  one-route transpose fit (por_game_module docstring), not an independent check.
  The step direction maps onto the FRUA row: E = row + 1 (docs/coord-audit.md, index 2 = E
  gives delta (0, +1) on the (A, B) pair, where B is the row in geo.py's names).

Labels
  The transition itself is observed (one run, both directions, one gateway). The FRUA mapping
  (event kind, gate, landing, geometry of the trigger) is a hypothesis: MAPPING_LABEL.

Exit codes: 0 pass, 1 a check failed (output still written), 2 refused (nothing written).
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

from geo import Geo, GeoError, MAX_EVENTS  # noqa: E402
import por_game_module as pgm  # noqa: E402

SCHEMA = "openua.por-transition-events"
SCHEMA_VERSION = 1
TOOL = "tools/por_transition_events.py"
STATUS = "TRANSITION EVENT GENERATOR (passage events, observed transition; playable: false)"
MANIFEST_SCHEMA = "openua.por-transition-manifest"
MANIFEST_VERSION = 1
DATA_DIR_NAME = "data"
OUT_JSON = "transition-events.json"
OUT_MD = "transition-events.md"
DESIGN_DEFAULT = "data/work/por-game-module/run-events/PORGAME.DSN"
MAPPING_LABEL = "hypothesis"
OBS_LABEL = "observed-transition"
GATE_FACING = "facing"
REFUSED_GATES = ("always",)
FACINGS = (0, 2, 4, 6)                    # N E S W, as tools/por_to_frua.py and geo.py
FACING_NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
FACING_BIT = {0: 0x01, 2: 0x02, 4: 0x04, 6: 0x08}   # cond type 8 mask: boot.c l694e case 8
STEP_FACING = {"E": 2, "W": 6}
COND_FACING = 8
PASSAGE_TYPE = 11
TRANSFER_TYPES = (5, 11, 34)              # stairs / passage: anything that changes area or cell
MESSAGE_TYPE = 2
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
TOP_KEYS = {"schema", "schema_version", "transitions"}
TR_KEYS = {"id", "from", "to", "facing", "gate", "replaces_message_hook", "label",
		   "observed_text", "evidence", "basis"}
FROM_KEYS = {"por_geo", "por_block", "por_cell", "step"}
TO_KEYS = {"por_geo", "por_block", "landing"}
EV_KEYS = {"path", "role", "label"}
EVIDENCE_ROLES = ("supports",)

PASS = "pass"
FAIL = "fail"
NOT_CLAIMED = "not-claimed"

# The default manifest: only what the live run shows. Read docs/por-transition-live.md first.
DEFAULT_MANIFEST = {
	"schema": MANIFEST_SCHEMA,
	"schema_version": MANIFEST_VERSION,
	"transitions": [
		{
			"id": "gateway-east-geo2-20-to-geo3-0",
			"from": {"por_geo": 2, "por_block": 20, "por_cell": [15, 4], "step": "E"},
			"to": {"por_geo": 3, "por_block": 0, "landing": [0, 4]},
			"facing": 2,
			"gate": GATE_FACING,
			"replaces_message_hook": False,
			"label": OBS_LABEL,
			"observed_text": "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS. THE CITY WATCH "
							 "EYES YOU SUSPICIOUSLY.",
			"evidence": [
				{"path": "docs/por-transition-live.md", "role": "supports",
				 "label": "step E from GEO2/20 (15,4) facing E: GEO3/0 (0,4) facing E, gateway text"},
				{"path": "data/work/por-transition-live/run1/03-after-up.png", "role": "supports",
				 "label": "screen after the east step: gateway text on the GEO3/0 landing"},
			],
			"basis": "One observed step, one run (docs/por-transition-live.md, steps 1-2). "
					 "Only the row-4 edge was walked.",
		},
		{
			"id": "slums-west-geo3-0-to-geo2-20",
			"from": {"por_geo": 3, "por_block": 0, "por_cell": [0, 4], "step": "W"},
			"to": {"por_geo": 2, "por_block": 20, "landing": [15, 4]},
			"facing": 6,
			"gate": GATE_FACING,
			"replaces_message_hook": False,
			"label": OBS_LABEL,
			"observed_text": "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN.",
			"evidence": [
				{"path": "docs/por-transition-live.md", "role": "supports",
				 "label": "step W from GEO3/0 (0,4) facing W: GEO2/20 (15,4) facing W, slums text"},
				{"path": "data/work/por-transition-live/run1/07-after-up-west.png",
				 "role": "supports", "label": "screen after the west step: slums text"},
			],
			"basis": "The return step of the same run (docs/por-transition-live.md, steps 3-4).",
		},
	],
}


class Refusal(Exception):
	"""A named refusal. Nothing is written when it is raised."""


def sha256_hex(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _is_int(x) -> bool:
	return isinstance(x, int) and not isinstance(x, bool)


def _need(cond: bool, msg: str) -> None:
	if not cond:
		raise Refusal(msg)


def geo_name(area: int) -> str:
	return "GEO%03d.DAT" % area


def _rel(path) -> str:
	"""A path relative to the repository (path-free reports); outside it, the folder name only."""
	p = Path(path).resolve()
	try:
		return p.relative_to(REPO).as_posix()
	except ValueError:
		return "(outside repo)/" + p.name


# --------------------------------------------------------------------------
# Manifest
# --------------------------------------------------------------------------

def validate_manifest(man) -> list:
	"""Check a manifest. Returns its transitions. Raises Refusal naming the problem."""
	_need(isinstance(man, dict), "manifest must be a JSON object")
	_need(set(man) <= TOP_KEYS, "manifest has unknown keys: %s" % sorted(set(man) - TOP_KEYS))
	_need(man.get("schema") == MANIFEST_SCHEMA,
		  "manifest schema is %r, not %r" % (man.get("schema"), MANIFEST_SCHEMA))
	_need(man.get("schema_version") == MANIFEST_VERSION,
		  "manifest schema_version must be %d" % MANIFEST_VERSION)
	trs = man.get("transitions")
	_need(isinstance(trs, list) and trs, "manifest needs a non-empty 'transitions' list")
	ids, sources = set(), set()
	for i, t in enumerate(trs):
		w = "transition %d" % i
		_need(isinstance(t, dict), "%s must be an object" % w)
		_need(set(t) == TR_KEYS, "%s keys must be exactly %s (found %s)"
			  % (w, sorted(TR_KEYS), sorted(t)))
		tid = t["id"]
		_need(isinstance(tid, str) and ID_RE.match(tid), "%s: id must be lower-case words "
			  "joined by '-' (got %r)" % (w, tid))
		_need(tid not in ids, "%s: duplicate id %r" % (w, tid))
		ids.add(tid)
		w = "transition %r" % tid
		f = t["from"]
		_need(isinstance(f, dict) and set(f) == FROM_KEYS,
			  "%s: from must have exactly %s" % (w, sorted(FROM_KEYS)))
		_need(_is_int(f["por_geo"]) and 1 <= f["por_geo"] <= 255,
			  "%s: from.por_geo must be 1..255" % w)
		_need(_is_int(f["por_block"]) and 0 <= f["por_block"] <= 255,
			  "%s: from.por_block must be 0..255" % w)
		pc = f["por_cell"]
		_need(isinstance(pc, list) and len(pc) == 2 and all(
			_is_int(v) and 0 <= v <= 255 for v in pc),
			"%s: from.por_cell must be [x, y] with 0..255 (got %r)" % (w, pc))
		step = f["step"]
		_need(step in STEP_FACING, "%s: from.step must be one of %s; only E and W are mapped "
			  "(the live run walked the row-4 edge east and west; N and S have no evidence)"
			  % (w, sorted(STEP_FACING)))
		_need((f["por_geo"], f["por_block"], tuple(pc)) not in sources,
			  "%s: PoR cell %r of GEO%d/%d is used by another transition"
			  % (w, pc, f["por_geo"], f["por_block"]))
		sources.add((f["por_geo"], f["por_block"], tuple(pc)))
		to = t["to"]
		_need(isinstance(to, dict) and set(to) == TO_KEYS,
			  "%s: to must have exactly %s" % (w, sorted(TO_KEYS)))
		_need(_is_int(to["por_geo"]) and 1 <= to["por_geo"] <= 255,
			  "%s: to.por_geo must be 1..255" % w)
		_need(_is_int(to["por_block"]) and 0 <= to["por_block"] <= 255,
			  "%s: to.por_block must be 0..255" % w)
		ld = to["landing"]
		_need(isinstance(ld, list) and len(ld) == 2 and all(
			_is_int(v) and 0 <= v <= 255 for v in ld),
			"%s: to.landing must be [x, y] with 0..255 (got %r)" % (w, ld))
		fc = t["facing"]
		_need(_is_int(fc) and fc in FACINGS, "%s: facing must be one of %s (N0 E2 S4 W6)"
			  % (w, FACINGS))
		_need(fc == STEP_FACING[step], "%s: facing must be %d (%s) for step %s: the party "
			  "keeps the facing it stepped with (observed: E stays E, W stays W)"
			  % (w, STEP_FACING[step], FACING_NAME[STEP_FACING[step]], step))
		gate = t["gate"]
		if gate in REFUSED_GATES:
			raise Refusal("%s: gate %r is refused. With no facing condition each landing fires "
				"its partner on arrival (a loop), and the east passage fires on placement at "
				"the start cell. Use gate %r." % (w, gate, GATE_FACING))
		_need(gate == GATE_FACING, "%s: gate must be %r (got %r)" % (w, GATE_FACING, gate))
		_need(isinstance(t["replaces_message_hook"], bool),
			  "%s: replaces_message_hook must be true or false" % w)
		_need(t["label"] == OBS_LABEL, "%s: label must be %r" % (w, OBS_LABEL))
		_need(isinstance(t["observed_text"], str), "%s: observed_text must be a string" % w)
		ev = t["evidence"]
		_need(isinstance(ev, list) and ev, "%s: evidence must be a non-empty list" % w)
		for x in ev:
			_need(isinstance(x, dict) and set(x) == EV_KEYS,
				  "%s: each evidence item needs exactly %s" % (w, sorted(EV_KEYS)))
			_need(x["role"] in EVIDENCE_ROLES, "%s: evidence role must be one of %s"
				  % (w, EVIDENCE_ROLES))
			_need(isinstance(x["path"], str) and x["path"], "%s: evidence path is empty" % w)
		_need(isinstance(t["basis"], str) and t["basis"].strip() != "",
			  "%s: basis is empty" % w)
	return trs


def load_manifest(path: Optional[Path]):
	"""(transitions, source label). The built-in manifest when no path is given."""
	if path is None:
		return validate_manifest(DEFAULT_MANIFEST), "built-in DEFAULT_MANIFEST"
	p = Path(path)
	_need(p.is_file(), "--manifest is not a file: %s" % p)
	try:
		man = json.loads(p.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--manifest is not readable JSON: %s" % exc)
	return validate_manifest(man), str(p)


def resolve_evidence(trs: list) -> dict:
	"""path -> {path, sha256}. A missing evidence file is a refusal."""
	out = {}
	for t in trs:
		for x in t["evidence"]:
			p = Path(x["path"])
			full = p if p.is_absolute() else REPO / p
			_need(full.is_file(), "transition %r: evidence file not found: %s"
				  % (t["id"], x["path"]))
			out[x["path"]] = {"path": x["path"], "sha256": sha256_hex(full.read_bytes())}
	return out


# --------------------------------------------------------------------------
# Folders
# --------------------------------------------------------------------------

def check_out(out: Path, design: Path) -> Path:
	"""New or empty, inside a folder named `data`, not inside the design."""
	resolved = Path(out).resolve()
	if resolved == design.resolve() or resolved.is_relative_to(design.resolve()):
		raise Refusal("--out must not be inside the design folder")
	if Path(out).exists():
		_need(Path(out).is_dir(), "--out exists and is not a folder")
		_need(not any(Path(out).iterdir()), "--out is not empty; choose a new or empty folder")
	_need(DATA_DIR_NAME in [p.name for p in resolved.parents],
		  "--out must lie inside a folder named %r (git-ignored)" % DATA_DIR_NAME)
	return resolved


# --------------------------------------------------------------------------
# Mapping: PoR -> FRUA (pure)
# --------------------------------------------------------------------------

def frua_cell(por_xy) -> tuple:
	"""PoR (x, y) -> FRUA (col, row) = (y, x). Same placement as por_game_module's start."""
	x, y = por_xy
	return y, x


def plan_transitions(trs: list) -> list:
	"""Resolve the FRUA areas and cells of each transition. Refuses an area that is not in
	por_game_module.MODULE_TABLE (the numbering is re-read from that table, not copied)."""
	plans = []
	for t in trs:
		f, to = t["from"], t["to"]
		try:
			src_area = pgm.area_for(f["por_geo"], f["por_block"])
			dst_area = pgm.area_for(to["por_geo"], to["por_block"])
		except KeyError as exc:
			raise Refusal("transition %r: GEO%d block %d is not in por_game_module.MODULE_TABLE"
						  % (t["id"], exc.args[0][0], exc.args[0][1]))
		col, row = frua_cell(f["por_cell"])
		lcol, lrow = frua_cell(to["landing"])
		plans.append({
			"id": t["id"], "step": f["step"], "facing": t["facing"],
			"src_area": src_area, "dst_area": dst_area,
			"por_from": {"geo": f["por_geo"], "block": f["por_block"], "cell": list(f["por_cell"])},
			"por_to": {"geo": to["por_geo"], "block": to["por_block"], "landing": list(to["landing"])},
			"src_cell": [col, row], "landing_cell": [lcol, lrow],
			"replaces_message_hook": t["replaces_message_hook"],
			"observed_text": t["observed_text"], "evidence": t["evidence"], "basis": t["basis"],
		})
	return plans


# --------------------------------------------------------------------------
# The engine's gate, as static checks (pure)
# --------------------------------------------------------------------------

def transfer_fires(ev: bytes, facing: int) -> tuple:
	"""Would a transfer event with these bytes fire on arrival while the party faces `facing`?
	Returns (fires, reason). Conservative: a condition this does not model counts as firing.
	Model: boot.c l694e (gate C once-only is ignored: a fresh design has no fired bits, and a
	once-only passage with a facing gate still fires only on a facing hit)."""
	if ev[0] not in TRANSFER_TYPES:
		return False, "type %d is not a transfer" % ev[0]
	ct = ev[1] >> 3
	if ct == 0:
		return True, "condition always"
	if ct == COND_FACING:
		hit = bool(ev[2] & FACING_BIT[facing])
		return hit, "facing mask 0x%02x, party facing %s: %s" % (
			ev[2], FACING_NAME[facing], "fires" if hit else "does not fire")
	return True, "condition %d is not modelled; counted as firing" % ct


def _arrival_rows(geos: dict, plans: list, start_area: Optional[int]) -> list:
	"""Every arrival: the landing of each transition (facing kept), and the start cell of the
	start area (its entry 0, facing from the GEO header)."""
	rows = []
	for p in plans:
		g = geos[p["dst_area"]]
		lcol, lrow = p["landing_cell"]
		rows.append(_arrival_one(g, p["dst_area"], lcol, lrow, p["facing"],
								 "landing of %s" % p["id"], "loop"))
	if start_area is not None and start_area in geos:
		g = geos[start_area]
		srow, scol, sface = g.entry_point(0)
		rows.append(_arrival_one(g, start_area, scol, srow, sface,
								 "start cell (entry 0) of area %d" % start_area, "start"))
	return rows


def _arrival_one(g: Geo, area: int, col: int, row: int, facing: int, what: str,
				 kind: str) -> dict:
	s = g.cell_special(col, row)
	row_out = {"kind": kind, "what": what, "area": area, "cell": [col, row],
			   "facing": facing, "facing_name": FACING_NAME.get(facing, "?"),
			   "hook": s, "event": None, "fires": False, "reason": "no hook on the cell"}
	if s:
		ev = g.event(s - 1)
		fires, reason = transfer_fires(ev, facing)
		row_out.update({"event": s - 1, "fires": fires, "reason": reason,
						"event_type": ev[0]})
		if ev[0] not in TRANSFER_TYPES:
			row_out["reason"] = "hook is type %d (not a transfer); no area change" % ev[0]
	return row_out


# --------------------------------------------------------------------------
# Applying the transitions (pure: bytes in, bytes out)
# --------------------------------------------------------------------------

def _approach_open(g: Geo, col: int, row: int, step: str) -> dict:
	"""The shared edge between the source cell and the cell the party walks in from. Both
	bytes must be zero (no wall id, no attribute) for the walk-in to be open. Zero is read as
	open here, which is a hypothesis about wall id 0."""
	if step == "E":
		ap = (col, row - 1)
		src_edge, ap_edge = 3, 1
	else:
		ap = (col, row + 1)
		src_edge, ap_edge = 1, 3
	if not (0 <= ap[0] < g.width and 0 <= ap[1] < g.height):
		return {"ok": False, "approach": list(ap), "detail": "no approach cell on the map"}
	a = g.cell(col, row)[src_edge]
	b = g.cell(ap[0], ap[1])[ap_edge]
	ok = a == 0 and b == 0
	return {"ok": ok, "approach": list(ap), "source_edge": src_edge, "source_byte": a,
			"approach_edge": ap_edge, "approach_byte": b,
			"detail": "shared edge bytes %#04x / %#04x (both must be 0)" % (a, b)}


def apply_transitions(geo_bytes: dict, plans: list, start_area: Optional[int]) -> dict:
	"""Add the passage events and hooks. geo_bytes: area -> GEO bytes (the areas the transitions
	use). Refuses before anything is returned. Returns the new bytes for each area."""
	geos = {}
	for area, raw in sorted(geo_bytes.items()):
		try:
			geos[area] = Geo.parse(raw)
		except GeoError as exc:
			raise Refusal("GEO%03d.DAT does not parse: %s" % (area, exc))
	hooks_before = {a: {(c, r): geos[a].cell_special(c, r)
						for c in range(geos[a].width) for r in range(geos[a].height)
						if geos[a].cell_special(c, r)} for a in geos}
	records = []
	for p in plans:
		src, dst = geos[p["src_area"]], geos[p["dst_area"]]
		col, row = p["src_cell"]
		lcol, lrow = p["landing_cell"]
		w = "transition %r" % p["id"]
		_need(col < src.width and row < src.height,
			  "%s: source cell (col %d, row %d) is off the %dx%d grid of area %d"
			  % (w, col, row, src.width, src.height, p["src_area"]))
		_need(lcol < dst.width and lrow < dst.height,
			  "%s: landing (col %d, row %d) is off the %dx%d grid of area %d"
			  % (w, lcol, lrow, dst.width, dst.height, p["dst_area"]))
		if p["step"] == "E":
			_need(row == src.height - 1, "%s: PoR step E is off the map only from the east edge; "
				  "source is FRUA row %d, the edge is row %d" % (w, row, src.height - 1))
			_need(lrow == 0, "%s: an east step lands on the west edge (row 0); landing is row %d"
				  % (w, lrow))
		else:
			_need(row == 0, "%s: PoR step W is off the map only from the west edge; source is "
				  "FRUA row %d, the edge is row 0" % (w, row))
			_need(lrow == dst.height - 1, "%s: a west step lands on the east edge (row %d); "
				  "landing is row %d" % (w, dst.height - 1, lrow))
		approach = _approach_open(src, col, row, p["step"])
		s = src.cell_special(col, row)
		replaced = None
		if s:
			old = s - 1
			info = src.event_info(old) if old < MAX_EVENTS else None
			_need(info is not None and info["type"] == MESSAGE_TYPE,
				  "%s: source cell (col %d, row %d) is hooked by event %d, which is not a "
				  "message (type 2); refused" % (w, col, row, old))
			_need(p["replaces_message_hook"],
				  "%s: source cell (col %d, row %d) already hooks message event %d; set "
				  "replaces_message_hook to true to replace that hook" % (w, col, row, old))
			lines = src.message(old)["lines"]
			replaced = {"event": old, "special_before": s, "text_ids": list(lines)}
		free = [i for i in range(MAX_EVENTS) if not any(src.event(i))]
		_need(bool(free), "%s: no free event slot in area %d (%d per area)"
			  % (w, p["src_area"], MAX_EVENTS))
		idx = free[0]
		src.set_passage(idx, dest_area=p["dst_area"], x=lrow, y=lcol, facing=p["facing"],
						cond_type=COND_FACING, cond_param=FACING_BIT[p["facing"]])
		c6 = src.cell(col, row)
		src.set_cell(col, row, walls=tuple(c6[0:4]), special=idx + 1,
					 zone=src.cell_zone(col, row), flags=c6[5])
		records.append({
			"id": p["id"], "step": p["step"], "facing": p["facing"],
			"facing_name": FACING_NAME[p["facing"]], "src_area": p["src_area"],
			"dst_area": p["dst_area"], "src_cell": [col, row], "landing_cell": [lcol, lrow],
			"por_from": p["por_from"], "por_to": p["por_to"], "index": idx, "hook": idx + 1,
			"gate": {"type": COND_FACING, "param": FACING_BIT[p["facing"]],
					 "name": "party facing %s" % FACING_NAME[p["facing"]]},
			"approach": approach, "replaced": replaced,
			"observed_text": p["observed_text"], "evidence": p["evidence"], "basis": p["basis"],
		})
	arrivals = _arrival_rows(geos, plans, start_area)
	for a in arrivals:
		if a["fires"]:
			kind = "loop" if a["kind"] == "loop" else "start"
			raise Refusal("%s at area %d cell (col %d, row %d) facing %s fires transfer event %d "
				"on arrival (%s): refused (%s)" % (a["what"], a["area"], a["cell"][0],
				a["cell"][1], a["facing_name"], a["event"], a["reason"],
				"loop-prone: the party would bounce back" if kind == "loop"
				else "start-prone: the party would transfer on placement"))
	touched = sorted({p["src_area"] for p in plans})
	out = {a: geos[a].build() for a in touched}   # untouched areas keep their source bytes
	return {"bytes": out, "records": records, "arrivals": arrivals,
			"hooks_before": hooks_before, "touched": touched}


# --------------------------------------------------------------------------
# Checks on the written bytes (read back; nothing here writes)
# --------------------------------------------------------------------------

def _check(checks: list, cid: str, ok: bool, detail: str) -> None:
	checks.append({"id": cid, "status": PASS if ok else FAIL, "detail": detail})


def verify(src: dict, out: dict, applied: dict, start_area: Optional[int]) -> list:
	"""src/out: area -> bytes (the areas the transitions use)."""
	checks = []
	gs = {a: Geo.parse(src[a]) for a in src}
	go = {a: Geo.parse(out[a]) for a in out}
	recs = applied["records"]
	_check(checks, "geo-parses", True, "output GEO files parse: %s"
		   % ", ".join(geo_name(a) for a in sorted(out)))
	hdr_bad = [a for a in gs if gs[a].hdr != go[a].hdr]
	_check(checks, "hdr-unchanged", not hdr_bad,
		   "HDR (size, entries, version) identical in every area" if not hdr_bad
		   else "HDR changed in %s" % hdr_bad)
	walls_bad = []
	n_cells = 0
	for a in gs:
		for c in range(gs[a].width):
			for r in range(gs[a].height):
				n_cells += 1
				x, y = gs[a].cell(c, r), go[a].cell(c, r)
				if x[0:4] != y[0:4] or x[5] != y[5]:
					walls_bad.append((a, c, r))
	_check(checks, "walls-zone-flags-unchanged", not walls_bad,
		   "walls, zone and flag bits of all %d cells in %d areas identical%s"
		   % (n_cells, len(gs), "" if not walls_bad else "; changed: %s" % walls_bad[:8]))
	expect = {}
	for x in recs:
		expect.setdefault(x["src_area"], set()).add(tuple(x["src_cell"]))
	hook_bad = []
	for a in gs:
		changed = {(c, r) for c in range(gs[a].width) for r in range(gs[a].height)
				   if gs[a].cell_special(c, r) != go[a].cell_special(c, r)}
		if changed != expect.get(a, set()):
			hook_bad.append((a, sorted(changed), sorted(expect.get(a, set()))))
	_check(checks, "hooks-exact", not hook_bad,
		   "cells whose hook byte changed are exactly the transition source cells (%d)"
		   % len(recs) + ("" if not hook_bad else "; mismatch: %s" % hook_bad))
	rb_bad = []
	for x in recs:
		g = go[x["src_area"]]
		c, r = x["src_cell"]
		if g.cell_special(c, r) != x["hook"]:
			rb_bad.append((x["id"], "hook"))
			continue
		info = g.event_info(x["index"])
		if info is None or info["type"] != PASSAGE_TYPE:
			rb_bad.append((x["id"], "type"))
	_check(checks, "hooks-read-back", not rb_bad,
		   "each source cell reads back its passage event (hook = index + 1, type 11)"
		   + ("" if not rb_bad else "; failed: %s" % rb_bad))
	pass_bad = []
	for x in recs:
		g = go[x["src_area"]]
		pz = g.passage(x["index"])
		lc, lr = x["landing_cell"]
		ev = g.event(x["index"])
		ok = (pz["dest_area"] == x["dst_area"] and pz.get("x") == lr and pz.get("y") == lc
			  and pz.get("facing") == x["facing"] and pz["confirm"] is False
			  and "marker" not in pz and ev[1] >> 3 == COND_FACING
			  and ev[2] == FACING_BIT[x["facing"]] and not (ev[1] & 1) and ev[3] == 0)
		if not ok:
			pass_bad.append(x["id"])
	_check(checks, "passages-read-back", not pass_bad,
		   "each passage reads back dest area, landing cell (x = row, y = col), facing, no "
		   "prompt, no marker, facing condition, not once-only, no chain"
		   + ("" if not pass_bad else "; failed: %s" % pass_bad))
	ev_bad = []
	new_idx = {(x["src_area"], x["index"]) for x in recs}
	for a in gs:
		for i in range(MAX_EVENTS):
			if (a, i) in new_idx:
				if any(gs[a].event(i)) or not any(go[a].event(i)):
					ev_bad.append((a, i))
			elif go[a].event(i) != gs[a].event(i):
				ev_bad.append((a, i))
	_check(checks, "events-preserved", not ev_bad,
		   "every existing event slot byte-identical; new slots %s were empty before"
		   % sorted(new_idx) + ("" if not ev_bad else "; changed: %s" % ev_bad[:8]))
	str_bad = []
	for a in gs:
		before, after = gs[a].strg_read(), go[a].strg_read()
		if before != after:
			str_bad.append(a)
	_check(checks, "strg-unchanged", not str_bad,
		   "string tables identical (no strings added: passages carry no text)"
		   + ("" if not str_bad else "; changed in %s" % str_bad))
	ap_bad = [x["id"] for x in recs if not x["approach"]["ok"]]
	_check(checks, "approach-open", not ap_bad,
		   "the walk-in edge of each source cell is open (zero bytes): %s"
		   % ", ".join("%s %s" % (x["id"], x["approach"]["detail"]) for x in recs)
		   + ("" if not ap_bad else "; closed for %s" % ap_bad))
	loop_bad = []
	for a in applied_arrivals_on(go, recs, start_area):
		if a["fires"]:
			loop_bad.append(a["what"])
	_check(checks, "arrival-no-fire", not loop_bad,
		   "no transfer fires on arrival at any landing or the start cell (%d arrivals)"
		   % len(applied_arrivals_on(go, recs, start_area))
		   + ("" if not loop_bad else "; fires: %s" % loop_bad))
	if start_area is None or start_area not in go:
		checks.append({"id": "start-no-fire", "status": NOT_CLAIMED,
					   "detail": "start area %r is not among the areas the transitions use"
					   % (start_area,)})
	else:
		srow, scol, sface = go[start_area].entry_point(0)
		ok = not _arrival_one(go[start_area], start_area, scol, srow, sface, "start",
							  "start")["fires"]
		_check(checks, "start-no-fire", ok,
			   "entry 0 of area %d, (col %d, row %d) facing %s: no transfer fires on placement"
			   % (start_area, scol, srow, FACING_NAME[sface]))
	return checks


def applied_arrivals_on(go: dict, recs: list, start_area: Optional[int]) -> list:
	"""The arrival rows computed from the WRITTEN bytes (read back), not the in-memory ones."""
	plans = [{"id": x["id"], "dst_area": x["dst_area"], "landing_cell": x["landing_cell"],
			  "facing": x["facing"]} for x in recs]
	return _arrival_rows(go, plans, start_area)


def module_checks(recs: list) -> list:
	out = []
	for x in recs:
		ok = (pgm.area_for(x["por_from"]["geo"], x["por_from"]["block"]) == x["src_area"]
			  and pgm.area_for(x["por_to"]["geo"], x["por_to"]["block"]) == x["dst_area"])
		out.append({"id": "module-table-%s" % x["id"], "status": PASS if ok else FAIL,
					"detail": "area %d = GEO%d/%d, area %d = GEO%d/%d (por_game_module.MODULE_TABLE)"
					% (x["src_area"], x["por_from"]["geo"], x["por_from"]["block"],
					   x["dst_area"], x["por_to"]["geo"], x["por_to"]["block"])})
	return out


# --------------------------------------------------------------------------
# Loss report
# --------------------------------------------------------------------------

LOSS_GENERAL = [
	"Trigger geometry (hypothesis): PoR transfers when the party steps OFF the edge cell. FRUA "
	"hooks a cell and fires on ENTRY while facing the step direction. The party is moved one step "
	"early and never stands on the PoR edge cell. The engine was not run.",
	"Facing gate: the passage fires only when the party enters the hooked cell facing the step "
	"direction (condition type 8). A step onto the edge cell in another facing does nothing. "
	"Whether PoR refuses that too is not observed.",
	"Arrival text: the text the live run showed after each step (gateway, slums) is NOT written. "
	"The passage's ev[10] word is an arrival text id: boot.c l5676 reads it into a message buffer "
	"before the level load and shows it after landing (ev10nz). It is left at 0. The STRG table "
	"is not changed. Not reproduced.",
	"Confirm prompt: none (ev[7] bit5 clear). The live run showed no prompt, so this matches. "
	"set_passage drops ev[7] bit6 (invert answer, prompt only) and bit4 (0x10). For type 11, "
	"boot.c l5676/case 11 calls l40b4 when bit4 is set; what l40b4 does is not established, and "
	"bit4 is left 0.",
	"Picture (ev[6]) 0 and prompt text (ev[4]) 0: no picture or prompt was observed.",
	"Marker landing (ev[12] bit0) not used: direct landing (col, row) only. ev[12] bit2 (-4943) "
	"and bit3 (drow gear scan, boot.c l5676) are 0.",
	"Once-only is off: the passage fires on every entry. Repeated visits were not observed (one "
	"visit each way).",
	"One hook per cell: the source cell now carries the passage, so no message can share it. "
	"The gateway text sits on GEO3/0 (0,4), the landing of the east step, whose cell is "
	"the west-step source. It is not placed. por_game_module has no observed table for GEO3/0.",
	"Slums text: in the module the slums message sits on PoR cells x=15, y=0..3 (FRUA col 0..3, row 15)."
	" PoR (15,4), the arrival cell, carries none, so the return is not reproduced there.",
	"Other edge cells: only row 4 was walked. No other edge is claimed.",
	"Engine: nothing was loaded in OpenUA or an emulator. That the hook byte fires a passage, and "
	"that the arrival is the landing cell, is unverified. It rests on docs/por-frua-event-hook.md "
	"(E7) and the code paths named there.",
	"Fresh-entry conflict (unresolved): boot.c L4b56 runs the landing cell's event on fresh entry, "
	"while docs/geo-format.md says a passage does not fire on initial placement. The facing gate is "
	"safe under both readings: the start is facing W and the east passage wants E.",
	"Gate fall-through: boot.c l694e type 8 returns 'pass' when the play mode (-27990) is not 4. "
	"The mode is set to 4 for dungeon levels (>=5) at fresh entry (L4b0e), and areas 10 and 11 "
	"are dungeon levels, so the gate is live here. Other modes are not analysed.",
	"Coordinates: x -> FRUA row and y -> FRUA col is the one-route transpose fit "
	"(por_game_module docstring), not independently validated. The E = row + 1 reading is from "
	"docs/coord-audit.md and is not run.",
	"Walk-in: the approach edge bytes are read as open when zero. That wall id 0 is open is a "
	"hypothesis; the engine was not walked.",
]


def loss_lines(recs: list, trs_by_id: dict) -> list:
	out = []
	for x in recs:
		t = trs_by_id[x["id"]]
		out.append("Transition %s [%s]: PoR GEO%d/%d (x %d, y %d) step %s -> GEO%d/%d (x %d, y %d), "
				   "facing %s kept. FRUA: passage %d in area %d at (col %d, row %d), gate facing "
				   "%s, lands area %d at (col %d, row %d)."
				   % (x["id"], OBS_LABEL, x["por_from"]["geo"], x["por_from"]["block"],
					  x["por_from"]["cell"][0], x["por_from"]["cell"][1], x["step"],
					  x["por_to"]["geo"], x["por_to"]["block"], x["por_to"]["landing"][0],
					  x["por_to"]["landing"][1], x["facing_name"], x["index"], x["src_area"],
					  x["src_cell"][0], x["src_cell"][1], x["facing_name"], x["dst_area"],
					  x["landing_cell"][0], x["landing_cell"][1]))
		if x["observed_text"]:
			out.append("Observed text not reproduced (%s): %s" % (x["id"], t["observed_text"]))
		if x["replaced"]:
			r = x["replaced"]
			out.append("Replaced hook: message event %d no longer fires on source cell (col %d, "
					   "row %d). It still fires on its other cells." % (r["event"],
					   x["src_cell"][0], x["src_cell"][1]))
	return out + LOSS_GENERAL


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def _write_design(out_dir: Path, design: Path, new_geo: dict) -> dict:
	dst = out_dir / design.name
	dst.mkdir(parents=True, exist_ok=False)
	files = {}
	names = {geo_name(a).upper(): data for a, data in new_geo.items()}
	for f in sorted(design.iterdir()):
		if not f.is_file():
			continue
		data = names.get(f.name.upper(), None)
		(dst / f.name).write_bytes(data if data is not None else f.read_bytes())
	for f in sorted(dst.iterdir()):
		if f.is_file():
			files[f.name] = sha256_hex(f.read_bytes())
	return {"folder": str(dst), "files": files}  # folder: replaced by a relative path in run()


def run(design_dir, out_dir, *, manifest: Optional[Path] = None, start_area=None) -> dict:
	design = Path(design_dir)
	_need(design.is_dir(), "--design is not a folder: %s" % design)
	out = check_out(Path(out_dir), design)
	trs, man_src = load_manifest(manifest)
	evidence = resolve_evidence(trs)
	plans = plan_transitions(trs)
	areas = sorted({p["src_area"] for p in plans} | {p["dst_area"] for p in plans})
	src = {}
	for a in areas:
		path = design / geo_name(a)
		_need(path.is_file(), "the design has no %s" % geo_name(a))
		src[a] = path.read_bytes()
	start = pgm.START_AREA if start_area is None else start_area
	applied = apply_transitions(src, plans, start)
	again = apply_transitions(src, plans, start)
	repeat_ok = again["bytes"] == applied["bytes"]
	out_geo = {a: applied["bytes"].get(a, src[a]) for a in areas}
	checks = verify(src, out_geo, applied, start)
	checks.append({"id": "apply-repeat-identical", "status": PASS if repeat_ok else FAIL,
				   "detail": "a second apply from the same bytes gives identical GEO bytes"})
	checks.extend(module_checks(applied["records"]))
	out.mkdir(parents=True, exist_ok=True)
	written = _write_design(out, design, {a: out_geo[a] for a in areas})
	for a in areas:
		disk = (out / design.name / geo_name(a)).read_bytes()
		ok = disk == out_geo[a]
		checks.append({"id": "written-matches-verified-%d" % a,
					   "status": PASS if ok else FAIL,
					   "detail": "%s on disk equals the bytes verified" % geo_name(a)})
	other_ok = all(written["files"].get(f.name) == sha256_hex(f.read_bytes())
				   for f in design.iterdir()
				   if f.is_file() and f.name.upper() not in
				   {geo_name(a).upper() for a in areas})
	checks.append({"id": "other-files-copied", "status": PASS if other_ok else FAIL,
				   "detail": "every other design file copied byte for byte"})
	checks.append({"id": "evidence-present", "status": PASS,
				   "detail": "%d evidence files found and hashed" % len(evidence)})
	fails = [c["id"] for c in checks if c["status"] == FAIL]
	verdict = FAIL if fails else PASS
	trs_by_id = {t["id"]: t for t in trs}
	hooks_after = {}
	for a in areas:
		g = Geo.parse(out_geo[a])
		hooks_after[a] = sum(1 for c in range(g.width) for r in range(g.height)
							 if g.cell_special(c, r))
	written["folder"] = design.name          # the folder name only: the --out choice is not recorded
	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"playable": False, "mapping_label": MAPPING_LABEL, "verdict": verdict,
		"design": {"folder": _rel(design), "areas": areas,
				   "written": written,
				   "geo": {geo_name(a): {"sha256_before": sha256_hex(src[a]),
										 "sha256_after": sha256_hex(out_geo[a]),
										 "hooks_before": len(applied["hooks_before"].get(a, {})),
										 "hooks_after": hooks_after[a]} for a in areas}},
		"inputs": {"manifest": _rel(man_src) if manifest else man_src,
				   "transitions": len(trs),
				   "evidence": list(evidence.values()), "start_area": start},
		"gate": {"type": COND_FACING, "masks": {FACING_NAME[f]: FACING_BIT[f] for f in FACINGS},
				 "rule": "a passage fires on entry only while the party faces the step direction; "
						 "the arrival keeps the step facing, so a return passage never fires on "
						 "arrival"},
		"transitions": applied["records"],
		"arrivals": applied["arrivals"],
		"checks": checks,
		"loss_report": loss_lines(applied["records"], trs_by_id),
		"not_established": [
			"how a hook byte fires a passage in the running engine (boot.c E7 paths are read, not run)",
			"the trigger geometry: enter-from-inside facing the edge, not step-off",
			"the arrival text (ev[10]) and whether it would show",
			"whether PoR refuses a step onto the edge in any other facing",
			"repeated transfers and multi-step walks after arrival (only one visit each way)",
			"the x -> row, y -> col transpose, and E = row + 1",
			"the fresh-entry firing conflict between boot.c L4b56 and docs/geo-format.md",
		],
	}
	(out / OUT_JSON).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
	(out / OUT_MD).write_text(render_md(doc), encoding="utf-8")
	return doc


def render_md(doc: dict) -> str:
	L = []
	a = L.append
	a("# Transition events (T12.6b)")
	a("")
	a("Status: %s. Verdict: **%s**. `playable: false`. Nothing was run in OpenUA or an emulator."
	  % (STATUS, doc["verdict"]))
	a("")
	a("Design: `%s`, areas %s. Manifest: %s."
	  % (doc["design"]["folder"], ", ".join(str(x) for x in doc["design"]["areas"]),
		 doc["inputs"]["manifest"]))
	a("Mapping label: **%s**. The transition is observed; the event kind, gate and trigger "
	  "geometry are hypotheses." % doc["mapping_label"])
	a("")
	a("## Transitions")
	a("")
	a("| transition | PoR step | source (area, col, row) | hook | event | landing (area, col, row) | facing | gate |")
	a("|---|---|---|---:|---:|---|---|---|")
	for x in doc["transitions"]:
		a("| %s | GEO%d/%d (%d,%d) %s | (%d, %d, %d) | %d | %d | (%d, %d, %d) | %s | facing %s (mask 0x%02x) |"
		  % (x["id"], x["por_from"]["geo"], x["por_from"]["block"], x["por_from"]["cell"][0],
			 x["por_from"]["cell"][1], x["step"], x["src_area"], x["src_cell"][0],
			 x["src_cell"][1], x["hook"], x["index"], x["dst_area"], x["landing_cell"][0],
			 x["landing_cell"][1], x["facing_name"], x["facing_name"], x["gate"]["param"]))
	a("")
	a("## Arrivals (static, on the written bytes)")
	a("")
	a("| kind | what | area | cell (col, row) | facing | hook | fires | reason |")
	a("|---|---|---:|---|---|---:|---|---|")
	for r in doc["arrivals"]:
		a("| %s | %s | %d | (%d, %d) | %s | %s | %s | %s |"
		  % (r["kind"], r["what"], r["area"], r["cell"][0], r["cell"][1], r["facing_name"],
			 r["hook"] or "-", "yes" if r["fires"] else "no", r["reason"]))
	a("")
	a("## Checks")
	a("")
	a("| check | status | detail |")
	a("|---|---|---|")
	for c in doc["checks"]:
		a("| %s | %s | %s |" % (c["id"], c["status"], c["detail"]))
	a("")
	a("## Loss report")
	a("")
	for line in doc["loss_report"]:
		a("- " + line)
	a("")
	a("## Not established")
	a("")
	for line in doc["not_established"]:
		a("- " + line)
	a("")
	a("## Reproduce")
	a("")
	a("    python tools/por_transition_events.py --design <design folder> --out data/work/<new folder>")
	a("")
	return "\n".join(L)


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	ap.add_argument("--design", default=str(REPO / DESIGN_DEFAULT),
					help="folder holding GEO<area>.DAT (read only); default: the run-events design")
	ap.add_argument("--out", required=True, help="new or empty folder inside a data folder")
	ap.add_argument("--manifest", help="transition manifest JSON (default: built-in)")
	args = ap.parse_args(argv)
	try:
		doc = run(args.design, args.out,
				  manifest=Path(args.manifest) if args.manifest else None)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("transition events: %s  (verdict %s, playable false)" % (args.out, doc["verdict"]))
	for x in doc["transitions"]:
		print("  %s: passage %d in area %d hook %d at (col %d, row %d) -> area %d (col %d, row %d) facing %s"
			  % (x["id"], x["index"], x["src_area"], x["hook"], x["src_cell"][0],
				 x["src_cell"][1], x["dst_area"], x["landing_cell"][0], x["landing_cell"][1],
				 x["facing_name"]))
	for c in doc["checks"]:
		if c["status"] != PASS:
			print("  %s: %s - %s" % (c["id"], c["status"], c["detail"]))
	return 0 if doc["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
