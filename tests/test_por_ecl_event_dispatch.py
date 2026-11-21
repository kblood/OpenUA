"""Tests for tools/por_ecl_event_dispatch.py (hypothesis D, playable: false).

Synthetic fixtures by default (DAX, ECL and operand writers copied in shape from
tests/test_por_ecl_entry_table.py). The real-install check runs only when
OPENUA_POR_INSTALL names a PoR install folder that holds ECL2.DAX and ECL1.DAX, and it is
skipped otherwise.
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

TEST_VBASE = 0x8000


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
    """Test-only PoR 6-bit encoder (char = v + 0x40 for v <= 0x1F, else v). Uppercase only."""
    vals = []
    for ch in text:
        c = ord(ch)
        v = c - 0x40 if 0x41 <= c <= 0x5F else c
        assert 1 <= v <= 0x3F, "unencodable character %r" % ch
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


def lit(v: int) -> bytes:
    """Code 0x00, literal imm8 (value = high)."""
    return bytes([0x00, v & 0xFF])


def lit16(v: int) -> bytes:
    """Code 0x02, literal imm16 (value = word = (val << 8) | high)."""
    return bytes([0x02, v & 0xFF, (v >> 8) & 0xFF])


def mem(word: int) -> bytes:
    """Code 0x01, memory reference (value is an address, not a constant)."""
    return bytes([0x01, word & 0xFF, (word >> 8) & 0xFF])


def rtp(word: int) -> bytes:
    """Code 0x81, runtime pointer (value = word, not dereferenced; not a constant)."""
    return bytes([0x81, word & 0xFF, (word >> 8) & 0xFF])


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


def ecl_block(body: bytes, offsets=(22, 22, 22, 22, 22), vbase: int = TEST_VBASE) -> bytes:
    """Magic + five far pointers (segment 0x0101, vaddr vbase + offset) + body."""
    head = bytearray(b"\x88\x13")
    for off in offsets:
        head += b"\x01\x01" + (vbase + off).to_bytes(2, "little")
    return bytes(head) + body


def run_on(body: bytes, ids, observed=(), offsets=(22, 22, 22, 22, 22), nxt=6,
           vbase=TEST_VBASE):
    block = ecl_block(body, offsets, vbase)
    dax = make_dax([(20, block)])
    return D.run(dax, "ECL2.DAX", 20, None, list(ids), nxt, vbase, list(observed), "")


def flagged_at(doc, offset):
    return next(r for r in doc["flagged"] if r["offset"] == offset)


def write_dax(tmp_path: Path, block: bytes, bid: int = 20, name: str = "ECL2.DAX") -> Path:
    p = tmp_path / "src" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_dax([(bid, block)]))
    return p


# ---- id parsing is the entry-table parser ----------------------------------

def test_default_ids_are_128_to_141():
    import por_ecl_entry_table as T
    assert T.parse_ids(D.DEFAULT_IDS) == list(range(128, 142))


# ---- which instructions are listed -----------------------------------------

def test_compare_like_classes_are_listed_and_other_opcodes_are_not():
    body = (ins(0x03, mem(0x0100), lit(5))          # COMPARE
            + ins(0x16)                              # IF_EQ (no operands)
            + ins(0x25, lit(1), lit(1), lit(0x20))   # ON_GOTO selector 1, count 1, one entry
            + ins(0x2A, lit(3), mem(0x0100), mem(0x0101))  # GETTABLE
            + ins(0x01, lit16(0x0080))               # GOTO (jump target, not a constant)
            + ins(0x0E, lit(7))                      # PICTURE: not compare-like
            + ins(0x00))
    doc = run_on(body, range(128, 142))
    mn = [r["mnemonic"] for r in doc["listing"]]
    assert mn == ["COMPARE", "IF_EQ", "ON_GOTO", "GETTABLE", "GOTO"]
    cls = {r["mnemonic"]: r["class"] for r in doc["listing"]}
    assert cls["COMPARE"] == "compare" and cls["IF_EQ"] == "compare"
    assert cls["ON_GOTO"] == "table-branch" and cls["GETTABLE"] == "lookup"
    assert cls["GOTO"] == "branch"
    assert doc["counts"]["compare_like"]["branch"] == 1


def test_branch_targets_are_never_flagged():
    body = ins(0x01, lit16(130)) + ins(0x02, lit16(130)) + ins(0x00)
    doc = run_on(body, range(128, 142))
    assert doc["flagged"] == []
    assert doc["counts"]["compare_like"]["branch"] == 2


# ---- which operands are constants ------------------------------------------

def test_literal_imm8_in_range_is_flagged_as_constant():
    doc = run_on(ins(0x03, mem(0x0100), lit(130)) + ins(0x00), range(128, 142))
    r = flagged_at(doc, 22)
    assert [c["value"] for c in r["constants"]] == [130]
    assert r["constants"][0]["kind"] == "literal-imm8"
    assert r["constants"][0]["slot"] == 1


def test_literal_imm16_in_range_is_flagged_as_constant():
    doc = run_on(ins(0x03, mem(0x0100), lit16(137)) + ins(0x00), range(128, 142))
    r = flagged_at(doc, 22)
    assert r["constants"][0]["value"] == 137
    assert r["constants"][0]["kind"] == "literal-imm16"


def test_constant_in_slot_zero_is_flagged():
    doc = run_on(ins(0x03, lit(129), mem(0x0100)) + ins(0x00), range(128, 142))
    r = flagged_at(doc, 22)
    assert r["constants"][0]["slot"] == 0 and r["constants"][0]["value"] == 129


def test_memory_reference_with_id_value_is_not_a_constant():
    doc = run_on(ins(0x03, mem(128), lit(5)) + ins(0x00), range(128, 142))
    assert doc["flagged"] == []


def test_runtime_pointer_with_id_value_is_not_a_constant():
    doc = run_on(ins(0x03, rtp(128), lit(5)) + ins(0x00), range(128, 142))
    assert doc["flagged"] == []


def test_byte_0x80_as_a_value_is_a_literal_only_in_a_literal_slot():
    # A literal imm8 whose value is 0x80 is a constant (128); a string operand (code 0x80)
    # with the same byte count is not a numeric constant and carries no value.
    doc = run_on(ins(0x03, mem(0x0100), lit(0x80)) + ins(0x00), range(128, 142))
    assert [c["value"] for c in flagged_at(doc, 22)["constants"]] == [128]
    doc2 = run_on(ins(0x11, strop("ABC")) + ins(0x03, mem(0x0100), lit(5)) + ins(0x00),
                  range(128, 142))
    assert doc2["flagged"] == []


def test_out_of_range_literal_is_not_flagged():
    doc = run_on(ins(0x03, mem(0x0100), lit(127)) + ins(0x03, mem(0x0100), lit(142))
                 + ins(0x00), range(128, 142))
    assert doc["flagged"] == []


def test_on_goto_selector_is_compared_but_count_and_entries_are_not():
    # selector literal 130; count literal 1 (not compared); entry literal 131 (not compared)
    body = ins(0x25, lit(130), lit(1), lit(131)) + ins(0x00)
    doc = run_on(body, range(128, 142))
    r = flagged_at(doc, 22)
    assert [c["slot"] for c in r["constants"]] == [0]
    assert [c["value"] for c in r["constants"]] == [130]
    assert doc["counts"]["literal_id_range_by_mnemonic_any_instruction"] == {"ON_GOTO": 1}


def test_on_goto_count_in_range_is_not_a_compare():
    body = ins(0x25, mem(0x0100), lit(128)) + ins(0x00)
    doc = run_on(body, range(128, 142))
    assert doc["flagged"] == []


# ---- entry slot ranges and walk position -----------------------------------

def test_flagged_position_maps_to_the_slot_whose_linear_range_holds_it():
    offsets = (22, 40, 60, 80, 100)
    body = bytes(40 - 22) + ins(0x03, mem(0x0100), lit(133)) + ins(0x00)  # compare at 40
    doc = run_on(body, range(128, 142), offsets=offsets)
    r = flagged_at(doc, 40)
    assert r["entry_slot"]["slot"] == 1
    assert r["entry_slot"]["slot_offset"] == 40
    assert r["entry_slot"]["range_end"] == 60


def test_last_slot_range_is_open_ended():
    offsets = (22, 40, 60, 80, 100)
    body = bytes(100 - 22) + ins(0x03, mem(0x0100), lit(128)) + ins(0x00)
    doc = run_on(body, range(128, 142), offsets=offsets)
    r = flagged_at(doc, 100)
    assert r["entry_slot"]["slot"] == 4 and r["entry_slot"]["range_end"] is None


def test_position_before_every_slot_is_labelled():
    offsets = (30, 40, 60, 80, 100)
    doc = run_on(ins(0x03, mem(0x0100), lit(128)) + bytes(10) + ins(0x00), range(128, 142),
                 offsets=offsets)
    r = flagged_at(doc, 22)
    assert r["entry_slot"]["label"] == "before-slots" and r["entry_slot"]["slot"] is None


# ---- next instructions and the first string after --------------------------

def test_next_instructions_are_listed_in_walk_order():
    body = (ins(0x03, mem(0x0100), lit(128)) + ins(0x16) + ins(0x01, lit16(0x0090))
            + ins(0x0E, lit(1)) + ins(0x12, strop("HELLO THERE")) + ins(0x00))
    doc = run_on(body, range(128, 142), nxt=4)
    r = flagged_at(doc, 22)
    assert [n["mnemonic"] for n in r["next"]] == ["IF_EQ", "GOTO", "PICTURE", "PRINTCLEAR"]


def test_first_string_after_is_the_first_string_operand_reached():
    body = (ins(0x03, mem(0x0100), lit(128)) + ins(0x16) + ins(0x0E, lit(1))
            + ins(0x12, strop("FIRST LINE")) + ins(0x11, strop("SECOND")) + ins(0x00))
    doc = run_on(body, range(128, 142))
    fs = flagged_at(doc, 22)["first_string_after"]
    assert fs["candidate_text"] == "FIRST LINE"
    assert fs["mnemonic"] == "PRINTCLEAR"
    assert fs["distance"] == 3


def test_string_inside_the_compare_itself_is_not_the_first_string_after():
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x00)
    doc = run_on(body, range(128, 142))
    assert flagged_at(doc, 22)["first_string_after"] is None


# ---- string matching -------------------------------------------------------

@pytest.mark.parametrize("candidate,observed,level", [
    ("SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", "SEVERAL ORCS ARE ARGUING", "equal"),
    ("A LARGE ORC RAISES HIS HEAD AND SNARLS, AND MORE", "A LARGE ORC RAISES HIS HEAD AND SNARLS,", "equal"),
    ("XX SEVERAL ORCS ARE", "SEVERAL ORCS ARE", "contains"),
    ("GUARDS RUN", "GUARDS RUN TO INTERCEPT YOU.", "no"),
    (None, "GUARDS", "no"),
    ("", "GUARDS", "no"),
])
def test_match_level(candidate, observed, level):
    assert D.match_level(candidate, observed) == level


def test_observed_match_is_recorded_per_flagged_compare():
    body = ins(0x03, mem(0x0100), lit(130)) + ins(0x12, strop("A HEALTHY GOBLIN")) + ins(0x00)
    obs = [(130, "goblin", "A HEALTHY GOBLIN IS")]
    doc = run_on(body, range(128, 142), observed=obs)
    m = flagged_at(doc, 22)["observed_matches"]
    assert m == [{"id": 130, "label": "goblin", "level": "no"}]
    obs2 = [(130, "goblin", "A HEALTHY GOBLIN")]
    doc2 = run_on(body, range(128, 142), observed=obs2)
    assert flagged_at(doc2, 22)["observed_matches"][0]["level"] == "equal"


# ---- pre-registered verdict ------------------------------------------------

def test_verdict_contradicted_when_an_observed_id_has_no_literal_compare():
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x12, strop("ONE")) + ins(0x00)
    obs = [(128, "one", "ONE"), (130, "two", "TWO")]
    doc = run_on(body, range(128, 142), observed=obs)
    assert doc["verdict"]["label"] == "contradicted"
    assert "130" in doc["verdict"]["why"]


def test_verdict_supported_when_each_observed_id_is_followed_by_its_text():
    body = (ins(0x03, mem(0x0100), lit(128)) + ins(0x12, strop("ONE"))
            + ins(0x03, mem(0x0101), lit(130)) + ins(0x12, strop("TWO")) + ins(0x00))
    obs = [(128, "one", "ONE"), (130, "two", "TWO")]
    doc = run_on(body, range(128, 142), observed=obs)
    assert doc["verdict"]["label"] == "supported"


def test_verdict_inconclusive_when_compares_exist_but_text_differs():
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x12, strop("OTHER")) + ins(0x00)
    obs = [(128, "one", "ONE")]
    doc = run_on(body, range(128, 142), observed=obs)
    assert doc["verdict"]["label"] == "inconclusive"


def test_verdict_inconclusive_without_observed_ids():
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x00)
    doc = run_on(body, range(128, 142), observed=[(None, "plaza", "PLAZA")])
    assert doc["verdict"]["label"] == "inconclusive"


def test_per_id_counts_and_located_text():
    body = (ins(0x03, mem(0x0100), lit(128)) + ins(0x12, strop("ONE"))
            + ins(0x03, mem(0x0100), lit(128)) + ins(0x12, strop("OTHER")) + ins(0x00))
    obs = [(128, "one", "ONE")]
    doc = run_on(body, range(128, 142), observed=obs)
    p = next(x for x in doc["per_id"] if x["id"] == 128)
    assert p["literal_compare_occurrences"] == 2
    assert p["first_string_equal"] == 1
    assert p["observed_located_in_walk"] is True
    p2 = next(x for x in doc["per_id"] if x["id"] == 131)
    assert p2["literal_compare_occurrences"] == 0 and p2["observed_text"] is None


# ---- walk and output contract ----------------------------------------------

def test_playable_false_and_walk_stop_reported():
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x00) + bytes([0xFF])
    doc = run_on(body, range(128, 142))
    assert doc["playable"] is False and doc["accepted"] is False
    assert doc["runtime_verified"] is False and doc["status"] == "hypothesis"
    assert doc["walk"]["stop"]["kind"] == "unknown-opcode"
    assert doc["framing"] == "spec-menus"


def test_output_is_deterministic_and_has_no_absolute_paths(tmp_path):
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x12, strop("ONE")) + ins(0x00)
    src = write_dax(tmp_path, ecl_block(body))
    a = tmp_path / "a"
    b = tmp_path / "b"
    assert D.main(["--dax", str(src), "--block", "20", "-o", str(a)]) == 0
    assert D.main(["--dax", str(src), "--block", "20", "-o", str(b)]) == 0
    ja = (a / D.JSON_NAME).read_text(encoding="utf-8")
    assert ja == (b / D.JSON_NAME).read_text(encoding="utf-8")
    assert (a / D.MD_NAME).read_text(encoding="utf-8") == (b / D.MD_NAME).read_text(encoding="utf-8")
    assert str(tmp_path) not in ja
    doc = json.loads(ja)
    assert doc["schema"] == "openua.por-ecl-event-dispatch" and doc["schema_version"] == 1


def test_source_hash_is_recorded_and_source_is_not_written(tmp_path):
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x00)
    src = write_dax(tmp_path, ecl_block(body))
    before = src.read_bytes()
    assert D.main(["--dax", str(src), "--block", "20", "-o", str(tmp_path / "out")]) == 0
    assert src.read_bytes() == before
    doc = json.loads((tmp_path / "out" / D.JSON_NAME).read_text(encoding="utf-8"))
    import hashlib
    assert doc["source"]["sha256"] == hashlib.sha256(before).hexdigest()


def test_cli_refuses_output_inside_source_folder(tmp_path):
    body = ins(0x03, mem(0x0100), lit(128)) + ins(0x00)
    src = write_dax(tmp_path, ecl_block(body))
    assert D.main(["--dax", str(src), "--block", "20", "-o", str(src.parent / "out")]) == 2
    assert not (src.parent / "out").exists()


def test_cli_refuses_bad_ids_and_next(tmp_path):
    body = ins(0x00)
    src = write_dax(tmp_path, ecl_block(body))
    assert D.main(["--dax", str(src), "--block", "20", "--ids", "141-128",
                   "-o", str(tmp_path / "o1")]) == 2
    assert D.main(["--dax", str(src), "--block", "20", "--next", "0",
                   "-o", str(tmp_path / "o2")]) == 2


def test_cli_requires_output():
    with pytest.raises(SystemExit):
        D.main(["--dax", "x.dax", "--block", "20"])


def test_cli_refuses_missing_source(tmp_path):
    assert D.main(["--dax", str(tmp_path / "nope.DAX"), "--block", "20",
                   "-o", str(tmp_path / "o")]) == 2


# ---- real install (skipped unless OPENUA_POR_INSTALL names a PoR folder) ----

INSTALL = os.environ.get("OPENUA_POR_INSTALL")


def _has_ecl(n: int) -> bool:
    if not INSTALL:
        return False
    root = Path(INSTALL)
    return (root / ("ECL%d.DAX" % n)).is_file() or (root / "POOLRAD" / ("ECL%d.DAX" % n)).is_file()


@pytest.mark.skipif(not (_has_ecl(2) and _has_ecl(1)),
                    reason="OPENUA_POR_INSTALL not set or ECL1/ECL2.DAX not found")
def test_real_ecl2_block20_literal_compares(tmp_path):
    src = E.resolve_source(None, INSTALL, 2)
    doc = D.run(src.read_bytes(), src.name, 20, None, list(range(128, 142)), 6, E.POR_VBASE,
                D.OBSERVED[(2, 20)], "")
    assert doc["walk"]["instruction_count"] == 762
    assert doc["walk"]["stop"]["kind"] == "truncated-operand"
    assert [r["offset"] for r in doc["flagged"]] == [0x181A]
    assert doc["flagged"][0]["mnemonic"] == "COMPARE"
    assert doc["flagged"][0]["constants"][0]["value"] == 128
    assert doc["flagged"][0]["entry_slot"]["slot"] == 4
    zero = {p["id"] for p in doc["per_id"] if p["literal_compare_occurrences"] == 0}
    assert {129, 130, 137, 141} <= zero
    assert doc["verdict"]["label"] == "contradicted"
    assert doc["playable"] is False


@pytest.mark.skipif(not (_has_ecl(2) and _has_ecl(1)),
                    reason="OPENUA_POR_INSTALL not set or ECL1/ECL2.DAX not found")
def test_real_ecl1_block18_plaza_compares(tmp_path):
    src = E.resolve_source(None, INSTALL, 1)
    doc = D.run(src.read_bytes(), src.name, 18, None, list(range(128, 142)), 6, E.POR_VBASE,
                D.OBSERVED[(1, 18)], "")
    assert doc["walk"]["stop"]["kind"] == "unknown-opcode"
    assert len(doc["flagged"]) == 10
    plaza_equal = [r for r in doc["flagged"]
                   if any(m["level"] == "equal" for m in r["observed_matches"])]
    assert [r["offset"] for r in plaza_equal] == [0x2D, 0x3A]
    eq = {p["id"]: p["first_string_equal"] for p in doc["per_id"] if p["first_string_equal"]}
    assert eq == {132: 1, 138: 1}
    assert doc["verdict"]["label"] == "inconclusive"
