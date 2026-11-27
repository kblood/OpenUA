#!/usr/bin/env python3
"""gfx_glib_writer.py — build FRUA dungeon wall libraries (8X8DB/8X8DC.CTL)
and per-id wall override files (`8x8db<d><nnn>.ctl`).

The inverse of tools/wall_extract.py. A wall library is a GLIB-of-GLIBs:

    library  GLIB (tag "GLIB")            entries = wall sets
      set    GLIB (tag "TILE")            entry 0 = item-0 palette
                                          entries 1.. = pieces
        piece  8-byte header + width*height index bytes

GLIB container (big-endian, as read by wall_extract.glib_entries):

    0  4  "GLIB"
    4  4  u32 total size (bytes, even-padded)
    8  2  u16 entry count N
    10 1  compression method (0 = stored)
    11 1  magic (0 = no id table)
    12 4  member tag ("GLIB" for the library, "TILE" for a set)
    16 4*(N+1)  u32 offsets; offset[N] == total size

Piece (raw 8bpp, wall_extract.piece):

    0  2  height       (u16 BE)
    2  2  y-bearing    (s16 BE)
    4  2  x-bearing    (s16 BE)
    6  1  bpp_w        width = bpp_w * 8
    7  1  flags        0xc5 = raw 8bpp (the only value seen in the file)
    8  .  width*height index bytes, row-major

Palette entry (item 0 of a set). The header layout is taken from the one
observed set in 8X8DB.CTL (cycle u16 = 1, first_col u16 = 32, ncolors u16 =
37, nranges u8 = 0, cmagic u8 = 0xC8, then RGB triplets). The meaning of
cycle / cmagic is NOT established; the writer uses the observed values, with
first_col taken from the caller (default 0). Unverified — see the report in
tests/test_gfx_glib_writer.py.

Palette padding: a palette shorter than 37 colours is padded by repeating its
last colour (pad_band_palette; boot.c:13068-13076 and the depth remap at
boot.c:13152-13167). Without this the engine reads the missing band entries as
black and the remap can pick them. The header count (bytes 4-5) is written
from the padded list, so it reads 37 as well. --no-pad keeps the palette as given.

Counts: the observed sets carry 48 entries (item 0 palette + 47 pieces), not
the "48 pieces" the wall notes mention. build_set therefore refuses more than
47 pieces rather than guessing a layout beyond what the sample shows.

PER-ID OUTPUT (--per-id-dir, build_per_id_file, per_id_names)
-------------------------------------------------------------
The engine probes a per-id override before the whole library (boot.c:86175-86261,
binder l33ac; name built in cw_setglib_load, boot.c:12962-12977). Keyed by the
WALL id 1..16 (not the 8X8DC-local set index: cw_load_slot maps DC set s to
id s+9, boot.c:13001):

    long   8x8d<bank><digit><id:03><ext>    bank 'b' for id 1..9, 'c' for 10..16
    8.3    8x8d<digit><id:03><ext>          the clip the retry uses (boot.c:86237-86242)

<digit> is the colour-group digit (slot+1 for the three wall groups in the
colour modes, boot.c:12962-12977); the 1bpp mode uses 1. <ext> is .ctl, or .tlb
in the mode the binder tests as jt1200()==3 (boot.c:86170-86176). The writer
defaults to .ctl; .tlb is accepted but untested.

CONTENT OF A PER-ID FILE: a SINGLE SET GLIB (tag TILE, entry 0 = palette,
entries 1.. = pieces) — NOT a GLIB-of-one library. Reason, from source (not
runtime-verified): the binder reads the override file to EOF straight into the
pool group and returns (boot.c:86200-86221, "If it opens AND reads, it IS the
library"); cw_setglib_load then uses jt468(group) as the set's sub-GLIB base
(boot.c:12981-12988). No library directory is parsed on that path, so a
library wrapper would put a GLIB where the set base is expected. The writer
therefore emits the set itself. If a runtime test shows the engine needs the
wrapper, build_per_id_file is the one place to change.

Uncertainties (also in the test file's report):
  * single-set content inferred from source, not run in an emulator;
  * digit mapping: which group digit each wall group uses is read from
    cw_setglib_load, not checked against a live run;
  * the 1bpp .tlb form is not written as a distinct format;
  * the writer emits only the 8.3 spelling; a long-name file would be clipped
    by GEMDOS and cannot be the file the retry finds on a real FAT volume.

spec.json:
    {
      "sets": [
        {
          "id": 10,                                                  (per-id mode: required, 1..16)
          "palette": {"first_col": 0, "colors": [[r, g, b], ...]},   (optional)
          "pieces": [
            {"height": 8, "y_bearing": 0, "x_bearing": 0,
             "pixels": [[...8 ints...], ...],       rows of indices, or
             "pixels_file": "piece.bin",            raw width*height bytes
             "transparent": false}
          ]
        }
      ]
    }

Pixel indices are 0..255. Index 255 is the transparent marker used by
wall_extract.render; it is rejected unless the piece sets "transparent": true.
Width is taken from the pixel rows (must be a multiple of 8, 8..2040).

Usage:
    python tools/gfx_glib_writer.py --spec spec.json --out FILE.CTL
    python tools/gfx_glib_writer.py --spec spec.json --per-id-dir DIR [--digit 1] [--ext .ctl]
"""
import argparse
import json
import os
import struct
import sys

GLIB_MAGIC = b"GLIB"
LIB_TAG = b"GLIB"
SET_TAG = b"TILE"
PIECE_FLAGS = 0xC5
TRANSPARENT_INDEX = 255
MAX_PIECES = 47          # item 0 is the palette; the file's count field is 48
MAX_WIDTH = 255 * 8      # bpp_w is a u8
WALL_ID_MIN, WALL_ID_MAX = 1, 16   # ids 1..9 -> 8X8DB, 10..16 -> 8X8DC
PER_ID_DIGITS = (1, 2, 3)          # colour-group digit (CW_SLOTS = 3)
PER_ID_EXTS = (".ctl", ".tlb")
BAND_SIZE = 37           # boot.c:12418 CW_BAND: entries per wall slot band


def _glib(tag, members):
    """Assemble a stored (method 0, magic 0) GLIB from member byte strings."""
    if len(tag) != 4:
        raise ValueError("GLIB tag must be 4 bytes, got %r" % (tag,))
    n = len(members)
    if n > 0xFFFF:
        raise ValueError("GLIB holds at most 65535 entries, got %d" % n)
    head = 16 + 4 * (n + 1)
    offs = [head]
    for m in members:
        offs.append(offs[-1] + len(m))
    body = b"".join(members)
    total = head + len(body)
    pad = total & 1
    out = bytearray()
    out += GLIB_MAGIC
    out += struct.pack(">IHBB", total + pad, n, 0, 0)
    out += tag
    out += struct.pack(">%dI" % (n + 1), *offs)
    out += body
    if pad:
        out += b"\x00"
    return bytes(out)


def _normalise_pixels(pixels, width, height, transparent):
    """Accept rows (list of lists) or a flat sequence; return bytes."""
    if isinstance(pixels, (bytes, bytearray)):
        flat = list(pixels)
    else:
        pixels = list(pixels)
        if pixels and isinstance(pixels[0], (list, tuple, bytes, bytearray)):
            if len(pixels) != height:
                raise ValueError("pixel rows: got %d rows, height is %d"
                                 % (len(pixels), height))
            flat = []
            for r, row in enumerate(pixels):
                if len(row) != width:
                    raise ValueError("pixel row %d has %d entries, width is %d"
                                     % (r, len(row), width))
                flat.extend(row)
        else:
            flat = pixels
    if len(flat) != width * height:
        raise ValueError("pixel count %d != width*height %d"
                         % (len(flat), width * height))
    for i, v in enumerate(flat):
        if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 255:
            raise ValueError("pixel %d = %r is not an index 0..255" % (i, v))
        if v == TRANSPARENT_INDEX and not transparent:
            raise ValueError("pixel %d is index 255 (transparent marker); "
                             "pass transparent=True to allow it" % i)
    return bytes(flat)


def encode_piece(height, y_bearing, x_bearing, width, pixels, transparent=False):
    """One wall piece: 8-byte header + width*height index bytes."""
    for name, v in (("height", height), ("width", width)):
        if not isinstance(v, int) or isinstance(v, bool):
            raise ValueError("%s must be an int, got %r" % (name, v))
    if not 0 <= height <= 0xFFFF:
        raise ValueError("height %d out of range 0..65535" % height)
    if not -32768 <= y_bearing <= 32767:
        raise ValueError("y_bearing %d out of s16 range" % y_bearing)
    if not -32768 <= x_bearing <= 32767:
        raise ValueError("x_bearing %d out of s16 range" % x_bearing)
    if width % 8 != 0:
        raise ValueError("width %d is not a multiple of 8" % width)
    if not 8 <= width <= MAX_WIDTH:
        raise ValueError("width %d out of range 8..%d" % (width, MAX_WIDTH))
    px = _normalise_pixels(pixels, width, height, transparent)
    hdr = struct.pack(">HhhBB", height, y_bearing, x_bearing,
                      width // 8, PIECE_FLAGS)
    return hdr + px


def encode_palette(colors, first_col=0):
    """Item-0 palette entry: observed header + RGB triplets, even-padded."""
    if not 0 <= first_col <= 0xFFFF:
        raise ValueError("first_col %d out of range" % first_col)
    n = len(colors)
    if n > 0xFFFF:
        raise ValueError("too many palette colours: %d" % n)
    body = bytearray()
    for c in colors:
        if len(c) != 3 or any(not isinstance(v, int) or not 0 <= v <= 255
                              for v in c):
            raise ValueError("palette colour %r is not an RGB 0..255 triple" % (c,))
        body += bytes(c)
    out = struct.pack(">HHHBB", 1, first_col, n, 0, 0xC8) + bytes(body)
    if len(out) & 1:
        out += b"\x00"
    return out


def _check_rgb(c):
    if len(c) != 3 or any(not isinstance(v, int) or isinstance(v, bool)
                          or not 0 <= v <= 255 for v in c):
        raise ValueError("palette colour %r is not an RGB 0..255 triple" % (c,))


def pad_band_palette(palette, band_size=BAND_SIZE):
    """Pad a palette to the engine's band width (boot.c:13068-13076).

    The depth remap (cw_finalize, boot.c:13152-13167) searches ALL band_size
    entries. Entries the palette does not supply are read as (0,0,0), and a
    zero entry can win the nearest-colour search (docs/gfx-depth-remap-check.md).
    The fix: entries n..band_size-1 repeat the last real colour. A duplicate
    never changes the first minimum, so the remap is unchanged.

    palette is a sequence of (r,g,b) triples. Returns a list of band_size
    tuples. An empty palette or one longer than band_size is an error.
    """
    colors = []
    for c in palette:
        _check_rgb(c)
        colors.append(tuple(c))
    n = len(colors)
    if n == 0:
        raise ValueError("palette is empty; a wall palette needs 1..%d colours"
                         % band_size)
    if n > band_size:
        raise ValueError("palette has %d colours; the wall band holds at most %d"
                         % (n, band_size))
    return colors + [colors[-1]] * (band_size - n)


def _palette_parts(palette):
    """Normalise palette forms to (first_col, [(r,g,b), ...]) or None."""
    if palette is None:
        return None
    if (isinstance(palette, tuple) and len(palette) == 2
            and isinstance(palette[0], int)):
        return palette[0], list(palette[1])
    return 0, list(palette)


def build_set(pieces, palette=None, pad=True):
    """One wall set (GLIB, tag TILE). palette is None or
    (first_col, [(r,g,b), ...]) / [(r,g,b), ...]. With no palette, item 0 is
    an empty entry (unverified: the engine may expect a real palette).

    pad=True (default) pads a given palette to BAND_SIZE entries with
    pad_band_palette, so the header count (bytes 4-5) and the RGB block
    both read as 37. pad=False writes the palette as given.
    """
    pieces = list(pieces)
    if len(pieces) > MAX_PIECES:
        raise ValueError("a set holds at most %d pieces (item 0 is the palette); "
                         "got %d" % (MAX_PIECES, len(pieces)))
    parts = _palette_parts(palette)
    if parts is None:
        item0 = b""
    else:
        first_col, colors = parts
        if pad:
            colors = pad_band_palette(colors)
        item0 = encode_palette(colors, first_col)
    members = [item0] + [bytes(p) for p in pieces]
    return _glib(SET_TAG, members)


def build_library(sets):
    """Wall library (GLIB-of-GLIBs, tag GLIB). Each element is a set as
    returned by build_set."""
    members = []
    for i, s in enumerate(sets):
        s = bytes(s)
        if s[:4] != GLIB_MAGIC:
            raise ValueError("set %d is not a GLIB (magic %r)" % (i, s[:4]))
        members.append(s)
    return _glib(LIB_TAG, members)


# --- per-id output -----------------------------------------------------------

def _check_wall_id(wall_id):
    if (not isinstance(wall_id, int) or isinstance(wall_id, bool)
            or not WALL_ID_MIN <= wall_id <= WALL_ID_MAX):
        raise ValueError("wall id must be an int %d..%d, got %r"
                         % (WALL_ID_MIN, WALL_ID_MAX, wall_id))


def per_id_names(wall_id, digit=1, ext=".ctl"):
    """(long_name, name_83) the engine probes for a per-id wall override.

    The bank letter is forced by the id ('b' for 1..9, 'c' for 10..16), as in
    cw_setglib_load (boot.c:12962-12977). name_83 is long_name with the base
    clipped to four characters ("8x8d"), which is the retry spelling
    (boot.c:86237-86242). Both are lower case, as the engine builds them.
    """
    _check_wall_id(wall_id)
    if not isinstance(digit, int) or isinstance(digit, bool) or digit not in PER_ID_DIGITS:
        raise ValueError("digit must be one of %r, got %r" % (PER_ID_DIGITS, digit))
    if ext not in PER_ID_EXTS:
        raise ValueError("ext must be one of %r, got %r" % (PER_ID_EXTS, ext))
    bank = "b" if wall_id < 10 else "c"
    long_name = "8x8d%s%d%03d%s" % (bank, digit, wall_id, ext)
    name_83 = "8x8d%d%03d%s" % (digit, wall_id, ext)
    return long_name, name_83


def _check_set(data):
    """A set is a GLIB whose member tag is TILE and whose size field matches."""
    b = bytes(data)
    if len(b) < 16 or b[:4] != GLIB_MAGIC or b[12:16] != SET_TAG:
        raise ValueError("per-id content must be a single set GLIB (tag TILE); "
                         "got magic %r tag %r" % (b[:4], b[12:16]))
    total = struct.unpack_from(">I", b, 4)[0]
    if total != len(b):
        raise ValueError("set GLIB size field %d != length %d" % (total, len(b)))
    return b


def build_per_id_file(set_or_pieces, palette=None, pad=True):
    """The content of one per-id override file: a single set GLIB (see the
    module docstring for the source evidence).

    set_or_pieces is either
      * a list of encoded pieces (from encode_piece), built with build_set
        and the optional palette; or
      * the bytes of an already-built set (build_set output). A bytes value
        must be a TILE set GLIB; a library (tag GLIB) is rejected, and it
        cannot be combined with a palette argument.
    """
    if isinstance(set_or_pieces, (bytes, bytearray)):
        if palette is not None:
            raise ValueError("palette applies only when building from pieces")
        return _check_set(set_or_pieces)
    if not isinstance(set_or_pieces, (list, tuple)):
        raise ValueError("expected a list of pieces or set bytes, got %s"
                         % type(set_or_pieces).__name__)
    return build_set(set_or_pieces, palette, pad)


def write_per_id_dir(sets, wall_ids, out_dir, digit=1, ext=".ctl"):
    """Write one per-id file per set into out_dir, using the 8.3 names.

    Everything is validated before anything touches the disk. An existing
    non-empty out_dir, or a path that exists as a file, is refused. An empty
    or missing out_dir is accepted. Returns the list of written paths.
    """
    sets = list(sets)
    wall_ids = list(wall_ids)
    if len(sets) != len(wall_ids):
        raise ValueError("%d sets but %d wall ids" % (len(sets), len(wall_ids)))
    plan = []
    seen = set()
    for sid, data in zip(wall_ids, sets):
        _check_wall_id(sid)
        if sid in seen:
            raise ValueError("wall id %d appears more than once" % sid)
        seen.add(sid)
        _, name_83 = per_id_names(sid, digit, ext)
        plan.append((name_83, _check_set(data)))
    if os.path.exists(out_dir):
        if not os.path.isdir(out_dir):
            raise FileExistsError("%s exists and is not a directory" % out_dir)
        if os.listdir(out_dir):
            raise FileExistsError("%s is not empty; refusing to overwrite it" % out_dir)
    else:
        os.makedirs(out_dir)
    written = []
    for name, data in plan:
        path = os.path.join(out_dir, name)
        with open(path, "wb") as f:
            f.write(data)
        written.append(path)
    return written


# --- spec loading ------------------------------------------------------------

def _load_sets(spec, base_dir, pad=True):
    """Each spec set as set GLIB bytes (build_set output), in spec order."""
    sets = []
    for si, s in enumerate(spec.get("sets", [])):
        pal = s.get("palette")
        palette = None
        if pal is not None:
            palette = (int(pal.get("first_col", 0)), [tuple(c) for c in pal["colors"]])
        pieces = []
        for pi, p in enumerate(s.get("pieces", [])):
            width = p.get("width")
            height = p["height"]
            if "pixels_file" in p:
                path = os.path.join(base_dir, p["pixels_file"])
                with open(path, "rb") as f:
                    raw = f.read()
                if width is None:
                    raise ValueError("set %d piece %d: pixels_file needs \"width\""
                                     % (si, pi))
                pixels = raw
            else:
                pixels = p["pixels"]
                if width is None:
                    if not pixels or not isinstance(pixels[0], list):
                        raise ValueError("set %d piece %d: flat pixels need \"width\""
                                         % (si, pi))
                    width = len(pixels[0])
            try:
                pieces.append(encode_piece(height, p.get("y_bearing", 0),
                                           p.get("x_bearing", 0), width, pixels,
                                           bool(p.get("transparent", False))))
            except ValueError as e:
                raise ValueError("set %d piece %d: %s" % (si, pi, e))
        try:
            sets.append(build_set(pieces, palette, pad))
        except ValueError as e:
            raise ValueError("set %d: %s" % (si, e))
    return sets


def _spec_ids(spec):
    """The optional per-set "id" (wall id) from the spec, None when absent."""
    return [s.get("id") for s in spec.get("sets", [])]


def _load_spec(spec, base_dir, pad=True):
    return build_library(_load_sets(spec, base_dir, pad))


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--spec", required=True, help="JSON spec (see above)")
    out = ap.add_mutually_exclusive_group(required=True)
    out.add_argument("--out", help="output library .CTL path")
    out.add_argument("--per-id-dir", metavar="DIR",
                     help="write one single-set override file per spec set "
                          "(each set needs \"id\" 1..16) into DIR")
    ap.add_argument("--digit", type=int, default=1, choices=PER_ID_DIGITS,
                    help="per-id only: colour-group digit (default 1)")
    ap.add_argument("--ext", default=".ctl", choices=PER_ID_EXTS,
                    help="per-id only: file extension (default .ctl)")
    ap.add_argument("--no-pad", action="store_true",
                    help="write palettes as given instead of padding to 37 "
                         "entries (the padding fixes the depth remap; "
                         "see docs/gfx-depth-remap-check.md)")
    args = ap.parse_args(argv)
    pad = not args.no_pad
    if args.out and (args.digit != 1 or args.ext != ".ctl"):
        ap.error("--digit and --ext apply only to --per-id-dir")
    with open(args.spec, "r", encoding="utf-8") as f:
        spec = json.load(f)
    base = os.path.dirname(os.path.abspath(args.spec))

    if args.per_id_dir:
        try:
            sets = _load_sets(spec, base, pad)
            ids = _spec_ids(spec)
            if any(i is None for i in ids):
                raise ValueError("per-id output needs \"id\" (wall id 1..16) on every set")
            written = write_per_id_dir(sets, ids, args.per_id_dir,
                                       args.digit, args.ext)
        except (ValueError, KeyError, OSError) as e:
            print("gfx_glib_writer: error: %s" % e, file=sys.stderr)
            return 2
        print("gfx_glib_writer: wrote %d per-id files to %s"
              % (len(written), args.per_id_dir))
        return 0

    try:
        data = _load_spec(spec, base, pad)
    except (ValueError, KeyError, OSError) as e:
        print("gfx_glib_writer: error: %s" % e, file=sys.stderr)
        return 2
    with open(args.out, "wb") as f:
        f.write(data)
    print("gfx_glib_writer: wrote %s (%d sets, %d bytes)"
          % (args.out, len(spec.get("sets", [])), len(data)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
