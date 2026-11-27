#!/usr/bin/env python3
"""Curated FRUA wall-set roles for tools/por_wallset_match.py --role-facets (round 2).

Evidence: visual, read from sheets on 2026-11-27.
  - Theme, door and gate columns: a visual reading of 3x renders of facets 0, 3 and 4 of every
    set (data/work/por-wallset-roles-curation/roles-a.png and roles-b.png), cross-checked
    against the per-set sheets data/work/por-wallset-match/frua/set-NN.png.
  - Opacity columns: pixels, not visual. The share of a facet's pixels that are not index 255
    (FRUA transparent), over the real 8X8DB.TLB / 8X8DC.TLB pieces (items 8, 18, 27, 36, 45).
    Recomputed by tests/test_por_wallset_roles.py when OPENUA_FRUA_DOS is set.
  - In-game evidence (docs/por-role-facets.md section 5, T14.5, DOSBox-X): set 5 facet 4 draws a
    wooden door; set 13 facet 4 draws coral. Both agree with this table.
Labels: door / gate use yes, no or unclear. "unclear" means the picture did not settle the
question; it is never read as yes. Nothing here is verified in DOS beyond the two sets above.
Not a PoR observation: these tags say what FRUA's own art looks like, not what PoR's walls are.
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, Optional, Tuple

EVIDENCE = "visual, read from sheets on 2026-11-27"
YES, NO, UNCLEAR = "yes", "no", "unclear"
TRI = (YES, NO, UNCLEAR)

# Theme tags for facet 0 (the plain wall). "none" = facet 0 is unusable (8x1, fully transparent).
# "unclear" = the sheet and another observation disagree (set 10: sheet marble, the user's DOS note
# red brick). Never selectable as a solid theme (check_themes refuses it).
THEMES = ("grey-brick", "red-brick", "stone", "wood", "cave", "coral", "vine", "ice", "other", "none",
		  "unclear")
SELECTABLE_THEMES = tuple(t for t in THEMES if t != "unclear")

# Solid walls use facet 0 of a set whose theme is in this list and whose facet 0 is >= 90% opaque.
SOLID_THEMES_DEFAULT = ("grey-brick", "red-brick", "stone")
SOLID_MIN_OPAQUE_PCT = 90.0

# set: theme of facet 0, opaque % of facet 0, door (facet 4), opaque % of facet 4, gate (facet 3),
# and a one-line note on what the sheet shows.
ROLES: Dict[int, Dict[str, Any]] = {
	1: {"theme": "stone", "f0_opaque_pct": 100.0, "door": YES, "f4_opaque_pct": 83.2,
		"gate": NO, "note": "grey cobble wall; f4 arched wooden door with studs; f3 plank door with ring"},
	2: {"theme": "stone", "f0_opaque_pct": 100.0, "door": NO, "f4_opaque_pct": 54.1,
		"gate": UNCLEAR, "note": "grey cobble; f4 wall torch in a stone roundel; f3 stone block with barred window"},
	3: {"theme": "other", "f0_opaque_pct": 100.0, "door": NO, "f4_opaque_pct": 16.0,
		"gate": NO, "note": "sandstone-tan block; f3 tan arch; f4 vines and cracks"},
	4: {"theme": "grey-brick", "f0_opaque_pct": 100.0, "door": UNCLEAR, "f4_opaque_pct": 63.5,
		"gate": NO, "note": "grey brick; f3 rubble and a broken hole; f4 grey stone block with a barred window, no door leaf"},
	5: {"theme": "grey-brick", "f0_opaque_pct": 100.0, "door": YES, "f4_opaque_pct": 73.6,
		"gate": YES, "note": "grey brick; f3 studded iron gate with bars; f4 arched wooden door with studs (DOS-observed)"},
	6: {"theme": "cave", "f0_opaque_pct": 96.3, "door": NO, "f4_opaque_pct": 77.3,
		"gate": NO, "note": "brown rock cave; f3 rock ledge; f4 rock with a torch"},
	7: {"theme": "wood", "f0_opaque_pct": 100.0, "door": UNCLEAR, "f4_opaque_pct": 58.0,
		"gate": YES, "note": "grey weathered planks; f3 iron portcullis; f4 grey stone block with a barred window"},
	8: {"theme": "wood", "f0_opaque_pct": 100.0, "door": NO, "f4_opaque_pct": 34.5,
		"gate": NO, "note": "brown planks; f3 arched wooden door; f4 fireplace"},
	9: {"theme": "none", "f0_opaque_pct": 0.0, "door": NO, "f4_opaque_pct": 0.0,
		"gate": NO, "note": "facets 0 and 4 are 8x1 and fully transparent; f3 spears and skulls"},
	10: {"theme": "unclear", "f0_opaque_pct": 100.0, "door": NO, "f4_opaque_pct": 47.2,
		 "gate": NO, "note": "sheet: pale marble slab, no brick lines. User's DOS note (2026-11-27) says "
							 "red brick. Conflict left unresolved, so not a solid set; f3 torch; f4 fireplace"},
	11: {"theme": "vine", "f0_opaque_pct": 55.1, "door": NO, "f4_opaque_pct": 43.2,
		 "gate": NO, "note": "jungle trees (f0 55% opaque, below the solid gate); f3 bushes; f4 palm fronds"},
	12: {"theme": "none", "f0_opaque_pct": 0.0, "door": NO, "f4_opaque_pct": 43.2,
		 "gate": NO, "note": "facet 0 is 8x1 and fully transparent; f3 bushes; f4 palm fronds"},
	13: {"theme": "coral", "f0_opaque_pct": 98.0, "door": NO, "f4_opaque_pct": 34.3,
		 "gate": NO, "note": "teal coral; f4 teal crystals (DOS-observed: coral, not a door)"},
	14: {"theme": "coral", "f0_opaque_pct": 97.7, "door": NO, "f4_opaque_pct": 34.3,
		 "gate": NO, "note": "teal coral; f4 teal crystals"},
	15: {"theme": "other", "f0_opaque_pct": 98.1, "door": NO, "f4_opaque_pct": 57.1,
		 "gate": NO, "note": "orange-red rock, not brown cave; f3 and f4 demon faces"},
	16: {"theme": "red-brick", "f0_opaque_pct": 100.0, "door": YES, "f4_opaque_pct": 65.0,
		 "gate": NO, "note": "red brick; f3 arched red door (a door, not a gate); f4 red wooden door with a barred grate"},
}


def _roles(roles: Optional[Dict[int, Dict[str, Any]]]) -> Dict[int, Dict[str, Any]]:
	return ROLES if roles is None else roles


def check_themes(themes: Iterable[str]) -> Tuple[str, ...]:
	"""The theme names given (e.g. --solid-themes), checked against THEMES. Raises ValueError."""
	out = tuple(themes)
	bad = [t for t in out if t not in SELECTABLE_THEMES]
	if not out or bad:
		raise ValueError("unknown wall theme(s) %s; allowed: %s"
						 % (", ".join(bad) or "(none given)", ", ".join(SELECTABLE_THEMES)))
	return out


def solid_sets(themes: Iterable[str] = SOLID_THEMES_DEFAULT,
			   min_opaque: float = SOLID_MIN_OPAQUE_PCT,
			   roles: Optional[Dict[int, Dict[str, Any]]] = None) -> Tuple[int, ...]:
	"""Sets whose facet-0 theme is in `themes` and whose facet 0 is at least `min_opaque` % opaque."""
	want = set(themes)
	return tuple(sorted(s for s, r in _roles(roles).items()
						if r["theme"] in want and r["f0_opaque_pct"] >= min_opaque))


def door_sets(roles: Optional[Dict[int, Dict[str, Any]]] = None) -> Tuple[int, ...]:
	"""Sets whose facet 4 is curated as a door (door == yes)."""
	return tuple(sorted(s for s, r in _roles(roles).items() if r["door"] == YES))


def gate_sets(roles: Optional[Dict[int, Dict[str, Any]]] = None) -> Tuple[int, ...]:
	"""Sets whose facet 3 is curated as a portcullis or gate (gate == yes)."""
	return tuple(sorted(s for s, r in _roles(roles).items() if r["gate"] == YES))


def validate(roles: Optional[Dict[int, Dict[str, Any]]] = None) -> None:
	"""The table must name sets 1..16 once each, with known tags and percentages in 0..100."""
	r = _roles(roles)
	if sorted(r) != list(range(1, 17)):
		raise ValueError("roles must cover sets 1..16 exactly")
	for s, e in r.items():
		if e["theme"] not in THEMES:
			raise ValueError("set %d: unknown theme %r" % (s, e["theme"]))
		for key in ("door", "gate"):
			if e[key] not in TRI:
				raise ValueError("set %d: %s must be yes, no or unclear" % (s, key))
		for key in ("f0_opaque_pct", "f4_opaque_pct"):
			if not 0.0 <= float(e[key]) <= 100.0:
				raise ValueError("set %d: %s out of range" % (s, key))


validate()
