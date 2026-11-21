"""Tests for tools/por_event_var_finder.py.

Synthetic cells are built in memory or in tmp folders with small dumps (the tool takes the dump
size as a parameter). The real-data tests skip when the retail install or the data folders are
absent; they read them and write only under tmp_path.
"""
from __future__ import annotations

import hashlib
import json
import random
import struct
from pathlib import Path

import pytest

import por_event_var_finder as f

REPO = Path(__file__).resolve().parents[1]
REAL_INSTALL = Path("G:/Games/Pool of Radiance")
REAL_RUNS = [REPO / "data" / "work" / "por-text" / name
             for name in ("ev-oos-ceiling", "ev-reload1", "ev-reload2", "ev-geo1-18")]
WALKED = REPO / "data" / "work" / "por-ceiling-walked-oos" / "ceiling-walked.json"
N = 64                       # small synthetic dump
VALUES = [128, 129, 130, 137, 141, 128, 129, 130]


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def make_cells(labels, planted, n=N, before_fill=0xFF, background=0xFF):
	"""planted: list of (address, kind) with kind 'eq' | 'mask7' | 'word' | 'const80'.

	Each cell's after dump holds the planted value for its label; before is before_fill.
	"""
	cells = []
	for v in labels:
		before = bytearray([before_fill]) * n
		after = bytearray([background]) * n
		for addr, kind in planted:
			if kind == "eq":
				after[addr] = v
			elif kind == "mask7":
				after[addr] = v & 0x7F
			elif kind == "word":
				after[addr] = v
				after[addr + 1] = 0
			elif kind == "const80":
				after[addr] = 0x80
		cells.append((bytes(before), bytes(after), v))
	return cells


def planted_cells():
	return make_cells(VALUES, [(10, "eq"), (20, "mask7"), (30, "const80"), (40, "word")])


def combo(rep, rel, width):
	return next(c for c in rep["combos"] if c["relation"] == rel and c["width"] == width)


def addrs(rep, rel, width):
	return {c["address"] for c in combo(rep, rel, width)["candidates"]}


def literal_rle(raw: bytes) -> bytes:
	out = bytearray()
	for i in range(0, len(raw), 128):
		chunk = raw[i:i + 128]
		out.append(len(chunk) - 1)
		out += chunk
	return bytes(out)


def geo_raw(plane2=None):
	raw = bytearray(1026)
	struct.pack_into("<H", raw, 0, 1024)
	for i, v in (plane2 or {}).items():
		raw[2 + 2 * 256 + i] = v
	return bytes(raw)


def dax(blocks):
	toc = bytearray()
	data = bytearray()
	for bid, raw in blocks:
		comp = literal_rle(raw)
		toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
		data += comp
	return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def write_run(root: Path, name: str, cells, n=N, extra_records=()):
	"""Write an event-probe run folder with one ok record per cell (plane2 in the record)."""
	run = root / name
	(run / "ram").mkdir(parents=True)
	records = []
	for i, (before, after, v) in enumerate(cells, start=1):
		bname, aname = "ram/cell%03d-before.bin" % i, "ram/cell%03d-after.bin" % i
		(run / bname).write_bytes(before)
		(run / aname).write_bytes(after)
		records.append({
			"index": i, "status": "ok", "block": "GEO2.DAX/20", "x": 0, "y": 0, "facing": 0,
			"plane2": v,
			"baseline": {"ram": {"file": bname, "bytes": n,
			                     "sha256": hashlib.sha256(before).hexdigest()}},
			"after": {"ram": {"file": aname, "bytes": n,
			                  "sha256": hashlib.sha256(after).hexdigest()}},
		})
	records += list(extra_records)
	doc = {"schema": f.EVENT_SCHEMA, "schema_version": 1, "records": records}
	(run / "events.json").write_text(json.dumps(doc), encoding="utf-8")
	return run


def label_from_record(rec):
	return rec["plane2"]


# --------------------------------------------------------------------------
# Bit-field arithmetic against a naive per-address loop
# --------------------------------------------------------------------------

def naive_hit(r, w, addr, before, after, v):
	t = f.target(r, v)
	if t is None:
		return False
	if w == 1:
		return before[addr] != after[addr] and after[addr] == t
	bw = before[addr] | before[addr + 1] << 8
	aw = after[addr] | after[addr + 1] << 8
	return bw != aw and aw == t


@pytest.mark.parametrize("seed", [5, 6, 7])
def test_bit_fields_match_naive_loop(seed):
	rnd = random.Random(seed)
	cells = []
	for _ in range(9):
		before = bytes(rnd.choice([0, 1, 0x80, 0x81, 0xFF, 5]) for _ in range(N))
		after = bytes(rnd.choice([0, 1, 0x80, 0x81, 0xFF, 5]) for _ in range(N))
		cells.append((before, after, rnd.choice([128, 129, 130, 137, 141])))
	# plant a real pass so the comparison covers passing addresses too
	cells = [(b, bytearray(a), v) for b, a, v in cells]
	for _, a, v in cells:
		a[3] = v
	cells = [(b, bytes(a), v) for b, a, v in cells]
	counts = {}
	for *_, v in cells:
		counts[v] = counts.get(v, 0) + 1
	prep = [(a, f.changed_field(b, a)) for b, a, _ in cells]
	labels = [v for *_, v in cells]
	res = f.run_pass(prep, labels, counts, len(cells), N)
	passes = 0
	for r in f.RELATIONS:
		for w in f.WIDTHS:
			for addr in range(N - (w - 1)):
				hits = [naive_hit(r, w, addr, b, a, v) for b, a, v in cells]
				total = sum(hits)
				per_ok = all(
				    10 * sum(h for h, (_, _, v2) in zip(hits, cells) if v2 == vv) >= 9 * counts[vv]
				    for vv in counts)
				expect = 10 * total >= 9 * len(cells) and per_ok
				passes += expect
				assert res[(r, w)]["total"][addr] == total, (r, w, addr)
				assert (res[(r, w)]["mask"][addr] == 1) == expect, (r, w, addr)
	assert passes > 0, "the planted pass must be exercised"


# --------------------------------------------------------------------------
# The pass rule on planted synthetic runs
# --------------------------------------------------------------------------

def test_planted_eq_mask7_and_word_are_found():
	rep = f.analyse_run("synth", planted_cells(), N, shuffles=0, seed=1)
	assert rep["status"] == "ok" and rep["distinct_v"] == 5
	assert "0x00000A" in addrs(rep, "eq", 1)
	assert "0x000014" in addrs(rep, "mask7", 1)         # v & 0x7F
	assert "0x000028" in addrs(rep, "eq", 2)            # LE word v at 40..41
	cand = next(c for c in combo(rep, "eq", 1)["candidates"] if c["address"] == "0x00000A")
	assert cand["hits"] == len(VALUES)
	assert all(p["hits"] == p["cells"] for p in cand["per_v"].values())


def test_constant_valued_address_is_rejected():
	# 0x80 at address 30 in every cell: it matches only the v = 128 cells, so the per-v rule fails.
	rep = f.analyse_run("synth", planted_cells(), N, shuffles=0, seed=1)
	assert "0x00001E" not in addrs(rep, "eq", 1)
	assert "0x00001E" not in addrs(rep, "mask7", 1)


def test_constant_address_passes_overall_rate_but_fails_per_v():
	# 18 cells with v = 128, one each with v = 129 and 130. A constant 0x80 at 30 hits 18/20 = 90 %
	# overall (the overall rule passes) but 0 of the v = 129 and v = 130 cells, so the per-v rule
	# rejects it.
	labels = [128] * 18 + [129, 130]
	cells = make_cells(labels, [(30, "const80")])
	rep = f.analyse_run("synth", cells, N, shuffles=0, seed=1)
	assert rep["status"] == "ok"
	assert "0x00001E" not in addrs(rep, "eq", 1)
	assert combo(rep, "eq", 1)["passes"] == 0


def test_insufficient_coverage_tests_nothing():
	cells = make_cells([128, 129, 128, 129], [(10, "eq")])
	rep = f.analyse_run("synth", cells, N, shuffles=3, seed=1)
	assert rep["status"] == "insufficient-coverage"
	assert rep["combos"] == []


def test_before_equal_after_is_not_a_hit():
	# before already holds the id in every cell (0x80 at 10 in before and after): unchanged, so no hit.
	cells = []
	for _, a, v in make_cells(VALUES, [(10, "eq")], before_fill=0x80):
		a2 = bytearray(a)
		a2[10] = 0x80
		cells.append((bytes([0x80]) * N, bytes(a2), v))
	rep = f.analyse_run("synth", cells, N, shuffles=0, seed=1)
	assert rep["status"] == "ok"
	assert "0x00000A" not in addrs(rep, "eq", 1)


def test_word_relation_requires_high_byte_zero():
	# word value v at 40, but the high byte at 41 is 1: the 16-bit word is v + 256, not v.
	cells = make_cells(VALUES, [])
	fixed = []
	for b, a, v in cells:
		a2 = bytearray(a)
		a2[40] = v
		a2[41] = 1
		fixed.append((b, bytes(a2), v))
	rep = f.analyse_run("synth", fixed, N, shuffles=0, seed=1)
	assert "0x000028" not in addrs(rep, "eq", 2)


# --------------------------------------------------------------------------
# Chance control and cross-run agreement
# --------------------------------------------------------------------------

def test_shuffle_control_is_deterministic_and_below_real():
	rep_a = f.analyse_run("synth", planted_cells(), N, shuffles=8, seed=3)
	rep_b = f.analyse_run("synth", planted_cells(), N, shuffles=8, seed=3)
	assert rep_a == rep_b
	c = combo(rep_a, "eq", 1)
	assert len(c["shuffle_passes"]) == 8
	assert c["passes"] > c["shuffle_mean"]
	assert c["chance_rate"] == pytest.approx(c["shuffle_mean"] / c["tested_addresses"])


def test_cross_run_agreement_lists_shared_address():
	a = f.analyse_run("run-a", planted_cells(), N, shuffles=0, seed=1)
	b = f.analyse_run("run-b", planted_cells(), N, shuffles=0, seed=1)
	rows = f.cross_run([a, b])
	shared = {(r["address"], r["width"], r["relation"]): r["runs"] for r in rows}
	assert shared[("0x00000A", 1, "eq")] == ["run-a", "run-b"]
	assert shared[("0x000028", 2, "eq")] == ["run-a", "run-b"]


# --------------------------------------------------------------------------
# Run folders, refusals and output
# --------------------------------------------------------------------------

def test_load_run_counts_skips_and_keeps_ok_cells(tmp_path):
	extra = [
	    {"index": 90, "status": "failed", "reason": "x", "block": "GEO2.DAX/20", "plane2": 129},
	    {"index": 91, "status": "ok", "plane2": 129, "baseline": {"ram": {"file": "ram/nope.bin"}},
	     "after": {"ram": {"file": "ram/nope.bin"}}},
	]
	run = write_run(tmp_path, "run-x", planted_cells(), extra_records=extra)
	cells, skips, n_records = f.load_run(run, N, label_from_record)
	assert len(cells) == len(VALUES)
	assert n_records == len(VALUES) + 2
	assert skips == {"status-failed": 1, "dump-file-missing": 1}


def test_load_run_refuses_non_probe_schema(tmp_path):
	run = tmp_path / "bad"
	run.mkdir()
	(run / "events.json").write_text(json.dumps({"schema": "other", "records": []}))
	with pytest.raises(f.Refusal):
		f.load_run(run, N, label_from_record)


def test_run_finder_refuses_output_outside_data(tmp_path):
	install = tmp_path / "install"
	install.mkdir()
	run = write_run(tmp_path, "run-a", planted_cells())
	with pytest.raises(f.Refusal):
		f.run_finder(install, [run], tmp_path / "out", 0, 1, N)


def test_run_finder_refuses_output_inside_install(tmp_path):
	install = tmp_path / "data" / "install"
	install.mkdir(parents=True)
	run = write_run(tmp_path, "run-a", planted_cells())
	with pytest.raises(f.Refusal):
		f.run_finder(install, [run], install / "data" / "out", 0, 1, N)


def test_end_to_end_writes_json_and_md_without_absolute_paths(tmp_path, monkeypatch):
	install = tmp_path / "data" / "install"
	install.mkdir(parents=True)
	# Plane-2 comes from the record here (the install decode is covered by the real-data tests).
	run_a = write_run(tmp_path / "runs", "run-a", planted_cells())
	run_b = write_run(tmp_path / "runs", "run-b", planted_cells())
	out = tmp_path / "data" / "out"
	monkeypatch.setattr(f, "Plane2Source", lambda inst: label_from_record)
	rep = f.run_finder(install, [run_a, run_b], out, 4, 1, N)
	f.write_outputs(rep, out)
	text = (out / f.JSON_NAME).read_text(encoding="utf-8")
	md = (out / f.MD_NAME).read_text(encoding="utf-8")
	assert rep["playable"] is False and rep["totals"]["runs_tested"] == 2
	assert [row["address"] for row in rep["cross_run"]][:1] == ["0x00000A"]
	for blob in (text, md):
		assert str(tmp_path) not in blob
		assert "C:" not in blob and "G:" not in blob
	assert "playable: false" in md
	assert "Shuffle mean" in md


# --------------------------------------------------------------------------
# GEO decode (synthetic) and real-data checks
# --------------------------------------------------------------------------

def test_plane2_source_decodes_the_cell_index(tmp_path):
	raw = geo_raw({5 * 16 + 3: 137})
	pool = tmp_path / "install" / "POOLRAD"
	pool.mkdir(parents=True)
	(pool / "GEO2.DAX").write_bytes(dax([(20, raw)]))
	src = f.Plane2Source(tmp_path / "install")
	assert src({"block": "GEO2.DAX/20", "x": 3, "y": 5}) == 137
	assert src({"block": "GEO2.DAX/20", "x": 0, "y": 0}) == 0
	with pytest.raises(ValueError):
		src({"block": "GEO2.DAX/21", "x": 0, "y": 0})


def test_real_plane2_decode_matches_walked_cells():
	if not REAL_INSTALL.is_dir() or not WALKED.is_file():
		pytest.skip("retail install or walked-cells JSON absent")
	walked = json.loads(WALKED.read_text(encoding="utf-8"))["cells"]
	src = f.Plane2Source(REAL_INSTALL)
	bad = [c["index"] for c in walked
	       if src({"block": c["block"], "x": c["x"], "y": c["y"]}) != c["plane2"]]
	assert len(walked) == 28
	assert bad == []


@pytest.mark.skipif(not (REAL_INSTALL.is_dir() and all(r.is_dir() for r in REAL_RUNS)),
                    reason="retail install or event-probe run folders absent")
def test_real_runs_produce_a_report(tmp_path):
	out = tmp_path / "data" / "out"
	rep = f.run_finder(REAL_INSTALL, REAL_RUNS, out, 2, 1)
	f.write_outputs(rep, out)
	assert rep["totals"]["runs"] == 4
	assert all(r["eligible_cells"] > 0 for r in rep["runs"])
	blob = (out / f.JSON_NAME).read_text(encoding="utf-8")
	assert str(REAL_INSTALL) not in blob and "C:" not in blob and "G:" not in blob
