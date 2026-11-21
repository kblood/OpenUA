"""Tests for tools/por_ecl_selector_scan.py (T2.21, E1; hypothesis S, playable: false).

Synthetic DAX and ECL blocks are built in memory (writers copied in shape from
tests/test_por_ecl_event_dispatch.py). Block offsets are built from the conditional base
0x98FE, so that a jump word V(n) = 0x98FE + n points at block offset n. The real-install checks
run only when OPENUA_POR_INSTALL names a PoR install folder that holds ECL2.DAX and ECL1.DAX.
"""
import json
import os
import re
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_selector_scan as S  # noqa: E402

BASE = E.POR_VBASE


def V(off: int) -> int:
    """Vaddr of block offset ``off`` under the conditional base."""
    return BASE + off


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


def lit(v: int) -> bytes:
    """Code 0x00, literal imm8 (value = high)."""
    return bytes([0x00, v & 0xFF])


def lit16(v: int) -> bytes:
    """Code 0x02, literal imm16 (value = word)."""
    return bytes([0x02, v & 0xFF, (v >> 8) & 0xFF])


def mem(word: int) -> bytes:
    """Code 0x01, memory reference (an address, not a constant)."""
    return bytes([0x01, word & 0xFF, (word >> 8) & 0xFF])


def rtp(word: int) -> bytes:
    """Code 0x81, runtime pointer (word, not dereferenced)."""
    return bytes([0x81, word & 0xFF, (word >> 8) & 0xFF])


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


def ecl_block(body: bytes) -> bytes:
    """Magic + five far pointers (segment 0x0101, vaddr BASE + 22) + body."""
    head = bytearray(b"\x88\x13")
    for _ in range(5):
        head += b"\x01\x01" + V(22).to_bytes(2, "little")
    return bytes(head) + body


def loop_body(cmp_literal: int = 20, found_entries: int = 3) -> bytes:
    """A counter loop shaped like the ECL2/20 one: offsets are the comments."""
    return (ins(0x09, lit(0), mem(0x9800))                      # 22 SAVE 0 -> [9800]
            + ins(0x03, mem(0x9800), mem(0x6E82))               # 28 COMPARE [9800], [6E82]
            + ins(0x16)                                         # 35 IF_EQ
            + ins(0x01, mem(V(61)))                             # 36 GOTO found
            + ins(0x03, mem(0x9800), lit(cmp_literal))          # 40 COMPARE [9800], literal
            + ins(0x19)                                         # 46 IF_GT
            + ins(0x00)                                         # 47 EXIT
            + ins(0x04, lit(1), mem(0x9800), mem(0x9800))       # 48 ADD
            + ins(0x01, mem(V(28)))                             # 57 GOTO loop top
            + ins(0x25, mem(0x9800), lit(found_entries),        # 61 ON_GOTO [9800]
                  *([mem(V(76))] * found_entries))
            + ins(0x00))                                        # 76 EXIT


def dax_for(*blocks):
    return make_dax(list(blocks))


def scan(block: bytes, ecl: int = 2, bid: int = 20) -> dict:
    return S.scan_block(block, ecl, bid, 0)


def doc_for(block2: bytes, block1: bytes) -> dict:
    return S.build({2: ("ECL2.DAX", dax_for((20, block2))),
                    1: ("ECL1.DAX", dax_for((18, block1)))})


def near_block() -> bytes:
    """ECL1-style block with a few compare-like instructions before an ON_GOTO on 0x6E79."""
    return ecl_block(ins(0x2F, lit(127), mem(0xC04F), mem(0x6E82))         # 22 AND (9 bytes)
                     + ins(0x2A, lit(13), mem(0x6E82), mem(0x6E83))        # 31 GETTABLE (9 bytes)
                     + ins(0x25, mem(0x6E79), lit(1), mem(V(49)))          # 40 ON_GOTO (9 bytes)
                     + ins(0x00))                                          # 49 EXIT


# ---- the counter loop: verdict and listing ------------------------------------

def test_loop_selector_listed_with_entries_and_incoming_edge():
    b = scan(ecl_block(loop_body(20)))
    assert b["walk"]["stop"]["kind"] == "end-of-block"
    assert b["walk"]["decoded_fraction"] == 1.0
    assert len(b["selectors"]) == 1
    s = b["selectors"][0]
    assert s["mnemonic"] == "ON_GOTO"
    assert s["offset_hex"] == "0x003D"
    assert s["selector_is_9800"] is True
    assert s["selector_address_hex"] == "0x9800"
    assert s["declared_count"] == 3
    assert s["entry_count"] == 3
    assert [e["raw_word_hex"] for e in s["entries"]] == ["0x994A"] * 3
    assert all(e["conditional_offset_hex"] == "0x004C" for e in s["entries"])
    assert all(e["conditional_start"] is True for e in s["entries"])  # 76 is the EXIT
    assert s["incoming_edges"] == [{"from_walk_index": 3, "from_offset_hex": "0x0024",
                                    "from_mnemonic": "GOTO"}]
    assert b["selector_word_census"] == {"0x9800": 1}


def test_loop_reads_of_9800_listed_with_direction_unverified():
    b = scan(ecl_block(loop_body(20)))
    offs = [(h["offset_hex"], h["mnemonic"]) for h in b["hits_9800"]]
    assert offs == [("0x0016", "SAVE"), ("0x001C", "COMPARE"), ("0x0028", "COMPARE"),
                    ("0x0030", "ADD"), ("0x0030", "ADD"), ("0x003D", "ON_GOTO")]
    assert all(h["direction"] == "unverified" for h in b["hits_9800"])
    assert b["counts"]["compare_class_or_lookup_or_and_reading_9800"] == 2
    assert b["counts"]["instructions_with_address_9800"] == 6
    add = [h for h in b["hits_9800"] if h["mnemonic"] == "ADD"]
    assert all(h["literals_in_same_instruction"] == [1] for h in add)
    cmp40 = [h for h in b["hits_9800"] if h["offset_hex"] == "0x0028"][0]
    assert cmp40["literals_in_same_instruction"] == [20]


def test_loop_with_bound_20_is_inconclusive():
    # Literal 20 is outside 128..141 and outside 0..13, so no key literal is near the reads.
    doc = doc_for(ecl_block(loop_body(20)), near_block())
    assert doc["verdict"]["label"] == "inconclusive"
    assert doc["blocks"][0]["reads_9800_key_same_instruction_walk_indices"] == []
    assert doc["blocks"][0]["selectors_9800_key_cooccurrence_walk_indices"] == []


def test_key_literal_next_to_9800_read_is_supported():
    doc = doc_for(ecl_block(loop_body(130)), near_block())
    assert doc["verdict"]["label"] == "supported"
    b = doc["blocks"][0]
    # COMPARE at walk index 4 (offset 0x28) carries literal 130 and reads [9800].
    assert b["reads_9800_key_same_instruction_walk_indices"] == [4]
    # The ON_GOTO selector's six preceding instructions include that COMPARE.
    assert b["selectors_9800_key_cooccurrence_walk_indices"] == [9]


# ---- the contradicted and inconclusive forms ----------------------------------

def test_selector_without_compare_reads_is_contradicted():
    body = (ins(0x09, lit(0), mem(0x9800))                       # 22 SAVE 0 -> [9800]
            + ins(0x25, mem(0x9800), lit(2), mem(V(40)), mem(V(40)))  # 28 ON_GOTO
            + ins(0x00))                                         # 40 EXIT
    doc = doc_for(ecl_block(body), near_block())
    b = doc["blocks"][0]
    assert b["counts"]["selectors_with_address_9800"] == 1
    assert b["counts"]["compare_class_or_lookup_or_and_reading_9800"] == 0
    assert b["walk"]["decoded_fraction"] >= S.COVERAGE_MIN
    assert doc["verdict"]["label"] == "contradicted"


def test_no_9800_selector_is_inconclusive():
    body = (ins(0x25, mem(0x6E79), lit(1), mem(V(31)))  # 22 ON_GOTO on 0x6E79
            + ins(0x00))                                # 31 EXIT
    doc = doc_for(ecl_block(body), near_block())
    assert doc["blocks"][0]["counts"]["selectors_with_address_9800"] == 0
    assert doc["verdict"]["label"] == "inconclusive"
    assert "nothing to test" in doc["verdict"]["why"]


# ---- the near window: AND, GETTABLE, compare, and the boundaries ---------------

def test_near_window_flags_for_c04f_and_small_literal():
    b = scan(near_block(), ecl=1, bid=18)
    s = b["selectors"][0]
    assert s["selector_address_hex"] == "0x6E79"
    assert s["selector_is_9800"] is False
    nw = s["near_window"]
    assert nw["touches_c04f"] is True           # the AND reads 0xC04F
    assert nw["literal_small_0_13"] is True     # the GETTABLE carries 13
    assert nw["literal_key_128_141"] is False   # 127 is not a key
    assert b["c04f_refs"] == [{"walk_index": 0, "offset_hex": "0x0016", "mnemonic": "AND",
                               "slot": 1, "role": "operand"}]


@pytest.mark.parametrize("value,key,small", [
    (13, False, True), (14, False, False), (127, False, False), (128, True, False),
    (141, True, False), (142, False, False),
])
def test_literal_boundaries_in_the_window(value, key, small):
    body = (ins(0x03, mem(0x6E82), lit(value))          # 22 COMPARE (6 bytes)
            + ins(0x25, mem(0x6E79), lit(1), mem(V(37)))  # 28 ON_GOTO (9 bytes)
            + ins(0x00))                                # 37 EXIT
    s = scan(ecl_block(body), ecl=1, bid=18)["selectors"][0]
    assert s["near_window"]["literal_key_128_141"] is key
    assert s["near_window"]["literal_small_0_13"] is small


def test_entry_that_is_not_an_instruction_start_is_flagged():
    body = (ins(0x25, mem(0x6E79), lit(2), mem(V(34)), mem(V(33)))  # 22 ON_GOTO (12 bytes)
            + ins(0x00))                                             # 34 EXIT
    s = scan(ecl_block(body), ecl=1, bid=18)["selectors"][0]
    starts = [e["conditional_start"] for e in s["entries"]]
    assert starts == [True, False]


def test_literal_9800_is_counted_but_not_an_address_hit():
    body = ins(0x03, lit16(0x9800), mem(0x6E82)) + ins(0x00)
    b = scan(ecl_block(body), ecl=1, bid=18)
    assert b["counts"]["literal_operands_equal_9800"] == 1
    assert b["hits_9800"] == []


def test_runtime_pointer_9800_is_an_address_hit_with_code_0x81():
    body = ins(0x11, rtp(0x9800)) + ins(0x00)
    b = scan(ecl_block(body), ecl=1, bid=18)
    assert [(h["mnemonic"], h["code"]) for h in b["hits_9800"]] == [("PRINT", "0x81")]
    assert b["hits_9800"][0]["direction"] == "unverified"


# ---- CLI: output, determinism, refusals ---------------------------------------

def _install(tmp_path: Path, block2: bytes, block1: bytes) -> Path:
    src = tmp_path / "src"
    src.mkdir()
    (src / "ECL2.DAX").write_bytes(dax_for((20, block2)))
    (src / "ECL1.DAX").write_bytes(dax_for((18, block1)))
    return src


def test_cli_writes_json_and_md_and_is_deterministic(tmp_path):
    src = _install(tmp_path, ecl_block(loop_body(20)), near_block())
    out1, out2 = tmp_path / "out1", tmp_path / "out2"
    assert S.main(["--install", str(src), "-o", str(out1)]) == 0
    assert S.main(["--install", str(src), "-o", str(out2)]) == 0
    j1 = (out1 / S.JSON_NAME).read_bytes()
    assert j1 == (out2 / S.JSON_NAME).read_bytes()
    assert (out1 / S.MD_NAME).read_bytes() == (out2 / S.MD_NAME).read_bytes()
    doc = json.loads(j1)
    assert doc["playable"] is False and doc["accepted"] is False and doc["runtime_verified"] is False
    assert doc["status"] == "hypothesis"
    assert doc["verdict"]["label"] == "inconclusive"
    assert [b["ecl"] for b in doc["blocks"]] == [2, 1]
    text = j1.decode("utf-8") + (out1 / S.MD_NAME).read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert not re.search(r"[A-Za-z]:[\\/]", text)
    assert "playable: false" in (out1 / S.MD_NAME).read_text(encoding="utf-8")


def test_cli_refuses_output_inside_the_install_folder(tmp_path):
    src = _install(tmp_path, ecl_block(loop_body(20)), near_block())
    assert S.main(["--install", str(src), "-o", str(src / "out")]) == 2
    assert not (src / "out").exists()


def test_cli_refuses_output_inside_repo_outside_data(tmp_path):
    src = _install(tmp_path, ecl_block(loop_body(20)), near_block())
    repo_tools = Path(S.TOOLS).resolve()
    assert S.main(["--install", str(src), "-o", str(repo_tools / "should_not_exist")]) == 2
    assert not (repo_tools / "should_not_exist").exists()


def test_cli_refuses_missing_ecl1(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "ECL2.DAX").write_bytes(dax_for((20, ecl_block(loop_body(20)))))
    assert S.main(["--install", str(src), "-o", str(tmp_path / "out")]) == 2


# ---- real install (skipped unless OPENUA_POR_INSTALL names a PoR folder) ----

INSTALL = os.environ.get("OPENUA_POR_INSTALL")


def _has(n: int) -> bool:
    if not INSTALL:
        return False
    root = Path(INSTALL)
    return (root / ("ECL%d.DAX" % n)).is_file() or (root / "POOLRAD" / ("ECL%d.DAX" % n)).is_file()


@pytest.mark.skipif(not (_has(2) and _has(1)),
                    reason="OPENUA_POR_INSTALL not set or ECL1/ECL2.DAX not found")
def test_real_install_selector_scan():
    srcs = {}
    for n in (1, 2):
        p = S.resolve_install(INSTALL, n)
        srcs[n] = (p.name, p.read_bytes())
    doc = S.build(srcs)
    b2 = next(b for b in doc["blocks"] if (b["ecl"], b["block_id"]) == (2, 20))
    b1 = next(b for b in doc["blocks"] if (b["ecl"], b["block_id"]) == (1, 18))
    assert b2["walk"]["instruction_count"] == 762
    assert b2["walk"]["stop"]["kind"] == "truncated-operand"
    assert b2["counts"]["selectors_with_address_9800"] == 1
    sel = next(s for s in b2["selectors"] if s["selector_is_9800"])
    assert sel["offset_hex"] == "0x00CB" and sel["entry_count"] == 21
    assert {h["offset_hex"] for h in b2["hits_9800"]} == \
        {"0x00A4", "0x00AA", "0x00B6", "0x00BE", "0x00CB"}
    assert b2["counts"]["compare_class_or_lookup_or_and_reading_9800"] == 2
    assert doc["verdict"]["label"] == "inconclusive"
    assert b1["walk"]["instruction_count"] == 629
    assert b1["counts"]["selectors_with_address_9800"] == 0
    assert doc["playable"] is False
