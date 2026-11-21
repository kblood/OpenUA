"""Tests for tools/por_wheel_dataflow_probe.py (PoR wheel routine, static dataflow).

Default suite: synthetic bytes only. The routine below is hand-assembled to the shape of the
retail prompt routine (stride-0x15 record index, record-relative reads, two pointer pushes, a far
call to 0AF8:0C10, a RETF). The target at START offset 0x100 is a string-compare shape, not the
retail 0xB886 bytes. No PoR meaning is tested here.

The retail test runs only when OPENUA_POR_INSTALL names a PoR install folder (or its POOLRAD
subfolder). It is skipped otherwise. It checks the structural facts the probe reports for the
user-supplied pinned files, and nothing about what the wheel means.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_wheel_dataflow_probe as p  # noqa: E402
import por_overlay_group_map as gm  # noqa: E402
from por_convert import PorSourceError  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402


R = 0x40                 # synthetic routine start in the synthetic GAME.OVR
TARGET = 0x100           # synthetic START.EXE target start


def _routine(stride=0x15, store_op=0x88, load_op=0x8A, far_off=0x0C10, prologue=True):
    body = bytearray()
    if prologue:
        body += bytes([0x55, 0x89, 0xE5])                             # push bp; mov bp,sp
    body += bytes([0xBA, stride & 0xFF, stride >> 8, 0xF7, 0xE2, 0x8B, 0xF8])  # mov dx,S; mul dx; mov di,ax
    body += bytes([load_op, 0x85, 0x09, 0x00])                        # mov al,[di+9]       (8A = load)
    body += bytes([store_op, 0x85, 0x0C, 0x00])                       # mov [di+12],al      (88 = store)
    body += bytes([0x80, 0xBD, 0x0C, 0x00, 0xFF])                     # cmp byte [di+12],0xff
    body += bytes([0x1E, 0x57])                                       # push ds; push di  (rec+0)
    body += bytes([0x81, 0xC7, 0x02, 0x00])                           # add di,2
    body += bytes([0x1E, 0x57])                                       # push ds; push di  (rec+2)
    far_at = len(body)
    body += bytes([0x9A, far_off & 0xFF, far_off >> 8, 0xF8, 0x0A])   # call far 0AF8:far_off
    body += bytes([0x89, 0xEC, 0x5D, 0xCB])                           # mov sp,bp; pop bp; retf
    return bytes(body), far_at


def _ovr(body: bytes) -> bytes:
    pad = bytes([0x90]) * R
    return pad + body + bytes([0x90]) * 0x40


def _exe(target_shape=True) -> bytes:
    buf = bytearray(b"\x90" * 0x400)
    buf[0:2] = b"MZ"
    if target_shape:
        buf[TARGET:TARGET + 6] = bytes([0xFC, 0xF3, 0xA6, 0xCA, 0x08, 0x00])   # cld; rep cmpsb; retf 8
    else:
        buf[TARGET:TARGET + 6] = bytes([0xFC, 0x90, 0x90, 0xCA, 0x08, 0x00])   # no REP CMPSB
    return bytes(buf)


def _analyze(body_kwargs=None, exe_kwargs=None, routine_start=R, routine_len=None):
    body, far_at = _routine(**(body_kwargs or {}))
    ovr = _ovr(body)
    exe = _exe(**(exe_kwargs or {}))
    end = routine_start + (routine_len if routine_len is not None else len(body))
    return p.analyze(ovr, exe, routine_start=routine_start, routine_end=end,
                     far_site=R + far_at, start_target=TARGET, group_off=None), far_at


def test_pins_mirror_the_overlay_map_pins():
    assert p.PINS == gm.PINS


def test_direction_is_taken_from_the_opcode_not_the_text():
    ld = dec.decode(bytes([0x8A, 0x85, 0x09, 0x00]), 0)
    st = dec.decode(bytes([0x88, 0x85, 0x09, 0x00]), 0)
    cmp_ = dec.decode(bytes([0x80, 0xBD, 0x0C, 0x00, 0xFF]), 0)
    inc = dec.decode(bytes([0xFE, 0x85, 0x0C, 0x00]), 0)
    assert p.direction(ld) == "load"
    assert p.direction(st) == "store"
    assert p.direction(cmp_) == "read"
    assert p.direction(inc) == "rmw"


def test_stride_routine_reports_record_fields_and_pointers():
    doc, far_at = _analyze()
    fields = sorted((a["field"], a["dir"]) for a in doc["record_accesses_routine"] if "field" in a)
    assert fields == [(9, "load"), (12, "read"), (12, "store")]
    assert all(a["di"] == "rec+0" for a in doc["record_accesses_routine"] if "field" in a)
    seg_di = [(q["seg"], q["di"]) for q in doc["pointer_args_at_far_site"]]
    assert seg_di == [("ds", "rec+0"), ("ds", "rec+2")]
    assert doc["checks"]["far_site_is_entry_target"] is True
    assert doc["checks"]["far_site_statically_reachable"] is True


def test_store_into_field_twelve_is_reported_as_a_write():
    doc, _ = _analyze()
    writes = doc["record_field_writes"]
    assert [(w["field"], w["dir"]) for w in writes] == [(12, "store")]
    assert len(writes) == 1 and "routine" in writes[0]["where"]


def test_wrong_opcode_flips_the_write_result():
    doc, _ = _analyze(body_kwargs={"store_op": 0x8A})      # 8A is a load, not a store
    assert doc["record_field_writes"] == []
    assert any(a.get("field") == 12 and a["dir"] == "load" for a in doc["record_accesses_routine"])


def test_wrong_stride_loses_record_tracking():
    doc, _ = _analyze(body_kwargs={"stride": 0x16})
    assert not any("field" in a for a in doc["record_accesses_routine"])
    assert doc["stride_census"]["GAME.OVR"] == []
    assert doc["record_field_writes"] == []


def test_wrong_far_offset_fails_the_target_check():
    doc, _ = _analyze(body_kwargs={"far_off": 0x0C11})
    assert doc["checks"]["far_site_is_entry_target"] is False


def test_target_without_rep_cmpsb_fails_the_shape_check():
    doc, _ = _analyze(exe_kwargs={"target_shape": False})
    assert doc["checks"]["target_string_compare_shape"] is False


def test_target_shape_check_passes_on_the_synthetic_compare():
    doc, _ = _analyze()
    assert doc["checks"]["target_string_compare_shape"] is True
    assert doc["far_call_target"]["start_listing"]["retf_imm"] == 8


def test_missing_prologue_is_reported_as_a_wrong_routine_start():
    doc, _ = _analyze(body_kwargs={"prologue": False}, routine_start=R)
    assert doc["checks"]["routine_prologue"] is False


def test_unreached_far_site_is_reported_not_reached():
    # EB 05 jumps over the 5-byte CALL FAR at offset 2 straight to the RETF at 7.
    insns, err = p.linear(bytes([0xEB, 0x05, 0x9A, 0x10, 0x0C, 0xF8, 0x0A, 0xCB]), 0, 8)
    assert err is None
    reached, missing = p.reach(insns, 0)
    assert 7 in reached and 2 not in reached
    assert missing == set()


def test_classify_memory_target_maps_each_status_without_inference():
    unique_b886 = {"window": {"status": "unique-START.EXE", "hits": {"START.EXE": ["0xB886"]}}}
    unique_other = {"window": {"status": "unique-START.EXE", "hits": {"START.EXE": ["0x1234"]}}}
    only_ovr = {"window": {"status": "unique-GAME.OVR", "hits": {"GAME.OVR": ["0x40"]}}}
    absent = {"window": {"status": "absent", "hits": {}}}
    ambiguous = {"window": {"status": "ambiguous", "hits": {"START.EXE": ["0x1", "0x2"]}}}
    assert p.classify_memory_target(unique_b886)["status"] == "memory-present-START-0xB886"
    assert p.classify_memory_target(unique_other)["status"] == "memory-present-other-START-offset"
    assert p.classify_memory_target(only_ovr)["status"] == "memory-present-GAME.OVR-only"
    assert p.classify_memory_target(absent)["status"] == "absent"
    assert p.classify_memory_target(ambiguous)["status"] == "ambiguous"
    assert p.classify_memory_target(None)["status"] == "no-row"
    assert p.classify_memory_target(None)["start_offset"] is None


def test_analysis_is_deterministic():
    a, _ = _analyze()
    b, _ = _analyze()
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def test_unpinned_install_is_refused(tmp_path):
    inst = tmp_path / "POOLRAD"
    inst.mkdir()
    (inst / "GAME.OVR").write_bytes(b"\x00" * 100)
    (inst / "START.EXE").write_bytes(b"MZ" + b"\x00" * 100)
    with pytest.raises(PorSourceError):
        p.probe(tmp_path, None)
    assert p.main(["--install", str(tmp_path), "-o", str(tmp_path / "out")]) == 2


def test_output_inside_install_is_refused(tmp_path):
    inst = tmp_path / "POOLRAD"
    inst.mkdir()
    assert p.main(["--install", str(inst), "-o", str(inst / "out")]) == 2


def test_missing_install_is_refused(tmp_path):
    assert p.main(["--install", str(tmp_path / "nowhere"), "-o", str(tmp_path / "out")]) == 2


RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_static_structure(tmp_path):
    install = Path(RETAIL)
    out = tmp_path / "out"
    code = p.main(["--install", str(install), "-o", str(out)])
    assert code == 0
    doc = json.loads((out / "por_wheel_dataflow_probe.json").read_text(encoding="utf-8"))
    assert all(doc["checks"].values())
    assert doc["record_field_writes"] == []
    assert doc["cfg"]["far_site_reached"] is True
    assert doc["cfg"]["tail_reached"] == []
