#!/usr/bin/env python3
"""G-ART A4g: bind one converted event's picture field in a design copy (default: nothing bound).

The FRUA event record (20 bytes, tools/geo.py `set_combat` / `set_message`) keeps its picture id at
byte 6 (`ev[6]`, GEOEVENT.TXT "07 Picture#"). Byte 7 bit 7 selects the arm in `l442e`
(`src/engine/boot.c`): bit 7 SET (byte 7 = 128) sends the id to the PIC slot (`PIC%c1%03d.tlb`);
bit 7 CLEAR (byte 7 = 0) sends it to the SPRIT slot (root `SPRIT.TLB`). The engine's own comment
there calls bit 7 "sprite"; the slot names and the live DOS runs (A4h, 2026-11-27) say otherwise.
A picture therefore needs byte 7 = 128. Bits 0-6 of byte 7 are not ours and must be 0 before we bind.
This tool writes byte 6 = picture id and byte 7 bit 7 of one event record, of one GEO file, into a
COPY of a design folder. Nothing else changes.

What it refuses:
  - an event whose type is not combat (1 or 33) or message (2);
  - an event whose picture byte is already non-zero (no silent overwrite);
  - an event whose byte 7 has any of bits 0-6 set (those are not ours; bit 7 is set by this tool);
  - a picture id outside 1..239 (a pic id; ids >= 240 are bigpics, a different path);
  - a GEO file that does not parse and rebuild to the same bytes (the round-trip guard);
  - an output folder that is not new or empty, or that is not under a folder named `data`.

The design folder is read only. Per-id picture files (for example PICA1004.TLB from
tools/gfx_pic_dos.py) can be copied into the output design folder with --add.

Usage:
    python tools/gfx_event_picture.py --design data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN \
        --geo GEO010.DAT --event 17 --picture 4 --add data/work/gfx-a4g/pica1004/PICA1004.TLB \
        --out data/work/por-slice/run-por-pic/final/PORSLICE.DSN
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import List, Optional, Sequence

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import geo  # noqa: E402

TOOL = "tools/gfx_event_picture.py"
PIC_BYTE = 6            # ev[6]: picture id
ART_BYTE = 7            # ev[7]: bit 7 selects the arm (set = PIC slot, clear = SPRIT slot)
ART_PIC = 128           # ev[7] value for a picture bound to the PIC arm
EVENT_TYPES = (1, 2, 33)  # combat, message, random combat (geo.set_combat / set_message)
PIC_MAX = 239


class Refusal(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def validate_out(out: Path) -> Path:
    out_abs = out.resolve()
    if not any(p.name.lower() == "data" for p in out_abs.parents):
        raise Refusal("--out %s must have an ancestor folder named data" % out)
    if out_abs.exists():
        if not out_abs.is_dir():
            raise Refusal("--out exists and is not a folder")
        if any(out_abs.iterdir()):
            raise Refusal("--out is not empty; use a new or empty folder")
    return out_abs


def bind_bytes(geo_bytes: bytes, event: int, picture_id: int) -> tuple:
    """-> (new GEO bytes, meta). Raises Refusal; never changes anything but byte 6 of one record."""
    if not 1 <= picture_id <= PIC_MAX:
        raise Refusal("picture id %d outside the pic range 1..%d" % (picture_id, PIC_MAX))
    try:
        g = geo.Geo.parse(geo_bytes)
    except Exception as e:  # geo raises GeoError / struct errors on a bad file
        raise Refusal("GEO does not parse: %s" % e)
    if g.build() != geo_bytes:
        raise Refusal("GEO does not rebuild to the same bytes (round-trip guard)")
    n_events = len(g.encr) // geo.EVENT_SIZE
    if not 0 <= event < n_events:
        raise Refusal("event %d out of range 0..%d" % (event, n_events - 1))
    rec = g.event(event)
    if rec[0] not in EVENT_TYPES:
        raise Refusal("event %d is type %d; only combat (1, 33) and message (2) take a picture here"
                      % (event, rec[0]))
    if rec[PIC_BYTE] != 0:
        raise Refusal("event %d already has picture %d; refusing to overwrite" % (event, rec[PIC_BYTE]))
    if rec[ART_BYTE] & 0x7F:
        raise Refusal("event %d art byte is %d; bits 0-6 are set, refusing" % (event, rec[ART_BYTE]))
    new = bytearray(g.encr)
    off = event * geo.EVENT_SIZE + PIC_BYTE
    new[off] = picture_id
    new[event * geo.EVENT_SIZE + ART_BYTE] = ART_PIC   # bit 7 set = PIC arm in l442e
    g.encr = new
    out = g.build()
    diffs = [i for i, (a, b) in enumerate(zip(geo_bytes, out)) if a != b]
    if len(out) != len(geo_bytes):
        raise Refusal("length changed: %d -> %d" % (len(geo_bytes), len(out)))
    expected = 1 if rec[ART_BYTE] == ART_PIC else 2   # the id, plus the art byte if it was clear
    if len(diffs) != expected:
        raise Refusal("%d bytes changed, expected %d" % (len(diffs), expected))
    meta = {"tool": TOOL, "event": event, "event_type": rec[0], "byte": PIC_BYTE, "old": 0,
            "new": picture_id, "art_byte_old": rec[ART_BYTE], "art_byte_new": ART_PIC,
            "file_offset": diffs[0], "geo_sha256_before": sha256(geo_bytes),
            "geo_sha256_after": sha256(out)}
    return out, meta


def bind_design(design: Path, geo_name: str, event: int, picture_id: int, out: Path,
                add: Sequence[Path] = ()) -> dict:
    src_geo = design / geo_name
    if not src_geo.is_file():
        raise Refusal("%s not found in %s" % (geo_name, design))
    out_abs = validate_out(out)
    new_geo, meta = bind_bytes(src_geo.read_bytes(), event, picture_id)
    shutil.copytree(design, out_abs)
    (out_abs / geo_name).write_bytes(new_geo)
    added = []
    for f in add:
        if not f.is_file():
            raise Refusal("--add %s is not a file" % f)
        shutil.copy2(f, out_abs / f.name)
        added.append({"name": f.name, "sha256": sha256(f.read_bytes())})
    meta.update({"design_in": str(design), "design_out": str(out_abs), "geo": geo_name, "added": added})
    (out_abs.parent / "bind.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--design", required=True, type=Path)
    ap.add_argument("--geo", required=True, help="e.g. GEO010.DAT")
    ap.add_argument("--event", required=True, type=int)
    ap.add_argument("--picture", required=True, type=int)
    ap.add_argument("--add", action="append", default=[], type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args(argv)
    try:
        meta = bind_design(args.design, args.geo, args.event, args.picture, args.out, args.add)
    except Refusal as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 2
    print("bound event %d of %s to picture %d (byte %d, file offset %d); wrote %s"
          % (meta["event"], meta["geo"], meta["new"], meta["byte"], meta["file_offset"], meta["design_out"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
