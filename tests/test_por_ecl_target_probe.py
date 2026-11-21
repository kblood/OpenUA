"""Tests for tools/por_ecl_target_probe.py (PoR ECL far target, GAME.OVR:0x0E63B).

The default suite runs on synthetic START.EXE and GAME.OVR blobs built here. The
synthetic START is an MZ with cparhdr = 32 (image base 0x200) and a file entry CS of
0x0F72, so the load segment derived from the header is 0x1796 - 0x0F72 = 0x0824. The
direct zero-skew file offset for 0x0AF8:0x023F is 0x200 + 0xAF80 + 0x23F = 0xB3BF. The
conditional routine-B candidate is file 0xAC76 + 0x023F = 0xAEB5.

The retail test runs only when OPENUA_POR_INSTALL names a PoR install folder and is
skipped otherwise. It pins the facts the probe reports for the user-supplied files;
it does not test any PoR semantics.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl_target_probe as p  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

HDR = 0x200
SEG, OFF = 0x0AF8, 0x023F
TARGET = HDR + SEG * 16 + OFF          # 0xB3BF, the zero-skew file offset
COND = 0xAC76 + OFF                    # 0xAEB5, the conditional routine-B file offset
CALL = p.CALL_SITE                     # 0x0E63B
CID = p.CONDITIONAL_ID

COND_BYTES = bytes.fromhex("55 8b ec 33 c0 ca 02 00")   # push bp; mov bp,sp; xor ax,ax; retf 2


def build_start(target_bytes: bytes = b"", size: int = 0xC000, at: int = TARGET,
                entry_cs: int = 0x0F72, extra=()) -> bytes:
    start = bytearray(size)
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x06, 0)            # nreloc = 0
    struct.pack_into("<H", start, 0x08, HDR // 16)     # cparhdr = 32
    struct.pack_into("<H", start, 0x16, entry_cs)     # e_cs
    if target_bytes:
        start[at:at + len(target_bytes)] = target_bytes
    for off, blob in extra:
        start[off:off + len(blob)] = blob
    return bytes(start)


def build_ovr(at: int = CALL, size: int = 0xE800, after: bytes = b"") -> bytes:
    ovr = bytearray(size)
    ovr[at - 4:at] = b"\xb8\x00\x1e\x50"                # mov ax,0x1e00 ; push ax
    ovr[at:at + 5] = p.CALL_BYTES
    if after:
        ovr[at + 5:at + 5 + len(after)] = after
    return bytes(ovr)


def chain_bytes() -> bytes:
    """Index 0 is a retf 4; the walk from index 3 holds a straddled instruction at 10.

    3: mov bx,sp  5: push ds  6: les di,[bx+4]  10: lds dx,[di+12] (ES)  14: xor cx,cx
    ... 31: pop ds  32: retf 4
    """
    return bytes.fromhex(
        "ca0400"                     # 0  retf 4
        "8bdc"                       # 3  mov bx,sp
        "1e"                         # 5  push ds
        "36c47f04"                   # 6  les di,[bx+4]
        "26c5550c"                   # 10 lds dx,[di+12]
        "33c9"                       # 14 xor cx,cx
        "26874d08"                   # 16 xchg
        "268b1d"                     # 20 mov bx,[di]
        "b440"                       # 23 mov ah,40h
        "cd21"                       # 25 int 21h
        "7202"                       # 27 jb
        "33c0"                       # 29 xor ax,ax
        "1f"                         # 31 pop ds
        "ca0400"                     # 32 retf 4
    )


def _row(doc, rid):
    return next(r for r in doc["candidates"] if r["id"] == rid)


# ---- literal, pushed word, candidates ---------------------------------------

def test_literal_pushed_word_and_no_overlay_are_reported():
    doc = p.analyze(build_start(), build_ovr())
    cs = doc["call_site"]
    assert (cs["seg"], cs["off"]) == (SEG, OFF)
    assert cs["bytes_hex"] == "9a 3f 02 f8 0a"
    assert cs["push"]["pushed_word"] == 0x1E00
    assert cs["push"]["immediate_sp_adjust_follows"] is False
    assert "caller_restores_sp_after_call" not in cs["push"]
    assert cs["overlay"] is None and cs["seg_word_in_fixup_table"] is None


def test_immediate_sp_adjust_only_reports_the_next_bytes():
    doc = p.analyze(build_start(), build_ovr(after=b"\x83\xc4\x02"))
    assert doc["call_site"]["push"]["immediate_sp_adjust_follows"] is True
    doc = p.analyze(build_start(), build_ovr(after=b"\x81\xc4\x02\x00"))
    assert doc["call_site"]["push"]["immediate_sp_adjust_follows"] is True
    doc = p.analyze(build_start(), build_ovr(after=b"\x90\x90"))
    assert doc["call_site"]["push"]["immediate_sp_adjust_follows"] is False


def test_candidate_formulas_and_status():
    cands = {c["id"]: c for c in p.candidates(HDR, SEG, OFF)}
    assert cands["zero-skew-mz-load"]["file_offset"] == 0xB3BF
    assert cands["excluded-cok-minus-1"]["file_offset"] == 0xB3BE
    assert cands["excluded-no-mz-base"]["file_offset"] == 0xB1BF
    assert cands["excluded-segment-dropped"]["file_offset"] == 0x043F
    assert [c["id"] for c in p.candidates(HDR, SEG, OFF) if c["status"] == "defensible-assumption"] == [
        "zero-skew-mz-load"]
    assert "Greybox" in cands["excluded-cok-minus-1"]["reason"]


def test_conditional_routine_b_candidate_formula_and_status():
    c = next(x for x in p.candidates(HDR, SEG, OFF) if x["id"] == CID)
    assert c["file_offset"] == COND == 0xAEB5
    assert c["status"] == "conditional"
    assert c["live_cs"] == 0x131C and c["cs_match"] is True
    assert c["load_segment"] == 0x0824 and c["load_segment_matches_capture"] is True
    assert "not promoted" in c["reason"] and "CONDITIONAL" in c["reason"]


def test_conditional_requires_the_cs_and_load_segment_to_match():
    # seg 0x0AF8 with load 0x0825 lands on CS 0x131D, not routine B's 0x131C
    c = next(x for x in p.candidates(HDR, SEG, OFF, load_seg=0x0825) if x["id"] == CID)
    assert c["status"] == "excluded" and c["cs_match"] is False
    assert "not used" in c["reason"]
    # seg 0x0AF9 with load 0x0824 also lands off routine B
    c = next(x for x in p.candidates(HDR, 0x0AF9, OFF) if x["id"] == CID)
    assert c["status"] == "excluded" and c["live_cs"] == 0x131D


def test_conditional_window_extent_is_reported():
    inside = next(x for x in p.candidates(HDR, SEG, 0x00D7) if x["id"] == CID)
    outside = next(x for x in p.candidates(HDR, SEG, OFF) if x["id"] == CID)
    assert inside["outside_verified_window"] is False
    assert outside["outside_verified_window"] is True


def test_non_call_bytes_are_refused():
    ovr = bytearray(build_ovr())
    ovr[CALL] = 0x90
    with pytest.raises(PorSourceError):
        p.analyze(build_start(), bytes(ovr))


# ---- identification classes -------------------------------------------------

def test_prologue_at_zero_skew_is_a_clean_identification():
    doc = p.analyze(build_start(b"\x55\x89\xe5\xc3"), build_ovr())
    row = _row(doc, "zero-skew-mz-load")
    assert row["prologue"] is True and row["identification"] == "prologue-entry"
    assert doc["verdict"]["clean_code_identification"] is True
    assert doc["verdict"]["clean_defensible_candidates"] == ["zero-skew-mz-load"]


def _stub_group(valid):
    """A group shaped like frs.scan_all output: one well-formed-or-not verdict per slot."""
    return [{"fileofs": 0x100, "procs": [0x40], "stub_count": 1, "stub_valid": valid,
             "stub_start": TARGET, "stub_end": TARGET + 5, "status": "well-formed",
             "prologue_hits": 1, "prologue_total": sum(valid)}]


def test_stub_at_zero_skew_is_a_clean_identification_via_evaluate():
    start = build_start()
    row = p.evaluate(start, _stub_group([True]), p.candidates(HDR, SEG, OFF)[0])
    assert row["stub"] == {"group_fileofs": 0x100, "index": 0, "proc_off": 0x40}
    assert row["identification"] == "vroom-stub" and row["clean"] is True


def test_malformed_stub_slot_is_not_identified_as_a_stub():
    """A slot scan_all marks not well-formed (stub_valid False) is never a stub.

    group_for_stub reads the per-slot verdict; a missing or True-defaulted key
    would turn a malformed slot into a false vroom-stub identification.
    """
    start = build_start()
    row = p.evaluate(start, _stub_group([False]), p.candidates(HDR, SEG, OFF)[0])
    assert row["stub"] is None
    assert row["identification"] != "vroom-stub"


def test_no_identification_anywhere_gives_the_gap_verdict():
    doc = p.analyze(build_start(b"\x90\x90\x90"), build_ovr())
    v = doc["verdict"]
    assert v["clean_code_identification"] is False
    assert v["promising_conditional_candidates"] == []
    assert any("no defensible mapping cleanly identifies code" in d for d in doc["diagnostics"])
    assert "promising" not in v["statement"]


# ---- conditional candidate: promising, not resolved -------------------------

def test_conditional_prologue_is_promising_but_not_resolved():
    doc = p.analyze(build_start(COND_BYTES, at=COND), build_ovr())
    row = _row(doc, CID)
    assert row["status"] == "conditional" and row["prologue"] is True
    assert row["identification"] == "prologue-entry" and row["clean"] is True
    v = doc["verdict"]
    assert v["promising_conditional_candidates"] == [CID]
    assert v["clean_code_identification"] is False            # defensible set unchanged
    assert v["clean_defensible_candidates"] == []
    assert v["runtime_target_resolved"] is False
    assert v["promoted_targets"] == []
    assert "promising" in v["statement"] and "not a resolved runtime target" in v["statement"]
    assert any(CID in d and "not promoted" in d for d in doc["diagnostics"])


def test_conditional_walk_is_linear_and_ends_in_retf_2():
    doc = p.analyze(build_start(COND_BYTES, at=COND), build_ovr())
    w = doc["conditional_walk"]
    assert w["reaches_return"] is True and w["return_flow"] == "retf"
    assert w["return_imm"] == 2 and w["return_file_offset"] == COND + 5
    assert w["push_ds"] == 0 and w["pop_ds"] == 0
    assert w["count"] == 4


def test_defensible_and_promising_are_kept_apart():
    doc = p.analyze(build_start(b"\x55\x89\xe5\xc3", extra=[(COND, COND_BYTES)]), build_ovr())
    v = doc["verdict"]
    assert v["clean_defensible_candidates"] == ["zero-skew-mz-load"]
    assert v["promising_conditional_candidates"] == [CID]
    assert v["clean_code_identification"] is True
    assert v["runtime_target_resolved"] is False


def test_conditional_falsifier_non_prologue_is_not_promising():
    doc = p.analyze(build_start(b"\x90\x90\x90", extra=[(COND, b"\x90\x90\x90")]), build_ovr())
    assert doc["verdict"]["promising_conditional_candidates"] == []
    assert _row(doc, CID)["clean"] is False


def test_load_segment_mismatch_excludes_the_conditional_candidate():
    doc = p.analyze(build_start(COND_BYTES, at=COND, entry_cs=0x0000), build_ovr())
    assert doc["image"]["load_segment_from_header"] == 0x1796
    row = _row(doc, CID)
    assert row["status"] == "excluded"
    assert doc["verdict"]["promising_conditional_candidates"] == []
    assert doc["verdict"]["conditional_candidates"] == []


def test_zero_skew_and_conditional_differ_and_zero_skew_still_straddles():
    # Place the chain as in retail: its retf sits at TARGET-13, so the boundary is TARGET-10
    # and the 0x0c displacement byte of the straddled instruction is exactly TARGET.
    doc = p.analyze(build_start(chain_bytes(), at=TARGET - 13), build_ovr())
    z, c = _row(doc, "zero-skew-mz-load"), _row(doc, CID)
    assert z["file_offset"] - c["file_offset"] == 0x50A
    assert z["chain"]["straddling"]["file_offset"] == 0xB3BC
    assert z["identification"] is None and c["identification"] is None


# ---- bounded control flow and falsifiers -----------------------------------

def test_chain_instruction_start_after_return():
    data = chain_bytes()
    facts = p.chain_facts(data, 14)           # 33 c9 is an instruction start
    assert facts["preceding_return"]["ret_at"] == 0
    assert facts["preceding_return"]["boundary"] == 3
    assert facts["instruction_start"] is True and facts["chain_reaches_return"] is True


def test_chain_straddled_byte_is_reported_as_inside_an_instruction():
    facts = p.chain_facts(chain_bytes(), 13)  # the 0c displacement byte of lds dx,[di+12]
    assert facts["instruction_start"] is False
    assert facts["straddling"]["file_offset"] == 10
    assert facts["straddling"]["bytes_hex"] == "26 c5 55 0c"


def test_falsifier_removing_the_return_removes_the_boundary():
    data = bytearray(chain_bytes())
    data[0] = 0x90                             # ca -> nop: no preceding return remains
    facts = p.chain_facts(bytes(data), 14)
    assert facts["preceding_return"] is None and facts["instruction_start"] is False


def test_walk_reports_unbalanced_pop_ds_and_return_imm():
    w = p.walk_summary(b"\x1f\xca\x04\x00", 0)
    assert w["pop_ds"] == 1 and w["push_ds"] == 0
    assert w["reaches_return"] is True and w["return_imm"] == 4 and w["return_file_offset"] == 1


def test_walk_of_balanced_routine_has_matching_ds():
    w = p.walk_summary(chain_bytes(), 3)
    assert w["push_ds"] == 1 and w["pop_ds"] == 1
    assert w["return_imm"] == 4 and w["return_file_offset"] == 32
    assert w["int_vectors"] == [0x21]


def test_analysis_is_deterministic():
    a = json.dumps(p.analyze(build_start(chain_bytes()), build_ovr()), sort_keys=True)
    b = json.dumps(p.analyze(build_start(chain_bytes()), build_ovr()), sort_keys=True)
    assert a == b


# ---- runtime cross-check: flagged under an extra assumption -----------------

def test_runtime_residues_under_the_extra_assumption():
    ra = p.runtime_alignment(HDR)
    assert ra["routine_a"]["implied_cs_file_base"] == 0xA716
    assert ra["routine_a"]["residue_mod_16"] == 6
    assert ra["routine_b"]["byte_window_file_base"] == 0xAC76
    assert ra["routine_b"]["residue_mod_16"] == 6
    assert "contiguous" in ra["extra_assumption"]


def test_runtime_conflict_is_reported_as_conditional_not_as_refutation():
    ra = p.runtime_alignment(HDR)
    assert ra["direct_map_base_routine_b"] == 0xB180
    assert ra["difference_direct_minus_window_base"] == 0x50A
    assert "not a refutation" in ra["note"]
    assert "cannot hold" not in ra["note"]


def test_image_header_fields_are_recorded():
    doc = p.analyze(build_start(), build_ovr())
    assert doc["image"]["entry_cs"] == 0x0F72 and doc["image"]["nreloc"] == 0
    assert doc["image"]["load_segment_from_header"] == 0x0824


# ---- pins, refusal, output location, CLI -----------------------------------

def _install(tmp_path, start: bytes, ovr: bytes) -> Path:
    inst = tmp_path / "install"
    inst.mkdir()
    (inst / "START.EXE").write_bytes(start)
    (inst / "GAME.OVR").write_bytes(ovr)
    return inst


def test_unpinned_install_is_refused_then_probed_as_not_evidence(tmp_path):
    inst = _install(tmp_path, build_start(), build_ovr())
    with pytest.raises(PorSourceError):
        p.probe(inst, tmp_path / "out")
    doc, code = p.probe(inst, tmp_path / "out", allow_unpinned=True)
    assert doc["source"]["all_pins_match"] is False
    assert doc["playable"] is False and doc["status"] == "static-probe-only"
    assert doc["verdict"]["runtime_target_resolved"] is False
    assert code == 1


def test_output_inside_install_is_refused(tmp_path):
    inst = _install(tmp_path, build_start(), build_ovr())
    assert p.main(["--install", str(inst), "-o", str(inst / "out")]) == 2


def test_report_states_resolution_status_and_conditional_candidate(tmp_path):
    inst = _install(tmp_path, build_start(COND_BYTES, at=COND), build_ovr())
    doc, _ = p.probe(inst, tmp_path / "out", allow_unpinned=True)
    text = (tmp_path / "out" / "por_ecl_target_probe_report.md").read_text("utf-8")
    assert "runtime target resolved: false" in text
    assert "promising conditional candidates: %s" % CID in text
    assert "promoted targets: none" in text
    assert "## Conditional candidate (routine B segment)" in text


def test_probe_writes_identical_bytes_twice(tmp_path):
    inst = _install(tmp_path, build_start(chain_bytes()), build_ovr())
    p.probe(inst, tmp_path / "a", allow_unpinned=True)
    p.probe(inst, tmp_path / "b", allow_unpinned=True)
    for name in ("por_ecl_target_probe.json", "por_ecl_target_probe_report.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    assert str(tmp_path) not in (tmp_path / "a" / "por_ecl_target_probe.json").read_text("utf-8")


# ---- retail (opt-in) --------------------------------------------------------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_ecl_far_target_facts(tmp_path):
    doc, code = p.probe(Path(RETAIL), tmp_path / "retail")
    assert doc["source"]["all_pins_match"] is True
    assert doc["playable"] is False

    img = doc["image"]
    assert img["nreloc"] == 0 and img["entry_cs"] == 0x0F72
    assert img["load_segment_from_header"] == 0x0824

    cs = doc["call_site"]
    assert (cs["seg"], cs["off"]) == (0x0AF8, 0x023F)
    assert cs["overlay"]["fileofs"] == 0xE5D3
    assert cs["seg_word_in_fixup_table"] is True and cs["off_word_in_fixup_table"] is False
    assert cs["push"]["pushed_word"] == 0x1E00
    assert cs["push"]["immediate_sp_adjust_follows"] is False
    assert "caller_restores_sp_after_call" not in cs["push"]

    rows = {r["id"]: r for r in doc["candidates"]}
    z = rows["zero-skew-mz-load"]
    assert z["file_offset"] == 0xB3BF
    assert z["bytes_hex"].startswith("0c 33 c9 26 87 4d 08")
    assert z["stub"] is None and z["prologue"] is False
    assert z["chain"]["instruction_start"] is False
    assert z["chain"]["straddling"]["file_offset"] == 0xB3BC
    assert rows["excluded-cok-minus-1"]["stub"] is None
    assert rows["excluded-cok-minus-1"]["prologue"] is False

    c = rows[CID]
    assert c["status"] == "conditional"
    assert c["file_offset"] == 0xAEB5 and c["live_cs"] == 0x131C and c["cs_match"] is True
    assert c["outside_verified_window"] is True
    assert c["bytes_hex"].startswith("55 8b ec")
    assert c["prologue"] is True and c["identification"] == "prologue-entry"
    cwk = doc["conditional_walk"]
    assert cwk["reaches_return"] is True and cwk["return_flow"] == "retf"
    assert cwk["return_imm"] == 2

    zw = doc["zero_skew_walk"]
    assert zw["count"] == 10 and zw["reaches_return"] is True
    assert zw["return_imm"] == 4 and zw["pop_ds"] == 1 and zw["push_ds"] == 0
    assert zw["int_vectors"] == [0x21]

    cw = doc["chain_walk"]
    assert cw["start"] == 0xB3B5 and cw["count"] == 13
    assert cw["push_ds"] == 1 and cw["pop_ds"] == 1
    assert cw["return_imm"] == 4 and cw["return_file_offset"] == 0xB3D2

    ra = doc["runtime_alignment"]
    assert ra["routine_a"]["residue_mod_16"] == 6 and ra["routine_b"]["residue_mod_16"] == 6
    assert ra["direct_map_base_routine_b"] == 0xB180

    v = doc["verdict"]
    assert v["defensible_candidates"] == ["zero-skew-mz-load"]
    assert v["clean_defensible_candidates"] == []
    assert v["clean_code_identification"] is False
    assert v["promising_conditional_candidates"] == [CID]
    assert v["runtime_target_resolved"] is False
    assert v["promoted_targets"] == []
    assert code == 1
