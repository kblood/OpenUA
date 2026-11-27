"""Tests for tools/por_group2_wall_census.py. Synthetic GEO data; one real-data test that
skips when the PORSLICE work copy is absent.

Run: python -m pytest tests/test_por_group2_wall_census.py -q -p no:cacheprovider
"""
import json
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

import geo  # noqa: E402
import por_group2_wall_census as C  # noqa: E402

PORSLICE = os.path.join(ROOT, "data", "work", "frua-dos", "game", "PORSLICE.DSN")


def _area(walls_by_cell, hdr=(5, 12, 16), width=3, height=2):
    """A blank area with the given wall-set ids and {(col, row): (N, E, S, W)} edges."""
    g = geo.Geo.blank(width, height)
    g.hdr[4], g.hdr[5], g.hdr[6] = hdr
    for (col, row), walls in walls_by_cell.items():
        g.set_cell(col, row, walls=walls)
    return g


def _write_geo(folder, name, g):
    with open(os.path.join(folder, name), "wb") as fh:
        fh.write(g.build())


def test_group_and_facet_of_slot():
    assert C.group_of_slot(0) is None
    assert [C.group_of_slot(s) for s in range(1, 6)] == [0] * 5
    assert [C.group_of_slot(s) for s in range(6, 11)] == [1] * 5
    assert [C.group_of_slot(s) for s in range(11, 16)] == [2] * 5
    assert C.facet_of_slot(0) is None
    assert C.facet_of_slot(6) == 0 and C.facet_of_slot(10) == 4
    assert C.facet_of_slot(1) == 0 and C.facet_of_slot(15) == 4


def test_wallset_for_id_maps_db_and_dc_and_flags_past_library():
    assert C.wallset_for_id(0) is None
    assert C.wallset_for_id(255) is None
    assert C.wallset_for_id(5) == {"id": 5, "lib": "8X8DB", "set": 5, "in_library": True}
    assert C.wallset_for_id(9) == {"id": 9, "lib": "8X8DB", "set": 9, "in_library": True}
    assert C.wallset_for_id(10) == {"id": 10, "lib": "8X8DC", "set": 1, "in_library": True}
    assert C.wallset_for_id(12) == {"id": 12, "lib": "8X8DC", "set": 3, "in_library": True}
    assert C.wallset_for_id(16) == {"id": 16, "lib": "8X8DC", "set": 7, "in_library": True}
    assert C.wallset_for_id(17)["in_library"] is False


def test_census_groups_count_edges_and_ignore_high_nibble():
    # cell (0,0): N=0x16 (slot 6, type 16), E=0x13 (slot 3), S=0xE6 (slot 6, blocked), W=0
    # cell (2,1): N=0x1A (slot 10), E=0xED (slot 13), S=0 , W=0x05 (slot 5)
    g = _area({(0, 0): (0x16, 0x13, 0xE6, 0x00), (2, 1): (0x1A, 0xED, 0x00, 0x05)})
    a = C.census_geo(g)
    assert a["hdr_4_6"] == [5, 12, 16]
    assert a["slots"][5] == 2 and a["slots"][9] == 1       # slot 6 twice, slot 10 once
    assert a["slots"][2] == 1 and a["slots"][12] == 1       # slot 3 and slot 13
    # 3x2 cells = 24 edges. The two set cells carry 6 slot edges; the other 18 are slot 0.
    assert a["slot0_edges"] == 24 - 6
    w1, w2, w3 = a["groups"]
    assert (w1["group"], w1["faces"]) == ("Wall1", 2)       # slots 3 and 5
    assert (w2["group"], w2["faces"]) == ("Wall2", 3)       # slots 6, 6 and 10
    assert (w3["group"], w3["faces"]) == ("Wall3", 1)       # slot 13
    assert w2["wallset"] == {"id": 12, "lib": "8X8DC", "set": 3, "in_library": True}
    assert w2["slots"][6] == 2 and w2["slots"][10] == 1 and w1["slots"][5] == 1


def test_faces_with_slots_readout_and_facing():
    # cell (col=2, row=1): N=0x16 (slot 6), S=0x1A (slot 10); reads as readout row,col = 1,2
    g = _area({(2, 1): (0x16, 0x00, 0x1A, 0x00)})
    faces = C.faces_with_slots(g, {6, 10})
    assert len(faces) == 2
    north = [f for f in faces if f["compass"] == "N"][0]
    south = [f for f in faces if f["compass"] == "S"][0]
    assert (north["row"], north["col"], north["facing"], north["byte"]) == (1, 2, 0, 0x16)
    assert (north["slot"], north["group"], north["facet"]) == (6, "Wall2", 0)
    assert (south["facing"], south["byte"], south["slot"], south["facet"]) == (4, 0x1A, 10, 4)


def test_entry_point_readout_matches_geo_convention():
    # geo.entry_point is (row, col, facing); the census reports the same readout.
    g = _area({})
    g.set_entry_point(0, row=1, col=2, facing=6)
    assert C.census_geo(g)["start"] == [1, 2, 6]


def test_census_folder_reads_geo_files_and_skips_bad_ones(tmp_path):
    _write_geo(str(tmp_path), "GEO010.DAT", _area({(0, 0): (0x16, 0, 0, 0)}, hdr=(5, 12, 16)))
    _write_geo(str(tmp_path), "GEO011.DAT", _area({(1, 1): (0x1A, 0, 0, 0)}, hdr=(5, 12, 13)))
    (tmp_path / "GEO012.DAT").write_bytes(b"not a geo file")
    (tmp_path / "GAME001.DAT").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("x")
    doc = C.census_folder(str(tmp_path), slots=(6, 10))
    assert sorted(doc["areas"]) == [10, 11]
    assert 12 not in doc["areas"]
    assert [s["file"] for s in doc["skipped"]] == ["GEO012.DAT"]
    assert doc["areas"][10]["groups"][1]["wall_id"] == 12
    assert {f["slot"] for f in doc["areas"][10]["faces"]} == {6}
    assert {f["slot"] for f in doc["areas"][11]["faces"]} == {10}
    only = C.census_folder(str(tmp_path), areas={11})
    assert sorted(only["areas"]) == [11]


def test_format_names_the_library_and_set_for_wall2(tmp_path):
    _write_geo(str(tmp_path), "GEO010.DAT", _area({(0, 0): (0x16, 0, 0, 0)}, hdr=(5, 12, 16)))
    doc = C.census_folder(str(tmp_path))
    text = C.format_census(doc, show_faces=False)
    assert "8X8DC set 3" in text and "8X8DB set 5" in text and "8X8DC set 7" in text
    assert "slot  6" not in text                            # faces only listed on request


def test_cli_writes_json_and_prints(tmp_path, capsys):
    _write_geo(str(tmp_path), "GEO010.DAT", _area({(0, 0): (0x16, 0, 0, 0)}, hdr=(5, 12, 16)))
    out = tmp_path / "census.json"
    rc = C.main([str(tmp_path), "--slots", "6", "--json", str(out)])
    assert rc == 0
    printed = capsys.readouterr().out
    assert "GEO010.DAT" in printed and "readout" in printed
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["areas"]["10"]["hdr_4_6"] == [5, 12, 16]


@pytest.mark.skipif(not os.path.isfile(os.path.join(PORSLICE, "GEO010.DAT")),
                    reason="PORSLICE work copy not present (data/ is git-ignored)")
def test_real_porslice_areas_10_and_11_match_the_manifests():
    doc = C.census_folder(PORSLICE, areas={10, 11}, slots=(6, 10))
    a10, a11 = doc["areas"][10], doc["areas"][11]
    if a10["hdr_4_6"] == [14, 15, 16]:
        pytest.skip("the DOS work copy holds a PoR-art build (header 14,15,16), not the stock-set slice")
    assert a10["hdr_4_6"] == [5, 12, 16] and a11["hdr_4_6"] == [5, 12, 13]
    assert a10["slots"][5] == 334 and a10["slots"][9] == 0     # slot 6 / slot A edges
    assert a11["slots"][5] == 63 and a11["slots"][9] == 7
