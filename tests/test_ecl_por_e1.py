"""Tests for E1: the PoR framing against observed text, weak opcodes, unreached spans (goal G-ECL).

tools/ecl_por_e1.py reads the install (read-only), the observed text-gate JSON files under
data/work/por-text/, and an optional E2 trace. Synthetic tests need nothing; the
install-backed tests skip without the install and without the gate data.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ecl_por_e1 as E  # noqa: E402
import por_ecl_framing_fit as FIT  # noqa: E402

VBASE = 0x98FE
HEADER = 22
import ecl_por_host_run as HOST  # noqa: E402
REAL_INSTALL = HOST.resolve_install(None)
REAL = (REAL_INSTALL / "ECL1.DAX").exists()
GATES = ROOT / "data" / "work" / "por-text"
HAVE_GATES = any(GATES.glob("gate-*/text-gate.json"))


def addr(off: int) -> bytes:
    v = (VBASE + off) & 0xFFFF
    return bytes([v & 0xFF, v >> 8])


def block(program: bytes) -> bytes:
    head = bytearray([0x88, 0x13])
    for _ in range(5):
        head += bytes([0, 0]) + addr(HEADER)
    return bytes(head) + program


# ---- instruction layout ------------------------------------------------------

def test_operand_layout_matches_fit_decoder_on_sample_instructions():
    prog = (bytes([0x12, 0x80, 0x03, 0x08, 0x09, 0x0A])      # PRINTCLEAR text, 3 packed
            + bytes([0x34, 0x00, 0x05])                       # ECL_CLOCK, one operand
            + bytes([0x25, 0x00, 0x05, 0x00, 0x01, 0x02]) + addr(40)   # ON_GOTO, one target
            + bytes([0x00]))
    raw = block(prog)
    off = HEADER
    while off < len(raw):
        lay = E.operand_layout(raw, off, FIT.POR_FITTED_TABLE)
        ref, _ = FIT.decode_at(raw, off, FIT.POR_FITTED_TABLE)
        assert lay is not None and ref is not None
        size, ops = lay
        assert size == ref[1]
        assert [(c, v) for _, c, v in ops] == [(c, v) for c, v in ref[2]]
        off += size
    assert off == len(raw)


def test_walk_replica_matches_fit_walk_on_synthetic_block():
    prog = (bytes([0x12, 0x80, 0x02, 0x08, 0x09])          # PRINTCLEAR
            + bytes([0x16, 0x00, 0x00, 0x00, 0x00])        # IF_EQ guards the next op
            + bytes([0x01, 0x02]) + addr(HEADER + 10)      # GOTO back into the block
            + bytes([0x00]))
    raw = block(prog)
    ours = E.walk_model(raw, FIT.POR_FITTED_TABLE, False)
    ref = FIT.walk(raw, FIT.POR_FITTED_TABLE, VBASE)
    assert set(ours["seen"]) == set(ref.seen)
    assert len(ours["halts"]) == len(ref.halts) == 0


def test_on_goto_fallthrough_adds_the_next_instruction_only_when_enabled():
    # ON_GOTO target is the EXIT at +12, so PRINTCLEAR at +8 is reachable only by fall-through
    prog = (bytes([0x25, 0x00, 0x05, 0x00, 0x01, 0x02]) + addr(HEADER + 12)
            + bytes([0x12, 0x80, 0x01, 0x08]) + bytes([0x00]))
    raw = block(prog)
    off_fit = E.walk_model(raw, FIT.POR_FITTED_TABLE, False)
    on_ext = E.walk_model(raw, FIT.POR_FITTED_TABLE, True)
    after = HEADER + 8
    assert after not in off_fit["seen"]
    assert after in on_ext["seen"]


# ---- shape and baseline --------------------------------------------------------

def test_linear_cover_reads_a_code_run_to_its_terminal():
    code = bytes([0x12, 0x80, 0x02, 0x08, 0x09, 0x00])     # PRINTCLEAR text, then EXIT
    covered, last = E.linear_cover(code, 0, len(code))
    assert covered == len(code) and last == 0x00
    assert E.shape(covered, len(code), last) == "linear-to-terminal"


def test_linear_cover_stops_at_an_undecodable_byte():
    data = bytes([0x00, 0x42, 0x00, 0x00])
    covered, last = E.linear_cover(data, 0, len(data))
    assert covered == 1 and last == 0x00
    assert E.shape(covered, len(data), last) == "linear-short"


def test_random_baseline_reports_percentages_that_sum_to_100():
    base = E.random_baseline([40, 40, 40], trials=2, seed=7)
    assert set(base) <= {"linear-to-terminal", "linear-no-terminal", "linear-partial", "linear-short"}
    assert abs(sum(base.values()) - 100.0) < 0.5


# ---- observed text ---------------------------------------------------------------

def gate_doc(strings):
    return {"strings": strings}


def test_load_observed_dedupes_and_keeps_the_operand_offset(tmp_path):
    d = tmp_path / "gate-x"
    d.mkdir()
    src = {"archive": "ECL1.DAX", "block_id": 18, "operand_offset": 387, "framing": "spec-menus-only",
           "match": "full", "text_length": 5}
    doc = gate_doc([{"text": "ABCDE", "sources": [src, dict(src, framing="conservative")]},
                    {"text": "ABCDE", "sources": [src]}])
    (d / "text-gate.json").write_text(json.dumps(doc), encoding="utf-8")
    obs = E.load_observed(tmp_path)
    assert len(obs) == 1
    assert obs[0]["label"] == "ECL1.DAX#18"
    assert obs[0]["off"] == 387
    assert obs[0]["gate_framings"] == ["conservative", "spec-menus-only"]


def test_dynamic_text_sites_convert_text_offset_to_operand_position(tmp_path):
    trace = tmp_path / "trace.tsv"
    trace.write_text("# header\nH\tECL1.DAX#18\t0\t12\t1\t5\t40\tt42:\"AB\"\n", encoding="utf-8")
    dyn = E.dynamic_text_sites(trace)
    assert dyn[("ECL1.DAX#18", 40)] == {0x12}


def test_rates_count_reached_owners_and_exact_decodes():
    rows = [
        {"reached": True, "owner_is_print": True, "owner_name": "PRINTCLEAR", "exact": True,
         "text": "A", "operand_offset": 1, "block": "b", "decoded": "A"},
        {"reached": True, "owner_is_print": False, "owner_name": "VERTICAL_MENU", "exact": False,
         "text": "B", "operand_offset": 2, "block": "b", "decoded": "C"},
        {"reached": False, "owner_is_print": False, "owner_name": None, "exact": False,
         "text": "D", "operand_offset": 3, "block": "b", "decoded": None},
    ]
    r = E.rates(rows)
    assert r["observations"] == 3 and r["reached"] == 2
    assert r["owner_print_or_printclear"] == 1
    assert r["decode_exact"] == 1
    assert r["mismatches"][0]["observed"] == "B"


# ---- install and gate data ---------------------------------------------------------

@pytest.mark.skipif(not (REAL and HAVE_GATES),
                    reason="Pool of Radiance install and por-text gate data not found")
def test_observed_strings_reach_text_operands_and_decode_exactly():
    blocks = [(b.label, b.raw) for b in FIT.load_install(REAL_INSTALL)]
    assert len(blocks) == 29
    obs = E.load_observed(GATES)
    assert obs
    idx = E.index_all(blocks, FIT.POR_FITTED_TABLE)
    rows = E.check_observed(idx, dict(blocks), obs, {})
    r = E.rates(rows)
    assert r["observations"] == len(obs)
    assert r["reached"] == r["observations"]            # every observed operand is walked
    assert r["decode_exact"] == r["reached"]            # and decodes to the observed text
    assert not r["mismatches"]


@pytest.mark.skipif(not REAL, reason="Pool of Radiance install not found (set OPENUA_POR_INSTALL)")
def test_clock_0x34_site_and_the_0x9d_byte_under_the_fitted_table():
    blocks = [(b.label, b.raw) for b in FIT.load_install(REAL_INSTALL)]
    raw = dict(blocks)["ECL7.DAX#17"]
    idx = E.index_all([("ECL7.DAX#17", raw)], FIT.POR_FITTED_TABLE)["ECL7.DAX#17"]
    assert idx.insts[0x439][0] == 0x34 and idx.insts[0x439][1] == 3     # one operand, 3 bytes
    assert idx.insts[0x43C][0] == 0x02                                  # GOSUB right after it
    assert raw[0x43F] == 0x9D and 0x43F not in idx.insts                # 0x9D is an operand byte
    assert ((0x9DA7 - VBASE) & 0xFFFF) in idx.insts                     # GOSUB target is a walked start
