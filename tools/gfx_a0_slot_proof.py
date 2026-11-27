#!/usr/bin/env python3
"""Status: STATIC PROOF, one PoR wall slot, hypothesis. Records no port result. playable: false.

Task A0 of G-ART (docs/gfx-a0-slot-proof.md). For ONE PoR wall slot of one WALLDEF record:

  1. Cut the slot's FRUA pieces with the existing cutters:
       facet-0 front/near pieces idx 1..10 (tools/gfx_cut_front.py, runs J..I) and
       side pieces H/I (tools/gfx_cut_side.py), which the cutter places under facet = slice (A1).
  2. Assemble FRUA first-person views from those pieces (tools/gfx_view_assemble.py place()) at
     the anchors the cutters record, for a few geometries built from the walk's own runs:
       V1 straight corridor (all ten runs), V2 front wall at depth 3 (run D), V3 the four front
       runs J, A, D, G, V4 nearest side pair H+I (two FRUA sources), V5 side pair B+C, V6 side pair E+F.
  3. Compare each FRUA view pixel by pixel with the PoR reference for the same geometry: the
     renderer's walk (tools/gfx_por_region.py: the same walk and paint rule that reproduces the
     captured views of this block) restricted to the view's runs. Writes PoR | FRUA | diff PNGs.
  4. List every FRUA piece index 1..47 with its facet and depth labels, the PoR source that
     provides it (if any) and the reason it has none.

Read-only on the install. Writes only under --out, which must be a new or empty folder under a
folder named "data" and outside the install. Stdlib plus the tools named above.

Usage:
  python tools/gfx_a0_slot_proof.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/gfx-a0

Labels used in the output: MEAS (measured by this run), ASSUME (an assumption, named in the table),
UNKNOWN (not established). Exit codes: 0 ok; 2 refused.
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import zlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import gfx_cut_front as gcf  # noqa: E402
import gfx_cut_side as gcs  # noqa: E402
import gfx_por_region as gpr  # noqa: E402
import gfx_view_assemble as gva  # noqa: E402
import por_view_predict as pp  # noqa: E402

SCHEMA = "openua.gfx-a0-slot-proof"
SCHEMA_VERSION = 1
STATUS = "static-proof-hypothesis"
TOOL = "tools/gfx_a0_slot_proof.py"
DEFAULT_INSTALL = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD")
DEFAULT_AREA = 2
DEFAULT_BLOCK = 1      # WALLDEF2.DAX block for set 3 of GEO2.DAX/20 (data/work/por-survey/render-synth-a-GEO2_20.md)
DEFAULT_RECORD = 0
DEFAULT_SLOT = 14      # solid (flag 0), 240 of 1000 edge references in GEO2.DAX/20 (MEAS, see the doc)
PANE = gva.PANE_SIZE   # 88
CELL = gpr.CELL        # 8
TRANSPARENT = 255
PALETTE_BASE = 32      # FRUA band base (gfx_cut_front.BAND_BASE, boot.c:13056-13080)
BACK_RGB = (48, 48, 48)
PNG_SCALE = 3
GAP = 6
NEAR_BASE = (2, 12, 21, 30, 39)   # geometry doc finding 3 (docs/gfx-frua-piece-geometry.md)
SET_PIECES = 47

# Run index (gfx_por_region RUN_LETTERS "ABCDEFGHIJ") -> run letter.
RUN_OF = {p: gpr.RUN_LETTERS[p] for p in range(10)}

# Geometries (views). runs are run indices (A=0 .. J=9). frua: which cut supplies the pieces.
VIEWS: List[Dict[str, Any]] = [
    {"id": "V1-corridor", "title": "straight corridor: all ten runs (uniform wall)",
     "runs": tuple(range(10)), "frua": "front"},
    {"id": "V2-front-depth3", "title": "front wall at depth 3 (run D, idx 5)",
     "runs": (3,), "frua": "front"},
    {"id": "V3-front-ladder", "title": "front walls J, A, D, G (idx 1, 2, 5, 8)",
     "runs": (9, 0, 3, 6), "frua": "front"},
    {"id": "V4-side-HI-front-cut", "title": "nearest side pair H+I from the front cut (idx 9, 10)",
     "runs": (7, 8), "frua": "front"},
    {"id": "V4b-side-HI-side-cut", "title": "nearest side pair H+I from the side cut (idx 37, 38, facet 3 under A1)",
     "runs": (7, 8), "frua": "side"},
    {"id": "V5-side-BC", "title": "side pair B+C (idx 3, 4)", "runs": (1, 2), "frua": "front"},
    {"id": "V6-side-EF", "title": "side pair E+F (idx 6, 7)", "runs": (4, 5), "frua": "front"},
]

CLASSES = ("match", "both_transparent", "colour_mismatch", "missing_in_frua", "extra_in_frua")
MISMATCH = ("colour_mismatch", "missing_in_frua", "extra_in_frua")
PANEL_RGB = {
    "match": (90, 90, 90),
    "both_transparent": (0, 0, 0),
    "colour_mismatch": (255, 255, 0),
    "missing_in_frua": (255, 0, 0),
    "extra_in_frua": (0, 128, 255),
}


class Refusal(Exception):
    pass


# ---------------------------------------------------------------- pure helpers (tested)

def facet_table() -> Dict[int, List[Tuple[int, int]]]:
    """idx -> [(facet, depth)] from the geometry doc's near rule idx = base_f + k, k = -1..8 (MEAS of the
    doc's table, not of the engine). Wrap indices 20, 29, 38 appear under two facets."""
    out: Dict[int, List[Tuple[int, int]]] = {i: [] for i in range(1, SET_PIECES + 1)}
    for f, base in enumerate(NEAR_BASE):
        for k in range(-1, 9):
            i = base + k
            if 1 <= i <= SET_PIECES:
                out[i].append((f, k))
    return out


def por_value(v: Optional[int]) -> Optional[int]:
    """PoR frame value -> index 0..15, or None for nothing drawn and for the key 13 (gfx_por_region)."""
    if v is None or v == gpr.KEY:
        return None
    return v


def frua_value(b: Optional[int]) -> Optional[int]:
    """FRUA pane byte -> index 0..15, or None for not drawn / transparent 255."""
    if b is None or b == TRANSPARENT:
        return None
    if not PALETTE_BASE <= b < PALETTE_BASE + 16:
        raise Refusal(f"FRUA pane byte {b} is outside the 16-colour band {PALETTE_BASE}..{PALETTE_BASE + 15}")
    return b - PALETTE_BASE


def classify(por: Optional[int], frua: Optional[int]) -> str:
    """One pixel: compare a PoR frame value with a FRUA pane byte, both normalised to index or None."""
    p, f = por_value(por), frua_value(frua)
    if p is None and f is None:
        return "both_transparent"
    if p is None:
        return "extra_in_frua"
    if f is None:
        return "missing_in_frua"
    return "match" if p == f else "colour_mismatch"


def dropped_pixel_rows(dropped_cell_rows: Sequence[int]) -> set:
    """Pixel rows of the pane that lie in the given cell rows (the top rows the front cut drops)."""
    return {CELL * r + k for r in dropped_cell_rows for k in range(CELL)}


def diff_frames(por: Sequence[Sequence[Optional[int]]], pane: Sequence[Sequence[Optional[int]]],
                dropped_rows: set) -> Dict[str, Any]:
    """Pixel-by-pixel comparison over the 88x88 pane. Returns counts per class, the total of mismatches,
    mismatches inside the dropped pixel rows, the bbox of mismatches, and the drawn counts."""
    counts = {c: 0 for c in CLASSES}
    in_dropped = 0
    xs: List[int] = []
    ys: List[int] = []
    for y in range(PANE):
        for x in range(PANE):
            cls = classify(por[y][x], pane[y][x])
            counts[cls] += 1
            if cls in MISMATCH:
                xs.append(x)
                ys.append(y)
                if y in dropped_rows:
                    in_dropped += 1
    total = sum(counts[c] for c in MISMATCH)
    bbox = [min(xs), min(ys), max(xs), max(ys)] if xs else None
    por_drawn = sum(1 for row in por for v in row if por_value(v) is not None)
    frua_drawn = sum(1 for row in pane for v in row if frua_value(v) is not None)
    return {"counts": counts, "total_diff": total, "diff_in_dropped_rows": in_dropped,
            "diff_bbox_xyXY": bbox, "por_opaque": por_drawn, "frua_opaque": frua_drawn}


def _por_rgb(v: Optional[int]) -> Tuple[int, int, int]:
    p = por_value(v)
    return BACK_RGB if p is None else tuple(gpr.EGA_RGB[p])


def _frua_rgb(b: Optional[int]) -> Tuple[int, int, int]:
    f = frua_value(b)
    return BACK_RGB if f is None else tuple(gpr.EGA_RGB[f])


def _diff_rgb(por: Optional[int], frua: Optional[int]) -> Tuple[int, int, int]:
    return PANEL_RGB[classify(por, frua)]


def _chunk(tag: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)


def encode_png(width: int, height: int, rows: Sequence[bytes]) -> bytes:
    raw = b"".join(b"\x00" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b""))


def side_by_side_png(por: Sequence[Sequence[Optional[int]]], pane: Sequence[Sequence[Optional[int]]],
                     scale: int = PNG_SCALE) -> bytes:
    """PoR | FRUA | diff, each 88x88 at `scale`, separated by a white gap."""
    panels = [
        [[_por_rgb(por[y][x]) for x in range(PANE)] for y in range(PANE)],
        [[_frua_rgb(pane[y][x]) for x in range(PANE)] for y in range(PANE)],
        [[_diff_rgb(por[y][x], pane[y][x]) for x in range(PANE)] for y in range(PANE)],
    ]
    gap = bytes([255, 255, 255]) * GAP
    rows: List[bytes] = []
    for y in range(PANE):
        scaled = []
        for pan in panels:
            line = bytearray()
            for x in range(PANE):
                line += bytes(pan[y][x]) * scale
            scaled.append(bytes(line))
        for _ in range(scale):
            rows.append(scaled[0] + gap + scaled[1] + gap + scaled[2])
    width = 3 * PANE * scale + 2 * GAP
    return encode_png(width, PANE * scale, rows)


# ---------------------------------------------------------------- cutting and assembly

def _piece_from_rows(rows: Sequence[Sequence[int]]) -> gva.Piece:
    h = len(rows)
    w = len(rows[0]) if h else 0
    return gva.Piece(h, 0, 0, w, 0, bytes(v for row in rows for v in row))


def _por_view(tables, banks, calls, slot: int, runs: Sequence[int]) -> List[List[Optional[int]]]:
    """The PoR walk restricted to the calls of `runs` (one slot), painted with the renderer's rule."""
    rs = frozenset(runs)
    seq = gpr.cell_draws(calls, tables, keep=lambda p, s: p in rs and s == slot)
    frame, _ = gpr.paint(seq, banks, None)
    return frame


def _dropped_for(front_by_idx: Dict[int, Dict[str, Any]], idxs: Sequence[int]) -> set:
    rows: List[int] = []
    for i in idxs:
        rows.extend(front_by_idx[i]["dropped_rows"])
    return dropped_pixel_rows(rows)


def build_front_pieces(front: Dict[str, Any]) -> Dict[int, Tuple[gva.Piece, int, int]]:
    """idx -> (piece, run index, cut_top_rows). The piece is the cut; its position comes from the walk calls."""
    out = {}
    for p in front["pieces"]:
        out[p["idx"]] = (_piece_from_rows(p["rows"]), p["run_index"], p["cut_top_rows"])
    return out


def build_side_pieces(side: Dict[str, Any]) -> Dict[int, Tuple[gva.Piece, int, int]]:
    out = {}
    for row in side["mapping"]:
        i = row["idx"]
        out[i] = (gva.Piece.from_bytes(side["cut"][i]), gpr.RUN_LETTERS.index(row["run"]), 0)
    return out


def assemble(pieces: Dict[int, Tuple[gva.Piece, int, int]], idxs: Sequence[int],
             calls: Sequence[Tuple[int, int, int, int]], slot: int, runs: Sequence[int]
             ) -> Tuple[List[List[Optional[int]]], int]:
    """Blit every chosen piece at every walk call of its run, in walk order (the FRUA trace does the same:
    one piece, several blits, e.g. idx 1 at six positions in docs/gfx-frua-piece-geometry.md).

    Position of a call (row, col) of run r: the piece's top-left is (8*col, 8*(row + cut_top)) in the pane,
    because the cut's region origin is the walk call (gfx_cut_front.cut_spec: region = (row_base, call_col)).
    Returns (pane, number of blits)."""
    wanted: Dict[int, int] = {}
    for i in idxs:
        wanted[pieces[i][1]] = i
    pane = gva.new_pane()
    blits = 0
    for p, s, row, col in calls:
        if s != slot or p not in runs:
            continue
        if row != pp.ROW_BASE[p]:
            raise Refusal(f"walk call of run {gpr.RUN_LETTERS[p]} at row {row}; the cut assumes row {pp.ROW_BASE[p]}")
        i = wanted[p]
        piece, _run, cut_top = pieces[i]
        x = CELL * col
        y = CELL * (row + cut_top)
        top, left = gcs.pane_anchor((x, y, 0, 0))
        gva.place(pane, piece, top, left)
        blits += 1
    return pane, blits


# ---------------------------------------------------------------- run

def run_proof(install: Path, area: int, block: int, record: int, slot: int) -> Dict[str, Any]:
    if isinstance(slot, bool) or not isinstance(slot, int) or not 1 <= slot <= 15:
        raise Refusal(f"--slot must be a GEO wall slot 1..15, not {slot!r}")
    set_slot = (slot - 1) // gpr.SLOTS_PER_SET + 1
    slice_no = (slot - 1) % gpr.SLOTS_PER_SET
    front = gcf.cut_slot(install, area, block, record, slot)
    side = gcs.cut_slot(install, area, block, record, slot)
    tables, banks, info = gpr.slice_inputs(install, area, block, record, set_slot)
    calls = gpr.scene_calls(gpr.uniform_geo(slot), gpr.DEFAULT_X, gpr.DEFAULT_Y, gpr.DEFAULT_FACING)

    front_by_idx = {p["idx"]: p for p in front["pieces"]}
    run_to_idx = {p["run_index"]: p["idx"] for p in front["pieces"]}
    fpieces = build_front_pieces(front)
    spieces = build_side_pieces(side)
    side_idx_by_run = {gpr.RUN_LETTERS.index(m["run"]): m["idx"] for m in side["mapping"]}

    views = []
    for v in VIEWS:
        runs = v["runs"]
        por = _por_view(tables, banks, calls, slot, runs)
        if v["frua"] == "front":
            idxs = sorted(run_to_idx[r] for r in runs)
            pieces = fpieces
            dropped = _dropped_for(front_by_idx, idxs)
        else:
            idxs = sorted(side_idx_by_run[r] for r in runs)
            pieces = spieces
            dropped = set()
        pane, blits = assemble(pieces, idxs, calls, slot, runs)
        d = diff_frames(por, pane, dropped)
        views.append({"id": v["id"], "title": v["title"], "runs": [RUN_OF[r] for r in runs],
                      "frua_source": v["frua"], "frua_idx": idxs, "frua_blits": blits,
                      "walk_calls": sum(1 for p, s, _r, _c in calls if s == slot and p in runs),
                      "dropped_pixel_rows": sorted(dropped), "por": por, "pane": pane, **d})

    coverage = coverage_table(run_to_idx, side["mapping"], front_by_idx, slice_no)
    return {"slot": slot, "set": set_slot, "slice": slice_no, "walldef": info_clean(info),
            "front_pieces": [front_piece_row(p) for p in front["pieces"]],
            "side_pieces": [{"idx": m["idx"], "run": m["run"], "facet_under_A1": m["facet"],
                             "rect": m["rect"]} for m in side["mapping"]],
            "side_validation": jsonable(side["validation"]),
            "views": views, "coverage": coverage}


def info_clean(info: Dict[str, Any]) -> Dict[str, Any]:
    return {k: info[k] for k in sorted(info) if k in ("walldef_file", "walldef_block", "record", "set",
                                                       "bank_block", "record_sha256", "bank_file",
                                                       "bank_status", "naming")}


def front_piece_row(p: Dict[str, Any]) -> Dict[str, Any]:
    return {"idx": p["idx"], "run": p["run"], "depth": p["depth"], "size_hw": [p["height"], p["width"]],
            "dropped_cell_rows": p["dropped_rows"], "blit_top_left": p["blit_top_left"],
            "cutter_check_diff": p["validation"]["diff_count"],
            "cutter_check_in_dropped": p["validation"]["diff_in_dropped_rows"]}


def jsonable(x: Any) -> Any:
    return json.loads(json.dumps(x, default=str))


def coverage_table(run_to_idx: Dict[int, int], side_mapping: Sequence[Dict[str, Any]],
                   front_by_idx: Dict[int, Dict[str, Any]], slice_no: int) -> List[Dict[str, Any]]:
    """Every FRUA index 1..47 with its facet/depth labels, its PoR source for this slot (if any) and the reason
    it has none. The sources are exactly the cuts made above; everything else is listed with a reason."""
    fmap = facet_table()
    front_src = {i: RUN_OF[r] for r, i in run_to_idx.items()}
    side_src = {m["idx"]: (m["run"], m["facet"]) for m in side_mapping}
    side_ids = ", ".join(str(m["idx"]) for m in side_mapping)
    rows = []
    for i in range(1, SET_PIECES + 1):
        labels = fmap[i]
        label_txt = "; ".join(f"f{f} k={k}" for f, k in labels) or "none"
        if i in front_src:
            src = f"front cut, run {front_src[i]} (facet 0, validated)"
            reason = ""
            if i <= 8:
                src += "; top cell row dropped"
            status = "SOURCED"
        elif i in side_src:
            run, facet = side_src[i]
            src = f"side cut, run {run} (cut under facet {facet}, A1)"
            reason = ""
            status = "SOURCED"
        else:
            src = "none"
            status = "NO SOURCE"
            reason = _reason(i, labels, slice_no, side_ids)
        rows.append({"idx": i, "labels": label_txt, "status": status, "source": src, "reason": reason})
    return rows


def _reason(i: int, labels: Sequence[Tuple[int, int]], slice_no: int, side_ids: str) -> str:
    facets = sorted({f for f, _k in labels})
    parts = []
    for f in facets:
        if f == 1:
            parts.append(f"facet 1 needs slice 1 (A1); this slot is slice {slice_no}, and the front cutter writes facet 0 only")
        elif f == 2:
            parts.append("facet 2 is slice 2 under A1, and the side cutter refuses slice 2 (no exact side piece); "
                         "the front cutter makes no facet-2 piece; some set-5 sizes are not whole 8-px cells "
                         "(e.g. idx 22 is 8x15), so no run-region crop is exact")
        elif f == 3:
            parts.append("facet 3 near k=0..6: the front cutter makes no facet-3 piece; set-5 sizes include "
                         "non-multiples of 8 (e.g. idx 30 is 8x6, idx 33 is 24x17), so the facet-0 crop rule "
                         "does not apply (docs/gfx-frua-piece-geometry.md section 4); only the H/I pair k=7,8 is cut")
        elif f == 4:
            parts.append("facet 4 needs slice 4; this slot is slice %d; the front cutter writes facet 0 only" % slice_no)
        elif f == 0:
            parts.append("facet 0 is cut for idx 1..10 only")
    if i in (19, 20):
        parts.append(f"the H/I art of this slot is cut (idx {side_ids}) but A1 files it under facet {slice_no}, not facet 1")
    if i in (29, 38):
        parts.append("wrap index: the same piece also belongs to the next facet")
    return "; ".join(parts)


def write_outputs(rep: Dict[str, Any], out: Path) -> Dict[str, str]:
    out.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, str] = {}
    for v in rep["views"]:
        name = f"{v['id']}.png"
        p = out / name
        p.write_bytes(side_by_side_png(v["por"], v["pane"]))
        paths[v["id"]] = str(p.resolve())
    public = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
              "playable": False, "binds_wall_slot": False,
              "slot": rep["slot"], "set": rep["set"], "slice": rep["slice"], "walldef": rep["walldef"],
              "front_pieces": rep["front_pieces"], "side_pieces": rep["side_pieces"],
              "side_validation": rep["side_validation"],
              "views": [{k: v[k] for k in v if k not in ("por", "pane")} for v in rep["views"]],
              "coverage": rep["coverage"], "pngs": {k: Path(p).name for k, p in paths.items()}}
    (out / "a0_report.json").write_text(json.dumps(public, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (out / "a0_diff_table.md").write_text(diff_table_md(rep), encoding="utf-8")
    (out / "a0_coverage_table.md").write_text(coverage_md(rep), encoding="utf-8")
    return paths


def diff_table_md(rep: Dict[str, Any]) -> str:
    lines = ["| view | FRUA source | FRUA idx | PoR opaque px | FRUA opaque px | diff px | missing in FRUA | "
             "extra in FRUA | colour mismatch | diff in dropped rows | diff bbox (x0,y0,x1,y1) |",
             "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for v in rep["views"]:
        c = v["counts"]
        bb = "-" if v["diff_bbox_xyXY"] is None else ",".join(str(x) for x in v["diff_bbox_xyXY"])
        lines.append(f"| {v['id']} | {v['frua_source']} | {','.join(map(str, v['frua_idx']))} | {v['por_opaque']} | "
                     f"{v['frua_opaque']} | {v['total_diff']} | {c['missing_in_frua']} | {c['extra_in_frua']} | "
                     f"{c['colour_mismatch']} | {v['diff_in_dropped_rows']} | {bb} |")
    return "\n".join(lines) + "\n"


def coverage_md(rep: Dict[str, Any]) -> str:
    lines = ["| idx | facet, depth (geometry doc) | status | PoR source | reason |", "|---:|---|---|---|---|"]
    for r in rep["coverage"]:
        lines.append(f"| {r['idx']} | {r['labels']} | {r['status']} | {r['source']} | {r['reason']} |")
    n_src = sum(1 for r in rep["coverage"] if r["status"] == "SOURCED")
    lines.append("")
    lines.append(f"Sourced: {n_src} of {SET_PIECES}. No source: {SET_PIECES - n_src}.")
    return "\n".join(lines) + "\n"


def _check_out(out: Path, install: Path) -> None:
    if "data" not in [p.lower() for p in out.resolve().parts]:
        raise Refusal(f"--out must be under a folder named data, not {out}")
    if _is_within(out.resolve(), install.resolve()):
        raise Refusal("--out must not be inside the install folder")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Refusal("--out must be a new or empty folder")


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, default=Path(DEFAULT_INSTALL),
                    help="Pool of Radiance install folder; read-only")
    ap.add_argument("--area", type=int, default=DEFAULT_AREA, help="game area digit (default 2)")
    ap.add_argument("--block", type=int, default=DEFAULT_BLOCK, help="WALLDEF block for the slot's set (default 1)")
    ap.add_argument("--record", type=int, default=DEFAULT_RECORD, help="WALLDEF record in the block (default 0)")
    ap.add_argument("--slot", type=int, default=DEFAULT_SLOT, help="GEO wall slot 1..15 (default 14)")
    ap.add_argument("--out", type=Path, required=True, help="new or empty folder under a folder named data")
    args = ap.parse_args(argv)
    try:
        _check_out(args.out, args.install)
        rep = run_proof(args.install, args.area, args.block, args.record, args.slot)
        paths = write_outputs(rep, args.out)
    except (Refusal, gcf.Refusal, gcs.Refusal, gpr.Refusal) as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    for v in rep["views"]:
        print(f"{v['id']}: diff {v['total_diff']} (missing {v['counts']['missing_in_frua']}, "
              f"extra {v['counts']['extra_in_frua']}, colour {v['counts']['colour_mismatch']}) -> {paths[v['id']]}")
    print(f"tables: {(args.out / 'a0_diff_table.md').resolve()}")
    print(f"tables: {(args.out / 'a0_coverage_table.md').resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
