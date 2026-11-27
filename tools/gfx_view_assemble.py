#!/usr/bin/env python3
"""gfx_view_assemble.py — host-side FRUA first-person view assembler.

The validator for the wall port: given a wall set (pieces as read by
tools/wall_extract.py, or the bytes tools/gfx_glib_writer.py writes) and a
list of blits, compose the 88x88 first-person pane exactly as the engine's
blit chain does. Nothing here touches the engine; it is a host model of the
placement arithmetic documented in docs/gfx-frua-piece-geometry.md.

Placement (source, re-checked 2026-11-24):
  * pane hole = (24,24)-(112,112); clip is [24,112) on both axes
    (boot.c:15520 VL/VT/VR/VB, cw_view_clip boot.c:12517, blit test boot.c:14150ff).
  * jt1135 (boot.c:8827-8835): v > 6000 -> (v-8000)*scale, else v unchanged.
    scale is 3 when g_a5_2347 == 0, else 2 (boot.c:8829). The geometry doc
    says 2 in play; this module defaults to 2 and takes it as a parameter.
  * jt114 swaps its arguments before l309c_tile (boot.c:14659 passes
    (left, top)), so the piece's column origin comes from the blit's TOP and
    its row origin from the blit's LEFT (boot.c:14083 jt1135(top, left, &sy, &sx)
    inside l309c_tile, where the parameter names are the swapped ones).
  * X0 = sx - xbear, Y0 = sy - ybear (boot.c:14098), pixel (r, c) lands at
    (X0 + c, Y0 + r). Index 255 is transparent (boot.c:14094-14122).
  * Later blits overwrite earlier ones.

Piece bytes (wall_extract.piece): height u16 BE, y-bearing s16 BE,
x-bearing s16 BE, bpp_w (width = 8*bpp_w), flags, then width*height indices.

Usage:
    python3 tools/gfx_view_assemble.py --ctl 8X8DB.ctl --set 5 --out DIR
"""
import argparse
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))
import wall_extract  # noqa: E402  (reads GLIB containers; no FRUA data embedded)

# ---------------------------------------------------------------- constants

PANE_LO = 24          # boot.c:15520 VL = VT
PANE_HI = 112         # boot.c:15520 VR = VB (exclusive)
PANE_SIZE = PANE_HI - PANE_LO   # 88
TRANSPARENT = 255     # boot.c:14094-14122 (and wall_extract's key)
JT1135_SCALE_PLAY = 2  # the geometry doc's in-play value (see module docstring)
JT1135_SCALE_OTHER = 3  # boot.c:8829 when g_a5_2347 == 0

# Standard IBM EGA default 16-colour table (not from a repo doc).
EGA16 = [
    (0x00, 0x00, 0x00), (0x00, 0x00, 0xAA), (0x00, 0xAA, 0x00), (0x00, 0xAA, 0xAA),
    (0xAA, 0x00, 0x00), (0xAA, 0x00, 0xAA), (0xAA, 0x55, 0x00), (0xAA, 0xAA, 0xAA),
    (0x55, 0x55, 0x55), (0x55, 0x55, 0xFF), (0x55, 0xFF, 0x55), (0x55, 0xFF, 0xFF),
    (0xFF, 0x55, 0x55), (0xFF, 0x55, 0xFF), (0xFF, 0xFF, 0x55), (0xFF, 0xFF, 0xFF),
]
MISSING_RGB = (255, 0, 255)     # wall_extract.render: out-of-palette index
BACKGROUND_RGB = (48, 48, 48)   # undrawn pane pixels (not a FRUA colour)

# Near piece index = BASE[facet] + depth (geometry doc finding 3, boot.c:14785).
NEAR_BASE = (2, 12, 21, 30, 39)


# ---------------------------------------------------------------- pieces

@dataclass(frozen=True)
class Piece:
    height: int
    y_bearing: int
    x_bearing: int
    width: int
    flags: int
    pixels: bytes  # row-major, height * width index bytes

    @classmethod
    def from_bytes(cls, data):
        """Parse one piece member (8-byte header + pixels)."""
        if len(data) < 8:
            raise ValueError("piece shorter than its 8-byte header (%d bytes)" % len(data))
        h, yb, xb = struct.unpack_from(">Hhh", data, 0)
        w = data[6] * 8
        need = h * w
        if len(data) - 8 < need:
            raise ValueError("piece body truncated: need %d, have %d" % (need, len(data) - 8))
        return cls(h, yb, xb, w, data[7], bytes(data[8:8 + need]))

    def to_bytes(self):
        """Inverse of from_bytes (for round-trip tests and gfx_glib_writer input)."""
        return struct.pack(">HhhBB", self.height, self.y_bearing, self.x_bearing,
                           self.width // 8, self.flags) + self.pixels

    def at(self, r, c):
        return self.pixels[r * self.width + c]


def load_set(ctl_path, set_no):
    """Return the pieces of wall set `set_no` (1-based top-level GLIB entry,
    the numbering the geometry doc uses: entry 0 is the table, not a set).

    Result is a list indexed by piece index; [0] is None (item 0 is the
    palette, see set_palette). Piece i is list[i]."""
    data = Path(ctl_path).read_bytes()
    top = wall_extract.glib_entries(data)
    if not 1 <= set_no < len(top):
        raise ValueError("set %d out of range 1..%d" % (set_no, len(top) - 1))
    o, e = top[set_no]
    members = wall_extract.glib_entries(data[o:e])
    pieces = [None]
    for a, b in members[1:]:
        pieces.append(Piece.from_bytes(data[o + a:o + b]))
    return pieces


def set_palette(ctl_path, set_no):
    """Item-0 palette of a set, as a 256-entry list indexed by the piece byte.

    Header per gfx_glib_writer.encode_palette: cycle u16, first_col u16,
    ncolors u16, nranges u8, cmagic u8 (0xC8), then RGB triples. The geometry
    doc says byte v maps to triple v - first_col (boot.c:13056-13080). The
    wall_extract docstring says the bytes are direct indices into a shared
    palette instead; boot.c:14100-14123 (off = v - 32) agrees with the geometry
    doc. Entries outside the palette are None (drawn as MISSING_RGB)."""
    data = Path(ctl_path).read_bytes()
    top = wall_extract.glib_entries(data)
    if not 1 <= set_no < len(top):
        raise ValueError("set %d out of range" % set_no)
    o, e = top[set_no]
    members = wall_extract.glib_entries(data[o:e])
    a, b = members[0]
    item = data[o + a:o + b]
    _cycle, first_col, ncolors, _nr, _cm = struct.unpack_from(">HHHBB", item, 0)
    rgb = [tuple(item[8 + 3 * i: 11 + 3 * i]) for i in range(ncolors)]
    out = [None] * 256
    for i, c in enumerate(rgb):
        if first_col + i < 256:
            out[first_col + i] = c
    return out


# ---------------------------------------------------------------- placement

def jt1135(v, scale=JT1135_SCALE_PLAY):
    """boot.c:8825-8835. Values <= 6000 pass through unscaled."""
    return (v - 8000) * scale if v > 6000 else v


def new_pane():
    """88x88 pane, row-major pane[y][x] with y, x relative to (24,24).
    None means not drawn."""
    return [[None] * PANE_SIZE for _ in range(PANE_SIZE)]


def piece_origin(piece, top, left, scale=JT1135_SCALE_PLAY):
    """(X0, Y0) for a piece blitted with jt114 arguments (top, left).

    X comes from `top`, Y from `left` (the jt114 swap, boot.c:14659)."""
    x0 = jt1135(top, scale) - piece.x_bearing
    y0 = jt1135(left, scale) - piece.y_bearing
    return x0, y0


def place(pane, piece, top, left, scale=JT1135_SCALE_PLAY):
    """Blit `piece` into `pane` at jt114 arguments (top, left). Returns pane.
    Clips to [24,112) on screen; index 255 is not written."""
    x0, y0 = piece_origin(piece, top, left, scale)
    w, h = piece.width, piece.height
    for r in range(h):
        dy = y0 + r
        if not PANE_LO <= dy < PANE_HI:
            continue
        row = pane[dy - PANE_LO]
        for c in range(w):
            dx = x0 + c
            if not PANE_LO <= dx < PANE_HI:
                continue
            v = piece.pixels[r * w + c]
            if v == TRANSPARENT:
                continue
            row[dx - PANE_LO] = v
    return pane


# ---------------------------------------------------------------- blit list

@dataclass(frozen=True)
class Blit:
    slot: int      # jt200 slot number in the source trace (0-based)
    group: int     # wall group (0,1,2): which wall set serves it
    idx: int       # piece index in that set
    top: int       # jt114 top argument
    left: int      # jt114 left argument (already slot left + 4, see note)
    role: str      # 'near' or 'far'
    blitter: int   # 114 (JT[114]) or 999 (JT[999], group 2 path)
    facet: int     # 0..4 (wall variant), see facet_depth
    depth: int     # -1..8


# Transcribed from docs/mac-blit-trace-heirs-l5-standing.md, its 25-slot table.
# Columns: slot, raw code, [(role, blitter, idx, top, left)]. The table's
# JT114 tuples are (top, left); its JT999 tuples are written (left, top) in the
# doc and are stored here as (top, left). The doc's `code` column is the raw
# jt200 code; group and folded code come from boot.c:14752-14755.
_TRACE25 = [
    (0, 9, [("far", 114, 2, 8032, 8032), ("near", 114, 30, 8032, 8032)]),
    (1, 9, [("near", 114, 1, 8028, 8032)]),
    (2, 6, [("near", 114, 2, 8024, 8032)]),
    (3, 6, [("near", 114, 1, 8020, 8032)]),
    (4, 9, [("far", 114, 2, 8016, 8032), ("near", 114, 30, 8016, 8032)]),
    (5, 9, [("near", 114, 1, 8012, 8032)]),
    (6, 9, [("near", 114, 1, 8036, 8032)]),
    (7, 6, [("near", 114, 2, 8040, 8032)]),
    (8, 6, [("near", 114, 1, 8044, 8032)]),
    (9, 11, [("near", 999, 2, 8048, 8032)]),
    (10, 11, [("near", 999, 1, 8052, 8032)]),
    (11, 2, [("near", 114, 13, 8028, 8028)]),
    (12, 9, [("far", 114, 3, 8008, 8028), ("near", 114, 31, 8008, 8028)]),
    (13, 9, [("far", 114, 4, 8036, 8028), ("near", 114, 32, 8036, 8028)]),
    (14, 6, [("near", 114, 4, 8048, 8028)]),
    (15, 11, [("near", 999, 4, 8056, 8028)]),
    (16, 9, [("far", 114, 5, 8016, 8028), ("near", 114, 33, 8016, 8028)]),
    (17, 6, [("near", 114, 6, 8008, 8020)]),
    (18, 5, [("far", 114, 5, 8028, 8028), ("near", 114, 42, 8028, 8028)]),
    (19, 1, [("near", 114, 6, 8020, 8020)]),
    (20, 2, [("near", 114, 15, 8052, 8028)]),
    (21, 6, [("near", 114, 7, 8052, 8020)]),
    (22, 1, [("near", 114, 7, 8040, 8020)]),
    (23, 1, [("near", 114, 8, 7992, 8020)]),
    (24, 1, [("near", 114, 8, 8048, 8020)]),
]


def fold_code(code):
    """boot.c:14752-14755: group = number of 5s removed, folded code 1..5."""
    group = 0
    while code > 5:
        code -= 5
        group += 1
    return code, group


def near_facet_depth(idx):
    """Facet and depth of a NEAR piece index (geometry doc finding 3).
    Indices 20, 29 and 38 are also the wrap slots; they resolve to the higher
    facet here (k = -1), which is one of the two readings the doc lists."""
    if not 1 <= idx <= 47:
        raise ValueError("piece index %d outside 1..47" % idx)
    for f in range(4, -1, -1):
        if idx >= NEAR_BASE[f] - 1:
            return f, idx - NEAR_BASE[f]
    raise AssertionError("unreachable")


def trace25_blits():
    """The 31 blits of the 25-slot frame, in trace order."""
    out = []
    for slot, raw_code, entries in _TRACE25:
        folded, group = fold_code(raw_code)
        for role, blitter, idx, top, left in entries:
            if role == "near":
                facet, depth = near_facet_depth(idx)
            else:  # far cap: index = depth + 2, facet from the folded code
                facet, depth = folded - 1, idx - 2
            out.append(Blit(slot, group, idx, top, left, role, blitter, facet, depth))
    return out


def corridor_blits():
    """The documented 25-slot Mac frame (31 blits). NOT an empty corridor and
    NOT the standing start; see docs/gfx-view-assemble.md. No doc records an
    empty-corridor blit list, so none is generated here."""
    return trace25_blits()


# ---------------------------------------------------------------- assembly

def assemble_view(pieces, walls=None, blits=None, scale=JT1135_SCALE_PLAY):
    """Compose the pane.

    pieces: a list (one set for every group) or a dict {group: list} of sets.
    walls:  None (keep every blit) or an iterable of (facet, depth) pairs; a
            blit is kept only if its (facet, depth) is in walls. The docs do not
            map facets to front/left/right, so `walls` is keyed by facet.
    blits:  defaults to corridor_blits().
    Missing piece indices raise ValueError (no silent skip)."""
    if blits is None:
        blits = corridor_blits()
    keep = None if walls is None else set(walls)
    pane = new_pane()
    for b in blits:
        if keep is not None and (b.facet, b.depth) not in keep:
            continue
        group_set = pieces[b.group] if isinstance(pieces, dict) else pieces
        if not 0 < b.idx < len(group_set) or group_set[b.idx] is None:
            raise ValueError("set has no piece %d (group %d)" % (b.idx, b.group))
        place(pane, group_set[b.idx], b.top, b.left, scale)
    return pane


def drawn_count(pane):
    return sum(1 for row in pane for v in row if v is not None)


# ---------------------------------------------------------------- output

def _palette_fn(palette):
    if palette in (None, "gray"):
        return lambda v: (min(255, v * 4),) * 3
    if palette == "ega":
        return lambda v: EGA16[v] if 0 <= v < len(EGA16) else MISSING_RGB
    if isinstance(palette, (list, tuple)):
        def f(v):
            c = palette[v] if 0 <= v < len(palette) else None
            return tuple(c) if c is not None else MISSING_RGB
        return f
    raise ValueError("unknown palette %r" % (palette,))


def _png(width, height, rgb_rows):
    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)  # filter: none
        raw += row
    def chunk(tag, body):
        return (struct.pack(">I", len(body)) + tag + body
                + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def to_png(pane, palette=None, scale=1):
    """Encode the pane as PNG bytes (stdlib only). palette: None/'gray'
    (v*4 grey ramp), 'ega' (IBM 16-colour table), or a sequence of RGB
    triples indexed by piece byte. Undrawn pixels are BACKGROUND_RGB.
    scale > 1 is nearest-neighbour."""
    fn = _palette_fn(palette)
    cache = {}
    rows = []
    for y in range(PANE_SIZE):
        line = bytearray()
        for x in range(PANE_SIZE):
            v = pane[y][x]
            if v is None:
                c = BACKGROUND_RGB
            else:
                c = cache.get(v)
                if c is None:
                    c = cache[v] = fn(v)
            line += bytes(c) * scale
        for _ in range(scale):
            rows.append(bytes(line))
    return _png(PANE_SIZE * scale, PANE_SIZE * scale, rows)


def write_png(path, pane, palette=None, scale=1):
    Path(path).write_bytes(to_png(pane, palette, scale))


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ctl", required=True, help="8X8DB.ctl or 8X8DC.ctl (GLIB of sets)")
    ap.add_argument("--set", type=int, required=True, dest="set_no",
                    help="wall set, 1-based top-level entry (set 5 = entry 5)")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--palette", choices=("set", "gray", "ega"), default="set",
                    help="set: item-0 palette (geometry doc mapping); default set")
    ap.add_argument("--scale", type=int, default=4, help="PNG nearest-neighbour factor")
    ap.add_argument("--front-depth", type=int, default=6,
                    help="front wall render: keep blits at this depth (any facet). "
                         "Default 6: the two 56x56 far-end side pieces in the trace")
    args = ap.parse_args(argv)

    pieces = load_set(args.ctl, args.set_no)
    if args.palette == "set":
        pal = set_palette(args.ctl, args.set_no)
    else:
        pal = args.palette

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    # Corridor: all 31 blits, every group drawn from this set.
    corridor = assemble_view(pieces, None)
    write_png(out / ("corridor_set%d.png" % args.set_no), corridor, pal, args.scale)

    # Front wall: only the blits whose depth is --front-depth.
    depths = sorted({b.depth for b in corridor_blits()})
    front_walls = {(b.facet, b.depth) for b in corridor_blits()
                   if b.depth == args.front_depth}
    front = assemble_view(pieces, front_walls)
    write_png(out / ("front_set%d_d%d.png" % (args.set_no, args.front_depth)),
              front, pal, args.scale)

    print("set %d: %d pieces; corridor drew %d pane pixels; front (depth %d, "
          "%d blits) drew %d; depths in frame %s"
          % (args.set_no, len(pieces) - 1, drawn_count(corridor), args.front_depth,
             sum(1 for b in corridor_blits() if b.depth == args.front_depth),
             drawn_count(front), depths))
    print("wrote %s and %s" % (out / ("corridor_set%d.png" % args.set_no),
                              out / ("front_set%d_d%d.png" % (args.set_no, args.front_depth))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
