#!/usr/bin/env python3
"""Orientation check for the PoR -> FRUA placement transform (task T4.8).

Status: ORIENTATION CHECK, HYPOTHESIS. playable: false. tier_c: not-run.

What it does
  1. Builds a synthetic, asymmetric 16x16 PoR pattern: four markers with
     distinct wall slots, two neighbours that fix the PoR east and south
     directions, and a start cell.
  2. Runs it through tools/por_to_frua.py's own cell/edge/start conversion
     (por_to_frua.build_area, imported; it has no side effects).
  3. Reads the GEO bytes back. tools/dsn.py has no GEO decoder (it only
     writes), so the read-back uses geo.Geo.parse. The cell is located with
     the engine index written out here, not with geo.py's helper methods.
  4. Compares the read-back with the FRUA geometry derived from the documented
     engine conventions in CITATIONS (src/engine/boot.c line numbers) and in
     docs/por-frua-orientation.md. The derivation is in that doc.

What a pass means
  The converter's bytes agree with the documented FRUA convention for cell
  position, wall-edge order, start facing and event-hook cells. It does not
  show that the engine walks the area the way PoR does (no runtime was run,
  no retail data was read). Those claims stay HYPOTHESIS until a Tier C check
  (see the doc, section 6).

Usage
  python -I tools/por_orientation_check.py [--src REPO_ROOT] [--json]
Exit 0 when every check agrees with the documented expectation, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # python -I drops the script dir; add it back.

import por_to_frua as pf  # noqa: E402  (build_area: pure conversion)
from geo import Geo, GEO_SIZE  # noqa: E402

STATUS = "ORIENTATION CHECK, HYPOTHESIS (playable: false)"
GRID = 16
DIRS = ("N", "E", "S", "W")          # FRUA edge bytes 0..3, geo-format.md:113
SOLID = 14                           # passability for a door-0 (solid) edge
START = (3, 10, 4)                   # PoR x, y, facing S(4)

# FRUA compass step deltas (A, B) per heading. A is the term multiplied by
# height in the cell index (geo.py's "col"; the engine's -11693 table, N=-1,
# S=+1). B is the added term (geo.py's "row"; the -11684 table, E=+1).
# src/engine/boot.c:18153-18154 (forward step) and docs/coord-audit.md section 3.
COMPASS_DELTA = {"N": (-1, 0), "E": (0, 1), "S": (1, 0), "W": (0, -1)}
# The same compass from the view-step tables (boot.c:11945-11946), read at
# dir 0,2,4,6 = N,E,S,W. Must agree with COMPASS_DELTA.
VIEW_DCOL_A = {"N": -1, "E": 0, "S": 1, "W": 0}   # dcol(-27853)
VIEW_DROW_B = {"N": 0, "E": 1, "S": 0, "W": -1}   # drow(-27862)

# The 8 symmetries of the square, applied to PoR (x, y) -> (A, B).
SYMMETRIES = {
    "identity":       lambda x, y: (x, y),
    "transpose":      lambda x, y: (y, x),
    "flip_x":         lambda x, y: (GRID - 1 - x, y),
    "flip_y":         lambda x, y: (x, GRID - 1 - y),
    "rot180":         lambda x, y: (GRID - 1 - x, GRID - 1 - y),
    "anti_transpose": lambda x, y: (GRID - 1 - y, GRID - 1 - x),
    "rot90":          lambda x, y: (GRID - 1 - y, x),
    "rot270":         lambda x, y: (y, GRID - 1 - x),
}

# name -> (x, y, {edge: (slot, door)}). Slots are distinct per edge so an edge
# rename shows up. M and C are mirror images of each other across the diagonal.
MARKERS = {
    "M": (3, 11, {"N": (5, 0), "E": (6, 0), "S": (7, 0), "W": (8, 0)}),
    "C": (11, 3, {"N": (9, 0), "E": (10, 0), "S": (11, 0), "W": (12, 0)}),
    "P": (4, 11, {"W": (13, 0)}),      # PoR east neighbour of M
    "Q": (3, 12, {"N": (15, 0)}),      # PoR south neighbour of M
}

# Source lines the expectation rests on. live=False marks port helpers that
# no live path calls (they are the transposed read named in the doc).
CITATIONS = [
    ("geo.py cell index height*col+row", "tools/geo.py",
     r"return \(self\.height \* col \+ row\) \* CELL_SIZE", True),
    ("jt210 cell index (col*ds[3]+row), live play gate and 3D walker", "src/engine/boot.c",
     r"cell = ds \+ 290 \+ \(\(long\)col \* ds\[3\] \+ row\) \* 6 \+ edge;", True),
    ("forward-step table -11693 (N=-1, S=+1)", "src/engine/boot.c",
     r"-11693:\s+N=-1 E=0 S=\+1 W=0", True),
    ("forward-step table -11684 (E=+1, W=-1)", "src/engine/boot.c",
     r"-11684:\s+N=0 E=\+1 S=0 W=-1", True),
    ("view-step table dcol(-27853) = {-1,-1,0,1,1,1,0,-1}", "src/engine/boot.c",
     r"dcol\(-27853\) = \{\s*-1,\s*-1,\s*0,\s*1,\s*1,\s*1,\s*0,\s*-1\s*\}", True),
    ("view-step table drow(-27862) = {0,1,1,1,0,-1,-1,-1}", "src/engine/boot.c",
     r"drow\(-27862\) = \{\s*0,\s*1,\s*1,\s*1,\s*0,\s*-1,\s*-1,\s*-1\s*\}", True),
    ("entry: party B (row) from st[15]", "src/engine/boot.c",
     r"g_a5_12288 = st\[15\];", True),
    ("entry: party A (col) from st[14]", "src/engine/boot.c",
     r"g_a5_12287 = st\[14\];", True),
    ("converter cell write col=y, row=x", "tools/por_map.py",
     r'g\.set_cell\(c\["y"\], c\["x"\]', True),
    ("converter entry write row=x, col=y", "tools/por_map.py",
     r"g\.set_entry_point\(0, row=ex, col=ey", True),
    ("event-hook cells (col=y, row=x)", "tools/por_observed_events.py",
     r"frua = \[\(y, x\) for \(x, y\) in cells\]", True),
    ("cell_edge index x*h+y (FRUA_CORRIDOR view only)", "src/engine/boot.c",
     r"return ds\[290 \+ \(\(long\)x \* h \+ y\) \* 6", False),
    ("party_passable index x*hh+y (boot demo only)", "src/engine/boot.c",
     r"t = ds \+ 290 \+ \(\(long\)x \* hh \+ y\) \* 6;", False),
]


# ---------------------------------------------------------------------------
# Synthetic input and the conversion under test
# ---------------------------------------------------------------------------

def make_cells(markers: dict = MARKERS) -> list[dict]:
    """256 PoR cell records in por_map.decode_gen1_geo's shape (x, y, edges)."""
    by_xy = {}
    for x, y, edges in markers.values():
        by_xy[(x, y)] = {k: tuple(edges.get(k, (0, 0))) for k in DIRS}
    cells = []
    for y in range(GRID):
        for x in range(GRID):
            edges = by_xy.get((x, y))
            if edges is None:
                edges = {k: (0, 0) for k in DIRS}
            cells.append({"x": x, "y": y, "index": y * GRID + x,
                          "planes": [0, 0, 0, 0], "edges": edges})
    return cells


def convert(cells: list[dict], start=START) -> bytes:
    """The converter under test: por_to_frua.build_area, then the GEO bytes."""
    return pf.build_area(cells, start, {}).build()


def expected_bytes(edges: dict) -> tuple[int, ...]:
    """The four FRUA edge bytes for a PoR cell: solid walls, slot as texture."""
    out = []
    for k in DIRS:
        slot = edges.get(k, (0, 0))[0]
        out.append(((SOLID << 4) | slot) if slot else 0)
    return tuple(out)


# ---------------------------------------------------------------------------
# Read-back and analysis
# ---------------------------------------------------------------------------

def read_back(raw: bytes) -> Geo:
    if len(raw) != GEO_SIZE:
        raise ValueError("GEO must be %d bytes, got %d" % (GEO_SIZE, len(raw)))
    return Geo.parse(raw)


def find_cell(g: Geo, pattern: tuple) -> list[tuple[int, int]]:
    """(A, B) of every cell whose four edge bytes equal pattern, using the
    engine index  off = (A * ds[3] + B) * 6  with A < ds[2] and B < ds[3]
    (docs/coord-audit.md section 3). ds[2] = hdr[2], ds[3] = hdr[3]."""
    W, H = g.hdr[2], g.hdr[3]
    hits = []
    for A in range(W):
        for B in range(H):
            base = (A * H + B) * 6
            if tuple(g.map[base:base + 4]) == pattern:
                hits.append((A, B))
    return hits


def hook_index(g: Geo, col: int, row: int) -> int:
    """Byte offset of the event-hook (special) byte, via geo.py's own formula
    as tools/por_observed_events.py:341 writes it."""
    return (g.height * col + row) * 6 + 4


def analyse(raw: bytes, markers: dict = MARKERS, start=START) -> dict:
    g = read_back(raw)
    W, H = g.hdr[2], g.hdr[3]
    landed = {}
    for name, (x, y, edges) in markers.items():
        hits = find_cell(g, expected_bytes(edges))
        landed[name] = hits[0] if len(hits) == 1 else None

    def delta(a, b):
        return None if a is None or b is None else (b[0] - a[0], b[1] - a[1])

    sym_hits = [name for name, fn in SYMMETRIES.items()
                if all(landed[n] is not None and fn(x, y) == landed[n]
                       for n, (x, y, _) in markers.items())]
    m_x, m_y, m_edges = markers["M"]
    m_landed = landed["M"]
    east_ok = delta(m_landed, landed["P"]) == COMPASS_DELTA["E"]
    south_ok = delta(m_landed, landed["Q"]) == COMPASS_DELTA["S"]

    # Edge order: which PoR edge name carries the slot found at each byte.
    byte_names = []
    if m_landed is not None:
        base = (m_landed[0] * H + m_landed[1]) * 6
        for j in range(4):
            slot = g.map[base + j] & 15
            byte_names.append(next((k for k in DIRS if m_edges[k][0] == slot), "?"))
    edge_identity = byte_names == list(DIRS)

    # Start: geo.py's entry_point is (row, col, facing) = (B, A, facing).
    sx, sy, sf = start
    a0, b0, f0 = g.hdr[14], g.hdr[15], g.hdr[16] & 7
    start_ok = (a0, b0) == (sy, sx) and f0 == sf

    # Event hooks for M: por_observed_events writes at (col=y, row=x).
    hook_ok = (m_landed is not None
               and hook_index(g, m_y, m_x) == (m_landed[0] * H + m_landed[1]) * 6 + 4)

    cell_ok = ("transpose" in sym_hits and east_ok and south_ok
               and all(v is not None for v in landed.values()))
    verdict = {
        "cell_position": "consistent" if cell_ok else "contradicted",
        "wall_edges": "consistent" if edge_identity else "contradicted",
        "start_facing": "consistent" if start_ok else "contradicted",
        "event_hook_cells": "consistent" if hook_ok else "contradicted",
    }
    return {
        "status": STATUS, "playable": False,
        "area": {"width": W, "height": H},
        "landed_A_B": {k: (list(v) if v else None) for k, v in landed.items()},
        "symmetry_matches": sym_hits,
        "compass_east_ok": east_ok, "compass_south_ok": south_ok,
        "edge_byte_names": byte_names,
        "start_read": {"A_col": a0, "B_row": b0, "facing": f0,
                       "geo_entry_point": list(g.entry_point(0))},
        "verdict": verdict,
        "all_consistent": all(v == "consistent" for v in verdict.values()),
    }


def compass_tables_agree() -> bool:
    return all(VIEW_DCOL_A[k] == COMPASS_DELTA[k][0] and VIEW_DROW_B[k] == COMPASS_DELTA[k][1]
               for k in DIRS)


def source_citations(root: Path) -> list[dict]:
    out = []
    for label, rel, pat, live in CITATIONS:
        path = root / rel
        row = {"label": label, "file": rel, "live": live, "line": None}
        if not path.is_file():
            row["status"] = "file absent"
        else:
            for n, text in enumerate(path.read_text(encoding="utf-8",
                                                    errors="replace").splitlines(), 1):
                if re.search(pat, text):
                    row["line"] = n
                    break
            row["status"] = "found" if row["line"] else "not found"
        out.append(row)
    return out


def render(report: dict, cites: list[dict]) -> str:
    v = report["verdict"]
    lines = [STATUS, "area %dx%d (hdr[2] x hdr[3])" % (report["area"]["width"],
                                                     report["area"]["height"]),
             "landed (A,B) of PoR markers: %s" % report["landed_A_B"],
             "symmetry of the square that matches all markers: %s"
             % (", ".join(report["symmetry_matches"]) or "none"),
             "compass: PoR E -> FRUA +B %s, PoR S -> FRUA +A %s"
             % (report["compass_east_ok"], report["compass_south_ok"]),
             "wall byte names (N,E,S,W order): %s" % " ".join(report["edge_byte_names"]),
             "start read: %s" % report["start_read"],
             "verdict:"]
    lines += ["  %-15s %s" % (k, val) for k, val in v.items()]
    lines.append("source lines (documented expectation):")
    for c in cites:
        where = "%s:%s" % (c["file"], c["line"]) if c["line"] else c["file"]
        lines.append("  [%s] %-58s %s" % ("live" if c["live"] else "NOT LIVE",
                                          c["label"][:58], where + " (" + c["status"] + ")"))
    lines.append("playable: false")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=STATUS)
    ap.add_argument("--src", type=Path, default=HERE.parent,
                    help="repo root holding src/ and tools/ (default: this checkout)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    args = ap.parse_args(argv)
    report = analyse(convert(make_cells()))
    cites = source_citations(args.src)
    report["compass_tables_agree"] = compass_tables_agree()
    report["citations"] = cites
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print(render(report, cites))
    ok = report["all_consistent"] and report["compass_tables_agree"]
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
