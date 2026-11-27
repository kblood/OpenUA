#!/usr/bin/env python3
"""G-ART A3e: which DOS design cell and facing reproduce each PoR survey view (the cell map), static.

Status: ANALYSIS, read-only, playable: false, binds_wall_slot: false. Records no port result and runs no
game. No DOS window, no PoR codeword, nothing is written outside --out (a folder with 'data' in its path).

Labels used in every table and in docs/gfx-a3e-cell-map.md:
  MEAS    measured by this run on the named inputs
  ASSUME  an assumption, named where it is used
  UNKNOWN not established; the tool does not guess it

What it does, for one area:
  1. SURVEY    the PoR survey views (views.jsonl: key (x, y), facing, 88x88 EGA indices, MEAS of PoR renders).
  2. BACKGROUND the learned PoR background per cell row (por_render_view.learn_background, H4), as 8x8 patterns.
  3. DOS MODEL the FRUA wall layer of a design module (its GEO edges, tools/gfx_a2b_view_diff.py's engine model:
               fold, far caps, stored bearings) over one backdrop picture (BACK.TLB), for EVERY design cell and
               facing of the module (16 x 16 x 4 = 1024 predictions).
  4. SCORE     each survey view against every prediction, pixel by pixel, with two scores:
               raw   within TOL per channel over all 7744 pixels, DOS backdrop as built.
               geom  the same, but the DOS background is replaced by the PoR learned background (so sky and
                     floor colour differences do not count); only the walls and the wall-or-not decision remain.
               Both are bitmask counts (one bit per pane pixel), so the full grid is cheap.
  5. MAP       identity (the same key (x, y) and facing in DOS), transposed ((y, x) with N<->W, E<->S), the facings
               at the identity cell, and the best of all 1024 predictions, with the identity's rank.
  6. CHECKS    optional DOS captures (raw screenshot with a pane box, or a 3x comparison panel): the model's score
               against the cell actually shown, and the PoR engine render (por_render_view) at that cell.
  7. COLOURS   the learned sky and floor per cell row, the dominant non-background PoR colours (wall palette), the
               backdrop picture the DOS draws (picture of design header HDR[8+zone], zone = cell byte 5 of the
               party cell; ASSUME the boot.c rule) and the sky/floor RGB of that picture.

Usage (stdlib plus the repo tools and PIL for captures):
  python tools/gfx_a3e_cell_map.py --install "G:/Games/Pool of Radiance" --area 4 \\
      --wd-sets 1:1,2:5,3:9 --survey data/work/por-survey/synth-area4-GEO4_21 \\
      --module data/work/gfx-a3/dos/area-4/design-geo15/POR4B21.DSN/GEO015.DAT \\
      --tlb data/work/gfx-a4-var/v2-r0/tlb/8X8DC.TLB --back data/work/gfx-a4-var/dos/BACK.TLB \\
      --dos-capture "11,8,S=data/work/gfx-a4-T14h/cmp/A4-811-S-por-vs-dos.png@270" \\
      --out data/work/gfx-a3e/area-4

Exit codes: 0 ok; 2 refused (bad input, missing file, output outside a data folder or inside the install).
"""
from __future__ import annotations

import argparse
import json
import sys
from itertools import product
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import geo as geomod                       # noqa: E402  (module GEO parser: header bytes, cell zone)
import gfx_a2b_view_diff as a2b            # noqa: E402  (engine model, TLB reader, EGA palette, match)
import gfx_por_region as gpr               # noqa: E402  (scene_calls: the walk, same as PoR)
import por_render_view as prv              # noqa: E402  (PoR renderer, learned background)
import por_view_geo_correlate as pvg       # noqa: E402  (survey views loader)

SCHEMA = "openua.gfx-a3e-cell-map"
SCHEMA_VERSION = 1
TOOL = "tools/gfx_a3e_cell_map.py"
STATUS = "analysis-read-only"
PLAYABLE = False

PANE = 88
CELL = 8
CELLS = 11
TOL = 30                                   # per-channel tolerance (as gfx_a2b_view_diff.match_dos)
ART_SETS = (14, 15, 16)                    # HDR[4..6] of every FRUA area (MEAS, design headers)
FACINGS = (0, 2, 4, 6)                     # N, E, S, W (por_view_predict FACINGS)
FACING_LETTER = {0: "N", 2: "E", 4: "S", 6: "W"}
LETTER_FACING = {v: k for k, v in FACING_LETTER.items()}
# Walker steps (por_view_predict.XD/YD, MEAS): N = y-1, E = x+1, S = y+1, W = x-1. Swapping x and y maps
# N<->W and E<->S, so the transposed key of a view (x, y, f) is (y, x, TRANS_FACING[f]). MEAS of the tables.
TRANS_FACING = {0: 6, 6: 0, 2: 4, 4: 2}
NPIX = PANE * PANE
FULL = (1 << NPIX) - 1
DOS_BOX = (56, 107, 232, 320)              # ASSUME: scanned pane box of gfx-a2d (in sample on two captures)
EGA_NAMES = ("black", "blue", "green", "cyan", "red", "magenta", "brown", "lgrey",
             "dgrey", "lblue", "lgreen", "lcyan", "lred", "lmagenta", "yellow", "white")
EGA = [tuple(c) for c in a2b.EGA]
SCHEMA_ASSUMPTIONS = (
    "ASSUME the DOS wall palette is the EGA standard palette (verified on the three candidate TLBs, MEAS).",
    "ASSUME the DOS engine draws the same walk as the PoR (gfx_por_region.scene_calls); MEAS on the DOS area-1 "
    "capture (100%) and the area-2 captures (99%), see docs/gfx-a3e-cell-map.md.",
    "ASSUME the backdrop picture is the design header picture of the party cell's zone (boot.c cell_backdrop_id, "
    "ua_backdrop_to_back).",
)


class Refusal(Exception):
    """Bad input: the run stops, nothing is written."""


# ----------------------------------------------------------------- small pure helpers

def check_out(out: Path, install: Optional[Path]) -> Path:
    """--out must sit under a 'data' folder (git-ignored) and never inside the PoR install."""
    out = out.resolve()
    if "data" not in [p.lower() for p in out.parts]:
        raise Refusal("--out must be inside a data folder (git-ignored): %s" % out)
    if install is not None:
        ins = install.resolve()
        if out == ins or ins in out.parents:
            raise Refusal("--out may not be inside the PoR install")
    out.mkdir(parents=True, exist_ok=True)
    return out


def parse_cells(text: str) -> List[Tuple[int, int]]:
    """'8,11;4,7' -> [(8, 11), (4, 7)]. Refuses anything outside 0..15 (the 16 x 16 map)."""
    out: List[Tuple[int, int]] = []
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        bits = part.split(",")
        if len(bits) != 2:
            raise Refusal("cell %r is not 'x,y'" % part)
        x, y = int(bits[0]), int(bits[1])
        if not (0 <= x < 16 and 0 <= y < 16):
            raise Refusal("cell %r outside 0..15" % part)
        out.append((x, y))
    return out


def parse_facing(text: str) -> int:
    """'S' / 'south' / '4' -> 4. Letters N E S W or the facing codes 0 2 4 6."""
    t = text.strip().upper()
    if t in LETTER_FACING:
        return LETTER_FACING[t]
    if t.isdigit() and int(t) in FACINGS:
        return int(t)
    raise Refusal("facing %r is not N, E, S, W or 0/2/4/6" % text)


def transposed_key(x: int, y: int, f: int) -> Tuple[int, int, int]:
    """The key a transposed reading of view (x, y, f) would use in DOS: (y, x, TRANS_FACING[f])."""
    return (y, x, TRANS_FACING[f])


def ok_rgb(p: Sequence[int], q: Sequence[int]) -> bool:
    return all(abs(p[k] - q[k]) <= TOL for k in range(3))


def popcount(n: int) -> int:
    return n.bit_count()


def masks_of(flat: Sequence[Optional[int]]) -> Dict[int, int]:
    """{value: bitmask of the pixels holding it}; None (nothing drawn) is skipped."""
    out: Dict[int, int] = {}
    for i, v in enumerate(flat):
        if v is None:
            continue
        out[v] = out.get(v, 0) | (1 << i)
    return out


def bg_index_flat(bg_rows: Sequence[Dict[str, Any]]) -> List[int]:
    """Pane pixel (r, c) -> learned background index. Each cell row cy holds one 8x8 pattern (64 indices,
    row-major) repeated across the row: pixel (r, c) takes pattern[r // 8][(r % 8) * 8 + c % 8]. MEAS of
    prv.learn_background's layout (PIXELS = 64 per row)."""
    for row in bg_rows:
        if len(row["pixels"]) != CELL * CELL:
            raise Refusal("learned background row %s has %d indices, expected 64"
                          % (row.get("row"), len(row["pixels"])))
    out = [0] * NPIX
    for r in range(PANE):
        pat = bg_rows[r // CELL]["pixels"]
        for c in range(PANE):
            out[r * PANE + c] = pat[(r % CELL) * CELL + c % CELL]
    return out


def ua_backdrop_to_back(ua: int, back_max: int = 19) -> int:
    """boot.c ua_backdrop_to_back (ASSUME: this run takes the rule as written): 1..19 map to themselves,
    32..37 map to ua-18, anything else maps to 1; then clamped to 1..back_max."""
    if 1 <= ua <= 19:
        bid = ua
    elif 32 <= ua <= 37:
        bid = ua - 18
    else:
        bid = 1
    return max(1, min(bid, back_max))


def dos_backdrop_for_zone(header_backdrops: Sequence[int], zone: int) -> Tuple[int, int]:
    """(ua id, BACK picture) the DOS draws for a cell zone 0..3 (cell_backdrop_id, ASSUME as above)."""
    ua = int(header_backdrops[zone])
    return ua, ua_backdrop_to_back(ua)


# ----------------------------------------------------------------- DOS model

class WallPred:
    """The wall layer of one prediction: masks per EGA index, the union W, and the piece count."""

    def __init__(self, flat: List[Optional[int]], calls: int, written: Dict[str, int]):
        self.flat = flat
        self.M = masks_of(flat)
        self.W = 0
        for m in self.M.values():
            self.W |= m
        self.calls = calls
        self.written = written


class DosModel:
    """The FRUA wall layer (a2b engine model) and one backdrop picture, for one design module."""

    def __init__(self, module: Path, tlb: Path, back: Path, backdrop_id: int,
                 recolour: Optional[Dict[Tuple[int, int, int], Tuple[int, int, int]]] = None,
                 row0_line: int = a2b.CALL_LINE_Y, wrap_rule: bool = False):
        if not module.is_file():
            raise Refusal("module GEO not found: %s" % module)
        raw = module.read_bytes()
        try:
            g = geomod.Geo.parse(raw)
        except geomod.GeoError as exc:
            raise Refusal("module GEO refused: %s" % exc)
        self.header_backdrops = [int(b) for b in g.hdr[8:12]]
        # zone byte (cell +5) keyed (col, row) = (y, x) of a survey key; MEAS
        self.zone_bits = {(col, row): g.cell(col=col, row=row)[5] for row in range(16) for col in range(16)}
        mod = a2b.load_module(module)
        self.keys = sorted(mod.keys())
        self.sl = a2b._slot_dict(mod)
        self.sets = a2b.load_sets(tlb, list(ART_SETS))
        self.rgbw: Dict[int, Tuple[int, int, int]] = {}
        for sid in ART_SETS:
            for byte, rgb in a2b.set_palette_rgb(self.sets[sid]).items():
                self.rgbw.setdefault(byte - a2b.BAND_BASE, rgb)
        self.backdrop_id = backdrop_id
        self.backdrop = a2b.backdrop_rgb(back, backdrop_id)
        if recolour:
            # ASSUME a what-if palette change of the backdrop picture (a recoloured copy would show this)
            self.backdrop = [[recolour.get(px, px) for px in row] for row in self.backdrop]
        self.backdrop_flat = [self.backdrop[r][c] for r in range(PANE) for c in range(PANE)]
        self.recolour = recolour or {}
        self.row0_line = row0_line
        self.wrap_rule = wrap_rule

    def walls(self, cx: int, cy: int, cf: int) -> WallPred:
        calls = gpr.scene_calls(self.sl, cx, cy, cf)
        pred = a2b.predict_walls(calls, list(ART_SETS), self.sets, placement="stored",
                                 row0_line=self.row0_line, wrap_rule=self.wrap_rule)
        flat = [pred["frame"][r][c] for r in range(PANE) for c in range(PANE)]
        return WallPred(flat, len(calls), pred["written"])

    def rgb2d(self, wp: WallPred) -> List[List[Tuple[int, int, int]]]:
        walls2d = [wp.flat[r * PANE:(r + 1) * PANE] for r in range(PANE)]
        return a2b.compose(self.backdrop, walls2d, {k: v for k, v in self.rgbw.items()})


# ----------------------------------------------------------------- scoring

class ViewMasks:
    """One PoR view as bitmasks: E[p] = pixels that are EGA p; G[k] = pixels whose PoR value is within TOL of
    the DOS wall colour k; B = pixels where the PoR value equals the learned background (geom); BOK = pixels
    where the DOS backdrop as built is within TOL of the PoR value (raw)."""

    def __init__(self, por_flat: Sequence[int], rgbw: Dict[int, Tuple[int, int, int]],
                 bgm: Dict[int, int], backdrop_flat: Sequence[Tuple[int, int, int]]):
        self.E = masks_of(por_flat)
        self.G: Dict[int, int] = {}
        for k, rgb in rgbw.items():
            m = 0
            for p, em in self.E.items():
                if ok_rgb(rgb, EGA[p]):
                    m |= em
            self.G[k] = m
        self.B = 0
        for p, em in self.E.items():
            self.B |= em & bgm.get(p, 0)
        bok = 0
        for i, p in enumerate(por_flat):
            if ok_rgb(backdrop_flat[i], EGA[p]):
                bok |= 1 << i
        self.BOK = bok


def score(vm: ViewMasks, wp: WallPred) -> Dict[str, Any]:
    wall_ok = 0
    for k, m in wp.M.items():
        wall_ok |= m & vm.G.get(k, 0)
    nonwall = FULL ^ wp.W
    geom = popcount(wall_ok | (nonwall & vm.B))
    raw = popcount(wall_ok | (nonwall & vm.BOK))
    wall_px = popcount(wp.W)
    agree = popcount(wall_ok)
    return {"geom": round(geom / NPIX, 4), "raw": round(raw / NPIX, 4),
            "geom_px": geom, "raw_px": raw, "wall_px": wall_px,
            "wall_agree": round(agree / wall_px, 4) if wall_px else None}


def match_panel(model: DosModel, wp: WallPred, shot: List[List[Tuple[int, int, int]]]) -> Dict[str, Any]:
    """The prediction (backdrop as built, walls) against one 88x88 screenshot pane."""
    return a2b.match_dos(model.rgb2d(wp), shot)


def rank_cells(geoms: Dict[Tuple[int, int, int], float], identity: Optional[Tuple[int, int, int]]) -> Dict[str, Any]:
    """Order the predictions of one view by geom score (best first, ties by key), count the ties at the best
    score and give the identity's rank (1 = as good as the best; ties share a rank)."""
    ordered = sorted(geoms, key=lambda k: (-geoms[k], k))
    best_geom = geoms[ordered[0]]
    ties = sum(1 for k in geoms if geoms[k] == best_geom)
    ident_geom = geoms.get(identity) if identity is not None else None
    rank = 1 + sum(1 for g in geoms.values() if ident_geom is not None and g > ident_geom)
    return {"ordered": ordered, "best_key": ordered[0], "best_geom": best_geom, "ties": ties,
            "identity_rank": rank,
            "identity_is_best": bool(ident_geom is not None and ident_geom == best_geom)}


def error_split(wp: WallPred, por_flat: Sequence[int], bg_flat: Sequence[int]) -> Dict[str, int]:
    """Where one prediction differs from the PoR view, by cause (MEAS, pixel counts):
    wall_ok      wall drawn, same index as PoR
    colour       wall drawn, PoR shows a non-background index that differs (palette or art)
    over         wall drawn, PoR shows background (a wall the DOS draws where PoR has none)
    under        no wall drawn, PoR shows a non-background index (a wall PoR draws and DOS does not)
    bg_ok        no wall drawn, PoR shows background (the backdrop is right where it must be)
    bg_colour    no wall drawn, PoR shows background but the DOS backdrop is wrong (counted on geom only: 0)"""
    out = {"wall_ok": 0, "colour": 0, "over": 0, "under": 0, "bg_ok": 0}
    for i, k in enumerate(wp.flat):
        p = por_flat[i]
        pbg = p == bg_flat[i]
        if k is not None:
            if k == p:
                out["wall_ok"] += 1
            elif pbg:
                out["over"] += 1
            else:
                out["colour"] += 1
        else:
            if pbg:
                out["bg_ok"] += 1
            else:
                out["under"] += 1
    return out


def wall_pairs(wp: WallPred, por_flat: Sequence[int], top: int = 8) -> List[Dict[str, Any]]:
    """The most frequent (DOS wall index, PoR index) pairs over the pixels where a wall is drawn."""
    cnt: Dict[Tuple[int, int], int] = {}
    for i, k in enumerate(wp.flat):
        if k is None:
            continue
        key = (k, por_flat[i])
        cnt[key] = cnt.get(key, 0) + 1
    rows = sorted(cnt.items(), key=lambda kv: -kv[1])[:top]
    return [{"dos_index": k, "dos_name": EGA_NAMES[k] if 0 <= k < 16 else "?", "por_index": p,
             "por_name": EGA_NAMES[p], "px": n} for (k, p), n in rows]


def colour_attribution(model: DosModel, geo, tables, banks, bg_rows, cx: int, cy: int, cf: int,
                       top: int = 6) -> Dict[str, Any]:
    """For one DOS cell: which walk piece drew each DOS wall pixel (predict_walls' last writer), against the
    PoR engine render (por_render_view.render_view_detail) at the same key. MEAS of both renders; the PoR
    render at a key the survey did not capture is a model of PoR (ASSUME that the H1-H4 renderer holds there)."""
    calls = gpr.scene_calls(model.sl, cx, cy, cf)
    pred = a2b.predict_walls(calls, list(ART_SETS), model.sets, placement="stored",
                             row0_line=model.row0_line, wrap_rule=model.wrap_rule)
    bg = [r["pixels"] for r in bg_rows]
    por_frame, _cells = prv.render_view_detail(geo, cx, cy, cf, tables, banks, bg)
    tag_of: Dict[Tuple[int, int, str], int] = {}
    agree = total = 0
    for r in range(PANE):
        for c in range(PANE):
            k = pred["frame"][r][c]
            if k is None:
                continue
            total += 1
            pv = por_frame[r][c]
            if k == pv:
                agree += 1
            tag = pred["last"][r][c] or "?"
            kind = tag.split(" (")[0]
            tag_of[(k, pv, kind)] = tag_of.get((k, pv, kind), 0) + 1
    top_rows = sorted(tag_of.items(), key=lambda kv: -kv[1])[:top]
    return {"cell": [cx, cy], "facing": FACING_LETTER[cf], "dos_wall_px": total,
            "dos_equal_to_por_render": agree,
            "dos_equal_share": round(agree / total, 4) if total else None,
            "top_pairs_with_piece": [{"dos_index": k, "por_render_index": pv, "piece": kind, "px": n}
                                     for (k, pv, kind), n in top_rows]}


# ----------------------------------------------------------------- captures

def sample_panel(path: Path, x0: int) -> List[List[Tuple[int, int, int]]]:
    """A 3x comparison PNG (PoR | DOS | diff, 264 px panels 270 px apart): the centre of each 3x3 block."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover
        raise Refusal("PIL is needed to read captures: %s" % exc)
    if not path.is_file():
        raise Refusal("capture not found: %s" % path)
    px = Image.open(path).convert("RGB").load()
    return [[px[x0 + 3 * c + 1, 3 * r + 1] for c in range(PANE)] for r in range(PANE)]


def parse_recolour(specs: Optional[Sequence[str]]) -> Dict[Tuple[int, int, int], Tuple[int, int, int]]:
    """'85,255,255=255,255,255' (repeatable) -> {(85,255,255): (255,255,255)}: a what-if recolour of the picture."""
    out: Dict[Tuple[int, int, int], Tuple[int, int, int]] = {}
    for spec in specs or []:
        if "=" not in spec:
            raise Refusal("recolour %r needs 'r,g,b=r,g,b'" % spec)
        a, b = spec.split("=", 1)
        src = tuple(int(t) for t in a.split(","))
        dst = tuple(int(t) for t in b.split(","))
        if len(src) != 3 or len(dst) != 3 or any(not 0 <= t <= 255 for t in src + dst):
            raise Refusal("recolour %r: RGB triples 0..255 expected" % spec)
        out[src] = dst
    return out


def parse_capture_spec(spec: str) -> Tuple[Tuple[int, int], int, Path, Optional[int]]:
    """'x,y,F=PATH' (raw screenshot, box from --dos-box) or 'x,y,F=PATH@X0' (3x comparison panel at X0)."""
    if "=" not in spec:
        raise Refusal("capture %r needs 'x,y,F=PATH'" % spec)
    key, path_text = spec.split("=", 1)
    bits = key.split(",")
    if len(bits) != 3:
        raise Refusal("capture key %r is not 'x,y,F'" % key)
    cell = (int(bits[0]), int(bits[1]))
    if not (0 <= cell[0] < 16 and 0 <= cell[1] < 16):
        raise Refusal("capture cell %r outside 0..15" % (cell,))
    f = parse_facing(bits[2])
    panel_x0: Optional[int] = None
    if "@" in path_text:
        path_text, x0 = path_text.rsplit("@", 1)
        panel_x0 = int(x0)
    return cell, f, Path(path_text), panel_x0


# ----------------------------------------------------------------- one area

def run_area(args: argparse.Namespace) -> Dict[str, Any]:
    install = Path(args.install)
    out = check_out(Path(args.out), install)
    survey = Path(args.survey)
    for fname in ("explore.json", "views.jsonl"):
        if not (survey / fname).is_file():
            raise Refusal("missing %s in the survey folder %s" % (fname, survey))
    wd: Dict[int, Optional[int]] = {}
    for part in args.wd_sets.split(","):
        k, v = part.split(":")
        wd[int(k)] = int(v)
    if not install.is_dir():
        raise Refusal("PoR install not found: %s" % install)
    if args.module is None:
        return run_colours_only(args, install, out, survey, wd)
    if args.tlb is None or args.back is None:
        raise Refusal("--module needs --tlb and --back")

    model = DosModel(Path(args.module), Path(args.tlb), Path(args.back), args.backdrop_id,
                     recolour=parse_recolour(args.backdrop_recolour), row0_line=args.row0_line,
                     wrap_rule=args.wrap_rule)

    inp = prv.load_inputs(survey, install, args.area, wd, False)
    views: List[Dict[str, Any]] = inp["views"]
    bg_rows = prv.learn_background(views, inp["geo"], inp["tables"])
    bg_flat = bg_index_flat(bg_rows)
    bgm = masks_of(bg_flat)

    # 1024 predictions: every module cell in all four facings (computed once)
    grid: Dict[Tuple[int, int, int], WallPred] = {}
    for (cx, cy), cf in product(model.keys, FACINGS):
        grid[(cx, cy, cf)] = model.walls(cx, cy, cf)

    per_view: List[Dict[str, Any]] = []
    for v in views:
        x, y, f = v["x"], v["y"], v["facing"]
        por_flat = list(v["raw"])
        vm = ViewMasks(por_flat, model.rgbw, bgm, model.backdrop_flat)
        ident = score(vm, grid[(x, y, f)]) if (x, y, f) in grid else None
        tk = transposed_key(x, y, f)
        trans = score(vm, grid[tk]) if tk in grid else None
        facings = {FACING_LETTER[f2]: score(vm, grid[(x, y, f2)]) for f2 in FACINGS if (x, y, f2) in grid}
        geoms = {key: score(vm, wp)["geom"] for key, wp in grid.items()}
        rk = rank_cells(geoms, (x, y, f) if ident else None)
        best_key = rk["best_key"]
        per_view.append({
            "seq": v["seq"], "x": x, "y": y, "facing": FACING_LETTER[f],
            "identity": ident, "transposed": {"key": list(tk), "score": trans},
            "facings_at_identity_cell": facings,
            "best_grid": {"geom": rk["best_geom"], "key": list(best_key), "facing": FACING_LETTER[best_key[2]]},
            "cells_tied_at_best": rk["ties"],
            "identity_is_among_best": rk["identity_is_best"],
            "identity_rank_of_1024": rk["identity_rank"],
            "top": [{"geom": geoms[k], "key": list(k), "facing": FACING_LETTER[k[2]]}
                    for k in rk["ordered"][:args.top]],
        })

    def mean(vals: List[Optional[float]]) -> Optional[float]:
        got = [v for v in vals if v is not None]
        return round(sum(got) / len(got), 4) if got else None

    summary = {
        "views": len(per_view),
        "identity_geom_mean": mean([p["identity"]["geom"] if p["identity"] else None for p in per_view]),
        "identity_raw_mean": mean([p["identity"]["raw"] if p["identity"] else None for p in per_view]),
        "transposed_geom_mean": mean([p["transposed"]["score"]["geom"] if p["transposed"]["score"] else None
                                      for p in per_view]),
        "transposed_raw_mean": mean([p["transposed"]["score"]["raw"] if p["transposed"]["score"] else None
                                     for p in per_view]),
        "best_grid_geom_mean": mean([p["best_grid"]["geom"] for p in per_view]),
        "best_is_identity": sum(1 for p in per_view if p["identity"] and
                                abs(p["best_grid"]["geom"] - p["identity"]["geom"]) < 1e-9),
        "best_is_transposed": sum(1 for p in per_view if p["transposed"]["score"] and
                                  p["best_grid"]["key"] == list(p["transposed"]["key"])),
    }

    summary["identity_is_among_best"] = sum(1 for p in per_view if p["identity_is_among_best"])
    summary["identity_geom_ge_transposed"] = sum(
        1 for p in per_view if p["identity"] and p["transposed"]["score"] and
        p["identity"]["geom"] >= p["transposed"]["score"]["geom"])
    summary["views_with_tied_best_cells"] = sum(1 for p in per_view if p["cells_tied_at_best"] > 1)
    agg = {"wall_ok": 0, "colour": 0, "over": 0, "under": 0, "bg_ok": 0}
    pair_cnt: Dict[Tuple[int, int], int] = {}
    for v in views:
        key = (v["x"], v["y"], v["facing"])
        wp = grid[key]
        es = error_split(wp, list(v["raw"]), bg_flat)
        for name in agg:
            agg[name] += es[name]
        for i, k in enumerate(wp.flat):
            if k is not None:
                pair_cnt[(k, v["raw"][i])] = pair_cnt.get((k, v["raw"][i]), 0) + 1
    summary["identity_error_split_px"] = agg
    summary["identity_wall_pairs_top"] = [
        {"dos_index": k, "dos_name": EGA_NAMES[k] if 0 <= k < 16 else "?", "por_index": p,
         "por_name": EGA_NAMES[p], "px": n}
        for (k, p), n in sorted(pair_cnt.items(), key=lambda kv: -kv[1])[:10]]

    checks = []
    for spec in args.dos_capture or []:
        cell, f, path, x0 = parse_capture_spec(spec)
        if x0 is not None:
            shot = sample_panel(path, x0)
            source = "panel x0=%d of %s" % (x0, path.name)
        else:
            if not path.is_file():
                raise Refusal("capture not found: %s" % path)
            shot = a2b.sample_dos(path, tuple(args.dos_box))
            source = "screenshot %s box %s" % (path.name, ",".join(str(b) for b in args.dos_box))
        if (cell[0], cell[1], f) not in grid:
            raise Refusal("capture cell %r facing %s not in the module" % (cell, FACING_LETTER[f]))
        wp = grid[(cell[0], cell[1], f)]
        m = match_panel(model, wp, shot)
        checks.append({"dos_cell": list(cell), "facing": FACING_LETTER[f], "source": source,
                       "model_vs_dos_share": m["share"], "tol": TOL,
                       "by_predicted_colour": m["by_predicted_colour"][:4],
                       "attribution_vs_por_engine_render": colour_attribution(
                           model, inp["geo"], inp["tables"], inp["banks"], bg_rows, cell[0], cell[1], f)})

    rep: Dict[str, Any] = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
        "playable": PLAYABLE, "labels": ["MEAS", "ASSUME", "UNKNOWN"], "assumptions": list(SCHEMA_ASSUMPTIONS),
        "area": args.area, "survey": str(survey), "module": str(args.module), "tlb": str(args.tlb),
        "back": str(args.back), "backdrop_id": args.backdrop_id, "wd_sets": wd,
        "module_keys": len(model.keys), "predictions": len(grid),
        "summary": summary, "views": per_view, "dos_checks": checks,
        "colours": colours_report(bg_rows, views, bg_flat, model),
    }
    (out / "report.json").write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    (out / "report.md").write_text(render_md(rep), encoding="utf-8")
    rep["out"] = str(out)
    return rep


def colours_report(bg_rows, views, bg_flat: Sequence[int], model: Optional[DosModel] = None) -> Dict[str, Any]:
    """Colours per area (MEAS of the PoR survey): the learned background per cell row, the PoR colours of the
    pixels that are not background (the wall palette, by share). With a design module: the design header
    backdrops and the zone of each survey cell (both readings of the zone byte), and the backdrop picture each
    survey cell would draw (ASSUME the boot.c rule)."""
    bg = []
    for row in bg_rows:
        cnt: Dict[int, int] = {}
        for p in row["pixels"]:
            cnt[p] = cnt.get(p, 0) + 1
        top = sorted(cnt.items(), key=lambda kv: -kv[1])[:3]
        bg.append({"cell_row": row["row"], "colours": [{"ega": p, "name": EGA_NAMES[p], "px": n} for p, n in top]})
    wall: Dict[int, int] = {}
    for v in views:
        for i, p in enumerate(v["raw"]):
            if p != bg_flat[i]:
                wall[p] = wall.get(p, 0) + 1
    total = sum(wall.values()) or 1
    top_wall = sorted(wall.items(), key=lambda kv: -kv[1])[:8]
    out: Dict[str, Any] = {
        "learned_background": bg,
        "non_background_wall_palette": [{"ega": p, "name": EGA_NAMES[p], "share": round(n / total, 4)}
                                        for p, n in top_wall],
        "horizon_pane_row": horizon_row(bg_rows),
    }
    if model is None:
        return out
    zone_rows = []
    pictures: Dict[str, int] = {}
    for v in views:
        byte5 = model.zone_bits.get((v["y"], v["x"]))
        z_low2 = byte5 & 3 if byte5 is not None else None
        z_geo = (byte5 >> 2) & 7 if byte5 is not None else None
        ua, pic = dos_backdrop_for_zone(model.header_backdrops, z_low2) if z_low2 is not None else (None, None)
        if pic is not None:
            pictures[str(pic)] = pictures.get(str(pic), 0) + 1
        zone_rows.append({"x": v["x"], "y": v["y"], "byte5": byte5, "zone_low2": z_low2, "zone_geo_py": z_geo,
                          "ua_id": ua, "back_picture": pic})
    out.update({
        "header_backdrops_HDR8_11": model.header_backdrops,
        "backdrop_picture_as_built": model.backdrop_id,
        "backdrop_rgb_as_built": {"row0_mid": list(model.backdrop[0][44]), "row40_mid": list(model.backdrop[40][44]),
                                  "row87_mid": list(model.backdrop[87][44])},
        "survey_cells_backdrop_picture_counts": pictures,
        "survey_cells": zone_rows,
        "zone_note": "UNKNOWN which zone reading the engine uses: boot.c cell_backdrop_id masks byte5 & 3, geo.py "
                     "reads (byte5 >> 2) & 7. Both give 0 on every survey cell of these modules (MEAS), so the "
                     "picture is HDR[8] whichever reading is right.",
    })
    return out


def horizon_row(bg_rows) -> Optional[int]:
    """The first cell row whose learned pattern is all floor-coloured (brown, EGA 6), in pane rows (x8)."""
    for row in bg_rows:
        if row["pixels"] and all(p == 6 for p in row["pixels"]):
            return row["row"] * CELL
    return None


def run_colours_only(args: argparse.Namespace, install: Path, out: Path, survey: Path,
                     wd: Dict[int, Optional[int]]) -> Dict[str, Any]:
    """No design module given: the learned background and the PoR wall palette only (areas without a module)."""
    inp = prv.load_inputs(survey, install, args.area, wd, False)
    views = inp["views"]
    bg_rows = prv.learn_background(views, inp["geo"], inp["tables"])
    bg_flat = bg_index_flat(bg_rows)
    rep = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
           "playable": PLAYABLE, "labels": ["MEAS", "ASSUME", "UNKNOWN"], "mode": "colours-only",
           "area": args.area, "survey": str(survey), "views": len(views), "wd_sets": wd,
           "colours": colours_report(bg_rows, views, bg_flat, None)}
    (out / "report.json").write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    col = rep["colours"]
    lines = ["# G-ART A3e colours, area %d (static, read-only)" % args.area, "",
             "Survey %s, %d views (MEAS). playable: false." % (survey, len(views)), "",
             "Learned background (H4, per cell row): " + "; ".join(
                 "row %d %s" % (r["cell_row"], "/".join(c["name"] for c in r["colours"][:2]))
                 for r in col["learned_background"]),
             "", "Horizon (first all-floor cell row, pane row): %s" % col["horizon_pane_row"], "",
             "Non-background PoR colours: " + ", ".join("%s %.1f%%" % (c["name"], 100 * c["share"])
                                                       for c in col["non_background_wall_palette"])]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    rep["out"] = str(out)
    return rep


def render_md(rep: Dict[str, Any]) -> str:
    s = rep["summary"]
    lines = ["# G-ART A3e cell map, area %d (static, read-only)" % rep["area"], "",
             "Labels: MEAS measured here; ASSUME named; UNKNOWN open. playable: false.", "",
             "Module %s; TLB %s; backdrop picture %d of %s; survey %s." %
             (rep["module"], rep["tlb"], rep["backdrop_id"], rep["back"], rep["survey"]), "",
             "## Summary (MEAS)", "",
             "| measure | value |", "|---|---:|",
             "| views | %d |" % s["views"],
             "| identity (same key), geom mean | %s |" % s["identity_geom_mean"],
             "| identity, raw mean | %s |" % s["identity_raw_mean"],
             "| transposed, geom mean | %s |" % s["transposed_geom_mean"],
             "| transposed, raw mean | %s |" % s["transposed_raw_mean"],
             "| best of %d predictions, geom mean (oracle) | %s |" % (rep["predictions"], s["best_grid_geom_mean"]),
             "| views whose best is the identity (first found) | %d |" % s["best_is_identity"],
             "| views where identity is among the tied best cells | %d |" % s["identity_is_among_best"],
             "| views with more than one cell tied at the best score | %d |" % s["views_with_tied_best_cells"],
             "| views where identity geom >= transposed geom | %d |" % s["identity_geom_ge_transposed"],
             "| views whose best is the transposed key | %d |" % s["best_is_transposed"], "",
             "## Per view (MEAS)", "",
             "| seq | x,y | PoR facing | identity geom | identity raw | transposed geom | best (geom) | best cell,facing | identity rank |",
             "|---:|---|---|---:|---:|---:|---:|---|---:|"]
    for p in rep["views"]:
        i = p["identity"] or {}
        t = p["transposed"]["score"] or {}
        b = p["best_grid"]
        lines.append("| %d | %d,%d | %s | %s | %s | %s | %.4f | %d,%d %s | %d |" % (
            p["seq"], p["x"], p["y"], p["facing"], i.get("geom"), i.get("raw"), t.get("geom"),
            b["geom"], b["key"][0], b["key"][1], b["facing"], p["identity_rank_of_1024"]))
    es = s["identity_error_split_px"]
    lines += ["", "Identity error split over all views (pixels, MEAS): " + ", ".join(
        "%s %d" % (k, v) for k, v in es.items()), "",
        "Most frequent (DOS wall index, PoR index) pairs at identity: " + "; ".join(
        "%s->%s %d" % (p["dos_name"], p["por_name"], p["px"]) for p in s["identity_wall_pairs_top"][:6]), ""]
    if rep["dos_checks"]:
        lines += ["", "## DOS captures against the model (MEAS)", "",
                  "| DOS cell | facing | source | model vs DOS (raw share) |", "|---|---|---|---:|"]
        for c in rep["dos_checks"]:
            lines.append("| %d,%d | %s | %s | %.4f |" % (c["dos_cell"][0], c["dos_cell"][1], c["facing"],
                                                     c["source"], c["model_vs_dos_share"]))
            at = c["attribution_vs_por_engine_render"]
            lines.append("")
            lines.append("At %d,%d %s the model's wall pixels equal the PoR engine render on %s of %d (ASSUME the renderer "
                         "holds at this key). Top pairs (DOS idx, PoR render idx, piece): %s." % (
                             at["cell"][0], at["cell"][1], at["facing"], at["dos_equal_share"], at["dos_wall_px"],
                             "; ".join("%d/%d %s %d" % (p["dos_index"], p["por_render_index"], p["piece"], p["px"])
                                       for p in at["top_pairs_with_piece"][:5])))
    lines += ["", "## Colours (MEAS unless named)", ""]
    col = rep["colours"]
    lines.append("Learned background (H4, per cell row): " + "; ".join(
        "row %d %s" % (r["cell_row"], "/".join(c["name"] for c in r["colours"][:2])) for r in col["learned_background"]))
    lines.append("")
    lines.append("Non-background PoR colours over the views: " + ", ".join(
        "%s %.1f%%" % (c["name"], 100 * c["share"]) for c in col["non_background_wall_palette"]))
    lines.append("")
    lines.append("Design header backdrops HDR[8..11] = %s; picture as built = %d; survey cells draw pictures %s "
                 "(ASSUME boot.c rule); picture RGB at row 0 %s, row 87 %s." % (
                     col["header_backdrops_HDR8_11"], col["backdrop_picture_as_built"],
                     col["survey_cells_backdrop_picture_counts"], col["backdrop_rgb_as_built"]["row0_mid"],
                     col["backdrop_rgb_as_built"]["row87_mid"]))
    lines.append("")
    lines.append(col["zone_note"])
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="G-ART A3e: static cell map of PoR survey views vs the DOS model.")
    ap.add_argument("--install", required=True, help="PoR install root (read only)")
    ap.add_argument("--area", type=int, required=True)
    ap.add_argument("--wd-sets", required=True, help="WALLDEF blocks per set, e.g. 1:1,2:5,3:9 (for the PoR tables)")
    ap.add_argument("--survey", required=True, help="survey folder with explore.json and views.jsonl")
    ap.add_argument("--module", help="design module GEO (GEOnnn.DAT); omit for colours only")
    ap.add_argument("--tlb", help="8X8DC.TLB of the design (sets 14..16)")
    ap.add_argument("--back", help="BACK.TLB")
    ap.add_argument("--backdrop-id", type=int, default=8)
    ap.add_argument("--wrap-rule", action="store_true",
                    help="A3h: run-J calls of facets 2..4 draw idx 1 (the jt200 wrap), not idx 20/29/38 (MEAS, DOS 4,6 S)")
    ap.add_argument("--row0-line", type=int, default=a2b.CALL_LINE_Y,
                    help="A3h: engine call line of walk row 0 (default 8 = the original model; stock TLB says 0)")
    ap.add_argument("--backdrop-recolour", action="append",
                    help="what-if: 'r,g,b=r,g,b' recolours the backdrop picture (e.g. the cyan sky to white)")
    ap.add_argument("--dos-capture", action="append", help="'x,y,F=PATH' or 'x,y,F=PATH@X0' (3x panel)")
    ap.add_argument("--dos-box", type=int, nargs=4, default=list(DOS_BOX), metavar=("X0", "Y0", "X1", "Y1"))
    ap.add_argument("--top", type=int, default=3)
    ap.add_argument("--out", required=True, help="output folder (must be under a data folder)")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        rep = run_area(args)
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    if rep.get("mode") == "colours-only":
        print("area %d colours only: %d views, learned horizon at pane row %s" % (
            rep["area"], rep["views"], rep["colours"]["horizon_pane_row"]))
        print("wrote %s" % rep["out"])
        return 0
    s = rep["summary"]
    print("area %d: views %d, identity geom mean %s, transposed geom mean %s, best-of-grid mean %s"
          % (rep["area"], s["views"], s["identity_geom_mean"], s["transposed_geom_mean"], s["best_grid_geom_mean"]))
    for c in rep["dos_checks"]:
        print("DOS %d,%d %s: model vs capture %.4f (%s)" % (c["dos_cell"][0], c["dos_cell"][1], c["facing"],
                                                           c["model_vs_dos_share"], c["source"]))
    print("wrote %s" % rep["out"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
