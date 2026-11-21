#!/usr/bin/env python3
"""OpenUA-local Pool of Radiance save patcher: area art and map override in a COPY of a save.

Status: OBSERVED-LIVE for areas 1, 2 and 4 (live loads of patched copies: area 4 / GEO4 block 21;
area 2 / GEO2 blocks 9 and 15; area 1 / GEO1 block 18 with an embedded ECL1/18 body, where the on-screen
text followed that body; the body link is a hypothesis). Areas 3, 6, 7 and 8 were loaded only in the
M2 survey with the same patches (one map each, observed, not re-checked here); area 5 was not run.
playable: false. The retail install is read only; the tool writes exactly one new save file (never
inside the install) plus a JSON sidecar.

Live observation (2026-11-20, DOSBox-X, retail SAVGAMA.DAT, 13,137 bytes, area 2, GEO block 20):
the game's own Load command reads a save that embeds the area-struct image and the ECL block of
the current map. Editing those bytes in a copy made the game load another area's art and map; this
was verified live for area 4 / GEO4 block 21 (the game opened GEO4, WALLDEF4, 8X8D4 and rendered
that map).

Patched bytes (offsets in the 13,137-byte save). Nothing else is written.
  0, 3621            area digit n (1..8)
  395, 485           GEO block id g
  1013, 1015, 1017   WALLDEF block ids s1, s2, s3 (u16 LE each)
  5518               embedded ECL init: 21 00 g 00 02 00 ff 37 00 s1 00 s2 00 s3 starts at 5516
  5525, 5527, 5529   ... so s1, s2, s3 are these single bytes
  12801, 12802, 12803  party pose x, y, facing (0 N, 2 E, 4 S, 6 W)

Before patching, the template is verified byte for byte (length, area digits, GEO ids, the
WALLDEF words and the embedded ECL init bytes 5516..5529). Any mismatch is a named refusal, so a
different save is never silently patched.

Sets. --sets auto (default) decodes block g of ECL{n}.DAX and reads (s1, s2, s3) from the init
pattern. --sets S1,S2,S3 gives them explicitly. Each set must be a block id of WALLDEF{n}.DAX, or
127 / 255, which mean empty (allowed; listed in the sidecar as empty_sets).

ECL body (--ecl-body AREA/BLOCK, optional). The save also holds a copy of an ECL script block at
bytes 5119..12797 (7,679 bytes; the init pattern sits 397 bytes in, at 5516). The save copy equals
decoded ECL2/20 except bytes 0 and 1. --ecl-body 2/20 writes the decoded body of ECL2.DAX block 20
at 5119, zero-pads the rest of the 7,679-byte region, and keeps the template's bytes 0 and 1 (the
save copy's own header). The body must decode to at most 7,679 bytes. The init operands are written
AFTER the body, so bytes 5518, 5525, 5527 and 5529 of the region are the operands whatever the body
holds there. The sidecar records the body as one "ecl_body" entry; byte_patches still lists only
the operand writes. HYPOTHESIS: that the game runs the body stored in the save is supported by one
live check (2026-11-20), not proven.

Init operands under --ecl-body. The four init operand bytes (5518, 5525, 5527, 5529) lie inside the
region. They are written only when the NEW body has the init pattern at region offset 397, the shape
21 00 g 00 02 00 ff 37 00 s1 00 s2 00 s3 (g and s1..s3 free; the 02 is literal, see
ECL_INIT_SHAPE_RE). Then the sidecar records ecl_body.init_patched true. When the body lacks that
pattern, those four bytes are NOT patched: they keep whatever the body holds there, the sidecar
records init_patched false with init_patched_reason, and the plan output prints a WARNING. The
out-of-region fields (area digits, GEO id offsets, WALLDEF words, pose) are patched either way.
Without --ecl-body nothing changes: the default output is byte-identical to the earlier tool.

Pose. Default --pos is the first cell in row-major order of GEO block g that has at least one open
edge (wall slot 0 on N, E, S or W), facing 0.

Usage
  python tools/por_area_save.py --install DIR --out FILE --area N --block G \
      [--sets S1,S2,S3|auto] [--pos X,Y,F] [--ecl-body AREA/BLOCK] [--template A|J] [--force]
      [--allow-other-name] [--dry-run]

--out must be a SAVGAM?.DAT name (unless --allow-other-name), must not sit inside the install
directory, must not exist (unless --force), and its parent folder must exist. The sidecar FILE.json
follows the same rules. Output: FILE and FILE.json (schema openua.por-area-save). No timestamps, so
the sidecar is deterministic.

Exit codes: 0 ok (or dry run); 2 refused (any SaveRefused, or an argparse error); 1 I/O error.

Offsets are verified only for patching a copy of the area-2 saves; area/Pieces choices for other
areas are what the ECL block of that area contains. To run the result, place it where the DOSBox
overlay shadows the retail save (see describe_overlay_hint()).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Sequence, Set, Tuple

import por_map as pm

TOOL_VERSION = "por_area_save/1"
SCHEMA = "openua.por-area-save"
SCHEMA_VERSION = 1              # "ecl_body" is optional and present only with --ecl-body
STATUS = "observed-live-areas-1-2-4"
HYPOTHESIS_NOTE = ("offsets are verified only for patching a copy of the area-2 saves; "
                   "area/Pieces choices for other areas are what the ECL block of that area contains")
SAVE_LENGTH = 13137
AREA_MIN, AREA_MAX = 1, 8
BLOCK_MAX = 255
EMPTY_SETS = (127, 255)
FACINGS = (0, 2, 4, 6)
GRID_MAX = 15
TEMPLATES = {"A": "SAVGAMA.DAT", "J": "SAVGAMJ.DAT"}
DEFAULT_TEMPLATE = "A"
EXIT_OK, EXIT_ERROR, EXIT_REFUSED = 0, 1, 2
SAVE_NAME_RE = re.compile(r"^SAVGAM.\.DAT$", re.IGNORECASE)

AREA_DIGIT_OFFSETS = (0, 3621)
GEO_ID_OFFSETS = (395, 485)
WALLDEF_WORD_OFFSETS = (1013, 1015, 1017)
ECL_INIT_OFFSET = 5516          # the 0x21 opcode; g is at +2, s1/s2/s3 at +9/+11/+13
INIT_IN_BLOCK = 397             # the init pattern's offset inside the decoded ECL block 20
ECL_BODY_START = ECL_INIT_OFFSET - INIT_IN_BLOCK     # 5119: the embedded body's first byte
ECL_BODY_LENGTH = 7679          # the template's region (the decoded ECL2/20 raw size)
ECL_BODY_HEADER = 2             # bytes 0..1 of the region are kept from the template
ECL_BODY_REGION = frozenset(range(ECL_BODY_START, ECL_BODY_START + ECL_BODY_LENGTH))
ECL_BODY_NOTE = ("embedded-body hypothesis: the game runs the ECL body stored in the save; supported by "
                 "one live check (2026-11-20, GEO2/9 cells showed ECL2/20 text), not proven")
ECL_BODY_RE = re.compile(r"^\s*(\d+)\s*/\s*(\d+)\s*$")
ECL_INIT_TEMPLATE = (0x21, 0x00, 20, 0x00, 0x02, 0x00, 0xFF, 0x37, 0x00, 2, 0x00, 4, 0x00, 1)
# The init shape a foreign --ecl-body must carry at region offset INIT_IN_BLOCK (397) before the four
# init operands in the region (5518, 5525, 5527, 5529) are written. g and s1..s3 are free; the 02 is
# literal (auto_sets' own regex leaves that byte free, this check does not).
ECL_INIT_SHAPE_RE = re.compile(rb"\x21\x00.\x00\x02\x00\xff\x37\x00.\x00.\x00.", re.DOTALL)
INIT_OPERANDS_IN_REGION = (5518, 5525, 5527, 5529)
INIT_MISSING_REASON = ("the body has no init pattern 21 00 g 00 02 00 ff 37 00 s1 00 s2 00 s3 at region "
                       "offset 397; the init operands 5518, 5525, 5527, 5529 are left as the body holds them")
TEMPLATE_WORDS = (2, 4, 1)      # WALLDEF ids the area-2 template carries at 1013/1015/1017
POSE_OFFSET = 12801

# Every offset the tool may write. Nothing outside this set is ever changed.
DOCUMENTED_OFFSETS = frozenset(
    list(AREA_DIGIT_OFFSETS) + list(GEO_ID_OFFSETS)
    + [o + k for o in WALLDEF_WORD_OFFSETS for k in (0, 1)]
    + [5518, 5525, 5527, 5529]
    + [POSE_OFFSET, POSE_OFFSET + 1, POSE_OFFSET + 2])

OVERLAY_HINT = ("Place the output at data/work/dosbox-x/overlay/POOLRAD/SAVGAMA.DAT (the DOSBox "
                "overlay write dir shadows the retail file; the retail file is never modified). "
                "Remove it afterwards to get the original save back.")


class SaveRefused(Exception):
    """A named refusal (exit 2). The message says which input, file or byte."""


@dataclass(frozen=True)
class Plan:
    template: str                             # "A" or "J"
    template_file: str
    template_sha256: str
    area: int
    block: int
    sets: Tuple[int, int, int]
    sets_source: str                          # "auto" | "explicit"
    pos: Tuple[int, int, int]                 # x, y, facing
    pos_source: str                           # "default" | "explicit"
    out_bytes: bytes
    patches: Tuple[Tuple[int, int, int], ...] # (offset, old, new), every documented operand byte
    ecl_body: Optional[dict] = None           # set only with --ecl-body; not part of byte_patches

    @property
    def empty_sets(self) -> List[int]:
        return [s for s in self.sets if s in EMPTY_SETS]


def describe_overlay_hint() -> str:
    """Where to put the output so the game loads it, and how to undo that. Read-only text."""
    return OVERLAY_HINT


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sidecar_path(out: Path) -> Path:
    return out.with_name(out.name + ".json")


# --------------------------------------------------------------------------
# Install reads (read-only)
# --------------------------------------------------------------------------

def _find_file(install: Path, name: str) -> Path:
    if not install.is_dir():
        raise SaveRefused(f"--install {install} is not a folder")
    for folder in (install, install / "POOLRAD"):
        if folder.is_dir():
            for entry in sorted(folder.iterdir()):
                if entry.is_file() and entry.name.upper() == name.upper():
                    return entry
    raise SaveRefused(f"{name} is not in the install folder or its POOLRAD subfolder")


def _dax(install: Path, name: str):
    path = _find_file(install, name)
    try:
        data = path.read_bytes()
        entries, base = pm.parse_dax(data)
    except (OSError, pm.PorMapError) as exc:
        raise SaveRefused(f"{name}: {exc}")
    return data, entries, base


def _block_ids(install: Path, name: str) -> Set[int]:
    _, entries, _ = _dax(install, name)
    return {e.block_id for e in entries}


def _load_block(install: Path, name: str, block_id: int) -> bytes:
    """Decode one DAX block by id (the same path por_view_geo_correlate.load_geo_block takes)."""
    data, entries, base = _dax(install, name)
    matches = [e for e in entries if e.block_id == block_id]
    if not matches:
        raise SaveRefused(f"{name} has no block {block_id}")
    if len(matches) > 1:
        raise SaveRefused(f"{name} has {len(matches)} blocks with id {block_id}; ambiguous")
    e = matches[0]
    start = base + e.data_offset
    try:
        return pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
    except pm.PorMapError as exc:
        raise SaveRefused(f"{name} block {block_id}: {exc}")


def _read_template(install: Path, file_name: str) -> bytes:
    path = _find_file(install, file_name)
    try:
        return path.read_bytes()
    except OSError as exc:
        raise SaveRefused(f"{file_name}: {exc}")


# --------------------------------------------------------------------------
# Template verification
# --------------------------------------------------------------------------

def _expect_bytes(data: bytes, off: int, want: Sequence[int], label: str) -> None:
    for i, w in enumerate(want):
        if data[off + i] != w:
            raise SaveRefused(f"template is not the verified layout: {label}: byte {off + i} "
                              f"is {data[off + i]}, expected {w}")


def _expect_u16(data: bytes, off: int, want: int, label: str) -> None:
    got = struct.unpack_from("<H", data, off)[0]
    if got != want:
        raise SaveRefused(f"template is not the verified layout: {label}: u16 at {off} "
                          f"is {got}, expected {want}")


def verify_template(data: bytes, label: str) -> None:
    if len(data) != SAVE_LENGTH:
        raise SaveRefused(f"{label} is {len(data)} bytes, expected {SAVE_LENGTH}")
    _expect_bytes(data, AREA_DIGIT_OFFSETS[0], (2,), "area digit")
    _expect_bytes(data, AREA_DIGIT_OFFSETS[1], (2,), "area digit copy")
    _expect_bytes(data, GEO_ID_OFFSETS[0], (20,), "GEO block id")
    _expect_bytes(data, GEO_ID_OFFSETS[1], (20,), "GEO block id copy")
    for off, want in zip(WALLDEF_WORD_OFFSETS, TEMPLATE_WORDS):
        _expect_u16(data, off, want, "WALLDEF block id word")
    _expect_bytes(data, ECL_INIT_OFFSET, ECL_INIT_TEMPLATE, "embedded ECL init (5516..5529)")


# --------------------------------------------------------------------------
# Argument parsing and sets/pos resolution
# --------------------------------------------------------------------------

def _is_int_in(value: int, lo: int, hi: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and lo <= value <= hi


def parse_sets(text: str) -> Tuple[int, int, int]:
    parts = text.split(",")
    if len(parts) != 3:
        raise SaveRefused(f"--sets {text!r}: expected auto or S1,S2,S3")
    vals = []
    for p in parts:
        p = p.strip()
        if not p.isdigit() or not 0 <= int(p) <= BLOCK_MAX:
            raise SaveRefused(f"--sets {text!r}: {p!r} is not a block id 0..255")
        vals.append(int(p))
    return vals[0], vals[1], vals[2]


def parse_pos(text: str) -> Tuple[int, int, int]:
    parts = text.split(",")
    if len(parts) != 3:
        raise SaveRefused(f"--pos {text!r}: expected X,Y,F")
    try:
        x, y, f = (int(p.strip()) for p in parts)
    except ValueError:
        raise SaveRefused(f"--pos {text!r}: X, Y and F must be integers")
    if not _is_int_in(x, 0, GRID_MAX) or not _is_int_in(y, 0, GRID_MAX):
        raise SaveRefused(f"--pos {text!r}: x and y must be 0..15")
    if f not in FACINGS:
        raise SaveRefused(f"--pos {text!r}: facing must be one of 0, 2, 4, 6 (N, E, S, W)")
    return x, y, f


def parse_ecl_body(text: str) -> Tuple[int, int]:
    m = ECL_BODY_RE.match(text or "")
    if m is None:
        raise SaveRefused(f"--ecl-body {text!r}: expected AREA/BLOCK, e.g. 2/20 (ECL2.DAX block 20)")
    area, block = int(m.group(1)), int(m.group(2))
    if not _is_int_in(area, AREA_MIN, AREA_MAX):
        raise SaveRefused(f"--ecl-body {text!r}: area {area} is not 1..8")
    if not _is_int_in(block, 0, BLOCK_MAX):
        raise SaveRefused(f"--ecl-body {text!r}: block {block} is not a block id 0..255")
    return area, block


def ecl_body_region(install: Path, tdata: bytes, area: int, block: int) -> Tuple[bytes, bytes, str]:
    """(decoded body, 7,679-byte region, name). The region is the body zero-padded, its first
    ECL_BODY_HEADER bytes taken from the template."""
    name = f"ECL{area}.DAX"
    body = _load_block(install, name, block)
    if len(body) > ECL_BODY_LENGTH:
        raise SaveRefused(f"{name} block {block} decodes to {len(body)} bytes; the embedded region "
                          f"holds {ECL_BODY_LENGTH} (5119..12797)")
    if len(body) < ECL_BODY_HEADER:
        raise SaveRefused(f"{name} block {block} decodes to {len(body)} bytes; too short to be a body")
    region = bytearray(ECL_BODY_LENGTH)
    region[:len(body)] = body
    region[:ECL_BODY_HEADER] = tdata[ECL_BODY_START:ECL_BODY_START + ECL_BODY_HEADER]
    return body, bytes(region), name


def auto_sets(install: Path, area: int, block: int) -> Tuple[int, int, int]:
    """Read (s1, s2, s3) from the embedded ECL init pattern in block `block` of ECL{area}.DAX."""
    ecl_name = f"ECL{area}.DAX"
    ecl = _load_block(install, ecl_name, block)
    pattern = re.compile(rb"\x21\x00" + re.escape(bytes((block,)))
                         + rb"\x00.\x00\xff\x37\x00(.)\x00(.)\x00(.)", re.DOTALL)
    matches = list(pattern.finditer(ecl))
    if not matches:
        raise SaveRefused(f"no ECL init for GEO block {block} in {ecl_name} block {block} "
                          f"(pattern 21 00 {block} 00 .. 00 ff 37 00 a 00 b 00 c); give --sets")
    if len(matches) > 1:
        raise SaveRefused(f"{len(matches)} ECL init patterns for block {block} in {ecl_name}; "
                          f"ambiguous, give --sets")
    m = matches[0]
    return m.group(1)[0], m.group(2)[0], m.group(3)[0]


def default_pos(cells: List[dict], geo_name: str, block: int) -> Tuple[int, int, int]:
    """First cell (row-major) with at least one open edge (wall slot 0), facing 0 (N)."""
    for c in cells:
        if any(c["edges"][k][0] == 0 for k in ("N", "E", "S", "W")):
            return c["x"], c["y"], 0
    raise SaveRefused(f"{geo_name} block {block} has no cell with an open edge; give --pos")


def _patch_ops(area: int, block: int, sets: Tuple[int, int, int],
               pos: Tuple[int, int, int]) -> List[Tuple[int, bytes]]:
    s1, s2, s3 = sets
    x, y, f = pos
    u16 = lambda v: struct.pack("<H", v)  # noqa: E731
    return [
        (AREA_DIGIT_OFFSETS[0], bytes((area,))),
        (AREA_DIGIT_OFFSETS[1], bytes((area,))),
        (GEO_ID_OFFSETS[0], bytes((block,))),
        (GEO_ID_OFFSETS[1], bytes((block,))),
        (WALLDEF_WORD_OFFSETS[0], u16(s1)),
        (WALLDEF_WORD_OFFSETS[1], u16(s2)),
        (WALLDEF_WORD_OFFSETS[2], u16(s3)),
        (5518, bytes((block,))),
        (5525, bytes((s1,))),
        (5527, bytes((s2,))),
        (5529, bytes((s3,))),
        (POSE_OFFSET, bytes((x, y, f))),
    ]


# --------------------------------------------------------------------------
# Planning (pure apart from reads from the install)
# --------------------------------------------------------------------------

def plan_save(install: Path, *, area: int, block: int, sets: str = "auto",
              pos: Optional[str] = None, template: str = DEFAULT_TEMPLATE,
              ecl_body: Optional[str] = None) -> Plan:
    if template not in TEMPLATES:
        raise SaveRefused(f"--template {template!r} is not A or J")
    if not _is_int_in(area, AREA_MIN, AREA_MAX):
        raise SaveRefused(f"--area {area} is not 1..8")
    if not _is_int_in(block, 0, BLOCK_MAX):
        raise SaveRefused(f"--block {block} is not a block id 0..255")

    tfile = TEMPLATES[template]
    tdata = _read_template(install, tfile)
    verify_template(tdata, tfile)

    geo_name = f"GEO{area}.DAX"
    geo_raw = _load_block(install, geo_name, block)
    try:
        cells = pm.decode_gen1_geo(geo_raw)
    except pm.PorMapError as exc:
        raise SaveRefused(f"{geo_name} block {block}: {exc}")

    if sets == "auto":
        chosen, sets_source = auto_sets(install, area, block), "auto"
    else:
        chosen, sets_source = parse_sets(sets), "explicit"

    wall_name = f"WALLDEF{area}.DAX"
    walls = _block_ids(install, wall_name)
    for s in chosen:
        if s not in EMPTY_SETS and s not in walls:
            raise SaveRefused(f"{wall_name} has no block {s} (set {s}); 127 and 255 mean empty")

    if pos is None:
        pos_xyf, pos_source = default_pos(cells, geo_name, block), "default"
    else:
        pos_xyf, pos_source = parse_pos(pos), "explicit"

    out = bytearray(tdata)
    body_info: Optional[dict] = None
    if ecl_body is not None:
        b_area, b_block = parse_ecl_body(ecl_body)
        raw_body, region, b_name = ecl_body_region(install, tdata, b_area, b_block)
        out[ECL_BODY_START:ECL_BODY_START + ECL_BODY_LENGTH] = region
        has_init = ECL_INIT_SHAPE_RE.match(region, INIT_IN_BLOCK) is not None
        body_info = {
            "source": f"{b_name}/{b_block}",
            "length": len(raw_body),
            "sha256": sha256_hex(raw_body),
            "region_start": ECL_BODY_START,
            "region_length": ECL_BODY_LENGTH,
            "header_bytes_from_template": ECL_BODY_HEADER,
            "note": ECL_BODY_NOTE,
            "init_patched": has_init,
            "init_patched_reason": ("init pattern found at region offset 397; init operands patched"
                                    if has_init else INIT_MISSING_REASON),
        }

    patches: List[Tuple[int, int, int]] = []
    skipped: Set[int] = set()
    for off, new in _patch_ops(area, block, chosen, pos_xyf):
        for i, b in enumerate(new):
            if body_info is not None and not body_info["init_patched"] and off + i in ECL_BODY_REGION:
                skipped.add(off + i)       # an init operand inside the foreign body: leave the body's byte
                continue
            patches.append((off + i, tdata[off + i], b))
            out[off + i] = b
    patches.sort()
    assert skipped <= set(INIT_OPERANDS_IN_REGION), sorted(skipped)
    assert {p[0] for p in patches} == DOCUMENTED_OFFSETS - skipped
    changed = {i for i in range(len(tdata)) if out[i] != tdata[i]}
    allowed = DOCUMENTED_OFFSETS | (ECL_BODY_REGION if body_info else frozenset())
    assert changed <= allowed, sorted(changed - allowed)

    return Plan(template=template, template_file=tfile, template_sha256=sha256_hex(tdata),
                area=area, block=block, sets=chosen, sets_source=sets_source,
                pos=pos_xyf, pos_source=pos_source, out_bytes=bytes(out),
                patches=tuple(patches), ecl_body=body_info)


def check_out(install: Path, out: Path, *, force: bool, allow_other_name: bool) -> Path:
    target = out.resolve()
    root = install.resolve()
    if target == root or root in target.parents:
        raise SaveRefused(f"--out {out} is inside the install directory; the install is read-only")
    if not allow_other_name and not SAVE_NAME_RE.match(target.name):
        raise SaveRefused(f"--out name {target.name!r} is not SAVGAM?.DAT "
                          f"(use --allow-other-name to override)")
    if not target.parent.is_dir():
        raise SaveRefused(f"--out folder {target.parent} does not exist")
    if target.is_dir():
        raise SaveRefused(f"--out {out} is a folder")
    if target.exists() and not force:
        raise SaveRefused(f"--out {out} already exists; use --force to replace it")
    side = sidecar_path(target)
    if side.exists() and not force:
        raise SaveRefused(f"sidecar {side.name} already exists; use --force to replace it")
    return target


def sidecar_doc(plan: Plan, out_name: str) -> dict:
    x, y, f = plan.pos
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_VERSION,
        "status": STATUS,
        "note": HYPOTHESIS_NOTE,
        "playable": False,
        "template": {"name": plan.template, "file": plan.template_file,
                     "sha256": plan.template_sha256},
        "output": {"name": out_name, "length": len(plan.out_bytes),
                   "sha256": sha256_hex(plan.out_bytes)},
        "area": plan.area,
        "block": plan.block,
        "sets": list(plan.sets),
        "sets_source": plan.sets_source,
        "empty_sets": plan.empty_sets,
        "pos": {"x": x, "y": y, "facing": f, "source": plan.pos_source},
        "byte_patches": [[o, old, new] for o, old, new in plan.patches],
    }
    if plan.ecl_body is not None:
        # Optional key, present only with --ecl-body, so a default sidecar is unchanged.
        doc["ecl_body"] = dict(plan.ecl_body)
    return doc


def _format_plan(plan: Plan) -> str:
    x, y, f = plan.pos
    lines = [
        f"template {plan.template} ({plan.template_file}) sha256 {plan.template_sha256}",
        f"area {plan.area}, GEO block {plan.block}, sets {plan.sets} ({plan.sets_source}), "
        f"pos x={x} y={y} facing={f} ({plan.pos_source})",
        f"patches: {len(plan.patches)} bytes (offset old -> new)",
    ]
    if plan.ecl_body is not None:
        eb = plan.ecl_body
        end = eb["region_start"] + eb["region_length"] - 1
        lines.append(f"ecl body: {eb['source']} ({eb['length']} bytes, sha256 {eb['sha256']}) -> "
                     f"region {eb['region_start']}..{end}, zero-padded "
                     f"{eb['region_length'] - eb['length']} bytes, first "
                     f"{eb['header_bytes_from_template']} bytes from the template")
        if not eb["init_patched"]:
            lines.append(f"WARNING: {eb['init_patched_reason']}")
    for off, old, new in plan.patches:
        lines.append(f"  {off:6d}  {old:3d} -> {new:3d}")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Write a copy of a Pool of Radiance save with "
                                             "another area's art and map patched in (playable: false).")
    ap.add_argument("--install", required=True, help="retail install folder (read only)")
    ap.add_argument("--out", required=True, help="output save file (SAVGAM?.DAT); outside the install")
    ap.add_argument("--area", required=True, type=int, help="area 1..8")
    ap.add_argument("--block", required=True, type=int, help="GEO block id g in GEO{area}.DAX")
    ap.add_argument("--sets", default="auto", help="auto, or S1,S2,S3 WALLDEF block ids (127/255 = empty)")
    ap.add_argument("--pos", default=None, help="X,Y,F (F: 0 N, 2 E, 4 S, 6 W); default first open cell")
    ap.add_argument("--ecl-body", default=None, metavar="AREA/BLOCK",
                    help="replace the save's embedded ECL script body (5119..12797) with the decoded "
                         "ECL{AREA}.DAX block BLOCK, e.g. 2/20; default: the template's body")
    ap.add_argument("--template", default=DEFAULT_TEMPLATE, choices=sorted(TEMPLATES),
                    help="which retail save is the template: A = SAVGAMA.DAT, J = SAVGAMJ.DAT")
    ap.add_argument("--force", action="store_true", help="replace an existing output or sidecar")
    ap.add_argument("--allow-other-name", action="store_true", help="allow an out name not SAVGAM?.DAT")
    ap.add_argument("--dry-run", action="store_true", help="print the patches; write nothing")
    args = ap.parse_args(argv)

    try:
        install = Path(args.install)
        plan = plan_save(install, area=args.area, block=args.block, sets=args.sets,
                         pos=args.pos, template=args.template, ecl_body=args.ecl_body)
        out = check_out(install, Path(args.out), force=args.force,
                        allow_other_name=args.allow_other_name)
    except SaveRefused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return EXIT_REFUSED

    print(_format_plan(plan))
    if args.dry_run:
        print("dry run: nothing written")
        return EXIT_OK

    try:
        out.write_bytes(plan.out_bytes)
        doc = sidecar_doc(plan, out.name)
        sidecar_path(out).write_bytes(
            (json.dumps(doc, indent=2, sort_keys=True) + "\n").encode("utf-8"))
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_ERROR
    print(f"wrote {out} ({len(plan.out_bytes)} bytes) and {sidecar_path(out).name}")
    print(describe_overlay_hint())
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
