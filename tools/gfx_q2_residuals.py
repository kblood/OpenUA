#!/usr/bin/env python3
"""gfx_q2_residuals.py -- G-ART round Q, wave 2, T-Q2: static per-call draw map for the row 44-47 / row 16 residuals.

Status: STATIC, read-only, playable: false. No DOS run, no window, no write outside --out.
Reads: the PoR install (GEO*.DAX blocks, survey renders via tools/gfx_p11_dos_score.py), module GEO files and
TLB/BACK files of the P11 / P4 packages, DOS screenshots already on disk, and src/engine/boot.c (grep only).
Refuses any input under data/work/frua-dos (the live DOS work copy) -- only frua-dos-shots and
frua-dos-backup-D5e are read from that family.

Labels in every output: MEAS (measured by this run on the named file), ASSUME (named where used),
HYPOTHESIS (not settled here), OBSERVED (read from a file or a grep of a source file).

For each view in VIEWS (area 1 4,7 S; area 6 5,9 S; area 7 7,4 S and 8,1 S) it:
  1. CALLS     the PoR walk calls (gpr.scene_calls on the PoR GEO block of that area) and the module walk calls
               (the same walk on the module GEO); whether the two lists are equal.
  2. FOOTPRINT for each call, the pixels its own pieces write in the pane (a2b.predict_walls on that one call,
               stored bearings, far caps on). Rows 44-47 (the band) and row 16 are counted.
  3. DOS       each call's footprint, counted against the DOS screenshot (sample box = gfx_p11_dos_score
               SCANNED_BOX, nearest EGA index): how many of its band pixels the DOS shot shows as sky (EGA 11).
  4. UNCOVERED band pixels that no PoR call writes: DOS colour against the BACK picture 8 at that pixel and
               against the survey render (TOL 30 per channel). Tests "the backdrop shows through" (HYPOTHESIS 1).
  5. SURVEY    the survey render against DOS, per band (rows 44-47), row 16 and the rest (TOL 30).
  6. STOCK     the T14k stock-root area-6 5,9 S shot against the T15a variant-A shot of the same cell.
  7. BOOT      grep of src/engine/boot.c for backdrop / floor / horizon / sky lines (read only, line numbers).

Usage:
  python tools/gfx_q2_residuals.py --install "G:/Games/Pool of Radiance" --out data/work/gfx-q2/t-q2

Outputs (under --out, which must contain 'data'): gfx_q2_residuals.json, gfx_q2_residuals.md.
Exit codes: 0 ok; 2 refused (missing input, bad argument, output outside a data folder, frua-dos input).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import art_convert as ac  # noqa: E402
import gfx_a2b_view_diff as a2b  # noqa: E402
import gfx_dos_tlb as dt  # noqa: E402
import gfx_dos_backdrop as bd  # noqa: E402  (unedited: build_backdrop_master, parameters only)
import gfx_p11_dos_score as sc  # noqa: E402
import gfx_por_region as gpr  # noqa: E402
import por_view_geo_correlate as pvg  # noqa: E402

SCHEMA = "openua.gfx-q2-residuals"
SCHEMA_VERSION = 1
TOOL = "tools/gfx_q2_residuals.py"
PLAYABLE = False
LABELS = ["OBSERVED", "MEAS", "ASSUME", "HYPOTHESIS"]

PANE = a2b.PANE                       # 88
BAND = tuple(range(44, 48))           # pane rows 44-47 (lower half of the wall band)
ROW16 = 16
SKY = 11                              # light cyan (85,255,255): the backdrop sky
GREY = (7, 8)                         # light grey, dark grey (EGA)
TOL = a2b.TOL                         # 30 per channel
ART_SETS = [14, 15, 16]
BACKDROP_ID = 8
BOOT_C = ROOT / "src" / "engine" / "boot.c"
BOOT_RE = re.compile(r"(?i)(backdrop|horizon|floor|sky)")
BOOT_MAX = 60

SURVEYS = ROOT / "data" / "work" / "por-survey"
GFX_P4 = ROOT / "data" / "work" / "gfx-p4" / "pkg"
GFX_P11 = ROOT / "data" / "work" / "gfx-p11"
SHOTS = ROOT / "data" / "work" / "frua-dos-shots"

# One entry per view. wd: the PoR block of WALLDEF sets 1-3 (render-synth-*.md). por_block: GEO.DAX/ID read from
# the install. module/tlb/back: the design GEO and the package TLB/BACK that the DOS shot was taken with (ASSUME,
# named in docs/gfx-q2-residuals.md section 1).
VIEWS: List[Dict[str, Any]] = [
    dict(id="A1 4,7 S", area=1, x=4, y=7, f=4, survey=SURVEYS / "synth-area1-GEO1_18", wd={1: 1, 2: 3, 3: 5},
         por_block="GEO1.DAX/18", module=GFX_P11 / "1" / "POR1B18.DSN" / "GEO005.DAT",
         tlb=GFX_P4 / "area1-level" / "DISK2" / "8X8DC.TLB", back=GFX_P4 / "area1-level" / "DISK2" / "BACK.TLB",
         shot=SHOTS / "T15d" / "26-W1-4-7-S.png", recorded=98.30,
         note="area-1 level pack (POR1B18 renumbered to start area 5), T15d screen 26"),
    dict(id="A6 5,9 S", area=6, x=5, y=9, f=4, survey=SURVEYS / "synth-area6-GEO6_1", wd={1: 2, 2: 6, 3: 6},
         por_block="GEO6.DAX/1", module=GFX_P11 / "6" / "POR6B1.DSN" / "GEO006.DAT",
         tlb=GFX_P4 / "area6-level" / "DISK2" / "8X8DC.TLB", back=GFX_P4 / "area6-level" / "DISK2" / "BACK.TLB",
         shot=SHOTS / "T15a" / "27-A6-variantA-5-9-S.png", recorded=99.07,
         note="variant A (T15a screen 27); T14k screen 31 is the stock-root shot of the same cell"),
    dict(id="A7 7,4 S", area=7, x=7, y=4, f=4, survey=SURVEYS / "synth-area7-GEO7_17", wd={1: 7, 2: 8, 3: 23},
         por_block="GEO7.DAX/17", module=GFX_P11 / "7" / "POR7B17.DSN" / "GEO007.DAT",
         tlb=GFX_P4 / "area7-level" / "DISK2" / "8X8DC.TLB", back=GFX_P4 / "area7-level" / "DISK2" / "BACK.TLB",
         shot=SHOTS / "T15e" / "D02-area7-7-4-S.png", recorded=95.82,
         note="real area-7 design (T15e screen D02)"),
    dict(id="A7 8,1 S", area=7, x=8, y=1, f=4, survey=SURVEYS / "synth-area7-GEO7_17", wd={1: 7, 2: 8, 3: 23},
         por_block="GEO7.DAX/17", module=GFX_P11 / "7" / "POR7B17.DSN" / "GEO007.DAT",
         tlb=GFX_P4 / "area7-level" / "DISK2" / "8X8DC.TLB", back=GFX_P4 / "area7-level" / "DISK2" / "BACK.TLB",
         shot=SHOTS / "T15e" / "D05-area7-8-1-S.png", recorded=96.64,
         note="real area-7 design (T15e screen D05)"),
]
STOCK_PAIR = (SHOTS / "T14k" / "31-area6-5-9-S.png", SHOTS / "T15a" / "27-A6-variantA-5-9-S.png")


class Refusal(Exception):
    pass


def _check_out(out: Path) -> Path:
    out = out.resolve()
    if "data" not in out.parts:
        raise Refusal("output must be under a data folder: %s" % out)
    return out


def _check_in(path: Path) -> Path:
    """Refuse the live DOS work copy. Only frua-dos-shots and frua-dos-backup-D5e are read from that family."""
    p = str(path).replace("\\", "/")
    if "/frua-dos/" in p or p.endswith("/frua-dos") or "frua-dos-backup-" in p and "frua-dos-backup-D5e" not in p:
        raise Refusal("input under the live DOS folder family is not read here: %s" % path)
    if not path.exists():
        raise Refusal("input not found: %s" % path)
    return path


def file_sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_por_block(install: Path, block: str) -> Dict[Tuple[int, int], Dict[str, Tuple[int, int]]]:
    """PoR GEO block (read only) -> {(x, y): {N/E/S/W: (slot, door)}}, the same shape as a2b.load_por."""
    _raw, cells = pvg.load_geo_block(install, block)
    return {(c["x"], c["y"]): {k: (c["edges"][k][0], c["edges"][k][1]) for k in a2b.EDGE_NAMES} for c in cells}


def _in_band(r: int) -> bool:
    return r in BAND


def footprint(call: Tuple[int, int, int, int], tlb_sets: Dict[int, bytes]) -> Dict[str, Any]:
    """Pixels one call writes (its own pieces only), as EGA indices, with rows 44-47 and row 16 counts."""
    pred = a2b.predict_walls([call], ART_SETS, tlb_sets, placement="stored")
    frame = pred["frame"]
    mask = [[frame[r][c] is not None for c in range(PANE)] for r in range(PANE)]
    n_all = sum(sum(1 for v in row if v) for row in mask)
    n_band = sum(1 for r in BAND for c in range(PANE) if mask[r][c])
    n_16 = sum(1 for c in range(PANE) if mask[ROW16][c])
    rows = [r for r in range(PANE) if any(mask[r])]
    return {"mask": mask, "frame": frame, "px": n_all, "band_px": n_band, "row16_px": n_16,
            "rows": [min(rows), max(rows)] if rows else None}


def call_record(i: int, call: Tuple[int, int, int, int], src: str, fp: Dict[str, Any],
                in_module: bool) -> Dict[str, Any]:
    run, slot, row, col = call
    return {"i": i, "src": src, "run": a2b.RUN_LETTERS[run], "slot": slot, "row": row, "col": col,
            "pieces": [(p["role"], p["idx"]) for p in a2b.dos_pieces_for(slot, run)] if slot else [],
            "footprint_px": fp["px"], "band_px": fp["band_px"], "row16_px": fp["row16_px"],
            "pane_rows": fp["rows"], "in_module_walk": in_module}


def analyse_view(v: Dict[str, Any], install: Path) -> Dict[str, Any]:
    x, y, f = v["x"], v["y"], v["f"]
    for key in ("survey", "module", "tlb", "back", "shot"):
        _check_in(Path(v[key]))
    por = a2b._slot_dict(load_por_block(install, v["por_block"]))
    module = a2b._slot_dict(a2b.load_module(Path(v["module"])))
    calls_p = gpr.scene_calls(por, x, y, f)
    calls_m = gpr.scene_calls(module, x, y, f)
    m_set = set(calls_m)
    tlb_sets = a2b.load_sets(Path(v["tlb"]), ART_SETS)
    # module-side prediction over all its calls (what the engine model draws, ASSUME placement stored)
    model = a2b.predict_walls(calls_m, ART_SETS, tlb_sets, placement="stored")["frame"]
    # DOS capture and survey render (same box and metric as gfx_p11_dos_score / gfx_q1_area7_diag)
    shot = Path(v["shot"])
    dos_rgb = a2b.sample_dos(shot, sc.SCANNED_BOX)
    dos_idx = [[a2b.near_colour(dos_rgb[r][c], a2b.EGA)[0] for c in range(PANE)] for r in range(PANE)]
    survey = sc.survey_frames(Path(v["survey"]), install, v["area"], v["wd"], False, [(x, y, f)])[(x, y, f)]
    back_rgb = a2b.backdrop_rgb(Path(v["back"]), BACKDROP_ID)
    # per-call map
    recs: List[Dict[str, Any]] = []
    cover = [[False] * PANE for _ in range(PANE)]          # any PoR call writes this pixel
    for i, c in enumerate(calls_p):
        fp = footprint(c, tlb_sets)
        rec = call_record(i, c, "por", fp, c in m_set)
        n_b = n_sky = n_match = 0
        for r in BAND:
            for cc in range(PANE):
                if not fp["mask"][r][cc]:
                    continue
                n_b += 1
                cover[r][cc] = True
                d = dos_idx[r][cc]
                n_sky += d == SKY
                n_match += d == fp["frame"][r][cc]
        n16 = n16_sky = 0
        for cc in range(PANE):
            if fp["mask"][ROW16][cc]:
                n16 += 1
                n16_sky += dos_idx[ROW16][cc] == SKY
        rec["dos_band_px"] = n_b
        rec["dos_sky_in_band"] = n_sky
        rec["dos_match_in_band"] = n_match
        rec["dos_row16_px"] = n16
        rec["dos_sky_in_row16"] = n16_sky
        recs.append(rec)
    for c in calls_m:
        if c not in set(calls_p):
            fp = footprint(c, tlb_sets)
            recs.append(call_record(-1, c, "module-only", fp, True))
    # uncovered band pixels: no PoR call writes them
    unc = {"n": 0, "dos_eq_backdrop": 0, "dos_eq_survey": 0, "dos_sky": 0, "dos_grey": 0}
    unc_rows: Dict[str, int] = {}
    unc_survey: Dict[str, int] = {}
    for r in BAND:
        for cc in range(PANE):
            if cover[r][cc]:
                continue
            unc["n"] += 1
            unc_rows[str(r)] = unc_rows.get(str(r), 0) + 1
            d = dos_rgb[r][cc]
            unc["dos_eq_backdrop"] += _near(d, back_rgb[r][cc]) if r < len(back_rgb) and cc < len(back_rgb[r]) else 0
            unc["dos_eq_survey"] += _near(d, survey[r][cc])
            unc["dos_sky"] += dos_idx[r][cc] == SKY
            unc["dos_grey"] += dos_idx[r][cc] in GREY
            ek = str(a2b.EGA.index(tuple(survey[r][cc])) if tuple(survey[r][cc]) in a2b.EGA else "off")
            unc_survey[ek] = unc_survey.get(ek, 0) + 1
    # model-wall vs DOS per band and row 16
    mv = {"band_wall_px": 0, "band_wall_dos_sky": 0, "row16_wall_px": 0, "row16_wall_dos_sky": 0}
    for r in range(PANE):
        for cc in range(PANE):
            if model[r][cc] is None:
                continue
            if r in BAND:
                mv["band_wall_px"] += 1
                mv["band_wall_dos_sky"] += dos_idx[r][cc] == SKY
            if r == ROW16:
                mv["row16_wall_px"] += 1
                mv["row16_wall_dos_sky"] += dos_idx[r][cc] == SKY
    # survey render against DOS, per band
    sv = {"band": [0, 0], "row16": [0, 0], "rest": [0, 0]}
    for r in range(PANE):
        for cc in range(PANE):
            k = "band" if r in BAND else ("row16" if r == ROW16 else "rest")
            sv[k][1] += 1
            sv[k][0] += 0 if _near(dos_rgb[r][cc], survey[r][cc]) else 1
    surv = {k: {"mismatch": v[0], "px": v[1]} for k, v in sv.items()}
    dos_all = sum(1 for r in range(PANE) for cc in range(PANE) if _near(dos_rgb[r][cc], survey[r][cc]))
    share = round(100.0 * dos_all / (PANE * PANE), 2)
    return {"id": v["id"], "area": v["area"], "cell": [x, y, f], "note": v["note"],
            "shot": str(shot), "shot_sha256": file_sha(shot), "recorded_scanned_share": v["recorded"],
            "survey_vs_dos_scanned_share": share, "survey_vs_dos_by_band": surv,
            "walk_calls_equal": calls_p == calls_m,
            "n_por_calls": len(calls_p), "n_module_calls": len(calls_m),
            "por_calls_missing_in_module": [list(c) for c in calls_p if c not in m_set],
            "module_calls_missing_in_por": [list(c) for c in calls_m if c not in set(calls_p)],
            "calls": recs,
            "band_calls": sum(1 for r in recs if r["src"] == "por" and r["band_px"] > 0),
            "band_calls_in_module": sum(1 for r in recs if r["src"] == "por" and r["band_px"] > 0
                                        and r["in_module_walk"]),
            "row16_calls": sum(1 for r in recs if r["src"] == "por" and r["row16_px"] > 0),
            "row16_calls_dos_sky": sum(1 for r in recs if r["src"] == "por" and r["row16_px"] > 0
                                       and r.get("dos_sky_in_row16", 0) > 0),
            "uncovered_band": dict(unc, rows=unc_rows, survey_ega_index=unc_survey),
            "model_wall_vs_dos": mv}


def _near(rgb: Sequence[int], other: Optional[Sequence[int]]) -> bool:
    if other is None:
        return False
    return all(abs(int(rgb[k]) - int(other[k])) <= TOL for k in range(3))


def stock_pair(a: Path, b: Path) -> Dict[str, Any]:
    ra = a2b.sample_dos(a, sc.SCANNED_BOX)
    rb = a2b.sample_dos(b, sc.SCANNED_BOX)
    out = {"a": str(a), "b": str(b), "a_sha256": file_sha(a), "b_sha256": file_sha(b),
           "identical_files": file_sha(a) == file_sha(b)}
    diff = [(r, c) for r in range(PANE) for c in range(PANE) if not _near(ra[r][c], rb[r][c])]
    out["pane_mismatch_tol30"] = len(diff)
    out["band_mismatch_tol30"] = sum(1 for r, _c in diff if r in BAND)
    out["row16_mismatch_tol30"] = sum(1 for r, _c in diff if r == ROW16)
    out["rows_with_mismatch"] = sorted({r for r, _c in diff})[:40]
    return out


def band_union(survey: Path, install: Path, area: int, wd: Dict[int, int], por_block: str,
               module: Path, tlb: Path) -> Dict[str, Any]:
    """Would ONE fixed backdrop patch in rows 44-47 fit every survey view of this area (MEAS, static)?

    W_k = band pixels that no PoR walk call writes in survey view k and that the survey colours 6 or 7.
    C   = union of W_k over the views (the patch a BACK variant would have to carry).
    Conflict = a pixel of C that survey view k' shows as sky (EGA 11) and no wall call covers in k'. A fixed
    patch would paint a wall colour where PoR shows sky there.
    """
    recs = [json.loads(line) for line in (survey / "views.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    keys = sorted({(int(r["x"]), int(r["y"]), int(r["facing"])) for r in recs})
    por = a2b._slot_dict(load_por_block(install, por_block))
    tlb_sets = a2b.load_sets(tlb, ART_SETS)
    frames = sc.survey_frames(survey, install, area, wd, False, keys)
    cover: Dict[Tuple[int, int, int], List[List[bool]]] = {}
    for k in keys:
        grid = [[False] * PANE for _ in range(PANE)]
        for c in gpr.scene_calls(por, k[0], k[1], k[2]):
            m = footprint(c, tlb_sets)["mask"]
            for r in range(PANE):
                for cc in range(PANE):
                    grid[r][cc] = grid[r][cc] or m[r][cc]
        cover[k] = grid
    def ega(k: Tuple[int, int, int], r: int, c: int) -> Optional[int]:
        rgb = tuple(frames[k][r][c])
        return a2b.EGA.index(rgb) if rgb in a2b.EGA else None
    colours: Dict[Tuple[int, int], set] = {}
    W: Dict[Tuple[int, int, int], List[Tuple[int, int]]] = {}
    for k in keys:
        W[k] = []
        for r in BAND:
            for c in range(PANE):
                if not cover[k][r][c] and ega(k, r, c) in (6, 7):
                    W[k].append((r, c))
                    colours.setdefault((r, c), set()).add(ega(k, r, c))
    C = sorted(colours)
    conflict_px = [px for px in C if len(colours[px]) > 1]
    sky_conf: Dict[Tuple[int, int, int], int] = {}
    other_conf = 0
    for k in keys:
        n = 0
        for (r, c) in C:
            if cover[k][r][c]:
                continue
            e = ega(k, r, c)
            if e == SKY:
                n += 1
            elif e not in (6, 7):
                other_conf += 1
        if n:
            sky_conf[k] = n
    # net gain of a fixed per-pixel patch (consensus colour = most common uncovered colour at that pixel)
    cons: Dict[Tuple[int, int], int] = {}
    for px, cols in colours.items():
        counts = {}
        for k in keys:
            if not cover[k][px[0]][px[1]] and ega(k, px[0], px[1]) is not None and (px[0], px[1]) in set(W[k]):
                counts[ega(k, px[0], px[1])] = counts.get(ega(k, px[0], px[1]), 0) + 1
        cons[px] = max(counts, key=lambda e: (counts[e], -e))
    base_mis = cand_mis = 0
    per_dos: Dict[str, Dict[str, int]] = {}
    hist: Dict[str, int] = {}
    for k in keys:
        b_k = c_k = 0
        for r in BAND:
            for cc in range(PANE):
                if cover[k][r][cc]:
                    continue
                e = ega(k, r, cc)
                if e == SKY or e is None and False:
                    continue
                if e is None:
                    continue
                hist[str(e)] = hist.get(str(e), 0) + 1
                b_k += 1                      # current FRUA shows sky (11) here, so every non-sky px is a mismatch
                if (r, cc) in cons and e != cons[(r, cc)]:
                    c_k += 1
                elif (r, cc) not in cons:
                    c_k += 1
        base_mis += b_k
        cand_mis += c_k
        key = "%d,%d,%d" % k
        if any(d["id"] for d in []):
            pass
        if key in {"%d,%d,%d" % (v["x"], v["y"], v["f"]) for v in VIEWS if v["area"] == area}:
            per_dos[key] = {"baseline_mismatch_band": b_k, "patch_mismatch_band": c_k}
    per_view = {"%d,%d,%d" % k: len(W[k]) for k in keys if W[k]}
    dos_keys = {"%d,%d,%d" % (v["x"], v["y"], v["f"]): v["id"] for v in VIEWS if v["area"] == area}
    return {"area": area, "views": len(keys), "uncovered_band_px_by_view": per_view,
            "union_px": len(C), "union_px_with_colour_conflict": len(conflict_px),
            "views_with_sky_conflict": len(sky_conf), "sky_conflict_px_total": sum(sky_conf.values()),
            "sky_conflict_views": {k: v for k, v in sorted(sky_conf.items())[:12]},
            "other_colour_conflicts": other_conf, "union_rows": sorted({r for r, _c in C}),
            "survey_colour_hist_uncovered_band": hist,
            "band_mismatch_baseline_total": base_mis, "band_mismatch_patch_total": cand_mis,
            "dos_view_band_mismatch": per_dos,
            "consensus": {"%d,%d" % px: e for px, e in sorted(cons.items())},
            "dos_views": dos_keys}


CAND_FLOOR_ROW = 44                    # stock BACK 8 has sky in rows 0-47 and floor from row 48 (MEAS)
CAND_CEILING_ROWS = 44                 # the tool paints rows < ceiling_rows sky, so it is set to the floor row
CAND_OUT = ROOT / "data" / "work" / "gfx-q2" / "t-q2" / "candidate"


def candidate_back(base: Path, area: int, sky_rgb: Tuple[int, int, int]) -> Dict[str, Any]:
    """Write a BACK variant with the floor from row 44 (tools/gfx_dos_backdrop.py, parameters only)."""
    out = CAND_OUT / ("area%d" % area) / "BACK.TLB"
    out.parent.mkdir(parents=True, exist_ok=True)
    new = bd.build_backdrop_master(base.read_bytes(), BACKDROP_ID, sky_rgb, (170, 85, 0),
                                   CAND_CEILING_ROWS, CAND_FLOOR_ROW)
    out.write_bytes(new)
    return {"path": str(out), "sha256": file_sha(out), "base": str(base), "base_sha256": file_sha(base),
            "sky_rgb": list(sky_rgb), "floor_rgb": [170, 85, 0], "ceiling_rows": CAND_CEILING_ROWS,
            "floor_row": CAND_FLOOR_ROW}


def composite_share(v: Dict[str, Any], install: Path, back: Path, calls_m: Any, tlb_sets: Dict[int, bytes],
                    dos_rgb: List[List[Tuple[int, int, int]]]) -> float:
    """Predicted composite (walls over this BACK picture, ASSUME stored placement) against the DOS pane."""
    walls = a2b.predict_walls(calls_m, ART_SETS, tlb_sets, placement="stored")["frame"]
    rgb_of_wall: Dict[int, Tuple[int, int, int]] = {}
    for sid in ART_SETS:
        for byte, rgb in a2b.set_palette_rgb(tlb_sets[sid]).items():
            rgb_of_wall.setdefault(byte - a2b.BAND_BASE, rgb)
    comp = a2b.compose(a2b.backdrop_rgb(back, BACKDROP_ID), walls, rgb_of_wall)
    ok = sum(1 for r in range(PANE) for c in range(PANE) if _near(dos_rgb[r][c], comp[r][c]))
    return round(100.0 * ok / (PANE * PANE), 2)


GREY_INDEX = 146                       # BACK 8 uses only 144 (sky) and 145 (floor); 146 is free (MEAS)
GREY_RGB = (170, 170, 170)


def candidate_band_back(base: Path, area: int, sky_rgb: Tuple[int, int, int],
                        consensus: Dict[str, int]) -> Dict[str, Any]:
    """Per-pixel band variant: rows 44-47 take floor brown (145) or grey (146) by the survey consensus."""
    out = CAND_OUT / ("area%d-band" % area) / "BACK.TLB"
    out.parent.mkdir(parents=True, exist_ok=True)
    buf = base.read_bytes()
    leaf = ac.convert(dt.set_for_id(buf, BACKDROP_ID), to=ac.GLIB)
    pal, pic = bd.leaf_entries(leaf)
    pal = bytearray(bd.patch_palette(pal, sky_rgb, (170, 85, 0)))
    first = struct.unpack_from(">H", pal, 2)[0]
    off = 8 + 3 * (GREY_INDEX - first)
    pal[off:off + 3] = bytes(GREY_RGB)
    rows = struct.unpack_from(">HhhBB", pic, 0)[0]
    px = bytearray(pic[8:8 + rows * PANE])
    n = 0
    for key, e in consensus.items():
        r, c = (int(v) for v in key.split(","))
        idx = {6: 145, 7: GREY_INDEX}.get(e)
        if idx is not None:
            px[r * PANE + c] = idx
            n += 1
    new_pic = pic[:8] + bytes(px)
    new_leaf = bd.build_glib_leaf([bytes(pal), new_pic])
    out.write_bytes(dt.build_master(buf, {BACKDROP_ID: new_leaf}))
    return {"path": str(out), "sha256": file_sha(out), "base": str(base), "base_sha256": file_sha(base),
            "band_pixels_set": n, "grey_index": GREY_INDEX, "grey_rgb": list(GREY_RGB),
            "rule": "rows 44-47: survey consensus 6 -> index 145 (170,85,0), 7 -> index 146 (170,170,170)"}


def backdrop_candidates(install: Path, unions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for area, sky in ((1, (255, 255, 255)), (7, (85, 255, 255))):
        views = [v for v in VIEWS if v["area"] == area]
        base = Path(views[0]["back"])
        cons = next(u["consensus"] for u in unions if u["area"] == area)
        cands = {"A_floor44": candidate_back(base, area, sky),
                 "B_band_consensus": candidate_band_back(base, area, sky, cons)}
        for v in views:
            module = a2b._slot_dict(a2b.load_module(Path(v["module"])))
            calls_m = gpr.scene_calls(module, v["x"], v["y"], v["f"])
            tlb_sets = a2b.load_sets(Path(v["tlb"]), ART_SETS)
            dos_rgb = a2b.sample_dos(Path(v["shot"]), sc.SCANNED_BOX)
            key = (v["x"], v["y"], v["f"])
            target = sc.survey_frames(Path(v["survey"]), install, area, v["wd"], False, [key])[key]
            rec = {"id": v["id"], "area": area,
                   # calibration: the model composite against the DOS screenshot taken with the stock BACK
                   "calibration_baseline_vs_dos": composite_share(v, install, base, calls_m, tlb_sets, dos_rgb),
                   # prediction: the composite against the PoR survey render (the target), before and after
                   "baseline_vs_survey": composite_share(v, install, base, calls_m, tlb_sets, target),
                   "survey_vs_dos": round(100.0 * sum(1 for r in range(PANE) for c in range(PANE)
                                                       if _near(dos_rgb[r][c], target[r][c])) / (PANE * PANE), 2)}
            for tag, cand in cands.items():
                c = composite_share(v, install, Path(cand["path"]), calls_m, tlb_sets, target)
                rec["%s_vs_survey" % tag] = c
                rec["%s_delta_points" % tag] = round(c - rec["baseline_vs_survey"], 2)
            rec["candidates"] = cands
            rec["label"] = ("ASSUME: walls as predicted by a2b (stored placement) over the BACK picture; "
                            "target = survey render (a model of PoR, not a capture)")
            out.append(rec)
    return out

def boot_grep(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {"path": str(path), "present": False, "lines": []}
    lines = []
    for n, text in enumerate(path.read_text(encoding="latin-1").splitlines(), 1):
        if BOOT_RE.search(text):
            lines.append({"line": n, "text": text.strip()[:160]})
            if len(lines) >= BOOT_MAX:
                break
    return {"path": "src/engine/boot.c", "present": True, "lines": lines, "label": "OBSERVED (grep, read only)"}


def run(install: Path, out: Path) -> Dict[str, Any]:
    if not install.is_dir():
        raise Refusal("PoR install not found: %s" % install)
    views = [analyse_view(v, install) for v in VIEWS]
    stock = stock_pair(*[_check_in(p) for p in STOCK_PAIR])
    unions = []
    for area, label, v in ((1, "A1", VIEWS[0]), (7, "A7", VIEWS[2])):
        unions.append(band_union(Path(v["survey"]), install, area, v["wd"], v["por_block"],
                                 Path(v["module"]), Path(v["tlb"])))
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "playable": PLAYABLE,
            "labels": LABELS, "band_rows": list(BAND), "row16": ROW16, "tol": TOL, "views": views,
            "stock_pair": stock, "band_union": unions, "backdrop_candidates": backdrop_candidates(install, unions), "boot_c": boot_grep(BOOT_C), "install": str(install)}


def render_md(rep: Dict[str, Any]) -> str:
    L = ["# gfx_q2_residuals (T-Q2, MEAS unless marked)", "",
         "playable: false. Labels: " + ", ".join(rep["labels"]) + ". Band = pane rows 44-47; row 16 separate.", "",
         "| view | survey vs DOS (scanned) | recorded | PoR calls | module calls | walk equal | calls touching band | of which in module | calls touching row 16 | uncovered band px | uncovered = DOS backdrop | uncovered = DOS sky |",
         "|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|"]
    for v in rep["views"]:
        u = v["uncovered_band"]
        L.append("| %s | %.2f | %.2f | %d | %d | %s | %d | %d | %d | %d | %d | %d |" % (
            v["id"], v["survey_vs_dos_scanned_share"], v["recorded_scanned_share"], v["n_por_calls"],
            v["n_module_calls"], v["walk_calls_equal"], v["band_calls"], v["band_calls_in_module"],
            v["row16_calls"], u["n"], u["dos_eq_backdrop"], u["dos_sky"]))
    L.append("")
    for v in rep["views"]:
        L.append("## %s (%s)" % (v["id"], v["note"]))
        L.append("")
        L.append("| src | run | slot | row | col | pieces | px | band px | row16 px | pane rows | in module | DOS sky in band | DOS = model in band |")
        L.append("|---|---|---:|---:|---:|---|---:|---:|---:|---|---|---:|---:|")
        for r in v["calls"]:
            if r["band_px"] == 0 and r["row16_px"] == 0:
                continue
            L.append("| %s | %s | %d | %d | %d | %s | %d | %d | %d | %s | %s | %d/%d | %d |" % (
                r["src"], r["run"], r["slot"], r["row"], r["col"],
                " ".join("%s%d" % (p[0][:4], p[1]) for p in r["pieces"]), r["footprint_px"], r["band_px"],
                r["row16_px"], r["pane_rows"], r["in_module_walk"], r.get("dos_sky_in_band", 0),
                r.get("dos_band_px", 0), r.get("dos_match_in_band", 0)))
        L.append("")
    s = rep["stock_pair"]
    L += ["## Stock vs variant A, area 6 5,9 S (MEAS)", "",
          "identical files: %s; pane mismatches (TOL 30): %d; band: %d; row 16: %d" % (
              s["identical_files"], s["pane_mismatch_tol30"], s["band_mismatch_tol30"], s["row16_mismatch_tol30"]),
          ""]
    return "\n".join(L) + "\n"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[1].strip())
    p.add_argument("--install", required=True)
    p.add_argument("--out", required=True)
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out = _check_out(Path(args.out))
        rep = run(Path(args.install), out)
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / "gfx_q2_residuals.json").write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    (out / "gfx_q2_residuals.md").write_text(render_md(rep), encoding="utf-8")
    print("wrote %s" % (out / "gfx_q2_residuals.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
