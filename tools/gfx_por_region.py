#!/usr/bin/env python3
"""Status: RENDER AID, hypothesis-based. Binds no wall slot and no art; playable: false.

Renders ISOLATED Pool of Radiance wall pieces: one 88x88 frame per (wall slot-slice, depth/run),
so each FRUA piece can later be cut from a render that holds nothing else. Built on the view
renderer's own placement code; nothing is re-derived here:

  * tools/por_view_predict.py: the walk (draw_far, draw_mid, draw_near), the piece placement
    (draw_3d_8x8_titles), the run tables (IDX_OFFSET, COLUMN_BASE, ROW_BASE, ROW_COUNT,
    COL_COUNT, PIECE_NAME), the relocation (relocate) and the three-pass ctx (_Ctx).
  * tools/por_render_view.py: the 8X8D bank routing (id_tiles, hypothesis H2), the transparent key
    (KEY = 0xD, H3), the learned background rows (learn_background, H4), load_inputs and the PNG
    writer (encode_png).
  * tools/por_pic_decode.py: EGA_STANDARD_PALETTE for the PNG colours.

Terms
  wall slot   GEO wall slot 1..15. Slot S selects WALLDEF set (S-1)//5 + 1 and slice (S-1)%5
              (pp.draw_3d_8x8_titles). The CLI --slot takes S; render_slice takes (set_slot,
              slice_no) and computes S = 5*(set_slot-1) + slice_no + 1.
  run         one of the ten walk pieces, 0..9 = A..J (pp.PIECE_NAME). A run is a rectangle of
              table entries (ROW_COUNT x COL_COUNT, table index from IDX_OFFSET, or the piece-9
              start for J). Depth band: A-C far, D-F mid, G-I near, J far cap.

The isolation (the synthetic scene)
  The walk is unchanged. A synthetic scene is a cell map (GEO walls) fed to the walk. The default is
  UNIFORM: every wall of every cell is slot S, so the walk calls every run with slot S. render_slice
  then keeps only the draws whose (slot, run) equal the requested ones and paints them over an
  empty (None) background. A real captured neighbourhood can be passed as geo= instead.

Pixel values in a slice
  None  nothing drawn (background, not the transparent key)
  0..15 an opaque EGA index painted by the tile
  13    the transparent key (0xD) on a cell where no opaque pixel was painted by this slice

Composition
  compose() puts layers over a background. Per cell, layers are applied in the order of the
  last call that painted that cell in each layer. This matches the walk when a layer's calls
  on one cell are contiguous; tests/verification report the diff where it does not.

Usage
  python tools/gfx_por_region.py --install DIR --area N --block B --record R --slot S --out DIR
      [--offmap wrap|open] [--piece9-start 154|1]
  Writes run_A.png .. run_J.png (x4 scale, 13 drawn magenta, undrawn grey) and runs.json under
  DIR. DIR must be new or empty, must be under a folder named data, and must not be inside the
  install. The install is read only.

NOT CLAIMED: that a slice is the piece FRUA draws, or that the bank/WALLDEF routing holds beyond the
captures that the renderer reproduces. Nothing here binds a wall slot, a passability rule or art.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import por_map as pm
import por_pic_decode as ppd
import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_predict as pp

SCHEMA = "openua.gfx-por-region"
SCHEMA_VERSION = 1
STATUS = "render-aid-hypothesis"
TOOL = "tools/gfx_por_region.py"
VIEW = prv.VIEW                       # 88
CELL = prv.CELL                       # 8
CELLS = prv.CELLS                     # 11
PIXELS = prv.PIXELS                   # 64
KEY = prv.KEY                         # 13, transparent key (H3)
SLOTS_PER_SET = 5
SETS = (1, 2, 3)
RUNS = tuple(range(10))
WALLDEF_RECORD = pp.WALLDEF_RECORD    # 780 = 5 slices x 156 columns
UNDRAWN_RGB = (48, 48, 48)
KEY_RGB = (255, 0, 255)
PNG_SCALE = 4
DEFAULT_X, DEFAULT_Y, DEFAULT_FACING = 8, 8, 0
RUN_LETTERS = "ABCDEFGHIJ"
EGA_RGB = tuple(ppd.EGA_STANDARD_PALETTE)


class Refusal(Exception):
    """A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Slot and run arithmetic (reuses por_view_predict's own rules)
# ---------------------------------------------------------------------------

def slot_of(set_slot: int, slice_no: int) -> int:
    """GEO wall slot for WALLDEF set `set_slot` (1..3) and slice `slice_no` (0..4)."""
    if isinstance(set_slot, bool) or not isinstance(set_slot, int) or set_slot not in SETS:
        raise Refusal(f"set_slot must be 1, 2 or 3, not {set_slot!r}")
    if isinstance(slice_no, bool) or not isinstance(slice_no, int) or not 0 <= slice_no < SLOTS_PER_SET:
        raise Refusal(f"slice_no must be 0..4, not {slice_no!r}")
    slot = SLOTS_PER_SET * (set_slot - 1) + slice_no + 1
    assert (slot - 1) // SLOTS_PER_SET == set_slot - 1 and (slot - 1) % SLOTS_PER_SET == slice_no
    return slot


def check_run(depth_run: int) -> int:
    if isinstance(depth_run, bool) or not isinstance(depth_run, int) or depth_run not in RUNS:
        raise Refusal(f"depth_run must be 0..9 (runs A..J), not {depth_run!r}")
    return depth_run


def run_table_start(run: int, piece9_start: int) -> int:
    """Table index (within the slice's 156 columns) where the run's first entry is read."""
    return piece9_start if run == pp.PIECE_J else pp.IDX_OFFSET[run]


def run_rectangles(piece9_start: int = pp.PIECE9_START_TABLE) -> List[Dict[str, Any]]:
    """The ten run rectangles from the renderer's own tables (por_view_predict COLUMN_BASE/ROW_BASE,
    ROW_COUNT/COL_COUNT, IDX_OFFSET; piece J's start is piece9_start)."""
    out = []
    for p in RUNS:
        out.append({
            "run": RUN_LETTERS[p],
            "name": pp.PIECE_NAME[p],
            "row_base": pp.ROW_BASE[p],
            "col_base": pp.COLUMN_BASE[p],
            "rows": pp.ROW_COUNT[p],
            "cols": pp.COL_COUNT[p],
            "table_start": run_table_start(p, piece9_start),
            "table_entries": pp.ROW_COUNT[p] * pp.COL_COUNT[p],
        })
    return out


# ---------------------------------------------------------------------------
# Scene: the walk's calls (reuses pp.draw_far / draw_mid / draw_near)
# ---------------------------------------------------------------------------

class _CallRecorder(pp._Ctx):
    """pp._Ctx whose piece() records each call instead of drawing it. The walk and wall reads are the
    renderer's own; only the sink differs."""

    def __init__(self, geo, offmap: str, piece9_start: int) -> None:
        super().__init__(geo, offmap, None, piece9_start)
        self.calls: List[Tuple[int, int, int, int]] = []

    def piece(self, piece: int, slot: int, row: int, col: int) -> None:
        self.calls.append((piece, slot, row, col))


def scene_calls(geo, x: int, y: int, facing: int, offmap: str = prv.OFFMAP,
                piece9_start: int = prv.PIECE9) -> List[Tuple[int, int, int, int]]:
    """Every draw call (piece, slot, row, col) the walk makes, in walk order (the same walk as
    por_view_predict.predict_ids: Far, then Mid, then Near, stepping back one cell between passes)."""
    if facing not in pp.FACINGS:
        raise Refusal(f"facing must be 0, 2, 4 or 6, not {facing!r}")
    ctx = _CallRecorder(geo, offmap, piece9_start)
    left, right, behind = pp.left_of(facing), pp.right_of(facing), pp.behind_of(facing)
    dx = x + 2 * pp.XD[facing]
    dy = y + 2 * pp.YD[facing]
    for step in (2, 1, 0):
        if step == 2:
            pp.draw_far(ctx, facing, left, right, dx, dy)
        elif step == 1:
            pp.draw_mid(ctx, facing, left, right, dx, dy)
        else:
            pp.draw_near(ctx, facing, left, right, dx, dy)
        dx += pp.XD[behind]
        dy += pp.YD[behind]
    return ctx.calls


def uniform_geo(slot: int) -> Dict[Tuple[int, int], Dict[str, int]]:
    """A 16x16 GEO map whose every wall is `slot`. The walk then calls every run with that slot."""
    if not 1 <= slot <= 15:
        raise Refusal(f"wall slot must be 1..15, not {slot!r}")
    return {(gx, gy): {"N": slot, "E": slot, "S": slot, "W": slot}
            for gy in range(pp.GEO_W) for gx in range(pp.GEO_W)}


class _ReadLog(dict):
    """A GEO map that records which cells the walk reads (the adapter for a minimal synthetic map)."""

    def __init__(self, src) -> None:
        super().__init__(src)
        self.reads: set = set()

    def __getitem__(self, key):
        self.reads.add(key)
        return dict.__getitem__(self, key)


def minimal_geo(geo, x: int, y: int, facing: int, offmap: str = prv.OFFMAP,
                piece9_start: int = prv.PIECE9) -> Dict[Tuple[int, int], Dict[str, int]]:
    """The smallest sparse GEO map that gives the same walk as `geo` at (x, y, facing): only the cells the
    walk reads. The walk never reads another cell, so the calls (and the render) are identical."""
    log = _ReadLog(geo)
    scene_calls(log, x, y, facing, offmap, piece9_start)
    return {k: dict(geo[k]) for k in sorted(log.reads)}


# ---------------------------------------------------------------------------
# Cell draws and painting (reuses pp.draw_3d_8x8_titles and the renderer's H2/H3 rules)
# ---------------------------------------------------------------------------

Draw = Tuple[int, int, int, int]   # (tile id, call index, piece, slot)


def cell_draws(calls: Sequence[Tuple[int, int, int, int]], tables: Sequence[Sequence[int]],
               piece9_start: int = prv.PIECE9, keep: Optional[Callable[[int, int], bool]] = None
               ) -> List[List[List[Draw]]]:
    """Per cell, the ordered list of (tile id, call index, piece, slot) written by the calls.

    Placement is pp.draw_3d_8x8_titles itself, one call at a time into a scratch grid. `keep(piece, slot)`
    selects calls (default: all). Call indices are the walk's, so filtered sequences keep global order."""
    seq: List[List[List[Draw]]] = [[[] for _ in range(CELLS)] for _ in range(CELLS)]
    for idx, (piece, slot, row, col) in enumerate(calls):
        if keep is not None and not keep(piece, slot):
            continue
        scratch = [[0] * CELLS for _ in range(CELLS)]
        pp.draw_3d_8x8_titles(scratch, tables, piece, slot, row, col, piece9_start)
        for r in range(CELLS):
            for c in range(CELLS):
                if scratch[r][c] > 0:
                    seq[r][c].append((scratch[r][c], idx, piece, slot))
    return seq


def paint(seq: List[List[List[Draw]]], banks: Dict[int, List[int]],
          background: Optional[Sequence[Sequence[int]]] = None
          ) -> Tuple[List[List[Optional[int]]], List[List[Optional[int]]]]:
    """Paint the cell draws into an 88x88 frame. Returns (frame, cell_last).

    background None: an empty layer. Undrawn pixels stay None; a key pixel with nothing under it is KEY.
    background rows (11 x 64 EGA indices): the renderer's H4 background; a key pixel keeps it (H3).
    An opaque pixel replaces the one under it (H1). A draw whose tile is missing is skipped (H2 gap).
    cell_last[r][c] is the index of the last resolved call that painted cell (r, c), or None."""
    frame: List[List[Optional[int]]] = [[None] * VIEW for _ in range(VIEW)]
    cell_last: List[List[Optional[int]]] = [[None] * CELLS for _ in range(CELLS)]
    for cy in range(CELLS):
        for cx in range(CELLS):
            px: List[Optional[int]] = list(background[cy]) if background is not None else [None] * PIXELS
            last: Optional[int] = None
            for tile, idx, _piece, _slot in seq[cy][cx]:
                tp = banks.get(tile)
                if tp is None:
                    continue
                last = idx
                for i in range(PIXELS):
                    if tp[i] != KEY:
                        px[i] = tp[i]
                    elif px[i] is None:
                        px[i] = KEY
            cell_last[cy][cx] = last
            for r in range(CELL):
                for c in range(CELL):
                    frame[cy * CELL + r][cx * CELL + c] = px[r * CELL + c]
    return frame, cell_last


def scene_frame(geo, x: int, y: int, facing: int, tables, banks, background,
                offmap: str = prv.OFFMAP, piece9_start: int = prv.PIECE9):
    """The whole scene (every slot, every run) painted in walk order. Same rules as prv.render_view_detail."""
    calls = scene_calls(geo, x, y, facing, offmap, piece9_start)
    frame, _ = paint(cell_draws(calls, tables, piece9_start), banks, background)
    return frame


def scene_layers(geo, x: int, y: int, facing: int, tables, banks,
                 offmap: str = prv.OFFMAP, piece9_start: int = prv.PIECE9
                 ) -> Dict[Tuple[int, int], Tuple[List[List[Optional[int]]], List[List[Optional[int]]]]]:
    """One isolated layer per (slot, run) the scene's walk calls, keyed (slot, run). Layers are painted on
    an empty background; compose() puts them back together."""
    calls = scene_calls(geo, x, y, facing, offmap, piece9_start)
    layers = {}
    for pair in sorted({(p, s) for p, s, _r, _c in calls}, key=lambda ps: (ps[1], ps[0])):
        piece, slot = pair
        seq = cell_draws(calls, tables, piece9_start, keep=lambda p, s, a=piece, b=slot: p == a and s == b)
        layers[(slot, piece)] = paint(seq, banks, None)
    return layers


def compose(background: Sequence[Sequence[int]],
            layers: Sequence[Tuple[List[List[Optional[int]]], List[List[Optional[int]]]]]
            ) -> List[List[int]]:
    """Put isolated layers over the background. Per cell, layers that touched the cell are applied in
    the order of their last call on that cell; within a layer the layer's own pixels win. None and KEY
    pixels of a layer leave what is below."""
    out = [[0] * VIEW for _ in range(VIEW)]
    for cy in range(CELLS):
        for cx in range(CELLS):
            touched = sorted(((cl[cy][cx], k) for k, (_fr, cl) in enumerate(layers) if cl[cy][cx] is not None))
            px = list(background[cy])
            for _idx, k in touched:
                fr = layers[k][0]
                for i in range(PIXELS):
                    v = fr[cy * CELL + i // CELL][cx * CELL + i % CELL]
                    if v is not None and v != KEY:
                        px[i] = v
            for r in range(CELL):
                for c in range(CELL):
                    out[cy * CELL + r][cx * CELL + c] = px[r * CELL + c]
    return out


def diff_count(a, b) -> int:
    return sum(1 for ra, rb in zip(a, b) for va, vb in zip(ra, rb) if va != vb)


# ---------------------------------------------------------------------------
# Inputs for one slice (read only)
# ---------------------------------------------------------------------------

def slice_table(install: Path, area: int, walldef_block: int, record: int, set_slot: int
                ) -> Tuple[List[int], Dict[str, Any]]:
    """Relocated 780-entry table of record `record` of WALLDEF{area}.DAX block `walldef_block`, as set
    `set_slot` (pp.relocate). A block with k > 1 records is read under the spill naming hypothesis:
    record i pairs bank block walldef_block*10 + i + 1 (por_view_predict.plan_wallsets)."""
    path = pvg.find_dax(install, f"WALLDEF{area}.DAX")
    raw, meta = pp._read_dax_block(path, walldef_block)
    if not raw or len(raw) % WALLDEF_RECORD:
        raise Refusal(f"WALLDEF{area}.DAX block {walldef_block} is {len(raw)} bytes; not whole "
                      f"{WALLDEF_RECORD}-byte records")
    k = len(raw) // WALLDEF_RECORD
    if not isinstance(record, int) or isinstance(record, bool) or not 0 <= record < k:
        raise Refusal(f"record must be 0..{k - 1} for WALLDEF{area}.DAX block {walldef_block} ({k} records), "
                      f"not {record!r}")
    rec = raw[record * WALLDEF_RECORD:(record + 1) * WALLDEF_RECORD]
    table, wraps = pp.relocate(rec, set_slot)
    bank_block = walldef_block if k == 1 else walldef_block * 10 + record + 1
    info = {"walldef_file": f"WALLDEF{area}.DAX", "walldef_block": walldef_block, "record": record,
            "records_in_block": k, "set": set_slot, "bank_block": bank_block,
            "record_sha256": hashlib.sha256(rec).hexdigest(), "relocation_wraps": wraps,
            "toc_index": meta["toc_index"], "naming": "single-record" if k == 1 else "spill (hypothesis)"}
    return table, info


def slice_inputs(install: Path, area: int, walldef_block: int, record: int, set_slot: int
                 ) -> Tuple[List[List[int]], Dict[int, List[int]], Dict[str, Any]]:
    """(tables, banks, info) for one set. tables has three entries; only set_slot's is filled, and only
    its slots (5 per set) can be drawn. banks: relocated id -> 64 indices (prv.id_tiles, H2)."""
    table, info = slice_table(install, area, walldef_block, record, set_slot)
    own = pp.load_8x8d(pvg.find_dax(install, f"8X8D{area}.DAX"))
    set0 = pp.load_8x8d(pvg.find_dax(install, prv.SET0_ARCHIVE))
    banks, status = prv.id_tiles({set_slot: {"bank_block": info["bank_block"]}}, own, set0)
    tables: List[List[int]] = [[0] * WALLDEF_RECORD for _ in range(pp.LAST_SET)]
    tables[set_slot - 1] = table
    info["bank_status"] = status[str(set_slot)]
    info["bank_file"] = own["file"]
    return tables, banks, info


def render_slice(install: Path, area: int, walldef_block: int, record: int, set_slot: int, slice_no: int,
                 depth_run: int, *, geo=None, x: int = DEFAULT_X, y: int = DEFAULT_Y,
                 facing: int = DEFAULT_FACING, offmap: str = prv.OFFMAP,
                 piece9_start: int = prv.PIECE9) -> List[List[Optional[int]]]:
    """The 88x88 isolated render of one (wall slot-slice, run) of one WALLDEF record.

    Slot = 5*(set_slot-1) + slice_no + 1. The scene is `geo` (a GEO cell map; default UNIFORM, every
    wall is the slot) walked from (x, y, facing). Only the draws of that slot and run are painted, over
    an empty background. Returns 88 rows of 88 values: None (undrawn), 0..15, or 13 (the key)."""
    check_run(depth_run)
    slot = slot_of(set_slot, slice_no)
    tables, banks, _info = slice_inputs(install, area, walldef_block, record, set_slot)
    scene = uniform_geo(slot) if geo is None else geo
    calls = scene_calls(scene, x, y, facing, offmap, piece9_start)
    seq = cell_draws(calls, tables, piece9_start,
                     keep=lambda p, s: p == depth_run and s == slot)
    frame, _ = paint(seq, banks, None)
    return frame


def slice_report(install: Path, area: int, walldef_block: int, record: int, set_slot: int, slice_no: int,
                 *, x: int = DEFAULT_X, y: int = DEFAULT_Y, facing: int = DEFAULT_FACING,
                 offmap: str = prv.OFFMAP, piece9_start: int = prv.PIECE9) -> Dict[str, Any]:
    """All ten runs of one slice, with the run rectangles, the table entries each run reads, the frames and
    the cells each run actually paints on the uniform scene."""
    slot = slot_of(set_slot, slice_no)
    tables, banks, info = slice_inputs(install, area, walldef_block, record, set_slot)
    calls = scene_calls(uniform_geo(slot), x, y, facing, offmap, piece9_start)
    rects = run_rectangles(piece9_start)
    runs = []
    frames: Dict[int, List[List[Optional[int]]]] = {}
    for p in RUNS:
        seq = cell_draws(calls, tables, piece9_start, keep=lambda pc, sl, p_=p: pc == p_ and sl == slot)
        frame, cell_last = paint(seq, banks, None)
        frames[p] = frame
        cells = [(r, c) for r in range(CELLS) for c in range(CELLS) if cell_last[r][c] is not None]
        start = run_table_start(p, piece9_start)
        seg = tables[set_slot - 1][(slice_no * pp.WALL_COLS) + start:
                                   (slice_no * pp.WALL_COLS) + start + rects[p]["table_entries"]]
        opaque = sum(1 for row in frame for v in row if v is not None and v != KEY)
        keyed = sum(1 for row in frame for v in row if v == KEY)
        runs.append({**rects[p], "slot": slot, "relocated_ids": list(seg),
                     "painted_cells": len(cells),
                     "painted_bbox_cells": None if not cells else
                     [min(r for r, _ in cells), min(c for _, c in cells),
                      max(r for r, _ in cells), max(c for _, c in cells)],
                     "opaque_pixels": opaque, "key_pixels": keyed})
    return {"frames": frames, "runs": runs, "info": info, "slot": slot}


# ---------------------------------------------------------------------------
# PNG and CLI
# ---------------------------------------------------------------------------

def frame_png(frame: Sequence[Sequence[Optional[int]]], scale: int = PNG_SCALE) -> bytes:
    rows: List[bytes] = []
    for row in frame:
        line = bytearray()
        for v in row:
            if v is None:
                rgb = UNDRAWN_RGB
            elif v == KEY:
                rgb = KEY_RGB
            else:
                rgb = EGA_RGB[v]
            line += bytes(rgb) * scale
        for _ in range(scale):
            rows.append(bytes(line))
    return prv.encode_png(VIEW * scale, VIEW * scale, rows)


def _check_out(out: Path, install: Path) -> None:
    if "data" not in [p.lower() for p in out.resolve().parts]:
        raise Refusal(f"--out must be under a folder named data, not {out}")
    if prv._is_within(out, install):
        raise Refusal("--out must not be inside the install folder")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Refusal("--out must be a new or empty folder")


def write_slice(install: Path, area: int, block: int, record: int, slot: int, out: Path,
                *, offmap: str = prv.OFFMAP, piece9_start: int = prv.PIECE9) -> Dict[str, Any]:
    if isinstance(slot, bool) or not isinstance(slot, int) or not 1 <= slot <= 15:
        raise Refusal(f"--slot must be a GEO wall slot 1..15, not {slot!r}")
    set_slot = (slot - 1) // SLOTS_PER_SET + 1
    slice_no = (slot - 1) % SLOTS_PER_SET
    _check_out(out, install)
    rep = slice_report(install, area, block, record, set_slot, slice_no, offmap=offmap,
                       piece9_start=piece9_start)
    out.mkdir(parents=True, exist_ok=True)
    for p in RUNS:
        (out / f"run_{RUN_LETTERS[p]}.png").write_bytes(frame_png(rep["frames"][p]))
    doc = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
        "playable": False, "binds_wall_slot": False, "hypothesis": True,
        "statement": "Isolated renders of one wall slot-slice per run, from the view renderer's placement "
                     "code on a uniform synthetic scene. Not a piece cut; not art.",
        "area": area, "walldef_file": rep["info"]["walldef_file"], "walldef_block": block, "record": record,
        "records_in_block": rep["info"]["records_in_block"], "bank_file": rep["info"]["bank_file"],
        "bank_block": rep["info"]["bank_block"], "bank_status": rep["info"]["bank_status"],
        "naming": rep["info"]["naming"], "record_sha256": rep["info"]["record_sha256"],
        "relocation_wraps": rep["info"]["relocation_wraps"],
        "wall_slot": slot, "set": (slot - 1) // SLOTS_PER_SET + 1, "slice": slice_no,
        "scene": {"kind": "uniform", "wall_slot": slot, "party": [DEFAULT_X, DEFAULT_Y],
                  "facing": DEFAULT_FACING, "offmap": offmap, "piece9_start": piece9_start},
        "colours": {"0-15": "EGA standard palette", "13": "transparent key, drawn magenta",
                    "undrawn": "grey (None, nothing drawn)"},
        "runs": rep["runs"],
        "rectangles_source": "tools/por_view_predict.py COLUMN_BASE, ROW_BASE, ROW_COUNT, COL_COUNT, IDX_OFFSET",
    }
    (out / "runs.json").write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                                   newline="\n")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read only")
    ap.add_argument("--area", type=int, required=True, help="game area digit for WALLDEF{n}/8X8D{n}")
    ap.add_argument("--block", type=int, required=True, help="WALLDEF block id")
    ap.add_argument("--record", type=int, default=0, help="record index within the block (default 0)")
    ap.add_argument("--slot", type=int, required=True, help="GEO wall slot 1..15")
    ap.add_argument("--out", type=Path, required=True, help="new or empty folder under data/")
    ap.add_argument("--offmap", choices=pp.OFFMAP_MODES, default=prv.OFFMAP)
    ap.add_argument("--piece9-start", type=int, choices=pp.PIECE9_STARTS, default=prv.PIECE9)
    args = ap.parse_args(argv)
    try:
        doc = write_slice(args.install, args.area, args.block, args.record, args.slot, args.out,
                          offmap=args.offmap, piece9_start=args.piece9_start)
    except (Refusal, pvg.Refusal, pp.Refusal, prv.Refusal, OSError, ValueError, pm.PorMapError) as exc:
        print(f"gfx_por_region: refused: {exc}", file=sys.stderr)
        return 2
    print(f"gfx_por_region: wall slot {args.slot} (set {doc['set']}, slice {doc['slice']}) block {args.block} "
          f"record {args.record}: wrote 10 runs and runs.json; isolated renders, binds no wall slot, playable: false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
