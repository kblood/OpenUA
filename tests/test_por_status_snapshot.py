"""Checks for tools/por_status_snapshot.py (synthetic temp trees; read-only).

The real-tree smoke test only reads data/work and docs/ and skips when data/work
is absent. Nothing here starts a process or an emulator; the process list is
injected or the command is replaced by a failing stub.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOL = REPO / "tools" / "por_status_snapshot.py"

_spec = importlib.util.spec_from_file_location("por_status_snapshot", TOOL)
snap_mod = importlib.util.module_from_spec(_spec)
sys.modules["por_status_snapshot"] = snap_mod
_spec.loader.exec_module(snap_mod)

NOW = datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)


def _write(path: Path, text: str) -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(text, encoding="utf-8")
	return path


def _no_procs():
	return []


def _tree(tmp_path: Path) -> Path:
	"""A fake repository with tools/, data/work/ and docs/ (no real data)."""
	root = tmp_path / "fake-repo"
	root.mkdir()
	# Two tools that mention tier-a; one that does not.
	_write(root / "tools" / "por_to_frua.py",
		'"""tier-a generator."""\nLOSS = "loss-report.md"\n')
	_write(root / "tools" / "por_text_event.py",
		'"""tier-a adder."""\nREPORT_JSON = "text-event-report.json"\n')
	_write(root / "tools" / "por_plain.py", '"""No verdict here."""\nX = "loss-report.md"\n')
	work = root / "data" / "work"
	_write(work / "por-to-frua" / "area2" / "loss-report.md",
		"# Loss\n\ntier-a: pass\n\nplayable: false\n")
	_write(work / "por-text-event" / "cell" / "text-event-report.json",
		json.dumps({"schema": "x", "playable": False, "tier_a": "fail", "tier_c": "not-run"}))
	_write(work / "por-empty" / "notes.md", "# nothing here\n")
	_write(work / "other-folder" / "loss-report.md", "tier-a: pass\n")  # not por-*
	_write(root / "docs" / "por-conversion-plan.md", "# plan\n")
	return root


# --- 1. Tier A discovery ----------------------------------------------------

def test_tier_a_discovery_rows_verdicts_and_folders(tmp_path):
	root = _tree(tmp_path)
	t = snap_mod.scan_tier_a(root)
	assert t["folders_scanned"] == 3  # por-to-frua, por-text-event, por-empty; other-folder excluded
	assert t["folders_with_result"] == 2
	assert t["result_files"] == 2
	assert t["verdict_counts"] == {"fail": 1, "pass": 1}
	rows = {r["folder"]: r for r in t["results"]}
	assert rows["por-to-frua"]["tool"] == "por_to_frua"
	assert rows["por-to-frua"]["playable"] is False and rows["por-to-frua"]["tier_c"] is None
	assert rows["por-text-event"]["tool"] == "por_text_event"
	assert rows["por-text-event"]["tier_c"] == "not-run"
	assert rows["por-text-event"]["format"] == "json"
	assert t["playable_counts"] == {"false": 2, "true": 0, "absent": 0}


def test_tier_a_paths_are_relative(tmp_path):
	root = _tree(tmp_path)
	t = snap_mod.scan_tier_a(root)
	for r in t["results"]:
		assert not Path(r["path"]).is_absolute()
		assert r["path"].startswith("data/work/por-")


def test_tier_a_ignores_files_without_verdict_and_non_por_folders(tmp_path):
	root = _tree(tmp_path)
	t = snap_mod.scan_tier_a(root)
	assert all("other-folder" not in r["path"] for r in t["results"])
	assert all("por-empty" not in r["path"] for r in t["results"])


def test_tier_a_ambiguous_attribution_is_reported_not_guessed(tmp_path):
	root = tmp_path / "amb"
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\nN = "shared-report.md"\n')
	_write(root / "tools" / "por_two.py", '"""tier-a two."""\nN = "shared-report.md"\n')
	_write(root / "data" / "work" / "por-x" / "shared-report.md", "tier-a: pass\n")
	t = snap_mod.scan_tier_a(root)
	assert t["results"][0]["tool"] == "ambiguous: por_one|por_two"


def test_tier_a_attribution_narrowed_by_file_text(tmp_path):
	root = tmp_path / "narrow"
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\nN = "shared-report.json"\n')
	_write(root / "tools" / "por_two.py", '"""tier-a two."""\nN = "shared-report.json"\n')
	_write(root / "data" / "work" / "por-x" / "shared-report.json",
		json.dumps({"schema": "openua.por-two", "tier_a": "pass"}))
	t = snap_mod.scan_tier_a(root)
	assert t["results"][0]["tool"] == "por_two"


def test_tier_a_empty_when_no_data_work(tmp_path):
	root = tmp_path / "bare"
	root.mkdir()
	t = snap_mod.scan_tier_a(root)
	assert t["folders_scanned"] == 0 and t["result_files"] == 0


def test_tier_a_skips_unparseable_json(tmp_path):
	root = tmp_path / "bad"
	_write(root / "data" / "work" / "por-bad" / "r.json", '{"tier_a": "pass", ')
	assert snap_mod.scan_tier_a(root)["result_files"] == 0


def _two_tools(root: Path, shared: str = "shared-report.md"):
	"""Two tier-a tools that both name `shared`, so a file name alone is ambiguous."""
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\nN = "%s"\n' % shared)
	_write(root / "tools" / "por_two.py", '"""tier-a two."""\nN = "%s"\n' % shared)


def test_attribution_by_tool_key_beats_file_name(tmp_path):
	# The file name is named by por_one only (unique), but the JSON key says por_two.
	root = tmp_path / "order"
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\nN = "result.json"\n')
	_write(root / "tools" / "por_two.py", '"""tier-a two."""\n')
	_write(root / "data" / "work" / "por-x" / "result.json",
		json.dumps({"tool": "tools/por_two.py", "tier_a": "pass", "playable": False}))
	r = snap_mod.scan_tier_a(root)["results"][0]
	assert r["tool"] == "por_two" and r["attribution"] == "key"


def test_attribution_by_tool_key_resolves_ambiguity(tmp_path):
	root = tmp_path / "keyamb"
	_two_tools(root)
	_write(root / "data" / "work" / "por-x" / "shared-report.md", "tier-a: pass\n")
	_write(root / "data" / "work" / "por-x" / "shared-report.json",
		json.dumps({"tool": "por_one", "tier_a": "pass"}))
	t = snap_mod.scan_tier_a(root)
	by_path = {r["path"]: r for r in t["results"]}
	assert by_path["data/work/por-x/shared-report.json"]["tool"] == "por_one"
	assert by_path["data/work/por-x/shared-report.json"]["attribution"] == "key"
	assert by_path["data/work/por-x/shared-report.md"]["tool"] == "ambiguous: por_one|por_two"
	assert t["classes"]["by_key"] == 1 and t["classes"]["ambiguous"] == 1


def test_attribution_by_schema_key(tmp_path):
	root = tmp_path / "schemakey"
	_two_tools(root)
	_write(root / "data" / "work" / "por-x" / "shared-report.json",
		json.dumps({"schema": "openua.por-two", "tier_a": "fail"}))
	r = snap_mod.scan_tier_a(root)["results"][0]
	assert r["tool"] == "por_two" and r["attribution"] == "key"


def test_key_naming_no_tool_file_falls_through_to_file_name(tmp_path):
	root = tmp_path / "badkey"
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\nN = "only.json"\n')
	_write(root / "data" / "work" / "por-x" / "only.json",
		json.dumps({"tool": "tools/por_missing.py", "schema": "openua.por-also-missing",
			"tier_a": "pass"}))
	r = snap_mod.scan_tier_a(root)["results"][0]
	assert r["tool"] == "por_one" and r["attribution"] == "name"


def test_attribution_by_unique_file_name(tmp_path):
	root = tmp_path / "uniq"
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\nN = "solo-report.md"\n')
	_write(root / "data" / "work" / "por-x" / "solo-report.md", "tier-a: pass\n")
	r = snap_mod.scan_tier_a(root)["results"][0]
	assert r["tool"] == "por_one" and r["attribution"] == "name"
	assert snap_mod.scan_tier_a(root)["classes"]["by_file_name"] == 1


def test_ambiguous_only_without_key_or_unique_name(tmp_path):
	root = tmp_path / "ambclass"
	_two_tools(root)
	_write(root / "data" / "work" / "por-x" / "shared-report.md", "tier-a: pass\n")
	t = snap_mod.scan_tier_a(root)
	assert t["results"][0]["attribution"] == "ambiguous"
	assert t["classes"] == {"by_key": 0, "by_file_name": 0, "copies": 0,
		"ambiguous": 1, "unattributed": 0}


def test_unattributed_when_no_tool_names_the_file(tmp_path):
	root = tmp_path / "unattr"
	_write(root / "tools" / "por_one.py", '"""tier-a one."""\n')
	_write(root / "data" / "work" / "por-x" / "stray.md", "tier-a: pass\n")
	t = snap_mod.scan_tier_a(root)
	assert t["results"][0]["tool"] == "unattributed"
	assert t["results"][0]["attribution"] == "unattributed"
	assert t["classes"]["unattributed"] == 1


def test_handoff_copies_are_counted_not_results_not_ambiguous(tmp_path):
	root = tmp_path / "copies"
	_two_tools(root, shared="loss-report.md")
	handoff = root / "data" / "work" / "por-handoff" / "pack"
	# Copies: under observed/, source/ or design/ (at any depth below the pack).
	_write(handoff / "observed" / "per-cell" / "loss-report.md", "tier-a: pass\n")
	_write(handoff / "source" / "loss-report.md", "tier-a: pass\n")
	_write(handoff / "design" / "deep" / "loss-report.md", "tier-a: pass\n")
	# Not copies: directly in the pack folder, and no verdict at all in the copy.
	_write(handoff / "loss-report.md", "tier-a: pass\n")
	_write(handoff / "source" / "notes.md", "no verdict here\n")
	t = snap_mod.scan_tier_a(root)
	assert t["classes"]["copies"] == 3
	assert t["copy_paths"] == [
		"data/work/por-handoff/pack/design/deep/loss-report.md",
		"data/work/por-handoff/pack/observed/per-cell/loss-report.md",
		"data/work/por-handoff/pack/source/loss-report.md",
	]
	paths = {r["path"] for r in t["results"]}
	assert paths == {"data/work/por-handoff/pack/loss-report.md"}
	assert t["result_files"] == 1
	assert t["classes"]["ambiguous"] == 1  # only the pack-level file, which two tools name
	assert all(not r["path"].startswith("data/work/por-handoff/pack/observed")
		for r in t["results"])


def test_handoff_copy_skip_applies_to_json_with_key(tmp_path):
	root = tmp_path / "copykey"
	_write(root / "tools" / "por_observed_events.py", '"""tier-a events."""\n')
	_write(root / "data" / "work" / "por-handoff" / "pack" / "observed" / "shared"
		/ "observed-events.json",
		json.dumps({"tool": "tools/por_observed_events.py", "tier_a": "pass"}))
	t = snap_mod.scan_tier_a(root)
	assert t["result_files"] == 0 and t["classes"]["copies"] == 1
	assert t["classes"]["by_key"] == 0


def test_class_counts_are_in_json_and_markdown(tmp_path):
	root = tmp_path / "report"
	_two_tools(root)
	_write(root / "data" / "work" / "por-x" / "shared-report.md", "tier-a: pass\n")
	_write(root / "data" / "work" / "por-x" / "k.json",
		json.dumps({"schema": "openua.por-one", "tier_a": "pass"}))
	_write(root / "data" / "work" / "por-handoff" / "p" / "source" / "shared-report.md",
		"tier-a: pass\n")
	s = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	assert s["tier_a"]["classes"] == {"by_key": 1, "by_file_name": 0, "copies": 1,
		"ambiguous": 1, "unattributed": 0}
	md = snap_mod.render_markdown(s)
	assert ("by key 1, by file name 0, copies 1 (not result files), ambiguous 1, "
		"unattributed 0") in md


# --- 2. Full-suite logs -----------------------------------------------------

def _set_mtime(path: Path, epoch: float):
	os.utime(path, (epoch, epoch))


def test_full_suite_latest_by_mtime_and_last_summary_line(tmp_path):
	root = tmp_path / "suite"
	work = root / "data" / "work"
	old = _write(work / "full-suite-a.txt",
		"collecting\n3 passed, 1 skipped in 1.0s\n5170 passed, 298 skipped in 4.5s\n")
	new = _write(work / "full-suite-b.txt",
		"blah\n1 failed, 4763 passed, 291 skipped in 425.59s\n\n")
	_set_mtime(old, 1_700_000_000)
	_set_mtime(new, 1_800_000_000)
	fs = snap_mod.scan_full_suite(root)
	assert [d["file"] for d in fs["logs"]] == ["data/work/full-suite-a.txt", "data/work/full-suite-b.txt"]
	a = fs["logs"][0]
	assert a["summary_line"] == "5170 passed, 298 skipped in 4.5s"
	assert a["counts"] == {"passed": 5170, "skipped": 298}
	assert fs["latest"]["file"] == "data/work/full-suite-b.txt"
	assert fs["latest"]["counts"] == {"failed": 1, "passed": 4763, "skipped": 291}
	assert fs["latest"]["mtime_utc"] == snap_mod._iso(1_800_000_000)
	assert "mtime_epoch" not in fs["latest"]


def test_full_suite_log_without_summary_has_no_counts(tmp_path):
	root = tmp_path / "nosum"
	_write(root / "data" / "work" / "full-suite-x.txt", "no summary here\n")
	fs = snap_mod.scan_full_suite(root)
	assert fs["logs"][0]["counts"] is None and fs["logs"][0]["summary_line"] is None


def test_full_suite_none_when_absent(tmp_path):
	fs = snap_mod.scan_full_suite(tmp_path)
	assert fs == {"logs": [], "latest": None}


# --- 3. Plan ----------------------------------------------------------------

PLAN_TEXT = """# Plan

## Progress log

- **2026-11-20 - Wave 6 done.** text
- **2026-11-21 02:02 - loop tick.** text
- **2026-11-21 full PoR suite.** text

## Roadmap

- T1.1 DONE (Haiku): finished
- T2.1 H: pending design
- T2.2 H+ORCH: also pending
- T3.1 BLOCKED on the user
- T3.2 STARTED by a subagent
- T4.1 no tag on this line
- T5.1 DONE (orchestrator) later
Not a task line: T9.9 DONE
"""


def test_plan_counts_latest_entry_and_tags(tmp_path):
	root = tmp_path / "plan"
	_write(root / "docs" / "por-conversion-plan.md", PLAN_TEXT)
	pl = snap_mod.scan_plan(root)
	assert pl["present"] is True
	assert pl["dated_entries"] == 3
	assert pl["latest_dated_entry"] == {"date": "2026-11-21", "line": 7, "time": None}
	assert pl["task_lines"] == {"total": 7, "done": 2, "h": 2, "blocked": 1,
		"started": 1, "untagged": 1}
	assert pl["distinct_task_ids"] == 7


def test_plan_absent(tmp_path):
	assert snap_mod.scan_plan(tmp_path) == {"present": False}


def test_plan_latest_entry_prefers_later_date_over_file_order(tmp_path):
	root = tmp_path / "plan2"
	_write(root / "docs" / "por-conversion-plan.md",
		"- **2026-11-21 02:02 - newer.**\n- **2026-11-20 - older, later in file.**\n")
	pl = snap_mod.scan_plan(root)
	assert pl["latest_dated_entry"]["date"] == "2026-11-21"
	assert pl["latest_dated_entry"]["time"] == "02:02"


# --- 4. Notes and evidence status -------------------------------------------

EVIDENCE_TEXT = """# evidence

**Counts** (3 rows): hypothesis 2, not-run 1.

| # | Claim | Status | Strength | Limits | Evidence |
|---|---|---|---|---|---|
| 1 | a | `hypothesis` | x | y | z |
| 2 | b | **hypothesis** (lead) | x | y | z |
| 3 | c | not-run | x | y | z |
"""


def test_docs_not_run_wording_and_evidence_labels(tmp_path):
	root = tmp_path / "docs-case"
	_write(root / "docs" / "por-a.md", "This step was not run. Also NOT run here.\n")
	_write(root / "docs" / "por-b.md", "Nothing to report.\n")
	_write(root / "docs" / "por-c.md", "The step is not running and is not-run label.\n")
	_write(root / "docs" / "por-evidence-status.md", EVIDENCE_TEXT)
	d = snap_mod.scan_docs(root)
	assert d["notes_scanned"] == 4  # por-a, por-b, por-c and the evidence-status note itself
	assert d["notes_with_not_run_wording"] == 1
	assert d["notes"] == [{"path": "docs/por-a.md", "not_run": 1, "NOT_run": 1}]
	ev = d["evidence_status"]
	assert ev["present"] is True
	assert ev["rows"] == 3 and ev["stated_rows"] == 3
	assert ev["label_counts"]["hypothesis"] == 2
	assert ev["label_counts"]["not-run"] == 1
	assert ev["unmatched_rows"] == 0


def test_docs_absent_evidence_file(tmp_path):
	d = snap_mod.scan_docs(tmp_path)
	assert d["notes_scanned"] == 0
	assert d["evidence_status"] == {"present": False}


def test_evidence_unknown_label_is_unmatched(tmp_path):
	root = tmp_path / "ev"
	_write(root / "docs" / "por-evidence-status.md",
		"| 1 | a | mystery | x | y | z |\n| 2 | b | hypothesis | x | y | z |\n")
	ev = snap_mod.scan_docs(root)["evidence_status"]
	assert ev["rows"] == 2 and ev["unmatched_rows"] == 1 and ev["stated_rows"] is None


# --- 5. Processes and overlay -----------------------------------------------

def test_processes_counted_from_injected_list():
	p = snap_mod.scan_processes(lambda: ["dosbox-x.exe", "dosbox-x.exe", "explorer.exe"])
	assert p == {"available": True, "instances": 2, "image_names": ["dosbox-x.exe"]}


def test_processes_none_when_lister_unavailable():
	assert snap_mod.scan_processes(lambda: None) == {
		"available": False, "instances": None, "image_names": []}


def test_list_processes_tolerates_missing_command(monkeypatch):
	def boom(*a, **k):
		raise FileNotFoundError("tasklist")
	monkeypatch.setattr(snap_mod.subprocess, "run", boom)
	assert snap_mod.list_processes() is None


def test_list_processes_tolerates_timeout(monkeypatch):
	def slow(*a, **k):
		raise subprocess.TimeoutExpired(cmd="tasklist", timeout=30)
	monkeypatch.setattr(snap_mod.subprocess, "run", slow)
	assert snap_mod.list_processes() is None


def test_overlay_empty_nonempty_and_missing(tmp_path):
	root = tmp_path / "ov"
	assert snap_mod.scan_overlay(root) == {
		"path": "data/work/dosbox-x/overlay/POOLRAD", "exists": False,
		"entries": None, "empty": None}
	poolrad = root / "data" / "work" / "dosbox-x" / "overlay" / "POOLRAD"
	poolrad.mkdir(parents=True)
	assert snap_mod.scan_overlay(root)["empty"] is True
	_write(poolrad / "SAVGAMA.DAT", "x")
	o = snap_mod.scan_overlay(root)
	assert o["empty"] is False and o["entries"] == 1


# --- assembly, output and safety --------------------------------------------

def test_snapshot_has_all_sections_and_playable_false(tmp_path):
	root = _tree(tmp_path)
	s = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	for key in ("tier_a", "full_suite", "plan", "docs", "processes", "overlay_poolrad"):
		assert key in s
	assert s["playable"] is False
	assert s["generated_utc"] == "2026-11-21T12:00:00+00:00"
	assert s["processes"] == {"available": True, "instances": 0, "image_names": []}


def test_markdown_states_playable_false_and_headline(tmp_path):
	root = _tree(tmp_path)
	s = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	md = snap_mod.render_markdown(s)
	assert "playable: false" in md
	assert "## Headline" in md and "## 1. Tier A results" in md
	assert "| por-to-frua | por_to_frua |" in md


def test_write_outputs_writes_exactly_two_files_under_data(tmp_path):
	root = _tree(tmp_path)
	s = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	out = root / "data" / "snap"
	paths = snap_mod.write_outputs(s, out, root)
	assert sorted(p.name for p in out.iterdir()) == [snap_mod.JSON_NAME, snap_mod.MD_NAME]
	assert len(paths) == 2
	assert json.loads((out / snap_mod.JSON_NAME).read_text(encoding="utf-8"))["playable"] is False


def test_out_dir_outside_data_is_refused(tmp_path):
	root = _tree(tmp_path)
	with pytest.raises(ValueError):
		snap_mod.check_out_dir(root / "elsewhere" / "snap", root)
	with pytest.raises(ValueError):
		snap_mod.check_out_dir(root / "data", root)  # data itself is not a folder under data
	assert snap_mod.check_out_dir(root / "data" / "work" / "s", root) == (
		root / "data" / "work" / "s").resolve()


def test_main_refuses_out_outside_data(tmp_path, capsys):
	code = snap_mod.main(["--out", str(tmp_path / "not-data")])
	assert code == 2
	assert "data/" in capsys.readouterr().err


def test_output_is_deterministic_and_has_no_absolute_paths(tmp_path):
	root = _tree(tmp_path)
	a = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	b = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	ja = json.dumps(a, sort_keys=True)
	assert ja == json.dumps(b, sort_keys=True)
	md = snap_mod.render_markdown(a)
	for text in (ja, md):
		assert str(root) not in text
		assert str(tmp_path) not in text
		assert "C:\\" not in text and "C:/" not in text


def test_no_write_outside_out_dir(tmp_path):
	root = _tree(tmp_path)
	before = sorted(str(p) for p in root.rglob("*"))
	s = snap_mod.build_snapshot(root, now=NOW, process_lister=_no_procs)
	snap_mod.write_outputs(s, root / "data" / "snap", root)
	after = sorted(str(p) for p in root.rglob("*"))
	new = [p for p in after if p not in before]
	assert all(Path(p).parent == root / "data" / "snap" or Path(p) == root / "data" / "snap"
		for p in new), new


# --- real-tree smoke (read only; skips without data/work) --------------------

@pytest.mark.skipif(not (REPO / "data" / "work").is_dir(), reason="data/work is absent")
def test_real_tree_smoke_reads_without_writing():
	s = snap_mod.build_snapshot(REPO, process_lister=_no_procs)
	assert s["playable"] is False
	assert s["plan"]["present"] is True
	assert s["plan"]["task_lines"]["total"] > 0
	json.dumps(s)  # serialisable
	md = snap_mod.render_markdown(s)
	assert "playable: false" in md
	assert str(REPO) not in md and str(REPO) not in json.dumps(s)
