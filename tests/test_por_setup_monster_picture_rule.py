"""Tests for tools/por_setup_monster_picture_rule.py (T9.5, rule R, playable: false).

Synthetic fixtures run everywhere: a hand-built walk (instruction dicts in the decoder's shape)
carries the 22 event strings of the T9.3 table, and a hand-built picture-match table stands in for
the T9.4 JSON. The verdict branches are exercised through verdict_of and score_units. The one
real-data test runs the tool on the retail ECL2.DAX and the recorded T9.4 JSON when both are
present (OPENUA_POR_INSTALL, default G:/Games/Pool of Radiance) and skips otherwise. Nothing is
written outside tmp_path.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
import por_event_prelude_compare as P  # noqa: E402
import por_setup_monster_picture_rule as R  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DOC = REPO / "docs" / "por-setup-monster-picture-rule.md"
MATCH = REPO / "data" / "work" / "por-event-picture-match" / "por_event_picture_match.json"
RETAIL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
RETAIL_READY = (RETAIL / "POOLRAD" / "ECL2.DAX").is_file() or (RETAIL / "ECL2.DAX").is_file()
real = pytest.mark.skipif(not (RETAIL_READY and MATCH.is_file()),
                          reason="needs the retail ECL2.DAX (OPENUA_POR_INSTALL) and the T9.4 match JSON")


# ---- synthetic walk -----------------------------------------------------------

def _lit(n):
    return {"code": "0x00", "high": n}


def _insn(off, mnem, ops=(), strings=()):
    operands = list(ops)
    for s in strings:
        operands.append({"code": "0x80", "candidate_status": "candidate", "candidate_text": s,
                         "offset": off + 1})
    return {"offset": off, "length": 4, "opcode_hex": "00", "mnemonic": mnem,
            "operands": operands, "count_operands": []}


def _setup(off, a, b, c):
    return _insn(off, "SETUP_MONSTER", [_lit(a), _lit(b), _lit(c)])


def _walk(spec):
    """spec: a list of instructions (dicts). Offsets are assigned in order."""
    out = []
    for n, i in enumerate(spec):
        i = dict(i)
        i["offset"] = 4 * n
        out.append(i)
    return out


def _synthetic_walk(setups_before_event):
    """One NOP-padded walk. setups_before_event maps EVENTS index n -> ((a, b, c), gap): a
    SETUP_MONSTER(#a,#b,#c) placed `gap` NOPs before event n's string. Each event is followed by
    16 NOPs, so a SETUP of one event never falls inside the pre-window of the next."""
    seq = []
    for n, ev in enumerate(P.EVENTS):
        spec = setups_before_event.get(n)
        if spec is not None:
            seq.append(_setup(0, *spec[0]))
            for _ in range(spec[1]):
                seq.append(_insn(0, "NOP"))
        seq.append(_insn(0, "PRINTCLEAR", strings=[ev["text"]]))
        for _ in range(16):
            seq.append(_insn(0, "NOP"))
    return _walk(seq)


def _row(n, status="ok", picture="no-picture", matched=()):
    ev = P.EVENTS[n]
    return {"index": n, "plane2": ev["plane2"][0], "text": ev["text"], "status": status,
            "picture_status": picture, "matched": [{"file": f, "block_id": b} for f, b in matched]}


def _match_rows(picked):
    """picked maps index -> (picture_status, [(file, block id), ...]); others are no-picture."""
    rows = {}
    for n in range(len(P.EVENTS)):
        if n in picked:
            status, m = picked[n]
            rows[n] = _row(n, picture=status, matched=m)
        else:
            rows[n] = _row(n)
    return {"schema": R.MATCH_SCHEMA, "schema_version": 1, "events": [rows[n] for n in range(len(P.EVENTS))]}


# ---- tokens, families, classes ------------------------------------------------

def test_operand_tokens_and_literal_parsing():
    assert R.opnd_tok(_lit(4)) == "#4"
    assert R.opnd_tok({"code": "0x01", "word": 38951}) == "w38951"
    assert R.opnd_tok({"code": "0x80", "candidate_text": "X"}) == "S"
    assert R.literal_of("#24") == 24
    assert R.literal_of("w38951") is None
    assert R.literal_of(None) is None
    insn = _setup(0, 4, 1, 4)
    assert R.insn_text(insn) == "SETUP_MONSTER(#4,#1,#4)"


def test_family_of_drops_the_archive_number():
    assert R.family_of("PIC1.DAX") == "PIC"
    assert R.family_of("CPIC3.DAX") == "CPIC"
    assert R.family_of("HEAD2.DAX") == "HEAD"


def test_classify_separates_pic_conflict_head_and_unmeasured():
    assert R.classify(_row(0, picture="picture", matched=[("PIC1.DAX", 4), ("PIC2.DAX", 4)])) == ("pic", 4)
    assert R.classify(_row(0, picture="conflict", matched=[("PIC1.DAX", 2), ("PIC1.DAX", 4)])) == ("conflict", None)
    assert R.classify(_row(0, picture="picture", matched=[("PIC1.DAX", 2), ("PIC2.DAX", 4)])) == ("conflict", None)
    assert R.classify(_row(0, picture="picture", matched=[("HEAD2.DAX", 8)])) == ("non-pic", None)
    assert R.classify(_row(0, picture="no-picture")) == ("no-picture", None)
    assert R.classify(_row(0, picture="not-measured")) == ("not-measured", None)
    assert R.classify(_row(0, status="abnormal", picture="picture", matched=[("PIC1.DAX", 4)])) \
        == ("not-measured", None)


# ---- chance baseline and verdict branches ---------------------------------------

def test_chance_is_one_over_k_when_the_block_is_in_the_set():
    toks = ["#0", "#2", "#4", "#6", "#24", "#31", "w38951"]
    assert R.chance_for(4, toks) == pytest.approx(1 / 7)
    assert R.chance_for(5, toks) == 0.0
    assert R.chance_for(None, toks) == 0.0
    assert R.chance_for(4, []) == 0.0


def _units(flags):
    return [{"scored": True, "equal": f} for f in flags]


def test_verdict_supported_needs_five_sixths_and_three_times_chance():
    v = R.verdict_of(_units([True] * 7), expected=1.0)
    assert v["verdict"] == "SUPPORTED" and v["scored"] == 7 and v["equal"] == 7
    # 6 of 6 equal with expected 2.0: 6 >= 3 * 2.0 holds exactly, so SUPPORTED.
    assert R.verdict_of(_units([True] * 6), expected=2.0)["verdict"] == "SUPPORTED"
    # 6 of 6 equal with expected 2.5: 6 < 7.5, so not 3x chance.
    assert R.verdict_of(_units([True] * 6), expected=2.5)["verdict"] == "INCONCLUSIVE"
    # 5 of 6 is exactly 5/6; 5 >= 3 * 0.5.
    assert R.verdict_of(_units([True] * 5 + [False]), expected=0.5)["verdict"] == "SUPPORTED"


def test_verdict_inconclusive_when_chance_is_too_high_for_five_sixths():
    v = R.verdict_of(_units([True] * 6), expected=5.0)
    assert v["verdict"] == "INCONCLUSIVE"
    assert "6 of 6" in v["reason"]


def test_verdict_contradicted_below_half():
    v = R.verdict_of(_units([True, False, False, False, True, False]), expected=0.5)
    assert v["verdict"] == "CONTRADICTED"
    assert v["fraction_equal"] == pytest.approx(2 / 6, abs=1e-4)


def test_verdict_inconclusive_below_six_scored_and_states_the_count():
    v = R.verdict_of(_units([True] * 5), expected=0.1)
    assert v["verdict"] == "INCONCLUSIVE"
    assert v["scored"] == 5
    assert "5 event(s) scored" in v["reason"]


def test_verdict_inconclusive_in_the_middle_band():
    # 4 of 6 is 67 percent: not 5/6, not below half.
    v = R.verdict_of(_units([True] * 4 + [False] * 2), expected=0.5)
    assert v["verdict"] == "INCONCLUSIVE"


# ---- score_units on a synthetic walk ------------------------------------------

def test_score_units_equal_differ_and_unmeasured_rows():
    # EVENTS index 0 (129): PIC block 4, (#4,#1,#4) right before -> scored, equal
    # EVENTS index 12 (138): PIC block 6, (#2,#1,#2) before -> scored, differs
    # EVENTS index 1 (137): PIC block 4 with no SETUP in its pre-window -> a unit, not scored
    # EVENTS index 4 (131): HEAD match -> out of scope
    # EVENTS index 18 (143): not-measured, (#2,#1,#2) before -> a prediction, not scored
    setups = {0: ((4, 1, 4), 0), 12: ((2, 1, 2), 0), 18: ((2, 1, 2), 0)}
    insts = _synthetic_walk(setups)
    match = _match_rows({0: ("picture", [("PIC1.DAX", 4), ("PIC2.DAX", 4)]),
                         1: ("picture", [("PIC1.DAX", 4)]),
                         12: ("picture", [("PIC1.DAX", 6)]),
                         4: ("picture", [("HEAD2.DAX", 8)]),
                         18: ("not-measured", [])})
    match["events"][18]["status"] = "ok"
    rows = R.check_match_rows(match)
    units, tokens = R.score_units(insts, rows)
    by = {u["plane2"]: u for u in units}
    assert by[129]["scored"] and by[129]["equal"] is True and by[129]["block"] == 4
    assert by[138]["scored"] and by[138]["equal"] is False and by[138]["block"] == 6
    assert not by[137]["scored"] and by[137]["reason"] == "no SETUP_MONSTER in the pre-window"
    assert by[131]["picture_class"] == "non-pic" and not by[131]["scored"]
    assert by[128]["picture_class"] == "no-picture" and not by[128]["scored"]
    assert by[143]["picture_class"] == "not-measured" and by[143]["setup_token"] == "#2"
    assert set(tokens) == {"#2", "#4"}


def test_predictions_only_for_unmeasured_events_with_a_literal_setup():
    # EVENTS index 18 (143) has (#2,#1,#2) before it; index 19 (147, first text) has (#7,#1,#7)
    # but its second text (index 20) is no-picture, so the value 147 is not a single unmeasured unit.
    setups = {18: ((2, 1, 2), 0), 19: ((7, 1, 7), 0)}
    insts = _synthetic_walk(setups)
    match = _match_rows({18: ("not-measured", []), 19: ("not-measured", [])})
    units, _ = R.score_units(insts, R.check_match_rows(match))
    preds = R.predictions_for(insts, units)
    by = {p["plane2"]: p for p in preds}
    assert by[143]["predicted_block_id"] == 2
    assert by[143]["status"].startswith("prediction for a later live check")
    assert 147 not in by


def test_setup_outside_the_fifteen_instruction_pre_window_is_not_used():
    # the SETUP sits 16 instructions before the event string: outside the pre-window
    seq = [_setup(0, 4, 1, 4)] + [_insn(0, "NOP") for _ in range(15)]
    seq += [_insn(0, "PRINTCLEAR", strings=[P.EVENTS[0]["text"]])]
    insts = _walk(seq)
    k = len(insts) - 1
    assert R.nearest_setup(insts, k) is None
    seq2 = [_setup(0, 4, 1, 4)] + [_insn(0, "NOP") for _ in range(14)]
    seq2 += [_insn(0, "PRINTCLEAR", strings=[P.EVENTS[0]["text"]])]
    insts2 = _walk(seq2)
    assert R.nearest_setup(insts2, len(insts2) - 1) == 0


def test_mismatched_match_rows_are_refused():
    match = _match_rows({})
    match["events"][0]["text"] = "SOMETHING ELSE."
    with pytest.raises(R.Refusal):
        R.check_match_rows(match)
    with pytest.raises(R.Refusal):
        R.check_match_rows({"schema": "wrong", "events": []})


def test_walk_setups_lists_distinct_first_operands_once():
    seq = [_setup(0, 4, 1, 4), _setup(0, 4, 1, 4), _setup(0, 6, 1, 6),
           {"offset": 0, "length": 4, "opcode_hex": "00", "mnemonic": "NOP",
            "operands": [], "count_operands": []}]
    assert R.walk_setups(_walk(seq)) == ["#4", "#6"]


def test_setup_census_names_the_event_that_follows():
    setups = {0: ((4, 1, 4), 0)}
    insts = _synthetic_walk(setups)
    census = R.setup_census(insts)
    assert len(census) == 1
    assert census[0]["insn"] == "SETUP_MONSTER(#4,#1,#4)"
    assert census[0]["op3_equals_op1"] is True
    assert census[0]["next_event_within_15"]["plane2"] == 129


# ---- output, refusals, outputs --------------------------------------------------

def test_output_must_sit_under_a_folder_named_data(tmp_path):
    src = tmp_path / "POOLRAD" / "ECL2.DAX"
    src.parent.mkdir()
    src.write_bytes(b"")
    with pytest.raises(R.Refusal):
        R.validate_out(src, tmp_path / "elsewhere")
    ok = R.validate_out(src, tmp_path / "data" / "out")
    assert ok.name == "out"


def test_cli_refuses_a_missing_match_json(tmp_path, capsys):
    dax = tmp_path / "data" / "ECL2.DAX"
    dax.parent.mkdir(parents=True)
    dax.write_bytes(b"")
    rc = R.main(["--dax", str(dax), "--match-json", str(tmp_path / "nope.json"),
                 "--out", str(tmp_path / "data" / "out")])
    assert rc == 2
    assert "match JSON not found" in capsys.readouterr().err


def test_render_md_and_json_carry_no_absolute_paths_and_keep_the_marks():
    doc = {"verdict": {"verdict": "INCONCLUSIVE", "reason": "x", "scored": 0, "equal": 0,
                       "differ": 0, "chance_expected": 0.0},
           "chance": {"K": 1, "K_literal_only": 1, "expected_equal_literal_only_sensitivity": 0.0},
           "units": [], "predictions": [], "setup_monster_census": [],
           "structure": {"setup_monster_count": 0, "op3_equals_op1_for_every_setup": True,
                         "setups_where_op3_differs": [], "setups_where_op2_differs": [],
                         "op2_is_hash1_count": 0},
           "not_claimed": ["a"], "not_established": ["b"]}
    md = R.render_md(doc)
    assert "playable: false" in md and "C:/" not in md and "G:/" not in md
    assert "## Predictions" in md


# ---- rule text is the same in the tool and the doc ---------------------------

def test_rule_text_in_the_doc_matches_the_tool():
    text = DOC.read_text(encoding="utf-8")
    assert R.RULE_TEXT in text
    assert "written before the first run" in text.lower() or "fixed before the run" in text.lower()
    assert "Status: HYPOTHESIS" in text and "playable: false" in text


# ---- real data (skipped when absent) ---------------------------------------------

@real
def test_real_rule_run_writes_outputs_and_keeps_the_marks(tmp_path):
    install = RETAIL / "POOLRAD" if (RETAIL / "POOLRAD" / "ECL2.DAX").is_file() else RETAIL
    out = tmp_path / "data" / "out"
    rc = R.main(["--install", str(install), "--ecl", "2", "--block", "20",
                 "--match-json", str(MATCH), "--out", str(out)])
    assert rc == 0
    doc = json.loads((out / R.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["accepted"] is False and doc["runtime_verified"] is False
    assert doc["hypothesis"]["verdict"] in ("SUPPORTED", "CONTRADICTED", "INCONCLUSIVE")
    assert doc["walk"]["instruction_count"] > 700
    # The recorded run (see docs/por-setup-monster-picture-rule.md): 7 scored, 7 equal.
    assert doc["verdict"]["scored"] == 7 and doc["verdict"]["equal"] == 7
    assert doc["chance"]["K"] == 7
    assert abs(doc["chance"]["expected_equal"] - 1.0) < 1e-6
    text = (out / R.JSON_NAME).read_text(encoding="utf-8") + (out / R.MD_NAME).read_text(encoding="utf-8")
    assert "C:\\" not in text and "C:/" not in text and "G:/" not in text
