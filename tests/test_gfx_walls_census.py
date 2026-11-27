"""Tests for tools/gfx_walls_census.py (G-ART P5a): the LOAD_PIECES census under the corrected ECL
framing. Synthetic blocks are built here; the install checks run only when the PoR install is present.
Run: OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python -m pytest tests/test_gfx_walls_census.py -q"""
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_walls_census as C  # noqa: E402
import por_ecl_framing_fit as F  # noqa: E402

INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))
HAVE_INSTALL = (INSTALL / "ECL5.DAX").exists()


def _block(code):
    """A 22-byte header (magic 0x1388, then five {segment 0x0101, vaddr} pairs with every vaddr at
    vbase + 22), then the given code from byte 22."""
    head = bytearray(b"\x88\x13")
    for _ in range(5):
        head += b"\x01\x01" + (F.VBASE_POR + 22).to_bytes(2, "little")
    assert len(head) == 22
    return bytes(head) + bytes(code)


def _lp(a, b, c):
    """LOAD_PIECES (0x37) with three literal operands (code 0x00, value in the high byte)."""
    return bytes([0x37, 0x00, a, 0x00, b, 0x00, c])


def test_synthetic_triple_and_clean_walk():
    raw = _block(_lp(1, 3, 5) + b"\x00")               # LOAD_PIECES 1,3,5 then EXIT
    rec = C.census_block(F.Block("ECLx.DAX", 7, raw))
    assert rec["clean"], rec
    assert [o["triple"] for o in rec["load_pieces"]] == [(1, 3, 5)]
    assert rec["covered"] == 8                        # LOAD_PIECES (7 bytes) + EXIT (1 byte)


def test_non_literal_operand_gives_no_triple():
    raw = _block(bytes([0x37, 0x05, 0x01, 0x00, 0x03, 0x00, 0x05]) + b"\x00")   # code 0x05 is not literal
    rec = C.census_block(F.Block("ECLx.DAX", 1, raw))
    assert rec["load_pieces"][0]["triple"] is None


def test_clock_takes_one_operand_in_the_fitted_table():
    # ECL_CLOCK (0x34) with one operand, then EXIT: the fitted table covers it without a halt
    raw = _block(bytes([0x34, 0x00, 0x05]) + b"\x00")
    rec = C.census_block(F.Block("ECLx.DAX", 2, raw))
    assert rec["halts"] == []


def test_upstream_table_walks_the_clock_differently():
    # the upstream gen1 table (2 operands for 0x34) walks the same bytes differently: the reason for the fit
    raw = _block(bytes([0x34, 0x00, 0x05]) + b"\x00")
    fitted = C.census_block(F.Block("ECLx.DAX", 2, raw))
    upstream = C.census_block(F.Block("ECLx.DAX", 2, raw), table=dict(F.UPSTREAM_GEN1))
    assert (upstream["halts"], upstream["covered"]) != (fitted["halts"], fitted["covered"])


def test_refuses_out_inside_install(tmp_path):
    assert C.main(["--install", str(tmp_path), "--out", str(tmp_path / "x")]) != 0


@pytest.mark.skipif(not HAVE_INSTALL, reason="PoR install not present")
def test_install_census_matches_the_corrected_findings():
    res = C.run(INSTALL)
    blocks = res["blocks"]
    assert len(blocks) == 29
    assert all(b["clean"] for b in blocks), [b["source"] for b in blocks if not b["clean"]]
    trip = {n: {tuple(t["triple"]) if t["triple"] else None for t in res["areas"][n]["triples"]} for n in C.AREAS}
    assert (24, 25, 1) in trip[5]                     # ECL5#4: set 2 names block 25, absent in WALLDEF5
    assert (7, 8, 23) in trip[7]                      # ECL7#17 and #26: the first LOAD_PIECES in ECL7
    assert (1, 5, 9) in trip[4] and (9, 20, 23) in trip[8]   # render winners of areas 4 and 8
    assert res["walldef_blocks"]["5"] == [1, 24]      # block 25 is absent (MEAS)
