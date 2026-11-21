"""Tests for tools/por_int3f_live_probe.py (live INT 3Fh dispatch verifier).

The default suite uses synthetic register panels, synthetic data-view snapshots and synthetic
START blobs. It contains no retail bytes and no captured game memory. It does not launch
DOSBox-X.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_int3f_live_probe as p  # noqa: E402


def _panel(cs, eip, ds, ss, esp, ebx, es=0x0000):
    return (
        f"EAX=0000FFFF  ESI=00000032  DS={ds:04X}   ES={es:04X}   FS=0000   GS=0000   SS={ss:04X} Real\n"
        f"EBX={ebx:08X}  EDI=0000002F  CS={cs:04X}   EIP={eip:08X}  C1 Z0 S1 O0 A1 P1 D0 I1 T0\n"
        f"ECX=00000000  EBP=00003FFA                                    NOPG  IOPL3  CPL0\n"
        f"EDX=0000015D  ESP={esp:08X}                                  cc=1576279   RUN\n"
    )


def _dump(seg, base, data):
    rows = []
    for off in range(0, len(data), 16):
        chunk = data[off:off + 16]
        hexes = " ".join("%02X" % b for b in chunk)
        rows.append("%04X:%08X %s  %s" % (seg, base + off, hexes, "." * len(chunk)))
    return "----Data view (segmented)----\n" + "\n".join(rows) + "\n----Code Overview----\n"


def _write(tmp_path: Path, name: str, text: str) -> str:
    (tmp_path / name).write_text(text, encoding="utf-8")
    return name


def _entry_files(tmp_path, *, eip=0x02E6, cs_caller=0x0C4C, ip=0x0022, inline=(0xAD, 0x02),
                 prefix=(0xCD, 0x3F)):
    regs = _write(tmp_path, "regs.txt", _panel(0x12C6, eip, 0x14A0, 0x1D16, 0x3FF6, 0x6, es=0x14A0))
    frame_bytes = bytes([ip & 0xFF, ip >> 8, cs_caller & 0xFF, cs_caller >> 8, 0x46, 0x72])
    frame = _write(tmp_path, "frame.txt", _dump(0x1D16, 0x3FF6, frame_bytes + b"\x00" * 10))
    caller_data = bytearray(64)
    base = 0x10
    caller_data[ip - 2 - base] = prefix[0]
    caller_data[ip - 1 - base] = prefix[1]
    caller_data[ip - base], caller_data[ip + 1 - base] = inline
    caller = _write(tmp_path, "caller.txt", _dump(cs_caller, base, bytes(caller_data)))
    return regs, frame, caller


def _start_blob(word=0x02AD):
    blob = bytearray(b"\x00" * p.PINS["START.EXE"]["size"])
    at = 0x42D9
    blob[at:at + 5] = bytes([0xCD, 0x3F, word & 0xFF, word >> 8, 0x00])
    return bytes(blob)


def test_parse_registers_reads_cs_eip_and_stack():
    r = p.parse_registers(_panel(0x12C6, 0x0320, 0x14A0, 0x1D16, 0x3FE2, 0x2AD, es=0x0C4C))
    assert (r["CS"], r["EIP"], r["SS"], r["ESP"]) == (0x12C6, 0x320, 0x1D16, 0x3FE2)
    assert (r["DS"], r["ES"], r["EBX"]) == (0x14A0, 0x0C4C, 0x2AD)
    assert r["cc"] == 1576279


def test_parse_registers_refuses_a_panel_without_cs():
    with pytest.raises(p.ProbeError):
        p.parse_registers("EAX=00000000  nothing here\n")


def test_static_cd3f_sites_finds_the_word_only():
    start = _start_blob(0x02AD)
    assert p.static_cd3f_sites(start, 0x02AD) == ["0x042d9"]
    assert p.static_cd3f_sites(start, 0x1DF0) == []


def test_entry_event_matches_handler_entry_and_caller(tmp_path):
    regs, frame, caller = _entry_files(tmp_path)
    res = p.check_entry(["entry", regs, frame, caller], tmp_path, _start_blob())
    assert res["handler_entry_stop"] is True
    assert res["caller_cd3f"] is True
    assert res["inline_word"] == "02AD"
    assert res["frame"] == {"ss_sp": "1D16:00003FF6", "ip": "0022", "cs": "0C4C", "flags": "7246"}
    assert res["static_cd3f_sites_with_word"] == ["0x042d9"]
    assert res["ok"] is True


def test_entry_event_at_the_wrong_address_is_a_mismatch(tmp_path):
    regs, frame, caller = _entry_files(tmp_path, eip=0x02E7)
    res = p.check_entry(["entry", regs, frame, caller], tmp_path, _start_blob())
    assert res["handler_entry_stop"] is False
    assert res["ok"] is False


def test_entry_event_without_cd3f_before_the_return_address_is_a_mismatch(tmp_path):
    regs, frame, caller = _entry_files(tmp_path, prefix=(0x90, 0x90))
    res = p.check_entry(["entry", regs, frame, caller], tmp_path, _start_blob())
    assert res["caller_cd3f"] is False
    assert res["ok"] is False


def _callf_files(tmp_path, *, eip=0x032A, ptr=(0xE5, 0x02, 0xC6, 0x12), target_byte=0xCB):
    regs = _write(tmp_path, "cregs.txt", _panel(0x12C6, eip, 0x14A0, 0x1D16, 0x3FE4, 0x2AD))
    # A real DOSBox-X data row is always 16 bytes; pad the 4-byte pointer to a full row.
    ptr_row = _dump(0x14A0, 0x43F0, bytes(ptr) + b"\x16\x21\x42\x21" + b"\x00" * 8)
    ptrf = _write(tmp_path, "ptr.txt", ptr_row)
    tgt_bytes = bytearray(16)
    tgt_bytes[0x2E5 - 0x2E0] = target_byte
    tgt = _write(tmp_path, "tgt.txt", _dump(0x12C6, 0x2E0, bytes(tgt_bytes)))
    return regs, ptrf, tgt


def test_callf_event_reports_retf_noop_target(tmp_path):
    regs, ptrf, tgt = _callf_files(tmp_path)
    res = p.check_callf(["callf", regs, ptrf, tgt], tmp_path)
    assert res["callf_stop"] is True
    assert res["ptr_43f0"] == "12C6:02E5"
    assert res["classification"] == "retf-noop"
    assert res["ok"] is True


def test_callf_event_reports_a_non_retf_target(tmp_path):
    regs, ptrf, tgt = _callf_files(tmp_path, target_byte=0x55)
    res = p.check_callf(["callf", regs, ptrf, tgt], tmp_path)
    assert res["classification"] == "non-retf"


def test_callf_event_without_target_dump_is_not_read(tmp_path):
    regs, ptrf, _ = _callf_files(tmp_path)
    res = p.check_callf(["callf", regs, ptrf, "-"], tmp_path)
    assert res["classification"] == "not-read"
    assert res["target"] is None


def test_load_pinned_refuses_unpinned_install_by_default(tmp_path):
    (tmp_path / "START.EXE").write_bytes(b"MZ" + b"\x00" * 64)
    (tmp_path / "GAME.OVR").write_bytes(b"OV" + b"\x00" * 64)
    with pytest.raises(p.ProbeError):
        p.load_pinned(tmp_path, allow_unpinned=False)
    pinned = p.load_pinned(tmp_path, allow_unpinned=True)
    assert pinned["START.EXE"]["pinned"] is False and pinned["GAME.OVR"]["pinned"] is False


def test_run_refuses_bad_event_spec_and_missing_snapshot_folder(tmp_path):
    (tmp_path / "START.EXE").write_bytes(b"MZ" + b"\x00" * 64)
    (tmp_path / "GAME.OVR").write_bytes(b"OV" + b"\x00" * 64)
    with pytest.raises(p.ProbeError):
        p.run(tmp_path, tmp_path, ["entry|a|b"], None, allow_unpinned=True)
    with pytest.raises(p.ProbeError):
        p.run(tmp_path, tmp_path / "missing", ["entry|a|b|c"], None, allow_unpinned=True)


def test_run_writes_deterministic_json_and_marks_not_playable(tmp_path):
    regs, frame, caller = _entry_files(tmp_path)
    install = tmp_path / "install"
    install.mkdir()
    (install / "START.EXE").write_bytes(_start_blob())
    (install / "GAME.OVR").write_bytes(b"OV" + b"\x00" * 64)
    ev = ["entry|" + regs + "|" + frame + "|" + caller]
    out1, out2 = tmp_path / "o1", tmp_path / "o2"
    r1 = p.run(install, tmp_path, ev, out1, allow_unpinned=True)
    r2 = p.run(install, tmp_path, ev, out2, allow_unpinned=True)
    assert r1 == r2
    assert r1["playable"] is False and r1["status"] == "ok"
    text1 = (out1 / "por_int3f_live_probe.json").read_text(encoding="utf-8")
    assert text1 == (out2 / "por_int3f_live_probe.json").read_text(encoding="utf-8")
    assert json.loads(text1)["schema"] == p.SCHEMA
