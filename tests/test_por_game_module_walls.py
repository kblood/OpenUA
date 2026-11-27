"""Tests for tools/por_game_module.py --wall-manifests (T12.7b): the per-area wall manifests
applied to every block of their GEO through por_to_frua.load_manifest and build_area.

Synthetic installs (no retail data) for everything except the two retail tests, which run only
when OPENUA_POR_INSTALL names the Pool of Radiance folder and the manifests exist under data/work.
The synthetic cells put every wall slot 1..15 on the borders, with doors, so a mapping is visible
in the written bytes.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_game_module as gm  # noqa: E402
from dsn import ART_BLOCK  # noqa: E402
from geo import Geo  # noqa: E402
from test_por_map import geo_raw, make_dax  # noqa: E402

RETAIL_ENV = "OPENUA_POR_INSTALL"
REPO = Path(TESTS).resolve().parent
REAL_MANIFESTS = REPO / "data" / "work" / "por-wallset-match" / "manifests"
START = (15, 4, 6)


# ---- synthetic install -------------------------------------------------------

def _rich_cell(x, y):
	"""(N, E, S, W, descriptor), each wall (slot, door). Border walls carry slots 1..15 and doors
	0..2; interior cells are open, so the start cell (15,4) keeps an open north, south and west."""
	n = e = s = w = (0, 0)
	if y == 0:
		n = ((x % 15) + 1, 0)
	if x == 15:
		e = (((y + 2) % 15) + 1, 0)
	if y == 15:
		s = (((x + 5) % 15) + 1, 1 if x % 5 == 0 else 0)
	if x == 0 and y % 2 == 0:
		w = (2, 2)
	return n, e, s, w, 0


def make_wall_install(root: Path) -> Path:
	folder = root / "install" / "POOLRAD"
	folder.mkdir(parents=True)
	raw = geo_raw(_rich_cell)
	for g in range(1, gm.GEO_COUNT + 1):
		ids = [b for gg, b, _a in gm.MODULE_TABLE if gg == g]
		(folder / ("GEO%d.DAX" % g)).write_bytes(make_dax([(b, raw) for b in ids]))
	return folder


def out_dir(tmp_path: Path, name: str = "out") -> Path:
	return tmp_path / "data" / name


def write_manifests(folder: Path, docs: dict) -> Path:
	"""docs: {file name: JSON-able object}. Returns the folder."""
	folder.mkdir(parents=True, exist_ok=True)
	for name, doc in docs.items():
		(folder / name).write_text(json.dumps(doc), encoding="utf-8")
	return folder


M1 = {"wall_bindings": {"1": 3, "4": 15}}          # GEO1: slot 1 -> nibble 3, slot 4 -> 15
M2 = {"wall_bindings": {"2": 7, "9": 1}}           # GEO2


def sha(path: Path) -> str:
	return hashlib.sha256(path.read_bytes()).hexdigest()


def geo_path(out: Path, area: int) -> Path:
	return out / "PORGAME.DSN" / gm.geo_name(area)


def cells_of(path: Path):
	g = Geo.parse(path.read_bytes())
	return g, {(c, r): g.cell(c, r) for c in range(g.width) for r in range(g.height)}


# ---- default: option off ------------------------------------------------------

def test_default_run_has_no_wall_keys_or_section(tmp_path):
	inst = make_wall_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gm.generate(inst, out)
	assert ctx.get("wall") is None
	sidecar = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert "wall_manifests" not in sidecar
	assert sidecar["status"] == gm.STATUS
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8")
	assert "Wall manifests" not in text
	assert "automatic suggestion" not in text
	assert "none. This tool takes no wall or start override file" in text


def test_explicit_none_is_the_same_run_as_the_default(tmp_path):
	inst = make_wall_install(tmp_path)
	a, b = out_dir(tmp_path, "a"), out_dir(tmp_path, "b")
	gm.generate(inst, a)
	gm.generate(inst, b, wall_manifests=None)
	for rel in [("PORGAME.DSN", "GAME001.DAT"), ("PORGAME.DSN", gm.geo_name(5)), (gm.LOSS_NAME,),
				(gm.SIDECAR_NAME,)]:
		assert (a.joinpath(*rel)).read_bytes() == (b.joinpath(*rel)).read_bytes(), rel


# ---- refusals: named, nothing written ---------------------------------------

def _refused(tmp_path, manifests_dir: Path, msg_part: str, observed=False):
	inst = make_wall_install(tmp_path)
	out = out_dir(tmp_path)
	with pytest.raises(gm.Refusal) as exc:
		gm.generate(inst, out, wall_manifests=manifests_dir, observed_events=observed)
	assert msg_part in str(exc.value), str(exc.value)
	assert not out.exists(), "a refusal must write nothing"


def test_missing_manifest_folder_is_refused(tmp_path):
	_refused(tmp_path, tmp_path / "no-such-dir", "not a folder")


def test_folder_with_no_manifest_is_refused(tmp_path):
	d = write_manifests(tmp_path / "manifests", {})
	(d / "README.txt").write_text("nothing", encoding="utf-8")
	_refused(tmp_path, d, "holds no area-N.json manifest")


def test_malformed_json_is_refused_by_file_name(tmp_path):
	d = tmp_path / "manifests"
	d.mkdir()
	(d / "area-1.json").write_text("{not json", encoding="utf-8")
	_refused(tmp_path, d, "area-1.json is not JSON")


def test_manifest_that_is_not_an_object_is_refused(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-1.json": [1, 2]})
	_refused(tmp_path, d, "must be a JSON object")


def test_start_key_is_refused_even_when_valid(tmp_path):
	d = write_manifests(tmp_path / "manifests",
						{"area-1.json": {"start": [4, 4, 0], "wall_bindings": {"1": 3}}})
	_refused(tmp_path, d, "key 'start' is not allowed")


def test_manifest_without_wall_bindings_is_refused(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-1.json": {}})
	_refused(tmp_path, d, "wall_bindings is missing")


def test_wall_bindings_that_is_not_an_object_is_refused(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-1.json": {"wall_bindings": [3]}})
	_refused(tmp_path, d, "wall_bindings must be an object")


def test_nibble_out_of_range_is_refused_by_load_manifest(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-1.json": {"wall_bindings": {"1": 16}}})
	_refused(tmp_path, d, "texture nibble 1..15")


def test_slot_out_of_range_is_refused_by_load_manifest(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-1.json": {"wall_bindings": {"16": 3}}})
	_refused(tmp_path, d, "is not a PoR wall slot")


def test_manifest_for_a_non_geo_area_is_refused(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-9.json": M1})
	_refused(tmp_path, d, "not a manifest name")


def test_non_canonical_manifest_name_is_refused(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-01.json": M1})
	_refused(tmp_path, d, "not a manifest name")


def test_refusal_with_observed_events_writes_nothing_either(tmp_path):
	d = write_manifests(tmp_path / "manifests", {"area-1.json": {"start": [1, 1, 0]}})
	_refused(tmp_path, d, "key 'start' is not allowed", observed=True)


# ---- application -------------------------------------------------------------

def _two_runs(tmp_path, manifests: Path):
	inst = make_wall_install(tmp_path)
	nowall = out_dir(tmp_path, "nowall")
	walls = out_dir(tmp_path, "walls")
	gm.generate(inst, nowall)
	gm.generate(inst, walls, wall_manifests=manifests)
	return nowall, walls


def _expected_nibble(low_no_manifest: int, mapping: dict) -> int:
	return 0 if low_no_manifest == 0 else mapping.get(low_no_manifest, low_no_manifest)


def test_bindings_apply_to_every_block_of_the_geo(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1})
	nowall, walls = _two_runs(tmp_path, man)
	mapping = M1["wall_bindings"]
	mapping = {int(k): v for k, v in mapping.items()}
	for area in (5, 6, 7):                      # GEO1 blocks 18, 24, 31
		_g0, base = cells_of(geo_path(nowall, area))
		_g1, got = cells_of(geo_path(walls, area))
		changed = 0
		for key, cell in got.items():
			bcell = base[key]
			assert cell[4:] == bcell[4:], (area, key)           # special, zone/flags unchanged
			for d in range(4):
				low_w, low_n = cell[d] & 0x0F, bcell[d] & 0x0F
				assert low_w == _expected_nibble(low_n, mapping), (area, key, d)
				assert cell[d] & 0xF0 == bcell[d] & 0xF0, (area, key, d)
				changed += low_w != low_n
		assert changed > 0, "the manifest must change some wall in area %d" % area


def test_geo_without_a_manifest_keeps_the_identity_bytes(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1, "area-2.json": M2})
	nowall, walls = _two_runs(tmp_path, man)
	for area in range(16, 21):                  # GEO5: no manifest
		assert geo_path(walls, area).read_bytes() == geo_path(nowall, area).read_bytes(), area


def test_only_wall_bindings_are_written_and_missing_geos_are_listed(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1, "area-2.json": M2})
	out = out_dir(tmp_path)
	inst = make_wall_install(tmp_path)
	gm.generate(inst, out, wall_manifests=man)
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8")
	assert "no manifest for GEO 3, 4, 5, 6, 7, 8: identity mapping" in text
	side = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert side["wall_manifests"]["missing_geos"] == [3, 4, 5, 6, 7, 8]
	assert side["wall_manifests"]["areas"]["16"]["status"] == "identity (no manifest)"


def test_hdr_art_bytes_and_other_bytes_are_unchanged(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1, "area-2.json": M2})
	nowall, walls = _two_runs(tmp_path, man)
	for area in range(gm.MODULE_TABLE[0][2], gm.MODULE_TABLE[-1][2] + 1):
		g = Geo.parse(geo_path(walls, area).read_bytes())
		base = Geo.parse(geo_path(nowall, area).read_bytes())
		assert bytes(g.hdr[4:14]) == bytes(ART_BLOCK)
		assert g.hdr == base.hdr and g.encr == base.encr and g.strg == base.strg


def test_report_and_sidecar_record_path_sha_slots_and_label(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1})
	out = out_dir(tmp_path)
	gm.generate(make_wall_install(tmp_path), out, wall_manifests=man)
	side = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	w = side["wall_manifests"]
	assert w["label"] == "automatic suggestion, not visually verified"
	assert w["hypothesis"] is True
	g1 = w["geos"]["1"]
	assert g1["sha256"] == hashlib.sha256((man / "area-1.json").read_bytes()).hexdigest()
	assert g1["slots_mapped"] == 2 and g1["bindings"] == {"1": 3, "4": 15}
	assert g1["manifest"].endswith("area-1.json")
	a5 = w["areas"]["5"]
	assert a5["label"] == "automatic suggestion, not visually verified"
	assert a5["slots_mapped"] == 2
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8")
	assert g1["sha256"] in text
	assert "automatic suggestion, not visually verified" in text
	assert "hypothesis" in text
	assert "walls-mapped" in text and "walls-other-bytes" in text and "walls-art-sets" in text
	assert side["status"] == gm.STATUS + "; with wall manifests (automatic suggestion, not visually verified)"
	assert side["verdict"] == "pass"


def test_wall_outputs_are_path_free(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1, "area-2.json": M2})
	out = out_dir(tmp_path)
	gm.generate(make_wall_install(tmp_path), out, wall_manifests=man)
	for name in (gm.LOSS_NAME, gm.SIDECAR_NAME):
		text = (out / name).read_text(encoding="utf-8")
		assert str(tmp_path) not in text
		assert str(tmp_path).replace("\\", "/") not in text
	# a manifest folder outside the repository is named as such
	side = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert side["wall_manifests"]["dir"] == "(outside the repository)"


def test_two_runs_with_manifests_are_byte_identical(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1, "area-2.json": M2})
	inst = make_wall_install(tmp_path)
	a, b = out_dir(tmp_path, "a"), out_dir(tmp_path, "b")
	gm.generate(inst, a, wall_manifests=man)
	gm.generate(inst, b, wall_manifests=man)
	for p in sorted(a.rglob("*")):
		if p.is_file():
			rel = p.relative_to(a)
			assert (b / rel).read_bytes() == p.read_bytes(), rel


def test_cli_with_manifests_exits_0_and_prints_per_geo_lines(tmp_path, capsys):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1})
	rc = gm.main(["--install", str(make_wall_install(tmp_path)), "--out", str(out_dir(tmp_path)),
				  "--wall-manifests", str(man)])
	text = capsys.readouterr().out
	assert rc == 0
	assert "wall manifest: GEO1" in text and "2 slot(s) mapped" in text
	assert "wall manifest: GEO2 none; identity mapping" in text


def test_cli_refusal_exits_2_and_writes_nothing(tmp_path, capsys):
	rc = gm.main(["--install", str(make_wall_install(tmp_path)), "--out", str(out_dir(tmp_path)),
				  "--wall-manifests", str(tmp_path / "missing")])
	assert rc == 2
	assert "refused" in capsys.readouterr().err
	assert not out_dir(tmp_path).exists()


# ---- the checks catch a wrong written byte -----------------------------------

def _tamper(path: Path, col: int, row: int, fn) -> None:
	g = Geo.parse(path.read_bytes())
	o = g._cell_off(col, row)
	fn(g.map, o)
	path.write_bytes(g.build())


def _check_status(checks, cid, area):
	return [c["status"] for c in checks if c["id"] == cid and c["area"] == area]


def _tamper_setup(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": M1})
	inst = make_wall_install(tmp_path)
	out = out_dir(tmp_path)
	gm.generate(inst, out, wall_manifests=man)
	start = gm.DEFAULT_START
	rows = gm.decode_module(inst, start, {1: {1: 3, 4: 15}})
	nowall = gm.decode_module(inst, start, None)
	return out / "PORGAME.DSN", rows, nowall


def test_clean_written_walls_pass_every_wall_check(tmp_path):
	folder, rows, nowall = _tamper_setup(tmp_path)
	checks = gm.verify_walls(folder, rows, nowall)
	assert len(checks) == 3 * len(rows)
	assert all(c["status"] == gm.PASS for c in checks), [c for c in checks if c["status"] != gm.PASS]


def test_a_wrong_wall_nibble_fails_walls_mapped_for_that_area_only(tmp_path):
	folder, rows, nowall = _tamper_setup(tmp_path)
	path = folder / gm.geo_name(5)

	def flip(mp, o):
		mp[o + 0] ^= 0x01        # N side of cell (0,0): low nibble changes
	_tamper(path, 0, 0, flip)
	checks = gm.verify_walls(folder, rows, nowall)
	assert _check_status(checks, "walls-mapped", 5) == [gm.FAIL]
	assert _check_status(checks, "walls-mapped", 6) == [gm.PASS]
	assert _check_status(checks, "walls-art-sets", 5) == [gm.PASS]
	assert gm.tier_verdict(checks) == gm.FAIL


def test_a_changed_zone_flag_byte_fails_walls_other_bytes(tmp_path):
	folder, rows, nowall = _tamper_setup(tmp_path)
	path = folder / gm.geo_name(6)
	_tamper(path, 3, 3, lambda mp, o: mp.__setitem__(o + 5, mp[o + 5] ^ 0x04))
	checks = gm.verify_walls(folder, rows, nowall)
	assert _check_status(checks, "walls-other-bytes", 6) == [gm.FAIL]
	assert _check_status(checks, "walls-mapped", 6) == [gm.PASS]


def test_a_changed_art_set_byte_fails_walls_art_sets(tmp_path):
	folder, rows, nowall = _tamper_setup(tmp_path)
	path = folder / gm.geo_name(7)
	g = Geo.parse(path.read_bytes())
	g.hdr[4] = 9                              # group 0 must name set 5
	path.write_bytes(g.build())
	checks = gm.verify_walls(folder, rows, nowall)
	assert _check_status(checks, "walls-art-sets", 7) == [gm.FAIL]
	assert _check_status(checks, "walls-other-bytes", 7) == [gm.FAIL]


# ---- art_sets: the optional manifest key (T12.17) -----------------------------

ART = {"wall_bindings": {"1": 3, "4": 15}, "art_sets": [5, 12, 13]}


def test_art_sets_are_written_to_every_block_of_its_geo_and_nowhere_else(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": ART})
	nowall, walls = _two_runs(tmp_path, man)
	for area in (5, 6, 7):                                  # GEO1 blocks 18, 24, 31
		g = Geo.parse(geo_path(walls, area).read_bytes())
		assert bytes(g.hdr[4:7]) == bytes([5, 12, 13]), area
		assert bytes(g.hdr[7:14]) == bytes(ART_BLOCK[3:]), area
	for area in range(16, 21):                              # GEO5: no manifest
		assert geo_path(walls, area).read_bytes() == geo_path(nowall, area).read_bytes(), area


def test_art_sets_change_only_hdr_4_to_6_relative_to_the_same_bindings_without_it(tmp_path):
	man_a = write_manifests(tmp_path / "ma", {"area-1.json": ART})
	man_b = write_manifests(tmp_path / "mb", {"area-1.json": {"wall_bindings": ART["wall_bindings"]}})
	inst = make_wall_install(tmp_path)
	a, b = out_dir(tmp_path, "a"), out_dir(tmp_path, "b")
	gm.generate(inst, a, wall_manifests=man_a)
	gm.generate(inst, b, wall_manifests=man_b)
	for area in (5, 6, 7):
		ga = Geo.parse(geo_path(a, area).read_bytes())
		gb = Geo.parse(geo_path(b, area).read_bytes())
		assert ga.map == gb.map and ga.encr == gb.encr and ga.strg == gb.strg, area
		assert ga.hdr[:4] == gb.hdr[:4] and ga.hdr[7:] == gb.hdr[7:], area
		assert bytes(ga.hdr[4:7]) == bytes([5, 12, 13]) and bytes(gb.hdr[4:7]) == bytes(ART_BLOCK[:3])


@pytest.mark.parametrize("doc,msg", [
	({"art_sets": [5, 12, 13]}, "wall_bindings is missing"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 12]}, "must be [A, B, C]"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 12, 17]}, "every id must be a FRUA wall-set id"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 5, 1]}, "three different sets"),
	({"wall_bindings": {"1": 3}, "start": [3, 5, 2], "art_sets": [5, 12, 13]},
	 "is not allowed with --wall-manifests"),
])
def test_art_sets_manifest_problems_are_refused_by_file_name(tmp_path, doc, msg):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": doc})
	_refused(tmp_path, man, msg)


def test_report_and_sidecar_show_art_sets_only_when_a_manifest_has_them(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": ART, "area-2.json": M2})
	out = out_dir(tmp_path)
	gm.generate(make_wall_install(tmp_path), out, wall_manifests=man)
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8")
	assert "wall_bindings and art_sets, from --wall-manifests" in text
	assert "GEO1 art_sets (%s): HDR[4..6] = 5, 12, 13" % gm.WALL_LABEL in text
	side = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert side["wall_manifests"]["geos"]["1"]["art_sets"] == [5, 12, 13]
	assert "art_sets" not in side["wall_manifests"]["geos"]["2"]
	assert side["wall_manifests"]["areas"]["5"]["art_sets"] == [5, 12, 13]


def test_a_header_that_disagrees_with_the_manifest_fails_walls_art_sets(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": ART})
	inst = make_wall_install(tmp_path)
	out = out_dir(tmp_path)
	gm.generate(inst, out, wall_manifests=man)
	start = gm.DEFAULT_START
	rows = gm.decode_module(inst, start, {1: {1: 3, 4: 15}}, {1: (5, 12, 13)})
	nowall = gm.decode_module(inst, start, None)
	path = geo_path(out, 6)
	g = Geo.parse(path.read_bytes())
	g.hdr[5] = 8                                  # group 1 must name set 12
	path.write_bytes(g.build())
	checks = gm.verify_walls(out / "PORGAME.DSN", rows, nowall)
	assert _check_status(checks, "walls-art-sets", 6) == [gm.FAIL]
	assert _check_status(checks, "walls-art-sets", 5) == [gm.PASS]
	assert _check_status(checks, "walls-mapped", 6) == [gm.PASS]


def test_clean_art_sets_run_passes_every_wall_check_and_is_byte_identical(tmp_path):
	man = write_manifests(tmp_path / "manifests", {"area-1.json": ART})
	inst = make_wall_install(tmp_path)
	a, b = out_dir(tmp_path, "a"), out_dir(tmp_path, "b")
	ctx = gm.generate(inst, a, wall_manifests=man)
	wall_checks = [c for c in ctx["checks"] if c["id"].startswith("walls-")]
	assert len(wall_checks) == 3 * len(ctx["rows"])
	assert all(c["status"] == gm.PASS for c in wall_checks), wall_checks
	gm.generate(inst, b, wall_manifests=man)
	assert sha(a / gm.SIDECAR_NAME) == sha(b / gm.SIDECAR_NAME)
	assert sha(geo_path(a, 5)) == sha(geo_path(b, 5))


# ---- real data (skipped unless OPENUA_POR_INSTALL is set and the manifests exist) ----

requires_retail_walls = pytest.mark.skipif(
	not (os.environ.get(RETAIL_ENV) and REAL_MANIFESTS.is_dir()),
	reason="set %s to the Pool of Radiance folder and run tools/por_wallset_match.py so that "
		   "data/work/por-wallset-match/manifests exists" % RETAIL_ENV)


@requires_retail_walls
def test_retail_walls_run_passes_every_wall_check(tmp_path):
	install = Path(os.environ[RETAIL_ENV])
	out = out_dir(tmp_path)
	ctx = gm.generate(install, out, wall_manifests=REAL_MANIFESTS)
	assert ctx["verdict"] == gm.PASS
	wall_checks = [c for c in ctx["checks"] if c["id"].startswith("walls-")]
	assert len(wall_checks) == 3 * len(gm.MODULE_TABLE)
	assert all(c["status"] == gm.PASS for c in wall_checks)
	side = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert side["wall_manifests"]["missing_geos"] == [5, 7]
	assert side["playable"] is False and side["tier_c"] == "not-run"
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8")
	assert str(install) not in text


@requires_retail_walls
def test_retail_walls_with_observed_events_pass(tmp_path):
	if not (gm.poe.DEFAULT_TABLE.is_file() and gm.poe1.DEFAULT_TABLE.is_file()):
		pytest.skip("observed-text tables are not on disk")
	install = Path(os.environ[RETAIL_ENV])
	out = out_dir(tmp_path)
	ctx = gm.generate(install, out, observed_events=True, wall_manifests=REAL_MANIFESTS)
	assert ctx["verdict"] == gm.PASS
	assert any(c["id"].startswith("obs-") for c in ctx["checks"])
	assert all(c["status"] == gm.PASS for c in ctx["checks"] if c["id"].startswith("walls-"))
