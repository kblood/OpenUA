"""Tests for tools/por_mapping_gate.py (Pool of Radiance WALLDEF -> 8X8D mapping
gate, slice 8).

Fixtures are synthetic manifests written to pytest's tmp_path that follow the
slice-7 schema (openua.por-index-relation v1). The gate reads only that manifest,
so no DOS install is needed. The retail anchor test is skipped unless the
user's local slice-7 output exists under data/ (git-ignored).

These tests pin the gate arithmetic, the three outcomes, refusals, determinism,
source immutability and absence of absolute paths. They do not prove that any
reading is the one PoR uses.
"""
import copy
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_mapping_gate as mg  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
RETAIL_RELATION = REPO_ROOT / "data" / "work" / "por-index-relation" / "retail" / "por_index_relation.json"


# ---- synthetic manifests (test-only) ----------------------------------------

def cand(valid=0, reasons=None, records=1):
    """A slice-7 candidate row. `valid` is the valid count; reasons are extra non-valid counts."""
    extra = dict(reasons or {})
    reasons_all = {"valid": valid}
    reasons_all.update(extra)
    scored = sum(reasons_all.values())
    return {
        "census_linked_records": 0,
        "population_records": records,
        "reasons": {k: v for k, v in reasons_all.items() if v},
        "scored_cells": scored,
        "scored_records": records,
        "valid": valid,
        "valid_fraction": round(valid / scored, 4) if scored else 0.0,
    }


def clean(valid=100):
    return cand(valid=valid)


def bad(reason, n, valid=100):
    return cand(valid=valid, reasons={reason: n})


def make_manifest(overrides=None):
    """A manifest in which every reading fails G1 (out-of-range) by default."""
    base = {cid: bad("out-of-range", 5) for cid in mg.CANDIDATE_IDS}
    pops = {}
    for pop in mg.POPULATIONS:
        pops[pop] = {"candidates": copy.deepcopy(base), "unscored_cells": 0}
    man = {
        "schema": mg.SCHEMA_IN,
        "version": mg.VERSION,
        "status": mg.STATUS_IN,
        "playable": False,
        "comparison": pops,
        "candidates": [],
        "diagnostics": [],
    }
    for pop, cands in (overrides or {}).items():
        for cid, row in cands.items():
            man["comparison"][pop]["candidates"][cid] = row
    return man


def write_manifest(folder: Path, man: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / mg.IN_FILE
    p.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return p


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- gate arithmetic ---------------------------------------------------------

def test_gate_counts_map_reason_codes():
    row = mg.gate_row(cand(valid=10, reasons={"out-of-range": 3, "fixed-bank-0": 2}))
    assert row["gate_counts"] == {"G1-in-range": 3, "G2-non-negative": 0,
                                  "G3-own-bank": 0, "G4-no-bank-0": 2}
    assert row["failing_gates"] == ["G1-in-range", "G4-no-bank-0"]
    assert row["passes"] is False
    assert row["violating_cells"] == 5


def test_clean_reading_passes_gates():
    row = mg.gate_row(clean(valid=50))
    assert row["passes"] is True
    assert row["failing_gates"] == []


def test_non_gate_reasons_do_not_fail():
    # unrouted-zero is reported but is not a gate
    row = mg.gate_row(cand(valid=20, reasons={"unrouted-zero": 40}))
    assert row["passes"] is True
    assert row["unrouted_zero"] == 40


def test_large_valid_count_cannot_rescue_a_gate_failure():
    row = mg.gate_row(cand(valid=30000, reasons={"out-of-range": 1}))
    assert row["passes"] is False


def test_zero_scored_cells_never_passes():
    row = mg.gate_row(cand(valid=0))
    assert row["scored_cells"] == 0
    assert row["passes"] is False


# ---- outcomes -----------------------------------------------------------------

def test_all_failing_is_unresolved():
    outcome = mg.evaluate(make_manifest())
    assert outcome["status"] == "unresolved"
    assert outcome["passing"] == []


def test_one_clean_reading_is_gate_candidate_unverified(tmp_path):
    over = {"raw": clean(valid=100)}
    man = make_manifest({p: over for p in mg.POPULATIONS})
    outcome = mg.evaluate(man)
    assert outcome["status"] == "gate-candidate-unverified"
    assert outcome["passing"] == ["raw"]
    man_out = mg.build_manifest(man, "0" * 64, outcome)
    assert man_out["selection"] is None
    assert man_out["binding"] == "none"
    assert man_out["playable"] is False
    assert man_out["outcome"] == "gate-candidate-unverified"


def test_two_clean_readings_are_ambiguous():
    over = {"raw": clean(), "cok-set2": clean()}
    man = make_manifest({p: over for p in mg.POPULATIONS})
    outcome = mg.evaluate(man)
    assert outcome["status"] == "ambiguous"
    assert sorted(outcome["passing"]) == ["cok-set2", "raw"]


def test_pass_in_one_population_only_does_not_pass():
    over_all = {"raw": clean()}
    man = make_manifest({"all_applicable": over_all})  # single_record_blocks still fails raw
    outcome = mg.evaluate(man)
    assert outcome["candidates"]["raw"]["passes_all_populations"] is False
    assert outcome["status"] == "unresolved"


def test_g4_is_a_gate_not_ignored():
    # A reading whose only failure is fixed-bank-0 still fails.
    over = {"cok-set1": bad("fixed-bank-0", 7)}
    man = make_manifest({p: over for p in mg.POPULATIONS})
    outcome = mg.evaluate(man)
    assert outcome["candidates"]["cok-set1"]["passes_all_populations"] is False
    assert outcome["candidates"]["cok-set1"]["populations"]["all_applicable"]["failing_gates"] == [
        "G4-no-bank-0"]


def test_each_gate_is_checked_for_each_reason():
    for reason, gate in (("out-of-range", "G1-in-range"), ("below-zero", "G2-non-negative"),
                         ("other-set-bank", "G3-own-bank"), ("fixed-bank-0", "G4-no-bank-0")):
        row = mg.gate_row(cand(valid=5, reasons={reason: 1}))
        assert row["failing_gates"] == [gate]


# ---- refusals -------------------------------------------------------------------

@pytest.mark.parametrize("mutate", [
    lambda m: m.__setitem__("schema", "openua.other"),
    lambda m: m.__setitem__("version", 2),
    lambda m: m.__setitem__("status", "resolved"),
    lambda m: m.__setitem__("playable", True),
    lambda m: m["comparison"].pop("single_record_blocks"),
    lambda m: m["comparison"]["all_applicable"]["candidates"].pop("raw"),
    lambda m: m["comparison"]["all_applicable"]["candidates"]["raw"].__setitem__("valid", 99999),
    lambda m: m["comparison"]["all_applicable"]["candidates"]["raw"]["reasons"].__setitem__("out-of-range", -1),
    lambda m: (m["comparison"]["all_applicable"]["candidates"]["raw"]["reasons"].pop("out-of-range"),
               m["comparison"]["all_applicable"]["candidates"]["raw"]["reasons"].__setitem__("unknown", 5)),
])
def test_bad_manifests_are_refused(tmp_path, mutate):
    man = make_manifest()
    mutate(man)
    p = write_manifest(tmp_path / "rel", man)
    with pytest.raises(mg.GateInputError):
        mg.load_manifest(p)
    assert mg.main(["--relation", str(p), "-o", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out" / mg.OUT_JSON).exists()


def test_missing_manifest_is_refused(tmp_path):
    assert mg.main(["--relation", str(tmp_path / "nope.json"), "-o", str(tmp_path / "out")]) == 2


def test_non_json_is_refused(tmp_path):
    p = tmp_path / "rel" / mg.IN_FILE
    p.parent.mkdir(parents=True)
    p.write_text("not json", encoding="utf-8")
    with pytest.raises(mg.GateInputError):
        mg.load_manifest(p)


def test_output_inside_relation_folder_is_refused(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    assert mg.main(["--relation", str(p), "-o", str(tmp_path / "rel")]) == 2


def test_repo_output_outside_data_is_refused(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    assert mg.main(["--relation", str(p), "-o", str(REPO_ROOT / "tools" / "x")]) == 2


# ---- outputs ----------------------------------------------------------------------

def test_outputs_are_deterministic(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    assert mg.main(["--relation", str(p), "-o", str(out_a)]) == 1
    assert mg.main(["--relation", str(p), "-o", str(out_b)]) == 1
    for name in (mg.OUT_JSON, mg.OUT_MD):
        assert (out_a / name).read_bytes() == (out_b / name).read_bytes()


def test_no_absolute_paths_in_outputs(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    out = tmp_path / "out"
    mg.main(["--relation", str(p), "-o", str(out)])
    text = (out / mg.OUT_JSON).read_text(encoding="utf-8") + (out / mg.OUT_MD).read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    assert str(REPO_ROOT) not in text
    assert "C:\\" not in text and "G:\\" not in text


def test_output_is_non_playable_and_unbound(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    out = tmp_path / "out"
    rc = mg.main(["--relation", str(p), "-o", str(out)])
    assert rc == 1
    data = json.loads((out / mg.OUT_JSON).read_text(encoding="utf-8"))
    assert data["playable"] is False
    assert data["binding"] == "none"
    assert data["selection"] is None
    assert data["outcome"] == "unresolved"
    assert data["schema"] == mg.SCHEMA_OUT


def test_source_manifest_is_not_modified(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    before = sha(p)
    mg.main(["--relation", str(p), "-o", str(tmp_path / "out")])
    assert sha(p) == before


def test_report_states_unresolved_and_limits(tmp_path):
    p = write_manifest(tmp_path / "rel", make_manifest())
    out = tmp_path / "out"
    mg.main(["--relation", str(p), "-o", str(out)])
    text = (out / mg.OUT_MD).read_text(encoding="utf-8")
    assert "## Outcome: unresolved" in text
    assert "playable: false" in text.lower()
    assert "ASSUMPTION" in text


# ---- retail anchor (skipped unless the user's local slice-7 output exists) ----

@pytest.mark.skipif(not RETAIL_RELATION.is_file(),
                    reason="local slice-7 output not present under data/")
def test_retail_relation_is_unresolved():
    man, _ = mg.load_manifest(RETAIL_RELATION)
    outcome = mg.evaluate(man)
    assert outcome["status"] == "unresolved"
    raw = outcome["candidates"]["raw"]["populations"]["all_applicable"]
    assert raw["gate_counts"]["G1-in-range"] == 8071
    assert raw["scored_cells"] == 31980
