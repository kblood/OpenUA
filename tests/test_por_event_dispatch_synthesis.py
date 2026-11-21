"""Checks for docs/por-event-dispatch-synthesis.md (T2.19).

Doc-only checks: no retail data, no emulator. Each claim row (ID C<n>) must carry one
evidence class from the fixed set and one relation word. Relative links must resolve.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
DOC = DOCS / "por-event-dispatch-synthesis.md"
INDEX = DOCS / "por-notes-index.md"

EVIDENCE_CLASSES = {"static", "capture", "live", "goldbox-text"}
RELATIONS = ("supports", "conflicts", "neutral")

CLAIM_ID_RE = re.compile(r"^C\d+$")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _doc_text():
    return DOC.read_text(encoding="utf-8")


def _claim_rows():
    rows = []
    for line in _doc_text().splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if cells and CLAIM_ID_RE.match(cells[0]):
            rows.append(cells)
    return rows


def test_doc_exists_and_is_not_playable():
    assert DOC.is_file(), "docs/por-event-dispatch-synthesis.md is missing"
    assert "playable: false" in _doc_text(), "doc must state playable: false"


def test_claim_rows_are_present():
    rows = _claim_rows()
    assert len(rows) >= 20, f"expected at least 20 claim rows, found {len(rows)}"


def test_claim_ids_are_unique():
    ids = [cells[0] for cells in _claim_rows()]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    assert not dupes, f"duplicate claim ids: {dupes}"


def test_each_claim_row_has_five_cells():
    bad = [cells[0] for cells in _claim_rows() if len(cells) != 5]
    assert not bad, f"claim rows without ID, Claim, Source, Evidence, Relation: {bad}"


def test_each_claim_row_has_an_allowed_evidence_class():
    bad = []
    for cells in _claim_rows():
        evidence = cells[3]
        if evidence not in EVIDENCE_CLASSES:
            bad.append((cells[0], evidence))
    assert not bad, f"evidence not in {sorted(EVIDENCE_CLASSES)}: {bad}"


def test_each_claim_row_starts_with_an_allowed_relation():
    bad = []
    for cells in _claim_rows():
        relation = cells[4]
        if not re.match(r"(" + "|".join(RELATIONS) + r")\b", relation):
            bad.append((cells[0], relation))
    assert not bad, f"relation must start with one of {RELATIONS}: {bad}"


def test_relative_links_resolve():
    text = _doc_text()
    checked = 0
    broken = []
    for target in LINK_RE.findall(text):
        if "://" in target or target.startswith("#") or target.startswith("mailto:"):
            continue
        path_part = target.split("#", 1)[0]
        if not path_part:
            continue
        checked += 1
        if not (DOCS / path_part).exists():
            broken.append(path_part)
    assert checked > 0, "expected relative links in the doc"
    assert not broken, f"links that do not resolve from docs/: {broken}"


def test_index_lists_the_doc_once_with_an_allowed_state():
    text = INDEX.read_text(encoding="utf-8")
    rows = [
        line for line in text.splitlines()
        if line.startswith("| [por-event-dispatch-synthesis.md](")
    ]
    assert len(rows) == 1, f"expected exactly one index row, found {len(rows)}"
    cells = [c.strip() for c in re.split(r"(?<!\\)\|", rows[0].strip().strip("|"))]
    assert cells[-1] in {"current", "superseded", "historical"}, f"state cell: {cells[-1]!r}"
