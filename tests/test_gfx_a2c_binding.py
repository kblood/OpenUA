"""Tests for the wall-binding awareness added to tools/gfx_a2b_view_diff.py in G-ART A2c (F2 swaps PoR slots 11
and 14). Synthetic maps only; the identity-binding behaviour (A2b) is pinned as well, so the A2b result stands.
Run: python -m pytest tests/test_gfx_a2c_binding.py -q"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_a2b_view_diff as a2b  # noqa: E402

IDENTITY = {s: s for s in range(1, 16)}
SWAP = dict(IDENTITY)
SWAP.update({11: 14, 14: 11})


def _por_cell(slot_n, door_n=0):
    """One cell: N is wall slot slot_n (solid), the other edges open."""
    return {"N": (slot_n, door_n), "E": (0, 0), "S": (0, 0), "W": (0, 0)}


def _module_cell(nib_n, pas_n):
    return {"N": (nib_n, pas_n), "E": (0, 0), "S": (0, 0), "W": (0, 0)}


def test_bound_nibble_identity_and_swap():
    assert a2b.bound_nibble(14) == 14                      # no binding: identity (A2b)
    assert a2b.bound_nibble(14, SWAP) == 11
    assert a2b.bound_nibble(11, SWAP) == 14
    assert a2b.bound_nibble(12, SWAP) == 12
    assert a2b.bound_nibble(0, SWAP) == 0                  # open stays open


def test_whole_map_counts_follow_the_binding():
    por = {(0, 0): _por_cell(14)}
    module_swapped = {(0, 0): _module_cell(11, 14)}        # what por_slice_build writes under F2: byte eb
    under_swap = a2b.module_vs_por(module_swapped, por, binding=SWAP)
    assert under_swap["slot_differs"] == 0
    assert under_swap["byte_differs_from_slice_rule"] == 0
    # the same module read with the identity binding is wrong on both counts (the A2c false alarm)
    identity = a2b.module_vs_por(module_swapped, por)
    assert identity["slot_differs"] == 1
    assert identity["byte_differs_from_slice_rule"] == 1


def test_identity_module_is_still_clean_under_identity_binding():
    por = {(0, 0): _por_cell(14)}
    module = {(0, 0): _module_cell(14, 14)}               # byte ee
    assert a2b.module_vs_por(module, por) == {"edges": 4, "slot_differs": 0, "byte_differs_from_slice_rule": 0}


def test_edge_rows_expected_nibble_under_binding():
    por = {(0, 0): _por_cell(14)}
    module = {(0, 0): _module_cell(11, 14)}
    inv = a2b.nibble_to_por_slot(SWAP)
    rows = a2b.edge_rows([(0, 0)], module, por, inv, [14, 15, 16], binding=SWAP)
    n = [r for r in rows if r["edge"] == "N"][0]
    assert n["expected_nibble"] == 11 and n["expected_byte"] == "eb"
    assert n["byte_matches_slice_rule"] is True and n["bound_por_slot"] == 14
    assert n["nibble_is_por_slot"] is False                # the nibble is 11 on a slot-14 wall, by design


def test_walk_calls_map_back_to_por_slots():
    inv = a2b.nibble_to_por_slot(SWAP)
    calls_module = [(3, 11, 2, 4), (1, 14, 1, 2), (0, 0, 0, 0), (2, 12, 3, 3)]
    assert a2b.calls_as_por_slots(calls_module, inv) == [(3, 14, 2, 4), (1, 11, 1, 2), (0, 0, 0, 0), (2, 12, 3, 3)]
    # identity binding leaves the calls unchanged
    ident = a2b.nibble_to_por_slot(IDENTITY)
    assert a2b.calls_as_por_slots(calls_module, ident) == calls_module
