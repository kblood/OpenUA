"""Tests for tools/por_locked_door_census.py (read-only passability census).

Synthetic fixtures (geo.Geo.blank) cover the counting, the boundary, the shared-edge
pairing and the CLI refusals. The real-design check reads HEIRS.DSN and TUTORIAL.DSN
under OPENUA_FRUA_DOS and skips when that folder is absent.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import geo as G  # noqa: E402
import por_locked_door_census as C  # noqa: E402

FRUA_ENV = "OPENUA_FRUA_DOS"


def _blank(w, h):
    return G.Geo.blank(w, h)


def _folder_with(tmp_path: Path, files: dict) -> Path:
    d = tmp_path / "HEIRS.DSN"
    d.mkdir()
    for name, data in files.items():
        (d / name).write_bytes(data)
    return d


# ---- counting ----------------------------------------------------------------------

def test_histogram_counts_in_bounds_edges_only():
    g = _blank(3, 2)
    g.set_cell(0, 0, walls=(0x21, 0, 0, 0))          # passability 2 on N
    r = C.census_geo(g)
    assert r["edges"] == 3 * 2 * 4
    assert r["passability_hist"][2] == 1
    assert r["passability_hist"][0] == 3 * 2 * 4 - 1
    assert sum(r["passability_hist"]) == r["edges"]


def test_untextured_edges_are_counted_by_low_nibble():
    g = _blank(2, 2)
    g.set_cell(1, 1, walls=(0xF0, 0x0F, 0, 0))       # 15 with texture 0, 0 with texture 15
    r = C.census_geo(g)
    assert r["passability_hist"][15] == 1
    assert r["untextured_passability_hist"][15] == 1
    # Every blank edge is untextured; the one 0x0F edge (passability 0, texture 15) is not.
    assert r["untextured_passability_hist"][0] == r["passability_hist"][0] - 1


def test_boundary_edges_are_the_off_map_neighbours():
    # Every edge whose neighbour lies off the map: 2 * (width + height), pairing-independent.
    for pairing in C.PAIRINGS:
        r = C.census_geo(_blank(3, 2), pairing)
        assert r["boundary_edges"] == 2 * (3 + 2), pairing


def test_census_never_changes_the_geo():
    g = _blank(4, 3)
    g.set_cell(2, 1, walls=(0x21, 0xE1, 0x2A, 0xF0), special=5, zone=2)
    before = g.build()
    C.census_geo(g)
    C.census_geo(g, "transposed")
    assert g.build() == before


# ---- shared-edge pairing -----------------------------------------------------------

def _door_pair_geo():
    """2x2 map. Cell (col 1, row 0) has passability 2 on N; cell (col 0, row 0) has 2 on S.
    Under the coord-audit pairing N of (1,0) is (0,0), so this is one agreeing pair."""
    g = _blank(2, 2)
    g.set_cell(1, 0, walls=(0x21, 0, 0, 0))
    g.set_cell(0, 0, walls=(0, 0, 0x21, 0))
    return g


def test_coord_audit_pairing_matches_opposite_sides():
    r = C.census_geo(_door_pair_geo(), "coord-audit")
    assert r["door_class_pairs"] == {"2|2": 1}
    assert r["shared_pairs_agree"] >= 1
    assert r["shared_pairs_disagree"] == r["shared_pairs"] - r["shared_pairs_agree"]


def test_transposed_pairing_does_not_see_that_pair():
    # Under the transposed reading N of (1,0) is (1,-1), off the map, so the 2|2 pair
    # vanishes. The other side of that edge is then read from (0,1): N of (0,1) is (0,0),
    # whose S edge is passability 2 against a blank 0.
    r = C.census_geo(_door_pair_geo(), "transposed")
    assert "2|2" not in r["door_class_pairs"]
    assert r["door_class_pairs"] == {"0|2": 1}


def test_disagreeing_sides_are_listed_by_value_pair():
    g = _blank(2, 1)
    g.set_cell(1, 0, walls=(0xF0, 0, 0, 0))        # 15 on the N side of (1,0)
    # (1,0) N neighbour is (0,0): its S side stays passability 0.
    r = C.census_geo(g, "coord-audit")
    assert r["disagree_value_pairs"].get("0|15") == 1
    assert r["shared_pairs_disagree"] == 1


# ---- design folders ----------------------------------------------------------------

def test_census_design_reads_geo_files_and_names_a_refused_one(tmp_path):
    good = _blank(4, 4)
    good.set_cell(0, 0, walls=(0x21, 0, 0, 0))
    folder = _folder_with(tmp_path, {
        "GEO001.DAT": good.build(),
        "GEO002.DAT": b"not a geo",
        "GAME001.DAT": b"ignored",
    })
    d = C.census_design(folder)
    assert sorted(d["areas"]) == ["GEO001.DAT"]
    assert sorted(d["errors"]) == ["GEO002.DAT"]
    assert d["areas"]["GEO001.DAT"][C.PRIMARY]["passability_hist"][2] == 1


def test_totals_add_up_over_every_area(tmp_path):
    d1 = tmp_path / "one" / "HEIRS.DSN"
    d2 = tmp_path / "two" / "TUTORIAL.DSN"
    for d in (d1, d2):
        d.mkdir(parents=True)
        (d / "GEO001.DAT").write_bytes(_blank(3, 3).build())
    c = C.census([d1, d2])
    t = c["totals"][C.PRIMARY]
    assert t["areas"] == 2
    assert t["in_bounds_edges"] == 2 * 3 * 3 * 4
    assert t["passability_hist"][0] == t["in_bounds_edges"]
    assert c["playable"] is False


# ---- CLI ---------------------------------------------------------------------------

def test_cli_refuses_with_no_designs_and_no_env(monkeypatch, capsys):
    monkeypatch.delenv(FRUA_ENV, raising=False)
    assert C.main([]) == 2
    assert "set %s or pass --design" % FRUA_ENV in capsys.readouterr().err


def test_cli_refuses_a_missing_design_folder(tmp_path, capsys):
    assert C.main(["--design", str(tmp_path / "NOPE.DSN"), "--out", str(tmp_path / "data")]) == 2
    assert "design folder not found" in capsys.readouterr().err


def test_cli_refuses_an_output_outside_data_and_writes_nothing(tmp_path, capsys):
    d = _folder_with(tmp_path, {"GEO001.DAT": _blank(2, 2).build()})
    out = tmp_path / "elsewhere"
    assert C.main(["--design", str(d), "--out", str(out)]) == 2
    assert not out.exists()


def test_cli_writes_json_and_markdown_under_data(tmp_path, capsys):
    d = _folder_with(tmp_path, {"GEO001.DAT": _blank(3, 2).build()})
    out = tmp_path / "data" / "census"
    assert C.main(["--design", str(d), "--out", str(out)]) == 0
    doc = json.loads((out / "census.json").read_text(encoding="utf-8"))
    assert doc["playable"] is False
    assert doc["totals"][C.PRIMARY]["areas"] == 1
    md = (out / "census.md").read_text(encoding="utf-8")
    assert "`playable: false`" in md
    assert "coord-audit" in md
    assert "playable: false" in capsys.readouterr().out


def test_census_is_repeatable_byte_for_byte(tmp_path):
    d = _folder_with(tmp_path, {"GEO001.DAT": _blank(3, 3).build()})
    a, b = tmp_path / "data" / "a", tmp_path / "data" / "b"
    assert C.main(["--design", str(d), "--out", str(a)]) == 0
    assert C.main(["--design", str(d), "--out", str(b)]) == 0
    for name in ("census.json", "census.md"):
        assert (a / name).read_bytes() == (b / name).read_bytes()


# ---- real designs (skip when the install is absent) --------------------------------

def _real_designs():
    root = os.environ.get(FRUA_ENV)
    if not root:
        return None
    folders = [Path(root) / n for n in C.DEFAULT_DESIGNS]
    return folders if all(f.is_dir() for f in folders) else None


@pytest.mark.skipif(_real_designs() is None,
                    reason="%s not set or HEIRS.DSN/TUTORIAL.DSN absent" % FRUA_ENV)
def test_real_designs_coord_audit_pairing_agrees_far_more_than_transposed():
    c = C.census(_real_designs())
    p = c["totals"]["coord-audit"]
    t = c["totals"]["transposed"]
    assert p["shared_pairs"] == t["shared_pairs"] > 0
    assert p["shared_pairs_agree"] / p["shared_pairs"] > 0.9
    assert t["shared_pairs_agree"] < p["shared_pairs_agree"]
    # Locked-door nibble 2 is present in shipped FRUA designs.
    assert p["passability_hist"][2] > 0
