"""Tests for tools/por_ecl_entry_table.py (hypothesis probe, playable: false).

Synthetic fixtures only by default (DAX and ECL writers copied in shape from
tests/test_por_ecl.py). The real-install check runs only when OPENUA_POR_INSTALL
names a PoR install folder that holds ECL2.DAX, and it is skipped otherwise.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_entry_table as T  # noqa: E402

TARGET = "A HEALTHY-LOOKING GOBLIN IS INSTRUCTING"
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
    """Test-only encoder for the PoR 6-bit codec: char = v + 0x40 for v <= 0x1F, else v.
    Uppercase letters map to v = c - 0x40; other printable characters map to themselves.
    Padded with value-0 (skipped) groups to a multiple of four values."""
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
    return bytes([0x00, v & 0xFF])


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


def ecl_block(body: bytes, vbase: int = TEST_VBASE) -> bytes:
    """Magic + five far pointers (segment 0x0101, vaddr vbase + 22 + k) + body."""
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (vbase + 22 + k).to_bytes(2, "little")
    return bytes(head) + body


def write_dax(tmp_path: Path, block: bytes, bid: int = 20, name: str = "ECL2.DAX") -> Path:
    p = tmp_path / "src" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_dax([(bid, block)]))
    return p


def run_on(block: bytes, ids, tmp_path: Path, **kw):
    dax = make_dax([(20, block)])
    opts = dict(block_id=20, index=None, window=12, vbase=TEST_VBASE, slot_base=128,
                dark=[], control=[], target=TARGET)
    opts.update(kw)
    return T.run(dax, "ECL2.DAX", opts["block_id"], opts["index"], ids, opts["window"],
                 opts["vbase"], opts["slot_base"], opts["dark"], opts["control"], opts["target"])


def entry(doc, ident):
    return next(e for e in doc["entries"] if e["id"] == ident)


# A body with a known instruction order: PICTURE x n, then PRINTCLEAR with the target.
def body_with_target_after(n_pictures: int) -> bytes:
    body = b"".join(ins(0x0E, lit(7)) for _ in range(n_pictures))
    body += ins(0x12, strop(TARGET))
    body += ins(0x00)  # EXIT
    return body


# ---- id parsing --------------------------------------------------------------

def test_parse_ids_range_and_list():
    assert T.parse_ids("128-130") == [128, 129, 130]
    assert T.parse_ids("128,130") == [128, 130]
    assert T.parse_ids("130,128,130") == [128, 130]


@pytest.mark.parametrize("bad", ["", "a-b", "141-128", "x"])
def test_parse_ids_refuses(bad):
    with pytest.raises(E.EclError, match="bad id list"):
        T.parse_ids(bad)


# ---- header slots and candidate resolution -----------------------------------

def test_h1_maps_id_to_slot_and_offset_under_vbase():
    block = ecl_block(ins(0x00) * 4)
    hdr = E.parse_header(block)
    # slot 2 has vaddr vbase + 24; under vbase the offset is 24
    r = T.resolve_candidate("H1", 130, hdr, len(block), TEST_VBASE, 128)
    assert r == {"slot": 2, "offset": 24, "status": "walked", "basis": T.CANDIDATES["H1"]["basis"]}
    r = T.resolve_candidate("H1", 133, hdr, len(block), TEST_VBASE, 128)
    assert r["status"] == "no-entry" and r["slot"] is None


def test_h1_slot_base_is_a_parameter():
    block = ecl_block(ins(0x00) * 4)
    hdr = E.parse_header(block)
    r = T.resolve_candidate("H1", 2, hdr, len(block), TEST_VBASE, 0)
    assert r["slot"] == 2 and r["offset"] == 24


def test_h2_direct_slot_only_for_small_ids():
    block = ecl_block(ins(0x00) * 4)
    hdr = E.parse_header(block)
    assert T.resolve_candidate("H2", 2, hdr, len(block), TEST_VBASE, 128)["status"] == "slot-only"
    assert T.resolve_candidate("H2", 130, hdr, len(block), TEST_VBASE, 128)["status"] == "no-entry"


def test_h3_raw_offset_and_in_header_label():
    block = ecl_block(ins(0x00) * 200)
    hdr = E.parse_header(block)
    assert T.resolve_candidate("H3", 5, hdr, len(block), TEST_VBASE, 128)["status"] == "in-header"
    r = T.resolve_candidate("H3", 130, hdr, len(block), TEST_VBASE, 128)
    assert r["status"] == "walked" and r["offset"] == 130
    assert T.resolve_candidate("H3", 5000, hdr, len(block), TEST_VBASE, 128)["status"] == "out-of-block"


def test_h4_vaddr_falsifier_is_out_of_block_for_default_ids_under_real_base():
    block = ecl_block(ins(0x00) * 200)
    hdr = E.parse_header(block)
    for ident in T.DEFAULT_IDS:
        r = T.resolve_candidate("H4", ident, hdr, len(block), E.POR_VBASE, 128)
        assert r["status"] == "out-of-block", ident


# ---- walk from a candidate offset --------------------------------------------

def test_walk_from_header_end_equals_linear_walk():
    block = ecl_block(body_with_target_after(3))
    lin, _, _ = E.walk_block(block, T.FRAMING, por_strings=True)
    again, _ = T.walk_from(block, E.ECL_HEADER_LEN)
    assert [i.offset for i in again] == [i.offset for i in lin]


def test_walk_from_every_linear_start_is_a_suffix_of_the_linear_walk():
    block = ecl_block(body_with_target_after(4))
    lin, _, _ = E.walk_block(block, T.FRAMING, por_strings=True)
    offsets = [i.offset for i in lin]
    for s in offsets:
        sub, stop = T.walk_from(block, s)
        assert [i.offset for i in sub] == [o for o in offsets if o >= s], s
        assert stop.kind == "end-of-block" or stop.offset >= s


def test_walk_from_shifts_offsets_back_to_block_coordinates():
    block = ecl_block(body_with_target_after(2))
    second = 22 + 3  # the first PICTURE is 3 bytes (opcode, code, high)
    insts, _ = T.walk_from(block, second)
    assert insts[0].offset == second
    assert insts[0].opcode == block[second] == 0x0E


# ---- target search and window -------------------------------------------------

def test_target_within_window_is_reported():
    block = ecl_block(body_with_target_after(3))
    doc = run_on(block, [128], None)
    r = entry(doc, 128)["candidates"]["H1"]
    assert r["status"] == "walked"
    assert r["target_in_window"] is True
    assert r["target_instruction_index"] == 3


def test_target_beyond_window_is_reached_but_not_in_window():
    block = ecl_block(body_with_target_after(15))
    doc = run_on(block, [128], None, window=12)
    r = entry(doc, 128)["candidates"]["H1"]
    assert r["target_in_window"] is False
    assert r["target_instruction_index"] == 15
    assert len(r["window"]) == 12


def test_window_length_is_honoured():
    block = ecl_block(body_with_target_after(15))
    doc = run_on(block, [128], None, window=4)
    assert len(entry(doc, 128)["candidates"]["H1"]["window"]) == 4


def test_pack_text_round_trips_through_decoder_string_record():
    block = ecl_block(body_with_target_after(0))
    insts, _ = T.walk_from(block, 22)
    op = insts[0].operands[0]
    raw = E.read_operand(block, insts[0].offset + 1)
    rec = E.por_string_record(block, raw)
    assert rec["status"] == "candidate"
    assert rec["candidate_text"] == TARGET
    assert op["por_decoded"]["candidate_text"] == TARGET


# ---- flags ------------------------------------------------------------------

@pytest.mark.parametrize("opcode,cls", [
    (0x0E, "display"), (0x12, "display"), (0x37, "display"),
    (0x09, "store"), (0x2F, "store"),
    (0x1F, "no-semantics"), (0x20, "block-switch"),
])
def test_flag_classes(opcode, cls):
    assert T._flag(opcode)[0] == cls


@pytest.mark.parametrize("opcode", [0x00, 0x01, 0x03, 0x16, 0x1B, 0x2D])
def test_unflagged_control_opcodes(opcode):
    assert T._flag(opcode) is None


def test_flags_appear_in_entry_output():
    block = ecl_block(ins(0x0E, lit(9)) + ins(0x03, lit(1), lit(2)) + ins(0x00))
    doc = run_on(block, [128], None)
    flags = entry(doc, 128)["candidates"]["H1"]["flags"]
    assert [(f["mnemonic"], f["class"]) for f in flags] == [("PICTURE", "display")]


# ---- group summary and prelude ----------------------------------------------

def test_group_summary_dark_only_opcodes():
    # COMPARE (3 bytes + 2 operands = 5 bytes) at offset 22, PICTURE at 27, EXIT at 30.
    # Slot 0 (id 128, control) points at 22; slot 1 (id 129, dark) points at 27.
    # With window 1 each walk shows exactly its first instruction.
    body = ins(0x03, lit(1), lit(2)) + ins(0x0E, lit(9)) + ins(0x00)
    head = bytearray(b"\x88\x13")
    for vaddr in (22, 27, 30, 31, 32):
        head += b"\x01\x01" + (TEST_VBASE + vaddr).to_bytes(2, "little")
    block = bytes(head) + body
    doc = run_on(block, [128, 129], None, window=1, dark=[129], control=[128])
    s = doc["group_summary"]["H1"]
    assert s["dark_ids_walked"] == [129]
    assert s["control_ids_walked"] == [128]
    assert s["dark_opcodes"] == ["0x0E"]
    assert s["control_opcodes"] == ["0x03"]
    assert s["dark_only_opcodes"] == ["0x0E"]
    assert s["control_only_opcodes"] == ["0x03"]
    assert [f["mnemonic"] for f in s["dark_flagged"]] == ["PICTURE"]


def test_prelude_hits_are_reported_for_matching_bytes():
    block = ecl_block(ins(0x00) * 4)
    doc = run_on(block, [0x88, 0x7F, 0x80], None)  # 0x88 is the magic low byte
    assert entry(doc, 0x88)["prelude_hits"] == [0]
    assert entry(doc, 0x7F)["prelude_hits"] == []
    # 0x80 is the high byte of each vaddr under vbase 0x8000: it matches at 5, 9, 13, 17, 21
    assert entry(doc, 0x80)["prelude_hits"] == [5, 9, 13, 17, 21]


# ---- determinism, labels and no absolute paths ------------------------------

def test_output_is_deterministic_and_has_no_absolute_paths(tmp_path):
    block = ecl_block(body_with_target_after(3))
    a = json.dumps(run_on(block, T.DEFAULT_IDS, None, dark=T.DEFAULT_DARK,
                          control=T.DEFAULT_CONTROL), sort_keys=True)
    b = json.dumps(run_on(block, T.DEFAULT_IDS, None, dark=T.DEFAULT_DARK,
                          control=T.DEFAULT_CONTROL), sort_keys=True)
    assert a == b
    assert ":\\" not in a and "/tmp" not in a and str(tmp_path) not in a


def test_labels_and_refusal_flags_present():
    doc = run_on(ecl_block(ins(0x00) * 4), [128], None)
    assert doc["status"] == "hypothesis"
    assert doc["playable"] is False and doc["accepted"] is False
    assert doc["runtime_verified"] is False
    assert doc["schema"] == "openua.por-ecl-entry-table"
    for c in ("H1", "H2", "H3", "H4"):
        assert T.CANDIDATES[c]["label"].startswith("HYPOTHESIS")
    assert doc["vbase"]["label"] == "user-supplied"


def test_default_vbase_is_labelled_conditional():
    doc = T.run(make_dax([(20, ecl_block(ins(0x00) * 4))]), "ECL2.DAX", 20, None, [128], 12,
                E.POR_VBASE, 128, [], [], TARGET)
    assert doc["vbase"]["label"].startswith("conditional")


def test_group_name_partition():
    assert T.group_name(129, [129], [128]) == "dark"
    assert T.group_name(128, [129], [128]) == "control"
    assert T.group_name(131, [129], [128]) == "other"


# ---- CLI --------------------------------------------------------------------

def test_cli_writes_outputs_under_tmp(tmp_path):
    src = write_dax(tmp_path, ecl_block(body_with_target_after(3)))
    out = tmp_path / "out"
    rc = T.main(["--dax", str(src), "--block", "20", "--ids", "128-130", "--vbase", hex(TEST_VBASE),
                 "-o", str(out)])
    assert rc == 0
    doc = json.loads((out / "por_ecl_entry_table.json").read_text(encoding="utf-8"))
    assert doc["playable"] is False and [e["id"] for e in doc["entries"]] == [128, 129, 130]
    assert (out / "por_ecl_entry_table.md").is_file()


def test_cli_refuses_output_inside_source_folder(tmp_path):
    src = write_dax(tmp_path, ecl_block(ins(0x00) * 4))
    rc = T.main(["--dax", str(src), "--block", "20", "-o", str(src.parent / "out")])
    assert rc == 2


def test_cli_refuses_bad_ids(tmp_path):
    src = write_dax(tmp_path, ecl_block(ins(0x00) * 4))
    rc = T.main(["--dax", str(src), "--block", "20", "--ids", "141-128", "-o", str(tmp_path / "o")])
    assert rc == 2


def test_cli_requires_output(tmp_path):
    src = write_dax(tmp_path, ecl_block(ins(0x00) * 4))
    with pytest.raises(SystemExit):
        T.main(["--dax", str(src)])


# ---- real install (opt-in) ---------------------------------------------------

INSTALL = os.environ.get("OPENUA_POR_INSTALL")


def _has_ecl2() -> bool:
    if not INSTALL:
        return False
    root = Path(INSTALL)
    return (root / "ECL2.DAX").is_file() or (root / "POOLRAD" / "ECL2.DAX").is_file()


@pytest.mark.skipif(not _has_ecl2(), reason="OPENUA_POR_INSTALL not set or ECL2.DAX not found")
def test_real_ecl2_block20_entry_table_numbers():
    src = E.resolve_source(None, INSTALL, 2)
    doc = T.run(src.read_bytes(), src.name, 20, None, T.DEFAULT_IDS, 12, E.POR_VBASE,
                128, T.DEFAULT_DARK, T.DEFAULT_CONTROL, TARGET)
    assert doc["block"]["length"] == 7679
    assert [p["vaddr_hex"] for p in doc["block"]["pointers"]] == \
        ["0x9914", "0x9975", "0x9A0E", "0x9A49", "0x9A5E"]
    assert doc["target"]["linear_locations"][0]["offset_hex"] == "0x058A"
    assert doc["target"]["linear_locations"][0]["instruction_index"] == 186
    e130 = entry(doc, 130)["candidates"]["H1"]
    assert e130["offset_hex"] == "0x0110" and e130["target_in_window"] is False
    assert e130["target_instruction_index"] == 145
    assert entry(doc, 137)["candidates"]["H1"]["status"] == "no-entry"
    assert entry(doc, 141)["candidates"]["H1"]["status"] == "no-entry"
    assert entry(doc, 136)["prelude_hits"] == [0]
    assert "0x0E" in doc["group_summary"]["H1"]["dark_only_opcodes"]
