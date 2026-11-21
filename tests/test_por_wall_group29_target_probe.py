"""Tests for tools/por_wall_group29_target_probe.py (PoR WALLDEF target 0x05FD, group 29).

The default suite runs on small synthetic START.EXE and GAME.OVR blobs built here. The layout
mirrors the retail structure at a smaller scale: a descriptor header (CD 3F 00 00, fileofs,
codesz, fixupsz, jmpcnt) whose stub run starts at header+0x17 (the retail alignment for group
29), 5-byte CD 3F <proc> 00 stubs, an overlay body with a Borland prologue at the target, and a
fixup table of 16-bit words after the code.

The retail anchor runs only when OPENUA_POR_INSTALL names a PoR install folder and is skipped
otherwise. It pins the facts the probe reports for the user-supplied files. It tests no PoR
semantics and makes no claim about a call path.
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
import por_wall_group29_target_probe as p29  # noqa: E402
import por_farcall_resolve as fc  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

IMG = 0x200                       # MZ image base assumed by the probe
G = {"descriptor": 99, "fileofs": 0x100, "codesz": 0x80, "fixupsz": 2}
TR = 0x40                         # synthetic group-relative target
DESC_H = 0x44                     # header offset; stub0 at 0x5B, stub1 (target) at 0x60
STUB_FILE = DESC_H + 0x17 + 5     # 0x60; (0x60 - 0x200) % 16 == 0, matching offset 0x40


def _prologue(buf: bytearray, at: int) -> None:
    buf[at:at + 5] = bytes([0x55, 0x89, 0xE5, 0xC9, 0xC3])  # push bp; mov bp,sp; leave; ret


def build_ovr(literal_off=TR, seg_listed=True, call_rel=None, post_ret=False, target_bytes=None,
              extra=None, fixup_words=None) -> bytes:
    """GAME.OVR: 0x100 bytes of padding, the group body at 0x100, its fixup table at 0x180."""
    ovr = bytearray(b"\x11" * 0x200)
    body = bytearray(b"\x90" * G["codesz"])
    body[0:3] = bytes([0x55, 0x89, 0xE5])                       # proc 0: push bp; mov bp,sp
    if post_ret:
        body[3] = 0xC3                                           # ret before the call (unreachable)
        call_at = 4
    else:
        call_at = 3
    rel = TR - (call_at + 3) if call_rel is None else call_rel
    body[call_at:call_at + 3] = bytes([0xE8]) + struct.pack("<h", rel)   # call near target
    if not post_ret:
        body[6:11] = bytes([0x9A]) + struct.pack("<HH", literal_off, 0x1234)  # far call
        body[11:13] = bytes([0x5D, 0xC3])                        # pop bp; ret
    else:
        body[call_at + 3:call_at + 3 + 1] = b"\xC3"
    tgt = bytearray(target_bytes) if target_bytes is not None else bytearray(
        [0x55, 0x89, 0xE5, 0xC9, 0xC3])
    body[TR:TR + len(tgt)] = tgt
    if extra:
        for at, data in extra:
            body[at:at + len(data)] = data
    ovr[G["fileofs"]:G["fileofs"] + G["codesz"]] = body
    if fixup_words is None:
        fixup_words = [0x09] if seg_listed else [0x0A]
    base = G["fileofs"] + G["codesz"]
    ovr[base:base + 2 * len(fixup_words)] = struct.pack("<%dH" % len(fixup_words), *fixup_words)
    return bytes(ovr)


def build_start(stub_procs=(0x00, TR), trailer=0, delta=0x17, extra_group=None,
                fileofs=None, codesz=None, fixupsz=None, jmpcnt=None) -> bytes:
    """START.EXE blob: a descriptor header at DESC_H, its stub run at DESC_H + delta."""
    st = bytearray(0x200)
    fo = G["fileofs"] if fileofs is None else fileofs
    cs = G["codesz"] if codesz is None else codesz
    fxs = G["fixupsz"] if fixupsz is None else fixupsz
    jc = len(stub_procs) if jmpcnt is None else jmpcnt
    st[DESC_H:DESC_H + 14] = (b"\xcd\x3f\x00\x00" + struct.pack("<IHHH", fo, cs, fxs, jc))
    st[DESC_H + 14:DESC_H + delta] = b"\x11" * (delta - 14)
    for k, proc in enumerate(stub_procs):
        at = DESC_H + delta + 5 * k
        st[at:at + 5] = b"\xcd\x3f" + struct.pack("<H", proc) + bytes([trailer])
    if extra_group is not None:
        at, blob = extra_group
        st[at:at + len(blob)] = blob
    return bytes(st)


def analyse(ovr, start):
    return p29.analyse(ovr, start, group=G, target_rel=TR, image_base=IMG)


def diag_codes(res):
    return [d["code"] for d in res["diagnostics"]]


# --------------------------------------------------------------------------
# Descriptor ownership and alignment
# --------------------------------------------------------------------------

def test_descriptor_found_once_with_matching_fileofs_and_codesz():
    start = build_start()
    hits = p29.find_descriptors(start, G["fileofs"], G["codesz"])
    assert [h["header_offset"] for h in hits] == [DESC_H]
    assert hits[0]["jmpcnt"] == 2


def test_descriptor_refused_on_codesz_mismatch():
    start = build_start()
    assert p29.find_descriptors(start, G["fileofs"], G["codesz"] + 1) == []


def test_alignment_chooses_0x17_for_group29_style_run():
    start = build_start(delta=0x17)
    al = p29.choose_alignment(start, DESC_H, 2)
    assert al["chosen_delta"] == 0x17
    assert al["fully_well_formed"] is True
    assert al["candidates"]["0x16"]["well_formed"] == 0


def test_alignment_chooses_0x16_for_control_style_run():
    start = build_start(delta=0x16)
    al = p29.choose_alignment(start, DESC_H, 2)
    assert al["chosen_delta"] == 0x16
    assert al["fully_well_formed"] is True


def test_nonzero_trailer_is_malformed_and_diagnosed():
    start = build_start(stub_procs=(0x00, TR), trailer=0x27)
    res = analyse(build_ovr(), start)
    assert res["descriptor"]["fully_well_formed"] is False
    assert "descriptor-stub-run-not-fully-well-formed" in diag_codes(res)


def test_descriptor_not_unique_is_refused_as_diagnostic():
    start = build_start()
    dup = bytearray(start)
    dup[0x120:0x120 + 14] = start[DESC_H:DESC_H + 14]
    res = analyse(build_ovr(), bytes(dup))
    assert "descriptor-not-unique" in diag_codes(res)
    assert "stub_run" not in res


# --------------------------------------------------------------------------
# Stub edge and prologue
# --------------------------------------------------------------------------

def test_stub_edge_to_target_with_prologue():
    res = analyse(build_ovr(), build_start())
    edges = res["target_stub_edges"]
    assert [e["index"] for e in edges] == [1]
    assert edges[0]["prologue"] is True
    assert edges[0]["target_check"]["prologue"] is True
    assert res["structural_target_ok"] is True


def test_mutation_prologue_removed_breaks_structural_status():
    ovr = build_ovr(target_bytes=b"\x90\x90\x90\x90\x90")
    res = analyse(ovr, build_start())
    assert res["target_stub_edges"][0]["prologue"] is False
    assert res["structural_target_ok"] is False
    assert res["status"] == "stub-entry-not-structurally-consistent"


def test_negative_proc_off_by_one_is_no_stub_edge():
    res = analyse(build_ovr(), build_start(stub_procs=(0x00, TR + 1)))
    assert res["target_stub_edges"] == []
    assert res["status"] == "no-stub-entry"


def test_same_number_stub_in_other_group_is_not_counted():
    other = (0x200, b"\xcd\x3f\x00\x00" + struct.pack("<IHHH", 0x5000, 0x40, 2, 1)
             + b"\x11" * 3 + b"\xcd\x3f" + struct.pack("<H", TR) + b"\x00")
    start = build_start(stub_procs=(0x00, 0x30), extra_group=other)
    res = analyse(build_ovr(), start)
    assert res["target_stub_edges"] == []
    assert res["status"] == "no-stub-entry"


# --------------------------------------------------------------------------
# Near edges
# --------------------------------------------------------------------------

def test_near_call_byte_and_decoded_hit():
    res = analyse(build_ovr(), build_start())
    assert len(res["near"]["byte_pattern_hits"]) >= 1
    assert res["near"]["decoded_hits"] and res["near"]["decoded_hits"][0]["flow"] == "call"


def test_mutation_near_rel_off_by_one_is_no_hit():
    res = analyse(build_ovr(call_rel=TR - (3 + 3) + 1), build_start())
    assert res["near"]["byte_pattern_hits"] == []
    assert res["near"]["decoded_hits"] == []


def test_near_call_unreachable_is_byte_hit_not_decoded():
    res = analyse(build_ovr(post_ret=True), build_start(stub_procs=(0x00, TR)))
    # The call at rel 0x04 follows a ret at 0x03 from proc 0; the walk does not reach it.
    assert len(res["near"]["byte_pattern_hits"]) >= 1
    assert res["near"]["decoded_hits"] == []


# --------------------------------------------------------------------------
# Far edges and the stub-call necessary filter
# --------------------------------------------------------------------------

def test_far_literal_offset_byte_and_decoded_hit():
    res = analyse(build_ovr(), build_start())
    assert len(res["far"]["offset_equal_byte_hits"]) == 1
    assert len(res["far"]["offset_equal_decoded_hits"]) == 1


def test_mutation_far_offset_off_by_one_is_no_offset_hit():
    res = analyse(build_ovr(literal_off=TR + 1), build_start())
    assert res["far"]["offset_equal_byte_hits"] == []
    # mod-16 test: 0x41 % 16 != 0, so it is no stub-call candidate either.
    assert res["far"]["stub_call_candidates"]["candidates"] == []


def test_stub_call_candidate_requires_fixup_listed_seg_word():
    unlisted = analyse(build_ovr(seg_listed=False), build_start())
    counts = unlisted["far"]["stub_call_candidates"]["stage_counts"]
    assert counts["fixup_listed"] == 0
    assert unlisted["far"]["stub_call_candidates"]["candidates"] == []
    # The offset-equal byte hit does not depend on the fixup table.
    assert len(unlisted["far"]["offset_equal_byte_hits"]) == 1


def test_stub_call_candidate_positive_case_is_decoded_and_delta_free():
    res = analyse(build_ovr(), build_start())
    cands = res["far"]["stub_call_candidates"]["candidates"]
    assert len(cands) == 1
    assert cands[0]["offset_word"] == "0x0040"
    assert cands[0]["seg_word"] == "0x1234"
    assert res["far"]["stub_call_candidates"]["delta_free"] is True
    # zero-skew information only: seg*16 + off = 0x12380, not the stub image offset.
    assert cands[0]["zero_skew_hits_stub"] is False


# --------------------------------------------------------------------------
# Fixups and indirect words
# --------------------------------------------------------------------------

def test_fixup_equal_to_target_is_flagged():
    res = analyse(build_ovr(fixup_words=[0x09, TR]), build_start(fixupsz=4))
    assert res["fixups"]["equal_to_target"] is True


def test_fixup_neighbour_reported_not_equal():
    res = analyse(build_ovr(fixup_words=[0x09, TR - 2]), build_start(fixupsz=4))
    assert res["fixups"]["equal_to_target"] is False
    assert res["fixups"]["neighbours"] == [{"entry_group_rel": "0x003E", "delta_to_target": -2}]


def test_group_body_word_inside_far_literal_is_operand_not_table():
    res = analyse(build_ovr(), build_start())
    body = [w for w in res["indirect_words"]["game_ovr"] if w["in_group"] == G["fileofs"]]
    assert len(body) == 1                       # the far literal's own offset word
    assert body[0]["decode"] == "inside-decoded-insn"
    assert res["indirect_words"]["group_body_table_candidates"] == 0


def test_group_body_word_outside_decoded_code_is_table_candidate():
    ovr = build_ovr(extra=[(0x50, b"\x40\x00")])
    res = analyse(ovr, build_start())
    assert res["indirect_words"]["group_body_table_candidates"] >= 1


def test_start_word_in_stub_run_is_classified():
    res = analyse(build_ovr(), build_start())
    regions = {w["region"] for w in res["indirect_words"]["start"]}
    assert "START stub run of group 29" in regions


# --------------------------------------------------------------------------
# Shared scanner row (por_farcall_resolve.scan_all): partial, cross-checked, never promoted
# --------------------------------------------------------------------------

def _partial_start():
    """Four stubs at +0x17; slot 3 has trailer 0x27, so 3 of 4 are well formed: a partial row."""
    st = bytearray(build_start(stub_procs=(0x00, TR, 0x30, 0x20)))
    st[DESC_H + 0x17 + 5 * 3 + 4] = 0x27
    return bytes(st)


def test_shared_partial_row_is_integrated_and_not_accepted():
    res = analyse(build_ovr(), _partial_start())
    sg = res["scanner_group_29"]
    assert sg["list"] == "partial_groups"
    assert sg["status"] == "partial"
    assert sg["scanner_accepted"] is False and sg["proven"] is False
    assert sg["header_offset"] == "0x%05X" % DESC_H
    assert sg["stub_delta"] == "0x17" and sg["stub_count"] == 4
    assert sg["valid"] == "3 of 4" and sg["malformed_slots"] == [3]
    assert sg["agrees_with_probe_parse"] is True
    assert "shared-scanner-row-disagrees-with-probe-parse" not in diag_codes(res)


def test_malformed_slot_is_not_counted_in_prologue_tally():
    res = analyse(build_ovr(), _partial_start())
    assert res["prologue_hits"].endswith("of 3")          # three well-formed stubs, not four
    slot3 = [p for p in res["prologues"] if p["proc"] == "0x0020"]
    assert len(slot3) == 1 and slot3[0]["stub_valid"] is False


def test_malformed_slot_proc_does_not_change_reachability():
    # A malformed slot is never an entry: moving its proc word must not change the walk.
    a = analyse(build_ovr(), _partial_start())
    st = bytearray(_partial_start())
    st[DESC_H + 0x17 + 5 * 3 + 2] = 0x28                  # slot 3 proc 0x20 -> 0x28 (still malformed)
    b = analyse(build_ovr(), bytes(st))
    assert a["near"]["decoded_reachable_sites"] == b["near"]["decoded_reachable_sites"]
    assert a["far"]["stub_call_candidates"]["stage_counts"] == b["far"]["stub_call_candidates"]["stage_counts"]


def test_no_shared_row_is_a_diagnostic_not_a_silent_pass():
    res = analyse(build_ovr(), build_start(trailer=0x27))
    assert res["scanner_group_29"]["list"] == "absent"
    assert res["scanner_group_29"]["scanner_accepted"] is False
    assert "shared-scanner-row-absent" in diag_codes(res)


def test_shared_row_check_agreeing_row_has_no_diagnostic():
    start = build_start()
    stubs = p29.choose_alignment(start, DESC_H, 2)["stubs"]
    scan = fc.scan_all(start, build_ovr())
    row = [g for g in scan["groups"] if g["fileofs"] == G["fileofs"]]
    assert len(row) == 1                                   # both slots well formed: accepted
    summary, diags = p29.shared_row_check(scan, G["fileofs"], G["codesz"], DESC_H, 0x17, 2, stubs)
    assert diags == [] and summary["agrees_with_probe_parse"] is True
    assert summary["list"] == "groups" and summary["scanner_accepted"] is True


def test_shared_row_check_flags_field_disagreement_and_chooses_no_side():
    start = build_start()
    stubs = p29.choose_alignment(start, DESC_H, 2)["stubs"]
    good = fc.scan_all(start, build_ovr())["groups"][0]
    bad_row = dict(good, procs=[0x00, 0x41])               # shared says the second proc is 0x41
    summary, diags = p29.shared_row_check({"groups": [bad_row], "partial_groups": []},
                                          G["fileofs"], G["codesz"], DESC_H, 0x17, 2, stubs)
    assert [d["code"] for d in diags] == [p29.DIAG_SHARED_MISMATCH]
    assert [f["field"] for f in diags[0]["fields"]] == ["procs"]
    assert summary["agrees_with_probe_parse"] is False


def test_shared_row_check_flags_validity_disagreement():
    start = build_start()
    stubs = p29.choose_alignment(start, DESC_H, 2)["stubs"]
    good = fc.scan_all(start, build_ovr())["groups"][0]
    bad_row = dict(good, stub_valid=[True, False], valid_stub_count=1)
    _, diags = p29.shared_row_check({"groups": [bad_row], "partial_groups": []},
                                    G["fileofs"], G["codesz"], DESC_H, 0x17, 2, stubs)
    fields = {f["field"] for f in diags[0]["fields"]}
    assert {"stub_valid", "valid_stub_count"} <= fields


def test_shared_row_check_ambiguous_rows_are_a_diagnostic():
    start = build_start()
    stubs = p29.choose_alignment(start, DESC_H, 2)["stubs"]
    row = fc.scan_all(start, build_ovr())["groups"][0]
    summary, diags = p29.shared_row_check({"groups": [row], "partial_groups": [dict(row)]},
                                          G["fileofs"], G["codesz"], DESC_H, 0x17, 2, stubs)
    assert [d["code"] for d in diags] == [p29.DIAG_SHARED_AMBIGUOUS]
    assert summary["list"] == "ambiguous"


def test_partial_row_is_never_reported_as_accepted():
    start = build_start()
    stubs = p29.choose_alignment(start, DESC_H, 2)["stubs"]
    row = fc.scan_all(start, build_ovr())["groups"][0]
    summary, _ = p29.shared_row_check({"groups": [], "partial_groups": [row]},
                                      G["fileofs"], G["codesz"], DESC_H, 0x17, 2, stubs)
    assert summary["list"] == "partial_groups" and summary["scanner_accepted"] is False


# --------------------------------------------------------------------------
# Probe output, refusals, immutability (synthetic install, allow_unpinned)
# --------------------------------------------------------------------------

def _install(tmp_path, ovr, start):
    inst = tmp_path / "inst"
    inst.mkdir()
    (inst / "GAME.OVR").write_bytes(ovr)
    (inst / "START.EXE").write_bytes(start)
    return inst


def test_probe_output_flags_and_no_absolute_paths(tmp_path):
    inst = _install(tmp_path, build_ovr(), build_start())
    out = tmp_path / "out"
    doc, code = p29.probe(inst, out, allow_unpinned=True, group=G, target_rel=TR, image_base=IMG)
    assert code == 1                             # pin mismatch is a diagnostic here
    assert doc["mappings"] == []
    assert doc["playable"] is False
    assert doc["events_emitted"] == 0
    assert doc["call_path_established"] is False
    assert doc["retail_evidence"] is False
    text = (out / "por_wall_group29_target_probe.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert (out / "por_wall_group29_target_probe_report.md").is_file()
    assert doc["source"]["unchanged_during_run"] is True


def test_probe_is_deterministic(tmp_path):
    inst = _install(tmp_path, build_ovr(), build_start())
    a, b = tmp_path / "a", tmp_path / "b"
    p29.probe(inst, a, allow_unpinned=True, group=G, target_rel=TR, image_base=IMG)
    p29.probe(inst, b, allow_unpinned=True, group=G, target_rel=TR, image_base=IMG)
    for name in ("por_wall_group29_target_probe.json", "por_wall_group29_target_probe_report.md"):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_unpinned_refused_without_flag(tmp_path):
    inst = _install(tmp_path, build_ovr(), build_start())
    rc = p29.main(["--install", str(inst), "-o", str(tmp_path / "out")])
    assert rc == 2


def test_output_inside_install_refused(tmp_path):
    inst = _install(tmp_path, build_ovr(), build_start())
    rc = p29.main(["--install", str(inst), "-o", str(inst / "sub"), "--allow-unpinned"])
    assert rc == 2


def test_missing_file_refused(tmp_path):
    inst = tmp_path / "inst"
    inst.mkdir()
    (inst / "GAME.OVR").write_bytes(build_ovr())
    rc = p29.main(["--install", str(inst), "-o", str(tmp_path / "out"), "--allow-unpinned"])
    assert rc == 2


def test_source_bytes_unchanged_by_probe(tmp_path):
    ovr, start = build_ovr(), build_start()
    inst = _install(tmp_path, ovr, start)
    p29.probe(inst, tmp_path / "out", allow_unpinned=True, group=G, target_rel=TR, image_base=IMG)
    assert (inst / "GAME.OVR").read_bytes() == ovr
    assert (inst / "START.EXE").read_bytes() == start


def test_runtime_quote_is_labelled_not_retail():
    assert p29.RUNTIME_QUOTED["evidence_class"] == "runtime-quoted-not-retail"
    assert p29.RUNTIME_QUOTED["owner_stop_observed"] is False
    assert p29.RUNTIME_QUOTED["target_stop_observed"] is False


def test_output_separates_observed_load_from_predicted_placement(tmp_path):
    inst = _install(tmp_path, build_ovr(), _partial_start())
    doc, _ = p29.probe(inst, tmp_path / "out", allow_unpinned=True, group=G, target_rel=TR, image_base=IMG)
    assert doc["schema_version"] == 2
    assert "scanner_has_group_29" not in doc          # replaced by the shared-row summary
    assert doc["placement"]["observed_load"]["observed"] is True
    assert doc["placement"]["predicted_target_placement"]["observed"] is False
    assert doc["scanner_group_29"]["scanner_accepted"] is False
    report = (tmp_path / "out" / "por_wall_group29_target_probe_report.md").read_text(encoding="utf-8")
    assert "Shared scanner row for group 29: partial_groups, partial" in report
    assert "accepted: False; proven: False" in report


# --------------------------------------------------------------------------
# Retail anchor (runs only when OPENUA_POR_INSTALL is set)
# --------------------------------------------------------------------------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_pins_and_group29_facts(tmp_path):
    inst = Path(RETAIL)
    ovr_p = fc.find_file(inst, "GAME.OVR")
    exe_p = fc.find_file(inst, "START.EXE")
    ovr, start = ovr_p.read_bytes(), exe_p.read_bytes()
    for name, data in (("GAME.OVR", ovr), ("START.EXE", start)):
        size, sha = fc.PINNED[name]
        assert len(data) == size
        assert hashlib.sha256(data).hexdigest() == sha

    hits = p29.find_descriptors(start, 0x2E8F7, 0x120B)
    assert [h["header_offset"] for h in hits] == [0x3DD7]
    assert hits[0]["jmpcnt"] == 8 and hits[0]["fixupsz"] == 0x50

    al = p29.choose_alignment(start, 0x3DD7, 8)
    assert al["chosen_delta"] == 0x17
    assert al["candidates"]["0x16"]["well_formed"] == 0
    assert al["candidates"]["0x17"]["well_formed"] == 7

    ctl = p29.choose_alignment(start, 0x45B, 25)
    assert ctl["chosen_delta"] == 0x16 and ctl["fully_well_formed"] is True

    stub5 = al["stubs"][5]
    assert stub5["file_off"] == 0x3E07 and stub5["proc"] == 0x05FD and stub5["well_formed"]
    assert stub5["bytes"] == "cd 3f fd 05 00"
    assert al["stubs"][7]["trailer"] == 0x27 and al["stubs"][7]["well_formed"] is False
    assert ovr[0x2EEF4:0x2EEF7] == b"\x55\x89\xe5"

    # The shared scanner lists this descriptor only as a PARTIAL row at +0x17, never accepted.
    scan = fc.scan_all(start, ovr)
    assert [g for g in scan["groups"] if g["fileofs"] == 0x2E8F7] == []
    rows = [g for g in scan["partial_groups"] if g["fileofs"] == 0x2E8F7]
    assert len(rows) == 1
    assert rows[0]["header_offset"] == 0x3DD7 and rows[0]["stub_delta"] == 0x17
    assert rows[0]["stub_count"] == 8 and rows[0]["valid_stub_count"] == 7
    assert rows[0]["stub_valid"][7] is False

    # The far call before the owner: 9A 52 1B 64 04 at 0x5F6, its seg word 0x0464 at 0x5F9.
    assert ovr[0x2E8F7 + 0x5F6:0x2E8F7 + 0x5FB] == bytes([0x9A, 0x52, 0x1B, 0x64, 0x04])


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_probe_negative_edges_and_immutability(tmp_path):
    inst = Path(RETAIL)
    before = {n: hashlib.sha256(fc.find_file(inst, n).read_bytes()).hexdigest()
              for n in ("GAME.OVR", "START.EXE")}
    doc, code = p29.probe(inst, tmp_path / "retail", group=p29.GROUP, target_rel=p29.TARGET_REL)
    after = {n: hashlib.sha256(fc.find_file(inst, n).read_bytes()).hexdigest()
             for n in ("GAME.OVR", "START.EXE")}
    assert before == after
    assert doc["source"]["unchanged_during_run"] is True
    assert doc["retail_evidence"] is True
    assert doc["mappings"] == [] and doc["playable"] is False and doc["events_emitted"] == 0
    assert doc["call_path_established"] is False
    assert doc["structural_target_ok"] is True
    assert doc["near"]["byte_pattern_hits"] == [] and doc["near"]["decoded_hits"] == []
    assert doc["far"]["offset_equal_byte_hits"] == []
    assert doc["fixups"]["equal_to_target"] is False
    assert doc["fixups"]["neighbours"] == [{"entry_group_rel": "0x05F9", "delta_to_target": -4}]
    assert doc["indirect_words"]["group_body_hits"] == 0
    assert doc["status"].startswith("stub-entry-candidate")
    assert doc["runtime_quoted"]["owner_file_matches_capture_doc"] is True
    assert doc["runtime_quoted"]["predicted_is_observed"] is False
    assert [d["code"] for d in doc["diagnostics"]] == ["descriptor-stub-run-not-fully-well-formed"]

    # Shared row agrees with the probe's own parse; group 29 is partial, not accepted or proven.
    sg = doc["scanner_group_29"]
    assert sg["list"] == "partial_groups" and sg["status"] == "partial"
    assert sg["scanner_accepted"] is False and sg["proven"] is False
    assert sg["valid"] == "7 of 8" and sg["malformed_slots"] == [7]
    assert sg["agrees_with_probe_parse"] is True
    assert doc["prologue_hits"] == "7 of 7"              # well-formed stubs only
    assert doc["near"]["decoded_reachable_sites"] == 1369  # entries = the 7 well-formed stubs
    assert doc["placement"]["observed_load"]["observed"] is True
    assert doc["placement"]["predicted_target_placement"]["observed"] is False
