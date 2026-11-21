"""Tests for tools/por_background_source.py (observation only, playable: false).

Every public test uses synthetic data written to pytest's tmp_path: a fake 8X8D tile bank,
a fake WALLDEF block, a fake GAME.OVR, fake RAM and VGA dumps, and the renderer's own
synthetic survey. Outputs are written only under a folder named "data" inside tmp_path.
The optional last test reads the retail install and the captured survey folders; it is
skipped when they are absent, and it writes nothing.
"""
import hashlib
import json
import random
from pathlib import Path

import pytest

import test_por_view_tiles as tpv      # helpers: tile_block, dax_bytes, literal_rle
import test_por_view_predict as tpp    # helpers: build_install
import test_por_render_view as tpr     # helpers: dense_geo_cells
import por_background_source as pbs
import por_h2_orphans as h2o
import por_view_tiles as pvt

REPO = Path(__file__).resolve().parent.parent
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
REAL_SURVEYS = [REPO / f for _, f, _, _ in pbs.DEFAULT_SURVEYS]


# ---- synthetic helpers (test-only) --------------------------------------------

def rnd_packed(rng: random.Random) -> bytes:
	return bytes(rng.randrange(256) for _ in range(pbs.PACKED))


def flip(packed: bytes, positions) -> bytes:
	"""Change the listed pixels (row-major indices) by +1 mod 16."""
	px = h2o.unpack_cell(packed)
	for i in positions:
		px[i] = (px[i] + 1) % 16
	return pvt.pack_cell(px)


def noise(rng: random.Random, n: int) -> bytearray:
	return bytearray(rng.randrange(256) for _ in range(n))


def snapshot(folder: Path) -> list:
	out = []
	for p in sorted(folder.rglob("*")):
		if p.is_file():
			out.append((str(p.relative_to(folder)), hashlib.sha256(p.read_bytes()).hexdigest()))
	return out


# ---- pixel forms and primitives ------------------------------------------------

def test_forms_are_packed_swapped_and_one_byte_per_pixel():
	rng = random.Random(1)
	px = [rng.randrange(16) for _ in range(64)]
	packed = pvt.pack_cell(px)
	forms = pbs.forms_of(packed)
	assert set(forms) == {"packed-4bpp", "packed-4bpp-low-nibble-first", "one-byte-per-pixel"}
	assert len(forms["packed-4bpp"]) == 32
	assert len(forms["packed-4bpp-low-nibble-first"]) == 32
	assert forms["one-byte-per-pixel"] == bytes(px)
	assert pbs.swap_nibbles(forms["packed-4bpp-low-nibble-first"]) == packed


def test_nibble_table_counts_differing_pixels():
	assert pbs.NIB[(0x12 << 8) | 0x12] == 0
	assert pbs.NIB[(0x12 << 8) | 0x13] == 1      # low nibble differs
	assert pbs.NIB[(0x12 << 8) | 0x21] == 2      # both nibbles differ
	assert pbs.NIB[(0xF0 << 8) | 0x00] == 1


def test_nearest_matches_brute_force_on_random_data():
	rng = random.Random(7)
	data = bytes(rng.randrange(256) for _ in range(600))
	targets = [rnd_packed(rng) for _ in range(3)]
	# Plant near copies so that the threshold branch is exercised, not only the far ones.
	data = bytearray(data)
	data[100:132] = flip(targets[0], [0, 5, 60])
	data[300:332] = flip(targets[1], [1, 2, 3, 4, 5, 6, 7, 8, 9])
	res = pbs.nearest(((o, bytes(data[o:o + 32])) for o in range(len(data) - 31)), targets, 8)
	for k, t in enumerate(targets):
		px_t = h2o.unpack_cell(t)
		dists = []
		for o in range(len(data) - 31):
			px_w = h2o.unpack_cell(bytes(data[o:o + 32]))
			dists.append((sum(1 for a, b in zip(px_w, px_t) if a != b), o))
		best = min(d for d, _ in dists)
		within = sum(1 for d, _ in dists if d <= 8)
		assert res[k]["best"] == best
		assert res[k]["within"] == within


def test_nearest_reports_best_offset_and_within_list():
	rng = random.Random(3)
	target = rnd_packed(rng)
	data = noise(rng, 400)
	data[200:232] = flip(target, [10, 20, 30])
	res = pbs.nearest(((o, bytes(data[o:o + 32])) for o in range(len(data) - 31)), [target], 8)[0]
	assert res["best"] == 3
	assert res["best_ref"] == 200
	assert res["within"] >= 1
	assert (3, 200) in res["within_refs"]


def test_planted_packed_cell_is_exact_at_its_offset():
	rng = random.Random(11)
	target = rnd_packed(rng)
	data = noise(rng, 4000)
	data[1001:1033] = target
	rec = pbs.scan_buffer(bytes(data), [target], 8)[0]
	ex = rec["exact"]["packed-4bpp"]
	assert ex["count"] == 1
	assert ex["offsets"] == [1001]
	assert rec["near"]["best"] == 0
	assert rec["near"]["best_offset"] == 1001


def test_planted_low_nibble_form_is_found_in_its_own_form():
	rng = random.Random(12)
	target = rnd_packed(rng)
	data = noise(rng, 2000)
	data[700:732] = pbs.swap_nibbles(target)
	rec = pbs.scan_buffer(bytes(data), [target], 8, near=False)[0]
	assert rec["exact"]["packed-4bpp-low-nibble-first"]["offsets"] == [700]
	assert rec["exact"]["packed-4bpp"]["count"] == 0


def test_planted_one_byte_per_pixel_form_is_found():
	rng = random.Random(13)
	target = rnd_packed(rng)
	data = noise(rng, 3000)
	data[1500:1564] = pbs.expand64(target)
	rec = pbs.scan_buffer(bytes(data), [target], 8, near=False)[0]
	assert rec["exact"]["one-byte-per-pixel"]["offsets"] == [1500]


def test_three_flipped_pixels_is_near_not_exact():
	rng = random.Random(21)
	target = rnd_packed(rng)
	data = noise(rng, 1000)
	data[500:532] = flip(target, [0, 17, 42])
	rec = pbs.scan_buffer(bytes(data), [target], 8)[0]
	assert rec["exact"]["packed-4bpp"]["count"] == 0
	assert rec["near"]["best"] == 3
	assert rec["near"]["best_offset"] == 500
	assert rec["near"]["within"] == 1
	assert rec["near"]["within_offsets"] == [[3, 500]]


def test_nine_flipped_pixels_is_outside_the_threshold():
	rng = random.Random(22)
	target = rnd_packed(rng)
	data = noise(rng, 1000)
	data[500:532] = flip(target, list(range(9)))
	rec = pbs.scan_buffer(bytes(data), [target], 8)[0]
	assert rec["exact"]["packed-4bpp"]["count"] == 0
	assert rec["near"]["within"] == 0
	assert rec["near"]["best"] == 9


def test_uniform_candidate_flat_and_horizon_like():
	assert pbs.uniform_candidate([15] * 64) == {"colour": 15, "distance": 0, "flat_tile_hits": None}
	# The learned area-1 horizon cell: 32 px of 15, 16 of 7, 16 of 6 (rows 0-3, 4-5, 6-7).
	horizon = [15] * 32 + [7] * 16 + [6] * 16
	assert pbs.uniform_candidate(horizon)["colour"] == 15
	assert pbs.uniform_candidate(horizon)["distance"] == 32
	assert pbs.uniform_candidate([0] * 64)["colour"] == 0


def test_flat_cell_is_marked_uninformative_outside_tiles():
	ram_only = [{"source": "ram", "name": "x.bin", "form": "packed-4bpp", "count": 9, "offsets": [1]}]
	assert pbs._status(ram_only, [], 8, True)["kind"] == "exact-uninformative-flat"
	assert pbs._status(ram_only, [], 8, False)["kind"] == "exact"
	with_tile = ram_only + [{"source": "tiles", "count": 1, "hits": []}]
	assert pbs._status(with_tile, [], 8, True)["kind"] == "exact"


def test_status_near_and_none_kinds():
	near = [{"source": "tiles", "best": 3, "within": 1}, {"source": "ram", "best": 30, "within": 0}]
	st = pbs._status([], near, 8, False)
	assert st["kind"] == "near"
	assert st["best_near"] == {"source": "tiles", "best": 3}
	far = [{"source": "tiles", "best": 32, "within": 0}]
	assert pbs._status([], far, 8, False)["kind"] == "none"


# ---- sources on synthetic installs ---------------------------------------------

def _tile_install(root: Path, target: bytes, rng: random.Random) -> Path:
	root.mkdir(parents=True, exist_ok=True)
	a, b, c = rnd_packed(rng), rnd_packed(rng), rnd_packed(rng)
	good = tpv.tile_block([a, target, b])
	bad_header = b"\x08\x00\x02\x00" + good[4:]           # width_div8 2: skipped, counted
	(root / "8X8D1.DAX").write_bytes(tpv.dax_bytes([
		(5, tpv.literal_rle(good), len(good)),
		(9, tpv.literal_rle(bad_header), len(bad_header)),
	]))
	other = tpv.tile_block([c])
	(root / "8X8D2.DAX").write_bytes(tpv.dax_bytes([(1, tpv.literal_rle(other), len(other))]))
	return root


def test_tile_source_exact_and_near_hits_name_file_block_tile(tmp_path):
	rng = random.Random(31)
	target = rnd_packed(rng)
	inst = _tile_install(tmp_path / "inst", target, rng)
	query_near = flip(target, [4, 13, 50])
	res = pbs.tile_source(inst, [target, query_near], 8)
	assert res["exact"][0]["count"] == 1
	assert res["exact"][0]["hits"] == [{"file": "8X8D1.DAX", "block": 5, "tile": 1}]
	assert res["exact"][1]["count"] == 0
	assert res["near"][1]["best"] == 3
	assert res["near"][1]["best_hits"] == [{"file": "8X8D1.DAX", "block": 5, "tile": 1}]
	assert res["summary"]["blocks_skipped"] == 1
	assert res["summary"]["files"] == ["8X8D1.DAX", "8X8D2.DAX"]


def test_walldef_source_finds_pattern_in_a_non_tile_block(tmp_path):
	rng = random.Random(41)
	target = rnd_packed(rng)
	inst = tmp_path / "inst"
	inst.mkdir()
	raw = bytes(rng.randrange(256) for _ in range(40)) + target + bytes(rng.randrange(256) for _ in range(40))
	corrupt = b"\x80"                                       # repeat run with no value byte
	(inst / "WALLDEF1.DAX").write_bytes(tpv.dax_bytes([
		(7, tpv.literal_rle(raw), len(raw)),
		(8, corrupt, 17),
	]))
	res = pbs.walldef_source(inst, [target], 8)
	ex = res["exact"][0]["packed-4bpp"]
	assert ex["count"] == 1
	assert ex["hits"] == [{"file": "WALLDEF1.DAX", "block": 7, "toc_index": 0, "offset": 40}]
	assert res["near"][0]["best"] == 0
	assert res["near"][0]["best_at"] == {"file": "WALLDEF1.DAX", "block": 7, "offset": 40}
	assert res["summary"]["blocks_failed"] and res["summary"]["blocks_failed"][0]["block"] == 8


def test_exe_source_is_case_insensitive_and_reports_absent_files(tmp_path):
	rng = random.Random(51)
	target = rnd_packed(rng)
	inst = tmp_path / "inst"
	inst.mkdir()
	data = noise(rng, 8000)
	data[4096:4128] = target
	(inst / "Game.ovr").write_bytes(bytes(data))            # mixed case on disk
	out = pbs.exe_source(inst, [target], 8)
	assert out["GAME.OVR"]["present"] is True
	assert out["GAME.OVR"]["per_target"][0]["exact"]["packed-4bpp"]["offsets"] == [4096]
	assert out["START.EXE"] == {"present": False}


def test_vga_uniform_dump_is_uninformative(tmp_path):
	rng = random.Random(61)
	target = rnd_packed(rng)
	p = tmp_path / "vga-a0000-64k.bin"
	p.write_bytes(b"\xff" * 65536)
	rec = pbs.vga_source([p], [target])[0]
	assert rec["status"].startswith("uninformative")
	assert rec["per_target"] is None


def test_vga_non_uniform_dump_is_searched_exact_only(tmp_path):
	rng = random.Random(62)
	target = rnd_packed(rng)
	data = noise(rng, 65536)
	data[100:132] = target
	p = tmp_path / "vga.bin"
	p.write_bytes(bytes(data))
	rec = pbs.vga_source([p], [target])[0]
	assert rec["per_target"][0]["exact"]["packed-4bpp"]["offsets"] == [100]
	assert "near" not in rec["per_target"][0]


def test_ram_near_scan_is_limited_to_the_first_dumps(tmp_path):
	rng = random.Random(71)
	target = rnd_packed(rng)
	p1 = tmp_path / "a-ram-1mib.bin"
	p2 = tmp_path / "b-ram-1mib.bin"
	p1.write_bytes(bytes(noise(rng, 2000)))
	p2.write_bytes(bytes(noise(rng, 2000)))
	recs = pbs.dump_source([p1, p2], [target], 8, near_dumps=1)
	assert recs[0]["near_searched"] is True and "near" in recs[0]["per_target"][0]
	assert recs[1]["near_searched"] is False and "near" not in recs[1]["per_target"][0]


# ---- surveys, targets, arguments -----------------------------------------------

def test_survey_spec_parsing_and_refusals():
	label, folder, area, sets = pbs.parse_survey("area2=C:/x/y/explore1:2:2,4,none")
	assert label == "area2"
	assert folder == Path("C:/x/y/explore1")
	assert area == 2
	assert sets == {1: 2, 2: 4, 3: None}
	for bad in ("nolabel", "a=x:2:1,2", "a=x:two:1,2,3", "a=x:2:1,b,3"):
		with pytest.raises(pbs.Refusal):
			pbs.parse_survey(bad)


def test_build_targets_dedupes_identical_cells_across_surveys():
	px = [6] * 64
	hexs = "".join("%x" % p for p in px)
	packed = pvt.pack_cell(px).hex()
	row = {"packed_hex": packed, "pixels_hex": hexs, "pixels": px, "colours": [6], "flat": True,
	       "share": 1.0, "count": 3, "candidates": 3, "note": "", "row": 6}
	empty = {"packed_hex": None, "pixels_hex": "", "pixels": [0] * 64, "colours": [0], "flat": True,
	         "share": None, "count": 0, "candidates": 0, "note": "none", "row": 7}
	surveys = [{"label": "a", "area": 2, "rows": [row, empty]},
	           {"label": "b", "area": 8, "rows": [dict(row, row=10)]}]
	targets = pbs.build_targets(surveys)
	assert len(targets) == 1
	assert targets[0]["id"] == "T1"
	assert [u["survey"] for u in targets[0]["uses"]] == ["a", "b"]


def test_check_out_requires_a_data_parent(tmp_path):
	inst = tmp_path / "data" / "POOLRAD"
	inst.mkdir(parents=True)
	with pytest.raises(pbs.Refusal):
		pbs.check_out(tmp_path / "out", inst)
	assert pbs.check_out(tmp_path / "data" / "out", inst).name == "out"


def test_check_out_refuses_inside_the_install(tmp_path):
	inst = tmp_path / "data" / "POOLRAD"
	inst.mkdir(parents=True)
	with pytest.raises(pbs.Refusal, match="install"):
		pbs.check_out(inst / "data" / "x", inst)


def test_main_refuses_output_outside_data_and_writes_nothing(tmp_path, capsys):
	rng = random.Random(81)
	target = rnd_packed(rng)
	inst = _tile_install(tmp_path / "data" / "POOLRAD", target, rng)
	ram = tmp_path / "data" / "ram.bin"
	ram.write_bytes(bytes(noise(rng, 500)))
	vga = tmp_path / "data" / "vga.bin"
	vga.write_bytes(bytes(noise(rng, 500)))
	out = tmp_path / "out"
	rc = pbs.main(["--install", str(inst), "--out", str(out), "--ram", str(ram), "--vga", str(vga),
	               "--survey", "x=%s:2:2,4,1" % (tmp_path / "missing")])
	assert rc == 2
	assert "data" in capsys.readouterr().err
	assert not out.exists()


def test_main_refuses_a_missing_dump(tmp_path, capsys):
	rng = random.Random(82)
	inst = _tile_install(tmp_path / "data" / "POOLRAD", rnd_packed(rng), rng)
	rc = pbs.main(["--install", str(inst), "--out", str(tmp_path / "data" / "out"),
	               "--ram", str(tmp_path / "data" / "nope.bin"), "--vga", str(tmp_path / "data" / "nope2.bin")])
	assert rc == 2
	assert "not found" in capsys.readouterr().err


def test_end_to_end_synthetic_run_is_deterministic_and_leaves_install_untouched(tmp_path, capsys):
	data = tmp_path / "data"
	install, geo_bytes, _ = tpp.build_install(data / "POOLRAD", tpr.dense_geo_cells())
	sha = hashlib.sha256(geo_bytes[2:]).hexdigest()
	views = []
	for seq, (x, y, f) in enumerate(((7, 7, 0), (4, 9, 2), (10, 3, 4), (6, 6, 6)), 1):
		raw = bytes((seq * 31 + i) % 16 for i in range(88 * 88))
		views.append((seq, x, y, f, raw))
	explore = tpp.explore_dir(tmp_path / "survey", views, geo_block=tpr.GEO_BLOCK, geo_sha=sha)
	rng = random.Random(91)
	ram = data / "ram-1mib.bin"
	ram.write_bytes(bytes(noise(rng, 65536)))
	vga = data / "vga-a0000-64k.bin"
	vga.write_bytes(b"\xff" * 65536)
	before = snapshot(install)
	out = data / "out"
	argv = ["--install", str(install), "--out", str(out), "--survey", "syn=%s:2:2,4,1" % explore,
	        "--ram", str(ram), "--vga", str(vga)]
	assert pbs.main(argv) == 0
	js = (out / "background-source.json").read_text(encoding="utf-8")
	md = (out / "background-source.md").read_text(encoding="utf-8")
	rep = json.loads(js)
	assert rep["schema"] == "openua.por-background-source"
	assert rep["schema_version"] == 1
	assert rep["playable"] is False
	assert rep["binds_wall_slot"] is False
	assert rep["sources"]["vga"][0]["status"].startswith("uninformative")
	assert str(tmp_path) not in js and str(install) not in js
	assert "OBSERVATION-ONLY" in md and "playable: false" in md
	first = (out / "background-source.json").read_bytes()
	assert pbs.main(argv) == 0
	assert (out / "background-source.json").read_bytes() == first
	assert snapshot(install) == before                      # nothing written into the install
	assert "wrote background-source.json" in capsys.readouterr().out


def test_markdown_claims_no_source_for_an_unmatched_cell(tmp_path):
	rng = random.Random(101)
	target = rnd_packed(rng)
	res = {
		"surveys": [{"label": "a", "survey": "a", "area": 2, "geo_block": "GEO2.DAX/20", "views": 1,
		             "wd_sets": {"1": 2, "2": 4, "3": 1}, "rows": []}],
		"targets": [],
		"sources": {"tiles": {"files": [], "files_failed": [], "blocks_indexed": 0, "tiles_indexed": 0,
		                      "blocks_skipped": 0, "distinct_tiles": 0},
		            "walldef": {"files": [], "blocks_decoded": 0, "blocks_total": 0, "blocks_failed": []},
		            "exe": {"GAME.OVR": {"present": False}, "START.EXE": {"present": False}},
		            "ram": [], "vga": [], "palette_files": []},
	}
	t = {"id": "T1", "packed_hex": target.hex(), "pixels_hex": "0" * 64, "colours": [0], "flat": True,
	     "uses": [{"survey": "a", "area": 2, "row": 0, "share": 1.0, "count": 1, "positions": "x=0..10, y=0"}],
	     "uniform": {"colour": 0, "distance": 0, "flat_tile_hits": {"count": 0, "hits": []}},
	     "status": {"kind": "none", "best_near": None}, "caveat": pbs.FLAT_CAVEAT,
	     "exact": [], "near": []}
	res["targets"] = [t]
	rep = pbs.build_report(dict(res, targets=[t]), tmp_path / "data" / "POOLRAD", 8, [], [])
	md = pbs.render_markdown(rep)
	assert "EXACT: none" in md
	assert "Caveat:" in md
	assert rep["summary"]["none"] == 1


# ---- optional real-data observation -------------------------------------------

@pytest.mark.skipif(not REAL_INSTALL.is_dir() or not all(p.is_dir() for p in REAL_SURVEYS),
                    reason="retail install or the captured survey folders are absent")
def test_real_install_flat_cell_is_a_tile_and_nothing_is_written():
	before = snapshot(REAL_INSTALL)
	ram, vga = pbs.default_dumps()
	res = pbs.analyse(REAL_INSTALL, pbs.default_surveys(), ram, vga, 8, 0)
	assert before == snapshot(REAL_INSTALL)
	six = [t for t in res["targets"] if t["pixels_hex"] == "6" * 64]
	assert len(six) == 1
	assert any(e["source"] == "tiles" for e in six[0]["exact"])
	assert six[0]["status"]["kind"] == "exact"
