"""Tests for tools/por_int3f_handler.py (PoR START.EXE INT 3Fh install-site locator).

The default suite runs on synthetic START.EXE and GAME.OVR blobs built here. The
layout mirrors the retail shape: a 0x200-byte MZ header (cparhdr 0x20), a routine
with a push bp / mov bp,sp prologue that performs DOS file calls, stores a far
pointer pair, and installs INT 3Fh through mov dx / push cs / pop ds / mov ax,253Fh /
int 21h.

The retail test runs only when OPENUA_POR_INSTALL names a PoR install folder and
is skipped otherwise. It pins the facts the probe reports for the user-supplied
files; it does not test any PoR semantics.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_int3f_handler as t  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

HDR = 0x200
ROUT = 0x600            # synthetic install routine (file offset)
SITE_HANDLER = 0x2E6    # DX handler offset loaded before the install


def _code_at(buf: bytearray, at: int, code: bytes) -> None:
    buf[at:at + len(code)] = code


def build_start(with_install: bool = True, far_prologue: bool = False) -> bytes:
    start = bytearray(b"\x00" * (HDR + 0x1000))
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x08, HDR // 16)       # cparhdr -> image base 0x200
    # The prologue sits at ROUT, or well over the trust distance before the body when far_prologue.
    prol = ROUT - 0x200 if far_prologue else ROUT
    _code_at(start, prol, b"\x55\x8b\xec\x83\xec\x04")  # push bp; mov bp,sp; sub sp,4
    cur = ROUT + 6
    _code_at(start, cur, b"\xb4\x3f\xcd\x21")           # mov ah,3Fh; int 21h (read)
    cur += 4
    _code_at(start, cur, b"\xb4\x3e\xcd\x21")           # mov ah,3Eh; int 21h (close)
    cur += 4
    _code_at(start, cur, b"\xc7\x06\x04\x85\x68\x02")   # mov word [0x8504], 0x268
    cur += 6
    _code_at(start, cur, b"\x8c\x0e\x06\x85")           # mov [0x8506], cs
    cur += 4
    if with_install:
        _code_at(start, cur, b"\xba\xe6\x02")           # mov dx, 0x2e6
        _code_at(start, cur + 3, b"\x0e\x1f")           # push cs; pop ds
        _code_at(start, cur + 5, b"\xb8\x3f\x25")       # mov ax, 253Fh
        _code_at(start, cur + 8, b"\xcd\x21")          # int 21h
        cur += 10
    _code_at(start, cur, b"\xb4\x35\xcd\x21")           # mov ah,35h; int 21h (get vector)
    cur += 4
    _code_at(start, cur, b"\xcb")                       # retf
    return bytes(start)


def build_ovr() -> bytes:
    return b"FBOV" + b"\x00" * 60


# ---- install site and handler offset ---------------------------------------

def test_install_site_located_with_handler_offset():
    start = build_start()
    sites = t.find_install_sites(start, HDR)
    assert len(sites) == 1
    s = sites[0]
    assert s["dx_handler_offset"] == SITE_HANDLER
    assert s["dx_load_chain_exact"] is True
    assert s["push_cs_pop_ds_within_64_before"] is True


def test_no_install_site_when_absent():
    start = build_start(with_install=False)
    assert t.find_install_sites(start, HDR) == []


def test_get_vector_site_located():
    start = build_start()
    gets = t.find_get_sites(start, HDR)
    # body: read(4) close(4) mov-word(6) mov-seg(4) install(10) then mov ah,35h
    assert gets == [ROUT + 6 + 4 + 4 + 6 + 4 + 10]


# ---- routine context -------------------------------------------------------

def test_routine_context_prologue_return_and_stores():
    start = build_start()
    site = t.find_install_sites(start, HDR)[0]
    ctx = t.routine_context(start, HDR, site)
    assert ctx["prologue_at"] == ROUT
    assert ctx["prologue_distance"] == site["at"] - ROUT
    ret = ctx["first_return_after_site"]
    assert ret is not None and ret["kind"] == "retf"
    names = [c["name"] for c in ctx["dos_file_calls"]]
    assert names == ["read", "close"]
    fp = ctx["far_pointer_stores"]
    assert len(fp) == 1
    assert fp[0]["disp"] == 0x8504 and fp[0]["offset_value"] == 0x268
    assert fp[0]["seg_value"].startswith("CS")


def test_far_prologue_is_diagnosed_not_trusted():
    start = build_start(far_prologue=True)
    result = t.analyze(start)
    diags = " ".join(result["diagnostics"])
    assert "routine entry is not established" in diags


def test_no_site_gives_diagnostic():
    result = t.analyze(build_start(with_install=False))
    assert result["install_sites"] == []
    assert any("no INT 3Fh install site" in d for d in result["diagnostics"])


# ---- segment-base scan is not a selection ----------------------------------

def test_segment_scan_selects_no_base():
    start = build_start()
    result = t.analyze(start)
    scan = result["segment_base_scan"]
    assert scan is not None
    assert scan["selected_base"] is None
    assert scan["offsets_tested"] == [SITE_HANDLER]


# ---- refusals, flags, determinism -----------------------------------------

def _write_install(dirpath: Path, start: bytes, ovr: bytes) -> None:
    dirpath.mkdir(parents=True, exist_ok=True)
    (dirpath / "START.EXE").write_bytes(start)
    (dirpath / "GAME.OVR").write_bytes(ovr)


def test_unpinned_files_refused_without_flag(tmp_path):
    inst = tmp_path / "inst"
    _write_install(inst, build_start(), build_ovr())
    with pytest.raises(PorSourceError):
        t.probe(inst, tmp_path / "out")


def test_unpinned_probe_marks_not_retail_and_is_playable_false(tmp_path):
    inst = tmp_path / "inst"
    _write_install(inst, build_start(), build_ovr())
    doc, code = t.probe(inst, tmp_path / "out", allow_unpinned=True)
    assert doc["playable"] is False
    assert doc["status"] == "static-probe-only"
    assert doc["source"]["all_pins_match"] is False
    assert doc["arity_comparison"]["status"] == "conditional"
    assert code == 1  # unpinned data is never a clean retail result


def test_missing_file_is_named_refusal(tmp_path):
    inst = tmp_path / "inst"
    inst.mkdir()
    (inst / "START.EXE").write_bytes(build_start())
    with pytest.raises(PorSourceError):
        t.probe(inst, tmp_path / "out", allow_unpinned=True)


def test_output_is_deterministic(tmp_path):
    inst = tmp_path / "inst"
    _write_install(inst, build_start(), build_ovr())
    t.probe(inst, tmp_path / "a", allow_unpinned=True)
    t.probe(inst, tmp_path / "b", allow_unpinned=True)
    a = (tmp_path / "a" / "por_int3f_handler.json").read_bytes()
    b = (tmp_path / "b" / "por_int3f_handler.json").read_bytes()
    assert a == b
    report = (tmp_path / "a" / "por_int3f_handler_report.md").read_text(encoding="utf-8")
    assert "Not established" in report and "playable: false" in report


def test_json_schema_fields(tmp_path):
    inst = tmp_path / "inst"
    _write_install(inst, build_start(), build_ovr())
    t.probe(inst, tmp_path / "out", allow_unpinned=True)
    doc = json.loads((tmp_path / "out" / "por_int3f_handler.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "openua.por-int3f-handler"
    assert doc["schema_version"] == 1
    assert doc["playable"] is False
    assert any("not established" in x.lower() or "The code segment" in x for x in doc["not_established"])


# ---- retail pins (opt-in) --------------------------------------------------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_install_sites_and_stores(tmp_path):
    inst = Path(RETAIL)
    doc, code = t.probe(inst, tmp_path / "retail", allow_unpinned=False)
    assert doc["source"]["all_pins_match"] is True
    sites = {s["at"]: s for s in doc["install_sites"]}
    assert set(sites) == {0xA7EE, 0xACF0}
    assert sites[0xA7EE]["dx_handler_offset"] == 0x2E6
    assert sites[0xACF0]["dx_handler_offset"] == 0xD7
    assert sites[0xA7EE]["routine"]["prologue_at"] == 0xA728
    assert sites[0xA7EE]["routine"]["first_return_after_site"]["at"] == 0xA7FC
    assert [c["name"] for c in sites[0xA7EE]["routine"]["dos_file_calls"]] == ["close", "lseek", "read"]
    fps = {f["disp"]: f["offset_value"] for f in sites[0xA7EE]["routine"]["far_pointer_stores"]}
    assert fps == {0x8504: 0x268, 0x43F0: 0x2E5}
    assert [g["at"] for g in doc["get_vector_sites"]] == [0xACC4]
    assert doc["segment_base_scan"]["selected_base"] is None
    assert doc["arity_comparison"]["status"] == "conditional"
    assert doc["playable"] is False
    assert code == 1  # the 0xacf0 routine entry is not established
