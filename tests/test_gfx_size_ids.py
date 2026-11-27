"""A3c: --size-ids maps a wall-set art id to the stock FRUA set whose piece sizes the cut uses.

Synthetic: no PoR or FRUA data is read. Status: unit test of the id mapping only."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

import gfx_wallset_build as wb  # noqa: E402


def test_db_ids_map_to_db_entries():
    assert wb.size_source_of_id(1) == ("db", 1)
    assert wb.size_source_of_id(9) == ("db", 9)


def test_dc_ids_map_to_dc_entries_minus_nine():
    # ids 14..16 are the DC sets 5..7 (boot.c wallset_for_id: id - 9)
    assert wb.size_source_of_id(10) == ("dc", 1)
    assert wb.size_source_of_id(14) == ("dc", 5)
    assert wb.size_source_of_id(16) == ("dc", 7)


@pytest.mark.parametrize("bad", [0, 17, -1])
def test_ids_outside_1_16_are_refused(bad):
    with pytest.raises(wb.Refusal):
        wb.size_source_of_id(bad)


def test_default_build_has_no_size_ids_argument():
    # the A1/A2 default path: size_ids None keeps the single reference set (build signature unchanged)
    import inspect
    sig = inspect.signature(wb.build)
    assert sig.parameters["size_ids"].default is None
    assert sig.parameters["ref_dc"].default is None
