"""Checks for tools/por_event_picture_match.py (hypothesis Q).

Synthetic tests build their own frames and instruction dicts. The real-data test reads the retail
install and the event-probe run folders read only, and skips when either is absent.
"""
from __future__ import annotations

import json
import os
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import por_event_picture_match as M  # noqa: E402

INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL") or "G:/Games/Pool of Radiance/POOLRAD")
RUNS = ROOT / "data" / "work" / "por-text"
REAL = INSTALL.is_dir() and RUNS.is_dir() and any((RUNS / n / "events.json").is_file()
                                                  for n in ("ev-oos-ceiling", "ev-e3-b", "ev-t227"))


def _pattern(w: int, h: int, seed: int) -> bytes:
    rnd = random.Random(seed)
    return bytes(rnd.randrange(16) for _ in range(w * h))


def _screen_with(block: bytes, w: int, h: int, x: int, y: int, mapping=None) -> list:
    """A 200x320 screen (list of rows) with the block drawn at (x, y); mapping permutes its indices."""
    rows = [[0] * 320 for _ in range(200)]
    for yy in range(h):
        for xx in range(w):
            v = block[yy * w + xx]
            rows[y + yy][x + xx] = mapping[v] if mapping else v
    return rows


def _pic(file: str, block_id: int, w: int, h: int, indices: bytes, toc: int = 0) -> M.Pic:
    return M.Pic(file, "frame17-single", toc, block_id, 0, w, h, indices)


# ---------------------------------------------------------------------------
# Scoring and the pane search (synthetic)
# ---------------------------------------------------------------------------

def test_identity_block_scores_one():
    fb = _pattern(20, 10, 1)
    sc = M.score(fb, fb)
    assert sc["agree"] == 1.0 and sc["identity"] == 1.0 and sc["bijective"]


def test_permuted_palette_is_a_match_but_not_identity():
    fb = _pattern(30, 20, 2)
    perm = list(range(16))
    random.Random(3).shuffle(perm)
    cb = bytes(perm[v] for v in fb)
    sc = M.score(fb, cb)
    assert sc["agree"] == 1.0
    assert sc["identity"] < 0.5
    assert sc["bijective"] and sc["sources"] >= M.MIN_COLOURS
    assert M.is_match(sc, 600)


def test_two_index_merge_is_not_a_bijective_match():
    fb = _pattern(30, 20, 4)
    cb = bytes(0 if v == 1 else v for v in fb)     # two block indices land on one colour
    sc = M.score(fb, cb)
    assert not sc["bijective"]
    assert not M.is_match(sc, 600)


def test_small_or_flat_frames_are_not_matches():
    flat = bytes([5]) * (24 * 8)
    sc = M.score(flat, flat)
    assert sc["agree"] == 1.0
    assert not M.is_match(sc, 24 * 8), "one colour and 192 pixels must not be a MATCH"


def test_search_finds_block_at_pane_origin():
    fb = _pattern(88, 88, 5)
    pic = _pic("PIC9.DAX", 7, 88, 88, fb)
    rows = [bytes(r) for r in _screen_with(fb, 88, 88, 24, 24)]
    cands = M.search(rows, [pic], 0)
    best = cands[0]
    assert best["match"] and best["anchor"] == [24, 24] and best["block_id"] == 7


def test_judge_shot_reports_second_distinct_and_identical_archives():
    fb = _pattern(88, 40, 6)
    other = _pattern(88, 40, 7)
    pics = [_pic("PIC1.DAX", 2, 88, 40, fb, toc=0), _pic("PIC2.DAX", 2, 88, 40, fb, toc=0),
            _pic("HEAD3.DAX", 9, 88, 40, other, toc=4)]
    rows = [bytes(r) for r in _screen_with(fb, 88, 40, 24, 24)]
    res = M.judge_shot(rows, pics)
    assert res["anchor_search"] == "origin"
    assert res["best"]["block_id"] == 2 and res["best"]["agree"] == 1.0
    assert ("PIC1.DAX", 2, 0) in res["identical"] and ("PIC2.DAX", 2, 0) in res["identical"]
    assert res["second_distinct"] is None or res["second_distinct"]["digest"] != res["best"]["digest"]


def test_judge_shot_widens_to_radius_when_origin_misses():
    fb = _pattern(40, 40, 8)
    pic = _pic("CPIC4.DAX", 4, 40, 40, fb)
    rows = [bytes(r) for r in _screen_with(fb, 40, 40, 25, 23)]
    res = M.judge_shot(rows, [pic])
    assert res["anchor_search"] == "radius-%d" % M.SEARCH_RADIUS
    assert res["best"]["anchor"] == [25, 23]


def test_no_picture_gives_no_match():
    pic = _pic("PIC3.DAX", 1, 88, 88, _pattern(88, 88, 9))
    rows = [bytes([0]) * 320 for _ in range(200)]
    res = M.judge_shot([bytes(r) for r in rows], [pic])
    assert res["best"] is None and res["matches"] == 0


# ---------------------------------------------------------------------------
# Operands of the walk (synthetic instruction dicts)
# ---------------------------------------------------------------------------

def _inst(off: int, mnem: str, *lits: int) -> dict:
    ops = [{"code": "0x00", "high": v, "size": 2, "offset": off + 1 + i} for i, v in enumerate(lits)]
    return {"offset": off, "length": 2 + len(lits), "opcode_hex": "00", "mnemonic": mnem,
            "operands": ops, "count_operands": []}


def test_literal_of_reads_first_literal_operand_only():
    assert M.literal_of(_inst(0, "SETUP_MONSTER", 4, 1, 4)) == 4
    word = {"offset": 0, "length": 3, "opcode_hex": "00", "mnemonic": "SETUP_MONSTER",
            "operands": [{"code": "0x01", "high": 0, "word": 300, "size": 3, "offset": 1}],
            "count_operands": []}
    assert M.literal_of(word) is None
    assert M.literal_of({"operands": [], "count_operands": []}) is None


def test_picture_ops_takes_nearest_before_the_string():
    insts = [_inst(0, "SETUP_MONSTER", 9, 1, 9), _inst(4, "EXIT"), _inst(5, "APPROACH"),
             _inst(7, "PICTURE", 13), _inst(10, "PRINTCLEAR"), _inst(12, "EXIT")]
    res = M.picture_ops(insts, 4)                   # the PRINTCLEAR is the anchor
    assert res["nearest"]["mnemonic"] == "PICTURE" and res["nearest"]["literal"] == 13
    assert res["nearest"]["side"] == "before" and res["nearest"]["distance"] == 1


def test_picture_ops_reports_none_when_no_picture_instruction():
    insts = [_inst(0, "EXIT"), _inst(1, "PRINTCLEAR")]
    res = M.picture_ops(insts, 1)
    assert res["nearest"] is None and res["windows"] == []


# ---------------------------------------------------------------------------
# Verdict rule (synthetic rows)
# ---------------------------------------------------------------------------

def _row(result: str, chance: float = 0.0) -> dict:
    return {"result": result, "chance_equal": chance}


def test_verdict_inconclusive_with_fewer_than_three_scored():
    out = {"rows": [_row("operand-equals-block-id"), _row("operand-equals-block-id")], "chance_expected": 0.0}
    assert M.verdict_of(out)["verdict"] == "inconclusive"


def test_verdict_supported_only_with_clear_margin_over_chance():
    rows = [_row("operand-equals-block-id")] * 3
    assert M.verdict_of({"rows": rows, "chance_expected": 0.5})["verdict"] == "supported"
    assert M.verdict_of({"rows": rows, "chance_expected": 2.0})["verdict"] == "inconclusive"


def test_verdict_contradicted_when_more_differ_than_equal():
    rows = [_row("operand-differs"), _row("operand-differs"), _row("operand-equals-block-id")]
    assert M.verdict_of({"rows": rows, "chance_expected": 0.0})["verdict"] == "contradicted"


def test_verdict_inconclusive_with_one_difference():
    rows = [_row("operand-equals-block-id")] * 3 + [_row("operand-differs")]
    assert M.verdict_of({"rows": rows, "chance_expected": 0.0})["verdict"] == "inconclusive"


# ---------------------------------------------------------------------------
# Output location and Markdown
# ---------------------------------------------------------------------------

def test_output_must_sit_under_data(tmp_path):
    install = tmp_path / "POOLRAD"
    install.mkdir()
    runs = [tmp_path / "data" / "runs" / "ev-x"]
    with pytest.raises(M.Refusal):
        M.validate_out(tmp_path / "elsewhere", install, runs)
    ok = M.validate_out(tmp_path / "data" / "out", install, runs)
    assert ok.name == "out"


def test_output_refuses_install_and_run_folders(tmp_path):
    install = tmp_path / "data" / "POOLRAD"
    install.mkdir(parents=True)
    with pytest.raises(M.Refusal):
        M.validate_out(install / "out", install, [])
    run = tmp_path / "data" / "runs" / "ev-x"
    run.mkdir(parents=True)
    with pytest.raises(M.Refusal):
        M.validate_out(run / "out", tmp_path / "x", [run])


def _tiny_doc() -> dict:
    return {
        "hypothesis": {"verdict": "inconclusive", "reason": "a reason"},
        "verdict": {"verdict": "inconclusive", "reason": "r", "rule": "rule", "chance_expected": 0.0},
        "values": [], "events": [], "shot_rows": [],
        "walk": {"instruction_count": 3, "stop": {"reason": "end-of-block"}, "census_literals": []},
        "archives": [], "not_claimed": ["x"], "not_established": ["y"],
    }


def test_markdown_has_no_absolute_paths_and_states_playable_false():
    md = M.render_md(_tiny_doc())
    assert "playable: false" in md
    assert "C:\\" not in md and "G:\\" not in md and "/c/" not in md
    assert "Verdict on Q: INCONCLUSIVE" in md


# ---------------------------------------------------------------------------
# Real data (skipped when the install or the probe run folders are absent)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not REAL, reason="needs the PoR install (OPENUA_POR_INSTALL) and data/work/por-text run folders")
def test_real_pictures_match_known_panes(tmp_path):
    pics, archives = M.load_blocks(INSTALL)
    assert any(a["status"] == "decoded" for a in archives)
    shots, _ = M.collect_shots([RUNS / "ev-oos-ceiling", RUNS / "ev-e3-b", RUNS / "ev-t227"], INSTALL)
    _, by_value = M.judge_values(shots, pics)
    # The goblin (130) and the orc (129) pictures are block 2 and block 4 of PIC1/PIC2.
    g130 = by_value[130]["groups"]
    o129 = by_value[129]["groups"]
    assert any(any(f.startswith("PIC") and b == 2 for f, b, _ in x["identities"]) for x in g130.values())
    assert any(any(f.startswith("PIC") and b == 4 for f, b, _ in x["identities"]) for x in o129.values())
