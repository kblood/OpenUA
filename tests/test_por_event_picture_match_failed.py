"""Checks for tools/por_event_picture_match_failed.py (hypothesis Q on FAILED records, T9.6).

Synthetic tests build their own records, rows and instruction dicts; nothing is read from disk
except a small events.json written under tmp_path. The real-data test reads the retail install and
one event-probe run folder, read only, and skips when either is absent.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import por_ceiling_walked as cw  # noqa: E402
import por_event_picture_match as M  # noqa: E402
import por_event_prelude_compare as P  # noqa: E402
import por_event_picture_match_failed as F  # noqa: E402
import por_view_geo_correlate as pvg  # noqa: E402

INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL") or "G:/Games/Pool of Radiance/POOLRAD")
RUNS = ROOT / "data" / "work" / "por-text"
REAL = INSTALL.is_dir() and (RUNS / "ev-reload1" / "events.json").is_file()


def _shot(digest: str | None, screen: str, family: str = "PIC", block: int = 2, decoded: bool = True,
          stale=None, toc: int = 0) -> dict:
    best = None
    if digest is not None:
        best = {"file": "%s1.DAX" % family, "family": family, "block_id": block, "toc_index": toc,
                "frame": 0, "digest": digest, "match": True, "agree": 1.0, "identity": 0.5,
                "w": 30, "h": 20, "anchor": [24, 24], "targets": 4, "sources": 4, "bijective": True}
    return {"decoded": decoded, "error": None if decoded else "bad", "screen_sha": screen,
            "judge": {"best": best, "anchor_search": "origin", "matches": 1 if best else 0,
                      "identical": [], "margin": None},
            "file": "shots/x.png", "stale": stale}


def _rec(index: int, p2: int, after: dict | None, target: bool = False) -> dict:
    return {"index": index, "plane2": p2, "shots": {} if after is None else {"after": after},
            "target": target, "stale": None, "run": "r", "reason": None}


# ---------------------------------------------------------------------------
# Plane 2 from the GEO block (decode_gen1_geo), cross-checked with ceiling-walked
# ---------------------------------------------------------------------------

def test_plane2_matches_the_ceiling_reader_cell_for_cell(monkeypatch, tmp_path):
    raw = bytearray(1026)
    raw[0:2] = (1024).to_bytes(2, "little")
    raw[2 + 512 + 2 * 16 + 3] = 143          # plane 2, cell (3, 2)
    raw[2 + 512 + 15 * 16 + 15] = 129        # plane 2, cell (15, 15)
    raw = bytes(raw)
    monkeypatch.setattr(pvg, "load_geo_block", lambda install, block: (raw, []))
    geo: dict = {}
    p2 = F.geo_planes(tmp_path, "GEO2.DAX/20", geo)
    assert len(p2) == 256
    assert p2[2 * 16 + 3] == 143 and p2[15 * 16 + 15] == 129
    assert cw.plane2_of(raw[2:], 3, 2) == 143
    # the cache is per block: a second call does not re-read
    monkeypatch.setattr(pvg, "load_geo_block", lambda *a: (_ for _ in ()).throw(AssertionError("reread")))
    assert F.geo_planes(tmp_path, "GEO2.DAX/20", geo) is p2


def test_gen1_size_field_is_checked(monkeypatch, tmp_path):
    raw = bytes(2) + bytes(1024)              # size field 0, not 1024
    monkeypatch.setattr(pvg, "load_geo_block", lambda install, block: (raw, []))
    with pytest.raises(F.Refusal):
        F.geo_planes(tmp_path, "GEO2.DAX/20", {})


# ---------------------------------------------------------------------------
# Record selection
# ---------------------------------------------------------------------------

def test_only_failed_records_with_the_listed_reasons_are_targets(monkeypatch, tmp_path):
    raw = bytes([0, 4]) + bytes(1024)
    monkeypatch.setattr(pvg, "load_geo_block", lambda install, block: (raw, []))
    png = {"file": "shots/cell001-after.png", "sha256": "0" * 64}
    recs = [
        {"index": 1, "block": "GEO2.DAX/20", "x": 0, "y": 0, "status": "failed", "reason": "abnormal-stuck",
         "note": "plane2=0", "after": {"png": png}},
        {"index": 2, "block": "GEO2.DAX/20", "x": 1, "y": 0, "status": "failed", "reason": "undecodable-after",
         "note": None, "after": {"png": None}},
        {"index": 3, "block": "GEO2.DAX/20", "x": 2, "y": 0, "status": "failed", "reason": "approach-readback",
         "note": None, "after": None},
        {"index": 4, "block": "GEO2.DAX/20", "x": 3, "y": 0, "status": "failed", "reason": "some-other",
         "note": None, "after": {"png": png}},
        {"index": 5, "block": "GEO2.DAX/20", "x": 4, "y": 0, "status": "ok", "reason": None,
         "note": None, "after": {"png": png}},
        {"index": 6, "block": "GEO2.DAX/20", "x": 5, "y": 0, "status": "not-run",
         "reason": "max-ram-dumps", "note": None, "after": None},
    ]
    run = tmp_path / "ev-synth"
    run.mkdir()
    doc = {"schema": cw.EVENTS_SCHEMA, "install": "POOLRAD", "records": recs}
    (run / "events.json").write_text(json.dumps(doc), encoding="utf-8")
    out = F.load_records(run, tmp_path, {})
    target = {r["index"]: r["target"] for r in out}
    assert target == {1: True, 2: True, 3: True, 4: False, 5: False, 6: False}
    by = {r["index"]: r for r in out}
    assert by[1]["after_png"] is not None and by[2]["after_png"] is None
    assert by[1]["plane2"] == 0 and by[1]["note_plane2"] == 0


# ---------------------------------------------------------------------------
# Stale rule
# ---------------------------------------------------------------------------

def test_picture_repeated_from_a_different_earlier_value_is_stale():
    recs = [_rec(1, 130, _shot("dA", "s1")), _rec(2, 143, _shot("dA", "s2"), True)]
    F.mark_stale(recs)
    st = recs[1]["stale"]
    assert (st["of_index"], st["of_plane2"], st["records_back"]) == (1, 130, 1)
    assert st["same_picture"] is True and st["same_screen"] is False
    assert recs[0]["stale"] is None


def test_picture_from_two_records_back_is_a_repeat_not_stale():
    # the rule is the decodable shot JUST BEFORE; an earlier repeat is reported, not excluded
    recs = [_rec(1, 130, _shot("dA", "s1")), _rec(2, 131, _shot("dX", "s2")),
            _rec(3, 143, _shot("dA", "s3"), True)]
    F.mark_stale(recs)
    assert recs[2]["stale"] is None
    assert recs[2]["repeat_of"] == [{"of_index": 1, "of_plane2": 130, "records_back": 2}]
    assert recs[1]["repeat_of"] == []


def test_a_repeat_of_the_same_value_is_not_reported():
    recs = [_rec(1, 143, _shot("dA", "s1")), _rec(2, 131, _shot("dX", "s2")),
            _rec(3, 143, _shot("dA", "s3"), True)]
    F.mark_stale(recs)
    assert recs[2]["repeat_of"] == [] and recs[2]["stale"] is None


def test_identical_screen_from_a_different_earlier_value_is_stale():
    recs = [_rec(1, 128, _shot("dA", "same")), _rec(2, 143, _shot("dB", "same"), True)]
    F.mark_stale(recs)
    assert recs[1]["stale"]["same_screen"] is True and recs[1]["stale"]["same_picture"] is False


def test_same_value_or_different_picture_is_not_stale():
    same_value = [_rec(1, 143, _shot("dA", "s1")), _rec(2, 143, _shot("dA", "s1"), True)]
    F.mark_stale(same_value)
    assert same_value[1]["stale"] is None
    fresh = [_rec(1, 130, _shot("dA", "s1")), _rec(2, 143, _shot("dB", "s2"), True)]
    F.mark_stale(fresh)
    assert fresh[1]["stale"] is None


def test_undecodable_earlier_shot_gives_no_stale_context():
    recs = [_rec(1, 130, _shot(None, "x", decoded=False)), _rec(2, 143, _shot("dA", "x"), True)]
    F.mark_stale(recs)
    assert recs[1]["stale"] is None


# ---------------------------------------------------------------------------
# Per-value status
# ---------------------------------------------------------------------------

def _row(decoded=True, digest="dA", family="PIC", block=2, stale=None) -> dict:
    best = None
    if digest is not None and decoded:
        best = {"digest": digest}
    return {"decoded": decoded, "best": best, "stale": stale, "family": family if best else None,
            "block_id": block if best else None, "repeat_of": []}


def test_value_status_covers_each_case():
    assert F.value_status([]) == "no-shot"
    assert F.value_status([_row(decoded=False, digest=None)]) == "undecodable"
    assert F.value_status([_row(digest=None)]) == "no-picture"
    assert F.value_status([_row(block=2)]) == "picture"
    assert F.value_status([_row(block=2), _row(block=2, digest="dB")]) == "picture"
    assert F.value_status([_row(block=2), _row(block=4)]) == "picture-conflict"
    assert F.value_status([_row(family="HEAD", block=8)]) == "non-pic-only"
    assert F.value_status([_row(block=2, stale={"of_index": 1})]) == "stale-only"


def test_stale_pictures_do_not_count_toward_a_picture():
    rows = [_row(block=2, stale={"of_index": 1}), _row(block=4)]
    assert F.value_status(rows) == "picture"
    assert F.pic_block_ids(rows) == [4]


# ---------------------------------------------------------------------------
# Prediction verdict (143 -> PIC block 2)
# ---------------------------------------------------------------------------

def test_prediction_confirmed_when_usable_pic_matches_are_block_two():
    rows = [dict(_row(block=2), file="PIC2.DAX", reason=None, shot="after", stale=None, best={"digest": "d"})]
    p = F.predict(143, rows, "picture", {"literal": 2, "first_operand": "#2"})
    assert p["verdict"] == "confirmed" and p["walk_agrees_with_note"] and p["usable_pic_shots"] == 1


def test_prediction_contradicted_when_usable_pic_matches_name_another_block():
    rows = [dict(_row(block=4), file="PIC1.DAX", reason=None, shot="after", stale=None, best={"digest": "d"})]
    p = F.predict(143, rows, "picture", {"literal": 2, "first_operand": "#2"})
    assert p["verdict"] == "contradicted" and p["usable_pic_blocks"] == [4]


def test_prediction_conflict_when_both_two_and_another_block_are_usable():
    rows = [dict(_row(block=2), file="PIC1.DAX", reason=None, shot="after", stale=None, best={"digest": "a"}),
            dict(_row(block=4), file="PIC1.DAX", reason=None, shot="after", stale=None, best={"digest": "b"})]
    p = F.predict(143, rows, "picture-conflict", None)
    assert p["verdict"] == "inconclusive-conflict"


def test_prediction_sensitivity_drops_repeated_pictures():
    rep = dict(_row(block=2), file="PIC1.DAX", reason=None, shot="after", stale=None, best={"digest": "a"},
               repeat_of=[{"of_index": 1, "of_plane2": 130, "records_back": 3}])
    p = F.predict(143, [rep], "picture", {"literal": 2, "first_operand": "#2"})
    assert p["verdict"] == "confirmed" and p["repeat_shots"] == 1
    assert p["sensitivity_excluding_repeats"]["verdict"] == "no-matched-picture-visible"
    assert p["repeat_detail"][0]["of_plane2"] == 130


def test_prediction_no_matched_picture_when_only_stale_or_none():
    stale_rows = [dict(_row(block=2, stale={"of_index": 1}), file="PIC1.DAX", reason=None, shot="after",
                       best={"digest": "a"})]
    p = F.predict(143, stale_rows, "stale-only", None)
    assert p["verdict"] == "no-matched-picture-visible"
    assert p["stale_pic_blocks"] == [2] and "stale" in p["reason"]
    none = F.predict(143, [], "no-shot", None)
    assert none["verdict"] == "no-matched-picture-visible" and "no AFTER shot" in none["reason"]


# ---------------------------------------------------------------------------
# SETUP_MONSTER before the string, and the comparison
# ---------------------------------------------------------------------------

def _ins(off: int, mnem: str, *ops: dict) -> dict:
    return {"offset": off, "length": 4, "opcode_hex": "00", "mnemonic": mnem,
            "operands": list(ops), "count_operands": []}


def _lit(v: int) -> dict:
    return {"code": "0x00", "high": v, "size": 2, "offset": 0}


def test_setup_before_takes_the_nearest_setup_and_its_first_operand(monkeypatch):
    insts = [_ins(0, "EXIT"), _ins(4, "SETUP_MONSTER", _lit(2), _lit(1), _lit(2)),
             _ins(10, "EXIT"), _ins(14, "PRINTCLEAR")]
    monkeypatch.setattr(P, "locate", lambda insts, text: ("k", [{"insn_index": 3, "insn_offset": 14}]))
    r = F.setup_before(insts, "text")
    assert r["event"] == "ok" and r["setup"]["literal"] == 2 and r["setup"]["first_operand"] == "#2"
    assert r["setup"]["distance"] == 2 and r["setup"]["offset"] == 4


def test_setup_before_reports_word_reference_as_non_literal_and_missing_setup(monkeypatch):
    word = {"code": "0x01", "high": 0, "word": 38951, "size": 3, "offset": 0}
    insts = [_ins(0, "SETUP_MONSTER", word, _lit(2)), _ins(6, "EXIT")]
    monkeypatch.setattr(P, "locate", lambda insts, text: ("k", [{"insn_index": 1, "insn_offset": 6}]))
    r = F.setup_before(insts, "text")
    assert r["setup"]["first_operand"] == "w38951" and r["setup"]["literal"] is None
    assert F.compare_setup(r, "picture", [2])["result"] == "non-literal"
    monkeypatch.setattr(P, "locate", lambda insts, text: ("k", []))
    assert F.setup_before(insts, "text")["event"] == "missing"


def test_compare_setup_results():
    setup = {"literal": 4, "first_operand": "#4", "distance": 2, "offset": 1}
    row = {"event": "ok", "setup": setup}
    assert F.compare_setup(row, "picture", [4])["result"] == "equal"
    assert F.compare_setup(row, "picture", [6])["result"] == "differs"
    assert F.compare_setup(row, "picture-conflict", [2, 4])["result"] == "picture-conflict"
    assert F.compare_setup(row, "no-picture", [])["result"] == "no-picture-to-compare"
    assert F.compare_setup({"event": "ok", "setup": None}, "picture", [4])["result"] == "no-setup-before"
    assert F.compare_setup({"event": "not-unique", "setup": None}, "picture", [4])["result"] == "event-not-unique"


# ---------------------------------------------------------------------------
# Output location and Markdown
# ---------------------------------------------------------------------------

def test_output_must_sit_under_data(tmp_path):
    install = tmp_path / "POOLRAD"
    install.mkdir()
    runs = [tmp_path / "data" / "runs" / "ev-x"]
    with pytest.raises(M.Refusal):
        M.validate_out(tmp_path / "elsewhere", install, runs)
    assert M.validate_out(tmp_path / "data" / "out", install, runs).name == "out"


def _tiny_doc() -> dict:
    return {
        "hypothesis": {"prediction": [{"value": 143, "predicted_block": 2, "source": "s", "verdict":
                                       "no-matched-picture-visible", "reason": "r", "walk_nearest_before": None,
                                       "walk_agrees_with_note": True, "shots": 0, "usable_pic_shots": 0,
                                       "stale_pic_shots": 0, "repeat_shots": 0, "repeat_detail": [],
                                       "sensitivity_excluding_repeats": {"verdict": "no-matched-picture-visible",
                                                                         "reason": "r", "usable_pic_shots": 0,
                                                                         "usable_pic_blocks": []}}]},
        "selection": {"target_records": 0, "target_by_reason": {}, "target_with_after_shot": 0,
                      "target_without_shot": 0, "shots": 0, "decoded": 0, "matched": 0, "stale": 0,
                      "note_mismatches_targets": 0},
        "runs_judged": [], "runs_scanned": [], "values": [], "setup_compare": [], "shots": [], "sequence": [],
        "archives": [], "walk": {"instruction_count": 3, "stop": {"kind": "end"}},
        "not_claimed": ["x"], "not_established": ["y"],
    }


def test_markdown_states_playable_false_and_has_no_absolute_paths():
    md = F.render_md(_tiny_doc())
    assert "playable: false" in md and "`playable: false`" in md
    assert "C:\\" not in md and "G:\\" not in md and "/c/" not in md
    assert "Value 143" in md and "NO-MATCHED-PICTURE-VISIBLE" in md


# ---------------------------------------------------------------------------
# Real data (skipped when the install or the probe run folder is absent)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not REAL, reason="needs the PoR install (OPENUA_POR_INSTALL) and data/work/por-text/ev-reload1")
def test_real_failed_143_shots_are_judged_and_have_a_verdict():
    src = P.resolve_source(None, str(INSTALL), 2)
    doc = F.run(INSTALL, [RUNS / "ev-reload1"], src.read_bytes(), src.name)
    assert doc["playable"] is False and doc["hypothesis"]["label"] == "hypothesis"
    p = doc["hypothesis"]["prediction"][0]
    assert p["value"] == 143 and p["predicted_block"] == 2
    assert p["verdict"] in {"confirmed", "contradicted", "inconclusive-conflict", "no-matched-picture-visible"}
    assert p["shots"] == 2                          # records 33 and 40 of ev-reload1, AFTER shots
    assert p["walk_nearest_before"]["first_operand"] == "#2"
    text = json.dumps(doc)
    assert str(INSTALL) not in text and "G:" not in text
