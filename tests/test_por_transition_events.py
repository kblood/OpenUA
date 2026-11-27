"""Tests for tools/por_transition_events.py (T12.6b: passage events for the first observed PoR
area transition, with a facing gate against loops).

Synthetic designs and manifests only, except the real-data test at the end. That test reads the
run-events design (data/work/por-game-module/run-events/PORGAME.DSN) and skips unless it exists.
Every output goes under a folder named `data` inside pytest's tmp_path. Nothing is launched, and
nothing is written under the repository or an install.
"""
import copy
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_transition_events as pte  # noqa: E402
import por_game_module as pgm  # noqa: E402
from geo import Geo  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
REAL_DESIGN = REPO / "data" / "work" / "por-game-module" / "run-events" / "PORGAME.DSN"
DOC_EVIDENCE = "docs/por-transition-live.md"


# ---- fixtures ----------------------------------------------------------------------

def _start_entry(g: Geo) -> None:
	# The module's start: PoR (x 15, y 4) facing W -> FRUA entry 0 (row 15, col 4), facing 6.
	g.set_entry_point(0, row=15, col=4, facing=6)


def make_areas(*, area10_entry_facing: int = 6) -> dict:
	"""Two blank 16x16 areas: 10 (the start, GEO2/20) and 11 (GEO3/0). Open map, no hooks."""
	g10 = Geo.blank(16, 16)
	g10.set_entry_point(0, row=15, col=4, facing=area10_entry_facing)
	g11 = Geo.blank(16, 16)
	return {10: g10.build(), 11: g11.build()}


def make_design(tmp: Path, areas: dict, *, extra: bool = True) -> Path:
	d = tmp / "data" / "design" / "SYNTH.DSN"
	d.mkdir(parents=True)
	for a, raw in areas.items():
		(d / pte.geo_name(a)).write_bytes(raw)
	if extra:
		(d / "GAME001.DAT").write_bytes(bytes(range(256)) + b"\x07" * 132)
		(d / "GEO005.DAT").write_bytes(Geo.blank(8, 8).build())   # untouched area
		(d / "README.TXT").write_bytes(b"not a GEO file\r\n")
	return d


def only_manifest(tmp: Path, *, transitions=None, **over) -> Path:
	man = copy.deepcopy(pte.DEFAULT_MANIFEST)
	man["transitions"] = transitions if transitions is not None else man["transitions"]
	for t in man["transitions"]:
		t["evidence"] = [{"path": DOC_EVIDENCE, "role": "supports", "label": "test"}]
	for k, v in over.items():
		man["transitions"][0][k] = v
	p = tmp / "manifest.json"
	p.write_text(json.dumps(man), encoding="utf-8")
	return p


def doc_manifest(tmp: Path) -> Path:
	return only_manifest(tmp)


def read_geo(path: Path) -> Geo:
	return Geo.parse(path.read_bytes())


# ---- module numbering and the default manifest --------------------------------------

def test_module_table_numbering_is_read_from_por_game_module():
	assert pgm.area_for(2, 20) == 10
	assert pgm.area_for(3, 0) == 11
	assert pgm.START_AREA == 10


def test_default_manifest_is_valid_and_has_two_directions():
	trs = pte.validate_manifest(pte.DEFAULT_MANIFEST)
	assert [t["id"] for t in trs] == ["gateway-east-geo2-20-to-geo3-0",
									  "slums-west-geo3-0-to-geo2-20"]
	assert trs[0]["from"]["step"] == "E" and trs[0]["facing"] == 2
	assert trs[1]["from"]["step"] == "W" and trs[1]["facing"] == 6


def test_facing_mask_is_the_engine_mapping():
	# boot.c l694e case 8: facing 0 -> bit0 (N), 2 -> bit1 (E), 4 -> bit2 (S), 6 -> bit3 (W).
	assert pte.FACING_BIT == {0: 0x01, 2: 0x02, 4: 0x04, 6: 0x08}
	assert pte.COND_FACING == 8


def test_plan_places_cells_transposed():
	plans = pte.plan_transitions(pte.validate_manifest(pte.DEFAULT_MANIFEST))
	east, west = plans
	assert (east["src_area"], east["dst_area"]) == (10, 11)
	assert east["src_cell"] == [4, 15]        # PoR (15, 4) -> col 4, row 15
	assert east["landing_cell"] == [4, 0]     # PoR (0, 4) -> col 4, row 0
	assert (west["src_area"], west["dst_area"]) == (11, 10)
	assert west["src_cell"] == [4, 0]
	assert west["landing_cell"] == [4, 15]


# ---- the mapping on synthetic geo --------------------------------------------------

def _apply(areas: dict, trs=None, start=10):
	plans = pte.plan_transitions(trs or pte.validate_manifest(pte.DEFAULT_MANIFEST))
	return pte.apply_transitions({a: raw for a, raw in areas.items()}, plans, start)


def test_apply_writes_both_passages_and_reads_back():
	res = _apply(make_areas())
	g10 = Geo.parse(res["bytes"][10])
	g11 = Geo.parse(res["bytes"][11])
	e = res["records"][0]
	assert g10.cell_special(4, 15) == e["index"] + 1
	p = g10.passage(e["index"])
	assert (p["dest_area"], p["x"], p["y"], p["facing"]) == (11, 0, 4, 2)
	assert p["confirm"] is False and "marker" not in p
	ev = g10.event(e["index"])
	assert ev[1] >> 3 == 8 and ev[2] == 0x02       # facing E gate
	w = res["records"][1]
	assert g11.cell_special(4, 0) == w["index"] + 1
	p = g11.passage(w["index"])
	assert (p["dest_area"], p["x"], p["y"], p["facing"]) == (10, 15, 4, 6)
	assert g11.event(w["index"])[2] == 0x08        # facing W gate


def test_arrivals_do_not_fire_and_start_does_not_fire():
	res = _apply(make_areas())
	assert res["arrivals"], "arrivals are computed"
	for a in res["arrivals"]:
		assert a["fires"] is False, a
	kinds = sorted(a["kind"] for a in res["arrivals"])
	assert kinds == ["loop", "loop", "start"]


def test_transfer_fires_model():
	ev_gate_e = bytes([11, 8 << 3, 0x02] + [0] * 17)
	assert pte.transfer_fires(ev_gate_e, 2)[0] is True
	assert pte.transfer_fires(ev_gate_e, 6)[0] is False
	ungated = bytes([11, 0, 0] + [0] * 17)
	assert pte.transfer_fires(ungated, 6)[0] is True
	msg = bytes([2] + [0] * 19)
	assert pte.transfer_fires(msg, 2)[0] is False


def test_walls_zone_and_flags_of_source_cells_kept():
	areas = make_areas()
	g10 = Geo.parse(areas[10])
	g10.set_cell(4, 15, walls=(0x11, 0x22, 0x33, 0x44), special=0, zone=5, flags=0x03)
	g10.set_cell(4, 14, walls=(0x55, 0x66, 0x77, 0x88), special=0, zone=2, flags=0x00)
	areas[10] = g10.build()
	res = _apply(areas)
	out = Geo.parse(res["bytes"][10])
	before = Geo.parse(areas[10]).cell(4, 15)
	after = out.cell(4, 15)
	assert after[0:4] == before[0:4] and after[5] == before[5]
	assert out.cell_zone(4, 15) == 5


# ---- refusals ----------------------------------------------------------------------

def test_gate_always_is_refused_by_name(tmp_path):
	man = copy.deepcopy(pte.DEFAULT_MANIFEST)
	man["transitions"][0]["gate"] = "always"
	with pytest.raises(pte.Refusal, match="loop"):
		pte.validate_manifest(man)


def test_only_east_and_west_steps_are_mapped():
	man = copy.deepcopy(pte.DEFAULT_MANIFEST)
	man["transitions"][0]["from"]["step"] = "N"
	with pytest.raises(pte.Refusal, match="only E and W"):
		pte.validate_manifest(man)


def test_facing_must_be_kept_from_the_step():
	man = copy.deepcopy(pte.DEFAULT_MANIFEST)
	man["transitions"][0]["facing"] = 4
	with pytest.raises(pte.Refusal, match="keeps the facing"):
		pte.validate_manifest(man)


def test_unknown_manifest_key_refused():
	man = copy.deepcopy(pte.DEFAULT_MANIFEST)
	man["transitions"][0]["extra"] = 1
	with pytest.raises(pte.Refusal, match="keys must be exactly"):
		pte.validate_manifest(man)


def test_landing_on_wrong_edge_refused(tmp_path):
	man = copy.deepcopy(pte.DEFAULT_MANIFEST)
	man["transitions"] = man["transitions"][:1]
	man["transitions"][0]["to"]["landing"] = [5, 4]     # an east step must land on row 0
	for t in man["transitions"]:
		t["evidence"] = [{"path": DOC_EVIDENCE, "role": "supports", "label": "t"}]
	with pytest.raises(pte.Refusal, match="lands on the west edge"):
		pte.apply_transitions(make_areas(), pte.plan_transitions(
			pte.validate_manifest(man)), 10)


def test_ungated_landing_loop_refused_by_apply():
	"""A landing that already holds an ungated passage fires on arrival: refused."""
	areas = make_areas()
	g11 = Geo.parse(areas[11])
	g11.set_passage(0, dest_area=10, x=15, y=4, facing=6)   # condition: always
	g11.set_cell(4, 0, walls=(0, 0, 0, 0), special=1)
	areas[11] = g11.build()
	east = pte.validate_manifest(pte.DEFAULT_MANIFEST)[:1]
	with pytest.raises(pte.Refusal, match="loop-prone"):
		_apply(areas, east)


def test_start_cell_that_would_fire_is_refused():
	"""The start faces E: the east passage fires on placement. Refused."""
	areas = make_areas(area10_entry_facing=2)
	east = pte.validate_manifest(pte.DEFAULT_MANIFEST)[:1]
	with pytest.raises(pte.Refusal, match="start-prone"):
		_apply(areas, east)


def test_existing_message_hook_refused_without_flag():
	areas = make_areas()
	g10 = Geo.parse(areas[10])
	g10.set_message(0, text_ids=[1])
	g10.set_cell(4, 15, walls=(0, 0, 0, 0), special=1)
	areas[10] = g10.build()
	with pytest.raises(pte.Refusal, match="replaces_message_hook"):
		_apply(areas)


def test_existing_message_hook_replaced_with_flag_and_kept_bytes():
	areas = make_areas()
	g10 = Geo.parse(areas[10])
	g10.set_message(0, text_ids=[1])
	g10.set_cell(4, 15, walls=(0, 0, 0, 0), special=1)
	areas[10] = g10.build()
	trs = pte.validate_manifest(pte.DEFAULT_MANIFEST)
	trs[0]["replaces_message_hook"] = True
	res = _apply(areas, trs[:1])
	out = Geo.parse(res["bytes"][10])
	assert res["records"][0]["replaced"]["event"] == 0
	assert out.event(0) == g10.event(0)            # the message stays byte-identical
	assert out.cell_special(4, 15) == res["records"][0]["index"] + 1
	assert out.event_info(0)["type"] == 2


def test_hook_on_a_transfer_is_refused_even_with_flag():
	areas = make_areas()
	g10 = Geo.parse(areas[10])
	g10.set_passage(0, dest_area=11, x=0, y=4, facing=2)
	g10.set_cell(4, 15, walls=(0, 0, 0, 0), special=1)
	areas[10] = g10.build()
	trs = pte.validate_manifest(pte.DEFAULT_MANIFEST)
	trs[0]["replaces_message_hook"] = True
	with pytest.raises(pte.Refusal, match="not a message"):
		_apply(areas, trs[:1])


def test_run_refuses_out_outside_data_and_non_empty_out(tmp_path):
	design = make_design(tmp_path, make_areas())
	with pytest.raises(pte.Refusal, match="inside a folder named"):
		pte.run(design, tmp_path / "out_no_data")
	busy = tmp_path / "data" / "busy"
	busy.mkdir(parents=True)
	(busy / "x.txt").write_text("x")
	with pytest.raises(pte.Refusal, match="not empty"):
		pte.run(design, busy)


def test_run_refuses_missing_area_file(tmp_path):
	areas = make_areas()
	design = make_design(tmp_path, {10: areas[10]})
	with pytest.raises(pte.Refusal, match="has no GEO011.DAT"):
		pte.run(design, tmp_path / "data" / "out", manifest=doc_manifest(tmp_path))


# ---- end to end on synthetic data ---------------------------------------------------

def test_run_end_to_end_is_verified_and_repeatable(tmp_path):
	design = make_design(tmp_path, make_areas())
	man = doc_manifest(tmp_path)
	doc = pte.run(design, tmp_path / "data" / "run1", manifest=man)
	assert doc["verdict"] == "pass", [c for c in doc["checks"] if c["status"] != "pass"]
	assert doc["playable"] is False and doc["mapping_label"] == "hypothesis"
	run1 = tmp_path / "data" / "run1" / "SYNTH.DSN"
	# other files copied byte for byte
	for f in ("GAME001.DAT", "GEO005.DAT", "README.TXT"):
		assert (run1 / f).read_bytes() == (design / f).read_bytes()
	# the GEO files on disk are the verified bytes
	out10 = (run1 / "GEO010.DAT").read_bytes()
	assert out10 == pte.apply_transitions(
		{10: (design / "GEO010.DAT").read_bytes(), 11: (design / "GEO011.DAT").read_bytes()},
		pte.plan_transitions(pte.validate_manifest(pte.DEFAULT_MANIFEST)), 10)["bytes"][10]
	# repeat run into a second folder: byte-identical GEO files and reports
	doc2 = pte.run(design, tmp_path / "data" / "run2", manifest=man)
	assert doc2["verdict"] == "pass"
	run2 = tmp_path / "data" / "run2" / "SYNTH.DSN"
	for f in ("GEO010.DAT", "GEO011.DAT", "GAME001.DAT"):
		assert (run1 / f).read_bytes() == (run2 / f).read_bytes()
	for f in (pte.OUT_JSON, pte.OUT_MD):
		assert (tmp_path / "data" / "run1" / f).read_bytes() == \
			(tmp_path / "data" / "run2" / f).read_bytes()


def test_checks_include_the_required_set(tmp_path):
	design = make_design(tmp_path, make_areas())
	doc = pte.run(design, tmp_path / "data" / "run3", manifest=doc_manifest(tmp_path))
	ids = {c["id"] for c in doc["checks"]}
	for need in ("geo-parses", "hdr-unchanged", "walls-zone-flags-unchanged", "hooks-exact",
				 "hooks-read-back", "passages-read-back", "events-preserved", "strg-unchanged",
				 "approach-open", "arrival-no-fire", "start-no-fire", "apply-repeat-identical",
				 "other-files-copied", "evidence-present"):
		assert need in ids, need
	assert all(c["status"] == "pass" for c in doc["checks"]
			   if c["id"] in ("geo-parses", "hooks-exact", "passages-read-back",
							  "arrival-no-fire", "start-no-fire", "approach-open"))


def test_loss_report_names_what_is_not_reproduced(tmp_path):
	design = make_design(tmp_path, make_areas())
	doc = pte.run(design, tmp_path / "data" / "run4", manifest=doc_manifest(tmp_path))
	text = "\n".join(doc["loss_report"])
	assert "Arrival text" in text
	assert "Slums text" in text
	assert "Trigger geometry (hypothesis)" in text
	assert "Confirm prompt" in text
	assert "GATEWAY" in text.upper()
	md = (tmp_path / "data" / "run4" / pte.OUT_MD).read_text(encoding="utf-8")
	assert "Status:" in md and "playable: false" in md


def test_event_slots_are_first_free(tmp_path):
	areas = make_areas()
	g10 = Geo.parse(areas[10])
	g10.set_message(0, text_ids=[1])           # slot 0 used
	areas[10] = g10.build()
	res = _apply(areas, pte.validate_manifest(pte.DEFAULT_MANIFEST)[:1])
	assert res["records"][0]["index"] == 1
	assert Geo.parse(res["bytes"][10]).event(0) == g10.event(0)


# ---- real data (skipped unless the run-events design exists) -------------------------

@pytest.mark.skipif(not REAL_DESIGN.is_dir(),
					reason="data/work/por-game-module/run-events/PORGAME.DSN not on disk")
def test_real_design_transition_is_verified(tmp_path):
	man = doc_manifest(tmp_path)
	doc = pte.run(REAL_DESIGN, tmp_path / "data" / "real", manifest=man)
	assert doc["verdict"] == "pass", [c for c in doc["checks"] if c["status"] != "pass"]
	east, west = doc["transitions"]
	assert (east["src_area"], east["dst_area"]) == (10, 11)
	assert (west["src_area"], west["dst_area"]) == (11, 10)
	assert east["src_cell"] == [4, 15] and east["landing_cell"] == [4, 0]
	assert west["src_cell"] == [4, 0] and west["landing_cell"] == [4, 15]
	for a in doc["arrivals"]:
		assert a["fires"] is False
