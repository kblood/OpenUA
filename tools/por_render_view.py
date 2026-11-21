#!/usr/bin/env python3
"""Status: HYPOTHESIS RENDERER, observation-only. Binds no wall slot; playable: false.

Draws the Pool of Radiance first-person view (an 88x88 EGA-index image, an 11x11 grid
of 8x8 cells) from only: the GEO block, the party x, y and facing, the three WALLDEF
sets, the 8X8D banks, and a background model. It then pixel-diffs the render against
the captured original view of each explored pose.

Hypotheses (each is a hypothesis; none is an established PoR fact)
  H1 (inherited from tools/por_view_predict.py): the CoK/COAB Far -> Mid -> Near walk
     draws the relocated WALLDEF id into each cell; a later draw overwrites an earlier one.
     The walk is the predictor's own, run through tools/por_view_residual.py's recording
     context. A subclass keeps the full draw sequence per cell (the residual keeps only
     the last write, which is not enough once a transparent key is involved).
  H2 (partly verified): a cell with relocated id v of symbol set s shows the 8X8D bank tile
     v - SYMBOL_SET_FIX[s] of the bank paired with set s. Set 0 (ids 0x01..0x2D) uses
     8X8D1.DAX block 203, index v - 1 (the shared set-0 bank; partial evidence only).
     An id whose bank is missing or whose index is out of range draws nothing and is
     counted as unresolved. Id 0 draws nothing.
  H3 (from docs/por-m2-first-view-analysis.md, orphan section): colour 0xD in a tile is
     transparent. A pixel with 0xD keeps the content it had before that draw (the
     underlay). Each draw composites over the cell as it stands, so a keyed tile over an
     earlier opaque tile shows the earlier tile.
  H4 (learned, not hardcoded): before any draw, each view row holds one fixed background
     cell. Per survey (one area and one set triple) the background of row r is the most
     common observed cell, among the cells the walk predicts empty, in row r. The learned
     rows are reported. A holdout (learn on even seqs, score on odd seqs) is reported
     beside the in-sample score.

What it does
  * Reads EXPLORE_DIR/views.jsonl and explore.json (tools/por_view_geo_correlate: load_views,
    load_explore, load_geo_block, find_dax, packed_grid). Refuses a missing file, mixed GEO
    blocks, an area block that differs from the views, or a GEO body whose sha256 differs
    from explore.json.
  * Builds the three relocated WALLDEF tables with tools/por_view_predict.plan_wallsets
    (the same ECL-order loads, the same relocation, the same optional --wd-spill).
  * Builds the id -> 64-pixel tile map from the 8X8D banks (H2) with tools/por_view_predict
    (bank_for, load_8x8d) and tools/por_h2_orphans.unpack_cell.
  * render_view(geo, x, y, facing, tables, banks, background) -> 88x88 list of lists. It is
    importable and has no I/O.
  * For every view: renders, compares per pixel and per 8x8 cell with the captured view,
    and classifies each mismatching cell:
      predicted-empty     the walk draws nothing in the cell (H1)
      unresolved-only     every draw in the cell has no bank tile (H2 gap)
      underlay-dependent  the mismatch includes pixels where the last resolved tile has 0xD
      drawn-opaque        the cell has draws, and the mismatch is on opaque pixels only
  * Optionally writes side-by-side PNGs (original | render | diff) for the worst views,
    with a stdlib PNG writer and the EGA palette of tools/por_view_tiles.

Usage
  python tools/por_render_view.py EXPLORE_DIR --install DIR --area N \\
      --wd-set1 A --wd-set2 B --wd-set3 C [--wd-spill] \\
      [--png-dir D --max-png K] [--out-json F] [--out-md F]

  The off-map mode is fixed to 'wrap' (the predictor's primary mode) and piece 9 starts at
  table index 154, so the renderer and the predictor are compared on the same walk.

Exit codes: 0 ok; 2 refused (missing or malformed files, predictor refusals, bad options,
output inside the install folder, the traced walk disagreeing with the predictor).
Output is deterministic: sorted keys, no timestamps, no absolute paths. Stdlib only, plus
the tools named above.

NOT CLAIMED: a pixel-exact match on a survey is evidence for the hypotheses on that survey
only. Background learning uses the same views it is scored on (see the holdout line for
the out-of-sample figure). Nothing here binds a wall slot, a passability rule or art.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_h2_orphans as h2o
import por_map as pm
import por_view_geo_correlate as pvg
import por_view_predict as pp
import por_view_residual as rv
import por_view_tiles as pvt

SCHEMA = "openua.por-render-view"
SCHEMA_VERSION = 1
STATUS = "hypothesis-render-observation-only"
TOOL = "tools/por_render_view.py"
VIEW = pvt.VIEW_SIZE                 # 88
CELL = pvt.CELL                      # 8
CELLS = pvt.CELLS                    # 11
PIXELS = CELL * CELL                 # 64
KEY = 0xD                            # H3: transparent colour in a tile
OFFMAP = "wrap"                      # the predictor's primary off-map mode
PIECE9 = pp.PIECE9_START_TABLE       # 154
SET0_ARCHIVE = "8X8D1.DAX"           # H2: the shared set-0 bank
SET0_BANK_BLOCK = 203
CLASSES = ("predicted-empty", "unresolved-only", "underlay-dependent", "drawn-opaque")
TOP_WORST = 10
TOP_CAUSES = 10
TOP_UNRESOLVED = 10
DEFAULT_MAX_PNG = 5
PNG_SCALE = 2
PNG_GAP = 8
PNG_SIG = b"\x89PNG\r\n\x1a\n"
GAP_RGB = (96, 96, 96)
DIFF_MATCH_RGB = (40, 40, 40)
DIFF_MISMATCH_RGB = (255, 0, 0)
EGA_PALETTE = {idx: rgb for rgb, idx in pvt.EGA_RGB_TO_INDEX.items()}
HYPOTHESES = [
    "H1 (hypothesis, inherited from tools/por_view_predict.py): the far-to-near wall walk draws the relocated "
    "WALLDEF id into each cell; a later draw overwrites an earlier one.",
    "H2 (hypothesis, partly verified): a cell with relocated id v of set s shows 8X8D bank tile v - "
    "SYMBOL_SET_FIX[s] of the bank paired with set s; set 0 uses 8X8D1.DAX block 203, index v - 1. "
    "Id 0 draws nothing; a missing bank or index draws nothing (unresolved).",
    "H3 (hypothesis, docs/por-m2-first-view-analysis.md): colour 0xD in a tile is transparent; the pixel keeps "
    "the content it had before that draw (the underlay).",
    "H4 (hypothesis, learned from the survey, not hardcoded): before any draw each view row holds one fixed "
    "background cell, the most common observed cell among the predicted-empty cells of that row.",
]
STATEMENT = ("Hypothesis renderer, observation-only, one survey at a time. A pixel match on a survey is "
             "evidence for H1-H4 on that survey, not a rule. Background learning and scoring share the views "
             "(the holdout line is the out-of-sample figure). Binds no wall slot; playable: false.")


class Refusal(pvg.Refusal):
    """A named refusal (exit 2)."""


BACKGROUND_MODES = ("learned", "model")
MODEL_NOTE = ("Background is the procedural model of tools/por_background_model.py (a HYPOTHESIS with one free "
              "parameter, the sky colour), not learned from the views here. It is derived from the same captures "
              "it is scored on, so a match is not an independent prediction.")


def _check_background_args(background: str, sky: Optional[int]) -> None:
    """Refuse a bad --background/--sky combination. The model needs an explicit sky: no per-area sky is exposed."""
    if background not in BACKGROUND_MODES:
        raise Refusal(f"--background must be one of {', '.join(BACKGROUND_MODES)}, not {background!r}")
    if background == "learned":
        if sky is not None:
            raise Refusal("--sky is only valid with --background model")
        return
    if sky is None:
        raise Refusal("--background model needs --sky N (EGA index 0..15); no per-area sky is recorded "
                      "in tools/por_background_model.py")
    if isinstance(sky, bool) or not isinstance(sky, int) or not 0 <= sky <= 15:
        raise Refusal(f"--sky must be an EGA index 0..15, not {sky!r}")


def _model_background(sky: int) -> List[List[int]]:
    # Imported here, not at module level: por_background_model imports this module.
    import por_background_model as pbm
    return pbm.model_background(sky)


# ---------------------------------------------------------------------------
# Tile map (H2): relocated id -> 64 EGA indices
# ---------------------------------------------------------------------------

def id_tiles(filled: Dict[int, Dict[str, Any]], own: Dict[str, Any], set0: Dict[str, Any]
             ) -> Tuple[Dict[int, List[int]], Dict[str, Dict[str, Any]]]:
    """Map every relocated id that resolves to a bank tile, plus the status of each bank.

    Sets 1..3: the bank paired with the final write to the set (filled[s]['bank_block'] in the
    own 8X8D archive), index v - SYMBOL_SET_FIX[s]. Set 0: 8X8D1.DAX block 203, index v - 1.
    Each id is routed by its range (pp.symbol_set_of), as the predictor's H2 does."""
    tiles: Dict[int, List[int]] = {}
    status: Dict[str, Dict[str, Any]] = {}
    for s in (1, 2, 3):
        if s not in filled:
            status[str(s)] = {"file": own["file"], "block": None, "status": "empty-set", "tiles": None}
            continue
        bid = filled[s]["bank_block"]
        st, bank = pp.bank_for(own, bid)
        status[str(s)] = {"file": own["file"], "block": bid, "status": st,
                          "tiles": None if bank is None else len(bank)}
        if bank is None:
            continue
        for i, packed in enumerate(bank):
            v = pp.SYMBOL_SET_FIX[s] + i
            if 1 <= v <= 255 and pp.symbol_set_of(v) == s:
                tiles[v] = h2o.unpack_cell(packed)
    st, bank = pp.bank_for(set0, SET0_BANK_BLOCK)
    status["0"] = {"file": set0["file"], "block": SET0_BANK_BLOCK, "status": st,
                   "tiles": None if bank is None else len(bank)}
    if bank is not None:
        for i, packed in enumerate(bank):
            v = pp.SYMBOL_SET_FIX[0] + i
            if 1 <= v <= 255 and pp.symbol_set_of(v) == 0:
                tiles[v] = h2o.unpack_cell(packed)
    return tiles, status


# ---------------------------------------------------------------------------
# Walk with the full draw sequence (H1)
# ---------------------------------------------------------------------------

class _SeqTrace(rv._Trace):
    """The residual's recording context, plus the full draw sequence of every cell.

    rv._Trace keeps the owner of the LAST draw only (grid, writes, owner). This subclass
    records every draw in order, as (tile id, piece, slot, pass, distance), and then calls
    the parent so the last-draw bookkeeping stays identical to the residual tool's."""

    def __init__(self, geo, offmap: str, wd, piece9: int) -> None:
        super().__init__(geo, {}, offmap, wd, piece9)
        self.seq: List[List[List[Tuple[int, int, int, str, int]]]] = [
            [[] for _ in range(CELLS)] for _ in range(CELLS)]

    def piece(self, piece: int, slot: int, row: int, col: int) -> None:
        scratch = [[0] * CELLS for _ in range(CELLS)]
        pp.draw_3d_8x8_titles(scratch, self.wd, piece, slot, row, col, self.piece9)
        for r in range(CELLS):
            for c in range(CELLS):
                tile = scratch[r][c]
                if tile > 0:
                    self.seq[r][c].append((tile, piece, slot, self.pass_name, self.distance))
        super().piece(piece, slot, row, col)


def trace_walk(geo, x: int, y: int, facing: int, offmap: str, tables, piece9: int) -> _SeqTrace:
    """The predictor's three-pass walk on the sequence tracer; checked against predict_ids."""
    ctx = _SeqTrace(geo, offmap, tables, piece9)
    left, right, behind = pp.left_of(facing), pp.right_of(facing), pp.behind_of(facing)
    dx = x + 2 * pp.XD[facing]
    dy = y + 2 * pp.YD[facing]
    for step in (2, 1, 0):
        ctx.pass_name, ctx.distance = rv.PASS_NAME[step], step
        if step == 2:
            pp.draw_far(ctx, facing, left, right, dx, dy)
        elif step == 1:
            pp.draw_mid(ctx, facing, left, right, dx, dy)
        else:
            pp.draw_near(ctx, facing, left, right, dx, dy)
        dx += pp.XD[behind]
        dy += pp.YD[behind]
    ref = pp.predict_ids(geo, x, y, facing, offmap, wd=tables, piece9_start=piece9)
    if ref != ctx.grid:
        raise Refusal(f"traced walk disagrees with por_view_predict.predict_ids at ({x},{y},{facing})")
    return ctx


# ---------------------------------------------------------------------------
# Render (H2, H3) and background (H4)
# ---------------------------------------------------------------------------

def _check_background(background: Sequence[Sequence[int]]) -> None:
    if len(background) != CELLS:
        raise ValueError(f"background needs {CELLS} rows, got {len(background)}")
    for r, row in enumerate(background):
        if len(row) != PIXELS or any(not 0 <= p <= 15 for p in row):
            raise ValueError(f"background row {r} must be {PIXELS} EGA indices 0..15")


def render_view_detail(geo, x: int, y: int, facing: int, tables, banks: Dict[int, List[int]],
                       background: Sequence[Sequence[int]], offmap: str = OFFMAP, piece9: int = PIECE9
                       ) -> Tuple[List[List[int]], List[List[Dict[str, Any]]]]:
    """Render one view. Returns (88x88 frame, 11x11 cell records).

    Each cell starts as its background row (H4). Its draws are applied in walk order (H1):
    an opaque pixel of a bank tile replaces the pixel; a 0xD pixel keeps what is there (H3).
    A draw whose id has no bank tile is skipped and recorded as unresolved (H2)."""
    _check_background(background)
    ctx = trace_walk(geo, x, y, facing, offmap, tables, piece9)
    frame = [[0] * VIEW for _ in range(VIEW)]
    cells: List[List[Dict[str, Any]]] = []
    for cy in range(CELLS):
        row_cells = []
        for cx in range(CELLS):
            px = list(background[cy])
            writes: List[Dict[str, Any]] = []
            last_id: Optional[int] = None
            last_key_mask: Optional[List[bool]] = None
            last_any_id: Optional[int] = None
            for tile, piece, slot, pass_name, dist in ctx.seq[cy][cx]:
                last_any_id = tile
                tp = banks.get(tile)
                if tp is None:
                    writes.append({"id": tile, "resolved": False, "piece": piece, "slot": slot,
                                   "pass": pass_name, "distance": dist, "key_pixels": None})
                    continue
                for i in range(PIXELS):
                    if tp[i] != KEY:
                        px[i] = tp[i]
                writes.append({"id": tile, "resolved": True, "piece": piece, "slot": slot,
                               "pass": pass_name, "distance": dist,
                               "key_pixels": sum(1 for t in tp if t == KEY)})
                last_id = tile
                last_key_mask = [t == KEY for t in tp]
            for r in range(CELL):
                for c in range(CELL):
                    frame[cy * CELL + r][cx * CELL + c] = px[r * CELL + c]
            row_cells.append({"writes": writes, "last_id": last_id, "last_any_id": last_any_id,
                              "last_key_mask": last_key_mask})
        cells.append(row_cells)
    return frame, cells


def render_view(geo_cells, x: int, y: int, facing: int, tables, banks: Dict[int, List[int]],
                background: Sequence[Sequence[int]]) -> List[List[int]]:
    """88x88 EGA-index frame for one pose. geo_cells: {(x, y): {'N','E','S','W': slot}}.
    tables: the three relocated WALLDEF tables. banks: {relocated id: 64 EGA indices}.
    background: 11 rows of 64 EGA indices (H4). Uses the predictor's off-map mode and piece 9."""
    return render_view_detail(geo_cells, x, y, facing, tables, banks, background)[0]


def classify_mismatch(info: Dict[str, Any], key_pixels: int) -> str:
    """The class of a cell that differs from the original (first rule that applies)."""
    if not info["writes"]:
        return "predicted-empty"
    if info["last_id"] is None:
        return "unresolved-only"
    if key_pixels > 0:
        return "underlay-dependent"
    return "drawn-opaque"


def compare_frame(frame: List[List[int]], cells: List[List[Dict[str, Any]]], raw: bytes) -> Dict[str, Any]:
    """Per-pixel and per-cell comparison with the original view bytes (88x88 row-major)."""
    cells_ok = pixels_ok = 0
    mism: List[Dict[str, Any]] = []
    for cy in range(CELLS):
        for cx in range(CELLS):
            info = cells[cy][cx]
            mask = info["last_key_mask"]
            bad = key_bad = 0
            for r in range(CELL):
                for c in range(CELL):
                    yy, xx = cy * CELL + r, cx * CELL + c
                    if frame[yy][xx] != raw[yy * VIEW + xx]:
                        bad += 1
                        if mask is not None and mask[r * CELL + c]:
                            key_bad += 1
            if bad == 0:
                cells_ok += 1
                pixels_ok += PIXELS
                continue
            pixels_ok += PIXELS - bad
            ident = info["last_any_id"]
            mism.append({"cell": [cx, cy], "class": classify_mismatch(info, key_bad), "pixels": bad,
                         "key_pixels": key_bad, "opaque_pixels": bad - key_bad,
                         "id": ident, "set": None if ident is None else pp.symbol_set_of(ident)})
    return {"exact": not mism, "cells_ok": cells_ok, "pixels_ok": pixels_ok, "mismatch": mism}


def learn_background(views: List[Dict[str, Any]], geo, tables, offmap: str = OFFMAP,
                     piece9: int = PIECE9) -> List[Dict[str, Any]]:
    """H4: per view row, the most common observed cell among the cells the walk predicts empty.

    Ties go to the smaller packed value, so the result is deterministic. A row with no
    predicted-empty cell gets a flat zero background and says so."""
    counts = [Counter() for _ in range(CELLS)]
    for v in views:
        ctx = trace_walk(geo, v["x"], v["y"], v["facing"], offmap, tables, piece9)
        packed = pvg.packed_grid(v["raw"])
        for cy in range(CELLS):
            for cx in range(CELLS):
                if not ctx.seq[cy][cx]:
                    counts[cy][packed[cy][cx]] += 1
    rows: List[Dict[str, Any]] = []
    for cy in range(CELLS):
        c = counts[cy]
        total = sum(c.values())
        if total == 0:
            rows.append({"row": cy, "packed": None, "pixels": [0] * PIXELS, "count": 0, "candidates": 0,
                         "share": None, "distinct": 0, "flat": True, "colours": [0],
                         "note": "no predicted-empty cell in this row; flat zero background"})
            continue
        packed, n = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        px = h2o.unpack_cell(packed)
        rows.append({"row": cy, "packed": packed, "pixels": px, "count": n, "candidates": total,
                     "share": round(n / total, 4), "distinct": len(c), "flat": len(set(px)) == 1,
                     "colours": sorted(set(px)), "note": ""})
    return rows


# ---------------------------------------------------------------------------
# Inputs (read-only)
# ---------------------------------------------------------------------------

def load_inputs(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, Optional[int]],
                spill: bool) -> Dict[str, Any]:
    pp._check_options(area, wd_sets, OFFMAP, PIECE9)
    if not explore_dir.is_dir():
        raise Refusal(f"explore directory {explore_dir.name} is not a folder")
    for fname in ("explore.json", "views.jsonl"):
        if not (explore_dir / fname).is_file():
            raise Refusal(f"missing file {fname} in the explore directory")
    info = pvg.load_explore(explore_dir / "explore.json")
    views = pvg.load_views(explore_dir / "views.jsonl")
    if not views:
        raise Refusal("views.jsonl holds no views")
    blocks = sorted({v["geo_block"] for v in views})
    if len(blocks) > 1:
        raise Refusal(f"mixed GEO blocks in views.jsonl: {', '.join(blocks)}")
    block = blocks[0]
    if info.area_block is not None and info.area_block != block:
        raise Refusal(f"explore.json area block {info.area_block!r} differs from the views' {block!r}")
    raw_geo, cells = pvg.load_geo_block(install, block)
    body_sha = hashlib.sha256(raw_geo[2:]).hexdigest()
    if info.area_sha is not None and info.area_sha != body_sha:
        raise Refusal(f"GEO block {block} from the install does not match explore.json area.block_sha256")
    geo = {(c["x"], c["y"]): {k: c["edges"][k][0] for k in ("N", "E", "S", "W")} for c in cells}
    tables, filled, calls = pp.plan_wallsets(install, area, wd_sets, spill)
    own = pp.load_8x8d(pvg.find_dax(install, f"8X8D{area}.DAX"))
    set0 = pp.load_8x8d(pvg.find_dax(install, SET0_ARCHIVE))
    banks, bank_status = id_tiles(filled, own, set0)
    return {"status": info.status, "views": views, "block": block, "geo": geo, "tables": tables,
            "filled": filled, "calls": calls, "banks": banks, "bank_status": bank_status,
            "geo_body_sha256": body_sha}


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def score_view(v: Dict[str, Any], geo, tables, banks, background) -> Dict[str, Any]:
    frame, cells = render_view_detail(geo, v["x"], v["y"], v["facing"], tables, banks, background)
    cmp = compare_frame(frame, cells, v["raw"])
    drawn = sum(1 for row in cells for c in row if c["writes"])
    unresolved = [w["id"] for row in cells for c in row for w in c["writes"] if not w["resolved"]]
    return {"seq": v["seq"], "x": v["x"], "y": v["y"], "facing": v["facing"], "exact": cmp["exact"],
            "cells_ok": cmp["cells_ok"], "pixels_ok": cmp["pixels_ok"], "mismatch": cmp["mismatch"],
            "drawn_cells": drawn, "unresolved_ids": sorted(unresolved)}


def _pct(n: int, d: int) -> Optional[float]:
    return round(100.0 * n / d, 4) if d else None


def _totals(per_view: List[Dict[str, Any]]) -> Dict[str, Any]:
    n = len(per_view)
    exact = sum(1 for p in per_view if p["exact"])
    cells_ok = sum(p["cells_ok"] for p in per_view)
    pixels_ok = sum(p["pixels_ok"] for p in per_view)
    return {"views": n, "exact_views": exact, "exact_pct": _pct(exact, n),
            "cells_total": CELLS * CELLS * n, "cells_ok": cells_ok, "cell_pct": _pct(cells_ok, CELLS * CELLS * n),
            "pixels_total": VIEW * VIEW * n, "pixels_ok": pixels_ok,
            "pixel_pct": _pct(pixels_ok, VIEW * VIEW * n)}


def _cause_label(m: Dict[str, Any]) -> str:
    if m["id"] is None:
        return m["class"]
    return f"{m['class']} id 0x{m['id']:02X} (set {m['set']})"


def run(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, Optional[int]], spill: bool = False,
        background: str = "learned", sky: Optional[int] = None) -> Dict[str, Any]:
    """Render and score every view of one survey. Returns the report dict (nothing written).

    background "learned" (default) learns the rows from these views (H4). background "model" uses
    tools/por_background_model.model_background(sky) instead; sky is then required (0..15)."""
    _check_background_args(background, sky)
    inp = load_inputs(explore_dir, install, area, wd_sets, spill)
    views, geo, tables, banks = inp["views"], inp["geo"], inp["tables"], inp["banks"]
    if background == "learned":
        bg_rows = learn_background(views, geo, tables)
        bg_table = [r["pixels"] for r in bg_rows]
    else:
        bg_rows = []
        bg_table = _model_background(sky)
    per_view = [score_view(v, geo, tables, banks, bg_table) for v in views]

    even = [v for v in views if v["seq"] % 2 == 0]
    odd = [v for v in views if v["seq"] % 2 == 1]
    holdout: Dict[str, Any] = {"learned_on": "even seq", "scored_on": "odd seq", "available": False}
    if background == "model":
        holdout = {"available": False,
                   "reason": "the background is the model, not learned from views, so there is no holdout"}
    elif even and odd:
        hold_bg = [r["pixels"] for r in learn_background(even, geo, tables)]
        hold_pv = [score_view(v, geo, tables, banks, hold_bg) for v in odd]
        holdout = {"learned_on": "even seq", "scored_on": "odd seq", "available": True,
                   **_totals(hold_pv)}

    classes: Counter = Counter()
    hist: Counter = Counter()
    causes: Counter = Counter()
    unresolved: Counter = Counter()
    drawn_total = 0
    for p in per_view:
        hist[len(p["mismatch"])] += 1
        drawn_total += p["drawn_cells"]
        unresolved.update(p["unresolved_ids"])
        for m in p["mismatch"]:
            classes[m["class"]] += 1
            causes[_cause_label(m)] += 1
    worst = sorted((p for p in per_view if p["mismatch"]), key=lambda p: (-len(p["mismatch"]), p["seq"]))

    def bank_row(s: str) -> Dict[str, Any]:
        b = inp["bank_status"][s]
        return {"file": b["file"], "block": b["block"], "status": b["status"], "tiles": b["tiles"]}

    wallsets = {}
    for s in ("1", "2", "3"):
        f = inp["filled"].get(int(s))
        wallsets[s] = {"block": None if f is None else f["block"],
                       "bank_block": None if f is None else f["bank_block"],
                       "raw_sha256": None if f is None else f["raw_sha256"],
                       "relocation_wraps": None if f is None else f["relocation_wraps"]}

    rep: Dict[str, Any] = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "hypothesis": True,
        "playable": False,
        "binds_wall_slot": False,
        "hypotheses": HYPOTHESES,
        "statement": STATEMENT,
        "survey": explore_dir.name,
        "inputs": {
            "explore_status": inp["status"],
            "geo_block": inp["block"],
            "geo_body_sha256": inp["geo_body_sha256"],
            "area": area,
            "offmap": OFFMAP,
            "piece9_start": PIECE9,
            "wd_spill": spill,
            "wallsets": wallsets,
            "walldef_file": f"WALLDEF{area}.DAX",
            "banks": {s: bank_row(s) for s in ("0", "1", "2", "3")},
            "id_tiles": len(banks),
            "spill_calls": inp["calls"] if spill else [],
        },
        "totals": {**_totals(per_view), "drawn_cells": drawn_total,
                   "mismatch_cells": sum(classes.values())},
        "classes": {k: classes.get(k, 0) for k in CLASSES},
        "histogram": {str(k): hist[k] for k in sorted(hist)},
        "background": _background_section(background, sky, bg_rows, bg_table),
        "holdout": holdout,
        "causes": [{"cause": k, "cells": n} for k, n in sorted(causes.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_CAUSES]],
        "unresolved_ids": [{"id": k, "draws": n} for k, n in sorted(unresolved.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_UNRESOLVED]],
        "worst": [{"seq": p["seq"], "x": p["x"], "y": p["y"], "facing": p["facing"],
                   "mismatch_cells": [[m["cell"][0], m["cell"][1], m["class"], m["pixels"]] for m in p["mismatch"]]}
                  for p in worst[:TOP_WORST]],
        "views": [{"seq": p["seq"], "x": p["x"], "y": p["y"], "facing": p["facing"], "exact": p["exact"],
                   "mismatch_cells": len(p["mismatch"]), "drawn_cells": p["drawn_cells"]} for p in per_view],
        "notes": [
            ("Background is the model (sky %d), not learned; see the background section." % sky
             if background == "model" else
             "Background (H4) is learned from the same views it is scored on; the holdout line is out of sample."),
            "unresolved: a draw whose id has no bank tile (H2) is skipped; such cells keep their background.",
            "underlay-dependent: a mismatch on pixels where the last resolved tile is 0xD (H3).",
            "drawn-opaque: a mismatch on opaque pixels of a cell that has draws (wrong tile or wrong draw order).",
            "Off-map mode is fixed to wrap; piece 9 starts at table index 154.",
        ],
        "_worst_seqs": [p["seq"] for p in worst[:TOP_WORST]],
    }
    if background == "model":
        rep["notes"].insert(1, MODEL_NOTE)
    return rep


def _background_section(background: str, sky: Optional[int], bg_rows: List[Dict[str, Any]],
                        bg_table: List[List[int]]) -> Dict[str, Any]:
    """The learned-mode section is unchanged; the model-mode section records mode and sky instead."""
    if background == "learned":
        return {"learned": [{**r, "packed": None if r["packed"] is None else r["packed"].hex()}
                            for r in bg_rows],
                "rows_flat": sum(1 for r in bg_rows if r["flat"])}
    rows = [{"row": cy, "pixels_hex": "".join("%x" % p for p in px), "flat": len(set(px)) == 1,
             "colours": sorted(set(px))} for cy, px in enumerate(bg_table)]
    return {"mode": "model", "sky": sky, "hypothesis": True, "statement": MODEL_NOTE,
            "rows": rows, "rows_flat": sum(1 for r in rows if r["flat"])}


# ---------------------------------------------------------------------------
# PNG (stdlib writer, EGA palette)
# ---------------------------------------------------------------------------

def _chunk(tag: bytes, data: bytes) -> bytes:
    body = tag + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def encode_png(width: int, height: int, rows: Sequence[bytes]) -> bytes:
    """RGB 8-bit PNG from rows of 3*width bytes each (filter 0)."""
    if len(rows) != height or any(len(r) != 3 * width for r in rows):
        raise ValueError("PNG rows do not match the size")
    raw = b"".join(b"\x00" + r for r in rows)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")


def side_by_side_png(original: bytes, frame: List[List[int]], scale: int = PNG_SCALE) -> bytes:
    """original | render | diff, each VIEW x VIEW scaled by `scale`. Diff: grey = match, red = mismatch."""
    def rgb_row(vals: Sequence[int]) -> bytes:
        out = bytearray()
        for v in vals:
            out += bytes(EGA_PALETTE[v]) * scale
        return bytes(out)

    def diff_row(y: int) -> bytes:
        out = bytearray()
        for x in range(VIEW):
            rgb = DIFF_MATCH_RGB if frame[y][x] == original[y * VIEW + x] else DIFF_MISMATCH_RGB
            out += bytes(rgb) * scale
        return bytes(out)

    gap = bytes(GAP_RGB) * PNG_GAP
    width = 3 * VIEW * scale + 2 * PNG_GAP
    rows: List[bytes] = []
    for y in range(VIEW):
        orig = rgb_row(original[y * VIEW:(y + 1) * VIEW])
        rend = rgb_row(frame[y])
        dif = diff_row(y)
        line = orig + gap + rend + gap + dif
        for _ in range(scale):
            rows.append(line)
    return encode_png(width, VIEW * scale, rows)


# ---------------------------------------------------------------------------
# Rendering and writing
# ---------------------------------------------------------------------------

def _set_text(wallsets: Dict[str, Any]) -> str:
    parts = []
    for s in ("1", "2", "3"):
        w = wallsets[s]
        parts.append(f"set {s} = " + ("empty" if w["block"] is None else f"block {w['block']} (bank {w['bank_block']})"))
    return ", ".join(parts)


def render_markdown(rep: Dict[str, Any]) -> str:
    inp, t = rep["inputs"], rep["totals"]
    lines = [
        "# Pool of Radiance first-person view: renderer vs original (hypothesis)",
        "",
        f"Status: {rep['status']}. playable: false, binds_wall_slot: false, hypothesis: true.",
        "",
        *[f"- {h}" for h in rep["hypotheses"]],
        "",
        rep["statement"],
        "",
        f"Survey {rep['survey']}: {t['views']} views on {inp['geo_block']} (area {inp['area']}). "
        f"WALLDEF: {_set_text(inp['wallsets'])}. Spill: {'on (hypothesis)' if inp['wd_spill'] else 'off'}. "
        f"Off-map {inp['offmap']}, piece-9 start {inp['piece9_start']}. Explore status: {inp['explore_status']}.",
        "",
        *(_model_md_lines(rep["background"]) if rep["background"].get("mode") == "model" else []),
        "## Score",
        "",
        "| measure | matched | total | share |",
        "|---|---:|---:|---:|",
        f"| exact views | {t['exact_views']} | {t['views']} | {_fmt(t['exact_pct'])} |",
        f"| cells | {t['cells_ok']} | {t['cells_total']} | {_fmt(t['cell_pct'])} |",
        f"| pixels | {t['pixels_ok']} | {t['pixels_total']} | {_fmt(t['pixel_pct'])} |",
        "",
        f"Drawn cells (at least one draw): {t['drawn_cells']}. Mismatching cells: {t['mismatch_cells']}.",
        "",
    ]
    h = rep["holdout"]
    if h["available"]:
        lines += [f"Holdout (background learned on {h['learned_on']}, scored on {h['scored_on']}): "
                  f"exact views {h['exact_views']}/{h['views']} ({_fmt(h['exact_pct'])}), "
                  f"cells {_fmt(h['cell_pct'])}, pixels {_fmt(h['pixel_pct'])}.", ""]
    elif h.get("reason"):
        lines += [f"Holdout: not available ({h['reason']}).", ""]
    else:
        lines += ["Holdout: not available (one parity class is empty).", ""]
    lines += ["## Mismatching cells by class", "", "| class | cells |", "|---|---:|"]
    for k in CLASSES:
        lines.append(f"| {k} | {rep['classes'][k]} |")
    if rep["background"].get("mode") == "model":
        lines += ["", "## Background model (hypothesis)", "",
                  "| row | pixels (hex, 64 per row) | flat | colours |", "|---:|---|---|---|"]
        for r in rep["background"]["rows"]:
            lines.append(f"| {r['row']} | {r['pixels_hex']} | {'yes' if r['flat'] else 'no'} | "
                         f"{','.join('0x%X' % c for c in r['colours'])} |")
    else:
        lines += ["", "## Learned background (H4)", "",
                  "| row | cell sha256/12 | share | candidates | distinct | flat | colours |",
                  "|---:|---|---:|---:|---:|---|---|"]
        for r in rep["background"]["learned"]:
            sha = "none" if r["packed"] is None else hashlib.sha256(bytes.fromhex(r["packed"])).hexdigest()[:12]
            share = _fmt(None if r["share"] is None else 100 * r["share"]) + ("%" if r["share"] is not None else "")
            lines.append(f"| {r['row']} | {sha} | {share} | {r['candidates']} | {r['distinct']} | "
                         f"{'yes' if r['flat'] else 'no'} | {','.join('0x%X' % c for c in r['colours'])} |")
    lines += ["", "## Histogram: views by number of mismatching cells", "", "| mismatching cells | views |", "|---:|---:|"]
    for k, n in rep["histogram"].items():
        lines.append(f"| {k} | {n} |")
    lines += ["", f"## Worst {TOP_WORST} views", "", "| seq | x | y | facing | mismatching cells (cx,cy class pixels) |",
              "|---:|---:|---:|---:|---|"]
    for w in rep["worst"]:
        cells = "; ".join(f"({c[0]},{c[1]}) {c[2]} {c[3]}px" for c in w["mismatch_cells"]) or "none"
        lines.append(f"| {w['seq']} | {w['x']} | {w['y']} | {w['facing']} | {cells} |")
    lines += ["", "## Top causes (class, last-drawn id and set)", "", "| cause | cells |", "|---|---:|"]
    for c in rep["causes"]:
        lines.append(f"| {c['cause']} | {c['cells']} |")
    if not rep["causes"]:
        lines.append("| none | 0 |")
    lines += ["", "## Unresolved draws (H2)", ""]
    lines.append(", ".join(f"0x{u['id']:02X} x{u['draws']}" for u in rep["unresolved_ids"]) or "none")
    lines += ["", "## Banks", "", "| set | file | block | status | tiles |", "|---:|---|---:|---|---:|"]
    for s in ("0", "1", "2", "3"):
        b = inp["banks"][s]
        lines.append(f"| {s} | {b['file']} | {b['block'] if b['block'] is not None else '-'} | {b['status']} | "
                     f"{b['tiles'] if b['tiles'] is not None else '-'} |")
    lines += ["", "## Notes", ""] + [f"- {n}" for n in rep["notes"]] + ["", STATEMENT, ""]
    return "\n".join(lines)


def _fmt(v: Optional[float]) -> str:
    return "n/a" if v is None else f"{v:.2f}%"


def _model_md_lines(bg: Dict[str, Any]) -> List[str]:
    """The markdown line that says the background is the model, a hypothesis from the same captures."""
    return [f"Background: MODEL (hypothesis), sky {bg['sky']}. It is a hypothesis derived from the same "
            f"captures it is scored on, not an independent prediction. Not learned here.", ""]


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _public(rep: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in rep.items() if not k.startswith("_")}


def write_pngs(explore_dir: Path, install: Path, area: int, wd_sets, spill: bool, rep: Dict[str, Any],
               png_dir: Path, max_png: int, background: str = "learned", sky: Optional[int] = None) -> List[str]:
    """Side-by-side PNGs for the worst views. Returns the file names written."""
    _check_background_args(background, sky)
    inp = load_inputs(explore_dir, install, area, wd_sets, spill)
    by_seq = {v["seq"]: v for v in inp["views"]}
    if background == "learned":
        bg = [r["pixels"] for r in learn_background(inp["views"], inp["geo"], inp["tables"])]
    else:
        bg = _model_background(sky)
    png_dir.mkdir(parents=True, exist_ok=True)
    written: List[str] = []
    for rank, seq in enumerate(rep["_worst_seqs"][:max_png], 1):
        v = by_seq[seq]
        frame, _ = render_view_detail(inp["geo"], v["x"], v["y"], v["facing"], inp["tables"], inp["banks"], bg)
        name = f"{explore_dir.name}-worst{rank:02d}-seq{seq}.png"
        (png_dir / name).write_bytes(side_by_side_png(v["raw"], frame))
        written.append(name)
    return written


def write_outputs(rep: Dict[str, Any], out_json: Optional[Path], out_md: Optional[Path]) -> None:
    if out_json is not None:
        out_json.write_text(json.dumps(_public(rep), indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    if out_md is not None:
        out_md.write_text(render_markdown(_public(rep)) + "\n", encoding="utf-8", newline="\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("explore_dir", type=Path, help="survey directory with views.jsonl and explore.json")
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
    ap.add_argument("--area", type=int, default=2, help="game area digit for WALLDEF{n}/8X8D{n} (default 2)")
    ap.add_argument("--wd-set1", type=pp._wd_set_arg, required=True, help="WALLDEF block for symbol set 1")
    ap.add_argument("--wd-set2", type=pp._wd_set_arg, required=True, help="WALLDEF block for symbol set 2 (or 'none')")
    ap.add_argument("--wd-set3", type=pp._wd_set_arg, required=True, help="WALLDEF block for symbol set 3 (or 'none')")
    ap.add_argument("--wd-spill", action="store_true",
                    help="HYPOTHESIS (CoK note section 3.2): a k-record WALLDEF block fills sets s..s+k-1")
    ap.add_argument("--png-dir", type=Path, default=None, help="write side-by-side PNGs of the worst views here")
    ap.add_argument("--max-png", type=int, default=DEFAULT_MAX_PNG, help="how many worst views get a PNG (default 5)")
    ap.add_argument("--out-json", type=Path, default=None, help="JSON report path")
    ap.add_argument("--out-md", type=Path, default=None, help="Markdown report path")
    ap.add_argument("--background", choices=BACKGROUND_MODES, default="learned",
                    help="learned (default): learn the background rows from these views (H4); model: use the "
                         "procedural hypothesis of tools/por_background_model.py (needs --sky)")
    ap.add_argument("--sky", type=int, default=None,
                    help="model sky colour, EGA index 0..15; only valid with --background model (required then)")
    args = ap.parse_args(argv)
    try:
        for out in (args.out_json, args.out_md, args.png_dir):
            if out is not None and _is_within(out, args.install):
                raise Refusal(f"refusing to write {out.name} inside the install folder")
        if args.max_png < 0:
            raise Refusal(f"--max-png must be 0 or more, not {args.max_png}")
        _check_background_args(args.background, args.sky)
        wd_sets = {1: args.wd_set1, 2: args.wd_set2, 3: args.wd_set3}
        rep = run(args.explore_dir, args.install, args.area, wd_sets, args.wd_spill,
                  background=args.background, sky=args.sky)
        write_outputs(rep, args.out_json, args.out_md)
        pngs: List[str] = []
        if args.png_dir is not None and args.max_png > 0:
            pngs = write_pngs(args.explore_dir, args.install, args.area, wd_sets, args.wd_spill, rep,
                              args.png_dir, args.max_png, background=args.background, sky=args.sky)
    except (pvg.Refusal, OSError, pvt.PorViewError, pm.PorMapError, ValueError) as exc:
        print(f"por_render_view: refused: {exc}", file=sys.stderr)
        return 2
    t = rep["totals"]
    print(f"por_render_view: {rep['survey']} {t['views']} views on {rep['inputs']['geo_block']}; "
          f"exact views {t['exact_views']}/{t['views']}; cells {_fmt(t['cell_pct'])}; pixels {_fmt(t['pixel_pct'])}; "
          f"hypothesis render, observation only, binds no wall slot, playable: false")
    if args.background == "model":
        print(f"por_render_view: background MODEL (hypothesis, sky {args.sky}), not learned; "
              f"derived from the same captures")
    if args.out_json is not None:
        print(f"por_render_view: wrote {args.out_json.name}")
    if args.out_md is not None:
        print(f"por_render_view: wrote {args.out_md.name}")
    for name in pngs:
        print(f"por_render_view: wrote {name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
