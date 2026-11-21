"""Tests for tools/por_handoff_pack.py (the Tier C handoff pack builder).

Synthetic design folders only, built in tmp_path. The one real-data test reads
data/work/por-to-frua/area2-b20 when it exists and skips otherwise. Nothing here
runs OpenUA, and nothing here reads or writes the retail install.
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
import por_handoff_pack as hp  # noqa: E402

REAL_DESIGN = Path(TESTS, "..", "data", "work", "por-to-frua", "area2-b20")

LOSS_REPORT = """# Tier A loss report: POR2B20 (PoR GEO2.DAX block 20)

Status: TIER-A GENERATOR (one area; playable: false). Nothing here was loaded or run by OpenUA.

## Start

- start: bound at source cell x=15, y=4, facing west (code 6), from cli.

## Walls

- art: not emitted (option A). HDR[4..13] is dsn.ART_BLOCK.
  The PoR WALLDEF and 8X8D art is LOST. Walls show FRUA stone and wood.

## Not converted (lost)

- events: ECL2.DAX has 3 blocks. No event is written (ENCR is empty). LOST.
- text: 280 inline string payloads. No string is written (STRG is empty). LOST.
- transitions: none. The design has one area.

## Checks (tier-a)

- pass `design-folder-name`: folder 'POR2B20.DSN' is *.DSN
- pass `geo-size:GEO002.DAT`: 12962 bytes; engine requires exactly 12962
- fail `example-fail`: deliberately failing row for the parser

tier-a: pass
"""


def _used(start=(15, 4, 6)):
	x, y, f = start if start is not None else (None, None, None)
	return {
		"schema": "openua.por-to-frua",
		"schema_version": 0,
		"tool": "tools/por_to_frua.py",
		"status": "TIER-A GENERATOR (one area; playable: false)",
		"verdict": "pass",
		"area": 2,
		"block": 20,
		"design": "POR2B20",
		"overrides": [],
		"playable": False,
		"start": None if start is None else {"facing": f, "x": x, "y": y},
		"start_source": "cli",
		"wall_bindings": {},
	}


def make_design(root: Path, name: str = "POR2B20", start=(15, 4, 6), loss=LOSS_REPORT,
		used=True, geo_name="GEO002.DAT", game=True, extra=None) -> Path:
	"""A synthetic generator output folder. Returns the design folder."""
	design = root / "design"
	dsn = design / (name + ".DSN")
	dsn.mkdir(parents=True)
	if game:
		(dsn / "GAME001.DAT").write_bytes(bytes(range(256)) + bytes(132))
	if geo_name:
		(dsn / geo_name).write_bytes(b"FORM" + bytes(range(256)) * 50)
	if loss is not None:
		(design / "loss-report.md").write_text(loss, encoding="utf-8")
	if used:
		(design / "manifest-used.json").write_text(json.dumps(_used(start), indent=2, sort_keys=True) + "\n",
			encoding="utf-8")
	for rel, data in (extra or {}).items():
		p = design / rel
		p.parent.mkdir(parents=True, exist_ok=True)
		p.write_bytes(data)
	return design


def data_out(tmp_path: Path, name: str = "pack") -> Path:
	"""An output folder under a folder named `data`, as the tool requires."""
	return tmp_path / "data" / name


def tree_hashes(root: Path) -> dict:
	out = {}
	for dirpath, _dirs, files in os.walk(root):
		for f in files:
			p = Path(dirpath) / f
			out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
	return out


def _manifest(out: Path) -> dict:
	return json.loads((out / "MANIFEST.json").read_text(encoding="utf-8"))


def _checklist_rows(out: Path) -> list:
	rows = []
	for line in (out / "CHECKLIST.md").read_text(encoding="utf-8").splitlines():
		if line.startswith("| V"):
			rows.append(line)
	return rows


def _route(tmp_path: Path, cells, name="route.json") -> Path:
	p = tmp_path / name
	p.write_text(json.dumps({"cells": cells}), encoding="utf-8")
	return p


def _png(path: Path, payload: bytes) -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_bytes(b"\x89PNG\r\n\x1a\n" + payload)
	return path


# ---- pack contents and copies ----------------------------------------------

def test_design_files_are_byte_identical_copies(tmp_path):
	design = make_design(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(design, out)
	for src in (design / "POR2B20.DSN").iterdir():
		dst = out / "design" / "POR2B20.DSN" / src.name
		assert dst.read_bytes() == src.read_bytes()


def test_design_copy_sha256_matches_source(tmp_path):
	design = make_design(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(design, out)
	src_hash = tree_hashes(design / "POR2B20.DSN")
	dst_hash = tree_hashes(out / "design" / "POR2B20.DSN")
	assert src_hash == dst_hash
	assert set(src_hash) == {"GAME001.DAT", "GEO002.DAT"}


def test_source_reports_are_copied(tmp_path):
	design = make_design(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(design, out)
	assert (out / "source" / "loss-report.md").read_bytes() == (design / "loss-report.md").read_bytes()
	assert (out / "source" / "manifest-used.json").read_bytes() == (design / "manifest-used.json").read_bytes()


def test_manifest_lists_every_file_with_size_and_sha256(tmp_path):
	design = make_design(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(design, out)
	m = _manifest(out)
	listed = {f["path"]: f for f in m["files"]}
	on_disk = {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()}
	assert set(listed) == on_disk - {"MANIFEST.json"}
	for path, entry in listed.items():
		data = (out / path).read_bytes()
		assert entry["size"] == len(data)
		assert entry["sha256"] == hashlib.sha256(data).hexdigest()


def test_manifest_schema_and_status_fields(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	m = _manifest(out)
	assert m["schema"] == "openua.por-handoff-pack"
	assert m["schema_version"] == 1
	assert m["playable"] is False
	assert "HANDOFF-PACK BUILDER" in m["status"]
	assert m["tool_versions"]["por_handoff_pack"]["tool"] == "tools/por_handoff_pack.py"
	assert m["tool_versions"]["generator"]["schema"] == "openua.por-to-frua"


def test_tier_c_is_not_run(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	assert _manifest(out)["tier_c"] == "not-run"


def test_tier_c_is_not_run_even_with_all_options(tmp_path):
	views = tmp_path / "views"
	_png(views / "a.png", b"x")
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, views_dir=views,
		route_file=_route(tmp_path, [{"x": 1, "y": 2, "facing": 4}]))
	assert _manifest(out)["tier_c"] == "not-run"


def test_no_flag_can_change_tier_c(tmp_path, capsys):
	with pytest.raises(SystemExit):
		hp.main(["--design", str(tmp_path), "--out", str(data_out(tmp_path)), "--tier-c", "pass"])


def test_manifest_is_deterministic_across_two_runs(tmp_path):
	design = make_design(tmp_path)
	a = data_out(tmp_path, "a")
	b = data_out(tmp_path, "b")
	hp.build_pack(design, a)
	hp.build_pack(design, b)
	assert (a / "MANIFEST.json").read_bytes() == (b / "MANIFEST.json").read_bytes()
	assert (a / "CHECKLIST.md").read_bytes() == (b / "CHECKLIST.md").read_bytes()
	assert (a / "results-template.json").read_bytes() == (b / "results-template.json").read_bytes()


def test_manifest_has_no_timestamps_or_absolute_paths(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	text = (out / "MANIFEST.json").read_text(encoding="utf-8")
	assert "timestamp" not in text.lower()
	assert "generated_at" not in text.lower()
	assert str(tmp_path) not in text
	assert ":\\" not in text and ":/" not in text


def test_tier_a_is_taken_from_the_design_report(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	tier_a = _manifest(out)["tier_a"]
	assert tier_a["verdict"] == "pass"
	assert tier_a["generator_verdict"] == "pass"
	names = {c["name"]: c["result"] for c in tier_a["checks"]}
	assert names["design-folder-name"] == "pass"
	assert names["example-fail"] == "fail"


def test_tier_a_not_reported_when_report_has_no_verdict_line(tmp_path):
	loss = LOSS_REPORT.replace("tier-a: pass\n", "")
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path, loss=loss), out)
	assert _manifest(out)["tier_a"]["verdict"] == "not-reported"


def test_known_losses_are_verbatim_from_lost_sections(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	losses = _manifest(out)["known_losses"]
	texts = [entry["text"] for entry in losses]
	assert "- events: ECL2.DAX has 3 blocks. No event is written (ENCR is empty). LOST." in texts
	assert "- text: 280 inline string payloads. No string is written (STRG is empty). LOST." in texts
	assert "  The PoR WALLDEF and 8X8D art is LOST. Walls show FRUA stone and wood." in texts
	assert {entry["section"] for entry in losses} == {"Not converted (lost)", "Walls"}


def test_known_losses_exclude_non_loss_sections(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	for entry in _manifest(out)["known_losses"]:
		assert "Start" != entry["section"]
		assert "start: bound" not in entry["text"]


def test_parse_loss_report_units():
	verdict, checks, losses = hp.parse_loss_report(LOSS_REPORT)
	assert verdict == "pass"
	assert [c["result"] for c in checks] == ["pass", "pass", "fail"]
	assert checks[0]["name"] == "design-folder-name"
	assert {e["section"] for e in losses} == {"Walls", "Not converted (lost)"}
	assert len(losses) == 4


# ---- checklist and results template ----------------------------------------

def test_checklist_default_route_is_start_cell_only(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	rows = _checklist_rows(out)
	assert len(rows) == 3  # V1 load, V2 start, V3 start-cell view
	assert rows[0].startswith("| V1 |")
	assert "x=15, y=4, facing 6 (W)" in rows[1]


def test_checklist_one_row_per_route_cell_plus_start(tmp_path):
	cells = [{"x": 3, "y": 7, "facing": 2, "note": "corridor"},
		{"x": 4, "y": 7, "facing": 2},
		{"x": 5, "y": 1, "facing": 0, "note": "dead end"}]
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, route_file=_route(tmp_path, cells))
	rows = _checklist_rows(out)
	# V1 load, V2 start, then one row per route cell
	assert len(rows) == 2 + len(cells)
	assert "x=3, y=7, facing 2 (E) (corridor)" in rows[2]
	assert "x=5, y=1, facing 0 (N) (dead end)" in rows[4]


def test_checklist_result_columns_are_empty(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	for row in _checklist_rows(out):
		cells = [c.strip() for c in row.strip().strip("|").split("|")]
		assert len(cells) == 5
		assert cells[3] == "" and cells[4] == ""


def test_checklist_has_measured_difference_column_and_not_prove_section(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	text = (out / "CHECKLIST.md").read_text(encoding="utf-8")
	assert "Measured difference (number or sentence)" in text
	assert "## What this does NOT prove" in text
	assert "\"looks fine\" is not a result" in text


def test_checklist_lists_views_by_name_and_sha_only(tmp_path):
	views = tmp_path / "views"
	p = _png(views / "room1.png", b"one")
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, views_dir=views)
	text = (out / "CHECKLIST.md").read_text(encoding="utf-8")
	assert "room1.png" in text
	assert hashlib.sha256(p.read_bytes()).hexdigest() in text


def test_checklist_names_the_route_view(tmp_path):
	views = tmp_path / "views"
	_png(views / "cell_a.png", b"a")
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, views_dir=views,
		route_file=_route(tmp_path, [{"x": 15, "y": 4, "facing": 6, "view": "cell_a.png"}]))
	rows = _checklist_rows(out)
	assert "`cell_a.png`" in rows[2]


def test_results_template_keys_match_checklist_steps(tmp_path):
	cells = [{"x": 1, "y": 1, "facing": 0}, {"x": 2, "y": 1, "facing": 2}]
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, route_file=_route(tmp_path, cells))
	steps_in_checklist = [r.split("|")[1].strip() for r in _checklist_rows(out)]
	tpl = json.loads((out / "results-template.json").read_text(encoding="utf-8"))
	assert [r["step"] for r in tpl["results"]] == steps_in_checklist == ["V1", "V2", "V3", "V4"]


def test_results_template_schema_and_fields(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	tpl = json.loads((out / "results-template.json").read_text(encoding="utf-8"))
	assert tpl["schema"] == "openua.por-handoff-results"
	assert tpl["schema_version"] == 1
	assert tpl["design"] == "POR2B20"
	assert set(tpl["design_files_sha256"]) == {"POR2B20.DSN/GAME001.DAT", "POR2B20.DSN/GEO002.DAT"}
	for r in tpl["results"]:
		assert set(r) == {"step", "check", "result", "measured_difference"}
		assert r["result"] == "not-run"
		assert r["measured_difference"] == ""


def test_readme_states_status_quo_and_return_path(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	text = (out / "README.md").read_text(encoding="utf-8")
	assert "Tier C (runtime)" in text and "NOT run" in text
	assert "results-template.json" in text
	assert "measured difference" in text.lower()
	assert len(text.splitlines()) <= 60


# ---- routes and views -------------------------------------------------------

def test_views_are_not_copied(tmp_path):
	views = tmp_path / "views"
	png = _png(views / "shot.png", b"retail-capture-bytes")
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, views_dir=views)
	assert not [p for p in out.rglob("*") if p.suffix.lower() == ".png"]
	shot_hash = hashlib.sha256(png.read_bytes()).hexdigest()
	for p in out.rglob("*"):
		if p.is_file():
			assert hashlib.sha256(p.read_bytes()).hexdigest() != shot_hash


def test_views_listed_in_manifest_with_name_and_sha_only(tmp_path):
	views = tmp_path / "views"
	png = _png(views / "b.png", b"bb")
	_png(views / "a.png", b"aa")
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, views_dir=views)
	listed = _manifest(out)["original_views"]
	assert [v["name"] for v in listed] == ["a.png", "b.png"]
	for v in listed:
		assert set(v) == {"name", "sha256"}
	assert listed[1]["sha256"] == hashlib.sha256(png.read_bytes()).hexdigest()


def test_design_folder_is_unchanged(tmp_path):
	design = make_design(tmp_path)
	before = tree_hashes(design)
	hp.build_pack(design, data_out(tmp_path), views_dir=None)
	assert tree_hashes(design) == before


def test_route_is_read_and_default_is_not_used(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out,
		route_file=_route(tmp_path, [{"x": 0, "y": 0, "facing": 4}]))
	cells = _manifest(out)["design"]["verification_cells"]
	assert cells == [{"x": 0, "y": 0, "facing": 4, "note": "", "view": None}]


def test_start_comes_from_manifest_used(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path, start=(2, 9, 4)), out)
	assert _manifest(out)["design"]["start"] == {"x": 2, "y": 9, "facing": 4}


def test_real_pack_from_area2_b20_has_tier_c_not_run(tmp_path):
	if not (REAL_DESIGN / "POR2B20.DSN").is_dir():
		pytest.skip("data/work/por-to-frua/area2-b20 not present on this machine")
	out = data_out(tmp_path, "area2-b20")
	hp.build_pack(REAL_DESIGN, out)
	m = _manifest(out)
	assert m["tier_c"] == "not-run"
	assert m["playable"] is False
	assert m["tier_a"]["verdict"] == "pass"
	assert tree_hashes(out / "design" / "POR2B20.DSN") == tree_hashes(REAL_DESIGN / "POR2B20.DSN")


# ---- refusals ---------------------------------------------------------------

def _refuses(design, out, **kw):
	with pytest.raises(hp.Refusal):
		hp.build_pack(design, out, **kw)
	assert not out.exists() or not any(out.iterdir())


def test_refuses_design_without_dsn_folder(tmp_path):
	design = make_design(tmp_path)
	for p in (design / "POR2B20.DSN").iterdir():
		p.unlink()
	(design / "POR2B20.DSN").rmdir()
	_refuses(design, data_out(tmp_path))


def test_refuses_dsn_without_game001(tmp_path):
	design = make_design(tmp_path, game=False)
	_refuses(design, data_out(tmp_path))


def test_refuses_dsn_without_geo(tmp_path):
	design = make_design(tmp_path, geo_name=None)
	_refuses(design, data_out(tmp_path))


def test_refuses_two_dsn_folders(tmp_path):
	design = make_design(tmp_path)
	other = design / "OTHER.DSN"
	other.mkdir()
	(other / "GAME001.DAT").write_bytes(b"\x00" * 388)
	(other / "GEO003.DAT").write_bytes(b"\x00")
	_refuses(design, data_out(tmp_path))


def test_refuses_nonempty_out(tmp_path):
	out = data_out(tmp_path)
	out.mkdir(parents=True)
	(out / "keep.txt").write_text("x", encoding="utf-8")
	with pytest.raises(hp.Refusal):
		hp.build_pack(make_design(tmp_path), out)
	assert (out / "keep.txt").read_text(encoding="utf-8") == "x"


def test_empty_existing_out_is_accepted(tmp_path):
	out = data_out(tmp_path)
	out.mkdir(parents=True)
	hp.build_pack(make_design(tmp_path), out)
	assert (out / "MANIFEST.json").is_file()


def test_refuses_out_without_data_ancestor(tmp_path):
	design = make_design(tmp_path)
	out = tmp_path / "pack"
	_refuses(design, out)


def test_refuses_out_inside_design_folder(tmp_path):
	design = make_design(tmp_path)
	out = design / "data" / "pack"
	with pytest.raises(hp.Refusal):
		hp.build_pack(design, out)
	assert not (design / "data").exists()


def test_refuses_retail_dax(tmp_path):
	design = make_design(tmp_path, extra={"POR2B20.DSN/GEO2.DAX": b"retail"})
	_refuses(design, data_out(tmp_path))


def test_refuses_retail_ovr(tmp_path):
	design = make_design(tmp_path, extra={"UA.OVR": b"retail"})
	_refuses(design, data_out(tmp_path))


def test_refuses_retail_exe(tmp_path):
	design = make_design(tmp_path, extra={"GAME.EXE": b"MZ"})
	_refuses(design, data_out(tmp_path))


def test_refuses_retail_sav_in_lowercase(tmp_path):
	design = make_design(tmp_path, extra={"POR2B20.DSN/savgama.sav": b"save"})
	_refuses(design, data_out(tmp_path))


def test_refuses_missing_loss_report(tmp_path):
	design = make_design(tmp_path, loss=None)
	_refuses(design, data_out(tmp_path))


def test_refuses_missing_manifest_used(tmp_path):
	design = make_design(tmp_path, used=False)
	_refuses(design, data_out(tmp_path))


def test_refuses_unbound_start_without_route(tmp_path):
	design = make_design(tmp_path, start=None)
	_refuses(design, data_out(tmp_path))


def test_unbound_start_with_route_is_allowed(tmp_path):
	design = make_design(tmp_path, start=None)
	out = data_out(tmp_path)
	hp.build_pack(design, out, route_file=_route(tmp_path, [{"x": 1, "y": 1, "facing": 2}]))
	assert _manifest(out)["design"]["start"] is None


@pytest.mark.parametrize("cells", [
	[{"x": 16, "y": 0, "facing": 0}],
	[{"x": 0, "y": -1, "facing": 0}],
	[{"x": 0, "y": 0, "facing": 1}],
	[{"x": True, "y": 0, "facing": 0}],
	[{"x": 0, "y": 0, "facing": 0, "zone": 3}],
	[{"x": 0, "y": 0, "facing": 0, "view": "missing.png"}],
	[],
])
def test_refuses_bad_route_cells(tmp_path, cells):
	route = _route(tmp_path, cells)
	_refuses(make_design(tmp_path), data_out(tmp_path), route_file=route)


def test_refuses_route_without_cells_key(tmp_path):
	p = tmp_path / "route.json"
	p.write_text(json.dumps({"cell": []}), encoding="utf-8")
	_refuses(make_design(tmp_path), data_out(tmp_path), route_file=p)


def test_refuses_route_that_is_not_json(tmp_path):
	p = tmp_path / "route.json"
	p.write_text("{not json", encoding="utf-8")
	_refuses(make_design(tmp_path), data_out(tmp_path), route_file=p)


def test_refuses_views_that_is_not_a_directory(tmp_path):
	_refuses(make_design(tmp_path), data_out(tmp_path), views_dir=tmp_path / "nope")


def test_refusal_exit_code_is_two_and_writes_nothing(tmp_path, capsys):
	design = make_design(tmp_path, extra={"X.DAX": b"x"})
	out = data_out(tmp_path)
	rc = hp.main(["--design", str(design), "--out", str(out)])
	assert rc == 2
	assert "refusal" in capsys.readouterr().err
	assert not out.exists()


def test_main_success_returns_zero(tmp_path):
	out = data_out(tmp_path)
	assert hp.main(["--design", str(make_design(tmp_path)), "--out", str(out)]) == 0
	assert (out / "MANIFEST.json").is_file()



# ---- observed-text events (--observed-events, T7.1) --------------------------
#
# Synthetic observed-events folders (the shape tools/por_observed_events.py writes), built in tmp_path.
# The real-data test reads data/work/por-observed-events/ when present and skips otherwise.

OBS_REAL = Path(TESTS, "..", "data", "work", "por-observed-events")

# The eight files of the default pack built by make_design() (the golden run before T7.1), sha256 each.
PINNED_DEFAULT = {
	"CHECKLIST.md": "71fa884895c34243999e787c8e9304e6def99e8ca20cf3444e761938eb97f861",
	"design/POR2B20.DSN/GAME001.DAT": "f758f2853128b0267d6e44f68c99d0b5be761a82acb274c6f1087759a9fb4421",
	"design/POR2B20.DSN/GEO002.DAT": "2bb2d740fc9c23e10aa68117209f5e301fbf2b593f5742651e4fc492f2f3150c",
	"MANIFEST.json": "10c4410fc1021a2379528a6487b6918f5572b3a947df0740dae3d04560261285",
	"README.md": "198020bf53259e93634379b18f79510ec0be2fa64ee8977809916eaee7d68415",
	"results-template.json": "44cc6a08718e03c914efe5bec65247132f8142c43fb66b3def1581804f1d4bf9",
	"source/loss-report.md": "615ca7b6acc3463ef234f6e32ce915203bbdb70165cbec3616fc436a9e5cdbb9",
	"source/manifest-used.json": "64dd3613d3d3785d764224071d00a3e40bd5311a65602597ea410908d0779f8c",
}

# Pre-change captures (T7.5, before the screen-class columns): the same synthetic fixtures packed by the
# tool as it was before the change. A sidecar without the screen-class fields must still pack to these bytes.
PINNED_OLD_SHARED = {
	"CHECKLIST-TIER-C.md": "382711b4d1b99c26fa58d731d3a9f2a5bc0595e99814662931205c4914c561b0",
	"CHECKLIST.md": "71fa884895c34243999e787c8e9304e6def99e8ca20cf3444e761938eb97f861",
	"MANIFEST.json": "d3893415668077dce0590f364dd69a9b816ecf34eeca30fb668c6bea33b9194c",
	"README.md": "f9446f11d5f5d6189185502e766d2bf75e98297f541b8d4a8e1ab8d3223597f0",
	"design/POR2B20.DSN/GAME001.DAT": "f758f2853128b0267d6e44f68c99d0b5be761a82acb274c6f1087759a9fb4421",
	"design/POR2B20.DSN/GEO002.DAT": "2bb2d740fc9c23e10aa68117209f5e301fbf2b593f5742651e4fc492f2f3150c",
	"observed/shared/design/POR2B20.DSN/GAME001.DAT": "f758f2853128b0267d6e44f68c99d0b5be761a82acb274c6f1087759a9fb4421",
	"observed/shared/design/POR2B20.DSN/GEO002.DAT": "2bb2d740fc9c23e10aa68117209f5e301fbf2b593f5742651e4fc492f2f3150c",
	"observed/shared/events-table.md": "97cb60c519927ad1e97a3825cb5974729db34953cbdb76f78491b605114c5e16",
	"observed/shared/loss-report.md": "4fc024ddd8b5b6fd2866b5801061515424288de2a18a7e1cc76ebb5840534275",
	"observed/shared/observed-events.json": "1796998de540eef23514f335271ff6d2547fe49663e8a08a5e6bcbca85a09930",
	"observed/shared/observed-events.md": "45632591df7213d5fe0d1ee68a5c72bab625f407db77e1bd2232251565e4cb41",
	"results-template.json": "f67d6591461bae79cc07616da8104c71af8e534f1db6bb2dfd87278c1fde11ac",
	"source/loss-report.md": "615ca7b6acc3463ef234f6e32ce915203bbdb70165cbec3616fc436a9e5cdbb9",
	"source/manifest-used.json": "64dd3613d3d3785d764224071d00a3e40bd5311a65602597ea410908d0779f8c",
}

PINNED_OLD_BOTH = {
	"CHECKLIST-TIER-C.md": "c1990f453eb2cf322747bee8ac365908b6b5cd0db29d06a70f31116c4e171986",
	"CHECKLIST.md": "71fa884895c34243999e787c8e9304e6def99e8ca20cf3444e761938eb97f861",
	"MANIFEST.json": "c011a4fe375e8b59723173f1ae274d49621aa76decde550891b59b9808f66fa8",
	"README.md": "f9446f11d5f5d6189185502e766d2bf75e98297f541b8d4a8e1ab8d3223597f0",
	"design/POR2B20.DSN/GAME001.DAT": "f758f2853128b0267d6e44f68c99d0b5be761a82acb274c6f1087759a9fb4421",
	"design/POR2B20.DSN/GEO002.DAT": "2bb2d740fc9c23e10aa68117209f5e301fbf2b593f5742651e4fc492f2f3150c",
	"observed/per-cell/design/POR2B20.DSN/GAME001.DAT": "f758f2853128b0267d6e44f68c99d0b5be761a82acb274c6f1087759a9fb4421",
	"observed/per-cell/design/POR2B20.DSN/GEO002.DAT": "2bb2d740fc9c23e10aa68117209f5e301fbf2b593f5742651e4fc492f2f3150c",
	"observed/per-cell/events-table.md": "dcd539eecca0b3db3d096bdece3746fede602c5f81a6203c456c6079f0faa073",
	"observed/per-cell/loss-report.md": "be1fea8b59b50772a4357a51ad3d12406ea20dc51c9587504e275feae8d16558",
	"observed/per-cell/observed-events.json": "3c9b493ed4c1bc63632370e7d1ceff279046ce6830ea362893cbaf9a5204869c",
	"observed/per-cell/observed-events.md": "45632591df7213d5fe0d1ee68a5c72bab625f407db77e1bd2232251565e4cb41",
	"observed/shared/design/POR2B20.DSN/GAME001.DAT": "f758f2853128b0267d6e44f68c99d0b5be761a82acb274c6f1087759a9fb4421",
	"observed/shared/design/POR2B20.DSN/GEO002.DAT": "2bb2d740fc9c23e10aa68117209f5e301fbf2b593f5742651e4fc492f2f3150c",
	"observed/shared/events-table.md": "97cb60c519927ad1e97a3825cb5974729db34953cbdb76f78491b605114c5e16",
	"observed/shared/loss-report.md": "4fc024ddd8b5b6fd2866b5801061515424288de2a18a7e1cc76ebb5840534275",
	"observed/shared/observed-events.json": "1796998de540eef23514f335271ff6d2547fe49663e8a08a5e6bcbca85a09930",
	"observed/shared/observed-events.md": "45632591df7213d5fe0d1ee68a5c72bab625f407db77e1bd2232251565e4cb41",
	"results-template.json": "b36be955cb2bd3b390ab396fe53810c80252b9d5ed70762eb8b628d9a989b20d",
	"source/loss-report.md": "615ca7b6acc3463ef234f6e32ce915203bbdb70165cbec3616fc436a9e5cdbb9",
	"source/manifest-used.json": "64dd3613d3d3785d764224071d00a3e40bd5311a65602597ea410908d0779f8c",
}


def _ev(index, value, text_id, string, cells, thin=False, label="observed-only"):
	"""One sidecar event. cells are PoR (x, y) pairs; frua_cells are (col, row) = (y, x)."""
	return {
		"index": index, "value": value, "text_id": text_id, "string": string,
		"cells_hooked": len(cells), "por_cells": [[x, y] for x, y in cells],
		"frua_cells": [[y, x] for x, y in cells], "ok_walks": 2, "label": label,
		"thin": thin, "hypothesis": True, "chars": len(string), "facings": [4],
		"cell_hook_value": index + 1, "generic_fragments_in_table": [], "packed_bytes": 40,
		"source_runs": ["fixture"], "specific_walks": 2, "transformations": [],
	}


def make_observed(root: Path, name: str = "obs", sharing=None, events=None, design_name: str = "POR2B20",
		tamper_sha: bool = False, overrides=None, extra=None) -> Path:
	"""A synthetic observed-events output folder: NAME.DSN at the root, the sidecar and the report."""
	obs = root / name
	dsn = obs / (design_name + ".DSN")
	dsn.mkdir(parents=True)
	(dsn / "GAME001.DAT").write_bytes(bytes(range(256)) + bytes(132))
	(dsn / "GEO002.DAT").write_bytes(b"FORM" + bytes(range(256)) * 50)
	files = {p.name: {"bytes": p.stat().st_size, "sha256": hp._sha256(p)} for p in sorted(dsn.iterdir())}
	if tamper_sha:
		files["GEO002.DAT"]["sha256"] = "0" * 64
	if events is None:
		events = [
			_ev(0, 17, 1, "YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD.", [(6, 10)], thin=True),
			_ev(1, 128, 2, "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", [(15, 4), (3, 3)]),
		]
	side = {
		"schema": "openua.por-observed-events", "schema_version": 1,
		"status": "OBSERVED-TEXT EVENT GENERATOR (fixture; playable: false)",
		"tool": "tools/por_observed_events.py", "hypothesis": True, "label": "observed-only",
		"playable": False, "tier_c": "not-run", "runtime_loaded": False, "engine_executed": False,
		"tier_a": "pass",
		"design": {"folder": design_name + ".DSN", "files": files},
		"events": events,
		"counts": {"events_built": len(events), "cells_hooked": sum(e["cells_hooked"] for e in events),
			"cells_not_converted": 1, "thin_events_kept": sum(1 for e in events if e["thin"])},
		"limits": {"events_used": len(events), "events_max": 100,
			"strg_body_used_bytes": 100, "strg_body_max_bytes": 6762},
		"not_converted": [{"value": 140, "cells": 1, "reason": "no ok cell", "detail": "no ok walk for this value"}],
		"strings_not_fitted": [],
		"limitations": ["Nothing was loaded or run by OpenUA."],
		"not_established": ["How an event id maps to ECL code (N1 in docs/por-event-conversion-options.md)."],
	}
	if sharing is not None:
		side["sharing"] = sharing
	side.update(overrides or {})
	(obs / "observed-events.json").write_text(json.dumps(side, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(obs / "observed-events.md").write_text("# Observed-text events (fixture)\n\ntier-a: pass\n\ntier-c: not-run\n",
		encoding="utf-8")
	for rel, data in (extra or {}).items():
		p = obs / rel
		p.parent.mkdir(parents=True, exist_ok=True)
		p.write_bytes(data)
	return obs


def _per_cell_events():
	return [
		_ev(0, 128, 2, "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", [(15, 4)]),
		_ev(1, 128, 2, "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", [(3, 3)]),
		_ev(2, 17, 1, "YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD.", [(6, 10)], thin=True),
	]


def _both(tmp_path: Path):
	shared = make_observed(tmp_path, "obs-shared", sharing=None)
	per_cell = make_observed(tmp_path, "obs-per-cell", sharing="per-cell", events=_per_cell_events())
	return shared, per_cell


def _tree_text(out: Path) -> str:
	return "\n".join(p.read_text(encoding="utf-8") for p in sorted(out.rglob("*"))
		if p.is_file() and p.suffix.lower() in (".md", ".json"))


def test_default_pack_is_byte_identical_to_the_pinned_golden(tmp_path):
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out)
	assert tree_hashes(out) == PINNED_DEFAULT
	assert "observed_events" not in _manifest(out)
	assert not (out / "observed").exists()
	assert not (out / hp.TIER_C_NAME).exists()
	assert "CHECKLIST-TIER-C" not in (out / "README.md").read_text(encoding="utf-8")


def test_empty_observed_list_is_the_default_pack(tmp_path):
	design = make_design(tmp_path)
	a = data_out(tmp_path, "a")
	b = data_out(tmp_path, "b")
	hp.build_pack(design, a)
	hp.build_pack(design, b, observed_dirs=[])
	assert tree_hashes(a) == tree_hashes(b)


def test_both_modes_are_packed_under_observed_folders(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared, per_cell])
	for mode in ("shared", "per-cell"):
		base = out / "observed" / mode
		for f in ("observed-events.json", "observed-events.md", "events-table.md", "loss-report.md"):
			assert (base / f).is_file(), f
		assert (base / "design" / "POR2B20.DSN" / "GAME001.DAT").is_file()
	assert (out / hp.TIER_C_NAME).is_file()
	m = _manifest(out)
	assert [x["mode"] for x in m["observed_events"]["modes"]] == ["per-cell", "shared"]
	assert m["observed_events"]["checklist"] == hp.TIER_C_NAME
	assert m["tier_c"] == "not-run"
	assert m["playable"] is False


def test_observed_design_and_sidecar_are_byte_copies(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared, per_cell])
	assert tree_hashes(out / "observed" / "shared" / "design" / "POR2B20.DSN") == \
		tree_hashes(shared / "POR2B20.DSN")
	assert tree_hashes(out / "observed" / "per-cell" / "design" / "POR2B20.DSN") == \
		tree_hashes(per_cell / "POR2B20.DSN")
	assert (out / "observed" / "per-cell" / "observed-events.json").read_bytes() == \
		(per_cell / "observed-events.json").read_bytes()
	assert (out / "observed" / "shared" / "observed-events.md").read_bytes() == \
		(shared / "observed-events.md").read_bytes()


def test_observed_files_are_listed_in_the_manifest_with_sha256(tmp_path):
	shared, _ = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared])
	listed = {f["path"]: f["sha256"] for f in _manifest(out)["files"]}
	for rel in ("observed/shared/events-table.md", "observed/shared/loss-report.md", hp.TIER_C_NAME,
			"observed/shared/design/POR2B20.DSN/GEO002.DAT"):
		assert rel in listed
		assert listed[rel] == hp._sha256(out / rel)


def test_events_table_has_value_string_cells_and_flags(tmp_path):
	shared, _ = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared])
	text = (out / "observed" / "shared" / "events-table.md").read_text(encoding="utf-8")
	assert "| Event | Value | Text id | String | Cells hooked | Observed-only | Thin |" in text
	assert "| 0 | 17 | 1 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD. | 1 | yes | yes |" in text
	assert "| 1 | 128 | 2 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | 2 | yes | no |" in text
	assert "playable: false" in text
	assert "Tier C: not-run" in text


def test_loss_report_carries_not_converted_and_limits(tmp_path):
	_, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[per_cell])
	text = (out / "observed" / "per-cell" / "loss-report.md").read_text(encoding="utf-8")
	assert "| 140 | 1 | no ok cell | no ok walk for this value |" in text
	assert "- Cells not converted: 1" in text
	assert "## Not established (verbatim from the sidecar)" in text
	assert "playable: false" in text and "Tier C: not-run" in text


def test_checklist_text_is_present_and_names_the_checks(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared, per_cell])
	text = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	for needle in ("FRUA_CELLSCAN", "FRUA_EVTPROBE", "text_id - 1", "once-only", "unhooked", "Look",
			"asymmetric corridor", "section 1b", "section 2", "docs/por-frua-event-hook.md",
			"Result (pass / fail / not-run)", "not-run", "Nothing in this pack has been run in OpenUA",
			"synthetic", "DOSBox-X"):
		assert needle in text, needle
	assert "Status: CHECKLIST, NOT RUN." in text
	assert "| C1 | 1 |" in text
	assert "| C8 | 2 |" in text  # the first group-2 row follows the seven synthetic steps


def test_checklist_claims_no_pass_and_results_stay_not_run(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared, per_cell])
	text = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	assert "passed" not in text.lower()
	assert "| pass |" not in text and "| fail |" not in text
	template = json.loads((out / "results-template.json").read_text(encoding="utf-8"))
	c_rows = [r for r in template["results"] if r["step"].startswith("C")]
	assert c_rows and all(r["result"] == "not-run" and r["measured_difference"] == "" for r in c_rows)
	assert all(r["result"] == "not-run" for r in template["results"])


def test_results_template_gains_tier_c_rows_only_with_the_flag(tmp_path):
	design = make_design(tmp_path)
	plain = data_out(tmp_path, "plain")
	hp.build_pack(design, plain)
	shared, _ = _both(tmp_path)
	with_obs = data_out(tmp_path, "with")
	hp.build_pack(design, with_obs, observed_dirs=[shared])
	base_steps = [r["step"] for r in json.loads((plain / "results-template.json").read_text())["results"]]
	steps = [r["step"] for r in json.loads((with_obs / "results-template.json").read_text())["results"]]
	assert steps[:len(base_steps)] == base_steps
	assert steps[len(base_steps)] == "C1"


def test_start_cell_hooked_or_not_is_stated_in_the_checklist(tmp_path):
	design = make_design(tmp_path)  # start PoR x=15, y=4, facing W
	hooked = make_observed(tmp_path, "hooked")  # event 1 is hooked to (15, 4)
	out = data_out(tmp_path, "hooked-out")
	hp.build_pack(design, out, observed_dirs=[hooked])
	assert "the manifest start cell (PoR x=15, y=4) is hooked by event 1" in \
		(out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	unhooked = make_observed(tmp_path, "unhooked", events=[_ev(0, 17, 1, "A NOTE.", [(6, 10)])])
	out2 = data_out(tmp_path, "unhooked-out")
	hp.build_pack(design, out2, observed_dirs=[unhooked])
	assert "the manifest start cell (PoR x=15, y=4) is not hooked in this design" in \
		(out2 / hp.TIER_C_NAME).read_text(encoding="utf-8")


def test_orientation_row_gives_the_expected_step_from_the_manifest_start(tmp_path):
	shared, _ = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared])
	text = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	# start PoR x=15, y=4 is FRUA row 15, col 4, facing W (6): a forward step changes row 15 -> 14
	assert "row changes from 15 to 14 and the other axis stays 4" in text


def test_observed_start_that_differs_from_the_design_start_is_refused(tmp_path):
	design = make_design(tmp_path)  # start x=15, y=4, facing 6
	other = make_observed(tmp_path, "other-start",
		overrides={"base_design": {"start": {"x": 2, "y": 9, "facing": 4}, "folder": "POR2B20.DSN"}})
	_refuses(design, data_out(tmp_path, "a"), observed_dirs=[other])
	same = make_observed(tmp_path, "same-start",
		overrides={"base_design": {"start": {"x": 15, "y": 4, "facing": 6}, "folder": "POR2B20.DSN"}})
	out = data_out(tmp_path, "b")
	hp.build_pack(design, out, observed_dirs=[same])
	assert _manifest(out)["observed_events"]["modes"][0]["design_start"] == {"x": 15, "y": 4, "facing": 6}


def _start_sidecar(root, name, start):
	"""An observed folder whose sidecar binds base_design.start to `start` (any shape, or None)."""
	return make_observed(root, name, overrides={"base_design": {"start": start, "folder": "POR2B20.DSN"}})


def test_list_form_start_matching_the_design_start_is_accepted(tmp_path):
	# por_observed_events writes [X, Y, F]; it must compare equal to the manifest's {x, y, facing}
	design = make_design(tmp_path)  # start x=15, y=4, facing 6
	obs = _start_sidecar(tmp_path, "list-same", [15, 4, 6])
	out = data_out(tmp_path)
	hp.build_pack(design, out, observed_dirs=[obs])
	assert _manifest(out)["observed_events"]["modes"][0]["design_start"] == {"x": 15, "y": 4, "facing": 6}


@pytest.mark.parametrize("start", [[14, 4, 6], [15, 4, 2], [15, 5, 6]])
def test_list_form_start_that_differs_is_refused_by_name(tmp_path, start):
	design = make_design(tmp_path)  # start x=15, y=4, facing 6
	obs = _start_sidecar(tmp_path, "list-other", start)
	out = data_out(tmp_path, "a")
	with pytest.raises(hp.Refusal, match="does not match the --design start"):
		hp.build_pack(design, out, observed_dirs=[obs])
	assert not out.exists() or not any(out.iterdir())


def test_null_observed_start_is_accepted(tmp_path):
	design = make_design(tmp_path)  # start x=15, y=4, facing 6
	obs = _start_sidecar(tmp_path, "null-start", None)
	out = data_out(tmp_path)
	hp.build_pack(design, out, observed_dirs=[obs])
	assert _manifest(out)["observed_events"]["modes"][0]["design_start"] is None


def test_dict_form_observed_start_is_compared_as_it_always_was(tmp_path):
	# The dict form {x, y, facing} passes through unconverted and compares by value, as before the list
	# conversion was added: equal is accepted, any differing field is refused by name.
	design = make_design(tmp_path)  # start x=15, y=4, facing 6
	same = _start_sidecar(tmp_path, "dict-same", {"x": 15, "y": 4, "facing": 6})
	out = data_out(tmp_path, "ok")
	hp.build_pack(design, out, observed_dirs=[same])
	assert _manifest(out)["observed_events"]["modes"][0]["design_start"] == {"x": 15, "y": 4, "facing": 6}
	for start in ({"x": 14, "y": 4, "facing": 6}, {"x": 15, "y": 4, "facing": 2}):
		bad = _start_sidecar(tmp_path, f"dict-other-{start['x']}-{start['facing']}", start)
		with pytest.raises(hp.Refusal, match="does not match the --design start"):
			hp.build_pack(design, data_out(tmp_path, f"bad-{start['x']}-{start['facing']}"), observed_dirs=[bad])


def test_unbound_observed_start_is_said_in_the_checklist(tmp_path):
	shared, _ = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared])
	text = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	assert "this design binds no start cell (sidecar base_design.start is null)" in text
	assert "In design/: forward step" in text


def test_no_absolute_paths_in_observed_outputs(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared, per_cell])
	text = _tree_text(out)
	assert str(tmp_path) not in text
	assert str(shared) not in text and str(per_cell) not in text
	assert ":\\" not in text and ":/" not in text


def test_observed_pack_is_deterministic_and_flag_order_does_not_matter(tmp_path):
	design = make_design(tmp_path)
	shared, per_cell = _both(tmp_path)
	a = data_out(tmp_path, "a")
	b = data_out(tmp_path, "b")
	hp.build_pack(design, a, observed_dirs=[shared, per_cell])
	hp.build_pack(design, b, observed_dirs=[per_cell, shared])
	assert tree_hashes(a) == tree_hashes(b)


def test_missing_observed_folder_is_refused_and_nothing_written(tmp_path):
	out = data_out(tmp_path)
	with pytest.raises(hp.Refusal, match="not a directory"):
		hp.build_pack(make_design(tmp_path), out, observed_dirs=[tmp_path / "nope"])
	assert not out.exists()


def test_observed_folder_without_sidecar_is_refused(tmp_path):
	shared, _ = _both(tmp_path)
	(shared / "observed-events.json").unlink()
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[shared])


def test_observed_folder_without_report_is_refused(tmp_path):
	shared, _ = _both(tmp_path)
	(shared / "observed-events.md").unlink()
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[shared])


def test_observed_sidecar_claiming_tier_c_or_playable_is_refused(tmp_path):
	design = make_design(tmp_path)
	_refuses(design, data_out(tmp_path, "a"),
		observed_dirs=[make_observed(tmp_path, "tier", overrides={"tier_c": "pass"})])
	_refuses(design, data_out(tmp_path, "b"),
		observed_dirs=[make_observed(tmp_path, "play", overrides={"playable": True})])
	_refuses(design, data_out(tmp_path, "c"),
		observed_dirs=[make_observed(tmp_path, "ran", overrides={"engine_executed": True})])


def test_observed_sidecar_with_wrong_schema_is_refused(tmp_path):
	obs = make_observed(tmp_path, "schema", overrides={"schema": "openua.other"})
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_observed_design_sha_mismatch_is_refused(tmp_path):
	obs = make_observed(tmp_path, "sha", tamper_sha=True)
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_observed_design_name_must_match_the_design(tmp_path):
	obs = make_observed(tmp_path, "name", design_name="POR9Z99")
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_observed_folder_with_retail_file_is_refused(tmp_path):
	obs = make_observed(tmp_path, "retail", extra={"base/POOL.DAX": b"\x00"})
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_two_folders_with_the_same_sharing_mode_are_refused(tmp_path):
	a = make_observed(tmp_path, "one", sharing="shared")
	b = make_observed(tmp_path, "two", sharing=None)
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[a, b])


def test_unknown_sharing_mode_is_refused(tmp_path):
	obs = make_observed(tmp_path, "mode", sharing="hybrid")
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_event_that_is_not_observed_only_is_refused(tmp_path):
	obs = make_observed(tmp_path, "label", events=[_ev(0, 17, 1, "A NOTE.", [(6, 10)], label="decoded")])
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_event_cells_must_match_its_count(tmp_path):
	ev = _ev(0, 17, 1, "A NOTE.", [(6, 10)])
	ev["cells_hooked"] = 2
	obs = make_observed(tmp_path, "count", events=[ev])
	_refuses(make_design(tmp_path), data_out(tmp_path), observed_dirs=[obs])


def test_out_inside_an_observed_folder_is_refused(tmp_path):
	obs = make_observed(tmp_path, "obs")
	_refuses(make_design(tmp_path), obs / "data" / "pack", observed_dirs=[obs])


def test_main_accepts_the_flag_twice_and_refuses_a_missing_folder(tmp_path, capsys):
	design = make_design(tmp_path)
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	rc = hp.main(["--design", str(design), "--out", str(out),
		"--observed-events", str(shared), "--observed-events", str(per_cell)])
	assert rc == 0
	assert (out / "observed" / "per-cell").is_dir() and (out / "observed" / "shared").is_dir()
	rc = hp.main(["--design", str(design), "--out", str(data_out(tmp_path, "x")),
		"--observed-events", str(tmp_path / "missing")])
	assert rc == 2
	assert "refusal" in capsys.readouterr().err


def test_real_observed_outputs_pack_with_tier_c_not_run(tmp_path):
	shared_dir = OBS_REAL / "area2-b20"
	per_cell_dir = OBS_REAL / "per-cell-t410"
	if not (shared_dir / "observed-events.json").is_file() or not (per_cell_dir / "observed-events.json").is_file():
		pytest.skip("data/work/por-observed-events not present on this machine")
	if not (REAL_DESIGN / "POR2B20.DSN").is_dir():
		pytest.skip("data/work/por-to-frua/area2-b20 not present on this machine")
	out = data_out(tmp_path, "area2-b20-events")
	hp.build_pack(REAL_DESIGN, out, observed_dirs=[shared_dir, per_cell_dir])
	m = _manifest(out)
	assert m["tier_c"] == "not-run" and m["playable"] is False
	modes = {x["mode"]: x for x in m["observed_events"]["modes"]}
	assert modes["shared"]["events_built"] == 18 and modes["shared"]["cells_hooked"] == 141
	assert modes["per-cell"]["events_built"] == 100 and modes["per-cell"]["cells_hooked"] == 100
	assert tree_hashes(out / "observed" / "shared" / "design" / "POR2B20.DSN") == \
		tree_hashes(shared_dir / "POR2B20.DSN")
	text = _tree_text(out)
	assert str(tmp_path) not in text and ":\\" not in text and ":/" not in text


# ---- screen-class fields (por_observed_events --screen-class) ---------------

SCREEN_NOTE = ("expect a combat/menu screen in the engine or original; the converted message is only the first "
	"screen; Tier C result for this event must not be read as a pass of the behaviour")
SCREEN_LINE = ("observed screen includes a combat/menu: the converted message is only the first screen; "
	"the engine behaviour of this value is not converted")


def _screened(ev, combat, menu):
	"""An event in the sidecar's real layout: the two flags nested in its screen_class object."""
	ev = dict(ev)
	ev["screen_class"] = {
		"classes": {"combat": int(combat), "map-view": 0, "menu": int(menu), "message": 1, "other": 0},
		"after_combat": int(combat), "after_menu": int(menu),
		"starts_combat_observed": combat, "menu_or_encounter_observed": menu,
	}
	return ev


def _screen_events():
	return [
		_screened(_ev(0, 17, 1, "YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD.", [(6, 10)], thin=True),
			False, False),
		_screened(_ev(1, 128, 2, "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", [(15, 4)]), False, True),
		_screened(_ev(2, 129, 3, "A GOBLIN WAVES A CLUB.", [(3, 3)]), True, False),
	]


SCREEN_OVERRIDES = {"screen_class": {"flagged_values": [128, 129], "loss_report": [
	{"value": 128, "events": [1], "line": SCREEN_LINE,
		"starts_combat_observed": False, "menu_or_encounter_observed": True},
	{"value": 129, "events": [2], "line": SCREEN_LINE,
		"starts_combat_observed": True, "menu_or_encounter_observed": False},
]}}


def _pack_observed(tmp_path: Path, observed_dirs: list, name: str = "pack") -> Path:
	out = data_out(tmp_path, name)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=observed_dirs)
	return out


def test_old_sidecar_shared_pack_is_byte_identical_to_the_pre_change_pins(tmp_path):
	shared, _ = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared])
	assert tree_hashes(out) == PINNED_OLD_SHARED


def test_old_sidecar_both_modes_pack_is_byte_identical_to_the_pre_change_pins(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = data_out(tmp_path)
	hp.build_pack(make_design(tmp_path), out, observed_dirs=[shared, per_cell])
	assert tree_hashes(out) == PINNED_OLD_BOTH


def test_fields_present_add_columns_flags_section_and_checklist_items(tmp_path):
	shared = make_observed(tmp_path, "obs-shared", events=_screen_events(), overrides=SCREEN_OVERRIDES)
	out = _pack_observed(tmp_path, [shared])
	mode = out / "observed" / "shared"
	table = (mode / "events-table.md").read_text(encoding="utf-8")
	assert "| Event | Value | Text id | String | Cells hooked | Observed-only | Thin | combat? | menu/encounter? |" in table
	assert "| 0 | 17 | 1 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD. | 1 | yes | yes | no | no |" in table
	assert "| 1 | 128 | 2 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | 1 | yes | no | no | yes |" in table
	assert "| 2 | 129 | 3 | A GOBLIN WAVES A CLUB. | 1 | yes | no | yes | no |" in table
	assert "2 event(s) flagged" in table
	readme = (out / "README.md").read_text(encoding="utf-8")
	assert "## Screen flags" in readme
	assert f"- shared, value 128 (events 1; menu or encounter observed): {SCREEN_NOTE}." in readme
	assert f"- shared, value 129 (events 2; starts combat observed): {SCREEN_NOTE}." in readme
	assert "value 17 (" not in readme
	checklist = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	assert checklist.count("is flagged (") == 2
	assert "shared: event 1 (value 128, text id 2) is flagged (menu or encounter observed)." in checklist
	assert "shared: event 2 (value 129, text id 3) is flagged (starts combat observed)." in checklist
	assert f"Flagged: {SCREEN_NOTE}." in checklist
	loss = (mode / "loss-report.md").read_text(encoding="utf-8")
	assert "## Observed screen class (verbatim from the sidecar)" in loss
	assert f"- value 129 (events 2): {SCREEN_LINE}" in loss
	template = json.loads((out / "results-template.json").read_text(encoding="utf-8"))
	assert any("is flagged (starts combat observed)" in r["check"] for r in template["results"])
	assert all(r["result"] == "not-run" for r in template["results"])
	assert "not-run" in readme
	assert _manifest(out)["tier_c"] == "not-run"


def test_sidecar_without_screen_fields_packs_without_the_new_parts(tmp_path):
	shared, per_cell = _both(tmp_path)
	out = _pack_observed(tmp_path, [shared, per_cell])
	for mode in ("shared", "per-cell"):
		base = out / "observed" / mode
		table = (base / "events-table.md").read_text(encoding="utf-8")
		assert "combat?" not in table and "menu/encounter?" not in table and "Screen flags" not in table
		assert "Observed screen class" not in (base / "loss-report.md").read_text(encoding="utf-8")
	readme = (out / "README.md").read_text(encoding="utf-8")
	assert "Screen flags" not in readme
	checklist = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	assert "is flagged" not in checklist and "Flagged:" not in checklist
	assert SCREEN_NOTE not in checklist and SCREEN_NOTE not in readme


def test_mixed_modes_get_columns_only_where_the_fields_exist(tmp_path):
	shared = make_observed(tmp_path, "obs-shared", events=_screen_events(), overrides=SCREEN_OVERRIDES)
	per_cell = make_observed(tmp_path, "obs-per-cell", sharing="per-cell", events=_per_cell_events())
	out = _pack_observed(tmp_path, [shared, per_cell])
	shared_table = (out / "observed" / "shared" / "events-table.md").read_text(encoding="utf-8")
	per_cell_table = (out / "observed" / "per-cell" / "events-table.md").read_text(encoding="utf-8")
	assert "| combat? | menu/encounter? |" in shared_table
	assert "combat?" not in per_cell_table
	readme = (out / "README.md").read_text(encoding="utf-8")
	assert "## Screen flags" in readme
	assert "- per-cell: this sidecar has no screen-class fields, so its screen flags are unknown (not flagged)." in readme
	assert f"- shared, value 128 (events 1; menu or encounter observed): {SCREEN_NOTE}." in readme
	checklist = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	assert "per-cell: event" not in checklist
	assert checklist.count("is flagged (") == 2


def test_events_without_the_flags_show_unknown_and_top_level_flags_are_read(tmp_path):
	events = _screen_events()
	events[0]["screen_class"] = None  # value absent from the screen-class JSON
	del events[2]["screen_class"]  # a top-level flag, as the tool's documentation words it
	events[2]["starts_combat_observed"] = True
	shared = make_observed(tmp_path, "obs-shared", events=events)
	out = _pack_observed(tmp_path, [shared])
	table = (out / "observed" / "shared" / "events-table.md").read_text(encoding="utf-8")
	assert "| 0 | 17 | 1 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD. | 1 | yes | yes | unknown | unknown |" in table
	assert "| 2 | 129 | 3 | A GOBLIN WAVES A CLUB. | 1 | yes | no | yes | unknown |" in table
	readme = (out / "README.md").read_text(encoding="utf-8")
	assert f"- shared, value 129 (events 2; starts combat observed): {SCREEN_NOTE}." in readme
	assert f"- shared, value 128 (events 1; menu or encounter observed): {SCREEN_NOTE}." in readme
	assert "value 17 (" not in readme
	checklist = (out / hp.TIER_C_NAME).read_text(encoding="utf-8")
	assert checklist.count("is flagged (") == 2
	assert "shared: event 1 (value 128, text id 2) is flagged (menu or encounter observed)." in checklist


def test_screen_helpers_are_silent_for_old_events():
	old = _per_cell_events()
	assert hp.build_screen_section([{"mode": "per-cell", "events": old}]) is None
	assert hp._carries_screen(old) is False
	assert hp._screen_flag({"screen_class": None}, hp.SCREEN_COMBAT) is None
	assert hp._screen_kinds(_screen_events()[2]) == ["starts combat observed"]
