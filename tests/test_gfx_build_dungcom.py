"""Tests for the DungCom room tiles in tools/gfx_build_module.py (G-ART D5b, wired in as combat.dungcom).

Synthetic tests (always run): the shipped config names the swap variant with sets 1..5; bad dungcom config is
refused; step_combat passes the configured variant to gfx_dungcom_pack.build (the heavy inventory and CPIC steps
are mocked); step_package copies DUNG1001..1005 into design-local/common next to the CPIC and PIC files.

The real test (skipped unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set and data/work/gfx-d5/pack5 exists)
runs gfx_dungcom_pack.build with the shipped variant and compares the five per-id files byte for byte with the
pack5 files the DOS run D5b used (docs/gfx-d5b-dungcom-dos.md). Nothing is written outside a folder under data/.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import gfx_build_module as gbm  # noqa: E402
import gfx_dungcom_pack as dcp  # noqa: E402

POR = os.environ.get("OPENUA_POR_INSTALL")
FRUA = os.environ.get("OPENUA_FRUA_DOS")
PACK5 = REPO / "data" / "work" / "gfx-d5" / "pack5" / "perid-tiles"


def _cfg():
	return gbm.load_config(gbm.DEFAULT_CONFIG)


def _write_cfg(tmp_path, mutate):
	c = json.loads(json.dumps(_cfg()))
	mutate(c)
	p = tmp_path / "cfg.json"
	p.write_text(json.dumps(c), encoding="utf-8")
	return p


def _sha(p: Path) -> str:
	return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------------------------------------------------------- config

def test_shipped_config_names_the_swap_variant_for_sets_1_to_5():
	dc = _cfg()["combat"]["dungcom"]
	assert dc["variant"] == "swap"
	assert dc["sets"] == [1, 2, 3, 4, 5]
	assert dc["variant"] in dcp.TILE_VARIANTS


def test_dungcom_is_a_hashed_tool_file():
	assert "tools/gfx_dungcom_pack.py" in gbm.TOOL_FILES


@pytest.mark.parametrize("mutate", [
	lambda c: c["combat"]["dungcom"].update(variant="half"),
	lambda c: c["combat"]["dungcom"].update(sets=[1, 2]),
	lambda c: c["combat"].pop("dungcom"),
])
def test_bad_dungcom_config_is_refused(tmp_path, mutate):
	with pytest.raises(gbm.Refusal):
		gbm.load_config(_write_cfg(tmp_path, mutate))


# ---------------------------------------------------------------- synthetic installs

def _fake_installs(tmp_path):
	install = tmp_path / "PoR"
	(install / "POOLRAD").mkdir(parents=True)
	(install / "POOLRAD" / "WALLDEF1.DAX").write_bytes(b"x")
	frua = tmp_path / "FRUA"
	(frua / "DISK2").mkdir(parents=True)
	(frua / "DISK2" / "8X8DC.TLB").write_bytes(b"x")
	return install, frua


def _ctx(tmp_path, cfg=None):
	install, frua = _fake_installs(tmp_path)
	cfg = cfg or _cfg()
	out = tmp_path / "data" / "out"
	return gbm.Ctx(cfg, gbm.DEFAULT_CONFIG, install, frua, out, [2])


def test_step_combat_passes_the_configured_variant(tmp_path, monkeypatch):
	ctx = _ctx(tmp_path)
	seen = {}
	monkeypatch.setattr(gbm.p3i, "main", lambda argv: 0)
	monkeypatch.setattr(gbm.cp, "main", lambda argv: 0)

	def fake_build(install, frua_disk2, out, variant="ega"):
		seen.update(install=install, frua=frua_disk2, out=out, variant=variant)
		return {}

	monkeypatch.setattr(gbm.dcp, "build", fake_build)
	gbm.step_combat(ctx)
	assert seen["variant"] == "swap"
	assert seen["out"] == ctx.build("combat", "dungcom")
	assert seen["install"] == ctx.pool and seen["frua"] == ctx.disk2   # DUNGCOM.DAX lives in POOLRAD


def test_step_combat_turns_a_pack_refusal_into_a_build_refusal(tmp_path, monkeypatch):
	ctx = _ctx(tmp_path)
	monkeypatch.setattr(gbm.p3i, "main", lambda argv: 0)
	monkeypatch.setattr(gbm.cp, "main", lambda argv: 0)

	def refuse(*a, **k):
		raise dcp.Refusal("DUNGCOM has 4 subs, want 5")

	monkeypatch.setattr(gbm.dcp, "build", refuse)
	with pytest.raises(gbm.Refusal, match="gfx_dungcom_pack"):
		gbm.step_combat(ctx)


def test_package_copies_the_room_tiles_into_design_local_common(tmp_path, monkeypatch):
	ctx = _ctx(tmp_path)
	ctx.areas = []                       # no per-area packs: only the design-local copy is under test
	for n in range(1, 6):
		d = ctx.build("combat", "dungcom", "perid-tiles")
		d.mkdir(parents=True, exist_ok=True)
		(d / ("DUNG100%d.TLB" % n)).write_bytes(bytes([n]) * 8)
	(ctx.build("combat", "dungcom", "perid-tiles") / "NOTES.TXT").write_bytes(b"not a tile file")
	cpic = ctx.build("combat", "cpic")
	cpic.mkdir(parents=True, exist_ok=True)
	(cpic / "CPIC1003.TLB").write_bytes(b"orc")
	ctx.build("pictures", "p2").mkdir(parents=True, exist_ok=True)
	ctx.build("packs", "specs").mkdir(parents=True, exist_ok=True)
	monkeypatch.setattr(gbm.pk, "build", lambda *a, **k: None)
	gbm.step_package(ctx)
	common = ctx.build("design-local", "common")
	names = sorted(p.name for p in common.iterdir())
	assert names == ["CPIC1003.TLB", "DUNG1001.TLB", "DUNG1002.TLB", "DUNG1003.TLB", "DUNG1004.TLB", "DUNG1005.TLB"]
	assert (common / "DUNG1003.TLB").read_bytes() == bytes([3]) * 8
	readme = (ctx.out / "README.md").read_text(encoding="utf-8")
	assert "(1 CPIC, 0 PIC, 5 DUNG room tiles" in readme   # the counts are the files actually copied


# ---------------------------------------------------------------- real pack (skipped without the inputs)

@pytest.mark.skipif(not (POR and FRUA and PACK5.is_dir()),
                    reason="needs OPENUA_POR_INSTALL, OPENUA_FRUA_DOS and data/work/gfx-d5/pack5")
def test_real_swap_build_reproduces_the_pack5_room_tiles(tmp_path):
	out = tmp_path / "data" / "dungcom-check"
	cfg = _cfg()
	dc = cfg["combat"]["dungcom"]
	pool = Path(POR) / "POOLRAD"
	dcp.build(pool if pool.is_dir() else Path(POR), Path(FRUA) / "DISK2", out, variant=dc["variant"])
	for n in range(1, 6):
		name = "DUNG100%d.TLB" % n
		assert _sha(out / "perid-tiles" / name) == _sha(PACK5 / name), name
