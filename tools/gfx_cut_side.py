#!/usr/bin/env python3
"""PoR side-wall cutter: FRUA side pieces 9, 10, 19, 20, 37, 38, 46, 47 from PoR H/I runs (task C3).

Mapping and assumptions: docs/gfx-cut-side.md, section 1 (A1 facet = slice, A2 side = index order, A4 palette,
A5 placement anchor, A6 bearings, A7 partial set). Every row is flagged there; nothing here is a verified binding.

For one PoR wall slot (area, WALLDEF block, record, slot):
  1. gfx_por_region.render_slice renders run H (left near) and run I (right near) in isolation.
  2. Each run is cropped to its 16x88 pane rectangle (x 0 or 72, y 0). Paint rule (gfx_por_region.paint):
     an opaque index 0..15 becomes FRUA CLUT 32+i; a transparent pixel (None: nothing drawn, or KEY 13 with nothing
     under it in the isolated layer) becomes 255.
  3. Header: height 88, width 16, y and x bearings 0 (geometry doc table, every 88-high piece has bearings 0).
     Placement is carried by the blit anchor (top, left) of gfx_view_assemble.place, not by the bearings.
  4. A spec JSON is written, and gfx_glib_writer writes one per-id set file into OUT/per_id/. The file is read
     back with wall_extract.piece and compared with the cut.
  5. Validation: the cut pieces are placed with gfx_view_assemble.assemble_view and compared, palette-mapped
     (index -> EGA RGB on both sides), with the PoR uniform-scene frame over the two side rectangles.

CLI:
    python tools/gfx_cut_side.py --install DIR --area N --block B --record R --slot S --out DIR
OUT must be under a folder named data, and must be new or empty. It must not be inside the install.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

import gfx_glib_writer as gw          # noqa: E402
import gfx_por_region as gpr          # noqa: E402
import gfx_view_assemble as gva       # noqa: E402
import wall_extract as we             # noqa: E402

SCHEMA = "openua.gfx-cut-side"
SCHEMA_VERSION = 1
STATUS = "prototype"
TOOL = "tools/gfx_cut_side.py"
STATEMENT = ("Prototype side-wall cut from PoR H/I runs. Mapping assumptions A1-A8 in docs/gfx-cut-side.md. "
             "Not a verified binding; not for installation; playable: false.")

PALETTE_BASE = 32          # FRUA CLUT base for wall pieces (boot.c:12429 g_cw_base[0]); byte v -> entry v-32
TRANSPARENT = 255          # gfx_glib_writer.TRANSPARENT_INDEX
PANE_HEIGHT = 88
SIDE_WIDTH = 16
WALL_ID_PLACEHOLDER = 1    # A8: no repo document maps a PoR slot to a FRUA wall id
SET_PIECES = 47            # idx 1..47 (item 0 is the palette)
BLIT_TOP_BASE = 8000       # jt1135 pivot (boot.c:8825-8835)

# (FRUA idx, facet = PoR slice under A1, PoR run letter, side under A2, geometry-doc depth label)
# The depth label is the geometry doc's, kept for reference only; it is not used to place anything.
EXACT_MAP: Tuple[Tuple[int, int, str, str, int], ...] = (
    (9, 0, "H", "left", 7),
    (10, 0, "I", "right", 8),
    (19, 1, "H", "left", 7),
    (20, 1, "I", "right", 8),
    (37, 3, "H", "left", 7),
    (38, 3, "I", "right", 8),
    (46, 4, "H", "left", 7),
    (47, 4, "I", "right", 8),
)
# The pane rectangle each side run must have, (x, y, w, h). Checked against gfx_por_region.run_rectangles().
EXPECTED_RECT = {"H": (0, 0, 16, 88), "I": (72, 0, 16, 88)}
SIDE_RUNS = ("H", "I")


class Refusal(Exception):
    """A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Mapping and geometry
# ---------------------------------------------------------------------------

def run_rect(letter: str) -> Tuple[int, int, int, int]:
    """Pane rectangle (x, y, w, h) of run `letter`, from the renderer's run table (cell * 8 pixels)."""
    if letter not in SIDE_RUNS:
        raise Refusal(f"only side runs H and I are cut, not {letter!r}")
    for r in gpr.run_rectangles():
        if r["run"] == letter:
            rect = (r["col_base"] * gpr.CELL, r["row_base"] * gpr.CELL,
                    r["cols"] * gpr.CELL, r["rows"] * gpr.CELL)
            if rect != EXPECTED_RECT[letter]:
                raise Refusal(f"run {letter} rectangle {rect} differs from the documented {EXPECTED_RECT[letter]}")
            return rect
    raise Refusal(f"no run {letter!r} in gfx_por_region.run_rectangles()")


def mapping_for_slice(slice_no: int) -> List[Dict[str, Any]]:
    """The EXACT_MAP rows whose facet (A1: slice) is slice_no. Slices with no exact side piece raise a Refusal."""
    rows = [dict(idx=i, facet=f, run=r, side=s, depth_label=d, rect=list(run_rect(r)))
            for i, f, r, s, d in EXACT_MAP if f == slice_no]
    if not rows:
        raise Refusal(f"slice {slice_no} (facet {slice_no}) has no exact side piece in the table (docs/gfx-cut-side.md 1.1)")
    return rows


def pane_anchor(rect: Tuple[int, int, int, int]) -> Tuple[int, int]:
    """(top, left) jt114 arguments that place a piece with bearings 0 at pane (x, y).

    Screen = pane + 24 (the pane hole, boot.c:15520). jt1135 doubles (scale 2): screen = 2 * (arg - 8000).
    For x = 0 this gives top 8012, the constant boot.c:15476 passes to jt199."""
    x, y = rect[0], rect[1]
    sx, sy = gva.PANE_LO + x, gva.PANE_LO + y
    if sx % gva.JT1135_SCALE_PLAY or sy % gva.JT1135_SCALE_PLAY:
        raise Refusal("pane offset is not representable with jt1135 scale 2")
    top = BLIT_TOP_BASE + sx // gva.JT1135_SCALE_PLAY
    left = BLIT_TOP_BASE + sy // gva.JT1135_SCALE_PLAY
    if gva.jt1135(top) != sx or gva.jt1135(left) != sy:
        raise Refusal("anchor arithmetic does not round-trip through jt1135")
    return top, left


def index_byte(v: Optional[int]) -> int:
    """PoR frame value -> FRUA piece byte. None and the key 13 are transparent (see module docstring)."""
    if v is None or v == gpr.KEY:
        return TRANSPARENT
    if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 15:
        raise Refusal(f"PoR frame value {v!r} is not an EGA index 0..15, None or the key")
    return PALETTE_BASE + v


def crop(frame: Sequence[Sequence[Optional[int]]], rect: Tuple[int, int, int, int]) -> List[List[int]]:
    """Crop a PoR 88x88 frame to rect and return FRUA piece bytes as rows."""
    x0, y0, w, h = rect
    if len(frame) != gpr.VIEW or any(len(r) != gpr.VIEW for r in frame):
        raise Refusal("frame is not 88x88")
    if x0 < 0 or y0 < 0 or x0 + w > gpr.VIEW or y0 + h > gpr.VIEW:
        raise Refusal(f"rect {rect} is outside the 88x88 view")
    return [[index_byte(frame[y][x]) for x in range(x0, x0 + w)] for y in range(y0, y0 + h)]


def header_fields(rect: Tuple[int, int, int, int]) -> Dict[str, int]:
    """Header of a cut side piece: height and width from the rectangle, bearings 0 (A6)."""
    _x, _y, w, h = rect
    return {"height": h, "width": w, "y_bearing": 0, "x_bearing": 0}


def encode_side_piece(rows: Sequence[Sequence[int]], rect: Tuple[int, int, int, int]) -> bytes:
    hf = header_fields(rect)
    flat = [v for r in rows for v in r]
    return gw.encode_piece(hf["height"], hf["y_bearing"], hf["x_bearing"], hf["width"], flat, transparent=True)


def cut_frames(frames: Dict[str, Sequence[Sequence[Optional[int]]]], slice_no: int) -> Dict[int, bytes]:
    """Cut every mapped piece for one slice from its run frames. frames maps run letter -> 88x88 frame."""
    out: Dict[int, bytes] = {}
    for row in mapping_for_slice(slice_no):
        if row["run"] not in frames:
            raise Refusal(f"missing frame for run {row['run']}")
        rect = tuple(row["rect"])
        out[row["idx"]] = encode_side_piece(crop(frames[row["run"]], rect), rect)
    return out


# ---------------------------------------------------------------------------
# Spec, writer and read-back
# ---------------------------------------------------------------------------

def build_spec(cut: Dict[int, bytes], wall_id: int = WALL_ID_PLACEHOLDER) -> Dict[str, Any]:
    """A gfx_glib_writer spec with one set. Items 1..47 are the 47 pieces in index order; a piece not cut
    here is an EMPTY placeholder (height 0, width 8) (A7). The palette is the EGA standard set at first_col 32."""
    pieces: List[Dict[str, Any]] = []
    for idx in range(1, SET_PIECES + 1):
        if idx in cut:
            hdr = cut[idx]
            h = int.from_bytes(hdr[0:2], "big")
            yb = int.from_bytes(hdr[2:4], "big", signed=True)
            xb = int.from_bytes(hdr[4:6], "big", signed=True)
            w = hdr[6] * 8
            px = list(hdr[8:])
            pieces.append({"height": h, "width": w, "y_bearing": yb, "x_bearing": xb,
                           "transparent": True, "pixels": px})
        else:
            pieces.append({"height": 0, "width": 8, "pixels": []})
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION,
        "sets": [{
            "id": wall_id,
            "palette": {"first_col": PALETTE_BASE, "colors": [list(c) for c in gpr.EGA_RGB]},
            "pieces": pieces,
        }],
    }


def read_back(per_id_file: Path, cut: Dict[int, bytes]) -> Dict[str, Any]:
    """Read the written per-id file with wall_extract.piece and compare each cut piece with the cut bytes."""
    data = per_id_file.read_bytes()
    report: Dict[str, Any] = {"file": per_id_file.name, "bytes": len(data), "items": None, "mismatch": []}
    report["items"] = len(we.glib_entries(data))
    for idx in sorted(cut):
        got = we.piece(data, idx)
        want = gva.Piece.from_bytes(cut[idx])
        ok = (got is not None and got["h"] == want.height and got["w"] == want.width
              and got["yb"] == want.y_bearing and got["xb"] == want.x_bearing
              and got["px"][:len(want.pixels)] == want.pixels)
        if not ok:
            report["mismatch"].append(idx)
    return report


# ---------------------------------------------------------------------------
# Validation: assemble the cut pieces with gfx_view_assemble, compare with PoR renders
# ---------------------------------------------------------------------------

def _rgb_por(v: Optional[int]) -> Optional[Tuple[int, int, int]]:
    if v is None or v == gpr.KEY:
        return None
    return tuple(gpr.EGA_RGB[v])


def _pane_palette() -> Any:
    pal: List[Optional[Tuple[int, int, int]]] = [None] * 256
    for i, c in enumerate(gpr.EGA_RGB):
        pal[PALETTE_BASE + i] = tuple(c)
    return gva._palette_fn(pal)


def _compare(pane, por_frame, rect: Tuple[int, int, int, int], pal_fn) -> Dict[str, Any]:
    """Compare the pane with a PoR frame over rect (both in 88x88 pane coordinates), palette-mapped."""
    x0, y0, w, h = rect
    same = pane_only = por_only = colour = 0
    for y in range(y0, y0 + h):
        for x in range(x0, x0 + w):
            pv = pane[y][x]
            a = pal_fn(pv) if pv is not None else None
            b = _rgb_por(por_frame[y][x])
            if a is None and b is None:
                same += 1
            elif a is None:
                por_only += 1
            elif b is None:
                pane_only += 1
            elif a == b:
                same += 1
            else:
                colour += 1
    return {"pixels": w * h, "same": same, "pane_only": pane_only, "por_only": por_only,
            "colour_differs": colour, "diff": pane_only + por_only + colour}


def validate(frames_iso: Dict[str, Any], frame_scene: Any, cut: Dict[int, bytes],
             slice_no: int) -> Dict[str, Any]:
    """Assemble the cut pieces on the pane (gfx_view_assemble.assemble_view) and compare per piece with
    (a) the isolated run frame it was cut from (tests crop, palette and placement only), and
    (b) the uniform-scene frame over the same rectangle (tests whether the run is the whole wall in the scene)."""
    rows = mapping_for_slice(slice_no)
    pieces: List[Any] = [None] * (SET_PIECES + 1)
    blits: List[gva.Blit] = []
    for row in rows:
        pieces[row["idx"]] = gva.Piece.from_bytes(cut[row["idx"]])
        top, left = pane_anchor(tuple(row["rect"]))
        blits.append(gva.Blit(slot=0, group=0, idx=row["idx"], top=top, left=left, role="near",
                              blitter=114, facet=row["facet"], depth=row["depth_label"]))
    pane = gva.assemble_view(pieces, blits=blits)
    pal_fn = _pane_palette()
    per_piece = []
    for row in rows:
        rect = tuple(row["rect"])
        iso = _compare(pane, frames_iso[row["run"]], rect, pal_fn)
        scene = _compare(pane, frame_scene, rect, pal_fn)
        per_piece.append({"idx": row["idx"], "run": row["run"], "side": row["side"], "rect": list(rect),
                          "anchor": list(pane_anchor(rect)), "isolated": iso, "scene": scene})
    covered = {(r["rect"][0], r["rect"][1]) for r in per_piece}
    side_cells = set()
    for r in per_piece:
        x0, y0, w, h = r["rect"]
        side_cells |= {(x, y) for y in range(y0, y0 + h) for x in range(x0, x0 + w)}
    outside = sum(1 for y in range(gpr.VIEW) for x in range(gpr.VIEW)
                  if (x, y) not in side_cells and _rgb_por(frame_scene[y][x]) is not None)
    return {"pieces": per_piece, "scene_opaque_outside_side_rects": outside,
            "side_rects_covered": len(covered)}


# ---------------------------------------------------------------------------
# Slot driver and CLI
# ---------------------------------------------------------------------------

def _check_out(out: Path, install: Path) -> None:
    if "data" not in [p.lower() for p in out.resolve().parts]:
        raise Refusal(f"--out must be under a folder named data, not {out}")
    if gpr.prv._is_within(out, install):
        raise Refusal("--out must not be inside the install folder")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise Refusal("--out must be a new or empty folder")


def cut_slot(install: Path, area: int, block: int, record: int, slot: int) -> Dict[str, Any]:
    """Cut, validate and build the spec for one PoR wall slot. Returns a plain dict (nothing is written)."""
    if isinstance(slot, bool) or not isinstance(slot, int) or not 1 <= slot <= 15:
        raise Refusal(f"--slot must be a GEO wall slot 1..15, not {slot!r}")
    set_slot = (slot - 1) // gpr.SLOTS_PER_SET + 1
    slice_no = (slot - 1) % gpr.SLOTS_PER_SET
    mapping_for_slice(slice_no)   # refuses early for slice 2
    frames_iso = {}
    for letter in SIDE_RUNS:
        frames_iso[letter] = gpr.render_slice(install, area, block, record, set_slot, slice_no,
                                              gpr.RUN_LETTERS.index(letter))
    tables, banks, info = gpr.slice_inputs(install, area, block, record, set_slot)
    scene = gpr.scene_frame(gpr.uniform_geo(slot), gpr.DEFAULT_X, gpr.DEFAULT_Y, gpr.DEFAULT_FACING,
                            tables, banks, None)
    cut = cut_frames(frames_iso, slice_no)
    val = validate(frames_iso, scene, cut, slice_no)
    return {"slot": slot, "set": set_slot, "slice": slice_no, "info": info, "cut": cut,
            "validation": val, "mapping": mapping_for_slice(slice_no)}


def write_cut(install: Path, area: int, block: int, record: int, slot: int, out: Path) -> Dict[str, Any]:
    _check_out(out, install)
    res = cut_slot(install, area, block, record, slot)
    spec = build_spec(res["cut"])
    out.mkdir(parents=True, exist_ok=True)
    spec_path = out / "spec.json"
    spec_path.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    per_id_dir = out / "per_id"
    rc = gw.main(["--spec", str(spec_path), "--per-id-dir", str(per_id_dir)])
    if rc != 0:
        raise Refusal("gfx_glib_writer refused the spec")
    written = sorted(per_id_dir.iterdir())
    if len(written) != 1:
        raise Refusal("gfx_glib_writer did not write exactly one per-id file")
    rb = read_back(written[0], res["cut"])
    doc = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
        "statement": STATEMENT, "playable": False, "binds_wall_slot": False,
        "area": area, "walldef_block": block, "record": record, "wall_slot": slot,
        "set": res["set"], "slice": res["slice"],
        "naming": res["info"]["naming"], "bank_block": res["info"]["bank_block"],
        "record_sha256": res["info"]["record_sha256"], "bank_status": res["info"]["bank_status"],
        "wall_id_placeholder": WALL_ID_PLACEHOLDER,
        "mapping": res["mapping"],
        "cut_sha256": {str(i): hashlib.sha256(res["cut"][i]).hexdigest() for i in sorted(res["cut"])},
        "readback": rb,
        "validation": res["validation"],
        "assumptions": "docs/gfx-cut-side.md section 1.3 (A1-A8)",
    }
    (out / "cut.json").write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8",
                                  newline="\n")
    return doc


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read only")
    ap.add_argument("--area", type=int, required=True, help="game area digit for WALLDEF{n}/8X8D{n}")
    ap.add_argument("--block", type=int, required=True, help="WALLDEF block id (the set's block)")
    ap.add_argument("--record", type=int, default=0, help="record index within the block (default 0)")
    ap.add_argument("--slot", type=int, required=True, help="GEO wall slot 1..15")
    ap.add_argument("--out", type=Path, required=True, help="new or empty folder under data/")
    args = ap.parse_args(argv)
    try:
        doc = write_cut(args.install, args.area, args.block, args.record, args.slot, args.out)
    except (Refusal, gpr.Refusal, gpr.pp.Refusal, gpr.prv.Refusal, gpr.pvg.Refusal, OSError, ValueError) as exc:
        print(f"gfx_cut_side: refused: {exc}", file=sys.stderr)
        return 2
    rb = doc["readback"]
    print(f"gfx_cut_side: wall slot {args.slot} (set {doc['set']}, slice {doc['slice']}): wrote "
          f"{len(doc['mapping'])} side pieces to {args.out}; read back {len(doc['cut_sha256'])} pieces, "
          f"mismatches {rb['mismatch']}; playable: false")
    return 0


if __name__ == "__main__":
    sys.exit(main())
