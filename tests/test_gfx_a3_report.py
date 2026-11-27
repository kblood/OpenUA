"""Tests for G-ART A3: tools/gfx_a3_report.py (coverage, sharing, id plan, manifests, contact sheet) and the
group_blocks option of tools/gfx_wallset_build.py.

Synthetic sets for the logic (no PoR install, no FRUA file). Two checks read data/work and are skipped when it is
absent: the nine-distinct-sets count over the built areas, and that group_blocks=(1,1,1) equals the A1 default.
Run: python -m pytest tests/test_gfx_a3_report.py -q"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_a3_report as a3  # noqa: E402
import gfx_wallset_build as wb  # noqa: E402

REAL = ROOT / "data" / "work" / "gfx-a3"
PORINST = Path("G:/Games/Pool of Radiance/POOLRAD")


def _keys(tag):
    """47 synthetic piece keys for one set, distinct per tag."""
    return ["%s-%02d" % (tag, i) for i in range(1, wb.PIECES + 1)]


def _area(tag_by_group):
    groups = {}
    for g in (1, 2, 3):
        keys = _keys(tag_by_group[g])
        groups[g] = {"set_key": a3.set_key(keys), "piece_keys": keys, "facets": a3.facet_arts(keys)}
    return {"folder": "x", "build": {"group_blocks": [1, 2, 3]}, "coverage": {"own_written_exact": 6},
            "groups": groups}


def test_facet_arts_pick_the_ten_pieces_of_each_facet():
    keys = _keys("s")
    fa = a3.facet_arts(keys)
    assert fa[0] == tuple(keys[wb.near_index(0, d) - 1] for d in wb.DEPTHS)
    assert len(fa) == wb.FACETS and all(len(v) == 10 for v in fa.values())


def test_sharing_and_unique_sets_from_synthetic_areas():
    areas = {1: _area({1: "a", 2: "b", 3: "c"}), 2: _area({1: "a", 2: "d", 3: "c"})}
    rep = a3.analyse(areas)
    assert rep["distinct_sets_total"] == 4            # a, b, c, d
    p1, p2 = rep["per_area"][1], rep["per_area"][2]
    assert p1["unique_sets"] == [2] and p2["unique_sets"] == [2]
    assert p1["shared_with_areas"][1] == [2] and p1["shared_with_areas"][3] == [2]
    assert p1["set_ids"][1] == p2["set_ids"][1]        # shared set, one id
    assert p1["set_ids"][2] != p2["set_ids"][2]        # distinct sets, distinct ids


def test_id_plan_uses_dc_ids_first_then_db_ids():
    areas = {1: _area({1: "a", 2: "b", 3: "c"})}
    rep = a3.analyse(areas)
    assert [rep["per_area"][1]["set_ids"][g] for g in (1, 2, 3)] == [10, 11, 12]


def test_more_than_sixteen_distinct_sets_is_refused():
    areas = {}
    for a in range(1, 7):   # 6 areas x 3 distinct sets = 18 > 16
        areas[a] = _area({1: "a%d1" % a, 2: "a%d2" % a, 3: "a%d3" % a})
    with pytest.raises(a3.Refusal):
        a3.analyse(areas)


def test_manifest_is_identity_wall_bindings_with_the_planned_ids():
    man = a3.manifest_for(4, {1: 15, 2: 16, 3: 1})
    assert man["art_sets"] == [15, 16, 1]
    assert man["wall_bindings"] == {str(s): s for s in range(1, 16)}


def test_out_folder_must_be_under_data(tmp_path):
    assert a3.main(["--builds", str(tmp_path), "--out", str(tmp_path / "x")]) == 2


def test_contact_sheet_is_written_from_the_builder_sheets(tmp_path):
    pil = pytest.importorskip("PIL.Image")
    folders = {}
    for a in (1, 2):
        d = tmp_path / ("area-%d" % a)
        d.mkdir()
        im = pil.new("RGB", (40, 20), (200, 30 * a, 30))
        im.save(d / "corridor-sheet.png")
        folders[a] = d
    out = tmp_path / "data" / "contact-sheet.png"
    a3.contact_sheet(folders, out)
    assert out.is_file()
    assert pil.open(out).size[0] > 40


@pytest.mark.skipif(not (REAL / "area-1" / "build.json").exists(), reason="A3 builds (data/work) absent")
def test_real_builds_give_nine_distinct_wall_sets():
    areas = {}
    for p in sorted(REAL.glob("area-*")):
        if (p / "build.json").is_file():
            areas[int(p.name.split("-")[1])] = a3.load_area(p)
    rep = a3.analyse(areas)
    assert rep["distinct_sets_total"] == 9
    assert sorted(areas) == [1, 2, 3, 4, 6, 8]
    assert rep["per_area"][1]["set_ids"] == rep["per_area"][3]["set_ids"]   # areas 1 and 3 carry the same sets


@pytest.mark.skipif(not PORINST.exists(), reason="PoR install absent")
def test_group_blocks_all_one_equals_the_a1_default(tmp_path):
    out_a = tmp_path / "data" / "a"
    out_b = tmp_path / "data" / "b"
    ref = ROOT / "data" / "work" / "por-openua-areatest-20261117a" / "8X8DB.ctl"
    if not ref.exists():
        pytest.skip("stock reference set absent")
    wb.build(PORINST, 2, 1, 0, ref, 5, out_a)
    wb.build(PORINST, 2, 1, 0, ref, 5, out_b, group_blocks=[1, 1, 1])
    for g in (1014, 1015, 1016):
        assert (out_a / "perid" / ("8x8d%d.ctl" % g)).read_bytes() == (out_b / "perid" / ("8x8d%d.ctl" % g)).read_bytes()
    assert "group_blocks" in json.loads((out_b / "build.json").read_text(encoding="utf-8"))
    assert "group_blocks" not in json.loads((out_a / "build.json").read_text(encoding="utf-8"))


def test_group_blocks_needs_three_blocks(tmp_path):
    with pytest.raises(wb.Refusal):
        wb.build(Path("nowhere"), 2, 1, 0, Path("nowhere.ctl"), 5, tmp_path / "data" / "z", group_blocks=[1, 2])
