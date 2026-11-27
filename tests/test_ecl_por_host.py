"""Tests for the E2 scratch host: upstream's ecl.c run with the PoR dialect (goal G-ECL).

tools/ecl_por_host_run.py builds tests/ecl_por_host.c against upstream/main's ecl.c and
ecl.h (copied, not checked out) and runs synthetic or real ECL blocks against a mock host.
The synthetic tests need a C compiler and the upstream/main ref; they skip without them.
The real-install test needs the Pool of Radiance install (OPENUA_POR_INSTALL, else
G:/Games/Pool of Radiance/POOLRAD) and reads it only.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ecl_por_host_run as H  # noqa: E402
import por_ecl_framing_fit as FIT  # noqa: E402

VBASE = 0x98FE
HEADER = 22
REAL_INSTALL = H.resolve_install(None)
REAL = (REAL_INSTALL / "ECL1.DAX").exists()


def addr(off: int) -> bytes:
    """A jump operand word (IMM16 payload) naming block offset `off`."""
    v = (VBASE + off) & 0xFFFF
    return bytes([v & 0xFF, v >> 8])


def block(program: bytes) -> bytes:
    """A PoR block: magic 0x1388, five header entries all at the program start, then code."""
    head = bytearray([0x88, 0x13])
    for _ in range(5):
        head += bytes([0, 0]) + addr(HEADER)
    assert len(head) == HEADER
    return bytes(head) + program


TEXT = bytes([0x08, 0x09, 0x0A, 0x0B])          # 4 packed bytes of 6-bit text


def print_clear(packed: bytes = TEXT) -> bytes:
    return bytes([0x12, 0x80, len(packed)]) + packed


@pytest.fixture(scope="module")
def host(tmp_path_factory):
    cc = H.find_compiler()
    if cc is None:
        pytest.skip("no C compiler (clang/gcc/cc on PATH, OPENUA_CC, or Visual Studio clang)")
    out = tmp_path_factory.mktemp("ecl_por_host")
    try:
        upstream = H.fetch_upstream(out)
    except H.HostError as exc:
        pytest.skip(str(exc))
    exe = H.build_host(cc, out)
    return {"exe": exe, "out": out, "cc": cc, "upstream": upstream}


def run_synth(host, blocks: list[tuple[str, bytes]], budget: int = 5000, dialect: str = "por"):
    trace = H.run_host(host["exe"], blocks, host["out"] / ("run-%s" % dialect), budget, dialect)
    return H.parse_trace(trace)


def entry0(parsed, label: str) -> dict:
    rows = [r for r in parsed["runs"] if r["label"] == label and r["entry"] == 0]
    assert len(rows) == 1, rows
    return rows[0]


# ---- dialect -----------------------------------------------------------------

def test_dialect_dump_matches_fitted_table(host):
    info = H.dump_dialect(host["exe"], "por")
    assert info["info"]["vbase"] == "0x98FE"
    assert info["info"]["header_len"] == "22"
    assert info["info"]["magic"] == "1"
    fitted = {op: (f, -1 if c is None else c) for op, (f, c) in FIT.POR_FITTED_TABLE.items()}
    assert info["frames"] == {op: fitted[op] for op in range(0x42)}


def test_por_dialect_differs_from_gen1_only_at_clock(host):
    por = H.dump_dialect(host["exe"], "por")["frames"]
    gen1 = H.dump_dialect(host["exe"], "gen1")["frames"]
    diff = [op for op in range(0x42) if por[op] != gen1[op]]
    assert diff == [0x34]
    assert por[0x34] == (1, -1) and gen1[0x34] == (2, -1)


def test_upstream_gen1_table_is_the_fit_base(host):
    gen1 = H.dump_dialect(host["exe"], "gen1")["frames"]
    for op in range(0x42):
        if op != 0x34:
            f, c = FIT.POR_FITTED_TABLE[op]
            assert gen1[op] == (f, -1 if c is None else c), hex(op)


# ---- synthetic blocks ----------------------------------------------------------

def test_print_clear_text_is_requested_with_its_operand_offset(host):
    prog = print_clear() + bytes([0x00])
    parsed = run_synth(host, [("S#print", block(prog))])
    r = entry0(parsed, "S#print")
    assert r["status"] == "EXITED"
    assert r["steps"] == 2
    reqs = [q for q in parsed["reqs"] if q["label"] == "S#print" and q["entry"] == 0]
    assert len(reqs) == 1
    assert reqs[0]["op"] == 0x12
    assert reqs[0]["first_off"] == HEADER            # the PRINTCLEAR opcode byte
    # the 0x80 operand starts at HEADER+1; its packed text at operand + 2
    assert reqs[0]["sig"].startswith('t%d:"' % (HEADER + 1 + 2))


def test_repeated_host_op_is_counted_not_repeated(host):
    # PRINTCLEAR then GOTO back to it: the same request (same offset, same text) 5 times
    prog = print_clear() + bytes([0x01, 0x02]) + addr(HEADER)
    parsed = run_synth(host, [("S#loop5", block(prog))], budget=10)
    reqs = [q for q in parsed["reqs"] if q["label"] == "S#loop5" and q["entry"] == 0]
    assert len(reqs) == 1 and reqs[0]["count"] == 5
    assert entry0(parsed, "S#loop5")["status"] == "BUDGET"


def test_goto_loop_hits_the_budget(host):
    prog = bytes([0x01, 0x02]) + addr(HEADER)        # GOTO itself (IMM16 target)
    parsed = run_synth(host, [("S#loop", block(prog))], budget=1000)
    r = entry0(parsed, "S#loop")
    assert r["status"] == "BUDGET"
    assert r["steps"] == 1000
    assert r["fault_pc"] is None


def test_undecodable_byte_is_a_fault_at_its_offset(host):
    prog = bytes([0x42, 0x00])                       # 0x42 is not an opcode (ECL_NOPS)
    parsed = run_synth(host, [("S#fault", block(prog))])
    r = entry0(parsed, "S#fault")
    assert r["status"] == "FAULT"
    assert r["fault_pc"] == HEADER


def test_clock_takes_one_operand_under_por(host):
    # 0x34 with a one-byte-value operand (code 0x00, value 5) and then EXIT.
    prog = bytes([0x34, 0x00, 0x05, 0x00])
    parsed = run_synth(host, [("S#clock-por", block(prog))], dialect="por")
    r = entry0(parsed, "S#clock-por")
    assert r["status"] == "EXITED"
    reqs = [q for q in parsed["reqs"] if q["label"] == "S#clock-por" and q["entry"] == 0]
    assert len(reqs) == 1 and reqs[0]["op"] == 0x34
    assert reqs[0]["sig"] == "c00:0005"


def test_clock_takes_two_operands_under_gen1(host):
    # gen1 is upstream's own dialect (vbase 0x7FFE); the block's PoR headers need 0x98FE
    prog = bytes([0x34, 0x00, 0x05, 0x00, 0x00, 0x00])
    trace = H.run_host(host["exe"], [("S#clock-gen1", block(prog))], host["out"] / "run-gen1",
                       5000, "gen1", vbase=0x98FE)
    parsed = H.parse_trace(trace)
    reqs = [q for q in parsed["reqs"] if q["label"] == "S#clock-gen1" and q["entry"] == 0]
    assert len(reqs) == 1 and reqs[0]["op"] == 0x34
    assert reqs[0]["sig"] == "c00:0005 c00:0000"


def test_on_goto_out_of_range_falls_through(host):
    # ON_GOTO selector 5, count 1 -> no target taken (upstream: 'out of range takes none'),
    # so the PRINTCLEAR after it runs.
    on = bytes([0x25, 0x00, 0x05, 0x00, 0x01, 0x02]) + addr(HEADER)
    prog = on + print_clear() + bytes([0x00])
    parsed = run_synth(host, [("S#on-fall", block(prog))])
    r = entry0(parsed, "S#on-fall")
    assert r["status"] == "EXITED"
    reqs = [q for q in parsed["reqs"] if q["label"] == "S#on-fall" and q["entry"] == 0]
    assert [q["op"] for q in reqs] == [0x12]
    assert reqs[0]["first_off"] == HEADER + len(on)


def test_goto_below_vbase_is_a_block_offset_outside_code(host):
    # target word 5 < vbase: the core reads it as block offset 5, a header byte: not code.
    prog = bytes([0x01, 0x02, 0x05, 0x00]) + bytes([0x00])
    parsed = run_synth(host, [("S#cross", block(prog))])
    r = entry0(parsed, "S#cross")
    assert r["status"] == "EXITED"
    jumps = [j for j in parsed["jumps"] if j["label"] == "S#cross" and j["entry"] == 0]
    assert jumps == [{"label": "S#cross", "entry": 0, "op": 0x01, "target": 5,
                      "inblock": False, "count": 1}]
    assert r["unhandled"] == 1                        # the core counts it and goes on


def test_newecl_returns_chain_with_its_block(host):
    prog = bytes([0x20, 0x00, 0x03])
    parsed = run_synth(host, [("S#chain", block(prog))])
    r = entry0(parsed, "S#chain")
    assert r["status"] == "CHAIN"
    assert r["chain_block"] == 3


def test_coverage_marks_instruction_starts(host):
    prog = print_clear() + bytes([0x00])
    parsed = run_synth(host, [("S#cov", block(prog))])
    assert parsed["cov"]["S#cov"]
    starts = H.coverage_count(parsed["cov"]["S#cov"], HEADER + len(prog))
    assert starts == 2                                # PRINTCLEAR and EXIT


def test_bad_block_is_refused_by_ecl_load(host):
    bad = bytes([0x00, 0x00]) + b"\x00" * 30          # no 0x1388 magic
    parsed = run_synth(host, [("S#nomagic", bad)])
    assert parsed["noload"] == [{"label": "S#nomagic", "why": "NOLOAD"}]
    assert parsed["runs"] == []


# ---- real install ------------------------------------------------------------

@pytest.mark.skipif(not REAL, reason="Pool of Radiance install not found (set OPENUA_POR_INSTALL)")
def test_all_29_real_blocks_run_without_faults(host, tmp_path):
    blocks = H.load_blocks(REAL_INSTALL)
    assert len(blocks) == 29
    trace = H.run_host(host["exe"], blocks, tmp_path, H.DEFAULT_BUDGET, "por")
    parsed = H.parse_trace(trace)
    runs = parsed["runs"]
    assert len(runs) == 29 * 5
    assert not parsed["noload"]
    statuses = {r["status"] for r in runs}
    assert "FAULT" not in statuses, [r for r in runs if r["status"] == "FAULT"]
    assert "BUDGET" not in statuses
    assert "ENTER_FAIL" not in statuses
    cross = [j for j in parsed["jumps"] if j["op"] in (0x01, 0x02) and not j["inblock"]]
    assert cross == []
