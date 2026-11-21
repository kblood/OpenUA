"""Tests for tools/por_geo_all_map_group.py (TEST-ONLY all-map container plan).

All inputs are synthetic: the smoke folder comes from the real
por_geo_manifest.py -> por_geo_smoke_plan.py chain over a synthetic install
(helpers from test_por_geo_smoke_plan.py). Tampered inputs are copies of that
folder with one field edited. Nothing here reads the retail install.
"""
import hashlib
import itertools
import json
import os
import re
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_geo_all_map_group as ag  # noqa: E402
import por_geo_smoke_plan as sp  # noqa: E402
import por_pipeline as pp  # noqa: E402
import por_map as pm  # noqa: E402
from test_por_geo_smoke_plan import _produce, TEST_ENTRY, REPO_ROOT  # noqa: E402

SMOKE_NAME = sp.SMOKE_FILE
PLAN_NAME = sp.PLAN_FILE
_SEQ = itertools.count()


@pytest.fixture(scope="module")
def smoke_dir(tmp_path_factory):
    """A real 29-block smoke folder (manifest -> smoke plan), built once."""
    base = tmp_path_factory.mktemp("allmap")
    manifest = _produce(base)
    out = base / "smoke"
    sp.run(manifest, out)
    assert (out / SMOKE_NAME).is_file() and (out / PLAN_NAME).is_file()
    return out


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _copy(src: Path, dst: Path, plan_mut=None, smoke_mut=None, fix_sha=True,
          plan_text=None):
    """Copy the smoke folder with one edit. fix_sha keeps the plan hash consistent."""
    dst.mkdir(parents=True, exist_ok=True)
    plan_raw = (src / PLAN_NAME).read_bytes()
    smoke = json.loads((src / SMOKE_NAME).read_text(encoding="utf-8"))
    if plan_text is not None:
        plan_raw = plan_text.encode("utf-8")
    elif plan_mut is not None:
        plan = json.loads(plan_raw.decode("utf-8"))
        plan_mut(plan)
        plan_raw = (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode("utf-8")
    if smoke_mut is not None:
        smoke_mut(smoke)
    if fix_sha:
        smoke["plan"]["sha256"] = hashlib.sha256(plan_raw).hexdigest()
    (dst / PLAN_NAME).write_bytes(plan_raw)
    (dst / SMOKE_NAME).write_bytes(
        (json.dumps(smoke, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    return dst / SMOKE_NAME


def _tree(folder: Path):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*"))


# --------------------------------------------------------------------------
# Full run and shape
# --------------------------------------------------------------------------

def test_full_run_one_grouped_design_with_29_invented_areas(smoke_dir, tmp_path):
    out = tmp_path / "bundle"
    m = ag.run(smoke_dir / SMOKE_NAME, out)
    plan = _load(out / PLAN_NAME)
    assert set(plan) == {"schema", "version", "designs"}
    assert len(plan["designs"]) == 1
    g = plan["designs"][0]
    assert set(g) == {"name", "title", "start_area", "start_entry", "areas"}
    assert g["name"] == ag.GROUP_NAME
    assert re.fullmatch(r"[A-Z0-9_]{1,8}", g["name"])
    assert [a["area"] for a in g["areas"]] == list(range(1, 30))
    assert g["start_area"] == 1 and g["start_entry"] == 1
    assert "invented" in g["title"].lower()
    assert m["summary"]["areas_planned"] == 29
    assert m["summary"]["groups_planned"] == 1


def test_every_source_block_appears_exactly_once(smoke_dir, tmp_path):
    out = tmp_path / "bundle"
    ag.run(smoke_dir / SMOKE_NAME, out)
    smoke = _load(smoke_dir / SMOKE_NAME)
    g = _load(out / PLAN_NAME)["designs"][0]
    table_pos = sorted((r["geo"], r["index"]) for r in smoke["designs"])
    area_pos = sorted((a["geo"], a["index"]) for a in g["areas"])
    assert len(table_pos) == len(set(table_pos)) == 29
    assert area_pos == table_pos
    assert len(set(area_pos)) == 29
    # every source design name is recorded exactly once in the manifest table
    man = _load(out / ag.MANIFEST_FILE)
    assert sorted(r["source_design"] for r in man["areas"]) == \
        sorted(r["name"] for r in smoke["designs"])


def test_pipeline_loader_accepts_the_grouped_plan(smoke_dir, tmp_path):
    out = tmp_path / "bundle"
    ag.run(smoke_dir / SMOKE_NAME, out)
    rows, sha = pp.load_plan(out / PLAN_NAME)
    assert sha is not None
    assert len(rows) == 1
    row = rows[0]
    assert row["kind"] == pp.GROUP_KIND
    assert len(row["areas"]) == 29
    assert row["start_area"] in {a["area"] for a in row["areas"]}
    assert row["start_entry"] == 1
    for a in row["areas"]:
        assert a["entry"] == (13, 8)
        assert a["facing"] == "east"
        # FACINGS encodes the engine's cardinals as N=0/E=2/S=4/W=6 (por_map.py,
        # pinned by test_por_map.py; geo.py set_passage uses the same values).
        assert pm.FACINGS[a["facing"]] == 2
        assert 1 <= a["area"] <= 999


def test_manifest_is_path_free_and_labelled_test_only(smoke_dir, tmp_path):
    out = tmp_path / "bundle"
    ag.run(smoke_dir / SMOKE_NAME, out)
    for name in (PLAN_NAME, ag.MANIFEST_FILE):
        text = (out / name).read_text(encoding="utf-8")
        assert not re.search(r"[A-Za-z]:[\\/]", text)
        assert str(tmp_path) not in text
        assert str(smoke_dir) not in text


# --------------------------------------------------------------------------
# Determinism
# --------------------------------------------------------------------------

def test_same_input_gives_byte_identical_output(smoke_dir, tmp_path):
    a = tmp_path / "a"
    b = tmp_path / "b"
    ag.run(smoke_dir / SMOKE_NAME, a)
    ag.run(smoke_dir / SMOKE_NAME, b)
    for name in (PLAN_NAME, ag.MANIFEST_FILE):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_copied_input_gives_byte_identical_output(smoke_dir, tmp_path):
    copy = _copy(smoke_dir, tmp_path / "copy")
    a = tmp_path / "a"
    b = tmp_path / "b"
    ag.run(smoke_dir / SMOKE_NAME, a)
    ag.run(copy, b)
    for name in (PLAN_NAME, ag.MANIFEST_FILE):
        assert (a / name).read_bytes() == (b / name).read_bytes()


# --------------------------------------------------------------------------
# No playable or runtime claims
# --------------------------------------------------------------------------

def test_no_playable_or_runtime_claims(smoke_dir, tmp_path):
    out = tmp_path / "bundle"
    m = ag.run(smoke_dir / SMOKE_NAME, out)
    assert m["playable"] is False
    assert m["label"] == "test-only"
    assert m["group"]["playable"] is False
    assert m["summary"]["playable_claims"] == 0
    assert m["summary"]["dsn_emitted"] == 0
    text = (out / ag.MANIFEST_FILE).read_text(encoding="utf-8") + \
        (out / PLAN_NAME).read_text(encoding="utf-8")
    for claim in ('"playable": true', '"runtime_loaded": true', '"engine_executed": true'):
        assert claim not in text
    assert "INVENTED" in text
    assert "not a playable conversion" in text.lower()
    # the pipeline plan itself carries nothing beyond its schema keys
    plan = _load(out / PLAN_NAME)
    assert "playable" not in plan["designs"][0]
    assert all(k in {"name", "title", "start_area", "start_entry", "areas"}
               for k in plan["designs"][0])


def test_area_table_labels_ids_invented_and_claims_no_mapping(smoke_dir, tmp_path):
    out = tmp_path / "bundle"
    m = ag.run(smoke_dir / SMOKE_NAME, out)
    assert m["area_numbering"]["status"] == "invented-test-only"
    assert "not recovered" in m["group"]["start_area"]["basis"]
    for row in m["areas"]:
        assert row["area_id_status"] == "invented-test-only"
    assert any("block-to-area mapping is claimed" in s for s in m["not_claimed"])


# --------------------------------------------------------------------------
# Refused output paths and inputs (nothing written)
# --------------------------------------------------------------------------

def test_output_inside_smoke_folder_is_refused(smoke_dir):
    before = _tree(smoke_dir)
    with pytest.raises(ag.AllMapGroupError):
        ag.run(smoke_dir / SMOKE_NAME, smoke_dir / "inside")
    with pytest.raises(ag.AllMapGroupError):
        ag.run(smoke_dir / SMOKE_NAME, smoke_dir)
    assert _tree(smoke_dir) == before


def test_output_inside_repo_but_not_under_data_is_refused(smoke_dir):
    target = REPO_ROOT / "tools_refused_all_map_group_check"
    assert not target.exists()
    with pytest.raises(ag.AllMapGroupError):
        ag.run(smoke_dir / SMOKE_NAME, target)
    assert not target.exists()


def test_output_that_is_a_file_is_refused(smoke_dir, tmp_path):
    f = tmp_path / "not-a-folder.json"
    f.write_text("x", encoding="utf-8")
    with pytest.raises(ag.AllMapGroupError):
        ag.run(smoke_dir / SMOKE_NAME, f)
    assert f.read_text(encoding="utf-8") == "x"


def test_missing_smoke_file_is_refused(tmp_path):
    with pytest.raises(ag.AllMapGroupError):
        ag.run(tmp_path / "nope.json", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_cli_exit_codes(smoke_dir, tmp_path, capsys):
    ok = tmp_path / "cli-ok"
    assert ag.main(["--smoke", str(smoke_dir / SMOKE_NAME), "-o", str(ok)]) == 0
    assert (ok / PLAN_NAME).is_file() and (ok / ag.MANIFEST_FILE).is_file()
    assert "playable: false" in capsys.readouterr().out
    bad = smoke_dir / "cli-inside"
    assert ag.main(["--smoke", str(smoke_dir / SMOKE_NAME), "-o", str(bad)]) == 2
    assert not bad.exists()
    assert "por_geo_all_map_group: error:" in capsys.readouterr().err


# --------------------------------------------------------------------------
# Smoke-manifest refusals
# --------------------------------------------------------------------------

def _refuse(tmp_path, **kw):
    """Copy the smoke folder with one edit; the adapter must refuse it."""
    src = kw.pop("src")
    n = next(_SEQ)
    smoke = _copy(src, tmp_path / ("case%03d" % n), **kw)
    with pytest.raises(ag.AllMapGroupError):
        ag.run(smoke, tmp_path / ("out%03d" % n))


def test_playable_true_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, smoke_mut=lambda s: s.update(playable=True))


def test_partial_scope_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, smoke_mut=lambda s: s.update(scope="partial"))


def test_wrong_schema_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, smoke_mut=lambda s: s.update(schema="x"))


def test_wrong_label_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, smoke_mut=lambda s: s.update(label="playable"))


def test_refused_source_block_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            smoke_mut=lambda s: s["summary"].update(blocks_refused_in_source=1))


def test_plan_sha_mismatch_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, fix_sha=False,
            plan_mut=lambda p: p["designs"][0].update(title="tampered"))


def test_missing_plan_file_refused(smoke_dir, tmp_path):
    src = _copy(smoke_dir, tmp_path / "noplan")
    (src.parent / PLAN_NAME).unlink()
    with pytest.raises(ag.AllMapGroupError):
        ag.run(src, tmp_path / "out-noplan")


def test_repeated_json_key_in_plan_refused(smoke_dir, tmp_path):
    raw = (smoke_dir / PLAN_NAME).read_text(encoding="utf-8")
    dup = raw.replace('"schema"', '"version": 0, "schema"', 1)
    assert dup != raw
    src = _copy(smoke_dir, tmp_path / "dupkey", plan_text=dup)
    with pytest.raises(ag.AllMapGroupError, match="repeats object key"):
        ag.run(src, tmp_path / "out-dupkey")


# --------------------------------------------------------------------------
# Coverage: exactly the 29 decoded blocks, one-to-one
# --------------------------------------------------------------------------

def test_fewer_than_29_plan_rows_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p["designs"].pop())


def test_more_than_29_plan_rows_refused(smoke_dir, tmp_path):
    def add(p):
        extra = dict(p["designs"][0])
        extra["name"] = "TGXTRA"
        extra["geo"], extra["index"] = 8, 99
        p["designs"].append(extra)
    _refuse(tmp_path, src=smoke_dir, plan_mut=add)


def test_repeated_plan_name_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            plan_mut=lambda p: p["designs"][1].update(name=p["designs"][0]["name"]))


def test_repeated_geo_index_refused(smoke_dir, tmp_path):
    def dup(p):
        p["designs"][1]["geo"] = p["designs"][0]["geo"]
        p["designs"][1]["index"] = p["designs"][0]["index"]
    _refuse(tmp_path, src=smoke_dir, plan_mut=dup)


def test_plan_row_with_no_smoke_row_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            plan_mut=lambda p: p["designs"][0].update(name="NOPE001"))


def test_smoke_row_with_no_plan_design_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            smoke_mut=lambda s: s["designs"][0].update(name="NOPE002"))


def test_smoke_table_with_28_rows_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, smoke_mut=lambda s: s["designs"].pop())


def test_smoke_table_repeated_key_refused(smoke_dir, tmp_path):
    def dup(s):
        s["designs"][1]["key"] = s["designs"][0]["key"]
    _refuse(tmp_path, src=smoke_dir, smoke_mut=dup)


def test_smoke_key_disagreeing_with_fields_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            smoke_mut=lambda s: s["designs"][0].update(geo=8))


# --------------------------------------------------------------------------
# Explicit, accepted entries
# --------------------------------------------------------------------------

def test_out_of_range_coordinate_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p["designs"][0].update(entry=[16, 8]))


def test_boolean_coordinate_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p["designs"][0].update(entry=[True, 8]))


def test_three_element_entry_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p["designs"][0].update(entry=[1, 2, 3]))


def test_bad_facing_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p["designs"][0].update(facing="up"))


def test_missing_explicit_facing_refused(smoke_dir, tmp_path):
    def drop(p):
        del p["designs"][0]["facing"]
    _refuse(tmp_path, src=smoke_dir, plan_mut=drop)


def test_missing_explicit_area_refused(smoke_dir, tmp_path):
    def drop(p):
        del p["designs"][0]["area"]
    _refuse(tmp_path, src=smoke_dir, plan_mut=drop)


def test_unknown_plan_field_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            plan_mut=lambda p: p["designs"][0].update(runtime_loaded=True))


def test_entry_disagreeing_with_smoke_table_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir,
            plan_mut=lambda p: p["designs"][0].update(entry=[12, 8]))


def test_bad_index_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p["designs"][0].update(index=-1))


def test_pipeline_plan_schema_mismatch_refused(smoke_dir, tmp_path):
    _refuse(tmp_path, src=smoke_dir, plan_mut=lambda p: p.update(schema="openua.other"))
