"""Tests for tools/por_ecl_length_xref.py (Pool of Radiance ECL 0x80 length column xref).

Synthetic tests run always: operand classification, the reached/unreached split,
call closure, far-call honesty, false-positive resistance (a column address inside
an immediate, a displacement off by one, an unreached island), refusal paths and
the falsification of a writer by an in-memory NOP.

The retail tests run only when OPENUA_POR_INSTALL names a PoR POOLRAD folder and
are skipped otherwise. They check the one reached store to the length column
(GAME.OVR:0x07526) and the stream chain that feeds it, and they mutate in-memory
copies to show that removing the store removes the writer. Nothing is written
under the install; outputs go to tmp_path.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_length_xref as x  # noqa: E402
import por_ecl_codec_static as c  # noqa: E402
import por_loadpieces_handler as H  # noqa: E402
from por_convert import PorSourceError, validate_output_dir  # noqa: E402

INSTALL = os.environ.get("OPENUA_POR_INSTALL", "")
RETAIL = pytest.mark.skipif(not INSTALL, reason="set OPENUA_POR_INSTALL to the POOLRAD folder")
REPO = Path(__file__).resolve().parents[1]

LEN = "len-column"
STORE_OFF = 0x07526
CHAIN_START = 0x0750F
CHAIN_BYTES = bytes.fromhex("a1ed49" "4040" "c43ede49" "03f8" "268a950067"
                            "8a46ff" "30e4" "8bf8" "88958570")


def scan(code: bytes, seeds=(0,)):
    return x.scan(code, seeds, x.TARGETS)


def len_refs(code: bytes, seeds=(0,)):
    return scan(code, seeds)["refs"][LEN]


# --------------------------------------------------------------------------
# Synthetic: access classification
# --------------------------------------------------------------------------

@pytest.mark.parametrize("op,reg,expect", [
    (0x88, 2, ("write", 1)), (0x89, 2, ("write", 2)),
    (0x8A, 0, ("read", 1)), (0x8B, 0, ("read", 2)),
    (0x80, 7, ("read", 1)), (0x80, 0, ("rmw", 1)), (0x83, 0, ("rmw", 2)),
    (0x3A, 0, ("read", 1)), (0x00, 0, ("rmw", 1)),
    (0x8D, 0, ("address", None)), (0xFE, 0, ("rmw", 1)),
    (0xFF, 6, ("read", 2)), (0xFF, 0, ("rmw", 2)),
    (0xF6, 2, ("rmw", 1)), (0xF7, 4, ("read", 2)),
    (0xC6, 0, ("write", 1)), (0xC4, 0, ("read", 4)), (0xD8, 0, ("unknown", None)),
])
def test_access_table(op, reg, expect):
    assert x.mem_access(op, reg) == expect


def test_indexed_store_is_a_ds_write_with_source_dl():
    rows = len_refs(bytes([0x88, 0x95, 0x85, 0x70, 0xC3]))
    assert len(rows) == 1
    r = rows[0]
    assert (r["kind"], r["base"], r["seg"], r["rw"], r["width"], r["src"]) == \
        ("indexed", "di", "ds", "write", 1, "dl")
    assert r["offset"] == 0 and r["reached"] is True and r["mnemonic"] == "mov"


def test_direct_absolute_store_is_recognised():
    rows = len_refs(bytes([0xC6, 0x06, 0x85, 0x70, 0x05, 0xC3]))
    assert len(rows) == 1
    assert (rows[0]["kind"], rows[0]["base"], rows[0]["rw"], rows[0]["src"]) == \
        ("direct", "direct", "write", "imm 0x5")


def test_moffs_store_is_recognised():
    rows = len_refs(bytes([0xA2, 0x85, 0x70, 0xC3]))
    assert len(rows) == 1
    assert (rows[0]["kind"], rows[0]["rw"], rows[0]["src"], rows[0]["width"]) == \
        ("moffs", "write", "AL", 1)


def test_base_bx_load_is_a_read():
    rows = len_refs(bytes([0x8B, 0x87, 0x85, 0x70, 0xC3]))
    assert (rows[0]["base"], rows[0]["rw"], rows[0]["width"]) == ("bx", "read", 2)


def test_lea_is_address_materialisation_not_access():
    rows = len_refs(bytes([0x8D, 0x85, 0x85, 0x70, 0xC3]))
    assert rows[0]["rw"] == "address" and rows[0]["width"] is None


def test_immediate_column_address_is_a_candidate_pointer():
    rows = len_refs(bytes([0xBA, 0x85, 0x70, 0xC3]))       # mov dx,0x7085
    assert [r["kind"] for r in rows] == ["imm"] and rows[0]["rw"] == "materialize"


def test_bp_based_operand_is_ss_not_the_column():
    code = bytes([0x88, 0x96, 0x85, 0x70, 0xC3])            # mov [bp+0x7085],dl
    res = scan(code)
    assert res["refs"][LEN][0]["seg"] == "ss"
    assert res["writers_ds"][LEN] == []


def test_segment_override_is_reported_not_claimed_as_ds():
    res = scan(bytes([0x26, 0x88, 0x95, 0x85, 0x70, 0xC3]))  # es: mov [di+0x7085],dl
    assert res["refs"][LEN][0]["seg"] == "es" and res["refs"][LEN][0]["reached"] is True
    # Offset 1 decodes the same bytes without the prefix, but it sits inside the
    # prefixed instruction, so it is an unreached superset candidate, not code.
    assert [r for r in res["writers_ds"][LEN] if r["reached"]] == []
    assert [(r["offset"], r["reached"]) for r in res["writers_ds"][LEN]] == [(1, False)]


# --------------------------------------------------------------------------
# Synthetic: false-positive resistance
# --------------------------------------------------------------------------

def test_displacement_off_by_one_is_not_matched():
    assert len_refs(bytes([0x88, 0x95, 0x84, 0x70, 0xC3])) == []
    assert len_refs(bytes([0x88, 0x95, 0x86, 0x70, 0xC3])) == []


def test_column_bytes_inside_an_immediate_are_one_immediate_only():
    # mov ax,0x7085 ; ret. The 85 70 bytes are an immediate, not an operand.
    rows = len_refs(bytes([0xB8, 0x85, 0x70, 0xC3]))
    assert [r["kind"] for r in rows] == ["imm"]
    assert rows[0]["offset"] == 0


def test_unreached_island_is_recorded_but_not_reached():
    code = bytes([0xC3]) + bytes([0x88, 0x95, 0x85, 0x70, 0xC3])
    rows = len_refs(code)
    assert [(r["offset"], r["reached"]) for r in rows] == [(1, False)]


def test_near_call_closure_reaches_the_callee():
    # call +1 (target 4) ; ret ; pad ; store ; ret
    code = bytes([0xE8, 0x01, 0x00, 0xC3, 0x88, 0x95, 0x85, 0x70, 0xC3])
    rows = len_refs(code)
    assert [(r["offset"], r["reached"]) for r in rows] == [(4, True)]


def test_far_call_is_not_followed_and_closure_is_not_claimed():
    # far call with no image at its target ; ret ; unreached store
    code = bytes([0x9A, 0x00, 0x00, 0x00, 0x00, 0xC3, 0x88, 0x95, 0x85, 0x70, 0xC3])
    res = scan(code)
    assert [(r["offset"], r["reached"]) for r in res["refs"][LEN]] == [(6, False)]
    assert res["closure"]["far_calls_in_walks"] == 1
    assert res["closure"]["closed_under_near_and_no_far"] is False


def test_undecodable_offsets_are_counted_not_hidden():
    res = scan(bytes([0x0F, 0x00, 0xC3]))
    assert res["scan"]["undecodable"].get("unsupported-opcode-0x0f", 0) >= 1
    assert res["scan"]["offsets"] == 3


def test_scan_covers_every_offset_as_a_candidate():
    res = scan(bytes([0xC3, 0xC3, 0xC3]))
    assert res["scan"]["offsets"] == 3
    assert res["scan"]["decodable"] == 3


# --------------------------------------------------------------------------
# Synthetic: falsification of a writer
# --------------------------------------------------------------------------

def test_nop_over_the_store_removes_the_writer():
    code = bytes([0x88, 0x95, 0x85, 0x70, 0xC3])
    assert [r["offset"] for r in scan(code)["writers_ds"][LEN]] == [0]
    nop = b"\x90" * 4 + b"\xC3"
    assert scan(nop)["writers_ds"][LEN] == []


def test_wrong_displacement_store_is_not_a_writer():
    code = bytes([0x88, 0x95, 0x84, 0x70, 0xC3])            # 0x7084, the byte before
    assert scan(code)["writers_ds"][LEN] == []


# --------------------------------------------------------------------------
# Synthetic: MZ header and refusal paths
# --------------------------------------------------------------------------

def test_exe_image_reads_mz_header_and_entry():
    exe = bytearray(0x40)
    exe[0:2] = b"MZ"
    exe[8:10] = (2).to_bytes(2, "little")           # header paragraphs -> 32 bytes
    exe[0x14:0x16] = (0x10).to_bytes(2, "little")   # IP
    exe[0x16:0x18] = (0x0001).to_bytes(2, "little") # CS
    img, hdr, entry = x.exe_image(bytes(exe))
    assert (hdr, entry, len(img)) == (32, 0x20, 0x40 - 32)


def test_exe_image_refuses_non_mz():
    with pytest.raises(PorSourceError):
        x.exe_image(b"XX" + b"\x00" * 40)


def test_cli_refuses_unpinned_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    (install / "GAME.OVR").write_bytes(b"not pinned")
    (install / "START.EXE").write_bytes(b"not pinned")
    assert x.main(["--install", str(install), "-o", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()


def test_output_inside_repo_but_outside_data_is_refused(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    with pytest.raises(PorSourceError):
        validate_output_dir(src, REPO / "tools" / "xref_should_not_write")


# --------------------------------------------------------------------------
# Retail (gated)
# --------------------------------------------------------------------------

@pytest.fixture(scope="module")
def retail():
    if not INSTALL:
        pytest.skip("set OPENUA_POR_INSTALL to the POOLRAD folder")
    install = Path(INSTALL)
    ovr = c.read_pinned(install, "GAME.OVR")
    exe = c.read_pinned(install, "START.EXE")
    return {"ovr": ovr, "exe": exe, "res": x.analyze(ovr, exe)}


def _reached_offsets(res, name, target=LEN):
    rows = res["files"][name]["refs"][target]
    return sorted(r["offset"] for r in rows if r["reached"])


@RETAIL
def test_retail_pins_match_the_probe(retail):
    assert len(retail["ovr"]) == c.PINNED[c.OVR_NAME][0]
    assert len(retail["exe"]) == c.PINNED[c.EXE_NAME][0]


@RETAIL
def test_retail_single_reached_writer_is_the_stream_store(retail):
    w = retail["res"]["files"]["GAME.OVR"]["writers_ds"][LEN]
    assert [(r["offset"], r["bytes"], r["src"], r["reached"]) for r in w] == \
        [(STORE_OFF, "88 95 85 70", "dl", True)]


@RETAIL
def test_retail_six_column_references_match_the_probe_and_load_sites(retail):
    rows = retail["res"]["files"]["GAME.OVR"]["refs"][LEN]
    assert len(rows) == 6
    assert _reached_offsets(retail["res"], "GAME.OVR") == [0x0269C, 0x07526, 0x07577, 0x075D1]
    unreached = sorted(r["offset"] for r in rows if not r["reached"])
    assert unreached == [0x07615, 0x08E92]


@RETAIL
def test_retail_start_exe_has_no_column_references(retail):
    for name in x.TARGETS:
        assert retail["res"]["files"]["START.EXE"]["refs"][name] == []


@RETAIL
def test_retail_stream_chain_bytes_are_the_bytes_on_disk(retail):
    ovr = retail["ovr"]
    assert ovr[CHAIN_START:CHAIN_START + len(CHAIN_BYTES)] == CHAIN_BYTES


@RETAIL
def test_retail_closure_is_not_claimed_exhaustive(retail):
    cl = retail["res"]["files"]["GAME.OVR"]["closure"]
    assert cl["all_walks_complete"] is True
    assert cl["far_calls_in_walks"] > 0
    assert cl["closed_under_near_and_no_far"] is False


@RETAIL
def test_retail_nop_mutation_removes_the_only_writer(retail):
    ovr = bytearray(retail["ovr"])
    ovr[STORE_OFF:STORE_OFF + 4] = b"\x90" * 4
    res = x.scan(bytes(ovr), x.OVR_SEEDS, x.TARGETS)
    assert res["writers_ds"][LEN] == []


@RETAIL
def test_retail_unreached_direct_store_is_flagged_unreached(retail):
    ovr = bytearray(retail["ovr"])
    starts, _ = x.reach_closure(bytes(ovr), x.OVR_SEEDS)
    covered = set()
    for s in starts:
        covered.update(range(s, s + H.decode(bytes(ovr), s).length))
    # Find 5 consecutive bytes not covered by any reached instruction, in a region
    # the closure does not visit.
    spot = next(o for o in range(0x1000, len(ovr) - 8)
                if all((o + k) not in covered for k in range(5)))
    ovr[spot:spot + 5] = bytes([0xC6, 0x06, 0x85, 0x70, 0x00])
    res = x.scan(bytes(ovr), x.OVR_SEEDS, x.TARGETS)
    new = [r for r in res["refs"][LEN] if r["offset"] == spot]
    assert len(new) == 1 and new[0]["kind"] == "direct" and new[0]["reached"] is False
    assert [r["offset"] for r in res["writers_ds"][LEN] if r["reached"]] == [STORE_OFF]


@RETAIL
def test_retail_output_is_deterministic(retail, tmp_path):
    install = Path(INSTALL)
    a, b = tmp_path / "a", tmp_path / "b"
    assert x.main(["--install", str(install), "-o", str(a)]) == 0
    assert x.main(["--install", str(install), "-o", str(b)]) == 0
    for name in ("por_ecl_length_xref.json", "por_ecl_length_xref_report.md"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
