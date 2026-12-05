"""G-ART Q2 T-Q9: two-disk root package and dry run on a copy (tools/gfx_q9_root_pack.py).

What is tested
  * synthetic (no install needed): every G:\\ path and every path outside data/work/gfx-q2/ is refused, for a
    target and for a package folder; a path under data/work/gfx-q2/ is accepted.
  * real data (skip unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set; the install is read only):
    build of area 3 and area 8 in both DUNGCOM variants into a scratch folder under data/work/gfx-q2/t-q9/;
    the nopatch DUNGCOM equals the stock bytes and the patched one does not; neither manifest is default;
    a stock-check refusal writes nothing; install / refused second install / switch / restore round trip on a
    scratch copy returns every DISK1 and DISK2 file to its stock sha256.

Nothing here starts DOSBox-X or DOS FRUA, and nothing reads data/work/frua-dos. The install is only read. All
writes go to a scratch folder under data/work/gfx-q2/t-q9/test-scratch/, which the fixture removes.
"""
from __future__ import annotations

import os
import shutil
import sys
import uuid
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_q9_root_pack as q9  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
REAL = pytest.mark.skipif(not (FRUA and POR), reason="needs OPENUA_FRUA_DOS and OPENUA_POR_INSTALL")


@pytest.fixture
def scratch():
	root = q9.WORK / "test-scratch" / uuid.uuid4().hex[:12]
	root.mkdir(parents=True)
	try:
		yield root
	finally:
		shutil.rmtree(root.parent, ignore_errors=True)


# ---------------------------------------------------------------- synthetic

@pytest.mark.parametrize("bad", [
	"G:/Games/Unlimited Adventures",
	"G:/Games/Unlimited Adventures/DISK2",
	"G:/Games/Pool of Radiance/POOLRAD",
	"C:/Games/UA",
	"data/work/frua-dos/game",
	"data/work/gfx-p4/pkg/area3-level",
])
def test_targets_outside_work_are_refused(bad):
	with pytest.raises(q9.Refusal):
		q9.check_under_allowed(bad, "install target")


def test_target_under_work_is_accepted():
	p = q9.check_under_allowed("data/work/gfx-q2/t-q9/copy", "install target")
	assert p == (q9.REPO / "data" / "work" / "gfx-q2" / "t-q9" / "copy").resolve()


def test_package_folder_under_g_is_refused():
	# the path check runs before any stock read, so this needs no install
	with pytest.raises(q9.Refusal):
		q9.build_package("G:/Games/Unlimited Adventures", 3, "patched", Path("G:/Games/Unlimited Adventures/pkg"))


def test_variants_are_both_built_and_neither_default():
	assert q9.VARIANTS == ("patched", "nopatch")
	assert set(q9.AREA_SPEC) == {3, 8}


# ---------------------------------------------------------------- real data

def _stock_sha(rel):
	return q9.sha_file(Path(FRUA) / rel)


@REAL
@pytest.mark.parametrize("area", [3, 8])
def test_build_both_variants(scratch, area):
	pk_root = scratch / "pkg"
	man = {}
	for variant in q9.VARIANTS:
		man[variant] = q9.build_package(FRUA, area, variant, pk_root)
	for variant, m in man.items():
		assert m["pack_id"] == "area%d-%s" % (area, variant)
		assert m["default"] is None
		assert sorted(f["path"] for f in m["files"]) == sorted(
			["DISK1/TITLE.TLB", "DISK2/8X8DC.TLB", "DISK2/BACK.TLB", "DISK2/DUNGCOM.TLB"])
		for f in m["files"]:
			assert q9.sha_file(pk_root / m["pack_id"] / f["path"]) == f["pack_sha256"]
	dc = {v: next(f for f in m["files"] if f["name"] == "DUNGCOM.TLB") for v, m in man.items()}
	assert dc["nopatch"]["pack_sha256"] == dc["nopatch"]["stock_sha256"] == _stock_sha("DISK2/DUNGCOM.TLB")
	assert dc["patched"]["pack_sha256"] != dc["patched"]["stock_sha256"]
	assert dc["patched"]["stock_sha256"] == _stock_sha("DISK2/DUNGCOM.TLB")


@REAL
def test_stock_refusal_writes_nothing(scratch):
	copy = scratch / "copy"
	base = q9.make_copy(FRUA, copy)
	pk_root = scratch / "pkg"
	pkg = q9.build_package(FRUA, 3, "nopatch", pk_root)
	pkg_dir = pk_root / pkg["pack_id"]
	(copy / "DISK2" / "BACK.TLB").write_bytes(b"not stock")
	with pytest.raises(q9.Refusal, match="not stock"):
		q9.install(pkg_dir, copy)
	assert not (copy / q9.STATE_DIR).exists()
	assert (copy / "DISK2" / "8X8DC.TLB").read_bytes() == Path(FRUA, "DISK2", "8X8DC.TLB").read_bytes()
	assert q9.tree_snapshot(copy)["DISK2/BACK.TLB"] != base["DISK2/BACK.TLB"]


@REAL
@pytest.mark.parametrize("variant", ["patched", "nopatch"])
def test_round_trip_install_refuse_switch_restore(scratch, variant):
	copy = scratch / "copy"
	base = q9.make_copy(FRUA, copy)
	pk_root = scratch / "pkg"
	q9.build_package(FRUA, 3, variant, pk_root)
	q9.build_package(FRUA, 8, variant, pk_root)
	a3, a8 = pk_root / ("area3-%s" % variant), pk_root / ("area8-%s" % variant)

	assert q9.install(a3, copy)["installed"] == "area3-%s" % variant
	with pytest.raises(q9.Refusal, match="already installed"):
		q9.install(a3, copy)
	assert q9.tree_snapshot(copy)["DISK2/8X8DC.TLB"] == q9.sha_file(a3 / "DISK2" / "8X8DC.TLB")
	assert q9.tree_snapshot(copy)["DISK1/TITLE.TLB"] == q9.sha_file(a3 / "DISK1" / "TITLE.TLB")

	s = q9.switch(a8, copy)
	assert s["install"]["installed"] == "area8-%s" % variant
	assert q9.tree_snapshot(copy)["DISK2/8X8DC.TLB"] == q9.sha_file(a8 / "DISK2" / "8X8DC.TLB")

	assert q9.restore(copy)["restored"] == "area8-%s" % variant
	assert q9.tree_snapshot(copy) == base
	with pytest.raises(q9.Refusal, match="nothing installed"):
		q9.restore(copy)


@REAL
def test_dryrun_on_scratch_copy(scratch):
	copy = scratch / "copy"
	q9.make_copy(FRUA, copy)
	pk_root = scratch / "pkg"
	for area in (3, 8):
		for variant in q9.VARIANTS:
			q9.build_package(FRUA, area, variant, pk_root)
	r = q9.dryrun(FRUA, copy, pk_root, scratch / "dryrun.json")
	assert r["all_ok"] is True
	assert r["stops_used"] == 0
	assert all(v["tree_equal_to_stock"] for v in r["variants"].values())
	assert all(g["refused"] for g in r["g_targets"])
