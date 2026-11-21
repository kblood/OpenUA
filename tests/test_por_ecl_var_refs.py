"""Tests for tools/por_ecl_var_refs.py (T2.17; hypothesis, playable: false).

Synthetic DAX and ECL blocks are built in memory (writers copied in shape from
tests/test_por_ecl_event_dispatch.py). The real-install test runs only when OPENUA_POR_INSTALL
names a PoR install folder that holds ECL1.DAX and ECL2.DAX, and it is skipped otherwise.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_var_refs as V  # noqa: E402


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
        v = c - 0x40 if 0x41 <= c <= 0x5F else c
        vals.append(v)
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
    """A 3-byte memory reference (code 0x01): word = (val << 8) | high, little-endian."""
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


# A small body: one COMPARE on the primary word against literal 130, one COMPARE on the facing
# neighbour (-2), an ADD with a runtime pointer on the primary word and a memory reference on +1,
# a literal imm16 equal to the primary word (must be excluded), a PRINTCLEAR string, then EXIT.
BODY_MIXED = (
    bytes([0x03]) + mem(0xC04F) + lit8(130)            # 0x00 COMPARE primary vs 130
    + bytes([0x19])                                    # 0x06 IF_GT
    + bytes([0x03]) + mem(0xC04D) + lit8(7)            # 0x07 COMPARE facing (-2)
    + bytes([0x04]) + memcode(0x81, 0xC04F) + lit8(1) + mem(0xC050)  # 0x0E ADD (81, 00, 01)
    + bytes([0x03]) + memcode(0x02, 0xC04F) + lit8(9)  # 0x1A COMPARE literal imm16 = primary (excluded)
    + bytes([0x12]) + strop("HELLO")                   # PRINTCLEAR string
    + bytes([0x00])                                    # EXIT
)


def test_candidate_table_documented_pairs():
    rows = {r["delta"]: r for r in V.candidate_table()}
    assert rows[0]["linear"] == 0x01B4B1 and rows[0]["ds_offset"] == 0x6AB1
    assert rows[0]["ecl_word"] == 0xC04F
    assert rows[-2]["ecl_word"] == 0xC04D and rows[-2]["ds_offset"] == 0x6AAF
    assert rows[-1]["ecl_word"] == 0xC04E
    assert "facing" in rows[-2]["basis"]
    assert "extrapolated" in rows[1]["basis"] and rows[1]["ecl_word"] == 0xC050
    assert "extrapolated" in rows[2]["basis"] and rows[2]["ecl_word"] == 0xC051


def test_control_table_is_the_documented_party_bytes():
    rows = V.control_table()
    got = {r["linear"]: (r["ds_offset"], r["ecl_word"]) for r in rows}
    assert got == {0x1B4AD: (0x6AAD, 0xC04B), 0x1B4AE: (0x6AAE, 0xC04C), 0x1B4AF: (0x6AAF, 0xC04D)}


def test_base_check_accepts_live_and_rejects_static():
    live = V.base_check(V.BASES[0])
    static = V.base_check(V.BASES[1])
    assert live["accepted"] is True
    assert live["linear_base"] == 0x14A00
    assert live["position_bytes"]["x"]["ds_offset"] == 0x6AAD
    assert live["target_ds_offset"] == 0x6AB1
    assert static["accepted"] is False
    assert static["position_bytes"]["x"]["ds_offset"] == 0xECED


def test_scan_finds_primary_neighbour_and_excludes_literals():
    block = block_bytes(BODY_MIXED)
    res = V.scan_block("T/1", block)
    assert res["stop"]["kind"] == "end-of-block"
    by_match = res["hits_by_match"]
    assert by_match == {"neighbour -2": 1, "primary": 2, "neighbour +1": 1}
    primary = [h for h in res["hits"] if h["match"] == "primary"]
    assert [h["mnemonic"] for h in primary] == ["COMPARE", "ADD"]
    assert primary[0]["slot_role"] == "operand" and primary[0]["operand"].startswith("0x01")
    assert primary[1]["operand"].startswith("0x81")  # runtime pointer, still address-like
    assert res["literal_equal_excluded"] == 1
    assert res["compare_like_primary_hits"] == 1
    assert res["primary_hits"] == 2
    assert res["id_range_compares_on_candidate"] == 1  # COMPARE against literal 130


def test_hit_lists_next_four_and_first_string_after():
    block = block_bytes(BODY_MIXED)
    res = V.scan_block("T/1", block)
    first = res["hits"][0]
    assert first["offset_hex"] == "0x%04X" % E.ECL_HEADER_LEN
    assert [n["mnemonic"] for n in first["next"]] == ["IF_GT", "COMPARE", "ADD", "COMPARE"]
    fs = first["first_string_after"]
    assert fs is not None and fs["candidate_text"].startswith("HELLO")
    assert fs["accepted"] is False


def test_id_range_compare_reads_candidate_only_when_word_matches():
    body = (bytes([0x03]) + mem(0x6DC7) + lit8(128)    # id 128 read from another word
            + bytes([0x03]) + mem(0xC04F) + lit8(130)  # id 130 read from the candidate word
            + bytes([0x00]))
    res = V.scan_block("T/2", block_bytes(body))
    comps = res["id_range_compares"]
    assert [c["literal_ids"] for c in comps] == [[128], [130]]
    assert [c["reads_candidate_word"] for c in comps] == [False, True]
    assert res["id_range_compares_on_candidate"] == 1


def test_verdict_found_needs_a_compare_like_primary_reference():
    compare_block = V.scan_block("T/3", block_bytes(BODY_MIXED))
    assert V.verdict(["live-DS-0x14A0"], [compare_block])["label"] == "found"
    add_only = bytes([0x04]) + memcode(0x81, 0xC04F) + lit8(1) + mem(0x6DC7) + bytes([0x00])
    res = V.scan_block("T/4", block_bytes(add_only))
    assert res["primary_hits"] == 1 and res["compare_like_primary_hits"] == 0
    assert V.verdict(["live-DS-0x14A0"], [res])["label"] == "inconclusive"


def test_verdict_not_found_and_coverage_rule():
    quiet = V.scan_block("T/5", block_bytes(bytes([0x03]) + mem(0x6DC7) + lit8(5) + bytes([0x00])))
    assert V.verdict(["live-DS-0x14A0"], [quiet])["label"] == "not found"
    # An unknown opcode early in the body stops the walk: coverage is too low for "not found".
    stopped = V.scan_block("T/6", block_bytes(bytes([0x00]) + bytes([0xFF]) * 40))
    assert stopped["coverage"] < V.COVERAGE_MIN
    assert V.verdict(["live-DS-0x14A0"], [stopped])["label"] == "inconclusive"


def test_no_accepted_base_is_inconclusive():
    quiet = V.scan_block("T/7", block_bytes(bytes([0x00])))
    v = V.verdict([], [quiet])
    assert v["label"] == "inconclusive" and "no base" in v["reason"]


def _install(tmp_path: Path, ecl2_body: bytes, ecl1_body: bytes) -> Path:
    root = tmp_path / "install"
    root.mkdir()
    (root / "ECL2.DAX").write_bytes(make_dax([(20, block_bytes(ecl2_body))]))
    (root / "ECL1.DAX").write_bytes(make_dax([(18, block_bytes(ecl1_body))]))
    return root


def test_run_document_is_hypothesis_and_not_playable(tmp_path):
    install = _install(tmp_path, BODY_MIXED, BODY_MIXED)
    blocks = [("ECL2/20", (install / "ECL2.DAX").read_bytes(), 20, None),
              ("ECL1/18", (install / "ECL1.DAX").read_bytes(), 18, None)]
    doc = V.run(blocks)
    assert doc["schema"] == V.SCHEMA and doc["status"] == "hypothesis"
    assert doc["playable"] is False and doc["accepted"] is False and doc["runtime_verified"] is False
    assert doc["verdict"]["label"] == "found"
    assert [b["label"] for b in doc["blocks"]] == ["ECL2/20", "ECL1/18"]
    assert any("not the event id" in x or "identification" in x for x in doc["not_claimed"])
    assert "0xC04F" in doc["verdict"]["reason"]


def test_cli_writes_json_and_markdown_deterministically(tmp_path):
    install = _install(tmp_path, BODY_MIXED, BODY_MIXED)
    out1 = tmp_path / "out1"
    out2 = tmp_path / "out2"
    assert V.main(["--install", str(install), "-o", str(out1)]) == 0
    assert V.main(["--install", str(install), "-o", str(out2)]) == 0
    j1 = (out1 / V.JSON_NAME).read_text(encoding="utf-8")
    assert j1 == (out2 / V.JSON_NAME).read_text(encoding="utf-8")
    doc = json.loads(j1)
    assert doc["playable"] is False
    assert str(tmp_path) not in j1  # no absolute paths
    md = (out1 / V.MD_NAME).read_text(encoding="utf-8")
    assert "Verdict: found" in md and "playable" in md and "Not established" in md


def test_cli_refuses_output_inside_the_install(tmp_path):
    install = _install(tmp_path, BODY_MIXED, BODY_MIXED)
    assert V.main(["--install", str(install), "-o", str(install / "out")]) == 2
    assert not (install / "out").exists()


def test_cli_refuses_missing_block(tmp_path):
    root = tmp_path / "install"
    root.mkdir()
    (root / "ECL2.DAX").write_bytes(make_dax([(9, block_bytes(BODY_MIXED))]))
    (root / "ECL1.DAX").write_bytes(make_dax([(18, block_bytes(BODY_MIXED))]))
    assert V.main(["--install", str(root), "-o", str(tmp_path / "o")]) == 2


def test_render_md_states_limits():
    doc = V.run([("ECL2/20", make_dax([(20, block_bytes(BODY_MIXED))]), 20, None),
                 ("ECL1/18", make_dax([(18, block_bytes(BODY_MIXED))]), 18, None)])
    md = V.render_md(doc)
    assert "## Verdict: found" in md
    assert "identification" in md
    assert "static-DS-0x0C7C" in md and "accepted" in md.lower()


# ---- real install (skipped without OPENUA_POR_INSTALL) ------------------------

REAL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not REAL, reason="OPENUA_POR_INSTALL not set")
def test_real_install_counts_and_verdict(tmp_path):
    out = tmp_path / "real"
    assert V.main(["--install", REAL, "-o", str(out)]) == 0
    doc = json.loads((out / V.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["bases_accepted"] == ["live-DS-0x14A0"]
    blocks = {b["label"]: b for b in doc["blocks"]}
    assert blocks["ECL2/20"]["instructions"] == 762
    assert blocks["ECL1/18"]["instructions"] == 629
    assert blocks["ECL1/18"]["compare_like_primary_hits"] == 3
    assert blocks["ECL2/20"]["primary_hits"] == 2
    assert doc["verdict"]["label"] == "found"
    assert doc["playable"] is False
