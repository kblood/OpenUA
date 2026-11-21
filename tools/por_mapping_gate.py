#!/usr/bin/env python3
"""Pool of Radiance WALLDEF -> 8X8D mapping gate (slice 8).

Status: HYPOTHESIS-GATE-UNVERIFIED. `playable: false`. This tool reads the
slice-7 manifest `por_index_relation.json` (it never reopens the DOS install)
and applies a fixed set of hard gates to each compared reading. A reading
passes only when every gate count is zero in BOTH populations. The tool names a
reading only when exactly one passes, and even then the result is marked
`gate-candidate-unverified`: it is not bound to any tile and not playable.

Why gates and not a score: each gate is a yes/no property the reading must
satisfy to be drawable from the blocks that were loaded. A weighted score would
let a large pass count hide a hard failure. Non-gate counts (valid, unrouted
zero, valid fraction) are reported but never change the outcome.

Gates (a count of zero is required):

  G1-in-range        reason out-of-range  index >= paired 8X8D item count.
                     Cannot draw any tile of the paired block.
  G2-non-negative    reason below-zero    index < 0 under the reading.
  G3-own-bank        reason other-set-bank  CoK routes the cell to a bank whose
                     8X8D block is not loaded for that record.
  G4-no-bank-0       reason fixed-bank-0  CoK routes the cell to bank 0. This
                     gate is a research ASSUMPTION (firstperson-wall-walk-cok.md
                     3.2 says bank 0 is global UI art), not PoR evidence.

Outcomes:
  unresolved               no reading passes every gate in both populations.
  gate-candidate-unverified exactly one reading passes. Named, still unbound.
  ambiguous                more than one reading passes.

Exit codes: 0 one gate candidate (still unverified); 1 unresolved or ambiguous
(the uncertainty report is the result); 2 refusal (bad or inconsistent input,
output location refused).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

from por_convert import PorSourceError, validate_output_dir

SCHEMA_IN = "openua.por-index-relation"
SCHEMA_OUT = "openua.por-mapping-gate"
VERSION = 1
STATUS_IN = "hypothesis-comparison-unverified"
IN_FILE = "por_index_relation.json"
OUT_JSON = "por_mapping_gate.json"
OUT_MD = "por_mapping_gate_report.md"

CANDIDATE_IDS = ("raw", "cok-set1", "cok-set2", "cok-set3",
                 "subtract-set1", "subtract-set2", "subtract-set3")
POPULATIONS = ("all_applicable", "single_record_blocks")

GATES = (
    {"id": "G1-in-range", "reason": "out-of-range",
     "basis": "an index must name an item of the paired 8X8D block; an index at or "
              "above its item count cannot draw any tile of that block."},
    {"id": "G2-non-negative", "reason": "below-zero",
     "basis": "a negative index names no item."},
    {"id": "G3-own-bank", "reason": "other-set-bank",
     "basis": "the cell is routed to a bank whose 8X8D block is not loaded for this "
              "record under the reading (cok-setS only)."},
    {"id": "G4-no-bank-0", "reason": "fixed-bank-0",
     "basis": "ASSUMPTION from research: CoK bank 0 is global UI art, not dungeon "
              "walls. Cells routed there would draw UI art. Not PoR evidence."},
)
GATE_REASONS = tuple(g["reason"] for g in GATES)
RESULT_KEYS = ("valid",) + GATE_REASONS + ("unrouted-zero",)

NEXT_EVIDENCE = (
    "a decoded PoR LOAD_PIECES operand table that fixes the call set of each WALLDEF "
    "block (the census does not settle it; slice 7 next evidence 1)",
    "a DOS capture or screen showing the tile drawn by one WALLDEF cell with a known "
    "value, record and facet, chosen so that raw, cok-setS and subtract-setS predict "
    "different tiles (slice 7 next evidence 2)",
    "the PoR 8X8D bank layout for set 0 and set 4 at boot (which block each draws from) "
    "and whether PoR applies the CoK Offset step at all",
    "for G4: evidence that PoR draws any dungeon wall cell from the bank the reading "
    "routes to bank 0, or a PoR capture showing UI art in a wall position",
)

LIMITS = (
    "gates are yes/no tests on counts from the slice-7 manifest, not pixel comparisons",
    "no reading is bound to a PoR wall slot, 8X8D tile, texture group or OpenUA art",
    "passing every gate is necessary, not sufficient, for the reading to be the one PoR uses",
    "G4 rests on a research assumption, not PoR evidence; a reading that fails only G4 "
    "is not ruled out",
    "no playable module, no visual equivalence with the DOS game",
)


class GateInputError(Exception):
    """The slice-7 manifest is missing, of the wrong schema, or internally inconsistent."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_population(man: dict, pop: str) -> dict:
    block = man["comparison"].get(pop)
    if not isinstance(block, dict) or not isinstance(block.get("candidates"), dict):
        raise GateInputError("manifest has no comparison population %r" % pop)
    cands = block["candidates"]
    if set(cands) != set(CANDIDATE_IDS):
        raise GateInputError("population %r candidates %s do not match the expected set"
                             % (pop, sorted(cands)))
    for cid in CANDIDATE_IDS:
        c = cands[cid]
        reasons = c.get("reasons")
        if not isinstance(reasons, dict) or not all(isinstance(v, int) and v >= 0
                                                    for v in reasons.values()):
            raise GateInputError("%s/%s reasons are not non-negative integers" % (pop, cid))
        unknown_reasons = set(reasons) - set(RESULT_KEYS)
        if unknown_reasons:
            raise GateInputError("%s/%s has unsupported reason codes %s"
                                 % (pop, cid, sorted(unknown_reasons)))
        scored = c.get("scored_cells")
        if not isinstance(scored, int) or sum(reasons.values()) != scored:
            raise GateInputError("%s/%s reason counts do not sum to scored_cells" % (pop, cid))
        if reasons.get("valid", 0) != c.get("valid"):
            raise GateInputError("%s/%s valid does not match reasons" % (pop, cid))
    return cands


def load_manifest(path: Path) -> tuple[dict, str]:
    """Read the slice-7 manifest once; return (parsed, sha256 of the bytes read)."""
    if not path.is_file():
        raise GateInputError("relation manifest not found")
    data = path.read_bytes()
    try:
        man = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GateInputError("relation manifest is not UTF-8 JSON: %s" % exc)
    if not isinstance(man, dict):
        raise GateInputError("relation manifest is not a JSON object")
    if man.get("schema") != SCHEMA_IN or man.get("version") != VERSION:
        raise GateInputError("relation manifest schema/version is not %s v%d"
                             % (SCHEMA_IN, VERSION))
    if man.get("status") != STATUS_IN:
        raise GateInputError("relation manifest status is not %r" % STATUS_IN)
    if man.get("playable") is not False:
        raise GateInputError("relation manifest must carry playable: false")
    if not isinstance(man.get("comparison"), dict):
        raise GateInputError("relation manifest has no comparison block")
    for pop in POPULATIONS:
        _check_population(man, pop)
    return man, _sha(data)


def gate_row(cell: dict) -> dict:
    """Gate counts for one candidate in one population, and whether it passes."""
    reasons = cell["reasons"]
    counts = {g["id"]: reasons.get(g["reason"], 0) for g in GATES}
    failing = [gid for gid, n in counts.items() if n > 0]
    scored = cell["scored_cells"]
    return {
        "scored_cells": scored,
        "scored_records": cell.get("scored_records", 0),
        "gate_counts": counts,
        "failing_gates": failing,
        "passes": scored > 0 and not failing,
        "valid": reasons.get("valid", 0),
        "unrouted_zero": reasons.get("unrouted-zero", 0),
        "violating_cells": sum(counts.values()),
    }


def evaluate(man: dict) -> dict:
    rows: dict[str, dict] = {}
    for cid in CANDIDATE_IDS:
        per_pop = {}
        for pop in POPULATIONS:
            per_pop[pop] = gate_row(man["comparison"][pop]["candidates"][cid])
        passes_all = all(per_pop[p]["passes"] for p in POPULATIONS)
        rows[cid] = {"populations": per_pop, "passes_all_populations": passes_all}
    passing = [cid for cid in CANDIDATE_IDS if rows[cid]["passes_all_populations"]]
    if not passing:
        status = "unresolved"
    elif len(passing) == 1:
        status = "gate-candidate-unverified"
    else:
        status = "ambiguous"
    return {"candidates": rows, "passing": passing, "status": status}


def build_manifest(man: dict, input_sha: str, outcome: dict) -> dict:
    return {
        "schema": SCHEMA_OUT,
        "version": VERSION,
        "tool": "tools/por_mapping_gate.py",
        "status": "hypothesis-gate-unverified",
        "outcome": outcome["status"],
        "playable": False,
        "binding": "none",
        "input": {"file": IN_FILE, "sha256": input_sha, "schema": SCHEMA_IN,
                  "status": man["status"], "playable": man["playable"]},
        "gates": [dict(g) for g in GATES],
        "populations": list(POPULATIONS),
        "candidates": outcome["candidates"],
        "passing_candidates": outcome["passing"],
        "selection": None,
        "limits": list(LIMITS),
        "next_evidence_needed": list(NEXT_EVIDENCE),
        "diagnostics": [],
    }


def render_report(out: dict) -> str:
    lines = [
        "# Pool of Radiance WALLDEF -> 8X8D mapping gate (slice 8)",
        "",
        "**Status: HYPOTHESIS-GATE-UNVERIFIED. `playable: false`. No binding.**",
        "",
        "Input: the slice-7 manifest `%s` (sha256 `%s`). The DOS install is not reopened."
        % (IN_FILE, out["input"]["sha256"]),
        "",
        "## Outcome: %s" % out["outcome"],
        "",
    ]
    if out["outcome"] == "unresolved":
        lines.append("No reading passes every gate in both populations. The evidence in "
                     "the current files does not select a mapping. This is the result, "
                     "not a failure of the tool.")
    elif out["outcome"] == "gate-candidate-unverified":
        lines.append("Exactly one reading passes: `%s`. It is named as a gate candidate "
                     "only. It is not bound to any tile and not verified against the game."
                     % out["passing_candidates"][0])
    else:
        lines.append("More than one reading passes: %s. Nothing is selected."
                     % ", ".join("`%s`" % c for c in out["passing_candidates"]))
    lines += ["", "## Gates", "", "| Gate | Reason code | Basis |", "| --- | --- | --- |"]
    for g in out["gates"]:
        lines.append("| %s | `%s` | %s |" % (g["id"], g["reason"], g["basis"]))
    for pop in out["populations"]:
        lines += ["", "## Population: %s" % pop, "",
                  "| Reading | G1 out-of-range | G2 below-zero | G3 other-set-bank | "
                  "G4 fixed-bank-0 | Scored cells | Valid | Pass |",
                  "| --- | --: | --: | --: | --: | --: | --: | :-: |"]
        for cid in CANDIDATE_IDS:
            r = out["candidates"][cid]["populations"][pop]
            gc = r["gate_counts"]
            lines.append("| `%s` | %d | %d | %d | %d | %d | %d | %s |" % (
                cid, gc["G1-in-range"], gc["G2-non-negative"], gc["G3-own-bank"],
                gc["G4-no-bank-0"], r["scored_cells"], r["valid"],
                "yes" if r["passes"] else "no"))
    lines += ["", "A reading passes only when it passes in both populations. Non-gate "
              "counts (valid, unrouted zero) are not part of the outcome.", "",
              "## Next evidence needed", ""]
    lines += ["%d. %s" % (i + 1, e) for i, e in enumerate(out["next_evidence_needed"])]
    lines += ["", "## Limits", ""] + ["- %s" % x for x in out["limits"]]
    lines += ["", "Output is deterministic: sorted JSON keys, no timestamps, no absolute paths.", ""]
    return "\n".join(lines)


def write_outputs(man: dict, input_sha: str, out_dir: Path) -> tuple[Path, Path]:
    outcome = evaluate(man)
    out = build_manifest(man, input_sha, outcome)
    out_dir.mkdir(parents=True, exist_ok=True)
    jpath = out_dir / OUT_JSON
    mpath = out_dir / OUT_MD
    jpath.write_text(json.dumps(out, indent=2, sort_keys=True) + "\n",
                     encoding="utf-8", newline="\n")
    mpath.write_text(render_report(out), encoding="utf-8", newline="\n")
    return jpath, mpath


def run(relation: Path, out_dir: Path) -> dict:
    man, sha = load_manifest(relation)
    out_dir = validate_output_dir(relation.parent, out_dir)
    outcome = evaluate(man)
    return {"manifest": build_manifest(man, sha, outcome), "out": out_dir}


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance WALLDEF -> 8X8D mapping gate (slice 8). Reads the "
                    "slice-7 manifest only; binds no reading; playable: false.")
    ap.add_argument("--relation", type=Path, required=True,
                    help="path to por_index_relation.json from tools/por_index_relation.py")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the relation folder; under data/ in the repo)")
    args = ap.parse_args(argv)
    try:
        man, sha = load_manifest(args.relation)
        out_dir = validate_output_dir(args.relation.parent, args.out)
    except (GateInputError, PorSourceError) as exc:
        print("por_mapping_gate: error: %s" % exc, file=sys.stderr)
        return 2
    jpath, mpath = write_outputs(man, sha, out_dir)
    outcome = evaluate(man)
    print("por_mapping_gate: wrote %s and %s" % (jpath.name, mpath.name))
    for cid in CANDIDATE_IDS:
        p = outcome["candidates"][cid]["populations"]["all_applicable"]
        print("por_mapping_gate: %-14s gates failing: %s"
              % (cid, ", ".join(p["failing_gates"]) or "none"))
    print("por_mapping_gate: outcome %s; passing: %s; playable: false, binding: none"
          % (outcome["status"], ", ".join(outcome["passing"]) or "none"))
    return 0 if outcome["status"] == "gate-candidate-unverified" else 1


if __name__ == "__main__":
    sys.exit(main())
