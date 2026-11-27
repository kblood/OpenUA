"""Tests for tools/ecl_static_events.py (every plane-2 value of a GEO block, static text per rule).

The synthetic tests use a hand-written instruction stream (a stand-in for the decoded map
object, with vbase 0 so a target word equals its offset) and tiny observed-table JSON files
written to tmp_path. The one real-install test skips unless the retail POOLRAD folder and the
two observed-text tables under data/work/ are present.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import ecl_ongoto_map as M  # noqa: E402
import ecl_static_events as S  # noqa: E402
import por_observed_text_table as T  # noqa: E402

RETAIL = Path("G:/Games/Pool of Radiance/POOLRAD")
GEO2_TABLE = ROOT / "data/work/por-observed-text-table/observed-text-table.json"
GEO1_TABLE = ROOT / "data/work/por-observed-text-table-a1/observed-text-table-a1.json"


# ---- synthetic map object ----------------------------------------------------

def _inst(off, opcode, mnemonic, operands=()):
    return SimpleNamespace(offset=off, opcode=opcode, mnemonic=mnemonic,
                           operands=list(operands), length=2)


def _print(off, text):
    return _inst(off, M.OP_PRINT, "PRINT",
                 [{"por_decoded": {"status": "candidate", "candidate_text": text}}])


def _goto(off, target):
    return _inst(off, M.OP_GOTO, "GOTO", [{"word": target}])


def _exit(off):
    return _inst(off, M.OP_EXIT, "EXIT")


def _if(off):
    return _inst(off, M.OP_IF_EQ, "IF_EQ")


def synthetic_block():
    """Five ON_GOTO entries (vbase 0, so a word is an offset):
      entry 0 (0x010): PRINT HELLO                          -> HELLO under every rule
      entry 1 (0x020): EXIT                                 -> no text under every rule
      entry 2 (0x030): GOTO 0x010                           -> HELLO under every rule
      entry 3 (0x040): IF_EQ, guarded EXIT, PRINT AFTER     -> skip-exit and skip-all: AFTER;
                                                               run: EXIT, no text
      entry 4 (0x070): IF_EQ, guarded PRINT GUARDED, PRINT FALL
                                                            -> skip-exit and run: GUARDED;
                                                               skip-all: FALL
    """
    insts = [
        _print(0x010, "HELLO"),
        _exit(0x020),
        _goto(0x030, 0x010),
        _if(0x040), _exit(0x042), _print(0x044, "AFTER"),
        _if(0x070), _print(0x072, "GUARDED"), _print(0x074, "FALL"),
    ]
    chain = {"offset": 0x0F0, "chain": "direct", "entries": [0x010, 0x020, 0x030, 0x040, 0x070]}
    dec = {"insts": insts, "decoded_end": 0x080, "stop": SimpleNamespace(kind="test", offset=0x080)}
    return dec, chain


def _rules(dec, chain):
    return S.rule_maps(dec, chain, 0)


# ---- census and selector ------------------------------------------------------

def test_census_counts_nonzero_values_and_selector_masks_the_high_bit():
    plane = [0, 17, 128, 128, 149, 0, 17]
    census = T.census_of(plane)
    assert census == {17: 2, 128: 2, 149: 1}
    assert 128 & M.MASK == 0 and 149 & M.MASK == 21


def test_value_above_the_on_goto_range_is_unreachable():
    dec, chain = synthetic_block()
    rows = S.block_rows({9: 3, 0x80 | 2: 1}, {}, chain, _rules(dec, chain))
    by = {r["value"]: r for r in rows}
    # 9 is selector 9 >= N=5: no text under any rule
    assert by[9]["in_range"] is False
    assert set(by[9]["status"].values()) == {S.UNREACHABLE}
    # 130 masks to selector 2: in range (GOTO to HELLO)
    assert by[130]["selector"] == 2 and by[130]["in_range"] is True


def test_no_established_chain_makes_every_value_unreachable():
    rows = S.block_rows({17: 4, 128: 1}, {}, None, None)
    assert all(set(r["status"].values()) == {S.UNREACHABLE} for r in rows)
    assert all(r["in_range"] is False for r in rows)


# ---- static maps under the three branch rules ---------------------------------

def test_branch_rules_give_separate_texts_for_the_guarded_cases():
    dec, chain = synthetic_block()
    maps = _rules(dec, chain)
    text = {r: [maps[r][s]["walk"].get("text") for s in range(5)] for r in S.RULES}
    assert text["skip-exit"] == ["HELLO", None, "HELLO", "AFTER", "GUARDED"]
    assert text["run"] == ["HELLO", None, "HELLO", None, "GUARDED"]
    assert text["skip-all"] == ["HELLO", None, "HELLO", "AFTER", "FALL"]


def test_rule_maps_restores_the_module_branch_rule():
    dec, chain = synthetic_block()
    before = M.IF_RULE
    S.rule_maps(dec, chain, 0)
    assert M.IF_RULE == before


# ---- classify -----------------------------------------------------------------

def test_classify_covers_every_status():
    single = {"class": "single", "strings": ["PICK THE LOCK."]}
    conflict = {"class": "conflict", "strings": ["A", "B"]}
    none_yet = {"class": "no-ok-cell", "strings": []}
    assert S.classify(single, "pick the  lock.", True) == S.MATCH
    assert S.classify(single, "OPEN THE DOOR.", True) == S.MISMATCH
    assert S.classify(none_yet, "OPEN THE DOOR.", True) == S.STATIC_ONLY
    assert S.classify(None, "OPEN THE DOOR.", True) == S.STATIC_ONLY
    assert S.classify(single, None, True) == S.NO_TEXT
    assert S.classify(conflict, "A", True) == S.CONFLICT
    assert S.classify(single, "PICK THE LOCK.", False) == S.UNREACHABLE


def test_match_compares_the_first_40_characters_only():
    long = "X" * 40
    assert S.classify({"class": "single", "strings": [long + " TAIL"]}, long + " OTHER", True) == S.MATCH


# ---- observed loader ------------------------------------------------------------

def _geo2_json(values):
    return {"blocks": {"GEO2.DAX/20": {"values": values}}}


def test_load_observed_counts_distinct_doc_strings_and_classifies(tmp_path):
    values = [
        {"value": 17, "status": "specific", "ok_cells": 1,
         "doc_rule": {"strings": ["ONE."]}, "strings": [{"text": "ONE."}]},
        {"value": 147, "status": "specific", "ok_cells": 1,
         "doc_rule": {"strings": ["A.", "B."]}, "strings": [{"text": "A."}, {"text": "B."}]},
        {"value": 149, "status": "generic-only", "ok_cells": 13,
         "doc_rule": {"strings": []}, "strings": []},
        {"value": 140, "status": "no-ok-cell", "ok_cells": 0,
         "doc_rule": {"strings": []}, "strings": []},
    ]
    g2 = tmp_path / "g2.json"
    g2.write_text(json.dumps(_geo2_json(values)), encoding="utf-8")
    obs = S.load_observed(g2, None)[(2, 20)]
    assert obs[17]["class"] == "single" and obs[17]["strings"] == ["ONE."]
    assert obs[147]["class"] == "conflict" and len(obs[147]["strings"]) == 2
    assert obs[149]["class"] == "generic-only"
    assert obs[140]["class"] == "no-ok-cell"


def test_load_observed_geo1_counts_strings_not_the_conflict_flag(tmp_path):
    geo1 = {"geo": {"block": 18},
            "values": [
                {"value": 128, "status": "own-specific", "conflict": False, "ok_walks": 4,
                 "strings": [{"text": "P."}, {"text": "Q."}, {"text": "R."}, {"text": "S."}]},
                {"value": 3, "status": "own-specific", "conflict": False, "ok_walks": 1,
                 "strings": [{"text": "DOOR."}]},
                {"value": 1, "status": "own-no-text", "conflict": False, "ok_walks": 1,
                 "strings": []},
            ]}
    p = tmp_path / "g1.json"
    p.write_text(json.dumps(geo1), encoding="utf-8")
    obs = S.load_observed(None, p)[(1, 18)]
    assert obs[128]["class"] == "conflict"
    assert obs[3]["class"] == "single"
    assert obs[1]["class"] == "own-no-text"


# ---- rows, summary and the ambiguity breakdown ---------------------------------

def _obs_single(text):
    return {"class": "single", "strings": [text], "literal_strings": [text],
            "table_status": "specific", "ok_cells": 1}


def test_rows_status_per_rule_and_ambiguity():
    dec, chain = synthetic_block()
    census = {3: 5, 4: 2, 2: 1, 9: 7}
    obs = {3: _obs_single("AFTER"), 4: _obs_single("GUARDED")}
    rows = {r["value"]: r for r in S.block_rows(census, obs, chain, _rules(dec, chain))}
    # value 3 (entry 3): observed AFTER matches skip-exit and skip-all; run has no text
    assert rows[3]["status"] == {"skip-exit": S.MATCH, "run": S.NO_TEXT, "skip-all": S.MATCH}
    assert rows[3]["ambiguous"] is True
    # value 4 (entry 4): observed GUARDED matches skip-exit only; skip-all says FALL
    assert rows[4]["status"] == {"skip-exit": S.MATCH, "run": S.MATCH, "skip-all": S.MISMATCH}
    # value 2 (entry 2): HELLO under all rules, no observation -> STATIC-ONLY, not ambiguous
    assert rows[2]["status"] == {r: S.STATIC_ONLY for r in S.RULES}
    assert rows[2]["ambiguous"] is False


def test_summary_counts_hookable_cells_and_pair_breakdown():
    dec, chain = synthetic_block()
    census = {3: 5, 4: 2, 2: 1, 9: 7}
    obs = {3: _obs_single("AFTER"), 4: _obs_single("GUARDED")}
    rows = S.block_rows(census, obs, chain, _rules(dec, chain))
    block = {"geo": "GEO2.DAX/20", "rows": rows}
    doc = S.summarise([block])
    t = doc["per_rule"]["skip-exit"]["GEO2.DAX/20"]
    assert t["values"][S.MATCH] == 2 and t["cells"][S.MATCH] == 7
    assert t["static_only_values"] == [2]
    assert t["hookable_cells"] == 7 + 1          # two matches (5 + 2) and static-only 2 (1)
    t_all = doc["per_rule"]["skip-all"]["GEO2.DAX/20"]
    assert t_all["values"][S.MISMATCH] == 1 and t_all["cells"][S.MISMATCH] == 2
    amb = doc["ambiguous"]["GEO2.DAX/20"]
    # 3 differs between skip-exit and run (AFTER vs none); 4 differs between skip-exit and skip-all
    assert 3 in amb["by_pair"]["skip-exit vs run"]["values"]
    assert 4 in amb["by_pair"]["skip-exit vs skip-all"]["values"]
    assert 2 not in amb["by_pair"]["skip-exit vs skip-all"]["values"]


def test_out_folder_must_have_a_data_folder(tmp_path):
    with pytest.raises(M.ToolError):
        M.check_out(tmp_path / "not-under-data", None)


# ---- real install (skips without it) -------------------------------------------

REAL = pytest.mark.skipif(not (RETAIL.is_dir() and GEO2_TABLE.is_file() and GEO1_TABLE.is_file()),
                          reason="needs the retail POOLRAD folder and the two observed-text tables")


@REAL
def test_real_install_headline_counts_and_the_four_mismatches():
    doc = S.build(RETAIL, GEO2_TABLE, GEO1_TABLE)
    b2 = next(b for b in doc["blocks"] if b["geo"] == "GEO2.DAX/20")
    b1 = next(b for b in doc["blocks"] if b["geo"] == "GEO1.DAX/18")
    assert (b2["nonzero_cells"], b2["distinct_values"]) == (158, 22)
    assert (b1["nonzero_cells"], b1["distinct_values"]) == (179, 12)
    # the 18 single-string GEO2 values hook 141 cells
    assert len(doc["summary"]["observed_single"]["GEO2.DAX/20"]["values"]) == 18
    assert doc["summary"]["observed_single"]["GEO2.DAX/20"]["cells"] == 141
    # skip-exit (decisive): 14 match, 4 mismatch, 131/133/138/144
    t = doc["summary"]["per_rule"]["skip-exit"]["GEO2.DAX/20"]
    assert (t["scored_matches"], t["scored_mismatches"]) == (14, 4)
    mism = sorted(r["value"] for r in b2["rows"] if r["status"]["skip-exit"] == S.MISMATCH)
    assert mism == [131, 133, 138, 144]
    # skip-all: those four become matches, 128 and 146 lose their text
    t_all = doc["summary"]["per_rule"]["skip-all"]["GEO2.DAX/20"]
    assert t_all["scored_mismatches"] == 0
    assert t_all["values"][S.NO_TEXT] == 2
    # 149 is above the 21-entry ON_GOTO range
    r149 = next(r for r in b2["rows"] if r["value"] == 149)
    assert set(r149["status"].values()) == {S.UNREACHABLE}
    # static-only under the decisive rule: 140 and 143 (3 cells)
    assert sorted(t["static_only_values"]) == [140, 143]
    assert t["static_only_cells"] == 3
    # strict rule (all three branch rules agree on a text): no static-only value survives
    assert doc["summary"]["ambiguous"]["GEO2.DAX/20"]["all_rules_agree_static_only"]["values"] == []
    assert doc["summary"]["ambiguous"]["GEO1.DAX/18"]["all_rules_agree_static_only"]["values"] == []
