"""G-ART P2: event pictures (tools/gfx_p2_event_pictures.py). Synthetic tests run everywhere; real tests
need the PoR and FRUA installs and the P2 run outputs under data/work (skipped when absent)."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import gfx_p2_event_pictures as p2  # noqa: E402
import gfx_pic_binding as gpb  # noqa: E402

POR = Path("G:/Games/Pool of Radiance")
FRUA = os.environ.get("OPENUA_FRUA_DOS", "G:/Games/Unlimited Adventures")
RUN = ROOT / "data/work/gfx-p2/run1"
DESIGN = ROOT / "data/work/gfx-p2/design"


def _pic(digest, file, block, shots, extra=()):
	ids = [[file + ".DAX", block, 1]] + [list(e) for e in extra]
	return {"digest": digest, "identities": ids, "shots": shots, "size": [88, 88]}


def _head(digest, shots):
	return {"digest": digest, "identities": [["HEAD2.DAX", 8, 1]], "shots": shots, "size": [88, 40]}


# ---- synthetic: choosing the picture of a value -------------------------------------------

def test_choose_picture_none_when_no_pictures():
	pv = p2.choose_picture({"plane2": 128, "status": "no-picture", "pictures": []})
	assert pv["status"] == "none" and pv["chosen"] is None


def test_choose_picture_single_pic_takes_lowest_archive_rank():
	e = {"plane2": 134, "status": "picture",
		 "pictures": [_pic("aa", "PIC8", 0, 4, extra=[("PIC2.DAX", 0, 9)])]}
	pv = p2.choose_picture(e)
	assert pv["status"] == "picture"
	assert (pv["chosen"]["archive"], pv["chosen"]["block"]) == ("PIC2", 0)


def test_choose_picture_conflict_takes_most_shots_and_keeps_others():
	e = {"plane2": 130, "status": "conflict",
		 "pictures": [_pic("b4", "PIC1", 4, 2), _pic("b2", "PIC1", 2, 13)]}
	pv = p2.choose_picture(e)
	assert pv["status"] == "conflict"
	assert (pv["chosen"]["archive"], pv["chosen"]["block"], pv["chosen"]["shots"]) == ("PIC1", 2, 13)
	assert [(a["archive"], a["block"]) for a in pv["alternatives"]] == [("PIC1", 4)]


def test_choose_picture_head_only_is_not_pic():
	pv = p2.choose_picture({"plane2": 131, "status": "picture", "pictures": [_head("h", 6)]})
	assert pv["status"] == "not-pic" and pv["chosen"] is None and len(pv["not_pic"]) == 1


# ---- synthetic: ids -------------------------------------------------------------------------

def _rows(*picks):
	return [{"kind": "text", "key": "K%d" % i, "slot": i, "value": 100 + i,
			 "pic": pv} for i, pv in enumerate(picks)]


def _chosen(digest, block=4):
	return {"status": "picture", "value": 0, "alternatives": [], "chosen":
			{"digest": digest, "archive": "PIC1", "block": block, "file": "PIC1.DAX",
			 "shots": 3, "identities": []}}


def test_allocate_puts_first_picture_on_235_and_distinct_pictures_apart():
	free = list(range(232, 240))
	rows = _rows(_chosen("d1"), _chosen("d1"), _chosen("d2", 6))
	alloc = p2.allocate(rows, free)
	assert alloc[("bound", "d1")] == 235
	assert alloc[("bound", "d2")] == 236
	assert len(set(alloc.values())) == len(alloc)


def test_allocate_alternative_gets_its_own_id_after_bound_ones():
	pv = _chosen("d1")
	pv["alternatives"] = [{"digest": "d9", "archive": "PIC1", "block": 4, "file": "PIC1.DAX", "shots": 2,
						   "identities": []}]
	pv["value"] = 130
	alloc = p2.allocate(_rows(pv), list(range(232, 240)))
	assert alloc[("alt", 130, "d9")] == 236


def test_allocate_refuses_when_no_id_is_left():
	rows = _rows(*[_chosen("d%d" % i, i + 1) for i in range(3)])
	with pytest.raises(p2.Refusal):
		p2.allocate(rows, [235, 236])


def test_stock_ids_are_never_free():
	stock = {232: "PICF", 235: "PICF"}
	free = [i for i in range(1, 240) if i not in stock]
	assert 232 not in free and 235 not in free
	assert sum(p2.band_counts(free).values()) == len(free)


def test_bindings_doc_is_valid_and_splits_text_and_encounter_keys():
	rows = [
		dict(_rows(_chosen("d1"))[0], key="SOME TEXT."),
		{"kind": "encounter", "key": "orc-129-11-0", "slot": 18, "value": 129, "pic": _chosen("d1")},
	]
	alloc = {("bound", "d1"): 235}
	doc = p2.bindings_doc(rows, alloc)
	assert doc["schema"] == "openua.pic-bindings" and doc["version"] == 1
	kinds = [sorted(k for k in b if k in ("text", "encounter", "event")) for b in doc["bindings"]]
	assert kinds == [["text"], ["encounter"]]
	assert all(b["pic"] == 235 for b in doc["bindings"])
	parsed = gpb.parse_doc(doc)
	assert len(parsed["bindings"]) == 2


def test_event_rows_skip_values_without_a_picture():
	match = {"values": [{"plane2": 128, "status": "no-picture", "pictures": []},
						{"plane2": 129, "status": "picture", "pictures": [_pic("d1", "PIC1", 4, 12)]}]}
	vals = p2.value_pictures(match)
	obs = {"events": [{"value": 128, "index": 1, "string": "A"},
					  {"value": 129, "index": 2, "string": "B", "por_cells": [[1, 2]], "frua_cells": [[2, 1]]}]}
	enc = {"encounters": []}
	rows = p2.event_rows(obs, enc, vals)
	assert [r["key"] for r in rows] == ["B"]


# ---- real data -----------------------------------------------------------------------------

real = pytest.mark.skipif(not (POR / "POOLRAD").is_dir(), reason="PoR install not present")
real_frua = pytest.mark.skipif(not (Path(FRUA) / "DISK2").is_dir(), reason="FRUA install not present")


@real_frua
def test_real_free_ids_per_band():
	stock = gpb.stock_pic_ids(Path(FRUA))
	free = p2.free_ids(stock)
	counts = p2.band_counts(free)
	assert len(free) == 84
	assert counts == {"A": 48, "B": 28, "C": 0, "D": 0, "E": 0, "F": 8}


@real
def test_real_orc_picture_matches_the_a4h_observed_file():
	observed = ROOT / "data/work/gfx-t14q/PICF1235.TLB"
	if not observed.is_file():
		pytest.skip("A4h observed file not present")
	name, buf, meta = p2.gpd.build_for_block(p2.pool_dir(POR), "PIC1", 4, 235)
	assert name == "PICF1235.TLB"
	assert buf == observed.read_bytes()


@pytest.mark.skipif(not (RUN / "plan.json").is_file(), reason="P2 run not present")
def test_real_run_files_read_back_and_are_named_by_band():
	plan = json.loads((RUN / "plan.json").read_text(encoding="utf-8"))
	assert plan["schema"] == "openua.gfx-p2-event-pictures"
	assert len(plan["files"]) == 6
	for f in plan["files"]:
		data = (RUN / f["name"]).read_bytes()
		assert len(data) == f["bytes"] and p2._sha(data) == f["sha256"]
		assert f["name"] == p2.gpd.design_name(f["id"])
	bd = json.loads((RUN / "bindings.json").read_text(encoding="utf-8"))
	gpb.parse_doc(bd)
	assert len(bd["bindings"]) == 10


@pytest.mark.skipif(not (DESIGN / "obs-pic").is_dir(), reason="P2 dry run not present")
def test_real_dry_run_changes_only_picture_bytes_of_bound_events():
	def geo(sub):
		folder = [p for p in (DESIGN / sub).iterdir() if p.is_dir() and p.name.upper().endswith(".DSN")][0]
		return next(folder.glob("GEO*.DAT")).read_bytes()
	for a, b, want in (("obs-nopic", "obs-pic", {2, 3, 7, 10, 11, 13, 14, 17}),
					   ("enc-nopic", "enc-pic", {2, 3, 7, 10, 11, 13, 14, 17, 18, 19})):
		rep = p2.geo_byte_diff(geo(a), geo(b))
		assert rep["same_size"]
		assert rep["regions"] == {"hdr": 0, "map": 0, "encr": rep["regions"]["encr"], "strg": 0}
		assert set(int(k) for k in rep["events"]) == want
		assert all(v == [6, 7] for v in rep["events"].values())
