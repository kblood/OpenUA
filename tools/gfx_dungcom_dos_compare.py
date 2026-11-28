#!/usr/bin/env python3
"""G-ART D5-3: tile-by-tile check of a DOS combat screenshot against the PoR DUNGCOM tiles.

Status: MEASUREMENT TOOL, playable: false. Reads one PNG (a DOSBox-X window shot) and the PoR DUNGCOM block
(read only). It writes one JSON report to --out (a folder named data) and changes nothing else.

Screen model (labels in docs/gfx-d5-dungcom.md sections 5-6)
  * The window is the 320x200 mode at 2x horizontally and 2.4x vertically (conf: normal2x, aspect=true; MEAS
    from the 1.2 aspect factor and the monster spacing). One native 24x24 tile is therefore 48 px wide and
    57.6 px tall on screen. The grid origin is searched over whole pixels (ASSUME the rounding of centre samples).
  * A screen pixel is classed by its exact RGB: black (0), dark grey (8, 85,85,85), light grey (7, 170,170,170),
    white (15, 255,255,255). Those are the EGA standard entries 0, 8, 7, 15 (OBSERVED in probe E).
  * A tile item is read in the FRUA payload order: pixel (x,y) = payload[(x%4)*144 + y*6 + x//4] (MEAS, D5-3).
  * A cell matches a PoR tile when every one of its 576 native pixels has the class of that tile's index under the
    chosen --map (default: the EGA identity). --map p3 is the run C map (PoR 0 and 8 both show black).

Usage:
    python tools/gfx_dungcom_dos_compare.py --shot data/work/frua-dos-shots/D5/C-03-combat.png \
        --install "G:/Games/Pool of Radiance/POOLRAD" --map p3 --out data/work/gfx-d5/compare/C-03.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
	sys.path.insert(0, str(TOOLS_DIR))
import gfx_dungcom_pack as dp  # noqa: E402

TOOL = "tools/gfx_dungcom_dos_compare.py"
NATIVE = 24
SX = 2.0                 # screen px per native px, horizontal
SY = 2.4                 # screen px per native px, vertical (aspect-corrected 200 -> 240 lines, then 2x)
CELL_W = NATIVE * SX     # 48
CELL_H = NATIVE * SY     # 57.6
FIELD = (20, 60, 364, 476)   # battlefield search box in a 656x539 window shot (MEAS: the room area)

# screen RGB -> class letter
SCREEN_CLASS = {(0, 0, 0): "0", (85, 85, 85): "8", (170, 170, 170): "7", (255, 255, 255): "15"}
# PoR index -> class letter, per map. "ega": identity. "p3": run C (0 -> entry 255 black, 8 -> entry 0 black).
MAPS: Dict[str, Dict[int, str]] = {
	"ega": {0: "0", 7: "7", 8: "8", 15: "15"},
	"p3": {0: "0", 7: "7", 8: "0", 15: "15"},
	"swap": {0: "8", 7: "7", 8: "0", 15: "15"},   # D5b: PoR 0 shows dark grey, PoR 8 black (HYPOTHESIS)
}


class Refusal(Exception):
	pass


def classes(rgb_array):
	"""2-D array of class letters over an RGB array: a letter per pixel, '?' for any other colour."""
	import numpy as np
	h, w = rgb_array.shape[:2]
	out = np.full((h, w), "?", dtype="<U2")
	for rgb, letter in SCREEN_CLASS.items():
		m = (rgb_array[:, :, 0] == rgb[0]) & (rgb_array[:, :, 1] == rgb[1]) & (rgb_array[:, :, 2] == rgb[2])
		out[m] = letter
	return out


def sample_cell(cls_grid, ox: int, oy: int, i: int, j: int):
	"""The 24x24 class grid of cell (i, j) with origin (ox, oy) in the cls_grid's coordinates; None if off the grid."""
	import numpy as np
	us = np.arange(NATIVE)
	xs = np.floor(ox + i * CELL_W + (us + 0.5) * SX).astype(int)
	ys = np.floor(oy + j * CELL_H + (us + 0.5) * SY).astype(int)
	if xs.max() >= cls_grid.shape[1] or ys.max() >= cls_grid.shape[0] or xs.min() < 0 or ys.min() < 0:
		return None
	return cls_grid[np.ix_(ys, xs)]


def planar_index() -> "object":
	"""I[y, x] = the payload position that DOS reads for screen pixel (x, y) (MEAS, D5-3 screen match)."""
	import numpy as np
	y, x = np.mgrid[0:NATIVE, 0:NATIVE]
	return (x % 4) * 144 + y * 6 + x // 4


def por_class_tiles(tiles: Sequence[bytes], mapping: Dict[int, str], written: str = "planar"):
	"""The screen class grid each PoR tile should produce under a map and a file write.

	written = "planar": the file payload is dp.frua_payload(tile) (what the current build writes), so the screen
	shows the tile as it is. written = "rowmajor": the payload is the tile in row-major order (run C, before the
	layout fix), so DOS reads it back through the planar order and the screen shows the scrambled grid.
	Refuses an index the map does not cover."""
	import numpy as np
	if written not in ("planar", "rowmajor"):
		raise Refusal("written must be planar or rowmajor")
	idx = planar_index()
	out = []
	for t in tiles:
		try:
			letters = np.array([mapping[v] for v in t], dtype="<U2").reshape(NATIVE, NATIVE)
		except KeyError as exc:
			raise Refusal("PoR index %s is not in the map" % exc)
		if written == "rowmajor":
			letters = letters.reshape(-1)[idx]
		out.append(letters)
	return out


def search_origin(cls_grid, tiles_cls, box_w: int, box_h: int) -> Tuple[int, int, int]:
	"""(ox, oy, exact cells) with the most exactly matched cells over whole-pixel origins in one cell period."""
	import numpy as np
	best = (0, 0, -1)
	keys = {np.ascontiguousarray(t).tobytes() for t in tiles_cls}
	for oy in range(int(CELL_H)):
		for ox in range(int(CELL_W)):
			clean = 0
			exact = 0
			for j in range(int((box_h - oy) // CELL_H)):
				for i in range(int((box_w - ox) // CELL_W)):
					g = sample_cell(cls_grid, ox, oy, i, j)
					if g is None or (g == "?").any():
						continue
					clean += 1
					if np.ascontiguousarray(g).tobytes() in keys:
						exact += 1
			if clean and exact > best[2]:
				best = (ox, oy, exact)
	return best


def compare(rgb_array, tiles: Sequence[bytes], mapping: Dict[int, str], box=FIELD, written: str = "planar") -> dict:
	import numpy as np
	x0, y0, x1, y1 = box
	sub = rgb_array[y0:y1, x0:x1]
	cls_grid = classes(sub)
	tiles_cls = por_class_tiles(tiles, mapping, written)
	ox, oy, exact_all = search_origin(cls_grid, tiles_cls, x1 - x0, y1 - y0)
	cells: List[dict] = []
	for j in range(int((y1 - y0 - oy) // CELL_H)):
		for i in range(int((x1 - x0 - ox) // CELL_W)):
			g = sample_cell(cls_grid, ox, oy, i, j)
			if g is None:
				continue
			if (g == "?").any():
				cells.append({"i": i, "j": j, "other": True})
				continue
			best_k, best_share = -1, -1.0
			for k, t in enumerate(tiles_cls):
				share = float((t == g).mean())
				if share > best_share:
					best_k, best_share = k, share
			cells.append({"i": i, "j": j, "other": False, "best_por_tile": best_k,
						  "share_equal": round(best_share, 4)})
	clean = [c for c in cells if not c["other"]]
	exact = [c for c in clean if c["share_equal"] == 1.0]
	counts = {letter: int((cls_grid == letter).sum()) for letter in ("0", "8", "7", "15")}
	return {
		"tool": TOOL, "playable": False, "map": mapping, "written": written, "box": list(box), "origin_in_box": [ox, oy],
		"origin_screen": [x0 + ox, y0 + oy], "cells_seen": len(cells), "cells_clean": len(clean),
		"cells_exact_tile_match": len(exact), "exact_cells_at_origin": exact_all,
		"class_pixels_in_box": counts, "other_pixels_in_box": int((cls_grid == "?").sum()),
		"cells": cells,
		"labels": "MEAS: classes, counts and the match. ASSUME: whole-pixel origin, centre sampling, EGA classes "
				  "(see docstring).",
	}


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description="G-ART D5-3: tile-by-tile check of a DOS combat shot.")
	ap.add_argument("--shot", type=Path, required=True)
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance POOLRAD folder (read only)")
	ap.add_argument("--map", choices=sorted(MAPS), default="ega")
	ap.add_argument("--written", choices=("planar", "rowmajor"), default="planar",
	                help="how the per-id payload was written (run C: rowmajor)")
	ap.add_argument("--out", type=Path, required=True)
	args = ap.parse_args(argv)
	from PIL import Image
	import numpy as np
	if "data" not in [p.lower() for p in args.out.resolve().parts]:
		print("refused: --out must be inside a folder named data", file=sys.stderr)
		return 2
	tiles, _meta = dp.read_por_tiles(args.install)
	rgb = np.asarray(Image.open(args.shot).convert("RGB"))
	rep = compare(rgb, tiles, MAPS[args.map], written=args.written)
	rep["shot"] = str(args.shot)
	args.out.parent.mkdir(parents=True, exist_ok=True)
	args.out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
	print(json.dumps({k: rep[k] for k in ("origin_screen", "cells_seen", "cells_clean", "cells_exact_tile_match",
											"class_pixels_in_box", "other_pixels_in_box")}, indent=2))
	return 0


if __name__ == "__main__":
	sys.exit(main())
