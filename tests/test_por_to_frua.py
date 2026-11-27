"""Tests for tools/por_to_frua.py (Tier A: one PoR area -> one design folder).

Synthetic installs only, except the retail anchor tests, which skip when the
Pool of Radiance install is absent. The DAX/GEO writers come from test_por_map.py
and the ECL writers from test_por_ecl_strings.py, so the byte layout is the one
those files pin.
"""
import hashlib
import json
import os
import re
import struct
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_dsn_load_smoke as pls  # noqa: E402
import por_game001 as pg  # noqa: E402
import por_map as pm  # noqa: E402
import por_to_frua as pf  # noqa: E402
from dsn import ART_BLOCK  # noqa: E402
from geo import GEO_SIZE, Geo  # noqa: E402
from test_por_map import geo_raw, make_dax  # noqa: E402
from test_por_ecl_strings import ecl_block, ins, strop, EXIT, full_archives  # noqa: E402

RETAIL = Path("G:/Games/Pool of Radiance")
DATA_LEAF = "data"


# ---- synthetic map -----------------------------------------------------------

def _cell(x, y, over):
	"""(N, E, S, W, descriptor) of one synthetic cell, each wall (slot, door).
	Covers every door kind: open, solid, auto-door (1), locked (2), door 3."""
	if (x, y) in over:
		n, e, s, w = over[(x, y)]
		return n, e, s, w, 0
	n = e = s = w = (0, 0)
	if y == 0:
		n = (4, 0)
	if x == 15:
		e = (4, 0)
	if (x, y) == (3, 5):
		n = (2, 1)               # auto-door north
	if (x, y) == (7, 2):
		s = (6, 2)               # locked south
	if (x, y) == (10, 10):
		w = (14, 3)              # door 3 west
	desc = 0x21 if (x, y) == (1, 5) else 0
	return n, e, s, w, desc


def map_block(over=None):
	over = over or {}
	return geo_raw(lambda x, y: _cell(x, y, over))


def dax(over=None, block=20, raw=None):
	return make_dax([(block, raw if raw is not None else map_block(over))])


def make_install(root: Path, *, geo2=None, walldef2=False, ecl=False) -> Path:
	"""GOG-style POOLRAD folder with GEO1..GEO8.DAX (block 20 in each).
	Returns the POOLRAD folder, which is what --install is pointed at."""
	folder = root / "install" / "POOLRAD"
	folder.mkdir(parents=True)
	for n in range(1, 9):
		data = geo2 if (n == 2 and geo2 is not None) else dax()
		(folder / ("GEO%d.DAX" % n)).write_bytes(data)
	if walldef2:
		(folder / "WALLDEF2.DAX").write_bytes(make_dax([(1, bytes(780))]))
	if ecl:
		block = ecl_block(ins(0x11, strop(b"\x01\x02")) + EXIT)
		for name, data in full_archives(block).items():
			(folder / name).write_bytes(data)
	return folder


def tree(root: Path) -> dict:
	out = {}
	for dp, _d, files in os.walk(root):
		for f in files:
			p = Path(dp) / f
			out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
	return out


def out_dir(tmp_path: Path, name="out") -> Path:
	return tmp_path / DATA_LEAF / name


def gen(install, out, **kw):
	kw.setdefault("area", 2)
	kw.setdefault("block", 20)
	return pf.generate(install, out, **kw)


def check_status(ctx, cid):
	return next(c["status"] for c in ctx["checks"] if c["id"] == cid)


# ---- the happy path ------------------------------------------------------------

def test_generate_writes_design_folder_report_and_manifest(tmp_path):
	install = make_install(tmp_path)
	out = out_dir(tmp_path)
	ctx = gen(install, out, start_text="3,5,2")
	assert ctx["verdict"] == "pass"
	folder = out / "POR2B20.DSN"
	assert sorted(os.listdir(folder)) == ["GAME001.DAT", "GEO002.DAT"]
	assert (out / "loss-report.md").is_file()
	assert (out / "manifest-used.json").is_file()


def test_geo_file_is_exactly_the_engine_size(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2")
	assert (ctx["folder"] / "GEO002.DAT").stat().st_size == 12962 == GEO_SIZE


def test_game001_is_388_bytes_and_names_area_and_entry(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2")
	raw = (ctx["folder"] / "GAME001.DAT").read_bytes()
	assert len(raw) == 388
	fields = pg.parse_game001(raw)
	assert fields["start_area"] == 2
	assert fields["start_entry"] == 1
	assert fields["title"] == "PoR area 2 block 20 (map)"


def test_start_cell_is_written_and_reads_back_through_geo(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="15,4,6")
	geo = Geo.parse((ctx["folder"] / "GEO002.DAT").read_bytes())
	assert geo.entry_point(0) == (15, 4, 6)
	assert check_status(ctx, "start-readback") == "pass"


def test_placement_is_the_converter_placement(tmp_path):
	"""The generated area is por_map.build_openua_geo on the same cells: no new
	placement is invented (source x -> row, source y -> column)."""
	install = make_install(tmp_path)
	ctx = gen(install, out_dir(tmp_path), start_text="3,5,2")
	cells = pm.decode_gen1_geo(map_block())
	expect = pm.build_openua_geo(cells, (3, 5, 2)).build()
	assert (ctx["folder"] / "GEO002.DAT").read_bytes() == expect


def test_no_art_is_emitted_root_art_block_only(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2")
	geo = Geo.parse((ctx["folder"] / "GEO002.DAT").read_bytes())
	assert bytes(geo.hdr[4:14]) == ART_BLOCK
	assert "art: not emitted (option A)" in (out_dir(tmp_path) / "loss-report.md").read_text()


# ---- start: unbound, refused, reported ----------------------------------------

def test_unbound_start_claims_no_start_cell(tmp_path):
	out = out_dir(tmp_path)
	ctx = gen(make_install(tmp_path), out)
	assert ctx["start"] is None and ctx["start_source"] == "unbound"
	assert check_status(ctx, "start-readback") == "not-claimed"
	geo = Geo.parse((out / "POR2B20.DSN" / "GEO002.DAT").read_bytes())
	assert bytes(geo.hdr[14:17]) == b"\x00\x00\x00"       # entry 0 left zero
	assert ctx["verdict"] == "pass"


def test_unbound_start_is_stated_in_the_report_and_manifest(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path), out)
	report = (out / "loss-report.md").read_text()
	assert "start: unbound" in report
	used = json.loads((out / "manifest-used.json").read_text())
	assert used["start"] is None and used["start_source"] == "unbound"


def test_game001_readback_matches_written_area_when_unbound(tmp_path):
	out = out_dir(tmp_path)
	ctx = gen(make_install(tmp_path), out)
	assert check_status(ctx, "game001-readback") == "pass"
	assert pg.parse_game001((out / "POR2B20.DSN" / "GAME001.DAT").read_bytes())["start_area"] == 2


@pytest.mark.parametrize("text", ["16,0,2", "0,16,2", "-1,3,2", "3,-1,4"])
def test_start_outside_the_grid_is_refused(tmp_path, text):
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="outside the 16x16 grid"):
		gen(make_install(tmp_path), out, start_text=text)
	assert not out.exists()


@pytest.mark.parametrize("text", ["3,3,1", "3,3,8", "3,3,7"])
def test_start_with_a_non_engine_facing_is_refused(tmp_path, text):
	with pytest.raises(pf.Refusal, match="facing"):
		gen(make_install(tmp_path), out_dir(tmp_path), start_text=text)


@pytest.mark.parametrize("text", ["3,3", "a,b,c", "3,3,2,1", ""])
def test_malformed_start_is_refused(tmp_path, text):
	with pytest.raises(pf.Refusal):
		gen(make_install(tmp_path), out_dir(tmp_path), start_text=text)


def test_start_on_an_enclosed_wall_cell_is_refused_and_nothing_written(tmp_path):
	solid = ((5, 0), (5, 0), (5, 0), (5, 0))
	install = make_install(tmp_path, geo2=dax({(7, 7): solid}))
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="enclosed"):
		gen(install, out, start_text="7,7,2")
	assert not out.exists()


def test_start_with_no_unconditional_exit_is_reported_not_refused(tmp_path):
	locked = ((5, 2), (5, 2), (5, 2), (5, 2))
	install = make_install(tmp_path, geo2=dax({(12, 12): locked}))
	out = out_dir(tmp_path)
	ctx = gen(install, out, start_text="12,12,2")
	assert ctx["start_info"]["unconditional_exit"] is False
	assert "has an unconditional exit: no" in (out / "loss-report.md").read_text()


# ---- the override manifest ----------------------------------------------------

def _manifest(tmp_path, doc, name="m.json"):
	p = tmp_path / name
	p.write_text(json.dumps(doc) if not isinstance(doc, str) else doc, encoding="utf-8")
	return p


def test_manifest_start_is_applied_and_echoed(tmp_path):
	out = out_dir(tmp_path)
	man = _manifest(tmp_path, {"start": [3, 5, 2]})
	ctx = gen(make_install(tmp_path), out, manifest=man)
	assert ctx["start_source"] == "manifest"
	geo = Geo.parse((out / "POR2B20.DSN" / "GEO002.DAT").read_bytes())
	assert geo.entry_point(0) == (3, 5, 2)
	report = (out / "loss-report.md").read_text()
	assert "override: start = (x=3, y=5, facing east) from the manifest" in report


def test_manifest_wall_binding_is_applied_and_echoed(tmp_path):
	install = make_install(tmp_path)
	out = out_dir(tmp_path)
	man = _manifest(tmp_path, {"wall_bindings": {"4": 9}})
	gen(install, out, manifest=man)
	base_ctx = gen(install, out_dir(tmp_path, "base"))
	base = Geo.parse((base_ctx["folder"] / "GEO002.DAT").read_bytes())
	mapped = Geo.parse((out / "POR2B20.DSN" / "GEO002.DAT").read_bytes())
	changed = 0
	for a, b in zip(base.map, mapped.map):
		if a != b:
			assert (a & 0xF0) == (b & 0xF0)          # passability kept
			assert (a & 0x0F) == 4 and (b & 0x0F) == 9
			changed += 1
	assert changed > 0
	report = (out / "loss-report.md").read_text()
	assert "override: wall_bindings: PoR wall slot 4 written as FRUA texture nibble 9" in report


def test_manifest_unknown_key_is_refused_by_name(tmp_path):
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="'foo' is not supported"):
		gen(make_install(tmp_path), out, manifest=_manifest(tmp_path, {"foo": 1}))
	assert not out.exists()


@pytest.mark.parametrize("doc,msg", [
	({"wall_bindings": {"16": 3}}, "not a PoR wall slot"),
	({"wall_bindings": {"0": 3}}, "not a PoR wall slot"),
	({"wall_bindings": {"3": 0}}, "FRUA texture nibble 1..15"),
	({"wall_bindings": {"3": 16}}, "FRUA texture nibble 1..15"),
	({"wall_bindings": [1, 2]}, "must be an object"),
	({"start": [3, 5]}, "must be \\[X, Y, F\\]"),
	({"start": [3, 5, 3]}, "facing"),
	([1, 2, 3], "must be a JSON object"),
])
def test_manifest_bad_values_are_refused(tmp_path, doc, msg):
	with pytest.raises(pf.Refusal, match=msg):
		gen(make_install(tmp_path), out_dir(tmp_path), manifest=_manifest(tmp_path, doc))


def test_manifest_malformed_json_is_refused(tmp_path):
	with pytest.raises(pf.Refusal, match="manifest unreadable"):
		gen(make_install(tmp_path), out_dir(tmp_path), manifest=_manifest(tmp_path, "{not json"))


def test_start_given_by_both_cli_and_manifest_is_refused(tmp_path):
	man = _manifest(tmp_path, {"start": [3, 5, 2]})
	with pytest.raises(pf.Refusal, match="both by --start and by the manifest"):
		gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2", manifest=man)


def test_manifest_used_records_exactly_what_was_applied(tmp_path):
	out = out_dir(tmp_path)
	man = _manifest(tmp_path, {"start": [3, 5, 2], "wall_bindings": {"5": 7}})
	gen(make_install(tmp_path), out, manifest=man)
	used = json.loads((out / "manifest-used.json").read_text())
	assert used["start"] == {"x": 3, "y": 5, "facing": 2}
	assert used["wall_bindings"] == {"5": 7}
	assert len(used["overrides"]) == 2
	assert used["playable"] is False


# ---- loss report -------------------------------------------------------------

def test_every_used_wall_slot_is_an_unverified_binding(tmp_path):
	out = out_dir(tmp_path)
	ctx = gen(make_install(tmp_path), out, start_text="3,5,2")
	report = (out / "loss-report.md").read_text()
	used = pf.slot_counts(pm.decode_gen1_geo(map_block()))
	assert len(ctx["wall_lines"]) == len(used) > 0
	assert report.count("unverified binding") == len(used)
	assert "art: not emitted (option A)" in report


def test_report_lists_events_strings_monsters_items_as_lost(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path), out, start_text="3,5,2")
	report = (out / "loss-report.md").read_text()
	for phrase in ("## Not converted (lost)", "monsters and encounters: not counted",
				   "items, treasure, shops: not counted", "music: not converted",
				   "Plane-2 descriptor", "transitions: none"):
		assert phrase in report, phrase


def test_report_counts_ecl_blocks_and_strings_when_archive_present(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path, ecl=True), out, start_text="3,5,2")
	report = (out / "loss-report.md").read_text()
	assert "ECL2.DAX has 1 blocks (1 ok)" in report
	assert "inline string payloads in the whole ECL2.DAX census" in report


def test_report_says_not_counted_when_ecl_is_absent(tmp_path):
	out = out_dir(tmp_path)
	ctx = gen(make_install(tmp_path, ecl=False), out, start_text="3,5,2")
	assert ctx["ecl"]["counted"] is False
	assert "events and text: not counted" in (out / "loss-report.md").read_text()


def test_candidate_wall_table_counted_when_walldef_present(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path, walldef2=True), out, start_text="3,5,2")
	assert "WALLDEF2.DAX has 1 blocks (1 rowed, 0 flagged), 1 rowed records" in \
		(out / "loss-report.md").read_text()


def test_candidate_wall_table_not_counted_when_walldef_absent(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path), out, start_text="3,5,2")
	assert "candidate table: not counted" in (out / "loss-report.md").read_text()


def test_report_states_the_placement_and_the_16x16_size(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path), out, start_text="3,5,2")
	report = (out / "loss-report.md").read_text()
	assert "source x -> FRUA row, source y -> FRUA column" in report
	assert "16x16" in report and "No 24x24 placement" in report


def test_report_and_manifest_are_path_free_and_timestamp_free(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path), out, start_text="3,5,2")
	for name in ("loss-report.md", "manifest-used.json"):
		text = (out / name).read_text()
		assert str(tmp_path) not in text
		assert "C:" not in text and "/tmp" not in text
		assert re.search(r"\b20\d\d-\d\d-\d\d\b", text) is None


# ---- determinism and read-only install ---------------------------------------

def test_two_runs_are_byte_identical(tmp_path):
	install = make_install(tmp_path)
	man = _manifest(tmp_path, {"wall_bindings": {"4": 9}})
	a = gen(install, out_dir(tmp_path, "a"), start_text="3,5,2", manifest=man)
	b = gen(install, out_dir(tmp_path, "b"), start_text="3,5,2", manifest=man)
	assert tree(out_dir(tmp_path, "a")) == tree(out_dir(tmp_path, "b"))
	assert a["verdict"] == b["verdict"] == "pass"


def test_install_is_never_written(tmp_path):
	install = make_install(tmp_path, walldef2=True, ecl=True)
	before = tree(install.parent)
	gen(install, out_dir(tmp_path), start_text="3,5,2")
	assert tree(install.parent) == before


def test_output_inside_install_is_refused(tmp_path):
	install = make_install(tmp_path)
	with pytest.raises(pf.Refusal, match="inside the install"):
		gen(install, install / "data" / "x", start_text="3,5,2")
	assert not (install / "data").exists()


# ---- output location and emptiness -----------------------------------------

def test_output_must_lie_inside_a_data_folder(tmp_path):
	out = tmp_path / "elsewhere" / "out"
	with pytest.raises(pf.Refusal, match="inside a folder named 'data'"):
		gen(make_install(tmp_path), out, start_text="3,5,2")
	assert not out.exists()


def test_data_ancestor_at_any_depth_is_accepted(tmp_path):
	out = tmp_path / DATA_LEAF / "work" / "deep" / "out"
	ctx = gen(make_install(tmp_path), out, start_text="3,5,2")
	assert ctx["verdict"] == "pass"


def test_output_folder_must_be_empty(tmp_path):
	out = out_dir(tmp_path)
	out.mkdir(parents=True)
	(out / "keep.txt").write_text("not ours")
	with pytest.raises(pf.Refusal, match="not empty"):
		gen(make_install(tmp_path), out, start_text="3,5,2")
	assert (out / "keep.txt").read_text() == "not ours"
	assert sorted(os.listdir(out)) == ["keep.txt"]


def test_output_that_is_a_file_is_refused(tmp_path):
	out = out_dir(tmp_path)
	out.parent.mkdir(parents=True)
	out.write_text("a file")
	with pytest.raises(pf.Refusal, match="not a folder"):
		gen(make_install(tmp_path), out, start_text="3,5,2")


# ---- negative controls: source and arguments ----------------------------------

@pytest.mark.parametrize("area", [0, 9, -1])
def test_area_out_of_range_is_refused_and_writes_nothing(tmp_path, area):
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="--area must be 1..8"):
		gen(make_install(tmp_path), out, area=area)
	assert not out.exists()


def test_area_without_a_geo_file_is_refused(tmp_path):
	install = make_install(tmp_path)
	(install / "GEO8.DAX").unlink()
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="no GEO8.DAX"):
		gen(install, out, area=8)
	assert not out.exists()


@pytest.mark.parametrize("block", [99, 256, -1])
def test_block_out_of_range_or_absent_is_refused(tmp_path, block):
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal):
		gen(make_install(tmp_path), out, block=block, start_text="3,5,2")
	assert not out.exists()


def test_corrupt_block_wrong_size_is_refused_and_nothing_written(tmp_path):
	bad = geo_raw()[:-1]                               # 1025 bytes, not 1026
	install = make_install(tmp_path, geo2=dax(raw=bad))
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match="not a valid Gen1 GEO block"):
		gen(install, out, start_text="3,5,2")
	assert not out.exists()


def test_corrupt_block_bad_size_field_is_refused(tmp_path):
	raw = bytearray(map_block())
	struct.pack_into("<H", raw, 0, 1000)               # size field must be 1024
	install = make_install(tmp_path, geo2=dax(raw=bytes(raw)))
	with pytest.raises(pf.Refusal, match="size field is 1000"):
		gen(install, out_dir(tmp_path), start_text="3,5,2")


def test_truncated_dax_is_refused(tmp_path):
	install = make_install(tmp_path, geo2=dax()[:-7])
	with pytest.raises(pf.Refusal, match="not a valid Gen1 GEO block|DAX"):
		gen(install, out_dir(tmp_path), start_text="3,5,2")


def test_missing_install_folder_is_refused(tmp_path):
	with pytest.raises(pf.Refusal, match="not a folder"):
		gen(tmp_path / "nowhere", out_dir(tmp_path), start_text="3,5,2")


# ---- the check set and the verdict -------------------------------------------

def test_loader_equivalent_checks_pass_on_the_written_folder(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2")
	assert pls.validate_folder(ctx["folder"])["verdict"] == "pass"
	ids = {c["id"] for c in ctx["checks"]}
	for cid in ("geo-size:GEO002.DAT", "geo-parse:GEO002.DAT", "game001-readback",
				"geo-round-trip", "geo-matches-built", "start-readback", "files-exact"):
		assert cid in ids, cid


def test_a_tampered_game001_fails_the_readback(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2")
	game = ctx["folder"] / "GAME001.DAT"
	raw = bytearray(game.read_bytes())
	raw[48] = 3                                        # start area now 3, GEO2 is named
	game.write_bytes(bytes(raw))
	checks = pf.verify_folder(ctx["folder"], 2, (3, 5, 2), "PoR area 2 block 20 (map)",
							  (ctx["folder"] / "GEO002.DAT").read_bytes())
	assert pf.tier_verdict(checks) == "fail"
	assert next(c for c in checks if c["id"] == "game001-readback")["status"] == "fail"


def test_a_truncated_geo_fails_the_size_check(tmp_path):
	ctx = gen(make_install(tmp_path), out_dir(tmp_path), start_text="3,5,2")
	geo = ctx["folder"] / "GEO002.DAT"
	geo.write_bytes(geo.read_bytes()[:-1])
	checks = pf.verify_folder(ctx["folder"], 2, (3, 5, 2), "PoR area 2 block 20 (map)",
							  b"")
	assert next(c for c in checks if c["id"] == "geo-size:GEO002.DAT")["status"] == "fail"
	assert pf.tier_verdict(checks) == "fail"


def test_loader_failure_is_a_tier_a_fail_with_exit_1(tmp_path, monkeypatch, capsys):
	def fake(folder):
		return {"verdict": "fail", "checks": [
			{"id": "geo-parse:GEO002.DAT", "status": "fail", "detail": "forced", "source": "x"}],
			"start_area": 2, "start_entry": 1}
	monkeypatch.setattr(pls, "validate_folder", fake)
	code = pf.main(["--install", str(make_install(tmp_path)), "--area", "2", "--block", "20",
					"--start", "3,5,2", "--out", str(out_dir(tmp_path))])
	assert code == 1
	assert "tier-a: fail (failed: geo-parse:GEO002.DAT)" in capsys.readouterr().out
	assert (out_dir(tmp_path) / "POR2B20.DSN" / "GAME001.DAT").is_file()


def test_status_line_and_playable_false_are_printed(tmp_path, capsys):
	code = pf.main(["--install", str(make_install(tmp_path)), "--area", "2", "--block", "20",
					"--start", "3,5,2", "--out", str(out_dir(tmp_path))])
	out = capsys.readouterr().out
	assert code == 0
	assert "tier-a: pass" in out
	assert "playable: false" in out
	assert "start: bound x=3 y=5 facing east" in out


def test_cli_refusal_exits_2_and_prints_the_reason(tmp_path, capsys):
	out = out_dir(tmp_path)
	code = pf.main(["--install", str(make_install(tmp_path)), "--area", "9", "--block", "20",
					"--out", str(out)])
	assert code == 2
	assert "refused" in capsys.readouterr().err
	assert not out.exists()


def test_design_name_is_within_the_dsn_name_rule():
	assert pf.design_name(2, 20) == "POR2B20"
	assert pf.design_name(8, 255) == "POR8B255"
	assert len(pf.design_name(8, 255)) <= 8
	assert pm.DSN_NAME_RE.fullmatch(pf.design_name(8, 255))


# ---- retail anchor (skips when the install is absent) -------------------------

@pytest.mark.skipif(not RETAIL.is_dir(), reason="retail Pool of Radiance install not present")
def test_retail_area2_block20_start_15_4_6_passes_tier_a(tmp_path):
	dax_path = next(p for p in (RETAIL / "GEO2.DAX", RETAIL / "POOLRAD" / "GEO2.DAX")
					if p.is_file())
	before = hashlib.sha256(dax_path.read_bytes()).hexdigest()
	out = tmp_path / DATA_LEAF / "real"
	ctx = pf.generate(RETAIL, out, area=2, block=20, start_text="15,4,6")
	assert ctx["verdict"] == "pass"
	assert check_status(ctx, "start-readback") == "pass"
	assert check_status(ctx, "game001-readback") == "pass"
	assert hashlib.sha256(dax_path.read_bytes()).hexdigest() == before
	assert pls.validate_folder(ctx["folder"])["verdict"] == "pass"


# ---- art_sets: the optional manifest key (per-area wall sets) -------------------

def test_load_manifest_without_art_sets_has_none(tmp_path):
	assert pf.load_manifest(None)["art_sets"] is None
	assert pf.load_manifest(_manifest(tmp_path, {"wall_bindings": {"1": 3}}))["art_sets"] is None


def test_art_sets_are_written_to_hdr_4_6_and_the_rest_of_art_block_is_kept(tmp_path):
	out = out_dir(tmp_path)
	ctx = gen(make_install(tmp_path), out, manifest=_manifest(tmp_path, {"art_sets": [5, 12, 13]}))
	geo = Geo.parse((ctx["folder"] / "GEO002.DAT").read_bytes())
	assert bytes(geo.hdr[4:7]) == bytes([5, 12, 13])
	assert bytes(geo.hdr[7:14]) == bytes(ART_BLOCK[3:])
	used = json.loads((out / "manifest-used.json").read_text(encoding="utf-8"))
	assert used["art_sets"] == [5, 12, 13]
	report = (out / "loss-report.md").read_text(encoding="utf-8")
	assert "override: art_sets: HDR[4..6] = FRUA wall sets 5, 12, 13 from the manifest" in report
	assert "HDR[4..6] is the manifest's art_sets 5, 12, 13 (groups 0, 1, 2)" in report


def test_art_set_nibble_names_its_group_and_set_in_the_report(tmp_path):
	out = out_dir(tmp_path)
	man = _manifest(tmp_path, {"wall_bindings": {"4": 6}, "art_sets": [5, 12, 13]})
	gen(make_install(tmp_path), out, manifest=man)
	report = (out / "loss-report.md").read_text(encoding="utf-8")
	assert "FRUA texture nibble 6: group 1 (HDR[5] = root set 12), facet 0" in report


def test_manifest_without_art_sets_keeps_the_root_art_block_and_no_art_key(tmp_path):
	out = out_dir(tmp_path)
	gen(make_install(tmp_path), out, manifest=_manifest(tmp_path, {"wall_bindings": {"4": 9}}))
	assert "art_sets" not in json.loads((out / "manifest-used.json").read_text(encoding="utf-8"))
	geo = Geo.parse((out / "POR2B20.DSN" / "GEO002.DAT").read_bytes())
	assert bytes(geo.hdr[4:14]) == bytes(ART_BLOCK)


@pytest.mark.parametrize("doc,msg", [
	({"wall_bindings": {"1": 3}, "art_sets": [5, 12]}, "must be \\[A, B, C\\]"),
	({"wall_bindings": {"1": 3}, "art_sets": "5,12,13"}, "must be \\[A, B, C\\]"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 12, "13"]}, "must be \\[A, B, C\\]"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 12, True]}, "must be \\[A, B, C\\]"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 12, 17]}, "every id must be a FRUA wall-set id 1..16"),
	({"wall_bindings": {"1": 3}, "art_sets": [0, 12, 13]}, "every id must be a FRUA wall-set id 1..16"),
	({"wall_bindings": {"1": 3}, "art_sets": [5, 5, 1]}, "three different sets"),
])
def test_art_sets_bad_values_are_refused_by_name_and_nothing_is_written(tmp_path, doc, msg):
	out = out_dir(tmp_path)
	with pytest.raises(pf.Refusal, match=msg):
		gen(make_install(tmp_path), out, manifest=_manifest(tmp_path, doc))
	assert not out.exists()


def test_build_area_without_art_sets_is_the_plain_art_block_header(tmp_path):
	cells = pf.read_source_block(make_install(tmp_path), 2, 20)["cells"]
	plain = pf.build_area(cells, None, {}).build()
	assert plain == pf.build_area(cells, None, {}, None).build()
	assert bytes(Geo.parse(plain).hdr[4:14]) == bytes(ART_BLOCK)
	assert pf.binding_sets(None) == (5, 8, 1)


def test_build_area_with_art_sets_changes_only_hdr_4_to_6(tmp_path):
	cells = pf.read_source_block(make_install(tmp_path), 2, 20)["cells"]
	plain = Geo.parse(pf.build_area(cells, None, {}).build())
	ch = Geo.parse(pf.build_area(cells, None, {}, (5, 12, 13)).build())
	assert bytes(ch.hdr[4:7]) == bytes([5, 12, 13])
	assert ch.hdr[:4] == plain.hdr[:4] and ch.hdr[7:] == plain.hdr[7:]
	assert ch.map == plain.map and ch.encr == plain.encr and ch.strg == plain.strg


# ---- OPT-IN candidate: door flag 2 as passability N (default stays 15) --------------

def _diff_offsets(a: bytes, b: bytes):
	assert len(a) == len(b)
	return [i for i in range(len(a)) if a[i] != b[i]]


def test_flag2_candidate_changes_only_the_locked_edge_bytes(tmp_path):
	inst = make_install(tmp_path)
	d = gen(inst, out_dir(tmp_path, "default"))
	c = gen(inst, out_dir(tmp_path, "cand"), flag2_passability=2)
	a = (d["folder"] / "GEO002.DAT").read_bytes()
	b = (c["folder"] / "GEO002.DAT").read_bytes()
	assert len(a) == len(b) == GEO_SIZE
	diffs = _diff_offsets(a, b)
	# The synthetic map has one door-2 edge (passability 15 by default) and one door-3 edge.
	assert len(diffs) == 1
	old, new = a[diffs[0]], b[diffs[0]]
	assert old >> 4 == 15 and new >> 4 == 2
	assert old & 15 == new & 15            # the texture nibble is kept
	assert check_status(c, "geo-matches-built") == "pass"
	assert check_status(c, "geo-round-trip") == "pass"


def test_flag2_default_is_the_same_as_passing_none(tmp_path):
	inst = make_install(tmp_path)
	a = gen(inst, out_dir(tmp_path, "a"))
	b = gen(inst, out_dir(tmp_path, "b"), flag2_passability=None)
	assert (a["folder"] / "GEO002.DAT").read_bytes() == (b["folder"] / "GEO002.DAT").read_bytes()


def test_flag2_candidate_is_echoed_and_default_is_silent(tmp_path):
	inst = make_install(tmp_path)
	d = gen(inst, out_dir(tmp_path, "default"))
	c = gen(inst, out_dir(tmp_path, "cand"), flag2_passability=2)
	dr = (out_dir(tmp_path, "default") / "loss-report.md").read_text(encoding="utf-8")
	cr = (out_dir(tmp_path, "cand") / "loss-report.md").read_text(encoding="utf-8")
	assert "OPT-IN" not in dr and "OPT-IN" not in (out_dir(tmp_path, "default") / "manifest-used.json").read_text(encoding="utf-8")
	assert "door flag 2 (locked) is encoded as passability 15 (por_map default)" in dr
	assert "door flag 2 (locked) is encoded as passability 2 (OPT-IN candidate; default 15)" in cr
	man = (out_dir(tmp_path, "cand") / "manifest-used.json").read_text(encoding="utf-8")
	assert "candidate (OPT-IN, not the default): door flag 2 written as FRUA passability 2 instead of 15" in man
	assert c["flag2_passability"] == 2 and d["flag2_passability"] is None


@pytest.mark.parametrize("bad", [-1, 16])
def test_flag2_candidate_out_of_range_is_refused_and_writes_nothing(tmp_path, bad):
	inst = make_install(tmp_path)
	out = out_dir(tmp_path, "bad")
	with pytest.raises(pf.Refusal):
		gen(inst, out, flag2_passability=bad)
	assert not out.exists()


def test_flag2_cli_option_is_opt_in(tmp_path, capsys):
	inst = make_install(tmp_path)
	assert pf.main(["--install", str(inst), "--area", "2", "--block", "20",
					"--out", str(out_dir(tmp_path, "cli-default"))]) == 0
	assert pf.main(["--install", str(inst), "--area", "2", "--block", "20",
					"--out", str(out_dir(tmp_path, "cli-cand")),
					"--candidate-flag2-passable", "2"]) == 0
	assert "OPT-IN" not in (out_dir(tmp_path, "cli-default") / "loss-report.md").read_text(encoding="utf-8")
	assert "OPT-IN" in (out_dir(tmp_path, "cli-cand") / "loss-report.md").read_text(encoding="utf-8")
