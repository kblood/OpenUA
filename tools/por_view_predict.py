#!/usr/bin/env python3
"""Status: HYPOTHESIS TEST, observation-only. Binds no wall slot; playable: false.

Hypothesis H1 (a hypothesis, labelled as one everywhere in this tool): Pool of
Radiance (DOS) draws its first-person dungeon view with the same renderer as the
older Gold Box engine generation documented, for Curse of the Azure Bonds / CoK,
in the read-only notes GoldBox docs/engine/research/firstperson-wall-walk-cok.md
and firstperson-wall-geometry-cok.md: the Far -> Mid -> Near cell walk, ten wall
pieces laid out in a 5 x 156 WALLDEF table, the .Offset relocation of table ids,
and wallset/slice selection from the GEO wall slot. The walk is transcribed from
those notes (re-expressed, not copied from any source). This tool does NOT assume
that the CoK rules hold for Pool of Radiance. It asks whether they PREDICT the
observed views: for each explored view it predicts the 11x11 grid of relocated
WALLDEF tile ids that the walk leaves in the view, then measures how consistently
each predicted id lines up with one observed 8x8 cell. A poor fit is a finding,
and so is a good fit on one area; neither settles the rule.

Secondary hypothesis H2 (routing): a relocated id v lies in the range of symbol
set s (0x2E..0x73 -> 1, 0x74..0xB9 -> 2, 0xBA..0xFF -> 3, 0x01..0x2D -> 0), its
tile index is v - symbol_set_fix[s], and that index names the 8x8 tile in the
8X8D block paired with set s (set 1 -> 8X8D{area} block wd_set1, and so on).

What it does
  * Reads EXPLORE_DIR/views.jsonl and explore.json with tools/por_view_geo_correlate
    (load_views, load_explore, load_geo_block, find_dax, packed_grid). Every view
    must name one GEO block and the explore sha must match the install's block.
  * Reads three WALLDEF{area}.DAX blocks (one per symbol set; --wd-set1/2/3) from
    the install with tools/por_map (parse_dax, rle_decode). Each must be one
    780-byte record (5 rows x 156 columns, row-major), unless --wd-spill is given
    (see NOTES). The .Offset relocation is applied: a byte >= 0x2D becomes
    (byte + fix[s] - fix[1]) mod 256.
  * For each view and each off-map mode ("wrap" and "open") predicts the 11x11 grid
    of relocated ids the walk leaves in the view. Painter order is Far, then Mid,
    then Near; later draws overwrite earlier ones; an id <= 0 draws nothing; cells
    are clipped to 0..10 x 0..10.
  * Gives each distinct packed 8x8 observed cell a stable id c1, c2, ... (first
    appearance, seq order, row-major). Per predicted id v > 0, tallies the observed
    cell ids and labels v as `function` (one observed id), `mostly` (one id covers
    >= 90%), or `inconsistent`. Reports the predicted-background cells (id 0) and
    the non-uniform observed cells that were predicted background (mispredictions).
  * H2: for ids with a function/mostly verdict, compares the observed packed cell
    with the paired 8X8D tile (index v - fix[s]); for ids below 0x2E, searches
    every 8X8D block of 8X8D1.DAX and 8X8D{area}.DAX for the packed cell and checks
    whether index == v - fix[0] for any hit.

Walk transcription (from the notes; the choices where the notes were ambiguous are
listed under NOTES below and in the report):
  Draw3dWorld: start 2 cells ahead of the party, Far (focus step 2), Mid (step 1),
  Near (step 0), stepping one cell back along dir_behind after each pass.
  Far: front fans left and right of 4 cells each (Col -2 / +2), with the piece-9
  side-cap carry; side walls of 3 cells each (pieces 1 and 2).
  Mid: two 3-cell scans with var_12 -6,-3,0 and 6,3,0 (pieces 3, 4, 5).
  Near: two 2-cell scans with var_12 -7,0 and 7,0 (pieces 6, 7, 8).

Status of the two sides of the comparison
  * Prediction: the transcribed walk over the GEO slots, the WALLDEF tables, and
    the off-map rule. Nothing is read from the observed views to make a prediction.
  * Observation: the 88x88 view at (24,24), cut into 11x11 packed 8x8 cells.
  A prediction is "explained" when a predicted id's observed cell is the single
  most common observed cell for that id (the `explained` fraction).

NOTES (where the notes were ambiguous, and what this tool does)
  * Piece 9 start index. The table in the walk note gives idxOffset[9] = 154; the
    geometry note calls the 11th entry (1) the piece-9 start in one place. This tool
    uses 154 (PIECE9_START_TABLE). --piece9-start 1 selects the other reading
    (PIECE9_START_ALT). Both are reported in the output.
  * Far side-cap look-behind. The walk note's formula reads the wall at
    (y - dy[dir], x - dx[dir]) (the previous cell); its prose says "one step further
    along the fan". The formula is implemented.
  * Off-map wrap. The note's clamp is literal: x > 15 -> 0, x < 0 -> 15 (not modulo).
    Implemented literally. --offmap open returns slot 0 for any off-map read, which
    is the note's "special block" branch; the ECL block id is not known here, so the
    two modes are the two branches.
  * Multi-record WALLDEF blocks (more than 780 bytes) are refused unless --wd-spill
    is given. Then (HYPOTHESIS, not a Pool of Radiance fact) the CoK note
    firstperson-wall-walk-cok.md section 3.2 is followed: a block of k records
    loaded as set s fills sets s..s+k-1, record i going to set s+i. Where the note
    is ambiguous, this tool does the following and says so in the report:
      - every record is relocated with the CALL's set offset (fix[s] - fix[1]),
        as the note's "PARTIAL nuance" states; its section 6.1 suggested a per-set
        offset, which is not used;
      - for k > 1 record i pairs the 8X8D block B*10+i+1 (note line 346), so
        record 0 of block 24 pairs 8X8D5 block 241 and record 1 pairs 242;
      - the note's 0-based record i fills set s+i, so the FIRST record fills the
        called set (record 1 in one-based words).
    Calls are applied in ECL order (sets 1, 2, 3); a later call overwrites any
    earlier write to the same set (the note's Pieces sequence, section 3.3).
  * --wd-setN none leaves symbol set N empty: an all-zero table that draws nothing
    (draw_3d_8x8_titles skips ids <= 0), unless a spill from an earlier call fills it.
  * Duplicated focus-cell draws in Mid and Near are kept (harmless overpaint).

What it does NOT claim
  * A match on this one area does not prove the rule for other areas. Nothing here
    binds a GEO slot to a WALLDEF row, an 8X8D tile, a passability rule or art.
    Observed cells are compared as bytes, never as meaning.

Usage
  python tools/por_view_predict.py EXPLORE_DIR --install DIR [--area 2] \\
      [--wd-set1 2 --wd-set2 4|none --wd-set3 1] [--wd-spill] [--offmap wrap|open] \\
      [--piece9-start 154|1] [--out-json F] [--out-md F]

  --offmap picks the mode named as primary in the printed headline (default wrap).
  BOTH off-map modes are always computed and reported as separate sections.
  --wd-set1/2/3 default to 2, 4, 1: the WALLDEF block ids observed resident for the
  Pool of Radiance area in the live survey. They are inputs to this hypothesis test,
  not facts this tool establishes.

Exit codes: 0 ok; 2 refused (missing or malformed files, mixed GEO blocks, view
sha mismatch, GEO block mismatch, WALLDEF block not one record (unless --wd-spill, then
not a whole number of records or past set 3), bad option, output
inside the install folder). Output is deterministic: sorted keys, no timestamps, no
absolute paths. Stdlib only, plus the tools named above.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_8x8d as p8
import por_map as pm
import por_view_geo_correlate as pvg
import por_view_tiles as pvt

SCHEMA = "openua.por-view-predict"
SCHEMA_VERSION = 1
STATUS = "hypothesis-test-observation-only"
TOOL = "tools/por_view_predict.py"
HYPOTHESIS_H1 = ("H1: Pool of Radiance draws its first-person view with the older Gold Box "
                 "CoK/COAB walk (Far -> Mid -> Near, 10 pieces, 5x156 WALLDEF, .Offset "
                 "relocation, slot -> wallset/slice). Tested here, not assumed.")
HYPOTHESIS_H2 = ("H2 (secondary): a relocated id v routes to symbol set s by range, tile index "
                 "v - SYMBOL_SET_FIX[s], in the 8X8D block paired with set s.")
STATEMENT = ("Hypothesis test, observation-only. A match on this one area does not prove "
             "the rule for other areas.")

WALL_ROWS = 5
WALL_COLS = 156
WALLDEF_RECORD = WALL_ROWS * WALL_COLS          # 780 bytes = one record
RELOC_THRESHOLD = 0x2D
SYMBOL_SET_FIX = (0x01, 0x2E, 0x74, 0xBA, 0x100)
SET_RANGE_TOP = (0x2D, 0x73, 0xB9, 0xFF)        # top id of sets 0..3 (set 0 is 0x01..0x2D)
GRID_MAX = 10                                   # draw grid clip: 0..10 both ways
CELLS = 11
GEO_W = 16
OFFMAP_MODES = ("wrap", "open")
FACINGS = (0, 2, 4, 6)
FACE_DIR_NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
XD = (0, 1, 1, 1, 0, -1, -1, -1, 0)             # MapDirectionXDelta (index 0..8)
YD = (-1, -1, 0, 1, 1, 1, 0, -1, 0)             # MapDirectionYDelta

PIECE_COUNT = 10
IDX_OFFSET = (0, 2, 6, 10, 22, 38, 54, 110, 132, 154)
PIECE9_START_TABLE = 154
PIECE9_START_ALT = 1
PIECE9_STARTS = (PIECE9_START_TABLE, PIECE9_START_ALT)
COL_COUNT = (1, 1, 1, 3, 2, 2, 7, 2, 2, 1)
ROW_COUNT = (2, 4, 4, 4, 8, 8, 8, 11, 11, 2)
# Column_A..Column_J and Row_A..Row_J, indexed by piece number 0..9 (A..J).
COLUMN_BASE = (5, 4, 6, 4, 2, 7, 2, 0, 9, 5)
ROW_BASE = (4, 3, 3, 3, 1, 1, 1, 0, 0, 4)
PIECE_NAME = ("A far front", "B far left", "C far right", "D mid front", "E mid left",
              "F mid right", "G near front", "H near left", "I near right", "J far cap")
PIECE_J = 9
SUPPORTED_AREAS = tuple(range(1, 9))
DOMINANCE = 0.9
PRIMARY_DEFAULT = "wrap"
MISPRED_CAP = 20
TABLE_CAP = 60
CANDIDATE_CAP = 6


class Refusal(pvg.Refusal):
    """A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Direction helpers (walk note section 1)
# ---------------------------------------------------------------------------

def left_of(f: int) -> int:
    return (f + 6) % 8


def right_of(f: int) -> int:
    return (f + 2) % 8


def behind_of(f: int) -> int:
    return (f + 4) % 8


def is_valid(x: int, y: int) -> bool:
    """MapCoordIsValid: the raw coordinate lies on the 16x16 map."""
    return 0 <= x < GEO_W and 0 <= y < GEO_W


def _wrap(v: int) -> int:
    """The note's literal clamp-wrap: > 15 -> 0, < 0 -> 15."""
    if v > GEO_W - 1:
        return 0
    if v < 0:
        return GEO_W - 1
    return v


def get_map_wall_type(geo: Dict[Tuple[int, int], Dict[str, int]], direction: int,
                      y: int, x: int, offmap: str) -> int:
    """Wall slot (0..15) on edge `direction` (0/2/4/6) of cell (x, y).

    In-map reads are direct. Off-map: "open" returns 0 (the note's special-block
    branch); "wrap" clamp-wraps each coordinate (the note's getMap_XXX)."""
    if direction not in FACE_DIR_NAME:
        raise ValueError("direction must be 0, 2, 4 or 6, not %r" % (direction,))
    if offmap not in OFFMAP_MODES:
        raise ValueError("offmap must be wrap or open, not %r" % (offmap,))
    if is_valid(x, y):
        sx, sy = x, y
    elif offmap == "open":
        return 0
    else:
        sx, sy = _wrap(x), _wrap(y)
    return geo[(sx, sy)][FACE_DIR_NAME[direction]]


# ---------------------------------------------------------------------------
# Piece drawing (walk note section 2.4 and geometry note section 3)
# ---------------------------------------------------------------------------

def draw_3d_8x8_titles(grid: List[List[int]], wd: Sequence[Sequence[int]], piece: int,
                       slot: int, row_start: int, col_start: int,
                       piece9_start: int = PIECE9_START_TABLE) -> None:
    """Write the piece's rows x cols run of relocated ids into the 11x11 grid.

    wd[wallset] is one flat 780-entry table (row-major, 5 slices x 156 columns).
    slot 0 draws nothing. wallset = (slot-1)//5, slice = (slot-1)%5. The table
    index runs across the whole rectangle (row-major) and advances even for cells
    that clip away. Ids <= 0 draw nothing; a clipped cell is never written."""
    if slot == 0:
        return
    if not 1 <= slot <= 15:
        raise ValueError("wall slot must be 0..15, not %d" % slot)
    wallset, slice_ = (slot - 1) // 5, (slot - 1) % 5
    table = wd[wallset]
    base = slice_ * WALL_COLS
    idx = piece9_start if piece == PIECE_J else IDX_OFFSET[piece]
    for row_y in range(row_start, row_start + ROW_COUNT[piece]):
        for col_x in range(col_start, col_start + COL_COUNT[piece]):
            tile = table[base + idx]
            idx += 1
            if 0 <= row_y <= GRID_MAX and 0 <= col_x <= GRID_MAX and tile > 0:
                grid[row_y][col_x] = tile


class _Ctx:
    """Per-frame state: the GEO slots, off-map mode, wallset tables and the grid."""

    def __init__(self, geo, offmap: str, wd, piece9_start: int) -> None:
        self.geo = geo
        self.offmap = offmap
        self.wd = wd
        self.piece9_start = piece9_start
        self.grid = [[0] * CELLS for _ in range(CELLS)]

    def wall(self, direction: int, y: int, x: int) -> int:
        return get_map_wall_type(self.geo, direction, y, x, self.offmap)

    def piece(self, piece: int, slot: int, row: int, col: int) -> None:
        draw_3d_8x8_titles(self.grid, self.wd, piece, slot, row, col, self.piece9_start)


# ---------------------------------------------------------------------------
# The three passes (walk note section 2.1 - 2.3)
# ---------------------------------------------------------------------------

def _far_front_fan(ctx: _Ctx, facing: int, step: int, reset: int, dx: int, dy: int,
                   col_step: int, cap_shift: int) -> None:
    """One Far front fan: 4 cells stepping `step`, Col += col_step each cell.

    carry = slot of the previous cell's front wall. Piece 9 (the side cap) fires
    when the current cell has a front wall and carry > 0 (before its front), or when
    the current cell has no front wall, carry > 0, and the look-behind side wall on
    `step` is set. Off-map with the `reset` side open clears the carry."""
    tx, ty = dx, dy
    col = 0
    carry = 0
    for _ in range(4):
        v14 = ctx.wall(facing, ty, tx)
        if not is_valid(tx, ty) and ctx.wall(reset, ty, tx) == 0:
            carry = 0
        if v14 != 0:
            if carry > 0:
                ctx.piece(PIECE_J, carry, ROW_BASE[PIECE_J], COLUMN_BASE[PIECE_J] + col + cap_shift)
            carry = v14
            ctx.piece(0, v14, ROW_BASE[0], COLUMN_BASE[0] + col)
        else:
            if carry > 0 and ctx.wall(step, ty - YD[step], tx - XD[step]) != 0:
                ctx.piece(PIECE_J, carry, ROW_BASE[PIECE_J], COLUMN_BASE[PIECE_J] + col + cap_shift)
            carry = 0
        col += col_step
        tx += XD[step]
        ty += YD[step]


def _far_side(ctx: _Ctx, direction: int, piece: int, col_step: int, tail_shift: int,
              dx: int, dy: int) -> None:
    """Far side walls: 3 cells stepping `direction`; the first cell uses Col,
    the others Col + tail_shift."""
    tx, ty = dx, dy
    col = 0
    for n in range(3):
        v15 = ctx.wall(direction, ty, tx)
        if v15 != 0:
            c = COLUMN_BASE[piece] + col + (0 if n == 0 else tail_shift)
            ctx.piece(piece, v15, ROW_BASE[piece], c)
        col += col_step
        tx += XD[direction]
        ty += YD[direction]


def draw_far(ctx: _Ctx, facing: int, left: int, right: int, dx: int, dy: int) -> None:
    _far_front_fan(ctx, facing, left, right, dx, dy, col_step=-2, cap_shift=1)
    _far_front_fan(ctx, facing, right, left, dx, dy, col_step=2, cap_shift=-1)
    _far_side(ctx, left, 1, -2, -1, dx, dy)
    _far_side(ctx, right, 2, 2, 1, dx, dy)


def draw_mid(ctx: _Ctx, facing: int, left: int, right: int, dx: int, dy: int) -> None:
    # L -> R, starting two cells left of the focus, var_12 = -6, -3, 0.
    tx = XD[left] + dx + XD[left]
    ty = YD[left] + dy + YD[left]
    v12 = -6
    for _ in range(3):
        v14 = ctx.wall(facing, ty, tx)
        if v14 != 0:
            ctx.piece(3, v14, ROW_BASE[3], COLUMN_BASE[3] + v12)
        v15 = ctx.wall(left, ty, tx)
        if v15 != 0:
            ctx.piece(4, v15, ROW_BASE[4], COLUMN_BASE[4] + v12)
        v12 += 3
        tx += XD[right]
        ty += YD[right]
    # R -> L, starting two cells right of the focus, var_12 = 6, 3, 0.
    tx = XD[right] + XD[right] + dx
    ty = YD[right] + YD[right] + dy
    v12 = 6
    for _ in range(3):
        v14 = ctx.wall(facing, ty, tx)
        if v14 != 0:
            ctx.piece(3, v14, ROW_BASE[3], COLUMN_BASE[3] + v12)
        v15 = ctx.wall(right, ty, tx)
        if v15 != 0:
            ctx.piece(5, v15, ROW_BASE[5], COLUMN_BASE[5] + v12)
        v12 -= 3
        tx += XD[left]
        ty += YD[left]


def draw_near(ctx: _Ctx, facing: int, left: int, right: int, dx: int, dy: int) -> None:
    # L -> R, starting one cell left of the focus, var_12 = -7, 0.
    tx = XD[left] + dx
    ty = YD[left] + dy
    v12 = -7
    for _ in range(2):
        v14 = ctx.wall(facing, ty, tx)
        if v14 != 0:
            ctx.piece(6, v14, ROW_BASE[6], COLUMN_BASE[6] + v12)
        v15 = ctx.wall(left, ty, tx)
        if v15 != 0:
            ctx.piece(7, v15, ROW_BASE[7], COLUMN_BASE[7] + v12)
        v12 += 7
        tx += XD[right]
        ty += YD[right]
    # R -> L, starting one cell right of the focus, var_12 = 7, 0.
    tx = dx + XD[right]
    ty = dy + YD[right]
    v12 = 7
    for _ in range(2):
        v14 = ctx.wall(facing, ty, tx)
        if v14 != 0:
            ctx.piece(6, v14, ROW_BASE[6], COLUMN_BASE[6] + v12)
        v15 = ctx.wall(right, ty, tx)
        if v15 != 0:
            ctx.piece(8, v15, ROW_BASE[8], COLUMN_BASE[8] + v12)
        v12 -= 7
        tx += XD[left]
        ty += YD[left]


def predict_ids(geo: Dict[Tuple[int, int], Dict[str, int]], x: int, y: int, facing: int,
                offmap: str, *, wd: Sequence[Sequence[int]],
                piece9_start: int = PIECE9_START_TABLE) -> List[List[int]]:
    """Predicted 11x11 grid [row][col] of relocated WALLDEF ids (0 = nothing drawn).

    H1 transcription of Draw3dWorld: start two cells ahead, paint Far, step back one
    cell along dir_behind, paint Mid, step back, paint Near. `wd` is the three
    relocated wallset tables (wd[0] = set 1, wd[1] = set 2, wd[2] = set 3)."""
    if facing not in FACINGS:
        raise ValueError("facing must be 0, 2, 4 or 6, not %r" % (facing,))
    if offmap not in OFFMAP_MODES:
        raise ValueError("offmap must be wrap or open, not %r" % (offmap,))
    if piece9_start not in PIECE9_STARTS:
        raise ValueError("piece9_start must be 154 or 1, not %r" % (piece9_start,))
    ctx = _Ctx(geo, offmap, wd, piece9_start)
    left, right, behind = left_of(facing), right_of(facing), behind_of(facing)
    dx = x + 2 * XD[facing]
    dy = y + 2 * YD[facing]
    for step in (2, 1, 0):
        if step == 2:
            draw_far(ctx, facing, left, right, dx, dy)
        elif step == 1:
            draw_mid(ctx, facing, left, right, dx, dy)
        else:
            draw_near(ctx, facing, left, right, dx, dy)
        dx += XD[behind]
        dy += YD[behind]
    return ctx.grid


# ---------------------------------------------------------------------------
# WALLDEF relocation and symbol-set routing
# ---------------------------------------------------------------------------

def symbol_set_of(v: int) -> int:
    """Set s whose range holds relocated id v (0 for 0x01..0x2D)."""
    if v <= SET_RANGE_TOP[0]:
        return 0
    if v <= SET_RANGE_TOP[1]:
        return 1
    if v <= SET_RANGE_TOP[2]:
        return 2
    return 3


def relocate(raw: bytes, symbol_set: int) -> Tuple[List[int], int]:
    """The .Offset relocation for one record loaded as symbol set `symbol_set`.

    Bytes >= 0x2D become (byte + fix[s] - fix[1]) mod 256; smaller bytes are kept.
    Returns (flat table, number of relocated bytes that wrapped past 255)."""
    off = SYMBOL_SET_FIX[symbol_set] - SYMBOL_SET_FIX[1]
    out: List[int] = []
    wraps = 0
    for b in raw:
        if b >= RELOC_THRESHOLD:
            if b + off > 0xFF:
                wraps += 1
            out.append((b + off) & 0xFF)
        else:
            out.append(b)
    return out, wraps


# ---------------------------------------------------------------------------
# Inputs: WALLDEF and 8X8D archives (read-only)
# ---------------------------------------------------------------------------

def _read_dax_block(path: Path, block_id: int) -> Tuple[bytes, Dict[str, Any]]:
    """Return one decoded block of a DAX archive by its unique block id."""
    try:
        data = path.read_bytes()
        entries, base = pm.parse_dax(data)
    except (OSError, pm.PorMapError) as exc:
        raise Refusal(f"{path.name}: {exc}")
    matches = [e for e in entries if e.block_id == block_id]
    if not matches:
        raise Refusal(f"{path.name} has no block {block_id}")
    if len(matches) > 1:
        raise Refusal(f"{path.name} has {len(matches)} blocks with id {block_id}; ambiguous")
    e = matches[0]
    start = base + e.data_offset
    try:
        raw = pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
    except pm.PorMapError as exc:
        raise Refusal(f"{path.name} block {block_id}: {exc}")
    return raw, {"toc_index": e.index, "raw_size": e.raw_size}


def load_wallset(install: Path, area: int, block_id: int, symbol_set: int) -> Tuple[List[int], Dict[str, Any]]:
    """Relocated 780-entry table for WALLDEF{area}.DAX block `block_id` as set `symbol_set`."""
    path = pvg.find_dax(install, f"WALLDEF{area}.DAX")
    raw, meta = _read_dax_block(path, block_id)
    if len(raw) != WALLDEF_RECORD:
        raise Refusal(f"WALLDEF{area}.DAX block {block_id} is {len(raw)} bytes; this tool takes "
                      f"one {WALLDEF_RECORD}-byte record (multi-record blocks are not handled)")
    table, wraps = relocate(raw, symbol_set)
    return table, {"block": block_id, "set": symbol_set, "raw_sha256": hashlib.sha256(raw).hexdigest(),
                   "relocation_wraps": wraps, "toc_index": meta["toc_index"]}


LEGACY_META_KEYS = ("block", "set", "raw_sha256", "relocation_wraps", "toc_index")
LAST_SET = 3


def load_walldef_records(install: Path, area: int, block_id: int, symbol_set: int,
                         spill: bool) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """The records of WALLDEF{area}.DAX block `block_id` loaded by one call as set `symbol_set`.

    spill off (default): exactly one 780-byte record, else the same refusal load_wallset gives.
    spill on (HYPOTHESIS, CoK note section 3.2): k = len / 780 records (k >= 1); record i
    fills set symbol_set + i. A block that would run past set 3 is refused. Every record
    is relocated with the CALL's set offset (the note's PARTIAL nuance)."""
    path = pvg.find_dax(install, f"WALLDEF{area}.DAX")
    raw, meta = _read_dax_block(path, block_id)
    if not spill:
        if len(raw) != WALLDEF_RECORD:
            raise Refusal(f"WALLDEF{area}.DAX block {block_id} is {len(raw)} bytes; this tool takes "
                          f"one {WALLDEF_RECORD}-byte record (multi-record blocks are not handled)")
        k = 1
    else:
        if not raw or len(raw) % WALLDEF_RECORD:
            raise Refusal(f"WALLDEF{area}.DAX block {block_id} is {len(raw)} bytes; not a whole "
                          f"number of {WALLDEF_RECORD}-byte records")
        k = len(raw) // WALLDEF_RECORD
        if symbol_set + k - 1 > LAST_SET:
            raise Refusal(f"WALLDEF{area}.DAX block {block_id} has {k} records; loaded as set "
                          f"{symbol_set} it would fill sets {symbol_set}..{symbol_set + k - 1}, past "
                          f"set {LAST_SET} (--wd-spill)")
    recs: List[Dict[str, Any]] = []
    for i in range(k):
        rec = raw[i * WALLDEF_RECORD:(i + 1) * WALLDEF_RECORD]
        table, wraps = relocate(rec, symbol_set)
        recs.append({"index": i, "dest_set": symbol_set + i, "table": table,
                     "raw_sha256": hashlib.sha256(rec).hexdigest(), "relocation_wraps": wraps})
    return recs, meta


def plan_wallsets(install: Path, area: int, wd_sets: Dict[int, Optional[int]], spill: bool
                  ) -> Tuple[List[List[int]], Dict[int, Dict[str, Any]], List[Dict[str, Any]]]:
    """Apply the LoadWalldef calls in ECL order (sets 1, 2, 3); a later write overwrites.

    Returns (tables, filled, calls):
      tables[s-1]  the relocated 780-entry table of set s (all zeros when the set is empty);
      filled[s]    the final write to set s: block, set, sha, wraps, toc_index, bank_block
                   (the 8X8D block that pairs with it), and with spill also record, records_in_block,
                   call_set and source ("call" for record 0, "spill" for the rest);
      calls        every call in order with the writes it made (overwritten writes included)."""
    tables: List[List[int]] = [[0] * WALLDEF_RECORD for _ in range(LAST_SET)]
    filled: Dict[int, Dict[str, Any]] = {}
    calls: List[Dict[str, Any]] = []
    for s in range(1, LAST_SET + 1):
        bid = wd_sets[s]
        if bid is None:
            continue
        recs, meta = load_walldef_records(install, area, bid, s, spill)
        k = len(recs)
        writes: List[Dict[str, Any]] = []
        for rec in recs:
            d = rec["dest_set"]
            bank = bid if k == 1 else bid * 10 + rec["index"] + 1
            tables[d - 1] = rec["table"]
            entry: Dict[str, Any] = {"block": bid, "set": d, "raw_sha256": rec["raw_sha256"],
                                     "relocation_wraps": rec["relocation_wraps"],
                                     "toc_index": meta["toc_index"], "bank_block": bank}
            if spill:
                entry.update({"record": rec["index"], "records_in_block": k, "call_set": s,
                              "source": "call" if rec["index"] == 0 else "spill"})
            filled[d] = entry
            writes.append({"dest_set": d, "record": rec["index"], "bank_block": bank,
                           "raw_sha256": rec["raw_sha256"], "relocation_wraps": rec["relocation_wraps"]})
        calls.append({"call_set": s, "block": bid, "records": k, "writes": writes})
    return tables, filled, calls


def _tiles_of_block(raw: bytes) -> Tuple[Optional[List[bytes]], List[str]]:
    """Return the packed 32-byte tiles of one decoded 8X8D block, or the failure reasons."""
    hdr, reasons = p8.check_block(raw)
    if reasons:
        return None, reasons
    count = hdr["item_count"]
    tiles = [raw[p8.HEADER_SIZE + t * p8.TILE_BYTES: p8.HEADER_SIZE + (t + 1) * p8.TILE_BYTES]
             for t in range(count)]
    return tiles, []


def load_8x8d(path: Path) -> Dict[str, Any]:
    """Every block of an 8X8D archive: {block_id: [entry, ...]} with ok/failed status.

    A block that fails the standard-frame check or the RLE decode is kept as a
    failed entry and counted; it never supplies a tile."""
    try:
        data = path.read_bytes()
        entries, base = pm.parse_dax(data)
    except (OSError, pm.PorMapError) as exc:
        raise Refusal(f"{path.name}: {exc}")
    blocks: Dict[int, List[Dict[str, Any]]] = {}
    skipped: Counter = Counter()
    for e in entries:
        comp = data[base + e.data_offset: base + e.data_offset + e.comp_size]
        try:
            raw = pm.rle_decode(comp, e.raw_size)
        except pm.PorMapError:
            rec: Dict[str, Any] = {"toc_index": e.index, "status": "rle-failed", "tiles": None}
        else:
            tiles, reasons = _tiles_of_block(raw)
            if tiles is None:
                rec = {"toc_index": e.index, "status": "invalid:" + ",".join(reasons), "tiles": None}
            else:
                rec = {"toc_index": e.index, "status": "ok", "tiles": tiles}
        if rec["status"] != "ok":
            skipped[rec["status"]] += 1
        blocks.setdefault(e.block_id, []).append(rec)
    return {"file": path.name, "blocks": blocks, "skipped": dict(sorted(skipped.items()))}


def bank_for(archive: Dict[str, Any], block_id: int) -> Tuple[str, Optional[List[bytes]]]:
    """The tiles of the paired block, or a named reason it cannot supply them."""
    recs = archive["blocks"].get(block_id, [])
    if not recs:
        return "bank-missing", None
    if len(recs) > 1:
        return "bank-ambiguous", None
    if recs[0]["status"] != "ok":
        return recs[0]["status"], None
    return "ok", recs[0]["tiles"]


# ---------------------------------------------------------------------------
# Observed cells, id assignment and consistency
# ---------------------------------------------------------------------------

def cell_nonuniform(packed: bytes) -> bool:
    """True when the 8x8 cell holds more than one palette index."""
    nibbles = set()
    for b in packed:
        nibbles.add(b >> 4)
        nibbles.add(b & 15)
    return len(nibbles) > 1


def assign_cell_ids(views: List[Dict[str, Any]]) -> Tuple[Dict[bytes, str], Dict[str, bytes]]:
    """c1, c2, ... by first appearance over views in seq order, cells row-major."""
    cid_of: Dict[bytes, str] = {}
    bytes_of: Dict[str, bytes] = {}
    for v in views:
        for row in v["packed"]:
            for packed in row:
                if packed not in cid_of:
                    cid = "c%d" % (len(cid_of) + 1)
                    cid_of[packed] = cid
                    bytes_of[cid] = packed
    return cid_of, bytes_of


def _cid_num(cid: str) -> int:
    return int(cid[1:])


def verdict_of(counter: Counter) -> Dict[str, Any]:
    """function: one observed id. mostly: the top id covers >= DOMINANCE. else inconsistent."""
    total = sum(counter.values())
    ranked = sorted(counter.items(), key=lambda kv: (-kv[1], _cid_num(kv[0])))
    top_cid, top_count = ranked[0]
    share = top_count / total
    if len(counter) == 1:
        verdict = "function"
    elif share >= DOMINANCE:
        verdict = "mostly"
    else:
        verdict = "inconsistent"
    return {"occurrences": total, "distinct_observed": len(counter), "top_observed": top_cid,
            "top_count": top_count, "top_share": round(share, 4), "verdict": verdict}


def tally_mode(preds: Dict[int, List[List[int]]], views: List[Dict[str, Any]], cid_of: Dict[bytes, str],
               bytes_of: Dict[str, bytes]) -> Dict[str, Any]:
    """Consistency of predicted id -> observed cell over all views for one off-map mode."""
    per_id: Dict[int, Counter] = {}
    background: Counter = Counter()
    mispred: List[List[int]] = []
    drawn = 0
    nonuniform = {cid: cell_nonuniform(b) for cid, b in bytes_of.items()}
    for v in views:
        grid = preds[v["seq"]]
        for cy in range(CELLS):
            for cx in range(CELLS):
                cid = cid_of[v["packed"][cy][cx]]
                pid = grid[cy][cx]
                if pid > 0:
                    per_id.setdefault(pid, Counter())[cid] += 1
                    drawn += 1
                else:
                    background[cid] += 1
                    if nonuniform[cid]:
                        mispred.append([v["seq"], cx, cy])
    explained = 0
    rows = []
    for pid in sorted(per_id, key=lambda p: (-sum(per_id[p].values()), p)):
        c = per_id[pid]
        row = verdict_of(c)
        explained += row["top_count"]
        rows.append({"id": pid, "set": symbol_set_of(pid), **row,
                     "observed": {k: c[k] for k in sorted(c, key=_cid_num)}})
    verdicts = Counter(r["verdict"] for r in rows)
    return {
        "summary": {
            "views": len(views),
            "predicted_drawn_cells": drawn,
            "predicted_background_cells": CELLS * CELLS * len(views) - drawn,
            "explained_cells": explained,
            "explained_fraction": round(explained / drawn, 4) if drawn else None,
            "distinct_predicted_ids": len(rows),
            "verdicts": {k: verdicts.get(k, 0) for k in ("function", "mostly", "inconsistent")},
            "mispredicted_nonuniform_background": len(mispred),
        },
        "ids": rows,
        "background_observed": {k: background[k] for k in sorted(background, key=_cid_num)},
        "mispredictions_first": mispred[:MISPRED_CAP],
    }


# ---------------------------------------------------------------------------
# H2: routing and tile identity
# ---------------------------------------------------------------------------

def run_h2(consistent: List[Dict[str, Any]], bytes_of: Dict[str, bytes], banks: Dict[int, Tuple[str, Optional[List[bytes]]]],
           search: Dict[bytes, List[Tuple[str, int, int]]]) -> Dict[str, Any]:
    """Compare each function/mostly id's observed cell with its routed tile.

    Sets 1..3: the tile at index v - SYMBOL_SET_FIX[s] of the paired bank must equal
    the observed packed cell. Set 0: search every block of the 8X8D archives for the
    packed cell and check whether index == v - SYMBOL_SET_FIX[0]."""
    rows: List[Dict[str, Any]] = []
    for r in consistent:
        v = r["id"]
        obs = bytes_of[r["top_observed"]]
        s = r["set"]
        if s == 0:
            hits = sorted(search.get(obs, []), key=lambda t: (t[0], t[1], t[2]))
            expect = v - SYMBOL_SET_FIX[0]
            rows.append({"id": v, "set": 0, "occurrences": r["occurrences"], "observed": r["top_observed"],
                         "candidates": len(hits),
                         "first_candidates": ["%s/%d/%d" % h for h in hits[:CANDIDATE_CAP]],
                         "expected_index": expect,
                         "hypothesis_hit": any(h[2] == expect for h in hits)})
            continue
        index = v - SYMBOL_SET_FIX[s]
        status, tiles = banks[s]
        if tiles is None:
            result = "unresolved:" + status
        elif not 0 <= index < len(tiles):
            result = "unresolved:index-out-of-range"
        else:
            result = "match" if tiles[index] == obs else "mismatch"
        rows.append({"id": v, "set": s, "occurrences": r["occurrences"], "observed": r["top_observed"],
                     "bank_index": index, "result": result})

    sets: Dict[str, Any] = {}
    for s in (1, 2, 3):
        srows = [r for r in rows if r["set"] == s]
        matches = [r for r in srows if r["result"] == "match"]
        mism = [r for r in srows if r["result"] == "mismatch"]
        unres = Counter(r["result"][len("unresolved:"):] for r in srows
                        if r["result"].startswith("unresolved:"))
        tested = len(matches) + len(mism)
        occ_t = sum(r["occurrences"] for r in matches + mism)
        occ_m = sum(r["occurrences"] for r in matches)
        sets[str(s)] = {"bank_status": banks[s][0], "ids_considered": len(srows), "tested": tested,
                        "matches": len(matches), "mismatches": len(mism),
                        "unresolved": {k: unres[k] for k in sorted(unres)},
                        "hit_rate": round(len(matches) / tested, 4) if tested else None,
                        "occurrence_weighted_hit_rate": round(occ_m / occ_t, 4) if occ_t else None}
    z = [r for r in rows if r["set"] == 0]
    zhit = [r for r in z if r["hypothesis_hit"]]
    sets["0"] = {"ids_considered": len(z), "ids_with_candidates": sum(1 for r in z if r["candidates"]),
                 "tested": len(z), "hypothesis_hits": len(zhit),
                 "hit_rate": round(len(zhit) / len(z), 4) if z else None}
    return {"sets": {k: sets[k] for k in sorted(sets)},
            "rows": rows,
            "mismatches_first": [r for r in rows if r.get("result") == "mismatch"][:MISPRED_CAP]}


# ---------------------------------------------------------------------------
# Whole run
# ---------------------------------------------------------------------------

def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _check_options(area: int, wd_sets: Dict[int, int], offmap: str, piece9: int) -> None:
    if not _is_int(area) or area not in SUPPORTED_AREAS:
        raise Refusal(f"--area must be 1..8, not {area}")
    for s, bid in wd_sets.items():
        if bid is None:                 # 'none': the set is empty (or filled only by a spill)
            continue
        if not _is_int(bid) or not 0 <= bid <= 255:
            raise Refusal(f"--wd-set{s} must be a block id 0..255, not {bid}")
    if offmap not in OFFMAP_MODES:
        raise Refusal(f"--offmap must be wrap or open, not {offmap}")
    if piece9 not in PIECE9_STARTS:
        raise Refusal(f"--piece9-start must be 154 or 1, not {piece9}")


def run(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, Optional[int]], primary: str,
        piece9_start: int = PIECE9_START_TABLE, wd_spill: bool = False) -> Dict[str, Any]:
    """Run the whole analysis and return the report dict (deterministic, nothing written).

    wd_sets[s] is the WALLDEF block for set s, or None for 'none'. wd_spill selects the
    multi-record hypothesis (see the module docstring); with it off the report is the same
    as before this option existed (no wd_spill or wd_calls keys)."""
    _check_options(area, wd_sets, primary, piece9_start)
    explore_path = explore_dir / "explore.json"
    views_path = explore_dir / "views.jsonl"
    for p in (explore_path, views_path):
        if not p.is_file():
            raise Refusal(f"missing file {p.name} in the explore directory")
    info = pvg.load_explore(explore_path)
    views = pvg.load_views(views_path)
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
        raise Refusal(f"GEO block {block} from the install does not match explore.json "
                      f"area.block_sha256")
    geo = {(c["x"], c["y"]): {k: c["edges"][k][0] for k in ("N", "E", "S", "W")} for c in cells}

    wd_tables, filled, calls = plan_wallsets(install, area, wd_sets, wd_spill)
    wd_info: Dict[str, Any] = {}
    for s in (1, 2, 3):
        if s in filled:
            wd_info[str(s)] = {k: v for k, v in filled[s].items() if wd_spill or k in LEGACY_META_KEYS}
        else:
            wd_info[str(s)] = {"block": None, "set": s, "status": "empty"}

    archives = []
    for name in sorted({f"8X8D{area}.DAX", "8X8D1.DAX"}):
        archives.append(load_8x8d(pvg.find_dax(install, name)))
    own = next(a for a in archives if a["file"] == f"8X8D{area}.DAX")
    banks = {s: bank_for(own, filled[s]["bank_block"]) if s in filled else ("empty-set", None)
             for s in (1, 2, 3)}

    search: Dict[bytes, List[Tuple[str, int, int]]] = {}
    for a in archives:
        for bid, recs in a["blocks"].items():
            for rec in recs:
                if rec["status"] != "ok":
                    continue
                for t, tile in enumerate(rec["tiles"]):
                    search.setdefault(tile, []).append((a["file"], bid, t))

    for v in views:
        v["packed"] = pvg.packed_grid(v["raw"])
    cid_of, bytes_of = assign_cell_ids(views)

    modes: Dict[str, Any] = {}
    h2: Dict[str, Any] = {}
    pred_grids: Dict[str, Dict[int, List[List[int]]]] = {}
    for mode in OFFMAP_MODES:
        preds = {v["seq"]: predict_ids(geo, v["x"], v["y"], v["facing"], mode, wd=wd_tables,
                                       piece9_start=piece9_start) for v in views}
        pred_grids[mode] = preds
        tally = tally_mode(preds, views, cid_of, bytes_of)
        modes[mode] = tally
        consistent = [r for r in tally["ids"] if r["verdict"] in ("function", "mostly")]
        h2[mode] = run_h2(consistent, bytes_of, banks, search)

    differ_views = sum(1 for v in views if pred_grids["wrap"][v["seq"]] != pred_grids["open"][v["seq"]])
    differ_cells = sum(1 for v in views for cy in range(CELLS) for cx in range(CELLS)
                       if pred_grids["wrap"][v["seq"]][cy][cx] != pred_grids["open"][v["seq"]][cy][cx])
    ef = {m: modes[m]["summary"]["explained_fraction"] for m in OFFMAP_MODES}
    # compare the exact ratio (explained / drawn), not the 4-place rounded display value
    exact = {m: (modes[m]["summary"]["explained_cells"] / modes[m]["summary"]["predicted_drawn_cells"]
                 if modes[m]["summary"]["predicted_drawn_cells"] else None) for m in OFFMAP_MODES}
    if exact["wrap"] is None or exact["open"] is None or exact["wrap"] == exact["open"]:
        more = "tie"
    else:
        more = max(OFFMAP_MODES, key=lambda m: exact[m])

    search_files = {a["file"]: {"ok_blocks": sum(1 for recs in a["blocks"].values() for r in recs if r["status"] == "ok"),
                                "skipped": a["skipped"]} for a in archives}
    inputs: Dict[str, Any] = {
        "explore_status": info.status,
        "views": len(views),
        "geo_block": block,
        "geo_body_sha256": body_sha,
        "area": area,
        "primary_offmap": primary,
        "piece9_start": piece9_start,
        "wallset_blocks": wd_info,
        "walldef_file": f"WALLDEF{area}.DAX",
        "bank_file": f"8X8D{area}.DAX",
        "bank_blocks": {str(s): {"block": filled[s]["bank_block"] if s in filled else None,
                                 "status": banks[s][0],
                                 "tiles": len(banks[s][1]) if banks[s][1] is not None else None}
                        for s in (1, 2, 3)},
        "search_files": {k: search_files[k] for k in sorted(search_files)},
    }
    notes = [
        "Piece-9 start: table value 154 used unless --piece9-start 1 (doc ambiguity).",
        "Far cap look-behind uses the formula (previous cell), not the prose (next cell).",
        "Off-map wrap is the literal clamp (>15 -> 0, <0 -> 15), not modulo.",
        "Predicted id 0 means nothing drawn; background cells are not a prediction.",
        "H2 ids below 0x2E are searched in every block of both 8X8D archives.",
    ]
    if wd_spill:
        inputs["wd_spill"] = True
        inputs["wd_calls"] = calls
        notes += [
            "WD spill (HYPOTHESIS, CoK note firstperson-wall-walk-cok.md 3.2, not a PoR fact): record i of a "
            "k-record block loaded as set s fills set s+i; all k records relocate by the call's set s offset.",
            "WD spill: record i of a k>1 block pairs 8X8D block B*10+i+1 (note line 346). Calls apply in ECL "
            "order 1, 2, 3; a later write to a set overwrites an earlier one.",
        ]
    if any(v is None for v in wd_sets.values()):
        notes.append("Empty set ('none'): an all-zero table; it draws nothing and overwrites nothing.")
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "hypothesis": True,
        "playable": False,
        "binds_wall_slot": False,
        "hypothesis_statement": HYPOTHESIS_H1,
        "secondary_hypothesis": HYPOTHESIS_H2,
        "statement": STATEMENT,
        "inputs": inputs,
        "cell_ids": {"distinct_cells": len(bytes_of)},
        "modes": {m: modes[m] for m in OFFMAP_MODES},
        "h2": {m: h2[m] for m in OFFMAP_MODES},
        "mode_comparison": {"explained_fraction": ef, "explained_exact": exact, "more_explained": more,
                            "views_where_modes_differ": differ_views,
                            "cells_where_modes_differ": differ_cells},
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Rendering and writing
# ---------------------------------------------------------------------------

def _set_label(s: str, m: Dict[str, Any]) -> str:
    """'set 1 = block 2' as before; empty sets and spilled records name their source."""
    if m.get("block") is None:
        return f"set {s} = empty"
    label = f"set {s} = block {m['block']}"
    if "record" in m:
        label += f" record {m['record'] + 1} of {m['records_in_block']} ({m['source']})"
    return label


def render_markdown(rep: Dict[str, Any]) -> str:
    inp = rep["inputs"]
    lines = [
        "# Pool of Radiance view vs CoK wall-walk prediction (hypothesis test)",
        "",
        f"Status: {rep['status']}. playable: false, binds_wall_slot: false, hypothesis: true.",
        "",
        rep["hypothesis_statement"],
        "",
        rep["secondary_hypothesis"],
        "",
        rep["statement"],
        "",
        f"Views: {inp['views']} on {inp['geo_block']} (area {inp['area']}). "
        f"WALLDEF sets: " + ", ".join(_set_label(s, inp["wallset_blocks"][s]) for s in ("1", "2", "3")) + ".",
        f"Piece-9 start index: {inp['piece9_start']}. Primary off-map mode: {inp['primary_offmap']}.",
        "",
    ]
    if inp.get("wd_spill"):
        lines += ["WALLDEF spill: ON (HYPOTHESIS, CoK note section 3.2). Record i of a k-record block loaded "
                  "as set s fills set s+i. Fills in ECL call order (a later call overwrites):", "",
                  "| call set | block | records | dest set | record (0-based) | bank block | sha256 |",
                  "|---:|---:|---:|---:|---:|---:|---|"]
        for c in inp["wd_calls"]:
            for w in c["writes"]:
                lines.append(f"| {c['call_set']} | {c['block']} | {c['records']} | {w['dest_set']} | "
                             f"{w['record']} | {w['bank_block']} | {w['raw_sha256']} |")
        lines.append("")
    lines += [
        "## Summary",
        "",
        "| Off-map | Views | Predicted drawn | Explained | % explained | function | mostly | inconsistent | Mispredicted non-uniform background |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    order = [inp["primary_offmap"]] + [m for m in OFFMAP_MODES if m != inp["primary_offmap"]]
    for m in order:
        s = rep["modes"][m]["summary"]
        pct = "n/a" if s["explained_fraction"] is None else f"{100 * s['explained_fraction']:.2f}%"
        lines.append(f"| {m} | {s['views']} | {s['predicted_drawn_cells']} | {s['explained_cells']} | {pct} | "
                     f"{s['verdicts']['function']} | {s['verdicts']['mostly']} | {s['verdicts']['inconsistent']} | "
                     f"{s['mispredicted_nonuniform_background']} |")
    mc = rep["mode_comparison"]
    lines += ["", f"More explained: {mc['more_explained']}. Views where the two modes predict differently: "
                  f"{mc['views_where_modes_differ']} (cells: {mc['cells_where_modes_differ']}).", ""]
    for m in order:
        t = rep["modes"][m]
        lines += [f"## Off-map mode: {m}", "", "### Per-id consistency (top %d by occurrences)" % TABLE_CAP, "",
                  "| id | set | occurrences | distinct observed | top observed | top share | verdict |",
                  "|---:|---:|---:|---:|---|---:|---|"]
        for r in t["ids"][:TABLE_CAP]:
            lines.append(f"| 0x{r['id']:02X} | {r['set']} | {r['occurrences']} | {r['distinct_observed']} | "
                         f"{r['top_observed']} | {r['top_share']:.2f} | {r['verdict']} |")
        bg = sorted(t["background_observed"].items(), key=lambda kv: (-kv[1], _cid_num(kv[0])))[:10]
        lines += ["", "Predicted-background cells (id 0), top observed cell ids: "
                  + (", ".join(f"{k} x{n}" for k, n in bg) if bg else "none") + ".", ""]
        lines += ["Mispredictions (non-uniform observed cell, predicted background), first "
                  f"{MISPRED_CAP}: " + (", ".join(f"(seq {s}, cx {x}, cy {y})" for s, x, y in t["mispredictions_first"])
                                        if t["mispredictions_first"] else "none") + ".", ""]
        h = rep["h2"][m]
        lines += [f"### H2 routing ({m})", "",
                  "| set | bank status | ids considered | tested | matches | mismatches | unresolved | hit rate | occurrence-weighted |",
                  "|---:|---|---:|---:|---:|---:|---|---:|---:|"]
        for s in ("1", "2", "3"):
            x = h["sets"][s]
            unres = ", ".join(f"{k} x{n}" for k, n in x["unresolved"].items()) or "none"
            hr = "n/a" if x["hit_rate"] is None else f"{x['hit_rate']:.4f}"
            ow = "n/a" if x["occurrence_weighted_hit_rate"] is None else f"{x['occurrence_weighted_hit_rate']:.4f}"
            lines.append(f"| {s} | {x['bank_status']} | {x['ids_considered']} | {x['tested']} | {x['matches']} | "
                         f"{x['mismatches']} | {unres} | {hr} | {ow} |")
        z = h["sets"]["0"]
        zr = "n/a" if z["hit_rate"] is None else f"{z['hit_rate']:.4f}"
        lines += ["", f"Set 0 (ids 0x01..0x2D, searched in both 8X8D archives): {z['ids_considered']} ids, "
                      f"{z['ids_with_candidates']} with a candidate cell, index == id-1 hit for {z['hypothesis_hits']} "
                      f"(rate {zr}).", ""]
        if h["mismatches_first"]:
            lines += [f"First set 1-3 mismatches: " + ", ".join(
                f"0x{r['id']:02X} (set {r['set']}, observed {r['observed']}, bank index {r['bank_index']})"
                for r in h["mismatches_first"]) + ".", ""]
    lines += ["## Notes", ""] + [f"- {n}" for n in rep["notes"]] + [
        "", STATEMENT, ""]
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


def _wd_set_arg(text: str) -> Optional[int]:
    """A WALLDEF block id, or 'none' for an empty set."""
    if text.strip().lower() == "none":
        return None
    try:
        return int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a block id or 'none', not {text!r}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("explore_dir", type=Path, help="output directory of tools/por_explore.py")
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
    ap.add_argument("--area", type=int, default=2, help="game area digit for WALLDEF{n}/8X8D{n} (default 2)")
    ap.add_argument("--wd-set1", type=_wd_set_arg, default=2, help="WALLDEF block for symbol set 1 (default 2)")
    ap.add_argument("--wd-set2", type=_wd_set_arg, default=4,
                    help="WALLDEF block for symbol set 2 (default 4); 'none' = empty set, or filled only by a spill")
    ap.add_argument("--wd-set3", type=_wd_set_arg, default=1, help="WALLDEF block for symbol set 3 (default 1)")
    ap.add_argument("--wd-spill", action="store_true",
                    help="HYPOTHESIS (CoK note section 3.2): a k-record WALLDEF block loaded as set s fills "
                         "sets s..s+k-1. Default off: multi-record blocks are refused")
    ap.add_argument("--offmap", choices=OFFMAP_MODES, default=PRIMARY_DEFAULT,
                    help="primary off-map mode named in the headline (default wrap); both are always reported")
    ap.add_argument("--piece9-start", type=int, choices=PIECE9_STARTS, default=PIECE9_START_TABLE,
                    help="piece-9 start index: 154 (table, default) or 1 (the other doc reading)")
    ap.add_argument("--out-json", type=Path, default=None, help="JSON report path")
    ap.add_argument("--out-md", type=Path, default=None, help="Markdown report path")
    args = ap.parse_args(argv)
    try:
        for out in (args.out_json, args.out_md):
            if out is not None and _is_within(out, args.install):
                raise Refusal(f"refusing to write {out.name} inside the install folder")
        wd_sets = {1: args.wd_set1, 2: args.wd_set2, 3: args.wd_set3}
        rep = run(args.explore_dir, args.install, args.area, wd_sets, args.offmap, args.piece9_start,
                  wd_spill=args.wd_spill)
        write_outputs(rep, args.out_json, args.out_md)
    except pvg.Refusal as exc:
        print(f"por_view_predict: refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, pvt.PorViewError, pm.PorMapError, ValueError) as exc:
        print(f"por_view_predict: refused: {exc}", file=sys.stderr)
        return 2
    mc = rep["mode_comparison"]["explained_fraction"]
    print(f"por_view_predict: {rep['inputs']['views']} views on {rep['inputs']['geo_block']}; "
          f"explained wrap={mc['wrap']} open={mc['open']} (more: {rep['mode_comparison']['more_explained']}); "
          f"hypothesis test, observation only, binds no wall slot, playable: false")
    if args.out_json is not None:
        print(f"por_view_predict: wrote {args.out_json.name}")
    if args.out_md is not None:
        print(f"por_view_predict: wrote {args.out_md.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
