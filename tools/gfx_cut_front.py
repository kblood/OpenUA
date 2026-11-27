#!/usr/bin/env python3
"""gfx_cut_front.py: cut FRUA facet-0 (front-wall) pieces from Pool of Radiance wall slices (task C2).

Status: PROTOTYPE, hypothesis-based. Binds no wall slot and no art; playable: false.
Mapping, evidence and assumptions: docs/gfx-cut-front.md (section 1, written before the cut).

Per FRUA facet-0 piece idx 1..10 (depth k = idx - 2, k = -1..8), the table in FRONT_ROWS gives:
  * the PoR run (tools/por_view_predict.py run index 0..9 = A..J) whose tiles are cut;
  * the walk call (row, col) whose footprint holds the run's art (the art is the same at every call);
  * the cut: the top cell row of the run's region is dropped for idx 1..8 (FRUA is one cell shorter);
  * the rectangle in the 88x88 view (pane pixel = screen pixel - 24).

Pixels: PoR EGA index v (0..15) -> FRUA byte 32 + v (the set's band base, gfx_view_assemble.set_palette).
An isolated run frame (gfx_por_region.render_slice) holds None (nothing drawn) or 0..15, and 13 (the key)
only where the run left nothing under it (gfx_por_region.paint). Both None and 13 become 255 (transparent).

Placement: a piece's blit is (top, left) = (8000 + X0/2, 8000 + Y0/2) with X0, Y0 the screen position of its
view rectangle (X0 = view x + 24). Bearings are written as 0. This follows gfx_view_assemble.place (jt1135,
scale 2). The bearing values are not in any table (docs/gfx-cut-front.md section 1.4).

CLI:
  python tools/gfx_cut_front.py --install DIR --area N --block B --record R --slot S --out DIR [--wall-id 1]
Writes under --out (new or empty, under a folder named data, outside the install):
  spec.json         the gfx_glib_writer spec (pixel rows, transparent flags, palette)
  cut_report.json   per piece: cut geometry, header, transparent count, validation diff counts
  perid/            one per-id override file (single set GLIB), written by gfx_glib_writer
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import gfx_glib_writer as gw  # noqa: E402
import gfx_por_region as g  # noqa: E402
import gfx_view_assemble as va  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
import por_view_predict as pp  # noqa: E402
import wall_extract as we  # noqa: E402

SCHEMA = "openua.gfx-cut-front"
SCHEMA_VERSION = 1
STATUS = "prototype-hypothesis"
TOOL = "tools/gfx_cut_front.py"
PANE_OFF = va.PANE_LO          # 24: screen = pane + 24 (boot.c:15520)
PANE = va.PANE_SIZE            # 88
CELL = g.CELL                  # 8
KEY = g.KEY                    # 13
TRANSPARENT = 255
BAND_BASE = 32                 # boot.c:13056-13080, gfx_view_assemble.set_palette
WALL_ID_DEFAULT = 1
EGA_PALETTE = [tuple(c) for c in ppd.EGA_STANDARD_PALETTE]
RUN_LETTER = "ABCDEFGHIJ"

# (idx, depth k, PoR run index, call column, cut_top rows dropped, FRUA s5 (h, w) from P2 section 4)
# The call row is the run's ROW_BASE (checked in cut_spec). Run index: A=0 ... J=9 (por_view_predict).
FRONT_ROWS: Tuple[Tuple[int, int, int, int, int, Tuple[int, int]], ...] = (
    (1, -1, 9, 4, 1, (8, 8)),       # J far cap; the col-4 call (J has no col-5 call)
    (2, 0, 0, 5, 1, (8, 8)),        # A far front
    (3, 1, 1, 4, 1, (24, 8)),       # B far left
    (4, 2, 2, 6, 1, (24, 8)),       # C far right
    (5, 3, 3, 4, 1, (24, 24)),      # D mid front
    (6, 4, 4, 2, 1, (56, 16)),      # E mid left
    (7, 5, 5, 7, 1, (56, 16)),      # F mid right
    (8, 6, 6, 2, 1, (56, 56)),      # G near front
    (9, 7, 7, 0, 0, (88, 16)),      # H near left   [ASSUME: idx 9 = H]
    (10, 8, 8, 9, 0, (88, 16)),     # I near right  [ASSUME: idx 10 = I]
)

# P2 table section 4, the 25-slot Mac-frame positions (X0, Y0) in screen pixels, for the consistency check.
TRACE_OBS: Dict[int, Tuple[Tuple[int, int], ...]] = {
    1: ((56, 64), (40, 64), (24, 64), (72, 64), (88, 64), (104, 64)),
    2: ((64, 64), (48, 64), (32, 64), (80, 64), (96, 64)),
    3: ((16, 56),),
    4: ((72, 56), (96, 56), (112, 56)),
    5: ((32, 56), (56, 56)),
    6: ((16, 40), (40, 40)),
    7: ((104, 40), (80, 40)),
    8: ((-16, 40), (96, 40)),
}


class Refusal(Exception):
    """A named refusal (exit 2)."""


def _calls_facing0() -> List[Tuple[int, int, int]]:
    """(run, row, col) of every walk call at facing 0, party (8, 8), uniform scene."""
    return [(p, r, c) for p, _s, r, c in g.scene_calls(g.uniform_geo(1), g.DEFAULT_X, g.DEFAULT_Y, 0)]


def cut_spec(idx: int, run: int, call_col: int, cut_top: int) -> Dict[str, Any]:
    """Geometry of one facet-0 piece: region, call, cut rows, header size and view rectangle. Checked against
    the walk (the call must exist) and the P2 size (checked by the caller)."""
    row_base = pp.ROW_BASE[run]
    call_row = row_base
    if (run, call_row, call_col) not in set(_calls_facing0()):
        raise Refusal("idx %d: walk has no call (run %s, row %d, col %d) at facing 0"
                      % (idx, RUN_LETTER[run], call_row, call_col))
    rows_keep = pp.ROW_COUNT[run] - cut_top
    h = CELL * rows_keep
    w = CELL * pp.COL_COUNT[run]
    y = CELL * (row_base + cut_top)
    x = CELL * call_col
    return {"idx": idx, "run": RUN_LETTER[run], "run_index": run, "call": [call_row, call_col],
            "region": [row_base, call_col, pp.ROW_COUNT[run], pp.COL_COUNT[run]],
            "cut_top_rows": cut_top, "rect": [x, y, w, h], "height": h, "width": w,
            "dropped_rows": [row_base + i for i in range(cut_top)]}


def all_specs() -> List[Dict[str, Any]]:
    out = []
    for idx, k, run, col, cut_top, _size in FRONT_ROWS:
        s = cut_spec(idx, run, col, cut_top)
        s["depth"] = k
        s["size_p2_s5"] = list(_size)
        out.append(s)
    return out


def check_geometry(specs: Sequence[Dict[str, Any]]) -> None:
    """The cut sizes must equal the P2 set-5 sizes (h, w) and the region minus the cut row (section 1.2)."""
    for s, (idx, _k, _run, _col, _cut, size) in zip(specs, FRONT_ROWS):
        if (s["height"], s["width"]) != size:
            raise Refusal("idx %d: cut size %dx%d differs from the P2 size %dx%d"
                          % (idx, s["width"], s["height"], size[1], size[0]))


def trace_consistency(specs: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """For every P2 trace position: its view row must equal the cut rect's top, and its view column must be a
    walk call column of the same run. Returns one record per trace position."""
    calls = _calls_facing0()
    out = []
    for s in specs:
        for (x0, y0) in TRACE_OBS.get(s["idx"], ()):
            vx, vy = x0 - PANE_OFF, y0 - PANE_OFF
            run_cols = sorted({c for p, _r, c in calls if p == s["run_index"]})
            col_ok = vx % CELL == 0 and vx // CELL in run_cols
            row_ok = vy == s["rect"][1]
            out.append({"idx": s["idx"], "trace_xy": [x0, y0], "view_xy": [vx, vy],
                        "col_is_walk_call": bool(col_ok), "row_matches_cut_top": bool(row_ok)})
    return out


def convert(v: Optional[int]) -> int:
    """PoR frame value -> FRUA piece byte. None and the key (13) are transparent (255). A run frame holds 13
    only where the run left nothing under it (gfx_por_region.paint), so it is transparent, not a colour."""
    if v is None or v == KEY:
        return TRANSPARENT
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 15:
        raise Refusal("PoR value %r is not 0..15, None or the key" % (v,))
    return BAND_BASE + v


def cut_from_frame(frame: Sequence[Sequence[Optional[int]]], spec: Dict[str, Any]) -> Tuple[int, int, List[List[int]]]:
    """(height, width, rows) of one piece cut from an 88x88 run frame at spec's rectangle."""
    x, y, w, h = spec["rect"]
    if not (0 <= x and 0 <= y and x + w <= PANE and y + h <= PANE):
        raise Refusal("idx %d: rect %r leaves the 88x88 view" % (spec["idx"], spec["rect"]))
    rows = [[convert(frame[y + r][x + c]) for c in range(w)] for r in range(h)]
    return h, w, rows


def blit_for(spec: Dict[str, Any]) -> Tuple[int, int]:
    """(top, left) jt114 arguments that place the piece at its view rectangle (gfx_view_assemble.place)."""
    x, y = spec["rect"][0], spec["rect"][1]
    x0, y0 = x + PANE_OFF, y + PANE_OFF
    if x0 % 2 or y0 % 2:
        raise Refusal("idx %d: screen position (%d, %d) is not an even blit origin" % (spec["idx"], x0, y0))
    # jt1135 at scale 2: X0 = (top - 8000) * 2 (gfx_view_assemble.piece_origin, boot.c:8827-8835).
    assert va.JT1135_SCALE_PLAY == 2
    return 8000 + x0 // 2, 8000 + y0 // 2


def reference_frame(frame: Sequence[Sequence[Optional[int]]], spec: Dict[str, Any]) -> List[List[Optional[int]]]:
    """The PoR run's pixels over the walk call's whole footprint (all region rows, including the dropped one),
    mapped to FRUA bytes, None elsewhere. Used by validate()."""
    row0, col0, rows, cols = spec["region"]
    ref: List[List[Optional[int]]] = [[None] * PANE for _ in range(PANE)]
    for r in range(rows):
        for c in range(cols):
            y = CELL * (row0 + r) + 0
            x = CELL * (col0 + c)
            for dy in range(CELL):
                for dx in range(CELL):
                    v = frame[y + dy][x + dx]
                    b = convert(v)
                    ref[y + dy][x + dx] = None if b == TRANSPARENT else b
    return ref


def validate(frame: Sequence[Sequence[Optional[int]]], spec: Dict[str, Any], piece_h: int, piece_w: int,
             rows: Sequence[Sequence[int]]) -> Dict[str, Any]:
    """Place the piece alone with gfx_view_assemble.place at its blit and compare the 88x88 pane with the
    PoR reference. Returns the diff count, the diff bbox and whether every diff lies in the dropped rows."""
    top, left = blit_for(spec)
    flat = bytes(v for row in rows for v in row)
    piece = va.Piece(piece_h, 0, 0, piece_w, 0xC5, flat)
    pane = va.new_pane()
    va.place(pane, piece, top, left)
    ref = reference_frame(frame, spec)
    diffs = [(r, c, pane[r][c], ref[r][c]) for r in range(PANE) for c in range(PANE) if pane[r][c] != ref[r][c]]
    dropped_view_rows = {CELL * rr + k for rr in spec["dropped_rows"] for k in range(CELL)}
    dropped_pixels = {(r, c) for r in dropped_view_rows for c in range(PANE)}
    in_dropped = sum(1 for r, c, _a, _b in diffs if (r, c) in dropped_pixels)
    dropped_drawn = sum(1 for r in dropped_view_rows for c in range(PANE)
                        if ref[r][c] is not None)
    if diffs:
        rs = [r for r, _c, _a, _b in diffs]
        cs = [c for _r, c, _a, _b in diffs]
        bbox = [min(cs), min(rs), max(cs), max(rs)]
    else:
        bbox = None
    return {"blit": [top, left], "pane_drawn": sum(1 for row in pane for v in row if v is not None),
            "ref_drawn": sum(1 for row in ref for v in row if v is not None),
            "diff_count": len(diffs), "diff_in_dropped_rows": in_dropped,
            "dropped_row_drawn_in_ref": dropped_drawn, "diff_bbox_xyXY": bbox,
            "all_diffs_in_dropped_rows": in_dropped == len(diffs)}


def cut_slot(install: Path, area: int, block: int, record: int, slot: int) -> Dict[str, Any]:
    """Cut the ten facet-0 pieces from one PoR wall slot, validate each one, and return the report."""
    if isinstance(slot, bool) or not isinstance(slot, int) or not 1 <= slot <= 15:
        raise Refusal("slot must be 1..15, not %r" % (slot,))
    set_slot = (slot - 1) // g.SLOTS_PER_SET + 1
    slice_no = (slot - 1) % g.SLOTS_PER_SET
    rep = g.slice_report(install, area, block, record, set_slot, slice_no)
    frames = rep["frames"]
    specs = all_specs()
    check_geometry(specs)
    pieces = []
    for s in specs:
        frame = frames[s["run_index"]]
        h, w, rows = cut_from_frame(frame, s)
        flat = [v for row in rows for v in row]
        transparent = sum(1 for v in flat if v == TRANSPARENT)
        val = validate(frame, s, h, w, rows)
        top, left = blit_for(s)
        pieces.append({**s, "height": h, "width": w, "y_bearing": 0, "x_bearing": 0,
                       "rows": rows, "transparent_count": transparent,
                       "opaque_count": len(flat) - transparent, "blit_top_left": [top, left],
                       "validation": val})
    return {"slot": slot, "set": set_slot, "slice": slice_no, "walldef_info": rep["info"],
            "pieces": pieces, "trace_consistency": trace_consistency(specs)}


def build_set_bytes(report: Dict[str, Any]) -> bytes:
    """One set GLIB (tag TILE): item 0 = the EGA stand-in palette at first_col 32, entries 1.. = pieces idx 1..10."""
    pieces = [gw.encode_piece(p["height"], p["y_bearing"], p["x_bearing"], p["width"], p["rows"],
                              transparent=True) for p in report["pieces"]]
    return gw.build_set(pieces, (BAND_BASE, EGA_PALETTE))


def spec_json(report: Dict[str, Any], wall_id: int) -> Dict[str, Any]:
    return {"sets": [{
        "id": wall_id,
        "palette": {"first_col": BAND_BASE, "colors": [list(c) for c in EGA_PALETTE]},
        "pieces": [{"height": p["height"], "y_bearing": p["y_bearing"], "x_bearing": p["x_bearing"],
                    "pixels": p["rows"], "transparent": True} for p in report["pieces"]],
    }]}


def readback(path: Path, report: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Read the per-id file back with tools/wall_extract.piece and compare each piece with the cut. The file is
    a single set GLIB (entry 0 = palette, entries 1.. = pieces), so the whole file is the set buffer."""
    data = Path(path).read_bytes()
    out = []
    for p in report["pieces"]:
        idx = p["idx"]
        got = we.piece(data, idx)
        want = [v for row in p["rows"] for v in row]
        ok = (got is not None and got["h"] == p["height"] and got["w"] == p["width"]
              and got["yb"] == p["y_bearing"] and got["xb"] == p["x_bearing"]
              and list(got["px"][:p["height"] * p["width"]]) == want)
        out.append({"idx": idx, "readback_match": bool(ok)})
    return out


def write_outputs(install: Path, area: int, block: int, record: int, slot: int, out: Path,
                  wall_id: int = WALL_ID_DEFAULT) -> Dict[str, Any]:
    if not 1 <= wall_id <= 16:
        raise Refusal("wall id must be 1..16, not %r" % (wall_id,))
    g._check_out(out, install)
    rep = cut_slot(install, area, block, record, slot)
    out.mkdir(parents=True, exist_ok=True)
    spec = spec_json(rep, wall_id)
    (out / "spec.json").write_text(json.dumps(spec, indent=1) + "\n", encoding="utf-8", newline="\n")
    set_bytes = build_set_bytes(rep)
    written = gw.write_per_id_dir([set_bytes], [wall_id], out / "perid", digit=1, ext=".ctl")
    rb = readback(written[0], rep)
    for p, r in zip(rep["pieces"], rb):
        p["readback_match"] = r["readback_match"]
    summary = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
        "playable": False, "binds_wall_slot": False,
        "area": area, "walldef_block": block, "record": record, "wall_slot": slot,
        "set": rep["set"], "slice": rep["slice"], "wall_id": wall_id,
        "walldef_info": rep["walldef_info"],
        "per_id_files": [str(Path(w).name) for w in written],
        "pieces": [{k: v for k, v in p.items() if k != "rows"} for p in rep["pieces"]],
        "trace_consistency": rep["trace_consistency"],
    }
    (out / "cut_report.json").write_text(json.dumps(summary, indent=1, sort_keys=True) + "\n",
                                         encoding="utf-8", newline="\n")
    return summary


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read only")
    ap.add_argument("--area", type=int, required=True)
    ap.add_argument("--block", type=int, required=True)
    ap.add_argument("--record", type=int, default=0)
    ap.add_argument("--slot", type=int, required=True, help="GEO wall slot 1..15")
    ap.add_argument("--out", type=Path, required=True, help="new or empty folder under data/")
    ap.add_argument("--wall-id", type=int, default=WALL_ID_DEFAULT, help="per-id wall id 1..16 (default 1)")
    args = ap.parse_args(argv)
    try:
        doc = write_outputs(args.install, args.area, args.block, args.record, args.slot, args.out,
                            wall_id=args.wall_id)
    except (Refusal, g.Refusal, pp.Refusal, ValueError, OSError) as exc:
        print("gfx_cut_front: refused: %s" % exc, file=sys.stderr)
        return 2
    worst = max(p["validation"]["diff_count"] for p in doc["pieces"])
    print("gfx_cut_front: area %d block %d record %d slot %d (set %d slice %d): cut %d pieces, "
          "max pane diff %d; wrote spec.json, cut_report.json, perid/. Prototype, playable: false."
          % (args.area, args.block, args.record, args.slot, doc["set"], doc["slice"], len(doc["pieces"]), worst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
