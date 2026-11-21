"""Tests for tools/por_background_model.py (observation only, playable: false).

The public tests use synthetic tables and synthetic survey dicts only, written to pytest's
tmp_path. Outputs are written only under a folder named "data" inside tmp_path. The last
test reads the retail install and the captured survey folders; it is skipped when either is
absent, and it writes only under tmp_path.
"""
import hashlib
import json
from pathlib import Path

import pytest

import por_background_model as pbm
import por_render_view as prv

REPO = Path(__file__).resolve().parent.parent
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
REAL_SURVEYS = REPO / "data" / "work" / "por-survey"


# ---- helpers (test-only) -------------------------------------------------------

def snapshot(folder: Path):
	"""Relative path -> sha256 of every file under folder (empty dict if absent)."""
	if not folder.exists():
		return {}
	out = {}
	for p in sorted(folder.rglob("*")):
		if p.is_file():
			out[str(p.relative_to(folder))] = hashlib.sha256(p.read_bytes()).hexdigest()
	return out


def flip(table, positions):
	"""A copy of the table with the listed (row, col) pixels changed by +1 mod 16."""
	out = [list(r) for r in table]
	for r, c in positions:
		out[r][c] = (out[r][c] + 1) % 16
	return out


def fake_survey(name, area, sky, views=60):
	"""A survey dict with the keys build_report and render_markdown read."""
	return {"survey": name, "area": area, "wd_sets": {"1": 1, "2": 3, "3": 5}, "wd_spill": False,
	        "geo_block": "GEO%d.DAX/1" % area, "geo_header_hex": "0004", "views": views,
	        "run_exact_views": views, "learned_exact_views": views, "model_exact_views": views,
	        "learned_rows": [], "best_sky": {"sky": sky, "differing_pixels": 0, "ties": [sky],
	                                         "per_sky": {}},
	        "model_differing_pixels": 0, "model_equals_learned": True}


# ---- model shape and structure ---------------------------------------------------

def test_model_shape_is_11_rows_of_64():
	t = pbm.model_background(11)
	assert len(t) == pbm.CELLS == 11
	assert all(len(row) == 64 for row in t)


def test_model_values_are_ega_indices():
	for sky in range(16):
		t = pbm.model_background(sky, 9, 12, 1)
		assert all(0 <= p <= 15 and isinstance(p, int) for row in t for p in row)


def test_model_rows_0_to_4_are_flat_sky():
	t = pbm.model_background(11)
	for r in range(5):
		assert t[r] == [11] * 64


def test_model_row5_stripe_layout_per_hypothesis():
	t = pbm.model_background(11)
	stripe = t[5]
	assert stripe[0:24] == [11] * 24          # pixel rows 0-2: sky
	assert stripe[24:32] == [15] * 8          # pixel row 3: horizon line
	assert stripe[32:48] == [7] * 16          # pixel rows 4-5: band
	assert stripe[48:64] == [6] * 16          # pixel rows 6-7: floor


def test_model_rows_6_to_10_are_flat_floor():
	t = pbm.model_background(11)
	for r in range(6, 11):
		assert t[r] == [6] * 64


def test_model_default_parameters_are_the_observed_constants():
	assert pbm.model_background(11) == pbm.model_background(11, 15, 7, 6)
	assert (pbm.DEFAULT_HORIZON, pbm.DEFAULT_BAND, pbm.DEFAULT_FLOOR) == (15, 7, 6)


def test_model_follows_the_planted_parameters():
	t = pbm.model_background(3, 9, 12, 1)
	assert t[0] == [3] * 64 and t[4] == [3] * 64
	assert t[5][0:24] == [3] * 24 and t[5][24:32] == [9] * 8
	assert t[5][32:48] == [12] * 16 and t[5][48:64] == [1] * 16
	assert t[6] == [1] * 64 and t[10] == [1] * 64


def test_model_returns_fresh_lists():
	a = pbm.model_background(11)
	a[0][0] = 0
	assert pbm.model_background(11)[0][0] == 11


def test_model_passes_the_renderer_shape_check():
	prv._check_background(pbm.model_background(15))


def test_hex_rows_render_one_digit_per_pixel():
	rows = pbm.hex_rows(pbm.model_background(11))
	assert rows[0] == "b" * 64
	assert rows[5] == "b" * 24 + "f" * 8 + "7" * 16 + "6" * 16
	assert rows[10] == "6" * 64


# ---- argument validation ---------------------------------------------------------

@pytest.mark.parametrize("sky", [-1, 16, 255])
def test_sky_out_of_range_is_refused(sky):
	with pytest.raises(ValueError):
		pbm.model_background(sky)


@pytest.mark.parametrize("kwargs", [{"horizon_line": 16}, {"band": -1}, {"floor": 99}])
def test_other_colours_out_of_range_are_refused(kwargs):
	with pytest.raises(ValueError):
		pbm.model_background(11, **kwargs)


@pytest.mark.parametrize("bad", [1.0, "11", None, True, False])
def test_non_integer_colours_are_refused(bad):
	with pytest.raises(ValueError):
		pbm.model_background(bad)
	with pytest.raises(ValueError):
		pbm.model_background(11, floor=bad)


def test_best_sky_rejects_a_table_of_the_wrong_shape():
	with pytest.raises(ValueError):
		pbm.best_sky([[11] * 64] * 10)
	with pytest.raises(ValueError):
		pbm.best_sky([[11] * 63] * 11)


# ---- best-sky search and differing-pixel count -----------------------------------

@pytest.mark.parametrize("planted", [0, 11, 15])
def test_best_sky_finds_the_planted_sky(planted):
	found = pbm.best_sky(pbm.model_background(planted))
	assert found["sky"] == planted
	assert found["differing_pixels"] == 0
	assert found["ties"] == [planted]


def test_best_sky_reports_three_flipped_pixels():
	learned = flip(pbm.model_background(7), [(2, 5), (9, 0), (5, 40)])
	found = pbm.best_sky(learned)
	assert found["sky"] == 7
	assert found["differing_pixels"] == 3
	assert found["per_sky"]["7"] == 3


def test_best_sky_per_sky_has_16_entries_and_the_minimum_is_the_best():
	learned = flip(pbm.model_background(4), [(0, 0)])
	found = pbm.best_sky(learned)
	assert sorted(int(k) for k in found["per_sky"]) == list(range(16))
	assert found["differing_pixels"] == min(found["per_sky"].values()) == 1


def test_best_sky_is_nonzero_when_the_stripe_band_differs():
	# Band colour 7 changed to 9 on one pixel row (8 pixels): no sky can remove it.
	learned = [list(r) for r in pbm.model_background(11)]
	for c in range(32, 40):
		learned[5][c] = 9
	found = pbm.best_sky(learned)
	assert found["sky"] == 11
	assert found["differing_pixels"] == 8


def test_differing_pixels_counts_exactly():
	a = pbm.model_background(11)
	assert pbm.differing_pixels(a, a) == 0
	assert pbm.differing_pixels(a, flip(a, [(0, 0), (10, 63), (5, 30)])) == 3


# ---- sky tabulation ---------------------------------------------------------------

def test_sky_by_area_tabulates_one_sky_per_area():
	surveys = [fake_survey("a", 1, 15), fake_survey("b", 2, 11), fake_survey("c", 2, 11)]
	assert pbm.sky_by_area(surveys) == {"1": [15], "2": [11]}


def test_sky_by_area_shows_disagreement_inside_an_area():
	surveys = [fake_survey("a", 2, 11), fake_survey("b", 2, 15)]
	assert pbm.sky_by_area(surveys) == {"2": [11, 15]}


# ---- output place and refusals ----------------------------------------------------

def test_check_out_accepts_a_path_under_a_data_folder(tmp_path):
	out = tmp_path / "data" / "work" / "bg"
	assert pbm.check_out(out, tmp_path / "install") == out.resolve()


def test_check_out_refuses_a_path_outside_any_data_folder(tmp_path):
	with pytest.raises(pbm.Refusal, match="parent folder named data"):
		pbm.check_out(tmp_path / "out", tmp_path / "install")


def test_check_out_refuses_a_path_inside_the_install(tmp_path):
	install = tmp_path / "data" / "install"
	with pytest.raises(pbm.Refusal, match="inside the install"):
		pbm.check_out(install / "bg", install)


def test_main_refuses_output_outside_data_and_writes_nothing(tmp_path, capsys):
	install = tmp_path / "data" / "POOLRAD"
	install.mkdir(parents=True)
	(install / "GAME.OVR").write_bytes(b"\x00" * 16)
	surveys = tmp_path / "data" / "surveys"
	surveys.mkdir()
	before = snapshot(install)
	rc = pbm.main(["--install", str(install), "--surveys", str(surveys), "--out", str(tmp_path / "out")])
	assert rc == 2
	assert "parent folder named data" in capsys.readouterr().err
	assert not (tmp_path / "out").exists()
	assert snapshot(install) == before


def test_main_refuses_missing_survey_folders_and_writes_nothing(tmp_path, capsys):
	install = tmp_path / "data" / "POOLRAD"
	install.mkdir(parents=True)
	surveys = tmp_path / "data" / "empty-surveys"
	surveys.mkdir()
	out = tmp_path / "data" / "bg"
	before = snapshot(install)
	rc = pbm.main(["--install", str(install), "--surveys", str(surveys), "--out", str(out)])
	assert rc == 2
	assert "survey folders missing" in capsys.readouterr().err
	assert not out.exists()
	assert snapshot(install) == before


def test_nothing_is_written_inside_the_install_when_output_is_there(tmp_path):
	install = tmp_path / "data" / "POOLRAD"
	install.mkdir(parents=True)
	(install / "WALLDEF1.DAX").write_bytes(b"\x01\x02")
	before = snapshot(install)
	rc = pbm.main(["--install", str(install), "--surveys", str(tmp_path), "--out", str(install / "bg")])
	assert rc == 2
	assert snapshot(install) == before
	assert not (install / "bg").exists()


# ---- plan and report -------------------------------------------------------------

def test_survey_plan_lists_ten_surveys_over_areas_1_to_8():
	assert len(pbm.SURVEYS) == 10
	assert {area for _f, area, _w, _s in pbm.SURVEYS} == set(range(1, 9))
	assert sum(1 for _f, area, _w, _s in pbm.SURVEYS if area == 2) == 3
	assert all(len(w) == 3 for _f, _a, w, _s in pbm.SURVEYS)
	assert [f for f, _a, _w, s in pbm.SURVEYS if s] == ["synth-area5-GEO5_4"]


def test_report_totals_and_schema_and_markdown_have_no_absolute_paths(tmp_path):
	surveys = [fake_survey("s1", 1, 15, views=60), fake_survey("s2", 2, 11, views=134)]
	rep = pbm.build_report(surveys)
	assert rep["schema"] == "openua.por-background-model" and rep["schema_version"] == 1
	assert rep["playable"] is False and rep["observation_only"] is True
	assert rep["totals"]["views"] == 194 and rep["totals"]["model_exact_views"] == 194
	assert rep["totals"]["surveys_model_equals_learned"] == 2
	assert rep["model"]["free_per_survey"] == ["sky"]
	md = pbm.render_markdown(rep)
	assert "OBSERVATION-ONLY HYPOTHESIS CHECK" in md
	assert str(tmp_path) not in md


def test_write_outputs_is_deterministic(tmp_path):
	rep = pbm.build_report([fake_survey("s1", 1, 15), fake_survey("s2", 2, 11)])
	out = tmp_path / "data" / "bg"
	paths = pbm.write_outputs(rep, out)
	first = [p.read_bytes() for p in paths]
	paths = pbm.write_outputs(rep, out)
	assert [p.name for p in paths] == [pbm.JSON_NAME, pbm.MD_NAME]
	assert [p.read_bytes() for p in paths] == first
	assert json.loads(first[0].decode("utf-8"))["schema"] == "openua.por-background-model"


# ---- real data (skipped when the install or the survey folders are absent) ----------

@pytest.mark.skipif(not REAL_INSTALL.is_dir() or not REAL_SURVEYS.is_dir(),
                    reason="retail install or data/work/por-survey absent")
def test_real_surveys_model_against_learned(tmp_path):
	names_before = sorted(p.name for p in REAL_INSTALL.iterdir())
	out = tmp_path / "data" / "bg"
	rc = pbm.main(["--install", str(REAL_INSTALL), "--surveys", str(REAL_SURVEYS), "--out", str(out)])
	assert rc == 0
	rep = json.loads((out / pbm.JSON_NAME).read_text(encoding="utf-8"))
	assert rep["totals"]["surveys"] == 10
	assert rep["totals"]["learned_exact_views"] == rep["totals"]["views"]
	for s in rep["surveys"]:
		assert s["run_exact_views"] == s["learned_exact_views"]
	assert sorted(p.name for p in REAL_INSTALL.iterdir()) == names_before
