#!/usr/bin/env python3
"""gfx_build_module.py -- P10: ONE reproducible build of a Pool of Radiance module's art.

Runs the existing gfx tools in order (it calls their Python entry points; it reimplements nothing):

  walls      gfx_wallset_build.main            per area: 3 wall sets (per-id .ctl) at ids 14..16
             gfx_dos_tlb.main                  per area: 8X8DC.TLB master (stock + the 3 sets)
  backdrop   gfx_dos_backdrop.main             per area: BACK.TLB (picture 8, sky per area)
  combat     gfx_p3_inventory.main             every module monster -> inventory.json
             gfx_combat_pack.main (--inventory) CPIC1<id>.TLB, palette-patch.json (P3 plan)
  pictures   gfx_p2_event_pictures.build       PIC<letter>1<id>.TLB + bindings.json (regenerated and
                                               checked against the config's bindings table)
             por_observed_events.run / por_encounter_events.run   area-2 design variant with bindings,
                                               finished by gfx_p11_area_designs (manifest, start area 5+)
                                               -> design-pic/2/
  designs    gfx_p11_area_designs (por_to_frua --manifest, --dax-area/--frua-area, --start)
                                               per area: design/area<n>/POR<n>B<block>.DSN, and the
                                               static validator: every GEO header HDR[4..6] must be
                                               [14,15,16] and match the area manifest, or the build fails
  package    gfx_pack_dos.build                per area: root level pack (install.ps1 / restore.ps1)
             + design-local files + README.md

Output: one new folder (under a folder named data) holding every file, BUILD.json (input and tool hashes,
output sha256), README.md (what to copy where), run_log.json (timings; not hashed).

Usage (the PoR folder is the install root that contains POOLRAD/; the FRUA folder contains DISK2/):
  python tools/gfx_build_module.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" \
      --out data/work/gfx-p10/<name> [--areas 1,2,3,4,5,6,8,7] [--steps walls,backdrop,combat,pictures,package]
  --dry-run          print the plan (steps with their dependencies, per-area parameters), write nothing
  --check-determinism  build twice (<out> and <out>-rerun) and compare every output (see compare_builds)
  --config FILE      default tools/gfx_build_module.json

Steps you ask for pull in the steps they depend on (package needs all four others); the plan says so.
Read-only on both installs. Never touches data/work/frua-dos or any DOS work copy.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

SCHEMA = "openua.gfx-build-module"
SCHEMA_VERSION = 1
CONFIG_SCHEMA = "openua.gfx-build-module-config"
TOOL = "tools/gfx_build_module.py"
DEFAULT_CONFIG = HERE / "gfx_build_module.json"
STEPS = ("walls", "backdrop", "combat", "pictures", "designs", "package")
DEPENDS: Dict[str, Tuple[str, ...]] = {
	"walls": (),
	"backdrop": (),
	"combat": (),
	"pictures": (),
	"designs": (),
	"package": ("walls", "backdrop", "combat", "pictures"),
}
DEFAULT_AREAS = (1, 2, 3, 4, 5, 6, 8, 7)
SET_IDS = (14, 15, 16)          # gfx_wallset_build.GROUP_IDS (hard-wired in the builder)
# Tools whose hashes go in BUILD.json. Direct entry points only (see docs/gfx-p10-build-module.md).
TOOL_FILES = (
	"tools/gfx_build_module.py",
	"tools/gfx_wallset_build.py",
	"tools/gfx_dos_tlb.py",
	"tools/gfx_dos_backdrop.py",
	"tools/gfx_p3_inventory.py",
	"tools/gfx_combat_pack.py",
	"tools/gfx_dungcom_pack.py",
	"tools/gfx_p3_palette_plan.py",
	"tools/gfx_p2_event_pictures.py",
	"tools/gfx_pic_binding.py",
	"tools/por_observed_events.py",
	"tools/por_encounter_events.py",
	"tools/gfx_pack_dos.py",
	"tools/gfx_p11_area_designs.py",
	"tools/gfx_p4_install.ps1",
	"tools/gfx_p4_restore.ps1",
)
# Files a build folder never hashes: this tool's own record and the timings.
UNHASHED = ("run_log.json",)
PATH_TEXT_SUFFIXES = (".json", ".md", ".txt", ".ps1")

import gfx_wallset_build as wb  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402
import gfx_dos_backdrop as db  # noqa: E402
import gfx_p3_inventory as p3i  # noqa: E402
import gfx_combat_pack as cp  # noqa: E402
import gfx_dungcom_pack as dcp  # noqa: E402
import gfx_p3_palette_plan as ppl  # noqa: E402
import gfx_p2_event_pictures as p2  # noqa: E402
import gfx_pack_dos as pk  # noqa: E402
import por_observed_events as pob  # noqa: E402
import por_encounter_events as pe  # noqa: E402
import gfx_p11_area_designs as p11  # noqa: E402


class Refusal(Exception):
	"""A named refusal: a bad config, an output folder that is not allowed, or a step that failed."""


# --------------------------------------------------------------------------- hashing

def sha256_bytes(b: bytes) -> str:
	return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
	h = hashlib.sha256()
	with p.open("rb") as f:
		for chunk in iter(lambda: f.read(1 << 20), b""):
			h.update(chunk)
	return h.hexdigest()


def git_blob_sha1(p: Path) -> str:
	"""The git object id of a file (what `git hash-object <file>` prints), computed without git."""
	data = p.read_bytes()
	return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _rel(p: Path) -> str:
	"""Repo-relative posix path when the file is inside the repo, else its name only (no absolute paths
	in BUILD.json: they would make two build folders differ)."""
	try:
		return Path(p).resolve().relative_to(REPO).as_posix()
	except ValueError:
		return "external:" + Path(p).name


# --------------------------------------------------------------------------- config

def _ints(v, where: str, n: Optional[int] = None) -> List[int]:
	if not isinstance(v, list) or not all(isinstance(x, int) and not isinstance(x, bool) for x in v):
		raise Refusal("%s must be a list of integers" % where)
	if n is not None and len(v) != n:
		raise Refusal("%s must have %d entries" % (where, n))
	return list(v)


def load_config(path: Path) -> dict:
	try:
		cfg = json.loads(Path(path).read_text(encoding="utf-8"))
	except (OSError, ValueError) as e:
		raise Refusal("config unreadable (%s): %s" % (path, e))
	if cfg.get("schema") != CONFIG_SCHEMA or cfg.get("schema_version") != 1:
		raise Refusal("config must be schema %s v1" % CONFIG_SCHEMA)
	areas = cfg.get("areas")
	if not isinstance(areas, dict) or not areas:
		raise Refusal("config has no areas")
	for key, a in areas.items():
		if not str(key).isdigit():
			raise Refusal("area key %r is not a number" % key)
		w = "areas[%s]" % key
		if not isinstance(a.get("block"), int):
			raise Refusal("%s.block must be an integer" % w)
		_ints(a.get("group_blocks"), w + ".group_blocks", 3)
		if a.get("group_records") is not None:
			_ints(a["group_records"], w + ".group_records", 3)
		if a.get("mode") not in ("full", "cropped"):
			raise Refusal("%s.mode must be 'full' or 'cropped'" % w)
		for pair in a.get("swap", []):
			_ints(pair, w + ".swap entry", 2)
		if not (isinstance(a.get("sky_ega"), int) and 0 <= a["sky_ega"] <= 15):
			raise Refusal("%s.sky_ega must be an EGA index 0..15" % w)
		if list(a.get("set_ids", [])) != list(SET_IDS):
			raise Refusal("%s.set_ids must be %s (gfx_wallset_build writes ids 14..16)" % (w, list(SET_IDS)))
	for sect in ("walls", "backdrop", "combat", "pictures"):
		if not isinstance(cfg.get(sect), dict):
			raise Refusal("config section %r is missing" % sect)
	dc = cfg["combat"].get("dungcom")
	if not isinstance(dc, dict) or dc.get("variant") not in dcp.TILE_VARIANTS:
		raise Refusal("combat.dungcom.variant must be one of %s" % sorted(dcp.TILE_VARIANTS))
	if list(dc.get("sets", [])) != [1, 2, 3, 4, 5]:
		raise Refusal("combat.dungcom.sets must be [1, 2, 3, 4, 5] (the five DungCom sets, DUNG1001..1005)")
	if cfg["walls"].get("bearing") != "region0":
		raise Refusal("walls.bearing must be region0 (the only bearing the DOS-observed builds used)")
	return cfg


def parse_areas(text: Optional[str], cfg: dict) -> List[int]:
	if text is None:
		want = list(DEFAULT_AREAS)
	else:
		want = []
		for t in text.split(","):
			t = t.strip()
			if not t:
				continue
			if not t.isdigit():
				raise Refusal("--areas wants numbers, got %r" % t)
			want.append(int(t))
	known = {int(k) for k in cfg["areas"]}
	bad = [a for a in want if a not in known]
	if bad:
		raise Refusal("areas %s are not in the config (known: %s)" % (bad, sorted(known)))
	if len(set(want)) != len(want):
		raise Refusal("--areas repeats an area")
	return want


def parse_steps(text: Optional[str]) -> List[str]:
	if text is None or text.strip() == "all":
		return list(STEPS)
	want = [t.strip() for t in text.split(",") if t.strip()]
	bad = [t for t in want if t not in STEPS]
	if bad:
		raise Refusal("--steps: unknown %s (known: %s)" % (bad, ",".join(STEPS)))
	return want


def expand_steps(requested: Sequence[str]) -> List[str]:
	"""The requested steps plus every step they depend on, in STEPS order."""
	need = set()

	def add(s: str) -> None:
		if s in need:
			return
		need.add(s)
		for d in DEPENDS[s]:
			add(d)

	for s in requested:
		add(s)
	return [s for s in STEPS if s in need]


# --------------------------------------------------------------------------- folders and installs

def pool_dir(install: Path) -> Path:
	sub = Path(install) / "POOLRAD"
	return sub if sub.is_dir() else Path(install)


def check_out(out: Path) -> Path:
	out = Path(out).resolve()
	if "data" not in [p.lower() for p in out.parts]:
		raise Refusal("--out must be inside a folder named data (git-ignored): %s" % out)
	for root in (REPO / "data" / "work" / "frua-dos",):
		if root.resolve() in out.parents or out == root.resolve():
			raise Refusal("--out may not be inside the DOS work copy")
	return out


def check_installs(install: Path, frua: Path) -> Tuple[Path, Path]:
	pool = pool_dir(install)
	if not any(pool.glob("WALLDEF*.DAX")):
		raise Refusal("no PoR DAX files under %s (is --install the folder that holds POOLRAD?)" % install)
	disk2 = Path(frua) / "DISK2"
	if not (disk2 / "8X8DC.TLB").is_file():
		raise Refusal("no FRUA DISK2\\8X8DC.TLB under %s" % frua)
	return pool, disk2


def repo_path(p: str) -> Path:
	q = Path(p)
	return q if q.is_absolute() else REPO / q


# --------------------------------------------------------------------------- context

class Ctx:
	"""Everything the step functions share: config, paths, the input list and the timings."""

	def __init__(self, cfg: dict, cfg_path: Path, install: Path, frua: Path, out: Path, areas: List[int]):
		self.cfg = cfg
		self.cfg_path = cfg_path
		self.install = Path(install)
		self.frua = Path(frua)
		self.pool, self.disk2 = check_installs(self.install, self.frua)
		self.out = out
		self.areas = areas
		self.inputs: Dict[str, Path] = {}
		self.timings: Dict[str, float] = {}
		self.steps_run: List[str] = []

	def area(self, n: int) -> dict:
		return self.cfg["areas"][str(n)]

	def build(self, *parts: str) -> Path:
		return self.out.joinpath(*parts)

	def input(self, label: str, path: Path) -> Path:
		self.inputs[label] = Path(path)
		return Path(path)

	def rgb(self, ega: int) -> Tuple[int, int, int]:
		return tuple(ppl.ega_rgb(ega))


def _need(rc: Optional[int], what: str) -> None:
	if rc not in (None, 0):
		raise Refusal("%s failed (exit %s)" % (what, rc))


# --------------------------------------------------------------------------- the steps

def step_walls(ctx: Ctx) -> None:
	w = ctx.cfg["walls"]
	ref = ctx.input("walls.ref", repo_path(w["ref"]))
	ref_dc = ctx.input("walls.ref_dc", repo_path(w["ref_dc"]))
	ctx.input("stock.8X8DC.TLB", ctx.disk2 / "8X8DC.TLB")
	for a in ctx.areas:
		c = ctx.area(a)
		out = ctx.build("walls", "area%d" % a)
		ctx.input("por.WALLDEF%d.DAX" % a, Path(ctx.pool) / ("WALLDEF%d.DAX" % a))
		argv = ["--install", str(ctx.pool), "--area", str(a), "--block", str(c["block"]), "--record", "0",
		        "--ref", str(ref), "--ref-set", str(w.get("ref_set", 5)), "--ref-dc", str(ref_dc),
		        "--out", str(out), "--bearing", "region0",
		        "--group-blocks", ",".join(str(x) for x in c["group_blocks"])]
		if c.get("group_records") is not None:
			argv += ["--group-records", ",".join(str(x) for x in c["group_records"])]
		for x, y in c.get("swap", []):
			argv += ["--swap", "%d:%d" % (x, y)]
		if c["mode"] == "full":
			argv += ["--fullsize"]
		print("walls area %d: gfx_wallset_build %s" % (a, " ".join(argv)))
		_need(wb.main(argv), "gfx_wallset_build area %d" % a)
		sets = []
		for sid in SET_IDS:
			sets += ["--set", "%d=%s" % (sid, out / "perid" / ("8x8d10%02d.ctl" % sid))]
		master = out / "8X8DC.TLB"
		print("walls area %d: gfx_dos_tlb -> %s" % (a, master))
		_need(dt.main(["--base", str(ctx.disk2 / "8X8DC.TLB")] + sets + ["--out", str(master)]),
		      "gfx_dos_tlb area %d" % a)


def step_backdrop(ctx: Ctx) -> None:
	b = ctx.cfg["backdrop"]
	base = ctx.input("stock.BACK.TLB", ctx.disk2 / "BACK.TLB")
	floor = ctx.rgb(b["floor_ega"])
	for a in ctx.areas:
		sky = ctx.rgb(ctx.area(a)["sky_ega"])
		out = ctx.build("backdrop", "area%d" % a, "BACK.TLB")
		argv = ["--base", str(base), "--out", str(out), "--id", str(b["pic_id"]),
		        "--sky-rgb", "%d,%d,%d" % sky, "--floor-rgb", "%d,%d,%d" % floor,
		        "--ceiling-rows", str(b["horizon"]), "--floor-row", str(b["horizon"])]
		print("backdrop area %d: gfx_dos_backdrop sky %s floor %s horizon %d" % (a, sky, floor, b["horizon"]))
		_need(db.main(argv), "gfx_dos_backdrop area %d" % a)


def step_combat(ctx: Ctx) -> None:
	c = ctx.cfg["combat"]
	mon_map = ctx.input("combat.monster_map", repo_path(c["monster_map"]))
	enc = ctx.input("combat.encounters", repo_path(c["encounters"]))
	inv_dir = ctx.build("combat", "inventory")
	print("combat: gfx_p3_inventory")
	_need(p3i.main(["--map", str(mon_map), "--encounters", str(enc), "--out", str(inv_dir)]), "gfx_p3_inventory")
	cpic = ctx.build("combat", "cpic")
	print("combat: gfx_combat_pack --inventory (P3 palette plan, CPIC files)")
	_need(cp.main(["--inventory", str(inv_dir / "inventory.json"), "--install", str(ctx.pool),
	               "--stock-dir", str(ctx.disk2), "--out", str(cpic)]), "gfx_combat_pack")
	# G-ART D5b: the combat-room tiles (DUNG1001..1005, design-local). Only the perid-tiles are packaged; the
	# palette/ and probe/ outputs of the pack are not used by the build.
	dc = ctx.cfg["combat"]["dungcom"]
	dout = ctx.build("combat", "dungcom")
	print("combat: gfx_dungcom_pack variant %s (DUNG1001..1005 design-local tiles)" % dc["variant"])
	try:
		dcp.build(ctx.pool, ctx.disk2, dout, variant=dc["variant"])   # ctx.pool = the POOLRAD folder (DUNGCOM.DAX)
	except dcp.Refusal as e:
		raise Refusal("gfx_dungcom_pack: %s" % e)


def step_pictures(ctx: Ctx) -> None:
	p = ctx.cfg["pictures"]
	obs = ctx.input("pictures.observed", repo_path(p["observed"]))
	enc = ctx.input("pictures.encounters", repo_path(p["encounters"]))
	match = ctx.input("pictures.match", repo_path(p["match"]))
	table_cfg = ctx.input("pictures.bindings", repo_path(p["bindings"]))
	out = ctx.build("pictures", "p2")
	print("pictures: gfx_p2_event_pictures.build (PIC files, bindings.json)")
	try:
		p2.build(obs, enc, match, ctx.install, ctx.frua, out, None)
	except p2.Refusal as e:
		raise Refusal("gfx_p2_event_pictures: %s" % e)
	if sha256_file(out / "bindings.json") != sha256_file(table_cfg):
		raise Refusal("the regenerated bindings.json differs from the config table %s; update the config or the "
		              "table before building" % p["bindings"])
	if p.get("design_area") not in ctx.areas:
		print("pictures: design variant skipped (area %s not in --areas)" % p.get("design_area"))
		return
	table = repo_path(p["observed_table"])
	ctx.input("pictures.observed_table", table)
	da = int(p["design_area"])
	obs_out = ctx.build("pictures", "design", "obs")
	print("pictures: por_observed_events.run with the bindings (area %d design)" % da)
	pob.run(ctx.install, table, obs_out, pic_bindings_path=table_cfg)
	obs_dsn = _design_folder(obs_out)
	enc_out = ctx.build("pictures", "design", "enc")
	print("pictures: por_encounter_events.run with the bindings")
	pe.run(obs_dsn, enc_out, area=da, install=ctx.frua, pic_bindings=table_cfg)
	dsn = _design_folder(enc_out)
	# P11: the picture variant takes its art sets, wall bytes, swap and start from the config (stock
	# sets and no swap came out of por_observed_events). Lands in design-pic/, apart from the design step.
	try:
		p11.finish_picture_variant(dsn, ctx.build("design-pic", str(da), dsn.name), ctx.install, da,
		                           ctx.area(da))
	except p11.Refusal as e:
		raise Refusal("picture variant: %s" % e)


def step_designs(ctx: Ctx) -> None:
	"""P11: one design per area (manifest from the config; por_to_frua; start area >= 5), then the static
	validator over the designs and the picture variant. Refuses the build when any header is wrong."""
	root = ctx.build("design")
	root.mkdir(parents=True, exist_ok=True)
	for a in ctx.areas:
		c = ctx.area(a)
		wm = ctx.build("walls", "area%d" % a, "manifest.json")
		if wm.is_file():   # the walls step's own manifest must be the config's manifest (same bytes)
			if json.loads(wm.read_text(encoding="utf-8")) != p11.manifest_for(c):
				raise Refusal("area %d: walls/manifest.json differs from the config manifest" % a)
		print("designs area %d: por_to_frua with the area manifest (design block %d, start %s)"
		      % (a, p11.design_of(c)["block"], p11.design_of(c)["start"]))
		try:
			p11.build_area_design(ctx.install, a, c, root)
		except p11.Refusal as e:
			raise Refusal("designs area %d: %s" % (a, e))
	val = p11.validate_dir(root, ctx.install, ctx.cfg, ctx.areas)
	docs = {"design": val}
	pic = ctx.build("design-pic")
	if pic.is_dir():
		pa = [int(q.name) for q in pic.iterdir() if q.is_dir() and q.name.isdigit()]
		docs["design-pic"] = p11.validate_dir(pic, ctx.install, ctx.cfg, pa, walls_only=True)
		(ctx.out / "designs-validation.json").write_text(json.dumps(docs, indent=1, sort_keys=True) + "\n",
		                                                 encoding="utf-8", newline="\n")
	bad = [r for d in docs.values() for r in d["areas"] if r.get("problems")]
	if bad:
		raise Refusal("design validation failed: " + "; ".join(
			"area %s: %s" % (r["area"], " | ".join(r["problems"])) for r in bad))
	print("designs: %d areas valid (art sets %s)" % (len(ctx.areas), list(p11.SET_IDS)))


def _design_folder(root: Path) -> Path:
	subs = [q for q in root.iterdir() if q.is_dir() and q.name.upper().endswith(".DSN")]
	if len(subs) != 1:
		raise Refusal("expected one .DSN folder under %s, found %d" % (root, len(subs)))
	return subs[0]


def _copy_named(src: Path, dst: Path, pattern: str) -> List[str]:
	dst.mkdir(parents=True, exist_ok=True)
	names = sorted(q.name for q in src.iterdir() if re.fullmatch(pattern, q.name))
	for n in names:
		shutil.copyfile(src / n, dst / n)
	return names


def step_package(ctx: Ctx) -> None:
	dl = ctx.build("design-local")
	combat = _copy_named(ctx.build("combat", "cpic"), dl / "common", r"CPIC1\d+\.TLB")
	dung = _copy_named(ctx.build("combat", "dungcom", "perid-tiles"), dl / "common", r"DUNG100[1-5]\.TLB")
	pics = _copy_named(ctx.build("pictures", "p2"), dl / "common", r"PIC[A-Z]1\d+\.TLB")
	for a in ctx.areas:
		_copy_named(ctx.build("walls", "area%d" % a, "perid"), dl / ("area%d" % a), r"8x8d10\d\d\.ctl")
	specs = ctx.build("packs", "specs")
	specs.mkdir(parents=True, exist_ok=True)
	for a in ctx.areas:
		c = ctx.area(a)
		spec = {
			"schema": "openua.gfx-p4-pack", "schema_version": 1,
			"pack_id": "area%d-level" % a,
			"areas": [a],
			"sets": [{"target_id": sid, "from": ctx.build("walls", "area%d" % a, "8X8DC.TLB").resolve().as_posix(),
			          "from_id": sid} for sid in SET_IDS],
			"back": {"from": ctx.build("backdrop", "area%d" % a, "BACK.TLB").resolve().as_posix()},
			"palette_patch": ctx.build("combat", "cpic", "palette-patch.json").resolve().as_posix(),
			"notes": "P10 build: walls %s (%s), sky EGA %d, combat palette plan, %d CPIC files"
			         % (c["mode"], "swap %s" % c["swap"] if c["swap"] else "no swap", c["sky_ega"], len(combat)),
		}
		sp = specs / ("area%d-level.json" % a)
		sp.write_text(json.dumps(spec, indent=1, sort_keys=True) + "\n", encoding="utf-8")
		print("package area %d: gfx_pack_dos" % a)
		pk.build(sp, ctx.disk2, ctx.build("packs", "area%d-level" % a))
	write_readme(ctx, combat, pics, dung)


def write_readme(ctx: Ctx, combat: List[str], pics: List[str], dung: Sequence[str] = ()) -> None:
	da = int(ctx.cfg["pictures"]["design_area"])
	found = sorted(q.name for q in ctx.build("design", "area%d" % da).glob("*.DSN")) if ctx.build("design", "area%d" % da).is_dir() else []
	da_name = found[0] if found else ctx.cfg["pictures"]["design_folder"]
	lines = ["# Module art build (P10, gfx_build_module)", "",
	         "Generated by `tools/gfx_build_module.py`. Areas: %s. `playable: false`; nothing here has been run in DOS "
	         "by this tool. Read BUILD.json for every input hash and output sha256." % ", ".join(str(a) for a in ctx.areas),
	         "", "## DOS: root level pack (one area at a time, option 1 of docs/gfx-p4-packaging.md)", "",
	         "1. Restore the stock files if another pack is installed: `packs/<pack>/restore.ps1 -Target \"<game folder>\"`.",
	         "2. Install: `packs/area<N>-level/install.ps1 -Target \"<game folder>\"` (`-Target` is the folder that holds "
	         "DISK2\\; `-Check` first is recommended). It writes DISK2\\8X8DC.TLB, DISK2\\BACK.TLB and the palette files "
	         "(DUNGCOM/WILDCOM) and refuses a second install.",
	         "3. The root pack is the only part DOS reads from DISK2\\ for walls, backdrop and the combat palette "
	         "(walls and backdrop: OBSERVED; the palette: HYPOTHESIS, not run).", "",
	         "## DOS: design folder (event pictures and monsters)", "",
		         "Copy `design-local/common/*` (CPIC1<id>.TLB monsters, PIC<letter>1<id>.TLB event pictures, "
		         "DUNG100<set>.TLB combat-room tiles, %d files) into the " % len(dung) +
		         "module design folder that uses them. For area %d that is `design/area%d/%s/` (GAME001.DAT and "
		         "GEO%03d.DAT with the picture bindings applied; copy the whole folder). "
		         "DOS does not read the `.ctl` wall files from a design folder, so do not expect `design-local/area<N>/` "
		         "to change DOS walls." % (da, da, da_name, da),
	         "", "## OpenUA: design-local", "",
	         "`design-local/area<N>/8x8d101<4|5|6>.ctl` are the area's three wall sets (per-id overrides, ADR-0011). "
	         "`design-local/common/` holds the CPIC, PIC and DUNG room-tile files. Copy them into the area's design folder "
	         "(`POR<M>B<block>.DSN`). Nothing here replaces a stock file in OpenUA's own assets.", "",
	         "## Contents", "",
	         "- `walls/area<N>/`: perid/*.ctl, 8X8DC.TLB (the three sets), manifest.json, build.json, coverage.md",
	         "- `backdrop/area<N>/BACK.TLB`: picture 8 with the area's sky", "- `combat/`: inventory/, cpic/ (CPIC1<id>.TLB, "
	         "palette-patch.json, report.json)",
	         "- `pictures/p2/`: PIC*.TLB, bindings.json, plan.json; `design/area<M>/`: the design variant",
	         "- `packs/area<N>-level/`: install.ps1, restore.ps1, MANIFEST.json, DISK2\\ files (only the replaced ones)",
	         "- `design-local/`: common/ (%d CPIC, %d PIC, %d DUNG room tiles), area<N>/ (per-id wall .ctl)"
	         % (len(combat), len(pics), len(dung)),
	         ""]
	(ctx.out / "README.md").write_text("\n".join(lines), encoding="utf-8")


STEP_FUNCS: Dict[str, Callable[[Ctx], None]] = {
	"walls": step_walls,
	"backdrop": step_backdrop,
	"combat": step_combat,
	"pictures": step_pictures,
	"designs": step_designs,
	"package": step_package,
}


# --------------------------------------------------------------------------- plan

def plan_doc(cfg: dict, cfg_path: Path, install: Path, frua: Path, out: Path, areas: List[int],
             requested: List[str], run: List[str]) -> dict:
	per_area = {}
	for a in areas:
		c = cfg["areas"][str(a)]
		per_area[str(a)] = {"block": c["block"], "group_blocks": c["group_blocks"],
		                    "group_records": c.get("group_records"), "mode": c["mode"], "swap": c.get("swap", []),
		                    "sky_ega": c["sky_ega"], "sky_rgb": list(ppl.ega_rgb(c["sky_ega"])),
		                    "set_ids": list(SET_IDS), "note": c.get("note", "")}
	return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "dry_run": True,
	        "config": _rel(cfg_path), "install": str(install), "frua": str(frua), "out": out.as_posix(),
	        "areas": areas, "steps_requested": requested, "steps_run": run,
	        "dependencies": {s: list(DEPENDS[s]) for s in STEPS}, "per_area": per_area,
	        "outputs": ["walls/area<N>/8X8DC.TLB", "backdrop/area<N>/BACK.TLB", "combat/cpic/",
	                    "pictures/p2/", "design/area%d/<POR folder>.DSN/" % cfg["pictures"]["design_area"],
	                    "packs/area<N>-level/", "design-local/", "README.md", "BUILD.json", "run_log.json"],
	        "playable": False}


# --------------------------------------------------------------------------- build and BUILD.json

def build_folder(cfg: dict, cfg_path: Path, install: Path, frua: Path, out: Path, areas: List[int],
                 requested: List[str], log: Callable[[str], None] = print) -> dict:
	run = expand_steps(requested)
	if out.exists() and any(out.iterdir()):
		raise Refusal("%s exists and is not empty" % out)
	out.mkdir(parents=True, exist_ok=True)
	ctx = Ctx(cfg, cfg_path, install, frua, out, areas)
	t_all = time.time()
	for s in run:
		t0 = time.time()
		log("== step %s (areas %s)" % (s, ",".join(str(a) for a in areas)))
		STEP_FUNCS[s](ctx)
		ctx.timings[s] = round(time.time() - t0, 2)
		ctx.steps_run.append(s)
	ctx.timings["total"] = round(time.time() - t_all, 2)
	return write_build_json(ctx, requested, run)


def list_outputs(out: Path) -> Dict[str, Path]:
	res = {}
	for p in sorted(out.rglob("*")):
		if p.is_file():
			rel = p.relative_to(out).as_posix()
			if rel == "BUILD.json" or rel in UNHASHED:
				continue
			res[rel] = p
	return res


def write_build_json(ctx: Ctx, requested: List[str], run: List[str]) -> dict:
	inputs = {}
	for label, p in sorted(ctx.inputs.items()):
		if p.is_file():
			inputs[label] = {"path": _rel(p), "sha256": sha256_file(p), "bytes": p.stat().st_size}
		else:
			inputs[label] = {"path": _rel(p), "missing": True}
	cfg_sha = sha256_file(ctx.cfg_path)
	tools = {}
	for t in TOOL_FILES:
		p = REPO / t
		if p.is_file():
			tools[t] = git_blob_sha1(p)
	outs = {}
	for rel, p in list_outputs(ctx.out).items():
		outs[rel] = {"sha256": sha256_file(p), "bytes": p.stat().st_size}
		emb = _path_embedded(p, ctx.out)
		if emb is not None:
			outs[rel] = {"path_embedded": True, "sha256_path_normalised": sha256_bytes(emb)}
	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "playable": False,
		"steps_requested": requested, "steps_run": run, "areas": ctx.areas,
		"config": {"path": _rel(ctx.cfg_path), "sha256": cfg_sha, "schema": CONFIG_SCHEMA},
		"tools_git_blob_sha1": tools,
		"inputs": inputs,
		"outputs": outs,
		"output_count": len(outs),
		"hash_note": "outputs are sha256 of the bytes on disk; files that record their build folder path are "
		             "compared after path normalisation by compare_builds (see docs/gfx-p10-build-module.md)",
	}
	(ctx.out / "BUILD.json").write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	log_doc = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "steps": ctx.timings,
	           "unhashed": True}
	(ctx.out / "run_log.json").write_text(json.dumps(log_doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	return doc


# --------------------------------------------------------------------------- determinism

def build_root_forms(root: Path) -> List[str]:
	"""The forms in which a tool may write the build folder: absolute posix, absolute native, JSON-escaped
	native, and the repo-relative posix path (longest first, so one form never clips another)."""
	r = root.resolve()
	forms = {r.as_posix(), str(r), str(r).replace("\\", "\\\\")}
	try:
		forms.add(r.relative_to(REPO).as_posix())
	except ValueError:
		pass
	return sorted(forms, key=len, reverse=True)


def _normalise(text: bytes, root: Path) -> bytes:
	"""Replace the build folder's own path (in the forms the tools write it) with <BUILD>."""
	s = text.decode("utf-8")
	for form in build_root_forms(root):
		# a form only matches where the folder name ends (not inside "<name>-rerun")
		s = re.sub(re.escape(form) + r"(?![A-Za-z0-9_.\-])", "<BUILD>", s)
	return s.encode("utf-8")


def _path_embedded(p: Path, root: Path) -> Optional[bytes]:
	"""The path-normalised bytes of a UTF-8 text file that records its build folder, else None."""
	try:
		raw = p.read_bytes()
		text = raw.decode("utf-8")
	except UnicodeDecodeError:
		return None
	norm = _normalise(raw, root)
	return norm if norm != raw else None


def _comparable_build_json(doc: dict) -> dict:
	"""BUILD.json without the raw hash and size of path-embedded outputs (their normalised hash stays)."""
	d = json.loads(json.dumps(doc))
	for rel, e in d.get("outputs", {}).items():
		if e.get("path_embedded"):
			d["outputs"][rel] = {"path_embedded": True, "sha256_path_normalised": e["sha256_path_normalised"]}
	return d


def compare_builds(a: Path, b: Path) -> dict:
	"""Compare two build folders file by file.
	raw_equal: identical bytes. path_equal: identical after the build folder's own path is replaced by <BUILD>
	(only for UTF-8 text; a binary file with a different raw hash counts as a difference). BUILD.json is compared
	raw too. run_log.json (timings) is not compared."""
	fa, fb = list_outputs(a), list_outputs(b)
	names = sorted(set(fa) | set(fb))
	raw_same, path_only, differ, missing = [], [], [], []
	for n in names:
		if n not in fa or n not in fb:
			missing.append(n)
			continue
		da, db_ = fa[n].read_bytes(), fb[n].read_bytes()
		if da == db_:
			raw_same.append(n)
			continue
		try:
			if _normalise(da, a) == _normalise(db_, b):
				path_only.append(n)
				continue
		except UnicodeDecodeError:
			pass
		differ.append(n)
	ba, bb = a / "BUILD.json", b / "BUILD.json"
	build_same = ba.is_file() and bb.is_file() and (
		_comparable_build_json(json.loads(ba.read_text(encoding="utf-8")))
		== _comparable_build_json(json.loads(bb.read_text(encoding="utf-8"))))
	ok = not differ and not missing and build_same
	return {"ok": ok, "files": len(names), "raw_identical": len(raw_same), "identical_after_path_normalisation":
	        len(path_only), "different": differ, "missing": missing, "path_normalised_files": path_only,
	        "build_json_identical": build_same,
	        "build_json_note": "compared with the raw hash and size of path-embedded outputs removed"}


# --------------------------------------------------------------------------- CLI

def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--install", required=True, type=Path, help="PoR install folder (contains POOLRAD; read only)")
	ap.add_argument("--frua", required=True, type=Path, help="Unlimited Adventures folder (contains DISK2; read only)")
	ap.add_argument("--out", required=True, type=Path, help="new folder under a folder named data")
	ap.add_argument("--areas", default=None, help="comma list, default 1,2,3,4,5,6,8,7")
	ap.add_argument("--steps", default="all", help="comma list of %s (default all)" % ",".join(STEPS))
	ap.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
	ap.add_argument("--dry-run", action="store_true", help="print the plan; write nothing")
	ap.add_argument("--check-determinism", action="store_true",
	                help="build again into <out>-rerun and compare every output; writes <out>.determinism.json")
	args = ap.parse_args(argv)
	try:
		cfg = load_config(args.config)
		areas = parse_areas(args.areas, cfg)
		requested = parse_steps(args.steps)
		out = check_out(args.out)
		run = expand_steps(requested)
		if args.dry_run:
			doc = plan_doc(cfg, args.config, args.install, args.frua, out, areas, requested, run)
			print(json.dumps(doc, indent=1, sort_keys=True))
			return 0
		check_installs(args.install, args.frua)
		doc = build_folder(cfg, args.config, args.install, args.frua, out, areas, requested)
		print("built %s: %d outputs; steps %s" % (out, doc["output_count"], ",".join(run)))
		if args.check_determinism:
			rerun = out.with_name(out.name + "-rerun")
			check_out(rerun)
			build_folder(cfg, args.config, args.install, args.frua, rerun, areas, requested)
			rep = compare_builds(out, rerun)
			(out.with_name(out.name + ".determinism.json")).write_text(
				json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")
			print("determinism: %s (%d files; raw identical %d; identical after path normalisation %d; different %s)"
			      % ("OK" if rep["ok"] else "FAILED", rep["files"], rep["raw_identical"],
			         rep["identical_after_path_normalisation"], rep["different"]))
			return 0 if rep["ok"] else 1
	except (Refusal, OSError, ValueError, KeyError) as exc:
		print("gfx_build_module: refused: %s" % exc, file=sys.stderr)
		return 2
	return 0


if __name__ == "__main__":
	sys.exit(main())
