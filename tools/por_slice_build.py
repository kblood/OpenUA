#!/usr/bin/env python3
"""Pool of Radiance M4 vertical slice -> ONE OpenUA/FRUA design folder (T12.10).

Status: M4 SLICE ASSEMBLY, structural checks only. playable: false. tier_c: not-run. runtime view:
not-run. Nothing here runs OpenUA, the 68k engine or an emulator, and nothing here shows that the
slice looks or plays like the original. `verdict: pass` means the structural checks passed on the
written bytes of the final design, and nothing more.

What it does (each step is the existing tool's own function, imported, not copied)
  1. por_game_module.generate   all 29 GEO blocks as one design, with the observed-text events
                                (--observed-events) and the wall manifests (--wall-manifests).
                                Stage: OUT/module/PORGAME.DSN.
  2. por_encounter_events.run   the two observed combat events on area 10 (GEO010.DAT), with the
                                built-in manifest. Stage: OUT/encounters/PORGAME.DSN.
  3. por_transition_events.run  the east and west gateway passages on areas 10 and 11, with the
                                built-in manifest. Stage: OUT/transitions/PORGAME.DSN.
  4. por_newphlan_events.run   the observed New Phlan message events on area 11 (GEO3/0), written
                                into the transition stage's design. Needs the transition live
                                runs (--newphlan-runs); --no-newphlan skips it. Stage:
                                OUT/newphlan/PORGAME.DSN. See NEW PHLAN below.
  5. arrival text (optional; --no-gateway turns it off). The observed gateway text becomes the
     arrival text of the east passage (area 10). See ARRIVAL TEXT below.
  6. OUT/final/PORSLICE.DSN     the previous stage (New Phlan, or the transition stage with
                                --no-newphlan) with the arrival text added. It is written, read
                                back from disk, and verified on those FINAL bytes: every layer is
                                present, and every other byte equals the previous stage. A failed
                                check removes the final folder.

NEW PHLAN (area 11; observed-only, hypothesis)
  The message events of GEO3/0 (area 11) come from tools/por_newphlan_events.run, unchanged.
  This tool only adds its stage between the transition stage and the arrival text. Its events
  touch area 11 only; the arrival text touches area 10 only, so the two layers do not interact.
  Value 25's only cell is the passage landing and stays unhooked (the passage keeps it).

ARRIVAL TEXT (optional layer; hypothesis, code-read, not run)
  boot.c reads the passage word ev[10..11] before the level load (51608 and 57cc: a nonzero
  value is passed through jt1180, which swaps the 68k short back to little-endian, and then to
  jt232, which looks the text up in the current area's string table). The text is shown after
  landing (51720, ev10nz, l0b20). The id is 1-based, as the message events' text ids are
  (tools/geo.py strg_write: "Event text ids are 1-based"). geo.py set_passage writes 0 there.
  The tool writes the observed gateway text into area 10's string table (the first free slot,
  or the existing slot when the table already holds it) and sets ev[10..11] to its id. Nothing
  here shows that the engine displays it.

Inputs
  --install DIR        the Pool of Radiance folder or its POOLRAD subfolder. Read only.
  --out DIR            new or empty, inside a folder named `data`, not inside the install.
  --frua-install DIR   optional. The FRUA install folder holding DISK2/MONST.GLB, read only, to
                       resolve the monster names. Default: OPENUA_FRUA_DOS if set; without a bank
                       the names are `not-claimed`.
  --wall-manifests DIR default data/work/por-wallset-match/manifests (area-N.json, N = PoR area).
  --newphlan-runs DIR  the transition live runs holding records.json for the New Phlan events
                       (default data/work/por-transition-live). Must exist unless --no-newphlan.
  --no-newphlan        leave the New Phlan message events out (area 11 stays as the transition stage).
  --no-gateway         leave the arrival text out (ev[10..11] stays 0).

Outputs (deterministic: no timestamps, no absolute paths of this tool's own choosing)
  OUT/module/, OUT/encounters/, OUT/transitions/, OUT/newphlan/   stage folders (kept, also on failure)
  OUT/final/PORSLICE.DSN/                          the final design (only when every check passes)
  OUT/slice-build.json      verdicts, checks, the M4 gate table, file hashes
  OUT/slice-report.md       the same, as Markdown
  OUT/slice-loss-report.md  the combined loss report (module, encounters, transitions, New Phlan,
                            arrival text)

Exit codes
  0  verdict pass (every check passed on the final bytes; playable is still false)
  1  verdict fail (a stage or a final check failed; the final folder is removed; stage folders kept)
  2  refused, named on stderr (a tool refused; nothing final was written)
"""
import argparse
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

from geo import Geo, GeoError, MAX_EVENTS  # noqa: E402
import por_dsn_load_smoke as pls  # noqa: E402
import por_encounter_events as pe  # noqa: E402
import por_game001 as pg  # noqa: E402
import por_game_module as pgm  # noqa: E402
import por_newphlan_events as pnp  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import por_text_event as ptxt  # noqa: E402
import por_to_frua as pf  # noqa: E402
import por_transition_events as pte  # noqa: E402

SCHEMA = "openua.por-slice-build"
SCHEMA_VERSION = 0
TOOL = "tools/por_slice_build.py"
STATUS = ("M4 VERTICAL SLICE (structural only; playable: false; tier_c: not-run; "
		  "runtime view: not-run)")
SLICE_NAME = "PORSLICE"
FINAL_FOLDER = SLICE_NAME + ".DSN"
STAGE_MODULE = "module"
STAGE_ENC = "encounters"
STAGE_TR = "transitions"
STAGE_NPH = "newphlan"
STAGE_FINAL = "final"
GEO_AREA_NAME = pgm.geo_name(pnp.FRUA_AREA)   # GEO011.DAT: the New Phlan area
GEO_START_NAME = pgm.geo_name(pgm.START_AREA)  # GEO010.DAT: the start and arrival-text area
DEFAULT_NPH_RUNS = pnp.DEFAULT_RUNS
REPORT_JSON = "slice-build.json"
REPORT_MD = "slice-report.md"
LOSS_MD = "slice-loss-report.md"
DEFAULT_WALLS = REPO / "data" / "work" / "por-wallset-match" / "manifests"
ENV_POR = "OPENUA_POR_INSTALL"
ENV_FRUA = pe.ENV_INSTALL
GATEWAY_ID = "gateway-east-geo2-20-to-geo3-0"
RETURN_ID = "slums-west-geo3-0-to-geo2-20"       # the west return: its arrival text is the slums text
# T12.21: the observed values that get NO per-cell hook in this slice. Value 128 is the area-entry
# text (observed on re-entry through the gateway; the reading is a hypothesis). Its text reaches the
# player through the west return's arrival text, not through its 16 cells.
SLICE_AREA_ENTRY_VALUES = (128,)
ENCOUNTER_ORC_ID = "orc-129"                      # pe.SLICE_MANIFEST: one fight on every value-129 cell
ENCOUNTER_KOBOLD_ID = "kobold-134-7-0"
GAME_NAME = "GAME001.DAT"
GEO_RE = re.compile(r"GEO(\d{3})\.DAT")
START_AREA = pgm.START_AREA
START = pgm.DEFAULT_START                  # (x 15, y 4, facing 6): PoR start, FRUA (row 15, col 4)
ARRIVAL_LABEL = "observed-only / hypothesis"
RUNTIME = "not-run"
PASS = pf.PASS
FAIL = pf.FAIL
NOT_CLAIMED = pf.NOT_CLAIMED

GATE_ROWS = (
	("geometry", "Tier A structural: GEO round-trip and in-memory build, areas 10 and 11",
	 "structural (playable: false)"),
	("wall art", "wall nibbles as the wall manifest maps them; the no-manifest high nibble kept",
	 "automatic suggestion, not visually verified (hypothesis)"),
	("text", "observed message events in area 10 (GEO2/20) and area 11 (GEO3/0, New Phlan): "
	 "STRG references, hooks and the New Phlan events' read-back",
	 "observed-only / hypothesis"),
	("encounter", "two combat events on area 10: groups, intro text, monster names",
	 "hypothesis (counts: observed-lower-bound)"),
	("transition", "east and west passages on areas 10 and 11: destination, landing, facing gate",
	 "observed transition; FRUA mapping hypothesis"),
	("GAME001 start", "GAME001 reads area 10 entry 1; GEO010 entry 0 reads (row 15, col 4, facing 6)",
	 "read back from the bytes; not a runtime start"),
	("runtime view", "OpenUA loads the design and renders area 10 at the start cell (screenshot "
	 "against the original)", "NOT RUN (playable: false; tier_c: not-run)"),
)


class SliceRefusal(Exception):
	"""A named refusal of this tool. Raised before the final folder is written."""


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def _rel(path) -> str:
	"""Repository-relative path for reports; a path outside the repository is not recorded."""
	try:
		return Path(path).resolve().relative_to(REPO).as_posix()
	except ValueError:
		return "(outside the repository)"


def _read_folder(folder: Path) -> dict:
	"""name -> bytes for every file in a design folder (read only)."""
	return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}


def area_of(name: str) -> int:
	m = GEO_RE.fullmatch(name)
	if m is None:
		raise SliceRefusal("not a GEO file name: %s" % name)
	return int(m.group(1))


def _file_rows(files: dict) -> list:
	return [{"name": n, "bytes": len(files[n]), "sha256": pf.sha256_hex(files[n])}
			for n in sorted(files)]


def check_out(install: Path, out: Path) -> Path:
	"""New or empty, inside a folder named `data`, not inside the install (por_to_frua's rule)."""
	try:
		return pf.check_outdir(install, out)
	except pf.Refusal as exc:
		raise SliceRefusal(str(exc))


# --------------------------------------------------------------------------
# Arrival text (the optional layer)
# --------------------------------------------------------------------------

def gateway_record(tr_doc: dict) -> dict:
	"""The east passage's record from the transition stage (by its manifest id)."""
	for rec in tr_doc["transitions"]:
		if rec["id"] == GATEWAY_ID:
			if not rec["observed_text"]:
				raise SliceRefusal("transition %s has no observed text to use as arrival text"
								   % GATEWAY_ID)
			return rec
	raise SliceRefusal("transition %s is not in the transition stage" % GATEWAY_ID)


def return_record(tr_doc: dict) -> dict:
	"""The west return passage's record from the transition stage (T12.21): its arrival text is the
	slums text the live run showed on re-entry (docs/por-route-live.md)."""
	for rec in tr_doc["transitions"]:
		if rec["id"] == RETURN_ID:
			if not rec["observed_text"]:
				raise SliceRefusal("transition %s has no observed text to use as arrival text"
								   % RETURN_ID)
			return rec
	raise SliceRefusal("transition %s is not in the transition stage" % RETURN_ID)


def add_arrival_text(geo_bytes: bytes, index: int, text: str) -> tuple:
	"""Write `text` as the arrival text of passage `index` in one area: the text goes in the area's
	string table (existing slot or first free slot) and ev[10..11] gets its 1-based id.
	Returns (new GEO bytes, info). Refuses a slot that is not a passage or already has a text."""
	try:
		g = Geo.parse(geo_bytes)
	except GeoError as exc:
		raise SliceRefusal("the GEO does not parse: %s" % exc)
	if not 0 <= index < MAX_EVENTS:
		raise SliceRefusal("passage index %d is out of range" % index)
	if g.event_type(index) != pte.PASSAGE_TYPE:
		raise SliceRefusal("event %d is type %d, not a passage (type %d); no arrival text"
						   % (index, g.event_type(index), pte.PASSAGE_TYPE))
	ev = bytearray(g.event(index))
	if ev[10] or ev[11]:
		raise SliceRefusal("passage %d already carries an arrival text id (%d)"
						   % (index, ev[10] | (ev[11] << 8)))
	text = text.upper()
	strings0 = g.strg_read()
	strings = list(strings0)
	if text in strings:
		tid, slot, added = strings.index(text) + 1, None, False
	else:
		free = [i for i, t in enumerate(strings) if not t]
		if not free:
			raise SliceRefusal("no free string slot for the arrival text")
		slot = free[0]
		strings[slot] = text
		tid, added = slot + 1, True
		try:
			g.strg_write(strings)
		except GeoError as exc:
			raise SliceRefusal("the arrival text does not fit the string table: %s" % exc)
	ev[10] = tid & 0xFF
	ev[11] = (tid >> 8) & 0xFF
	g.set_event(index, bytes(ev))
	info = {"text": text, "text_id": tid, "string_added": added, "string_slot": slot,
			"index": index}
	return g.build(), info


# --------------------------------------------------------------------------
# Checks on the FINAL bytes (read back; nothing here writes)
# --------------------------------------------------------------------------

def _walls_rows_check(final: dict, rows: list) -> tuple:
	"""Each wall side of every area: low nibble = the manifest mapping of its source slot (0 stays 0),
	high nibble = the same nibble of the run with no manifest. Same rule as por_game_module's
	verify_walls, applied to the final bytes. Returns (status, detail)."""
	sides = 0
	bad = []
	for r in rows:
		g = Geo.parse(final[pgm.geo_name(r["area"])])
		base = Geo.parse(r["nowall"])
		by_xy = {(c["x"], c["y"]): c for c in r["src_cells"]}
		for col in range(g.width):
			for row in range(g.height):
				c = by_xy.get((row, col))
				if c is None:
					bad.append("area %d: no source cell (x %d, y %d)" % (r["area"], row, col))
					continue
				cell, bcell = g.cell(col, row), base.cell(col, row)
				for d, k in enumerate(("N", "E", "S", "W")):
					slot = c["edges"][k][0]
					want_low = 0 if slot == 0 else pf._nibble_for_edge(
						slot, c["edges"][k][1], r["wall_map"], r.get("door_map", {}))
					sides += 1
					if (cell[d] & 0x0F) != want_low or (cell[d] & 0xF0) != (bcell[d] & 0xF0):
						bad.append("area %d (col %d, row %d) %s" % (r["area"], col, row, k))
	if bad:
		return FAIL, "%d wall side(s) differ from the mapping: %s" % (len(bad), "; ".join(bad[:5]))
	return PASS, ("%d wall sides in %d areas: low nibble = manifest mapping of the source slot, "
				  "high nibble = no-manifest run" % (sides, len(rows)))


def verify_final(final: dict, module: dict, *, enc_area: int, enc: list, tr: list,
				 gateway: Optional[dict], observed: Optional[dict], walls: Optional[list],
				 start: tuple = START, newphlan: Optional[dict] = None,
				 transition_files: Optional[dict] = None,
				 returns: Optional[dict] = None) -> list:
	"""Checks on the FINAL bytes (name -> bytes, read back from disk) against the module stage
	bytes and the records the three tools returned. Every change is accounted for: a hook, an
	event slot or a string slot may change only where a record says so. Read only.
	newphlan: the New Phlan tool's return (its "events"), or None when it was skipped.
	transition_files: the transition stage's bytes (name -> bytes); with newphlan, the area-11
	events and hooks the transition stage wrote must read back unchanged."""
	checks: list = []

	def add(cid: str, ok: bool, detail: str, area: Optional[int] = None) -> None:
		checks.append({"id": cid, "status": PASS if ok else FAIL, "detail": detail, "area": area})

	def skip(cid: str, detail: str) -> None:
		checks.append({"id": cid, "status": NOT_CLAIMED, "detail": detail, "area": None})

	same_names = sorted(final) == sorted(module)
	add("final-files-exact", same_names,
		"final folder holds the module stage's %d names (GAME001.DAT and %d GEO files)"
		% (len(module), len(module) - 1) if same_names else
		"final holds %s, module stage holds %s" % (sorted(final), sorted(module)))
	if not same_names:
		return checks

	add("game001-bytes-equal-module", final[GAME_NAME] == module[GAME_NAME],
		"GAME001.DAT is byte-identical to the module stage")
	try:
		fields = pg.parse_game001(final[GAME_NAME])
	except pg.Game001Error as exc:
		fields, why = None, str(exc)
	ok = fields is not None and fields["start_area"] == START_AREA and fields["start_entry"] == 1
	add("game001-start-readback", ok,
		"GAME001 reads start area %d, entry %d" % (fields["start_area"], fields["start_entry"])
		if fields else "GAME001 unreadable: %s" % why)

	touched = sorted({enc_area} | {r["src_area"] for r in tr} | {r["dst_area"] for r in tr}
					 | ({pnp.FRUA_AREA} if newphlan is not None else set()))
	try:
		G = {a: Geo.parse(final[pgm.geo_name(a)]) for a in touched}
		M = {a: Geo.parse(module[pgm.geo_name(a)]) for a in touched}
	except (KeyError, GeoError) as exc:
		add("final-geo-parses", False, "a touched area does not parse: %s" % exc)
		return checks
	add("final-geo-parses", True, "areas %s parse on the final bytes" % touched)

	read = G[START_AREA].entry_point(0)
	add("start-readback", tuple(read) == tuple(start),
		"entry 0 of area %d reads (x %d, y %d, facing %d) = (row, col, facing); the PoR start is "
		"(x %d, y %d) facing %d" % (START_AREA, read[0], read[1], read[2], start[0], start[1],
									start[2]), START_AREA)

	bad = [n for n in sorted(module) if n != GAME_NAME and area_of(n) not in touched
		   and final[n] != module[n]]
	add("untouched-geo-equal-module", not bad,
		"every area the slice does not touch is byte-identical to the module stage"
		+ ("" if not bad else "; changed: %s" % bad))

	# Per-area: what each tool was allowed to change, and where.
	exp_hook = {a: {} for a in touched}     # (col, row) -> hook value the final must hold
	new_idx = {a: set() for a in touched}   # event slots that the tools filled
	declared = {a: set() for a in touched}  # cells whose message hook a manifest replaces
	new_str = {a: set() for a in touched}   # string slots the tools added
	for e in enc:
		for cell in e["frua_cells"]:          # T12.21: one combat event on every listed cell
			exp_hook[enc_area][tuple(cell)] = e["index"] + 1
		new_idx[enc_area].add(e["index"])
		for h in e["replaced_hooks"]:
			declared[enc_area].add(tuple(h["frua_cell"]))
		if e["string_added"]:
			new_str[enc_area].add(e["string_slot"])
	for t in tr:
		a = t["src_area"]
		cell = tuple(t["src_cell"])
		exp_hook[a][cell] = t["index"] + 1
		new_idx[a].add(t["index"])
		if t["replaced"]:
			declared[a].add(cell)
	if gateway is not None and gateway["string_added"]:
		new_str[gateway["area"]].add(gateway["string_slot"])
	if returns is not None and returns["string_added"]:
		new_str[returns["area"]].add(returns["string_slot"])
	if newphlan is not None:
		for e in newphlan["events"]:
			for col, row in e["frua_cells"]:
				exp_hook[pnp.FRUA_AREA][(col, row)] = e["index"] + 1
			new_idx[pnp.FRUA_AREA].add(e["index"])
			new_str[pnp.FRUA_AREA].add(e["string_index"])

	hdr_bad, wall_bad, hook_bad, over_bad, ev_bad, str_bad = [], [], [], [], [], []
	for a in touched:
		mg, fg = M[a], G[a]
		if fg.hdr != mg.hdr:
			hdr_bad.append(a)
		for c in range(mg.width):
			for r in range(mg.height):
				if mg.cell(c, r)[0:4] != fg.cell(c, r)[0:4] or mg.cell(c, r)[5] != fg.cell(c, r)[5]:
					wall_bad.append((a, c, r))
		changed = {(c, r) for c in range(mg.width) for r in range(mg.height)
				   if mg.cell_special(c, r) != fg.cell_special(c, r)}
		if changed != set(exp_hook[a]):
			hook_bad.append((a, sorted(changed), sorted(exp_hook[a])))
		for cell, val in exp_hook[a].items():
			if fg.cell_special(*cell) != val:
				hook_bad.append((a, cell, "hook %d, want %d" % (fg.cell_special(*cell), val)))
		for cell in changed:
			if mg.cell_special(*cell) and cell not in declared[a]:
				over_bad.append((a, cell, mg.cell_special(*cell)))
		for i in range(MAX_EVENTS):
			if fg.event(i) != mg.event(i):
				if i not in new_idx[a] or any(mg.event(i)):
					ev_bad.append((a, i))
		for i in new_idx[a]:
			if not any(fg.event(i)):
				ev_bad.append((a, i, "empty"))
		# The STRG header holds the used body length (tools/geo.py strg_write), so it may change
		# only in an area where a string was added; anywhere else it must be identical.
		if not new_str[a] and fg.strg[0:6] != mg.strg[0:6]:
			str_bad.append((a, "header"))
		sm, sf = mg.strg_read(), fg.strg_read()
		moved = {i for i in range(len(sm)) if sm[i] != sf[i]}
		if moved - new_str[a]:
			str_bad.append((a, sorted(moved - new_str[a])))
		for i in new_str[a]:
			if sm[i]:
				str_bad.append((a, i, "slot was not empty in the module stage"))
	add("header-equal-module", not hdr_bad, "HDR of each touched area equals the module stage"
		if not hdr_bad else "HDR changed in %s" % hdr_bad)
	add("walls-zone-flags-equal-module", not wall_bad,
		"walls, zone and flag bits of every cell of areas %s equal the module stage" % touched
		if not wall_bad else "changed: %s" % wall_bad[:8])
	add("hooks-exact", not hook_bad,
		"hook bytes that changed are exactly the encounter cells and the passage source cells "
		"(%d in all)" % sum(len(v) for v in exp_hook.values())
		if not hook_bad else "mismatch: %s" % hook_bad[:6])
	add("hooks-overwrite-declared", not over_bad,
		"no message hook was replaced except where a manifest says replaces_message_hook"
		if not over_bad else "undeclared overwrite: %s" % over_bad[:6])
	add("events-new-slots-only", not ev_bad,
		"every event slot that differs from the module stage was empty there and is one the "
		"tools filled" if not ev_bad else "unexpected: %s" % ev_bad[:6])
	add("strg-only-added-slots", not str_bad,
		"string tables differ only in the slots the tools added (empty before)"
		if not str_bad else "unexpected: %s" % str_bad[:6])

	# Encounter read-backs (combat event, intro text, hook).
	cb_bad, txt_bad = [], []
	g10 = G[enc_area]
	for e in enc:
		i = e["index"]
		cb = g10.combat(i) if g10.event_type(i) in (1, 33) else None
		if (any(g10.cell_special(*c) != i + 1 for c in e["frua_cells"]) or cb is None
				or cb["groups"] != [tuple(x) for x in e["groups"]]
				or cb["text_id"] != e["text_id"] or cb["random"] or cb["picture"] != 0):
			cb_bad.append(e["id"])
		strings = g10.strg_read()
		if not (0 < e["text_id"] <= len(strings)) or strings[e["text_id"] - 1] != e["intro_text"].upper():
			txt_bad.append(e["id"])
	add("encounter-combat-readback", not cb_bad,
		"%d combat event(s): hook = index + 1, groups, text id, picture 0, not random read back"
		% len(enc) if not cb_bad else "failed: %s" % cb_bad, enc_area)
	add("encounter-text-readback", not txt_bad,
		"each combat event's text id reads back its intro text" if not txt_bad
		else "failed: %s" % txt_bad, enc_area)

	# Passage read-backs (destination, landing, facing gate, hook).
	pass_bad, approach_bad = [], []
	for t in tr:
		a = t["src_area"]
		g = G[a]
		i = t["index"]
		lcol, lrow = t["landing_cell"]
		pz = g.passage(i)
		ev = g.event(i)
		ok = (g.cell_special(*t["src_cell"]) == i + 1 and g.event_type(i) == pte.PASSAGE_TYPE
			  and pz["dest_area"] == t["dst_area"] and pz.get("x") == lrow and pz.get("y") == lcol
			  and pz.get("facing") == t["facing"] and pz["confirm"] is False and "marker" not in pz
			  and ev[1] >> 3 == pte.COND_FACING and ev[2] == pte.FACING_BIT[t["facing"]]
			  and not (ev[1] & 1) and ev[3] == 0)
		if not ok:
			pass_bad.append(t["id"])
		col, row = t["src_cell"]
		if not pte._approach_open(g, col, row, t["step"])["ok"]:
			approach_bad.append(t["id"])
	add("passage-readback", not pass_bad,
		"%d passage(s): destination area, landing (x = row, y = col), facing, facing gate, no prompt, "
		"no marker, not once-only, no chain read back" % len(tr) if not pass_bad
		else "failed: %s" % pass_bad)
	add("approach-open", not approach_bad,
		"the walk-in edge of each passage source is open on the final bytes"
		if not approach_bad else "closed for %s" % approach_bad)
	arrivals = pte.applied_arrivals_on(G, tr, START_AREA)
	fired = [x["what"] for x in arrivals if x["fires"]]
	add("arrival-no-fire", not fired,
		"no transfer fires on arrival (%d arrivals: each landing and the start cell)" % len(arrivals)
		if not fired else "fires: %s" % fired)

	# Arrival text: only the gateway passage and the west return carry an id, and each reads back.
	allowed = {(x["area"], x["index"]) for x in (gateway, returns) if x}
	stray = []
	for t in tr:
		ev = G[t["src_area"]].event(t["index"])
		if (t["src_area"], t["index"]) not in allowed and (ev[10] or ev[11]):
			stray.append(t["id"])
	add("arrival-text-only-gateway", not stray,
		"no passage other than the gateway and the west return carries an arrival text id"
		if not stray else "unexpected arrival text on %s" % stray)
	if gateway is None:
		skip("arrival-text-readback", "arrival text not written (--no-gateway)")
	else:
		gg = G[gateway["area"]]
		ev = gg.event(gateway["index"])
		tid = ev[10] | (ev[11] << 8)
		strings = gg.strg_read()
		ok = (gg.event_type(gateway["index"]) == pte.PASSAGE_TYPE and tid == gateway["text_id"]
			  and 0 < tid <= len(strings) and strings[tid - 1] == gateway["text"])
		add("arrival-text-readback", ok,
			"passage %d (area %d) reads arrival text id %d = %r (%s)"
			% (gateway["index"], gateway["area"], tid, gateway["text"], ARRIVAL_LABEL),
			gateway["area"])
	if returns is None:
		skip("arrival-text-return-readback", "west return arrival text not written (--no-gateway)")
	else:
		gr = G[returns["area"]]
		ev = gr.event(returns["index"])
		tid = ev[10] | (ev[11] << 8)
		strings = gr.strg_read()
		ok = (gr.event_type(returns["index"]) == pte.PASSAGE_TYPE and tid == returns["text_id"]
			  and 0 < tid <= len(strings) and strings[tid - 1] == returns["text"])
		add("arrival-text-return-readback", ok,
			"west return passage %d (area %d) reads arrival text id %d = %r (%s; slums text, "
			"observed on re-entry)" % (returns["index"], returns["area"], tid, returns["text"],
									   ARRIVAL_LABEL), returns["area"])

	# Area-entry values (T12.21): no per-cell hook, in the final bytes, for every cell listed by the
	# module stage's record. Read only.
	entry_cells = [(a, n["value"], tuple(c)) for a, rec in sorted((observed or {}).items())
				   if a in G for n in rec["not_converted"] if n["reason"] == pgm.R_AREA_ENTRY
				   for c in n["cells_por"]]
	if not entry_cells:
		skip("area-entry-unhooked", "no area-entry values in this run")
	else:
		hooked = [(a, v, x, y) for a, v, (x, y) in entry_cells
				  if G[a].cell_special(y, x)]
		add("area-entry-unhooked", not hooked,
			"%d area-entry cell(s) (value 128) carry no per-cell hook in the final bytes%s"
			% (len(entry_cells), "" if not hooked else "; hooked: %s" % hooked[:6]), enc_area)

	# New Phlan events (area 11): each reads back as a message with its own string, hooked on its
	# cells. The transition stage's area-11 events and hooks (the passages) read back unchanged.
	if newphlan is not None:
		a11 = pnp.FRUA_AREA
		g11 = G[a11]
		strings11 = g11.strg_read()
		nph_bad = []
		for e in newphlan["events"]:
			i = e["index"]
			ok = (g11.event_type(i) == ptxt.EVENT_MESSAGE
				  and g11.message(i)["lines"] == [e["text_id"]]
				  and e["text_id"] == e["string_index"] + 1
				  and strings11[e["string_index"]] == e["string"]
				  and all(g11.cell_special(c, r) == i + 1 for c, r in e["frua_cells"]))
			if not ok:
				nph_bad.append(i)
		add("newphlan-events-readback", not nph_bad,
			"%d New Phlan message event(s) on area %d: type 2, text id and string read back, "
			"hooks on their cells" % (len(newphlan["events"]), a11) if not nph_bad
			else "failed: events %s" % nph_bad, a11)
		if transition_files is None:
			skip("newphlan-keeps-transition-events", "no transition stage bytes given")
		else:
			gt = Geo.parse(transition_files[GEO_AREA_NAME])
			kept_bad = []
			for i in range(MAX_EVENTS):
				# The west return's arrival-text word (bytes 10..11) is the one byte pair this
				# slice writes into a transition-stage passage; the rest of the event must match.
				skip_word = returns is not None and i == returns["index"]
				a_ev, t_ev = bytearray(g11.event(i)), bytearray(gt.event(i))
				if skip_word:
					a_ev[10:12] = t_ev[10:12] = b"\0\0"
				if any(gt.event(i)) and a_ev != t_ev:
					kept_bad.append(("event", i))
			n_hooks = 0
			for c in range(gt.width):
				for r in range(gt.height):
					if gt.cell_special(c, r):
						n_hooks += 1
						if g11.cell_special(c, r) != gt.cell_special(c, r):
							kept_bad.append(("hook", c, r))
			n_ev = sum(1 for i in range(MAX_EVENTS) if any(gt.event(i)))
			add("newphlan-keeps-transition-events", not kept_bad,
				"the transition stage's %d event(s) and %d hook(s) in area %d read back unchanged"
				% (n_ev, n_hooks, a11) if not kept_bad else "changed: %s" % kept_bad[:6], a11)

	# Observed message events (the module's, unchanged; hooks kept unless a manifest replaced them).
	if observed is None:
		skip("observed-strg-refs", "no observed-text events in this run")
		skip("observed-hooks-kept", "no observed-text events in this run")
	else:
		refs_bad, hook_kept_bad = [], []
		for a in sorted(observed):
			rec = observed[a]
			gf = Geo.parse(final[pgm.geo_name(a)])
			gm = Geo.parse(module[pgm.geo_name(a)])
			st, det = pgm.strg_refs_check(gf, rec["events"])
			if st != PASS:
				refs_bad.append("area %d: %s" % (a, det))
			for e in rec["events"]:
				if gf.event(e["index"]) != gm.event(e["index"]):
					hook_kept_bad.append((a, e["index"], "event bytes changed"))
				for c in range(gm.width):
					for r in range(gm.height):
						if (gm.cell_special(c, r) == e["index"] + 1
								and gf.cell_special(c, r) != gm.cell_special(c, r)
								and (c, r) not in declared.get(a, set())):
							hook_kept_bad.append((a, c, r))
		add("observed-strg-refs", not refs_bad,
			"every observed message's string reference exists and holds its text (%d area(s))"
			% len(observed) if not refs_bad else "; ".join(refs_bad))
		add("observed-hooks-kept", not hook_kept_bad,
			"observed message events keep their bytes and their hooks (except declared replacements)"
			if not hook_kept_bad else "changed: %s" % hook_kept_bad[:6])

	if walls is None:
		skip("final-walls-mapped", "walls not checked (no module rows)")
	else:
		st, det = _walls_rows_check(final, walls)
		add("final-walls-mapped", st == PASS, det)
	return checks


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

def _status_of(checks: list, ids, area=None) -> tuple:
	"""(status, detail) of a gate row. FAIL on any failing check; PASS when at least one matching
	check passes and none fails; NOT_CLAIMED when only not-claimed checks (or none) match. A
	not-claimed check is never counted as a pass."""
	pick = [c for c in checks if c["id"] in ids and (area is None or c.get("area") is None
													 or c.get("area") in area)]
	fails = sorted({c["id"] for c in pick if c["status"] == FAIL})
	if fails:
		return FAIL, "failed: %s" % ", ".join(fails)
	passed = [c for c in pick if c["status"] == PASS]
	if not passed:
		return NOT_CLAIMED, "no check passed (%d not claimed)" % len(pick)
	return PASS, "%d check(s) pass: %s" % (len(passed), ", ".join(sorted({c["id"] for c in passed})))


def gate_table(module_checks: list, final_checks: list, enc_monsters: list) -> list:
	"""The M4 gate table: one row each for geometry, wall art, text, encounter, transition, GAME001
	start and runtime view. Each row carries its evidence and its label; none is promoted."""
	mods = [dict(c) for c in module_checks]
	allc = mods + final_checks
	rows = []

	def row(name: str, label: str, status: str, evidence: str) -> None:
		rows.append({"gate": name, "label": label, "status": status, "evidence": evidence})

	st, ev = _status_of(allc, {"geo-round-trip", "geo-matches-built", "untouched-geo-equal-module",
							   "header-equal-module", "walls-zone-flags-equal-module",
							   "final-geo-parses"}, area=(START_AREA, 11))
	row("geometry", GATE_ROWS[0][2], st, ev)
	st, ev = _status_of(allc, {"walls-mapped", "walls-art-sets", "final-walls-mapped"},
						area=(START_AREA, 11))
	row("wall art", GATE_ROWS[1][2], st, ev)
	st, ev = _status_of(allc, {"observed-strg-refs", "observed-hooks-kept",
							   "newphlan-events-readback", "newphlan-keeps-transition-events",
							   "area-entry-unhooked"})
	row("text", GATE_ROWS[2][2], st, ev)
	st, ev = _status_of(allc, {"encounter-combat-readback", "encounter-text-readback",
							   "hooks-exact", "hooks-overwrite-declared"})
	mon = ", ".join("%s (id %d) %s" % (m["name"], m["id"], m["status"]) for m in enc_monsters) \
		or "none"
	row("encounter", GATE_ROWS[3][2], st, "%s; monster names: %s" % (ev, mon))
	st, ev = _status_of(allc, {"passage-readback", "approach-open", "arrival-no-fire",
							   "arrival-text-readback", "arrival-text-return-readback",
							   "arrival-text-only-gateway"})
	row("transition", GATE_ROWS[4][2], st, ev)
	st, ev = _status_of(allc, {"game001-start-readback", "start-readback"}, area=(START_AREA,))
	row("GAME001 start", GATE_ROWS[5][2], st, ev)
	row("runtime view", GATE_ROWS[6][2], RUNTIME,
		"not run: no OpenUA load, no screenshot, no comparison with the original")
	return rows


def render_report(doc: dict) -> str:
	L = []
	a = L.append
	a("# M4 vertical slice build (T12.10)")
	a("")
	a("Status: %s. Verdict: **%s**. `playable: false`. `tier_c: %s`. `runtime view: %s`."
	  % (STATUS, doc["verdict"], doc["tier_c"], doc["runtime_view"]))
	a("")
	a("Final design: %s. %s." % (("`%s/%s`" % (STAGE_FINAL, FINAL_FOLDER)) if doc["final"]["written"]
								 else "not written (a check failed or a stage failed)",
								 doc["final"]["note"][:1].upper() + doc["final"]["note"][1:]))
	a("")
	a("## Stages")
	a("")
	a("| stage | verdict | detail |")
	a("|---|---|---|")
	for name in (STAGE_MODULE, STAGE_ENC, STAGE_TR, STAGE_NPH):
		s = doc["stages"].get(name)
		if s is None and name == STAGE_NPH and not doc["inputs"].get("newphlan"):
			a("| %s | skipped | %s |" % (name, "--no-newphlan"))
		elif s is None:
			a("| %s | not run | %s |" % (name, "an earlier stage failed"))
		else:
			a("| %s | %s | %s |" % (name, s["verdict"], s["detail"]))
	a("")
	a("## M4 gate")
	a("")
	a("| gate | status | label | evidence |")
	a("|---|---|---|---|")
	for r in doc["gate"]:
		a("| %s | %s | %s | %s |" % (r["gate"], r["status"], r["label"], r["evidence"]))
	a("")
	a("The M4 gate in docs/por-conversion-plan.md (OpenUA screenshot against the original) is "
	  "**not met**: the runtime view is not run.")
	a("")
	a("## Final checks (on the final bytes)")
	a("")
	a("| check | status | detail |")
	a("|---|---|---|")
	for c in doc["final_checks"]:
		a("| %s | %s | %s |" % (c["id"], c["status"], c["detail"]))
	a("")
	a("## Arrival text (optional layer)")
	a("")
	if doc["arrival_text"] is None:
		a("Not written (--no-gateway).")
	else:
		g = doc["arrival_text"]
		a("Area %d passage %d carries arrival text id %d = %r. Label: %s. The text is taken from "
		  "the observed gateway step (docs/por-transition-live.md)."
		  % (g["area"], g["index"], g["text_id"], g["text"], ARRIVAL_LABEL))
		r = doc.get("arrival_text_return")
		if r is not None:
			a("Area %d passage %d (the west return) carries arrival text id %d = %r. Label: %s. "
			  "The text is the slums text of the live run's re-entry step (docs/por-route-live.md); "
			  "it replaces the per-cell message of value 128 (observed on re-entry; the area-entry "
			  "reading is a hypothesis)." % (r["area"], r["index"], r["text_id"], r["text"],
											 ARRIVAL_LABEL))
	a("")
	a("## Reproduce")
	a("")
	a("    %s" % doc["command"])
	a("")
	a("## Not established")
	a("")
	for line in doc["not_established"]:
		a("- " + line)
	a("")
	a("Combined loss report: `%s`." % LOSS_MD)
	a("")
	return "\n".join(L)


def combined_loss(module_loss: str, enc_loss: list, tr_loss: list, gateway: Optional[dict],
				  nph_loss: Optional[list] = None, returns: Optional[dict] = None) -> str:
	"""nph_loss: the New Phlan tool's loss lines, or None when it was skipped (--no-newphlan).
	returns: the west return's arrival record (T12.21), or None."""
	L = ["# M4 slice: combined loss report", "",
		 "Status: %s." % STATUS, "",
		 "## Module (por_game_module, with observed events and wall manifests)", "",
		 module_loss.rstrip(), "",
		 "## Encounter events (por_encounter_events, area %d)" % START_AREA, ""]
	L += ["- " + x for x in enc_loss]
	L += ["", "## Transition events (por_transition_events, areas %d and %d)" % (START_AREA, 11), ""]
	# The transition stage says the gateway text is not written; this slice writes it (below), so
	# those two lines are replaced here, and only here. The stage's own report is not changed.
	gw_id = gateway["passage"] if gateway is not None else None
	ret_id = returns["passage"] if returns is not None else None
	for line in tr_loss:
		if gw_id and line.startswith("Observed text not reproduced (%s)" % gw_id):
			continue
		if ret_id and line.startswith("Observed text not reproduced (%s)" % ret_id):
			continue
		if ret_id and line.startswith("Slums text: in the module the slums message"):
			line = ("Slums text, corrected by this slice: value 128 gets no per-cell hook (its 16 cells "
					"are listed as not hooked, see the module section); the slums text is the west "
					"return's arrival text (the Arrival text section), observed on re-entry only.")
		if gw_id and line.startswith("Arrival text: the text the live run showed"):
			line = ("Arrival text, corrected by this slice: the gateway text IS written as the east "
					"passage's arrival text, and the slums text as the west return's (see the Arrival "
					"text section). Whether the engine shows either is not run.")
		L.append("- " + line)
	L += ["", "## New Phlan events (por_newphlan_events, area 11)", ""]
	if nph_loss is None:
		L.append("- Not written (--no-newphlan). Area 11 is the transition stage's bytes.")
	else:
		L += ["- " + x for x in nph_loss]
	L += ["", "## Arrival text (this tool)", ""]
	if gateway is None:
		L.append("- Not written (--no-gateway). The gateway passage's ev[10..11] stays 0.")
	else:
		L.append("- Written: area %d passage %d, arrival text id %d = %r. The engine was not run, "
				 "so whether the text shows is not established (%s)."
				 % (gateway["area"], gateway["index"], gateway["text_id"], gateway["text"],
					ARRIVAL_LABEL))
	if returns is not None:
		L.append("- Written: area %d passage %d (west return), arrival text id %d = %r (%s). The "
				 "slums text is observed on re-entry only; the area-entry reading is a hypothesis, "
				 "and a one-time or flag-gated per-cell message is not excluded."
				 % (returns["area"], returns["index"], returns["text_id"], returns["text"],
					ARRIVAL_LABEL))
	return "\n".join(L) + "\n"


NOT_ESTABLISHED = [
	"that the OpenUA engine loads this design, places the party at area 10 (15,4) and draws it "
	"(runtime view not run)",
	"that the wall art shown matches the original (wall manifests are automatic suggestions)",
	"that the observed text, the combat events and the passages fire in the running engine",
	"that the arrival text shows in the engine (read from the code, not run)",
	"that the New Phlan message events fire in the engine, or that a value selects its text there "
	"(observed pairing only; the cells not walked carry the same text by hypothesis)",
	"the monster group sizes beyond the manifest's counts, and the names' use in combat",
	"that value 128 is the area-entry text: observed on re-entry only (hypothesis); a one-time or "
	"flag-gated per-cell message is not excluded, and the slice writes no per-cell hook for it",
	"that the orc fight starts on the five value-129 cells other than (13,1): a hypothesis (the same "
	"value and text); only (13,1) was walked, and the per-cell probe reached (11,0)",
	"whether a fight repeats on a later entry (the once-only bit is left off; its meaning is not "
	"evidenced) and the random encounters on value 0 cells (not converted)",
	"that the FRUA DOS engine runs this design (only the plan of tools/por_frua_dos.py was read)",
]


def _command() -> str:
	# No --out value here: the recorded command is the same whatever folder the run writes to.
	return ("python tools/por_slice_build.py --install <POR install> --out <new empty data folder> "
			"[--frua-install <FRUA install>] [--newphlan-runs <transition live runs>] "
			"[--no-newphlan] [--no-gateway]")


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def run_slice(install, out, *, frua_install=None, wall_dir=DEFAULT_WALLS, gateway: bool = True,
			  smoke: bool = True, start: tuple = START, module_stage: Optional[dict] = None,
			  newphlan: bool = True, newphlan_runs=DEFAULT_NPH_RUNS,
			  newphlan_runner=None, door1_passability: Optional[int] = None) -> dict:
	"""Build the M4 slice. Refusals raise SliceRefusal (or a tool's own Refusal) before the final
	folder is written. Returns the doc; doc['verdict'] is 'pass' or 'fail'.
	newphlan: run the New Phlan stage (area 11) from newphlan_runs, the transition live runs.
	A missing runs folder is refused before anything is written, unless newphlan is False.
	module_stage and newphlan_runner are test seams only. module_stage: a dict shaped like
	por_game_module.generate's return (folder, verdict, checks, rows, observed, wall) that replaces
	the real module run. newphlan_runner: a callable (design folder, out folder) -> the doc that
	por_newphlan_events.run returns, which replaces the real New Phlan run (and then the runs
	folder is not read). The real run passes neither."""
	install = Path(install)
	runs = Path(newphlan_runs)
	if newphlan and not runs.is_dir():
		raise SliceRefusal("the New Phlan runs folder is not a folder (%s): pass --newphlan-runs with "
						   "the transition live runs, or --no-newphlan to leave the New Phlan events "
						   "out" % _rel(runs))
	if newphlan and newphlan_runner is None:
		try:
			pnp.record_pairs(runs)          # reads records.json only; refuses before any stage runs
		except pnp.Refusal as exc:
			raise SliceRefusal("the New Phlan runs folder is not usable: %s" % exc)
	if module_stage is None and not install.is_dir():
		raise SliceRefusal("--install is not a folder")
	out_abs = check_out(install, Path(out))
	frua = Path(frua_install) if frua_install else None
	if frua is not None and not frua.is_dir():
		raise SliceRefusal("--frua-install is not a folder")
	out_abs.mkdir(parents=True, exist_ok=True)
	stages: dict = {}
	final_checks: list = []
	doc = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		   "playable": False, "tier_c": RUNTIME, "runtime_view": RUNTIME, "verdict": FAIL,
		   "command": _command()}

	# 1. Module: every block, observed events, wall manifests.
	if module_stage is None:
		mod = pgm.generate(install, out_abs / STAGE_MODULE, observed_events=True,
						   wall_manifests=Path(wall_dir),
						   area_entry_values=SLICE_AREA_ENTRY_VALUES,
						   door1_passability=door1_passability)
	else:
		mod = module_stage
	mod_fail = [c["id"] + ("@%d" % c["area"] if c["area"] is not None else "")
				for c in mod["checks"] if c["status"] == FAIL]
	stages[STAGE_MODULE] = {"verdict": mod["verdict"], "areas": len(mod["rows"]),
							"detail": "%d areas; %s" % (len(mod["rows"]),
														"failed: %s" % ", ".join(mod_fail)
														if mod_fail else "all checks pass")}
	module_checks = mod["checks"]
	module_loss_path = out_abs / STAGE_MODULE / pgm.LOSS_NAME
	module_loss = module_loss_path.read_text(encoding="utf-8") if module_loss_path.is_file() else ""
	mod_folder = mod["folder"]
	mod_files = _read_folder(mod_folder)
	walls_rows = None
	if mod["wall"] is not None:
		nowall = {r["area"]: r["built"] for r in pgm.decode_module(
			install, start, None, door1_passability=door1_passability)}
		walls_rows = [{"area": r["area"], "src_cells": r["src"]["cells"],
					   "wall_map": r["wall_map"], "door_map": r.get("door_map", {}),
					   "nowall": nowall[r["area"]]}
					  for r in mod["rows"]]

	enc = tr = None
	final_dir = out_abs / STAGE_FINAL / FINAL_FOLDER
	gw = None
	ret = None
	if mod["verdict"] == PASS:
		# 2. Encounters on area 10 (the built-in manifest).
		enc = pe.run(mod_folder, out_abs / STAGE_ENC, area=START_AREA, manifest=None, install=frua,
					 manifest_doc=pe.SLICE_MANIFEST)
		enc_fail = [c["id"] for c in enc["checks"] if c["status"] == FAIL]
		stages[STAGE_ENC] = {"verdict": enc["verdict"], "areas": [START_AREA],
							 "detail": "%d combat event(s); %s" % (len(enc["encounters"]),
								"failed: %s" % ", ".join(enc_fail) if enc_fail else "all checks pass")}
		if enc["verdict"] == PASS:
			# 3. Passages on areas 10 and 11 (the built-in manifest).
			tr = pte.run(out_abs / STAGE_ENC / mod_folder.name, out_abs / STAGE_TR, manifest=None,
						 start_area=START_AREA)
			tr_fail = [c["id"] for c in tr["checks"] if c["status"] == FAIL]
			stages[STAGE_TR] = {"verdict": tr["verdict"], "areas": tr["design"]["areas"],
								"detail": "%d passage(s); %s" % (len(tr["transitions"]),
									"failed: %s" % ", ".join(tr_fail) if tr_fail else "all checks pass")}

	nph = None
	nph_files = None
	if tr is not None and tr["verdict"] == PASS and newphlan:
		# 4. New Phlan events on area 11, written into the transition stage's design (the tool's own
		# function; its stage folder is OUT/newphlan/<design name>/).
		tr_design = out_abs / STAGE_TR / mod_folder.name
		nph_dir = out_abs / STAGE_NPH
		if newphlan_runner is None:
			nph = pnp.run(install, tr_design, runs, nph_dir)
		else:
			nph = newphlan_runner(tr_design, nph_dir)
		nph_fail = [c["id"] for c in nph["checks"] if c["status"] == FAIL]
		stages[STAGE_NPH] = {"verdict": nph["verdict"], "areas": [pnp.FRUA_AREA],
							 "detail": "%d message event(s); %s" % (len(nph["events"]),
								"failed: %s" % ", ".join(nph_fail) if nph_fail else "all checks pass")}
		if nph["verdict"] == PASS:
			nph_files = _read_folder(nph_dir / mod_folder.name)

	# The final stage's previous stage: New Phlan when it ran and passed, else the transition stage.
	ready = tr is not None and tr["verdict"] == PASS and (not newphlan or
														  (nph is not None and nph["verdict"] == PASS))
	if ready:
		tr_folder = out_abs / STAGE_TR / mod_folder.name
		tr_files = _read_folder(tr_folder)
		prev = nph_files if newphlan else tr_files
		final = dict(prev)
		if gateway:
			rec = gateway_record(tr)
			name = pgm.geo_name(rec["src_area"])
			new, info = add_arrival_text(prev[name], rec["index"], rec["observed_text"])
			final[name] = new
			gw = dict(info, area=rec["src_area"], passage=rec["id"])
			# T12.21: the west return's arrival text (the slums text), written in the same way into
			# the table of its own source area (area 11). It is read from the transition stage.
			rrec = return_record(tr)
			rname = pgm.geo_name(rrec["src_area"])
			rnew, rinfo = add_arrival_text(final[rname], rrec["index"], rrec["observed_text"])
			final[rname] = rnew
			ret = dict(rinfo, area=rrec["src_area"], passage=rrec["id"])
		# 4. Write the final folder, read it back, verify its bytes.
		final_dir.parent.mkdir(parents=True, exist_ok=True)
		final_dir.mkdir(parents=False)
		try:
			for name, data in sorted(final.items()):
				(final_dir / name).write_bytes(data)
			read_back = _read_folder(final_dir)
			final_checks = verify_final(
				read_back, mod_files, enc_area=START_AREA, enc=enc["encounters"],
				tr=tr["transitions"], gateway=gw, returns=ret,
				observed=((mod.get("observed") or {}).get("records") or None),
				walls=walls_rows, start=start, newphlan=nph,
				transition_files=tr_files)
			prev_name = "New Phlan stage" if newphlan else "transition stage"
			other = sorted(n for n in prev if prev[n] != read_back.get(n))
			want = sorted({pgm.geo_name(x["area"]) for x in (gw, ret) if x})
			final_checks.append({"id": "final-equals-previous-stage-except-gateway",
								 "status": PASS if (other == want and sorted(read_back) == sorted(prev))
								 else FAIL, "detail": "final differs from the " + prev_name + " only in %s"
								 % (want or "nothing"), "area": None})
			if nph_files is not None:
				nph_other = sorted(n for n in tr_files if tr_files[n] != nph_files.get(n))
				only_11 = [n for n in nph_other if n == GEO_AREA_NAME]
				final_checks.append({"id": "newphlan-stage-changes-area-11-only",
									 "status": PASS if (nph_other == only_11
														and sorted(nph_files) == sorted(tr_files))
									 else FAIL, "detail": "the New Phlan stage differs from the "
									 "transition stage only in %s" % (only_11 or "nothing"), "area": None})
			if smoke:
				sm = pls.validate_folder(final_dir)
				for c in sm["checks"]:
					final_checks.append({"id": "loader-" + c["id"], "status": c["status"],
										 "detail": c["detail"], "area": None})
		except Exception:
			shutil.rmtree(final_dir, ignore_errors=True)
			raise
		fails = [c for c in final_checks if c["status"] == FAIL]
		if fails:
			shutil.rmtree(final_dir, ignore_errors=True)
			try:
				final_dir.parent.rmdir()
			except OSError:
				pass
			doc["final"] = {"written": False, "note": "removed after %d failed final check(s): %s"
							% (len(fails), ", ".join(c["id"] for c in fails)), "files": []}
		else:
			doc["final"] = {"written": True, "note": "every final check passed; playable is still "
							"false", "files": _file_rows(read_back)}
		doc["verdict"] = FAIL if fails else PASS
	else:
		doc["final"] = {"written": False, "note": "not built: an earlier stage failed",
						"files": []}

	doc["stages"] = stages
	doc["module_checks"] = [{"id": c["id"], "status": c["status"], "area": c["area"]}
							for c in module_checks]
	doc["final_checks"] = final_checks
	doc["enc_monsters"] = [{"id": m["id"], "name": m["manifest_name"], "status": m["status"]}
						   for m in enc["monsters"]] if enc else []
	doc["gate"] = gate_table(module_checks, final_checks, doc["enc_monsters"])
	doc["arrival_text"] = gw
	doc["arrival_text_return"] = ret
	doc["inputs"] = {"install": "(POR install, read only)",
					 "door1_passability": door1_passability,
					 "frua_install": ("(FRUA install, read only)" if frua else None),
					 "wall_manifests": _rel(wall_dir), "gateway": bool(gateway),
					 "newphlan": bool(newphlan),
					 "newphlan_runs": (_rel(runs) if newphlan else None)}
	doc["not_established"] = NOT_ESTABLISHED
	if enc is not None and tr is not None:
		doc["loss_enc"] = enc["loss_report"]
		doc["loss_tr"] = tr["loss_report"]
	else:
		doc["loss_enc"], doc["loss_tr"] = [], []
	if not newphlan:
		doc["loss_nph"] = None
	elif nph is not None:
		doc["loss_nph"] = nph["loss"]
	else:
		doc["loss_nph"] = ["not run: an earlier stage failed"]
	(out_abs / REPORT_JSON).write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
	(out_abs / REPORT_MD).write_text(render_report(doc), encoding="utf-8")
	(out_abs / LOSS_MD).write_text(combined_loss(module_loss, doc["loss_enc"], doc["loss_tr"], gw,
														   nph_loss=doc["loss_nph"], returns=ret),
								   encoding="utf-8")
	return doc


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	ap.add_argument("--install", type=Path, required=True,
					help="the Pool of Radiance folder or its POOLRAD subfolder (read only)")
	ap.add_argument("--out", type=Path, required=True,
					help="new or empty folder inside a folder named data")
	ap.add_argument("--frua-install", type=Path, default=None,
					help="FRUA install folder with DISK2/MONST.GLB (read only); default: the "
						 "%s folder if set" % ENV_FRUA)
	ap.add_argument("--wall-manifests", type=Path, metavar="DIR", default=DEFAULT_WALLS,
					help="wall manifests folder (default %s)" % _rel(DEFAULT_WALLS))
	ap.add_argument("--no-gateway", action="store_true",
					help="do not write the observed gateway text as the east passage's arrival text")
	ap.add_argument("--newphlan-runs", type=Path, metavar="DIR", default=DEFAULT_NPH_RUNS,
					help="transition live runs holding the New Phlan records.json (default %s)"
						 % _rel(DEFAULT_NPH_RUNS))
	ap.add_argument("--door1-passability", type=int, default=None, metavar="N",
					help="door flag 1 written as OpenUA passability N (0..15) in every module "
						 "area (default: off = 1). Assumption; see docs/por-role-facets.md.")
	ap.add_argument("--no-newphlan", action="store_true",
					help="do not write the observed New Phlan message events (area 11)")
	args = ap.parse_args(argv)
	frua = args.frua_install or (Path(os.environ[ENV_FRUA]) if os.environ.get(ENV_FRUA) else None)
	try:
		doc = run_slice(args.install, args.out, frua_install=frua, wall_dir=args.wall_manifests,
						gateway=not args.no_gateway,
						newphlan=not args.no_newphlan, newphlan_runs=args.newphlan_runs,
						door1_passability=args.door1_passability)
	except (SliceRefusal, pf.Refusal, pe.Refusal, pte.Refusal, pnp.Refusal, rtd.RamDiffError,
			GeoError, pls.SmokeRefusal) as exc:
		print("por_slice_build: refused: %s" % exc, file=sys.stderr)
		print("stage folders written before the refusal (if any) are kept under --out; "
			  "no final folder was written", file=sys.stderr)
		return 2
	for name in (STAGE_MODULE, STAGE_ENC, STAGE_TR, STAGE_NPH):
		s = doc["stages"].get(name)
		if s is None and name == STAGE_NPH and not doc["inputs"]["newphlan"]:
			print("stage %-12s skipped (--no-newphlan)" % name)
			continue
		print("stage %-12s %s" % (name, ("%s (%s)" % (s["verdict"], s["detail"])) if s else "not run"))
	for r in doc["gate"]:
		print("gate %-14s %s" % (r["gate"], r["status"]))
	fails = [c["id"] for c in doc["final_checks"] if c["status"] == FAIL]
	if fails:
		print("final checks failed: %s" % ", ".join(fails))
	print("verdict: %s (playable false; tier_c %s; runtime view %s)"
		  % (doc["verdict"], RUNTIME, RUNTIME))
	print("final: %s" % (("%s/%s/%s" % (args.out, STAGE_FINAL, FINAL_FOLDER)) if doc["final"]["written"]
						 else doc["final"]["note"]))
	return 0 if doc["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
