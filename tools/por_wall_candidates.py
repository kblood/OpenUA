#!/usr/bin/env python3
"""Pool of Radiance WALLDEF tile-index candidate previews (slice 6).

Status: HYPOTHESIS-UNVERIFIED. This tool applies ONE documented CoK rule to PoR
data and draws what that rule would show. It does NOT bind any PoR wall slot,
does NOT produce OpenUA or FRUA art, and does NOT claim a playable module.
Read-only on the install; writes only to an explicit output folder.

Rule under test (CoK, docs/engine/research/firstperson-wall-walk-cok.md 3.1
and 6.1; the only pairing rule used here):
  * a WALLDEF block B with k records pairs with 8X8D blocks B*10+1 .. B*10+k
    (k > 1); a WALLDEF block with k == 1 pairs with 8X8D block B;
  * each record is 780 bytes = 5 rows (facets) x 156 columns, row-major.

Index rule under test (the only one that needs no unknown input):
  * each WALLDEF byte is read directly as an item index into the paired 8X8D
    block. CoK's Put8x8Symbol subtracts symbol_set_fix[set] after a .Offset
    relocation, but the set is chosen by the ECL LOAD_PIECES call and is not
    known for PoR here, so NO subtraction is applied and no set is assumed.
  * an index >= the paired block's decoded item count is OUT OF RANGE. It is
    counted and drawn as a magenta placeholder; it is never used to index.

Provenance:
  * candidate source is ``ecl-occurrence`` when a supplied LOAD_PIECES census
    (tools/por_loadpieces_census.py output, JSON) names this WALLDEF block in a
    set of an ECLn.DAX occurrence. The ECLn <-> area n match is an ASSUMPTION
    and is labelled as such. Both CoK branches are listed, not one chosen.
  * otherwise ``walldef-block-only``: no ECL link is known.
  * a candidate whose 8X8D block is missing, ambiguous or unsupported gets no
    preview, and its error code is recorded. No alternate pairing is tried.

Usage
  python3 tools/por_wall_candidates.py --install "G:/Games/Pool of Radiance/POOLRAD" \\
      -o data/work/por-wall-candidates/retail \\
      --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_wall_candidates.json          schema openua.por-wall-candidates, playable: false
  por_wall_candidates_report.md     human-readable candidate table and limits
  candidates/<id>.png               one contact sheet per previewable candidate

Files in OUT that the manifest does not list are never deleted.

Exit codes: 0 every candidate previewed and no archive/block diagnostic;
1 output written but at least one archive/block diagnostic or a candidate has
no preview (its error code is in the manifest); 2 named refusal (bad install,
refused output location, bad argument, bad census file, source changed).
Out-of-range references are findings and do not change the exit code.

The source is opened "rb" and never written. Stdlib only, plus the helpers in
tools/por_map.py, tools/por_walls.py, tools/por_8x8d.py and tools/por_convert.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from collections import Counter
from pathlib import Path
from typing import Optional

from por_8x8d import (EGA_PALETTE, INDEX_BYTES_PER_TILE, TILE_H, TILE_W,
                      _png_chunk, check_block, decode_tiles)
from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError, parse_dax, rle_decode
from por_walls import (WALLDEF_COLS, WALLDEF_RECORD, WALLDEF_ROWS,
                       resolve_archive)

SCHEMA = "openua.por-wall-candidates"
SCHEMA_VERSION = 1
STATUS = "hypothesis-unverified"
TOOL = "tools/por_wall_candidates.py"
RULE_ID = "cok-walldef-8x8d-pairing + raw-walldef-index"
LOADPIECES_SCHEMA = "openua.por-loadpieces-census"

AREAS = tuple(range(1, 9))
DEFAULT_AREAS = AREAS
SELECT_ALL = "all"
SELECT_ECL = "ecl-linked"
SELECT_MODES = (SELECT_ALL, SELECT_ECL)
DOCUMENTED_RECORDS = (1, 2, 3)     # CoK LoadWalldef: k in {1,2,3}

PREVIEW_SCALE = 2
PREVIEW_GAP = 1
PREVIEW_BG = (0x40, 0x40, 0x40)
OUT_OF_RANGE_RGB = (0xFF, 0x00, 0xFF)

# Descriptive only: CoK id bands (set 0..3 fixed ranges). Counts are reported so
# the raw-index rule can be judged, but no band is used to choose a tile.
ID_BANDS = (
    ("zero-0x00", 0x00, 0x00),
    ("band-0x01-0x2D", 0x01, 0x2D),
    ("band-0x2E-0x73", 0x2E, 0x73),
    ("band-0x74-0xB9", 0x74, 0xB9),
    ("band-0xBA-0xFF", 0xBA, 0xFF),
)

# Stable error codes for a candidate that cannot be previewed.
E_8X8D_ARCHIVE_ABSENT = "8x8d-archive-absent"
E_8X8D_ARCHIVE_UNAVAILABLE = "8x8d-archive-unavailable"
E_8X8D_BLOCK_MISSING = "8x8d-block-missing"
E_8X8D_BLOCK_AMBIGUOUS = "8x8d-block-ambiguous"
E_8X8D_BLOCK_RLE = "8x8d-block-rle-error"
E_8X8D_BLOCK_UNSUPPORTED = "8x8d-block-unsupported"

ECL_LABEL_RE = re.compile(r"load-walldef-block-(\d+)")
ECL_NAME_RE = re.compile(r"ECL(\d+)\.DAX")
BRANCHES = (("sets_if_normal_three_set", "normal-three-set"),
            ("sets_if_two_set", "two-set"))

RULE_BASIS = {
    "pairing": ("CoK LoadWalldef: WALLDEF block B with k>1 records pairs with 8X8D "
                "B*10+1..B*10+k; k==1 pairs with 8X8D B "
                "(docs/engine/research/firstperson-wall-walk-cok.md 3.1, 6.1)."),
    "index": ("Hypothesis: each WALLDEF byte is a raw item index into the paired 8X8D "
              "block. The CoK set relocation (Put8x8Symbol: index = id - "
              "symbol_set_fix[set]) is NOT applied: the set is chosen by the ECL "
              "LOAD_PIECES call and is not established for PoR."),
    "documented-record-range": "k in {1,2,3} (CoK LoadWalldef validation); k outside is reported",
}
NOT_CLAIMED = [
    "no PoR wall slot is bound to any 8X8D tile or OpenUA texture group",
    "no set (1..3) is assumed for any WALLDEF block; the CoK relocation is not applied",
    "a raw index that is in range does not show the intended tile",
    "an out-of-range index is a finding about the rule, not a decode failure",
    "an ECL link is a census hypothesis; the ECLn <-> area n match is assumed",
    "no visual equivalence with the DOS game and no playable module",
    "no alternate pairing is tried when the documented one has no 8X8D block",
]
NEXT_EVIDENCE = [
    "a decoded PoR LOAD_PIECES operand table that fixes the set for each WALLDEF block",
    "a PoR screen (or DOS-run capture) showing which tile a known WALLDEF cell draws",
    "a verified PoR 8X8D item order, so an index can be matched to a screen tile",
    "the set-relocation outcome (raw vs symbol_set_fix) checked on that screen",
]


class CandidateError(PorMapError):
    """A named error for one archive or block; the run continues."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# Pure helpers
# --------------------------------------------------------------------------

def paired_8x8d_ids(block_id: int, k: int) -> list[int]:
    """CoK pairing hypothesis. k records -> B*10+1..B*10+k (k>1), B (k==1)."""
    if k < 1:
        return []
    if k == 1:
        return [block_id]
    return [block_id * 10 + r + 1 for r in range(k)]


def split_records(raw: bytes) -> list[list[list[int]]]:
    """Split a WALLDEF block into records; each record is 5 rows of 156 values."""
    out = []
    for i in range(len(raw) // WALLDEF_RECORD):
        seg = raw[i * WALLDEF_RECORD:(i + 1) * WALLDEF_RECORD]
        rows = [list(seg[r * WALLDEF_COLS:(r + 1) * WALLDEF_COLS])
                for r in range(WALLDEF_ROWS)]
        out.append(rows)
    return out


def value_stats(grid: list[list[int]], count: int) -> dict:
    """Validate every requested index against the paired item count. Never
    indexes a tile with an out-of-range value."""
    in_range = out_range = 0
    oor: Counter = Counter()
    bands: Counter = Counter()
    rows = []
    for r, row in enumerate(grid):
        r_in = sum(1 for v in row if v < count)
        r_out = len(row) - r_in
        in_range += r_in
        out_range += r_out
        for v in row:
            if v >= count:
                oor[v] += 1
            for label, lo, hi in ID_BANDS:
                if lo <= v <= hi:
                    bands[label] += 1
        rows.append({"facet": r, "min": min(row), "max": max(row),
                     "in_range": r_in, "out_of_range": r_out})
    return {"requested": in_range + out_range, "in_range": in_range,
            "out_of_range": out_range,
            "out_of_range_values": {str(v): oor[v] for v in sorted(oor)},
            "documented_id_bands": {label: bands.get(label, 0)
                                    for label, _lo, _hi in ID_BANDS},
            "rows": rows}


def _fill(canvas: bytearray, width: int, x: int, y: int, w: int, h: int,
          rgb: tuple[int, int, int]) -> None:
    px = bytes(rgb)
    for dy in range(h):
        row = ((y + dy) * width + x) * 3
        for dx in range(w):
            p = row + dx * 3
            canvas[p:p + 3] = px


def render_candidate(indices: bytes, count: int, grid: list[list[int]]) -> bytes:
    """Contact sheet: 5 facet rows x 156 columns of 8x8 tiles. An out-of-range
    cell is a magenta placeholder. Colours use the EGA palette, an assumption
    shared with por_8x8d (not verified for PoR)."""
    cell = TILE_W * PREVIEW_SCALE + PREVIEW_GAP
    width = WALLDEF_COLS * cell + PREVIEW_GAP
    height = WALLDEF_ROWS * cell + PREVIEW_GAP
    canvas = bytearray(bytes(PREVIEW_BG) * (width * height))
    for r in range(WALLDEF_ROWS):
        for c in range(WALLDEF_COLS):
            v = grid[r][c]
            ox = PREVIEW_GAP + c * cell
            oy = PREVIEW_GAP + r * cell
            if v < count:
                base = v * INDEX_BYTES_PER_TILE
                for y in range(TILE_H):
                    for x in range(TILE_W):
                        rgb = EGA_PALETTE[indices[base + y * TILE_W + x] & 0x0F]
                        _fill(canvas, width, ox + x * PREVIEW_SCALE,
                              oy + y * PREVIEW_SCALE, PREVIEW_SCALE, PREVIEW_SCALE, rgb)
            else:
                _fill(canvas, width, ox, oy, TILE_W * PREVIEW_SCALE,
                      TILE_H * PREVIEW_SCALE, OUT_OF_RANGE_RGB)
    scan = b"".join(b"\x00" + bytes(canvas[y * width * 3:(y + 1) * width * 3])
                    for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr)
            + _png_chunk(b"IDAT", zlib.compress(scan, 9))
            + _png_chunk(b"IEND", b""))


def load_links(census: dict) -> dict[tuple[int, int], list[dict]]:
    """(area, WALLDEF block) -> ECL LOAD_PIECES occurrences that name it.
    The census is a hypothesis record; set and branch are kept as recorded."""
    links: dict[tuple[int, int], list[dict]] = {}
    for occ in census.get("load_pieces", []):
        m = ECL_NAME_RE.fullmatch(str(occ.get("archive", "")))
        if not m:
            continue
        area = int(m.group(1))
        hyp = occ.get("hypothesis") or {}
        for key, branch in BRANCHES:
            for set_s, label in sorted((hyp.get(key) or {}).items()):
                lm = ECL_LABEL_RE.fullmatch(str(label))
                if not lm:
                    continue
                links.setdefault((area, int(lm.group(1))), []).append({
                    "ecl_archive": occ.get("archive"),
                    "toc_index": occ.get("toc_index"),
                    "ecl_block_id": occ.get("block_id"),
                    "framing": occ.get("framing"),
                    "instruction_offset": occ.get("instruction_offset"),
                    "set": int(set_s),
                    "branch": branch,
                    "status": "hypothesis-unverified-for-por",
                })
    return links


# --------------------------------------------------------------------------
# Reading archives (read-only, source hashes recorded)
# --------------------------------------------------------------------------

def _read_walldef(data: bytes, file_name: str, area: int, diags: list) -> dict:
    entries, base = parse_dax(data)
    blocks = []
    for e in entries:
        start = base + e.data_offset
        rec = {"toc_index": e.index, "block_id": e.block_id}
        try:
            raw = rle_decode(data[start:start + e.comp_size], e.raw_size)
            if not raw or len(raw) % WALLDEF_RECORD:
                raise CandidateError("WALLDEF block %d is %d bytes, not a positive "
                                     "multiple of %d" % (e.block_id, len(raw), WALLDEF_RECORD))
        except PorMapError as exc:
            rec["status"] = "error"
            rec["message"] = str(exc)
            diags.append({"code": "walldef-block-error", "area": area,
                          "file": file_name, "toc_index": e.index,
                          "block_id": e.block_id, "message": str(exc)})
            blocks.append(rec)
            continue
        rec["status"] = "ok"
        rec["raw"] = raw
        rec["records"] = split_records(raw)
        blocks.append(rec)
    return {"blocks": blocks}


def _read_8x8d(data: bytes, file_name: str, area: int, diags: list) -> dict:
    entries, base = parse_dax(data)
    by_id: dict[int, list[dict]] = {}
    for e in entries:
        start = base + e.data_offset
        rec = {"toc_index": e.index, "block_id": e.block_id}
        try:
            raw = rle_decode(data[start:start + e.comp_size], e.raw_size)
        except PorMapError as exc:
            rec.update({"status": "error", "reasons": ["rle-decode-failed"],
                        "message": str(exc)})
            by_id.setdefault(e.block_id, []).append(rec)
            diags.append({"code": "8x8d-block-error", "area": area, "file": file_name,
                          "toc_index": e.index, "block_id": e.block_id, "message": str(exc)})
            continue
        hdr, reasons = check_block(raw)
        if reasons:
            rec.update({"status": "unsupported", "reasons": reasons})
        else:
            count = hdr["item_count"]
            rec.update({"status": "ok", "reasons": [], "item_count": count,
                        "indices": decode_tiles(raw, count)})
        by_id.setdefault(e.block_id, []).append(rec)
    return {"by_id": by_id, "toc_entries": len(entries)}


def _family(install: Path, family: str, area: int, reads: list, diags: list,
            parse) -> tuple[str, Optional[dict], Optional[str]]:
    """Return (state, parsed, file name). state is absent | unavailable | ok."""
    try:
        path = resolve_archive(install, family, area)
    except PorMapError as exc:
        diags.append({"code": "archive-ambiguous", "area": area, "family": family,
                      "message": str(exc)})
        return "unavailable", None, None
    if path is None:
        return "absent", None, None
    data = path.read_bytes()
    reads.append({"area": area, "family": family, "file": path.name,
                  "path": path, "sha256": _sha(data), "bytes": len(data)})
    try:
        parsed = parse(data, path.name, area, diags)
    except PorMapError as exc:
        diags.append({"code": "archive-container-error", "area": area,
                      "family": family, "file": path.name, "message": str(exc)})
        return "unavailable", None, path.name
    return "ok", parsed, path.name


# --------------------------------------------------------------------------
# Candidate generation
# --------------------------------------------------------------------------

def _source_for(area: int, block_id: int, links: Optional[dict]) -> dict:
    occ = (links or {}).get((area, block_id), [])
    if occ:
        def _ord(v):
            return v if isinstance(v, int) else -1
        return {"kind": "ecl-occurrence",
                "evidence": ("census hypothesis for LOAD_PIECES; set and branch "
                             "unverified; ECLn <-> area n match assumed"),
                "occurrences": sorted(occ, key=lambda o: (
                    str(o["ecl_archive"]), _ord(o["toc_index"]),
                    _ord(o["instruction_offset"]), o["set"], o["branch"]))}
    if links is None:
        return {"kind": "walldef-block-only", "evidence": "no LOAD_PIECES census supplied"}
    return {"kind": "walldef-block-only",
            "evidence": "no LOAD_PIECES occurrence in the supplied census names this block"}


def _pair_status(eight: Optional[dict], state: str, pid: int):
    """Resolve the documented 8X8D id to one passing block, or an error code."""
    if state == "absent":
        return E_8X8D_ARCHIVE_ABSENT, None
    if state == "unavailable" or eight is None:
        return E_8X8D_ARCHIVE_UNAVAILABLE, None
    found = eight["by_id"].get(pid, [])
    if not found:
        return E_8X8D_BLOCK_MISSING, None
    if len(found) > 1:
        return E_8X8D_BLOCK_AMBIGUOUS, None
    e = found[0]
    if e["status"] == "error":
        return E_8X8D_BLOCK_RLE, e
    if e["status"] == "unsupported":
        return E_8X8D_BLOCK_UNSUPPORTED, e
    return None, e


def build_candidates(area: int, wd_state: str, wd: Optional[dict],
                     x8_state: str, x8: Optional[dict], file_wd: Optional[str],
                     file_x8: Optional[str], links: Optional[dict],
                     select: str, diags: list) -> list[dict]:
    if wd is None:
        return []
    cands = []
    for blk in wd["blocks"]:
        if blk["status"] != "ok":
            continue
        k = len(blk["records"])
        if k not in DOCUMENTED_RECORDS:
            diags.append({"code": "record-count-outside-documented-range", "area": area,
                          "file": file_wd, "toc_index": blk["toc_index"],
                          "block_id": blk["block_id"], "records": k,
                          "message": "WALLDEF block has %d records; CoK documents 1..3" % k})
        pids = paired_8x8d_ids(blk["block_id"], k)
        for r, grid in enumerate(blk["records"]):
            source = _source_for(area, blk["block_id"], links)
            if select == SELECT_ECL and source["kind"] != "ecl-occurrence":
                continue
            pid = pids[r]
            cid = "a%d-t%02d-b%03d-r%d" % (area, blk["toc_index"], blk["block_id"], r)
            err, e = _pair_status(x8, x8_state, pid)
            cand = {
                "id": cid,
                "area": area,
                "walldef": {"file": file_wd, "toc_index": blk["toc_index"],
                            "block_id": blk["block_id"], "records_in_block": k,
                            "record": r},
                "source": source,
                "paired_8x8d": {"rule": "B*10+r+1 if k>1 else B",
                                "block_id": pid, "file": file_x8,
                                "status": err or "ok",
                                "toc_index": e["toc_index"] if e else None,
                                "item_count": e.get("item_count") if e and e["status"] == "ok" else None,
                                "shared_with": []},
                "status": "no-preview",
                "error": err,
                "preview_file": None,
            }
            if err is None:
                count = e["item_count"]
                stats = value_stats(grid, count)
                cand["tile_validation"] = stats
                cand["status"] = ("preview-written-with-out-of-range"
                                  if stats["out_of_range"] else "preview-written")
                cand["_render"] = (e["indices"], count, grid)
            else:
                cand["tile_validation"] = None
            cands.append(cand)
    # shared 8X8D references within one area
    by_key: dict[tuple[int, int], list[str]] = {}
    for c in cands:
        by_key.setdefault((c["area"], c["paired_8x8d"]["block_id"]), []).append(c["id"])
    for c in cands:
        others = [i for i in by_key[(c["area"], c["paired_8x8d"]["block_id"])] if i != c["id"]]
        c["paired_8x8d"]["shared_with"] = sorted(others)
    return cands


# --------------------------------------------------------------------------
# Whole run
# --------------------------------------------------------------------------

def run(install: Path, out: Path, areas: tuple[int, ...],
        loadpieces: Optional[Path], select: str) -> dict:
    if not install.is_dir():
        raise PorSourceError("install folder not found")
    if select not in SELECT_MODES:
        raise CandidateError("unknown --select mode")
    out = validate_output_dir(install, out)

    census_prov = None
    links: Optional[dict] = None
    if loadpieces is not None:
        if not loadpieces.is_file():
            raise CandidateError("LOAD_PIECES census file not found")
        raw_census = loadpieces.read_bytes()
        try:
            census = json.loads(raw_census.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CandidateError("LOAD_PIECES census is not readable JSON: %s" % exc)
        if census.get("schema") != LOADPIECES_SCHEMA:
            raise CandidateError("LOAD_PIECES census has an unexpected schema")
        links = load_links(census)
        census_prov = {"file": loadpieces.name, "sha256": _sha(raw_census),
                       "schema": LOADPIECES_SCHEMA}

    reads: list[dict] = []
    diags: list[dict] = []
    absent: list[dict] = []
    candidates: list[dict] = []
    archives: list[dict] = []
    for n in areas:
        wd_state, wd, file_wd = _family(install, "WALLDEF", n, reads, diags, _read_walldef)
        x8_state, x8, file_x8 = _family(install, "8X8D", n, reads, diags, _read_8x8d)
        for fam, st, name in (("WALLDEF", wd_state, file_wd), ("8X8D", x8_state, file_x8)):
            if st == "absent":
                absent.append({"area": n, "family": fam, "file": "%s%d.DAX" % (fam, n)})
        archives.append({"area": n, "walldef": wd_state, "8x8d": x8_state})
        candidates.extend(build_candidates(n, wd_state, wd, x8_state, x8, file_wd,
                                           file_x8, links, select, diags))

    # The source must be byte-identical after the whole read.
    for rd in reads:
        if _sha(rd["path"].read_bytes()) != rd["sha256"]:
            raise PorSourceError("%s changed while it was being read" % rd["file"])

    return {"out": out, "candidates": candidates, "diagnostics": diags,
            "absent": absent, "reads": reads, "archives": archives,
            "census": census_prov, "areas": areas, "select": select}


def build_manifest(result: dict) -> dict:
    cands = result["candidates"]
    public = []
    for c in cands:
        d = {k: v for k, v in c.items() if not k.startswith("_")}
        d["preview_file"] = ("candidates/%s.png" % c["id"]) if "_render" in c else None
        public.append(d)
    counts = Counter(c["status"] for c in cands)
    err_codes = Counter(c["error"] for c in cands if c["error"])
    requested = sum(c["tile_validation"]["requested"] for c in cands if c["tile_validation"])
    oor = sum(c["tile_validation"]["out_of_range"] for c in cands if c["tile_validation"])
    provenance = [{"area": r["area"], "family": r["family"], "file": r["file"],
                   "sha256": r["sha256"], "bytes": r["bytes"]}
                  for r in result["reads"]]
    return {
        "schema": SCHEMA, "version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "tool": TOOL, "rule": RULE_ID,
        "rule_basis": RULE_BASIS,
        "areas": list(result["areas"]), "select": result["select"],
        "loadpieces_census": result["census"],
        "provenance": provenance,
        "absent": result["absent"],
        "archives": result["archives"],
        "summary": {
            "candidates": len(cands),
            "preview_written": counts.get("preview-written", 0),
            "preview_written_with_out_of_range": counts.get("preview-written-with-out-of-range", 0),
            "no_preview": counts.get("no-preview", 0),
            "error_codes": {k: err_codes[k] for k in sorted(err_codes)},
            "requested_indices": requested,
            "out_of_range_indices": oor,
            "ecl_linked": sum(1 for c in cands if c["source"]["kind"] == "ecl-occurrence"),
        },
        "diagnostics": result["diagnostics"],
        "not_claimed": NOT_CLAIMED,
        "next_evidence_needed": NEXT_EVIDENCE,
        "candidates": public,
    }


def render_report(man: dict) -> str:
    s = man["summary"]
    lines = [
        "# Pool of Radiance WALLDEF candidate previews (slice 6)", "",
        "**HYPOTHESIS-UNVERIFIED. `playable: false`.** These previews apply the CoK "
        "pairing rule and a raw-index reading. Nothing here binds a PoR wall slot.", "",
        "## Rule under test", "",
        "- Pairing: " + RULE_BASIS["pairing"],
        "- Index: " + RULE_BASIS["index"], "",
        "## Summary", "",
        "| Item | Value |", "| --- | --- |",
        "| candidates | %d |" % s["candidates"],
        "| preview written | %d |" % s["preview_written"],
        "| preview with out-of-range cells | %d |" % s["preview_written_with_out_of_range"],
        "| no preview | %d |" % s["no_preview"],
        "| ECL-linked candidates | %d |" % s["ecl_linked"],
        "| indices requested | %d |" % s["requested_indices"],
        "| indices out of range | %d |" % s["out_of_range_indices"], "",
    ]
    if s["error_codes"]:
        lines += ["Error codes: " + ", ".join("`%s` x%d" % (k, v)
                                              for k, v in s["error_codes"].items()), ""]
    lines += ["## Candidates", "",
              "| Candidate | Area | WALLDEF blk/rec | Source | 8X8D blk (status) | "
              "In range | Out of range | Status | Shared with |",
              "| --- | --: | --- | --- | --- | --: | --: | --- | --- |"]
    for c in man["candidates"]:
        p = c["paired_8x8d"]
        tv = c["tile_validation"]
        lines.append("| %s | %d | %d / %d | %s | %s (%s) | %s | %s | %s | %s |" % (
            c["id"], c["area"], c["walldef"]["block_id"], c["walldef"]["record"],
            c["source"]["kind"], p["block_id"], p["status"],
            tv["in_range"] if tv else "-", tv["out_of_range"] if tv else "-",
            c["status"], ", ".join(p["shared_with"]) or "-"))
    if man["diagnostics"]:
        lines += ["", "## Diagnostics", ""]
        for d in man["diagnostics"]:
            lines.append("- `%s` area %s %s: %s" % (d["code"], d.get("area"),
                                                   d.get("file", d.get("family", "")),
                                                   d["message"]))
    lines += ["", "## Not claimed", ""] + ["- " + x for x in man["not_claimed"]]
    lines += ["", "## Next evidence needed", ""] + ["- " + x for x in man["next_evidence_needed"]]
    lines.append("")
    return "\n".join(lines)


def write_outputs(result: dict) -> tuple[Path, Path, int]:
    out = result["out"]
    out.mkdir(parents=True, exist_ok=True)
    man = build_manifest(result)
    written = 0
    cand_dir = out / "candidates"
    for c in result["candidates"]:
        if "_render" not in c:
            continue
        indices, count, grid = c["_render"]
        cand_dir.mkdir(parents=True, exist_ok=True)
        name = "candidates/%s.png" % c["id"]
        (out / name).write_bytes(render_candidate(indices, count, grid))
        written += 1
    mpath = out / "por_wall_candidates.json"
    rpath = out / "por_wall_candidates_report.md"
    mpath.write_text(json.dumps(man, indent=2, sort_keys=True) + "\n",
                     encoding="utf-8", newline="\n")
    rpath.write_text(render_report(man), encoding="utf-8", newline="\n")
    return mpath, rpath, written


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance WALLDEF candidate previews under the CoK "
                    "pairing hypothesis (slice 6). Unverified; playable: false.")
    ap.add_argument("--install", type=Path, required=True,
                    help="explicit PoR DOS folder (or its POOLRAD subfolder); read-only")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the source; under data/ in the repo)")
    ap.add_argument("--area", type=int, choices=AREAS, action="append",
                    help="limit to one area (repeatable); default all 1..8")
    ap.add_argument("--loadpieces", type=Path, default=None,
                    help="optional por_loadpieces.json census for ECL occurrence links")
    ap.add_argument("--select", choices=SELECT_MODES, default=SELECT_ALL,
                    help="'all' (default) or 'ecl-linked' (only ECL-linked candidates)")
    args = ap.parse_args(argv)
    areas = tuple(sorted(set(args.area))) if args.area else DEFAULT_AREAS
    try:
        result = run(args.install, args.out, areas, args.loadpieces, args.select)
    except (PorMapError, PorSourceError) as exc:
        print("por_wall_candidates: error: %s" % exc, file=sys.stderr)
        return 2
    mpath, rpath, written = write_outputs(result)
    man = build_manifest(result)
    s = man["summary"]
    print("por_wall_candidates: wrote %s and %s" % (mpath.name, rpath.name))
    print("por_wall_candidates: %d candidates: %d preview, %d with out-of-range cells, "
          "%d no-preview; %d previews written; HYPOTHESIS-UNVERIFIED, playable: false"
          % (s["candidates"], s["preview_written"], s["preview_written_with_out_of_range"],
             s["no_preview"], written))
    for d in man["diagnostics"]:
        print("por_wall_candidates: diagnostic %s: %s" % (d["code"], d["message"]),
              file=sys.stderr)
    return 1 if (man["diagnostics"] or s["no_preview"]) else 0


if __name__ == "__main__":
    sys.exit(main())
