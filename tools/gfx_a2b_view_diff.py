#!/usr/bin/env python3
"""G-ART A2b: why the DOS FRUA view of PoR wall art differs from the PoR capture, cell by cell.

Status: ANALYSIS, read-only, playable: false, binds_wall_slot: false. Records no port result.

Labels used in every output table and in docs/gfx-a2b-view-diff.md:
  MEAS    measured by this run on the named inputs (read-only)
  ASSUME  an assumption, named where it is used (engine facts taken from source docs, not run)
  UNKNOWN not established; the tool does not guess it

What it does (for the view cells in --cells, default 14,4 facing S and W):
  1. EDGES     the four edge bytes of the cell and its neighbours in the converted module
               (GEO010 of PORSLICE.DSN, read with tools/geo.py), each mapped to its engine
               (group, facet, near piece index family) and to the PoR source (wall slot, door
               flag) read from GEO2 block 20 (tools/por_view_geo_correlate.load_geo_block).
               The module byte is compared with the slice rule (por_map.map_edge, door-1
               passability as built by por_slice_build: --door1-passability 0).
  2. WALK      the walker's draw calls (run, wall slot, row, col) from the PoR data and from the
               module data (gfx_por_region.scene_calls). Equal calls mean the same faces are
               drawn at the same places; the difference is then only in what each face draws.
  3. PoR       the PoR render (por_render_view.render_view_detail, the 132-view survey's tables,
               banks and learned background) against the PoR capture PNG of the pane, pixel by
               pixel over the whole 88x88 pane (ceiling and floor included).
  4. DOS       the FRUA prediction: for each walk call, the engine's jt200 fold (group =
               (slot-1)//5 -> wall set ART_SETS[group]; facet = (slot-1)%5; facets 2-4 first
               draw the group's facet-0 piece idx depth+2 as a far cap, then the near piece idx
               NEAR_BASE[facet]+depth), the pieces read from the spliced DOS wall TLB (sets 14-16),
               placed at pane (8*col, 8*row + 8*ROWS(run) - h), over the backdrop picture id 8
               of BACK.TLB. Then the prediction is compared with the DOS screenshot pane (coarse,
               the pane box is an ASSUME from docs/gfx-a2-dos-check.md).

Usage (stdlib plus the repo tools; output only under a folder with 'data' in its path):
  python tools/gfx_a2b_view_diff.py --install "G:/Games/Pool of Radiance" \\
      --module data/work/por-slice/run-por-art/final/PORSLICE.DSN/GEO010.DAT \\
      --manifest data/work/gfx-a2/manifests/area-2.json \\
      --survey data/work/por-survey/synth-a-GEO2_20 \\
      --tlb data/work/gfx-a2/8X8DC.TLB --back data/work/gfx-a2/BACK.TLB \\
      --por-capture S=data/work/por-shots/turn1.png --por-capture W=data/work/por-shots/step1.png \\
      --dos-capture S=data/work/frua-dos-shots/T14c/20-v3-at-14-4-facing-S.png \\
      --dos-capture W=data/work/frua-dos-shots/T14c/19-v3-at-14-4-facing-W.png \\
      --out data/work/gfx-a2b [--json report.json]

Exit codes: 0 ok; 2 refused (bad input, missing file, output outside a data folder or inside the
install). The PoR install is read only; nothing is written outside --out.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import geo as geomod                       # noqa: E402  (module GEO parser)
import por_map as pm                       # noqa: E402  (map_edge, PoR GEO decode)
import por_render_view as prv              # noqa: E402  (PoR renderer, survey inputs)
import por_view_geo_correlate as pvg       # noqa: E402  (load_geo_block)
import por_pic_decode as ppd               # noqa: E402  (EGA standard palette)
import gfx_por_region as gpr               # noqa: E402  (scene_calls, run_rectangles)
import gfx_dos_tlb as dt                   # noqa: E402  (HLIB master reader)
import wall_extract as we                  # noqa: E402  (GLIB piece reader)
import gfx_view_assemble as gva            # noqa: E402  (PNG writer)
import gfx_wallset_build as gwb            # noqa: E402  (NEAR_BASE, depth rule)

SCHEMA = "openua.gfx-a2b-view-diff"
SCHEMA_VERSION = 1
STATUS = "analysis-read-only"
TOOL = "tools/gfx_a2b_view_diff.py"
PLAYABLE = False

PANE = 88
CELL = 8
CELLS = 11
TRANSPARENT = 255            # DOS byte for a transparent wall pixel (boot.c:14094-14122)
BAND_BASE = 32               # wall palette: DOS byte = 32 + PoR index (boot.c:13056-13080)
EGA = [tuple(c) for c in ppd.EGA_STANDARD_PALETTE]
RUN_LETTERS = "ABCDEFGHIJ"
FACING_NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
DEFAULT_WD_SETS = {1: 2, 2: 4, 3: 1}          # survey synth-a-GEO2_20 (render-synth-a-GEO2_20.md)
DEFAULT_AREA = 2
PANE_ORIGIN_POR = (56, 99)                    # PoR capture pane top-left (2x), measured on turn1/step1
PANE_SCALE_POR = 2
PANE_BOX_DOS = (56, 107, 234, 322)            # DOS pane (x0, y0, x1, y1), ASSUME from gfx-a2-dos-check.md
EDGE_NAMES = ("N", "E", "S", "W")
TOL = 30                                       # per-channel tolerance for screenshot colour matches

DEFAULT_EDGE_CELLS = ((14, 4), (13, 4), (15, 4), (14, 3), (14, 5))


class Refusal(Exception):
    """A named refusal (exit 2)."""


# ----------------------------------------------------------------- slot, group and facet rules

def fold_nibble(nib: int) -> Optional[Tuple[int, int]]:
    """(group, facet) of a wall nibble 1..15, the jt200 fold (boot.c:14752-14755):
    group = (n-1)//5 (set ART_SETS[group]), facet = (n-1)%5. Nibble 0 draws nothing."""
    if nib == 0:
        return None
    if not 1 <= nib <= 15:
        raise Refusal("wall nibble %r outside 0..15" % (nib,))
    return (nib - 1) // 5, (nib - 1) % 5


def depth_of_run(run: int) -> int:
    """Depth k of a walk run (piece letter A..J = 0..9): A=0 ... I=8, J=-1 (gfx-cut-front FRONT_ROWS)."""
    if not 0 <= run <= 9:
        raise Refusal("run %r outside 0..9" % (run,))
    return -1 if run == 9 else run


WRAP_RUN = 9                                  # run J (index 9): the depth -1 call, the jt200 wrap (A3h)


def dos_pieces_for(slot: int, run: int, wrap_rule: bool = False) -> List[Dict[str, Any]]:
    """The DOS pieces one walk call draws, in engine order (far cap first, then near).
    Each entry: role, group, facet, set index into ART_SETS, piece idx.
    wrap_rule (A3h, MEAS on the DOS capture 11-area3-4-6-S, default off): a run-J call of facets 2..4 draws
    the group's facet-0 piece idx 1 as its near piece and no far cap. boot.c:14762-14766 resets code to 1 when
    sub wraps (code > 2), so the facet-2..4 near idx 20/29/38 at depth -1 is never drawn."""
    fold = fold_nibble(slot)
    if fold is None:
        return []
    group, facet = fold
    depth = depth_of_run(run)
    out: List[Dict[str, Any]] = []
    if wrap_rule and run == WRAP_RUN and facet >= 2:
        return [{"role": "near", "group": group, "facet": 0, "idx": 1}]
    if facet >= 2:
        # boot.c:14790-14791: facets 2..4 draw the group's facet-0 piece idx sub+1 first (far cap)
        out.append({"role": "far-cap", "group": group, "facet": 0, "idx": depth + 2})
    out.append({"role": "near", "group": group, "facet": facet,
                "idx": gwb.NEAR_BASE[facet] + depth})
    return out


# ----------------------------------------------------------------- inputs

def load_module(path: Path) -> Dict[Tuple[int, int], Dict[str, Tuple[int, int]]]:
    """Module GEO -> {(a, b): {N/E/S/W: (nibble, passability)}} with display (a, b) = (row, col).
    Read with tools/geo.py: Geo.cell(col=b, row=a), bytes N,E,S,W (docs/geo-format.md, T13.10)."""
    if not path.is_file():
        raise Refusal("module GEO not found: %s" % path)
    try:
        g = geomod.Geo.parse(path.read_bytes())
    except geomod.GeoError as exc:
        raise Refusal("module GEO refused: %s" % exc)
    out: Dict[Tuple[int, int], Dict[str, Tuple[int, int]]] = {}
    for a in range(g.height):
        for b in range(g.width):
            c = g.cell(col=b, row=a)
            out[(a, b)] = {k: (c[i] & 15, c[i] >> 4) for i, k in enumerate(EDGE_NAMES)}
    return out


def load_por(install: Path) -> Dict[Tuple[int, int], Dict[str, Tuple[int, int]]]:
    """PoR GEO2 block 20 (read only) -> {(x, y): {N/E/S/W: (slot, door)}}. x = display row, y = col."""
    _raw, cells = pvg.load_geo_block(install, "GEO2.DAX/20")
    return {(c["x"], c["y"]): {k: (c["edges"][k][0], c["edges"][k][1]) for k in EDGE_NAMES} for c in cells}


def load_manifest(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        raise Refusal("manifest not found: %s" % path)
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise Refusal("manifest is not JSON: %s" % exc)
    if not isinstance(d, dict) or "wall_bindings" not in d or "art_sets" not in d:
        raise Refusal("manifest needs wall_bindings and art_sets")
    binding = {int(k): int(v) for k, v in d["wall_bindings"].items()}
    arts = [int(v) for v in d["art_sets"]]
    if len(arts) != 3:
        raise Refusal("art_sets must hold three set ids (groups 0..2)")
    return {"binding": binding, "art_sets": arts, "door_bindings": d.get("door_bindings")}


def nibble_to_por_slot(binding: Dict[int, int]) -> Dict[int, int]:
    """Inverse of wall_bindings (PoR slot -> nibble). Returns {nibble: PoR slot}."""
    inv: Dict[int, int] = {}
    for slot, nib in binding.items():
        if nib in inv:
            raise Refusal("two PoR slots bind nibble %d" % nib)
        inv[nib] = slot
    return inv


# ----------------------------------------------------------------- 1. edges

def bound_nibble(slot: int, binding: Optional[Dict[int, int]] = None) -> int:
    """The module nibble of a PoR wall slot under a wall_bindings map (PoR slot -> nibble). Identity when
    no binding is given (A2b). Slot 0 (open) stays 0. A2c: the F2 manifest binds 11 -> 14 and 14 -> 11."""
    if slot == 0:
        return 0
    return slot if binding is None else binding.get(slot, slot)


def _expected_byte(slot: int, door: int, door1: int, binding: Optional[Dict[int, int]]) -> Tuple[int, str]:
    """(module byte, rule) the slice writes for a PoR edge: map_edge's passability with the bound nibble."""
    exp, rule = pm.map_edge(slot, door, door1_passability=door1)
    return (exp & 0xF0) | bound_nibble(slot, binding), rule


def edge_rows(cells: Sequence[Tuple[int, int]], module: Dict, por: Dict, inv: Dict[int, int],
              art_sets: Sequence[int], door1: int = 0,
              binding: Optional[Dict[int, int]] = None) -> List[Dict[str, Any]]:
    """One row per (cell, edge): module byte, nibble, group, facet, set id, PoR (slot, door) and the
    expected module byte under por_map.map_edge with the slice's door-1 passability (MEAS).
    `binding` (PoR slot -> nibble) gives the expected nibble; None is the identity (A2b)."""
    rows: List[Dict[str, Any]] = []
    for (a, b) in cells:
        for k in EDGE_NAMES:
            nib, pas = module[(a, b)][k]
            byte = (pas << 4) | nib
            fold = fold_nibble(nib)
            pslot, pdoor = por[(a, b)][k]
            exp, rule = _expected_byte(pslot, pdoor, door1, binding)
            row = {"cell": [a, b], "edge": k, "byte": "%02x" % byte, "passability": pas, "nibble": nib,
                   "group": None if fold is None else fold[0],
                   "facet": None if fold is None else fold[1],
                   "set_id": None if fold is None else art_sets[fold[0]],
                   "por_slot": pslot, "por_door": pdoor, "por_rule": rule,
                   "expected_byte": "%02x" % exp, "byte_matches_slice_rule": (exp & 0xFF) == byte,
                   "expected_nibble": bound_nibble(pslot, binding),
                   "nibble_is_por_slot": nib == pslot,
                   "bound_por_slot": inv.get(nib)}
            rows.append(row)
    return rows


def module_vs_por(module: Dict, por: Dict, door1: int = 0,
                  binding: Optional[Dict[int, int]] = None) -> Dict[str, Any]:
    """Whole-map check (MEAS): every cell, every edge. Counts: nibble differences between the module and
    the PoR slot under `binding` (identity when None), and module bytes that differ from the slice rule
    (por_map.map_edge, door-1 passability, bound nibble)."""
    n = diff_slot = rule_miss = 0
    for key, edges in por.items():
        for k in EDGE_NAMES:
            n += 1
            nib, pas = module[key][k]
            if nib != bound_nibble(edges[k][0], binding):
                diff_slot += 1
            exp, _rule = _expected_byte(edges[k][0], edges[k][1], door1, binding)
            if exp != ((pas << 4) | nib):
                rule_miss += 1
    return {"edges": n, "slot_differs": diff_slot, "byte_differs_from_slice_rule": rule_miss}


def calls_as_por_slots(calls: Sequence[Tuple[int, int, int, int]], inv: Dict[int, int]) -> List[Tuple[int, int, int, int]]:
    """Walk calls read from the module (run, nibble, row, col) with the nibble turned back into the PoR slot
    it binds (inv: nibble -> PoR slot), so they compare with the PoR walk's (run, slot, row, col). The
    walk itself is the same for any binding; only the slot labels move. Nibble 0 (open) is kept."""
    return [(r, inv.get(s, s) if s else s, row, col) for (r, s, row, col) in calls]


def neighbour_consistency(module: Dict) -> List[Dict[str, Any]]:
    """Shared-edge check (MEAS): the E edge of (a,b) and the W edge of (a+1,b) are one wall
    in the world; N/S likewise with b. Reports each pair whose two stored nibbles differ."""
    out: List[Dict[str, Any]] = []
    pairs = (("E", (1, 0), "W"), ("S", (0, 1), "N"))
    for (a, b) in sorted(module):
        for k, (da, db), opp in pairs:
            n2 = (a + da, b + db)
            if n2 not in module:
                continue
            m1, m2 = module[(a, b)][k][0], module[n2][opp][0]
            if m1 != m2:
                out.append({"cell": [a, b], "edge": k, "nibble": m1, "neighbour": list(n2),
                            "neighbour_edge": opp, "neighbour_nibble": m2})
    return out


# ----------------------------------------------------------------- 2. walk calls

def calls_table(calls: Sequence[Tuple[int, int, int, int]], art_sets: Sequence[int]) -> List[Dict[str, Any]]:
    rows = []
    for i, (run, slot, row, col) in enumerate(calls):
        fold = fold_nibble(slot)
        pieces = dos_pieces_for(slot, run) if slot else []
        rows.append({"call": i, "run": RUN_LETTERS[run], "depth": depth_of_run(run), "slot": slot,
                     "group": None if fold is None else fold[0],
                     "facet": None if fold is None else fold[1],
                     "set_id": None if fold is None else art_sets[fold[0]],
                     "row": row, "col": col,
                     "dos_pieces": [{"role": p["role"], "set_id": art_sets[p["group"]],
                                     "facet": p["facet"], "idx": p["idx"]} for p in pieces],
                     "on_pane": 0 <= row < CELLS and 0 <= col < CELLS})
    return rows


# ----------------------------------------------------------------- 3. PoR render and capture

def sample_capture(path: Path, origin: Tuple[int, int] = PANE_ORIGIN_POR, scale: int = PANE_SCALE_POR
                   ) -> Tuple[List[List[Optional[int]]], Dict[str, int]]:
    """88x88 EGA indices read from an integer-scaled capture PNG (MEAS). Non-uniform blocks and
    colours outside the EGA palette are counted, not guessed."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover - environment check
        raise Refusal("PIL is needed to read capture PNGs: %s" % exc)
    if not path.is_file():
        raise Refusal("capture not found: %s" % path)
    im = Image.open(path).convert("RGB")
    px = im.load()
    x0, y0 = origin
    out: List[List[Optional[int]]] = [[None] * PANE for _ in range(PANE)]
    stats = {"nonuniform_blocks": 0, "colours_outside_ega": 0}
    for j in range(PANE):
        for i in range(PANE):
            block = [px[x0 + scale * i + dx, y0 + scale * j + dy] for dx in range(scale) for dy in range(scale)]
            if len(set(block)) != 1:
                stats["nonuniform_blocks"] += 1
            c = block[0]
            if c in EGA:
                out[j][i] = EGA.index(c)
            else:
                stats["colours_outside_ega"] += 1
    return out, stats


def diff_pane(a: Sequence[Sequence[Optional[int]]], b: Sequence[Sequence[Optional[int]]]) -> Dict[str, Any]:
    """Pixel diff over the whole pane (MEAS). None in either frame counts as its own value."""
    diffs = [(r, c, a[r][c], b[r][c]) for r in range(PANE) for c in range(PANE) if a[r][c] != b[r][c]]
    kinds: Dict[str, int] = {}
    for _r, _c, x, y in diffs:
        key = "%s->%s" % (x, y)
        kinds[key] = kinds.get(key, 0) + 1
    top = sorted(kinds.items(), key=lambda kv: -kv[1])[:6]
    return {"pixels": PANE * PANE, "differ": len(diffs), "top_kinds": top}


def por_render(survey: Path, install: Path, calls_frame: Tuple[int, int, int]) -> Dict[str, Any]:
    """Render PoR's view for (x, y, facing) with the survey's tables, banks and learned background."""
    inp = prv.load_inputs(survey, install, DEFAULT_AREA, DEFAULT_WD_SETS, False)
    views = inp["views"]
    bg = [r["pixels"] for r in prv.learn_background(views, inp["geo"], inp["tables"])]
    x, y, f = calls_frame
    frame, cells = prv.render_view_detail(inp["geo"], x, y, f, inp["tables"], inp["banks"], bg)
    return {"frame": frame, "survey_block": inp["block"], "views": len(views), "learned_rows": len(bg)}


# ----------------------------------------------------------------- 4. DOS prediction

def load_sets(tlb: Path, ids: Sequence[int]) -> Dict[int, bytes]:
    """GLIB bytes of the wall sets (DOS spliced TLB), keyed by set id."""
    if not tlb.is_file():
        raise Refusal("TLB not found: %s" % tlb)
    buf = tlb.read_bytes()
    out: Dict[int, bytes] = {}
    for sid in ids:
        out[sid] = dt.glib_items(dt.set_for_id(buf, sid))
    return out


def set_palette_rgb(glib: bytes) -> Dict[int, Tuple[int, int, int]]:
    """Item 0 palette of a wall set: DOS byte -> RGB (boot.c:13040-13080 layout: first, count, RGB)."""
    entries = [glib[o:e] for o, e in _glib_entries(glib)]
    pal = entries[0]
    first, ncol = struct.unpack_from(">HH", pal, 2)
    return {first + i: tuple(pal[8 + 3 * i: 8 + 3 * i + 3]) for i in range(ncol)}


def _glib_entries(glib: bytes) -> List[Tuple[int, int]]:
    count = struct.unpack_from(">H", glib, 8)[0]
    offs = list(struct.unpack_from(">%dI" % (count + 1), glib, 16))
    return [(offs[i], offs[i + 1]) for i in range(count)]


def backdrop_rgb(back: Path, pic_id: int = 8) -> List[List[Tuple[int, int, int]]]:
    """Backdrop picture `pic_id` from BACK.TLB as RGB rows (MEAS of the file; the DOS draw is ASSUME:
    the 88x88 picture under the walls, boot.c load_backdrop)."""
    if not back.is_file():
        raise Refusal("BACK.TLB not found: %s" % back)
    buf = back.read_bytes()
    leaf = dt.glib_items(dt.set_for_id(buf, pic_id))
    entries = [leaf[o:e] for o, e in _glib_entries(leaf)]
    pal = entries[0]
    first, ncol = struct.unpack_from(">HH", pal, 2)
    rgb_of = {first + i: tuple(pal[8 + 3 * i: 8 + 3 * i + 3]) for i in range(ncol)}
    pic = entries[1]
    rows, _xh, _yh, stride, _flags = struct.unpack_from(">HhhBB", pic, 0)
    if (rows, stride * 8) != (PANE, PANE):
        raise Refusal("backdrop picture %d is %dx%d, expected 88x88" % (pic_id, stride * 8, rows))
    px = pic[8:8 + rows * PANE]
    return [[rgb_of.get(px[r * PANE + c], (255, 0, 255)) for c in range(PANE)] for r in range(PANE)]


def place_piece(canvas: List[List[Optional[Tuple[int, int, int]]]], src: List[List[Optional[int]]],
                x: int, y: int) -> int:
    """Blit a piece (rows of EGA index or None for transparent) at pane (x, y); returns pixels written."""
    written = 0
    for r, row in enumerate(src):
        yy = y + r
        if not 0 <= yy < PANE:
            continue
        for c, v in enumerate(row):
            xx = x + c
            if v is None or not 0 <= xx < PANE:
                continue
            canvas[yy][xx] = v
            written += 1
    return written


def piece_rows(glib: bytes, idx: int) -> Optional[Tuple[int, int, List[List[Optional[int]]]]]:
    """(h, w, rows) of piece idx of a wall set, EGA indices (DOS byte - 32), None where transparent."""
    p = we.piece(glib, idx)
    if p is None:
        return None
    h, w, raw = p["h"], p["w"], p["px"]
    rows: List[List[Optional[int]]] = []
    for r in range(h):
        row = []
        for c in range(w):
            v = raw[r * w + c]
            row.append(None if v == TRANSPARENT else v - BAND_BASE)
        rows.append(row)
    return h, w, rows


CALL_LINE_X = 0      # ASSUME (calibrated on the DOS door, G call at col 2): pane x = 8*col - xbear
CALL_LINE_Y = 8      # ASSUME (calibrated on the DOS door): pane y = 8*row + 8 - ybear, the engine's
                     # top-anchored call line (boot.c:14668-14670 jt114 swap; stock facets 0/1 have ybear 0)


def piece_origin(mode: str, call: Tuple[int, int, int, int], h: int, yb: int, xb: int,
                 rows_in_region: int, row0_line: int = CALL_LINE_Y) -> Tuple[int, int]:
    """Pane (x, y) of a piece's top-left for one walk call.
    mode 'stored': what the DOS engine does with the bearings in the TLB (Y0 = call line - ybear).
    mode 'bottom': the A1 cut's intent, bottom-aligned in the PoR run region (the cut rectangle).
    row0_line (A3h): the call line of a walk call on row 0. The default CALL_LINE_Y (8) is the original model;
    the stock TLB says 0 (the H and I overlays of stock sets end exactly at pane row 88 only with 0, A3h section 2)."""
    run, _slot, row, col = call
    if mode == "stored":
        line = row0_line if row == 0 else CALL_LINE_Y + CELL * row
        return CALL_LINE_X + CELL * col - xb, line - yb
    if mode == "bottom":
        return CELL * col, CELL * row + CELL * rows_in_region - h
    raise Refusal("placement mode %r unknown" % (mode,))


def predict_walls(calls: Sequence[Tuple[int, int, int, int]], art_sets: Sequence[int],
                  sets: Dict[int, bytes], placement: str = "stored", drop_far_caps: bool = False,
                  row0_line: int = CALL_LINE_Y, wrap_rule: bool = False) -> Dict[str, Any]:
    """The FRUA wall layer for one view (ASSUME: engine order, placement; see module doc).
    Returns the EGA-index frame (None = nothing drawn), the last writer per pixel, and counts."""
    frame: List[List[Optional[int]]] = [[None] * PANE for _ in range(PANE)]
    last: List[List[Optional[str]]] = [[None] * PANE for _ in range(PANE)]
    rects = gpr.run_rectangles()
    counts: Dict[str, int] = {}
    for (run, slot, row, col) in calls:
        for p in dos_pieces_for(slot, run, wrap_rule):
            if drop_far_caps and p["role"] == "far-cap":
                continue
            sid = art_sets[p["group"]]
            got = piece_rows(sets[sid], p["idx"])
            if got is None:
                counts["missing_piece"] = counts.get("missing_piece", 0) + 1
                continue
            h, w, rows = got
            pe = we.piece(sets[sid], p["idx"])
            rows_in_region = rects[run]["rows"]
            x, y = piece_origin(placement, (run, slot, row, col), h, pe["yb"], pe["xb"], rows_in_region,
                                row0_line)
            tag = "%s set%d f%d idx%d (run %s, slot %d)" % (p["role"], sid, p["facet"], p["idx"],
                                                          RUN_LETTERS[run], slot)
            n = 0
            for r, rowv in enumerate(rows):
                yy = y + r
                if not 0 <= yy < PANE:
                    continue
                for c, v in enumerate(rowv):
                    xx = x + c
                    if v is None or not 0 <= xx < PANE:
                        continue
                    frame[yy][xx] = v
                    last[yy][xx] = tag
                    n += 1
            key = p["role"] + ("-facet0" if p["role"] == "far-cap" else "-facet%d" % p["facet"])
            counts[key] = counts.get(key, 0) + n
    return {"frame": frame, "last": last, "written": counts}


def compose(backdrop: List[List[Tuple[int, int, int]]], walls: List[List[Optional[int]]],
            rgb_of_wall: Dict[int, Tuple[int, int, int]]) -> List[List[Tuple[int, int, int]]]:
    out = [[backdrop[r][c] for c in range(PANE)] for r in range(PANE)]
    for r in range(PANE):
        for c in range(PANE):
            v = walls[r][c]
            if v is not None:
                out[r][c] = rgb_of_wall.get(v, EGA[v] if 0 <= v < 16 else (255, 0, 255))
    return out


def calibrate_box(pred: List[List[Tuple[int, int, int]]], path: Path,
                  start: Tuple[int, int, int, int], span: int = 6) -> Tuple[Tuple[int, int, int, int], int]:
    """Coordinate search on the pane box (ASSUME box, fitted IN SAMPLE on one capture): move one side at a
    time by up to +-span pixels and keep the box with the most pixels within TOL of the prediction."""
    def score(box: Tuple[int, int, int, int]) -> int:
        cap = sample_dos(path, box)
        return sum(1 for r in range(PANE) for c in range(PANE)
                   if all(abs(pred[r][c][k] - cap[r][c][k]) <= TOL for k in range(3)))
    best = tuple(start)
    best_score = score(best)
    for side in range(4):
        for delta in range(-span, span + 1):
            cand = list(best)
            cand[side] += delta
            if cand[2] - cand[0] < PANE or cand[3] - cand[1] < PANE:
                continue
            s = score(tuple(cand))
            if s > best_score:
                best, best_score = tuple(cand), s
    return best, best_score


def sample_dos(path: Path, box: Tuple[int, int, int, int]) -> List[List[Tuple[int, int, int]]]:
    """88x88 RGB sampled from a DOS screenshot pane box (non-integer, nearest centre). ASSUME box."""
    try:
        from PIL import Image
    except ImportError as exc:  # pragma: no cover
        raise Refusal("PIL is needed to read screenshots: %s" % exc)
    if not path.is_file():
        raise Refusal("DOS capture not found: %s" % path)
    px = Image.open(path).convert("RGB").load()
    x0, y0, x1, y1 = box
    sx = (x1 - x0) / PANE
    sy = (y1 - y0) / PANE
    return [[px[int(x0 + (c + 0.5) * sx), int(y0 + (r + 0.5) * sy)] for c in range(PANE)] for r in range(PANE)]


def near_colour(rgb: Tuple[int, int, int], palette: Sequence[Tuple[int, int, int]]) -> Tuple[int, int]:
    best = min(range(len(palette)), key=lambda i: sum((rgb[k] - palette[i][k]) ** 2 for k in range(3)))
    return best, sum((rgb[k] - palette[best][k]) ** 2 for k in range(3))


def match_dos(pred: List[List[Tuple[int, int, int]]], cap: List[List[Tuple[int, int, int]]]) -> Dict[str, Any]:
    """Coarse comparison (MEAS of the sampled screenshot): pixels within TOL per channel."""
    same = 0
    by_class: Dict[str, List[int]] = {}
    for r in range(PANE):
        for c in range(PANE):
            p, q = pred[r][c], cap[r][c]
            ok = all(abs(p[k] - q[k]) <= TOL for k in range(3))
            same += ok
            cls = "%d,%d,%d" % p
            by_class.setdefault(cls, [0, 0])
            by_class[cls][0] += 1
            by_class[cls][1] += ok
    rows = sorted(by_class.items(), key=lambda kv: -kv[1][0])[:8]
    return {"pixels": PANE * PANE, "within_tol": same, "share": round(same / (PANE * PANE), 4),
            "tol": TOL, "by_predicted_colour": [{"rgb": k, "predicted": v[0], "matching": v[1]} for k, v in rows]}


def colour_histogram(frame_rgb: List[List[Tuple[int, int, int]]]) -> Dict[str, int]:
    h: Dict[str, int] = {}
    for row in frame_rgb:
        for v in row:
            h["%d,%d,%d" % v] = h.get("%d,%d,%d" % v, 0) + 1
    return dict(sorted(h.items(), key=lambda kv: -kv[1])[:8])


# ----------------------------------------------------------------- output

def write_png(path: Path, rows: List[List[Tuple[int, int, int]]], scale: int = 3) -> None:
    rgb_rows = []
    for row in rows:
        line = bytearray()
        for v in row:
            line += bytes(v) * scale
        for _ in range(scale):
            rgb_rows.append(bytes(line))
    data = gva._png(PANE * scale, PANE * scale, rgb_rows)
    path.write_bytes(data)


def _check_out(out: Path, install: Optional[Path]) -> Path:
    out = out.resolve()
    if "data" not in [p.lower() for p in out.parts]:
        raise Refusal("--out must be inside a data folder (git-ignored): %s" % out)
    if install is not None:
        ins = install.resolve()
        if out == ins or ins in out.parents:
            raise Refusal("--out may not be inside the PoR install")
    out.mkdir(parents=True, exist_ok=True)
    return out


def _cells(text: str) -> List[Tuple[int, int]]:
    cells = []
    for part in text.split(";"):
        a, b = part.split(",")
        cells.append((int(a), int(b)))
    return cells


def run(args: argparse.Namespace) -> Dict[str, Any]:
    install = Path(args.install)
    out = _check_out(Path(args.out), install)
    manifest = load_manifest(Path(args.manifest))
    inv = nibble_to_por_slot(manifest["binding"])
    module = load_module(Path(args.module))
    por = load_por(install)
    rep: Dict[str, Any] = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
                           "tool": TOOL, "playable": PLAYABLE, "labels": ["MEAS", "ASSUME", "UNKNOWN"],
                           "manifest": {"art_sets": manifest["art_sets"], "identity_binding": all(
                               k == v for k, v in manifest["binding"].items()),
                               "door_bindings": manifest["door_bindings"]}}
    rep["whole_map"] = module_vs_por(module, por, binding=manifest["binding"])
    rep["shared_edge_mismatches"] = neighbour_consistency(module)
    rep["shared_edge_mismatch_count"] = len(rep["shared_edge_mismatches"])
    cells = list(args.cells) if args.cells else list(DEFAULT_EDGE_CELLS)
    rep["edges"] = edge_rows(cells, module, por, inv, manifest["art_sets"], binding=manifest["binding"])

    art_sets = manifest["art_sets"]
    tlb_sets = load_sets(Path(args.tlb), art_sets)
    backdrop = backdrop_rgb(Path(args.back), args.backdrop_id)
    # frames hold EGA indices (DOS byte - 32); key the wall palette the same way
    rgb_of_wall: Dict[int, Tuple[int, int, int]] = {}
    for sid in art_sets:
        for byte, rgb in set_palette_rgb(tlb_sets[sid]).items():
            rgb_of_wall.setdefault(byte - BAND_BASE, rgb)
    rep["views"] = []
    survey = Path(args.survey)
    por_cap = dict(args.por_capture or [])
    dos_cap = dict(args.dos_capture or [])
    por_rgb_of: Dict[str, List[List[Tuple[int, int, int]]]] = {}
    for letter, path in por_cap.items():
        idx_frame, _stats = sample_capture(Path(path))
        por_rgb_of[letter] = [[EGA[v] if v is not None else (255, 0, 255) for v in row] for row in idx_frame]
    box_state: Dict[str, Any] = {"box": None, "score": None, "fitted_on": None}
    views = args.views or [((14, 4), "S"), ((14, 4), "W")]
    for (vx, vy), letter in views:
        f = {v: k for k, v in FACING_NAME.items()}[letter]
        entry: Dict[str, Any] = {"x": vx, "y": vy, "facing": letter}
        calls_p = gpr.scene_calls(_slot_dict(por), vx, vy, f)
        calls_m = gpr.scene_calls(_slot_dict(module), vx, vy, f)     # module nibbles: what the engine folds
        entry["walk_calls_equal"] = calls_p == calls_as_por_slots(calls_m, inv)   # same walk, PoR labels
        entry["calls"] = calls_table(calls_m, art_sets)
        rend = por_render(survey, install, (vx, vy, f))
        entry["por_render"] = {"survey_block": rend["survey_block"], "learned_rows": rend["learned_rows"]}
        if letter in por_cap:
            cap, stats = sample_capture(Path(por_cap[letter]))
            entry["por_capture_stats"] = stats
            entry["por_render_vs_capture"] = diff_pane(rend["frame"], cap)
        variants = (("as_built", "stored", False),          # engine + stored TLB bearings, far caps on
                    ("as_built_no_far_caps", "stored", True),
                    ("fixed_bottom_aligned", "bottom", False))
        preds = {}
        for tag, placement, drop in variants:
            pred = predict_walls(calls_m, art_sets, tlb_sets, placement=placement, drop_far_caps=drop)
            preds[tag] = (pred, compose(backdrop, pred["frame"], rgb_of_wall))
        if letter in dos_cap and box_state["box"] is None:
            # fit the pane box on the first DOS capture (as-built prediction), in sample; ASSUME otherwise
            if args.calibrate_box:
                box_state["box"], box_state["score"] = calibrate_box(
                    preds["as_built"][1], Path(dos_cap[letter]), PANE_BOX_DOS)
                box_state["fitted_on"] = "%s %d,%d" % (letter, vx, vy)
            else:
                box_state["box"] = PANE_BOX_DOS
        box = box_state["box"] or PANE_BOX_DOS
        cap_rgb = sample_dos(Path(dos_cap[letter]), box) if letter in dos_cap else None
        for tag, placement, drop in variants:
            pred, rgb_pred = preds[tag]
            key = "dos_%s" % tag
            entry[key] = {"placement": placement, "far_caps": not drop, "written_px": pred["written"],
                          "visible_by_last_writer": _last_writer_counts(pred),
                          "colours": colour_histogram(rgb_pred)}
            if cap_rgb is not None:
                entry[key]["match_vs_dos_capture"] = match_dos(rgb_pred, cap_rgb)
            if letter in por_cap:
                entry[key]["match_vs_por_capture"] = match_dos(rgb_pred, por_rgb_of[letter])
            if tag in ("as_built", "fixed_bottom_aligned"):
                write_png(out / ("dos-%s-%d-%d-%s.png" % (tag, vx, vy, letter)), rgb_pred)
        if cap_rgb is not None:
            entry["dos_capture_colours"] = colour_histogram(cap_rgb)
            entry["dos_capture_box"] = list(box)
            write_png(out / ("dos-capture-%d-%d-%s.png" % (vx, vy, letter)), cap_rgb)
        rep["views"].append(entry)
    rep["dos_pane_box"] = {"box_x0_y0_x1_y1": list(box_state["box"] or PANE_BOX_DOS),
                           "label": "fitted in sample on one capture (ASSUME)" if args.calibrate_box
                           and box_state["fitted_on"] else "default (ASSUME, from gfx-a2-dos-check.md)",
                           "fitted_on": box_state["fitted_on"], "agreement_px": box_state["score"]}
    if args.json:
        Path(args.json).write_text(json.dumps(rep, indent=1, sort_keys=True), encoding="utf-8")
    return rep


def _slot_dict(cells: Dict[Tuple[int, int], Dict[str, Any]]) -> Dict[Tuple[int, int], Dict[str, int]]:
    """Walker input: {(x, y): {N/E/S/W: wall slot}} from either the module map or the PoR map."""
    out = {}
    for key, edges in cells.items():
        out[key] = {k: (v[0] if isinstance(v, tuple) else v) for k, v in edges.items()}
    return out


def _last_writer_counts(pred: Dict[str, Any]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for row in pred["last"]:
        for tag in row:
            if tag is None:
                continue
            kind = tag.split(" set")[0]
            counts[kind] = counts.get(kind, 0) + 1
    return counts


def render_md(rep: Dict[str, Any]) -> str:
    lines = ["# gfx_a2b_view_diff report (MEAS / ASSUME / UNKNOWN)", ""]
    lines.append("Manifest art_sets %s; identity binding %s; door_bindings %s."
                 % (rep["manifest"]["art_sets"], rep["manifest"]["identity_binding"],
                    rep["manifest"]["door_bindings"]))
    wm = rep["whole_map"]
    lines.append("MEAS whole map: %d edges, %d slot differences between module and PoR, %d module bytes "
                 "differ from the slice rule; shared-edge nibble mismatches (cell E/S vs neighbour W/N) %d."
                 % (wm["edges"], wm["slot_differs"], wm["byte_differs_from_slice_rule"],
                    rep["shared_edge_mismatch_count"]))
    lines.append("")
    lines.append("## 1. Edges (MEAS)")
    lines.append("| cell | edge | byte | pass | nibble | group | facet | set | PoR slot/door | rule | slice byte ok | bound slot |")
    lines.append("|---|---|---|---:|---:|---:|---:|---:|---|---|---|---:|")
    for e in rep["edges"]:
        lines.append("| (%d,%d) | %s | %s | %d | %d | %s | %s | %s | %d/%d | %s | %s | %s |" % (
            e["cell"][0], e["cell"][1], e["edge"], e["byte"], e["passability"], e["nibble"],
            e["group"], e["facet"], e["set_id"], e["por_slot"], e["por_door"], e["por_rule"],
            e["byte_matches_slice_rule"], e["bound_por_slot"]))
    for v in rep["views"]:
        lines.append("")
        lines.append("## 2. View (%d,%d) facing %s" % (v["x"], v["y"], v["facing"]))
        lines.append("MEAS walk calls equal (PoR data vs module data): %s; %d calls." % (
            v["walk_calls_equal"], len(v["calls"])))
        lines.append("| call | run | depth | slot | group | facet | set | row | col | DOS pieces (role, set, facet, idx) |")
        lines.append("|---:|---|---:|---:|---:|---:|---:|---:|---:|---|")
        for c in v["calls"]:
            pcs = "; ".join("%s s%d f%d i%d" % (p["role"], p["set_id"], p["facet"], p["idx"]) for p in c["dos_pieces"])
            lines.append("| %d | %s | %d | %d | %s | %s | %s | %d | %d | %s |" % (
                c["call"], c["run"], c["depth"], c["slot"], c["group"], c["facet"], c["set_id"],
                c["row"], c["col"], pcs or "-"))
        if "por_render_vs_capture" in v:
            d = v["por_render_vs_capture"]
            lines.append("")
            lines.append("MEAS PoR render vs capture: %d of %d pixels differ (whole pane, ceiling and floor "
                         "included); capture stats %s." % (d["differ"], d["pixels"], v["por_capture_stats"]))
        for tag in ("dos_as_built", "dos_as_built_no_far_caps", "dos_fixed_bottom_aligned"):
            if tag not in v:
                continue
            d = v[tag]
            line = "%s (placement %s, far caps %s): px written by role %s; visible by last writer %s" % (
                tag, d["placement"], d["far_caps"], d["written_px"], d["visible_by_last_writer"])
            if "match_vs_dos_capture" in d:
                m = d["match_vs_dos_capture"]
                line += "; screenshot match (within %d per channel): %d of %d = %.1f%%" % (
                    TOL, m["within_tol"], m["pixels"], 100.0 * m["share"])
            if "match_vs_por_capture" in d:
                m = d["match_vs_por_capture"]
                line += "; PoR capture match: %d of %d = %.1f%%" % (
                    m["within_tol"], m["pixels"], 100.0 * m["share"])
            lines.append("MEAS " + line + ".")
        if "dos_capture_box" in v:
            lines.append("ASSUME DOS pane box used for the screenshot: %s (%s)." % (
                v["dos_capture_box"], rep["dos_pane_box"]["label"]))
    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", default=os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"),
                    help="Pool of Radiance install folder (read only)")
    ap.add_argument("--module", type=Path, required=True, help="module GEO (e.g. PORSLICE.DSN/GEO010.DAT)")
    ap.add_argument("--manifest", type=Path, required=True, help="A1 manifest (wall_bindings, art_sets)")
    ap.add_argument("--survey", type=Path, required=True, help="survey folder with explore.json and views.jsonl")
    ap.add_argument("--tlb", type=Path, required=True, help="DOS wall TLB holding the art sets")
    ap.add_argument("--back", type=Path, required=True, help="DOS BACK.TLB holding the backdrop pictures")
    ap.add_argument("--backdrop-id", type=int, default=8, help="backdrop picture id (default 8)")
    ap.add_argument("--out", required=True, help="output folder (must contain a data folder in its path)")
    ap.add_argument("--json", default=None, help="JSON report path")
    ap.add_argument("--cells", type=_cells, default=None,
                    help="edge cells as 'a,b;a,b' (display a=row, b=col); default the 5-cell set")
    ap.add_argument("--view", dest="views", action="append", type=_view, default=None,
                    help="view as 'a,b:S' (repeatable); default 14,4:S and 14,4:W")
    ap.add_argument("--por-capture", action="append", type=_kv, default=None, help="S=path or W=path")
    ap.add_argument("--dos-capture", action="append", type=_kv, default=None, help="S=path or W=path")
    ap.add_argument("--no-calibrate-box", dest="calibrate_box", action="store_false",
                    help="use the default DOS pane box instead of fitting it on the first DOS capture")
    ap.add_argument("--print-md", action="store_true", help="print the Markdown report to stdout")
    return ap


def _kv(text: str) -> Tuple[str, str]:
    k, _, v = text.partition("=")
    if k not in FACING_NAME.values() or not v:
        raise argparse.ArgumentTypeError("expected S=path or W=path, got %r" % text)
    return k, v


def _view(text: str) -> Tuple[Tuple[int, int], str]:
    pos, _, letter = text.partition(":")
    a, b = pos.split(",")
    if letter not in FACING_NAME.values():
        raise argparse.ArgumentTypeError("facing must be N, E, S or W")
    return ((int(a), int(b)), letter)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    try:
        rep = run(args)
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    md = render_md(rep)
    if args.print_md:
        print(md)
    else:
        print("%d views, %d edges reported; report written under %s" % (
            len(rep["views"]), len(rep["edges"]), args.out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
