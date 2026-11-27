#!/usr/bin/env python3
"""Census of FRUA edge passability in real design GEO files (read only).

Status: CENSUS TOOL. playable: false. Nothing here runs OpenUA, loads a design
into the engine, or changes an input. It reads each GEO<NNN>.DAT in the design
folders named on the command line (default: HEIRS.DSN and TUTORIAL.DSN under
OPENUA_FRUA_DOS) through tools/geo.py and reports two things:

  1. how often each passability nibble (the HIGH nibble of an edge byte, which
     is what jt210 returns and what jt955_dungeon_decide switches on) occurs,
     over the in-bounds cells of every area (width x height; the rest of the
     576-cell MAP capacity is padding and is not counted);
  2. for each shared interior edge, whether the two sides carry the same
     passability nibble.

Edge order and neighbours. Edge slots are N, E, S, W (geo.py / docs/geo-format.md).
The neighbour across each slot follows the engine's step tables as written in
docs/coord-audit.md section 3 (slot A = geo "col", slot B = geo "row"):
    N -> col-1,   E -> row+1,   S -> col+1,   W -> row-1.
That pairing is the one tests/test_geo_axis.py pins. Because the axis question
is the one that has bitten this project before, the census also runs a
TRANSPOSED pairing (N -> row-1, E -> col+1, S -> row+1, W -> col-1) and reports
both. If the agreement numbers differ between them, the agreement result is not
independent of the axis reading and must not be quoted without saying so.

Passability values are read, never assigned. Output goes to the --out folder
(default: data/work/por-locked-doors/census, git-ignored), as census.json and
census.md. Input folders are only read.

Usage:
    python tools/por_locked_door_census.py [--design DIR ...] [--out DIR]

Exit codes: 0 census written; 2 refusal (no design folder found, or an output
folder outside data/).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo as G  # noqa: E402

ENV_FRUA_DOS = "OPENUA_FRUA_DOS"
DEFAULT_DESIGNS = ("HEIRS.DSN", "TUTORIAL.DSN")
REPO = Path(__file__).resolve().parents[1]
DEFAULT_OUT = REPO / "data" / "work" / "por-locked-doors" / "census"

EDGE_NAMES = ("N", "E", "S", "W")
# (dcol, drow) of the neighbour across edge slot 0..3 (N, E, S, W).
PAIRINGS = {
    "coord-audit": ((-1, 0), (0, 1), (1, 0), (0, -1)),
    "transposed": ((0, -1), (1, 0), (0, 1), (-1, 0)),
}
PRIMARY = "coord-audit"
# Passability values the locked-door question is about: 1 secret/auto door,
# 2 Blocked: menu (locked), 3 secret + menu, 4 menu variant 1, 5 secret + menu v1
# (jt955_dungeon_decide, boot.c). 15 is the Blocked: edge the converter uses for
# door state 2 today, and is also the textureless blocker (docs/geo-format.md).
DOOR_CLASS = frozenset({1, 2, 3, 4, 5})


class CensusRefusal(Exception):
    """Named refusal: nothing is written."""


def _geo_files(folder: Path) -> list:
    return sorted(p for p in folder.iterdir()
                  if p.is_file() and p.name.upper().startswith("GEO")
                  and p.name.upper().endswith(".DAT"))


def census_geo(g: G.Geo, pairing: str = PRIMARY) -> dict:
    """Passability census of one parsed area. Pure: reads `g`, changes nothing."""
    deltas = PAIRINGS[pairing]
    w, h = g.width, g.height
    hist = [0] * 16
    boundary_hist = [0] * 16
    untextured_hist = [0] * 16     # passability with low nibble 0 (invisible, docs/geo-format.md)
    pairs = 0
    agree = 0
    value_pairs: Counter = Counter()
    door_pairs: Counter = Counter()   # equal-or-not pairs where a side is a door-class value
    for col in range(w):
        for row in range(h):
            for e in range(4):
                byte = g.cell(col, row)[e]
                v = (byte >> 4) & 15
                hist[v] += 1
                if (byte & 15) == 0:
                    untextured_hist[v] += 1
                dc, dr = deltas[e]
                nc, nr = col + dc, row + dr
                if not (0 <= nc < w and 0 <= nr < h):
                    boundary_hist[v] += 1
            # Each interior shared edge once: N and E of every cell.
            for e in (0, 1):
                dc, dr = deltas[e]
                nc, nr = col + dc, row + dr
                if 0 <= nc < w and 0 <= nr < h:
                    a = g.wall(col, row, e)
                    b = g.wall(nc, nr, (e + 2) % 4)
                    pairs += 1
                    if a == b:
                        agree += 1
                    key = (min(a, b), max(a, b))
                    value_pairs[key] += 1
                    if a in DOOR_CLASS or b in DOOR_CLASS:
                        door_pairs[key] += 1
    return {
        "width": w,
        "height": h,
        "in_bounds_cells": w * h,
        "edges": sum(hist),
        "passability_hist": hist,
        "untextured_passability_hist": untextured_hist,
        "boundary_edges": sum(boundary_hist),
        "boundary_passability_hist": boundary_hist,
        "pairing": pairing,
        "shared_pairs": pairs,
        "shared_pairs_agree": agree,
        "shared_pairs_disagree": pairs - agree,
        "disagree_value_pairs": {"%d|%d" % k: n for k, n in sorted(value_pairs.items())
                                 if k[0] != k[1]},
        "door_class_pairs": {"%d|%d" % k: n for k, n in sorted(door_pairs.items())},
    }


def census_design(folder: Path) -> dict:
    """Census every GEO file of one design folder (read only)."""
    areas = {}
    errors = {}
    for p in _geo_files(folder):
        try:
            g = G.Geo.parse(p.read_bytes())
        except (G.GeoError, OSError) as exc:
            errors[p.name] = str(exc)
            continue
        areas[p.name] = {name: census_geo(g, name) for name in PAIRINGS}
    return {"design": folder.name, "areas": areas, "errors": errors}


def _sum_hist(rows: list, key: str) -> list:
    total = [0] * 16
    for r in rows:
        for i, n in enumerate(r[key]):
            total[i] += n
    return total


def totals(designs: list, pairing: str = PRIMARY) -> dict:
    rows = [a[pairing] for d in designs for a in d["areas"].values()]
    pairs = sum(r["shared_pairs"] for r in rows)
    agree = sum(r["shared_pairs_agree"] for r in rows)
    vp: Counter = Counter()
    dp: Counter = Counter()
    for r in rows:
        for k, n in r["disagree_value_pairs"].items():
            vp[k] += n
        for k, n in r["door_class_pairs"].items():
            dp[k] += n
    return {
        "areas": len(rows),
        "in_bounds_edges": sum(r["edges"] for r in rows),
        "passability_hist": _sum_hist(rows, "passability_hist"),
        "untextured_passability_hist": _sum_hist(rows, "untextured_passability_hist"),
        "boundary_passability_hist": _sum_hist(rows, "boundary_passability_hist"),
        "shared_pairs": pairs,
        "shared_pairs_agree": agree,
        "shared_pairs_disagree": pairs - agree,
        "disagree_value_pairs": dict(vp.most_common()),
        "door_class_pairs": dict(dp.most_common()),
    }


def census(folders: list) -> dict:
    designs = [census_design(f) for f in folders]
    return {
        "schema": 1,
        "playable": False,
        "primary_pairing": PRIMARY,
        "designs": designs,
        "totals": {p: totals(designs, p) for p in PAIRINGS},
    }


def render_md(c: dict) -> str:
    L = ["# FRUA passability census (read only)", "",
         "Status: census of design GEO files; `playable: false`. Passability is the high "
         "nibble of each edge byte. Counts are over in-bounds cells only. Shared-edge "
         "agreement uses the %s pairing (docs/coord-audit.md section 3); the %s pairing "
         "is a sensitivity check." % ("primary", "transposed"), ""]
    for p, t in c["totals"].items():
        L += ["## Totals, %s pairing" % p, "",
              "| passability | in-bounds edges | off-map (boundary) edges |",
              "| --: | --: | --: |"]
        for n in range(16):
            if t["passability_hist"][n] or t["boundary_passability_hist"][n]:
                L.append("| %d | %d | %d |" % (n, t["passability_hist"][n],
                                             t["boundary_passability_hist"][n]))
        L += ["", "Edges with low nibble 0 (no texture), by passability: %s. "
              "Shared interior edges: %d; both sides equal: %d; differ: %d."
              % (", ".join("%d:%d" % (i, n) for i, n in enumerate(t["untextured_passability_hist"]) if n),
                 t["shared_pairs"], t["shared_pairs_agree"], t["shared_pairs_disagree"]),
              ""]
        if t["disagree_value_pairs"]:
            L += ["Differing value pairs (low|high: count): "
                  + ", ".join("%s: %d" % (k, n) for k, n in t["disagree_value_pairs"].items()),
                  ""]
        if t["door_class_pairs"]:
            L += ["Shared edges with a door-class side (1..5), low|high: count (equal and "
                  "differing): " + ", ".join("%s: %d" % (k, n)
                                             for k, n in t["door_class_pairs"].items()),
                  ""]
    L += ["## Per design and area (primary pairing)", "",
          "| design | area | size | edges | nibble counts (non-zero) | shared | differ |",
          "| --- | --- | --: | --: | --- | --: | --: |"]
    for d in c["designs"]:
        for name, a in sorted(d["areas"].items()):
            r = a[PRIMARY]
            nz = ", ".join("%d:%d" % (i, n) for i, n in enumerate(r["passability_hist"]) if n)
            L.append("| %s | %s | %dx%d | %d | %s | %d | %d |"
                     % (d["design"], name, r["width"], r["height"], r["edges"], nz,
                        r["shared_pairs"], r["shared_pairs_disagree"]))
        for name, err in sorted(d["errors"].items()):
            L.append("| %s | %s | refused: %s | | | | |" % (d["design"], name, err))
    return "\n".join(L) + "\n"


def _resolve_out(out: Path) -> Path:
    out = out.resolve()
    if "data" not in [p.lower() for p in out.parts]:
        raise CensusRefusal("--out must lie inside a folder named data (git-ignored)")
    return out


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--design", type=Path, action="append", metavar="DIR",
                    help="a design folder (read only); default: HEIRS.DSN and TUTORIAL.DSN "
                         "under $%s" % ENV_FRUA_DOS)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT,
                    help="output folder inside data/ (default %s)" % DEFAULT_OUT.as_posix())
    args = ap.parse_args(argv)
    try:
        if args.design:
            folders = [Path(d) for d in args.design]
        else:
            root = os.environ.get(ENV_FRUA_DOS)
            if not root:
                raise CensusRefusal("set %s or pass --design" % ENV_FRUA_DOS)
            folders = [Path(root) / n for n in DEFAULT_DESIGNS]
        for f in folders:
            if not f.is_dir():
                raise CensusRefusal("design folder not found: %s" % f.name)
        out = _resolve_out(args.out)
    except CensusRefusal as exc:
        print("por_locked_door_census: refused: %s" % exc, file=sys.stderr)
        return 2
    c = census(folders)
    out.mkdir(parents=True, exist_ok=True)
    (out / "census.json").write_text(json.dumps(c, indent=2, sort_keys=True) + "\n",
                                     encoding="utf-8")
    (out / "census.md").write_text(render_md(c), encoding="utf-8")
    t = c["totals"][PRIMARY]
    print("designs: %d; areas: %d; in-bounds edges: %d"
          % (len(folders), t["areas"], t["in_bounds_edges"]))
    print("passability (primary): " + ", ".join(
        "%d:%d" % (i, n) for i, n in enumerate(t["passability_hist"]) if n))
    print("shared interior edges: %d; equal: %d; differ: %d"
          % (t["shared_pairs"], t["shared_pairs_agree"], t["shared_pairs_disagree"]))
    print("wrote %s and %s" % (out / "census.json", out / "census.md"))
    print("playable: false (census of design data; nothing was run)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
