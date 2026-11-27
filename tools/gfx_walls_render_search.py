#!/usr/bin/env python3
"""gfx_walls_render_search.py -- exhaustive WALLDEF triple search against one PoR survey (G-ART P5a).

For one area it enumerates every assignment of the three sets (set 1, 2, 3) to a WALLDEF{n}.DAX
block id from a candidate list, or to "none" (the set is not loaded), with the WALLDEF spill
off and on, renders every survey view with tools/por_render_view.py (`run`, read-only) and ranks
the assignments by exact views, then pixel match. It is the same method as the A3c triple search
(docs/gfx-a3c-area-sets.md section 1), extended with the "none" option and the spill switch.

Nothing is written under the install. Output (--out DIR): gfx_walls_render_search.json and .md.

Status: STATIC, observation-only. A pixel match on one survey is evidence for the render model on
that survey, not a rule (por_render_view's own statement). playable: false.

Usage:
    python tools/gfx_walls_render_search.py --area 5 --survey data/work/por-survey/synth-area5-GEO5_4 \
        --blocks 1,24 --out data/work/gfx-p5/search-area5
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_render_view as R  # noqa: E402

SCHEMA = "openua.gfx-walls-render-search"
SCHEMA_VERSION = 1
NONE = None


def assignments(blocks: Sequence[int]) -> List[tuple]:
    """Every (set1, set2, set3) with each entry a block id or None (not loaded)."""
    choices = list(blocks) + [NONE]
    return list(itertools.product(choices, repeat=3))


def score(explore: Path, install: Path, area: int, triple: tuple, spill: bool) -> Dict:
    wd = {s + 1: triple[s] for s in range(3)}
    try:
        rep = R.run(explore, install, area, wd, spill=spill)
    except Exception as exc:           # a refused assignment (por_view_predict / por_render_view Refusal)
        return {"triple": list(triple), "spill": spill, "refused": "%s: %s" % (type(exc).__name__, exc)}
    t = rep["totals"]
    return {"triple": list(triple), "spill": spill, "exact_views": t["exact_views"], "views": t["views"],
            "exact_pct": t["exact_pct"], "cell_pct": t["cell_pct"], "pixel_pct": t["pixel_pct"]}


def search(explore: Path, install: Path, area: int, blocks: Sequence[int], spills=(False, True)) -> Dict:
    rows = []
    t0 = time.time()
    for spill in spills:
        for tr in assignments(blocks):
            rows.append(score(explore, install, area, tr, spill))
    ok = [r for r in rows if "refused" not in r]
    ok.sort(key=lambda r: (-(r["exact_views"]), -r["pixel_pct"], str(r["triple"]), r["spill"]))
    top_exact = [r for r in ok if r["exact_views"] == ok[0]["exact_views"]] if ok else []
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "playable": False, "area": area,
            "survey": explore.name, "blocks": list(blocks), "spill_modes": list(spills),
            "assignments": len(rows), "refused": sum(1 for r in rows if "refused" in r),
            "seconds": round(time.time() - t0, 1), "best": ok[0] if ok else None,
            "best_ties": top_exact, "ranked": ok[:40]}


def render_md(res: Dict) -> str:
    L = ["# WALLDEF triple search, area %d (%s)" % (res["area"], res["survey"]), "",
         "Status: observation-only (por_render_view.run). Blocks: %s. Spill modes: %s. Assignments: %d (%d refused)."
         % (", ".join(map(str, res["blocks"])), ", ".join("on" if s else "off" for s in res["spill_modes"]),
            res["assignments"], res["refused"]), ""]
    L.append("| rank | set 1 | set 2 | set 3 | spill | exact views | pixel % |")
    L.append("|---:|---:|---:|---:|---|---:|---:|")
    for i, r in enumerate(res["ranked"][:15], 1):
        L.append("| %d | %s | %s | %s | %s | %d / %d | %.4f |" % (
            i, *[("none" if x is None else x) for x in r["triple"]], "on" if r["spill"] else "off",
            r["exact_views"], r["views"], r["pixel_pct"]))
    L.append("")
    L.append("Best: %s. Ties at the best exact-view count: %d."
             % (json.dumps(res["best"]), len(res["best_ties"])))
    return "\n".join(L) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--area", type=int, required=True)
    ap.add_argument("--survey", required=True, help="survey explore folder (synth-areaN-GEOn_k)")
    ap.add_argument("--blocks", required=True, help="comma-separated WALLDEF block ids to try")
    ap.add_argument("--install", default=r"G:\Games\Pool of Radiance\POOLRAD")
    ap.add_argument("--spill", default="off,on", help="off, on, or off,on")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    blocks = [int(x) for x in args.blocks.split(",") if x.strip()]
    spills = tuple(s.strip() == "on" for s in args.spill.split(","))
    res = search(Path(args.survey), Path(args.install), args.area, blocks, spills)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "gfx_walls_render_search.json").write_text(json.dumps(res, indent=1, sort_keys=True), encoding="utf-8")
    (out / "gfx_walls_render_search.md").write_text(render_md(res), encoding="utf-8")
    print(json.dumps({"area": res["area"], "best": res["best"], "ties": len(res["best_ties"]),
                      "assignments": res["assignments"], "refused": res["refused"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
