"""Tests for tools/por_loadpieces_trace.py (PoR LOAD_PIECES 0x37 operand trace).

Synthetic fixtures (the default suite needs no retail data):
  * DAX container and signed-byte RLE written as in tests/test_por_ecl.py;
  * ECL block: magic 0x1388, five far pointers, body from byte 22;
  * WALLDEF and GEO archives are written only for their TOC block ids.

Every expected value below is derived by hand from the instruction bytes. The
tests pin the mechanism (framing, predecessors, dataflow, refusals), not any PoR
semantic. The optional retail test runs only when OPENUA_POR_INSTALL names a PoR
POOLRAD folder, and it is skipped otherwise.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as pe  # noqa: E402
import por_loadpieces_census as lc  # noqa: E402
import por_loadpieces_trace as lt  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
VBASE = 0x8000  # synthetic blocks: header slots point at VBASE + 22 (offset 22)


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
    """Code 0x02 literal word, 3 bytes: word = (val << 8) | high."""
    return bytes([0x02, word & 0xFF, (word >> 8) & 0xFF])


def v7f(addr: int) -> bytes:
    """Code 0x7F, 2 bytes: word = high (spec 2.2)."""
    return bytes([0x7F, addr & 0xFF])


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


EXIT = ins(0x00)


def ecl_block(body: bytes, slot_vaddrs=None) -> bytes:
    """Header with five far pointers. Default: every slot is VBASE + 22 (offset 22)."""
    if slot_vaddrs is None:
        slot_vaddrs = [VBASE + 22] * 5
    head = bytearray(b"\x88\x13")
    for v in slot_vaddrs:
        head += b"\x01\x01" + v.to_bytes(2, "little")
    return bytes(head) + body


def write_install(root: Path, ecl_block_bytes: bytes, walldef_ids=(), geo_ids=(),
                  ecl_archives=range(1, 9)) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    ecl = make_dax([(18, ecl_block_bytes)])
    for n in ecl_archives:
        (root / ("ECL%d.DAX" % n)).write_bytes(ecl)
    for n in range(1, 9):
        ids = walldef_ids if n == 1 else (99,)
        (root / ("WALLDEF%d.DAX" % n)).write_bytes(make_dax([(i, b"\x00" * 4) for i in ids] or [(99, b"\x00")]))
        gids = geo_ids if n == 2 else (99,)
        (root / ("GEO%d.DAX" % n)).write_bytes(make_dax([(i, b"\x00" * 4) for i in gids] or [(99, b"\x00")]))
    return root


def trace_of(install: Path, out: Path, vbase=None) -> tuple[dict, int]:
    """Trace, then write outputs exactly as the CLI does."""
    result, code = lt.trace(install, out, vbase)
    lt.write_outputs(result, out)
    return result, code


def occs(result: dict, framing: str, archive: str = "ECL1.DAX") -> list:
    """Occurrences in one archive and framing (the synthetic install repeats the block in ECL1-8)."""
    return [o for o in result["load_pieces"] if o["framing"] == framing and o["archive"] == archive]


# ---- resolved fields and operand roles -------------------------------------

def test_literal_operands_resolved_in_both_framings(tmp_path):
    body = ins(0x37, lit(1), lit(3), lit(5)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, code = trace_of(inst, tmp_path / "out")
    assert code == 0 and result["diagnostics"] == []
    for fr in ("conservative", "spec-menus"):
        (o,) = occs(result, fr)
        r = o["resolved"]
        assert r["offset"] == 22 and r["length"] == 7
        assert r["raw_hex"] == "37 00 01 00 03 00 05"
        assert r["literal_set_arguments"] == {"set1_var3": 1, "set2_var2": 3, "set3_var1": 5}
        assert [x["offset"] for x in r["operands"]] == [23, 25, 27]
        assert all(x["kind"] == "literal-imm8" for x in r["operands"])
        assert [x["raw_hex"] for x in r["operands"]] == ["00 01", "00 03", "00 05"]


def test_word_literal_and_two_byte_variable_kinds(tmp_path):
    body = ins(0x37, litw(0x0123), v7f(0x20), lit(9)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    kinds = [x["kind"] for x in o["resolved"]["operands"]]
    assert kinds == ["literal-imm16", "memory-ref-2byte", "literal-imm8"]
    # word literal keeps its 16-bit value; the code 0x7F address is the high byte
    assert o["resolved"]["operands"][0]["value"] == 0x0123
    assert o["resolved"]["operands"][1]["address"] == "0x0020"
    assert o["resolved"]["literal_set_arguments"]["set1_var3"] == 0x0123
    assert o["resolved"]["literal_set_arguments"]["set2_var2"] is None


# ---- control-flow predecessors ---------------------------------------------

def test_fall_through_predecessor_and_unreachable_after_goto(tmp_path):
    # GOTO (4 bytes, offset 22) jumps over the 0x37 (offset 26) to EXIT at 33.
    body = ins(0x01, litw(VBASE + 33)) + ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    cf = o["candidate"]["control_flow"]
    assert o["resolved"]["offset"] == 26
    assert cf["fallthrough_predecessor"]["mnemonic"] == "GOTO"
    assert cf["fallthrough_predecessor"]["falls_through"] is False
    assert cf["jump_predecessors"] == []
    assert cf["reachable_from_entry"] is False
    assert o["candidate"]["dataflow"]["status"].startswith("not-computed: occurrence not reachable")


def test_jump_predecessor_under_candidate_base(tmp_path):
    # GOTO at 22 targets the 0x37 at 26 directly; the base is the candidate VBASE.
    body = ins(0x01, litw(VBASE + 26)) + ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    cf = o["candidate"]["control_flow"]
    assert cf["base"] == "0x8000"
    assert cf["base_source"] == "candidate:header-slot0-minus-22"
    assert cf["jump_predecessors"] == [{"source": 22, "kind": "goto", "operand_offset": 23}]
    assert cf["reachable_from_entry"] is True
    assert o["candidate"]["dataflow"]["status"] == "computed"
    assert any("candidate only" in x for x in o["unknown"])


def test_user_vbase_is_used_and_labelled(tmp_path):
    # Jump targets use base 0x7000; header slots (and so the candidate) use 0x8000.
    body = ins(0x01, litw(0x7000 + 26)) + ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    default, _ = trace_of(inst, tmp_path / "out_default")
    (d,) = occs(default, "spec-menus")
    assert d["candidate"]["control_flow"]["jump_predecessors"] == []
    user, _ = trace_of(inst, tmp_path / "out_user", vbase=0x7000)
    (u,) = occs(user, "spec-menus")
    cf = u["candidate"]["control_flow"]
    assert cf["base_source"] == "user-supplied"
    assert cf["jump_predecessors"] == [{"source": 22, "kind": "goto", "operand_offset": 23}]
    assert "user-supplied" in user["base_policy"]


# ---- dataflow ---------------------------------------------------------------

def test_dominating_save_gives_candidate_value_for_memory_operand(tmp_path):
    # SAVE literal 2 to address 0x20 (offset 22), then 0x37 whose set1 reads 0x20.
    body = ins(0x09, lit(2), v7f(0x20)) + ins(0x37, v7f(0x20), lit(3), lit(4)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    assert o["resolved"]["literal_set_arguments"]["set1_var3"] is None
    s1 = o["candidate"]["set_arguments_from_dataflow"]["set1_var3"]
    assert s1["value_candidate"] == 2
    assert "offset 22" in s1["basis"]
    assert o["candidate"]["dataflow"]["status"] == "computed"
    dom = o["candidate"]["dataflow"]["dominating_writes"]
    assert [(w["offset"], w["dest"]["address"], w["value"]) for w in dom] == [(22, "0x0020", 2)]


def test_bypassable_save_does_not_dominate(tmp_path):
    # ON_GOTO (11 bytes, offset 22): selector 0; targets 0x0026 (to 0x37) and 0x0021 (to SAVE).
    # The SAVE at 33 is reached only through the second target; the 0x37 at 38 is
    # reached directly, so the SAVE does not dominate it.
    body = (ins(0x25, lit(0), lit(2), litw(VBASE + 38), litw(VBASE + 33))
            + ins(0x09, lit(2), v7f(0x20))
            + ins(0x37, v7f(0x20), lit(3), lit(4)) + EXIT)
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    assert o["candidate"]["dataflow"]["status"] == "computed"
    assert o["candidate"]["dataflow"]["dominating_writes"] == []
    nd = o["candidate"]["dataflow"]["non_dominating_writes"]
    assert [w["offset"] for w in nd] == [33]
    assert o["candidate"]["set_arguments_from_dataflow"]["set1_var3"]["value_candidate"] is None


def test_unresolved_edge_from_reachable_source_blocks_dominance(tmp_path):
    # Same shape as above, but the first ON_GOTO target is a code 0x00 literal,
    # which the decoder treats as indirect: its target is unknown.
    body = (ins(0x25, lit(0), lit(2), lit(38), litw(VBASE + 32))
            + ins(0x09, lit(2), v7f(0x20))
            + ins(0x37, v7f(0x20), lit(3), lit(4)) + EXIT)
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    st = o["candidate"]["dataflow"]["status"]
    assert st.startswith("not-computed: unresolved edge(s) from reachable offset(s) 22")
    assert o["candidate"]["dataflow"]["dominating_writes"] == []
    assert o["candidate"]["set_arguments_from_dataflow"]["set1_var3"]["value_candidate"] is None
    assert any("indirect" in u for u in o["unknown"])


def test_unresolved_header_slot_blocks_dominance(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    slots = [VBASE + 22, VBASE + 22, VBASE + 500, VBASE + 22, VBASE + 22]
    inst = write_install(tmp_path / "in", ecl_block(body, slot_vaddrs=slots))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    assert o["candidate"]["dataflow"]["status"].startswith(
        "not-computed: header slot(s) 2 are not instruction starts")


def test_tail_scope_is_labelled_on_stopped_walk(tmp_path):
    # 0xFF is not in the opcode table: the walk stops after the 0x37.
    body = ins(0x37, lit(1), lit(2), lit(3)) + b"\xFF"
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    cfg = o["candidate"]["control_flow"]["cfg_status"]
    assert "decoded-prefix paths only" in cfg
    assert o["candidate"]["dataflow"]["scope"] == "decoded-prefix-paths-only"
    assert any("undecoded tail" in u for u in o["unknown"])


# ---- WALLDEF and GEO presence (TOC only) -----------------------------------

def test_walldef_presence_and_preceding_load_files_geo_id(tmp_path):
    # LOAD_FILES (0x21) with arg0 = 3, then 0x37 with set ids 3, 22, 127.
    body = ins(0x21, lit(3), lit(0), lit(0)) + ins(0x37, lit(3), lit(22), lit(127)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body), walldef_ids=(3,), geo_ids=(3,))
    result, code = trace_of(inst, tmp_path / "out")
    assert code == 0
    (o,) = occs(result, "spec-menus")
    wd = o["candidate"]["walldef_block_id_presence"]
    assert wd["set1_var3"]["archives_with_block_id"] == ["WALLDEF1.DAX"]
    assert wd["set2_var2"]["present_in_any_walldef"] is False
    assert wd["set3_var1"]["present_in_any_walldef"] is False
    lf = o["candidate"]["control_flow"]["preceding_load_files"]
    assert lf["arg0_value"] == 3
    assert lf["geo_archives_with_block_id"] == ["GEO2.DAX"]
    assert "candidate" in lf["status"]
    # the same block is in all eight ECL archives, under both framings
    assert result["summary"]["preceding_load_files_arg0_has_geo_block_id"] == 16


def test_cok_branch_reading_is_labelled_hypothesis(tmp_path):
    body = ins(0x37, lit(127), lit(127), lit(127)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    h = o["candidate"]["cok_branch_reading"]
    assert h["status"] == lc.HYPOTHESIS_STATUS
    assert h["sets"] == {"1": "load-walldef-block-0", "2": "not-loaded", "3": "not-loaded"}
    assert o["resolved"]["literal_set_arguments"]["set1_var3"] == 127


# ---- reconciliation, determinism, safety -----------------------------------

def test_occurrence_keys_match_census(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + ins(0x13) + ins(0x37, lit(4), lit(5), lit(6)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    trace_result, _ = trace_of(inst, tmp_path / "out_t")
    census_result, _ = lc.census(inst, tmp_path / "out_c")

    def key_t(o):
        return (o["archive"], o["toc_index"], o["block_id"], o["framing"], o["resolved"]["offset"])

    def key_c(o):
        return (o["archive"], o["toc_index"], o["block_id"], o["framing"], o["instruction_offset"])

    assert sorted(map(key_t, trace_result["load_pieces"])) == sorted(map(key_c, census_result["load_pieces"]))
    assert len(trace_result["load_pieces"]) == 32  # 8 archives x 2 occurrences x 2 framings


def test_outputs_deterministic_and_path_free(tmp_path):
    body = ins(0x09, lit(2), v7f(0x20)) + ins(0x37, v7f(0x20), lit(3), lit(4)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body), walldef_ids=(3,))
    trace_of(inst, tmp_path / "a")
    trace_of(inst, tmp_path / "b")
    for name in ("por_loadpieces_trace.json", "por_loadpieces_trace_report.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    text = (tmp_path / "a" / "por_loadpieces_trace.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert "playable\": false" in text


def test_source_archives_unchanged(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body), walldef_ids=(1,))
    before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inst.iterdir()}
    trace_of(inst, tmp_path / "out")
    after = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in inst.iterdir()}
    assert before == after


def test_output_inside_source_is_refused(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    rc = lt.main(["--install", str(inst), "-o", str(inst / "out")])
    assert rc == 2
    assert not (inst / "out").exists()


def test_output_in_repo_outside_data_is_refused(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    target = REPO_ROOT / "docs" / "_trace_refusal_probe"
    rc = lt.main(["--install", str(inst), "-o", str(target)])
    assert rc == 2
    assert not target.exists()


def test_bad_vbase_is_refused(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    assert lt.main(["--install", str(inst), "-o", str(tmp_path / "out"), "--vbase", "zz"]) == 2
    assert lt.main(["--install", str(inst), "-o", str(tmp_path / "out"), "--vbase", "0x10000"]) == 2


def test_missing_archives_give_exit_one_and_still_write(tmp_path):
    body = ins(0x37, lit(1), lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body), ecl_archives=range(1, 4))
    rc = lt.main(["--install", str(inst), "-o", str(tmp_path / "out")])
    assert rc == 1
    data = json.loads((tmp_path / "out" / "por_loadpieces_trace.json").read_text(encoding="utf-8"))
    assert data["summary"]["archives_present"] == 3
    assert {d["code"] for d in data["diagnostics"]} == {"archive-absent"}


def test_no_text_strings_in_output(tmp_path):
    # An inline string operand (code 0x80) keeps length and hash only.
    body = ins(0x37, bytes([0x80, 3]) + b"ABC", lit(2), lit(3)) + EXIT
    inst = write_install(tmp_path / "in", ecl_block(body))
    result, _ = trace_of(inst, tmp_path / "out")
    (o,) = occs(result, "spec-menus")
    assert o["resolved"]["operands"][0]["kind"] == "string"
    text = (tmp_path / "out" / "por_loadpieces_trace.json").read_text(encoding="utf-8")
    assert "ABC" not in text


# ---- optional retail anchor (skipped unless OPENUA_POR_INSTALL is set) ------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="set OPENUA_POR_INSTALL to the PoR POOLRAD folder")
def test_retail_trace_reconciles_with_census(tmp_path):
    install = Path(RETAIL)
    result, code = lt.trace(install, tmp_path / "retail", None)
    census_result, _ = lc.census(install, tmp_path / "retail_census")
    assert len(result["load_pieces"]) == len(census_result["load_pieces"]) == 35
    assert code == 0
    assert result["summary"]["per_framing"]["conservative"]["occurrences"] == 10
    assert result["summary"]["per_framing"]["spec-menus"]["occurrences"] == 25
    for o in result["load_pieces"]:
        assert o["candidate"]["control_flow"]["base_source"].startswith("candidate:")
        assert o["unknown"]
