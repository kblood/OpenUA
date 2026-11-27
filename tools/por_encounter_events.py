#!/usr/bin/env python3
"""Pool of Radiance encounters -> FRUA combat events on one FRUA design folder (T12.5).

Status: ENCOUNTER EVENT GENERATOR (combat events, observed; playable: false). Nothing
here runs OpenUA, the 68k engine or an emulator. `verdict: pass` means the structural
checks passed on the written bytes, and nothing more.

What it does
  Reads an encounter manifest (JSON; default: DEFAULT_MANIFEST below, the two fights the
  evidence shows) and adds one FRUA combat event per encounter to one area's GEO file:
    - the combat event (type 1, tools/geo.py set_combat): the monster groups from the
      manifest, text_id = the encounter's intro string (added to the STRG table only if
      the design does not already hold it), picture 0, condition "always", not once-only;
    - the cell hook (byte 4 of the cell = event index + 1). Walls, zone and flag bits of
      the cell are kept.
  A cell that already has a hook is refused, unless the encounter says
  "replaces_message_hook": true AND the hooked event is a one-line message whose text is
  the encounter's intro text. The message event itself is not touched: it stays in its
  slot and still fires on its other cells.

Inputs
  --design DIR   a folder holding GEO<area>.DAT: a tools/por_to_frua design, or an
                 existing design such as the one tools/por_observed_events.py writes.
                 Read only. Every other file in it is copied unchanged.
  --area N       the area, GEO<N:03d>.DAT (default 2; the whole-game module's area 10 is
                 GEO010.DAT).
  --pic-bindings F  OPTIONAL picture binding table (schema openua.pic-bindings; see
                 tools/gfx_pic_binding.py and docs/gfx-p1-converter-fixes.md). Default: none,
                 every combat picture stays 0 as before.
  --manifest F   an encounter manifest, schema openua.por-encounter-manifest (see
                 docs/por-encounter-events.md). Default: DEFAULT_MANIFEST.
  --install DIR  optional. The FRUA install folder holding DISK2/MONST.GLB, read only,
                 to resolve each monster id to its name. Default: the OPENUA_FRUA_DOS
                 folder if that variable is set. Without a bank the names are
                 `not-claimed` (not verified); a design's own MONSTnnn.DAT is used first.
  --out DIR      new or empty folder, inside a folder named `data`, and not inside the
                 design folder or the install. Written: OUT/<design folder>/ (the copy
                 with the changed GEO file), OUT/encounter-events.json and
                 OUT/encounter-events.md.

Coordinates
  A PoR cell (x, y) is placed at FRUA cell (col = y, row = x), as tools/por_text_event
  and tools/por_observed_events place cells. That is the one-route transpose fit, not an
  independent check.

Labels
  Every monster count carries count_label: "observed-lower-bound" (seen on screen, the
  real number may be higher) or "hypothesis" (inferred from text, not seen). Every
  encounter is labelled "hypothesis". Nothing here is a decoded game rule.

Exit codes: 0 pass, 1 a check failed (output still written), 2 refused (nothing written).
"""
import argparse
import copy
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
if str(TOOLS) not in sys.path:
	sys.path.insert(0, str(TOOLS))

from geo import ART_PIC_BIT, Geo, GeoError, MAX_EVENTS, STRG_MAX_STR  # noqa: E402
import gfx_pic_binding as gpb  # noqa: E402
import por_frua_event_census as ec  # noqa: E402

SCHEMA = "openua.por-encounter-events"
SCHEMA_VERSION = 1
TOOL = "tools/por_encounter_events.py"
STATUS = "ENCOUNTER EVENT GENERATOR (combat events, observed; playable: false)"
MANIFEST_SCHEMA = "openua.por-encounter-manifest"
MANIFEST_VERSION = 1
DATA_DIR_NAME = "data"
OUT_JSON = "encounter-events.json"
OUT_MD = "encounter-events.md"
ENCOUNTER_LABEL = "hypothesis"
COUNT_LABELS = ("observed-lower-bound", "hypothesis")
EVIDENCE_ROLES = ("supports", "checked-no-monsters")
FACINGS = (0, 2, 4, 6)                  # N, E, S, W (as tools/por_to_frua.py)
INTRO_MAX = 337                         # FRUA string limit (see docs/por-observed-events.md)
MONSTER_MAX_GROUP = 31                  # count field is 5 bits (geo.set_combat)
MAX_GROUPS = 6
ENV_INSTALL = ec.ENV_INSTALL            # OPENUA_FRUA_DOS: the FRUA install folder
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

PASS = "pass"
FAIL = "fail"
NOT_CLAIMED = "not-claimed"

ENC_REQUIRED = ("id", "por_cell", "facing", "plane2_value", "intro_text", "monsters",
				"count_label", "count_basis", "evidence", "replaces_message_hook", "label")
ENC_KEYS = set(ENC_REQUIRED)
# T12.21: an encounter may hook further PoR cells of the same fight (one combat event, one hook byte
# on each cell). Only the slice manifest uses it; the default manifest does not.
ENC_OPTIONAL = ("also_por_cells",)
ENC_ALL_KEYS = ENC_KEYS | set(ENC_OPTIONAL)
MON_KEYS = {"id", "name", "count"}
EV_KEYS = {"path", "role", "label"}
TOP_KEYS = {"schema", "schema_version", "encounters"}

# The default manifest: only what the evidence shows. Read the notes in
# docs/por-encounter-events.md before changing a count.
DEFAULT_MANIFEST = {
	"schema": MANIFEST_SCHEMA,
	"schema_version": MANIFEST_VERSION,
	"encounters": [
		{
			"id": "orc-129-11-0",
			"por_cell": [11, 0],
			"facing": 0,
			"plane2_value": 129,
			"intro_text": "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.",
			"monsters": [{"id": 3, "name": "ORC", "count": 4}],
			"count_label": "observed-lower-bound",
			"count_basis": "4 red monster sprites on the combat battlefield in one frame "
						   "(ev-t228p abnormal-01-after-e3.png); the same 4 in ev-t228q "
						   "cell001-after-keys.png and abnormal-01-after-e1.png. A sprite "
						   "count only: the screen gives no monster name and no group size.",
			"evidence": [
				{"path": "data/work/por-text/ev-t228p/shots/abnormal-01-after-e3.png",
				 "role": "supports",
				 "label": "combat battlefield (MOVE bar): 4 monster sprites, 6 party sprites"},
				{"path": "data/work/por-text/ev-t228q/shots/cell001-after-keys.png",
				 "role": "supports",
				 "label": "same battlefield, same 4 monster sprites"},
				{"path": "data/work/por-text/ev-t228q/shots/abnormal-01-after-e1.png",
				 "role": "supports",
				 "label": "same battlefield, same 4 monster sprites"},
			],
			"replaces_message_hook": True,
			"label": ENCOUNTER_LABEL,
		},
		{
			"id": "kobold-134-7-0",
			"por_cell": [7, 0],
			"facing": 0,
			"plane2_value": 134,
			"intro_text": "YOU INTERRUPT SOME FEEDING KOBOLDS.",
			"monsters": [{"id": 1, "name": "KOBOLD", "count": 12}],
			"count_label": "observed-lower-bound",
			"count_basis": "12 identical red monster sprites on the combat battlefield "
						   "(ev-full2 abnormal-01-after-e3.png; the other five after-key "
						   "shots are byte-identical). One more sprite with different "
						   "colours and a shield is not counted: its type is not "
						   "established. A sprite count only; the name comes from the "
						   "intro text and the monster picture.",
			"evidence": [
				{"path": "data/work/por-survey/ev-full2/shots/abnormal-01-after-e3.png",
				 "role": "supports",
				 "label": "combat battlefield (MOVE bar): 12 red sprites plus 1 of other "
						  "colours, 6 party sprites"},
				{"path": "data/work/por-survey/ev-full2/shots/cell001-after.png",
				 "role": "supports",
				 "label": "first step onto (7,0) facing N: monster picture of a "
						  "dog-headed creature in the view window"},
				{"path": "docs/por-conversion-plan.md",
				 "role": "supports",
				 "label": "note (T3.1a, 2026-11-20): cell (7,0) facing N, value 134, a "
						  "kobold combat with a monster picture"},
			],
			"replaces_message_hook": True,
			"label": ENCOUNTER_LABEL,
		},
	],
}


def _slice_manifest() -> dict:
	"""The slice's manifest (T12.21, from the continuous walk on the original; docs/por-route-live.md).
	It differs from DEFAULT_MANIFEST in one encounter: the orc fight is hooked on every value-129 cell
	of area 10. The walk entered (13,1) first and the combat screen opened there (observed). The other
	five value-129 cells are a HYPOTHESIS: the same value carries the same message. The kobold fight
	(PoR (7,0)) is unchanged."""
	man = copy.deepcopy(DEFAULT_MANIFEST)
	orc = next(e for e in man["encounters"] if e["id"] == "orc-129-11-0")
	orc["id"] = "orc-129"
	orc["por_cell"] = [13, 1]
	orc["also_por_cells"] = [[11, 0], [12, 0], [13, 0], [11, 1], [12, 1]]
	orc["evidence"] = orc["evidence"] + [
		{"path": "data/work/por-route-live/run1/s082-up.png", "role": "supports",
		 "label": "continuous walk: value 129 text on entering PoR (13,1) (T12.16)"},
		{"path": "data/work/por-route-live/run1/s083-enter.png", "role": "supports",
		 "label": "continuous walk: combat screen after the dismiss key at (13,1) (T12.16)"},
	]
	return man


SLICE_MANIFEST = _slice_manifest()


class Refusal(Exception):
	"""A named refusal. Nothing is written when it is raised."""


def sha256_hex(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _is_int(x) -> bool:
	return isinstance(x, int) and not isinstance(x, bool)


def _is_cell(c) -> bool:
	return isinstance(c, list) and len(c) == 2 and all(_is_int(v) and 0 <= v <= 255 for v in c)


def encounter_cells(e: dict) -> list:
	"""The PoR cells of one encounter: por_cell first, then also_por_cells (T12.21), in order."""
	return [list(e["por_cell"])] + [list(c) for c in e.get("also_por_cells", [])]


def _need(cond: bool, msg: str) -> None:
	if not cond:
		raise Refusal(msg)


def _alphabet_ok(text: str) -> bool:
	"""The STRG 6-bit alphabet: space through underscore (ASCII 32..95); lowercase folds."""
	return all(32 <= (ord(c.upper()) if c.islower() else ord(c)) <= 95 for c in text)


# --------------------------------------------------------------------------
# Manifest
# --------------------------------------------------------------------------

def validate_manifest(man) -> list:
	"""Check a manifest. Returns its encounters. Raises Refusal naming the problem."""
	_need(isinstance(man, dict), "manifest must be a JSON object")
	_need(set(man) <= TOP_KEYS, "manifest has unknown keys: %s" % sorted(set(man) - TOP_KEYS))
	_need(man.get("schema") == MANIFEST_SCHEMA,
		  "manifest schema is %r, not %r" % (man.get("schema"), MANIFEST_SCHEMA))
	_need(man.get("schema_version") == MANIFEST_VERSION, "manifest schema_version must be %d"
		  % MANIFEST_VERSION)
	encs = man.get("encounters")
	_need(isinstance(encs, list) and encs, "manifest needs a non-empty 'encounters' list")
	ids, cells = set(), set()
	for i, e in enumerate(encs):
		w = "encounter %d" % i
		_need(isinstance(e, dict), "%s must be an object" % w)
		_need(ENC_KEYS <= set(e) <= ENC_ALL_KEYS,
			  "%s keys must be exactly %s, plus any of %s (found %s)"
			  % (w, sorted(ENC_KEYS), list(ENC_OPTIONAL), sorted(e)))
		eid = e["id"]
		_need(isinstance(eid, str) and ID_RE.match(eid), "%s: id must be lower-case words"
			  " joined by '-' (got %r)" % (w, eid))
		_need(eid not in ids, "%s: duplicate id %r" % (w, eid))
		ids.add(eid)
		w = "encounter %r" % eid
		pc = e["por_cell"]
		_need(_is_cell(pc), "%s: por_cell must be [x, y] with 0..255 (got %r)" % (w, pc))
		also = e.get("also_por_cells", [])
		_need(isinstance(also, list) and all(_is_cell(c) for c in also),
			  "%s: also_por_cells must be a list of [x, y] with 0..255 (got %r)" % (w, also))
		every = encounter_cells(e)
		_need(len({tuple(c) for c in every}) == len(every),
			  "%s: a PoR cell is listed twice" % w)
		for c in every:
			_need(tuple(c) not in cells, "%s: PoR cell %r is used by another encounter"
				  % (w, c))
			cells.add(tuple(c))
		_need(_is_int(e["facing"]) and e["facing"] in FACINGS,
			  "%s: facing must be one of %s" % (w, FACINGS))
		pv = e["plane2_value"]
		_need(_is_int(pv) and 1 <= pv <= 255, "%s: plane2_value must be 1..255" % w)
		intro = e["intro_text"]
		_need(isinstance(intro, str) and intro.strip() != "", "%s: intro_text is empty" % w)
		_need(len(intro) <= INTRO_MAX, "%s: intro_text is %d characters (limit %d)"
			  % (w, len(intro), INTRO_MAX))
		_need(_alphabet_ok(intro), "%s: intro_text has characters outside the STRG "
			  "alphabet" % w)
		mons = e["monsters"]
		_need(isinstance(mons, list) and 1 <= len(mons) <= MAX_GROUPS,
			  "%s: monsters must be a list of 1..%d groups" % (w, MAX_GROUPS))
		for m in mons:
			_need(isinstance(m, dict) and set(m) == MON_KEYS,
				  "%s: each monster needs exactly %s" % (w, sorted(MON_KEYS)))
			_need(_is_int(m["id"]) and 1 <= m["id"] <= 255,
				  "%s: monster id must be 1..255 (got %r)" % (w, m["id"]))
			_need(isinstance(m["name"], str) and m["name"].strip() != "",
				  "%s: monster %r has no name" % (w, m["id"]))
			_need(_is_int(m["count"]) and 1 <= m["count"] <= MONSTER_MAX_GROUP,
				  "%s: monster %r count must be 1..%d (got %r)"
				  % (w, m["id"], MONSTER_MAX_GROUP, m["count"]))
		_need(e["count_label"] in COUNT_LABELS, "%s: count_label must be one of %s"
			  % (w, COUNT_LABELS))
		_need(isinstance(e["count_basis"], str) and e["count_basis"].strip() != "",
			  "%s: count_basis is empty" % w)
		ev = e["evidence"]
		_need(isinstance(ev, list) and ev, "%s: evidence must be a non-empty list" % w)
		for x in ev:
			_need(isinstance(x, dict) and set(x) == EV_KEYS,
				  "%s: each evidence item needs exactly %s" % (w, sorted(EV_KEYS)))
			_need(x["role"] in EVIDENCE_ROLES, "%s: evidence role must be one of %s"
				  % (w, EVIDENCE_ROLES))
			_need(isinstance(x["path"], str) and x["path"], "%s: evidence path is empty" % w)
		_need(isinstance(e["replaces_message_hook"], bool),
			  "%s: replaces_message_hook must be true or false" % w)
		_need(e["label"] == ENCOUNTER_LABEL, "%s: label must be %r" % (w, ENCOUNTER_LABEL))
	return encs


def load_manifest(path: Optional[Path], doc: Optional[dict] = None):
	"""(encounters, source label). The default manifest when no path is given; `doc` (an in-code
	manifest such as SLICE_MANIFEST) is used instead of the default when given."""
	if path is None and doc is not None:
		return validate_manifest(doc), "built-in %s" % ("SLICE_MANIFEST" if doc is SLICE_MANIFEST
													   else "manifest")
	if path is None:
		return validate_manifest(DEFAULT_MANIFEST), "built-in DEFAULT_MANIFEST"
	p = Path(path)
	_need(p.is_file(), "--manifest is not a file: %s" % p)
	try:
		man = json.loads(p.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--manifest is not readable JSON: %s" % exc)
	return validate_manifest(man), str(p)


def resolve_evidence(encs: list) -> dict:
	"""path -> {path, sha256, exists}. A missing evidence file is a refusal."""
	out = {}
	for e in encs:
		for x in e["evidence"]:
			p = Path(x["path"])
			full = p if p.is_absolute() else REPO / p
			_need(full.is_file(), "encounter %r: evidence file not found: %s"
				  % (e["id"], x["path"]))
			out[x["path"]] = {"path": x["path"], "sha256": sha256_hex(full.read_bytes())}
	return out


# --------------------------------------------------------------------------
# Folders
# --------------------------------------------------------------------------

def check_out(out: Path, design: Path, install: Optional[Path]) -> Path:
	"""New or empty, inside a folder named `data`, not inside the design or the install."""
	resolved = Path(out).resolve()
	if resolved == design.resolve() or resolved.is_relative_to(design.resolve()):
		raise Refusal("--out must not be inside the design folder")
	if install is not None:
		inst = install.resolve()
		if resolved == inst or resolved.is_relative_to(inst):
			raise Refusal("--out must not be inside the install folder")
	if Path(out).exists():
		_need(Path(out).is_dir(), "--out exists and is not a folder")
		_need(not any(Path(out).iterdir()), "--out is not empty; choose a new or empty folder")
	_need(DATA_DIR_NAME in [p.name for p in resolved.parents],
		  "--out must lie inside a folder named %r (git-ignored)" % DATA_DIR_NAME)
	return resolved


# --------------------------------------------------------------------------
# Monsters (design MONSTnnn.DAT first, then the install's MONST.GLB; read only)
# --------------------------------------------------------------------------

def resolve_monsters(encs: list, design: Path, install: Optional[Path]) -> dict:
	"""id -> row. A name that is in the bank but differs from the manifest is a refusal;
	a missing bank leaves the name `not-claimed`."""
	design_mon = ec.load_design_monsters(str(design))
	root, root_path = None, None
	if install is not None:
		bank = install / ec.ROOT_MONST_REL
		_need(bank.is_file(), "no %s under --install %s" % (ec.ROOT_MONST_REL, install))
		try:
			root = ec.load_root_monsters(str(bank))
		except ValueError as exc:
			raise Refusal(str(exc))
		root_path = str(bank)
	rows = {}
	for e in encs:
		for m in e["monsters"]:
			mid = m["id"]
			src, name = ec.resolve_monster(mid, design_mon, root)
			if src.startswith("UNRESOLVED") and root is None:
				status, detail = NOT_CLAIMED, "no MONST.GLB given and not in the design"
			elif src.startswith("UNRESOLVED"):
				raise Refusal("monster id %d (%s) does not resolve in the design or in %s"
							  % (mid, m["name"], root_path))
			elif name is None:
				status, detail = NOT_CLAIMED, "%s has no readable name" % src
			elif name.upper() != m["name"].upper():
				raise Refusal("monster id %d is %r in %s, the manifest says %r"
							  % (mid, name, src, m["name"]))
			else:
				status, detail = PASS, "%s is %r" % (src, name)
			rows[mid] = {"id": mid, "manifest_name": m["name"], "resolved_name": name,
						 "source": src, "status": status, "detail": detail}
	return {"bank": root_path, "design_monsters": sorted(design_mon), "rows": rows}


# --------------------------------------------------------------------------
# Applying the encounters (pure: bytes in, bytes out)
# --------------------------------------------------------------------------

def _cell_of(por_cell) -> tuple:
	"""PoR (x, y) -> FRUA (col, row) = (y, x)."""
	x, y = por_cell
	return y, x


def apply_encounters(geo_bytes: bytes, encs: list, pic_table: Optional[dict] = None) -> dict:
	"""Add the combat events and hooks. Refuses before anything is changed in the output.
	pic_table: None (default: every picture 0, as before) or a parsed tools/gfx_pic_binding.py
	table; an encounter whose id or new event slot it names gets that picture (byte 6, byte 7 bit 7)."""
	try:
		g = Geo.parse(geo_bytes)
	except GeoError as exc:
		raise Refusal("the GEO file does not parse: %s" % exc)
	strings0 = g.strg_read()
	strings = list(strings0)
	hooks_before = {}
	for c in range(g.width):
		for r in range(g.height):
			s = g.cell_special(c, r)
			if s:
				hooks_before[(c, r)] = s
	records = []
	added_slots = []
	for e in encs:
		w = "encounter %r" % e["id"]
		cells = encounter_cells(e)          # the PoR cells, por_cell first (T12.21)
		replaced_hooks = []
		for por_cell in cells:
			col, row = _cell_of(por_cell)
			_need(col < g.width and row < g.height,
				  "%s: PoR cell %r is FRUA (col %d, row %d), off the %dx%d grid"
				  % (w, por_cell, col, row, g.width, g.height))
			s = g.cell_special(col, row)
			if not s:
				continue
			old = s - 1
			info = g.event_info(old) if old < MAX_EVENTS else None
			_need(info is not None and info["type"] == 2,
				  "%s: cell (col %d, row %d) is hooked by event %d, which is not a one-line "
				  "message (type 2); refused" % (w, col, row, old))
			lines = g.message(old)["lines"]
			_need(len(lines) == 1 and strings[lines[0] - 1] == e["intro_text"].upper(),
				  "%s: cell (col %d, row %d) is hooked by event %d whose text is not the intro "
				  "text; refused" % (w, col, row, old))
			_need(e["replaces_message_hook"],
				  "%s: cell (col %d, row %d) already hooks event %d; set "
				  "replaces_message_hook to true to replace that hook" % (w, col, row, old))
			replaced_hooks.append({"por_cell": list(por_cell), "frua_cell": [col, row],
								   "event": old, "special_before": s, "text_id": lines[0]})
		text = e["intro_text"].upper()
		if text in strings:
			tid = strings.index(text) + 1
			added = False
		else:
			free_s = [i for i, t in enumerate(strings) if not t]
			_need(bool(free_s), "%s: no free string slot (%d per area)" % (w, STRG_MAX_STR))
			slot = free_s[0]
			strings[slot] = text
			tid = slot + 1
			added = True
			added_slots.append(slot)
		free_e = [i for i in range(MAX_EVENTS) if not any(g.event(i))]
		_need(bool(free_e), "%s: no free event slot (%d per area)" % (w, MAX_EVENTS))
		idx = free_e[0]
		groups = [(m["id"], m["count"]) for m in e["monsters"]]
		try:
			res = gpb.resolve(pic_table, encounter=e["id"], event=idx)
		except gpb.Refusal as exc:
			raise Refusal("%s: %s" % (w, exc))
		pic = res["pic"]
		g.set_combat(idx, groups, text_id=tid, picture=pic, random=False)
		frua_cells = []
		for por_cell in cells:           # one combat event, one hook byte (index + 1) per cell
			col, row = _cell_of(por_cell)
			c6 = g.cell(col, row)
			g.set_cell(col, row, walls=tuple(c6[0:4]), special=idx + 1,
					   zone=g.cell_zone(col, row), flags=c6[5])
			frua_cells.append([col, row])
		col, row = frua_cells[0]
		records.append({"id": e["id"], "index": idx, "groups": groups, "text_id": tid,
						"string_added": added, "string_slot": tid - 1,
						"por_cell": e["por_cell"], "frua_cell": [col, row],
						"por_cells": cells, "frua_cells": frua_cells,
						"facing": e["facing"], "plane2_value": e["plane2_value"],
						"intro_text": e["intro_text"], "count_label": e["count_label"],
						"monsters": [{"id": m["id"], "name": m["name"], "count": m["count"]}
									 for m in e["monsters"]],
						"hook": idx + 1,
						"picture": pic, "picture_binding": res["binding"],
						"replaced": replaced_hooks[0] if replaced_hooks else None,
						"replaced_hooks": replaced_hooks})
	# Cells still hooked by each replaced message event, after every encounter is written.
	replaced_events = {h["event"] for r in records for h in r["replaced_hooks"]}
	still = {ev: sum(1 for c in range(g.width) for r in range(g.height)
					 if g.cell_special(c, r) == ev + 1) for ev in sorted(replaced_events)}
	if strings != strings0:
		try:
			g.strg_write(strings)
		except GeoError as exc:
			raise Refusal("the intro text does not fit the string table: %s" % exc)
	out = g.build()
	return {"bytes": out, "records": records, "hooks_before": hooks_before,
			"strings_before": strings0, "strings_after": strings, "added_slots": added_slots,
			"still_hooked": still}


# --------------------------------------------------------------------------
# Checks on the written bytes (read back; nothing here writes)
# --------------------------------------------------------------------------

def _check(checks: list, cid: str, ok: bool, detail: str) -> None:
	checks.append({"id": cid, "status": PASS if ok else FAIL, "detail": detail})


def verify(src: bytes, out: bytes, applied: dict, monsters: dict, intro_by_id: dict) -> list:
	checks = []
	gs = Geo.parse(src)
	go = Geo.parse(out)
	recs = applied["records"]
	new_idx = {r["index"] for r in recs}
	_check(checks, "geo-parses", True, "output GEO parses (%d bytes)" % len(out))
	_check(checks, "hdr-unchanged", gs.hdr == go.hdr, "HDR (size, entries, version) identical")
	walls_bad = []
	for c in range(gs.width):
		for r in range(gs.height):
			a, b = gs.cell(c, r), go.cell(c, r)
			if a[0:4] != b[0:4] or a[5] != b[5]:
				walls_bad.append((c, r))
	_check(checks, "walls-unchanged", not walls_bad,
		   "walls, zone and flags of all %d cells identical%s"
		   % (gs.width * gs.height, "" if not walls_bad else "; changed: %s" % walls_bad[:8]))
	changed = {(c, r) for c in range(gs.width) for r in range(gs.height)
			   if gs.cell_special(c, r) != go.cell_special(c, r)}
	expect = {tuple(c) for x in recs for c in x["frua_cells"]}
	_check(checks, "hooks-exact", changed == expect,
		   "cells whose hook byte changed: %d (expected %d, the encounter cells)"
		   % (len(changed), len(expect)))
	hook_bad = sorted({x["id"] for x in recs
					   if any(go.cell_special(*c) != x["hook"] for c in x["frua_cells"])
					   or go.event_info(x["index"]) is None
					   or go.event_info(x["index"])["type"] != 1})
	_check(checks, "hooks-read-back", not hook_bad,
		   "each encounter cell reads back its combat event (type 1)"
		   + ("" if not hook_bad else "; failed: %s" % hook_bad))
	ev_bad = []
	for i in range(MAX_EVENTS):
		if i in new_idx:
			if any(gs.event(i)) or not any(go.event(i)):
				ev_bad.append(i)
		elif go.event(i) != gs.event(i):
			ev_bad.append(i)
	_check(checks, "events-preserved", not ev_bad,
		   "every existing event slot byte-identical; new slots %s were empty before"
		   % sorted(new_idx) + ("" if not ev_bad else "; changed: %s" % ev_bad))
	cb_bad = []
	for x in recs:
		cb = go.combat(x["index"])
		pic = x.get("picture", 0)
		art = go.event(x["index"])[7]
		if (cb["groups"] != x["groups"] or cb["text_id"] != x["text_id"]
				or cb["random"] or cb["picture"] != pic
				or art != (ART_PIC_BIT if pic else 0)):
			cb_bad.append(x["id"])
	_check(checks, "combat-readback", not cb_bad,
		   "groups, text_id, picture and type read back from the combat events"
		   + ("" if not cb_bad else "; failed: %s" % cb_bad))
	strings_src = applied["strings_before"]
	strings_out = go.strg_read()
	str_bad = [i for i in range(STRG_MAX_STR) if i not in applied["added_slots"]
			   and strings_out[i] != strings_src[i]]
	_check(checks, "strg-preserved", not str_bad,
		   "string slots other than the added ones identical (%d added)"
		   % len(applied["added_slots"]) + ("" if not str_bad else "; changed: %s" % str_bad[:8]))
	intro_bad = [x["id"] for x in recs
				 if strings_out[x["text_id"] - 1] != intro_by_id[x["id"]]]
	_check(checks, "intro-text-readback", not intro_bad,
		   "each combat event's text_id reads back the intro text (%d events)" % len(recs)
		   + ("" if not intro_bad else "; failed: %s" % intro_bad))
	rep_bad = []
	for x in recs:
		for h in x["replaced_hooks"]:
			old = h["event"]
			info = go.event_info(old)
			same = gs.event(old) == go.event(old) and info is not None and info["type"] == 2
			if not same and x["id"] not in rep_bad:
				rep_bad.append(x["id"])
	_check(checks, "replaced-message-kept", not rep_bad,
		   "each replaced message event is byte-identical and still a message"
		   + ("" if not rep_bad else "; failed: %s" % rep_bad))
	used = sum(1 for i in range(MAX_EVENTS) if any(go.event(i)))
	_check(checks, "event-cap", used <= MAX_EVENTS, "%d of %d event slots used"
		   % (used, MAX_EVENTS))
	for mid, row in sorted(monsters["rows"].items()):
		if row["status"] == PASS:
			_check(checks, "monster-%d-resolves" % mid, True, row["detail"])
		else:
			checks.append({"id": "monster-%d-resolves" % mid, "status": NOT_CLAIMED,
						   "detail": row["detail"]})
	return checks


# --------------------------------------------------------------------------
# Loss report
# --------------------------------------------------------------------------

LOSS_GENERAL = [
	"Monster stats: a FRUA combat takes each monster's record from MONST.GLB or the "
	"design's MONSTnnn.DAT. PoR's own stats (HP, AC, attacks, the monster picture) are "
	"not compared, so the fight can differ.",
	"Group size: the count is the manifest's count, labelled per encounter (observed "
	"lower bound or hypothesis). A larger PoR group is not reproduced.",
	"Positions and formation: no placement is written; FRUA chooses where the monsters stand.",
	"Surprise, range and config: the count-byte flag bits and combat byte 7 are written as 0 "
	"(geo.set_combat). Whether PoR's surprise or ambush rules apply here is not established.",
	"Picture: picture = 0, so no monster picture is bound to the event.",
	"Intro text: text_id is the observed string. Whether the FRUA combat screen shows that "
	"text before the fight is not verified.",
	"Treasure and experience: none written. The combat event has no treasure fields.",
	"Once-only and repeat: once-only is off and the condition is 'always', so the event fires "
	"on every entry. PoR's once-only or repeat behaviour for the cell is unverified.",
	"Facing: the combat event has no facing field. The facing in the manifest is a record, "
	"not an input to the event.",
	"Engine: nothing was loaded in OpenUA or an emulator. That a hook byte of event index + 1 "
	"fires a combat event, and that FRUA combat runs these bytes, is unverified "
	"(docs/por-observed-events.md, Doubts 1 and 4).",
	"Random encounters: observed on plane-2 value 0 cells (goblins, kobolds); not converted; "
	"trigger, odds and monster lists not established (docs/por-route-live.md).",
]


def loss_lines(encs: list, records: list, monsters: dict, still: Optional[dict] = None) -> list:
	"""still: {replaced event: cells it still hooks after the run} (apply_encounters)."""
	out = []
	by_id = {e["id"]: e for e in encs}
	still = still or {}
	for x in records:
		e = by_id[x["id"]]
		cnt = ", ".join("%d x %s (id %d)" % (m["count"], m["name"], m["id"])
						for m in e["monsters"])
		cells = " and ".join("(x %d, y %d)" % (c[0], c[1]) for c in x["por_cells"])
		out.append("Encounter %s [%s]: PoR cell%s %s facing %d, value %d: %s. %s"
				   % (x["id"], e["count_label"], "" if len(x["por_cells"]) == 1 else "s",
					  cells, e["facing"], e["plane2_value"], cnt, e["count_basis"]))
		for r in x["replaced_hooks"]:
			left = still.get(r["event"], 0)
			out.append("Replaced hook: message event %d (the intro text) no longer fires on "
					   "cell (col %d, row %d). %s"
					   % (r["event"], r["frua_cell"][0], r["frua_cell"][1],
						  ("It still fires on %d other cell(s)." % left) if left
						  else "It fires on no cell now."))
		if len(x["por_cells"]) > 1:
			out.append("One combat event on %d cells. The first cell (x %d, y %d) is the observed "
					   "one; the other %d are a hypothesis: the same fight on each cell of value %d."
					   % (len(x["por_cells"]), x["por_cells"][0][0], x["por_cells"][0][1],
						  len(x["por_cells"]) - 1, x["plane2_value"]))
			out.append("Repeated fights: the event fires on each of its %d cells on every entry. "
					   "PoR's behaviour after the first fight is not established. The once-only bit "
					   "is left off: its meaning is not evidenced in docs/por-frua-event-examples.md "
					   "or src/engine."
					   % len(x["por_cells"]))
		if x["id"].startswith("kobold"):
			out.append("Not reproduced: one sprite of other colours in the kept battlefield "
					   "shot (type not established) is left out of the group.")
		if any(monsters["rows"][m["id"]]["status"] != PASS for m in e["monsters"]):
			out.append("Monster names not verified: no MONST.GLB given, or not in the design.")
	gen = list(LOSS_GENERAL)
	bound = [x for x in records if x.get("picture")]
	if bound:
		k = [i for i, line in enumerate(gen) if line.startswith("Picture: picture = 0")][0]
		gen[k:k + 1] = ["Picture: %d encounter(s) bound to a PIC id by --pic-bindings: %s. The PIC arm "
						"draws the picture; that it is the PoR monster in the PoR palette is not "
						"checked here (see the stock-id and per-id-file warnings)."
						% (len(bound), ", ".join("%s -> %d" % (x["id"], x["picture"]) for x in bound))]
	return out + gen


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def _write_design(out_dir: Path, design: Path, geo_name: str, new_geo: bytes) -> dict:
	dst = out_dir / design.name
	dst.mkdir(parents=True, exist_ok=False)
	files = {}
	for f in sorted(design.iterdir()):
		if not f.is_file():
			continue
		data = new_geo if f.name.upper() == geo_name.upper() else f.read_bytes()
		(dst / f.name).write_bytes(data)
	for f in sorted(dst.iterdir()):
		if f.is_file():
			files[f.name] = sha256_hex(f.read_bytes())
	return {"folder": str(dst), "files": files}


def run(design_dir, out_dir, *, area: int = 2, manifest: Optional[Path] = None,
		install=None, manifest_doc: Optional[dict] = None, pic_bindings=None) -> dict:
	"""manifest: a JSON file; manifest_doc: an in-code manifest (SLICE_MANIFEST for the slice).
	With neither, DEFAULT_MANIFEST is used (the standalone run, unchanged).
	pic_bindings: None (default: no picture) or a tools/gfx_pic_binding.py table path/parsed table."""
	try:
		pic_table = gpb.coerce(pic_bindings)
	except gpb.Refusal as exc:
		raise Refusal(str(exc))
	design = Path(design_dir)
	_need(design.is_dir(), "--design is not a folder: %s" % design)
	_need(_is_int(area) and 0 <= area <= 255, "--area must be 0..255")
	geo_name = "GEO%03d.DAT" % area
	geo_path = design / geo_name
	_need(geo_path.is_file(), "the design has no %s" % geo_name)
	inst = Path(install) if install else None
	if inst is not None:
		_need(inst.is_dir(), "--install is not a folder: %s" % inst)
	out = check_out(Path(out_dir), design, inst)
	encs, man_src = load_manifest(manifest, manifest_doc)
	evidence = resolve_evidence(encs)
	monsters = resolve_monsters(encs, design, inst)
	src = geo_path.read_bytes()
	applied = apply_encounters(src, encs, pic_table)
	intro_by_id = {e["id"]: e["intro_text"].upper() for e in encs}
	checks = verify(src, applied["bytes"], applied, monsters, intro_by_id)
	out.mkdir(parents=True, exist_ok=True)
	written = _write_design(out, design, geo_name, applied["bytes"])
	# Read back from disk and compare with what was verified.
	disk = (out / design.name / geo_name).read_bytes()
	checks.append({"id": "written-matches-verified", "status": PASS if disk == applied["bytes"]
				   else FAIL, "detail": "GEO on disk equals the bytes verified"})
	other_ok = all(written["files"].get(f.name) == sha256_hex(f.read_bytes())
				   for f in design.iterdir() if f.is_file() and f.name.upper() != geo_name.upper())
	checks.append({"id": "other-files-copied", "status": PASS if other_ok else FAIL,
				   "detail": "every other design file copied byte for byte"})
	checks.append({"id": "evidence-present", "status": PASS,
				   "detail": "%d evidence files found and hashed" % len(evidence)})
	fails = [c["id"] for c in checks if c["status"] == FAIL]
	verdict = FAIL if fails else PASS
	pic_report = None
	if pic_table is not None:
		used = [{"event": x["index"], "pic": x["picture"], "binding": x["picture_binding"]}
				for x in applied["records"] if x["picture"]]
		pic_report = gpb.check_bindings(
			pic_table, used, stock=gpb.stock_pic_ids(gpb.stock_install_from_env(inst)),
			stock_note=("no FRUA install given (--install or OPENUA_FRUA_DOS)"
						if gpb.stock_install_from_env(inst) is None else
						"no DISK2 masters under the FRUA install"),
			design_names=[f.name for f in design.iterdir() if f.is_file()])
	gnew = Geo.parse(applied["bytes"])
	hooks_after = sum(1 for c in range(gnew.width) for r in range(gnew.height)
					  if gnew.cell_special(c, r))
	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"playable": False, "label": ENCOUNTER_LABEL, "verdict": verdict,
		"design": {"folder": str(design), "geo_file": geo_name,
				   "geo_sha256_before": sha256_hex(src),
				   "geo_sha256_after": sha256_hex(applied["bytes"]),
				   "written": written},
		"inputs": {"manifest": man_src, "encounters": len(encs),
				   "install": str(inst) if inst else None,
				   "monster_bank": monsters["bank"],
				   "evidence": list(evidence.values())},
		"encounters": applied["records"],
		"hooks": {"before": len(applied["hooks_before"]), "after": hooks_after,
				  "replaced": [h for x in applied["records"] for h in x["replaced_hooks"]]},
		"monsters": list(monsters["rows"].values()),
		"checks": checks,
		"loss_report": loss_lines(encs, applied["records"], monsters, applied["still_hooked"]),
		"not_established": [
			"how a hook byte maps to an engine event, and whether a combat event fires on entry",
			"whether the FRUA combat screen shows the intro text",
			"PoR monster group sizes, positions, stats and treasure (only the manifest's counts)",
			"the type of the differently coloured sprite in the kobold fight",
		],
	}
	if pic_report is not None:
		doc["pic_binding"] = pic_report
	(out / OUT_JSON).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
	(out / OUT_MD).write_text(render_md(doc), encoding="utf-8")
	return doc


def render_md(doc: dict) -> str:
	L = []
	a = L.append
	a("# Encounter events (T12.5)")
	a("")
	a("Status: %s. Verdict: **%s**. `playable: false`. Nothing was run in OpenUA or an emulator."
	  % (STATUS, doc["verdict"]))
	a("")
	a("Design: `%s` (%s). Hooked cells: %d before, %d after."
	  % (doc["design"]["folder"], doc["design"]["geo_file"], doc["hooks"]["before"],
		 doc["hooks"]["after"]))
	a("Manifest: %s. Monster bank: %s."
	  % (doc["inputs"]["manifest"], doc["inputs"]["monster_bank"] or "not given"))
	a("")
	a("## Events")
	a("")
	a("| encounter | PoR cell (x, y) | FRUA cell (col, row) | event | text id | monsters | count label | replaces event |")
	a("|---|---|---|---:|---:|---|---|---:|")
	for x in doc["encounters"]:
		mons = ", ".join("%d x %s (id %d)" % (m["count"], m["name"], m["id"])
						 for m in x["monsters"])
		rep = x["replaced"]["event"] if x["replaced"] else "-"
		a("| %s | (%d, %d) | (%d, %d) | %d | %d | %s | %s | %s |"
		  % (x["id"], x["por_cell"][0], x["por_cell"][1], x["frua_cell"][0], x["frua_cell"][1],
			 x["index"], x["text_id"], mons, x["count_label"], rep))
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
	a("    python tools/por_encounter_events.py --design <design folder> --out data/work/<new folder>")
	a("")
	return "\n".join(L)


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	ap.add_argument("--design", required=True, help="folder holding GEO<area>.DAT (read only)")
	ap.add_argument("--out", required=True, help="new or empty folder inside a data folder")
	ap.add_argument("--area", type=int, default=2, help="area number (GEO<NNN>.DAT), default 2")
	ap.add_argument("--manifest", help="encounter manifest JSON (default: built-in)")
	ap.add_argument("--install", help="FRUA install folder with DISK2/MONST.GLB (read only); "
		"default: the OPENUA_FRUA_DOS folder if set")
	ap.add_argument("--pic-bindings", metavar="FILE", default=None,
		help="OPTIONAL picture binding table (schema openua.pic-bindings; tools/gfx_pic_binding.py). "
		"Default: none, every picture stays 0")
	args = ap.parse_args(argv)
	install = args.install or os.environ.get(ENV_INSTALL) or None
	try:
		doc = run(args.design, args.out, area=args.area,
				  manifest=Path(args.manifest) if args.manifest else None, install=install,
				  pic_bindings=args.pic_bindings)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("encounter events: %s  (verdict %s, playable false)" % (args.out, doc["verdict"]))
	for x in doc["encounters"]:
		print("  %s: event %d, hook %d at FRUA (col %d, row %d), text %d, groups %s"
			  % (x["id"], x["index"], x["hook"], x["frua_cell"][0], x["frua_cell"][1],
				 x["text_id"], x["groups"]))
	for c in doc["checks"]:
		if c["status"] != PASS:
			print("  %s: %s - %s" % (c["id"], c["status"], c["detail"]))
	return 0 if doc["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
