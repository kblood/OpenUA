#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. playable: false.

Extra-poke check (T2.23). Reads the ``--extra-poke`` records of event-probe runs and the RAM
dumps around them, with no emulator, and reports for every cell and every recorded extra poke:
the baseline byte (taken BEFORE the poke), the poked value, the byte after ``up``, and a
classification:

  * ``unchanged``  after == poked value
  * ``restored``   after == baseline (and not the poked value)
  * ``other``      anything else

It also tracks the byte at 0x1B4B1 (linear, the cell's plane-2 byte in the event probe runs) in
every cell, against the cell's plane-2 byte and the poked value, and gives a per-run verdict:

  * run poked at 0x1B4B1 (``watch-poked``): after == plane-2 means the engine put the buffer value
    back (rewrite); after == poked value means the step left the poke alone (unused).
  * run poked in the GEO buffer only (``buffer-poked``): after == poked buffer value means the
    engine copied the buffer into 0x1B4B1 (rewrite); after == original plane-2 means the buffer
    poke did not reach 0x1B4B1 (unused).
  * anything else, mixed cells, or a missing plane-2 value: inconclusive.

Verdict texts are one of ``engine rewrote 0x1B4B1 from the buffer``, ``unused`` and
``inconclusive``. They are computed from the numbers only. Limits: 2 cells per run in the live
runs, one dump after ``up``, so a rewrite before the event cannot be separated from a later one.

Inputs (read only, never written)
  * ``--run DIR`` (repeatable): an event-probe run folder (schema ``openua.por-event-probe``).
    Records with ``status == "ok"`` and readable baseline/after dumps (size and sha256 checked by
    ``tools/por_event_var_finder.py`` ``read_dump``) are analysed. ``extra_pokes`` is optional.
  * ``--install INSTALL`` (default ``G:/Games/Pool of Radiance``): the retail install, read only.
    The plane-2 byte of each cell is decoded from its GEO block through
    ``por_event_var_finder.Plane2Source``.
  * ``--out OUT``: output folder, must have an ancestor named ``data`` and must not be inside the
    install. Writes ``extra-poke-check.json`` and ``extra-poke-check.md``. Deterministic output:
    sorted keys, no timestamps, no absolute paths (runs are named by folder name).

Exit codes: 0 ok; 2 refused. Stdlib only, plus tools/por_event_var_finder.py and
tools/por_map.py (imported, not copied).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_event_var_finder as pev  # noqa: E402
import por_map as pm  # noqa: E402

SCHEMA = "openua.por-extra-poke-check"
SCHEMA_VERSION = 1
TOOL = "tools/por_extra_poke_check.py"
STATUS = "HYPOTHESIS, observation-only. playable: false."
DUMP_SIZE = pev.DUMP_SIZE
WATCH = 0x1B4B1                       # linear address of the cell's plane-2 byte (event-probe runs)
DEFAULT_INSTALL = "G:/Games/Pool of Radiance"
DEFAULT_OUT = "data/work/por-extra-poke-check"
JSON_NAME = "extra-poke-check.json"
MD_NAME = "extra-poke-check.md"
EXIT_OK, EXIT_REFUSED = 0, 2

REWRITE = "engine rewrote 0x1B4B1 from the buffer"
UNUSED = "unused"
INCONCLUSIVE = "inconclusive"

CLS_UNCHANGED = "unchanged"
CLS_RESTORED = "restored"
CLS_OTHER = "other"

KIND_WATCH = "watch-poked"
KIND_BUFFER = "buffer-poked"

PLANE2_ERRORS = (ValueError, OSError, KeyError, IndexError, TypeError, pm.PorMapError)

LIMITS = [
	"Two cells per run in the live runs (cells-e3.json), so four cell observations in total.",
	"One RAM dump after `up` per cell. A rewrite before the event cannot be separated from a later "
	"rewrite, because no dump was taken between the poke and the event.",
	"Where the value after the step equals the pre-poke baseline and plane-2 at the same time, a "
	"restore cannot be told apart from a rewrite from the buffer. 'unused' means only that the step "
	"left the byte at the value its test expects; it does not show the byte is never read.",
	"Both cells of each run share one expected value (plane-2 130 in run A; poke 129 in run B), so "
	"the rule cannot tell a copy from the buffer apart from a constant write. The distinct-value guard "
	"makes such a run inconclusive; the raw rule result is kept in the output.",
	"The pre-poke baseline at 0x1B4B1 is 0 in all four cells, not plane-2. The baseline is taken at "
	"the approach cell (the cell before the target), so it does not show the target's plane-2 before "
	"`up`; the after dump is the first dump that shows the target.",
	"The event text (130 in run A, 129 in run B) was seen on screen in the live runs; this tool "
	"does not read the screen and does not re-check it.",
	"Plane-2 is decoded from the GEO block by the decoder shared with the other PoR tools; it is "
	"not checked against the screen here.",
]


def _hex(addr: int) -> str:
	return "0x%05X" % addr


def classify_poke(baseline: int, value: int, after: int) -> str:
	"""unchanged (after == poked), restored (after == baseline), otherwise other."""
	if after == value:
		return CLS_UNCHANGED
	if after == baseline:
		return CLS_RESTORED
	return CLS_OTHER


def watch_kind(pokes: Sequence[Dict[str, Any]]) -> Tuple[Optional[str], Optional[int]]:
	"""(kind, poked value) for the watch test; (None, None) when the record has no usable poke."""
	valid = [p for p in pokes if p.get("classification") != "invalid-record"]
	at_watch = [p for p in valid if p["addr"] == WATCH]
	if at_watch:
		return KIND_WATCH, at_watch[-1]["value"]
	values = {p["value"] for p in valid}
	if valid and len(values) == 1:
		return KIND_BUFFER, valid[0]["value"]
	return None, None


def watch_verdict(kind: Optional[str], after: int, plane2: Optional[int],
                  poke: Optional[int]) -> Tuple[str, str]:
	"""(verdict, reason) for one cell. Uses only the after byte, plane-2 and the poked value."""
	if plane2 is None:
		return INCONCLUSIVE, "plane-2 unavailable"
	if kind is None or poke is None:
		return INCONCLUSIVE, "no extra poke in this record"
	if poke == plane2:
		return INCONCLUSIVE, "poked value equals plane-2; the two cannot be separated"
	if kind == KIND_WATCH:
		if after == plane2:
			return REWRITE, "after = plane-2, the poked byte was overwritten"
		if after == poke:
			return UNUSED, "after = poked value, the byte was not rewritten"
	else:
		if after == poke:
			return REWRITE, "after = poked buffer value, copied into 0x1B4B1"
		if after == plane2:
			return UNUSED, "after = original plane-2, the buffer poke did not reach 0x1B4B1"
	return INCONCLUSIVE, "after = %d, neither the poked value nor plane-2" % after


def _cell_row(rec: Dict[str, Any], pos: int, before: bytes, after: bytes,
              plane2: Callable[[dict], int]) -> Dict[str, Any]:
	pokes: List[Dict[str, Any]] = []
	for p in rec.get("extra_pokes") or []:
		addr = p.get("addr") if isinstance(p, dict) else None
		value = p.get("value") if isinstance(p, dict) else None
		if not (isinstance(addr, int) and isinstance(value, int)
		        and 0 <= addr < DUMP_SIZE and 0 <= value <= 255):
			pokes.append({"addr": addr, "value": value, "classification": "invalid-record"})
			continue
		b, a = before[addr], after[addr]
		pokes.append({
			"addr": addr,
			"addr_hex": _hex(addr),
			"value": value,
			"observed": p.get("observed"),
			"readback_ok": p.get("observed") == value,
			"baseline": b,
			"after": a,
			"classification": classify_poke(b, value, a),
		})
	try:
		p2: Optional[int] = int(plane2(rec))
	except PLANE2_ERRORS:
		p2 = None
	kind, poke = watch_kind(pokes)
	verdict, reason = watch_verdict(kind, after[WATCH], p2, poke)
	x, y = rec.get("x"), rec.get("y")
	idx = rec.get("index")
	return {
		"label": ("cell%03d" % idx) if isinstance(idx, int) else ("cell#%d" % (pos + 1)),
		"block": rec.get("block"),
		"x": x,
		"y": y,
		"extra_pokes": pokes,
		"watch": {
			"address": WATCH,
			"address_hex": _hex(WATCH),
			"kind": kind,
			"poked_value": poke,
			"baseline": before[WATCH],
			"after": after[WATCH],
			"plane2": p2,
			# the value a rewrite would leave in 0x1B4B1: plane-2 when the poke hit 0x1B4B1, else the poke
			"rewrite_value": (p2 if kind == KIND_WATCH else poke) if (p2 is not None and poke is not None) else None,
			"after_equals_plane2": (after[WATCH] == p2) if p2 is not None else None,
			"after_equals_poked": (after[WATCH] == poke) if poke is not None else None,
			"after_equals_baseline": after[WATCH] == before[WATCH],
			"verdict": verdict,
			"reason": reason,
		},
	}


def _load_events(run_dir: Path) -> Dict[str, Any]:
	ev = run_dir / "events.json"
	if not ev.is_file():
		raise pev.Refusal("events.json not found in run folder %s" % run_dir.name)
	try:
		doc = json.loads(ev.read_text(encoding="utf-8"))
	except (OSError, ValueError):
		raise pev.Refusal("events.json is not valid JSON in run folder %s" % run_dir.name)
	if not isinstance(doc, dict) or doc.get("schema") != pev.EVENT_SCHEMA:
		raise pev.Refusal("run folder %s is not an event-probe run (schema is not %s)"
		                  % (run_dir.name, pev.EVENT_SCHEMA))
	if not isinstance(doc.get("records"), list):
		raise pev.Refusal("events.json in %s has no records list" % run_dir.name)
	return doc


def run_verdict(cells: Sequence[Dict[str, Any]]) -> Tuple[str, str, str]:
	"""(verdict, reason, raw rule verdict) for one run.

	The raw rule: every cell must agree on a rewrite or on unused. The guard: the cells must expect at
	least two distinct values (rewrite_value), otherwise a constant write in the step would look the
	same as a copy from the buffer, and the run is inconclusive whatever the raw rule says.
	"""
	verdicts = [c["watch"]["verdict"] for c in cells]
	if not verdicts:
		return INCONCLUSIVE, "no eligible cells", INCONCLUSIVE
	if all(v == REWRITE for v in verdicts):
		raw, raw_reason = REWRITE, "all %d cells: after = buffer-derived value" % len(verdicts)
	elif all(v == UNUSED for v in verdicts):
		raw, raw_reason = UNUSED, "all %d cells: after = the value the step leaves alone" % len(verdicts)
	else:
		return (INCONCLUSIVE, "cell verdicts differ or are inconclusive (%s)" % ", ".join(sorted(set(verdicts))),
		        INCONCLUSIVE)
	expected = sorted({c["watch"]["rewrite_value"] for c in cells if c["watch"]["rewrite_value"] is not None})
	if len(expected) < 2:
		return (INCONCLUSIVE,
		        "%s, but every cell expects the same value (%s): a constant write cannot be told "
		        "from a buffer copy" % (raw_reason, ", ".join(str(v) for v in expected) or "none"),
		        raw)
	return raw, raw_reason, raw


def analyse_run(run_dir: Path, plane2: Callable[[dict], int]) -> Dict[str, Any]:
	if not run_dir.is_dir():
		raise pev.Refusal("run folder not found: %s" % run_dir.name)
	doc = _load_events(run_dir)
	records = doc["records"]
	cells: List[Dict[str, Any]] = []
	skips: Dict[str, int] = {}

	def skip(reason: str) -> None:
		skips[reason] = skips.get(reason, 0) + 1

	for pos, rec in enumerate(records):
		if not isinstance(rec, dict):
			skip("record-not-object")
			continue
		if rec.get("status") != "ok":
			skip("status-%s" % (rec.get("status"),))
			continue
		try:
			before = pev.read_dump(run_dir, (rec.get("baseline") or {}).get("ram"), DUMP_SIZE)
			after = pev.read_dump(run_dir, (rec.get("after") or {}).get("ram"), DUMP_SIZE)
		except pev.SkipCell as exc:
			skip(str(exc))
			continue
		cells.append(_cell_row(rec, pos, before, after, plane2))
	verdict, reason, raw = run_verdict(cells)
	return {
		"name": run_dir.name,
		"records": len(records),
		"eligible": len(cells),
		"skips": dict(sorted(skips.items())),
		"event_status": doc.get("status"),
		"cells": cells,
		"watch_verdict": verdict,
		"watch_reason": reason,
		"watch_rule_verdict": raw,
	}


def build_report(runs: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
	verdicts = {r["watch_verdict"] for r in runs}
	if len(verdicts) == 1 and verdicts != {INCONCLUSIVE}:
		overall, why = verdicts.pop(), "all runs agree"
	else:
		overall, why = INCONCLUSIVE, "runs disagree or are inconclusive"
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"observation_only": True,
		"watch_address": _hex(WATCH),
		"runs": list(runs),
		"overall": {"verdict": overall, "reason": why},
		"poke_classes": _poke_counts(runs),
		"limits": LIMITS,
	}


def _poke_counts(runs: Sequence[Dict[str, Any]]) -> Dict[str, int]:
	c: Dict[str, int] = {}
	for r in runs:
		for cell in r["cells"]:
			for p in cell["extra_pokes"]:
				k = p.get("classification", "invalid-record")
				c[k] = c.get(k, 0) + 1
	return dict(sorted(c.items()))


def render_markdown(rep: Dict[str, Any]) -> str:
	lines = [
		"# Extra-poke check (T2.23)",
		"",
		"Status: %s" % rep["status"],
		"",
		"Reads the `--extra-poke` records of event-probe runs and the RAM dumps taken before "
		"(baseline) and after `up`. Generated by `%s`; no absolute paths; playable: false." % TOOL,
		"",
		"Overall verdict for the watch byte %s: **%s** (%s)." % (
			rep["watch_address"], rep["overall"]["verdict"], rep["overall"]["reason"]),
		"",
		"Poke classes: `unchanged` (after = poked value), `restored` (after = baseline), "
		"`other` (neither). Baseline is read before the poke.",
		"",
	]
	for r in rep["runs"]:
		lines += [
			"## Run `%s`" % r["name"],
			"",
			"Records %d, eligible cells %d, skips %s. Event status `%s`."
			% (r["records"], r["eligible"], json.dumps(r["skips"], sort_keys=True), r["event_status"]),
			"",
			"Watch verdict: **%s** (%s). Raw rule before the distinct-value guard: %s."
			% (r["watch_verdict"], r["watch_reason"], r["watch_rule_verdict"]),
			"",
			"| cell | block | x,y | poke address | poked | observed | baseline | after | class |",
			"| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
		]
		for cell in r["cells"]:
			if not cell["extra_pokes"]:
				lines.append("| %s | %s | %s,%s | (none) | | | | | |" % (
					cell["label"], cell["block"], cell["x"], cell["y"]))
			for p in cell["extra_pokes"]:
				lines.append("| %s | %s | %s,%s | %s | %s | %s | %s | %s | %s |" % (
					cell["label"], cell["block"], cell["x"], cell["y"], p.get("addr_hex", p.get("addr")),
					p.get("value"), p.get("observed"), p.get("baseline"), p.get("after"),
					p.get("classification")))
		lines += [
			"",
			"| cell | kind | baseline 0x1B4B1 | plane-2 | poked | after 0x1B4B1 | verdict | reason |",
			"| --- | --- | --- | --- | --- | --- | --- | --- |",
		]
		for cell in r["cells"]:
			w = cell["watch"]
			lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
				cell["label"], w["kind"], w["baseline"], w["plane2"], w["poked_value"], w["after"],
				w["verdict"], w["reason"]))
		lines.append("")
	lines += ["## Limits", ""] + ["- %s" % t for t in rep["limits"]] + [""]
	return "\n".join(lines)


def write_outputs(rep: Dict[str, Any], out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / JSON_NAME).write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(out / MD_NAME).write_text(render_markdown(rep), encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Extra-poke check (T2.23): baseline, poked and after bytes "
	                                         "per cell, and the 0x1B4B1 plane-2 test. Read only.")
	ap.add_argument("--run", action="append", required=True, type=Path, metavar="DIR",
	                help="event-probe run folder (repeatable)")
	ap.add_argument("--install", type=Path, default=Path(DEFAULT_INSTALL),
	                help="retail install folder (read only, default %(default)s)")
	ap.add_argument("--out", type=Path, default=Path(DEFAULT_OUT),
	                help="output folder under a data/ folder (default %(default)s)")
	args = ap.parse_args(argv)
	try:
		out = pev.validate_out(args.out, args.install)
		if not args.install.is_dir():
			raise pev.Refusal("install folder not found")
		src = pev.Plane2Source(args.install)
		runs = [analyse_run(Path(r), src) for r in args.run]
		rep = build_report(runs)
		write_outputs(rep, out)
	except pev.Refusal as exc:
		print("REFUSED: %s" % exc, file=sys.stderr)
		return EXIT_REFUSED
	print("extra-poke check: %s; wrote %s and %s" % (rep["overall"]["verdict"], JSON_NAME, MD_NAME))
	return EXIT_OK


if __name__ == "__main__":
	sys.exit(main())
