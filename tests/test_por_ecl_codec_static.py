"""Tests for tools/por_ecl_codec_static.py (Pool of Radiance 0x80 codec, static + executed).

Synthetic tests run always: the reference bit layout, the char map, and the
8086-subset interpreter on hand-encoded instructions. The retail tests run only
when OPENUA_POR_INSTALL names a PoR POOLRAD folder and are skipped otherwise.
They execute GAME.OVR:0x8626 on synthetic payloads and check it against the
reference, and they mutate in-memory copies of the bytes to prove the checks can
fail. Nothing is written under the install; the probe writes to tmp_path.
"""
from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_codec_static as c  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

INSTALL = os.environ.get("OPENUA_POR_INSTALL", "")
RETAIL = pytest.mark.skipif(not INSTALL, reason="set OPENUA_POR_INSTALL to the POOLRAD folder")
REPO = Path(__file__).resolve().parents[1]
CENSUS = REPO / "data" / "work" / "por-ecl-strings" / "retail" / "por_ecl_strings.json"


# --------------------------------------------------------------------------
# Synthetic: reference model
# --------------------------------------------------------------------------

def test_ref_values_three_bytes_give_four_values():
    assert c.ref_values(b"\xff\xff\xff") == [63, 63, 63, 63]
    assert c.ref_values(b"\x04\x00\x00") == [1, 0, 0, 0]
    assert c.ref_values(b"\x05") == [1]
    assert c.ref_values(b"") == []


def test_ref_values_count_is_floor_of_bits_over_six():
    assert len(c.ref_values(b"\x00" * 1)) == 1
    assert len(c.ref_values(b"\x00" * 2)) == 2
    assert len(c.ref_values(b"\x00" * 4)) == 5
    assert len(c.ref_values(b"\x00" * 48)) == 64


def test_char_map_threshold_and_literal_range():
    assert c.char_of(1) == 65            # 'A'
    assert c.char_of(31) == 95           # '_'
    assert c.char_of(32) == 32           # literal space
    assert c.char_of(63) == 63


def test_zero_skip_versus_terminator_on_mid_stream_zero():
    payload = b"\x04\x00\x00\x04\x00\x00"
    vals, chars = c.expected_skip_zero(payload)
    assert vals == [1, 1] and chars == [65, 65]
    assert c.terminator_reading(payload) == [1]


def test_edge_vectors_are_reference_consistent_lengths():
    for v in c.EDGE_VECTORS:
        vals, chars = c.expected_skip_zero(v)
        assert len(chars) == sum(1 for x in c.ref_values(v) if x)


# --------------------------------------------------------------------------
# Synthetic: interpreter on hand-encoded instructions
# --------------------------------------------------------------------------

def _run(code: bytes, n: int) -> c.Cpu:
    cpu = c.Cpu(code)
    cpu.r[c.SP] = 0x8000
    for _ in range(n):
        cpu.step()
    return cpu


def test_mov_al_then_shr_by_one_sets_carry():
    cpu = _run(bytes([0xB0, 0x81, 0xD0, 0xE8]), 2)     # mov al,0x81 ; shr al,1
    assert cpu.get8(c.AX) == 0x40 and cpu.cf == 1 and cpu.zf == 0


def test_shr_by_cl_and_and_mask():
    cpu = _run(bytes([0xB1, 0x02, 0xB0, 0xFF, 0xD2, 0xE8]), 3)  # mov cl,2 ; mov al,ff ; shr al,cl
    assert cpu.get8(c.AX) == 0x3F and cpu.cf == 1
    cpu = _run(bytes([0xB0, 0xC5, 0x24, 0x3F]), 2)               # mov al,0xc5 ; and al,0x3f
    assert cpu.get8(c.AX) == 0x05


def test_cmp_and_conditional_branch():
    # mov al,0x80 ; cmp al,0x80 ; jnz +2 ; mov al,0x11 ; (taken path skipped) ; mov al,0x22
    code = bytes([0xB0, 0x80, 0x3C, 0x80, 0x75, 0x02, 0xB0, 0x11, 0xB0, 0x22])
    cpu = _run(code, 4)            # 2 movs, cmp, jnz (not taken since equal)
    assert cpu.get8(c.AX) == 0x11 and cpu.zf == 1
    assert cpu.length_mismatch == []


def test_unsupported_opcode_is_a_named_fault():
    with pytest.raises(c.Fault):
        _run(bytes([0x0F, 0x00]), 1)


def test_mutate_refuses_a_wrong_site():
    with pytest.raises(PorSourceError):
        c.mutate(b"\x00\x00\x00", 1, b"\x74", b"\x75")


# --------------------------------------------------------------------------
# Retail: the unpacker executed on PoR's own bytes
# --------------------------------------------------------------------------

def _ovr() -> bytes:
    return c.read_pinned(Path(INSTALL), c.OVR_NAME)


def _digest(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


@RETAIL
def test_retail_static_bytes_match():
    rows = c.static_checks(_ovr())
    bad = [r for r in rows if not r["ok"]]
    assert not bad, bad


@RETAIL
def test_retail_edge_vectors_match_reference_and_length():
    ovr = _ovr()
    for v in c.EDGE_VECTORS:
        got = c.run_unpack(ovr, v)
        _, want = c.expected_skip_zero(v)
        assert got["chars"] == want, v.hex()
        assert got["consumed"] == len(v), v.hex()
        assert got["length_mismatch"] == []


@RETAIL
def test_retail_random_vectors_match_reference():
    ovr = _ovr()
    for v in c.make_vectors(300, seed=7):
        got = c.run_unpack(ovr, v)
        vals, want = c.expected_skip_zero(v)
        assert got["values"] == vals and got["chars"] == want, v.hex()
        assert got["consumed"] == len(v)


@RETAIL
def test_retail_mid_stream_zero_is_skipped_not_a_terminator():
    got = c.run_unpack(_ovr(), b"\x04\x00\x00\x04\x00\x00")
    assert got["chars"] == [65, 65]          # PoR: skip value 0
    assert c.terminator_reading(b"\x04\x00\x00\x04\x00\x00") == [1]   # stop-at-0 reading


@RETAIL
@pytest.mark.parametrize("name,off,old,new,what", c.MUTATIONS)
def test_retail_each_mutation_is_detected(name, off, old, new, what):
    ovr = _ovr()
    mut = c.mutate(ovr, off, old, new)
    vecs = c.make_vectors(200, seed=3)
    assert c._mut_detected(ovr, vecs) == 0
    assert c._mut_detected(mut, vecs) > 0, name


@RETAIL
def test_retail_probe_end_to_end_passes_and_leaves_install_unchanged(tmp_path):
    install = Path(INSTALL)
    before = {n: _digest(c.find_file(install, n)) for n in (c.OVR_NAME, c.EXE_NAME)}
    doc, code = c.probe(install, tmp_path / "out", vectors_n=100, seed=1)
    assert code == 0 and doc["passed"] is True
    assert doc["playable"] is False and doc["status"] == "static-probe-only"
    after = {n: _digest(c.find_file(install, n)) for n in (c.OVR_NAME, c.EXE_NAME)}
    assert before == after
    assert (tmp_path / "out" / "por_ecl_codec_static.json").is_file()
    assert doc["result"]["checks"]["every_mutation_detected"] is True


@RETAIL
@pytest.mark.skipif(not CENSUS.is_file(), reason="census not generated under data/")
def test_retail_census_payloads_agree():
    cc = c.census_crosscheck(_ovr(), CENSUS)
    assert cc["disagreeing"] == 0 and cc["run"] == cc["frames"]
    assert cc["zero_then_nonzero"] == 0
