"""Tests for tools/gfx_pack_dos.py and the install/restore scripts (G-ART P4).

Synthetic tests use tmp_path only (fake DISK2 bytes; the real tools/gfx_p4_install.ps1 and gfx_p4_restore.ps1 run under
powershell.exe, skipped when no PowerShell is on PATH). Real tests read the stock DISK2 through OPENUA_FRUA_DOS (read
only) and the built area masters under data/work; they skip when those are absent. Nothing is written outside tmp_path
except by the builder's own tests, which write under tmp_path too (write_package bypasses the data/ check on purpose).
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))

import gfx_pack_dos as pk  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402
import gfx_a4e_combat_palette as a4  # noqa: E402

FRUA = os.environ.get("OPENUA_FRUA_DOS", "")
STOCK = Path(FRUA) / "DISK2" if FRUA else None
PS = shutil.which("powershell.exe") or shutil.which("powershell") or shutil.which("pwsh")
TOOLS = REPO / "tools"


def sha(b):
	return hashlib.sha256(b).hexdigest()


def _need_stock(*names):
	if STOCK is None or not all((STOCK / n).is_file() for n in names):
		pytest.skip("OPENUA_FRUA_DOS DISK2 files not available")
	return {n: (STOCK / n).read_bytes() for n in names}


def _ps(script, target, check=False):
	args = [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Target", str(target)]
	if check:
		args.append("-Check")
	r = subprocess.run(args, capture_output=True, text=True, timeout=180)
	return r.returncode, r.stdout + r.stderr


def _synthetic_pack(tmp_path, names=("8X8DC.TLB", "BACK.TLB")):
	"""A package from fake stock bytes, written with the real scripts. -> (pkg dir, game dir, stock dict, pack dict)."""
	stock = {n: (b"STOCK-" + n.encode()) * 50 for n in names}
	pack = {n: (b"PACK-" + n.encode()) * 60 for n in names}
	entries = [{"path": "DISK2/" + n, "stock": stock[n], "pack": pack[n],
	            "changes": {"synthetic": True}} for n in names]
	pkg = tmp_path / "data" / "pkg"
	spec = {"pack_id": "synthetic-test", "areas": [9], "notes": "synthetic"}
	pk.write_package(pkg, entries, spec, {"synthetic": "x"}, tmp_path)
	game = tmp_path / "game"
	for n in names:
		(game / "DISK2").mkdir(parents=True, exist_ok=True)
		(game / "DISK2" / n).write_bytes(stock[n])
	return pkg, game, stock, pack


# ---- spec and path guards (synthetic) -------------------------------------------------------------------

def _spec(tmp_path, **kw):
	spec = {"schema": pk.SPEC_SCHEMA, "schema_version": 1, "pack_id": "t-1", "sets": [], "back": None}
	spec.update(kw)
	if spec.get("back") is None:
		spec.pop("back", None)
	p = tmp_path / "spec.json"
	p.write_text(json.dumps(spec), encoding="utf-8")
	return p


def test_spec_refuses_wrong_schema_and_bad_pack_id(tmp_path):
	with pytest.raises(pk.Refusal, match="schema"):
		pk.load_spec(_spec(tmp_path, schema="other", back={"from": "x"}))
	with pytest.raises(pk.Refusal, match="pack_id"):
		pk.load_spec(_spec(tmp_path, pack_id="../evil", back={"from": "x"}))


def test_spec_refuses_duplicate_or_out_of_range_ids_and_empty_packs(tmp_path):
	s = {"target_id": 14, "from": "x", "from_id": 14}
	with pytest.raises(pk.Refusal, match="duplicate"):
		pk.load_spec(_spec(tmp_path, sets=[s, dict(s)]))
	with pytest.raises(pk.Refusal, match="target_id"):
		pk.load_spec(_spec(tmp_path, sets=[{"target_id": 17, "from": "x", "from_id": 14}]))
	with pytest.raises(pk.Refusal, match="changes nothing"):
		pk.load_spec(_spec(tmp_path))


def test_output_must_be_under_data_and_outside_the_game(tmp_path):
	stock_dir = tmp_path / "Game" / "DISK2"
	with pytest.raises(pk.Refusal, match="named data"):
		pk.safe_out(tmp_path / "out", stock_dir)
	with pytest.raises(pk.Refusal, match="game folder"):
		pk.safe_out(tmp_path / "Game" / "data", stock_dir)


def test_output_must_be_new_or_empty(tmp_path):
	stock_dir = tmp_path / "Game" / "DISK2"
	busy = tmp_path / "data" / "busy"
	busy.mkdir(parents=True)
	(busy / "x").write_text("x")
	with pytest.raises(pk.Refusal, match="not empty"):
		pk.safe_out(busy, stock_dir)
	fresh = tmp_path / "data" / "fresh"
	assert pk.safe_out(fresh, stock_dir) == fresh.resolve()


def test_real_routing_puts_ids_1_to_9_in_db_and_10_to_16_in_dc():
	need = _need_stock("8X8DB.TLB", "8X8DC.TLB")
	route = pk.routing(need["8X8DB.TLB"], need["8X8DC.TLB"])
	assert {i: route[i] for i in range(1, 10)} == {i: "8X8DB.TLB" for i in range(1, 10)}
	assert {i: route[i] for i in range(10, 17)} == {i: "8X8DC.TLB" for i in range(10, 17)}


# ---- write_package and the scripts (synthetic, powershell) ----------------------------------------------

def test_manifest_hashes_and_scripts_are_recorded(tmp_path):
	pkg, _game, stock, pack = _synthetic_pack(tmp_path)
	man = json.loads((pkg / "MANIFEST.json").read_text(encoding="utf-8"))
	assert man["schema"] == pk.MAN_SCHEMA and man["playable"] is False
	by = {f["path"]: f for f in man["files"]}
	assert by["DISK2/8X8DC.TLB"]["stock_sha256"] == sha(stock["8X8DC.TLB"])
	assert by["DISK2/BACK.TLB"]["pack_sha256"] == sha(pack["BACK.TLB"])
	assert set(man["scripts"]) == {"install.ps1", "restore.ps1"}
	assert man["scripts"]["install.ps1"] == sha((pkg / "install.ps1").read_bytes())


def test_install_refuses_without_target_and_check_writes_nothing(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	pkg, game, stock, _pack = _synthetic_pack(tmp_path)
	rc, out = _ps(pkg / "install.ps1", game, check=True)
	assert rc == 0, out
	assert not (game / pk.STATE_DIR).exists()
	assert (game / "DISK2" / "8X8DC.TLB").read_bytes() == stock["8X8DC.TLB"]


def test_install_then_restore_round_trips_every_byte(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	pkg, game, stock, pack = _synthetic_pack(tmp_path)
	rc, out = _ps(pkg / "install.ps1", game)
	assert rc == 0, out
	assert (game / "DISK2" / "BACK.TLB").read_bytes() == pack["BACK.TLB"]
	backup = game / pk.STATE_DIR / "backup" / "DISK2" / "BACK.TLB"
	assert backup.read_bytes() == stock["BACK.TLB"]
	rc, out = _ps(pkg / "install.ps1", game)          # a second install must refuse
	assert rc != 0 and "already installed" in out
	rc, out = _ps(pkg / "restore.ps1", game)
	assert rc == 0, out
	for n in stock:
		assert (game / "DISK2" / n).read_bytes() == stock[n]
	assert not (game / pk.STATE_DIR / "state.json").exists()
	assert list((game / pk.STATE_DIR).glob("restored-*.json"))


def test_install_refuses_a_non_stock_target_and_changes_nothing(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	pkg, game, stock, _pack = _synthetic_pack(tmp_path)
	(game / "DISK2" / "8X8DC.TLB").write_bytes(b"someone else's file")
	rc, out = _ps(pkg / "install.ps1", game)
	assert rc != 0 and "not the stock install" in out
	assert (game / "DISK2" / "BACK.TLB").read_bytes() == stock["BACK.TLB"]
	assert not (game / pk.STATE_DIR).exists()


def test_install_refuses_when_the_package_is_damaged(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	pkg, game, _stock, _pack = _synthetic_pack(tmp_path)
	(pkg / "DISK2" / "BACK.TLB").write_bytes(b"tampered")
	rc, out = _ps(pkg / "install.ps1", game)
	assert rc != 0 and "damaged" in out
	assert not (game / pk.STATE_DIR).exists()


def test_restore_refuses_when_a_game_file_changed_since_install(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	pkg, game, stock, pack = _synthetic_pack(tmp_path)
	assert _ps(pkg / "install.ps1", game)[0] == 0
	(game / "DISK2" / "BACK.TLB").write_bytes(b"edited after install")
	rc, out = _ps(pkg / "restore.ps1", game)
	assert rc != 0 and "changed since install" in out
	assert (game / "DISK2" / "BACK.TLB").read_bytes() == b"edited after install"   # nothing was touched
	assert (game / "DISK2" / "8X8DC.TLB").read_bytes() == pack["8X8DC.TLB"]


def test_restore_without_a_state_file_refuses(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	pkg, game, _stock, _pack = _synthetic_pack(tmp_path)
	rc, out = _ps(pkg / "restore.ps1", game)
	assert rc != 0 and "nothing to restore" in out


def test_scripts_have_no_default_target():
	for name in ("gfx_p4_install.ps1", "gfx_p4_restore.ps1"):
		text = (TOOLS / name).read_text(encoding="utf-8")
		assert "[Parameter(Mandatory = $true)][string]$Target" in text
		assert "$Target =" not in text.split("param(")[0]


# ---- real data ------------------------------------------------------------------------------------------

def test_real_area1_pack_dc_is_the_dos_observed_build():
	need = _need_stock("8X8DC.TLB", "BACK.TLB", "DUNGCOM.TLB", "WILDCOM.TLB")
	built = REPO / "data" / "work" / "gfx-a3h" / "area1" / "cropped-r0" / "8X8DC.TLB"
	if not built.is_file():
		pytest.skip("area-1 build not present")
	spec = pk.load_spec(REPO / "data" / "work" / "gfx-p4" / "specs" / "area1-level.json") \
		if (REPO / "data" / "work" / "gfx-p4" / "specs" / "area1-level.json").is_file() else None
	if spec is None:
		pytest.skip("area-1 spec not generated (tools/gfx_p4_idplan.py --specs)")
	entries, sources = pk.build_files(STOCK, spec)
	by = {e["path"]: e for e in entries}
	assert sha(by["DISK2/8X8DC.TLB"]["pack"]) == sha(built.read_bytes())
	assert sha(by["DISK2/BACK.TLB"]["pack"]) == sha((REPO / "data/work/gfx-a4-T14i/area1/BACK.TLB").read_bytes())
	assert by["DISK2/DUNGCOM.TLB"]["stock"] == need["DUNGCOM.TLB"]


def test_real_back_variant_changes_only_picture_8(tmp_path):
	need = _need_stock("BACK.TLB")
	new = REPO / "data" / "work" / "gfx-a4-T14i" / "area1" / "BACK.TLB"
	if not new.is_file():
		pytest.skip("white-sky BACK not present")
	assert pk._same_except_picture(need["BACK.TLB"], new.read_bytes(), pk.BACK_PIC) == []
	# a source that also changes picture 3 is refused (only picture 8 may differ)
	bad = dt.build_master(need["BACK.TLB"], {3: dt.set_for_id(need["BACK.TLB"], 4)})
	assert pk._same_except_picture(need["BACK.TLB"], bad, pk.BACK_PIC) == ["picture pointer 3 changed"]


def test_real_palette_patch_changes_palette_slots_only_and_no_stock_pixels():
	need = _need_stock("DUNGCOM.TLB", "WILDCOM.TLB")
	pp = REPO / "data" / "work" / "gfx-p3" / "run1" / "palette-patch.json"
	if not pp.is_file():
		pytest.skip("palette patch not present")
	rgb_of = {int(k): tuple(v) for k, v in json.loads(pp.read_text(encoding="utf-8"))["entries"].items()}
	for name, stock_b in need.items():
		new, info = a4.write_palette(stock_b, rgb_of)
		assert a4.verify_palette_only(stock_b, new, rgb_of) == []
		# the entries the patch writes are read by no stock picture (MEAS: DUNGCOM 141 px in 144..254 are elsewhere)
		used = a4.usage_of_subs(stock_b)
		assert all(used.get(e, 0) == 0 for e in rgb_of), name
		assert a4.usage_of_subs(new) == used
		assert info["subs"] == len(a4.subs_of(stock_b))


def test_real_builder_refuses_an_id_the_stock_does_not_hold(tmp_path):
	_need_stock("8X8DC.TLB", "8X8DB.TLB", "BACK.TLB")
	spec = {"schema": pk.SPEC_SCHEMA, "schema_version": 1, "pack_id": "bad", "sets": [
		{"target_id": 14, "from": "data/work/gfx-a3h/area1/cropped-r0/8X8DC.TLB", "from_id": 99}]}
	src = REPO / "data" / "work" / "gfx-a3h" / "area1" / "cropped-r0" / "8X8DC.TLB"
	if not src.is_file():
		pytest.skip("area-1 build not present")
	with pytest.raises(pk.Refusal, match="from_id 99"):
		pk.build_files(STOCK, spec)


def test_real_install_restore_round_trip_on_a_copy(tmp_path):
	if PS is None:
		pytest.skip("no PowerShell")
	need = _need_stock("8X8DC.TLB", "BACK.TLB", "DUNGCOM.TLB", "WILDCOM.TLB")
	spec_path = REPO / "data" / "work" / "gfx-p4" / "specs" / "area1-level.json"
	if not spec_path.is_file():
		pytest.skip("area-1 spec not generated")
	entries, sources = pk.build_files(STOCK, pk.load_spec(spec_path))
	pkg = tmp_path / "data" / "pkg"
	man = pk.write_package(pkg, entries, pk.load_spec(spec_path), sources, STOCK)
	game = tmp_path / "game"
	(game / "DISK2").mkdir(parents=True)
	for n, b in need.items():
		(game / "DISK2" / n).write_bytes(b)
	assert _ps(pkg / "install.ps1", game, check=True)[0] == 0
	assert _ps(pkg / "install.ps1", game)[0] == 0
	for f in man["files"]:
		assert sha((game / f["path"]).read_bytes()) == f["pack_sha256"]
	assert _ps(pkg / "restore.ps1", game)[0] == 0
	for n, b in need.items():
		assert (game / "DISK2" / n).read_bytes() == b
