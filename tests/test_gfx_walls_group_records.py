"""Tests for the group_records option of tools/gfx_wallset_build.py (G-ART P5a): each set may read its own
WALLDEF record (area 5: block 24 record 1 fills set 2). Only argument checks run here (no install read);
the default path is covered by tests/test_gfx_wallset_build.py and the area 5 build in docs/gfx-p5-wall-gaps.md.
Run: python -m pytest tests/test_gfx_walls_group_records.py -q"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_wallset_build as wb  # noqa: E402


def test_group_records_needs_one_record_per_set(tmp_path):
    with pytest.raises(wb.Refusal, match="group_records needs 3"):
        wb.build(Path("G:/no-install"), 5, 24, 0, Path("x.ctl"), 5, tmp_path / "data" / "out",
                 group_records=[0, 1])


def test_group_records_is_a_keyword_with_default_none():
    import inspect
    sig = inspect.signature(wb.build)
    assert sig.parameters["group_records"].default is None
