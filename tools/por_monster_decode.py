#!/usr/bin/env python3
"""Pool of Radiance monster catalogue: a HYPOTHESIS-LAYOUT decoder, read only.

Status: HYPOTHESIS-LAYOUT DECODER. Every field is a CANDIDATE taken from the
GoldBox staging loader ``monster.ts`` (``POOL_LAYOUT``). Nothing is verified
against runtime evidence. ``playable: false``. Output is data for review, not
game content.

What it does (read only; the install is never written)
	* Reads ``MON1CHA.DAX`` .. ``MON8CHA.DAX`` from ``--install DIR`` (or its
	  ``POOLRAD`` subfolder) with ``tools/por_ecl.py`` (``parse_dax``, ``rle_decode``).
	* Refuses (named error) if any block is not exactly one record long. The
	  candidate layout is one 285-byte record per block; a block of another
	  length is never split or guessed at.
	* Decodes every candidate field of ``POOL_LAYOUT_CANDIDATE`` (copied from
	  ``monster.ts``; ``--layout FILE.json`` overrides the table) for every record.
	  Values are reported as decoded. A value that fails its check is recorded
	  with the reason; the value is never corrected.
	* Plausibility per field: min, max, distinct, and the fraction inside the
	  check range, next to the same numbers on a SHUFFLED CONTROL (every byte of
	  every record shuffled with a fixed seed, re-split at the record size). A
	  check the control also passes is reported as weak.
	* Cross-checks that do not depend on the layout being right: monster names
	  against the readable ECL payload text of the same-numbered ECL archive, and
	  four names seen on screen against the readable text catalogue. These are
	  consistency checks, not proof.
	* Writes ``OUTDIR/monsters.json`` (schema ``openua.por-monster-catalog`` v1,
	  no raw dump: every record carries its fields and the sha256 of its 285
	  bytes) and ``OUTDIR/monsters.md`` (monster table truncated to 60 rows with
	  the count printed). OUTDIR must have an ancestor folder named ``data``.

Refusals (exit 2, named message, nothing written): a missing install file, an
output folder with no ``data`` ancestor, an output folder inside or containing
the install folder, a DAX that does not parse, a block whose length is not the
record size, or a malformed ``--layout`` file.

Usage
	python tools/por_monster_decode.py --install "G:/Games/Pool of Radiance" \\
	    --out data/work/por-monsters/decode [--layout FILE.json] \\
	    [--text-catalog data/work/por-text/catalog.json]

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from pathlib import Path
from typing import Callable, Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
import por_ecl  # noqa: E402  (parse_dax, rle_decode, EclError)

REPO_ROOT = TOOLS_DIR.parent
DEFAULT_TEXT_CATALOG = REPO_ROOT / "data" / "work" / "por-text" / "catalog.json"

SCHEMA = "openua.por-monster-catalog"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS-LAYOUT"
SHUFFLE_SEED = 0x504F52  # "POR", same seed as tools/por_monster_layout_check.py
FLAG_FRACTION = 0.9      # a checked field under this fraction is flagged
WEAK_SEPARATION = 0.5    # fraction minus control fraction below this is flagged weak
MD_ROW_LIMIT = 60

FILES = ["MON%dCHA.DAX" % n for n in range(1, 9)]
ONSCREEN_NAMES = ["KOBOLD", "GOBLIN", "ORC", "BUGBEAR"]

STAGED = ("GoldBox:build/cok-recomp/staging/dos-audit-production-integration-luna-20261015-a/"
          "packages/engine/src/loaders/monster.ts")
POOL_SOURCE = STAGED + ":346-362 (POOL_LAYOUT)"

TRANSFORMS: dict[str, Callable[[int], int]] = {
	"none": lambda b: b,
	"invert60": lambda b: 60 - b,   # AC and THAC0 are stored as 60 - value (monster.ts TO_HIT_BASE)
	"and7": lambda b: b & 7,        # source footprint is byte & 7 (monster.ts decodeSourceFootprintSize)
}
FIELD_TYPES = ("pascal", "u8")
CHECK_KINDS = ("pascal_name", "ranges", "none")


class Refusal(Exception):
	"""A named refusal: missing input, unsafe output, a bad block, or a malformed layout."""


# ---------------------------------------------------------------------------
# The candidate field table, copied from monster.ts POOL_LAYOUT (lines 346-362)
# ---------------------------------------------------------------------------
CHECK_NAME = {"kind": "pascal_name", "max_len": 15,
	"basis": "monster.ts NAME_MAX = 15 (line 237) and readName (line 797): length byte, then up to 15 printable bytes"}
CHECK_ABILITY = {"kind": "ranges", "ranges": [[3, 25]],
	"basis": "analyst choice, not documented as a bound: AD&D 3..18, monsters exceed 18 (cok-monster-format.md: Ogre STR 19)"}
CHECK_THAC0 = {"kind": "ranges", "ranges": [[1, 21]],
	"basis": "analyst choice: THAC0 = 60 - byte; cok-monster-format.md observes 10..21 (goblin 21, red dragon 10)"}
CHECK_HP = {"kind": "ranges", "ranges": [[1, 200]],
	"basis": "analyst choice, loose ceiling: cok-monster-format.md observes 2..36 (hill giant 36); a weak check"}
CHECK_ICON = {"kind": "ranges", "ranges": [[1, 5], [129, 133]],
	"basis": "monster.ts decodeCombatSize comment (line 742 block): codes 1..5, plus 128 for large-even-if-1x1"}
CHECK_FOOTPRINT = {"kind": "ranges", "ranges": [[1, 5]],
	"basis": "monster.ts CCHFORM note: after byte & 7, 1=small 2=tall 3=wide 4=big 5=huge"}
CHECK_SAVE = {"kind": "ranges", "ranges": [[1, 20]],
	"basis": "analyst choice: AD&D 1e saving throws 1..20; cok-monster-format.md observes 7..20"}
CHECK_HD = {"kind": "ranges", "ranges": [[0, 20]],
	"basis": "layout-check bound 0..20 (tools/por_monster_layout_check.py); cok-monster-format.md observes 0..11"}
CHECK_DMG_DICE = {"kind": "ranges", "ranges": [[0, 10]],
	"basis": "analyst choice; cok-monster-format.md observes 1..3 dice (2d8, 2d4, 3d6)"}
CHECK_DMG_DIE = {"kind": "ranges", "ranges": [[0, 20], [100, 100]],
	"basis": "analyst choice: 0 = none, 2..12 and 20 as usual, 100 for percentile dice"}
CHECK_DMG_BONUS = {"kind": "ranges", "ranges": [[0, 20]],
	"basis": "analyst choice; Pool is read UNSIGNED (monster.ts POOL_LAYOUT has no signedDmgBonus); a stored negative reads 128+"}
CHECK_AC = {"kind": "ranges", "ranges": [[-10, 10]],
	"basis": "AC = 60 - byte (monster.ts TO_HIT_BASE); layout-check bound -10..10; cok-monster-format.md observes -1..8"}


def _field(name: str, offset: int, size: int, ftype: str, transform: str, check: dict,
           source: str, note: str = "") -> dict:
	f = {"name": name, "offset": offset, "size": size, "type": ftype, "transform": transform,
	     "check": check, "status": "candidate", "source": source}
	if note:
		f["note"] = note
	return f


_SAVE_NAMES = [
	("save_paralyze_poison_death", 109),
	("save_petrify_polymorph", 110),
	("save_rod_staff_wand", 111),
	("save_breath", 112),
	("save_spell", 113),
]
_ABILITY_NAMES = [("str", 16), ("int", 17), ("wis", 18), ("dex", 19), ("con", 20), ("cha", 21)]

POOL_LAYOUT_CANDIDATE = {
	"id": "pool-285-monster-ts-candidate",
	"record_size": 285,
	"source": POOL_SOURCE + "; name cap from NAME_MAX (line 237)",
	"status": "candidate",
	# Named in POOL_LAYOUT as null: the source says these are not located, so none is decoded.
	"absent_in_source": ["xp (null: 'not located yet')", "category (null)",
		"control_morale (null)"],
	"fields": (
		[_field("name", 0, 16, "pascal", "none", CHECK_NAME,
			POOL_SOURCE + " name via NAME_OFFSET=1 / readName; length byte at 0",
			"Pascal: length byte, then the name. Field size 16 = length byte + 15 characters.")]
		+ [_field(n, off, 1, "u8", "none", CHECK_ABILITY,
			POOL_SOURCE + " ability:16, abilityStride:1 (slot %d)" % (off - 16))
			for n, off in _ABILITY_NAMES]
		+ [_field("thac0", 45, 1, "u8", "invert60", CHECK_THAC0,
			POOL_SOURCE + " thac0:45 (inverted)")]
		+ [_field("hp", 50, 1, "u8", "none", CHECK_HP, POOL_SOURCE + " hp:50 (current hit points)")]
		+ [_field("icon_size", 108, 1, "u8", "none", CHECK_ICON,
			POOL_SOURCE + " iconSize:108 (combat icon; >1 = large)")]
		+ [_field("source_footprint", 108, 1, "u8", "and7", CHECK_FOOTPRINT,
			POOL_SOURCE + " coabSourceSize:108 (byte & 7)")]
		+ [_field(n, off, 1, "u8", "none", CHECK_SAVE,
			POOL_SOURCE + " saves:109 (save %d of 5)" % (off - 108))
			for n, off in _SAVE_NAMES]
		+ [_field("hit_dice", 115, 1, "u8", "none", CHECK_HD, POOL_SOURCE + " hitDice:115")]
		+ [_field("dmg_dice", 163, 1, "u8", "none", CHECK_DMG_DICE,
			POOL_SOURCE + " dmgNdice:163 (number of dice)"),
		   _field("dmg_die", 165, 1, "u8", "none", CHECK_DMG_DIE,
			POOL_SOURCE + " dmgDsize:165 (die size)"),
		   _field("dmg_bonus", 167, 1, "u8", "none", CHECK_DMG_BONUS,
			POOL_SOURCE + " dmgBonus:167 (unsigned in Pool)")]
		+ [_field("ac", 169, 1, "u8", "invert60", CHECK_AC, POOL_SOURCE + " ac:169 (inverted)")]
	),
}


# ---------------------------------------------------------------------------
# Layout table (candidate, or a --layout override)
# ---------------------------------------------------------------------------
def candidate_layout() -> dict:
	return json.loads(json.dumps(POOL_LAYOUT_CANDIDATE))


def _check_ranges(raw_ranges, name: str) -> list:
	if not isinstance(raw_ranges, list) or not raw_ranges:
		raise Refusal("layout field %s: ranges must be a non-empty list" % name)
	out = []
	for pair in raw_ranges:
		if (not isinstance(pair, list) or len(pair) != 2
				or not all(isinstance(x, int) and not isinstance(x, bool) for x in pair)
				or pair[0] > pair[1]):
			raise Refusal("layout field %s: each range must be [lo, hi] with lo <= hi" % name)
		out.append([pair[0], pair[1]])
	return out


def normalise_field(f: object, record_size: int, seen: set) -> dict:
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
	size = f.get("size", 1 if ftype == "u8" else 16)
	if not isinstance(size, int) or isinstance(size, bool) or size < (1 if ftype == "u8" else 2):
		raise Refusal("layout field %s: size is too small for type %s" % (name, ftype))
	if ftype == "u8" and size != 1:
		raise Refusal("layout field %s: type u8 has size 1" % name)
	if offset + size > record_size:
		raise Refusal("layout field %s runs past the record (offset %d + size %d > %d)"
		              % (name, offset, size, record_size))
	transform = f.get("transform", "none")
	if transform not in TRANSFORMS:
		raise Refusal("layout field %s: transform must be one of %s" % (name, ", ".join(TRANSFORMS)))
	if ftype == "pascal" and transform != "none":
		raise Refusal("layout field %s: a pascal field takes no transform" % name)
	check = f.get("check")
	if check is None:
		check = ({"kind": "pascal_name", "max_len": min(15, size - 1)} if ftype == "pascal"
		         else {"kind": "none"})
	if not isinstance(check, dict) or check.get("kind") not in CHECK_KINDS:
		raise Refusal("layout field %s: check.kind must be one of %s" % (name, ", ".join(CHECK_KINDS)))
	if check["kind"] == "pascal_name":
		if ftype != "pascal":
			raise Refusal("layout field %s: pascal_name check needs a pascal field" % name)
		ml = check.get("max_len", size - 1)
		if not isinstance(ml, int) or isinstance(ml, bool) or not 1 <= ml <= size - 1:
			raise Refusal("layout field %s: max_len must be 1..%d" % (name, size - 1))
		check = {"kind": "pascal_name", "max_len": ml, "basis": str(check.get("basis", ""))}
	elif check["kind"] == "ranges":
		if ftype != "u8":
			raise Refusal("layout field %s: ranges check needs a u8 field" % name)
		check = {"kind": "ranges", "ranges": _check_ranges(check.get("ranges"), name),
		         "basis": str(check.get("basis", ""))}
	else:
		check = {"kind": "none", "basis": str(check.get("basis", ""))}
	return {"name": name, "offset": offset, "size": size, "type": ftype, "transform": transform,
	        "check": check, "status": "candidate", "source": str(f.get("source", "--layout override")),
	        **({"note": str(f["note"])} if "note" in f else {})}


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
	fields = [normalise_field(f, size, seen) for f in fields_raw]
	return {"id": "custom-" + p.name, "record_size": size,
	        "source": "--layout " + p.name + (" (" + str(raw["source"]) + ")" if "source" in raw else ""),
	        "status": "candidate", "absent_in_source": [], "fields": fields}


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


def load_dax(path: Path, record_size: int) -> tuple[str, list[tuple[int, int, bytes]]]:
	"""Decode every block with por_ecl (read only). Returns (file sha256, [(toc_index, block_id, raw)])."""
	data = path.read_bytes()
	try:
		entries, base = por_ecl.parse_dax(data)
		blocks = []
		for e in entries:
			start = base + e.data_offset
			raw = por_ecl.rle_decode(data[start:start + e.comp_size], e.raw_size)
			if len(raw) != record_size:
				raise Refusal("%s block %d (TOC index %d) is %d bytes; the layout record size is %d"
				              % (path.name, e.block_id, e.index, len(raw), record_size))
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


def load_text_catalog(path: Optional[Path]) -> Optional[dict]:
	if path is None or not path.is_file():
		return None
	try:
		return json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("text catalogue unreadable or not JSON: %s" % exc)


# ---------------------------------------------------------------------------
# Decoding and checks
# ---------------------------------------------------------------------------
def _escape(b: bytes) -> str:
	return "".join(chr(x) if 0x20 <= x <= 0x7E else "\\x%02x" % x for x in b)


def _ranges_text(ranges: list) -> str:
	return " or ".join("%d..%d" % (lo, hi) for lo, hi in ranges)


def evaluate_field(field: dict, rec: bytes) -> dict:
	"""Decode one field of one record. Returns value, numeric summary value, ok, reason."""
	off, size = field["offset"], field["size"]
	raw = rec[off:off + size]
	check = field["check"]
	if field["type"] == "pascal":
		length = raw[0]
		maxlen = check["max_len"] if check["kind"] == "pascal_name" else size - 1
		body = raw[1:1 + min(length, maxlen)]
		reasons = []
		if check["kind"] == "pascal_name":
			if length == 0:
				reasons.append("length byte 0 (empty name)")
			elif length > maxlen:
				reasons.append("length byte %d exceeds %d" % (length, maxlen))
			bad = [i for i, x in enumerate(body) if not 0x20 <= x <= 0x7E]
			if bad:
				reasons.append("non-printable byte 0x%02x at name position %d" % (body[bad[0]], bad[0]))
		return {"value": _escape(body), "numeric": length, "ok": not reasons,
		        "reason": "; ".join(reasons) or None}
	v = TRANSFORMS[field["transform"]](raw[0])
	if check["kind"] == "none":
		return {"value": v, "numeric": v, "ok": True, "reason": None}
	ok = any(lo <= v <= hi for lo, hi in check["ranges"])
	return {"value": v, "numeric": v, "ok": ok,
	        "reason": None if ok else "value %d outside %s" % (v, _ranges_text(check["ranges"]))}


def decode_record(layout: dict, rec: bytes, archive: str, toc_index: int, block_id: int,
                  index: int) -> dict:
	fields: dict = {}
	failed: list = []
	for f in layout["fields"]:
		ev = evaluate_field(f, rec)
		fields[f["name"]] = ev["value"]
		if not ev["ok"]:
			failed.append({"field": f["name"], "reason": ev["reason"]})
	return {"archive": archive, "toc_index": toc_index, "block_id": block_id, "index": index,
	        "fields": fields, "raw_sha256": hashlib.sha256(rec).hexdigest(),
	        "failed_checks": failed}


def shuffled_records(records: list[bytes], size: int) -> list[bytes]:
	"""Negative control: every byte of every record shuffled (fixed seed), re-split at size."""
	pool = list(b"".join(records))
	random.Random(SHUFFLE_SEED).shuffle(pool)
	blob = bytes(pool)
	return [blob[i:i + size] for i in range(0, len(blob), size)]


def _domain(field: dict) -> Optional[tuple[int, int]]:
	if field["type"] != "u8":
		return None
	t = TRANSFORMS[field["transform"]]
	a, b = t(0), t(255)
	return min(a, b), max(a, b)


def plausibility(layout: dict, records: list[bytes], control: list[bytes]) -> list[dict]:
	rows = []
	for f in layout["fields"]:
		evs = [evaluate_field(f, r) for r in records]
		cevs = [evaluate_field(f, r) for r in control]
		nums = [e["numeric"] for e in evs]
		cnums = [e["numeric"] for e in cevs]
		checked = f["check"]["kind"] != "none"
		row = {
			"field": f["name"], "offset": f["offset"], "size": f["size"], "type": f["type"],
			"transform": f["transform"], "check": f["check"]["kind"],
			"check_ranges": f["check"].get("ranges") if f["check"]["kind"] == "ranges"
			else ({"max_len": f["check"]["max_len"]} if f["check"]["kind"] == "pascal_name" else None),
			"basis": f["check"].get("basis", ""),
			"records": len(evs), "min": min(nums) if nums else None,
			"max": max(nums) if nums else None, "distinct": len(set(nums)),
			"in_range": None, "fraction": None,
			"control": {"min": min(cnums) if cnums else None, "max": max(cnums) if cnums else None,
			            "distinct": len(set(cnums)), "in_range": None, "fraction": None},
			"separation": None, "flags": [],
		}
		if checked and evs:
			ok = sum(1 for e in evs if e["ok"])
			cok = sum(1 for e in cevs if e["ok"])
			row["in_range"] = ok
			row["fraction"] = round(ok / len(evs), 4)
			row["control"]["in_range"] = cok
			row["control"]["fraction"] = round(cok / len(cevs), 4) if cevs else None
			row["separation"] = round(row["fraction"] - row["control"]["fraction"], 4)
			if row["fraction"] < FLAG_FRACTION:
				row["flags"].append("under %d%% plausible (%d of %d)"
				                    % (round(FLAG_FRACTION * 100), ok, len(evs)))
			if row["separation"] < WEAK_SEPARATION:
				row["flags"].append("weak: shuffled control passes %.4f, separation %+.4f"
				                    % (row["control"]["fraction"], row["separation"]))
			dom = _domain(f)
			if dom and f["check"]["kind"] == "ranges":
				for lo, hi in f["check"]["ranges"]:
					if lo < dom[0] or hi > dom[1]:
						row["flags"].append("check range %d..%d exceeds the value domain %d..%d"
						                    % (lo, hi, dom[0], dom[1]))
			if f["type"] == "pascal":
				bad = sum(1 for e in evs if e["reason"] and "non-printable" in e["reason"])
				if bad:
					row["flags"].append("%d names contain non-printable bytes" % bad)
		elif not checked:
			row["flags"].append("not range-checked (listed, not scored)")
		rows.append(row)
	return rows


# ---------------------------------------------------------------------------
# Cross-checks (consistency only)
# ---------------------------------------------------------------------------
def _word_in(term: str, texts: list[str]) -> bool:
	pat = re.compile(r"(?<![A-Z])" + re.escape(term) + r"(?![A-Z])")
	return any(pat.search(t) for t in texts)


def _word_or_plural_in(term: str, texts: list[str]) -> bool:
	return any(_word_in(form, texts) for form in (term, term + "S", term + "ES"))


def cross_checks(records: list[dict], name_field: Optional[str], catalog: Optional[dict],
                 catalog_note: str) -> dict:
	out: dict = {"catalogue": catalog_note}
	if catalog is None:
		out["status"] = "skipped"
		out["note"] = "readable text catalogue absent (data/work/por-text/catalog.json); run tools/por_ecl_text_catalog.py"
		return out
	if name_field is None:
		out["status"] = "skipped"
		out["note"] = "layout has no pascal field named name; no names to cross-check"
		return out
	readable: dict[str, list[str]] = {}
	for p in catalog.get("payloads", []):
		if p.get("class") == "readable" and isinstance(p.get("text"), str):
			readable.setdefault(p["archive"], []).append(p["text"].upper())
	out["status"] = "ok"
	out["readable_payloads_per_archive"] = {k: len(v) for k, v in sorted(readable.items())}

	per_file: dict[str, dict] = {}
	totals = {"names": 0, "full_name": 0, "plural": 0, "first_word_only": 0, "unmatched": 0}
	for n, fname in enumerate(FILES, start=1):
		archive = "ECL%d.DAX" % n
		texts = readable.get(archive, [])
		recs = [r for r in records if r["archive"] == fname]
		c = {"archive": archive, "names": len(recs), "full_name": 0, "plural": 0,
		     "first_word_only": 0, "unmatched": 0, "unmatched_names": []}
		for r in recs:
			name = str(r["fields"][name_field]).upper().strip()
			words = name.split()
			first = words[0] if words else ""
			if name and _word_in(name, texts):
				c["full_name"] += 1
			elif name and (_word_in(name + "S", texts) or _word_in(name + "ES", texts)):
				c["plural"] += 1
			elif first and (_word_in(first, texts) or _word_in(first + "S", texts)
			                or _word_in(first + "ES", texts)):
				c["first_word_only"] += 1
			else:
				c["unmatched"] += 1
				c["unmatched_names"].append(name)
		c["unmatched_names"] = c["unmatched_names"][:MD_ROW_LIMIT]
		per_file[fname] = c
		totals["names"] += c["names"]
		for k in ("full_name", "plural", "first_word_only", "unmatched"):
			totals[k] += c[k]
	out["per_file"] = per_file
	out["totals"] = totals
	out["method"] = ("a name matches when, as a whole word in an uppercased readable payload of the "
	                 "same-numbered ECL archive, it appears as NAME, NAMES or NAMEES; failing that, "
	                 "its first word (same forms). Checked in that order; counts are exclusive.")

	seen = []
	for term in ONSCREEN_NAMES:
		hits = sorted({p["archive"] for p in catalog.get("payloads", [])
		               if p.get("class") == "readable" and isinstance(p.get("text"), str)
		               and _word_or_plural_in(term, [p["text"].upper()])})
		mon = sorted({(r["archive"], str(r["fields"][name_field]))
		              for r in records if re.search(r"(^|\s)" + re.escape(term) + r"(\s|$)",
		                                             str(r["fields"][name_field]).upper())})
		seen.append({"term": term, "in_readable_text_archives": hits,
		             "in_monster_names": [{"archive": a, "name": nm} for a, nm in mon],
		             "consistent": bool(hits) and bool(mon)})
	out["onscreen_names"] = seen
	return out


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------
def run(install: str, out: str, layout_path: Optional[str] = None,
        text_catalog: Optional[str] = None) -> tuple[dict, Path]:
	folder, rel = resolve_install(install)
	out_dir = validate_out(folder, out)
	layout = load_layout(layout_path) if layout_path else candidate_layout()
	size = layout["record_size"]

	file_reports = []
	records: list[dict] = []
	raws: list[bytes] = []
	for fname in FILES:
		sha, blocks = load_dax(folder / fname, size)
		file_reports.append({"file": fname, "sha256": sha, "block_count": len(blocks),
		                     "block_ids": [bid for _, bid, _ in blocks]})
		for toc, bid, raw in blocks:
			# index: record number across the whole catalogue, in file then TOC order
			records.append(decode_record(layout, raw, fname, toc, bid, len(records)))
			raws.append(raw)

	control = shuffled_records(raws, size)
	plaus = plausibility(layout, raws, control)
	name_field = next((f["name"] for f in layout["fields"]
	                   if f["type"] == "pascal" and f["name"] == "name"), None)
	cat_path = Path(text_catalog) if text_catalog else DEFAULT_TEXT_CATALOG
	catalog = load_text_catalog(cat_path)
	catalog_note = ("present: " + cat_path.name + " sha256 "
	                + hashlib.sha256(cat_path.read_bytes()).hexdigest()) if catalog else \
		"absent"
	cross = cross_checks(records, name_field, catalog, catalog_note)

	failed_records = [r for r in records if r["failed_checks"]]
	result = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION,
		"status": STATUS, "playable": False,
		"install_subfolder": rel,
		"layout": {k: layout[k] for k in ("id", "record_size", "source", "status",
		                                  "absent_in_source")}
		| {"fields": layout["fields"]},
		"files": file_reports,
		"record_count": len(records),
		"records": records,
		"plausibility": plaus,
		"negative_control": {"method": "every byte of every decoded record shuffled (fixed seed), "
		                     "re-split at the record size; the same checks applied",
		                     "seed": SHUFFLE_SEED, "records": len(control)},
		"records_with_failed_checks": len(failed_records),
		"cross_checks": cross,
		"notes": [
			"Every field is a candidate from monster.ts POOL_LAYOUT; none is verified.",
			"Values that fail a check are reported, not corrected.",
			"The shuffled control shows how often a check passes on random bytes; a check the "
			"control also passes is weak evidence.",
		],
	}
	return result, out_dir


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------
def _fmt(v: Optional[float], signed: bool = False) -> str:
	if v is None:
		return "n/a"
	return ("%+.4f" % v) if signed else ("%.4f" % v)


def _cell(v: object) -> str:
	return str(v).replace("|", "\\|")


def render_md(result: dict) -> str:
	lay = result["layout"]
	lines = ["# Pool of Radiance monster catalogue (hypothesis-layout decode)", "",
	         "Status: **HYPOTHESIS-LAYOUT**, `playable: false`. Every field is a CANDIDATE from "
	         "`monster.ts` POOL_LAYOUT; nothing here is verified against runtime evidence.", "",
	         "Records decoded: **%d** across %d files (%s). Records with a failed check: **%d**."
	         % (result["record_count"], len(result["files"]),
	            ", ".join("%s %d" % (f["file"], f["block_count"]) for f in result["files"]),
	            result["records_with_failed_checks"]), "",
	         "Layout: %s, record %d bytes. Source: %s" % (lay["id"], lay["record_size"], lay["source"]), "",
	         "Not decoded (absent in source): %s." % ("; ".join(lay["absent_in_source"]) or "none"), "",
	         "## Field table (all candidates)", "",
	         "| field | offset | size | type | transform | check | basis |",
	         "|---|---:|---:|---|---|---|---|"]
	for f in lay["fields"]:
		lines.append("| %s | %d | %d | %s | %s | %s | %s |" % (
		    f["name"], f["offset"], f["size"], f["type"], f["transform"], f["check"]["kind"],
		    _cell(f["check"].get("basis", ""))))
	lines += ["", "## Plausibility per field (checked fields; control = shuffled bytes, fixed seed)", "",
	          "| field | records | min | max | distinct | in range | fraction | control min | control max | "
	          "control distinct | control fraction | separation | flags |",
	          "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|"]
	for r in result["plausibility"]:
		c = r["control"]
		flags = "; ".join(r["flags"]) or "-"
		lines.append("| %s | %d | %s | %s | %d | %s | %s | %s | %s | %d | %s | %s | %s |" % (
		    r["field"], r["records"], r["min"], r["max"], r["distinct"],
		    r["in_range"] if r["in_range"] is not None else "n/a", _fmt(r["fraction"]),
		    c["min"], c["max"], c["distinct"], _fmt(c["fraction"]),
		    _fmt(r["separation"], signed=True), _cell(flags)))
	lines += ["", "Negative control: %s, seed 0x%X, %d records." % (
	    result["negative_control"]["method"], result["negative_control"]["seed"],
	    result["negative_control"]["records"]), ""]

	failed = [r for r in result["records"] if r["failed_checks"]]
	lines += ["## Records with a failed check (reasons; values not corrected)", ""]
	if not failed:
		lines += ["None.", ""]
	else:
		lines += ["| archive | block | name | failed checks |", "|---|---:|---|---|"]
		for r in failed[:MD_ROW_LIMIT]:
			why = "; ".join("%s: %s" % (x["field"], x["reason"]) for x in r["failed_checks"])
			lines.append("| %s | %d | %s | %s |" % (r["archive"], r["block_id"],
			             _cell(r["fields"].get("name", "-")), _cell(why)))
		if len(failed) > MD_ROW_LIMIT:
			lines += ["", "First %d of %d records with a failed check shown; full list in monsters.json."
			          % (MD_ROW_LIMIT, len(failed))]
		lines.append("")

	cc = result["cross_checks"]
	lines += ["## Cross-checks (consistency only)", "", "Text catalogue: %s" % cc["catalogue"], ""]
	if cc["status"] != "ok":
		lines += ["Skipped: %s" % cc["note"], ""]
	else:
		lines += ["| archive | names | full name | plural | first word only | unmatched |",
		          "|---|---:|---:|---:|---:|---:|"]
		for fname in FILES:
			c = cc["per_file"][fname]
			lines.append("| %s | %d | %d | %d | %d | %d |" % (c["archive"], c["names"], c["full_name"],
			             c["plural"], c["first_word_only"], c["unmatched"]))
		t = cc["totals"]
		lines += ["", "Totals: %d names; %d full name, %d plural, %d first word only, %d unmatched."
		          % (t["names"], t["full_name"], t["plural"], t["first_word_only"], t["unmatched"]),
		          "", "On-screen names (readable text vs MON names):", "",
		          "| term | in readable text (archives) | in MON names | consistent |",
		          "|---|---|---|---|"]
		for s in cc["onscreen_names"]:
			mon = ", ".join("%s %s" % (m["archive"], m["name"]) for m in s["in_monster_names"]) or "none"
			lines.append("| %s | %s | %s | %s |" % (s["term"], ", ".join(s["in_readable_text_archives"])
			             or "none", _cell(mon), "yes" if s["consistent"] else "no"))
		lines.append("")

	recs = result["records"]
	lines += ["## Monster table", "",
	          "Showing the first %d of %d records. Full data in monsters.json."
	          % (min(MD_ROW_LIMIT, len(recs)), len(recs)), "",
	          "| archive | block | name | hp | hd | ac | thac0 | icon | footprint | saves | "
	          "STR/INT/WIS/DEX/CON/CHA | damage |",
	          "|---|---:|---|---:|---:|---:|---:|---:|---:|---|---|---|"]

	def g(fields: dict, k: str) -> str:
		return str(fields[k]) if k in fields else "-"

	for r in recs[:MD_ROW_LIMIT]:
		f = r["fields"]
		saves = "/".join(g(f, k) for k in ("save_paralyze_poison_death", "save_petrify_polymorph",
		                                   "save_rod_staff_wand", "save_breath", "save_spell"))
		abil = "/".join(g(f, k) for k in ("str", "int", "wis", "dex", "con", "cha"))
		if "dmg_dice" in f and "dmg_die" in f and "dmg_bonus" in f:
			dmg = "%sd%s+%s" % (f["dmg_dice"], f["dmg_die"], f["dmg_bonus"])
		else:
			dmg = "-"
		lines.append("| %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
		    r["archive"], r["block_id"], _cell(g(f, "name")), g(f, "hp"), g(f, "hit_dice"),
		    g(f, "ac"), g(f, "thac0"), g(f, "icon_size"), g(f, "source_footprint"),
		    saves, abil, dmg))
	lines.append("")
	return "\n".join(lines)


def write_outputs(result: dict, out_dir: Path) -> None:
	out_dir.mkdir(parents=True, exist_ok=True)
	(out_dir / "monsters.json").write_text(
	    json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
	(out_dir / "monsters.md").write_text(render_md(result), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
	parser = argparse.ArgumentParser(
	    description="Pool of Radiance MONnCHA.DAX monster catalogue (hypothesis layout; read only).")
	parser.add_argument("--install", required=True,
	                    help="Pool of Radiance install folder (or its POOLRAD subfolder)")
	parser.add_argument("--out", required=True, help="output folder; must have an ancestor named data")
	parser.add_argument("--layout", default=None,
	                    help="optional JSON field table overriding the monster.ts candidate table")
	parser.add_argument("--text-catalog", default=None,
	                    help="readable text catalogue (default data/work/por-text/catalog.json)")
	args = parser.parse_args(argv)
	try:
		result, out_dir = run(args.install, args.out, args.layout, args.text_catalog)
		write_outputs(result, out_dir)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return 2
	print("wrote %s and %s" % (out_dir / "monsters.json", out_dir / "monsters.md"))
	return 0


if __name__ == "__main__":
	sys.exit(main())
