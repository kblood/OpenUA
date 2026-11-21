#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. playable: false.

Entry-flag finder (T3.20). Offline search of existing 1 MiB guest RAM dumps for bytes that hold an
"area entry already fired" state. No emulator, no writes to the run folders.

Question
  With a patched ECL1/18 save, the first step after a fresh area entry fires the ENTRY event
  (RAM byte 0x1B4B1 = 0x80, the plaza text). In the --reload-each-cell run every cell is a fresh
  entry; in the no-reload runs only the first step is. Which address changes from an "old" value
  to a "new" value exactly at the entry step and then stays at the new value?

Inputs (read only)
  * ``--root DIR``: the folder holding the event-probe run folders (default ``data/work/por-text``).
  * ``--reload-run NAME``: the --reload-each-cell run (default ``ev-geo1-18``).
  * ``--noreload-run NAME`` (repeatable): the no-reload runs (default ``ev-t316``, ``ev-t318``).
  Each run folder has ``events.json`` (schema ``openua.por-event-probe``). A record contributes a cell
  when its ``baseline`` (before) and ``after`` RAM dumps are readable (size and sha256 checked). The
  record status is NOT required: a cell with both dumps is used, and its status is reported. The
  ``after-keys`` dumps are never read.

Conditions (per address a; ``old`` and ``new`` are per run, see below)
  E  entry changed: in each no-reload run the first cell's before[a] != after[a].
  S  stays set: in each no-reload run every later cell (k >= 2) has before[a] == new and
     after[a] == new, where new = the first cell's after[a].
  A  runs agree: the first cell's old (before) and new (after) values are the same in every
     no-reload run, so the transition is one transition, not one per run.
  R  reload pattern: in the reload run EVERY cell has before[a] == old and after[a] == new.
  A candidate passes ALL of E, S, A and R, with the windows below excluded.

Excluded (never candidates)
  * 0x1B4AD..0x1B4AF: the position bytes the event probe pokes (``POKE_WINDOWS`` in por_gamelink).
  * 0x3DA10..0x3DE0F: the 1024-byte GEO buffer the probe pokes.
  * 0x1B4B1: the event byte itself. Its flags are reported separately (``event_byte``).

Chance control
  The entry role is permuted within each no-reload run: the cells of each no-reload run are shuffled
  (``random.Random(seed)``, one shuffle per pass), the first cell of the shuffled order plays the
  entry step, and E, S, A, R are recomputed. The reload run is unchanged. The chance rate is the mean
  pass count over the shuffles divided by the number of tested addresses.

Method
  A dump is one big integer with one byte per address (address 0 = most significant byte). A
  "byte field" holds 0 or 1 per address. ``changed`` is an XOR, a ``to_bytes`` and a ``bytes.translate``
  (C speed). No numpy; stdlib only.

Output: OUT/entry-flag-finder.json (schema openua.por-entry-flag-finder v1) and OUT/entry-flag-finder.md.
OUT must have an ancestor folder named data. Output is deterministic: sorted keys, no timestamps, no
absolute paths (runs are named by folder name). Exit codes: 0 ok; 2 refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[1]
SCHEMA = "openua.por-entry-flag-finder"
SCHEMA_VERSION = 1
EVENT_SCHEMA = "openua.por-event-probe"
STATUS = "HYPOTHESIS, observation-only. playable: false."
TOOL = "tools/por_entry_flag_finder.py"
DUMP_SIZE = 1048576
DGROUP_BASE = 0x14A00
EVENT_BYTE = 0x1B4B1
POS_WINDOW = (0x1B4AD, 3)
GEO_WINDOW = (0x3DA10, 1024)
FAR_POINTER = (0x1B45C, 4)
DEFAULT_RELOAD = "ev-geo1-18"
DEFAULT_NORELOAD = ("ev-t316", "ev-t318")
DEFAULT_ROOT = REPO / "data" / "work" / "por-text"
DEFAULT_OUT = REPO / "data" / "work" / "por-entry-flag-finder"
DEFAULT_SHUFFLES = 20
DEFAULT_SEED = 1
JSON_NAME = "entry-flag-finder.json"
MD_NAME = "entry-flag-finder.md"
NEAR_DISTANCE = 16
BUFFER_RUN = 4          # a candidate in a run of >= this many candidates is labelled buffer-like
EXIT_OK, EXIT_REFUSED = 0, 2
QUESTION = ("Which guest RAM byte changes from an old value to a new value at the area-entry step "
            "and stays at the new value, in the no-reload runs and in every cell of the "
            "reload-each-cell run?")

# Anchors the candidates are compared with: (name, first address, length). Hypothesis labels only.
ANCHORS = (
	("far pointer to the GEO buffer (DGROUP 0x6A5C)", FAR_POINTER[0], FAR_POINTER[1]),
	("position window poked by the probe", POS_WINDOW[0], POS_WINDOW[1]),
	("event byte 0x1B4B1 (ENTRY marker)", EVENT_BYTE, 1),
	("GEO buffer poked by the probe", GEO_WINDOW[0], GEO_WINDOW[1]),
)


class Refusal(Exception):
	"""Refused before anything is written (exit 2)."""


class SkipCell(Exception):
	"""One record is not usable; the reason is counted and the run goes on."""


# --------------------------------------------------------------------------
# Byte fields: one byte per address, held in a big int (address 0 = most significant byte)
# --------------------------------------------------------------------------

_NONZERO = bytes(0 if i == 0 else 1 for i in range(256))


@lru_cache(maxsize=None)
def ones(n: int) -> int:
	"""Byte field of all ones (1 at every address)."""
	return int.from_bytes(b"\x01" * n, "big")


def changed(x: int, y: int, n: int) -> int:
	"""Byte field: 1 where the n-byte values x and y differ at that address."""
	return int.from_bytes((x ^ y).to_bytes(n, "big").translate(_NONZERO), "big")


def same(x: int, y: int, n: int) -> int:
	"""Byte field: 1 where x and y agree at that address."""
	return ones(n) ^ changed(x, y, n)


def bit_at(mask: int, a: int, n: int) -> int:
	"""1 when the byte field ``mask`` is set at address a."""
	return (mask >> (8 * (n - 1 - a))) & 1


def exclusion_keep(n: int) -> int:
	"""Byte field: 1 at every address that may be a candidate (windows and the event byte removed)."""
	keep = bytearray(b"\x01" * n)
	for start, length in (POS_WINDOW, GEO_WINDOW, (EVENT_BYTE, 1)):
		for a in range(start, min(start + length, n)):
			keep[a] = 0
	return int.from_bytes(bytes(keep), "big")


def addresses(mask: int, n: int) -> List[int]:
	"""Addresses where the byte field is 1."""
	raw = mask.to_bytes(n, "big")
	return [m.start() for m in re.finditer(b"\x01", raw)]


# --------------------------------------------------------------------------
# Run folders
# --------------------------------------------------------------------------

def read_dump(run_dir: Path, ram: Any, n: int) -> bytes:
	if not isinstance(ram, dict) or not isinstance(ram.get("file"), str) or not ram["file"]:
		raise SkipCell("dump-not-recorded")
	base = run_dir.resolve()
	path = (run_dir / ram["file"]).resolve()
	if not path.is_relative_to(base):
		raise SkipCell("dump-outside-run-folder")
	if not path.is_file():
		raise SkipCell("dump-file-missing")
	data = path.read_bytes()
	if len(data) != n:
		raise SkipCell("dump-size")
	want = ram.get("sha256")
	if isinstance(want, str) and want and hashlib.sha256(data).hexdigest() != want:
		raise SkipCell("dump-sha-mismatch")
	return data


def load_run(run_dir: Path, n: int) -> Dict[str, Any]:
	"""The usable cells of one run folder (in record order), skip counts and the record count."""
	if not run_dir.is_dir():
		raise Refusal("run folder not found: %s" % run_dir.name)
	ev = run_dir / "events.json"
	if not ev.is_file():
		raise Refusal("events.json not found in run folder %s" % run_dir.name)
	try:
		doc = json.loads(ev.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		raise Refusal("events.json is not valid JSON in run folder %s" % run_dir.name)
	if not isinstance(doc, dict) or doc.get("schema") != EVENT_SCHEMA:
		raise Refusal("run folder %s is not an event-probe run (schema is not %s)"
		              % (run_dir.name, EVENT_SCHEMA))
	records = doc.get("records")
	if not isinstance(records, list):
		raise Refusal("events.json in %s has no records list" % run_dir.name)
	cells: List[Dict[str, Any]] = []
	skips: Dict[str, int] = {}
	for rec in records:
		if not isinstance(rec, dict):
			skips["record-not-object"] = skips.get("record-not-object", 0) + 1
			continue
		try:
			before = read_dump(run_dir, (rec.get("baseline") or {}).get("ram"), n)
			after = read_dump(run_dir, (rec.get("after") or {}).get("ram"), n)
		except SkipCell as exc:
			skips[str(exc)] = skips.get(str(exc), 0) + 1
			continue
		cells.append({"index": rec.get("index"), "status": rec.get("status"),
		              "before": before, "after": after})
	return {"cells": cells, "skipped": {k: skips[k] for k in sorted(skips)},
	        "records": len(records)}


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------

def run_masks(reload_cells: Sequence[Tuple[int, int]],
              noreload: Dict[str, Sequence[Tuple[int, int]]], n: int, keep: int) -> Dict[str, Any]:
	"""Condition masks for one ordering of the cells. Cells are (before, after) as big ints.

	``noreload`` maps run name -> ordered cells; the first run is the reference for the old/new
	values (A). Returns the masks; nothing is counted here.
	"""
	names = list(noreload)
	trans: Dict[str, Dict[str, Any]] = {}
	for nm in names:
		cells = noreload[nm]
		(b1, a1) = cells[0]
		entry = changed(b1, a1, n)
		stay = ones(n)
		for b, a in cells[1:]:
			stay &= same(b, a1, n) & same(a, a1, n)
		trans[nm] = {"entry": entry, "stay": stay, "old": b1, "new": a1}
	ref = trans[names[0]]
	agree = ones(n)
	for nm in names:
		agree &= same(trans[nm]["old"], ref["old"], n) & same(trans[nm]["new"], ref["new"], n)
	reload = ones(n)
	for b, a in reload_cells:
		reload &= same(b, ref["old"], n) & same(a, ref["new"], n)
	entry_all = ones(n)
	stay_all = ones(n)
	for nm in names:
		entry_all &= trans[nm]["entry"]
		stay_all &= trans[nm]["stay"]
	noreload_all = entry_all & stay_all & agree & keep
	return {"trans": trans, "ref": names[0], "agree": agree, "reload": reload,
	        "entry_all": entry_all, "stay_all": stay_all, "noreload_all": noreload_all,
	        "final": noreload_all & reload}


def prepare(cells: Sequence[Dict[str, Any]]) -> List[Tuple[int, int]]:
	return [(int.from_bytes(c["before"], "big"), int.from_bytes(c["after"], "big")) for c in cells]


def hexaddr(a: int) -> str:
	return "0x%06X" % a


def signed_hex(v: int) -> str:
	return ("-0x%X" if v < 0 else "0x%X") % abs(v)


def anchor_of(a: int) -> Tuple[str, int]:
	"""The nearest anchor to address a and the distance in bytes (0 inside the anchor)."""
	best: Optional[Tuple[str, int]] = None
	for name, start, length in ANCHORS:
		if start <= a < start + length:
			d = 0
		elif a < start:
			d = start - a
		else:
			d = a - (start + length - 1)
		if best is None or d < best[1]:
			best = (name, d)
	assert best is not None
	return best


def run_lengths(addrs: Sequence[int]) -> Dict[int, int]:
	"""Length of the contiguous block of candidate addresses that holds each address."""
	out: Dict[int, int] = {}
	block: List[int] = []
	for a in sorted(addrs) + [None]:
		if block and (a is None or a != block[-1] + 1):
			for x in block:
				out[x] = len(block)
			block = []
		if a is not None:
			block.append(a)
	return out


def label_candidate(a: int, run: int, new: int) -> str:
	dg = a - DGROUP_BASE
	if run >= BUFFER_RUN or not (0 <= dg < 0x10000):
		return "buffer-like"
	if run == 1 and (new in (0x00, 0x01) or bin(new).count("1") == 1):
		return "flag-like"
	return "mixed"


def build_candidates(res: Dict[str, Any], n: int, names: Sequence[str]) -> List[Dict[str, Any]]:
	final_addrs = addresses(res["final"], n)
	if not final_addrs:
		return []
	mask_bytes = {k: res[k].to_bytes(n, "big") for k in ("agree", "reload")}
	entry_bytes = {nm: res["trans"][nm]["entry"].to_bytes(n, "big") for nm in names}
	stay_bytes = {nm: res["trans"][nm]["stay"].to_bytes(n, "big") for nm in names}
	ref = res["trans"][res["ref"]]
	old_raw = ref["old"].to_bytes(n, "big")
	new_raw = ref["new"].to_bytes(n, "big")
	runs = run_lengths(final_addrs)
	out = []
	for a in final_addrs:
		name, dist = anchor_of(a)
		run = runs[a]
		new = new_raw[a]
		out.append({
			"address": hexaddr(a),
			"dgroup_offset": signed_hex(a - DGROUP_BASE),
			"old_value": "0x%02X" % old_raw[a],
			"new_value": "0x%02X" % new,
			"conditions": {
				"entry_changed": {nm: bool(entry_bytes[nm][a]) for nm in names},
				"stays_set": {nm: bool(stay_bytes[nm][a]) for nm in names},
				"runs_agree": bool(mask_bytes["agree"][a]),
				"reload_pattern": bool(mask_bytes["reload"][a]),
			},
			"passes_all": True,
			"contiguous_run": run,
			"label": label_candidate(a, run, new),
			"nearest_anchor": {"name": name, "distance": dist,
			                   "within_%d" % NEAR_DISTANCE: dist <= NEAR_DISTANCE},
		})
	return out


def event_byte_report(res: Dict[str, Any], n: int, names: Sequence[str]) -> Dict[str, Any]:
	if EVENT_BYTE >= n:
		return {"address": hexaddr(EVENT_BYTE), "in_dump": False}
	ref = res["trans"][res["ref"]]
	rep = {
		"in_dump": True,
		"address": hexaddr(EVENT_BYTE),
		"dgroup_offset": signed_hex(EVENT_BYTE - DGROUP_BASE),
		"cell1_before_value": {nm: "0x%02X" % res["trans"][nm]["old"].to_bytes(n, "big")[EVENT_BYTE]
		                       for nm in names},
		"cell1_after_value": {nm: "0x%02X" % res["trans"][nm]["new"].to_bytes(n, "big")[EVENT_BYTE]
		                      for nm in names},
		"entry_changed": {nm: bool(bit_at(res["trans"][nm]["entry"], EVENT_BYTE, n)) for nm in names},
		"stays_set": {nm: bool(bit_at(res["trans"][nm]["stay"], EVENT_BYTE, n)) for nm in names},
		"runs_agree": bool(bit_at(res["agree"], EVENT_BYTE, n)),
		"reload_pattern": bool(bit_at(res["reload"], EVENT_BYTE, n)),
		"old_value": "0x%02X" % ref["old"].to_bytes(n, "big")[EVENT_BYTE],
		"new_value": "0x%02X" % ref["new"].to_bytes(n, "big")[EVENT_BYTE],
	}
	rep["passes_all_conditions_ignoring_exclusion"] = bool(
		all(rep["entry_changed"].values()) and all(rep["stays_set"].values())
		and rep["runs_agree"] and rep["reload_pattern"])
	return rep


def counts_of(res: Dict[str, Any], keep: int, names: Sequence[str]) -> Dict[str, int]:
	out = {"entry_changed_%s" % nm: (res["trans"][nm]["entry"] & keep).bit_count() for nm in names}
	out.update({"stays_set_%s" % nm: (res["trans"][nm]["stay"] & keep).bit_count() for nm in names})
	out["runs_agree"] = (res["agree"] & keep).bit_count()
	out["reload_pattern"] = (res["reload"] & keep).bit_count()
	out["noreload_all"] = res["noreload_all"].bit_count()
	out["all_three_and_agree"] = res["final"].bit_count()
	return out


def run_finder(root: Path, reload_name: str, noreload_names: Sequence[str], out: Path,
               shuffles: int, seed: int, n: int = DUMP_SIZE, ok_only: bool = False) -> Dict[str, Any]:
	"""Full analysis. Writes nothing; see ``write_outputs``.

	``ok_only`` keeps only the records with status "ok" in the NO-RELOAD runs (sensitivity check:
	the default keeps every cell that has both dumps, including the failed ones).
	"""
	if shuffles < 0:
		raise Refusal("--shuffles must be >= 0")
	noreload_names = list(noreload_names)
	if not noreload_names:
		raise Refusal("at least one no-reload run is needed")
	if reload_name in noreload_names or len(set(noreload_names)) != len(noreload_names):
		raise Refusal("run names must be distinct")
	out = validate_out(out)
	loaded = {nm: load_run(root / nm, n) for nm in [reload_name] + noreload_names}
	if ok_only:
		for nm in noreload_names:
			loaded[nm]["cells"] = [c for c in loaded[nm]["cells"] if c["status"] == "ok"]
	for nm in noreload_names:
		if len(loaded[nm]["cells"]) < 2:
			raise Refusal("no-reload run %s needs at least two cells with dumps" % nm)
	if not loaded[reload_name]["cells"]:
		raise Refusal("reload run %s has no cell with dumps" % reload_name)

	keep = exclusion_keep(n)
	reload_cells = prepare(loaded[reload_name]["cells"])
	noreload_ints = {nm: prepare(loaded[nm]["cells"]) for nm in noreload_names}
	ident = run_masks(reload_cells, noreload_ints, n, keep)
	cands = build_candidates(ident, n, noreload_names)

	tested = keep.bit_count()
	shuffle_final: List[int] = []
	shuffle_noreload: List[int] = []
	rng = random.Random(seed)
	for _ in range(shuffles):
		# A random cell other than the true entry cell plays the entry step; the true entry cell
		# becomes a later cell. (Permuting the whole order can reproduce the true entry cell, which
		# is what the first version of this control did: it reproduced the real result by chance.)
		perm: Dict[str, List[Tuple[int, int]]] = {}
		for nm in noreload_names:
			cells = noreload_ints[nm]
			j = rng.randrange(1, len(cells))
			perm[nm] = [cells[j]] + [c for i, c in enumerate(cells) if i not in (0, j)]
		res = run_masks(reload_cells, perm, n, keep)
		shuffle_final.append(res["final"].bit_count())
		shuffle_noreload.append(res["noreload_all"].bit_count())
	mean = sum(shuffle_final) / len(shuffle_final) if shuffle_final else None
	chance_rate = (mean / tested) if (mean is not None and tested) else None
	chance_upper95 = (3.0 / (len(shuffle_final) * tested)
	                  if (shuffle_final and not any(shuffle_final) and tested) else None)

	passes = len(cands)
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"hypothesis": True,
		"observation_only": True,
		"question": QUESTION,
		"parameters": {
			"dump_size": n,
			"reload_run": reload_name,
			"noreload_runs": noreload_names,
			"reference_run": noreload_names[0],
			"status_filter": "ok-only (no-reload runs)" if ok_only else "any record with both dumps",
			"dgroup_base": hexaddr(DGROUP_BASE),
			"event_byte": hexaddr(EVENT_BYTE),
			"excluded_windows": [
				{"name": "position bytes poked by the probe", "start": hexaddr(POS_WINDOW[0]),
				 "length": POS_WINDOW[1]},
				{"name": "GEO buffer poked by the probe", "start": hexaddr(GEO_WINDOW[0]),
				 "length": GEO_WINDOW[1]},
				{"name": "event byte (reported separately)", "start": hexaddr(EVENT_BYTE),
				 "length": 1},
			],
			"tested_addresses": tested,
			"shuffles": shuffles,
			"seed": seed,
			"hypothesis_labels": {
				"flag-like": "isolated (run of 1), in DGROUP, new value 0x00/0x01 or a single bit",
				"buffer-like": "in a contiguous run of >= %d candidates, or outside DGROUP 0..0xFFFF"
				               % BUFFER_RUN,
				"mixed": "neither of the above",
			},
		},
		"runs": {nm: {"role": "reload-each-cell" if nm == reload_name else "no-reload",
		              "records": loaded[nm]["records"],
		              "cells_with_dumps": len(loaded[nm]["cells"]),
		              "cells": [{"index": c["index"], "status": c["status"]}
		                        for c in loaded[nm]["cells"]],
		              "skipped": loaded[nm]["skipped"]}
		          for nm in [reload_name] + noreload_names},
		"counts": counts_of(ident, keep, noreload_names),
		"event_byte": event_byte_report(ident, n, noreload_names),
		"chance_control": {
			"shuffles": shuffles,
			"seed": seed,
			"what_is_permuted": "per no-reload run, a random cell other than the true entry cell "
			                    "plays the entry step; the reload run is unchanged",
			"passes_per_shuffle": shuffle_final,
			"noreload_only_passes_per_shuffle": shuffle_noreload,
			"mean_passes": mean,
			"chance_rate": chance_rate,
			"chance_upper95": chance_upper95,
		},
		"passes": passes,
		"candidates": cands,
	}


def validate_out(out: Path) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("the output folder must have an ancestor folder named data")
	return out


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def render_md(rep: Dict[str, Any]) -> str:
	p = rep["parameters"]
	c = rep["counts"]
	ch = rep["chance_control"]
	eb = rep["event_byte"]
	names = [p["reference_run"]] + [n for n in p["noreload_runs"] if n != p["reference_run"]]
	lines = [
		"# Entry-flag finder (T3.20)", "",
		"Status: %s" % rep["status"], "",
		"Question: %s" % rep["question"], "",
		"Generated by `%s` (schema `%s` v%d). Offline; reads existing dumps only." % (
			rep["tool"], rep["schema"], rep["schema_version"]), "",
		"## Runs", "",
		"| Run | Role | Records | Cells with dumps | Skipped |",
		"| --- | --- | --- | --- | --- |",
	]
	for nm, r in rep["runs"].items():
		skipped = ", ".join("%s: %d" % kv for kv in r["skipped"].items()) or "none"
		lines.append("| %s | %s | %d | %d | %s |" % (nm, r["role"], r["records"],
		                                              r["cells_with_dumps"], skipped))
	lines += ["", "Cells with dumps (index, status): " + "; ".join(
		"%s: %s" % (nm, ", ".join("%s (%s)" % (x["index"], x["status"]) for x in r["cells"]))
		for nm, r in rep["runs"].items()), ""]
	lines += [
		"## Conditions and counts", "",
		"Tested addresses: %d (the 1 MiB dump minus the position window 0x1B4AD..AF, the GEO "
		"buffer 0x3DA10..0x3DE0F and the event byte 0x1B4B1)." % p["tested_addresses"], "",
		"| Condition | Addresses |", "| --- | --- |",
	]
	for k in ["entry_changed_%s" % nm for nm in names] + ["stays_set_%s" % nm for nm in names] + [
		"runs_agree", "reload_pattern", "noreload_all", "all_three_and_agree"]:
		lines.append("| %s | %d |" % (k, c[k]))
	lines += [
		"", "`noreload_all` = E and S in every no-reload run and A. `all_three_and_agree` adds R. "
		"A passes all conditions only when every row holds.", "",
		"## Event byte 0x1B4B1 (reported separately, not a candidate)", "",
	]
	if eb.get("in_dump"):
		lines += [
			"Cell 1 before (entry step): %s. Cell 1 after: %s." % (
				", ".join("%s %s" % kv for kv in eb["cell1_before_value"].items()),
				", ".join("%s %s" % kv for kv in eb["cell1_after_value"].items())),
			"", "Entry changed: %s; stays set: %s; runs agree: %s; reload pattern: %s." % (
				", ".join("%s %s" % kv for kv in eb["entry_changed"].items()),
				", ".join("%s %s" % kv for kv in eb["stays_set"].items()),
				eb["runs_agree"], eb["reload_pattern"]),
		]
	else:
		lines += ["Not inside this dump."]
	lines += [
		"", "## Chance control", "",
		"Shuffles: %d (seed %d). Per no-reload run a random non-entry cell plays the entry step. "
		"Passes per shuffle: %s. Mean %s; chance rate %s." % (
			ch["shuffles"], ch["seed"], ch["passes_per_shuffle"],
			("%.2f" % ch["mean_passes"]) if ch["mean_passes"] is not None else "n/a",
			("%.3g" % ch["chance_rate"]) if ch["chance_rate"] is not None else "n/a"),
	]
	if ch["chance_upper95"] is not None:
		lines.append("No shuffled pass: one-sided 95 %% upper bound on the per-address chance rate "
		             "%.3g (rule of three)." % ch["chance_upper95"])
	lines += ["", "No-reload-only passes per shuffle (E, S, A, no R): %s." %
	          ch["noreload_only_passes_per_shuffle"], ""]
	lines += ["## Candidates", "",
	          "Passing candidates: %d." % rep["passes"], ""]
	if rep["candidates"]:
		lines += ["| Address | DGROUP offset | Old | New | Run | Label | Nearest anchor (distance) |",
		          "| --- | --- | --- | --- | --- | --- | --- |"]
		for x in rep["candidates"]:
			lines.append("| %s | %s | %s | %s | %d | %s | %s (%d) |" % (
				x["address"], x["dgroup_offset"], x["old_value"], x["new_value"],
				x["contiguous_run"], x["label"], x["nearest_anchor"]["name"],
				x["nearest_anchor"]["distance"]))
		lines.append("")
	else:
		lines += ["No address passes all conditions.", ""]
	lines += [
		"## Limits", "",
		"- Few cells per run: the no-reload runs have %s cells with dumps; the reload run has %d."
		% (" and ".join(str(rep["runs"][nm]["cells_with_dumps"]) for nm in p["noreload_runs"]),
		   rep["runs"][p["reload_run"]]["cells_with_dumps"]),
		"- The entry event changes many unrelated bytes (screen and text buffers). The labels are "
		"descriptive shape and value tests, not an identification.",
		"- Cells with a failed status are used when both dumps are readable; their status is in the "
		"list above.",
		"- No candidate is a claim about a game variable.", "",
		"playable: false.", "",
	]
	return "\n".join(lines)


def write_outputs(rep: Dict[str, Any], out: Path) -> Tuple[Path, Path]:
	out.mkdir(parents=True, exist_ok=True)
	jp, mp = out / JSON_NAME, out / MD_NAME
	jp.write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8")
	mp.write_text(render_md(rep), encoding="utf-8")
	return jp, mp


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Entry-flag finder (T3.20); hypothesis, playable: false.")
	ap.add_argument("--root", type=Path, default=DEFAULT_ROOT,
	                help="folder holding the run folders (default data/work/por-text)")
	ap.add_argument("--reload-run", default=DEFAULT_RELOAD, help="the --reload-each-cell run")
	ap.add_argument("--noreload-run", action="append", default=None,
	                help="a no-reload run (repeatable; the first is the reference for old/new)")
	ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder (under data/)")
	ap.add_argument("--shuffles", type=int, default=DEFAULT_SHUFFLES)
	ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
	ap.add_argument("--ok-only", action="store_true",
	                help="sensitivity: keep only status-ok cells in the no-reload runs")
	args = ap.parse_args(argv)
	noreload = args.noreload_run or list(DEFAULT_NORELOAD)
	try:
		rep = run_finder(args.root, args.reload_run, noreload, args.out, args.shuffles, args.seed,
		                 ok_only=args.ok_only)
		jp, mp = write_outputs(rep, validate_out(args.out))
	except Refusal as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return EXIT_REFUSED
	print("entry-flag-finder: %d candidate(s) pass all conditions; %d tested addresses; "
	      "wrote %s and %s" % (rep["passes"], rep["parameters"]["tested_addresses"],
	                           jp.name, mp.name))
	return EXIT_OK


if __name__ == "__main__":
	sys.exit(main())
