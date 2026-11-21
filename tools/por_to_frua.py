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
  --area N         GEO<N>.DAX, N = 1..8. Also the design's area number.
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
MANIFEST_KEYS = ("start", "wall_bindings")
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


def load_manifest(path: Optional[Path]) -> dict:
	"""Read the override manifest. Unknown keys are refused by name."""
	if path is None:
		return {"start": None, "wall_bindings": {}}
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
		wb = doc["wall_bindings"]
		if not isinstance(wb, dict):
			raise Refusal("manifest wall_bindings must be an object {slot: nibble}")
		for k, v in wb.items():
			if not (isinstance(k, str) and k.isdigit() and 1 <= int(k) <= WALL_SLOT_MAX):
				raise Refusal("manifest wall_bindings key %r is not a PoR wall slot 1..%d"
							  % (k, WALL_SLOT_MAX))
			if not (_is_int(v) and 1 <= v <= 15):
				raise Refusal("manifest wall_bindings[%s] must be an FRUA texture nibble 1..15"
							  % k)
			bindings[int(k)] = v
	return {"start": start, "wall_bindings": bindings}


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


def _remap(cells: list[dict], wall_map: dict) -> list[dict]:
	"""Copy of the cells with PoR wall slots replaced by FRUA texture nibbles.
	Door flags and slot 0 (no wall) are kept as they are."""
	if not wall_map:
		return cells
	out = []
	for c in cells:
		edges = {k: (wall_map.get(s, s), d) for k, (s, d) in c["edges"].items()}
		out.append(dict(c, edges=edges))
	return out


def build_area(cells: list[dict], start: Optional[tuple[int, int, int]],
			   wall_map: dict) -> Geo:
	"""A 16x16 OpenUA area from the decoded cells, through por_map's builder.
	With no start, the entry bytes are left at zero and no start is claimed."""
	geo = pm.build_openua_geo(_remap(cells, wall_map), start)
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
	L.append("- area number: the design's area number is the PoR GEO number (%d). That mapping is not established."
			 % ctx["area"])
	L.append("")
	L.append("## Geometry (converted)")
	L.append("")
	rc = ctx["rules"]
	L.append("- 256 cells, 1024 edges. Edge rules: open %d, solid %d, auto-door %d, locked %d, door3-unresolved %d."
			 % (rc["open"], rc["solid"], rc["auto-door"], rc["locked"], rc["door3-unresolved"]))
	L.append("- door flag 2 (locked) is encoded as passability 15 (por_map default); door flag 3 likewise. Both are unproven.")
	L.append("- zones and cell flags are zero. Plane-2 descriptor (not mapped) is non-zero in %d cells: LOST."
			 % ctx["descriptor_cells"])
	L.append("")
	L.append("## Walls")
	L.append("")
	if ctx["wall_lines"]:
		L += ctx["wall_lines"]
	else:
		L.append("- no wall slots in this block")
	L.append("- art: not emitted (option A). HDR[4..13] is dsn.ART_BLOCK, which names root FRUA sets 5, 8, 1.")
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
		"start": None if ctx["start"] is None else
			{"x": ctx["start"][0], "y": ctx["start"][1], "facing": ctx["start"][2]},
		"start_source": ctx["start_source"],
		"wall_bindings": {str(k): v for k, v in sorted(ctx["wall_map"].items())},
		"overrides": ctx["overrides"],
		"verdict": ctx["verdict"],
	}
	return json.dumps(doc, indent=2, sort_keys=True) + "\n"


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def generate(install: Path, out: Path, *, area: int, block: int,
			 start_text: Optional[str] = None,
			 manifest: Optional[Path] = None) -> dict:
	"""Generate one design folder, the loss report and the manifest used.
	Refusals are raised before anything is written."""
	if not (_is_int(area) and 1 <= area <= 8):
		raise Refusal("--area must be 1..8 (GEO1..GEO8.DAX), got %r" % (area,))
	if not (_is_int(block) and 0 <= block <= BLOCK_MAX):
		raise Refusal("--block must be 0..%d, got %r" % (BLOCK_MAX, block))
	install = Path(install)
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	out_abs = check_outdir(install, out)
	man = load_manifest(manifest)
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

	src = read_source_block(install, area, block)
	cells = src["cells"]
	start_info = check_start_cell(cells, start) if start is not None else None

	name = design_name(area, block)
	title = ("PoR area %d block %d (map)" % (area, block))[:TITLE_MAX]
	geo = build_area(cells, start, wall_map)
	built = geo.build()

	design = Design(name, title=title)
	design.start_area = area
	design.start_entry = 1
	design.add_area(area, geo)
	out_abs.mkdir(parents=True, exist_ok=True)
	folder = Path(design.write(str(out_abs)))

	overrides = []
	if start_source == "manifest":
		overrides.append("start = (x=%d, y=%d, facing %s) from the manifest"
						 % (start[0], start[1], pm.facing_name(start[2])))
	for slot, nib in sorted(wall_map.items()):
		overrides.append("wall_bindings: PoR wall slot %d written as FRUA texture nibble %d"
						 % (slot, nib))

	checks = verify_folder(folder, area, start, title, built)
	verdict = tier_verdict(checks)

	used = slot_counts(cells)
	wall_lines = [wall_line(s, n, wall_map.get(s, s), ART_BLOCK[:3])
				  for s, n in sorted(used.items())]
	descriptor_cells = sum(1 for c in cells if c["planes"][2])
	ctx = {
		"area": area, "block": block, "design": name, "src": src,
		"start": start, "start_source": start_source, "start_info": start_info,
		"overrides": overrides, "wall_map": wall_map,
		"rules": edge_rule_counts(cells), "descriptor_cells": descriptor_cells,
		"wall_lines": wall_lines,
		"walldef": walldef_summary(install, area),
		"ecl": ecl_summary(install, area),
		"defaults": {"xp": design.xp, "platinum": design.platinum,
					 "equipment": design.equipment},
		"checks": checks, "verdict": verdict,
	}
	files = []
	for rel in (folder / "GAME001.DAT", folder / ("GEO%03d.DAT" % area)):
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
	ap.add_argument("--area", type=int, required=True, help="GEO<N>.DAX, 1..8")
	ap.add_argument("--block", type=int, required=True, help="block id inside it, 0..255")
	ap.add_argument("--out", type=Path, required=True,
					help="new or empty folder inside a folder named data")
	ap.add_argument("--start", metavar="X,Y,F",
					help="start cell (column, row) and facing code 0/2/4/6; omitted = unbound")
	ap.add_argument("--manifest", type=Path, metavar="FILE.json",
					help="override JSON; keys: start, wall_bindings (others refused)")
	args = ap.parse_args(argv)
	try:
		ctx = generate(args.install, args.out, area=args.area, block=args.block,
					   start_text=args.start, manifest=args.manifest)
	except Refusal as exc:
		print("por_to_frua: refused: %s" % exc, file=sys.stderr)
		return 2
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
