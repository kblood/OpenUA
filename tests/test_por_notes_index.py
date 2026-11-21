"""Checks for docs/por-notes-index.md (the index of the docs/por-*.md notes).

Doc-only checks: no retail data, no emulator. The "not indexed" check is a
warning, not a failure, because other agents add por-*.md notes in parallel.
"""
import re
import warnings
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
INDEX = DOCS / "por-notes-index.md"

ALLOWED_STATES = {"current", "superseded", "historical"}

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _index_text():
    return INDEX.read_text(encoding="utf-8")


def _table_rows(text):
    """Return the cell lists of the note rows: '| [por-x.md](por-x.md) | ... |'."""
    rows = []
    for line in text.splitlines():
        if not line.startswith("| ["):
            continue
        # split on unescaped pipes only (a status cell may hold an escaped pipe)
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        rows.append(cells)
    return rows


def _por_files_on_disk():
    return sorted(p.name for p in DOCS.glob("por-*.md"))


def test_index_exists_and_has_status_line():
    assert INDEX.is_file(), "docs/por-notes-index.md is missing"
    text = _index_text()
    assert re.search(r"^\W*Status:", text, re.MULTILINE), "no Status: line in the index"


def test_relative_md_links_resolve_under_docs():
    text = _index_text()
    broken = []
    checked = 0
    for target in LINK_RE.findall(text):
        if "://" in target or target.startswith("#"):
            continue
        path_part = target.split("#", 1)[0]
        if not path_part.endswith(".md"):
            continue
        checked += 1
        if not (DOCS / path_part).is_file():
            broken.append(path_part)
    assert checked > 0, "expected relative .md links in the index"
    assert not broken, f"links that do not resolve under docs/: {broken}"


def test_no_por_note_listed_twice():
    names = [re.search(r"\[([^\]]+)\]", cells[0]).group(1) for cells in _table_rows(_index_text())]
    seen = {}
    for name in names:
        seen[name] = seen.get(name, 0) + 1
    dupes = sorted(n for n, c in seen.items() if c > 1)
    assert not dupes, f"listed more than once: {dupes}"


def test_state_cells_use_allowed_values():
    bad = []
    rows = _table_rows(_index_text())
    assert rows, "no note rows found in the index"
    for cells in rows:
        state = cells[-1]
        if state not in ALLOWED_STATES:
            bad.append((cells[0], state))
    assert not bad, f"State cells outside {sorted(ALLOWED_STATES)}: {bad}"


def test_unindexed_por_notes_are_reported_as_warning():
    text = _index_text()
    listed = {re.search(r"\[([^\]]+)\]", cells[0]).group(1) for cells in _table_rows(text)}
    missing = [n for n in _por_files_on_disk() if n not in listed]
    if missing:
        warnings.warn(
            "docs/por-*.md notes not yet in docs/por-notes-index.md: " + ", ".join(missing),
            UserWarning,
        )
    # Not a failure: other agents add notes in parallel.
