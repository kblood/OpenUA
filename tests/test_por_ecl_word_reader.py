"""Tests for tools/por_ecl_word_reader.py (T3.15, hypothesis, playable: false).

Synthetic tests run everywhere: fake 1 MiB dumps with planted far-pointer cells and planted values,
a fake run folder (events.json plus dumps), and a monkeypatched getter path. The real-data tests run
only when OPENUA_POR_INSTALL names the pinned POOLRAD folder AND the event-probe run folders exist
under data/work/por-text; otherwise they are skipped. The real-data numbers are the ones written in
docs/por-ecl-word-reader.md, so a change in the data shows up as a failing assertion there.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl_word_reader as R  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
RETAIL = os.environ.get("OPENUA_POR_INSTALL")
RUN_GEO = REPO_ROOT / "data" / "work" / "por-text" / "ev-geo1-18"
RUN_OOS = REPO_ROOT / "data" / "work" / "por-text" / "ev-oos-ceiling"
REAL = pytest.mark.skipif(
    not RETAIL or not (Path(RETAIL, "GAME.OVR").is_file() or Path(RETAIL, "POOLRAD", "GAME.OVR").is_file())
    or not (RUN_GEO / "events.json").is_file() or not (RUN_OOS / "events.json").is_file(),
    reason="set OPENUA_POR_INSTALL to the POOLRAD folder and have data/work/por-text runs to run")

DS = 0x14A0
DUMP = R.DUMP_SIZE


def _dump(**plant) -> bytearray:
    """A zeroed 1 MiB dump; ``plant`` maps linear address (int) -> bytes."""
    buf = bytearray(DUMP)
    for lin, data in plant.items():
        buf[lin] = data
    return buf


def _put16(buf: bytearray, lin: int, v: int) -> None:
    buf[lin] = v & 0xFF
    buf[lin + 1] = (v >> 8) & 0xFF


CLASS0 = {"kind": "table", "class": 0, "pointer_offset_cell": 0x49D2, "pointer_segment_cell": 0x49D4,
          "displacement": 0x268}
CLASS1 = {"kind": "table", "class": 1, "pointer_offset_cell": 0x49D6, "pointer_segment_cell": 0x49D8,
          "displacement": 0x5A4}
DGROUP = {"kind": "dgroup", "class": 4, "ds_offset": 0x6AB1}


# ---- the segment helper and the pointer read (synthetic) ----------------------

def test_ds_cell_parses_the_decoder_strings():
    assert R._ds_cell("DS:0x49d2") == 0x49D2
    assert R._ds_cell("DS:0x49d2+0x268") == 0x49D2
    assert R._ds_cell("DS:0x49d4") == 0x49D4
    assert R._ds_cell(None) is None
    assert R._ds_cell("SS:0x7ffe") is None


def test_class0_pointer_is_read_from_the_documented_cells_and_the_word_follows():
    buf = bytearray(DUMP)
    _put16(buf, (DS << 4) + 0x49D2, 0x0100)        # offset cell
    _put16(buf, (DS << 4) + 0x49D4, 0x3000)        # segment cell
    target = (0x3000 << 4) + ((0x0100 + 0x268) & 0xFFFF)
    _put16(buf, target, 0xBEEF)
    row = R.read_word(buf, DS, CLASS0)
    assert row["pointer"] == {"offset": 0x0100, "segment": 0x3000, "offset_cell": "0x193D2",
                              "segment_cell": "0x193D4"}
    assert row["target_offset"] == 0x0368
    assert row["target_linear"] == "0x%05X" % target
    assert row["inside"] is True
    assert row["value_word"] == 0xBEEF and row["value_byte"] == 0xEF
    assert row["window_nonzero"] >= 2


def test_class1_uses_its_own_cells_and_displacement():
    buf = bytearray(DUMP)
    _put16(buf, (DS << 4) + 0x49D6, 0x0000)
    _put16(buf, (DS << 4) + 0x49D8, 0x3A16)
    lin = (0x3A16 << 4) + 0x05A4
    _put16(buf, lin, 0x1234)
    row = R.read_word(buf, DS, CLASS1)
    assert row["pointer"]["segment_cell"] == "0x193D8"
    assert row["value_word"] == 0x1234


def test_the_target_offset_wraps_in_16_bits_as_the_decoder_add_does():
    buf = bytearray(DUMP)
    _put16(buf, (DS << 4) + 0x49D2, 0xFFF0)
    _put16(buf, (DS << 4) + 0x49D4, 0x2000)
    acc = dict(CLASS0, displacement=0x0020)        # (0xFFF0 + 0x20) & 0xFFFF = 0x0010
    row = R.read_word(buf, DS, acc)
    assert row["target_offset"] == 0x0010
    assert row["target_linear"] == "0x%05X" % ((0x2000 << 4) + 0x10)


def test_a_target_past_the_dump_is_reported_not_read():
    buf = bytearray(DUMP)
    _put16(buf, (DS << 4) + 0x49D2, 0x0100)
    _put16(buf, (DS << 4) + 0x49D4, 0xFFF0)       # (0xFFF0 << 4) + 0x368 is past 1 MiB
    row = R.read_word(buf, DS, CLASS0)
    assert row["inside"] is False
    assert row["value_word"] is None
    assert "outside the dump" in row["reason"]


def test_dgroup_control_reads_the_byte_at_ds_times_16_plus_offset():
    buf = bytearray(DUMP)
    buf[(DS << 4) + 0x6AB1] = 0x81
    row = R.read_word(buf, DS, DGROUP)
    assert row["linear"] == "0x1B4B1"
    assert row["value_byte"] == 0x81 and row["inside"] is True


# ---- derivation from the getter decoder (monkeypatched; no install needed) ----

def test_a_word_outside_classes_0_and_1_is_refused(monkeypatch):
    fake = {"word": "0x9900", "status": "returned", "reason": None, "type_class": 3, "accesses": []}
    monkeypatch.setattr(R.G, "run_getter", lambda *a, **k: fake)
    acc = R.derive_access(b"", {}, 0, 0x9900)
    assert acc["status"] == "refused" and "class 3" in acc["reason"]


def test_a_table_read_on_the_wrong_cells_is_refused(monkeypatch):
    access = {"at": "0x8305", "insn": "mov", "kind": "load", "segment": "DS:0x49d6",
              "offset_base": "DS:0x49d2", "offset_const": 616, "offset": "DS:0x49d2+0x268"}
    fake = {"word": "0x4a34", "status": "returned", "reason": None, "type_class": 0, "accesses": [access]}
    monkeypatch.setattr(R.G, "run_getter", lambda *a, **k: fake)
    acc = R.derive_access(b"", {}, 0, 0x4A34)
    assert acc["status"] == "refused" and "not the documented" in acc["reason"]


def test_an_undetermined_getter_path_is_refused(monkeypatch):
    fake = {"word": "0x4a34", "status": "undetermined", "reason": "branch on symbol", "type_class": 0,
            "accesses": []}
    monkeypatch.setattr(R.G, "run_getter", lambda *a, **k: fake)
    acc = R.derive_access(b"", {}, 0, 0x4A34)
    assert acc["status"] == "refused" and "undetermined" in acc["reason"]


# ---- the control, constancy and head inputs (synthetic cells) -----------------

def _cell(v, before_b, after_b, word=R.CONTROL_WORD, ptr=None):
    """A cell row as read_run produces it, for the control word (a dgroup-style byte reading)."""
    rd = lambda b: {"linear": "0x1B4B1", "inside": True, "value_byte": b, "value_word": None}
    return {"index": v, "plane2": v, "readings": {"before": {"0x%04X" % word: rd(before_b)},
                                                  "after": {"0x%04X" % word: rd(after_b)}}}


CTRL = {"status": "ok", "word": "0xC04F"}


def test_control_passes_when_the_after_byte_equals_the_plane2_byte_for_every_value():
    cells = [_cell(v, 0, v) for v in (1, 3, 5, 11, 128)]
    res = R.control({"cells": cells}, CTRL, DS)
    assert res["status"] == "pass" and res["hits_after"] == 5 and res["cells"] == 5


def test_control_fails_when_the_byte_is_constant_across_values_like_ev_geo1_18():
    cells = [_cell(v, 0x80, 0x80) for v in (1, 3, 5, 11, 128, 130)]
    res = R.control({"cells": cells}, CTRL, DS)
    assert res["status"] == "fail"
    assert res["hits_after"] == 1                  # only the v = 128 cell matches
    assert res["after_byte_values"] == ["0x80"]


def test_control_needs_at_least_three_distinct_values():
    cells = [_cell(v, 0, v) for v in (1, 3)]
    assert R.control({"cells": cells}, CTRL, DS)["status"] == "insufficient-coverage"


def test_control_is_not_run_when_the_word_is_not_derivable():
    assert R.control({"cells": [_cell(1, 0, 1)]}, {"status": "refused", "reason": "x"}, DS)["status"] == "not-run"


def test_constancy_reports_constant_and_varying_words():
    def row(v, w, b):
        return {"plane2": v, "readings": {"before": {"0x4A34": {"value_word": w, "pointer": {
            "offset": 0, "segment": 0x3996}, "target_linear": "0x39BC8", "window_nonzero": 1}},
            "after": {"0x4A34": {"value_word": w, "pointer": {"offset": 0, "segment": 0x3996},
                                 "target_linear": "0x39BC8", "window_nonzero": 1}}}}
    run_same = {"cells": [row(1, 0, 0), row(5, 0, 0)]}
    run_vary = {"cells": [row(1, 0, 0), row(5, 7, 0)]}
    assert R.constancy(run_same, ["0x4A34"])["0x4A34"]["before"]["constant"] is True
    assert R.constancy(run_vary, ["0x4A34"])["0x4A34"]["before"]["constant"] is False
    assert R.constancy(run_same, ["0x4A34"])["0x4A34"]["after"]["pointer_pairs"] == ["0x0000:0x3996"]


def test_head_inputs_are_shared_when_every_value_reads_the_same():
    def row(v, w):
        rd = {"value_word": w}
        return {"plane2": v, "readings": {"before": {"0x4A34": rd}, "after": {"0x4A34": rd}}}
    shared = R.head_inputs({"cells": [row(1, 0), row(5, 0)]}, ["0x4A34"])
    assert shared["before"]["agree_within_value"] is True
    assert shared["before"]["shared"] == {"0x4A34": 0}
    varying = R.head_inputs({"cells": [row(1, 0), row(5, 3)]}, ["0x4A34"])
    assert varying["before"]["shared"] is None


def test_head_inputs_disagree_within_a_value_is_named():
    def row(w):
        return {"plane2": 1, "readings": {"before": {"0x4A34": {"value_word": w}},
                                          "after": {"0x4A34": {"value_word": w}}}}
    h = R.head_inputs({"cells": [row(0), row(2)]}, ["0x4A34"])
    assert h["before"]["agree_within_value"] is False


# ---- a fake run folder: events.json and two dumps per cell ---------------------

def _make_run(tmp_path: Path, plane2_of, n=2) -> Path:
    run = tmp_path / "run"
    (run / "ram").mkdir(parents=True)
    records = []
    for i in range(1, n + 1):
        for ph in ("before", "after"):
            (run / "ram" / ("cell%03d-%s.bin" % (i, ph))).write_bytes(bytes(DUMP))
        records.append({"index": i, "block": "GEO1.DAX/18", "x": i, "y": 0, "status": "ok",
                        "note": "plane2=%d" % plane2_of(i),
                        "baseline": {"pos": {"x": i, "y": 0, "facing": 0},
                                     "ram": {"file": "ram/cell%03d-before.bin" % i}},
                        "after": {"pos": {"x": i, "y": 0, "facing": 0},
                                  "ram": {"file": "ram/cell%03d-after.bin" % i}}})
    records.append({"index": n + 1, "status": "failed", "note": "x"})
    (run / "events.json").write_text(json.dumps({"schema": R.F.EVENT_SCHEMA, "records": records}),
                                     encoding="utf-8")
    return run


def test_load_cells_reads_both_dumps_and_counts_the_skipped_record(tmp_path):
    run = _make_run(tmp_path, lambda i: 100 + i)
    cells, skips, nrec = R.load_cells(run, lambda rec: 100 + rec["index"])
    assert [c["plane2"] for c in cells] == [101, 102]
    assert len(cells[0]["before"]) == DUMP and nrec == 3
    assert skips == {"status-failed": 1}
    assert cells[0]["note_plane2"] == 101


def test_load_cells_refuses_a_folder_that_is_not_an_event_probe(tmp_path):
    run = tmp_path / "bad"
    run.mkdir()
    (run / "events.json").write_text(json.dumps({"schema": "other", "records": []}), encoding="utf-8")
    with pytest.raises(R.ReaderRefusal):
        R.load_cells(run, lambda rec: 0)


def test_run_reader_pipeline_on_a_synthetic_run(tmp_path, monkeypatch):
    # The getter is replaced by the access dicts above, so the run needs no install: drive read_run,
    # control, constancy and head_inputs together on fake cells with a planted class-0 pointer.
    run = _make_run(tmp_path, lambda i: 100 + i, n=3)
    cells, _skips, _n = R.load_cells(run, lambda rec: 100 + rec["index"])
    for c in cells:
        c["before"], c["after"] = bytearray(c["before"]), bytearray(c["after"])
        for ph in ("before", "after"):
            _put16(c[ph], (DS << 4) + 0x49D2, 0x0000)
            _put16(c[ph], (DS << 4) + 0x49D4, 0x3000)
            _put16(c[ph], (0x3000 << 4) + 0x268, 0x00AA)
        c["before"][(DS << 4) + 0x6AB1] = 0x80
        c["after"][(DS << 4) + 0x6AB1] = 0x80
    rd = R.read_run("run", cells, [dict(CLASS0, word="0x4A34", status="ok"), dict(DGROUP, word="0xC04F", status="ok")], DS)
    rd["control"] = R.control(rd, {"status": "ok", "word": "0xC04F"}, DS)
    assert rd["control"]["status"] == "fail"        # byte 0x80 for plane-2 101, 102, 103
    rd["constancy"] = R.constancy(rd, ["0x4A34"])
    assert rd["constancy"]["0x4A34"]["after"]["constant"] is True
    assert rd["constancy"]["0x4A34"]["after"]["distinct_values"] == ["0x00AA"]


def test_cli_refuses_an_output_inside_the_install(tmp_path):
    install = tmp_path / "inst"
    install.mkdir()
    assert R.main(["--install", str(install), "--run", str(tmp_path / "nothing"),
                   "--out", str(install / "o")]) == 2


def test_cli_refuses_a_missing_install(tmp_path):
    assert R.main(["--install", str(tmp_path / "no-such-folder"), "--run", str(tmp_path),
                   "--out", str(tmp_path / "o")]) == 2


def test_cli_refuses_a_bad_word(tmp_path):
    assert R.main(["--install", str(tmp_path), "--run", str(tmp_path), "--word", "0x12345",
                   "--out", str(tmp_path / "o")]) == 2


# ---- real data (skipped without the install and the run folders) ---------------

@REAL
def test_real_getter_access_for_the_head_words_and_the_control():
    install = Path(RETAIL)
    data = R.G.find_ovr(install).read_bytes()
    insns = R.G.decode_all(data)
    ts = R.G._getter_type_store(insns[R.G.GETTER_ENTRY])
    cache: dict = {}
    a0 = R.derive_access(data, cache, ts, 0x4A34)
    a1 = R.derive_access(data, cache, ts, 0x6DD2)
    ctl = R.derive_access(data, cache, ts, 0xC04F)
    bad = R.derive_access(data, cache, ts, 0x6F00)
    assert (a0["class"], a0["displacement"], a0["pointer_offset_cell"]) == (0, 0x268, 0x49D2)
    assert (a1["class"], a1["displacement"], a1["pointer_offset_cell"]) == (1, 0x5A4, 0x49D6)
    assert (ctl["kind"], ctl["ds_offset"]) == ("dgroup", 0x6AB1)
    assert bad["status"] == "refused"


@REAL
def test_real_control_passes_in_ev_oos_ceiling_and_fails_in_ev_geo1_18(tmp_path):
    install = Path(RETAIL)
    out = tmp_path / "out"
    assert R.main(["--install", str(install), "--run", str(RUN_GEO), "--run", str(RUN_OOS),
                   "--out", str(out)]) == 0
    doc = json.loads((out / R.JSON_NAME).read_text(encoding="utf-8"))
    runs = {r["name"]: r for r in doc["runs"]}
    oos = runs["ev-oos-ceiling"]["control"]
    geo = runs["ev-geo1-18"]["control"]
    assert oos["status"] == "pass" and (oos["hits_after"], oos["cells"]) == (27, 27)
    assert geo["status"] == "fail" and (geo["hits_after"], geo["cells"]) == (2, 29)
    assert geo["after_byte_values"] == ["0x80"]
    assert doc["refused_words"] == []
    # The four head words read the same pointer pair in every cell, and their values are zero.
    for name, r in runs.items():
        for w, pair in (("0x4A34", "0x0000:0x3996"), ("0x6DD2", "0x0000:0x3A16")):
            s = r["constancy"][w]
            assert s["before"]["pointer_pairs"] == [pair] and s["after"]["pointer_pairs"] == [pair]
            assert s["before"]["distinct_values"] == ["0x0000"] and s["after"]["distinct_values"] == ["0x0000"]
    text = (out / R.JSON_NAME).read_text(encoding="utf-8")
    assert str(tmp_path) not in text and str(REPO_ROOT) not in text and str(install) not in text
