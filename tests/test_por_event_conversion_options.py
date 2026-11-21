"""Checks for docs/por-event-conversion-options.md (T2.24 planning doc).

Doc-only checks: no retail data, no emulator.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
DOC = DOCS / "por-event-conversion-options.md"

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
REQUIRED_HEADINGS = ["Established", "Not established", "Options", "Recommendation"]


def _text():
    return DOC.read_text(encoding="utf-8")


def test_doc_exists_and_is_not_playable():
    assert DOC.is_file(), "docs/por-event-conversion-options.md is missing"
    assert "playable: false" in _text()


def test_required_headings_present():
    headings = [line for line in _text().splitlines() if line.startswith("## ")]
    for word in REQUIRED_HEADINGS:
        assert any(word in h for h in headings), f"no '## ' heading containing {word!r}"


def test_relative_links_resolve():
    checked = 0
    broken = []
    for target in LINK_RE.findall(_text()):
        if "://" in target or target.startswith("#"):
            continue
        path_part = target.split("#", 1)[0]
        if not path_part:
            continue
        checked += 1
        if not (DOCS / path_part).resolve().exists():
            broken.append(path_part)
    assert checked > 0, "expected relative links in the doc"
    assert not broken, f"links that do not resolve from docs/: {broken}"
