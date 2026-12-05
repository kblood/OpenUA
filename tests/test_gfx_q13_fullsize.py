"""Tests for tools/gfx_q13_fullsize.py (G-ART round Q, T-Q13): the full-size config copy for areas 1 and 4, the
Q-D5 facts read from the config, and the read-back of the built masters. The config copy and the facts are
pure file reads and run everywhere. The master, design and compare checks run only when the T-Q13 build
(data/work/gfx-q2/t-q13/build) and the reference folders exist; they skip otherwise. Nothing here writes
outside a tmp folder, except that the driver's own run writes data/work/gfx-q2/t-q13 when it is invoked.

    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" \
        python -m pytest tests/test_gfx_walls_validate.py tests/test_gfx_q3_hang_compare.py tests/test_gfx_q13_fullsize.py -q
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_build_module as bm  # noqa: E402
import gfx_q13_fullsize as Q  # noqa: E402
import gfx_walls_validate as wv  # noqa: E402

SHIPPED = ROOT / "tools" / "gfx_build_module.json"


def _cfg():
    return json.loads(SHIPPED.read_text(encoding="utf-8"))


def test_shipped_config_still_cropped_for_areas_1_and_4():
    cfg = _cfg()
    assert cfg["areas"]["1"]["mode"] == "cropped"
    assert cfg["areas"]["4"]["mode"] == "cropped"


def test_config_copy_changes_only_areas_1_and_4(tmp_path):
    dst = tmp_path / "copy.json"
    rep = Q.make_config_copy(SHIPPED, dst)
    assert rep["shipped_unchanged"] is True
    assert rep["shipped_sha256_before"] == rep["shipped_sha256_after"]
    assert set(rep["changed"]) == {1, 4}
    new = json.loads(dst.read_text(encoding="utf-8"))
    old = _cfg()
    assert new["areas"]["1"]["mode"] == "full" and new["areas"]["4"]["mode"] == "full"
    for a in old["areas"]:
        if a in ("1", "4"):
            continue
        assert new["areas"][a] == old["areas"][a], "area %s changed" % a
    assert new["walls"] == old["walls"] and new["backdrop"] == old["backdrop"]
    # the copy is a valid config for the build tool (refusals are checked by load_config)
    bm.load_config(dst)


def test_config_copy_is_idempotent_when_already_full(tmp_path):
    first = tmp_path / "a.json"
    Q.make_config_copy(SHIPPED, first)
    second = tmp_path / "b.json"
    rep = Q.make_config_copy(first, second)
    assert rep["changed"] == {}
    assert json.loads(second.read_text(encoding="utf-8"))["areas"]["1"]["mode"] == "full"


def test_qd5_facts_from_shipped_config():
    facts = Q.qd5_facts(_cfg())
    assert facts[1]["design_name"] == "POR1B18.DSN"
    assert facts[1]["start_arg"] == "7,4,4"
    assert facts[1]["wd_sets"] == "1,3,5"
    assert facts[1]["survey_dir"] == "data/work/por-survey/synth-area1-GEO1_18"
    assert facts[4]["design_name"] == "POR4B21.DSN"
    assert facts[4]["start_arg"] == "11,8,4"
    assert facts[4]["wd_sets"] == "1,5,9"
    assert facts[4]["survey_dir"] == "data/work/por-survey/synth-area4-GEO4_21"


def test_qd5_design_and_survey_folders_exist():
    for a, f in Q.qd5_facts(_cfg()).items():
        design = Q.REF_DESIGNS.get("p11-area%d" % a)
        if design is None or not design.is_dir():
            pytest.skip("P11 design folder not present: %s" % design)
        assert (design / "GEO005.DAT").is_file()
        assert (design / "GAME001.DAT").is_file()
        survey = ROOT / f["survey_dir"]
        if not survey.is_dir():
            pytest.skip("survey folder not present: %s" % survey)
        assert (survey / "predict.json").is_file()


def test_build_refuses_out_outside_data(tmp_path):
    if "data" in [p.lower() for p in tmp_path.parts]:
        pytest.skip("tmp path itself contains a data folder")
    with pytest.raises(bm.Refusal):
        bm.check_out(tmp_path / "out")


def test_driver_writes_only_under_t_q13():
    assert Q.RESULTS == ROOT / "data" / "work" / "gfx-q2" / "t-q13"
    for p in (Q.BUILD_OUT, Q.VALIDATE_OUT, Q.COMPARE_OUT, Q.COPY_CONFIG):
        assert Q.RESULTS in p.parents
    assert "frua-dos" not in str(Q.RESULTS)


def test_built_masters_validate_with_zero_problems():
    paths = list(Q.master_paths().values())
    if not all(p.is_file() for p in paths):
        pytest.skip("T-Q13 masters not built yet: %s" % paths)
    for p in paths:
        rep = wv.validate(p.read_bytes(), str(p))
        assert rep["problems"] == [], (p, rep["problems"])
        assert len(rep["sets"]) == 7


def test_area1_full_master_equals_area3_full_master():
    """MEAS, not a rule: area 1 and area 3 share group blocks [1,3,5] in the config, so the same bytes."""
    a1 = Q.master_paths()[1]
    a3 = Q.REF_MASTERS["full3"]
    if not (a1.is_file() and a3.is_file()):
        pytest.skip("masters not present")
    assert Q.sha256(a1) == Q.sha256(a3)
    assert _cfg()["areas"]["1"]["group_blocks"] == _cfg()["areas"]["3"]["group_blocks"]


def test_compare_output_lists_both_new_masters():
    js = Q.COMPARE_OUT / "gfx_q3_hang_compare.json"
    if not js.is_file():
        pytest.skip("compare not run yet")
    text = js.read_text(encoding="utf-8")
    assert "q13-area1-full" in text and "q13-area4-full" in text
