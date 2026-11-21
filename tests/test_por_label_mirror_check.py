"""Tests for tools/por_label_mirror_check.py (Tier B label-mirror check).

Synthetic fixtures are written to pytest's tmp_path (GEO, WALLDEF and 8X8D containers, explore
folders, render reports). The captured views in the synthetic survey are rendered by the renderer
itself, so the identity must match them exactly. The real-data test runs only when
OPENUA_POR_INSTALL names the local PoR POOLRAD folder and data/work/por-survey holds the render
report; otherwise it is skipped. No retail file is written.
"""
import hashlib
import json
import os
from pathlib import Path

import pytest

import test_por_render_view as tprv  # helpers only (its test_ functions are not imported)
import test_por_view_predict as tpp  # helpers only
import por_label_mirror_check as mlc
import por_render_view as prv
import por_view_predict as pp

ROOT = Path(__file__).resolve().parent.parent
GEO_BLOCK = "GEO2.DAX/20"
WD = {1: 2, 2: 4, 3: 1}
ZERO_BG = [[0] * prv.PIXELS for _ in range(prv.CELLS)]
POSES = [(7, 7, 0), (4, 9, 2), (10, 3, 4), (6, 6, 6), (12, 5, 2), (3, 12, 4), (9, 9, 6), (2, 2, 0)]
BY_NAME = {t.name: t for t in mlc.TRANSFORMS}
RETAIL = os.environ.get("OPENUA_POR_INSTALL")
REAL_REPORT = ROOT / "data" / "work" / "por-survey" / "render-synth-area1-GEO1_18.json"


def _synthetic_survey(tmp_path: Path):
    """A dense GEO2 block-20 install and a survey whose captures are the identity render (zero background)."""
    install, geo_bytes, _ = tpp.build_install(tmp_path, tprv.dense_geo_cells())
    sha = hashlib.sha256(geo_bytes[2:]).hexdigest()
    zero = bytes(prv.VIEW * prv.VIEW)
    probe = tpp.explore_dir(tmp_path / "probe", [(i + 1, x, y, f, zero) for i, (x, y, f) in enumerate(POSES)],
                            geo_block=GEO_BLOCK, geo_sha=sha)
    inp = prv.load_inputs(probe, install, 2, WD, False)
    assert inp["banks"], "the fixture must resolve some 8X8D tiles, or nothing is drawn"
    raws = [tprv.flatten(prv.render_view(inp["geo"], x, y, f, inp["tables"], inp["banks"], ZERO_BG))
            for (x, y, f) in POSES]
    explore = tpp.explore_dir(tmp_path / "survey", [(i + 1, x, y, f, raw) for i, ((x, y, f), raw)
                                                    in enumerate(zip(POSES, raws))],
                              geo_block=GEO_BLOCK, geo_sha=sha)
    return install, explore


def _agg(**over):
    """A totals dict for verdict(): every transform matches all 10 views, none discriminates."""
    agg = {}
    for name in mlc.TRANSFORM_NAMES:
        agg[name] = {"exact_views": 10, "views": 10, "pixels_ok": 0, "pixels_total": 0,
                     "fixed_exact_views": 10, "discriminating_views": 0, "exact_on_discriminating": 0,
                     "fixed_exact_on_discriminating": 0, "geo_cells_changed": 0}
    for name, fields in over.items():
        agg[name].update(fields)
    return agg


# ---- transforms are consistent and have the right kind -----------------------

def test_every_transform_is_consistent_with_the_walk_compass():
    for t in mlc.TRANSFORMS:
        assert mlc.transform_problems(t) == [], t.name


def test_a_mirror_that_does_not_swap_edges_is_caught():
    bad = mlc.Transform("bad_mirror", "x mirrored, edges not swapped", ((-1, 0), (0, 1)),
                        lambda x, y: (15 - x, y), lambda f: (-f) % 8,
                        {"N": "N", "E": "E", "S": "S", "W": "W"})
    assert mlc.transform_problems(bad), "an unswapped mirror must be inconsistent"


def test_kinds_are_identity_reflection_and_rotation():
    assert mlc.kind_of(BY_NAME["identity"]) == "identity"
    for name in ("mirror_x", "mirror_y", "transpose"):
        assert mlc.kind_of(BY_NAME[name]) == "reflection", name
    for name in ("rotate_180", "rotate_90"):
        assert mlc.kind_of(BY_NAME[name]) == "rotation", name


def test_mirror_and_rotate_180_are_involutions_on_the_map():
    geo = tprv.dense_geo()
    for name in ("mirror_x", "mirror_y", "rotate_180", "transpose"):
        t = BY_NAME[name]
        assert mlc.transform_geo(mlc.transform_geo(geo, t), t) == geo, name


def test_mirror_x_carries_a_known_wall_to_the_mirrored_cell_and_edge():
    geo = tprv.dense_geo()
    g = mlc.transform_geo(geo, BY_NAME["mirror_x"])
    assert g[(15 - 3, 5)]["E"] == geo[(3, 5)]["W"]
    assert g[(15 - 3, 5)]["W"] == geo[(3, 5)]["E"]
    assert g[(15 - 3, 5)]["N"] == geo[(3, 5)]["N"]


@pytest.mark.parametrize("name,facing,want", [
    ("mirror_x", 2, 6), ("mirror_x", 0, 0), ("mirror_x", 4, 4), ("mirror_x", 6, 2),
    ("mirror_y", 0, 4), ("mirror_y", 2, 2), ("rotate_180", 0, 4), ("rotate_180", 6, 2),
    ("transpose", 0, 6), ("transpose", 2, 4), ("transpose", 4, 2), ("transpose", 6, 0),
    ("rotate_90", 0, 2), ("rotate_90", 2, 4),
])
def test_cardinal_facings_map_as_the_compass_says(name, facing, want):
    assert BY_NAME[name].face(facing) == want


def test_transform_view_moves_the_pose_and_keeps_the_capture():
    v = {"seq": 1, "x": 3, "y": 5, "facing": 2, "raw": b"abc"}
    out = mlc.transform_view(v, BY_NAME["mirror_x"])
    assert (out["x"], out["y"], out["facing"]) == (12, 5, 6)
    assert out["raw"] == b"abc" and out["seq"] == 1


# ---- rotations are invariances of the walk; reflections are not --------------

def test_rotations_leave_the_predicted_walk_unchanged_on_a_dense_map():
    geo = tprv.dense_geo()
    tables = tpp.wd_tables()
    for name in ("rotate_180", "rotate_90"):
        t = BY_NAME[name]
        g = mlc.transform_geo(geo, t)
        for (x, y, f) in POSES:
            vt = mlc.transform_view({"x": x, "y": y, "facing": f}, t)
            base = pp.predict_ids(geo, x, y, f, prv.OFFMAP, wd=tables, piece9_start=prv.PIECE9)
            moved = pp.predict_ids(g, vt["x"], vt["y"], vt["facing"], prv.OFFMAP, wd=tables,
                                   piece9_start=prv.PIECE9)
            assert moved == base, (name, x, y, f)


def test_a_reflection_can_change_the_predicted_walk_on_a_dense_map():
    geo = tprv.dense_geo()
    tables = tpp.wd_tables()
    g = mlc.transform_geo(geo, BY_NAME["mirror_x"])
    changed = 0
    for (x, y, f) in POSES:
        vt = mlc.transform_view({"x": x, "y": y, "facing": f}, BY_NAME["mirror_x"])
        base = pp.predict_ids(geo, x, y, f, prv.OFFMAP, wd=tables, piece9_start=prv.PIECE9)
        moved = pp.predict_ids(g, vt["x"], vt["y"], vt["facing"], prv.OFFMAP, wd=tables, piece9_start=prv.PIECE9)
        changed += moved != base
    assert changed > 0, "the test must be able to discriminate, or it proves nothing"


# ---- the synthetic survey ----------------------------------------------------

def test_identity_reproduces_the_renderer_and_rotations_are_invariant(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    rep = mlc.check_survey(explore, install, 2, WD)
    t = rep["transforms"]
    assert rep["views"] == len(POSES)
    assert t["identity"]["exact_views"] == len(POSES)
    assert t["identity"]["discriminating_views"] == 0
    for name in ("rotate_180", "rotate_90"):
        assert t[name]["discriminating_views"] == 0, name
        assert t[name]["exact_views"] == len(POSES), name
    # the identity agrees with the existing report generator on the same inputs
    assert prv.run(explore, install, 2, WD)["totals"]["exact_views"] == len(POSES)


def test_a_reflection_matches_fewer_captures_than_the_identity(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    rep = mlc.check_survey(explore, install, 2, WD)
    for name in ("mirror_x", "mirror_y", "transpose"):
        r = rep["transforms"][name]
        assert r["discriminating_views"] > 0, name
        assert r["exact_views"] < len(POSES), name
        assert r["exact_on_discriminating"] <= r["discriminating_views"], name


def test_an_inconsistent_transform_refuses_the_survey(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    bad = mlc.Transform("bad_mirror", "x mirrored, edges not swapped", ((-1, 0), (0, 1)),
                        lambda x, y: (15 - x, y), lambda f: (-f) % 8,
                        {"N": "N", "E": "E", "S": "S", "W": "W"})
    with pytest.raises(mlc.Refusal, match="inconsistent"):
        mlc.check_survey(explore, install, 2, WD, transforms=(bad,))


def test_walk_flip_equal_is_reported_only_for_mirror_x(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    rep = mlc.check_survey(explore, install, 2, WD)
    assert rep["transforms"]["mirror_x"]["walk_flip_equal_views"] is not None
    assert rep["transforms"]["mirror_y"]["walk_flip_equal_views"] is None


def test_captured_asymmetry_counts_views_that_differ_from_their_flip(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    rep = mlc.check_survey(explore, install, 2, WD)
    assert 0 <= rep["captured_asymmetric_views"] <= len(POSES)
    flat = bytes(prv.VIEW * prv.VIEW)
    assert mlc._hflip(flat) == flat


# ---- verdict rule --------------------------------------------------------------

def test_verdict_confirmed_when_identity_matches_all_and_reflections_do_not_discriminate_well():
    agg = _agg(mirror_x={"exact_views": 3, "discriminating_views": 4, "exact_on_discriminating": 0,
                         "fixed_exact_on_discriminating": 0},
               mirror_y={"exact_views": 3, "discriminating_views": 4, "exact_on_discriminating": 0,
                         "fixed_exact_on_discriminating": 0})
    v = mlc.verdict(agg)
    assert v["label"] == "confirmed"
    assert v["identity_exact_views"] == 10 and v["views"] == 10


def test_verdict_contradicted_when_a_reflection_beats_the_identity():
    agg = _agg(identity={"exact_views": 9}, mirror_x={"exact_views": 10})
    assert mlc.verdict(agg)["label"] == "contradicted"


def test_verdict_ambiguous_when_the_identity_misses_views():
    agg = _agg(identity={"exact_views": 8}, mirror_x={"exact_views": 5}, mirror_y={"exact_views": 5},
               transpose={"exact_views": 5})
    assert mlc.verdict(agg)["label"] == "ambiguous"


def test_verdict_ambiguous_when_a_reflection_matches_most_of_what_it_changes():
    agg = _agg(mirror_x={"exact_views": 6, "discriminating_views": 4, "exact_on_discriminating": 3,
                         "fixed_exact_on_discriminating": 3})
    assert mlc.verdict(agg)["label"] == "ambiguous"


def test_verdict_ambiguous_when_a_rotation_discriminates():
    agg = _agg(rotate_90={"discriminating_views": 1})
    v = mlc.verdict(agg)
    assert v["label"] == "ambiguous" and "rotation" in v["why"]


def test_aggregate_sums_per_survey_records():
    s1 = {"views": 2, "transforms": {n: {k: 1 for k in mlc._SUM_KEYS} for n in mlc.TRANSFORM_NAMES}}
    s2 = {"views": 3, "transforms": {n: {k: 2 for k in mlc._SUM_KEYS} for n in mlc.TRANSFORM_NAMES}}
    agg = mlc.aggregate([s1, s2])
    assert agg["mirror_x"]["exact_views"] == 3 and agg["mirror_x"]["views"] == 5


# ---- render report input -------------------------------------------------------

def _render_report(path: Path, survey: str, spill=False):
    doc = {"schema": "openua.por-render-view", "survey": survey,
           "inputs": {"area": 2, "wd_spill": spill,
                      "wallsets": {"1": {"block": 2}, "2": {"block": 4}, "3": {"block": None}}}}
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_load_spec_reads_area_sets_spill_and_folder(tmp_path):
    rpt = _render_report(tmp_path / "render-s.json", "s1")
    spec = mlc.load_spec(rpt, None)
    assert spec["survey"] == "s1" and spec["area"] == 2 and spec["spill"] is False
    assert spec["wd_sets"] == {1: 2, 2: 4, 3: None}
    assert spec["explore_dir"] == tmp_path / "s1"


def test_load_spec_refuses_a_non_render_report_and_a_path_like_name(tmp_path):
    bad = tmp_path / "x.json"
    bad.write_text(json.dumps({"schema": "something-else"}), encoding="utf-8")
    with pytest.raises(mlc.Refusal, match="por-render-view"):
        mlc.load_spec(bad, None)
    nested = _render_report(tmp_path / "n.json", "a/b")
    with pytest.raises(mlc.Refusal, match="plain survey name"):
        mlc.load_spec(nested, None)


def test_cli_writes_json_and_markdown_without_absolute_paths(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    rpt = _render_report(tmp_path / "render-survey.json", explore.name)
    out = tmp_path / "out"
    rc = mlc.main(["--install", str(install), "--render-report", str(rpt), "--out", str(out)])
    assert rc == 0
    js = (out / mlc.JSON_NAME).read_text(encoding="utf-8")
    md = (out / mlc.MD_NAME).read_text(encoding="utf-8")
    assert str(tmp_path) not in js and str(tmp_path) not in md and str(install) not in js
    rep = json.loads(js)
    assert rep["schema"] == "openua.por-label-mirror-check" and rep["hypothesis"] is True
    assert rep["playable"] is False and rep["tier"] == "B"
    assert rep["verdict"]["label"] in mlc.VERDICTS
    assert "Verdict" in md and "playable: false" in md
    assert "playable: false" in capsys.readouterr().out


def test_cli_is_byte_identical_across_two_runs(tmp_path):
    install, explore = _synthetic_survey(tmp_path)
    rpt = _render_report(tmp_path / "render-survey.json", explore.name)
    args = ["--install", str(install), "--render-report", str(rpt)]
    assert mlc.main(args + ["--out", str(tmp_path / "a")]) == 0
    assert mlc.main(args + ["--out", str(tmp_path / "b")]) == 0
    for name in (mlc.JSON_NAME, mlc.MD_NAME):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_cli_refuses_output_inside_the_install(tmp_path, capsys):
    install, explore = _synthetic_survey(tmp_path)
    rpt = _render_report(tmp_path / "render-survey.json", explore.name)
    rc = mlc.main(["--install", str(install), "--render-report", str(rpt), "--out", str(install / "o")])
    assert rc == 2 and "inside the install folder" in capsys.readouterr().err


def test_cli_refuses_a_missing_survey_folder(tmp_path, capsys):
    install, _ = _synthetic_survey(tmp_path)
    rpt = _render_report(tmp_path / "render-nope.json", "not-there")
    rc = mlc.main(["--install", str(install), "--render-report", str(rpt)])
    assert rc == 2 and "refused" in capsys.readouterr().err


# ---- real data (skipped without the retail install and the survey data) ------

@pytest.mark.skipif(not (RETAIL and REAL_REPORT.is_file()),
                    reason="set OPENUA_POR_INSTALL to the PoR POOLRAD folder and run the render on data/work")
def test_real_area1_identity_matches_its_render_report_and_reflections_do_not():
    rep_json = json.loads(REAL_REPORT.read_text(encoding="utf-8"))
    spec = mlc.load_spec(REAL_REPORT, None)
    rep = mlc.run(Path(RETAIL), [spec])
    ident = rep["totals"]["by_transform"]["identity"]
    assert ident["exact_views"] == rep_json["totals"]["exact_views"] == rep_json["totals"]["views"]
    for name in ("mirror_x", "mirror_y", "transpose"):
        assert rep["totals"]["by_transform"][name]["exact_views"] < ident["exact_views"], name
    for name in ("rotate_180", "rotate_90"):
        assert rep["totals"]["by_transform"][name]["discriminating_views"] == 0, name
