#!/usr/bin/env python3
"""gfx_a3_report.py -- G-ART A3: coverage, sharing, id plan and manifests over the per-area wall-set builds.

Reads the builds written by tools/gfx_wallset_build.py (one folder per PoR area: perid/8x8d1014|1015|1016.ctl,
build.json, coverage.json), and writes, under one new folder with 'data' in its path:
  report.json, report.md       per area: blocks, distinct sets, distinct wall arts per (set, facet), sharing with other
                               areas, pieces with no PoR source, the DOS id plan
  manifests/area-N.json        one manifest per area: wall_bindings identity (PoR slot n -> nibble n), art_sets = the ids
                               the plan gives that area's three sets (gfx_por_region / por_slice_build format)
  contact-sheet.png            the corridor sheets of all built areas in one grid, labelled by area

A set is identified by a hash of its 47 pieces (height, width, y-bearing, pixels). Two sets with the same hash are the
same art. The id plan gives every DISTINCT set one FRUA set id, so a single design can hold all areas; the DOS FRUA
set ids are 16 (ids 10..16 are the DC file, ids 1..9 the DB file: gfx-a1 section 2, boot.c:13591-13598; the DB side
is a HYPOTHESIS until checked).

Labels: MEAS = computed here from the build files. HYPOTHESIS = not established (the id plan, the DB file for ids 1..9).
Exit codes: 0 ok; 2 refused (bad input, output outside a data folder)."""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))

import gfx_wallset_build as wb  # noqa: E402
import wall_extract as we  # noqa: E402

SCHEMA = "openua.gfx-a3-report"
SCHEMA_VERSION = 1
TOOL = "tools/gfx_a3_report.py"
DC_IDS = tuple(range(10, 17))    # HYPOTHESIS split: ids 10..16 in the DC file (verified for 14..16 only)
DB_IDS = tuple(range(1, 10))     # HYPOTHESIS: ids 1..9 in the DB file
GROUP_FILE = {1: "8x8d1014.ctl", 2: "8x8d1015.ctl", 3: "8x8d1016.ctl"}


class Refusal(Exception):
    """A named refusal (exit 2)."""


def piece_key(p: Optional[Dict[str, Any]]) -> str:
    if p is None:
        return "none"
    px = bytes(p["px"][:p["h"] * p["w"]])
    return hashlib.sha256(repr((p["h"], p["w"], p["yb"], px)).encode()).hexdigest()[:16]


def set_pieces(set_bytes: bytes) -> List[Optional[Dict[str, Any]]]:
    """pieces 1..47 of one wall set (index 0 unused)."""
    return [None] + [we.piece(set_bytes, i) for i in range(1, wb.PIECES + 1)]


def set_key(keys: Sequence[str]) -> str:
    return hashlib.sha256(",".join(keys).encode()).hexdigest()[:12]


def facet_arts(keys: Sequence[str]) -> Dict[int, Tuple[str, ...]]:
    """facet -> the ten piece keys of that facet (d = -1..8), read from one set's piece keys (index 1..47)."""
    out: Dict[int, Tuple[str, ...]] = {}
    for f in range(wb.FACETS):
        out[f] = tuple(keys[wb.near_index(f, d) - 1] for d in wb.DEPTHS)
    return out


def load_area(folder: Path) -> Dict[str, Any]:
    build = json.loads((folder / "build.json").read_text(encoding="utf-8"))
    cov = json.loads((folder / "coverage.json").read_text(encoding="utf-8"))
    groups: Dict[int, Dict[str, Any]] = {}
    for g in (1, 2, 3):
        data = (folder / "perid" / GROUP_FILE[g]).read_bytes()
        pieces = set_pieces(data)
        keys = [piece_key(p) for p in pieces[1:]]
        groups[g] = {"set_key": set_key(keys), "piece_keys": keys, "facets": facet_arts(keys)}
    return {"folder": str(folder), "build": build, "coverage": cov.get("totals", {}), "groups": groups}


def analyse(areas: Dict[int, Dict[str, Any]]) -> Dict[str, Any]:
    """Sharing, distinct arts per area and the id plan (MEAS on the loaded builds)."""
    order: List[str] = []            # distinct set keys in first-appearance order
    owner_of: Dict[str, List[Tuple[int, int]]] = {}
    for a in sorted(areas):
        for g in (1, 2, 3):
            k = areas[a]["groups"][g]["set_key"]
            if k not in owner_of:
                order.append(k)
                owner_of[k] = []
            owner_of[k].append((a, g))
    plan_ids = list(DC_IDS) + list(DB_IDS)
    if len(order) > len(plan_ids):
        raise Refusal("%d distinct sets exceed the 16 DOS set ids" % len(order))
    id_of: Dict[str, int] = {}
    # ids 10..16 (DC) first, then 1..9 (DB) in first-appearance order
    for k, i in zip(order, plan_ids):
        id_of[k] = i
    per_area: Dict[int, Dict[str, Any]] = {}
    for a in sorted(areas):
        groups = areas[a]["groups"]
        set_ids = {g: id_of[groups[g]["set_key"]] for g in (1, 2, 3)}
        # distinct wall arts at (set, facet) level: a facet's ten pieces
        arts = {}
        for g in (1, 2, 3):
            for f in range(wb.FACETS):
                arts[(g, f)] = groups[g]["facets"][f]
        distinct_facet_arts = len(set(arts.values()))
        others = {}
        for g in (1, 2, 3):
            k = groups[g]["set_key"]
            share = sorted({b for (b, _gg) in owner_of[k] if b != a})
            others[g] = share
        per_area[a] = {
            "set_keys": {g: groups[g]["set_key"] for g in (1, 2, 3)},
            "set_ids": set_ids,
            "distinct_sets_in_area": len({groups[g]["set_key"] for g in (1, 2, 3)}),
            "distinct_facet_arts": distinct_facet_arts,
            "shared_with_areas": others,
            "unique_sets": sorted(g for g in (1, 2, 3) if len(set(o for (o, _x) in owner_of[groups[g]["set_key"]])) == 1),
            "coverage": areas[a]["coverage"],
            "group_blocks": areas[a]["build"].get("group_blocks"),
        }
    return {"distinct_sets_total": len(order), "id_plan": {str(id_of[k]): k for k in order},
            "per_area": per_area, "set_order": order}


def contact_sheet(folders: Dict[int, Path], out: Path) -> None:
    """One grid of the per-area corridor sheets (PNG written by the builder), labelled by area number."""
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:  # pragma: no cover
        raise Refusal("PIL is needed for the contact sheet: %s" % exc)
    tiles = []
    for a in sorted(folders):
        p = folders[a] / "corridor-sheet.png"
        if p.is_file():
            tiles.append((a, Image.open(p).convert("RGB")))
    if not tiles:
        raise Refusal("no corridor-sheet.png found")
    tw = max(t.size[0] for _a, t in tiles)
    th = max(t.size[1] for _a, t in tiles)
    cols = 2
    rows = (len(tiles) + cols - 1) // cols
    label_h = 18
    sheet = Image.new("RGB", (cols * (tw + 8) + 8, rows * (th + label_h + 8) + 8), (40, 40, 40))
    draw = ImageDraw.Draw(sheet)
    for i, (a, t) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = 8 + c * (tw + 8)
        y = 8 + r * (th + label_h + 8)
        draw.text((x + 4, y + 3), "PoR area %d" % a, fill=(255, 255, 255))
        sheet.paste(t, (x, y + label_h))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)


def manifest_for(area: int, set_ids: Dict[int, int]) -> Dict[str, Any]:
    return {"art_sets": [set_ids[1], set_ids[2], set_ids[3]],
            "wall_bindings": {str(s): s for s in range(1, wb.SLOTS + 1)}}


def write_md(rep: Dict[str, Any], missing: Dict[int, str]) -> str:
    lines = ["# G-ART A3: all areas (generated by %s)" % TOOL, "",
             "Distinct wall sets over all built areas: **%d** (set id plan: DC ids 10..16 then DB ids 1..9, HYPOTHESIS)."
             % rep["distinct_sets_total"], "",
             "| area | group blocks (set 1/2/3) | distinct sets | distinct facet arts | unique sets | shared with | exact / cropped / lost / empty | ids (1/2/3) |",
             "|---|---|---:|---:|---|---|---|---|"]
    for a, p in sorted(rep["per_area"].items()):
        cov = p["coverage"]
        shared = {g: v for g, v in p["shared_with_areas"].items()}
        lines.append("| %d | %s | %d | %d | %s | %s | %s / %s / %s / %s | %s |"
                     % (a, "/".join(str(b) if b is not None else "none" for b in (p["group_blocks"] or [])),
                        p["distinct_sets_in_area"], p["distinct_facet_arts"],
                        ",".join(str(g) for g in p["unique_sets"]) or "none",
                        "; ".join("set %d: %s" % (g, ",".join("area %d" % x for x in v) or "-") for g, v in shared.items()),
                        cov.get("own_written_exact"), cov.get("own_written_cropped"), cov.get("own_lost"),
                        cov.get("empty_pieces"),
                        "/".join(str(p["set_ids"][g]) for g in (1, 2, 3))))
    lines += ["", "Not built (MEAS from the builder's inputs): " + "; ".join("area %d: %s" % (a, why)
                                                                          for a, why in sorted(missing.items())), ""]
    if rep.get("borrowed"):
        lines += ["Borrowed sets (the table gives no block for them; HYPOTHESIS placeholder): "
                  + "; ".join("area %d set %d" % (b["area"], b["set"]) for b in rep["borrowed"]), ""]
    return "\n".join(lines) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--builds", required=True, type=Path, help="folder holding area-N build folders (read only)")
    ap.add_argument("--out", required=True, type=Path, help="new folder under a folder named data")
    ap.add_argument("--missing", action="append", default=[], metavar="AREA=REASON",
                    help="an area with no build, and why (kept in the report)")
    ap.add_argument("--borrowed", action="append", default=[], metavar="AREA:SET",
                    help="a set built from a block the table does not give (kept in the report), e.g. 8:3")
    args = ap.parse_args(argv)
    try:
        if "data" not in [p.lower() for p in args.out.resolve().parts]:
            raise Refusal("--out must be under a folder named data: %s" % args.out)
        folders: Dict[int, Path] = {}
        for p in sorted(args.builds.glob("area-*")):
            if (p / "build.json").is_file():
                folders[int(p.name.split("-")[1])] = p
        if not folders:
            raise Refusal("no area-N build folders under %s" % args.builds)
        areas = {a: load_area(p) for a, p in folders.items()}
        rep = analyse(areas)
        rep.update({"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": "a3-report-hypothesis",
                    "playable": False, "areas_built": sorted(folders)})
        missing = {}
        for m in args.missing:
            a, _, why = m.partition("=")
            missing[int(a)] = why
        rep["not_built"] = {str(a): w for a, w in sorted(missing.items())}
        borrowed = []
        for b in args.borrowed:
            a_s, _, g_s = b.partition(":")
            borrowed.append({"area": int(a_s), "set": int(g_s)})
        rep["borrowed"] = borrowed
        args.out.mkdir(parents=True, exist_ok=True)
        man_dir = args.out / "manifests"
        man_dir.mkdir(exist_ok=True)
        for a in sorted(folders):
            ids = rep["per_area"][a]["set_ids"]
            (man_dir / ("area-%d.json" % a)).write_text(json.dumps(manifest_for(a, ids), indent=1) + "\n",
                                                        encoding="utf-8", newline="\n")
        contact_sheet(folders, args.out / "contact-sheet.png")
        (args.out / "report.json").write_text(json.dumps(rep, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                                              newline="\n")
        (args.out / "report.md").write_text(write_md(rep, missing), encoding="utf-8", newline="\n")
    except (Refusal, wb.Refusal, OSError, ValueError, KeyError) as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 2
    print("gfx_a3_report: %d areas, %d distinct sets -> %s" % (len(folders), rep["distinct_sets_total"], args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
