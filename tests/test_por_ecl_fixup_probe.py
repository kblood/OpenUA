"""Tests for tools/por_ecl_fixup_probe.py (PoR overlay fixup applier, GAME.OVR:0x0E63B).

The default suite runs on synthetic START.EXE and GAME.OVR blobs built here: a fixup-shaped
loop with a DS-direct delta source, a join point that must block the delta chain, the entry
copy sequence, a GAME.OVR overlay descriptor with a listed segment word, and a bounded closure.

The retail test runs only when OPENUA_POR_INSTALL names a PoR install folder and is skipped
otherwise. It pins what the probe reports for the user-supplied files; it does not test any
PoR semantics and does not establish the delta's value.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl_fixup_probe as p  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

RETAIL = os.environ.get("OPENUA_POR_INSTALL", "")

HDR = 0x200
ENTRY_CS = 0x0010                      # synthetic entry CS: cs0 = 0x200 + 0x100 = 0x300
CS0 = HDR + ENTRY_CS * 16              # 0x300
ENTRY_F = CS0 + 0x12                   # 0x312
LOOP_BASE = 0x500                      # synthetic loader routine, preceded by ret at 0x4FF
LOADER_LODSW = LOOP_BASE + 0x10        # 0x510
LOADER_ADD = LOOP_BASE + 0x13          # 0x513
LOADER_LOOP = LOOP_BASE + 0x16         # 0x516
LOADER_RETF = LOOP_BASE + 0x18         # 0x518
WRITE_AT = 0x600                       # mov [0x4422], es  (ES store)
READ_AT = 0x604                        # mov es, [0x4422]  (read)


def _mz(size: int) -> bytearray:
    start = bytearray(size)
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x06, 0)            # nreloc = 0
    struct.pack_into("<H", start, 0x08, 0x20)         # cparhdr = 32 -> image base 0x200
    struct.pack_into("<H", start, 0x14, 0x12)         # entry IP
    struct.pack_into("<H", start, 0x16, ENTRY_CS)     # entry CS
    return start


def build_start(size: int = 0x1000, copy_count: int = 0x40, dst: int = 0x0100,
                extra: bytes = b"", extra_at: int = 0) -> bytes:
    """A synthetic START with the entry copy block, the fixup-shaped loader and a DS-store."""
    s = _mz(size)
    entry = bytes.fromhex("8c c0 05 10 00 0e 1f a3 04 00 03 06 0c 00 8e c0 8b 0e 06 00")
    s[ENTRY_F:ENTRY_F + len(entry)] = entry
    struct.pack_into("<H", s, CS0 + 0x06, copy_count)
    struct.pack_into("<H", s, CS0 + 0x0C, dst)
    struct.pack_into("<H", s, CS0 + 0x0E, 1)
    # ret, then the loader: mov di,[4422]; add di,10h; mov ah,3Fh; int 21h; shr cx,1; xor si,si;
    # cld; lodsw; mov bx,ax; add es:[bx],di; loop lodsw; retf 2
    s[LOOP_BASE - 1] = 0xC3
    loader = bytes.fromhex("8b 3e 22 44 83 c7 10 b4 3f cd 21 d1 e9 33 f6 fc ad 8b d8 26 01 3f e2 f8 ca 02 00")
    s[LOOP_BASE:LOOP_BASE + len(loader)] = loader
    s[WRITE_AT - 1] = 0xC3
    s[WRITE_AT:WRITE_AT + 4] = bytes.fromhex("8c 06 22 44")        # mov [0x4422], es
    s[READ_AT:READ_AT + 4] = bytes.fromhex("8e 06 22 44")          # mov es, [0x4422]
    if extra:
        s[extra_at:extra_at + len(extra)] = extra
    return bytes(s)


def build_ovr(list_seg: bool = True) -> bytes:
    """A GAME.OVR with an FBOV header, one overlay (fileofs 0x100, codesz 0x80, fixupsz 4)."""
    ovr = bytearray(0x200)
    ovr[0:4] = b"FBOV"
    fo, codesz = 0x100, 0x80
    ovr[fo + 0x68:fo + 0x6D] = bytes.fromhex("9a 3f 02 f8 0a")      # the ECL call at rel 0x68
    table = fo + codesz
    words = [0x20, 0x6B] if list_seg else [0x20, 0x69]
    struct.pack_into("<2H", ovr, table, *words)
    return bytes(ovr)


def build_start_with_descriptor(start: bytes) -> bytes:
    """Place an overlay descriptor (CD 3F header, one stub) at 0x400 so scan_groups finds it."""
    s = bytearray(start)
    d = 0x400
    s[d:d + 4] = b"\xcd\x3f\x00\x00"
    struct.pack_into("<IHHH", s, d + 4, 0x100, 0x80, 4, 1)
    s[d + 0x16:d + 0x1B] = b"\xcd\x3f\x10\x00\x00"
    return bytes(s)


SYN_CALL = 0x168                       # synthetic ECL call site in build_ovr()


def _sweep(data: bytes) -> list[dec.Insn]:
    return p.linear_sweep(data, 0x200, len(data))


# --- fixup-apply shape and delta chain ---------------------------------------------------------

def test_fixup_loop_found_with_ds_direct_delta_chain():
    start = build_start()
    sweep = _sweep(start)
    sites = p.fixup_apply_sites(sweep)
    assert len(sites) == 1
    site = sites[0]
    assert (site["lodsw"], site["add"], site["loop"]) == (LOADER_LODSW, LOADER_ADD, LOADER_LOOP)
    assert site["ptr_reg"] == "bx" and site["delta_reg"] == "di"
    chain = p.delta_chain(sweep, site["add"], p.REG16.index("di"), p.branch_sources(sweep),
                          loop_span=(site["lodsw"], site["loop"]))
    assert chain["status"] == "resolved-to-memory"
    assert [s["kind"] for s in chain["steps"]] == ["add-imm", "mem"]
    assert chain["steps"][0]["imm"] == 0x10
    assert chain["steps"][1]["disp"] == 0x4422
    assert chain["crossed_int"], "the DOS reads between the source and the loop are listed"


def test_join_point_from_outside_the_loop_blocks_the_chain():
    # A jz at 0x4F0 (before the ret) that targets the lodsw from outside the loop body.
    base = build_start()
    s = bytearray(base)
    assert LOADER_LODSW - (0x4F0 + 2) <= 0x7F
    s[0x4F0:0x4F2] = bytes([0x74, (LOADER_LODSW - (0x4F0 + 2)) & 0xFF])
    sweep = _sweep(bytes(s))
    site = p.fixup_apply_sites(sweep)[0]
    chain = p.delta_chain(sweep, site["add"], p.REG16.index("di"), p.branch_sources(sweep),
                          loop_span=(site["lodsw"], site["loop"]))
    assert chain["status"] == "unresolved"
    assert "join point" in chain["reason"]


def test_unrelated_word_loop_is_not_a_fixup_site():
    # lodsw without a ptr move into bx/di, and an add with no ES prefix: neither shape matches.
    s = bytearray(build_start())
    s[LOADER_ADD:LOADER_ADD + 3] = bytes.fromhex("01 3f 90")        # add [bx],di (no ES prefix)
    assert p.fixup_apply_sites(_sweep(bytes(s))) == []


def test_writers_and_readers_classify_by_opcode():
    start = build_start()
    sweep = _sweep(start)
    wr = p.writers_and_readers(sweep, 0x4422)
    assert [r["at"] for r in wr["stores"]] == [WRITE_AT]
    reads = [r["at"] for r in wr["reads"]]
    assert READ_AT in reads and LOADER_LOOP not in reads


def test_es_source_unresolved_after_a_return():
    sweep = _sweep(build_start())
    es = p.es_source_at(sweep, WRITE_AT, p.branch_sources(sweep))
    assert es["status"] == "unresolved"
    assert "control-flow boundary" in es["reason"] or "join" in es["reason"]


def test_es_source_resolved_when_written_in_straight_line_code():
    s = bytearray(build_start())
    s[WRITE_AT - 1] = 0x90                                          # nop replaces the ret
    s[WRITE_AT - 3:WRITE_AT - 1] = bytes.fromhex("8e c0")           # mov es, ax before the store
    sweep = _sweep(bytes(s))
    es = p.es_source_at(sweep, WRITE_AT, p.branch_sources(sweep))
    assert es["status"] == "resolved-in-routine"


# --- entry copy and overlay facts --------------------------------------------------------------

def test_entry_facts_copy_block_and_dst_formula():
    start = build_start(copy_count=0x40, dst=0x0100)
    e = p.entry_facts(start)
    assert e["entry_sequence_ok"] is True
    assert e["copy_count_bytes"] == 0x40
    assert e["copy_block_file"] == [CS0, CS0 + 0x40]
    assert e["copy_dst_word_CS0C"] == 0x0100
    assert e["copy_dst_if_load_quoted"] == (0x0824 + 0x0100) & 0xFFFF
    assert e["copy_entry_file"] == CS0 + 0x38
    assert e["nreloc"] == 0


def test_overlay_facts_seg_word_listed_and_off_word_not():
    ovr = build_ovr(list_seg=True)
    start = build_start_with_descriptor(build_start())
    f = p.overlay_facts(ovr, start, at=SYN_CALL)
    assert f["call_bytes_match"] is True
    assert f["seg_word"] == 0x0AF8 and f["off_word"] == 0x023F
    assert f["seg_word_listed"] is True
    assert f["off_word_listed"] is False
    assert f["descriptor"]["fixup_count"] == 2
    assert f["table_descents"] == 0


def test_overlay_facts_refuses_to_claim_listing_when_absent():
    ovr = build_ovr(list_seg=False)
    f = p.overlay_facts(ovr, build_start_with_descriptor(build_start()), at=SYN_CALL)
    assert f["seg_word_listed"] is False


# --- closure and window helpers ----------------------------------------------------------------

def test_closure_follows_near_flow_and_counts_far_and_indirect():
    # 0: call near +1 ; 3: jmp far (ea) ; 8: ff 27 (jmp [bx], indirect) ; ... ret at the end
    blob = bytearray(0x40)
    blob[0:3] = bytes([0xE8, 0x01, 0x00])        # call 0x4 (near)
    blob[3] = 0xC3                               # ret (callee's return path is not the start)
    blob[4:6] = bytes([0x74, 0x01])              # jz 0x7
    blob[6] = 0xC3                               # ret
    blob[7:12] = bytes.fromhex("9a 00 00 00 00")  # call far: recorded, callee not followed
    blob[12:14] = bytes([0xFF, 0x27])            # jmp [bx]: indirect, recorded
    r = p.closure(bytes(blob), [{"name": "t", "file": 0, "block": (0, len(blob))}])["closures"][0]
    assert {0, 3, 4, 6, 7, 12} <= set(r["visited_offsets"])
    assert [f["at"] for f in r["far_transfers_not_followed"]] == [7]
    assert [i["at"] for i in r["indirect_not_followed"]] == [12]
    assert r["stop_reason"] == "exhausted"


def test_closure_block_limit_is_reported_as_out_of_block():
    blob = bytes([0xE9, 0x10, 0x00]) + bytes(0x20)          # jmp far beyond the block
    r = p.closure(blob, [{"name": "t", "file": 0, "block": (0, 0x3)}])["closures"][0]
    assert r["out_of_block_targets"]


def test_window_literal_reproduces_routine_b_ecl_literal():
    lit = p.window_literal(0xAC76, 0x131C, 0x0824, 0xAC76 + 0x023F)
    assert (lit["seg"], lit["off"]) == (0x0AF8, 0x023F)


def test_far_literal_hits_is_byte_only():
    data = bytes([0x00, 0x9A, 0x3F, 0x02, 0xF8, 0x0A, 0x00])
    assert p.far_literal_hits(data, 0x0AF8, 0x023F) == [1]


# --- verdict discipline and refusals -------------------------------------------------------------

def test_analyze_never_establishes_the_delta_value():
    ovr = build_ovr(list_seg=True)
    start = build_start_with_descriptor(build_start())
    r = p.analyze(ovr, start, at=SYN_CALL)
    assert r["verdict"]["delta_value_established"] is False
    assert r["verdict"]["seg_word_listed_in_overlay_fixup_table"] is True
    for c in r["verdict"]["formula_candidates"]:
        assert "conditional_on" in c and c["status"].startswith("bytes-level")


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


# --- retail-gated ----------------------------------------------------------------------------------

@pytest.mark.skipif(not RETAIL, reason="retail test needs OPENUA_POR_INSTALL (read-only PoR install)")
def test_retail_fixup_probe_pins_observed_structure(tmp_path):
    install = Path(RETAIL)
    out = tmp_path / "out"
    doc, code = p.probe(install, out)
    assert doc["playable"] is False
    assert doc["source"]["all_pins_match"] is True
    assert doc["overlay"]["seg_word_listed"] is True
    assert doc["overlay"]["off_word_listed"] is False
    assert doc["overlay"]["seg_word"] == 0x0AF8
    site = next(s for s in doc["fixup_apply_sites"] if s["lodsw"] == 0xA9E8)
    assert site["add"] == 0xA9EB and site["loop"] == 0xA9EE
    assert site["delta_chain"]["status"] == "resolved-to-memory"
    assert [st["kind"] for st in site["delta_chain"]["steps"]] == ["add-imm", "mem"]
    assert site["delta_chain"]["steps"][1]["disp"] == 0x4422
    assert [w["at"] for w in doc["loader_words"]["0x4422"]["stores"]] == [0xAC7B]
    assert doc["es_at_delta_store"]["es_source"]["status"] == "unresolved"
    assert doc["verdict"]["delta_value_established"] is False
    assert doc["loader_literal_check"]["hits_start"] == []
    assert doc["loader_literal_check"]["hits_gameovr"] == []
    assert doc["ecl_literal_vs_window_b"]["agrees"] is True
    assert code == 1
    written = json.loads((out / "por_ecl_fixup_probe.json").read_text(encoding="utf-8"))
    assert written["playable"] is False and written["schema"] == p.SCHEMA
