"""Tests for tools/por_ecl_menu_dispatch.py (hypothesis H, playable: false).

Synthetic fixtures run everywhere: DAX containers and ECL blocks are built here
(signed-byte RLE, 9-byte TOC entries, the 22-byte ECL header), and the menu strings use
the PoR 6-bit codec in reverse. The retail check runs only when OPENUA_POR_INSTALL names
the pinned POOLRAD folder, and it is skipped otherwise.

These tests pin the tool's counting and its linear-window verdict rule. They do not show
that any ON_GOTO dispatches any menu, or that the framing is the game's.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_menu_dispatch as D  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
RETAIL = os.environ.get("OPENUA_POR_INSTALL")
RETAIL_ECL = pytest.mark.skipif(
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
    """VERTICAL_MENU: prompt, fixed 0, count literal at operand 2, then count items."""
    return b"\x15" + txt("CHOOSE") + lit(0) + lit(len(items)) + b"".join(txt(i) for i in items)


def menu2b(items) -> bytes:
    """HORIZONTAL_MENU: fixed 0, count literal at operand 1, then count items."""
    return b"\x2b" + lit(0) + lit(len(items)) + b"".join(txt(i) for i in items)


def on_goto(n: int, op: int = 0x25) -> bytes:
    return bytes([op]) + lit(0) + lit(n) + b"".join(lit(0x10 + k) for k in range(n))


EXIT = b"\x00"
IF_EQ = b"\x16"
COMPARE = b"\x03" + lit(1) + lit(2)


def _run(blocks, area=1, name="ECL1.DAX"):
    """Run the tool on one synthetic DAX; blocks are (block_id, raw bytes)."""
    data = make_dax(blocks)
    return D.run([(area, name, data)])


def _block(body: bytes, bid: int = 1):
    return (bid, ecl_block(body))


# ---- counting and the window -------------------------------------------------

def test_equal_count_on_goto_inside_window_is_a_match():
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(3) + EXIT)])
    m = doc["menus"][0]
    assert m["mnemonic"] == "VERTICAL_MENU" and m["item_count"] == 3
    assert m["first_on_in_window"]["mnemonic"] == "ON_GOTO"
    assert m["first_on_in_window"]["entry_count"] == 3
    assert m["window"][0]["mnemonic"] == "ON_GOTO"
    assert m["equal_count"] is True
    assert doc["totals"]["on_in_window_equal"] == 1
    assert doc["verdict"]["result"] == "supported"


def test_unequal_count_is_a_linear_counter_example_and_contradicts():
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(5, op=0x26) + EXIT)])
    m = doc["menus"][0]
    assert m["first_on_in_window"]["mnemonic"] == "ON_GOSUB"
    assert m["first_on_in_window"]["entry_count"] == 5
    assert m["equal_count"] is False
    assert doc["totals"]["on_in_window_unequal"] == 1
    assert doc["verdict"]["result"] == "contradicted"


def test_no_on_in_window_is_inconclusive_and_dispatch_is_still_listed():
    doc = _run([_block(menu2b(["A", "B"]) + IF_EQ + COMPARE + EXIT)])
    m = doc["menus"][0]
    assert m["first_on_in_window"] is None and m["equal_count"] is None
    assert m["dispatch_in_window"] == ["COMPARE", "IF_EQ"]
    assert doc["totals"]["menus_with_dispatch_but_no_on_in_window"] == 1
    assert doc["totals"]["menus_with_on_in_window"] == 0
    assert doc["verdict"]["result"] == "inconclusive"


def test_on_beyond_the_window_is_context_only_not_a_match():
    filler = IF_EQ * 9  # nine instructions, so the ON falls outside the 8-step window
    doc = _run([_block(menu15(["A", "B"]) + filler + on_goto(2) + EXIT)])
    m = doc["menus"][0]
    assert m["first_on_in_window"] is None
    assert m["nearest_later_on"]["entry_count"] == 2
    assert m["nearest_later_on"]["equal_count"] is True
    assert m["nearest_later_on"]["instructions_after"] == 10
    assert doc["totals"]["menus_with_on_in_window"] == 0
    assert doc["totals"]["menus_with_later_on_anywhere"] == 1


def test_window_truncated_at_end_of_walk_is_marked():
    doc = _run([_block(menu2b(["A", "B"]) + EXIT)])
    m = doc["menus"][0]
    assert m["window_size"] == 1 and m["window_truncated"] is True
    assert doc["totals"]["menus_window_truncated"] == 1


def test_horizontal_menu_count_is_read_from_operand_one():
    doc = _run([_block(menu2b(["X", "Y"]) + on_goto(2) + EXIT)])
    m = doc["menus"][0]
    assert m["opcode_hex"] == "0x2B" and m["item_count"] == 2
    assert m["equal_count"] is True


def test_on_gosub_and_on_goto_both_count_as_on():
    doc = _run([_block(menu2b(["X"]) + on_goto(1, op=0x26) + EXIT)])
    assert doc["menus"][0]["first_on_in_window"]["mnemonic"] == "ON_GOSUB"


def test_entry_minus_items_and_pairs_are_tallied():
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(2) + EXIT,
                       bid=2),
                _block(menu2b(["A", "B"]) + on_goto(2) + EXIT, bid=3)])
    t = doc["totals"]
    assert t["on_in_window_entry_minus_items"] == {"-1": 1, "0": 1}
    assert {"item_count": 2, "entry_count": 2, "menus": 1} in t["pairs_first_on_in_window"]
    assert {"item_count": 3, "entry_count": 2, "menus": 1} in t["pairs_first_on_in_window"]
    assert t["on_in_window_by_opcode"]["0x15"] == {"menus": 1, "equal": 0, "unequal": 1}
    assert t["on_in_window_by_opcode"]["0x2B"] == {"menus": 1, "equal": 1, "unequal": 0}


# ---- blocks: non-ECL, early stop --------------------------------------------

def test_non_ecl_block_is_recorded_and_has_no_menus():
    bad = b"\x00\x00" + menu2b(["A"]) + EXIT
    doc = _run([(9, bad), _block(menu2b(["A", "B"]) + EXIT, bid=2)])
    assert doc["totals"]["non_ecl_blocks"] == 1
    assert doc["totals"]["ecl_blocks"] == 1
    bad_rec = next(b for b in doc["blocks"] if b["block_id"] == 9)
    assert bad_rec["is_ecl"] is False and bad_rec["reason"]


def test_menu_after_an_unknown_opcode_is_not_seen():
    doc = _run([_block(b"\x00" + menu2b(["A"]) + EXIT)])  # EXIT ends nothing: the walk goes on
    assert doc["totals"]["menus_total"] == 1
    body = b"\xfe" + menu2b(["A"]) + on_goto(1) + EXIT  # 0xFE is not in the opcode table
    doc2 = _run([_block(body)])
    t = doc2["totals"]
    assert t["menus_total"] == 0
    assert t["blocks_stopped_early"] == 1 and t["blocks_walked_to_end"] == 0
    assert doc2["blocks"][0]["stop_kind"] == "unknown-opcode"


# ---- verdict rule ----------------------------------------------------------

def test_verdict_rule_is_fixed_as_stated():
    base = {"menus_with_on_in_window": 0, "on_in_window_unequal": 0}
    assert D.verdict(base)[0] == "inconclusive"
    assert D.verdict({"menus_with_on_in_window": 3, "on_in_window_unequal": 0})[0] == "supported"
    assert D.verdict({"menus_with_on_in_window": 3, "on_in_window_unequal": 1})[0] == "contradicted"


def test_totals_partition_the_in_window_matches():
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(3) + EXIT, bid=1),
                _block(menu15(["A", "B", "C"]) + on_goto(5) + EXIT, bid=2),
                _block(menu2b(["A"]) + IF_EQ + EXIT, bid=3)])
    t = doc["totals"]
    assert t["on_in_window_equal"] + t["on_in_window_unequal"] == t["menus_with_on_in_window"] == 2
    assert t["menus_total"] == 3
    assert sum(p["menus"] for p in t["pairs_first_on_in_window"]) == t["menus_with_on_in_window"]


# ---- output and CLI --------------------------------------------------------

def _write_fixture(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    dax = make_dax([_block(menu15(["A", "B", "C"]) + on_goto(12) + EXIT)])
    (src / "ECL1.DAX").write_bytes(dax)
    return src


def test_cli_writes_json_and_markdown_with_marks_and_no_absolute_paths(tmp_path, capsys):
    src = _write_fixture(tmp_path)
    out = tmp_path / "out"
    rc = D.main(["--install", str(src), "--ecl", "1", "-o", str(out)])
    assert rc == 0
    doc = json.loads((out / D.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["schema"] == "openua.por-ecl-menu-dispatch" and doc["schema_version"] == 1
    assert doc["playable"] is False and doc["accepted"] is False and doc["runtime_verified"] is False
    assert doc["verdict"]["result"] == "contradicted"
    md = (out / D.MD_NAME).read_text(encoding="utf-8")
    assert "playable: false" in md and "HYPOTHESIS" in md and "Caveats" in md
    for text in (json.dumps(doc), md):
        assert str(tmp_path) not in text
        assert str(REPO_ROOT) not in text
        assert "C:\\" not in text and "G:/" not in text and "/home/" not in text
    assert "wrote" in capsys.readouterr().out


def test_cli_refusals_exit_2(tmp_path):
    src = _write_fixture(tmp_path)
    assert D.main(["--install", str(src), "--ecl", "9", "-o", str(tmp_path / "o")]) == 2
    assert D.main(["--install", str(tmp_path / "missing"), "--ecl", "1",
                   "-o", str(tmp_path / "o")]) == 2


def test_cli_refuses_output_inside_repository_outside_data(tmp_path):
    src = _write_fixture(tmp_path)
    bad = REPO_ROOT / "tests" / "_menu_dispatch_out"
    assert D.main(["--install", str(src), "--ecl", "1", "-o", str(bad)]) == 2
    assert not bad.exists()


def test_cli_refuses_output_inside_the_source_folder(tmp_path):
    src = _write_fixture(tmp_path)
    assert D.main(["--install", str(src), "--ecl", "1", "-o", str(src / "out")]) == 2


def test_markdown_lists_each_menu_row(tmp_path):
    doc = _run([_block(menu15(["A", "B", "C"]) + on_goto(12) + EXIT)])
    md = D.render_md(doc)
    assert "| ECL1 | 0 | 1 | 22 | 0x15 VERTICAL_MENU | 3 |" in md
    assert "12 entries" in md


# ---- retail (gated) --------------------------------------------------------

def _retail_sources():
    out = []
    root = Path(RETAIL)
    for n in range(1, 9):
        for cand in (root / ("ECL%d.DAX" % n), root / "POOLRAD" / ("ECL%d.DAX" % n)):
            if cand.is_file():
                out.append((n, cand.name, cand.read_bytes()))
                break
    return out


@RETAIL_ECL
def test_retail_plaza_counter_example_and_internal_consistency():
    sources = _retail_sources()
    if not sources:
        pytest.skip("no ECL DAX under OPENUA_POR_INSTALL")
    doc = D.run(sources)
    t = doc["totals"]
    assert t["areas"] == len(sources) and t["non_ecl_blocks"] == 0
    assert t["menus_total"] == len(doc["menus"]) > 0
    assert t["on_in_window_equal"] + t["on_in_window_unequal"] == t["menus_with_on_in_window"]
    plaza = next(m for m in doc["menus"]
                 if m["area"] == 1 and m["block_id"] == 18 and m["offset"] == 312)
    assert plaza["item_count"] == 3
    assert plaza["first_on_in_window"]["offset"] == 450
    assert plaza["first_on_in_window"]["entry_count"] == 12
    assert plaza["equal_count"] is False
    assert doc["verdict"]["result"] in ("supported", "contradicted", "inconclusive")
