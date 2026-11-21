#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. playable: false.

Cell-buffer check (T2.20, experiment E2). Tests whether the 1 KiB buffer that the game's far
pointer at DGROUP 0x6A5C names holds a cell's plane-2 byte at ``ptr + 0x200 + 16*y + x`` (and at
the other layouts listed below), using the per-cell RAM dumps of event-probe runs. No emulator.

Inputs (read only, never written)
  * ``--run DIR`` (repeatable): an event-probe run folder (schema ``openua.por-event-probe``).
    A record with ``status == "ok"`` whose before and after RAM dumps are readable (path, size and
    sha256 checked, as in ``tools/por_event_var_finder.py``) is an eligible cell.
  * ``--walked FILE``: ``ceiling-walked.json`` (optional). Its ``cells[]`` give the plane-2 byte per
    (run, index) with the cell's x and y. Used first when the run name and index match and the
    x, y agree with the record.
  * ``--install INSTALL``: the retail install. Plane 2 for every other cell is decoded from the
    cell's GEO block with ``tools/por_event_var_finder.py`` (``Plane2Source``, which uses
    ``tools/por_map.py``). The 1024-byte block body (raw[2:]) is read for the block search.

What is read from the dump
  * The far pointer at DGROUP 0x6A5C, which is linear 0x14A00 + 0x6A5C = 0x1B45C (live DS 0x14A0,
    from ``docs/por-ecl-var-refs.md``). The two words there are the offset (0x1B45C) and the
    segment (0x1B45E). Notes: ``docs/por-geo-callee-identity-probe.md`` (the callee does
    ``les di,[0x6A5C]``), so the pointer is a FAR pointer. The near form ``0x14A00 + offset`` is
    also reported, as a control.
  * The 1024-byte GEO block body searched for in the after dump (all occurrences).

Layout hypotheses (each one is a linear address of a byte, compared with the cell's plane-2 byte v)
  * ``<form>|+0xPPP|<order>``: base + PPP + idx, PPP in {0x000, 0x100, 0x200, 0x300}, idx = 16*y + x
    (order ``yx``) or 16*x + y (order ``xy``). ``<form>`` is ``far`` (seg:off) or ``near`` (0x14A00 +
    off).
  * ``far|+0x200|yx|<n>`` and ``near|+0x200|yx|<n>``: the primary layout with the neighbour cell
    ``y-1``, ``y+1``, ``x-1`` or ``x+1`` (outside the 16 x 16 grid: not eligible). The label names
    the cell whose address is read; the expected value is still the cell's own plane-2 byte.

Hit rule: ``dump_after[addr] == v``. Hit rate = hits / eligible cells for that hypothesis.

Chance control: the plane-2 labels are shuffled among the test cells (``random.Random(seed)``,
one shuffle per pass), and the hit rate of each hypothesis is recomputed.

Circularity (the reason for ``test cells``)
  ``geo_poked`` in the record says whether the probe itself wrote the GEO body into 0x3DA10 for
  this cell before the step. If it did, a hit on the primary layout is produced by the probe's
  write, not by the game. So the verdict uses only cells with ``geo_poked`` false. The all-cell
  rates are reported too, labelled as circular where the probe poked.

Pre-registered buffer verdict (fixed here before the run; computed over test cells)
  * ``inconclusive`` if no run has a test cell (every eligible cell was poked by the probe).
  * ``buffer confirmed`` if, in every tested run, the primary layout ``far|+0x200|yx`` hits at
    >= 90 % of the test cells, no other layout hits at >= 90 % in every tested run, and the
    primary's shuffled mean rate is below half its real rate in every tested run.
  * ``buffer not confirmed`` if the primary layout hits at < 50 % in every tested run.
  * ``inconclusive`` otherwise (including when several layouts pass together and cannot be told
    apart).
  The buffer verdict is about the buffer content in these dumps. It is not the route verdict.

Route verdict (the question E2 serves: does the cell byte reach the writers' 0x6AB1?)
  Always ``inconclusive`` from this tool. The dumps show the buffer content; they do not show
  which code reads the byte, or that the writer stores it. A buffer hit also follows from the
  decoder's own layout whenever the RAM copy is the install block (recorded as
  ``body.found_at_far_pointer``), so the buffer verdict cannot by itself separate the route.

Output: OUT/por-cell-buffer-check.json (schema openua.por-cell-buffer-check v1) and
OUT/por-cell-buffer-check.md. OUT must have an ancestor folder named data and must not be inside
the install. Output is deterministic: sorted keys, no timestamps, no absolute paths (runs are named
by folder name). Exit codes: 0 ok; 2 refused. Stdlib only, plus tools/por_map.py and
tools/por_event_var_finder.py (imported for the record reader and the plane-2 decoder).
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_event_var_finder as pev  # noqa: E402
import por_map as pm  # noqa: E402

SCHEMA = "openua.por-cell-buffer-check"
SCHEMA_VERSION = 1
STATUS = "HYPOTHESIS, observation-only. playable: false."
TOOL = "tools/por_cell_buffer_check.py"
DUMP_SIZE = pev.DUMP_SIZE
DS_LIVE = 0x14A0                     # live DS (docs/por-ecl-var-refs.md, one quoted capture)
PTR_DGROUP = 0x6A5C                  # far pointer slot in DGROUP (offset word, then segment word)
PTR_LINEAR = (DS_LIVE << 4) + PTR_DGROUP   # 0x1B45C
BODY_LEN = 1024
BODY_PLANE2 = 512                    # plane 2 starts at body[512] (= raw[514])
PLANE_OFFS = (0x000, 0x100, 0x200, 0x300)
ORDERS = ("yx", "xy")
NEIGHBOURS = (("y-1", -1, 0), ("y+1", 1, 0), ("x-1", 0, -1), ("x+1", 0, 1))  # (name, dy, dx)
PRIMARY = "far|+0x200|yx"
PASS_RATE = 0.9
LOW_RATE = 0.5
DEFAULT_SHUFFLES = 20
DEFAULT_SEED = 1
DEFAULT_OUT = "data/work/por-cell-buffer-check"
DEFAULT_WALKED = "data/work/por-ceiling-walked-oos/ceiling-walked.json"
JSON_NAME = "por-cell-buffer-check.json"
MD_NAME = "por-cell-buffer-check.md"
MAX_BODY_HITS = 8
EXIT_OK, EXIT_REFUSED = 0, 2
Refusal = pev.Refusal


def u16(buf: bytes, off: int) -> int:
	return int.from_bytes(buf[off:off + 2], "little")


# --------------------------------------------------------------------------
# Pointer and layout hypotheses
# --------------------------------------------------------------------------

def read_pointer(after: bytes) -> Dict[str, Any]:
	"""The far pointer at DGROUP 0x6A5C (offset word, segment word) and the two readings of it."""
	off, seg = u16(after, PTR_LINEAR), u16(after, PTR_LINEAR + 2)
	far = (seg << 4) + off
	near = (DS_LIVE << 4) + off
	n = len(after)
	return {
		"raw_hex": after[PTR_LINEAR:PTR_LINEAR + 4].hex(),
		"off": off,
		"seg": seg,
		"far_linear": far if far < n else None,
		"near_linear": near if near < n else None,
	}


def hypothesis_labels() -> List[str]:
	labels = []
	for form in ("far", "near"):
		for p in PLANE_OFFS:
			for o in ORDERS:
				labels.append("%s|+0x%03X|%s" % (form, p, o))
		for nm, _, _ in NEIGHBOURS:
			labels.append("%s|+0x200|yx|%s" % (form, nm))
	return labels


def layout_address(base: int, label: str, x: int, y: int) -> Optional[int]:
	"""Linear address the layout names for cell (x, y), or None when outside the grid or dump."""
	parts = label.split("|")
	plane = int(parts[1], 16)              # "+0x200" -> 0x200
	cy, cx = y, x
	if len(parts) == 4:                    # neighbour layout: "<form>|+0xPPP|yx|<y-1 | y+1 | x-1 | x+1>"
		nm = parts[3]
		dy = {"y-1": -1, "y+1": 1}.get(nm, 0)
		dx = {"x-1": -1, "x+1": 1}.get(nm, 0)
		cy, cx = y + dy, x + dx
		order = "yx"
	else:
		order = parts[2]
	if not (0 <= cx < 16 and 0 <= cy < 16):
		return None
	idx = 16 * cy + cx if order == "yx" else 16 * cx + cy
	return base + plane + idx


def cell_addresses(x: int, y: int, ptr: Dict[str, Any]) -> Dict[str, Optional[int]]:
	"""Address per hypothesis label for one cell (None where the hypothesis does not apply)."""
	out: Dict[str, Optional[int]] = {}
	for label in hypothesis_labels():
		form = label.split("|")[0]
		base = ptr["far_linear"] if form == "far" else ptr["near_linear"]
		out[label] = None if base is None else layout_address(base, label, x, y)
	return out


# --------------------------------------------------------------------------
# GEO body (the 1024-byte block the probe pokes at 0x3DA10)
# --------------------------------------------------------------------------

def block_body(src: pev.Plane2Source, block: Any, cache: Dict[str, bytes]) -> bytes:
	"""The 1024-byte body (raw[2:]) of a GEO block, read from the install."""
	if not isinstance(block, str):
		raise ValueError("block is not a string")
	key = block.strip().upper()
	if key not in cache:
		m = pev.BLOCK_RE.match(block.strip())
		if m is None:
			raise ValueError("block reference is not GEO<n>.DAX/<id>")
		data = src._geo_path(m.group(1).upper()).read_bytes()
		entries, base = pm.parse_dax(data)
		hits = [e for e in entries if e.block_id == int(m.group(2))]
		if not hits:
			raise ValueError("block id not in GEO file")
		e = hits[0]
		start = base + e.data_offset
		raw = pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
		if len(raw) != pm.GEO_BLOCK_RAW:
			raise ValueError("block is not %d bytes" % pm.GEO_BLOCK_RAW)
		cache[key] = raw[2:]
	return cache[key]


def find_all(hay: bytes, needle: bytes, limit: int = MAX_BODY_HITS) -> List[int]:
	out, start = [], 0
	while len(out) < limit:
		i = hay.find(needle, start)
		if i < 0:
			break
		out.append(i)
		start = i + 1
	return out


# --------------------------------------------------------------------------
# Cells, runs and statistics
# --------------------------------------------------------------------------

class Cell:
	"""One eligible cell: its dumps, plane-2 byte and per-hypothesis addresses."""

	def __init__(self, run: str, rec: Dict[str, Any], before: bytes, after: bytes, v: int,
	             source: str, body: Optional[bytes], addrs: Dict[str, Optional[int]],
	             ptr: Dict[str, Any], ptr_before: Dict[str, Any]):
		self.run = run
		self.index = rec.get("index")
		self.x = rec.get("x")
		self.y = rec.get("y")
		self.block = rec.get("block")
		self.poked = rec.get("geo_poked") is True
		self.v = v
		self.source = source
		self.after = after
		self.body = body
		self.addrs = addrs
		self.ptr = ptr
		self.ptr_before = ptr_before


def _rate(hits: int, n: int) -> Optional[float]:
	return None if n == 0 else hits / n


def hit_table(cells: Sequence[Cell], labels: Sequence[int]) -> Dict[str, Tuple[int, int]]:
	"""Per hypothesis: (hits, eligible) for the given plane-2 labels (one per cell)."""
	out: Dict[str, Tuple[int, int]] = {}
	for h in hypothesis_labels():
		hits = n = 0
		for c, v in zip(cells, labels):
			a = c.addrs[h]
			if a is None:
				continue
			n += 1
			if c.after[a] == v:
				hits += 1
		out[h] = (hits, n)
	return out


def analyse_run(name: str, cells: List[Cell], shuffles: int, seed: int,
                skipped: Dict[str, int], records: int) -> Dict[str, Any]:
	rep: Dict[str, Any] = {"name": name, "records": records, "eligible_cells": len(cells),
	                       "skipped": {k: skipped[k] for k in sorted(skipped)}}
	if not cells:
		rep["status"] = "no-eligible-cells"
		return rep
	rep["status"] = "ok"
	counts: Dict[str, int] = {}
	for c in cells:
		counts[str(c.v)] = counts.get(str(c.v), 0) + 1
	rep["plane2_counts"] = {k: counts[k] for k in sorted(counts, key=int)}
	rep["plane2_sources"] = _count([c.source for c in cells])
	rep["geo_poked"] = {"true": sum(1 for c in cells if c.poked),
	                    "false": sum(1 for c in cells if not c.poked)}
	rep["pointer_far"] = _count(["0x%04X:0x%04X" % (c.ptr["seg"], c.ptr["off"]) for c in cells])
	rep["pointer_far_linear"] = _count(["0x%05X" % c.ptr["far_linear"]
	                                    if c.ptr["far_linear"] is not None else "out-of-dump"
	                                    for c in cells])
	rep["pointer_constant"] = len(rep["pointer_far"]) == 1
	rep["pointer_before_equals_after"] = sum(1 for c in cells if c.ptr_before == c.ptr)
	bodies = {"found_at_far_pointer": 0, "found_elsewhere": 0, "not_found": 0, "no_body": 0}
	rel: Dict[str, int] = {}
	for c in cells:
		if c.body is None:
			bodies["no_body"] += 1
			continue
		pos = find_all(c.after, c.body)
		if not pos:
			bodies["not_found"] += 1
		elif c.ptr["far_linear"] in pos:
			bodies["found_at_far_pointer"] += 1
		else:
			bodies["found_elsewhere"] += 1
		for p in pos:
			if c.ptr["far_linear"] is not None:
				key = "%+d" % (p - c.ptr["far_linear"])
				rel[key] = rel.get(key, 0) + 1
	rep["body"] = dict(bodies, offsets_relative_to_far_pointer=dict(sorted(rel.items(),
	                                                                    key=lambda kv: int(kv[0]))))
	tested = [c for c in cells if not c.poked]
	rep["test_cells"] = len(tested)
	labels_all = [c.v for c in cells]
	ident_all = hit_table(cells, labels_all)
	rep["hypotheses_all_cells"] = _hyp_rows(ident_all)
	if not tested:
		rep["test_status"] = "no-test-cells (every eligible cell was poked by the probe)"
		rep["hypotheses_test_cells"] = []
		return rep
	rep["test_status"] = "ok"
	t_labels = [c.v for c in tested]
	ident = hit_table(tested, t_labels)
	rows = _hyp_rows(ident)
	rng = random.Random(seed)
	sums = {h: [] for h in ident}
	perm = t_labels[:]
	for _ in range(shuffles):
		rng.shuffle(perm)
		res = hit_table(tested, perm)
		for h in res:
			hits, n = res[h]
			sums[h].append(_rate(hits, n))
	for row in rows:
		vals = [r for r in sums[row["label"]] if r is not None]
		row["shuffle_mean_rate"] = (sum(vals) / len(vals)) if vals else None
		row["shuffle_max_rate"] = max(vals) if vals else None
	rep["hypotheses_test_cells"] = rows
	rep["shuffles"] = shuffles
	rep["seed"] = seed
	rep["test_cell_records"] = [_cell_row(c) for c in tested]
	return rep


def _hyp_rows(table: Dict[str, Tuple[int, int]]) -> List[Dict[str, Any]]:
	rows = []
	for h in hypothesis_labels():
		hits, n = table[h]
		rows.append({"label": h, "hits": hits, "eligible": n, "rate": _rate(hits, n)})
	return rows


def _cell_row(c: Cell) -> Dict[str, Any]:
	return {"index": c.index, "x": c.x, "y": c.y, "block": c.block, "plane2": c.v,
	        "plane2_source": c.source,
	        "pointer_far": "0x%04X:0x%04X" % (c.ptr["seg"], c.ptr["off"]),
	        "far_linear": ("0x%05X" % c.ptr["far_linear"]) if c.ptr["far_linear"] is not None else None,
	        "primary_byte": (c.after[c.addrs[PRIMARY]] if c.addrs[PRIMARY] is not None else None),
	        "primary_hit": (c.addrs[PRIMARY] is not None and c.after[c.addrs[PRIMARY]] == c.v)}


def _count(items: Sequence[str]) -> Dict[str, int]:
	out: Dict[str, int] = {}
	for it in items:
		out[it] = out.get(it, 0) + 1
	return {k: out[k] for k in sorted(out)}


def verdict(runs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	"""The pre-registered buffer verdict and the fixed route verdict (see the module docstring)."""
	route = {"route_verdict": "inconclusive",
	         "route_reason": ("the dumps show the buffer content only; the reader of 0x6AB1 and the "
	                          "writer's store are not in them, and a buffer hit also follows from the "
	                          "decoder's layout when the RAM copy is the install block")}
	tested = [r for r in runs if r.get("status") == "ok" and r.get("test_status") == "ok"]
	if not tested:
		return dict(route, buffer_verdict="inconclusive", tested_runs=[],
		            reason="no run has a test cell: every eligible cell was poked by the probe, "
		                   "so a hit on the primary layout is the probe's own write")

	def rate_of(run: Dict[str, Any], label: str) -> Optional[float]:
		row = next(r for r in run["hypotheses_test_cells"] if r["label"] == label)
		return row["rate"]

	prim = {r["name"]: rate_of(r, PRIMARY) for r in tested}
	passing_all = [h for h in hypothesis_labels()
	               if all((rate_of(r, h) or 0) >= PASS_RATE for r in tested)]
	shuffle_ok = all(
		(next(x for x in r["hypotheses_test_cells"] if x["label"] == PRIMARY)["shuffle_mean_rate"]
		 or 0) < 0.5 * (prim[r["name"]] or 0)
		for r in tested)
	names = [r["name"] for r in tested]
	if all((prim[n] or 0) >= PASS_RATE for n in names) and passing_all == [PRIMARY] and shuffle_ok:
		b = "buffer confirmed"
	elif all((prim[n] or 0) < LOW_RATE for n in names):
		b = "buffer not confirmed"
	else:
		b = "inconclusive"
	return dict(route, buffer_verdict=b, tested_runs=names, primary_rate_by_run=prim,
	            layouts_passing_every_tested_run=passing_all,
	            primary_shuffle_below_half_real=shuffle_ok)


# --------------------------------------------------------------------------
# Runs
# --------------------------------------------------------------------------

def load_walked(path: Optional[Path]) -> Dict[Tuple[str, int], Dict[str, Any]]:
	if path is None or not path.is_file():
		return {}
	try:
		doc = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		raise Refusal("--walked is not valid JSON")
	cells = doc.get("cells") if isinstance(doc, dict) else None
	if not isinstance(cells, list):
		raise Refusal("--walked has no cells list")
	out: Dict[Tuple[str, int], Dict[str, Any]] = {}
	for c in cells:
		if isinstance(c, dict) and isinstance(c.get("run"), str) and isinstance(c.get("index"), int):
			out[(c["run"], c["index"])] = c
	return out


def run_one(run_dir: Path, src: Optional[pev.Plane2Source], walked: Dict[Tuple[str, int], Dict],
            n: int, shuffles: int, seed: int, cache: Dict[str, bytes],
            agree: Dict[str, int]) -> Dict[str, Any]:
	if not run_dir.is_dir():
		raise Refusal("run folder not found: %s" % run_dir.name)
	ev = run_dir / "events.json"
	if not ev.is_file():
		raise Refusal("events.json not found in run folder %s" % run_dir.name)
	try:
		doc = json.loads(ev.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		raise Refusal("events.json is not valid JSON in run folder %s" % run_dir.name)
	if not isinstance(doc, dict) or doc.get("schema") != pev.EVENT_SCHEMA:
		raise Refusal("run folder %s is not an event-probe run" % run_dir.name)
	records = doc.get("records")
	if not isinstance(records, list):
		raise Refusal("events.json in %s has no records list" % run_dir.name)
	skipped: Dict[str, int] = {}

	def skip(reason: str) -> None:
		skipped[reason] = skipped.get(reason, 0) + 1

	cells: List[Cell] = []
	for rec in records:
		if not isinstance(rec, dict):
			skip("record-not-object")
			continue
		if rec.get("status") != "ok":
			skip("status-%s" % (rec.get("status"),))
			continue
		try:
			before = pev.read_dump(run_dir, (rec.get("baseline") or {}).get("ram"), n)
			after = pev.read_dump(run_dir, (rec.get("after") or {}).get("ram"), n)
		except pev.SkipCell as exc:
			skip(str(exc))
			continue
		x, y = rec.get("x"), rec.get("y")
		if not (isinstance(x, int) and isinstance(y, int) and 0 <= x < 16 and 0 <= y < 16):
			skip("cell-position-out-of-grid")
			continue
		if PTR_LINEAR + 4 > n:
			raise Refusal("dump too small for the pointer at linear 0x%05X" % PTR_LINEAR)
		# Plane 2: the walked JSON when its (run, index) and x, y agree, else the install decode.
		v, source = None, None
		w = walked.get((run_dir.name, rec.get("index")))
		if w is not None and w.get("x") == x and w.get("y") == y and isinstance(w.get("plane2"), int):
			v, source = w["plane2"], "walked-json"
			if src is not None:
				try:
					agree["checked"] = agree.get("checked", 0) + 1
					if src(rec) == v:
						agree["equal"] = agree.get("equal", 0) + 1
					else:
						agree["differ"] = agree.get("differ", 0) + 1
				except (ValueError, OSError, pm.PorMapError):
					agree["install-unreadable"] = agree.get("install-unreadable", 0) + 1
		elif src is not None:
			try:
				v, source = src(rec), "install-geo"
			except (ValueError, OSError, pm.PorMapError):
				skip("plane2-unavailable")
				continue
		else:
			skip("plane2-unavailable")
			continue
		ptr = read_pointer(after)
		ptr_b = read_pointer(before)
		body = None
		if src is not None and isinstance(rec.get("block"), str):
			try:
				body = block_body(src, rec.get("block"), cache)
			except (ValueError, OSError, pm.PorMapError):
				body = None
		cells.append(Cell(run_dir.name, rec, before, after, v, source, body,
		                  cell_addresses(x, y, ptr), ptr, ptr_b))
	rep = analyse_run(run_dir.name, cells, shuffles, seed, skipped, len(records))
	return rep


def run_check(install: Optional[Path], run_dirs: Sequence[Path], walked_path: Optional[Path],
              out: Path, shuffles: int, seed: int, n: int = DUMP_SIZE) -> Dict[str, Any]:
	if install is not None:
		if not install.is_dir():
			raise Refusal("--install is not a folder")
		out = pev.validate_out(out, install)
	else:
		out = out.resolve()
		if not any(p.name == "data" for p in out.parents):
			raise Refusal("the output folder must have an ancestor folder named data")
	if shuffles < 0:
		raise Refusal("--shuffles must be >= 0")
	names = [d.name for d in run_dirs]
	if len(set(names)) != len(names):
		raise Refusal("two run folders share a name")
	src = pev.Plane2Source(install) if install is not None else None
	walked = load_walked(walked_path)
	cache: Dict[str, bytes] = {}
	agree: Dict[str, int] = {}
	runs = [run_one(d, src, walked, n, shuffles, seed, cache, agree) for d in run_dirs]
	v = verdict(runs)
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"hypothesis": True,
		"observation_only": True,
		"question": ("Does the buffer named by the far pointer at DGROUP 0x6A5C hold the cell's "
		             "plane-2 byte at ptr + 0x200 + 16*y + x (experiment E2)?"),
		"parameters": {
			"dump_size": n,
			"pointer_linear": "0x%05X" % PTR_LINEAR,
			"live_ds": "0x%04X" % DS_LIVE,
			"primary_layout": PRIMARY,
			"pass_rate": PASS_RATE,
			"low_rate": LOW_RATE,
			"shuffles": shuffles,
			"seed": seed,
			"plane2_sources": ["walked-json (ceiling-walked.json cells[])", "install-geo "
			                   "(tools/por_event_var_finder.py Plane2Source)"],
		},
		"walked_cells_loaded": len(walked),
		"plane2_agreement": agree,
		"runs": runs,
		"verdict": v,
		"totals": {"runs": len(runs),
		           "eligible_cells": sum(r["eligible_cells"] for r in runs),
		           "test_cells": sum(r.get("test_cells", 0) for r in runs)},
		"out_folder": out.name,
	}


def _pct(x: Optional[float]) -> str:
	return "-" if x is None else "%.3f" % x


def render_markdown(rep: Dict[str, Any]) -> str:
	V = rep["verdict"]
	L = ["# Cell-buffer check (E2): does the far-pointer buffer hold the plane-2 byte?", "",
	     "Status: %s Tool: `%s`. Schema %s v%d." % (STATUS, TOOL, SCHEMA, SCHEMA_VERSION), "",
	     "Question: %s" % rep["question"], "",
	     "Buffer verdict: **%s** (primary layout `%s`; tested runs: %s)." % (
	         V["buffer_verdict"], PRIMARY, ", ".join(V.get("tested_runs", [])) or "none"),
	     "Route verdict: **%s**. Reason: %s." % (V["route_verdict"], V["route_reason"]), ""]
	if "reason" in V:
		L += ["Reason: %s." % V["reason"], ""]
	L += ["## Runs", "",
	      "| Run | Status | Records | Eligible | Test cells (geo_poked false) | Plane-2 values |"
	      " Plane-2 sources | Pointer constant | Body at far pointer | Body elsewhere | Body not found |",
	      "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
	for r in rep["runs"]:
		if r["status"] != "ok":
			L.append("| %s | %s | %d | 0 | 0 | - | - | - | - | - | - |" % (
			    r["name"], r["status"], r["records"]))
			continue
		vals = ", ".join("%s: %d" % kv for kv in r["plane2_counts"].items())
		src = ", ".join("%s: %d" % kv for kv in r["plane2_sources"].items())
		L.append("| %s | %s | %d | %d | %d | %s | %s | %s | %d | %d | %d |" % (
		    r["name"], r["status"], r["records"], r["eligible_cells"], r["test_cells"], vals, src,
		    "yes" if r["pointer_constant"] else "no", r["body"]["found_at_far_pointer"],
		    r["body"]["found_elsewhere"], r["body"]["not_found"]))
	L += ["", "## Pointer at DGROUP 0x6A5C (linear 0x1B45C, after dump)", ""]
	for r in rep["runs"]:
		if r["status"] != "ok":
			continue
		far = ", ".join("%s x%d" % kv for kv in r["pointer_far"].items())
		lin = ", ".join("%s x%d" % kv for kv in r["pointer_far_linear"].items())
		L.append("- %s: far seg:off %s; linear %s; before equals after in %d of %d cells." % (
		    r["name"], far, lin, r["pointer_before_equals_after"], r["eligible_cells"]))
	L += ["", "The two bytes at +0 and +2 are the offset word and the segment word. The near reading"
	      " (0x14A00 + offset) is in the JSON as a control; the far reading is the one the callee"
	      " uses (`les di,[0x6A5C]`).", ""]
	L += ["## Hit rates per layout (test cells; all-cell rates in the JSON)", ""]
	runs_ok = [r for r in rep["runs"] if r.get("test_status") == "ok"]
	head = ["Layout"]
	for r in runs_ok:
		head += ["%s rate" % r["name"], "%s shuffle mean" % r["name"]]
	L.append("| " + " | ".join(head) + " |")
	L.append("| " + " | ".join(["---"] * len(head)) + " |")
	if runs_ok:
		for i, row0 in enumerate(runs_ok[0]["hypotheses_test_cells"]):
			cols = [row0["label"]]
			for r in runs_ok:
				row = r["hypotheses_test_cells"][i]
				cols += ["%d/%d = %s" % (row["hits"], row["eligible"], _pct(row["rate"])),
				         _pct(row["shuffle_mean_rate"])]
			L.append("| " + " | ".join(cols) + " |")
	else:
		L.append("No run has a test cell; no hit rates are computed over test cells.")
	L += ["", "## Hit rates over all eligible cells (circular where the probe poked)", ""]
	for r in rep["runs"]:
		if r["status"] != "ok":
			continue
		prim = next(x for x in r["hypotheses_all_cells"] if x["label"] == PRIMARY)
		L.append("- %s: primary %d/%d = %s (geo_poked true %d, false %d)." % (
		    r["name"], prim["hits"], prim["eligible"], _pct(prim["rate"]),
		    r["geo_poked"]["true"], r["geo_poked"]["false"]))
	L += ["", "## Limits", "",
	      "- Cells the probe poked (`geo_poked` true) are circular for the primary layout: the probe"
	      " wrote the body there, so a hit proves nothing about the game.",
	      "- The buffer verdict is about the buffer content in the dumps. The route verdict (the cell"
	      " byte reaches 0x6AB1) is inconclusive: the reader and the writer's store are not checked.",
	      "- When the RAM copy is the install block bit for bit, the primary-layout hit follows from the"
	      " decoder's layout (plane 2 is body[512 + 16y + x] by definition). The check then confirms"
	      " the copy and the pointer, not a read by the game.",
	      "- The fill copy (`0x2FA57..0x2FAD8`) was not observed running; the buffer may hold the block"
	      " from the loader rather than from the fill.",
	      "- Plane 2 is the decoder's reading of GEO plane 2 (`tools/por_map.py`), not a meaning.",
	      "- One quoted live base (DS 0x14A0) fixes the DGROUP-to-linear map.",
	      "- Reload runs share one block (GEO2.DAX/20), so their plane-2 values come from one block.",
	      "- Layout hypotheses were chosen before the run; neighbour and plane-offset layouts are"
	      " controls, not a search for a match.", ""]
	return "\n".join(L)


def write_outputs(rep: Dict[str, Any], out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / JSON_NAME).write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n",
	                             encoding="utf-8", newline="\n")
	(out / MD_NAME).write_text(render_markdown(rep), encoding="utf-8", newline="\n")


def _default_install() -> Optional[str]:
	return os.environ.get("OPENUA_POR_INSTALL")


def main(argv: Optional[List[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=(
	    "E2 cell-buffer check (T2.20): does the buffer at the far pointer DGROUP 0x6A5C hold each "
	    "cell's plane-2 byte? Observation-only; playable: false."))
	ap.add_argument("--install", default=_default_install(),
	                help="Pool of Radiance install folder (read only; default: $OPENUA_POR_INSTALL)")
	ap.add_argument("--run", action="append", required=True, metavar="DIR",
	                help="event-probe run folder (repeatable)")
	ap.add_argument("--walked", default=DEFAULT_WALKED,
	                help="ceiling-walked.json for plane-2 values (optional)")
	ap.add_argument("--out", default=DEFAULT_OUT, help="output folder (must be under a data folder)")
	ap.add_argument("--shuffles", type=int, default=DEFAULT_SHUFFLES,
	                help="label shuffles for the chance control (default %(default)s)")
	ap.add_argument("--seed", type=int, default=DEFAULT_SEED, help="seed for the shuffles")
	ap.add_argument("--dump-size", type=int, default=DUMP_SIZE, help=argparse.SUPPRESS)
	args = ap.parse_args(argv)
	install = Path(args.install) if args.install else None
	if install is None:
		print("REFUSED: give --install or set OPENUA_POR_INSTALL", file=sys.stderr)
		return EXIT_REFUSED
	walked = Path(args.walked) if args.walked else None
	try:
		rep = run_check(install, [Path(p) for p in args.run], walked, Path(args.out),
		                args.shuffles, args.seed, args.dump_size)
	except Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return EXIT_REFUSED
	write_outputs(rep, Path(args.out).resolve())
	print("runs %d; eligible cells %d; test cells %d; buffer verdict: %s; route verdict: %s" % (
	    rep["totals"]["runs"], rep["totals"]["eligible_cells"], rep["totals"]["test_cells"],
	    rep["verdict"]["buffer_verdict"], rep["verdict"]["route_verdict"]))
	return EXIT_OK


if __name__ == "__main__":
	sys.exit(main())
