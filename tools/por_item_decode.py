#!/usr/bin/env python3
"""Pool of Radiance item catalogue (ITEM1..8.DAX): a HYPOTHESIS-LAYOUT decoder, read only.

Status: HYPOTHESIS-LAYOUT DECODER. Every field is a CANDIDATE taken from the GoldBox
staging loader ``item.ts`` (ITEM_LAYOUT_CANDIDATE). Nothing is verified against runtime
evidence beyond the four documented FIND_ITEM anchors, and those check identity only.
``playable: false``. Output is data for review, not game content.

What it does (read only; the install is never written)
	* Reads ``ITEM1.DAX`` .. ``ITEM8.DAX`` from ``--install DIR`` (or its ``POOLRAD``
	  subfolder) with ``tools/por_ecl.py`` (``parse_dax``, ``rle_decode``).
	* Splits every block into 63-byte records. A block whose length is not a positive
	  multiple of 63 is NOT split or guessed at: it becomes an error entry and the
	  decode carries on with the other blocks.
	* Decodes every field of ``ITEM_LAYOUT_CANDIDATE`` for every record. Values are
	  reported as decoded; a failed check is recorded with its reason, never corrected.
	* Suspect records: a record whose name region holds control characters, bytes
	  above 0x7E, no terminator, or non-zero bytes after the terminator is kept in the
	  catalogue with ``suspect: true`` and its reasons. It is not treated as an item.
	* Cross-checks: (a) the four documented FIND_ITEM anchors (type byte at 46 and name),
	  each counted on type, on name and on both; (b) distinct names; (c) plausibility of
	  every checked numeric/name field against a SHUFFLED CONTROL (every byte of every
	  record shuffled with the monster tool's fixed seed, re-split at 63 bytes).
	* ``MON1ITM.DAX`` .. ``MON8ITM.DAX``: record counts per block and the distribution of
	  the first byte only. No semantic claims are made about those records.
	* Writes ``OUTDIR/items.json`` (schema ``openua.por-item-catalog`` v1; every record
	  carries its fields, its suspect flag, and the sha256 of its 63 bytes; no raw dump)
	  and ``OUTDIR/items.md`` (first 60 records, counts, anchors, suspects).
	  OUTDIR must have an ancestor folder named ``data``.

Refusals (exit 2, named message, nothing written): a missing install file, a DAX that
does not parse, an output folder with no ``data`` ancestor, an output folder inside or
containing the install folder, or a malformed ``--layout`` file. A bad block length is
an error entry, not a refusal.

Usage
	python tools/por_item_decode.py --install "G:/Games/Pool of Radiance" \\
	    --out data/work/por-items/decode [--layout FILE.json]

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import por_ecl  # noqa: E402  (parse_dax, rle_decode, EclError)
import por_monster_decode as pm  # noqa: E402  (shuffled_records, SHUFFLE_SEED: same as the monster tool)

SCHEMA = "openua.por-item-catalog"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS-LAYOUT"
RECORD_SIZE = 63
SHUFFLE_SEED = pm.SHUFFLE_SEED  # 0x504F52 "POR", shared with the monster tools
FLAG_FRACTION = 0.9
WEAK_SEPARATION = 0.5
MD_ROW_LIMIT = 60

ITEM_FILES = ["ITEM%d.DAX" % n for n in range(1, 9)]
MON_FILES = ["MON%dITM.DAX" % n for n in range(1, 9)]
REQUIRED = ITEM_FILES + MON_FILES

STAGED = ("GoldBox:build/cok-recomp/staging/dos-audit-production-integration-luna-20261015-a/"
          "packages/engine/src/loaders/item.ts")
COK_ITEM_DOC = "GoldBox:docs/engine/research/cok-item-format.md"
POOL_QUEST_DOC = "GoldBox:docs/engine/research/pool-quest-item-gate-selection.md"

_ITEM_SRC = STAGED + ":29-33 (ITEM_RECORD_SIZE, NAME_OFFSET, BASE_TYPE_OFFSET, ITEM_TYPE_OFFSET, COUNT_OFFSET)"

# The candidate field table: the fields item.ts reads, nothing else. The name size (41) is not
# stated in item.ts: it is the span from NAME_OFFSET (1) up to BASE_TYPE_OFFSET (42).
ITEM_LAYOUT_CANDIDATE = {
	"id": "cok-item-63-item-ts-candidate",
	"record_size": RECORD_SIZE,
	"source": STAGED + ":29-33, :53-62 (readName), :78-81 (decodeItemRecord); " + COK_ITEM_DOC
	          + ":17-37 (63-byte records, name, base type @42, quantity @57)",
	"status": "candidate",
	"fields": [
		{"name": "name_len", "offset": 0, "size": 1, "type": "u8", "status": "candidate",
		 "check": {"kind": "name_length", "of": "name",
		           "basis": COK_ITEM_DOC + ":29 'name length | matches the readable name in every record' "
		                    "(checked here as: equals the length of the NUL-terminated name)"},
		 "source": STAGED + ":54 (raw[0] is the name length); " + COK_ITEM_DOC + ":29"},
		{"name": "name", "offset": 1, "size": 41, "type": "ascii", "status": "candidate",
		 "check": {"kind": "ascii_name",
		           "basis": "printable 0x20..0x7E up to a NUL, zero after it (cok-item-format.md:30 'ascii name, NUL-padded')"},
		 "source": STAGED + ":30,:53-62 (NAME_OFFSET 1, NUL stop); " + COK_ITEM_DOC + ":30. Size 41 = bytes 1..41, "
		          "up to BASE_TYPE_OFFSET 42 (item.ts gives no name size)"},
		{"name": "base_type_id", "offset": 42, "size": 1, "type": "u8", "status": "candidate",
		 "check": {"kind": "ranges", "ranges": [[0, 63]],
		           "basis": "tool-local bound 0..63 (cok-item-format.md:31: stock 5..15, specials 0); not a document value"},
		 "source": STAGED + ":31,:79 (BASE_TYPE_OFFSET 42); " + COK_ITEM_DOC + ":31"},
		{"name": "item_type", "offset": 46, "size": 1, "type": "u8", "status": "candidate",
		 "check": {"kind": "none",
		           "basis": "no range documented; the runtime identity used by ECL FIND_ITEM (anchors below)"},
		 "source": STAGED + ":32,:80 (ITEM_TYPE_OFFSET 0x2e = 46); " + POOL_QUEST_DOC + ":46-48"},
		{"name": "count", "offset": 57, "size": 1, "type": "u8", "status": "candidate",
		 "check": {"kind": "ranges", "ranges": [[0, 99]],
		           "basis": "tool-local bound 0..99 (cok-item-format.md:37 '20 Arrow' = 20); not a document value"},
		 "source": STAGED + ":33,:81 (COUNT_OFFSET 57); " + COK_ITEM_DOC + ":37"},
	],
}

# Documented FIND_ITEM identities (type byte at 46). Matched on type and on name (contains).
ANCHORS = [
	{"type": 74, "name": "Leather Holy Symbol", "documented": "ITEM1#22",
	 "source": POOL_QUEST_DOC + ":46-48"},
	{"type": 75, "name": "Brass Key", "documented": "ITEM4#38", "source": POOL_QUEST_DOC + ":46-48"},
	{"type": 82, "name": "Efreeti Bottle", "documented": "ITEM8#50", "source": POOL_QUEST_DOC + ":46-48"},
	{"type": 91, "name": "Pass", "documented": "ITEM6#57", "source": POOL_QUEST_DOC + ":46-48"},
]

FIELD_TYPES = ("u8", "ascii")
CHECK_KINDS = ("none", "ranges", "ascii_name", "name_length")


class Refusal(Exception):
	"""A named refusal: missing input, unsafe output, unparseable DAX, or a malformed layout."""


# ---------------------------------------------------------------------------
# Layout table
# ---------------------------------------------------------------------------
def candidate_layout() -> dict:
	return json.loads(json.dumps(ITEM_LAYOUT_CANDIDATE))


def _ranges(raw, name: str) -> list:
	if not isinstance(raw, list) or not raw:
		raise Refusal("layout field %s: ranges must be a non-empty list" % name)
	out = []
	for pair in raw:
		if (not isinstance(pair, list) or len(pair) != 2
				or not all(isinstance(x, int) and not isinstance(x, bool) for x in pair)
				or pair[0] > pair[1]):
			raise Refusal("layout field %s: each range must be [lo, hi] with lo <= hi" % name)
		out.append([pair[0], pair[1]])
	return out


def _normalise_field(f: object, record_size: int, seen: set) -> dict:
	if not isinstance(f, dict):
		raise Refusal("each layout field must be an object")
	name, ftype, offset = f.get("name"), f.get("type"), f.get("offset")
	if not isinstance(name, str) or not name:
		raise Refusal("layout field needs a non-empty name")
	if name in seen:
		raise Refusal("layout field %s is listed twice" % name)
	seen.add(name)
	if ftype not in FIELD_TYPES:
		raise Refusal("layout field %s: type must be one of %s" % (name, ", ".join(FIELD_TYPES)))
	if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
		raise Refusal("layout field %s: offset must be a non-negative integer" % name)
	size = f.get("size", 1 if ftype == "u8" else 2)
	if not isinstance(size, int) or isinstance(size, bool) or size < 1 or (ftype == "u8" and size != 1):
		raise Refusal("layout field %s: u8 has size 1; ascii has size 1 or more" % name)
	if offset + size > record_size:
		raise Refusal("layout field %s runs past the record (offset %d + size %d > %d)"
		              % (name, offset, size, record_size))
	check = f.get("check") or {"kind": "none"}
	if not isinstance(check, dict) or check.get("kind") not in CHECK_KINDS:
		raise Refusal("layout field %s: check.kind must be one of %s" % (name, ", ".join(CHECK_KINDS)))
	kind = check["kind"]
	basis = str(check.get("basis", ""))
	if kind == "ranges":
		if ftype != "u8":
			raise Refusal("layout field %s: ranges check needs a u8 field" % name)
		clean = {"kind": kind, "ranges": _ranges(check.get("ranges"), name), "basis": basis}
	elif kind == "ascii_name":
		if ftype != "ascii":
			raise Refusal("layout field %s: ascii_name check needs an ascii field" % name)
		clean = {"kind": kind, "basis": basis}
	elif kind == "name_length":
		if ftype != "u8":
			raise Refusal("layout field %s: name_length check needs a u8 field" % name)
		clean = {"kind": kind, "of": str(check.get("of", "name")), "basis": basis}
	else:
		clean = {"kind": "none", "basis": basis}
	return {"name": name, "offset": offset, "size": size, "type": ftype, "check": clean,
	        "status": "candidate", "source": str(f.get("source", "--layout override")),
	        **({"note": str(f["note"])} if "note" in f else {})}


def _validate_name_links(fields: list[dict]) -> None:
	by = {f["name"]: f for f in fields}
	for f in fields:
		if f["check"]["kind"] == "name_length":
			ref = by.get(f["check"]["of"])
			if ref is None or ref["type"] != "ascii":
				raise Refusal("layout field %s: name_length check needs an ascii field named %s"
				              % (f["name"], f["check"]["of"]))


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
	fields_raw = raw.get("fields")
	if not isinstance(fields_raw, list) or not fields_raw:
		raise Refusal("layout fields must be a non-empty list")
	seen: set = set()
	fields = [_normalise_field(f, size, seen) for f in fields_raw]
	_validate_name_links(fields)
	return {"id": "custom-" + p.name, "record_size": size,
	        "source": "--layout " + p.name + (" (" + str(raw["source"]) + ")" if "source" in raw else ""),
	        "status": "candidate", "fields": fields}


# ---------------------------------------------------------------------------
# Inputs and outputs
# ---------------------------------------------------------------------------
def resolve_install(install: str) -> tuple[Path, str]:
	"""Return (folder holding the ITEM and MON files, its name relative to the install)."""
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


def load_blocks(path: Path) -> tuple[str, list[tuple[int, int, bytes]]]:
	"""Read only. Returns (file sha256, [(toc_index, block_id, raw)]) decoded with por_ecl."""
	data = path.read_bytes()
	try:
		entries, base = por_ecl.parse_dax(data)
		blocks = []
		for e in entries:
			start = base + e.data_offset
			raw = por_ecl.rle_decode(data[start:start + e.comp_size], e.raw_size)
			blocks.append((e.index, e.block_id, raw))
	except por_ecl.EclError as exc:
		raise Refusal("%s does not parse: %s" % (path.name, exc))
	if not blocks:
		raise Refusal("%s has no blocks" % path.name)
	return hashlib.sha256(data).hexdigest(), blocks


def validate_out(install_dir: Path, out: str) -> Path:
	dst = Path(out).resolve()
	if dst.is_file():
		raise Refusal("output path is an existing file")
	if not any(parent.name == "data" for parent in dst.parents):
		raise Refusal("output folder must have an ancestor folder named data (git-ignored)")
	inst = install_dir.resolve()
	if dst == inst or dst.is_relative_to(inst) or inst.is_relative_to(dst):
		raise Refusal("output folder must not be inside, or contain, the install folder")
	return dst


# ---------------------------------------------------------------------------
# Field decoding and checks
# ---------------------------------------------------------------------------
def name_body(raw: bytes) -> tuple[bytes, bool]:
	"""Bytes before the first NUL in an ascii field, and whether a NUL was found."""
	z = raw.find(0)
	return (raw, False) if z < 0 else (raw[:z], True)


def name_reasons(raw: bytes) -> list[str]:
	"""Why an ascii name field is suspect. An empty list means the name looks like text."""
	body, terminated = name_body(raw)
	reasons = []
	if not terminated:
		reasons.append("no NUL terminator within the %d name bytes" % len(raw))
	if not body:
		reasons.append("name is empty")
	ctrl = sorted({b for b in body if b < 0x20 or b == 0x7F})
	if ctrl:
		reasons.append("name contains control character(s) " + ", ".join("0x%02x" % b for b in ctrl))
	high = sorted({b for b in body if b > 0x7E})
	if high:
		reasons.append("name not printable: byte(s) " + ", ".join("0x%02x" % b for b in high))
	if terminated and any(raw[len(body) + 1:]):
		reasons.append("bytes after the name terminator are not zero")
	return reasons


def _escape(b: bytes) -> str:
	return "".join(chr(x) if 0x20 <= x <= 0x7E else "\\x%02x" % x for x in b)


def _field_bytes(field: dict, rec: bytes) -> bytes:
	return rec[field["offset"]:field["offset"] + field["size"]]


def check_ok(field: dict, rec: bytes, by_name: dict) -> Optional[bool]:
	"""True / False for a scored field on one record; None when the field is not scored."""
	kind = field["check"]["kind"]
	if kind == "none":
		return None
	raw = _field_bytes(field, rec)
	if kind == "ranges":
		v = raw[0]
		return any(lo <= v <= hi for lo, hi in field["check"]["ranges"])
	if kind == "ascii_name":
		return not name_reasons(raw)
	# name_length: the length byte equals the length of the NUL-terminated name it names
	ref = by_name[field["check"]["of"]]
	return raw[0] == len(name_body(_field_bytes(ref, rec))[0])


def decode_record(layout: dict, rec: bytes, archive: str, toc_index: int, block_id: int,
                  block_index: int, index: int) -> dict:
	fields: dict = {}
	for f in layout["fields"]:
		raw = _field_bytes(f, rec)
		if f["type"] == "u8":
			fields[f["name"]] = raw[0]
		else:
			body, _ = name_body(raw)
			fields[f["name"]] = _escape(body)
	name_field = _name_field(layout)
	reasons = name_reasons(_field_bytes(name_field, rec)) if name_field else []
	return {"archive": archive, "toc_index": toc_index, "block_id": block_id,
	        "block_record_index": block_index, "index": index, "fields": fields,
	        "raw_sha256": hashlib.sha256(rec).hexdigest(),
	        "suspect": bool(reasons), "suspect_reasons": reasons}


def _name_field(layout: dict) -> Optional[dict]:
	return next((f for f in layout["fields"] if f["type"] == "ascii"
	             and f["check"]["kind"] == "ascii_name"), None)


def _name_text(field: Optional[dict], rec: bytes) -> str:
	if field is None:
		return ""
	return name_body(_field_bytes(field, rec))[0].decode("latin-1")


def plausibility(layout: dict, records: list[bytes], control: list[bytes]) -> list[dict]:
	by_name = {f["name"]: f for f in layout["fields"]}
	rows = []
	for f in layout["fields"]:
		kind = f["check"]["kind"]
		scored = [c for c in (check_ok(f, r, by_name) for r in records) if c is not None]
		ctrl = [c for c in (check_ok(f, r, by_name) for r in control) if c is not None]
		row = {"field": f["name"], "offset": f["offset"], "size": f["size"], "type": f["type"],
		       "check": kind, "basis": f["check"].get("basis", ""),
		       "records": len(scored), "plausible": None, "fraction": None,
		       "control": {"plausible": None, "fraction": None},
		       "separation": None, "flags": []}
		if kind == "none":
			row["flags"].append("not range-checked (listed, not scored)")
		elif scored:
			ok = sum(1 for c in scored if c)
			row["plausible"] = ok
			row["fraction"] = round(ok / len(scored), 4)
			cok = sum(1 for c in ctrl if c)
			row["control"] = {"plausible": cok, "fraction": round(cok / len(ctrl), 4) if ctrl else None}
			row["separation"] = round(row["fraction"] - row["control"]["fraction"], 4)
			if row["fraction"] < FLAG_FRACTION:
				row["flags"].append("under %d%% plausible (%d of %d)"
				                    % (round(FLAG_FRACTION * 100), ok, len(scored)))
			if row["separation"] < WEAK_SEPARATION:
				row["flags"].append("weak: shuffled control passes %.4f, separation %+.4f"
				                    % (row["control"]["fraction"], row["separation"]))
		rows.append(row)
	return rows


# ---------------------------------------------------------------------------
# Anchors and name uniqueness
# ---------------------------------------------------------------------------
def anchor_counts(recs: list[dict], texts: list[str], type_field: Optional[str]) -> list[dict]:
	rows = []
	for a in ANCHORS:
		with_type = with_name = 0
		both = []
		for r, text in zip(recs, texts):
			is_type = type_field is not None and r["fields"][type_field] == a["type"]
			is_name = a["name"] in text
			with_type += is_type
			with_name += is_name
			if is_type and is_name:
				both.append("%s#%d/%d" % (r["archive"][:-4], r["block_id"], r["block_record_index"]))
		rows.append({"type": a["type"], "name_contains": a["name"], "documented_location": a["documented"],
		             "source": a["source"], "records_with_type": with_type,
		             "records_with_name": with_name, "records_with_both": len(both),
		             "both_at": both})
	return rows


def run(install: str, out: str, layout_path: Optional[str] = None) -> tuple[dict, Path]:
	folder, rel = resolve_install(install)
	out_dir = validate_out(folder, out)
	layout = load_layout(layout_path) if layout_path else candidate_layout()
	size = layout["record_size"]
	name_field = _name_field(layout)
	type_field = next((f["name"] for f in layout["fields"] if f["name"] == "item_type"), None)

	file_reports: list[dict] = []
	errors: list[dict] = []
	records: list[dict] = []
	raws: list[bytes] = []
	texts: list[str] = []
	for fname in ITEM_FILES:
		sha, blocks = load_blocks(folder / fname)
		blocks_out = []
		for toc, bid, raw in blocks:
			entry = {"toc_index": toc, "block_id": bid, "length": len(raw), "records": 0, "error": None}
			if len(raw) == 0 or len(raw) % size != 0:
				reason = ("block length %d is not a positive multiple of %d" % (len(raw), size))
				entry["error"] = reason
				errors.append({"archive": fname, "toc_index": toc, "block_id": bid,
				               "length": len(raw), "reason": reason})
			else:
				for j, off in enumerate(range(0, len(raw), size)):
					rec = raw[off:off + size]
					records.append(decode_record(layout, rec, fname, toc, bid, j, len(records)))
					raws.append(rec)
					texts.append(_name_text(name_field, rec))
					entry["records"] += 1
			blocks_out.append(entry)
		file_reports.append({"file": fname, "sha256": sha, "block_count": len(blocks),
		                     "record_count": sum(b["records"] for b in blocks_out),
		                     "suspect_count": sum(1 for r in records if r["archive"] == fname
		                                          and r["suspect"]),
		                     "blocks": blocks_out})

	control = pm.shuffled_records(raws, size)
	plaus = plausibility(layout, raws, control)
	anchors = anchor_counts(records, texts, type_field) if type_field and name_field else []
	distinct_all = len(set(texts))
	distinct_clean = len({t for r, t in zip(records, texts) if not r["suspect"]})

	mon = mon_itm_summary(folder)

	suspects = [r for r in records if r["suspect"]]
	result = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION,
		"status": STATUS, "playable": False,
		"install_subfolder": rel,
		"layout": {k: layout[k] for k in ("id", "record_size", "source", "status")}
		| {"fields": layout["fields"]},
		"files": file_reports,
		"errors": errors,
		"record_count": len(records),
		"suspect_count": len(suspects),
		"suspect_records": [{"archive": r["archive"], "block_id": r["block_id"],
		                     "block_record_index": r["block_record_index"],
		                     "reasons": r["suspect_reasons"]} for r in suspects],
		"name_uniqueness": {"records": len(records), "distinct_names": distinct_all,
		                    "distinct_names_excluding_suspects": distinct_clean},
		"anchors": anchors,
		"plausibility": plaus,
		"negative_control": {"method": "every byte of every ITEM record shuffled (fixed seed, shared "
		                     "with the monster tool), re-split at the record size; the same checks applied",
		                     "seed": SHUFFLE_SEED, "records": len(control)},
		"mon_itm": mon,
		"records": records,
		"notes": [
			"Every field is a candidate from item.ts; none is verified against runtime evidence.",
			"The four anchors match type and name only; they are identity checks, not field proofs.",
			"Values that fail a check are reported, not corrected. Suspect records stay in the catalogue.",
			"MON*ITM blocks are counted and first-byte-histogrammed only; nothing is decoded from them.",
		],
	}
	return result, out_dir


def mon_itm_summary(folder: Path) -> dict:
	files = []
	hist: Counter = Counter()
	total = 0
	errors = []
	for fname in MON_FILES:
		sha, blocks = load_blocks(folder / fname)
		blocks_out = []
		for toc, bid, raw in blocks:
			entry = {"toc_index": toc, "block_id": bid, "length": len(raw), "records": 0, "error": None}
			if len(raw) == 0 or len(raw) % RECORD_SIZE != 0:
				entry["error"] = "block length %d is not a positive multiple of %d" % (len(raw), RECORD_SIZE)
				errors.append({"archive": fname, "toc_index": toc, "block_id": bid,
				               "length": len(raw), "reason": entry["error"]})
			else:
				for off in range(0, len(raw), RECORD_SIZE):
					hist[raw[off]] += 1
					entry["records"] += 1
					total += 1
			blocks_out.append(entry)
		files.append({"file": fname, "sha256": sha, "block_count": len(blocks),
		              "record_count": sum(b["records"] for b in blocks_out), "blocks": blocks_out})
	return {"files": files, "errors": errors, "record_count": total,
	        "first_byte_distribution": {"0x%02x" % k: hist[k] for k in sorted(hist)},
	        "note": "record counts and first-byte distribution only; no semantic claims"}


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def _cell(v: object) -> str:
	return str(v).replace("|", "\\|").replace("\n", " ")


def _fmt(v: Optional[float], signed: bool = False) -> str:
	if v is None:
		return "n/a"
	return ("%+.4f" % v) if signed else ("%.4f" % v)


def render_md(result: dict) -> str:
	lay = result["layout"]
	recs = result["records"]
	lines = ["# Pool of Radiance item catalogue (hypothesis-layout decode)", "",
	         "Status: **HYPOTHESIS-LAYOUT**, `playable: false`. Every field is a CANDIDATE from "
	         "`item.ts`; nothing here is verified beyond the four FIND_ITEM anchors.", "",
	         "Records decoded: **%d** from ITEM1..8.DAX (%s). Suspect records: **%d**. "
	         "Block errors: **%d**." % (result["record_count"],
	                                    ", ".join("%s %d" % (f["file"], f["record_count"]) for f in result["files"]),
	                                    result["suspect_count"], len(result["errors"])), "",
	         "Layout: %s, record %d bytes. Source: %s" % (lay["id"], lay["record_size"], lay["source"]), "",
	         "## Field table (all candidates)", "",
	         "| field | offset | size | type | check | basis |", "|---|---:|---:|---|---|---|"]
	for f in lay["fields"]:
		lines.append("| %s | %d | %d | %s | %s | %s |" % (f["name"], f["offset"], f["size"], f["type"],
		             f["check"]["kind"], _cell(f["check"].get("basis", ""))))

	lines += ["", "## Errors", ""]
	if not result["errors"]:
		lines += ["None: every ITEM block is a positive multiple of 63 bytes.", ""]
	else:
		lines += ["| archive | toc | block | length | reason |", "|---|---:|---:|---:|---|"]
		for e in result["errors"]:
			lines.append("| %s | %d | %d | %d | %s |" % (e["archive"], e["toc_index"], e["block_id"],
			             e["length"], _cell(e["reason"])))
		lines.append("")

	lines += ["## Blocks", "", "| file | blocks | records | suspect |", "|---|---:|---:|---:|"]
	for f in result["files"]:
		lines.append("| %s | %d | %d | %d |" % (f["file"], f["block_count"], f["record_count"], f["suspect_count"]))
	lines.append("")

	lines += ["## Suspect records (kept in the catalogue; not treated as items)", ""]
	if not result["suspect_records"]:
		lines += ["None.", ""]
	else:
		lines += ["| archive | block | record | reasons |", "|---|---:|---:|---|"]
		for s in result["suspect_records"][:MD_ROW_LIMIT]:
			lines.append("| %s | %d | %d | %s |" % (s["archive"], s["block_id"], s["block_record_index"],
			             _cell("; ".join(s["reasons"]))))
		lines.append("")

	nu = result["name_uniqueness"]
	lines += ["## Name uniqueness", "",
	          "%d records carry %d distinct names (%d distinct among the non-suspect records)."
	          % (nu["records"], nu["distinct_names"], nu["distinct_names_excluding_suspects"]), ""]

	lines += ["## Anchors (documented FIND_ITEM identities; type at 46, name contains)", "",
	          "| type | name | documented location | records with type | with name | with both | both at |",
	          "|---:|---|---|---:|---:|---:|---|"]
	for a in result["anchors"]:
		lines.append("| %d | %s | %s | %d | %d | %d | %s |" % (
		    a["type"], _cell(a["name_contains"]), a["documented_location"], a["records_with_type"],
		    a["records_with_name"], a["records_with_both"], _cell(", ".join(a["both_at"]) or "none")))
	lines.append("")

	lines += ["## Plausibility (control = shuffled bytes, fixed seed)", "",
	          "| field | scored records | plausible | fraction | control fraction | separation | flags |",
	          "|---|---:|---:|---:|---:|---:|---|"]
	for r in result["plausibility"]:
		lines.append("| %s | %d | %s | %s | %s | %s | %s |" % (
		    r["field"], r["records"], r["plausible"] if r["plausible"] is not None else "n/a",
		    _fmt(r["fraction"]), _fmt(r["control"]["fraction"]), _fmt(r["separation"], signed=True),
		    _cell("; ".join(r["flags"]) or "-")))
	nc = result["negative_control"]
	lines += ["", "Negative control: %s, seed 0x%X, %d records." % (nc["method"], nc["seed"], nc["records"]), ""]

	lines += ["## Items (first %d of %d records; full data in items.json)" % (
	    min(MD_ROW_LIMIT, len(recs)), len(recs)), ""]
	if lay["id"] == ITEM_LAYOUT_CANDIDATE["id"]:
		lines += ["| archive | block | record | name | base type @42 | item type @46 | count @57 | suspect |",
		          "|---|---:|---:|---|---:|---:|---:|---|"]
		for r in recs[:MD_ROW_LIMIT]:
			f = r["fields"]
			lines.append("| %s | %d | %d | %s | %d | %d | %d | %s |" % (
			    r["archive"], r["block_id"], r["block_record_index"], _cell(f["name"]), f["base_type_id"],
			    f["item_type"], f["count"], "yes" if r["suspect"] else "no"))
	else:
		lines += ["Custom layout (--layout): fields shown as decoded, in layout order.", "",
		          "| archive | block | record | suspect | fields |", "|---|---:|---:|---|---|"]
		for r in recs[:MD_ROW_LIMIT]:
			kv = "; ".join("%s=%s" % (k, v) for k, v in r["fields"].items())
			lines.append("| %s | %d | %d | %s | %s |" % (r["archive"], r["block_id"],
			             r["block_record_index"], "yes" if r["suspect"] else "no", _cell(kv)))
	lines.append("")

	mon = result["mon_itm"]
	lines += ["## MON*ITM.DAX (record counts and first-byte distribution only)", "",
	          "| file | blocks | records | block errors |", "|---|---:|---:|---:|"]
	for f in mon["files"]:
		lines.append("| %s | %d | %d | %d |" % (f["file"], f["block_count"], f["record_count"],
		             sum(1 for b in f["blocks"] if b["error"])))
	lines += ["", "Records per block:", ""]
	for f in mon["files"]:
		lines.append("- %s: %s" % (f["file"], ", ".join("%d" % b["records"] for b in f["blocks"])))
	lines += ["", "First-byte distribution (all MON records): " + ", ".join(
	    "%s x%d" % (k, v) for k, v in mon["first_byte_distribution"].items()), ""]
	return "\n".join(lines)


def write_outputs(result: dict, out_dir: Path) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / "items.json").write_text(
	    json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
	(out_dir / "items.md").write_text(render_md(result), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
	parser = argparse.ArgumentParser(
	    description="Pool of Radiance ITEMn.DAX item catalogue (hypothesis layout; read only).")
	parser.add_argument("--install", required=True,
	                    help="Pool of Radiance install folder (or its POOLRAD subfolder)")
	parser.add_argument("--out", required=True, help="output folder; must have an ancestor named data")
	parser.add_argument("--layout", default=None,
	                    help="optional JSON field table overriding the item.ts candidate table")
	args = parser.parse_args(argv)
	try:
		result, out_dir = run(args.install, args.out, args.layout)
		write_outputs(result, out_dir)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("wrote %s and %s" % (out_dir / "items.json", out_dir / "items.md"))
	return 0


if __name__ == "__main__":
	sys.exit(main())
