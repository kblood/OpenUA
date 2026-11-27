"""Tests for tools/por_event_id_order_test.py (rule O, pre-registered, playable: false).

Synthetic fixtures run everywhere: a hand-built R output and a hand-built T9.4-shaped match JSON
(the 22 event rows of the T9.3 table) stand in for the real files. The verdict branches, the
concordance and the exact permutation p are exercised directly. The real-data test runs the tool
on the recorded R JSON and T9.4 JSON when they exist AND the retail ECL2.DAX is present
(OPENUA_POR_INSTALL, default G:/Games/Pool of Radiance); it skips otherwise. Nothing is written
outside tmp_path, and the retail install is only checked for presence, never read.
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
import por_event_id_order_test as O  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
DOC = REPO / "docs" / "por-event-id-order-test.md"
R_JSON = REPO / "data" / "work" / "por-setup-monster-picture-rule" / "por_setup_monster_picture_rule.json"
MATCH = REPO / "data" / "work" / "por-event-picture-match" / "por_event_picture_match.json"
RETAIL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
RETAIL_READY = (RETAIL / "POOLRAD" / "ECL2.DAX").is_file() or (RETAIL / "ECL2.DAX").is_file()
real = pytest.mark.skipif(not (RETAIL_READY and R_JSON.is_file() and MATCH.is_file()),
                          reason="needs the retail ECL2.DAX (OPENUA_POR_INSTALL) and the R and "
                                 "T9.4 JSON under data/work")

MSHA = "m" * 64
RSHA = "r" * 64
HSHA = "h" * 64


# ---- synthetic inputs -------------------------------------------------------------

def _pos_unit(p, block, pos):
    """A minimal rule-R unit (the fields the tool reads), scored."""
    return {"plane2": p, "role": "dark", "block": block, "picture_class": "pic", "setup_offset": pos,
            "setup_distance": 2, "scored": True, "reason": None}


def _excluded_unit(p, cls="no-picture", reason="live shot shows no picture (nothing to match)"):
    return {"plane2": p, "role": "white", "block": None, "picture_class": cls, "setup_offset": None,
            "setup_distance": None, "scored": False, "reason": reason}


def _r_doc(units, match_sha=MSHA):
    return {"schema": R.SCHEMA, "schema_version": R.SCHEMA_VERSION,
            "match_json": {"sha256": match_sha}, "units": units}


def _row(n, picture_status="no-picture", matched=(), nearest=None, status="ok"):
    ev = P.EVENTS[n]
    return {"index": n, "plane2": ev["plane2"][0], "text": ev["text"], "status": status,
            "picture_status": picture_status,
            "matched": [{"file": f, "block_id": b} for f, b in matched],
            "nearest": nearest}


def _near(offset, distance=2, mnemonic="SETUP_MONSTER", side="before"):
    return {"offset": offset, "distance": distance, "mnemonic": mnemonic, "side": side,
            "literal": None}


def _match(picked=None):
    """A T9.4-shaped match: all 22 rows; picked maps index -> row overrides."""
    picked = picked or {}
    rows = []
    for n in range(len(P.EVENTS)):
        rows.append(_row(n, **picked[n]) if n in picked else _row(n))
    return {"schema": O.MATCH_SCHEMA, "schema_version": 1, "events": rows}


def _in_sample_fixture():
    """Four in-sample blocks in the order of the real R table (4, 6, 0, 31), plus excluded units.

    Indices: 0 = 129 (block 4, SETUP 1316), 12 = 138 (block 6, SETUP 4378),
    15 = 134 (block 0, SETUP 3023), 21 = 148 (block 31, SETUP 6002).
    """
    picked = {
        0: {"picture_status": "picture", "matched": [("PIC1.DAX", 4)], "nearest": _near(1316)},
        12: {"picture_status": "picture", "matched": [("PIC1.DAX", 6)], "nearest": _near(4378)},
        15: {"picture_status": "picture", "matched": [("PIC2.DAX", 0)], "nearest": _near(3023, 3)},
        21: {"picture_status": "picture", "matched": [("PIC5.DAX", 31)], "nearest": _near(6002, 1)},
    }
    units = [_pos_unit(129, 4, 1316), _pos_unit(138, 6, 4378), _pos_unit(134, 0, 3023),
             _pos_unit(148, 31, 6002), _excluded_unit(128), _excluded_unit(130, "conflict",
                                                                          "two PIC block ids")]
    return _r_doc(units), _match(picked)


def _held_out_match(blocks_by_index):
    """blocks_by_index maps an event index to (block, SETUP offset): a PIC match with that
    SETUP as the nearest preceding instruction."""
    picked = {n: {"picture_status": "picture", "matched": [("PIC%d.DAX" % (b % 9 + 1), b)],
                  "nearest": _near(off)}
              for n, (b, off) in blocks_by_index.items()}
    return _match(picked)


# Five held-out events, in plane-2 order (128, 131, 132, 133, 135), with blocks and SETUP offsets
# that put the blocks in the same order by pos as by id (a perfect concordance).
PERFECT_FIVE = {3: (7, 100), 4: (8, 200), 5: (9, 300), 6: (10, 400), 7: (11, 500)}


def _unit(p, pos):
    return {"block": p, "pos": pos, "id": p, "plane2_values": [p]}


def _run(r_doc, match, held=None, held_sha=HSHA):
    return O.run(r_doc, "por_setup_monster_picture_rule.json", RSHA, match,
                 "por_event_picture_match.json", MSHA,
                 held, "held.json" if held is not None else None,
                 held_sha if held is not None else None)


# ---- concordance and exact p ----------------------------------------------------------

def test_concordance_perfect_order_over_four_blocks():
    units = [_unit(10, 1), _unit(20, 2), _unit(30, 3), _unit(40, 4)]
    s = O.concordance(units)
    assert (s["pairs"], s["concordant"], s["discordant"]) == (6, 6, 0)
    assert s["c"] == 1.0
    assert s["p"] == pytest.approx(1 / 24, abs=1e-6)


def test_concordance_one_adjacent_swap_over_five_blocks_gives_nine_of_ten_and_p_five_over_120():
    # pos order 1..5; ids 1,2,3,5,4: one discordant pair out of 10.
    units = [{"block": b, "pos": pos, "id": i, "plane2_values": [i]}
             for b, (pos, i) in enumerate([(1, 1), (2, 2), (3, 3), (4, 5), (5, 4)])]
    s = O.concordance(units)
    assert (s["concordant"], s["discordant"]) == (9, 1)
    assert s["c"] == 0.9
    assert s["p"] == pytest.approx(5 / 120, abs=1e-6)


def test_perfect_five_block_order_has_p_one_over_120():
    units = [{"block": b, "pos": b, "id": b, "plane2_values": [b]} for b in range(5)]
    s = O.concordance(units)
    assert s["c"] == 1.0
    assert s["p"] == pytest.approx(1 / 120, abs=1e-6)


def test_reversed_order_has_concordance_zero():
    units = [{"block": b, "pos": b, "id": 10 - b, "plane2_values": [10 - b]} for b in range(5)]
    s = O.concordance(units)
    assert s["c"] == 0.0
    assert s["p"] == pytest.approx(1.0, abs=1e-6)


def test_tied_positions_count_as_discordant_and_leave_p_undefined():
    units = [{"block": 1, "pos": 100, "id": 1, "plane2_values": [1]},
             {"block": 2, "pos": 100, "id": 2, "plane2_values": [2]}]
    s = O.concordance(units)
    assert (s["concordant"], s["discordant"], s["pos_ties"]) == (0, 1, 1)
    assert s["p"] is None


def test_empty_and_single_block_have_no_pairs():
    assert O.concordance([])["c"] is None
    s = O.concordance([_unit(5, 9)])
    assert s["c"] is None and s["p"] is None


# ---- verdict (section 4) ----------------------------------------------------------------

def test_verdict_is_inconclusive_below_five_held_out_even_when_perfect():
    assert O.verdict_of(0, None, None)[0] == "INCONCLUSIVE"
    assert O.verdict_of(4, 1.0, 1 / 120)[0] == "INCONCLUSIVE"


def test_pass_needs_h_at_least_five_c_at_least_point_nine_and_p_at_most_point_oh_five():
    assert O.verdict_of(5, 1.0, 1 / 120)[0] == "PASS"
    # 9 of 10 concordant with p = 5/120 = 0.0417: exactly on both boundaries.
    assert O.verdict_of(5, 0.9, 5 / 120)[0] == "PASS"
    # c high but p above 0.05: not a PASS.
    assert O.verdict_of(6, 0.95, 0.2)[0] == "INCONCLUSIVE"
    # c just below 0.9: not a PASS.
    assert O.verdict_of(5, 0.8, 0.01)[0] == "INCONCLUSIVE"


def test_fail_is_below_half_with_five_or_more_held_out():
    assert O.verdict_of(5, 0.0, 1.0)[0] == "FAIL"
    assert O.verdict_of(5, 0.4, 0.5)[0] == "FAIL"


def test_middle_band_is_inconclusive():
    assert O.verdict_of(5, 0.5, 0.5)[0] == "INCONCLUSIVE"
    assert O.verdict_of(8, 0.7, 0.3)[0] == "INCONCLUSIVE"


# ---- in-sample units ---------------------------------------------------------------------

def test_block_units_take_min_setup_offset_and_min_plane2_per_block():
    r_doc, _ = _in_sample_fixture()
    events, excluded = O.in_sample_events(r_doc["units"])
    blocks = {u["block"]: u for u in O.block_units(events + [
        {"plane2": 137, "block": 4, "pos": 4255, "role": "dark"},
        {"plane2": 141, "block": 4, "pos": 4691, "role": "dark"},
        {"plane2": 142, "block": 6, "pos": 4774, "role": "cyan"}])}
    assert blocks[4]["pos"] == 1316 and blocks[4]["id"] == 129
    assert blocks[6]["pos"] == 4378 and blocks[6]["id"] == 138
    assert sorted(blocks) == [0, 4, 6, 31]
    assert [x["plane2"] for x in excluded] == [128, 130]


def test_in_sample_order_of_the_real_table_is_concordant_and_not_a_pass():
    r_doc, match = _in_sample_fixture()
    doc = _run(r_doc, match)
    assert doc["in_sample"]["stats"]["blocks"] == 4
    assert doc["in_sample"]["stats"]["c"] == 1.0
    assert doc["in_sample"]["stats"]["p"] == pytest.approx(1 / 24, abs=1e-6)
    assert doc["held_out"]["h"] == 0
    assert doc["verdict"]["verdict"] == "INCONCLUSIVE"


# ---- held-out units ----------------------------------------------------------------------

def test_held_out_excludes_named_blocks_head_and_missing_setup():
    named = _held_out_match({3: (2, 50)})  # block 2 is named: not held-out
    events, excluded = O.held_out_events(R.check_match_rows(named))
    assert events == []
    assert any("named block" in x["reason"] for x in excluded)

    head = _match({3: {"picture_status": "picture", "matched": [("HEAD2.DAX", 8)],
                       "nearest": _near(50)}})
    assert O.held_out_events(R.check_match_rows(head))[0] == []

    no_setup = _match({3: {"picture_status": "picture", "matched": [("PIC1.DAX", 7)],
                           "nearest": _near(50, mnemonic="PICTURE")}})
    events, excluded = O.held_out_events(R.check_match_rows(no_setup))
    assert events == []
    assert any("SETUP_MONSTER" in x["reason"] for x in excluded)


def test_held_out_counts_distinct_blocks_not_events():
    # Two events on block 7 are one held-out block.
    m = _held_out_match({3: (7, 100), 4: (7, 120)})
    events, _ = O.held_out_events(R.check_match_rows(m))
    units = O.block_units(events)
    assert len(units) == 1 and units[0]["block"] == 7 and units[0]["pos"] == 100


def test_held_out_pre_window_limit_is_applied():
    far = _match({3: {"picture_status": "picture", "matched": [("PIC1.DAX", 7)],
                      "nearest": _near(50, distance=16)}})
    assert O.held_out_events(R.check_match_rows(far))[0] == []


# ---- end to end on synthetic data ------------------------------------------------------

def test_run_with_five_perfectly_ordered_held_out_blocks_is_pass():
    r_doc, match = _in_sample_fixture()
    held = _held_out_match(PERFECT_FIVE)
    doc = _run(r_doc, match, held)
    assert doc["held_out"]["h"] == 5
    assert doc["held_out"]["stats"]["c"] == 1.0
    assert doc["verdict"]["verdict"] == "PASS"
    assert doc["playable"] is False and doc["tier_c"] == "not-run"


def test_run_with_five_reversed_held_out_blocks_is_fail():
    r_doc, match = _in_sample_fixture()
    reversed_pos = {n: (b, 600 - off) for n, (b, off) in PERFECT_FIVE.items()}
    doc = _run(r_doc, match, _held_out_match(reversed_pos))
    assert doc["held_out"]["stats"]["c"] == 0.0
    assert doc["verdict"]["verdict"] == "FAIL"


def test_run_without_held_out_json_is_inconclusive_with_h_zero():
    r_doc, match = _in_sample_fixture()
    doc = _run(r_doc, match, None)
    assert doc["inputs"]["held_out_json"] is None
    assert doc["verdict"]["h"] == 0 and doc["verdict"]["verdict"] == "INCONCLUSIVE"
    assert "h = 0" in doc["verdict"]["reason"]


# ---- refusals ----------------------------------------------------------------------------

def test_r_json_with_the_wrong_schema_is_refused():
    r_doc, _ = _in_sample_fixture()
    r_doc["schema"] = "something-else"
    with pytest.raises(O.Refusal):
        O.check_r_doc(r_doc, MSHA)


def test_r_json_missing_a_unit_field_is_refused():
    r_doc, _ = _in_sample_fixture()
    del r_doc["units"][0]["setup_offset"]
    with pytest.raises(O.Refusal, match="required field"):
        O.check_r_doc(r_doc, MSHA)


def test_r_json_built_from_another_match_is_refused():
    r_doc, _ = _in_sample_fixture()
    with pytest.raises(O.Refusal, match="SHA-256 differs"):
        O.check_r_doc(r_doc, "x" * 64)


def test_r_unit_that_disagrees_with_the_match_json_is_refused():
    r_doc, match = _in_sample_fixture()
    r_doc["units"][0]["setup_offset"] = 9999  # R says 9999, the match JSON says 1316
    with pytest.raises(O.Refusal, match="disagrees with the match JSON"):
        _run(r_doc, match)


def test_mismatched_match_rows_are_refused():
    r_doc, match = _in_sample_fixture()
    match["events"][0]["plane2"] = 1
    with pytest.raises(O.Refusal):
        _run(r_doc, match)


def test_output_must_sit_under_a_folder_named_data(tmp_path):
    with pytest.raises(O.Refusal, match="folder named data"):
        O.validate_out(tmp_path / "src", tmp_path / "out")
    assert O.validate_out(tmp_path / "src", tmp_path / "data" / "out").name == "out"


def test_cli_refuses_missing_inputs_with_exit_two(tmp_path, capsys):
    src = tmp_path / "src"
    rc = O.main(["--setup-rule-json", str(src / "nope.json"),
                 "--match-json", str(src / "nope2.json"),
                 "--out", str(tmp_path / "data" / "o")])
    assert rc == 2
    assert "not found" in capsys.readouterr().err


# ---- outputs -----------------------------------------------------------------------------

def test_markdown_and_json_carry_no_absolute_paths_and_keep_the_marks(tmp_path):
    r_doc, match = _in_sample_fixture()
    doc = _run(r_doc, match, _held_out_match(PERFECT_FIVE))
    text = O.render_md(doc)
    blob = json.dumps(doc, sort_keys=True)
    for s in (text, blob):
        assert str(tmp_path) not in s
        assert "playable: false" in s or "\"playable\": false" in s
        assert str(REPO) not in s
    assert "Verdict on rule O: PASS" in text
    assert doc["status"] == "pre-registered test"
    assert doc["tier_c"] == "not-run"


def test_cli_writes_both_outputs_under_data(tmp_path):
    r_path = tmp_path / "src" / "r.json"
    m_path = tmp_path / "src" / "m.json"
    r_path.parent.mkdir()
    r_doc, match = _in_sample_fixture()
    r_doc["match_json"]["sha256"] = O.load_json(_write(m_path, match), "m")[1]
    r_path.write_text(json.dumps(r_doc), encoding="utf-8")
    out = tmp_path / "data" / "o"
    rc = O.main(["--setup-rule-json", str(r_path), "--match-json", str(m_path), "--out", str(out)])
    assert rc == 0
    assert (out / O.JSON_NAME).is_file() and (out / O.MD_NAME).is_file()
    written = json.loads((out / O.JSON_NAME).read_text(encoding="utf-8"))
    assert written["verdict"]["verdict"] == "INCONCLUSIVE"


def _write(path, obj):
    path.write_text(json.dumps(obj), encoding="utf-8")
    return path


def test_the_test_doc_states_the_status_line_and_the_verdict_rule():
    if not DOC.is_file():
        pytest.skip("docs/por-event-id-order-test.md not written yet")
    text = DOC.read_text(encoding="utf-8")
    assert "playable: false" in text and "tier_c: not-run" in text
    assert "h >= 5" in text and "0.9" in text and "0.05" in text


def test_prereg_points_at_the_tool_once_implemented():
    prereg = (REPO / "docs" / "por-event-id-prereg.md").read_text(encoding="utf-8")
    assert "tools/por_event_id_order_test.py" in prereg


# ---- real data ---------------------------------------------------------------------------

@real
def test_real_rule_o_run_reports_the_pre_registered_inconclusive_verdict(tmp_path):
    out = tmp_path / "data" / "por-event-id-order"
    rc = O.main(["--setup-rule-json", str(R_JSON), "--match-json", str(MATCH), "--out", str(out)])
    assert rc == 0
    doc = json.loads((out / O.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["tier_c"] == "not-run"
    assert [u["block"] for u in doc["in_sample"]["units"]] == [0, 4, 6, 31]
    assert doc["in_sample"]["stats"]["c"] == 1.0
    assert doc["held_out"]["h"] == 0
    assert doc["verdict"]["verdict"] == "INCONCLUSIVE"
