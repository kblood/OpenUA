"""Tests for tools/ecl_ongoto_map.py (ON_GOTO static map against observed texts).

Synthetic ECL blocks are built by hand with the encoder helpers below (the same byte forms as
tests/test_por_ecl_masked_dispatch.py). vbase is 0 in the synthetic tests, so a target word
equals its block offset. The one real-install test skips unless the retail POOLRAD folder and
the two observed-text tables under data/work/ are present.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import por_ecl as E  # noqa: E402
import ecl_ongoto_map as M  # noqa: E402

RETAIL = Path("G:/Games/Pool of Radiance/POOLRAD")
GEO2_TABLE = ROOT / "data/work/por-observed-text-table/observed-text-table.json"
GEO1_TABLE = ROOT / "data/work/por-observed-text-table-a1/observed-text-table-a1.json"
H = E.ECL_HEADER_LEN


# ---- synthetic writers (test-only) ------------------------------------------

def rle_encode(data: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        run = 1
        while i + run < n and data[i + run] == data[i] and run < 127:
            run += 1
        if run >= 3:
            out += bytes([256 - run, data[i]])
            i += run
            continue
        j = i
        while j < n and (j - i) < 126:
            if j + 2 < n and data[j] == data[j + 1] == data[j + 2]:
                break
            j += 1
        if j == i:
            j = i + 1
        out += bytes([j - i - 1]) + data[i:j]
        i = j
    return bytes(out)


def make_dax(blocks) -> bytes:
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = rle_encode(raw)
        toc += bytes([bid]) + len(data).to_bytes(4, "little") \
            + len(raw).to_bytes(2, "little") + len(comp).to_bytes(2, "little")
        data += comp
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def pack_text(text: str) -> bytes:
    vals = []
    for ch in text:
        c = ord(ch)
        vals.append(c - 0x40 if 0x41 <= c <= 0x5F else c)
    while len(vals) % 4:
        vals.append(0)
    out = bytearray()
    for k in range(0, len(vals), 4):
        big = 0
        for v in vals[k:k + 4]:
            big = (big << 6) | v
        out += big.to_bytes(3, "big")
    return bytes(out)


def strop(text: str) -> bytes:
    payload = pack_text(text)
    return bytes([0x80, len(payload)]) + payload


def mem(word: int) -> bytes:
    return bytes([0x01, word & 0xFF, (word >> 8) & 0xFF])


def lit8(v: int) -> bytes:
    return bytes([0x00, v])


def printclear(text: str) -> bytes:
    return bytes([0x12]) + strop(text)


def block_bytes(body: bytes) -> bytes:
    header = b"\x88\x13" + b"".join(bytes([0x01, 0x01]) + (0x9914 + 4 * k).to_bytes(2, "little")
                                     for k in range(5))
    assert len(header) == H
    return header + body


def _and_0x7f(dst: int) -> bytes:
    """AND [C04F],#7F -> [dst] (ECL1 operand order: source, literal, destination)."""
    return bytes([0x2F]) + mem(0xC04F) + lit8(0x7F) + mem(dst)


def _direct_block(texts):
    """AND-0x7F into [6E79]; ON_GOTO [6E79], N, targets; then one PRINTCLEAR + EXIT per entry."""
    and_b = _and_0x7f(0x6E79)
    on_len = 1 + 3 + 2 + 3 * len(texts)
    first_text = H + len(and_b) + on_len
    targets, tail = [], b""
    for t in texts:
        targets.append(first_text + len(tail))
        tail += printclear(t) + b"\x00"
    on = bytes([0x25]) + mem(0x6E79) + lit8(len(texts)) + b"".join(mem(t) for t in targets)
    return block_bytes(and_b + on + tail)


def _run(block: bytes, ecl=1, bid=18, units=None, vbase=0):
    dax = make_dax([(bid, block)])
    entries, data_base = E.parse_dax(dax)
    return M.run_block(dax, entries, data_base, ecl, bid, vbase, units or [])


def _unit(value, observed, area="GEO1", block=18):
    return {"area": area, "block": block, "value": value, "observed": observed, "source": "test"}


# ---- chain and map ----------------------------------------------------------

def test_direct_chain_maps_each_selector_to_its_first_text():
    out = _run(_direct_block(["FIRST ONE.", "SECOND ONE.", "THIRD ONE."]))
    assert out["on_goto"][0]["chain"] == "direct"
    assert out["on_goto"][0]["chain_detail"]["and_offset"] == H
    ent = out["maps"][0]["entries"]
    assert [e["selector"] for e in ent] == [0, 1, 2]
    assert [e["walk"]["text"] for e in ent] == ["FIRST ONE.", "SECOND ONE.", "THIRD ONE."]


def test_mask_then_other_write_before_on_goto_is_not_a_direct_chain():
    # The AND-0x7F writes [6E79], then a SAVE overwrites it right before the ON_GOTO.
    body = _and_0x7f(0x6E79) + bytes([0x09]) + lit8(3) + mem(0x6E79)
    on_at = H + len(body)
    body += bytes([0x25]) + mem(0x6E79) + lit8(1) + mem(on_at + 1 + 3 + 2 + 3)
    body += printclear("LATE TEXT.") + b"\x00"
    out = _run(block_bytes(body))
    assert out["on_goto"][0]["chain"] == "not-established"
    assert out["maps"] == []


def _loop_block(texts):
    """Counter loop (ECL2 shape): SAVE 0 -> [9800]; COMPARE [9800],[6E82]; IF_EQ; GOTO ON;
    ADD 1 -> [9800]; GOTO L; ON_GOTO [9800], N, targets; then the texts."""
    and_b = bytes([0x2F]) + lit8(0x7F) + mem(0xC04F) + mem(0x6E82)
    save = bytes([0x09]) + lit8(0) + mem(0x9800)
    cmp_ = bytes([0x03]) + mem(0x9800) + mem(0x6E82)
    ifeq = bytes([0x16])
    add = bytes([0x04]) + lit8(1) + lit8(0) + mem(0x9800)
    loop_top = H + len(and_b) + len(save)
    on_at = loop_top + len(cmp_) + len(ifeq) + 4 + len(add) + 4
    goto_on = bytes([0x01]) + mem(on_at)
    goto_top = bytes([0x01]) + mem(loop_top)
    loop = cmp_ + ifeq + goto_on + add + goto_top
    on_len = 1 + 3 + 2 + 3 * len(texts)
    first_text = on_at + on_len
    targets, tail = [], b""
    for t in texts:
        targets.append(first_text + len(tail))
        tail += printclear(t) + b"\x00"
    on = bytes([0x25]) + mem(0x9800) + lit8(len(texts)) + b"".join(mem(t) for t in targets)
    return block_bytes(and_b + save + loop + on + tail)


def test_loop_chain_counter_is_compared_with_the_masked_value():
    out = _run(_loop_block(["A ONE.", "B TWO."]), ecl=2, bid=20)
    rec = out["on_goto"][0]
    assert rec["chain"] == "loop", rec
    assert rec["chain_detail"]["and_offset"] == H
    assert [e["walk"].get("text") for e in out["maps"][0]["entries"]] == ["A ONE.", "B TWO."]


def test_selector_outside_the_table_is_not_scored():
    out = _run(_direct_block(["ONE.", "TWO."]), units=[_unit(0x85, "TWO.")])
    u = out["scored_units"][0]
    assert u["selector"] == 5
    assert u["pred_0"] is None and u["walk_0"] == "selector-out-of-range"


def test_one_based_prediction_is_reported_beside_zero_based():
    out = _run(_direct_block(["ONE.", "TWO.", "THREE."]), units=[_unit(2, "TWO.")])
    u = out["scored_units"][0]
    assert u["pred_0"] == "THREE."
    assert u["pred_1"] == "TWO."


def test_units_from_another_block_are_not_scored_here():
    out = _run(_direct_block(["ONE.", "TWO."]), units=[_unit(0, "ONE.", block=20)])
    assert out["scored_units"] == []


def test_nothing_to_map_is_reported_as_no_on_goto():
    out = _run(block_bytes(printclear("PLAIN.") + b"\x00"))
    assert out["on_goto"] == []
    assert out["maps"] == []


# ---- walk -------------------------------------------------------------------

def test_walk_follows_a_goto_and_passes_an_if_guard():
    and_b = _and_0x7f(0x6E79)
    on_at = H + len(and_b)
    tgt = on_at + 1 + 3 + 2 + 3
    body = and_b + bytes([0x25]) + mem(0x6E79) + lit8(1) + mem(tgt)
    body += bytes([0x16]) + printclear("GUARDED.") + b"\x00"
    walk = _run(block_bytes(body))["maps"][0]["entries"][0]["walk"]
    assert walk["text"] == "GUARDED."
    assert walk["passed_ifs"] == 1


def test_guarded_exit_is_skipped_under_skip_exit_and_kept_under_run(monkeypatch):
    and_b = _and_0x7f(0x6E79)
    tgt = H + len(and_b) + 1 + 3 + 2 + 3
    body = and_b + bytes([0x25]) + mem(0x6E79) + lit8(1) + mem(tgt)
    body += bytes([0x16, 0x00]) + printclear("PAST THE EXIT.") + b"\x00"
    block = block_bytes(body)
    monkeypatch.setattr(M, "IF_RULE", "skip-exit")
    assert _run(block)["maps"][0]["entries"][0]["walk"]["text"] == "PAST THE EXIT."
    monkeypatch.setattr(M, "IF_RULE", "run")
    assert _run(block)["maps"][0]["entries"][0]["walk"]["status"] == "exit"


def test_gosub_is_not_entered_and_the_walk_continues_after_it():
    and_b = _and_0x7f(0x6E79)
    tgt = H + len(and_b) + 1 + 3 + 2 + 3
    body = and_b + bytes([0x25]) + mem(0x6E79) + lit8(1) + mem(tgt)
    body += bytes([0x02]) + mem(0)                    # GOSUB: its body is not walked
    body += printclear("AFTER CALL.") + b"\x00"
    body += printclear("SUB TEXT.") + b"\x00"         # the subroutine, placed after
    walk = _run(block_bytes(body))["maps"][0]["entries"][0]["walk"]
    assert walk["calls_skipped"] == 1
    assert walk["text"] == "AFTER CALL."


def test_walk_stops_at_an_undecodable_opcode_and_says_so():
    and_b = _and_0x7f(0x6E79)
    tgt = H + len(and_b) + 1 + 3 + 2 + 3
    body = and_b + bytes([0x25]) + mem(0x6E79) + lit8(1) + mem(tgt)
    body += bytes([0xFE]) + printclear("NEVER.")     # 0xFE is not in the opcode table
    out = _run(block_bytes(body))
    assert out["decoder_stop"]["kind"] == "unknown-opcode"
    walk = out["maps"][0]["entries"][0]["walk"]
    assert walk["text"] is None
    assert walk["status"] == "beyond-decoded-region"


# ---- observed units, scoring, verdict ---------------------------------------

def test_norm_truncates_to_forty_characters_and_collapses_space():
    assert M.norm("  you  have\tentered  ") == "YOU HAVE ENTERED"
    assert len(M.norm("A" * 60)) == 40


def test_perfect_map_with_eight_units_passes():
    units = [{"pred_0": "T%d" % i, "observed": "T%d" % i} for i in range(8)]
    sc = M.score(units, "pred_0")
    assert sc["n"] == 8 and sc["matches"] == 8
    assert sc["shuffle_p"] <= 0.05
    assert M.verdict(sc) == "PASS"


def test_fewer_than_five_comparable_units_is_inconclusive():
    units = [{"pred_0": "T%d" % i, "observed": "T%d" % i} for i in range(4)]
    assert M.verdict(M.score(units, "pred_0")) == "INCONCLUSIVE"


def test_matches_below_the_shuffle_mean_is_fail():
    # Predictions are A x4, B x4; observed are B x4, A x4. Identity matches 0 of 8; a
    # shuffle matches 4 on average, so the observed alignment is below chance.
    preds = ["A"] * 4 + ["B"] * 4
    obs = ["B"] * 4 + ["A"] * 4
    units = [{"pred_0": p, "observed": o} for p, o in zip(preds, obs)]
    sc = M.score(units, "pred_0")
    assert sc["matches"] == 0 and sc["shuffle_mean"] > 0
    assert M.verdict(sc) == "FAIL"


def test_few_matches_above_chance_is_inconclusive():
    # 8 units, 2 matches, shuffle mean 0.25: not FAIL, and fewer than half, so INCONCLUSIVE.
    units = [{"pred_0": "T%d" % i, "observed": ("T%d" % i) if i < 2 else ("X%d" % i)} for i in range(8)]
    sc = M.score(units, "pred_0")
    assert sc["matches"] == 2
    assert M.verdict(sc) == "INCONCLUSIVE"


def test_load_observed_doc_and_literal_rules_on_a_synthetic_table(tmp_path):
    geo2 = tmp_path / "g2.json"
    geo2.write_text(json.dumps({"blocks": {"GEO2.DAX/20": {"values": [
        {"value": 128, "status": "specific", "conflict": False,
         "doc_rule": {"conflict": False, "strings": ["ONE."]},
         "strings": [{"text": "ONE.", "generic_prompt": False}]},
        {"value": 131, "status": "specific", "conflict": False,
         "doc_rule": {"conflict": False, "strings": ["FULL TEXT."]},
         "strings": [{"text": "(WHAT DO YOU DO?)", "generic_prompt": True},
                     {"text": "FULL TEXT.", "generic_prompt": False}]},
        {"value": 149, "status": "generic-only", "conflict": False,
         "doc_rule": {"conflict": False, "strings": []}, "strings": []}]}}}))
    doc = {u["value"]: u for u in M.load_observed(geo2, None, "doc")}
    assert set(doc) == {128, 131}
    assert doc[131]["observed"] == "FULL TEXT."
    lit = M.load_observed(geo2, None, "literal")
    assert [u["value"] for u in lit] == [128]


def test_output_folder_must_sit_under_a_data_folder(tmp_path):
    with pytest.raises(M.ToolError):
        M.check_out(tmp_path / "out", None)
    ok = tmp_path / "data" / "x"
    assert M.check_out(ok, None) == ok.resolve()


def test_output_folder_must_not_be_inside_the_install(tmp_path):
    install = tmp_path / "data" / "install"
    with pytest.raises(M.ToolError):
        M.check_out(install / "out", install)


def test_cli_refuses_an_output_folder_without_data(tmp_path):
    rc = M.main(["--install", str(tmp_path), "--ecl", "ECL1", "--block", "18",
                 "--out", str(tmp_path / "out")])
    assert rc == 2


# ---- real install (skips without it) ----------------------------------------

REAL = pytest.mark.skipif(not (RETAIL.is_dir() and GEO2_TABLE.is_file() and GEO1_TABLE.is_file()),
                          reason="needs the retail POOLRAD folder and the two observed-text tables")


@REAL
def test_real_install_maps_both_blocks_and_gives_the_recorded_verdict(monkeypatch):
    monkeypatch.setattr(M, "IF_RULE", "skip-exit")
    doc = M.run_all(RETAIL, [(1, 18), (2, 20)], 0x98FE, GEO2_TABLE, GEO1_TABLE)
    b1 = next(b for b in doc["blocks"] if b["ecl"] == 1)
    b2 = next(b for b in doc["blocks"] if b["ecl"] == 2)
    rec1 = next(r for r in b1["on_goto"] if r["offset"] == 0x1C2)
    rec2 = next(r for r in b2["on_goto"] if r["offset"] == 0xCB)
    assert rec1["chain"] == "direct" and len(b1["maps"][0]["entries"]) == 12
    assert rec2["chain"] == "loop" and len(b2["maps"][0]["entries"]) == 21
    assert doc["scoring"]["zero_based"]["n"] == 20
    assert doc["scoring"]["zero_based"]["matches"] == 16
    assert doc["verdict"] == "PASS"
