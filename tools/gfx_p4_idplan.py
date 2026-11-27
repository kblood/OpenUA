#!/usr/bin/env python3
"""G-ART P4 task 1: how many distinct DOS wall sets do areas 1-8 need, and can one root install hold them?

Inputs (read only):
  * the per-area wall masters built by tools/gfx_wallset_build.py (data/work/gfx-a3h/area<N>/{cropped-r0,full-r0}
    and data/work/gfx-p5/area{5,7}-fullsize, area2-fullsize-fixed), each an HLIB 8X8DC.TLB whose ids 14..16 hold the
    area's three wall sets (every build so far uses 14..16, see the manifest `art_sets`);
  * the stock install's design GEO files (HDR[4..6] at file offset 28..30 = the design's three wall-set ids; 255 = unbound),
    so the ids the stock game already uses are known (MEAS, read-only).
  * the stock DISK2 id tables: 8X8DB.TLB holds ids 1..9, 8X8DC.TLB ids 10..16 (MEAS; tools/gfx_dos_tlb.read_master).

Labels: a set's identity is the hash of its 47 pieces (not its bytes), as in docs/gfx-a3-all-areas.md; the raw-byte
count is reported too. MEAS = computed here from the files; HYPOTHESIS = the DOS reading of an id file that is not tested.

Usage:
    python tools/gfx_p4_idplan.py --game "G:/Games/Unlimited Adventures" --out data/work/gfx-p4/idplan.json
"""
import argparse
import hashlib
import itertools
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402
import wall_extract as we  # noqa: E402

WORK = REPO / "data" / "work"
DC_SLOTS = (14, 15, 16)          # the area builds' group set ids (build.json group_set_ids)
DC_IDS = tuple(range(10, 17))    # ids in 8X8DC.TLB
DB_IDS = tuple(range(1, 10))     # ids in 8X8DB.TLB
NOBIND = 255

# Which build each area uses in each variant. `dos` is what the DOS runs actually used (MEAS in the docs cited).
VARIANTS = {
    "dos_validated": {
        1: ("gfx-a3h/area1/cropped-r0", "cropped; T14.19 DOS 4,7 S 98.30% (white-sky BACK)"),
        2: ("gfx-a3h/area2/cropped-r0", "cropped swap; T14.19 DOS 14,4 S 98.99%"),
        3: ("gfx-a3h/area3/full-r0", "full; T14.20 DOS 3 cells"),
        4: ("gfx-a3h/area4/cropped-r0", "cropped; T14.19 DOS 8,11 S 100.00%"),
        5: ("gfx-p5/area5-fullsize", "full; static only"),
        6: ("gfx-a3h/area6/full-r0", "full; T14.20 DOS 3 cells"),
        7: ("gfx-p5/area7-fullsize", "full; static only"),
        8: ("gfx-a3h/area8/full-r0", "full; T14.20 DOS 3 cells"),
    },
    "all_full": {
        1: ("gfx-a3h/area1/full-r0", "full; NOT run in DOS"),
        2: ("gfx-a3h/area2/full-r0", "full swap; DOS HUNG (T-P5 section 4)"),
        3: ("gfx-a3h/area3/full-r0", "full; T14.20 DOS 3 cells"),
        4: ("gfx-a3h/area4/full-r0", "full; NOT run in DOS"),
        5: ("gfx-p5/area5-fullsize", "full; static only"),
        6: ("gfx-a3h/area6/full-r0", "full; T14.20 DOS 3 cells"),
        7: ("gfx-p5/area7-fullsize", "full; static only"),
        8: ("gfx-a3h/area8/full-r0", "full; T14.20 DOS 3 cells"),
    },
    "all_full_area2_fixed": {
        1: ("gfx-a3h/area1/full-r0", "full; NOT run in DOS"),
        2: ("gfx-p5/area2-fullsize-fixed", "full, no swap; NOT run in DOS"),
        3: ("gfx-a3h/area3/full-r0", "full; T14.20 DOS 3 cells"),
        4: ("gfx-a3h/area4/full-r0", "full; NOT run in DOS"),
        5: ("gfx-p5/area5-fullsize", "full; static only"),
        6: ("gfx-a3h/area6/full-r0", "full; T14.20 DOS 3 cells"),
        7: ("gfx-p5/area7-fullsize", "full; static only"),
        8: ("gfx-a3h/area8/full-r0", "full; T14.20 DOS 3 cells"),
    },
}


def piece_key(tlb_bytes, sid):
	"""(raw sha, piece sha) of one set of a master: the piece sha hashes the 47 pieces (items 1..)."""
	s = dt.set_for_id(tlb_bytes, sid)
	raw = hashlib.sha256(s).hexdigest()[:16]
	glib = ac.convert(s, to=ac.GLIB)
	h = hashlib.sha256()
	for lo, hi in we.glib_entries(glib)[1:]:          # entry 0 is the palette; 1..47 are the pieces
		h.update((hi - lo).to_bytes(4, "little"))
		h.update(glib[lo:hi])
	return raw, h.hexdigest()[:16]


def area_sets(variant_map):
	"""{area: [ (piece_key, raw_key, label) x3 ]} for one variant, with the build path it read."""
	out = {}
	for area, (rel, label) in sorted(variant_map.items()):
		path = WORK / rel / "8X8DC.TLB"
		buf = path.read_bytes()
		out[area] = {"path": str(path.relative_to(REPO)).replace("\\", "/"), "label": label,
		             "sets": [piece_key(buf, sid) for sid in DC_SLOTS], "sha256": hashlib.sha256(buf).hexdigest()}
	return out


def distinct(per_area):
	"""-> (distinct by piece key, distinct by raw key, {piece key: [(area, group)]})."""
	pk, rk, users = set(), set(), {}
	for area, rec in per_area.items():
		for g, (p, r) in enumerate(rec["sets"]):
			pk.add(p)
			rk.add(r)
			users.setdefault(p, []).append((area, g))
	return len(pk), len(rk), users


def stock_usage(game_dir):
	"""Per stock design GEO: its HDR[4..6] set ids. -> {'<DSN>/<GEO>': (a, b, c)} and the count per id."""
	per, count = {}, {}
	for geo in sorted(Path(game_dir).glob("*.DSN/GEO*.DAT")):
		b = geo.read_bytes()
		if b[16:20] != b"HDR ":
			raise SystemExit("unexpected GEO layout: %s" % geo)
		arts = tuple(b[28:31])
		per["%s/%s" % (geo.parent.name, geo.name)] = arts
		for x in arts:
			if x != NOBIND:
				count[x] = count.get(x, 0) + 1
	return per, count


def plan_ids(users, keep_stock, stock_count):
	"""Assign the distinct sets to ids: the free ids first (not used by stock designs), then the stock ids
	not in keep_stock. Returns {piece key: id} and the list of overwritten stock ids."""
	free = [i for i in DB_IDS + DC_IDS if stock_count.get(i, 0) == 0]
	over = [i for i in DB_IDS + DC_IDS if stock_count.get(i, 0) and i not in keep_stock]
	targets = free + over
	keys = sorted(users, key=lambda k: min(users[k]))
	if len(keys) > len(targets):
		raise SystemExit("%d sets, %d ids available" % (len(keys), len(targets)))
	return {k: targets[i] for i, k in enumerate(keys)}, over


def dc_only_fit(per_area, dc_capacity=7):
	"""Largest set of areas whose distinct sets fit in the DC ids alone (10..16 = 7 ids). MEAS over all subsets."""
	best = (0, ())
	fits = []
	areas = sorted(per_area)
	for r in range(1, len(areas) + 1):
		for sub in itertools.combinations(areas, r):
			keys = set()
			for a in sub:
				keys.update(p for p, _r in per_area[a]["sets"])
			if len(keys) <= dc_capacity:
				fits.append((len(sub), len(keys), sub))
				if len(sub) > best[0]:
					best = (len(sub), sub)
	return {"max_areas": best[0], "example": list(best[1]),
	        "subsets_that_fit": sum(1 for f in fits if f[0] == best[0])}


BACK_WHITE = "data/work/gfx-a4-T14i/area1/BACK.TLB"     # picture 8 with sky (144) = white; DOS area 1 (T14.19)
BACK_CYAN = "data/work/gfx-a4-var/dos/BACK.TLB"          # picture 8 with sky = cyan 85,255,255 (DOS areas 2, 3, 4, 6, 8)
PALETTE_PATCH = "data/work/gfx-p3/run1/palette-patch.json"


def option1_spec(area, rel, back, label):
	"""Option 1 pack for one area: its three DC sets at ids 14..16 (the ids its GEO names), its BACK, the combat patch."""
	return {"schema": "openua.gfx-p4-pack", "schema_version": 1, "pack_id": "area%d-level" % area,
	        "areas": [area],
	        "sets": [{"target_id": sid, "from": "data/work/%s/8X8DC.TLB" % rel, "from_id": sid} for sid in DC_SLOTS],
	        "back": {"from": back}, "palette_patch": PALETTE_PATCH,
	        "notes": "%s. Walls: %s. Backdrop: %s." % (label, rel, "white sky" if back == BACK_WHITE else "cyan sky")}


def merged_spec(result, variant="all_full"):
	"""Option 2 pack: every distinct set at the id the plan gives it (one root install for all areas). The BACK is
	ONE picture 8 for every area, so it is the cyan one (area 1's white sky cannot coexist with the others)."""
	vmap = VARIANTS[variant]
	rec = result["variants"][variant]
	per = {a: vmap[a][0] for a in vmap}
	first = {}
	for a in sorted(vmap):
		for g, (p, _r) in enumerate(area_sets({a: vmap[a]})[a]["sets"]):
			first.setdefault(p, ("data/work/%s/8X8DC.TLB" % per[a], DC_SLOTS[g]))
	sets = []
	for p, tid in sorted(rec["id_plan"]["set_to_id"].items(), key=lambda kv: kv[1]):
		src, from_id = first[p]
		sets.append({"target_id": tid, "from": src, "from_id": from_id})
	return {"schema": "openua.gfx-p4-pack", "schema_version": 1, "pack_id": "merged-" + variant.replace("_", "-"),
	        "areas": sorted(vmap), "sets": sets, "back": {"from": BACK_CYAN}, "palette_patch": PALETTE_PATCH,
	        "notes": "Option 2: %d distinct sets in one root install; ids %s. Area 1 gets cyan sky (one BACK)."
	                 % (len(sets), sorted(s["target_id"] for s in sets))}


def write_specs(result, specs_dir):
	"""Write the option-1 spec of each area and the option-2 merged spec under specs_dir."""
	d = Path(specs_dir)
	d.mkdir(parents=True, exist_ok=True)
	written = []
	for a, (rel, label) in sorted(VARIANTS["dos_validated"].items()):
		back = BACK_WHITE if a == 1 else BACK_CYAN
		spec = option1_spec(a, rel, back, label)
		p = d / ("area%d-level.json" % a)
		p.write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8")
		written.append(str(p))
	if result["variants"]["all_full"].get("fits_16_ids"):
		spec = merged_spec(result, "all_full")
		p = d / "merged-all-full.json"
		p.write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8")
		written.append(str(p))
	return written


def run(game_dir, out):
	result = {"schema": "openua.gfx-p4-idplan", "schema_version": 1, "labels": "MEAS unless stated", "variants": {}}
	per_game, stock_count = stock_usage(game_dir)
	result["stock_designs"] = {"count": len(per_game), "ids_used": {str(k): v for k, v in sorted(stock_count.items())},
	                           "unused_ids": [i for i in DB_IDS + DC_IDS if stock_count.get(i, 0) == 0],
	                           "unbound_slots": sum(1 for a in per_game.values() for x in a if x == NOBIND)}
	stock = {}
	for name in ("8X8DC.TLB", "8X8DB.TLB"):
		b = (Path(game_dir) / "DISK2" / name).read_bytes()
		ids, _sets, _p = dt.read_master(b)
		stock[name] = [i for i, _ in ids]
	result["stock_id_tables"] = stock
	for vname, vmap in VARIANTS.items():
		per_area = area_sets(vmap)
		npk, nrk, users = distinct(per_area)
		rec = {"distinct_piece": npk, "distinct_raw": nrk, "fits_16_ids": npk <= 16,
		       "dc_only": dc_only_fit(per_area), "areas": {str(a): {k: v for k, v in r.items() if k != "sets"}
		                                             | {"sets": [p for p, _ in r["sets"]]} for a, r in per_area.items()}}
		if npk <= 16:
			keep = [1, 2]              # the two stock ids used by most stock designs stay as they are
			plan, over = plan_ids(users, keep, stock_count)
			rec["id_plan"] = {"keep_stock_ids": keep, "overwritten_stock_ids": over,
			                  "set_to_id": {p: i for p, i in sorted(plan.items(), key=lambda kv: kv[1])},
			                  "area_ids": {str(a): [plan[p] for p, _ in r["sets"]] for a, r in per_area.items()}}
			hit = {i for i in over}
			rec["stock_designs_touched"] = sorted(k for k, arts in per_game.items() if hit & set(x for x in arts if x != NOBIND))
		result["variants"][vname] = rec
	Path(out).parent.mkdir(parents=True, exist_ok=True)
	Path(out).write_text(json.dumps(result, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	return result


def main(argv=None):
	ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	ap.add_argument("--game", required=True, help="the stock install folder (read only)")
	ap.add_argument("--out", required=True, help="JSON output (under data/)")
	ap.add_argument("--specs", help="also write the pack specs (option 1 per area, option 2 merged) into this folder")
	a = ap.parse_args(argv)
	res = run(a.game, a.out)
	for k, v in res["variants"].items():
		print(k, "distinct(piece)=%d distinct(raw)=%d fits16=%s dc_only_max_areas=%d" % (
		      v["distinct_piece"], v["distinct_raw"], v["fits_16_ids"], v["dc_only"]["max_areas"]))
	if a.specs:
		for p in write_specs(res, a.specs):
			print("spec", p)
	return 0


if __name__ == "__main__":
	raise SystemExit(main())
