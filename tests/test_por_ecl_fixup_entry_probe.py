"""Tests for tools/por_ecl_fixup_entry_probe.py (PoR caller/entry path into START 0xA97E; ES at 0xAC7B).

The default suite builds a synthetic START.EXE and GAME.OVR at the retail size and offsets: the same
bytes the named sites check, with nops elsewhere, so the chain's flow is controlled. The synthetic
bytes are not PoR bytes and prove no PoR semantics; they test the probe's logic.

The retail test runs only when OPENUA_POR_INSTALL names a PoR install folder and is skipped
otherwise. It pins what the probe reports for the user-supplied files, and checks that the install
files are unchanged by the run. It does not establish the delta's value.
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
import por_ecl_fixup_entry_probe as p  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

RETAIL = os.environ.get("OPENUA_POR_INSTALL", "")

SIZE_START = 0xFECF          # START.EXE retail size (65231)
SIZE_OVR = 0xE650            # covers the ECL call at 0xE63B


def put(buf: bytearray, off: int, hexs: str) -> None:
    data = bytes.fromhex(hexs)
    buf[off:off + len(data)] = data


def nops(buf: bytearray, lo: int, hi: int) -> None:
    for o in range(lo, hi):
        buf[o] = 0x90


def build_start() -> bytes:
    s = bytearray(SIZE_START)
    s[0:2] = b"MZ"
    struct.pack_into("<H", s, 0x06, 0)           # nreloc = 0
    struct.pack_into("<H", s, 0x08, 0x20)        # cparhdr -> image base 0x200
    struct.pack_into("<H", s, 0x14, 0x12)        # entry IP
    struct.pack_into("<H", s, 0x16, 0x0F72)      # entry CS
    cs0 = 0xF920
    struct.pack_into("<H", s, cs0 + 0x06, 0x05AF)   # copy count
    struct.pack_into("<H", s, cs0 + 0x0C, 0x10BF)   # dst word
    struct.pack_into("<H", s, cs0 + 0x0E, 0x0001)
    # entry sequence (retail bytes at 0xF932..0xF957)
    put(s, 0xF932, "8c c0 05 10 00 0e 1f a3 04 00 03 06 0c 00 8e c0 8b 0e 06 00 8b f9 4f 8b f7 fd f3 a4 "
                   "8b 16 0e 00 50 b8 38 00 50 cb")
    put(s, 0xFA15, "bb 00 00 fa 8e d6 8b e7 fb 2e ff 2f")
    # the stub far call to B (window): 0AF8:0000
    put(s, 0x206, "9a 00 00 f8 0a")
    # loader (0xA97E) after a ret, with ss: mov es,[bx+4]
    put(s, 0xA97D, "c3")
    put(s, 0xA97E, "8b dc 36 8e 47 04 c3")
    # handler (0xA9FC): prologue, les bx,[bp+2], near call H at 0xAA19 and 0xAA2A, retf
    put(s, 0xA9FC, "55 8b ec 50 53")
    nops(s, 0xA9FC + 5, 0xAA0D)
    put(s, 0xAA0D, "c4 5e 02")
    nops(s, 0xAA10, 0xAA19)
    put(s, 0xAA19, "e8 32 00")
    nops(s, 0xAA1C, 0xAA2A)
    put(s, 0xAA2A, "e8 21 00")
    put(s, 0xAA2D, "cb")
    # H (0xAA4E): inc; push es (frame) at 0xAA67; pop es at 0xAAB6; push es x2; callf [0x8504]; ret
    put(s, 0xAA4E, "ff 06 e0 43")
    nops(s, 0xAA52, 0xAA67)
    put(s, 0xAA67, "06")
    nops(s, 0xAA68, 0xAAB6)
    put(s, 0xAAB6, "07")
    nops(s, 0xAAB7, 0xAABE)
    put(s, 0xAABE, "06 06")
    put(s, 0xAAC0, "ff 1e 04 85")
    put(s, 0xAAC4, "c3")
    # install (0xA7C0..): far pointer [0x8504]=0x268, [0x8506]=cs, default [0x43F0]=0x2E5, vector DX=0x2E6
    put(s, 0xA7CB, "c7 06 04 85 68 02")
    put(s, 0xA7D1, "8c 0e 06 85")
    nops(s, 0xA7D5, 0xA7DE)
    put(s, 0xA7DE, "c7 06 f0 43 e5 02")
    put(s, 0xA7E4, "8c 0e f2 43")
    put(s, 0xA7E9, "ba e6 02")
    put(s, 0xA7EE, "b8 3f 25 cd 21")
    put(s, 0xA7F3, "c3")
    # default dispatch callf [0x43F0] at 0xAA40 (inside the previous routine; pattern only)
    put(s, 0xAA40, "ff 1e f0 43")
    # routine B: entry 0xAC76, store at 0xAC7B, ret before it at 0xAC74; pointer 0x4414 at 0xACAD/0xACB3
    put(s, 0xAC74, "c3")
    put(s, 0xAC76, "ba 7c 0c 8e da 8c 06 22 44")
    put(s, 0xAC7F, "c3")
    put(s, 0xACAD, "c7 06 14 44 a9 00")
    put(s, 0xACB3, "8c 0e 16 44 c3")
    return bytes(s)


def build_ovr() -> bytes:
    o = bytearray(SIZE_OVR)
    put(o, 0xE63B, "9a 3f 02 f8 0a")
    return bytes(o)


@pytest.fixture(scope="module")
def fx():
    start = build_start()
    ovr = build_ovr()
    return start, ovr, p.analyze(start, ovr)


# --- named sites and pointers -------------------------------------------------------------------

def test_named_sites_are_all_ok_on_the_fixture(fx):
    start, ovr, r = fx
    bad = [row["name"] for row in r["named_sites"] if not row["ok"]]
    assert bad == []


def test_a_mutated_chain_byte_is_detected():
    start = bytearray(build_start())
    start[p.LOADER] = 0x90                      # 8b dc -> 90 dc
    rows = p.named_sites(bytes(start), build_ovr(), set())
    row = next(x for x in rows if x["name"] == "loader_entry_mov_bx_sp")
    assert row["ok"] is False


def test_pointer_offsets_come_from_the_bytes_not_constants(fx):
    start, ovr, r = fx
    by_id = {e["id"]: e for e in r["pointer_edges"]}
    assert by_id["loader_8504"]["offset_imm"] == 0x0268
    assert by_id["loader_8504"]["window_target"] == 0xA97E
    assert by_id["int3f_vector"]["offset_imm"] == 0x02E6
    assert by_id["int3f_vector"]["window_target"] == 0xA9FC
    assert by_id["default_43F0"]["offset_imm"] == 0x02E5
    assert by_id["dispatch_4414"]["window_target"] == 0xAD1F


def test_contig_target_is_unresolved_for_every_pointer(fx):
    _, _, r = fx
    assert all(e["contig_target"] is None for e in r["pointer_edges"])


def test_residue_law_helper_accepts_a_matching_pair_and_rejects_a_mismatch():
    edges = [{"id": "ok", "window_target": 0x0A920, "offset_imm": 0x0000},
             {"id": "bad", "window_target": 0x0A97E, "offset_imm": 0x0268}]
    rows = p.residue_rows(build_start(), edges)
    by = {row["label"]: row for row in rows}
    assert by["control: entry CS:IP (F72:0012)"]["consistent"] is True
    assert by["ok"]["consistent"] is True
    assert by["bad"]["consistent"] is False


def test_residue_law_is_inconsistent_for_the_chain_on_the_fixture(fx):
    _, _, r = fx
    assert r["verdict"]["residue_law_consistent_for_chain"] is False


# --- edges, closures, reachability -----------------------------------------------------------------

def test_near_calls_into_h_are_found_at_both_sites(fx):
    _, _, r = fx
    srcs = sorted(x["at"] for x in r["edges"]["targets"]["H_entry"]["near_decoded"])
    assert srcs == [0xAA19, 0xAA2A]


def test_no_byte_calls_the_loader_directly(fx):
    _, _, r = fx
    t = r["edges"]["targets"]["loader"]
    assert t["near_decoded"] == [] and t["far_literal_contig"] == [] and t["far_literal_window"] == []


def test_far_literal_contig_and_window_are_different_files_for_the_stub(fx):
    _, _, r = fx
    row = r["edges"]["targets"]["B_entry"]["far_literal_window"][0]
    assert row["at"] == 0x206
    assert row["contig_file"] == 0xB180          # 0x200 + 0xAF80 + 0
    assert row["window_file"] == 0xAC76          # quoted window origin of 131C + 0


def test_loader_is_reached_from_the_handler_only_under_the_window_model(fx):
    _, _, r = fx
    assert r["verdict"]["loader_reached_from_handler_under_WINDOW_quoted"] is True
    assert r["verdict"]["loader_reached_from_handler_under_CONTIG"] is False


def test_contig_closure_names_the_h_callf_as_not_followed(fx):
    start, _, r = fx
    c = next(x for x in r["closures"] if x["name"] == "int3f_handler" and x["model"] == "CONTIG")
    assert c["loader_in"] is False
    extra = p.model_extra(start, p.pointer_edges(start), "CONTIG")
    clo = p.closure(start, p.HANDLER, None, extra)
    assert p.H_CALLF in clo["indirect_not_followed"]
    assert p.LOADER not in clo["visited_offsets"]


def test_window_closure_follows_the_named_callf_to_the_loader(fx):
    start, _, _ = fx
    extra = p.model_extra(start, p.pointer_edges(start), "WINDOW")
    clo = p.closure(start, p.HANDLER, None, extra)
    assert p.LOADER in clo["visited_offsets"]
    assert p.H_CALLF in clo["followed_named_edges"]


def test_b_entry_edge_source_is_the_uncalled_stub(fx):
    _, _, r = fx
    v = r["verdict"]
    assert v["b_entry_edge_sources"] == [0x206]
    assert v["b_entry_edge_sources_closed_from_roots"] is False
    assert v["stub_206_has_byte_caller"] is False


def test_install_store_is_not_reached_from_the_roots(fx):
    _, _, r = fx
    assert r["verdict"]["install_store_reached_from_roots"] is False


# --- ES --------------------------------------------------------------------------------------------

def test_no_es_write_between_routine_b_entry_and_the_store(fx):
    start, _, r = fx
    assert r["es"]["es_writes_between_entry_and_store"] == []
    assert r["verdict"]["es_at_store_equals_es_at_routine_entry"] is True


def test_es_write_detection_sees_a_mov_es_ax_in_the_window():
    s = bytearray(build_start())
    s[0xAC79:0xAC7B] = bytes.fromhex("8e c0")   # mov es, ax replaces mov ds, dx
    writes = p.es_writes(bytes(s), p.B_ENTRY, p.B_STORE)
    assert [w["at"] for w in writes] == [0xAC79]


def test_loader_es_argument_is_sourced_from_the_interrupt_frame(fx):
    _, _, r = fx
    arg = r["es"]["loader_arg"]
    assert arg["pushed_es_at"] == [p.H_PUSH_ES_ARG, p.H_PUSH_ES_ARG + 1]
    assert "INT 3Fh frame CS" in arg["es_at_H_entry_source"]


def test_psp_candidate_is_a_hypothesis_never_promoted():
    c = p.psp_candidate()
    assert c["status"] == "hypothesis-only"
    assert c["promoted"] is False


def test_copy_es_after_the_entry_is_d_not_psp(fx):
    _, _, r = fx
    assert "D = L + [CS0+0x0C]" in r["es"]["copy_es"]["after_copy_es_is"]


# --- verdict discipline ------------------------------------------------------------------------------

def test_verdict_never_establishes_the_delta_or_es_or_loader_callers(fx):
    _, _, r = fx
    v = r["verdict"]
    assert v["delta_value_established"] is False
    assert v["es_at_b_store_established"] is False
    assert v["es_value_established"] is False
    assert v["loader_callers_established"] is False
    assert v["loader_target_established_by_bytes"] is False


def test_the_sole_ds_direct_store_is_b_store_on_the_fixture(fx):
    _, _, r = fx
    assert r["verdict"]["b_store_is_sole_ds_direct_store_4422"] is True
    assert [s["at"] for s in r["delta_store_writers"]] == [p.B_STORE]


def test_mappings_empty_and_no_events_in_the_document(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "GAME.OVR").write_bytes(build_ovr())
    (install / "START.EXE").write_bytes(build_start())
    doc, code = p.probe(install, tmp_path / "out", allow_unpinned=True)
    assert doc["playable"] is False
    assert doc["mappings"] == []
    assert "events" not in doc
    assert code == 1


def test_probe_output_is_deterministic_and_path_free(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "GAME.OVR").write_bytes(build_ovr())
    (install / "START.EXE").write_bytes(build_start())
    p.probe(install, tmp_path / "a", allow_unpinned=True)
    p.probe(install, tmp_path / "b", allow_unpinned=True)
    a = (tmp_path / "a" / "por_ecl_fixup_entry_probe.json").read_text(encoding="utf-8")
    b = (tmp_path / "b" / "por_ecl_fixup_entry_probe.json").read_text(encoding="utf-8")
    assert a == b
    assert str(tmp_path) not in a
    assert str(install) not in a


# --- refusals ------------------------------------------------------------------------------------------

def test_pinned_refusal_for_unpinned_install(tmp_path):
    (tmp_path / "GAME.OVR").write_bytes(b"x" * 10)
    (tmp_path / "START.EXE").write_bytes(b"MZ" + b"\x00" * 10)
    with pytest.raises(PorSourceError):
        p.probe(tmp_path, tmp_path / "out")


def test_missing_file_is_refused(tmp_path):
    with pytest.raises(PorSourceError):
        p.probe(tmp_path, tmp_path / "out")


def test_main_refuses_output_inside_install(tmp_path):
    (tmp_path / "GAME.OVR").write_bytes(b"x")
    (tmp_path / "START.EXE").write_bytes(b"MZ")
    assert p.main(["--install", str(tmp_path), "-o", str(tmp_path / "inside")]) == 2


# --- retail-gated ---------------------------------------------------------------------------------------

def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_entry_probe_pins_observed_chain_and_leaves_install_unchanged(tmp_path):
    install = Path(RETAIL)
    before = {n: (_sha(install / n), (install / n).stat().st_mtime_ns) for n in ("START.EXE", "GAME.OVR")}
    out = tmp_path / "out"
    doc, code = p.probe(install, out)
    after = {n: (_sha(install / n), (install / n).stat().st_mtime_ns) for n in ("START.EXE", "GAME.OVR")}
    assert before == after, "the install files must be unchanged by the probe"
    assert doc["playable"] is False and doc["mappings"] == []
    assert doc["source"]["all_pins_match"] is True
    assert all(r["ok"] for r in doc["named_sites"])
    v = doc["verdict"]
    assert v["b_store_is_sole_ds_direct_store_4422"] is True
    assert v["loader_reached_from_handler_under_CONTIG"] is False
    assert v["loader_reached_from_handler_under_WINDOW_quoted"] is True
    assert v["residue_law_consistent_for_chain"] is False
    assert v["b_entry_edge_sources"] == [0x206]
    assert v["stub_206_has_byte_caller"] is False
    assert v["install_store_reached_from_roots"] is False
    assert v["es_at_b_store_established"] is False
    assert v["delta_value_established"] is False
    assert doc["entry"]["relocation_lists_stub_206_seg_field"] is True
    assert code == 1
    written = json.loads((out / "por_ecl_fixup_entry_probe.json").read_text(encoding="utf-8"))
    assert written["playable"] is False and written["schema"] == p.SCHEMA
