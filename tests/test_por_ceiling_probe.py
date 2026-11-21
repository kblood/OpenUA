"""Tests for tools/por_ceiling_probe.py (observation-only sky colour probe).

Every fixture is synthetic: a GEO2.DAX written to pytest's tmp_path with a planted per-cell
descriptor byte, explore directories with planted sky colours, and in-memory views. The one
real-data test reads data/work/por-survey/explore1 and the retail install and asserts structure
only; it skips when either is absent. No process is spawned and no survey folder is written.
"""
import hashlib
import json
import random
import struct
from collections import Counter
from pathlib import Path

import pytest

import test_por_view_predict as tpp  # helpers only
import por_background_model as pbm
import por_ceiling_probe as cp
import por_map as pm

GEO_BLOCK = "GEO2.DAX/20"
CYAN, WHITE, FLOOR = 11, 15, 6
REAL_SURVEYS = Path(__file__).resolve().parents[1] / "data" / "work" / "por-survey"
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
PLAN_ONE = (("syn-a", 2, (2, 4, 1), False),)

# Planted rule: the party cell's plane-2 descriptor byte is 128 exactly where the sky is white.
WHITE_CELLS = [(4, 4), (11, 7), (6, 12)]
CYAN_CELLS = [(2, 9), (9, 9), (13, 2), (14, 13), (7, 2), (1, 1), (10, 4), (3, 12), (12, 12)]
PLANE2 = {**{c: 128 for c in WHITE_CELLS}, **{c: 0 for c in CYAN_CELLS}}
POSES = [(x, y, f) for (x, y) in WHITE_CELLS + CYAN_CELLS for f in (0, 2, 4, 6)]


def planted_sky(x, y, f):
	return WHITE if (x, y) in WHITE_CELLS else CYAN


def flipped_sky(x, y, f):
	return CYAN if (x, y) in WHITE_CELLS else WHITE


# ---- synthetic data (test-only) ----------------------------------------------

def view_raw(sky: int, sky_rows: int = 40) -> bytes:
	"""88x88 original view: the sky colour in pixel rows 0..39, the floor colour below."""
	b = bytearray([FLOOR]) * (cp.VIEW * cp.VIEW)
	for i in range(sky_rows * cp.VIEW):
		b[i] = sky
	return bytes(b)


def geo_with_plane2(plane2) -> bytes:
	"""A 1026-byte Gen1 GEO block with the given plane-2 descriptor values; planes 0, 1, 3 are zero."""
	p2 = bytearray(256)
	for (x, y), v in plane2.items():
		p2[y * 16 + x] = v
	return struct.pack("<H", 1024) + bytes(256) + bytes(256) + bytes(p2) + bytes(256)


def make_install(root: Path, plane2):
	install, _geo, _wd = tpp.build_install(root, {})
	raw = geo_with_plane2(plane2)
	(install / "GEO2.DAX").write_bytes(tpp.make_dax([(20, raw)]))
	return install, raw


def write_survey(surveys: Path, folder: str, raw_geo: bytes, poses, sky_of):
	sha = hashlib.sha256(raw_geo[2:]).hexdigest()
	views = [(i, x, y, f, view_raw(sky_of(x, y, f))) for i, (x, y, f) in enumerate(poses, 1)]
	return tpp.explore_dir(surveys / folder, views, geo_block=GEO_BLOCK, geo_sha=sha)


def sky_dict(colour, row0=None):
	return {"colour": colour, "share": 1.0, "flat": colour == row0, "distinct": 1,
	        "row_distinct": [1] * 5, "row0": row0 if row0 is not None else colour}


def views_of(poses, sky_of):
	out = []
	for i, (x, y, f) in enumerate(poses, 1):
		c = sky_of(x, y, f)
		out.append({"x": x, "y": y, "facing": f, "seq": i, "sky": sky_dict(c)})
	return out


def labels_of(views):
	return [1 if v["sky"]["colour"] == WHITE else 0 for v in views]


def _tree(root: Path):
	return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


# ---- survey plan and sky colour of one view ----------------------------------------

def test_survey_plan_is_explore1_then_the_ten_background_surveys():
	folders = [p[0] for p in cp.SURVEY_PLAN]
	assert folders[0] == "explore1"
	assert folders[1:] == [s[0] for s in pbm.SURVEYS]
	assert len(folders) == 11
	assert cp.EXPLORE1 == ("explore1", 2, (2, 4, 1), False)


def test_sky_stats_colour_is_the_mode_of_the_top_five_rows():
	raw = bytearray(view_raw(CYAN))
	for i in range(100):
		raw[i] = 7                              # 100 pixels of colour 7 in the sky area
	assert cp.sky_stats(bytes(raw))["colour"] == CYAN
	for i in range(3000):
		raw[i] = 7                              # now colour 7 is the mode
	s = cp.sky_stats(bytes(raw))
	assert s["colour"] == 7
	assert s["share"] == round(3000 / cp.SKY_PIXELS, 6)


def test_sky_stats_cell_cutting_agrees_with_a_direct_count():
	rng = random.Random(5)
	raw = bytes(rng.randrange(16) for _ in range(cp.VIEW * cp.VIEW))
	direct = Counter(raw[i] for i in range(cp.SKY_PIXELS))
	want = min(direct, key=lambda c: (-direct[c], c))
	s = cp.sky_stats(raw)
	assert s["colour"] == want
	assert s["distinct"] == len(direct)
	assert s["share"] == round(direct[want] / cp.SKY_PIXELS, 6)
	for cy in range(cp.SKY_VIEW_ROWS):
		rows = set(raw[(cy * cp.CELL + r) * cp.VIEW + c] for r in range(cp.CELL) for c in range(cp.VIEW))
		assert s["row_distinct"][cy] == len(rows)


def test_flat_only_when_the_whole_sky_area_is_one_colour():
	assert cp.sky_stats(view_raw(CYAN))["flat"] is True
	raw = bytearray(view_raw(CYAN))
	raw[39 * cp.VIEW + 5] = 7                  # one pixel in the last sky pixel row
	s = cp.sky_stats(bytes(raw))
	assert s["flat"] is False and s["distinct"] == 2


def test_pixels_below_the_sky_area_do_not_change_the_colour():
	raw = bytearray(view_raw(CYAN))
	for i in range(40 * cp.VIEW, cp.VIEW * cp.VIEW):
		raw[i] = WHITE
	s = cp.sky_stats(bytes(raw))
	assert s["colour"] == CYAN and s["flat"] is True


def test_row0_is_the_top_pixel_row_colour_when_that_row_is_flat():
	raw = bytearray(view_raw(CYAN))
	for i in range(cp.VIEW):
		raw[i] = WHITE                         # top pixel row all white; the rest of the sky cyan
	s = cp.sky_stats(bytes(raw))
	assert s["row0"] == WHITE and s["colour"] == CYAN
	raw[3] = 7                                 # top row no longer one colour
	assert cp.sky_stats(bytes(raw))["row0"] is None


def test_label_of_selects_the_labelling():
	v = {"sky": sky_dict(CYAN, row0=WHITE)}
	assert cp.label_of(v, "mode") == CYAN
	assert cp.label_of(v, "row0") == WHITE
	v2 = {"sky": {"colour": CYAN, "row0": None}}
	assert cp.label_of(v2, "row0") is None


# ---- the lookup accuracy, the trivial-fit boundary and the controls ----------------

def test_lookup_split_counts_each_value_by_its_majority():
	values = [1, 1, 2, 2, 2, 3]
	labels = [1, 0, 1, 1, 0, 0]
	assert cp.lookup_split(cp.value_groups(values), cp.label_mask(labels)) == (2, 2)


def test_a_tie_predicts_cyan():
	assert cp.lookup_split(cp.value_groups([5, 5]), cp.label_mask([1, 0])) == (0, 1)


def test_block_shuffle_keeps_each_cell_block_and_the_size_classes():
	blocks = {(0, 0): [0, 1], (1, 0): [2, 3], (2, 0): [4], (3, 0): [5]}
	labels = [1, 1, 0, 0, 1, 0]
	moved = False
	for seed in range(20):
		new = cp.block_shuffle(labels, blocks, random.Random(seed))
		for size in (1, 2):
			keys = [k for k in blocks if len(blocks[k]) == size]
			old = sorted(tuple(labels[i] for i in blocks[k]) for k in keys)
			got = sorted(tuple(new[i] for i in blocks[k]) for k in keys)
			assert old == got
		moved = moved or new != labels
	assert moved


def test_search_ranks_the_planted_plane2_byte_first_with_accuracy_one():
	raw = geo_with_plane2(PLANE2)
	cells = pm.decode_gen1_geo(raw)
	views = views_of(POSES, planted_sky)
	s = cp.search(views, labels_of(views), raw, cells)
	top = s["top"][0]
	assert top["feature"] == "plane2:self"
	assert top["accuracy"] == 1.0 and top["correct"] == len(views)
	assert top["white_correct"] == 4 * len(WHITE_CELLS) and top["cyan_correct"] == 4 * len(CYAN_CELLS)
	assert "window@512:self" in top["aliases"]


def test_planted_feature_has_a_small_permutation_fraction_and_random_labels_do_not():
	raw = geo_with_plane2(PLANE2)
	cells = pm.decode_gen1_geo(raw)
	views = views_of(POSES, planted_sky)
	planted = cp.search(views, labels_of(views), raw, cells)
	assert planted["permutation"]["fraction"] <= 0.05
	assert planted["top_feature"]["null"]["fraction"] <= 0.05
	assert planted["view_level"]["fraction"] <= 0.05
	rng = random.Random(11)
	rand = cp.search(views, [rng.randrange(2) for _ in views], raw, cells)
	assert rand["permutation"]["fraction"] > 0.05          # random labels: not significant
	assert rand["top_feature"]["null"]["fraction"] > 0.05


def test_permutation_control_uses_the_fixed_seed_and_the_shuffle_count():
	raw = geo_with_plane2(PLANE2)
	cells = pm.decode_gen1_geo(raw)
	views = views_of(POSES, planted_sky)
	a = cp.search(views, labels_of(views), raw, cells)
	b = cp.search(views, labels_of(views), raw, cells)
	assert a["permutation"] == b["permutation"]
	assert a["permutation"]["shuffles"] == cp.PERM_SHUFFLES == 200
	assert a["permutation"]["seed"] == cp.PERM_SEED


def test_features_cover_every_role_and_layout_and_no_position_feature():
	raw = geo_with_plane2({})
	cells = pm.decode_gen1_geo(raw)
	views = [{"x": 0, "y": 0, "facing": 0}]
	names = [n for n, _ in cp.iter_features(views, raw, cells)]
	for want in ("window@0:self", "window@1023:W", "stride4@1023:S", "plane3:N", "plane0:E",
	             "edge.N.slot:self", "edge.W.pair:S", "edge.E.door:W"):
		assert want in names
	assert not [n for n in names if n.startswith("xy.")]
	assert len(names) == 5 * (2 * 1024 + 4 + 4 * 3)


def test_off_grid_neighbour_reads_minus_one_and_on_grid_neighbour_reads_the_byte():
	raw = geo_with_plane2({(1, 0): 77})
	cells = pm.decode_gen1_geo(raw)
	feats = dict(cp.iter_features([{"x": 0, "y": 0, "facing": 0}], raw, cells))
	assert feats["plane2:N"] == [-1]
	assert feats["plane2:W"] == [-1]
	assert feats["plane2:E"] == [77]


def test_identical_value_vectors_merge_under_the_least_name():
	raw = geo_with_plane2(PLANE2)
	cells = pm.decode_gen1_geo(raw)
	views = views_of(POSES, planted_sky)
	_gen, feats = cp.unique_features(views, raw, cells)
	by_name = {f["name"]: f for f in feats}
	assert "plane2:self" in by_name
	assert "window@512:self" in by_name["plane2:self"]["aliases"]
	assert len({f["name"] for f in feats}) == len(feats)


# ---- function of (x, y), repeats, and the same-block check -------------------------------

def test_xy_check_says_function_of_xy_when_repeats_agree():
	views = [{"x": 3, "y": 3, "facing": f, "sky": sky_dict(CYAN)} for f in (0, 2)]
	views += [{"x": 4, "y": 3, "facing": 0, "sky": sky_dict(WHITE)}]
	x = cp.xy_check(views)
	assert x["function_of_xy"] is True and x["xy_conflicts"] == []
	assert x["cells_with_repeats"] == 1 and x["repeat_poses"] == 0


def test_xy_check_says_not_a_function_when_facings_disagree():
	views = [{"x": 3, "y": 3, "facing": 0, "sky": sky_dict(CYAN)},
	         {"x": 3, "y": 3, "facing": 2, "sky": sky_dict(WHITE)}]
	x = cp.xy_check(views)
	assert x["function_of_xy"] is False and x["xy_conflicts"] == [[3, 3]]


def test_xy_check_reports_a_repeated_pose_that_changes_colour():
	views = [{"x": 1, "y": 2, "facing": 4, "sky": sky_dict(CYAN)},
	         {"x": 1, "y": 2, "facing": 4, "sky": sky_dict(WHITE)}]
	x = cp.xy_check(views)
	assert x["repeat_poses"] == 1 and x["pose_conflicts"] == [[1, 2, 4]]


def test_xy_check_on_row0_leaves_out_views_without_a_flat_top_row():
	views = [{"x": 2, "y": 2, "facing": 0, "sky": {"colour": CYAN, "row0": None}},
	         {"x": 2, "y": 2, "facing": 2, "sky": {"colour": WHITE, "row0": CYAN}}]
	x = cp.xy_check(views, "row0")
	assert x["function_of_xy"] is True and x["cells"] == 1


def test_same_block_cells_flag_a_cell_where_the_two_surveys_disagree():
	a = {"geo_block": GEO_BLOCK, "views": [{"x": 5, "y": 5, "sky": sky_dict(WHITE, WHITE)},
	                                       {"x": 6, "y": 5, "sky": sky_dict(CYAN, CYAN)}]}
	b = {"geo_block": GEO_BLOCK, "views": [{"x": 5, "y": 5, "sky": sky_dict(CYAN, CYAN)},
	                                       {"x": 6, "y": 5, "sky": sky_dict(CYAN, CYAN)}]}
	c = {"geo_block": "GEO9.DAX/1", "views": [{"x": 5, "y": 5, "sky": sky_dict(WHITE, WHITE)}]}
	rows = cp.same_block_cells({"a": a, "b": b, "c": c}, ["a", "b", "c"])
	assert len(rows) == 2 and {r["b"] for r in rows} == {"b"}
	bad = [r for r in rows if (r["x"], r["y"]) == (5, 5)][0]
	assert bad["row0_agrees"] is False and bad["a_row0"] == ["15"] and bad["b_row0"] == ["11"]


# ---- explorer game state ---------------------------------------------------------------

def test_explorer_facts_match_events_and_doors_by_position():
	explore = {"events": [{"event": "encounter-flee", "x": 3, "y": 1, "facing": 2, "n": 1},
	                      {"event": "locked-door-exit", "x": 5, "y": 5, "facing": 0, "n": 2}],
	           "locked_doors": [[5, 5, 0]],
	           "anomaly": {"description": "d", "last_positions": [{"x": 3, "y": 1, "facing": 2}]},
	           "retry_events": [], "area_change": None, "status": "anomaly", "edges": [[3, 1, 2, "open"]]}
	views = [{"seq": 1, "x": 3, "y": 1, "facing": 2, "sky": sky_dict(WHITE)},
	         {"seq": 2, "x": 5, "y": 5, "facing": 0, "sky": sky_dict(CYAN)},
	         {"seq": 3, "x": 3, "y": 1, "facing": 2, "sky": sky_dict(WHITE)}]
	f = cp.explorer_facts(explore, views)
	assert f["events"][0]["matched_seqs"] == [1, 3]
	assert f["events"][1]["matched_seqs"] == [2]
	assert f["locked_doors"][0]["matched_seqs"] == [2]
	assert f["anomaly"]["last_positions"][0]["matched_seqs"] == [1, 3]
	assert f["view_edges"] == {"1": "open", "3": "open"}
	assert f["retry_events"] == 0 and f["status"] == "anomaly"


def test_white_runs_split_on_gaps_and_skip_unlabelled_views():
	cols = [(1, WHITE, WHITE), (2, WHITE, WHITE), (3, CYAN, CYAN), (4, WHITE, WHITE),
	        (5, WHITE, None), (6, WHITE, WHITE)]
	views = [{"seq": s, "x": 0, "y": 0, "facing": 0, "sky": {"colour": m, "row0": r}} for s, m, r in cols]
	assert cp.white_runs(views, "row0") == [(1, 2), (4, 4), (6, 6)]
	assert cp.white_runs(views, "mode") == [(1, 2), (4, 6)]


def test_explorer_facts_list_the_event_before_each_white_run():
	explore = {"events": [{"event": "encounter-flee", "x": 1, "y": 1, "facing": 0, "n": 1}]}
	views = [{"seq": 1, "x": 1, "y": 1, "facing": 0, "sky": sky_dict(CYAN)},
	         {"seq": 2, "x": 2, "y": 2, "facing": 0, "sky": sky_dict(WHITE)}]
	runs = cp.explorer_facts(explore, views)["white_runs"]["mode"]
	assert [r["first_seq"] for r in runs] == [2]
	assert runs[0]["events_matched_before_first_seq"][0]["matched_seqs"] == [1]


# ---- the whole run on synthetic surveys ----------------------------------------------

def _plan_tree(tmp_path, plan_names_and_colour):
	surveys = tmp_path / "data" / "surveys"
	install, raw = make_install(tmp_path / "inst", PLANE2)
	for name, sky_of in plan_names_and_colour:
		write_survey(surveys, name, raw, POSES, sky_of)
	return surveys, install


def test_run_on_a_planted_survey_finds_the_planted_feature_and_no_candidate(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky)])
	plan = (("explore1", 2, (2, 4, 1), False),)
	result = cp.run(surveys, install, plan)
	e = result["entries"][0]
	assert e["views"] == len(POSES)
	assert e["colours"] == {str(CYAN): len(CYAN_CELLS) * 4, str(WHITE): len(WHITE_CELLS) * 4}
	assert e["search"]["mode"]["top"][0]["feature"] == "plane2:self"
	assert result["conclusion"] == cp.NO_SEPARATING         # no second survey to confirm it


def test_a_second_survey_that_agrees_makes_the_planted_feature_a_candidate(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky), ("syn-b", planted_sky)])
	plan = (("explore1", 2, (2, 4, 1), False), ("syn-b", 2, (2, 4, 1), False))
	result = cp.run(surveys, install, plan)
	assert result["conclusion"].startswith(cp.CANDIDATE_PREFIX)
	assert "plane2:self" in result["conclusion"]


def test_a_second_survey_that_contradicts_the_feature_leaves_no_candidate(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky), ("syn-b", flipped_sky)])
	plan = (("explore1", 2, (2, 4, 1), False), ("syn-b", 2, (2, 4, 1), False))
	result = cp.run(surveys, install, plan)
	assert result["conclusion"] == cp.NO_SEPARATING
	plane2 = [c for c in result["candidates"] if c["feature"] == "plane2:self"]
	assert plane2 and all(not c["consistent"] for c in plane2)


def test_survey_folders_are_never_written(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky)])
	before = _tree(surveys)
	plan = (("explore1", 2, (2, 4, 1), False),)
	cp.run(surveys, install, plan)
	assert _tree(surveys) == before


def test_run_is_deterministic_and_the_outputs_are_byte_identical(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky), ("syn-b", flipped_sky)])
	plan = (("explore1", 2, (2, 4, 1), False), ("syn-b", 2, (2, 4, 1), False))
	outs = []
	for name in ("a", "b"):
		rep = cp.build_report(cp.run(surveys, install, plan), plan)
		out = tmp_path / "data" / name
		cp.write_outputs(rep, out)
		outs.append((out / cp.JSON_NAME).read_bytes() + (out / cp.MD_NAME).read_bytes())
	assert outs[0] == outs[1]


def test_report_schema_flags_and_no_absolute_paths(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky)])
	plan = (("explore1", 2, (2, 4, 1), False),)
	rep = cp.build_report(cp.run(surveys, install, plan), plan)
	assert rep["schema"] == "openua.por-ceiling-probe" and rep["schema_version"] == 1
	assert rep["playable"] is False and rep["observation_only"] is True
	assert str(tmp_path) not in json.dumps(rep, sort_keys=True)
	assert str(tmp_path).replace("\\", "/") not in json.dumps(rep, sort_keys=True)


def test_markdown_states_the_conclusion_line(tmp_path):
	surveys, install = _plan_tree(tmp_path, [("explore1", planted_sky)])
	plan = (("explore1", 2, (2, 4, 1), False),)
	rep = cp.build_report(cp.run(surveys, install, plan), plan)
	md = cp.render_markdown(rep)
	assert f"Conclusion: {cp.NO_SEPARATING}" in md
	assert "## Candidates" in md and "## Game state" in md


def test_run_refuses_a_missing_survey_folder(tmp_path):
	surveys = tmp_path / "data" / "empty"
	surveys.mkdir(parents=True)
	install, _raw = make_install(tmp_path / "inst", PLANE2)
	with pytest.raises(cp.Refusal):
		cp.run(surveys, install, PLAN_ONE)


# ---- output location and the command line ----------------------------------------------

def test_check_out_accepts_a_path_under_a_data_folder_outside_the_install(tmp_path):
	out = tmp_path / "data" / "ceiling"
	assert cp.check_out(out, tmp_path / "inst", tmp_path / "data" / "surveys", ["syn-a"]) == out.resolve()


def test_check_out_refuses_a_path_without_a_data_ancestor(tmp_path):
	with pytest.raises(cp.Refusal):
		cp.check_out(tmp_path / "out", tmp_path / "inst", tmp_path / "surveys", ["syn-a"])


def test_check_out_refuses_a_path_inside_a_survey_folder(tmp_path):
	surveys = tmp_path / "data" / "surveys"
	out = surveys / "syn-a" / "data" / "x"
	with pytest.raises(cp.Refusal):
		cp.check_out(out, tmp_path / "inst", surveys, ["syn-a"])


def test_check_out_refuses_a_path_inside_the_install(tmp_path):
	inst = tmp_path / "data" / "inst"
	with pytest.raises(cp.Refusal):
		cp.check_out(inst / "out", inst, tmp_path / "data" / "surveys", ["syn-a"])


def test_main_refuses_output_without_a_data_folder_and_writes_nothing(tmp_path, capsys):
	rc = cp.main(["--install", str(tmp_path / "inst"), "--surveys", str(tmp_path / "surveys"),
	              "--out", str(tmp_path / "nodata")])
	assert rc == 2
	assert not (tmp_path / "nodata").exists()
	assert "refused" in capsys.readouterr().err


def test_main_refuses_missing_survey_folders_and_writes_nothing(tmp_path, capsys):
	surveys = tmp_path / "data" / "surveys"
	surveys.mkdir(parents=True)
	install, _raw = make_install(tmp_path / "inst", PLANE2)
	out = tmp_path / "data" / "out"
	rc = cp.main(["--install", str(install), "--surveys", str(surveys), "--out", str(out)])
	assert rc == 2
	assert not out.exists()


def test_the_argument_parser_needs_install_surveys_and_out(tmp_path):
	with pytest.raises(SystemExit):
		cp.main(["--install", str(tmp_path)])


# ---- real data (skipped when the survey or the retail install is absent) -----------------

@pytest.mark.skipif(not (REAL_SURVEYS / "explore1" / "views.jsonl").is_file() or not REAL_INSTALL.is_dir(),
                    reason="needs data/work/por-survey/explore1 and the retail install")
def test_real_explore1_structure_only(tmp_path):
	plan = (cp.EXPLORE1,)
	rep = cp.build_report(cp.run(REAL_SURVEYS, REAL_INSTALL, plan), plan)
	assert len(rep["views"]) == 81
	e = rep["surveys"][0]
	assert e["survey"] == "explore1" and e["views"] == 81
	assert sum(e["colours"].values()) == 81
	assert sum(e["row0_colours"].values()) == 81
	for key in ("mode", "row0"):
		lab = e["labelled"][key]
		assert lab["views"] == lab["white"] + lab["cyan"]
	assert rep["conclusion"] == cp.NO_SEPARATING or rep["conclusion"].startswith(cp.CANDIDATE_PREFIX)
	out = tmp_path / "data" / "ceiling"
	cp.write_outputs(rep, out)
	assert f"Conclusion: {rep['conclusion']}" in (out / cp.MD_NAME).read_text(encoding="utf-8")
