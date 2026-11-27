#!/usr/bin/env python3
"""Status: OBSERVATION-VS-DESIGN COMPARISON. Original side only; playable: false.

Compares, key by key, what the scripted route A (tools/por_slice_route.py) says the DESIGN does
with what the ORIGINAL Pool of Radiance was observed to do, when the same keys were sent in the
DOSBox-X run (docs/por-route-live.md). Nothing here runs the design.
The design side is read from the route file only; the original side is read from the run's
records.jsonl and its window screenshots.

What it does
  * Screenshot classifier (pixel features only, no shot names). Each window PNG is decoded with
    tools/por_view_tiles.py (read_png, to_ega_frame: origin (8, 51), 2x2 pixel doubling, EGA
    indices). From the 320x200 frame it reads:
      view       right-hand panel rows 4..119, columns 160..315: share of EGA 8 (dark grey).
                 combat when >= COMBAT_GREY_MIN, map when <= MAP_GREY_MAX, else unknown.
      bar        bottom bar rows 192..199. Ground = most common colour there. No ink -> empty;
                 grey ground -> combat-command; black ground with only white (15) ink ->
                 press-enter; black ground with green (10) and white ink -> map-command when the
                 ink reaches column >= MAP_BAR_RIGHT_MIN, else encounter-choice; anything else
                 -> unknown.
      pane       message pane rows 136..179, columns 8..311: count of green (10) text ink.
                 >= MSG_TEXT_MIN -> text; 0 -> empty; between -> unknown. A SHA-256 of the pane
                 pixels is kept, so the pane can be compared with the previous screenshot.
      class      combat (view combat); encounter (map view, encounter-choice bar); map (map view,
                 any other known bar); unknown otherwise. A class is never guessed.
  * Sequence. The observed order is the records.jsonl line order. An extra screenshot named
    x<NNN>-<label>.png (a key sent outside the record list, e.g. the flee key) is placed just
    before the LAST record of index NNN. A key that was sent twice (the first send was eaten by a
    random-encounter menu) keeps both lines; the first is SUPERSEDED and not used, because its
    screenshot file was overwritten by the resend.
  * Observed kinds per record: combat, encounter, message (pane text that differs from the
    previous screenshot's pane), area (the map field [GEO file, block] changed), unknown. Text
    that is identical to the previous pane is a CARRY-OVER (the original keeps the last text on
    screen), and it is not counted as a new message.
  * Design kinds per index: the route record whose n == index + 1 (the route numbers its design
    keys 1..N; the PoR key list has the same total, so index = n - 1). Fires map as
    message -> message, combat -> combat, passage -> area.
  * Passage pairs. A design passage into area A is paired with an observed area change into
    area A at the same index (offset 0) or one index later (offset 1, the one-step-early
    reading, route flag D1). A paired transfer is not a difference. The gateway text on a
    transfer into area ARRIVAL_TEXT_DEST (11) is the design's arrival text (route
    por-slice-route.md, "established"); a message on any other transfer is not attributed.
  * Verdict per index (index 0..N-1): not-sent (no record), agree, agree (one step offset),
    design-only (design fires a kind the original did not show), original-only (original showed a
    kind the design lacks), different-kind (both, not the same), not-comparable (the observed
    class is unknown, or the walk differs from the design before this key so no cell-level
    comparison exists and no kind difference was found).
  * Position check per record: expected (cell, facing) is the design state at the same index when
    the PoR key list equals the design key list up to that key; a PoR-only key expects the
    segment's last design state; otherwise no expectation.
  * Summary (counts per verdict; per cell plane-2 value of the observed cell; position counts)
    and a list of design defects the data supports, each citing indices.

What it does NOT claim
  * Nothing about the design's runtime. The design is read from the route file, not run.
  * A screen class is what the window showed when the shot was taken, not a game rule.
  * The thresholds are stated constants fitted to the one run's shots (see the Markdown).
  * One run. A carry-over, or two identical texts in a row, cannot be told apart from one
    firing: the pane pixels are the only evidence.

Usage
  python tools/por_route_compare.py [--route ROUTE.json] [--route-id A] [--records records.jsonl]
      [--shots DIR] [-o OUT] [--install DIR]

Defaults: the route, records and shots of run1 (git-ignored data/work folders), and
-o data/work/por-route-compare/run1. OUT must have an ancestor folder named data and must not be
inside --install (when given). Output: OUT/comparison.json and OUT/comparison.md, deterministic
(sorted keys, no timestamps, input names and SHA-256 only). Exit codes: 0 ok; 2 refused.
Stdlib only, plus tools/por_view_tiles.py (its PNG decoder and EGA frame).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import por_view_tiles as vt  # noqa: E402

SCHEMA = "openua.por-route-compare"
SCHEMA_VERSION = 1
TOOL = "tools/por_route_compare.py"
PLAYABLE = False
JSON_NAME = "comparison.json"
MD_NAME = "comparison.md"

DEFAULT_ROUTE = ROOT / "data" / "work" / "por-slice-route" / "run1" / "route.json"
DEFAULT_RECORDS = ROOT / "data" / "work" / "por-route-live" / "run1" / "records.jsonl"
DEFAULT_SHOTS = ROOT / "data" / "work" / "por-route-live" / "run1"
DEFAULT_OUT = ROOT / "data" / "work" / "por-route-compare" / "run1"

# EGA indices used by the window (from the decoded 320x200 frame).
BLACK = 0
GREY = 8
TEXT_INK = 10        # light green: message text and command-bar words
WHITE = 15           # white: highlighted letters, press prompt

# Frame regions (320x200 frame coordinates).
BAR_ROWS = range(192, 200)
PANE_ROWS = range(136, 180)
PANE_COLS = range(8, 312)
RIGHT_ROWS = range(4, 120)
RIGHT_COLS = range(160, 316)

# Thresholds (stated; fitted to the run1 shots, see docs/por-route-compare.md).
COMBAT_GREY_MIN = 0.5      # right panel share of EGA 8 at or above: combat view
MAP_GREY_MAX = 0.05        # at or below: map view
MSG_TEXT_MIN = 100         # green text pixels in the pane at or above: text
MAP_BAR_RIGHT_MIN = 227    # bar ink reaching this column: map-command bar (else encounter-choice)

# Field map: [GEO file, block] of the map a shot was taken on (docs/por-route-live.md).
AREA_OF_GEO = {2: 10, 3: 11}
# A transfer into this area shows the design's arrival text (route established list, id 19).
ARRIVAL_TEXT_DEST = {11}

EXTRA_SHOT_RE = re.compile(r"^x(\d{3})-[a-z]+\.png$")
FACING_CODE = {"N": 0, "E": 2, "S": 4, "W": 6}

KIND_OF_FIRE = {"message": "message", "combat": "combat", "passage": "area"}

# Frames the author looked at by eye. Not classifier input: a check of the classifier only.
VALIDATION_FACTS = [
	{"index": 4, "pane": "text", "bar": "encounter-choice", "note": "text + encounter bar"},
	{"index": 20, "pane": "empty", "bar": "map-command", "note": "empty message window, map bar"},
	{"index": 22, "pane": "empty", "bar": "map-command", "note": "empty message window, map bar"},
	{"index": 26, "pane": "empty", "bar": "map-command", "note": "empty message window, map bar"},
	{"index": 69, "pane": "empty", "bar": "map-command", "note": "empty message window, map bar"},
	{"index": 76, "pane": "empty", "bar": "map-command", "note": "empty message window, map bar"},
	{"index": 79, "pane": "empty", "bar": "map-command", "note": "empty message window, map bar"},
	{"index": 45, "pane": "text", "bar": None, "note": "text (bar not stated)"},
	{"index": 48, "pane": "text", "bar": None, "note": "text, partly printed (bar not stated)"},
	{"index": 82, "pane": "text", "bar": "press-enter", "note": "text + press-enter bar"},
	{"index": 83, "view": "combat", "note": "combat view"},
]

VERDICTS = ("agree", "agree (one step offset)", "design-only", "original-only",
            "different-kind", "not-sent", "not-comparable")


class PorRouteCompareError(Exception):
	"""A named refusal: a missing or malformed input, an unreadable shot, or a forbidden output."""


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
	return hashlib.sha256(path.read_bytes()).hexdigest()


def _require_file(path: Path, what: str) -> None:
	if not path.is_file():
		raise PorRouteCompareError("missing input: %s not found: %s" % (what, path))


def load_route(path: Path, route_id: str) -> Dict[str, Any]:
	_require_file(path, "route")
	try:
		doc = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise PorRouteCompareError("route file is not readable JSON (%s): %s" % (path.name, exc))
	routes = doc.get("routes") if isinstance(doc, dict) else None
	if not isinstance(routes, dict) or route_id not in routes:
		raise PorRouteCompareError("route file has no route %r" % route_id)
	segments = routes[route_id].get("segments")
	if not isinstance(segments, list) or not segments:
		raise PorRouteCompareError("route %r has no segments" % route_id)
	segs: List[Dict[str, Any]] = []
	design_by_n: Dict[int, Dict[str, Any]] = {}
	design_count = 0
	por_count = 0
	for seg in segments:
		try:
			sid = seg["id"]
			keys_por = list(seg["keys_por"])
			keys_design = list(seg["keys_design"])
			recs = list(seg["records"])
		except (KeyError, TypeError) as exc:
			raise PorRouteCompareError("route segment is missing a field: %s" % exc)
		if len(recs) != len(keys_design):
			raise PorRouteCompareError("segment %s: %d design records for %d design keys"
			                           % (sid, len(recs), len(keys_design)))
		for k, rec in enumerate(recs):
			design_count += 1
			if rec.get("n") != design_count:
				raise PorRouteCompareError("segment %s: design record numbered %r, expected %d"
				                           % (sid, rec.get("n"), design_count))
			design_by_n[design_count] = rec
		segs.append({"id": sid, "keys_por": keys_por, "keys_design": keys_design,
		             "records": recs, "por_start": por_count})
		por_count += len(keys_por)
	if por_count != design_count:
		raise PorRouteCompareError("PoR key count %d differs from design key count %d; "
		                           "index numbering is not shared" % (por_count, design_count))
	return {"id": route_id, "segments": segs, "design_by_n": design_by_n, "total": por_count}


def load_records(path: Path) -> List[Dict[str, Any]]:
	_require_file(path, "records")
	rows: List[Dict[str, Any]] = []
	lines = path.read_text(encoding="utf-8").split("\n")
	if lines and lines[-1] == "":
		lines.pop()
	for no, text in enumerate(lines, 1):
		try:
			rec = json.loads(text)
		except ValueError as exc:
			raise PorRouteCompareError("records line %d is not valid JSON (truncated?): %s" % (no, exc))
		for field in ("index", "segment", "key", "pos", "map", "shot", "cell_plane2", "match"):
			if field not in rec:
				raise PorRouteCompareError("records line %d has no field %r" % (no, field))
		if not isinstance(rec["index"], int) or isinstance(rec["index"], bool) or rec["index"] < 0:
			raise PorRouteCompareError("records line %d: index %r is not a non-negative integer"
			                           % (no, rec["index"]))
		if not (isinstance(rec["pos"], list) and len(rec["pos"]) == 3):
			raise PorRouteCompareError("records line %d: pos is not [x, y, facing]" % no)
		rec["line"] = no
		rows.append(rec)
	if not rows:
		raise PorRouteCompareError("records file has no records: %s" % path.name)
	by_index: Dict[int, str] = {}
	for rec in rows:
		prev = by_index.get(rec["index"])
		if prev is not None and prev != rec["key"]:
			raise PorRouteCompareError("duplicate index %d with different keys (%s, %s)"
			                           % (rec["index"], prev, rec["key"]))
		by_index[rec["index"]] = rec["key"]
	return rows


# --------------------------------------------------------------------------
# Screenshot classifier
# --------------------------------------------------------------------------

def _shot_frame(path: Path) -> List[List[int]]:
	try:
		_w, _h, px = vt.read_png(path)
		return vt.to_ega_frame(px)
	except vt.PorViewError as exc:
		raise PorRouteCompareError("shot %s cannot be decoded: %s" % (path.name, exc))


def bar_features(frame: Sequence[Sequence[int]]) -> Dict[str, Any]:
	rows = [frame[y] for y in BAR_ROWS]
	ground = Counter(v for r in rows for v in r).most_common(1)[0][0]
	ink = [(x, v) for r in rows for x, v in enumerate(r) if v != ground]
	colours = sorted(set(v for _x, v in ink))
	right = max((x for x, _v in ink), default=-1)
	return {"ground": ground, "ink_colours": colours, "ink_pixels": len(ink), "right": right}


def bar_kind(f: Dict[str, Any]) -> str:
	if f["ink_pixels"] == 0:
		return "empty"
	colours = set(f["ink_colours"])
	if f["ground"] == GREY and colours <= {TEXT_INK, WHITE}:
		return "combat-command"
	if f["ground"] == BLACK and colours == {WHITE}:
		return "press-enter"
	if f["ground"] == BLACK and colours <= {TEXT_INK, WHITE} and TEXT_INK in colours:
		return "map-command" if f["right"] >= MAP_BAR_RIGHT_MIN else "encounter-choice"
	return "unknown"


def classify_frame(frame: Sequence[Sequence[int]]) -> Dict[str, Any]:
	right = [frame[y][x] for y in RIGHT_ROWS for x in RIGHT_COLS]
	grey = sum(1 for v in right if v == GREY) / float(len(right))
	if grey >= COMBAT_GREY_MIN:
		view = "combat"
	elif grey <= MAP_GREY_MAX:
		view = "map"
	else:
		view = "unknown"
	bar = bar_features(frame)
	kind = bar_kind(bar)
	pane = [frame[y][x] for y in PANE_ROWS for x in PANE_COLS]
	text_px = sum(1 for v in pane if v == TEXT_INK)
	if text_px >= MSG_TEXT_MIN:
		pane_class = "text"
	elif text_px == 0:
		pane_class = "empty"
	else:
		pane_class = "unknown"
	if view == "combat":
		cls = "combat"
	elif view == "map" and kind == "encounter-choice":
		cls = "encounter"
	elif view == "map" and kind in ("map-command", "press-enter", "empty"):
		cls = "map"
	else:
		cls = "unknown"
	return {
		"view": view,
		"grey_share": round(grey, 4),
		"bar": kind,
		"bar_ground": bar["ground"],
		"bar_ink_colours": bar["ink_colours"],
		"bar_right": bar["right"],
		"pane": pane_class,
		"pane_text_pixels": text_px,
		"pane_sha256": hashlib.sha256(bytes(pane)).hexdigest(),
		"class": cls,
	}


def shot_file(shots: Path, name: str) -> Path:
	"""The PNG for a shot name (records give the name without .png; extras give it with)."""
	return shots / (name if name.endswith(".png") else name + ".png")


def classify_shot(path: Path) -> Dict[str, Any]:
	if not path.is_file():
		raise PorRouteCompareError("missing shot: %s" % path.name)
	return classify_frame(_shot_frame(path))


# --------------------------------------------------------------------------
# Sequence and observations
# --------------------------------------------------------------------------

def build_sequence(rows: List[Dict[str, Any]], shots: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
	"""Return the time-ordered items and the names of extra shots not attached to a record."""
	referenced = {r["shot"] + ".png" for r in rows}
	extras: Dict[int, List[str]] = {}
	unattached: List[str] = []
	if shots.is_dir():
		for p in sorted(shots.iterdir()):
			m = EXTRA_SHOT_RE.match(p.name)
			if m and p.name not in referenced:
				extras.setdefault(int(m.group(1)), []).append(p.name)
	last_line = {}
	for r in rows:
		last_line[r["index"]] = r["line"]
	indexes = set(r["index"] for r in rows)
	for idx in sorted(extras):
		if idx not in indexes:
			unattached.extend(extras.pop(idx))
	seq: List[Dict[str, Any]] = []
	for r in rows:
		if r["index"] in extras and last_line[r["index"]] == r["line"]:
			for name in extras.pop(r["index"]):
				seq.append({"kind": "extra", "shot": name[:-4], "index": None, "rec": None})
		seq.append({"kind": "record", "shot": r["shot"], "index": r["index"], "rec": r,
		            "superseded": last_line[r["index"]] != r["line"]})
	for name in unattached:
		seq.append({"kind": "extra", "shot": name[:-4], "index": None, "rec": None})
	return seq, unattached


def observe(rows: List[Dict[str, Any]], shots: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
	seq, _unattached = build_sequence(rows, shots)
	cache: Dict[str, Dict[str, Any]] = {}
	start = shots / "start.png"
	prev_pane: Optional[str] = None
	if start.is_file():
		cache["start"] = classify_shot(start)
		prev_pane = cache["start"]["pane_sha256"]
	prev_map: Optional[List[int]] = None
	out: List[Dict[str, Any]] = []
	for item in seq:
		if item.get("superseded"):
			continue     # its screenshot file was overwritten by the resend: not classified, not in the chain
		if item["shot"] not in cache:
			cache[item["shot"]] = classify_shot(shot_file(shots, item["shot"]))
		c = cache[item["shot"]]
		kinds: List[str] = []
		carry = False
		if c["class"] == "unknown" or c["pane"] == "unknown":
			kinds.append("unknown")
		if c["class"] == "combat":
			kinds.append("combat")
		elif c["class"] == "encounter":
			kinds.append("encounter")
		if c["pane"] == "text":
			if prev_pane != c["pane_sha256"] and c["class"] != "combat":
				kinds.append("message")
			else:
				carry = True
		rec = item["rec"]
		if rec is not None:
			if prev_map is not None and rec["map"] != prev_map:
				kinds.append("area")
			prev_map = list(rec["map"])
		prev_pane = c["pane_sha256"]
		out.append({"item": item, "shot": item["shot"], "index": item["index"], "class": c,
		            "kinds": sorted(set(kinds)), "pane_carry": carry,
		            "map_after": list(rec["map"]) if rec is not None else None})
	return out, cache


# --------------------------------------------------------------------------
# Join
# --------------------------------------------------------------------------

def _facing_of(rec: Dict[str, Any]) -> Optional[int]:
	return FACING_CODE.get(rec.get("facing"))


def por_index_table(route: Dict[str, Any]) -> List[Dict[str, Any]]:
	table: List[Dict[str, Any]] = []
	idx = 0
	for seg in route["segments"]:
		recs = seg["records"]
		for k, key in enumerate(seg["keys_por"]):
			aligned = (k < len(recs) and seg["keys_por"][:k + 1] == seg["keys_design"][:k + 1])
			if k < len(recs):
				exp_rec = recs[k]
				position_kind = "aligned" if aligned else "misaligned"
			else:
				exp_rec = recs[-1]
				position_kind = "por-only"
			table.append({"index": idx, "segment": seg["id"], "offset": k, "key_por": key,
			              "key_design": seg["keys_design"][k] if k < len(recs) else None,
			              "position_kind": position_kind, "exp_rec": exp_rec})
			idx += 1
	return table


def design_fire(route: Dict[str, Any], index: int) -> Optional[Dict[str, Any]]:
	rec = route["design_by_n"].get(index + 1)
	if rec is None:
		return None
	return rec.get("fires")


def find_pairs(route: Dict[str, Any], obs_by_index: Dict[int, Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
	"""Pair each design passage with an observed area change into the same area at offset 0 or +1."""
	pairs: Dict[int, Dict[str, Any]] = {}
	used_obs = set()
	for n in sorted(route["design_by_n"]):
		fire = route["design_by_n"][n].get("fires")
		if not fire or fire.get("kind") != "passage":
			continue
		j = n - 1
		dest = fire.get("dest_area")
		best = None
		for off in (0, 1):
			i = j + off
			o = obs_by_index.get(i)
			if o is None or i in used_obs or "area" not in o["kinds"]:
				continue
			if AREA_OF_GEO.get(o["map_after"][0]) != dest:
				continue
			best = (i, off)
			break
		if best is None:
			continue
		i, off = best
		used_obs.add(i)
		pair = {"design_index": j, "observed_index": i, "offset": off, "dest_area": dest}
		pairs[j] = pair
		pairs[i] = pair
	return pairs


def _design_kinds(route: Dict[str, Any], index: int) -> set:
	fire = design_fire(route, index)
	if not fire:
		return set()
	kind = KIND_OF_FIRE.get(fire.get("kind"))
	return {kind} if kind else set()


def _design_text(route: Dict[str, Any], index: int) -> str:
	fire = design_fire(route, index)
	if not fire:
		return ""
	if fire.get("kind") == "message":
		return "message %s (value %s)" % (fire.get("text_id"), fire.get("value"))
	if fire.get("kind") == "combat":
		return "combat %s (%s)" % (fire.get("event"), fire.get("encounter"))
	if fire.get("kind") == "passage":
		return "passage %s to area %s" % (fire.get("event"), fire.get("dest_area"))
	return str(fire.get("kind"))


def compute_verdicts(route: Dict[str, Any], rows: List[Dict[str, Any]], observations: List[Dict[str, Any]]
                     ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
	"""Return (per-index rows, per-line position rows)."""
	por = por_index_table(route)
	total = route["total"]
	last_obs: Dict[int, Dict[str, Any]] = {}
	for o in observations:
		if o["item"]["kind"] == "record" and not o["item"]["superseded"]:
			last_obs[o["index"]] = o
	lines_by_index: Dict[int, List[Dict[str, Any]]] = {}
	for r in rows:
		lines_by_index.setdefault(r["index"], []).append(r)
	pairs = find_pairs(route, last_obs)
	index_rows: List[Dict[str, Any]] = []
	for p in por:
		i = p["index"]
		notes: List[str] = []
		recs = lines_by_index.get(i, [])
		row: Dict[str, Any] = {"index": i, "segment": p["segment"], "offset": p["offset"],
		                       "key_por": p["key_por"], "key_design": p["key_design"],
		                       "position_kind": p["position_kind"], "lines": len(recs),
		                       "superseded_lines": sum(1 for r in recs if r["line"] != recs[-1]["line"]) if recs else 0,
		                       "design": {"fires": _design_text(route, i),
		                                  "kinds": sorted(_design_kinds(route, i))}}
		pair = pairs.get(i)
		row["pair"] = dict(pair) if pair else None
		if not recs:
			row["verdict"] = "not-sent"
			row["notes"] = ["no record: %s" % ("the key was not sent (no message on screen, or after the fight)")]
			index_rows.append(row)
			continue
		last = recs[-1]
		o = last_obs.get(i)
		row["shot"] = last["shot"]
		row["cell_plane2"] = last["cell_plane2"]
		row["observed"] = {"class": o["class"]["class"], "view": o["class"]["view"],
		                   "bar": o["class"]["bar"], "pane": o["class"]["pane"],
		                   "kinds": o["kinds"], "pane_carry": o["pane_carry"],
		                   "map_after": o["map_after"]}
		if "unknown" in o["kinds"] or o["class"]["class"] == "unknown":
			row["verdict"] = "not-comparable"
			row["notes"] = ["observed class unknown (view %s, bar %s, pane %s)"
			                % (o["class"]["view"], o["class"]["bar"], o["class"]["pane"])]
			index_rows.append(row)
			continue
		dk = _design_kinds(route, i)
		ok = set(k for k in o["kinds"] if k != "unknown")
		if pair is not None:
			dk.discard("area")
			ok.discard("area")
			if pair["dest_area"] in ARRIVAL_TEXT_DEST:
				ok.discard("message")
				notes.append("gateway text attributed to the design's arrival text (route established)")
		if o["pane_carry"]:
			notes.append("pane text carried over from the previous screen (not a new message)")
		only_d = dk - ok
		only_o = ok - dk
		if pair is not None and pair["offset"] == 1 and not only_d and not only_o:
			verdict = "agree (one step offset)"
		elif only_d and only_o:
			verdict = "different-kind"
		elif only_o:
			verdict = "original-only"
		elif only_d:
			verdict = "design-only"
		else:
			verdict = "agree"
			if pair is not None and pair["offset"] == 0:
				notes.append("transfer agrees at the same index")
			if p["position_kind"] != "aligned" and not (pair is not None):
				verdict = "not-comparable"
				notes.append("the PoR key list differs from the design before this key (%s); "
				             "no cell-level comparison, no kind difference" % p["segment"])
		if pair is not None and pair["offset"] == 1:
			notes.append("design passage at index %d, original transfer at index %d (one step offset)"
			             % (pair["design_index"], pair["observed_index"]))
		if verdict in ("design-only",):
			notes.append("design fires %s; the original showed nothing new" % sorted(only_d))
		if verdict in ("original-only", "different-kind"):
			notes.append("original shows %s with no design counterpart" % sorted(only_o))
		if p["position_kind"] == "misaligned" and verdict != "agree (one step offset)":
			notes.append("position not compared: the PoR key list differs from the design here")
		if p["position_kind"] == "por-only":
			notes.append("PoR-only key: the design has no key here")
		row["verdict"] = verdict
		row["notes"] = notes
		index_rows.append(row)
	position_rows = position_check(route, por, rows)
	return index_rows, position_rows


def position_check(route: Dict[str, Any], por: List[Dict[str, Any]], rows: List[Dict[str, Any]]
                   ) -> List[Dict[str, Any]]:
	by_index = {p["index"]: p for p in por}
	out: List[Dict[str, Any]] = []
	for r in rows:
		p = by_index.get(r["index"])
		exp = None
		reason = ""
		if p is not None:
			er = p["exp_rec"]
			if p["position_kind"] == "aligned":
				exp = [er["cell_por"][0], er["cell_por"][1], _facing_of(er)]
			elif p["position_kind"] == "por-only":
				exp = [er["cell_por"][0], er["cell_por"][1], _facing_of(er)]
				reason = "PoR-only key: expects the segment's last design state"
			else:
				reason = "PoR key list differs from the design before this key"
		got = list(r["pos"])
		if exp is None:
			status = "no-expectation"
		elif got == exp:
			status = "match"
		else:
			status = "mismatch"
		row ={"line": r["line"], "index": r["index"], "key": r["key"], "expected": exp,
		       "observed": got, "status": status, "reason": reason}
		out.append(row)
	# A first send that was superseded keeps its own state; mark it.
	counts = Counter(r["index"] for r in rows)
	last_line = {}
	for r in rows:
		last_line[r["index"]] = r["line"]
	for row in out:
		if counts[row["index"]] > 1 and row["line"] != last_line[row["index"]]:
			row["reason"] = (row["reason"] + "; " if row["reason"] else "") + \
				"superseded: the key was sent again later (first send eaten by a menu, per docs/por-route-live.md)"
	return out


# --------------------------------------------------------------------------
# Summary, validation, defects
# --------------------------------------------------------------------------

def validate(observations: List[Dict[str, Any]]) -> Dict[str, Any]:
	last: Dict[int, Dict[str, Any]] = {}
	for o in observations:
		if o["item"]["kind"] == "record" and not o["item"]["superseded"]:
			last[o["index"]] = o
	checks: List[Dict[str, Any]] = []
	for fact in VALIDATION_FACTS:
		o = last.get(fact["index"])
		if o is None:
			checks.append({"index": fact["index"], "field": "record", "viewed": "sent",
			               "classified": "not sent", "agree": False, "note": fact["note"]})
			continue
		c = o["class"]
		for field in ("pane", "bar", "view"):
			if field not in fact or fact[field] is None:
				continue
			got = c[field]
			checks.append({"index": fact["index"], "field": field, "viewed": fact[field],
			               "classified": got, "agree": got == fact[field], "note": fact["note"]})
	agree = sum(1 for c in checks if c["agree"])
	return {"checks": checks, "agree": agree, "total": len(checks),
	        "note": "facts viewed by the author; not classifier input"}


def summarise(index_rows: List[Dict[str, Any]], position_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
	verdicts = Counter(r["verdict"] for r in index_rows)
	by_p2: Dict[str, Counter] = {}
	for r in index_rows:
		if r["verdict"] == "not-sent":
			continue
		key = str(r.get("cell_plane2"))
		by_p2.setdefault(key, Counter())[r["verdict"]] += 1
	pos = Counter(p["status"] for p in position_rows)
	return {
		"indexes": len(index_rows),
		"verdicts": {v: verdicts.get(v, 0) for v in VERDICTS},
		"by_plane2": {k: {v: c.get(v, 0) for v in VERDICTS if c.get(v, 0)} for k, c in sorted(by_p2.items(), key=lambda kv: int(kv[0]))},
		"position": {"records": len(position_rows), "match": pos.get("match", 0),
		             "mismatch": pos.get("mismatch", 0), "no_expectation": pos.get("no-expectation", 0)},
	}


def defects(index_rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	by_v: Dict[str, List[int]] = {}
	for r in index_rows:
		by_v.setdefault(r["verdict"], []).append(r["index"])
	d128 = [r["index"] for r in index_rows if r["verdict"] == "design-only"
	        and "message" in (r["design"].get("kinds") or [])]
	pairs1 = sorted(r["index"] for r in index_rows if r["verdict"] == "agree (one step offset)")
	enc = [r["index"] for r in index_rows if r["verdict"] == "original-only"
	       and "encounter" in (r["observed"]["kinds"] if r.get("observed") else [])]
	comb_o = [r["index"] for r in index_rows if r.get("observed") and "combat" in r["observed"]["kinds"]
	          and r["verdict"] != "agree"]
	comb_d = [r["index"] for r in index_rows if r["verdict"] == "not-sent"
	          and "combat" in (r["design"].get("kinds") or [])]
	ret = [r["index"] for r in index_rows if r["verdict"] == "original-only"
	       and r.get("observed") and "message" in r["observed"]["kinds"] and "area" in r["observed"]["kinds"]]
	out = [
		{"id": "D1", "summary": "value-128 message hooks fire where the original shows nothing (per-cell text not reproduced)",
		 "indices": d128, "supports": "six design-only message cells: no text in the continuous run",
		 "limit": "not established whether a one-time or flag-gated text exists on these cells"},
		{"id": "D2", "summary": "passage fires one step early (route flag D1)",
		 "indices": pairs1, "supports": "design passage at index 44, original transfer at index 45",
		 "limit": "one walk; the transfer is the step off the map in the original"},
		{"id": "D3", "summary": "the design has no random encounters",
		 "indices": enc, "supports": "original encounter menus at indices 4 and 57, no design counterpart",
		 "limit": "trigger, odds and monster lists not established"},
		{"id": "D4", "summary": "orc combat position: the original opens combat at the dismissal on (13,1), the design's combat is at (11,0)",
		 "indices": sorted(set(comb_o + comb_d)), "supports": "original combat at index 83; design combat at index 91 (not reached)",
		 "limit": "one fight; the design's combat is not run"},
		{"id": "D5", "summary": "re-entry text on the return to area 10 is not written by the design",
		 "indices": ret, "supports": "original shows the slums text on the transfer back at index 48",
		 "limit": "one transfer; the route lists this text as not converted"},
	]
	return out


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def _is_within(child: Path, parent: Path) -> bool:
	try:
		child.resolve().relative_to(parent.resolve())
		return True
	except ValueError:
		return False


def check_out(out: Path, install: Optional[Path]) -> None:
	if not any(p.name.lower() == "data" for p in out.resolve().parents):
		raise PorRouteCompareError("output %s must be under a folder named data" % out)
	if install is not None and _is_within(out, install):
		raise PorRouteCompareError("output %s is inside the game install %s; refused" % (out, install))


def render_md(doc: Dict[str, Any]) -> str:
	L: List[str] = []
	L.append("# Pool of Radiance route A: original vs design, per key (generated)")
	L.append("")
	L.append("Status: OBSERVATION-VS-DESIGN COMPARISON, original side only. `playable: false`. "
	         "The design is read from the route file, not run.")
	L.append("")
	L.append("Route `%s`: %d keys. Records: %d lines (%d indices sent, %d not sent)."
	         % (doc["route"]["id"], doc["route"]["keys"], doc["records"]["lines"],
	            doc["summary"]["indexes"] - doc["summary"]["verdicts"]["not-sent"],
	            doc["summary"]["verdicts"]["not-sent"]))
	L.append("")
	L.append("## Verdicts (per index)")
	L.append("")
	L.append("| verdict | count |")
	L.append("| --- | ---: |")
	for v in VERDICTS:
		L.append("| %s | %d |" % (v, doc["summary"]["verdicts"][v]))
	L.append("")
	L.append("## Per cell plane-2 value (sent indices)")
	L.append("")
	L.append("| plane 2 | verdicts |")
	L.append("| ---: | --- |")
	for k, c in doc["summary"]["by_plane2"].items():
		L.append("| %s | %s |" % (k, ", ".join("%s %d" % (v, n) for v, n in c.items())))
	L.append("")
	pos = doc["summary"]["position"]
	L.append("## Position (per record line)")
	L.append("")
	L.append("%d record lines: %d match, %d mismatch, %d with no expectation."
	         % (pos["records"], pos["match"], pos["mismatch"], pos["no_expectation"]))
	L.append("")
	L.append("## Validation of the classifier (viewed facts, not classifier input)")
	L.append("")
	v = doc["validation"]
	L.append("%d of %d checks agree." % (v["agree"], v["total"]))
	L.append("")
	L.append("| index | field | viewed | classified | agree |")
	L.append("| ---: | --- | --- | --- | --- |")
	for c in v["checks"]:
		L.append("| %s | %s | %s | %s | %s |" % (c["index"], c["field"], c["viewed"], c["classified"],
		                                         "yes" if c["agree"] else "no"))
	L.append("")
	L.append("## Design defects the data supports")
	L.append("")
	for d in doc["defects"]:
		idx = ", ".join(str(i) for i in d["indices"]) or "none"
		L.append("- **%s** %s. Indices: %s. %s. Limit: %s." % (d["id"], d["summary"], idx, d["supports"], d["limit"]))
	L.append("")
	L.append("## Index table")
	L.append("")
	L.append("| index | seg | key (PoR) | key (design) | plane 2 | verdict | notes |")
	L.append("| ---: | --- | --- | --- | ---: | --- | --- |")
	for r in doc["indexes"]:
		L.append("| %d | %s | %s | %s | %s | %s | %s |" % (
			r["index"], r["segment"], r["key_por"], r["key_design"] or "-",
			r.get("cell_plane2", "-") if r["verdict"] != "not-sent" else "-",
			r["verdict"], "; ".join(r["notes"]).replace("|", "/")))
	L.append("")
	L.append("## Shots")
	L.append("")
	L.append("| shot | view | bar | pane | class |")
	L.append("| --- | --- | --- | --- | --- |")
	for s in doc["shots"]:
		L.append("| %s | %s | %s | %s | %s |" % (s["shot"], s["view"], s["bar"], s["pane"], s["class"]))
	L.append("")
	return "\n".join(L)


def build(route_path: Path, route_id: str, records_path: Path, shots: Path) -> Dict[str, Any]:
	if not shots.is_dir():
		raise PorRouteCompareError("missing input: shots folder not found: %s" % shots)
	route = load_route(route_path, route_id)
	rows = load_records(records_path)
	for r in rows:
		if r["index"] >= route["total"]:
			raise PorRouteCompareError("records index %d is beyond the route's %d keys" % (r["index"], route["total"]))
		if not shot_file(shots, r["shot"]).is_file():
			raise PorRouteCompareError("missing shot: %s (index %d)" % (r["shot"], r["index"]))
	observations, cache = observe(rows, shots)
	index_rows, position_rows = compute_verdicts(route, rows, observations)
	summary = summarise(index_rows, position_rows)
	shot_rows = []
	for name in sorted(cache):
		c = cache[name]
		roles = sorted(set(str(r["index"]) for r in rows if r["shot"] + ".png" == name or r["shot"] == name))
		shot_rows.append({"shot": name, "view": c["view"], "bar": c["bar"], "pane": c["pane"],
		                  "class": c["class"], "pane_text_pixels": c["pane_text_pixels"],
		                  "grey_share": c["grey_share"], "indices": roles})
	lines = []
	for r in rows:
		lines.append({"line": r["line"], "index": r["index"], "key": r["key"], "segment": r["segment"],
		              "shot": r["shot"], "map": r["map"], "pos": r["pos"], "cell_plane2": r["cell_plane2"],
		              "match_recorded": r["match"]})
	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "playable": PLAYABLE,
		"status": "original-vs-design comparison; the design is not run",
		"inputs": {"route": {"name": route_path.name, "sha256": sha256_file(route_path)},
		           "records": {"name": records_path.name, "sha256": sha256_file(records_path),
		                       "lines": len(rows)},
		           "shots": {"name": shots.name, "files": sum(1 for p in shots.iterdir() if p.suffix == ".png")}},
		"route": {"id": route["id"], "keys": route["total"],
		          "segments": [{"id": s["id"], "keys_por": len(s["keys_por"]), "keys_design": len(s["keys_design"])}
		                       for s in route["segments"]]},
		"records": {"lines": len(rows), "lines_list": lines},
		"thresholds": {"COMBAT_GREY_MIN": COMBAT_GREY_MIN, "MAP_GREY_MAX": MAP_GREY_MAX,
		               "MSG_TEXT_MIN": MSG_TEXT_MIN, "MAP_BAR_RIGHT_MIN": MAP_BAR_RIGHT_MIN,
		               "AREA_OF_GEO": {str(k): v for k, v in AREA_OF_GEO.items()},
		               "ARRIVAL_TEXT_DEST": sorted(ARRIVAL_TEXT_DEST)},
		"shots": shot_rows,
		"indexes": index_rows,
		"positions": position_rows,
		"summary": summary,
		"validation": validate(observations),
		"defects": defects(index_rows),
	}
	return doc


def write_outputs(doc: Dict[str, Any], out: Path) -> None:
	out.mkdir(parents=True, exist_ok=True)
	(out / JSON_NAME).write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n", encoding="utf-8")
	(out / MD_NAME).write_text(render_md(doc), encoding="utf-8")


def main(argv: Optional[List[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Original-vs-design comparison per key (observation only).")
	ap.add_argument("--route", type=Path, default=DEFAULT_ROUTE)
	ap.add_argument("--route-id", default="A")
	ap.add_argument("--records", type=Path, default=DEFAULT_RECORDS)
	ap.add_argument("--shots", type=Path, default=DEFAULT_SHOTS)
	ap.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT)
	ap.add_argument("--install", type=Path, default=None, help="game install; the output may not be inside it")
	args = ap.parse_args(argv)
	try:
		check_out(args.out, args.install)
		doc = build(args.route, args.route_id, args.records, args.shots)
		write_outputs(doc, args.out)
	except PorRouteCompareError as exc:
		print("refused: %s" % exc, file=sys.stderr)
		return 2
	s = doc["summary"]
	print("indexes %d; verdicts %s" % (s["indexes"], s["verdicts"]))
	print("validation %d of %d agree" % (doc["validation"]["agree"], doc["validation"]["total"]))
	print("wrote %s and %s" % (args.out / JSON_NAME, args.out / MD_NAME))
	return 0


if __name__ == "__main__":
	sys.exit(main())
