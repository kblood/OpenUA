"""G-ART wave Q2, T-Q6: tests for tools/gfx_q6_two_monster.py (test-only two-monster variant and classifier).

Synthetic throughout, except the class marked real (skips unless OPENUA_FRUA_DOS and OPENUA_POR_INSTALL are set
and the D5e backup, the P3 run and the palette DUNGCOM exist). Real tests read only, and write under tmp_path
inside a folder named data. They never touch data/work/frua-dos.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_q6_two_monster as q6  # noqa: E402
import por_encounter_events as pee  # noqa: E402
from geo import Geo  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FRUA = os.environ.get("OPENUA_FRUA_DOS")
POR = os.environ.get("OPENUA_POR_INSTALL")
needs_real = pytest.mark.skipif(
	not (FRUA and POR and q6.DESIGN_SRC.is_dir() and (q6.DESIGN_SRC / q6.GEO_NAME).is_file()
		 and q6.P3_REPORT.is_file() and q6.DUNGCOM_SRC.is_file()),
	reason="needs OPENUA_FRUA_DOS, OPENUA_POR_INSTALL, the D5e backup design, the P3 run and the palette DUNGCOM")


# ---------------------------------------------------------------- classifier (synthetic)

def test_ega_table_has_sixteen_entries_and_identity_maps_exactly():
	assert len(q6.EGA_RGB) == 16
	for i, c in enumerate(q6.EGA_RGB):
		assert q6.nearest_ega(c) == i


def test_nearest_ega_maps_off_palette_colour_to_closest_entry():
	# (250,5,5) is nearest to EGA 4 = dark red (170,0,0), not to EGA 12 = light red (255,85,85) and not black
	assert q6.EGA_RGB[4] == (170, 0, 0) and q6.EGA_RGB[12] == (255, 85, 85)
	assert q6.nearest_ega((250, 5, 5)) == 4


def test_classify_counts_exact_and_off_pixels():
	px = [q6.EGA_RGB[4]] * 3 + [q6.EGA_RGB[11]] + [(1, 2, 3)]
	cl = q6.classify_pixels(px)
	assert cl["n"] == 5 and cl["exact"] == 4 and cl["off"] == 1
	# (1, 2, 3) is not an EGA colour; its nearest entry is black (0)
	assert cl["counts"] == {0: 1, 4: 3, 11: 1}


def test_compare_passes_identical_and_fails_on_share_shift():
	ref = q6.classify_pixels([q6.EGA_RGB[4]] * 50 + [q6.EGA_RGB[9]] * 50)
	same = q6.classify_pixels([q6.EGA_RGB[4]] * 50 + [q6.EGA_RGB[9]] * 50)
	assert q6.compare_shares(same, ref)["pass"] is True
	shifted = q6.classify_pixels([q6.EGA_RGB[4]] * 60 + [q6.EGA_RGB[9]] * 40)
	res = q6.compare_shares(shifted, ref, tol_pt=1.0)
	assert res["pass"] is False and res["max_share_diff_pt"] == pytest.approx(10.0)


def test_compare_fails_when_any_pixel_is_off_palette():
	ref = q6.classify_pixels([q6.EGA_RGB[4]] * 10)
	dos = q6.classify_pixels([q6.EGA_RGB[4]] * 9 + [(7, 7, 9)])
	assert q6.compare_shares(dos, ref)["pass"] is False


def test_classifier_self_check_on_synthetic_frame():
	chk = q6.classifier_self_check()
	assert chk["ok"] is True
	assert chk["classified"]["off"] == 1 and chk["compare_with_ref"]["pass"] is False


def test_box_pixels_geometry_is_half_open():
	grid = [[(x, y, 0) for x in range(300)] for y in range(400)]
	box = (57, 109, 231, 318)
	px = q6.box_pixels(grid, box)
	assert len(px) == (231 - 57) * (318 - 109)
	assert px[0] == (57, 109, 0) and px[-1] == (230, 317, 0)


# ---------------------------------------------------------------- manifest and guards (synthetic)

def test_manifest_for_passes_the_encounter_tool_validator():
	man = q6.manifest_for((3, 10), "data/work/gfx-p3/run1/report.json")
	encs = pee.validate_manifest(man)
	assert len(encs) == 1
	e = encs[0]
	assert e["por_cell"] == [10, 3]            # PoR (x=row, y=col) for FRUA (col 3, row 10)
	assert [(m["id"], m["count"]) for m in e["monsters"]] == [(4, 2), (9, 1)]
	assert e["label"] == "hypothesis" and e["count_label"] == "hypothesis"


def test_manifest_has_no_orc_and_two_distinct_ids():
	ids = [m["id"] for m in q6.MONSTERS]
	assert 3 not in ids and len(set(ids)) == 2
	assert q6.MONSTERS[0]["file"] == "CPIC1004.TLB" and q6.MONSTERS[1]["file"] == "CPIC1009.TLB"


def test_pick_cell_refuses_a_hooked_cell():
	g = Geo.blank(16, 16)
	c, r = q6.CELL_FRUA
	assert q6.pick_cell(g) == (c, r)
	g.set_cell(c, r, special=5)
	with pytest.raises(q6.Refusal):
		q6.pick_cell(g)


def test_build_refuses_output_outside_a_data_folder(tmp_path):
	with pytest.raises(q6.Refusal):
		q6.build(tmp_path / "not-allowed", None, design=tmp_path)


def test_build_refuses_a_design_whose_geo_hash_differs(tmp_path):
	design = tmp_path / "PORSLICE.DSN"
	design.mkdir()
	(design / q6.GEO_NAME).write_bytes(b"\x00" * 64)
	with pytest.raises(q6.Refusal):
		q6.build(tmp_path / "data" / "t6", None, design=design)


# ---------------------------------------------------------------- real data (read only, skips without inputs)

@needs_real
def test_real_build_reads_back_both_ids_and_intro(tmp_path):
	res = q6.build(tmp_path / "data" / "t6", Path(FRUA))
	assert res["verdict"] == "pass"
	assert res["combat"]["groups"] == [(4, 2), (9, 1)]
	assert res["combat"]["picture"] == 0
	assert all(c["ok"] for c in res["checks"])
	assert res["classifier_self_check"]["ok"] is True


@needs_real
def test_real_variant_changes_only_one_event_slot_and_the_hook(tmp_path):
	res = q6.build(tmp_path / "data" / "t6", Path(FRUA))
	src = (q6.DESIGN_SRC / q6.GEO_NAME).read_bytes()
	out = (tmp_path / "data" / "t6" / "variant" / q6.DESIGN_SRC.name / q6.GEO_NAME).read_bytes()
	assert len(out) == len(src)
	g_in, g_out = Geo.parse(src), Geo.parse(out)
	c, r = q6.CELL_FRUA
	assert g_in.cell_special(c, r) == 0 and g_out.cell_special(c, r) == res["hook_byte"]
	# every other cell keeps its bytes
	for col in range(g_in.width):
		for row in range(g_in.height):
			if (col, row) != (c, r):
				assert g_in.cell(col, row) == g_out.cell(col, row)


@needs_real
def test_real_variant_other_design_files_are_unchanged(tmp_path):
	q6.build(tmp_path / "data" / "t6", Path(FRUA))
	vdir = tmp_path / "data" / "t6" / "variant" / q6.DESIGN_SRC.name
	for p in sorted(q6.DESIGN_SRC.iterdir()):
		if p.is_file() and p.name != q6.GEO_NAME:
			assert (vdir / p.name).read_bytes() == p.read_bytes(), p.name


@needs_real
def test_real_per_id_files_match_the_p3_report_hashes(tmp_path):
	res = q6.build(tmp_path / "data" / "t6", Path(FRUA))
	rep = json.loads(q6.P3_REPORT.read_text(encoding="utf-8"))
	for name in ("CPIC1004.TLB", "CPIC1009.TLB"):
		assert res["files"][name] == rep["files"][name]["sha256"]
		assert (tmp_path / "data" / "t6" / "variant" / q6.DESIGN_SRC.name / name).is_file()


@needs_real
def test_real_root_dungcom_is_the_palette_patched_copy(tmp_path):
	res = q6.build(tmp_path / "data" / "t6", Path(FRUA))
	assert res["root_DUNGCOM_sha256"].startswith(q6.DUNGCOM_SHA_PREFIX)
	assert (tmp_path / "data" / "t6" / "variant" / "root" / "DUNGCOM.TLB").is_file()
	assert (tmp_path / "data" / "t6" / "variant" / q6.TEST_ONLY_NAME).read_text(encoding="utf-8").startswith("TEST-ONLY")


@needs_real
def test_committed_result_folder_reads_pass_when_present():
	res_path = REPO / "data/work/gfx-q2/t-q6/t-q6-result.json"
	if not res_path.is_file():
		pytest.skip("T-Q6 result folder not built yet (run tools/gfx_q6_two_monster.py)")
	res = json.loads(res_path.read_text(encoding="utf-8"))
	assert res["verdict"] == "pass" and res["playable"] is False
	assert res["combat"]["groups"] == [[4, 2], [9, 1]]
