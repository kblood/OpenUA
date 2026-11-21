"""Tests for tools/por_extra_poke_check.py (T2.23, extra-poke check).

Synthetic run folders are built in tmp_path with 1 MiB dumps (the tool's fixed dump size), and the
plane-2 value is injected as a callable, so no retail install is needed. The real-data test skips
when the live run folders or the retail install are absent; it writes only under tmp_path.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

import por_extra_poke_check as t
import por_event_var_finder as pev

REPO = Path(__file__).resolve().parents[1]
WATCH = 0x1B4B1
BUF_A = 0x3DC35
BUF_B = 0x3DD0F
RUNS_DIR = REPO / "data" / "work" / "por-text"
REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _dump(values: dict) -> bytes:
	buf = bytearray(t.DUMP_SIZE)
	for addr, v in values.items():
		buf[addr] = v
	return bytes(buf)


def _make_run(root: Path, name: str, cells: list, status: str = "complete") -> Path:
	"""cells: list of dicts with keys index, block, x, y, before{addr:val}, after{addr:val},
	pokes [(addr, value)], and optional 'sha_wrong' to corrupt the recorded after sha."""
	run = root / name
	(run / "ram").mkdir(parents=True)
	records = []
	for c in cells:
		idx = c["index"]
		bfile, afile = "ram/cell%03d-before.bin" % idx, "ram/cell%03d-after.bin" % idx
		bdata = _dump(c.get("before", {}))
		adata = _dump(c.get("after", {}))
		(run / bfile).write_bytes(bdata)
		(run / afile).write_bytes(adata)
		asha = hashlib.sha256(adata).hexdigest()
		if c.get("sha_wrong"):
			asha = "0" * 64
		pokes = []
		for addr, value in c.get("pokes", []):
			pokes.append({"addr": addr, "value": value, "observed": value})
		rec = {
			"index": idx, "block": c.get("block", "GEO1.DAX/1"), "x": c["x"], "y": c["y"],
			"status": c.get("status", "ok"),
			"baseline": {"pos": {"x": c["x"], "y": c["y"] - 1},
			             "ram": {"file": bfile, "bytes": t.DUMP_SIZE,
			                     "sha256": hashlib.sha256(bdata).hexdigest()}},
			"after": {"pos": {"x": c["x"], "y": c["y"]},
			          "ram": {"file": afile, "bytes": t.DUMP_SIZE, "sha256": asha}},
			"extra_pokes": pokes,
		}
		records.append(rec)
	doc = {"schema": pev.EVENT_SCHEMA, "schema_version": 1, "status": status, "records": records}
	(run / "events.json").write_text(json.dumps(doc), encoding="utf-8")
	return run


def _plane2_map(values: dict):
	"""Plane-2 callable keyed by (x, y)."""
	def p2(rec):
		return values[(rec["x"], rec["y"])]
	return p2


# --------------------------------------------------------------------------
# Pure rules
# --------------------------------------------------------------------------

@pytest.mark.parametrize("baseline,value,after,expected", [
	(0, 129, 129, "unchanged"),
	(130, 129, 130, "restored"),
	(0, 129, 130, "other"),
	(129, 129, 129, "unchanged"),      # poke equal to baseline: unchanged wins
])
def test_classify_poke(baseline, value, after, expected):
	assert t.classify_poke(baseline, value, after) == expected


def test_watch_verdict_watch_poked():
	# poke at 0x1B4B1: after == plane-2 means the poke was overwritten (rewrite)
	assert t.watch_verdict(t.KIND_WATCH, 130, 130, 129)[0] == t.REWRITE
	assert t.watch_verdict(t.KIND_WATCH, 129, 130, 129)[0] == t.UNUSED
	assert t.watch_verdict(t.KIND_WATCH, 7, 130, 129)[0] == t.INCONCLUSIVE


def test_watch_verdict_buffer_poked():
	# buffer poke: after == poked value means the buffer was copied into 0x1B4B1
	assert t.watch_verdict(t.KIND_BUFFER, 129, 130, 129)[0] == t.REWRITE
	assert t.watch_verdict(t.KIND_BUFFER, 130, 130, 129)[0] == t.UNUSED
	assert t.watch_verdict(t.KIND_BUFFER, 5, 130, 129)[0] == t.INCONCLUSIVE


def test_watch_verdict_guards():
	assert t.watch_verdict(t.KIND_WATCH, 130, None, 129)[0] == t.INCONCLUSIVE
	assert t.watch_verdict(t.KIND_WATCH, 130, 130, None)[0] == t.INCONCLUSIVE
	assert t.watch_verdict(None, 130, 130, None)[0] == t.INCONCLUSIVE
	assert t.watch_verdict(t.KIND_BUFFER, 129, 129, 129)[0] == t.INCONCLUSIVE  # poke == plane-2


def test_watch_kind_prefers_watch_poke_and_needs_one_value():
	pokes = [{"addr": BUF_A, "value": 129, "classification": "unchanged"},
	         {"addr": WATCH, "value": 129, "classification": "other"}]
	assert t.watch_kind(pokes) == (t.KIND_WATCH, 129)
	assert t.watch_kind([{"addr": BUF_A, "value": 129}, {"addr": BUF_B, "value": 128}]) == (None, None)
	assert t.watch_kind([{"addr": BUF_A, "value": 129}, {"addr": BUF_B, "value": 129}]) == (t.KIND_BUFFER, 129)
	assert t.watch_kind([]) == (None, None)


# --------------------------------------------------------------------------
# Synthetic runs
# --------------------------------------------------------------------------

def test_watch_poked_run_rewrite_with_two_distinct_plane2(tmp_path):
	# two cells, poke at 0x1B4B1 = 129; after = plane-2 (100 / 200): engine rewrote the byte
	run = _make_run(tmp_path, "runA", [
		{"index": 1, "x": 1, "y": 1, "before": {WATCH: 0}, "after": {WATCH: 100},
		 "pokes": [(WATCH, 129)]},
		{"index": 2, "x": 2, "y": 2, "before": {WATCH: 0}, "after": {WATCH: 200},
		 "pokes": [(WATCH, 129)]},
	])
	rep = t.analyse_run(run, _plane2_map({(1, 1): 100, (2, 2): 200}))
	assert rep["eligible"] == 2
	assert rep["watch_rule_verdict"] == t.REWRITE
	assert rep["watch_verdict"] == t.REWRITE
	assert [c["extra_pokes"][0]["classification"] for c in rep["cells"]] == ["other", "other"]


def test_shared_plane2_is_inconclusive_by_guard(tmp_path):
	# both cells plane-2 130, poke 129, after 130: a constant write would look the same
	run = _make_run(tmp_path, "runA", [
		{"index": 1, "x": 1, "y": 1, "before": {WATCH: 0}, "after": {WATCH: 130},
		 "pokes": [(WATCH, 129)]},
		{"index": 2, "x": 2, "y": 2, "before": {WATCH: 0}, "after": {WATCH: 130},
		 "pokes": [(WATCH, 129)]},
	])
	rep = t.analyse_run(run, _plane2_map({(1, 1): 130, (2, 2): 130}))
	assert rep["watch_rule_verdict"] == t.REWRITE
	assert rep["watch_verdict"] == t.INCONCLUSIVE
	assert "constant write" in rep["watch_reason"]


def test_buffer_poked_run_unused_and_restored(tmp_path):
	# buffer poked to 129, watch byte left at plane-2 (unused); the first poke is restored
	run = _make_run(tmp_path, "runB", [
		{"index": 1, "x": 1, "y": 1, "before": {BUF_A: 130, WATCH: 130},
		 "after": {BUF_A: 129, WATCH: 130}, "pokes": [(BUF_A, 129)]},
		{"index": 2, "x": 2, "y": 2, "before": {BUF_A: 130, WATCH: 100},
		 "after": {BUF_A: 130, WATCH: 100}, "pokes": [(BUF_A, 129)]},
	])
	rep = t.analyse_run(run, _plane2_map({(1, 1): 130, (2, 2): 100}))
	c1, c2 = rep["cells"]
	assert c1["extra_pokes"][0]["classification"] == "unchanged"
	assert c2["extra_pokes"][0]["classification"] == "restored"
	assert c1["watch"]["verdict"] == t.UNUSED
	assert c2["watch"]["verdict"] == t.UNUSED
	# every cell expects the same poked value (129): the distinct-value guard makes the run inconclusive
	assert rep["watch_rule_verdict"] == t.UNUSED
	assert rep["watch_verdict"] == t.INCONCLUSIVE


def test_sha_mismatch_and_status_skips(tmp_path):
	run = _make_run(tmp_path, "runS", [
		{"index": 1, "x": 1, "y": 1, "before": {}, "after": {}, "pokes": [(BUF_A, 129)],
		 "sha_wrong": True},
		{"index": 2, "x": 2, "y": 2, "status": "failed", "before": {}, "after": {}},
		{"index": 3, "x": 3, "y": 3, "before": {WATCH: 0}, "after": {WATCH: 1}, "pokes": []},
	])
	rep = t.analyse_run(run, _plane2_map({(1, 1): 1, (2, 2): 1, (3, 3): 1}))
	assert rep["skips"] == {"dump-sha-mismatch": 1, "status-failed": 1}
	assert rep["eligible"] == 1
	assert rep["cells"][0]["watch"]["verdict"] == t.INCONCLUSIVE


def test_plane2_unavailable_is_recorded_not_fatal(tmp_path):
	run = _make_run(tmp_path, "runP", [
		{"index": 1, "x": 1, "y": 1, "before": {WATCH: 0}, "after": {WATCH: 130},
		 "pokes": [(WATCH, 129)]},
	])

	def broken(rec):
		raise ValueError("GEO file not found")

	rep = t.analyse_run(run, broken)
	assert rep["cells"][0]["watch"]["plane2"] is None
	assert rep["watch_verdict"] == t.INCONCLUSIVE


def test_not_an_event_run_is_refused(tmp_path):
	run = tmp_path / "bad"
	run.mkdir()
	(run / "events.json").write_text(json.dumps({"schema": "other", "records": []}), encoding="utf-8")
	with pytest.raises(pev.Refusal):
		t.analyse_run(run, _plane2_map({}))


def test_main_writes_outputs_without_absolute_paths(tmp_path):
	data = tmp_path / "data"
	run = _make_run(tmp_path / "data", "runA", [
		{"index": 1, "x": 1, "y": 1, "before": {WATCH: 0}, "after": {WATCH: 130},
		 "pokes": [(WATCH, 129)]},
	])
	install = tmp_path / "install"
	(install / "POOLRAD").mkdir(parents=True)
	out = data / "out"
	# the real plane-2 decoder is not needed for the path check: it fails on the empty install, so
	# every cell is plane2-unavailable; the outputs must still be written and contain no paths
	rc = t.main(["--run", str(run), "--install", str(install), "--out", str(out)])
	assert rc == t.EXIT_OK
	text = (out / t.JSON_NAME).read_text(encoding="utf-8") + (out / t.MD_NAME).read_text(encoding="utf-8")
	assert str(tmp_path) not in text
	assert str(REPO) not in text
	assert "C:\\" not in text and "G:/" not in text and "G:\\" not in text
	doc = json.loads((out / t.JSON_NAME).read_text(encoding="utf-8"))
	assert doc["playable"] is False
	assert doc["status"].startswith("HYPOTHESIS")
	assert doc["overall"]["verdict"] in {t.REWRITE, t.UNUSED, t.INCONCLUSIVE}


def test_main_refuses_output_outside_data(tmp_path):
	install = tmp_path / "install"
	(install / "POOLRAD").mkdir(parents=True)
	run = _make_run(tmp_path, "runA", [
		{"index": 1, "x": 1, "y": 1, "before": {WATCH: 0}, "after": {WATCH: 130},
		 "pokes": [(WATCH, 129)]},
	])
	rc = t.main(["--run", str(run), "--install", str(install), "--out", str(tmp_path / "out")])
	assert rc == t.EXIT_REFUSED


def test_rendered_markdown_has_hypothesis_label_and_no_paths(tmp_path):
	run = _make_run(tmp_path, "runA", [
		{"index": 1, "x": 1, "y": 1, "before": {WATCH: 0}, "after": {WATCH: 130},
		 "pokes": [(WATCH, 129)]},
	])
	rep = t.build_report([t.analyse_run(run, _plane2_map({(1, 1): 130}))])
	md = t.render_markdown(rep)
	assert "HYPOTHESIS" in md and "playable: false" in md
	assert str(tmp_path) not in md


# --------------------------------------------------------------------------
# Real data (skipped when the run folders or the retail install are absent)
# --------------------------------------------------------------------------

def _real_runs():
	a, b = RUNS_DIR / "ev-e3-a", RUNS_DIR / "ev-e3-b"
	return (a, b) if (a / "events.json").is_file() and (b / "events.json").is_file() else None


@pytest.mark.skipif(_real_runs() is None, reason="live event-probe runs ev-e3-a/ev-e3-b not present")
@pytest.mark.skipif(not (REAL_INSTALL / "POOLRAD").is_dir(), reason="retail install not present")
def test_real_runs_numbers(tmp_path):
	a, b = _real_runs()
	src = pev.Plane2Source(REAL_INSTALL)
	reps = [t.analyse_run(a, src), t.analyse_run(b, src)]
	rep = t.build_report(reps)
	ra, rb = reps
	# run A: 129 poked at 0x1B4B1 in both cells; after 130 in both
	assert ra["eligible"] == 2 and rb["eligible"] == 2
	for c in ra["cells"]:
		assert c["extra_pokes"][0]["addr"] == WATCH and c["extra_pokes"][0]["value"] == 129
		assert c["watch"]["after"] == 130
	# run B: buffer poked to 129 at two addresses; 0x1B4B1 after 129 in both cells
	for c in rb["cells"]:
		assert [p["addr"] for p in c["extra_pokes"]] == [BUF_A, BUF_B]
		assert all(p["classification"] == "unchanged" for p in c["extra_pokes"])
		assert c["watch"]["after"] == 129
	assert rep["overall"]["verdict"] in {t.REWRITE, t.UNUSED, t.INCONCLUSIVE}
	out = tmp_path / "data" / "out"
	t.write_outputs(rep, out)
	assert (out / t.JSON_NAME).is_file() and (out / t.MD_NAME).is_file()
	assert str(REPO) not in (out / t.MD_NAME).read_text(encoding="utf-8")
