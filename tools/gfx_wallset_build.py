#!/usr/bin/env python3
"""gfx_wallset_build.py -- A1: one complete FRUA wall-set library from ONE PoR WALLDEF record.

Builds three FRUA wall sets (group 1..3, each 48 items: item 0 palette + pieces 1..47) from the
15 PoR wall slots of ONE WALLDEF record (default: area 2, WALLDEF2.DAX block 1, record 0, the bank
GEO2's start street uses). Identity binding: PoR slot n -> nibble n -> group (n-1)//5 + 1 and facet
(n-1) % 5 (gfx-port-plan, G-ART A1). Each slot cuts the ten depth pieces of its facet from the ten PoR
runs A..J (gfx_por_region.slice_report, uniform scene), at the FRUA piece sizes of a reference set.

Facet rule (boot.c:14752-14796; docs/gfx-frua-piece-geometry.md finding 3, re-derived here):
  near index of facet f at depth d (d = -1..8) = NEAR_BASE[f] + d, NEAR_BASE = (2, 12, 21, 30, 39).
  Facets 2..4 also draw a FAR cap at index d + 2 (= facet 0's pieces 1..10 of the same set).
  Facets 2..4 share their first piece (d = -1) with the previous facet's last piece (20, 29, 38).
  Collision rule used here: the lower facet keeps the shared index. The losing slot's d = -1 piece is
  listed as 'lost' and not written.
Depth -> PoR run: run index = d mod 10 (d = -1 -> J, 0 -> A, ..., 8 -> I).

Pieces are cropped from the PoR run region to the FRUA size (set-specific, default reference set 5):
rows are dropped from the TOP (bottom-aligned, as the facet-0 cutter does) and columns from the RIGHT.
A piece whose height is odd is placed with y-bearing 1 so that its top row lands on the right pixel.
Palette: EGA standard table (the renderer's stand-in, not measured PoR RGB), PoR index v -> byte 32+v,
item 0 first colour 32, count 37 (gfx_glib_writer pads).

Writes ONLY under a folder named data (refused otherwise, and refused inside the PoR install):
  OUT/perid/8x8d1014.ctl, 8x8d1015.ctl, 8x8d1016.ctl   per-id wall overrides for set ids 14, 15, 16
  OUT/lib-14-16.glib        check aid: the three sets as one GLIB-of-GLIBs (not a DOS file)
  OUT/manifest.json         por_to_frua --manifest (wall_bindings identity, art_sets [14,15,16])
  OUT/build.json, coverage.md, coverage.json, colours.json, cut_report.json
  OUT/corridor/slot-NN.png, OUT/corridor-sheet.png, OUT/por-runs-sheet.png
Read-only on the PoR install and on the FRUA reference file.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import os
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
_ROOT = _HERE.parent
sys.path.insert(0, str(_HERE))

import gfx_por_region as gpr  # noqa: E402
import gfx_cut_front as gcf  # noqa: E402
import gfx_view_assemble as gva  # noqa: E402
import gfx_glib_writer as gw  # noqa: E402
import gfx_a0_slot_proof as gas  # noqa: E402  (encode_png)
import wall_extract as we  # noqa: E402

SCHEMA = "openua.gfx-wallset-build"
SCHEMA_VERSION = 1
STATUS = "a1-library-hypothesis"
TOOL = "tools/gfx_wallset_build.py"
PLAYABLE = False

DEFAULT_INSTALL = os.environ.get("OPENUA_POR_INSTALL") or "G:/Games/Pool of Radiance/POOLRAD"
DEFAULT_AREA = 2
DEFAULT_BLOCK = 1
DEFAULT_RECORD = 0
DEFAULT_REF = _ROOT / "data" / "work" / "por-openua-areatest-20261117a" / "8X8DB.ctl"
DEFAULT_OUT = _ROOT / "data" / "work" / "gfx-a1" / "build"
DEFAULT_REF_DC = _ROOT / "data" / "work" / "por-openua-areatest-20261117a" / "8X8DC.ctl"
REF_SET = 5                           # the set whose piece sizes are used (same as the A0 proof)
GROUP_IDS = (14, 15, 16)              # wall-set ids of groups 1..3 (DC sets 5..7; boot.c:13591-13598)
NEAR_BASE = (2, 12, 21, 30, 39)       # boot.c:14785-14796, geometry doc finding 3
DEPTHS = tuple(range(-1, 9))          # k = -1..8 (ten depths per facet)
PIECES = 47
FACETS = 5
GROUPS = 3
SLOTS = 15
TRANSPARENT = 255
BAND_BASE = gcf.BAND_BASE             # 32
EGA = [tuple(c) for c in gcf.EGA_PALETTE]
PNG_SCALE = 2
RUN_LETTERS = gcf.RUN_LETTER          # "ABCDEFGHIJ"
COL_OF_RUN = {run: col for (_i, _k, run, col, _cut, _sz) in gcf.FRONT_ROWS}

# G-ART A2c options. Defaults reproduce the A1 build byte for byte.
BEARING_BLIT = "blit"                 # A1: y-bearing from blit_for (0 or 1 for the cut pieces)
BEARING_REGION = "region"             # F1 (A2b): y-bearing = h + CALL_LINE_OFFSET - region height
BEARING_REGION0 = "region0"           # A2d: as F1, but call row 0 (region top 0) uses call line 0: y-bearing = h - region height
BEARING_MODES = (BEARING_BLIT, BEARING_REGION, BEARING_REGION0)
CALL_LINE_OFFSET = 8                  # engine call line = region top + 8 (A2b section 3, ASSUME; DOS-checked in A2c)
CALL_LINE_OFFSET_ROW0 = 0             # A2d HYPOTHESIS: call row 0 (region top 0) has call line = region top + 0


class Refusal(Exception):
    """A named refusal (exit 2)."""


# --------------------------------------------------------------- index and slot arithmetic

def near_index(facet: int, depth: int) -> int:
    if not 0 <= facet < FACETS:
        raise Refusal("facet %r outside 0..4" % (facet,))
    if depth not in DEPTHS:
        raise Refusal("depth %r outside -1..8" % (depth,))
    return NEAR_BASE[facet] + depth


def far_index(depth: int) -> int:
    """Far cap index of facets 2..4 at depth d (facet 0's piece of the same depth)."""
    return depth + 2


def run_for_depth(depth: int) -> int:
    return depth % 10


def slot_of(group: int, facet: int) -> int:
    """GEO wall slot (1..15) of group 1..3 and facet 0..4 (the PoR slice)."""
    return 5 * (group - 1) + facet + 1


def group_facet_of(slot: int) -> Tuple[int, int]:
    return (slot - 1) // 5 + 1, (slot - 1) % 5


def claims() -> Dict[int, List[Tuple[int, int]]]:
    """idx -> [(facet, depth), ...] of every near claimant, in facet order."""
    out: Dict[int, List[Tuple[int, int]]] = {i: [] for i in range(1, PIECES + 1)}
    for f in range(FACETS):
        for d in DEPTHS:
            out[near_index(f, d)].append((f, d))
    return out


def owners() -> Dict[int, Tuple[int, int]]:
    """idx -> (facet, depth) that writes it: the lowest facet that claims it."""
    c = claims()
    missing = [i for i, v in c.items() if not v]
    if missing:
        raise Refusal("no facet claims piece %r" % (missing,))
    return {i: v[0] for i, v in c.items()}


def collisions() -> Dict[int, List[Tuple[int, int]]]:
    return {i: v for i, v in claims().items() if len(v) > 1}


# --------------------------------------------------------------- geometry

def region_for(depth: int) -> Dict[str, Any]:
    """The PoR run of this depth and its walk-call region (cells -> pixels) in the 88x88 frame."""
    run = run_for_depth(depth)
    col = COL_OF_RUN[run]
    spec = gcf.cut_spec(0, run, col, 0)            # checks the walk has this call (facing 0)
    x, y, w, h = spec["rect"]
    return {"run": run, "letter": RUN_LETTERS[run], "call": spec["call"], "rect": [x, y, w, h]}


def piece_geometry(depth: int, h: int, w: int) -> Dict[str, Any]:
    """Crop rectangle of a piece of FRUA size (h, w) inside its PoR region: bottom-aligned, left-aligned."""
    reg = region_for(depth)
    rx, ry, rw, rh = reg["rect"]
    if h > rh or w > rw:
        raise Refusal("depth %d: FRUA size %dx%d is larger than the PoR region %dx%d"
                      % (depth, h, w, rh, rw))
    return {"depth": depth, "run": reg["letter"], "run_index": run_for_depth(depth), "call": reg["call"],
            "region": [rx, ry, rw, rh], "rect": [rx, ry + rh - h, w, h],
            "dropped_top_rows": rh - h, "dropped_right_cols": rw - w,
            "exact": h == rh and w == rw}


def blit_for(x: int, y: int) -> Tuple[int, int, int]:
    """(top, left, y_bearing) so that the piece's top-left lands on pane pixel (x, y).
    Screen = pane + 24 (boot.c:15520). X is always even here (cells are 8 px). Y may be odd: then
    the blit uses the next even left and y_bearing = 1 (piece_origin: Y0 = 2*(left-8000) - y_bearing)."""
    x0 = x + gva.PANE_LO
    y0 = y + gva.PANE_LO
    if x0 % 2:
        raise Refusal("screen x %d is odd" % x0)
    top = 8000 + x0 // 2
    left = 8000 + (y0 + 1) // 2
    ybear = 2 * (left - 8000) - y0
    return top, left, ybear


def _expect(v: Optional[int]) -> Optional[int]:
    b = gcf.convert(v)
    return None if b == TRANSPARENT else b


def call_offset_of(mode: str, region_top: int) -> int:
    """Engine call line = region top + this offset. region0 uses CALL_LINE_OFFSET_ROW0 for call row 0 (region top 0)."""
    if mode == BEARING_REGION0 and region_top == 0:
        return CALL_LINE_OFFSET_ROW0
    return CALL_LINE_OFFSET


def bearing_for(mode: str, h: int, region_h: int, blit_ybear: int, region_top: int = 0) -> int:
    """The y-bearing written to the TLB piece.

    blit    (A1): the blit's own y-bearing (0 or 1 for the cut pieces).
    region  (F1): h + CALL_LINE_OFFSET - region_h. The engine puts a piece's top at call line - ybear, and
            the call line is region top + CALL_LINE_OFFSET, so this places the piece at region_h - h below the
            region top: the bottom-aligned cut the piece was taken from (A2b section 6).
    region0 (A2d): as region, with the call line of call row 0 (region top 0) = region top + CALL_LINE_OFFSET_ROW0:
            y-bearing = h + CALL_LINE_OFFSET_ROW0 - region_h = h - region_h for those pieces (runs H and I)."""
    if mode == BEARING_BLIT:
        return blit_ybear
    if mode in (BEARING_REGION, BEARING_REGION0):
        return h + call_offset_of(mode, region_top) - region_h
    raise Refusal("bearing mode %r not in %s" % (mode, BEARING_MODES))


def cut_piece(frame: Sequence[Sequence[Optional[int]]], geom: Dict[str, Any], idx: int,
              ref_h: int, ref_w: int, bearing: str = BEARING_BLIT) -> Dict[str, Any]:
    """Cut one piece from a PoR run frame and validate its placement against the frame.

    The pixel validation always uses the A1 blit (the Mac-side placement of the cut). The stored y-bearing
    follows `bearing`; in region mode the engine-side placement is checked as well."""
    h, w, rows = gcf.cut_from_frame(frame, {"idx": idx, "rect": geom["rect"]})
    x, y = geom["rect"][0], geom["rect"][1]
    top, left, blit_ybear = blit_for(x, y)
    flat = bytes(v for row in rows for v in row)
    piece = gva.Piece(h, blit_ybear, 0, w, 0xC5, flat)
    pane = gva.new_pane()
    gva.place(pane, piece, top, left)
    diffs = 0
    for r in range(h):
        for c in range(w):
            want = _expect(frame[y + r][x + c])
            got = pane[y + r][x + c]
            if got != want:
                diffs += 1
    drawn = sum(1 for row in pane for v in row if v is not None)
    opaque = sum(1 for v in flat if v != TRANSPARENT)
    region_top = geom["region"][1]
    ybear = bearing_for(bearing, h, geom["region"][3], blit_ybear, region_top)
    out: Dict[str, Any] = {"idx": idx, "h": h, "w": w, "rows": rows, "ybear": ybear, "blit": [top, left],
           "opaque": opaque, "transparent": len(flat) - opaque, "empty": opaque == 0,
           "validation": {"diff_count": diffs, "pane_drawn": drawn, "extra_drawn": drawn - opaque}}
    if bearing != BEARING_BLIT:
        # The engine's top row for this piece: call line (region top + call offset) - stored ybear.
        engine_top = region_top + call_offset_of(bearing, region_top) - ybear
        out["bearing"] = bearing
        out["blit_ybear"] = blit_ybear
        out["validation"]["engine_top"] = engine_top
        out["validation"]["engine_top_ok"] = engine_top == geom["rect"][1]
        out["validation"]["engine_bottom_ok"] = engine_top + h == geom["region"][1] + geom["region"][3]
    return out


# --------------------------------------------------------------- per-slot and per-group

def cut_slot(frames: Dict[int, Any], slot: int, ref: Dict[int, Tuple[int, int]],
             bearing: str = BEARING_BLIT, fullsize: bool = False) -> Dict[str, Any]:
    """The ten near pieces of this slot's facet, keyed by depth, plus the claims it loses.

    `slot` is the FRUA position (group and facet); `frames` are the PoR runs of the source slot that
    supplies its art (the same slot unless --swap is given)."""
    group, facet = group_facet_of(slot)
    own = owners()
    cuts: Dict[int, Dict[str, Any]] = {}
    for d in DEPTHS:
        idx = near_index(facet, d)
        written = own[idx] == (facet, d)
        base = {"slot": slot, "group": group, "facet": facet, "depth": d, "idx": idx,
                "idx_owner": list(own[idx]), "written": written}
        if not written:
            # A lost claim: the index belongs to a lower facet and its FRUA size is that facet's, so it is
            # not cut (it may not fit this depth's PoR region). Nothing is written for it.
            cuts[d] = {**base, "lost": True, "run": RUN_LETTERS[run_for_depth(d)], "exact": None,
                       "empty": None, "rows": None, "h": None, "w": None, "ybear": None, "blit": None,
                       "opaque": None, "transparent": None, "validation": None}
            continue
        if fullsize:
            # A3h: the whole PoR region of this depth, no crop (the region is the walk call's footprint)
            reg = region_for(d)
            h, w = reg["rect"][3], reg["rect"][2]
        else:
            h, w = ref[idx]
        geom = piece_geometry(d, h, w)
        cut = cut_piece(frames[geom["run_index"]], geom, idx, h, w, bearing)
        cut.update(base)
        cut.update({"lost": False, "run": geom["run"], "call": geom["call"], "region": geom["region"],
                    "crop_rect": geom["rect"], "dropped_top_rows": geom["dropped_top_rows"],
                    "dropped_right_cols": geom["dropped_right_cols"], "exact": geom["exact"]})
        cuts[d] = cut
    return {"slot": slot, "group": group, "facet": facet, "cuts": cuts}


def build_group(group: int, slot_cuts: Dict[int, Dict[str, Any]], ref: Dict[int, Tuple[int, int]]):
    """(set bytes, per-idx source list, piece list 1..47) of one group set."""
    own = owners()
    pieces: List[Optional[Dict[str, Any]]] = [None] * (PIECES + 1)
    sources: List[Dict[str, Any]] = []
    for idx in range(1, PIECES + 1):
        f, d = own[idx]
        slot = slot_of(group, f)
        cut = slot_cuts[slot]["cuts"][d]
        pieces[idx] = cut
        sources.append({"idx": idx, "slot": slot, "facet": f, "depth": d, "run": cut["run"],
                        "exact": cut["exact"], "empty": cut["empty"], "placeholder": False,
                        "lost_claimants": [{"slot": slot_of(group, ff), "facet": ff, "depth": dd}
                                           for (ff, dd) in claims()[idx] if (ff, dd) != (f, d)]})
    enc = [gw.encode_piece(p["h"], p["ybear"], 0, p["w"], p["rows"], transparent=True)
           for p in pieces[1:]]
    set_bytes = gw.build_set(enc, (BAND_BASE, EGA))
    return set_bytes, sources, pieces


def _check_readback(set_bytes: bytes, pieces: Sequence[Optional[Dict[str, Any]]]) -> Dict[str, Any]:
    ok_pieces = 0
    mismatches: List[int] = []
    for idx in range(1, PIECES + 1):
        p = pieces[idx]
        got = we.piece(set_bytes, idx)
        want = [v for row in p["rows"] for v in row]
        if (got is not None and got["h"] == p["h"] and got["w"] == p["w"] and got["yb"] == p["ybear"]
                and got["xb"] == 0 and list(got["px"][:p["h"] * p["w"]]) == want):
            ok_pieces += 1
        else:
            mismatches.append(idx)
    entries = we.glib_entries(set_bytes)
    want_pal = _item0(gw.build_set([], (BAND_BASE, EGA)))
    return {"items": len(entries), "pieces_read_back": ok_pieces, "mismatch_idx": mismatches,
            "palette_item0_ok": _item0(set_bytes) == want_pal}


def _item0(set_bytes: bytes) -> bytes:
    o, e = we.glib_entries(set_bytes)[0]
    return bytes(set_bytes[o:e])


def _palette_256() -> List[Tuple[int, int, int]]:
    pal = [(0, 0, 0)] * 256
    for v, rgb in enumerate(EGA):
        pal[BAND_BASE + v] = rgb
    return pal


def _rgb_rows(grid: Sequence[Sequence[Optional[int]]], to_rgb, scale: int) -> List[bytes]:
    cache: Dict[Any, bytes] = {}
    rows: List[bytes] = []
    for y in range(len(grid)):
        line = bytearray()
        for x in range(len(grid[y])):
            v = grid[y][x]
            c = cache.get(v)
            if c is None:
                c = cache[v] = bytes(to_rgb(v)) * scale
            line += c
        for _ in range(scale):
            rows.append(bytes(line))
    return rows


def _sheet_png(tiles: Sequence[Sequence[bytes]], tile_w: int, tile_h: int, cols: int, gap: int = 2) -> bytes:
    rows_n = max(1, math.ceil(len(tiles) / cols))
    width = cols * tile_w + (cols - 1) * gap
    height = rows_n * tile_h + (rows_n - 1) * gap
    white = bytes([255, 255, 255])
    out: List[bytes] = []
    for r in range(rows_n):
        for k in range(tile_h):
            line = bytearray()
            for c in range(cols):
                i = r * cols + c
                line += tiles[i][k] if i < len(tiles) else bytes(3 * tile_w)
                if c < cols - 1:
                    line += white * gap
            out.append(bytes(line))
        if r < rows_n - 1:
            out.extend([white * width] * gap)
    return gas.encode_png(width, height, out)


def _por_to_rgb(v: Optional[int]) -> Tuple[int, int, int]:
    if v is None:
        return gpr.UNDRAWN_RGB
    if v == gpr.KEY:
        return gpr.KEY_RGB
    return tuple(gpr.EGA_RGB[v])


def _pane_to_rgb(v: Optional[int]) -> Tuple[int, int, int]:
    if v is None:
        return gva.BACKGROUND_RGB
    return EGA[v - BAND_BASE]


def corridor_pane(group_pieces: Sequence[Optional[Dict[str, Any]]], slot: int) -> List[List[Optional[int]]]:
    """The documented 25-slot Mac frame (31 blits), with every NEAR blit moved to this slot's facet at
    the same depth, and far caps left as the group's facet-0 pieces. Drawn from the group set's pieces."""
    _group, facet = group_facet_of(slot)
    pieces: List[Optional[gva.Piece]] = [None]
    for p in group_pieces[1:]:
        # the corridor is a Mac-side blit: it uses the A1 blit bearing, whatever the stored bearing is
        pieces.append(gva.Piece(p["h"], p.get("blit_ybear", p["ybear"]), 0, p["w"], 0xC5,
                                bytes(v for row in p["rows"] for v in row)))
    blits = []
    for b in gva.trace25_blits():
        if b.role == "near":
            blits.append(dataclasses.replace(b, idx=near_index(facet, b.depth)))
        else:
            blits.append(b)
    return gva.assemble_view(pieces, None, blits)


# --------------------------------------------------------------- outputs

def _check_out(out: Path, install: Path) -> None:
    if "data" not in [p.lower() for p in out.resolve().parts]:
        raise Refusal("--out must be under a folder named data, not %s" % out)
    if gpr.prv._is_within(out, install):
        raise Refusal("--out must not be inside the install folder")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Refusal("--out must be a new or empty folder")


def load_ref_sizes(ref_path: Path, ref_set: int) -> Dict[int, Tuple[int, int]]:
    """idx -> (h, w) of the reference FRUA set (read only; GLIB-of-GLIBs .ctl)."""
    buf = Path(ref_path).read_bytes()
    if buf[:4] != b"GLIB":
        raise Refusal("reference %s is not a GLIB library" % ref_path)
    ents = we.glib_entries(buf)
    if not 0 <= ref_set < len(ents):
        raise Refusal("reference set %d not in %s (%d sets)" % (ref_set, ref_path, len(ents)))
    o, e = ents[ref_set]
    s = buf[o:e]
    out = {}
    for idx in range(1, PIECES + 1):
        p = we.piece(s, idx)
        out[idx] = (p["h"], p["w"])
    return out


def size_source_of_id(art_id: int) -> Tuple[str, int]:
    """(library, GLIB entry) of the stock FRUA set that a wall-set id is (A2e, MEAS of the reference files):
    ids 1..9 are entries 1..9 of 8X8DB.ctl; ids 10..16 are entries 1..7 of 8X8DC.ctl (id - 9).
    Entry 0 of both files is a 30-38 byte header, not a set."""
    if 1 <= art_id <= 9:
        return "db", art_id
    if 10 <= art_id <= 16:
        return "dc", art_id - 9
    raise Refusal("art set id %d is not a stock FRUA wall set (1..16)" % art_id)


def group_refs(size_ids: Sequence[int], ref_db: Path, ref_dc: Path) -> Dict[int, Dict[int, Tuple[int, int]]]:
    """group (1..3) -> {idx: (h, w)} from the stock set that the group's art id is (A2e option --size-ids)."""
    out: Dict[int, Dict[int, Tuple[int, int]]] = {}
    for g, art_id in enumerate(size_ids, start=1):
        lib, ent = size_source_of_id(int(art_id))
        out[g] = load_ref_sizes(ref_db if lib == "db" else ref_dc, ent)
    return out


def source_map(swaps: Sequence[Tuple[int, int]] = ()) -> Dict[int, int]:
    """position -> source PoR slot: the identity, with each (a, b) pair exchanging the art of slots a and b.
    A position's set piece (group and facet) is drawn from the PoR slot the map gives."""
    perm = {s: s for s in range(1, SLOTS + 1)}
    used: set = set()
    for a, b in swaps:
        for s in (a, b):
            if not 1 <= s <= SLOTS:
                raise Refusal("swap slot %r outside 1..%d" % (s, SLOTS))
            if s in used:
                raise Refusal("swap slot %d used twice" % s)
            used.add(s)
        if a == b:
            raise Refusal("swap %d:%d names one slot" % (a, b))
        perm[a], perm[b] = b, a
    return perm


def wall_bindings_of(perm: Dict[int, int]) -> Dict[int, int]:
    """PoR slot -> FRUA nibble (the module byte) for a source map: the nibble is the position that holds
    the slot's art, so binding[perm[p]] = p."""
    return {perm[p]: p for p in range(1, SLOTS + 1)}


def build(install: Path, area: int, block: int, record: int, ref_path: Path, ref_set: int,
          out: Path, bearing: str = BEARING_BLIT, swaps: Sequence[Tuple[int, int]] = (),
          group_blocks: Optional[Sequence[int]] = None, size_ids: Optional[Sequence[int]] = None,
          ref_dc: Optional[Path] = None, fullsize: bool = False,
          group_records: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """group_blocks (A3, optional): the WALLDEF block of each of the three sets (set g uses group_blocks[g-1]).
    None (default, A1/A2): every set comes from `block`.
    size_ids (A2e, optional): the art set id of each group (e.g. 14,15,16); each group's piece sizes come from that
    stock set (group_refs). None (default): every group uses the reference set `ref_set` (A1/A2 behaviour).
    group_records (G-ART P5a, optional): the WALLDEF record of each set (set g reads group_records[g-1]).
    None (default): every set reads `record`. Used when a two-record block fills sets 1 and 2 (area 5)."""
    _check_out(out, install)
    if group_blocks is not None and len(group_blocks) != GROUPS:
        raise Refusal("group_blocks needs %d blocks, got %d" % (GROUPS, len(group_blocks)))
    if group_records is not None and len(group_records) != GROUPS:
        raise Refusal("group_records needs %d records, got %d" % (GROUPS, len(group_records)))
    if bearing not in BEARING_MODES:
        raise Refusal("bearing mode %r not in %s" % (bearing, BEARING_MODES))
    if fullsize and bearing != BEARING_REGION0:
        raise Refusal("fullsize needs bearing region0 (the call line of row 0 is 0, A2d; A3h)")
    perm = source_map(swaps)
    binding = wall_bindings_of(perm)
    ref = load_ref_sizes(ref_path, ref_set)
    refs_by_group: Optional[Dict[int, Dict[int, Tuple[int, int]]]] = None
    if size_ids is not None:
        if len(size_ids) != GROUPS:
            raise Refusal("size_ids needs %d ids, got %d" % (GROUPS, len(size_ids)))
        refs_by_group = group_refs(size_ids, ref_path, ref_dc if ref_dc is not None else DEFAULT_REF_DC)
    out.mkdir(parents=True, exist_ok=True)
    slot_cuts: Dict[int, Dict[str, Any]] = {}
    frames_by_slot: Dict[int, Dict[int, Any]] = {}
    walldef: Dict[str, Any] = {}
    for slot in range(1, SLOTS + 1):
        set_slot, slice_no = group_facet_of(perm[slot])
        blk = block if group_blocks is None else group_blocks[set_slot - 1]
        rec = record if group_records is None else group_records[set_slot - 1]
        rep = gpr.slice_report(install, area, blk, rec, set_slot, slice_no)
        frames_by_slot[slot] = rep["frames"]
        walldef = rep["info"]
        slot_ref = ref if refs_by_group is None else refs_by_group[group_facet_of(slot)[0]]
        slot_cuts[slot] = cut_slot(rep["frames"], slot, slot_ref, bearing, fullsize)
    sets: List[bytes] = []
    group_info: List[Dict[str, Any]] = []
    group_pieces: Dict[int, List[Optional[Dict[str, Any]]]] = {}
    for g in range(1, GROUPS + 1):
        set_bytes, sources, pieces = build_group(g, slot_cuts, ref)
        rb = _check_readback(set_bytes, pieces)
        sets.append(set_bytes)
        group_pieces[g] = pieces
        group_info.append({"group": g, "set_id": GROUP_IDS[g - 1], "sources": sources, "readback": rb,
                           "items": rb["items"]})
    # --- files
    perid = gw.write_per_id_dir(sets, list(GROUP_IDS), out / "perid", digit=1, ext=".ctl")
    (out / "lib-14-16.glib").write_bytes(gw.build_library(sets))
    manifest = {"wall_bindings": {str(s): binding[s] for s in range(1, SLOTS + 1)}, "art_sets": list(GROUP_IDS)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8", newline="\n")
    pal256 = _palette_256()
    corr_dir = out / "corridor"
    corr_dir.mkdir(exist_ok=True)
    corr_tiles: List[List[bytes]] = []
    for slot in range(1, SLOTS + 1):
        g, _f = group_facet_of(slot)
        pane = corridor_pane(group_pieces[g], slot)
        png_rows = _rgb_rows(pane, _pane_to_rgb, PNG_SCALE)
        png = gas.encode_png(gva.PANE_SIZE * PNG_SCALE, gva.PANE_SIZE * PNG_SCALE, png_rows)
        (corr_dir / ("slot-%02d.png" % slot)).write_bytes(png)
        corr_tiles.append(png_rows)
    tile_w = gva.PANE_SIZE * PNG_SCALE
    (out / "corridor-sheet.png").write_bytes(_sheet_png(corr_tiles, tile_w, tile_w, 5))
    por_tiles = []
    for slot in range(1, SLOTS + 1):
        for run in range(10):
            por_tiles.append(_rgb_rows(frames_by_slot[slot][run], _por_to_rgb, 1))
    (out / "por-runs-sheet.png").write_bytes(_sheet_png(por_tiles, gva.PANE_SIZE, gva.PANE_SIZE, 10))
    # coverage and colours
    coverage = coverage_table(slot_cuts, group_info)
    colours = colour_report(slot_cuts)
    cut_report = cut_report_rows(slot_cuts)
    summary = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
               "playable": PLAYABLE, "binds_wall_slot": False,
               "install": "PoR install (read only)", "area": area, "walldef_block": block, "record": record,
               "walldef_info": {k: walldef.get(k) for k in ("walldef_file", "bank_block", "record_sha256",
                                                            "naming", "relocation_wraps")},
               "reference": {"path": "data/work/por-openua-areatest-20261117a/8X8DB.ctl", "set": ref_set},
               "group_set_ids": list(GROUP_IDS), "collisions": {str(k): v for k, v in collisions().items()},
               "per_id_files": [Path(p).name for p in perid], "manifest": manifest,
               "groups": [{"group": gi["group"], "set_id": gi["set_id"], "items": gi["items"],
                           "readback": gi["readback"],
                           "placeholders": sum(1 for s in gi["sources"] if s["placeholder"]),
                           "empty": sum(1 for s in gi["sources"] if s["empty"]),
                           "exact": sum(1 for s in gi["sources"] if s["exact"]),
                           "cropped": sum(1 for s in gi["sources"] if not s["exact"])} for gi in group_info],
               "coverage": coverage["totals"]}
    if group_blocks is not None:
        summary["group_blocks"] = [int(b) for b in group_blocks]
    if group_records is not None:
        summary["group_records"] = [int(r) for r in group_records]
    if size_ids is not None:
        summary["size_ids"] = [int(i) for i in size_ids]
        summary["size_sources"] = [list(size_source_of_id(int(i))) for i in size_ids]
    if bearing != BEARING_BLIT or perm != {s: s for s in range(1, SLOTS + 1)} or fullsize:
        # variant builds only: the default A1 output has no such key
        summary["variant"] = {"bearing": bearing, "call_line_offset": CALL_LINE_OFFSET,
                              "swaps": [[a, b] for a, b in swaps],
                              "source_of_position": {str(p): perm[p] for p in range(1, SLOTS + 1)}}
        if fullsize:
            summary["variant"]["cut"] = "fullsize"   # A3h: whole PoR region per depth, no crop
    (out / "build.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n",
                                    encoding="utf-8", newline="\n")
    (out / "coverage.json").write_text(json.dumps(coverage, indent=1, sort_keys=True) + "\n",
                                       encoding="utf-8", newline="\n")
    (out / "coverage.md").write_text(coverage_md(coverage), encoding="utf-8", newline="\n")
    (out / "colours.json").write_text(json.dumps(colours, indent=1, sort_keys=True) + "\n",
                                      encoding="utf-8", newline="\n")
    (out / "cut_report.json").write_text(json.dumps(cut_report, indent=1, sort_keys=True) + "\n",
                                         encoding="utf-8", newline="\n")
    return summary


def coverage_table(slot_cuts: Dict[int, Dict[str, Any]], group_info: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per idx (1..47) x slot (1..15) code:
      E own, written, exact size       c own, written, cropped
      L own, lost to a lower facet     F far cap (facet 2..4 slot, idx 1..10: draws facet 0 of its group)
      .  not used by this slot         X placeholder (none)"""
    own = owners()
    rows = []
    for idx in range(1, PIECES + 1):
        cells = {}
        for slot in range(1, SLOTS + 1):
            g, f = group_facet_of(slot)
            code = "."
            for d in DEPTHS:
                if near_index(f, d) == idx:
                    cut = slot_cuts[slot]["cuts"][d]
                    if own[idx] == (f, d):
                        code = "E" if cut["exact"] else "c"
                    else:
                        code = "L"
            if code == "." and f >= 2 and 1 <= idx <= 10:
                code = "F"
            cells[str(slot)] = code
        rows.append({"idx": idx, "owner_facet": own[idx][0], "owner_depth": own[idx][1],
                     "owner_slots": [slot_of(g, own[idx][0]) for g in range(1, GROUPS + 1)], "cells": cells})
    totals = {"own_written_exact": 0, "own_written_cropped": 0, "own_lost": 0, "far_cap_slots": 0,
              "placeholders": 0, "empty_pieces": sum(1 for s in slot_cuts.values() for c in s["cuts"].values()
                                                     if c["empty"])}
    for slot in range(1, SLOTS + 1):
        for d in DEPTHS:
            cut = slot_cuts[slot]["cuts"][d]
            if cut["written"]:
                totals["own_written_exact" if cut["exact"] else "own_written_cropped"] += 1
            else:
                totals["own_lost"] += 1
    totals["far_cap_slots"] = sum(1 for s in range(1, SLOTS + 1) if group_facet_of(s)[1] >= 2)
    totals["placeholders"] = sum(1 for gi in group_info for s in gi["sources"] if s["placeholder"])
    return {"rule": "lower facet keeps a shared index; losers listed; no placeholder needed when every "
                    "index has a claimant", "rows": rows, "totals": totals,
            "collisions": {str(k): [list(x) for x in v] for k, v in collisions().items()}}


def coverage_md(cov: Dict[str, Any]) -> str:
    hdr = "| idx | owner slot per group (1/2/3), facet, depth | " + " | ".join("s%d" % s for s in range(1, SLOTS + 1)) + " |"
    sep = "|" + "---|" * (SLOTS + 2)
    lines = ["# G-ART A1 coverage: 47 pieces x 15 PoR slots (one WALLDEF record)", "",
             "Codes: **E** own piece written at exact FRUA size; **c** own piece written, cropped to FRUA size; "
             "**L** own claim lost to a lower facet (not written); **F** far cap (facet 2-4 slot, idx 1-10: "
             "the group's facet-0 art is drawn here); **.** not used by this slot; **X** placeholder (none).",
             "", hdr, sep]
    for r in cov["rows"]:
        own = "%s (f%d, d%d)" % ("/".join(str(x) for x in r["owner_slots"]), r["owner_facet"], r["owner_depth"])
        cells = " | ".join(r["cells"][str(s)] for s in range(1, SLOTS + 1))
        lines.append("| %d | %s | %s |" % (r["idx"], own, cells))
    t = cov["totals"]
    lines += ["", "Totals: own written exact %d, own written cropped %d, own lost %d, placeholders %d, "
              "empty pieces %d." % (t["own_written_exact"], t["own_written_cropped"], t["own_lost"],
                                     t["placeholders"], t["empty_pieces"]),
              "Collisions (idx: claimants as (facet, depth)): " + json.dumps(cov["collisions"]), ""]
    return "\n".join(lines) + "\n"


def colour_report(slot_cuts: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for slot in range(1, SLOTS + 1):
        hist: Dict[int, int] = {}
        per_depth: Dict[str, int] = {}
        for d in DEPTHS:
            cut = slot_cuts[slot]["cuts"][d]
            if cut["lost"]:
                continue
            for row in cut["rows"]:
                for v in row:
                    if v != TRANSPARENT:
                        v_por = v - BAND_BASE
                        hist[v_por] = hist.get(v_por, 0) + 1
            per_depth[str(d)] = len(set(v for row in cut["rows"] for v in row if v != TRANSPARENT))
        out[str(slot)] = {"opaque_pixels": sum(hist.values()), "distinct_colours": len(hist),
                          "colour_pixels_por_index": {str(k): v for k, v in sorted(hist.items())},
                          "distinct_colours_per_depth": per_depth}
    return out


def cut_report_rows(slot_cuts: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    rows = []
    for slot in range(1, SLOTS + 1):
        for d in DEPTHS:
            c = slot_cuts[slot]["cuts"][d]
            rows.append({k: c.get(k) for k in ("slot", "group", "facet", "depth", "idx", "run", "call", "region",
                                               "crop_rect", "h", "w", "ybear", "blit", "opaque", "transparent",
                                               "empty", "exact", "lost", "dropped_top_rows", "dropped_right_cols",
                                               "written", "idx_owner", "validation")})
    return {"rows": rows}


# --------------------------------------------------------------- CLI

def parse_swap(text: str) -> Tuple[int, int]:
    """'11:14' -> (11, 14). Refuses anything else."""
    parts = text.split(":")
    if len(parts) != 2 or not all(p.strip().isdigit() for p in parts):
        raise Refusal("swap %r is not of the form A:B" % (text,))
    return int(parts[0]), int(parts[1])


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, default=Path(DEFAULT_INSTALL), help="PoR install folder (read only)")
    ap.add_argument("--area", type=int, default=DEFAULT_AREA)
    ap.add_argument("--block", type=int, default=DEFAULT_BLOCK, help="WALLDEF{area}.DAX block")
    ap.add_argument("--record", type=int, default=DEFAULT_RECORD)
    ap.add_argument("--ref", type=Path, default=DEFAULT_REF, help="FRUA reference wall library (.ctl, read only)")
    ap.add_argument("--ref-set", type=int, default=REF_SET, help="reference set index for piece sizes (default 5)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="new or empty folder under data/")
    ap.add_argument("--bearing", choices=BEARING_MODES, default=BEARING_BLIT,
                    help="y-bearing written to each piece: blit (A1, default) or region (A2c F1)")
    ap.add_argument("--swap", action="append", default=[], metavar="A:B",
                    help="exchange the art of PoR slots A and B (A2c F2; repeatable), e.g. --swap 11:14")
    ap.add_argument("--group-blocks", default=None, metavar="B1,B2,B3",
                    help="A3: WALLDEF block of set 1, 2, 3 (default: --block for all three)")
    ap.add_argument("--group-records", default=None, metavar="R1,R2,R3",
                    help="G-ART P5a: WALLDEF record of set 1, 2, 3 (default: --record for all three)")
    ap.add_argument("--size-ids", default=None, metavar="I1,I2,I3",
                    help="A2e: art set id of group 1, 2, 3; each group's piece sizes come from that stock set "
                         "(ids 1..9 = 8X8DB entry, 10..16 = 8X8DC entry id-9). Default: --ref-set for all groups")
    ap.add_argument("--ref-dc", type=Path, default=None,
                    help="A2e: stock 8X8DC.ctl for --size-ids 10..16 (default data/work/por-openua-areatest-20261117a)")
    ap.add_argument("--fullsize", action="store_true",
                    help="A3h: cut every piece at the full PoR region size of its depth (no crop, top row kept); "
                         "needs --bearing region0. Default: the cropped A1 cut")
    args = ap.parse_args(argv)
    try:
        swaps = [parse_swap(s) for s in args.swap]
        gblocks = None
        if args.group_blocks is not None:
            gblocks = [int(t) for t in args.group_blocks.split(",") if t.strip() != ""]
        grecs = None
        if args.group_records is not None:
            grecs = [int(t) for t in args.group_records.split(",") if t.strip() != ""]
        sids = None
        if args.size_ids is not None:
            sids = [int(t) for t in args.size_ids.split(",") if t.strip() != ""]
        doc = build(args.install, args.area, args.block, args.record, args.ref, args.ref_set, args.out,
                    args.bearing, swaps, gblocks, sids, args.ref_dc, args.fullsize, grecs)
    except (Refusal, gpr.Refusal, gcf.Refusal, ValueError, OSError) as exc:
        print("gfx_wallset_build: refused: %s" % exc, file=sys.stderr)
        return 2
    print("gfx_wallset_build: wrote %s (3 sets, ids %s); exact %s, cropped %s, lost %s, placeholders %s"
          % (args.out, ", ".join(str(i) for i in GROUP_IDS), doc["coverage"]["own_written_exact"],
             doc["coverage"]["own_written_cropped"], doc["coverage"]["own_lost"], doc["coverage"]["placeholders"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
