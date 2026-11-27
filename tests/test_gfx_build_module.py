"""Tests for tools/gfx_build_module.py (P10: one reproducible module-art build).

Synthetic tests (always run) mock the heavy steps and check the orchestration: step expansion, config
checks, output folders, BUILD.json, dry-run, the determinism comparison. Real tests read the stock DISK2
(OPENUA_FRUA_DOS) and the PoR install (OPENUA_POR_INSTALL, the folder that holds POOLRAD) and build areas 3
and 5 into a folder under data/work, which is removed afterwards. They skip when those are absent.
Nothing is written under the installs or the DOS work copy.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import gfx_build_module as gbm  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS", "")
POR = os.environ.get("OPENUA_POR_INSTALL", "")
REAL_OK = bool(FRUA and POR) and (Path(FRUA) / "DISK2" / "8X8DC.TLB").is_file() \
	and any(Path(POR, "POOLRAD").glob("WALLDEF*.DAX"))
needs_install = pytest.mark.skipif(not REAL_OK, reason="needs OPENUA_FRUA_DOS and OPENUA_POR_INSTALL")


def _sha(p: Path) -> str:
	return hashlib.sha256(p.read_bytes()).hexdigest()


def _scratch(tag: str) -> Path:
	d = ROOT / "data" / "work" / "gfx-p10" / ("pytest-%s-%s" % (tag, uuid.uuid4().hex[:8]))
	d.mkdir(parents=True, exist_ok=False)
	return d


@pytest.fixture
def cfg():
	return gbm.load_config(gbm.DEFAULT_CONFIG)


# ---------------------------------------------------------------- pure helpers

def test_git_blob_sha1_matches_git_hash_object():
	# `printf 'hello\n' | git hash-object --stdin`
	scratch = ROOT / "data" / "work" / "gfx-p10"
	scratch.mkdir(parents=True, exist_ok=True)
	p = scratch / ("blob-%s.txt" % uuid.uuid4().hex[:8])
	try:
		p.write_bytes(b"hello\n")
		assert gbm.git_blob_sha1(p) == "ce013625030ba8dba906f756967f9e9ca394464a"
	finally:
		p.unlink(missing_ok=True)


def test_expand_steps_pulls_in_dependencies_in_order():
	assert gbm.expand_steps(["package"]) == ["walls", "backdrop", "combat", "pictures", "package"]
	assert gbm.expand_steps(["walls"]) == ["walls"]
	assert gbm.expand_steps(["pictures", "backdrop"]) == ["backdrop", "pictures"]
	assert gbm.expand_steps(list(gbm.STEPS)) == list(gbm.STEPS)


def test_parse_steps_and_areas(cfg):
	assert gbm.parse_steps(None) == list(gbm.STEPS)
	assert gbm.parse_steps("all") == list(gbm.STEPS)
	assert gbm.parse_steps("walls, package") == ["walls", "package"]
	with pytest.raises(gbm.Refusal):
		gbm.parse_steps("walls,paint")
	assert gbm.parse_areas(None, cfg) == [1, 2, 3, 4, 5, 6, 8, 7]
	assert gbm.parse_areas("3,5", cfg) == [3, 5]
	with pytest.raises(gbm.Refusal):
		gbm.parse_areas("3,9", cfg)
	with pytest.raises(gbm.Refusal):
		gbm.parse_areas("3,3", cfg)
	with pytest.raises(gbm.Refusal):
		gbm.parse_areas("x", cfg)


def test_build_root_forms_longest_first_and_normalise_one_form_only():
	root = ROOT / "data" / "work" / "gfx-p10" / "full-1"
	forms = gbm.build_root_forms(root)
	assert forms == sorted(forms, key=len, reverse=True)
	assert root.resolve().as_posix() in forms
	assert "data/work/gfx-p10/full-1" in forms
	raw = ("%s/x data/work/gfx-p10/full-1-rerun/y" % root.resolve().as_posix()).encode()
	assert gbm._normalise(raw, root) == b"<BUILD>/x data/work/gfx-p10/full-1-rerun/y"


# ---------------------------------------------------------------- config

def test_shipped_config_is_complete(cfg):
	assert sorted(int(k) for k in cfg["areas"]) == [1, 2, 3, 4, 5, 6, 7, 8]
	a2 = cfg["areas"]["2"]
	assert a2["mode"] == "cropped" and a2["swap"] == [[11, 14]] and a2["group_blocks"] == [2, 4, 1]
	assert cfg["areas"]["1"]["sky_ega"] == 15
	assert all(cfg["areas"][k]["sky_ega"] == 11 for k in "2345678")
	assert cfg["areas"]["5"]["group_records"] == [0, 1, 0] and cfg["areas"]["5"]["block"] == 24
	assert cfg["backdrop"]["horizon"] == 48 and cfg["walls"]["bearing"] == "region0"


def _write_cfg(tmp_path, cfg, mutate):
	c = json.loads(json.dumps(cfg))
	mutate(c)
	p = tmp_path / "cfg.json"
	p.write_text(json.dumps(c), encoding="utf-8")
	return p


@pytest.mark.parametrize("mutate", [
	lambda c: c.update(schema="nope"),
	lambda c: c["areas"]["3"].update(mode="half"),
	lambda c: c["areas"]["3"].update(set_ids=[3, 9, 4]),
	lambda c: c["areas"]["3"].update(sky_ega=16),
	lambda c: c["areas"]["3"].update(group_blocks=[1, 3]),
	lambda c: c["walls"].update(bearing="blit"),
	lambda c: c.pop("combat"),
])
def test_config_refusals(tmp_path, cfg, mutate):
	with pytest.raises(gbm.Refusal):
		gbm.load_config(_write_cfg(tmp_path, cfg, mutate))


# ---------------------------------------------------------------- folders

def test_check_out_refuses_outside_data_and_the_dos_work_copy(tmp_path):
	with pytest.raises(gbm.Refusal):
		gbm.check_out(tmp_path / "x")
	with pytest.raises(gbm.Refusal):
		gbm.check_out(ROOT / "data" / "work" / "frua-dos" / "x")
	ok = gbm.check_out(ROOT / "data" / "work" / "gfx-p10" / "x")
	assert "data" in [p.lower() for p in ok.parts]


def test_dry_run_prints_plan_and_writes_nothing(capsys):
	out = ROOT / "data" / "work" / "gfx-p10" / ("pytest-dry-%s" % uuid.uuid4().hex[:8])
	rc = gbm.main(["--install", "G:/nowhere", "--frua", "G:/nowhere", "--out", str(out), "--areas", "3,5",
	               "--steps", "package", "--dry-run"])
	assert rc == 0
	assert not out.exists()
	doc = json.loads(capsys.readouterr().out)
	# package pulls in its four dependencies; "designs" (P11) is not one of them
	assert doc["steps_run"] == ["walls", "backdrop", "combat", "pictures", "package"]
	assert doc["steps_requested"] == ["package"]
	assert doc["per_area"]["5"]["group_records"] == [0, 1, 0]
	assert doc["per_area"]["3"]["sky_rgb"] == [85, 255, 255]
	assert doc["playable"] is False


def test_bad_arguments_exit_2(tmp_path, capsys):
	rc = gbm.main(["--install", "G:/x", "--frua", "G:/y", "--out", str(tmp_path / "o"), "--dry-run"])
	assert rc == 2
	assert "data" in capsys.readouterr().err


# ---------------------------------------------------------------- orchestration with mocked steps

def _fake_installs(tmp_path, monkeypatch):
	pool = tmp_path / "PoR" / "POOLRAD"
	pool.mkdir(parents=True)
	(pool / "WALLDEF1.DAX").write_bytes(b"x")
	disk2 = tmp_path / "FRUA" / "DISK2"
	disk2.mkdir(parents=True)
	(disk2 / "8X8DC.TLB").write_bytes(b"HLIB")
	return tmp_path / "PoR", tmp_path / "FRUA"


def _fake_steps(monkeypatch, calls):
	def mk(name):
		def fn(ctx):
			calls.append(name)
			if name == "walls":
				ctx.input("stock.8X8DC.TLB", ctx.disk2 / "8X8DC.TLB")
			d = ctx.build(name)
			d.mkdir(parents=True, exist_ok=True)
			for a in ctx.areas:
				(d / ("area%d.bin" % a)).write_bytes(("%s %d" % (name, a)).encode())
			(d / "text.json").write_text('{"x": "%s"}' % name, encoding="utf-8")
		return fn
	for s in gbm.STEPS:
		monkeypatch.setitem(gbm.STEP_FUNCS, s, mk(s))


def test_orchestration_runs_requested_steps_and_writes_build_json(tmp_path, monkeypatch, cfg):
	install, frua = _fake_installs(tmp_path, monkeypatch)
	calls = []
	_fake_steps(monkeypatch, calls)
	out = _scratch("mock")
	try:
		doc = gbm.build_folder(cfg, gbm.DEFAULT_CONFIG, install, frua, out, [3, 5], ["walls"],
		                       log=lambda s: None)
		assert calls == ["walls"]
		assert doc["steps_run"] == ["walls"]
		assert (out / "BUILD.json").is_file() and (out / "run_log.json").is_file()
		outs = json.loads((out / "BUILD.json").read_text(encoding="utf-8"))["outputs"]
		assert "walls/area3.bin" in outs and "walls/area5.bin" in outs
		assert "BUILD.json" not in outs and "run_log.json" not in outs
		assert outs["walls/area3.bin"]["sha256"] == _sha(out / "walls" / "area3.bin")
		assert "stock.8X8DC.TLB" in doc["inputs"]
		assert doc["inputs"]["stock.8X8DC.TLB"]["path"].startswith("external:")
		assert doc["config"]["sha256"] == _sha(gbm.DEFAULT_CONFIG)
		assert set(doc["tools_git_blob_sha1"]) <= set(gbm.TOOL_FILES)
		assert all(len(v) == 40 for v in doc["tools_git_blob_sha1"].values())
		timings = json.loads((out / "run_log.json").read_text(encoding="utf-8"))["steps"]
		assert "walls" in timings and "total" in timings
	finally:
		shutil.rmtree(out, ignore_errors=True)


def test_package_request_runs_every_dependency(tmp_path, monkeypatch, cfg):
	install, frua = _fake_installs(tmp_path, monkeypatch)
	calls = []
	_fake_steps(monkeypatch, calls)
	out = _scratch("deps")
	try:
		gbm.build_folder(cfg, gbm.DEFAULT_CONFIG, install, frua, out, [3], ["package"], log=lambda s: None)
		assert calls == ["walls", "backdrop", "combat", "pictures", "package"]
	finally:
		shutil.rmtree(out, ignore_errors=True)


def test_refuses_a_non_empty_output_folder(tmp_path, monkeypatch, cfg):
	install, frua = _fake_installs(tmp_path, monkeypatch)
	out = _scratch("full")
	try:
		(out / "keep.txt").write_text("x", encoding="utf-8")
		with pytest.raises(gbm.Refusal):
			gbm.build_folder(cfg, gbm.DEFAULT_CONFIG, install, frua, out, [3], ["walls"], log=lambda s: None)
		assert (out / "keep.txt").read_text(encoding="utf-8") == "x"
	finally:
		shutil.rmtree(out, ignore_errors=True)


def test_main_refuses_when_installs_are_missing(tmp_path, capsys):
	out = _scratch("noinst")
	try:
		rc = gbm.main(["--install", str(tmp_path / "none"), "--frua", str(tmp_path / "none2"),
		               "--out", str(out), "--areas", "3", "--steps", "walls"])
		assert rc == 2
		assert "refused" in capsys.readouterr().err
	finally:
		shutil.rmtree(out, ignore_errors=True)


# ---------------------------------------------------------------- determinism comparison (synthetic)

def _mk_build(root: Path, text_path: str, bin_bytes: bytes, path_embedded: bool):
	root.mkdir(parents=True, exist_ok=True)
	(root / "packs").mkdir(exist_ok=True)
	(root / "packs" / "MANIFEST.json").write_text('{"from": "%s"}' % text_path.replace("ROOT", root.resolve().as_posix()),
	                                              encoding="utf-8")
	(root / "data.bin").write_bytes(bin_bytes)
	outs = {}
	for rel in ("packs/MANIFEST.json", "data.bin"):
		p = root / rel
		norm = gbm._path_embedded(p, root)
		if rel == "packs/MANIFEST.json" and norm is not None:
			outs[rel] = {"path_embedded": True, "sha256_path_normalised": hashlib.sha256(norm).hexdigest()}
		else:
			outs[rel] = {"sha256": _sha(p), "bytes": p.stat().st_size}
	(root / "BUILD.json").write_text(json.dumps({"outputs": outs, "inputs": {}}, sort_keys=True), encoding="utf-8")


def test_compare_builds_accepts_path_only_differences(tmp_path):
	a, b = tmp_path / "a", tmp_path / "bb"
	_mk_build(a, "ROOT/x", b"same", True)
	_mk_build(b, "ROOT/x", b"same", True)
	rep = gbm.compare_builds(a, b)
	assert rep["ok"] is True
	assert rep["raw_identical"] == 1 and rep["identical_after_path_normalisation"] == 1
	assert rep["build_json_identical"] is True


def test_compare_builds_refuses_a_real_difference(tmp_path):
	a, b = tmp_path / "a", tmp_path / "bb"
	_mk_build(a, "ROOT/x", b"one", True)
	_mk_build(b, "ROOT/x", b"two", True)
	rep = gbm.compare_builds(a, b)
	assert rep["ok"] is False
	assert "data.bin" in rep["different"]


# ---------------------------------------------------------------- real install (skipped without installs)

@needs_install
def test_real_areas_3_and_5_walls_and_package_reproduce_recorded_masters(monkeypatch):
	out = _scratch("a35")
	try:
		rc = gbm.main(["--install", POR, "--frua", FRUA, "--out", str(out), "--areas", "3,5",
		               "--steps", "walls,package"])
		assert rc == 0
		doc = json.loads((out / "BUILD.json").read_text(encoding="utf-8"))
		assert doc["steps_run"] == ["walls", "backdrop", "combat", "pictures", "package"]
		# the rebuilt masters equal the DOS-era masters (areas 3 and 5, recorded by gfx_a3h and gfx_p5)
		for area, rec in ((3, "data/work/gfx-a3h/area3/full-r0/8X8DC.TLB"),
		                  (5, "data/work/gfx-p5/area5-fullsize/8X8DC.TLB")):
			r = ROOT / rec
			if r.is_file():
				assert _sha(out / "walls" / ("area%d" % area) / "8X8DC.TLB") == _sha(r)
			pack = out / "packs" / ("area%d-level" % area) / "DISK2" / "8X8DC.TLB"
			assert pack.is_file()
		assert _sha(out / "backdrop" / "area3" / "BACK.TLB") == _sha(out / "backdrop" / "area5" / "BACK.TLB")
		assert (out / "README.md").is_file()
		assert (out / "design-local" / "common").is_dir() and (out / "design-local" / "area5").is_dir()
	finally:
		shutil.rmtree(out, ignore_errors=True)


@needs_install
def test_real_build_is_deterministic(monkeypatch):
	a = _scratch("det-a")
	b = a.with_name(a.name + "-b")  # a sibling under data/work/gfx-p10
	try:
		gbm.main(["--install", POR, "--frua", FRUA, "--out", str(a), "--areas", "3,5", "--steps", "walls,package"])
		gbm.main(["--install", POR, "--frua", FRUA, "--out", str(b), "--areas", "3,5", "--steps", "walls,package"])
		rep = gbm.compare_builds(a, b)
		assert rep["ok"] is True, rep["different"]
		assert rep["files"] > 0
		assert rep["raw_identical"] + rep["identical_after_path_normalisation"] == rep["files"]
	finally:
		shutil.rmtree(a, ignore_errors=True)
		shutil.rmtree(b, ignore_errors=True)
