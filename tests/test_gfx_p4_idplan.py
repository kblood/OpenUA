"""Tests for tools/gfx_p4_idplan.py (G-ART P4 task 1: the option-2 id plan).

Synthetic tests check the planning rules on made-up sets. Real tests read the stock install's GEO headers and the
area builds under data/work and skip when those are absent. The real counts are checked against the numbers in
docs/gfx-p4-packaging.md, so a change in the builds shows up here.
"""
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import gfx_p4_idplan as ip  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS", "")


def _users(*sets):
	"""users map from a list of per-area set lists: each set is a key; the list index is the area group."""
	users = {}
	for area, keys in sets:
		for g, k in enumerate(keys):
			users.setdefault(k, []).append((area, g))
	return users


def test_plan_gives_free_ids_first_and_keeps_the_named_stock_ids():
	users = _users((1, ["a", "b", "c"]), (2, ["d", "e", "f"]))
	count = {1: 14, 2: 12, 4: 1, 5: 6, 6: 6, 7: 2, 8: 8, 10: 10, 11: 4, 12: 2, 13: 1, 14: 1, 15: 1, 16: 1}
	plan, over = ip.plan_ids(users, keep_stock=[1, 2], stock_count=count)
	assert set(plan.values()) == {3, 9, 4, 5, 6, 7}                          # six sets: 3 and 9 first (unused by stock)
	assert 1 not in over and 2 not in over
	assert over == [4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16]
	assert plan["a"] == 3 and plan["b"] == 9 and plan["c"] == 4              # free ids go to the first sets


def test_plan_refuses_when_there_are_more_sets_than_ids():
	users = _users((1, [str(i) for i in range(17)]))
	with pytest.raises(SystemExit, match="ids available"):
		ip.plan_ids(users, keep_stock=[], stock_count={})


def test_dc_only_fit_finds_the_largest_group_of_areas_in_seven_ids():
	per_area = {
		1: {"sets": [("a", "x"), ("b", "x"), ("c", "x")]},
		2: {"sets": [("a", "x"), ("d", "x"), ("e", "x")]},
		3: {"sets": [("f", "x"), ("g", "x"), ("h", "x")]},
	}
	res = ip.dc_only_fit(per_area, dc_capacity=5)
	assert res["max_areas"] == 2 and res["example"] == [1, 2]              # 1 and 2 share "a": 5 sets
	assert res["subsets_that_fit"] == 1


def test_distinct_collapses_a_set_used_twice_in_one_area():
	assert ip.distinct({1: {"sets": [("p", "r"), ("q", "s"), ("p", "r")]}})[0] == 2


def test_distinct_counts_pieces_and_raw_bytes_separately():
	per_area = {1: {"sets": [("p1", "r1"), ("p2", "r2"), ("p3", "r3")]},
	            2: {"sets": [("p1", "r9"), ("p4", "r4"), ("p5", "r5")]}}
	npk, nrk, users = ip.distinct(per_area)
	assert npk == 5 and nrk == 6
	assert users["p1"] == [(1, 0), (2, 0)]


def test_variant_table_names_one_build_per_area_and_the_dos_builds():
	for vname, vmap in ip.VARIANTS.items():
		assert sorted(vmap) == [1, 2, 3, 4, 5, 6, 7, 8], vname
	dv = ip.VARIANTS["dos_validated"]
	assert dv[1][0].endswith("area1/cropped-r0") and dv[2][0].endswith("area2/cropped-r0")
	assert dv[4][0].endswith("area4/cropped-r0") and dv[3][0].endswith("area3/full-r0")


def test_option1_spec_names_ids_14_to_16_of_the_area_build():
	spec = ip.option1_spec(1, "gfx-a3h/area1/cropped-r0", ip.BACK_WHITE, "x")
	assert [s["target_id"] for s in spec["sets"]] == [14, 15, 16]
	assert all(s["from_id"] == s["target_id"] for s in spec["sets"])
	assert spec["back"]["from"] == ip.BACK_WHITE and spec["palette_patch"] == ip.PALETTE_PATCH


def test_real_stock_usage_leaves_ids_3_and_9_unused():
	if not FRUA or not (Path(FRUA) / "HEIRS.DSN").is_dir():
		pytest.skip("OPENUA_FRUA_DOS install not available")
	per, count = ip.stock_usage(FRUA)
	assert len(per) == 27                                                    # 26 HEIRS + 1 TUTORIAL GEO
	unused = [i for i in list(ip.DB_IDS) + list(ip.DC_IDS) if count.get(i, 0) == 0]
	assert unused == [3, 9]


def test_real_counts_match_the_documented_plan(tmp_path):
	if not FRUA or not (Path(FRUA) / "HEIRS.DSN").is_dir():
		pytest.skip("OPENUA_FRUA_DOS install not available")
	for vmap in ip.VARIANTS.values():
		for a, (rel, _l) in vmap.items():
			if not (ip.WORK / rel / "8X8DC.TLB").is_file():
				pytest.skip("area builds not present: %s" % rel)
	res = ip.run(FRUA, tmp_path / "idplan.json")
	v = res["variants"]
	assert v["dos_validated"]["distinct_piece"] == 19 and v["dos_validated"]["fits_16_ids"] is False
	assert v["all_full"]["distinct_piece"] == 14 and v["all_full"]["fits_16_ids"] is True
	assert v["all_full_area2_fixed"]["distinct_piece"] == 13
	assert v["all_full"]["id_plan"]["overwritten_stock_ids"] == [4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16]
	assert len(v["all_full"]["stock_designs_touched"]) == 23


def test_real_merged_spec_has_one_entry_per_set_and_writes_under_tmp(tmp_path):
	if not FRUA or not (Path(FRUA) / "HEIRS.DSN").is_dir():
		pytest.skip("OPENUA_FRUA_DOS install not available")
	for vmap in ip.VARIANTS.values():
		for a, (rel, _l) in vmap.items():
			if not (ip.WORK / rel / "8X8DC.TLB").is_file():
				pytest.skip("area builds not present: %s" % rel)
	res = ip.run(FRUA, tmp_path / "idplan.json")
	spec = ip.merged_spec(res, "all_full")
	assert [s["target_id"] for s in spec["sets"]] == list(range(3, 17))      # 14 sets in ids 3..16 (1 and 2 stay stock)
	assert spec["back"]["from"] == ip.BACK_CYAN
