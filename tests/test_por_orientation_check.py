"""Tests for tools/por_orientation_check.py (T4.8: PoR -> FRUA placement transform).

Synthetic fixtures only. The converter under test is tools/por_to_frua.build_area,
imported and called directly. The source-line checks read src/ and tools/ in this
checkout and skip when they are absent. No retail data, no engine, no emulator.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)

import por_map as pm  # noqa: E402
import por_orientation_check as oc  # noqa: E402
from dsn import ART_BLOCK  # noqa: E402
from geo import Geo  # noqa: E402

ROOT = Path(TESTS).resolve().parent
DOC = ROOT / "docs" / "por-frua-orientation.md"
SRC_PRESENT = (ROOT / "src" / "engine" / "boot.c").is_file()


def _direct_geo_raw(cells, start=oc.START):
    """The mirrored placement written directly: cell(col=x, row=y), entry row=y,
    col=x. This is the alternative the converter does NOT use."""
    g = Geo.blank(oc.GRID, oc.GRID)
    g.hdr[4:14] = ART_BLOCK
    for c in cells:
        walls = tuple(pm.map_edge(*c["edges"][k])[0] for k in oc.DIRS)
        g.set_cell(c["x"], c["y"], walls=walls)
    sx, sy, sf = start
    g.set_entry_point(0, row=sy, col=sx, facing=sf)
    return g.build()


# ---- the synthetic input ----------------------------------------------------

def test_markers_are_asymmetric_and_distinct():
    slots = []
    for name, (x, y, edges) in oc.MARKERS.items():
        assert 0 <= x < 16 and 0 <= y < 16, name
        slots += [edges[k][0] for k in edges]
    assert len(slots) == len(set(slots)), "every marker wall needs its own slot"
    m = oc.MARKERS["M"][2]
    assert len({m[k][0] for k in oc.DIRS}) == 4, "M must carry four distinct edges"
    # M and its mirror C are off the diagonal, so a transpose moves them.
    mx, my = oc.MARKERS["M"][0], oc.MARKERS["M"][1]
    assert (mx, my) != (my, mx)


def test_compass_tables_agree_with_each_other():
    # The forward-step table (-11693/-11684) and the view-step table (-27853/-27862)
    # are two copies of the same compass in boot.c. They must agree.
    assert oc.compass_tables_agree()


def test_compass_is_the_documented_one():
    assert oc.COMPASS_DELTA == {"N": (-1, 0), "E": (0, 1), "S": (1, 0), "W": (0, -1)}


# ---- the converter under test -----------------------------------------------

def test_current_converter_matches_the_documented_convention():
    report = oc.analyse(oc.convert(oc.make_cells()))
    assert report["playable"] is False
    assert report["symmetry_matches"] == ["transpose"], report["symmetry_matches"]
    assert report["compass_east_ok"] and report["compass_south_ok"]
    assert report["edge_byte_names"] == ["N", "E", "S", "W"]
    assert report["landed_A_B"]["M"] == [11, 3]          # A = PoR y, B = PoR x
    assert report["start_read"]["A_col"] == 10 and report["start_read"]["B_row"] == 3
    assert report["start_read"]["facing"] == 4
    assert report["verdict"] == {"cell_position": "consistent",
                                 "wall_edges": "consistent",
                                 "start_facing": "consistent",
                                 "event_hook_cells": "consistent"}
    assert report["all_consistent"] is True


def test_read_back_uses_the_engine_index_not_geo_methods():
    # find_cell computes the byte offset itself, so a geo.py bug in cell() cannot
    # vote on its own correctness. Check it agrees with geo.py's cell() too.
    raw = oc.convert(oc.make_cells())
    g = oc.read_back(raw)
    bytes_m = tuple(g.cell(11, 3)[:4])                    # geo.py: col=y, row=x
    assert bytes_m == oc.expected_bytes(oc.MARKERS["M"][2])


def test_event_hook_index_lands_on_the_wall_cell():
    raw = oc.convert(oc.make_cells())
    g = oc.read_back(raw)
    x, y, _ = oc.MARKERS["M"]
    assert oc.hook_index(g, y, x) == (11 * g.height + 3) * 6 + 4


# ---- what the check must be able to catch -----------------------------------

def test_mirrored_placement_round_trips_so_tier_a_cannot_see_it():
    # The T4.7b concern: a mirrored placement still parses and rebuilds exactly.
    raw = _direct_geo_raw(oc.make_cells())
    assert Geo.parse(raw).build() == raw


def test_direct_orientation_is_contradicted():
    raw = _direct_geo_raw(oc.make_cells())
    report = oc.analyse(raw)
    assert report["symmetry_matches"] == ["identity"]
    assert report["compass_east_ok"] is False or report["compass_south_ok"] is False
    assert report["verdict"]["cell_position"] == "contradicted"
    assert report["all_consistent"] is False


def test_renamed_edges_are_contradicted():
    # Swap the N and W edge contents of every cell: an edge-name rename.
    cells = oc.make_cells()
    for c in cells:
        c["edges"] = dict(c["edges"], N=c["edges"]["W"], W=c["edges"]["N"])
    report = oc.analyse(oc.convert(cells))
    assert report["edge_byte_names"] != ["N", "E", "S", "W"]
    assert report["verdict"]["wall_edges"] == "contradicted"


def test_wrong_start_facing_is_contradicted():
    raw = oc.convert(oc.make_cells(), start=(3, 10, 2))   # facing E, not S
    report = oc.analyse(raw, start=oc.START)
    assert report["verdict"]["start_facing"] == "contradicted"


def test_missing_marker_is_contradicted_not_crashed():
    raw = oc.convert(oc.make_cells({k: v for k, v in oc.MARKERS.items() if k != "C"}))
    report = oc.analyse(raw, markers=oc.MARKERS)
    assert report["landed_A_B"]["C"] is None
    assert report["verdict"]["cell_position"] == "contradicted"


def test_wrong_size_refused():
    with pytest.raises(ValueError):
        oc.read_back(b"\x00" * 10)


# ---- source citations --------------------------------------------------------

@pytest.mark.skipif(not SRC_PRESENT, reason="src/engine/boot.c not in this checkout")
def test_every_cited_source_line_is_found():
    rows = oc.source_citations(ROOT)
    missing = [r["label"] for r in rows if r["status"] != "found"]
    assert not missing, missing


@pytest.mark.skipif(not SRC_PRESENT, reason="src/engine/boot.c not in this checkout")
def test_the_transposed_helpers_are_marked_not_live():
    rows = oc.source_citations(ROOT)
    not_live = [r for r in rows if not r["live"]]
    assert {r["label"].split(" index")[0] for r in not_live} == {"cell_edge", "party_passable"}
    assert all(r["file"] == "src/engine/boot.c" for r in not_live)


# ---- CLI and the doc ---------------------------------------------------------

def test_cli_json_is_playable_false_and_exits_zero(capsys):
    code = oc.main(["--json"])
    out = capsys.readouterr().out
    doc = json.loads(out)
    assert code == 0
    assert doc["playable"] is False
    assert doc["all_consistent"] is True
    assert doc["compass_tables_agree"] is True


def test_cli_text_states_hypothesis_status(capsys):
    oc.main([])
    out = capsys.readouterr().out
    assert "HYPOTHESIS" in out and "playable: false" in out


@pytest.mark.skipif(not DOC.is_file(), reason="orientation note not written yet")
def test_note_keeps_its_status_and_names_the_check():
    text = DOC.read_text(encoding="utf-8")
    assert "playable: false" in text
    assert "HYPOTHESIS" in text
    assert "tools/por_orientation_check.py" in text
    assert "playable: true" not in text
    assert "fully verified" not in text
