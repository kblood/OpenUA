#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. playable: false.

Event-variable finder (T2.16). Searches the 1 MiB DOS guest RAM dumps of event-probe runs, with
no emulator, for addresses whose byte (or 16-bit word) follows a cell's plane-2 byte across cells.
The target is the game's "current event id" variable. A candidate is a statistical pattern in
the dumps, not an identification of the variable.

Inputs (read only, never written)
  * ``--run DIR`` (repeatable): an event-probe run folder (schema ``openua.por-event-probe``).
    Each record with ``status == "ok"`` whose ``baseline`` (before) and ``after`` RAM dumps are
    readable (path, size and sha256 checked) is an eligible cell. Records are read the way
    ``tools/por_text_gate.py`` reads them.
  * ``--install INSTALL``: the retail install. A cell's plane-2 byte is decoded from its GEO block
    (record ``block`` = ``GEO<n>.DAX/<id>``, cell index ``y * 16 + x``) with the decoder of
    ``tools/por_plane2_census.py``. The decode agrees with the walked-cells JSON for the 28 cells of
    the ev-oos-ceiling run (checked in ``tests/test_por_event_var_finder.py``).
  * ``--shuffles N`` and ``--seed S``: the chance control (plane-2 labels permuted among the cells).

What is tested
  For an address a (a byte, or a little-endian word at a and a+1), a cell with plane-2 byte v and
  relation R, the cell HITS when
      before[a] != after[a]   and   after[a] == R(v)
  R is one of: ``eq`` (v), ``mask7`` (v & 0x7F), ``sub128`` (v - 128, only for v >= 128). For a word
  the same test is applied to the 16-bit value and to the before word. Every observed v is >= 128,
  so ``mask7`` and ``sub128`` give the same target there; both are reported anyway.

Pass rule (per run, per relation and width)
  * A run needs at least 3 distinct v among its eligible cells. Otherwise it is reported as
    ``insufficient-coverage`` and nothing is tested.
  * An address passes when it HITS in >= 90 % of the eligible cells overall AND in >= 90 % of the
    cells of EACH distinct v. The per-v rule rejects a constant-valued address: it can match one
    v and not the others. Per-v hit counts are reported for every candidate.

Chance control
  The plane-2 labels are shuffled among the eligible cells (``random.Random(seed)``, one shuffle
  per pass) and the same rule is applied. The chance rate per relation and width is the mean pass
  count over the shuffles divided by the number of addresses tested.

Method
  A 1 MiB dump is handled as one big integer with one byte per address ("byte fields"). Each
  relation is a few C-speed operations per cell (``bytes.translate``, int AND/OR/XOR/shift). Counts
  per address stay below 256, so they never carry between fields; this needs at most 255 eligible
  cells per run, which is checked.

Output: OUT/event-var-finder.json (schema openua.por-event-var-finder v1) and OUT/event-var-finder.md.
OUT must have an ancestor folder named data and must not be inside the install. Output is
deterministic: sorted keys, no timestamps, no absolute paths (runs are named by folder name).
Exit codes: 0 ok; 2 refused. Stdlib only, plus tools/por_map.py for the GEO decode.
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
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_map as pm  # noqa: E402

SCHEMA = "openua.por-event-var-finder"
SCHEMA_VERSION = 1
EVENT_SCHEMA = "openua.por-event-probe"
STATUS = "HYPOTHESIS, observation-only. playable: false."
TOOL = "tools/por_event_var_finder.py"
DUMP_SIZE = 1048576
RELATIONS = ("eq", "mask7", "sub128")
WIDTHS = (1, 2)
PASS_NUM, PASS_DEN = 9, 10          # pass at >= 90 %
MIN_DISTINCT = 3
MAX_CELLS = 255                     # byte fields hold counts up to 255
DEFAULT_SHUFFLES = 20
DEFAULT_SEED = 1
DEFAULT_OUT = "data/work/por-event-var-finder"
JSON_NAME = "event-var-finder.json"
MD_NAME = "event-var-finder.md"
EXIT_OK, EXIT_REFUSED = 0, 2
BLOCK_RE = re.compile(r"^(GEO\d+\.DAX)/(\d+)$", re.IGNORECASE)
HIT = b"\x01"

# (before, after, plane-2 byte v) for one eligible cell
Cell = Tuple[bytes, bytes, int]


class Refusal(Exception):
	"""Refused before anything is written (exit 2)."""


class SkipCell(Exception):
	"""One record is not eligible; the reason is counted, the run goes on."""


def target(rel: str, v: int) -> Optional[int]:
	"""The value a relation expects in after[a] for plane-2 byte v (None if it does not apply)."""
	if rel == "eq":
		return v
	if rel == "mask7":
		return v & 0x7F
	if rel == "sub128":
		return v - 128 if v >= 128 else None
	raise ValueError("unknown relation %r" % (rel,))


# --------------------------------------------------------------------------
# Byte-field arithmetic: one byte per address, held in a big int (address 0 = most significant)
# --------------------------------------------------------------------------

@lru_cache(maxsize=None)
def _ones(n: int) -> int:
	return int.from_bytes(b"\x01" * n, "big")


@lru_cache(maxsize=None)
def _eq_table(t: int) -> bytes:
	return bytes(1 if i == t else 0 for i in range(256))


@lru_cache(maxsize=None)
def _threshold_table(den: int) -> bytes:
	"""Maps a per-address count to 1 when count >= 90 % of den."""
	return bytes(1 if PASS_DEN * i >= PASS_NUM * den else 0 for i in range(256))


def eq_field(data: bytes, t: int) -> int:
	"""Byte field: 1 where data[a] == t."""
	return int.from_bytes(data.translate(_eq_table(t)), "big")


def changed_field(before: bytes, after: bytes) -> int:
	"""Byte field: 1 where before[a] != after[a]. Bit k of byte a is bit 8a+k of the XOR."""
	x = int.from_bytes(before, "big") ^ int.from_bytes(after, "big")
	acc = x
	for k in range(1, 8):
		acc |= x >> k
	return acc & _ones(len(before))


def run_pass(prep: Sequence[Tuple[bytes, int]], labels: Sequence[int], counts: Dict[int, int],
             n_elig: int, n: int) -> Dict[Tuple[str, int], Dict[str, Any]]:
	"""Hit counts and pass masks for one labelling of the eligible cells.

	prep[i] = (after bytes, changed field) of cell i; labels[i] = the plane-2 byte used for cell i.
	Returns, per (relation, width): ``mask`` (1 where the address passes the rule), ``total``
	(hits per address, bytes) and ``per`` (hits per address for each distinct v, bytes).
	"""
	if n_elig > MAX_CELLS:
		raise Refusal("%d eligible cells: byte fields hold counts up to %d" % (n_elig, MAX_CELLS))
	values = sorted(counts)
	acc: Dict[Tuple[str, int, int], int] = {(r, w, v): 0 for r in RELATIONS for w in WIDTHS
	                                        for v in values}
	for (after, dd), v in zip(prep, labels):
		# Address a+1 sits at a LOWER bit position than a (big-endian fields), so the shift is left.
		e0s = eq_field(after, 0) << 8          # field a = 1 where after[a+1] == 0 (overflow is ANDed away)
		dw = dd | (dd << 8)                     # field a = changed(a) or changed(a+1)
		for r in RELATIONS:
			t = target(r, v)
			if t is None:
				continue
			e = eq_field(after, t)
			acc[(r, 1, v)] += dd & e
			acc[(r, 2, v)] += dw & e & e0s
	out: Dict[Tuple[str, int], Dict[str, Any]] = {}
	for r in RELATIONS:
		for w in WIDTHS:
			total = sum(acc[(r, w, v)] for v in values)
			per = {v: acc[(r, w, v)].to_bytes(n, "big") for v in values}
			mask = int.from_bytes(total.to_bytes(n, "big").translate(_threshold_table(n_elig)), "big")
			for v in values:
				mask &= int.from_bytes(per[v].translate(_threshold_table(counts[v])), "big")
			out[(r, w)] = {"mask": mask.to_bytes(n, "big"), "total": total.to_bytes(n, "big"),
			               "per": per}
	return out


def analyse_run(name: str, cells: Sequence[Cell], n: int, shuffles: int, seed: int) -> Dict[str, Any]:
	"""Candidates and chance control for one run. ``cells`` are the eligible cells."""
	counts: Dict[int, int] = {}
	for _, _, v in cells:
		counts[v] = counts.get(v, 0) + 1
	rep: Dict[str, Any] = {
		"name": name,
		"eligible_cells": len(cells),
		"distinct_v": len(counts),
		"v_counts": {str(v): counts[v] for v in sorted(counts)},
		"relation_note": ("every v >= 128: mask7 and sub128 give the same target"
		                  if counts and min(counts) >= 128 else None),
		"combos": [],
	}
	if not cells:
		rep["status"] = "no-eligible-cells"
		return rep
	if len(counts) < MIN_DISTINCT:
		rep["status"] = "insufficient-coverage"
		return rep
	rep["status"] = "ok"
	n_elig = len(cells)
	labels = [v for _, _, v in cells]
	prep = [(after, changed_field(before, after)) for before, after, _ in cells]
	ident = run_pass(prep, labels, counts, n_elig, n)
	shuffled: Dict[Tuple[str, int], List[int]] = {key: [] for key in ident}
	rng = random.Random(seed)
	for _ in range(shuffles):
		perm = labels[:]
		rng.shuffle(perm)
		res = run_pass(prep, perm, counts, n_elig, n)
		for key in res:
			shuffled[key].append(res[key]["mask"].count(HIT))
	for r in RELATIONS:
		for w in WIDTHS:
			info = ident[(r, w)]
			positions = [m.start() for m in re.finditer(HIT, info["mask"])]
			tested = n - (w - 1)
			sp = shuffled[(r, w)]
			mean = sum(sp) / len(sp) if sp else None
			cands = [{
				"address": "0x%06X" % a,
				"width": w,
				"relation": r,
				"hits": info["total"][a],
				"eligible_cells": n_elig,
				"per_v": {str(v): {"hits": info["per"][v][a], "cells": counts[v]}
				          for v in sorted(counts)},
			} for a in positions]
			rep["combos"].append({
				"relation": r,
				"width": w,
				"tested_addresses": tested,
				"passes": len(cands),
				"shuffle_passes": sp,
				"shuffle_mean": mean,
				"shuffle_max": max(sp) if sp else None,
				"chance_rate": (mean / tested) if (mean is not None and tested) else None,
				# With zero passes in all shuffles, the one-sided 95 % bound on the per-address
				# chance rate is the rule of three: 3 / (shuffles * tested).
				"chance_upper95": (3.0 / (len(sp) * tested)
				                   if (sp and not any(sp) and tested) else None),
				"candidates": cands,
			})
	return rep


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


def load_run(run_dir: Path, n: int, label_of: Callable[[dict], int]) -> Tuple[List[Cell], Dict[str, int], int]:
	"""Eligible cells of one run folder, the skip counts by reason, and the record count."""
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
	cells: List[Cell] = []
	skips: Dict[str, int] = {}

	def skip(reason: str) -> None:
		skips[reason] = skips.get(reason, 0) + 1

	for rec in records:
		if not isinstance(rec, dict):
			skip("record-not-object")
			continue
		if rec.get("status") != "ok":
			skip("status-%s" % (rec.get("status"),))
			continue
		try:
			before = read_dump(run_dir, (rec.get("baseline") or {}).get("ram"), n)
			after = read_dump(run_dir, (rec.get("after") or {}).get("ram"), n)
		except SkipCell as exc:
			skip(str(exc))
			continue
		try:
			v = label_of(rec)
		except (ValueError, OSError, pm.PorMapError):
			skip("plane2-unavailable")
			continue
		cells.append((before, after, v))
	return cells, skips, len(records)


class Plane2Source:
	"""The plane-2 byte of a record's cell, decoded from its GEO block (cached per block)."""

	def __init__(self, install: Path):
		self.install = install
		self._blocks: Dict[Tuple[str, int], List[dict]] = {}

	def _geo_path(self, name: str) -> Path:
		for folder in (self.install / "POOLRAD", self.install):
			p = folder / name
			if p.is_file():
				return p
		raise ValueError("GEO file not found: %s" % name)

	def block_cells(self, block: Any) -> List[dict]:
		m = BLOCK_RE.match(block.strip()) if isinstance(block, str) else None
		if m is None:
			raise ValueError("block reference is not GEO<n>.DAX/<id>")
		key = (m.group(1).upper(), int(m.group(2)))
		if key not in self._blocks:
			data = self._geo_path(key[0]).read_bytes()
			entries, base = pm.parse_dax(data)
			hits = [e for e in entries if e.block_id == key[1]]
			if not hits:
				raise ValueError("block id not in %s" % key[0])
			e = hits[0]
			start = base + e.data_offset
			raw = pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
			self._blocks[key] = pm.decode_gen1_geo(raw)
		return self._blocks[key]

	def __call__(self, rec: dict) -> int:
		x, y = rec.get("x"), rec.get("y")
		if not (isinstance(x, int) and isinstance(y, int) and 0 <= x < 16 and 0 <= y < 16):
			raise ValueError("cell position out of the 16 x 16 grid")
		return self.block_cells(rec.get("block"))[y * 16 + x]["planes"][2]


# --------------------------------------------------------------------------
# Cross-run agreement and report
# --------------------------------------------------------------------------

def cross_run(reports: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
	seen: Dict[Tuple[int, str, str], set] = {}
	for rep in reports:
		for combo in rep.get("combos", []):
			for c in combo["candidates"]:
				key = (combo["width"], c["address"], combo["relation"])
				seen.setdefault(key, set()).add(rep["name"])
	rows = [{"address": k[1], "width": k[0], "relation": k[2], "runs": sorted(v)}
	        for k, v in seen.items() if len(v) >= 2]
	rows.sort(key=lambda r: (-len(r["runs"]), r["address"], r["width"], r["relation"]))
	return rows


def validate_out(out: Path, install: Path) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("the output folder must have an ancestor folder named data")
	inst = install.resolve()
	if inst == out or inst in out.parents:
		raise Refusal("the output folder is inside the install")
	return out


def run_finder(install: Path, run_dirs: Sequence[Path], out: Path, shuffles: int, seed: int,
               n: int = DUMP_SIZE) -> Dict[str, Any]:
	"""Full analysis of several run folders. Writes nothing; see ``write_outputs``."""
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	if shuffles < 0:
		raise Refusal("--shuffles must be >= 0")
	out = validate_out(out, install)
	source = Plane2Source(install)
	reports: List[Dict[str, Any]] = []
	names = [d.name for d in run_dirs]
	if len(set(names)) != len(names):
		raise Refusal("two run folders share a name")
	for d in run_dirs:
		cells, skips, n_records = load_run(d, n, source)
		rep = analyse_run(d.name, cells, n, shuffles, seed)
		rep["records"] = n_records
		rep["skipped"] = {k: skips[k] for k in sorted(skips)}
		reports.append(rep)
	return build_report(reports, n, shuffles, seed, out)


def build_report(reports: List[Dict[str, Any]], n: int, shuffles: int, seed: int,
                 out: Path) -> Dict[str, Any]:
	cands = sum(c["passes"] for rep in reports for c in rep["combos"])
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"hypothesis": True,
		"observation_only": True,
		"question": "Which RAM address follows the cell's plane-2 byte across event cells "
		            "(candidate 'current event id' variable)?",
		"parameters": {
			"dump_size": n,
			"relations": list(RELATIONS),
			"widths": list(WIDTHS),
			"pass_rule": "hit in >= 90 % of eligible cells and in >= 90 % of the cells of each v",
			"hit_rule": "before[a] != after[a] and after[a] == R(v); word: LE 16-bit at a",
			"min_distinct_v": MIN_DISTINCT,
			"shuffles": shuffles,
			"seed": seed,
			"plane2_source": "install GEO block decode (tools/por_plane2_census.py decoder)",
		},
		"runs": reports,
		"cross_run": cross_run(reports),
		"totals": {
			"runs": len(reports),
			"runs_tested": sum(1 for r in reports if r["status"] == "ok"),
			"candidates": cands,
			"cross_run_agreements": len(cross_run(reports)),
		},
		"out_folder": out.name,
	}


def _pct(x: Optional[float]) -> str:
	return "-" if x is None else "%.3g" % x


def render_markdown(rep: Dict[str, Any]) -> str:
	L = ["# Event-variable finder (candidate RAM addresses)", "",
	     "Status: %s Tool: `%s`. Schema %s v%d." % (STATUS, TOOL, SCHEMA, SCHEMA_VERSION), "",
	     "Question: %s" % rep["question"], "",
	     "Hit rule: `before[a] != after[a]` and `after[a] == R(v)`, with R in eq (v), mask7 (v & 0x7F),"
	     " sub128 (v - 128). Width 2 is the 16-bit little-endian word at a. A candidate needs a hit in"
	     " >= 90 % of the eligible cells and in >= 90 % of the cells of every distinct v.", "",
	     "Parameters: dump size %d bytes, %d shuffles, seed %d, minimum distinct v %d." %
	     (rep["parameters"]["dump_size"], rep["parameters"]["shuffles"], rep["parameters"]["seed"],
	      MIN_DISTINCT), "",
	     "## Runs", "",
	     "| Run | Status | Records | Eligible cells | Distinct v | v counts | Skipped |",
	     "| --- | --- | --- | --- | --- | --- | --- |"]
	for r in rep["runs"]:
		vc = ", ".join("%s: %d" % kv for kv in r["v_counts"].items()) or "-"
		sk = ", ".join("%s: %d" % kv for kv in r["skipped"].items()) or "-"
		L.append("| %s | %s | %d | %d | %d | %s | %s |" % (r["name"], r["status"], r["records"],
		         r["eligible_cells"], r["distinct_v"], vc, sk))
	if any(r.get("relation_note") for r in rep["runs"]):
		L += ["", "Note: %s." % next(r["relation_note"] for r in rep["runs"] if r.get("relation_note"))]
	L += ["", "## Chance control (shuffled plane-2 labels)", "",
	      "| Run | Relation | Width | Passes (real) | Shuffle mean | Shuffle max | Tested addresses |"
	      " Chance rate (mean / tested) | Chance 95 % upper bound |",
	      "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
	for r in rep["runs"]:
		for c in r["combos"]:
			L.append("| %s | %s | %d | %d | %s | %s | %d | %s | %s |" % (
			    r["name"], c["relation"], c["width"], c["passes"], _pct(c["shuffle_mean"]),
			    "-" if c["shuffle_max"] is None else str(c["shuffle_max"]), c["tested_addresses"],
			    _pct(c["chance_rate"]), _pct(c["chance_upper95"])))
	L += ["", "## Candidates (real labels)", ""]
	any_cand = False
	for r in rep["runs"]:
		for c in r["combos"]:
			for cand in c["candidates"]:
				any_cand = True
				per = ", ".join("v%s %d/%d" % (v, p["hits"], p["cells"])
				                for v, p in cand["per_v"].items())
				L.append("- %s: %s width %d %s, hits %d/%d (%s)" % (
				    r["name"], cand["address"], cand["width"], cand["relation"], cand["hits"],
				    cand["eligible_cells"], per))
	if not any_cand:
		L.append("No candidate passes the rule in any run.")
	L += ["", "## Cross-run agreement (same address, width and relation in two or more runs)", ""]
	if rep["cross_run"]:
		for row in rep["cross_run"]:
			L.append("- %s width %d %s: %s" % (row["address"], row["width"], row["relation"],
			         ", ".join(row["runs"])))
	else:
		L.append("None.")
	L.append("")
	return "\n".join(L)


def write_outputs(rep: Dict[str, Any], out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / JSON_NAME).write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n",
	                             encoding="utf-8", newline="\n")
	(out / MD_NAME).write_text(render_markdown(rep), encoding="utf-8", newline="\n")


def main(argv: Optional[List[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=(
	    "Candidate RAM addresses that follow the plane-2 byte of event cells (T2.16). "
	    "Observation-only; playable: false."))
	ap.add_argument("--install", required=True, help="Pool of Radiance install folder (read only)")
	ap.add_argument("--run", action="append", required=True, metavar="DIR",
	                help="event-probe run folder (repeatable)")
	ap.add_argument("--out", default=DEFAULT_OUT, help="output folder (must be under a data folder)")
	ap.add_argument("--shuffles", type=int, default=DEFAULT_SHUFFLES,
	                help="label shuffles for the chance control (default %(default)s)")
	ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help="seed for the shuffles")
	ap.add_argument("--dump-size", type=int, default=DUMP_SIZE, help=argparse.SUPPRESS)
	args = ap.parse_args(argv)
	out = Path(args.out)
	try:
		rep = run_finder(Path(args.install), [Path(p) for p in args.run], out, args.shuffles,
		                 args.seed, args.dump_size)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return EXIT_REFUSED
	write_outputs(rep, out.resolve())
	t = rep["totals"]
	print("runs %d (tested %d); candidates %d; cross-run agreements %d" % (
	    t["runs"], t["runs_tested"], t["candidates"], t["cross_run_agreements"]))
	return EXIT_OK


if __name__ == "__main__":
	sys.exit(main())
