#!/usr/bin/env python3
"""gfx_p11_area_designs.py -- P11: one design folder per module area, with its art-set manifest,
and a static validator that refuses any design whose GEO header does not name the module's sets.

Why: the area-5 and area-7 DOS test designs carried the stock art-set header HDR[4..6] = [5, 8, 1]
(the converter default), so DOS drew the stock wall sets in those cells, not the PoR sets 14..16.
Every design made here takes its art sets and wall nibbles from the area's build config
(tools/gfx_build_module.json), the same way the walls step writes its manifest.json.

Per area (config key "areas"."<n>"):
  manifest    wall_bindings = identity slot -> nibble, with the config's "swap" pairs applied
              (area 2: 11 <-> 14), art_sets = [14, 15, 16]. The same shape gfx_wallset_build writes
              to walls/area<n>/manifest.json; the builder compares the two when both exist.
  design      tools/por_to_frua.py, called (not copied) with --dax-area <n> --frua-area M --block <B>
              --manifest <manifest> --start <x,y,f>. M = max(n, 5): FRUA areas 1..4 are overland
              (DOS fails at 0,0), so every design is written as a start area >= 5. The folder is
              named POR<n>B<B>.DSN (the module area), so it holds GEO<M>.DAT with GAME001 start area M.
              Door passability is the converter default (the slice rule): no passability options.
  validate    header (HDR[4..6] == [14, 15, 16] and == the manifest), start area byte and entry record,
              the whole wall map against the converter's own build of the PoR block with the same
              manifest, and every wall edge's low nibble against the PoR slot through the manifest.

TEST-ONLY option (--test-area A --test-entry X,Y,F): rewrites entry record 0 of that area's design
(row = X, col = Y, facing F: the same meaning as the start) and writes TEST-ONLY-DO-NOT-SHIP.txt beside
the design. Such a design is for isolated-cell measurements only; it is never a shipping design.

Picture variant (finish_picture_variant): the pictures step's area-2 design (por_observed_events, GEO002,
stock sets, no swap, unbound start) is renumbered to M, given the manifest's art sets and walls, and an
entry. Only the four wall bytes of each cell change; event, special and zone bytes are kept.

Usage:
  python tools/gfx_p11_area_designs.py --install "G:/Games/Pool of Radiance" --out data/work/gfx-p11 \
      [--areas 1,2,3,4,5,6,7,8] [--config tools/gfx_build_module.json] \
      [--test-area 5 --test-entry 2,0,6]
Output: OUT/<n>/POR<n>B<B>.DSN (+ loss-report.md, manifest-used.json from por_to_frua), OUT/manifests/
area<n>.json, OUT/validation.json. Refuses a non-empty OUT. Read only on the install.
Exit codes: 0 all designs written and valid; 1 a validation problem (files written); 2 refusal.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import geo  # noqa: E402
import gfx_wallset_build as wb  # noqa: E402
import por_to_frua as pf  # noqa: E402

SCHEMA = "openua.gfx-p11-area-designs"
SCHEMA_VERSION = 1
DEFAULT_CONFIG = HERE / "gfx_build_module.json"
DEFAULT_OUT = REPO / "data" / "work" / "gfx-p11"
SET_IDS: Tuple[int, ...] = tuple(wb.GROUP_IDS)        # (14, 15, 16)
SLOTS = wb.SLOTS                                      # 15 PoR wall slots
MIN_FRUA_AREA = 5                                     # FRUA areas 1..4 are overland
START_AREA_OFFSET = 48                                # GAME001.DAT byte (dsn.py _OFF_AREA)
FACINGS = (0, 2, 4, 6)
EDGE_BYTES = ("N", "E", "S", "W")                     # wall bytes 0..3 of a cell (por_map.EDGES)
TEST_LABEL = "TEST-ONLY-DO-NOT-SHIP.txt"


class Refusal(Exception):
	"""A named refusal: bad config, bad option, or a design that cannot be written."""


# --------------------------------------------------------------------------- config and manifest

def frua_area_for(area: int) -> int:
	"""The FRUA area a module area's design is written as: max(area, 5)."""
	return max(int(area), MIN_FRUA_AREA)


def design_of(area_cfg: dict) -> dict:
	"""The design block and start of one area, checked. Refuses anything malformed by name."""
	d = area_cfg.get("design")
	if not isinstance(d, dict):
		raise Refusal("area has no 'design' object (block, start)")
	block = d.get("block")
	if not isinstance(block, int) or isinstance(block, bool) or not (0 <= block <= 255):
		raise Refusal("design.block must be an int 0..255, got %r" % (block,))
	start = d.get("start")
	if not (isinstance(start, list) and len(start) == 3 and all(isinstance(v, int) for v in start)):
		raise Refusal("design.start must be [x, y, facing]")
	x, y, f = start
	if not (0 <= x <= 15 and 0 <= y <= 15 and f in FACINGS):
		raise Refusal("design.start %r: x, y in 0..15 and facing in %s" % (start, FACINGS))
	return {"block": block, "start": (x, y, f)}


def manifest_for(area_cfg: dict) -> dict:
	"""The area's manifest: identity wall bindings with the config's swap pairs, and art_sets 14, 15, 16."""
	perm = {s: s for s in range(1, SLOTS + 1)}
	for pair in area_cfg.get("swap", []):
		if not (isinstance(pair, list) and len(pair) == 2):
			raise Refusal("swap entries must be [a, b]")
		a, b = pair
		if not (1 <= a <= SLOTS and 1 <= b <= SLOTS and a != b):
			raise Refusal("swap %r: slots 1..%d, distinct" % (pair, SLOTS))
		perm[a], perm[b] = b, a
	return {"wall_bindings": {str(s): perm[s] for s in range(1, SLOTS + 1)},
			"art_sets": list(SET_IDS)}


def load_config(path: Path) -> dict:
	try:
		cfg = json.loads(Path(path).read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("config unreadable: %s" % exc)
	if not isinstance(cfg, dict) or "areas" not in cfg:
		raise Refusal("config has no 'areas'")
	return cfg


def parse_test_entry(text: str) -> Tuple[int, int, int]:
	try:
		parts = [int(p) for p in text.split(",")]
	except ValueError:
		raise Refusal("--test-entry must be X,Y,F (integers)")
	if len(parts) != 3:
		raise Refusal("--test-entry must be X,Y,F")
	x, y, f = parts
	if not (0 <= x <= 15 and 0 <= y <= 15 and f in FACINGS):
		raise Refusal("--test-entry %s: X, Y in 0..15 and F in %s" % (text, FACINGS))
	return x, y, f


# --------------------------------------------------------------------------- entry record and label

def apply_test_entry(design_dir: Path, frua_area: int, entry: Tuple[int, int, int], label_dir: Path) -> dict:
	"""TEST-ONLY: set GEO entry 0 (row, col, facing) = entry and write the label beside the design.
	Every other byte of the GEO is kept (checked by the round trip)."""
	gp = design_dir / ("GEO%03d.DAT" % frua_area)
	raw = gp.read_bytes()
	g = geo.Geo.parse(raw)
	x, y, f = entry
	g.set_entry_point(0, row=x, col=y, facing=f)
	new = g.build()
	if len(new) != len(raw):
		raise Refusal("internal: GEO size changed by the entry edit")
	gp.write_bytes(new)
	(label_dir / TEST_LABEL).write_text(
		"TEST-ONLY-DO-NOT-SHIP\n"
		"This design's entry record 0 was set by tools/gfx_p11_area_designs.py --test-entry %d,%d,%d.\n"
		"It exists to reach an isolated cell for measurement. It is not a shipping design.\n"
		% (x, y, f), encoding="utf-8", newline="\n")
	return {"entry": [x, y, f], "label": TEST_LABEL}


# --------------------------------------------------------------------------- design generation

def build_area_design(install: Path, area: int, area_cfg: dict, root: Path,
                      test_entry: Optional[Tuple[int, int, int]] = None) -> dict:
	"""Write root/<area>/POR<area>B<block>.DSN from por_to_frua with the area's manifest."""
	d = design_of(area_cfg)
	man = manifest_for(area_cfg)
	m = frua_area_for(area)
	out = root / str(area)
	if out.exists() and any(out.iterdir()):
		raise Refusal("output folder is not empty: %s" % out)
	man_dir = root / "manifests"
	man_dir.mkdir(parents=True, exist_ok=True)
	man_path = man_dir / ("area%d.json" % area)
	man_path.write_text(json.dumps(man, indent=1, sort_keys=False) + "\n", encoding="utf-8", newline="\n")
	x, y, f = d["start"]
	argv = ["--install", str(install), "--dax-area", str(area), "--frua-area", str(m),
	        "--block", str(d["block"]), "--out", str(out), "--manifest", str(man_path),
	        "--start", "%d,%d,%d" % (x, y, f)]
	with contextlib.redirect_stdout(io.StringIO()) as buf:
		rc = pf.main(argv)
	if rc == 2:
		raise Refusal("por_to_frua refused area %d: %s" % (area, buf.getvalue().strip()))
	stage = out / ("POR%dB%d.DSN" % (m, d["block"]))
	final = out / ("POR%dB%d.DSN" % (area, d["block"]))
	if stage != final:
		os.rename(stage, final)
	res = {"area": area, "design": final.name, "frua_area": m, "block": d["block"],
	       "start": [x, y, f], "tier_a_exit": rc, "manifest": man}
	if test_entry is not None:
		res["test_entry"] = apply_test_entry(final, m, test_entry, out)
	return res


# --------------------------------------------------------------------------- validation

def header_problems(raw_geo: bytes, frua_area: int, manifest: dict) -> List[str]:
	"""The header rules that need no install: art sets, and the 388-byte GAME001 start area is checked
	by the caller. Returns problem strings; empty = pass."""
	problems = []
	g = geo.Geo.parse(raw_geo)
	sets = [int(v) for v in g.hdr[4:4 + 3]]
	want = [int(v) for v in manifest["art_sets"]]
	if sets != list(SET_IDS):
		problems.append("HDR[4..6] = %s, must be %s" % (sets, list(SET_IDS)))
	if sets != want:
		problems.append("HDR[4..6] = %s differs from the manifest art_sets %s" % (sets, want))
	if g.build() != raw_geo:
		problems.append("GEO does not round-trip through geo.py")
	return problems


def check_design(design_dir: Path, install: Path, area: int, area_cfg: dict, manifest: dict, *,
                 test_entry: Optional[Tuple[int, int, int]] = None, walls_only: bool = False) -> dict:
	"""Static check of one design folder against the PoR block and the manifest. Returns a dict with
	'problems' (empty = pass) and the measured counts. walls_only: compare only the four wall bytes of
	each cell (the picture variant carries event bytes)."""
	d = design_of(area_cfg)
	m = frua_area_for(area)
	problems: List[str] = []
	res: Dict[str, object] = {"area": area, "design": design_dir.name, "geo": "GEO%03d.DAT" % m}
	geos = sorted(p.name for p in design_dir.glob("GEO*.DAT"))
	if geos != [res["geo"]]:
		problems.append("expected one GEO file %s, found %s" % (res["geo"], geos))
		res["problems"] = problems
		return res
	game = design_dir / "GAME001.DAT"
	if not game.is_file():
		problems.append("no GAME001.DAT")
		res["problems"] = problems
		return res
	start_area = game.read_bytes()[START_AREA_OFFSET]
	res["start_area"] = start_area
	if start_area != m:
		problems.append("GAME001 start area %d, must be %d" % (start_area, m))
	raw = (design_dir / res["geo"]).read_bytes()
	problems += header_problems(raw, m, manifest)
	g = geo.Geo.parse(raw)
	res["art_sets"] = [int(v) for v in g.hdr[4:7]]
	src = pf.read_source_block(install, area, d["block"])
	cells = src["cells"]
	wall_map = {int(k): int(v) for k, v in manifest["wall_bindings"].items()}
	exp = pf.build_area(cells, None, wall_map, tuple(manifest["art_sets"]))
	if len(g.map) != len(exp.map):
		problems.append("cell array length %d, expected %d" % (len(g.map), len(exp.map)))
	span = 4 if walls_only else geo.CELL_SIZE          # bytes 0..3 = the four wall bytes of a cell
	diffs = 0
	for col in range(16):
		for row in range(16):
			gb, eb = g.cell(col, row), exp.cell(col, row)
			diffs += sum(1 for i in range(span) if gb[i] != eb[i])
	res["map_bytes_differ"] = diffs
	if diffs:
		problems.append("%d cell bytes differ from the converter's build of PoR block %d with this manifest%s"
						% (diffs, d["block"], " (wall bytes only)" if walls_only else ""))
	checked = bad = 0
	for c in cells:
		cb = g.cell(c["y"], c["x"])
		for i, k in enumerate(pf.pm.EDGES):
			slot, door = c["edges"][k]
			if not slot:
				continue
			checked += 1
			if (cb[i] & 0x0F) != pf._nibble_for_edge(slot, door, wall_map, {}):
				bad += 1
	res["wall_edges_checked"] = checked
	res["nibble_mismatches"] = bad
	if bad:
		problems.append("%d wall edges whose low nibble is not the manifest's nibble for the PoR slot" % bad)
	want_entry = test_entry if test_entry is not None else d["start"]
	got_entry = tuple(int(v) for v in g.entry_point(0))
	res["entry"] = list(got_entry)
	res["entry_expected"] = list(want_entry)
	if got_entry != tuple(want_entry):
		problems.append("entry record %s, expected %s" % (list(got_entry), list(want_entry)))
	res["problems"] = problems
	return res


def validate_dir(root: Path, install: Path, cfg: dict, areas: Sequence[int], *,
                 walls_only: bool = False, test_areas: Optional[Dict[int, Tuple[int, int, int]]] = None
                 ) -> dict:
	"""Check every area folder under root (root/<area>/POR*.DSN) against the config."""
	test_areas = test_areas or {}
	results = []
	for a in areas:
		area_cfg = cfg["areas"][str(a)]
		man = manifest_for(area_cfg)
		dsns = sorted(p for p in (root / str(a)).glob("POR*.DSN") if p.is_dir())
		if len(dsns) != 1:
			results.append({"area": a, "problems": ["expected one POR*.DSN under %s, found %d"
													% (root / str(a), len(dsns))]})
			continue
		results.append(check_design(dsns[0], install, a, area_cfg, man,
									test_entry=test_areas.get(a), walls_only=walls_only))
	bad = [r for r in results if r.get("problems")]
	return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "ok": not bad, "areas": results}


# --------------------------------------------------------------------------- picture variant

def finish_picture_variant(src_design: Path, dst: Path, install: Path, area: int, area_cfg: dict) -> dict:
	"""Turn the pictures step's area design (GEO<a>, stock sets, no swap, unbound start) into the shipping
	form: GEO<M>, GAME001 start area M, art sets and wall bytes from the manifest, entry from the config.
	Refuses unless the source's wall bytes are exactly the identity build (so only known bytes change)."""
	d = design_of(area_cfg)
	m = frua_area_for(area)
	man = manifest_for(area_cfg)
	if dst.exists():
		raise Refusal("destination exists: %s" % dst)
	src_geos = sorted(src_design.glob("GEO*.DAT"))
	if len(src_geos) != 1:
		raise Refusal("expected one GEO in %s" % src_design)
	cells = pf.read_source_block(install, area, d["block"])["cells"]
	ident = pf.build_area(cells, None, {}, None)
	g = geo.Geo.parse(src_geos[0].read_bytes())
	for c in range(16):
		for r in range(16):
			cb = g.cell(c, r)
			ib = ident.cell(c, r)
			if cb[:4] != ib[:4]:
				raise Refusal("source walls differ from the identity build at col %d row %d; refusing" % (c, r))
	wall_map = {int(k): int(v) for k, v in man["wall_bindings"].items()}
	new = pf.build_area(cells, None, wall_map, tuple(man["art_sets"]))
	# Copy the four wall bytes of every cell from the manifest build; keep special and zone bytes.
	for c in range(16):
		for r in range(16):
			nb = new.cell(c, r)
			cur = g.cell(c, r)
			g.set_cell(c, r, walls=tuple(nb[:4]), special=cur[4], zone=(cur[5] >> 2) & 7, flags=cur[5])
	x, y, f = d["start"]
	g.set_entry_point(0, row=x, col=y, facing=f)
	g.hdr[4:4 + 3] = bytes(SET_IDS)
	dst.mkdir(parents=True)
	for p in src_design.iterdir():
		if p.is_file() and p.name.upper() not in (src_geos[0].name.upper(), "GAME001.DAT"):
			shutil.copyfile(p, dst / p.name)
	game = bytearray((src_design / "GAME001.DAT").read_bytes())
	game[START_AREA_OFFSET] = m & 0xFF
	(dst / "GAME001.DAT").write_bytes(bytes(game))
	(dst / ("GEO%03d.DAT" % m)).write_bytes(g.build())
	return {"design": dst.name, "frua_area": m, "start": [x, y, f], "art_sets": list(SET_IDS)}


# --------------------------------------------------------------------------- CLI

def _table(results: List[dict]) -> str:
	lines = ["area  design          geo       HDR[4..6]   start   edges  nibble-bad  map-diff  verdict"]
	for r in results:
		if "geo" not in r:
			lines.append("%-5s %s" % (r["area"], "; ".join(r["problems"])))
			continue
		lines.append("%-5s %-15s %-9s %-11s %-7s %-6s %-11s %-9s %s" % (
			r["area"], r["design"], r["geo"], str(r.get("art_sets")), str(r.get("entry")),
			r.get("wall_edges_checked"), r.get("nibble_mismatches"), r.get("map_bytes_differ"),
			"pass" if not r["problems"] else "FAIL"))
	return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--install", required=True, type=Path, help="PoR folder (read only)")
	ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="new folder under data/")
	ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
	ap.add_argument("--areas", default="1,2,3,4,5,6,7,8")
	ap.add_argument("--test-area", type=int, default=None, help="TEST-ONLY: the area whose entry to set")
	ap.add_argument("--test-entry", default=None, metavar="X,Y,F", help="TEST-ONLY: entry record X,Y,F")
	args = ap.parse_args(argv)
	try:
		areas = [int(v) for v in args.areas.split(",")]
		if any(a not in range(1, 9) for a in areas):
			raise Refusal("--areas must be 1..8")
		cfg = load_config(args.config)
		test_areas: Dict[int, Tuple[int, int, int]] = {}
		if (args.test_area is None) != (args.test_entry is None):
			raise Refusal("--test-area and --test-entry go together")
		if args.test_area is not None:
			if args.test_area not in areas:
				raise Refusal("--test-area %d is not in --areas" % args.test_area)
			test_areas[args.test_area] = parse_test_entry(args.test_entry)
		out = args.out
		if "data" not in [p.lower() for p in out.resolve().parts]:
			raise Refusal("--out must lie under a folder named data")
		if out.exists() and any(out.iterdir()):
			raise Refusal("--out is not empty: %s" % out)
		out.mkdir(parents=True, exist_ok=True)
		results = []
		for a in areas:
			r = build_area_design(args.install, a, cfg["areas"][str(a)], out,
							  test_entry=test_areas.get(a))
			results.append(r)
		val = validate_dir(out, args.install, cfg, areas, test_areas=test_areas)
	except Refusal as exc:
		print("gfx_p11_area_designs: refused: %s" % exc, file=sys.stderr)
		return 2
	(out / "validation.json").write_text(json.dumps(val, indent=1, sort_keys=True) + "\n",
										 encoding="utf-8", newline="\n")
	print(_table(val["areas"]))
	print("gfx_p11_area_designs: %s; %s" % ("all designs valid" if val["ok"] else "VALIDATION FAILED",
											 out / "validation.json"))
	return 0 if val["ok"] else 1


if __name__ == "__main__":
	sys.exit(main())
