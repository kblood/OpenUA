#!/usr/bin/env python3
"""gfx_walls_validate.py -- structural validator for a FRUA wall master (8X8DB.TLB / 8X8DC.TLB).

Task (G-ART P5b): the area-2 full-size build hung DOS while the same builder's full-size
builds for areas 3, 6 and 8 ran. This tool checks a master against the stock structure
(docs/hlib-format.md sections 1, 2, 3 and 5; the stock file read by tools/gfx_dos_tlb.py) so
that a malformed field can be found without DOS. It is read-only.

Checked, per master:
  * header: "HLIB" at 0, file size at 4 == length, pointer count (stored + 1) and the EOF
    pointer == length, tag "HLIB" at 12, magic 1;
  * pointer list: strictly increasing, inside the file, ptr[0] is the id table;
  * id table: WORD count, then (WORD set id, WORD 1-based pointer number) per entry; pointer
    numbers in range, set ids unique;
  * each set (HLIB header with tag "TILE", magic 0 as in the stock sets): its own pointer
    list, EOF == set length, items contiguous; 48 items (item 0 colour table, 1..47 pieces);
  * colour table (item 0): 8-byte header, ncolors <= 256, size = 8 + 3*ncolors + 4*nranges (+0 or 1 pad),
    first_col + ncolors <= 256, cmagic in {8, 24} (the stock value is 24);
  * piece (items 1..47): 8-byte image header: height > 0, signed vofs / hofs (WORD), width/4
    (BYTE, so width is a multiple of 4), method (BYTE). Methods 16 and 21 are uncompressed:
    the item must be 8 + width*height bytes long. Other methods are length-unchecked (noted).

Output per file: problems (empty = structurally clean) and per-set piece statistics (count,
max height and width, vofs and hofs range, total pixel bytes, method histogram).

Usage:
    python tools/gfx_walls_validate.py FILE [FILE ...] [--stock PATH] [--out DIR]
    python tools/gfx_walls_validate.py --scan data/work/gfx-a3h data/work/gfx-a2c --out DIR

With --stock, every piece's height / width / vofs / hofs is also compared with the stock set
of the same id: a piece that exceeds the stock maximum is listed (MEAS, not a rule).
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

SCHEMA = "openua.gfx-walls-validate"
SCHEMA_VERSION = 1
HDR_LEN = 16
ITEMS_PER_SET = 48           # item 0 colour table + 47 pieces (CW_NPIECE 48, boot.c:12415)
UNCOMPRESSED = (16, 21)
KNOWN_METHODS = (16, 17, 18, 21, 23, 25)
CMAGIC = (8, 24)
PAD = (0, 1)                 # the stock items are even-padded (the colour table of 37 colours spans 120, not 119)


def _s16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


def check_master(buf: bytes) -> Tuple[List[str], Optional[List[Tuple[int, int]]], Optional[List[int]]]:
    """(problems, id_table or None, pointer list or None) for the master header and pointers."""
    probs: List[str] = []
    if len(buf) < HDR_LEN or buf[:4] != b"HLIB":
        return ["master: no HLIB magic at 0"], None, None
    size = struct.unpack_from("<I", buf, 4)[0]
    if size != len(buf):
        probs.append("master: header size %d != file length %d" % (size, len(buf)))
    n = struct.unpack_from("<H", buf, 8)[0] + 1
    if buf[12:16] != b"HLIB":
        probs.append("master: tag at 12 is %r, not HLIB" % buf[12:16])
    if buf[11] != 1:
        probs.append("master: magic at 11 is %d, expected 1 (id table)" % buf[11])
    if HDR_LEN + 4 * n > len(buf):
        return probs + ["master: pointer list runs past the file"], None, None
    ptrs = list(struct.unpack_from("<%dI" % n, buf, HDR_LEN))
    if ptrs[-1] != len(buf):
        probs.append("master: EOF pointer %d != length %d" % (ptrs[-1], len(buf)))
    for i in range(n - 1):
        if not (ptrs[i] < ptrs[i + 1]):
            probs.append("master: pointer %d (%d) not below pointer %d (%d)" % (i, ptrs[i], i + 1, ptrs[i + 1]))
    if ptrs[0] != HDR_LEN + 4 * n:
        probs.append("master: id table at %d, expected right after the pointer list (%d)"
                     % (ptrs[0], HDR_LEN + 4 * n))
    idt = buf[ptrs[0]:ptrs[1]] if n > 1 else b""
    if len(idt) < 2:
        return probs + ["master: id table is too short"], None, ptrs
    count = struct.unpack_from("<H", idt, 0)[0]
    if 2 + 4 * count > len(idt):
        probs.append("master: id table count %d runs past its span (%d bytes)" % (count, len(idt)))
        count = (len(idt) - 2) // 4
    ids = [struct.unpack_from("<HH", idt, 2 + 4 * i) for i in range(count)]
    seen = set()
    for sid, pno in ids:
        if sid in seen:
            probs.append("master: set id %d listed twice" % sid)
        seen.add(sid)
        if not (1 <= pno <= n - 2):
            probs.append("master: set id %d points at pointer %d (sets are 1..%d)" % (sid, pno, n - 2))
    return probs, ids, ptrs


def check_set(sb: bytes, label: str) -> Tuple[List[str], Dict]:
    """(problems, info) for one HLIB/TILE set."""
    probs: List[str] = []
    info: Dict = {"label": label, "length": len(sb)}
    if len(sb) < HDR_LEN or sb[:4] != b"HLIB":
        return [label + ": no HLIB magic"], info
    if struct.unpack_from("<I", sb, 4)[0] != len(sb):
        probs.append("%s: header size %d != set length %d" % (label, struct.unpack_from("<I", sb, 4)[0], len(sb)))
    if sb[12:16] != b"TILE":
        probs.append("%s: tag %r, expected TILE" % (label, sb[12:16]))
    n = struct.unpack_from("<H", sb, 8)[0] + 1
    info["items"] = n - 1
    if n - 1 != ITEMS_PER_SET:
        probs.append("%s: %d items, expected %d" % (label, n - 1, ITEMS_PER_SET))
    if HDR_LEN + 4 * n > len(sb):
        return probs + ["%s: pointer list runs past the set" % label], info
    p = list(struct.unpack_from("<%dI" % n, sb, HDR_LEN))
    if p[-1] != len(sb):
        probs.append("%s: EOF pointer %d != set length %d" % (label, p[-1], len(sb)))
    for i in range(n - 1):
        if not (p[i] < p[i + 1]):
            probs.append("%s: item %d at %d is not below item %d at %d" % (label, i, p[i], i + 1, p[i + 1]))
    if p[0] != HDR_LEN + 4 * n:
        probs.append("%s: item 0 at %d, expected %d" % (label, p[0], HDR_LEN + 4 * n))
    # item 0: colour table
    if n > 1 and p[1] - p[0] >= 8:
        cyc, first, ncol, nrng, cmag = struct.unpack_from("<HHHBB", sb, p[0])
        info["palette"] = {"ncolors": ncol, "first_col": first, "nranges": nrng, "cmagic": cmag}
        if ncol > 256 or first + ncol > 256:
            probs.append("%s: colour table first %d + %d colours exceeds 256" % (label, first, ncol))
        if (p[1] - p[0]) - (8 + 3 * ncol + 4 * nrng) not in PAD:
            probs.append("%s: colour table span %d != 8 + 3*%d + 4*%d (+pad)" % (label, p[1] - p[0], ncol, nrng))
        if cmag not in CMAGIC:
            probs.append("%s: colour table cmagic %d not in %s" % (label, cmag, CMAGIC))
    else:
        probs.append("%s: item 0 is too short for a colour table" % label)
    # items 1..: pieces
    pieces = []
    methods: Dict[int, int] = {}
    for i in range(1, n - 1):
        a, b = p[i], p[i + 1]
        if b - a < 8 or a < 0 or b > len(sb):
            probs.append("%s: item %d span [%d,%d) is outside the set or too short" % (label, i, a, b))
            continue
        h, vo, ho, wq, meth = struct.unpack_from("<HHHBB", sb, a)
        vo, ho = _s16(vo), _s16(ho)
        w = wq * 4
        methods[meth] = methods.get(meth, 0) + 1
        rec = {"item": i, "h": h, "w": w, "vofs": vo, "hofs": ho, "method": meth, "span": b - a}
        pieces.append(rec)
        if meth not in KNOWN_METHODS:
            probs.append("%s: item %d method %d is not a stock method" % (label, i, meth))
        if h == 0:
            probs.append("%s: item %d has height 0" % (label, i))
        if w == 0:
            probs.append("%s: item %d has width 0" % (label, i))
        if meth in UNCOMPRESSED and (b - a) - (8 + w * h) not in PAD:
            probs.append("%s: item %d span %d != 8 + %d*%d (method %d)" % (label, i, b - a, w, h, meth))
    info["pieces"] = pieces
    info["methods"] = {str(k): v for k, v in sorted(methods.items())}
    if pieces:
        info["max_h"] = max(r["h"] for r in pieces)
        info["max_w"] = max(r["w"] for r in pieces)
        info["vofs_range"] = [min(r["vofs"] for r in pieces), max(r["vofs"] for r in pieces)]
        info["hofs_range"] = [min(r["hofs"] for r in pieces), max(r["hofs"] for r in pieces)]
        info["pixel_bytes"] = sum(r["w"] * r["h"] for r in pieces if r["method"] in UNCOMPRESSED)
    return probs, info


def validate(buf: bytes, name: str = "master") -> Dict:
    """Full check of one master: header, pointers, id table, and every set."""
    probs, ids, ptrs = check_master(buf)
    sets: Dict[int, Dict] = {}
    if ids is not None and ptrs is not None:
        for sid, pno in ids:
            a, b = ptrs[pno], ptrs[pno + 1]
            sp, si = check_set(buf[a:b], "set %d" % sid)
            probs.extend(sp)
            si["offset"] = a
            si["span"] = b - a
            sets[sid] = si
    return {"file": name, "length": len(buf), "problems": probs, "ids": [s for s, _ in (ids or [])],
            "sets": sets}


def stock_maxima(stock: Dict) -> Dict[int, Dict]:
    out = {}
    for sid, s in stock["sets"].items():
        out[sid] = {"max_h": s.get("max_h", 0), "max_w": s.get("max_w", 0),
                    "vofs": s.get("vofs_range", [0, 0]), "hofs": s.get("hofs_range", [0, 0])}
    return out


def beyond_stock(rep: Dict, stock: Dict) -> List[Dict]:
    """Pieces that exceed the stock maximum of the same id (MEAS, not a rule)."""
    rows = []
    maxima = stock_maxima(stock)
    for sid, s in rep["sets"].items():
        m = maxima.get(sid)
        if m is None:
            continue
        for r in s.get("pieces", []):
            why = []
            if r["h"] > m["max_h"]:
                why.append("h %d > stock %d" % (r["h"], m["max_h"]))
            if r["w"] > m["max_w"]:
                why.append("w %d > stock %d" % (r["w"], m["max_w"]))
            if not (m["vofs"][0] <= r["vofs"] <= m["vofs"][1]):
                why.append("vofs %d outside stock %s" % (r["vofs"], m["vofs"]))
            if not (m["hofs"][0] <= r["hofs"] <= m["hofs"][1]):
                why.append("hofs %d outside stock %s" % (r["hofs"], m["hofs"]))
            if why:
                rows.append({"set": sid, "item": r["item"], "why": why})
    return rows


def _report_md(reps: List[Dict]) -> str:
    L = ["# Structural validation of wall masters (gfx P5b)", "",
         "Status: STATIC, read-only. Rules: docs/hlib-format.md; stock file: DISK2/8X8DC.TLB.", ""]
    L.append("| file | length | problems | sets | max piece h x w (over sets) |")
    L.append("|---|---:|---:|---:|---|")
    for r in reps:
        hs = [s.get("max_h", 0) for s in r["sets"].values()]
        ws = [s.get("max_w", 0) for s in r["sets"].values()]
        L.append("| %s | %d | %d | %d | %s |" % (r["file"], r["length"], len(r["problems"]), len(r["sets"]),
                                                  "%d x %d" % (max(hs), max(ws)) if hs else "-"))
    L.append("")
    for r in reps:
        if r["problems"]:
            L.append("## %s: problems" % r["file"])
            L.extend("- " + p for p in r["problems"][:40])
            L.append("")
    return "\n".join(L) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--scan", nargs="*", default=None, help="folders to search for 8X8DB/8X8DC .TLB files")
    ap.add_argument("--stock", default=None, help="stock master for the beyond-stock comparison")
    ap.add_argument("--out", default=None, help="write gfx_walls_validate.json and .md here")
    args = ap.parse_args(argv)
    paths: List[Path] = [Path(f) for f in args.files]
    for d in args.scan or []:
        for ext in ("*.TLB", "*.tlb"):
            for p in sorted(Path(d).rglob(ext)):
                if p.name.upper() in ("8X8DB.TLB", "8X8DC.TLB"):
                    paths.append(p)
    stock = None
    if args.stock:
        stock = validate(Path(args.stock).read_bytes(), str(args.stock))
    reps = []
    for p in paths:
        rep = validate(p.read_bytes(), str(p))
        if stock is not None:
            rep["beyond_stock"] = beyond_stock(rep, stock)
        reps.append(rep)
    doc = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "playable": False,
           "stock": args.stock, "files": reps}
    for r in reps:
        print("%s: %d problem(s), %d set(s)" % (r["file"], len(r["problems"]), len(r["sets"])))
    if args.out:
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "gfx_walls_validate.json").write_text(json.dumps(doc, indent=1, sort_keys=True), encoding="utf-8")
        (out / "gfx_walls_validate.md").write_text(_report_md(reps), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
