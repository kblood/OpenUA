"""Tests for tools/por_loadpieces_census.py (PoR LOAD_PIECES 0x37 batch census).

Fixture contract (synthetic; the default suite needs no retail data):
  * DAX container and signed-byte RLE, written by the same helpers as
    tests/test_por_ecl.py (GoldBox docs/dax-format.md sections 1-2).
  * ECL block: magic 0x1388, five far pointers, body from byte 22.

These pin OUR census to the existing decoder's framing. They do not prove that
a retail PoR block decodes this way. The optional retail test runs only when
OPENUA_POR_INSTALL names a PoR install folder, and it is skipped otherwise.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as pe  # noqa: E402
import por_loadpieces_census as lc  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---- synthetic writers (test-only) -----------------------------------------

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
    """Code 0x00 literal: value = high."""
    return bytes([0x00, v & 0xFF])


def litw(word: int) -> bytes:
    """Code 0x02 literal word: word = (val << 8) | high, 3 bytes."""
    return bytes([0x02, word & 0xFF, (word >> 8) & 0xFF])


def var(code: int, high: int) -> bytes:
    """Non-literal 2-byte operand (for example code 0x7F variable)."""
    return bytes([code, high])


def strop(payload: bytes) -> bytes:
    return bytes([0x80, len(payload)]) + payload


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


EXIT = ins(0x00)


def ecl_block(body: bytes, vbase: int = 0x8000) -> bytes:
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (vbase + 22 + k).to_bytes(2, "little")
    return bytes(head) + body


def write_install(root: Path, archives: dict) -> Path:
    """archives: {n: bytes of ECL<n>.DAX}. Writes into root (no POOLRAD)."""
    root.mkdir(parents=True, exist_ok=True)
    for n, data in archives.items():
        (root / ("ECL%d.DAX" % n)).write_bytes(data)
    return root


def full_install(root: Path, block: bytes, block_id: int = 18) -> Path:
    """All eight archives, each with one block carrying `block`."""
    data = make_dax([(block_id, ecl_block(block))])
    return write_install(root, {n: data for n in range(1, 9)})


def run(install: Path, out: Path) -> tuple[dict, int]:
    """Census, then write outputs exactly as the CLI does."""
    result, code = lc.census(install, out)
    lc.write_outputs(result, out)
    return result, code


def occ_list(result: dict) -> list:
    return result["load_pieces"]


# ---- hypothesis and classification ------------------------------------------

def test_literal_0x37_keeps_exact_operands_and_cok_hypothesis(tmp_path):
    body = ins(0x37, lit(1), lit(3), lit(5)) + EXIT
    inst = full_install(tmp_path / "in", body, block_id=18)
    result, code = run(inst, tmp_path / "out")
    occs = [o for o in occ_list(result) if o["archive"] == "ECL1.DAX"]
    fr = [o for o in occs if o["framing"] == "conservative"]
    assert len(fr) == 1
    o = fr[0]
    assert (o["archive"], o["toc_index"], o["block_id"]) == ("ECL1.DAX", 0, 18)
    assert o["instruction_offset"] == pe.ECL_HEADER_LEN
    assert o["length"] == 7
    ops = o["operands"]
    assert [(x["code"], x["high"], x["size"], x["offset"]) for x in ops] == [
        (0x00, 1, 2, 22 + 1), (0x00, 3, 2, 22 + 3), (0x00, 5, 2, 22 + 5)]
    assert all(x["class"] == "literal" for x in ops)
    assert [x["value"] for x in ops] == [1, 3, 5]
    h = o["hypothesis"]
    assert h["status"] == lc.HYPOTHESIS_STATUS
    assert (h["var_3"], h["var_2"], h["var_1"]) == (1, 3, 5)
    assert h["sets_if_normal_three_set"] == {
        "1": "load-walldef-block-1", "2": "load-walldef-block-3", "3": "load-walldef-block-5"}
    assert h["sets_if_two_set"] == {
        "1": "load-walldef-block-1", "2": "skipped", "3": "load-walldef-block-5"}


def test_var3_0x7f_default_branch_loads_only_set_one(tmp_path):
    body = ins(0x37, lit(0x7F), lit(0xFF), lit(0xFF)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    h = [o for o in occ_list(result) if o["framing"] == "conservative"][0]["hypothesis"]
    assert h["sets"] == {"1": "load-walldef-block-0", "2": "not-loaded", "3": "not-loaded"}
    assert "sets_if_normal_three_set" not in h


def test_reset_0xff_and_two_set_branch_are_both_written_out(tmp_path):
    body = ins(0x37, lit(2), lit(0xFF), lit(4)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    h = [o for o in occ_list(result) if o["framing"] == "conservative"][0]["hypothesis"]
    assert h["sets_if_normal_three_set"] == {
        "1": "load-walldef-block-2", "2": "reset", "3": "load-walldef-block-4"}
    assert h["sets_if_two_set"] == {
        "1": "load-walldef-block-2", "2": "skipped", "3": "load-walldef-block-4"}


def test_non_literal_operand_is_classified_and_not_guessed(tmp_path):
    body = ins(0x37, var(0x7F, 0x10), lit(2), lit(3)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    o = [o for o in occ_list(result) if o["framing"] == "conservative"][0]
    assert [x["class"] for x in o["operands"]] == ["non-literal", "literal", "literal"]
    assert o["operands"][0]["code"] == 0x7F and o["operands"][0]["high"] == 0x10
    assert "value" not in o["operands"][0]
    assert o["hypothesis"]["status"] == "not-computed"
    assert "non-literal" in o["hypothesis"]["reason"]


def test_word_literal_code_02_is_literal_but_hypothesis_refused_above_8_bits(tmp_path):
    body = ins(0x37, litw(0x1234), lit(2), lit(3)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    o = [o for o in occ_list(result) if o["framing"] == "conservative"][0]
    assert o["operands"][0]["class"] == "literal"
    assert o["operands"][0]["value"] == 0x1234
    assert o["operands"][0]["word"] == 0x1234
    assert o["hypothesis"]["status"] == "not-computed"
    assert "8-bit" in o["hypothesis"]["reason"]


def test_string_operand_keeps_length_and_hash_never_text(tmp_path):
    body = ins(0x37, strop(b"SECRETTEXT"), lit(2), lit(3)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    o = [o for o in occ_list(result) if o["framing"] == "conservative"][0]
    assert o["operands"][0]["class"] == "string"
    assert o["operands"][0]["string_len"] == 10
    assert len(o["operands"][0]["string_sha256"]) == 64
    assert o["hypothesis"]["status"] == "not-computed"
    blob = (tmp_path / "out" / "por_loadpieces.json").read_bytes()
    assert b"SECRETTEXT" not in blob


# ---- coverage: stops, menus, absence ----------------------------------------

def test_stop_before_0x37_is_not_absence_and_tail_is_counted_not_decoded(tmp_path):
    body = b"\xff" + ins(0x37, lit(1), lit(2), lit(3))
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    assert not [o for o in occ_list(result) if o["framing"] == "conservative"]
    walk = result["archives"][0]["blocks"][0]["walks"]["conservative"]
    assert walk["complete"] is False
    assert walk["stop"]["kind"] == "unknown-opcode"
    assert walk["stop"]["offset"] == 22
    assert walk["load_pieces_status"] == "not-established-walk-incomplete"
    tail = walk["unsupported_tail"]
    assert tail["length"] == len(body)
    assert tail["bytes_equal_0x37"] == 1  # raw byte count only; not an instruction


def test_complete_walk_without_0x37_establishes_absence(tmp_path):
    body = ins(0x04, lit(1), lit(2), lit(3)) + EXIT  # ADD, then EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    walk = result["archives"][0]["blocks"][0]["walks"]["conservative"]
    assert walk["complete"] is True
    assert walk["load_pieces_status"] == "absent-in-complete-walk"
    assert result["summary"]["per_framing"]["conservative"]["absence_established_blocks"] == 8


def test_menu_stops_conservative_but_spec_menus_reaches_the_load(tmp_path):
    # 0x2B HORIZONTAL_MENU: spec framing = 2 operands, count at operand 1 (=0 here).
    body = ins(0x2B, lit(0), lit(0)) + ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    blk = result["archives"][0]["blocks"][0]["walks"]
    assert blk["conservative"]["stop"]["kind"] == "ambiguous-framing"
    assert blk["conservative"]["load_pieces_status"] == "not-established-walk-incomplete"
    assert blk["spec-menus"]["complete"] is True
    assert blk["spec-menus"]["load_pieces_status"] == "present-in-decoded-prefix"
    occs = [o for o in occ_list(result) if o["archive"] == "ECL1.DAX"]
    assert [o["framing"] for o in occs] == ["spec-menus"]


def test_occurrence_order_is_archive_then_toc_then_framing(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    result, _ = run(full_install(tmp_path / "in", body), tmp_path / "out")
    keys = [(o["archive"], o["toc_index"], o["framing"]) for o in occ_list(result)]
    assert keys == sorted(keys, key=lambda k: (int(k[0][3:-4]), k[1], lc.FRAMINGS.index(k[2])))


# ---- archives, diagnostics, exit codes ---------------------------------------

def test_complete_install_is_exit_0_with_all_archives(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    result, code = run(full_install(tmp_path / "in", body), tmp_path / "out")
    assert code == 0
    assert result["diagnostics"] == []
    assert result["summary"]["archives_present"] == 8
    assert result["summary"]["archives_absent"] == []


def test_container_error_and_absent_archives_are_diagnostics_exit_1(tmp_path):
    good = make_dax([(18, ecl_block(ins(0x37, lit(1), lit(2), lit(3)) + EXIT))])
    bad = b"\x05\x00" + b"\x00" * 20  # TOC size not a multiple of 9
    inst = write_install(tmp_path / "in", {1: good, 2: bad})
    result, code = run(inst, tmp_path / "out")
    assert code == 1
    codes = sorted({d["code"] for d in result["diagnostics"]})
    assert codes == ["archive-absent", "container-error"]
    assert result["summary"]["archives_absent"] == ["ECL%d.DAX" % n for n in range(3, 9)]
    assert result["archives"][1]["container"] == "error"
    assert len(occ_list(result)) == 2  # ECL1 block still walked in both framings


def test_non_ecl_block_is_a_diagnostic_not_a_crash(tmp_path):
    notecl = make_dax([(7, b"\x12\x34" + b"\x00" * 30)])
    result, code = run(write_install(tmp_path / "in", {n: notecl for n in range(1, 9)}),
                       tmp_path / "out")
    assert code == 1
    assert all(d["code"] == "non-ecl-block" for d in result["diagnostics"])
    assert result["archives"][0]["blocks"][0]["status"] == "non-ecl"


# ---- determinism, path-free output, refusals ----------------------------------

def test_outputs_are_deterministic_and_path_free(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = full_install(tmp_path / "in", body)
    run(inst, tmp_path / "a")
    run(inst, tmp_path / "b")
    for name in ("por_loadpieces.json", "por_loadpieces_report.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    text = (tmp_path / "a" / "por_loadpieces.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert "\\" not in text.replace("\\n", "")  # no Windows paths in JSON strings
    parsed = json.loads(text)
    assert parsed["playable"] is False
    assert parsed["schema"] == lc.SCHEMA


def test_source_files_are_not_written(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = full_install(tmp_path / "in", body)
    before = {p.name: p.read_bytes() for p in inst.iterdir()}
    run(inst, tmp_path / "out")
    assert {p.name: p.read_bytes() for p in inst.iterdir()} == before


def test_refusals_exit_2(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = full_install(tmp_path / "in", body)
    assert lc.main(["--install", str(tmp_path / "missing"), "-o", str(tmp_path / "o")]) == 2
    assert lc.main(["--install", str(inst), "-o", str(inst / "sub")]) == 2
    repo_outside_data = REPO_ROOT / "tools" / "loadpieces-census-refused"
    assert lc.main(["--install", str(inst), "-o", str(repo_outside_data)]) == 2
    assert not repo_outside_data.exists()


def test_cli_writes_both_outputs_and_returns_exit_code(tmp_path, capsys):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = full_install(tmp_path / "in", body)
    out = tmp_path / "out"
    assert lc.main(["--install", str(inst), "-o", str(out)]) == 0
    assert (out / "por_loadpieces.json").is_file()
    assert (out / "por_loadpieces_report.md").is_file()
    assert "playable=false" in capsys.readouterr().out


# ---- optional retail anchor ---------------------------------------------------

@pytest.mark.skipif(not os.environ.get("OPENUA_POR_INSTALL"),
                    reason="set OPENUA_POR_INSTALL to a PoR install folder to run")
def test_retail_census_anchor(tmp_path):
    install = Path(os.environ["OPENUA_POR_INSTALL"])
    result, code = run(install, tmp_path / "retail")
    assert code == 0
    assert result["summary"]["archives_present"] == 8
    assert result["summary"]["blocks_total"] == result["summary"]["blocks_ok"]
    # ECL1 TOC 0 (block 18): LOAD_PIECES(1,3,5) decoded at offset 122 in both framings.
    anchor = [o for o in occ_list(result)
              if o["archive"] == "ECL1.DAX" and o["toc_index"] == 0
              and o["instruction_offset"] == 122]
    assert {o["framing"] for o in anchor} == {"conservative", "spec-menus"}
    assert [x["value"] for x in anchor[0]["operands"]] == [1, 3, 5]
