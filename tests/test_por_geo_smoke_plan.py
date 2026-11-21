"""Tests for tools/por_geo_smoke_plan.py (GEO manifest -> test-only map-smoke plan).

All inputs are synthetic. Manifests come from the real tools/por_geo_manifest.py
run over a synthetic install (helpers from test_por_geo_manifest.py), so the
adapter is tested against the producer's actual schema. Tampered manifests are
made by editing that JSON. Nothing here reads the retail install.
"""
import copy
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
import por_geo_smoke_plan as sp  # noqa: E402
import por_geo_manifest as gm  # noqa: E402
import por_map as pm  # noqa: E402
import por_pipeline as pp  # noqa: E402
from test_por_geo_manifest import make_install, _fixture_cells, geo_raw  # noqa: E402

REPO_ROOT = Path(TESTS).resolve().parent
RETAIL_COUNTS = {1: 3, 2: 3, 3: 2, 4: 3, 5: 5, 6: 3, 7: 4, 8: 6}
TEST_ENTRY = "13,8,east"
NAME_RE = re.compile(r"[A-Z0-9_]{1,8}")
_SEQ = itertools.count()


def _retail_shaped_blocks():
    """29 decoded blocks in the retail per-archive counts, unique ids."""
    out = {}
    for n, count in RETAIL_COUNTS.items():
        out[n] = [(10 * n + k, geo_raw(_fixture_cells)) for k in range(count)]
    return out


def _partial_blocks(geos):
    return {n: [(10 * n + k, geo_raw(_fixture_cells)) for k in range(RETAIL_COUNTS[n])]
            for n in geos}


def _fresh(tmp_path) -> Path:
    """A new, unused folder under tmp_path (each call gets its own)."""
    return tmp_path / ("case%03d" % next(_SEQ))


def _produce(tmp_path, *, geos=None, test_entry=TEST_ENTRY, full=True):
    """Run the real enumerator in a fresh folder; return its manifest JSON path."""
    base = _fresh(tmp_path)
    if full:
        install = make_install(base, _retail_shaped_blocks())
    else:
        install = make_install(base, _partial_blocks(geos), skip=[
            n for n in range(1, 9) if n not in geos])
    out = base / "manifest"
    argv = ["--install", str(install), "-o", str(out)]
    for g in (geos or []):
        argv += ["--geo", str(g)]
    if test_entry is not None:
        argv += ["--test-entry", test_entry]
    gm.main(argv)
    return out / "por_geo_manifest.json"


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _tampered(tmp_path, mutate):
    """Produce a full manifest, let ``mutate`` edit a copy, return the copy's path."""
    src = _produce(tmp_path)
    data = _load(src)
    mutate(data)
    return _write(src.parent.parent / "tampered" / "por_geo_manifest.json", data)


def _smoke(manifest_path, out):
    return sp.main(["--manifest", str(manifest_path), "-o", str(out)])


def _run(manifest_path, tmp_path):
    return sp.run(manifest_path, tmp_path / "smoke-out")


# ---- full and partial valid manifests --------------------------------------

def test_full_manifest_gives_29_test_only_designs(tmp_path):
    src = _produce(tmp_path)
    smoke = _run(src, tmp_path)
    plan = _load(tmp_path / "smoke-out" / sp.PLAN_FILE)
    assert plan["schema"] == "openua.por-pipeline-plan"
    assert plan["version"] == 0
    assert len(plan["designs"]) == 29
    assert smoke["summary"]["designs_planned"] == 29
    assert smoke["summary"]["retail_designs_expected"] == 29
    assert smoke["scope"] == "all-geo"
    assert smoke["playable"] is False
    assert smoke["summary"]["dsn_emitted"] == 0
    assert "PARTIAL" not in smoke["scope_note"]


def test_partial_manifest_records_partial_scope(tmp_path):
    src = _produce(tmp_path, geos=[2, 5], full=False)
    smoke = _run(src, tmp_path)
    assert smoke["scope"] == "partial"
    assert "PARTIAL" in smoke["scope_note"]
    assert smoke["archives"] == ["GEO2.DAX", "GEO5.DAX"]
    assert smoke["summary"]["retail_designs_expected"] is None
    assert smoke["summary"]["designs_planned"] == RETAIL_COUNTS[2] + RETAIL_COUNTS[5]
    plan = _load(tmp_path / "smoke-out" / sp.PLAN_FILE)
    assert sorted({d["geo"] for d in plan["designs"]}) == [2, 5]


def test_every_design_is_test_only_and_uses_the_test_entry(tmp_path):
    src = _produce(tmp_path)
    _run(src, tmp_path)
    plan = _load(tmp_path / "smoke-out" / sp.PLAN_FILE)
    for d in plan["designs"]:
        assert d["title"].startswith("test-only ")
        assert d["entry"] == [13, 8]
        assert d["facing"] == "east"
        assert d["area"] == pm.DEFAULT_AREA
    smoke = _load(tmp_path / "smoke-out" / sp.SMOKE_FILE)
    assert smoke["label"] == "test-only"
    assert all(row["label"] == "test-only" and row["playable"] is False
               for row in smoke["designs"])
    assert smoke["test_entry"]["basis"].startswith("por_geo_manifest --test-entry")
    assert "recovered" not in smoke["test_entry"]["basis"].replace("not recovered", "")


def test_design_names_are_valid_unique_and_keyed_by_geo_and_index(tmp_path):
    src = _produce(tmp_path)
    _run(src, tmp_path)
    smoke = _load(tmp_path / "smoke-out" / sp.SMOKE_FILE)
    names = [row["name"] for row in smoke["designs"]]
    assert len(set(names)) == len(names) == 29
    for row in smoke["designs"]:
        assert NAME_RE.fullmatch(row["name"]) and len(row["name"]) <= 8
        assert row["name"] == sp.NAME_FMT % (row["geo"], row["index"])
        assert row["key"] == "geo%d-i%02d-b%03d" % (row["geo"], row["index"], row["block_id"])


def test_plan_is_accepted_by_the_pipeline_loader(tmp_path):
    src = _produce(tmp_path)
    _run(src, tmp_path)
    rows, sha = pp.load_plan(tmp_path / "smoke-out" / sp.PLAN_FILE)
    assert len(rows) == 29 and sha
    assert all(r["entry"] == (13, 8) and r["facing"] == "east" for r in rows)
    assert all(r["title"].startswith("test-only ") for r in rows)


def test_plan_has_no_keys_beyond_the_pipeline_schema(tmp_path):
    _run(_produce(tmp_path), tmp_path)
    plan = _load(tmp_path / "smoke-out" / sp.PLAN_FILE)
    assert set(plan) == {"schema", "version", "designs"}
    assert set(plan["designs"][0]) == {"name", "geo", "index", "area", "entry", "facing", "title"}


# ---- refusals: input shape -------------------------------------------------

def test_refuses_manifest_without_test_entry(tmp_path):
    src = _produce(tmp_path, test_entry=None)
    with pytest.raises(sp.SmokePlanError, match="no explicit test entry"):
        _run(src, tmp_path)


def test_refuses_playable_true(tmp_path):
    p = _tampered(tmp_path, lambda d: d.update(playable=True))
    with pytest.raises(sp.SmokePlanError, match="playable"):
        _run(p, tmp_path)


def test_refuses_playable_string(tmp_path):
    p = _tampered(tmp_path, lambda d: d.update(playable="false"))
    with pytest.raises(sp.SmokePlanError, match="playable"):
        _run(p, tmp_path)


def test_refuses_wrong_schema_version_status(tmp_path):
    for mut, msg in [(lambda d: d.update(schema="other"), "schema"),
                     (lambda d: d.update(schema_version=1), "schema_version"),
                     (lambda d: d.update(status="playable"), "status")]:
        p = _tampered(tmp_path, mut)
        with pytest.raises(sp.SmokePlanError, match=msg):
            _run(p, _fresh(tmp_path))


def test_refuses_install_not_unchanged(tmp_path):
    p = _tampered(tmp_path, lambda d: d["install"].update(unchanged=False))
    with pytest.raises(sp.SmokePlanError, match="unchanged"):
        _run(p, tmp_path)


def test_refuses_non_object_and_bad_json(tmp_path):
    folder = _fresh(tmp_path)
    folder.mkdir()
    bad = folder / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(sp.SmokePlanError, match="JSON object"):
        _run(bad, tmp_path)
    junk = folder / "junk.json"
    junk.write_text("{not json", encoding="utf-8")
    with pytest.raises(sp.SmokePlanError, match="not UTF-8 JSON"):
        _run(junk, tmp_path)


def test_refuses_duplicate_json_object_key(tmp_path):
    src = _produce(tmp_path)
    text = src.read_text(encoding="utf-8").replace('"playable": false',
                                                   '"playable": false, "playable": true', 1)
    dup = tmp_path / "dup" / "por_geo_manifest.json"
    dup.parent.mkdir()
    dup.write_text(text, encoding="utf-8")
    with pytest.raises(sp.SmokePlanError, match="repeats object key"):
        _run(dup, tmp_path)


def test_refuses_missing_manifest(tmp_path):
    with pytest.raises(sp.SmokePlanError, match="not found"):
        _run(tmp_path / "nope.json", tmp_path)


# ---- refusals: entries, rows, source keys ----------------------------------

def test_refuses_unresolved_row_entry(tmp_path):
    def mut(d):
        d["plan"]["rows"][0]["entry"] = {"status": "unresolved", "x": None, "y": None,
                                         "facing": None, "basis": None}
    with pytest.raises(sp.SmokePlanError, match="unresolved"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_row_entry_that_differs_from_test_entry(tmp_path):
    def mut(d):
        d["plan"]["rows"][3]["entry"]["x"] = 12
    with pytest.raises(sp.SmokePlanError, match="differs from the manifest test entry"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_invalid_entry_values(tmp_path):
    cases = [
        (lambda d: d["plan"]["test_entry"].update(x=16), "x and y"),
        (lambda d: d["plan"]["test_entry"].update(y=-1), "x and y"),
        (lambda d: d["plan"]["test_entry"].update(x=True), "x and y"),
        (lambda d: d["plan"]["test_entry"].update(facing="up"), "facing"),
    ]
    for i, (mut, msg) in enumerate(cases):
        with pytest.raises(sp.SmokePlanError, match=msg):
            _run(_tampered(tmp_path / str(i), mut), tmp_path / str(i))


def test_refuses_row_with_wrong_plan_status_or_area(tmp_path):
    def mut_status(d):
        d["plan"]["rows"][0]["plan_status"] = "entry-unresolved"
    def mut_area(d):
        d["plan"]["rows"][0]["area"] = 5
    with pytest.raises(sp.SmokePlanError, match="not a test-entry row"):
        _run(_tampered(tmp_path / "s", mut_status), tmp_path / "s")
    with pytest.raises(sp.SmokePlanError, match="carries an area"):
        _run(_tampered(tmp_path / "a", mut_area), tmp_path / "a")


def test_refuses_row_naming_a_missing_source_key(tmp_path):
    def mut(d):
        d["plan"]["rows"][0]["key"] = "geo1-i09-b999"
    with pytest.raises(sp.SmokePlanError, match="unresolved source key"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_row_pointing_at_a_refused_block(tmp_path):
    def mut(d):
        d["blocks"][0]["status"] = "refused"
        d["blocks"][0]["reason"] = "forced for test"
        d["summary"]["blocks_decoded"] -= 1
    with pytest.raises(sp.SmokePlanError, match="did not decode"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_decoded_block_with_no_row(tmp_path):
    def mut(d):
        d["plan"]["rows"].pop(0)
        d["summary"]["plan_rows"] -= 1
    with pytest.raises(sp.SmokePlanError, match="no plan row"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_duplicate_row_key(tmp_path):
    def mut(d):
        d["plan"]["rows"].append(copy.deepcopy(d["plan"]["rows"][0]))
        d["summary"]["plan_rows"] += 1
    with pytest.raises(sp.SmokePlanError, match="duplicate plan row key"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_duplicate_block_key(tmp_path):
    def mut(d):
        d["blocks"].append(copy.deepcopy(d["blocks"][0]))
        d["summary"]["blocks_total"] += 1
    with pytest.raises(sp.SmokePlanError, match="duplicate block key"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_same_geo_index_under_two_keys(tmp_path):
    def mut(d):
        b = copy.deepcopy(d["blocks"][0])
        b["block_id"] += 500
        b["key"] = sp.KEY_FMT % (b["geo"], b["index"], b["block_id"])
        d["blocks"].append(b)
        d["summary"]["blocks_total"] += 1
    with pytest.raises(sp.SmokePlanError, match="appears twice"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_key_that_disagrees_with_its_fields(tmp_path):
    def mut(d):
        d["blocks"][0]["key"] = "geo1-i00-b999"
    with pytest.raises(sp.SmokePlanError, match="does not match"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_decoded_block_without_source_hash(tmp_path):
    def mut(d):
        del d["blocks"][0]["decoded_sha256"]
    with pytest.raises(sp.SmokePlanError, match="decoded_sha256"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_summary_that_disagrees_with_rows(tmp_path):
    def mut(d):
        d["summary"]["plan_rows"] = 28
    with pytest.raises(sp.SmokePlanError, match="summary disagrees"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_full_scope_with_wrong_decoded_count(tmp_path):
    def mut(d):
        # Drop one decoded block and its row, keep scope all-geo: not retail.
        d["blocks"] = [b for b in d["blocks"] if b["key"] != d["blocks"][-1]["key"]]
        d["plan"]["rows"] = [r for r in d["plan"]["rows"]
                             if r["key"] in {b["key"] for b in d["blocks"]}]
        d["summary"]["blocks_total"] -= 1
        d["summary"]["blocks_decoded"] -= 1
        d["summary"]["plan_rows"] -= 1
    with pytest.raises(sp.SmokePlanError, match="expects 29"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refuses_partial_label_on_full_archive_set(tmp_path):
    p = _tampered(tmp_path, lambda d: d.update(scope="partial"))
    with pytest.raises(sp.SmokePlanError, match="use 'all-geo'"):
        _run(p, tmp_path)


def test_refuses_full_scope_with_a_refused_archive(tmp_path):
    def mut(d):
        d["archives"][0]["status"] = "refused"
    with pytest.raises(sp.SmokePlanError, match="all eight archives ok"):
        _run(_tampered(tmp_path, mut), tmp_path)


def test_refused_source_block_is_counted_not_planned(tmp_path):
    # A refused block with no plan row is legal in a partial manifest: it is recorded
    # as refused in the source and gets no design.
    src = _produce(tmp_path, geos=[2, 5], full=False)
    data = _load(src)
    b = data["blocks"][0]
    data["plan"]["rows"] = [r for r in data["plan"]["rows"] if r["key"] != b["key"]]
    b["status"] = "refused"
    b["reason"] = "forced for test"
    for k in ("decoded_sha256", "cells_with_walls", "control"):
        b.pop(k, None)
    data["summary"]["blocks_decoded"] -= 1
    data["summary"]["plan_rows"] -= 1
    edited = _write(src.parent.parent / "refused" / "por_geo_manifest.json", data)
    smoke = _run(edited, tmp_path)
    assert smoke["summary"]["blocks_refused_in_source"] == 1
    assert smoke["summary"]["designs_planned"] == RETAIL_COUNTS[2] + RETAIL_COUNTS[5] - 1
    assert b["key"] not in {d["key"] for d in smoke["designs"]}


# ---- determinism and output hygiene ----------------------------------------

def test_outputs_are_byte_identical_across_runs(tmp_path):
    src = _produce(tmp_path)
    a, b = tmp_path / "run-a", tmp_path / "run-b"
    sp.run(src, a)
    sp.run(src, b)
    for name in (sp.PLAN_FILE, sp.SMOKE_FILE):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_outputs_have_no_absolute_paths_or_timestamps(tmp_path):
    src = _produce(tmp_path)
    out = tmp_path / "smoke-out"
    sp.run(src, out)
    for name in (sp.PLAN_FILE, sp.SMOKE_FILE):
        text = (out / name).read_text(encoding="utf-8")
        assert str(tmp_path) not in text
        assert str(REPO_ROOT) not in text
        assert not re.search(r"[A-Za-z]:[\\/]", text)
        assert not re.search(r'"/[^"]*"', text)
        assert not re.search(r"\d{4}-\d{2}-\d{2}T", text)


def test_manifest_hash_recorded_matches_the_input_bytes(tmp_path):
    import hashlib
    src = _produce(tmp_path)
    smoke = sp.run(src, tmp_path / "smoke-out")
    assert smoke["source"]["sha256"] == hashlib.sha256(src.read_bytes()).hexdigest()
    plan_bytes = (tmp_path / "smoke-out" / sp.PLAN_FILE).read_bytes()
    assert smoke["plan"]["sha256"] == hashlib.sha256(plan_bytes).hexdigest()


def test_input_manifest_is_not_modified(tmp_path):
    src = _produce(tmp_path)
    before = src.read_bytes()
    sp.run(src, tmp_path / "smoke-out")
    assert src.read_bytes() == before


# ---- CLI and path safety ----------------------------------------------------

def test_cli_writes_and_returns_zero(tmp_path, capsys):
    src = _produce(tmp_path)
    assert _smoke(src, tmp_path / "cli") == 0
    assert (tmp_path / "cli" / sp.PLAN_FILE).is_file()
    assert (tmp_path / "cli" / sp.SMOKE_FILE).is_file()
    assert "playable: false" in capsys.readouterr().out


def test_cli_refuses_unresolved_manifest_exit_2(tmp_path, capsys):
    src = _produce(tmp_path, test_entry=None)
    assert _smoke(src, tmp_path / "cli") == 2
    assert "no explicit test entry" in capsys.readouterr().err
    assert not (tmp_path / "cli").exists()


def test_cli_refuses_output_inside_manifest_folder(tmp_path):
    src = _produce(tmp_path)
    assert _smoke(src, src.parent / "nested") == 2


def test_cli_refuses_output_equal_to_manifest_folder(tmp_path):
    src = _produce(tmp_path)
    assert _smoke(src, src.parent) == 2


def test_cli_refuses_output_inside_repo_outside_data(tmp_path, capsys):
    src = _produce(tmp_path)
    target = REPO_ROOT / "docs" / "should-not-exist-smoke"
    assert _smoke(src, target) == 2
    assert "under data/" in capsys.readouterr().err
    assert not target.exists()


def test_cli_refuses_output_that_is_a_file(tmp_path, capsys):
    src = _produce(tmp_path)
    f = tmp_path / "afile"
    f.write_text("x", encoding="utf-8")
    assert _smoke(src, f) == 2
    assert "not a folder" in capsys.readouterr().err


def test_cli_refuses_missing_manifest_argument_exit_2(tmp_path):
    with pytest.raises(SystemExit):
        sp.main(["-o", str(tmp_path / "x")])


def test_refused_run_leaves_no_files(tmp_path):
    src = _tampered(tmp_path, lambda d: d.update(playable=True))
    out = tmp_path / "smoke-out"
    assert _smoke(src, out) == 2
    assert not out.exists()
