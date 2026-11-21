"""Tests for tools/por_ecl_menu_walk.py (spec-menus walk, hypothesis, playable: false).

Synthetic fixtures run everywhere: a DAX container and ECL block are built here
(signed-byte RLE, 9-byte TOC entries, the 22-byte ECL header), and the menu
strings use the PoR 6-bit codec in reverse. The retail check runs only when
OPENUA_POR_INSTALL names the pinned POOLRAD folder, and it is skipped otherwise.

These tests pin the tool to the decoder's framing. They do not show that a
retail menu is a choice the player sees, or that the framing is the game's.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
RETAIL = os.environ.get("OPENUA_POR_INSTALL")
RETAIL_ECL1 = pytest.mark.skipif(
    not RETAIL or not (Path(RETAIL or "", "ECL1.DAX").is_file()
                       or Path(RETAIL or "", "POOLRAD", "ECL1.DAX").is_file()),
    reason="set OPENUA_POR_INSTALL to the pinned POOLRAD folder (ECL1.DAX) to run")


# ---- synthetic writers (test-only) ------------------------------------------

def rle_encode(data: bytes) -> bytes:
    """Literal-only signed-byte RLE: control c < 0x80 copies c+1 bytes."""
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
    """Inverse of the PoR char map for uppercase text, space and punctuation (0x20-0x5F).
    Letters map to 1..31; other characters stay as their own code (0x20-0x3F)."""
    bits = ""
    for ch in text:
        c = ord(ch)
        v = c - 0x40 if 0x41 <= c <= 0x5F else c
        assert 1 <= v <= 63, "character not encodable: %r" % ch
        bits += format(v, "06b")
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))


def txt(text: str) -> bytes:
    """Inline string operand: code 0x80, high = packed byte count, then the packed bytes."""
    payload = encode6(text)
    return bytes([0x80, len(payload)]) + payload


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


def vertical_menu(prompt: str, items: list) -> bytes:
    """0x15: operand 0 is a code-1 word, operand 1 the prompt, operand 2 the literal count."""
    return ins(0x15, bytes([0x01, 0x79, 0x6E]), txt(prompt), lit(len(items)),
               *[txt(s) for s in items])


def horizontal_menu(items: list, count_code: int = 0x00) -> bytes:
    """0x2B: operand 0 a plain literal, operand 1 the literal count, then the items.
    count_code 0x02 writes the count as a word: (val << 8) | high with val = 0."""
    if count_code == 0x02:
        count = bytes([0x02, len(items), 0x00])
    else:
        count = lit(len(items))
    return ins(0x2B, lit(0), count, *[txt(s) for s in items])


def decode_block(block: bytes, framing: str) -> dict:
    """Run the tool's own walk on a raw block (no DAX)."""
    return W.walk_view(block, framing)


# ---- codec sanity -----------------------------------------------------------

def test_fixture_codec_roundtrips_through_decoder_candidate_path():
    text = "SNEAK, REMAINING UNSEEN"
    block = ecl_block(txt(text))
    op = E.read_operand(block, 22)
    rec = E.por_string_record(block, op)
    assert rec["status"] == "candidate"
    assert rec["candidate_text"] == text


# ---- spec-menus: count, items, prompt ----------------------------------------

def test_spec_0x15_reads_prompt_count_and_items():
    body = vertical_menu("DO YOU:", ["GO", "STAY", "RUN"]) + ins(0x00)
    block = ecl_block(body)
    spec = decode_block(block, "spec-menus")
    assert spec["stop"]["kind"] == "end-of-block"
    (m,) = spec["menus"]
    assert m["mnemonic"] == "VERTICAL_MENU"
    assert m["count_value"] == 3 and m["item_count"] == 3 and m["count_matches_items"]
    assert m["item_texts"] == ["GO", "STAY", "RUN"]
    assert [p["candidate_text"] for p in m["prompts"]] == ["DO YOU:"]
    assert m["offset"] == 22


def test_spec_0x2b_has_no_prompt_and_reads_word_count():
    body = horizontal_menu(["YES", "NO"], count_code=0x02) + ins(0x00)
    spec = decode_block(ecl_block(body), "spec-menus")
    (m,) = spec["menus"]
    assert m["mnemonic"] == "HORIZONTAL_MENU"
    assert m["count_code"] == "0x02" and m["count_value"] == 2
    assert m["item_texts"] == ["YES", "NO"]
    assert m["prompts"] == []


def test_items_follow_the_count_and_the_walk_goes_on_past_the_menu():
    body = vertical_menu("ONE OR TWO?", ["ONE", "TWO"]) + ins(0x00) + ins(0x00)
    spec = decode_block(ecl_block(body), "spec-menus")
    ops = [i["mnemonic"] for i in spec["instructions"]]
    assert ops == ["VERTICAL_MENU", "EXIT", "EXIT"]
    # the menu instruction covers prompt, count and both items
    assert spec["instructions"][0]["length"] > 2 + 2 + 2 + 2


# ---- conservative stop and prefix --------------------------------------------

def test_conservative_stops_at_the_menu_and_its_walk_is_a_prefix():
    body = ins(0x01, lit(0x05)) + vertical_menu("DO YOU:", ["GO", "STAY"]) + ins(0x00)
    block = ecl_block(body)
    cons = decode_block(block, "conservative")
    spec = decode_block(block, "spec-menus")
    assert cons["stop"]["kind"] == "ambiguous-framing"
    assert cons["stop"]["opcode_hex"] == "0x15"
    assert cons["stop"]["offset"] == 22 + 3     # after the 3-byte GOTO
    assert cons["instruction_count"] == 1
    assert [i["mnemonic"] for i in spec["instructions"][:1]] == ["GOTO"]
    assert spec["instructions"][0]["offset"] == cons["instructions"][0]["offset"]
    assert W._prefix_identical(cons, spec)


# ---- named stops -------------------------------------------------------------

def test_non_literal_count_is_a_named_stop_not_a_guess():
    # 0x15 with a string in the count slot
    body = ins(0x15, bytes([0x01, 0x79, 0x6E]), txt("PROMPT"), txt("ODD")) + ins(0x00)
    spec = decode_block(ecl_block(body), "spec-menus")
    assert spec["stop"]["kind"] == "ambiguous-count"
    assert spec["stop"]["offset"] == 22
    assert spec["menus"] == []


def test_truncated_menu_item_is_a_named_stop_with_the_menu_offset():
    body = ins(0x15, bytes([0x01, 0x79, 0x6E]), txt("PROMPT"), lit(3),
               txt("ONE"), txt("TWO"))        # third item missing
    spec = decode_block(ecl_block(body), "spec-menus")
    assert spec["stop"]["kind"] == "truncated-operand"
    assert spec["stop"]["offset"] == 22
    assert spec["stop"]["distance"]["walked_bytes"] == 0


def test_unknown_opcode_stop_and_unwalked_tail():
    body = ins(0x00) + bytes([0xFF, 0xAA, 0xBB])
    block = ecl_block(body)
    spec = decode_block(block, "spec-menus")
    assert spec["stop"]["kind"] == "unknown-opcode"
    assert spec["stop"]["offset"] == 23
    assert spec["stop"]["opcode_hex"] == "0xFF"
    d = spec["stop"]["distance"]
    assert d["unwalked_bytes"] == len(block) - 23
    assert d["walked_bytes"] == 1


def test_distance_share_is_walked_bytes_over_block_length():
    body = vertical_menu("DO YOU:", ["GO", "STAY"]) + ins(0x00) + bytes([0xFF])
    block = ecl_block(body)
    spec = decode_block(block, "spec-menus")
    d = spec["stop"]["distance"]
    assert d["block_length"] == len(block)
    assert d["walked_bytes"] == len(block) - 1 - 22
    assert d["share_of_block_length"] == round(d["walked_bytes"] / len(block), 4)
    assert d["walk_end_offset"] + d["unwalked_bytes"] == len(block)


def test_after_menus_lists_the_linear_successors():
    body = vertical_menu("DO YOU:", ["GO", "STAY"]) + ins(0x01, lit(0x09)) + ins(0x00)
    spec = decode_block(ecl_block(body), "spec-menus")
    after = W._after_menus(spec)
    assert after[0]["next"][0]["mnemonic"] == "GOTO"
    assert after[0]["next"][1]["mnemonic"] == "EXIT"


# ---- run(), output and expectation -------------------------------------------

def _dax_with(tmp_path: Path, body: bytes, block_id: int = 18, name: str = "ECL1.DAX") -> Path:
    p = tmp_path / "src" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_dax([(block_id, ecl_block(body))]))
    return p


def test_run_on_synthetic_dax_reports_hypothesis_and_expectation(tmp_path):
    body = vertical_menu("DO YOU:", ["GO", "STAY", "RUN"]) + ins(0x00)
    src = _dax_with(tmp_path, body)
    doc = W.run(src.read_bytes(), src.name, 18, None, ["GO", "RUN", "STAY"])
    assert doc["schema"] == "openua.por-ecl-menu-walk" and doc["schema_version"] == 1
    assert doc["status"] == "hypothesis"
    assert doc["playable"] is False and doc["accepted"] is False and doc["runtime_verified"] is False
    assert doc["block"]["block_id"] == 18
    assert doc["conservative"]["stop"]["kind"] == "ambiguous-framing"
    chk = doc["expect"]["menus"][0]
    assert chk["in_order"] is False and chk["same_set"] is True
    assert chk["per_position"] == [True, False, False]


def test_json_and_markdown_carry_no_absolute_paths_and_keep_the_marks(tmp_path):
    body = vertical_menu("DO YOU:", ["GO", "STAY"]) + ins(0x00)
    src = _dax_with(tmp_path, body)
    out = tmp_path / "out"
    assert W.main(["--dax", str(src), "--block", "18", "-o", str(out)]) == 0
    text_json = (out / W.JSON_NAME).read_text(encoding="utf-8")
    text_md = (out / W.MD_NAME).read_text(encoding="utf-8")
    root = str(tmp_path)
    assert root not in text_json and root not in text_md
    assert "C:\\" not in text_json and "C:\\" not in text_md
    data = json.loads(text_json)
    assert data["source"]["file"] == "ECL1.DAX"
    assert data["playable"] is False
    assert "HYPOTHESIS" in text_md and "playable: false" in text_md


def test_markdown_lists_items_and_marks_the_expectation(tmp_path):
    body = vertical_menu("DO YOU:", ["GO", "STAY"]) + ins(0x00)
    src = _dax_with(tmp_path, body)
    doc = W.run(src.read_bytes(), src.name, 18, None, ["GO", "STAY"])
    md = W.render_md(doc)
    assert "| 0x15 VERTICAL_MENU |" in md
    assert "1 of 1 menus share an expected item" in md
    assert "in order True" in md


def test_cli_refusals_and_success(tmp_path, capsys):
    body = vertical_menu("DO YOU:", ["GO"]) + ins(0x00)
    src = _dax_with(tmp_path, body)
    # unknown block id: named refusal, exit 2, nothing written
    out_bad = tmp_path / "out-bad"
    assert W.main(["--dax", str(src), "--block", "99", "-o", str(out_bad)]) == 2
    assert not (out_bad / W.JSON_NAME).exists()
    assert "no TOC entry" in capsys.readouterr().err
    # missing block selection
    assert W.main(["--dax", str(src), "-o", str(tmp_path / "out2")]) == 2
    # success writes both files
    out = tmp_path / "out3"
    assert W.main(["--dax", str(src), "--block", "18", "-o", str(out)]) == 0
    assert (out / W.JSON_NAME).is_file() and (out / W.MD_NAME).is_file()


def test_cli_refuses_output_inside_repository_outside_data(tmp_path):
    body = vertical_menu("DO YOU:", ["GO"]) + ins(0x00)
    src = _dax_with(tmp_path, body)
    assert W.main(["--dax", str(src), "--block", "18",
                   "-o", str(REPO_ROOT / "docs" / "should-not-exist")]) == 2
    assert not (REPO_ROOT / "docs" / "should-not-exist").exists()


def _install_with(tmp_path: Path, relpath: str = "ECL1.DAX") -> Path:
    """Synthetic PoR install folder: ECL1.DAX at install/ or install/POOLRAD/."""
    install = tmp_path / "install"
    src = install / relpath
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(make_dax([(18, ecl_block(vertical_menu("DO YOU:", ["GO"]) + ins(0x00)))]))
    return install


@pytest.mark.parametrize("relpath", ["ECL1.DAX", "POOLRAD/ECL1.DAX"])
def test_cli_refuses_output_inside_the_install_folder(tmp_path, capsys, relpath):
    install = _install_with(tmp_path, relpath)
    out = install / "out"
    assert W.main(["--install", str(install), "--ecl", "1", "--block", "18",
                   "-o", str(out)]) == 2
    assert "must not be inside the source folder" in capsys.readouterr().err
    assert not out.exists()


def test_cli_refuses_output_inside_the_poolrad_folder_when_install_is_its_parent(tmp_path, capsys):
    install = _install_with(tmp_path, "POOLRAD/ECL1.DAX")
    out = install / "POOLRAD" / "out"
    assert W.main(["--install", str(install), "--ecl", "1", "--block", "18",
                   "-o", str(out)]) == 2
    assert not out.exists()


def test_cli_allows_output_outside_the_install_folder(tmp_path):
    install = _install_with(tmp_path)
    out = tmp_path / "elsewhere"
    assert W.main(["--install", str(install), "--ecl", "1", "--block", "18",
                   "-o", str(out)]) == 0
    assert (out / W.JSON_NAME).is_file()


# ---- retail (gated) ----------------------------------------------------------

def _retail_ecl(n: int) -> Path:
    root = Path(RETAIL)
    for cand in (root / ("ECL%d.DAX" % n), root / "POOLRAD" / ("ECL%d.DAX" % n)):
        if cand.is_file():
            return cand
    pytest.skip("ECL%d.DAX not found under OPENUA_POR_INSTALL" % n)


@RETAIL_ECL1
def test_retail_plaza_menu_is_three_items_and_the_walk_goes_past_312():
    src = _retail_ecl(1)
    doc = W.run(src.read_bytes(), src.name, 18, None,
                ["STRIDE BOLDLY FORWARD!", "DISGUISE PARTY AS MONSTERS.", "SNEAK, REMAINING UNSEEN"])
    assert doc["block"]["length"] == 6550
    menu = next(m for m in doc["menus"] if m["offset"] == 312)
    assert menu["mnemonic"] == "VERTICAL_MENU"
    assert menu["count_value"] == 3 and menu["item_count"] == 3
    assert menu["item_texts"] == ["STRIDE BOLDLY FORWARD!", "DISGUISE PARTY AS MONSTERS.",
                                  "SNEAK, REMAINING UNSEEN"]
    assert doc["conservative"]["stop"]["offset"] == 312
    assert doc["conservative"]["stop"]["kind"] == "ambiguous-framing"
    assert doc["spec_menus"]["stop"]["offset"] > 312
    assert doc["conservative"]["prefix_of_spec_walk"] is True
