"""Tests for tools/por_game_module.py (all 29 PoR GEO blocks -> one design folder).

Synthetic installs only, except the retail test, which runs only when the
environment variable OPENUA_POR_INSTALL names the Pool of Radiance folder (or its
POOLRAD subfolder). The DAX writer comes from test_por_map.py, so the byte layout
is the one those tests pin. Outputs go under a tmp `data` folder, so the
"--out must lie inside data" rule is exercised for real.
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
import por_game001 as pg  # noqa: E402
import por_to_frua as pf  # noqa: E402
from geo import GEO_SIZE, Geo  # noqa: E402
from test_por_map import geo_raw, make_dax  # noqa: E402

RETAIL_ENV = "OPENUA_POR_INSTALL"


# ---- synthetic map -----------------------------------------------------------

def _cell(x, y):
	"""(N, E, S, W, descriptor). A solid north row and east column; the rest open,
	so the start cell (15,4) has exits and is not enclosed."""
	n = e = s = w = (0, 0)
	if y == 0:
		n = (4, 0)
	if x == 15:
		e = (4, 0)
	return n, e, s, w, 0


def block_raw():
	return geo_raw(_cell)


def make_install(root: Path, *, drop=None, extra=None) -> Path:
	"""A POOLRAD folder with GEO1..GEO8.DAX holding exactly the 29 TOC blocks the
	module was numbered from. `drop` removes one (geo, block) pair; `extra` adds one."""
	folder = root / "install" / "POOLRAD"
	folder.mkdir(parents=True)
	for g in range(1, 9):
		ids = [b for gg, b, _a in gm.MODULE_TABLE if gg == g]
		if drop and drop[0] == g:
			ids = [b for b in ids if b != drop[1]]
		if extra and extra[0] == g:
			ids = ids + [extra[1]]
		(folder / ("GEO%d.DAX" % g)).write_bytes(
			make_dax([(b, block_raw()) for b in ids]))
	return folder


def stat_snapshot(root: Path) -> dict:
	"""Relative path -> (size, mtime_ns). Cheap enough for the retail folder."""
	out = {}
	for dirpath, _dirs, files in os.walk(root):
		for f in files:
			p = Path(dirpath) / f
			st = p.stat()
			out[str(p.relative_to(root))] = (st.st_size, st.st_mtime_ns)
	return out


def out_dir(tmp_path: Path, name="out") -> Path:
	"""A new folder inside a folder named data, under the pytest tmp dir."""
	return tmp_path / "data" / name


def gen(install, out, **kw):
	return gm.generate(install, out, **kw)


def snapshot(root: Path) -> dict:
	"""Relative path -> (size, sha256) for every file under root (read only check)."""
	out = {}
	for dirpath, _dirs, files in os.walk(root):
		for f in files:
			p = Path(dirpath) / f
			data = p.read_bytes()
			out[str(p.relative_to(root))] = (len(data), hashlib.sha256(data).hexdigest())
	return out


# ---- numbering ---------------------------------------------------------------

def test_module_has_all_29_blocks_once_each():
	pairs = [(g, b) for g, b, _a in gm.MODULE_TABLE]
	assert len(pairs) == 29
	assert len(set(pairs)) == 29


def test_numbering_is_sorted_by_geo_then_block_and_starts_at_5():
	keys = [(g, b) for g, b, _a in gm.MODULE_TABLE]
	assert keys == sorted(keys)
	assert [a for _g, _b, a in gm.MODULE_TABLE] == list(range(5, 5 + 29))


def test_start_is_geo2_block20_and_is_area_10():
	assert gm.START_KEY == (2, 20)
	assert gm.START_AREA == 10


def test_every_area_is_dungeon_range_and_within_the_engine_and_design_caps():
	areas = [a for _g, _b, a in gm.MODULE_TABLE]
	assert min(areas) >= gm.DUNGEON_MIN_AREA == 5
	assert max(areas) <= gm.ENGINE_MAX_AREA == 255
	assert len(areas) <= gm.DESIGN_AREA_CAP == 40
	gm.check_module_table()


def test_area_for_resolves_the_table():
	assert gm.area_for(1, 18) == 5
	assert gm.area_for(8, 32) == 33
	with pytest.raises(KeyError):
		gm.area_for(2, 99)


# ---- generation on a synthetic install -----------------------------------------

def test_generates_one_design_folder_with_29_areas_and_all_pass(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	assert ctx["verdict"] == "pass"
	folder = out / "PORGAME.DSN"
	names = sorted(os.listdir(folder))
	assert names == sorted(["GAME001.DAT"] + ["GEO%03d.DAT" % a
												for _g, _b, a in gm.MODULE_TABLE])
	for name in names[1:]:
		assert (folder / name).stat().st_size == GEO_SIZE


def test_game001_names_start_area_10_and_entry_1(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	gen(inst, out)
	fields = pg.parse_game001((out / "PORGAME.DSN" / "GAME001.DAT").read_bytes())
	assert fields["start_area"] == 10
	assert fields["start_entry"] == 1
	assert fields["title"] == gm.TITLE


def test_only_the_start_area_claims_an_entry_point(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	folder = out / "PORGAME.DSN"
	for r in ctx["rows"]:
		geo = Geo.parse((folder / ("GEO%03d.DAT" % r["area"])).read_bytes())
		if r["is_start"]:
			assert geo.entry_point(0) == (15, 4, 6)
		else:
			assert geo.entry_point(0) == (0, 0, 0)


def test_start_cell_reads_back_through_geo_for_area_10(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	gen(inst, out, start_text="3,7,2")
	geo = Geo.parse((out / "PORGAME.DSN" / "GEO010.DAT").read_bytes())
	assert geo.entry_point(0) == (3, 7, 2)


def test_each_area_is_read_back_with_the_same_check_ids(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	for r in ctx["rows"]:
		ids = {c["id"] for c in ctx["checks"] if c["area"] == r["area"]}
		assert ids == {"geo-round-trip", "geo-matches-built", "start-readback"}
	design = {c["id"] for c in ctx["checks"] if c["area"] is None}
	assert {"game001-readback", "files-exact", "design-folder-name",
			"geo-files-present", "start-geo-present"} <= design


def test_non_start_areas_report_start_as_not_claimed(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	for c in ctx["checks"]:
		if c["id"] == "start-readback" and c["area"] != 10:
			assert c["status"] == "not-claimed"


def test_sidecar_and_report_say_playable_false_and_tier_c_not_run(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	gen(inst, out)
	doc = json.loads((out / "por-game-module.json").read_text(encoding="utf-8"))
	assert doc["playable"] is False
	assert doc["tier_c"] == "not-run"
	assert doc["verdict"] == "pass"
	assert len(doc["areas"]) == 29
	assert [a["area"] for a in doc["areas"]] == list(range(5, 34))
	assert [a["area"] for a in doc["areas"] if a["is_start"]] == [10]
	report = (out / "loss-report.md").read_text(encoding="utf-8")
	assert "playable: false" in report
	assert "tier_c: not-run" in report
	assert "tier-a: pass" in report


def test_loss_report_has_a_section_per_area_with_the_lost_items(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	gen(inst, out)
	report = (out / "loss-report.md").read_text(encoding="utf-8")
	for a in range(5, 34):
		assert "### Area %d:" % a in report
	assert report.count("- transitions: none.") == 29
	assert report.count("- monsters and encounters:") == 29
	assert report.count("unverified binding") >= 29
	assert "Engine restrictions on the area numbers" in report
	assert "overland vs dungeon" in report


def test_engine_restriction_section_says_none_overland(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	gen(inst, out)
	report = (out / "loss-report.md").read_text(encoding="utf-8")
	assert "Areas below 5 in this design: none" in report


def test_two_runs_are_byte_identical(tmp_path):
	inst = make_install(tmp_path)
	a = out_dir(tmp_path, "a")
	b = out_dir(tmp_path, "b")
	gen(inst, a)
	gen(inst, b)
	assert snapshot(a) == snapshot(b)


def test_report_and_sidecar_are_path_free(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	gen(inst, out)
	text = (out / "loss-report.md").read_text(encoding="utf-8") + \
		(out / "por-game-module.json").read_text(encoding="utf-8")
	assert str(tmp_path) not in text
	assert str(inst) not in text


def test_install_is_never_written(tmp_path):
	inst = make_install(tmp_path)
	before = snapshot(inst)
	gen(inst, out_dir(tmp_path))
	assert snapshot(inst) == before


# ---- refusals (nothing written) --------------------------------------------------

def test_out_inside_the_install_is_refused(tmp_path):
	inst = make_install(tmp_path)
	with pytest.raises(pf.Refusal, match="inside the install"):
		gen(inst, inst / "data" / "x")


def test_out_outside_a_data_folder_is_refused(tmp_path):
	inst = make_install(tmp_path)
	out = tmp_path / "elsewhere"
	with pytest.raises(pf.Refusal, match="data"):
		gen(inst, out)
	assert not out.exists()


def test_out_must_be_empty_when_it_exists(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	out.mkdir(parents=True)
	(out / "keep.txt").write_text("x")
	with pytest.raises(pf.Refusal, match="not empty"):
		gen(inst, out)
	assert sorted(os.listdir(out)) == ["keep.txt"]


def test_missing_install_is_refused(tmp_path):
	with pytest.raises(pf.Refusal, match="not a folder"):
		gen(tmp_path / "nope", out_dir(tmp_path))


def test_toc_missing_a_module_block_is_refused_and_nothing_written(tmp_path):
	inst = make_install(tmp_path, drop=(2, 20))
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="numbered from"):
		gen(inst, out)
	assert not out.exists()


def test_toc_with_an_extra_block_is_refused(tmp_path):
	inst = make_install(tmp_path, extra=(3, 99))
	with pytest.raises(pf.Refusal, match="numbered from"):
		gen(inst, out_dir(tmp_path))


def test_start_outside_the_grid_is_refused(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="outside the 16x16 grid"):
		gen(inst, out, start_text="16,4,6")
	assert not out.exists()


def test_start_with_a_bad_facing_is_refused(tmp_path):
	inst = make_install(tmp_path)
	with pytest.raises(pf.Refusal, match="facing"):
		gen(inst, out_dir(tmp_path), start_text="15,4,1")


def test_enclosed_start_cell_is_refused_and_nothing_written(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	# GEO2 block 20 gets a start cell (15,4) whose four edges are all solid walls.
	enclosed = geo_raw(lambda x, y: ((4, 0), (4, 0), (4, 0), (4, 0), 0)
					   if (x, y) == (15, 4) else _cell(x, y))
	for g in range(1, 9):
		ids = [b for gg, b, _a in gm.MODULE_TABLE if gg == g]
		blocks = [(b, enclosed if (g, b) == (2, 20) else block_raw()) for b in ids]
		(inst / ("GEO%d.DAX" % g)).write_bytes(make_dax(blocks))
	with pytest.raises(pf.Refusal, match="enclosed"):
		gen(inst, out)
	assert not out.exists()


def test_cli_refusal_exits_2_and_prints_the_reason(tmp_path, capsys):
	inst = make_install(tmp_path)
	rc = gm.main(["--install", str(inst), "--out", str(tmp_path / "bad")])
	assert rc == 2
	assert "refused" in capsys.readouterr().err


def test_cli_success_exits_0_and_prints_status_lines(tmp_path, capsys):
	inst = make_install(tmp_path)
	rc = gm.main(["--install", str(inst), "--out", str(out_dir(tmp_path))])
	printed = capsys.readouterr().out
	assert rc == 0
	assert "tier-a: pass" in printed
	assert "playable: false" in printed
	assert "tier_c: not-run" in printed


# ---- Tier A catches a tampered folder ----------------------------------------------

def test_tampered_game001_fails_the_readback(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	game = out / "PORGAME.DSN" / "GAME001.DAT"
	raw = bytearray(game.read_bytes())
	raw[48] = 5                                   # start area 5, not 10
	game.write_bytes(bytes(raw))
	checks = gm.verify_module(out / "PORGAME.DSN", ctx["rows"], ctx["start"])
	status = {c["id"]: c["status"] for c in checks if c["area"] is None}
	assert status["game001-readback"] == "fail"
	assert gm.tier_verdict(checks) == "fail"


def test_truncated_area_fails_the_size_check(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	geo = out / "PORGAME.DSN" / "GEO008.DAT"
	geo.write_bytes(geo.read_bytes()[:-1])
	checks = gm.verify_module(out / "PORGAME.DSN", ctx["rows"], ctx["start"])
	assert any(c["id"] == "geo-size:GEO008.DAT" and c["status"] == "fail" for c in checks)
	assert any(c["id"] == "geo-round-trip" and c["area"] == 8 and c["status"] == "fail"
			   for c in checks)


# ---- retail (skipped unless OPENUA_POR_INSTALL is set) ------------------------------

@pytest.mark.skipif(not os.environ.get(RETAIL_ENV),
					reason="set %s to the Pool of Radiance folder to run" % RETAIL_ENV)
def test_retail_install_generates_29_areas_tier_a_pass(tmp_path):
	inst = Path(os.environ[RETAIL_ENV])
	before = stat_snapshot(inst)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	assert ctx["verdict"] == "pass"
	assert len(ctx["rows"]) == 29
	assert [r["area"] for r in ctx["rows"] if r["is_start"]] == [10]
	assert stat_snapshot(inst) == before


# ---- observed-text events (--observed-events, off by default) -----------------

OBS_TABLES_PRESENT = gm.poe.DEFAULT_TABLE.is_file() and gm.poe1.DEFAULT_TABLE.is_file()
requires_real_observed = pytest.mark.skipif(
	not (os.environ.get(RETAIL_ENV) and OBS_TABLES_PRESENT),
	reason="set %s to the Pool of Radiance folder, and keep the two observed-text tables "
		   "under data/work (regenerate with the table tools)" % RETAIL_ENV)


def _synthetic_table(path: Path, sha: str, schema: str = "openua.por-observed-text-table") -> Path:
	"""A table JSON the event tool would read as far as the schema, with a wrong census hash."""
	doc = {"schema": schema, "blocks": {"GEO2.DAX/20": {
		"geo_raw_sha256": sha, "nonzero_cells": 0, "values": []}}}
	path.write_text(json.dumps(doc), encoding="utf-8")
	return path


def test_observed_events_are_off_by_default(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(inst, out)
	assert "observed" not in ctx
	sidecar = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert "observed_events" not in sidecar
	assert sidecar["status"] == gm.STATUS
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8")
	assert "observed-text" not in text
	assert "Observed-text events" not in text


def test_missing_observed_table_is_a_named_refusal_and_nothing_is_written(tmp_path, monkeypatch):
	inst = make_install(tmp_path)
	monkeypatch.setattr(gm.poe, "DEFAULT_TABLE", tmp_path / "missing" / "t.json")
	out = out_dir(tmp_path)
	with pytest.raises(gm.ObservedInputMissing, match="not on disk") as ei:
		gen(inst, out, observed_events=True)
	assert "--with-oos" in str(ei.value)
	assert not out.exists()


def test_observed_table_of_another_schema_is_refused_by_name(tmp_path, monkeypatch):
	inst = make_install(tmp_path)
	bad = tmp_path / "bad.json"
	bad.write_text(json.dumps({"schema": "not-a-table"}), encoding="utf-8")
	monkeypatch.setattr(gm.poe, "DEFAULT_TABLE", bad)
	out = out_dir(tmp_path)
	with pytest.raises(gm.Refusal, match="is not a openua.por-observed-text-table document"):
		gen(inst, out, observed_events=True)
	assert not out.exists()


def test_observed_table_for_another_install_is_refused_by_census(tmp_path, monkeypatch):
	inst = make_install(tmp_path)
	t = _synthetic_table(tmp_path / "t.json", sha="0" * 64)
	monkeypatch.setattr(gm.poe, "DEFAULT_TABLE", t)
	out = out_dir(tmp_path)
	with pytest.raises(gm.Refusal, match="is not this install's block"):
		gen(inst, out, observed_events=True)
	assert not out.exists()


@requires_real_observed
def test_observed_events_real_install_counts_and_tier_a(tmp_path):
	inst = Path(os.environ[RETAIL_ENV])
	ctx = gen(inst, out_dir(tmp_path, "obs"), observed_events=True)
	assert ctx["verdict"] == "pass"
	rec = ctx["observed"]["records"]
	assert sorted(rec) == [5, 10]
	# GEO2/20 (area 10): the event tool's own numbers for this install.
	assert len(rec[10]["events"]) == 18
	assert (rec[10]["cells_hooked"], rec[10]["cells_not_hooked"]) == (141, 17)
	# GEO1/18 (area 5): values 3 and 5, one event each.
	assert len(rec[5]["events"]) == 2
	assert (rec[5]["cells_hooked"], rec[5]["cells_not_hooked"]) == (2, 177)
	for area in (5, 10):
		assert rec[area]["cells_hooked"] + rec[area]["cells_not_hooked"] == rec[area]["nonzero_cells"]
	obs = [c for c in ctx["checks"] if c["id"].startswith("obs-")]
	assert obs and all(c["status"] == "pass" for c in obs)
	refs = [c for c in obs if c["id"] == "obs-strg-refs-exist"]
	assert sorted(c["area"] for c in refs) == [5, 10]


@requires_real_observed
def test_observed_events_are_labelled_and_the_outputs_are_path_free(tmp_path):
	inst = Path(os.environ[RETAIL_ENV])
	out = out_dir(tmp_path, "obs")
	gen(inst, out, observed_events=True)
	sidecar = json.loads((out / gm.SIDECAR_NAME).read_text(encoding="utf-8"))
	assert sidecar["status"] == gm.STATUS_OBSERVED
	assert sidecar["playable"] is False and sidecar["tier_c"] == "not-run"
	obs = sidecar["observed_events"]
	assert obs["label"] == "observed-only" and obs["hypothesis"] is True
	for area in obs["areas"].values():
		for e in area["events"]:
			assert e["label"] == "observed-only" and e["hypothesis"] is True
	text = (out / gm.LOSS_NAME).read_text(encoding="utf-8") + (out / gm.SIDECAR_NAME).read_text(encoding="utf-8")
	assert str(tmp_path) not in text and str(inst) not in text
	assert "observed-only" in text and "hypothesis" in text


@requires_real_observed
def test_observed_events_hook_the_written_cells_and_resolve_their_strings(tmp_path):
	inst = Path(os.environ[RETAIL_ENV])
	out = out_dir(tmp_path, "obs")
	ctx = gen(inst, out, observed_events=True)
	for area, n_events, n_hooked in ((10, 18, 141), (5, 2, 2)):
		g = Geo.parse((out / "PORGAME.DSN" / gm.geo_name(area)).read_bytes())
		hooked = [(c, r) for c in range(g.width) for r in range(g.height) if g.cell_special(c, r)]
		assert len(hooked) == n_hooked
		strings = g.strg_read()
		rec = ctx["observed"]["records"][area]
		assert len(rec["events"]) == n_events
		for e in rec["events"]:
			line = g.message(e["index"])["lines"][0]
			assert strings[line - 1] == e["string"] and e["string"]


@requires_real_observed
def test_observed_start_on_a_hooked_cell_is_refused(tmp_path):
	inst = Path(os.environ[RETAIL_ENV])
	ctx = gen(inst, out_dir(tmp_path, "a"), observed_events=True)
	x, y = ctx["observed"]["records"][10]["events"][0]["por_cells"][0]
	with pytest.raises(gm.Refusal, match="hooked by observed event"):
		gen(inst, out_dir(tmp_path, "b"), start_text="%d,%d,0" % (x, y), observed_events=True)
	assert not out_dir(tmp_path, "b").exists()


# ---- T12.21: the slice's area-entry option (value 128 gets no per-cell hook) -------------------
# The default is unchanged: no value is listed, so the observed-events output is what it was.

def test_area_entry_values_default_is_empty_so_the_standalone_run_is_unchanged():
	assert gm.generate.__kwdefaults__["area_entry_values"] == ()
	assert gm.apply_observed.__defaults__ == ((),)


def test_mark_area_entry_turns_only_the_listed_values_into_a_not_converted_decision():
	decisions = [
		{"value": 128, "cells": [(14, 0), (15, 0)], "decision": {"decision": "convert", "text": "T"}},
		{"value": 129, "cells": [(11, 0)], "decision": {"decision": "convert", "text": "U"}},
	]
	marked = gm._mark_area_entry(decisions, (128,))
	assert marked == {128: [[14, 0], [15, 0]]}
	assert decisions[0]["decision"]["decision"] == gm.R_AREA_ENTRY
	assert decisions[0]["decision"]["text"] == "T"          # the rest of the decision is kept
	assert decisions[1]["decision"]["decision"] == "convert"


def test_annotate_area_entry_adds_the_cells_reason_and_detail_only_to_marked_values():
	conv = {"not_converted": [
		{"value": 128, "cells": 2, "reason": gm.R_AREA_ENTRY, "detail": "area-entry-text"},
		{"value": 140, "cells": 1, "reason": "no ok cell", "detail": "no ok walk"}]}
	gm._annotate_area_entry(conv, {128: [[14, 0], [15, 0]]})
	entry, other = conv["not_converted"]
	assert entry["cells_por"] == [[14, 0], [15, 0]] and entry["detail"] == gm.AREA_ENTRY_DETAIL
	assert "cells_por" not in other and other["reason"] == "no ok cell"
	assert "No per-cell hook" in gm.AREA_ENTRY_DETAIL and "observed on re-entry" in gm.AREA_ENTRY_DETAIL
	assert "hypothesis" in gm.AREA_ENTRY_DETAIL and "not excluded" in gm.AREA_ENTRY_DETAIL


def _area10_rows(entry_cells):
	"""One module row for area 10 with an observed record that lists `entry_cells` (PoR) as area-entry
	cells: the check reads the written GEO only, so the rest of the record is minimal."""
	base = Geo.blank(16, 16).build()
	obs = {"events": [], "entry": None, "nonzero_cells": len(entry_cells),
		   "cells_hooked": 0, "cells_not_hooked": len(entry_cells),
		   "not_converted": [{"value": 128, "cells": len(entry_cells), "reason": gm.R_AREA_ENTRY,
							  "detail": gm.AREA_ENTRY_DETAIL,
							  "cells_por": [list(c) for c in entry_cells]}]}
	return [{"area": 10, "base_built": base, "observed": obs}]


def test_area_entry_check_passes_when_no_listed_cell_is_hooked(tmp_path):
	folder = tmp_path / "data" / "fold"
	folder.mkdir(parents=True)
	(folder / gm.geo_name(10)).write_bytes(Geo.blank(16, 16).build())
	checks = gm.observed_checks(folder, _area10_rows([(14, 0), (15, 0)]))
	got = [c for c in checks if c["id"] == "obs-area-entry-unhooked"]
	assert [c["status"] for c in got] == ["pass"]


def test_area_entry_check_fails_when_a_listed_cell_carries_a_hook(tmp_path):
	folder = tmp_path / "data" / "fold"
	folder.mkdir(parents=True)
	g = Geo.blank(16, 16)
	g.set_message(0, text_ids=[1])
	g.set_cell(0, 14, walls=(0, 0, 0, 0), special=1, zone=0, flags=0)   # PoR (14, 0): FRUA (0, 14)
	(folder / gm.geo_name(10)).write_bytes(g.build())
	checks = gm.observed_checks(folder, _area10_rows([(14, 0), (15, 0)]))
	got = [c for c in checks if c["id"] == "obs-area-entry-unhooked"]
	assert [c["status"] for c in got] == ["fail"] and "hooked" in got[0]["detail"]


@requires_real_observed
def test_area_entry_option_on_the_real_install_hooks_no_value_128_cell(tmp_path):
	inst = Path(os.environ[RETAIL_ENV])
	ctx = gen(inst, out_dir(tmp_path, "slice-obs"), observed_events=True,
			  area_entry_values=(128,))
	assert ctx["verdict"] == "pass"
	rec = ctx["observed"]["records"][10]
	assert len(rec["events"]) == 17                           # value 128 has no event
	assert (rec["cells_hooked"], rec["cells_not_hooked"]) == (125, 33)
	entry = [n for n in rec["not_converted"] if n["reason"] == gm.R_AREA_ENTRY]
	assert len(entry) == 1 and entry[0]["value"] == 128 and len(entry[0]["cells_por"]) == 16
	checks = [c for c in ctx["checks"] if c["id"] == "obs-area-entry-unhooked"]
	assert [c["status"] for c in checks] == ["pass"]
	# the default run (no option) still hooks the 16 value-128 cells: its output is unchanged
	default = gen(inst, out_dir(tmp_path, "default-obs"), observed_events=True)
	drec = default["observed"]["records"][10]
	assert len(drec["events"]) == 18 and drec["cells_hooked"] == 141


# ---- OPT-IN candidate: door flag 2 as passability N in every area (default stays 15) ----

def _door_cell(x, y):
	"""The block_raw layout plus one locked (door state 2) west edge at (3,4)."""
	n = e = s = w = (0, 0)
	if y == 0:
		n = (4, 0)
	if x == 15:
		e = (4, 0)
	if (x, y) == (3, 4):
		w = (6, 2)
	return n, e, s, w, 0


def make_door_install(root: Path) -> Path:
	folder = root / "install" / "POOLRAD"
	folder.mkdir(parents=True)
	raw = geo_raw(_door_cell)
	for g in range(1, 9):
		ids = [b for gg, b, _a in gm.MODULE_TABLE if gg == g]
		(folder / ("GEO%d.DAX" % g)).write_bytes(make_dax([(b, raw) for b in ids]))
	return folder


def _area_files(folder: Path) -> dict:
	return {p.name: p.read_bytes() for p in sorted(folder.iterdir()) if p.name.startswith("GEO")}


def test_module_flag2_candidate_changes_only_locked_edges_in_every_area(tmp_path):
	inst = make_door_install(tmp_path)
	d = gen(inst, out_dir(tmp_path, "default"))
	c = gen(inst, out_dir(tmp_path, "cand"), flag2_passability=2)
	assert d["verdict"] == "pass" and c["verdict"] == "pass"
	a = _area_files(d["folder"])
	b = _area_files(c["folder"])
	assert sorted(a) == sorted(b) and len(a) == 29
	for name in a:
		assert len(a[name]) == len(b[name]) == GEO_SIZE
		diffs = [i for i in range(len(a[name])) if a[name][i] != b[name][i]]
		assert len(diffs) == 1, name                       # one door-2 edge per area
		old, new = a[name][diffs[0]], b[name][diffs[0]]
		assert old >> 4 == 15 and new >> 4 == 2 and old & 15 == new & 15, name


def test_module_flag2_default_is_silent_and_opt_in_is_noted(tmp_path):
	inst = make_install(tmp_path)
	gen(inst, out_dir(tmp_path, "default"))
	gen(inst, out_dir(tmp_path, "cand"), flag2_passability=2)
	dr = (out_dir(tmp_path, "default") / "loss-report.md").read_text(encoding="utf-8")
	cr = (out_dir(tmp_path, "cand") / "loss-report.md").read_text(encoding="utf-8")
	assert "OPT-IN flag-2 encoding" not in dr
	assert "## OPT-IN flag-2 encoding (not the default)" in cr
	assert "Door flag 2 is written as FRUA passability 2 in every area instead of 15." in cr


def test_module_flag2_out_of_range_is_refused_and_writes_nothing(tmp_path):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path, "bad")
	with pytest.raises(pf.Refusal):
		gen(inst, out, flag2_passability=16)
	assert not out.exists()


def test_module_cli_flag_is_opt_in(tmp_path):
	inst = make_install(tmp_path)
	assert gm.main(["--install", str(inst), "--out", str(out_dir(tmp_path, "cli"))]) == 0
	assert gm.main(["--install", str(inst), "--out", str(out_dir(tmp_path, "cli-cand")),
					"--candidate-flag2-passable", "2"]) == 0
	assert "OPT-IN flag-2 encoding" not in (out_dir(tmp_path, "cli") / "loss-report.md").read_text(encoding="utf-8")
	assert "OPT-IN flag-2 encoding" in (out_dir(tmp_path, "cli-cand") / "loss-report.md").read_text(encoding="utf-8")
