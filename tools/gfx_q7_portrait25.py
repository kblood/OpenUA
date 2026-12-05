#!/usr/bin/env python3
"""G-ART round Q, wave 2, T-Q7: portrait id 25 on PoR text 136 (the ragged old woman), static only.

Status: STATIC. Nothing here runs DOS or touches a window. playable: false.

What it does (reads the area-2 walls design from the D5e backup; writes only under data/work/gfx-q2/t-q7/):
1. Locates text 136 in the design. The three-way check is written to the output: (a) a cell's special byte N
   selects ENCR event N-1 (docs/geo-format.md); (b) the hook cell of that event; (c) the event's message line
   points at the STRG string holding the woman text. The match of PoR text 136 to the STRG string is by content
   ("RAGGED OLD WOMAN"), ASSUME.
2. Stages a TEST-ONLY variant with tools/gfx_portrait_check.py (imported, unchanged, start-variant rule): the
   event index is bound to picture 234 (PICF1234.TLB, composite of HEAD2 25 over BODY1 25) and entry point 0 is
   moved onto the hook cell.
3. Reads the staged variant back with independent checks: event bytes 6/7, entry point and hook, the composite
   decoded by the DOS decoder against the PoR source pixels, the palette item, and the file hashes.

Usage:
    python tools/gfx_q7_portrait25.py --install "G:/Games/Pool of Radiance/POOLRAD"
Exit codes: 0 read-back ok, 1 read-back failed, 2 refused.
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))

import geo  # noqa: E402
import gfx_event_picture as gep  # noqa: E402
import gfx_portrait_check as gpk  # noqa: E402
import gfx_portrait_compose as gpc2  # noqa: E402

TOOL = "tools/gfx_q7_portrait25.py"
TEXT_ID = 136
COMPOSITE_ID = 25          # HEAD2 25 over BODY1 25 (D5d, pairing by eye: ASSUME)
PICTURE = 234              # PICF1234.TLB
TEXT_NEEDLE = "RAGGED OLD WOMAN"   # PoR text 136 in the FRUA STRG of GEO010 (ASSUME: matched by content)
PORTRAIT_FACING = 6        # facing of stock entry 0 in GEO010 (MEAS: HDR entry 0 = row 15, col 4, facing 6)
GEO_NAME = "GEO010.DAT"
DEFAULT_DESIGN = REPO / "data" / "work" / "frua-dos-backup-D5e" / "PORSLICE.DSN"
DEFAULT_OUT = REPO / "data" / "work" / "gfx-q2" / "t-q7"


class Refusal(Exception):
    pass


def guard_design(design: Path) -> Path:
    """Only a frua-dos backup may be read here; the live work copy is refused."""
    d = design.resolve()
    parts = [p.lower() for p in d.parts]
    if "frua-dos" in parts:
        raise Refusal("%s is the live DOS work copy; use data/work/frua-dos-backup-D5e" % d)
    if not any(p.startswith("frua-dos-backup") for p in parts):
        raise Refusal("%s is not under a frua-dos backup folder" % d)
    return d


def guard_out(out: Path, install: Path) -> Path:
    o = out.resolve()
    inst = install.resolve()
    if o == inst or inst in o.parents or o in inst.parents:
        raise Refusal("output overlaps the install")
    if "data" not in [p.name for p in o.parents]:
        raise Refusal("%s must sit under a folder named data" % o)
    return o


def find_text_event(geo_bytes: bytes, needle: str = TEXT_NEEDLE) -> dict:
    """The three-way record of the event that shows the woman text. Refuses unless exactly one."""
    g = geo.Geo.parse(geo_bytes)
    strings = g.strg_read()
    hits = [i for i, s in enumerate(strings) if needle in s.upper()]
    if len(hits) != 1:
        raise Refusal("needle %r matches %d STRG strings (need 1)" % (needle, len(hits)))
    strg_1based = hits[0] + 1
    events: List[int] = []
    for idx in range(len(g.encr) // geo.EVENT_SIZE):
        if g.event_type(idx) in (2, 14) and strg_1based in g.message(idx)["lines"]:
            events.append(idx)
    if len(events) != 1:
        raise Refusal("STRG %d is shown by %d message events (need 1)" % (strg_1based, len(events)))
    ev = events[0]
    hooks = sorted(gpk.hooks_by_event(geo_bytes).get(ev, []))
    if not hooks:
        raise Refusal("event %d has no hook cell (no cell with special byte %d)" % (ev, ev + 1))
    return {"text_id_pora": TEXT_ID, "strg_1based": strg_1based, "strg_text": strings[hits[0]],
            "event_0based": ev, "event_type": g.event_type(ev), "message_lines": g.message(ev)["lines"],
            "special_byte_for_event": ev + 1, "hook_cells_col_row": hooks}


def stage(install: Path, design: Path, out_dir: Path) -> dict:
    design = guard_design(design)
    geo_bytes = (design / GEO_NAME).read_bytes()
    found = find_text_event(geo_bytes)
    col, row = found["hook_cells_col_row"][0]
    out_dir = guard_out(out_dir, install)
    variant = out_dir / "variant" / "PORSLICE.DSN"
    pic_bytes = gpc2.gpd.build_dos_pic(gpk.ppd_frame(install, COMPOSITE_ID))
    name = gpc2.gpd.design_name(PICTURE)
    try:
        gpk.build_start_variant(design, GEO_NAME, found["event_0based"], PICTURE, name,
                                pic_bytes, variant, (row, col, PORTRAIT_FACING))
    except gpk.Refusal as e:
        raise Refusal(str(e))
    return {"found": found, "variant": variant, "pic_file": name,
            "entry": {"row": row, "col": col, "facing": PORTRAIT_FACING}}


def readback(install: Path, variant: Path, found: dict) -> dict:
    """Independent read-back of a staged variant. Each check is a boolean; ok = all True."""
    checks: Dict[str, bool] = {}
    gb = (variant / GEO_NAME).read_bytes()
    g = geo.Geo.parse(gb)
    ev = found["event_0based"]
    rec = g.event(ev)
    checks["event_type_is_message"] = g.event_type(ev) in (2, 14)
    checks["event_byte6_is_picture"] = rec[6] == PICTURE
    checks["event_byte7_is_pic_arm"] = rec[7] == gep.ART_PIC
    checks["event_lines_unchanged"] = g.message(ev)["lines"] == found["message_lines"]
    row, col, facing = g.entry_point(0)
    checks["entry0_is_hook_cell_of_event"] = (col, row) in gpk.hooks_by_event(gb).get(ev, [])
    checks["entry0_facing_is_portrait_facing"] = facing == PORTRAIT_FACING
    checks["entry_cell_special_is_event"] = g.cell_special(col, row) == ev + 1
    pic_path = variant / gpc2.gpd.design_name(PICTURE)
    checks["pic_file_present"] = pic_path.is_file()
    pic_tlb = pic_path.read_bytes() if pic_path.is_file() else b""
    items = gpk.items_of(pic_tlb) if pic_tlb else []
    checks["pic_has_palette_and_picture"] = len(items) == 2
    if items:
        src_items = gpk.items_of(gpc2.gpd.build_dos_pic(gpk.ppd_frame(install, COMPOSITE_ID)))
        w, h, pix = gpk.pixels_of_pic_item(items[1])
        src = bytes(gpk.FRUA_BASE + v for v in gpk.composite_pixels(install, COMPOSITE_ID))
        checks["pic_size_88x88"] = (w, h) == (gpk.PIC_W, gpk.PIC_H)
        checks["pic_decodes_to_composite_source"] = pix == src
        checks["pic_palette_equals_build"] = items[0] == src_items[0]
    return {"status": "MEAS", "variant_design": str(variant), "geo_sha256": gpk.sha256(gb),
            "pic_file": pic_path.name, "pic_sha256": gpk.sha256(pic_tlb) if pic_tlb else None,
            "checks": checks, "ok": bool(checks) and all(checks.values())}


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", type=Path, required=True)
    ap.add_argument("--design", type=Path, default=DEFAULT_DESIGN)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args(argv)
    try:
        staged = stage(args.install, args.design, args.out_dir)
    except (Refusal, gpk.Refusal, geo.GeoError) as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 2
    rb = readback(args.install, staged["variant"], staged["found"])
    report = {"tool": TOOL, "text_id_pora": TEXT_ID, "composite_id": COMPOSITE_ID,
              "picture": PICTURE, "found": staged["found"], "entry": staged["entry"],
              "readback": rb}
    (args.out_dir / "t-q7-readback.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))
    return 0 if rb["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
