"""Tests for docs/por-ecl-opcode-ledger.md (the ECL opcode evidence ledger skeleton).

The ledger is checked against the census JSON that tools/por_ecl_opcode_census.py
writes under data/work/. data/ is git-ignored, so the JSON-backed tests skip when it
is absent; the doc-only tests always run. No retail text is read or asserted here.
"""
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DOC = REPO / "docs" / "por-ecl-opcode-ledger.md"
CENSUS = REPO / "data" / "work" / "por-ecl-opcodes" / "opcode-census.json"


def _doc_lines():
    return DOC.read_text(encoding="utf-8").splitlines()


def _tables():
    """Return a list of (header_cells, rows) for every markdown table in the doc.

    A table is a run of consecutive lines that start with '|'. rows[0] is the
    separator line; data rows follow it.
    """
    tables, cur = [], []
    for line in _doc_lines() + [""]:
        if line.lstrip().startswith("|"):
            cur.append(line)
        elif cur:
            cells = [[c.strip() for c in r.strip()[1:-1].split("|")] for r in cur]
            tables.append((cells[0], cells[2:], cells))
            cur = []
    return tables


def _opcode_table():
    for header, rows, _ in _tables():
        if header and header[0] == "Opcode":
            return header, rows
    raise AssertionError("opcode table not found")


def _census():
    if not CENSUS.exists():
        pytest.skip("census JSON not present (data/ is git-ignored)")
    return json.loads(CENSUS.read_text(encoding="utf-8"))


def _census_counts(d):
    """Return {opcode: (count_conservative, count_spec, blocks_c, blocks_s, fdep)} for 'all' scope."""
    cons = d["framings"]["conservative"]["scopes"]["all"]["opcodes"]
    spec = d["framings"]["spec-menus"]["scopes"]["all"]["opcodes"]
    fdep = {r["opcode"] for r in d["framing_dependent_opcodes"]}
    out = {}
    for op in set(cons) | set(spec):
        out[op] = (
            cons[op]["instructions"] if op in cons else 0,
            spec[op]["instructions"] if op in spec else 0,
            cons[op]["blocks"] if op in cons else 0,
            spec[op]["blocks"] if op in spec else 0,
            op in fdep,
        )
    return out


def test_doc_exists_with_status_line():
    assert DOC.exists(), "docs/por-ecl-opcode-ledger.md is missing"
    status = [l for l in _doc_lines() if l.startswith("**Status:")]
    assert len(status) == 1
    assert "Status: LEDGER" in status[0]
    assert "playable: false" in status[0]
    assert "2026-11-20" in "\n".join(_doc_lines()[:10])


def test_opcode_table_has_one_row_per_census_opcode():
    d = _census()
    expected = set(_census_counts(d))
    _, rows = _opcode_table()
    got = [r[0] for r in rows]
    assert len(got) == len(set(got)), "duplicate opcode rows"
    assert set(got) == expected, "opcode rows differ from census opcodes"
    assert len(rows) == len(expected)


def test_counts_and_blocks_equal_census_json():
    d = _census()
    census = _census_counts(d)
    _, rows = _opcode_table()
    for r in rows:
        op = r[0]
        cc, sc, bc, bs, _ = census[op]
        assert int(r[2]) == cc, "conservative count mismatch at " + op
        assert int(r[3]) == sc, "spec-menus count mismatch at " + op
        assert r[4] == "c:%d / s:%d" % (bc, bs), "blocks mismatch at " + op


def test_framing_dependent_column_equals_census_flag():
    d = _census()
    census = _census_counts(d)
    _, rows = _opcode_table()
    for r in rows:
        fdep = census[r[0]][4]
        assert r[5] == ("yes" if fdep else "no"), "framing-dependent mismatch at " + r[0]


def test_semantics_unverified_except_at_most_one_row():
    marked = []
    for header, rows, _ in _tables():
        if "Semantics" not in header:
            continue
        idx = header.index("Semantics")
        for r in rows:
            if r[idx] != "unverified":
                marked.append((r[0], r[idx], r[header.index("Evidence")]))
    assert len(marked) <= 4, "more than four non-unverified semantics cells: %r" % marked
    # the one permitted observation must cite a run folder and the census-linked evidence
    for code, sem, evidence in marked:
        assert code in ("0x80", "0x11", "0x12", "0x15"), "only the string operand and its observed owners may be marked: " + code
        assert sem.startswith("observed"), code
        assert "data/work/" in evidence
        if code == "0x80":
            assert "ev-full" in evidence
        elif code == "0x15":
            assert "gate-geo1-18" in evidence
        else:
            # 0x11 / 0x12 cite the 22-string M3 gate (gate-reload12) and its string-context run folder
            assert "gate-reload12" in evidence
            assert "data/work/por-ecl-context-reload12/" in evidence
