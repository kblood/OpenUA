#!/usr/bin/env python3
"""Per-area wall-group census of a FRUA design folder (read only).

For each GEOnnn.DAT in a design folder this prints:

  * the three wall-set ids HDR[4..6] (Wall1, Wall2, Wall3) and the wall library
    and set each id names (the port's wallset_for_id, src/engine/boot.c:13591);
  * the texture-slot histogram of the edge bytes, grouped as the engine groups
    them: slots 1-5 -> Wall1, 6-10 -> Wall2, 11-15 -> Wall3 (boot.c:13600-13613,
    wall_slot_for_edge), with the low nibble as the slot and the high nibble
    (the wall type) ignored;
  * optionally, the faces that carry the requested slots (--slots), as
    (readout, facing, byte) rows: the readout is (row, col) as geo.entry_point
    reports it, and the facing is the compass direction of the face, as the
    engine's facing codes: 0 = N, 2 = E, 4 = S, 6 = W (the face is the one the
    party sees straight ahead from that cell when facing that way).

Nothing is written unless --json is given. Every number here is read from the
GEO files; the labels (which set looks like what, which slot draws) are not.

Usage:
    python tools/por_group2_wall_census.py data/work/frua-dos/game/PORSLICE.DSN
    python tools/por_group2_wall_census.py DESIGN --areas 10,11 --slots 6,10 --json OUT.json

Run: python -m pytest tests/test_por_group2_wall_census.py -q -p no:cacheprovider
"""
import argparse
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo  # noqa: E402

GEO_RE = re.compile(r"^GEO(\d{3})\.DAT$", re.IGNORECASE)
DIR_NAMES = ("N", "E", "S", "W")      # edge bytes 0..3 (docs/geo-format.md, GEOGRIDS.TXT 1-4)
FACING_OF_DIR = (0, 2, 4, 6)          # compass facing codes for N, E, S, W (entry facing 6 = W)
GROUP_NAMES = ("Wall1", "Wall2", "Wall3")

# Library sizes observed from the install's DISK2 (8X8DB.TLB: entries 1..9; 8X8DC.TLB:
# entries 1..7, which are set ids 10..16). Used only to flag an id past the library.
DB_SETS = 9
DC_SETS = 7


def group_of_slot(slot):
    """Wall group of a texture slot 1..15 (boot.c:13600-13613); None for slot 0 (no face)."""
    if slot == 0:
        return None
    return (slot - 1) // 5


def facet_of_slot(slot):
    """Facet 0..4 within its group (boot.c facet_for_edge): the piece is item 8/18/27/36/45."""
    return None if slot == 0 else (slot - 1) % 5


def wallset_for_id(wid):
    """The library and set an HDR wall-set id names (boot.c:13591 wallset_for_id).
    Returns None for id 0 and 255 (no wall set: overland), else a dict."""
    if wid < 1 or wid == 255:
        return None
    if wid < 10:
        lib, sid, n_sets = "8X8DB", wid, DB_SETS
    else:
        lib, sid, n_sets = "8X8DC", wid - 9, DC_SETS
    return {"id": wid, "lib": lib, "set": sid,
            "in_library": 1 <= sid <= n_sets}


def census_geo(g):
    """One area's census from a parsed Geo: ids, per-slot and per-group edge counts."""
    slots = [0] * 16
    for c in range(g.width):
        for r in range(g.height):
            cell = g.cell(c, r)
            for d in range(4):
                slots[cell[d] & 0x0F] += 1
    ids = [int(g.hdr[4 + i]) for i in range(3)]
    groups = []
    for i in range(3):
        lo, hi = 5 * i + 1, 5 * i + 5
        counts = {s: slots[s] for s in range(lo, hi + 1)}
        groups.append({"group": GROUP_NAMES[i], "wall_id": ids[i],
                       "wallset": wallset_for_id(ids[i]),
                       "slots": counts, "faces": sum(counts.values())})
    return {"width": g.width, "height": g.height, "hdr_4_6": ids,
            "slot0_edges": slots[0], "slots": slots[1:], "groups": groups,
            "start": list(g.entry_point(0))}


def faces_with_slots(g, wanted):
    """Every edge carrying a slot in `wanted`: (row, col, facing, dir, byte, slot, facet)."""
    out = []
    for c in range(g.width):
        for r in range(g.height):
            cell = g.cell(c, r)
            for d in range(4):
                b = cell[d]
                s = b & 0x0F
                if s and s in wanted:
                    out.append({"row": r, "col": c, "facing": FACING_OF_DIR[d],
                                "compass": DIR_NAMES[d], "byte": b, "slot": s,
                                "group": GROUP_NAMES[group_of_slot(s)],
                                "facet": facet_of_slot(s)})
    return out


def census_folder(folder, areas=None, slots=()):
    """Census of every GEO*.DAT in `folder`, keyed by area number (the GEO number)."""
    folder = os.fspath(folder)
    names = sorted(n for n in os.listdir(folder) if GEO_RE.match(n))
    out = {"folder": folder, "areas": {}, "skipped": []}
    for name in names:
        area = int(GEO_RE.match(name).group(1))
        if areas is not None and area not in areas:
            continue
        with open(os.path.join(folder, name), "rb") as fh:
            data = fh.read()
        try:
            g = geo.Geo.parse(data)
        except geo.GeoError as exc:
            out["skipped"].append({"file": name, "reason": str(exc)})
            continue
        rec = census_geo(g)
        rec["file"] = name
        rec["faces"] = faces_with_slots(g, set(slots)) if slots else []
        out["areas"][area] = rec
    return out


def _fmt_set(w):
    if w is None:
        return "none (overland/no set)"
    flag = "" if w["in_library"] else " PAST-LIBRARY"
    return "%s set %d%s" % (w["lib"], w["set"], flag)


def format_census(doc, show_faces=False):
    lines = []
    lines.append("design folder: %s   GEO files read: %d   skipped: %d"
                 % (doc["folder"], len(doc["areas"]), len(doc["skipped"])))
    lines.append("")
    lines.append("%5s %-10s | %-14s | %-26s %-26s %-26s | %5s %5s"
                 % ("area", "file", "HDR[4..6]", "Wall1 (1-5)", "Wall2 (6-10)",
                    "Wall3 (11-15)", "slot6", "slotA"))
    for area in sorted(doc["areas"]):
        a = doc["areas"][area]
        cols = []
        for gr in a["groups"]:
            cols.append("%3d id%-2d %s" % (gr["faces"], gr["wall_id"],
                                           _fmt_set(gr["wallset"])))
        lines.append("%5d %-10s | %-14s | %-26s %-26s %-26s | %5d %5d"
                     % (area, a["file"], "%d,%d,%d" % tuple(a["hdr_4_6"]),
                        cols[0][:26], cols[1][:26], cols[2][:26],
                        a["slots"][5], a["slots"][9]))
    lines.append("")
    lines.append("texture-slot histogram (edge bytes, slots 1..15; slot 0 = blank):")
    for area in sorted(doc["areas"]):
        a = doc["areas"][area]
        hist = " ".join("%d:%d" % (i + 1, n) for i, n in enumerate(a["slots"]))
        lines.append("  area %d  (slot0=%d)  %s" % (area, a["slot0_edges"], hist))
    if show_faces:
        lines.append("")
        for area in sorted(doc["areas"]):
            a = doc["areas"][area]
            if not a["faces"]:
                continue
            lines.append("faces with the requested slots, area %d (readout = row,col; "
                         "facing N=0 E=2 S=4 W=6):" % area)
            for f in a["faces"]:
                lines.append("  readout %2d,%-2d facing %s (%d)  byte 0x%02X  slot %2d  "
                             "%s facet %d" % (f["row"], f["col"], f["compass"], f["facing"],
                                              f["byte"], f["slot"], f["group"], f["facet"]))
    for sk in doc["skipped"]:
        lines.append("skipped %s: %s" % (sk["file"], sk["reason"]))
    return "\n".join(lines) + "\n"


def _parse_list(text, cast=int):
    return tuple(cast(x) for x in text.split(",") if x.strip()) if text else ()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="design folder holding GEOnnn.DAT files")
    ap.add_argument("--areas", default="", help="comma list of area numbers (default: all)")
    ap.add_argument("--slots", default="", help="comma list of slots to list as faces, e.g. 6,10")
    ap.add_argument("--json", default="", help="also write the census as JSON to this path")
    args = ap.parse_args(argv)
    areas = set(_parse_list(args.areas)) or None
    slots = _parse_list(args.slots)
    doc = census_folder(args.folder, areas=areas, slots=slots)
    sys.stdout.write(format_census(doc, show_faces=bool(slots)))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=1, sort_keys=True, default=str)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
