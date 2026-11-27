#!/usr/bin/env python3
"""G-ART A4c: one combat encounter's monster picture, PoR original vs converted, as a PNG contact sheet.

Status: STATIC VIEW TOOL. playable: false. Nothing is run in DOS, DOSBox-X or Hatari.

Writes, for one PoR combat picture (default: CPIC2 block 4, the ORC picture of the
orc-129 fight, docs/gfx-a4c-combat-art.md):
  OUT/orc/cpic1003.ctl        the default (opaque, swap on) per-id leaf, via gfx_cpic_convert
  OUT/keyed/cpic1003.ctl      the opt-in keyed leaf (flags 0xC5, 255 transparent)
  OUT/contact.png             three panels, EGA palette, scaled:
                                1. PoR original, raw EGA indices (0 = black)
                                2. default converted (read back from OUT/orc/cpic1003.ctl)
                                3. keyed converted (read back from OUT/keyed/cpic1003.ctl),
                                   transparent pixels drawn over EGA 8 (the battlefield grey)
  OUT/contact.json            the numbers behind the panels (pixel counts, round-trip checks)

The EGA palette is ppd.EGA_STANDARD_PALETTE (the IBM default, HYPOTHESIS for PoR; the
verdict on colour is not claimed). Stdlib only, except the repo's own readers.

Usage
	python tools/gfx_a4c_contact.py --install "G:/Games/Pool of Radiance/POOLRAD" \\
	    --file CPIC2 --block 4 --id 3 --out data/work/gfx-a4c/orc
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import gfx_cpic_convert as gcc  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402

TOOL = "tools/gfx_a4c_contact.py"
SCALE = 8
GAP = 16
BATTLEFIELD_EGA = 8          # the grey the PoR combat screen shows behind the monster (docs/gfx-cpic-convert.md)
BG = (32, 32, 32)            # sheet background


def ega_rgb(i: int) -> tuple:
    return tuple(ppd.EGA_STANDARD_PALETTE[i])


def render_panel(width: int, height: int, ega: Sequence[Optional[int]], bg_ega: Optional[int]) -> bytes:
    """RGB bytes at SCALE. None = transparent: drawn as bg_ega when given, else the sheet colour."""
    rows = []
    for y in range(height):
        line = bytearray()
        for x in range(width):
            v = ega[y * width + x]
            if v is None:
                rgb = ega_rgb(bg_ega) if bg_ega is not None else BG
            else:
                rgb = ega_rgb(v)
            line += bytes(rgb) * SCALE
        rows.append(bytes(line))
    out = bytearray()
    for r in rows:
        out += r * SCALE
    return bytes(out)


def compose(panels: List[tuple]) -> tuple:
    """panels: [(width, height, rgb bytes at SCALE)] -> (W, H, rgb) side by side with GAP."""
    pw = [w * SCALE for w, _h, _ in panels]
    ph = [h * SCALE for _w, h, _ in panels]
    W = sum(pw) + GAP * (len(panels) + 1)
    H = max(ph) + 2 * GAP
    canvas = bytearray(bytes(BG) * (W * H))
    x0 = GAP
    for (w, h, rgb), px, py in zip(panels, pw, ph):
        for y in range(py):
            src = rgb[y * px * 3:(y + 1) * px * 3]
            dst = ((GAP + y) * W + x0) * 3
            canvas[dst:dst + px * 3] = src
        x0 += px + GAP
    return W, H, bytes(canvas)


def run(install: Path, out: Path, pic_file: str, block: int, picture_id: int, index: Optional[int] = None,
        clut_base: int = gpc.FRUA_BASE) -> dict:
    out = gpc.validate_out_dir(install, out)
    opaque_dir = out / "orc"
    keyed_dir = out / "keyed"
    data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
    entry = gpc.select_block(entries, block, index)
    src = gcc.frame0(gpc.raw_of(data, base, entry))

    name_o, glib_o, frame_o = gcc.convert_block(install, pic_file, block, index, picture_id, keyed=False)
    name_k, glib_k, frame_k = gcc.convert_block(install, pic_file, block, index, picture_id,
                                                keyed=True, clut_base=clut_base)
    opaque_dir.mkdir(parents=True, exist_ok=True)
    keyed_dir.mkdir(parents=True, exist_ok=True)
    (opaque_dir / name_o).write_bytes(glib_o)
    (keyed_dir / name_k).write_bytes(glib_k)

    # Read back from the written files, not from memory.
    o_items = gcc.decode_cpic((opaque_dir / name_o).read_bytes())
    k_items = gcc.decode_keyed((keyed_dir / name_k).read_bytes())
    w, h = src.width, src.height
    por = list(src.indices)
    opaque_ega = list(o_items[0][2])          # decode_cpic already returns EGA 0..15 (CLUT 32 removed)
    keyed_ega = [None if v is None else v - clut_base for v in k_items[0][2]]

    panels = [
        (w, h, render_panel(w, h, por, None)),
        (w, h, render_panel(w, h, opaque_ega, None)),
        (w, h, render_panel(w, h, keyed_ega, BATTLEFIELD_EGA)),
    ]
    W, H, rgb = compose(panels)
    (out / "contact.png").write_bytes(ppd.encode_png(W, H, rgb))

    report = {
        "schema": "openua.gfx-a4c-contact",
        "schema_version": 1,
        "tool": TOOL,
        "playable": False,
        "source": {"file": pic_file, "block": block, "toc_index": entry.index, "size": [w, h]},
        "picture_id_written": picture_id,
        "files": {"opaque": "orc/" + name_o, "keyed": "keyed/" + name_k},
        "clut_base_keyed": clut_base,
        "round_trip": {"opaque_items": len(o_items), "keyed_items": len(k_items),
                       "opaque_pixels_equal_source_after_swap": o_items[0][2] == [v for v in frame_o.indices],
                       "keyed_pixels_equal_source_mapping": k_items[0][2] == [
                           None if v == gcc.KEY_INDEX else v for v in gcc.keyed_frame(src, clut_base)]},
        "counts": {
            "por_index_0": por.count(0), "por_index_8": por.count(8),
            "por_index_other": sum(1 for v in por if v not in (0, 8)),
            "keyed_transparent": sum(1 for v in keyed_ega if v is None),
            "opaque_index_0_after_swap": sum(1 for v in opaque_ega if v == 0),
            "opaque_index_8_after_swap": sum(1 for v in opaque_ega if v == 8),
        },
        "panels": ["PoR original raw EGA", "default converted (opaque, swap on)",
                   "keyed converted over EGA 8 battlefield"],
        "palette": "ppd.EGA_STANDARD_PALETTE (IBM default; HYPOTHESIS for PoR)",
    }
    (out / "contact.json").write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PoR combat picture: PoR original vs converted, contact sheet (A4c)")
    ap.add_argument("--install", required=True)
    ap.add_argument("--file", dest="pic_file", default="CPIC2")
    ap.add_argument("--block", type=int, default=4)
    ap.add_argument("--index", type=int, default=None)
    ap.add_argument("--id", dest="picture_id", type=int, default=3, help="FRUA monster id for the file name")
    ap.add_argument("--clut-base", type=int, default=gpc.FRUA_BASE)
    ap.add_argument("--out", required=True, help="new or empty folder under a folder named data")
    args = ap.parse_args(argv)
    try:
        rep = run(Path(args.install), Path(args.out), args.pic_file, args.block, args.picture_id,
                  args.index, args.clut_base)
    except gcc.Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s; counts %s" % (Path(args.out) / "contact.png", Path(args.out) / "contact.json",
                                         json.dumps(rep["counts"], sort_keys=True)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
