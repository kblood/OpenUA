#!/usr/bin/env python3
"""Pool of Radiance observed text -> FRUA message events, area 2 block 20 (Tier A).

Status: OBSERVED-TEXT EVENT GENERATOR (area 2 block 20, Tier A; playable: false).
It builds one FRUA design folder for GEO2.DAX block 20 with (a) the Tier A design
that tools/por_to_frua.py writes, and (b) one message event per observed plane-2
value that has exactly one specific string and at least one same-block ok walk.
Each GEO2/20 cell that holds such a value is hooked to that value's event.

Nothing here runs OpenUA or the 68k engine, loads the design, or shows that any
message appears in play. `tier-a: pass` means the structural checks passed on the
written bytes, and nothing more. Tier C (OpenUA on real data, or the DOSBox-X
comparison) is `not-run`.

The link "this plane-2 value in this cell shows this string" is an OBSERVATION
from live probes (data/work/por-text runs, read through tools/por_text_gate.py and
tools/por_observed_text_table.py). It is NOT a decoded ECL trigger. How an event
id maps to ECL code is NOT established. Every event is labelled `observed-only`
in the sidecar JSON and in the report.

Inputs
  --install DIR    the Pool of Radiance folder (or its POOLRAD subfolder). Read only.
  --table FILE     the observed-text table JSON (schema openua.por-observed-text-table,
                   from tools/por_observed_text_table.py). Default:
                   data/work/por-observed-text-table/observed-text-table.json
  --screen-class FILE  optional. An openua.por-observed-screen-class JSON (from
                   tools/por_observed_screen_class.py; anything else is refused by name).
                   Default: none. With it each event gains a `screen_class` (per-class
                   counts from the JSON, starts_combat_observed, menu_or_encounter_observed;
                   null when the value is not in the JSON) and the report gains a loss-report
                   line per combat/menu value. Labelling only: the events, hooks and checks
                   are the same with or without it.
  --pictures FILE  optional. An openua.por-event-picture-match JSON (from
                   tools/por_event_picture_match.py; anything else is refused by name).
                   Default: none. With it each event gains an `observed_picture` (the
                   picture family, block id, match score and shot count of its plane-2
                   value; null when the value is not in the JSON or has no picture; a
                   conflict lists its candidates) and the report gains one loss-report line
                   per event with a picture. A hint only: the FRUA picture binding of an
                   event is not converted. The events, hooks and checks are the same with or
                   without it.
  --out DIR        new or empty folder inside a folder named `data`, not inside the
                   install. Written: OUT/base/ (the tools/por_to_frua.py design, as
                   called), OUT/POR2B20.DSN/ (the design with the events),
                   OUT/observed-events.json and OUT/observed-events.md.

Rules (the table's own rules, read from the table JSON)
  specific string   a gate string whose generic_prompt flag is false. The PRESS
                    prompt and the "(WHAT DO YOU DO?)" fragment are generic.
  convert           exactly one distinct specific string, and at least one ok walk
                    in the same block (GEO2/20).
  not converted     generic-only (only generic strings), no ok cell, or conflict
                    (two or more distinct specific strings in the value's cells).
  thin              fewer than 3 specific-string ok walks. Kept, and flagged.

Placement (reused, not re-derived)
  The base design is tools/por_to_frua.generate, unchanged. A cell is placed as
  tools/por_text_event does: PoR cell (x, y) -> FRUA cell (col=y, row=x). The
  placement is the one-route transpose fit, NOT independently validated.

Event and string writers (reused from tools/por_text_event, unchanged)
  por_text_event.fit_text         the STRG text as stored (case fold, no truncation here)
  por_text_event.build_geo_bytes  one string, one message event, one cell hook, per call
  por_text_event.read_payload     the string decoded from ECL2.DAX block 20 (install)
  geo.Geo.strg_write, set_message, set_cell  (called through build_geo_bytes)

Sharing (--sharing, default shared)
  shared     one message event per converted value; every cell of that value is
             hooked to it. This is the original design and its outputs are unchanged.
  per-cell   one message event per hooked cell. The events of one value point at the
             same STRG text id (the string is written once per value). Cells are taken
             in a deterministic order: values ascending, then each value's cells in
             row-major order by (y, x) (PoR coordinates). Only the first 100 cells
             (the ENCR slots) get an event; every later eligible cell is left unhooked
             and reported under the reason `event cap` in the loss report.

Start (--start X,Y,F, optional; default unbound, as before)
  Passed to tools/por_to_frua.generate, which validates and builds it (the same
  check_start and build_area as the Tier A handoff design). With it the sidecar's
  base_design.start is [X, Y, F], base_design.start_cell records the plane-2 value there and
  whether an event hooks it, and the checks gain start-readback (GEO entry 0 and GAME001 as
  written) and base-start-readback (the base design's own check, carried). A start cell that
  an event hooks is refused (its text would show on placement) unless --allow-hooked-start is
  given; the choice is recorded in the sidecar. --allow-hooked-start needs --start.

Limits (STRG 400 slots and 6,762 body bytes; 254 packed bytes per string, i.e. 337
characters; ENCR 100 events). If a value does not fit, the values in observed-value
order from that one on are NOT converted, and the report names each one. Nothing is
truncated to make a value fit.

Outputs (deterministic: no timestamps, no absolute paths)
  OUT/observed-events.json   schema openua.por-observed-events (sidecar, labels)
  OUT/observed-events.md     the loss report and the checks

Exit codes
  0  tier-a: pass
  1  tier-a: fail (outputs are written; the failing checks are named)
  2  refusal: named error (the table or install does not match, or the out folder)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_dsn_load_smoke as pls  # noqa: E402
import por_game001 as pg  # noqa: E402
import por_map as pm  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import por_text_event as pte  # noqa: E402
import por_to_frua as pf  # noqa: E402
import gfx_pic_binding as gpb  # noqa: E402
from geo import MAX_EVENTS, STRG_BODY_CAP, STRG_MAX_STR, Geo, GeoError, art_byte_for_picture  # noqa: E402

SCHEMA = "openua.por-observed-events"
SCHEMA_VERSION = 1
TOOL = "tools/por_observed_events.py"
STATUS = "OBSERVED-TEXT EVENT GENERATOR (area 2 block 20, Tier A; playable: false)"
TABLE_SCHEMA = "openua.por-observed-text-table"
AREA = 2
BLOCK = 20
BLOCK_KEY = "GEO2.DAX/20"
THIN_BELOW = 3
LABEL = "observed-only"
EVENT_TYPE_NAME = "Message / Text"
BASE_DIR = "base"
OUT_JSON = "observed-events.json"
OUT_MD = "observed-events.md"
PASS = "pass"
FAIL = "fail"
TIER_C = "not-run"
REPO = Path(__file__).resolve().parent.parent
DEFAULT_TABLE = REPO / "data" / "work" / "por-observed-text-table" / "observed-text-table.json"
INSTALL_LABEL = "Pool of Radiance (POOLRAD)"
SCREEN_SCHEMA = "openua.por-observed-screen-class"
SCREEN_SCHEMA_VERSION = 1
SCREEN_TOOL = "tools/por_observed_screen_class.py"
SCREEN_LABEL = "hypothesis"
SCREEN_CLASSES = ("message", "menu", "combat", "map-view", "other")
LOSS_SCREEN = ("observed screen includes a combat/menu: the converted message is only the "
			   "first screen; the engine behaviour of this value is not converted")
PICTURE_SCHEMA = "openua.por-event-picture-match"
PICTURE_SCHEMA_VERSION = 1
PICTURE_TOOL = "tools/por_event_picture_match.py"
PICTURE_LABEL = "hypothesis"
LOSS_PICTURE = "FRUA picture binding of the event is not converted (hint only)"

R_GENERIC = "generic-only"
R_NO_OK = "no ok cell"
R_CONFLICT = "conflict"
R_NOT_IN_TABLE = "not in table"
R_SIZE = "size"
R_DECODE = "decode"
R_CAP = "event cap"

SHARED = "shared"
PER_CELL = "per-cell"
SHARING_MODES = (SHARED, PER_CELL)

OBSERVATION = (
	"The link 'this plane-2 value in this GEO2/20 cell shows this string' is an OBSERVATION "
	"from live probes (data/work/por-text runs, joined through the text gate and "
	"tools/por_observed_text_table.py). It is NOT a decoded ECL trigger. The cell hook is "
	"this tool's placement: every cell that holds a converted value is hooked to that "
	"value's event. How an event id maps to ECL code is NOT established. Nothing here was "
	"loaded or run by OpenUA, and no emulator was used."
)

OBSERVATION_PER_CELL = (
	"The link 'this plane-2 value in this GEO2/20 cell shows this string' is an OBSERVATION "
	"from live probes (data/work/por-text runs, joined through the text gate and "
	"tools/por_observed_text_table.py). It is NOT a decoded ECL trigger. The cell hook is "
	"this tool's placement: in per-cell mode every hooked cell has its own message event, "
	"and the events of one value share one string. How an event id maps to ECL code is NOT "
	"established. Nothing here was loaded or run by OpenUA, and no emulator was used."
)

LIMITATIONS_PER_CELL = [
	"Per-cell sharing: each hooked cell has its own event, so no event is shared. Whether "
	"the engine treats one event per cell the same way as a shared event is not established "
	"either. Cells past the 100-event cap are not hooked at all (see the loss report).",
]

LIMITATIONS = [
	"Nothing was loaded or run by OpenUA. The checks are loader-equivalent host readings of "
	"the written bytes (tools/por_dsn_load_smoke.py) and a read-back through tools/geo.py. "
	"A pass does not show that any message appears in play.",
	"Every event is observed-only: the value-to-string pair is an observation. The event id "
	"to ECL code mapping is NOT established, so no event is tied to the script that uses it.",
	"Every hooked cell is hooked by its plane-2 value alone. Cells with that value that were "
	"never walked (the table's walk counts are fewer than the cell counts for some values) "
	"are hooked by inference.",
	"The cell placement (PoR (x, y) -> FRUA (col=y, row=x)) is the unvalidated transpose fit.",
	"Strings are the install's 6-bit zero-skip decode of ECL2.DAX block 20, matched exactly to "
	"the table. The codec is verified only for this block.",
	"The event uses the default condition (always) and fires on every entry (once_only is "
	"false), which the original may not do.",
	"No string is truncated. A string over the FRUA limit is reported under strings_not_fitted.",
	"Thin events (fewer than 3 specific-string ok walks) are kept and flagged, not removed.",
	"Tier C is not-run: nothing here shows OpenUA shows these messages on the cells.",
]

LIMITATIONS_START = [
	"Start cell (--start): the design binds the start through tools/por_to_frua, as its "
	"Tier A design does. The start is the caller's choice, not the install's. Whether the "
	"engine places the party on a hooked start cell and fires its text there is not "
	"established (docs/por-frua-event-hook.md, U2); the start cell is refused when hooked "
	"unless --allow-hooked-start is given.",
]

NOT_ESTABLISHED = [
	"How an event id maps to ECL code (N1 in docs/por-event-conversion-options.md).",
	"Whether an OpenUA design runs a message event on entry (N8; Tier C).",
	"Whether the text depends on state beyond the cell (N4), or on re-entry and facing (N5).",
	"Whether the cell placement (PoR (x, y) -> FRUA (col=y, row=x)) is the right one.",
]


class Refusal(Exception):
	"""A named refusal: the inputs cannot be used, and nothing is written."""


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# The observed-text table (read only)
# --------------------------------------------------------------------------

def load_table(path: Path) -> tuple[dict, dict]:
	"""Return (the whole table document, its GEO2.DAX/20 block). Refuses any other."""
	try:
		raw = Path(path).read_bytes()
		doc = json.loads(raw.decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--table cannot be read as JSON: %s" % exc)
	if not isinstance(doc, dict) or doc.get("schema") != TABLE_SCHEMA:
		raise Refusal("--table is not a %s document" % TABLE_SCHEMA)
	block = (doc.get("blocks") or {}).get(BLOCK_KEY)
	if not isinstance(block, dict) or not isinstance(block.get("values"), list):
		raise Refusal("--table has no %s block" % BLOCK_KEY)
	doc["_sha256"] = _sha(raw)
	return doc, block


def specific_strings(entry: dict) -> list[str]:
	"""Distinct non-generic strings of a table value, in table order."""
	out: list[str] = []
	for s in entry.get("strings", []):
		if not s.get("generic_prompt") and s.get("text") not in out:
			out.append(s["text"])
	return out


def generic_strings(entry: dict) -> list[str]:
	return [s["text"] for s in entry.get("strings", []) if s.get("generic_prompt")]


def classify(entry: Optional[dict]) -> dict:
	"""Decide one value: convert (with its one specific string), or a named reason."""
	if entry is None:
		return {"decision": R_NOT_IN_TABLE}
	if int(entry.get("ok_cells", 0)) < 1:
		return {"decision": R_NO_OK}
	spec = specific_strings(entry)
	if not spec:
		return {"decision": R_GENERIC}
	if len(spec) > 1:
		return {"decision": R_CONFLICT, "strings": spec}
	walks = int(entry.get("specific_cells", 0))
	return {"decision": "convert", "text": spec[0], "thin": walks < THIN_BELOW,
			"specific_walks": walks, "ok_walks": int(entry.get("ok_cells", 0))}


# --------------------------------------------------------------------------
# The observed screen class (--screen-class, optional; labelling only)
# --------------------------------------------------------------------------

def load_screen_class(path: Path) -> dict:
	"""Read and validate an openua.por-observed-screen-class JSON (read only). Returns
	{"sha256", "label", "values": {value: entry}}. Refuses anything else, by name."""
	try:
		raw = Path(path).read_bytes()
		doc = json.loads(raw.decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--screen-class cannot be read as JSON: %s" % exc)
	if not isinstance(doc, dict) or doc.get("schema") != SCREEN_SCHEMA:
		raise Refusal("--screen-class is not a %s document" % SCREEN_SCHEMA)
	if doc.get("tool") != SCREEN_TOOL:
		raise Refusal("--screen-class was not written by %s" % SCREEN_TOOL)
	if doc.get("schema_version") != SCREEN_SCHEMA_VERSION:
		raise Refusal("--screen-class has schema_version %r, expected %d"
					  % (doc.get("schema_version"), SCREEN_SCHEMA_VERSION))
	if doc.get("label") != SCREEN_LABEL:
		raise Refusal("--screen-class has label %r, expected %r"
					  % (doc.get("label"), SCREEN_LABEL))
	rows = doc.get("values")
	if not isinstance(rows, list):
		raise Refusal("--screen-class has no values list")
	values: dict[int, dict] = {}
	for r in rows:
		if not isinstance(r, dict) or not isinstance(r.get("value"), int) \
				or isinstance(r.get("value"), bool):
			raise Refusal("--screen-class has a values entry without an integer value")
		v = r["value"]
		if v in values:
			raise Refusal("--screen-class lists value %d twice" % v)
		classes = r.get("classes")
		if not isinstance(classes, dict) or any(
				not isinstance(classes.get(c), int) or isinstance(classes.get(c), bool)
				for c in SCREEN_CLASSES):
			raise Refusal("--screen-class value %d has no integer count for each of: %s"
						  % (v, ", ".join(SCREEN_CLASSES)))
		for key in ("after_combat", "after_menu"):
			if not isinstance(r.get(key), int) or isinstance(r.get(key), bool):
				raise Refusal("--screen-class value %d has no integer %s" % (v, key))
		values[v] = r
	return {"sha256": _sha(raw), "label": doc["label"], "values": values}


def screen_summary(entry: Optional[dict]) -> Optional[dict]:
	"""The `screen_class` of one value: per-class counts from the JSON, and the two
	booleans from its after-screens. None when the value is not in the JSON."""
	if entry is None:
		return None
	after_combat = int(entry["after_combat"])
	after_menu = int(entry["after_menu"])
	return {
		"classes": {c: int(entry["classes"][c]) for c in SCREEN_CLASSES},
		"after_combat": after_combat,
		"after_menu": after_menu,
		"starts_combat_observed": after_combat > 0,
		"menu_or_encounter_observed": after_menu > 0,
	}


def screen_loss_report(screen: dict, events: list[dict], plane_values) -> list[dict]:
	"""One loss-report entry per plane-2 value whose observed screen is a combat or menu."""
	out = []
	for v in sorted(plane_values):
		s = screen_summary(screen["values"].get(v))
		if s is None or not (s["starts_combat_observed"] or s["menu_or_encounter_observed"]):
			continue
		out.append({"value": v,
					"events": [e["index"] for e in events if e["value"] == v],
					"starts_combat_observed": s["starts_combat_observed"],
					"menu_or_encounter_observed": s["menu_or_encounter_observed"],
					"line": LOSS_SCREEN})
	return out


# --------------------------------------------------------------------------
# The observed picture (--pictures, optional; labelling only)
# --------------------------------------------------------------------------

def _is_int(x) -> bool:
	return isinstance(x, int) and not isinstance(x, bool)


def picture_family(file: str) -> str:
	"""The archive family of a DAX file name: its stem without trailing digits (PIC1.DAX -> PIC)."""
	return Path(file).stem.upper().rstrip("0123456789")


def _picture_scores(shot_rows: list) -> dict:
	"""Match score per (plane-2 value, picture digest): the lowest pixel agreement over the
	shots whose best candidate is a MATCH for that picture."""
	out: dict = {}
	for s in shot_rows:
		best = s.get("best") if isinstance(s, dict) else None
		if not isinstance(best, dict) or best.get("match") is not True:
			continue
		agree = best.get("agree")
		if not isinstance(agree, (int, float)) or isinstance(agree, bool):
			continue
		key = (s.get("plane2"), best.get("digest"))
		out[key] = min(out.get(key, agree), agree)
	return out


def _picture_entry(v: int, p, scores: dict) -> dict:
	"""One picture of a plane-2 value. Refused when its identities have no file name, a
	missing or non-integer block id, or more than one block id or family."""
	if not isinstance(p, dict):
		raise Refusal("--pictures value %d has a picture entry that is not an object" % v)
	ids = p.get("identities")
	if not isinstance(ids, list) or not ids:
		raise Refusal("--pictures value %d has a picture with no identities" % v)
	fams, blocks = set(), set()
	for ident in ids:
		if not isinstance(ident, list) or not ident or not isinstance(ident[0], str):
			raise Refusal("--pictures value %d has an identity without a file name" % v)
		if len(ident) < 2 or not _is_int(ident[1]) or ident[1] < 0:
			raise Refusal("--pictures value %d has an identity with a missing or non-integer "
						  "block id" % v)
		fams.add(picture_family(ident[0]))
		blocks.add(ident[1])
	if len(fams) != 1 or len(blocks) != 1:
		raise Refusal("--pictures value %d has one picture with more than one block id or "
					  "family" % v)
	digest, shots = p.get("digest"), p.get("shots")
	if not isinstance(digest, str):
		raise Refusal("--pictures value %d has a picture with no digest" % v)
	if not _is_int(shots) or shots < 0:
		raise Refusal("--pictures value %d has a picture with no integer shot count" % v)
	return {"family": fams.pop(), "block_id": blocks.pop(), "digest": digest, "shots": shots,
			"match_score": scores.get((v, digest))}


def load_pictures(path: Path) -> dict:
	"""Read and validate an openua.por-event-picture-match JSON (read only). Returns
	{"sha256", "label", "values": {plane2: {"status", "pictures"}}}. Refuses anything else,
	by name. The JSON carries no `tool` or `label` field of its own: `tool`, when present, must
	name tools/por_event_picture_match.py, and the label is its `status` / `hypothesis.label`."""
	try:
		raw = Path(path).read_bytes()
		doc = json.loads(raw.decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--pictures cannot be read as JSON: %s" % exc)
	if not isinstance(doc, dict) or doc.get("schema") != PICTURE_SCHEMA:
		raise Refusal("--pictures is not a %s document" % PICTURE_SCHEMA)
	if "tool" in doc and doc["tool"] != PICTURE_TOOL:
		raise Refusal("--pictures was not written by %s" % PICTURE_TOOL)
	if doc.get("schema_version") != PICTURE_SCHEMA_VERSION:
		raise Refusal("--pictures has schema_version %r, expected %d"
					  % (doc.get("schema_version"), PICTURE_SCHEMA_VERSION))
	hyp = doc.get("hypothesis")
	label = hyp.get("label") if isinstance(hyp, dict) else None
	if doc.get("status") != PICTURE_LABEL or label != PICTURE_LABEL:
		raise Refusal("--pictures has label %r, expected %r"
					  % (doc.get("status"), PICTURE_LABEL))
	shot_rows = doc.get("shot_rows")
	if not isinstance(shot_rows, list):
		raise Refusal("--pictures has no shot_rows list (the match scores come from it)")
	rows = doc.get("values")
	if not isinstance(rows, list):
		raise Refusal("--pictures has no values list")
	scores = _picture_scores(shot_rows)
	values: dict[int, dict] = {}
	for r in rows:
		if not isinstance(r, dict) or not _is_int(r.get("plane2")):
			raise Refusal("--pictures has a values entry without an integer plane2")
		v = r["plane2"]
		if v in values:
			raise Refusal("--pictures lists plane-2 value %d twice" % v)
		pics = r.get("pictures")
		if not isinstance(pics, list):
			raise Refusal("--pictures value %d has no pictures list" % v)
		values[v] = {"status": r.get("status"),
					 "pictures": [_picture_entry(v, p, scores) for p in pics]}
	return {"sha256": _sha(raw), "label": label, "values": values}


def picture_summary(entry: Optional[dict]) -> Optional[dict]:
	"""The `observed_picture` of one event: one picture ({status: picture, family, block_id,
	match_score, shots}), a conflict ({status: conflict, candidates}), or None when the value
	is not in the JSON or has no picture."""
	if entry is None or not entry["pictures"]:
		return None
	cands = [{"family": p["family"], "block_id": p["block_id"],
			  "match_score": p["match_score"], "shots": p["shots"]} for p in entry["pictures"]]
	if len(cands) == 1:
		return dict({"status": "picture"}, **cands[0])
	return {"status": "conflict", "candidates": cands}


def picture_loss_report(events: list[dict]) -> list[dict]:
	"""One loss-report entry per event that has an observed picture."""
	out = []
	for e in events:
		s = e.get("observed_picture")
		if s is None:
			continue
		if s["status"] == "picture":
			line = "observed picture %s block %d: %s" % (s["family"], s["block_id"], LOSS_PICTURE)
		else:
			line = "observed picture conflict: %s: %s" % (
				" and ".join("%s block %d" % (c["family"], c["block_id"]) for c in s["candidates"]),
				LOSS_PICTURE)
		out.append({"event": e["index"], "value": e["value"], "status": s["status"],
					"line": line})
	return out


# --------------------------------------------------------------------------
# The install: plane-2 census of GEO2/20 and the table's census (read only)
# --------------------------------------------------------------------------

def install_plane2(install: Path) -> dict:
	"""GEO2.DAX block 20 decoded by tools/por_to_frua (read only). Returns the
	source block and the cells of each nonzero plane-2 value, in (x, y) order."""
	try:
		src = pf.read_source_block(install, AREA, BLOCK)
	except pf.Refusal as exc:
		raise Refusal(str(exc))
	by_value: dict[int, list[tuple[int, int]]] = {}
	for c in src["cells"]:
		v = c["planes"][2]
		if v:
			by_value.setdefault(v, []).append((c["x"], c["y"]))
	for v in by_value:
		by_value[v].sort(key=lambda xy: (xy[1], xy[0]))
	return {"src": src, "by_value": by_value}


def check_census(block: dict, src: dict, by_value: dict) -> dict:
	"""The table must describe this install's GEO2/20: the same block bytes, the same
	cell count per value, and the same nonzero total. Anything else is a refusal."""
	if block.get("geo_raw_sha256") != src["decoded_sha256"]:
		raise Refusal("the table's GEO2/20 block sha256 is not this install's block "
					  "(table %s, install %s)" % (block.get("geo_raw_sha256"),
												  src["decoded_sha256"]))
	table_counts = {int(e["value"]): int(e["geo_cells"]) for e in block["values"]}
	mismatch = {v: (table_counts.get(v, 0), len(cells))
				for v, cells in by_value.items() if table_counts.get(v, 0) != len(cells)}
	mismatch.update({v: (n, 0) for v, n in table_counts.items()
					 if v not in by_value and n})
	if mismatch:
		raise Refusal("plane-2 census disagrees with the table (value: table, install): %s"
					  % ", ".join("%d: %d, %d" % (v, a, b)
								  for v, (a, b) in sorted(mismatch.items())))
	total = sum(len(c) for c in by_value.values())
	if total != int(block.get("nonzero_cells", -1)):
		raise Refusal("nonzero plane-2 cells: install %d, table %s"
					  % (total, block.get("nonzero_cells")))
	return {"nonzero_cells": total, "values": len(by_value),
			"block_sha256": src["decoded_sha256"]}


def find_payload(install: Path, text: str) -> Optional[dict]:
	"""The ECL2.DAX block 20 payload whose 6-bit zero-skip decode is `text`."""
	_prov, payloads = rtd.block_payloads(install, AREA, BLOCK)
	hits = [p for p in payloads if p["candidates"].get("6bit-zero-skip") == text]
	return hits[0] if hits else None


def decode_string(install: Path, text: str) -> dict:
	"""The string as the install decodes it, with its source (read only)."""
	pay = find_payload(install, text)
	if pay is None:
		raise Refusal("no ECL%d.DAX block %d payload decodes to the table string %r"
					  % (AREA, BLOCK, text[:40]))
	try:
		got = pte.read_payload(install, AREA, BLOCK, pay["operand_offset"])
	except pte.Refusal as exc:
		raise Refusal(str(exc))
	if got["text"] != text:
		raise Refusal("install decode at offset %d disagrees with the table string"
					  % pay["operand_offset"])
	return got


# --------------------------------------------------------------------------
# Building the events (through tools/por_text_event.build_geo_bytes)
# --------------------------------------------------------------------------

def write_event(prev: bytes, text: str, cells: list[tuple[int, int]], picture: int = 0) -> tuple[bytes, int, int]:
	"""Add one message event with string `text`, hooked on every cell in `cells`
	(PoR (x, y), written as FRUA (col=y, row=x)). Returns (new GEO bytes, event
	index, string index). `picture` 0 (default) writes no picture (byte 6 = 0, byte 7 = 0);
	1..239 writes byte 6 = picture and byte 7 bit 7 (geo.art_byte_for_picture).
	Raises GeoError when a limit is hit; the input is kept."""
	g = Geo.parse(prev)
	strings = g.strg_read()
	free_s = [i for i, s in enumerate(strings) if not s]
	if not free_s:
		raise GeoError("no free string slot (%d per area)" % STRG_MAX_STR)
	free_e = [i for i in range(MAX_EVENTS) if not any(g.event(i))]
	if not free_e:
		raise GeoError("no free event slot (%d per area)" % MAX_EVENTS)
	s_idx, ev = free_s[0], free_e[0]
	frua = [(y, x) for (x, y) in cells]
	for col, row in frua:
		if g.cell_special(col, row):
			raise GeoError("FRUA cell (col %d, row %d) already has an event hook" % (col, row))
	for col, row in frua:
		# build_geo_bytes writes the string, the event and one hook; calling it once
		# per cell rewrites the same string and event each time, so each cell gets
		# its hook through the same writer.
		pte.build_geo_bytes(g, g.strg_read(), text, col, row, ev, s_idx, picture=picture)
	return g.build(), ev, s_idx


def write_cell_event(prev: bytes, text: str, cell: tuple[int, int],
					 s_idx: Optional[int] = None, picture: int = 0) -> tuple[bytes, int, int]:
	"""Per-cell form: one message event hooked on one cell (PoR (x, y), written as FRUA
	(col=y, row=x)). When `s_idx` is None the string takes the first free STRG slot;
	otherwise the event reuses that slot, which already holds `text`. Returns (new GEO
	bytes, event index, string index). Raises GeoError at a limit; the input is kept."""
	g = Geo.parse(prev)
	strings = g.strg_read()
	if s_idx is None:
		free_s = [i for i, s in enumerate(strings) if not s]
		if not free_s:
			raise GeoError("no free string slot (%d per area)" % STRG_MAX_STR)
		s_idx = free_s[0]
	free_e = [i for i in range(MAX_EVENTS) if not any(g.event(i))]
	if not free_e:
		raise GeoError("no free event slot (%d per area)" % MAX_EVENTS)
	ev = free_e[0]
	x, y = cell
	col, row = y, x
	if g.cell_special(col, row):
		raise GeoError("FRUA cell (col %d, row %d) already has an event hook" % (col, row))
	return pte.build_geo_bytes(g, strings, text, col, row, ev, s_idx, picture=picture), ev, s_idx


def _picture_record(pb: dict, text: str) -> dict:
	"""The `picture` of one event when a binding table is given: the id written (0 = none),
	the binding index that gave it, and the text key that matched (tools/gfx_pic_binding)."""
	return {"pic": pb["pic"], "binding": pb["binding"],
			"byte7": art_byte_for_picture(pb["pic"], 0), "text_key": gpb.norm_text(text)}


def picture_checks(out_geo: bytes, events: list[dict]) -> list[dict]:
	"""With a binding table: every event with a picture reads back byte 6 = pic and byte 7 =
	128 (bit 7 set, the PIC arm, geo.art_byte_for_picture); every other event slot reads
	byte 6 = 0 and byte 7 = 0. Read only."""
	g = Geo.parse(out_geo)
	bad = []
	for e in events:
		want6 = (e.get("picture") or {}).get("pic", 0)
		want7 = art_byte_for_picture(want6, 0)
		ev = g.event(e["index"])
		if ev[6] != want6 or ev[7] != want7:
			bad.append("event %d: byte 6/7 = %d/%d, want %d/%d"
					   % (e["index"], ev[6], ev[7], want6, want7))
	return [{"id": "picture-bytes", "status": PASS if not bad else FAIL,
			 "detail": "bytes 6/7 of each event slot match the binding table (%d event(s) checked)"
			 % len(events) + ("; " + "; ".join(bad) if bad else "")}]


def string_rows(events: list[dict]) -> dict[int, int]:
	"""STRG slot -> packed bytes, one row per distinct string. In shared mode this is one
	row per event; in per-cell mode several events point at one row."""
	return {e["string_index"]: e["packed_bytes"] for e in events}


def event_record(v: int, cells: list[tuple[int, int]], ev: int, s_idx: int, text: str,
				 transforms: list[dict], got: dict, d: dict, table_by_value: dict) -> dict:
	"""The sidecar record of one message event hooked on `cells` (PoR (x, y))."""
	frua_cells = [[y, x] for (x, y) in cells]
	return {
		"index": ev, "string_index": s_idx, "text_id": s_idx + 1,
		"value": v, "string": text, "chars": len(text),
		"packed_bytes": pte.packed_len(len(text)),
		"cells_hooked": len(cells), "cell_hook_value": ev + 1,
		"por_cells": [[x, y] for (x, y) in cells],
		"frua_cells": frua_cells,
		"label": LABEL, "hypothesis": True,
		"source_runs": list(table_by_value[v].get("runs", [])),
		"facings": list(table_by_value[v].get("facings", [])),
		"ok_walks": d["ok_walks"], "specific_walks": d["specific_walks"],
		"thin": d["thin"],
		"generic_fragments_in_table": generic_strings(table_by_value[v]),
		"transformations": transforms,
		"source": {"archive": got["archive"], "block_id": got["block_id"],
				   "archive_sha256": got["archive_sha256"],
				   "payload_sha256": got["payload_sha256"],
				   "operand_offset": got["operand_offset"],
				   "declared_length": got["declared_length"],
				   "framings": got["framings"], "decoder": got["decoder"]},
	}


def fit_for_storage(decoded: str) -> tuple[str, list[dict]]:
	"""tools/por_text_event.fit_text with truncation refused (no hack around a limit)."""
	try:
		return pte.fit_text(decoded, allow_truncate=False)
	except pte.Refusal as exc:
		raise GeoError(str(exc))


# --------------------------------------------------------------------------
# Checks on the written folder (read only)
# --------------------------------------------------------------------------

def _check(checks: list, cid: str, ok: bool, detail: str) -> None:
	checks.append({"id": cid, "status": PASS if ok else FAIL, "detail": detail})


def _diff(a: bytes, b: bytes) -> list[int]:
	return [i for i, (p, q) in enumerate(zip(a, b)) if p != q]


def geo_event_checks(out_geo: bytes, base_geo: Geo, events: list[dict],
					base_verdict: str) -> list[dict]:
	"""Tier A checks on ONE GEO file that carries observed events, against the Tier A base
	GEO it was built from: round trip, HDR, the MAP and ENCR change sets, the events and the
	STRG text, the hooks, and the limits. Read only; returns check dicts (no loader smoke)."""
	checks: list[dict] = []
	g = Geo.parse(out_geo)
	_check(checks, "geo-round-trip", g.build() == out_geo,
		   "geo.Geo.parse then build() reproduces the GEO on disk")
	_check(checks, "hdr-unchanged", bytes(g.hdr) == bytes(base_geo.hdr),
		   "HDR (dims, entry points, art binding) is the base design's")
	_check(checks, "base-tier-a", base_verdict == PASS,
		   "the tools/por_to_frua design this builds on: tier-a %s" % base_verdict)

	targets = {}
	for e in events:
		for col, row in e["frua_cells"]:
			targets[(g.height * col + row) * 6 + 4] = e["index"] + 1
	map_diff = _diff(bytes(base_geo.map), bytes(g.map))
	_check(checks, "map-changes-hook-bytes-only",
		   set(map_diff) <= set(targets) and set(map_diff) == {
			   o for o in targets if bytes(base_geo.map)[o] != targets[o]},
		   "MAP bytes changed: %d, all cell-hook bytes (%d expected hooks)"
		   % (len(map_diff), len(targets)))
	n_slots = len(events) * 20
	encr_diff = _diff(bytes(base_geo.encr), bytes(g.encr))
	_check(checks, "encr-changes-event-slots-only",
		   all(o < n_slots for o in encr_diff),
		   "ENCR bytes changed: %d, all within the %d used event slot(s)"
		   % (len(encr_diff), len(events)))
	strings = g.strg_read()
	types_ok = all(g.event_type(e["index"]) == 2 for e in events)
	_check(checks, "event-type-message", types_ok,
		   "%d event(s), each type 2 (%s)" % (len(events), EVENT_TYPE_NAME))
	lines_ok = all(g.message(e["index"])["lines"] == [e["text_id"]] for e in events)
	_check(checks, "event-lines-reference-string", lines_ok,
		   "each event names its own text id (1-based)")
	text_ok = all(strings[e["string_index"]] == e["string"] for e in events)
	rows = string_rows(events)
	unused_ok = all(not s for s in strings[len(rows):])
	_check(checks, "strg-text-readback", text_ok and unused_ok,
		   "each string reads back exactly; the other slots are empty")
	g2 = Geo.parse(out_geo)
	g2.strg_read()
	g2.strg_write(strings, preserve=True)
	_check(checks, "strg-round-trip-bytes", bytes(g2.strg) == bytes(g.strg),
		   "STRG re-written from its read-back strings reproduces the STRG bytes")
	hooks_now = sorted((c, r) for c in range(g.width) for r in range(g.height)
					   if g.cell_special(c, r))
	want = sorted(targets_cells(events))
	hook_ok = hooks_now == want and all(
		g.cell_special(col, row) == e["index"] + 1 and g.event_type(e["index"]) == 2
		and strings[g.message(e["index"])["lines"][0] - 1] == e["string"]
		for e in events for (col, row) in e["frua_cells"])
	_check(checks, "hooks-read-back", hook_ok,
		   "%d hooked cells; each reads back to its event, type 2, and its string; "
		   "no other cell is hooked" % len(hooks_now))
	body = sum(rows.values())
	_check(checks, "limits-held",
		   len(events) <= MAX_EVENTS and body <= STRG_BODY_CAP,
		   "events %d of %d; packed string bytes %d of %d"
		   % (len(events), MAX_EVENTS, body, STRG_BODY_CAP))
	return checks


def verify(folder: Path, base_files: dict, geo_name: str, game_name: str,
		   events: list[dict], base_geo: Geo, base_verdict: str, smoke: dict, *,
		   start: Optional[tuple[int, int, int]] = None,
		   base_start_check: Optional[dict] = None) -> list[dict]:
	checks: list[dict] = []
	on_disk = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}
	expected = sorted([game_name, geo_name])
	_check(checks, "files-exact", sorted(on_disk) == expected,
		   "folder holds %s" % ", ".join(sorted(on_disk)))
	_check(checks, "game001-unchanged", on_disk.get(game_name) == base_files[game_name],
		   "%s is a byte copy of the Tier A base design" % game_name)
	out_geo = on_disk.get(geo_name, b"")
	checks.extend(geo_event_checks(out_geo, base_geo, events, base_verdict))
	_check(checks, "loader-smoke", smoke["verdict"] == PASS,
		   "tools/por_dsn_load_smoke verdict %s (%d checks)"
		   % (smoke["verdict"], len(smoke["checks"])))
	if start is not None:
		g = Geo.parse(out_geo)
		_start_checks(checks, on_disk, game_name, geo_name, g, start, base_start_check)
	return checks


def _start_checks(checks: list, on_disk: dict, game_name: str, geo_name: str, g: Geo,
				  start: tuple[int, int, int], base_start_check: Optional[dict]) -> None:
	"""Only when --start is given: the entry fields of GEO and GAME001 as written, read
	back from the folder; and the base design's own start-readback check, carried."""
	try:
		fields = pg.parse_game001(on_disk[game_name])
	except (KeyError, pg.Game001Error):
		fields = None
	read = tuple(g.entry_point(0))
	game_ok = (fields is not None and fields["start_area"] == AREA
			   and fields["start_entry"] == 1)
	# entry_point() returns (row, col, facing); the source x is the FRUA row (as
	# tools/por_to_frua.verify_folder compares it).
	_check(checks, "start-readback", game_ok and read == tuple(start),
		   "GEO entry 0 reads (x=%d, y=%d, facing %d); GAME001 start area %s, entry %s; "
		   "written (x=%d, y=%d, facing %d), area %d, entry 1"
		   % (read[0], read[1], read[2],
			  "-" if fields is None else fields["start_area"],
			  "-" if fields is None else fields["start_entry"],
			  start[0], start[1], start[2], AREA))
	carried = base_start_check is not None and base_start_check["status"] == PASS
	_check(checks, "base-start-readback", carried,
		   "tools/por_to_frua base design start-readback: %s"
		   % ("not available" if base_start_check is None else base_start_check["status"]))


def targets_cells(events: list[dict]) -> list[tuple[int, int]]:
	return [tuple(c) for e in events for c in e["frua_cells"]]


def tier_verdict(checks: list[dict]) -> str:
	return FAIL if any(c["status"] == FAIL for c in checks) else PASS


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def parse_start_arg(start_text: Optional[str]) -> Optional[tuple[int, int, int]]:
	"""--start X,Y,F through tools/por_to_frua.parse_start (called, not copied)."""
	if start_text is None:
		return None
	try:
		return pf.parse_start(start_text)
	except pf.Refusal as exc:
		raise Refusal(str(exc))


def start_hook_events(events: list[dict], start: tuple[int, int, int]) -> list[dict]:
	"""The events that hook the start cell (PoR (x, y); a cell is hooked when an event
	lists it in por_cells)."""
	return [e for e in events if [start[0], start[1]] in e["por_cells"]]


def start_cell_record(src: dict, start: tuple[int, int, int], base_ctx: dict,
					  hooked: list[dict], allow: bool) -> dict:
	"""The sidecar record of a bound start: its plane-2 value, whether an event hooks it,
	and the policy that applied. Written only when --start is given."""
	x, y, f = start
	plane2 = [c["planes"][2] for c in src["cells"] if c["x"] == x and c["y"] == y]
	return {"x": x, "y": y, "facing": f, "start_source": "cli",
			"plane2_value": plane2[0] if plane2 else 0,
			"unconditional_exit": base_ctx["start_info"]["unconditional_exit"],
			"hooked": bool(hooked), "hooked_event_indexes": [e["index"] for e in hooked],
			"allow_hooked_start": allow,
			"policy": ("hooked; allowed by --allow-hooked-start" if hooked
					   else "start cell unhooked")}


def decide_values(plane_by_value: dict, table_by_value: dict) -> list[dict]:
	"""Decide every nonzero plane-2 value, in observed-value order: {value, cells, decision}."""
	decisions = []
	for v in sorted(plane_by_value):
		cells = plane_by_value[v]
		d = classify(table_by_value.get(v))
		decisions.append({"value": v, "cells": cells, "decision": d})
	return decisions


def convert_values(install: Path, decisions: list[dict], table_by_value: dict,
				   base_bytes: bytes, sharing: str = SHARED, pic_table: Optional[dict] = None) -> dict:
	"""Place the convertible values on the base GEO bytes, in observed-value order (shared or
	per-cell). Returns {"cur", "events", "not_converted", "size_stop"}. Nothing is written.
	`pic_table` (optional, tools/gfx_pic_binding.load_bindings): a message whose text has a
	binding gets byte 6 = its pic and byte 7 bit 7, and its record gains `picture`. None (the
	default) = no picture anywhere, byte-identical to the earlier output."""
	# Decode each convertible string from the install, then place them in order. The
	# first value that does not fit stops the sequence; every later one is reported.
	cur = base_bytes
	events: list[dict] = []
	not_converted: list[dict] = []
	size_stop: Optional[dict] = None
	for item in decisions:
		v, cells, d = item["value"], item["cells"], item["decision"]
		if d["decision"] != "convert":
			reason = d["decision"]
			detail = {
				R_GENERIC: "only the generic PRESS prompt is observed for this value",
				R_NO_OK: "no ok walk for this value (its records failed)",
				R_CONFLICT: "two distinct specific strings observed: %s" % " | ".join(
					"'%s'" % t for t in d.get("strings", [])),
				R_NOT_IN_TABLE: "the value is not in the table",
			}.get(reason, reason)
			not_converted.append({"value": v, "cells": len(cells), "reason": reason,
								  "detail": detail})
			continue
		if size_stop is not None:
			not_converted.append({"value": v, "cells": len(cells), "reason": R_SIZE,
								  "detail": "not reached: value %d did not fit (%s)"
								  % (size_stop["value"], size_stop["detail"])})
			continue
		try:
			got = decode_string(install, d["text"])
		except Refusal as exc:
			not_converted.append({"value": v, "cells": len(cells), "reason": R_DECODE,
								  "detail": str(exc)})
			continue
		try:
			text, transforms = fit_for_storage(got["text"])
		except GeoError as exc:
			size_stop = {"value": v, "detail": str(exc)}
			not_converted.append({"value": v, "cells": len(cells), "reason": R_SIZE,
								  "detail": str(exc)})
			continue
		pb = gpb.resolve(pic_table, text=text) if pic_table is not None else {"pic": 0, "binding": None}
		if sharing == SHARED:
			try:
				new, ev, s_idx = write_event(cur, text, cells, pb["pic"])
			except GeoError as exc:
				size_stop = {"value": v, "detail": str(exc)}
				not_converted.append({"value": v, "cells": len(cells), "reason": R_SIZE,
									  "detail": str(exc)})
				continue
			cur = new
			rec = event_record(v, cells, ev, s_idx, text, transforms, got, d, table_by_value)
			if pic_table is not None:
				rec["picture"] = _picture_record(pb, text)
			events.append(rec)
			continue
		# Per-cell: one event per hooked cell, in (y, x) order within the value. The
		# value's string is written once (the first cell takes the slot; later cells reuse it).
		s_idx = None
		for k, cell in enumerate(cells):
			left = len(cells) - k
			if len(events) >= MAX_EVENTS:
				not_converted.append({"value": v, "cells": left, "reason": R_CAP,
									  "detail": "event cap: all %d ENCR slots are in use"
									  % MAX_EVENTS})
				break
			try:
				new, ev, s_idx = write_cell_event(cur, text, cell, s_idx, pb["pic"])
			except GeoError as exc:
				size_stop = {"value": v, "detail": str(exc)}
				not_converted.append({"value": v, "cells": left, "reason": R_SIZE,
									  "detail": str(exc)})
				break
			cur = new
			rec = event_record(v, [cell], ev, s_idx, text, transforms, got, d, table_by_value)
			if pic_table is not None:
				rec["picture"] = _picture_record(pb, text)
			events.append(rec)
	return {"cur": cur, "events": events, "not_converted": not_converted,
			"size_stop": size_stop}


def _load_pic_table(path: Optional[Path]) -> Optional[dict]:
	"""tools/gfx_pic_binding.load_bindings, with its refusal reported as this tool's Refusal."""
	if path is None:
		return None
	try:
		return gpb.load_bindings(path)
	except gpb.Refusal as exc:
		raise Refusal(str(exc))


def run(install: Path, table_path: Path, out: Path, sharing: str = SHARED,
		start_text: Optional[str] = None, allow_hooked_start: bool = False,
		screen_class_path: Optional[Path] = None, pictures_path: Optional[Path] = None,
		pic_bindings_path: Optional[Path] = None) -> dict:
	if sharing not in SHARING_MODES:
		raise Refusal("--sharing must be one of: %s" % ", ".join(SHARING_MODES))
	if allow_hooked_start and start_text is None:
		raise Refusal("--allow-hooked-start needs --start X,Y,F")
	start = parse_start_arg(start_text)
	install = Path(install)
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	try:
		out_dir = pf.check_outdir(install, Path(out))
	except pf.Refusal as exc:
		raise Refusal(str(exc))
	table, block = load_table(Path(table_path))
	# Read and validated before anything is written, so a refused JSON leaves no folder.
	screen = load_screen_class(Path(screen_class_path)) if screen_class_path is not None else None
	pictures = load_pictures(Path(pictures_path)) if pictures_path is not None else None
	pic_table = _load_pic_table(pic_bindings_path)
	plane = install_plane2(install)
	census = check_census(block, plane["src"], plane["by_value"])
	table_by_value = {int(e["value"]): e for e in block["values"]}

	# The Tier A base design: tools/por_to_frua.generate, called, not copied. The start
	# (if any) is validated and built there: enclosed, off-grid and bad-facing starts are
	# refused by it, before anything is written.
	try:
		base_ctx = pf.generate(install, out_dir / BASE_DIR, area=AREA, block=BLOCK,
							   start_text=start_text)
	except pf.Refusal as exc:
		raise Refusal(str(exc))
	base = pte.find_design(out_dir / BASE_DIR)
	base_geo = Geo.parse(base["files"][base["geo_name"]])
	existing = pte.existing_content(base_geo, base_geo.strg_read())
	if existing["events"] or existing["strings"] or existing["hooks"]:
		raise Refusal("the base design already holds events, strings or hooks")

	decisions = decide_values(plane["by_value"], table_by_value)
	conv = convert_values(install, decisions, table_by_value, base_geo.build(), sharing,
						  pic_table=pic_table)
	cur, events = conv["cur"], conv["events"]
	not_converted, size_stop = conv["not_converted"], conv["size_stop"]

	# A start cell that an event hooks would show its text on placement (see
	# docs/por-frua-event-hook.md, U2). Refused unless --allow-hooked-start. The base
	# folder was written by tools/por_to_frua, so it is removed again on refusal.
	start_cell = None
	if start is not None:
		hooked = start_hook_events(events, start)
		if hooked and not allow_hooked_start:
			shutil.rmtree(out_dir / BASE_DIR)
			raise Refusal(
				"start cell (%d,%d) is hooked by event %s (value %s): the party would meet "
				"that text on placement (docs/por-frua-event-hook.md, U2). Pass "
				"--allow-hooked-start to build it anyway, or choose another start cell."
				% (start[0], start[1], ", ".join(str(e["index"]) for e in hooked),
				   ", ".join(str(e["value"]) for e in hooked)))
		start_cell = start_cell_record(plane["src"], start, base_ctx, hooked,
									   allow_hooked_start)

	# Write the events design, then read every file back from disk for the checks.
	out_files = dict(base["files"])
	out_files[base["geo_name"]] = cur
	folder = out_dir / base["name"]
	folder.mkdir()
	for name, data in out_files.items():
		(folder / name).write_bytes(data)
	smoke = pls.validate_folder(folder)
	base_start_check = None
	if start is not None:
		base_start_check = [c for c in base_ctx["checks"] if c["id"] == "start-readback"][0]
	checks = verify(folder, base["files"], base["geo_name"], base["game_name"], events,
					base_geo, base_ctx["verdict"], smoke, start=start,
					base_start_check=base_start_check)
	pic_used = []
	if pic_table is not None:
		checks = checks + picture_checks(cur, events)
		pic_used = [{"event": e["index"], "pic": e["picture"]["pic"], "binding": e["picture"]["binding"]}
					for e in events if e["picture"]["pic"]]
	verdict = tier_verdict(checks)
	screen_doc = None
	if screen is not None:
		# Labelling only: the events, hooks and checks above are not changed by it.
		for e in events:
			e["screen_class"] = screen_summary(screen["values"].get(e["value"]))
		screen_doc = {"sha256": screen["sha256"], "label": screen["label"],
					  "values_in_json": len(screen["values"]),
					  "loss_report": screen_loss_report(screen, events, plane["by_value"])}
	picture_doc = None
	if pictures is not None:
		# Hint only: the events, hooks and checks above are not changed by it.
		for e in events:
			e["observed_picture"] = picture_summary(pictures["values"].get(e["value"]))
		loss = picture_loss_report(events)
		picture_doc = {"sha256": pictures["sha256"], "label": pictures["label"],
					   "values_listed": sorted(pictures["values"]), "loss_report": loss,
					   "events_with_picture": sorted({n["event"] for n in loss})}
	doc = build_doc(table_doc=table, census=census, plane_sha=plane["src"]["dax_sha256"],
					base_ctx=base_ctx, base=base, events=events,
					not_converted=not_converted, size_stop=size_stop, checks=checks,
					smoke=smoke, verdict=verdict, out_files=out_files,
					decisions=decisions, base_geo=base_geo, sharing=sharing,
					start_cell=start_cell, screen_doc=screen_doc, picture_doc=picture_doc)
	if pic_table is not None:
		# Only with --pic-bindings: the report of the binding table against this run (the
		# output without it has no such key).
		doc["pic_bindings"] = gpb.check_bindings(
			pic_table, used=pic_used, stock=gpb.stock_pic_ids(gpb.stock_install_from_env()),
			stock_note="no FRUA install (set OPENUA_FRUA_DOS)", design_names=list(out_files))
	(out_dir / OUT_JSON).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
									encoding="utf-8")
	(out_dir / OUT_MD).write_text(render_md(doc), encoding="utf-8")
	return doc


def build_doc(*, table_doc, census, plane_sha, base_ctx, base, events, not_converted,
			  size_stop, checks, smoke, verdict, out_files, decisions, base_geo,
			  sharing=SHARED, start_cell=None, screen_doc=None, picture_doc=None) -> dict:
	converted_cells = sum(e["cells_hooked"] for e in events)
	base_design = {"folder": base["name"], "tier_a": base_ctx["verdict"],
				   "start": None, "files_out_base": sorted(base["files"])}
	limitations = LIMITATIONS if sharing == SHARED else LIMITATIONS + LIMITATIONS_PER_CELL
	if start_cell is not None:
		# Only with --start: the default sidecar keeps the unbound shape it always had.
		base_design["start"] = [start_cell["x"], start_cell["y"], start_cell["facing"]]
		base_design["start_cell"] = start_cell
		limitations = limitations + LIMITATIONS_START
	rows = string_rows(events)
	kept_thin = [{"value": e["value"], "specific_walks": e["specific_walks"],
				  "cells": e["cells_hooked"]} for e in events if e["thin"]]
	nonzero = census["nonzero_cells"]
	reasons: dict[str, int] = {}
	for n in not_converted:
		reasons[n["reason"]] = reasons.get(n["reason"], 0) + n["cells"]
	doc = {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"label": LABEL,
		"hypothesis": True,
		"sharing": sharing,
		"runtime_loaded": False,
		"engine_executed": False,
		"observation": OBSERVATION if sharing == SHARED else OBSERVATION_PER_CELL,
		"inputs": {
			"install": INSTALL_LABEL,
			"geo_file": "GEO2.DAX",
			"geo_block": BLOCK,
			"geo_block_sha256": census["block_sha256"],
			"geo_file_sha256": plane_sha,
			"table": {"schema": table_doc["schema"], "label": table_doc.get("label"),
					  "sha256": table_doc["_sha256"]},
			"table_run_inputs": table_doc.get("inputs", []),
		},
		"base_design": base_design,
		"design": {"folder": base["name"], "files": {
			n: {"bytes": len(b), "sha256": _sha(b)} for n, b in sorted(out_files.items())}},
		"events": events,
		"counts": {
			"nonzero_plane2_cells": nonzero,
			"values_nonzero": census["values"],
			"events_built": len(events),
			"cells_hooked": converted_cells,
			"cells_not_converted": nonzero - converted_cells,
			"not_converted_by_reason": reasons,
			"thin_events_kept": len(kept_thin),
		},
		"not_converted": not_converted,
		"kept_thin": kept_thin,
		"strings_not_fitted": ([{"value": size_stop["value"], "reason": R_SIZE,
								 "detail": size_stop["detail"]}] if size_stop else []),
		"limits": {
			"events_max": MAX_EVENTS,
			"events_used": len(events),
			"strg_slots_max": STRG_MAX_STR,
			"strg_slots_used": len(rows),
			"strg_body_max_bytes": STRG_BODY_CAP,
			"strg_body_used_bytes": sum(rows.values()),
			"string_max_packed_bytes": 254,
			"stopped_on_limit": size_stop is not None,
		},
		"checks": checks,
		"loader_smoke": {"verdict": smoke["verdict"],
						 "checks": [{"id": c["id"], "status": c["status"]} for c in smoke["checks"]]},
		"tier_a": verdict,
		"tier_c": TIER_C,
		"not_established": NOT_ESTABLISHED,
		"limitations": limitations,
	}
	if screen_doc is not None:
		# Only with --screen-class: the default sidecar has no screen_class key at all.
		doc["inputs"]["screen_class"] = {"schema": SCREEN_SCHEMA,
										 "schema_version": SCREEN_SCHEMA_VERSION,
										 "tool": SCREEN_TOOL, "label": screen_doc["label"],
										 "sha256": screen_doc["sha256"],
										 "values": screen_doc["values_in_json"]}
		doc["screen_class"] = {"loss_report": screen_doc["loss_report"],
							   "flagged_values": sorted({n["value"] for n in
														  screen_doc["loss_report"]})}
	if picture_doc is not None:
		# Only with --pictures: the default sidecar has no observed_picture key at all.
		doc["inputs"]["pictures"] = {"schema": PICTURE_SCHEMA,
									 "schema_version": PICTURE_SCHEMA_VERSION,
									 "label": picture_doc["label"],
									 "sha256": picture_doc["sha256"],
									 "values": len(picture_doc["values_listed"]),
									 "values_listed": picture_doc["values_listed"]}
		doc["observed_picture"] = {"loss_report": picture_doc["loss_report"],
								   "events_with_picture": picture_doc["events_with_picture"]}
	return doc


def _start_extra(doc: dict) -> list[str]:
	"""Result lines that exist only with --start (the unbound report is unchanged)."""
	sc = doc["base_design"].get("start_cell")
	if sc is None:
		return []
	return [
		"- Start: bound at x=%d, y=%d, facing %s (code %d), from --start. Plane-2 value there: "
		"%d. Hooked: %s (%s)."
		% (sc["x"], sc["y"], pm.facing_name(sc["facing"]), sc["facing"], sc["plane2_value"],
		   "yes" if sc["hooked"] else "no", sc["policy"]),
	]


def _result_extra(doc: dict) -> list[str]:
	"""Result lines that exist only in per-cell mode (shared-mode reports are unchanged)."""
	if doc["sharing"] != PER_CELL:
		return []
	cap = [n for n in doc["not_converted"] if n["reason"] == R_CAP]
	cap_cells = sum(n["cells"] for n in cap)
	lost = ", ".join("value %d: %d cell(s)" % (n["value"], n["cells"]) for n in cap) or "none"
	return [
		"- Sharing: per-cell. One message event per hooked cell; the events of one value "
		"point at one STRG text id.",
		"- Cells unhooked by the event cap (%d ENCR slots): %d of the eligible cells. Lost: %s."
		% (MAX_EVENTS, cap_cells, lost),
	]


def _screen_section(doc: dict) -> list[str]:
	"""The observed-screen-class section and its loss-report lines (only with
	--screen-class; the default report has none of it)."""
	sc = doc.get("screen_class")
	if sc is None:
		return []
	inp = doc["inputs"]["screen_class"]
	L = ["", "## Observed screen class (--screen-class)", "",
		 "From %s, sha256 %s (label %s). Counts are the JSON's per-class screenshot counts for "
		 "the value (all its shots); the two flags come from its after-screens. Labels are "
		 "hypotheses."
		 % (inp["schema"], inp["sha256"], inp["label"]),
		 "", "| Event | Value | message | menu | combat | map-view | other | starts combat | "
		 "menu or encounter |", "|---:|---:|---:|---:|---:|---:|---:|---|---|"]
	for e in doc["events"]:
		s = e.get("screen_class")
		if s is None:
			L.append("| %d | %d | - | - | - | - | - | not in JSON | not in JSON |"
					 % (e["index"], e["value"]))
			continue
		c = s["classes"]
		L.append("| %d | %d | %d | %d | %d | %d | %d | %s | %s |" % (
			e["index"], e["value"], c["message"], c["menu"], c["combat"], c["map-view"],
			c["other"], "yes" if s["starts_combat_observed"] else "no",
			"yes" if s["menu_or_encounter_observed"] else "no"))
	L += ["", "## Loss report: observed screen class", ""]
	if sc["loss_report"]:
		for n in sc["loss_report"]:
			who = ("event %s" % ", ".join(str(i) for i in n["events"])) if n["events"] \
				else "no event built"
			L.append("- value %d (%s): %s." % (n["value"], who, n["line"]))
	else:
		L.append("- none: no plane-2 value of this install has a combat or menu after-screen.")
	return L


def _picture_cell(s: Optional[dict]) -> str:
	if s is None:
		return "none"
	if s["status"] == "picture":
		return "%s block %d" % (s["family"], s["block_id"])
	return "conflict: " + " / ".join("%s block %d (%d shots)" % (c["family"], c["block_id"],
																 c["shots"])
									 for c in s["candidates"])


def _picture_section(doc: dict) -> list[str]:
	"""The observed-picture section and its loss-report lines (only with --pictures; the
	default report has none of it)."""
	op = doc.get("observed_picture")
	if op is None:
		return []
	inp = doc["inputs"]["pictures"]
	listed = set(inp["values_listed"])
	L = ["", "## Observed picture (--pictures)", "",
		 "From %s, sha256 %s (label %s). Each picture is the one the picture-match tool found "
		 "in the value's after-shots (match score: the lowest pixel agreement of its matched "
		 "shots). A hint only: the FRUA picture binding of the event is not converted."
		 % (inp["schema"], inp["sha256"], inp["label"]),
		 "", "| Event | Value | Picture | Match score | Shots |", "|---:|---:|---|---:|---:|"]
	for e in doc["events"]:
		s = e.get("observed_picture")
		if s is None and e["value"] not in listed:
			L.append("| %d | %d | not in JSON | - | - |" % (e["index"], e["value"]))
			continue
		if s is None:
			L.append("| %d | %d | none | - | - |" % (e["index"], e["value"]))
		elif s["status"] == "picture":
			L.append("| %d | %d | %s | %s | %d |" % (
				e["index"], e["value"], _picture_cell(s),
				"%.4f" % s["match_score"] if s["match_score"] is not None else "-", s["shots"]))
		else:
			L.append("| %d | %d | %s | - | %d |" % (
				e["index"], e["value"], _picture_cell(s),
				sum(c["shots"] for c in s["candidates"])))
	L += ["", "## Loss report: observed picture", ""]
	if op["loss_report"]:
		for n in op["loss_report"]:
			L.append("- event %d (value %d): %s." % (n["event"], n["value"], n["line"]))
	else:
		L.append("- none: no event of this build has an observed picture in the JSON.")
	return L


def render_md(doc: dict) -> str:
	L = [
		"# Observed-text events, area 2 block 20 (Tier A)",
		"",
		"Status: %s. Labels: hypothesis, observed-only. Nothing here was loaded or run by OpenUA."
		% doc["status"],
		"",
		"## Observation, not a decoded trigger",
		"",
		doc["observation"],
		"",
		"## Result",
		"",
		"- Events built: %d of %d (ENCR slots)." % (doc["counts"]["events_built"], MAX_EVENTS),
		"- Cells hooked: %d of %d nonzero plane-2 cells (%d not converted)."
		% (doc["counts"]["cells_hooked"], doc["counts"]["nonzero_plane2_cells"],
		   doc["counts"]["cells_not_converted"]),
		"- Bytes used: STRG body %d of %d bytes (%d string slots of %d); ENCR %d of %d bytes."
		% (doc["limits"]["strg_body_used_bytes"], STRG_BODY_CAP, doc["limits"]["strg_slots_used"],
		   STRG_MAX_STR, 20 * doc["counts"]["events_built"], MAX_EVENTS * 20),
		"- Tier A: **%s**. Tier C: %s." % (doc["tier_a"], doc["tier_c"]),
		"- `playable: false`.",
	] + _result_extra(doc) + _start_extra(doc) + [
		"",
		"## Events (each labelled observed-only)",
		"",
		"| Event | Value | Cells | Thin | Ok walks | String (chars) |",
		"|---:|---:|---:|---|---:|---|",
	]
	for e in doc["events"]:
		L.append("| %d | %d | %d | %s | %d | %s (%d) |" % (
			e["index"], e["value"], e["cells_hooked"], "yes" if e["thin"] else "no",
			e["ok_walks"], e["string"].replace("|", "/"), e["chars"]))
	L += _screen_section(doc) + _picture_section(doc)
	L += ["", "## Not converted (every nonzero plane-2 cell not converted)", ""]
	if doc["not_converted"]:
		L += ["| Value | Cells | Reason | Detail |", "|---:|---:|---|---|"]
		for n in doc["not_converted"]:
			L.append("| %d | %d | %s | %s |" % (n["value"], n["cells"], n["reason"],
													n["detail"].replace("|", "/")))
	else:
		L.append("- none")
	L += ["", "## Kept but thin (fewer than %d specific-string ok walks)" % THIN_BELOW, ""]
	if doc["kept_thin"]:
		for t in doc["kept_thin"]:
			L.append("- value %d: %d specific walk(s), %d cell(s) hooked (kept)."
					 % (t["value"], t["specific_walks"], t["cells"]))
	else:
		L.append("- none")
	L += ["", "## Strings not fitted (size)", ""]
	if doc["strings_not_fitted"]:
		for s in doc["strings_not_fitted"]:
			L.append("- value %d: %s" % (s["value"], s["detail"]))
	else:
		L.append("- none: every convertible string fits the STRG limits.")
	L += ["", "## Limits", ""]
	lim = doc["limits"]
	L.append("- STRG: %d slots, body %d of %d bytes; 254 packed bytes per string (337 characters)."
			 % (STRG_MAX_STR, lim["strg_body_used_bytes"], STRG_BODY_CAP))
	L.append("- ENCR: %d events. Stopped on a limit: %s." % (MAX_EVENTS,
															 "yes" if lim["stopped_on_limit"] else "no"))
	L += ["", "## Checks", "", "| Check | Status | Detail |", "|---|---|---|"]
	for c in doc["checks"]:
		L.append("| `%s` | %s | %s |" % (c["id"], c["status"], c["detail"].replace("|", "/")))
	L += ["", "tier-a: %s" % doc["tier_a"], "", "tier-c: %s" % doc["tier_c"], "",
		  "## Not established", ""]
	L += ["- " + t for t in doc["not_established"]]
	L += ["", "## Limitations", ""]
	L += ["- " + t for t in doc["limitations"]]
	return "\n".join(L) + "\n"


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Observed Pool of Radiance text -> message events on area 2 block 20 "
					"(Tier A; playable: false). Reads the install and the table; writes --out.")
	ap.add_argument("--install", required=True, metavar="DIR",
					help="the Pool of Radiance folder or its POOLRAD subfolder (read only)")
	ap.add_argument("--table", metavar="FILE", default=str(DEFAULT_TABLE),
					help="observed-text table JSON (default: data/work/por-observed-text-table/)")
	ap.add_argument("--out", required=True, metavar="DIR",
					help="new or empty folder inside a folder named data")
	ap.add_argument("--sharing", choices=SHARING_MODES, default=SHARED,
					help="shared (default): one event per value; per-cell: one event per "
						 "hooked cell, capped at 100 ENCR slots")
	ap.add_argument("--start", metavar="X,Y,F", default=None,
					help="optional start cell (column X, row Y, facing 0/2/4/6), built by "
						 "tools/por_to_frua; omitted = unbound, as before")
	ap.add_argument("--allow-hooked-start", action="store_true",
					help="build even if an event hooks the --start cell (its text would show "
						 "on placement; docs/por-frua-event-hook.md, U2)")
	ap.add_argument("--screen-class", metavar="JSON", default=None,
					help="optional observed-screen-class JSON (tools/por_observed_screen_class.py,"
						 " schema openua.por-observed-screen-class). Labels each event with its "
						 "screen class and adds loss-report lines for combat/menu screens; "
						 "omitted = no labels, as before")
	ap.add_argument("--pictures", metavar="JSON", default=None,
					help="optional event-picture-match JSON (tools/por_event_picture_match.py,"
						 " schema openua.por-event-picture-match). Adds each event's observed "
						 "picture and one loss-report line per event with a picture (a hint "
						 "only); omitted = no pictures, as before")
	ap.add_argument("--pic-bindings", metavar="JSON", default=None,
					help="optional picture binding table (schema openua.pic-bindings v1, "
						 "tools/gfx_pic_binding.py; docs/gfx-p1-converter-fixes.md). A message "
						 "whose text is bound gets byte 6 = pic and byte 7 = 128 (the PIC arm). "
						 "Stock-id and per-id-file warnings go in the report. Omitted = no "
						 "picture, byte-identical to before")
	args = ap.parse_args(argv)
	try:
		doc = run(Path(args.install), Path(args.table), Path(args.out), sharing=args.sharing,
				  start_text=args.start, allow_hooked_start=args.allow_hooked_start,
				  screen_class_path=Path(args.screen_class) if args.screen_class else None,
				  pictures_path=Path(args.pictures) if args.pictures else None,
				  pic_bindings_path=Path(args.pic_bindings) if args.pic_bindings else None)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	for c in doc["checks"]:
		print("  %-4s  %-30s  %s" % (c["status"].upper(), c["id"], c["detail"]))
	print("events built: %d; cells hooked: %d; not converted: %d cells"
		  % (doc["counts"]["events_built"], doc["counts"]["cells_hooked"],
			 doc["counts"]["cells_not_converted"]))
	if doc["sharing"] == PER_CELL:
		print("sharing: per-cell; cells unhooked by the event cap: %d"
			  % doc["counts"]["not_converted_by_reason"].get(R_CAP, 0))
	sc = doc["base_design"].get("start_cell")
	if sc is not None:
		print("start: bound x=%d y=%d facing %s (from --start); hooked: %s"
			  % (sc["x"], sc["y"], pm.facing_name(sc["facing"]), "yes" if sc["hooked"] else "no"))
	if "screen_class" in doc:
		sc = doc["screen_class"]
		print("screen class: %d value(s) in the JSON; flagged values: %s (loss-report lines: %d)"
			  % (doc["inputs"]["screen_class"]["values"],
				 ", ".join(str(v) for v in sc["flagged_values"]) or "none",
				 len(sc["loss_report"])))
	if "observed_picture" in doc:
		op = doc["observed_picture"]
		print("pictures: %d value(s) in the JSON; events with a picture: %s (loss-report "
			  "lines: %d)" % (len(doc["inputs"]["pictures"]["values_listed"]),
							  ", ".join(str(i) for i in op["events_with_picture"]) or "none",
							  len(op["loss_report"])))
	print("tier-a: %s (loader-equivalent host checks; engine NOT run)" % doc["tier_a"])
	print("tier-c: %s" % doc["tier_c"])
	print("playable: false")
	return 0 if doc["tier_a"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
