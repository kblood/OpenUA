"""Checks for tools/por_event_t97_check.py (T9.8). Synthetic fixtures first; the real-data test skips
when the live run folder or the retail install is not present (data/ is git-ignored)."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from collections import Counter
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import por_event_picture_match as M  # noqa: E402
import por_event_t97_check as T  # noqa: E402

RUNS_ROOT = REPO / "data" / "work" / "por-text"
RUN = RUNS_ROOT / "ev-t97"
GATE = RUNS_ROOT / "gate-t97" / "text-gate.json"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _blank_frame(fill: int = 0):
    return [[fill] * 320 for _ in range(200)]


def _fullscreen_frame():
    """Red top rope in rows 1..6, black interior, a little text ink, no party-panel divider."""
    f = _blank_frame(0)
    for y in T.RING_ROWS:
        for x in range(320):
            f[y][x] = 4
    for y in range(8, 120):
        for x in range(8, 312):
            if (x + y) % 20 == 0:
                f[y][x] = 10  # bright ink, about 5% of the interior
    return f


def _row(kind: str, plane2: int, *, matched=(), status="ok", record=1, pic=None, frame=None):
    matched = list(matched)
    return {"record": record, "status": status, "kind": kind, "plane2": plane2,
            "origin_matches": len(matched), "matched_blocks": matched,
            "picture_sha": pic, "frame_sha": frame, "best": None, "file": "shots/x.png",
            "cell": "GEO2.DAX/20 (0,0)", "radius_matches": 0}


def _pic(block_id: int, toc: int = 3, file: str = "PIC1.DAX") -> M.Pic:
    indices = bytes((i % 4) + 1 for i in range(24 * 24))
    return M.Pic(file, "anim-xor", toc, block_id, 0, 24, 24, indices)


def _rows_with_picture(pic: M.Pic, extra: int = 0):
    """A 200-row screen with the picture at the pane origin (24,24); `extra` changes the rest."""
    frame = _blank_frame(0)
    for y in range(pic.h):
        for x in range(pic.w):
            frame[24 + y][24 + x] = pic.indices[y * pic.w + x]
    for x in range(320):
        frame[190][x] = extra  # outside the picture, so the full frame differs
    return [bytes(r) for r in frame], frame


def _shot(kind: str, frame_sha: str, record_status=None, same=()):
    return {"run": "ev-x", "file": "shots/%s.png" % frame_sha, "kind": kind, "decodes": True,
            "frame_sha": frame_sha, "fullscreen": True, "reason": "fullscreen-text",
            "classifier": "message", "classifier_reason": "press-prompt", "same_frame_as": list(same),
            "record_status": record_status, "attributed": False}


def _award_bytes() -> bytes:
    return (b"junk" + T.STUMBLED.encode("ascii") + b"\x00"
            + b"The party has found Treasure!\x0f" + b"The duelist receives \x12"
            + b"Each character receives 1173\x02" + b"\x07"
            + b"\x12experience points.\"press <enter>/<return> to continue")


# ---------------------------------------------------------------------------
# check 2: the proposed full-screen class (synthetic frames)
# ---------------------------------------------------------------------------

def test_fullscreen_synthetic_frame_passes_the_proposed_test():
    feat = T.frame_features(_fullscreen_frame())
    assert T.fullscreen_test(feat)
    assert T._fullscreen_reason(feat) == "fullscreen-text"


def test_party_panel_divider_fails_the_proposed_test():
    f = _fullscreen_frame()
    for x in range(320):
        f[131][x] = 4  # a full red row inside the party-panel divider band
    feat = T.frame_features(f)
    assert not T.fullscreen_test(feat)
    assert T._fullscreen_reason(feat) == "party-panel-divider"


def test_no_top_rope_is_named():
    f = _fullscreen_frame()
    for y in T.RING_ROWS:
        for x in range(320):
            f[y][x] = 0
    feat = T.frame_features(f)
    assert T._fullscreen_reason(feat) == "no-top-rope"


def test_class_verdict_counts_distinct_frames_and_failed_records():
    shots = [_shot("after", "aaa", record_status="failed", same=["ev-x/shots/b.png", "ev-x/shots/c.png"]),
             _shot("before", "bbb", record_status="ok")]
    shots[1]["fullscreen"] = False
    shots[1]["reason"] = "party-panel-divider"
    known = [{"run": "ev-x", "file": "shots/aaa.png", "expect": True, "got": True, "reason": "fullscreen-text"}]
    v = T.class_verdict(shots, known)
    assert v["fullscreen_distinct_frames"] == 1
    assert v["fullscreen_files"] == 3          # one frame named by three files
    assert v["fullscreen_distinct_on_failed_records"] == 1
    assert v["fullscreen_distinct_on_ok_records"] == 0
    assert v["false_positives_outside_known"] == 0
    assert v["known_correct"] == 1
    assert v["reason_counts"] == Counter({"fullscreen-text": 1, "party-panel-divider": 1})


# ---------------------------------------------------------------------------
# check 1: picture verdict and the distinct-picture rule (defect b)
# ---------------------------------------------------------------------------

def test_picture_verdict_confirmed_when_two_shots_show_one_picture():
    rows = [_row("before", 143, record=1, status="failed", pic=None, frame="b1"),
            _row("after", 143, matched=[2], record=1, status="failed", pic="P", frame="F1"),
            _row("after", 143, matched=[2], record=2, status="ok", pic="P", frame="F2")]
    v = T.picture_verdict(rows)
    assert v["verdict"] == "confirmed"
    assert v["matched_blocks"] == [2]
    assert v["matched_shots"] == 2
    assert v["distinct_pictures"] == 1          # one picture ...
    assert v["distinct_full_frames"] == 2       # ... in two full frames
    assert "1 distinct picture" in v["reason"]


def test_picture_verdict_is_contradicted_by_another_block():
    rows = [_row("after", 143, matched=[4], pic="Q", frame="F1")]
    v = T.picture_verdict(rows)
    assert v["verdict"] == "contradicted"
    assert v["matched_blocks"] == [4]


def test_picture_verdict_conflict_when_one_shot_names_two_blocks():
    rows = [_row("after", 143, matched=[2, 4], pic="P", frame="F1")]
    assert T.picture_verdict(rows)["verdict"] == "conflict"


def test_picture_verdict_no_prediction_and_no_match():
    assert T.picture_verdict([_row("after", 140, matched=[2])])["verdict"] == "no-prediction-shot"
    assert T.picture_verdict([_row("after", 143)])["verdict"] == "no-match"


def test_before_shots_with_a_match_are_reported_not_counted_as_confirmation():
    rows = [_row("before", 143, matched=[2], pic="P", frame="F0"),
            _row("after", 143, matched=[2], pic="P", frame="F1")]
    v = T.picture_verdict(rows)
    assert v["matched_shots"] == 1
    assert v["before_origin_matches"] == 1


def test_picture_digest_ignores_the_rest_of_the_frame():
    pic = _pic(2)
    rows_a, frame_a = _rows_with_picture(pic, extra=0)
    rows_b, frame_b = _rows_with_picture(pic, extra=9)
    ma = [c for c in M.search(rows_a, [pic], 0) if c["match"]]
    mb = [c for c in M.search(rows_b, [pic], 0) if c["match"]]
    assert ma and mb
    assert T.picture_digest(rows_a, ma[0]) == T.picture_digest(rows_b, mb[0])
    assert T._frame_sha(frame_a) != T._frame_sha(frame_b)


# ---------------------------------------------------------------------------
# check 3: text (defect a: the RAM lookup is by its own key, never a silent zero)
# ---------------------------------------------------------------------------

def test_ram_search_finds_the_stumbled_sentence_once_by_its_own_key():
    search = T.ram_search(_award_bytes())
    assert T.STUMBLED in search
    assert T._ram_count(search, T.STUMBLED, "case_sensitive") == 1
    assert T._ram_count(search, T.STUMBLED, "case_insensitive") == 1


def test_ram_count_refuses_a_missing_key_instead_of_reading_zero():
    search = T.ram_search(_award_bytes())
    with pytest.raises(T.Refusal):
        T._ram_count(search, "NO SUCH TEXT", "case_sensitive")


def test_text_verdict_reads_stumbled_as_one_and_line_one_as_case_insensitive_only():
    data = _award_bytes()
    tb = {"ecl2_20": {"award_fragment_hits": [], "stumbled": {"text": T.STUMBLED, "insn_index": 1, "offset": 9},
                      "treasure_opcodes": []},
          "all_archives": {"award_hits": [], "blocks": 29, "blocks_unwalkable": 0},
          "ram": {"search": T.ram_search(data), "award_parts": T.award_parts_of(data)}}
    v = T.text_verdict(tb)
    assert v["stumbled_in_ram_case_sensitive"] == 1
    assert v["award_text_exact_in_ram"] == 0
    assert v["award_text_case_insensitive_in_ram"] == 1
    assert v["full_line_case_insensitive_in_ram"] == 0
    assert v["receives_number_case_insensitive_in_ram"] == 1
    assert v["verdict"] == "no-ecl-string-for-award"


def test_award_parts_split_at_the_number():
    parts = {p["label"]: p for p in T.award_parts_of(_award_bytes())}
    assert parts["line 1"]["case_insensitive"] == 1 and parts["line 1"]["case_sensitive"] == 0
    assert parts["the number"]["case_sensitive"] == 1
    assert parts["line 3"]["case_insensitive"] == 1


def test_text_verdict_refuses_without_a_ram_dump():
    tb = {"ecl2_20": {"award_fragment_hits": [], "stumbled": None, "treasure_opcodes": []},
          "all_archives": {"award_hits": [], "blocks": 1, "blocks_unwalkable": 0}, "ram": {}}
    with pytest.raises(T.Refusal):
        T.text_verdict(tb)


def test_walk_strings_reads_candidate_strings_only():
    insts = [{"operands": [{"code": "0x80", "candidate_status": "candidate",
                            "candidate_text": T.STUMBLED}], "count_operands": [], "offset": 4, "mnemonic": "PRINTCLEAR"},
             {"operands": [{"code": "0x80", "candidate_status": "empty", "candidate_text": ""}],
              "count_operands": [], "offset": 9, "mnemonic": "PRINTCLEAR"}]
    got = T.walk_strings(insts)
    assert [g["text"] for g in got] == [T.STUMBLED]
    assert got[0]["insn_index"] == 0


# ---------------------------------------------------------------------------
# refusals and output location
# ---------------------------------------------------------------------------

def test_out_must_sit_under_data_and_outside_the_install(tmp_path):
    install = tmp_path / "data" / "install"
    install.mkdir(parents=True)
    with pytest.raises(T.Refusal):
        T.check_out(tmp_path / "out", install, [])          # not under a data folder
    with pytest.raises(T.Refusal):
        T.check_out(install / "out", install, [])           # inside the install


def test_main_refuses_a_missing_install_with_exit_two(monkeypatch, tmp_path):
    monkeypatch.delenv(T.ENV_INSTALL, raising=False)
    assert T.main(["--install", str(tmp_path / "nowhere"), "--out", str(tmp_path / "data" / "o")]) == 2


# ---------------------------------------------------------------------------
# real data (skipped when the live run or the install is absent)
# ---------------------------------------------------------------------------

def _install():
    raw = os.environ.get(T.ENV_INSTALL)
    if not raw or not Path(raw).is_dir():
        return None
    return Path(raw)


@pytest.mark.skipif(not (RUN / "events.json").is_file() or _install() is None,
                    reason="live run ev-t97 or the retail install (OPENUA_POR_INSTALL) not present")
def test_real_run_ev_t97_three_checks():
    install = _install()
    scan = sorted(p for p in RUNS_ROOT.iterdir() if (p / "events.json").is_file())
    doc = T.build(install, RUNS_ROOT, RUN, scan, GATE)
    pv = doc["checks"]["picture"]["verdict"]
    assert pv["verdict"] == "confirmed"
    assert pv["matched_blocks"] == [2]
    assert pv["matched_shots"] == 2
    assert pv["distinct_pictures"] == 1
    assert pv["distinct_full_frames"] == 2
    sc = doc["checks"]["screen_class"]["scan"]
    assert sc["fullscreen_distinct_frames"] == 1
    assert sc["false_positives_outside_known"] == 0
    assert sc["known_correct"] == sc["known_total"] == 4
    assert sc["fullscreen_distinct_on_failed_records"] == 1
    tv = doc["checks"]["text"]["verdict"]
    assert tv["stumbled_in_ram_case_sensitive"] == 1
    assert tv["award_text_exact_in_ram"] == 0
    assert tv["award_text_in_any_archive_walk"] == 0
    assert tv["verdict"] == "no-ecl-string-for-award"
    text = json.dumps(doc, sort_keys=True)
    assert "playable" in text and doc["playable"] is False
    assert str(REPO) not in text and ":\\" not in text
    md = T.render_md(doc)
    assert "Distinct pictures: **1**" in md
    assert "one distinct frame" in md
