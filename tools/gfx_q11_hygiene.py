#!/usr/bin/env python3
"""gfx_q11_hygiene.py -- read-only hygiene census of data/work (round Q, task T-Q11).

For every top-level entry of data/work (folders and files) it prints the apparent size in MiB
(sum of file sizes; du-style, without cluster rounding), the file count, the newest file mtime and
a PROPOSED class. Nothing is deleted, moved or written; the scan only lists directories and reads
file metadata (stat) and, for citations, the text of the docs and tools named below.

Classes (the proposal; the user decides any pruning, see docs/gfx-plan-q.md section 5, item 3):

  keep             cited by name in docs/por-conversion-plan.md or docs/gfx-*.md (a folder name
                   written as a path or as a bare hyphenated name, or a range
                   `frua-dos-backup-X` .. `-rN`), OR unique evidence (DOS shots, saves, the live
                   work copy, DOSBox-X states), OR the un-cited base backup of a stage (kept
                   because it may be the stage's final backup; NOT derivable from names)
  regenerable      not cited by a doc, and a line under tools/, tests/ or the Makefile names it AND
                   looks like an output (--out, out=, write...): that line is the writer CANDIDATE,
                   not verified here. Also build output (OVERRIDES) and full-suite logs (`make test`)
  prune-candidate  an un-cited -rN restore point, a tmp* leftover, a folder that code names only as
                   a reader or in a docstring (weak), or a folder that no doc and no code names
                   (orphan: weakest evidence, check before any deletion)

Docs excluded from the citation scan: docs/gfx-plan-q.md (it names the pattern, not the folders)
and docs/gfx-q11-hygiene.md (this task's own output). Code excluded: this tool and its test.

Usage:
    python tools/gfx_q11_hygiene.py                 # table to stdout (text)
    python tools/gfx_q11_hygiene.py --markdown      # the same as a Markdown table
    python tools/gfx_q11_hygiene.py --work DIR      # another work folder (default data/work)

Status: READ-ONLY census. playable: false. Labels: MEAS (sizes and dates measured here),
HYPOTHESIS (the class and the writer candidate are inferred from names and references).
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_WORK = ROOT / "data" / "work"
EXCLUDED_DOCS = {"gfx-plan-q.md", "gfx-q11-hygiene.md"}
EXCLUDED_CODE = {"gfx_q11_hygiene.py", "test_gfx_q11_hygiene.py"}
MiB = 1024 * 1024

# Folders that hold evidence no tool can regenerate (DOS shots, user-made saves, the live work copy).
UNIQUE_EVIDENCE = {
	"frua-dos-shots": "DOS screenshots of the agents' runs (evidence; not regenerable)",
	"frua-dos-saves": "SAVE folders kept aside by prepare --replace (tools/por_frua_dos.py saves_dir_for; game state)",
	"frua-dos-saves-backup-T1315": "SAVE backup kept at T13.15 (game state)",
	"frua-dos-state": "DOSBox-X state folder of the FRUA work area (user-made save states; tools/por_frua_dos.py state_dir_for)",
	"frua-dos": "the live FRUA DOS work copy (ends every DOS agent on the area-2 walls build; keep)",
	"dosbox-x": "DOSBox-X run folder: work/save slot states and states/ backups (docs/dosbox-x-savestates.md)",
	"frua-dos-restored-D5e.sha256": "hash manifest written when D5e was restored (cmp evidence)",
}

# Build output that a doc cites as a run record: the artifact itself is regenerable (it is not evidence).
OVERRIDES = {
	"openua-build": ("regenerable", "build output: `make NOEMBED=1` out-of-tree in WSL (docs/por-conversion-plan.md T12.29, cited at line 498)"),
}

BACKUP_PREFIX = "frua-dos-backup-"
RESTORE_RE = re.compile(r"-r\d+$")
TMP_RE = re.compile(r"^tmp[A-Za-z0-9_]{6,}$")
RANGE_RE = re.compile(r"frua-dos-backup-([A-Za-z0-9]+)`?\s*\.\.\s*`?-r(\d+)")
BOUNDARY = r"(?![A-Za-z0-9_-])"


@dataclass
class Entry:
	name: str
	kind: str  # "dir" or "file"
	bytes: int = 0
	files: int = 0
	newest: float = 0.0
	cls: str = ""
	basis: str = ""
	cited_by: list = field(default_factory=list)
	code_refs: list = field(default_factory=list)


def measure(path: Path) -> tuple[int, int, float]:
	"""Apparent size, file count and newest mtime under path (no symlink following; read-only)."""
	total = count = 0
	newest = 0.0
	stack = [path]
	while stack:
		current = stack.pop()
		try:
			with os.scandir(current) as it:
				for item in it:
					try:
						if item.is_symlink():
							continue
						if item.is_dir(follow_symlinks=False):
							stack.append(Path(item.path))
						else:
							st = item.stat(follow_symlinks=False)
							total += st.st_size
							count += 1
							newest = max(newest, st.st_mtime)
					except OSError:
						continue
		except OSError:
			continue
	return total, count, newest


PATH_TOKEN_RE = re.compile(r"work[/\\]([A-Za-z0-9_.-]+)")
BARE_TOKEN_RE = re.compile(r"[A-Za-z0-9_-]+")
# A code line that names an output: the folder is probably written there (a reader line is not proof).
WRITER_HINT_RE = re.compile(r"--out\b|\bout[_a-z]*\s*[=:]|\bOUT[A-Z_]*\b|\bout\b|\bwrite|--dir\b", re.IGNORECASE)


def citable_names(names: list[str]) -> tuple[set[str], set[str]]:
	"""Names that a path form (work/NAME) cites, and names that a bare token cites. The bare form is
	only used for hyphenated names of 6+ characters, so generic words ('scratch', 'pins') are not matched."""
	bare = {n for n in names if "-" in n and len(n) >= 6}
	return set(names), bare


def tokens_of(line: str, names: set[str], bare: set[str]) -> set[str]:
	hits: set[str] = set()
	for m in PATH_TOKEN_RE.finditer(line):
		tok = m.group(1)
		for cand in (tok, tok.rstrip(".")):
			if cand in names:
				hits.add(cand)
	for m in BARE_TOKEN_RE.finditer(line):
		if m.group(0) in bare:
			hits.add(m.group(0))
	return hits


def doc_files(root: Path) -> list[Path]:
	docs = root / "docs"
	found = [docs / "por-conversion-plan.md"] + sorted(docs.glob("gfx-*.md"))
	return [p for p in found if p.is_file() and p.name not in EXCLUDED_DOCS]


def code_files(root: Path) -> list[Path]:
	found = sorted((root / "tools").glob("*.py")) + sorted((root / "tests").glob("*.py"))
	found.append(root / "Makefile")
	return [p for p in found if p.is_file() and p.name not in EXCLUDED_CODE]


def expanded_range_names(text: str) -> set[str]:
	"""`frua-dos-backup-T15a` .. `-r6` cites T15a, T15a-r2 .. T15a-r6 (the plan's range form)."""
	names: set[str] = set()
	for m in RANGE_RE.finditer(text):
		base, last = m.group(1), int(m.group(2))
		names.add(BACKUP_PREFIX + base)
		names.update(f"{BACKUP_PREFIX}{base}-r{k}" for k in range(2, last + 1))
	return names


def scan_citations(names: list[str], docs: list[Path], codes: list[Path], root: Path = ROOT) -> tuple[dict, dict, set]:
	"""cited[name] = ["docs/x.md:LINE", ...]; refs[name] = [("tools/x.py:LINE", writer_hint), ...] in
	file order; ranged = names cited by the plan's range form."""
	all_names, bare = citable_names(names)
	cited: dict[str, list[str]] = {n: [] for n in names}
	refs: dict[str, list[tuple[str, bool]]] = {n: [] for n in names}
	ranged: set[str] = set()
	for path in docs:
		text = path.read_text(encoding="utf-8", errors="replace")
		ranged |= expanded_range_names(text)
		for lineno, line in enumerate(text.splitlines(), 1):
			for n in tokens_of(line, all_names, bare):
				if len(cited[n]) < 50:
					cited[n].append(f"docs/{path.name}:{lineno}")
	for path in codes:
		rel = path.relative_to(root).as_posix()
		text = path.read_text(encoding="utf-8", errors="replace")
		for lineno, line in enumerate(text.splitlines(), 1):
			for n in tokens_of(line, all_names, bare):
				if len(refs[n]) < 50:
					refs[n].append((f"{rel}:{lineno}", bool(WRITER_HINT_RE.search(line))))
	return cited, refs, ranged


def classify(entries: list[Entry], cited: dict, refs: dict, ranged: set[str]) -> None:
	for e in entries:
		e.cited_by = cited.get(e.name, [])
		if not e.cited_by and e.name in ranged:
			e.cited_by = ["docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`)"]
		e.code_refs = refs.get(e.name, [])
		base_name = companion_base(e.name)
		if e.name in OVERRIDES:
			e.cls, e.basis = OVERRIDES[e.name]
		elif e.name in UNIQUE_EVIDENCE:
			e.cls, e.basis = "keep", UNIQUE_EVIDENCE[e.name]
		elif e.cited_by:
			e.cls, e.basis = "keep", "cited: " + e.cited_by[0] + (f" (+{len(e.cited_by)-1} more)" if len(e.cited_by) > 1 else "")
		elif base_name is not None:
			e.cls, e.basis = "keep", f"hash manifest of {base_name} (companion; follows its backup)"
		elif e.name.startswith(BACKUP_PREFIX) and RESTORE_RE.search(e.name):
			e.cls, e.basis = "prune-candidate", "restore point (-rN), not cited by any doc"
		elif e.name.startswith(BACKUP_PREFIX):
			e.cls, e.basis = "keep", "stage base backup, not cited: may be the stage's final backup (USER to confirm)"
		elif TMP_RE.match(e.name):
			e.cls, e.basis = "prune-candidate", "tmp* leftover: no code in tools/ or tests/ writes a tmp-prefixed folder under data/work (HYPOTHESIS)"
		elif e.name.startswith("full-suite-"):
			e.cls, e.basis = "regenerable", "full pytest log; regenerate with `make test` (CLAUDE.md)"
		elif writers(e):
			w = writers(e)
			e.cls, e.basis = "regenerable", "writer candidate (output line): " + w[0] + (f" (+{len(w)-1} more)" if len(w) > 1 else "")
		elif e.code_refs:
			e.cls, e.basis = "prune-candidate", "named by " + e.code_refs[0][0] + " but no output line writes it (reader or docstring only; weak)"
		else:
			e.cls, e.basis = "prune-candidate", "orphan: no doc and no tool or test names it (weakest evidence; check first)"
	by_name = {e.name: e for e in entries}
	for e in entries:
		base = companion_base(e.name)
		if base is not None and base in by_name and not e.cited_by:
			e.cls = by_name[base].cls
			e.basis = f"hash manifest of {base} (companion; follows its backup, now {e.cls})"


def writers(e: Entry) -> list[str]:
	return [loc for loc, hinted in e.code_refs if hinted]


def companion_base(name: str) -> str | None:
	for suffix in (".sha256", "-live-hashes.txt"):
		if name.endswith(suffix) and name.startswith(BACKUP_PREFIX):
			return name[: -len(suffix)]
	if name.endswith(".sha256") and name.startswith("frua-dos-restored-"):
		return name[: -len(".sha256")]
	return None


def build_table(work: Path, root: Path = ROOT) -> list[Entry]:
	if not work.is_dir():
		raise SystemExit(f"no work folder at {work}")
	entries: list[Entry] = []
	for item in sorted(os.scandir(work), key=lambda i: i.name):
		if item.is_dir(follow_symlinks=False):
			size, count, newest = measure(Path(item.path))
			entries.append(Entry(item.name, "dir", size, count, newest))
		else:
			st = item.stat(follow_symlinks=False)
			entries.append(Entry(item.name, "file", st.st_size, 1, st.st_mtime))
	names = [e.name for e in entries]
	cited, refs, ranged = scan_citations(names, doc_files(root), code_files(root), root)
	classify(entries, cited, refs, ranged)
	return entries


def fmt_date(ts: float) -> str:
	return datetime.fromtimestamp(ts).strftime("%Y-%m-%d") if ts else "-"


def render(entries: list[Entry], markdown: bool) -> str:
	rows = sorted(entries, key=lambda e: (("keep", "regenerable", "prune-candidate").index(e.cls), -e.bytes))
	out = []
	if markdown:
		out.append("| Folder | Kind | MiB | Files | Newest | Class | Basis | First code reference (writer candidate) |")
		out.append("|---|---|---:|---:|---|---|---|---|")
	else:
		out.append(f"{'folder':40} {'kind':4} {'MiB':>9} {'files':>7} {'newest':10} {'class':16} basis | code ref")
	for e in rows:
		mib = e.bytes / MiB
		ref = writers(e)[0] if writers(e) else (e.code_refs[0][0] if e.code_refs else "-")
		if markdown:
			out.append(f"| `{e.name}` | {e.kind} | {mib:.2f} | {e.files} | {fmt_date(e.newest)} | {e.cls} | {e.basis} | {ref} |")
		else:
			out.append(f"{e.name:40} {e.kind:4} {mib:9.2f} {e.files:7d} {fmt_date(e.newest):10} {e.cls:16} {e.basis} | {ref}")
	out.append("")
	for cls in ("keep", "regenerable", "prune-candidate"):
		sel = [e for e in entries if e.cls == cls]
		total = sum(e.bytes for e in sel) / MiB
		out.append(f"{cls}: {len(sel)} entries, {total:.2f} MiB")
	backups = [e for e in entries if e.name.startswith(BACKUP_PREFIX)]
	dirs = [e for e in backups if e.kind == "dir"]
	out.append(f"frua-dos-backup-*: {len(backups)} entries ({len(dirs)} folders, {len(backups)-len(dirs)} files), "
	           f"{sum(e.bytes for e in backups)/MiB:.2f} MiB")
	total_all = sum(e.bytes for e in entries) / MiB
	out.append(f"data/work top level: {len(entries)} entries, {total_all:.2f} MiB apparent size")
	return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
	ap.add_argument("--work", type=Path, default=DEFAULT_WORK)
	ap.add_argument("--markdown", action="store_true")
	args = ap.parse_args(argv)
	entries = build_table(args.work.resolve())
	print(render(entries, args.markdown))
	return 0


if __name__ == "__main__":
	sys.exit(main())
