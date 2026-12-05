#!/usr/bin/env python3
"""gfx_q3_hang_compare.py -- static comparison of the full-size wall masters and designs (G-ART round Q, T-Q3).

Question: why does the full-size area-2 build hang DOS in the multi-area PORSLICE design while the full-size
builds of areas 3, 6 and 8 run (docs/gfx-a3h-fullsize.md section 9, docs/gfx-wallset-build.md)? This tool
only reads files. It tabulates, per full-size or cropped 8X8DC master and per design folder:

  * master: header fields (size, pointer count, tag, magic), the EOF pointer, the id table (set id ->
    pointer number), per-set byte offset and span, item count, palette header, piece headers
    (height, width, vofs, hofs, method), the number of loader reads a set needs at the 32766-byte
    chunk the engine uses (src/engine/boot.c:41583, jt401(refnum, buffer, 32766)), and the beyond-stock
    rows of tools/gfx_walls_validate.py;
  * design: GEO files, their art-set header HDR[4..6] (geo.py), the GAME001 start-area byte (offset 48,
    tools/gfx_p11_area_designs.py START_AREA_OFFSET), and the wall bytes of every cell decoded as
    slot = byte & 0x0f (1..15) and type = byte & 0xf0 (hackdocs GEOGRIDS.TXT, read only);
  * per GEO load: the byte sum of the sets its HDR names, taken from the given master and the stock
    DISK2/8X8DB.TLB (ids 1..9) and DISK2/8X8DC.TLB (ids 10..16), so a design that loads more is visible.

Labels: every number is MEAS (computed here from named files). Causes are not decided by this tool;
docs/gfx-q3-area2-hang.md ranks them as HYPOTHESIS.

Usage:
    python tools/gfx_q3_hang_compare.py --stock "G:/Games/Unlimited Adventures/DISK2/8X8DC.TLB" \\
        --db "G:/Games/Unlimited Adventures/DISK2/8X8DB.TLB" \\
        --master full2=data/work/gfx-a3h/area2/full-r0/8X8DC.TLB --master full3=... \\
        --design slice=data/work/frua-dos/game/PORSLICE.DSN --ref full3 --out data/work/gfx-q3

The tool writes gfx_q3_hang_compare.json and gfx_q3_hang_compare.md into --out and nothing else.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import geo  # noqa: E402  (tools/geo.py, read only)
import gfx_walls_validate as wv  # noqa: E402

SCHEMA = "openua.gfx-q3-hang-compare"
SCHEMA_VERSION = 1

# The loader's chunk size: src/engine/boot.c:41538 and :41583 (jt401(refnum, buffer, 32766)). The DOSBox-X
# log of the hung run carries the same read as "INT 21h READ ... DX=ba08h CX=7ffeh" (T15.8).
READ_CHUNK = 32766
# Pool sizes quoted in src/engine/boot.c:12944-12960 (Mac-faithful pool, 450K). The DOS pool is UNKNOWN.
MAC_POOL_BYTES = 450 * 1024
CONVERTED_IDS = (14, 15, 16)
PIECE_KEYS = ("h", "w", "vofs", "hofs", "method", "span")
START_AREA_OFFSET = 48          # tools/gfx_p11_area_designs.py START_AREA_OFFSET (GAME001.DAT)


def _sha12(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def reads_for(span: int, chunk: int = READ_CHUNK) -> int:
    """Number of loader reads of `chunk` bytes that a set of `span` bytes needs (ceil)."""
    if span <= 0:
        return 0
    return int(math.ceil(span / float(chunk)))


def last_read_bytes(span: int, chunk: int = READ_CHUNK) -> int:
    """Bytes in the final read of a set (chunk when the span is an exact multiple)."""
    n = reads_for(span, chunk)
    return span - (n - 1) * chunk if n else 0


def wall_byte_fields(v: int) -> Tuple[int, int]:
    """(slot, type) of one wall byte, per hackdocs GEOGRIDS.TXT: slot = low nibble, type = high nibble."""
    return v & 0x0F, v & 0xF0


def master_profile(buf: bytes, label: str) -> Dict:
    """Structural profile of one wall master. Uses tools/gfx_walls_validate.validate for the checks."""
    rep = wv.validate(buf, label)
    prof: Dict = {
        "label": label,
        "length": len(buf),
        "sha12": _sha12(buf),
        "problems": rep["problems"],
        "header": {},
        "ids": rep["ids"],
        "sets": {},
    }
    if len(buf) >= 16 and buf[:4] == b"HLIB":
        n = struct.unpack_from("<H", buf, 8)[0] + 1
        ptrs = list(struct.unpack_from("<%dI" % n, buf, 16)) if 16 + 4 * n <= len(buf) else []
        prof["header"] = {
            "magic": buf[:4].decode("latin-1"),
            "size_field": struct.unpack_from("<I", buf, 4)[0],
            "pointer_count": n,
            "tag12": buf[12:16].decode("latin-1"),
            "magic11": buf[11],
            "eof_pointer": ptrs[-1] if ptrs else None,
            "pointers": ptrs,
        }
    for sid, s in rep["sets"].items():
        off = s["offset"]
        span = s["span"]
        pieces = s.get("pieces", [])
        headers = [(r["h"], r["w"], r["vofs"], r["hofs"], r["method"], r["span"]) for r in pieces]
        prof["sets"][str(sid)] = {
            "offset": off,
            "end": off + span,
            "span": span,
            "items": s["items"],
            "palette": s.get("palette"),
            "n_pieces": len(pieces),
            "max_h": s.get("max_h"),
            "max_w": s.get("max_w"),
            "vofs_range": s.get("vofs_range"),
            "hofs_range": s.get("hofs_range"),
            "pixel_bytes": s.get("pixel_bytes"),
            "methods": s.get("methods"),
            "largest_piece_span": max((r["span"] for r in pieces), default=0),
            "reads_at_chunk": reads_for(span),
            "last_read_bytes": last_read_bytes(span),
            "offset_above_0xffff": off > 0xFFFF,
            "sha12": _sha12(buf[off:off + span]),
            "piece_headers": headers,
        }
    prof["converted_span_total"] = sum(prof["sets"][str(i)]["span"] for i in CONVERTED_IDS
                                       if str(i) in prof["sets"])
    return prof


def design_profile(dsn: Path, label: str) -> Dict:
    """Header and wall-byte profile of one design folder (read only)."""
    out: Dict = {"label": label, "folder": str(dsn), "geos": {}, "start_area": None,
                 "problems": []}
    game = dsn / "GAME001.DAT"
    if game.is_file():
        raw = game.read_bytes()
        out["start_area"] = raw[START_AREA_OFFSET] if len(raw) > START_AREA_OFFSET else None
    else:
        out["problems"].append("no GAME001.DAT")
    geos = sorted(dsn.glob("GEO*.DAT"))
    if not geos:
        out["problems"].append("no GEO*.DAT")
    all_sets: set = set()
    for gp in geos:
        raw = gp.read_bytes()
        try:
            g = geo.Geo.parse(raw)
        except Exception as exc:  # noqa: BLE001 - reported, not hidden
            out["problems"].append("%s: %s" % (gp.name, exc))
            continue
        sets = [int(v) for v in g.hdr[4:7]]
        all_sets.update(sets)
        slots, types, nonzero, maxbyte = set(), set(), 0, 0
        for c in range(16):
            for r in range(16):
                cell = g.cell(c, r)
                for i in range(4):
                    v = cell[i]
                    if v:
                        nonzero += 1
                        slot, typ = wall_byte_fields(v)
                        if slot:
                            slots.add(slot)
                        types.add(typ)
                        maxbyte = max(maxbyte, v)
        out["geos"][gp.name] = {
            "size": len(raw),
            "sha12": _sha12(raw),
            "hdr_sets": sets,
            "wall_bytes_nonzero": nonzero,
            "max_wall_byte": maxbyte,
            "slots_used": sorted(slots),
            "max_slot": max(slots) if slots else 0,
            "types_used": sorted(types),
        }
    out["art_sets_union"] = sorted(all_sets)
    return out


def load_sum_per_geo(design: Dict, masters: Dict[str, Dict], db: Optional[Dict]) -> Dict[str, Dict]:
    """Per GEO: bytes of the sets its HDR names, for one master (ids 10..16) plus the stock DB (ids 1..9)."""
    rows: Dict[str, Dict] = {}
    for gname, gi in design["geos"].items():
        row: Dict = {"hdr_sets": gi["hdr_sets"], "bytes": {}}
        total = 0
        for sid in gi["hdr_sets"]:
            size = None
            if sid >= 10 and sid in masters.get("_dc", {}).get("sets_int", {}):
                size = masters["_dc"]["sets_int"][sid]
            elif sid < 10 and db is not None and sid in db.get("sets_int", {}):
                size = db["sets_int"][sid]
            row["bytes"][str(sid)] = size
            total += size or 0
        row["total_bytes"] = total
        rows[gname] = row
    return rows


def _attach_int_sets(prof: Dict) -> Dict:
    prof["sets_int"] = {int(k): v["span"] for k, v in prof["sets"].items()}
    return prof


def piece_header_diff(a: Dict, b: Dict, sid: str) -> List[int]:
    """Item numbers (1-based) whose piece header differs between two masters for one set id."""
    ha = a["sets"].get(sid, {}).get("piece_headers", [])
    hb = b["sets"].get(sid, {}).get("piece_headers", [])
    diffs = []
    for i in range(max(len(ha), len(hb))):
        pa = ha[i] if i < len(ha) else None
        pb = hb[i] if i < len(hb) else None
        if pa != pb:
            diffs.append(i + 1)
    return diffs


def beyond_stock_count(prof: Dict, stock_prof: Dict) -> Optional[int]:
    """Count of beyond-stock piece rows (tools/gfx_walls_validate.beyond_stock), per master."""
    if not stock_prof:
        return None
    # piece_headers rows are (h, w, vofs, hofs, method, span); beyond_stock needs item, h, w, vofs, hofs.
    rep = {"sets": {int(k): {"pieces": [{"item": i + 1, "h": p[0], "w": p[1], "vofs": p[2], "hofs": p[3]}
                                       for i, p in enumerate(v["piece_headers"])]}
                    for k, v in prof["sets"].items()}}
    stock_like = {"sets": {int(k): {"max_h": v["max_h"], "max_w": v["max_w"],
                                    "vofs_range": v["vofs_range"], "hofs_range": v["hofs_range"]}
                           for k, v in stock_prof["sets"].items()}}
    return len(wv.beyond_stock(rep, stock_like))


def build_report(stock_buf: Optional[bytes], db_buf: Optional[bytes],
                 masters: Sequence[Tuple[str, bytes]], designs: Sequence[Tuple[str, Path]],
                 ref: Optional[str]) -> Dict:
    stock_prof = _attach_int_sets(master_profile(stock_buf, "stock DISK2/8X8DC")) if stock_buf else None
    db_prof = _attach_int_sets(master_profile(db_buf, "stock DISK2/8X8DB")) if db_buf else None
    profs = [_attach_int_sets(master_profile(b, l)) for l, b in masters]
    ref_label = ref or (profs[0]["label"] if profs else None)
    ref_prof = next((p for p in profs if p["label"] == ref_label), None)
    for p in profs:
        p["beyond_stock_rows"] = beyond_stock_count(p, stock_prof) if stock_prof else None
        p["piece_header_diff_vs_ref"] = {
            sid: piece_header_diff(ref_prof, p, sid) for sid in p["sets"]
        } if ref_prof and ref_prof is not p else {}
    dprofs = [design_profile(p, l) for l, p in designs]
    loads = {}
    for d in dprofs:
        for p in profs:
            loads.setdefault(d["label"], {})[p["label"]] = load_sum_per_geo(
                d, {"_dc": p}, db_prof)
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "read_chunk": READ_CHUNK,
        "mac_pool_bytes": MAC_POOL_BYTES,
        "stock": stock_prof,
        "db": db_prof,
        "masters": profs,
        "designs": dprofs,
        "loads": loads,
        "ref": ref_label,
    }


def _md(rep: Dict) -> str:
    L = ["# gfx_q3_hang_compare (MEAS, static)", "",
         "Labels: MEAS = computed here from the named files. Read only.", ""]
    L.append("## Masters")
    L.append("")
    L.append("| label | length | sha12 | problems | set 14 span | set 15 | set 16 | converted total | 14-16 reads at 32766 | "
             "beyond-stock rows | piece headers differing from ref |")
    L.append("|---|---:|---|---:|---:|---:|---:|---:|---|---:|---|")
    for p in rep["masters"]:
        s = p["sets"]
        g = lambda k: s.get(k, {}).get("span", "-")
        reads = "/".join(str(s[k]["reads_at_chunk"]) for k in ("14", "15", "16") if k in s)
        diff = {k: len(v) for k, v in p.get("piece_header_diff_vs_ref", {}).items() if v}
        L.append("| %s | %d | %s | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            p["label"], p["length"], p["sha12"], len(p["problems"]), g("14"), g("15"), g("16"),
            p["converted_span_total"], reads or "-", p.get("beyond_stock_rows"),
            ", ".join("set %s: %d" % kv for kv in diff.items()) or "none"))
    L.append("")
    L.append("Reference for piece headers: `%s`." % rep["ref"])
    L.append("")
    L.append("## Designs")
    L.append("")
    L.append("| design | GEO | size | sha12 | HDR[4..6] | wall bytes nonzero | max wall byte | max slot | types |")
    L.append("|---|---|---:|---|---|---:|---:|---:|---|")
    for d in rep["designs"]:
        for gname, gi in d["geos"].items():
            L.append("| %s | %s | %d | %s | %s | %d | %d | %d | %s |" % (
                d["label"], gname, gi["size"], gi["sha12"], gi["hdr_sets"], gi["wall_bytes_nonzero"],
                gi["max_wall_byte"], gi["max_slot"], gi["types_used"]))
        L.append("")
        L.append("%s: start area %s; art sets used in the design: %s; problems: %s" % (
            d["label"], d["start_area"], d["art_sets_union"], d["problems"] or "none"))
        L.append("")
    if rep["loads"]:
        L.append("## Bytes each GEO loads from a master (sets its HDR names, ids 1..9 from stock DB)")
        L.append("")
        for dl, per_m in rep["loads"].items():
            for ml, geos in per_m.items():
                L.append("### design %s x master %s" % (dl, ml))
                L.append("")
                L.append("| GEO | HDR sets | bytes per set | total |")
                L.append("|---|---|---|---:|")
                for gname, row in geos.items():
                    L.append("| %s | %s | %s | %d |" % (gname, row["hdr_sets"], row["bytes"], row["total_bytes"]))
                L.append("")
    return "\n".join(L) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--stock", default=None, help="stock DISK2/8X8DC.TLB (read only)")
    ap.add_argument("--db", default=None, help="stock DISK2/8X8DB.TLB (read only), ids 1..9")
    ap.add_argument("--master", action="append", default=[], metavar="LABEL=PATH")
    ap.add_argument("--design", action="append", default=[], metavar="LABEL=DIR")
    ap.add_argument("--ref", default=None, help="master label used as the piece-header reference")
    ap.add_argument("--out", required=True, help="folder for gfx_q3_hang_compare.json and .md")
    args = ap.parse_args(argv)

    def split(item: str) -> Tuple[str, str]:
        if "=" not in item:
            raise SystemExit("expected LABEL=PATH, got %r" % item)
        lab, path = item.split("=", 1)
        return lab.strip(), path.strip()

    stock_buf = Path(args.stock).read_bytes() if args.stock else None
    db_buf = Path(args.db).read_bytes() if args.db else None
    masters = []
    for item in args.master:
        lab, path = split(item)
        masters.append((lab, Path(path).read_bytes()))
    designs = [(lab, Path(path)) for lab, path in (split(i) for i in args.design)]
    rep = build_report(stock_buf, db_buf, masters, designs, args.ref)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "gfx_q3_hang_compare.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    (out / "gfx_q3_hang_compare.md").write_text(_md(rep), encoding="utf-8")
    print("wrote %s and %s" % (out / "gfx_q3_hang_compare.json", out / "gfx_q3_hang_compare.md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
