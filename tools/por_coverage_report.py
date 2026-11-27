#!/usr/bin/env python3
"""Pool of Radiance (PoR) -> OpenUA/FRUA: M6 coverage report, per area.

Status: REPORT ONLY. playable: false. The M6 gate (a documented playable route
through the whole game) is NOT met, and nothing here claims it is. This tool
says what is and is not converted, and where the evidence for each claim
comes from. A missing input prints "no evidence"; it never prints 0 and never
prints "done".

What it reads (all read only; nothing is written except the two output files)
  * the built design: the GEO blocks of the slice (final/PORSLICE.DSN by
    default), parsed with tools/geo.py (Geo.parse);
  * the module manifest (module/por-game-module.json): the 29 area <-> GEO
    block table, the start area, the observed-text events of areas 5 and 10,
    and the wall-set manifest record per area;
  * the sidecars the slice build wrote next to the design: encounter-events,
    transition-events, newphlan-events. Each design event slot is matched to
    the sidecar record with the same slot index; that record gives the
    evidence status of the slot;
  * the plane-2 census (per GEO block: count of cells per plane-2 value);
    a nonzero plane-2 cell is a cell whose value is not 0;
  * the opcode coverage (per ECL block, both framings);
  * the monster-area map (per ECL block, both framings);
  * the transition candidates (per ECL block) and the wall-set match file
    and manifests folder.

Evidence status (per design event slot, from its sidecar records)
  * "observed": every sidecar record for the slot is labelled observed and
    carries no hypothesis marker;
  * "hypothesis": any sidecar record for the slot carries a hypothesis marker
    (label or mapping_label == "hypothesis", or hypothesis: true);
  * "no evidence": no sidecar record covers the slot.
  The PoR sidecars label their placements as hypotheses, so the observed
  bucket is expected to be empty today. That is reported, not hidden.

The ECL join (hypothesis)
  An ECL<n>.DAX block with block id b is treated as the script of the GEO<n>
  block with id b. This is the join tools/por_opcode_coverage.frua_area uses.
  It is labelled a hypothesis in every output. Module areas with no ECL block
  under that key get "no evidence" for opcodes, monsters and candidates.

Walk completeness
  An opcode or monster walk counts as complete only when it reached the end of
  its block (stop kind "end-of-block"). A count from an incomplete walk is shown
  with "partial" and is a lower bound, not a total.

What it refuses (named errors, exit code 2)
  * a malformed input file (not JSON, wrong schema, missing or mistyped field,
    a GEO that fails tools/geo.py's structural checks): MalformedInput;
  * a missing module manifest, which carries the area list: RequiredInputMissing;
  * an output folder that is not under the repository's data/ folder, or that
    names an existing file: OutputPathError.
  A missing optional input is not an error; its rows say "no evidence".

Retail install
  OPENUA_POR_INSTALL is optional and is NOT read. Plane-2 counts come from the
  census output, which was produced from an install in an earlier run.

Output (under data/, git-ignored)
  <out>/por-coverage-report.json   schema openua.por-coverage-report v0
  <out>/por-coverage-report.md    human table, same numbers
  Deterministic: sorted keys, LF endings, no timestamps, repo-relative paths,
  input SHA-256 checksums. Two runs on the same inputs are byte-identical.

Usage
  python tools/por_coverage_report.py            # all defaults
  python tools/por_coverage_report.py --out data/work/por-coverage-report

Stdlib only, plus tools/geo.py (read-only use).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

TOOLS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TOOLS_DIR.parent
DATA_DIR = REPO_ROOT / "data"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import geo as geo_mod  # noqa: E402  (tools/geo.py; used read-only)

SCHEMA = "openua.por-coverage-report"
SCHEMA_VERSION = 0
TOOL = "tools/por_coverage_report.py"
JSON_NAME = "por-coverage-report.json"
MD_NAME = "por-coverage-report.md"

NO_EVIDENCE = "no evidence"
OBSERVED = "observed"
HYPOTHESIS = "hypothesis"
STATUSES = (OBSERVED, HYPOTHESIS, NO_EVIDENCE)
CATEGORIES = ("message", "combat", "passage", "other")
FRAMINGS = ("conservative", "spec-menus")
CLASSES = ("translated", "observed-not-translated", "unsupported", "unknown")
WALK_COMPLETE = "end-of-block"

# Event-type families, from tools/geo.py EVENT_TYPES (names there are FRUA
# engine names). Type 2 = Message, 1 = Combat, 11 = Passage level change.
CATEGORY_OF = {2: "message", 14: "message", 1: "combat", 33: "combat",
               11: "passage", 34: "passage"}

SCHEMAS = {
    "module": "openua.por-game-module",
    "encounters": "openua.por-encounter-events",
    "transition_events": "openua.por-transition-events",
    "newphlan": "openua.por-newphlan-events",
    "opcode": "openua.por-opcode-coverage",
    "monster": "openua.por-monster-area-map",
    "transitions": "openua.por-transition-candidates",
    "wallset": "openua.por-wallset-match",
    "plane2": "openua.por-plane2-census",
}

_ECL_RE = re.compile(r"^ECL(\d+)\.DAX$")
_GEO_DAX_RE = re.compile(r"^GEO(\d+)\.DAX$")


# --------------------------------------------------------------------------
# Named errors
# --------------------------------------------------------------------------

class CoverageError(Exception):
    """Base for every named, user-facing refusal. The CLI exits with 2."""


class MalformedInput(CoverageError):
    """An input exists but does not have the structure this tool reads."""


class RequiredInputMissing(CoverageError):
    """The module manifest is absent: it carries the area list."""


class OutputPathError(CoverageError):
    """The output folder is not under data/, or names an existing file."""


# --------------------------------------------------------------------------
# Paths
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Paths:
    slice_dir: Path
    design: Path
    module: Path
    encounters: Path
    transition_events: Path
    newphlan: Path
    slice_build: Path
    slice_loss: Path
    opcode: Path
    monster: Path
    transitions: Path
    wallset_dir: Path
    plane2: Path
    out: Path


def _abs(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (REPO_ROOT / path)


def default_paths_arg_values() -> dict[str, str]:
    """The defaults, as repo-relative strings (shown in --help)."""
    s = "data/work/por-slice/run-corrected-sets"
    return {
        "slice_dir": s,
        "design": s + "/final/PORSLICE.DSN",
        "module": s + "/module/por-game-module.json",
        "encounters": s + "/encounters/encounter-events.json",
        "transition_events": s + "/transitions/transition-events.json",
        "newphlan": s + "/newphlan/newphlan-events.json",
        "opcode_json": "data/work/por-opcode-coverage/run1/opcode-coverage.json",
        "monster_json": "data/work/por-monster-area-map/run1/monster-area-map.json",
        "transitions_json": "data/work/por-transitions/por_transition_candidates.json",
        "wallset_dir": "data/work/por-wallset-match-sets",
        "plane2_census": "data/work/por-plane2-census/plane2-census.json",
        "out": "data/work/por-coverage-report",
    }


def paths_from_args(ns: argparse.Namespace) -> Paths:
    d = default_paths_arg_values()
    slice_dir = _abs(ns.slice_dir or d["slice_dir"])
    return Paths(
        slice_dir=slice_dir,
        design=_abs(ns.design or d["design"]),
        module=_abs(ns.module or d["module"]),
        encounters=_abs(ns.encounters or d["encounters"]),
        transition_events=_abs(ns.transition_events or d["transition_events"]),
        newphlan=_abs(ns.newphlan or d["newphlan"]),
        slice_build=slice_dir / "slice-build.json",
        slice_loss=slice_dir / "slice-loss-report.md",
        opcode=_abs(ns.opcode_json or d["opcode_json"]),
        monster=_abs(ns.monster_json or d["monster_json"]),
        transitions=_abs(ns.transitions_json or d["transitions_json"]),
        wallset_dir=_abs(ns.wallset_dir or d["wallset_dir"]),
        plane2=_abs(ns.plane2_census or d["plane2_census"]),
        out=_abs(ns.out or d["out"]),
    )


def check_out(out: Path, data_root: Path = DATA_DIR) -> Path:
    """Refuse any output folder that is not strictly under data_root."""
    dst = Path(out).resolve()
    root = Path(data_root).resolve()
    if dst == root or not dst.is_relative_to(root):
        raise OutputPathError(
            "output folder must be under the repository's data/ folder "
            "(git-ignored); got %s" % dst)
    if dst.exists() and not dst.is_dir():
        raise OutputPathError("output path exists and is not a folder")
    return dst


# --------------------------------------------------------------------------
# Input reading
# --------------------------------------------------------------------------

def _rel(path: Path) -> str:
    """Repo-relative, forward-slash path for the outputs. Never absolute."""
    p = Path(path).resolve()
    try:
        return p.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return "(external)/" + p.name


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def file_record(role: str, path: Path) -> dict:
    if not path.is_file():
        return {"role": role, "path": _rel(path), "present": False,
                "bytes": None, "sha256": None}
    return {"role": role, "path": _rel(path), "present": True,
            "bytes": path.stat().st_size, "sha256": _sha256(path)}


def _fail(where: str, msg: str) -> MalformedInput:
    return MalformedInput("%s: %s" % (where, msg))


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _need_int(obj: dict, key: str, where: str) -> int:
    v = obj.get(key)
    if not _is_int(v):
        raise _fail(where, "field %r must be an integer" % key)
    return v


def _need_dict(obj: Any, key: str, where: str) -> dict:
    v = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(v, dict):
        raise _fail(where, "field %r must be an object" % key)
    return v


def _need_list(obj: Any, key: str, where: str) -> list:
    v = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(v, list):
        raise _fail(where, "field %r must be a list" % key)
    return v


def load_json(path: Path, role: str, schema: str) -> Optional[dict]:
    """None if the file is absent (optional input). MalformedInput otherwise."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise _fail(role, "not valid UTF-8 JSON (%s)" % type(exc).__name__)
    if not isinstance(data, dict):
        raise _fail(role, "top level must be a JSON object")
    if data.get("schema") != schema:
        raise _fail(role, "schema is %r, expected %r"
                    % (data.get("schema"), schema))
    return data


# --------------------------------------------------------------------------
# Validation of each input's shape (only the fields this tool reads)
# --------------------------------------------------------------------------

def check_module(mod: dict) -> list[dict]:
    where = "module"
    areas = _need_list(mod, "areas", where)
    seen: set[int] = set()
    out = []
    for a in areas:
        if not isinstance(a, dict):
            raise _fail(where, "each area must be an object")
        num = _need_int(a, "area", where)
        if num in seen:
            raise _fail(where, "area %d listed twice" % num)
        seen.add(num)
        file_ = a.get("file")
        if not isinstance(file_, str) or not file_:
            raise _fail(where, "area %d: field 'file' must be a string" % num)
        out.append({"area": num,
                    "geo": _need_int(a, "geo", where),
                    "block_id": _need_int(a, "block_id", where),
                    "geo_file": file_.replace("\\", "/").split("/")[-1]})
    if "start_area" in mod and mod["start_area"] is not None \
            and not _is_int(mod["start_area"]):
        raise _fail(where, "field 'start_area' must be an integer or null")
    out.sort(key=lambda r: r["area"])
    return out


def check_census(cen: dict) -> dict[tuple[int, int], int]:
    """(GEO n, block id) -> nonzero plane-2 cell count."""
    where = "plane2 census"
    result: dict[tuple[int, int], int] = {}
    for b in _need_list(cen, "blocks", where):
        if not isinstance(b, dict):
            raise _fail(where, "each block must be an object")
        m = _GEO_DAX_RE.match(str(b.get("file", "")))
        if not m:
            raise _fail(where, "block file %r is not GEO<n>.DAX" % b.get("file"))
        key = (int(m.group(1)), _need_int(b, "block_id", where))
        values = _need_list(b, "values", where)
        total = 0
        zeros = 0
        for v in values:
            if not isinstance(v, dict):
                raise _fail(where, "each value must be an object")
            c = _need_int(v, "count", where)
            total += c
            if _need_int(v, "value", where) == 0:
                zeros += c
        if total != _need_int(b, "cells", where):
            raise _fail(where, "block %s: value counts do not sum to cells"
                        % (key,))
        result[key] = total - zeros
    return result


def check_opcode(op: dict) -> dict[tuple[int, int], dict]:
    where = "opcode coverage"
    result: dict[tuple[int, int], dict] = {}
    for b in _need_list(op, "blocks", where):
        if not isinstance(b, dict):
            raise _fail(where, "each block must be an object")
        m = _ECL_RE.match(str(b.get("archive", "")))
        if not m:
            raise _fail(where, "archive %r is not ECL<n>.DAX" % b.get("archive"))
        key = (int(m.group(1)), _need_int(b, "block_id", where))
        fr = _need_dict(b, "framings", where)
        entry = {"status": b.get("status"), "framings": {}}
        for name in FRAMINGS:
            f = _need_dict(fr, name, where)
            classes = _need_dict(f, "classes", where)
            counts = {c: _need_int(classes, c, where) for c in CLASSES}
            stop = f.get("stop")
            kind = stop.get("kind") if isinstance(stop, dict) else None
            if not isinstance(kind, str):
                raise _fail(where, "block %s: framing %s has no stop kind"
                            % (key, name))
            entry["framings"][name] = {"classes": counts, "stop": kind}
        result[key] = entry
    return result


def check_monster(mon: dict) -> dict:
    """{'blocks': {(n, block): {fr: walk-stop}}, 'map': {(n, block, fr): ...},
        'catalogue': [...]} """
    where = "monster map"
    blocks: dict = {}
    maps: dict = {}
    fr_all = _need_dict(mon, "framings", where)
    for name in FRAMINGS:
        f = _need_dict(fr_all, name, where)
        for b in _need_list(f, "blocks", where):
            if not isinstance(b, dict):
                raise _fail(where, "each block must be an object")
            walk = _need_dict(b, "walk", where)
            stop = walk.get("stop")
            if not isinstance(stop, str):
                raise _fail(where, "block walk stop must be a string")
            blocks.setdefault((_need_int(b, "area", where),
                               _need_int(b, "block_id", where)), {})[name] = stop
        for m in _need_list(f, "map", where):
            if not isinstance(m, dict):
                raise _fail(where, "each map entry must be an object")
            poR = m.get("poR_id")
            if poR is not None and not _is_int(poR):
                raise _fail(where, "poR_id must be an integer or null")
            fid = m.get("frua_id")
            if fid is not None and not _is_int(fid):
                raise _fail(where, "frua_id must be an integer or null")
            maps.setdefault((_need_int(m, "area", where),
                             _need_int(m, "block_id", where), name),
                            []).append((poR, fid))
    catalogue = _need_list(mon, "catalogue", where)
    for c in catalogue:
        if not isinstance(c, dict):
            raise _fail(where, "each catalogue entry must be an object")
        for k in ("area", "records", "mapped", "unmapped", "ambiguous"):
            _need_int(c, k, where)
    return {"blocks": blocks, "map": maps, "catalogue": catalogue}


def check_transitions(tr: dict) -> tuple[dict, dict]:
    """(block (n, id) -> candidate count, (n, id) -> {type: count})."""
    where = "transition candidates"
    counts: dict = {}
    for b in _need_list(tr, "blocks", where):
        if not isinstance(b, dict):
            raise _fail(where, "each block must be an object")
        m = _ECL_RE.match(str(b.get("archive", "")))
        if not m:
            raise _fail(where, "archive %r is not ECL<n>.DAX" % b.get("archive"))
        counts[(int(m.group(1)), _need_int(b, "block_id", where))] = {
            "status": b.get("status"),
            "candidates": _need_int(b, "candidates", where)}
    types: dict = defaultdict(lambda: defaultdict(int))
    for c in _need_list(tr, "candidates", where):
        if not isinstance(c, dict):
            raise _fail(where, "each candidate must be an object")
        m = _ECL_RE.match(str(c.get("archive", "")))
        if not m:
            raise _fail(where, "candidate archive is not ECL<n>.DAX")
        t = c.get("type")
        if not isinstance(t, str):
            raise _fail(where, "candidate type must be a string")
        types[(int(m.group(1)), _need_int(c, "block_id", where))][t] += 1
    return counts, {k: dict(sorted(v.items())) for k, v in types.items()}


def check_sidecar_records(doc: dict, key: str, where: str) -> list[dict]:
    recs = _need_list(doc, key, where)
    for r in recs:
        if not isinstance(r, dict):
            raise _fail(where, "each %r record must be an object" % key)
        _need_int(r, "index", where)
    return recs


def check_wallset(wall: dict) -> dict[int, Optional[int]]:
    """GEO number -> chosen block id (None if no block was chosen)."""
    where = "wall-set match"
    out: dict[int, Optional[int]] = {}
    for k, a in _need_dict(wall, "areas", where).items():
        if not isinstance(a, dict):
            raise _fail(where, "each area must be an object")
        asg = _need_dict(a, "assignment", where)
        chosen = asg.get("chosen")
        if chosen is None:
            out[int(k)] = None
        else:
            if not isinstance(chosen, dict):
                raise _fail(where, "assignment.chosen must be an object or null")
            out[int(k)] = _need_int(chosen, "block", where)
    return out


def check_wall_manifests(mod: dict) -> Optional[dict]:
    wm = mod.get("wall_manifests")
    if wm is None:
        return None
    if not isinstance(wm, dict) or not isinstance(wm.get("areas"), dict):
        raise _fail("module", "wall_manifests.areas must be an object")
    for k, v in wm["areas"].items():
        if not isinstance(v, dict):
            raise _fail("module", "wall_manifests entry %r must be an object" % k)
        if not isinstance(v.get("status"), str):
            raise _fail("module", "wall_manifests entry %r needs a status" % k)
    return wm


# --------------------------------------------------------------------------
# Evidence join
# --------------------------------------------------------------------------

def _one_status(label: Any, mapping: Any, hyp: bool) -> str:
    if hyp or label == HYPOTHESIS or mapping == HYPOTHESIS:
        return HYPOTHESIS
    if isinstance(label, str) and label.startswith("observed"):
        return OBSERVED
    return NO_EVIDENCE


def status_of(srcs: list[tuple]) -> str:
    """Combine the sidecar records for one slot. Any hypothesis marker wins;
    observed only if every record is observed; otherwise no evidence."""
    if not srcs:
        return NO_EVIDENCE
    ones = [_one_status(lab, mp, hy) for (_, lab, mp, hy) in srcs]
    if HYPOTHESIS in ones:
        return HYPOTHESIS
    if all(x == OBSERVED for x in ones):
        return OBSERVED
    return NO_EVIDENCE


def build_evidence(module: dict, enc: Optional[dict], trn: Optional[dict],
                   nph: Optional[dict], geo_file_to_area: dict[str, int],
                   notes: list[str]) -> dict[tuple[int, int], list[tuple]]:
    """(area, slot) -> [(sidecar name, label, mapping_label, hypothesis_flag)]."""
    ev: dict[tuple[int, int], list[tuple]] = defaultdict(list)

    obs = module.get("observed_events")
    if isinstance(obs, dict):
        areas = obs.get("areas")
        if not isinstance(areas, dict):
            raise _fail("module", "observed_events.areas must be an object")
        top_hyp = bool(obs.get("hypothesis", False))
        for key, rec in areas.items():
            if not str(key).isdigit() or not isinstance(rec, dict):
                raise _fail("module", "observed_events area key %r invalid" % key)
            for e in _need_list(rec, "events", "module observed_events"):
                if not isinstance(e, dict):
                    raise _fail("module", "observed event must be an object")
                slot = _need_int(e, "index", "module observed_events")
                ev[(int(key), slot)].append(
                    ("module observed_events", e.get("label", obs.get("label")),
                     None, bool(e.get("hypothesis", top_hyp))))

    if enc is not None:
        geo = _need_dict(enc, "design", "encounter-events")
        area = geo_file_to_area.get(str(geo.get("geo_file")))
        for r in check_sidecar_records(enc, "encounters", "encounter-events"):
            if area is None:
                notes.append("encounter-events: record %r not attributed to an area"
                             % r.get("id"))
                continue
            ev[(area, r["index"])].append(
                ("encounter-events.json", enc.get("label"), enc.get("mapping_label"),
                 bool(enc.get("hypothesis", False))))

    if trn is not None:
        for r in check_sidecar_records(trn, "transitions", "transition-events"):
            src = r.get("src_area")
            if not _is_int(src):
                raise _fail("transition-events", "transition src_area must be an integer")
            ev[(src, r["index"])].append(
                ("transition-events.json", trn.get("label"), trn.get("mapping_label"),
                 bool(trn.get("hypothesis", False))))

    if nph is not None:
        geo = _need_dict(nph, "design", "newphlan-events")
        area = geo_file_to_area.get(str(geo.get("geo_file")))
        for r in check_sidecar_records(nph, "events", "newphlan-events"):
            if area is None:
                notes.append("newphlan-events: event %r not attributed to an area"
                             % r.get("index"))
                continue
            ev[(area, r["index"])].append(
                ("newphlan-events.json", r.get("label"),
                 r.get("mapping_label", nph.get("mapping_label")),
                 bool(r.get("hypothesis", nph.get("hypothesis", False)))))
    return ev


def _covered_areas_transitions(trn: Optional[dict]) -> set[int]:
    if trn is None:
        return set()
    covered: set[int] = set()
    d = trn.get("design")
    if isinstance(d, dict) and isinstance(d.get("areas"), list):
        covered |= {a for a in d["areas"] if _is_int(a)}
    for r in trn.get("transitions", []):
        if isinstance(r, dict) and _is_int(r.get("src_area")):
            covered.add(r["src_area"])
    return covered


# --------------------------------------------------------------------------
# Design scan
# --------------------------------------------------------------------------

def scan_design(g: geo_mod.Geo) -> tuple[dict[int, int], dict[str, int]]:
    """({slot: event type}, {category: hooked cell count, 'dangling': n})."""
    slots: dict[int, int] = {}
    for i in range(geo_mod.MAX_EVENTS):
        t = g.event_type(i)
        if t:
            slots[i] = t
    hooked = {c: 0 for c in CATEGORIES}
    hooked["dangling"] = 0
    for col in range(g.width):
        for row in range(g.height):
            s = g.cell_special(col, row)
            if not s:
                continue
            slot = s - 1          # special = event index + 1 (docs/geo-format.md)
            if slot in slots:
                hooked[CATEGORY_OF.get(slots[slot], "other")] += 1
            else:
                hooked["dangling"] += 1
    return slots, hooked


# --------------------------------------------------------------------------
# Per-area record
# --------------------------------------------------------------------------

@dataclass
class Ctx:
    start_area: Optional[int]
    designs: dict[str, geo_mod.Geo]
    design_present: bool
    evidence: dict
    census: Optional[dict]
    opcode: Optional[dict]
    monster: Optional[dict]
    trans_counts: Optional[dict]
    trans_types: Optional[dict]
    trans_doc: Optional[dict]
    trans_covered: set
    wall_manifests: Optional[dict]
    wallset_chosen: Optional[dict]
    wallset_dir: Path
    module_obs: dict
    enc_not_converted: dict
    nph_not_converted: dict


def _walk_complete(kind: str) -> bool:
    return kind == WALK_COMPLETE


def _count_or_partial(value: int, complete: bool) -> Any:
    """A walk count is shown as-is when complete; when partial and zero, it
    is not a finding, so it becomes 'no evidence'."""
    if not complete and value == 0:
        return NO_EVIDENCE
    return value


def wall_manifest_status(ctx: Ctx, area: int, block: int, geo: int) -> dict:
    out: dict = {"status": NO_EVIDENCE, "manifest": None, "sha_matches_build": None,
                 "wallset_chosen_block": None}
    if ctx.wallset_chosen is not None and geo in ctx.wallset_chosen:
        out["wallset_chosen_block"] = ctx.wallset_chosen[geo]
    if ctx.wall_manifests is None:
        return out
    entry = ctx.wall_manifests["areas"].get(str(area))
    if entry is None:
        return out
    if entry.get("status") != "manifest":
        out["status"] = "absent"
        return out
    rel = entry.get("manifest")
    if not isinstance(rel, str):
        out["status"] = "absent"
        return out
    name = rel.replace("\\", "/").split("/")[-1]
    out["manifest"] = name
    path = ctx.wallset_dir / "manifests" / name
    if not path.is_file():
        out["status"] = "absent"
        out["sha_matches_build"] = False
        return out
    out["status"] = "present"
    rec_sha = entry.get("sha256")
    out["sha_matches_build"] = (rec_sha == _sha256(path)) if isinstance(rec_sha, str) else None
    return out


def area_record(a: dict, ctx: Ctx) -> dict:
    area, geo, block, gfile = a["area"], a["geo"], a["block_id"], a["geo_file"]
    key = (geo, block)
    notes: list[str] = []
    rec: dict[str, Any] = {
        "area": area, "geo": geo, "block_id": block, "geo_file": gfile,
        "start": area == ctx.start_area,
    }

    # ---- design: hooks, events, evidence ----
    g = ctx.designs.get(gfile)
    if g is None:
        rec["design_read"] = False
        rec["hooked_cells"] = NO_EVIDENCE
        rec["events"] = NO_EVIDENCE
        rec["event_slots"] = NO_EVIDENCE
        rec["passage_events_design"] = NO_EVIDENCE
    else:
        slots, hooked = scan_design(g)
        rec["design_read"] = True
        rec["hooked_cells"] = dict(hooked, total=sum(hooked.values()))
        by_cat: dict = {c: {s: 0 for s in STATUSES} for c in CATEGORIES}
        slot_rows = []
        for slot in sorted(slots):
            t = slots[slot]
            cat = CATEGORY_OF.get(t, "other")
            srcs = ctx.evidence.get((area, slot), [])
            st = status_of(srcs)
            by_cat[cat][st] += 1
            slot_rows.append({"slot": slot, "type": t, "category": cat,
                              "status": st,
                              "sources": sorted({s[0] for s in srcs})})
        rec["events"] = by_cat
        rec["event_slots"] = slot_rows
        rec["passage_events_design"] = by_cat["passage"][OBSERVED] + \
            by_cat["passage"][HYPOTHESIS] + by_cat["passage"][NO_EVIDENCE]
        if not slots:
            notes.append("no events in the design")
        no_ev = sum(v[NO_EVIDENCE] for v in by_cat.values())
        if no_ev:
            notes.append("%d event(s) with no sidecar evidence" % no_ev)
        hyp = sum(v[HYPOTHESIS] for v in by_cat.values())
        if hyp:
            notes.append("%d event(s) hypothesis-labelled" % hyp)

    # ---- plane-2 ----
    if ctx.census is None or key not in ctx.census:
        rec["plane2_nonzero"] = NO_EVIDENCE
    else:
        rec["plane2_nonzero"] = ctx.census[key]
    mo = ctx.module_obs.get(str(area))
    if isinstance(mo, dict):
        rec["module_observed"] = {
            "cells_hooked": mo.get("cells_hooked"),
            "cells_not_hooked": mo.get("cells_not_hooked"),
            "nonzero_cells": mo.get("nonzero_cells"),
        }
        if isinstance(rec["plane2_nonzero"], int) and \
                _is_int(mo.get("nonzero_cells")):
            rec["plane2_cross_check"] = (
                "agree" if mo["nonzero_cells"] == rec["plane2_nonzero"] else "disagree")
        if _is_int(mo.get("cells_not_hooked")):
            notes.append("%d nonzero plane-2 cell(s) not hooked (module observed events)"
                         % mo["cells_not_hooked"])
    elif isinstance(rec["plane2_nonzero"], int):
        notes.append("%d nonzero plane-2 cell(s): cell-to-event mapping not established"
                     % rec["plane2_nonzero"])
    else:
        notes.append("plane-2 census: no evidence")
    if isinstance(mo, dict) and isinstance(mo.get("not_converted"), list) and mo["not_converted"]:
        notes.append("module observed events: %d not-converted entr%s"
                     % (len(mo["not_converted"]),
                        "y" if len(mo["not_converted"]) == 1 else "ies"))
    if area in ctx.enc_not_converted:
        notes.append("encounter sidecar: %d not-converted entr%s"
                     % (ctx.enc_not_converted[area],
                        "y" if ctx.enc_not_converted[area] == 1 else "ies"))
    if area in ctx.nph_not_converted:
        notes.append("newphlan sidecar: %d not-converted entr%s"
                     % (ctx.nph_not_converted[area],
                        "y" if ctx.nph_not_converted[area] == 1 else "ies"))

    # ---- wall-set manifest ----
    wm = wall_manifest_status(ctx, area, block, geo)
    rec["wall_manifest"] = wm
    if wm["status"] == "absent":
        notes.append("wall-set manifest absent")
    elif wm["status"] == NO_EVIDENCE:
        notes.append("wall-set manifest: no evidence")

    # ---- ECL join (hypothesis) and opcode coverage ----
    if ctx.opcode is None:
        rec["ecl_join"] = {"status": NO_EVIDENCE, "archive": None, "label": HYPOTHESIS}
        rec["opcodes"] = NO_EVIDENCE
        notes.append("opcode coverage: no evidence")
    else:
        op = ctx.opcode.get(key)
        if op is None:
            rec["ecl_join"] = {"status": NO_EVIDENCE, "archive": None,
                               "label": HYPOTHESIS,
                               "basis": "no ECL%d.DAX block %d" % (geo, block)}
            rec["opcodes"] = NO_EVIDENCE
            notes.append("no ECL script joined (no evidence)")
        else:
            rec["ecl_join"] = {
                "status": "joined", "archive": "ECL%d.DAX" % geo,
                "label": HYPOTHESIS,
                "basis": "ECL%d.DAX block %d read as the script of GEO%d block %d"
                         % (geo, block, geo, block)}
            ops: dict = {}
            for name in FRAMINGS:
                f = op["framings"][name]
                complete = _walk_complete(f["stop"])
                ops[name] = {
                    "translated": f["classes"]["translated"],
                    "observed-not-translated": f["classes"]["observed-not-translated"],
                    "unsupported": f["classes"]["unsupported"],
                    "unknown": f["classes"]["unknown"],
                    "walk_stop": f["stop"],
                    "walk_complete": complete,
                }
            rec["opcodes"] = ops
            if not ops["conservative"]["walk_complete"]:
                notes.append("opcode walk (conservative) stopped: %s"
                             % ops["conservative"]["walk_stop"])
            for name in FRAMINGS:
                o = ops[name]
                if o["unsupported"] or o["observed-not-translated"] or o["unknown"]:
                    notes.append("opcodes %s: unsupported %d, observed-not-translated %d, unknown %d"
                                 % (name, o["unsupported"],
                                    o["observed-not-translated"], o["unknown"]))

    # ---- monsters ----
    if ctx.monster is None:
        rec["monsters"] = NO_EVIDENCE
        notes.append("monster map: no evidence")
    else:
        blocks = ctx.monster["blocks"]
        per: dict = {}
        if key not in blocks:
            rec["monsters"] = NO_EVIDENCE
        else:
            for name in FRAMINGS:
                stop = blocks[key].get(name)
                complete = _walk_complete(stop or "")
                entries = ctx.monster["map"].get((geo, block, name), [])
                loaded = {p for (p, _) in entries if p is not None}
                cands = {p for (p, f) in entries if p is not None and f is not None}
                unres = sum(1 for (p, _) in entries if p is None)
                per[name] = {
                    "loaded": _count_or_partial(len(loaded), complete),
                    "with_frua_candidate": _count_or_partial(len(cands), complete),
                    "unmapped": len(loaded - cands),
                    "unresolved_sites": unres,
                    "walk_stop": stop,
                    "walk_complete": complete,
                }
            rec["monsters"] = per
            if per["conservative"]["unmapped"]:
                notes.append("%d monster id(s) with no FRUA candidate (conservative)"
                             % per["conservative"]["unmapped"])

    # ---- transitions ----
    if ctx.trans_counts is None or key not in ctx.trans_counts:
        rec["transition_candidates"] = NO_EVIDENCE
        rec["candidates_by_type"] = NO_EVIDENCE
    else:
        rec["transition_candidates"] = ctx.trans_counts[key]["candidates"]
        rec["candidates_by_type"] = ctx.trans_types.get(key, {})
    if ctx.trans_doc is None or area not in ctx.trans_covered:
        rec["transitions_emitted"] = NO_EVIDENCE
    else:
        rec["transitions_emitted"] = sum(
            1 for r in ctx.trans_doc.get("transitions", []) if r.get("src_area") == area)
    if isinstance(rec["transition_candidates"], int) and \
            isinstance(rec["transitions_emitted"], int):
        if rec["transition_candidates"] > rec["transitions_emitted"]:
            notes.append("%d of %d transition candidate(s) not emitted (static, unverified)"
                         % (rec["transition_candidates"] - rec["transitions_emitted"],
                            rec["transition_candidates"]))

    rec["not_converted"] = notes
    return rec


# --------------------------------------------------------------------------
# Report assembly
# --------------------------------------------------------------------------

def build_report(p: Paths) -> dict:
    inputs: list[dict] = []

    def rec(role: str, path: Path) -> None:
        inputs.append(file_record(role, path))

    # Required spine
    rec("module manifest", p.module)
    module = load_json(p.module, "module manifest", SCHEMAS["module"])
    if module is None:
        raise RequiredInputMissing(
            "module manifest not found: %s (it carries the area list)" % _rel(p.module))
    areas = check_module(module)
    start_area = module.get("start_area")

    # Design GEO files
    designs: dict[str, geo_mod.Geo] = {}
    design_present = p.design.is_dir()
    for a in areas:
        path = p.design / a["geo_file"]
        rec("design " + a["geo_file"], path)
        if path.is_file():
            try:
                designs[a["geo_file"]] = geo_mod.Geo.parse(path.read_bytes())
            except geo_mod.GeoError as exc:
                raise MalformedInput("design %s: %s" % (a["geo_file"], exc))

    # Sidecars
    enc = load_json(p.encounters, "encounter-events", SCHEMAS["encounters"])
    trn = load_json(p.transition_events, "transition-events", SCHEMAS["transition_events"])
    nph = load_json(p.newphlan, "newphlan-events", SCHEMAS["newphlan"])
    for role, path in (("encounter-events", p.encounters),
                       ("transition-events", p.transition_events),
                       ("newphlan-events", p.newphlan)):
        rec(role, path)
    rec("slice-build", p.slice_build)
    rec("slice-loss-report", p.slice_loss)

    geo_to_area = {a["geo_file"]: a["area"] for a in areas}
    notes: list[str] = []
    evidence = build_evidence(module, enc, trn, nph, geo_to_area, notes)

    # Census, opcode, monster, transitions, wall-set
    cen_doc = load_json(p.plane2, "plane2-census", SCHEMAS["plane2"])
    rec("plane2-census", p.plane2)
    census = check_census(cen_doc) if cen_doc is not None else None

    op_doc = load_json(p.opcode, "opcode-coverage", SCHEMAS["opcode"])
    rec("opcode-coverage", p.opcode)
    opcode = check_opcode(op_doc) if op_doc is not None else None

    mon_doc = load_json(p.monster, "monster-area-map", SCHEMAS["monster"])
    rec("monster-area-map", p.monster)
    monster = check_monster(mon_doc) if mon_doc is not None else None

    tr_doc = load_json(p.transitions, "transition-candidates", SCHEMAS["transitions"])
    rec("transition-candidates", p.transitions)
    trans_counts, trans_types = (check_transitions(tr_doc) if tr_doc is not None
                                 else (None, None))

    wall_doc = load_json(p.wallset_dir / "por-wallset-match.json",
                         "wall-set match", SCHEMAS["wallset"])
    rec("wall-set match", p.wallset_dir / "por-wallset-match.json")
    wallset_chosen = check_wallset(wall_doc) if wall_doc is not None else None
    manifests = sorted((p.wallset_dir / "manifests").glob("area-*.json")) \
        if (p.wallset_dir / "manifests").is_dir() else []
    for m in manifests:
        rec("wall-set manifest " + m.name, m)

    wall_manifests = check_wall_manifests(module)

    # Module-level observed events and not-converted counts from the sidecars
    module_obs = {}
    obs = module.get("observed_events")
    if isinstance(obs, dict) and isinstance(obs.get("areas"), dict):
        module_obs = {str(k): v for k, v in obs["areas"].items() if isinstance(v, dict)}
    enc_nc = {}
    if enc is not None:
        d = enc.get("design")
        area = geo_to_area.get(str(d.get("geo_file"))) if isinstance(d, dict) else None
        if area is not None:
            enc_nc[area] = len(enc.get("not_converted", []) or [])
    nph_nc = {}
    if nph is not None:
        d = nph.get("design")
        area = geo_to_area.get(str(d.get("geo_file"))) if isinstance(d, dict) else None
        if area is not None:
            nph_nc[area] = len(nph.get("not_converted", []) or [])

    ctx = Ctx(
        start_area=start_area if _is_int(start_area) else None,
        designs=designs, design_present=design_present, evidence=evidence,
        census=census, opcode=opcode, monster=monster,
        trans_counts=trans_counts, trans_types=trans_types, trans_doc=trn,
        trans_covered=_covered_areas_transitions(trn),
        wall_manifests=wall_manifests, wallset_chosen=wallset_chosen,
        wallset_dir=p.wallset_dir, module_obs=module_obs,
        enc_not_converted=enc_nc, nph_not_converted=nph_nc,
    )
    area_rows = [area_record(a, ctx) for a in areas]

    summary = module_summary(area_rows, monster, p, census, opcode, trans_counts,
                             wall_manifests)
    not_conv = module_not_converted(area_rows, summary)
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": ("M6 COVERAGE REPORT (what is and is not converted, per area; "
                   "playable: false; M6 gate not met)"),
        "playable": False,
        "m6_gate": {"met": False,
                    "statement": "M6 requires a documented playable route through "
                                 "the whole game. Not met; this report does not claim it."},
        "label": HYPOTHESIS,
        "join_note": "ECL<n>.DAX block <id> is read as the script of GEO<n> block <id>. "
                     "Hypothesis; the same key as tools/por_opcode_coverage.frua_area.",
        "inputs": inputs,
        "areas": area_rows,
        "summary": summary,
        "not_converted": not_conv,
        "notes": sorted(set(notes)),
        "not_claimed": [
            "no area is playable and no route through the game is shown",
            "no event, transition or monster is verified at runtime",
            "placements of PoR events are hypotheses, not observations",
            "opcode 'translated' means only that the converter emits message text",
            "plane-2 meaning is not established; a nonzero count is not a hook",
            "no rule from another Gold Box title is used as PoR evidence",
        ],
    }
    return doc


def module_summary(rows: list[dict], monster: Optional[dict], p: Paths,
                   census: Optional[dict], opcode: Optional[dict],
                   trans_counts: Optional[dict], wall_manifests: Optional[dict]) -> dict:
    n = len(rows)
    read = [r for r in rows if r["design_read"]]
    ev_tot = {c: {s: 0 for s in STATUSES} for c in CATEGORIES}
    for r in read:
        for c in CATEGORIES:
            for s in STATUSES:
                ev_tot[c][s] += r["events"][c][s]
    p2 = [r["plane2_nonzero"] for r in rows if isinstance(r["plane2_nonzero"], int)]
    wm = {"present": 0, "absent": 0, NO_EVIDENCE: 0}
    for r in rows:
        wm[r["wall_manifest"]["status"]] = wm.get(r["wall_manifest"]["status"], 0) + 1
    joined = [r for r in rows if r["ecl_join"]["status"] == "joined"]
    walk_c = sum(1 for r in joined if r["opcodes"]["conservative"]["walk_complete"])
    walk_s = sum(1 for r in joined if r["opcodes"]["spec-menus"]["walk_complete"])
    cand = [r["transition_candidates"] for r in rows
            if isinstance(r["transition_candidates"], int)]
    emit = [r["transitions_emitted"] for r in rows
            if isinstance(r["transitions_emitted"], int)]
    mon_joined = sum(1 for r in rows if isinstance(r["monsters"], dict))
    cat_rec = monster["catalogue"] if monster is not None else []
    cat = {"records": sum(c["records"] for c in cat_rec),
           "mapped": sum(c["mapped"] for c in cat_rec),
           "unmapped": sum(c["unmapped"] for c in cat_rec),
           "ambiguous": sum(c["ambiguous"] for c in cat_rec)} if cat_rec else NO_EVIDENCE
    return {
        "areas": n,
        "design_read": len(read),
        "hooked_cells_total": sum(r["hooked_cells"]["total"] for r in read),
        "areas_with_hooked_cells": sum(1 for r in read if r["hooked_cells"]["total"] > 0),
        "events_by_category": ev_tot,
        "observed_events_total": sum(ev_tot[c][OBSERVED] for c in CATEGORIES),
        "plane2_areas_with_evidence": len(p2),
        "plane2_nonzero_cells_total": sum(p2) if p2 else NO_EVIDENCE,
        "wall_manifest": wm,
        "ecl_joined": len(joined),
        "opcode_walk_complete_conservative": walk_c,
        "opcode_walk_complete_spec_menus": walk_s,
        "transition_candidates_total": sum(cand) if cand else NO_EVIDENCE,
        "transitions_emitted_total": sum(emit) if emit else NO_EVIDENCE,
        "design_passage_events_total": sum(r["passage_events_design"] for r in read),
        "monster_areas_with_evidence": mon_joined,
        "monster_catalogue": cat,
        "m6_gate": "not met",
    }


def module_not_converted(rows: list[dict], summary: dict) -> list[str]:
    out = ["M6 gate (documented playable route) is not met"]
    absent = summary["wall_manifest"].get("absent", 0)
    if absent:
        out.append("wall-set manifest absent for %d of %d areas" % (absent, summary["areas"]))
    nev = summary["wall_manifest"].get(NO_EVIDENCE, 0)
    if nev:
        out.append("wall-set manifest: no evidence for %d area(s)" % nev)
    no_join = summary["areas"] - summary["ecl_joined"]
    if no_join:
        out.append("no ECL script joined for %d of %d areas (no evidence)"
                   % (no_join, summary["areas"]))
    if summary["observed_events_total"] == 0:
        out.append("no event is labelled observed; every sidecar placement is a hypothesis")
    if summary["opcode_walk_complete_conservative"] < summary["ecl_joined"]:
        out.append("conservative opcode walk completed in %d of %d joined blocks"
                   % (summary["opcode_walk_complete_conservative"], summary["ecl_joined"]))
    return out


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------

_ABBR = {OBSERVED: "obs", HYPOTHESIS: "hyp", NO_EVIDENCE: "no ev"}


def _fmt(v: Any) -> str:
    return NO_EVIDENCE if v is None else str(v)


def _events_cell(r: dict) -> str:
    if r["events"] == NO_EVIDENCE:
        return NO_EVIDENCE
    parts = []
    for c in ("message", "combat", "passage", "other"):
        tot = sum(r["events"][c].values())
        if not tot:
            continue
        sts = ", ".join("%s %d" % (_ABBR[s], r["events"][c][s])
                        for s in STATUSES if r["events"][c][s])
        parts.append("%s %d [%s]" % (c, tot, sts))
    return "; ".join(parts) if parts else "none"


def _hooks_cell(r: dict) -> str:
    h = r["hooked_cells"]
    if h == NO_EVIDENCE:
        return NO_EVIDENCE
    return "%d (msg %d / cmb %d / psg %d / oth %d / dangling %d)" % (
        h["total"], h["message"], h["combat"], h["passage"], h["other"], h["dangling"])


def _manifest_cell(r: dict) -> str:
    m = r["wall_manifest"]
    if m["status"] == "present" and m["sha_matches_build"] is False:
        return "present (sha differs from build record)"
    return m["status"]


def _md_row(cells: list[str]) -> str:
    return "| " + " | ".join(c.replace("|", "/") for c in cells) + " |"


def render_markdown(doc: dict) -> str:
    s = doc["summary"]
    L: list[str] = []
    L += ["# Pool of Radiance M6 coverage report (per area)", "",
          "Status: M6 COVERAGE REPORT. playable: false. M6 gate (documented playable "
          "route): not met.", "",
          "Generated by `%s`. Numbers only: no game text. Hypotheses are labelled."
          % doc["tool"], ""]
    L += ["## Module summary", ""]
    L += ["- areas: %d; design GEO read: %d" % (s["areas"], s["design_read"]),
          "- hooked cells (design): %d across %d area(s)"
          % (s["hooked_cells_total"], s["areas_with_hooked_cells"]),
          "- observed events: %d (every placement is a hypothesis in the sidecars)"
          % s["observed_events_total"],
          "- plane-2 nonzero cells: %s (areas with evidence: %d)"
          % (_fmt(s["plane2_nonzero_cells_total"]), s["plane2_areas_with_evidence"]),
          "- wall-set manifest: present %d, absent %d, no evidence %d"
          % (s["wall_manifest"]["present"], s["wall_manifest"]["absent"],
             s["wall_manifest"].get(NO_EVIDENCE, 0)),
          "- ECL script joined (hypothesis): %d of %d areas" % (s["ecl_joined"], s["areas"]),
          "- opcode walk complete: conservative %d, spec-menus %d (of %d joined)"
          % (s["opcode_walk_complete_conservative"], s["opcode_walk_complete_spec_menus"],
             s["ecl_joined"]),
          "- transition candidates %s; transitions emitted %s; design passage events %d"
          % (_fmt(s["transition_candidates_total"]), _fmt(s["transitions_emitted_total"]),
             s["design_passage_events_total"]),
          "- monster map: areas with evidence %d; catalogue %s"
          % (s["monster_areas_with_evidence"],
             _fmt(s["monster_catalogue"] if s["monster_catalogue"] == NO_EVIDENCE else
                  "records %d, mapped %d, unmapped %d, ambiguous %d" % (
                      s["monster_catalogue"]["records"], s["monster_catalogue"]["mapped"],
                      s["monster_catalogue"]["unmapped"], s["monster_catalogue"]["ambiguous"]))),
          "- M6 gate: not met", ""]

    L += ["## Table A: hooks, events, plane 2, wall-set, transitions", "",
          "Events: status counts per category; obs = observed, hyp = hypothesis, "
          "no ev = no sidecar evidence. Hooked cells: msg/cmb/psg/oth by event type, "
          "dangling = special byte with no event slot.", ""]
    L += [_md_row(["FRUA area", "GEO file", "block", "start", "plane-2 nonzero",
                   "hooked cells", "events", "wall-set manifest",
                   "transitions cand / emitted", "design passage"]),
          _md_row(["---"] * 10)]
    for r in doc["areas"]:
        L.append(_md_row([
            str(r["area"]), r["geo_file"], str(r["block_id"]),
            "yes" if r["start"] else "-", _fmt(r["plane2_nonzero"]),
            _hooks_cell(r), _events_cell(r), _manifest_cell(r),
            "%s / %s" % (_fmt(r["transition_candidates"]), _fmt(r["transitions_emitted"])),
            _fmt(r["passage_events_design"]),
        ]))
    L.append("")

    L += ["## Table B: ECL join, opcodes, monsters (per framing)", "",
          "Join: ECL<n>.DAX block <id> is read as the script of GEO<n> block <id> "
          "(hypothesis). 'partial' = the walk did not reach the end of its block; its "
          "counts are a lower bound. Monsters: distinct PoR ids loaded (with a FRUA id).",
          ""]
    L += [_md_row(["FRUA area", "ECL join", "framing", "translated",
                   "obs-not-translated", "unsupported", "unknown", "walk",
                   "monsters loaded (cand)", "unresolved sites"]),
          _md_row(["---"] * 10)]
    for r in doc["areas"]:
        joined = r["ecl_join"]["status"] == "joined"
        for name in FRAMINGS:
            if not joined:
                ops = [NO_EVIDENCE] * 4
                walk = NO_EVIDENCE
            else:
                o = r["opcodes"][name]
                tag = "" if o["walk_complete"] else " partial"
                ops = [str(o["translated"]) + tag, str(o["observed-not-translated"]) + tag,
                       str(o["unsupported"]) + tag, str(o["unknown"]) + tag]
                walk = "complete" if o["walk_complete"] else "stopped: " + o["walk_stop"]
            if r["monsters"] == NO_EVIDENCE:
                mon = NO_EVIDENCE
                unres = NO_EVIDENCE
            else:
                m = r["monsters"][name]
                mon = "%s (%s)" % (_fmt(m["loaded"]), _fmt(m["with_frua_candidate"]))
                if not m["walk_complete"] and m["loaded"] != NO_EVIDENCE:
                    mon += " partial"
                unres = str(m["unresolved_sites"])
            L.append(_md_row([str(r["area"]), r["ecl_join"]["archive"] or NO_EVIDENCE,
                              name] + ops + [walk, mon, unres]))
    L.append("")

    L += ["## Not converted, per area", ""]
    any_item = False
    for r in doc["areas"]:
        if r["not_converted"]:
            any_item = True
            L.append("- area %d (GEO%d block %d):" % (r["area"], r["geo"], r["block_id"]))
            for item in r["not_converted"]:
                L.append("  - " + item)
    if not any_item:
        L.append("- none recorded (every area has a 'no evidence' item or is clean)")
    L.append("")

    L += ["## Module-wide not converted", ""]
    L += ["- " + x for x in doc["not_converted"]]
    L.append("")

    L += ["## Inputs (sha256 is the checksum of the bytes read)", ""]
    L += [_md_row(["role", "path", "present", "sha256"]),
          _md_row(["---"] * 4)]
    for inp in doc["inputs"]:
        L.append(_md_row([inp["role"], inp["path"], "yes" if inp["present"] else "no",
                          (inp["sha256"] or NO_EVIDENCE)[:16]]))
    L.append("")
    L += ["## Not claimed", ""] + ["- " + x for x in doc["not_claimed"]] + [""]
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def write_outputs(doc: dict, out: Path, data_root: Path = DATA_DIR) -> tuple[Path, Path]:
    dst = check_out(out, data_root)
    dst.mkdir(parents=True, exist_ok=True)
    jpath = dst / JSON_NAME
    mpath = dst / MD_NAME
    jtext = json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=True) + "\n"
    jpath.write_bytes(jtext.encode("utf-8"))
    mpath.write_bytes(render_markdown(doc).encode("utf-8"))
    return jpath, mpath


def run(p: Paths, data_root: Path = DATA_DIR) -> dict:
    check_out(p.out, data_root)
    doc = build_report(p)
    write_outputs(doc, p.out, data_root)
    return doc


def _parser() -> argparse.ArgumentParser:
    d = default_paths_arg_values()
    ap = argparse.ArgumentParser(
        description="M6 coverage report for the PoR -> OpenUA conversion (playable: false). "
                    "Read only; writes two files under data/.")
    ap.add_argument("--slice-dir", default=d["slice_dir"],
                    help="slice build folder (default: %(default)s)")
    ap.add_argument("--design", help="built design folder (default: <slice>/final/PORSLICE.DSN)")
    ap.add_argument("--module", help="module manifest JSON (default: <slice>/module/por-game-module.json)")
    ap.add_argument("--encounters", help="encounter-events.json (default: <slice>/encounters/...)")
    ap.add_argument("--transition-events", help="transition-events.json (default: <slice>/transitions/...)")
    ap.add_argument("--newphlan", help="newphlan-events.json (default: <slice>/newphlan/...)")
    ap.add_argument("--opcode-json", default=d["opcode_json"],
                    help="opcode-coverage.json (default: %(default)s)")
    ap.add_argument("--monster-json", default=d["monster_json"],
                    help="monster-area-map.json (default: %(default)s)")
    ap.add_argument("--transitions-json", default=d["transitions_json"],
                    help="por_transition_candidates.json (default: %(default)s)")
    ap.add_argument("--wallset-dir", default=d["wallset_dir"],
                    help="wall-set match folder with por-wallset-match.json and manifests/ "
                         "(default: %(default)s)")
    ap.add_argument("--plane2-census", default=d["plane2_census"],
                    help="plane2-census.json (default: %(default)s)")
    ap.add_argument("--out", default=d["out"],
                    help="output folder, must be under data/ (default: %(default)s)")
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    ns = _parser().parse_args(argv)
    try:
        p = paths_from_args(ns)
        doc = run(p)
    except CoverageError as exc:
        print("por_coverage_report: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 2
    s = doc["summary"]
    print("M6 coverage report: %d areas, design read %d, hooked cells %d, "
          "observed events %d, plane-2 nonzero %s"
          % (s["areas"], s["design_read"], s["hooked_cells_total"],
             s["observed_events_total"], _fmt(s["plane2_nonzero_cells_total"])))
    print("  wall-set manifests present %d / absent %d / no evidence %d; ECL joined %d; "
          "transition candidates %s, emitted %s"
          % (s["wall_manifest"]["present"], s["wall_manifest"]["absent"],
             s["wall_manifest"].get(NO_EVIDENCE, 0), s["ecl_joined"],
             _fmt(s["transition_candidates_total"]), _fmt(s["transitions_emitted_total"])))
    print("  playable: false; M6 gate: not met")
    print("  wrote %s and %s" % (_rel(p.out / JSON_NAME), _rel(p.out / MD_NAME)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
