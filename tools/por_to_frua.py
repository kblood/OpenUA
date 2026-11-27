#!/usr/bin/env python3
"""Pool of Radiance area -> OpenUA/FRUA design folder: the Tier A generator.

Status: TIER-A GENERATOR, ONE AREA. playable: false. This writes one design
folder (GAME001.DAT plus GEO<NNN>.DAT), a loss report and the manifest actually
used, then runs the loader-equivalent host checks on the written bytes. Nothing
here runs OpenUA or the 68k engine, loads the design, or shows that the area
looks or plays like the original. `tier-a: pass` means the structural checks
passed on the written bytes, and nothing more.

Option A (docs/por-frua-target-mapping.md, section 7, Candidate A): the walls are
FRUA's ROOT art. This tool emits NO art. Every PoR wall slot that the block uses
is listed in the loss report as an `unverified binding`, and the art itself as
`not emitted`.

Source and placement (reused, not re-derived)
  The GEO block is read with tools/por_map.py: parse_dax, select_block,
  rle_decode, decode_gen1_geo, then build_openua_geo. Source cell (x, y) is
  written to OpenUA cell (col=y, row=x), and the start cell is written as the
  entry point with row=x, col=y. This is the one-route transpose fit documented
  in docs/por-converter.md and por_map.build_openua_geo, and it is NOT
  independently validated. The FRUA area is 16x16 (the size the converter has
  always used). The brief asked for 24x24; no 24x24 placement exists in the repo,
  so none is invented here. A 16x16 area fits the 576-cell limit (geo.MAX_CELLS).

Inputs
  --install DIR    the Pool of Radiance folder (or its POOLRAD subfolder). Read only.
  --area N         GEO<N>.DAX, N = 1..8. Also the design's area number (the single-number
                   form, unchanged). FRUA areas 1..4 are overland: this form writes such a
                   design with a warning on stderr (output unchanged).
  --dax-area N --frua-area M
                   the split form (P1): N = the PoR GEO<N>.DAX source (1..8), M = the FRUA area
                   the design is written as (5..999; the design is POR<M>B<block>.DSN, GEO<M>.DAT,
                   start area M). M in 1..4 is refused unless --allow-overland (DOS fails there
                   with DISK READ ERROR at 0,0; docs/gfx-a4h-event-picture-arm.md).
  --block B        block id inside GEO<N>.DAX, 0..255.
  --out DIR        the output folder. It must be new or empty, and must lie inside
                   a folder named `data` (git-ignored). Not inside the install.
  --start X,Y,F    optional start cell: column X and row Y in the 16x16 grid, and
                   facing code F (0=N, 2=E, 4=S, 6=W). Without it the design is
                   written with the start UNBOUND: no start is claimed.
  --manifest FILE  optional JSON override. Only these keys are accepted:
                     "start": [X, Y, F]           same as --start (not both)
                     "wall_bindings": {"S": N}    PoR wall slot S (1..15) written
                                                  as FRUA texture nibble N (1..15)
                     "door_bindings": {"S": N}    optional: same form, applied only to
                                                  edges with door flag >= 1 (the door
                                                  facet). Absent = wall_bindings for them.
                                                  See docs/por-role-facets.md.
                     "art_sets": [A, B, C]        optional: the three FRUA wall-set
                                                  ids (1..16, distinct) written to
                                                  HDR[4..6] (groups 0, 1, 2). Without
                                                  it HDR[4..6] is 5, 8, 1 (ART_BLOCK).
                   Any other key is refused. Every override is echoed in the
                   loss report as `override`.

Outputs (deterministic: no timestamps, no absolute paths)
  OUT/POR<N>B<B>.DSN/GAME001.DAT and GEO<NNN>.DAT   the design folder
  OUT/loss-report.md                                what was converted and what was lost
  OUT/manifest-used.json                            the inputs and overrides actually used

Exit codes
  0  tier-a: pass (every check passed on the written bytes)
  1  tier-a: fail (the design and report are written; the failing checks are named)
  2  refusal: named error, nothing written
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

import por_dsn_load_smoke as pls
import por_ecl_text_catalog as pct
import por_game001 as pg
import por_map as pm
import por_pipeline as pp
import por_view_geo_correlate as pvg
import por_wall_binding as pwb
from dsn import ART_BLOCK, GAME_SIZE, Design
from geo import GEO_SIZE, Geo, GeoError

SCHEMA = "openua.por-to-frua"
SCHEMA_VERSION = 0
TOOL = "tools/por_to_frua.py"
STATUS = "TIER-A GENERATOR (one area; playable: false)"
LOSS_NAME = "loss-report.md"
USED_NAME = "manifest-used.json"

AREAS = tuple(range(1, 9))            # GEO1..GEO8.DAX, as tools/por_pipeline.py
BLOCK_MAX = 255                       # the TOC block id is one byte
GRID = pm.GRID_W                      # 16
FACING_CODES = (0, 2, 4, 6)           # N, E, S, W (pm.FACINGS)
WALL_SLOT_MAX = 15                    # Gen1 wall slot 0..15; 0 = no wall
ART_SET_MIN, ART_SET_MAX = 1, 16      # wallset_for_id (boot.c:13591): ids 1..9 DB, 10..16 DC
ART_SET_COUNT = 3                     # HDR[4..6] = Wall1..3 (load_wall_groups, boot.c:13258)
MANIFEST_KEYS = ("start", "wall_bindings", "door_bindings", "art_sets")
DOOR_FLAG_MIN = 1                     # door_bindings apply to edges with door flag >= 1
DATA_DIR_NAME = "data"
TITLE_MAX = 31
FAIL = "fail"
PASS = "pass"
NOT_CLAIMED = "not-claimed"


class Refusal(Exception):
	"""A named refusal. Nothing is written when it is raised before the design."""


def _is_int(v) -> bool:
	return isinstance(v, int) and not isinstance(v, bool)


def design_name(area: int, block: int) -> str:
	"""`POR<area>B<block>`, at most 8 characters (dsn name rule)."""
	return "POR%dB%d" % (area, block)


def sha256_hex(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# Arguments and the override manifest
# --------------------------------------------------------------------------

def check_start(x, y, f, where: str) -> tuple[int, int, int]:
	"""A start cell is refused, never moved, when it is outside the grid or has
	a facing that is not one of the four engine codes."""
	if not (_is_int(x) and _is_int(y) and _is_int(f)):
		raise Refusal("%s: start must be three integers X,Y,F" % where)
	if not (0 <= x < GRID and 0 <= y < GRID):
		raise Refusal("%s: start cell (%d,%d) is outside the 16x16 grid (0..%d)"
					  % (where, x, y, GRID - 1))
	if f not in FACING_CODES:
		raise Refusal("%s: facing %d is not one of %s (N=0, E=2, S=4, W=6)"
					  % (where, f, ", ".join(str(c) for c in FACING_CODES)))
	return (x, y, f)


def parse_start(text: str) -> tuple[int, int, int]:
	parts = [p.strip() for p in str(text).split(",")]
	if len(parts) != 3:
		raise Refusal("--start expects X,Y,F, got %r" % text)
	try:
		x, y, f = (int(p, 10) for p in parts)
	except ValueError:
		raise Refusal("--start expects three decimal integers, got %r" % text)
	return check_start(x, y, f, "--start")


def check_art_sets(v, where: str) -> tuple[int, int, int]:
	"""[A, B, C]: three distinct FRUA wall-set ids 1..16 (the engine's wallset_for_id range).
	The consumer accepts any id the engine maps; tools/por_wallset_match.py restricts its own
	choice to the ids the shipped designs use (see docs/por-wallset-match.md section 2b)."""
	if not (isinstance(v, list) and len(v) == ART_SET_COUNT and all(_is_int(x) for x in v)):
		raise Refusal("%s art_sets must be [A, B, C]: three integers" % where)
	if not all(ART_SET_MIN <= x <= ART_SET_MAX for x in v):
		raise Refusal("%s art_sets: every id must be a FRUA wall-set id %d..%d, got %s"
					  % (where, ART_SET_MIN, ART_SET_MAX, v))
	if len(set(v)) != ART_SET_COUNT:
		raise Refusal("%s art_sets must name three different sets, got %s" % (where, v))
	return (v[0], v[1], v[2])


def binding_sets(art_sets: Optional[tuple]) -> tuple[int, int, int]:
	"""The three root set ids HDR[4..6] names: the manifest's art_sets, or dsn.ART_BLOCK's
	(5, 8, 1) when there is none."""
	return tuple(art_sets) if art_sets is not None else tuple(ART_BLOCK[:ART_SET_COUNT])


def load_manifest(path: Optional[Path]) -> dict:
	"""Read the override manifest. Unknown keys are refused by name.
	Returns {"start", "wall_bindings", "door_bindings", "art_sets"}; art_sets is None when the
	key is absent. door_bindings is {} when absent: an edge with door flag >= 1 then takes
	wall_bindings, as before (the role-based binding is opt-in)."""
	if path is None:
		return {"start": None, "wall_bindings": {}, "door_bindings": {}, "art_sets": None}
	try:
		doc = json.loads(Path(path).read_bytes().decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("manifest unreadable: %s" % exc)
	if not isinstance(doc, dict):
		raise Refusal("manifest must be a JSON object")
	for key in doc:
		if key not in MANIFEST_KEYS:
			raise Refusal("manifest key %r is not supported (allowed: %s)"
						  % (key, ", ".join(MANIFEST_KEYS)))
	start = None
	if "start" in doc:
		v = doc["start"]
		if not (isinstance(v, list) and len(v) == 3):
			raise Refusal("manifest start must be [X, Y, F]")
		start = check_start(v[0], v[1], v[2], "manifest")
	bindings: dict[int, int] = {}
	if "wall_bindings" in doc:
		bindings = _check_bindings(doc["wall_bindings"], "wall_bindings")
	door_bindings: dict[int, int] = {}
	if "door_bindings" in doc:
		door_bindings = _check_bindings(doc["door_bindings"], "door_bindings")
	art_sets = None
	if "art_sets" in doc:
		art_sets = check_art_sets(doc["art_sets"], "manifest")
	return {"start": start, "wall_bindings": bindings, "door_bindings": door_bindings,
			"art_sets": art_sets}


def _check_bindings(wb, key: str) -> dict[int, int]:
	"""{slot: nibble} for wall_bindings or door_bindings: slot 1..15, nibble 1..15."""
	if not isinstance(wb, dict):
		raise Refusal("manifest %s must be an object {slot: nibble}" % key)
	out: dict[int, int] = {}
	for k, v in wb.items():
		if not (isinstance(k, str) and k.isdigit() and 1 <= int(k) <= WALL_SLOT_MAX):
			raise Refusal("manifest %s key %r is not a PoR wall slot 1..%d"
						  % (key, k, WALL_SLOT_MAX))
		if not (_is_int(v) and 1 <= v <= 15):
			raise Refusal("manifest %s[%s] must be an FRUA texture nibble 1..15" % (key, k))
		out[int(k)] = v
	return out


def check_outdir(install: Path, out: Path) -> Path:
	"""New or empty, outside the install, and inside a folder named `data`."""
	resolved = Path(out).resolve()
	inst = Path(install).resolve()
	if resolved == inst or resolved.is_relative_to(inst):
		raise Refusal("--out must not be inside the install folder")
	if Path(out).exists():
		if not Path(out).is_dir():
			raise Refusal("--out exists and is not a folder")
		if any(Path(out).iterdir()):
			raise Refusal("--out is not empty; choose a new or empty folder")
	if DATA_DIR_NAME not in [p.name for p in resolved.parents]:
		raise Refusal("--out must lie inside a folder named %r (git-ignored)"
					  % DATA_DIR_NAME)
	return resolved


# --------------------------------------------------------------------------
# Source block (read only)
# --------------------------------------------------------------------------

def read_source_block(install: Path, area: int, block: int) -> dict:
	"""Decode one GEO block with por_map's decoder. Every failure is a refusal."""
	try:
		dax = pp.locate_member(install, "GEO%d.DAX" % area)
	except pp.PorPipelineError as exc:
		raise Refusal(str(exc))
	data = dax.read_bytes()
	try:
		entries, base = pm.parse_dax(data)
		te = pm.select_block(entries, block, None)
		start = base + te.data_offset
		raw = pm.rle_decode(data[start:start + te.comp_size], te.raw_size)
		cells = pm.decode_gen1_geo(raw)
	except pm.PorMapError as exc:
		raise Refusal("GEO%d.DAX block %d is not a valid Gen1 GEO block: %s"
					  % (area, block, exc))
	return {"dax_name": dax.name, "dax_sha256": sha256_hex(data),
			"toc_index": te.index, "block_id": te.block_id,
			"raw_size": te.raw_size, "decoded_sha256": sha256_hex(raw),
			"cells": cells}


def check_start_cell(cells: list[dict], start: tuple[int, int, int]) -> dict:
	"""Refuse a start on a cell whose four edges are all plain solid walls (the
	party cannot leave by any reading). Report, without refusing, a start with no
	unconditional exit (a locked or unknown edge may still open)."""
	x, y, _f = start
	cell = cells[y * GRID + x]
	if all(cell["edges"][k][0] != 0 and cell["edges"][k][1] == 0 for k in pm.EDGES):
		raise Refusal("start cell (%d,%d) is enclosed: all four edges are solid walls"
					  % (x, y))
	reach = pm.entry_reachable(cells, x, y)
	return {"unconditional_exit": len(reach) > 1, "reachable_cells": len(reach)}


def _nibble_for_edge(slot: int, door: int, wall_map: dict, door_map: dict) -> int:
	"""The FRUA nibble an edge's PoR slot is written as. Door flag >= 1 takes door_map[slot]
	when the manifest gives one (the door facet); every other edge, and a door edge whose slot
	has no door binding, takes wall_map (the old rule: wall_map.get(slot, slot))."""
	if door >= DOOR_FLAG_MIN and slot in door_map:
		return door_map[slot]
	return wall_map.get(slot, slot)


def _remap(cells: list[dict], wall_map: dict, door_map: Optional[dict] = None) -> list[dict]:
	"""Copy of the cells with PoR wall slots replaced by FRUA texture nibbles.
	Slot 0 (no wall) and the door flags are kept as they are. door_map (the manifest's
	door_bindings, optional) applies to door flags >= 1 only."""
	door_map = door_map or {}
	if not wall_map and not door_map:
		return cells
	out = []
	for c in cells:
		edges = {k: (_nibble_for_edge(s, d, wall_map, door_map) if s else s, d)
				 for k, (s, d) in c["edges"].items()}
		out.append(dict(c, edges=edges))
	return out


def build_area(cells: list[dict], start: Optional[tuple[int, int, int]],
			   wall_map: dict, art_sets: Optional[tuple] = None,
			   flag2_passability: Optional[int] = None,
			   door_map: Optional[dict] = None,
			   door1_passability: Optional[int] = None) -> Geo:
	"""A 16x16 OpenUA area from the decoded cells, through por_map's builder.
	With no start, the entry bytes are left at zero and no start is claimed.
	With art_sets (a manifest's three wall-set ids), HDR[4..6] is set to them; HDR[7..13] stays
	dsn.ART_BLOCK. With None the header is exactly what por_map.build_openua_geo writes.
	flag2_passability is the OPT-IN candidate for door state 2 (None = default 15, see por_map).
	door_map (manifest door_bindings, None = absent) binds door flags >= 1; door1_passability
	(None = 1) is the byte of door flag 1."""
	geo = pm.build_openua_geo(_remap(cells, wall_map, door_map), start,
							  flag2_passability=flag2_passability,
							  door1_passability=door1_passability)
	if art_sets is not None:
		geo.hdr[4:4 + ART_SET_COUNT] = bytes(art_sets)
	if len(geo.build()) != GEO_SIZE:
		raise Refusal("internal: built GEO is not %d bytes" % GEO_SIZE)
	return geo


# --------------------------------------------------------------------------
# Counts for the loss report (each one says where it came from)
# --------------------------------------------------------------------------

def edge_rule_counts(cells: list[dict]) -> dict:
	counts = {k: 0 for k in pm.MAP_RULES}
	for c in cells:
		for k in pm.EDGES:
			counts[pm.map_edge(*c["edges"][k])[1]] += 1
	return counts


def slot_counts(cells: list[dict]) -> dict:
	counts: Counter = Counter()
	for c in cells:
		for k in pm.EDGES:
			s = c["edges"][k][0]
			if s:
				counts[s] += 1
	return dict(sorted(counts.items()))


def walldef_summary(install: Path, area: int) -> dict:
	try:
		blocks = pwb.read_walldef_blocks(install, area)
	except (pvg.Refusal, pm.PorMapError, OSError) as exc:
		return {"counted": False, "reason": str(exc)}
	return {"counted": True,
			"blocks": len(blocks),
			"rowed_blocks": sum(1 for b in blocks if b["flag"] is None),
			"flagged_blocks": sum(1 for b in blocks if b["flag"] is not None),
			"records": sum(b["records"] for b in blocks if b["flag"] is None)}


def ecl_summary(install: Path, area: int) -> dict:
	try:
		archives, blocks, _msgs = pct.walk_install(install, areas=(area,))
	except (pct.Refusal, pm.PorMapError, OSError) as exc:
		return {"counted": False, "reason": str(exc)}
	row = pct.summarize_areas(archives, blocks)[0]
	if not row["present"]:
		return {"counted": False, "reason": "%s not in the install" % row["archive"]}
	return {"counted": True, "archive": row["archive"],
			"blocks_total": row["blocks_total"], "blocks_ok": row["blocks_ok"],
			"payloads": row["payloads"], "readable": row["readable"]}


def wall_line(slot: int, count: int, nibble: int, art_set_ids: tuple) -> str:
	group, facet = (nibble - 1) // 5, (nibble - 1) % 5
	return ("- PoR wall slot %d (%d edge(s)) -> FRUA texture nibble %d: group %d "
			"(HDR[%d] = root set %d), facet %d. Art: not emitted (option A). "
			"Binding: unverified binding (candidate table only; por_wall_binding is "
			"keyed per WALLDEF record and binds no GEO slot)."
			% (slot, count, nibble, group, 4 + group, art_set_ids[group], facet))


# --------------------------------------------------------------------------
# Tier A checks on the written folder (read only)
# --------------------------------------------------------------------------

def verify_folder(folder: Path, area: int, start: Optional[tuple[int, int, int]],
				  title: str, built: bytes) -> list[dict]:
	checks: list[dict] = []

	def add(cid: str, status: str, detail: str) -> None:
		checks.append({"id": cid, "status": status, "detail": detail})

	smoke = pls.validate_folder(folder)
	for c in smoke["checks"]:
		add(c["id"], c["status"], c["detail"])

	game_path = folder / "GAME001.DAT"
	try:
		fields = pg.parse_game001(game_path.read_bytes())
	except (OSError, pg.Game001Error) as exc:
		fields = None
		why = str(exc)
	if fields is None:
		add("game001-readback", FAIL, "GAME001.DAT unreadable: %s" % why)
	else:
		ok = (fields["start_area"] == area and fields["start_entry"] == 1
			  and fields["title"] == title[:TITLE_MAX]
			  and all(pg.check_design(folder, area).values()))
		add("game001-readback", PASS if ok else FAIL,
			"read back start area %d, entry %d, title %r; written area %d, entry 1, title %r"
			% (fields["start_area"], fields["start_entry"], fields["title"], area, title[:TITLE_MAX]))

	geo_path = folder / ("GEO%03d.DAT" % area)
	raw = geo_path.read_bytes() if geo_path.is_file() else b""
	try:
		geo = Geo.parse(raw)
		parses = True
	except (GeoError, ValueError, IndexError, struct.error):
		geo, parses = None, False
	round_trip = parses and geo.build() == raw
	add("geo-round-trip", PASS if round_trip else FAIL,
		"geo.Geo.parse then build() reproduces the file byte for byte"
		if round_trip else "geo.Geo.parse or build() does not reproduce the file")
	add("geo-matches-built", PASS if raw == built else FAIL,
		"file bytes equal the in-memory build" if raw == built
		else "file bytes differ from the in-memory build")

	if start is None:
		add("start-readback", NOT_CLAIMED,
			"start unbound: GEO entry 0 is zero and no start cell is claimed")
	elif geo is None:
		add("start-readback", FAIL, "GEO did not parse; entry point unreadable")
	else:
		read = geo.entry_point(0)
		# entry_point() returns (row, col, facing); source x is the FRUA row.
		add("start-readback", PASS if read == start else FAIL,
			"GEO entry 0 reads (x=%d, y=%d, facing %d); written (x=%d, y=%d, facing %d)"
			% (read[0], read[1], read[2], start[0], start[1], start[2]))

	expected = sorted(["GAME001.DAT", "GEO%03d.DAT" % area])
	listed = sorted(os.listdir(folder))
	add("files-exact", PASS if listed == expected else FAIL,
		"folder holds exactly %s" % ", ".join(expected) if listed == expected
		else "folder holds %s, expected %s" % (", ".join(listed), ", ".join(expected)))
	return checks


def tier_verdict(checks: list[dict]) -> str:
	return FAIL if any(c["status"] == FAIL for c in checks) else PASS


# --------------------------------------------------------------------------
# Reports (deterministic text)
# --------------------------------------------------------------------------

def render_loss_report(ctx: dict) -> str:
	L = []
	L.append("# Tier A loss report: %s (PoR GEO%d.DAX block %d)" %
			 (ctx["design"], ctx["area"], ctx["block"]))
	L.append("")
	L.append("Status: %s. Nothing here was loaded or run by OpenUA." % STATUS)
	L.append("Tier A is the loader-equivalent host check. It is not a runtime claim.")
	L.append("")
	L.append("## Start")
	L.append("")
	if ctx["start"] is None:
		L.append("- start: unbound. The design claims no start cell (GEO entry 0 is zero).")
		L.append("- start area %d (GEO%03d.DAT) and entry 1 are written so the design names an area." %
				 (ctx["area"], ctx["area"]))
	else:
		x, y, f = ctx["start"]
		L.append("- start: bound at source cell x=%d, y=%d, facing %s (code %d), from %s."
				 % (x, y, pm.facing_name(f), f, ctx["start_source"]))
		L.append("- the start is %s. Source of the start is the caller, not the install."
				 % ("the one the manifest gives" if ctx["start_source"] == "manifest"
					else "the one --start gives"))
		L.append("- start cell has an unconditional exit: %s."
				 % ("yes" if ctx["start_info"]["unconditional_exit"] else "no (no edge is open or an auto-door)"))
	L.append("")
	L.append("## Overrides")
	L.append("")
	if ctx["overrides"]:
		for o in ctx["overrides"]:
			L.append("- override: %s" % o)
	else:
		L.append("- none")
	L.append("")
	L.append("## Source and placement")
	L.append("")
	L.append("- source: %s, block id %d, TOC index %d, %d raw bytes, decoded sha256 %s"
			 % (ctx["src"]["dax_name"], ctx["src"]["block_id"], ctx["src"]["toc_index"],
				ctx["src"]["raw_size"], ctx["src"]["decoded_sha256"]))
	L.append("- source file sha256: %s" % ctx["src"]["dax_sha256"])
	L.append("- placement: source x -> FRUA row, source y -> FRUA column (por_map.build_openua_geo; "
			 "one-route transpose fit, not independently validated).")
	L.append("- area size: 16x16 (the converter's size). No 24x24 placement exists in the repo; none was invented.")
	if ctx.get("frua_split"):
		L.append("- area numbers: PoR GEO%d.DAX is written as FRUA area %d (--dax-area / --frua-area). "
				 "Whether the FRUA area number means anything to PoR is not established."
				 % (ctx["dax_area"], ctx["area"]))
	else:
		L.append("- area number: the design's area number is the PoR GEO number (%d). That mapping is not established."
				 % ctx["area"])
	L.append("")
	L.append("## Geometry (converted)")
	L.append("")
	rc = ctx["rules"]
	L.append("- 256 cells, 1024 edges. Edge rules: open %d, solid %d, auto-door %d, locked %d, door3-unresolved %d."
			 % (rc["open"], rc["solid"], rc["auto-door"], rc["locked"], rc["door3-unresolved"]))
	if ctx.get("flag2_passability") is None:
		L.append("- door flag 2 (locked) is encoded as passability 15 (por_map default); door flag 3 likewise. Both are unproven.")
	else:
		L.append("- door flag 2 (locked) is encoded as passability %d (OPT-IN candidate; default 15); door flag 3 is still 15. Both are unproven."
				 % ctx["flag2_passability"])
	L.append("- zones and cell flags are zero. Plane-2 descriptor (not mapped) is non-zero in %d cells: LOST."
			 % ctx["descriptor_cells"])
	L.append("")
	L.append("## Walls")
	L.append("")
	if ctx["wall_lines"]:
		L += ctx["wall_lines"]
	else:
		L.append("- no wall slots in this block")
	if ctx.get("art_sets") is None:
		L.append("- art: not emitted (option A). HDR[4..13] is dsn.ART_BLOCK, which names root FRUA sets 5, 8, 1.")
	else:
		L.append("- art: not emitted (option A). HDR[4..6] is the manifest's art_sets %s (groups 0, 1, 2); "
				 "HDR[7..13] is dsn.ART_BLOCK. Set choice is an automatic suggestion, not visually verified."
				 % (", ".join(str(v) for v in ctx["art_sets"]),))
	L.append("  The PoR WALLDEF and 8X8D art is LOST. Walls show FRUA stone and wood.")
	wd = ctx["walldef"]
	if wd["counted"]:
		L.append("- candidate table: WALLDEF%d.DAX has %d blocks (%d rowed, %d flagged), %d rowed records. "
				 "Per-record only; no GEO slot is bound to a WALLDEF record." %
				 (ctx["area"], wd["blocks"], wd["rowed_blocks"], wd["flagged_blocks"], wd["records"]))
	else:
		L.append("- candidate table: not counted (%s)." % wd["reason"])
	L.append("")
	L.append("## Not converted (lost)")
	L.append("")
	ecl = ctx["ecl"]
	if ecl["counted"]:
		L.append("- events: %s has %d blocks (%d ok). Which ECL block belongs to this map is not established. "
				 "No event is written (ENCR is empty). LOST." %
				 (ecl["archive"], ecl["blocks_total"], ecl["blocks_ok"]))
		L.append("- text: %d inline string payloads in the whole %s census (%d readable under the "
				 "unaccepted codec; framing unverified). No string is written (STRG is empty). LOST." %
				 (ecl["payloads"], ecl["archive"], ecl["readable"]))
	else:
		L.append("- events and text: not counted (%s). ENCR and STRG are empty. LOST." % ecl["reason"])
	L.append("- monsters and encounters: not counted (no monster decoder in the repo). LOST.")
	L.append("- items, treasure, shops: not counted (no item decoder in the repo). LOST.")
	L.append("- music: not converted (no PoR music row). LOST.")
	L.append("- party and economy: GAME001 holds dsn.Design writer defaults (XP %d, platinum %d, "
			 "equipment %d), not PoR values." % (ctx["defaults"]["xp"], ctx["defaults"]["platinum"],
												  ctx["defaults"]["equipment"]))
	L.append("- transitions: none. The design has one area.")
	L.append("- dungeon mode: the start area number is not checked against the dsn.py level-5 comment (Q12, unverified).")
	L.append("")
	L.append("## Checks (tier-a)")
	L.append("")
	for c in ctx["checks"]:
		L.append("- %s `%s`: %s" % (c["status"], c["id"], c["detail"]))
	L.append("")
	L.append("tier-a: %s" % ctx["verdict"])
	L.append("")
	L.append("## Files written")
	L.append("")
	for f in ctx["files"]:
		L.append("- `%s` %d bytes sha256 %s" % (f["path"], f["bytes"], f["sha256"]))
	L.append("")
	return "\n".join(L)


def render_used(ctx: dict) -> str:
	doc = {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"area": ctx["area"],
		"block": ctx["block"],
		"design": ctx["design"],
		**({"dax_area": ctx["dax_area"]} if ctx.get("frua_split") else {}),
		"start": None if ctx["start"] is None else
			{"x": ctx["start"][0], "y": ctx["start"][1], "facing": ctx["start"][2]},
		"start_source": ctx["start_source"],
		"wall_bindings": {str(k): v for k, v in sorted(ctx["wall_map"].items())},
		"overrides": ctx["overrides"],
		"verdict": ctx["verdict"],
	}
	if ctx.get("art_sets") is not None:           # only with the art_sets key: old output unchanged
		doc["art_sets"] = list(ctx["art_sets"])
	if ctx.get("door_map"):                       # only with door_bindings: old output unchanged
		doc["door_bindings"] = {str(k): v for k, v in sorted(ctx["door_map"].items())}
	if ctx.get("door1_passability") is not None:  # only when the option is given
		doc["door1_passability"] = ctx["door1_passability"]
	return json.dumps(doc, indent=2, sort_keys=True) + "\n"


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

OVERLAND_MAX = 4        # FRUA areas 1..4 are the overland range (A4h: DISK READ ERROR at 0,0)
FRUA_AREA_MAX = 999     # Design.add_area: 1..999


def overland_message(frua_area: int) -> str:
	return ("FRUA area %d is in the overland range (areas 1-%d). A design whose start area is "
			"there fails in DOS with DISK READ ERROR at 0,0 (docs/gfx-a4h-event-picture-arm.md). "
			"Pick a FRUA area 5..%d, or pass --allow-overland to write it anyway."
			% (frua_area, OVERLAND_MAX, FRUA_AREA_MAX))


def generate(install: Path, out: Path, *, area: int, block: int,
			 start_text: Optional[str] = None,
			 manifest: Optional[Path] = None,
			 flag2_passability: Optional[int] = None,
			 door1_passability: Optional[int] = None,
			 frua_area: Optional[int] = None,
			 allow_overland: bool = False) -> dict:
	"""Generate one design folder, the loss report and the manifest used.
	area is the PoR GEO number (GEO<area>.DAX, the source). frua_area (default None) is the
	FRUA area the design is written as. None keeps the old single-number behaviour: the design
	is area `area`, output unchanged (a start area 1..4 is written with an overland warning).
	An explicit frua_area is split mode: the design is written as FRUA area frua_area (design
	POR<frua_area>B<block>, GEO<frua_area>.DAT, start area frua_area), and a value 1..4 is refused
	unless allow_overland.
	flag2_passability (OPT-IN, default None = passability 15) encodes door state 2 as that
	OpenUA passability and is echoed as an override. door1_passability (default None = 1, the
	secret-door byte as before) encodes door flag 1 as that passability when given.
	Refusals are raised before anything is written."""
	split = frua_area is not None
	if split:
		if not (_is_int(frua_area) and 1 <= frua_area <= FRUA_AREA_MAX):
			raise Refusal("--frua-area must be 1..%d, got %r" % (FRUA_AREA_MAX, frua_area))
		if frua_area <= OVERLAND_MAX and not allow_overland:
			raise Refusal(overland_message(frua_area))
	else:
		frua_area = area
	if flag2_passability is not None and not (_is_int(flag2_passability)
											  and 0 <= flag2_passability <= 15):
		raise Refusal("--candidate-flag2-passable must be 0..15, got %r" % (flag2_passability,))
	if door1_passability is not None and not (_is_int(door1_passability)
											  and 0 <= door1_passability <= 15):
		raise Refusal("--door1-passability must be 0..15, got %r" % (door1_passability,))
	if not (_is_int(area) and 1 <= area <= 8):
		raise Refusal("--area must be 1..8 (GEO1..GEO8.DAX), got %r" % (area,))
	if not (_is_int(block) and 0 <= block <= BLOCK_MAX):
		raise Refusal("--block must be 0..%d, got %r" % (BLOCK_MAX, block))
	install = Path(install)
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	out_abs = check_outdir(install, out)
	man = load_manifest(manifest)
	art_sets = man["art_sets"]
	cli_start = parse_start(start_text) if start_text is not None else None
	if cli_start is not None and man["start"] is not None:
		raise Refusal("the start is given both by --start and by the manifest; give one")
	if man["start"] is not None:
		start, start_source = man["start"], "manifest"
	elif cli_start is not None:
		start, start_source = cli_start, "cli"
	else:
		start, start_source = None, "unbound"
	wall_map = dict(man["wall_bindings"])
	door_map = dict(man["door_bindings"])     # {} when the manifest has no door_bindings

	src = read_source_block(install, area, block)
	cells = src["cells"]
	start_info = check_start_cell(cells, start) if start is not None else None

	name = design_name(frua_area, block)
	if split:
		title = ("PoR GEO%d block %d as area %d" % (area, block, frua_area))[:TITLE_MAX]
	else:
		title = ("PoR area %d block %d (map)" % (area, block))[:TITLE_MAX]
	geo = build_area(cells, start, wall_map, art_sets, flag2_passability=flag2_passability,
					 door_map=door_map, door1_passability=door1_passability)
	built = geo.build()

	design = Design(name, title=title)
	design.start_area = frua_area
	design.start_entry = 1
	design.add_area(frua_area, geo)
	out_abs.mkdir(parents=True, exist_ok=True)
	folder = Path(design.write(str(out_abs)))

	overrides = []
	if split:
		overrides.append("area numbers split: PoR GEO%d.DAX (the source, --dax-area) is written as "
						 "FRUA area %d (GEO%03d.DAT, start area %d, --frua-area)"
						 % (area, frua_area, frua_area, frua_area))
		if frua_area <= OVERLAND_MAX:
			overrides.append("--allow-overland: FRUA area %d is overland (1-%d); a start there fails "
							 "in DOS (DISK READ ERROR at 0,0), written anyway as asked"
							 % (frua_area, OVERLAND_MAX))
	if start_source == "manifest":
		overrides.append("start = (x=%d, y=%d, facing %s) from the manifest"
						 % (start[0], start[1], pm.facing_name(start[2])))
	for slot, nib in sorted(wall_map.items()):
		overrides.append("wall_bindings: PoR wall slot %d written as FRUA texture nibble %d"
						 % (slot, nib))
	for slot, nib in sorted(door_map.items()):
		overrides.append("door_bindings: PoR wall slot %d with door flag >= 1 written as FRUA "
						 "texture nibble %d" % (slot, nib))
	if door1_passability is not None:
		overrides.append("door1_passability: door flag 1 written as OpenUA passability %d "
						 "instead of 1 (OPT-IN; an assumption, see docs/por-role-facets.md)"
						 % door1_passability)
	if art_sets is not None:
		overrides.append("art_sets: HDR[4..6] = FRUA wall sets %s from the manifest"
						 % ", ".join(str(v) for v in art_sets))
	if flag2_passability is not None:
		overrides.append("candidate (OPT-IN, not the default): door flag 2 written as FRUA "
						 "passability %d instead of 15; %s"
						 % (flag2_passability,
							pm.flag2_candidate_status(flag2_passability)))

	checks = verify_folder(folder, frua_area, start, title, built)
	verdict = tier_verdict(checks)

	used = slot_counts(cells)
	wall_lines = [wall_line(s, n, wall_map.get(s, s), binding_sets(art_sets))
				  for s, n in sorted(used.items())]
	descriptor_cells = sum(1 for c in cells if c["planes"][2])
	ctx = {
		"area": frua_area, "block": block, "design": name, "src": src,
		"frua_split": split, "dax_area": area,
		"start": start, "start_source": start_source, "start_info": start_info,
		"overrides": overrides, "wall_map": wall_map, "door_map": door_map, "art_sets": art_sets,
		"door1_passability": door1_passability,
		"rules": edge_rule_counts(cells), "descriptor_cells": descriptor_cells,
		"wall_lines": wall_lines,
		"walldef": walldef_summary(install, area),
		"ecl": ecl_summary(install, area),
		"defaults": {"xp": design.xp, "platinum": design.platinum,
					 "equipment": design.equipment},
		"checks": checks, "verdict": verdict,
		"flag2_passability": flag2_passability,
	}
	files = []
	for rel in (folder / "GAME001.DAT", folder / ("GEO%03d.DAT" % frua_area)):
		data = rel.read_bytes()
		files.append({"path": "%s/%s" % (folder.name, rel.name), "bytes": len(data),
					  "sha256": sha256_hex(data)})
	ctx["files"] = files

	(out_abs / LOSS_NAME).write_text(render_loss_report(ctx), encoding="utf-8")
	(out_abs / USED_NAME).write_text(render_used(ctx), encoding="utf-8")
	ctx["folder"] = folder
	return ctx


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Pool of Radiance area -> OpenUA design folder (Tier A: structural, "
					"playable: false). Reads the install; writes only --out.")
	ap.add_argument("--install", type=Path, required=True,
					help="the Pool of Radiance folder or its POOLRAD subfolder (read only)")
	ap.add_argument("--area", type=int, default=None,
					help="GEO<N>.DAX, 1..8, and also the FRUA area (the single-number form, "
						 "unchanged). Use --dax-area/--frua-area to split the two numbers.")
	ap.add_argument("--dax-area", type=int, default=None, metavar="N",
					help="split form: the PoR GEO<N>.DAX source, 1..8 (needs --frua-area, not --area)")
	ap.add_argument("--frua-area", type=int, default=None, metavar="M",
					help="split form: the FRUA area M the design is written as, 5..999 (1..4 are "
						 "overland and refused unless --allow-overland)")
	ap.add_argument("--allow-overland", action="store_true",
					help="write a design whose FRUA area is 1..4 (overland: DOS fails at 0,0)")
	ap.add_argument("--block", type=int, required=True, help="block id inside it, 0..255")
	ap.add_argument("--out", type=Path, required=True,
					help="new or empty folder inside a folder named data")
	ap.add_argument("--start", metavar="X,Y,F",
					help="start cell (column, row) and facing code 0/2/4/6; omitted = unbound")
	ap.add_argument("--manifest", type=Path, metavar="FILE.json",
					help="override JSON; keys: start, wall_bindings (others refused)")
	ap.add_argument("--candidate-flag2-passable", type=int, default=None, metavar="N",
					help="OPT-IN (default: off = passability 15): encode door flag 2 as OpenUA "
						 "passability N (0..15). See docs/por-locked-doors.md.")
	ap.add_argument("--door1-passability", type=int, default=None, metavar="N",
					help="passability of door flag 1 (0..15; default 1 = the secret-door byte, as "
						 "before). 0 writes the edge as open-textured. An assumption; see "
						 "docs/por-role-facets.md.")
	args = ap.parse_args(argv)
	split_given = args.dax_area is not None or args.frua_area is not None
	if split_given and args.area is not None:
		print("por_to_frua: refused: give either --area, or --dax-area with --frua-area, not both",
			  file=sys.stderr)
		return 2
	if split_given and (args.dax_area is None or args.frua_area is None):
		print("por_to_frua: refused: the split form needs both --dax-area and --frua-area",
			  file=sys.stderr)
		return 2
	if not split_given and args.area is None:
		print("por_to_frua: refused: give --area N, or --dax-area N --frua-area M", file=sys.stderr)
		return 2
	dax_area = args.dax_area if split_given else args.area
	frua_area = args.frua_area if split_given else None
	try:
		ctx = generate(args.install, args.out, area=dax_area, block=args.block,
					   start_text=args.start, manifest=args.manifest,
					   flag2_passability=args.candidate_flag2_passable,
					   door1_passability=args.door1_passability,
					   frua_area=frua_area, allow_overland=args.allow_overland)
	except Refusal as exc:
		print("por_to_frua: refused: %s" % exc, file=sys.stderr)
		return 2
	if not split_given and ctx["area"] <= OVERLAND_MAX:
		print("por_to_frua: WARNING: --area %d is also the FRUA area, and FRUA areas 1-%d are "
			  "overland (a start there fails in DOS with DISK READ ERROR at 0,0). Output unchanged "
			  "(--area keeps its output); for a FRUA area 5 or more use --dax-area and --frua-area."
			  % (ctx["area"], OVERLAND_MAX), file=sys.stderr)
	for c in ctx["checks"]:
		print("  %-4s  %-22s %s" % (c["status"].upper(), c["id"], c["detail"]))
	if ctx["start"] is None:
		print("start: unbound (no start cell claimed)")
	else:
		x, y, f = ctx["start"]
		print("start: bound x=%d y=%d facing %s (from %s)"
			  % (x, y, pm.facing_name(f), ctx["start_source"]))
	failed = [c["id"] for c in ctx["checks"] if c["status"] == FAIL]
	print("tier-a: %s%s" % (ctx["verdict"], (" (failed: %s)" % ", ".join(failed)) if failed else ""))
	print("por_to_frua: wrote %s, %s and %s" % (ctx["folder"], args.out / LOSS_NAME,
												args.out / USED_NAME))
	print("playable: false (structural checks only; nothing was loaded by OpenUA)")
	return 0 if ctx["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
