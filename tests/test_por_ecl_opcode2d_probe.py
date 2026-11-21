"""Tests for tools/por_ecl_opcode2d_probe.py (PoR ECL opcode 0x2D handler, GAME.OVR:0x3A15).

The default suite runs on a synthetic routine built here with the same instruction forms as
0x3A15 (a far call, a compare with a branch, a stored return byte, a retf). It covers the path
walk, the callee-return precondition, an exact mutation, an unmodelled opcode, a backward
branch, fixup membership, near-call discovery, and the refusals.

The retail tests run only when OPENUA_POR_INSTALL names a PoR install folder and are skipped
otherwise. They pin what the probe reports for the user-supplied files; they do not test any
PoR semantics. The install is read-only: the tests hash it before and after the run.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl_opcode2d_probe as p  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

RETAIL = os.environ.get("OPENUA_POR_INSTALL", "")

SYN_ENTRY = 0x100
SYN_RETF = 0x121
# Synthetic routine (file offsets). Same forms as 0x3A15: frame, far call with no
# pending arguments, cmp AX,imm with a branch, a pushed byte and a far call, a store of AL.
SYN_CODE = bytes.fromhex(
    "55 89 e5 83 ec 04"        # 0x100 push bp ; mov bp,sp ; sub sp,4
    " 9a 2a 00 2b 00"          # 0x106 call far 2b:002a
    " 3d 91 ac"                # 0x10b cmp ax,0xac91
    " 75 0e"                   # 0x10e jnz 0x11e
    " a0 ad 6a"                # 0x110 mov al,[0x6aad]
    " 50"                      # 0x113 push ax
    " 9a 34 00 d5 03"          # 0x114 call far 3d5:0034
    " a2 b1 6a"                # 0x119 mov [0x6ab1],al
    " eb 00"                   # 0x11c jmp 0x11e
    " 89 ec 5d cb"             # 0x11e mov sp,bp ; pop bp ; retf
)
assert SYN_ENTRY + len(SYN_CODE) == SYN_RETF + 1


def _blob(code: bytes = SYN_CODE, at: int = SYN_ENTRY) -> bytes:
    buf = bytearray(0x400)
    buf[at:at + len(code)] = code
    return bytes(buf)


def _syn_facts(code: bytes = SYN_CODE):
    return p.routine_facts(_blob(code), entry=SYN_ENTRY, retf_expected=SYN_RETF)


# --- synthetic: path walk --------------------------------------------------------------------

def test_synthetic_two_paths_and_closed():
    f = _syn_facts()
    assert f["path_count"] == 2
    assert f["retf_offsets"] == [SYN_RETF]
    assert f["control_dataflow_closed"] is True
    assert f["unmodelled"] == [] and f["unreached_in_span"] == []
    assert f["sp_restored_before_retf_on_all_paths"] is True
    assert f["stack_slots_bp_relative"] == []


def test_synthetic_call_precondition_is_the_callee_return_word():
    f = _syn_facts()
    site = next(c for c in f["far_calls"] if c["at"] == 0x114)
    assert (site["seg"], site["off"]) == (0x03D5, 0x0034)
    assert site["path_count"] == 1
    # The compare tests the word the call at 0x106 returned (no offset), so the precondition is
    # exactly that word equal to the compare immediate.
    assert site["cond_sets"] == [["far call 0x00106 returns 0xAC91"]]


def test_synthetic_pushed_word_and_store_source():
    f = _syn_facts()
    site = next(c for c in f["far_calls"] if c["at"] == 0x114)
    arg = site["arg_sets"][0]
    assert len(arg) == 1
    assert arg[0] == "push AX: AH=0xAC (cmp-equal 0xAC91), AL=unknown (mem8 0x6AAD)"
    w = next(w for w in f["writes"] if w["addr"] == 0x6AB1)
    assert w["at"] == [0x119] and w["size"] == 1
    assert w["sources"][0].startswith("AL of AX = far-call return 0x00114")


def test_synthetic_mutation_changes_the_precondition():
    # Discriminating mutation: the compare's high byte 0xAC -> 0xAD (in memory only).
    mut = bytearray(SYN_CODE)
    assert mut[0x10D - SYN_ENTRY] == 0xAC      # cmp AX,imm16 at 0x10B: 3d 91 ac (high byte 0x10D)
    mut[0x10D - SYN_ENTRY] = 0xAD
    base = _syn_facts()
    mutant = _syn_facts(bytes(mut))
    b = next(c for c in base["far_calls"] if c["at"] == 0x114)["cond_sets"]
    m = next(c for c in mutant["far_calls"] if c["at"] == 0x114)["cond_sets"]
    assert b == [["far call 0x00106 returns 0xAC91"]]
    assert m == [["far call 0x00106 returns 0xAD91"]]
    assert b != m


def test_unmodelled_opcode_is_reported_and_not_closed():
    code = bytearray(SYN_CODE)
    code[0x106 - SYN_ENTRY] = 0xF4          # hlt in place of the far call (not modelled)
    f = _syn_facts(bytes(code))
    assert 0x106 in f["unmodelled"]
    assert f["control_dataflow_closed"] is False


def test_backward_branch_is_reported_and_not_closed():
    code = bytearray(SYN_CODE)
    code[0x11C - SYN_ENTRY + 1] = 0xF0      # jmp back into the routine (eb f0)
    f = _syn_facts(bytes(code))
    assert 0x11C in f["backward_branches"]
    assert f["control_dataflow_closed"] is False


def test_retf_expectation_is_checked():
    f = p.routine_facts(_blob(), entry=SYN_ENTRY, retf_expected=SYN_RETF + 1)
    assert f["control_dataflow_closed"] is False


# --- synthetic: fixup membership and callers ----------------------------------------------

def test_far_call_fixup_facts_seg_listed_off_not():
    f = _syn_facts()
    fileofs, codesz = 0x000, 0x200            # a synthetic overlay: code at file 0..0x1FF
    seg_rel = 0x114 + 3 - fileofs             # the seg word of the 9A at 0x114, overlay-relative
    rows = p.far_call_fixup_facts(f["far_calls"], fileofs, codesz, {seg_rel})
    row = next(r for r in rows if r["at"] == 0x114)
    assert row["seg_word_listed"] is True
    assert row["off_word_listed"] is False
    assert row["conditional"]["delta_established"] is False
    assert row["conditional"]["target_mapped"] is False
    assert row["conditional"]["loaded_seg"] is None


def test_near_callers_finds_a_backward_e8():
    # A near call whose rel16 is negative (the target lies before the call site).
    buf = bytearray(0x200)
    site, target = 0x180, 0x040
    buf[site] = 0xE8
    rel = (target - (site + 3)) & 0xFFFF          # 0xFEBD: a backward displacement
    buf[site + 1:site + 3] = struct.pack("<H", rel)
    hits = p.near_callers(bytes(buf), target)
    assert [h["site"] for h in hits] == [site]
    assert p.near_callers(bytes(buf), target + 1) == []


# --- refusals (no retail files needed) ----------------------------------------------------------

def test_probe_refuses_unpinned_install(tmp_path):
    (tmp_path / "GAME.OVR").write_bytes(b"x" * 16)
    (tmp_path / "START.EXE").write_bytes(b"MZ" + b"\x00" * 30)
    with pytest.raises(PorSourceError):
        p.probe(tmp_path, tmp_path.parent / "out-unpinned")


def test_main_refuses_output_inside_install(tmp_path):
    (tmp_path / "GAME.OVR").write_bytes(b"x")
    (tmp_path / "START.EXE").write_bytes(b"MZ")
    assert p.main(["--install", str(tmp_path), "-o", str(tmp_path / "inside")]) == 2


def test_main_refuses_missing_install(tmp_path):
    assert p.main(["--install", str(tmp_path / "nope"), "-o", str(tmp_path / "o")]) == 2


# --- retail-gated ---------------------------------------------------------------------------------

RETAIL_FAR_LITERALS = [
    (0x3A1E, 0x002B, 0x002A), (0x3A2B, 0x002B, 0x004D), (0x3A4C, 0x03D5, 0x0034),
    (0x3A7E, 0x03CA, 0x0025), (0x3A83, 0x00BA, 0x290B), (0x3AAB, 0x002B, 0x007A),
    (0x3ABA, 0x002B, 0x007A), (0x3AD2, 0x08AE, 0x00DC), (0x3AE2, 0x08AE, 0x00DC),
    (0x3AEE, 0x002B, 0x007F), (0x3B0D, 0x03D5, 0x002A),
]


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def retail(tmp_path_factory):
    install = Path(RETAIL)
    ovr = install / "GAME.OVR"
    exe = install / "START.EXE"
    before = (_file_hash(ovr), _file_hash(exe))
    out = tmp_path_factory.mktemp("opcode2d") / "out"
    doc, code = p.probe(install, out)
    after = (_file_hash(ovr), _file_hash(exe))
    return {"doc": doc, "code": code, "out": out, "before": before, "after": after}


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_pins_and_byte_checks(retail):
    doc = retail["doc"]
    assert doc["source"]["all_pins_match"] is True
    assert doc["all_byte_checks_pass"] is True
    assert all(c["ok"] for c in doc["byte_checks"])


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_routine_is_closed_with_one_retf(retail):
    r = retail["doc"]["routine"]
    assert r["path_count"] == 16
    assert r["retf_offsets"] == [0x3B18]
    assert r["control_dataflow_closed"] is True
    assert r["unmodelled"] == [] and r["unreached_in_span"] == []
    assert r["linear_span"]["start"] == 0x3A15 and r["linear_span"]["end"] == 0x3B18
    assert r["sp_restored_before_retf_on_all_paths"] is True
    assert r["stack_slots_bp_relative"] == [-4, -2]


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_far_call_literals_exact(retail):
    calls = [(c["at"], c["seg"], c["off"]) for c in retail["doc"]["far_calls"]]
    assert calls == RETAIL_FAR_LITERALS


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_fixup_membership_is_seg_only(retail):
    rows = retail["doc"]["far_call_fixup"]
    assert len(rows) == len(RETAIL_FAR_LITERALS)
    assert all(r["seg_word_listed"] for r in rows)
    assert not any(r["off_word_listed"] for r in rows)
    assert all(r["conditional"]["target_mapped"] is False for r in rows)
    assert all(r["conditional"]["delta_established"] is False for r in rows)


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_branch_a_precondition_and_pushed_words(retail):
    a = retail["doc"]["branch_a"]
    assert a["reached"] is True and a["path_count"] == 7
    assert a["precondition_sets"] == [["far call 0x03A2B returns 0x2C90"]]
    assert all(s.startswith("push AX: AH=0xAC (cmp-equal 0xAC91)") for s in a["arg_sets"][0])


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_branch_b_preconditions_are_the_arm_words(retail):
    by_site = {c["at"]: c for c in retail["doc"]["far_calls"]}
    # Each arm's compare is on (return - 0x7FFF) mod 2^16, so the arm's word is imm + 0x7FFF.
    assert by_site[0x3B0D]["cond_sets"][0][-2:] == ["far call 0x03A2B returns 0xC018", "[0x49FA] == 0x01"]
    assert "far call 0x03A2B returns 0xC01E" in by_site[0x3AEE]["cond_sets"][0]
    assert "far call 0x03A2B returns 0x8000" in by_site[0x3AAB]["cond_sets"][0]


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_store_sources(retail):
    w = {x["addr"]: x for x in retail["doc"]["writes"]}
    assert w[0x6AB1]["at"] == [0x3A51]
    assert w[0x6AB0]["at"] == [0x3B12]
    assert w[0x6AB1]["sources"][0].startswith("AL of AX = far-call return 0x03A4C")


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_dispatch_arm_and_cross_check(retail):
    d = retail["doc"]["dispatch"]
    assert d["case_compare_at"] == 0x3E1B and d["case_value"] == 0x2D
    assert d["near_call_at"] == 0x3E20 and d["near_call_target"] == 0x3A15
    assert d["near_call_is_entry"] is True
    assert d["cross_check_dispatch_cases"]["case"] == 0x2D
    assert d["cross_check_dispatch_cases"]["call_target"] == 0x3A15
    assert d["ecl_opcode_identity"] == "not-established"


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_callers_are_inventory_only(retail):
    c = retail["doc"]["callers"]
    assert [x["site"] for x in c["to_entry_0x3A15"]["near_e8"]] == [0x3E20]
    assert c["to_entry_0x3A15"]["far_9a_offset_match"] == []
    assert [x["site"] for x in c["to_dispatcher_0x3C73"]["near_e8"]] == [0x3EEB]
    assert c["to_dispatcher_0x3C73"]["far_9a_offset_match"] == []
    assert len(c["to_dispatch_caller_0x3EB7"]["near_e8"]) == 9
    assert c["reachability_from_root"] == "not-established"


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_mutations_discriminate(retail):
    s = retail["doc"]["self_check"]
    assert s["discriminates"] is True and s["on_disk_writes"] == 0
    assert [x for x in s["mutation_1"]["mutant"]["precondition_sets"]] == [["far call 0x03A2B returns 0x2D90"]]
    assert s["mutation_2"]["mutant_case_value"] == 0x2E


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_verdict_and_no_mapping(retail):
    doc = retail["doc"]
    assert doc["playable"] is False
    assert doc["mappings"] == []
    v = doc["verdict"]
    assert v["events_emitted"] == 0
    assert v["opcode_semantics_established"] is False
    assert v["callee_targets_established"] is False
    assert v["dispatch_key_is_ecl_opcode"] == "not-established"
    assert retail["code"] == 0


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_install_unchanged_and_output_deterministic(retail, tmp_path):
    assert retail["before"] == retail["after"]
    doc2, code2 = p.probe(Path(RETAIL), tmp_path / "again")
    assert code2 == retail["code"]
    first = json.loads((retail["out"] / "por_ecl_opcode2d_probe.json").read_text(encoding="utf-8"))
    second = json.loads((tmp_path / "again" / "por_ecl_opcode2d_probe.json").read_text(encoding="utf-8"))
    assert first == second
    assert first["schema"] == p.SCHEMA and first["playable"] is False
