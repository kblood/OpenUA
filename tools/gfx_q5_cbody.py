#!/usr/bin/env python3
"""G-ART wave 2, task T-Q5: party-icon CBODY study (static, read only).

Decodes the root FRUA library `DISK3/CBODY.TLB` (HLIB/TILE leaf, magic 1) and the PoR
`CBODY.DAX` (128 blocks, 24x24 4bpp), lists both, draws a contact sheet of each, and writes a
PROPOSED 128 -> 98-image mapping. Nothing is decided here: the mapping is a shape-match
hypothesis (decision U6 stays with the user). No DOS run, no install write, no commit.

Usage:
    python tools/gfx_q5_cbody.py [--frua <CBODY.TLB>] [--por <CBODY.DAX>] [--out <dir>]

Defaults come from OPENUA_FRUA_DOS and OPENUA_POR_INSTALL. `--out` must be inside a folder
named `data` of this repository and is created if missing. Output goes only to that folder.

Format sources (read from tools/art_convert.py, docs/hlib-format.md section 1a-1c, and
TLBFORM notes quoted there):
  TLB leaf: u32 size @4, u16 stored count @8 (items = stored, pointers = stored + 1, the last
  pointer is EOF), byte @11 magic (1 = id table present), tag 'TILE' @12, pointer list @16.
  magic 1: ptr[0] = id table (u16 n, then n x (u16 id, u16 pointer-#)), ptr[1] = colour table,
  ptr[2..count-1] = images. Image entry: u16 height, i16 voff, i16 hoff, u8 width/4, u8 method,
  then payload. Method 21 = one 4-plane Mode-X block (plane-major, one byte per pixel).
  Method 17 = AND plane then OR plane (2 x Mode-X block). Width = width/4 * 4 (art_convert
  `planarize`/`deplanarize`, plane p holds x = p, p+4, ...).
  DAX: u16 TOC size @0 (9 bytes per entry: u8 block id, u32 offset, u16 raw, u16 comp), data
  after the TOC. Block = 17-byte header (u16 height, u16 width/8, u16 x, u16 y, u8 item count,
  8 bytes) then 4bpp chunky rows, high nibble = left pixel (por_pic_decode `_nibbles` rule).

Labels in the report: MEAS = read from the files; ASSUME = taken without proof; HYPOTHESIS =
not settled. The shape match uses index 0 as transparent (ASSUME).
"""
import argparse
import csv
import json
import os
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

FRUA_ROOT_ENV = "OPENUA_FRUA_DOS"
POR_ROOT_ENV = "OPENUA_POR_INSTALL"
DEFAULT_FRUA_ROOT = "G:/Games/Unlimited Adventures"
DEFAULT_POR_ROOT = "G:/Games/Pool of Radiance"

EGA16 = [
    (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
    (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
    (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
    (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
]

PICTURE_METHODS = (21, 17)  # DOS drawing methods seen in the FRUA CBODY library (MEAS)


class BadFile(Exception):
    pass


def frua_path(arg):
    if arg:
        return Path(arg)
    root = os.environ.get(FRUA_ROOT_ENV, DEFAULT_FRUA_ROOT)
    return Path(root) / "DISK3" / "CBODY.TLB"


def por_path(arg):
    if arg:
        return Path(arg)
    root = os.environ.get(POR_ROOT_ENV, DEFAULT_POR_ROOT)
    return Path(root) / "POOLRAD" / "CBODY.DAX"


# ---------------------------------------------------------------- pixel helpers


def modex_to_linear(payload, w, h):
    """Mode-X, plane-major, 4 planes, w/4 bytes per plane row -> linear w*h bytes."""
    if w % 4 or len(payload) != w * h:
        raise BadFile("modex block %dx%d needs %d bytes, has %d" % (w, h, w * h, len(payload)))
    out = bytearray(w * h)
    k = 0
    for p in range(4):
        for y in range(h):
            for x in range(p, w, 4):
                out[y * w + x] = payload[k]
                k += 1
    return bytes(out)


def nibbles_to_linear(pix, w, h):
    """4bpp chunky, two pixels per byte, high nibble = left pixel."""
    row = w // 2
    if len(pix) != row * h:
        raise BadFile("4bpp block %dx%d needs %d bytes, has %d" % (w, h, row * h, len(pix)))
    out = bytearray(w * h)
    for y in range(h):
        for i in range(row):
            b = pix[y * row + i]
            out[y * w + 2 * i] = b >> 4
            out[y * w + 2 * i + 1] = b & 0x0F
    return bytes(out)


FRUA_TRANSPARENT = 255   # boot.c:7063 "255 transparency"; the histogram has 35169 px at 255 (MEAS)
POR_TRANSPARENT = 0      # ASSUME: index 0 is the background in the 4bpp PoR blocks


def mask_iou(a, b, ta=POR_TRANSPARENT, tb=POR_TRANSPARENT):
    """IoU of the opaque masks (value != transparent index) of two equal-size grids."""
    inter = union = 0
    for x, y in zip(a, b):
        ma, mb = x != ta, y != tb
        if ma and mb:
            inter += 1
        if ma or mb:
            union += 1
    return (inter / union) if union else 0.0


# ---------------------------------------------------------------- FRUA TLB


def parse_tlb(data):
    if len(data) < 16:
        raise BadFile("TLB shorter than its header")
    if data[12:16] != b"TILE":
        raise BadFile("tag at 12 is %r, not TILE" % data[12:16])
    magic = data[11]
    count = struct.unpack_from("<H", data, 8)[0]
    nptr = count + 1
    ptrs = list(struct.unpack_from("<%dI" % nptr, data, 16))
    if ptrs[-1] != len(data):
        raise BadFile("EOF pointer %d != file size %d" % (ptrs[-1], len(data)))
    ids = []
    colour = None
    if magic == 1:
        t0 = ptrs[0]
        n = struct.unpack_from("<H", data, t0)[0]
        for i in range(n):
            sid, pnum = struct.unpack_from("<HH", data, t0 + 2 + 4 * i)
            ids.append({"id": sid, "ptr_no": pnum})
        colour = _colour_table(data, ptrs[1], ptrs[2])
        image_ptr_range = range(2, count)
    else:
        image_ptr_range = range(1, count)
    images = []
    for i in image_ptr_range:
        images.append({"ptr_index": i, "start": ptrs[i], "end": ptrs[i + 1]})
    return {"count": count, "magic": magic, "pointers": nptr, "ptrs": ptrs,
            "id_table": ids, "colour": colour, "images": images}


def _colour_table(data, start, end):
    """Colour table: u16 cycling, u16 first colour, u16 count, u8 cycle count, u8 type (0x18)."""
    if end - start < 8:
        return None
    cyc, first, ncol = struct.unpack_from("<HHH", data, start)
    btype = data[start + 7]
    rgb = []
    for i in range(ncol):
        o = start + 8 + 3 * i
        if o + 3 > end:
            break
        rgb.append(tuple(data[o:o + 3]))
    return {"cycling": cyc, "first": first, "count": ncol, "type_byte": btype, "rgb": rgb,
            "bytes": end - start}


def decode_tlb_image(data, ent):
    blob = data[ent["start"]:ent["end"]]
    if len(blob) < 8:
        raise BadFile("image entry shorter than its 8-byte header")
    height, voff, hoff = struct.unpack_from("<Hhh", blob, 0)
    w4, method = blob[6], blob[7]
    payload = blob[8:]
    w = w4 * 4
    out = {"ptr_index": ent["ptr_index"], "bytes": len(blob), "height": height,
           "voff": voff, "hoff": hoff, "w4": w4, "method": method, "width": w,
           "payload": len(payload)}
    if method == 21 and len(payload) == w * height:
        out["kind"] = "single"
        out["grids"] = [modex_to_linear(payload, w, height)]
    elif method == 17 and len(payload) == 2 * w * height:
        half = w * height
        out["kind"] = "mask_pair"
        out["grids"] = [modex_to_linear(payload[:half], w, height),
                        modex_to_linear(payload[half:], w, height)]
    else:
        out["kind"] = "unhandled"
        out["grids"] = []
    return out


# ---------------------------------------------------------------- PoR DAX


def rle_decode(comp, raw_size):
    """Signed-byte RLE (docs/dax-format.md section 2): c < 0x80 literal c+1 bytes, else repeat 256-c."""
    out = bytearray()
    i = 0
    while i < len(comp):
        c = comp[i]
        i += 1
        if c < 0x80:
            out += comp[i:i + c + 1]
            i += c + 1
        else:
            if i >= len(comp):
                raise BadFile("RLE repeat run has no byte")
            out += bytes([comp[i]]) * (256 - c)
            i += 1
    if len(out) != raw_size:
        raise BadFile("RLE output %d != raw size %d" % (len(out), raw_size))
    return bytes(out)


def parse_dax(data):
    if len(data) < 2:
        raise BadFile("DAX too short")
    toc = struct.unpack_from("<H", data, 0)[0]
    if toc == 0 or toc % 9:
        raise BadFile("DAX TOC size %d is not a positive multiple of 9" % toc)
    base = 2 + toc
    entries = []
    expected = 0
    for i in range(toc // 9):
        o = 2 + 9 * i
        bid = data[o]
        off = struct.unpack_from("<I", data, o + 1)[0]
        raw, comp = struct.unpack_from("<HH", data, o + 5)
        if off != expected:
            raise BadFile("DAX data chain not contiguous at TOC %d" % i)
        entries.append({"toc_index": i, "block_id": bid, "raw": raw, "comp": comp,
                        "offset": off})
        expected += comp
    if base + expected != len(data):
        raise BadFile("DAX data does not end at EOF")
    for e in entries:
        o = base + e["offset"]
        e["blob"] = rle_decode(data[o:o + e["comp"]], e["raw"])
    return entries


def decode_por_block(blob):
    if len(blob) < 17:
        raise BadFile("block shorter than 17-byte header")
    height, wdiv8, x, y = struct.unpack_from("<HHHH", blob, 0)
    count = blob[8]
    w = wdiv8 * 8
    item = height * (w // 2)
    if count != 1 or len(blob) != 17 + item:
        raise BadFile("block not a single %dx%d 4bpp frame (count %d, %d bytes)"
                      % (w, height, count, len(blob)))
    return {"width": w, "height": height, "grid": nibbles_to_linear(blob[17:], w, height),
            "header": {"x": x, "y": y, "count": count}}


# ---------------------------------------------------------------- sheets


def contact_sheet(path, grids, cols, scale, palette_for):
    try:
        from PIL import Image
    except Exception:  # pragma: no cover - environment without Pillow
        return False
    n = len(grids)
    rows = (n + cols - 1) // cols
    cell = 24 * scale + 6
    img = Image.new("RGB", (cols * cell, rows * cell), (40, 40, 48))
    for i, g in enumerate(grids):
        if g is None:
            continue
        cx, cy = (i % cols) * cell + 3, (i // cols) * cell + 3
        tile = Image.new("RGB", (24, 24))
        px = tile.load()
        for y in range(24):
            for x in range(24):
                px[x, y] = palette_for(g[y * 24 + x])
        img.paste(tile.resize((24 * scale, 24 * scale), Image.NEAREST), (cx, cy))
    img.save(path)
    return True


def _frua_colour(palette):
    def f(idx):
        if palette and palette["rgb"]:
            j = idx - palette["first"]
            if 0 <= j < len(palette["rgb"]):
                return palette["rgb"][j]
        return (idx * 17 % 256, idx * 17 % 256, idx * 17 % 256)
    return f


def _por_colour(idx):
    return EGA16[idx & 15]


# ---------------------------------------------------------------- main study


def run(frua_file, por_file, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    fdata = frua_file.read_bytes()
    pdata = por_file.read_bytes()
    tlb = parse_tlb(fdata)
    fimgs = [decode_tlb_image(fdata, e) for e in tlb["images"]]
    pent = parse_dax(pdata)
    pblocks = []
    for e in pent:
        try:
            d = decode_por_block(e["blob"])
            pblocks.append({**e, "ok": True, **d})
        except BadFile as exc:
            pblocks.append({**e, "ok": False, "error": str(exc), "grid": None})

    # FRUA id for each image: id table entries whose pointer-# lands on the image's pointer index
    ptr_to_id = {}
    for ent in tlb["id_table"]:
        ptr_to_id.setdefault(ent["ptr_no"], []).append(ent["id"])
    for f in fimgs:
        ids = ptr_to_id.get(f["ptr_index"], [])
        f["id"] = ids[0] if ids else None
        f["id_count"] = len(ids)

    # Proposed mapping: shape match, index 0 transparent (ASSUME). HYPOTHESIS only.
    por_ok = [p for p in pblocks if p["ok"]]
    matches = []
    best_por_for_frua = {}
    for f in fimgs:
        g = f["grids"][0] if f["grids"] else None
        if g is None:
            matches.append({"frua_ptr": f["ptr_index"], "frua_id": f["id"], "best_por_toc": None,
                            "iou": None})
            continue
        best = (-1.0, None)
        for p in por_ok:
            if p["width"] != 24 or p["height"] != 24:
                continue
            s = mask_iou(g, p["grid"], FRUA_TRANSPARENT, POR_TRANSPARENT)
            if s > best[0]:
                best = (s, p["toc_index"])
        matches.append({"frua_ptr": f["ptr_index"], "frua_id": f["id"],
                        "best_por_toc": best[1], "iou": round(best[0], 4)})
        best_por_for_frua[f["ptr_index"]] = best[1]
    matched_toc = {m["best_por_toc"] for m in matches if m["best_por_toc"] is not None}
    mapping_rows = []
    id_by_toc = {}
    for m in matches:
        if m["best_por_toc"] is not None:
            id_by_toc.setdefault(m["best_por_toc"], []).append(m)
    for p in pblocks:
        hits = id_by_toc.get(p["toc_index"], [])
        if hits:
            top = max(hits, key=lambda m: m["iou"])
            status = "mapped (HYPOTHESIS, shape match)"
            frua = "slot %d id %s" % (top["frua_ptr"], top["frua_id"])
            iou = top["iou"]
        else:
            status = "no FRUA image matches best (proposed drop candidate, U6 undecided)"
            frua = ""
            iou = None
        mapping_rows.append({"por_toc_index": p["toc_index"], "por_block_id": p["block_id"],
                             "por_ok": p["ok"], "status": status, "frua_match": frua,
                             "iou": iou})

    # Histograms (MEAS): index values used by FRUA and by PoR.
    fhist = {}
    for f in fimgs:
        for g in f["grids"][:1]:
            for v in g:
                fhist[v] = fhist.get(v, 0) + 1
    phist = {}
    for p in por_ok:
        for v in p["grid"]:
            phist[v] = phist.get(v, 0) + 1

    report = {
        "frua": {"path": str(frua_file), "bytes": len(fdata), "count_field": tlb["count"],
                 "magic": tlb["magic"], "pointer_slots": tlb["pointers"],
                 "id_table_entries": len(tlb["id_table"]),
                 "images": len(fimgs),
                 "kinds": _count([f["kind"] for f in fimgs]),
                 "methods": _count([f["method"] for f in fimgs]),
                 "heights": _count([f["height"] for f in fimgs]),
                 "widths": _count([f["width"] for f in fimgs]),
                 "ids_below_128": sorted(e["id"] for e in tlb["id_table"] if e["id"] < 128),
                 "ids_128_up": sorted(e["id"] for e in tlb["id_table"] if e["id"] >= 128),
                 "colour_table": None if tlb["colour"] is None else {
                     k: v for k, v in tlb["colour"].items() if k != "rgb"},
                 "colour_rgb_first4": (tlb["colour"] or {}).get("rgb", [])[:4],
                 "index_histogram": dict(sorted(fhist.items()))},
        "por": {"path": str(por_file), "bytes": len(pdata), "blocks": len(pent),
                "blocks_ok": len(por_ok),
                "block_errors": [p.get("error") for p in pblocks if not p["ok"]],
                "raw_neq_comp": sum(1 for e in pent if e["raw"] != e["comp"]),
                "block_ids": [e["block_id"] for e in pent],
                "index_histogram": dict(sorted(phist.items()))},
        "matches": matches,
        "mapping": mapping_rows,
        "coverage": {"por_rows": len(mapping_rows),
                     "por_mapped": sum(1 for r in mapping_rows if r["frua_match"]),
                     "por_dropped_candidates": sum(1 for r in mapping_rows if not r["frua_match"]),
                     "frua_images": len(fimgs), "frua_slots": tlb["pointers"] - 1},
        "labels": {"frua_layout": "MEAS", "por_layout": "MEAS", "palette_frua": "MEAS (colour"
                   " table read), mapping of index to colour ASSUME",
                   "palette_por": "ASSUME (EGA default, not decoded)",
                   "mapping": "HYPOTHESIS", "transparency_frua": "255 (boot.c:7063, MEAS histogram)", "transparency_por": "0 (ASSUME)"},
        "stops_used": 0,
    }
    report["sheets_written"] = None
    (out_dir / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    with (out_dir / "mapping.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["por_toc_index", "por_block_id", "por_ok", "status",
                                           "frua_match", "iou"])
        w.writeheader()
        w.writerows(mapping_rows)
    grids_f = [f["grids"][0] if f["grids"] else None for f in fimgs]
    grids_p = [p["grid"] if p["ok"] else None for p in pblocks]
    ok_f = contact_sheet(out_dir / "contact_frua_cbody.png", grids_f, 14, 2,
                         _frua_colour(tlb["colour"]))
    ok_p = contact_sheet(out_dir / "contact_por_cbody.png", grids_p, 16, 2, _por_colour)
    report["sheets_written"] = {"frua": ok_f, "por": ok_p}
    (out_dir / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    return report


def _count(seq):
    out = {}
    for v in seq:
        out[str(v)] = out.get(str(v), 0) + 1
    return out


def default_out():
    return REPO / "data" / "work" / "gfx-q2" / "t-q5"


def _inside_data(out):
    try:
        out.resolve().relative_to((REPO / "data").resolve())
        return True
    except ValueError:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--frua", default=None)
    ap.add_argument("--por", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else default_out()
    if not _inside_data(out):
        print("refused: output must be inside %s" % (REPO / "data"), file=sys.stderr)
        return 2
    f, p = frua_path(args.frua), por_path(args.por)
    for src in (f, p):
        if not src.is_file():
            print("missing input: %s" % src, file=sys.stderr)
            return 1
    rep = run(f, p, out)
    c = rep["coverage"]
    print("FRUA images %d (slots %d); PoR rows %d; mapped %d; drop candidates %d"
          % (c["frua_images"], c["frua_slots"], c["por_rows"], c["por_mapped"],
             c["por_dropped_candidates"]))
    print("report: %s" % (out / "report.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
