"""Checks for tools/por_wallset_match.py.

Synthetic tests build small GLIB containers, packed tiles and WALLDEF-style tables in
memory. The retail-dependent tests skip unless OPENUA_POR_INSTALL (Pool of Radiance,
read only) or OPENUA_FRUA_DOS (the folder holding 8X8DB.TLB and 8X8DC.TLB) is set.
"""
from __future__ import annotations

import itertools
import json
import math
import os
import struct
from pathlib import Path

import pytest

import por_wallset_match as m
import por_to_frua as pt
import por_view_predict as pvp
from geo import Geo

RETAIL_POR = os.environ.get("OPENUA_POR_INSTALL")
RETAIL_FRUA = os.environ.get("OPENUA_FRUA_DOS")


# --------------------------------------------------------------------------
# Builders (synthetic)
# --------------------------------------------------------------------------

def build_glib(items):
	"""A big-endian GLIB container: 16-byte header, (n+1) u32 offsets, then the items."""
	n = len(items)
	offs = []
	cur = 16 + 4 * (n + 1)
	for it in items:
		offs.append(cur)
		cur += len(it)
	offs.append(cur)
	hdr = b"GLIB" + struct.pack(">I", cur) + struct.pack(">HH", n, 0) + b"DATA"
	return hdr + struct.pack(">%dI" % (n + 1), *offs) + b"".join(items)


def piece_item(w, h, pixels, flags=0xC5):
	"""Entry header (rows, xhot, yhot, stride = w/8, flags) then w*h index bytes."""
	assert len(pixels) == w * h and w % 8 == 0
	return struct.pack(">HhhBB", h, 0, 0, w // 8, flags) + bytes(pixels)


def palette_item(first, rgb):
	body = b"".join(bytes(c) for c in rgb)
	return struct.pack(">HhhBB", 1, first, len(rgb), 0, 0xC8) + body + b"\x00" * (len(body) % 2)


def make_set(pieces_by_item, first=32, rgb=None, n_items=48):
	"""One wall set: item 0 palette, items 1..n_items-1 pieces (empty when not given)."""
	rgb = rgb or [(i, i, i) for i in range(37)]
	items = [palette_item(first, rgb)]
	for j in range(1, n_items):
		if j in pieces_by_item:
			w, h, px = pieces_by_item[j]
			items.append(piece_item(w, h, px))
		else:
			items.append(struct.pack(">HhhBB", 0, 0, 0, 0, 0xC5))
	return build_glib(items)


def pack_tile(indices64):
	"""64 indices (row-major, 0..15) -> 32 packed bytes (high nibble = even x)."""
	out = bytearray(32)
	for y in range(8):
		for x in range(8):
			v = indices64[y * 8 + x] & 0x0F
			b = y * 4 + x // 2
			out[b] = (out[b] | (v << 4)) if x % 2 == 0 else (out[b] | v)
	return bytes(out)


# --------------------------------------------------------------------------
# Tiles and rows
# --------------------------------------------------------------------------

def test_unpack_tile_recovers_nibble_order():
	idx = [(y * 8 + x) % 16 for y in range(8) for x in range(8)]
	assert m.unpack_tile(pack_tile(idx)) == bytes(idx)


def test_row_mosaic_places_in_bank_empty_and_out_of_bank():
	tiles = [pack_tile([3] * 64), pack_tile([9] * 64)]
	fix = pvp.SYMBOL_SET_FIX[1]
	table = [0] * m.RECORD
	table[0] = 0                       # empty
	table[1] = fix + 0                 # tile 0 -> index 0
	table[2] = fix + 1                 # tile 1 -> index 1
	table[3] = fix + 5                 # index 5 >= 2 tiles -> out of bank
	px, st = m.por_row_mosaic(table, 0, tiles, 1)
	# 156 slots: three set above (one empty, two in bank, one out of bank); the rest are 0
	assert st == {"slots": 156, "empty": 153, "in_bank": 2, "out_of_bank": 1}
	# cell 1 (column 1, row 0) is tile 0 -> all 3s, cell 2 is tile 1 -> all 9s
	assert px[1 * 8] == 3 and px[2 * 8] == 9
	# cell 3 is out of bank -> POR_OUT; cell 0 is empty -> POR_EMPTY
	assert px[3 * 8] == m.POR_OUT and px[0] == m.POR_EMPTY
	assert len(px) == m.MOS_W * m.MOS_H


def test_row_mosaic_without_bank_is_all_out_of_bank_or_empty():
	table = [pvp.SYMBOL_SET_FIX[1] + 2] * m.RECORD
	px, st = m.por_row_mosaic(table, 0, None, 1)
	assert st["in_bank"] == 0 and st["out_of_bank"] == m.ROW_SLOTS
	assert set(px) == {m.POR_OUT}


# --------------------------------------------------------------------------
# Structure features and similarity
# --------------------------------------------------------------------------

def test_similarity_identity_and_range():
	a = m.image_features(bytes(range(64)), 8, 8, {255})
	b = m.image_features(bytes([7] * 64), 8, 8, {255})
	assert m.similarity(a, a) == pytest.approx(1.0)
	s = m.similarity(a, b)
	assert 0.0 <= s <= 1.0
	assert m.similarity(a, b) == pytest.approx(m.similarity(b, a))


def test_stripes_direction_is_seen_by_equality_features():
	vert = bytes([(x % 2) * 5 for y in range(8) for x in range(8)])     # changes along x
	horz = bytes([(y % 2) * 5 for y in range(8) for x in range(8)])     # changes along y
	fv = m.image_features(vert, 8, 8, {255})
	fh = m.image_features(horz, 8, 8, {255})
	assert fv["eq_v"] == pytest.approx(1.0) and fv["eq_h"] == pytest.approx(0.0)
	assert fh["eq_h"] == pytest.approx(1.0) and fh["eq_v"] == pytest.approx(0.0)


def test_transparent_pixels_are_not_opaque():
	px = bytes([255] * 32 + [1] * 32)
	f = m.image_features(px, 8, 8, {255})
	assert f["opaque"] == pytest.approx(0.5)
	assert f["distinct"] == pytest.approx(1 / m.DISTINCT_CAP)


def test_empty_image_has_zero_features():
	f = m.image_features(bytes([255] * 64), 8, 8, {255})
	assert f["opaque"] == 0 and f["eq_h"] == 0 and f["eq_v"] == 0 and f["distinct"] == 0


# --------------------------------------------------------------------------
# FRUA sets: parsing, palette, facet items
# --------------------------------------------------------------------------

def test_parse_library_reads_sets_palette_and_facets():
	pieces = {8: (8, 8, [5] * 64), 18: (16, 8, [7] * 128)}
	set1 = make_set(pieces, first=32, rgb=[(200, 100, 50)] + [(1, 2, 3)] * 36)
	lib = build_glib([b"\x00\x01\x00\x02", set1])       # entry 0 = word table, entry 1 = set
	sets = m.parse_frua_library(lib, 0, "synthetic")
	assert sorted(sets) == [1]
	s = sets[1]
	assert s["palette"]["first"] == 32 and s["palette"]["count"] == 37
	assert s["palette"]["rgb"][0] == (200, 100, 50)
	assert s["items"][8]["w"] == 8 and s["items"][8]["h"] == 8
	assert s["items"][18]["w"] == 16 and len(s["items"][18]["px"]) == 128
	assert s["items"][9]["w"] == 0


def test_id_offset_maps_db_and_dc_entries_to_set_ids():
	lib = build_glib([b"\x00\x01", make_set({})])
	assert sorted(m.parse_frua_library(lib, m.DC_IDS_OFFSET, "dc")) == [10]


def test_frua_candidates_and_expressibility():
	sets = {}
	for sid in m.SET_IDS:
		sets[sid] = {"set": sid, "entry": 1, "item_count": 48,
					 "palette": {"first": 32, "count": 37, "rgb": [(0, 0, 0)] * 37},
					 "items": {j: {"w": 8, "h": 8, "px": bytes([j % 200] * 64), "flags": 0xC5}
							   for j in range(1, 48)}}
	cands = m.frua_candidates(sets)
	assert len(cands) == 16 * m.N_FACETS
	by = {(c["set"], c["facet"]): c for c in cands}
	assert by[(5, 0)]["expressible"] and by[(5, 0)]["nibble"] == 1
	assert by[(8, 4)]["nibble"] == 10
	assert by[(1, 4)]["nibble"] == 15
	assert not by[(2, 0)]["expressible"] and by[(2, 0)]["nibble"] is None


def _uniform_sets(transparent=(), one_opaque=()):
	"""16 synthetic sets, every facet item an 8x8 opaque piece, except: (set, facet) pairs in
	`transparent` are all 255, and pairs in `one_opaque` are 255 with a single index-1 pixel."""
	sets = {}
	for sid in m.SET_IDS:
		items = {}
		for j in range(1, 48):
			px = bytes([j % 200] * 64)
			items[j] = {"w": 8, "h": 8, "px": px, "flags": 0xC5}
		for f in range(m.N_FACETS):
			item = items[m.FACET_ITEMS[f]]
			if (sid, f) in transparent:
				item["px"] = bytes([255] * 64)
			elif (sid, f) in one_opaque:
				item["px"] = bytes([255] * 63 + [1])
		sets[sid] = {"set": sid, "entry": 1, "item_count": 48,
					 "palette": {"first": 32, "count": 37, "rgb": [(0, 0, 0)] * 37},
					 "items": items}
	return sets


def test_all_transparent_facet_is_not_a_candidate():
	# set 12 facet 0 in the real library is 8x1 and 100% transparent: it must not be usable
	cands = m.frua_candidates(_uniform_sets(transparent={(12, 0)}))
	by = {(c["set"], c["facet"]): c for c in cands}
	assert by[(12, 0)]["usable"] is False
	assert "features" not in by[(12, 0)]
	assert by[(12, 1)]["usable"] is True


def test_facet_with_one_opaque_pixel_is_a_candidate():
	cands = m.frua_candidates(_uniform_sets(one_opaque={(9, 4)}))
	by = {(c["set"], c["facet"]): c for c in cands}
	assert by[(9, 4)]["usable"] is True
	assert by[(9, 4)]["features"]["opaque"] == pytest.approx(1 / 64)


def test_opacity_test_changes_only_the_transparent_facets():
	# Nothing else changes: same candidate count, same keys, same nibbles and expressibility,
	# and the usable set differs from the all-opaque baseline by exactly the transparent facets.
	base = m.frua_candidates(_uniform_sets())
	cut = m.frua_candidates(_uniform_sets(transparent={(9, 0), (9, 4), (12, 0)},
										  one_opaque={(12, 4)}))
	assert len(base) == len(cut) == 16 * m.N_FACETS
	assert [(c["set"], c["facet"], c["nibble"], c["expressible"], c["item"]) for c in base] == 		[(c["set"], c["facet"], c["nibble"], c["expressible"], c["item"]) for c in cut]
	dropped = {(c["set"], c["facet"]) for c in cut if not c["usable"]}
	assert dropped == {(9, 0), (9, 4), (12, 0)}
	assert all(c["usable"] for c in base)


def test_transparent_facet_is_not_chosen_as_best_facet():
	# A transparent facet (score would be 0.924 against a sparse row) must not win the triple
	sets = _uniform_sets(transparent={(12, 0)})
	cands = m.frua_candidates(sets)
	assert all(not (c["set"] == 12 and c["facet"] == 0 and c["usable"]) for c in cands)


@pytest.mark.skipif(not RETAIL_FRUA, reason="FRUA DOS folder not set (OPENUA_FRUA_DOS)")
def test_real_opacity_test_excludes_exactly_the_three_transparent_facets():
	# docs/por-group2-walls.md section 3 and data/work/por-group2-walls/set_facets.txt:
	# set 9 facets 0 and 4, and set 12 facet 0, are all-transparent; nothing else is.
	cands = m.frua_candidates(m.load_frua(Path(RETAIL_FRUA)))
	unusable = {(c["set"], c["facet"]) for c in cands if not c["usable"]}
	assert unusable == {(9, 0), (9, 4), (12, 0)}


def test_nibble_for_matches_por_to_frua_arithmetic():
	# por_to_frua.wall_line: group = (nibble-1)//5, facet = (nibble-1)%5; group g -> ART_BLOCK[g]
	for set_id in m.ART_SETS:
		for facet in range(m.N_FACETS):
			n = m.nibble_for(set_id, facet)
			assert (n - 1) // 5 == m.ART_SETS.index(set_id)
			assert (n - 1) % 5 == facet
	with pytest.raises(m.Refusal):
		m.nibble_for(2, 0)


def test_rank_is_deterministic_and_filters_unusable():
	cands = [
		{"set": 5, "facet": 1, "item": 18, "usable": True, "expressible": True, "nibble": 2,
		 "features": m.image_features(bytes([1] * 64), 8, 8, {255})},
		{"set": 5, "facet": 0, "item": 8, "usable": True, "expressible": True, "nibble": 1,
		 "features": m.image_features(bytes([1] * 64), 8, 8, {255})},
		{"set": 2, "facet": 0, "item": 8, "usable": False, "expressible": False, "nibble": None},
	]
	poi = {"features": m.image_features(bytes([1] * 64), 8, 8, {255})}
	ranked = m.rank(poi, cands)
	assert [(r["set"], r["facet"]) for r in ranked] == [(5, 0), (5, 1)]       # tie -> facet
	p = m.proposal(poi, cands)
	assert p["best"]["facet"] == 0 and p["second"]["facet"] == 1
	assert p["best_expressible"]["nibble"] == 1 and p["second_expressible"] is not None
	assert p["label"] == m.LABEL


# --------------------------------------------------------------------------
# Census-based assignment (hypothesis, labelled)
# --------------------------------------------------------------------------

def _occ(archive, block, framing, sets3):
	return {"archive": archive, "block_id": block, "framing": framing,
			"operands": [{"value": 1}, {"value": 3}, {"value": 5}],
			"hypothesis": {"sets_if_normal_three_set": sets3} if sets3 is not None else {}}


def test_assignment_prefers_conservative_then_block_order():
	census = {"load_pieces": [
		_occ("ECL1.DAX", 30, "conservative",
			 {"1": "load-walldef-block-7", "2": "load-walldef-block-8", "3": "load-walldef-block-9"}),
		_occ("ECL1.DAX", 18, "conservative",
			 {"1": "load-walldef-block-1", "2": "load-walldef-block-3", "3": "load-walldef-block-5"}),
		_occ("ECL1.DAX", 2, "spec-menus",
			 {"1": "load-walldef-block-1", "2": "load-walldef-block-3", "3": "load-walldef-block-5"}),
	]}
	valid = {1: 1, 3: 1, 5: 1, 7: 1, 8: 1, 9: 1}
	res = m.area_assignment(1, census, valid)
	assert res["source"] == "ecl-occurrence"
	assert res["chosen"]["block"] == 18 and res["chosen"]["framing"] == "conservative"
	assert res["sets"] == {"1": 1, "2": 3, "3": 5}
	assert any(a["block"] == 30 for a in res["alternatives"])
	assert any(a["framing"] == "spec-menus" for a in res["alternatives"])


def test_assignment_refuses_127_and_missing_blocks_and_takes_reset():
	census = {"load_pieces": [
		_occ("ECL3.DAX", 8, "conservative", None),                    # operands only: 127
		_occ("ECL3.DAX", 9, "conservative",
			 {"1": "load-walldef-block-4", "2": "load-walldef-block-99", "3": "reset"}),
		_occ("ECL3.DAX", 10, "conservative",
			 {"1": "load-walldef-block-4", "2": "reset", "3": "reset"}),
	]}
	res = m.area_assignment(3, census, {4: 1})
	assert res["chosen"]["block"] == 10
	assert res["sets"] == {"1": 4, "2": None, "3": None}
	assert any("not present" in str(r.get("reason", r)) for r in res["refused"])
	assert any("no three-set mapping" in str(r.get("reason", r)) for r in res["refused"])


def test_assignment_without_census_or_occurrence_is_none():
	assert m.area_assignment(7, None, {})["source"] == "none"
	res = m.area_assignment(7, {"load_pieces": []}, {})
	assert res["source"] == "none" and res["chosen"] is None
	assert any("no LOAD_PIECES occurrence" in r for r in res["refused"])


# --------------------------------------------------------------------------
# Manifests and outputs
# --------------------------------------------------------------------------

def test_manifest_is_accepted_by_por_to_frua(tmp_path):
	doc = m.manifest_doc({1: 3, 15: 15, 7: 1})
	assert set(doc) == {"wall_bindings"}
	path = tmp_path / "area-x.json"
	path.write_text(json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8")
	loaded = pt.load_manifest(path)
	assert loaded["wall_bindings"] == {1: 3, 15: 15, 7: 1} and loaded["start"] is None


def test_check_manifest_refuses_a_bad_nibble(tmp_path):
	path = tmp_path / "bad.json"
	path.write_text(json.dumps({"wall_bindings": {"1": 16}}), encoding="utf-8")
	with pytest.raises(m.Refusal):
		m.check_manifest(path)


def test_png_writer_produces_a_png_with_the_right_size():
	cv = m.Canvas(5, 3)
	data = cv.png()
	assert data[:8] == b"\x89PNG\r\n\x1a\n"
	w, h = struct.unpack(">II", data[16:24])
	assert (w, h) == (5, 3)


def test_out_folder_must_be_under_data_and_outside_install(tmp_path):
	install = tmp_path / "install"
	install.mkdir()
	with pytest.raises(m.Refusal):
		m.check_out(install, tmp_path / "not-data" / "out")
	with pytest.raises(m.Refusal):
		m.check_out(install, install / "data" / "out")
	ok = tmp_path / "data" / "out"
	assert m.check_out(install, ok) == ok.resolve()


def test_cli_refuses_without_install(monkeypatch, tmp_path):
	monkeypatch.delenv("OPENUA_POR_INSTALL", raising=False)
	monkeypatch.delenv("OPENUA_FRUA_DOS", raising=False)
	assert m.main(["--out", str(tmp_path / "data" / "x")]) == 2
	assert m.main(["--choose-art-sets", "--out", str(tmp_path / "data" / "x")]) == 2


# --------------------------------------------------------------------------
# Per-area set choice (--choose-art-sets). Synthetic: the search and the manifest path.
# --------------------------------------------------------------------------

def test_design_art_ids_are_the_ids_the_shipped_designs_use():
	# Scanned from HEIRS.DSN and TUTORIAL.DSN (retail test below). 3 and 9 are engine-valid but
	# unused by any shipped design, and 255 is overland, so none of them is offered.
	assert m.DESIGN_ART_IDS == (1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16)
	assert {3, 9, 255}.isdisjoint(m.DESIGN_ART_IDS)
	assert set(m.DESIGN_ART_IDS) <= set(range(pt.ART_SET_MIN, pt.ART_SET_MAX + 1))


def test_triple_best_takes_the_best_facet_and_breaks_ties_low():
	table = {(5, 0): 700, (8, 1): 700, (1, 2): 650}
	b = m.triple_best(table, (5, 8, 1))
	assert (b["set"], b["facet"], b["group"], b["score_milli"]) == (5, 0, 0, 700)
	b2 = m.triple_best(table, (8, 1, 5))            # the same table; set 5 is now group 2
	assert (b2["set"], b2["facet"], b2["group"]) == (5, 0, 2)
	assert m.triple_best({(2, 0): 900}, (5, 8, 1)) is None   # no facet of the triple usable


def test_choose_art_sets_is_exhaustive_and_takes_the_smallest_of_equal_triples():
	tables = [{(12, 0): 900, (13, 0): 800, (16, 0): 700}, {(12, 1): 950}]
	c = m.choose_art_sets(tables)
	assert c["sets"] == [1, 2, 12]                  # every triple with 12 scores 1850; (1,2,12) is first
	assert c["total_milli"] == 1850
	assert c["triples_searched"] == math.comb(14, 3) == 364
	assert c["baseline_sets"] == [5, 8, 1] and c["baseline_total_milli"] == 0
	assert c["gain_milli"] == 1850


def test_choose_art_sets_tie_break_picks_the_smallest_triple_containing_the_tied_set():
	assert m.choose_art_sets([{(5, 0): 500}])["sets"] == [1, 2, 5]


def test_choose_art_sets_never_scores_below_the_fixed_baseline():
	# The baseline 5, 8, 1 is itself a candidate triple, so the chosen total cannot be lower.
	tables = [{(5, 2): 666, (8, 0): 300}, {(12, 4): 900}, {(1, 1): 200, (16, 2): 880}]
	c = m.choose_art_sets(tables)
	assert c["gain_milli"] >= 0
	assert c["total_milli"] == max(
		sum((m.triple_best(t, tr) or {"score_milli": 0})["score_milli"] for t in tables)
		for tr in itertools.combinations(m.DESIGN_ART_IDS, 3))


def test_score_table_keys_are_usable_candidates_in_milli_units():
	cands = [
		{"set": 12, "facet": 0, "item": 8, "usable": True, "expressible": False, "nibble": None,
		 "features": m.image_features(bytes([1] * 64), 8, 8, {255})},
		{"set": 12, "facet": 1, "item": 18, "usable": False, "expressible": False, "nibble": None},
	]
	poi = {"features": m.image_features(bytes([1] * 64), 8, 8, {255})}
	tb = m.score_table(poi, cands)
	assert list(tb) == [(12, 0)] and tb[(12, 0)] == 1000        # identical image scores 1.0


def test_manifest_with_chosen_sets_is_accepted_and_nibbles_follow_the_triple(tmp_path):
	# group = index of the set in the triple; nibble = 5*group + facet + 1
	doc = m.manifest_doc({1: 6, 2: 13}, (5, 12, 13))
	assert doc == {"wall_bindings": {"1": 6, "2": 13}, "art_sets": [5, 12, 13]}
	path = tmp_path / "area-1.json"
	path.write_text(json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8")
	loaded = pt.load_manifest(path)
	assert loaded["art_sets"] == (5, 12, 13) and loaded["wall_bindings"] == {1: 6, 2: 13}
	m.check_manifest(path)
	assert "group 1 (HDR[5] = root set 12), facet 0" in pt.wall_line(1, 2, 6, (5, 12, 13))
	assert "group 2 (HDR[6] = root set 13), facet 2" in pt.wall_line(2, 1, 13, (5, 12, 13))


def test_check_manifest_refuses_a_repeated_art_set(tmp_path):
	path = tmp_path / "dup.json"
	path.write_text(json.dumps(m.manifest_doc({1: 1}, (5, 5, 1))), encoding="utf-8")
	with pytest.raises(m.Refusal, match="three different sets"):
		m.check_manifest(path)


# --------------------------------------------------------------------------
# Retail-dependent (skip without the install variables)
# --------------------------------------------------------------------------

@pytest.mark.skipif(not RETAIL_FRUA, reason="FRUA DOS folder not set (OPENUA_FRUA_DOS)")
def test_real_frua_libraries_decode_to_16_sets_with_facets():
	sets = m.load_frua(Path(RETAIL_FRUA))
	assert sorted(sets) == list(m.SET_IDS)
	for sid in m.SET_IDS:
		s = sets[sid]
		assert s["palette"]["count"] == 37 and s["palette"]["first"] == 32
		for f in range(m.N_FACETS):
			it = s["items"][m.FACET_ITEMS[f]]
			assert it is not None and it["w"] > 0 and it["h"] > 0
			assert len(it["px"]) == it["w"] * it["h"]


@pytest.mark.skipif(not RETAIL_POR, reason="Pool of Radiance install not set (OPENUA_POR_INSTALL)")
def test_real_install_full_run_writes_manifests_that_load(tmp_path):
	install = Path(RETAIL_POR)
	if not RETAIL_FRUA:
		pytest.skip("FRUA DOS folder not set (OPENUA_FRUA_DOS)")
	frua = Path(RETAIL_FRUA)
	# the LOAD_PIECES census is a repo-local data product; without it no manifest is written
	root = Path(__file__).resolve().parents[1]
	census_path = root / "data" / "work" / "por-loadpieces-census" / "retail" / "por_loadpieces.json"
	census = census_path if census_path.is_file() else None
	out = tmp_path / "data" / "wallset"
	doc = m.run(install, frua, out, census)
	assert doc["playable"] is False and doc["status"] == m.STATUS
	for rel in doc["manifests"]:
		pt.load_manifest(out / rel)
	assert (out / "por-wallset-match.md").read_text(encoding="utf-8").startswith("# Pool of Radiance")


@pytest.mark.skipif(not RETAIL_FRUA, reason="FRUA DOS folder not set (OPENUA_FRUA_DOS)")
def test_real_designs_name_exactly_the_evidenced_wall_ids():
	# The evidence behind DESIGN_ART_IDS: every HDR[4..6] value in the shipped HEIRS and TUTORIAL
	# designs. Overland areas carry 255 (no wall set).
	seen = set()
	for d in ("HEIRS.DSN", "TUTORIAL.DSN"):
		for f in sorted((Path(RETAIL_FRUA) / d).glob("GEO*.DAT")):
			seen |= set(Geo.parse(f.read_bytes()).hdr[4:7])
	assert seen - {255} == set(m.DESIGN_ART_IDS)
	assert 255 in seen


@pytest.mark.skipif(not (RETAIL_POR and RETAIL_FRUA), reason="needs OPENUA_POR_INSTALL and OPENUA_FRUA_DOS")
def test_real_choose_run_writes_art_sets_manifests_that_load(tmp_path):
	root = Path(__file__).resolve().parents[1]
	census_path = root / "data" / "work" / "por-loadpieces-census" / "retail" / "por_loadpieces.json"
	if not census_path.is_file():
		pytest.skip("LOAD_PIECES census not present (data/work/por-loadpieces-census)")
	out = tmp_path / "data" / "wallset-sets"
	doc = m.run(Path(RETAIL_POR), Path(RETAIL_FRUA), out, census_path, choose_sets=True)
	assert doc["art_set_search"]["allowed"] == list(m.DESIGN_ART_IDS)
	assert doc["manifests"]
	for rel in doc["manifests"]:
		loaded = pt.load_manifest(out / rel)
		assert len(set(loaded["art_sets"])) == 3
		assert set(loaded["art_sets"]) <= set(m.DESIGN_ART_IDS)
		assert all(1 <= n <= 15 for n in loaded["wall_bindings"].values())
	for a, e in doc["areas"].items():
		if "art_choice" in e:
			assert e["art_choice"]["gain_milli"] >= 0, a
