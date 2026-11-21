#!/usr/bin/env python3
"""Pool of Radiance item record layout: a HYPOTHESIS CHECK, not a decoder.

Status: HYPOTHESIS-CHECK. Every field here is a CANDIDATE taken from a named
document or source file in the GoldBox reference tree. Nothing is verified.
Every output says ``"playable": false``.

What it does (read only; the install is never written)
	* Reads ``ITEM1.DAX`` .. ``ITEM8.DAX`` and ``MON1ITM.DAX`` .. ``MON8ITM.DAX``
	  from ``--install DIR`` (or its ``POOLRAD`` subfolder) and decodes each block
	  with ``tools/por_ecl.py`` (``parse_dax`` and ``rle_decode``).
	* Reads the flat ``ITEMS`` file and any ``CHRDATA*.ITM`` files whole (they are
	  not DAX containers).
	* Reports each block's decoded length, the gcd per file, per family and across
	  all families, and which candidate record sizes divide every block. Candidate
	  sizes come from the GoldBox documentation (each with its source). The gcds
	  are data-derived sizes and are reported as such.
	* For each candidate size that divides a family and has documented field
	  offsets, and for an optional ``--layout FILE.json``, evaluates the fields.
	  Name text is printable (Pascal or NUL-terminated). Numeric fields are
	  checked against sane ranges. The ranges are this tool's own bounds, not
	  documented values, and the output says so. Fields with no range are listed,
	  not scored.
	* Negative control: the same checks run on a shuffled copy of the same bytes
	  (fixed seed, shared with the monster tool). A layout that "fits" random data
	  shows a control fraction close to its real fraction.
	* Writes ``OUTDIR/item-layout-check.json`` and ``OUTDIR/item-layout-check.md``.
	  OUTDIR must have an ancestor folder named ``data`` (git-ignored in this repo).

Evidence basis for the candidate sizes and fields is listed in CANDIDATE_SIZES
and BUILTIN_LAYOUTS below, with file and line. The field-level text checks reuse
``tools/por_monster_layout_check.py`` (``text_of``, ``numeric_value``,
``shuffled_records``), so the two checks share one method.

Custom layouts (``--layout``) use ``{"record_size": N, "prefix": P, "fields": [...]}``.
``prefix`` (default 0) is the number of bytes before the first record. Each field is
``{"name", "offset", "size", "type", "role"}`` with ``type`` one of ``ascii``,
``pascal``, ``u8``, ``i8`` or ``u16le``. ``role`` is one of ``name``, ``base_type``,
``count``, ``plus``, ``flag`` or ``none`` (inferred from the name when absent).

Refusals (exit 2, named error): a missing install file, an output folder with no
``data`` ancestor, an output folder inside the install folder, a malformed layout
file, or a DAX that does not parse.

Usage
	python tools/por_item_layout_check.py --install "G:/Games/Pool of Radiance" \
	    --out data/work/por-items [--layout FILE.json]

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from functools import reduce
from pathlib import Path
from typing import Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import por_ecl  # noqa: E402  (parse_dax, rle_decode, EclError)
import por_monster_layout_check as pmc  # noqa: E402  (text_of, numeric_value, shuffled_records)

SCHEMA = "openua.por-item-layout-check"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS-CHECK"
SAMPLE_NAME_LIMIT = 8
SEPARATION_MIN = 0.5
CONSISTENT_MIN_FRACTION = 0.9

ITEM_FILES = ["ITEM%d.DAX" % n for n in range(1, 9)]
MONITM_FILES = ["MON%dITM.DAX" % n for n in range(1, 9)]
FLAT_FILE = "ITEMS"
CHRDATA_GLOB = "CHRDATA*.ITM"
REQUIRED = ITEM_FILES + MONITM_FILES + [FLAT_FILE]

# Family id -> (kind, description). Order is the report order.
FAMILIES = [
	("ITEM", "dax", "ITEM1.DAX..ITEM8.DAX (item catalogue blocks)"),
	("MONITM", "dax", "MON1ITM.DAX..MON8ITM.DAX (monster carried-item blocks)"),
	("ITEMS", "flat", "ITEMS (flat file, not DAX)"),
	("CHRDATA-ITM", "flat", "CHRDATA*.ITM (character item files, not DAX)"),
]

GB = "GoldBox:"  # prefix for paths in the GoldBox reference tree (not absolute)
STAGED = (GB + "build/cok-recomp/staging/dos-audit-production-integration-luna-20261015-a/"
          "packages/engine/src/loaders/")
ITEM_TS = STAGED + "item.ts"
MON_SIDE_TS = STAGED + "monsterSideTables.ts"
COK_ITEM_DOC = GB + "docs/engine/research/cok-item-format.md"
POOL_QUEST_DOC = GB + "docs/engine/research/pool-quest-item-gate-selection.md"

# Candidate record sizes, each with its documentation source. ``prefix`` is the
# number of bytes before the first record (the CoK ITEMS file has a two-byte prefix).
CANDIDATE_SIZES = [
	{"id": "size-63", "size": 63, "prefix": 0,
	 "label": "CoK item record (ITEMn.DAX); also the 63-byte MONnITM carried-item record and "
	          "the DoK CHRDATA .JNK inventory record",
	 "source": ITEM_TS + ":29 (ITEM_RECORD_SIZE); " + MON_SIDE_TS + ":98 (MON_ITEM_SIZE); "
	           + COK_ITEM_DOC + ":17 (63-byte item records); "
	           + GB + "docs/engine/research/dok-chrdata-save-format.md:228-236 (.JNK, 63-multiple)"},
	{"id": "size-17", "size": 17, "prefix": 0,
	 "label": "DoK item catalogue record (ITEM0.DAX, 17 bytes)",
	 "source": ITEM_TS + ":138 (DOK_ITEM_RECORD_SIZE); "
	           + GB + "docs/engine/research/pools-ecl-dispatch-map.md:195 (17-byte item table, Pool ECL)"},
	{"id": "size-17-compact", "size": 17, "prefix": 0,
	 "label": "Treasures compact monster item record",
	 "source": MON_SIDE_TS + ":100 (MON_COMPACT_ITEM_SIZE)"},
	{"id": "size-18", "size": 18, "prefix": 0,
	 "label": "FRUA item.dat record (different game family)",
	 "source": COK_ITEM_DOC + ":22 (FRUA item.dat, 18-byte records)"},
	{"id": "size-16", "size": 16, "prefix": 0,
	 "label": "Curse of the Azure Bonds ItemData 16-byte record (different game family)",
	 "source": GB + "docs/engine/research/decompilation-sources.md:46 (Classes/ItemData.cs)"},
	{"id": "size-16-prefix-2", "size": 16, "prefix": 2,
	 "label": "CoK ITEMS base-definition table: two-byte prefix then 128 x 16-byte definitions",
	 "source": COK_ITEM_DOC + ":3-9 (original-code correction, ITEMS file after a two-byte prefix)"},
]

# Built-in field candidates. Only documented offsets with a type are listed.
# role: name | base_type | count | plus | flag | none.
BUILTIN_LAYOUTS = [
	{"id": "cok-item-63", "size": 63, "prefix": 0,
	 "short": "item.ts ITEM_RECORD fields",
	 "source": ITEM_TS + ":20-27 (NAME_OFFSET, BASE_TYPE_OFFSET 42, ITEM_TYPE_OFFSET 0x2e, "
	           "COUNT_OFFSET 57); " + COK_ITEM_DOC + ":17-25 (length byte, name, base type @42, "
	           "quantity @57)",
	 "fields": [
		{"name": "name_len", "offset": 0, "size": 1, "type": "u8", "role": "none", "inverted": False},
		# 41 bytes: the NUL-padded name ends before the stat block at 42 (base type id).
		{"name": "name", "offset": 1, "size": 41, "type": "ascii", "role": "name", "inverted": False},
		{"name": "base_type_id", "offset": 42, "size": 1, "type": "u8", "role": "base_type", "inverted": False},
		{"name": "item_type", "offset": 46, "size": 1, "type": "u8", "role": "none", "inverted": False},
		{"name": "count", "offset": 57, "size": 1, "type": "u8", "role": "count", "inverted": False},
	 ]},
	{"id": "legacy63-item-field", "size": 63, "prefix": 0,
	 "short": "monsterSideTables ITEM_FIELD",
	 "source": MON_SIDE_TS + ":103-116 (ITEM_FIELD: type 0x2e, plus 0x32, readied 0x34, "
	           "cursed 0x36, weight 0x37, count 0x39, value 0x3a)",
	 "fields": [
		{"name": "item_type", "offset": 46, "size": 1, "type": "u8", "role": "none", "inverted": False},
		{"name": "plus", "offset": 50, "size": 1, "type": "i8", "role": "plus", "inverted": False},
		{"name": "readied", "offset": 52, "size": 1, "type": "u8", "role": "flag", "inverted": False},
		{"name": "cursed", "offset": 54, "size": 1, "type": "u8", "role": "flag", "inverted": False},
		{"name": "weight", "offset": 55, "size": 2, "type": "u16le", "role": "none", "inverted": False},
		{"name": "count", "offset": 57, "size": 1, "type": "u8", "role": "count", "inverted": False},
		{"name": "value", "offset": 58, "size": 2, "type": "u16le", "role": "none", "inverted": False},
	 ]},
]

# Documented Pool FIND_ITEM identities (type byte at record offset 0x2E). Counts only.
ANCHORS = [
	{"type": 74, "name_contains": "Leather Holy Symbol",
	 "source": POOL_QUEST_DOC + ":46-48 (type 74 = ITEM1#22)"},
	{"type": 75, "name_contains": "Brass Key",
	 "source": POOL_QUEST_DOC + ":46-48 (type 75 = ITEM4#38)"},
	{"type": 82, "name_contains": "Efreeti Bottle",
	 "source": POOL_QUEST_DOC + ":46-48 (type 82 = ITEM8#50)"},
	{"type": 91, "name_contains": "Pass",
	 "source": POOL_QUEST_DOC + ":46-48 (type 91 = ITEM6#57)"},
]

FIELD_TYPES = {"ascii": None, "pascal": None, "u8": 1, "i8": 1, "u16le": 2}
ROLES = ("name", "base_type", "count", "plus", "flag", "none")
# Tool-local sanity bounds. The documents give offsets, not these ranges.
ROLE_RANGES = {
	"base_type": (0, 63),   # docs: stock gear 5..15, specials 0
	"count": (0, 99),       # docs: "20 Arrow" = 20
	"plus": (-5, 5),        # magic bonus, +N / -N
	"flag": (0, 1),         # readied / cursed
}
ROLE_NOTE = ("numeric ranges are this tool's own sanity bounds (base_type 0..63, count 0..99, "
             "plus -5..5, flag 0..1); the documents give the offsets, not these ranges")


class Refusal(Exception):
	"""A named refusal: missing input, unsafe output, or a malformed layout."""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def resolve_install(install: str) -> tuple[Path, str]:
	"""Return (folder holding the ITEM, MONITM and ITEMS files, its name relative to the install)."""
	root = Path(install)
	if not root.is_dir():
		raise Refusal("install folder not found")
	pool = root / "POOLRAD"
	for rel, folder in (("POOLRAD", pool), (".", root)):
		if all((folder / name).is_file() for name in REQUIRED):
			return folder, rel
	missing = [name for name in REQUIRED
	           if not (root / name).is_file() and not (pool / name).is_file()]
	raise Refusal("install is missing %s (looked in the folder and its POOLRAD subfolder)"
	              % ", ".join(missing))


def load_blocks(path: Path, kind: str) -> tuple[str, list[bytes]]:
	"""Return (sha256 of the file, decoded blocks). Read only.

	A ``dax`` file yields one entry per block (decoded with por_ecl). A ``flat`` file
	yields the whole file as one block.
	"""
	data = path.read_bytes()
	sha = hashlib.sha256(data).hexdigest()
	if kind == "flat":
		return sha, [data]
	try:
		entries, base = por_ecl.parse_dax(data)
		blocks = []
		for e in entries:
			start = base + e.data_offset
			blocks.append(por_ecl.rle_decode(data[start:start + e.comp_size], e.raw_size))
	except por_ecl.EclError as exc:
		raise Refusal("%s does not parse: %s" % (path.name, exc))
	if not blocks:
		raise Refusal("%s has no blocks" % path.name)
	return sha, blocks


def split_records(blocks: list[bytes], size: int, prefix: int = 0) -> list[bytes]:
	"""Split each block (after its prefix) into records; blocks the size does not divide are skipped."""
	recs: list[bytes] = []
	for blk in blocks:
		body = blk[prefix:]
		if body and len(body) % size == 0:
			recs.extend(body[i:i + size] for i in range(0, len(body), size))
	return recs


def divides_block(n: int, size: int, prefix: int) -> bool:
	body = n - prefix
	return body > 0 and body % size == 0


def load_layout(path: str) -> dict:
	p = Path(path)
	try:
		raw = json.loads(p.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("layout file unreadable or not JSON: %s" % exc)
	if not isinstance(raw, dict):
		raise Refusal("layout must be a JSON object")
	size = raw.get("record_size")
	if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
		raise Refusal("layout record_size must be a positive integer")
	prefix = raw.get("prefix", 0)
	if not isinstance(prefix, int) or isinstance(prefix, bool) or prefix < 0:
		raise Refusal("layout prefix must be a non-negative integer")
	fields_raw = raw.get("fields", [])
	if not isinstance(fields_raw, list):
		raise Refusal("layout fields must be a list")
	fields = [normalise_field(f, size) for f in fields_raw]
	return {"id": "custom-" + p.name, "size": size, "prefix": prefix,
	        "source": "--layout " + p.name, "short": "--layout " + p.name, "fields": fields}


def normalise_field(f: object, record_size: int) -> dict:
	if not isinstance(f, dict):
		raise Refusal("each layout field must be an object")
	name = f.get("name")
	ftype = f.get("type")
	offset = f.get("offset")
	if not isinstance(name, str) or not name:
		raise Refusal("layout field needs a non-empty name")
	if ftype not in FIELD_TYPES:
		raise Refusal("layout field %s: type must be one of %s" % (name, ", ".join(FIELD_TYPES)))
	if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
		raise Refusal("layout field %s: offset must be a non-negative integer" % name)
	fixed = FIELD_TYPES[ftype]
	size = f.get("size", fixed)
	if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
		raise Refusal("layout field %s: size must be a positive integer" % name)
	if fixed is not None and size != fixed:
		raise Refusal("layout field %s: type %s has size %d" % (name, ftype, fixed))
	if offset + size > record_size:
		raise Refusal("layout field %s runs past the record (offset %d + size %d > %d)"
		              % (name, offset, size, record_size))
	role = f.get("role")
	if role is None:
		role = infer_role(name, ftype)
	if role not in ROLES:
		raise Refusal("layout field %s: role must be one of %s" % (name, ", ".join(ROLES)))
	if f.get("inverted"):
		raise Refusal("layout field %s: inverted is not supported for item layouts" % name)
	if role == "name" and ftype not in ("ascii", "pascal"):
		raise Refusal("layout field %s: role name needs type ascii or pascal" % name)
	return {"name": name, "offset": offset, "size": size, "type": ftype,
	        "role": role, "inverted": False}


def infer_role(name: str, ftype: str) -> str:
	low = name.lower()
	if ftype in ("ascii", "pascal") and "name" in low:
		return "name"
	if "base" in low:
		return "base_type"
	if "count" in low or "qty" in low or "quantity" in low:
		return "count"
	if "plus" in low or "bonus" in low:
		return "plus"
	if "cursed" in low or "readied" in low or "ready" in low:
		return "flag"
	return "none"


def validate_out(install_dir: Path, out: str) -> Path:
	dst = Path(out).resolve()
	if not any(parent.name == "data" for parent in dst.parents):
		raise Refusal("output folder must have an ancestor folder named data (git-ignored)")
	inst = install_dir.resolve()
	if dst == inst or dst.is_relative_to(inst) or inst.is_relative_to(dst):
		raise Refusal("output folder must not be inside, or contain, the install folder")
	return dst


# ---------------------------------------------------------------------------
# Field plausibility (candidate checks only; text and numeric helpers from the monster tool)
# ---------------------------------------------------------------------------
def role_plausible(role: str, value: int) -> Optional[bool]:
	bounds = ROLE_RANGES.get(role)
	if bounds is None:
		return None  # not range-checked
	return bounds[0] <= value <= bounds[1]


def check_record(field: dict, rec: bytes) -> Optional[bool]:
	"""True/False for a checked field on one record; None when not checked."""
	raw = rec[field["offset"]:field["offset"] + field["size"]]
	if field["type"] in ("ascii", "pascal"):
		if field["role"] != "name":
			return None
		return pmc.text_of(field, raw) is not None
	return role_plausible(field["role"], pmc.numeric_value(field, raw))


def evaluate_fields(layout_fields: list[dict], records: list[bytes], control: list[bytes],
                    source: str) -> list[dict]:
	rows = []
	for f in layout_fields:
		scored = [c for c in (check_record(f, r) for r in records) if c is not None]
		ctrl_scored = [c for c in (check_record(f, r) for r in control) if c is not None]
		row = {
			"field": f["name"], "offset": f["offset"], "size": f["size"], "type": f["type"],
			"role": f["role"], "records": len(records), "plausible": None, "fraction": None,
			"control_fraction": None, "separation": None,
			"status": "candidate (from %s)" % source,
		}
		if scored:
			row["records"] = len(scored)
			row["plausible"] = sum(1 for c in scored if c)
			row["fraction"] = round(row["plausible"] / len(scored), 4)
			if ctrl_scored:
				row["control_fraction"] = round(sum(1 for c in ctrl_scored if c) / len(ctrl_scored), 4)
				row["separation"] = round(row["fraction"] - row["control_fraction"], 4)
		rows.append(row)
	return rows


def layout_verdict(rows: list[dict]) -> str:
	checked = [r for r in rows if r["fraction"] is not None]
	if not checked:
		return "no-checkable-fields (not evaluated)"
	weak = [r["field"] for r in checked
	        if not (r["fraction"] >= CONSISTENT_MIN_FRACTION and r["separation"] is not None
	                and r["separation"] >= SEPARATION_MIN)]
	if not weak:
		return "consistent-with-hypothesis (candidate only; not verified)"
	return ("not-consistent-with-hypothesis (candidate only); below threshold: %s"
	        % ", ".join(weak))


def sample_names(field: dict, records: list[bytes]) -> list[str]:
	out = []
	for r in records:
		t = pmc.text_of(field, r[field["offset"]:field["offset"] + field["size"]])
		if t is not None:
			out.append(t)
			if len(out) == SAMPLE_NAME_LIMIT:
				break
	return out


def anchor_counts(records: list[bytes], name_field: dict, type_offset: int) -> list[dict]:
	rows = []
	for a in ANCHORS:
		with_type = with_name = with_both = 0
		for r in records:
			is_type = r[type_offset] == a["type"]
			name = pmc.text_of(name_field, r[name_field["offset"]:name_field["offset"] + name_field["size"]])
			is_name = name is not None and a["name_contains"] in name
			with_type += is_type
			with_name += is_name
			with_both += is_type and is_name
		rows.append({"type": a["type"], "name_contains": a["name_contains"], "source": a["source"],
		             "records_with_type": with_type, "records_with_name": with_name,
		             "records_with_both": with_both})
	return rows


# ---------------------------------------------------------------------------
# Divisibility and the run
# ---------------------------------------------------------------------------
def gcd_of(values: list[int]) -> int:
	return reduce(math.gcd, values, 0)


def divisors(n: int) -> list[int]:
	return [d for d in range(1, n + 1) if n % d == 0] if n > 0 else []


def dividing_candidates(candidates: list[dict], lengths: list[int]) -> list[str]:
	if not lengths:
		return []
	return sorted({c["id"] for c in candidates
	               if all(divides_block(n, c["size"], c["prefix"]) for n in lengths)})


def family_files(folder: Path) -> dict[str, list[tuple[str, str]]]:
	"""Map family id -> [(file name, kind)] present in the folder, in a fixed order."""
	chr_files = sorted(p.name for p in folder.glob(CHRDATA_GLOB) if p.is_file())
	return {
		"ITEM": [(n, "dax") for n in ITEM_FILES],
		"MONITM": [(n, "dax") for n in MONITM_FILES],
		"ITEMS": [(FLAT_FILE, "flat")],
		"CHRDATA-ITM": [(n, "flat") for n in chr_files],
	}


def run(install: str, out: str, layout_path: Optional[str]) -> tuple[dict, Path]:
	folder, rel = resolve_install(install)
	out_dir = validate_out(folder, out)
	custom = load_layout(layout_path) if layout_path else None

	candidates = [dict(c) for c in CANDIDATE_SIZES]
	layouts = [dict(l) for l in BUILTIN_LAYOUTS]
	if custom:
		candidates.append({"id": custom["id"], "size": custom["size"], "prefix": custom["prefix"],
		                   "label": "custom layout " + custom["id"], "source": custom["source"]})
		layouts.append(custom)

	files_by_family = family_files(folder)
	family_reports = []
	blocks_by_family: dict[str, dict[str, list[bytes]]] = {}
	for fam, _kind, desc in FAMILIES:
		file_reports = []
		blocks_by_file: dict[str, list[bytes]] = {}
		all_lengths: list[int] = []
		for name, kind in files_by_family[fam]:
			sha, blocks = load_blocks(folder / name, kind)
			lengths = [len(b) for b in blocks]
			all_lengths.extend(lengths)
			blocks_by_file[name] = blocks
			entry = {
				"file": name, "sha256": sha, "kind": kind, "block_count": len(blocks),
				"block_lengths": lengths, "distinct_lengths": sorted(set(lengths)),
				"gcd": gcd_of(lengths), "divides_all_blocks": dividing_candidates(candidates, lengths),
			}
			if kind == "flat":
				entry["divisors_of_length"] = divisors(lengths[0])
			file_reports.append(entry)
		blocks_by_family[fam] = blocks_by_file
		family_reports.append({
			"id": fam, "description": desc, "files": file_reports,
			"block_count": len(all_lengths),
			"gcd": gcd_of(all_lengths),
			"per_file_gcds": sorted({fr["gcd"] for fr in file_reports}),
			"divides_all_blocks": dividing_candidates(candidates, all_lengths),
		})

	layout_results = []
	family_records: dict[tuple[str, str], list[bytes]] = {}
	for layout in layouts:
		size, prefix = layout["size"], layout["prefix"]
		entry = {
			"id": layout["id"], "record_size": size, "prefix": prefix,
			"source": layout["source"],
			"kind": "custom" if layout["id"].startswith("custom-") else "builtin",
			"families": {}, "families_not_divisible": [],
			"verdict": "not evaluated: record size divides no family",
		}
		consistent_any = False
		for fam_report in family_reports:
			fam = fam_report["id"]
			lengths = [len(b) for blk in blocks_by_family[fam].values() for b in blk]
			if not lengths:
				continue
			if not all(divides_block(n, size, prefix) for n in lengths):
				entry["families_not_divisible"].append(fam)
				continue
			pooled: list[bytes] = []
			for blk in blocks_by_family[fam].values():
				pooled.extend(split_records(blk, size, prefix))
			family_records[(layout["id"], fam)] = pooled
			control = pmc.shuffled_records(pooled, size)
			rows = evaluate_fields(layout["fields"], pooled, control, layout["short"])
			verdict = layout_verdict(rows) if rows else "not evaluated: no fields"
			if verdict.startswith("consistent"):
				consistent_any = True
			entry["families"][fam] = {"records_evaluated": len(pooled), "fields": rows,
			                          "verdict": verdict}
		if entry["families"]:
			entry["verdict"] = ("consistent-with-hypothesis in at least one family (candidate only)"
			                    if consistent_any else "not-consistent-with-hypothesis in every family evaluated")
		layout_results.append(entry)

	# Documented anchors and sample names use the built-in cok-item-63 offsets only.
	item_layout = next(l for l in BUILTIN_LAYOUTS if l["id"] == "cok-item-63")
	name_field = next(f for f in item_layout["fields"] if f["role"] == "name")
	type_offset = next(f["offset"] for f in item_layout["fields"] if f["name"] == "item_type")
	item_pooled = family_records.get(("cok-item-63", "ITEM"), [])
	anchors = anchor_counts(item_pooled, name_field, type_offset) if item_pooled else []
	samples: dict[str, list[str]] = {}
	for name, _kind in files_by_family["ITEM"]:
		recs = split_records(blocks_by_family["ITEM"][name], 63, 0)
		samples[name] = sample_names(name_field, recs)[:SAMPLE_NAME_LIMIT]

	result = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION,
		"status": STATUS, "playable": False,
		"install_subfolder": rel,
		"source_files": REQUIRED + [CHRDATA_GLOB],
		"families": family_reports,
		"candidate_sizes": candidates,
		"layouts": layout_results,
		"anchors": anchors,
		"negative_control": {
			"method": "every byte of the evaluated records shuffled (fixed seed, shared with the "
			          "monster tool), re-split at the same record size; same checks applied",
			"seed": pmc.SHUFFLE_SEED,
		},
		"range_note": ROLE_NOTE,
		"sample_names": {name: samples[name] for name in sorted(samples)},
		"verdict": verdict_text(family_reports, layout_results),
	}
	return result, out_dir


def verdict_text(families: list[dict], layouts: list[dict]) -> str:
	parts = []
	for fam in families:
		if not fam["files"]:
			parts.append("%s: no files" % fam["id"])
			continue
		div = ", ".join(fam["divides_all_blocks"]) or "none"
		parts.append("%s: gcd %d, candidate sizes dividing every block: %s"
		             % (fam["id"], fam["gcd"], div))
	fits = []
	for lay in layouts:
		for fam, res in lay["families"].items():
			if res["verdict"].startswith("consistent"):
				fits.append("%s on %s" % (lay["id"], fam))
	if fits:
		parts.append("candidate layouts consistent with the checks (candidate only, not verified): "
		             + "; ".join(fits))
	else:
		parts.append("no candidate layout fits")
	return "; ".join(parts)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def _fmt(v: Optional[float], signed: bool = False) -> str:
	if v is None:
		return "n/a"
	return ("%+.4f" % v) if signed else ("%.4f" % v)


def render_md(result: dict) -> str:
	lines = ["# Pool of Radiance item record layout check", "",
	         "Status: **HYPOTHESIS-CHECK**, `playable: false`. Every field is a CANDIDATE from a named "
	         "document or source file, never verified. Nothing here is a decoder.", "",
	         "## Divisibility by file", "",
	         "| family | file | blocks | distinct lengths | gcd | candidate sizes dividing every block |",
	         "|---|---|---:|---|---:|---|"]
	for fam in result["families"]:
		if not fam["files"]:
			lines.append("| %s | (none found) | 0 | | | |" % fam["id"])
		for fr in fam["files"]:
			dl = ", ".join(str(x) for x in fr["distinct_lengths"][:12])
			if len(fr["distinct_lengths"]) > 12:
				dl += ", ..."
			div = ", ".join(fr["divides_all_blocks"]) or "none"
			lines.append("| %s | %s | %d | %s | %d | %s |" % (
			    fam["id"], fr["file"], fr["block_count"], dl, fr["gcd"], div))
	lines += ["", "## Family totals", ""]
	for fam in result["families"]:
		if not fam["files"]:
			lines.append("- %s: no files." % fam["id"])
			continue
		lines.append("- %s: %d blocks, gcd %d, per-file gcds %s, dividing candidates: %s."
		             % (fam["id"], fam["block_count"], fam["gcd"],
		                ", ".join(str(x) for x in fam["per_file_gcds"]),
		                ", ".join(fam["divides_all_blocks"]) or "none"))
	flat = [fr for fam in result["families"] for fr in fam["files"] if fr["kind"] == "flat"]
	if flat:
		lines += ["", "Flat files (length and its divisors):", ""]
		for fr in flat:
			lines.append("- %s: %d bytes; divisors %s; candidates dividing: %s."
			             % (fr["file"], fr["block_lengths"][0],
			                ", ".join(str(x) for x in fr["divisors_of_length"]),
			                ", ".join(fr["divides_all_blocks"]) or "none"))
	lines += ["", "## Candidate record sizes (with sources)", ""]
	for c in result["candidate_sizes"]:
		lines.append("- %s: %d bytes, prefix %d: %s. Source: %s"
		             % (c["id"], c["size"], c["prefix"], c["label"], c["source"]))
	lines += ["", "## Field plausibility (candidate fields only)", "",
	          result["range_note"] + ". A field with no range check (role `none`) is listed but not "
	          "scored. Separation is fraction minus shuffled-control fraction.", ""]
	for lay in result["layouts"]:
		lines += ["### %s (record %d bytes, prefix %d)" % (lay["id"], lay["record_size"], lay["prefix"]),
		          "", "Source: %s" % lay["source"], ""]
		if lay["families_not_divisible"]:
			lines += ["Not divisible (not evaluated): %s." % ", ".join(lay["families_not_divisible"]), ""]
		for fam, res in lay["families"].items():
			lines += ["#### %s (%d records)" % (fam, res["records_evaluated"]), ""]
			if res["fields"]:
				lines += ["| field | offset | type | records | plausible | fraction | shuffled control | separation | status |",
				          "|---|---:|---|---:|---:|---:|---:|---:|---|"]
				for r in res["fields"]:
					plaus = "n/a" if r["plausible"] is None else str(r["plausible"])
					lines.append("| %s | %d | %s | %d | %s | %s | %s | %s | %s |" % (
					    r["field"], r["offset"], r["type"], r["records"], plaus,
					    _fmt(r["fraction"]), _fmt(r["control_fraction"]),
					    _fmt(r["separation"], signed=True), r["status"]))
				lines.append("")
			lines += ["Verdict: %s" % res["verdict"], ""]
		if not lay["families"]:
			lines += ["Verdict: %s" % lay["verdict"], ""]
	lines += ["## Documented Pool FIND_ITEM anchors (counts only, cok-item-63 offsets)", ""]
	if result["anchors"]:
		lines += ["| type | name contains | records with type | records with name | records with both | source |",
		          "|---:|---|---:|---:|---:|---|"]
		for a in result["anchors"]:
			lines.append("| %d | %s | %d | %d | %d | %s |" % (
			    a["type"], a["name_contains"], a["records_with_type"], a["records_with_name"],
			    a["records_with_both"], a["source"]))
	else:
		lines.append("No ITEM records were evaluated under cok-item-63; no anchor counts.")
	lines += ["", "## Sample names (at most %d per ITEM file)" % SAMPLE_NAME_LIMIT, ""]
	for name in sorted(result["sample_names"]):
		names = result["sample_names"][name]
		lines.append("- %s: %s" % (name, ", ".join(names) if names else "none"))
	lines += ["", "## Verdict", "", result["verdict"], ""]
	return "\n".join(lines)


def write_outputs(result: dict, out_dir: Path) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / "item-layout-check.json").write_text(
	    json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
	(out_dir / "item-layout-check.md").write_text(
	    render_md(result), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
	parser = argparse.ArgumentParser(
	    description="Pool of Radiance item record layout hypothesis check (read only).")
	parser.add_argument("--install", required=True,
	                    help="Pool of Radiance install folder (or its POOLRAD subfolder)")
	parser.add_argument("--out", required=True, help="output folder; must have an ancestor named data")
	parser.add_argument("--layout", default=None, help="optional custom layout JSON to evaluate")
	args = parser.parse_args(argv)
	try:
		result, out_dir = run(args.install, args.out, args.layout)
		write_outputs(result, out_dir)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("wrote %s" % (out_dir / "item-layout-check.json"))
	return 0


if __name__ == "__main__":
	sys.exit(main())
