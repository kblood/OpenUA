"""Tests for tools/por_observed_text_table_a1.py (GEO1/18 table, entry-event rule).

Synthetic by default: a tiny GEO1 DAX built here in a temp install folder, and
tiny run, RAM-dump and gate folders in a temp data folder. The real-data test
reads the retail install and data/work/por-text only when both exist, and skips
otherwise. Nothing is written under the repository.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import por_observed_text_table_a1 as t  # noqa: E402

PRESS = t.PRESS
ENTRY = sorted(t.ENTRY_TEXT)
GEO = t.GEO_LABEL
ECL = t.ECL_LABEL


# --------------------------------------------------------------------------
# Synthetic GEO DAX (same layout as the GEO2/20 test fixture)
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
    for i, val in plane2.items():
        p2[i] = val
    return struct.pack("<H", 1024) + bytes(256) + bytes(256) + bytes(p2) + bytes(256)


def idx(x: int, y: int) -> int:
    return y * 16 + x


def make_install(tmp: Path, plane2: dict[int, int]) -> Path:
    install = tmp / "install"
    pool = install / "POOLRAD"
    pool.mkdir(parents=True)
    (pool / "GEO1.DAX").write_bytes(make_dax([(18, make_geo_raw(plane2))]))
    return install


# --------------------------------------------------------------------------
# Synthetic run, RAM dumps and gate
# --------------------------------------------------------------------------

A = "A TEST STRING FOR VALUE THREE."
B = "A TEST STRING FOR VALUE FIVE."
F = "FAILED STRING FOR VALUE ONE THIRTY."
X = "FIRST TEXT FOR VALUE NINE."
Y = "SECOND TEXT FOR VALUE NINE."

# GEO1/18 plane 2 for the synthetic install (cell -> value).
SYN_PLANE2 = {
    idx(0, 0): 1, idx(1, 0): 3, idx(2, 0): 128, idx(3, 0): 5,
    idx(4, 0): 130, idx(5, 0): 11, idx(6, 0): 9, idx(7, 0): 7,
    idx(8, 0): 3, idx(9, 0): 10, idx(10, 0): 12, idx(11, 0): 13,
}


def step(index, x, y, after=None, texts=(), status="ok", reason=None, note=None,
         ecl=ECL, compared=True, block=GEO, facing=0, gate_xy=None):
    """One event record plus its gate cell (after=None: no RAM dump, e.g. not-run)."""
    return {"index": index, "x": x, "y": y, "facing": facing, "block": block,
            "after": after, "texts": list(texts), "status": status, "reason": reason,
            "note": note, "ecl": ecl, "compared": compared, "gate_xy": gate_xy}


def write_run(data: Path, run: str, steps: list[dict], gate: str | None = None):
    rdir = data / run
    (rdir / "ram").mkdir(parents=True, exist_ok=True)
    records, cells = [], []
    for s in steps:
        rec = {"index": s["index"], "block": s["block"], "x": s["x"], "y": s["y"],
               "facing": s["facing"], "note": s["note"] or "plane2=?",
               "status": s["status"], "reason": s["reason"]}
        if s["after"] is not None:
            buf = bytearray(t.BYTE_ADDR + 16)
            buf[t.BYTE_ADDR] = s["after"]
            name = "ram/cell%03d-after.bin" % s["index"]
            (rdir / name).write_bytes(bytes(buf))
            rec["after"] = {"ram": {"file": name, "bytes": len(buf),
                                    "sha256": hashlib.sha256(bytes(buf)).hexdigest()}}
        records.append(rec)
        if s["status"] in ("ok", "failed"):
            gx = s["gate_xy"] or (s["x"], s["y"])
            cells.append({"run": run, "index": s["index"], "block": s["block"],
                          "x": gx[0], "y": gx[1], "facing": s["facing"],
                          "status": s["status"], "compared": s["compared"],
                          "ecl_block": s["ecl"], "exact_strings": list(s["texts"])})
    (rdir / "events.json").write_text(json.dumps({"records": records}), encoding="utf-8")
    gdir = data / (gate or "gate-" + run)
    gdir.mkdir(parents=True, exist_ok=True)
    (gdir / "text-gate.json").write_text(json.dumps({"cells": cells}), encoding="utf-8")


def syn_runs(monkeypatch, tmp: Path, runs_steps: dict[str, list[dict]]):
    """Write the synthetic runs and point the tool at them."""
    data = tmp / "data"
    names = []
    for run, steps in runs_steps.items():
        write_run(data, run, steps)
        names.append((run, "gate-" + run, "synthetic " + run))
    monkeypatch.setattr(t, "RUNS", names)
    return data


def standard_steps():
    """Two synthetic runs covering every classification and status."""
    run_a = [
        step(1, 0, 0, after=128, texts=ENTRY),              # ENTRY (value 1)
        step(2, 1, 0, after=3, texts=[A]),                  # OWN (value 3)
        step(3, 2, 0, after=128, texts=ENTRY),              # OWN, entry text (value 128)
        step(4, 4, 0, after=130, texts=[F], status="failed", reason="abnormal-stuck"),
        step(5, 5, 0, after=11, texts=[]),                  # OWN, no text (value 11)
        step(6, 6, 0, after=9, texts=[X]),                  # OWN (value 9)
        step(7, 7, 0, after=128, texts=ENTRY),              # ENTRY (value 7)
        step(8, 8, 0, after=3, texts=[A, PRESS]),           # OWN, generic prompt too (value 3)
    ]
    run_b = [
        step(6, 6, 0, after=9, texts=[Y]),                  # OWN (value 9): conflicts with X
        step(9, 9, 0, after=10, texts=[]),                  # OWN, no text (value 10)
        step(3, 3, 0, after=5, texts=[B]),                  # OWN (value 5)
        step(10, 10, 0, after=128, texts=[]),               # unclassified: 0x80, no entry text
        step(11, 11, 0, after=None, status="not-run", reason="max-ram-dumps", block=GEO),
    ]
    return {"ev-syn-a": run_a, "ev-syn-b": run_b}


def build_syn(monkeypatch, tmp: Path, runs_steps=None, plane2=None):
    install = make_install(tmp, plane2 if plane2 is not None else SYN_PLANE2)
    data = syn_runs(monkeypatch, tmp, runs_steps if runs_steps is not None else standard_steps())
    return t.build(install, data)


def value(doc: dict, v: int) -> dict:
    return next(x for x in doc["values"] if x["value"] == v)


# --------------------------------------------------------------------------
# Classification rule
# --------------------------------------------------------------------------

def test_entry_rule_needs_entry_text_0x80_and_own_not_128():
    assert t.classify(128, 1, ENTRY, True) == "ENTRY"


def test_own_rule_after_byte_equals_own_plane2():
    assert t.classify(3, 3, [A], True) == "OWN"
    assert t.classify(11, 11, [], True) == "OWN"


def test_value_128_with_entry_text_is_own_by_the_byte_rule():
    # own 128 and after 0x80: the byte rule wins; the entry text is flagged elsewhere.
    assert t.classify(128, 128, ENTRY, True) == "OWN"


def test_other_text_after_0x80_is_unclassified():
    assert t.classify(128, 1, [A], True) == "UNCLASSIFIED"
    assert t.classify(128, 1, [], True) == "UNCLASSIFIED"


def test_unjoined_and_missing_dump_are_not_classified():
    assert t.classify(128, 1, ENTRY, False) == "unjoined"
    assert t.classify(None, 1, ENTRY, True) == "no-dump"


def test_press_prompt_is_excluded_from_texts(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path, runs_steps={
        "ev-p": [step(1, 1, 0, after=3, texts=[PRESS, A])]})
    rec = doc["records"][0]
    assert rec["texts"] == [A]
    assert rec["generic_prompt"] is True


def test_entry_text_has_the_four_plan_strings():
    assert len(t.ENTRY_TEXT) == 4
    assert "THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?" in t.ENTRY_TEXT
    assert t.ENTRY_VALUE == 128 and t.BYTE_ADDR == 0x1B4B1


# --------------------------------------------------------------------------
# Table on the synthetic fixture
# --------------------------------------------------------------------------

def test_plane2_comes_from_the_install_block(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    by_cell = {(r["x"], r["y"]): r["geo_plane2"] for r in doc["records"]}
    assert by_cell[(1, 0)] == 3 and by_cell[(2, 0)] == 128
    assert doc["geo"]["file"] == "GEO1.DAX" and doc["geo"]["block"] == 18


def test_entry_masked_walk_is_counted_not_owned(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    v1 = value(doc, 1)
    assert v1["ok_walks"] == 1 and v1["own_walks"] == 0 and v1["entry_masked_walks"] == 1
    assert v1["status"] == "entry-masked-only"
    assert v1["strings"] == []


def test_own_specific_value_lists_its_strings(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    v3 = value(doc, 3)
    assert v3["own_walks"] == 2 and v3["own_specific_walks"] == 2
    assert v3["strings"] == [{"text": A, "cells": 2}]
    assert v3["status"] == "own-specific" and v3["conflict"] is False
    assert v3["thin"] is True          # fewer than 3 specific OWN walks


def test_value_128_entry_text_in_own_is_flagged(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    v128 = value(doc, 128)
    assert v128["own_walks"] == 1
    assert v128["entry_text_in_own"] == 1
    assert v128["status"] == "own-specific"
    assert any("Value 128 OWN walks carrying the entry text: 1" in f for f in doc["findings"])


def test_failed_record_is_listed_not_counted(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    v130 = value(doc, 130)
    assert v130["ok_walks"] == 0 and v130["own_walks"] == 0
    assert v130["status"] == "no-ok-walk"
    assert [f["index"] for f in v130["failed_own_walks"]] == [4]
    assert v130["failed_own_walks"][0]["reason"] == "abnormal-stuck"


def test_two_different_own_texts_are_a_conflict(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    v9 = value(doc, 9)
    assert v9["conflict"] is True
    assert {s["text"] for s in v9["strings"]} == {X, Y}


def test_no_text_and_unclassified_statuses(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    assert value(doc, 11)["status"] == "own-no-text"
    assert value(doc, 10)["status"] == "own-no-text"
    assert value(doc, 12)["status"] == "unclassified-only"
    assert value(doc, 13)["status"] == "no-ok-walk"


def test_run_summary_counts(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    s = {r["run"]: r for r in doc["run_summary"]}
    assert s["ev-syn-a"]["records"] == 8 and s["ev-syn-a"]["failed"] == 1
    assert s["ev-syn-a"]["entry_masked_ok"] == 2        # steps 1 and 7
    assert s["ev-syn-b"]["not_run"] == 1 and s["ev-syn-b"]["unclassified"] == 1
    assert doc["ok_walks_total"] == 11


def test_census_values_without_own_walk_are_reported(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    line = next(f for f in doc["findings"] if "no OWN ok walk" in f)
    # values 1, 7, 12-free: 1, 7, 13, 130 have no OWN ok walk; 12 is in census too.
    assert "(1, 7, 12, 13, 130)" in line


def test_gate_disagreement_is_refused_not_counted(monkeypatch, tmp_path):
    steps = {"ev-bad": [step(1, 1, 0, after=3, texts=[A], gate_xy=(2, 0))]}
    doc = build_syn(monkeypatch, tmp_path, runs_steps=steps)
    assert any("gate cell disagrees" in r for r in doc["refusals"])
    assert doc["ok_walks_total"] == 0


def test_other_ecl_block_is_refused_not_counted(monkeypatch, tmp_path):
    steps = {"ev-ecl": [step(1, 1, 0, after=3, texts=[A], ecl="ECL2.DAX/20")]}
    doc = build_syn(monkeypatch, tmp_path, runs_steps=steps)
    assert any("gate ECL block" in r for r in doc["refusals"])
    assert doc["ok_walks_total"] == 0


def test_note_disagreement_is_counted(monkeypatch, tmp_path):
    steps = {"ev-note": [step(1, 1, 0, after=3, texts=[A], note="plane2=5 new-value")]}
    doc = build_syn(monkeypatch, tmp_path, runs_steps=steps)
    assert doc["records"][0]["note_agrees"] is False
    assert any("Note plane-2 disagreements with the GEO block: 1." in f for f in doc["findings"])


def test_ram_dump_sha_mismatch_is_an_error(monkeypatch, tmp_path):
    install = make_install(tmp_path, SYN_PLANE2)
    data = syn_runs(monkeypatch, tmp_path, {"ev-x": [step(1, 1, 0, after=3, texts=[A])]})
    rec_path = data / "ev-x" / "events.json"
    doc = json.loads(rec_path.read_text(encoding="utf-8"))
    doc["records"][0]["after"]["ram"]["sha256"] = "0" * 64
    rec_path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(t.TableError):
        t.build(install, data)


def test_document_is_playable_false_and_hypothesis(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    assert doc["playable"] is False and doc["label"] == "hypothesis"
    assert doc["schema"] == "openua.por-observed-text-table-a1"


G = "FAILED LEAD. FAILED TAIL."
T = "FAILED TAIL."


def third_run_steps():
    """A third synthetic run: an own no-text walk (value 1) and a failed OWN record
    (value 13) carrying two texts, one the tail of the other."""
    run_c = [
        step(1, 0, 0, after=1, texts=[]),                          # OWN, no text (value 1)
        step(2, 11, 0, after=13, texts=[G, T], status="failed", reason="abnormal-stuck"),
    ]
    return dict(standard_steps(), **{"ev-syn-c": run_c})


def test_third_run_own_no_text_and_failed_own_rule(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path, runs_steps=third_run_steps())
    s = {r["run"]: r for r in doc["run_summary"]}
    assert len(doc["run_summary"]) == 3
    assert s["ev-syn-c"]["ok_walks"] == 1 and s["ev-syn-c"]["own_ok"] == 1
    assert s["ev-syn-c"]["failed"] == 1 and s["ev-syn-c"]["own_failed"] == 1
    assert s["ev-syn-a"]["own_failed"] == 1 and s["ev-syn-a"]["own_ok"] == 5
    # Value 1: the entry-masked walk from run A plus the own no-text walk from run C.
    v1 = value(doc, 1)
    assert v1["ok_walks"] == 2 and v1["own_walks"] == 1 and v1["entry_masked_walks"] == 1
    assert v1["status"] == "own-no-text" and v1["runs"] == ["ev-syn-a", "ev-syn-c"]
    # Failed rule: the failed OWN record is listed for value 13 and never counted.
    v13 = value(doc, 13)
    assert v13["ok_walks"] == 0 and v13["own_walks"] == 0 and v13["strings"] == []
    assert v13["status"] == "no-ok-walk"
    f13 = v13["failed_own_walks"]
    assert [(f["run"], f["index"], f["reason"]) for f in f13] == \
        [("ev-syn-c", 2, "abnormal-stuck")]
    assert set(f13[0]["texts"]) == {G, T}
    assert any("Values whose only OWN text comes from a failed record "
               "(not in the table): 13, 130." in f for f in doc["findings"])
    assert any("ev-syn-c#2 (failed, abnormal-stuck)" in f and "Listed, not counted" in f
               for f in doc["findings"])
    # The tail rule is reported, and both texts are counted as the gate reports them.
    assert any("tail of another text in the same record: 1 (ev-syn-c#2)" in f
               for f in doc["findings"])
    assert doc["ok_walks_total"] == 12


def test_failed_record_is_not_an_ok_walk_in_the_md(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path, runs_steps=third_run_steps())
    md = t.render_md(doc)
    assert "[failed ev-syn-c#2, abnormal-stuck, not counted: %s / %s]" % (G, T) in md
    assert "| ev-syn-c | synthetic ev-syn-c | 2 | 1 | 1 | 0 |" in md


def test_checks_list_is_present_and_plan_cells_are_compared(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    names = [c["check"] for c in doc["checks"]]
    assert any("ev-t316 cell 1" in n for n in names)
    assert all(isinstance(c["match"], bool) for c in doc["checks"])


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def test_outputs_are_json_and_markdown_without_absolute_paths(monkeypatch, tmp_path):
    doc = build_syn(monkeypatch, tmp_path)
    out = tmp_path / "out"
    jp, mp = t.write_outputs(doc, out)
    assert jp.name == "observed-text-table-a1.json" and mp.name == "observed-text-table-a1.md"
    text = jp.read_text(encoding="utf-8") + mp.read_text(encoding="utf-8")
    assert str(tmp_path) not in text and str(ROOT) not in text
    assert "C:\\" not in text and "G:/" not in text and "G:\\" not in text
    md = mp.read_text(encoding="utf-8")
    assert "playable: false" in md and "hypothesis" in md
    assert "## OWN texts per plane-2 value" in md


def test_cli_writes_outputs_and_returns_zero(monkeypatch, tmp_path, capsys):
    install = make_install(tmp_path, SYN_PLANE2)
    data = syn_runs(monkeypatch, tmp_path, standard_steps())
    out = tmp_path / "out"
    rc = t.main(["--install", str(install), "--data", str(data), "--out", str(out)])
    assert rc == 0
    assert (out / "observed-text-table-a1.json").is_file()
    printed = capsys.readouterr().out
    assert str(tmp_path) not in printed


def test_cli_missing_install_returns_two(tmp_path):
    rc = t.main(["--install", str(tmp_path / "nope"), "--out", str(tmp_path / "o")])
    assert rc == 2


# --------------------------------------------------------------------------
# Real data (skipped when the install or the run folders are absent)
# --------------------------------------------------------------------------

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL") or "G:/Games/Pool of Radiance/POOLRAD")
REAL_DATA = ROOT / "data" / "work" / "por-text"
REAL_RUNS = ["ev-geo1-18", "ev-t316", "ev-t318"]
REAL_GATES = ["gate-geo1-18-ecl1", "gate-t316", "gate-t318"]


def _real_ready() -> bool:
    if not REAL_INSTALL.is_dir():
        return False
    for run in REAL_RUNS:
        if not (REAL_DATA / run / "events.json").is_file():
            return False
    return all((REAL_DATA / g / "text-gate.json").is_file() for g in REAL_GATES)


real = pytest.mark.skipif(not _real_ready(),
                          reason="retail install or data/work/por-text runs absent")


@real
def test_real_table_numbers_and_the_one_plan_discrepancy():
    doc = t.build(REAL_INSTALL, REAL_DATA)
    # Per-run numbers of ev-geo1-18 and ev-t316 are unchanged by the third run.
    s = {r["run"]: r for r in doc["run_summary"]}
    assert s["ev-geo1-18"]["entry_masked_ok"] == 27 and s["ev-t316"]["entry_masked_ok"] == 1
    assert s["ev-geo1-18"]["entry_masked_failed"] == 1
    assert s["ev-geo1-18"]["own_ok"] == 2 and s["ev-t316"]["own_ok"] == 4
    assert s["ev-geo1-18"]["ok_walks"] == 29 and s["ev-t316"]["ok_walks"] == 5
    # ev-t318 (live 2026-11-21): 11 records, 2 ok walks, 1 failed OWN (not counted).
    assert s["ev-t318"]["records"] == 11 and s["ev-t318"]["ok"] == 2
    assert s["ev-t318"]["failed"] == 5 and s["ev-t318"]["not_run"] == 4
    assert s["ev-t318"]["own_ok"] == 2 and s["ev-t318"]["own_failed"] == 1
    assert s["ev-t318"]["entry_masked_ok"] == 0 and s["ev-t318"]["unclassified"] == 0
    assert doc["ok_walks_total"] == 36
    # Refusals: only the four failed approach-readback cells (no dump, never stepped).
    assert doc["refusals"] == ["ev-t318#%d: gate cell not compared" % n for n in (4, 5, 6, 7)]
    assert value(doc, 128)["entry_text_in_own"] == 3
    assert value(doc, 1)["status"] == "own-no-text" and value(doc, 1)["own_walks"] == 1
    assert value(doc, 130)["status"] == "entry-masked-only"
    assert [f["index"] for f in value(doc, 134)["failed_own_walks"]] == [3]
    assert value(doc, 134)["failed_own_walks"][0]["reason"] == "abnormal-stuck"
    assert [v["value"] for v in doc["values"] if v["own_walks"] == 0 and v["geo_cells"]] == \
        [130, 132, 134, 135, 136, 137, 138]
    mism = [c["check"] for c in doc["checks"] if not c["match"]]
    assert mism == ["distinct specific strings, all runs (plan T3.16: '4 new ECL1/18 strings')"]
    assert [c["computed"] for c in doc["checks"] if c["check"].startswith("distinct specific")] == [9]
    assert doc["playable"] is False
    assert str(ROOT) not in json.dumps(doc)
