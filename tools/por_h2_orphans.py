#!/usr/bin/env python3
"""Status: HYPOTHESIS, observation-only. Binds no wall slot; playable: false.

Tests one hypothesis about the orphan ids left over by tools/por_h2_shift.py.

Orphan (as tools/por_h2_shift.py classifies it): a predicted id with verdict
`function` (one observed 8x8 cell in every view) whose observed cell matches NO
tile of any ok block in the two 8X8D archives the predictor searches.

Hypothesis (a hypothesis, labelled as one everywhere in this tool): an orphan cell
is the bank tile at index id - SYMBOL_SET_FIX[s] (the bank block paired with set s,
the predictor's H2 index) drawn with a transparent colour key k, so the background
already on screen shows through. Equivalently: every pixel of the observed cell
either equals the predicted tile's pixel, or the tile's pixel is the key colour k.
The alternative reading is that the cell is a different tile, or a tile composited
or XOR-ed with something else. This tool tests the first reading only.

What it does
  * Runs tools/por_h2_shift.run (which runs tools/por_view_predict.run: the same
    validation, refusals, predicted ids and bank status). Orphans are the
    no_candidate ids of that report; control ids are its in-bank ids.
  * For each orphan of set s whose paired bank is usable and whose predicted index
    is inside the bank, compares the observed 8x8 cell with the bank tile at
    id - SYMBOL_SET_FIX[s], pixel by pixel (EGA indices, high nibble = even x as in
    tools/por_view_tiles.pack_cell). Records the equal count, every differing pixel
    (x, y, tile colour, observed colour), and the set of tile colours at the
    differing pixels.
  * Key test: for each colour k in 0..15, an orphan is EXPLAINED by k when every
    differing pixel has tile colour k (so 'tile pixel == k' is the only situation in
    which observed != tile). The best key is the k that explains the most orphans
    (smallest k on a tie, flagged). Reports explained and unexplained counts for
    each set and pooled over sets, and the histogram of tile colours at differing
    pixels over all orphans.
  * For the best key, lists the observed colours at ALL key positions (pixels whose
    tile colour is k) of the explained orphans, and whether each observed colour is
    one of the flat background colours: a view cell predicted as empty (id 0) whose
    8x8 cell is a single colour, taken over the same views and mode.
  * Control: in-bank function ids whose predicted index is one of their in-bank
    candidate indices must show ZERO differing pixels. Other in-bank ids are counted
    apart, because their predicted index is not the matched tile.

What it does NOT claim
  * A key explanation on one area is an observation, not a rule. It binds no wall
    slot, says nothing about passability or art, and does not make the game playable.

Usage
  python tools/por_h2_orphans.py EXPLORE_DIR --install DIR --area N \\
      --wd-set1 A --wd-set2 B --wd-set3 C [--out-json F] [--out-md F]

  Nothing is written unless --out-json or --out-md is given. Outputs may not be
  inside the install folder. Read-only with respect to the install.

Exit codes: 0 ok; 2 refused (every refusal of por_view_predict and por_h2_shift,
plus bad output paths). Output is deterministic: sorted keys, no timestamps, no
absolute paths. Stdlib only, plus the tools named above.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_h2_shift as h2
import por_map as pm
import por_view_geo_correlate as pvg
import por_view_predict as pp
import por_view_tiles as pvt

SCHEMA = "openua.por-h2-orphans"
SCHEMA_VERSION = 1
STATUS = "hypothesis-observation-only"
TOOL = "tools/por_h2_orphans.py"
SETS = (1, 2, 3)
OFFMAP_ORDER = ("wrap", "open")
KEYS = tuple(range(16))
CELL = pvt.CELL                       # 8
PIXELS = CELL * CELL                  # 64
LIST_CAP = 40
DIFF_CAP = 12
HYPOTHESIS = ("Orphan colour-key hypothesis (hypothesis): an orphan cell is the bank tile at index "
              "id - SYMBOL_SET_FIX[s] drawn with a transparent colour key k, so the background shows "
              "through. Every observed pixel equals the tile's pixel, or the tile's pixel is k.")
STATEMENT = ("Hypothesis and observation only, on one area. A key explanation is not a rule; it binds "
             "no wall slot, says nothing about art or passability, and does not make the game playable.")


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def unpack_cell(packed: bytes) -> List[int]:
    """64 EGA indices, row-major (index y*8 + x), from the 32-byte 8X8D layout.

    The inverse of tools/por_view_tiles.pack_cell: high nibble = even x."""
    out = [0] * PIXELS
    for y in range(CELL):
        for x in range(CELL):
            b = packed[y * (CELL // 2) + x // 2]
            out[y * CELL + x] = (b >> 4) if x % 2 == 0 else (b & 15)
    return out


def compare_cell(tile: bytes, observed: bytes) -> Dict[str, Any]:
    """Pixel comparison of a predicted tile with an observed cell (both 32-byte packed)."""
    t = unpack_cell(tile)
    o = unpack_cell(observed)
    diffs = [(i % CELL, i // CELL, t[i], o[i]) for i in range(PIXELS) if t[i] != o[i]]
    return {"tile": t, "obs": o, "diffs": diffs, "equal": PIXELS - len(diffs),
            "tile_colours": sorted({d[2] for d in diffs})}


def best_key(rows: List[Dict[str, Any]]) -> Tuple[Optional[int], bool, Dict[int, int]]:
    """The key colour explaining the most rows (smallest on a tie) and whether it tied.

    A row is explained by k when its tile_colours is exactly [k]."""
    counts = {k: sum(1 for r in rows if r["tile_colours"] == [k]) for k in KEYS}
    top = max(counts.values()) if counts else 0
    if top == 0:
        return None, False, counts
    winners = [k for k in KEYS if counts[k] == top]
    return winners[0], len(winners) > 1, counts


def summarise(rows: List[Dict[str, Any]], flat_bg: Dict[int, int]) -> Dict[str, Any]:
    """Key table, best key, explained / unexplained, and the key-position colours.

    rows: compared orphans (each has tile, obs, diffs, tile_colours)."""
    hist: Counter = Counter()
    for r in rows:
        for d in r["diffs"]:
            hist[d[2]] += 1
    key, tied, counts = best_key(rows)
    explained = [r for r in rows if key is not None and r["tile_colours"] == [key]]
    key_positions = 0
    key_equal = 0
    key_obs: Counter = Counter()
    for r in explained:
        for i in range(PIXELS):
            if r["tile"][i] == key:
                key_positions += 1
                key_obs[r["obs"][i]] += 1
                if r["obs"][i] == key:
                    key_equal += 1
    in_flat = sum(n for c, n in key_obs.items() if c in flat_bg)
    return {
        "orphans_compared": len(rows),
        "zero_differing_pixels": sum(1 for r in rows if not r["diffs"]),
        "differing_pixels_total": sum(len(r["diffs"]) for r in rows),
        "tile_colour_histogram": [[k, hist[k]] for k in KEYS if hist[k]],
        "key_table": [[k, counts[k]] for k in KEYS],
        "best_key": key,
        "best_key_hex": None if key is None else "0x%X" % key,
        "best_key_tied": tied,
        "explained": len(explained),
        "unexplained": len(rows) - len(explained),
        "key_positions": key_positions,
        "key_positions_equal_to_key": key_equal,
        "key_positions_observed": [[c, key_obs[c]] for c in sorted(key_obs)],
        "key_positions_in_flat_background": in_flat,
        "key_positions_not_in_flat_background": key_positions - in_flat,
    }


def _row_text(r: Dict[str, Any]) -> Dict[str, Any]:
    """Public form of an orphan row: capped list of differing pixels, no full arrays."""
    out = {"id": r["id"], "occurrences": r["occurrences"], "observed": r["observed"],
           "status": r["status"]}
    if "predicted_index" in r:
        out["predicted_index"] = r["predicted_index"]
    if r["status"] == "compared":
        out.update({"equal_pixels": r["equal"], "tile_colours": r["tile_colours"],
                    "explained_by": r.get("explained_by"),
                    "differing": [[x, y, t, o] for (x, y, t, o) in r["diffs"][:DIFF_CAP]],
                    "differing_total": len(r["diffs"])})
    return out


# ---------------------------------------------------------------------------
# Whole run
# ---------------------------------------------------------------------------

def _flat_background(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, int],
                     block: str, piece9_start: int) -> Dict[str, Dict[int, int]]:
    """Per mode: flat colours of the view cells predicted as empty (id 0), with counts.

    Uses the same geometry and wall tables as the predictor (loaded the way
    por_view_predict.run loads them). Cells are the views' packed 8x8 cells."""
    views = pvg.load_views(explore_dir / "views.jsonl")
    _, cells = pvg.load_geo_block(install, block)
    geo = {(c["x"], c["y"]): {k: c["edges"][k][0] for k in ("N", "E", "S", "W")} for c in cells}
    wd = [pp.load_wallset(install, area, wd_sets[s], s)[0] for s in SETS]
    out: Dict[str, Dict[int, int]] = {}
    for mode in OFFMAP_ORDER:
        flat: Counter = Counter()
        for v in views:
            grid = pp.predict_ids(geo, v["x"], v["y"], v["facing"], mode, wd=wd, piece9_start=piece9_start)
            packed = pvg.packed_grid(v["raw"])
            for cy in range(pp.CELLS):
                for cx in range(pp.CELLS):
                    if grid[cy][cx] != 0:
                        continue
                    px = unpack_cell(packed[cy][cx])
                    if len(set(px)) == 1:
                        flat[px[0]] += 1
        out[mode] = dict(flat)
    return out


def run(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, int]) -> Dict[str, Any]:
    """Run the orphan-key analysis and return the report dict (nothing written)."""
    h2_rep = h2.run(explore_dir, install, area, wd_sets)
    inp = h2_rep["inputs"]
    piece9 = pp.PIECE9_START_TABLE
    views = pvg.load_views(explore_dir / "views.jsonl")
    for v in views:
        v["packed"] = pvg.packed_grid(v["raw"])
    _, bytes_of = pp.assign_cell_ids(views)
    own = pp.load_8x8d(pvg.find_dax(install, f"8X8D{area}.DAX"))
    flat_by_mode = _flat_background(explore_dir, install, area, wd_sets, inp["geo_block"], piece9)

    modes: Dict[str, Any] = {}
    for mode in OFFMAP_ORDER:
        flat = flat_by_mode[mode]
        pooled: List[Dict[str, Any]] = []
        per_set: Dict[str, Any] = {}
        for s in SETS:
            x = h2_rep["modes"][mode][str(s)]
            status, tiles = pp.bank_for(own, wd_sets[s])
            pshift = pp.SYMBOL_SET_FIX[s]
            orphan_rows: List[Dict[str, Any]] = []
            not_compared: Counter = Counter()
            for r in x["no_candidate"]:
                observed = bytes_of[r["observed"]]
                pidx = r["id"] - pshift
                base = {"id": r["id"], "occurrences": r["occurrences"], "observed": r["observed"]}
                if tiles is None:
                    not_compared["bank-unusable:" + status] += 1
                    orphan_rows.append({**base, "status": "bank-unusable:" + status})
                    continue
                if not 0 <= pidx < len(tiles):
                    not_compared["index-out-of-bank"] += 1
                    orphan_rows.append({**base, "status": "index-out-of-bank", "predicted_index": pidx})
                    continue
                c = compare_cell(tiles[pidx], observed)
                row = {**base, **c, "status": "compared", "predicted_index": pidx}
                orphan_rows.append(row)
            compared = [r for r in orphan_rows if r["status"] == "compared"]
            sm = summarise(compared, flat)
            # attach explained_by to the compared rows (after the best key is known)
            key = sm["best_key"]
            for r in compared:
                r["explained_by"] = key if r["tile_colours"] == [key] and key is not None else None
            pooled.extend(compared)

            # control: in-bank ids whose predicted index is one of their in-bank candidates
            ctrl_exp = ctrl_bad = other_n = other_nonzero = 0
            ctrl_eq = 0
            for r in x["in_bank"]:
                observed = bytes_of[r["observed"]]
                pidx = r["id"] - pshift
                if tiles is None or not 0 <= pidx < len(tiles):
                    continue
                c = compare_cell(tiles[pidx], observed)
                if pshift in r["shifts"]:
                    ctrl_exp += 1
                    ctrl_eq += c["equal"]
                    if c["diffs"]:
                        ctrl_bad += 1
                else:
                    other_n += 1
                    if c["diffs"]:
                        other_nonzero += 1

            listed = sorted(orphan_rows, key=lambda r: r["id"])
            per_set[str(s)] = {
                "bank_block": wd_sets[s],
                "bank_status": status,
                "bank_tiles": None if tiles is None else len(tiles),
                "predictor_shift": pshift,
                "predictor_shift_hex": "0x%02X" % pshift,
                "function_ids": x["function_ids"],
                "orphans": len(x["no_candidate"]),
                "not_compared": dict(sorted(not_compared.items())),
                **sm,
                "flat_background_colours": sorted(flat),
                "control": {
                    "in_bank_predicted_shift_ids": ctrl_exp,
                    "control_zero_differing": ctrl_exp - ctrl_bad,
                    "control_nonzero_differing": ctrl_bad,
                    "control_equal_pixels_total": ctrl_eq,
                    "in_bank_other_shift_ids": other_n,
                    "in_bank_other_shift_nonzero": other_nonzero,
                },
                "orphan_list": [_row_text(r) for r in listed[:LIST_CAP]],
                "orphan_list_more": max(0, len(listed) - LIST_CAP),
            }
        modes[mode] = {
            "flat_background": {"colours": [[c, flat_by_mode[mode][c]] for c in sorted(flat_by_mode[mode])]},
            "sets": per_set,
            "pooled": summarise(pooled, flat_by_mode[mode]),
        }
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
            "bank_file": inp["bank_file"],
            "wallset_blocks": {s: inp["wallset_blocks"][s] for s in ("1", "2", "3")},
            "bank_blocks": {s: h2_rep["bank_tile_counts"][s] for s in ("1", "2", "3")},
        },
        "predictor_shifts": {str(s): pp.SYMBOL_SET_FIX[s] for s in SETS},
        "modes": modes,
        "notes": [
            "Orphan = function id with no candidate in any ok block of the searched 8X8D archives (por_h2_shift's no_candidate).",
            "Compared pixel: predicted tile = bank tile at id - SYMBOL_SET_FIX[s]; tile pixels are the EGA indices of the 8X8D tile.",
            "explained_by k: every differing pixel has tile colour k. A row with no differing pixel would be a candidate, so zero_differing_pixels should be 0.",
            "key_positions are the pixels whose tile colour is the best key, over the explained orphans; key_positions_observed lists the colours seen there.",
            "flat_background: colours of single-colour view cells predicted as empty (id 0), taken over all views of the run, per mode.",
            "control: in-bank function ids at their predicted index must show zero differing pixels.",
        ],
    }


# ---------------------------------------------------------------------------
# Rendering and writing
# ---------------------------------------------------------------------------

def _key_text(k: Optional[int]) -> str:
    return "none" if k is None else "0x%X" % k


def render_markdown(rep: Dict[str, Any]) -> str:
    inp = rep["inputs"]
    lines = [
        "# Pool of Radiance H2 orphan colour-key check (hypothesis)",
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
    ]
    for mode in OFFMAP_ORDER:
        m = rep["modes"][mode]
        lines += [f"## Off-map mode: {mode}", "",
                  "Flat background colours (empty predicted cells, single colour): "
                  + (", ".join(f"0x{c:X} x {n}" for c, n in m["flat_background"]["colours"]) or "none") + ".",
                  "",
                  "| set | bank block | bank status | orphans | compared | best key | explained | "
                  "unexplained | tied | key pixels in flat bg | key pixels not in flat bg | "
                  "control zero-diff ids | control nonzero |",
                  "|---:|---:|---|---:|---:|---|---:|---:|---|---:|---:|---:|---:|"]
        for s in ("1", "2", "3"):
            x = m["sets"][s]
            lines.append(
                f"| {s} | {x['bank_block']} | {x['bank_status']} | {x['orphans']} | {x['orphans_compared']} | "
                f"{_key_text(x['best_key'])} | {x['explained']} | {x['unexplained']} | "
                f"{'yes' if x['best_key_tied'] else 'no'} | {x['key_positions_in_flat_background']} | "
                f"{x['key_positions_not_in_flat_background']} | "
                f"{x['control']['control_zero_differing']} | "
                f"{x['control']['control_nonzero_differing']} |")
        p = m["pooled"]
        lines.append(f"| pooled | | | {sum(m['sets'][s]['orphans'] for s in ('1', '2', '3'))} | "
                     f"{p['orphans_compared']} | {_key_text(p['best_key'])} | {p['explained']} | "
                     f"{p['unexplained']} | {'yes' if p['best_key_tied'] else 'no'} | "
                     f"{p['key_positions_in_flat_background']} | {p['key_positions_not_in_flat_background']} | "
                     f"| |")
        lines.append("")
        for s in ("1", "2", "3"):
            x = m["sets"][s]
            hist = ", ".join(f"0x{c:X} x {n}" for c, n in x["tile_colour_histogram"]) or "none"
            nc = ", ".join(f"{k} x {v}" for k, v in x["not_compared"].items()) or "none"
            lines += [f"Set {s}: tile colours at differing pixels (all orphans): {hist}. "
                      f"Not compared: {nc}. Zero-differing orphans: {x['zero_differing_pixels']}. "
                      f"Control other-shift in-bank ids: {x['control']['in_bank_other_shift_ids']} "
                      f"({x['control']['in_bank_other_shift_nonzero']} nonzero).",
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
        print(f"por_h2_orphans: refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, pvt.PorViewError, pm.PorMapError, ValueError) as exc:
        print(f"por_h2_orphans: refused: {exc}", file=sys.stderr)
        return 2
    print(f"por_h2_orphans: {rep['inputs']['views']} views on {rep['inputs']['geo_block']}, area {args.area}")
    for mode in OFFMAP_ORDER:
        m = rep["modes"][mode]
        parts = []
        for s in ("1", "2", "3"):
            x = m["sets"][s]
            parts.append(f"set {s} orphans {x['orphans']} best key {_key_text(x['best_key'])} "
                         f"explained {x['explained']} unexplained {x['unexplained']}")
        print(f"  {mode}: " + "; ".join(parts))
    print("por_h2_orphans: hypothesis, observation only, binds no wall slot, playable: false")
    if args.out_json is not None:
        print(f"por_h2_orphans: wrote {args.out_json.name}")
    if args.out_md is not None:
        print(f"por_h2_orphans: wrote {args.out_md.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
