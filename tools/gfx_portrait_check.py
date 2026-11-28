#!/usr/bin/env python3
"""G-ART D5e: static check of the PoR portrait PIC file, and the binding index that the D5d runs got wrong.

Status: STATIC ANALYSER AND VARIANT BUILDER. Nothing here runs DOS. playable: false.

Why. In D5d (T15.19) the composite portrait PICF1235.TLB did not draw in four DOS variants, while the
orc PICF1235.TLB drew in D1 (T15.10/T15.11). Two things were checked here, both static:

1. The composite's bytes. An independent DOS method-18 decoder (the run codec of DRAW18.TXT and the four
   plane sweeps per row, written here without tools/art_convert.py) reads the composite and the orc
   file row by row, and refuses a run that crosses a row boundary. A second, independent encoder
   re-packs the composite pixels with the orc file's own wrapper (header and palette item copied from the
   orc file); its stream decodes to the same pixels. The composite's pixels are checked against the
   PoR source frames (HEAD2 block 8 over BODY3 block 8), not against the DOS writer.

2. The binding index. A cell's MAP `special` byte N selects ENCR event N-1 (docs/geo-format.md). The
   D5d variants wrote byte 6 of 0-based events 2 and 18 (`bind_bytes(geo, event=...)` takes a 0-based
   index). The event that the walk fires at PoR (13,1) is 0-based 17 (the hook byte 18 at col 1, row 13;
   `data/work/gfx-T15b/keys/routes.json`, route R_A3_orc_fight_only: `fires` = event 17, type 1). So the
   D5d variants bound the WRONG records and the walked combat never had a picture. The D1 control bound
   0-based 17 (bindings in data/work/gfx-T15c/design-b/PORSLICE.DSN/GEO010.DAT).

Labels: MEAS = computed from a file here; OBSERVED = seen in a DOS screenshot (not made by this tool);
HYPOTHESIS = not settled.

Usage:
    python tools/gfx_portrait_check.py --analyse --install "G:/Games/Pool of Radiance/POOLRAD" \
        --orc data/work/gfx-p2/run1/PICF1235.TLB --composite-id 8 --composite-pic 235
    python tools/gfx_portrait_check.py --variant --design data/work/frua-dos/game/PORSLICE.DSN \
        --event 17 --picture 235 --composite-id 8 --out data/work/gfx-d5e/v1/PORSLICE.DSN

`--out` must be new (or absent), sit under a folder named `data`, and be outside the install and the
retail folders. The install is read only.
"""
import argparse
import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gfx_a4e_combat_palette as a4e  # noqa: E402
import gfx_event_picture as gep  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import gfx_portrait_compose as gpc2  # noqa: E402
import geo  # noqa: E402

TOOL = "tools/gfx_portrait_check.py"
PIC_W, PIC_H = 88, 88
FRUA_BASE = 32           # EGA index i is stored as CLUT 32 + i in the DOS picture (gfx_pic_convert)
W4 = PIC_W // 4          # 22, the DOS width unit
ITEM_HDR = 8             # height u16, voff i16, hoff i16, w/4 u8, method u8


class Refusal(Exception):
    pass


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------
# Independent DOS method-18 codec (DRAW18.TXT, as stated in tools/art_convert.py's docstring)
# --------------------------------------------------------------------------


def decode_row_stream(payload: bytes, pos: int, width: int) -> Tuple[bytes, int]:
    """Decode one row of `width` interleaved bytes. A run must end exactly on the row boundary.

    token x < 128: the next x+1 bytes are literal; x > 128: the next byte repeats 257-x times;
    x == 128: no-op. Raises Refusal on a run that crosses the row or runs past the payload."""
    out = bytearray()
    while len(out) < width:
        if pos >= len(payload):
            raise Refusal("payload ends inside a row (%d of %d bytes)" % (len(out), width))
        x = payload[pos]
        pos += 1
        if x < 128:
            n = x + 1
            if pos + n > len(payload) or len(out) + n > width:
                raise Refusal("literal run crosses the row boundary or the payload")
            out += payload[pos:pos + n]
            pos += n
        elif x > 128:
            n = 257 - x
            if pos >= len(payload) or len(out) + n > width:
                raise Refusal("repeat run crosses the row boundary or the payload")
            out += bytes([payload[pos]]) * n
            pos += 1
        else:
            pass
    return bytes(out), pos


def deinterleave_row(buf: bytes, w: int) -> bytes:
    """Four plane sweeps per row: sweep p holds the pixels x = p, p+4, p+8, ... in order."""
    pix = bytearray(w)
    k = 0
    for p in range(4):
        for x in range(p, w, 4):
            pix[x] = buf[k]
            k += 1
    return bytes(pix)


def interleave_row(pix: bytes, w: int) -> bytes:
    out = bytearray()
    for p in range(4):
        out += pix[p:w:4]
    return bytes(out)


def decode_m18(payload: bytes, w: int, h: int) -> bytes:
    """All rows of a method-18 picture payload -> w*h pixel indices (row-major), or Refusal."""
    pix = bytearray()
    pos = 0
    for _ in range(h):
        buf, pos = decode_row_stream(payload, pos, w)
        pix += deinterleave_row(buf, w)
    rest = payload[pos:]
    if rest.strip(b"\x00") and len(rest) > 1:
        raise Refusal("%d unread payload bytes after the last row" % len(rest))
    return bytes(pix)


def encode_row_greedy(buf: bytes) -> bytes:
    """A different legal policy from tools/art_convert.py: every run of 2 or more is a repeat,
    literals are cut at 128, nothing crosses the row."""
    out = bytearray()
    i, n = 0, len(buf)
    while i < n:
        j = i
        while j + 1 < n and buf[j + 1] == buf[i] and j - i + 1 < 128:
            j += 1
        if j > i:
            out.append(257 - (j - i + 1))
            out.append(buf[i])
            i = j + 1
        else:
            k = i
            while k < n and k - i < 128 and not (k + 1 < n and buf[k + 1] == buf[k]):
                k += 1
            k = max(k, i + 1)
            out.append(k - i - 1)
            out += buf[i:k]
            i = k
    return bytes(out)


def encode_m18(pix: bytes, w: int, h: int) -> bytes:
    body = bytearray()
    for y in range(h):
        body += encode_row_greedy(interleave_row(pix[y * w:(y + 1) * w], w))
    if len(body) % 2:
        body += b"\x00"
    return bytes(body)


# --------------------------------------------------------------------------
# Item wrapper (DOS picture item: 8-byte header + payload)
# --------------------------------------------------------------------------


def split_item(item: bytes) -> Tuple[int, int, int, int, int, bytes]:
    h, voff, hoff, w4, method = struct.unpack("<HhhBB", item[:ITEM_HDR])
    return h, voff, hoff, w4, method, item[ITEM_HDR:]


def items_of(tlb: bytes) -> List[bytes]:
    items = a4e.read_glib(tlb)
    if len(items) != 2:
        raise Refusal("per-id file has %d items, expected 2 (palette, picture)" % len(items))
    return items


def pixels_of_pic_item(item: bytes) -> Tuple[int, int, bytes]:
    h, _, _, w4, method, payload = split_item(item)
    if method != 0x12:
        raise Refusal("picture method 0x%02x, expected 0x12" % method)
    w = w4 * 4
    return w, h, decode_m18(payload, w, h)


def repack_with_wrapper(wrapper_item: bytes, pix: bytes, w: int, h: int) -> bytes:
    """Same 8-byte header (height, offsets, w/4, method) as `wrapper_item`, new payload."""
    hdr = wrapper_item[:ITEM_HDR]
    return hdr + encode_m18(pix, w, h)


# --------------------------------------------------------------------------
# Sources and binding index (MEAS)
# --------------------------------------------------------------------------


def composite_pixels(install: Path, block_id: int) -> bytes:
    """HEAD<n> block k over BODY<m> block k, the same rule as tools/gfx_portrait_compose.py."""
    hs = (gpc2.sets_with_id(install, "HEAD", block_id) or [None])[0]
    bs = (gpc2.sets_with_id(install, "BODY", block_id) or [None])[0]
    if hs is None or bs is None:
        raise Refusal("no HEAD/BODY set holds block %d" % block_id)
    head = gpc2._frame_of_block(install, hs, block_id)
    body = gpc2._frame_of_block(install, bs, block_id)
    return gpc2.compose(head, body).indices


def hooks_by_event(geo_bytes: bytes) -> Dict[int, List[Tuple[int, int]]]:
    """0-based event index -> [(col, row)] of the cells that hook it (special byte N -> index N-1)."""
    g = geo.Geo.parse(geo_bytes)
    out: Dict[int, List[Tuple[int, int]]] = {}
    for c in range(g.width):
        for r in range(g.height):
            s = g.cell_special(c, r)
            if s:
                out.setdefault(s - 1, []).append((c, r))
    return out


def analyse(install: Path, orc_tlb: Path, composite_id: int, composite_pic: int,
            geo_bytes: Optional[bytes] = None) -> dict:
    orc_items = items_of(orc_tlb.read_bytes())
    ow, oh, orc_pix = pixels_of_pic_item(orc_items[1])
    comp_tlb = gpc2.gpd.build_dos_pic(ppd_frame(install, composite_id))
    comp_items = items_of(comp_tlb)
    cw, ch, comp_pix = pixels_of_pic_item(comp_items[1])
    # DOS pixels are absolute CLUT indices, EGA index i -> 32 + i (tools/gfx_pic_convert.py)
    src = bytes(FRUA_BASE + v for v in composite_pixels(install, composite_id))
    rep = {"tool": TOOL, "status": "MEAS",
           "orc": {"file": str(orc_tlb), "w": ow, "h": oh, "histogram_top": _top(orc_pix)},
           "composite": {"id": composite_id, "pic": composite_pic, "w": cw, "h": ch,
                         "sha256_file": sha256(comp_tlb), "decodes_to_source": comp_pix == src,
                         "histogram_top": _top(comp_pix)}}
    # the second encoder: the orc file's own wrapper (header and palette item), the composite's pixels
    alt_item = repack_with_wrapper(orc_items[1], comp_pix, cw, ch)
    rep["second_encoder"] = {"payload_bytes": len(alt_item) - ITEM_HDR,
                             "payload_bytes_file": len(comp_items[1]) - ITEM_HDR,
                             "decodes_to_same_pixels": pixels_of_pic_item(alt_item)[2] == comp_pix}
    rep["wrapper"] = {"orc_header_hex": orc_items[1][:ITEM_HDR].hex(),
                      "composite_header_hex": comp_items[1][:ITEM_HDR].hex(),
                      "palette_items_equal": orc_items[0] == comp_items[0]}
    if geo_bytes is not None:
        rep["hooks"] = {str(k): v for k, v in sorted(hooks_by_event(geo_bytes).items())}
    return rep


def ppd_frame(install: Path, block_id: int):
    """The 88x88 composite frame, built as the portrait writer builds it."""
    hs = (gpc2.sets_with_id(install, "HEAD", block_id) or [None])[0]
    bs = (gpc2.sets_with_id(install, "BODY", block_id) or [None])[0]
    if hs is None or bs is None:
        raise Refusal("no HEAD/BODY set holds block %d" % block_id)
    return gpc2.compose(gpc2._frame_of_block(install, hs, block_id),
                        gpc2._frame_of_block(install, bs, block_id))


def _top(pix: bytes, n: int = 6) -> List[Tuple[int, int]]:
    counts: Dict[int, int] = {}
    for v in pix:
        counts[v] = counts.get(v, 0) + 1
    return sorted(counts.items(), key=lambda kv: -kv[1])[:n]


# --------------------------------------------------------------------------
# Variant builder (writes a staging design folder; never touches the work copy)
# --------------------------------------------------------------------------


def validate_out(out: Path) -> Path:
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise Refusal("%s exists and is not empty" % out)
    if "data" not in [p.name for p in out.parents]:
        raise Refusal("%s must sit under a folder named data" % out)
    return out


def build_variant(design: Path, geo_name: str, event: int, picture: int, pic_name: str,
                  pic_bytes: bytes, out: Path) -> dict:
    """A staging copy of `design` with one event bound (bytes 6 and 7 only) and one per-id file."""
    out = validate_out(out)
    before = hooks_by_event((design / geo_name).read_bytes()).get(event, [])
    meta = gep.bind_design(design, geo_name, event, picture, out)
    (out / pic_name).write_bytes(pic_bytes)
    (out.parent / "bind.json").write_text(json.dumps(
        dict(meta, pic_file=pic_name, pic_sha256=sha256(pic_bytes), hooks_of_event=before,
             tool=TOOL), indent=2) + "\n")
    return meta


def build_start_variant(design: Path, geo_name: str, event: int, picture: int, pic_name: str,
                        pic_bytes: bytes, out: Path, entry: Tuple[int, int, int]) -> dict:
    """Test-only variant: bind one event (bytes 6, 7) AND move entry point 0 onto that event's hook.

    The entry move is a separate, checked change (HDR entry bytes only). The start cell is the hook
    cell, so the message can fire at the start (HYPOTHESIS: docs/geo-format.md says an entry-cell hook
    fires on arrival, from HEIRS; not observed here). Not for shipping."""
    out = validate_out(out)
    src = (design / geo_name).read_bytes()
    bound, bmeta = gep.bind_bytes(src, event, picture)
    g = geo.Geo.parse(bound)
    row, col, facing = entry
    if (col, row) not in hooks_by_event(bound).get(event, []):
        raise Refusal("entry (row %d, col %d) is not a hook cell of event %d" % (row, col, event))
    g.set_entry_point(0, row=row, col=col, facing=facing)
    new = g.build()
    if len(new) != len(bound):
        raise Refusal("length changed by the entry move")
    hdr_diffs = [i for i in range(len(bound)) if bound[i] != new[i]]
    out.mkdir(parents=True)
    (out / geo_name).write_bytes(new)
    (out / pic_name).write_bytes(pic_bytes)
    meta = dict(bmeta, tool=TOOL, pic_file=pic_name, pic_sha256=sha256(pic_bytes),
                entry_point0={"row": row, "col": col, "facing": facing},
                entry_diff_offsets=hdr_diffs, geo_sha256_out=sha256(new),
                hooks_of_event=sorted(hooks_by_event(new).get(event, [])))
    (out.parent / "bind.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_mutually_exclusive_group(required=True)
    sub.add_argument("--analyse", action="store_true")
    sub.add_argument("--variant", action="store_true")
    ap.add_argument("--install", type=Path, default=None)
    ap.add_argument("--orc", type=Path, default=None)
    ap.add_argument("--composite-id", type=int, default=8)
    ap.add_argument("--composite-pic", type=int, default=235)
    ap.add_argument("--design", type=Path, default=None)
    ap.add_argument("--geo", default="GEO010.DAT")
    ap.add_argument("--event", type=int, default=None, help="0-based ENCR index")
    ap.add_argument("--picture", type=int, default=None)
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--entry", default=None, help="row,col,facing: move entry point 0 (test-only start)")
    args = ap.parse_args(argv)
    try:
        if args.analyse:
            geo_bytes = (args.design / args.geo).read_bytes() if args.design else None
            rep = analyse(args.install, args.orc, args.composite_id, args.composite_pic, geo_bytes)
            print(json.dumps(rep, indent=2))
            return 0
        pic_bytes = gpc2.gpd.build_dos_pic(ppd_frame(args.install, args.composite_id))
        name = gpc2.gpd.design_name(args.picture)
        if args.entry:
            entry = tuple(int(x) for x in args.entry.split(","))
            meta = build_start_variant(args.design, args.geo, args.event, args.picture, name,
                                       pic_bytes, args.out, entry)
        else:
            meta = build_variant(args.design, args.geo, args.event, args.picture, name, pic_bytes, args.out)
    except (Refusal, gep.Refusal, gpc.Refusal, gpc2.Refusal) as e:
        print("REFUSED: %s" % e, file=sys.stderr)
        return 2
    print("bound event %d to picture %d; staged %s + %s" % (meta["event"], meta["new"],
                                                          args.out, gpc2.gpd.design_name(args.picture)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
