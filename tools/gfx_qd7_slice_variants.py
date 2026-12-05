#!/usr/bin/env python3
"""Q-D7: build two variants of the PORSLICE design for the area-2 full-size hang test.

gfx-q3 (docs/gfx-q3-area2-hang.md) ranks the causes of the PORSLICE hang with the full-size area-2
master. Q-D4b showed the master draws in a single-area design, so the hang is slice-specific.
This tool writes the two designs that split the remaining slice-specific causes:

  A  (--a NAME)  the slice WITHOUT GEO028..GEO033 (the six GEOs that also name set 16), rank 3.
  B  (--b NAME)  the slice with all 29 GEOs, but GEO028..GEO033 rebound from set 16 to the stock set 13
                 (HDR[6] 16 -> 13; nothing else changed).

Reading: A hangs -> rank 3 is not the cause. A draws and B draws -> the full set 16 named by
GEO028..033 is the cause (rank 3). A draws and B hangs -> the GEO count / resident size
(rank 1), not set 16.

The SAVE\\ folder is copied too, because a SAVE folder created after DOSBox-X starts froze the
roster in Q-D4b. Reads the source design; writes only the two output folders, refusing to
overwrite. GAME001.DAT is copied unchanged (start area 10).

  python tools/gfx_qd7_slice_variants.py --src data/work/frua-dos/game/PORSLICE.DSN \\
      --out data/work/gfx-qd7 --a SLICEA --b SLICEB
"""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import geo  # noqa: E402

DROP = tuple(range(28, 34))     # GEO028..GEO033
SET_FROM, SET_TO = 16, 13       # HDR[6]: converted set 16 -> stock set 13


class Refusal(Exception):
    pass


def _sha12(b):
    return hashlib.sha256(b).hexdigest()[:12]


def rebind(raw, set_from=SET_FROM, set_to=SET_TO):
    """GEO bytes with every HDR[4..6] entry equal to set_from replaced by set_to; nothing else."""
    g = geo.Geo.parse(raw)
    if g.build() != raw[:geo.GEO_SIZE]:
        raise Refusal("GEO does not round-trip through geo.py; refusing to rewrite it")
    for i in range(4, 7):
        if g.hdr[i] == set_from:
            g.hdr[i] = set_to
    return g.build() + raw[geo.GEO_SIZE:]


def build(src, out, name_a, name_b):
    src, out = Path(src), Path(out)
    geos = sorted(src.glob("GEO*.DAT"))
    if not (src / "GAME001.DAT").is_file() or not geos:
        raise Refusal("%s is not a design folder (GAME001.DAT and GEO*.DAT needed)" % src)
    dirs = {"A": out / (name_a + ".DSN"), "B": out / (name_b + ".DSN")}
    for d in dirs.values():
        if d.exists():
            raise Refusal("%s exists; refusing to overwrite" % d)
    report = {"src": str(src), "variants": {}}
    for tag, d in dirs.items():
        d.mkdir(parents=True)
        shutil.copy2(src / "GAME001.DAT", d / "GAME001.DAT")
        if (src / "SAVE").is_dir():
            shutil.copytree(src / "SAVE", d / "SAVE")
        files = {}
        for gp in geos:
            num = int(gp.stem[3:])
            raw = gp.read_bytes()
            if num in DROP:
                if tag == "A":
                    continue
                new = rebind(raw)
                if geo.Geo.parse(new).hdr[4:7] == geo.Geo.parse(raw).hdr[4:7]:
                    raise Refusal("%s names no set %d" % (gp.name, SET_FROM))
            else:
                new = raw
            (d / gp.name).write_bytes(new)
            files[gp.name] = {"sha12": _sha12(new), "hdr_sets": list(geo.Geo.parse(new).hdr[4:7]),
                              "changed": new != raw}
        report["variants"][tag] = {"folder": str(d), "geo_count": len(files), "geos": files}
    (out / "variants.json").write_text(json.dumps(report, indent=1))
    return report


def single_area(base, geo_file, save_from, out, name):
    """Q-D8: the single-area design `base` (one GEO) with that GEO's bytes replaced by `geo_file`
    (same file name as in base, so GAME001's start area still points at it), plus SAVE\\ from
    `save_from`. Refuses unless base holds exactly one GEO and the HDRs are byte-identical."""
    base, geo_file, out = Path(base), Path(geo_file), Path(out)
    geos = sorted(base.glob("GEO*.DAT"))
    if len(geos) != 1 or not (base / "GAME001.DAT").is_file():
        raise Refusal("%s must hold GAME001.DAT and exactly one GEO" % base)
    new = geo_file.read_bytes()
    if geo.Geo.parse(new).hdr != geo.Geo.parse(geos[0].read_bytes()).hdr:
        raise Refusal("HDR of %s differs from %s; the swap would change more than the area body"
                      % (geo_file, geos[0]))
    d = out / (name + ".DSN")
    if d.exists():
        raise Refusal("%s exists; refusing to overwrite" % d)
    d.mkdir(parents=True)
    shutil.copy2(base / "GAME001.DAT", d / "GAME001.DAT")
    (d / geos[0].name).write_bytes(new)
    if save_from and (Path(save_from) / "SAVE").is_dir():
        shutil.copytree(Path(save_from) / "SAVE", d / "SAVE")
    rep = {"folder": str(d), "geo": geos[0].name, "from": str(geo_file), "sha12": _sha12(new),
           "replaced_sha12": _sha12(geos[0].read_bytes())}
    (out / (name + ".json")).write_text(json.dumps(rep, indent=1))
    return rep


def clear_hooks(raw):
    """Q-D9: GEO bytes with every cell's event hook (MAP byte 4) set to 0; walls, zones, ENCR,
    STRG and HDR unchanged. Returns (bytes, number of cells cleared)."""
    g = geo.Geo.parse(raw)
    if g.build() != raw[:geo.GEO_SIZE]:
        raise Refusal("GEO does not round-trip through geo.py; refusing to rewrite it")
    n = 0
    for c in range(g.width):
        for r in range(g.height):
            o = g._cell_off(c, r) + 4
            if g.map[o]:
                g.map[o] = 0
                n += 1
    return g.build() + raw[geo.GEO_SIZE:], n


def hooks_cleared_design(design, out, name):
    """Copy of the single-area `design` (GAME001, one GEO, SAVE) with clear_hooks applied to its GEO."""
    design, out = Path(design), Path(out)
    geos = sorted(design.glob("GEO*.DAT"))
    if len(geos) != 1:
        raise Refusal("%s must hold exactly one GEO" % design)
    d = out / (name + ".DSN")
    if d.exists():
        raise Refusal("%s exists; refusing to overwrite" % d)
    shutil.copytree(design, d)
    new, n = clear_hooks(geos[0].read_bytes())
    if not n:
        raise Refusal("%s has no hooked cells" % geos[0])
    (d / geos[0].name).write_bytes(new)
    rep = {"folder": str(d), "geo": geos[0].name, "cleared": n, "sha12": _sha12(new)}
    (out / (name + ".json")).write_text(json.dumps(rep, indent=1))
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--src", required=True, help="PORSLICE design (also the SAVE source for --c)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--a", default="SLICEA")
    ap.add_argument("--b", default="SLICEB")
    ap.add_argument("--c", default=None, help="Q-D8: write only the single-area design NAME")
    ap.add_argument("--c-base", default=None, help="Q-D8: single-area base design (one GEO)")
    ap.add_argument("--c-geo", default="GEO010.DAT", help="Q-D8: GEO in --src to carry over")
    ap.add_argument("--d", default=None, help="Q-D9: write NAME = --d-from with every cell hook cleared")
    ap.add_argument("--d-from", default=None, help="Q-D9: single-area design to copy (e.g. SLICEC.DSN)")
    args = ap.parse_args(argv)
    try:
        if args.d:
            if not args.d_from:
                raise Refusal("--d needs --d-from")
            r = hooks_cleared_design(args.d_from, Path(args.out), args.d)
            print("D: %s, %s, %d hooks cleared (sha12 %s)" % (r["folder"], r["geo"], r["cleared"], r["sha12"]))
            return 0
        if args.c:
            if not args.c_base:
                raise Refusal("--c needs --c-base")
            r = single_area(args.c_base, Path(args.src) / args.c_geo, args.src, Path(args.out), args.c)
            print("C: %s, %s <- %s (sha12 %s)" % (r["folder"], r["geo"], r["from"], r["sha12"]))
            return 0
        rep = build(args.src, args.out, args.a, args.b)
    except (Refusal, geo.GeoError) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    for tag, v in rep["variants"].items():
        changed = [k for k, x in v["geos"].items() if x["changed"]]
        print("%s: %s, %d GEOs, changed %s" % (tag, v["folder"], v["geo_count"], changed or "none"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
