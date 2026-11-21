"""Tests for tools/por_ecl_menu_exceptions.py (hypothesis, playable: false).

Synthetic fixtures run everywhere: DAX containers and ECL blocks are built here (signed-byte
RLE, 9-byte TOC entries, the 22-byte ECL header), and the item strings use the PoR 6-bit codec
in reverse. The retail check runs only when OPENUA_POR_INSTALL names the pinned POOLRAD folder,
and it is skipped otherwise.

These tests pin the counting, the feature tallies and the shares. They do not show that any
feature explains an off-by-one, or that any ON_GOTO dispatches any menu.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_menu_exceptions as X  # noqa: E402

RETAIL = os.environ.get("OPENUA_POR_INSTALL")
RETAIL_ECL = pytest.mark.skipif(
    not RETAIL or not (Path(RETAIL or "", "ECL1.DAX").is_file()
                       or Path(RETAIL or "", "POOLRAD", "ECL1.DAX").is_file()),
    reason="set OPENUA_POR_INSTALL to the pinned POOLRAD folder (ECL1.DAX) to run")


# ---- synthetic writers (test-only; same encoding as the dispatch tests) -----

def rle_encode(data: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i + 128]
        out += bytes([len(chunk) - 1]) + chunk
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


def ecl_block(body: bytes, vbase: int = 0x8000) -> bytes:
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (vbase + 22 + k).to_bytes(2, "little")
    return bytes(head) + body


def encode6(text: str) -> bytes:
    bits = ""
    for ch in text:
        c = ord(ch)
        v = c - 0x40 if 0x41 <= c <= 0x5F else c
        bits += format(v, "06b")
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))


def txt(text: str) -> bytes:
    payload = encode6(text)
    return bytes([0x80, len(payload)]) + payload


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def menu15(items) -> bytes:
    return b"\x15" + txt("CHOOSE") + lit(0) + lit(len(items)) + b"".join(txt(i) for i in items)


def menu2b(items) -> bytes:
    return b"\x2b" + lit(0) + lit(len(items)) + b"".join(txt(i) for i in items)


def on_goto(n: int, op: int = 0x25) -> bytes:
    return bytes([op]) + lit(0) + lit(n) + b"".join(lit(0x10 + k) for k in range(n))


EXIT = b"\x00"
IF_EQ = b"\x16"
COMPARE = b"\x03" + lit(1) + lit(2)


def _run(blocks, area=1, name="ECL1.DAX"):
    data = make_dax(blocks)
    return X.run([(area, name, data)])


def _block(body: bytes, bid: int = 1):
    return (bid, ecl_block(body))


def _only(doc):
    assert len(doc["exceptions"]) == 1, doc["exceptions"]
    return doc["exceptions"][0]


def _feat(doc, feature, value):
    for row in doc["comparison"]["features"]:
        if row["feature"] == feature and row["value"] == value:
            return row
    return {"exceptions": 0, "population": 0, "exceptions_share": 0.0, "population_share": 0.0}


# ---- population and the exception list --------------------------------------

def test_equal_count_menu_is_population_not_exception():
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(3) + EXIT)])
    assert doc["totals"]["equal_count"] == 1
    assert doc["totals"]["unequal_count"] == 0
    assert doc["exceptions"] == []


def test_unequal_count_is_listed_with_its_offsets_and_difference():
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(2) + EXIT, bid=7)])
    r = _only(doc)
    assert r["archive"] == "ECL1" and r["block_id"] == 7 and r["toc_index"] == 0
    assert r["menu_offset"] == 22 and r["menu_opcode"] == "0x15"
    assert r["item_count"] == 3 and r["entry_count"] == 2 and r["entry_minus_items"] == -1
    assert r["on_mnemonic"] == "ON_GOTO" and r["equal_count"] is False
    assert doc["totals"]["unequal_entry_minus_items"] == {"-1": 1}


def test_plus_difference_is_kept_with_its_sign():
    doc = _run([_block(menu2b(["A", "B"]) + on_goto(5, op=0x26) + EXIT)])
    r = _only(doc)
    assert r["on_mnemonic"] == "ON_GOSUB" and r["entry_minus_items"] == 3


def test_menu_without_on_in_window_is_in_neither_group():
    doc = _run([_block(menu2b(["A", "B"]) + IF_EQ + COMPARE + EXIT)])
    assert doc["totals"]["menus_with_on_in_window"] == 0
    assert doc["exceptions"] == []
    assert doc["comparison"]["exceptions_n"] == 0
    assert doc["comparison"]["population_n"] == 0


def test_no_division_error_when_one_group_is_empty():
    doc = _run([_block(menu2b(["A", "B"]) + on_goto(2) + EXIT)])
    assert doc["comparison"]["exceptions_n"] == 0
    assert all(row["exceptions_share"] == 0.0 for row in doc["comparison"]["features"])


# ---- item strings and the last-item word --------------------------------------

def test_item_strings_are_cut_to_thirty_characters():
    long_item = "CHARGE THE GOBLIN CHIEF BEFORE HE RUNS"  # 39 characters
    doc = _run([_block(menu2b([long_item, "B"]) + on_goto(1) + EXIT)])
    r = _only(doc)
    assert r["item_texts"][0] == long_item[:30]
    assert len(r["item_texts"][0]) == 30


def test_exit_like_last_item_is_found_and_named():
    doc = _run([_block(menu2b(["FIGHT ON", "LEAVE"]) + on_goto(1) + EXIT)])
    r = _only(doc)
    assert r["last_item_exit_like"] == "yes"
    assert r["exit_like_words"] == ["leave"]
    assert _feat(doc, "last_item_exit_word", "leave")["exceptions"] == 1


def test_last_item_without_an_exit_word_is_no():
    doc = _run([_block(menu2b(["LEAVE", "ATTACK"]) + on_goto(1) + EXIT)])
    r = _only(doc)
    assert r["last_item_exit_like"] == "no"
    assert r["exit_like_words"] == []
    assert _feat(doc, "last_item_exit_word", X.NO_WORD)["exceptions"] == 1


def test_exit_words_match_whole_words_only():
    assert X._exit_words("NOTHING") == ["nothing"]
    assert X._exit_words("NOTHINGNESS") == []
    assert X._exit_words(None) == []


# ---- the instructions around the menu ---------------------------------------

def test_on_immediately_after_menu_has_no_instructions_between():
    doc = _run([_block(menu2b(["A", "B"]) + on_goto(1) + EXIT)])
    r = _only(doc)
    assert r["steps_after_menu"] == 1 and r["on_immediately_after"] is True
    assert r["between_mnemonics"] == []


def test_instructions_between_are_listed_in_order():
    doc = _run([_block(menu2b(["A", "B", "C"]) + IF_EQ + COMPARE + on_goto(2) + EXIT)])
    r = _only(doc)
    assert r["steps_after_menu"] == 3 and r["on_immediately_after"] is False
    assert r["between_mnemonics"] == ["IF_EQ", "COMPARE"]


def test_instruction_before_menu_is_block_start_or_the_previous_instruction():
    doc = _run([_block(menu2b(["A", "B", "C"]) + on_goto(2) + EXIT)])
    assert _only(doc)["instruction_before_menu"] == "(block start)"
    doc2 = _run([_block(IF_EQ + menu2b(["A", "B", "C"]) + on_goto(2) + EXIT)])
    assert _only(doc2)["instruction_before_menu"] == "IF_EQ"


# ---- features and shares -----------------------------------------------------

def test_feature_counts_add_up_to_each_group():
    doc = _run([
        _block(menu15(["A", "B", "C"]) + on_goto(2) + EXIT, bid=1),
        _block(menu2b(["A", "B"]) + on_goto(2) + EXIT, bid=2),
        _block(menu2b(["X", "LEAVE"]) + on_goto(2) + EXIT, bid=3),
    ])
    cmp_ = doc["comparison"]
    assert cmp_["exceptions_n"] == 1 and cmp_["population_n"] == 2
    for feat in ("menu_opcode", "item_count", "steps_after_menu", "archive"):
        ex = sum(r["exceptions"] for r in cmp_["features"] if r["feature"] == feat)
        pop = sum(r["population"] for r in cmp_["features"] if r["feature"] == feat)
        assert ex == cmp_["exceptions_n"], feat
        assert pop == cmp_["population_n"], feat


def test_shares_are_counts_over_the_group_size():
    doc = _run([
        _block(menu15(["A", "B", "C"]) + on_goto(2) + EXIT, bid=1),
        _block(menu2b(["A", "B"]) + on_goto(2) + EXIT, bid=2),
        _block(menu2b(["A", "B"]) + on_goto(2) + EXIT, bid=3),
        _block(menu2b(["A", "B"]) + on_goto(2) + EXIT, bid=4),
    ])
    row = _feat(doc, "menu_opcode", "0x2B")
    assert row["population"] == 3 and row["population_share"] == 1.0
    assert row["exceptions"] == 0 and row["exceptions_share"] == 0.0
    row15 = _feat(doc, "menu_opcode", "0x15")
    assert row15["exceptions"] == 1 and row15["exceptions_share"] == 1.0


def test_post_hoc_fight_word_is_found_across_all_items():
    doc = _run([_block(menu2b(["FLEE", "ATTACK"]) + on_goto(1) + EXIT)])
    r = _only(doc)
    assert r["fight_like_words_any_item"] == ["attack"]
    assert _feat(doc, "POST_HOC_fight_word_in_any_item", "attack")["exceptions"] == 1


def test_fight_word_needs_a_word_boundary():
    assert X._fight_words(["FIGHTER", "BATTLEMENT"]) == []
    assert X._fight_words(["FIGHT"]) == ["fight"]


# ---- CLI and refusals --------------------------------------------------------

def test_cli_writes_json_and_md_outside_the_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "ECL1.DAX").write_bytes(make_dax([_block(menu15(["A", "B", "C"]) + on_goto(2) + EXIT)]))
    out = tmp_path / "out"
    rc = X.main(["--install", str(install), "--ecl", "1", "-o", str(out)])
    assert rc == 0
    doc = json.loads((out / X.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["status"] == "hypothesis"
    assert doc["totals"]["unequal_count"] == 1
    md = (out / X.MD_NAME).read_text(encoding="utf-8")
    assert "playable: false" in md and "| ECL1 | 1 (0) | 22 |" in md


def test_cli_refuses_output_inside_the_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "ECL1.DAX").write_bytes(make_dax([_block(menu2b(["A", "B"]) + on_goto(2) + EXIT)]))
    assert X.main(["--install", str(install), "--ecl", "1", "-o", str(install / "x")]) == 2


def test_cli_refuses_an_archive_number_out_of_range(tmp_path):
    assert X.main(["--install", str(tmp_path), "--ecl", "9", "-o", str(tmp_path / "o")]) == 2


# ---- real install (skipped unless OPENUA_POR_INSTALL is set) -----------------

@RETAIL_ECL
def test_retail_population_matches_the_dispatch_tool_counts(tmp_path):
    out = tmp_path / "out"
    assert X.main(["--install", RETAIL, "-o", str(out)]) == 0
    doc = json.loads((out / X.JSON_NAME).read_text(encoding="utf-8"))
    t = doc["totals"]
    assert t["menus_with_on_in_window"] == 126
    assert t["equal_count"] == 117
    assert t["unequal_count"] == 9
    assert t["unequal_entry_minus_items"] == {"-1": 8, "9": 1}
    plaza = [r for r in doc["exceptions"] if r["archive"] == "ECL1" and r["menu_offset"] == 312]
    assert len(plaza) == 1 and plaza[0]["entry_count"] == 12 and plaza[0]["item_count"] == 3
