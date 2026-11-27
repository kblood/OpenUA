"""Tests for tools/por_coverage_report.py (M6 per-area coverage report).

Synthetic fixtures only, written under tmp_path. No retail data, no processes,
no emulator. The one real-input test skips cleanly when the slice inputs are
absent and writes nothing (it calls build_report, not run).
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_coverage_report as pcr  # noqa: E402
import geo as geo_mod  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_MODULE = REPO_ROOT / pcr.default_paths_arg_values()["module"]

ZERO_CLASSES = {"translated": 0, "observed-not-translated": 0,
                "unsupported": 0, "unknown": 0}


# --------------------------------------------------------------------------
# Synthetic fixtures
# --------------------------------------------------------------------------

def make_geo(hooks=None, events=None) -> bytes:
    """A 4x4 GEO. events: {slot: type}; hooks: [(col, row, special)]."""
    g = geo_mod.Geo.blank(4, 4)
    for slot, t in (events or {}).items():
        g.set_event(slot, bytes([t]) + bytes(19))
    for col, row, special in (hooks or []):
        g.set_cell(col, row, special=special)
    return g.build()


def write_json(path: Path, doc) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def base_module(extra=None) -> dict:
    doc = {
        "schema": pcr.SCHEMAS["module"], "schema_version": 0,
        "areas": [
            {"area": 1, "geo": 1, "block_id": 5, "file": "PORGAME.DSN/GEO001.DAT",
             "toc_index": 0, "start": None},
            {"area": 2, "geo": 2, "block_id": 9, "file": "PORGAME.DSN/GEO002.DAT",
             "toc_index": 0, "start": None},
        ],
        "start_area": 1,
    }
    doc.update(extra or {})
    return doc


def opcode_doc() -> dict:
    return {"schema": pcr.SCHEMAS["opcode"], "schema_version": 1,
            "blocks": [{
                "archive": "ECL1.DAX", "block_id": 5, "status": "ok",
                "framings": {
                    "conservative": {"classes": dict(ZERO_CLASSES, unsupported=4),
                                     "stop": {"kind": "ambiguous-framing"}},
                    "spec-menus": {"classes": dict(ZERO_CLASSES, translated=1,
                                                   unsupported=3),
                                   "stop": {"kind": "end-of-block"}},
                }}]}


def monster_doc(conservative_map=None) -> dict:
    return {"schema": pcr.SCHEMAS["monster"], "schema_version": 1,
            "framings": {
                "conservative": {
                    "blocks": [{"area": 1, "block_id": 5,
                                "walk": {"stop": "ambiguous-framing"}}],
                    "map": conservative_map if conservative_map is not None else
                    [{"area": 1, "block_id": 5, "poR_id": 3, "frua_id": 7},
                     {"area": 1, "block_id": 5, "poR_id": 4, "frua_id": None}]},
                "spec-menus": {
                    "blocks": [{"area": 1, "block_id": 5,
                                "walk": {"stop": "end-of-block"}}],
                    "map": []}},
            "catalogue": [{"area": 1, "records": 4, "mapped": 1,
                           "unmapped": 1, "ambiguous": 0}]}


def transitions_doc() -> dict:
    return {"schema": pcr.SCHEMAS["transitions"], "schema_version": 1,
            "blocks": [{"archive": "ECL1.DAX", "area": 1, "block_id": 5,
                        "status": "ok", "candidates": 2}],
            "candidates": [
                {"archive": "ECL1.DAX", "block_id": 5, "type": "position-set"},
                {"archive": "ECL1.DAX", "block_id": 5, "type": "load-geo"}]}


def census_doc() -> dict:
    return {"schema": pcr.SCHEMAS["plane2"], "schema_version": 1,
            "blocks": [
                {"file": "GEO1.DAX", "block_id": 5, "cells": 256,
                 "values": [{"value": 0, "count": 250}, {"value": 3, "count": 6}]},
                {"file": "GEO2.DAX", "block_id": 9, "cells": 256,
                 "values": [{"value": 0, "count": 256}]}]}


def make_paths(tmp: Path, **over) -> pcr.Paths:
    """Paths under tmp. Everything optional is absent unless the test adds it."""
    slice_dir = tmp / "slice"
    design = slice_dir / "final" / "PORSLICE.DSN"
    p = dict(
        slice_dir=slice_dir, design=design,
        module=slice_dir / "module" / "por-game-module.json",
        encounters=slice_dir / "encounters" / "encounter-events.json",
        transition_events=slice_dir / "transitions" / "transition-events.json",
        newphlan=slice_dir / "newphlan" / "newphlan-events.json",
        slice_build=slice_dir / "slice-build.json",
        slice_loss=slice_dir / "slice-loss-report.md",
        opcode=tmp / "opcode.json", monster=tmp / "monster.json",
        transitions=tmp / "transitions.json", wallset_dir=tmp / "wallset",
        plane2=tmp / "plane2.json", out=tmp / "data" / "out")
    p.update(over)
    return pcr.Paths(**p)


def write_design(tmp: Path, hooks_1=None, events_1=None) -> Path:
    design = tmp / "slice" / "final" / "PORSLICE.DSN"
    design.mkdir(parents=True, exist_ok=True)
    # GEO001: slot 0 passage (type 11), slot 1 message (type 2).
    # Hooks: cell (1,1) -> slot 0 (passage); cell (2,2) -> slot 1 (message);
    # cell (3,3) -> special 9 = slot 8, which has no event (dangling).
    (design / "GEO001.DAT").write_bytes(make_geo(
        hooks=hooks_1 if hooks_1 is not None else
        [(1, 1, 1), (2, 2, 2), (3, 3, 9)],
        events=events_1 if events_1 is not None else {0: 11, 1: 2}))
    (design / "GEO002.DAT").write_bytes(make_geo())
    return design


def write_module(tmp: Path, doc=None) -> Path:
    return write_json(tmp / "slice" / "module" / "por-game-module.json",
                      doc if doc is not None else base_module())


def write_full_fixture(tmp: Path) -> Path:
    write_design(tmp)
    write_module(tmp, base_module({"wall_manifests": {"areas": {
        "1": {"status": "identity (no manifest)"},
        "2": {"status": "identity (no manifest)"}}}}))
    write_json(tmp / "opcode.json", opcode_doc())
    write_json(tmp / "monster.json", monster_doc())
    write_json(tmp / "transitions.json", transitions_doc())
    write_json(tmp / "plane2.json", census_doc())
    write_json(tmp / "slice" / "transitions" / "transition-events.json", {
        "schema": pcr.SCHEMAS["transition_events"], "schema_version": 1,
        "label": "hypothesis", "mapping_label": "hypothesis",
        "design": {"areas": [1]},
        "transitions": [{"index": 0, "src_area": 1, "id": "t0"}]})
    return tmp


def area_of(doc, n):
    return next(a for a in doc["areas"] if a["area"] == n)


# --------------------------------------------------------------------------
# Missing input -> "no evidence" (never 0, never done)
# --------------------------------------------------------------------------

def test_missing_optional_inputs_say_no_evidence(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    p = make_paths(tmp_path)
    doc = pcr.build_report(p)
    a1 = area_of(doc, 1)
    assert a1["opcodes"] == pcr.NO_EVIDENCE
    assert a1["monsters"] == pcr.NO_EVIDENCE
    assert a1["transition_candidates"] == pcr.NO_EVIDENCE
    assert a1["transitions_emitted"] == pcr.NO_EVIDENCE
    assert a1["plane2_nonzero"] == pcr.NO_EVIDENCE
    assert a1["ecl_join"]["status"] == pcr.NO_EVIDENCE
    assert a1["wall_manifest"]["status"] == pcr.NO_EVIDENCE
    # The design itself was read, so its counts are evidence.
    assert a1["hooked_cells"]["total"] == 3
    assert doc["playable"] is False
    assert doc["m6_gate"]["met"] is False


def test_no_join_is_no_evidence_not_zero(tmp_path):
    """Area 2 (GEO2 block 9) has no ECL block in the opcode input."""
    write_design(tmp_path)
    write_module(tmp_path)
    write_json(tmp_path / "opcode.json", opcode_doc())   # only ECL1 block 5
    doc = pcr.build_report(make_paths(tmp_path))
    a2 = area_of(doc, 2)
    assert a2["ecl_join"]["status"] == pcr.NO_EVIDENCE
    assert a2["opcodes"] == pcr.NO_EVIDENCE
    assert area_of(doc, 1)["ecl_join"]["status"] == "joined"


def test_zero_from_incomplete_walk_is_no_evidence(tmp_path):
    """A monster walk that stopped early with no loads found is no evidence."""
    write_design(tmp_path)
    write_module(tmp_path)
    write_json(tmp_path / "monster.json", monster_doc(conservative_map=[]))
    doc = pcr.build_report(make_paths(tmp_path))
    cons = area_of(doc, 1)["monsters"]["conservative"]
    assert cons["loaded"] == pcr.NO_EVIDENCE
    assert cons["walk_complete"] is False


def test_partial_walk_nonzero_count_is_kept_and_flagged(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    write_json(tmp_path / "monster.json", monster_doc())
    write_json(tmp_path / "opcode.json", opcode_doc())
    doc = pcr.build_report(make_paths(tmp_path))
    cons = area_of(doc, 1)["monsters"]["conservative"]
    assert cons["loaded"] == 2
    assert cons["with_frua_candidate"] == 1
    assert cons["walk_complete"] is False
    op = area_of(doc, 1)["opcodes"]
    assert op["conservative"]["walk_complete"] is False
    assert op["spec-menus"]["walk_complete"] is True


# --------------------------------------------------------------------------
# Evidence status and hook categories
# --------------------------------------------------------------------------

def test_hypothesis_sidecar_gives_hypothesis_status_not_observed(tmp_path):
    write_full_fixture(tmp_path)
    doc = pcr.build_report(make_paths(tmp_path,
                                      transition_events=tmp_path / "slice" /
                                      "transitions" / "transition-events.json"))
    a1 = area_of(doc, 1)
    slot0 = next(s for s in a1["event_slots"] if s["slot"] == 0)
    slot1 = next(s for s in a1["event_slots"] if s["slot"] == 1)
    assert slot0["status"] == pcr.HYPOTHESIS
    assert slot1["status"] == pcr.NO_EVIDENCE   # message slot, no sidecar
    assert a1["events"]["passage"][pcr.HYPOTHESIS] == 1
    assert a1["events"]["passage"][pcr.OBSERVED] == 0
    assert doc["summary"]["observed_events_total"] == 0


def test_observed_only_record_without_markers_is_observed(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path, base_module({"observed_events": {
        "label": "observed-only", "areas": {"1": {"events": [
            {"index": 1, "label": "observed-only", "hypothesis": False}]}}}}))
    doc = pcr.build_report(make_paths(tmp_path))
    slot1 = next(s for s in area_of(doc, 1)["event_slots"] if s["slot"] == 1)
    assert slot1["status"] == pcr.OBSERVED


def test_hooks_counted_by_category_and_dangling(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    a1 = area_of(pcr.build_report(make_paths(tmp_path)), 1)
    h = a1["hooked_cells"]
    assert h["passage"] == 1
    assert h["message"] == 1
    assert h["dangling"] == 1
    assert h["total"] == 3


def test_plane2_census_counts_nonzero_cells(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    write_json(tmp_path / "plane2.json", census_doc())
    doc = pcr.build_report(make_paths(tmp_path))
    assert area_of(doc, 1)["plane2_nonzero"] == 6
    assert area_of(doc, 2)["plane2_nonzero"] == 0   # a real zero, with evidence
    assert doc["summary"]["plane2_nonzero_cells_total"] == 6


def test_wall_manifest_absent_and_present(tmp_path):
    write_full_fixture(tmp_path)
    write_json(tmp_path / "wallset" / "manifests" / "area-9.json", {"art_sets": []})
    module = base_module({"wall_manifests": {"areas": {
        "1": {"status": "manifest", "manifest": "data/x/manifests/area-9.json",
              "sha256": "0" * 64},
        "2": {"status": "identity (no manifest)"}}}})
    write_module(tmp_path, module)
    doc = pcr.build_report(make_paths(tmp_path))
    assert area_of(doc, 1)["wall_manifest"]["status"] == "present"
    assert area_of(doc, 1)["wall_manifest"]["sha_matches_build"] is False
    assert area_of(doc, 2)["wall_manifest"]["status"] == "absent"


def test_transitions_candidates_vs_emitted(tmp_path):
    write_full_fixture(tmp_path)
    doc = pcr.build_report(make_paths(tmp_path,
                                      transition_events=tmp_path / "slice" /
                                      "transitions" / "transition-events.json"))
    a1 = area_of(doc, 1)
    assert a1["transition_candidates"] == 2
    assert a1["transitions_emitted"] == 1
    assert area_of(doc, 2)["transitions_emitted"] == pcr.NO_EVIDENCE
    assert any("not emitted" in x for x in a1["not_converted"])


# --------------------------------------------------------------------------
# Malformed input -> named refusal
# --------------------------------------------------------------------------

def test_malformed_json_refused(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    (tmp_path / "opcode.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(pcr.MalformedInput):
        pcr.build_report(make_paths(tmp_path))


def test_wrong_schema_refused(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    write_json(tmp_path / "monster.json", {"schema": "openua.something-else"})
    with pytest.raises(pcr.MalformedInput, match="schema"):
        pcr.build_report(make_paths(tmp_path))


def test_mistyped_field_refused(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    bad = opcode_doc()
    bad["blocks"][0]["block_id"] = "5"
    write_json(tmp_path / "opcode.json", bad)
    with pytest.raises(pcr.MalformedInput, match="block_id"):
        pcr.build_report(make_paths(tmp_path))


def test_census_sum_mismatch_refused(tmp_path):
    write_design(tmp_path)
    write_module(tmp_path)
    bad = census_doc()
    bad["blocks"][0]["values"][0]["count"] = 1
    write_json(tmp_path / "plane2.json", bad)
    with pytest.raises(pcr.MalformedInput, match="sum"):
        pcr.build_report(make_paths(tmp_path))


def test_malformed_design_geo_refused(tmp_path):
    design = write_design(tmp_path)
    (design / "GEO001.DAT").write_bytes(b"not a geo file at all")
    write_module(tmp_path)
    with pytest.raises(pcr.MalformedInput, match="GEO001"):
        pcr.build_report(make_paths(tmp_path))


def test_missing_module_is_required_input_error(tmp_path):
    write_design(tmp_path)
    with pytest.raises(pcr.RequiredInputMissing):
        pcr.build_report(make_paths(tmp_path))


# --------------------------------------------------------------------------
# Output folder must be under data/
# --------------------------------------------------------------------------

def test_output_outside_data_refused(tmp_path):
    data_root = tmp_path / "data"
    data_root.mkdir()
    with pytest.raises(pcr.OutputPathError):
        pcr.check_out(tmp_path / "elsewhere", data_root)
    with pytest.raises(pcr.OutputPathError):
        pcr.check_out(data_root, data_root)          # data itself is not a subfolder


def test_output_under_data_accepted_and_file_refused(tmp_path):
    data_root = tmp_path / "data"
    ok = pcr.check_out(data_root / "work" / "por-coverage-report", data_root)
    assert ok.is_relative_to(data_root.resolve())
    data_root.mkdir(parents=True, exist_ok=True)
    f = data_root / "afile"
    f.write_text("x", encoding="utf-8")
    with pytest.raises(pcr.OutputPathError):
        pcr.check_out(f, data_root)


def test_cli_refuses_output_outside_data(tmp_path):
    # Real default inputs may or may not exist; the output check runs first.
    rc = pcr.main(["--out", str(tmp_path / "not-under-data")])
    assert rc == 2


# --------------------------------------------------------------------------
# Determinism and checksums
# --------------------------------------------------------------------------

def test_two_runs_byte_identical(tmp_path):
    write_full_fixture(tmp_path)
    data_root = tmp_path / "data"
    p1 = make_paths(tmp_path, out=data_root / "run1",
                    transition_events=tmp_path / "slice" / "transitions" /
                    "transition-events.json")
    p2 = make_paths(tmp_path, out=data_root / "run2",
                    transition_events=p1.transition_events)
    pcr.run(p1, data_root)
    pcr.run(p2, data_root)
    for name in (pcr.JSON_NAME, pcr.MD_NAME):
        assert (data_root / "run1" / name).read_bytes() == \
            (data_root / "run2" / name).read_bytes()


def test_inputs_carry_checksums_and_no_absolute_paths(tmp_path):
    write_full_fixture(tmp_path)
    doc = pcr.build_report(make_paths(tmp_path))
    present = [i for i in doc["inputs"] if i["present"]]
    assert present and all(len(i["sha256"]) == 64 for i in present)
    absent = [i for i in doc["inputs"] if not i["present"]]
    assert all(i["sha256"] is None for i in absent)
    text = json.dumps(doc)
    assert str(tmp_path).replace("\\", "/") not in text
    assert str(tmp_path) not in text


# --------------------------------------------------------------------------
# Real inputs (skip cleanly when absent; nothing is written)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not REAL_MODULE.is_file(),
                    reason="slice module manifest not present under data/")
def test_real_inputs_build_29_areas_without_writing():
    doc = pcr.build_report(pcr.paths_from_args(pcr._parser().parse_args([])))
    assert len(doc["areas"]) == 29
    assert doc["playable"] is False
    assert doc["m6_gate"]["met"] is False
    assert doc["summary"]["observed_events_total"] == 0
