"""Tests for tools/por_ecl_base_probe.py (Pool of Radiance ECL buffer-origin probe).

Synthetic tests run always: the arithmetic (vbase from an origin shift, 16-bit wrap),
the GoldBox formula's equivalence to vbase 0x98FE (and the falsification of +0, -2 and
+2 as alternatives), the CoK 0x7FFE shift, the refusal path and the NOP falsifier on a
synthetic GAME.OVR.

The retail tests run only when OPENUA_POR_INSTALL names a PoR POOLRAD folder and are
skipped otherwise. They check the byte chain at GAME.OVR:0x03EB7..0x03EE2 and the far
call at 0x0E637..0x0E643 (AX=0x1E00 pushed at 0x0E63A), the NOP falsifier, and that no
base is promoted. The
optional header-pointer check needs OPENUA_POR_ECL_DAX as well. Nothing is written
under the install; outputs go to tmp_path.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_base_probe as P  # noqa: E402

INSTALL = os.environ.get("OPENUA_POR_INSTALL", "")
DAX = os.environ.get("OPENUA_POR_ECL_DAX", "")
RETAIL = pytest.mark.skipif(not INSTALL, reason="set OPENUA_POR_INSTALL to the POOLRAD folder")


def gold_formula(v: int) -> int:
    """GoldBox pool doc: file_offset = ((vaddr + 0x6700) & 0xffff) + 2 (a PoR-specific Greybox claim)."""
    return ((v + 0x6700) & 0xFFFF) + 2


# --- synthetic arithmetic ---------------------------------------------------

def test_vbase_from_origin_shift():
    assert P.vbase_for_origin(0) == 0x9900
    assert P.vbase_for_origin(-2) == 0x98FE
    assert P.vbase_for_origin(2) == 0x9902


def test_origin_roundtrip():
    for s in (-2, 0, 2, -6402):
        assert P.origin_for_vbase(P.vbase_for_origin(s)) == s
    assert P.origin_for_vbase(0x98FE) == -2
    assert P.origin_for_vbase(0x9900) == 0


def test_cok_base_needs_non_prefix_shift():
    s = P.origin_for_vbase(P.COK_VBASE)
    assert s == -6402
    assert s not in (-2, 0, 2)


def test_block_offset_wraps_below_base():
    # GoldBox's own worked examples, as vbase 0x98FE arithmetic
    assert P.block_offset(0x9971, 0x98FE) == 0x73
    assert P.block_offset(0x0201, 0x98FE) == 0x6903
    # a target below the base wraps to a large offset (out of a 7679-byte block)
    assert P.block_offset(0x98F0, 0x98FE) == 0xFFF2
    assert P.block_offset(0x98FE, 0x98FE) == 0


def test_goldbox_formula_is_vbase_98fe_mod_65536():
    for v in range(0x10000):
        assert gold_formula(v) & 0xFFFF == P.block_offset(v, 0x98FE)


def test_plus0_and_minus2_and_plus2_are_falsified_by_goldbox_formula():
    # The GoldBox formula must differ from each alternative base (mod 65536) at every vaddr.
    for alt in (0x9900, 0x98FC, 0x9902):
        assert all(gold_formula(v) & 0xFFFF != P.block_offset(v, alt) for v in range(0x10000))


# --- synthetic refusal and falsifier ----------------------------------------

def test_refuses_missing_install(tmp_path):
    install = tmp_path / "empty"
    install.mkdir()
    code = P.main(["--install", str(install), "-o", str(tmp_path / "out")])
    assert code == 2


def test_refuses_output_inside_install(tmp_path):
    install = tmp_path / "inst"
    install.mkdir()
    code = P.main(["--install", str(install), "-o", str(install / "out")])
    assert code == 2


def test_nop_falsifier_detected_on_synthetic_bytes():
    ovr = bytearray(0x10000)
    for name, off, hx, _ in P.CHAIN + P.LITERALS:
        ovr[off:off + len(hx.split())] = bytes.fromhex(hx)
    rows = P.chain_checks(bytes(ovr), set())
    assert all(r["match"] for r in rows)
    ovr[0x03EBD:0x03EC0] = b"\x90\x90\x90"
    rows = P.chain_checks(bytes(ovr), set())
    assert [r["name"] for r in rows if not r["match"]] == ["ip-store"]


def test_push_ax_check_at_0e63a():
    # The caller pushes AX (0x50) between "mov ax,0x1e00" and the far call.
    names = [name for name, _off, _hx, _text in P.CHAIN]
    assert names.index("far-arg-ax") < names.index("far-arg-push") < names.index("far-call")
    off = {name: off for name, off, _hx, _text in P.CHAIN}
    assert off["far-arg-push"] == 0x0E63A
    assert off["far-call"] == off["far-arg-push"] + 1
    assert off["far-arg-ax"] + 3 == off["far-arg-push"]
    push = [hx for name, _off, hx, _text in P.CHAIN if name == "far-arg-push"]
    assert push == ["50"]


def test_push_mismatch_is_detected_on_synthetic_bytes():
    ovr = bytearray(0x10000)
    for name, off, hx, _ in P.CHAIN + P.LITERALS:
        ovr[off:off + len(hx.split())] = bytes.fromhex(hx)
    ovr[0x0E63A] = 0x90  # replace push ax with nop
    rows = P.chain_checks(bytes(ovr), set())
    assert [r["name"] for r in rows if not r["match"]] == ["far-arg-push"]


def _synthetic_full_chain() -> bytearray:
    ovr = bytearray(0x10000)
    for name, off, hx, _ in P.CHAIN + P.LITERALS:
        ovr[off:off + len(hx.split())] = bytes.fromhex(hx)
    return ovr


def test_probe_schema_on_synthetic_install(tmp_path, monkeypatch):
    # Stand-in for the pinned GAME.OVR, so the output schema can be checked without the retail file.
    ovr = bytes(_synthetic_full_chain())
    install = tmp_path / "inst"
    install.mkdir()
    monkeypatch.setattr(P.C, "read_pinned", lambda _install, _name: ovr)
    monkeypatch.setattr(P.X, "reach_closure", lambda _ovr, _seeds: (set(), {}))
    doc, code = P.probe(install, tmp_path / "out", None)
    assert code == 0
    assert doc["schema"] == P.SCHEMA
    assert doc["version"] == 2
    assert doc["playable"] is False
    assert doc["base_promoted"] is False
    assert "alloc_bytes" not in doc
    assert doc["far_call"]["ax_pushed"] == "0x1E00"
    assert doc["far_call"]["target"] == "0x0AF8:0x023F"
    assert doc["far_call"]["target_behaviour"] == "not established"
    names = {r["name"]: r for r in doc["byte_checks"]}
    assert names["far-arg-push"]["offset"] == "0x0e63a"
    assert names["far-arg-push"]["actual"] == "50"
    assert names["far-call"]["offset"] == "0x0e63b"
    text = " ".join(doc["not_established"])
    assert "0x0AF8:0x023F" in text and "allocates" in text
    assert "alloc" not in " ".join(doc["established"]).lower()


# --- retail ------------------------------------------------------------------

@RETAIL
def test_retail_byte_chain_and_no_promotion(tmp_path):
    doc, code = P.probe(Path(INSTALL), tmp_path / "out", Path(DAX) if DAX else None)
    assert code == 0
    assert doc["byte_checks_all_match"] is True
    assert doc["base_promoted"] is False
    assert doc["playable"] is False
    assert doc["mutation_falsifier"]["detected"] is True
    names = {r["name"]: r for r in doc["byte_checks"]}
    assert names["fetch-byte"]["offset"] == "0x03ee2"
    assert names["far-store-off"]["offset"] == "0x0e640"
    assert names["far-store-off"]["actual"] == "a3 de 49"
    assert names["far-arg-ax"]["actual"] == "b8 00 1e"
    assert names["far-arg-push"]["offset"] == "0x0e63a"
    assert names["far-arg-push"]["actual"] == "50"
    assert names["literal-index-b"]["actual"] == "c7 06 ed 49 00 99"


@RETAIL
def test_retail_chain_is_not_in_static_closure_for_far_call(tmp_path):
    doc, _ = P.probe(Path(INSTALL), tmp_path / "out", None)
    names = {r["name"]: r for r in doc["byte_checks"]}
    # the fetch is reached from the parser seeds; the loader/literal stores are not
    assert names["fetch-byte"]["reached"] is True
    assert names["far-store-off"]["reached"] is False
    assert names["literal-index-b"]["reached"] is False


@pytest.mark.skipif(not (INSTALL and DAX), reason="set OPENUA_POR_INSTALL and OPENUA_POR_ECL_DAX")
def test_retail_header_pointers_discriminate_origin(tmp_path):
    doc, _ = P.probe(Path(INSTALL), tmp_path / "out", Path(DAX))
    by = {c["candidate"]: c for c in doc["header_check"]["by_candidate"]}
    # Structural only: this is pointer-start correlation, not a proof of the origin.
    shift_minus2 = [s["class"] for s in by["two-byte-prefix"]["slots"]]
    shift_zero = [s["class"] for s in by["buffer-start"]["slots"]]
    assert shift_minus2 == ["instruction-start"] * 5
    assert shift_zero[0] == "inside-header"
    assert doc["base_promoted"] is False
