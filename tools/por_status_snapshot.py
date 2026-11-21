#!/usr/bin/env python3
"""Pool of Radiance status snapshot: one read-only summary of the working tree.

Status: STATUS SNAPSHOT (reads files and the process list; records no new result).
playable: false.

Usage:
	python tools/por_status_snapshot.py --out DIR

DIR must be a folder under the repository's data/ folder, for example
data/work/por-status-snapshot. The tool writes exactly two files there,
por-status-snapshot.md and por-status-snapshot.json, and nothing else.

What it reads (every path in the output is relative to the repository root):
  1. data/work/por-*/ folders: each .json/.md/.txt file that carries a Tier A
     verdict (a JSON key "tier_a", or a line "tier-a: VERDICT" in text). Each
     result is attributed in this order:
       a. by key: a top-level JSON "tool" key (a tools/*.py path or stem) or
          "schema" key ("openua.por-x-y" names tools/por_x_y.py), when that names
          a tool that exists;
       b. by file name: the tools/*.py source that names the file and mentions
          tier-a. If several do, the text of the file narrows the list; if that
          still leaves several, the row says "ambiguous" rather than picking one;
       c. otherwise "unattributed".
     A file under data/work/por-handoff/**/observed/, **/source/ or **/design/
     is a copy of a result made by a handoff pack. It is counted as a copy, not
     as a result file, and is never attributed.
  2. data/work/full-suite-*.txt: the last line with pytest counts, and its mtime.
  3. docs/por-conversion-plan.md: the latest dated progress-log entry
     ("- **YYYY-MM-DD ..."), and the number of task lines ("- T...") tagged
     DONE / H / BLOCKED / STARTED (a simple first-40-characters match).
  4. docs/por-*.md: files containing the wording "not run" or "NOT run", and the
     evidence-status label counts from docs/por-evidence-status.md. No mtime-versus-
     evidence comparison is made.
  5. Running processes whose image name starts with dosbox-x (tasklist on
     Windows, ps elsewhere; reported as unavailable if the command is missing),
     and whether data/work/dosbox-x/overlay/POOLRAD is empty.

The output is counts and file facts only. The tool runs no other tool, starts no
emulator, and judges no result.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

REPO = Path(__file__).resolve().parent.parent

SCHEMA = "openua.por-status-snapshot"
SCHEMA_VERSION = 2
MD_NAME = "por-status-snapshot.md"
JSON_NAME = "por-status-snapshot.json"

EVIDENCE_LABELS = (
	"verified-on-original", "reproduced-from-captures", "hypothesis",
	"self-check", "contradicted", "inconclusive", "not-run",
)

TIER_A_TEXT = re.compile(r"^tier-a:[ \t]*(\S+)[ \t]*$", re.M)
TIER_C_TEXT = re.compile(r"^tier-c:[ \t]*(\S+)[ \t]*$", re.M)
PLAYABLE_TEXT = re.compile(r"^playable:[ \t]*(true|false)\b", re.M)
TIER_A_SOURCE = re.compile(r"tier[-_]a", re.I)
SUITE_LINE = re.compile(r"\d+ (passed|failed)")
SUITE_COUNT = re.compile(r"(\d+) (passed|failed|errors?|skipped|deselected|xfailed|xpassed)\b")
PLAN_DATED = re.compile(r"^- \*\*(\d{4}-\d{2}-\d{2})(?: (\d{2}:\d{2}))?")
PLAN_TASK = re.compile(r"^- (T\d+(?:\.\d+[a-z]*)?)\b")
NOT_RUN = re.compile(r"\bnot run\b")
NOT_RUN_UPPER = re.compile(r"\bNOT run\b")
EVIDENCE_ROW = re.compile(r"^\| *\d+ *\|")
EVIDENCE_COUNTS = re.compile(r"\*\*Counts\*\* \((\d+) rows?\)")
DOSBOX_PREFIX = "dosbox-x"
HANDOFF_COPY_DIRS = ("observed", "source", "design")


def _rel(path: Path, root: Path) -> str:
	return path.relative_to(root).as_posix()


def _iso(ts: float) -> str:
	return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat(timespec="seconds")


def _first_key(obj, key: str):
	"""Value under `key`: a direct key first, then depth first in document order."""
	if isinstance(obj, dict):
		if key in obj:
			return obj[key]
		children = obj.values()
	elif isinstance(obj, list):
		children = obj
	else:
		return None
	for child in children:
		found = _first_key(child, key)
		if found is not None:
			return found
	return None


# --- 1. Tier A results -------------------------------------------------------

def tier_a_tool_sources(root: Path) -> dict:
	"""tools/por_*.py whose source mentions tier-a / tier_a: {module stem: source text}."""
	sources = {}
	for py in sorted((root / "tools").glob("por_*.py")):
		text = py.read_text(encoding="utf-8", errors="replace")
		if TIER_A_SOURCE.search(text):
			sources[py.stem] = text
	return sources


def attribute(name: str, text: str, sources: dict) -> str:
	cands = [stem for stem, src in sources.items() if name in src]
	if len(cands) > 1:
		narrowed = [s for s in cands if s in text or s.replace("_", "-") in text]
		if narrowed:
			cands = narrowed
	if not cands:
		return "unattributed"
	if len(cands) == 1:
		return cands[0]
	return "ambiguous: " + "|".join(sorted(cands))


def _is_tool(root: Path, stem: str) -> bool:
	return bool(stem) and (root / "tools" / (stem + ".py")).is_file()


def key_tool(doc, root: Path) -> Optional[str]:
	"""The tool named by a top-level "tool" or "schema" key of a JSON document, or None.

	"tool" is a tools/*.py path or stem ("tools/por_observed_events.py");
	"schema" is "openua.por-observed-events", which names tools/por_observed_events.py.
	A key that names no tool file in the repository is ignored.
	"""
	if not isinstance(doc, dict):
		return None
	tool = doc.get("tool")
	if isinstance(tool, str) and tool.strip():
		stem = Path(tool.strip().replace("\\", "/")).name
		if stem.endswith(".py"):
			stem = stem[:-3]
		if _is_tool(root, stem):
			return stem
	schema = doc.get("schema")
	if isinstance(schema, str) and schema.startswith("openua."):
		stem = schema[len("openua."):].replace("-", "_")
		if _is_tool(root, stem):
			return stem
	return None


def is_handoff_copy(path: Path, root: Path) -> bool:
	"""True for a copy under data/work/por-handoff/**/observed|source|design/**."""
	try:
		parts = path.relative_to(root).parts
	except ValueError:
		return False
	return (len(parts) >= 5 and parts[:3] == ("data", "work", "por-handoff")
		and any(p in HANDOFF_COPY_DIRS for p in parts[3:-1]))


def classify(name: str, text: str, doc, sources: dict, root: Path) -> tuple:
	"""(tool, how) for a result file: how is "key", "name", "ambiguous" or "unattributed"."""
	by_key = key_tool(doc, root)
	if by_key is not None:
		return by_key, "key"
	tool = attribute(name, text, sources)
	if tool == "unattributed":
		return tool, "unattributed"
	if tool.startswith("ambiguous: "):
		return tool, "ambiguous"
	return tool, "name"


def _tier_row(path: Path, text: str, sources: dict, root: Path, folder: str) -> Optional[dict]:
	doc = None
	if path.suffix.lower() == ".json":
		if '"tier_a"' not in text:
			return None
		try:
			doc = json.loads(text)
		except ValueError:
			return None
		verdict = _first_key(doc, "tier_a")
		if not isinstance(verdict, str):
			return None
		playable = _first_key(doc, "playable")
		tier_c = _first_key(doc, "tier_c")
		fmt = "json"
	else:
		m = TIER_A_TEXT.search(text)
		if not m:
			return None
		verdict = m.group(1)
		p = PLAYABLE_TEXT.search(text)
		playable = (p.group(1) == "true") if p else None
		c = TIER_C_TEXT.search(text)
		tier_c = c.group(1) if c else None
		fmt = "text"
	if not isinstance(playable, bool):
		playable = None
	if not isinstance(tier_c, str):
		tier_c = None
	tool, how = classify(path.name, text, doc, sources, root)
	return {
		"folder": folder,
		"path": _rel(path, root),
		"tool": tool,
		"attribution": how,
		"format": fmt,
		"tier_a": verdict,
		"playable": playable,
		"tier_c": tier_c,
	}


def scan_tier_a(root: Path) -> dict:
	work = root / "data" / "work"
	folders = sorted(p for p in work.glob("por-*") if p.is_dir()) if work.is_dir() else []
	sources = tier_a_tool_sources(root)
	rows = []
	copies = []
	for folder in folders:
		for f in sorted(folder.rglob("*")):
			if not f.is_file() or f.suffix.lower() not in (".json", ".md", ".txt"):
				continue
			text = f.read_text(encoding="utf-8", errors="replace")
			row = _tier_row(f, text, sources, root, folder.name)
			if not row:
				continue
			if is_handoff_copy(f, root):
				copies.append(row["path"])
				continue
			rows.append(row)
	by_folder = {}
	for r in rows:
		entry = by_folder.setdefault(r["folder"], {"folder": r["folder"], "files": 0,
			"verdicts": Counter(), "tools": set()})
		entry["files"] += 1
		entry["verdicts"][r["tier_a"]] += 1
		entry["tools"].add(r["tool"])
	folder_rows = []
	for name in sorted(by_folder):
		e = by_folder[name]
		folder_rows.append({"folder": name, "files": e["files"],
			"verdicts": dict(sorted(e["verdicts"].items())), "tools": sorted(e["tools"])})
	how = Counter(r["attribution"] for r in rows)
	return {
		"folders_scanned": len(folders),
		"folders_with_result": len(by_folder),
		"result_files": len(rows),
		"classes": {
			"by_key": how["key"],
			"by_file_name": how["name"],
			"copies": len(copies),
			"ambiguous": how["ambiguous"],
			"unattributed": how["unattributed"],
		},
		"copy_paths": sorted(copies),
		"verdict_counts": dict(sorted(Counter(r["tier_a"] for r in rows).items())),
		"playable_counts": {
			"false": sum(1 for r in rows if r["playable"] is False),
			"true": sum(1 for r in rows if r["playable"] is True),
			"absent": sum(1 for r in rows if r["playable"] is None),
		},
		"tier_c_counts": dict(sorted(Counter(r["tier_c"] or "absent" for r in rows).items())),
		"folders": folder_rows,
		"results": rows,
	}


# --- 2. Full-suite logs ------------------------------------------------------

def scan_full_suite(root: Path) -> dict:
	work = root / "data" / "work"
	logs = []
	if work.is_dir():
		for f in sorted(work.glob("full-suite-*.txt")):
			summary = None
			for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
				if SUITE_LINE.search(line):
					summary = line.strip()
			counts = None
			if summary is not None:
				counts = {}
				for num, kind in SUITE_COUNT.findall(summary):
					counts[kind] = int(num)
			logs.append({
				"file": _rel(f, root),
				"mtime_utc": _iso(f.stat().st_mtime),
				"mtime_epoch": f.stat().st_mtime,
				"summary_line": summary,
				"counts": counts,
			})
	latest = max(logs, key=lambda d: d["mtime_epoch"]) if logs else None
	if latest is not None:
		latest = {k: v for k, v in latest.items() if k != "mtime_epoch"}
	logs = [{k: v for k, v in d.items() if k != "mtime_epoch"} for d in logs]
	return {"logs": logs, "latest": latest}


# --- 3. Plan -----------------------------------------------------------------

def task_status(line: str) -> str:
	head = line[:40]
	if " DONE" in head:
		return "done"
	if re.search(r" H(?=[ :+,.;)]|$)", head):
		return "h"
	if "BLOCKED" in head:
		return "blocked"
	if "STARTED" in head:
		return "started"
	return "untagged"


def scan_plan(root: Path) -> dict:
	path = root / "docs" / "por-conversion-plan.md"
	if not path.is_file():
		return {"present": False}
	lines = path.read_text(encoding="utf-8").splitlines()
	dated = []
	for i, line in enumerate(lines, 1):
		m = PLAN_DATED.match(line)
		if m:
			dated.append((m.group(1), i, m.group(2)))
	latest = None
	if dated:
		d, i, t = max(dated, key=lambda x: (x[0], x[1]))
		latest = {"date": d, "line": i, "time": t}
	counts = Counter()
	ids = set()
	for line in lines:
		m = PLAN_TASK.match(line)
		if not m:
			continue
		ids.add(m.group(1))
		counts[task_status(line)] += 1
	total = sum(counts.values())
	return {
		"present": True,
		"latest_dated_entry": latest,
		"dated_entries": len(dated),
		"task_lines": {
			"total": total,
			"done": counts["done"],
			"h": counts["h"],
			"blocked": counts["blocked"],
			"started": counts["started"],
			"untagged": counts["untagged"],
		},
		"distinct_task_ids": len(ids),
		"note": "counts are task lines; an id can appear on more than one line",
	}


# --- 4. Notes and evidence status -------------------------------------------

def _evidence_counts(path: Path) -> dict:
	if not path.is_file():
		return {"present": False}
	text = path.read_text(encoding="utf-8")
	m = EVIDENCE_COUNTS.search(text)
	stated = int(m.group(1)) if m else None
	counts = {label: 0 for label in EVIDENCE_LABELS}
	rows = 0
	unmatched = 0
	for line in text.splitlines():
		if not EVIDENCE_ROW.match(line):
			continue
		cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
		rows += 1
		if len(cells) < 3:
			unmatched += 1
			continue
		token = re.split(r"[\s,;(]", cells[2].replace("*", "").replace("`", "").strip())[0]
		if token in counts:
			counts[token] += 1
		else:
			unmatched += 1
	return {"present": True, "rows": rows, "stated_rows": stated,
		"label_counts": counts, "unmatched_rows": unmatched}


def scan_docs(root: Path) -> dict:
	docs = root / "docs"
	notes = sorted(docs.glob("por-*.md")) if docs.is_dir() else []
	wording = []
	for p in notes:
		text = p.read_text(encoding="utf-8", errors="replace")
		a = len(NOT_RUN.findall(text))
		b = len(NOT_RUN_UPPER.findall(text))
		if a or b:
			wording.append({"path": _rel(p, root), "not_run": a, "NOT_run": b})
	return {
		"notes_scanned": len(notes),
		"notes_with_not_run_wording": len(wording),
		"notes": wording,
		"evidence_status": _evidence_counts(docs / "por-evidence-status.md"),
	}


# --- 5. Processes and overlay -----------------------------------------------

def list_processes() -> Optional[list]:
	"""Image names of running processes, or None when the command is unavailable."""
	try:
		if os.name == "nt":
			proc = subprocess.run(["tasklist", "/FO", "CSV", "/NH"],
				capture_output=True, text=True, timeout=30)
			names = [row[0] for row in csv.reader(io.StringIO(proc.stdout)) if row]
		else:
			proc = subprocess.run(["ps", "-A", "-o", "comm="],
				capture_output=True, text=True, timeout=30)
			names = [os.path.basename(x.strip()) for x in proc.stdout.splitlines() if x.strip()]
	except (OSError, subprocess.SubprocessError):
		return None
	if proc.returncode != 0 and not names:
		return None
	return names


def scan_processes(lister: Callable[[], Optional[list]]) -> dict:
	names = lister()
	if names is None:
		return {"available": False, "instances": None, "image_names": []}
	hits = [n for n in names if n.lower().startswith(DOSBOX_PREFIX)]
	return {"available": True, "instances": len(hits), "image_names": sorted(set(hits))}


def scan_overlay(root: Path) -> dict:
	p = root / "data" / "work" / "dosbox-x" / "overlay" / "POOLRAD"
	rel = _rel(p, root) if p.is_relative_to(root) else "data/work/dosbox-x/overlay/POOLRAD"
	if not p.is_dir():
		return {"path": rel, "exists": p.exists(), "entries": None, "empty": None}
	entries = sum(1 for _ in p.iterdir())
	return {"path": rel, "exists": True, "entries": entries, "empty": entries == 0}


# --- assembly and rendering --------------------------------------------------

def build_snapshot(root: Path = REPO, *, now: Optional[datetime] = None,
		process_lister: Callable[[], Optional[list]] = list_processes) -> dict:
	root = Path(root)
	now = now or datetime.now(timezone.utc)
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"playable": False,
		"generated_utc": now.isoformat(timespec="seconds"),
		"tier_a": scan_tier_a(root),
		"full_suite": scan_full_suite(root),
		"plan": scan_plan(root),
		"docs": scan_docs(root),
		"processes": scan_processes(process_lister),
		"overlay_poolrad": scan_overlay(root),
	}


def _cell(text) -> str:
	return str(text).replace("|", "\\|")


def _counts_text(d: Optional[dict]) -> str:
	if not d:
		return "none"
	return ", ".join("%s %s" % (v, k) for k, v in d.items())


def _classes_text(c: dict) -> str:
	return ("by key %d, by file name %d, copies %d (not result files), ambiguous %d, "
		"unattributed %d") % (c["by_key"], c["by_file_name"], c["copies"], c["ambiguous"],
		c["unattributed"])


def render_markdown(snap: dict) -> str:
	t = snap["tier_a"]
	fs = snap["full_suite"]
	pl = snap["plan"]
	dc = snap["docs"]
	pr = snap["processes"]
	ov = snap["overlay_poolrad"]
	L = ["# Pool of Radiance status snapshot", "",
		"Status: SNAPSHOT (read-only; records no new result). `playable: false`.", "",
		"Generated (UTC): %s. Written by `tools/por_status_snapshot.py`; every path below is "
		"relative to the repository root." % snap["generated_utc"], "",
		"## Headline", ""]
	L.append("- Tier A result files: %d, in %d of %d `data/work/por-*` folders. Verdicts: %s."
		% (t["result_files"], t["folders_with_result"], t["folders_scanned"],
		   _counts_text(t["verdict_counts"])))
	L.append("- Tier A `playable`: false %d, true %d, absent %d."
		% (t["playable_counts"]["false"], t["playable_counts"]["true"], t["playable_counts"]["absent"]))
	L.append("- Tier A attribution: %s." % _classes_text(t["classes"]))
	if fs["latest"]:
		lt = fs["latest"]
		L.append("- Latest full-suite log (by mtime): `%s`, %s. Counts: %s."
			% (lt["file"], lt["mtime_utc"], _counts_text(lt["counts"]) if lt["counts"] else "no summary line"))
	else:
		L.append("- Full-suite logs: none found.")
	if pl["present"]:
		le = pl["latest_dated_entry"]
		tl = pl["task_lines"]
		when = ("%s (line %d%s)" % (le["date"], le["line"], (", " + le["time"]) if le["time"] else "")
			if le else "none")
		L.append("- Plan latest dated entry: %s. Task lines %d: DONE %d, H %d, BLOCKED %d, STARTED %d, untagged %d."
			% (when, tl["total"], tl["done"], tl["h"], tl["blocked"], tl["started"], tl["untagged"]))
	L.append("- `docs/por-*.md` notes: %d; with 'not run' / 'NOT run' wording: %d."
		% (dc["notes_scanned"], dc["notes_with_not_run_wording"]))
	ev = dc["evidence_status"]
	if ev["present"]:
		L.append("- Evidence-status table rows: %d (stated %s). Labels: %s."
			% (ev["rows"], ev["stated_rows"], _counts_text(ev["label_counts"])))
	if pr["available"]:
		L.append("- Running `dosbox-x*` processes: %d." % pr["instances"])
	else:
		L.append("- Running `dosbox-x*` processes: process list unavailable.")
	if ov["exists"]:
		L.append("- `%s`: %d entries (empty: %s)." % (ov["path"], ov["entries"], ov["empty"]))
	else:
		L.append("- `%s`: not present." % ov["path"])
	L += ["", "## 1. Tier A results", ""]
	L.append("Attribution: %s." % _classes_text(t["classes"]))
	L.append("")
	if t["results"]:
		L += ["| Folder | Tool | File | tier-a | playable | tier_c |",
			"|---|---|---|---|---|---|"]
		for r in t["results"]:
			L.append("| %s | %s | `%s` | %s | %s | %s |" % (
				_cell(r["folder"]), _cell(r["tool"]), _cell(r["path"]), _cell(r["tier_a"]),
				"absent" if r["playable"] is None else str(r["playable"]).lower(),
				_cell(r["tier_c"] or "absent")))
	else:
		L.append("No file with a Tier A verdict was found.")
	L += ["", "## 2. Full-suite logs", ""]
	if fs["logs"]:
		L += ["| File | mtime (UTC) | Last summary line | Counts |", "|---|---|---|---|"]
		for lg in fs["logs"]:
			L.append("| `%s` | %s | %s | %s |" % (_cell(lg["file"]), lg["mtime_utc"],
				_cell(lg["summary_line"] or "none"), _cell(_counts_text(lg["counts"]) if lg["counts"] else "none")))
	else:
		L.append("No `data/work/full-suite-*.txt` log found.")
	L += ["", "## 3. Plan", ""]
	if pl["present"]:
		le = pl["latest_dated_entry"]
		L.append("- Latest dated entry: %s, line %s%s." % (le["date"] if le else "none",
			le["line"] if le else "-", (", time " + le["time"]) if le and le["time"] else ""))
		L.append("- Dated entries: %d." % pl["dated_entries"])
		tl = pl["task_lines"]
		L.append("- Task lines: %d (DONE %d, H %d, BLOCKED %d, STARTED %d, untagged %d)."
			% (tl["total"], tl["done"], tl["h"], tl["blocked"], tl["started"], tl["untagged"]))
		L.append("- Distinct task ids: %d. %s" % (pl["distinct_task_ids"], pl["note"]))
	else:
		L.append("`docs/por-conversion-plan.md` not present.")
	L += ["", "## 4. Notes and evidence status", ""]
	L.append("- `docs/por-*.md` scanned: %d. Files with 'not run' or 'NOT run': %d."
		% (dc["notes_scanned"], dc["notes_with_not_run_wording"]))
	for n in dc["notes"]:
		L.append("  - `%s`: 'not run' %d, 'NOT run' %d" % (_cell(n["path"]), n["not_run"], n["NOT_run"]))
	if ev["present"]:
		L.append("- Evidence-status table: %d rows (stated %s), unmatched %d."
			% (ev["rows"], ev["stated_rows"], ev["unmatched_rows"]))
		for lab in EVIDENCE_LABELS:
			L.append("  - %s: %d" % (lab, ev["label_counts"][lab]))
	else:
		L.append("`docs/por-evidence-status.md` not present.")
	L += ["", "## 5. Processes and overlay", ""]
	if pr["available"]:
		L.append("- `dosbox-x*` process instances: %d. Image names: %s."
			% (pr["instances"], ", ".join(pr["image_names"]) or "none"))
	else:
		L.append("- Process list unavailable (command missing or failed).")
	if ov["exists"]:
		L.append("- `%s`: exists, %d entries, empty: %s." % (ov["path"], ov["entries"], ov["empty"]))
	else:
		L.append("- `%s`: not present." % ov["path"])
	L += ["", "Not implemented: the mtime-versus-evidence staleness comparison (section 4 uses the "
		"'not run' wording rule only). `playable: false` for every row.", ""]
	return "\n".join(L)


def check_out_dir(out: Path, root: Path = REPO) -> Path:
	"""Return the resolved --out folder, or raise ValueError unless it is under root/data."""
	data = (root / "data").resolve()
	target = out.resolve()
	if target == data or data not in target.parents:
		raise ValueError("--out must be a folder under the repository's data/ folder")
	return target


def write_outputs(snap: dict, out: Path, root: Path = REPO) -> list:
	target = check_out_dir(out, root)
	target.mkdir(parents=True, exist_ok=True)
	md_path = target / MD_NAME
	json_path = target / JSON_NAME
	md_path.write_text(render_markdown(snap), encoding="utf-8")
	json_path.write_text(json.dumps(snap, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	return [md_path, json_path]


def main(argv=None) -> int:
	ap = argparse.ArgumentParser(description="Read-only Pool of Radiance status snapshot "
		"(playable: false). Writes por-status-snapshot.md and .json under --out.")
	ap.add_argument("--out", required=True, metavar="DIR",
		help="folder under the repository's data/ folder (created if missing)")
	args = ap.parse_args(argv)
	try:
		out = check_out_dir(Path(args.out))
	except ValueError as e:
		print("refused: %s" % e, file=sys.stderr)
		return 2
	snap = build_snapshot(REPO)
	paths = write_outputs(snap, out, REPO)
	t = snap["tier_a"]
	print("tier-a result files: %d in %d of %d por-* folders (verdicts: %s)"
		% (t["result_files"], t["folders_with_result"], t["folders_scanned"],
		   _counts_text(t["verdict_counts"])))
	print("tier-a attribution: %s" % _classes_text(t["classes"]))
	fs = snap["full_suite"]["latest"]
	print("latest full-suite: %s" % (("%s %s" % (fs["file"], _counts_text(fs["counts"])))
		if fs else "none"))
	pl = snap["plan"]
	if pl["present"]:
		tl = pl["task_lines"]
		print("plan: latest dated entry %s; task lines %d (DONE %d, H %d, BLOCKED %d, STARTED %d)"
			% (pl["latest_dated_entry"]["date"] if pl["latest_dated_entry"] else "none",
			   tl["total"], tl["done"], tl["h"], tl["blocked"], tl["started"]))
	print("notes: %d por-*.md, %d with 'not run' wording"
		% (snap["docs"]["notes_scanned"], snap["docs"]["notes_with_not_run_wording"]))
	pr = snap["processes"]
	print("dosbox-x processes: %s" % (pr["instances"] if pr["available"] else "unavailable"))
	ov = snap["overlay_poolrad"]
	print("overlay POOLRAD: %s" % ("missing" if not ov["exists"] else
		("empty" if ov["empty"] else "%d entries" % ov["entries"])))
	for p in paths:
		print("wrote %s" % _rel(p, REPO))
	print("playable: false")
	return 0


if __name__ == "__main__":
	sys.exit(main())
