#!/usr/bin/env python3
"""Pool of Radiance monsters per area: which monsters each ECL block loads, and the FRUA stock monster each maps to.

Status: MAP-HYPOTHESIS. Read only. ``playable: false``. Nothing here is a FRUA
module, an event, or a loaded monster; the operand reading and the name mapping
are hypotheses with the evidence stated in the output and in
``docs/por-monster-area-map.md``.

What it does
	* Reads ``ECL1.DAX`` .. ``ECL8.DAX`` (29 blocks) from ``--install DIR`` (or its
	  ``POOLRAD`` subfolder) with ``tools/por_ecl.py`` (``parse_dax``, ``rle_decode``,
	  ``walk_block``), once per framing (``conservative`` and ``spec-menus``), and
	  keeps the monster-related instructions: LOAD_MONSTER (0x0B) and the other
	  opcodes the decoder names after monsters, combat or encounters (SETUP_MONSTER
	  0x0C, APPROACH 0x0D, CLEARMONSTERS 0x1C, PARTY_SURPRISE 0x22, SURPRISE 0x23,
	  COMBAT 0x24, ENCOUNTER_MENU 0x29, PARLAY 0x2C). Opcode names are the decoder's
	  GoldBox-derived table and are unverified.
	* Reads the PoR monster catalogue ``MON1CHA.DAX`` .. ``MON8CHA.DAX`` with
	  ``tools/por_monster_decode.py`` (``load_dax``, ``decode_record``, 285-byte
	  candidate layout). The area of an ECL or MON file is its number n.
	* Operand reading (hypothesis, tested, not assumed): LOAD_MONSTER operand 0 is
	  a monster id, operand 1 a count, operand 2 a picture block. The test is a join
	  of each LITERAL operand value (decoder codes 0x00 and 0x02) to the TOC block ids
	  of the MON archives. Resolution rule: the same-numbered archive first
	  (``same-area``); otherwise the one other archive that holds the id
	  (``other-area``); otherwise ``ambiguous-other-areas`` or ``unresolved``. Global
	  resolution (any archive) is reported too. Negative controls: the same values
	  shifted by SHIFT (mod 256), and uniform random values 0..127 from a fixed seed.
	* Operand 2 is confounded with operand 0 whenever the picture equals the id, so
	  the verdict also uses only the sites where operand 0 and operand 2 are literal
	  and differ.
	* Verdict rule for operand 0 as the id (stated before the real run; the rule was
	  written after an exploratory look at ECL2/20 and the GoldBox claim that
	  LOAD_MONSTER (#5,#1,#5) names monster 5, so it is not a blind test):
	  SUPPORTED when, over all literal operand-0 values, the same-area rate is at
	  least ID_SUPPORT_MIN, it exceeds the shifted-control rate by at least
	  ID_CONTROL_GAP, on the differing-sites subset the operand-0 rate is at least
	  ID_SUPPORT_MIN, and operand 2 is lower than operand 0 on that subset by at least
	  ID_CONTROL_GAP. Otherwise NOT ESTABLISHED. The map uses operand 0 as the
	  hypothesis reading either way, and says which verdict applied.
	* Name join: each resolved PoR record's name is normalised (upper case, single
	  spaces) and matched EXACTLY to the names of the FRUA stock monsters in the
	  install's ``DISK2/MONST.GLB`` (read with ``tools/por_frua_event_census.py``
	  ``load_root_monsters``: the name is the C-string at +96 of each PackBits-expanded
	  record, not a regex guess). A name shared by two FRUA ids is ``ambiguous``. A name
	  with no exact match is ``unmapped``, with near-miss SUGGESTIONS (abbreviation
	  expansion, or difflib ratio >= SUGGEST_CUTOFF). Suggestions are never applied.
	  The output also has an ``unmapped_review`` table: for every distinct unmapped PoR
	  name in the catalogue, the top three FRUA stock names (the same ratio and
	  abbreviation rules, with the reason for each), every row ``reviewed: false``.
	* Observed fights (ECL2 block 20, the two fights in docs/por-encounter-events.md):
	  for each fight's picture block (from docs/por-setup-monster-picture-rule.md),
	  every SETUP_MONSTER with that literal picture opens a candidate group: the
	  LOAD_MONSTER sites after the last CLEARMONSTERS before the next COMBAT. The
	  group's counts and names are compared with the observed lower bound and names.
	  Which group the screen showed is not decided here.
	* Writes ``OUT/monster-area-map.json`` and ``OUT/monster-area-map.md``. ``OUT``
	  must be new or empty and have an ancestor folder named ``data``, and must not be
	  inside or contain either install folder. No timestamps, no absolute paths.

Refusals (exit 2, named message, nothing written): a missing install file, an
unsafe or non-empty output folder, a DAX that does not parse, a MON record that is
not 285 bytes, a duplicate block id in one MON archive, or a FRUA bank that is
missing or not a DATA bank.

Usage
	python tools/por_monster_area_map.py --install "G:/Games/Pool of Radiance" \\
	    --frua "G:/Games/Unlimited Adventures" --out data/work/por-monster-area-map/run1

Stdlib only.
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import random
import sys
from pathlib import Path
from typing import Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import por_ecl  # noqa: E402  (parse_dax, rle_decode, walk_block, OPCODES, FRAMINGS)
import por_frua_event_census as fc  # noqa: E402  (load_root_monsters: FRUA MONST.GLB)
import por_monster_decode as md  # noqa: E402  (resolve_install, load_dax, decode_record, layout, Refusal)

SCHEMA = "openua.por-monster-area-map"
SCHEMA_VERSION = 1
STATUS = "MAP-HYPOTHESIS"
TOOL = "tools/por_monster_area_map.py"
OUT_JSON = "monster-area-map.json"
OUT_MD = "monster-area-map.md"
AREAS = tuple(range(1, 9))
FRAMINGS = por_ecl.FRAMINGS
MON_RECORD_SIZE = 285
FRUA_BANK = ("DISK2", "MONST.GLB")
ECL_HEADER_LEN = por_ecl.ECL_HEADER_LEN

LITERAL_CODES = (0x00, 0x02)  # the decoder's count rule reads these as literal (por_ecl.walk_block)
STRING_CODE = 0x80
LOAD_OP = 0x0B
SETUP_OP = 0x0C
CLEAR_OP = 0x1C
COMBAT_OP = 0x24
MONSTER_OPS = (0x0B, 0x0C, 0x0D, 0x1C, 0x22, 0x23, 0x24, 0x29, 0x2C)

SHIFT = 50                 # shifted control: (value + SHIFT) mod 256
CONTROL_SEED = 0x504F52    # "POR", the seed used by the other monster tools
CONTROL_RANGE = 128        # random control draws from 0..127
ID_SUPPORT_MIN = 0.9
ID_CONTROL_GAP = 0.5
SUGGEST_CUTOFF = 0.8
SUGGEST_MAX = 5
ABBREV = {"LDR": "LEADER", "LVL": "LEVEL", "DW": "DWARF", "FIGH": "FIGHTER", "MU": "MAGE",
          "LIZ-MAN": "LIZARD MAN"}

# Observed fights (docs/por-encounter-events.md, picture blocks from docs/por-setup-monster-picture-rule.md
# and docs/por-event-picture-match.md). Lower bounds are the observed sprite counts.
FIGHTS = [
	{"id": "orc-129-11-0", "value": 129, "cell": [11, 0], "picture_block": 4,
	 "observed_lower_bound": 4, "observed_name": "ORC", "area": 2, "block_id": 20},
	{"id": "kobold-134-7-0", "value": 134, "cell": [7, 0], "picture_block": 0,
	 "observed_lower_bound": 12, "observed_name": "KOBOLD", "area": 2, "block_id": 20},
]

NOT_CLAIMED = [
	"no FRUA module, event or encounter is produced",
	"no loaded-monster, group-size or positions claim: counts are the bytes' literal operands",
	"no attack, stat, THAC0, AC, HP, save or damage comparison (loss report)",
	"no picture comparison: operand 2 is a hypothesis reading only",
	"no claim about which encounter group the screen shows for an observed fight",
	"opcode names are decoder-table names (GoldBox-derived), unverified",
]


class Refuse(md.Refusal):
	"""Named refusal, shared with tools/por_monster_decode.py."""


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------
def norm_name(s: Optional[str]) -> str:
	return " ".join(str(s or "").upper().split())


def expand_name(s: Optional[str]) -> str:
	return " ".join(ABBREV.get(t, t) for t in norm_name(s).split())


# ---------------------------------------------------------------------------
# Operands and instructions
# ---------------------------------------------------------------------------
def operand_kind(d: dict) -> str:
	if d["code"] in LITERAL_CODES:
		return "literal"
	if d["code"] == STRING_CODE:
		return "string"
	return "variable"


def operand_value(d: dict) -> Optional[int]:
	"""Literal value: the 16-bit word for code 0x02, the byte for code 0x00; None otherwise."""
	if operand_kind(d) != "literal":
		return None
	return d["word"] if "word" in d else d["high"]


def simplify(inst) -> dict:
	def rec(d: dict) -> dict:
		return {"code": "0x%02X" % d["code"], "kind": operand_kind(d), "value": operand_value(d)}
	return {"offset": inst.offset, "op": inst.opcode, "opcode": "0x%02X" % inst.opcode,
	        "mnemonic": inst.mnemonic, "length": inst.length,
	        "operands": [rec(d) for d in inst.operands],
	        "count_operands": [rec(d) for d in inst.count_operands]}


def walk_blocks(blocks: list, framing: str) -> list:
	"""Walk each block once under one framing; keep the monster-related instructions."""
	out = []
	for b in blocks:
		insts, _edges, stop = por_ecl.walk_block(b["raw"], framing)
		decoded = sum(i.length for i in insts)
		body = len(b["raw"]) - ECL_HEADER_LEN
		out.append({
			"block": b,
			"walk": {"stop": stop.kind, "stop_offset": stop.offset, "stop_detail": stop.detail,
			         "instructions": len(insts), "decoded_bytes": decoded, "body_bytes": body,
			         "coverage": round(decoded / body, 4) if body else 1.0},
			"monster_instructions": [simplify(i) for i in insts if i.opcode in MONSTER_OPS],
		})
	return out


def load_sites(walked: list, framing: str) -> list:
	"""One record per LOAD_MONSTER: operand values 0 (id), 1 (count), 2 (picture), None if not literal."""
	sites = []
	for w in walked:
		b = w["block"]
		for ins in w["monster_instructions"]:
			if ins["op"] != LOAD_OP:
				continue
			ops = ins["operands"]
			vals = [o["value"] for o in ops]
			kinds = [o["kind"] for o in ops]
			sites.append({"framing": framing, "area": b["area"], "archive": b["archive"],
			              "block_id": b["block_id"], "toc_index": b["toc_index"],
			              "offset": ins["offset"], "values": vals, "kinds": kinds})
	return sites


# ---------------------------------------------------------------------------
# The join: literal operand values against MON block ids
# ---------------------------------------------------------------------------
def resolve(value: Optional[int], area: int, ids_by_area: dict) -> tuple:
	"""(resolved archive area or None, rule status). Same-numbered archive first, then the one other archive."""
	if value is None:
		return None, "not-literal"
	if value in ids_by_area.get(area, set()):
		return area, "same-area"
	others = sorted(a for a, ids in ids_by_area.items() if a != area and value in ids)
	if len(others) == 1:
		return others[0], "other-area"
	if others:
		return None, "ambiguous-other-areas"
	return None, "unresolved"


def hit_rate(pairs: list, ids_by_area: dict) -> dict:
	"""pairs: [(area, value)]. Same-area hits over the literal values."""
	total = len(pairs)
	same = sum(1 for a, v in pairs if v is not None and v in ids_by_area.get(a, set()))
	anywhere = sum(1 for a, v in pairs if v is not None and any(v in s for s in ids_by_area.values()))
	return {"total": total, "same_area": same,
	        "same_area_rate": round(same / total, 4) if total else None,
	        "global_any_rate": round(anywhere / total, 4) if total else None}


def operand_reading(sites: list, ids_by_area: dict) -> dict:
	"""Test which LOAD_MONSTER operand is a monster id. Returns stats, controls and the verdict."""
	per_pos = {}
	rng = random.Random(CONTROL_SEED)
	for pos in range(3):
		pairs = [(s["area"], s["values"][pos]) for s in sites if pos < len(s["values"])
		         and s["values"][pos] is not None]
		statuses = {}
		for s in sites:
			if pos < len(s["values"]):
				_a, st = resolve(s["values"][pos], s["area"], ids_by_area)
				statuses[st] = statuses.get(st, 0) + 1
		shift_pairs = [(a, (v + SHIFT) % 256) for a, v in pairs]
		rand_pairs = [(a, rng.randrange(CONTROL_RANGE)) for a, _v in pairs]
		per_pos[pos] = {"literal": len(pairs), "resolution": dict(sorted(statuses.items())),
		                "observed": hit_rate(pairs, ids_by_area),
		                "shift_control": hit_rate(shift_pairs, ids_by_area),
		                "random_control": hit_rate(rand_pairs, ids_by_area)}
	# The confound: operand 2 equals operand 0 at many sites. Use only differing sites.
	diff = [s for s in sites if len(s["values"]) == 3 and None not in (s["values"][0], s["values"][2])
	        and s["values"][0] != s["values"][2]]
	subset = {}
	for pos in (0, 2):
		pairs = [(s["area"], s["values"][pos]) for s in diff]
		subset["pos%d" % pos] = hit_rate(pairs, ids_by_area)
	r0 = per_pos[0]["observed"]["same_area_rate"]
	s0 = per_pos[0]["shift_control"]["same_area_rate"]
	sub0 = subset["pos0"]["same_area_rate"]
	sub2 = subset["pos2"]["same_area_rate"]
	supported = (r0 is not None and sub0 is not None and sub2 is not None
	             and r0 >= ID_SUPPORT_MIN and (r0 - s0) >= ID_CONTROL_GAP
	             and sub0 >= ID_SUPPORT_MIN and (sub0 - sub2) >= ID_CONTROL_GAP)
	return {"positions": {"pos%d" % k: v for k, v in per_pos.items()},
	        "differing_sites": {"count": len(diff), **subset},
	        "verdict": "SUPPORTED" if supported else "NOT ESTABLISHED",
	        "rule": ("operand 0 is an id when: same-area rate >= %.1f; minus the shifted-control rate >= %.1f; "
	                 "on differing sites the operand-0 rate >= %.1f; operand 2 is lower by >= %.1f on those sites"
	                 % (ID_SUPPORT_MIN, ID_CONTROL_GAP, ID_SUPPORT_MIN, ID_CONTROL_GAP)),
	        "hypothesis_reading": {"operand0": "monster id", "operand1": "count",
	                               "operand2": "picture block (GoldBox E5 claim; Greybox D3)"}}


# ---------------------------------------------------------------------------
# FRUA names
# ---------------------------------------------------------------------------
def frua_index(frua: dict) -> tuple:
	"""frua: {id: name}. Returns (norm name -> sorted ids, id -> norm name)."""
	by_name: dict = {}
	by_id: dict = {}
	for mid in sorted(frua):
		n = norm_name(frua[mid])
		if not n:
			continue
		by_id[mid] = n
		by_name.setdefault(n, []).append(mid)
	return by_name, by_id


def frua_match(name: str, by_name: dict, by_id: dict) -> tuple:
	"""(frua id or None, status, suggestions). Exact normalised name only; suggestions are never applied."""
	n = norm_name(name)
	ids = by_name.get(n, [])
	if len(ids) == 1:
		return ids[0], "mapped", []
	if len(ids) > 1:
		return None, "ambiguous", [{"frua_id": i, "how": "exact name shared by %d ids" % len(ids)}
		                           for i in ids[:SUGGEST_MAX]]
	sugg = []
	exp = expand_name(name)
	for fid in sorted(by_id):
		if expand_name(by_id[fid]) == exp and n != by_id[fid]:
			sugg.append({"frua_id": fid, "frua_name": by_id[fid], "how": "abbreviation-expanded match"})
	for cand in difflib.get_close_matches(n, sorted(set(by_id.values())), n=SUGGEST_MAX, cutoff=SUGGEST_CUTOFF):
		ratio = round(difflib.SequenceMatcher(None, n, cand).ratio(), 3)
		for fid in sorted(i for i, v in by_id.items() if v == cand):
			sugg.append({"frua_id": fid, "frua_name": cand, "how": "close match ratio %.3f" % ratio})
	seen = set()
	uniq = []
	for s in sugg:
		k = (s["frua_id"], s["how"])
		if k not in seen:
			seen.add(k)
			uniq.append(s)
	return None, "unmapped", uniq[:SUGGEST_MAX]


REVIEW_TOP = 3


def unmapped_review(catalogue: dict, names: dict, loaded: set) -> list:
	"""One row per distinct unmapped PoR name in the catalogue, with the closest FRUA stock
	names and the reason for each. Every row is reviewed: false and nothing here is applied.
	Ranking: abbreviation-expanded equality first, then difflib ratio, then the lower FRUA id.
	`loaded` is the set of normalised PoR names that some LOAD_MONSTER site reaches."""
	by_name, by_id = frua_index(names)
	stock = sorted(set(by_id.values()))
	seen: dict = {}
	for area in AREAS:
		for bid in sorted(catalogue.get(area, {})):
			rec = catalogue[area][bid]
			n = norm_name(rec["name"])
			if not n or frua_match(n, by_name, by_id)[1] != "unmapped":
				continue
			seen.setdefault(n, []).append({"area": area, "poR_id": bid})
	rows = []
	for n in sorted(seen):
		exp = expand_name(n)
		scored = []
		for cand in stock:
			ratio = difflib.SequenceMatcher(None, n, cand).ratio()
			expanded_eq = expand_name(cand) == exp
			shared = sorted(set(n.split()) & set(cand.split()))
			if not expanded_eq and ratio < SUGGEST_CUTOFF and not shared:
				continue
			scored.append((not expanded_eq, -ratio, cand, shared, ratio, expanded_eq))
		scored.sort(key=lambda t: (t[0], t[1], t[2]))
		sugg = []
		for _no, _r, cand, shared, ratio, expanded_eq in scored:
			if len(sugg) >= REVIEW_TOP:
				break
			for fid in sorted(i for i, v in by_id.items() if v == cand):
				if len(sugg) >= REVIEW_TOP:
					break
				if expanded_eq:
					why = "same name after abbreviation expansion"
				elif ratio >= SUGGEST_CUTOFF:
					why = "difflib ratio %.3f (at or above the %.1f cutoff)" % (ratio, SUGGEST_CUTOFF)
				else:
					why = "difflib ratio %.3f (below the %.1f cutoff)" % (ratio, SUGGEST_CUTOFF)
				if shared:
					why += "; shares " + ", ".join(shared)
				sugg.append({"frua_id": fid, "frua_name": cand, "ratio": round(ratio, 3), "reason": why})
		rows.append({"poR_name": n, "poR_records": seen[n], "loaded_in_map": n in loaded,
		             "suggestions": sugg, "reviewed": False})
	return rows


# ---------------------------------------------------------------------------
# Map and totals
# ---------------------------------------------------------------------------
def build_map(sites: list, catalogue: dict, names: dict, ids_by_area: dict) -> tuple:
	"""Rows per (area, block, resolved archive, id) and per-area totals, for one framing's sites."""
	by_name, by_id = frua_index(names)
	rows: dict = {}
	site_records = []
	for s in sites:
		vid = s["values"][0]
		cnt = s["values"][1] if len(s["values"]) > 1 else None
		pic = s["values"][2] if len(s["values"]) > 2 else None
		arch, rule = resolve(vid, s["area"], ids_by_area)
		rec = catalogue.get(arch, {}).get(vid) if arch is not None else None
		pname = rec["name"] if rec else None
		fid, fstat, sugg = (None, "unresolved", []) if pname is None else frua_match(pname, by_name, by_id)
		site_records.append({"area": s["area"], "block_id": s["block_id"], "offset": s["offset"],
		                     "id": vid, "resolution": rule, "resolved_archive": arch, "name": pname,
		                     "frua_id": fid, "frua_status": fstat,
		                     "count": cnt if s["kinds"][1:2] == ["literal"] else None,
		                     "picture": pic if s["kinds"][2:3] == ["literal"] else None})
		key = (s["area"], s["block_id"], arch, vid)
		row = rows.setdefault(key, {"area": s["area"], "block_id": s["block_id"], "poR_archive": arch,
		                            "poR_id": vid, "resolution": rule, "poR_name": pname,
		                            "frua_id": fid, "frua_status": fstat, "frua_suggestions": sugg,
		                            "sites": 0, "count_sum": 0, "count_variable_sites": 0,
		                            "pictures": set()})
		row["sites"] += 1
		if s["kinds"][1:2] == ["literal"]:
			row["count_sum"] += cnt
		else:
			row["count_variable_sites"] += 1
		if s["kinds"][2:3] == ["literal"]:
			row["pictures"].add(pic)
	out_rows = []
	for key in sorted(rows, key=lambda k: (k[0], k[1], str(k[2]), -1 if k[3] is None else k[3])):
		r = rows[key]
		r["pictures"] = sorted(r["pictures"])
		out_rows.append(r)
	totals = []
	for area in AREAS:
		a_sites = [r for r in site_records if r["area"] == area]
		a_rows = [r for r in out_rows if r["area"] == area]
		distinct = {(r["poR_archive"], r["poR_id"]) for r in a_rows if r["poR_archive"] is not None}
		mapped = {(r["poR_archive"], r["poR_id"]) for r in a_rows if r["frua_status"] == "mapped"}
		unmapped = {(r["poR_archive"], r["poR_id"]) for r in a_rows if r["frua_status"] == "unmapped"}
		ambiguous = {(r["poR_archive"], r["poR_id"]) for r in a_rows if r["frua_status"] == "ambiguous"}
		res = {}
		for r in a_sites:
			res[r["resolution"]] = res.get(r["resolution"], 0) + 1
		totals.append({"area": area, "load_sites": len(a_sites),
		               "resolution": dict(sorted(res.items())),
		               "distinct_resolved_ids": len(distinct),
		               "mapped_ids": len(mapped), "unmapped_ids": len(unmapped),
		               "ambiguous_ids": len(ambiguous),
		               "count_sum_literal": sum(r["count"] or 0 for r in a_sites),
		               "count_variable_sites": sum(1 for r in a_sites if r["count"] is None)})
	return out_rows, totals, site_records


def fight_groups(walked_by_key: dict, fight: dict, catalogue: dict) -> dict:
	"""Candidate groups for one observed fight: SETUP with its picture, then the LOADs before COMBAT."""
	w = walked_by_key.get((fight["area"], fight["block_id"]))
	if w is None:
		return {"status": "block-not-walked", "candidates": []}
	seq = w["monster_instructions"]
	ids = catalogue_ids(catalogue)
	cands = []
	for si, ins in enumerate(seq):
		if ins["op"] != SETUP_OP:
			continue
		if not ins["operands"] or ins["operands"][0]["value"] != fight["picture_block"]:
			continue
		ci = next((j for j in range(si + 1, len(seq)) if seq[j]["op"] == COMBAT_OP), None)
		if ci is None:
			cands.append({"setup_offset": ins["offset"], "combat_offset": None, "status": "no COMBAT after SETUP"})
			continue
		clears = [j for j in range(si + 1, ci) if seq[j]["op"] == CLEAR_OP]
		start = clears[-1] + 1 if clears else si + 1
		loads = [seq[j] for j in range(start, ci) if seq[j]["op"] == LOAD_OP]
		members = []
		total = 0
		names = []
		for ld in loads:
			vals = [o["value"] for o in ld["operands"]]
			vid = vals[0] if vals else None
			cnt = vals[1] if len(vals) > 1 else None
			pic = vals[2] if len(vals) > 2 else None
			arch, _rule = resolve(vid, fight["area"], ids)
			nm = catalogue.get(arch, {}).get(vid, {}).get("name") if arch is not None else None
			members.append({"offset": ld["offset"], "id": vid, "name": nm, "count": cnt, "picture": pic})
			if cnt is not None:
				total += cnt
			if nm:
				names.append(nm)
		tokens = set(t for n in names for t in n.split())
		cands.append({"setup_offset": ins["offset"], "combat_offset": seq[ci]["offset"],
		              "status": "candidate", "loads": members, "total_count": total,
		              "names": sorted(set(names)),
		              "name_match": fight["observed_name"] in tokens,
		              "meets_lower_bound": total >= fight["observed_lower_bound"]})
	return {"status": "walked", "candidates": cands}


def catalogue_ids(catalogue: dict) -> dict:
	return {a: set(recs) for a, recs in catalogue.items()}


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def load_ecl(folder: Path) -> tuple:
	"""[(area, archive, toc_index, block_id, raw_size, raw)] for ECL1..8, and the file hashes."""
	blocks = []
	files = []
	for n in AREAS:
		name = "ECL%d.DAX" % n
		path = folder / name
		if not path.is_file():
			raise Refuse("install is missing %s" % name)
		data = path.read_bytes()
		try:
			entries, base = por_ecl.parse_dax(data)
			for e in entries:
				start = base + e.data_offset
				raw = por_ecl.rle_decode(data[start:start + e.comp_size], e.raw_size)
				blocks.append({"area": n, "archive": name, "toc_index": e.index, "block_id": e.block_id,
				               "raw_size": e.raw_size, "raw": raw,
				               "decoded_sha256": hashlib.sha256(raw).hexdigest()})
		except por_ecl.EclError as exc:
			raise Refuse("%s does not parse: %s" % (name, exc))
		files.append({"file": name, "sha256": hashlib.sha256(data).hexdigest(), "blocks": len(entries)})
	return blocks, files


def load_catalogue(folder: Path) -> tuple:
	"""{area: {block_id: {name, record fields...}}} from MON1CHA..MON8CHA, and the file hashes."""
	layout = md.candidate_layout()
	cat: dict = {}
	files = []
	for n in AREAS:
		fname = "MON%dCHA.DAX" % n
		sha, blocks = md.load_dax(folder / fname, MON_RECORD_SIZE)
		recs: dict = {}
		for idx, (toc, bid, raw) in enumerate(blocks):
			if bid in recs:
				raise Refuse("%s has block id %d twice" % (fname, bid))
			rec = md.decode_record(layout, raw, fname, toc, bid, idx)
			recs[bid] = {"name": rec["fields"].get("name"), "toc_index": toc,
			             "raw_sha256": rec["raw_sha256"], "failed_checks": len(rec["failed_checks"])}
		cat[n] = recs
		files.append({"file": fname, "sha256": sha, "records": len(blocks)})
	return cat, files


def load_frua_names(frua: Path) -> tuple:
	bank = frua.joinpath(*FRUA_BANK)
	if not bank.is_file():
		raise Refuse("FRUA install has no %s" % "/".join(FRUA_BANK))
	try:
		mons = fc.load_root_monsters(str(bank))
	except (ValueError, OSError) as exc:
		raise Refuse("FRUA bank not readable: %s" % exc)
	names = {mid: m["name"] for mid, m in mons.items()}
	meta = {"file": "/".join(FRUA_BANK), "sha256": hashlib.sha256(bank.read_bytes()).hexdigest(),
	        "monsters": len(names),
	        "unnamed": sum(1 for n in names.values() if not n),
	        "name_field": "C-string at +96 of the PackBits-expanded 450-byte record"}
	return names, meta


# ---------------------------------------------------------------------------
# Analysis (pure: takes the loaded data, returns the result dict)
# ---------------------------------------------------------------------------
def analyse(ecl_blocks: list, catalogue: dict, names: dict) -> dict:
	ids_by_area = catalogue_ids(catalogue)
	framings = {}
	for framing in FRAMINGS:
		walked = walk_blocks(ecl_blocks, framing)
		sites = []
		for w in walked:
			sites.extend(load_sites([w], framing))
		reading = operand_reading(sites, ids_by_area)
		rows, totals, site_records = build_map(sites, catalogue, names, ids_by_area)
		walked_by_key = {(w["block"]["area"], w["block"]["block_id"]): w for w in walked}
		fights = []
		for f in FIGHTS:
			g = fight_groups(walked_by_key, f, catalogue)
			fights.append({"id": f["id"], "value": f["value"], "cell": f["cell"],
			               "picture_block": f["picture_block"],
			               "observed_lower_bound": f["observed_lower_bound"],
			               "observed_name": f["observed_name"],
			               "area": f["area"], "block_id": f["block_id"], **g})
		blocks_out = []
		for w in walked:
			b = w["block"]
			blocks_out.append({"area": b["area"], "archive": b["archive"], "toc_index": b["toc_index"],
			                   "block_id": b["block_id"], "raw_size": b["raw_size"],
			                   "decoded_sha256": b["decoded_sha256"], "walk": w["walk"],
			                   "monster_instructions": len(w["monster_instructions"]),
			                   "load_sites": sum(1 for i in w["monster_instructions"] if i["op"] == LOAD_OP)})
		framings[framing] = {"blocks": blocks_out, "operand_reading": reading,
		                     "load_sites": site_records, "map": rows, "area_totals": totals,
		                     "observed_fights": fights}
	cat_rows = []
	by_name, _by_id = frua_index(names)
	for area in AREAS:
		recs = catalogue[area]
		mapped = unmapped = ambiguous = 0
		unmapped_names = []
		for bid in sorted(recs):
			nm = recs[bid]["name"]
			_fid, st, _s = frua_match(nm, by_name, _by_id) if nm else (None, "unmapped", [])
			if st == "mapped":
				mapped += 1
			elif st == "ambiguous":
				ambiguous += 1
			else:
				unmapped += 1
				unmapped_names.append({"poR_id": bid, "name": nm})
		cat_rows.append({"area": area, "records": len(recs), "mapped": mapped,
		                 "ambiguous": ambiguous, "unmapped": unmapped,
		                 "unmapped_names": unmapped_names})
	return {"framings": framings, "catalogue": cat_rows}


def loss_report() -> list:
	return [
		{"item": "stats (THAC0, AC, HP, hit dice, abilities, saves, damage dice, bonus)",
		 "status": "not compared", "why": "the FRUA stock MONST.GLB stats are not read here; the PoR fields are candidates"},
		{"item": "attacks and special abilities", "status": "not compared", "why": "not decoded"},
		{"item": "pictures", "status": "not compared",
		 "why": "operand 2 is a hypothesis reading only; the FRUA picture is not read"},
		{"item": "group sizes", "status": "from the bytes only",
		 "why": "counts are the literal count operands at each LOAD_MONSTER; variable counts are not summed"},
		{"item": "sites beyond a walk stop", "status": "not seen",
		 "why": "a walk stops at the first unknown or ambiguous framing; coverage is in the walk table"},
		{"item": "variable operands", "status": "not resolved",
		 "why": "only literal operands (codes 0x00 and 0x02) are joined"},
		{"item": "name mapping", "status": "exact normalised name only",
		 "why": "suggestions are listed, never applied"},
	]


def build_result(ecl_blocks: list, ecl_files: list, catalogue: dict, mon_files: list,
                 names: dict, frua_meta: dict, install_subfolder: str) -> dict:
	an = analyse(ecl_blocks, catalogue, names)
	loaded = {r["poR_name"] for f in FRAMINGS for r in an["framings"][f]["map"] if r["poR_name"]}
	loaded = {norm_name(n) for n in loaded}
	return {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "playable": False,
		"tool": TOOL,
		"inputs": {"por_install_subfolder": install_subfolder, "ecl_files": ecl_files,
		           "mon_files": mon_files, "frua": frua_meta},
		"method": {
			"record_layout": "tools/por_monster_decode.py candidate layout (285 bytes; name field)",
			"frua_name_field": "tools/por_frua_event_census.py monster_name: C-string at +96 of the PackBits-expanded 450-byte record",
			"walk": "tools/por_ecl.py walk_block, both framings, separately",
			"join": ("LITERAL operand values (codes 0x00, 0x02) against the TOC block ids of the MON "
			         "archives. Same-numbered archive first; else the one other archive that holds "
			         "the id; else ambiguous or unresolved. Global resolution reported too."),
			"controls": "shifted (+%d mod 256) and uniform random 0..%d from seed 0x%X" % (SHIFT, CONTROL_RANGE - 1, CONTROL_SEED),
			"name_join": "exact normalised name against the FRUA MONST.GLB names; suggestions never applied",
		},
		"operand_reading": {f: an["framings"][f]["operand_reading"] for f in FRAMINGS},
		"framings": an["framings"],
		"catalogue": an["catalogue"],
		"unmapped_review": {
			"reviewed": False,
			"note": ("Closest FRUA stock names for each unmapped PoR name, for a person to review. "
			         "A stock name is listed when its abbreviation-expanded name is equal, or its "
			         "difflib ratio is at least %.1f, or it shares a word; a row with no suggestion "
			         "has none of those. Nothing here is applied, and no row says a suggestion is right"
			         % SUGGEST_CUTOFF),
			"rows": unmapped_review(catalogue, names, loaded),
		},
		"loss_report": loss_report(),
		"not_claimed": NOT_CLAIMED,
	}


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------
def _cell(v: object) -> str:
	return str(v).replace("|", "\\|")


def render_md(res: dict) -> str:
	L = ["# Pool of Radiance monsters per area (map, hypothesis)", "",
	     "Status: **%s**, `playable: false`. Generated by `%s`. Read only; nothing is written under the install."
	     % (res["status"], res["tool"]), ""]
	L += ["## Inputs", ""]
	for f in res["inputs"]["ecl_files"]:
		L.append("- %s: %d blocks, sha256 `%s`" % (f["file"], f["blocks"], f["sha256"]))
	for f in res["inputs"]["mon_files"]:
		L.append("- %s: %d records, sha256 `%s`" % (f["file"], f["records"], f["sha256"]))
	fr = res["inputs"]["frua"]
	L.append("- %s: %d monsters (%d unnamed), name field %s, sha256 `%s`"
	         % (fr["file"], fr["monsters"], fr["unnamed"], fr["name_field"], fr["sha256"]))
	L.append("")
	L += ["## Operand reading (LOAD_MONSTER, literal values joined to MON block ids)", ""]
	for f in FRAMINGS:
		r = res["operand_reading"][f]
		L += ["### framing `%s`: verdict **%s**" % (f, r["verdict"]), "", r["rule"], "",
		      "| operand | literal | same-area | shifted control | random control | global (any archive) | resolution |",
		      "|---|---:|---:|---:|---:|---:|---|"]
		for pos in ("pos0", "pos1", "pos2"):
			p = r["positions"][pos]
			o = p["observed"]
			L.append("| %s | %d | %s | %s | %s | %s | %s |" % (
			    pos, p["literal"], _rate(o), _rate(p["shift_control"]), _rate(p["random_control"]),
			    _grate(o), _cell(", ".join("%s %d" % (k, v) for k, v in p["resolution"].items()))))
		d = r["differing_sites"]
		L += ["", "Differing sites (operand 0 != operand 2): %d; same-area rate pos0 %s, pos2 %s."
		      % (d["count"], _rate(d["pos0"]), _rate(d["pos2"])), ""]
	L += ["## Observed fights (ECL2 block 20)", ""]
	for f in res["framings"]["spec-menus"]["observed_fights"]:
		L.append("Fight `%s`: value %d at cell %s, picture block %d, observed lower bound %d, name %s."
		         % (f["id"], f["value"], f["cell"], f["picture_block"], f["observed_lower_bound"], f["observed_name"]))
	L.append("")
	for f in FRAMINGS:
		L += ["### framing `%s`" % f, "",
		      "| fight | SETUP offset | COMBAT offset | loads (offset: id name count pic) | total count | name match | meets lower bound |",
		      "|---|---:|---:|---|---:|---|---|"]
		for fight in res["framings"][f]["observed_fights"]:
			if not fight["candidates"]:
				why = ("no SETUP_MONSTER with picture %d reached by this walk" % fight["picture_block"]
				       if fight["status"] == "walked" else "block not walked")
				L.append("| %s | - | - | %s | - | - | - |" % (fight["id"], why))
			for c in fight["candidates"]:
				if c.get("status") != "candidate":
					L.append("| %s | %s | - | %s | - | - | - |" % (fight["id"], c["setup_offset"], c["status"]))
					continue
				ld = "; ".join("%d: %s %s %s" % (m["offset"], m["id"], m["name"], m["count"]) for m in c["loads"])
				L.append("| %s | %d | %s | %s | %d | %s | %s |" % (
				    fight["id"], c["setup_offset"], c["combat_offset"], _cell(ld), c["total_count"],
				    "yes" if c["name_match"] else "no", "yes" if c["meets_lower_bound"] else "no"))
		L.append("")
	L += ["## Per-area totals", ""]
	for f in FRAMINGS:
		L += ["### framing `%s`" % f, "",
		      "| area | load sites | resolution | distinct resolved ids | mapped | unmapped | ambiguous | count sum (literal) | variable-count sites |",
		      "|---:|---:|---|---:|---:|---:|---:|---:|---:|"]
		for t in res["framings"][f]["area_totals"]:
			L.append("| %d | %d | %s | %d | %d | %d | %d | %d | %d |" % (
			    t["area"], t["load_sites"], _cell(", ".join("%s %d" % kv for kv in t["resolution"].items()) or "-"),
			    t["distinct_resolved_ids"], t["mapped_ids"], t["unmapped_ids"], t["ambiguous_ids"],
			    t["count_sum_literal"], t["count_variable_sites"]))
		L.append("")
	L += ["## Per-block map", "",
	      "Rows: PoR id as read from operand 0 (hypothesis), PoR name, FRUA id or unmapped, sites, count sum, pictures seen.", ""]
	for f in FRAMINGS:
		L += ["### framing `%s`" % f, "",
		      "| area | block | PoR id | archive | resolution | PoR name | FRUA id | status | sites | count sum | variable-count sites | pictures |",
		      "|---:|---:|---:|---|---|---|---:|---|---:|---:|---:|---|"]
		for r in res["framings"][f]["map"]:
			L.append("| %d | %d | %s | %s | %s | %s | %s | %s | %d | %d | %d | %s |" % (
			    r["area"], r["block_id"], r["poR_id"], r["poR_archive"] or "-", r["resolution"],
			    _cell(r["poR_name"] or "-"), r["frua_id"] if r["frua_id"] is not None else "-",
			    r["frua_status"], r["sites"], r["count_sum"], r["count_variable_sites"],
			    ",".join(str(p) for p in r["pictures"]) or "-"))
		L.append("")
	L += ["## Block walks", "",
	      "| framing | area | block | stop | stop offset | coverage | monster instructions | LOAD sites |",
	      "|---|---:|---:|---|---:|---:|---:|---:|"]
	for f in FRAMINGS:
		for b in res["framings"][f]["blocks"]:
			L.append("| %s | %d | %d | %s | %d | %.4f | %d | %d |" % (
			    f, b["area"], b["block_id"], b["walk"]["stop"], b["walk"]["stop_offset"],
			    b["walk"]["coverage"], b["monster_instructions"], b["load_sites"]))
	L.append("")
	L += ["## Catalogue (MON records, exact name join)", "",
	      "| area | records | mapped | ambiguous | unmapped |", "|---:|---:|---:|---:|---:|"]
	for c in res["catalogue"]:
		L.append("| %d | %d | %d | %d | %d |" % (c["area"], c["records"], c["mapped"], c["ambiguous"], c["unmapped"]))
	L.append("")
	ur = res["unmapped_review"]
	L += ["## Unmapped PoR names: closest FRUA stock names (reviewed: %s)" % str(ur["reviewed"]).lower(), "",
	      ur["note"] + ".", "",
	      "| PoR name | records (area:id) | loaded in a map row | suggestion 1 | suggestion 2 | suggestion 3 | reviewed |",
	      "|---|---|---|---|---|---|---|"]
	for row in ur["rows"]:
		recs = ", ".join("%d:%d" % (r["area"], r["poR_id"]) for r in row["poR_records"])
		cells = ["%s (id %d; %s)" % (_cell(s["frua_name"]), s["frua_id"], _cell(s["reason"]))
		         for s in row["suggestions"]]
		cells += ["-"] * (REVIEW_TOP - len(cells))
		L.append("| %s | %s | %s | %s | %s | %s | %s |" % (
		    _cell(row["poR_name"]), recs, "yes" if row["loaded_in_map"] else "no",
		    cells[0], cells[1], cells[2], "no" if not row["reviewed"] else "yes"))
	L.append("")
	L += ["## Loss report", ""]
	for x in res["loss_report"]:
		L.append("- %s: %s. %s" % (x["item"], x["status"], x["why"]))
	L += ["", "## Not claimed", ""]
	for x in res["not_claimed"]:
		L.append("- %s" % x)
	L.append("")
	return "\n".join(L)


def _rate(d: dict) -> str:
	if d is None or d.get("same_area_rate") is None:
		return "n/a"
	return "%d/%d (%.3f)" % (d["same_area"], d["total"], d["same_area_rate"])


def _grate(d: dict) -> str:
	if d is None or d.get("global_any_rate") is None:
		return "n/a"
	return "%.3f" % d["global_any_rate"]


# ---------------------------------------------------------------------------
# Output and CLI
# ---------------------------------------------------------------------------
def check_out(install_dir: Path, frua_dir: Path, out: str) -> Path:
	dst = md.validate_out(install_dir, out)
	fr = frua_dir.resolve()
	if dst == fr or dst.is_relative_to(fr) or fr.is_relative_to(dst):
		raise Refuse("output folder must not be inside, or contain, the FRUA install folder")
	if dst.exists() and not dst.is_dir():
		raise Refuse("output path is an existing file")
	if dst.is_dir() and any(dst.iterdir()):
		raise Refuse("output folder must be new or empty")
	return dst


def write_outputs(res: dict, out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / OUT_JSON).write_text(json.dumps(res, indent=2, sort_keys=True) + "\n",
	                            encoding="utf-8", newline="\n")
	(out / OUT_MD).write_text(render_md(res), encoding="utf-8", newline="\n")


def run(install: str, frua: str, out: str) -> Path:
	folder, rel = md.resolve_install(install)
	frua_dir = Path(frua)
	if not frua_dir.is_dir():
		raise Refuse("FRUA install folder not found")
	out_dir = check_out(folder, frua_dir, out)
	ecl_blocks, ecl_files = load_ecl(folder)
	catalogue, mon_files = load_catalogue(folder)
	names, frua_meta = load_frua_names(frua_dir)
	res = build_result(ecl_blocks, ecl_files, catalogue, mon_files, names, frua_meta, rel)
	write_outputs(res, out_dir)
	return out_dir


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description="PoR monsters per area: ECL LOAD_MONSTER map (read only).")
	ap.add_argument("--install", required=True, help="Pool of Radiance install folder (or POOLRAD subfolder)")
	ap.add_argument("--frua", required=True, help="Unlimited Adventures install folder (DISK2/MONST.GLB)")
	ap.add_argument("--out", required=True, help="new or empty output folder inside a folder named data")
	args = ap.parse_args(argv)
	try:
		out_dir = run(args.install, args.frua, args.out)
	except md.Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("wrote %s and %s" % (out_dir / OUT_JSON, out_dir / OUT_MD))
	return 0


if __name__ == "__main__":
	sys.exit(main())
