"""Tests for round Q T-Q10: the G-ECL E1 verdict (tools/gfx_q10_ecl_e1.py).

The tool reads the E1 output of tools/ecl_por_e1.py and the observed text-gate JSON files under
data/work/por-text/. Synthetic tests write their own small inputs under tmp_path and need nothing;
the real-data tests skip when the E1 output or the gate folder is absent.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import gfx_q10_ecl_e1 as Q  # noqa: E402

REAL_E1 = Q.DEFAULT_E1
REAL_GATES = Q.DEFAULT_GATES
HAVE_REAL = REAL_E1.exists() and any(REAL_GATES.glob("gate-*/text-gate.json"))


def row(block, off, text, *, exact=True, reached=True, owner="PRINTCLEAR", gate_files=("gate-a",),
        dyn=()):
    return {"block": block, "operand_offset": off, "text": text, "decoded": text, "exact": exact,
            "reached": reached, "owner_name": owner, "dynamic_owners": list(dyn),
            "gate_files": list(gate_files), "gate_framings": ["spec-menus-only"]}


def e1_doc(rows):
    return {"framing_check": {Q.FRAMING: {"rates": {}, "rows": rows}}}


def gate_doc(strings, cells_ecl=None):
    return {"strings": strings, "cells": [], "ecl_block_mapping": []}


def gstring(text, cells, block, off, match="full"):
    src = {"archive": "ECL2.DAX", "block_id": block, "operand_offset": off}
    if match is not None:
        src["match"] = match
    return {"text": text, "cells": list(cells), "sources": [src]}


def write_inputs(tmp_path, rows, gates, fit_text=None):
    e1 = tmp_path / "e1.json"
    e1.write_text(json.dumps(e1_doc(rows)), encoding="utf-8")
    gdir = tmp_path / "por-text"
    for name, doc in gates.items():
        (gdir / name).mkdir(parents=True, exist_ok=True)
        (gdir / name / "text-gate.json").write_text(json.dumps(doc), encoding="utf-8")
    fit = tmp_path / "fit.md"
    if fit_text is not None:
        fit.write_text(fit_text, encoding="utf-8")
    return e1, gdir, fit


# ---- synthetic: event unit and per-block counts ------------------------------------

def test_events_are_distinct_sites_not_strings_or_cells(tmp_path):
    rows = [row("ECL2.DAX#20", 100, "A"), row("ECL2.DAX#20", 200, "B"), row("ECL1.DAX#18", 50, "C")]
    gates = {"gate-a": gate_doc([gstring("A", ["ev-r#1", "ev-r#2"], 20, 100),
                                 gstring("B", ["ev-r#2"], 20, 200)]),
             "gate-b": gate_doc([gstring("A", ["ev-r#3"], 20, 100)])}
    e1, gdir, _ = write_inputs(tmp_path, rows, gates)
    doc = Q.run(e1, gdir, tmp_path / "missing-fit.md")
    assert doc["verdict"]["events_matched"] == 3
    assert doc["per_block"]["ECL2.DAX#20"]["events"] == 2
    assert doc["per_block"]["ECL1.DAX#18"]["events"] == 1
    a = next(e for e in doc["events"] if e["operand_offset"] == 100)
    assert a["trigger_cells"] == 3 and a["runs"] == ["ev-r"]


def test_same_site_in_two_rows_counts_once(tmp_path):
    rows = [row("ECL2.DAX#20", 100, "A", gate_files=("gate-a",)),
            row("ECL2.DAX#20", 100, "A", gate_files=("gate-b",))]
    e1, gdir, _ = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])})
    doc = Q.run(e1, gdir, tmp_path / "x.md")
    assert doc["verdict"]["events_matched"] == 1
    assert doc["events"][0]["gate_dirs"] == ["gate-a", "gate-b"]


def test_non_exact_and_unreached_rows_are_not_events(tmp_path):
    rows = [row("ECL2.DAX#20", 1, "A", exact=False), row("ECL2.DAX#20", 2, "B", reached=False),
            row("ECL2.DAX#20", 3, "C")]
    e1, gdir, _ = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])})
    doc = Q.run(e1, gdir, tmp_path / "x.md")
    assert [e["operand_offset"] for e in doc["events"]] == [3]


def test_match_kinds_follow_e1_loader(tmp_path):
    rows = [row("ECL2.DAX#20", 100, "A")]
    gates = {"gate-a": gate_doc([gstring("A", ["ev-r#1"], 20, 100, match=None),
                                 gstring("A", ["ev-r#9"], 20, 100, match="fragment")])}
    e1, gdir, _ = write_inputs(tmp_path, rows, gates)
    doc = Q.run(e1, gdir, tmp_path / "x.md")
    cells = doc["events"][0]["trigger_cells"]
    assert cells == 1  # the match-less source counts; the fragment does not


# ---- synthetic: verdict ------------------------------------------------------------

def test_verdict_met_at_five_events_with_held_out_fit(tmp_path):
    rows = [row("ECL2.DAX#20", i, "T%d" % i) for i in range(3)]
    rows += [row("ECL1.DAX#18", 10 + i, "U%d" % i) for i in range(2)]
    e1, gdir, fit = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])},
                                 fit_text="The fit used halts and the vbase only.")
    doc = Q.run(e1, gdir, fit)
    v = doc["verdict"]
    assert v["events_matched"] == 5 and v["verdict"] == "MET"
    assert v["held_out_from_framing_fit"] is True and v["branches_checked"] is False
    assert v["stricter_reading"] == {"unit": "one event = one ECL block", "events_matched": 2,
                                     "verdict": "NOT MET"}


def test_verdict_not_met_at_four_events(tmp_path):
    rows = [row("ECL2.DAX#20", i, "T%d" % i) for i in range(4)]
    e1, gdir, fit = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])},
                                 fit_text="halts only")
    assert Q.run(e1, gdir, fit)["verdict"]["verdict"] == "NOT MET"


def test_verdict_not_met_when_fit_cites_observed_text(tmp_path):
    rows = [row("ECL2.DAX#20", i, "T%d" % i) for i in range(6)]
    e1, gdir, fit = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])},
                                 fit_text="The table was chosen against observed on-screen text.")
    doc = Q.run(e1, gdir, fit)
    assert doc["fit_doc_cites_observed"] is True
    assert doc["verdict"]["held_out_from_framing_fit"] is False
    assert doc["verdict"]["verdict"] == "NOT MET"


def test_fit_doc_missing_is_unknown_not_held_out(tmp_path):
    assert Q.fit_doc_cites_observed(tmp_path / "nope.md") is None
    rows = [row("ECL2.DAX#20", i, "T%d" % i) for i in range(6)]
    e1, gdir, fit = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])})
    doc = Q.run(e1, gdir, fit)
    assert doc["verdict"]["held_out_from_framing_fit"] is False
    assert doc["verdict"]["verdict"] == "NOT MET"


def test_word_match_is_whole_word(tmp_path):
    fit = tmp_path / "f.md"
    fit.write_text("the held fixed value and a gated branch", encoding="utf-8")
    assert Q.fit_doc_cites_observed(fit) is False


# ---- synthetic: errors and outputs --------------------------------------------------

def test_missing_e1_output_is_an_error(tmp_path):
    with pytest.raises(Q.E1VerdictError):
        Q.load_e1_rows(tmp_path / "absent.json")


def test_e1_output_without_fitted_rows_is_an_error(tmp_path):
    p = tmp_path / "e1.json"
    p.write_text(json.dumps({"framing_check": {}}), encoding="utf-8")
    with pytest.raises(Q.E1VerdictError):
        Q.load_e1_rows(p)


def test_main_writes_json_and_markdown(tmp_path, capsys):
    rows = [row("ECL2.DAX#20", i, "T%d" % i) for i in range(5)]
    e1, gdir, fit = write_inputs(tmp_path, rows, {"gate-a": gate_doc([])}, fit_text="halts only")
    out = tmp_path / "out"
    rc = Q.main(["--e1", str(e1), "--gates", str(gdir), "--fit-doc", str(fit), "--out", str(out)])
    assert rc == 0
    doc = json.loads((out / "gfx-q10-ecl-e1.json").read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["verdict"]["verdict"] == "MET"
    md = (out / "gfx-q10-ecl-e1.md").read_text(encoding="utf-8")
    assert "Verdict: **MET**" in md and "| ECL2.DAX#20 | 5 |" in md
    assert "events matched 5 in 1 blocks -> MET" in capsys.readouterr().out


def test_main_missing_e1_returns_2(tmp_path, capsys):
    rc = Q.main(["--e1", str(tmp_path / "no.json"), "--gates", str(tmp_path), "--out", str(tmp_path / "o")])
    assert rc == 2
    assert "E1 output not found" in capsys.readouterr().err


# ---- real data ----------------------------------------------------------------------

@pytest.mark.skipif(not HAVE_REAL, reason="data/work E1 output or por-text gates absent")
def test_real_e1_counts_per_block_and_verdict():
    doc = Q.run(REAL_E1, REAL_GATES, Q.DEFAULT_FIT_DOC)
    blocks = {k: v["events"] for k, v in doc["per_block"].items()}
    assert doc["inputs"]["e1_rows"] == 30
    assert blocks == {"ECL1.DAX#18": 6, "ECL2.DAX#15": 1, "ECL2.DAX#20": 23}
    assert doc["verdict"]["events_matched"] == 30
    assert doc["verdict"]["verdict"] == "MET"
    assert doc["verdict"]["stricter_reading"]["verdict"] == "NOT MET"
    assert doc["verdict"]["held_out_from_framing_fit"] is True
    assert all(e["runs"] for e in doc["events"])


@pytest.mark.skipif(not HAVE_REAL, reason="data/work E1 output or por-text gates absent")
def test_real_geo2_9_override_to_block15_is_weakly_supported():
    doc = Q.run(REAL_E1, REAL_GATES, Q.DEFAULT_FIT_DOC)
    m = {x["gate"]: x for x in doc["mapping_check"]}
    assert m["gate-geo2-9-9-15"]["cells_with_full_match"] < m["gate-geo2-9-9-20"]["cells_with_full_match"]
