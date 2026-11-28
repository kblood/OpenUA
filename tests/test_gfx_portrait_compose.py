"""Tests for tools/gfx_portrait_compose.py: PoR HEAD over BODY -> one 88x88 DOS per-id PIC file.

Synthetic tests use plain frames (no retail data). The real-install tests read the PoR install
(OPENUA_POR_INSTALL = the folder that holds POOLRAD) and SKIP when it is absent. Nothing is written
to any install; outputs go to a temporary folder under a folder named data.
"""
import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_pic_dos as gpd  # noqa: E402
import gfx_portrait_compose as gpc2  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

_ENV = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance")
REAL_INSTALL = Path(_ENV) / "POOLRAD"
NEEDS_INSTALL = pytest.mark.skipif(not (REAL_INSTALL / "HEAD2.DAX").is_file(),
                                   reason="PoR install not present (OPENUA_POR_INSTALL)")


def _frame(w, h, value):
    return ppd.Frame(w, h, bytes([value]) * (w * h))


# --------------------------------------------------------------------------
# Synthetic
# --------------------------------------------------------------------------


def test_compose_stacks_head_over_body():
    head = ppd.Frame(88, 40, bytes(range(16)) * (88 * 40 // 16))
    body = ppd.Frame(88, 48, bytes([3]) * (88 * 48))
    pic = gpc2.compose(head, body)
    assert (pic.width, pic.height) == (88, 88)
    assert pic.indices[:88 * 40] == head.indices
    assert pic.indices[88 * 40:] == body.indices


def test_compose_refuses_wrong_sizes():
    with pytest.raises(gpc2.Refusal):
        gpc2.compose(_frame(88, 41, 1), _frame(88, 48, 1))
    with pytest.raises(gpc2.Refusal):
        gpc2.compose(_frame(88, 40, 1), _frame(87, 48, 1))


def test_compose_refuses_index_above_15():
    bad = ppd.Frame(88, 40, bytes([16]) * (88 * 40))
    with pytest.raises(gpc2.Refusal):
        gpc2.compose(bad, _frame(88, 48, 1))


def test_composite_writes_a_pic_file_that_reads_back():
    head = ppd.Frame(88, 40, bytes((i * 7) % 16 for i in range(88 * 40)))
    body = ppd.Frame(88, 48, bytes((i * 3) % 16 for i in range(88 * 48)))
    pic = gpc2.compose(head, body)
    buf = gpd.build_dos_pic(pic)
    gpd.verify(buf, pic)          # raises on any mismatch: palette, size, pixels


def test_pic_file_name_is_band_f_for_233():
    assert gpd.design_name(233) == "PICF1233.TLB"
    assert gpd.design_name(235) == "PICF1235.TLB"


def test_build_rejects_bad_picture_id():
    with pytest.raises(gpc2.Refusal):
        gpc2.build(Path("nowhere"), 8, 240)


# --------------------------------------------------------------------------
# Real PoR install (read only)
# --------------------------------------------------------------------------


@NEEDS_INSTALL
def test_real_id8_composite_reads_back_and_bodies_are_identical():
    rep = gpc2.pairing_report(REAL_INSTALL, 8)
    heads = {r["set"] for r in rep["heads"]}
    assert {"HEAD2", "HEAD3"} <= heads
    body_sets = [r["set"] for r in rep["bodies"]]
    assert body_sets[:1] == ["BODY3"]
    assert {"BODY3", "BODY4", "BODY5", "BODY7"} <= set(body_sets)
    assert rep["bodies_identical"] is True          # MEAS: the four body frames are pixel-identical
    name, buf, meta = gpc2.build(REAL_INSTALL, 8, 233)
    assert name == "PICF1233.TLB"
    assert meta["width"] == 88 and meta["height"] == 88
    assert meta["source"]["body"]["file"] == "BODY3.DAX"


@NEEDS_INSTALL
def test_real_id25_pairs_head2_with_body1_only():
    rep = gpc2.pairing_report(REAL_INSTALL, 25)
    assert [r["set"] for r in rep["bodies"]] == ["BODY1"]
    name, buf, meta = gpc2.build(REAL_INSTALL, 25, 234)
    assert name == "PICF1234.TLB"


@NEEDS_INSTALL
def test_real_build_writes_only_under_data(tmp_path):
    # the tool refuses an out folder that is not under a folder named data
    bad = tmp_path / "nodata" / "out"
    rc = gpc2.main(["--install", str(REAL_INSTALL), "--id", "8", "--pic-id", "233", "--out", str(bad)])
    assert rc == 2
    assert not bad.exists()
