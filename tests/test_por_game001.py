"""Tests for tools/por_game001.py (GAME001.DAT read-back of a pipeline run).

Synthetic install only, built by test_por_pipeline's fixture writers. Each test
runs the real pipeline into tmp_path, then reads the emitted record back.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import dsn  # noqa: E402
import por_game001 as gc  # noqa: E402
import por_pipeline as pp  # noqa: E402
from test_por_pipeline import make_full_install, _plan, _good_design  # noqa: E402


def _run_ok(tmp_path, **design):
    install = make_full_install(tmp_path)
    plan = _plan(tmp_path, [_good_design(**design)])
    out = tmp_path / "out"
    pp.run(install, out, plan)
    return out


def _game(out: Path, name="PORMAP") -> Path:
    return out / "designs" / name / (name + ".DSN") / "GAME001.DAT"


def _tree(root: Path) -> dict:
    out = {}
    for dirpath, _d, files in os.walk(root):
        for f in files:
            p = Path(dirpath) / f
            out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


# ---- the offsets are the ones dsn.py writes ---------------------------------

def test_offsets_match_dsn_writer(tmp_path):
    d = dsn.demo_design("PINTEST")   # real writer: start_area 5, entry 1
    d.title = "pinned"
    d.xp = 4242
    raw = d.game001()
    fields = gc.parse_game001(raw)
    assert fields["title"] == "pinned"
    assert fields["xp"] == 4242
    assert fields["start_area"] == 5
    assert fields["start_entry"] == 1


def test_wrong_size_is_a_refusal_not_a_check():
    try:
        gc.parse_game001(b"\x00" * 387)
    except gc.Game001Error as exc:
        assert "387" in str(exc)
    else:
        raise AssertionError("short record was accepted")


# ---- happy path on a real pipeline run -------------------------------------

def test_clean_pipeline_run_passes_every_check(tmp_path, capsys):
    out = _run_ok(tmp_path)
    result = gc.verify(out)
    row = result["designs"][0]
    assert row["status"] == "ok"
    assert row["checks"] == {name: True for name in gc.CHECKS}
    assert result["playable"] is False
    assert gc.main(["-o", str(out)]) == 0
    assert "read-back only, playable: false" in capsys.readouterr().out


def test_verify_writes_nothing_and_leaves_output_unchanged(tmp_path):
    out = _run_ok(tmp_path)
    before = _tree(out)
    gc.verify(out)
    assert _tree(out) == before


# ---- corrupted records are reported as failures, exit 1 ---------------------

def test_start_area_mismatch_is_flagged(tmp_path):
    out = _run_ok(tmp_path)
    game = _game(out)
    raw = bytearray(game.read_bytes())
    raw[gc.OFF_AREA] = 9   # the manifest says 5; GEO009.DAT does not exist
    game.write_bytes(bytes(raw))
    row = gc.verify(out)["designs"][0]
    assert row["status"] == "failed"
    assert row["checks"]["game001_area"] is False
    assert row["checks"]["area_geo_present"] is False
    assert gc.main(["-o", str(out)]) == 1


def test_entry_index_not_one_is_flagged(tmp_path):
    out = _run_ok(tmp_path)
    game = _game(out)
    raw = bytearray(game.read_bytes())
    raw[gc.OFF_ENTRY] = 0
    game.write_bytes(bytes(raw))
    row = gc.verify(out)["designs"][0]
    assert row["checks"]["game001_entry"] is False
    assert row["status"] == "failed"


def test_truncated_record_is_flagged_not_crashed(tmp_path):
    out = _run_ok(tmp_path)
    game = _game(out)
    game.write_bytes(game.read_bytes()[:387])
    row = gc.verify(out)["designs"][0]
    assert row["checks"]["game001_size"] is False
    assert row["status"] == "failed"


def test_missing_game001_is_flagged(tmp_path):
    out = _run_ok(tmp_path)
    _game(out).unlink()
    row = gc.verify(out)["designs"][0]
    assert row["status"] == "failed"
    assert not any(row["checks"].values())


# ---- refusals: exit 2 -------------------------------------------------------

def test_missing_manifest_refused(tmp_path, capsys):
    assert gc.main(["-o", str(tmp_path)]) == 2
    assert "manifest unreadable" in capsys.readouterr().err


def test_wrong_manifest_schema_refused(tmp_path):
    (tmp_path / gc.MANIFEST_NAME).write_text(
        json.dumps({"schema": "something-else", "designs": []}), encoding="utf-8")
    try:
        gc.verify(tmp_path)
    except gc.Game001Error as exc:
        assert "schema" in str(exc)
    else:
        raise AssertionError("foreign manifest was accepted")


def test_traversal_design_name_refused_before_any_read(tmp_path):
    (tmp_path / gc.MANIFEST_NAME).write_text(json.dumps({
        "schema": gc.MANIFEST_SCHEMA,
        "designs": [{"name": "..\\..\\evil", "status": "ok", "area": 5}],
    }), encoding="utf-8")
    try:
        gc.verify(tmp_path)
    except gc.Game001Error as exc:
        assert "DSN name" in str(exc)
    else:
        raise AssertionError("traversal name was accepted")


def test_failed_pipeline_design_is_skipped_not_checked(tmp_path, capsys):
    out = _run_ok(tmp_path)
    manifest = json.loads((out / gc.MANIFEST_NAME).read_text(encoding="utf-8"))
    manifest["designs"][0]["status"] = "refused"
    (out / "por_pipeline.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = gc.verify(out)
    assert result["designs"][0]["status"] == "skipped"
    assert gc.main(["-o", str(out)]) == 0
    assert "skipped" in capsys.readouterr().out
