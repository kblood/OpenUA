"""Tests for tools/por_cell_buffer_check.py (T2.20, experiment E2).

Synthetic cells are built in memory or in tmp folders with small dumps (the tool takes the dump
size as a parameter; the far pointer at linear 0x1B45C needs a dump of at least 0x1B460 bytes, and
the body at 0x3DA10 needs 0x3DE10, so the synthetic dump is 0x40000 bytes). The real-data test
skips when the retail install or the data folders are absent; it writes only under tmp_path.
"""
from __future__ import annotations

import json
import os
import random
from pathlib import Path

import pytest

import por_cell_buffer_check as c
import por_map as pm

REPO = Path(__file__).resolve().parents[1]
N = 0x40000                     # synthetic dump size (256 KiB)
BUF = 0x3DA10                   # far pointer target used by the synthetic cells
RUNS_DIR = REPO / "data" / "work" / "por-text"
REAL_INSTALL = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance")
WALKED = REPO / "data" / "work" / "por-ceiling-walked-oos" / "ceiling-walked.json"


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def make_dump(ptr_off=0, ptr_seg=0x3DA1, body=None, fill=0x00, n=N):
	"""A dump with the far pointer at 0x1B45C and (optionally) a body at BUF."""
	d = bytearray([fill]) * n
	d[c.PTR_LINEAR:c.PTR_LINEAR + 4] = ptr_off.to_bytes(2, "little") + ptr_seg.to_bytes(2, "little")
	if body is not None:
		d[BUF:BUF + len(body)] = body
	return bytes(d)


def make_body(seed=7):
	"""A 1024-byte body whose plane 2 (body[512:768]) is a distinct byte per cell."""
	rng = random.Random(seed)
	return bytes(rng.randrange(256) for _ in range(c.BODY_LEN))


def write_run(root: Path, name: str, cells, geo_poked=False):
	"""Write an event-probe run folder. cells: list of dict(index, x, y, before, after)."""
	run = root / name
	(run / "ram").mkdir(parents=True)
	records = []
	for k, cell in enumerate(cells, start=1):
		bf = "ram/cell%03d-before.bin" % k
		af = "ram/cell%03d-after.bin" % k
		(run / bf).write_bytes(cell["before"])
		(run / af).write_bytes(cell["after"])
		records.append({
			"status": "ok", "index": cell["index"], "x": cell["x"], "y": cell["y"],
			"block": "GEO2.DAX/20", "geo_poked": geo_poked,
			"baseline": {"ram": {"file": bf, "bytes": len(cell["before"])}},
			"after": {"ram": {"file": af, "bytes": len(cell["after"])}},
		})
	doc = {"schema": "openua.por-event-probe", "schema_version": 1, "records": records}
	(run / "events.json").write_text(json.dumps(doc), encoding="utf-8")
	return run


def make_cells(plane2_of, buf_bytes, n=N):
	"""Cells on 12 grid positions. plane2_of(x, y) -> v; the after dump is buf_bytes (a full dump)."""
	out = []
	pos = [(0, 0), (1, 0), (2, 0), (3, 2), (5, 5), (7, 1), (9, 9), (12, 3), (13, 14), (15, 15),
	       (4, 8), (6, 2)]
	for k, (x, y) in enumerate(pos):
		v = plane2_of(x, y)
		before = make_dump(fill=0xEE, n=n)
		out.append({"index": k, "x": x, "y": y, "v": v, "before": before, "after": buf_bytes})
	return out


def walked_file(tmp: Path, run: str, cells) -> Path:
	doc = {"cells": [{"run": run, "index": cc["index"], "x": cc["x"], "y": cc["y"],
	                  "plane2": cc["v"]} for cc in cells]}
	p = tmp / "walked.json"
	p.write_text(json.dumps(doc), encoding="utf-8")
	return p


def body_dump(body, n=N):
	"""A dump whose far pointer names BUF and whose BUF holds body (plane 2 at +0x200)."""
	return make_dump(body=body, n=n)


def plane2_from_body(body):
	return lambda x, y: body[c.BODY_PLANE2 + 16 * y + x]


def out_dir(tmp: Path) -> Path:
	return tmp / "data" / "out"


# --------------------------------------------------------------------------
# Pointer and layouts
# --------------------------------------------------------------------------

def test_far_pointer_is_offset_then_segment_word():
	d = make_dump(ptr_off=0x0000, ptr_seg=0x3DA1)
	p = c.read_pointer(d)
	assert p["off"] == 0 and p["seg"] == 0x3DA1
	assert p["far_linear"] == BUF
	assert p["raw_hex"] == "0000a13d"
	assert p["near_linear"] == (0x14A0 << 4) + 0      # the near control, 0x14A00


def test_far_pointer_with_offset_is_seg_times_16_plus_off():
	d = make_dump(ptr_off=0x0123, ptr_seg=0x1000)
	assert c.read_pointer(d)["far_linear"] == 0x10123


def test_pointer_outside_dump_is_none():
	d = make_dump(ptr_off=0xFFFF, ptr_seg=0xFFFF)       # linear 0x10FFEF, past a 256 KiB dump
	p = c.read_pointer(d)
	assert p["far_linear"] is None


def test_hypothesis_labels_are_24_and_contain_primary():
	labels = c.hypothesis_labels()
	assert len(labels) == 24 == len(set(labels))
	assert c.PRIMARY in labels
	assert "near|+0x200|yx|x+1" in labels


def test_layout_addresses_for_cell_3_2():
	# (x=3, y=2): yx index 35, xy index 50
	assert c.layout_address(BUF, "far|+0x200|yx", 3, 2) == BUF + 0x200 + 35
	assert c.layout_address(BUF, "far|+0x200|xy", 3, 2) == BUF + 0x200 + 50
	assert c.layout_address(BUF, "far|+0x000|yx", 3, 2) == BUF + 35
	assert c.layout_address(BUF, "far|+0x100|yx", 3, 2) == BUF + 0x100 + 35
	assert c.layout_address(BUF, "far|+0x300|xy", 3, 2) == BUF + 0x300 + 50


def test_neighbour_layouts_and_grid_edges():
	assert c.layout_address(BUF, "far|+0x200|yx|y+1", 3, 2) == BUF + 0x200 + 51
	assert c.layout_address(BUF, "far|+0x200|yx|y-1", 3, 2) == BUF + 0x200 + 19
	assert c.layout_address(BUF, "far|+0x200|yx|x-1", 3, 2) == BUF + 0x200 + 34
	assert c.layout_address(BUF, "far|+0x200|yx|x+1", 3, 2) == BUF + 0x200 + 36
	# off the 16 x 16 grid: not eligible (no wrap to the next row)
	assert c.layout_address(BUF, "far|+0x200|yx|x+1", 15, 2) is None
	assert c.layout_address(BUF, "far|+0x200|yx|y-1", 3, 0) is None


def test_cell_addresses_none_when_pointer_outside_dump():
	ptr = c.read_pointer(make_dump(ptr_off=0xFFFF, ptr_seg=0xFFFF))
	addrs = c.cell_addresses(3, 2, ptr)
	assert addrs[c.PRIMARY] is None
	assert addrs["near|+0x200|yx"] is not None       # the near reading is still inside the dump


def test_plane2_definition_matches_decoder_layout():
	# Plane 2 is body[512 + i] (raw[514 + i]); the decoder must agree with that definition.
	raw = bytearray(pm.GEO_BLOCK_RAW)
	raw[0:2] = (1024).to_bytes(2, "little")
	for i in range(256):
		raw[2 + 512 + i] = (i * 7 + 3) & 0xFF
	cells = pm.decode_gen1_geo(bytes(raw))
	for i in range(256):
		assert cells[i]["planes"][2] == raw[2 + 512 + i]
	assert c.BODY_PLANE2 == 512


# --------------------------------------------------------------------------
# Analysis on synthetic runs
# --------------------------------------------------------------------------

def test_primary_layout_hits_every_cell_when_body_is_the_buffer(tmp_path):
	body = make_body(7)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	walked = walked_file(tmp_path, "syn-run", cells)
	rep = c.run_check(None, [run], walked, out_dir(tmp_path), shuffles=20, seed=1, n=N)
	r = rep["runs"][0]
	assert r["status"] == "ok" and r["test_cells"] == len(cells)
	row = next(x for x in r["hypotheses_test_cells"] if x["label"] == c.PRIMARY)
	assert row["hits"] == row["eligible"] == len(cells)
	assert rep["verdict"]["buffer_verdict"] == "buffer confirmed"
	assert rep["verdict"]["route_verdict"] == "inconclusive"
	assert r["pointer_constant"] is True


def test_neighbour_and_transposed_layouts_fail_on_varied_bytes(tmp_path):
	body = make_body(11)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=5, seed=1, n=N)
	rows = {x["label"]: x for x in rep["runs"][0]["hypotheses_test_cells"]}
	assert rows[c.PRIMARY]["rate"] == 1.0
	for lab in ("far|+0x200|xy", "far|+0x200|yx|y-1", "far|+0x200|yx|x+1", "far|+0x100|yx"):
		assert rows[lab]["rate"] is not None and rows[lab]["rate"] < 1.0, lab


def test_poked_cells_give_no_test_cells_and_inconclusive_buffer(tmp_path):
	body = make_body(7)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=True)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=5, seed=1, n=N)
	r = rep["runs"][0]
	assert r["test_cells"] == 0
	assert r["test_status"].startswith("no-test-cells")
	assert rep["verdict"]["buffer_verdict"] == "inconclusive"
	assert "poked" in rep["verdict"]["reason"]
	# the all-cell rate still shows the hit, labelled circular in the Markdown
	allrow = next(x for x in r["hypotheses_all_cells"] if x["label"] == c.PRIMARY)
	assert allrow["rate"] == 1.0


def test_unrelated_buffer_is_not_confirmed(tmp_path):
	body = make_body(7)
	rng = random.Random(99)
	junk = bytes(rng.randrange(256) for _ in range(c.BODY_LEN))
	cells = make_cells(plane2_from_body(body), body_dump(junk))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=5, seed=1, n=N)
	assert rep["verdict"]["buffer_verdict"] == "buffer not confirmed"
	assert rep["verdict"]["route_verdict"] == "inconclusive"


def test_constant_buffer_passes_every_layout_so_inconclusive(tmp_path):
	# Every byte of the buffer region is 0x55 and every cell's plane 2 is 0x55: all layouts hit.
	buf = bytes([0x55]) * c.BODY_LEN
	cells = make_cells(lambda x, y: 0x55, body_dump(buf))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=5, seed=1, n=N)
	assert rep["verdict"]["buffer_verdict"] == "inconclusive"
	assert len(rep["verdict"]["layouts_passing_every_tested_run"]) > 1


def test_shuffle_control_is_seeded_and_deterministic(tmp_path):
	body = make_body(7)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	walked = walked_file(tmp_path, "syn-run", cells)
	a = c.run_check(None, [run], walked, out_dir(tmp_path), shuffles=10, seed=3, n=N)
	b = c.run_check(None, [run], walked, out_dir(tmp_path), shuffles=10, seed=3, n=N)
	assert a["runs"] == b["runs"]
	assert a["runs"][0]["shuffles"] == 10 and a["runs"][0]["seed"] == 3


def test_shuffled_rate_is_below_real_rate_for_varied_labels(tmp_path):
	body = make_body(21)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=20, seed=1, n=N)
	row = next(x for x in rep["runs"][0]["hypotheses_test_cells"] if x["label"] == c.PRIMARY)
	assert row["shuffle_mean_rate"] < 0.5 * row["rate"]
	assert rep["verdict"]["primary_shuffle_below_half_real"] is True


def test_body_search_reports_position_relative_to_pointer():
	body = make_body(5)
	after = bytearray(make_dump(body=body))            # pointer 0x3DA1:0000 and the body at BUF
	after[0x30000:0x30000 + c.BODY_LEN] = body        # a second copy, elsewhere
	assert c.find_all(bytes(after), body) == [0x30000, BUF]     # ascending order
	ptr = c.read_pointer(bytes(after))
	cell = c.Cell("syn", {"index": 0, "x": 0, "y": 0, "block": "GEO2.DAX/20", "geo_poked": False},
	              bytes(after), bytes(after), body[c.BODY_PLANE2], "install-geo", body,
	              c.cell_addresses(0, 0, ptr), ptr, ptr)
	rep = c.analyse_run("syn", [cell], 0, 1, {}, 1)
	assert rep["body"]["found_at_far_pointer"] == 1
	assert rep["body"]["offsets_relative_to_far_pointer"] == {"+0": 1, "-55824": 1}


def test_find_all_limit_and_absence():
	hay = b"ab" * 100
	assert c.find_all(hay, b"zz") == []
	assert len(c.find_all(hay, b"ab")) == c.MAX_BODY_HITS


# --------------------------------------------------------------------------
# Refusals and output
# --------------------------------------------------------------------------

def test_output_outside_a_data_folder_is_refused(tmp_path):
	body = make_body(7)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells)
	with pytest.raises(c.Refusal):
		c.run_check(None, [run], None, tmp_path / "out", shuffles=1, seed=1, n=N)


def test_missing_install_is_refused_by_cli(tmp_path, monkeypatch):
	monkeypatch.delenv("OPENUA_POR_INSTALL", raising=False)
	rc = c.main(["--run", str(tmp_path / "nope"), "--install", ""])
	assert rc == c.EXIT_REFUSED


def test_outputs_are_playable_false_and_free_of_absolute_paths(tmp_path):
	body = make_body(7)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=3, seed=1, n=N)
	out = out_dir(tmp_path)
	c.write_outputs(rep, out)
	js = (out / c.JSON_NAME).read_text(encoding="utf-8")
	md = (out / c.MD_NAME).read_text(encoding="utf-8")
	assert json.loads(js)["playable"] is False
	assert "playable: false" in md
	for text in (js, md):
		assert str(tmp_path) not in text
		assert "C:\\" not in text and "C:/" not in text and "/tmp" not in text
	assert "GEO2.DAX/20" in js              # block names are fine; they are not paths


def test_markdown_states_both_verdicts_and_limits(tmp_path):
	body = make_body(7)
	cells = make_cells(plane2_from_body(body), body_dump(body))
	run = write_run(tmp_path / "runs", "syn-run", cells, geo_poked=False)
	rep = c.run_check(None, [run], walked_file(tmp_path, "syn-run", cells), out_dir(tmp_path),
	                  shuffles=3, seed=1, n=N)
	md = c.render_markdown(rep)
	assert "Buffer verdict:" in md and "Route verdict: **inconclusive**" in md
	assert "## Limits" in md and "0x6AB1" in md


# --------------------------------------------------------------------------
# Real data (skips when the install or the run folders are absent)
# --------------------------------------------------------------------------

def _real_ready():
	runs = [RUNS_DIR / n for n in ("ev-oos-ceiling", "ev-reload1", "ev-reload2")]
	return Path(REAL_INSTALL).is_dir() and all((r / "events.json").is_file() for r in runs)


@pytest.mark.skipif(not _real_ready(), reason="retail install or event-probe runs absent")
def test_real_runs_run_and_keep_route_inconclusive(tmp_path):
	runs = [RUNS_DIR / n for n in ("ev-oos-ceiling", "ev-reload1", "ev-reload2")]
	walked = WALKED if WALKED.is_file() else None
	install = Path(REAL_INSTALL)
	out = tmp_path / "data" / "out"
	rep = c.run_check(install, runs, walked, out, shuffles=20, seed=1)
	assert rep["playable"] is False
	assert rep["verdict"]["route_verdict"] == "inconclusive"
	assert rep["totals"]["runs"] == 3
	by = {r["name"]: r for r in rep["runs"]}
	assert by["ev-oos-ceiling"]["test_cells"] == 0      # every ceiling cell was poked
	if walked is not None:
		# the walked plane 2 agrees with the install decode on every cell checked
		assert rep["plane2_agreement"].get("differ", 0) == 0
		assert rep["plane2_agreement"].get("checked", 0) == rep["plane2_agreement"].get("equal", 0)
