#!/usr/bin/env python3
"""Pool of Radiance pipeline output: read back each emitted GAME001.DAT.

Status: READ-BACK CHECK ONLY. ``playable: false``. This confirms that the
settings record of each map-only design written by ``por_pipeline.py`` parses
as OpenUA expects and points at an area whose GEO file exists. It does not run
OpenUA, does not load the design, and does not prove the start area is the
campaign's start.

Why it exists: ``por_pipeline.py`` round-trips each GEO through ``geo.py`` but
never reads ``GAME001.DAT`` back, the one file that names the start area. A
design whose start area has no GEO file would pass the pipeline and fail in the
engine.

Checks, per design marked ``ok`` in ``por_pipeline.json``
  game001_size      the record is exactly 388 bytes (``dsn.GAME_SIZE``)
  game001_area      byte 48 equals the manifest's ``area``
  game001_entry     byte 49 is 1 (1-based entry index, ``dsn.Design``)
  area_geo_present  ``GEO<n>.DAT`` exists beside ``GAME001.DAT``, where ``n`` is
                    the start area byte 48 names (the one the engine loads)

The design folder is taken from the manifest's name, after re-validating it
against the DSN name rule, never from a path string in the manifest. Nothing is
written. The byte offsets are restated here; ``tests/test_por_game001.py`` pins
them against ``dsn.Design.game001()``.

Usage
  python3 tools/por_game001.py -o data/work/por-pipeline/retail

Exit codes
  0  every ok design passed every check
  1  at least one check failed (each is printed)
  2  refusal: no or unreadable manifest, wrong schema, or a bad design name
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Optional

from dsn import GAME_SIZE
import por_map as pm

MANIFEST_NAME = "por_pipeline.json"
MANIFEST_SCHEMA = "openua.por-pipeline"

# GAME001.DAT byte layout (dsn.py, little-endian), restated here.
OFF_TITLE = 0      # C string, up to 31 bytes
OFF_XP = 32        # u32
OFF_AREA = 48      # u8 start area number
OFF_ENTRY = 49     # u8 start entry index, 1-based
TITLE_MAX = 31

CHECKS = ("game001_size", "game001_area", "game001_entry", "area_geo_present")


class Game001Error(Exception):
    """A named refusal. The CLI prints it and exits with 2."""


def parse_game001(raw: bytes) -> dict:
    """Decode the fields this check needs. Wrong size is a refusal, not a check."""
    if len(raw) != GAME_SIZE:
        raise Game001Error("GAME001.DAT is %d bytes, expected %d" % (len(raw), GAME_SIZE))
    title = raw[OFF_TITLE:OFF_TITLE + TITLE_MAX + 1].split(b"\x00", 1)[0]
    return {
        "title": title.decode("mac-roman", "replace"),
        "xp": struct.unpack_from("<I", raw, OFF_XP)[0],
        "start_area": raw[OFF_AREA],
        "start_entry": raw[OFF_ENTRY],
    }


def check_design(dsn_dir: Path, area: int) -> dict:
    """Run the four checks on one ``NAME.DSN`` folder. Returns check -> bool."""
    checks = {name: False for name in CHECKS}
    game = dsn_dir / "GAME001.DAT"
    if not game.is_file():
        return checks
    raw = game.read_bytes()
    checks["game001_size"] = len(raw) == GAME_SIZE
    if not checks["game001_size"]:
        return checks
    fields = parse_game001(raw)
    checks["game001_area"] = fields["start_area"] == area
    checks["game001_entry"] = fields["start_entry"] == 1
    # The engine loads the area the record names, not the one the manifest says.
    start = fields["start_area"]
    checks["area_geo_present"] = (dsn_dir / ("GEO%03d.DAT" % start)).is_file()
    return checks


def verify(out: Path) -> dict:
    """Read ``por_pipeline.json`` under ``out`` and check every ok design."""
    manifest_path = Path(out) / MANIFEST_NAME
    try:
        manifest = json.loads(manifest_path.read_bytes().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise Game001Error("manifest unreadable: %s" % exc)
    if not isinstance(manifest, dict) or manifest.get("schema") != MANIFEST_SCHEMA:
        raise Game001Error("manifest schema must be %r" % MANIFEST_SCHEMA)
    rows = []
    for d in manifest.get("designs", []):
        name = d.get("name")
        if not isinstance(name, str) or not pm.DSN_NAME_RE.fullmatch(name):
            raise Game001Error("design name %r is not a valid DSN name" % (name,))
        if d.get("status") != "ok":
            rows.append({"name": name, "status": "skipped", "checks": {}})
            continue
        area = d.get("area")
        if not isinstance(area, int) or not (1 <= area <= 999):
            raise Game001Error("design %s has a bad area" % name)
        dsn_dir = Path(out) / "designs" / name / (name + ".DSN")
        checks = check_design(dsn_dir, area)
        rows.append({"name": name, "status": "ok" if all(checks.values()) else "failed",
                     "checks": checks})
    return {"schema": "openua.por-game001-check", "version": 0, "playable": False,
            "designs": rows}


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Read back GAME001.DAT for each ok design from a por_pipeline run.")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="the por_pipeline output folder (holds por_pipeline.json)")
    args = ap.parse_args(argv)
    try:
        result = verify(args.out)
    except Game001Error as exc:
        print("por_game001: error: %s" % exc, file=sys.stderr)
        return 2
    failed = 0
    for row in result["designs"]:
        if row["status"] == "skipped":
            print("por_game001: %s skipped (pipeline status not ok)" % row["name"])
            continue
        bad = [k for k, v in row["checks"].items() if not v]
        failed += bool(bad)
        print("por_game001: %s %s%s" % (row["name"], row["status"],
                                        (" failed: " + ", ".join(bad)) if bad else ""))
    if not result["designs"]:
        print("por_game001: no designs in the manifest; nothing to check")
    print("por_game001: read-back only, playable: false")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
