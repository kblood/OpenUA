"""Checks for docs/por-conversion-summary.md (the user-facing PoR conversion summary).

Doc-only checks: no retail data, no emulator. The summary records no result, so
the tests check its shape, its links, its status wording and its paths only.
"""
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DOCS = REPO / "docs"
SUMMARY = DOCS / "por-conversion-summary.md"

HEADINGS = [
    "# Pool of Radiance to OpenUA: conversion summary",
    "## 1. What exists today",
    "## 2. What is verified and what is a hypothesis",
    "## 3. What is not done, and why",
    "## 4. The live-run harness",
    "## 5. Next steps",
]

MAX_LINES = 180  # about 2-3 screens

LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
ABS_PATH_RE = re.compile(r"[A-Za-z]:[\\/]|(?<![\w.])/c/|/Users/|/home/")


def _text():
    return SUMMARY.read_text(encoding="utf-8")


def test_summary_exists_and_has_status_line():
    assert SUMMARY.is_file(), "docs/por-conversion-summary.md is missing"
    text = _text()
    assert re.search(r"^\W*Status:", text, re.MULTILINE), "no Status: line"


def test_expected_headings_present_in_order():
    lines = _text().splitlines()
    positions = []
    for heading in HEADINGS:
        matches = [i for i, line in enumerate(lines) if line.strip() == heading]
        assert len(matches) == 1, f"heading must appear once: {heading!r} ({len(matches)})"
        positions.append(matches[0])
    assert positions == sorted(positions), "section headings are out of order"


def test_length_is_a_short_summary():
    lines = _text().splitlines()
    assert len(lines) <= MAX_LINES, f"summary is {len(lines)} lines; limit {MAX_LINES}"


def test_relative_links_resolve_under_docs():
    text = _text()
    checked = 0
    broken = []
    for target in LINK_RE.findall(text):
        if "://" in target or target.startswith("#"):
            continue
        path_part = target.split("#", 1)[0]
        checked += 1
        if not (DOCS / path_part).is_file():
            broken.append(path_part)
    assert checked > 0, "expected relative links in the summary"
    assert not broken, f"links that do not resolve under docs/: {broken}"


def test_status_says_tier_c_not_run_and_playable_false():
    text = _text()
    assert "tier_c: not-run" in text, "missing 'tier_c: not-run'"
    assert "playable: false" in text, "missing 'playable: false'"


def test_no_absolute_paths():
    bad = [m.group(0) for m in ABS_PATH_RE.finditer(_text())]
    assert not bad, f"absolute-looking paths in the summary: {bad}"


def test_names_the_three_commands_as_in_the_docs():
    text = _text()
    for command in (
        "python tools/por_to_frua.py",
        "python tools/por_observed_events.py",
        "python tools/por_handoff_pack.py",
        "python tools/por_event_probe.py",
    ):
        assert command in text, f"command not named: {command}"


def test_verification_labels_are_the_evidence_status_labels():
    allowed = {
        "verified-on-original",
        "reproduced-from-captures",
        "hypothesis",
        "self-check",
        "contradicted",
        "inconclusive",
        "not-run",
    }
    used = set(re.findall(r"`([a-z]+(?:-[a-z]+)+)`", _text()))
    label_like = {u for u in used if u.split("-")[0] in {
        "verified", "reproduced", "hypothesis", "self", "contradicted", "inconclusive", "not",
    }}
    unknown = label_like - allowed
    assert not unknown, f"labels not in the evidence-status set: {sorted(unknown)}"
