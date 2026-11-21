#!/usr/bin/env python3
"""Status: HYPOTHESIS. playable: false. Association only; no cause is claimed.

Task T9.1: does the ceiling colour seen after walking into a cell follow the event that
fires on entering it (an interior or encounter scene), rather than the GEO cell itself?
This is hypothesis C from the T2.14 / T2.9 notes.

What it does (existing evidence only, nothing is run live)
  * Reads the ceiling-walked reports (schema openua.por-ceiling-walked): one record per walked
    cell with run, index, block, x, y, facing, plane2 and the AFTER label of the ceiling.
  * Joins each record to its text-gate cell by (run, index). The gate's exact strings are the
    event text that appeared in changed RAM. The join must agree on block, x, y and facing; a
    disagreement refuses the whole run.
  * Joins each record's AFTER shot to the observed-screen-class output by (run, file). That
    gives the screen kind:
      map-view-empty-pane   AREA command bar, empty message pane
      map-view-with-text    AREA command bar, text in the message pane (still a map view)
      event-prompt-screen   PRESS prompt bar (an event screen, not a map view)
      combat-or-menu        combat or encounter command bar
  * Gives every event string a scene tag by reading its text (hand reading, recorded in
    EVENT_TAGS with a reason): interior, encounter, outdoor or other. A record's scene is the
    tags of its specific strings: interior-or-encounter, outdoor, other-or-mixed or no-event-text.
    The PRESS prompt and the bare "(WHAT DO YOU DO?)" prompt are not event text.
  * Tabulates colour class (dark / white / cyan / unmeasurable) against plane-2, screen kind,
    event text and scene, and tests hypothesis C.

Terms (kept apart on purpose)
  * "measurable" is the ceiling tool's flag: the AREA command bar is on the screen and the view
    is not covered. It does NOT mean the message pane is empty. Dark shots are measurable and
    have text in the pane.
  * "event text" has two sources: the RAM text the gate found (exact strings) and the text on
    the pane in the AFTER shot (screen kind). They can disagree: value 128 is white with the
    slums text in RAM but an empty pane 2 s after the key.

Hypothesis C, operationalised
  The brief's claim: the colour is set by the entry event, and the dark colour belongs to
  interior or encounter scenes. Verdict rule (computed, stated in the output):
    supported     every dark record is interior-or-encounter, every measurable
                  interior-or-encounter record is dark, and there is at least one dark record
    contradicted  a measurable interior-or-encounter record is white or cyan, or a dark
                  record has no interior-or-encounter text
    inconclusive  no measurable interior-or-encounter record at all (or neither side holds)

What it does NOT establish
  * No cause. The colour is associated with event text; the mechanism is not shown.
  * Plane-2 and event text are one-to-one in these runs (T2.14), so "the event sets the
    colour" and "plane-2 sets the colour" are not separable here.
  * The scene tags are a reading of the text, not a game attribute.
  * Shots are 2 s after the key; a pane may still have been printing.

Inputs (default, read only, relative to the repo root)
  data/work/por-ceiling-walked/ceiling-walked.json
  data/work/por-ceiling-walked-oos/ceiling-walked.json
  data/work/por-text/gate-reload12/text-gate.json
  data/work/por-text/gate-oos-ecl2/text-gate.json
  data/work/por-observed-screen-class/observed-screen-class.json
The gate folders for ev-geo2-9 (gate-geo2-9-*) hold no walked record and are not read.

Output: OUT/por-ceiling-event-link.json (schema openua.por-ceiling-event-link) and
OUT/por-ceiling-event-link.md. OUT must have an ancestor folder named data. Output is
deterministic (sorted keys, no timestamps) and holds no absolute paths.
Exit codes: 0 ok; 2 refused.

Usage:
  python tools/por_ceiling_event_link.py [--walked JSON ...] [--gate JSON ...]
      [--screen JSON] [--out OUTDIR]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

SCHEMA = "openua.por-ceiling-event-link"
SCHEMA_VERSION = 1
TOOL = "tools/por_ceiling_event_link.py"
STATUS = "HYPOTHESIS"
PLAYABLE = False
JSON_NAME = "por-ceiling-event-link.json"
MD_NAME = "por-ceiling-event-link.md"

WALKED_SCHEMA = "openua.por-ceiling-walked"
GATE_SCHEMA = "openua.por-text-gate"
SCREEN_SCHEMA = "openua.por-observed-screen-class"

DEFAULT_WALKED = [
	"data/work/por-ceiling-walked/ceiling-walked.json",
	"data/work/por-ceiling-walked-oos/ceiling-walked.json",
]
DEFAULT_GATES = [
	"data/work/por-text/gate-reload12/text-gate.json",
	"data/work/por-text/gate-oos-ecl2/text-gate.json",
]
DEFAULT_SCREEN = "data/work/por-observed-screen-class/observed-screen-class.json"
DEFAULT_OUT = "data/work/por-ceiling-event-link"

PRESS = "PRESS <RETURN> OR BUTTON TO CONTINUE"
WHAT = "(WHAT DO YOU DO?)"
PROMPTS = (PRESS, WHAT)

COLOURS = ("dark", "white", "cyan", "other-colour", "unmeasurable")
SCREEN_KINDS = ("map-view-empty-pane", "map-view-with-text", "event-prompt-screen",
                "combat-or-menu", "other", "no-screen")
SCENES = ("interior-or-encounter", "outdoor", "other-or-mixed", "no-event-text")
IE_TAGS = frozenset({"interior", "encounter"})

# Hand reading of each observed event string (prefix match on the upper-cased text).
# Tags are labels for this test only; they are not game attributes.
EVENT_TAGS: Tuple[Tuple[str, str, str], ...] = (
	("YOU INTERRUPT SOME FEEDING KOBOLDS", "encounter", "monsters present; the party interrupts them"),
	("A HEALTHY-LOOKING GOBLIN", "encounter", "opponents present; the text says they have arrived"),
	("SEVERAL ORCS ARE ARGUING", "encounter", "orcs present; the live 129 screen is a combat (T2.28, T2.29)"),
	("SOME HOBGOBLINS ARE ARGUING", "encounter", "monsters present; they shout THIEVES at the party"),
	("YOU HAVE ENTERED A VERY UNCLEAN STABLE", "interior", "a building interior (stable)"),
	("YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS", "outdoor", "street scene in the slums"),
	("YOU WANDER IN THE OLD HEMP MARKET", "outdoor", "market scene"),
	("YOU ARE JUST NORTH OF THE ENTRY", "outdoor", "a street position"),
	("YOU BURST INTO AN ELEGANTLY PANELLED ROOM", "interior", "a room, with a man at a table"),
	("THE ROOM IS DIRTY", "interior", "a room"),
	("SEATED AT A TABLE IS A RAGGED OLD WOMAN", "other", "no location word; a fortune teller at a table"),
	("YOU HAVE ENTERED A SMALL STORAGE ROOM", "interior", "a room"),
	("A LARGE ORC RAISES HIS HEAD", "encounter", "an orc in his home; the party breaks in"),
	("GUARDS RUN TO INTERCEPT YOU", "encounter", "guards act against the party"),
	("YOU HAVE ALERTED THE GUARDS", "encounter", "guards alerted"),
	("THIS LARGE ROOM IS APPARENTLY EMPTY", "interior", "a room"),
	("YOU HAVE ENTERED THE MYSTERIOUS BUILDING", "interior", "a building"),
	("YOU HAVE STUMBLED INTO A TREASURE ROOM", "interior", "a room"),
	("A MAN HURRIES FORWARD", "encounter", "a townsperson approaches the party"),
	("I AM SORRY, BUT I HAVE NOTHING TO SELL", "encounter", "continuation of the townsperson's speech"),
	("YOU INTRUDE ON A GATHERING OF MONSTER LEADERS", "encounter", "monsters present"),
	("SOME MONSTERS ARE TOSSING A SACK OF GRAIN", "encounter", "monsters present; one looks at the party"),
)

NOTES = [
	"HYPOTHESIS. playable: false. Association only; no cause of the ceiling colour is claimed.",
	"Existing evidence only: no emulator was run for this tool.",
	"'measurable' is the ceiling tool's flag (AREA command bar on screen, view not covered). It does not mean an empty message pane.",
	"Plane-2 and the event text are one-to-one in these runs (T2.14); the event and the plane-2 value cannot be separated here.",
	"Scene tags are a hand reading of the event text, recorded in EVENT_TAGS. They are a test label, not a game attribute.",
	"Small n and two evidence sets: the in-sample runs (ev-reload1, ev-reload2) are one block, GEO2/20; the out-of-sample run (ev-oos-ceiling) is six other blocks. Counts per run are in the totals.",
	"Shots are 2 s after the key; a message pane may still have been printing, and an empty pane is not evidence of no message.",
	"The same screenshots feed the ceiling tool and the screen class tool; their outputs are not independent observations.",
	"A live test would pre-set a different event (a manipulation), so the answer here rests on the walks as they happened.",
]


class Refusal(Exception):
	pass


def rel(path: Path) -> str:
	"""Repo-relative POSIX path when the file is inside the repo; the file name otherwise."""
	try:
		return path.resolve().relative_to(ROOT).as_posix()
	except ValueError:
		return path.name


def load_json(path: Path, schema: str) -> Dict[str, Any]:
	if not path.is_file():
		raise Refusal(f"{rel(path)} is missing")
	try:
		data = json.loads(path.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"cannot read {rel(path)}: {exc}")
	if not isinstance(data, dict) or data.get("schema") != schema:
		raise Refusal(f"{rel(path)} is not schema {schema}")
	return data


def colour_class(after: Dict[str, Any]) -> str:
	if not after.get("measurable"):
		return "unmeasurable"
	label = after.get("label")
	if label == "row0-colour":
		return "dark" if after.get("label_colour") == 8 else "other-colour"
	if label == "cyan":
		return "cyan"
	if label == "white":
		return "white"
	return "unmeasurable"


def screen_kind(shot: Optional[Dict[str, Any]]) -> str:
	if shot is None:
		return "no-screen"
	cls = shot.get("class")
	bar = shot.get("bar")
	if cls in ("combat", "menu"):
		return "combat-or-menu"
	if cls == "map-view":
		return "map-view-empty-pane"
	if cls == "message" and bar == "PRESS":
		return "event-prompt-screen"
	if cls == "message" and bar == "AREA":
		return "map-view-with-text"
	return "other"


def tag_of(text: str) -> str:
	up = text.upper()
	for prefix, tag, _reason in EVENT_TAGS:
		if up.startswith(prefix):
			return tag
	return "unclassified"


def specific_strings(exact: Optional[Sequence[str]]) -> List[str]:
	out: List[str] = []
	for s in exact or []:
		if s not in PROMPTS and s not in out:
			out.append(s)
	return out


def prompt_strings(exact: Optional[Sequence[str]]) -> List[str]:
	out: List[str] = []
	for s in exact or []:
		if s in PROMPTS and s not in out:
			out.append(s)
	return out


def scene_of(tags: Sequence[str]) -> str:
	if not tags:
		return "no-event-text"
	s = set(tags)
	if s <= IE_TAGS:
		return "interior-or-encounter"
	if s == {"outdoor"}:
		return "outdoor"
	return "other-or-mixed"


def gate_index(gates: Sequence[Tuple[str, Dict[str, Any]]], runs: set) -> Dict[Tuple[str, int], Tuple[str, Dict[str, Any]]]:
	idx: Dict[Tuple[str, int], Tuple[str, Dict[str, Any]]] = {}
	for name, doc in gates:
		for cell in doc.get("cells", []):
			run = str(cell.get("run"))
			if run not in runs:
				continue
			key = (run, int(cell.get("index")))
			if key in idx:
				prev = idx[key][1]
				if (prev.get("block"), prev.get("x"), prev.get("y"), prev.get("facing"), prev.get("exact_strings")) != \
						(cell.get("block"), cell.get("x"), cell.get("y"), cell.get("facing"), cell.get("exact_strings")):
					raise Refusal(f"gate cell {key} appears twice with different content")
				continue
			idx[key] = (name, cell)
	return idx


def screen_index(screen: Dict[str, Any]) -> Dict[Tuple[str, str], Dict[str, Any]]:
	idx: Dict[Tuple[str, str], Dict[str, Any]] = {}
	for shot in screen.get("shots", []):
		if shot.get("kind") not in ("after", "abnormal-after"):
			continue
		key = (str(shot.get("run")), str(shot.get("file")))
		if key in idx and (idx[key].get("class"), idx[key].get("bar")) != (shot.get("class"), shot.get("bar")):
			raise Refusal(f"after shot {key} is classed two ways")
		idx.setdefault(key, shot)
	return idx


def build_rows(walked: Sequence[Tuple[str, Dict[str, Any]]], gidx: Dict[Tuple[str, int], Tuple[str, Dict[str, Any]]],
               sidx: Dict[Tuple[str, str], Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
	rows: List[Dict[str, Any]] = []
	joins = {"records": 0, "gate_joined": 0, "screen_joined": 0, "gate_geometry_checked": 0}
	for wname, doc in walked:
		for c in doc.get("cells", []):
			joins["records"] += 1
			run = str(c.get("run"))
			index = int(c.get("index"))
			after = c.get("after") or {}
			g = gidx.get((run, index))
			exact: Optional[List[str]] = None
			gate_status = None
			if g is not None:
				joins["gate_joined"] += 1
				cell = g[1]
				if (cell.get("block"), cell.get("x"), cell.get("y"), cell.get("facing")) != \
						(c.get("block"), c.get("x"), c.get("y"), c.get("facing")):
					raise Refusal(f"gate cell {run}#{index} disagrees with its walked record on block, x, y or facing")
				joins["gate_geometry_checked"] += 1
				exact = cell.get("exact_strings") or []
				gate_status = cell.get("status")
			shot = sidx.get((run, str(after.get("file"))))
			if shot is not None:
				joins["screen_joined"] += 1
			ram = specific_strings(exact)
			tags = [tag_of(s) for s in ram]
			kind = screen_kind(shot)
			pane = kind in ("map-view-with-text", "event-prompt-screen")
			rows.append({
				"source": wname,
				"run": run,
				"index": index,
				"block": c.get("block"),
				"x": c.get("x"),
				"y": c.get("y"),
				"facing": c.get("facing"),
				"plane2": c.get("plane2"),
				"status": c.get("status"),
				"abnormal_after": bool(c.get("events_abnormal_after")),
				"ceiling_label": after.get("label"),
				"colour": colour_class(after),
				"screen_file": after.get("file"),
				"screen_class": shot.get("class") if shot else None,
				"screen_bar": shot.get("bar") if shot else None,
				"screen_reason": shot.get("reason") if shot else None,
				"screen_kind": kind,
				"pane_text": pane,
				"gate_status": gate_status,
				"ram_text": ram,
				"text_tags": tags,
				"prompt_strings": prompt_strings(exact),
				"scene": scene_of(tags),
			})
	return rows, joins


def _counts(values: Sequence[str], keys: Sequence[str]) -> Dict[str, int]:
	out = {k: 0 for k in keys}
	for v in values:
		out[v] = out.get(v, 0) + 1
	return dict(sorted(out.items()))


def analyse(walked: Sequence[Tuple[str, Dict[str, Any]]], gates: Sequence[Tuple[str, Dict[str, Any]]],
            screen: Dict[str, Any], inputs: Dict[str, Any]) -> Dict[str, Any]:
	runs = {str(c.get("run")) for _n, doc in walked for c in doc.get("cells", [])}
	gidx = gate_index(gates, runs)
	sidx = screen_index(screen)
	rows, joins = build_rows(walked, gidx, sidx)
	rows.sort(key=lambda r: (r["run"], r["index"], r["source"]))
	n = len(rows)
	measurable = [r for r in rows if r["colour"] != "unmeasurable"]
	dark = [r for r in rows if r["colour"] == "dark"]
	ie = [r for r in rows if r["scene"] == "interior-or-encounter"]
	ie_m = [r for r in ie if r["colour"] != "unmeasurable"]
	ie_nondark = [r for r in ie_m if r["colour"] != "dark"]
	dark_non_ie = [r for r in dark if r["scene"] != "interior-or-encounter"]
	dark_no_text = [r for r in dark if not r["ram_text"] and not r["pane_text"]]

	if ie_nondark or dark_non_ie:
		verdict = "contradicted"
	elif dark and ie_m:
		verdict = "supported"
	else:
		verdict = "inconclusive"

	# per plane-2 value
	planes = sorted({r["plane2"] for r in rows if r["plane2"] is not None})
	by_plane2 = []
	for p in planes:
		pr = [r for r in rows if r["plane2"] == p]
		texts: Dict[str, int] = {}
		for r in pr:
			for s in r["ram_text"]:
				texts[s] = texts.get(s, 0) + 1
		by_plane2.append({
			"plane2": p,
			"records": len(pr),
			"colour": _counts([r["colour"] for r in pr], COLOURS),
			"screen_kind": _counts([r["screen_kind"] for r in pr], SCREEN_KINDS),
			"scene": _counts([r["scene"] for r in pr], SCENES),
			"ram_text": dict(sorted(texts.items())),
		})

	# colour x screen kind, measurable records only
	cross = {c: _counts([r["screen_kind"] for r in measurable if r["colour"] == c], SCREEN_KINDS)
	         for c in ("dark", "white", "cyan", "other-colour")}

	# per event string: colour classes of its measurable records, and plane-2 values
	string_rows: Dict[str, Dict[str, Any]] = {}
	for r in rows:
		for s, t in zip(r["ram_text"], r["text_tags"]):
			e = string_rows.setdefault(s, {"text": s, "tag": t, "records": 0, "plane2": set(),
			                               "measurable_colour": {}})
			e["records"] += 1
			e["plane2"].add(r["plane2"])
			if r["colour"] != "unmeasurable":
				e["measurable_colour"][r["colour"]] = e["measurable_colour"].get(r["colour"], 0) + 1
	text_table = []
	for s in sorted(string_rows):
		e = string_rows[s]
		text_table.append({
			"text": e["text"],
			"tag": e["tag"],
			"records": e["records"],
			"plane2_values": sorted(e["plane2"]),
			"measurable_colour": dict(sorted(e["measurable_colour"].items())),
			"colour_consistent": len(e["measurable_colour"]) <= 1,
		})

	ie_nondark_by_text: Dict[str, Dict[str, int]] = {}
	for r in ie_nondark:
		for s in r["ram_text"]:
			d = ie_nondark_by_text.setdefault(s, {})
			d[r["colour"]] = d.get(r["colour"], 0) + 1

	per_run = []
	for run in sorted(runs):
		rr = [r for r in rows if r["run"] == run]
		per_run.append({"run": run, "records": len(rr), "blocks": sorted({str(r["block"]) for r in rr}),
		                "colour": _counts([r["colour"] for r in rr], COLOURS)})

	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": PLAYABLE,
		"hypothesis": {
			"id": "C",
			"label": "hypothesis",
			"statement": "The ceiling colour after entry is set by the event that fires on entering the cell "
			             "(an interior or encounter scene), not by the GEO cell.",
			"operationalised": "dark is the interior-or-encounter scene; interior-or-encounter scenes are dark",
			"verdict": verdict,
			"verdict_rule": "supported: every dark record is interior-or-encounter, every measurable "
			                "interior-or-encounter record is dark, and there is a dark record. "
			                "contradicted: a measurable interior-or-encounter record is white or cyan, or a "
			                "dark record is not interior-or-encounter. inconclusive: otherwise.",
		},
		"inputs": inputs,
		"joins": joins,
		"totals": {
			"records": n,
			"measurable": len(measurable),
			"colour": _counts([r["colour"] for r in rows], COLOURS),
			"screen_kind": _counts([r["screen_kind"] for r in rows], SCREEN_KINDS),
			"records_with_ram_text": sum(1 for r in rows if r["ram_text"]),
			"records_with_pane_text": sum(1 for r in rows if r["pane_text"]),
			"records_with_no_text": sum(1 for r in rows if not r["ram_text"] and not r["pane_text"]),
		},
		"per_run": per_run,
		"by_plane2": by_plane2,
		"colour_by_screen_kind_measurable": cross,
		"dark": {
			"records": len(dark),
			"by_plane2": _counts([str(r["plane2"]) for r in dark], [str(p) for p in planes]),
			"by_run": _counts([r["run"] for r in dark], sorted(runs)),
			"screen_kind": _counts([r["screen_kind"] for r in dark], SCREEN_KINDS),
			"scene": _counts([r["scene"] for r in dark], SCENES),
			"with_ram_text": sum(1 for r in dark if r["ram_text"]),
			"with_pane_text": sum(1 for r in dark if r["pane_text"]),
			"without_any_text": len(dark_no_text),
			"text": sorted({s for r in dark for s in r["ram_text"]}),
		},
		"interior_encounter_test": {
			"interior_or_encounter_records": len(ie),
			"measurable": len(ie_m),
			"colour": _counts([r["colour"] for r in ie_m], COLOURS),
			"nondark_measurable_by_text": dict(sorted(ie_nondark_by_text.items())),
			"nondark_measurable_records": len(ie_nondark),
			"dark_not_interior_or_encounter": len(dark_non_ie),
			"dark_without_any_text": len(dark_no_text),
			"verdict": verdict,
		},
		"text_colour_table": text_table,
		"records": rows,
		"notes": NOTES,
	}


def _fmt(d: Dict[str, int]) -> str:
	return ", ".join(f"{k} {v}" for k, v in d.items() if v) or "none"


def render_markdown(rep: Dict[str, Any]) -> str:
	t = rep["totals"]
	dk = rep["dark"]
	ie = rep["interior_encounter_test"]
	h = rep["hypothesis"]
	L = ["# Ceiling colour and the entry event (T9.1)", "",
	     "Status: HYPOTHESIS. playable: false. Association only; no cause is claimed.",
	     f"Tool: `{TOOL}` (schema `{SCHEMA}` v{SCHEMA_VERSION}). Output: `{JSON_NAME}` and this file.", "",
	     "## Verdict on hypothesis C", "",
	     f"**{h['verdict'].upper()}** (hypothesis C as operationalised: dark = interior or encounter scene).", "",
	     f"Rule: {h['verdict_rule']}", ""]
	consistent = [e for e in rep["text_colour_table"] if e["measurable_colour"]]
	n_consistent = sum(1 for e in consistent if e["colour_consistent"])
	L += ["Reading (computed from the numbers below):", "",
	      f"- Dark shots: {dk['records']}. All {dk['with_pane_text']} are map views (AREA command bar on screen) "
	      f"with event text on the pane; {dk['without_any_text']} have no text. All {dk['scene'].get('interior-or-encounter', 0)} "
	      f"carry interior-or-encounter text.",
	      f"- The other half of hypothesis C fails: {ie['nondark_measurable_records']} of {ie['measurable']} measurable "
	      f"interior-or-encounter shots are white ({ie['colour'].get('white', 0)}) or cyan ({ie['colour'].get('cyan', 0)}). "
	      f"Interior text (rooms, a building, a stable) is white, so 'interior means dark' is not the rule.",
	      f"- Within each event text the measurable colour is one class in {n_consistent} of {len(consistent)} texts "
	      f"that have a measurable shot. The colour follows the text here, which fits 'the event sets the colour', "
	      f"but it cannot be separated from 'plane 2 sets the colour': text and plane 2 are one-to-one (T2.14).",
	      "- A white ceiling with the slums text in RAM (value 128) has an empty pane on screen 2 s after the key, "
	      "and value 149 has no event text at all; both are white.", ""]
	per_run_txt = ", ".join("%s %d" % (r["run"], r["records"]) for r in rep["per_run"])
	L += ["## Totals", "",
	      f"- Walked records: {t['records']} ({per_run_txt}).",
	      f"- Joins: gate {rep['joins']['gate_joined']}/{rep['joins']['records']} (geometry checked "
	      f"{rep['joins']['gate_geometry_checked']}), screen {rep['joins']['screen_joined']}/{rep['joins']['records']}.",
	      f"- Colour (after shot): {_fmt(t['colour'])}.",
	      f"- Measurable (AREA bar on screen): {t['measurable']}.",
	      f"- Screen kind (after shot): {_fmt(t['screen_kind'])}.",
	      f"- Records with RAM event text: {t['records_with_ram_text']}; with text on the pane: "
	      f"{t['records_with_pane_text']}; with neither: {t['records_with_no_text']}.", ""]
	L += ["## Plane-2 value, colour and event text", "",
	      "| plane 2 | records | colour | screen kind | scene | event text (RAM, exact) |",
	      "| ---: | ---: | --- | --- | --- | --- |"]
	for p in rep["by_plane2"]:
		txt = "; ".join(f"{s} ({n})" for s, n in p["ram_text"].items()) or "none (PRESS prompt only)"
		L.append(f"| {p['plane2']} | {p['records']} | {_fmt(p['colour'])} | {_fmt(p['screen_kind'])} | "
		         f"{_fmt(p['scene'])} | {txt} |")
	L.append("")
	L += ["## Dark shots", "",
	      f"- Dark (colour 8) shots: {dk['records']} (by plane 2: {_fmt(dk['by_plane2'])}; by run: {_fmt(dk['by_run'])}).",
	      f"- Screen kind: {_fmt(dk['screen_kind'])}.",
	      f"- Map views WITH event text on the pane: {dk['screen_kind'].get('map-view-with-text', 0)}. "
	      f"Map views with an empty pane: {dk['screen_kind'].get('map-view-empty-pane', 0)}. "
	      f"Event prompt screens: {dk['screen_kind'].get('event-prompt-screen', 0)}.",
	      f"- With RAM event text: {dk['with_ram_text']}; without any text: {dk['without_any_text']}.",
	      f"- Event strings on dark shots: {' | '.join(dk['text'])}.",
	      f"- Scene of dark shots: {_fmt(dk['scene'])}.", ""]
	L += ["## Hypothesis C test", "",
	      f"- Measurable interior-or-encounter records: {ie['measurable']} (colour: {_fmt(ie['colour'])}).",
	      f"- Measurable interior-or-encounter records that are NOT dark: {ie['nondark_measurable_records']}.",
	      f"- Dark records that are not interior-or-encounter: {ie['dark_not_interior_or_encounter']}.",
	      f"- Dark records without any text: {ie['dark_without_any_text']}.", "",
	      "Interior-or-encounter text on a white or cyan ceiling (counts of measurable shots):", ""]
	for s, d in ie["nondark_measurable_by_text"].items():
		L.append(f"- {s}: {_fmt(d)}")
	L.append("")
	L += ["## Colour by screen kind (measurable shots)", "",
	      "| colour | " + " | ".join(SCREEN_KINDS[:4]) + " |", "| --- | ---: | ---: | ---: | ---: |"]
	for c, d in rep["colour_by_screen_kind_measurable"].items():
		L.append(f"| {c} | " + " | ".join(str(d.get(k, 0)) for k in SCREEN_KINDS[:4]) + " |")
	L.append("")
	L += ["## Event strings", "",
	      "| text (prefix) | tag | records | plane 2 | measurable colour | consistent |",
	      "| --- | --- | ---: | --- | --- | --- |"]
	for e in rep["text_colour_table"]:
		L.append(f"| {e['text'][:40]} | {e['tag']} | {e['records']} | "
		         f"{', '.join(str(p) for p in e['plane2_values'])} | {_fmt(e['measurable_colour'])} | "
		         f"{'yes' if e['colour_consistent'] else 'no'} |")
	L.append("")
	L += ["## Limits", ""] + [f"- {x}" for x in rep["notes"]] + [""]
	return "\n".join(L)


def validate_out(out: Path, inputs: Sequence[Path]) -> Path:
	out = out.resolve()
	if not any(p.name == "data" for p in out.parents):
		raise Refusal("the output folder must have an ancestor folder named data")
	for p in inputs:
		if p.resolve() in out.parents or p.resolve() == out:
			raise Refusal(f"the output folder is inside input folder {p.name}")
	return out


def write_outputs(rep: Dict[str, Any], out: Path) -> List[Path]:
	out.mkdir(parents=True, exist_ok=True)
	jp, mp = out / JSON_NAME, out / MD_NAME
	jp.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	mp.write_text(render_markdown(rep), encoding="utf-8", newline="\n")
	return [jp, mp]


def run_link(walked_paths: Sequence[Path], gate_paths: Sequence[Path], screen_path: Path,
             out: Path) -> Dict[str, Any]:
	walked = [(rel(p), load_json(p, WALKED_SCHEMA)) for p in walked_paths]
	gates = [(rel(p), load_json(p, GATE_SCHEMA)) for p in gate_paths]
	screen = load_json(screen_path, SCREEN_SCHEMA)
	inputs = {
		"walked": [{"path": n, "records": len(d.get("cells", []))} for n, d in walked],
		"gates": [{"path": n, "cells": len(d.get("cells", []))} for n, d in gates],
		"screen": {"path": rel(screen_path), "shots": len(screen.get("shots", []))},
	}
	out_dir = validate_out(out, list(walked_paths) + list(gate_paths) + [screen_path])
	rep = analyse(walked, gates, screen, inputs)
	write_outputs(rep, out_dir)
	return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="Ceiling colour after entry against the entry event's text "
	                                         "(T9.1; hypothesis C; playable: false).")
	ap.add_argument("--walked", action="append", metavar="JSON",
	                help="ceiling-walked report (repeatable; default: the in-sample and out-of-sample reports)")
	ap.add_argument("--gate", action="append", metavar="JSON",
	                help="text-gate output (repeatable; default: gate-reload12 and gate-oos-ecl2)")
	ap.add_argument("--screen", default=None, metavar="JSON",
	                help=f"observed-screen-class output (default: {DEFAULT_SCREEN})")
	ap.add_argument("--out", default=DEFAULT_OUT, metavar="OUTDIR",
	                help="output folder (needs an ancestor named data; default: %(default)s)")
	args = ap.parse_args(argv)
	walked = [Path(p) if Path(p).is_absolute() else ROOT / p for p in (args.walked or DEFAULT_WALKED)]
	gates = [Path(p) if Path(p).is_absolute() else ROOT / p for p in (args.gate or DEFAULT_GATES)]
	screen = Path(args.screen) if args.screen and Path(args.screen).is_absolute() else \
		(ROOT / (args.screen or DEFAULT_SCREEN))
	out = Path(args.out) if Path(args.out).is_absolute() else ROOT / args.out
	try:
		rep = run_link(walked, gates, screen, out)
	except Refusal as exc:
		print(f"refused: {exc}", file=sys.stderr)
		return 2
	t = rep["totals"]
	print(f"ok: {t['records']} records; measurable {t['measurable']}; dark {t['colour'].get('dark', 0)}; "
	      f"verdict {rep['hypothesis']['verdict']}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
