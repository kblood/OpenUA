"""Checks for tools/por_abnormal_consumers_audit.py (T9.11). Synthetic run folders first: events.json records,
shot bytes and mtimes set with os.utime, a fake plane-2 function, and temporary tool folders for the scan.
The real-data tests read data/work/por-text and the install GEO block read only, and skip when those are
absent."""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import por_abnormal_consumers_audit as M  # noqa: E402
import por_ceiling_walked as pcw  # noqa: E402


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _plane2(block: str, x: int, y: int) -> int:
    """Fake plane 2: the cell's x, offset, so that different cells give different values."""
    return 100 + x


def _record(index, x, status, reason, png_file, png_bytes, presses=None, n=1, ok=False, abnormal=True):
    rec = {"index": index, "block": "GEO2.DAX/20", "x": x, "y": 0, "status": status, "reason": reason,
           "after": {"abnormal": abnormal,
                     "png": {"file": png_file, "sha256": _sha(png_bytes)} if png_file else None}}
    if presses is not None:
        rec["recovery"] = {"n": n, "ok": ok, "presses": presses, "detail": "synthetic"}
    return rec


def _make_run(root: Path, name: str, records, files):
    """files: {relative name: (bytes, mtime seconds)}. Writes events.json and the shots."""
    run = root / name
    (run / "shots").mkdir(parents=True, exist_ok=True)
    (run / "events.json").write_text(json.dumps({"records": records}), encoding="utf-8")
    for rel, (data, mt) in files.items():
        path = run / rel
        path.write_bytes(data)
        os.utime(path, (mt, mt))
    return run


B1 = b"synthetic start bytes of record one"
B3 = b"synthetic start bytes of record three"
BF = b"synthetic key-try bytes"


def _two_chain_run(root: Path, name: str = "ev-syn"):
    """Record 1 (x=1) and record 3 (x=3) both start a chain with n=1. The head file abnormal-01.png has
    record 3's start bytes and is written after record 3's start: the owner is record 3, the first
    abnormal record is 1 (the T9.8 rule)."""
    records = [
        _record(1, 1, "failed", "abnormal-stuck", "shots/cell001-after.png", B1, presses=["f1", "e1"]),
        _record(3, 3, "failed", "abnormal-stuck", "shots/cell003-after.png", B3, presses=["f1"]),
    ]
    files = {
        "shots/cell001-after.png": (B1, 1_000),
        "shots/cell003-after.png": (B3, 2_000),
        "shots/abnormal-01.png": (B3, 3_000),
        "shots/abnormal-01-after-f1.png": (BF, 3_100),
    }
    return _make_run(root, name, records, files)


# ---------------------------------------------------------------------------
# Owner rule against the first-abnormal rule (synthetic)
# ---------------------------------------------------------------------------

def test_owner_is_the_byte_identical_chain_and_first_rule_is_wrong(tmp_path):
    _two_chain_run(tmp_path)
    truth = M.run_truth(tmp_path, "ev-syn", _plane2, {})
    rows = {r["file"]: r for r in truth["files"]}
    head = rows["shots/abnormal-01.png"]
    assert head["true_owner"] == 3
    assert head["true_method"] == "byte-identical-start"
    assert head["first_abnormal_record"] == 1
    assert head["rule_a_changed"] is True
    assert head["true_plane2"] == 103 and head["first_plane2"] == 101
    label = rows["shots/abnormal-01-after-f1.png"]
    assert label["true_owner"] == 3, "the latest chain that pressed f1 before the file is record 3"
    assert truth["abnormal_files"] == 2


def test_no_change_when_the_only_chain_is_the_first(tmp_path):
    records = [_record(2, 2, "failed", "abnormal-stuck", "shots/cell002-after.png", B1, presses=["f1"])]
    files = {"shots/cell002-after.png": (B1, 1_000), "shots/abnormal-01.png": (B1, 2_000)}
    _make_run(tmp_path, "ev-one", records, files)
    truth = M.run_truth(tmp_path, "ev-one", _plane2, {})
    head = truth["files"][0]
    assert head["true_owner"] == 2 and head["first_abnormal_record"] == 2
    assert head["rule_a_changed"] is False


def test_exposure_counts_changed_files(tmp_path):
    _two_chain_run(tmp_path)
    truth = M.run_truth(tmp_path, "ev-syn", _plane2, {})
    ex = M.exposure({"ev-syn": truth})  # RUNS names only; use the same structure directly
    assert ex["files_total"] == 2 and ex["files_changed"] == 2
    assert ex["by_plane2"]["103"]["true_owner_files"] == 2
    assert ex["by_plane2"]["101"]["rule_a_files"] == 2


# ---------------------------------------------------------------------------
# Claims: verdict logic and named-shot selection (synthetic)
# ---------------------------------------------------------------------------

def _shot(file, abnormal=False, sha_ok=True):
    return {"run": "r", "record": 1, "status": "ok", "reason": None, "key": "after", "file": file,
            "plane2": 141, "abnormal": abnormal, "sha_ok": sha_ok}


def test_claim_safe_when_named_and_count_matches():
    c = M._claim("T", "t", "d", "tool", [_shot("shots/cell001-after.png"), _shot("shots/cell002-after.png")], 2)
    assert c["verdict"] == "SAFE" and c["named_shots"] == 2 and c["abnormal_shots"] == 0


def test_claim_at_risk_when_an_unnamed_file_is_used():
    c = M._claim("T", "t", "d", "tool", [_shot("shots/abnormal-01.png", abnormal=True)], 1)
    assert c["verdict"] == "AT RISK" and c["abnormal_shots"] == 1


def test_claim_changed_when_the_count_differs_from_the_doc():
    c = M._claim("T", "t", "d", "tool", [_shot("shots/cell001-after.png")], 2)
    assert c["verdict"].startswith("CHANGED")


def test_claim_at_risk_when_sha_is_unverified():
    c = M._claim("T", "t", "d", "tool", [_shot("shots/cell001-after.png", sha_ok=False)], 1)
    assert c["verdict"].startswith("AT RISK") and c["sha_unverified"] == 1


def test_named_shots_flags_a_changed_file(tmp_path):
    records = [_record(1, 1, "ok", None, "shots/cell001-after.png", B1, abnormal=False)]
    files = {"shots/cell001-after.png": (B1 + b"tampered", 1_000)}
    run = _make_run(tmp_path, "ev-tamper", records, files)
    out = M.named_shots("ev-tamper", run, records, _plane2, ("after",), lambda r: True)
    assert len(out) == 1 and out[0]["sha_ok"] is False and out[0]["abnormal"] is False


def test_named_shots_marks_abnormal_names(tmp_path):
    records = [_record(1, 1, "failed", "abnormal-stuck", "shots/abnormal-01.png", B1)]
    run = _make_run(tmp_path, "ev-abn", records, {"shots/abnormal-01.png": (B1, 1_000)})
    out = M.named_shots("ev-abn", run, records, _plane2, ("after",), lambda r: True)
    assert out[0]["abnormal"] is True and out[0]["sha_ok"] is True


# ---------------------------------------------------------------------------
# Inventory: AST evidence, line resolution, the scan (synthetic tool folders)
# ---------------------------------------------------------------------------

EVIDENCE_SRC = '''"""Docstring mentions abnormal-01.png and shots/abnormal-02.png (not code)."""
import por_ceiling_walked as pcw

def load(rec):
    """Another docstring: abnormal-03.png."""
    png = pcw._png_of(rec, "after")
    pcw.read_shot(None, png)
    name = "shots/abnormal-%02d.png" % 4
    prose = "the abnormal-05 frame is a sentence with spaces, not a path"
    return name, prose
'''


def test_ast_evidence_reads_code_not_docstrings(tmp_path):
    path = tmp_path / "sample_tool.py"
    path.write_text(EVIDENCE_SRC, encoding="utf-8")
    ev = M.code_evidence(path)
    assert "_png_of" in ev["named_or_frame_readers"] and "read_shot" in ev["named_or_frame_readers"]
    assert "shots/abnormal-%02d.png" in ev["abnormal_or_png_strings"]
    assert not any("spaces" in s or "sentence" in s for s in ev["abnormal_or_png_strings"]), "prose is not a path"
    assert not any("abnormal-01" in s or "abnormal-03" in s for s in ev["abnormal_or_png_strings"]), \
        "docstring text is not code"


def test_find_line_returns_first_match_or_none(tmp_path):
    path = tmp_path / "t.py"
    path.write_text("alpha\nbeta needle\ngamma needle\n", encoding="utf-8")
    assert M.find_line(path, "needle") == 2
    assert M.find_line(path, "absent") is None


def test_scan_finds_uncurated_tools_and_skips_the_audit_itself(tmp_path):
    (tmp_path / "mystery_tool.py").write_text('X = "shots/abnormal-07.png"\n', encoding="utf-8")
    (tmp_path / "por_abnormal_consumers_audit.py").write_text('Y = "abnormal-09"\n', encoding="utf-8")
    (tmp_path / "plain_tool.py").write_text("print('hello')\n", encoding="utf-8")
    scan = M.scan_tools(tmp_path)
    assert "mystery_tool" in scan["flagged"] and "mystery_tool" in scan["uncurated"]
    assert "plain_tool" not in scan["flagged"]
    assert "por_abnormal_consumers_audit" not in scan["flagged"]


def test_every_curated_reader_exists_and_its_anchors_resolve():
    missing_file = [r["tool"] for r in M.READERS if not (TOOLS / (r["tool"] + ".py")).is_file()]
    assert not missing_file, missing_file
    rows = M.inventory(TOOLS)
    bad = [(r["tool"], a["label"]) for r in rows for a in r["anchors"] if a["line"] is None]
    assert not bad, "anchors not found in the tool files (stale citation): %s" % bad


def test_readers_that_are_named_only_have_no_unnamed_file_reads():
    rows = {r["tool"]: r for r in M.inventory(TOOLS)}
    for tool in ("por_event_picture_match", "por_event_picture_match_failed", "por_ceiling_walked"):
        ev = rows[tool]["code"]
        assert "abnormal-" not in " ".join(ev["abnormal_or_png_strings"]), tool
    for tool in ("por_observed_text_table", "por_observed_text_table_a1", "por_text_gate"):
        assert not (set(rows[tool]["code"]["named_or_frame_readers"]) & M.PNG_READERS), tool


# ---------------------------------------------------------------------------
# Output rules and refusals
# ---------------------------------------------------------------------------

def test_absolute_path_pattern():
    assert M._ABS_RE.search("G:/Games/Pool of Radiance/POOLRAD")
    assert M._ABS_RE.search("C:\\Modding\\OpenUA")
    assert M._ABS_RE.search("/c/Modding/OpenUA")
    assert not M._ABS_RE.search("shots/abnormal-01.png")
    assert not M._ABS_RE.search("docs/por-abnormal-consumers-audit.md")


def test_out_must_sit_under_data_and_outside_the_runs(tmp_path):
    runs = tmp_path / "data" / "runs"
    with pytest.raises(M.Refusal):
        M.check_out(tmp_path / "out", runs)
    with pytest.raises(M.Refusal):
        M.check_out(runs / "out", runs)
    M.check_out(tmp_path / "data" / "out", runs)  # allowed


def test_install_refusal_is_named(tmp_path):
    with pytest.raises(M.Refusal):
        M.build(tmp_path, [], tmp_path / "no-such-install", None, TOOLS)


# ---------------------------------------------------------------------------
# C6 verdict: current stored file against the pre-T910 copy (synthetic, T9.13)
# ---------------------------------------------------------------------------

def _stored_doc(rows):
    return {"schema": "openua.por-observed-screen-class", "schema_version": 1, "tool": "tools/por_observed_screen_class.py",
            "shots": [{"run": "ev-syn", "file": f, "index": idx, "value": v} for f, idx, v in rows]}


def test_c6_verdict_resolved_only_when_current_is_clean_and_pre_is_stale():
    truth = [{"run": "ev-syn", "file": "shots/abnormal-01.png", "true_owner": 3, "true_plane2": 140}]
    stale_doc = _stored_doc([("shots/abnormal-01.png", 1, 143)])
    clean_doc = _stored_doc([("shots/abnormal-01.png", 3, 140)])
    cur_clean = M._stored_check(("cur.json", clean_doc), truth)
    cur_stale = M._stored_check(("cur.json", stale_doc), truth)
    pre_stale = M._stored_check(("pre.json", stale_doc), truth)
    pre_clean = M._stored_check(("pre.json", clean_doc), truth)
    absent = M._stored_check(None, truth)
    assert cur_clean["stale_rows"] == 0 and cur_stale["stale_rows"] == 1
    assert M.c6_verdict(cur_clean, pre_stale) == "RESOLVED (regenerated T9.12)"
    assert M.c6_verdict(cur_clean, pre_clean) == "CURRENT"
    assert M.c6_verdict(cur_clean, absent) == "CURRENT"
    assert M.c6_verdict(cur_stale, pre_stale) == "STALE"
    assert M.c6_verdict(absent, pre_stale) == "NOT FOUND"
    assert cur_stale["stale_by_value"] == {"143 -> 140": 1}


# ---------------------------------------------------------------------------
# Real data (read only; skipped when the run folders or the install are absent)
# ---------------------------------------------------------------------------

REAL_ROOT = REPO / "data" / "work" / "por-text"


def _real_or_skip():
    missing = [r for r in M.RUNS if not (REAL_ROOT / r / "events.json").is_file()]
    if missing:
        pytest.skip("real run folders absent: " + ", ".join(missing))
    install = M.resolve_install(None)
    if not install.is_dir():
        pytest.skip("retail install folder absent (plane 2 comes from its GEO block)")
    return install


@pytest.fixture(scope="module")
def real_doc():
    install = _real_or_skip()
    return M.build(REAL_ROOT, M.RUNS, install, M.DEFAULT_STORED, TOOLS, M.DEFAULT_STORED_PRE)


def _claim_of(doc, cid):
    return next(c for c in doc["claims"] if c["id"] == cid)


def test_real_picture_and_ceiling_claims_are_safe(real_doc):
    for cid in ("C1a", "C1b", "C2", "C3", "C4"):
        assert _claim_of(real_doc, cid)["verdict"] == "SAFE", cid
    assert _claim_of(real_doc, "C1a")["computed"] == 2
    assert _claim_of(real_doc, "C1b")["computed"] == 2
    assert _claim_of(real_doc, "C2")["computed"] == 2
    assert all(not s["abnormal"] for s in _claim_of(real_doc, "C1b")["shots"])


def test_real_plane2_cross_check_has_no_mismatch(real_doc):
    checks = real_doc["scope"]["plane2_checks"]
    assert checks["checked"] > 0 and checks["mismatch"] == 0


def test_real_t97_abnormal_files_belong_to_record_3(real_doc):
    rows = [r for r in real_doc["exposure"]["files"] if r["run"] == "ev-t97"]
    assert rows and all(r["true_owner"] == 3 for r in rows)
    assert all(r["first_abnormal_record"] == 1 for r in rows)
    assert all(r["true_plane2"] == 140 and r["first_plane2"] == 143 for r in rows)


def test_real_exposure_and_stale_stored_rows(real_doc):
    ex = real_doc["exposure"]
    assert ex["files_total"] == 60 and ex["files_changed"] == 21
    # T9.13 (after T9.12): the stored screen-class JSON was regenerated from the fixed tool (owner rule), so the
    # current file has 0 stale rows and C6 reports RESOLVED. The pre-T910 copy keeps the old 14 stale rows and
    # is still STALE. The pins below were 14 and STALE for the single stored file before T9.12.
    c6 = _claim_of(real_doc, "C6")
    assert c6["verdict"] == "RESOLVED (regenerated T9.12)"
    assert c6["current"]["stale_rows"] == 0 and c6["stale_rows"] == 0
    assert c6["current"]["computed"] == 44 and c6["current"]["file"].endswith("por-observed-screen-class/observed-screen-class.json")
    assert c6["pre_t910"]["stale_rows"] == 14 and c6["pre_t910"]["verdict"] == "STALE"
    assert c6["pre_t910"]["file"].endswith("observed-screen-class-pre-T910.json")
    assert _claim_of(real_doc, "C5")["fullscreen_positive_owner_changed"] == 7


def test_real_inventory_is_complete_and_citations_resolve(real_doc):
    assert real_doc["scan"]["uncurated"] == []
    assert all(a["line"] is not None for r in real_doc["readers"] for a in r["anchors"])
    # T9.13: the t97 anchors cite the CORRECTED wording (owner rule, T9.12). The historical first-abnormal wording
    # found by T9.11 must now be gone from the tool file; 'gone' True is the expected state of each superseded text.
    t97 = next(r for r in real_doc["readers"] if r["tool"] == "por_event_t97_check")
    assert {a["label"] for a in t97["anchors"]} >= {"corrected comment (owner record)", "corrected column label",
                                                    "corrected output prose"}
    assert t97["superseded"] and all(s["gone"] for s in t97["superseded"])


def test_real_outputs_carry_no_absolute_path(real_doc):
    text = M.render_md(real_doc) + json.dumps(real_doc)
    assert not M._ABS_RE.search(text)
    assert real_doc["playable"] is False and real_doc["label"] == "hypothesis"
