"""Tests for tools/por_ecl_masked_dispatch.py (T2.18; hypothesis M, playable: false).

Synthetic DAX and ECL blocks are built in memory (writers copied in shape from
tests/test_por_ecl_var_refs.py). The real-install tests run only when OPENUA_POR_INSTALL names a
PoR install folder that holds ECL1.DAX and ECL2.DAX, and they are skipped otherwise.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_event_dispatch as D  # noqa: E402
import por_ecl_masked_dispatch as M  # noqa: E402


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
    """A 3-byte memory reference (code 0x01)."""
    return bytes([0x01, word & 0xFF, (word >> 8) & 0xFF])


def memcode(code: int, word: int) -> bytes:
    return bytes([code, word & 0xFF, (word >> 8) & 0xFF])


def lit8(v: int) -> bytes:
    return bytes([0x00, v])


def block_bytes(body: bytes) -> bytes:
    header = b"\x88\x13" + b"".join(bytes([0x01, 0x01]) + (0x9914 + 4 * k).to_bytes(2, "little")
                                     for k in range(5))
    assert len(header) == E.ECL_HEADER_LEN
    return header + body


def _text(oid: int) -> str:
    return next(t for o, _, t in D.OBSERVED[(2, 20)] if o == oid)


AND_7F = bytes([0x2F]) + mem(0xC04F) + lit8(0x7F) + mem(0x6E79)   # the T2.18 shape
EXIT = bytes([0x00])
RET = bytes([0x13])


def _dispatch_body(texts, lits=(0, 1, 2)):
    """AND 0xC04F/0x7F, then for each literal: COMPARE mem vs L, PRINTCLEAR text, then EXIT."""
    body = AND_7F
    for L, t in zip(lits, texts):
        body += bytes([0x03]) + mem(0x6E79) + lit8(L)
        body += bytes([0x12]) + strop(t)
    return body + EXIT


SUPPORTED_BODY = _dispatch_body([_text(128), _text(129), _text(130)])
CONTRADICTED_BODY = _dispatch_body(["HELLO THERE", "NOT THIS ONE", "NOR THIS"])
QUIET_BODY = EXIT


# ---- operand helpers ---------------------------------------------------------

def test_mask_target_and_known_map_are_the_documented_values():
    assert M.TARGET_WORD == 0xC04F and M.MASK == 0x7F and M.AND_OPCODE == 0x2F
    assert M.WINDOW == 40 and M.LITERALS == tuple(range(14))
    assert sorted(M.KNOWN_BY_LITERAL) == [0, 1, 2, 9, 13]
    assert M.KNOWN_BY_LITERAL[9][0] == 137 and M.KNOWN_BY_LITERAL[13][0] == 141


def test_literal_and_memory_helpers():
    assert M.literal_value({"code": 0x00, "high": 0x7F}) == 0x7F
    assert M.literal_value({"code": 0x02, "word": 0x7F}) == 0x7F
    assert M.literal_value({"code": 0x01, "word": 0x7F}) is None
    assert M.memory_word({"code": 0x81, "word": 0xC04F}) == 0xC04F
    assert M.memory_word({"code": 0x00, "high": 0x4F}) is None


# ---- AND detection and slots -------------------------------------------------

def test_and_with_memory_target_and_literal_mask_is_found_with_slots():
    res = M.scan_block("T/1", block_bytes(SUPPORTED_BODY))
    assert res["and_total"] == 1 and res["and_reading_target"] == 1
    assert res["and_with_literal_7f"] == 1 and res["and_hits"] == 1
    h = res["ands"][0]
    assert h["offset_hex"] == "0x%04X" % E.ECL_HEADER_LEN
    assert h["target_slots"] == [0] and h["mask_slots"] == [1]
    assert h["other_memory_words"] == ["0x6E79"]
    assert h["destination"].startswith("not established")


def test_and_with_imm16_mask_is_found_and_order_does_not_matter():
    body = (bytes([0x2F]) + bytes([0x02, 0x7F, 0x00]) + mem(0xC04F) + mem(0x6E79)  # imm16 7F first
            + EXIT)
    res = M.scan_block("T/2", block_bytes(body))
    assert res["and_hits"] == 1
    assert res["ands"][0]["mask_slots"] == [0] and res["ands"][0]["target_slots"] == [1]


def test_and_without_the_mask_or_the_target_is_not_a_hit():
    no_mask = bytes([0x2F]) + mem(0xC04F) + lit8(0x0F) + mem(0x6E79) + EXIT
    no_target = bytes([0x2F]) + mem(0x6DC7) + lit8(0x7F) + mem(0x6E79) + EXIT
    for body in (no_mask, no_target):
        res = M.scan_block("T/3", block_bytes(body))
        assert res["and_hits"] == 0
    assert M.scan_block("T/3", block_bytes(no_mask))["and_total"] == 1


# ---- window, compares, first string -----------------------------------------

def test_window_holds_the_next_forty_instructions_only():
    inside = bytes([0x2F]) + mem(0xC04F) + lit8(0x7F) + mem(0x6E79) + RET * 39 \
        + bytes([0x03]) + mem(0x6E79) + lit8(0) + EXIT
    outside = bytes([0x2F]) + mem(0xC04F) + lit8(0x7F) + mem(0x6E79) + RET * 40 \
        + bytes([0x03]) + mem(0x6E79) + lit8(0) + EXIT
    h_in = M.scan_block("T/4", block_bytes(inside))["ands"][0]
    h_out = M.scan_block("T/4", block_bytes(outside))["ands"][0]
    assert h_in["compare_like_in_window"] == 1 and h_in["window"]["complete"] is True
    assert h_out["compare_like_in_window"] == 0
    assert h_out["literal_table"][0]["compares_in_window"] == 0


def test_first_compare_and_first_string_distance_per_literal():
    res = M.scan_block("T/5", block_bytes(SUPPORTED_BODY))
    h = res["ands"][0]
    rows = {r["literal"]: r for r in h["literal_table"]}
    assert rows[0]["first_compare"]["mnemonic"] == "COMPARE"
    assert rows[0]["first_string"]["distance"] == 1          # the PRINTCLEAR directly after the compare
    assert rows[0]["first_string"]["text"].startswith(_text(128))
    assert rows[0]["known_id"] == 128 and rows[0]["level"] == "equal" and rows[0]["matched"] is True
    assert rows[2]["known_id"] == 130 and rows[2]["matched"] is True
    assert rows[5]["compares_in_window"] == 0 and rows[5]["known_id"] is None
    assert h["tested_ids"] == [128, 129, 130] and h["matched_ids"] == [128, 129, 130]


def test_compare_literal_outside_zero_to_thirteen_is_not_tabled():
    body = bytes([0x2F]) + mem(0xC04F) + lit8(0x7F) + mem(0x6E79) \
        + bytes([0x03]) + mem(0x6E79) + lit8(20) + EXIT
    h = M.scan_block("T/6", block_bytes(body))["ands"][0]
    assert h["compare_like_in_window"] == 1          # the compare is listed
    assert all(r["compares_in_window"] == 0 for r in h["literal_table"])


def test_on_goto_counts_only_its_selector_not_the_count():
    # ON_GOTO: selector literal 1 (operand 0), count literal 3 (operand 1, three entries follow).
    body = bytes([0x2F]) + mem(0xC04F) + lit8(0x7F) + mem(0x6E79) \
        + bytes([0x25]) + lit8(1) + lit8(3) + mem(0x9914) + mem(0x9914) + mem(0x9914) + EXIT
    h = M.scan_block("T/7", block_bytes(body))["ands"][0]
    cmp_ = [c for c in h["compares"] if c["mnemonic"] == "ON_GOTO"][0]
    assert [x["value"] for x in cmp_["literals"]] == [1]
    assert h["literal_table"][1]["compares_in_window"] == 1
    assert h["literal_table"][3]["compares_in_window"] == 0   # the count is not a comparison
    assert len([b for b in h["branches"] if b["mnemonic"] == "ON_GOTO"]) == 3


def test_distance_cap_is_a_threshold_not_a_match_rule():
    far = AND_7F + bytes([0x03]) + mem(0x6E79) + lit8(0) + RET * 12 \
        + bytes([0x12]) + strop(_text(128)) + EXIT
    near = _dispatch_body([_text(128)], lits=(0,))
    h = M.scan_block("T/8", block_bytes(far))["ands"][0]
    row = {r["literal"]: r for r in h["literal_table"]}[0]
    assert row["level"] == "equal" and row["string_distance"] == 13
    assert row["matched"] is False            # beyond MATCH_MAX_DISTANCE
    assert h["equal_any_distance_ids"] == [128] and h["matched_ids"] == []
    assert M.scan_block("T/8", block_bytes(near))["ands"][0]["matched_ids"] == [128]


def test_branch_entries_list_goto_targets_and_the_if_before_them():
    body = AND_7F + bytes([0x03]) + mem(0x6E79) + lit8(0) + bytes([0x16]) \
        + bytes([0x01]) + mem(0x9914) + bytes([0x25]) + lit8(1) + lit8(1) + mem(0x9920) + EXIT
    h = M.scan_block("T/9", block_bytes(body))["ands"][0]
    gotos = [b for b in h["branches"] if b["mnemonic"] == "GOTO"]
    assert len(gotos) == 1
    assert gotos[0]["target_vaddr_hex"] == "0x9914"
    assert gotos[0]["conditional_offset_hex"] == "0x0016"   # (0x9914 - 0x98FE) mod 65536
    assert gotos[0]["after"] == "IF_EQ"
    on = [b for b in h["branches"] if b["mnemonic"] == "ON_GOTO"]
    assert on and on[0]["target_vaddr_hex"] == "0x9920"


# ---- verdict -----------------------------------------------------------------

def test_verdict_supported_needs_three_matches_within_the_cap():
    res = M.run([("ECL2/20", make_dax([(20, block_bytes(SUPPORTED_BODY))]), 20, None),
                 ("ECL1/18", make_dax([(18, block_bytes(QUIET_BODY))]), 18, None)])
    assert res["verdict"]["label"] == "supported"
    assert res["verdict"]["sensitivity_no_distance_cap"]["label"] == "supported"


def test_verdict_contradicted_when_three_literals_have_compares_but_strings_differ():
    res = M.run([("ECL2/20", make_dax([(20, block_bytes(CONTRADICTED_BODY))]), 20, None),
                 ("ECL1/18", make_dax([(18, block_bytes(QUIET_BODY))]), 18, None)])
    assert res["verdict"]["label"] == "contradicted"
    assert "3 known literal(s)" in res["verdict"]["reason"]
    assert "0 match" in res["verdict"]["reason"]


def test_verdict_inconclusive_without_an_and_or_without_known_compares():
    no_and = M.run([("ECL2/20", make_dax([(20, block_bytes(QUIET_BODY))]), 20, None),
                    ("ECL1/18", make_dax([(18, block_bytes(QUIET_BODY))]), 18, None)])
    assert no_and["verdict"]["label"] == "inconclusive" and "no AND" in no_and["verdict"]["reason"]
    no_cmp = _dispatch_body([_text(128)], lits=(20,))  # compares only on literal 20 (not masked)
    res = M.run([("ECL2/20", make_dax([(20, block_bytes(no_cmp))]), 20, None),
                 ("ECL1/18", make_dax([(18, block_bytes(QUIET_BODY))]), 18, None)])
    assert res["verdict"]["label"] == "inconclusive"
    assert "no compare on a known literal" in res["verdict"]["reason"]


def test_verdict_inconclusive_with_fewer_than_three_known_literals_tested():
    one = _dispatch_body([_text(128)], lits=(0,))
    res = M.run([("ECL2/20", make_dax([(20, block_bytes(one))]), 20, None),
                 ("ECL1/18", make_dax([(18, block_bytes(QUIET_BODY))]), 18, None)])
    assert res["verdict"]["label"] == "inconclusive"
    assert "1 known literal(s) have a compare" in res["verdict"]["reason"]
    assert "3 needed to test" in res["verdict"]["reason"]


def test_run_document_is_hypothesis_and_not_playable():
    res = M.run([("ECL2/20", make_dax([(20, block_bytes(SUPPORTED_BODY))]), 20, None),
                 ("ECL1/18", make_dax([(18, block_bytes(QUIET_BODY))]), 18, None)])
    assert res["schema"] == M.SCHEMA and res["status"] == "hypothesis"
    assert res["playable"] is False and res["accepted"] is False and res["runtime_verified"] is False
    assert any("linear" in x or "control flow" in x for x in res["not_claimed"])
    assert any("destination" in x for x in res["not_established"])
    md = M.render_md(res)
    assert "## Verdict: supported" in md and "playable" in md and "Not established" in md


# ---- CLI -----------------------------------------------------------------------

def _install(tmp_path: Path, ecl2_body: bytes, ecl1_body: bytes) -> Path:
    root = tmp_path / "install"
    root.mkdir()
    (root / "ECL2.DAX").write_bytes(make_dax([(20, block_bytes(ecl2_body))]))
    (root / "ECL1.DAX").write_bytes(make_dax([(18, block_bytes(ecl1_body))]))
    return root


def test_cli_writes_json_and_markdown_deterministically(tmp_path):
    install = _install(tmp_path, SUPPORTED_BODY, QUIET_BODY)
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    assert M.main(["--install", str(install), "-o", str(out1)]) == 0
    assert M.main(["--install", str(install), "-o", str(out2)]) == 0
    j1 = (out1 / M.JSON_NAME).read_text(encoding="utf-8")
    assert j1 == (out2 / M.JSON_NAME).read_text(encoding="utf-8")
    doc = json.loads(j1)
    assert doc["playable"] is False and doc["verdict"]["label"] == "supported"
    assert str(tmp_path) not in j1  # no absolute paths
    md = (out1 / M.MD_NAME).read_text(encoding="utf-8")
    assert "Verdict: supported" in md and "playable" in md
    assert str(tmp_path) not in md


def test_cli_refuses_output_inside_the_install(tmp_path):
    install = _install(tmp_path, SUPPORTED_BODY, QUIET_BODY)
    assert M.main(["--install", str(install), "-o", str(install / "out")]) == 2
    assert not (install / "out").exists()


def test_cli_refuses_missing_block(tmp_path):
    root = tmp_path / "install"
    root.mkdir()
    (root / "ECL2.DAX").write_bytes(make_dax([(9, block_bytes(SUPPORTED_BODY))]))
    (root / "ECL1.DAX").write_bytes(make_dax([(18, block_bytes(QUIET_BODY))]))
    assert M.main(["--install", str(root), "-o", str(tmp_path / "o")]) == 2


# ---- real install (skipped unless OPENUA_POR_INSTALL names a PoR folder) -----

INSTALL = os.environ.get("OPENUA_POR_INSTALL")


def _has_ecl(n: int) -> bool:
    if not INSTALL:
        return False
    root = Path(INSTALL)
    return (root / ("ECL%d.DAX" % n)).is_file() or (root / "POOLRAD" / ("ECL%d.DAX" % n)).is_file()


@pytest.mark.skipif(not (_has_ecl(2) and _has_ecl(1)),
                    reason="OPENUA_POR_INSTALL not set or ECL1/ECL2.DAX not found")
def test_real_install_ands_and_verdict(tmp_path):
    out = tmp_path / "out"
    assert M.main(["--install", INSTALL, "-o", str(out)]) == 0
    doc = json.loads((out / M.JSON_NAME).read_text(encoding="utf-8"))
    by = {b["label"]: b for b in doc["blocks"]}
    assert by["ECL2/20"]["instructions"] == 762 and by["ECL2/20"]["coverage"] == 0.9993
    assert by["ECL1/18"]["instructions"] == 629 and by["ECL1/18"]["coverage"] == 0.9903
    assert [h["offset_hex"] for h in by["ECL1/18"]["ands"]] == ["0x01B9"]
    assert [h["offset_hex"] for h in by["ECL2/20"]["ands"]] == ["0x006D", "0x0089"]
    assert doc["playable"] is False
    assert doc["verdict"]["label"] == "contradicted"
