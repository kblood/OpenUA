#!/usr/bin/env python3
"""gfx_wall_set.py: assemble a complete 47-piece FRUA wall set from one Pool of Radiance wall set (task C4).

Status: PROTOTYPE, hypothesis-based. Binds no wall slot; playable: false.
Mapping table and assumptions: docs/gfx-wall-set.md (section 1 is written before any cut).

Three classes per FRUA piece index 1..47 (see docs/gfx-wall-set.md section 1):
  EXACT  an existing cutter already produces the piece: gfx_cut_front (idx 1..10) or gfx_cut_side
         (idx 19, 20, 37, 38, 46, 47). Used unchanged.
  CROP   facet 2, not EXACT: cut from the PoR run of the same depth (depth ladder), the bottom rows of its
         region, sized to the P2 maximum-over-sets size (P2 section 4, "max over DB s1-8").
  NONE   facets 1, 3, 4, not EXACT: P2 section 6 names these as overlays with no established PoR
         counterpart. Written as an explicitly labelled placeholder (PLACEHOLDER below), never transparent.

Slots: a set has five PoR slices. FRUA facet f is taken from PoR slice f of the same set (assumption A1,
gfx_cut_side.py section 1.3), so `--slot S` selects the set ((S-1)//5 + 1), not the slice.

CLI:
  python tools/gfx_wall_set.py --install DIR --area N --block B --record R --slot S --out DIR [--wall-id 1]
Writes under --out (new or empty, under a folder named data, outside the install):
  wall_set.json      the report: mapping table, classes, placeholders, validation numbers
  spec.json          the merged 47-piece spec for tools/gfx_glib_writer.py
  perid/             the single-set per-id file (build_per_id_file)
  library/           the same set as a one-set library (build_library)
  validation/        side-by-side PNG and per-piece validation tables
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import gfx_cut_front as cf  # noqa: E402
import gfx_cut_side as cs  # noqa: E402
import gfx_glib_writer as gw  # noqa: E402
import gfx_por_region as gpr  # noqa: E402
import gfx_view_assemble as va  # noqa: E402
import por_render_view as prv  # noqa: E402
import por_view_predict as pp  # noqa: E402
import wall_extract as we  # noqa: E402

SCHEMA = "openua.gfx-wall-set"
SCHEMA_VERSION = 1
STATUS = "prototype-hypothesis"
TOOL = "tools/gfx_wall_set.py"
SET_PIECES = 47
BAND_BASE = cf.BAND_BASE            # 32: byte v -> palette entry v - 32 (boot.c:13056-13080)
EGA = cf.EGA_PALETTE
TRANSPARENT = 255
RUN_LETTER = "ABCDEFGHIJ"
PANE_OFF = va.PANE_LO               # 24: screen = pane + 24 (boot.c:15520)
PANE = va.PANE_SIZE                 # 88
WALL_ID_DEFAULT = 1                 # A8 of gfx-cut-side.md: no document maps a PoR slot to a wall id

# Placeholder for NONE pieces. The smallest piece the engine's draw loop takes is 8 wide (the width field is
# bpp_w * 8, boot.c:14073-14122 loops h rows x w columns with no minimum) and 1 high. FRUA set 9 already ships
# 8x1 pieces (P2 finding 10), so 8x1 is a size the real data uses. The fill is band byte 32+13 = 45 (EGA
# light magenta). PoR never draws an opaque colour 13 (13 is its transparent key, gfx-cut-front.md), so the
# marker cannot be confused with cut art. It is opaque, so it is drawn and visible in a render.
PLACEHOLDER_H = 1
PLACEHOLDER_W = 8
PLACEHOLDER_INDEX = BAND_BASE + 13  # 45

# Primary role of each piece index (P2 finding 3): near piece = BASE[f] + k, BASE = (2, 12, 21, 30, 39).
# The wrap aliases are the second reading that P2 lists for indices 20, 29 and 38.
NEAR_BASE = va.NEAR_BASE
WRAP_ALIASES = {20: (2, -1), 29: (3, -1), 38: (4, -1)}
OVERLAY_FACETS = (1, 3, 4)          # P2 section 6: "the facet overlays ... facets 1, 3 and 4"

# P2 section 4 sizes (w, h): FRUA set 5 (s5) and the maximum over DB sets 1-8 (max).
P2_S5 = {
    1: (8, 8), 2: (8, 8), 3: (8, 24), 4: (8, 24), 5: (24, 24), 6: (16, 56), 7: (16, 56), 8: (56, 56),
    9: (16, 88), 10: (16, 88), 11: (8, 8), 12: (8, 8), 13: (8, 24), 14: (8, 24), 15: (24, 24), 16: (16, 56),
    17: (16, 56), 18: (56, 56), 19: (16, 78), 20: (16, 78), 21: (8, 8), 22: (8, 15), 23: (8, 15),
    24: (24, 19), 25: (16, 35), 26: (16, 35), 27: (56, 43), 28: (16, 67), 29: (16, 67), 30: (8, 6),
    31: (8, 12), 32: (8, 12), 33: (24, 17), 34: (16, 36), 35: (16, 36), 36: (40, 39), 37: (16, 62),
    38: (16, 63), 39: (8, 8), 40: (8, 13), 41: (8, 14), 42: (24, 17), 43: (16, 35), 44: (16, 35),
    45: (40, 42), 46: (16, 59), 47: (16, 59),
}
P2_MAX = dict(P2_S5)
P2_MAX.update({
    5: (24, 26), 8: (56, 58), 15: (24, 26), 18: (56, 58), 22: (8, 17), 23: (8, 17), 25: (16, 43),
    26: (16, 45), 27: (56, 48), 31: (8, 24), 32: (8, 24), 33: (24, 24), 34: (16, 56), 35: (16, 56),
    36: (56, 56), 37: (16, 88), 38: (16, 88), 40: (8, 24), 41: (8, 24), 42: (24, 24), 43: (16, 56),
    44: (16, 56), 45: (56, 56), 46: (16, 88), 47: (16, 88), 19: (16, 88), 20: (16, 88),
    11: (8, 8), 12: (8, 8), 13: (8, 24), 14: (8, 24), 16: (16, 56), 17: (16, 56), 21: (8, 8),
    24: (24, 19), 28: (16, 67), 29: (16, 67), 30: (8, 8), 39: (8, 8),
})


class Refusal(Exception):
    """A named refusal (exit 2)."""


# ---------------------------------------------------------------------------------------------------------
# Step 1: the mapping (pure data; no install needed)
# ---------------------------------------------------------------------------------------------------------

def primary_role(idx: int) -> Tuple[int, int]:
    """(facet, depth k) of a piece index, primary reading (the wrap alias is in WRAP_ALIASES)."""
    if not isinstance(idx, int) or isinstance(idx, bool) or not 1 <= idx <= SET_PIECES:
        raise Refusal("piece index must be 1..47, not %r" % (idx,))
    for f in range(4, -1, -1):
        if idx >= NEAR_BASE[f]:
            return f, idx - NEAR_BASE[f]
    # idx 1 is facet 0, depth -1 (BASE[0] - 1)
    return 0, idx - NEAR_BASE[0]


def ladder_run(depth: int) -> int:
    """PoR run index for a depth on the facet-0 ladder: k = -1 is run J (index 9), k = 0..8 is run A..I."""
    if not -1 <= depth <= 8:
        raise Refusal("depth %r outside -1..8" % (depth,))
    return 9 if depth == -1 else depth


EXACT_FRONT = {s["idx"]: s for s in cf.all_specs()}     # idx 1..10: rect, run, region
EXACT_SIDE = {idx: (letter, facet) for idx, facet, letter, _side, _d in cs.EXACT_MAP}


def exact_source(idx: int) -> Optional[str]:
    if idx in EXACT_FRONT:
        return "gfx_cut_front"
    if idx in EXACT_SIDE:
        return "gfx_cut_side"
    return None


def piece_class(idx: int) -> str:
    """EXACT, CROP or NONE (section 1 of the doc)."""
    if exact_source(idx) is not None:
        return "EXACT"
    f, _k = primary_role(idx)
    if f in OVERLAY_FACETS:
        return "NONE"
    if f == 2:
        return "CROP"
    raise Refusal("idx %d: facet %d has no class rule" % (idx, f))


def _calls_facing0() -> List[Tuple[int, int, int]]:
    return [(p, r, c) for p, _s, r, c in gpr.scene_calls(gpr.uniform_geo(1), gpr.DEFAULT_X, gpr.DEFAULT_Y, 0)]


def crop_call_col(run: int) -> int:
    """The walk call column used for a CROP run's rectangle: COLUMN_BASE if the walk calls it at the base
    row, otherwise the called column nearest COLUMN_BASE (lowest on a tie). J (run 9) has no col-5 call."""
    row = pp.ROW_BASE[run]
    cols = sorted({c for p, r, c in _calls_facing0() if p == run and r == row})
    if not cols:
        raise Refusal("walk has no call for run %s at row %d" % (RUN_LETTER[run], row))
    base = pp.COLUMN_BASE[run]
    return min(cols, key=lambda c: (abs(c - base), c))


def crop_rect(idx: int) -> Dict[str, Any]:
    """Geometry of one CROP piece: the PoR run region, the kept bottom rows, and the view rectangle."""
    f, k = primary_role(idx)
    run = ladder_run(k)
    w, h = P2_MAX[idx]
    rows_total = pp.ROW_COUNT[run] * cf.CELL
    cols_total = pp.COL_COUNT[run] * cf.CELL
    if w != cols_total:
        raise Refusal("idx %d: width %d differs from run %s width %d" % (idx, w, RUN_LETTER[run], cols_total))
    if not 0 < h <= rows_total:
        raise Refusal("idx %d: height %d does not fit run %s (%d rows)" % (idx, h, RUN_LETTER[run], rows_total))
    col = crop_call_col(run)
    drop = rows_total - h                      # keep the bottom rows (the cut_front rule, gfx-cut-front.md 1.3)
    y0 = cf.CELL * pp.ROW_BASE[run]
    x = cf.CELL * col
    y = y0 + drop
    return {"idx": idx, "facet": f, "depth": k, "run": RUN_LETTER[run], "run_index": run, "call_col": col,
            "region_rc": [pp.ROW_BASE[run], col, pp.ROW_COUNT[run], pp.COL_COUNT[run]],
            "dropped_px_rows": drop, "rect": [x, y, w, h],
            "cells_spanned_rows": [y // cf.CELL, (y + h - 1) // cf.CELL],
            "y_bearing": 0 if (y + PANE_OFF) % 2 == 0 else -1}


def mapping_rows() -> List[Dict[str, Any]]:
    """The 47-row table of section 1: role, class, PoR counterpart, source and flags. Pure data."""
    rows = []
    for idx in range(1, SET_PIECES + 1):
        f, k = primary_role(idx)
        cls = piece_class(idx)
        row: Dict[str, Any] = {"idx": idx, "facet": f, "depth": k,
                               "alias": ({"facet": WRAP_ALIASES[idx][0], "depth": WRAP_ALIASES[idx][1]}
                                         if idx in WRAP_ALIASES else None),
                               "far_cap_for_facets_2_to_4": idx <= 10,
                               "ladder_run": RUN_LETTER[ladder_run(k)], "class": cls,
                               "p2_size_s5": list(P2_S5[idx]), "p2_size_max": list(P2_MAX[idx])}
        if cls == "EXACT":
            src = exact_source(idx)
            if src == "gfx_cut_front":
                s = EXACT_FRONT[idx]
                row.update({"source": "gfx_cut_front.cut_slot, slice 0", "por_run": s["run"],
                            "rect": s["rect"], "flags": ["one-row crop (P2: crop 8 rows)" if idx <= 8
                                                         else "exact region (H/I)"]})
            else:
                letter, _side = EXACT_SIDE[idx][0], None
                rect = list(cs.run_rect(letter))
                row.update({"source": "gfx_cut_side.cut_slot, slice %d" % f, "por_run": letter,
                            "rect": rect, "flags": ["exact region", "A1 facet=slice, A2 side=index order"]})
        elif cls == "CROP":
            c = crop_rect(idx)
            row.update({"source": "new: gfx_wall_set.crop_rect, slice 2", "por_run": c["run"],
                        "rect": c["rect"], "region_rc": c["region_rc"],
                        "dropped_px_rows": c["dropped_px_rows"], "y_bearing": c["y_bearing"],
                        "cells_spanned_rows": c["cells_spanned_rows"],
                        "flags": ["sub-cell crop" if c["dropped_px_rows"] % cf.CELL else "whole-cell crop"]})
        else:
            row.update({"source": "none: P2 section 6 names facet %d as overlay" % f, "por_run": None,
                        "rect": None, "flags": ["PLACEHOLDER 8x1, band byte 45"]})
        rows.append(row)
    return rows


def mapping_markdown(rows: Sequence[Dict[str, Any]]) -> str:
    """The section-1 table as Markdown (printed for the doc; the doc is hand-written around it)."""
    lines = ["| idx | facet f | depth k | wrap alias | class | PoR counterpart | rect (x,y,w,h) in view | "
             "P2 size s5 / max | source |",
             "|---:|---:|---:|---|---|---|---|---|---|"]
    for r in rows:
        alias = "-" if r["alias"] is None else "f%d k=%d" % (r["alias"]["facet"], r["alias"]["depth"])
        if r["class"] == "NONE":
            por = "none (ladder run %s not used)" % r["ladder_run"]
            rect = "-"
        else:
            por = "run %s" % r["por_run"]
            rect = ",".join(str(v) for v in r["rect"])
        s5 = "%dx%d / %dx%d" % (r["p2_size_s5"][0], r["p2_size_s5"][1], r["p2_size_max"][0], r["p2_size_max"][1])
        lines.append("| %d | %d | %d | %s | %s | %s | %s | %s | %s |" % (
            r["idx"], r["facet"], r["depth"], alias, r["class"], por, rect, s5, r["source"]))
    return "\n".join(lines) + "\n"


def class_counts(rows: Sequence[Dict[str, Any]]) -> Dict[str, int]:
    out = {"EXACT": 0, "CROP": 0, "NONE": 0}
    for r in rows:
        out[r["class"]] += 1
    return out


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--print-map":
        rows_ = mapping_rows()
        print(mapping_markdown(rows_))
        print(json.dumps(class_counts(rows_)))
        sys.exit(0)
