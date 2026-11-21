#!/usr/bin/env python3
"""Pool of Radiance monster record layout: a HYPOTHESIS CHECK, not a decoder.

Status: HYPOTHESIS-CHECK. Every field here is a CANDIDATE taken from a named
document or source file in the GoldBox reference tree. Nothing is verified.
Every output says ``"playable": false``.

What it does (read only; the install is never written)
	* Reads ``MON1CHA.DAX`` .. ``MON8CHA.DAX`` from ``--install DIR`` (or its
	  ``POOLRAD`` subfolder) and decodes each block with ``tools/por_ecl.py``
	  (``parse_dax`` and ``rle_decode``; not re-implemented here).
	* Reports each block's decoded length, the gcd per file and across all files,
	  and which candidate record sizes divide every block. Candidate sizes come
	  from the GoldBox documentation (each with its source). The gcds are
	  data-derived sizes and are reported as such.
	* For each candidate size that divides blocks and has documented field
	  offsets, and for an optional ``--layout FILE.json``, evaluates the fields:
	  name text is printable (Pascal or NUL-terminated), HP is 1..255, AC is
	  -10..10 (after the documented ``60 - byte`` inversion where given), and
	  level/HD is 0..20. A field with no range check is listed, not scored.
	* Negative control: the same checks run on a shuffled copy of the same bytes
	  (fixed seed). A layout that "fits" random data shows a control fraction
	  close to its real fraction.
	* Writes ``OUTDIR/monster-layout-check.json`` and ``OUTDIR/monster-layout-check.md``.
	  OUTDIR must have an ancestor folder named ``data`` (git-ignored in this repo).

Evidence basis for the candidate sizes and fields is listed in CANDIDATE_SIZES
and BUILTIN_LAYOUTS below, with file and line. The DoK and Pool entries come
from the staged loader source (``monster.ts``), which cites real retail bytes;
they are still candidates here.

Custom layouts (``--layout``) use ``{"record_size": N, "fields": [...]}`` with
each field ``{"name", "offset", "size", "type"}``. ``type`` is one of
``ascii`` (NUL-padded text), ``pascal`` (u8 length then text; an addition to the
four types named in the brief), ``u8``, ``i8`` or ``u16le``. Optional keys:
``role`` (``name|hp|ac|level|none``; inferred from the field name when absent)
and ``inverted`` (true means the stored byte is ``60 - byte``, as CoK and Pool
store AC and THAC0).

Refusals (exit 2, named error): a missing install file, an output folder with no
``data`` ancestor, an output folder inside the install folder, a malformed
layout file, or a DAX that does not parse.

Usage
	python tools/por_monster_layout_check.py --install "G:/Games/Pool of Radiance" \
	    --out data/work/por-monsters [--layout FILE.json]

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from functools import reduce
from pathlib import Path
from typing import Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import por_ecl  # noqa: E402  (parse_dax, rle_decode, EclError)

SCHEMA = "openua.por-monster-layout-check"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS-CHECK"
SHUFFLE_SEED = 0x504F52  # "POR"
SAMPLE_NAME_LIMIT = 5
SEPARATION_MIN = 0.5
CONSISTENT_MIN_FRACTION = 0.9

FILES = ["MON%dCHA.DAX" % n for n in range(1, 9)]

GB = "GoldBox:"  # prefix for paths in the GoldBox reference tree (not absolute)
STAGED = (GB + "build/cok-recomp/staging/dos-audit-production-integration-luna-20261015-a/"
          "packages/engine/src/loaders/monster.ts")

# Candidate record sizes, each with its documentation source (file:line).
CANDIDATE_SIZES = [
	{"size": 285, "label": "Pool of Radiance early Gen1 monster record",
	 "source": STAGED + ":229 (POOL_MONSTER_RECORD_SIZE); "
	           + GB + "docs/engine/research/pool-natural-encounter-route.md:89 (285-byte record)"},
	{"size": 409, "label": "Champions of Krynn 409-byte character record",
	 "source": GB + "docs/engine/research/cok-monster-format.md:5 (409-byte record)"},
	{"size": 216, "label": "Death Knights of Krynn compact record",
	 "source": STAGED + ":227 (DOK_MONSTER_RECORD_SIZE); " + GB + "docs/engine/BUILD-QUEUE.md:5794"},
	{"size": 422, "label": "Curse of the Azure Bonds / Gateway record",
	 "source": STAGED + ":225 (COAB_MONSTER_RECORD_SIZE), :233 (GATEWAY_MONSTER_RECORD_SIZE)"},
	{"size": 439, "label": "Secret of the Silver Blades record",
	 "source": STAGED + ":231 (SECRET_MONSTER_RECORD_SIZE)"},
	{"size": 510, "label": "Treasures of the Savage Frontier record",
	 "source": STAGED + ":235 (TREASURES_MONSTER_RECORD_SIZE)"},
	{"size": 416, "label": "Dark Queen of Krynn Gen2 fixed record (0x1A0)",
	 "source": GB + "docs/engine/BUILD-QUEUE.md:1546 (DQK_RECORD_LEN 0x1A0)"},
	{"size": 263, "label": "Buck Rogers XXVc record (different game family)",
	 "source": GB + "docs/engine/research/buck-record-layout.md:1 (263-byte)"},
	{"size": 259, "label": "Matrix Cubed XXVc record (different game family)",
	 "source": GB + "docs/engine/research/buck-record-layout.md:12 (259-byte)"},
	{"size": 480, "label": "C64 MON body (not a DOS record; listed for completeness)",
	 "source": GB + "docs/engine/research/c64-mon-format.md:111 (480-byte body)"},
]

# Built-in field candidates. Only documented offsets with a type are listed.
# role: name | hp | ac | level | none. "inverted" = stored byte is 60 - value.
BUILTIN_LAYOUTS = [
	{"record_size": 285, "id": "pool-285", "short": "monster.ts POOL_LAYOUT",
	 "source": STAGED + ":191-206 (comment), :346-362 (POOL_LAYOUT)",
	 "fields": [
		{"name": "name", "offset": 0, "size": 16, "type": "pascal", "role": "name", "inverted": False},
		{"name": "thac0_inv", "offset": 45, "size": 1, "type": "u8", "role": "none", "inverted": True},
		{"name": "hp", "offset": 50, "size": 1, "type": "u8", "role": "hp", "inverted": False},
		{"name": "icon_size", "offset": 108, "size": 1, "type": "u8", "role": "none", "inverted": False},
		{"name": "hit_dice", "offset": 115, "size": 1, "type": "u8", "role": "level", "inverted": False},
		{"name": "dmg_dice", "offset": 163, "size": 1, "type": "u8", "role": "none", "inverted": False},
		{"name": "dmg_die", "offset": 165, "size": 1, "type": "u8", "role": "none", "inverted": False},
		{"name": "dmg_bonus", "offset": 167, "size": 1, "type": "u8", "role": "none", "inverted": False},
		{"name": "ac_inv", "offset": 169, "size": 1, "type": "u8", "role": "ac", "inverted": True},
	]},
	{"record_size": 409, "id": "cok-409", "short": "cok-monster-format.md",
	 "source": GB + "docs/engine/research/cok-monster-format.md:9-20 (verified-fields table)",
	 "fields": [
		{"name": "name", "offset": 0, "size": 16, "type": "pascal", "role": "name", "inverted": False},
		{"name": "thac0_inv", "offset": 89, "size": 1, "type": "u8", "role": "none", "inverted": True},
		{"name": "hp", "offset": 98, "size": 1, "type": "u8", "role": "hp", "inverted": False},
		{"name": "hit_dice", "offset": 214, "size": 1, "type": "u8", "role": "level", "inverted": False},
		{"name": "ac_inv", "offset": 275, "size": 1, "type": "u8", "role": "ac", "inverted": True},
	]},
	{"record_size": 216, "id": "dok-216", "short": "monster.ts DoK comment",
	 "source": STAGED + ":78 (hp @40), :126 (hit dice @48); "
	           + GB + "docs/engine/research/c64-mon-format.md:165 (name length @0, text @1)",
	 "fields": [
		{"name": "name", "offset": 0, "size": 16, "type": "pascal", "role": "name", "inverted": False},
		{"name": "hp", "offset": 40, "size": 1, "type": "u8", "role": "hp", "inverted": False},
		{"name": "hit_dice", "offset": 48, "size": 1, "type": "u8", "role": "level", "inverted": False},
	]},
	{"record_size": 416, "id": "dqk-gen2-416", "short": "BUILD-QUEUE.md Gen2 note",
	 "source": GB + "docs/engine/BUILD-QUEUE.md:6170 (Gen2 fixed record: name@24, THAC0@55, HD@65, AC@107)",
	 "fields": [
		{"name": "name", "offset": 24, "size": 16, "type": "ascii", "role": "name", "inverted": False},
		{"name": "thac0_inv", "offset": 55, "size": 1, "type": "u8", "role": "none", "inverted": True},
		{"name": "hit_dice", "offset": 65, "size": 1, "type": "u8", "role": "level", "inverted": False},
		{"name": "ac_inv", "offset": 107, "size": 1, "type": "u8", "role": "ac", "inverted": True},
	]},
]

FIELD_TYPES = {"ascii": None, "pascal": None, "u8": 1, "i8": 1, "u16le": 2}
ROLES = ("name", "hp", "ac", "level", "none")


class Refusal(Exception):
	"""A named refusal: missing input, unsafe output, or a malformed layout."""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------
def resolve_install(install: str) -> tuple[Path, str]:
	"""Return (folder holding the MON files, its name relative to the install)."""
	root = Path(install)
	if not root.is_dir():
		raise Refusal("install folder not found")
	pool = root / "POOLRAD"
	for rel, folder in (("POOLRAD", pool), (".", root)):
		if all((folder / name).is_file() for name in FILES):
			return folder, rel
	missing = [name for name in FILES
	           if not (root / name).is_file() and not (pool / name).is_file()]
	raise Refusal("install is missing %s (looked in the folder and its POOLRAD subfolder)"
	              % ", ".join(missing))


def load_dax(path: Path) -> tuple[str, list[bytes]]:
	"""Decode every block of a DAX with the shared por_ecl helpers (read only).

	Returns (sha256 of the file, list of decoded block bytes in TOC order).
	"""
	data = path.read_bytes()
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
	return hashlib.sha256(data).hexdigest(), blocks


def split_records(blocks: list[bytes], size: int) -> list[bytes]:
	"""Split every block that the size divides into records; other blocks are skipped."""
	recs: list[bytes] = []
	for blk in blocks:
		if len(blk) % size == 0:
			recs.extend(blk[i:i + size] for i in range(0, len(blk), size))
	return recs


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
	fields_raw = raw.get("fields", [])
	if not isinstance(fields_raw, list):
		raise Refusal("layout fields must be a list")
	fields = [normalise_field(f, size) for f in fields_raw]
	return {"record_size": size, "id": "custom-" + p.name,
	        "source": "--layout " + p.name, "fields": fields}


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
	inverted = bool(f.get("inverted", False))
	if inverted and ftype not in ("u8", "i8"):
		raise Refusal("layout field %s: inverted applies to u8 or i8 only" % name)
	return {"name": name, "offset": offset, "size": size, "type": ftype,
	        "role": role, "inverted": inverted}


def infer_role(name: str, ftype: str) -> str:
	low = name.lower()
	if ftype in ("ascii", "pascal") and "name" in low:
		return "name"
	if "hp" in low or "hit_points" in low:
		return "hp"
	if low.startswith("ac") or low.endswith("_ac"):
		return "ac"
	if "level" in low or low in ("hd", "hit_dice"):
		return "level"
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
# Field plausibility (candidate checks only)
# ---------------------------------------------------------------------------
def _printable(chunk: bytes) -> bool:
	return all(0x20 <= b <= 0x7E for b in chunk)


def text_of(field: dict, raw: bytes) -> Optional[str]:
	"""Return the name text if the bytes are a plausible string, else None."""
	if field["type"] == "ascii":
		z = raw.find(0)
		if z < 0:
			z = len(raw)
		body = raw[:z]
		if not body or not _printable(body) or any(raw[z:]):
			return None
		return body.decode("ascii")
	# pascal: u8 length, then that many printable bytes
	n = raw[0]
	if not (1 <= n <= len(raw) - 1):
		return None
	body = raw[1:1 + n]
	if not _printable(body):
		return None
	return body.decode("ascii")


def numeric_value(field: dict, raw: bytes) -> int:
	t = field["type"]
	if t == "u8":
		v = raw[0]
	elif t == "i8":
		v = raw[0] - 256 if raw[0] >= 128 else raw[0]
	else:  # u16le
		v = raw[0] | (raw[1] << 8)
	if field["inverted"]:
		v = 60 - v
	return v


def role_plausible(role: str, value: int) -> Optional[bool]:
	if role == "hp":
		return 1 <= value <= 255
	if role == "ac":
		return -10 <= value <= 10
	if role == "level":
		return 0 <= value <= 20
	return None  # not range-checked


def check_record(field: dict, rec: bytes) -> Optional[bool]:
	"""True/False for a checked field on one record; None when not checked."""
	raw = rec[field["offset"]:field["offset"] + field["size"]]
	if field["type"] in ("ascii", "pascal"):
		return text_of(field, raw) is not None
	return role_plausible(field["role"], numeric_value(field, raw))


def shuffled_records(records: list[bytes], size: int) -> list[bytes]:
	"""Negative control: shuffle every byte of the records (fixed seed), re-split at size."""
	pool = list(b"".join(records))
	random.Random(SHUFFLE_SEED).shuffle(pool)
	blob = bytes(pool)
	return [blob[i:i + size] for i in range(0, len(blob), size)]


def evaluate_fields(layout_fields: list[dict], records: list[bytes], control: list[bytes],
                    source: str) -> list[dict]:
	rows = []
	for f in layout_fields:
		scored = [c for c in (check_record(f, r) for r in records) if c is not None]
		ctrl_scored = [c for c in (check_record(f, r) for r in control) if c is not None]
		row = {
			"field": f["name"], "offset": f["offset"], "size": f["size"], "type": f["type"],
			"role": f["role"], "inverted": f["inverted"], "records": len(records),
			"plausible": None, "fraction": None, "control_fraction": None, "separation": None,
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
	ok = all(r["fraction"] >= CONSISTENT_MIN_FRACTION and r["separation"] is not None
	         and r["separation"] >= SEPARATION_MIN for r in checked)
	if ok:
		return "consistent-with-hypothesis (candidate only; not verified)"
	return "not-consistent-with-hypothesis (candidate only)"


def sample_names(field: dict, records: list[bytes]) -> list[str]:
	out = []
	for r in records:
		t = text_of(field, r[field["offset"]:field["offset"] + field["size"]])
		if t is not None:
			out.append(t)
			if len(out) == SAMPLE_NAME_LIMIT:
				break
	return out


# ---------------------------------------------------------------------------
# Divisibility and the run
# ---------------------------------------------------------------------------
def gcd_of(values: list[int]) -> int:
	return reduce(math.gcd, values, 0)


def dividing_sizes(sizes: list[dict], lengths: list[int]) -> list[int]:
	if not lengths:
		return []
	return sorted({c["size"] for c in sizes if all(n % c["size"] == 0 for n in lengths)})


def run(install: str, out: str, layout_path: Optional[str]) -> tuple[dict, Path]:
	folder, rel = resolve_install(install)
	out_dir = validate_out(folder, out)
	custom = load_layout(layout_path) if layout_path else None

	sizes = [dict(c) for c in CANDIDATE_SIZES]
	layouts = [dict(l) for l in BUILTIN_LAYOUTS]
	if custom:
		sizes.append({"size": custom["record_size"], "label": "custom layout " + custom["id"],
		              "source": custom["source"]})
		layouts.append(custom)

	file_reports = []
	blocks_by_file: dict[str, list[bytes]] = {}
	all_lengths: list[int] = []
	for name in FILES:
		sha, blocks = load_dax(folder / name)
		lengths = [len(b) for b in blocks]
		all_lengths.extend(lengths)
		blocks_by_file[name] = blocks
		file_reports.append({
			"file": name, "sha256": sha, "block_count": len(blocks),
			"block_lengths": lengths, "distinct_lengths": sorted(set(lengths)),
			"gcd": gcd_of(lengths), "divides_all_blocks": dividing_sizes(sizes, lengths),
		})

	across = {
		"block_count": len(all_lengths),
		"gcd": gcd_of(all_lengths),
		"divides_all_blocks": dividing_sizes(sizes, all_lengths),
		"per_file_gcds": sorted({fr["gcd"] for fr in file_reports}),
	}

	layout_results = []
	samples: dict[str, list[str]] = {name: [] for name in FILES}
	for layout in layouts:
		size = layout["record_size"]
		divides = [n for n in FILES if all(b % size == 0 for b in
		           [len(x) for x in blocks_by_file[n]])]
		some = [n for n in FILES if n not in divides and
		        any(len(x) % size == 0 for x in blocks_by_file[n])]
		entry = {
			"id": layout["id"], "record_size": size, "source": layout["source"],
			"kind": "custom" if layout["id"].startswith("custom-") else "builtin",
			"divides_every_file": divides, "divides_some_blocks_only": some,
			"not_divisible": [n for n in FILES if n not in divides and n not in some],
			"records_evaluated": 0, "fields": [], "per_file": {},
			"verdict": "not evaluated: record size divides no block",
		}
		layout_results.append(entry)
		if not divides and not some:
			continue
		pooled: list[bytes] = []
		per_file: dict[str, list[dict]] = {}
		for name in FILES:
			recs = split_records(blocks_by_file[name], size)
			if not recs:
				continue
			per_file[name] = evaluate_fields(layout["fields"], recs,
			                                 shuffled_records(recs, size), layout_short(layout))
			pooled.extend(recs)
			name_fields = [f for f in layout["fields"] if f["role"] == "name"]
			if name_fields and not samples[name]:
				samples[name] = sample_names(name_fields[0], recs)[:SAMPLE_NAME_LIMIT]
		fields_rows = evaluate_fields(layout["fields"], pooled, shuffled_records(pooled, size),
		                              layout_short(layout)) if pooled else []
		entry["records_evaluated"] = len(pooled)
		entry["fields"] = fields_rows
		entry["per_file"] = per_file
		entry["verdict"] = layout_verdict(fields_rows) if fields_rows else "not evaluated: no fields"

	result = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION,
		"status": STATUS, "playable": False,
		"install_subfolder": rel,
		"source_files": FILES,
		"files": file_reports,
		"across_files": across,
		"candidate_sizes": sizes,
		"layouts": layout_results,
		"negative_control": {
			"method": "every byte of the evaluated records shuffled (fixed seed), "
			          "re-split at the same record size; same checks applied",
			"seed": SHUFFLE_SEED,
		},
		"sample_names": {name: samples[name] for name in FILES},
		"verdict": verdict_text(across, layout_results),
	}
	return result, out_dir


def layout_short(layout: dict) -> str:
	return layout.get("short", layout["source"])


def verdict_text(across: dict, layouts: list[dict]) -> str:
	if not across["divides_all_blocks"]:
		parts = ["no candidate record size divides every block of all eight files"]
	else:
		parts = ["candidate sizes dividing every block of all eight files: %s"
		         % ", ".join(str(s) for s in across["divides_all_blocks"])]
	for lay in layouts:
		if lay["fields"]:
			parts.append("%s: %s" % (lay["id"], lay["verdict"]))
	return "; ".join(parts)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def _fmt(v: Optional[float], signed: bool = False) -> str:
	if v is None:
		return "n/a"
	return ("%+.4f" % v) if signed else ("%.4f" % v)


def render_md(result: dict) -> str:
	lines = ["# Pool of Radiance monster record layout check", "",
	         "Status: **HYPOTHESIS-CHECK**, `playable: false`. Every field is a CANDIDATE from a named "
	         "document or source file, never verified. Nothing here is a decoder.", "",
	         "## Divisibility of MONnCHA.DAX blocks", "",
	         "| file | blocks | distinct lengths | gcd | candidate sizes dividing every block |",
	         "|---|---:|---|---:|---|"]
	for fr in result["files"]:
		dl = ", ".join(str(x) for x in fr["distinct_lengths"][:12])
		if len(fr["distinct_lengths"]) > 12:
			dl += ", ..."
		div = ", ".join(str(x) for x in fr["divides_all_blocks"]) or "none"
		lines.append("| %s | %d | %s | %d | %s |" % (fr["file"], fr["block_count"], dl, fr["gcd"], div))
	ac = result["across_files"]
	lines += ["", "Across all eight files: %d blocks, gcd %d, per-file gcds %s, dividing candidates: %s."
	          % (ac["block_count"], ac["gcd"], ", ".join(str(x) for x in ac["per_file_gcds"]),
	             ", ".join(str(x) for x in ac["divides_all_blocks"]) or "none"), "",
	          "## Candidate record sizes (with sources)", ""]
	for c in result["candidate_sizes"]:
		lines.append("- %d: %s. Source: %s" % (c["size"], c["label"], c["source"]))
	lines += ["", "## Field plausibility (candidate fields only)", "",
	          "A field with no range check (role `none`) is listed but not scored. The HP check "
	          "(1..255) excludes only zero, so random bytes pass it about as often as real data; "
	          "treat HP as weak evidence. Separation is fraction minus control fraction.", ""]
	for lay in result["layouts"]:
		lines += ["### %s (record %d bytes)" % (lay["id"], lay["record_size"]), "",
		          "Source: %s" % lay["source"], "",
		          "Divides every file: %s. Divides some blocks only: %s. Not divisible: %s."
		          % (", ".join(lay["divides_every_file"]) or "none",
		             ", ".join(lay["divides_some_blocks_only"]) or "none",
		             ", ".join(lay["not_divisible"]) or "none"), ""]
		if lay["fields"]:
			lines += ["| field | offset | type | records | plausible | fraction | control fraction | separation | status |",
			          "|---|---:|---|---:|---:|---:|---:|---:|---|"]
			for r in lay["fields"]:
				plaus = "n/a" if r["plausible"] is None else str(r["plausible"])
				lines.append("| %s | %d | %s | %d | %s | %s | %s | %s | %s |" % (
				    r["field"], r["offset"], r["type"], r["records"], plaus,
				    _fmt(r["fraction"]), _fmt(r["control_fraction"]),
				    _fmt(r["separation"], signed=True), r["status"]))
			lines.append("")
		lines += ["Verdict: %s" % lay["verdict"], ""]
	lines += ["## Sample names (at most %d per file)" % SAMPLE_NAME_LIMIT, ""]
	for name in FILES:
		names = result["sample_names"][name]
		lines.append("- %s: %s" % (name, ", ".join(names) if names else "none"))
	lines += ["", "## Verdict", "", result["verdict"], ""]
	return "\n".join(lines)


def write_outputs(result: dict, out_dir: Path) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / "monster-layout-check.json").write_text(
	    json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
	(out_dir / "monster-layout-check.md").write_text(
	    render_md(result), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
	parser = argparse.ArgumentParser(
	    description="Pool of Radiance MONnCHA.DAX layout hypothesis check (read only).")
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
	print("wrote %s" % (out_dir / "monster-layout-check.json"))
	return 0


if __name__ == "__main__":
	sys.exit(main())
