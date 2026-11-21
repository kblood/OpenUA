"""Tests for tools/por_observed_text_table.py.

Synthetic by default: a tiny GEO DAX (built here, RLE literal runs) in a temp
install folder, and tiny run and gate folders. The real-data tests read the
retail install and data/work/por-text only when both exist, and skip otherwise.
"""
from __future__ import annotations

import json
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import por_observed_text_table as t  # noqa: E402

PRESS = t.PRESS
WHAT = t.WHAT


# --------------------------------------------------------------------------
# Synthetic GEO DAX
# --------------------------------------------------------------------------

def _rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    comps = [_rle_literal(raw) for _bid, raw in blocks]
    toc = bytearray()
    off = 0
    for (bid, raw), comp in zip(blocks, comps):
        toc += struct.pack("<BIHH", bid, off, len(raw), len(comp))
        off += len(comp)
    return struct.pack("<H", len(toc)) + bytes(toc) + b"".join(comps)


def make_geo_raw(plane2: dict[int, int]) -> bytes:
    """1026-byte Gen1 GEO block; only plane 2 is non-zero."""
    p2 = bytearray(256)
    for idx, val in plane2.items():
        p2[idx] = val
    return struct.pack("<H", 1024) + bytes(256) + bytes(256) + bytes(p2) + bytes(256)


def idx(x: int, y: int) -> int:
    return y * 16 + x


def make_install(tmp: Path, block20: dict[int, int], block9: dict[int, int] | None = None) -> Path:
    install = tmp / "install"
    pool = install / "POOLRAD"
    pool.mkdir(parents=True)
    blocks = [(20, make_geo_raw(block20))]
    if block9 is not None:
        blocks.insert(0, (9, make_geo_raw(block9)))
    (pool / "GEO2.DAX").write_bytes(make_dax(blocks))
    return install


# --------------------------------------------------------------------------
# Synthetic run and gate folders
# --------------------------------------------------------------------------

def rec(index, block, x, y, facing=0, status="ok", note=None, reason=None):
    return {"index": index, "block": block, "x": x, "y": y, "facing": facing,
            "note": note if note is not None else "plane2=?", "status": status,
            "reason": reason}


def gcell(run, index, block, x, y, facing, strings, ecl="ECL2.DAX/20", compared=True):
    return {"run": run, "index": index, "block": block, "x": x, "y": y,
            "facing": facing, "status": "ok", "compared": compared,
            "ecl_block": ecl, "exact_strings": list(strings)}


def write_run(data: Path, run: str, records: list, cells: list, gate: str = "gate-a"):
    rdir = data / run
    rdir.mkdir(parents=True, exist_ok=True)
    (rdir / "events.json").write_text(json.dumps({"records": records}), encoding="utf-8")
    gdir = data / gate
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "text-gate.json").write_text(json.dumps({"cells": cells}), encoding="utf-8")


A = "A TEST STRING FOR VALUE SEVENTEEN."
B = "A TEST STRING FOR VALUE ONE TWENTY-EIGHT."
C = "A TEST STRING FOR VALUE ONE THIRTY-ONE."
D = "FIRST STRING IN A DOUBLE CELL."
E = "SECOND STRING IN A DOUBLE CELL."
F = "A STRING FOR VALUE ONE FORTY-SEVEN. NO."

B20 = "GEO2.DAX/20"
# Block-20 layout used by the synthetic tests (GEO plane 2 per cell).
BLOCK20 = {
    idx(0, 0): 17,      # one ok cell, specific string A -> thin
    idx(1, 0): 128, idx(2, 0): 128, idx(3, 0): 128,   # three cells, string B
    idx(4, 0): 131,     # string C plus the WHAT prompt in the same cell
    idx(5, 0): 147,     # two different strings in one cell
    idx(6, 0): 149,     # PRESS only -> generic-only
    idx(7, 0): 140,     # only a failed record -> no-ok-cell
    idx(8, 0): 128,     # note says 129, GEO says 128
    idx(9, 0): 150,     # ok, no string at all -> no-string
}


def build_fixture(tmp: Path, extra_cells=None, extra_records=None):
    install = make_install(tmp, BLOCK20)
    data = tmp / "data"
    records = [
        rec(1, B20, 0, 0, note="plane2=17"),
        rec(2, B20, 1, 0, note="plane2=128"),
        rec(3, B20, 2, 0, note="plane2=128"),
        rec(4, B20, 3, 0, note="plane2=128"),
        rec(5, B20, 4, 0, note="plane2=131"),
        rec(6, B20, 5, 0, note="plane2=147"),
        rec(7, B20, 6, 0, note="plane2=149"),
        rec(8, B20, 7, 0, status="failed", reason="abnormal-stuck", note="plane2=140"),
        rec(9, B20, 8, 0, note="plane2=129"),
        rec(10, B20, 9, 0, note="plane2=150"),
    ]
    cells = [
        gcell("ev-a", 1, B20, 0, 0, 0, [A]),
        gcell("ev-a", 2, B20, 1, 0, 0, [B, PRESS]),
        gcell("ev-a", 3, B20, 2, 0, 0, [B]),
        gcell("ev-a", 4, B20, 3, 0, 0, [B, PRESS]),
        gcell("ev-a", 5, B20, 4, 0, 0, [C, WHAT]),
        gcell("ev-a", 6, B20, 5, 0, 0, [D, E]),
        gcell("ev-a", 7, B20, 6, 0, 0, [PRESS]),
        gcell("ev-a", 9, B20, 8, 0, 0, [B]),
        gcell("ev-a", 10, B20, 9, 0, 0, []),
    ]
    if extra_records:
        records += extra_records
    if extra_cells:
        cells += extra_cells
    write_run(data, "ev-a", records, cells)
    return install, data


def run_build(install, data, runs=None, with_oos=False):
    runs = runs or [("ev-a", "gate-a", "test")]
    return t.build(install, data, runs, with_oos=with_oos)


def values_of(doc, block=B20):
    return {v["value"]: v for v in doc["blocks"][block]["values"]}


# --------------------------------------------------------------------------
# Synthetic tests
# --------------------------------------------------------------------------

def test_block_label_parses_and_rejects_junk():
    assert t.block_parts("GEO2.DAX/20") == (2, 20)
    assert t.block_parts("GEO8.DAX/27") == (8, 27)
    with pytest.raises(t.TableError):
        t.block_parts("ECL2.DAX/20")


def test_plane2_is_read_from_geo_not_from_note(tmp_path):
    install, data = build_fixture(tmp_path)
    doc = run_build(install, data)
    vals = values_of(doc)
    # Cell (8,0) has note 129 but GEO 128: it counts under 128.
    assert vals[128]["ok_cells"] == 4
    assert 129 not in vals or vals[129]["ok_cells"] == 0
    assert doc["blocks"][B20]["note_mismatches"] == 1


def test_specific_thin_and_status(tmp_path):
    install, data = build_fixture(tmp_path)
    vals = values_of(run_build(install, data))
    assert vals[17]["status"] == "specific" and vals[17]["thin"] is True
    assert vals[128]["status"] == "specific" and vals[128]["thin"] is False
    assert vals[128]["specific_cells"] == 4
    assert vals[128]["conflict"] is False
    assert vals[128]["strings"] == [{"text": B, "cells": 4, "generic_prompt": False}]


def test_generic_only_no_ok_and_no_string(tmp_path):
    install, data = build_fixture(tmp_path)
    vals = values_of(run_build(install, data))
    assert vals[149]["status"] == "generic-only"
    assert vals[149]["specific_cells"] == 0
    assert vals[140]["status"] == "no-ok-cell" and vals[140]["ok_cells"] == 0
    assert vals[150]["status"] == "no-string"


def test_what_prompt_is_literal_conflict_but_not_doc_rule_conflict(tmp_path):
    install, data = build_fixture(tmp_path)
    vals = values_of(run_build(install, data))
    assert vals[131]["conflict"] is True            # literal: WHAT is its own string
    assert vals[131]["within_cell_conflict"] is True
    assert vals[131]["doc_rule"]["conflict"] is False
    assert {s["text"]: s["generic_prompt"] for s in vals[131]["strings"]} == {C: False, WHAT: True}


def test_two_strings_in_one_cell_is_a_conflict_under_both_rules(tmp_path):
    install, data = build_fixture(tmp_path)
    vals = values_of(run_build(install, data))
    assert vals[147]["conflict"] is True
    assert vals[147]["doc_rule"]["conflict"] is True
    assert vals[147]["within_cell_conflict"] is True


def test_press_is_excluded_from_specific_strings(tmp_path):
    install, data = build_fixture(tmp_path)
    vals = values_of(run_build(install, data))
    for v in vals.values():
        assert all(s["text"] != PRESS for s in v["strings"])
    assert vals[128]["generic_prompt_cells"] == 2


def test_gate_disagreement_is_refused_not_joined(tmp_path):
    install = make_install(tmp_path, BLOCK20)
    data = tmp_path / "data"
    write_run(data, "ev-a",
              [rec(1, B20, 0, 0, note="plane2=17")],
              [gcell("ev-a", 1, B20, 5, 5, 0, [A])])    # gate cell at another place
    doc = run_build(install, data)
    assert doc["refusals"], "a gate cell that disagrees with its record must be refused"
    assert values_of(doc)[17]["ok_cells"] == 0
    assert values_of(doc)[17]["status"] == "no-ok-cell"


def test_other_block_gate_cell_is_not_in_the_table(tmp_path):
    install = make_install(tmp_path, BLOCK20)
    data = tmp_path / "data"
    write_run(data, "ev-a",
              [rec(1, B20, 0, 0, note="plane2=17")],
              [gcell("ev-a", 1, B20, 0, 0, 0, [A], ecl="ECL2.DAX/15")])
    doc = run_build(install, data)
    assert values_of(doc)[17]["ok_cells"] == 0          # same-block rule
    assert doc["refusals"] == []


def test_outputs_are_json_and_markdown_without_absolute_paths(tmp_path, monkeypatch):
    install, data = build_fixture(tmp_path)
    monkeypatch.setattr(t, "DEFAULT_RUNS", [("ev-a", "gate-a", "test")])
    out = tmp_path / "out"
    rc = t.main(["--install", str(install), "--data", str(data), "--out", str(out)])
    assert rc == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["observed-text-table.json", "observed-text-table.md"]
    doc = json.loads((out / "observed-text-table.json").read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["label"] == "hypothesis"
    text = (out / "observed-text-table.json").read_text(encoding="utf-8") + \
        (out / "observed-text-table.md").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert str(install) not in text
    assert "playable: false" in (out / "observed-text-table.md").read_text(encoding="utf-8")


def test_missing_run_folder_is_an_error(tmp_path):
    install = make_install(tmp_path, BLOCK20)
    with pytest.raises(t.TableError):
        t.build(install, tmp_path / "nowhere", [("ev-a", "gate-a", "test")])


def test_checks_list_reports_mismatch_with_doc(tmp_path):
    install, data = build_fixture(tmp_path)
    doc = run_build(install, data)
    checks = {c["check"]: c for c in doc["checks"]}
    # Synthetic data cannot match the doc's 19-value list: the check must say so.
    assert checks["specific values, literal rule"]["match"] is False
    assert checks["note plane2 disagreements with GEO"]["computed"] == 1


# --------------------------------------------------------------------------
# Real-data tests (skip when the install or the run folders are absent)
# --------------------------------------------------------------------------

REAL_INSTALL = Path(os.environ.get("POR_INSTALL", "G:/Games/Pool of Radiance"))
REAL_DATA = ROOT / "data" / "work" / "por-text"
REAL_RUNS = ["ev-reload1", "ev-reload2", "ev-geo2-9", "ev-oos-ceiling"]


def _real_ready() -> bool:
    if not REAL_INSTALL.is_dir():
        return False
    return all((REAL_DATA / r / "events.json").is_file() for r in REAL_RUNS) and \
        (REAL_DATA / "gate-reload12" / "text-gate.json").is_file() and \
        (REAL_DATA / "gate-geo2-9-9-9" / "text-gate.json").is_file() and \
        (REAL_DATA / "gate-oos-ecl2" / "text-gate.json").is_file()


real = pytest.mark.skipif(not _real_ready(),
                          reason="retail install or data/work/por-text runs absent")


@pytest.fixture(scope="module")
def real_doc():
    if not _real_ready():
        pytest.skip("retail install or data/work/por-text runs absent")
    runs = [("ev-reload1", "gate-reload12", "reload"),
            ("ev-reload2", "gate-reload12", "reload")]
    return t.build(REAL_INSTALL, REAL_DATA, runs)


@pytest.fixture(scope="module")
def real_doc_oos():
    if not _real_ready():
        pytest.skip("retail install or data/work/por-text runs absent")
    runs = [("ev-reload1", "gate-reload12", "reload"),
            ("ev-reload2", "gate-reload12", "reload")]
    return t.build(REAL_INSTALL, REAL_DATA, runs, with_oos=True)


@real
def test_real_nineteen_specific_values(real_doc):
    vals = {v["value"]: v for v in real_doc["blocks"][B20]["values"]}
    spec = sorted(v for v, r in vals.items() if r["status"] == "specific")
    assert spec == t.DOC_EXPECTED["specific_values"]
    assert sum(vals[v]["ok_cells"] for v in spec) == 86          # reload runs only
    assert vals[149]["status"] == "generic-only" and vals[149]["ok_cells"] == 13
    assert vals[140]["status"] == "no-ok-cell" and vals[143]["status"] == "no-ok-cell"


@real
def test_real_census_and_walk_counts_match_doc(real_doc):
    vals = {v["value"]: v for v in real_doc["blocks"][B20]["values"]}
    for v, n in t.DOC_EXPECTED["census"].items():
        assert vals[v]["geo_cells"] == n, v
    for v, n in t.DOC_EXPECTED["walked"].items():
        assert vals[v]["ok_cells"] == n, v
    assert real_doc["blocks"][B20]["nonzero_cells"] == 158
    assert real_doc["blocks"][B20]["zero_cells"] == 98


@real
def test_real_note_matches_geo_everywhere(real_doc):
    assert real_doc["blocks"][B20]["note_mismatches"] == 0


@real
def test_real_discrepancies_are_the_documented_ones(real_doc):
    # Pinned on purpose: these are the discrepancies the doc does not show.
    checks = {c["check"]: c for c in real_doc["checks"]}
    bad = sorted(c["check"] for c in real_doc["checks"] if not c["match"])
    # Without the out-of-sample run the other-block checks cannot match either.
    assert bad == sorted([
        "conflict values, literal rule",
        "thin values, literal rule",
        "thin values, doc rule",
        "walked specific cells incl. other blocks (doc: 113)",
        "walked ok cells in other blocks per value (oos run)",
    ])
    assert checks["conflict values, literal rule"]["computed"] == [131, 136, 147]
    assert checks["conflict values, doc rule"]["match"] is True
    assert checks["thin values, literal rule"]["computed"] == [17, 133, 136, 137, 138, 139, 141, 142, 147, 148]


@real
def test_real_out_of_sample_reproduces_113(real_doc_oos):
    cross = [c for blk in real_doc_oos["blocks"].values() for c in blk["cross_block_ok"]]
    assert len(cross) == 27
    checks = {c["check"]: c for c in real_doc_oos["checks"]}
    assert checks["walked specific cells incl. other blocks (doc: 113)"]["match"] is True
    assert checks["walked ok cells in other blocks per value (oos run)"]["match"] is True
    assert checks["other-block strings equal the GEO2/20 string for that value"]["match"] is True


@real
def test_real_block9_same_block_gate_matches_no_exact_string():
    # The GEO2/9 run under its same-block gate (ECL2/9): 11 ok cells, no exact string.
    if not _real_ready():
        pytest.skip("retail install or data/work/por-text runs absent")
    doc = t.build(REAL_INSTALL, REAL_DATA,
                  [("ev-geo2-9", "gate-geo2-9-9-9", "same-block GEO2/9")])
    b9 = doc["blocks"]["GEO2.DAX/9"]
    assert b9["walked_same_block_ok"] == 11
    assert all(v["strings"] == [] for v in b9["values"])
