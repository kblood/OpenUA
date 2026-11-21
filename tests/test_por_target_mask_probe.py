"""Tests for tools/por_target_mask_probe.py (masked far-call segment-word hypothesis; read-only).

Synthetic fixtures generate their own GAME.OVR / START.EXE / window bytes. Filler is pseudo-random
with every 0x9A replaced by 0x90, so the only far-call opcodes are the ones a test places on purpose.

The retail test runs only when OPENUA_POR_INSTALL names the install and the local dump exists under
data/work. It is a diagnostic check of the masked-operand hypothesis, not a proof of origin.
"""
import os
import random
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOLS = str(REPO / "tools")
sys.path.insert(0, TOOLS)
import por_overlay_group_map as ogm  # noqa: E402
import por_target_mask_probe as t  # noqa: E402

RETAIL_DUMP = REPO / "data" / "work" / "por-wheel-live-capture" / "ram-000000-100000.bin"
FAR_CALL = 0x9A


def _filler(rng, n):
    return bytes(0x90 if b == FAR_CALL else b for b in (rng.randrange(256) for _ in range(n)))


def _window(op_at, off, live_seg, seed):
    """A 32-byte live window: filler with one far call (9A, off16, seg16) at op_at."""
    rng = random.Random(seed)
    w = bytearray(_filler(rng, 32))
    w[op_at] = FAR_CALL
    w[op_at + 1:op_at + 3] = off.to_bytes(2, "little")
    w[op_at + 3:op_at + 5] = live_seg.to_bytes(2, "little")
    return bytes(w)


def _file_with(window_bytes, at, seed, size=4096):
    """A pinned-file stand-in: random filler with the window placed at `at` (any list of offsets)."""
    rng = random.Random(seed)
    data = bytearray(_filler(rng, size))
    for pos in at:
        data[pos:pos + len(window_bytes)] = window_bytes
    return bytes(data)


OP_AT, OFF, LIVE_SEG, RAW_SEG = 5, 0x1234, 0x235E, 0x0AF8


def _live_and_file(file_seg=RAW_SEG):
    live = _window(OP_AT, OFF, LIVE_SEG, seed=11)
    file_win = bytearray(live)
    file_win[OP_AT + 3:OP_AT + 5] = file_seg.to_bytes(2, "little")
    return live, bytes(file_win)


def test_exact_search_misses_but_masked_search_finds_one_start_candidate():
    live, file_win = _live_and_file()
    start = _file_with(file_win, [1000], seed=1)
    gameovr = _file_with(b"\x00" * 0, [], seed=2)
    assert start.find(live) == -1                        # premise: no exact copy exists
    res = t.classify_masked_window(live, {"GAME.OVR": gameovr, "START.EXE": start})
    assert res["status"] == "masked-unique-START.EXE"
    assert res["hits"] == {"START.EXE": ["0x3E8"]}
    assert res["masked_operands"] == ["0x5"]
    assert res["masked_operand_count"] == 1
    assert res["masked_bytes"] == 2
    assert res["unmasked_bytes"] == 30
    assert res["anchor_offset"] == "0xA"                 # bytes 10..31 are the longest unmasked run
    assert res["anchor_length"] == 22
    cand = res["candidates"][0]
    assert cand["all_masked_words_differ"] is True
    assert cand["masked_seg_words"] == [{"operand": "0x5", "live_seg": "0x235E",
                                         "file_seg": "0x0AF8", "delta": "0x1866"}]


def test_wrong_operand_offset_is_absent():
    # The file holds offset 0x1234; the live window's offset word says 0x1235.
    _, file_win = _live_and_file()
    live_bad_off = _window(OP_AT, OFF + 1, LIVE_SEG, seed=11)
    start = _file_with(file_win, [1000], seed=1)
    res = t.classify_masked_window(live_bad_off, {"GAME.OVR": b"", "START.EXE": start})
    assert res["status"] == "masked-absent"
    assert res["hit_count"] == 0
    assert res["candidates"] == []


def test_wrong_opcode_is_absent_and_masks_nothing():
    # The byte where the far-call opcode belongs is 0x90 (NOP) in the live window. No operand is
    # masked, so the live segment word is compared exactly against the file's raw segment word.
    live, file_win = _live_and_file()
    live_nop = bytearray(live)
    live_nop[OP_AT] = 0x90
    start = _file_with(file_win, [1000], seed=1)
    res = t.classify_masked_window(bytes(live_nop), {"GAME.OVR": b"", "START.EXE": start})
    assert res["masked_operands"] == []
    assert res["masked_bytes"] == 0
    assert res["status"] == "masked-absent"


def test_repeated_candidate_in_one_file_is_ambiguous():
    live, file_win = _live_and_file()
    start = _file_with(file_win, [1000, 3000], seed=1)
    res = t.classify_masked_window(live, {"GAME.OVR": b"", "START.EXE": start})
    assert res["status"] == "masked-ambiguous"
    assert res["hit_count"] == 2
    assert res["hits"] == {"START.EXE": ["0x3E8", "0xBB8"]}


def test_candidates_in_both_files_are_ambiguous():
    live, file_win = _live_and_file()
    start = _file_with(file_win, [1000], seed=1)
    gameovr = _file_with(file_win, [2000], seed=3)
    res = t.classify_masked_window(live, {"GAME.OVR": gameovr, "START.EXE": start})
    assert res["status"] == "masked-ambiguous"
    assert res["hit_count"] == 2
    assert res["hits"] == {"GAME.OVR": ["0x7D0"], "START.EXE": ["0x3E8"]}


def test_no_hit_is_absent():
    live, _ = _live_and_file()
    unrelated = _file_with(b"", [], seed=9)
    res = t.classify_masked_window(live, {"GAME.OVR": unrelated, "START.EXE": unrelated})
    assert res["status"] == "masked-absent"
    assert res["hit_count"] == 0


def test_broad_mask_is_refused_even_when_the_file_contains_the_window():
    # Five far-call operands in one window: 10 masked bytes, over the budget of 4 operands.
    rng = random.Random(4)
    w = bytearray(_filler(rng, 32))
    for at in (0, 5, 10, 15, 20):
        w[at] = FAR_CALL
    live = bytes(w)
    start = _file_with(live, [1000], seed=1)
    res = t.classify_masked_window(live, {"GAME.OVR": b"", "START.EXE": start})
    assert res["status"] == "refused-broad-mask"
    assert res["masked_operand_count"] == 5
    assert res["candidates"] == []


def test_short_unmasked_run_is_not_evaluable():
    # Far-call opcodes at 0, 7, 14, 21 mask 8 bytes and leave no unmasked run of 8 or more.
    rng = random.Random(5)
    w = bytearray(_filler(rng, 32))
    for at in (0, 7, 14, 21):
        w[at] = FAR_CALL
    live = bytes(w)
    res = t.classify_masked_window(live, {"GAME.OVR": b"", "START.EXE": _file_with(live, [900], 1)})
    assert res["masked_operands"] == ["0x0", "0x7", "0xE", "0x15"]
    assert res["anchor_length"] == 6
    assert res["status"] == "not-evaluable"
    assert "below 8" in res["reason"]
    assert res["candidates"] == []


def test_low_information_bytes_are_not_evaluable():
    w = bytearray(32)
    w[OP_AT] = FAR_CALL                                  # one far call among zeros
    res = t.classify_masked_window(bytes(w), {"GAME.OVR": bytes(4096), "START.EXE": bytes(4096)})
    assert res["status"] == "not-evaluable"
    assert "distinct values" in res["reason"]
    assert res["candidates"] == []


def test_offset_word_holding_0x9a_is_not_read_as_an_opcode():
    # 9A at 5 has an offset word 9A 9A. The greedy scan must skip the operand, not stop on it.
    w = bytearray(_filler(random.Random(6), 32))
    w[5] = FAR_CALL
    w[6] = FAR_CALL
    w[7] = FAR_CALL
    w[8] = 0x12
    w[9] = 0x34
    ops, tail = t.operand_spans(bytes(w))
    assert ops == [5]
    assert tail == []


def test_tail_far_call_is_reported_not_masked():
    w = bytearray(_filler(random.Random(7), 32))
    w[29] = FAR_CALL                                     # segment word would run past the window
    ops, tail = t.operand_spans(bytes(w))
    assert ops == []
    assert tail == [29]


def test_unpinned_install_is_refused_at_the_pipeline():
    # The pin check runs inside the unchanged overlay probe before any window is tested.
    ovr = b"\x00" * 1000
    exe = b"\x00" * 1000
    with pytest.raises(ogm.Refusal, match="pin"):
        t.evaluate(ovr, exe, bytes(4096), 0, ogm.DEFAULT_DESCRIPTOR, dump_name="ram-0-1000.bin")


def test_missing_install_folder_exits_2(monkeypatch, capsys):
    monkeypatch.delenv(ogm.INSTALL_ENV, raising=False)
    assert t.main([]) == 2
    assert "install folder not given" in capsys.readouterr().err


def test_claims_keep_hypothesis_separate_from_established_matches():
    assert t.CLAIMS["exact_match"].startswith("not claimed")
    assert t.CLAIMS["executed"] == "not_established"
    assert t.CLAIMS["called"] == "not_established"
    assert t.CLAIMS["goldbox_used"] is False
    assert t.STATUS_SCOPE == "masked-operand-hypothesis-only"


@pytest.mark.skipif(not os.environ.get("OPENUA_POR_INSTALL") or not RETAIL_DUMP.is_file(),
                    reason="needs OPENUA_POR_INSTALL and the local retail dump under data/work")
def test_retail_absent_targets_under_masked_hypothesis():
    folder = ogm.find_install(Path(os.environ["OPENUA_POR_INSTALL"]))
    ovr = (folder / "GAME.OVR").read_bytes()
    exe = (folder / "START.EXE").read_bytes()
    dump = RETAIL_DUMP.read_bytes()
    doc = t.evaluate(ovr, exe, dump, 0, ogm.DEFAULT_DESCRIPTOR, dump_name=RETAIL_DUMP.name)
    assert doc["source_probe"]["exact_absent_sites"] == 12
    assert doc["source_probe"]["distinct_absent_targets"] == 6
    assert doc["counts"] == {"masked-unique-START.EXE": 6}
    by_target = {r["target"]: r for r in doc["targets"]}
    expected = {"1C57:02E8": "0x423A", "1F6F:0626": "0x76EF", "1F6F:09E3": "0x7AAC",
                "1F6F:0D68": "0x7E31", "20FF:0000": "0x89C7", "20FF:0104": "0x8AB3"}
    assert set(by_target) == set(expected)
    for tgt, off in expected.items():
        res = by_target[tgt]["result"]
        assert res["status"] == "masked-unique-START.EXE", tgt
        assert res["hits"] == {"START.EXE": [off]}, tgt
        assert res["masked_bytes"] == 2, tgt
        assert res["masked_deltas_equal_group_delta"] is True, tgt
    assert by_target["1F6F:0626"]["site_count"] == 7
    assert doc["segment_displacements"]["1F6F"]["uniform"] is True
    assert doc["segment_displacements"]["1F6F"]["displacements"] == ["0x70C9"]
    assert doc["segment_displacements"]["20FF"]["uniform"] is False   # 0x89AF vs 0x89C7
    assert doc["status"] == "masked-candidates-unique"
