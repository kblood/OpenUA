"""Tests for tools/por_entry_flag_finder.py.

Synthetic run folders are built in tmp_path with small dumps (the analysis takes the dump size as a
parameter), except the exclusion-window test, which needs full 1 MiB dumps. The real-data test skips
when the data folders are absent; it reads them and writes only under tmp_path.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

import por_entry_flag_finder as f

REPO = Path(__file__).resolve().parents[1]
REAL_ROOT = REPO / "data" / "work" / "por-text"
REAL_RUNS = ("ev-geo1-18", "ev-t316", "ev-t318")
N = 64
RELOAD = "rel"
NOREL = ("no-a", "no-b")


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def write_run(root: Path, name: str, cells, n: int = N, schema: str = f.EVENT_SCHEMA) -> Path:
	"""cells: list of (before bytes, after bytes). Writes events.json and the dump files."""
	run = root / name
	(run / "ram").mkdir(parents=True, exist_ok=True)
	records = []
	for i, (b, a) in enumerate(cells, start=1):
		rec = {"index": i, "status": "ok", "baseline": {}, "after": {}}
		for kind, data in (("before", b), ("after", a)):
			rel = "ram/cell%03d-%s.bin" % (i, kind)
			(run / rel).write_bytes(bytes(data))
			ram = {"file": rel, "bytes": len(data),
			       "sha256": hashlib.sha256(bytes(data)).hexdigest()}
			rec["baseline" if kind == "before" else "after"]["ram"] = ram
		records.append(rec)
	(run / "events.json").write_text(json.dumps({"schema": schema, "records": records}),
	                                 encoding="utf-8")
	return run


def blank(n: int = N, fill: int = 0) -> bytearray:
	return bytearray([fill]) * n


def planted_scenario(n: int = N):
	"""A small world with one real flag (10), and decoys that each fail one condition.

	address 10: 0x00 -> 0x01 at the entry step, stays 0x01, reload: old before, new after  -> PASS
	address 20: changes at the entry step, reverts to 0x00 in later cells               -> fails S
	address 30: stays 0x02 from entry on, but the reload run starts with 0x02 (not old)  -> fails R
	address 40: entry 0x00 -> 0x01 in run no-a, but no-b enters 0x00 -> 0x03             -> fails A
	address 50: entry 0x00 -> 0x01 in no-b, later cell in no-b shows 0x00 before          -> fails S
	address 60: entry 0x00 -> 0x01 only in no-a, not in no-b (no change there)            -> fails E
	"""
	# no-a: entry step then two later cells
	a_cells = []
	first_b, first_a = blank(n), blank(n)
	first_a[10] = 1; first_a[20] = 1; first_a[30] = 2; first_a[40] = 1; first_a[50] = 1
	first_a[60] = 1
	first_b[30] = 0  # old for 30 is 0 in this run; reload run starts at 2 (fails R)
	a_cells.append((first_b, first_a))
	for _ in range(2):
		b2 = bytearray(first_a); b2[20] = 0  # 20 reverts: fails S
		a2 = bytearray(b2)
		a_cells.append((b2, a2))
	# no-b: entry step then one later cell
	b_first_b, b_first_a = blank(n), blank(n)
	b_first_a[10] = 1; b_first_a[20] = 1; b_first_a[30] = 2; b_first_a[40] = 3; b_first_a[50] = 1
	b_first_b[30] = 0
	b_later_b = bytearray(b_first_a); b_later_b[50] = 0  # 50: later before is 0, fails S
	b_later_a = bytearray(b_later_b)
	b_cells = [(b_first_b, b_first_a), (b_later_b, b_later_a)]
	# reload run: every cell before old (0 except 30 which starts at 2), after new
	r_cells = []
	for _ in range(3):
		rb = blank(n); rb[30] = 2
		ra = blank(n); ra[10] = 1; ra[20] = 1; ra[30] = 2; ra[40] = 1; ra[50] = 1
		r_cells.append((rb, ra))
	return r_cells, {NOREL[0]: a_cells, NOREL[1]: b_cells}


def make_planted(tmp_path: Path, n: int = N):
	root = tmp_path / "data" / "runs"
	reload_cells, noreload = planted_scenario(n)
	write_run(root, RELOAD, reload_cells, n)
	for nm in NOREL:
		write_run(root, nm, noreload[nm], n)
	return root


def run_small(root: Path, shuffles: int = 0, n: int = N, out: Path | None = None):
	out = out or (root.parent / "out")
	return f.run_finder(root, RELOAD, list(NOREL), out, shuffles, 1, n=n)


def cand_addrs(rep):
	return {int(c["address"], 16) for c in rep["candidates"]}


# --------------------------------------------------------------------------
# Byte-field arithmetic
# --------------------------------------------------------------------------

def test_changed_and_same_are_per_byte():
	x = int.from_bytes(bytes([0, 1, 2, 3]), "big")
	y = int.from_bytes(bytes([0, 9, 2, 0]), "big")
	assert f.addresses(f.changed(x, y, 4), 4) == [1, 3]
	assert f.addresses(f.same(x, y, 4), 4) == [0, 2]


def test_bit_at_reads_the_field():
	m = f.changed(int.from_bytes(bytes([0, 5]), "big"), int.from_bytes(bytes([1, 5]), "big"), 2)
	assert f.bit_at(m, 0, 2) == 1 and f.bit_at(m, 1, 2) == 0


def test_exclusion_keep_removes_windows_and_event_byte():
	n = f.DUMP_SIZE
	keep = f.exclusion_keep(n)
	excluded = n - keep.bit_count()
	expected = 3 + 1024 + 1  # position bytes, GEO buffer, event byte
	assert excluded == expected
	for a in (0x1B4AD, 0x1B4AF, 0x1B4B1, 0x3DA10, 0x3DE0F):
		assert f.bit_at(keep, a, n) == 0
	for a in (0x1B4AC, 0x1B4B0, 0x1B4B2, 0x3DA0F, 0x3DE10):
		assert f.bit_at(keep, a, n) == 1


# --------------------------------------------------------------------------
# Conditions on synthetic runs
# --------------------------------------------------------------------------

def test_planted_flag_passes_and_each_decoy_fails_its_condition(tmp_path):
	rep = run_small(make_planted(tmp_path))
	assert cand_addrs(rep) == {10}
	c = rep["candidates"][0]
	assert c["old_value"] == "0x00" and c["new_value"] == "0x01"
	assert all(c["conditions"]["entry_changed"].values())
	assert all(c["conditions"]["stays_set"].values())
	assert c["conditions"]["runs_agree"] and c["conditions"]["reload_pattern"]


def test_each_decoy_is_excluded_by_the_right_condition(tmp_path):
	rep = run_small(make_planted(tmp_path))
	counts = rep["counts"]
	# Address-level checks via the masks: rebuild the masks through run_masks for exact addresses.
	root = tmp_path / "data" / "runs"
	reload_cells = f.prepare(f.load_run(root / RELOAD, N)["cells"])
	noreload = {nm: f.prepare(f.load_run(root / nm, N)["cells"]) for nm in NOREL}
	res = f.run_masks(reload_cells, noreload, N, f.exclusion_keep(N))
	def bit(mask, a):
		return f.bit_at(mask, a, N)
	assert bit(res["entry_all"], 20) == 1 and bit(res["stay_all"], 20) == 0      # S fails
	assert bit(res["reload"], 30) == 0                                          # R fails
	assert bit(res["agree"], 40) == 0                                           # A fails
	assert bit(res["trans"]["no-b"]["stay"], 50) == 0 and bit(res["stay_all"], 50) == 0  # S fails
	assert bit(res["trans"]["no-a"]["entry"], 60) == 1 and bit(res["trans"]["no-b"]["entry"], 60) == 0
	assert bit(res["entry_all"], 60) == 0                                       # E fails
	assert counts["all_three_and_agree"] == 1
	assert counts["noreload_all"] >= 1


def test_shuffle_control_never_reproduces_the_true_entry_cell(tmp_path):
	# With the planted fixture, the true entry cell is cell 1 of each no-reload run. The control must
	# pick a different entry cell; with this fixture none of the alternatives flags address 10.
	rep = run_small(make_planted(tmp_path), shuffles=30)
	ch = rep["chance_control"]
	assert ch["shuffles"] == 30
	assert len(ch["passes_per_shuffle"]) == 30
	assert max(ch["passes_per_shuffle"]) == 0
	assert ch["chance_rate"] == 0.0
	assert ch["chance_upper95"] is not None and ch["chance_upper95"] > 0


def test_entry_only_flag_fails_the_reload_pattern(tmp_path):
	# Address 5 changes 0 -> 7 at the entry step in both no-reload runs and stays 7, but the reload
	# run never shows 7 (its after dumps stay 0), so condition R fails and it is not a candidate.
	n = N
	root = tmp_path / "data" / "runs"
	rb = blank(n); ra = blank(n)
	write_run(root, RELOAD, [(rb, ra), (rb, ra)], n)
	b1 = blank(n); a1 = blank(n); a1[5] = 7
	write_run(root, NOREL[0], [(b1, a1), (a1, a1)], n)
	write_run(root, NOREL[1], [(b1, a1), (a1, a1)], n)
	rep = run_small(root)
	assert 5 not in cand_addrs(rep)
	assert rep["counts"]["noreload_all"] >= 1 and rep["counts"]["reload_pattern"] >= 1


# --------------------------------------------------------------------------
# Full-size fixture: exclusion windows and the event byte
# --------------------------------------------------------------------------

def test_exclusion_windows_and_event_byte_full_size(tmp_path):
	n = f.DUMP_SIZE
	root = tmp_path / "data" / "runs"
	base = blank(n)
	# entry step in both no-reload runs: 0x00 -> 0x01 at 0x20000 (control), and at the excluded
	# addresses 0x1B4AE (position window), 0x3DA20 (GEO buffer), and the event byte 0x1B4B1 (0x00->0x80)
	def entry_after(extra):
		a = bytearray(base)
		for addr, v in extra.items():
			a[addr] = v
		return a
	plant = {0x20000: 1, 0x1B4AE: 1, 0x3DA20: 1, f.EVENT_BYTE: 0x80}
	first_b = bytes(base)
	first_a = bytes(entry_after(plant))
	later_b = first_a
	later_a = first_a
	write_run(root, NOREL[0], [(first_b, first_a), (later_b, later_a)], n)
	write_run(root, NOREL[1], [(first_b, first_a), (later_b, later_a)], n)
	write_run(root, RELOAD, [(first_b, first_a), (first_b, first_a)], n)
	rep = f.run_finder(root, RELOAD, list(NOREL), tmp_path / "data" / "out", 0, 1, n=n)
	addrs = cand_addrs(rep)
	assert addrs == {0x20000}
	assert 0x1B4AE not in addrs and 0x3DA20 not in addrs and f.EVENT_BYTE not in addrs
	eb = rep["event_byte"]
	assert eb["address"] == "0x01B4B1"
	assert eb["cell1_before_value"] == {NOREL[0]: "0x00", NOREL[1]: "0x00"}
	assert eb["cell1_after_value"] == {NOREL[0]: "0x80", NOREL[1]: "0x80"}
	assert all(eb["entry_changed"].values()) and all(eb["stays_set"].values())
	assert eb["reload_pattern"] is True
	assert eb["passes_all_conditions_ignoring_exclusion"] is True
	assert rep["parameters"]["tested_addresses"] == n - (3 + 1024 + 1)


# --------------------------------------------------------------------------
# Labels, output shape, refusals
# --------------------------------------------------------------------------

def test_label_rules():
	assert f.label_candidate(0x14A00 + 0x6AB1, 1, 0x01) == "flag-like"
	assert f.label_candidate(0x14A00 + 0x6AB1, 4, 0x01) == "buffer-like"
	assert f.label_candidate(0x100, 1, 0x01) == "buffer-like"          # below DGROUP
	assert f.label_candidate(0x14A00 + 0x10, 2, 0x41) == "mixed"


def test_run_lengths_groups_contiguous_addresses():
	assert f.run_lengths([5, 6, 7, 9]) == {5: 3, 6: 3, 7: 3, 9: 1}
	assert f.run_lengths([]) == {}


def test_output_is_deterministic_and_has_no_absolute_paths(tmp_path):
	root = make_planted(tmp_path)
	out = tmp_path / "data" / "out"
	rep = f.run_finder(root, RELOAD, list(NOREL), out, 3, 1, n=N)
	jp, mp = f.write_outputs(rep, out)
	text = jp.read_text(encoding="utf-8") + mp.read_text(encoding="utf-8")
	assert str(tmp_path) not in text
	assert str(REPO) not in text
	assert "C:" not in text and "/c/Modding" not in text
	assert rep["playable"] is False and rep["hypothesis"] is True
	assert "playable: false" in mp.read_text(encoding="utf-8")
	rep2 = f.run_finder(root, RELOAD, list(NOREL), out, 3, 1, n=N)
	assert json.dumps(rep, sort_keys=True) == json.dumps(rep2, sort_keys=True)


def test_refuses_output_outside_data(tmp_path):
	root = make_planted(tmp_path)
	with pytest.raises(f.Refusal):
		f.run_finder(root, RELOAD, list(NOREL), tmp_path / "out", 0, 1, n=N)


def test_refuses_missing_run_and_wrong_schema(tmp_path):
	root = make_planted(tmp_path)
	with pytest.raises(f.Refusal):
		f.run_finder(root, RELOAD, ["nope"], tmp_path / "data" / "out", 0, 1, n=N)
	bad = write_run(root, "bad", [(blank(N), blank(N))] * 2, N, schema="something-else")
	with pytest.raises(f.Refusal):
		f.run_finder(root, RELOAD, ["bad"], tmp_path / "data" / "out", 0, 1, n=N)
	assert bad.is_dir()


def test_refuses_no_reload_run_with_one_cell(tmp_path):
	root = tmp_path / "data" / "runs"
	write_run(root, RELOAD, [(blank(N), blank(N))], N)
	write_run(root, NOREL[0], [(blank(N), blank(N))], N)
	write_run(root, NOREL[1], [(blank(N), blank(N)), (blank(N), blank(N))], N)
	with pytest.raises(f.Refusal):
		f.run_finder(root, RELOAD, list(NOREL), tmp_path / "data" / "out", 0, 1, n=N)


def test_cli_refusal_exit_code_two(tmp_path, capsys):
	code = f.main(["--root", str(tmp_path), "--reload-run", "nope", "--out",
	               str(tmp_path / "out")])
	assert code == 2
	assert "refused" in capsys.readouterr().err


def test_bad_dump_is_skipped_and_counted(tmp_path):
	root = make_planted(tmp_path)
	# The reload run has 3 cells. A wrong-size dump drops that cell (counted as dump-size) ...
	(root / RELOAD / "ram" / "cell001-after.bin").write_bytes(b"short")
	loaded = f.load_run(root / RELOAD, N)
	assert loaded["skipped"] == {"dump-size": 1}
	assert len(loaded["cells"]) == 2
	# ... and a same-size but altered dump is caught by the recorded sha256.
	(root / RELOAD / "ram" / "cell002-after.bin").write_bytes(bytes([9]) * N)
	loaded = f.load_run(root / RELOAD, N)
	assert loaded["skipped"] == {"dump-size": 1, "dump-sha-mismatch": 1}
	assert len(loaded["cells"]) == 1


# --------------------------------------------------------------------------
# Real data (skipped when the data folders are absent)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not all((REAL_ROOT / r).is_dir() for r in REAL_RUNS),
                    reason="data/work/por-text run folders are absent")
def test_real_data_candidates_exclude_event_byte_and_windows(tmp_path):
	out = tmp_path / "data" / "out"
	rep = f.run_finder(REAL_ROOT, "ev-geo1-18", ["ev-t316", "ev-t318"], out, 20, 1)
	addrs = cand_addrs(rep)
	assert f.EVENT_BYTE not in addrs
	for a in (0x1B4AD, 0x1B4AE, 0x1B4AF):
		assert a not in addrs
	assert all(not (0x3DA10 <= a <= 0x3DE0F) for a in addrs)
	assert rep["passes"] == len(rep["candidates"]) == len(addrs)
	assert rep["event_byte"]["cell1_before_value"] == {"ev-t316": "0x80", "ev-t318": "0x80"}
	assert rep["event_byte"]["entry_changed"] == {"ev-t316": False, "ev-t318": False}
	assert max(rep["chance_control"]["passes_per_shuffle"]) < rep["passes"]
	# Recorded when this tool was written; a change here means the dumps or the rule changed.
	assert rep["passes"] == 279
	for c in rep["candidates"]:
		assert c["conditions"]["reload_pattern"] and c["conditions"]["runs_agree"]
		assert all(c["conditions"]["entry_changed"].values())
		assert all(c["conditions"]["stays_set"].values())


def test_ok_only_drops_failed_no_reload_cells(tmp_path):
	root = make_planted(tmp_path)
	# Mark the last no-a cell (of 3) as failed: the ok-only run keeps 2 of its cells.
	ev = root / NOREL[0] / "events.json"
	doc = json.loads(ev.read_text(encoding="utf-8"))
	doc["records"][-1]["status"] = "failed"
	ev.write_text(json.dumps(doc), encoding="utf-8")
	rep_all = run_small(root)
	rep_ok = f.run_finder(root, RELOAD, list(NOREL), tmp_path / "data" / "out", 0, 1,
	                      n=N, ok_only=True)
	assert rep_ok["parameters"]["status_filter"].startswith("ok-only")
	assert rep_all["parameters"]["status_filter"].startswith("any record")
	assert rep_all["runs"][NOREL[0]]["cells_with_dumps"] == 3
	assert rep_ok["runs"][NOREL[0]]["cells_with_dumps"] == 2
	assert rep_ok["runs"][RELOAD]["cells_with_dumps"] == 3
