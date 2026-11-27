#!/usr/bin/env python3
"""Pool of Radiance observed text -> FRUA message events, area 1 block 18 (Tier A).

Status: OBSERVED-TEXT EVENT GENERATOR (area 1 block 18, Tier A; playable: false).
The sibling of tools/por_observed_events.py (area 2 block 20), which is not changed.
It builds one FRUA design folder for GEO1.DAX block 18 with (a) the Tier A design that
tools/por_to_frua.py writes, and (b) one message event per OWN plane-2 value that has
exactly one specific string and at least one OK own walk (expected: values 3 and 5).
Each GEO1/18 cell that holds such a value is hooked to that value's event.

The entry event (value 128: the plaza text and its three menu strings) is NOT hooked and
NOT converted. It fires on a fresh area entry, which has no cell, so it is recorded in the
sidecar and the loss report only.

Nothing here runs OpenUA or the 68k engine, loads the design, or shows that any message
appears in play. `tier-a: pass` means the structural checks passed on the written bytes,
and nothing more. Tier C (OpenUA on real data) is `not-run`.

The link "this plane-2 value in this cell shows this string" is an OBSERVATION from the
event-probe runs, read through tools/por_text_gate.py and tools/por_observed_text_table_a1.py.
It is NOT a decoded ECL trigger. Every event is labelled `observed-only` in the sidecar and
the report, and every event is a `hypothesis`.

What is reused and what is not (read from tools/por_observed_events.py)
  Reused by import, unchanged:
    por_observed_events.write_event        one message event per call (via por_text_event)
    por_observed_events.check_census        the table's census against the install (adapter)
    por_observed_events.fit_for_storage     the STRG text as stored (no truncation)
    por_observed_events.verify              the Tier A checks on the written folder
    por_observed_events.start_hook_events   start cell hooked by an event?
    por_observed_events.start_cell_record   the sidecar's start record
    por_observed_events.parse_start_arg     --start X,Y,F through por_to_frua
    por_observed_events.tier_verdict        pass / fail
  Written here, because the area-2 versions are hard-wired to GEO2/20 (AREA = 2, BLOCK = 20,
  the block key "GEO2.DAX/20", the area-2 table shape with generic_prompt flags and
  all-walk counts, and a start check that requires start_area == 2):
    load_table, install_plane, decode_string, classify, the event record, the start
    readback check, the report.

Inputs
  --install DIR    the Pool of Radiance folder (or its POOLRAD subfolder). Read only.
  --table FILE     the observed-text table JSON of tools/por_observed_text_table_a1.py
                   (schema openua.por-observed-text-table-a1). Default:
                   data/work/por-observed-text-table-a1/observed-text-table-a1.json
  --out DIR        new or empty folder inside a folder named `data`, not inside the
                   install. Written: OUT/base/ (the tools/por_to_frua design, as called),
                   OUT/POR1B18.DSN/ (the design with the events), OUT/observed-events.json
                   and OUT/observed-events.md.
  --start X,Y,F    optional start cell, built by tools/por_to_frua; omitted = unbound.
  --allow-hooked-start  build even if an event hooks the --start cell (needs --start).

Rules (the table's own rules, read from the table JSON)
  own walk          an ok walk whose after-byte equals the cell's own plane-2 value
  convert           at least one ok OWN walk AND exactly one distinct specific string in
                    those walks. Not the entry value 128.
  no text observed  at least one ok OWN walk, and no text in any of them
  conflict          at least one ok OWN walk, and two or more distinct specific strings
  entry event       value 128 (its OWN walks carry the entry text; see above)
  observed only in a failed record
                    no ok OWN walk, but a failed record shows its own text
  entry-masked only ok walks exist, but all are ENTRY-masked (the entry event ran instead
                    of the cell's own event), and no OWN text is known
  unknown           no ok walk and no failed record (none in the GEO1/18 data)
  thin              fewer than 3 specific-string OWN walks. Kept, and flagged.

Limits (STRG 400 slots and 6,762 body bytes; 254 packed bytes per string; ENCR 100
events). Nothing is truncated to make a value fit; a value that does not fit stops the
sequence, and every later value is reported.

Outputs (deterministic: no timestamps, no absolute paths)
  OUT/observed-events.json   schema openua.por-observed-events-a1 (sidecar, labels)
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
import shutil
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_dsn_load_smoke as pls  # noqa: E402
import por_game001 as pg  # noqa: E402
import por_map as pm  # noqa: E402
import por_observed_events as poe  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import por_text_event as pte  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import MAX_EVENTS, STRG_BODY_CAP, STRG_MAX_STR, Geo, GeoError  # noqa: E402

SCHEMA = "openua.por-observed-events-a1"
SCHEMA_VERSION = 1
TOOL = "tools/por_observed_events_a1.py"
STATUS = "OBSERVED-TEXT EVENT GENERATOR (area 1 block 18, Tier A; playable: false)"
TABLE_SCHEMA = "openua.por-observed-text-table-a1"
TABLE_TOOL = "tools/por_observed_text_table_a1.py"
AREA = 1
BLOCK = 18
GEO_FILE = "GEO1.DAX"
BLOCK_KEY = "GEO1.DAX/18"
ECL_BLOCK = "ECL1.DAX/18"
ENTRY_VALUE = 128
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
DEFAULT_TABLE = REPO / "data" / "work" / "por-observed-text-table-a1" / "observed-text-table-a1.json"
INSTALL_LABEL = "Pool of Radiance (POOLRAD)"

R_NO_TEXT = "no text observed"
R_CONFLICT = "conflict"
R_ENTRY = "entry event"
R_FAILED = "observed only in a failed record"
R_MASKED = "entry-masked only"
R_UNKNOWN = "unknown"
R_NOT_IN_TABLE = "not in table"
R_DECODE = "decode"
R_SIZE = "size"

ENTRY_LINE = "entry event, fires first on a fresh entry, not converted"
ENTRY_NOT_HOOKED = "A one-off area entry has no cell, so the entry event is not hooked"
FAILED_LINE = "observed only in a failed record, not converted"

OBSERVATION = (
	"The link 'this plane-2 value in this GEO1/18 cell shows this string' is an OBSERVATION "
	"from live probes (data/work/por-text runs, joined through the text gate and "
	"tools/por_observed_text_table_a1.py). It is NOT a decoded ECL trigger. The cell hook is "
	"this tool's placement: every cell that holds a converted value is hooked to that "
	"value's event. How an event id maps to ECL code is NOT established. Nothing here was "
	"loaded or run by OpenUA, and no emulator was used."
)

LIMITATIONS = [
	"Nothing was loaded or run by OpenUA. The checks are loader-equivalent host readings of "
	"the written bytes (tools/por_dsn_load_smoke.py) and a read-back through tools/geo.py. "
	"A pass does not show that any message appears in play.",
	"Every event is observed-only: the value-to-string pair is an observation. The event id "
	"to ECL code mapping is NOT established, so no event is tied to the script that uses it.",
	"Every hooked cell is hooked by its plane-2 value alone. The converted values each have "
	"ONE OK own walk (value 3: 1 walk, value 5: 1 walk), so their hooks rest on one observation each.",
	"The cell placement (PoR (x, y) -> FRUA (col=y, row=x)) is the unvalidated transpose fit, "
	"the same convention as the area-2 tool.",
	"Strings are the install's 6-bit zero-skip decode of ECL1.DAX block 18, matched exactly to "
	"the table. The codec is verified only for this block.",
	"The event uses the default condition (always) and fires on every entry (once_only is "
	"false), which the original may not do.",
	"No string is truncated. A string over the FRUA limit is reported under strings_not_fitted.",
	"Thin events (fewer than 3 specific-string OWN walks) are kept and flagged, not removed.",
	"The entry event (value 128) is not hooked and not converted: a one-off area entry has no "
	"cell, and how the engine would fire it is not established.",
	"Tier C is not-run: nothing here shows OpenUA shows these messages on the cells.",
]

LIMITATIONS_START = [
	"Start cell (--start): the design binds the start through tools/por_to_frua, as its Tier A "
	"design does. The start is the caller's choice, not the install's. Whether the engine places "
	"the party on a hooked start cell and fires its text there is not established "
	"(docs/por-frua-event-hook.md, U2); the start cell is refused when hooked unless "
	"--allow-hooked-start is given.",
]

NOT_ESTABLISHED = [
	"How an event id maps to ECL code (N1 in docs/por-event-conversion-options.md).",
	"Whether an OpenUA design runs a message event on entry (N8; Tier C).",
	"Whether the entry event (value 128) can be represented in a FRUA design at all: it fires on "
	"a fresh area entry, which has no cell (docs/por-frua-event-hook.md, E7).",
	"Whether the text depends on state beyond the cell (N4), or on re-entry and facing (N5).",
	"Whether the cell placement (PoR (x, y) -> FRUA (col=y, row=x)) is the right one.",
]


class Refusal(Exception):
	"""A named refusal: the inputs cannot be used, and nothing is written."""


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _check(checks: list, cid: str, ok: bool, detail: str) -> None:
	checks.append({"id": cid, "status": PASS if ok else FAIL, "detail": detail})


# --------------------------------------------------------------------------
# The observed-text table, GEO1/18 (read only)
# --------------------------------------------------------------------------

def load_table(path: Path) -> tuple[dict, dict]:
	"""Return (the whole table document, {value: entry}). Refuses any other table."""
	try:
		raw = Path(path).read_bytes()
		doc = json.loads(raw.decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--table cannot be read as JSON: %s" % exc)
	if not isinstance(doc, dict) or doc.get("schema") != TABLE_SCHEMA:
		raise Refusal("--table is not a %s document" % TABLE_SCHEMA)
	if doc.get("tool") != TABLE_TOOL:
		raise Refusal("--table was not written by %s" % TABLE_TOOL)
	if doc.get("label") != "hypothesis" or doc.get("playable") is not False:
		raise Refusal("--table must be labelled hypothesis with playable false")
	if doc.get("ecl_block") != ECL_BLOCK:
		raise Refusal("--table names ECL block %r, expected %s" % (doc.get("ecl_block"), ECL_BLOCK))
	geo = doc.get("geo")
	if not isinstance(geo, dict) or geo.get("file") != GEO_FILE or geo.get("block") != BLOCK:
		raise Refusal("--table has no %s block %d" % (GEO_FILE, BLOCK))
	rows = doc.get("values")
	if not isinstance(rows, list):
		raise Refusal("--table has no values list")
	by_value: dict[int, dict] = {}
	for e in rows:
		if not isinstance(e, dict) or not isinstance(e.get("value"), int):
			raise Refusal("--table has a values entry without an integer value")
		if e["value"] in by_value:
			raise Refusal("--table lists value %d twice" % e["value"])
		by_value[e["value"]] = e
	doc["_sha256"] = _sha(raw)
	return doc, by_value


def entry_texts(doc: dict) -> list[str]:
	"""The four entry strings (the rules block of the table)."""
	texts = (doc.get("rules") or {}).get("entry_text")
	if not isinstance(texts, list) or len(texts) != 4:
		raise Refusal("--table rules.entry_text must list the four entry strings")
	return list(texts)


def classify(value: int, entry: Optional[dict]) -> dict:
	"""Decide one plane-2 value (not the entry value): convert, or a named reason."""
	if entry is None:
		return {"decision": R_NOT_IN_TABLE}
	if int(entry.get("entry_text_in_own", 0)) and value != ENTRY_VALUE:
		raise Refusal("table value %d has the entry text in its OWN walks; the rule allows that "
					  "for value %d only" % (value, ENTRY_VALUE))
	own = int(entry.get("own_walks", 0))
	ok = int(entry.get("ok_walks", 0))
	spec = [s["text"] for s in entry.get("strings", [])]
	failed = entry.get("failed_own_walks") or []
	if own >= 1:
		if not spec:
			return {"decision": R_NO_TEXT, "own_walks": own, "ok_walks": ok}
		if len(spec) > 1:
			return {"decision": R_CONFLICT, "strings": spec, "own_walks": own, "ok_walks": ok}
		walks = int(entry.get("own_specific_walks", 0))
		return {"decision": "convert", "text": spec[0], "thin": walks < THIN_BELOW,
				"own_walks": own, "specific_walks": walks, "ok_walks": ok}
	if failed:
		return {"decision": R_FAILED, "failed": failed, "ok_walks": ok}
	if ok >= 1:
		return {"decision": R_MASKED, "ok_walks": ok}
	return {"decision": R_UNKNOWN, "ok_walks": ok}


# --------------------------------------------------------------------------
# The install: plane-2 census of GEO1/18 (read only)
# --------------------------------------------------------------------------

def install_plane(install: Path) -> dict:
	"""GEO1.DAX block 18 decoded by tools/por_to_frua (read only): the source block and the
	cells of each nonzero plane-2 value, in (y, x) order."""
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


def census_adapter(doc: dict) -> dict:
	"""The table's GEO1/18 census in the shape poe.check_census reads."""
	geo = doc["geo"]
	return {"geo_raw_sha256": geo["raw_sha256"], "nonzero_cells": geo["nonzero_cells"],
			"values": [{"value": e["value"], "geo_cells": e["geo_cells"]} for e in doc["values"]]}


def decode_string(install: Path, text: str) -> dict:
	"""The string as the install decodes it from ECL1.DAX block 18, with its source (read only)."""
	_prov, payloads = rtd.block_payloads(install, AREA, BLOCK)
	hits = [p for p in payloads if p["candidates"].get("6bit-zero-skip") == text]
	if not hits:
		raise Refusal("no ECL%d.DAX block %d payload decodes to the table string %r"
					  % (AREA, BLOCK, text[:40]))
	try:
		got = pte.read_payload(install, AREA, BLOCK, hits[0]["operand_offset"])
	except pte.Refusal as exc:
		raise Refusal(str(exc))
	if got["text"] != text:
		raise Refusal("install decode at offset %d disagrees with the table string"
					  % hits[0]["operand_offset"])
	return got


# --------------------------------------------------------------------------
# The event record and the start readback (area 1)
# --------------------------------------------------------------------------

def event_record(v: int, cells: list[tuple[int, int]], ev: int, s_idx: int, text: str,
				 transforms: list[dict], got: dict, d: dict, entry: dict) -> dict:
	"""The sidecar record of one message event hooked on `cells` (PoR (x, y))."""
	return {
		"index": ev, "string_index": s_idx, "text_id": s_idx + 1,
		"value": v, "string": text, "chars": len(text),
		"packed_bytes": pte.packed_len(len(text)),
		"cells_hooked": len(cells), "cell_hook_value": ev + 1,
		"por_cells": [[x, y] for (x, y) in cells],
		"frua_cells": [[y, x] for (x, y) in cells],
		"label": LABEL, "hypothesis": True,
		"source_runs": list(entry.get("runs", [])),
		"ok_walks": d["ok_walks"], "own_walks": d["own_walks"],
		"specific_walks": d["specific_walks"], "thin": d["thin"],
		"entry_masked_walks": int(entry.get("entry_masked_walks", 0)),
		"transformations": transforms,
		"source": {"archive": got["archive"], "block_id": got["block_id"],
				   "archive_sha256": got["archive_sha256"],
				   "payload_sha256": got["payload_sha256"],
				   "operand_offset": got["operand_offset"],
				   "declared_length": got["declared_length"],
				   "framings": got["framings"], "decoder": got["decoder"]},
	}


def entry_event_record(doc: dict, by_value: dict, cells: list[tuple[int, int]],
						install: Path) -> dict:
	"""The entry event (value 128): recorded, decoded from the install, NOT hooked."""
	texts = entry_texts(doc)
	plaza = [t for t in texts if t.startswith("THE PLAZA AHEAD")]
	if len(plaza) != 1:
		raise Refusal("the entry strings do not name one plaza text")
	menus = [t for t in texts if t != plaza[0]]
	table_texts = sorted(s["text"] for s in by_value[ENTRY_VALUE]["strings"])
	if table_texts != sorted(texts):
		raise Refusal("value %d's OWN texts in the table are not the four entry strings"
					  % ENTRY_VALUE)
	decoded = {}
	for t in texts:
		got = decode_string(install, t)
		decoded[t] = {"archive": got["archive"], "operand_offset": got["operand_offset"]}
	return {
		"value": ENTRY_VALUE, "cells": len(cells),
		"por_cells": [[x, y] for (x, y) in cells],
		"plaza_text": plaza[0], "menu_strings": menus,
		"decoded_from_install": decoded,
		"hooked": False, "label": LABEL, "hypothesis": True,
		"line": ENTRY_LINE, "not_hooked_because": ENTRY_NOT_HOOKED,
	}


def start_readback_checks(checks: list, on_disk: dict, game_name: str, geo_name: str, g: Geo,
						  start: tuple[int, int, int], base_start_check: Optional[dict]) -> None:
	"""Only with --start: GEO entry 0 and GAME001 as written, for area 1. (The area-2 start
	check asserts area 2, so it is not reused.) And the base design's own start readback."""
	try:
		fields = pg.parse_game001(on_disk[game_name])
	except (KeyError, pg.Game001Error):
		fields = None
	read = tuple(g.entry_point(0))
	game_ok = (fields is not None and fields["start_area"] == AREA and fields["start_entry"] == 1)
	_check(checks, "start-readback", game_ok and read == tuple(start),
		   "GEO entry 0 reads (x=%d, y=%d, facing %d); GAME001 start area %s, entry %s; written "
		   "(x=%d, y=%d, facing %d), area %d, entry 1"
		   % (read[0], read[1], read[2], "-" if fields is None else fields["start_area"],
			  "-" if fields is None else fields["start_entry"], start[0], start[1], start[2], AREA))
	carried = base_start_check is not None and base_start_check["status"] == PASS
	_check(checks, "base-start-readback", carried,
		   "tools/por_to_frua base design start-readback: %s"
		   % ("not available" if base_start_check is None else base_start_check["status"]))


def entry_cells_unhooked(checks: list, g: Geo, entry: dict) -> None:
	"""The entry event's cells carry no hook in the written GEO (it is not converted)."""
	bad = [c for c in entry["por_cells"] if g.cell_special(c[1], c[0])]
	_check(checks, "entry-cells-unhooked", not bad,
		   "%d entry-event cell(s) (value %d) carry no hook; the entry event is not converted"
		   % (len(entry["por_cells"]), ENTRY_VALUE))


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def decide_values(plane_by_value: dict, by_value: dict) -> list[dict]:
	"""Decide every nonzero plane-2 value, in observed-value order: {value, cells, decision}.
	The entry value (128) is decided R_ENTRY; the others by classify()."""
	decisions = []
	for v in sorted(plane_by_value):
		cells = plane_by_value[v]
		if v == ENTRY_VALUE:
			d = {"decision": R_ENTRY}
		else:
			d = classify(v, by_value.get(v))
		decisions.append({"value": v, "cells": cells, "decision": d})
	return decisions


def convert_values(install: Path, decisions: list[dict], by_value: dict, table: dict,
				   base_bytes: bytes) -> dict:
	"""Place the convertible values on the base GEO bytes, in observed-value order. Returns
	{"cur", "events", "not_converted", "size_stop"}. Refusals of a decode are recorded per value.
	Nothing is written."""
	cur = base_bytes
	events: list[dict] = []
	not_converted: list[dict] = []
	size_stop: Optional[dict] = None
	for item in decisions:
		v, cells, d = item["value"], item["cells"], item["decision"]
		entry_row = by_value.get(v)
		if d["decision"] == R_ENTRY:
			not_converted.append({"value": v, "cells": len(cells), "reason": R_ENTRY,
								  "detail": ENTRY_LINE + ". " + ENTRY_NOT_HOOKED + ".",
								  "texts": entry_texts(table)})
			continue
		if d["decision"] != "convert":
			reason = d["decision"]
			texts: list[str] = []
			if reason == R_NO_TEXT:
				detail = ("the own event was observed in %d ok walk(s) with no text"
						  % d["own_walks"])
			elif reason == R_FAILED:
				texts = [t for f in d["failed"] for t in f["texts"]]
				detail = "%s: %s" % (FAILED_LINE, "; ".join(
					"record %s#%d (%s): %s" % (f["run"], f["index"], f["reason"],
											   " | ".join("'%s'" % t for t in f["texts"]))
					for f in d["failed"]))
			elif reason == R_MASKED:
				detail = ("no OWN ok walk: %d ok walk(s), all ENTRY-masked (the entry event ran "
						  "instead of the cell's own event)" % d["ok_walks"])
			elif reason == R_CONFLICT:
				texts = d["strings"]
				detail = "two distinct specific strings observed: " + " | ".join(
					"'%s'" % t for t in d["strings"])
			elif reason == R_UNKNOWN:
				detail = "no ok walk and no failed record for this value"
			else:
				detail = "the value is not in the table"
			not_converted.append({"value": v, "cells": len(cells), "reason": reason,
								  "detail": detail, "texts": texts})
			continue
		if size_stop is not None:
			not_converted.append({"value": v, "cells": len(cells), "reason": R_SIZE,
								  "detail": "not reached: value %d did not fit (%s)"
								  % (size_stop["value"], size_stop["detail"]), "texts": []})
			continue
		try:
			got = decode_string(install, d["text"])
		except Refusal as exc:
			not_converted.append({"value": v, "cells": len(cells), "reason": R_DECODE,
								  "detail": str(exc), "texts": []})
			continue
		try:
			text, transforms = poe.fit_for_storage(got["text"])
		except GeoError as exc:
			size_stop = {"value": v, "detail": str(exc)}
			not_converted.append({"value": v, "cells": len(cells), "reason": R_SIZE,
								  "detail": str(exc), "texts": []})
			continue
		try:
			new, ev, s_idx = poe.write_event(cur, text, cells)
		except GeoError as exc:
			size_stop = {"value": v, "detail": str(exc)}
			not_converted.append({"value": v, "cells": len(cells), "reason": R_SIZE,
								  "detail": str(exc), "texts": []})
			continue
		cur = new
		events.append(event_record(v, cells, ev, s_idx, text, transforms, got, d, entry_row))
	return {"cur": cur, "events": events, "not_converted": not_converted,
			"size_stop": size_stop}


def run(install: Path, table_path: Path, out: Path, start_text: Optional[str] = None,
		allow_hooked_start: bool = False) -> dict:
	if allow_hooked_start and start_text is None:
		raise Refusal("--allow-hooked-start needs --start X,Y,F")
	try:
		start = poe.parse_start_arg(start_text)
	except poe.Refusal as exc:
		raise Refusal(str(exc))
	install = Path(install)
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	try:
		out_dir = pf.check_outdir(install, Path(out))
	except pf.Refusal as exc:
		raise Refusal(str(exc))
	table, by_value = load_table(Path(table_path))
	plane = install_plane(install)
	try:
		census = poe.check_census(census_adapter(table), plane["src"], plane["by_value"])
	except poe.Refusal as exc:
		raise Refusal(str(exc))

	# The entry event (128): decoded and recorded, never hooked. Decoded before the base
	# design is written, so a refusal here leaves no folder behind.
	entry = entry_event_record(table, by_value, plane["by_value"].get(ENTRY_VALUE, []), install) \
		if ENTRY_VALUE in plane["by_value"] else None

	# The Tier A base design: tools/por_to_frua.generate, called (area 1, block 18).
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

	decisions = decide_values(plane["by_value"], by_value)
	base_bytes = base_geo.build()
	conv = convert_values(install, decisions, by_value, table, base_bytes)
	cur, events = conv["cur"], conv["events"]
	not_converted, size_stop = conv["not_converted"], conv["size_stop"]

	# A start cell that an event hooks would show its text on placement (U2). Refused unless
	# --allow-hooked-start; the base folder is removed again on refusal.
	start_cell = None
	if start is not None:
		hooked = poe.start_hook_events(events, start)
		allow = allow_hooked_start
		if hooked and not allow:
			shutil.rmtree(out_dir / BASE_DIR)
			raise Refusal(
				"start cell (%d,%d) is hooked by event %s (value %s): the party would meet that "
				"text on placement (docs/por-frua-event-hook.md, U2). Pass --allow-hooked-start "
				"to build it anyway, or choose another start cell."
				% (start[0], start[1], ", ".join(str(e["index"]) for e in hooked),
				   ", ".join(str(e["value"]) for e in hooked)))
		start_cell = poe.start_cell_record(plane["src"], start, base_ctx, hooked, allow)

	out_files = dict(base["files"])
	out_files[base["geo_name"]] = cur
	folder = out_dir / base["name"]
	folder.mkdir()
	for name, data in out_files.items():
		(folder / name).write_bytes(data)
	smoke = pls.validate_folder(folder)
	checks = poe.verify(folder, base["files"], base["geo_name"], base["game_name"], events,
						base_geo, base_ctx["verdict"], smoke)
	on_disk_geo = Geo.parse((folder / base["geo_name"]).read_bytes())
	if start is not None:
		on_disk = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
		base_start = [c for c in base_ctx["checks"] if c["id"] == "start-readback"][0]
		start_readback_checks(checks, on_disk, base["game_name"], base["geo_name"],
							  on_disk_geo, start, base_start)
	if entry is not None:
		entry_cells_unhooked(checks, on_disk_geo, entry)
	verdict = poe.tier_verdict(checks)

	doc = build_doc(table=table, census=census, plane_sha=plane["src"]["dax_sha256"],
					plane_src=plane["src"], base_ctx=base_ctx, base=base, events=events,
					not_converted=not_converted, size_stop=size_stop, checks=checks,
					smoke=smoke, verdict=verdict, out_files=out_files, decisions=decisions,
					by_value=by_value, entry=entry, start_cell=start_cell)
	(out_dir / OUT_JSON).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
									encoding="utf-8")
	(out_dir / OUT_MD).write_text(render_md(doc), encoding="utf-8")
	return doc


def build_doc(*, table, census, plane_sha, plane_src, base_ctx, base, events, not_converted,
			  size_stop, checks, smoke, verdict, out_files, decisions, by_value, entry,
			  start_cell) -> dict:
	converted_cells = sum(e["cells_hooked"] for e in events)
	base_design = {"folder": base["name"], "tier_a": base_ctx["verdict"], "start": None,
				   "files_out_base": sorted(base["files"])}
	limitations = list(LIMITATIONS)
	if start_cell is not None:
		base_design["start"] = [start_cell["x"], start_cell["y"], start_cell["facing"]]
		base_design["start_cell"] = start_cell
		limitations += LIMITATIONS_START
	rows = {e["string_index"]: e["packed_bytes"] for e in events}
	nonzero = census["nonzero_cells"]
	reasons: dict[str, int] = {}
	for n in not_converted:
		reasons[n["reason"]] = reasons.get(n["reason"], 0) + n["cells"]
	per_value = []
	for d in decisions:
		e = by_value.get(d["value"]) or {}
		per_value.append({
			"value": d["value"], "install_cells": len(d["cells"]),
			"table_ok_walks": int(e.get("ok_walks", 0)), "table_own_walks": int(e.get("own_walks", 0)),
			"decision": d["decision"]["decision"],
		})
	kept_thin = [{"value": e["value"], "specific_walks": e["specific_walks"],
				  "cells": e["cells_hooked"]} for e in events if e["thin"]]
	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"playable": False, "label": LABEL, "hypothesis": True,
		"runtime_loaded": False, "engine_executed": False,
		"observation": OBSERVATION,
		"inputs": {
			"install": INSTALL_LABEL, "geo_file": GEO_FILE, "geo_block": BLOCK,
			"geo_block_sha256": census["block_sha256"], "geo_file_sha256": plane_sha,
			"table": {"schema": table["schema"], "label": table.get("label"),
					  "tool": table.get("tool"), "sha256": table["_sha256"]},
			"table_run_inputs": table.get("inputs", []),
		},
		"base_design": base_design,
		"design": {"folder": base["name"], "files": {
			n: {"bytes": len(b), "sha256": _sha(b)} for n, b in sorted(out_files.items())}},
		"events": events,
		"entry_event": entry,
		"counts": {
			"nonzero_plane2_cells": nonzero,
			"values_nonzero": census["values"],
			"events_built": len(events),
			"cells_hooked": converted_cells,
			"cells_not_converted": nonzero - converted_cells,
			"not_converted_by_reason": reasons,
			"thin_events_kept": len(kept_thin),
		},
		"per_value": per_value,
		"not_converted": not_converted,
		"kept_thin": kept_thin,
		"strings_not_fitted": ([{"value": size_stop["value"], "reason": R_SIZE,
								 "detail": size_stop["detail"]}] if size_stop else []),
		"limits": {
			"events_max": MAX_EVENTS, "events_used": len(events),
			"strg_slots_max": STRG_MAX_STR, "strg_slots_used": len(rows),
			"strg_body_max_bytes": STRG_BODY_CAP, "strg_body_used_bytes": sum(rows.values()),
			"string_max_packed_bytes": 254, "stopped_on_limit": size_stop is not None,
		},
		"checks": checks,
		"loader_smoke": {"verdict": smoke["verdict"],
						 "checks": [{"id": c["id"], "status": c["status"]} for c in smoke["checks"]]},
		"tier_a": verdict,
		"tier_c": TIER_C,
		"not_established": NOT_ESTABLISHED,
		"limitations": limitations,
	}
	return doc


def _start_line(doc: dict) -> list[str]:
	sc = doc["base_design"].get("start_cell")
	if sc is None:
		return []
	return ["- Start: bound at x=%d, y=%d, facing %s (code %d), from --start. Plane-2 value there: "
			"%d. Hooked: %s (%s)."
			% (sc["x"], sc["y"], pm.facing_name(sc["facing"]), sc["facing"], sc["plane2_value"],
			   "yes" if sc["hooked"] else "no", sc["policy"])]


def render_md(doc: dict) -> str:
	e = doc["entry_event"]
	L = [
		"# Observed-text events, area 1 block 18 (Tier A)",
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
		"- Events built: %d (ENCR slots: %d). Each is a value with one specific OWN string and at "
		"least one OK OWN walk." % (doc["counts"]["events_built"], MAX_EVENTS),
		"- Cells hooked: %d of %d nonzero plane-2 cells (%d not converted)."
		% (doc["counts"]["cells_hooked"], doc["counts"]["nonzero_plane2_cells"],
		   doc["counts"]["cells_not_converted"]),
		"- Bytes used: STRG body %d of %d bytes (%d string slots of %d); ENCR %d of %d bytes."
		% (doc["limits"]["strg_body_used_bytes"], STRG_BODY_CAP, doc["limits"]["strg_slots_used"],
		   STRG_MAX_STR, 20 * doc["counts"]["events_built"], MAX_EVENTS * 20),
		"- Entry event (value %d): %s. %s." % (e["value"], ENTRY_LINE, ENTRY_NOT_HOOKED),
		"- Tier A: **%s**. Tier C: %s." % (doc["tier_a"], doc["tier_c"]),
		"- `playable: false`.",
	] + _start_line(doc) + [
		"",
		"## Events (each labelled observed-only)",
		"",
		"| Event | Value | Cells | Thin | Own ok walks | String (chars) |",
		"|---:|---:|---:|---|---:|---|",
	]
	for ev in doc["events"]:
		L.append("| %d | %d | %d | %s | %d | %s (%d) |" % (
			ev["index"], ev["value"], ev["cells_hooked"], "yes" if ev["thin"] else "no",
			ev["own_walks"], ev["string"].replace("|", "/"), ev["chars"]))
	if not doc["events"]:
		L.append("| - | - | - | - | - | none |")
	L += ["", "## Entry event (recorded, not hooked)", "",
		  "- Value %d, %d cell(s) at %s: %s." % (
			  e["value"], e["cells"], ", ".join("(%d,%d)" % (x, y) for x, y in e["por_cells"]),
			  ENTRY_LINE),
		  "- Plaza text: %s" % e["plaza_text"],
		  "- Menu strings: " + " / ".join(e["menu_strings"]),
		  "- Not hooked: %s." % ENTRY_NOT_HOOKED,
		  "", "## Per value (install census of GEO1/18, and the table's walks)", "",
		  "| Value | Install cells | Table ok walks | Table OWN walks | Decision |",
		  "|---:|---:|---:|---:|---|"]
	for p in doc["per_value"]:
		L.append("| %d | %d | %d | %d | %s |" % (p["value"], p["install_cells"],
													p["table_ok_walks"], p["table_own_walks"],
													p["decision"]))
	L += ["", "## Loss report: every nonzero plane-2 cell not converted", ""]
	if doc["not_converted"]:
		L += ["| Value | Cells | Reason | Detail |", "|---:|---:|---|---|"]
		for n in doc["not_converted"]:
			L.append("| %d | %d | %s | %s |" % (n["value"], n["cells"], n["reason"],
													n["detail"].replace("|", "/")))
	else:
		L.append("- none")
	L += ["", "Reason counts (cells): " + ", ".join(
		"%s %d" % (k, v) for k, v in sorted(doc["counts"]["not_converted_by_reason"].items()))
		  + ".", ""]
	L += ["## Kept but thin (fewer than %d specific-string OWN walks)" % THIN_BELOW, ""]
	if doc["kept_thin"]:
		for t in doc["kept_thin"]:
			L.append("- value %d: %d specific OWN walk(s), %d cell(s) hooked (kept)."
					 % (t["value"], t["specific_walks"], t["cells"]))
	else:
		L.append("- none")
	L += ["", "## Strings not fitted (size)", ""]
	if doc["strings_not_fitted"]:
		for s in doc["strings_not_fitted"]:
			L.append("- value %d: %s" % (s["value"], s["detail"]))
	else:
		L.append("- none: every convertible string fits the STRG limits.")
	lim = doc["limits"]
	L += ["", "## Limits", "",
		  "- STRG: %d slots, body %d of %d bytes; 254 packed bytes per string (337 characters)."
		  % (STRG_MAX_STR, lim["strg_body_used_bytes"], STRG_BODY_CAP),
		  "- ENCR: %d events. Stopped on a limit: %s." % (MAX_EVENTS,
														  "yes" if lim["stopped_on_limit"] else "no"),
		  "", "## Checks", "", "| Check | Status | Detail |", "|---|---|---|"]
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
		description="Observed Pool of Radiance text -> message events on area 1 block 18 "
					"(Tier A; playable: false). Reads the install and the table; writes --out.")
	ap.add_argument("--install", required=True, metavar="DIR",
					help="the Pool of Radiance folder or its POOLRAD subfolder (read only)")
	ap.add_argument("--table", metavar="FILE", default=str(DEFAULT_TABLE),
					help="GEO1/18 observed-text table JSON (default: data/work/"
						 "por-observed-text-table-a1/)")
	ap.add_argument("--out", required=True, metavar="DIR",
					help="new or empty folder inside a folder named data")
	ap.add_argument("--start", metavar="X,Y,F", default=None,
					help="optional start cell (column X, row Y, facing 0/2/4/6), built by "
						 "tools/por_to_frua; omitted = unbound")
	ap.add_argument("--allow-hooked-start", action="store_true",
					help="build even if an event hooks the --start cell (docs/por-frua-event-hook.md, U2)")
	args = ap.parse_args(argv)
	try:
		doc = run(Path(args.install), Path(args.table), Path(args.out),
				  start_text=args.start, allow_hooked_start=args.allow_hooked_start)
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	for c in doc["checks"]:
		print("  %-4s  %-30s  %s" % (c["status"].upper(), c["id"], c["detail"]))
	print("events built: %d; cells hooked: %d; not converted: %d cells"
		  % (doc["counts"]["events_built"], doc["counts"]["cells_hooked"],
			 doc["counts"]["cells_not_converted"]))
	sc = doc["base_design"].get("start_cell")
	if sc is not None:
		print("start: bound x=%d y=%d facing %s (from --start); hooked: %s"
			  % (sc["x"], sc["y"], pm.facing_name(sc["facing"]), "yes" if sc["hooked"] else "no"))
	print("tier-a: %s (loader-equivalent host checks; engine NOT run)" % doc["tier_a"])
	print("tier-c: %s" % doc["tier_c"])
	print("playable: false")
	return 0 if doc["tier_a"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
