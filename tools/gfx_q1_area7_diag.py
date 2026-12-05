#!/usr/bin/env python3
"""gfx_q1_area7_diag.py -- G-ART round Q, T-Q1: static diagnosis of the area-7 wall residual.

Status: STATIC, read-only, playable: false. No DOS run, no window, no write under the install.

For the five T15e area-7 screenshots (data/work/frua-dos-shots/T15e/D02..D05, E01) this tool:
  1. SCORE     re-scores each cell against the PoR survey render (tools/gfx_p11_dos_score.py, unchanged
               metric: 88x88 pane, TOL 30 per channel), with WALLDEF spill off and on. The survey render is a
               MODEL of the PoR view, not a PoR capture (label in every row).
  2. OFFSET    shifts the DOS sample box by -3..+3 px in x and y (scanned box, same size) and reports the best
               share, to test the pane-position explanation (MEAS on the screenshots).
  3. CLASSES   for each cell at the scanned box: a confusion table of survey EGA index (rows) against the DOS
               pixel's nearest EGA index (columns), plus the share of DOS pixels that sit off the EGA palette
               (distance > OFFPAL). Mismatch pixels are grouped by survey colour class.
  4. VIEWS     checks whether two cells in tools/gfx_a2b_view_diff.py's diag report read the same capture file
               (a pixel hash of each screenshot).

The sample box (56,107,232,320) and the 2x facing keys are the ones the existing tools use. Facing codes:
N=0, E=2, S=4, W=6 (as in tools/gfx_p11_dos_score.py and docs/gfx-p11-area-designs.md).

Usage (both paths are read-only inputs):
  python tools/gfx_q1_area7_diag.py --install "G:/Games/Pool of Radiance" \
      --survey data/work/por-survey/synth-area7-GEO7_17 --wd-sets 7,8,23 --out data/work/gfx-q1

Output (under --out, which must contain 'data'): gfx_q1_area7_diag.json and gfx_q1_area7_diag.md.
Exit codes: 0 ok; 2 refused (missing input, bad argument, output outside a data folder).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gfx_a2b_view_diff as a2b  # noqa: E402
import gfx_p11_dos_score as sc  # noqa: E402

SCHEMA = "openua.gfx-q1-area7-diag"
SCHEMA_VERSION = 1
T15E = "data/work/frua-dos-shots/T15e"
# (label, x, y, facing, screenshot, note). The E01 run used a TEST-ONLY entry design, not the real area-7 design.
CELLS: List[Tuple[str, int, int, int, str, str]] = [
    ("7,4 S", 7, 4, 4, "D02-area7-7-4-S.png", "real area-7 design, walked from 8,8 S"),
    ("6,9 S", 6, 9, 4, "D03-area7-6-9-S.png", "real area-7 design, walked"),
    ("10,4 N", 10, 4, 0, "D04-area7-10-4-N.png", "real area-7 design, walked"),
    ("8,1 S", 8, 1, 4, "D05-area7-8-1-S.png", "real area-7 design, walked"),
    ("14,4 N", 14, 4, 0, "E01-test7-entry-14-4-N.png", "TEST-ONLY entry design (not the real design)"),
]
RECORDED = {"7,4 S": (95.82, 89.50), "6,9 S": (98.22, 76.38), "10,4 N": (97.42, 91.63),
            "8,1 S": (96.64, 79.96), "14,4 N": (97.68, 79.40)}   # docs/gfx-p11-area-designs.md, T15e (scanned, fixed)
OFFSET_RANGE = 3
WALL_EGA = (6, 7, 15)  # survey brown, light grey, white (wall faces in the PoR view)
SKY_EGA = 11           # light cyan (85,255,255): the backdrop sky in both the DOS and the model render
OFFPAL = 60            # squared-distance threshold for "off the EGA palette" (about 7.7 per channel)
LABEL = "survey render (por_render_view), not a PoR capture"


class Refusal(Exception):
    pass


def _check_out(out: Path) -> Path:
    parts = [p.lower() for p in out.resolve().parts]
    if "data" not in parts:
        raise Refusal("--out must be under a data folder (got %s)" % out)
    return out


def _ega_index_of(rgb: Tuple[int, int, int]) -> Optional[int]:
    for i, c in enumerate(a2b.EGA):
        if tuple(c) == tuple(rgb):
            return i
    return None


def _shift_box(box: Tuple[int, int, int, int], dx: int, dy: int) -> Tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return (x0 + dx, y0 + dy, x1 + dx, y1 + dy)


def _share(pred: Sequence[Sequence[Tuple[int, int, int]]], cap: Sequence[Sequence[Tuple[int, int, int]]]) -> int:
    n = 0
    for r in range(a2b.PANE):
        for c in range(a2b.PANE):
            if all(abs(pred[r][c][k] - cap[r][c][k]) <= a2b.TOL for k in range(3)):
                n += 1
    return n


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def classes(pred_idx: Sequence[Sequence[Optional[int]]], cap: Sequence[Sequence[Tuple[int, int, int]]]) -> Dict[str, Any]:
    """Confusion of survey EGA index against the DOS pixel's nearest EGA index, at the scanned box."""
    conf: Dict[Tuple[str, int], int] = {}
    off_palette = 0
    mismatch_by_class: Dict[str, int] = {}
    mismatch = 0
    band = [[0] * 11 for _ in range(11)]     # mismatch pixels per 8x8 pane cell (row band, column band)
    band_44_47 = 0                           # mismatch pixels in pane rows 44-47 (the lower half of band 5)
    sky_on_wall = 0                          # survey wall colour (6 brown, 7 light grey, 15 white) drawn as sky (11)
    for r in range(a2b.PANE):
        for c in range(a2b.PANE):
            s = pred_idx[r][c]
            s_key = "none" if s is None else str(s)
            near, dist = a2b.near_colour(cap[r][c], a2b.EGA)
            if dist > OFFPAL:
                off_palette += 1
            conf[(s_key, near)] = conf.get((s_key, near), 0) + 1
            if s is None or s != near:
                mismatch += 1
                mismatch_by_class[s_key] = mismatch_by_class.get(s_key, 0) + 1
                band[r // 8][c // 8] += 1
                if 44 <= r <= 47:
                    band_44_47 += 1
                if s in WALL_EGA and near == SKY_EGA:
                    sky_on_wall += 1
    top = sorted(conf.items(), key=lambda kv: -kv[1])
    top_pairs = [{"survey_ega": k[0], "dos_ega": k[1], "pixels": v} for k, v in top if k[0] != str(k[1])][:12]
    return {"mismatch_pixels": mismatch, "mismatch_by_survey_ega": dict(sorted(mismatch_by_class.items(), key=lambda kv: -kv[1])),
            "sky_on_wall_pixels": sky_on_wall, "mismatch_rows_44_47": band_44_47, "mismatch_band_grid_8px": band,
            "dos_off_palette_pixels": off_palette, "top_mismatch_pairs": top_pairs}


def views_check(root: Path, diag_dir: Optional[Path]) -> Dict[str, Any]:
    """Which screenshot each view of the a2b diag run read. The diag folder holds one 3x-scaled capture per view
    (dos-capture-<x>-<y>-<facing>.png, 264x264 = the 88x88 pane at the fixed box, upscaled by 3). Each one is
    compared pixel by pixel with the fixed-box sample of every T15e screenshot; the match is the source."""
    out: Dict[str, Any] = {"diag_dir": None, "views": []}
    if diag_dir is None or not diag_dir.is_dir():
        return out
    from PIL import Image
    out["diag_dir"] = str(diag_dir)
    samples = {}
    for label, _, _, _, name, _ in CELLS:
        png = root / name
        if png.is_file():
            samples[label] = a2b.sample_dos(png, sc.FIXED_BOX)
    for cap in sorted(diag_dir.glob("dos-capture-*.png")):
        px = Image.open(cap).convert("RGB").load()
        if Image.open(cap).size != (3 * a2b.PANE, 3 * a2b.PANE):
            out["views"].append({"file": str(cap), "note": "not 264x264; not compared"})
            continue
        best = None
        for label, smp in samples.items():
            eq = sum(1 for r in range(a2b.PANE) for c in range(a2b.PANE) if px[3 * c + 1, 3 * r + 1] == smp[r][c])
            if best is None or eq > best[1]:
                best = (label, eq)
        exact = [label for label, smp in samples.items()
                 if all(px[3 * c + 1, 3 * r + 1] == smp[r][c] for r in range(a2b.PANE) for c in range(a2b.PANE))]
        out["views"].append({"file": str(cap), "sha256": file_sha(cap), "exact_source": exact,
                             "best_source": best[0], "best_equal_px": best[1]})
    return out


def run(args: argparse.Namespace) -> Dict[str, Any]:
    install = Path(args.install) if args.install else Path(os.environ.get("OPENUA_POR_INSTALL", ""))
    survey = Path(args.survey)
    if not survey.is_dir():
        raise Refusal("survey folder not found: %s" % survey)
    if not install.is_dir():
        raise Refusal("PoR install not found: %s" % install)
    wd = [int(v) for v in args.wd_sets.split(",")]
    if len(wd) != 3:
        raise Refusal("--wd-sets needs three values")
    wd_sets = {1: wd[0], 2: wd[1], 3: wd[2]}
    root = Path(args.root)
    keys = sorted({(x, y, f) for _, x, y, f, _, _ in CELLS})
    frames: Dict[bool, Dict[Tuple[int, int, int], List[List[Tuple[int, int, int]]]]] = {}
    for spill in (False, True):
        frames[spill] = sc.survey_frames(survey, install, args.area, wd_sets, spill, keys)
    rows: List[Dict[str, Any]] = []
    for label, x, y, f, name, note in CELLS:
        png = root / name
        if not png.is_file():
            raise Refusal("screenshot not found: %s" % png)
        rec: Dict[str, Any] = {"cell": label, "key": [x, y, f], "png": str(png), "png_sha256": file_sha(png),
                               "note": note, "label_model": LABEL}
        for spill in (False, True):
            r = sc.score_png(png, frames[spill][(x, y, f)])
            rec["spill_%s" % ("on" if spill else "off")] = {"scanned_share": r["scanned_share"],
                                                           "fixed_share": r["fixed_share"],
                                                           "scanned_within": r["scanned_within"]}
        base = frames[False][(x, y, f)]
        cap_box = a2b.sample_dos(png, sc.SCANNED_BOX)
        rec["recorded_t15e"] = {"scanned": RECORDED[label][0], "fixed": RECORDED[label][1]}
        rec["score_scanned_off"] = rec["spill_off"]["scanned_share"]
        best = None
        grid = {}
        for dy in range(-OFFSET_RANGE, OFFSET_RANGE + 1):
            for dx in range(-OFFSET_RANGE, OFFSET_RANGE + 1):
                cap = a2b.sample_dos(png, _shift_box(sc.SCANNED_BOX, dx, dy))
                s = round(100.0 * _share(base, cap) / sc.PANE_PIXELS, 2)
                grid["%d,%d" % (dx, dy)] = s
                key = (s, -(abs(dx) + abs(dy)))          # ties go to the smallest shift
                if best is None or key > best[3]:
                    best = (s, dx, dy, key)
        rec["offset_grid_scanned_off"] = grid
        rec["offset_best"] = {"share": best[0], "dx": best[1], "dy": best[2]}
        rec["offset_zero_share"] = grid["0,0"]
        pred_idx = [[_ega_index_of(v) if v is not None else None for v in row] for row in base]
        rec["classes"] = classes(pred_idx, cap_box)
        rows.append(rec)
    views = views_check(root, Path(args.a2b_diag_dir) if args.a2b_diag_dir else None)
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": "static-read-only", "playable": False,
            "labels": ["OBSERVED", "MEAS", "HYPOTHESIS"], "survey": str(survey), "wd_sets": wd, "area": args.area,
            "tol": a2b.TOL, "offpal": OFFPAL, "cells": rows, "views": views}


def render_md(rep: Dict[str, Any]) -> str:
    out = ["# gfx_q1_area7_diag: area-7 cells, model (survey render) against DOS", "",
           "Status: static, read-only. Survey = %s (sets %s). The survey render is a MODEL, not a PoR capture." %
           (rep["survey"], rep["wd_sets"]), "",
           "| cell | note | scanned (spill off) | scanned (spill on) | recorded T15e scanned / fixed | best offset (share) | mismatch px | off-palette DOS px |",
           "|---|---|---:|---:|---|---|---:|---:|"]
    for c in rep["cells"]:
        out.append("| %s | %s | %.2f | %.2f | %.2f / %.2f | dx %d dy %d (%.2f) | %d | %d |" % (
            c["cell"], c["note"], c["spill_off"]["scanned_share"], c["spill_on"]["scanned_share"],
            c["recorded_t15e"]["scanned"], c["recorded_t15e"]["fixed"], c["offset_best"]["dx"], c["offset_best"]["dy"],
            c["offset_best"]["share"], c["classes"]["mismatch_pixels"], c["classes"]["dos_off_palette_pixels"]))
    out += ["", "## Mismatch pixels by survey EGA index (scanned box, spill off)", ""]
    for c in rep["cells"]:
        out.append("- %s: %s; top pairs (survey -> DOS nearest): %s" % (
            c["cell"], c["classes"]["mismatch_by_survey_ega"],
            ", ".join("%s->%s x%d" % (p["survey_ega"], p["dos_ega"], p["pixels"]) for p in c["classes"]["top_mismatch_pairs"][:6])))
    out += ["", "## Pane rows 44-47 (survey wall colour drawn as sky by DOS)", ""]
    for c in rep["cells"]:
        out.append("- %s: %d of %d mismatch px in rows 44-47; %d of %d mismatch px are survey wall colour drawn as sky" % (
            c["cell"], c["classes"]["mismatch_rows_44_47"], c["classes"]["mismatch_pixels"],
            c["classes"]["sky_on_wall_pixels"], c["classes"]["mismatch_pixels"]))
    out += ["", "## a2b diag run: which T15e screenshot each view's capture came from", ""]
    for v in rep["views"].get("views", []):
        out.append("- %s: exact source %s; best source %s (%s of 7744 px)" % (
            Path(v["file"]).name, v.get("exact_source", v.get("note")), v.get("best_source"), v.get("best_equal_px")))
    out.append("")
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", default=None, help="PoR install (default OPENUA_POR_INSTALL)")
    ap.add_argument("--survey", required=True, type=Path)
    ap.add_argument("--area", type=int, default=7)
    ap.add_argument("--wd-sets", default="7,8,23")
    ap.add_argument("--root", default=T15E, help="folder holding the T15e screenshots")
    ap.add_argument("--a2b-diag-dir", default=None, type=Path,
                    help="folder of the a2b diag run (e.g. data/work/gfx-T15e/diag-area7) holding dos-capture-*.png")
    ap.add_argument("--out", required=True, type=Path)
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out = _check_out(args.out)
        rep = run(args)
    except (Refusal, sc.Refusal, a2b.Refusal) as exc:
        print("gfx_q1_area7_diag: refused: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / "gfx_q1_area7_diag.json").write_text(json.dumps(rep, indent=1) + "\n", encoding="utf-8", newline="\n")
    (out / "gfx_q1_area7_diag.md").write_text(render_md(rep), encoding="utf-8", newline="\n")
    for c in rep["cells"]:
        print("%-7s scanned off %6.2f on %6.2f  recorded %5.2f  best offset dx%+d dy%+d %6.2f" % (
            c["cell"], c["spill_off"]["scanned_share"], c["spill_on"]["scanned_share"], c["recorded_t15e"]["scanned"],
            c["offset_best"]["dx"], c["offset_best"]["dy"], c["offset_best"]["share"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
