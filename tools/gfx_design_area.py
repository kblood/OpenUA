#!/usr/bin/env python3
"""G-ART A3g: renumber a one-area design so its start area is >= 5.

por_to_frua writes a one-area design as GAME001.DAT + GEO<area>.DAT, so an area-3 design
starts at area 3, an overland-range number. The T14h/T14i area-1 design uses GEO005.DAT with
GAME001 start area 5. This tool makes that convention reproducible: it copies the design folder
to a new folder under data/, renames the single GEO file to GEO<N>.DAT and sets the GAME001
start-area byte (offset 48) to N. Nothing else is changed. Start entry, party and economy are
kept.

Labels: MEAS = read back by this tool; the tool does not run the game.

Usage:
  python tools/gfx_design_area.py --design <folder with GAME001.DAT and one GEO*.DAT> \
      --area 5 --out data/work/<new folder>/POR3B14.DSN
Exit codes: 0 ok; 2 refused (N < 5, not a data path, output exists, not one GEO file).
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path
from typing import Optional, Sequence

START_AREA_OFFSET = 48      # GAME001.DAT byte (dsn.py _OFF_AREA)
MIN_AREA = 5


class Refusal(Exception):
    pass


def _check_data_path(out: Path) -> None:
    if "data" not in [p.lower() for p in out.resolve().parts]:
        raise Refusal("output must lie under a folder named data")


def renumber(design: Path, out: Path, area: int) -> dict:
    if area < MIN_AREA or area > 999:
        raise Refusal("start area must be %d..999, got %d" % (MIN_AREA, area))
    _check_data_path(out)
    if out.exists():
        raise Refusal("output exists: %s" % out)
    game = design / "GAME001.DAT"
    geos = sorted(p for p in design.glob("GEO*.DAT"))
    if not game.is_file():
        raise Refusal("no GAME001.DAT in %s" % design)
    if len(geos) != 1:
        raise Refusal("expected one GEO*.DAT, found %d" % len(geos))
    raw = bytearray(game.read_bytes())
    if len(raw) != 388:
        raise Refusal("GAME001.DAT is %d bytes, expected 388" % len(raw))
    old_area = raw[START_AREA_OFFSET]
    out.mkdir(parents=True)
    raw[START_AREA_OFFSET] = area & 0xFF
    (out / "GAME001.DAT").write_bytes(bytes(raw))
    new_geo = out / ("GEO%03d.DAT" % area)
    shutil.copyfile(geos[0], new_geo)
    return {"old_area": old_area, "new_area": area, "geo": new_geo.name,
            "game001_bytes": len(raw)}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Renumber a one-area design to start area >= 5.")
    ap.add_argument("--design", type=Path, required=True)
    ap.add_argument("--area", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        res = renumber(args.design, args.out, args.area)
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("gfx_design_area: start area %d -> %d, %s written to %s"
          % (res["old_area"], res["new_area"], res["geo"], args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
