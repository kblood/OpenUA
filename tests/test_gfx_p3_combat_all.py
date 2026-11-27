"""G-ART P3: every module monster packed (tools/gfx_p3_inventory.py, tools/gfx_combat_pack.py run_inventory),
the palette plan and stock damage (tools/gfx_p3_palette_plan.py) and the contact sheets (tools/gfx_p3_contact.py).

Synthetic throughout, except the class marked real (skips unless OPENUA_POR_INSTALL and OPENUA_FRUA_DOS are set
and the inventory and stock files exist). Real tests read only; they write under tmp_path inside a folder named data.
"""
from __future__ import annotations

import copy
import itertools
import json
import os
import random
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_combat_pack as cp  # noqa: E402
import gfx_p3_contact as p3c  # noqa: E402
import gfx_p3_inventory as p3  # noqa: E402
import gfx_p3_palette_plan as ppl  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
import art_convert as ac  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
POR = os.environ.get("OPENUA_POR_INSTALL")
FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR_DIR = Path(POR) / "POOLRAD" if POR else None
STOCK_DIR = Path(FRUA) / "DISK2" if FRUA else None
INV = REPO / "data/work/gfx-p3/inventory/inventory.json"
needs_real = pytest.mark.skipif(
	not (POR and FRUA and INV.exists() and STOCK_DIR and (STOCK_DIR / "CPIC.TLB").exists()),
	reason="needs OPENUA_POR_INSTALL, OPENUA_FRUA_DOS and the P3 inventory under data/work")


# ---------------------------------------------------------------- synthetic map

def _row(framing_pics, area=2, block=20, pid=4, name="ORC", arch=2, fid=3):
	return {"area": area, "block_id": block, "poR_id": pid, "poR_archive": arch, "poR_name": name,
	        "frua_id": fid, "pictures": framing_pics, "sites": 1, "count_sum": 3,
	        "resolution": "same-area"}


def _map(conservative=(), spec=(), observed=()):
	fights = []
	if observed:
		fights.append({"area": 2, "block_id": 20, "candidates": [
			{"status": "candidate", "meets_lower_bound": True, "name_match": True,
			 "loads": [{"id": i, "name": "X", "count": 1, "picture": 4} for i in observed]}]})
	return {"framings": {"conservative": {"map": list(conservative), "observed_fights": fights},
	                     "spec-menus": {"map": list(spec), "observed_fights": []}}}


def test_inventory_merges_framings_and_flags_observed():
	m = _map(conservative=[_row([4])], spec=[_row([4]), _row([9], pid=13, name="ORC")], observed=[4])
	rows = p3.build_rows(m, areas=(2,))
	keys = [(r["poR_id"], r["status"], r["observed"]) for r in rows]
	assert (4, "packable", True) in keys and (13, "packable", False) in keys
	orc = [r for r in rows if r["poR_id"] == 4][0]
	assert orc["picture_file"] == "CPIC2" and orc["picture_block"] == 4


def test_inventory_status_reasons():
	m = _map(spec=[_row([4], pid=5, name="ORC LEADER", fid=None),
	               _row([4, 5], pid=6, name="HOBGOBLIN", fid=4),
	               _row([], pid=7, name="OGRE", fid=8)])
	by = {r["poR_id"]: r["status"] for r in p3.build_rows(m, areas=(2,))}
	assert by == {5: "no-frua-id", 6: "ambiguous-picture", 7: "no-picture"}


def test_areas_outside_the_built_set_are_not_inventoried():
	m = _map(spec=[_row([4], area=5)])
	assert p3.build_rows(m) == []
	assert len(p3.build_rows(m, areas=(5,))) == 1


def test_framings_disagreeing_on_the_frua_id_are_refused():
	m = _map(conservative=[_row([4], fid=3)], spec=[_row([4], fid=4)])
	with pytest.raises(p3.Refusal):
		p3.build_rows(m, areas=(2,))


def test_frua_groups_and_summary_list_several_pictures():
	m = _map(spec=[_row([4], arch=1, fid=3), _row([4], arch=2, fid=3)])
	rows = p3.build_rows(m, areas=(2,))
	s = p3.summarise(rows, [3])
	assert s["ids_with_several_pictures"] == {3: [["CPIC1", 4], ["CPIC2", 4]]}
	assert s["converted_encounter_ids"] == [3]


# ---------------------------------------------------------------- palette plan (synthetic)

def _synthetic_sources():
	"""Two stock sources: a CPIC-like source (palette 144..255) and a sub with pictures reading 170 and 200."""
	pal_c = {e: (e % 256, 0, 0) for e in range(144, 256)}
	pal_s = {e: (0, e % 256, 0) for e in range(144, 256)}
	pics_c = [("CPIC ptr2", bytes([170, 170, 5, 200]))]
	pics_s = [("sub pic1", bytes([200, 200, 201]))]
	return [("CPIC.TLB", pics_c, pal_c), ("sub1", pics_s, pal_s)]


def test_choose_set_takes_least_used_then_lowest_index():
	px = {170: 2, 200: 3, 201: 1}
	assert ppl.choose_set(px, 2) == [144, 145]          # zero-use entries first, lowest index first
	assert len(ppl.choose_set({}, 13)) == 13
	with pytest.raises(ppl.Refusal):
		ppl.choose_set({}, 112)


def test_hungarian_matches_brute_force_on_small_matrices():
	rng = random.Random(7)
	for n in (1, 2, 3, 4, 5):
		for _ in range(5):
			cost = [[rng.randint(0, 9) for _ in range(n)] for _ in range(n)]
			pick = ppl.assign_min_cost(cost)
			assert sorted(pick) == list(range(n))
			got = sum(cost[i][pick[i]] for i in range(n))
			best = min(sum(cost[i][p[i]] for i in range(n)) for p in itertools.permutations(range(n)))
			assert got == best


def test_plan_gives_free_entries_to_colours_and_counts_damage():
	src = _synthetic_sources()
	p = ppl.plan([3, 9, 0, 8], src, candidates=range(144, 256))
	assert p["colours"] == [3, 9]
	assert len(set(p["entries"])) == 2
	# entries used by no stock picture cost nothing; the plan's changed count is the exact damage
	d = ppl.damage(src, p["rgb"])
	assert d["changed_pixels_total"] == p["changed_total"]


def test_damage_is_zero_when_the_stock_rgb_already_matches():
	src = _synthetic_sources()
	stock_rgb = {a: src[0][2][a] for a in (170,)}
	d = ppl.damage(src, {170: stock_rgb[170]})
	assert d["changed_pixels_total"] == 0
	assert d["pixels_in_entries_total"] == 2            # entry 170 is read twice in the synthetic CPIC picture


def test_patch_spec_is_plan_only():
	src = _synthetic_sources()
	p = ppl.plan([1], src, candidates=range(144, 256))
	spec = ppl.patch_spec(p)
	assert spec["playable"] is False and "NOT APPLIED" in spec["status"]
	assert spec["por_colour_to_entry"] == {"1": p["assign"][1]}


# ---------------------------------------------------------------- contact sheet on a synthetic pack

def _frame(width, height, indices):
	class F:
		pass
	f = F()
	f.width, f.height, f.indices = width, height, list(indices)
	return f


def test_contact_reads_back_the_palette_of_a_written_file():
	indices = [0, 3, 8, 15] * 4          # 4x4
	frame = _frame(4, 4, indices)
	cmap = {0: a4e.KEY, 8: 0, 3: 174, 15: 254}
	rgb_of = a4e.rgb_map(cmap)
	pal = struct.pack("<HHHBB", 0, 144, 112, 0, 0x18) + bytes(3 * 112)
	pal = bytearray(pal)
	for a, rgb in rgb_of.items():
		o = 8 + 3 * (a - 144)
		pal[o:o + 3] = bytes(rgb)
	from gfx_combat_pack import pack_bytes
	import gfx_a4d_cpic_splice as a4d
	buf = pack_bytes(a4d.hlib_item(frame, cmap), bytes(pal))
	h, w, rgbs, entries, swap = p3c.file_rgbs(buf)
	assert (h, w) == (4, 4)
	assert p3c.por_rgb_mismatches([v for v in indices], rgbs) == 0
	assert rgbs[0] is None                       # the key
	assert swap == 4                             # PoR 8 -> entry 0, four pixels


def test_contact_flags_a_wrong_palette_byte():
	indices = [3, 3, 3, 3]
	frame = _frame(4, 1, indices)
	cmap = {0: a4e.KEY, 8: 0, 3: 174}
	rgb_of = a4e.rgb_map(cmap)
	pal = bytearray(struct.pack("<HHHBB", 0, 144, 112, 0, 0x18) + bytes(3 * 112))
	for a, rgb in rgb_of.items():
		o = 8 + 3 * (a - 144)
		pal[o:o + 3] = bytes(rgb)
	o = 8 + 3 * (174 - 144)
	pal[o] ^= 0x10                               # corrupt one red byte
	from gfx_combat_pack import pack_bytes
	import gfx_a4d_cpic_splice as a4d
	buf = pack_bytes(a4d.hlib_item(frame, cmap), bytes(pal))
	_h, _w, rgbs, _e, _s = p3c.file_rgbs(buf)
	assert p3c.por_rgb_mismatches(indices, rgbs) == 4


# ---------------------------------------------------------------- real data (skipped without installs)

@needs_real
class TestReal:
	def test_inventory_covers_the_built_areas_and_every_packable_row_has_a_picture(self):
		inv = json.loads(INV.read_text(encoding="utf-8"))
		assert inv["areas"] == [1, 2, 3, 4, 6, 8]
		for r in inv["rows"]:
			if r["status"] == "packable":
				assert r["picture_block"] is not None and r["picture_file"].startswith("CPIC")

	def test_the_packed_set_reads_back_and_matches_the_map_colours(self, tmp_path):
		out = tmp_path / "data" / "gfx-p3-run"
		inv = json.loads(INV.read_text(encoding="utf-8"))
		rep = cp.run_inventory(POR_DIR, STOCK_DIR, inv, out)
		assert len(rep["monsters"]) == 21
		assert rep["refused"] == []
		assert rep["contact_mismatch_pixels"] == 0
		for name in rep["files"]:
			assert (out / name).exists()
		assert (out / "contact" / "contact-all.png").exists()
		assert (out / "palette-patch.json").exists()
		# the stock installs are read only: their sizes and hashes are not touched by this test
		assert (STOCK_DIR / "CPIC.TLB").stat().st_size > 0

	def test_palette_plan_nine_entries_for_the_orc_colours_and_fourteen_for_all(self):
		stock_cpic = (STOCK_DIR / "CPIC.TLB").read_bytes()
		dung = (STOCK_DIR / "DUNGCOM.TLB").read_bytes()
		wild = (STOCK_DIR / "WILDCOM.TLB").read_bytes()
		res = ppl.run(stock_cpic, dung, wild, [3, 4, 5, 6, 7, 9, 11, 12, 15])
		assert len(res["plan"]["entries"]) == 9
		res2 = ppl.run(stock_cpic, dung, wild, list(range(1, 16)))
		assert len(res2["plan"]["entries"]) == 14
