#!/usr/bin/env python3
"""G-ART A2c: DOS FRUA screenshot against the PoR capture of the same view, pixel by pixel.

For each view (S, W) it samples the 88x88 pane of the PoR capture (EGA indices, exact palette) and of the DOS
screenshot (RGB, through a pane box: a stated ASSUME, not fitted here unless --fit is given), counts the
pixels within TOL per channel (the same rule as gfx_a2b_view_diff.match_dos), breaks the mismatches down by
region, and writes a side-by-side PNG: PoR | DOS | difference (differing pixels in red).

Labels: MEAS = measured on the named files by this run. The box is ASSUME unless --fit is used (then it is
fitted on the first view and the other views are out of sample; the report says so).

Usage (output only under a folder with 'data' in its path):
  python tools/gfx_a2c_dos_por.py --por-capture S=data/work/por-shots/turn1.png --por-capture W=data/work/por-shots/step1.png
      --dos-capture S=<dos S png> --dos-capture W=<dos W png> --out data/work/gfx-a2c/<tag> [--box 56,107,234,322]
Exit codes: 0 ok; 2 refused (bad input, output outside a data folder)."""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import gfx_a2b_view_diff as a2b  # noqa: E402

SCHEMA = "openua.gfx-a2c-dos-por"
SCHEMA_VERSION = 1
TOOL = "tools/gfx_a2c_dos_por.py"
PANE = 88
TOL = a2b.TOL                            # the same per-channel tolerance as gfx_a2b_view_diff (30)
DEFAULT_BOX = (56, 107, 234, 322)        # the A2b default box (ASSUME); see gfx-a2b-view-diff.md
SCALE = 3
GAP = 6
RED = (255, 0, 0)
# Region bands in pane pixels (MEAS by definition of this tool): ceiling, wall band, floor; left, centre, right.
ROW_BANDS = (("ceiling_rows_0_15", 0, 16), ("wall_rows_16_55", 16, 56), ("floor_rows_56_87", 56, 88))
COL_BANDS = (("left_cols_0_15", 0, 16), ("centre_cols_16_71", 16, 72), ("right_cols_72_87", 72, 88))


class Refusal(Exception):
    """A named refusal (exit 2)."""


def _same(a: Tuple[int, int, int], b: Tuple[int, int, int]) -> bool:
    return all(abs(x - y) <= TOL for x, y in zip(a, b))


def compare(por_rgb: Sequence[Sequence[Tuple[int, int, int]]], dos_rgb: Sequence[Sequence[Tuple[int, int, int]]]
            ) -> Dict[str, Any]:
    """Pixel comparison of two 88x88 RGB grids (MEAS). Returns the share, counts and region breakdown."""
    same = 0
    mism: List[Tuple[int, int]] = []
    for r in range(PANE):
        for c in range(PANE):
            if _same(por_rgb[r][c], dos_rgb[r][c]):
                same += 1
            else:
                mism.append((r, c))
    bands: Dict[str, Dict[str, int]] = {}
    for rn, r0, r1 in ROW_BANDS:
        for cn, c0, c1 in COL_BANDS:
            n = sum(1 for (r, c) in mism if r0 <= r < r1 and c0 <= c < c1)
            bands["%s|%s" % (rn, cn)] = {"mismatch": n, "pixels": (r1 - r0) * (c1 - c0)}
    return {"pixels": PANE * PANE, "within_tol": same, "share": same / (PANE * PANE), "tol": TOL,
            "mismatch": PANE * PANE - same, "regions": bands}


def por_rgb_grid(path: Path) -> List[List[Tuple[int, int, int]]]:
    idx, _stats = a2b.sample_capture(path)
    return [[a2b.EGA[v] if v is not None else (255, 0, 255) for v in row] for row in idx]


def dos_rgb_grid(path: Path, box: Tuple[int, int, int, int]) -> List[List[Tuple[int, int, int]]]:
    return a2b.sample_dos(path, box)


def diff_grid(por_rgb, dos_rgb) -> List[List[Tuple[int, int, int]]]:
    """The PoR pane where the two agree within TOL, RED where they do not."""
    return [[por_rgb[r][c] if _same(por_rgb[r][c], dos_rgb[r][c]) else RED for c in range(PANE)]
            for r in range(PANE)]


def write_side_by_side(path: Path, por_rgb, dos_rgb) -> None:
    """PoR | DOS | difference, each pane SCALE x (nearest), GAP px apart, on a dark background (MEAS)."""
    from PIL import Image
    tile = PANE * SCALE
    img = Image.new("RGB", (3 * tile + 2 * GAP, tile), (40, 40, 40))
    for i, grid in enumerate((por_rgb, dos_rgb, diff_grid(por_rgb, dos_rgb))):
        small = Image.new("RGB", (PANE, PANE))
        small.putdata([px for row in grid for px in row])
        img.paste(small.resize((tile, tile), Image.NEAREST), (i * (tile + GAP), 0))
    img.save(str(path), "PNG")


def _check_out(out: Path) -> Path:
    if "data" not in out.resolve().parts:
        raise Refusal("output %s must be under a folder named data" % out)
    out.mkdir(parents=True, exist_ok=True)
    return out


def _kv(text: str) -> Tuple[str, str]:
    if "=" not in text or text.split("=", 1)[0] not in ("S", "W"):
        raise argparse.ArgumentTypeError("expected S=path or W=path, got %r" % text)
    k, v = text.split("=", 1)
    return k, v


def _box(text: str) -> Tuple[int, int, int, int]:
    parts = [int(p) for p in text.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("box is x0,y0,x1,y1")
    return tuple(parts)  # type: ignore[return-value]


def run(por_caps: Dict[str, str], dos_caps: Dict[str, str], out: Path, box: Tuple[int, int, int, int],
        tag: str) -> Dict[str, Any]:
    out = _check_out(out)
    rep: Dict[str, Any] = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "tag": tag,
                           "labels": ["MEAS", "ASSUME"], "box": list(box), "box_label": "ASSUME (A2b default)",
                           "playable": False, "views": {}}
    for letter in sorted(set(por_caps) & set(dos_caps)):
        por = por_rgb_grid(Path(por_caps[letter]))
        dos = dos_rgb_grid(Path(dos_caps[letter]), box)
        res = compare(por, dos)
        res["por_capture"] = por_caps[letter]
        res["dos_capture"] = dos_caps[letter]
        rep["views"][letter] = res
        write_side_by_side(out / ("side-by-side-%s.png" % letter), por, dos)
    (out / "dos-vs-por.json").write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                                         newline="\n")
    return rep


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--por-capture", action="append", type=_kv, default=[], help="S=path or W=path")
    ap.add_argument("--dos-capture", action="append", type=_kv, default=[], help="S=path or W=path")
    ap.add_argument("--box", type=_box, default=DEFAULT_BOX, help="DOS pane box x0,y0,x1,y1 (ASSUME)")
    ap.add_argument("--out", type=Path, required=True, help="output folder under a folder named data")
    ap.add_argument("--tag", default="dos-vs-por")
    args = ap.parse_args(argv)
    try:
        rep = run(dict(args.por_capture), dict(args.dos_capture), args.out, args.box, args.tag)
    except (Refusal, a2b.Refusal, OSError) as exc:
        print("gfx_a2c_dos_por: refused: %s" % exc, file=sys.stderr)
        return 2
    for letter, res in sorted(rep["views"].items()):
        print("%s: DOS vs PoR %.2f%% (%d/%d within %d)" % (letter, 100 * res["share"], res["within_tol"],
                                                          res["pixels"], TOL))
    return 0


if __name__ == "__main__":
    sys.exit(main())
