#!/usr/bin/env python3
"""Status: HYPOTHESIS (T9.11: which readers of the unnamed abnormal-NN shot files attribute them, and by
what rule; what the published picture and text claims rest on). playable: false.

Offline, read only, stdlib plus the tools imported by name (por_abnormal_shot_owner for the owner rule,
por_observed_screen_class for the classifier and run_shots, por_ceiling_walked for the named shots,
por_map for the Gen1 GEO decode, por_view_geo_correlate for the install GEO block, por_event_t97_check
and por_event_picture_match_failed for their frame test and selection constants). Nothing is re-run:
no other tool is executed, no emulator is started, no file under the runs or the install is written.

Question. The probe names its recovery shots shots/abnormal-NN.png and shots/abnormal-NN-after-LABEL.png
with a per-run counter, so these files carry no record index. Which readers of those files attribute
them to a record, by what rule, and what do their published claims rest on?

Three parts.
  1. Inventory. Every tool in tools/*.py that mentions abnormal-* names, run_shots, the screen-class or
     owner tools, or a shots/ folder is listed. For each curated reader the audit resolves its cited
     functions and lines (anchor text searched in the file, so a stale citation shows as line null) and
     reads the code evidence by AST: which named-shot readers (`_png_of`, `read_shot`, `read_png`, ...)
     and which abnormal-name strings the code contains (docstrings excluded).
  2. Exposure, by data. For each of the 11 runs, the abnormal files are attributed by two rules: the owner
     rule (tools/por_abnormal_shot_owner, imported) and the first-abnormal rule (the T9.8 rule,
     por_observed_screen_class.abnormal_first_record). Each file gets its plane-2 value from the install GEO
     block (por_map.decode_gen1_geo, cross-checked against por_ceiling_walked.plane2_of), its classifier
     reading (por_observed_screen_class.classify_frame) and its frame-test reading (the t97 check's features
     a to d, imported). The stored screen-class JSON is compared with the owner rule.
  3. Claims. Each published claim about a picture, ceiling or text walk is re-derived from the events.json
     names and the SHA-256 check: the shot files it cites, whether any is an unnamed abnormal file, and
     whether the documented count still matches. Verdicts: SAFE, AT RISK, CHANGED, STALE, and for C6
     RESOLVED (regenerated T9.12): the current stored file is clean while the pre-T910 copy is not.
     The stored files reported are the current one and the pre-T910 copy (T9.13).

What it does NOT claim
  * A count is a count of files and records, not of game behaviour. No game rule is asserted.
  * The t97 frame test here is features (a) to (d) only; its picture test (e) is not applied.
  * The owner rule is the T9.9 rule (byte identity, then mtime). Its limits are in
    docs/por-abnormal-shot-owner.md.

Outputs (OUT must sit under a folder named data, outside the runs folder)
  por_abnormal_consumers_audit.json   schema openua.por-abnormal-consumers-audit v1
  por_abnormal_consumers_audit.md     the same results as tables

Usage
  python tools/por_abnormal_consumers_audit.py [--runs-root data/work/por-text] [--run NAME ...]
      [--install INSTALL] [--stored-screen JSON] --out data/work/por-abnormal-consumers-audit
  The install may also come from OPENUA_POR_INSTALL. Its folder name is the only part written out.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import por_abnormal_shot_owner as pogo  # noqa: E402
import por_observed_screen_class as pocs  # noqa: E402
import por_ceiling_walked as pcw  # noqa: E402
import por_map as pm  # noqa: E402
import por_view_geo_correlate as pvg  # noqa: E402
import por_event_t97_check as t97  # noqa: E402
import por_event_picture_match_failed as pmf  # noqa: E402
import por_event_picture_match as pim  # noqa: E402

SCHEMA = "openua.por-abnormal-consumers-audit"
SCHEMA_VERSION = 1
TOOL = "tools/por_abnormal_consumers_audit.py"
PLAYABLE = False
LABEL = "hypothesis"
STATUS = "HYPOTHESIS"
JSON_NAME = "por_abnormal_consumers_audit.json"
MD_NAME = "por_abnormal_consumers_audit.md"
DEFAULT_RUNS_ROOT = ROOT / "data" / "work" / "por-text"
DEFAULT_OUT = ROOT / "data" / "work" / "por-abnormal-consumers-audit"
DEFAULT_STORED = ROOT / "data" / "work" / "por-observed-screen-class" / "observed-screen-class.json"
# The pre-T9.10 copy, kept beside the regenerated file at T9.12 (14 rows at the old owner).
DEFAULT_STORED_PRE = ROOT / "data" / "work" / "por-observed-screen-class" / "observed-screen-class-pre-T910.json"
DEFAULT_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")
INSTALL_ENV = "OPENUA_POR_INSTALL"
RUNS = ["ev-reload1", "ev-reload2", "ev-geo2-9", "ev-oos-ceiling", "ev-t227", "ev-t227b",
        "ev-t228p", "ev-t228q", "ev-t316", "ev-t318", "ev-t97"]
# docs/por-event-picture-match-failed.md: "25 failed target records in 10 runs". That is every run above
# but ev-t97 (ev-t97 holds two more failed targets, 143 and 140).
PICTURE_FAILED_DOC_RUNS = [r for r in RUNS if r != "ev-t97"]
ABN_PREFIX = "shots/abnormal-"
ABN_NAME_RE = re.compile(r"^shots/abnormal-\d{2}(?:-after-[ef]\d+)?\.png$")
# Functions that read a named shot (or a frame) from disk. The AST scan counts their use in code.
READ_FUNCS = {"read_png", "decode_frame", "_png_of", "read_shot", "load_shot_rows", "list_abnormal",
              "run_shots", "owner_of_head", "owner_of_label", "build_chains", "assign_files",
              "abnormal_first_record", "classify_frame", "frame_features", "fullscreen_test",
              "load_records", "collect_shots", "load_run", "read_events"}
# The subset that opens a PNG (C4 checks the text tools do not use any of these).
PNG_READERS = {"read_png", "decode_frame", "_png_of", "read_shot", "load_shot_rows"}
PATH_STRING_RE = re.compile(r"shots/|abnormal-(?:\*|\{|%|\d)|\.png")
# Tools the audit inventories. role: reader | indirect | writer | text | owner-rule | none.
# anchors: (label, exact text searched in the tool file). An anchor that is not found gives line null.
READERS: List[Dict[str, Any]] = [
    {"tool": "por_abnormal_shot_owner", "role": "owner rule (reference, T9.9)",
     "reads_unnamed": "yes", "rule": "byte identity with a start shot, then mtime order",
     "anchors": [("list_abnormal: glob of the unnamed files", 'sorted((run / "shots").glob("abnormal-*.png"))'),
                 ("owner_of_head", "def owner_of_head("),
                 ("owner_of_label", "def owner_of_label(")],
     "feeds": ["docs/por-abnormal-shot-owner.md", "docs/por-observed-screen-class.md"],
     "verdict": "reference rule; the owner is decided per file"},
    {"tool": "por_observed_screen_class", "role": "reader (owner rule since T9.10)",
     "reads_unnamed": "yes",
     "rule": "run_shots takes owner_record from the owner tool; abnormal_first_record is kept only as the comparison field",
     "anchors": [("run_shots", "def run_shots(run: Path)"),
                 ("unnamed files via owner tool", "files = pogo.list_abnormal(run)"),
                 ("owner used", 'owner = f["owner_record"]'),
                 ("first-abnormal kept for comparison", "first = abnormal_first_record(records)")],
     "feeds": ["docs/por-observed-screen-class.md (T9.10 section)", "docs/por-observed-events.md",
               "docs/por-event-t97-check.md (through run_shots)"],
     "verdict": "owner rule in code; the stored JSON in data/work predates it (see stored_outputs)"},
    {"tool": "por_event_t97_check", "role": "reader (run_shots); comment, column label and prose state the owner rule (corrected T9.12)",
     "reads_unnamed": "yes, through run_shots at two call sites",
     "rule": "owner rule: the code inherits the owner index from run_shots, and the comment, column label and output prose now say so (corrected T9.12; the T9.11 finding was the first-abnormal wording)",
     "anchors": [("scan call", "listing = S.run_shots(run)"),
                 ("target call", "target_rows = S.run_shots(run)"),
                 ("corrected comment (owner record)", "# The record the shot is named for: an events.json shot, or the OWNER record"),
                 ("corrected column label", '"yes (owner record)" if p["attributed"]'),
                 ("corrected output prose", "`run_shots` attributes them to their owner record")],
     # Historical wording found by T9.11 (the first-abnormal rule). Each must be ABSENT from the tool file now.
     "superseded": [("historical column label (T9.11 finding)", '"yes (first abnormal record)" if p["attributed"]'),
                    ("historical output prose (T9.11 finding)", "`run_shots` attributes them to the first abnormal record")],
     "feeds": ["docs/por-event-t97-check.md (Result 2: the abnormal-01 frame; superseded by T9.12 to record 3)",
               "docs/por-notes-index.md (T9.8 row, superseded by T9.9)"],
     "verdict": "owner rule in its wording since T9.12 (was the first-abnormal rule in T9.11); code inherits the owner"},
    {"tool": "por_observed_events", "role": "indirect consumer of the screen-class JSON",
     "reads_unnamed": "indirect, through the stored JSON values",
     "rule": "no attribution of its own; uses per-value counts of the screen JSON it is given",
     "anchors": [("screen JSON tool check", 'if doc.get("tool") != SCREEN_TOOL:'),
                 ("per-value use", 's = screen_summary(screen["values"].get(v))')],
     "feeds": ["docs/por-observed-events.md (screen-class input)"],
     "verdict": "inherits the owners of whatever JSON it is given"},
    {"tool": "por_ceiling_event_link", "role": "indirect (screen JSON joined by name)",
     "reads_unnamed": "no: the join key is the record's own cellNNN after file",
     "rule": "no attribution; a row joins only when the record's after file name equals the screen row's file name, which an abnormal name never does",
     "anchors": [("screen kinds indexed", 'if shot.get("kind") not in ("after", "abnormal-after"):'),
                 ("join by (run, after file)", 'shot = sidx.get((run, str(after.get("file"))))')],
     "feeds": ["docs/por-ceiling-event-link.md"],
     "verdict": "safe by construction"},
    {"tool": "por_ceiling_walked", "role": "reader of named shots",
     "reads_unnamed": "no",
     "rule": "no attribution; shots come from events.json by record key (baseline, after, after_keys)",
     "anchors": [("shot by key", "def _png_of(rec: Dict[str, Any], key: str)"),
                 ("colour tally uses the AFTER shot", 'e["after"][a] += 1'),
                 ("after-keys only counted", "after_keys_shots = sum(1 for c in cells if c[\"after_keys\"] is not None)")],
     "feeds": ["docs/por-event-picture-match.md (ceiling labels of the picture pane)",
               "docs/por-observed-screen-class.md", "docs/por-conversion-plan.md"],
     "verdict": "named shots only"},
    {"tool": "por_ceiling_outcomes", "role": "reader of the ceiling report JSON",
     "reads_unnamed": "no (reads the report, not the PNGs)",
     "rule": "outcome class from the AFTER shot",
     "anchors": [("outcome from AFTER", "from the AFTER shot (BEFORE is checked separately)")],
     "feeds": ["docs/por-ceiling-outcomes.md"],
     "verdict": "named shots only"},
    {"tool": "por_event_picture_match", "role": "reader of named shots (events.json)",
     "reads_unnamed": "no",
     "rule": "shots by record key: AFTER and AFTER-KEYS of ok cells only",
     "anchors": [("shot keys", 'FRAME_SHOTS = ("after", "after_keys")'),
                 ("ok cells only", 'if c.get("status") != "ok":')],
     "feeds": ["docs/por-event-picture-match.md (141: 2 shots)",
               "docs/por-setup-monster-picture-rule.md", "docs/por-observed-events.md (event 13 = value 141)"],
     "verdict": "named shots only"},
    {"tool": "por_event_picture_match_failed", "role": "reader of named shots (events.json)",
     "reads_unnamed": "no; the docstring says unlisted abnormal-NN shots are not used",
     "rule": "shots by record key: AFTER and AFTER-KEYS of failed target records",
     "anchors": [("AFTER by key", '"after_png": cw._png_of(rec, "after")'),
                 ("target records", '"target": rec.get("status") == "failed" and rec.get("reason") in FAILED_REASONS'),
                 ("docstring rule", "Abnormal-NN shots that events.json does not list are not used.")],
     "feeds": ["docs/por-event-picture-match-failed.md (143: 2 shots; 141: 2 shots)"],
     "verdict": "named shots only"},
    {"tool": "por_observed_text_table", "role": "text walks (events.json and gate output)",
     "reads_unnamed": "no; reads no PNG",
     "rule": "no shot attribution; reads the gate cells and events.json records",
     "anchors": [("events.json per run", 'ev_path = data / run / "events.json"')],
     "feeds": ["docs/por-observed-text-table.md (140 and 143 have no ok cell)"],
     "verdict": "no PNG read"},
    {"tool": "por_observed_text_table_a1", "role": "text walks (RAM dumps by record)",
     "reads_unnamed": "no; reads no PNG; the 'abnormal-stuck' literal is a reason string",
     "rule": "no shot attribution; RAM dump of the record named in events.json",
     "anchors": [("RAM dump of a record", '(meta or {}).get("ram")')],
     "feeds": ["docs/por-observed-text-table-a1.md"],
     "verdict": "no PNG read"},
    {"tool": "por_text_gate", "role": "text gate (RAM dumps named in events.json)",
     "reads_unnamed": "no; reads no PNG",
     "rule": "no shot attribution; RAM dumps named in events.json records",
     "anchors": [("RAM dump in a record", 'isinstance(obj.get("ram"), dict)')],
     "feeds": ["docs/por-observed-text-table.md (gate cells)", "docs/por-observed-text-table-a1.md"],
     "verdict": "no PNG read"},
    {"tool": "por_event_probe", "role": "writer of the abnormal-NN names",
     "reads_unnamed": "no (writes)",
     "rule": "names each chain's head file with the Explorer counter (recoveries + 1)",
     "anchors": [("head file name", 'rel = f"shots/abnormal-{number:02d}.png"'),
                 ("abnormal-stuck failure", 'return self._fail(rec, "abnormal-stuck", detail)')],
     "feeds": ["docs/por-abnormal-shot-owner.md (the probe rules it reads)"],
     "verdict": "writer; the root of the ambiguity"},
    {"tool": "por_explore", "role": "writer; owns the per-run counter",
     "reads_unnamed": "no (writes)",
     "rule": "counter: number = recoveries + 1; advanced only after a successful chain",
     "anchors": [("counter used for the name", "number = self.recoveries + 1"),
                 ("counter advanced", "self.recoveries += 1")],
     "feeds": ["docs/por-abnormal-shot-owner.md"],
     "verdict": "writer; the counter does not advance on a failed chain"},
    {"tool": "por_synth_survey", "role": "writer of its own shots (synthetic survey)",
     "reads_unnamed": "no (writes failed-NNN and sample names)",
     "rule": "no attribution; its docstring describes the abnormal-NN names it does not write",
     "anchors": [("failed-sample name", 'self._save(f"shots/failed-{sample.index:03d}.png", png)')],
     "feeds": ["docs/por-m2-first-view-analysis.md (synthetic survey)"],
     "verdict": "writer; not an event-probe run"},
    {"tool": "por_view_mismatch_report", "role": "reader of a survey shots/ folder (not a run)",
     "reads_unnamed": "no (survey names x..y..f..png)",
     "rule": "no attribution; the survey's own cell names",
     "anchors": [("survey shot by cell name", 'path = survey / "shots" / shot_name(')],
     "feeds": ["docs/por-tools-overview.md"],
     "verdict": "unrelated folder"},
    {"tool": "por_status_snapshot", "role": "directory walk over every por-* run folder",
     "reads_unnamed": "no; counts and hashes files, attributes nothing",
     "rule": "none",
     "anchors": [("run folders", 'folders = sorted(p for p in work.glob("por-*") if p.is_dir())')],
     "feeds": ["docs/por-status-snapshot.md"],
     "verdict": "counts files only"},
]

# Tools the scan may flag that attribute no event-probe frames (usage strings, globs, citations, other runs).
UNRELATED = {"artview": "usage string shots/ in a command line; writes its own names",
             "stage_dos": "glob of DOS/TLB/GLB/DSN files; no run folder",
             "por_area_evidence": "rglob of *.log files; no run folder",
             "por_ecl_entry_origin_probe": "glob of ECL DAX files; no run folder",
             "por_item_layout_check": "glob of CHR data files; no run folder",
             "por_handoff_pack": "rglob of a design folder for packing; no run folder",
             "gfx_cpic_convert": "reads only the combat-class shots named by por-observed-screen-class.json (owner-attributed); mentions shots/ only",
             "por_encounter_events": "cites shots (three abnormal-*) as hand-recorded evidence and hashes the cited files; reads no pixels and attributes nothing",
             "gfx_a2b_view_diff": "mentions shots/ only as an output location; reads PoR survey captures, no abnormal-* names",
             "gfx_a2c_dos_por": "mentions shots/ only as the DOS screenshot location it compares; no abnormal-* names",
             "gfx_a4_inventory": "mentions shots/ only in paths it lists; reads no pixels of abnormal shots",
             "gfx_dos_backdrop": "mentions shots/ only as DOS screenshot location; no abnormal-* names",
             "gfx_p11_dos_score": "scores DOS screenshots under frua-dos-shots/ against model renders; no abnormal-* names",
             "gfx_p2_event_pictures": "mentions shots/ only in paths it cites; no abnormal-* names",
             "por_frua_dos": "drives the DOS runner and writes screenshots under frua-dos-shots/; no abnormal-* names",
             "por_route_compare": "classifies only the route-walk shots named by its records.jsonl; no abnormal-* names",
             "gfx_q1_area7_diag": "reads the five named T15e area-7 DOS screenshots under frua-dos-shots/T15e; no abnormal-* names",
             "gfx_dungcom_dos_compare": "mentions frua-dos-shots/ only in its usage string; reads only the --shot file it is given",
             "gfx_dungcom_pack": "abnormal-* appears only in a comment citing an OBSERVED PoR shot; reads no shot"}


class Refusal(Exception):
    """A named refusal: an argument, an output folder, a missing run, install or stored file."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _rel(path: Path) -> str:
    """A path relative to the repository (never absolute). Outside the repository: the folder name."""
    try:
        return path.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return "external/" + path.name


def find_line(path: Path, text: str) -> Optional[int]:
    """1-based line of the first line of path that contains text, or None."""
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if text in line:
            return i
    return None


def code_evidence(path: Path) -> Dict[str, Any]:
    """AST scan of one tool: named-shot readers called, and abnormal or .png string constants (docstrings
    excluded). A call is an identifier in READ_FUNCS used as a name or an attribute."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    doc_ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant):
                doc_ids.add(id(body[0].value))
    funcs = set()
    strings: List[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in READ_FUNCS:
            funcs.add(node.id)
        elif isinstance(node, ast.Attribute) and node.attr in READ_FUNCS:
            funcs.add(node.attr)
        elif isinstance(node, ast.FunctionDef) and node.name in READ_FUNCS:
            funcs.add(node.name)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in doc_ids:
            # Path-shaped constants only: no whitespace, and a shots/, abnormal-* or .png form.
            # Report prose that happens to contain these words is not a file reference.
            if PATH_STRING_RE.search(node.value) and not re.search(r"\s", node.value):
                strings.append(node.value)
    return {"named_or_frame_readers": sorted(funcs),
            "abnormal_or_png_strings": sorted(set(strings))}


def scan_tools(tools_dir: Path) -> Dict[str, Any]:
    """Top-level tools that mention abnormal names, the owner/screen tools, or a shots/ folder."""
    pats = {"abnormal-name": re.compile(r"abnormal[-_*]"),
            "owner-tool": re.compile(r"run_shots|por_observed_screen_class|por_abnormal_shot_owner"),
            "shots-folder": re.compile(r"shots/|\"shots\"|'shots'")}
    hits: Dict[str, Dict[str, int]] = {}
    for path in sorted(tools_dir.glob("*.py")):
        name = path.stem
        if name == Path(__file__).stem:
            continue
        text = path.read_text(encoding="utf-8")
        counts = {k: len(p.findall(text)) for k, p in pats.items()}
        if any(counts.values()):
            hits[name] = {k: v for k, v in counts.items() if v}
    curated = {r["tool"] for r in READERS} | set(UNRELATED)
    return {"patterns": {k: p.pattern for k, p in pats.items()},
            "flagged": hits,
            "uncurated": sorted(t for t in hits if t not in curated)}


def inventory(tools_dir: Path) -> List[Dict[str, Any]]:
    rows = []
    for r in READERS:
        path = tools_dir / (r["tool"] + ".py")
        if not path.is_file():
            raise Refusal("curated reader %s is missing" % r["tool"])
        anchors = []
        for label, text in r["anchors"]:
            anchors.append({"label": label, "text": text, "line": find_line(path, text)})
        # A superseded (historical) text is good news when it is gone: gone True means the tool no longer has it.
        superseded = [{"label": label, "text": text, "line": find_line(path, text), "gone": find_line(path, text) is None}
                      for label, text in r.get("superseded", [])]
        ev = code_evidence(path)
        rows.append(dict(r, file="tools/%s.py" % r["tool"], anchors=anchors, code=ev, superseded=superseded,
                         anchors_missing=sum(1 for a in anchors if a["line"] is None)))
    return rows


# ---------------------------------------------------------------------------
# Plane 2 from the install GEO block (por_map.decode_gen1_geo), checked against por_ceiling_walked
# ---------------------------------------------------------------------------

def plane2_reader(install: Path) -> Callable[[str, int, int], int]:
    cache: Dict[str, Tuple[List[Dict[str, Any]], bytes]] = {}
    checks = {"checked": 0, "mismatch": 0}

    def value(block: str, x: int, y: int) -> int:
        if block not in cache:
            raw, _ = pvg.load_geo_block(install, block)
            cache[block] = (pm.decode_gen1_geo(raw), raw[2:])
        cells, body = cache[block]
        v = cells[y * pm.GRID_W + x]["planes"][2]
        checks["checked"] += 1
        if v != pcw.plane2_of(body, x, y):
            checks["mismatch"] += 1
        return v

    value.checks = checks  # type: ignore[attr-defined]
    return value


# ---------------------------------------------------------------------------
# One run: the chains, the abnormal files, both attribution rules, the frame readings
# ---------------------------------------------------------------------------

def _listed_in_events(records: List[Dict[str, Any]]) -> List[str]:
    """Abnormal names that events.json lists in a recovery block (failed chains list none)."""
    names = []
    for rec in records:
        rv = rec.get("recovery")
        if not isinstance(rv, dict):
            continue
        if isinstance(rv.get("png"), dict) and rv["png"].get("file"):
            names.append(rv["png"]["file"])
        for item in rv.get("after_pngs") or []:
            if isinstance(item, dict) and item.get("file"):
                names.append(item["file"])
    return sorted(set(n for n in names if "abnormal" in n))


def run_truth(runs_root: Path, name: str, value: Callable[[str, int, int], int],
              refs: Dict[str, bytes]) -> Dict[str, Any]:
    run = runs_root / name
    doc = pogo.read_events(run)
    records = doc["records"]
    by_index = {int(r["index"]): r for r in records}
    chains = pogo.build_chains(run, records)
    files = pogo.list_abnormal(run)
    pogo.assign_files(files, chains)
    first = pocs.abnormal_first_record(records)

    def p2(idx: Optional[int]) -> Optional[int]:
        if idx is None or idx not in by_index:
            return None
        r = by_index[idx]
        return value(r["block"], int(r["x"]), int(r["y"]))

    def status(idx: Optional[int]) -> Optional[str]:
        return None if idx is None or idx not in by_index else by_index[idx].get("status")

    rows = []
    for f in files:
        frame = pocs.decode_frame(run / f["file"])
        classifier = fullscreen = None
        if frame is not None:
            classifier = pocs.classify_frame(frame, refs)["class"]
            fullscreen = t97.fullscreen_test(t97.frame_features(frame))
        owner = f["owner_record"]
        rows.append({
            "run": name, "file": f["file"], "nn": f["nn"], "label": f["label"],
            "true_owner": owner, "true_method": f["method"], "true_plane2": p2(owner),
            "true_owner_status": status(owner),
            "first_abnormal_record": first, "first_plane2": p2(first),
            "rule_a_changed": (owner is not None and first is not None and owner != first),
            "classifier": classifier, "fullscreen_features": fullscreen,
            "sha256": f["sha256"][:16],
        })
    listed = _listed_in_events(records)
    return {"run": name, "records": len(records), "record_indices": sorted(by_index),
            "chains": [{"record": c["record"], "n": c["n"], "outcome": c["outcome"],
                        "plane2": p2(c["record"]), "status": c["status"], "start": (c["start"] or {}).get("source")}
                       for c in chains],
            "first_abnormal_record": first, "abnormal_files": len(files),
            "listed_in_events_json": listed, "files": rows,
            "_records": records}


# ---------------------------------------------------------------------------
# Named shots (for the claims): the shots a tool selects, with SHA check and abnormal flag
# ---------------------------------------------------------------------------

def named_shots(run_name: str, run: Path, records: List[Dict[str, Any]], value: Callable[[str, int, int], int],
                keys: Sequence[str], pick: Callable[[Dict[str, Any]], bool]) -> List[Dict[str, Any]]:
    out = []
    for rec in records:
        if not pick(rec):
            continue
        p2 = value(rec["block"], int(rec["x"]), int(rec["y"]))
        for key in keys:
            png = pcw._png_of(rec, key)
            if png is None:
                continue
            try:
                pcw.read_shot(run, png)
                sha_ok = True
            except pcw.Refusal:
                sha_ok = False
            out.append({"run": run_name, "record": rec.get("index"), "status": rec.get("status"),
                        "reason": rec.get("reason"), "key": key, "file": png["file"], "plane2": p2,
                        "abnormal": png["file"].startswith(ABN_PREFIX), "sha_ok": sha_ok})
    return out


def _claim(cid: str, text: str, doc: str, tool: str, shots: List[Dict[str, Any]],
           expected: Optional[int], extra: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    n = len(shots)
    abnormal = sum(1 for s in shots if s["abnormal"])
    unverified = sum(1 for s in shots if not s["sha_ok"])
    if abnormal:
        verdict = "AT RISK"
    elif unverified:
        verdict = "AT RISK (shot missing or SHA differs from events.json)"
    elif expected is not None and n != expected:
        verdict = "CHANGED (count differs from the doc)"
    else:
        verdict = "SAFE"
    out = {"id": cid, "claim": text, "doc": doc, "tool": tool, "expected": expected, "computed": n,
           "named_shots": n - abnormal, "abnormal_shots": abnormal, "sha_unverified": unverified,
           "verdict": verdict, "shots": shots}
    if extra:
        out.update(extra)
    return out


def _stored_check(entry: Optional[Tuple[str, Optional[Dict[str, Any]]]],
                  exposure_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compare one stored screen-class JSON with the owner rule. entry = (repo-relative name, parsed JSON or None)."""
    name, doc = entry if entry is not None else (None, None)
    out: Dict[str, Any] = {"file": name, "present": doc is not None, "computed": 0, "stale_rows": 0,
                           "unmatched_rows": 0, "stale_by_value": {}, "stale": [], "stored_schema": None,
                           "stored_tool": None, "schema_version": None, "verdict": "NOT FOUND"}
    if doc is None:
        return out
    truth_owner = {(r["run"], r["file"]): (r["true_owner"], r["true_plane2"]) for r in exposure_rows}
    rows = [s for s in doc.get("shots", []) if "abnormal" in str(s.get("file", ""))]
    stale, unmatched, by_val = [], 0, Counter()
    for s in rows:
        key = (s.get("run"), s.get("file"))
        if key not in truth_owner:
            unmatched += 1
            continue
        owner, p2 = truth_owner[key]
        if s.get("index") != owner:
            stale.append({"run": s.get("run"), "file": s.get("file"), "stored_owner": s.get("index"),
                          "true_owner": owner, "stored_value": s.get("value"), "true_value": p2})
            by_val[(s.get("value"), p2)] += 1
    out.update(computed=len(rows), stale_rows=len(stale), unmatched_rows=unmatched,
               stale_by_value={"%s -> %s" % k: v for k, v in sorted(by_val.items(), key=lambda kv: str(kv[0]))},
               stale=stale, stored_schema=doc.get("schema"), stored_tool=doc.get("tool"),
               schema_version=doc.get("schema_version"), verdict="STALE" if stale else "CURRENT")
    return out


def c6_verdict(current: Dict[str, Any], pre: Dict[str, Any]) -> str:
    """C6 verdict for the current stored file. RESOLVED when the current file is clean and the pre-T910 copy
    still carries the old owners (the file was regenerated by the fixed tool, T9.12)."""
    if not current["present"]:
        return "NOT FOUND"
    if current["stale_rows"]:
        return "STALE"
    if pre["present"] and pre["stale_rows"]:
        return "RESOLVED (regenerated T9.12)"
    return "CURRENT"


def build_claims(runs_root: Path, truths: Dict[str, Dict[str, Any]], value: Callable[[str, int, int], int],
                 stored_docs: Dict[str, Optional[Tuple[str, Optional[Dict[str, Any]]]]],
                 readers: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    def recs(name: str) -> List[Dict[str, Any]]:
        return truths[name]["_records"]

    def rp(name: str) -> Path:
        return runs_root / name

    # C1: plane-2 141 -> PIC block 4. picture_match (ok cells, AFTER and AFTER-KEYS) and picture_failed
    # (failed target records, AFTER and AFTER-KEYS), as those tools select them (events.json names only).
    pm_141: List[Dict[str, Any]] = []
    pf_141: List[Dict[str, Any]] = []
    for name in RUNS:
        pm_141 += [s for s in named_shots(name, rp(name), recs(name), value, pim.FRAME_SHOTS,
                                           lambda r: r.get("status") == "ok") if s["plane2"] == 141]
        pf_141 += [s for s in named_shots(name, rp(name), recs(name), value, ("after", "after_keys"),
                                           lambda r: r.get("status") == "failed" and r.get("reason") in pmf.FAILED_REASONS)
                   if s["plane2"] == 141 and name in PICTURE_FAILED_DOC_RUNS]
    c1a = _claim("C1a", "141 -> PIC block 4: picture_match, 2 shots (AFTER and AFTER-KEYS of ok cells)",
                 "docs/por-event-picture-match.md", "por_event_picture_match", pm_141, 2)
    c1b = _claim("C1b", "141 -> PIC block 4: picture_failed, 2 shots (failed targets, doc run set)",
                 "docs/por-event-picture-match-failed.md", "por_event_picture_match_failed", pf_141, 2)

    # C2: 143 picture evidence in ev-reload1 records 33 and 40 (picture_failed, doc run set).
    pf_143 = [s for s in named_shots("ev-reload1", rp("ev-reload1"), recs("ev-reload1"), value, ("after", "after_keys"),
                                     lambda r: r.get("status") == "failed" and r.get("reason") in pmf.FAILED_REASONS)
              if s["plane2"] == 143]
    t97_143 = [s for s in named_shots("ev-t97", rp("ev-t97"), recs("ev-t97"), value, ("after", "after_keys"),
                                      lambda r: r.get("status") == "failed" and r.get("reason") in pmf.FAILED_REASONS)
               if s["plane2"] == 143]
    c2 = _claim("C2", "143 picture evidence in ev-reload1, records 33 and 40 (AFTER shots of failed targets)",
                "docs/por-event-picture-match-failed.md", "por_event_picture_match_failed", pf_143, 2,
                {"scope_note": "the doc run set excludes ev-t97; that run holds one more failed 143 (record 1, cell001-after) which a default run would add"})
    c2["ev_t97_failed_143_named"] = [{"file": s["file"], "record": s["record"], "abnormal": s["abnormal"]} for s in t97_143]

    # C3: the ceiling tool. Which shots feed its colour tallies, and does it read any unnamed file?
    cw_all: List[Dict[str, Any]] = []
    for name in RUNS:
        cw_all += named_shots(name, rp(name), recs(name), value, ("baseline", "after", "after_keys"),
                              lambda r: True)
    after_keys_n = sum(1 for s in cw_all if s["key"] == "after_keys")
    c3 = _claim("C3", "ceiling colour: the tallies use the AFTER shot; AFTER-KEYS is read but not tallied; no unnamed file is read",
                "docs/por-ceiling-outcomes.md", "por_ceiling_walked", cw_all, None,
                {"after_keys_read": after_keys_n,
                 "after_keys_in_tallies": 0,
                 "tally_source": "AFTER only (por_ceiling_walked: e[\"after\"][a] += 1)"})
    c3["verdict"] = "SAFE" if c3["abnormal_shots"] == 0 and c3["sha_unverified"] == 0 else c3["verdict"]

    # C4: the text walks. No PNG is read by the three text tools; RAM dumps named in events.json are used.
    ram_refs: List[str] = []
    for name in RUNS:
        for rec in recs(name):
            stack = [rec]
            while stack:
                cur = stack.pop()
                if isinstance(cur, dict):
                    if isinstance(cur.get("file"), str) and cur["file"].startswith("ram/"):
                        ram_refs.append(cur["file"])
                    stack.extend(cur.values())
                elif isinstance(cur, list):
                    stack.extend(cur)
    ram_abn = sum(1 for f in ram_refs if "abnormal" in f)
    text_tools = ["por_observed_text_table", "por_observed_text_table_a1", "por_text_gate"]
    by_tool = {x["tool"]: x for x in readers}
    png_reads = {t: sorted(set(by_tool[t]["code"]["named_or_frame_readers"]) & PNG_READERS) for t in text_tools}
    c4 = {"id": "C4", "claim": "text-table walks (por_observed_text_table, _a1, por_text_gate): no unnamed file; RAM dumps named in events.json",
          "doc": "docs/por-observed-text-table.md", "tool": ", ".join(text_tools),
          "expected": None, "computed": len(ram_refs), "named_shots": None, "abnormal_shots": ram_abn,
          "sha_unverified": None,
          "verdict": "SAFE" if ram_abn == 0 and not any(png_reads.values()) else "AT RISK",
          "shots": [], "ram_refs": len(ram_refs), "ram_refs_abnormal": ram_abn,
          "png_readers_in_code": png_reads}

    # C5: the t97 check's Result 2 (the abnormal-01 frame and the first-abnormal attribution).
    exposure_rows = [row for name in RUNS for row in truths[name]["files"]]
    pos = [r for r in exposure_rows if r["fullscreen_features"]]
    pos_changed = [r for r in pos if r["rule_a_changed"]]
    c5 = {"id": "C5", "claim": "t97 Result 2: the abnormal-01 key-try shots belong to record 1 of ev-t97 (plane-2 143); fullscreen positives are on stuck records",
          "doc": "docs/por-event-t97-check.md", "tool": "por_event_t97_check (via run_shots)",
          "expected": None, "computed": len(pos), "named_shots": None,
          "abnormal_shots": sum(1 for r in pos if r["file"].startswith(ABN_PREFIX)), "sha_unverified": None,
          "verdict": "CHANGED" if pos_changed else "SAFE",
          "shots": [], "fullscreen_abnormal_positive_files": len(pos),
          "fullscreen_positive_owner_changed": len(pos_changed),
          "fullscreen_positive_by_plane2": _pair_counts(pos_changed),
          "fullscreen_positive_owners_failed": sum(1 for r in pos if str(r["true_owner_status"] or "").startswith("failed")),
          "abnormal_files_owner_changed": sum(1 for r in exposure_rows if r["rule_a_changed"])}

    # C6: the stored screen-class JSON against the owner rule (it is the input of por_observed_events).
    # Two files are reported: the current one (regenerated by the fixed tool at T9.12) and the pre-T910 copy
    # kept beside it. The current file is the one the verdict is about.
    c6 = {"id": "C6", "claim": "the stored screen-class JSON (data/work) carries the owner of each abnormal file",
          "doc": "docs/por-observed-screen-class.md (T9.10 section; T9.12 paths)", "tool": "por_observed_screen_class (stored output)",
          "expected": None, "computed": 0, "named_shots": None, "abnormal_shots": 0, "sha_unverified": None,
          "verdict": "NOT FOUND", "shots": []}
    cur = _stored_check(stored_docs.get("current"), exposure_rows)
    pre = _stored_check(stored_docs.get("pre_t910"), exposure_rows)
    c6.update(computed=cur["computed"], abnormal_shots=cur["computed"], stale_rows=cur["stale_rows"],
              unmatched_rows=cur["unmatched_rows"], stale_by_value=cur["stale_by_value"],
              stored_schema=cur["stored_schema"], stored_tool=cur["stored_tool"],
              verdict=c6_verdict(cur, pre), current=cur, pre_t910=pre)
    c6["shots"] = [{"run": x["run"], "file": x["file"], "stored_owner": x["stored_owner"],
                    "true_owner": x["true_owner"]} for x in cur["stale"]]

    # C7: the picture_failed docstring and doc say unlisted abnormal-NN shots are not used. Check what
    # events.json lists: failed chains list none; a recovered chain lists its own files.
    listed = {name: truths[name]["listed_in_events_json"] for name in RUNS}
    c7 = {"id": "C7", "claim": "unlisted abnormal-NN shots (ev-geo2-9) are not in events.json, so they are not judged",
          "doc": "docs/por-event-picture-match-failed.md", "tool": "por_event_picture_match_failed",
          "expected": None, "computed": sum(len(v) for v in listed.values()),
          "named_shots": None, "abnormal_shots": sum(len(v) for v in listed.values()), "sha_unverified": None,
          "verdict": "CONFIRMED (not listed for failed chains; ev-geo2-9 lists none)" if not listed["ev-geo2-9"] else "CHANGED",
          "shots": [], "listed_by_run": {k: v for k, v in listed.items() if v}}
    return [c1a, c1b, c2, c3, c4, c5, c6, c7]


def _pair_counts(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    out: Counter = Counter()
    for r in rows:
        out["%s -> %s" % (r["first_plane2"], r["true_plane2"])] += 1
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------
# Exposure tables
# ---------------------------------------------------------------------------

def exposure(truths: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    rows = [row for name in truths for row in truths[name]["files"]]
    by_run = {}
    for name in truths:
        mine = truths[name]["files"]
        by_run[name] = {
            "abnormal_files": len(mine),
            "first_abnormal_record": truths[name]["first_abnormal_record"],
            "owner_records": dict(sorted(Counter(str(r["true_owner"]) for r in mine).items())),
            "rule_a_changed_files": sum(1 for r in mine if r["rule_a_changed"]),
            "changed_pairs": _pair_counts([r for r in mine if r["rule_a_changed"]]),
        }
    values: Dict[str, Dict[str, int]] = {}
    for r in rows:
        for key, val in (("true_owner_files", r["true_plane2"]), ("rule_a_files", r["first_plane2"])):
            values.setdefault(str(val), {"true_owner_files": 0, "rule_a_files": 0, "rule_a_changed_in": 0,
                                         "rule_a_changed_out": 0})[key] += 1
        if r["rule_a_changed"]:
            values[str(r["true_plane2"])]["rule_a_changed_in"] += 1
            values[str(r["first_plane2"])]["rule_a_changed_out"] += 1
    return {"files_total": len(rows), "files_changed": sum(1 for r in rows if r["rule_a_changed"]),
            "by_run": by_run, "by_plane2": dict(sorted(values.items(), key=lambda kv: int(kv[0]) if kv[0].isdigit() else -1)),
            "files": rows}


# ---------------------------------------------------------------------------
# The fixes (recommendations; nothing here is applied by this tool)
# ---------------------------------------------------------------------------

FIXES = [
    "APPLIED (T9.12). por_event_t97_check: change the comment at `# The record the shot is named for`, the column label "
    "`yes (first abnormal record)` and the output prose `run_shots attributes them to the first abnormal record` "
    "to the owner rule, and add a T9.9 supersession note to the Result 2 of docs/por-event-t97-check.md "
    "(the abnormal-01 frame is record 3's own chain, byte-identical to cell 3's AFTER shot). Numbers in the "
    "code path are already owner-based, so only the wording and the doc change.",
    "APPLIED (T9.12). Regenerate data/work/por-observed-screen-class/observed-screen-class.json: the stored file still gives the "
    "pre-T9.10 owners (record 27 for ev-reload1, record 1 for ev-t228q). Do this before por_observed_events is "
    "run with --screen-class on that file.",
    "Make the screen-class JSON state how each abnormal row was attributed (owner_method per row), and have "
    "por_observed_events refuse a screen file whose abnormal rows carry no owner method (today it checks only "
    "the tool name, por_observed_events.py `if doc.get(\"tool\") != SCREEN_TOOL:`).",
    "Route every reader of unnamed abnormal files through one owner function (por_abnormal_shot_owner), and keep "
    "abnormal_first_record for comparison only. A lint in tests should fail on a new reader that uses it for "
    "attribution.",
    "Root cause (writers, not readers): por_explore.py `number = self.recoveries + 1` and por_event_probe.py "
    "`rel = f\"shots/abnormal-{number:02d}.png\"` name a chain by a counter that does not advance on a failed chain. "
    "Name the chain files by record index in a new run; do not rename files in the existing runs.",
    "por_event_picture_match_failed and its doc: keep the rule (unlisted names are not used; confirmed by C7), and "
    "add a guard that refuses a selected name starting with shots/abnormal-. Record the run set in the doc "
    "(10 runs; ev-t97 excluded, which adds a failed 143 and 140 by default).",
    "No published picture or ceiling claim changes (C1, C2, C3, C4 SAFE). The changes are the t97 Result 2, the "
    "stored screen JSON and the wording of the T9.8 notes.",
]

LIMITS = [
    "Counts are of files and records in the runs read. They are not game behaviour; no rule of the game is asserted.",
    "The owner rule is the T9.9 rule (docs/por-abnormal-shot-owner.md). Its key-file owners are an mtime inference, "
    "not a byte match.",
    "The first-abnormal rule is the T9.8 rule, reproduced here from the code it was written in (abnormal_first_record).",
    "The fullscreen reading is features (a) to (d) of the t97 check, without its picture test (e).",
    "The screen-class classifier readings are the shared hypothesis classifier, fitted to a few shots.",
    "Scope: the eleven runs named in the task. Other run folders under the runs root are not read by this audit.",
    "playable: false. Nothing here is a game rule, a conversion, or a runtime result of this session.",
]


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def build(runs_root: Path, run_names: Sequence[str], install: Path, stored_path: Optional[Path],
          tools_dir: Path, stored_pre_path: Optional[Path] = None) -> Dict[str, Any]:
    if not install.is_dir():
        raise Refusal("install folder is missing (plane 2 comes from its GEO block)")
    for name in run_names:
        if not (runs_root / name / "events.json").is_file():
            raise Refusal("run folder %s has no events.json under the runs root" % name)
    readers = inventory(tools_dir)
    refs, ref_meta = pocs.build_refs(runs_root)
    value = plane2_reader(install)
    truths = {name: run_truth(runs_root, name, value, refs) for name in run_names}
    # Stored screen-class files: the current one (C6 verdict) and the pre-T910 copy (kept for the record).
    stored_docs: Dict[str, Optional[Tuple[str, Optional[Dict[str, Any]]]]] = {}
    for key, path in (("current", stored_path), ("pre_t910", stored_pre_path)):
        if path is None:
            continue
        doc = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
        stored_docs[key] = (_rel(path), doc)
    claims = build_claims(runs_root, truths, value, stored_docs, readers)
    c6 = next(c for c in claims if c["id"] == "C6")
    runs_out = []
    for name in run_names:
        t = dict(truths[name])
        t.pop("_records", None)
        runs_out.append(t)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "label": LABEL, "status": STATUS,
        "playable": PLAYABLE,
        "question": ("Which readers of the unnamed shots/abnormal-NN*.png files attribute them to a record, by what "
                     "rule, and what do the published picture, ceiling and text claims rest on?"),
        "scope": {"runs": list(run_names), "install_folder": install.name,
                  "plane2_source": "por_map.decode_gen1_geo of the install GEO block, checked against por_ceiling_walked.plane2_of",
                  "plane2_checks": dict(value.checks),  # type: ignore[attr-defined]
                  "picture_failed_doc_runs": [r for r in run_names if r in PICTURE_FAILED_DOC_RUNS],
                  "reference_shots": ref_meta},
        "readers": readers,
        "scan": scan_tools(tools_dir),
        "unrelated_matches": UNRELATED,
        "runs": runs_out,
        "exposure": exposure(truths),
        "claims": claims,
        "stored_outputs": [{"file": c6[key]["file"], "tool": c6[key]["stored_tool"],
                            "schema_version": c6[key]["schema_version"],
                            "verdict": c6["verdict"] if key == "current" else c6[key]["verdict"]}
                           for key in ("current", "pre_t910") if c6[key]["file"] is not None],
        "fixes": FIXES,
        "limits": LIMITS,
    }


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

_ABS_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|(?<![A-Za-z0-9])/(?:c|g|home|Users|tmp)/", re.I)


def _cell(v: Any) -> str:
    return "-" if v is None or v == "" else str(v)


def render_md(doc: Dict[str, Any]) -> str:
    L = [
        "# Abnormal-shot consumers audit (T9.11): who reads the unnamed abnormal-NN files, and by what rule",
        "",
        "Status: HYPOTHESIS. `playable: false`. Written by `%s`; schema `%s` v%d. Nothing is re-run: no other tool is "
        "executed, no emulator is started." % (TOOL, SCHEMA, SCHEMA_VERSION),
        "",
        "Question: %s" % doc["question"],
        "",
        "Runs: %s. Install folder: %s (read only; plane 2 from its GEO block). Digests are the first 16 hex digits "
        "of SHA-256." % (", ".join(doc["scope"]["runs"]), doc["scope"]["install_folder"]),
        "",
        "## Verdict in one line",
        "",
    ]
    cl = {c["id"]: c for c in doc["claims"]}
    ex = doc["exposure"]
    L += [
        "The four picture, ceiling and text claims (C1 to C4) read named shots only: %s. The first-abnormal rule would "
        "change the owner of %d of %d abnormal files (C5: %d fullscreen positives change plane-2 value). The t97 check's "
        "wording of that rule is corrected to the owner rule (T9.12). The stored screen-class JSON: the regenerated file "
        "has %s stale rows (C6: %s); its pre-T910 copy has %s (%s)."
        % (", ".join("%s %s" % (k, cl[k]["verdict"].split(" (")[0]) for k in ("C1a", "C1b", "C2", "C3", "C4")),
           ex["files_changed"], ex["files_total"], cl["C5"]["fullscreen_positive_owner_changed"],
           _cell(cl["C6"]["current"]["stale_rows"]), cl["C6"]["verdict"],
           _cell(cl["C6"]["pre_t910"]["stale_rows"]), cl["C6"]["pre_t910"]["verdict"]),
        "",
        "## Tools (inventory)",
        "",
        "| tool | role | (a) reads unnamed abnormal-* files? | (b) attribution rule (function, line) | (c) feeds / claims (docs) | verdict |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for r in doc["readers"]:
        anchors = "; ".join("`%s` (line %s)" % (a["text"], a["line"] if a["line"] else "null") for a in r["anchors"])
        feeds = "; ".join(r["feeds"])
        L.append("| `%s` | %s | %s | %s. Cited: %s | %s | %s |" % (
            r["tool"], r["role"], r["reads_unnamed"], r["rule"], anchors, feeds, r["verdict"]))
    L += ["", "Code evidence (AST, docstrings excluded): named or frame readers called, and abnormal or .png strings.", "",
          "| tool | readers called | abnormal or .png strings |", "| --- | --- | --- |"]
    for r in doc["readers"]:
        L.append("| `%s` | %s | %s |" % (r["tool"], ", ".join(r["code"]["named_or_frame_readers"]) or "-",
                                       "; ".join(r["code"]["abnormal_or_png_strings"]) or "-"))
    L += ["", "Flagged by the scan (%s): %d tools. Uncurated (warnings): %s." % (
        ", ".join("`%s`" % k for k in doc["scan"]["patterns"]), len(doc["scan"]["flagged"]),
        ", ".join(doc["scan"]["uncurated"]) or "none"),
          "", "Unrelated matches (listed, not readers of event-probe runs): " +
          "; ".join("`%s` (%s)" % (k, v) for k, v in doc["unrelated_matches"].items()), ""]
    L += ["## Claims: safe, at risk, or changed", "",
          "| claim | published statement (doc) | tool | expected | computed | named | abnormal | SHA unverified | verdict |",
          "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for c in doc["claims"]:
        L.append("| %s | %s (%s) | `%s` | %s | %s | %s | %s | %s | %s |" % (
            c["id"], c["claim"], c["doc"], c["tool"], _cell(c["expected"]), _cell(c["computed"]),
            _cell(c["named_shots"]), _cell(c["abnormal_shots"]), _cell(c["sha_unverified"]), c["verdict"]))
    L += [""]
    for c in doc["claims"]:
        if c["id"] == "C1a" or c["id"] == "C1b" or c["id"] == "C2":
            L += ["%s shots:" % c["id"], "", "| run | record | status | key | file | plane-2 | abnormal | SHA ok |",
                  "| --- | ---: | --- | --- | --- | ---: | --- | --- |"]
            for s in c["shots"]:
                L.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (s["run"], s["record"], s["status"], s["key"],
                                                                      s["file"], s["plane2"], s["abnormal"], s["sha_ok"]))
            if c["id"] == "C2" and c.get("ev_t97_failed_143_named"):
                L.append("")
                L.append("Note (C2): %s" % c.get("scope_note", ""))
            L.append("")
    c3 = cl["C3"]
    L += ["C3: AFTER-KEYS shots read by the ceiling tool: %d; tallied: %d. Tally source: %s." % (
        c3["after_keys_read"], c3["after_keys_in_tallies"], c3["tally_source"]), ""]
    c4 = cl["C4"]
    L += ["C4: RAM dump references in events.json: %d, of which abnormal: %d. PNG readers in the three text tools' code: %s."
          % (c4["ram_refs"], c4["ram_refs_abnormal"],
             "; ".join("%s: %s" % (k, ", ".join(v) or "none") for k, v in c4["png_readers_in_code"].items())), ""]
    c5 = cl["C5"]
    L += ["C5 (t97 Result 2): fullscreen positives among the abnormal files (features a to d): %d; of them under a "
          "first-abnormal attribution with a different owner: %d (plane-2 pairs first -> owner: %s); positives whose owner "
          "is a failed record: %d of %d. Abnormal files changed owner in all runs: %d of %d."
          % (c5["fullscreen_abnormal_positive_files"], c5["fullscreen_positive_owner_changed"],
             ", ".join("%s (%d)" % (k, v) for k, v in c5["fullscreen_positive_by_plane2"].items()) or "none",
             c5["fullscreen_positive_owners_failed"], c5["fullscreen_abnormal_positive_files"],
             c5["abnormal_files_owner_changed"], ex["files_total"]), ""]
    c6 = cl["C6"]
    for key, label in (("current", "current (regenerated T9.12)"), ("pre_t910", "pre-T910 copy")):
        s = c6[key]
        L += ["C6 (stored screen-class JSON, %s; `%s`): abnormal rows %s; rows whose owner differs from the owner rule: "
              "%s; stale by value (stored -> true): %s; verdict %s."
              % (label, s["file"] or "not found", _cell(s["computed"]), _cell(s["stale_rows"]),
                 ", ".join("%s (%d)" % (k, v) for k, v in s["stale_by_value"].items()) or "none", s["verdict"]), ""]
    L += ["C6 verdict (current file): %s." % c6["verdict"], ""]
    L += ["## Exposure by run (first-abnormal rule versus the owner rule)", "",
          "| run | abnormal files | first abnormal record | owner records (files) | files whose owner the first-abnormal rule gets wrong | plane-2 pairs (first -> owner) |",
          "| --- | ---: | ---: | --- | ---: | --- |"]
    for name, b in ex["by_run"].items():
        L.append("| %s | %d | %s | %s | %d | %s |" % (
            name, b["abnormal_files"], _cell(b["first_abnormal_record"]),
            ", ".join("%s (%d)" % (k, v) for k, v in b["owner_records"].items()) or "none",
            b["rule_a_changed_files"], ", ".join("%s (%d)" % (k, v) for k, v in b["changed_pairs"].items()) or "-"))
    L += ["", "By plane-2 value (owner rule versus first-abnormal rule):", "",
          "| plane-2 | files whose true owner has this value | files the first-abnormal rule gives this value | changed in | changed out |",
          "| ---: | ---: | ---: | ---: | ---: |"]
    for v, b in ex["by_plane2"].items():
        L.append("| %s | %d | %d | %d | %d |" % (v, b["true_owner_files"], b["rule_a_files"],
                                                 b["rule_a_changed_in"], b["rule_a_changed_out"]))
    L += ["", "Abnormal files whose owner changes under the owner rule (file rows):", "",
          "| run | file | first-abnormal record (plane-2) | owner (plane-2) | owner status | classifier | fullscreen features |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in ex["files"]:
        if not r["rule_a_changed"]:
            continue
        L.append("| %s | %s | %s (%s) | %s (%s) | %s | %s | %s |" % (
            r["run"], r["file"], r["first_abnormal_record"], r["first_plane2"], r["true_owner"], r["true_plane2"],
            r["true_owner_status"], _cell(r["classifier"]), _cell(r["fullscreen_features"])))
    L += ["", "Unchanged abnormal files: %d of %d (the two rules agree on them)." % (
        ex["files_total"] - ex["files_changed"], ex["files_total"]), ""]
    L += ["## Stored outputs", ""]
    for s in doc["stored_outputs"]:
        L.append("- `%s`: tool `%s`, schema v%s, verdict %s." % (s["file"], s["tool"], s["schema_version"], s["verdict"]))
    L += ["", "## Recommended fixes (items marked APPLIED were done at T9.12; the rest are not applied)", ""]
    L += ["%d. %s" % (i + 1, f) for i, f in enumerate(doc["fixes"])]
    L += ["", "## Limits", ""] + ["- %s" % x for x in doc["limits"]] + [""]
    return "\n".join(L)


def check_out(out: Path, runs_root: Path) -> None:
    if not any(p.name == "data" for p in out.resolve().parents):
        raise Refusal("OUT must sit under a folder named data")
    if _within(out, runs_root):
        raise Refusal("OUT must not be inside the runs folder")


def write_outputs(doc: Dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    text_json = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    text_md = render_md(doc)
    for label, text in ((JSON_NAME, text_json), (MD_NAME, text_md)):
        if _ABS_RE.search(text):
            raise Refusal("%s would contain an absolute path; refused" % label)
    (out / JSON_NAME).write_text(text_json, encoding="utf-8")
    (out / MD_NAME).write_text(text_md, encoding="utf-8")


def resolve_install(arg: Optional[str]) -> Path:
    if arg:
        return Path(arg)
    env = os.environ.get(INSTALL_ENV)
    return Path(env) if env else DEFAULT_INSTALL


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Who reads the unnamed abnormal-NN shots, and by what rule (T9.11).")
    parser.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT))
    parser.add_argument("--run", action="append", default=None, help="run folder name (repeatable)")
    parser.add_argument("--install", default=None, help="retail install folder (read only); or OPENUA_POR_INSTALL")
    parser.add_argument("--stored-screen", default=str(DEFAULT_STORED), help="stored screen-class JSON to check")
    parser.add_argument("--stored-screen-pre", default=str(DEFAULT_STORED_PRE),
                        help="pre-T9.10 copy of the stored screen-class JSON (reported beside it)")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    runs_root = Path(args.runs_root)
    out = Path(args.out)
    names = args.run or RUNS
    try:
        check_out(out, runs_root)
        doc = build(runs_root, names, resolve_install(args.install),
                    Path(args.stored_screen) if args.stored_screen else None, HERE,
                    Path(args.stored_screen_pre) if args.stored_screen_pre else None)
    except (Refusal, pogo.Refusal, pocs.Refusal, pcw.Refusal) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("readers %d; claims %s; exposure %d of %d abnormal files change owner" % (
        len(doc["readers"]), ", ".join("%s %s" % (c["id"], c["verdict"].split(" (")[0]) for c in doc["claims"]),
        doc["exposure"]["files_changed"], doc["exposure"]["files_total"]))
    print("wrote %s and %s" % (JSON_NAME, MD_NAME))
    return 0


if __name__ == "__main__":
    sys.exit(main())
