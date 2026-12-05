#!/usr/bin/env python3
"""gfx_q10_ecl_e1.py -- E1 verdict: events matched per ECL block, against the written criterion (round Q, T-Q10).

Goal G-ECL, milestone E1 (docs/por-conversion-plan.md). The written exit criterion, copied and NOT changed:
    "Pick 5 scripted events that appear in the DOS PoR game ... check the decoded text/branches against
     what the game prints. Exit: >=5 held-out events match."

Status: ANALYSIS OF ALREADY-OBSERVED EVIDENCE. ``playable: false``, ``runtime_verified: false``. No game is
run; the copy-protection codeword is never typed or guessed here. Read-only on every input.

Inputs (read-only)
  * the E1 output of tools/ecl_por_e1.py: data/work/ecl-por/e1/ecl-por-e1.json, section framing_check
    (fitted table), rows = one per observed (block, operand offset, text) with exact decode and reach status;
  * the observed text-gate JSON files data/work/por-text/gate-*/text-gate.json, for the cells (runs and
    GEO cell ids) in which each observed string was seen on a before/after RAM dump pair;
  * docs/por-ecl-framing-fit.md, to check (mechanically) whether the framing fit cites any observed text.
    An event is "held-out" here when that fit does not use it.

Unit of "event" used for the verdict (stated, not changed): one distinct ECL print site, i.e. a
(block, operand offset) inside an ECL block that the observed screen text decodes from exactly. Repeated
observations of the same site (other cells, runs, gate files) are one event. The per-block table also
gives the distinct trigger cells and runs, and the verdict is recomputed under the stricter reading
"one event = one ECL block" so the reader can see what changes.

Usage
    python tools/gfx_q10_ecl_e1.py [--e1 PATH] [--gates DIR] [--fit-doc PATH] [--out DIR]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

SCHEMA = "openua.gfx-q10-ecl-e1"
SCHEMA_VERSION = 1
STATUS = "observation-analysis"
CRITERION_TEXT = ("Pick 5 scripted events that appear in the DOS PoR game ... check the decoded "
                  "text/branches against what the game prints. Exit: >=5 held-out events match.")
CRITERION_MIN_EVENTS = 5
FRAMING = "por-fitted"
# match kinds accepted as exact, as tools/ecl_por_e1.py load_observed does (a source without a match key counts)
MATCH_OK = ("full", None)
DEFAULT_E1 = ROOT / "data" / "work" / "ecl-por" / "e1" / "ecl-por-e1.json"
DEFAULT_GATES = ROOT / "data" / "work" / "por-text"
DEFAULT_FIT_DOC = ROOT / "docs" / "por-ecl-framing-fit.md"
DEFAULT_OUT = ROOT / "data" / "work" / "gfx-q10"
# words that would mean the framing fit used observed text (checked case-insensitively)
FIT_OBSERVED_WORDS = ("observed", "on-screen", "screen text", "gate", "text-gate", "por-text")


class E1VerdictError(Exception):
    pass


def load_e1_rows(e1_path: Path) -> list[dict]:
    """The fitted-table rows of tools/ecl_por_e1.py output (one per observed operand)."""
    if not e1_path.exists():
        raise E1VerdictError("E1 output not found: %s (run tools/ecl_por_e1.py first)" % e1_path)
    doc = json.loads(e1_path.read_text(encoding="utf-8"))
    try:
        rows = doc["framing_check"][FRAMING]["rows"]
    except KeyError as exc:
        raise E1VerdictError("E1 output lacks framing_check.%s.rows (%s)" % (FRAMING, exc))
    return list(rows)


def load_gate_docs(gate_root: Path) -> dict[str, dict]:
    """gate directory name -> parsed text-gate.json (sorted by name)."""
    out = {}
    for path in sorted(glob.glob(str(gate_root / "gate-*" / "text-gate.json"))):
        out[os.path.basename(os.path.dirname(path))] = json.loads(Path(path).read_text(encoding="utf-8"))
    return out


def fit_doc_cites_observed(fit_doc: Path) -> Optional[bool]:
    """True when the framing-fit note mentions observed text; None when the note is missing."""
    if not fit_doc.exists():
        return None
    text = fit_doc.read_text(encoding="utf-8").lower()
    return any(re.search(r"\b%s\b" % re.escape(w), text) for w in FIT_OBSERVED_WORDS)


def site_key(row: dict) -> tuple:
    return (row["block"], int(row["operand_offset"]))


def build_events(rows: list[dict], gate_docs: dict[str, dict]) -> dict[tuple, dict]:
    """Distinct ECL print sites with an exact observed decode, with the evidence that names each one."""
    events: dict[tuple, dict] = {}
    for row in rows:
        if not row.get("exact") or not row.get("reached"):
            continue
        key = site_key(row)
        ev = events.setdefault(key, {
            "block": row["block"], "operand_offset": int(row["operand_offset"]),
            "text": row.get("text") or row.get("decoded"), "owner_name": row.get("owner_name"),
            "owner": row.get("owner"), "dynamic_owners": sorted(row.get("dynamic_owners") or []),
            "gate_framings": sorted(row.get("gate_framings") or []),
            "gate_dirs": set(), "cells": set(), "runs": set(), "texts": set(),
        })
        ev["texts"].add(ev["text"])
        ev["gate_dirs"].update(row.get("gate_files") or [])
    # attach the trigger cells and runs from the gate's own string records
    for gdir, doc in gate_docs.items():
        for s in doc.get("strings", []):
            for src in s.get("sources", []):
                if src.get("match") not in MATCH_OK:
                    continue
                key = ("%s#%d" % (src["archive"], int(src["block_id"])), int(src["operand_offset"]))
                ev = events.get(key)
                if ev is None or ev["text"] != s.get("text"):
                    continue
                for cell in s.get("cells", []):
                    ev["cells"].add(cell)
                    ev["runs"].add(cell.split("#")[0])
                ev["gate_dirs"].add(gdir)
    return events


def per_block(events: dict[tuple, dict]) -> dict[str, dict]:
    blocks: dict[str, dict] = defaultdict(lambda: {"events": 0, "texts": set(), "cells": set(),
                                                   "runs": set(), "gate_dirs": set(), "sites": []})
    for (label, off), ev in sorted(events.items()):
        b = blocks[label]
        b["events"] += 1
        b["texts"].update(ev["texts"])
        b["cells"].update(ev["cells"])
        b["runs"].update(ev["runs"])
        b["gate_dirs"].update(ev["gate_dirs"])
        b["sites"].append({"operand_offset": off, "owner_name": ev["owner_name"],
                           "text": ev["text"]})
    out = {}
    for label, b in sorted(blocks.items()):
        out[label] = {"events": b["events"], "distinct_texts": len(b["texts"]),
                      "trigger_cells": len(b["cells"]), "runs": sorted(b["runs"]),
                      "gate_dirs": sorted(b["gate_dirs"]), "sites": b["sites"]}
    return out


def mapping_check(gate_docs: dict[str, dict]) -> list[dict]:
    """Per gate: its ECL block mapping and how many cells matched the text in the mapped block."""
    out = []
    for gdir, doc in gate_docs.items():
        cells = [c for c in doc.get("cells", []) if c.get("compared")]
        mapping = sorted({(m.get("geo_block"), m.get("ecl_block"), m.get("source"))
                          for m in doc.get("ecl_block_mapping", [])})
        full_cells = set()
        for s in doc.get("strings", []):
            for src in s.get("sources", []):
                if src.get("match") in MATCH_OK:
                    full_cells.update(s.get("cells", []))
        out.append({"gate": gdir, "mapping": [list(m) for m in mapping],
                    "cells_compared": len(cells), "cells_with_full_match": len(full_cells)})
    return out


def verdict(events: dict[tuple, dict], blocks: dict[str, dict], fit_cites: Optional[bool]) -> dict:
    n = len(events)
    all_exact = n > 0
    met = n >= CRITERION_MIN_EVENTS and all_exact and fit_cites is False
    strict_blocks = len(blocks)
    return {
        "criterion_text": CRITERION_TEXT,
        "criterion_min_events": CRITERION_MIN_EVENTS,
        "unit": "distinct ECL print site (block, operand offset) with an exact observed decode",
        "events_matched": n,
        "blocks_covered": strict_blocks,
        "held_out_from_framing_fit": (fit_cites is False),
        "branches_checked": False,
        "verdict": "MET" if met else "NOT MET",
        "stricter_reading": {
            "unit": "one event = one ECL block",
            "events_matched": strict_blocks,
            "verdict": "MET" if strict_blocks >= CRITERION_MIN_EVENTS else "NOT MET",
        },
    }


def run(e1_path: Path, gate_root: Path, fit_doc: Path) -> dict:
    rows = load_e1_rows(e1_path)
    gate_docs = load_gate_docs(gate_root)
    events = build_events(rows, gate_docs)
    blocks = per_block(events)
    fit_cites = fit_doc_cites_observed(fit_doc)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "runtime_verified": False,
        "inputs": {"e1": str(e1_path), "gates": str(gate_root), "gate_files": len(gate_docs),
                   "fit_doc": str(fit_doc), "e1_rows": len(rows)},
        "per_block": blocks,
        "mapping_check": mapping_check(gate_docs),
        "events": [{"block": ev["block"], "operand_offset": ev["operand_offset"],
                    "owner_name": ev["owner_name"], "dynamic_owners": ev["dynamic_owners"],
                    "text": ev["text"], "distinct_texts": sorted(ev["texts"]),
                    "trigger_cells": len(ev["cells"]), "runs": sorted(ev["runs"]),
                    "gate_dirs": sorted(ev["gate_dirs"]), "gate_framings": ev["gate_framings"]}
                   for _, ev in sorted(events.items())],
        "fit_doc_cites_observed": fit_cites,
        "verdict": verdict(events, blocks, fit_cites),
    }


def to_markdown(doc: dict) -> str:
    v = doc["verdict"]
    lines = ["# G-ECL E1 verdict (generated by tools/gfx_q10_ecl_e1.py)", "",
             "Status: %s, playable false, runtime_verified false." % doc["status"], "",
             "Criterion (unchanged): %s" % v["criterion_text"], "",
             "| Block | Events (print sites) | Distinct texts | Trigger cells | Runs |",
             "|---|---:|---:|---:|---|"]
    for label, b in doc["per_block"].items():
        lines.append("| %s | %d | %d | %d | %s |" % (label, b["events"], b["distinct_texts"],
                                                    b["trigger_cells"], ", ".join(b["runs"])))
    lines += ["", "Events matched: **%d** (unit: %s). Blocks covered: %d." % (
        v["events_matched"], v["unit"], v["blocks_covered"]),
        "Held out from the framing fit: %s. Branches checked: %s." % (
            v["held_out_from_framing_fit"], v["branches_checked"]),
        "Verdict: **%s**. Stricter reading (one event = one block): %s." % (
            v["verdict"], v["stricter_reading"]["verdict"]), "",
        "## Events", "",
        "Game text is not written here (it is in the JSON, under data/work).", "",
        "| Block | Offset | Owner | Trigger cells | Runs | Gate dirs |", "|---|---:|---|---:|---|---|"]
    for ev in doc["events"]:
        lines.append("| %s | %d | %s | %d | %s | %s |" % (
            ev["block"], ev["operand_offset"], ev["owner_name"], ev["trigger_cells"],
            ", ".join(ev["runs"]), ", ".join(ev["gate_dirs"])))
    lines += ["", "## Gate mapping check", "", "| Gate | ECL mapping (geo, ecl, source) | Cells compared | Cells with full match |",
              "|---|---|---:|---:|"]
    for m in doc["mapping_check"]:
        lines.append("| %s | %s | %d | %d |" % (m["gate"], m["mapping"], m["cells_compared"],
                                                m["cells_with_full_match"]))
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--e1", type=Path, default=DEFAULT_E1)
    ap.add_argument("--gates", type=Path, default=DEFAULT_GATES)
    ap.add_argument("--fit-doc", type=Path, default=DEFAULT_FIT_DOC)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    try:
        doc = run(args.e1, args.gates, args.fit_doc)
    except E1VerdictError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "gfx-q10-ecl-e1.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
                                                  encoding="utf-8")
    (args.out / "gfx-q10-ecl-e1.md").write_text(to_markdown(doc), encoding="utf-8")
    v = doc["verdict"]
    print("events matched %d in %d blocks -> %s (stricter: %s)" % (
        v["events_matched"], v["blocks_covered"], v["verdict"], v["stricter_reading"]["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
