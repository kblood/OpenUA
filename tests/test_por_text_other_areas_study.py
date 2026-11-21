"""Checks on docs/por-text-other-areas-study.md (read-only study; no tool is run).

The tests only read the study doc and the repo tree. They check its shape (Status line, an 8-area
table), that every tools/ and docs/ path it names exists, and that it makes no playable claim.
"""
import os
import re

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DOC = os.path.join(ROOT, "docs", "por-text-other-areas-study.md")
PATH_RE = re.compile(r"\b((?:tools|docs|tests)/[A-Za-z0-9_./-]+\.(?:py|md))\b")


@pytest.fixture(scope="module")
def doc():
    with open(DOC, encoding="utf-8") as fh:
        return fh.read()


def test_doc_exists_with_status_line(doc):
    assert os.path.isfile(DOC)
    status = [line for line in doc.splitlines() if line.startswith("Status:")]
    assert status, "the doc needs a line starting with 'Status:'"
    assert "STUDY" in status[0]
    assert "playable: false" in status[0]


def test_every_named_tool_and_doc_path_exists(doc):
    named = set(PATH_RE.findall(doc))
    assert named, "the doc should name the tools and docs it relies on"
    missing = sorted(p for p in named if not os.path.isfile(os.path.join(ROOT, p)))
    assert not missing, f"paths named in the doc do not exist: {missing}"


def test_area_table_has_a_row_for_each_of_the_eight_areas(doc):
    rows = set()
    for line in doc.splitlines():
        match = re.match(r"^\|\s*([1-8])\s*\|", line)
        if match:
            rows.add(int(match.group(1)))
    assert rows == set(range(1, 9)), f"area rows found: {sorted(rows)}"


def test_no_overclaiming_phrases(doc):
    lowered = doc.lower()
    assert "verified in all areas" not in lowered
    assert "playable: true" not in lowered


def test_doc_names_the_proven_block_and_the_discriminating_check(doc):
    assert "ECL2/20" in doc or "ECL2 block 20" in doc
    assert "GEO2/9" in doc
    assert "--dos-files-log" in doc


def test_doc_records_the_save_embedded_block_finding(doc):
    # The static finding that the save carries the ECL block body at 5119..12797.
    assert "5119" in doc and "12797" in doc
    assert "12801" in doc


def test_doc_has_ranked_target_table_with_six_rows(doc):
    # Ranked rows name their GEO block in the target column, e.g. "| 1 | 1 / ECL1 18 (GEO1/18) |".
    ranked = [line for line in doc.splitlines()
              if re.match(r"^\|\s*[1-6]\s*\|.*\(GEO\d+/\d+\)", line)]
    assert len(ranked) == 6, f"expected 6 ranked targets, found {len(ranked)}"
