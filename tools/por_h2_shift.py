#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. Binds no wall slot; playable: false.

Tests one hypothesis about the H2 routing shift of tools/por_view_predict.py.

H2-shift (a hypothesis, labelled as one everywhere in this tool): for symbol set s,
a relocated WALLDEF id v names the 8X8D tile at index v - shift_s of the bank block
paired with set s. The predictor assumes shift_s = SYMBOL_SET_FIX[s] (0x2E, 0x74,
0xBA for sets 1, 2, 3). The real shift may differ per (area, set): it may depend on
how many tiles the earlier sets' banks hold, or on the block actually loaded. This
tool assumes neither. It asks which shift the observed cells support.

What it does
  * Runs tools/por_view_predict.run (the same validation, refusals and predicted ids,
    for both off-map modes). A predicted id judged `function` by the predictor (one
    observed packed 8x8 cell in every view) is tested. `mostly` ids are counted and
    left out: they have no unique observed cell.
  * For each tested id in routed set s (by symbol_set_of), lists EVERY candidate
    position (archive, block, tile index) whose packed tile equals the observed cell,
    over the ok blocks of 8X8D{area}.DAX and 8X8D1.DAX, as the predictor searches them.
  * Classifies the id for set s: in-bank (a candidate in the block paired with set s,
    bank status ok), out-of-bank (candidates only in other blocks), or no-candidate.
  * For each in-bank id, shift = id - tile index, one vote per distinct shift. The
    histogram counts ids per shift; the modal shift is the most common one (ties go
    to the smaller shift and are flagged). The predictor's shift is compared with it.
  * Reports bank_tile_counts (tiles per bank block, per set) and the number of tiles
    in the banks of the earlier sets.

What it does NOT claim
  * A modal shift is an observation on one area, not a rule. It binds no wall slot,
    says nothing about passability or art, and does not make the game playable.

Usage
  python tools/por_h2_shift.py EXPLORE_DIR --install DIR --area N \\
      --wd-set1 A --wd-set2 B --wd-set3 C [--out-json F] [--out-md F]

  Nothing is written unless --out-json or --out-md is given. Outputs may not be
  inside the install folder.

Exit codes: 0 ok; 2 refused (every refusal of por_view_predict, plus bad output
paths). Output is deterministic: sorted keys, no timestamps, no absolute paths.
Stdlib only, plus the tools named above.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_map as pm
import por_view_geo_correlate as pvg
import por_view_predict as pp
import por_view_tiles as pvt

SCHEMA = "openua.por-h2-shift"
SCHEMA_VERSION = 1
STATUS = "hypothesis-observation-only"
TOOL = "tools/por_h2_shift.py"
SETS = (1, 2, 3)
OFFMAP_ORDER = ("wrap", "open")
CANDIDATE_CAP = 6
LIST_CAP = 40
HISTOGRAM_CAP = 12
HYPOTHESIS = ("H2-shift (hypothesis): for symbol set s, a relocated WALLDEF id v names the 8X8D "
              "tile at index v - shift_s of the bank block paired with set s. The predictor "
              "assumes shift_s = SYMBOL_SET_FIX[s]; this tool measures the shift the observed "
              "cells support.")
STATEMENT = ("Hypothesis and observation only, on one area. The modal shifts are not a rule; "
             "they bind no wall slot and do not make the game playable.")


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def modal_shift(hist: Counter) -> Tuple[Optional[int], bool]:
    """The most common shift (smallest on a tie) and whether the top was tied."""
    if not hist:
        return None, False
    best = max(hist.values())
    top = sorted(sh for sh, n in hist.items() if n == best)
    return top[0], len(top) > 1


def shift_text(n: Optional[int]) -> Optional[str]:
    """Hex text for a shift, sign kept (a negative shift is possible in principle)."""
    if n is None:
        return None
    return ("-" if n < 0 else "") + "0x%02X" % abs(n)


def _search_index(install: Path, area: int) -> Tuple[str, Dict[bytes, List[Tuple[str, int, int]]]]:
    """Every ok tile of the archives the predictor searches: packed bytes -> [(file, block, index)]."""
    names = sorted({f"8X8D{area}.DAX", "8X8D1.DAX"})
    archives = [pp.load_8x8d(pvg.find_dax(install, name)) for name in names]
    own_name = pvg.find_dax(install, f"8X8D{area}.DAX").name
    search: Dict[bytes, List[Tuple[str, int, int]]] = {}
    for a in archives:
        for bid, recs in a["blocks"].items():
            for rec in recs:
                if rec["status"] != "ok":
                    continue
                for t, tile in enumerate(rec["tiles"]):
                    search.setdefault(tile, []).append((a["file"], bid, t))
    return own_name, search


def _cell_bytes(explore_dir: Path) -> Dict[str, bytes]:
    """cell id (c1, c2, ...) -> packed bytes, numbered exactly as the predictor numbers them."""
    views = pvg.load_views(explore_dir / "views.jsonl")
    for v in views:
        v["packed"] = pvg.packed_grid(v["raw"])
    _, bytes_of = pp.assign_cell_ids(views)
    return bytes_of


def analyse_set(s: int, mode_rows: List[Dict[str, Any]], bytes_of: Dict[str, bytes],
                search: Dict[bytes, List[Tuple[str, int, int]]], own_name: str, bank_block: int,
                bank_status: str) -> Dict[str, Any]:
    """Shift histogram and classes for the function ids routed to set s (one off-map mode)."""
    bank_ok = bank_status == "ok"
    predictor_shift = pp.SYMBOL_SET_FIX[s]
    fn = sorted((r for r in mode_rows if r["set"] == s and r["verdict"] == "function"),
                key=lambda r: r["id"])
    mostly = sum(1 for r in mode_rows if r["set"] == s and r["verdict"] == "mostly")
    hist: Counter = Counter()
    in_bank: List[Dict[str, Any]] = []
    out_of_bank: List[Dict[str, Any]] = []
    no_candidate: List[Dict[str, Any]] = []
    for r in fn:
        v = r["id"]
        cands = sorted(search.get(bytes_of[r["top_observed"]], []))
        inb = [c for c in cands if bank_ok and c[0] == own_name and c[1] == bank_block]
        base = {"id": v, "occurrences": r["occurrences"], "observed": r["top_observed"],
                "candidates": len(cands)}
        if inb:
            shifts = sorted({v - c[2] for c in inb})
            for sh in shifts:
                hist[sh] += 1
            in_bank.append({**base, "in_bank_indices": [c[2] for c in inb], "shifts": shifts})
        elif cands:
            out_of_bank.append({**base, "first_candidates": ["%s/%d/%d" % c for c in cands[:CANDIDATE_CAP]]})
        else:
            no_candidate.append(base)
    modal, tied = modal_shift(hist)
    agree_modal = sum(1 for r in in_bank if modal in r["shifts"]) if modal is not None else 0
    agree_pred = sum(1 for r in in_bank if predictor_shift in r["shifts"])
    return {
        "bank_block": bank_block,
        "bank_status": bank_status,
        "function_ids": len(fn),
        "mostly_ids_excluded": mostly,
        "in_bank_ids": len(in_bank),
        "out_of_bank_ids": len(out_of_bank),
        "no_candidate_ids": len(no_candidate),
        "ids_with_multiple_shifts": sum(1 for r in in_bank if len(r["shifts"]) > 1),
        "modal_shift": modal,
        "modal_shift_hex": shift_text(modal),
        "modal_tied": tied,
        "ids_agreeing_with_modal": agree_modal,
        "predictor_shift": predictor_shift,
        "predictor_shift_hex": shift_text(predictor_shift),
        "ids_agreeing_with_predictor": agree_pred,
        "modal_differs_from_predictor": None if modal is None else modal != predictor_shift,
        "histogram": [[sh, hist[sh]] for sh in sorted(hist)],
        "in_bank": in_bank,
        "out_of_bank": out_of_bank,
        "no_candidate": no_candidate,
    }


# ---------------------------------------------------------------------------
# Whole run
# ---------------------------------------------------------------------------

def run(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, int]) -> Dict[str, Any]:
    """Run the analysis and return the report dict (nothing written).

    pp.run validates everything (and raises its named refusals) and gives the
    predicted ids and bank status; the candidate search and the cell numbering are
    rebuilt here exactly as the predictor builds them."""
    rep = pp.run(explore_dir, install, area, wd_sets, pp.PRIMARY_DEFAULT)
    bank_blocks = rep["inputs"]["bank_blocks"]
    own_name, search = _search_index(install, area)
    bytes_of = _cell_bytes(explore_dir)
    modes: Dict[str, Any] = {}
    for mode in OFFMAP_ORDER:
        modes[mode] = {str(s): analyse_set(s, rep["modes"][mode]["ids"], bytes_of, search, own_name,
                                           wd_sets[s], bank_blocks[str(s)]["status"])
                       for s in SETS}
    counts: Dict[str, Any] = {}
    earlier = 0
    for s in SETS:
        b = bank_blocks[str(s)]
        counts[str(s)] = {"block": b["block"], "status": b["status"], "tiles": b["tiles"],
                          "earlier_sets_tiles": earlier}
        if b["status"] == "ok" and b["tiles"] is not None:
            earlier += b["tiles"]
    inp = rep["inputs"]
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "hypothesis": True,
        "playable": False,
        "binds_wall_slot": False,
        "hypothesis_statement": HYPOTHESIS,
        "statement": STATEMENT,
        "inputs": {
            "explore_status": inp["explore_status"],
            "views": inp["views"],
            "geo_block": inp["geo_block"],
            "area": area,
            "walldef_file": inp["walldef_file"],
            "bank_file": f"8X8D{area}.DAX",
            "search_files": inp["search_files"],
            "wallset_blocks": {s: inp["wallset_blocks"][s]["block"] for s in ("1", "2", "3")},
        },
        "bank_tile_counts": counts,
        "predictor_shifts": {str(s): pp.SYMBOL_SET_FIX[s] for s in SETS},
        "modes": modes,
        "notes": [
            "shift = id - tile index; the predictor's index is id - SYMBOL_SET_FIX[s], so its shift is SYMBOL_SET_FIX[s].",
            "Only function ids (one observed cell in every view) enter the histogram; mostly ids are counted, not tested.",
            "An id with several in-bank candidates (duplicate tiles) votes once per distinct shift.",
            "out-of-bank includes ids whose paired bank is unusable (see bank_status); candidates are the ok blocks searched by the predictor.",
            "earlier_sets_tiles is the sum of the tile counts of the lower-numbered sets' banks (status ok).",
        ],
    }


# ---------------------------------------------------------------------------
# Rendering and writing
# ---------------------------------------------------------------------------

def _ids_text(rows: List[Dict[str, Any]]) -> str:
    if not rows:
        return "none"
    parts = []
    for r in rows[:LIST_CAP]:
        extra = ""
        if "first_candidates" in r:
            extra = ", candidates " + ", ".join(r["first_candidates"])
        parts.append(f"0x{r['id']:02X} (observed {r['observed']}, occurrences {r['occurrences']}{extra})")
    more = f", +{len(rows) - LIST_CAP} more" if len(rows) > LIST_CAP else ""
    return "; ".join(parts) + more


def render_markdown(rep: Dict[str, Any]) -> str:
    inp = rep["inputs"]
    counts = rep["bank_tile_counts"]
    lines = [
        "# Pool of Radiance H2 shift check (hypothesis)",
        "",
        f"Status: {rep['status']}. playable: false, binds_wall_slot: false, hypothesis: true.",
        "",
        rep["hypothesis_statement"],
        "",
        rep["statement"],
        "",
        f"Views: {inp['views']} on {inp['geo_block']} (area {inp['area']}). WALLDEF sets: "
        + ", ".join(f"set {s} = block {inp['wallset_blocks'][s]}" for s in ("1", "2", "3")) + ".",
        "",
        "bank_tile_counts: " + ", ".join(
            f"set {s} block {counts[s]['block']}: {counts[s]['tiles']} tiles ({counts[s]['status']}, "
            f"earlier sets {counts[s]['earlier_sets_tiles']})" for s in ("1", "2", "3")) + ".",
        "",
    ]
    for mode in OFFMAP_ORDER:
        per = rep["modes"][mode]
        lines += [f"## Off-map mode: {mode}", "",
                  "| set | bank block | bank status | function ids | in-bank | out-of-bank | no candidate | "
                  "modal shift | agree with modal | predictor shift | agree with predictor | modal differs | "
                  "multi-shift ids | mostly (excluded) |",
                  "|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|---:|"]
        for s in ("1", "2", "3"):
            x = per[s]
            modal = x["modal_shift_hex"] or "n/a"
            if x["modal_tied"]:
                modal += " (tie)"
            differs = "n/a" if x["modal_differs_from_predictor"] is None else (
                "yes" if x["modal_differs_from_predictor"] else "no")
            lines.append(f"| {s} | {x['bank_block']} | {x['bank_status']} | {x['function_ids']} | "
                         f"{x['in_bank_ids']} | {x['out_of_bank_ids']} | {x['no_candidate_ids']} | {modal} | "
                         f"{x['ids_agreeing_with_modal']} | {x['predictor_shift_hex']} | "
                         f"{x['ids_agreeing_with_predictor']} | {differs} | {x['ids_with_multiple_shifts']} | "
                         f"{x['mostly_ids_excluded']} |")
        lines.append("")
        for s in ("1", "2", "3"):
            x = per[s]
            hist = ", ".join(f"{shift_text(sh)} x {n}" for sh, n in x["histogram"][:HISTOGRAM_CAP]) or "none"
            lines += [f"Set {s} shift histogram (ids per shift, in-bank only): {hist}.",
                      f"Set {s} out-of-bank ids (candidate only outside the paired bank): {_ids_text(x['out_of_bank'])}.",
                      f"Set {s} no-candidate ids: {_ids_text(x['no_candidate'])}.",
                      ""]
    lines += ["## Notes", ""] + [f"- {n}" for n in rep["notes"]] + ["", STATEMENT, ""]
    return "\n".join(lines)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def write_outputs(rep: Dict[str, Any], out_json: Optional[Path], out_md: Optional[Path]) -> None:
    if out_json is not None:
        out_json.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    if out_md is not None:
        out_md.write_text(render_markdown(rep) + "\n", encoding="utf-8", newline="\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("explore_dir", type=Path, help="output directory of tools/por_explore.py")
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
    ap.add_argument("--area", type=int, required=True, help="game area digit for WALLDEF{n}/8X8D{n}")
    ap.add_argument("--wd-set1", type=int, required=True, help="WALLDEF block for symbol set 1")
    ap.add_argument("--wd-set2", type=int, required=True, help="WALLDEF block for symbol set 2")
    ap.add_argument("--wd-set3", type=int, required=True, help="WALLDEF block for symbol set 3")
    ap.add_argument("--out-json", type=Path, default=None, help="JSON report path (optional)")
    ap.add_argument("--out-md", type=Path, default=None, help="Markdown report path (optional)")
    args = ap.parse_args(argv)
    try:
        for out in (args.out_json, args.out_md):
            if out is not None and _is_within(out, args.install):
                raise pp.Refusal(f"refusing to write {out.name} inside the install folder")
        wd_sets = {1: args.wd_set1, 2: args.wd_set2, 3: args.wd_set3}
        rep = run(args.explore_dir, args.install, args.area, wd_sets)
        write_outputs(rep, args.out_json, args.out_md)
    except pvg.Refusal as exc:
        print(f"por_h2_shift: refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, pvt.PorViewError, pm.PorMapError, ValueError) as exc:
        print(f"por_h2_shift: refused: {exc}", file=sys.stderr)
        return 2
    print(f"por_h2_shift: {rep['inputs']['views']} views on {rep['inputs']['geo_block']}, area {args.area}")
    for mode in OFFMAP_ORDER:
        per = rep["modes"][mode]
        parts = []
        for s in ("1", "2", "3"):
            x = per[s]
            parts.append(f"set {s} modal {x['modal_shift_hex'] or 'n/a'} "
                         f"({x['ids_agreeing_with_modal']}/{x['in_bank_ids']} in-bank agree; "
                         f"predictor {x['predictor_shift_hex']})")
        print(f"  {mode}: " + "; ".join(parts))
    print("por_h2_shift: hypothesis, observation only, binds no wall slot, playable: false")
    if args.out_json is not None:
        print(f"por_h2_shift: wrote {args.out_json.name}")
    if args.out_md is not None:
        print(f"por_h2_shift: wrote {args.out_md.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
