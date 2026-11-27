"""Tests for the curated wall-set roles (round 2 of --role-facets; docs/por-role-facets.md section 9).

Synthetic tests build their own score tables and role dicts. The real-table tests read
tools/por_wallset_roles.py only; the install tests need OPENUA_FRUA_DOS and OPENUA_POR_INSTALL
(and the LOAD_PIECES census at data/work/por-loadpieces-census/retail/por_loadpieces.json).
"""
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
import por_wallset_roles as pwr  # noqa: E402
import por_wallset_match as m  # noqa: E402
import por_to_frua as pt  # noqa: E402

RETAIL_POR = os.environ.get("OPENUA_POR_INSTALL")
RETAIL_FRUA = os.environ.get("OPENUA_FRUA_DOS")
ROOT = Path(__file__).resolve().parents[1]
CENSUS = ROOT / "data" / "work" / "por-loadpieces-census" / "retail" / "por_loadpieces.json"


def _cur(themes=None):
	return m.role_curation(themes)


# ---- the table itself (real) -----------------------------------------------

def test_table_covers_sets_1_to_16_and_validates():
	pwr.validate()
	assert sorted(pwr.ROLES) == list(range(1, 17))
	assert all(e["theme"] in pwr.THEMES for e in pwr.ROLES.values())


def test_real_table_pins_the_solid_door_and_gate_sets():
	# Solid: theme in the default allow-list and facet 0 >= 90% opaque.
	assert pwr.solid_sets() == (1, 2, 4, 5, 16)
	assert pwr.door_sets() == (1, 5, 16)
	assert pwr.gate_sets() == (5, 7)


def test_every_door_yes_set_has_opaque_facet4_at_least_50pct():
	for s in pwr.door_sets():
		assert pwr.ROLES[s]["f4_opaque_pct"] >= 50.0, s


def test_unclear_is_never_read_as_yes():
	assert pwr.ROLES[4]["door"] == pwr.UNCLEAR and 4 not in pwr.door_sets()
	assert pwr.ROLES[7]["door"] == pwr.UNCLEAR and 7 not in pwr.door_sets()
	assert pwr.ROLES[2]["gate"] == pwr.UNCLEAR and 2 not in pwr.gate_sets()


def test_dos_observations_agree_with_the_table():
	# docs/por-role-facets.md section 5 (T14.5): set 5 facet 4 draws a wooden door; set 13 facet 4
	# draws coral, not a door.
	assert pwr.ROLES[5]["door"] == pwr.YES
	assert pwr.ROLES[13]["door"] == pwr.NO
	assert pwr.ROLES[13]["theme"] == "coral" and pwr.ROLES[13]["f0_opaque_pct"] >= 90.0


def test_solid_themes_must_be_known_names():
	assert pwr.check_themes(("stone", "grey-brick")) == ("stone", "grey-brick")
	with pytest.raises(ValueError):
		pwr.check_themes(("marble",))
	with pytest.raises(ValueError):
		pwr.check_themes(())


def test_set10_is_unclear_and_never_a_solid_set():
	# The sheet says pale marble; the user's DOS note says red brick. The conflict is unresolved,
	# so the tag is "unclear", it is refused as a selectable theme, and it is not a solid set.
	assert pwr.ROLES[10]["theme"] == "unclear"
	assert 10 not in pwr.solid_sets()
	with pytest.raises(ValueError):
		pwr.check_themes(("unclear",))


# ---- the restriction (synthetic) --------------------------------------------

SYN = {
	1: {"theme": "stone", "f0_opaque_pct": 100.0, "door": "no", "f4_opaque_pct": 90.0, "gate": "no"},
	2: {"theme": "cave", "f0_opaque_pct": 100.0, "door": "yes", "f4_opaque_pct": 60.0, "gate": "no"},
	3: {"theme": "stone", "f0_opaque_pct": 85.0, "door": "no", "f4_opaque_pct": 10.0, "gate": "yes"},
	4: {"theme": "grey-brick", "f0_opaque_pct": 99.0, "door": "unclear", "f4_opaque_pct": 70.0,
		"gate": "unclear"},
}


def test_solid_sets_need_an_allowed_theme_and_90pct_opaque_facet0():
	assert pwr.solid_sets(roles=SYN) == (1, 4)                        # 2 is cave; 3 is 85%
	assert pwr.solid_sets(themes=("cave",), roles=SYN) == (2,)
	assert pwr.solid_sets(themes=("stone",), min_opaque=80.0, roles=SYN) == (1, 3)


def test_door_and_gate_sets_are_only_the_yes_entries():
	assert pwr.door_sets(roles=SYN) == (2,)
	assert pwr.gate_sets(roles=SYN) == (3,)


def test_role_choice_solid_is_restricted_to_the_allowed_sets():
	# Set 10 has the best facet 0 of the triple but is not a curated solid set (marble).
	table = {(10, 0): 950, (5, 0): 700, (13, 0): 800, (5, 4): 500, (10, 4): 980}
	rc = m.role_choice(table, (10, 5, 13), m.role_curation())
	assert (rc["solid"]["set"], rc["solid"]["facet"]) == (5, 0)
	assert rc["solid"]["source"] == "curated-solid-facet0" and rc["solid"]["fallback"] is False
	assert rc["solid"]["nibble"] == 5 * 1 + 0 + 1                     # set 5 is group 1
	# Set 10 has the best facet 4 but its door is not curated (door == no).
	assert (rc["door"]["set"], rc["door"]["facet"]) == (5, 4)
	assert rc["door"]["source"] == "curated-door-facet4" and rc["door"]["fallback"] is False


def test_door_falls_back_to_gate_facet3_then_arch_facet1_and_records_each():
	# Triple (7, 8, 10): no door=yes set, so the door falls back to facet 3 of a gate set (7).
	table = {(7, 3): 600, (8, 4): 900, (10, 4): 950, (8, 0): 500}
	rc = m.role_choice_curated(table, (7, 8, 10), m.role_curation())
	assert rc["door"]["source"] == "fallback-gate-facet3" and rc["door"]["fallback"] is True
	assert rc["door"]["set"] == 7 and rc["door"]["facet"] == 3
	# Triple (8, 10, 13): no gate set either, so facet 1 of any set (uncurated arch) is taken.
	table2 = {(8, 1): 400, (10, 4): 950, (13, 0): 300}
	rc2 = m.role_choice_curated(table2, (8, 10, 13), m.role_curation())
	assert rc2["door"]["source"] == "fallback-arch-facet1-uncurated" and rc2["door"]["fallback"]
	assert rc2["door"]["set"] == 8 and rc2["door"]["facet"] == 1
	# The solid binding of that triple has no curated set: it falls back, and says so.
	assert rc2["solid"]["fallback"] is True and rc2["solid"]["source"] == "fallback-any-set-facet0"


def test_role_choice_without_curation_is_the_round1_rule():
	table = {(5, 0): 600, (10, 0): 900, (13, 0): 700, (5, 4): 400, (10, 4): 300}
	rc = m.role_choice(table, (5, 10, 13))
	assert (rc["solid"]["set"], rc["solid"]["facet"]) == (10, 0)      # unrestricted: set 10 wins
	assert "source" not in rc["solid"] and rc["solid"]["fallback"] is False


def test_triple_eligibility_needs_a_solid_set_and_a_door_set():
	cur = m.role_curation()
	assert m.triple_eligible((5, 8, 1), cur)                          # 5 is both
	assert m.triple_eligible((2, 13, 16), cur)                        # 2 solid, 16 door
	assert not m.triple_eligible((8, 10, 13), cur)                    # neither
	assert not m.triple_eligible((2, 4, 13), cur)                     # solid only


def test_choose_role_sets_returns_only_eligible_triples():
	cur = m.role_curation()
	# Set 10 is the best facet 0 of everything, but it is not curated solid; the door is 13 facet 4.
	tables = [{(10, 0): 999, (13, 0): 800, (5, 0): 300, (5, 4): 500, (13, 4): 990, (16, 4): 200}]
	c = m.choose_role_sets(tables, cur)
	assert m.triple_eligible(c["sets"], cur)
	assert set(c["sets"]) & set(cur["solid"]) and set(c["sets"]) & set(cur["door"])
	assert c["eligible_triples"] > 0 and c["rule"] == m.ROLE_CHOICE_RULE


def test_choose_role_sets_refuses_when_no_triple_is_eligible():
	with pytest.raises(m.Refusal):
		m.choose_role_sets([{(8, 0): 900}], m.role_curation(), allowed=(8, 10, 13))


def test_run_refuses_solid_themes_without_role_facets(tmp_path):
	with pytest.raises(m.Refusal):
		m.run(tmp_path, tmp_path, tmp_path / "data" / "x", None, solid_themes=["stone"])
	assert not (tmp_path / "data").exists()


def test_cli_refuses_an_unknown_solid_theme(tmp_path, capsys):
	rc = m.main(["--install", str(tmp_path), "--frua", str(tmp_path), "--role-facets",
				 "--solid-themes", "marble", "--out", str(tmp_path / "data" / "x")])
	assert rc == m.FAIL_REFUSAL
	assert "unknown wall theme" in capsys.readouterr().err
	assert not (tmp_path / "data").exists()


def test_cli_refuses_solid_themes_without_role_facets(tmp_path, capsys):
	rc = m.main(["--install", str(tmp_path), "--frua", str(tmp_path), "--solid-themes", "stone",
				 "--out", str(tmp_path / "data" / "x")])
	assert rc == m.FAIL_REFUSAL
	assert "needs --role-facets" in capsys.readouterr().err


# ---- real data (skipped without the installs) -------------------------------

@pytest.mark.skipif(not RETAIL_FRUA, reason="FRUA DOS folder not set (OPENUA_FRUA_DOS)")
def test_real_table_opacity_matches_the_pixels_of_the_libraries():
	sets = m.load_frua(Path(RETAIL_FRUA))
	for sid in range(1, 17):
		for facet, key in ((0, "f0_opaque_pct"), (4, "f4_opaque_pct")):
			it = sets[sid]["items"][m.FACET_ITEMS[facet]]
			n = it["w"] * it["h"]
			op = sum(1 for v in it["px"][:n] if v != m.FRUA_TRANSPARENT) if n else 0
			pct = 100.0 * op / n if n else 0.0
			assert abs(pct - pwr.ROLES[sid][key]) < 0.05, (sid, facet, pct)


@pytest.mark.skipif(not (RETAIL_POR and RETAIL_FRUA and CENSUS.is_file()),
					reason="needs OPENUA_POR_INSTALL, OPENUA_FRUA_DOS and the LOAD_PIECES census")
def test_real_role_run_binds_only_curated_sets_and_records_no_fallback(tmp_path):
	out = tmp_path / "data" / "roles"
	doc = m.run(Path(RETAIL_POR), Path(RETAIL_FRUA), out, CENSUS, choose_sets=True,
				role_facets=True)
	assert doc["role_facets"]["fallbacks_total"] == 0
	cur = m.role_curation()
	assert doc["manifests"]
	for rel in doc["manifests"]:
		loaded = pt.load_manifest(out / rel)
		triple = loaded["art_sets"]
		assert m.triple_eligible(triple, cur)
		for slot, n in loaded["wall_bindings"].items():           # solid: facet 0, curated set
			group, facet = (n - 1) // 5, (n - 1) % 5
			assert facet == 0 and triple[group] in cur["solid"], (rel, slot, n)
		for slot, n in loaded["door_bindings"].items():           # door: facet 4, door=yes set
			group, facet = (n - 1) // 5, (n - 1) % 5
			assert facet == 4 and triple[group] in cur["door"], (rel, slot, n)
	for a, e in doc["areas"].items():
		assert e.get("role_fallbacks", []) == [], a
