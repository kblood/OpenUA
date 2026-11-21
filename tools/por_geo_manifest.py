#!/usr/bin/env python3
"""Pool of Radiance: enumerate every GEO TOC block into a manifest and plan.

Status: ENUMERATION AND PLAN ONLY. ``playable: false``. This tool writes no
``.DSN`` folder and no ``GEO*.DAT``. It does not run OpenUA.

Why it exists: ``por_pipeline.py`` decodes every GEO block, but it emits a map
design only for entries named in a hand-written plan. This tool answers a
narrower question: can the install alone enumerate the blocks, deterministically,
with no per-area input? It can enumerate and decode them. It cannot name an
entry point, a facing or an area number from the install, so it records those
fields as unresolved and writes no batch.

What one run does (read-only on the install)
  1. FINGERPRINT. Resolve GEO1..GEO8.DAX (GOG layout: install or POOLRAD), hash
     each. The hashes are taken again at the end; a change is a refusal (exit 2).
  2. ENUMERATE. For each archive, parse the TOC with ``por_map.parse_dax`` (which
     enforces the container rules: contiguous chain, EOF closure). A TOC block
     is then decoded with ``por_map.rle_decode`` and checked with
     ``por_map.decode_gen1_geo``. Every TOC row is kept: a refused block is
     recorded with its reason and the run goes on.
  3. PROFILE. For each decoded block, walk the control-byte stream and record the
     largest literal control, the smallest repeat control and the count of the
     controls ``0x7E``, ``0x7F`` and ``0x80``. This is descriptive only; it is
     compared with the writer envelope in ``docs/dax-format.md`` section 2a.
  4. PLAN. One row per decoded block, keyed ``geoN-iNN-bNNN``. Its entry point is
     ``unresolved``. ``--test-entry X,Y,FACING`` marks every row ``test-only``
     with that one position. The area is always null. Nothing is inferred.
  5. MANIFEST. Write ``por_geo_manifest.json`` and ``por_geo_manifest_report.md``.
     Hashes, counts and statuses only: no absolute paths, no timestamps, sorted
     keys, so two runs over the same install are byte-identical.

Usage
  python3 tools/por_geo_manifest.py --install "G:/Games/Pool of Radiance" \
      -o data/work/por-geo-manifest/retail [--geo 1 --geo 2] [--test-entry 13,8,east]

Output folder: must be outside the install and, inside this repository, under
``data/`` (git-ignored). Stdlib plus the repo's own tools only.

Exit codes
  0  every archive parsed and every TOC block decoded (install unchanged)
  1  the run completed, but an archive or a block was refused (manifest written)
  2  refusal: missing or ambiguous archive, bad argument, refused output location,
     or the install changed during the run (no manifest written)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

import por_map as pm
from por_convert import PorSourceError, validate_output_dir

SCHEMA = "openua.por-geo-manifest"
SCHEMA_VERSION = 0
STATUS = "enumeration-and-plan-only"
GEO_NUMBERS = tuple(range(1, 9))
ENTRY_UNRESOLVED = "unresolved"
ENTRY_TEST = "test-only"
PROBED_CONTROLS = (0x7E, 0x7F, 0x80)

UNSUPPORTED = [
    "No DSN batch: an entry point, facing and area are needed per design and none is recovered from the install.",
    "No block-to-area mapping: which TOC block the retail engine loads for which area is not established.",
    "Entry points are unresolved, or test-only when --test-entry is given. Test-only is not evidence.",
    "No wall art binding (see docs/por-walls and docs/por-converter.md).",
    "No events, text, monsters, items, shops or campaign logic.",
    "No runtime check: nothing here boots OpenUA or walks any block.",
]


class PorGeoManifestError(Exception):
    """A named refusal. The CLI prints it and exits with 2."""


# --------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------

def resolve_archives(install: Path, geos: tuple[int, ...]) -> dict[int, Path]:
    """Find each GEO<n>.DAX once. A missing or ambiguous archive is a refusal."""
    out = {}
    for n in geos:
        try:
            out[n] = pm.resolve_geo(install, n)
        except pm.PorMapError as exc:
            raise PorGeoManifestError(str(exc))
    return out


def parse_test_entry(text: str) -> tuple[int, int, int]:
    """``X,Y,FACING`` with X, Y in 0..15 and FACING one of the DSN facings."""
    parts = [p.strip() for p in text.split(",")]
    if len(parts) != 3:
        raise PorGeoManifestError("--test-entry expects X,Y,FACING, got %r" % text)
    try:
        x, y = int(parts[0], 0), int(parts[1], 0)
    except ValueError as exc:
        raise PorGeoManifestError("--test-entry X and Y must be integers") from exc
    for v in (x, y):
        if not 0 <= v < pm.GRID_W:
            raise PorGeoManifestError("--test-entry coordinate %d out of range 0..%d"
                                      % (v, pm.GRID_W - 1))
    facing = parts[2].lower()
    if facing not in pm.FACINGS:
        raise PorGeoManifestError("--test-entry facing must be one of %s"
                                  % ", ".join(sorted(pm.FACINGS)))
    return x, y, pm.FACINGS[facing]


# --------------------------------------------------------------------------
# Enumeration
# --------------------------------------------------------------------------

def control_profile(comp: bytes) -> dict:
    """Walk the signed-byte control stream of a block that already decoded.

    Descriptive only. Records the controls seen; it does not judge them.
    """
    max_literal = None
    min_repeat = None
    probed = Counter()
    i, n = 0, len(comp)
    while i < n:
        c = comp[i]
        i += 1
        if c in PROBED_CONTROLS:
            probed[c] += 1
        if c < 0x80:
            max_literal = c if max_literal is None else max(max_literal, c)
            i += c + 1
        else:
            min_repeat = c if min_repeat is None else min(min_repeat, c)
            i += 1
    return {
        "max_literal_control": max_literal,
        "min_repeat_control": min_repeat,
        "probed_controls": {"0x%02x" % c: probed.get(c, 0) for c in PROBED_CONTROLS},
    }


def _wall_cell_count(cells: list[dict]) -> int:
    """Cells with at least one non-zero wall slot on any edge (descriptive)."""
    return sum(1 for c in cells
               if any(slot for slot, _door in c["edges"].values()))


def enumerate_archive(geo: int, data: bytes, sha256: str) -> dict:
    """Return one archive record with a row per TOC entry. Never raises on bad
    block contents; an archive whose container does not parse is recorded as
    refused with its reason."""
    name = "GEO%d.DAX" % geo
    head = {"geo": geo, "file": name, "sha256": sha256, "bytes": len(data)}
    try:
        entries, base = pm.parse_dax(data)
    except pm.PorMapError as exc:
        return dict(head, status="refused", reason=str(exc), toc_entries=0, blocks=[])
    id_counts = Counter(e.block_id for e in entries)
    blocks = []
    for te in entries:
        row = {
            "key": "geo%d-i%02d-b%03d" % (geo, te.index, te.block_id),
            "geo": geo,
            "index": te.index,
            "block_id": te.block_id,
            "data_offset": te.data_offset,
            "raw_size": te.raw_size,
            "comp_size": te.comp_size,
            "duplicate_block_id": id_counts[te.block_id] > 1,
        }
        start = base + te.data_offset
        comp = data[start:start + te.comp_size]
        try:
            raw = pm.rle_decode(comp, te.raw_size)
            cells = pm.decode_gen1_geo(raw)
        except pm.PorMapError as exc:
            row["status"] = "refused"
            row["reason"] = str(exc)
        else:
            row["status"] = "decoded"
            row["decoded_sha256"] = hashlib.sha256(raw).hexdigest()
            row["cells_with_walls"] = _wall_cell_count(cells)
            row["control"] = control_profile(comp)
        blocks.append(row)
    return dict(head, status="ok", reason=None, toc_entries=len(entries), blocks=blocks)


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------

def build_plan(archives: list[dict], test_entry: Optional[tuple[int, int, int]]) -> dict:
    """One row per decoded block. Entry points are never inferred: they are
    ``unresolved``, or ``test-only`` when the caller passed --test-entry."""
    rows = []
    for arc in archives:
        for b in arc["blocks"]:
            if b["status"] != "decoded":
                continue
            if test_entry is None:
                entry = {"status": ENTRY_UNRESOLVED, "x": None, "y": None,
                         "facing": None, "basis": None}
                plan_status = "entry-unresolved"
            else:
                x, y, f = test_entry
                entry = {"status": ENTRY_TEST, "x": x, "y": y,
                         "facing": [k for k, v in pm.FACINGS.items() if v == f][0],
                         "basis": "--test-entry argument; not recovered from the install"}
                plan_status = "test-entry-only"
            rows.append({"key": b["key"], "geo": b["geo"], "index": b["index"],
                         "block_id": b["block_id"], "plan_status": plan_status,
                         "area": None, "entry": entry})
    return {
        "test_entry": None if test_entry is None else {
            "x": test_entry[0], "y": test_entry[1],
            "facing": [k for k, v in pm.FACINGS.items() if v == test_entry[2]][0]},
        "rows": rows,
    }


def summarize(archives: list[dict], plan: dict) -> dict:
    blocks = [b for a in archives for b in a["blocks"]]
    decoded = sum(1 for b in blocks if b["status"] == "decoded")
    id_archives: dict[int, set] = {}
    for a in archives:
        for b in a["blocks"]:
            id_archives.setdefault(b["block_id"], set()).add(a["geo"])
    return {
        "archives_total": len(archives),
        "archives_refused": sum(1 for a in archives if a["status"] != "ok"),
        "blocks_total": len(blocks),
        "blocks_decoded": decoded,
        "blocks_refused": len(blocks) - decoded,
        "blocks_duplicate_id_within_archive": sum(1 for b in blocks if b["duplicate_block_id"]),
        "block_ids_repeated_across_archives": sorted(
            i for i, geos in id_archives.items() if len(geos) > 1),
        "plan_rows": len(plan["rows"]),
        "entries_unresolved": sum(1 for r in plan["rows"] if r["entry"]["status"] == ENTRY_UNRESOLVED),
        "entries_test_only": sum(1 for r in plan["rows"] if r["entry"]["status"] == ENTRY_TEST),
        "dsn_emitted": 0,
    }


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def _hash_paths(paths: dict[int, Path]) -> dict[str, dict]:
    out = {}
    for n in sorted(paths):
        data = paths[n].read_bytes()
        out["GEO%d.DAX" % n] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    return out


def run(install: Path, out: Path, geos: tuple[int, ...],
        test_entry: Optional[tuple[int, int, int]]) -> tuple[dict, int]:
    if not install.is_dir():
        raise PorGeoManifestError("install folder not found")
    out = Path(out)
    validate_output_dir(install, out)
    poolrad = install / "POOLRAD"
    if poolrad.is_dir():
        validate_output_dir(poolrad, out)

    paths = resolve_archives(install, geos)
    before = _hash_paths(paths)
    archives = []
    for n in geos:
        data = paths[n].read_bytes()
        archives.append(enumerate_archive(n, data, before["GEO%d.DAX" % n]["sha256"]))
    if _hash_paths(paths) != before:
        raise PorGeoManifestError("install changed during the run; no manifest written")

    plan = build_plan(archives, test_entry)
    summary = summarize(archives, plan)
    manifest = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "scope": "all-geo" if tuple(geos) == GEO_NUMBERS else "partial",
        "install": {"members": before, "unchanged": True},
        "archives": [{k: v for k, v in a.items() if k != "blocks"} for a in archives],
        "blocks": [b for a in archives for b in a["blocks"]],
        "plan": plan,
        "dsn_batch": {"emitted": 0,
                      "reason": "entry points, facings and areas are not recoverable from the install"},
        "summary": summary,
        "unsupported": UNSUPPORTED,
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_geo_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_geo_manifest_report.md").write_text(
        render_report(manifest), encoding="utf-8")
    clean = summary["archives_refused"] == 0 and summary["blocks_refused"] == 0
    return manifest, 0 if clean else 1


def render_report(manifest: dict) -> str:
    s = manifest["summary"]
    lines = [
        "# Pool of Radiance GEO manifest",
        "",
        "**Status: enumeration and plan only. `playable: false`.** No `.DSN` was written.",
        "",
        "## Summary",
        "",
        "| Item | Count |",
        "| --- | ---: |",
        "| Archives (refused) | %d (%d) |" % (s["archives_total"], s["archives_refused"]),
        "| TOC blocks (decoded / refused) | %d (%d / %d) |"
        % (s["blocks_total"], s["blocks_decoded"], s["blocks_refused"]),
        "| Blocks with a repeated id in their archive | %d |" % s["blocks_duplicate_id_within_archive"],
        "| Plan rows | %d |" % s["plan_rows"],
        "| Entries unresolved / test-only | %d / %d |" % (s["entries_unresolved"], s["entries_test_only"]),
        "| DSN emitted | %d |" % s["dsn_emitted"],
        "",
        "Block ids repeated across archives: %s"
        % (", ".join(map(str, s["block_ids_repeated_across_archives"])) or "none"),
        "",
        "## Archives",
        "",
        "| GEO | status | TOC entries | SHA-256 | reason |",
        "| ---: | --- | ---: | --- | --- |",
    ]
    for a in manifest["archives"]:
        lines.append("| %d | %s | %s | `%s` | %s |" % (
            a["geo"], a["status"], a.get("toc_entries", 0), a["sha256"],
            a["reason"] or ""))
    lines += [
        "",
        "## Blocks",
        "",
        "| key | block id | raw | status | dup id | walls cells | max lit | min rep | probed 7e/7f/80 | reason |",
        "| --- | ---: | ---: | --- | --- | ---: | --- | --- | --- | --- |",
    ]
    for b in manifest["blocks"]:
        ctl = b.get("control") or {}
        probed = ctl.get("probed_controls", {})
        lines.append("| %s | %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
            b["key"], b["block_id"], b["raw_size"], b["status"],
            "yes" if b["duplicate_block_id"] else "no",
            b.get("cells_with_walls", ""),
            _hex(ctl.get("max_literal_control")), _hex(ctl.get("min_repeat_control")),
            "/".join(str(probed.get("0x%02x" % c, "")) for c in PROBED_CONTROLS) if ctl else "",
            b.get("reason", "")))
    lines += [
        "",
        "## Plan",
        "",
    ]
    tv = manifest["plan"]["test_entry"]
    if tv is None:
        lines.append("No `--test-entry` was given: every entry is `unresolved`, area is null.")
    else:
        lines.append("`--test-entry` applied to every row as `test-only`: x=%d y=%d facing=%s. "
                     "This is not evidence." % (tv["x"], tv["y"], tv["facing"]))
    lines += ["", "## Not claimed", ""]
    lines += ["- " + u for u in manifest["unsupported"]]
    return "\n".join(lines) + "\n"


def _hex(v) -> str:
    return "" if v is None else "0x%02x" % v


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Enumerate every Pool of Radiance GEO TOC block into a manifest and plan.")
    ap.add_argument("--install", type=Path, required=True,
                    help="PoR DOS install folder (or the folder above POOLRAD)")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the install; under data/ in-repo)")
    ap.add_argument("--geo", type=int, action="append", default=None,
                    help="restrict to GEO<n> (repeatable; default all of 1..8, scope all-geo)")
    ap.add_argument("--test-entry", default=None, metavar="X,Y,FACING",
                    help="mark every plan row test-only with this position (not evidence)")
    args = ap.parse_args(argv)
    try:
        geos = tuple(sorted(set(args.geo))) if args.geo else GEO_NUMBERS
        if any(n not in GEO_NUMBERS for n in geos):
            raise PorGeoManifestError("--geo must be 1..8")
        test_entry = parse_test_entry(args.test_entry) if args.test_entry else None
        manifest, code = run(args.install, args.out, geos, test_entry)
    except (PorGeoManifestError, pm.PorMapError, PorSourceError) as exc:
        print("por_geo_manifest: error: %s" % exc, file=sys.stderr)
        return 2
    s = manifest["summary"]
    print("por_geo_manifest: archives %d/%d ok; blocks decoded %d/%d; plan rows %d "
          "(entries unresolved %d, test-only %d); DSN emitted %d"
          % (s["archives_total"] - s["archives_refused"], s["archives_total"],
             s["blocks_decoded"], s["blocks_total"], s["plan_rows"],
             s["entries_unresolved"], s["entries_test_only"], s["dsn_emitted"]))
    print("por_geo_manifest: wrote %s and %s (enumeration only, playable: false)"
          % (args.out / "por_geo_manifest.json", args.out / "por_geo_manifest_report.md"))
    return code


if __name__ == "__main__":
    sys.exit(main())
