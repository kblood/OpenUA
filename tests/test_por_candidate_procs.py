"""Tests for tools/por_candidate_procs.py (PoR GAME.OVR candidate procedure probe).

The default suite runs on synthetic GAME.OVR and START.EXE blobs built here. The
layout mirrors the retail structure used by por_farcall_resolve.py: a 0x200-byte
MZ header, a descriptor header (CD 3F 00 00, fileofs, codesz, fixupsz, jmpcnt)
with 5-byte CD 3F <proc> 00 stubs, and an overlay body whose procedures begin
with Borland prologues. The handler's far calls use the zero-skew image address.

The retail test runs only when OPENUA_POR_INSTALL names a PoR POOLRAD folder and
is skipped otherwise. It pins the facts the probe reports for the user-supplied
files; it does not test any PoR semantics.
"""
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_candidate_procs as c  # noqa: E402
import por_farcall_resolve as farcall  # noqa: E402
import por_loadpieces_handler as handler  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

HDR = 0x200
OVR_FO = 0x100          # overlay body starts here in GAME.OVR
GROUP_H = 0x100         # descriptor header inside the MZ image
CALL_SEG = 0x10         # synthetic handler calls through seg 0x10
HANDLER = 0x40          # body offset of the synthetic handler
PROC_A = 0x200          # body offset of the first candidate (retf 6)
HANDLER_FILE = OVR_FO + HANDLER   # file offset of the synthetic handler
PROC_B = 0x280          # body offset of the second candidate (plain retf)


def _ins(raw: bytes):
    """Decode the first instruction of ``raw``."""
    return handler.decode(raw, 0)


# ---- memory access classification -------------------------------------------

@pytest.mark.parametrize("raw, width, access, disp", [
    (b"\xc4\x7e\x06", 4, "read", 6),       # les di,[bp+6]
    (b"\x88\x46\x0a", 1, "write", 10),     # mov [bp+10],al
    (b"\x8a\x46\x06", 1, "read", 6),       # mov al,[bp+6]
    (b"\x01\x46\x06", 2, "rmw", 6),        # add [bp+6],ax
    (b"\x03\x46\x06", 2, "read", 6),       # add ax,[bp+6]
    (b"\x80\x7e\x0a\x5a", 1, "read", 10),  # cmp byte [bp+10],0x5a
    (b"\xff\x76\x08", 2, "read", 8),       # push [bp+8]
    (b"\xff\x46\xfc", 2, "rmw", -4),       # inc word [bp-4]
    (b"\xc7\x46\x0a\x00\x00", 2, "write", 10),  # mov word [bp+10],0
    (b"\xc6\x46\x0a\x00", 1, "write", 10),      # mov byte [bp+10],0
    (b"\x8b\x46\xfc", 2, "read", -4),      # mov ax,[bp-4]
])
def test_bp_access_width_kind_and_disp(raw, width, access, disp):
    acc = c.stack_access(_ins(raw))
    assert acc is not None
    assert (acc["width"], acc["access"], acc["disp"], acc["index_dependent"]) == (width, access, disp, False)


def test_lea_is_address_only_and_direct_is_not_stack():
    assert c.stack_access(_ins(b"\x8d\x46\xf5"))["access"] == "addr"        # lea ax,[bp-11]
    assert c.stack_access(_ins(b"\xa1\x7f\x6f")) is None                    # mov ax,[0x6f7f]
    assert c.stack_access(_ins(b"\x8b\x06\x34\x12")) is None                # mov ax,[0x1234]


def test_bp_plus_di_is_index_dependent_not_a_fixed_slot():
    acc = c.stack_access(_ins(b"\x88\x53\xfc"))                              # mov [bp+di-4],dl
    assert acc["index_dependent"] is True
    assert acc["disp"] == -4 and acc["access"] == "write" and acc["width"] == 1


# ---- procedure facts and arity ------------------------------------------------

def _proc(retf: bytes) -> bytes:
    """push bp; mov bp,sp; les di,[bp+6]; mov ax,[bp+8]; mov [bp+10],al; pop bp; retf."""
    return (b"\x55\x89\xe5"
            b"\xc4\x7e\x06"
            b"\x8b\x46\x08"
            b"\x88\x46\x0a"
            b"\x5d" + retf)


def _overlay_with(proc: bytes, at: int = 0x20) -> bytes:
    data = bytearray(b"\x90" * 0x100)
    data[at:at + len(proc)] = proc
    return bytes(data)


def test_proc_facts_reports_args_return_and_locals():
    f = c.proc_facts(_overlay_with(_proc(b"\xca\x06\x00")), 0x20)
    assert f["complete"] is True
    assert f["declared_arg_bytes"] == 6 and f["return_forms_consistent"] is True
    fixed = [(a["disp"], a["width"], a["access"]) for a in f["arg_accesses"]]
    assert fixed == [(6, 4, "read"), (8, 2, "read"), (10, 1, "write")]
    assert f["arg_extent"] == 11
    assert f["frame_accesses"] == []


def test_plain_return_declares_zero_arg_bytes():
    f = c.proc_facts(_overlay_with(_proc(b"\xcb")), 0x20)
    assert f["declared_arg_bytes"] == 0


def test_arity_callee_clean_and_read_beyond_pushed():
    f = c.proc_facts(_overlay_with(_proc(b"\xca\x06\x00")), 0x20)
    a = c.arity(f, pushed=2, cleanup_after_call=False)
    assert a["callee_cleanup_match"] is False           # 6 declared, 2 pushed
    assert a["caller_cleanup_match"] is False
    reads = [(r["disp"], r["width"]) for r in a["args_read_beyond_pushed"]]
    writes = [(w["disp"], w["width"]) for w in a["args_written_beyond_pushed"]]
    assert reads == [(6, 4), (8, 2)]
    assert writes == [(10, 1)]


def test_arity_matches_when_pushed_bytes_equal_declared():
    f = c.proc_facts(_overlay_with(_proc(b"\xca\x06\x00")), 0x20)
    a = c.arity(f, pushed=6, cleanup_after_call=False)
    assert a["callee_cleanup_match"] is True
    assert a["args_read_beyond_pushed"] == []


def test_arity_caller_cleanup_needs_plain_return_and_restored_sp():
    f = c.proc_facts(_overlay_with(_proc(b"\xcb")), 0x20)
    assert c.arity(f, 2, cleanup_after_call=True)["caller_cleanup_match"] is True
    assert c.arity(f, 2, cleanup_after_call=False)["caller_cleanup_match"] is False


# ---- handler call sites ---------------------------------------------------------

def _handler_code(call_site_bytes: bytes, extra: bytes = b"") -> bytes:
    return (b"\x55\x89\xe5"              # push bp; mov bp,sp
            b"\xb0\x03"                  # mov al,3
            b"\x50"                      # push ax
            + call_site_bytes +          # far call through seg 0x10 (stub operand)
            extra +
            b"\x5d\xcb")                 # pop bp; retf


def _overlay_at(code: bytes, at: int) -> bytes:
    data = bytearray(b"\x90" * 0x400)
    data[at:at + len(code)] = code
    return bytes(data)


def test_call_site_push_run_and_no_cleanup():
    code = _handler_code(b"\x9a\x16\x00\x10\x00")   # call 0x10:0x16
    sites = c.call_sites(_overlay_at(code, HANDLER), HANDLER, CALL_SEG)
    assert len(sites) == 1
    s = sites[0]
    assert s["push_run"] == ["push ax"] and s["pushed_bytes"] == 2
    assert s["straight_line_push_run"] is True
    assert s["cleanup_after_call"] is False
    assert s["loop_backedge_at"] is None


def test_call_site_followed_by_sp_restore_is_flagged():
    code = _handler_code(b"\x9a\x16\x00\x10\x00" + b"\x83\xc4\x02")  # add sp,2
    s = c.call_sites(_overlay_at(code, HANDLER), HANDLER, CALL_SEG)[0]
    assert s["cleanup_after_call"] is True


def test_jump_into_middle_of_push_run_is_not_straight_line():
    # jz lands on the second push, so the two pushes are not one straight-line run.
    body = (b"\x55\x89\xe5"
            b"\x3c\x00"                  # cmp al,0
            b"\x74\x01"                  # jz +1  -> second push
            b"\x50"                      # push ax
            b"\x51"                      # push cx (jz target)
            b"\x9a\x16\x00\x10\x00"      # call 0x10:0x16
            b"\x5d\xcb")
    s = c.call_sites(_overlay_at(body, HANDLER), HANDLER, CALL_SEG)[0]
    assert s["push_run"] == ["push ax", "push cx"]
    assert s["straight_line_push_run"] is False


def test_call_site_inside_loop_reports_backedge():
    body = bytearray(b"\x55\x89\xe5")
    body += b"\xc6\x46\xfc\x01"          # mov byte [bp-4],1
    loop_top = HANDLER + len(body)
    body += b"\xfe\x46\xfc"              # inc byte [bp-4]           (loop top)
    body += b"\x8a\x46\xfc"              # mov al,[bp-4]
    body += b"\x50"                      # push ax
    body += b"\x9a\x16\x00\x10\x00"      # call 0x10:0x16
    body += b"\x80\x7e\xfc\x03"          # cmp byte [bp-4],3
    jnz_at = HANDLER + len(body)
    rel = loop_top - (jnz_at + 2)
    body += bytes([0x75, rel & 0xFF])    # jnz loop_top
    body += b"\x5d\xcb"
    s = c.call_sites(_overlay_at(bytes(body), HANDLER), HANDLER, CALL_SEG)[0]
    assert s["loop_backedge_at"] == jnz_at
    assert s["pushed_bytes"] == 2


# ---- full analysis on a synthetic overlay and stub group -----------------------

def _synthetic_pair():
    """(GAME.OVR, START.EXE) with a handler whose two far calls hit stubs 0 and 1."""
    ovr = bytearray(b"FBOV" + b"\x00" * (OVR_FO - 4))
    body = bytearray(b"\x90" * 0x400)
    handler_code = bytearray(b"\x55\x89\xe5" + b"\xb0\x03" + b"\x50")
    handler_code += b"\x9a\x16\x00\x10\x00"        # call 0x10:0x16 -> stub 0 -> PROC_A
    handler_code += b"\xc6\x06\x31\x44\x01"        # mov byte [0x4431],1
    handler_code += b"\xc6\x46\xfc\x01"            # mov byte [bp-4],1
    loop_top = len(handler_code)
    handler_code += b"\xfe\x46\xfc"                # inc byte [bp-4]
    handler_code += b"\x8a\x46\xfc\x50"            # mov al,[bp-4]; push ax
    handler_code += b"\x9a\x1b\x00\x10\x00"        # call 0x10:0x1b -> stub 1 -> PROC_B
    handler_code += b"\x80\x7e\xfc\x03"            # cmp byte [bp-4],3
    jnz_at = len(handler_code)
    handler_code += bytes([0x75, (loop_top - (jnz_at + 2)) & 0xFF])
    handler_code += b"\x5d\xcb"
    body[HANDLER:HANDLER + len(handler_code)] = handler_code
    body[PROC_A:PROC_A + len(_proc(b"\xca\x06\x00"))] = _proc(b"\xca\x06\x00")
    body[PROC_B:PROC_B + 8] = b"\x55\x89\xe5\x8a\x46\x06\x5d\xcb"   # plain retf
    ovr += bytes(body)

    start = bytearray(b"\x00" * (HDR + 0x400))
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x08, HDR // 16)
    h = HDR + GROUP_H
    start[h:h + 4] = b"\xcd\x3f\x00\x00"
    struct.pack_into("<IHHH", start, h + 4, OVR_FO, 0x400, 0, 2)
    st = h + 0x16
    start[st:st + 5] = b"\xcd\x3f" + struct.pack("<H", PROC_A) + b"\x00"
    start[st + 5:st + 10] = b"\xcd\x3f" + struct.pack("<H", PROC_B) + b"\x00"
    return bytes(ovr), bytes(start)


def test_analyze_zero_skew_targets_and_arity():
    ovr, exe = _synthetic_pair()
    doc = c.analyze(ovr, exe, handler_entry=HANDLER_FILE, call_seg=CALL_SEG)
    assert doc["diagnostics"] == []
    sites = doc["call_sites"]
    assert sites[0]["at"] == HANDLER_FILE + 6          # push bp; mov bp,sp; mov al,3; push ax; call
    a_target = OVR_FO + PROC_A
    b_target = OVR_FO + PROC_B
    assert sites[0]["zero_skew"]["target"] == a_target
    assert sites[1]["zero_skew"]["target"] == b_target
    assert sites[0]["zero_skew"]["arity"]["callee_cleanup_match"] is False
    assert sites[0]["zero_skew"]["arity"]["declared_arg_bytes"] == 6
    assert sites[1]["zero_skew"]["arity"]["declared_arg_bytes"] == 0
    assert sites[1]["zero_skew"]["arity"]["caller_cleanup_match"] is False   # no SP restore


def test_analyze_sweep_lists_stub_hits_by_skew():
    ovr, exe = _synthetic_pair()
    doc = c.analyze(ovr, exe, handler_entry=HANDLER_FILE, call_seg=CALL_SEG)
    skews = {(k["skew"], k["target"]) for k in doc["call_sites"][0]["skew_sweep"]}
    assert skews == {(0, OVR_FO + PROC_A), (5, OVR_FO + PROC_B)}


def test_analyze_candidates_are_keyed_and_complete():
    ovr, exe = _synthetic_pair()
    doc = c.analyze(ovr, exe, handler_entry=HANDLER_FILE, call_seg=CALL_SEG)
    assert set(doc["candidates"]) == {"0x%x" % (OVR_FO + PROC_A), "0x%x" % (OVR_FO + PROC_B)}
    for f in doc["candidates"].values():
        assert f["complete"] is True and f["prologue_matches"] is True


def test_parser_reference_out_of_range_reports_incomplete_walk():
    ovr, exe = _synthetic_pair()
    doc = c.analyze(ovr, exe, handler_entry=HANDLER_FILE, call_seg=CALL_SEG, parser_entry=0x74D3)
    # 0x74d3 lies beyond the synthetic 0x500-byte overlay, so the walk is incomplete.
    assert doc["parser_reference"]["facts"]["complete"] is False


# ---- probe, refusals, determinism -----------------------------------------------

def _write_install(root: Path, ovr: bytes, exe: bytes) -> Path:
    install = root / "install"
    install.mkdir()
    (install / "GAME.OVR").write_bytes(ovr)
    (install / "START.EXE").write_bytes(exe)
    return install


def test_probe_refuses_unpinned_without_flag(tmp_path):
    ovr, exe = _synthetic_pair()
    install = _write_install(tmp_path, ovr, exe)
    with pytest.raises(PorSourceError):
        c.probe(install, tmp_path / "out")


def test_probe_unpinned_flag_marks_output_and_exits_nonzero(tmp_path):
    ovr, exe = _synthetic_pair()
    install = _write_install(tmp_path, ovr, exe)
    doc, code = c.probe(install, tmp_path / "out", allow_unpinned=True)
    assert doc["playable"] is False
    assert doc["source"]["all_pins_match"] is False
    assert code == 1


def test_main_refuses_output_inside_install(tmp_path):
    ovr, exe = _synthetic_pair()
    install = _write_install(tmp_path, ovr, exe)
    assert c.main(["--install", str(install), "-o", str(install / "inside"),
                   "--allow-unpinned"]) == 2


def test_outputs_are_deterministic(tmp_path):
    ovr, exe = _synthetic_pair()
    install = _write_install(tmp_path, ovr, exe)
    doc1, _ = c.probe(install, tmp_path / "a", allow_unpinned=True)
    doc2, _ = c.probe(install, tmp_path / "b", allow_unpinned=True)
    c.write_outputs(doc1, tmp_path / "a")
    c.write_outputs(doc2, tmp_path / "b")
    for name in ("por_candidate_procs.json", "por_candidate_procs_report.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    text = (tmp_path / "a" / "por_candidate_procs_report.md").read_text(encoding="utf-8")
    assert "Not established" in text and "playable" in text


# ---- retail pinned facts (skipped unless the install is named) -----------------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_candidate_facts_are_pinned():
    install = Path(RETAIL)
    ovr = farcall.find_file(install, "GAME.OVR").read_bytes()
    exe = farcall.find_file(install, "START.EXE").read_bytes()
    assert farcall.PINNED["GAME.OVR"][1] == "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614"
    doc = c.analyze(ovr, exe)
    assert doc["diagnostics"] == []
    s = {x["at"]: x for x in doc["call_sites"]}
    assert s[0x19C3]["pushed_bytes"] == 2 and s[0x19DA]["pushed_bytes"] == 2
    assert s[0x19C3]["straight_line_push_run"] and s[0x19DA]["straight_line_push_run"]
    assert s[0x19C3]["cleanup_after_call"] is False and s[0x19DA]["cleanup_after_call"] is False
    assert s[0x19C3]["loop_backedge_at"] is None and s[0x19DA]["loop_backedge_at"] == 0x19EF
    assert s[0x19C3]["zero_skew"]["target"] == 0x92C3
    assert s[0x19DA]["zero_skew"]["target"] == 0x9196
    assert doc["candidates"]["0x92c3"]["declared_arg_bytes"] == 6
    assert doc["candidates"]["0x9196"]["declared_arg_bytes"] == 10
    assert doc["parser_reference"]["facts"]["declared_arg_bytes"] == 2
    assert all(a["callee_cleanup_match"] for a in doc["parser_reference"]["arity_per_site"])
    assert not any(s[k]["zero_skew"]["arity"]["callee_cleanup_match"] for k in s)
    reads_c = {r["disp"] for r in s[0x19C3]["zero_skew"]["arity"]["args_read_beyond_pushed"]}
    reads_b = {r["disp"] for r in s[0x19DA]["zero_skew"]["arity"]["args_read_beyond_pushed"]}
    assert {8, 10} <= reads_c and {10, 12, 14} <= reads_b
    sweep = {(k["skew"], k["target"]) for k in s[0x19C3]["skew_sweep"]}
    assert (5, 0x9379) in sweep and (0, 0x92C3) in sweep
