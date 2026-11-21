"""Tests for tools/por_ecl_to_frua_events.py (ECL PRINT/PRINTCLEAR -> FRUA subset report).

Synthetic tests build a fake ECL DAX in tmp_path with a small inverse 6-bit encoder (the
same packers as tests/test_por_ecl_text_catalog.py). The one real-install test runs only
when ``G:\\Games\\Pool of Radiance`` exists and only reads it. Outputs go to tmp_path under
a folder named ``data``. The install is never written.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_to_frua_events as tr  # noqa: E402

REAL_INSTALL = Path(r"G:\Games\Pool of Radiance")
HDR = 22
TEXT_A = "YOU HAVE ENTERED THE HALL."
TEXT_B = "PRESS RETURN TO CONTINUE"


# --------------------------------------------------------------------------
# Packers (copied in shape from tests/test_por_ecl_text_catalog.py)
# --------------------------------------------------------------------------

def value_of(ch: str) -> int:
    c = ord(ch)
    if 0x41 <= c <= 0x5F:
        return c - 0x40
    if 0x20 <= c <= 0x3F:
        return c
    raise ValueError("not representable: %r" % ch)


def pack(values: list[int]) -> bytes:
    vals = list(values)
    while len(vals) % 4:
        vals.append(0)
    bits = "".join(format(v, "06b") for v in vals)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def enc(text: str) -> bytes:
    return pack([value_of(c) for c in text])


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


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = rle_encode(raw)
        toc += bytes([bid]) + len(data).to_bytes(4, "little") \
            + len(raw).to_bytes(2, "little") + len(comp).to_bytes(2, "little")
        data += comp
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def strop(payload: bytes) -> bytes:
    return bytes([0x80, len(payload)]) + payload


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


EXIT = bytes([0x00])


def ecl_block(body: bytes, vbase: int = 0x8000) -> bytes:
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (vbase + HDR + k).to_bytes(2, "little")
    return bytes(head) + body


def print_block(payloads: list[bytes], op: int = 0x11) -> bytes:
    return ecl_block(b"".join(ins(op, strop(p)) for p in payloads) + EXIT)


def make_install(tmp: Path, archives: dict[str, bytes]) -> Path:
    root = tmp / "install"
    root.mkdir(parents=True, exist_ok=True)
    for name, data in archives.items():
        (root / name).write_bytes(data)
    return root


def data_out(tmp: Path, name: str = "out") -> Path:
    return tmp / "data" / name


def write_gate(tmp: Path, strings: list[dict], schema: str = tr.GATE_SCHEMA) -> Path:
    path = tmp / "gate" / "text-gate.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"schema": schema, "version": 1, "strings": strings}
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def gate_entry(text: str, archive: str, block_id: int, operand_offset: int) -> dict:
    return {"text": text, "sources": [{"archive": archive, "block_id": block_id,
                                       "operand_offset": operand_offset,
                                       "framing": "conservative"}]}


def run_one(tmp: Path, archives: dict[str, bytes], areas=(1,), gate=None, out=None) -> dict:
    install = make_install(tmp, archives)
    gate_path = gate if gate is not None else None
    return tr.run(install, out or data_out(tmp), areas=tuple(areas), gate_path=gate_path)


def block_of(doc: dict, toc: int) -> dict:
    return next(b for b in doc["blocks"] if b["toc_index"] == toc)


def cov(doc: dict, area, framing: str) -> dict:
    return next(c for c in doc["coverage"] if c["area"] == area and c["framing"] == framing)


# --------------------------------------------------------------------------
# Translatable: PRINT / PRINTCLEAR strings are found and decoded
# --------------------------------------------------------------------------

def test_print_string_found_and_decoded(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(18, print_block([enc(TEXT_A)]))])})
    assert len(doc["translatable"]) == 1
    r = doc["translatable"][0]
    assert r["text"] == TEXT_A
    assert r["opcode"] == "0x11" and r["mnemonic"] == "PRINT"
    assert r["area"] == 1 and r["block_id"] == 18 and r["toc_index"] == 0


def test_printclear_string_found(tmp_path):
    block = print_block([enc(TEXT_B)], op=0x12)
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(7, block)])})
    r = doc["translatable"][0]
    assert r["opcode"] == "0x12" and r["mnemonic"] == "PRINTCLEAR"
    assert r["text"] == TEXT_B


def test_instruction_and_operand_offsets_recorded(tmp_path):
    # EXIT(1 byte) then PRINT: PRINT opcode at 23, its 0x80 operand at 24.
    body = EXIT + ins(0x11, strop(enc("HI")))
    block = ecl_block(body + EXIT)
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(3, block)])})
    r = doc["translatable"][0]
    assert r["instruction_offset"] == HDR + 1
    assert r["operand_offset"] == HDR + 2
    assert r["id"] == "ECL1.DAX#0/3@0x%04X" % (HDR + 1)


def test_text_is_decoded_not_truncated_when_short(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc(TEXT_A)]))])})
    r = doc["translatable"][0]
    assert r["text_length"] == len(TEXT_A)
    assert not r["over_limit"]
    assert r["frua_limit"] == tr.FRUA_MAX_CHARS


def test_empty_print_string_flagged_empty(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([b""]))])})
    r = doc["translatable"][0]
    assert r["text"] == ""
    assert "empty" in r["flags"]


def test_print_without_inline_string_is_not_translatable(tmp_path):
    # PRINT whose operand is a literal word, not a 0x80 string.
    block = ecl_block(ins(0x11, lit(5)) + EXIT)
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(2, block)])})
    assert doc["translatable"] == []
    b = block_of(doc, 0)
    f = b["framings"]["conservative"]
    assert f["text_opcodes_without_string"] == 1
    counts = {u["opcode"]: u["count"] for u in f["unsupported_opcodes"]}
    assert counts == {"0x00": 1, "0x11": 1}


# --------------------------------------------------------------------------
# Unsupported: other opcodes are counted, never translated
# --------------------------------------------------------------------------

def test_other_opcodes_counted_as_unsupported(tmp_path):
    body = ins(0x04, lit(1), lit(2), lit(3)) + ins(0x04, lit(4), lit(5), lit(6)) \
        + ins(0x01, lit(0)) + ins(0x11, strop(enc("OK"))) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(9, ecl_block(body))])})
    f = block_of(doc, 0)["framings"]["conservative"]
    counts = {u["opcode"]: u["count"] for u in f["unsupported_opcodes"]}
    assert counts == {"0x01": 1, "0x04": 2, "0x00": 1}
    assert f["translatable_observed"] + f["translatable_unobserved"] == 1
    assert f["instructions"] == 5
    assert f["unsupported_instructions"] == 4


def test_unsupported_mnemonic_and_status(tmp_path):
    body = ins(0x04, lit(1), lit(2), lit(3)) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(9, ecl_block(body))])})
    u = block_of(doc, 0)["framings"]["conservative"]["unsupported_opcodes"]
    add = next(x for x in u if x["opcode"] == "0x04")
    assert add["mnemonic"] == "ADD"
    assert add["status"] == tr.UNVERIFIED


def test_unsupported_status_never_claims_semantics(tmp_path):
    body = ins(0x04, lit(1), lit(2), lit(3)) + ins(0x1F, lit(0), lit(0)) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(9, ecl_block(body))])})
    for c in doc["coverage"]:
        for u in c["unsupported_opcodes"]:
            assert u["status"] == "unsupported (unverified semantics)"


def test_no_opcode_other_than_print_is_translatable(tmp_path):
    body = ins(0x04, lit(1), lit(2), lit(3)) + ins(0x0E, lit(3)) + ins(0x2D, lit(1)) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(9, ecl_block(body))])})
    assert doc["translatable"] == []
    assert cov(doc, 1, "conservative")["translatable_observed"] == 0


# --------------------------------------------------------------------------
# Walk stops and uncovered bytes
# --------------------------------------------------------------------------

def test_unknown_opcode_stop_uncovered_bytes(tmp_path):
    # EXIT, then an opcode outside the table (0x41), then 5 more bytes never walked.
    tail = bytes([0x41, 0x01, 0x02, 0x03, 0x04, 0x05])
    block = ecl_block(EXIT + tail)
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(4, block)])})
    f = block_of(doc, 0)["framings"]["conservative"]
    assert f["walk_stop"]["kind"] == "unknown-opcode"
    assert f["walk_stop"]["offset"] == HDR + 1
    assert f["walk_stop"]["opcode"] == "0x41"
    assert f["body_bytes"] == 1 + len(tail)
    assert f["decoded_bytes"] == 1
    assert f["uncovered_bytes"] == len(tail)


def test_truncated_string_stops_walk_and_drops_print(tmp_path):
    # PRINT declares 9 packed bytes but only 2 follow inside the block.
    block = ecl_block(ins(0x11, bytes([0x80, 9, 0x41, 0x42])))
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(5, block)])})
    f = block_of(doc, 0)["framings"]["conservative"]
    assert f["walk_stop"]["kind"] == "truncated-operand"
    assert f["walk_stop"]["offset"] == HDR
    assert doc["translatable"] == []
    # The block body is 0x11 0x80 0x09 0x41 0x42 (5 bytes); the walk covers none of it.
    assert f["uncovered_bytes"] == f["body_bytes"] == 5


def test_end_of_block_walk_covers_all_bytes(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    f = block_of(doc, 0)["framings"]["conservative"]
    assert f["walk_stop"]["kind"] == "end-of-block"
    assert f["uncovered_bytes"] == 0
    assert f["decoded_bytes"] == f["body_bytes"]


def test_uncovered_bytes_after_spec_menu_stop_in_conservative(tmp_path):
    # VERTICAL_MENU (0x15): conservative stops here, spec-menus walks through it.
    menu = ins(0x15, lit(0), lit(0), lit(1), lit(0))
    body = menu + ins(0x11, strop(enc("MENU"))) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(6, ecl_block(body))])})
    b = block_of(doc, 0)
    cons = b["framings"]["conservative"]
    spec = b["framings"]["spec-menus"]
    assert cons["walk_stop"]["kind"] == "ambiguous-framing"
    assert cons["walk_stop"]["offset"] == HDR
    assert cons["uncovered_bytes"] == cons["body_bytes"]
    assert spec["walk_stop"]["kind"] == "end-of-block"
    assert spec["uncovered_bytes"] == 0


# --------------------------------------------------------------------------
# Framings: the report records which walk reaches each translatable instruction
# --------------------------------------------------------------------------

def test_plain_print_reached_by_both_framings(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    assert doc["translatable"][0]["framings"] == ["conservative", "spec-menus"]


def test_print_after_menu_reached_only_by_spec_menus(tmp_path):
    menu = ins(0x15, lit(0), lit(0), lit(1), lit(0))
    body = menu + ins(0x11, strop(enc("MENU"))) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(6, ecl_block(body))])})
    assert doc["translatable"][0]["framings"] == ["spec-menus"]
    assert cov(doc, 1, "conservative")["translatable_unobserved"] == 0
    assert cov(doc, 1, "spec-menus")["translatable_unobserved"] == 1


def test_per_framing_instruction_count_matches_walk(tmp_path):
    body = ins(0x04, lit(1), lit(2), lit(3)) + ins(0x11, strop(enc("A"))) + EXIT
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, ecl_block(body))])})
    for f in tr.FRAMINGS:
        x = block_of(doc, 0)["framings"][f]
        assert x["instructions"] == (x["translatable_observed"] + x["translatable_unobserved"]
                                     + x["unsupported_instructions"])


# --------------------------------------------------------------------------
# Observed flag (synthetic gate JSON)
# --------------------------------------------------------------------------

def test_observed_flag_from_gate(tmp_path):
    block = print_block([enc(TEXT_A)])
    # PRINT is the first instruction: opcode at 22, its 0x80 operand at 23.
    gate = write_gate(tmp_path, [gate_entry(TEXT_A, "ECL1.DAX", 12, HDR + 1)])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(12, block)])}, gate=gate)
    r = doc["translatable"][0]
    assert r["observed"] is True
    assert "observed" in r["flags"]
    assert r["gate_text_equal"] is True
    assert doc["gate"]["file"] == "text-gate.json"


def test_unobserved_when_gate_names_other_block(tmp_path):
    block = print_block([enc(TEXT_A)])
    gate = write_gate(tmp_path, [gate_entry(TEXT_A, "ECL1.DAX", 99, HDR + 2)])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(12, block)])}, gate=gate)
    r = doc["translatable"][0]
    assert r["observed"] is False
    assert "unobserved" in r["flags"]


def test_unobserved_when_gate_is_absent(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])},
                  gate=tmp_path / "no-such-gate.json")
    assert doc["translatable"][0]["observed"] is False
    assert doc["gate"] == {"file": None, "status": "absent"}


def test_gate_string_not_on_print_is_listed_unmatched(tmp_path):
    # The gate key points at the 0x04 ADD's operand, not a PRINT operand.
    block = ecl_block(ins(0x04, lit(1), lit(2), lit(3)) + ins(0x11, strop(enc("A"))) + EXIT)
    gate = write_gate(tmp_path, [gate_entry("ZZZ", "ECL1.DAX", 1, HDR + 1)])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, block)])}, gate=gate)
    assert doc["translatable"][0]["observed"] is False
    assert doc["gate_unmatched"] == [{"archive": "ECL1.DAX", "block_id": 1,
                                      "operand_offset": HDR + 1, "gate_texts": ["ZZZ"]}]


def test_gate_text_difference_is_flagged(tmp_path):
    gate = write_gate(tmp_path, [gate_entry("SOMETHING ELSE", "ECL1.DAX", 12, HDR + 1)])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(12, print_block([enc(TEXT_A)]))])},
                  gate=gate)
    r = doc["translatable"][0]
    assert r["observed"] is True
    assert r["gate_text_equal"] is False
    assert "gate-text-differs" in r["flags"]


def test_repeated_block_id_flagged(tmp_path):
    a = print_block([enc("A")])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(12, a), (12, a)])})
    assert all(r["block_id_repeated"] for r in doc["translatable"])
    assert all("block-id-repeated" in r["flags"] for r in doc["translatable"])


def test_gate_with_wrong_schema_is_refused(tmp_path):
    gate = write_gate(tmp_path, [], schema="openua.something-else")
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    with pytest.raises(tr.Refusal):
        tr.run(install, data_out(tmp_path), areas=(1,), gate_path=gate)


# --------------------------------------------------------------------------
# Over-length text is reported, never truncated
# --------------------------------------------------------------------------

def test_over_limit_text_flagged_not_truncated(tmp_path):
    # 340 characters pack into exactly 255 bytes, the largest 0x80 payload.
    text = ("ABCDEFGHIJ" * 34)[:340]
    assert len(text) > tr.FRUA_MAX_CHARS
    block = print_block([enc(text)])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, block)])})
    r = doc["translatable"][0]
    assert r["text_length"] == 340
    assert r["text"] == text
    assert r["over_limit"] is True
    assert "over-frua-limit" in r["flags"]


def test_over_limit_text_is_cut_only_in_markdown(tmp_path):
    text = ("ABCDEFGHIJ" * 34)[:340]
    out = data_out(tmp_path)
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc(text)]))])}, out=out)
    md = (out / tr.OUT_MD).read_text(encoding="utf-8")
    assert text not in md
    assert text[:tr.MD_TEXT_CAP] in md
    j = json.loads((out / tr.OUT_JSON).read_text(encoding="utf-8"))
    assert j["translatable"][0]["text"] == text
    assert doc["translatable"][0]["text"] == text


def test_markdown_truncates_text_to_forty_characters(tmp_path):
    out = data_out(tmp_path)
    run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc(TEXT_A * 2)]))])}, out=out)
    md = (out / tr.OUT_MD).read_text(encoding="utf-8")
    assert (TEXT_A * 2)[:tr.MD_TEXT_CAP] + "..." in md
    assert (TEXT_A * 2) not in md


# --------------------------------------------------------------------------
# Coverage arithmetic (per area, overall)
# --------------------------------------------------------------------------

def test_coverage_arithmetic_single_area(tmp_path):
    b1 = ecl_block(ins(0x04, lit(1), lit(2), lit(3)) + ins(0x11, strop(enc("A"))) + EXIT)
    b2 = ecl_block(ins(0x11, strop(enc("B"))) + ins(0x12, strop(enc("C"))) + EXIT)
    # b1: ADD is 7 bytes, so the PRINT opcode is at 29 and its operand at 30.
    gate = write_gate(tmp_path, [gate_entry("A", "ECL1.DAX", 1, HDR + 7 + 1)])
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, b1), (2, b2)])}, gate=gate)
    c = cov(doc, 1, "conservative")
    # b1: ADD, PRINT, EXIT. b2: PRINT, PRINTCLEAR, EXIT.
    assert c["blocks_walked"] == 2
    assert c["instructions"] == 6
    assert c["translatable_observed"] == 1
    assert c["translatable_unobserved"] == 2
    assert c["unsupported"] == 3
    assert c["translatable_fraction"] == round(3 / 6, 6)
    assert c["unsupported_fraction"] == round(3 / 6, 6)
    assert c["bytes_uncovered"] == 0


def test_coverage_all_row_sums_areas(tmp_path):
    archives = {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))]),
                "ECL2.DAX": make_dax([(1, print_block([enc("B"), enc("C")]))])}
    doc = run_one(tmp_path, archives, areas=(1, 2))
    a1 = cov(doc, 1, "conservative")
    a2 = cov(doc, 2, "conservative")
    allc = cov(doc, "all", "conservative")
    assert allc["instructions"] == a1["instructions"] + a2["instructions"]
    assert allc["translatable_unobserved"] == a1["translatable_unobserved"] \
        + a2["translatable_unobserved"] == 3
    assert allc["bytes_uncovered"] == a1["bytes_uncovered"] + a2["bytes_uncovered"]


def test_coverage_uses_only_the_chosen_area(tmp_path):
    archives = {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))]),
                "ECL2.DAX": make_dax([(1, print_block([enc("B"), enc("C")]))])}
    doc = run_one(tmp_path, archives, areas=(2,))
    assert [a["area"] for a in doc["archives"]] == [2]
    assert cov(doc, 2, "conservative")["translatable_unobserved"] == 2
    assert all(r["area"] == 2 for r in doc["translatable"])


def test_coverage_rows_per_area_and_framing(tmp_path):
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    rows = {(c["area"], c["framing"]) for c in doc["coverage"]}
    assert rows == {(1, "conservative"), (1, "spec-menus"),
                    ("all", "conservative"), ("all", "spec-menus")}


def test_non_ecl_block_is_not_walked_and_not_counted(tmp_path):
    good = print_block([enc("A")])
    bad = bytes(b"\x00\x00") + good[2:]          # wrong ECL magic
    doc = run_one(tmp_path, {"ECL1.DAX": make_dax([(1, good), (2, bad)])})
    assert block_of(doc, 1)["status"] == "non-ecl"
    c = cov(doc, 1, "conservative")
    assert c["blocks_walked"] == 1
    assert c["blocks_not_walked"] == 1
    assert c["instructions"] == 2


# --------------------------------------------------------------------------
# Refusals
# --------------------------------------------------------------------------

def test_refuses_missing_install(tmp_path):
    with pytest.raises(tr.Refusal):
        tr.run(tmp_path / "nope", data_out(tmp_path), areas=(1,), gate_path=None)


def test_refuses_missing_archive(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    with pytest.raises(tr.Refusal):
        tr.run(install, data_out(tmp_path), areas=(1, 2), gate_path=None)


def test_refuses_container_error(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": b"\xff\xff\x00"})
    with pytest.raises(tr.Refusal):
        tr.run(install, data_out(tmp_path), areas=(1,), gate_path=None)


def test_refuses_output_outside_data(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    with pytest.raises(tr.Refusal):
        tr.run(install, tmp_path / "out", areas=(1,), gate_path=None)
    assert not (tmp_path / "out").exists()


def test_refuses_output_inside_install(tmp_path):
    install = make_install(tmp_path / "data", {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    with pytest.raises(tr.Refusal):
        tr.run(install, install / "out", areas=(1,), gate_path=None)


def test_refuses_bad_area(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    with pytest.raises(tr.Refusal):
        tr.run(install, data_out(tmp_path), areas=(9,), gate_path=None)


def test_main_returns_two_on_refusal(tmp_path, capsys):
    rc = tr.main(["--install", str(tmp_path / "nope"), "--out", str(data_out(tmp_path))])
    assert rc == 2
    assert "refusal" in capsys.readouterr().err


def test_main_refuses_area_out_of_range(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    assert tr.main(["--install", str(install), "--out", str(data_out(tmp_path)),
                    "--area", "0"]) == 2


def test_main_writes_outputs_and_returns_zero(tmp_path, capsys):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    out = data_out(tmp_path)
    assert tr.main(["--install", str(install), "--out", str(out), "--area", "1"]) == 0
    assert (out / tr.OUT_JSON).is_file() and (out / tr.OUT_MD).is_file()
    out_text = capsys.readouterr().out
    assert "conservative observed 0, unobserved 1" in out_text
    assert "spec-menus observed 0, unobserved 1" in out_text


# --------------------------------------------------------------------------
# Output contract, determinism, install never written
# --------------------------------------------------------------------------

def test_json_schema_and_playable_false(tmp_path):
    out = data_out(tmp_path)
    run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])}, out=out)
    j = json.loads((out / tr.OUT_JSON).read_text(encoding="utf-8"))
    assert j["schema"] == "openua.por-ecl-translation"
    assert j["schema_version"] == 1
    assert j["playable"] is False and j["runtime_verified"] is False
    assert "SUBSET TRANSLATION REPORT" in j["status"]


def test_markdown_states_timing_and_cell_limits(tmp_path):
    out = data_out(tmp_path)
    run_one(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])}, out=out)
    md = (out / tr.OUT_MD).read_text(encoding="utf-8")
    assert "does NOT say when its message plays" in md
    assert "map cells" in md
    assert "Status: **SUBSET TRANSLATION REPORT**" in md


def test_output_is_deterministic(tmp_path):
    archives = {"ECL1.DAX": make_dax([(1, print_block([enc("A"), enc("B")]))])}
    o1, o2 = data_out(tmp_path, "a"), data_out(tmp_path, "b")
    run_one(tmp_path, archives, out=o1)
    run_one(tmp_path, archives, out=o2)
    assert (o1 / tr.OUT_JSON).read_bytes() == (o2 / tr.OUT_JSON).read_bytes()
    assert (o1 / tr.OUT_MD).read_bytes() == (o2 / tr.OUT_MD).read_bytes()


def test_no_absolute_install_path_in_outputs(tmp_path):
    out = data_out(tmp_path)
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    tr.run(install, out, areas=(1,), gate_path=None)
    text = (out / tr.OUT_JSON).read_text(encoding="utf-8")
    assert str(install) not in text
    assert str(tmp_path) not in text


def test_install_is_never_written(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(1, print_block([enc("A")]))])})
    before = {p.name: (p.stat().st_size, p.read_bytes()) for p in install.iterdir()}
    tr.run(install, data_out(tmp_path), areas=(1,), gate_path=None)
    after = {p.name: (p.stat().st_size, p.read_bytes()) for p in install.iterdir()}
    assert before == after
    assert sorted(p.name for p in install.iterdir()) == ["ECL1.DAX"]


def test_refused_run_writes_nothing(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": b"\xff\xff\x00"})
    out = data_out(tmp_path)
    with pytest.raises(tr.Refusal):
        tr.run(install, out, areas=(1,), gate_path=None)
    assert not out.exists()


# --------------------------------------------------------------------------
# Real install (skips without it; reads only)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not REAL_INSTALL.is_dir(), reason="Pool of Radiance install not present")
def test_real_install_structure(tmp_path):
    out = data_out(tmp_path, "real")
    doc = tr.run(REAL_INSTALL, out, areas=tr.AREAS, gate_path=None)
    assert doc["schema"] == "openua.por-ecl-translation"
    assert doc["playable"] is False
    assert len(doc["archives"]) == 8
    assert len(doc["coverage"]) == 8 * 2 + 2
    for c in doc["coverage"]:
        assert c["instructions"] >= c["translatable_observed"] + c["translatable_unobserved"]
        assert c["bytes_uncovered"] >= 0
    for r in doc["translatable"]:
        assert r["opcode"] in ("0x11", "0x12")
        assert r["framings"]
    assert (out / tr.OUT_JSON).is_file()
