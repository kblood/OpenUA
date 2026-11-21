"""Checks for docs/por-evidence-status.md (doc-only: reads repo files, no retail data)."""
import re
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
DOC = DOCS / "por-evidence-status.md"
INDEX = DOCS / "por-notes-index.md"

ALLOWED_STATUS = {
    "verified-on-original", "reproduced-from-captures", "hypothesis",
    "contradicted", "inconclusive", "self-check", "not-run",
}

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _text():
    return DOC.read_text(encoding="utf-8")


def _claim_rows(text):
    """Cell lists of the numbered claim rows: '| 1 | claim | status | ... |'."""
    rows = []
    for line in text.splitlines():
        if not re.match(r"^\| \d+ \|", line):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        rows.append(cells)
    return rows


def test_doc_exists_with_status_line():
    assert DOC.is_file(), "docs/por-evidence-status.md is missing"
    text = _text()
    assert re.search(r"^\*\*Status: EVIDENCE STATUS\b.*playable: false", text, re.M), \
        "doc needs a 'Status: EVIDENCE STATUS ... playable: false' line"


def test_relative_links_resolve():
    checked = 0
    broken = []
    for target in LINK_RE.findall(_text()):
        if "://" in target or target.startswith("#"):
            continue
        path_part = target.split("#", 1)[0]
        checked += 1
        if not (DOCS / path_part).resolve().is_file():
            broken.append(target)
    assert checked > 0, "expected relative links in the evidence table"
    assert not broken, f"links that do not resolve from docs/: {broken}"


def test_every_claim_row_has_an_allowed_status():
    rows = _claim_rows(_text())
    assert len(rows) >= 20, f"expected at least 20 claim rows, found {len(rows)}"
    bad = [(cells[0], cells[2]) for cells in rows if len(cells) < 6 or cells[2] not in ALLOWED_STATUS]
    assert not bad, f"rows whose status is not one of {sorted(ALLOWED_STATUS)}: {bad}"


def test_row_numbers_are_contiguous():
    numbers = [int(cells[0]) for cells in _claim_rows(_text())]
    assert numbers == list(range(1, len(numbers) + 1)), "claim row numbers must run 1..N"


def test_required_claims_are_covered():
    text = _text()
    for needle in (
        "M2", "Tier B", "ECL2/20", "ECL1/18", "embedded", "spec-menus",
        "117 of 126", "0x80", "0x11", "0x12", "0x15", "129, 137, 141",
        "MON*CHA", "ITEM", "area 2 block 20", "Tier C", "option A",
    ):
        assert needle in text, f"evidence table lacks '{needle}'"


def test_paths_are_marked_git_ignored():
    assert "git-ignored" in _text(), "doc must say that data/work paths are git-ignored"


def test_doc_is_listed_in_notes_index():
    assert "(por-evidence-status.md)" in INDEX.read_text(encoding="utf-8"), \
        "docs/por-notes-index.md must link docs/por-evidence-status.md"


def test_labels_section_lists_every_allowed_status():
    text = _text()
    missing = [s for s in sorted(ALLOWED_STATUS) if f"- `{s}`:" not in text]
    assert not missing, f"labels section lacks bullets for {missing}"


def test_counts_line_matches_rows():
    text = _text()
    rows = _claim_rows(text)
    m = re.search(r"^\*\*Counts\*\* \((\d+) rows\): (.+?)\.$", text, re.M)
    assert m, "doc needs a '**Counts** (N rows): ...' line"
    assert int(m.group(1)) == len(rows), "counts line row total differs from the table"
    stated = {k: int(v) for k, v in re.findall(r"([a-z-]+) (\d+)", m.group(2))}
    actual = dict(Counter(cells[2] for cells in rows))
    assert stated == actual, f"counts line {stated} differs from rows {actual}"
