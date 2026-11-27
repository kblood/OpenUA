#!/usr/bin/env python3
"""G-ART P4 task 2: build a DOS hack package for one PoR level pack (root files + MANIFEST + install/restore).

DOS FRUA reads the wall masters (8X8DB/8X8DC), the backdrop (BACK) and the combat palette masters (DUNGCOM,
WILDCOM) from the game ROOT only (MEAS, docs/gfx-a4b-dos-resolver.md; the palettes are read from the root by the
same rule, HYPOTHESIS for DUNGCOM/WILDCOM which were not run). So a package is a set of replacement ROOT files.
This tool writes that set from a pack spec and never touches a game folder:

  * the input is read only (the stock DISK2 folder is passed by the caller; the tool refuses an output under
    the game folder);
  * the output folder must be inside a folder named `data` (the convention of gfx_dos_tlb) and must be new or empty;
  * for each replaced file it writes `DISK2/<name>` into the package, and `MANIFEST.json` with the sha256 and size of
    the stock original and of the pack file, the provenance of every set / picture, and the sha256 of the two
    scripts that are copied in as `install.ps1` and `restore.ps1` (tools/gfx_p4_install.ps1, tools/gfx_p4_restore.ps1).

Pack spec (schema `openua.gfx-p4-pack` v1), paths relative to the repository root or absolute:

    {"schema": "openua.gfx-p4-pack", "schema_version": 1, "pack_id": "area1-white",
     "areas": [1],
     "sets": [{"target_id": 14, "from": "data/work/gfx-a3h/area1/cropped-r0/8X8DC.TLB", "from_id": 14}, ...],
     "back": {"from": "data/work/gfx-a4-T14i/area1/BACK.TLB"},
     "palette_patch": "data/work/gfx-p3/run1/palette-patch.json",
     "notes": "free text"}

  `sets` writes each target id into whichever master holds that id in the stock files (ids 1..9 -> 8X8DB.TLB,
  ids 10..16 -> 8X8DC.TLB; the id tables are read, not assumed). `back` replaces BACK.TLB; the picture set must match
  the stock one everywhere except picture 8 (refused otherwise). `palette_patch` is a gfx-p3 palette-patch.json whose
  `entries` map (absolute entry -> [r,g,b], all in 144..254) is written into the palette item of every sub-library of
  DUNGCOM.TLB and WILDCOM.TLB (tools/gfx_a4e_combat_palette.write_palette); CPIC.TLB is not patched (its per-id files
  carry their own palette).

Usage:
    python tools/gfx_pack_dos.py --spec data/work/gfx-p4/specs/area1-white.json \
        --stock "G:/Games/Unlimited Adventures/DISK2" --out data/work/gfx-p4/pkg/area1-white
Labels: MEAS = read from the files here; HYPOTHESIS = a DOS reading that the package relies on but no run has tested.
"""
import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402  (imported for its side effects on the HLIB/GLIB converters)
import gfx_a4e_combat_palette as a4  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402

SPEC_SCHEMA = "openua.gfx-p4-pack"
MAN_SCHEMA = "openua.gfx-p4-manifest"
STATE_DIR = "OPENUA-GFX-P4"          # created in the target folder by install.ps1 (holds backup/ and state.json)
SCRIPTS = {"install.ps1": HERE / "gfx_p4_install.ps1", "restore.ps1": HERE / "gfx_p4_restore.ps1"}
PACK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
WALL_MASTERS = ("8X8DB.TLB", "8X8DC.TLB")
PALETTE_MASTERS = ("DUNGCOM.TLB", "WILDCOM.TLB")
BACK_PIC = 8
MAX_ID = 16


class Refusal(Exception):
	pass


def sha256(b):
	return hashlib.sha256(b).hexdigest()


def _rel(p):
	p = Path(p)
	if not p.is_absolute():
		p = REPO / p
	return p


def load_spec(path):
	"""Read and check a pack spec. Refuses anything it cannot write exactly."""
	try:
		spec = json.loads(Path(path).read_text(encoding="utf-8"))
	except (OSError, ValueError) as e:
		raise Refusal("spec unreadable: %s" % e)
	if spec.get("schema") != SPEC_SCHEMA or spec.get("schema_version") != 1:
		raise Refusal("spec must be schema %s v1" % SPEC_SCHEMA)
	pid = spec.get("pack_id", "")
	if not PACK_ID_RE.match(pid):
		raise Refusal("pack_id must match %s, got %r" % (PACK_ID_RE.pattern, pid))
	sets = spec.get("sets", [])
	ids = [s.get("target_id") for s in sets]
	if len(set(ids)) != len(ids):
		raise Refusal("duplicate target_id in sets")
	for s in sets:
		if not isinstance(s.get("target_id"), int) or not 1 <= s["target_id"] <= MAX_ID:
			raise Refusal("target_id must be 1..%d: %r" % (MAX_ID, s.get("target_id")))
		if not isinstance(s.get("from_id"), int) or not 1 <= s["from_id"] <= MAX_ID:
			raise Refusal("from_id must be 1..%d" % MAX_ID)
		if "from" not in s:
			raise Refusal("set %s has no 'from'" % s["target_id"])
	if not sets and "back" not in spec and "palette_patch" not in spec:
		raise Refusal("the pack changes nothing")
	return spec


def _master(path, label):
	b = _rel(path).read_bytes()
	if b[:4] != b"HLIB":
		raise Refusal("%s is not an HLIB master: %s" % (label, path))
	return b


def routing(stock_db, stock_dc):
	"""{id: filename} from the stock id tables (MEAS). Refuses an id held by neither wall master."""
	route = {}
	for name, b in (("8X8DB.TLB", stock_db), ("8X8DC.TLB", stock_dc)):
		for sid, _p in dt.read_master(b)[0]:
			route[sid] = name
	return route


def build_files(stock_dir, spec):
	"""-> list of entries {path, stock (bytes), pack (bytes), changes (dict), sources (dict)}; refuses on any check failure."""
	stock_dir = Path(stock_dir)
	stock = {}

	def read_stock(name):
		if name not in stock:
			p = stock_dir / name
			if not p.is_file():
				raise Refusal("stock file missing: %s" % p)
			stock[name] = p.read_bytes()
		return stock[name]

	out = {}
	sources = {}
	changes = {}
	sets = spec.get("sets", [])
	if sets:
		db, dc = read_stock("8X8DB.TLB"), read_stock("8X8DC.TLB")
		route = routing(db, dc)
		per_file = {"8X8DB.TLB": {}, "8X8DC.TLB": {}}
		for s in sets:
			tid = s["target_id"]
			if tid not in route:
				raise Refusal("target id %d is in neither stock wall master" % tid)
			src = _master(s["from"], "set source")
			sources[str(_rel(s["from"]).relative_to(REPO)).replace("\\", "/")] = sha256(src)
			try:
				piece_set = dt.set_for_id(src, s["from_id"])
			except KeyError:
				raise Refusal("from_id %d is not in %s" % (s["from_id"], s["from"]))
			per_file[route[tid]][tid] = piece_set
			changes.setdefault(route[tid], {})[str(tid)] = {"from": s["from"], "from_id": s["from_id"],
			                                              "from_sha256": sha256(src)[:16]}
		for name, reps in per_file.items():
			if not reps:
				continue
			base = db if name == "8X8DB.TLB" else dc
			new = dt.build_master(base, reps)
			problems = dt.verify(base, new, reps)
			if problems:
				raise Refusal("%s: verify failed: %s" % (name, problems))
			out[name] = new
	if "back" in spec:
		back_stock = read_stock("BACK.TLB")
		src = _master(spec["back"]["from"], "BACK source")
		sources[str(_rel(spec["back"]["from"]).relative_to(REPO)).replace("\\", "/")] = sha256(src)
		problems = _same_except_picture(back_stock, src, BACK_PIC)
		if problems:
			raise Refusal("BACK source: %s" % problems)
		out["BACK.TLB"] = src
		changes["BACK.TLB"] = {"picture": BACK_PIC, "from": spec["back"]["from"]}
	if "palette_patch" in spec:
		pp_path = _rel(spec["palette_patch"])
		pp = json.loads(pp_path.read_text(encoding="utf-8"))
		rgb_of = {int(k): tuple(v) for k, v in pp["entries"].items()}
		sources[str(pp_path.relative_to(REPO)).replace("\\", "/")] = sha256(pp_path.read_bytes())
		for name in PALETTE_MASTERS:
			stock_b = read_stock(name)
			new, _info = a4.write_palette(stock_b, rgb_of)
			problems = a4.verify_palette_only(stock_b, new, rgb_of)
			if problems:
				raise Refusal("%s: palette verify failed: %s" % (name, problems))
			out[name] = new
			changes[name] = {"palette_entries": sorted(rgb_of), "from": str(pp_path.relative_to(REPO)).replace("\\", "/")}
	entries = []
	for name in sorted(out):
		entries.append({"path": "DISK2/" + name, "stock": read_stock(name), "pack": out[name],
		                "changes": changes.get(name, {})})
	return entries, sources


def _same_except_picture(base, new, pic):
	"""BACK check: same id table and every picture but `pic` byte-identical (MEAS)."""
	b_ids, b_sets, _ = dt.read_master(base)
	n_ids, n_sets, _ = dt.read_master(new)
	if b_ids != n_ids:
		return ["id table differs"]
	pno = dict(b_ids)[pic]
	bad = [k for k, (x, y) in enumerate(zip(b_sets, n_sets), start=1) if k != pno and x != y]
	if len(b_sets) != len(n_sets):
		return ["picture count differs"]
	return ["picture pointer %d changed" % k for k in bad]


def safe_out(out, stock_dir):
	out = _rel(out).resolve()
	if "data" not in [p.lower() for p in out.parts]:
		raise Refusal("output must be inside a folder named data: %s" % out)
	game = Path(stock_dir).resolve().parent
	if out == game or game in out.parents:
		raise Refusal("output inside the game folder is refused: %s" % out)
	if out.exists() and any(out.iterdir()):
		raise Refusal("output folder exists and is not empty: %s" % out)
	return out


def write_package(out, entries, spec, sources, stock_dir):
	out.mkdir(parents=True, exist_ok=True)
	for e in entries:
		dst = out / e["path"]
		dst.parent.mkdir(parents=True, exist_ok=True)
		dst.write_bytes(e["pack"])
	scripts = {}
	for name, src in SCRIPTS.items():
		data = src.read_bytes()
		(out / name).write_bytes(data)
		scripts[name] = sha256(data)
	man = {
		"schema": MAN_SCHEMA, "schema_version": 1, "pack_id": spec["pack_id"],
		"areas": spec.get("areas", []), "notes": spec.get("notes", ""),
		"layout": "install target = the game folder that contains DISK2/ (no default; pass -Target)",
		"state_dir": STATE_DIR, "playable": False, "dos_status": "NOT RUN (task D4 installs it in the work copy)",
		"files": [{"path": e["path"], "stock_sha256": sha256(e["stock"]), "stock_bytes": len(e["stock"]),
		           "pack_sha256": sha256(e["pack"]), "pack_bytes": len(e["pack"]), "changes": e["changes"]}
		          for e in entries],
		"sources": sources, "scripts": scripts,
		"labels": "MEAS: hashes and id tables read from the files. HYPOTHESIS: DUNGCOM/WILDCOM and DB ids read from "
		          "the root in DOS (not run)",
	}
	(out / "MANIFEST.json").write_text(json.dumps(man, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	# read back: every pack file must hash to what the manifest says
	for f in man["files"]:
		if sha256((out / f["path"]).read_bytes()) != f["pack_sha256"]:
			raise Refusal("read-back mismatch: %s" % f["path"])
	return man


def build(spec_path, stock_dir, out_dir):
	spec = load_spec(spec_path)
	out = safe_out(out_dir, stock_dir)
	entries, sources = build_files(stock_dir, spec)
	if not entries:
		raise Refusal("no file would be written")
	return write_package(out, entries, spec, sources, stock_dir)


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	ap.add_argument("--spec", required=True)
	ap.add_argument("--stock", required=True, help="the stock DISK2 folder (read only)")
	ap.add_argument("--out", required=True, help="package folder (new, under a folder named data)")
	a = ap.parse_args(argv)
	try:
		man = build(a.spec, a.stock, a.out)
	except Refusal as e:
		print("REFUSED: %s" % e, file=sys.stderr)
		return 2
	print("package %s: %d files -> %s" % (man["pack_id"], len(man["files"]), a.out))
	for f in man["files"]:
		print("  %-16s stock %s -> pack %s" % (f["path"], f["stock_sha256"][:12], f["pack_sha256"][:12]))
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
