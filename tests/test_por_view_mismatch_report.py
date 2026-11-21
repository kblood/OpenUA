"""Tests for tools/por_view_mismatch_report.py (observation-only classifier of non-matching views).

Every fixture is synthetic: GEO, WALLDEF and 8X8D DAX containers, explore directories and
screenshots written to pytest's tmp_path. The learned background is replaced by a fixed table
(monkeypatch), so a survey whose views are rendered with that table matches exactly and any
planted pixel is a known mismatch. The one real-data test skips when the survey or the retail
install is absent. No process is spawned.
"""
import hashlib
import json
import struct
from pathlib import Path

import pytest

import test_por_view_predict as tpp  # helpers only
import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_mismatch_report as pvm

GEO_BLOCK = "GEO2.DAX/20"
WD = {1: 2, 2: 4, 3: 1}
VALS = [c for c in range(16) if c != prv.KEY]
POSES = [(7, 7, 0), (4, 9, 2), (10, 3, 4), (6, 6, 6), (8, 5, 2), (5, 8, 4)]
REAL_EXPLORE = Path(__file__).resolve().parents[1] / "data" / "work" / "por-survey" / "explore1"
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")


# ---- synthetic data (test-only) -----------------------------------------------

def dense_geo_cells():
	return {(x, y): {"N": 1 + (x + 2 * y) % 15, "E": 1 + (3 * x + y) % 15,
	                 "S": 1 + (x + 5 * y) % 15, "W": 1 + (2 * x + 3 * y) % 15}
	        for x in range(16) for y in range(16)}


def fixed_rows():
	"""Row cy is flat at VALS[cy]: the background the stubbed learner returns."""
	return [[VALS[cy % 15]] * prv.PIXELS for cy in range(prv.CELLS)]


@pytest.fixture
def fixed_background(monkeypatch):
	rows = fixed_rows()

	def learned(views, geo, tables, offmap=prv.OFFMAP, piece9=prv.PIECE9):
		return [{"row": r, "pixels": list(rows[r])} for r in range(prv.CELLS)]

	monkeypatch.setattr(prv, "learn_background", learned)
	return rows


def _install(root: Path):
	install, geo_bytes, _ = tpp.build_install(root, dense_geo_cells())
	return install, hashlib.sha256(geo_bytes[2:]).hexdigest()


def _write(path: Path, views, sha):
	"""views: list of (seq, x, y, facing, raw 88x88 bytes)."""
	return tpp.explore_dir(path, views, geo_block=GEO_BLOCK, geo_sha=sha)


def _survey(root: Path, install, sha, poses, name="survey"):
	"""An explore folder whose every view is the renderer's own exact frame for its pose."""
	path = root / name
	_write(path, [(i, x, y, f, bytes(prv.VIEW * prv.VIEW)) for i, (x, y, f) in enumerate(poses, 1)], sha)
	inp = prv.load_inputs(path, install, 2, WD, False)
	views = []
	for i, (x, y, f) in enumerate(poses, 1):
		frame = prv.render_view_detail(inp["geo"], x, y, f, inp["tables"], inp["banks"], fixed_rows())[0]
		views.append((i, x, y, f, bytes(v for row in frame for v in row)))
	_write(path, views, sha)
	return path, views


def _plant(raw: bytes, cx: int, cy: int, n: int) -> bytes:
	"""Change the first n pixels (row-major) of cell (cx, cy) so they differ from the original."""
	b = bytearray(raw)
	k = 0
	for r in range(prv.CELL):
		for c in range(prv.CELL):
			if k == n:
				return bytes(b)
			idx = (cy * prv.CELL + r) * prv.VIEW + cx * prv.CELL + c
			b[idx] = (b[idx] + 1) % 16
			k += 1
	return bytes(b)


def _with_raw(views, seq, fn):
	return [(s, x, y, f, fn(raw) if s == seq else raw) for s, x, y, f, raw in views]


def _run(explore, install, cross=None, out=None):
	rep, _ = pvm.run(explore, install, 2, WD, False, cross=cross)
	return rep


def _main(explore, install, out, extra=()):
	return pvm.main(["--install", str(install), "--explore", str(explore), "--area", "2",
	                 "--wd-sets", "2,4,1", "--out", str(out), *extra])


def _tree(root: Path):
	return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def _png_size(data: bytes):
	assert data[:8] == b"\x89PNG\r\n\x1a\n"
	return struct.unpack(">II", data[16:24])


def _screenshot(menu_ink: bool) -> bytes:
	"""A 640x400 pixel-doubled window (origin 8,51) of a 320x200 EGA frame; menu rows 192..199."""
	frame = [[0] * 320 for _ in range(200)]
	if menu_ink:
		for y in range(192, 200):
			for x in range(0, 320, 3):
				frame[y][x] = 15
	rgb = [bytes(prv.EGA_PALETTE[i]) for i in range(16)]
	width, height = 8 + 640, 51 + 400
	rows = []
	for sy in range(height):
		row = bytearray()
		for sx in range(width):
			idx = 0
			if 8 <= sx < 648 and 51 <= sy < 451:
				idx = frame[(sy - 51) // 2][(sx - 8) // 2]
			row += rgb[idx]
		rows.append(bytes(row))
	return prv.encode_png(width, height, rows)


# ---- option parsing and output location -------------------------------------------

def test_parse_wd_sets_reads_three_values_and_none():
	assert pvm.parse_wd_sets("2,4,1") == {1: 2, 2: 4, 3: 1}
	assert pvm.parse_wd_sets("2, none ,1") == {1: 2, 2: None, 3: 1}


@pytest.mark.parametrize("bad", ["2,4", "2,4,1,9", "a,b,c", ""])
def test_parse_wd_sets_refuses_bad_text(bad):
	with pytest.raises(pvm.Refusal):
		pvm.parse_wd_sets(bad)


def test_check_out_requires_a_data_ancestor(tmp_path):
	with pytest.raises(pvm.Refusal, match="data"):
		pvm.check_out(tmp_path / "out", tmp_path / "survey", tmp_path / "install")


def test_check_out_refuses_inside_survey_and_install(tmp_path):
	survey = tmp_path / "data" / "survey"
	install = tmp_path / "data" / "install"
	with pytest.raises(pvm.Refusal, match="survey"):
		pvm.check_out(survey / "out", survey, install)
	with pytest.raises(pvm.Refusal, match="install"):
		pvm.check_out(install / "out", survey, install)


def test_region_and_facing_labels():
	assert pvm.region_key(9, 7) == "x8-11 y4-7"
	assert pvm.region_key(0, 15) == "x0-3 y12-15"
	assert pvm.facing_key(4) == "S" and pvm.facing_key(0) == "N"


# ---- classification ---------------------------------------------------------------

def test_all_match_survey_yields_zero_records(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	path, _ = _survey(tmp_path, install, sha, POSES)
	rep = _run(path, install)
	assert rep["totals"]["views"] == len(POSES)
	assert rep["totals"]["exact_views"] == len(POSES)
	assert rep["totals"]["mismatch_views"] == 0
	assert rep["records"] == [] and rep["poses"] == [] and rep["cell_frequency"] == []


def test_all_match_cli_writes_json_and_md_but_no_png_dir(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	path, _ = _survey(tmp_path / "data", install, sha, POSES)
	out = tmp_path / "data" / "out"
	assert _main(path, install, out) == 0
	assert (out / "mismatch.json").is_file() and (out / "mismatch.md").is_file()
	assert not (out / "png").exists()


def test_one_planted_cell_flags_exactly_that_view(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	path = _write(tmp_path / "planted", _with_raw(views, 3, lambda r: _plant(r, 3, 4, 5)), sha)
	rep = _run(path, install)
	assert rep["totals"]["mismatch_views"] == 1
	rec = rep["records"][0]
	assert rec["seq"] == 3 and (rec["x"], rec["y"], rec["facing"]) == POSES[2]
	assert rec["cells"] == 1 and rec["pixels"] == 5
	assert rec["cell_detail"][0]["cell"] == [3, 4]


def test_two_cells_planted_in_one_view_count_both(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(views, 1, lambda r: _plant(_plant(r, 0, 0, 3), 10, 10, 2))
	rep = _run(_write(tmp_path / "two", mod, sha), install)
	rec = rep["records"][0]
	assert rec["cells"] == 2 and rec["pixels"] == 5
	assert sorted(d["cell"] for d in rec["cell_detail"]) == [[0, 0], [10, 10]]


def test_bbox_is_the_planted_pixel_rectangle(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	# 8 pixels fill row 0 of cell (2, 5): x 16..23, y 40
	rep = _run(_write(tmp_path / "bb", _with_raw(views, 2, lambda r: _plant(r, 2, 5, 8)), sha), install)
	assert rep["records"][0]["bbox"] == [16, 40, 23, 40]


def test_every_differing_pixel_lies_inside_the_bbox(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(views, 4, lambda r: _plant(_plant(r, 1, 1, 64), 9, 6, 3))
	rep = _run(_write(tmp_path / "bx", mod, sha), install)
	# cell (1, 1) is x 8..15, y 8..15 (all 64 pixels); cell (9, 6) starts at x 72, y 48 (3 pixels, row 0)
	assert rep["records"][0]["bbox"] == [8, 8, 74, 48]


def test_wholly_different_frame_is_labelled_non_map(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(views, 2, lambda r: bytes((b + 1) % 16 for b in r))
	rep = _run(_write(tmp_path / "nm", mod, sha), install)
	rec = rep["records"][0]
	assert rec["cells"] == prv.CELLS * prv.CELLS
	assert rec["screen"] == "non-map-screen?"
	assert rep["screens"]["non-map-screen?"] == 1


def test_a_few_differing_cells_is_map_screen(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	rep = _run(_write(tmp_path / "ms", _with_raw(views, 2, lambda r: _plant(r, 0, 0, 1)), sha), install)
	assert rep["records"][0]["screen"] == "map"


def test_menu_is_not_rechecked_without_screenshots(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	rep = _run(_write(tmp_path / "nr", _with_raw(views, 2, lambda r: _plant(r, 0, 0, 1)), sha), install)
	assert rep["records"][0]["menu"] == "not-rechecked"
	assert rep["inputs"]["menu_reference"] == "none"


def test_menu_state_comes_from_the_screenshots(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(_with_raw(views, 2, lambda r: _plant(r, 0, 0, 2)), 3, lambda r: _plant(r, 0, 0, 2))
	path = _write(tmp_path / "shots", mod, sha)
	shots = path / "shots"
	shots.mkdir()
	(shots / pvm.shot_name(7, 7, 0)).write_bytes(_screenshot(True))     # the start pose
	(shots / pvm.shot_name(4, 9, 2)).write_bytes(_screenshot(True))      # same menu ink as the start
	(shots / pvm.shot_name(10, 3, 4)).write_bytes(_screenshot(False))    # menu rows blank
	explore = json.loads((path / "explore.json").read_text(encoding="utf-8"))
	explore["start"] = {"x": 7, "y": 7, "facing": 0}
	(path / "explore.json").write_text(json.dumps(explore, sort_keys=True), encoding="utf-8")
	rep = _run(path, install)
	by_seq = {r["seq"]: r for r in rep["records"]}
	assert by_seq[2]["menu"] == "match" and by_seq[2]["screen"] == "map"
	assert by_seq[3]["menu"] == "differs" and by_seq[3]["screen"] == "non-map-screen"
	assert rep["menu_checks"]["differs"] == 1 and rep["menu_checks"]["match"] == 1


def test_cross_check_reports_exact_absent_and_mismatch(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	main_poses = [POSES[0], POSES[1], POSES[2]]
	_, views = _survey(tmp_path, install, sha, main_poses)
	mod = [(s, x, y, f, _plant(raw, 1, 1, 2)) for s, x, y, f, raw in views]
	main = _write(tmp_path / "main", mod, sha)
	# the cross survey exact at POSES[0], mismatching at POSES[2], never at POSES[1]
	cross, cviews = _survey(tmp_path, install, sha, [POSES[0], POSES[2]], name="cross")
	cross_mod = _with_raw(cviews, 2, lambda r: _plant(r, 1, 1, 1))
	_write(cross, cross_mod, sha)
	rep = _run(main, install, cross=cross)
	states = {r["seq"]: r["cross"] for r in rep["records"]}
	assert states == {1: "exact", 2: "pose-absent", 3: "mismatch"}
	assert rep["cross_checks"] == {"exact": 1, "mismatch": 1, "pose-absent": 1}
	assert rep["cross"] == "cross"


def test_cross_survey_on_another_block_is_refused(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	path, views = _survey(tmp_path, install, sha, POSES)
	other = tmp_path / "other"
	tpp.explore_dir(other, views, geo_block="GEO2.DAX/9", geo_sha=sha)
	with pytest.raises(pvg.Refusal):
		_run(path, install, cross=other)


# ---- frequency map, totals, tallies --------------------------------------------------

def test_frequency_map_counts_views_per_cell(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(_with_raw(_with_raw(views, 1, lambda r: _plant(r, 0, 0, 1)),
	                          2, lambda r: _plant(r, 0, 0, 1)), 3, lambda r: _plant(r, 2, 3, 1))
	rep = _run(_write(tmp_path / "freq", mod, sha), install)
	freq = {tuple(f["cell"]): f["views"] for f in rep["cell_frequency"]}
	assert freq == {(0, 0): 2, (2, 3): 1}
	assert rep["cell_frequency"][0] == {"cell": [0, 0], "views": 2}
	assert rep["cell_frequency_grid"][0][0] == 2 and rep["cell_frequency_grid"][3][2] == 1
	assert sum(sum(row) for row in rep["cell_frequency_grid"]) == 3


def test_classes_causes_and_records_add_up(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(_with_raw(views, 1, lambda r: _plant(_plant(r, 0, 0, 4), 5, 5, 9)),
	                4, lambda r: _plant(r, 7, 2, 64))
	rep = _run(_write(tmp_path / "sum", mod, sha), install)
	t = rep["totals"]
	assert sum(rep["classes"].values()) == t["mismatch_cells"] == 3
	assert sum(c["cells"] for c in rep["causes"]) == t["mismatch_cells"]
	assert sum(r["cells"] for r in rep["records"]) == t["mismatch_cells"]
	assert sum(r["pixels"] for r in rep["records"]) == t["differing_pixels"] == 4 + 9 + 64
	for r in rep["records"]:
		assert len(r["cell_detail"]) == r["cells"]
		assert sum(d["pixels"] for d in r["cell_detail"]) == r["pixels"]
		for d in r["cell_detail"]:
			assert d["class"] in prv.CLASSES and d["cause"].startswith(d["class"])


def test_facing_and_region_tallies_sum_to_the_views(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	mod = _with_raw(views, 2, lambda r: _plant(r, 0, 0, 1))
	rep = _run(_write(tmp_path / "tal", mod, sha), install)
	n = len(POSES)
	assert sum(v["exact"] + v["mismatch"] for v in rep["facing"].values()) == n
	assert sum(v["exact"] + v["mismatch"] for v in rep["regions"].values()) == n
	assert sum(v["mismatch"] for v in rep["facing"].values()) == 1


def test_menu_reference_is_none_without_a_start_pose(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	path, _ = _survey(tmp_path, install, sha, POSES)
	assert pvm.menu_reference(path) is None


# ---- PNG output --------------------------------------------------------------------

def test_side_by_side_png_is_three_panels_twice_scaled(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	path = _write(tmp_path / "png1", _with_raw(views, 1, lambda r: _plant(r, 0, 0, 1)), sha)
	out = tmp_path / "data" / "png1out"
	assert _main(path, install, out) == 0
	pngs = sorted((out / "png").iterdir())
	assert len(pngs) == 1
	assert _png_size(pngs[0].read_bytes()) == (3 * prv.VIEW * 2 + 2 * 8, prv.VIEW * 2)


def test_png_cap_is_forty(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	poses = [(x, y, f) for x in range(4, 10) for y in range(4, 10) for f in (0, 2, 4, 6)][:45]
	_, views = _survey(tmp_path, install, sha, poses)
	mod = [(s, x, y, f, _plant(raw, 0, 0, 1)) for s, x, y, f, raw in views]
	path = _write(tmp_path / "cap", mod, sha)
	out = tmp_path / "data" / "cap-out"
	assert _main(path, install, out) == 0
	rep = json.loads((out / "mismatch.json").read_text(encoding="utf-8"))
	assert rep["totals"]["mismatch_views"] == 45
	assert rep["totals"]["png_written"] == 40
	assert len(list((out / "png").glob("*.png"))) == 40
	assert sum(1 for r in rep["records"] if r["png"]) == 40


def test_stale_pngs_are_replaced_so_the_output_is_deterministic(tmp_path, fixed_background):
	install, sha = _install(tmp_path)
	_, views = _survey(tmp_path, install, sha, POSES)
	path = _write(tmp_path / "st", _with_raw(views, 1, lambda r: _plant(r, 0, 0, 1)), sha)
	out = tmp_path / "data" / "stale"
	(out / "png").mkdir(parents=True)
	(out / "png" / "old.png").write_bytes(b"x")
	assert _main(path, install, out) == 0
	assert [p.name for p in (out / "png").iterdir()] == ["seq001-x07y07f0.png"]


# ---- refusals and read-only behaviour ------------------------------------------------

def test_refuses_out_inside_the_survey(tmp_path, fixed_background):
	install, sha = _install(tmp_path / "root")
	survey, views = _survey(tmp_path / "data", install, sha, POSES, name="survey")
	before = _tree(survey)
	assert _main(survey, install, survey / "out") == 2
	assert _tree(survey) == before and not (survey / "out").exists()


def test_refuses_out_without_a_data_ancestor(tmp_path, fixed_background):
	install, sha = _install(tmp_path / "root")
	survey, _ = _survey(tmp_path / "root", install, sha, POSES)
	assert _main(survey, install, tmp_path / "out") == 2
	assert not (tmp_path / "out").exists()


def test_refuses_out_inside_the_install(tmp_path, fixed_background):
	root = tmp_path / "data"
	install, sha = _install(root)
	survey, _ = _survey(root, install, sha, POSES, name="survey")
	assert _main(survey, install, install / "out") == 2
	assert not (install / "out").exists()


def test_refuses_missing_explore_folder(tmp_path, fixed_background):
	install, _ = _install(tmp_path / "data")
	assert _main(tmp_path / "data" / "missing", install, tmp_path / "data" / "out") == 2


def test_refuses_bad_wd_sets_from_the_cli(tmp_path, fixed_background):
	install, sha = _install(tmp_path / "data")
	survey, _ = _survey(tmp_path / "data", install, sha, POSES)
	rc = pvm.main(["--install", str(install), "--explore", str(survey), "--area", "2",
	               "--wd-sets", "2,4", "--out", str(tmp_path / "data" / "out")])
	assert rc == 2


def test_survey_and_install_are_never_written(tmp_path, fixed_background):
	root = tmp_path / "data"
	install, sha = _install(root)
	_, views = _survey(root, install, sha, POSES, name="survey")
	survey = root / "survey"
	_write(survey, _with_raw(views, 2, lambda r: _plant(r, 0, 0, 1)), sha)
	before = (_tree(survey), _tree(install))
	assert _main(survey, install, root / "out") == 0
	assert (_tree(survey), _tree(install)) == before


def test_run_is_byte_identical_across_two_invocations(tmp_path, fixed_background):
	install, sha = _install(tmp_path / "data")
	_, views = _survey(tmp_path / "data", install, sha, POSES, name="survey")
	survey = tmp_path / "data" / "survey"
	_write(survey, _with_raw(views, 2, lambda r: _plant(r, 0, 0, 3)), sha)
	outs = []
	for name in ("a", "b"):
		out = tmp_path / "data" / name
		assert _main(survey, install, out) == 0
		outs.append((out / "mismatch.json").read_bytes() + (out / "mismatch.md").read_bytes())
	assert outs[0] == outs[1]
	assert str(tmp_path) not in outs[0].decode("utf-8")


# ---- real data (skipped when the survey or the retail install is absent) ------------

@pytest.mark.skipif(not (REAL_EXPLORE / "views.jsonl").is_file() or not REAL_INSTALL.is_dir(),
                    reason="needs data/work/por-survey/explore1 and the retail install")
def test_real_explore1_counts_add_up(tmp_path):
	out = tmp_path / "data" / "explore1-mismatch"
	rc = pvm.main(["--install", str(REAL_INSTALL), "--explore", str(REAL_EXPLORE), "--area", "2",
	               "--wd-sets", "2,4,1", "--out", str(out),
	               "--cross", str(REAL_EXPLORE.parent / "synth-a-GEO2_20")])
	assert rc == 0
	rep = json.loads((out / "mismatch.json").read_text(encoding="utf-8"))
	t = rep["totals"]
	assert t["exact_views"] + t["mismatch_views"] == t["views"] == 81
	assert len(rep["records"]) == t["mismatch_views"]
	assert t["png_written"] <= 40
