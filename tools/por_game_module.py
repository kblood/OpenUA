#!/usr/bin/env python3
"""Pool of Radiance GEO1..GEO8 -> ONE OpenUA/FRUA design folder (all 29 blocks).

Status: GAME MODULE, Tier A only. playable: false. tier_c: not-run. This writes
one design folder (GAME001.DAT plus one GEO<NNN>.DAT per block), the Markdown
loss report and a JSON sidecar, then reads every written area back through the
same loader-equivalent host checks that tools/por_to_frua.py uses. Nothing here
runs OpenUA or the 68k engine, loads the design, or shows that any area looks or
plays like the original. `tier-a: pass` means the structural checks passed on the
written bytes, and nothing more.

Reuse (not copied)
  tools/por_to_frua.py    one-area generator: read_source_block (por_map decode),
                          check_start_cell, build_area (por_map.build_openua_geo),
                          edge/slot counts, wall_line, walldef_summary,
                          ecl_summary, check_outdir, parse_start, Refusal.
  tools/por_dsn_load_smoke.py  validate_folder: the folder-level loader checks.
  tools/por_game001.py    parse_game001: GAME001.DAT readback.
  tools/dsn.py            Design: add_area, start_area, start_entry, write.
  tools/geo.py            Geo.parse / build / entry_point: the read-back.
  tools/por_pipeline.py   locate_member (folder or POOLRAD subfolder, read only).
  tools/por_map.py        parse_dax (TOC), the constants used by the reports.
  por_to_frua.verify_folder is NOT called: it is written for one GEO file and
  checks files-exact against one name. The per-area checks below use the same
  check ids (geo-round-trip, geo-matches-built, start-readback) and the same
  rules, and the folder-level checks come from por_dsn_load_smoke once.

Source (read only): GEO1.DAX..GEO8.DAX, 29 TOC blocks, one FRUA area each.
  The install is checked first: its TOC must be exactly the 29 (GEO, block id)
  pairs this module was numbered from. Any other install is refused, so the
  area numbers cannot silently drift.

Area numbering (deterministic; the table is in MODULE_TABLE below)
  FRUA area = 5 + position in MODULE_TABLE, where MODULE_TABLE is sorted by
  (GEO number, block id). So GEO1 block 18 is area 5, ..., GEO8 block 32 is area
  33. The rule is fixed in code, not read from TOC order, so a later reorder of
  the install cannot change a number. Area 0 is never used.
  The start area is GEO2 block 20, which is FRUA area 10 (not 2). Engine levels
  1..4 are OVERLAND (docs/por-save-geo-join-runtime-2026-11-18.md; boot.c jt948:
  levels below 5 take the overland command path), and levels 5 and up are
  dungeon. Starting at FRUA area 2 would start the party in overland mode, so
  every area here is numbered 5 or up, and none of 1..4 is used. The full
  engine-range report is in the loss report.
  The start cell default is 15,4,6 (column X, row Y, facing W), as given.

Placement (reused, not re-derived)
  Source cell (x, y) is written to OpenUA cell (col=y, row=x), and the start is
  written as the entry point with row=x, col=y. This is the one-route transpose
  fit documented in docs/por-converter.md and por_map.build_openua_geo, and it is
  NOT independently validated. Areas are 16x16 (the converter size).
  Only the start area claims an entry point. Every other area has its entry
  bytes left at zero and claims no start (no transitions are generated).

Walls: option A, as por_to_frua. No art is emitted; every PoR wall slot is an
  `unverified binding` in the loss report, and HDR[4..13] is dsn.ART_BLOCK.

Wall manifests (--wall-manifests DIR, OFF by default)
  DIR holds area-N.json for PoR areas N = GEO number 1..8, in the format
  tools/por_to_frua.py --manifest accepts. The `wall_bindings` key is required; the
  optional `art_sets` key [A, B, C] sets that GEO's HDR[4..6] (the three FRUA wall-set
  ids its groups 0, 1, 2 name). Without it HDR[4..6] stays 5, 8, 1 (dsn.ART_BLOCK), as
  before. A `start` key, or a manifest without wall_bindings, is refused. Each GEO's
  blocks take their GEO's manifest through por_to_frua.load_manifest and
  por_to_frua.build_area (the same binding application). A GEO with no manifest
  keeps the identity mapping and is listed as such. The manifests are automatic
  suggestions from tools/por_wallset_match.py, NOT visually verified. Applying one
  manifest to every block of its GEO is a HYPOTHESIS (each manifest was derived from
  one block per area). Checks: `walls-mapped` (every wall side is the manifest
  mapping of its source slot, with the no-manifest high nibble), `walls-other-bytes`
  (HDR, ENCR, STRG and the cell special/zone/flag bytes equal the run without
  manifests), `walls-art-sets` (HDR[4..13] is dsn.ART_BLOCK, or the manifest's art_sets
  followed by dsn.ART_BLOCK[3:]; each wall nibble's group names the set it refers to).
  Refusals write nothing.

Observed-text events (--observed-events, OFF by default)
  Adds the message events of two observed-text tables to the whole-game module:
  GEO2/20 (FRUA area 10, tools/por_observed_events.py) and GEO1/18 (FRUA area 5,
  tools/por_observed_events_a1.py). The conversion, the event and STRG writers and
  the per-area checks are those tools' own functions, imported, not copied. Every
  event is labelled observed-only and hypothesis. Nothing else changes: with the
  option off the output is byte-identical to a run without it.
  The tables are the default JSON of each event tool, read only:
    data/work/por-observed-text-table/observed-text-table.json   (GEO2/20)
    data/work/por-observed-text-table-a1/observed-text-table-a1.json   (GEO1/18)
  If either is not on disk the run refuses by name (ObservedInputMissing) and
  writes nothing. The start cell (area 10) is refused when an event hooks it,
  as the area-2 tool does without --allow-hooked-start.

Inputs
  --install DIR    the Pool of Radiance folder or its POOLRAD subfolder. Read only.
  --out DIR        new or empty, inside a folder named `data`, not inside the install.
  --start X,Y,F    start cell for the start area (FRUA area 10). Default 15,4,6.

Outputs (deterministic: no timestamps, no absolute paths)
  OUT/PORGAME.DSN/GAME001.DAT and GEO005.DAT..GEO033.DAT   the design folder
  OUT/loss-report.md           per-area: what was converted and what is lost
  OUT/por-game-module.json     the JSON sidecar: area map, checks, files

Exit codes
  0  tier-a: pass (every check passed on the written bytes)
  1  tier-a: fail (everything is written; the failing checks are named)
  2  refusal: named error, nothing written
"""
from __future__ import annotations

import argparse
import json
import os
import re
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

import por_dsn_load_smoke as pls
import por_game001 as pg
import por_map as pm
import por_observed_events as poe
import por_observed_events_a1 as poe1
import por_pipeline as pp
import por_to_frua as pf
from dsn import ART_BLOCK, Design
from geo import GEO_SIZE, Geo, GeoError

SCHEMA = "openua.por-game-module"
SCHEMA_VERSION = 0
TOOL = "tools/por_game_module.py"
STATUS = "GAME MODULE, all 29 GEO blocks (Tier A only; playable: false; tier_c: not-run)"
TIER_C = "not-run"
DESIGN_NAME = "PORGAME"
TITLE = "PoR GEO1-8 module"
SIDECAR_NAME = "por-game-module.json"
LOSS_NAME = "loss-report.md"
DEFAULT_START_TEXT = "15,4,6"
DEFAULT_START = (15, 4, 6)
GEO_COUNT = 8
DESIGN_AREA_CAP = 40           # FRUA: at most 40 areas per design
DUNGEON_MIN_AREA = 5           # boot.c jt948: levels 1..4 overland, 5+ dungeon
ENGINE_MAX_AREA = pls.ENGINE_MAX_AREA   # 255: jt127 passes (unsigned char) num
FAIL = pf.FAIL
PASS = pf.PASS
NOT_CLAIMED = pf.NOT_CLAIMED

# (PoR GEO number, TOC block id, FRUA area). Sorted by (GEO, block id); FRUA area
# is 5 + position. This table is the module's numbering; see the module docstring.
MODULE_TABLE = (
	(1, 18, 5), (1, 24, 6), (1, 31, 7),
	(2, 9, 8), (2, 15, 9), (2, 20, 10),
	(3, 0, 11), (3, 14, 12),
	(4, 2, 13), (4, 10, 14), (4, 21, 15),
	(5, 3, 16), (5, 4, 17), (5, 5, 18), (5, 6, 19), (5, 7, 20),
	(6, 1, 21), (6, 25, 22), (6, 28, 23),
	(7, 17, 24), (7, 22, 25), (7, 23, 26), (7, 26, 27),
	(8, 13, 28), (8, 16, 29), (8, 27, 30), (8, 29, 31), (8, 30, 32), (8, 32, 33),
)
START_KEY = (2, 20)                       # GEO2 block 20 is the start
START_AREA = next(a for g, b, a in MODULE_TABLE if (g, b) == START_KEY)
OBS_GEO2 = (2, 20)                        # tools/por_observed_events.py -> area 10
OBS_GEO1 = (1, 18)                        # tools/por_observed_events_a1.py -> area 5
OBS_LABEL = "observed-only"
# Slice option (T12.21): a value listed in apply_observed's area_entry_values gets NO per-cell hook.
# Its text is not converted into an event; its cells are listed as not hooked, with this reason.
R_AREA_ENTRY = "area-entry-text"
AREA_ENTRY_DETAIL = ("observed on re-entry; area-entry reading is a hypothesis; a one-time or "
					 "flag-gated per-cell message is not excluded. No per-cell hook is written for "
					 "this value.")
STATUS_OBSERVED =STATUS + "; with observed-text events in areas 5 and 10"
GEO2_REGEN = "python tools/por_observed_text_table.py --install <POOLRAD> --with-oos"
GEO1_REGEN = "python tools/por_observed_text_table_a1.py --install <POOLRAD>"
WALL_LABEL = "automatic suggestion, not visually verified"
WALL_MANIFEST_NAME = "area-%d.json"           # PoR area n = GEO number n (1..GEO_COUNT)
WALL_MANIFEST_RE = re.compile(r"area-(\d+)\.json")
WALL_KEYS = ("wall_bindings", "door_bindings", "art_sets")    # the only keys --wall-manifests accepts
WALL_HYPOTHESIS = ("applying one area's manifest to every block of that GEO is a hypothesis: "
				   "tools/por_wallset_match.py derived each manifest from one block per area, "
				   "so the same slot-to-set binding for the other blocks is not established")


class Refusal(pf.Refusal):
	"""Same refusal type as por_to_frua, so one except clause catches both."""


class ObservedInputMissing(Refusal):
	"""--observed-events needs an observed-text table JSON that is not on disk. The
	message names the file and the command that regenerates it; nothing is invented."""


# --------------------------------------------------------------------------
# The numbering and the install (read only)
# --------------------------------------------------------------------------

def check_module_table() -> None:
	"""Static invariants of MODULE_TABLE: unique areas, each in the dungeon and
	engine range, at most the design cap, GEO numbers 1..8, sorted, start present."""
	areas = [a for _g, _b, a in MODULE_TABLE]
	if len(MODULE_TABLE) > DESIGN_AREA_CAP:
		raise Refusal("module has %d areas; the design cap is %d"
					  % (len(MODULE_TABLE), DESIGN_AREA_CAP))
	if len(set(areas)) != len(areas):
		raise Refusal("internal: a FRUA area number is used twice")
	if not all(DUNGEON_MIN_AREA <= a <= ENGINE_MAX_AREA for a in areas):
		raise Refusal("internal: a FRUA area is outside %d..%d"
					  % (DUNGEON_MIN_AREA, ENGINE_MAX_AREA))
	keys = [(g, b) for g, b, _a in MODULE_TABLE]
	if keys != sorted(keys) or len(set(keys)) != len(keys):
		raise Refusal("internal: MODULE_TABLE is not unique and sorted by (GEO, block)")
	if not all(1 <= g <= GEO_COUNT for g, _b, _a in MODULE_TABLE):
		raise Refusal("internal: a GEO number is outside 1..%d" % GEO_COUNT)
	if START_KEY not in keys:
		raise Refusal("internal: the start block is not in MODULE_TABLE")


def check_install_toc(install: Path) -> None:
	"""Refuse unless each GEO<n>.DAX TOC lists exactly the block ids this module
	was numbered from. Read only."""
	want: dict[int, list[int]] = {g: [] for g in range(1, GEO_COUNT + 1)}
	for g, b, _a in MODULE_TABLE:
		want[g].append(b)
	for g in want:
		try:
			dax = pp.locate_member(install, "GEO%d.DAX" % g)
		except pp.PorPipelineError as exc:
			raise Refusal(str(exc))
		try:
			entries, _base = pm.parse_dax(dax.read_bytes())
		except pm.PorMapError as exc:
			raise Refusal("GEO%d.DAX TOC is not readable: %s" % (g, exc))
		got = sorted(e.block_id for e in entries)
		if got != sorted(want[g]):
			raise Refusal("GEO%d.DAX TOC blocks %s differ from the %s this module "
						  "was numbered from; refusing so the area numbers cannot drift"
						  % (g, got, sorted(want[g])))


def area_for(geo: int, block: int) -> int:
	for g, b, a in MODULE_TABLE:
		if (g, b) == (geo, block):
			return a
	raise KeyError((geo, block))


# --------------------------------------------------------------------------
# Observed-text events (--observed-events only; the event tools' functions)
# --------------------------------------------------------------------------

def _rel(path: Path) -> str:
	"""A table path relative to the repo (path-free outputs); a table outside it is named as such."""
	try:
		return Path(path).resolve().relative_to(poe.REPO).as_posix()
	except ValueError:
		return "(outside the repository)"


def observed_tables() -> dict:
	"""The two default observed-text table JSONs. Read only; a missing one refuses by name."""
	need = (("GEO2.DAX/20", poe.DEFAULT_TABLE, GEO2_REGEN),
			("GEO1.DAX/18", poe1.DEFAULT_TABLE, GEO1_REGEN))
	for block, path, regen in need:
		if not Path(path).is_file():
			raise ObservedInputMissing(
				"observed-text table for %s is not on disk: %s. Regenerate it from "
				"data/work/por-text with: %s. Nothing was written."
				% (block, _rel(path), regen))
	return {"GEO2.DAX/20": Path(poe.DEFAULT_TABLE), "GEO1.DAX/18": Path(poe1.DEFAULT_TABLE)}


def _row_for(rows: list[dict], geo_block: tuple[int, int]) -> dict:
	for r in rows:
		if (r["geo"], r["block"]) == geo_block:
			return r
	raise Refusal("internal: GEO%d.DAX block %d is not in the module" % geo_block)


def _obs_record(row: dict, block_key: str, table_path: Path, doc_sha: str, census: dict,
				decisions: list, conv: dict, entry: Optional[dict]) -> dict:
	"""One area's observed-events record. The cell accounting must close: every nonzero
	plane-2 cell is either hooked by an event or listed as not hooked, with its reason."""
	nonzero = sum(len(d["cells"]) for d in decisions)
	hooked = sum(e["cells_hooked"] for e in conv["events"])
	not_hooked = sum(n["cells"] for n in conv["not_converted"])
	if hooked + not_hooked != nonzero:
		raise Refusal("internal: area %d: %d hooked + %d not hooked != %d nonzero cells"
					  % (row["area"], hooked, not_hooked, nonzero))
	return {
		"area": row["area"], "geo": row["geo"], "block": row["block"],
		"block_key": block_key, "label": OBS_LABEL, "hypothesis": True,
		"table": {"path": _rel(table_path), "sha256": doc_sha, "census": census},
		"nonzero_cells": nonzero, "cells_hooked": hooked, "cells_not_hooked": not_hooked,
		"events": conv["events"], "not_converted": conv["not_converted"],
		"size_stop": conv["size_stop"], "entry": entry,
	}


def _mark_area_entry(decisions: list[dict], values) -> dict:
	"""Slice option (T12.21): each listed value's decision becomes R_AREA_ENTRY, so the event tool's
	convert_values reports it as not converted and writes no event or hook for it. Returns
	{value: [[x, y], ...]} (PoR cells), which the caller adds to the not-converted record."""
	marked = {}
	for item in decisions:
		if item["value"] in values:
			marked[item["value"]] = [[x, y] for (x, y) in item["cells"]]
			item["decision"] = dict(item["decision"], decision=R_AREA_ENTRY)
	return marked


def _annotate_area_entry(conv: dict, marked: dict) -> None:
	"""The not-converted entries of the area-entry values carry their PoR cells and the reason."""
	for n in conv["not_converted"]:
		if n["value"] in marked:
			n["reason"] = R_AREA_ENTRY
			n["detail"] = AREA_ENTRY_DETAIL
			n["cells_por"] = marked[n["value"]]


def apply_observed(install: Path, rows: list[dict], area_entry_values=()) -> dict:
	"""Decide and convert the observed-text values of GEO2/20 (area 10) and GEO1/18 (area 5)
	through the event tools' own functions. Each converted row's GEO bytes and Geo become the
	event bytes; the no-event bytes are kept as row['base_built']. Returns {area: record}.
	area_entry_values (slice only, default none): values of GEO2/20 that get no per-cell hook.
	Every refusal is raised here, before any design file is written."""
	try:
		paths = observed_tables()
		row2 = _row_for(rows, OBS_GEO2)
		doc2, block2 = poe.load_table(paths["GEO2.DAX/20"])
		plane2 = poe.install_plane2(install)
		census2 = poe.check_census(block2, plane2["src"], plane2["by_value"])
		by2 = {int(e["value"]): e for e in block2["values"]}
		dec2 = poe.decide_values(plane2["by_value"], by2)
		entry_marked = _mark_area_entry(dec2, tuple(area_entry_values))
		conv2 = poe.convert_values(install, dec2, by2, row2["built"], poe.SHARED)
		_annotate_area_entry(conv2, entry_marked)
		if row2["start"] is not None:
			hooked = poe.start_hook_events(conv2["events"], row2["start"])
			if hooked:
				raise Refusal(
					"start cell (%d,%d) of area %d is hooked by observed event %s (value %s): "
					"the party would meet that text on placement "
					"(docs/por-frua-event-hook.md, U2). Choose another --start, or run without "
					"--observed-events."
					% (row2["start"][0], row2["start"][1], row2["area"],
					   ", ".join(str(e["index"]) for e in hooked),
					   ", ".join(str(e["value"]) for e in hooked)))
		rec2 = _obs_record(row2, "GEO2.DAX/20", paths["GEO2.DAX/20"], doc2["_sha256"],
						   census2, dec2, conv2, None)

		row1 = _row_for(rows, OBS_GEO1)
		doc1, by1 = poe1.load_table(paths["GEO1.DAX/18"])
		plane1 = poe1.install_plane(install)
		census1 = poe.check_census(poe1.census_adapter(doc1), plane1["src"], plane1["by_value"])
		dec1 = poe1.decide_values(plane1["by_value"], by1)
		conv1 = poe1.convert_values(install, dec1, by1, doc1, row1["built"])
		entry1 = (poe1.entry_event_record(doc1, by1, plane1["by_value"][poe1.ENTRY_VALUE], install)
				  if poe1.ENTRY_VALUE in plane1["by_value"] else None)
		rec1 = _obs_record(row1, "GEO1.DAX/18", paths["GEO1.DAX/18"], doc1["_sha256"],
						   census1, dec1, conv1, entry1)
	except (poe.Refusal, poe1.Refusal) as exc:
		raise Refusal(str(exc))

	for row, conv, rec in ((row2, conv2, rec2), (row1, conv1, rec1)):
		row["base_built"] = row["built"]
		row["built"] = conv["cur"]
		row["geo_obj"] = Geo.parse(conv["cur"])
		row["observed"] = rec
	return {row2["area"]: rec2, row1["area"]: rec1}


def strg_refs_check(g: Geo, events: list[dict]) -> tuple[str, str]:
	"""Every event's message names a STRG slot that exists and holds that event's text."""
	strings = g.strg_read()
	refs = 0
	bad = []
	for e in events:
		for ln in g.message(e["index"])["lines"]:
			refs += 1
			i = ln - 1
			if not (0 <= i < len(strings)) or not e["string"] or strings[i] != e["string"]:
				bad.append("event %d -> text id %d" % (e["index"], ln))
	if bad:
		return FAIL, "STRG references that fail: %s" % "; ".join(bad)
	return PASS, ("%d event(s) reference %d STRG slot(s); each slot exists and holds its "
				  "event's text" % (len(events), refs))


def observed_checks(folder: Path, rows: list[dict]) -> list[dict]:
	"""Tier A checks for the observed events of each converted area, on the written bytes.
	The event tool's GEO checks (poe.geo_event_checks) run against this module's own no-event
	base GEO; their base-tier-a check is replaced by obs-base-round-trip."""
	out: list[dict] = []
	for r in rows:
		obs = r.get("observed")
		if obs is None:
			continue
		a = r["area"]

		def add(cid: str, status: str, detail: str, area: int = a) -> None:
			out.append({"id": cid, "status": status, "detail": detail, "area": area})

		raw = (folder / geo_name(a)).read_bytes()
		base_built = r["base_built"]
		base_ok = Geo.parse(base_built).build() == base_built
		add("obs-base-round-trip", PASS if base_ok else FAIL,
			"the module's no-event base GEO for this area round-trips through geo.Geo"
			if base_ok else "the no-event base GEO for this area does not round-trip")
		for c in poe.geo_event_checks(raw, Geo.parse(base_built), obs["events"],
									  PASS if base_ok else FAIL):
			if c["id"] != "base-tier-a":
				add("obs-" + c["id"], c["status"], c["detail"])
		g = Geo.parse(raw)
		st, det = strg_refs_check(g, obs["events"])
		add("obs-strg-refs-exist", st, det)
		entry_cells = [c for n in obs["not_converted"] if n["reason"] == R_AREA_ENTRY
					   for c in n["cells_por"]]
		if entry_cells:
			hooked = [(x, y) for x, y in entry_cells if g.cell_special(y, x)]
			add("obs-area-entry-unhooked", FAIL if hooked else PASS,
				"%d area-entry cell(s) carry no per-cell hook%s"
				% (len(entry_cells), "" if not hooked else "; hooked: %s" % hooked))
		if obs["entry"] is not None:
			tmp: list[dict] = []
			poe1.entry_cells_unhooked(tmp, g, obs["entry"])
			for c in tmp:
				add("obs-" + c["id"], c["status"], c["detail"])
		add("obs-cell-accounting", PASS,
			"%d nonzero plane-2 cells: %d hooked, %d not hooked (each not-hooked group has a reason)"
			% (obs["nonzero_cells"], obs["cells_hooked"], obs["cells_not_hooked"]))
	return out


# --------------------------------------------------------------------------
# Wall manifests (--wall-manifests only; read only)
# --------------------------------------------------------------------------

def read_wall_manifest(path: Path, geo: int) -> dict:
	"""One area-N.json. Refuses by file name: not JSON, not an object, any key other than
	wall_bindings (a start key is refused), no wall_bindings, or a binding por_to_frua.load_manifest
	rejects. The binding check is pf.load_manifest's own; nothing is re-implemented here."""
	name = path.name
	try:
		raw = path.read_bytes()
	except OSError as exc:
		raise Refusal("%s unreadable: %s" % (name, exc))
	try:
		doc = json.loads(raw.decode("utf-8"))
	except (UnicodeDecodeError, ValueError) as exc:
		raise Refusal("%s is not JSON: %s" % (name, exc))
	if not isinstance(doc, dict):
		raise Refusal("%s: a manifest must be a JSON object" % name)
	for key in doc:
		if key not in WALL_KEYS:
			raise Refusal("%s: key %r is not allowed with --wall-manifests (only %s; a start "
						  "key is refused)" % (name, key, ", ".join(WALL_KEYS)))
	if "wall_bindings" not in doc:
		raise Refusal("%s: wall_bindings is missing" % name)
	try:
		man = pf.load_manifest(path)
	except pf.Refusal as exc:
		raise Refusal("%s: %s" % (name, exc))
	if man["start"] is not None:          # unreachable after the key check; kept as a guard
		raise Refusal("%s: a start is not allowed with --wall-manifests" % name)
	rel = _rel(path)
	if rel == "(outside the repository)":          # keep the file name, never the folder
		rel = rel + "/" + name
	return {"geo": geo, "file": name, "path": rel, "sha256": pf.sha256_hex(raw),
			"bindings": dict(sorted(man["wall_bindings"].items())),
			"door_bindings": dict(sorted(man["door_bindings"].items())),   # {} when absent
			"art_sets": man["art_sets"]}          # tuple (A, B, C), or None when the key is absent


def load_wall_manifests(directory: Path) -> dict:
	"""Every DIR/area-N.json, N = PoR area = GEO number 1..GEO_COUNT. Refuses (nothing written)
	when DIR is missing, holds no manifest at all, or holds an area-N.json whose N is not a GEO
	number or whose name is not canonical. Returns {"dir", "found": {geo: rec}, "missing": [geo]}."""
	d = Path(directory)
	if not d.is_dir():
		raise Refusal("--wall-manifests is not a folder")
	found: dict[int, dict] = {}
	for p in sorted(d.iterdir(), key=lambda q: q.name):
		m = WALL_MANIFEST_RE.fullmatch(p.name) if p.is_file() else None
		if m is None:
			continue                       # other files in DIR are ignored
		n = int(m.group(1))
		if p.name != WALL_MANIFEST_NAME % n or not (1 <= n <= GEO_COUNT):
			raise Refusal("%s is not a manifest name: expected area-1.json .. area-%d.json (PoR area = GEO number)"
						  % (p.name, GEO_COUNT))
		found[n] = read_wall_manifest(p, n)
	if not found:
		raise Refusal("--wall-manifests folder holds no area-N.json manifest; nothing was written")
	missing = [g for g in range(1, GEO_COUNT + 1) if g not in found]
	return {"dir": _rel(d), "found": found, "missing": missing}


def wall_summary(loaded: dict, rows: list[dict]) -> dict:
	"""Per GEO (PoR area) and per FRUA area: the manifest used, its sha256, the slots bound, and
	which bound slots the block actually uses. Every entry carries the label; none is verified."""
	geos = {}
	for g in range(1, GEO_COUNT + 1):
		rec = loaded["found"].get(g)
		geos[g] = {"geo": g, "manifest": rec["path"] if rec else None,
				   "file": rec["file"] if rec else None,
				   "sha256": rec["sha256"] if rec else None,
				   "slots_mapped": len(rec["bindings"]) if rec else 0,
				   "bindings": rec["bindings"] if rec else {},
				   "door_bindings": rec["door_bindings"] if rec else {},
				   "blocks": sum(1 for r in rows if r["geo"] == g),
				   "status": "manifest" if rec else "identity (no manifest)",
				   "label": WALL_LABEL}
		if rec and rec["art_sets"] is not None:   # only when the manifest has the key
			geos[g]["art_sets"] = list(rec["art_sets"])
	areas = {}
	for r in rows:
		g_entry = geos[r["geo"]]
		used = sorted(pf.slot_counts(r["src"]["cells"]))
		bound = g_entry["bindings"]
		areas[r["area"]] = {"area": r["area"], "geo": r["geo"], "block_id": r["block"],
							"manifest": g_entry["manifest"], "sha256": g_entry["sha256"],
							"status": g_entry["status"], "label": WALL_LABEL,
							"slots_mapped": g_entry["slots_mapped"],
							"used_slots_mapped": [s for s in used if s in bound],
							"bound_slots_not_in_block": [s for s in sorted(bound) if s not in used]}
		if "art_sets" in g_entry:
			areas[r["area"]]["art_sets"] = g_entry["art_sets"]
	return {"dir": loaded["dir"], "label": WALL_LABEL, "hypothesis": True,
			"geos": geos, "areas": areas, "missing": loaded["missing"]}


def verify_walls(folder: Path, rows: list[dict], nowall_rows: list[dict]) -> list[dict]:
	"""Per area, on the written GEO, against the same block decoded with no manifest:
	walls-mapped (every wall side: low nibble = the manifest mapping of its source slot, high
	nibble as the no-manifest run), walls-other-bytes (HDR, ENCR, STRG, cell bytes 4..5 equal),
	walls-art-sets (HDR[4..13] is ART_BLOCK; each nibble's group names the set it refers to).
	Read only."""
	checks: list[dict] = []
	nowall = {r["area"]: r for r in nowall_rows}
	for r in rows:
		a = r["area"]

		def add(cid: str, status: str, detail: str, area: int = a) -> None:
			checks.append({"id": cid, "status": status, "detail": detail, "area": area})

		try:
			raw = (folder / geo_name(a)).read_bytes()
			g = Geo.parse(raw)
			base = Geo.parse(nowall[a]["built"])
		except (OSError, KeyError, GeoError, ValueError, IndexError, struct.error) as exc:
			for cid in ("walls-mapped", "walls-other-bytes", "walls-art-sets"):
				add(cid, FAIL, "the written GEO does not parse: %s" % exc)
			continue
		wmap = r["wall_map"]
		dmap = r.get("door_map", {})
		by_xy = {(c["x"], c["y"]): c for c in r["src"]["cells"]}
		sides = changed = 0
		bad: list[str] = []
		written = Counter()
		for col in range(g.width):
			for row in range(g.height):
				x, y = row, col           # build_openua_geo: source (x, y) -> cell(col=y, row=x)
				c = by_xy.get((x, y))
				if c is None:
					bad.append("no source cell (%d,%d)" % (x, y))
					continue
				cell, bcell = g.cell(col, row), base.cell(col, row)
				for d, k in enumerate(("N", "E", "S", "W")):
					slot, door = c["edges"][k]
					want_low = 0 if slot == 0 else pf._nibble_for_edge(slot, door, wmap, dmap)
					sides += 1
					if want_low != slot:
						changed += 1
					if (bcell[d] & 0x0F) != slot:
						bad.append("no-manifest run is not the identity at (x=%d,y=%d) %s" % (x, y, k))
					want = (bcell[d] & 0xF0) | want_low
					if cell[d] != want:
						bad.append("(x=%d,y=%d) %s: wrote 0x%02x, want 0x%02x (slot %d -> nibble %d)"
									% (x, y, k, cell[d], want, slot, want_low))
					if cell[d] & 0x0F:
						written[cell[d] & 0x0F] += 1
		status = FAIL if bad else PASS
		shown = "; ".join(bad[:5]) + (" (+%d more)" % (len(bad) - 5) if len(bad) > 5 else "")
		add("walls-mapped", status,
			("%d wall sides checked; %d carry a nibble other than their source slot. Low nibble = "
			 "manifest mapping of the source slot (identity without a manifest); high nibble as the "
			 "no-manifest run." % (sides, changed)) if not bad else shown)

		asets = r.get("art_sets")               # None: no art_sets for this GEO
		eff = pf.binding_sets(asets)
		other = []
		if asets is None:
			hdr_diff = g.hdr != base.hdr
		else:                                   # HDR[4..6] is checked by walls-art-sets
			hdr_diff = g.hdr[:4] + g.hdr[7:] != base.hdr[:4] + base.hdr[7:]
		if hdr_diff:
			other.append("HDR")
		if g.encr != base.encr:
			other.append("ENCR")
		if g.strg != base.strg:
			other.append("STRG")
		cells_bad = sum(1 for col in range(g.width) for row in range(g.height)
						if g.cell(col, row)[4:] != base.cell(col, row)[4:])
		if cells_bad:
			other.append("%d cell(s) byte 4..5" % cells_bad)
		add("walls-other-bytes", FAIL if other else PASS,
			(("HDR, ENCR, STRG and cell bytes 4..5 equal the run without manifests" if asets is None else
			  "HDR except 4..6 (checked by walls-art-sets), ENCR, STRG and cell bytes 4..5 equal "
			  "the run without manifests")
			 if not other else "differs from the run without manifests: %s" % ", ".join(other)))

		# The written header must name the GEO's art sets: HDR[4..6] = eff (the manifest's
		# art_sets, or dsn.ART_BLOCK's 5, 8, 1), HDR[7..13] = dsn.ART_BLOCK[3:].
		art_ok = bytes(g.hdr[4:14]) == bytes(eff) + bytes(ART_BLOCK[pf.ART_SET_COUNT:])
		set_bad = [n for n in written if g.hdr[4 + (n - 1) // 5] != eff[(n - 1) // 5]]
		used_txt = ", ".join("%d (set %d facet %d) x%d" % (n, eff[(n - 1) // 5], (n - 1) % 5, written[n])
							 for n in sorted(written)) or "none"
		if asets is None:
			ok_txt = "HDR[4..13] is dsn.ART_BLOCK; the nibbles used name: %s" % used_txt
			bad_txt = "HDR[4..13] %s" % ("is not dsn.ART_BLOCK" if not art_ok else "is dsn.ART_BLOCK")
		else:
			ok_txt = ("HDR[4..6] is the manifest's art_sets %s and HDR[7..13] is dsn.ART_BLOCK; "
					  "the nibbles used name: %s" % (list(asets), used_txt))
			bad_txt = "HDR[4..13] is not the manifest's art_sets %s followed by dsn.ART_BLOCK[3:]" % (list(asets),)
		add("walls-art-sets", PASS if (art_ok and not set_bad) else FAIL,
			ok_txt if (art_ok and not set_bad) else
			"%s; nibbles naming a set the HDR does not hold: %s" % (bad_txt, sorted(set_bad)))
	return checks


# --------------------------------------------------------------------------
# Decode, write, read back
# --------------------------------------------------------------------------

def decode_module(install: Path, start: tuple[int, int, int],
				  wall_maps: Optional[dict] = None,
				  art_sets: Optional[dict] = None,
				  flag2_passability: Optional[int] = None,
				  door_maps: Optional[dict] = None,
				  door1_passability: Optional[int] = None) -> list[dict]:
	"""Decode every block (no folder yet). Any refusal refuses the whole design.
	wall_maps {GEO number: {slot: nibble}} (only with --wall-manifests) binds each block's
	walls through por_to_frua.build_area; a GEO missing from it keeps the identity mapping.
	art_sets {GEO number: (A, B, C)} (only with a manifest's art_sets key) sets that GEO's
	HDR[4..6]; a GEO missing from it keeps dsn.ART_BLOCK's 5, 8, 1."""
	rows = []
	for g, b, area in MODULE_TABLE:
		src = pf.read_source_block(install, g, b)
		is_start = (g, b) == START_KEY
		st = start if is_start else None
		info = pf.check_start_cell(src["cells"], st) if st is not None else None
		wmap = dict((wall_maps or {}).get(g, {}))
		dmap = dict((door_maps or {}).get(g, {}))
		asets = (art_sets or {}).get(g)
		geo = pf.build_area(src["cells"], st, wmap, asets,
							flag2_passability=flag2_passability,
							door_map=dmap, door1_passability=door1_passability)
		built = geo.build()
		if len(built) != GEO_SIZE:
			raise Refusal("internal: area %d built %d bytes" % (area, len(built)))
		rows.append({"geo": g, "block": b, "area": area, "src": src,
					 "start": st, "start_info": info, "geo_obj": geo,
					 "built": built, "is_start": is_start, "wall_map": wmap,
					 "door_map": dmap, "art_sets": asets})
	return rows


def _decode_and_observe(install: Path, start: tuple[int, int, int], observed_events: bool,
						wall_maps: Optional[dict], art_sets: Optional[dict] = None,
						area_entry_values=(),
						flag2_passability: Optional[int] = None,
						door_maps: Optional[dict] = None,
						door1_passability: Optional[int] = None) -> tuple[list[dict], Optional[dict]]:
	"""decode_module, then the observed-text events when asked. With no wall_maps this is the
	run that existed before --wall-manifests; the reference run for walls-other-bytes is the same
	call with no wall_maps (and no art_sets). flag2_passability is the opt-in door-2 candidate.
	door_maps (manifest door_bindings) and door1_passability (door flag 1 byte) are passed on."""
	rows = decode_module(install, start, wall_maps, art_sets, flag2_passability=flag2_passability,
						 door_maps=door_maps, door1_passability=door1_passability)
	observed = (apply_observed(install, rows, area_entry_values) if observed_events else None)
	return rows, observed


def geo_name(area: int) -> str:
	return "GEO%03d.DAT" % area


def verify_module(folder: Path, rows: list[dict], start: tuple[int, int, int]) -> list[dict]:
	"""Tier A on the written bytes: folder-level checks once, then each area read
	back. Every row carries `area` (None for folder-level rows). Read only."""
	checks: list[dict] = []

	def add(cid: str, status: str, detail: str, area: Optional[int] = None) -> None:
		checks.append({"id": cid, "status": status, "detail": detail, "area": area})

	smoke = pls.validate_folder(folder)
	for c in smoke["checks"]:
		add(c["id"], c["status"], c["detail"])

	try:
		fields = pg.parse_game001((folder / "GAME001.DAT").read_bytes())
	except (OSError, pg.Game001Error) as exc:
		fields, why = None, str(exc)
	if fields is None:
		add("game001-readback", FAIL, "GAME001.DAT unreadable: %s" % why)
	else:
		ok = (fields["start_area"] == START_AREA and fields["start_entry"] == 1
			  and fields["title"] == TITLE[:pg.TITLE_MAX])
		add("game001-readback", PASS if ok else FAIL,
			"read back start area %d, entry %d, title %r; written area %d, entry 1, title %r"
			% (fields["start_area"], fields["start_entry"], fields["title"],
			   START_AREA, TITLE[:pg.TITLE_MAX]))

	expected = sorted(["GAME001.DAT"] + [geo_name(r["area"]) for r in rows])
	listed = sorted(os.listdir(folder))
	add("files-exact", PASS if listed == expected else FAIL,
		"folder holds exactly the GAME001.DAT and %d GEO files" % len(rows)
		if listed == expected else
		"folder holds %d names, expected %d" % (len(listed), len(expected)))

	for r in rows:
		a = r["area"]
		path = folder / geo_name(a)
		raw = path.read_bytes() if path.is_file() else b""
		try:
			geo = Geo.parse(raw)
			parses = True
		except (GeoError, ValueError, IndexError, struct.error):
			geo, parses = None, False
		round_trip = parses and geo.build() == raw
		add("geo-round-trip", PASS if round_trip else FAIL,
			"geo.Geo.parse then build() reproduces the file byte for byte"
			if round_trip else "geo.Geo.parse or build() does not reproduce the file", a)
		add("geo-matches-built", PASS if raw == r["built"] else FAIL,
			"file bytes equal the in-memory build" if raw == r["built"]
			else "file bytes differ from the in-memory build", a)
		if not r["is_start"]:
			add("start-readback", NOT_CLAIMED,
				"start unbound: GEO entry 0 is zero and no start cell is claimed", a)
		elif geo is None:
			add("start-readback", FAIL, "GEO did not parse; entry point unreadable", a)
		else:
			read = geo.entry_point(0)
			add("start-readback", PASS if read == start else FAIL,
				"GEO entry 0 reads (x=%d, y=%d, facing %d); written (x=%d, y=%d, facing %d)"
				% (read[0], read[1], read[2], start[0], start[1], start[2]), a)
	checks.extend(observed_checks(folder, rows))
	return checks


def tier_verdict(checks: list[dict]) -> str:
	return FAIL if any(c["status"] == FAIL for c in checks) else PASS


def per_area_geo_counts(install: Path) -> dict[int, dict]:
	"""WALLDEF and ECL summaries are per GEO file, so each is counted once per GEO."""
	out = {}
	for g in range(1, GEO_COUNT + 1):
		out[g] = {"walldef": pf.walldef_summary(install, g),
				  "ecl": pf.ecl_summary(install, g)}
	return out


# --------------------------------------------------------------------------
# Reports (deterministic)
# --------------------------------------------------------------------------

def _area_status(checks: list[dict], area: int) -> str:
	mine = [c for c in checks if c["area"] == area]
	return FAIL if any(c["status"] == FAIL for c in mine) else PASS


def _observed_lines(obs: dict) -> list[str]:
	"""One area's observed-text events, with the cell accounting and every not-hooked reason."""
	L = []
	L.append("- observed-text events (labels: %s and hypothesis; table `%s`, sha256 %s; census "
			 "agrees with the install: %d nonzero cells over %d values):"
			 % (OBS_LABEL, obs["table"]["path"], obs["table"]["sha256"],
				obs["table"]["census"]["nonzero_cells"], obs["table"]["census"]["values"]))
	L.append("  - events added: %d. Nonzero plane-2 cells: %d; hooked: %d; not hooked: %d (reasons below)."
			 % (len(obs["events"]), obs["nonzero_cells"], obs["cells_hooked"], obs["cells_not_hooked"]))
	for e in obs["events"]:
		cells = " ".join("(%d,%d)" % (x, y) for x, y in e["por_cells"])
		L.append("  - event %d (%s, %s): value %d, string text id %d, %d chars%s; hooked on %d cell(s) "
				 "PoR (x,y): %s. Text: %r"
				 % (e["index"], e["label"], "hypothesis", e["value"], e["text_id"], e["chars"],
					", thin (fewer than 3 specific-string ok walks)" if e["thin"] else "",
					e["cells_hooked"], cells, e["string"]))
	for n in obs["not_converted"]:
		L.append("  - not hooked: value %d, %d cell(s), reason %s: %s"
				 % (n["value"], n["cells"], n["reason"], n["detail"]))
	return L


def status_text(ctx: dict) -> str:
	"""The status line. Unchanged without the options; each option adds its own clause."""
	text = STATUS_OBSERVED if ctx.get("observed") is not None else STATUS
	if ctx.get("wall") is not None:
		text += "; with wall manifests (" + WALL_LABEL + ")"
	return text


def _wall_area_line(r: dict, wall: dict) -> str:
	"""The wall-manifest line of one block: its GEO's manifest (or the identity mapping)."""
	a = wall["areas"][r["area"]]
	if a["manifest"] is None:
		return ("- wall manifest: none for GEO%d; identity mapping (listed as such). Label: %s."
				% (r["geo"], WALL_LABEL))
	return ("- wall manifest: `%s` (sha256 %s), GEO%d; %d slot(s) mapped, %d of them used by this block%s. "
			"Label: %s. Applied to every block of GEO%d: hypothesis (see the wall-manifest section)."
			% (a["manifest"], a["sha256"], r["geo"], a["slots_mapped"], len(a["used_slots_mapped"]),
			   "" if not a["bound_slots_not_in_block"] else
			   "; bound but unused here: %s" % ", ".join(str(s) for s in a["bound_slots_not_in_block"]),
			   WALL_LABEL, r["geo"]))


def _wall_section(wall: dict) -> list[str]:
	L = ["## Wall manifests (--wall-manifests)", ""]
	L.append("Label: %s. Each manifest is an automatic suggestion from tools/por_wallset_match.py "
			 "(its set-to-block assignment is a hypothesis; docs/por-wallset-match.md U1, U2). Nothing "
			 "here was loaded or run by OpenUA; tier-a is structural only." % WALL_LABEL)
	L.append("")
	with_art = any("art_sets" in e for e in wall["geos"].values())
	L.append("Folder `%s`: %s read (a `start` key is refused). PoR area N is "
			 "GEO N, so `area-N.json` applies to every block of GEO N."
			 % (wall["dir"], "the `wall_bindings` and `art_sets` keys are" if with_art
				else "only the `wall_bindings` key is"))
	L.append("")
	L.append("| PoR area (GEO) | manifest | sha256 | slots mapped | blocks | status | label |")
	L.append("|---:|---|---|---:|---:|---|---|")
	for g in sorted(wall["geos"]):
		e = wall["geos"][g]
		L.append("| %d | %s | %s | %d | %d | %s | %s |"
				 % (g, "`%s`" % e["manifest"] if e["manifest"] else "none",
					e["sha256"] or "-", e["slots_mapped"], e["blocks"], e["status"], WALL_LABEL))
	L.append("")
	for g in sorted(wall["geos"]):
		e = wall["geos"][g]
		if e["manifest"] is not None:
			pairs = ", ".join("slot %d -> nibble %d" % (int(s), n) for s, n in sorted(e["bindings"].items(), key=lambda kv: int(kv[0])))
			L.append("- GEO%d bindings (%s): %s." % (g, WALL_LABEL, pairs))
			if e.get("door_bindings"):
				dpairs = ", ".join("slot %d -> nibble %d" % (int(s), n)
								   for s, n in sorted(e["door_bindings"].items(), key=lambda kv: int(kv[0])))
				L.append("- GEO%d door_bindings (door flag >= 1; %s): %s." % (g, WALL_LABEL, dpairs))
			if "art_sets" in e:
				L.append("- GEO%d art_sets (%s): HDR[4..6] = %s (groups 0, 1, 2); HDR[7..13] = dsn.ART_BLOCK[3:]."
						 % (g, WALL_LABEL, ", ".join(str(v) for v in e["art_sets"])))
	if wall["missing"]:
		L.append("- no manifest for GEO %s: identity mapping (every PoR slot keeps its number)."
				 % ", ".join(str(g) for g in wall["missing"]))
	L.append("- " + WALL_HYPOTHESIS + ".")
	L.append("- Checks per area: `walls-mapped`, `walls-other-bytes`, `walls-art-sets` (see the design "
			 "checks and the per-area lists).")
	L.append("")
	return L


def _area_lines(r: dict, ctx: dict) -> list[str]:
	a = r["area"]
	src = r["src"]
	L = []
	L.append("### Area %d: GEO%d.DAX block %d (file `%s/%s`)"
			 % (a, r["geo"], r["block"], ctx["design"] + ".DSN", geo_name(a)))
	L.append("")
	L.append("- source: %s, block id %d, TOC index %d, %d raw bytes, decoded sha256 %s, file sha256 %s"
			 % (src["dax_name"], src["block_id"], src["toc_index"], src["raw_size"],
				src["decoded_sha256"], src["dax_sha256"]))
	if r["start"] is None:
		L.append("- start: unbound (this area claims no start cell).")
	else:
		x, y, f = r["start"]
		L.append("- start: bound at source cell x=%d, y=%d, facing %s (code %d), from %s."
				 % (x, y, pm.facing_name(f), f, ctx["start_source"]))
		L.append("- start cell has an unconditional exit: %s."
				 % ("yes" if r["start_info"]["unconditional_exit"]
					else "no (no edge is open or an auto-door)"))
	rc = ctx["rules"][a]
	L.append("- geometry (converted): 256 cells, 1024 edges. Edge rules: open %d, solid %d, "
			 "auto-door %d, locked %d, door3-unresolved %d."
			 % (rc["open"], rc["solid"], rc["auto-door"], rc["locked"], rc["door3-unresolved"]))
	L.append("- plane-2 descriptor (not mapped) is non-zero in %d cells: LOST."
			 % ctx["descriptor_cells"][a])
	L.append("- placement: source x -> row, source y -> column (one-route transpose fit, not validated).")
	if ctx.get("wall") is not None:
		L.append(_wall_area_line(r, ctx["wall"]))
	L.append("- walls:")
	wl = ctx["wall_lines"][a]
	if wl:
		L += ["  " + line for line in wl]
	else:
		L.append("  - no wall slots in this block")
	if r.get("observed") is not None:
		L += _observed_lines(r["observed"])
	elif ctx.get("observed") is not None:
		L.append("- observed-text events: none (no observed-text table covers GEO%d.DAX block %d; "
				 "--observed-events covers GEO2.DAX/20 and GEO1.DAX/18 only)." % (r["geo"], r["block"]))
	L.append("- not converted (lost):")
	L.append("  - art: not emitted (option A). PoR WALLDEF and 8X8D art is LOST. Walls show FRUA stone and wood. "
			 "Every slot above is an unverified binding.")
	wd = ctx["counts"][r["geo"]]["walldef"]
	if wd["counted"]:
		L.append("  - candidate table for GEO%d (WALLDEF%d.DAX, shared by every block of this GEO): %d blocks "
				 "(%d rowed, %d flagged), %d rowed records. Per-record only; no slot is bound."
				 % (r["geo"], r["geo"], wd["blocks"], wd["rowed_blocks"], wd["flagged_blocks"], wd["records"]))
	else:
		L.append("  - candidate table: not counted (%s)." % wd["reason"])
	ecl = ctx["counts"][r["geo"]]["ecl"]
	obs_events = bool(r.get("observed") and r["observed"]["events"])
	if ecl["counted"]:
		tail_ev = ("Only the observed-text events listed below are written; the other ECL events are not. LOST."
				   if obs_events else "No event is written (ENCR is empty). LOST.")
		tail_st = ("Only the observed-text strings listed below are written; the other inline strings are not. LOST."
				   if obs_events else "No string is written (STRG is empty). LOST.")
		L.append("  - events: %s (shared by every block of GEO%d) has %d blocks (%d ok). Which ECL block "
				 "belongs to this block is not established. %s"
				 % (ecl["archive"], r["geo"], ecl["blocks_total"], ecl["blocks_ok"], tail_ev))
		L.append("  - strings: %d inline string payloads in the whole %s census (%d readable under the "
				 "unaccepted codec; framing unverified). %s"
				 % (ecl["payloads"], ecl["archive"], ecl["readable"], tail_st))
	elif obs_events:
		L.append("  - events and strings: not counted (%s). Only the observed-text events and strings listed "
				 "below are written. LOST." % ecl["reason"])
	else:
		L.append("  - events and strings: not counted (%s). ENCR and STRG are empty. LOST." % ecl["reason"])
	L.append("  - monsters and encounters: not counted (no monster decoder in the repo). LOST.")
	L.append("  - transitions: none. No Passage event is written, so no PoR transfer from this block is mapped. LOST.")
	L.append("  - items, treasure, shops, music: not converted. LOST.")
	L.append("- checks:")
	for c in ctx["checks"]:
		if c["area"] == a:
			L.append("  - %s `%s`: %s" % (c["status"], c["id"], c["detail"]))
	L.append("- area verdict: %s" % _area_status(ctx["checks"], a))
	L.append("")
	return L


def _observed_section(obs: dict) -> list[str]:
	L = ["## Observed-text events (--observed-events)", ""]
	L.append("Labels: %s (each value-to-string pair is an observation from live probes, not a decoded "
			 "ECL trigger) and hypothesis (the event id to ECL code mapping and the cell placement "
			 "are not established). Nothing here was loaded or run by OpenUA; tier-a is structural only."
			 % OBS_LABEL)
	L.append("")
	L.append("| FRUA area | source block | events | nonzero cells | hooked | not hooked |")
	L.append("|---:|---|---:|---:|---:|---:|")
	for area in sorted(obs["records"]):
		rec = obs["records"][area]
		L.append("| %d | %s | %d | %d | %d | %d |"
				 % (area, rec["block_key"], len(rec["events"]), rec["nonzero_cells"],
					rec["cells_hooked"], rec["cells_not_hooked"]))
	L.append("")
	L.append("- " + poe.OBSERVATION)
	L.append("- " + poe1.OBSERVATION)
	L.append("")
	return L


def render_loss_report(ctx: dict) -> str:
	L = []
	L.append("# Tier A loss report: %s (Pool of Radiance GEO1..GEO8, %d blocks)"
			 % (ctx["design"], len(ctx["rows"])))
	L.append("")
	L.append("Status: %s." % status_text(ctx))
	L.append("Nothing here was loaded or run by OpenUA. Tier A is the loader-equivalent host check, "
			 "not a runtime claim. playable: false. tier_c: %s." % TIER_C)
	L.append("")
	L.append("## Design")
	L.append("")
	L.append("- title: %r; design folder `%s.DSN`; %d areas (cap %d)."
			 % (TITLE, ctx["design"], len(ctx["rows"]), DESIGN_AREA_CAP))
	L.append("- start area %d (GEO2 block 20), entry 1. GAME001 bytes 48 and 49."
			 % START_AREA)
	L.append("- start: (x=%d, y=%d, facing %s) from %s."
			 % (ctx["start"][0], ctx["start"][1], pm.facing_name(ctx["start"][2]), ctx["start_source"]))
	L.append("- writer defaults in GAME001 (XP %d, platinum %d, equipment %d) are dsn.Design defaults, not PoR values."
			 % (ctx["defaults"]["xp"], ctx["defaults"]["platinum"], ctx["defaults"]["equipment"]))
	L.append("")
	L.append("## Area number map (deterministic)")
	L.append("")
	L.append("Area = 5 + position in MODULE_TABLE (sorted by GEO, then block id). The number is fixed in code.")
	L.append("")
	L.append("| FRUA area | PoR source | block id | TOC index | start | file | area tier-a |")
	L.append("|---:|---|---:|---:|---|---|---|")
	for r in ctx["rows"]:
		st = "yes" if r["is_start"] else "-"
		L.append("| %d | GEO%d.DAX | %d | %d | %s | `%s` | %s |"
				 % (r["area"], r["geo"], r["block"], r["src"]["toc_index"], st,
					geo_name(r["area"]), _area_status(ctx["checks"], r["area"])))
	L.append("")
	L.append("## Engine restrictions on the area numbers")
	L.append("")
	areas = [r["area"] for r in ctx["rows"]]
	L.append("- count: %d of %d allowed areas per design." % (len(areas), DESIGN_AREA_CAP))
	L.append("- range: %d..%d. Engine addressing is 0..%d (boot.c jt127, (unsigned char) num; "
			 "por_dsn_load_smoke.ENGINE_MAX_AREA): %s."
			 % (min(areas), max(areas), ENGINE_MAX_AREA,
				"all within" if max(areas) <= ENGINE_MAX_AREA else "AREAS ABOVE THE RANGE"))
	overland = sorted(a for a in areas if a < DUNGEON_MIN_AREA)
	L.append("- overland vs dungeon: levels 1..4 take the overland path, 5 and up the dungeon path "
			 "(boot.c jt948; docs/por-save-geo-join-runtime-2026-11-18.md). Areas below %d in this design: %s."
			 % (DUNGEON_MIN_AREA, ", ".join(str(a) for a in overland) if overland else "none"))
	L.append("- the start area is %d (dungeon). The PoR GEO2 number 2 is NOT used as a FRUA area number: "
			 "as a FRUA start it would be overland (level 2)." % START_AREA)
	L.append("- open: the dungeon-mode threshold is cited from a code comment (dsn.py; docs Q12) and "
			 "is not checked by any test here.")
	L.append("- the design does not reserve or collide with the install's files: art is root-fallback "
			 "(option A), and no transition or GEO name outside GEO<NNN>.DAT is written.")
	L.append("")
	if ctx.get("observed") is not None:
		L += _observed_section(ctx["observed"])
	if ctx.get("wall") is not None:
		L += _wall_section(ctx["wall"])
	L.append("## Per-area conversion and loss")
	L.append("")
	for r in ctx["rows"]:
		L += _area_lines(r, ctx)
	L.append("## Checks (design-level)")
	L.append("")
	for c in ctx["checks"]:
		if c["area"] is None:
			L.append("- %s `%s`: %s" % (c["status"], c["id"], c["detail"]))
	L.append("")
	L.append("## Overrides")
	L.append("")
	if ctx.get("wall") is not None:
		with_art = any("art_sets" in e for e in ctx["wall"]["geos"].values())
		L.append("- %s, from --wall-manifests (the wall-manifest section above): each GEO's "
				 "manifest on every block of that GEO. No start override; the start is --start only."
				 % ("wall_bindings and art_sets" if with_art else "wall_bindings only"))
	else:
		L.append("- none. This tool takes no wall or start override file; the start is --start only.")
	L.append("")
	L.append("## Files written")
	L.append("")
	for f in ctx["files"]:
		L.append("- `%s` %d bytes sha256 %s" % (f["path"], f["bytes"], f["sha256"]))
	L.append("")
	L.append("tier-a: %s" % ctx["verdict"])
	L.append("playable: false")
	L.append("tier_c: %s" % TIER_C)
	L.append("")
	return "\n".join(L)


def render_sidecar(ctx: dict) -> str:
	doc = {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": status_text(ctx),
		"playable": False,
		"tier_c": TIER_C,
		"design": ctx["design"],
		"title": TITLE,
		"start_area": START_AREA,
		"start_entry": 1,
		"start": {"x": ctx["start"][0], "y": ctx["start"][1], "facing": ctx["start"][2],
				  "source": ctx["start_source"]},
		"engine": {"area_cap": DESIGN_AREA_CAP, "dungeon_min_area": DUNGEON_MIN_AREA,
				   "engine_max_area": ENGINE_MAX_AREA},
		"areas": [{
			"area": r["area"], "geo": r["geo"], "block_id": r["block"],
			"toc_index": r["src"]["toc_index"], "raw_size": r["src"]["raw_size"],
			"decoded_sha256": r["src"]["decoded_sha256"],
			"dax_sha256": r["src"]["dax_sha256"],
			"file": "%s/%s" % (ctx["design"] + ".DSN", geo_name(r["area"])),
			"is_start": r["is_start"],
			"start": None if r["start"] is None else
				{"x": r["start"][0], "y": r["start"][1], "facing": r["start"][2]},
			"status": _area_status(ctx["checks"], r["area"]),
			"checks": {c["id"]: c["status"] for c in ctx["checks"] if c["area"] == r["area"]},
		} for r in ctx["rows"]],
		"checks": ctx["checks"],
		"verdict": ctx["verdict"],
		"files": ctx["files"],
	}
	if ctx.get("observed") is not None:
		doc["observed_events"] = {
			"label": OBS_LABEL, "hypothesis": True,
			"tables": {rec["block_key"]: {"path": rec["table"]["path"],
										  "sha256": rec["table"]["sha256"],
										  "census": rec["table"]["census"]}
					   for rec in ctx["observed"]["records"].values()},
			"areas": {str(area): {k: v for k, v in rec.items() if k != "table"}
					  for area, rec in ctx["observed"]["records"].items()},
		}
	if ctx.get("wall") is not None:
		w = ctx["wall"]
		doc["wall_manifests"] = {
			"label": WALL_LABEL, "hypothesis": True, "dir": w["dir"],
			"missing_geos": w["missing"],
			"geos": {str(g): {k: v for k, v in e.items() if k != "geo"} for g, e in w["geos"].items()},
			"areas": {str(a): v for a, v in w["areas"].items()},
		}
	return json.dumps(doc, indent=2, sort_keys=True) + "\n"


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def generate(install: Path, out: Path, *, start_text: str = DEFAULT_START_TEXT,
			 observed_events: bool = False, wall_manifests: Optional[Path] = None,
			 area_entry_values=(), flag2_passability: Optional[int] = None,
			 door1_passability: Optional[int] = None) -> dict:
	"""Write the design, the loss report and the sidecar. Refusals come before any write.
	wall_manifests (a folder of area-N.json, off by default) binds the walls of each GEO's blocks
	through its manifest; the reference run without manifests is built in memory for the checks.
	area_entry_values (default none; the slice passes (128,)): observed values of area 10 that get
	no per-cell hook (only with observed_events). The default output is unchanged without it.
	flag2_passability (OPT-IN, default None = door flag 2 is passability 15 in every area): the
	candidate encoding for door flag 2, noted in the loss report when set."""
	install = Path(install)
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	if flag2_passability is not None and not (isinstance(flag2_passability, int)
											  and 0 <= flag2_passability <= 15):
		raise Refusal("--candidate-flag2-passable must be 0..15, got %r" % (flag2_passability,))
	if door1_passability is not None and not (isinstance(door1_passability, int)
											  and 0 <= door1_passability <= 15):
		raise Refusal("--door1-passability must be 0..15, got %r" % (door1_passability,))
	out_abs = pf.check_outdir(install, out)
	start = pf.parse_start(start_text)
	check_module_table()
	check_install_toc(install)
	loaded = load_wall_manifests(Path(wall_manifests)) if wall_manifests is not None else None
	# Observed-text events: decided and converted before anything is written, so a refusal
	# here leaves the output folder untouched. Off by default: then no row is changed.
	nowall_rows = None
	if loaded is None:
		rows, observed = _decode_and_observe(install, start, observed_events, None,
											 area_entry_values=area_entry_values,
											 flag2_passability=flag2_passability,
											 door1_passability=door1_passability)
	else:
		# The no-manifest reference takes the same door-1 option, so the checks compare only the
		# wall nibble that a manifest changes.
		nowall_rows, _nowall_obs = _decode_and_observe(install, start, observed_events, None,
													   area_entry_values=area_entry_values,
													   flag2_passability=flag2_passability,
													   door1_passability=door1_passability)
		wall_maps = {g: rec["bindings"] for g, rec in loaded["found"].items()}
		door_maps = {g: rec["door_bindings"] for g, rec in loaded["found"].items()
					 if rec["door_bindings"]}
		art_sets = {g: rec["art_sets"] for g, rec in loaded["found"].items()
					if rec["art_sets"] is not None}
		rows, observed = _decode_and_observe(install, start, observed_events, wall_maps,
											 art_sets or None, door_maps=door_maps or None,
											 area_entry_values=area_entry_values,
											 flag2_passability=flag2_passability,
											 door1_passability=door1_passability)

	out_abs.mkdir(parents=True, exist_ok=True)
	ds = Design(DESIGN_NAME, title=TITLE)
	ds.start_area = START_AREA
	ds.start_entry = 1
	for r in rows:
		ds.add_area(r["area"], r["geo_obj"])
	folder = Path(ds.write(str(out_abs)))

	checks = verify_module(folder, rows, start)
	if loaded is not None:
		checks.extend(verify_walls(folder, rows, nowall_rows))
	verdict = tier_verdict(checks)

	files = []
	for rel in [folder / "GAME001.DAT"] + [folder / geo_name(r["area"]) for r in rows]:
		data = rel.read_bytes()
		files.append({"path": "%s/%s" % (folder.name, rel.name), "bytes": len(data),
					  "sha256": pf.sha256_hex(data)})

	ctx = {
		"design": DESIGN_NAME, "rows": rows, "checks": checks, "verdict": verdict,
		"start": start, "start_source": "--start" if start_text != DEFAULT_START_TEXT else "default",
		"rules": {r["area"]: pf.edge_rule_counts(r["src"]["cells"]) for r in rows},
		"descriptor_cells": {r["area"]: sum(1 for c in r["src"]["cells"] if c["planes"][2])
							 for r in rows},
		"wall_lines": {r["area"]: [pf.wall_line(s, n, r["wall_map"].get(s, s), pf.binding_sets(r["art_sets"]))
								   for s, n in sorted(pf.slot_counts(r["src"]["cells"]).items())]
					   for r in rows},
		"wall": wall_summary(loaded, rows) if loaded is not None else None,
		"counts": per_area_geo_counts(install),
		"defaults": {"xp": ds.xp, "platinum": ds.platinum, "equipment": ds.equipment},
		"files": files,
	}
	if observed is not None:
		ctx["observed"] = {"records": observed}
	loss_text = render_loss_report(ctx)
	if flag2_passability is not None:
		loss_text += ("\n## OPT-IN flag-2 encoding (not the default)\n\n"
					  "Door flag 2 is written as FRUA passability %d in every area instead of 15. "
					  "Status: %s. Door flag 3 is still 15.\n"
					  % (flag2_passability, pm.flag2_candidate_status(flag2_passability)))
	if door1_passability is not None:
		loss_text += ("\n## OPT-IN door flag 1 passability (not the default)\n\n"
					  "Door flag 1 is written as OpenUA passability %d in every area instead of 1. "
					  "Assumption (not a PoR observation): see docs/por-role-facets.md.\n"
					  % door1_passability)
	(out_abs / LOSS_NAME).write_text(loss_text, encoding="utf-8")
	(out_abs / SIDECAR_NAME).write_text(render_sidecar(ctx), encoding="utf-8")
	ctx["folder"] = folder
	return ctx


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Pool of Radiance GEO1..GEO8 (29 blocks) -> one OpenUA design folder "
					"(Tier A: structural, playable: false, tier_c: not-run). Reads the install; "
					"writes only --out.")
	ap.add_argument("--install", type=Path, required=True,
					help="the Pool of Radiance folder or its POOLRAD subfolder (read only)")
	ap.add_argument("--out", type=Path, required=True,
					help="new or empty folder inside a folder named data")
	ap.add_argument("--start", metavar="X,Y,F", default=DEFAULT_START_TEXT,
					help="start cell (column, row) and facing code 0/2/4/6 for area %d; "
						 "default %s" % (START_AREA, DEFAULT_START_TEXT))
	ap.add_argument("--observed-events", action="store_true",
					help="also add the observed-text events of GEO2.DAX/20 (area 10) and "
						 "GEO1.DAX/18 (area 5), labelled observed-only and hypothesis (default: off)")
	ap.add_argument("--wall-manifests", type=Path, metavar="DIR", default=None,
					help="apply DIR/area-N.json (wall_bindings only; PoR area N = GEO N) to every block "
						 "of GEO N. Automatic suggestions, not visually verified (default: off)")
	ap.add_argument("--candidate-flag2-passable", type=int, default=None, metavar="N",
					help="OPT-IN (default: off = passability 15): encode door flag 2 as OpenUA "
						 "passability N (0..15) in every area. See docs/por-locked-doors.md.")
	ap.add_argument("--door1-passability", type=int, default=None, metavar="N",
					help="door flag 1 written as OpenUA passability N (0..15) in every area "
						 "(default: off = 1, the secret-door byte). Assumption; see "
						 "docs/por-role-facets.md.")
	args = ap.parse_args(argv)
	try:
		ctx = generate(args.install, args.out, start_text=args.start,
					   observed_events=args.observed_events, wall_manifests=args.wall_manifests,
					   flag2_passability=args.candidate_flag2_passable,
					   door1_passability=args.door1_passability)
	except pf.Refusal as exc:
		print("por_game_module: refused: %s" % exc, file=sys.stderr)
		return 2
	for r in ctx["rows"]:
		print("  area %2d  GEO%d.DAX block %2d  %s" % (r["area"], r["geo"], r["block"],
													  _area_status(ctx["checks"], r["area"])))
	failed = [c["id"] + ("@%d" % c["area"] if c["area"] is not None else "")
			  for c in ctx["checks"] if c["status"] == FAIL]
	x, y, f = ctx["start"]
	print("start: area %d bound x=%d y=%d facing %s (from %s)"
		  % (START_AREA, x, y, pm.facing_name(f), ctx["start_source"]))
	if ctx.get("observed") is not None:
		for area in sorted(ctx["observed"]["records"]):
			rec = ctx["observed"]["records"][area]
			print("observed-text events: area %d (%s): %d event(s); %d of %d nonzero cells hooked, "
				  "%d not hooked" % (area, rec["block_key"], len(rec["events"]), rec["cells_hooked"],
									 rec["nonzero_cells"], rec["cells_not_hooked"]))
	if ctx.get("wall") is not None:
		for g in sorted(ctx["wall"]["geos"]):
			e = ctx["wall"]["geos"][g]
			if e["manifest"] is None:
				print("wall manifest: GEO%d none; identity mapping" % g)
			else:
				print("wall manifest: GEO%d %s, %d slot(s) mapped (%s)"
					  % (g, e["manifest"], e["slots_mapped"], WALL_LABEL))
	print("tier-a: %s%s" % (ctx["verdict"],
							(" (failed: %s)" % ", ".join(failed)) if failed else ""))
	print("por_game_module: wrote %s, %s and %s"
		  % (ctx["folder"], args.out / LOSS_NAME, args.out / SIDECAR_NAME))
	print("playable: false (structural checks only; nothing was loaded by OpenUA)")
	print("tier_c: %s" % TIER_C)
	return 0 if ctx["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
