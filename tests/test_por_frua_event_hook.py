"""Checks for docs/por-frua-event-hook.md (T4.9, read-only study).

Doc-only: no engine, no emulator, no retail data. The checks are that the note
exists, has its required headings, says playable: false, and that its relative
markdown links resolve. The engine claims in the note are not tested here.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
DOC = DOCS / "por-frua-event-hook.md"
INDEX = DOCS / "por-notes-index.md"

REQUIRED_HEADINGS = ["Established", "Assumed by T4.7b", "Verdict", "Tier C check"]

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")


def _text():
    return DOC.read_text(encoding="utf-8")


def test_doc_exists_and_says_not_playable():
    assert DOC.is_file(), "docs/por-frua-event-hook.md is missing"
    assert "playable: false" in _text()


def test_required_headings_present():
    headings = [line.lstrip("#").strip() for line in _text().splitlines()
                if line.startswith("#")]
    missing = [h for h in REQUIRED_HEADINGS
               if not any(h in heading for heading in headings)]
    assert not missing, f"missing headings: {missing}"


def test_relative_links_resolve():
    broken = []
    checked = 0
    for target in LINK_RE.findall(_text()):
        if "://" in target or target.startswith("#"):
            continue
        path_part = target.split("#", 1)[0]
        if not path_part:
            continue
        checked += 1
        if not (DOCS / path_part).resolve().exists():
            broken.append(path_part)
    assert checked > 0, "expected relative links in the note"
    assert not broken, f"links that do not resolve from docs/: {broken}"


def test_index_row_points_at_note():
    text = INDEX.read_text(encoding="utf-8")
    assert "[por-frua-event-hook.md](por-frua-event-hook.md)" in text
