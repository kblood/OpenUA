#!/usr/bin/env python3
"""Keep a `data/work` scratch folder small: keep the newest N entries.

Entries are the direct children (files and folders) of --root. They are
ranked by newest modification time; a folder's time is the newest mtime of
anything inside it (walk capped at --walk-cap entries per folder, so the
ranking stays fast on large trees).

Dry-run is the default. Nothing is deleted without --apply. Each entry that
would be removed is checked against the docs in --cited-docs; a cited entry
is reported as CITED, and is only kept with --protect-cited.

Safety:
  * --root must be a real directory, not a symlink or junction, and a strict
    descendant of a directory named `work` whose parent is named `data`
    (i.e. .../data/work/<something>).
  * A raw `..` component in --root is refused.
  * A root that contains `.git` is refused.
  * --keep must be >= 1.
  * Symlink and junction entries are never followed and never deleted; they
    are reported as skipped.
  * The index file (PRUNED-<yyyymmdd>.md, or --index-out) is never an entry.

Exit codes: 0 ok, 1 some removal failed, 2 refused (or bad arguments).

Examples:
  python tools/por_work_prune.py --root data/work/por-survey --keep 10 --cited-docs docs
  python tools/por_work_prune.py --root data/work/por-survey --keep 10 --cited-docs docs --apply
"""
from __future__ import annotations

import argparse
import datetime as _dt
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

MB = 1024 * 1024
DEFAULT_WALK_CAP = 5000
INDEX_RE = re.compile(r"^PRUNED-\d{8}\.md$")


class Refusal(Exception):
    """The request is refused for safety; nothing is touched."""


@dataclass
class Entry:
    name: str
    path: str
    is_dir: bool
    mtime: float
    size: int
    cited_by: list[str] = field(default_factory=list)


@dataclass
class Plan:
    root: str
    keep: int
    kept: list[Entry]
    remove: list[Entry]
    skipped_links: list[str]
    warnings: list[str]
    cited_checked: bool


# --------------------------------------------------------------------------
# filesystem helpers


def is_link(path: str) -> bool:
    """True for symlinks and (on Windows) junctions."""
    if os.path.islink(path):
        return True
    isjunction = getattr(os.path, "isjunction", None)
    return bool(isjunction and isjunction(path))


def newest_mtime(path: str, cap: int) -> float:
    """Newest mtime of `path` and of up to `cap` entries beneath it."""
    newest = os.lstat(path).st_mtime
    seen = 0
    stack = [path]
    while stack and seen < cap:
        current = stack.pop()
        try:
            it = os.scandir(current)
        except OSError:
            continue
        with it:
            for entry in it:
                seen += 1
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if st.st_mtime > newest:
                    newest = st.st_mtime
                if entry.is_dir(follow_symlinks=False):
                    stack.append(entry.path)
                if seen >= cap:
                    break
    return newest


def tree_size(path: str) -> int:
    """Total bytes under `path` (symlinks counted by their own size, not followed)."""
    if not os.path.isdir(path) or is_link(path):
        try:
            return os.lstat(path).st_size
        except OSError:
            return 0
    total = 0
    for dirpath, _dirnames, filenames in os.walk(path, followlinks=False):
        for fname in filenames:
            try:
                total += os.lstat(os.path.join(dirpath, fname)).st_size
            except OSError:
                pass
    return total


# --------------------------------------------------------------------------
# validation


def validate_root(root: str) -> Path:
    """Return the resolved root, or raise Refusal."""
    if ".." in Path(root).parts:
        raise Refusal(f"refused: --root must not contain '..': {root}")
    if not os.path.lexists(root):
        raise Refusal(f"refused: --root does not exist: {root}")
    if is_link(root):
        raise Refusal(f"refused: --root is a symlink or junction: {root}")
    if not os.path.isdir(root):
        raise Refusal(f"refused: --root is not a directory: {root}")
    resolved = Path(root).resolve()
    parts = resolved.parts
    # Need .../data/work/<something>: a `work` (not the root itself) whose
    # parent is `data`.
    under_data_work = any(
        parts[i] == "work" and parts[i - 1] == "data"
        for i in range(1, len(parts) - 1)
    )
    if not under_data_work:
        raise Refusal(
            "refused: --root must be a strict descendant of data/work/ "
            f"(got {resolved})")
    if os.path.lexists(os.path.join(root, ".git")):
        raise Refusal(f"refused: --root contains .git: {resolved}")
    return resolved


def parse_date(text: str | None) -> str:
    """Return the UTC date as yyyymmdd; `text` is YYYY-MM-DD or YYYYMMDD."""
    if text is None:
        return _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d")
    candidate = text.replace("-", "")
    if not re.fullmatch(r"\d{8}", candidate):
        raise Refusal(f"refused: --date must be YYYY-MM-DD or YYYYMMDD: {text}")
    try:
        _dt.date(int(candidate[:4]), int(candidate[4:6]), int(candidate[6:]))
    except ValueError:
        raise Refusal(f"refused: --date is not a real date: {text}")
    return candidate


# --------------------------------------------------------------------------
# citations


def load_docs(docs_dir: str) -> dict[str, str]:
    if not os.path.isdir(docs_dir):
        raise Refusal(f"refused: --cited-docs is not a directory: {docs_dir}")
    texts = {}
    for fname in sorted(os.listdir(docs_dir)):
        if not fname.endswith(".md"):
            continue
        fpath = os.path.join(docs_dir, fname)
        if not os.path.isfile(fpath):
            continue
        with open(fpath, encoding="utf-8", errors="replace") as fh:
            texts[fname] = fh.read()
    return texts


def citation_pattern(name: str) -> re.Pattern:
    """Match `name` as a whole token, so 'aprobe1' does not match 'aprobe10'."""
    return re.compile(r"(?<![A-Za-z0-9_.\-])" + re.escape(name) + r"(?![A-Za-z0-9_\-])")


def find_citers(name: str, docs: dict[str, str]) -> list[str]:
    pat = citation_pattern(name)
    return [doc for doc in sorted(docs) if pat.search(docs[doc])]


# --------------------------------------------------------------------------
# planning


def collect_entries(root: str, walk_cap: int) -> tuple[list[Entry], list[str]]:
    entries: list[Entry] = []
    skipped: list[str] = []
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if is_link(path):
            skipped.append(name)
            continue
        if INDEX_RE.match(name) and os.path.isfile(path):
            continue  # a prune index is never an entry
        is_dir = os.path.isdir(path)
        mtime = newest_mtime(path, walk_cap) if is_dir else os.lstat(path).st_mtime
        entries.append(Entry(name=name, path=path, is_dir=is_dir,
                             mtime=mtime, size=0))
    return entries, skipped


def make_plan(root: str, keep: int, protect: list[str], cited_docs: str | None,
              protect_cited: bool, walk_cap: int) -> Plan:
    if keep < 1:
        raise Refusal(f"refused: --keep must be >= 1 (got {keep})")
    entries, skipped = collect_entries(root, walk_cap)
    warnings: list[str] = []
    all_names = set(os.listdir(root))
    for name in protect:
        if name not in all_names:
            warnings.append(f"warning: --protect {name!r} does not exist in root")
        elif name in skipped:
            warnings.append(f"warning: --protect {name!r} is a link and is skipped anyway")

    docs = load_docs(cited_docs) if cited_docs else None
    if docs is not None:
        for e in entries:
            e.cited_by = find_citers(e.name, docs)

    # Rank newest first; ties broken by name for determinism.
    ranked = sorted(entries, key=lambda e: (-e.mtime, e.name))
    top = {e.name for e in ranked[:keep]}
    protected = set(protect) & {e.name for e in entries}
    if protect_cited and docs is not None:
        protected |= {e.name for e in entries if e.cited_by}

    kept_names = top | protected
    kept = [e for e in ranked if e.name in kept_names]
    remove = [e for e in ranked if e.name not in kept_names]

    for e in entries:
        e.size = tree_size(e.path)
    return Plan(root=root, keep=keep, kept=kept, remove=remove,
                skipped_links=skipped, warnings=warnings,
                cited_checked=docs is not None)


# --------------------------------------------------------------------------
# output


def fmt_mb(nbytes: int) -> str:
    return f"{nbytes / MB:.2f} MB"


def cited_text(e: Entry, cited_checked: bool) -> str:
    if not cited_checked:
        return "cited: not checked"
    if not e.cited_by:
        return "cited by 0 docs"
    first = ", ".join(e.cited_by[:3])
    more = "" if len(e.cited_by) <= 3 else ", ..."
    return f"CITED by {len(e.cited_by)} doc(s): {first}{more}"


def render_report(plan: Plan, apply: bool) -> list[str]:
    lines = [f"root: {plan.root}", f"keep: {plan.keep}",
             f"mode: {'APPLY' if apply else 'dry-run (no --apply)'}", ""]
    lines.append(f"kept ({len(plan.kept)}):")
    for e in plan.kept:
        lines.append(f"  {e.name}  [{fmt_mb(e.size)}]")
    lines.append("")
    lines.append(f"would remove ({len(plan.remove)}):")
    for e in plan.remove:
        lines.append(f"  {e.name}  [{fmt_mb(e.size)}]  {cited_text(e, plan.cited_checked)}")
    if plan.skipped_links:
        lines.append("")
        lines.append(f"skipped links ({len(plan.skipped_links)}), never followed or deleted:")
        for name in plan.skipped_links:
            lines.append(f"  {name}")
    lines.append("")
    total = sum(e.size for e in plan.remove)
    n_cited = sum(1 for e in plan.remove if e.cited_by)
    lines.append(f"totals: would remove {len(plan.remove)} entries, "
                 f"{fmt_mb(total)}; {n_cited} of them cited by docs"
                 if plan.cited_checked else
                 f"totals: would remove {len(plan.remove)} entries, {fmt_mb(total)}")
    return lines


def render_index(plan: Plan, removed: list[Entry], date_compact: str) -> str:
    iso = f"{date_compact[:4]}-{date_compact[4:6]}-{date_compact[6:]}"
    total = sum(e.size for e in removed)
    out = [f"# Pruned `{os.path.basename(plan.root)}` ({iso})", "",
           f"Removed by `tools/por_work_prune.py --root {os.path.basename(plan.root)} "
           f"--keep {plan.keep}`: {len(removed)} entries, {fmt_mb(total)}. "
           "Newest entries were kept.", ""]
    if plan.cited_checked:
        cited = [e for e in removed if e.cited_by]
        out.append(f"{len(cited)} of the removed entries are cited by docs. "
                   "The docs' findings stand as written; the raw files are gone, "
                   "so regenerate them with the tool named in the doc to re-check.")
        out.append("")
    out.append("## Removed entries")
    out.append("")
    if not removed:
        out.append("(none)")
    for e in removed:
        if plan.cited_checked:
            cites = ", ".join(e.cited_by) if e.cited_by else "not cited"
            out.append(f"- `{e.name}` ({fmt_mb(e.size)}) cited by: {cites}")
        else:
            out.append(f"- `{e.name}` ({fmt_mb(e.size)})")
    out.append("")
    return "\n".join(out)


def apply_plan(plan: Plan, date_compact: str, index_out: str | None) -> tuple[list[Entry], list[str]]:
    removed: list[Entry] = []
    failed: list[str] = []
    for e in plan.remove:
        try:
            if e.is_dir:
                shutil.rmtree(e.path)
            else:
                os.remove(e.path)
            removed.append(e)
        except OSError as exc:
            failed.append(f"{e.name}: {exc}")
    index_path = index_out or os.path.join(plan.root, f"PRUNED-{date_compact}.md")
    if removed:
        text = render_index(plan, removed, date_compact)
        mode = "a" if os.path.exists(index_path) else "w"
        with open(index_path, mode, encoding="utf-8", newline="\n") as fh:
            if mode == "a":
                fh.write("\n---\n\n")
            fh.write(text)
        print(f"index: {index_path}")
    return removed, failed


# --------------------------------------------------------------------------
# main


def run(argv: list[str] | None = None, out=None, err=None) -> int:
    out = out or sys.stdout
    err = err or sys.stderr
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", required=True)
    parser.add_argument("--keep", type=int, required=True)
    parser.add_argument("--protect", action="append", default=[], metavar="NAME")
    parser.add_argument("--protect-cited", action="store_true")
    parser.add_argument("--cited-docs", metavar="DIR")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--index-out", metavar="PATH")
    parser.add_argument("--date", metavar="YYYY-MM-DD",
                        help="UTC date for the index name (default: today)")
    parser.add_argument("--walk-cap", type=int, default=DEFAULT_WALK_CAP)
    args = parser.parse_args(argv)

    try:
        resolved = validate_root(args.root)
        date_compact = parse_date(args.date)
        plan = make_plan(str(resolved), args.keep, args.protect, args.cited_docs,
                         args.protect_cited, args.walk_cap)
    except Refusal as exc:
        print(str(exc), file=err)
        return 2

    for w in plan.warnings:
        print(w, file=err)

    for line in render_report(plan, args.apply):
        print(line, file=out)

    if not args.apply:
        total = sum(e.size for e in plan.remove)
        print(f"dry-run: would remove {len(plan.remove)} entries, "
              f"freed {total / MB:.2f} MB, kept {len(plan.kept)}", file=out)
        return 0

    removed, failed = apply_plan(plan, date_compact, args.index_out)
    for f in failed:
        print(f"error: could not remove {f}", file=err)
    total = sum(e.size for e in removed)
    print(f"removed {len(removed)} entries, freed {total / MB:.2f} MB, "
          f"kept {len(plan.kept)}", file=out)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    return run(argv)


if __name__ == "__main__":
    sys.exit(main())
