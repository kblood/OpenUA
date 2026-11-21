#!/usr/bin/env python3
"""Pool of Radiance module -> handoff pack for a machine that has OpenUA.

Status: HANDOFF-PACK BUILDER (one design). playable: false, tier_c: not-run.
This copies one generated design folder (from tools/por_to_frua.py) into a
self-contained folder with a manifest, a verification checklist, a README and
a results template. It does not run OpenUA, the 68k engine or any emulator,
and it never claims Tier C. Tier C (OpenUA loads the design and a scripted
route matches the original) can only be produced on another machine, by
someone following CHECKLIST.md. Nothing in the pack is a runtime result.

Tiers (docs/por-conversion-plan.md, "Definition of a working module")
  Tier A  structural: the generator's loader-equivalent checks on the bytes.
  Tier B  visual: host renderer vs original captures (not in this pack).
  Tier C  runtime: OpenUA loads the design and a scripted route matches the
          original. This pack only asks for it. The MANIFEST always says
          "tier_c": "not-run". There is no flag to change that.

Retail data
  The pack carries generated design files only (GAME001.DAT, GEO<NNN>.DAT and
  the two generator reports). Any file in the design folder that looks like
  retail data (*.DAX, *.OVR, *.EXE, *.SAV) is refused. Original screenshots
  named with --views are NOT copied: the MANIFEST and CHECKLIST list their
  names and sha256 only. The design derives from copyrighted originals and is
  for the user's own machine only.

Inputs
  --design DIR   the folder that holds NAME.DSN/, loss-report.md and
                 manifest-used.json (the tools/por_to_frua.py output folder).
  --out DIR      the pack folder. Must be new or empty, must lie inside a folder
                 named `data` (git-ignored), and must not contain, be inside or
                 equal the design folder.
  --views DIR    optional folder of original PNG captures (listed, not copied).
  --route FILE   optional JSON: {"cells": [{"x": 15, "y": 4, "facing": 6,
                 "note": "...", "view": "name.png"}]}. x and y are 0..15 in the
                 same convention as the manifest start; facing is 0, 2, 4 or 6
                 (N, E, S, W; docs/por-runtime-observations.md). "view" is
                 optional and must name a PNG in --views. Default route: the
                 start cell only.

Outputs (deterministic: no timestamps, no absolute paths)
  OUT/design/NAME.DSN/           byte copy of the design folder (sha256 verified)
  OUT/source/loss-report.md      copy of the generator's loss report
  OUT/source/manifest-used.json  copy of the generator's manifest
  OUT/CHECKLIST.md               numbered steps + verification table
  OUT/README.md                  one-screen guide and honesty rules
  OUT/results-template.json      schema openua.por-handoff-results v1
  OUT/MANIFEST.json              schema openua.por-handoff-pack v1 (written last)

  With --observed-events DIR (repeatable; tools/por_observed_events.py output,
  one folder per sharing mode; the mode comes from the sidecar, "shared" or
  "per-cell"). Nothing changes unless the flag is given.
  OUT/observed/MODE/design/NAME.DSN/   byte copy of the observed design (sha256 checked
                                       against the sidecar)
  OUT/observed/MODE/observed-events.json  copy of the sidecar
  OUT/observed/MODE/observed-events.md    copy of the tool's report
  OUT/observed/MODE/events-table.md       per-event table (value, string, cells, flags)
  OUT/observed/MODE/loss-report.md        counts and not-converted rows, from the sidecar
  OUT/CHECKLIST-TIER-C.md        Tier C checklist (docs/por-frua-event-hook.md) and the
                                 placement/orientation check (docs/por-frua-orientation.md)
  The results template gains one row per Tier C step, and MANIFEST.json gains an
  `observed_events` key. Both stay not-run; nothing here claims a check passed.

  Screen-class fields (por_observed_events --screen-class; read from each event's
  `screen_class` object, or a top-level `starts_combat_observed` / `menu_or_encounter_observed`).
  Shown only when the sidecar carries them, so a sidecar without them packs as before:
    events-table.md   `combat?` and `menu/encounter?` columns (yes, no, or unknown). The
                      columns are added per sharing mode, and only when at least one event of
                      that mode carries a field. Without the fields the table is unchanged.
    loss-report.md    a "verbatim from the sidecar" section with the screen loss-report lines,
                      only when the sidecar has a `screen_class` object.
    README.md         a "Screen flags" section, only when a mode carries the fields.
    CHECKLIST-TIER-C.md  one group 2 item per flagged event, with the expectation that a
                      flagged event's Tier C result is not a pass of the behaviour.

Exit codes
  0  pack written
  2  refusal: named error, nothing written
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from typing import Optional

SCHEMA = "openua.por-handoff-pack"
SCHEMA_VERSION = 1
RESULTS_SCHEMA = "openua.por-handoff-results"
RESULTS_SCHEMA_VERSION = 1
TOOL = "tools/por_handoff_pack.py"
TOOL_VERSION = 1
STATUS = "HANDOFF-PACK BUILDER (one design; playable: false, tier_c: not-run)"
TIER_C = "not-run"
PLAYABLE = False

LOSS_NAME = "loss-report.md"
USED_NAME = "manifest-used.json"
GAME_NAME = "GAME001.DAT"
GEO_RE = re.compile(r"^GEO\d+\.DAT$", re.IGNORECASE)
RETAIL_EXTS = (".dax", ".ovr", ".exe", ".sav")

# The generator's areas are 16x16 (loss report: "area size: 16x16").
AREA_SIZE = 16
# Facing codes as the repo writes them (docs/por-runtime-observations.md: N=0 E=2 S=4 W=6).
FACINGS = {0: "N", 2: "E", 4: "S", 6: "W"}
ROUTE_KEYS = {"x", "y", "facing", "note", "view"}

OBS_SCHEMA = "openua.por-observed-events"
OBS_SCHEMA_VERSION = 1
OBS_SIDECAR = "observed-events.json"
OBS_REPORT = "observed-events.md"
OBS_SHARINGS = ("shared", "per-cell")
OBS_EVENT_FIELDS = ("index", "value", "string", "text_id", "cells_hooked", "frua_cells",
	"por_cells", "label", "thin", "ok_walks")
SCREEN_COMBAT = "starts_combat_observed"
SCREEN_MENU = "menu_or_encounter_observed"
# The screen-class expectation, shared by the README section and the Tier C group 2 items.
SCREEN_NOTE = ("expect a combat/menu screen in the engine or original; the converted message is only the first "
	"screen; Tier C result for this event must not be read as a pass of the behaviour")
TIER_C_NAME = "CHECKLIST-TIER-C.md"
# Compass step for a forward move, per facing: (axis that changes, step). Orientation doc, section 1b:
# col is north-south (N -1, S +1), row is east-west (E +1, W -1).
FORWARD_STEP = {0: ("col", -1), 2: ("row", +1), 4: ("col", +1), 6: ("row", -1)}

TIER_A_RE = re.compile(r"^tier-a:[ \t]*(\S+)[ \t]*$", re.MULTILINE)
CHECK_RE = re.compile(r"^- (pass|fail) `([^`]+)`: (.*)$")
HEAD_RE = re.compile(r"^## (.+?)\s*$")
LOST_RE = re.compile(r"\bLOST\b")


class Refusal(Exception):
	"""An input or destination the pack will not be built from. Nothing is written."""


class PackError(RuntimeError):
	"""An internal verification failure while writing (for example, a copy mismatch)."""


def _sha256(path: Path) -> str:
	h = hashlib.sha256()
	with open(path, "rb") as f:
		for chunk in iter(lambda: f.read(1 << 20), b""):
			h.update(chunk)
	return h.hexdigest()


def _is_int(v) -> bool:
	return isinstance(v, int) and not isinstance(v, bool)


def _md(text: str) -> str:
	"""One line, no table-breaking pipes, for a Markdown table cell."""
	return " ".join(str(text).split()).replace("|", "\\|")


def find_dsn_folder(design: Path) -> Path:
	"""Return the single NAME.DSN folder, or refuse."""
	if not design.is_dir():
		raise Refusal(f"design folder is not a directory: {design}")
	dirs = sorted(p for p in design.iterdir() if p.is_dir() and p.name.upper().endswith(".DSN"))
	if not dirs:
		raise Refusal("design folder has no *.DSN subfolder")
	if len(dirs) > 1:
		raise Refusal("design folder has more than one *.DSN subfolder; a pack carries one design")
	dsn = dirs[0]
	names = [p.name.upper() for p in dsn.iterdir() if p.is_file()]
	if GAME_NAME not in names:
		raise Refusal(f"{dsn.name} has no {GAME_NAME}")
	if not any(GEO_RE.match(n) for n in names):
		raise Refusal(f"{dsn.name} has no GEO<NNN>.DAT")
	return dsn


def design_files(folder: Path) -> list:
	"""Every file under a folder, sorted. Refuses symlinks."""
	files = []
	for p in sorted(folder.rglob("*")):
		if p.is_symlink():
			raise Refusal(f"symlink in design folder: {p.relative_to(folder).as_posix()}")
		if p.is_file():
			files.append(p)
	return files


def check_retail(design: Path) -> None:
	"""Refuse any file in the design folder that looks like retail data."""
	hits = sorted(
		p.relative_to(design).as_posix()
		for p in design_files(design)
		if p.suffix.lower() in RETAIL_EXTS
	)
	if hits:
		shown = ", ".join(hits[:5]) + (" ..." if len(hits) > 5 else "")
		raise Refusal(f"retail-looking files in the design folder (the pack must not carry retail data): {shown}")


def check_out(out: Path, design: Path) -> None:
	o = out.resolve()
	d = design.resolve()
	if o == d or d in o.parents or o in d.parents:
		raise Refusal("OUTDIR must not equal, contain or lie inside the design folder")
	if not any(p.name.lower() == "data" for p in o.parents):
		raise Refusal("OUTDIR must lie inside a folder named `data` (git-ignored)")
	if o.exists():
		if not o.is_dir():
			raise Refusal("OUTDIR exists and is not a directory")
		if any(o.iterdir()):
			raise Refusal("OUTDIR exists and is not empty")


def parse_loss_report(text: str):
	"""Return (tier_a_verdict, tier_a_checks, known_losses) from the generator's report.

	known_losses are the non-empty lines, verbatim, from any section whose heading
	says `lost` or `Not converted`, plus any line in any section that contains the
	word LOST. Each entry records the heading it sits under.
	"""
	section = ""
	checks = []
	losses = []
	for raw in text.splitlines():
		line = raw.rstrip()
		m = HEAD_RE.match(line)
		if m:
			section = m.group(1)
			continue
		cm = CHECK_RE.match(line)
		if cm:
			checks.append({"name": cm.group(2), "result": cm.group(1), "detail": cm.group(3)})
		if not line.strip():
			continue
		low = section.lower()
		if "lost" in low or "not converted" in low or LOST_RE.search(line):
			losses.append({"section": section, "text": line})
	tm = TIER_A_RE.search(text)
	verdict = tm.group(1) if tm else None
	return verdict, checks, losses


def parse_start(used: dict) -> Optional[dict]:
	s = used.get("start")
	if s is None:
		return None
	if not isinstance(s, dict) or not all(_is_int(s.get(k)) for k in ("x", "y", "facing")):
		raise Refusal("manifest-used.json start is malformed")
	if not (0 <= s["x"] < AREA_SIZE and 0 <= s["y"] < AREA_SIZE) or s["facing"] not in FACINGS:
		raise Refusal("manifest-used.json start is outside the 16x16 area or has a bad facing")
	return {"x": s["x"], "y": s["y"], "facing": s["facing"]}


def default_cells(start: Optional[dict]) -> list:
	if start is None:
		raise Refusal("the design has no bound start cell; pass --route with the cells to check")
	return [{"x": start["x"], "y": start["y"], "facing": start["facing"],
		"note": "start cell, default route", "view": None}]


def load_route(route_file: Path, view_names: set) -> list:
	try:
		data = json.loads(Path(route_file).read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"route file unreadable: {exc}")
	if not isinstance(data, dict) or set(data) != {"cells"}:
		raise Refusal('route must be a JSON object with exactly the key "cells"')
	cells = data["cells"]
	if not isinstance(cells, list) or not cells:
		raise Refusal("route 'cells' must be a non-empty list")
	out = []
	for i, c in enumerate(cells, 1):
		if not isinstance(c, dict):
			raise Refusal(f"route cell {i} is not an object")
		extra = set(c) - ROUTE_KEYS
		if extra:
			raise Refusal(f"route cell {i} has unknown keys: {sorted(extra)}")
		for k in ("x", "y"):
			if not _is_int(c.get(k)) or not 0 <= c[k] < AREA_SIZE:
				raise Refusal(f"route cell {i}: {k} must be an integer 0..{AREA_SIZE - 1}")
		if not _is_int(c.get("facing")) or c["facing"] not in FACINGS:
			raise Refusal(f"route cell {i}: facing must be one of 0, 2, 4, 6")
		note = c.get("note", "")
		if not isinstance(note, str):
			raise Refusal(f"route cell {i}: note must be a string")
		view = c.get("view")
		if view is not None and view not in view_names:
			raise Refusal(f"route cell {i}: view {view!r} is not a PNG in --views")
		out.append({"x": c["x"], "y": c["y"], "facing": c["facing"], "note": note, "view": view})
	return out


def list_views(views_dir: Path) -> list:
	"""Names and sha256 of the original PNG captures. Nothing is copied."""
	if not views_dir.is_dir():
		raise Refusal(f"--views is not a directory: {views_dir}")
	pngs = sorted(p for p in views_dir.iterdir() if p.is_file() and p.suffix.lower() == ".png")
	return [{"name": p.name, "sha256": _sha256(p)} for p in pngs]


def _view_ref(view) -> str:
	return f"`{view}`" if view else "(not assigned: pick one from the Original screenshots table)"


def verification_rows(design_name: str, start, cells: list) -> list:
	"""(step, check, expected) for every verification step. Shared by the checklist and the results template."""
	rows = [("V1", "Load without error",
		f"`{design_name}` appears in the design picker and loads with no error message")]
	if start is None:
		rows.append(("V2", "Start cell and facing",
			"No start cell is bound in the manifest; record what OpenUA starts on"))
	else:
		rows.append(("V2", "Start cell and facing",
			f"x={start['x']}, y={start['y']}, facing {start['facing']} ({FACINGS[start['facing']]}), "
			"as MANIFEST.json `design.start`"))
	for i, c in enumerate(cells, 1):
		note = f" ({c['note']})" if c["note"] else ""
		rows.append((f"V{i + 2}",
			f"Route cell {i}: x={c['x']}, y={c['y']}, facing {c['facing']} ({FACINGS[c['facing']]}){note}. "
			f"Compare the OpenUA first-person view with the original screenshot {_view_ref(c['view'])}",
			"Same openings, doors and dead ends as the original. Wall texture is expected to DIFFER "
			"(art not emitted, option A; see Known losses)."))
	return rows


def build_checklist(name: str, start, cells: list, views: list, losses: list) -> str:
	lines = []
	lines.append(f"# Handoff checklist: {name}")
	lines.append("")
	lines.append("Status: HANDOFF CHECKLIST for a machine that has OpenUA. `playable: false`, `tier_c: not-run`.")
	lines.append("Nothing in this pack has been run in OpenUA. Tier C is what this checklist asks you to produce.")
	lines.append("")
	lines.append("## Steps")
	lines.append("")
	lines.append(f"1. Copy the folder `design/{name}.DSN` (both files) into the FRUA designs folder on the "
		"machine with OpenUA. The design picker enumerates `*.DSN` folders (docs/por-frua-target-mapping.md, "
		"section 1). The exact path is in your OpenUA docs; this pack does not state it.")
	lines.append("2. Check the copy: each file's sha256 must equal the value in MANIFEST.json `files`. If not, stop and report it.")
	lines.append("3. Start OpenUA as your OpenUA docs describe and select the design in the design picker. "
		"The launch and picker steps are not documented in this pack.")
	lines.append("4. Fill in the verification table below. Result is `pass`, `fail` or `not-run`. "
		"A `pass` or `fail` needs a measured difference.")
	lines.append("5. Fill in `results-template.json` from the table (one object per step) and send it back. Do not send retail files.")
	lines.append("")
	lines.append("Rule: the measured difference must be a number or a sentence describing a measurement. "
		"\"looks fine\" is not a result.")
	lines.append("")
	lines.append("## Verification steps")
	lines.append("")
	lines.append("Positions use the manifest's convention: x and y are the grid column and row, and facing is the repo's "
		"code (0=N, 2=E, 4=S, 6=W). The grid transpose is not validated (see What this does NOT prove).")
	lines.append("")
	lines.append("| Step | Check | Expected | Result (pass / fail / not-run) | Measured difference (number or sentence) |")
	lines.append("| --- | --- | --- | --- | --- |")
	for step, check, expected in verification_rows(name, start, cells):
		lines.append(f"| {step} | {_md(check)} | {_md(expected)} |  |  |")
	lines.append("")
	lines.append("## Original screenshots (not copied; names and sha256 only)")
	lines.append("")
	if views:
		lines.append("These captures come from the user's own run of the original game. They are listed here, not included in the pack.")
		lines.append("")
		lines.append("| Name | sha256 |")
		lines.append("| --- | --- |")
		for v in views:
			lines.append(f"| {_md(v['name'])} | {v['sha256']} |")
	else:
		lines.append("No `--views` folder was given when this pack was built. Compare against your own captures of the original, and record their names.")
	lines.append("")
	lines.append("## Known losses (verbatim from loss-report.md)")
	lines.append("")
	if losses:
		for entry in losses:
			lines.append(f"- [{entry['section']}] {entry['text'].strip()}")
	else:
		lines.append("None were listed by the generator's report. Treat that as unknown, not as none.")
	lines.append("")
	lines.append("## What this does NOT prove")
	lines.append("")
	lines.append("- Tier A only says the generator's checks passed on the written bytes. It does not say OpenUA loads the design.")
	lines.append("- No wall art is emitted (option A). Walls draw FRUA's stone and wood, so a texture mismatch is expected and is not a failure of this area.")
	lines.append("- Only the cells in the verification table are checked. Other cells, the whole area and other areas are not claimed.")
	lines.append("- The start cell and the grid transpose follow one fit that the generator says is not independently validated.")
	lines.append("- The area number is the PoR GEO number. That mapping is not established.")
	lines.append("- No events, text, monsters, items, music or transitions are converted. Party and economy values are writer defaults, not PoR values.")
	lines.append("- A pass here is one machine, one OpenUA build, and the cells listed. It is not a playable-module claim.")
	lines.append("")
	return "\n".join(lines)


def build_readme(name: str) -> str:
	return "\n".join([
		f"# Handoff pack: {name}",
		"",
		"Status: HANDOFF PACK. `playable: false`, `tier_c: not-run`. Nothing here has been run in OpenUA.",
		"",
		"## What this is",
		"",
		f"A generated FRUA design folder (`design/{name}.DSN`) for one Pool of Radiance area, with its generator reports,",
		"a checklist, and a results template. It holds no retail files. The design is derived from copyrighted",
		"originals and is for the user's own machine only. Do not redistribute it.",
		"",
		"## The three tiers",
		"",
		"- Tier A (structural): the generator's loader-equivalent checks on the written bytes. Reported in MANIFEST.json `tier_a`.",
		"- Tier B (visual): a host render compared with original captures. Not in this pack.",
		"- Tier C (runtime): OpenUA loads the design and a scripted route matches the original. This pack asks for it. It is NOT run.",
		"",
		"## Honesty rules",
		"",
		"- The status quo is Tier C not run. Do not write \"verified\" or \"playable\" from this pack.",
		"- Every result must carry a measured difference: a number or a sentence describing a measurement.",
		"- A missing check is `not-run`, never `pass`.",
		"- If something does not match, record `fail` with the measurement. Do not adjust the design to fit.",
		"",
		"## How to send results back",
		"",
		"1. Follow CHECKLIST.md on a machine with OpenUA.",
		"2. Fill in `results-template.json`: one object per checklist step, with `result` and `measured_difference`.",
		"3. Send that file with a short note about the OpenUA build you used. Do not send retail files or original game data.",
		"",
		"Files: CHECKLIST.md (steps), MANIFEST.json (size and sha256 of every file), results-template.json (schema",
		f"`{RESULTS_SCHEMA}` v{RESULTS_SCHEMA_VERSION}), source/ (the generator's reports).",
		"",
	])


def build_results_template(name: str, files: list, start, cells: list, tier_c: Optional[list] = None) -> dict:
	prefix = "design/"
	design_sha = {f["path"][len(prefix):]: f["sha256"] for f in files if f["path"].startswith(prefix)}
	results = [{"step": step, "check": check, "result": "not-run", "measured_difference": ""}
		for step, check, _expected in verification_rows(name, start, cells)]
	if tier_c:
		results += [{"step": step, "check": check, "result": "not-run", "measured_difference": ""}
			for step, _group, check, _expected in tier_c]
	return {
		"schema": RESULTS_SCHEMA,
		"schema_version": RESULTS_SCHEMA_VERSION,
		"design": name,
		"design_files_sha256": design_sha,
		"openua_build": "",
		"results": results,
	}


# ---- observed-text events (--observed-events) -------------------------------

def _check_event(e, i: int) -> None:
	if not isinstance(e, dict) or any(k not in e for k in OBS_EVENT_FIELDS):
		raise Refusal(f"observed-events event {i} is malformed")
	if e["label"] != "observed-only" or not isinstance(e["thin"], bool):
		raise Refusal(f"observed-events event {i} is not observed-only, or has no thin flag")
	if not isinstance(e["string"], str) or not all(_is_int(e[k]) for k in ("index", "value", "text_id", "cells_hooked")):
		raise Refusal(f"observed-events event {i} has a bad index, value, text id, count or string")
	for key in ("frua_cells", "por_cells"):
		if not isinstance(e[key], list) or len(e[key]) != e["cells_hooked"]:
			raise Refusal(f"observed-events event {i}: {key} does not match cells_hooked")


def load_observed(dirs: list, design_name: str, design_start) -> list:
	"""Validate each --observed-events folder. Returns them sorted by sharing mode. Reads only; refuses."""
	loaded = []
	for d in dirs:
		if not d.is_dir():
			raise Refusal(f"--observed-events is not a directory: {d}")
		for need in (OBS_SIDECAR, OBS_REPORT):
			if not (d / need).is_file():
				raise Refusal(f"observed-events folder has no {need}")
		check_retail(d)
		try:
			side = json.loads((d / OBS_SIDECAR).read_text(encoding="utf-8"))
		except (OSError, ValueError) as exc:
			raise Refusal(f"{OBS_SIDECAR} unreadable: {exc}")
		if not isinstance(side, dict) or side.get("schema") != OBS_SCHEMA or side.get("schema_version") != OBS_SCHEMA_VERSION:
			raise Refusal(f"{OBS_SIDECAR} is not a {OBS_SCHEMA} v{OBS_SCHEMA_VERSION} sidecar")
		if side.get("playable") is not False or side.get("hypothesis") is not True:
			raise Refusal(f"{OBS_SIDECAR} must be labelled hypothesis with playable: false")
		if side.get("tier_c") != TIER_C or side.get("runtime_loaded") is not False or side.get("engine_executed") is not False:
			raise Refusal(f"{OBS_SIDECAR} claims a runtime or Tier C result; the pack carries none")
		mode = side.get("sharing", "shared")
		if mode not in OBS_SHARINGS:
			raise Refusal(f"{OBS_SIDECAR} sharing must be one of: {', '.join(OBS_SHARINGS)}")
		dsn = find_dsn_folder(d)
		name = dsn.name[:-len(".DSN")]
		if name != design_name:
			raise Refusal(f"observed-events design {name} does not match --design {design_name}")
		side_files = (side.get("design") or {}).get("files")
		here = {p.relative_to(dsn).as_posix(): p for p in design_files(dsn)}
		if not isinstance(side_files, dict) or set(side_files) != set(here):
			raise Refusal(f"{OBS_SIDECAR} design files do not match the folder {dsn.name}")
		for rel, p in here.items():
			rec = side_files[rel]
			if not isinstance(rec, dict) or rec.get("bytes") != p.stat().st_size or rec.get("sha256") != _sha256(p):
				raise Refusal(f"{OBS_SIDECAR} sha256 does not match {dsn.name}/{rel}")
		events = side.get("events")
		if not isinstance(events, list) or not events:
			raise Refusal(f"{OBS_SIDECAR} has no events list")
		for i, e in enumerate(events):
			_check_event(e, i)
		not_converted = side.get("not_converted", [])
		if not isinstance(not_converted, list):
			raise Refusal(f"{OBS_SIDECAR} not_converted is not a list")
		# The observed design may bind no start (base_design.start null). If it binds one, it must be --design's.
		base_start = (side.get("base_design") or {}).get("start")
		if isinstance(base_start, (list, tuple)) and len(base_start) == 3:
			# por_observed_events writes [X, Y, F]; the --design manifest uses {x, y, facing}
			base_start = {"x": base_start[0], "y": base_start[1], "facing": base_start[2]}
		if base_start is not None and base_start != design_start:
			raise Refusal(f"{OBS_SIDECAR} base start {base_start} does not match the --design start {design_start}")
		loaded.append({"mode": mode, "dir": d, "dsn": dsn, "side": side, "events": events,
			"not_converted": not_converted, "base_start": base_start})
	modes = [x["mode"] for x in loaded]
	dup = sorted({m for m in modes if modes.count(m) > 1})
	if dup:
		raise Refusal(f"two --observed-events folders have the same sharing mode: {', '.join(dup)}")
	return sorted(loaded, key=lambda x: x["mode"])


def check_observed_apart(out: Path, loaded: list) -> None:
	o = out.resolve()
	for x in loaded:
		d = x["dir"].resolve()
		if o == d or d in o.parents or o in d.parents:
			raise Refusal("OUTDIR must not equal, contain or lie inside an --observed-events folder")


def _yes(flag: bool) -> str:
	return "yes" if flag else "no"


def _carries_screen(events: list) -> bool:
	"""True when any event carries a screen-class field (a screen_class key, or a top-level flag)."""
	return any("screen_class" in e or SCREEN_COMBAT in e or SCREEN_MENU in e for e in events)


def _screen_flag(e: dict, key: str) -> Optional[bool]:
	"""The screen flag as True/False, or None (unknown) when the event does not carry it.

	The real sidecar nests the flags in the event's `screen_class` object (null when the value
	is absent from the screen-class JSON, so unknown); a top-level flag is read too.
	"""
	if isinstance(e.get(key), bool):
		return e[key]
	sc = e.get("screen_class")
	if isinstance(sc, dict) and isinstance(sc.get(key), bool):
		return sc[key]
	return None


def _screen_kinds(e: dict) -> list:
	"""The flags set on one event, as words for the README and the checklist."""
	kinds = []
	if _screen_flag(e, SCREEN_COMBAT) is True:
		kinds.append("starts combat observed")
	if _screen_flag(e, SCREEN_MENU) is True:
		kinds.append("menu or encounter observed")
	return kinds


def _yes_no_unknown(flag: Optional[bool]) -> str:
	return "unknown" if flag is None else _yes(flag)


def build_events_table(name: str, mode: str, events: list) -> str:
	screen = _carries_screen(events)
	lines = [
		f"# Observed-text events: {name} ({mode})",
		"",
		"Status: OBSERVED-TEXT EVENTS, copied from observed-events.json. `playable: false`. Labels: hypothesis, "
		"observed-only. Tier C: not-run. Nothing here was loaded or run by OpenUA.",
		"",
		"Text id is the 1-based STRG index the event writes. The STRG slot is text id minus 1 (0-based).",
		"",
		f"Events: {len(events)}. Cells hooked: {sum(e['cells_hooked'] for e in events)}.",
	]
	if screen:
		flagged = sum(1 for e in events if _screen_kinds(e))
		lines += ["", f"Screen flags (labels, hypothesis): {flagged} event(s) flagged. combat? and menu/encounter? "
			"are the sidecar's screen-class flags (yes, no, or unknown when the event does not carry the field). "
			"See README.md, Screen flags."]
	lines += [
		"",
		"| Event | Value | Text id | String | Cells hooked | Observed-only | Thin |"
		+ (" combat? | menu/encounter? |" if screen else ""),
		"| ---: | ---: | ---: | --- | ---: | --- | --- |" + (" --- | --- |" if screen else ""),
	]
	for e in events:
		row = (f"| {e['index']} | {e['value']} | {e['text_id']} | {_md(e['string'])} | "
			f"{e['cells_hooked']} | {_yes(e['label'] == 'observed-only')} | {_yes(e['thin'])} |")
		if screen:
			row += (f" {_yes_no_unknown(_screen_flag(e, SCREEN_COMBAT))} |"
				f" {_yes_no_unknown(_screen_flag(e, SCREEN_MENU))} |")
		lines.append(row)
	lines.append("")
	return "\n".join(lines)


def build_loss_report(name: str, mode: str, side: dict) -> str:
	counts = side.get("counts") or {}
	limits = side.get("limits") or {}
	lines = [
		f"# Loss report: {name} observed-text events ({mode})",
		"",
		"Status: copied from observed-events.json and observed-events.md. `playable: false`. Labels: hypothesis, "
		"observed-only. Tier C: not-run. Nothing here was loaded or run by OpenUA.",
		"",
		"## Counts",
		"",
		f"- Events built: {counts.get('events_built')}",
		f"- Cells hooked: {counts.get('cells_hooked')} of {counts.get('nonzero_plane2_cells')} nonzero plane-2 cells",
		f"- Cells not converted: {counts.get('cells_not_converted')}",
		f"- Thin events kept: {counts.get('thin_events_kept')}",
		f"- Events used: {limits.get('events_used')} of {limits.get('events_max')}; "
		f"STRG body {limits.get('strg_body_used_bytes')} of {limits.get('strg_body_max_bytes')} bytes",
		"",
		"## Not converted (every nonzero plane-2 cell not converted)",
		"",
		"| Value | Cells | Reason | Detail |",
		"| ---: | ---: | --- | --- |",
	]
	for r in side.get("not_converted") or []:
		lines.append(f"| {_md(r.get('value'))} | {_md(r.get('cells'))} | {_md(r.get('reason'))} | {_md(r.get('detail'))} |")
	if not side.get("not_converted"):
		lines.append("| - | - | none listed | - |")
	lines += ["", "## Kept but thin (fewer than three specific-string ok walks)", ""]
	thin = [e for e in side.get("events") or [] if e.get("thin")]
	lines += [f"- value {e['value']}: {e.get('ok_walks')} ok walk(s), {e['cells_hooked']} cell(s) hooked (kept)."
		for e in thin] or ["- none"]
	lines += ["", "## Strings not fitted", ""]
	not_fitted = side.get("strings_not_fitted") or []
	lines += [f"- {_md(x if isinstance(x, str) else json.dumps(x, sort_keys=True))}" for x in not_fitted] or ["- none"]
	sc = side.get("screen_class")
	if isinstance(sc, dict):
		lines += ["", "## Observed screen class (verbatim from the sidecar)", ""]
		entries = sc.get("loss_report") or []
		lines += [f"- value {r.get('value')} (events {', '.join(str(i) for i in r.get('events') or [])}): "
			f"{_md(r.get('line'))}" for r in entries] or ["- none"]
	lines += ["", "## Limitations (verbatim from the sidecar)", ""]
	lines += [f"- {_md(x)}" for x in side.get("limitations") or []] or ["- none listed"]
	lines += ["", "## Not established (verbatim from the sidecar)", ""]
	lines += [f"- {_md(x)}" for x in side.get("not_established") or []] or ["- none listed"]
	lines.append("")
	return "\n".join(lines)


def tier_c_steps(name: str, start, loaded: list) -> list:
	"""(step, group, check, expected) rows, shared by the Tier C checklist and the results template.

	Group 1 is the synthetic check of docs/por-frua-event-hook.md (not built by this pack).
	Group 2 is this design's events, taken from the sidecars. Group 3 is placement and orientation
	(docs/por-frua-orientation.md). Every row is a step to run; none is a result.
	"""
	rows = []

	def add(group: str, check: str, expected: str) -> None:
		rows.append((f"C{len(rows) + 1}", group, check, expected))

	add("1", "Walk onto cell A, hooked to event 1 (a message, once-only off). Note the text.",
		"Shows event 1's text. The text equals the STRG entry at text_id - 1 (0-based).")
	add("1", "Walk onto cell B, also hooked to event 1.",
		"Shows event 1's text again, with no error and no fallback text (shared events, U1).")
	add("1", "Walk back onto cell A after leaving it.",
		"Shows event 1's text again (fires on every entry).")
	add("1", "Walk onto cell C, hooked to event 2 (a second message).",
		"Shows event 2's text, which differs from event 1's.")
	add("1", "Walk onto cell D, hooked to event 3 (once-only). Leave it, then walk onto D again.",
		"The text shows on the first landing only. The second landing shows nothing.")
	add("1", "Stand on cell C and use Look.",
		"Shows event 2's text again (the Look arm, E7).")
	add("1", "In a second copy, hook the start cell to event 1 and start on it.",
		"The text shows at Play entry (fresh-entry call; U2 for the start cell).")

	for x in loaded:
		mode = x["mode"]
		events = x["events"]
		if mode == "shared":
			e = next((e for e in events if e["cells_hooked"] >= 2), None)
			if e is None:
				add("2", f"{mode}: no event has two hooked cells in this design.", "Not checked here.")
			else:
				a, b = e["por_cells"][0], e["por_cells"][1]
				add("2", f"{mode}: walk onto PoR (x={a[0]}, y={a[1]}), then onto PoR (x={b[0]}, y={b[1]}). "
					f"Both are hooked to event {e['index']} (value {e['value']}, text id {e['text_id']}).",
					f"Both show the same text, STRG entry {e['text_id'] - 1} (0-based): \"{e['string']}\"")
		else:
			by_value = {}
			for e in events:
				by_value.setdefault(e["value"], []).append(e)
			value = next((v for v in sorted(by_value) if len(by_value[v]) >= 2), None)
			if value is None:
				add("2", f"{mode}: no value has two events in this design.", "Not checked here.")
			else:
				e1, e2 = by_value[value][0], by_value[value][1]
				a, b = e1["por_cells"][0], e2["por_cells"][0]
				add("2", f"{mode}: walk onto PoR (x={a[0]}, y={a[1]}) (event {e1['index']}), then onto "
					f"PoR (x={b[0]}, y={b[1]}) (event {e2['index']}). Both events hold value {value}.",
					f"Both show the same text, STRG entry {e1['text_id'] - 1} (0-based): \"{e1['string']}\"")
		# A screen-class flag (sidecar fields, only when present) adds one item per flagged event.
		for e in events:
			kinds = _screen_kinds(e)
			if kinds and e["por_cells"]:
				a = e["por_cells"][0]
				add("2", f"{mode}: event {e['index']} (value {e['value']}, text id {e['text_id']}) is flagged "
					f"({'; '.join(kinds)}). Walk onto PoR (x={a[0]}, y={a[1]}) and record every screen after the message.",
					f"Flagged: {SCREEN_NOTE}.")

	if start is None:
		add("2", "No start cell is bound in the manifest. Record the cell OpenUA starts on.",
			"Recorded with a measurement; not compared.")
	else:
		sx, sy = start["x"], start["y"]
		for x in loaded:
			unbound = ("this design binds no start cell (sidecar base_design.start is null), so the start is the "
				"manifest's, in design/; " if x["base_start"] is None else "")
			hit = [e for e in x["events"] if [sx, sy] in e["por_cells"]]
			if hit:
				add("2", f"{x['mode']}: {unbound}the manifest start cell (PoR x={sx}, y={sy}) is hooked by event "
					f"{hit[0]['index']} in this design, so it is not an unhooked start. Use the synthetic design in group 1.",
					"Not checked here.")
			else:
				add("2", f"{x['mode']}: {unbound}the manifest start cell (PoR x={sx}, y={sy}) is not hooked in this "
					"design (observed-events.json). If OpenUA can start this design there, start there at Play entry.",
					"No message from this design at entry. Record what OpenUA shows.")

	# Group 3 tests the placement of the bound start, which exists only in design/ (the --design folder).
	if start is None:
		add("3", "In design/: no start cell is bound. Record the facing and one forward step from the cell OpenUA "
			"starts on.",
			"Recorded with a measurement. The expected direction depends on the facing (orientation doc, section 1b).")
	else:
		f = start["facing"]
		row0, col0 = start["x"], start["y"]
		axis, step = FORWARD_STEP[f]
		now = row0 if axis == "row" else col0
		other = col0 if axis == "row" else row0
		add("3", f"In design/: the first-person view at Play entry faces {FACINGS[f]} (code {f}), as the manifest's "
			"start facing. Record the facing OpenUA shows.",
			"Faces the manifest's start facing. A different direction is a fail, with the measurement.")
		add("3", f"In design/: forward step from the start cell (row {row0}, col {col0}, facing {FACINGS[f]}), if the "
			"wall ahead is open. Label premise: the PoR N, E, S and W labels are not verified as compass directions "
			"(orientation doc, section 2).",
			f"{axis} changes from {now} to {now + step} and the other axis stays {other} (orientation doc, "
			"section 1b). If the other axis changes instead, the placement fit is wrong: record fail with the measurement.")
	add("3", "In design/: asymmetric corridor. Find a corridor in this design that is longer in one direction than in "
		"the other, and walk it in OpenUA from its entry.",
		"The cells walked match the corridor the GEO bytes describe. The area is square (16x16), which hides "
		"bounds-level swaps (orientation doc, section 1g), so compare wall content, not bounds.")
	return rows


def build_tier_c_checklist(name: str, start, loaded: list) -> str:
	steps = tier_c_steps(name, start, loaded)
	lines = [
		f"# Tier C checklist: {name} observed-text events and placement",
		"",
		"Status: CHECKLIST, NOT RUN. `playable: false`, `tier_c: not-run`. Labels: hypothesis, observed-only.",
		"Nothing in this pack has been run in OpenUA. No row below is a result: a row is pass or fail only after a "
		"measurement on a machine with OpenUA and the game data.",
		"",
		"## Before you start",
		"",
		"1. Copy the design folder for the mode you test (`observed/MODE/design/" + name + ".DSN`, both files) into the "
		"FRUA designs folder. The path is not stated in this pack (see CHECKLIST.md, step 1).",
		"2. Check each copied file's sha256 against `observed-events.json` (`design.files`) for that mode.",
		"3. Build OpenUA with `FRUA_CELLSCAN` and `FRUA_EVTPROBE` defined (-D). The debug logs print only under "
		"those macros (`src/engine/boot.c` lines 18349 and 4778). Record the OpenUA build.",
		"4. Fill in the Result and Measured difference columns, then the C rows of `results-template.json`.",
		"",
		"## What to look at",
		"",
		"- `FRUA_CELLSCAN`: `STEP row*100+col`, `special`, `facing` and the event type for each special cell "
		"(`src/engine/boot.c` from line 18349).",
		"- `FRUA_EVTPROBE`: the event type and sound ids inside `l709e` (`src/engine/boot.c` line 4778).",
		"- The message box text on screen, compared with the STRG entry at text_id - 1 (0-based). Text ids are "
		"1-based (`docs/geo-format.md`, message section).",
		"",
		"## Steps",
		"",
		"Group 1: the synthetic check from `docs/por-frua-event-hook.md`. The design needs two cells hooked to one "
		"message event, one once-only event, and an unhooked start cell. This pack does not build it, and the observed "
		"designs have no once-only event (every event fires on every entry).",
		"Group 2: this design's events, from the sidecars. Shared and per-cell are the two forms of the open "
		"question in the event doc (Doubts, item 3).",
		"Group 3: placement and orientation, from `docs/por-frua-orientation.md`, tested on `design/` (the --design "
		"folder, whose start is bound). The observed designs' sidecars record `base_design.start`; where it is null they "
		"bind no start cell, so group 2 start rows say so.",
		"",
		"| Step | Group | Check | Expected | Result (pass / fail / not-run) | Measured difference (number or sentence) |",
		"| --- | --- | --- | --- | --- | --- |",
	]
	for step, group, check, expected in steps:
		lines.append(f"| {step} | {group} | {_md(check)} | {_md(expected)} |  |  |")
	lines += [
		"",
		"## Pass criteria (written before any run)",
		"",
		"- Event hook (group 1): steps C1 to C3 each show event 1's text, with no error and no fallback text.",
		"- Fires on every entry: step C3 shows the text again.",
		"- Once-only: step C5 shows nothing on the second landing.",
		"- Text: the text shown equals the STRG entry at text_id - 1 (0-based) in every row that names one.",
		"- Start cell: step C7 answers the fresh-entry question for a hooked start cell only.",
		"",
		"## What this does NOT prove",
		"",
		"- Nothing is run. Tier C is not run, and no row is a result.",
		"- Whether the PoR original shows the same text in the same cell (N1, N4, N5 of "
		"`docs/por-event-conversion-options.md`) needs a DOSBox-X comparison, which the user must approve first.",
		"- A fail may be a stale doc (U6), a display fault (U3) or a placement fault (U5). Each needs its own check.",
		"- A pass is one machine, one OpenUA build, and the steps listed. It is not a playable-module claim.",
		"",
	]
	return "\n".join(lines)


def build_screen_section(loaded: list) -> Optional[list]:
	"""The README 'Screen flags' lines, or None when no mode carries the fields (then there is no section)."""
	if not any(_carries_screen(x["events"]) for x in loaded):
		return None
	lines = [
		"## Screen flags",
		"",
		"Labels: hypothesis. These come from the sidecar's screen-class JSON (por_observed_events --screen-class). "
		"A flag says an observed screen after the message was a combat or menu screen. The flags are labels: they do "
		"not say that the engine runs the combat or the menu, and they do not change the converted message.",
		"",
	]
	for x in loaded:
		mode = x["mode"]
		events = x["events"]
		if not _carries_screen(events):
			lines.append(f"- {mode}: this sidecar has no screen-class fields, so its screen flags are unknown (not flagged).")
			continue
		flagged = {}
		for e in events:
			kinds = _screen_kinds(e)
			if kinds:
				flagged.setdefault(e["value"], []).append((e, kinds))
		if not flagged:
			lines.append(f"- {mode}: no event is flagged.")
		for value in sorted(flagged):
			hits = flagged[value]
			kinds = sorted({k for _e, ks in hits for k in ks})
			idx = ", ".join(str(e["index"]) for e, _ks in hits)
			lines.append(f"- {mode}, value {value} (events {idx}; {'; '.join(kinds)}): {SCREEN_NOTE}.")
	lines.append("")
	return lines


def build_observed_readme(name: str, screen_section: Optional[list] = None) -> str:
	return "\n".join([
		"## Observed-text events (not run)",
		"",
		"This pack also carries the observed-text events for the same area, one folder per sharing mode under "
		"`observed/`: `shared` (one event per value) and `per-cell` (one event per hooked cell, capped at 100).",
		f"Each folder holds its own copy of the design (`design/{name}.DSN`), the sidecar, the tool's report, an events "
		"table and a loss report.",
		f"`{TIER_C_NAME}` is the Tier C checklist for both. The events are observed text, not decoded ECL triggers, "
		"and their cell placement is unvalidated. Nothing here has been run in OpenUA.",
		"",
	] + (screen_section or []))


def build_observed_manifest(loaded: list) -> dict:
	modes = []
	for x in loaded:
		mode = x["mode"]
		counts = x["side"].get("counts") or {}
		modes.append({
			"mode": mode,
			"folder": f"observed/{mode}",
			"design_folder": f"observed/{mode}/design/{x['dsn'].name}",
			"sidecar": f"observed/{mode}/{OBS_SIDECAR}",
			"design_start": x["base_start"],
			"events_built": len(x["events"]),
			"cells_hooked": sum(e["cells_hooked"] for e in x["events"]),
			"cells_not_converted": counts.get("cells_not_converted"),
			"generator_tier_a_verdict": x["side"].get("tier_a"),
			"label": "hypothesis, observed-only",
			"playable": PLAYABLE,
			"tier_c": TIER_C,
		})
	return {"checklist": TIER_C_NAME, "modes": modes}


def _pack_entries(out: Path) -> list:
	entries = []
	for p in sorted(out.rglob("*")):
		if p.is_file() and p.name != "MANIFEST.json":
			entries.append({"path": p.relative_to(out).as_posix(), "size": p.stat().st_size, "sha256": _sha256(p)})
	return entries


def _copy_verified(src: Path, dst: Path) -> None:
	dst.parent.mkdir(parents=True, exist_ok=True)
	shutil.copyfile(src, dst)
	if _sha256(src) != _sha256(dst):
		raise PackError(f"copy verification failed: {dst.name}")


def _write_text(path: Path, text: str) -> None:
	path.write_text(text, encoding="utf-8", newline="\n")


def build_pack(design, out, views_dir=None, route_file=None, observed_dirs=None) -> dict:
	design = Path(design)
	out = Path(out)
	dsn = find_dsn_folder(design)
	check_retail(design)
	loss_path = design / LOSS_NAME
	used_path = design / USED_NAME
	if not loss_path.is_file():
		raise Refusal(f"design folder has no {LOSS_NAME}; a pack must carry its known losses")
	if not used_path.is_file():
		raise Refusal(f"design folder has no {USED_NAME}; the start cell comes from it")
	check_out(out, design)

	try:
		used = json.loads(used_path.read_text(encoding="utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal(f"{USED_NAME} unreadable: {exc}")
	if not isinstance(used, dict):
		raise Refusal(f"{USED_NAME} is not a JSON object")
	start = parse_start(used)
	views = list_views(Path(views_dir)) if views_dir is not None else []
	view_names = {v["name"] for v in views}
	if route_file is not None:
		cells = load_route(Path(route_file), view_names)
	else:
		cells = default_cells(start)

	tier_a_verdict, tier_a_checks, losses = parse_loss_report(loss_path.read_text(encoding="utf-8"))
	name = dsn.name[:-len(".DSN")]
	loaded = load_observed(list(observed_dirs or []), name, start)
	check_observed_apart(out, loaded)
	tier_c = tier_c_steps(name, start, loaded) if loaded else None

	created = not out.exists()
	out.mkdir(parents=True, exist_ok=True)
	try:
		# 1. byte copy of the .DSN folder, each file verified
		for src in design_files(dsn):
			_copy_verified(src, out / "design" / dsn.name / src.relative_to(dsn))
		# 2. the generator's reports, so the pack is self-contained
		_copy_verified(loss_path, out / "source" / LOSS_NAME)
		_copy_verified(used_path, out / "source" / USED_NAME)
		# 2b. observed-text events, one folder per sharing mode (only with --observed-events)
		for x in loaded:
			base = out / "observed" / x["mode"]
			for src in design_files(x["dsn"]):
				_copy_verified(src, base / "design" / x["dsn"].name / src.relative_to(x["dsn"]))
			_copy_verified(x["dir"] / OBS_SIDECAR, base / OBS_SIDECAR)
			_copy_verified(x["dir"] / OBS_REPORT, base / OBS_REPORT)
			_write_text(base / "events-table.md", build_events_table(name, x["mode"], x["events"]))
			_write_text(base / "loss-report.md", build_loss_report(name, x["mode"], x["side"]))
		if loaded:
			_write_text(out / TIER_C_NAME, build_tier_c_checklist(name, start, loaded))
		# 3. checklist, readme, results template
		_write_text(out / "CHECKLIST.md", build_checklist(name, start, cells, views, losses))
		readme = build_readme(name) + (build_observed_readme(name, build_screen_section(loaded)) if loaded else "")
		_write_text(out / "README.md", readme)
		template = build_results_template(name, _pack_entries(out), start, cells, tier_c)
		_write_text(out / "results-template.json", json.dumps(template, indent=2, sort_keys=True) + "\n")
		# 4. MANIFEST last: every other file with size and sha256
		manifest = {
			"schema": SCHEMA,
			"schema_version": SCHEMA_VERSION,
			"status": STATUS,
			"playable": PLAYABLE,
			"tier_c": TIER_C,
			"design": {
				"name": name,
				"folder": f"design/{dsn.name}",
				"start": start,
				"verification_cells": cells,
			},
			"tool_versions": {
				"por_handoff_pack": {"tool": TOOL, "schema": SCHEMA, "schema_version": SCHEMA_VERSION,
					"tool_version": TOOL_VERSION},
				"generator": {"tool": used.get("tool"), "schema": used.get("schema"),
					"schema_version": used.get("schema_version"), "status": used.get("status")},
			},
			"tier_a": {
				"source": "source/" + LOSS_NAME,
				"verdict": tier_a_verdict if tier_a_verdict is not None else "not-reported",
				"generator_verdict": used.get("verdict"),
				"checks": tier_a_checks,
			},
			"known_losses": losses,
			"original_views": views,
			"files": _pack_entries(out),
		}
		if loaded:
			manifest["observed_events"] = build_observed_manifest(loaded)
		_write_text(out / "MANIFEST.json", json.dumps(manifest, indent=2, sort_keys=True) + "\n")
	except Exception:
		if created:
			shutil.rmtree(out, ignore_errors=True)
		else:
			for child in out.iterdir():
				if child.is_dir():
					shutil.rmtree(child, ignore_errors=True)
				else:
					child.unlink()
		raise
	return {"out": out, "name": name, "files": _pack_entries(out)}


def main(argv: Optional[list] = None) -> int:
	ap = argparse.ArgumentParser(description="Build a Tier C handoff pack (playable: false, tier_c: not-run).")
	ap.add_argument("--design", required=True, type=Path,
		help="folder holding NAME.DSN, loss-report.md and manifest-used.json")
	ap.add_argument("--out", required=True, type=Path, help="new or empty folder inside a `data` folder")
	ap.add_argument("--views", type=Path, default=None, help="folder of original PNG captures (listed, not copied)")
	ap.add_argument("--route", type=Path, default=None, help='JSON route: {"cells": [{x, y, facing, note?, view?}]}')
	ap.add_argument("--observed-events", type=Path, action="append", default=None, metavar="DIR",
		help="observed-text events folder (tools/por_observed_events.py output); repeat for shared and per-cell")
	args = ap.parse_args(argv)
	try:
		result = build_pack(args.design, args.out, args.views, args.route, args.observed_events)
	except Refusal as exc:
		print(f"refusal: {exc}", file=sys.stderr)
		return 2
	print(f"handoff pack written: {result['out']}")
	print(f"status: playable: false, tier_c: {TIER_C}")
	for f in result["files"]:
		print(f"  {f['size']:>8}  {f['path']}")
	return 0


if __name__ == "__main__":
	sys.exit(main())
