#!/usr/bin/env python3
"""G-ART P3: inventory of every PoR monster group in the converted module's areas, with its FRUA id and
its PoR combat picture (CPIC<archive> block <picture>).

Status: OFFLINE, playable: false, pure JSON in / JSON out (no install read; the pack step reads the
pictures). Input: the PoR monster area map (tools/por_monster_area_map.py output, run2), both of its
framings, and the converted encounter JSON (tools/por_encounter_events.py output, read for the two
fights already converted). Nothing is written under the PoR install or the FRUA install.

Unit of the inventory: one row per (PoR area = GEO number, ECL block, PoR monster id, MON archive,
PoR name). A row is one monster group that a walked load (LOAD_MONSTER) names in that block. The area
set is the module's built areas (1, 2, 3, 4, 6, 8; docs/por-conversion-plan.md P5: areas 5 and 7 have no
WALLDEF source yet and are reported, not inventoried).

Per row:
  frua_id          FRUA stock monster id from the name join (ASSUME: name equality, as the map did), or None
  picture_file     CPIC<archive> (ASSUME: the picture block is read from the CPIC file numbered like the
                   MON file, the Greybox rule; the observed ORC and KOBOLD fights agree)
  picture_block    the LOAD's picture operand (one value only; several values = ambiguous)
  status           packable | no-frua-id | no-picture | ambiguous-picture | no-archive
  observed         True when a fight the map observed (lower-bound and name match) loads this row

Frua collisions (one FRUA id, several PoR pictures) are NOT decided here: the pack step compares the
picture pixels and decides (tools/gfx_combat_pack.py). This file only lists the candidates.

Labels: MEAS = read from the map or the encounter JSON; ASSUME = the rules named above.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence

TOOL = "tools/gfx_p3_inventory.py"
SCHEMA = "openua.gfx-p3-inventory"
SCHEMA_VERSION = 1
REPO = Path(__file__).resolve().parent.parent
DEFAULT_MAP = REPO / "data/work/por-monster-area-map/run2/monster-area-map.json"
DEFAULT_ENC = REPO / "data/work/por-slice/run-corrected/encounters/encounter-events.json"
FRAMINGS = ("conservative", "spec-menus")
BUILT_AREAS = (1, 2, 3, 4, 6, 8)        # docs/por-conversion-plan.md P5 (MEAS from the module build)
NOT_BUILT_AREAS = (5, 7)                # walls not built yet: listed for information only


class Refusal(Exception):
	pass


def load_json(path: Path) -> dict:
	return json.loads(Path(path).read_text(encoding="utf-8"))


def observed_keys(map_json: dict) -> set:
	"""(area, ECL block, PoR id) of every load in a fight the map observed (lower bound met, name matched)."""
	keys = set()
	for fr in FRAMINGS:
		for f in map_json.get("framings", {}).get(fr, {}).get("observed_fights", []):
			for c in f.get("candidates", []):
				if c.get("status") != "candidate" or not c.get("meets_lower_bound") or not c.get("name_match"):
					continue
				for ld in c.get("loads", []):
					if ld.get("id") is not None:
						keys.add((int(f["area"]), int(f["block_id"]), int(ld["id"])))
	return keys


def picture_status(pics: Sequence[int], archive: Optional[int], frua_id: Optional[int]) -> str:
	if archive is None:
		return "no-archive"
	if frua_id is None:
		return "no-frua-id"
	if not pics:
		return "no-picture"
	if len(pics) > 1:
		return "ambiguous-picture"
	return "packable"


def build_rows(map_json: dict, areas: Iterable[int] = BUILT_AREAS) -> List[dict]:
	"""One row per PoR monster group in the given areas, merged over the two framings."""
	areas = set(areas)
	obs = observed_keys(map_json)
	rows: Dict[tuple, dict] = {}
	for fr in FRAMINGS:
		for r in map_json["framings"][fr]["map"]:
			if r.get("poR_id") is None or int(r["area"]) not in areas:
				continue
			key = (int(r["area"]), int(r["block_id"]), int(r["poR_id"]), r.get("poR_archive"), r.get("poR_name"))
			rec = rows.setdefault(key, {
				"area": key[0], "block_id": key[1], "poR_id": key[2], "poR_archive": key[3],
				"poR_name": key[4], "frua_id": None, "frua_name": None, "framings": {},
				"sites": {}, "count_sum": {}, "pictures": set(),
			})
			rec["framings"][fr] = r.get("pictures") or []
			rec["sites"][fr] = r.get("sites")
			rec["count_sum"][fr] = r.get("count_sum")
			for p in r.get("pictures") or []:
				rec["pictures"].add(int(p))
			fid = r.get("frua_id")
			if fid is not None:
				if rec["frua_id"] is not None and rec["frua_id"] != fid:
					raise Refusal("PoR %s (area %d block %d): framings give FRUA ids %s and %s"
					              % (key[4], key[0], key[1], rec["frua_id"], fid))
				rec["frua_id"] = int(fid)
				rec["frua_name"] = r.get("frua_name") or r.get("frua_stock_name")
	out = []
	for key in sorted(rows, key=lambda k: (k[0], k[1], k[2], str(k[3]))):
		rec = rows[key]
		pics = sorted(rec.pop("pictures"))
		arch = rec["poR_archive"]
		rec["picture_file"] = ("CPIC%d" % int(arch)) if arch is not None else None
		rec["picture_block"] = pics[0] if len(pics) == 1 else None
		rec["picture_values"] = pics
		rec["observed"] = (rec["area"], rec["block_id"], rec["poR_id"]) in obs
		rec["status"] = picture_status(pics, arch, rec["frua_id"])
		out.append(rec)
	return out


def frua_groups(rows: Sequence[dict]) -> Dict[int, List[dict]]:
	"""FRUA id -> the packable-candidate rows (rows with a FRUA id and one picture) that name it."""
	g: Dict[int, List[dict]] = {}
	for r in rows:
		if r["frua_id"] is None or r["status"] != "packable":
			continue
		g.setdefault(r["frua_id"], []).append(r)
	return g


def picture_key(r: dict) -> tuple:
	return (r["picture_file"], r["picture_block"])


def summarise(rows: Sequence[dict], conv_ids: Sequence[int]) -> dict:
	by_status: Dict[str, int] = {}
	for r in rows:
		by_status[r["status"]] = by_status.get(r["status"], 0) + 1
	unpacked = [r for r in rows if r["status"] != "packable"]
	ids = {}
	for fid, rs in frua_groups(rows).items():
		ids[fid] = sorted({picture_key(r) for r in rs})
	multi = {fid: [list(k) for k in v] for fid, v in ids.items() if len(v) > 1}
	return {
		"rows": len(rows),
		"by_status": by_status,
		"frua_ids": sorted(ids),
		"ids_with_several_pictures": multi,
		"converted_encounter_ids": sorted(set(conv_ids)),
		"unpacked_rows": [{"area": r["area"], "block": r["block_id"], "poR_id": r["poR_id"],
		                   "poR_name": r["poR_name"], "status": r["status"]} for r in unpacked],
	}


def converted_ids(enc: Optional[dict]) -> List[int]:
	if not enc:
		return []
	return [int(m["id"]) for e in enc.get("encounters", []) for m in e.get("monsters", [])]


def build(map_json: dict, enc: Optional[dict], areas: Iterable[int] = BUILT_AREAS) -> dict:
	rows = build_rows(map_json, areas)
	not_built = build_rows(map_json, NOT_BUILT_AREAS)
	return {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "playable": False,
		"status": "P3 INVENTORY (MAP-HYPOTHESIS based): framings " + ", ".join(FRAMINGS),
		"areas": sorted(set(areas)), "not_built_areas_rows": len(not_built),
		"rows": rows, "summary": summarise(rows, converted_ids(enc)),
		"labels": {"frua_id": "name join from the map (ASSUME equal names)",
		           "picture_file": "CPIC<archive> (ASSUME Greybox rule; ORC and KOBOLD observed)",
		           "observed": "fight observed in the map run (lower bound and name match)"},
	}


def render_md(inv: dict) -> str:
	L = ["# P3 inventory: PoR monster groups per module area", "",
	     "Status: %s. `playable: false`. Generated by `%s`." % (inv["status"], TOOL), "",
	     "| area | block | PoR id | PoR name | archive | FRUA id | picture | status | observed |",
	     "|---:|---:|---:|---|---:|---:|---|---|---|"]
	for r in inv["rows"]:
		pic = ("%s block %s" % (r["picture_file"], r["picture_block"])) if r["picture_block"] is not None else \
			("%s values %s" % (r["picture_file"], r["picture_values"]) if r["picture_values"] else "-")
		L.append("| %d | %d | %d | %s | %s | %s | %s | %s | %s |" % (
			r["area"], r["block_id"], r["poR_id"], r["poR_name"], r["poR_archive"],
			r["frua_id"] if r["frua_id"] is not None else "-", pic, r["status"],
			"yes" if r["observed"] else ""))
	s = inv["summary"]
	L += ["", "## Summary", "", "```json", json.dumps({k: v for k, v in s.items() if k != "unpacked_rows"},
	                                                  indent=1, sort_keys=True), "```", "",
	      "Rows in areas 5 and 7 (not built; listed for information): %d." % inv["not_built_areas_rows"], ""]
	return "\n".join(L) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="P3: inventory of PoR monster groups with FRUA ids and pictures.")
	ap.add_argument("--map", type=Path, default=DEFAULT_MAP, help="monster area map JSON (read)")
	ap.add_argument("--encounters", type=Path, default=DEFAULT_ENC, help="converted encounter JSON (read)")
	ap.add_argument("--out", type=Path, required=True, help="output folder inside a folder named data")
	args = ap.parse_args(argv)
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	enc = load_json(args.encounters) if args.encounters.exists() else None
	inv = build(load_json(args.map), enc)
	args.out.mkdir(parents=True, exist_ok=True)
	(args.out / "inventory.json").write_text(json.dumps(inv, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	(args.out / "inventory.md").write_text(render_md(inv), encoding="utf-8")
	print("rows %d; by status %s" % (inv["summary"]["rows"], inv["summary"]["by_status"]))
	return 0


if __name__ == "__main__":
	sys.exit(main())
