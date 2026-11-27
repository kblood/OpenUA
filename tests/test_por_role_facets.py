"""Tests for the role-based wall binding (docs/por-role-facets.md).

Synthetic only: score tables, manifests and cells are built here. No game bytes are read.
Covered: solid edges (door flag 0) take facet 0 of the best group; door edges (flag >= 1) take
facet 4 of the best group for facet 4, with facets 3 then 1 only when no facet 4 is usable;
manifests with door_bindings; the old behaviour when door_bindings is absent; and the
--door1-passability option (default 1, explicit 0 gives 0x00 | nibble, flags 2 and 3 and solid
walls unchanged).
"""
import json
import os
import sys

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_map as pm  # noqa: E402
import por_to_frua as pf  # noqa: E402
import por_wallset_match as m  # noqa: E402
from geo import Geo  # noqa: E402

TRIPLE = (5, 10, 13)          # groups 0, 1, 2


def _nib(group, facet):
	return 5 * group + facet + 1


# ---- role choice (chooser) -------------------------------------------------

def test_solid_takes_facet0_of_the_best_group_and_door_takes_facet4_of_its_own_best_group():
	table = {(5, 0): 600, (10, 0): 900, (13, 0): 700,        # solid: set 10 (group 1)
			 (5, 4): 700, (10, 4): 500, (13, 4): 800,        # door: set 13 (group 2)
			 (13, 1): 950, (10, 2): 990}                      # facets 1/2 must not win
	rc = m.role_choice(table, TRIPLE)
	assert rc["solid"] == {"set": 10, "facet": 0, "nibble": _nib(1, 0), "score": 0.9, "fallback": False}
	assert rc["door"] == {"set": 13, "facet": 4, "nibble": _nib(2, 4), "score": 0.8, "fallback": False}
	assert rc["solid"]["nibble"] == 6 and rc["door"]["nibble"] == 15


def test_door_group_can_differ_from_the_solid_group():
	# Same slot: facet 0 best in group 0 (set 5), facet 4 best in group 2 (set 13).
	table = {(5, 0): 950, (10, 0): 100, (13, 0): 100, (5, 4): 100, (10, 4): 100, (13, 4): 900}
	rc = m.role_choice(table, TRIPLE)
	assert rc["solid"]["set"] == 5 and rc["solid"]["nibble"] == _nib(0, 0)     # 1
	assert rc["door"]["set"] == 13
	assert rc["door"]["nibble"] == _nib(2, 4)      # 15


def test_door_falls_back_to_facet3_then_facet1_only_when_no_facet4_is_usable():
	# No facet 4 in the triple (transparent or not present): facet 3 is taken.
	rc = m.role_choice({(10, 3): 400, (5, 1): 700}, TRIPLE)
	assert rc["door"] == {"set": 10, "facet": 3, "nibble": _nib(1, 3), "score": 0.4, "fallback": True}
	# No facet 4 and no facet 3: facet 1.
	rc = m.role_choice({(5, 1): 700}, TRIPLE)
	assert rc["door"] == {"set": 5, "facet": 1, "nibble": _nib(0, 1), "score": 0.7, "fallback": True}
	# A facet 4 in the triple is used even when facet 3 scores higher.
	rc = m.role_choice({(5, 4): 100, (10, 3): 999}, TRIPLE)
	assert rc["door"]["facet"] == 4 and rc["door"]["fallback"] is False


def test_solid_falls_back_to_best_facet_only_when_no_facet0_is_usable():
	rc = m.role_choice({(13, 2): 640}, TRIPLE)
	assert rc["solid"] == {"set": 13, "facet": 2, "nibble": _nib(2, 2), "score": 0.64, "fallback": True}


def test_nothing_usable_gives_no_binding():
	assert m.role_choice({}, TRIPLE) == {"solid": None, "door": None}


def test_manifest_with_door_bindings_is_accepted_and_round_trips(tmp_path):
	doc = m.manifest_doc({1: 6, 2: 7}, None, {1: 15, 2: 9})
	assert doc == {"wall_bindings": {"1": 6, "2": 7}, "door_bindings": {"1": 15, "2": 9}}
	path = tmp_path / "area-1.json"
	path.write_text(json.dumps(doc), encoding="utf-8")
	man = pf.load_manifest(path)
	assert man["wall_bindings"] == {1: 6, 2: 7}
	assert man["door_bindings"] == {1: 15, 2: 9}


def test_manifest_without_door_bindings_is_the_old_document(tmp_path):
	# Default output: no door_bindings key at all, so existing manifests are byte-identical.
	assert m.manifest_doc({1: 6}) == {"wall_bindings": {"1": 6}}
	assert m.manifest_doc({1: 6}, (5, 8, 1)) == {"wall_bindings": {"1": 6}, "art_sets": [5, 8, 1]}


def test_manifest_key_check_refuses_a_bad_door_binding(tmp_path):
	path = tmp_path / "bad.json"
	path.write_text('{"door_bindings": {"0": 3}}', encoding="utf-8")
	with pytest.raises(pf.Refusal, match="door_bindings key"):
		pf.load_manifest(path)
	path.write_text('{"door_bindings": {"1": 16}}', encoding="utf-8")
	with pytest.raises(pf.Refusal, match="door_bindings"):
		pf.load_manifest(path)
	path.write_text('{"door_bindings": [1]}', encoding="utf-8")
	with pytest.raises(pf.Refusal, match="object"):
		pf.load_manifest(path)


def test_absent_door_bindings_loads_as_empty_dict():
	assert pf.load_manifest(None)["door_bindings"] == {}


# ---- edge bytes (converter) --------------------------------------------------

def test_map_edge_door1_default_is_unchanged():
	assert pm.map_edge(4, 1) == (0x14, "auto-door")
	assert pm.map_edge(4, 1, door1_passability=None) == (0x14, "auto-door")
	assert pm.map_edge(4, 1, door1_passability=1) == (0x14, "auto-door")


def test_map_edge_door1_passability_0_gives_0x00_or_nibble_and_leaves_other_flags():
	assert pm.map_edge(4, 1, door1_passability=0) == (0x04, "auto-door")
	assert pm.map_edge(4, 0, door1_passability=0) == (0xE4, "solid")        # solid unchanged
	assert pm.map_edge(4, 2, door1_passability=0) == (0xF4, "locked")       # flag 2 unchanged
	assert pm.map_edge(4, 3, door1_passability=0) == (0xF4, "door3-unresolved")  # flag 3 unchanged
	assert pm.map_edge(0, 1, door1_passability=0) == (0x00, "open")         # slot 0 unchanged


def test_map_edge_flag2_option_is_unchanged_by_door1_option():
	assert pm.map_edge(4, 2, flag2_passability=2, door1_passability=0) == (0x24, "locked")
	assert pm.map_edge(4, 1, flag2_passability=2, door1_passability=0) == (0x04, "auto-door")


def _cell(x, y, edges):
	return {"x": x, "y": y, "index": y * 16 + x, "planes": [0, 0, 0, 0], "edges": edges}


def _geo_walls(geo, x, y):
	"""The four wall bytes of source cell (x, y) as written (OpenUA cell(col=y, row=x))."""
	return list(Geo.parse(geo.build()).cell(y, x)[:4])


def test_build_area_without_door_map_gives_the_old_wall_bytes():
	edges = {"N": (4, 0), "E": (4, 1), "S": (4, 2), "W": (4, 3)}
	cells = [_cell(2, 3, edges)]
	geo = pf.build_area(cells, None, {4: 6})
	assert _geo_walls(geo, 2, 3) == [0xE6, 0x16, 0xF6, 0xF6]   # old rule: wall_map on every edge
	same = pf.build_area(cells, None, {4: 6}, None, door_map={}, door1_passability=None)
	assert same.build() == geo.build()


def test_build_area_door_map_binds_door_edges_only():
	edges = {"N": (4, 0), "E": (4, 1), "S": (4, 2), "W": (4, 3)}
	cells = [_cell(2, 3, edges)]
	geo = pf.build_area(cells, None, {4: 6}, door_map={4: 15})
	# solid N keeps wall_map (6); door flags 1, 2, 3 take door_map (15).
	assert _geo_walls(geo, 2, 3) == [0xE6, 0x1F, 0xFF, 0xFF]


def test_build_area_door1_passability_0_changes_only_the_door1_byte():
	edges = {"N": (4, 0), "E": (4, 1), "S": (4, 2), "W": (4, 3)}
	cells = [_cell(2, 3, edges)]
	base = _geo_walls(pf.build_area(cells, None, {4: 6}, door_map={4: 15}), 2, 3)
	opt = _geo_walls(pf.build_area(cells, None, {4: 6}, door_map={4: 15}, door1_passability=0), 2, 3)
	assert opt[0] == base[0]                       # solid unchanged
	assert opt[2] == base[2] and opt[3] == base[3]  # flags 2 and 3 unchanged
	assert base[1] == 0x1F and opt[1] == 0x0F      # door 1: passability 1 -> 0; nibble kept
	assert opt[1] == 0x00 | 15


def test_door1_passability_affects_only_door1_edges_in_a_mixed_cell():
	edges = {"N": (4, 1), "E": (0, 0), "S": (4, 2), "W": (4, 1)}
	cells = [_cell(2, 3, edges)]
	geo = pf.build_area(cells, None, {4: 6}, door1_passability=0)
	assert _geo_walls(geo, 2, 3) == [0x06, 0x00, 0xF6, 0x06]


def test_remap_keeps_slot0_and_door0_on_wall_map_when_door_map_given():
	cells = [_cell(1, 1, {"N": (0, 0), "E": (4, 0), "S": (4, 1), "W": (5, 1)})]
	out = pf._remap(cells, {4: 6, 5: 7}, {4: 15})
	assert out[0]["edges"] == {"N": (0, 0), "E": (6, 0), "S": (15, 1), "W": (7, 1)}


def test_nibble_for_edge_rule():
	assert pf._nibble_for_edge(4, 0, {4: 6}, {4: 15}) == 6          # solid: wall_map
	assert pf._nibble_for_edge(4, 1, {4: 6}, {4: 15}) == 15         # door: door_map
	assert pf._nibble_for_edge(4, 3, {4: 6}, {4: 15}) == 15
	assert pf._nibble_for_edge(5, 1, {4: 6}, {4: 15}) == 5          # no binding: slot itself
	assert pf._nibble_for_edge(5, 1, {5: 7}, {}) == 7               # absent door_map: old rule


# ---- generate-level refusal ----------------------------------------------------

def test_cli_refuses_a_door1_passability_out_of_range(tmp_path, capsys):
	rc = pf.main(["--install", str(tmp_path), "--area", "1", "--block", "0",
				  "--out", str(tmp_path / "data" / "x"), "--door1-passability", "16"])
	assert rc == 2
	assert "--door1-passability must be 0..15" in capsys.readouterr().err
	assert not (tmp_path / "data").exists()


def test_slice_wall_check_needs_the_door_map_for_door_edges():
	"""The slice's final walls-mapped check must use door_map on door flags >= 1. A row without
	door_map (the bug this test pins) is refused; with it, the written bytes pass."""
	import por_slice_build as sb
	import por_game_module as pgm
	blank = {"N": (0, 0), "E": (0, 0), "S": (0, 0), "W": (0, 0)}
	cells = [_cell(x, y, blank) for x in range(16) for y in range(16)]
	cells[2 * 16 + 3] = _cell(2, 3, {"N": (4, 0), "E": (4, 1), "S": (4, 2), "W": (4, 3)})  # x=2, y=3
	nowall = pf.build_area(cells, None, {}, door1_passability=0).build()
	final = {pgm.geo_name(1): pf.build_area(cells, None, {4: 6}, door_map={4: 15},
											door1_passability=0).build()}
	good = [{"area": 1, "src_cells": cells, "wall_map": {4: 6}, "door_map": {4: 15},
			 "nowall": nowall}]
	assert sb._walls_rows_check(final, good)[0] == "pass"
	without = [dict(good[0], door_map={})]
	assert sb._walls_rows_check(final, without)[0] == "fail"
