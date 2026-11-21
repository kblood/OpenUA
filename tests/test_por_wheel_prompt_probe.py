"""Tests for tools/por_wheel_prompt_probe.py (PoR translation-wheel prompt, static bytes).

Default suite: synthetic bytes only. The routine layout used below is hand-assembled to the same
shape as the retail routine (push bp; the 0x0D argument pattern at +0x10; a counter init/compare
pattern; one backward JMP; a RETF after the last backward branch). No PoR meaning or runtime loop
reachability is tested here.

The retail test runs only when OPENUA_POR_INSTALL names a PoR install folder (or its POOLRAD
subfolder). It is skipped otherwise. It checks the structural facts the probe reports for the
user-supplied pinned files, and nothing about what the wheel means.
"""
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_wheel_prompt_probe as p  # noqa: E402
from por_convert import PorSourceError  # noqa: E402


BASE = 0x40


def _routine() -> bytes:
    """Hand-assembled routine body placed at BASE (see module docstring)."""
    body = bytearray()
    body += bytes([0x55, 0x89, 0xE5])                 # 0x00 push bp; mov bp,sp
    body += bytes([0xC6, 0x46, 0xD5, 0x01])           # 0x03 mov byte [bp-43],1
    body += bytes([0xEB, 0x03])                       # 0x07 jmp +3 -> 0x0C
    body += bytes([0xFE, 0x46, 0xD5])                 # 0x09 inc byte [bp-43]
    body += bytes([0x90, 0x90, 0x90, 0x90])           # 0x0C pad
    body += bytes([0xB8, 0x0D, 0x00, 0x50, 0x9A,      # 0x10 mov ax,0x0d; push ax; call far
                   0xC0, 0x11, 0xF8, 0x0A])           #       0AF8:11C0
    body += bytes([0x80, 0x7E, 0xD5, 0x03])           # 0x19 cmp byte [bp-43],3
    body += bytes([0x74, 0x03])                       # 0x1D jz +3 -> 0x22
    body += bytes([0xEB, 0xE8])                       # 0x1F jmp -0x18 -> 0x09 (back edge)
    body += bytes([0x90])                             # 0x21 pad
    body += bytes([0xCB])                             # 0x22 retf
    return bytes(body)


def _image(strings: bytes = b"", start: int = 0x10) -> bytes:
    img = bytearray(BASE + 0x40)
    img[start:start + len(strings)] = strings
    img[BASE:BASE + len(_routine())] = _routine()
    return bytes(img)


def test_pascal_run_walks_to_prologue_and_records_offsets():
    # The prologue sits at BASE, so the run of strings must end exactly there.
    strings = bytes([3]) + b"ABC" + bytes([2]) + b"DE"
    ovr = bytearray(BASE + 0x40)
    ovr[BASE - len(strings):BASE] = strings
    ovr[BASE:BASE + 3] = bytes([0x55, 0x89, 0xE5])
    run = p.pascal_run(bytes(ovr), start=BASE - len(strings))
    assert run["ok"] is True
    assert run["prologue_offset"] == BASE
    assert [s["text"] for s in run["strings"]] == ["ABC", "DE"]
    assert [s["off"] for s in run["strings"]] == [BASE - len(strings), BASE - len(strings) + 4]


def test_pascal_run_refuses_length_outside_range():
    ovr = bytes([0x90, 0x41, 0x42]) + b"\x00" * 0x20
    run = p.pascal_run(ovr, start=0)
    assert run["ok"] is False
    assert "outside 1..0x7F" in run["reason"]


def test_sweep_finds_loop_counter_pattern_and_back_edge():
    ovr = _image()
    rt = p.sweep_routine(ovr, BASE)
    assert rt["decode_error"] is None
    assert [c["imm"] for c in rt["pass_counter_inits"]] == [1]
    assert [c["imm"] for c in rt["pass_counter_compares"]] == [3]
    assert [(b["site"], b["target"]) for b in rt["back_edges"]] == [(BASE + 0x1F, BASE + 0x09)]
    assert rt["retf_sites"] == [BASE + 0x22]
    assert rt["end"] == BASE + 0x23
    assert [c["far"] for c in rt["far_calls"]] == ["0x0af8:0x11c0"]
    assert rt["arg_0x0d_before_first_random_like_call"]["matches"] is True


def test_sweep_respects_overlay_code_boundary():
    ovr = bytearray(_image())
    # A second procedure after RETF has a far call and a backward edge. Without
    # the group boundary, the broad byte sweep would attach both to this routine.
    tail = BASE + 0x23
    ovr[tail:tail + 8] = bytes([0x9A, 0x34, 0x12, 0x78, 0x56, 0xEB, 0xF9, 0xCB])
    rt = p.sweep_routine(bytes(ovr), BASE, group_code_end=tail)
    assert rt["end"] == tail
    assert rt["far_calls"] == [{"site": BASE + 0x14, "far": "0x0af8:0x11c0"}]
    assert rt["back_edges"] == [{"site": BASE + 0x1F, "target": BASE + 0x09, "flow": "jmp"}]


def test_cs_pointer_pattern_reports_k_and_file_bytes():
    ovr = bytearray(0x100)
    ovr[0x30:0x35] = bytes([0xBF, 0x27, 0x00, 0x0E, 0x57])   # mov di,0x27; push cs; push di
    ovr[0x27:0x2B] = b"abcd"
    found = p.cs_pointers(bytes(ovr), 0x30, 0x40)
    assert len(found) == 1
    assert found[0]["site"] == 0x30 and found[0]["K"] == 0x27
    assert found[0]["file_printable_at_K"].startswith("abcd")


def test_rune_names_counts_every_rune_occurrence_in_both_files():
    ovr = b"xx MATCH THE ESPRUAR RUNE (OUTER) yy" + b"\x00" * 8
    exe = b"nothing here" + b"\x00" * 8
    out = p.rune_names(ovr, exe)
    assert [h["preceding_word"] for h in out["GAME.OVR"]] == ["ESPRUAR"]
    assert out["START.EXE"] == []


def _fake_install(tmp_path: Path, ovr: bytes, exe: bytes) -> Path:
    inst = tmp_path / "install"
    (inst / "POOLRAD").mkdir(parents=True)
    (inst / "POOLRAD" / "GAME.OVR").write_bytes(ovr)
    (inst / "POOLRAD" / "START.EXE").write_bytes(exe)
    return inst


def test_unpinned_install_is_refused(tmp_path):
    inst = _fake_install(tmp_path, b"\x00" * 64, b"\x00" * 64)
    with pytest.raises(PorSourceError):
        p.probe(inst, tmp_path / "out")
    assert p.main(["--install", str(inst), "-o", str(tmp_path / "out")]) == 2


def test_output_inside_install_is_refused(tmp_path):
    inst = _fake_install(tmp_path, b"\x00" * 64, b"\x00" * 64)
    assert p.main(["--install", str(inst), "-o", str(inst / "out")]) == 2


def test_allow_unpinned_marks_output_and_runs(tmp_path):
    inst = _fake_install(tmp_path, b"\x00" * 64, b"\x00" * 64)
    out = tmp_path / "out"
    doc, _ = p.probe(inst, out, allow_unpinned=True)
    assert doc["pinned_inputs"] is False
    assert doc["checks"]["pascal_run_walks_to_prologue"] is False


def test_outputs_are_deterministic(tmp_path):
    inst = _fake_install(tmp_path, b"\x00" * 64, b"\x00" * 64)
    a, b = tmp_path / "a", tmp_path / "b"
    p.main(["--install", str(inst), "-o", str(a), "--allow-unpinned"])
    p.main(["--install", str(inst), "-o", str(b), "--allow-unpinned"])
    assert (a / "por_wheel_prompt_probe.json").read_bytes() == \
        (b / "por_wheel_prompt_probe.json").read_bytes()


RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_structure(tmp_path):
    doc, code = p.probe(Path(RETAIL), tmp_path / "retail")
    assert code == 0
    assert doc["prompt_run"]["prologue_offset"] == 0xAA9
    assert [s["off"] for s in doc["prompt_run"]["strings"]][0] == 0x9AD
    assert [s["text"] for s in doc["prompt_run"]["strings"]][-1] == "Sorry, that's incorrect."
    assert doc["routine"]["retf_sites"][0] == 0xD04
    assert doc["routine"]["end"] == 0xD05
    assert len(doc["routine"]["far_calls"]) == 30
    assert doc["playable"] is False
