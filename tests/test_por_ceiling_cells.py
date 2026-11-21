"""Tests for tools/por_ceiling_cells.py (out-of-sample cells for the plane-2 dark-top-row lead).

Synthetic by default: GEO blocks are built in memory as DAX containers (the same literal-RLE layout as
tests/test_por_plane2_census.py), and the census is produced by tools/por_plane2_census.py itself. The
real-data tests skip when the retail install or the work files are absent; they only read them. Output
is validated with tools/por_event_probe.parse_cells, which is imported, never run against DOSBox-X.
"""
from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import por_ceiling_cells as pc  # noqa: E402
import por_event_cells as pec  # noqa: E402
import por_event_probe as pe  # noqa: E402
import por_plane2_census as ppc  # noqa: E402
import por_synth_survey as ss  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
REAL_INSTALL = Path("G:/Games/Pool of Radiance")
REAL_CENSUS = REPO / "data" / "work" / "por-plane2-census" / "plane2-census.json"
REAL_CELLS = REPO / "data" / "work" / "por-ceiling-cells" / "cells-oos.json"
REAL_REPORT = REPO / "data" / "work" / "por-ceiling-cells" / "cells-oos-report.json"


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def open_grid(value_at=None, walls=None):
	"""A 256-cell decoded block (as por_event_cells.decode_block returns it): every edge open unless
	`walls` maps (x, y) -> {"N": (slot, door), ...} overrides; plane 2 from `value_at` (default 0)."""
	cells = []
	for i in range(256):
		x, y = i % 16, i // 16
		edges = {"N": (0, 0), "E": (0, 0), "S": (0, 0), "W": (0, 0)}
		edges.update((walls or {}).get((x, y), {}))
		cells.append({"x": x, "y": y, "index": i, "planes": [0, 0, (value_at or {}).get((x, y), 0), 0],
		              "edges": edges})
	return cells


def walled_grid(value_at=None):
	"""Every edge walled (slot 1, solid): no cell has an open approach in this grid."""
	cells = open_grid(value_at)
	for c in cells:
		c["edges"] = {k: (1, 0) for k in "NESW"}
	return cells


def literal_rle(raw):
	out = bytearray()
	for i in range(0, len(raw), 128):
		chunk = raw[i:i + 128]
		out.append(len(chunk) - 1)
		out += chunk
	return bytes(out)


def geo_raw(plane2=None):
	raw = bytearray(1026)
	struct.pack_into("<H", raw, 0, 1024)
	for (x, y), v in (plane2 or {}).items():
		raw[2 + 2 * 256 + y * 16 + x] = v
	return bytes(raw)


def dax(blocks):
	toc, data = bytearray(), bytearray()
	for bid, raw in blocks:
		comp = literal_rle(raw)
		toc += struct.pack("<BIHH", bid, len(data), len(raw), len(comp))
		data += comp
	return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def fake_install(tmp_path, files):
	install = tmp_path / "install"
	pool = install / "POOLRAD"
	pool.mkdir(parents=True)
	for name, blob in files.items():
		(pool / name).write_bytes(blob)
	return install


# Each synthetic block: test values 129/137/141 and control values 128/130 at fixed open cells.
SYN_VALUES = {(3, 3): 129, (7, 7): 137, (1, 1): 128, (9, 9): 130, (12, 4): 141}


def synthetic_install(tmp_path, blocks_per_file=None, with_geo2_20=True):
	"""Install with GEO1 blocks 1,2,3; GEO2 blocks 9 and (optionally) 20; GEO3 blocks 4..7. Every block
	carries SYN_VALUES, so all of them are eligible. GEO2.DAX/20 must be left out of the cells."""
	raw = geo_raw(SYN_VALUES)
	plan = blocks_per_file or {"GEO1.DAX": [1, 2, 3], "GEO2.DAX": [9] + ([20] if with_geo2_20 else []),
	                           "GEO3.DAX": [4, 5, 6, 7]}
	files = {name: dax([(bid, raw) for bid in ids]) for name, ids in plan.items()}
	return fake_install(tmp_path, files)


def census_json(tmp_path, install):
	rep = ppc.build_report([ppc.census_file(p) for p in ppc.find_geo_files(install)])
	path = tmp_path / "census.json"
	path.write_text(json.dumps(rep, sort_keys=True), encoding="utf-8")
	return path


def run_main(tmp_path, install, census, out):
	return pc.main(["--census", str(census), "--install", str(install), "--out", str(out)])


# ---------------------------------------------------------------------------
# open approach (the probe's approach cell, and an open edge)
# ---------------------------------------------------------------------------

def test_open_approach_uses_probe_cell_and_open_edge():
	# Target (5,5). Facing N approaches from (5,6), crossing (5,6)'s N edge. Make only that edge open.
	cells = walled_grid()
	cells[6 * 16 + 5]["edges"]["N"] = (0, 0)
	assert pc.open_approach(cells, 5, 5) == (0, (5, 6))


def test_auto_door_edge_is_not_open():
	cells = walled_grid()
	cells[6 * 16 + 5]["edges"]["N"] = (1, 1)           # slot 1, auto-door: passable, but not OPEN
	assert pc.open_approach(cells, 5, 5) is None


def test_gated_or_solid_edge_is_not_open():
	cells = walled_grid()
	cells[6 * 16 + 5]["edges"]["N"] = (0, 2)           # slot 0 but door 2: interaction-gated, not open
	assert pc.open_approach(cells, 5, 5) is None
	cells[6 * 16 + 5]["edges"]["N"] = (0, 3)           # slot 0, door 3: not open
	assert pc.open_approach(cells, 5, 5) is None
	cells[6 * 16 + 5]["edges"]["N"] = (1, 0)           # solid
	assert pc.open_approach(cells, 5, 5) is None


def test_off_map_approach_is_not_used():
	# Target (0,0): the N and W approaches are off the map, and the E and S approaches are walled.
	cells = walled_grid()
	assert pc.open_approach(cells, 0, 0) is None


def test_first_open_facing_in_n_e_s_w_order():
	cells = walled_grid()
	cells[6 * 16 + 5]["edges"]["N"] = (0, 0)           # approach N open
	cells[5 * 16 + 4]["edges"]["E"] = (0, 0)           # approach W-side E open too
	facing, approach = pc.open_approach(cells, 5, 5)
	assert (facing, approach) == (0, (5, 6))           # N comes before E


def test_open_approach_agrees_with_probe_for_every_open_cell():
	cells = open_grid()
	for i in range(256):
		x, y = i % 16, i // 16
		choice = pc.open_approach(cells, x, y)
		assert choice is not None                       # all edges open: every cell qualifies
		facing, approach = choice
		assert pe.Cell(index=1, block="GEO1.DAX/1", x=x, y=y, facing=facing, note=None).approach() == approach


# ---------------------------------------------------------------------------
# block pools and selection (pure)
# ---------------------------------------------------------------------------

def test_block_pool_splits_test_and_control_and_skips_zero():
	cells = open_grid({(3, 3): 129, (4, 4): 137, (5, 5): 128, (6, 6): 0})
	pool = pc.block_pool("GEO1.DAX/1", cells)
	assert set(pool["tests"]) == {129, 137}
	assert set(pool["controls"]) == {128}
	assert pool["census"] == {"test": 2, "control": 1}
	assert pool["eligible"] is True


def test_block_without_controls_is_not_eligible():
	cells = open_grid({(3, 3): 129})
	assert pc.block_pool("GEO1.DAX/1", cells)["eligible"] is False


def test_select_refuses_fewer_than_six_blocks():
	pools = {f"GEO1.DAX/{i}": pc.block_pool(f"GEO1.DAX/{i}", open_grid(SYN_VALUES)) for i in range(5)}
	with pytest.raises(pc.Refusal, match="eligible"):
		pc.select(pools)


def test_select_caps_blocks_and_cells():
	pools = {f"GEO1.DAX/{i}": pc.block_pool(f"GEO1.DAX/{i}", open_grid(SYN_VALUES)) for i in range(1, 10)}
	picks, chosen = pc.select(pools)
	assert len(chosen) == pc.MAX_BLOCKS == 7
	assert len(picks) <= pc.MAX_CELLS
	for name in chosen:
		roles = {r for c, r in picks if c.block == name}
		assert roles == {"test", "control"}, name


def test_select_prefers_blocks_with_more_distinct_test_values():
	rich = open_grid({(3, 3): 129, (4, 4): 137, (5, 5): 141, (1, 1): 128})
	poor = open_grid({(3, 3): 137, (1, 1): 128})
	pools = {f"GEO1.DAX/{i}": pc.block_pool(f"GEO1.DAX/{i}", poor) for i in range(1, 7)}
	pools["GEO9.DAX/99"] = pc.block_pool("GEO9.DAX/99", rich)
	_picks, chosen = pc.select(pools)
	assert chosen[0] == "GEO9.DAX/99"


def test_cell_note_says_test_or_control_and_the_value():
	cand = pc.block_pool("GEO1.DAX/1", open_grid({(3, 3): 129, (1, 1): 128}))["tests"][129][0]
	rec = pc.cell_record(cand, "test")
	assert "test" in rec["note"] and "plane2=129" in rec["note"] and "playable:false" in rec["note"]
	ctl = pc.block_pool("GEO1.DAX/1", open_grid({(3, 3): 129, (1, 1): 128}))["controls"][128][0]
	rec2 = pc.cell_record(ctl, "control")
	assert rec2["note"].startswith("control plane2=128")
	assert set(rec2) == {"block", "x", "y", "facing", "note"}


# ---------------------------------------------------------------------------
# end to end on a synthetic install (census from tools/por_plane2_census)
# ---------------------------------------------------------------------------

def test_end_to_end_writes_probe_valid_cells(tmp_path):
	install = synthetic_install(tmp_path)
	census = census_json(tmp_path, install)
	out = tmp_path / "data" / "cells-oos.json"
	assert run_main(tmp_path, install, census, out) == pc.EXIT_OK
	raw = out.read_bytes()
	known = set(ss.geo_bodies(install))
	cells = pe.parse_cells(raw, known)                 # the probe's own validator
	assert 0 < len(cells) <= pc.MAX_CELLS
	blocks = {c.block for c in cells}
	assert "GEO2.DAX/20" not in blocks
	assert len(blocks - {"GEO2.DAX/20"}) >= pc.MIN_BLOCKS
	for block in blocks:
		mine = [c for c in cells if c.block == block]
		roles = {"test" if "test plane2=" in c.note else "control" for c in mine}
		assert roles == {"test", "control"}, block


def test_end_to_end_cells_are_test_or_control_with_correct_values(tmp_path):
	install = synthetic_install(tmp_path)
	census = census_json(tmp_path, install)
	out = tmp_path / "data" / "cells-oos.json"
	run_main(tmp_path, install, census, out)
	doc = json.loads(out.read_text(encoding="utf-8"))
	assert set(doc) == {"cells"}
	for item in doc["cells"]:
		note = item["note"]
		if note.startswith("test "):
			value = int(note.split("plane2=")[1].split(" ")[0])
			assert value in (129, 137, 141)
		else:
			assert note.startswith("control ")
			value = int(note.split("plane2=")[1].split(" ")[0])
			assert value not in (0, 129, 137, 141)
		assert "hypothesis" in note and "playable:false" in note


def test_end_to_end_is_deterministic(tmp_path):
	install = synthetic_install(tmp_path)
	census = census_json(tmp_path, install)
	a = tmp_path / "data" / "a" / "cells-oos.json"
	b = tmp_path / "data" / "b" / "cells-oos.json"
	run_main(tmp_path, install, census, a)
	run_main(tmp_path, install, census, b)
	assert a.read_bytes() == b.read_bytes()
	assert (a.parent / pc.REPORT_NAME).read_bytes() == (b.parent / pc.REPORT_NAME).read_bytes()


def test_report_counts_and_no_absolute_paths(tmp_path):
	install = synthetic_install(tmp_path)
	census = census_json(tmp_path, install)
	out = tmp_path / "data" / "cells-oos.json"
	run_main(tmp_path, install, census, out)
	text = (out.parent / pc.REPORT_NAME).read_text(encoding="utf-8")
	rep = json.loads(text)
	assert rep["schema"] == pc.SCHEMA and rep["playable"] is False and rep["hypothesis"] is True
	assert rep["totals"]["cells"] == len(json.loads(out.read_text(encoding="utf-8"))["cells"])
	assert rep["totals"]["test_cells"] + rep["totals"]["control_cells"] == rep["totals"]["cells"]
	assert str(tmp_path) not in text and str(REPO) not in text
	assert ":\\" not in text and ":/" not in text
	for b in rep["blocks"]:
		if b["selected"]:
			assert b["selected_cells"]["test"] >= 1 and b["selected_cells"]["control"] >= 1


def test_refuses_census_that_disagrees_with_install(tmp_path):
	install = synthetic_install(tmp_path)
	census = census_json(tmp_path, install)
	doc = json.loads(census.read_text(encoding="utf-8"))
	for b in doc["blocks"]:
		if b["file"] == "GEO3.DAX" and b["block_id"] == 4:
			for v in b["values"]:
				if v["value"] == 129:
					v["value"] = 999
	census.write_text(json.dumps(doc), encoding="utf-8")
	out = tmp_path / "data" / "cells-oos.json"
	assert run_main(tmp_path, install, census, out) == pc.EXIT_REFUSED
	assert not out.exists()


def test_refuses_output_outside_data_or_inside_install(tmp_path):
	install = synthetic_install(tmp_path)
	census = census_json(tmp_path, install)
	assert run_main(tmp_path, install, census, tmp_path / "cells.json") == pc.EXIT_REFUSED
	assert run_main(tmp_path, install, census, install / "data" / "cells.json") == pc.EXIT_REFUSED


def test_refuses_census_of_another_schema(tmp_path):
	install = synthetic_install(tmp_path)
	bad = tmp_path / "bad.json"
	bad.write_text(json.dumps({"schema": "openua.other", "schema_version": 1, "blocks": []}), encoding="utf-8")
	assert run_main(tmp_path, install, bad, tmp_path / "data" / "x.json") == pc.EXIT_REFUSED


def test_refuses_install_with_too_few_blocks(tmp_path):
	install = synthetic_install(tmp_path, blocks_per_file={"GEO1.DAX": [1, 2], "GEO3.DAX": [4]},
	                            with_geo2_20=False)
	census = census_json(tmp_path, install)
	assert run_main(tmp_path, install, census, tmp_path / "data" / "x.json") == pc.EXIT_REFUSED


# ---------------------------------------------------------------------------
# the real install and the work files (skipped when absent; read only)
# ---------------------------------------------------------------------------

needs_real = pytest.mark.skipif(not (REAL_INSTALL.is_dir() and REAL_CENSUS.is_file()),
                                reason="retail install or census work file absent")


@needs_real
def test_real_run_is_deterministic_and_matches_committed_output(tmp_path):
	out = tmp_path / "data" / "cells-oos.json"
	assert run_main(tmp_path, REAL_INSTALL, REAL_CENSUS, out) == pc.EXIT_OK
	if REAL_CELLS.is_file():
		assert out.read_bytes() == REAL_CELLS.read_bytes()
	again = tmp_path / "data" / "again" / "cells-oos.json"
	run_main(tmp_path, REAL_INSTALL, REAL_CENSUS, again)
	assert again.read_bytes() == out.read_bytes()


@needs_real
def test_real_cells_file_passes_probe_parse_cells():
	if not REAL_CELLS.is_file():
		pytest.skip("data/work/por-ceiling-cells/cells-oos.json not written yet")
	raw = REAL_CELLS.read_bytes()
	cells = pe.parse_cells(raw, set(ss.geo_bodies(REAL_INSTALL)))
	assert 0 < len(cells) <= pc.MAX_CELLS
	blocks = {c.block for c in cells}
	assert "GEO2.DAX/20" not in blocks
	assert len(blocks) >= pc.MIN_BLOCKS
	for block in blocks:
		roles = {"test" if "test plane2=" in c.note else "control" for c in cells if c.block == block}
		assert roles == {"test", "control"}, block
	for c in cells:
		assert c.approach() is not None, "every cell needs an approach cell on the map"


@needs_real
def test_real_report_counts_match_cells():
	if not REAL_REPORT.is_file():
		pytest.skip("report not written yet")
	rep = json.loads(REAL_REPORT.read_text(encoding="utf-8"))
	cells = json.loads(REAL_CELLS.read_text(encoding="utf-8"))["cells"]
	assert rep["totals"]["cells"] == len(cells)
	assert rep["playable"] is False
	assert str(REPO) not in REAL_REPORT.read_text(encoding="utf-8")
