"""P11: per-area design folders with the art-set manifest, and the header validator.

Synthetic tests need nothing. The real tests need OPENUA_POR_INSTALL (the PoR folder that holds POOLRAD)
and the recorded data under data/work (git-ignored); they skip when either is missing.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import geo  # noqa: E402
import gfx_build_module as gbm  # noqa: E402
import gfx_p11_area_designs as p11  # noqa: E402

POR = os.environ.get("OPENUA_POR_INSTALL", "")
needs_por = pytest.mark.skipif(not (POR and Path(POR, "POOLRAD").is_dir()),
                               reason="needs OPENUA_POR_INSTALL (folder holding POOLRAD)")
DATA = ROOT / "data" / "work"


def _scratch(tag: str) -> Path:
	p = DATA / "gfx-p11-test" / ("%s-%s" % (tag, uuid.uuid4().hex[:8]))
	return p


@pytest.fixture(scope="module")
def cfg():
	return p11.load_config(gbm.DEFAULT_CONFIG)


# --------------------------------------------------------------------------- config and manifest

def test_every_area_has_a_design_block_and_start(cfg):
	assert sorted(int(k) for k in cfg["areas"]) == [1, 2, 3, 4, 5, 6, 7, 8]
	for k, a in cfg["areas"].items():
		d = p11.design_of(a)
		assert 0 <= d["block"] <= 255
		x, y, f = d["start"]
		assert 0 <= x <= 15 and 0 <= y <= 15 and f in p11.FACINGS, k


def test_shipped_design_blocks_match_the_recorded_designs(cfg):
	blocks = {int(k): p11.design_of(a)["block"] for k, a in cfg["areas"].items()}
	assert blocks == {1: 18, 2: 20, 3: 14, 4: 21, 5: 4, 6: 1, 7: 17, 8: 16}


def test_design_is_written_at_a_start_area_of_five_or_more():
	assert [p11.frua_area_for(a) for a in range(1, 9)] == [5, 5, 5, 5, 5, 6, 7, 8]


def test_manifest_is_identity_with_the_swap_and_sets_14_15_16(cfg):
	m1 = p11.manifest_for(cfg["areas"]["1"])
	assert m1["art_sets"] == [14, 15, 16]
	assert m1["wall_bindings"] == {str(s): s for s in range(1, 16)}
	m2 = p11.manifest_for(cfg["areas"]["2"])
	assert m2["wall_bindings"]["11"] == 14 and m2["wall_bindings"]["14"] == 11
	assert all(m2["wall_bindings"][str(s)] == s for s in range(1, 16) if s not in (11, 14))


def test_manifest_refuses_a_bad_swap():
	with pytest.raises(p11.Refusal):
		p11.manifest_for({"swap": [[11, 11]]})
	with pytest.raises(p11.Refusal):
		p11.manifest_for({"swap": [[0, 3]]})


def test_design_refuses_a_bad_start_and_block():
	with pytest.raises(p11.Refusal):
		p11.design_of({"design": {"block": 18, "start": [16, 4, 4]}})
	with pytest.raises(p11.Refusal):
		p11.design_of({"design": {"block": 18, "start": [7, 4, 1]}})
	with pytest.raises(p11.Refusal):
		p11.design_of({"design": {"block": 256, "start": [7, 4, 4]}})
	with pytest.raises(p11.Refusal):
		p11.design_of({})


def test_test_entry_argument_is_checked():
	assert p11.parse_test_entry("2,0,6") == (2, 0, 6)
	for bad in ("2,0", "2,0,5", "16,0,2", "x,0,2", "2,0,2,1"):
		with pytest.raises(p11.Refusal):
			p11.parse_test_entry(bad)


# --------------------------------------------------------------------------- header validator (no install)

def _blank_geo_bytes(sets=(14, 15, 16)) -> bytes:
	g = geo.Geo.blank(16, 16)
	g.hdr[4:7] = bytes(sets)
	return g.build()


def test_header_validator_accepts_the_module_sets():
	m = {"art_sets": [14, 15, 16], "wall_bindings": {}}
	assert p11.header_problems(_blank_geo_bytes((14, 15, 16)), 5, m) == []


def test_header_validator_refuses_stock_sets():
	m = {"art_sets": [14, 15, 16], "wall_bindings": {}}
	probs = p11.header_problems(_blank_geo_bytes((5, 8, 1)), 5, m)
	assert probs and "HDR[4..6] = [5, 8, 1]" in probs[0]


def test_header_validator_refuses_a_manifest_mismatch():
	m = {"art_sets": [14, 15, 16], "wall_bindings": {}}
	probs = p11.header_problems(_blank_geo_bytes((14, 15, 16)), 5, dict(m, art_sets=[5, 8, 1]))
	assert any("differs from the manifest" in p for p in probs)


# --------------------------------------------------------------------------- TEST-ONLY entry

def test_test_entry_rewrites_only_the_entry_record_and_labels_the_folder(tmp_path):
	g = geo.Geo.blank(16, 16)
	g.hdr[4:7] = bytes((14, 15, 16))
	g.set_entry_point(0, row=8, col=8, facing=4)
	before = g.build()
	d = tmp_path / "POR5B4.DSN"
	d.mkdir()
	(d / "GEO005.DAT").write_bytes(before)
	res = p11.apply_test_entry(d, 5, (2, 0, 6), tmp_path)
	after = (d / "GEO005.DAT").read_bytes()
	assert res == {"entry": [2, 0, 6], "label": p11.TEST_LABEL}
	g2 = geo.Geo.parse(after)
	assert g2.entry_point(0) == (2, 0, 6)
	assert len(after) == len(before)
	diff = [i for i in range(len(before)) if before[i] != after[i]]
	assert diff and all(i < 300 for i in diff)          # only HDR bytes (the entry record), not the cells
	assert (tmp_path / p11.TEST_LABEL).read_text(encoding="utf-8").startswith("TEST-ONLY-DO-NOT-SHIP")


# --------------------------------------------------------------------------- real data

@needs_por
def test_area_3_design_matches_the_recorded_dos_design_geo(cfg):
	"""The T14j area-3 design (POR3B14, start 3,6 S, art sets 14..16, measured in DOS) is the reference:
	the regenerated GEO must be byte-identical. GAME001 differs only in its title string."""
	ref = DATA / "gfx-T14j" / "dos" / "area-3" / "design-a5" / "POR3B14.DSN"
	if not ref.is_dir():
		pytest.skip("recorded design not present")
	out = _scratch("a3")
	try:
		res = p11.build_area_design(Path(POR), 3, cfg["areas"]["3"], out)
		assert res["design"] == "POR3B14.DSN" and res["frua_area"] == 5
		d = out / "3" / "POR3B14.DSN"
		assert (d / "GEO005.DAT").read_bytes() == (ref / "GEO005.DAT").read_bytes()
		ga, gb = (d / "GAME001.DAT").read_bytes(), (ref / "GAME001.DAT").read_bytes()
		diffs = [i for i in range(388) if ga[i] != gb[i]]
		assert diffs and all(i < 32 for i in diffs)        # the 31-byte title string only
		rep = p11.check_design(d, Path(POR), 3, cfg["areas"]["3"], p11.manifest_for(cfg["areas"]["3"]))
		assert rep["problems"] == [] and rep["nibble_mismatches"] == 0 and rep["map_bytes_differ"] == 0
	finally:
		shutil.rmtree(out, ignore_errors=True)


@needs_por
def test_area_2_manifest_matches_the_walls_manifest_of_the_recorded_build(cfg):
	rec = DATA / "gfx-a3h" / "area2" / "cropped-r0" / "build" / "manifest.json"
	if not rec.is_file():
		pytest.skip("recorded walls manifest not present")
	assert json.loads(rec.read_text(encoding="utf-8")) == p11.manifest_for(cfg["areas"]["2"])


@needs_por
def test_every_area_validates_and_has_sets_14_15_16(cfg):
	out = _scratch("all")
	try:
		areas = [1, 2, 3, 4, 5, 6, 7, 8]
		for a in areas:
			p11.build_area_design(Path(POR), a, cfg["areas"][str(a)], out)
		val = p11.validate_dir(out, Path(POR), cfg, areas)
		assert val["ok"], [r for r in val["areas"] if r.get("problems")]
		for r in val["areas"]:
			assert r["art_sets"] == [14, 15, 16]
			assert r["start_area"] == p11.frua_area_for(r["area"])
			assert r["wall_edges_checked"] > 0 and r["nibble_mismatches"] == 0
	finally:
		shutil.rmtree(out, ignore_errors=True)


@needs_por
def test_validator_fails_on_a_stock_header(cfg):
	out = _scratch("bad")
	try:
		p11.build_area_design(Path(POR), 5, cfg["areas"]["5"], out)
		d = next((out / "5").glob("POR*.DSN"))
		gp = d / "GEO005.DAT"
		g = geo.Geo.parse(gp.read_bytes())
		g.hdr[4:7] = bytes((5, 8, 1))                     # the stock sets the P5 test designs carried
		gp.write_bytes(g.build())
		val = p11.validate_dir(out, Path(POR), cfg, [5])
		assert not val["ok"]
		assert any("HDR[4..6] = [5, 8, 1]" in p for p in val["areas"][0]["problems"])
	finally:
		shutil.rmtree(out, ignore_errors=True)


@needs_por
def test_build_area_design_refuses_a_non_empty_folder(cfg):
	out = _scratch("ne")
	try:
		(out / "5").mkdir(parents=True)
		(out / "5" / "x.txt").write_text("x", encoding="utf-8")
		with pytest.raises(p11.Refusal):
			p11.build_area_design(Path(POR), 5, cfg["areas"]["5"], out)
	finally:
		shutil.rmtree(out, ignore_errors=True)


@needs_por
def test_picture_variant_gets_manifest_sets_and_start(cfg):
	src = DATA / "gfx-p2" / "design" / "obs-pic" / "POR2B20.DSN"
	if not src.is_dir():
		pytest.skip("recorded picture variant not present")
	out = _scratch("pic")
	try:
		dst = out / "POR2B20.DSN"
		res = p11.finish_picture_variant(src, dst, Path(POR), 2, cfg["areas"]["2"])
		assert res["frua_area"] == 5 and res["start"] == [15, 4, 6]
		val = p11.check_design(dst, Path(POR), 2, cfg["areas"]["2"], p11.manifest_for(cfg["areas"]["2"]),
		                       walls_only=True)
		assert val["problems"] == [], val["problems"]
		assert val["art_sets"] == [14, 15, 16] and val["nibble_mismatches"] == 0
		assert (dst / "GEO005.DAT").is_file() and not (dst / "GEO002.DAT").exists()
	finally:
		shutil.rmtree(out, ignore_errors=True)
