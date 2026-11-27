#!/usr/bin/env python3
"""Status: CONVERTER (frame 0, 4bpp EGA), playable: false.

Pool of Radiance combat picture blocks (CPIC1-8, DAX, frame17-single layout)
-> the FRUA per-id picture file `CPIC1<nnn>.ctl` (one GLIB leaf per id).

Reuses the PC1 container and install reading by import from
tools/gfx_pic_convert.py (not copied, not modified):
  picture_item / glib_leaf / PICTURE_FLAGS / FRUA_BASE / load_dax /
  raw_of / select_block / resolve_source / validate_out_dir / Refusal.
Read-back is this file's own (decode_cpic / verify_cpic): both items are checked.

Layout evidence (docs/gfx-picture-decode-check.md, CPIC1-8 row: 218/218 blocks
exact under frame17-single; re-checked here: all 218 pass, sizes 24x24,
24x48, 48x24, 48x48). The block is one 17-byte header (u16 height, u16
width_div8, u16 x, u16 y, u8 item_count=1, u8[8]) and 4bpp rows, high nibble
left. frame17-single is read through tools/por_pic_decode.py, not re-written.

Name and engine slot (src/engine/boot.c jt56, ~35206-35235, and the binder
l33ac, ~86160-86221): the CPIC branch calls l33ac("CPIC1", id, 3, 15), so the
per-id name is "CPIC1%03d.ctl" (art_convert.mac_name rule, the same identity
rule as tools/art_convert.py "portraits CPIC1<nnn>"). The id is the monster
code or NPC id; which id a PoR block answers to is NOT established (block
ids repeat across CPIC1-8: see plan_names and the --check-collisions flag).

Output layout (docs/gfx-picture-item-layout.md, sections 5 and 7 row 6): a
per-id CPIC leaf is TWO items, both the same picture: [picture, picture].
jt56 copies raw item 0 into combat bank 0 and raw item 1 into bank 1
(boot.c:35231-35236), so both must be pictures. No palette item is written.

Palette: pixels are EGA index i -> absolute CLUT 32 + i (PC1 rule, docs/gfx-palette-model.md
sections 0.3 and 2.2). Nothing in the per-id CPIC path installs a palette
(layout note, section 5), so the 32+i indices have no palette item beside them.
The IBM EGA RGB is the public default, not verified as PoR's own palette
(HYPOTHESIS; docs/gfx-palette-model.md 1a).

Colour 0/8 swap (Greybox claim, docs/gfx-palette-model.md section 2.3,
C:\\Modding\\GoldBox\\docs\\amiga-format-research.md line 84): the claim is
tested offline by swap_test() against the combat-class screenshots that
docs/por-observed-screen-class.md lists. The converter applies the swap only
behind a flag (--no-swap-0-8 turns it off). The default SWAP_0_8_DEFAULT is
True only because the test verdict is SUPPORTED (one distinct picture; the
doc states the sample size). Re-running the test is the check on that default.

Known conflicts (stated, not resolved here):
  * The DOS-derived sample data/work/por-openua-areatest-20261117a/CPIC.ctl
    has its palette window at 144..255 (112 entries) and draw method 0xC5 on
    24x24 pictures, not the 32..47 / 0xC2 of PC1. It is a DOS-derived library,
    not PoR bytes, so it is not evidence for PoR's CLUT window.

Output: a new or empty folder with a `data` ancestor, outside the install.
The install is opened "rb" only.

Usage
  python tools/gfx_cpic_convert.py --install DIR --list --file CPIC2
  python tools/gfx_cpic_convert.py --install DIR --file CPIC2 --block 4 --out DIR
  python tools/gfx_cpic_convert.py --install DIR --file CPIC2 --block 4 --keyed --out DIR   (A4c, opt-in)
  python tools/gfx_cpic_convert.py --install DIR --file CPIC2 --all --out DIR
  python tools/gfx_cpic_convert.py --install DIR --check-collisions
  python tools/gfx_cpic_convert.py --install DIR --swap-test --out DIR
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))
import art_convert  # noqa: E402
import artview  # noqa: E402
import gfx_pic_convert as gpc  # noqa: E402
import por_pic_decode as ppd  # noqa: E402
import por_view_tiles as vt  # noqa: E402
import prequant  # noqa: E402

TOOL = "tools/gfx_cpic_convert.py"
CANDIDATE = "frame17-single"
CPIC_FILES = tuple("CPIC%d" % k for k in range(1, 9))
DAX_SUFFIX = ".DAX"
ID_MAX = 255
SWAP_TABLE = {0: 8, 8: 0}

# Set from the swap-test verdict (docs/gfx-cpic-convert.md). True only if the
# offline test returned SUPPORTED. Verdict 2026-11-24 (run swap-test-3):
# SUPPORTED on ONE distinct picture (n=1), exact under the swap, not under
# identity. Thin evidence; see the doc before relying on it.
SWAP_0_8_DEFAULT = True

COMBAT_JSON = TOOLS_DIR.parent / "data" / "work" / "por-observed-screen-class-v2" / "observed-screen-class.json"
SHOT_ROOT = TOOLS_DIR.parent / "data" / "work" / "por-text"

Refusal = gpc.Refusal


@dataclass(frozen=True)
class CpicBlock:
    index: int
    block_id: int
    raw_size: int
    comp_size: int
    ok: bool
    width: int
    height: int
    note: str


# --------------------------------------------------------------------------
# Frame, swap and naming
# --------------------------------------------------------------------------


def frame0(raw: bytes) -> ppd.Frame:
    """The single frame of a frame17-single CPIC block (tools/por_pic_decode.py)."""
    cand = ppd.candidate_by_name(CANDIDATE)
    chk = cand.check(raw)
    if not chk.ok:
        raise Refusal("block is not frame17-single: %s" % chk.note)
    frames = cand.decode(raw)
    if len(frames) != 1:
        raise Refusal("frame17-single gave %d frames, expected 1" % len(frames))
    return frames[0]


def apply_swap(frame: ppd.Frame, swap: bool) -> ppd.Frame:
    """Colour 0 <-> 8 on the EGA index (Greybox claim) when swap is True."""
    if not swap:
        return frame
    table = bytes(SWAP_TABLE.get(i, i) for i in range(16))
    return ppd.Frame(frame.width, frame.height, frame.indices.translate(bytes.maketrans(bytes(range(16)), table)))


def cpic_name(block_id: int) -> str:
    """Per-id design file name: CPIC1<nnn>.ctl (art_convert.mac_name identity rule)."""
    if not 0 <= block_id <= ID_MAX:
        raise Refusal("picture id %d outside 0..%d" % (block_id, ID_MAX))
    return art_convert.mac_name("CPIC1%03d.TLB" % block_id)


def picture_leaf(frame: ppd.Frame) -> bytes:
    """The per-id CPIC leaf: [picture, picture] (no palette item).

    Bank 0 and bank 1 of the combat overlay are raw items 0 and 1
    (docs/gfx-picture-item-layout.md section 5). Both hold the same picture
    until the a / a+128 pairing is known (section 6, item 5)."""
    pic = gpc.picture_item(frame)
    return gpc.glib_leaf([pic, pic])


def convert_frame(frame: ppd.Frame, swap: bool) -> Tuple[bytes, ppd.Frame]:
    """-> (GLIB bytes, the frame actually written after the optional swap)."""
    out = apply_swap(frame, swap)
    return picture_leaf(out), out


# --------------------------------------------------------------------------
# Keyed variant (opt-in, --keyed). Added by G-ART A4c; the default above is unchanged.
#
# Stock FRUA CPIC.TLB (DISK2, measured in docs/gfx-a4c-combat-art.md) stores its combat
# pictures as flags 0xC5 (raw 8bpp, index 255 skipped = transparent), uses absolute
# indices 144..255 with a 112-entry palette at 144, and never uses index 8. Over the
# PoR corpus, PoR index 0 is 63% of pixels and index 8 is 12%; in the stock file
# index 255 is 48% and index 0 is 15%. Keyed mode therefore maps PoR 0 -> key 255
# (transparent) and PoR 8 -> index 0 (black, the swap's 8 -> 0 half), and keeps
# 1..7 and 9..15 as they are. That is the swap with 0 made transparent instead of 8.
# The Greybox claim (black <-> transparent) is the reason; the screen test is
# consistent with it, but no picture is proven transparent by a pixel on screen.
# --------------------------------------------------------------------------

KEY_INDEX = 255                 # FRUA stock transparency key (flags 0xC5 skip)
PICTURE_FLAGS_KEYED = 0xC5      # raw 8bpp, low nibble 5, bit 0x40 colour (stock CPIC uses this)


def keyed_index(v: int) -> int:
    """PoR EGA index -> keyed-mode index before the CLUT base: 0 -> transparent, 8 -> 0."""
    if v == 0:
        return KEY_INDEX
    if v == 8:
        return 0
    return v


def keyed_frame(frame: ppd.Frame, clut_base: int) -> List[int]:
    """Absolute CLUT index per pixel in keyed mode (255 = transparent)."""
    if not 0 <= clut_base <= KEY_INDEX - gpc.EGA_COUNT:
        raise Refusal("clut base %d leaves no room for 16 colours below the key %d" % (clut_base, KEY_INDEX))
    out = []
    for v in frame.indices:
        k = keyed_index(v)
        out.append(KEY_INDEX if k == KEY_INDEX else clut_base + k)
    return out


def keyed_picture_item(frame: ppd.Frame, clut_base: int) -> bytes:
    """Raw 8bpp keyed picture item, flags 0xC5 (stock CPIC form): 8-byte header then rows."""
    if frame.width % 8:
        raise Refusal("frame width %d is not a multiple of 8" % frame.width)
    if frame.width // 8 > 255 or frame.height > 65535:
        raise Refusal("frame %dx%d exceeds the GLIB header fields" % (frame.width, frame.height))
    body = bytes(keyed_frame(frame, clut_base))
    if len(body) % 2:
        body += b"\x00"
    header = struct.pack(">HhhBB", frame.height, 0, 0, frame.width // 8, PICTURE_FLAGS_KEYED)
    return header + body


def keyed_leaf(frame: ppd.Frame, clut_base: int = gpc.FRUA_BASE) -> bytes:
    """Keyed per-id CPIC leaf: [picture, picture], same layout as picture_leaf."""
    pic = keyed_picture_item(frame, clut_base)
    return gpc.glib_leaf([pic, pic])


def decode_keyed(glib: bytes) -> List[Tuple[int, int, List[Optional[int]]]]:
    """Read back both keyed items -> [(width, height, absolute indices or None = transparent)].

    Reads the raw rows directly (not through artview), so the keyed path does not depend on
    the reader that the opaque path uses. Refuses any item that is not flags 0xC5."""
    top = prequant.parse_glib(glib)
    if top is None:
        raise Refusal("output is not a GLIB container")
    count, offs = top
    if count != 2:
        raise Refusal("output has %d items, expected 2" % count)
    items = []
    for i in range(count):
        ent = glib[offs[i]:offs[i + 1]]
        if len(ent) < 8:
            raise Refusal("item %d is truncated" % i)
        height, _yb, _xb, w8, flags = struct.unpack(">HhhBB", ent[:8])
        if flags != PICTURE_FLAGS_KEYED:
            raise Refusal("item %d flags 0x%02X, expected 0x%02X" % (i, flags, PICTURE_FLAGS_KEYED))
        width = w8 * 8
        raw = ent[8:8 + width * height]
        if len(raw) != width * height:
            raise Refusal("item %d has %d pixel bytes, expected %d" % (i, len(raw), width * height))
        items.append((width, height, [None if v == KEY_INDEX else v for v in raw]))
    return items


def verify_keyed(glib: bytes, frame: ppd.Frame, clut_base: int) -> None:
    """Raise Refusal unless BOTH keyed items read back to the expected keyed pixels."""
    want = [None if v == KEY_INDEX else v for v in keyed_frame(frame, clut_base)]
    for i, (w, h, px) in enumerate(decode_keyed(glib)):
        if (w, h) != (frame.width, frame.height):
            raise Refusal("item %d round trip size %dx%d, source %dx%d"
                          % (i, w, h, frame.width, frame.height))
        if px != want:
            raise Refusal("item %d round trip pixels differ from the keyed source" % i)


def convert_block_keyed(frame: ppd.Frame, clut_base: int = gpc.FRUA_BASE) -> bytes:
    """Keyed GLIB leaf for one frame, read back and verified before return."""
    glib = keyed_leaf(frame, clut_base)
    verify_keyed(glib, frame, clut_base)
    return glib


def decode_cpic(glib: bytes) -> List[Tuple[int, int, List[int]]]:
    """Read back both items of a per-id CPIC leaf -> [(width, height, EGA indices)] per item.

    Uses the repo reader tools/artview.py (piece_pixels) so the round trip goes
    through code that is not this converter. Refuses a palette item (low nibble
    of flags 8) and any item that is not the PC1 picture flags byte."""
    top = prequant.parse_glib(glib)
    if top is None:
        raise Refusal("output is not a GLIB container")
    count, offs = top
    if count != 2:
        raise Refusal("output has %d items, expected 2" % count)
    items = []
    for i in range(count):
        ent = glib[offs[i]:offs[i + 1]]
        if len(ent) < 8:
            raise Refusal("item %d is truncated" % i)
        height, _ybear, _xbear, w8, flags = struct.unpack(">HhhBB", ent[:8])
        if (flags & 15) == 8:
            raise Refusal("item %d is a palette block (flags 0x%02X)" % (i, flags))
        if flags != gpc.PICTURE_FLAGS:
            raise Refusal("item %d flags 0x%02X, expected 0x%02X" % (i, flags, gpc.PICTURE_FLAGS))
        width = w8 * 8
        px = artview.piece_pixels(glib, i)
        if len(px) != width * height:
            raise Refusal("item %d reader returned %d pixels, expected %d"
                          % (i, len(px), width * height))
        out = []
        for y in range(height):
            for x in range(width):
                v = px.get((x, y))
                if v is None:
                    raise Refusal("item %d reader has no pixel at (%d,%d)" % (i, x, y))
                out.append(v - gpc.FRUA_BASE)
        items.append((width, height, out))
    return items


def verify_cpic(glib: bytes, frame: ppd.Frame) -> None:
    """Raise Refusal unless BOTH items read back to the source frame 0."""
    for i, (w, h, idx) in enumerate(decode_cpic(glib)):
        if (w, h) != (frame.width, frame.height):
            raise Refusal("item %d round trip size %dx%d, source %dx%d"
                          % (i, w, h, frame.width, frame.height))
        if idx != list(frame.indices):
            raise Refusal("item %d round trip pixels differ from source frame 0" % i)


def plan_names(items: Sequence[Tuple[str, int, int, str]]) -> Dict[str, Tuple[str, int, int]]:
    """items: (pic_file, block_id, toc_index, output name). Refuses name collisions."""
    seen: Dict[str, Tuple[str, int, int]] = {}
    clashes: List[str] = []
    for pic_file, block_id, index, name in items:
        if name in seen:
            first = seen[name]
            clashes.append("%s: %s block %d (toc %d) and %s block %d (toc %d)"
                           % (name, first[0], first[1], first[2], pic_file, block_id, index))
        else:
            seen[name] = (pic_file, block_id, index)
    if clashes:
        raise Refusal("%d output name collision(s); refusing. First: %s"
                      % (len(clashes), clashes[0]))
    return seen


# --------------------------------------------------------------------------
# Reading the install
# --------------------------------------------------------------------------


def list_blocks(install: Path, pic_file: str) -> List[CpicBlock]:
    data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
    rows = []
    for e in entries:
        raw = gpc.raw_of(data, base, e)
        try:
            f = frame0(raw)
            rows.append(CpicBlock(e.index, e.block_id, e.raw_size, e.comp_size,
                                  True, f.width, f.height, "ok"))
        except Refusal as exc:
            rows.append(CpicBlock(e.index, e.block_id, e.raw_size, e.comp_size,
                                  False, 0, 0, str(exc)))
    return rows


def convert_block(install: Path, pic_file: str, block_id: Optional[int] = None,
                  index: Optional[int] = None, picture_id: Optional[int] = None,
                  swap: bool = SWAP_0_8_DEFAULT, keyed: bool = False,
                  clut_base: int = gpc.FRUA_BASE):
    """-> (output name, GLIB bytes, written frame). Read-back verified.

    keyed=True writes the opt-in keyed form (keyed_leaf): the swap flag is not used
    (keyed mode has its own 0/8 mapping) and clut_base sets the first CLUT index."""
    data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
    entry = gpc.select_block(entries, block_id, index)
    src = frame0(gpc.raw_of(data, base, entry))
    pid = entry.block_id if picture_id is None else picture_id
    if keyed:
        return cpic_name(pid), convert_block_keyed(src, clut_base), src
    glib, out = convert_frame(src, swap)
    verify_cpic(glib, out)
    return cpic_name(pid), glib, out


def convert_all(install: Path, pic_file: str, swap: bool = SWAP_0_8_DEFAULT):
    """Every block of one file -> [(name, glib, toc index, block id)]. Name collisions refuse."""
    data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
    planned = []
    for e in entries:
        frame = frame0(gpc.raw_of(data, base, e))
        glib, out = convert_frame(frame, swap)
        verify_cpic(glib, out)
        planned.append((pic_file, e.block_id, e.index, cpic_name(e.block_id), glib))
    plan_names([(p[0], p[1], p[2], p[3]) for p in planned])
    return [(p[3], p[4], p[2], p[1]) for p in planned]


def present_cpic_files(install: Path) -> List[str]:
    """The CPIC1-8 DAX files that exist in the install (case-insensitive)."""
    names = {c.name.upper() for c in install.iterdir()} if install.is_dir() else set()
    return [f for f in CPIC_FILES if (f + DAX_SUFFIX) in names]


def all_name_items(install: Path) -> List[Tuple[str, int, int, str]]:
    items = []
    for pic_file in present_cpic_files(install):
        data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
        for e in entries:
            items.append((pic_file, e.block_id, e.index, cpic_name(e.block_id)))
    return items


def format_list(rows: List[CpicBlock]) -> str:
    lines = ["idx  block  raw     comp    frame0      status"]
    for r in rows:
        dims = "%dx%d" % (r.width, r.height) if r.ok else "-"
        status = "ok" if r.ok else "refused: " + r.note
        lines.append("%3d  %5d  %6d  %6d  %-10s  %s"
                     % (r.index, r.block_id, r.raw_size, r.comp_size, dims, status))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Offline colour 0/8 swap test (screenshots: READ only)
# --------------------------------------------------------------------------


def combat_screens(combat_json: Path = COMBAT_JSON, shot_root: Path = SHOT_ROOT) -> List[Tuple[str, Path]]:
    """The combat-class shots named by docs/por-observed-screen-class.md (the JSON it writes)."""
    doc = json.loads(combat_json.read_text(encoding="utf-8"))
    out = []
    for row in doc["shots"]:
        if row.get("class") != "combat":
            continue
        path = shot_root / row["run"] / row["file"]
        out.append(("%s/%s" % (row["run"], row["file"]), path))
    return out


def load_screens(shots: Sequence[Tuple[str, Path]], origin=vt.DEFAULT_ORIGIN):
    """-> (unique screens as (label, rows of bytes, 200 rows x 320), count of shots read)."""
    import hashlib
    uniq: Dict[str, Tuple[str, List[bytes]]] = {}
    read = 0
    for label, path in shots:
        if not path.is_file():
            continue
        _w, _h, px = vt.read_png(path)
        frame = vt.to_ega_frame(px, origin)
        rows = [bytes(r) for r in frame]
        read += 1
        key = hashlib.sha256(b"".join(rows)).hexdigest()
        uniq.setdefault(key, (label, rows))
    return [(label, rows) for label, rows in uniq.values()], read


def exact_hits(screen_rows: Sequence[bytes], tmpl_rows: Sequence[bytes]) -> List[Tuple[int, int]]:
    """Every (x, y) where the template matches the screen with 0 mismatches (stdlib only)."""
    h = len(tmpl_rows)
    w = len(tmpl_rows[0])
    sw, sh = len(screen_rows[0]), len(screen_rows)
    hits = []
    if h > sh or w > sw:
        return hits
    first = tmpl_rows[0]
    for y in range(sh - h + 1):
        row0 = screen_rows[y]
        start = 0
        while True:
            x = row0.find(first, start)
            if x < 0 or x > sw - w:
                break
            if all(screen_rows[y + r][x:x + w] == tmpl_rows[r] for r in range(1, h)):
                hits.append((x, y))
            start = x + 1
    return hits


def mismatch_at(screen_rows: Sequence[bytes], tmpl_rows: Sequence[bytes], x: int, y: int) -> int:
    """Pixel mismatches of the template placed at (x, y)."""
    total = 0
    for r, trow in enumerate(tmpl_rows):
        srow = screen_rows[y + r][x:x + len(trow)]
        total += sum(1 for a, b in zip(srow, trow) if a != b)
    return total


def rows_of(f: ppd.Frame) -> List[bytes]:
    return [f.indices[r * f.width:(r + 1) * f.width] for r in range(f.height)]


def swap_verdict(identity_only: int, swap_only: int) -> str:
    if swap_only > identity_only:
        return "SUPPORTED"
    if identity_only > swap_only:
        return "CONTRADICTED"
    return "INCONCLUSIVE"


def _first_hit(screens, tmpl_rows):
    """-> (total hits, first (x, y, screen label)) over all unique screens."""
    total = 0
    first = None
    for label, rows in screens:
        hits = exact_hits(rows, tmpl_rows)
        total += len(hits)
        if hits and first is None:
            first = (hits[0][0], hits[0][1], label, rows)
    return total, first


def swap_test(install: Path, screens: Sequence[Tuple[str, List[bytes]]], shots_read: int,
              min_colours: int = 4) -> dict:
    """Exact-placement test of the Greybox colour 0/8 swap on every CPIC block (frame 0).

    For each DISTINCT picture (same size and pixels) that has at least
    min_colours EGA indices (a flat fill would match any flat patch of the
    screen), search every unique combat screen for an exact (0-mismatch)
    placement, once with the file's indices (identity) and once with 0<->8
    swapped. The verdict is over pictures that have an exact placement under
    exactly one mapping:
      SUPPORTED     the swap-only count is larger than the identity-only count
      CONTRADICTED  the identity-only count is larger
      INCONCLUSIVE  otherwise (including both zero: no picture appears)
    Mismatch counts are given at each placement found: the other mapping's
    pixel mismatches at the same spot. Best-offset mismatch over all positions
    is NOT computed (stdlib search is exact-only)."""
    blocks = []
    for pic_file in present_cpic_files(install):
        data, entries, base = gpc.load_dax(gpc.resolve_source(install, pic_file))
        for e in entries:
            try:
                f = frame0(gpc.raw_of(data, base, e))
            except Refusal:
                continue
            blocks.append((pic_file, e.block_id, e.index, f))

    rows = []
    counts = {"identity_only": 0, "swap_only": 0, "both": 0, "neither": 0}
    excluded_flat = 0
    duplicates = 0
    seen_pictures = set()
    for pic_file, bid, index, f in blocks:
        distinct = len(set(f.indices))
        if distinct < min_colours:
            excluded_flat += 1
            continue
        # The same picture under several block ids or files is ONE piece of
        # evidence; count it once so duplicates do not inflate the verdict.
        key = (f.width, f.height, f.indices)
        if key in seen_pictures:
            duplicates += 1
            continue
        seen_pictures.add(key)
        ident_rows = rows_of(f)
        swap_rows = rows_of(apply_swap(f, True))
        n_id, hit_id = _first_hit(screens, ident_rows)
        n_sw, hit_sw = _first_hit(screens, swap_rows)
        if n_id and n_sw:
            counts["both"] += 1
        elif n_id:
            counts["identity_only"] += 1
        elif n_sw:
            counts["swap_only"] += 1
        else:
            counts["neither"] += 1
        entry = {
            "file": pic_file, "block_id": bid, "index": index,
            "width": f.width, "height": f.height, "distinct": distinct,
            "identity_exact_hits": n_id, "swap_exact_hits": n_sw,
            "identity_first": None, "swap_first": None,
            "mismatch_identity_at_swap_hit": None, "mismatch_swap_at_identity_hit": None,
        }
        if hit_id:
            entry["identity_first"] = {"x": hit_id[0], "y": hit_id[1], "screen": hit_id[2]}
            entry["mismatch_swap_at_identity_hit"] = mismatch_at(hit_id[3], swap_rows, hit_id[0], hit_id[1])
        if hit_sw:
            entry["swap_first"] = {"x": hit_sw[0], "y": hit_sw[1], "screen": hit_sw[2]}
            entry["mismatch_identity_at_swap_hit"] = mismatch_at(hit_sw[3], ident_rows, hit_sw[0], hit_sw[1])
        rows.append(entry)

    verdict = swap_verdict(counts["identity_only"], counts["swap_only"])
    return {
        "schema": "openua.gfx-cpic-swap-test",
        "schema_version": 2,
        "tool": TOOL,
        "status": "OFFLINE TEST of the Greybox colour 0/8 swap claim (exact placement)",
        "playable": False,
        "question": "Are CPIC colours 0 and 8 swapped on the combat screen?",
        "screens_read": shots_read,
        "screens_unique": len(screens),
        "blocks_total": len(blocks),
        "blocks_flat_excluded": excluded_flat,
        "blocks_duplicate_content": duplicates,
        "pictures_tested": len(rows),
        "min_colours": min_colours,
        "exact_counts": counts,
        "verdict": verdict,
        "rule": "SUPPORTED if swap-only > identity-only; CONTRADICTED if identity-only > swap-only; else INCONCLUSIVE",
        "rows": rows,
    }


def run_swap_test(install: Path, out: Path, combat_json: Path = COMBAT_JSON,
                  shot_root: Path = SHOT_ROOT) -> dict:
    shots = combat_screens(combat_json, shot_root)
    screens, read = load_screens(shots)
    if not screens:
        raise Refusal("no combat screenshot could be read under %s" % shot_root)
    report = swap_test(install, screens, read)
    out.mkdir(parents=True, exist_ok=True)
    (out / "swap-test.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return report


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PoR combat pictures (CPIC1-8, frame 0) -> FRUA CPIC1<nnn>.ctl")
    ap.add_argument("--install", required=True, help="Pool of Radiance install folder (read only)")
    ap.add_argument("--file", dest="pic_file", help="CPIC1 .. CPIC8 (DAX)")
    ap.add_argument("--list", action="store_true", help="list the blocks of --file and exit")
    ap.add_argument("--block", type=int, help="PoR block id")
    ap.add_argument("--index", type=int, help="PoR TOC index (when a block id repeats)")
    ap.add_argument("--id", type=int, dest="picture_id",
                    help="FRUA picture id for the file name (default: the block id, a placeholder)")
    ap.add_argument("--all", action="store_true", help="convert every block of --file into --out")
    ap.add_argument("--check-collisions", action="store_true",
                    help="report output-name collisions across CPIC1-8 and exit 2 if any")
    ap.add_argument("--swap-test", action="store_true",
                    help="offline test of the colour 0/8 swap on the combat screenshots (writes swap-test.json to --out)")
    sw = ap.add_mutually_exclusive_group()
    sw.add_argument("--swap-0-8", dest="swap", action="store_true", default=None,
                    help="apply the colour 0<->8 swap (off by default; see SWAP_0_8_DEFAULT)")
    sw.add_argument("--no-swap-0-8", dest="swap", action="store_false",
                    help="do not apply the swap")
    ap.add_argument("--keyed", action="store_true",
                    help="write the keyed form (flags 0xC5, index 255 transparent, PoR 0 -> key, 8 -> 0); "
                         "single block only; not the default (see docs/gfx-a4c-combat-art.md)")
    ap.add_argument("--clut-base", type=int, default=gpc.FRUA_BASE,
                    help="with --keyed: absolute CLUT index of EGA index 0 (default 32)")
    ap.add_argument("--out", help="output folder (new or empty, under a folder named data)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    swap = SWAP_0_8_DEFAULT if args.swap is None else args.swap
    if args.keyed:
        if args.swap is True:
            raise SystemExit("refused: --keyed has its own 0/8 mapping; do not combine with --swap-0-8")
        if args.all:
            raise SystemExit("refused: --keyed writes one block (--block); --all is not keyed")
        swap = False
    try:
        if args.list:
            if not args.pic_file:
                raise Refusal("--list needs --file")
            print(format_list(list_blocks(install, args.pic_file)))
            return 0
        if args.check_collisions:
            items = all_name_items(install)
            by_name: Dict[str, List[Tuple[str, int, int]]] = {}
            for pic_file, bid, index, name in items:
                by_name.setdefault(name, []).append((pic_file, bid, index))
            clashes = {n: v for n, v in by_name.items() if len(v) > 1}
            print("blocks %d, distinct names %d, colliding names %d (blocks in collisions %d)"
                  % (len(items), len(by_name), len(clashes), sum(len(v) for v in clashes.values())))
            for name in sorted(clashes)[:5]:
                print("  %s <- %s" % (name, ", ".join("%s block %d" % (f, b) for f, b, _ in clashes[name])))
            return 2 if clashes else 0
        if args.out is None:
            raise Refusal("--out is required for conversion and the swap test")
        out = gpc.validate_out_dir(install, Path(args.out))
        if args.swap_test:
            report = run_swap_test(install, out)
            c = report["exact_counts"]
            print("swap test: %d blocks, %d distinct pictures tested (%d flat excluded, %d duplicate content), "
                  "%d unique combat screens; identity-only %d, swap-only %d, both %d, neither %d; verdict %s"
                  % (report["blocks_total"], report["pictures_tested"], report["blocks_flat_excluded"],
                     report["blocks_duplicate_content"], report["screens_unique"],
                     c["identity_only"], c["swap_only"], c["both"], c["neither"], report["verdict"]))
            return 0
        if not args.pic_file:
            raise Refusal("--file is required (CPIC1 .. CPIC8)")
        if args.all:
            written = convert_all(install, args.pic_file, swap)
            out.mkdir(parents=True, exist_ok=True)
            for name, glib, _index, _bid in written:
                (out / name).write_bytes(glib)
            print("wrote %d files to %s (%s, swap %s); read-back OK"
                  % (len(written), out, args.pic_file, "on" if swap else "off"))
            return 0
        name, glib, frame = convert_block(install, args.pic_file, args.block, args.index,
                                          args.picture_id, swap, keyed=args.keyed,
                                          clut_base=args.clut_base)
        out.mkdir(parents=True, exist_ok=True)
        (out / name).write_bytes(glib)
        mode = ("keyed, clut %d" % args.clut_base) if args.keyed else ("swap %s" % ("on" if swap else "off"))
        print("wrote %s (%dx%d, frame 0 of %s, %d bytes, %s); round trip OK"
              % (out / name, frame.width, frame.height, args.pic_file, len(glib), mode))
        return 0
    except Refusal as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
