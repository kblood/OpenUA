#!/usr/bin/env python3
"""Pool of Radiance New Phlan (GEO3/0) observed text -> FRUA message events, area 11 (T12.14).

Status: NEW PHLAN TEXT EVENT GENERATOR (GEO3/0 observed text, area 11; playable: false).
Nothing here runs OpenUA, the 68k engine or an emulator. `verdict: pass` means the checks
below passed on the written bytes, and nothing more.

What it does
  A. Matches the on-screen text of the observed GEO3/0 plane-2 values to ECL3.DAX payloads.
     The screen text is a changed RAM run: present in the AFTER dump of one step and absent
     from the BEFORE dump. Each piece of a value's text is a payload decoded from the
     install with the 6-bit codec (tools/por_ecl_text_diagnostic.decode_payload). A piece is
     FULL when the whole decode lies in the changed run, and FRAGMENT when only a part of the
     decode lies in it (at least MIN_EVIDENCE characters). Only block ids and operand offsets
     are written in this tool; the text itself is always the install's decode.
  B. Adds one message event per matched value to area 11 (GEO011.DAT of a design copy),
     hooked on every GEO3/0 cell that carries the value, except cells that already hold a
     hook (the passage landing at PoR (0,4) is one of them and keeps its hook).
  C. Checks the written bytes (walls, zone, flags, hooks, events, strings, files), reads them
     back, and rebuilds them once more to confirm they are deterministic.

Block mapping
  tools/por_text_gate.default_ecl maps GEO3/0 to ECL3/0. The texts of values 25, 26 and 135
  are in ECL3/0; the texts of 155 and 156 are in ECL3/8. That is reported, not corrected.

Payloads beyond the census walk
  tools/por_ecl_strings walks each block until its first framing failure. The texts of
  values 25, 26 and 135 sit beyond that stop in ECL3/0, so tools/por_text_event.read_payload
  refuses them. This tool reads every 0x80 string header of each decoded block, labels each
  candidate with its census frame where one exists, and says `beyond census walk` otherwise.

Inputs (read only)
  --install DIR  the Pool of Radiance folder (or its POOLRAD subfolder). Default: the
                 OPENUA_POR_INSTALL folder when that variable is set.
  --design DIR   a folder holding GEO011.DAT (the whole-game module's area 11). Default:
                 data/work/por-game-module/run-events/PORGAME.DSN. Every other file is copied.
  --runs DIR     the transition live runs (default data/work/por-transition-live): the
                 records.json walks run2-newphlan and run3-newphlan, plus the explicit run1
                 pair (EXPLICIT_PAIRS, run1 has no records.json).
  --out DIR      new or empty folder inside a folder named `data`, not inside the design or
                 the install. Written: OUT/<design name>/ (the design copy), OUT/newphlan-events.json
                 and OUT/newphlan-events.md.

Exit codes
  0  verdict pass          1  verdict fail (outputs written; the failing checks are named)
  2  refusal: a named error, nothing written
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import por_ecl as pe  # noqa: E402
import por_ecl_strings as ps  # noqa: E402
import por_ecl_text_diagnostic as diag  # noqa: E402
import por_game_module as pgm  # noqa: E402
import por_observed_events as oe  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import por_text_event as pte  # noqa: E402
import por_to_frua as pf  # noqa: E402
import por_transition_events as tte  # noqa: E402
from por_walls import resolve_archive  # noqa: E402
from geo import Geo, GeoError  # noqa: E402

SCHEMA = "openua.por-newphlan-events"
SCHEMA_VERSION = 1
TOOL = "tools/por_newphlan_events.py"
STATUS = "NEW PHLAN TEXT EVENT GENERATOR (GEO3/0 observed text, area 11; playable: false)"
LABEL = "observed-only"
MAPPING_LABEL = "hypothesis"
GEO_AREA = 3                      # PoR GEO3/0 = FRUA area 11 (por_game_module.MODULE_TABLE)
GEO_BLOCK = 0
FRUA_AREA = 11
ECL_AREA = 3                      # ECL3.DAX
GEO_NAME = "GEO011.DAT"
DATA_DIR_NAME = "data"
ENV_INSTALL = "OPENUA_POR_INSTALL"
DEFAULT_DESIGN = REPO / "data" / "work" / "por-game-module" / "run-events" / "PORGAME.DSN"
DEFAULT_RUNS = REPO / "data" / "work" / "por-transition-live"
OUT_JSON = "newphlan-events.json"
OUT_MD = "newphlan-events.md"
RECORD_RUNS = ("run2-newphlan", "run3-newphlan")
MIN_OVERLAP = rtd.DEFAULT_MIN_OVERLAP     # 8: the shortest changed run or decode that counts
MIN_EVIDENCE = 12                         # a piece needs at least this many matched characters
MIN_CANDIDATE = 8
STRING_OP = 0x80                          # inline string operand: 0x80, length, payload
MAX_EVENTS = 100                          # ENCR slots (geo.MAX_EVENTS)
PASS = "pass"
FAIL = "fail"
KIND_FULL = "full"
KIND_FRAGMENT = "fragment"
ST_FULL = "full"
ST_FRAGMENT = "fragment"
ST_NONE = "not-matched"
CONVERT_STATUSES = (ST_FULL, ST_FRAGMENT)

# Plane-2 value -> the ECL payloads that carry its text, as (ECL block id, operand offset).
# The offset is where the 0x80 string header sits in the decoded block. The text is the
# install's decode there; the RAM evidence is checked against it.
PIECES = {
	25: [(0, 0x11DB)],                    # gateway
	26: [(0, 0x12D8)],                    # outside the city hall
	135: [(0, 0x07D3), (0, 0x1119)],      # temple prompt: a sentence, then the question
	155: [(8, 0x0180)],                   # enter the city hall
	156: [(8, 0x023F)],                   # outside the clerk's office
}
# The RAM pairs. run1 has no records.json: its gateway step is 02-before -> 03-after, as
# docs/por-transition-live.md records (the gateway text is absent from 02-before).
EXPLICIT_PAIRS = [
	{"run": "run1", "before": "02-before.bin", "after": "03-after.bin",
	 "x": 0, "y": 4, "facing": 2, "value": 25,
	 "source": "explicit: run1 gateway step (docs/por-transition-live.md)"},
]

OBSERVATION = (
	"Each matched value is an OBSERVATION: a changed RAM run after one step, matched to an "
	"ECL3 payload byte for byte. The link 'this plane-2 value shows this text' is observed-only. "
	"How the engine reaches a message event is not established."
)
LIMITATIONS = [
	"A match shows that the RAM text equals the install's decode. It does not show that the "
	"game reads that payload for this event.",
	"A FRAGMENT match means only part of the decode is in a changed RAM run. Value 135's first "
	"sentence is one such piece: its start was overwritten by the YES/NO bar on the screen.",
	"Cells of a value that were not walked get the same text (the value selects the text): "
	"a hypothesis.",
	"A cell that already has a hook gets no text event. The passage landing keeps its hook, "
	"so the value-25 text is not placed.",
]
NOT_ESTABLISHED = [
	"how a plane-2 value selects a message event in the original engine (only the pairing)",
	"whether a message event fires on entering a cell in the FRUA engine",
	"the YES/NO outcome and the healing effect of the temple (not converted)",
	"the facing change to S on entering PoR (4,4) (not converted)",
	"the ECL block of values 155 and 156 (ECL3/8 observed; the default rule says ECL3/0)",
]
LOSS_TEMPLE = ("temple (value 135): only the prompt text is converted; the YES/NO bar and the "
			   "healing outcome are not reproduced")
LOSS_FACING = ("facing change on entering PoR (4,4) (value 155): the party turned from E to S "
			   "without a turn key; not reproduced")


class Refusal(Exception):
	"""A named refusal: bad input, bad arguments, or an unsafe output location."""


def _sha(data: bytes) -> str:
	return hashlib.sha256(data).hexdigest()


def _need(cond: bool, msg: str) -> None:
	if not cond:
		raise Refusal(msg)


def _check(checks: list, cid: str, ok: bool, detail: str) -> None:
	checks.append({"id": cid, "status": PASS if ok else FAIL, "detail": detail})


# --------------------------------------------------------------------------
# RAM pairs and dumps (read only)
# --------------------------------------------------------------------------

def _records(run_dir: Path) -> list[dict]:
	path = run_dir / "records.json"
	_need(path.is_file(), "records.json not found in %s" % run_dir.name)
	try:
		recs = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		raise Refusal("records.json is not valid JSON in %s" % run_dir.name)
	_need(isinstance(recs, list), "records.json in %s is not a list" % run_dir.name)
	for r in recs:
		for key in ("shot", "x", "y", "facing", "byte_1b4b1", "cell_plane2", "ram_sha256"):
			_need(key in r, "records.json in %s: a record has no %r" % (run_dir.name, key))
	return recs


def record_pairs(runs: Path) -> list[dict]:
	"""Every (before, after) pair of one step onto a nonzero plane-2 value. A walk is the shot
	letter (A, B, ...); a new walk starts with a reload, so it never pairs with the last one."""
	pairs: list[dict] = []
	for ex in EXPLICIT_PAIRS:
		pairs.append(dict(ex, before_sha=None, after_sha=None))
	for run in RECORD_RUNS:
		walks: dict[str, list[dict]] = {}
		for r in _records(runs / run):
			walks.setdefault(str(r["shot"]).split("-")[0], []).append(r)
		for letter in sorted(walks):
			seq = walks[letter]
			for prev, cur in zip(seq, seq[1:]):
				v = cur["byte_1b4b1"]
				if v and v != prev["byte_1b4b1"]:
					pairs.append({"run": run, "before": prev["shot"] + ".bin",
								  "after": cur["shot"] + ".bin", "x": cur["x"], "y": cur["y"],
								  "facing": cur["facing"], "value": v,
								  "source": "records.json walk %s" % letter,
								  "before_sha": prev["ram_sha256"],
								  "after_sha": cur["ram_sha256"]})
	return pairs


def load_dump(run_dir: Path, name: str, want_sha: Optional[str]) -> bytes:
	path = run_dir / name
	_need(path.is_file(), "RAM dump not found: %s/%s" % (run_dir.name, name))
	data = path.read_bytes()
	_need(len(data) == rtd.DUMP_SIZE, "RAM dump %s/%s is %d bytes; expected %d"
		  % (run_dir.name, name, len(data), rtd.DUMP_SIZE))
	if want_sha is not None:
		_need(_sha(data) == want_sha, "RAM dump %s/%s does not match its records.json sha256"
			  % (run_dir.name, name))
	return data


# --------------------------------------------------------------------------
# ECL3 blocks: decoded bytes, census labels, every 0x80 string header (read only)
# --------------------------------------------------------------------------

def ecl_index(install: Path) -> dict:
	path = resolve_archive(install, "ECL", ECL_AREA)
	_need(path is not None, "ECL%d.DAX not found in the install or its POOLRAD folder" % ECL_AREA)
	data = path.read_bytes()
	rec, frames, skipped, _diags = ps.census_archive(path, path.name)
	_need(rec["container"] == "ok", "%s container error" % path.name)
	entries, base = pe.parse_dax(data)
	ids = [e.block_id for e in entries]
	_need(len(ids) == len(set(ids)), "%s repeats a block id; refusing to choose" % path.name)
	census = {b["toc_index"]: b.get("decoded_sha256") for b in rec["blocks"]}
	frames_at: dict[tuple[int, int], list[dict]] = {}
	for f in frames:
		frames_at.setdefault((f["toc_index"], f["operand_offset"]), []).append(f)
	stops: dict[int, list[dict]] = {}
	for s in skipped:
		stops.setdefault(s["toc_index"], []).append(s)
	blocks: dict[str, dict] = {}
	candidates: list[dict] = []
	for e in entries:
		comp = data[base + e.data_offset: base + e.data_offset + e.comp_size]
		block = pe.rle_decode(comp, e.raw_size)
		blocks[str(e.block_id)] = {
			"toc_index": e.index, "raw_size": e.raw_size,
			"decoded_sha256": _sha(block),
			"census_agrees": census.get(e.index) == _sha(block),
		}
		for i in range(len(block) - 1):
			n = block[i + 1]
			if block[i] != STRING_OP or n == 0 or i + 2 + n > len(block):
				continue
			payload = block[i + 2:i + 2 + n]
			text = diag.decode_payload(payload)["text"]
			if len(text) < MIN_CANDIDATE:
				continue
			fr = frames_at.get((e.index, i), [])
			if fr:
				label = "census frame (%s)" % ", ".join(sorted({f["framing"] for f in fr}))
				census_ok = all(f["payload_sha256"] == _sha(payload) for f in fr)
			else:
				census_ok = None
				st = stops.get(e.index, [])
				if st and all(i > s["block_offset"] for s in st):
					label = "beyond census walk: " + "; ".join(
						"%s stops at %d (%s)" % (s["framing"], s["block_offset"], s["reason"])
						for s in sorted(st, key=lambda s: s["framing"]))
				else:
					label = "inside census walk, not a frame"
			candidates.append({"block_id": e.block_id, "operand_offset": i,
							   "declared_length": n, "text": text,
							   "payload_sha256": _sha(payload), "framing": label,
							   "census_agrees": census_ok})
	by_key = {(c["block_id"], c["operand_offset"]): c for c in candidates}
	return {"archive": path.name, "file_sha256": _sha(data), "blocks": blocks,
			"candidates": candidates, "by_key": by_key}


# --------------------------------------------------------------------------
# Matching one changed RAM run to the decodes
# --------------------------------------------------------------------------

def match_run(run_text: str, candidates: list[dict]) -> list[dict]:
	"""FULL: the whole decode lies inside the run. FRAGMENT: the longest common substring of
	the decode and the run is at least MIN_OVERLAP characters (`piece` is that substring)."""
	hits = []
	for c in candidates:
		t = c["text"]
		if len(t) < MIN_OVERLAP:
			continue
		if t in run_text:
			hits.append({"kind": KIND_FULL, "piece": t, "candidate": c})
			continue
		m = difflib.SequenceMatcher(None, t, run_text, autojunk=False).find_longest_match(
			0, len(t), 0, len(run_text))
		if m.size >= MIN_OVERLAP:
			hits.append({"kind": KIND_FRAGMENT, "piece": t[m.a:m.a + m.size], "candidate": c})
	return hits


def pair_hits(before: bytes, after: bytes, candidates: list[dict]) -> tuple[list[dict], dict]:
	cls = rtd.classify_changes(before, after, rtd.DEFAULT_MIN_LEN, False)
	hits: list[dict] = []
	for run in cls["changed"]:
		for h in match_run(run["text"], candidates):
			c = h["candidate"]
			hits.append({
				"kind": h["kind"],
				"block_id": c["block_id"],
				"operand_offset": c["operand_offset"],
				"declared_length": c["declared_length"],
				"piece_chars": len(h["piece"]),
				"decode_chars": len(c["text"]),
				"run_offset": run["offset"],
				"run_chars": run["length"],
				"present_before": h["piece"].encode("ascii") in before,
				"framing": c["framing"],
			})
	summary = {"before_runs": cls["before_runs"], "after_runs": cls["after_runs"],
			   "changed_runs": len(cls["changed"])}
	return hits, summary


def verify_value(value: int, pair_hit_lists: list[tuple[int, list[dict]]]) -> dict:
	"""A value is matched in a pair when every one of its pieces has a NEW hit (absent from the
	before dump) of at least MIN_EVIDENCE characters. FULL when every piece is FULL in some
	such pair; FRAGMENT when the matched pairs have at least one FRAGMENT piece."""
	matched: list[dict] = []
	for pair_index, hits in pair_hit_lists:
		per_piece = []
		for block_id, off in PIECES[value]:
			ok = [h for h in hits if h["block_id"] == block_id and h["operand_offset"] == off
				  and not h["present_before"] and h["piece_chars"] >= MIN_EVIDENCE]
			best = None
			if any(h["kind"] == KIND_FULL for h in ok):
				best = KIND_FULL
			elif ok:
				best = KIND_FRAGMENT
			per_piece.append({"block_id": block_id, "operand_offset": off, "best": best,
							  "piece_chars": max((h["piece_chars"] for h in ok), default=0)})
		if all(p["best"] for p in per_piece):
			matched.append({"pair_index": pair_index, "pieces": per_piece,
							"full": all(p["best"] == KIND_FULL for p in per_piece)})
	if not matched:
		status = ST_NONE
	elif any(m["full"] for m in matched):
		status = ST_FULL
	else:
		status = ST_FRAGMENT
	return {"value": value, "status": status, "pairs": matched}


# --------------------------------------------------------------------------
# The design: GEO011, reserved cells, cells by value
# --------------------------------------------------------------------------

def install_cells(install: Path) -> dict[int, list[tuple[int, int]]]:
	"""Nonzero plane-2 values of GEO3/0 with their PoR (x, y) cells (read only)."""
	try:
		src = pf.read_source_block(install, GEO_AREA, GEO_BLOCK)
	except pf.Refusal as exc:
		raise Refusal(str(exc))
	by_value: dict[int, list[tuple[int, int]]] = {}
	for c in src["cells"]:
		v = c["planes"][2]
		if v:
			by_value.setdefault(v, []).append((c["x"], c["y"]))
	for v in by_value:
		by_value[v].sort(key=lambda xy: (xy[1], xy[0]))
	return by_value


def reserved_cells(base: Geo) -> dict[tuple[int, int], str]:
	"""PoR (x, y) cells that keep their hook: every hooked FRUA cell of the design (a passage
	or any other event), and the GEO3/0 cells of the module's transitions."""
	out: dict[tuple[int, int], str] = {}
	for col in range(base.width):
		for row in range(base.height):
			sp = base.cell_special(col, row)
			if sp:
				out[(row, col)] = "already hooked in the design: event %d (type %d)" % (
					sp - 1, base.event_type(sp - 1))
	for tr in tte.DEFAULT_MANIFEST["transitions"]:
		if tr["from"]["por_geo"] == GEO_AREA and tr["from"]["por_block"] == GEO_BLOCK:
			out.setdefault(tuple(tr["from"]["por_cell"]),
						   "transition %s: the passage cell keeps its hook" % tr["id"])
		if tr["to"]["por_geo"] == GEO_AREA and tr["to"]["por_block"] == GEO_BLOCK:
			out.setdefault(tuple(tr["to"]["landing"]),
						   "transition %s: the landing keeps its hook" % tr["id"])
	return out


# --------------------------------------------------------------------------
# Building the GEO bytes (through tools/por_observed_events.write_event)
# --------------------------------------------------------------------------

def build_events(base_bytes: bytes, index: dict, verdicts: dict, by_value: dict,
				 reserved: dict, observed: dict) -> dict:
	"""One message event per converted value, hooked on the value's eligible cells (shared
	mode). Returns the new bytes, the event records, the skipped cells and the loss lines."""
	out = base_bytes
	events: list[dict] = []
	not_converted: list[dict] = []
	skipped: list[dict] = []
	for v in sorted(PIECES):
		vd = verdicts[v]
		cells = by_value.get(v, [])
		if vd["status"] not in CONVERT_STATUSES:
			not_converted.append({"value": v, "reason": "no RAM match (%s)" % vd["status"],
								  "cells": [list(c) for c in cells]})
			continue
		eligible = []
		for c in cells:
			if c in reserved:
				skipped.append({"value": v, "por_cell": list(c), "reason": reserved[c]})
			else:
				eligible.append(c)
		if not eligible:
			not_converted.append({"value": v, "reason": "every cell of the value is reserved",
								  "cells": [list(c) for c in cells]})
			continue
		parts = [index["by_key"][(b, o)] for b, o in PIECES[v]]
		text, transforms = _fit("".join(p["text"] for p in parts))
		try:
			out, ev, s_idx = oe.write_event(out, text, eligible)
		except GeoError as exc:
			raise Refusal("value %d: %s" % (v, exc))
		events.append({
			"index": ev, "string_index": s_idx, "text_id": s_idx + 1,
			"value": v, "string": text, "chars": len(text),
			"packed_bytes": pte.packed_len(len(text)),
			"cells_hooked": len(eligible), "cell_hook_value": ev + 1,
			"por_cells": [[x, y] for (x, y) in eligible],
			"frua_cells": [[y, x] for (x, y) in eligible],
			"observed_cells": [list(c) for c in observed.get(v, [])],
			"label": LABEL, "hypothesis": True, "mapping_label": MAPPING_LABEL,
			"text_status": vd["status"],
			"pieces": [{"block_id": p["block_id"], "operand_offset": p["operand_offset"],
						"declared_length": p["declared_length"], "chars": len(p["text"]),
						"payload_sha256": p["payload_sha256"], "framing": p["framing"]}
					   for p in (index["by_key"][(b, o)] for b, o in PIECES[v])],
			"transformations": transforms,
		})
	return {"bytes": out, "events": events, "not_converted": not_converted,
			"skipped_cells": skipped}


def _fit(decoded: str) -> tuple[str, list[dict]]:
	try:
		return pte.fit_text(decoded, allow_truncate=False)
	except pte.Refusal as exc:
		raise Refusal(str(exc))


def cell_bytes(g: Geo) -> list[bytes]:
	"""The six bytes of every cell, in (col, row) order."""
	return [bytes(g.cell(c, r)) for c in range(g.width) for r in range(g.height)]


# --------------------------------------------------------------------------
# Checks on the written folder (read back)
# --------------------------------------------------------------------------

def verify_out(folder: Path, design: Path, base_bytes: bytes, built: dict, index: dict,
			   verified: bytes, rebuilt: bytes, pair_rows: list[dict],
			   by_value: dict, reserved: dict) -> list[dict]:
	checks: list[dict] = []
	on_disk = {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.is_file()}
	src_files = {p.name: p.read_bytes() for p in sorted(design.iterdir()) if p.is_file()}
	_check(checks, "files-exact", sorted(on_disk) == sorted(src_files),
		   "design copy holds the same %d files as the input design" % len(src_files))
	others = [n for n in src_files if n.upper() != GEO_NAME.upper()]
	_check(checks, "other-files-copied", all(on_disk.get(n) == src_files[n] for n in others),
		   "every other design file is a byte copy of the input")
	disk = on_disk.get(GEO_NAME, b"")
	_check(checks, "written-matches-verified", disk == verified,
		   "GEO011.DAT on disk equals the bytes verified in memory")
	_check(checks, "deterministic-rebuild", rebuilt == verified,
		   "a second build from the same inputs gives identical bytes")
	base = Geo.parse(base_bytes)
	g = Geo.parse(disk)
	events = built["events"]
	_check(checks, "geo-round-trip", g.build() == disk,
		   "geo.Geo.parse then build() reproduces the GEO on disk")
	_check(checks, "hdr-unchanged", bytes(g.hdr) == bytes(base.hdr),
		   "HDR (dims, entry points, art binding) is the input design's")
	# Walls, zone and flags: only byte 4 (the hook) of a cell may change.
	old_cells, new_cells = cell_bytes(base), cell_bytes(g)
	only_hook = all(o[:4] == n[:4] and o[5] == n[5] for o, n in zip(old_cells, new_cells))
	_check(checks, "walls-zone-flags-unchanged", only_hook,
		   "walls, zone and flags (cell bytes 0-3 and 5) of all %d cells equal the input's"
		   % len(old_cells))
	base_hooks = {(c, r): base.cell_special(c, r) for c in range(base.width)
				  for r in range(base.height) if base.cell_special(c, r)}
	new_hooks = {(c, r): g.cell_special(c, r) for c in range(g.width)
				 for r in range(g.height) if g.cell_special(c, r)}
	expect = dict(base_hooks)
	for e in events:
		for col, row in e["frua_cells"]:
			expect[(col, row)] = e["index"] + 1
	_check(checks, "hooks-read-back", new_hooks == expect,
		   "%d hooked cells read back: the input's %d (passage included) plus %d new"
		   % (len(new_hooks), len(base_hooks), len(expect) - len(base_hooks)))
	_check(checks, "existing-hooks-kept",
		   all(new_hooks.get(k) == v for k, v in base_hooks.items()),
		   "every hook of the input design reads back unchanged")
	reserved_frua = {(y, x) for (x, y) in reserved}
	_check(checks, "reserved-cells-not-hooked",
		   not any((c, r) in reserved_frua for e in events for (c, r) in e["frua_cells"]),
		   "no new hook sits on a reserved cell (%s)"
		   % ", ".join("PoR (%d,%d)" % c for c in sorted(reserved)))
	base_used = [i for i in range(MAX_EVENTS) if any(base.event(i))]
	_check(checks, "existing-events-kept",
		   all(g.event(i) == base.event(i) for i in base_used),
		   "the input's %d event(s) read back byte for byte" % len(base_used))
	_check(checks, "event-type-message",
		   all(g.event_type(e["index"]) == pte.EVENT_MESSAGE
			   and g.message(e["index"])["lines"] == [e["text_id"]] for e in events),
		   "%d new event(s): type 2 (%s), each names its own text id"
		   % (len(events), pte.EVENT_MESSAGE_NAME))
	strings = g.strg_read()
	base_strings = base.strg_read()
	_check(checks, "strg-text-readback",
		   all(strings[i] == base_strings[i] for i in range(len(base_strings)) if base_strings[i])
		   and all(strings[e["string_index"]] == e["string"] for e in events),
		   "input strings unchanged; each new string reads back exactly")
	_check(checks, "strg-round-trip-bytes",
		   bytes(Geo.parse(disk).strg) == bytes(g.strg), "STRG bytes re-read reproduce")
	# ENCR: event record i is bytes 20*i .. 20*i+19; only the new records may change.
	new_records = {e["index"] for e in events}
	encr_changed = [i for i, (a, b) in enumerate(zip(base.encr, g.encr)) if a != b]
	_check(checks, "encr-changes-new-records-only",
		   all(i // 20 in new_records for i in encr_changed),
		   "ENCR bytes changed: %d, all inside the %d new event record(s)"
		   % (len(encr_changed), len(events)))
	# Each hooked cell carries its event's value in the install; each RAM pair's cell carries
	# the value its record names.
	cells_ok = all(tuple(c) in set(by_value.get(e["value"], []))
				   for e in events for c in e["por_cells"])
	_check(checks, "cells-carry-the-value", cells_ok,
		   "every hooked PoR cell has its event's plane-2 value in the install")
	_check(checks, "observed-cells-in-install",
		   all(p["install_value"] == p["value"]
			   and tuple(p["observed"]) in set(by_value.get(p["value"], []))
			   for p in pair_rows),
		   "each RAM pair's cell carries the plane-2 value its record names (%d pair(s))"
		   % len(pair_rows))
	_check(checks, "pieces-matched",
		   bool(events) and all(e["text_status"] in CONVERT_STATUSES for e in events),
		   "every converted value has its pieces matched in RAM (%s)"
		   % (", ".join("%d %s" % (e["value"], e["text_status"]) for e in events)
			  or "no event written"))
	_check(checks, "string-equals-install-decode",
		   all(_fit("".join(p["text"] for p in (index["by_key"][(b, o)]
												for b, o in PIECES[e["value"]])))[0]
			   == e["string"] for e in events),
		   "each written string equals the install's decode of its pieces (fold only)")
	_check(checks, "ecl3-blocks-agree-with-census",
		   all(b["census_agrees"] for b in index["blocks"].values()),
		   "every ECL3 block's decoded sha256 equals the census walk's")
	_check(checks, "census-frames-agree",
		   all(c["census_agrees"] in (True, None) for c in index["candidates"]),
		   "every 0x80 candidate that is a census frame has the same payload bytes")
	body = sum(e["packed_bytes"] for e in events)
	_check(checks, "limits-held", len(events) <= MAX_EVENTS and body <= 6762,
		   "events %d of %d; packed string bytes %d of 6762" % (len(events), MAX_EVENTS, body))
	return checks


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def check_out(out: Path, design: Path, install: Path) -> Path:
	resolved = Path(out).resolve()
	if resolved == design.resolve() or resolved.is_relative_to(design.resolve()):
		raise Refusal("--out must not be inside the design folder")
	if resolved == install.resolve() or resolved.is_relative_to(install.resolve()):
		raise Refusal("--out must not be inside the install folder")
	if Path(out).exists():
		_need(Path(out).is_dir(), "--out exists and is not a folder")
		_need(not any(Path(out).iterdir()), "--out is not empty; choose a new or empty folder")
	_need(DATA_DIR_NAME in [p.name for p in resolved.parents],
		  "--out must lie inside a folder named %r (git-ignored)" % DATA_DIR_NAME)
	return resolved


def resolve_install(arg: Optional[str]) -> Path:
	raw = arg or os.environ.get(ENV_INSTALL)
	_need(raw is not None, "no install: pass --install or set %s" % ENV_INSTALL)
	p = Path(raw)
	_need(p.is_dir(), "install folder not found")
	return p


def _pair_rows(pairs: list[dict], runs: Path, index: dict, by_value: dict) -> list[dict]:
	"""Load each used pair's dumps, match them, and return one row per pair."""
	rows: list[dict] = []
	for p in pairs:
		if p["value"] not in PIECES:
			continue
		run_dir = runs / p["run"]
		before = load_dump(run_dir, p["before"], p["before_sha"])
		after = load_dump(run_dir, p["after"], p["after_sha"])
		hits, summary = pair_hits(before, after, index["candidates"])
		cell = (p["x"], p["y"])
		rows.append({
			"index": len(rows), "run": p["run"], "before": p["before"], "after": p["after"],
			"value": p["value"], "cell": [p["x"], p["y"]], "observed": list(cell),
			"facing": p["facing"], "source": p["source"],
			"install_value": next((v for v, cs in by_value.items() if cell in cs), 0),
			"hits": hits, "summary": summary,
		})
	return rows


def run(install: Path, design: Path, runs: Path, out: Path) -> dict:
	_need(design.is_dir(), "--design is not a folder")
	geo_path = design / GEO_NAME
	_need(geo_path.is_file(), "the design has no %s" % GEO_NAME)
	_need((GEO_AREA, GEO_BLOCK, FRUA_AREA) in pgm.MODULE_TABLE,
		  "GEO3/0 is not area 11 in tools/por_game_module.MODULE_TABLE")
	_need(runs.is_dir(), "--runs is not a folder")
	out = check_out(out, design, install)
	base_bytes = geo_path.read_bytes()
	base = Geo.parse(base_bytes)
	reserved = reserved_cells(base)
	by_value = install_cells(install)
	index = ecl_index(install)
	pair_rows = _pair_rows(record_pairs(runs), runs, index, by_value)
	verdicts = {v: verify_value(v, [(r["index"], r["hits"]) for r in pair_rows
									if r["value"] == v])
				for v in sorted(PIECES)}
	observed = {v: [tuple(r["cell"]) for r in pair_rows if r["value"] == v] for v in PIECES}
	built = build_events(base_bytes, index, verdicts, by_value, reserved, observed)
	again = build_events(base_bytes, index, verdicts, by_value, reserved, observed)
	verified = built["bytes"]
	out.mkdir(parents=True, exist_ok=True)
	dst = out / design.name
	dst.mkdir(parents=True, exist_ok=False)
	for f in sorted(design.iterdir()):
		if f.is_file():
			(dst / f.name).write_bytes(verified if f.name.upper() == GEO_NAME.upper()
									   else f.read_bytes())
	checks = verify_out(dst, design, base_bytes, built, index, verified, again["bytes"],
						pair_rows, by_value, reserved)
	verdict = FAIL if any(c["status"] == FAIL for c in checks) else PASS
	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
		"playable": False, "label": LABEL, "mapping_label": MAPPING_LABEL, "verdict": verdict,
		"design": {"folder": design.name, "geo_file": GEO_NAME,
				   "geo_sha256_before": _sha(base_bytes), "geo_sha256_after": _sha(verified),
				   "reserved_cells": [{"por_cell": list(c), "reason": r}
									  for c, r in sorted(reserved.items())]},
		"install_archive": {"name": index["archive"], "sha256": index["file_sha256"]},
		"blocks": index["blocks"],
		"pairs": pair_rows,
		"verdicts": [{"value": v, "status": verdicts[v]["status"], "pieces": PIECES[v],
					  "pairs_matched": [m["pair_index"] for m in verdicts[v]["pairs"]]}
					 for v in sorted(PIECES)],
		"events": built["events"],
		"skipped_cells": built["skipped_cells"],
		"not_converted": built["not_converted"],
		"loss": _loss_lines(built, by_value),
		"checks": checks,
		"not_established": NOT_ESTABLISHED,
		"limitations": LIMITATIONS,
		"observation": OBSERVATION,
	}
	(out / OUT_JSON).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
								encoding="utf-8")
	(out / OUT_MD).write_text(render_md(doc), encoding="utf-8")
	return doc


def _loss_lines(built: dict, by_value: dict) -> list[str]:
	lines = []
	for nc in built["not_converted"]:
		lines.append("value %d: not converted (%s)" % (nc["value"], nc["reason"]))
	for s in built["skipped_cells"]:
		lines.append("value %d at PoR (%d,%d): no event hook (%s)"
					 % (s["value"], s["por_cell"][0], s["por_cell"][1], s["reason"]))
	for v in sorted(by_value):
		if v not in PIECES:
			lines.append("value %d (%d cell(s)): not observed, not converted"
						 % (v, len(by_value[v])))
	if any(e["value"] == 135 for e in built["events"]):
		lines.append(LOSS_TEMPLE)
	lines.append(LOSS_FACING)
	return lines


def render_md(doc: dict) -> str:
	L = ["# New Phlan (GEO3/0) observed text -> FRUA events, area 11", "",
		 "Status: %s. verdict: **%s**." % (STATUS, doc["verdict"]), "", doc["observation"], "",
		 "## Matched values", "",
		 "| value | status | pieces (ECL block, offset) | pairs matched |",
		 "| ---: | --- | --- | --- |"]
	for v in doc["verdicts"]:
		pcs = ", ".join("ECL3/%d 0x%04X" % (b, o) for b, o in v["pieces"])
		L.append("| %d | %s | %s | %s |" % (v["value"], v["status"], pcs,
											 ", ".join(str(i) for i in v["pairs_matched"]) or "-"))
	L += ["", "## Pairs", "", "| # | run | before -> after | value | cell | facing | "
		  "value's pieces (new, >= %d chars) | other candidates |" % MIN_EVIDENCE,
		  "| ---: | --- | --- | ---: | --- | ---: | --- | ---: |"]
	for p in doc["pairs"]:
		own = set(PIECES[p["value"]])
		mine = ["%s ECL3/%d 0x%04X %d/%d chars" % (h["kind"], h["block_id"], h["operand_offset"],
													h["piece_chars"], h["decode_chars"])
				for h in p["hits"] if (h["block_id"], h["operand_offset"]) in own
				and not h["present_before"] and h["piece_chars"] >= MIN_EVIDENCE]
		other = sum(1 for h in p["hits"] if (h["block_id"], h["operand_offset"]) not in own
					and not h["present_before"] and h["piece_chars"] >= MIN_EVIDENCE)
		L.append("| %d | %s | %s -> %s | %d | (%d,%d) | %d | %s | %d |" % (
			p["index"], p["run"], p["before"], p["after"], p["value"], p["cell"][0],
			p["cell"][1], p["facing"], "; ".join(mine) or "-", other))
	L += ["", "## Events written", ""]
	if not doc["events"]:
		L.append("none")
	for e in doc["events"]:
		L.append("- event %d: value %d, text id %d, %d chars, %d packed bytes, hooked on %d "
				 "cell(s) %s, status %s. Text: %s" % (
					 e["index"], e["value"], e["text_id"], e["chars"], e["packed_bytes"],
					 e["cells_hooked"], e["por_cells"], e["text_status"], e["string"]))
	L += ["", "## Checks", ""]
	L += ["- %s: %s (%s)" % (c["id"], c["status"], c["detail"]) for c in doc["checks"]]
	L += ["", "## Loss report", ""] + ["- %s" % x for x in doc["loss"]]
	L += ["", "## Not established", ""] + ["- %s" % x for x in doc["not_established"]]
	L += ["", "## Limitations", ""] + ["- %s" % x for x in doc["limitations"]] + [""]
	return "\n".join(L)


def main(argv: Optional[list[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=STATUS)
	ap.add_argument("--install", default=None,
					help="Pool of Radiance folder (default: env %s)" % ENV_INSTALL)
	ap.add_argument("--design", default=str(DEFAULT_DESIGN),
					help="design folder holding GEO011.DAT")
	ap.add_argument("--runs", default=str(DEFAULT_RUNS), help="transition live runs folder")
	ap.add_argument("--out", required=True, help="new or empty folder inside a 'data' folder")
	args = ap.parse_args(argv)
	try:
		doc = run(resolve_install(args.install), Path(args.design), Path(args.runs),
				  Path(args.out))
	except (Refusal, rtd.RamDiffError, pf.Refusal, pte.Refusal, GeoError) as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	print("verdict: %s (%d events, %d checks)"
		  % (doc["verdict"], len(doc["events"]), len(doc["checks"])))
	return 0 if doc["verdict"] == PASS else 1


if __name__ == "__main__":
	sys.exit(main())
