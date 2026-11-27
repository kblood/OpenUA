"""Tests for tools/por_ecl_framing_fit.py.

Synthetic blocks only: every byte here is built in the test, so no game data is
committed. The one install-backed test is skipped when the PoR install is absent.
"""
import struct
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import por_ecl_framing_fit as F  # noqa: E402

VB = F.VBASE_POR


def make_block(code: bytes, vbase: int = VB, entries=None) -> bytes:
    """A 22-byte PoR-style header (magic, five {seg 0x0101, vaddr}) then `code`.

    Entries default to the first code byte, which is how most PoR blocks start."""
    first = vbase + F.HEADER_LEN
    if entries is None:
        entries = [first] * 5
    head = struct.pack("<H", 0x1388)
    for v in entries:
        head += struct.pack("<HH", 0x0101, v & 0xFFFF)
    assert len(head) == F.HEADER_LEN
    return head + code


def vaddr(offset: int, vbase: int = VB) -> int:
    return (vbase + offset) & 0xFFFF


# A small table in the same shape as the real one: EXIT, GOTO, IF_EQ, a 2-operand op,
# a 1-operand op, an ON_GOTO with a count operand at index 1.
T_SMALL = {
    0x00: (0, None), 0x01: (1, None), 0x03: (2, None), 0x16: (0, None),
    0x25: (2, 1), 0x34: (1, None), 0x13: (0, None),
}


def test_walk_clean_straight_line_and_goto():
    # offsets: 22 ECL_CLOCK (1 operand); 25 GOTO (operand code 1, word 0x991B = offset 29);
    # 29 EXIT. Operand encoding: opcode, then code byte, then value (low, high) for code 1.
    code = bytes([0x34, 0x00, 0x05, 0x01, 0x01, 0x1B, 0x99, 0x00])
    raw = make_block(code)
    assert raw[29] == 0x00 and vaddr(29) == 0x991B
    w = F.walk(raw, T_SMALL, VB)
    assert w.halts == []
    assert w.overlap_bytes(len(raw)) == 0
    assert w.bad_targets() == 0
    assert sorted(w.seen) == [22, 25, 29]
    assert w.terminal_reached


def test_unknown_opcode_is_a_halt():
    raw = make_block(bytes([0x34, 0x00, 0x05, 0x7E]))   # 0x7E is not in T_SMALL
    w = F.walk(raw, T_SMALL, VB)
    assert (25, 0x7E, "unknown-opcode") in w.halts


def test_wrong_count_is_caught_by_block_walk():
    # 0x34 with one operand, then EXIT. Two operands would swallow the EXIT and run off.
    raw = make_block(bytes([0x34, 0x00, 0x05, 0x00]))
    clean = F.walk(raw, T_SMALL, VB)
    assert clean.halts == [] and clean.terminal_reached
    two = dict(T_SMALL)
    two[0x34] = (2, None)
    bad = F.walk(raw, two, VB)
    assert bad.halts or bad.bad_targets() or bad.overlap_bytes(len(raw))


def test_overlap_is_counted():
    # 22 ECL_CLOCK (3 bytes) ; 25 GOTO to offset 23, which is inside the ECL_CLOCK
    # operand. Offset 23 then decodes as EXIT, so byte 23 is claimed twice.
    code = bytes([0x34, 0x00, 0x05, 0x01, 0x01, 0x15, 0x99, 0x00])
    raw = make_block(code)
    w = F.walk(raw, T_SMALL, VB)
    assert w.halts == []
    assert w.overlap_bytes(len(raw)) >= 1


def test_vbase_must_match_header_pointers():
    raw = make_block(bytes([0x00]))
    good = F.walk(raw, T_SMALL, VB)
    assert good.halts == []
    other = F.walk(raw, T_SMALL, 0x7FFE)
    assert other.halts, "0x7FFE puts the entries outside a block whose code starts at 0x98FE+22"


def test_fit_recovers_planted_count():
    # Planted truth: ECL_CLOCK-like 0x34 takes ONE operand. Start from 2 (the wrong count).
    code = bytes([0x34, 0x00, 0x05, 0x00])        # EXIT after one operand
    blocks = [F.Block("SYN.DAX", 1, make_block(code)),
              F.Block("SYN.DAX", 2, make_block(bytes([0x34, 0x00, 0x07, 0x13])))]
    start = dict(T_SMALL)
    start[0x34] = (2, None)
    table, sweeps, changes = F.fit(blocks, start, VB)
    assert table[0x34] == (1, None)
    assert any(c["op"] == 0x34 for c in changes)
    bad, _ = F.evaluate(blocks, table, VB)
    assert bad == 0


def test_per_opcode_evidence_marks_wrong_alternatives():
    code = bytes([0x34, 0x00, 0x05, 0x00])
    blocks = [F.Block("SYN.DAX", 1, make_block(code))]
    ev = F.per_op_evidence(blocks, T_SMALL, VB)
    assert 0x34 in ev and ev[0x34]["sites"] == 1
    assert ev[0x34]["alternatives_worse"] >= 1
    assert ev[0x34]["config"] == [1, None]


def test_candidate_tables_restate_upstream_counts():
    t = F.UPSTREAM_GEN1
    assert t[0x15] == (3, 2) and t[0x25] == (2, 1) and t[0x2B] == (2, 1)
    assert t[0x29] == (14, None) and t[0x41] == (2, None)
    assert F.POR_FITTED_TABLE[0x34] == (1, None)
    assert F.POR_FITTED_TABLE[0x36] == (2, None)
    # DOK drops the three Gen2 overrides that Death Knights does not share.
    assert F.UPSTREAM_DOK_OVERRIDES.get(0x21) is None
    assert F.UPSTREAM_GEN2_OVERRIDES[0x21] == (2, None)


def test_on_goto_without_count_is_a_shape_halt():
    raw = make_block(bytes([0x25, 0x00, 0x05, 0x00, 0x05]))
    t = dict(T_SMALL)
    t[0x25] = (2, None)                            # no count operand: targets unknowable
    w = F.walk(raw, t, VB)
    assert any(h[2] == "bad-jump-shape" for h in w.halts)


def _dax_bytes(blocks):
    """Minimal DAX container: TOC of 9-byte entries, literal-run RLE (control < 0x80)."""
    toc = b""
    data = b""
    for bid, raw in blocks:
        comp = b""
        for i in range(0, len(raw), 128):
            chunk = raw[i:i + 128]
            comp += bytes([len(chunk) - 1]) + chunk
        toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
        data += comp
    return struct.pack("<H", len(toc)) + toc + data


def test_load_install_reads_dax_without_writing(tmp_path):
    inst = tmp_path / "install"
    inst.mkdir()
    raw = make_block(bytes([0x00]))
    (inst / "ECL1.DAX").write_bytes(_dax_bytes([(7, raw), (9, raw + b"\x00" * 10)]))
    before = sorted(p.name for p in inst.iterdir())
    blocks = F.load_install(inst, files=("ECL1.DAX",))
    assert [b.block_id for b in blocks] == [7, 9]
    assert blocks[0].raw == raw
    assert sorted(p.name for p in inst.iterdir()) == before


def test_refuses_output_inside_install(tmp_path):
    inst = tmp_path / "install"
    inst.mkdir()
    with pytest.raises(F.FitError):
        F.check_out_dir(inst, inst / "out")
    assert F.check_out_dir(inst, tmp_path / "elsewhere").name == "elsewhere"


def test_run_writes_json_and_markdown_on_synthetic_install(tmp_path):
    inst = tmp_path / "install"
    inst.mkdir()
    for i in range(1, 9):
        raw = make_block(bytes([0x34, 0x00, 0x05, 0x00]))
        (inst / ("ECL%d.DAX" % i)).write_bytes(_dax_bytes([(i, raw)]))
    out = tmp_path / "out"
    res = F.run(inst, out, log=lambda m: None)
    assert (out / "fit.json").is_file() and (out / "fit.md").is_file()
    assert res["summary"]["blocks"] == 8
    assert "PoR ECL framing fit" in (out / "fit.md").read_text(encoding="utf-8")


POR_INSTALL = Path(r"G:\Games\Pool of Radiance\POOLRAD")


@pytest.mark.skipif(not POR_INSTALL.is_dir(), reason="PoR install not present")
def test_fitted_table_walks_all_por_blocks_clean():
    blocks = F.load_install(POR_INSTALL)
    assert len(blocks) == 29
    bad, _ = F.evaluate(blocks, F.POR_FITTED_TABLE, VB)
    assert bad == 0
    for b in blocks:
        for i in range(5):
            w = F.walk(b.raw, F.POR_FITTED_TABLE, VB, entries=[i])
            assert not w.halts and w.bad_targets() == 0 and w.terminal_reached, b.label
