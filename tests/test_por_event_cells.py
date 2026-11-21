"""Tests for tools/por_event_cells.py (selects the next batch of event cells for por_event_probe).

Everything is synthetic: GEO blocks are built in tmp_path with the same RLE envelope and plane layout as
tests/test_por_map.py. The one real-install test skips when the retail install or the cells-ev1 file is
absent. Nothing here starts an emulator, and the install is checked to be unchanged after each run.
"""
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_event_cells as pc  # noqa: E402
import por_event_probe as pe  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
REAL_EXCLUDE = REPO_ROOT / "data" / "work" / "por-survey" / "cells-ev1.json"
BLOCK = "GEO2.DAX/20"
OTHER = "GEO2.DAX/21"
KNOWN = {BLOCK, OTHER}

OPEN = (0, 0)
SOLID = (3, 0)
LOCKED = (3, 2)
AUTO = (4, 1)


# ---------------------------------------------------------------------------
# Builders
# ---------------------------------------------------------------------------

def rle_encode(data: bytes) -> bytes:
	"""Signed-byte RLE, the writer envelope from docs/dax-format.md section 2a."""
	out = bytearray()
	i, n = 0, len(data)
	while i < n:
		run = 1
		while i + run < n and data[i + run] == data[i] and run < 127:
			run += 1
		if run >= 3:
			out += bytes((256 - run, data[i]))
			i += run
			continue
		j = i
		while j < n and (j - i) < 126:
			if j + 2 < n and data[j] == data[j + 1] == data[j + 2]:
				break
			j += 1
		out += bytes((j - i - 1,)) + data[i:j]
		i = j
	return bytes(out)


def make_dax(blocks) -> bytes:
	toc = bytearray()
	body = bytearray()
	off = 0
	for bid, raw in blocks:
		comp = rle_encode(raw)
		toc += struct.pack("<BIHH", bid, off, len(raw), len(comp))
		body += comp
		off += len(comp)
	return struct.pack("<H", len(toc)) + bytes(toc) + bytes(body)


def world(desc=None, walls=None) -> bytes:
	"""A 1026-byte GEO block (size field + four planes). Every edge is open unless `walls` overrides it:
	walls[(x, y)] = {"N": (slot, door), ...}. desc[(x, y)] is the plane-2 byte (0 by default)."""
	desc = desc or {}
	walls = walls or {}
	planes = [bytearray(256) for _ in range(4)]
	for y in range(16):
		for x in range(16):
			edges = {"N": OPEN, "E": OPEN, "S": OPEN, "W": OPEN}
			edges.update(walls.get((x, y), {}))
			i = y * 16 + x
			planes[0][i] = (edges["N"][0] << 4) | edges["E"][0]
			planes[1][i] = (edges["S"][0] << 4) | edges["W"][0]
			planes[2][i] = desc.get((x, y), 0)
			planes[3][i] = (edges["N"][1] | (edges["E"][1] << 2)
							| (edges["S"][1] << 4) | (edges["W"][1] << 6))
	return struct.pack("<H", 1024) + b"".join(bytes(p) for p in planes)


def make_install(root: Path, blocks=None) -> Path:
	"""A GOG-shaped install: POOLRAD/GEO2.DAX holding blocks 20 and 21."""
	install = root / "install"
	folder = install / "POOLRAD"
	folder.mkdir(parents=True)
	if blocks is None:
		blocks = [(20, world()), (21, world())]
	(folder / "GEO2.DAX").write_bytes(make_dax(blocks))
	return install


def set_approach(walls: dict, x: int, y: int, facing: int, edge) -> None:
	"""Set the approach cell's edge for target (x, y) and facing (the edge `up` crosses)."""
	dx, dy = pc.FACING_VECTOR[facing]
	walls.setdefault((x - dx, y - dy), {})[pc.FACING_EDGE[facing]] = edge


def seal(walls: dict, x: int, y: int, edge=SOLID) -> None:
	for facing in pc.FACING_ORDER:
		set_approach(walls, x, y, facing, edge)


def write_cells(path: Path, cells) -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(json.dumps({"cells": cells}), encoding="utf-8")
	return path


def cell_entries(xy, block=BLOCK):
	return [{"block": block, "x": x, "y": y, "facing": 0, "note": "old"} for x, y in xy]


def tree_hashes(root: Path) -> dict:
	out = {}
	for dirpath, _dirs, files in os.walk(root):
		for name in files:
			p = Path(dirpath) / name
			out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
	return out


def out_path(tmp_path: Path, name="cells.json") -> Path:
	"""An output under a folder named data (the rule the tool enforces)."""
	return tmp_path / "data" / "out" / name


def run(argv) -> int:
	return pc.main([str(a) for a in argv])


def base_args(install, out, *extra):
	return ["--install", install, "--block", BLOCK, "--out", out, *extra]


def build_for(install, exclude=(), max_cells=60):
	"""The selection without writing anything: (picked, counts)."""
	_block, picked, counts, _n = pc.build(install, BLOCK, list(exclude), max_cells)
	return picked, counts


def make_case(tmp_path, desc=None, walls=None):
	"""An install whose block 20 carries `desc`/`walls`; block 21 is a plain open block."""
	return make_install(tmp_path, [(20, world(desc, walls)), (21, world())])


# ---------------------------------------------------------------------------
# Candidates, exclusion and ordering
# ---------------------------------------------------------------------------

def test_only_nonzero_plane2_cells_are_candidates(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5, (4, 4): 0})
	picked, counts = build_for(install)
	assert [(c.x, c.y) for c, _k in picked] == [(3, 3)]
	assert counts["candidates"] == 1


def test_excluded_cells_are_left_out(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5, (4, 4): 6, (5, 5): 7})
	exclude = write_cells(tmp_path / "ex.json", cell_entries([(4, 4)]))
	picked, counts = build_for(install, exclude=[exclude])
	assert {(c.x, c.y) for c, _k in picked} == {(3, 3), (5, 5)}
	assert counts["excluded"] == 1


def test_exclusion_ignores_facing_and_note(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5, (4, 4): 6})
	exclude = write_cells(tmp_path / "ex.json", [
		{"block": BLOCK, "x": 4, "y": 4, "facing": 6, "note": "anything at all"}])
	picked, _counts = build_for(install, exclude=[exclude])
	assert {(c.x, c.y) for c, _k in picked} == {(3, 3)}


def test_exclusion_is_by_block(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	exclude = write_cells(tmp_path / "ex.json", cell_entries([(3, 3)], block=OTHER))
	picked, _counts = build_for(install, exclude=[exclude])
	assert [(c.x, c.y) for c, _k in picked] == [(3, 3)]


def test_new_values_come_before_repeats(tmp_path):
	# (9, 9) is excluded and carries value 7, so 7 is a seen value and 8 and 9 are new.
	install = make_case(tmp_path, desc={(9, 9): 7, (2, 2): 7, (3, 3): 8, (4, 4): 9})
	exclude = write_cells(tmp_path / "ex.json", cell_entries([(9, 9)]))
	picked, counts = build_for(install, exclude=[exclude])
	assert [c.plane2 for c, _k in picked] == [8, 9, 7]
	assert [k for _c, k in picked] == ["new-value", "new-value", "repeat"]
	assert counts["selected_new_value"] == 2 and counts["selected_repeat"] == 1


def test_seen_value_is_read_from_the_block_not_the_note(tmp_path):
	# The note claims plane2=99, the block says 7: the block wins, so 7 is the seen value.
	install = make_case(tmp_path, desc={(9, 9): 7, (2, 2): 7, (3, 3): 99})
	exclude = write_cells(tmp_path / "ex.json", [
		{"block": BLOCK, "x": 9, "y": 9, "facing": 0, "note": "plane2=99"}])
	picked, _counts = build_for(install, exclude=[exclude])
	kinds = {c.plane2: k for c, k in picked}
	assert kinds == {7: "repeat", 99: "new-value"}


def test_round_robin_spreads_over_distinct_values(tmp_path):
	desc = {(2, 2): 8, (3, 3): 8, (4, 4): 8, (5, 5): 9, (6, 6): 9, (7, 7): 10}
	install = make_case(tmp_path, desc=desc)
	picked, _counts = build_for(install)
	assert [c.plane2 for c, _k in picked] == [8, 9, 10, 8, 9, 8]
	first3 = {c.plane2 for c, _k in picked[:3]}
	assert first3 == {8, 9, 10}


def test_selection_is_row_major_within_a_value(tmp_path):
	install = make_case(tmp_path, desc={(6, 6): 8, (2, 2): 8, (9, 1): 8})
	picked, _counts = build_for(install)
	assert [(c.x, c.y) for c, _k in picked] == [(9, 1), (2, 2), (6, 6)]


# ---------------------------------------------------------------------------
# The approach rule
# ---------------------------------------------------------------------------

def test_enclosed_cell_is_dropped_as_no_passable_approach(tmp_path):
	walls = {}
	seal(walls, 5, 5)
	install = make_case(tmp_path, desc={(5, 5): 4, (2, 2): 6}, walls=walls)
	picked, counts = build_for(install)
	assert [(c.x, c.y) for c, _k in picked] == [(2, 2)]
	assert counts["no_passable_approach"] == 1
	assert counts["candidates"] == 2 and counts["eligible"] == 1


def test_locked_approach_edge_is_not_passable(tmp_path):
	walls = {}
	seal(walls, 5, 5, edge=LOCKED)
	install = make_case(tmp_path, desc={(5, 5): 4}, walls=walls)
	picked, counts = build_for(install)
	assert picked == []
	assert counts["no_passable_approach"] == 1


def test_auto_door_approach_edge_is_passable(tmp_path):
	walls = {}
	seal(walls, 5, 5, edge=SOLID)
	set_approach(walls, 5, 5, 0, AUTO)   # N facing: the approach cell's N edge is an auto-door
	install = make_case(tmp_path, desc={(5, 5): 4}, walls=walls)
	picked, _counts = build_for(install)
	assert [c.facing for c, _k in picked] == [0]


def test_open_edge_beats_auto_door_facing(tmp_path):
	walls = {}
	seal(walls, 5, 5, edge=SOLID)
	set_approach(walls, 5, 5, 0, AUTO)   # N: auto-door (passable, not open)
	set_approach(walls, 5, 5, 2, OPEN)   # E: open
	install = make_case(tmp_path, desc={(5, 5): 4}, walls=walls)
	picked, _counts = build_for(install)
	assert [c.facing for c, _k in picked] == [2]


def test_only_auto_door_gives_that_facing(tmp_path):
	walls = {}
	seal(walls, 5, 5, edge=SOLID)
	set_approach(walls, 5, 5, 4, AUTO)   # S only
	install = make_case(tmp_path, desc={(5, 5): 4}, walls=walls)
	picked, _counts = build_for(install)
	assert [c.facing for c, _k in picked] == [4]


def test_facing_ties_break_in_north_east_south_west_order(tmp_path):
	install = make_case(tmp_path, desc={(5, 5): 4})          # all four approaches open
	picked, _counts = build_for(install)
	assert [c.facing for c, _k in picked] == [0]
	walls = {}
	set_approach(walls, 5, 5, 0, SOLID)                       # N closed: E, S, W open
	install2 = make_case(tmp_path / "two", desc={(5, 5): 4}, walls=walls)
	picked2, _counts = build_for(install2)
	assert [c.facing for c, _k in picked2] == [2]


def test_off_map_approach_is_not_an_approach(tmp_path):
	# Cell (0, 0): the E, S and W facings need approach cells off the map or (for W) on it. With the
	# N approach closed, only W (approach (1, 0)) is enterable, so the chosen facing is W (6).
	walls = {}
	set_approach(walls, 0, 0, 0, SOLID)
	install = make_case(tmp_path, desc={(0, 0): 4}, walls=walls)
	picked, _counts = build_for(install)
	assert [c.facing for c, _k in picked] == [6]


def test_cell_with_only_off_map_approaches_is_dropped(tmp_path):
	walls = {}
	set_approach(walls, 0, 0, 0, SOLID)       # N approach (0, 1) closed
	set_approach(walls, 0, 0, 6, SOLID)       # W approach (1, 0) closed
	install = make_case(tmp_path, desc={(0, 0): 4}, walls=walls)
	picked, counts = build_for(install)
	assert picked == []
	assert counts["no_passable_approach"] == 1


# ---------------------------------------------------------------------------
# Caps and determinism
# ---------------------------------------------------------------------------

def test_max_cells_caps_the_selection(tmp_path):
	desc = {(x, 2): 5 + x for x in range(10)}
	install = make_case(tmp_path, desc=desc)
	picked, counts = build_for(install, max_cells=4)
	assert len(picked) == 4
	assert counts["selected"] == 4 and counts["eligible"] == 10


def test_default_max_cells_is_sixty(tmp_path):
	desc = {(x, y): 3 for y in range(16) for x in range(16) if (x, y) != (0, 0)}
	desc[(0, 0)] = 0
	install = make_case(tmp_path, desc=desc)
	out = out_path(tmp_path)
	assert run(base_args(install, out)) == 0
	assert len(json.loads(out.read_text(encoding="utf-8"))["cells"]) == pc.DEFAULT_MAX_CELLS == 60


def test_hard_cap_is_120(tmp_path):
	desc = {(x, y): 3 for y in range(16) for x in range(16)}
	install = make_case(tmp_path, desc=desc)
	out = out_path(tmp_path)
	assert run(base_args(install, out, "--max-cells", 120)) == 0
	assert len(json.loads(out.read_text(encoding="utf-8"))["cells"]) == 120


@pytest.mark.parametrize("bad", [0, 121, -1])
def test_max_cells_outside_one_to_120_is_refused(tmp_path, bad):
	install = make_case(tmp_path, desc={(3, 3): 5})
	out = out_path(tmp_path)
	assert run(base_args(install, out, "--max-cells", bad)) == 2
	assert not out.exists()


def test_selection_is_deterministic(tmp_path):
	desc = {(x, y): (x * y) % 5 + 1 for y in range(16) for x in range(16) if (x + y) % 3}
	install = make_case(tmp_path, desc=desc)
	a = out_path(tmp_path / "a", "cells.json")
	b = out_path(tmp_path / "b", "cells.json")
	assert run(base_args(install, a, "--max-cells", 30)) == 0
	assert run(base_args(install, b, "--max-cells", 30)) == 0
	assert a.read_bytes() == b.read_bytes()
	assert a.with_name("cells.report.md").read_bytes() == b.with_name("cells.report.md").read_bytes()


# ---------------------------------------------------------------------------
# Output format and the probe's own validator
# ---------------------------------------------------------------------------

def test_output_parses_with_the_probe_validator(tmp_path):
	desc = {(3, 3): 5, (4, 4): 6, (9, 9): 7, (2, 2): 7}
	install = make_case(tmp_path, desc=desc)
	out = out_path(tmp_path)
	assert run(base_args(install, out)) == 0
	cells = pe.parse_cells(out.read_bytes(), KNOWN)
	assert len(cells) == 4
	assert {(c.block, c.x, c.y) for c in cells} == {(BLOCK, 3, 3), (BLOCK, 4, 4), (BLOCK, 9, 9), (BLOCK, 2, 2)}


def test_output_has_exactly_the_probe_keys_and_note_form(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 134, (4, 4): 130})
	out = out_path(tmp_path)
	assert run(base_args(install, out)) == 0
	doc = json.loads(out.read_text(encoding="utf-8"))
	assert set(doc) == {"cells"}
	for item in doc["cells"]:
		assert set(item) == {"block", "x", "y", "facing", "note"}
		assert re.fullmatch(r"plane2=\d+ (new-value|repeat)", item["note"])
		assert item["facing"] in (0, 2, 4, 6)


def test_report_counts_are_written_next_to_the_cells_file(tmp_path):
	walls = {}
	seal(walls, 5, 5)
	desc = {(9, 9): 7, (2, 2): 7, (3, 3): 8, (5, 5): 4}
	install = make_case(tmp_path, desc=desc, walls=walls)
	exclude = write_cells(tmp_path / "ex.json", cell_entries([(9, 9)]))
	out = out_path(tmp_path)
	assert run(base_args(install, out, "--exclude", exclude)) == 0
	report = out.with_name("cells.report.md").read_text(encoding="utf-8")
	assert "| candidates (non-zero plane-2 cells in the block) | 4 |" in report
	assert "| excluded (listed in an --exclude file) | 1 |" in report
	assert "| no-passable-approach (no facing with an enterable approach edge) | 1 |" in report
	assert "| eligible | 2 |" in report
	assert "| selected | 2 |" in report
	assert "| selected, new-value | 1 |" in report
	assert "| selected, repeat | 1 |" in report
	assert "| distinct plane-2 values among selected | 2 |" in report


# ---------------------------------------------------------------------------
# Refusals and the write rules
# ---------------------------------------------------------------------------

def test_refuses_an_existing_out_file(tmp_path, capsys):
	install = make_case(tmp_path, desc={(3, 3): 5})
	out = out_path(tmp_path)
	out.parent.mkdir(parents=True)
	out.write_text("keep me", encoding="utf-8")
	assert run(base_args(install, out)) == 2
	assert out.read_text(encoding="utf-8") == "keep me"


def test_refuses_an_existing_report_file(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	out = out_path(tmp_path)
	out.parent.mkdir(parents=True)
	out.with_name("cells.report.md").write_text("old", encoding="utf-8")
	assert run(base_args(install, out)) == 2
	assert not out.exists()


def test_refuses_an_out_path_without_a_data_ancestor(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	out = tmp_path / "plain" / "cells.json"
	assert run(base_args(install, out)) == 2
	assert not out.exists()


def test_refuses_an_out_path_inside_the_install(tmp_path, capsys):
	install = make_case(tmp_path, desc={(3, 3): 5})
	out = install / "data" / "cells.json"
	assert run(base_args(install, out)) == 2
	assert "inside the install" in capsys.readouterr().err
	assert not out.exists()


def test_refuses_an_unknown_block(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	args = ["--install", install, "--block", "GEO2.DAX/99", "--out", out_path(tmp_path)]
	assert run(args) == 2


def test_refuses_a_malformed_block_name(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	args = ["--install", install, "--block", "GEO2/20", "--out", out_path(tmp_path)]
	assert run(args) == 2


def test_refuses_a_missing_install(tmp_path):
	args = ["--install", tmp_path / "nowhere", "--block", BLOCK, "--out", out_path(tmp_path)]
	assert run(args) == 2


def test_refuses_a_missing_exclude_file(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	assert run(base_args(install, out_path(tmp_path), "--exclude", tmp_path / "gone.json")) == 2


@pytest.mark.parametrize("bad_cell", [
	{"block": BLOCK, "x": 16, "y": 0},
	{"block": BLOCK, "x": 0, "y": "3"},
	{"block": "GEO9.DAX/1", "x": 0, "y": 0},
	{"block": "nonsense", "x": 0, "y": 0},
])
def test_refuses_a_bad_exclude_cell(tmp_path, bad_cell):
	install = make_case(tmp_path, desc={(3, 3): 5})
	exclude = write_cells(tmp_path / "ex.json", [bad_cell])
	assert run(base_args(install, out_path(tmp_path), "--exclude", exclude)) == 2


def test_refuses_an_exclude_file_that_is_not_json(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5})
	bad = tmp_path / "ex.json"
	bad.write_text("{not json", encoding="utf-8")
	assert run(base_args(install, out_path(tmp_path), "--exclude", bad)) == 2


def test_install_is_never_written(tmp_path):
	install = make_case(tmp_path, desc={(3, 3): 5, (4, 4): 6})
	exclude = write_cells(tmp_path / "ex.json", cell_entries([(4, 4)]))
	before = tree_hashes(install)
	assert run(base_args(install, out_path(tmp_path), "--exclude", exclude)) == 0
	assert tree_hashes(install) == before


def test_module_docstring_states_the_planning_status():
	assert "playable: false" in pc.__doc__
	assert "PLANNING TOOL, observation only" in pc.__doc__


# ---------------------------------------------------------------------------
# The real install (skips when the retail files or cells-ev1 are absent)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not REAL_INSTALL.is_dir() or not REAL_EXCLUDE.is_file(),
					reason="retail install or data/work/por-survey/cells-ev1.json not present")
def test_real_install_output_passes_the_probe_and_skips_excluded(tmp_path):
	out = out_path(tmp_path, "cells-real.json")
	args = ["--install", REAL_INSTALL, "--block", BLOCK, "--exclude", REAL_EXCLUDE, "--out", out,
			"--max-cells", 60]
	assert run(args) == 0
	known = set(pc.ss.geo_bodies(REAL_INSTALL))
	cells = pe.parse_cells(out.read_bytes(), known)
	assert 1 <= len(cells) <= 60
	excluded = {(pc.normalise_block(e["block"]), e["x"], e["y"])
				for e in json.loads(REAL_EXCLUDE.read_text(encoding="utf-8"))["cells"]}
	assert not excluded & {(c.block, c.x, c.y) for c in cells}
