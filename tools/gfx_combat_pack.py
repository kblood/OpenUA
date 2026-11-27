#!/usr/bin/env python3
"""G-ART A4f: pack a design-local combat picture for every monster the slice's encounters use.

Status: OFFLINE TOOL, playable: false. It reads the converted encounter JSON, the PoR monster map
and the Pool of Radiance CPIC2 blocks (read only) and the stock DISK2 CPIC.TLB (read only, for the
palette item). It writes new files into a folder under a folder named data. It never writes an
install and never touches the DOS work copy.

Per monster (FRUA id), the output is one per-id file CPIC1<id:03>.TLB, a TILE container with THREE
items (layout rule: docs/gfx-picture-item-layout.md section 5; the palette item is the A4f test):
  item 0  bank-0 picture (planar, method 0x15, keyed: PoR 0 -> entry 255, PoR 8 -> entry 0)
  item 1  bank-1 picture (the same picture: the stock pairs id a with a+128; the pairing is not shown)
  item 2  a palette item (stock header 01 00 first count 00 18, 112 entries 144..255), with the EGA RGB
          written on the window entries and the stock colours everywhere else. Its index is written as
          the container's byte 11 (hdr[11] = 2), the way the stock root CPIC names its palette item.

Window (A4d/A4e rule, MEAS): the least-used stock entries 174,179,193,194,202,228,247,252,254, given to
the PoR colours 3,4,5,6,7,9,11,12,15 in ascending order, shared by every packed monster so one map
serves them all. A monster needing colours outside that set is refused, not silently recoloured.

Monsters: the FRUA ids and names come from the converted encounter JSON (tools/por_encounter_events.py
output). The PoR picture block of a name comes from the PoR monster map (walked area fights,
`framings/conservative/observed_fights`). A monster with no walked fight naming it is listed as
UNMAPPED with the reason; it is not packed.

Labels: MEAS = read from a file here; HYPOTHESIS = not settled by a run.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_a4d_cpic_splice as a4d  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import gfx_cpic_convert as gcc  # noqa: E402

TOOL = "tools/gfx_combat_pack.py"
SCHEMA = "openua.gfx-combat-pack"
PIC_FILE = "CPIC2"          # PoR combat picture file of the area-2 fights (MEAS, docs/gfx-a4c-combat-art.md)
PAL_INDEX = 2               # palette item index, written as container byte 11 (HYPOTHESIS: the stock rule)
PAL_FIRST, PAL_COUNT = 144, 112
KEY = a4e.KEY
WINDOW = tuple(a4e.DEFAULT_WINDOW)   # 174,179,193,194,202,228,247,252,254 (MEAS, least-used)
DEFAULT_ENC = Path("data/work/por-slice/run-corrected/encounters/encounter-events.json")
DEFAULT_MAP = Path("data/work/por-monster-area-map/run2/monster-area-map.json")


class Refusal(a4e.Refusal):
	pass


def sha256(b: bytes) -> str:
	return a4e.sha256(b)


# --------------------------------------------------------------------------
# Monster list and PoR picture blocks
# --------------------------------------------------------------------------


def load_encounter_monsters(enc: dict) -> List[dict]:
	"""FRUA monsters the encounters use: id, name, the encounter ids that use them, and the resolved name."""
	resolved = {int(m["id"]): m.get("resolved_name") for m in enc.get("monsters", [])}
	seen: Dict[int, dict] = {}
	for e in enc.get("encounters", []):
		for m in e.get("monsters", []):
			k = int(m["id"])
			rec = seen.setdefault(k, {"id": k, "name": m["name"], "encounters": [], "resolved_name": resolved.get(k)})
			if rec["name"] != m["name"]:
				raise Refusal("monster id %d has two names: %r and %r" % (k, rec["name"], m["name"]))
			if e["id"] not in rec["encounters"]:
				rec["encounters"].append(e["id"])
	for k, rec in seen.items():
		if rec["resolved_name"] is not None and rec["resolved_name"] != rec["name"]:
			raise Refusal("monster id %d: encounter says %r, root MONST says %r" % (k, rec["name"], rec["resolved_name"]))
	return [seen[k] for k in sorted(seen)]


def find_key(obj, key: str):
	"""The first value stored under `key` anywhere in a JSON tree (depth first), or None."""
	if isinstance(obj, dict):
		if key in obj:
			return obj[key]
		for v in obj.values():
			r = find_key(v, key)
			if r is not None:
				return r
	elif isinstance(obj, list):
		for v in obj:
			r = find_key(v, key)
			if r is not None:
				return r
	return None


def por_block_by_name(mon_map: dict) -> Dict[str, dict]:
	"""PoR name -> {block, fights}: every walked area fight that names the monster must agree on the block."""
	fights = find_key(mon_map, "observed_fights") or []
	out: Dict[str, dict] = {}
	for f in fights:
		if f.get("status") != "walked" or f.get("picture_block") is None:
			continue
		name, blk = f.get("observed_name"), int(f["picture_block"])
		rec = out.setdefault(name, {"block": blk, "fights": []})
		if rec["block"] != blk:
			raise Refusal("%s: walked fights disagree on the picture block (%d and %d)" % (name, rec["block"], blk))
		rec["fights"].append(f.get("id"))
	return out


def plan_packs(monsters: Sequence[dict], blocks: Dict[str, dict]) -> Tuple[List[dict], List[dict]]:
	packed, unmapped = [], []
	for m in monsters:
		b = blocks.get(m["name"])
		if b is None:
			unmapped.append({"id": m["id"], "name": m["name"],
							 "reason": "no walked PoR area fight names this monster, so no picture block was observed"})
		else:
			packed.append(dict(m, block=b["block"], fights=b["fights"]))
	return packed, unmapped


# --------------------------------------------------------------------------
# Pictures, palette and the container
# --------------------------------------------------------------------------


def frame_of(install: Path, pic_file: str, block: int):
	data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
	ent = gpc.select_block(entries, block, None)
	return gcc.frame0(gpc.raw_of(data, base, ent))


def stock_palette_item(stock_cpic: bytes) -> bytes:
	"""Item 1 of the stock DISK2 CPIC.TLB: the 144..255 palette (MEAS, docs/gfx-a4d-combat-art-dos.md section 2)."""
	io, il = a4e.items_of(stock_cpic)[1]
	item = stock_cpic[io:io + il]
	first, count = struct.unpack_from("<HH", item, 2)
	if (first, count) != (PAL_FIRST, PAL_COUNT) or (item[7] & 0x0F) != 8:
		raise Refusal("stock CPIC item 1 is not the 144..255 palette (first %d, count %d)" % (first, count))
	if len(item) < a4e.PAL_HDR + 3 * count:
		raise Refusal("stock CPIC palette item is short")
	return item


def stock_rgb(item: bytes, entry: int) -> Tuple[int, int, int]:
	first, _ = struct.unpack_from("<HH", item, 2)
	o = a4e.PAL_HDR + 3 * (entry - first)
	return tuple(item[o:o + 3])  # type: ignore[return-value]


def palette_with_window(item: bytes, rgb_of: Dict[int, Tuple[int, int, int]]) -> bytes:
	first, count = struct.unpack_from("<HH", item, 2)
	out = bytearray(item)
	for a, rgb in sorted(rgb_of.items()):
		if not (first <= a < first + count):
			raise Refusal("entry %d outside the palette %d..%d" % (a, first, first + count - 1))
		o = a4e.PAL_HDR + 3 * (a - first)
		out[o:o + 3] = bytes(rgb)
	return bytes(out)


def pack_bytes(bank: bytes, pal_item: bytes) -> bytes:
	return a4e.build_glib([bank, bank, pal_item], tag=b"TILE", magic=PAL_INDEX)


def verify_pack(buf: bytes, frame, cmap: Dict[int, int], rgb_of: Dict[int, Tuple[int, int, int]],
				stock_pal: bytes) -> List[str]:
	problems: List[str] = []
	items = a4e.read_glib(buf)
	if len(items) != 3:
		return ["expected 3 items, found %d" % len(items)]
	if buf[11] != PAL_INDEX:
		problems.append("byte 11 is %d, want %d" % (buf[11], PAL_INDEX))
	inv = {a: v for v, a in cmap.items()}
	expected = [None if v == 0 else v for v in frame.indices]
	for k in (0, 1):
		try:
			h, w, got = a4d.decode_item(items[k], inv)
		except a4d.Refusal as e:
			problems.append("bank %d does not decode: %s" % (k, e))
			continue
		if (h, w) != (frame.height, frame.width):
			problems.append("bank %d is %dx%d, want %dx%d" % (k, h, w, frame.height, frame.width))
		if got != expected:
			problems.append("bank %d pixels do not read back" % k)
	pal = items[2]
	if pal[:a4e.PAL_HDR] != stock_pal[:a4e.PAL_HDR]:
		problems.append("palette header is not the stock header")
	first, count = struct.unpack_from("<HH", stock_pal, 2)
	if len(pal) < a4e.PAL_HDR + 3 * count:
		return problems + ["palette item is short"]
	for i in range(count):
		a = first + i
		want = rgb_of.get(a, stock_rgb(stock_pal, a))
		got = tuple(pal[a4e.PAL_HDR + 3 * i:a4e.PAL_HDR + 3 * i + 3])
		if got != tuple(want):
			problems.append("palette entry %d reads %r, want %r" % (a, got, want))
			break
	return problems


def build_packs(install: Path, stock_cpic: bytes, packed: Sequence[dict], pic_file: str = PIC_FILE,
				cmap_override: Optional[Dict[int, int]] = None) -> dict:
	"""Pack every monster. Defaults are the A4f slice rules; the P3 run passes cmap_override (the palette plan).

	A monster row may carry its own "picture_file" (P3: CPIC<archive>); without it the pic_file argument is used."""
	frames = {m["id"]: frame_of(install, m.get("picture_file", pic_file), m["block"]) for m in packed}
	used: set = set()
	for f in frames.values():
		used.update(f.indices)
	if cmap_override is None:
		cmap = a4e.window_map(sorted(used - {0, 8}), WINDOW)   # refuses more colours than the window holds
	else:
		missing = sorted(used - set(cmap_override))
		if missing:
			raise Refusal("the colour map has no entry for PoR colours %s" % missing)
		cmap = {k: cmap_override[k] for k in sorted(used)}
		cmap.setdefault(0, a4e.KEY)
		cmap.setdefault(8, 0)
	rgb_of = a4e.rgb_map(cmap)
	stock_pal = stock_palette_item(stock_cpic)
	pal_item = palette_with_window(stock_pal, rgb_of)
	files = {}
	for m in packed:
		frame = frames[m["id"]]
		buf = pack_bytes(a4d.hlib_item(frame, cmap), pal_item)
		files[m["id"]] = {
			"buf": buf,
			"problems": verify_pack(buf, frame, cmap, rgb_of, stock_pal),
			"por_indices": sorted(set(frame.indices) - {0}),
			"name": "CPIC1%03d.TLB" % m["id"],
		}
	return {"cmap": cmap, "rgb_of": rgb_of, "stock_pal_sha256": sha256(stock_pal),
			"pal_sha256": sha256(pal_item), "files": files}


# --------------------------------------------------------------------------
# P3: every monster of the inventory (tools/gfx_p3_inventory.py), id collisions, palette plan
# --------------------------------------------------------------------------


def frame_hash(frame) -> str:
	return sha256(bytes([frame.width & 0xFF, frame.height & 0xFF]) + bytes(
		[(v if v is not None else 0) & 0xFF for v in frame.indices]))


def resolve_inventory(install: Path, inv: dict, choices: Optional[Dict[int, Tuple[str, int]]] = None) -> dict:
	"""One picture per FRUA id (a design has one id space). Returns packed rows, refusals and collisions.

	Rules, per FRUA id with candidate pictures from the inventory:
	  * one distinct picture (by pixels) -> packed;
	  * several pictures with identical pixels -> packed as the observed or first one, recorded as aliases;
	  * several different pictures, one of them observed in a walked fight -> the observed one, recorded;
	  * several different pictures, a `choices` entry given -> that one, recorded as chosen;
	  * otherwise -> REFUSED (collision), listed with every candidate;
	  * PoR names that differ for one id -> REFUSED (the id would mean two monsters)."""
	import gfx_p3_inventory as p3
	choices = choices or {}
	groups = p3.frua_groups(inv["rows"])
	packed, refused, collisions, aliases = [], [], [], []
	for fid in sorted(groups):
		rows = groups[fid]
		keys = sorted({p3.picture_key(r) for r in rows})
		names = sorted({r["poR_name"] for r in rows})
		obs = sorted({p3.picture_key(r) for r in rows if r["observed"]})
		try:
			frames = {k: frame_of(install, k[0], k[1]) for k in keys}
		except (gpc.Refusal, a4e.Refusal, ValueError, KeyError, IndexError) as e:
			refused.append({"id": fid, "names": names, "reason": "picture unreadable: %s" % e})
			continue
		hashes = {k: frame_hash(f) for k, f in frames.items()}
		distinct = sorted(set(hashes.values()))
		rec = {"id": fid, "names": names, "candidates": [list(k) for k in keys],
		       "observed": [list(k) for k in obs], "distinct_pictures": len(distinct),
		       "candidate_sizes": {"%s:%d" % k: [frames[k].width, frames[k].height] for k in keys}}
		if len(names) > 1:
			refused.append(dict(rec, reason="PoR names differ for one FRUA id: %s" % ", ".join(names)))
			collisions.append(dict(rec, resolution="refused: names differ"))
			continue
		if fid in choices:
			pick = tuple(choices[fid])
			if pick not in keys:
				refused.append(dict(rec, reason="--choose %s not among the candidates" % (pick,)))
				continue
			how = "chosen by --choose"
		elif len(distinct) == 1:
			pick = obs[0] if obs else keys[0]
			how = "identical pixels in every candidate" + ("; observed" if obs else "")
		elif len(obs) == 1:
			pick = obs[0]
			how = "several different pictures; the one observed in a walked fight"
		else:
			refused.append(dict(rec, reason="collision: %d different pictures, none or several observed"
			                    % len(distinct)))
			collisions.append(dict(rec, resolution="refused"))
			continue
		if len(distinct) > 1:
			collisions.append(dict(rec, resolution="packed %s:%d (%s)" % (pick[0], pick[1], how)))
		elif len(keys) > 1:
			aliases.append(dict(rec, packed=["%s:%d" % pick], note="same pixels in every candidate"))
		groups_rows = [r for r in rows if p3.picture_key(r) == pick]
		packed.append({
			"id": fid, "name": names[0], "picture_file": pick[0], "block": pick[1],
			"encounters": sorted({"area%d-block%d" % (r["area"], r["block_id"]) for r in rows}),
			"por_groups": [{"area": r["area"], "block": r["block_id"], "poR_id": r["poR_id"],
			                "poR_name": r["poR_name"], "picture": [r["picture_file"], r["picture_block"]]}
			               for r in rows],
			"pick_rule": how, "chosen_rows": len(groups_rows),
		})
	return {"packed": packed, "refused": refused, "collisions": collisions, "aliases": aliases}


def run_inventory(install: Path, stock_dir: Path, inv: dict, out: Path,
                  choices: Optional[Dict[int, Tuple[str, int]]] = None, contact: bool = True) -> dict:
	"""P3 driver: resolve ids, plan the root palette (read only), pack, read back from disk, write outputs."""
	import gfx_p3_palette_plan as ppl
	stock_cpic, dungcom, wildcom = ppl.load_stock(stock_dir)
	res = resolve_inventory(install, inv, choices)
	packed = res["packed"]
	if not packed:
		raise Refusal("nothing to pack")
	colours = set()
	for m in packed:
		colours.update(frame_of(install, m["picture_file"], m["block"]).indices)
	plan_res = ppl.run(stock_cpic, dungcom, wildcom, sorted(colours - {0, 8}))
	plan = plan_res["plan"]
	cmap = {0: a4e.KEY, 8: 0}
	cmap.update(plan["assign"])
	built = build_packs(install, stock_cpic, packed, cmap_override=cmap)
	bad = [m for m in built["files"].values() if m["problems"]]
	if bad:
		raise Refusal("read-back failed: %s" % "; ".join(sorted({p for m in bad for p in m["problems"]})[:5]))
	out.mkdir(parents=True, exist_ok=True)
	files_rep = {}
	stock_pal = stock_palette_item(stock_cpic)
	for m in packed:
		f = built["files"][m["id"]]
		path = out / f["name"]
		path.write_bytes(f["buf"])
		disk = path.read_bytes()
		frame = frame_of(install, m["picture_file"], m["block"])
		again = verify_pack(disk, frame, cmap, built["rgb_of"], stock_pal)
		if again or disk != f["buf"]:
			raise Refusal("%s does not read back from disk: %s" % (f["name"], again))
		files_rep[f["name"]] = {"sha256": sha256(disk), "bytes": len(disk), "items": 3, "read_back": "ok",
		                        "picture": [m["picture_file"], m["block"]], "id": m["id"]}
	ppl.write_outputs(plan_res, out)
	import gfx_p3_contact as p3c
	sheets, contact_info = [], []
	for m in packed:
		disk = (out / built["files"][m["id"]]["name"]).read_bytes()
		W, H, rgb, info = p3c.contact_for(built["files"][m["id"]]["name"], frame_of(install, m["picture_file"], m["block"]), disk)
		sheets.append((built["files"][m["id"]]["name"][:-4], W, H, rgb, info))
		contact_info.append(info)
	sheet_rep = p3c.write_sheets(out, sheets)
	contact_doc = {"tool": p3c.TOOL, "playable": False, "monsters": contact_info, "sheets": sheet_rep}
	(out / "contact.json").write_text(json.dumps(contact_doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	report = {
		"schema": SCHEMA + "-p3", "schema_version": 1, "tool": TOOL, "playable": False,
		"status": "P3 pack: per-id design-local files; palette is ROOT DUNGCOM/WILDCOM (A4e/A4f) and NOT applied",
		"pal_index": PAL_INDEX,
		"colour_map": {str(v): a for v, a in sorted(cmap.items())},
		"entries_rgb": {str(a): list(v) for a, v in sorted(built["rgb_of"].items())},
		"stock_palette_sha256": built["stock_pal_sha256"], "palette_item_sha256": built["pal_sha256"],
		"monsters": [dict(m, file=m_file(built, m)) for m in packed],
		"refused": res["refused"], "collisions": res["collisions"], "aliases": res["aliases"],
		"contact": "contact.json", "contact_mismatch_pixels": sum(i["file_rgb_mismatch_pixels"] for i in contact_info),
		"unmapped_rows": [r for r in inv["rows"] if r["status"] != "packable"],
		"files": files_rep, "palette_patch": "palette-patch.json", "damage": "damage.json",
	}
	(out / "report.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	return report


def m_file(built: dict, m: dict) -> str:
	return built["files"][m["id"]]["name"]


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART A4f: pack CPIC1<id>.TLB for every slice monster.")
	ap.add_argument("--encounters", type=Path, default=DEFAULT_ENC, help="converted encounter JSON (read)")
	ap.add_argument("--monster-map", type=Path, default=DEFAULT_MAP, help="PoR monster area map JSON (read)")
	ap.add_argument("--install", required=True, type=Path, help="Pool of Radiance POOLRAD folder (read only)")
	ap.add_argument("--stock-cpic", type=Path, help="stock DISK2/CPIC.TLB (read only, palette; A4f mode)")
	ap.add_argument("--pic-file", default=PIC_FILE)
	ap.add_argument("--out", required=True, type=Path, help="new folder under a folder named data")
	ap.add_argument("--inventory", type=Path,
	                help="P3 mode: inventory JSON from tools/gfx_p3_inventory.py (every module monster)")
	ap.add_argument("--stock-dir", type=Path, help="P3 mode: stock DISK2 folder (CPIC, DUNGCOM, WILDCOM; read only)")
	ap.add_argument("--choose", action="append", default=[], metavar="ID=CPICn:BLOCK",
	                help="P3 mode: pick the picture for a colliding FRUA id, e.g. 4=CPIC2:6")
	args = ap.parse_args(argv)
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	if args.out.exists() and any(args.out.iterdir()):
		print("refused: output folder not empty: %s" % args.out, file=sys.stderr)
		return 2
	if args.inventory is not None:
		if args.stock_dir is None:
			print("refused: --inventory needs --stock-dir", file=sys.stderr)
			return 2
		choices = {}
		for c in args.choose:
			try:
				fid, rest = c.split("=", 1)
				f, blk = rest.split(":", 1)
				choices[int(fid)] = (f, int(blk))
			except ValueError:
				print("refused: --choose wants ID=CPICn:BLOCK, got %r" % c, file=sys.stderr)
				return 2
		inv = json.loads(args.inventory.read_text(encoding="utf-8"))
		try:
			rep = run_inventory(args.install, args.stock_dir, inv, args.out, choices)
		except (Refusal, a4e.Refusal, a4d.Refusal) as e:
			print("refused: %s" % e, file=sys.stderr)
			return 2
		print("packed %d FRUA ids; refused %d; collisions %d" % (len(rep["monsters"]), len(rep["refused"]),
		                                                       len(rep["collisions"])))
		for m in rep["monsters"]:
			print("packed %s (%s) <- %s block %d -> %s" % (m["id"], m["name"], m["picture_file"], m["block"],
			                                             m["file"]))
		for r in rep["refused"]:
			print("refused id %s: %s" % (r["id"], r["reason"]))
		return 0
	enc = json.loads(args.encounters.read_text(encoding="utf-8"))
	mon_map = json.loads(args.monster_map.read_text(encoding="utf-8"))
	monsters = load_encounter_monsters(enc)
	packed, unmapped = plan_packs(monsters, por_block_by_name(mon_map))
	if args.stock_cpic is None:
		print("refused: --stock-cpic is required (A4f mode)", file=sys.stderr)
		return 2
	stock = args.stock_cpic.read_bytes()
	try:
		built = build_packs(args.install, stock, packed, args.pic_file)
	except a4e.Refusal as e:
		print("refused: %s" % e, file=sys.stderr)
		return 2
	bad = [m for m in built["files"].values() if m["problems"]]
	if bad:
		print("refused: read-back failed: %s" % "; ".join(sorted({p for m in bad for p in m["problems"]})[:5]),
			  file=sys.stderr)
		return 2
	args.out.mkdir(parents=True, exist_ok=True)
	report = {
		"schema": SCHEMA, "schema_version": 1, "tool": TOOL, "playable": False,
		"pic_file": args.pic_file, "pal_index": PAL_INDEX,
		"window": {"por_to_abs": {str(v): a for v, a in sorted(built["cmap"].items())},
				   "entries_rgb": {str(a): list(v) for a, v in sorted(built["rgb_of"].items())}},
		"stock_palette_sha256": built["stock_pal_sha256"], "palette_item_sha256": built["pal_sha256"],
		"monsters": [], "unmapped": unmapped, "files": {},
	}
	for m in packed:
		f = built["files"][m["id"]]
		(args.out / f["name"]).write_bytes(f["buf"])
		report["files"][f["name"]] = {"sha256": sha256(f["buf"]), "bytes": len(f["buf"]), "items": 3,
									  "read_back": "ok"}
		report["monsters"].append({"id": m["id"], "name": m["name"], "block": m["block"],
								   "encounters": m["encounters"], "file": f["name"],
								   "por_indices": f["por_indices"]})
	(args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
	for m in report["monsters"]:
		print("packed %s (%s, block %d) -> %s" % (m["id"], m["name"], m["block"], m["file"]))
	for u in unmapped:
		print("unmapped %s (%s): %s" % (u["id"], u["name"], u["reason"]))
	return 0


if __name__ == "__main__":
	sys.exit(main())
