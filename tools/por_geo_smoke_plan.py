#!/usr/bin/env python3
"""Pool of Radiance: GEO manifest -> test-only map-smoke plan for por_pipeline.py.

Status: TEST-ONLY. ``playable: false``. Every design this writes is labelled
``test-only`` and uses the single entry position that was passed to
``tools/por_geo_manifest.py --test-entry X,Y,FACING``. That position is not
recovered from the install and is not evidence of anything.

What these designs check, and only this
  They check map serialization and reader compatibility: that each decoded GEO
  block can be written as a map-only ``NAME.DSN`` and read back by OpenUA's own
  ``geo.Geo.parse`` (the round-trip ``por_pipeline.py`` already performs).

What these designs do NOT establish
  - They are not a playable conversion of any area.
  - They do not show the authentic area number, start location, facing,
    transitions, wall art, events, text or monsters of any block.
  - The area number (5, the dsn.demo_design convention) is a placeholder,
    the same on every design, and is not recovered.

What one run does (reads one file, writes two files, touches nothing else)
  1. READ. Load the manifest JSON (``openua.por-geo-manifest`` version 0). Duplicate
     object keys in the JSON are refused. Its SHA-256 is recorded; no path is.
  2. VALIDATE. Refuse unless ``playable`` is false, the install was unchanged,
     an explicit ``plan.test_entry`` exists, every plan row is ``test-only`` and
     matches that entry, every plan row names a decoded block by a well-formed
     key, and every decoded block has exactly one plan row. Summary counts must
     agree with the rows. A ``all-geo`` manifest must decode exactly 29 blocks.
  3. PLAN. One flat ``por_pipeline.py`` design per decoded block, named
     ``TG<geo>I<NNN>`` (at most 7 characters, unique by geo and TOC index).
  4. WRITE. ``por_pipeline_plan.json`` (the pipeline's plan schema, nothing
     extra) and ``por_geo_smoke_plan.json`` (this tool's manifest: scope, source
     hash, entry, design table, claims). Sorted keys, no timestamps, no absolute
     paths, so the same input gives byte-identical output.

Usage
  python3 tools/por_geo_smoke_plan.py --manifest data/work/por-geo-manifest/t/por_geo_manifest.json \
      -o data/work/por-geo-smoke-plan/t

  The plan is then consumed by the pipeline, which is NOT run by this tool:
  python3 tools/por_pipeline.py --install "G:/Games/Pool of Radiance" \
      -o data/work/por-pipeline/smoke --plan data/work/por-geo-smoke-plan/t/por_pipeline_plan.json

Output folder: must be outside the manifest's folder and, inside this repository,
under ``data/`` (git-ignored). Stdlib plus the repo's own tools only.

Exit codes
  0  plan and smoke manifest written
  2  refusal: unreadable or malformed manifest, unresolved or non-test entry,
     inconsistent rows or summary, bad output location (nothing written)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

import por_map as pm
from por_convert import PorSourceError, validate_output_dir

MANIFEST_SCHEMA = "openua.por-geo-manifest"
MANIFEST_SCHEMA_VERSION = 0
MANIFEST_STATUS = "enumeration-and-plan-only"
MANIFEST_ENTRY_TEST = "test-only"
MANIFEST_PLAN_STATUS = "test-entry-only"

SCHEMA = "openua.por-geo-smoke-plan"
SCHEMA_VERSION = 0
STATUS = "test-only-map-smoke-plan"
PIPELINE_PLAN_SCHEMA = "openua.por-pipeline-plan"
PIPELINE_PLAN_VERSION = 0

LABEL = "test-only"
PLAN_FILE = "por_pipeline_plan.json"
SMOKE_FILE = "por_geo_smoke_plan.json"

SCOPE_FULL = "all-geo"
SCOPE_PARTIAL = "partial"
RETAIL_DECODED_BLOCKS = 29
GEO_NUMBERS = tuple(range(1, 9))
MAX_TOC_INDEX = 999
ENTRY_MAX = 15
AREA_PLACEHOLDER = pm.DEFAULT_AREA   # dsn.demo_design() convention; not recovered

KEY_FMT = "geo%d-i%02d-b%03d"
NAME_FMT = "TG%dI%03d"
SHA256_RE = re.compile(r"[0-9a-f]{64}")

NOT_CLAIMED = [
    "Map serialization and reader compatibility only: a design round-trips through geo.Geo.parse.",
    "Not a playable conversion of any area, and not evidence that the game loads or walks the block.",
    "Not the authentic area number: every design uses the placeholder area %d." % AREA_PLACEHOLDER,
    "Not the authentic start location or facing: the entry is the single --test-entry position.",
    "No transitions, wall art, events, text, monsters, items, shops or campaign logic.",
    "No runtime check: nothing here boots OpenUA or walks any design.",
]


class SmokePlanError(Exception):
    """A named refusal. The CLI prints it and exits with 2."""


# --------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------

def _no_duplicate_keys(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise SmokePlanError("manifest JSON repeats object key %r" % k)
        out[k] = v
    return out


def load_manifest(path: Path) -> tuple[dict, str]:
    """Return (manifest, sha256 of its bytes). Refuses unreadable or non-JSON input."""
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise SmokePlanError("manifest unreadable: %s" % exc.strerror)
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, ValueError) as exc:
        raise SmokePlanError("manifest is not UTF-8 JSON: %s" % exc)
    return data, hashlib.sha256(raw).hexdigest()


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _check_entry_fields(where: str, x, y, facing) -> tuple[int, int, str]:
    if not _is_int(x) or not _is_int(y) or not (0 <= x <= ENTRY_MAX and 0 <= y <= ENTRY_MAX):
        raise SmokePlanError("%s x and y must be integers 0..%d" % (where, ENTRY_MAX))
    if not isinstance(facing, str) or facing not in pm.FACINGS:
        raise SmokePlanError("%s facing must be one of %s"
                             % (where, ", ".join(sorted(pm.FACINGS))))
    return x, y, facing


# --------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------

def _check_scope(scope: str, archive_geos: list, refused_archives: list, decoded: int) -> None:
    """Full scope is exactly the retail anchor; partial scope is never all eight."""
    if scope == SCOPE_FULL:
        if sorted(archive_geos) != list(GEO_NUMBERS) or refused_archives:
            raise SmokePlanError("scope %r needs all eight archives ok" % SCOPE_FULL)
        if decoded != RETAIL_DECODED_BLOCKS:
            raise SmokePlanError("scope %r expects %d decoded blocks, found %d"
                                 % (SCOPE_FULL, RETAIL_DECODED_BLOCKS, decoded))
    elif sorted(archive_geos) == list(GEO_NUMBERS):
        raise SmokePlanError("scope %r with all eight archives; use %r"
                             % (SCOPE_PARTIAL, SCOPE_FULL))


def validate_manifest(m) -> dict:
    """Refuse anything that is not a complete, test-only, self-consistent manifest.

    Returns the decoded blocks in TOC order and the test-only plan rows, keyed
    for the plan builder. Nothing here is inferred or defaulted.
    """
    if not isinstance(m, dict):
        raise SmokePlanError("manifest must be a JSON object")
    if m.get("schema") != MANIFEST_SCHEMA:
        raise SmokePlanError("manifest schema must be %r" % MANIFEST_SCHEMA)
    if not _is_int(m.get("schema_version")) or m["schema_version"] != MANIFEST_SCHEMA_VERSION:
        raise SmokePlanError("manifest schema_version must be %d" % MANIFEST_SCHEMA_VERSION)
    if m.get("status") != MANIFEST_STATUS:
        raise SmokePlanError("manifest status must be %r" % MANIFEST_STATUS)
    if m.get("playable") is not False:
        raise SmokePlanError("manifest must be playable: false (refusing a playable claim)")

    install = m.get("install")
    if not isinstance(install, dict) or install.get("unchanged") is not True:
        raise SmokePlanError("manifest does not record an unchanged install")

    scope = m.get("scope")
    if scope not in (SCOPE_FULL, SCOPE_PARTIAL):
        raise SmokePlanError("manifest scope must be %r or %r" % (SCOPE_FULL, SCOPE_PARTIAL))

    archives = m.get("archives")
    if not isinstance(archives, list) or not archives:
        raise SmokePlanError("manifest.archives must be a non-empty list")
    archive_geos = []
    for i, a in enumerate(archives):
        if not isinstance(a, dict) or not _is_int(a.get("geo")) or not (1 <= a["geo"] <= 8):
            raise SmokePlanError("manifest.archives[%d].geo must be 1..8" % i)
        archive_geos.append(a["geo"])
    if len(set(archive_geos)) != len(archive_geos):
        raise SmokePlanError("manifest.archives repeats a GEO number")
    refused_archives = sorted(a["geo"] for a in archives if a.get("status") != "ok")

    blocks_in = m.get("blocks")
    if not isinstance(blocks_in, list):
        raise SmokePlanError("manifest.blocks must be a list")
    blocks: dict[str, dict] = {}
    by_position: dict[tuple, str] = {}
    for i, b in enumerate(blocks_in):
        where = "manifest.blocks[%d]" % i
        if not isinstance(b, dict):
            raise SmokePlanError("%s must be an object" % where)
        key = b.get("key")
        if not isinstance(key, str):
            raise SmokePlanError("%s has no source key" % where)
        if key in blocks:
            raise SmokePlanError("duplicate block key %r" % key)
        geo, index, block_id = b.get("geo"), b.get("index"), b.get("block_id")
        if not all(_is_int(v) for v in (geo, index, block_id)) or not (1 <= geo <= 8):
            raise SmokePlanError("%s geo, index and block_id must be integers" % where)
        if key != KEY_FMT % (geo, index, block_id):
            raise SmokePlanError("%s key %r does not match geo %d index %d block %d"
                                 % (where, key, geo, index, block_id))
        if (geo, index) in by_position:
            raise SmokePlanError("GEO%d TOC index %d appears twice (%r and %r)"
                                 % (geo, index, by_position[(geo, index)], key))
        by_position[(geo, index)] = key
        status = b.get("status")
        if status not in ("decoded", "refused"):
            raise SmokePlanError("%s has unknown status %r" % (where, status))
        if status == "decoded":
            sha = b.get("decoded_sha256")
            if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
                raise SmokePlanError("decoded block %s has no valid decoded_sha256" % key)
        blocks[key] = b

    decoded = {k: b for k, b in blocks.items() if b["status"] == "decoded"}

    plan = m.get("plan")
    if not isinstance(plan, dict):
        raise SmokePlanError("manifest.plan must be an object")
    test_entry = plan.get("test_entry")
    if test_entry is None:
        raise SmokePlanError("manifest has no explicit test entry (unresolved): re-run "
                             "por_geo_manifest.py with --test-entry X,Y,FACING")
    if not isinstance(test_entry, dict):
        raise SmokePlanError("plan.test_entry must be an object")
    tx, ty, tfacing = _check_entry_fields("plan.test_entry", test_entry.get("x"),
                                          test_entry.get("y"), test_entry.get("facing"))

    rows_in = plan.get("rows")
    if not isinstance(rows_in, list):
        raise SmokePlanError("plan.rows must be a list")
    rows: dict[str, dict] = {}
    for i, r in enumerate(rows_in):
        where = "plan.rows[%d]" % i
        if not isinstance(r, dict):
            raise SmokePlanError("%s must be an object" % where)
        key = r.get("key")
        if not isinstance(key, str):
            raise SmokePlanError("%s has no source key" % where)
        if key in rows:
            raise SmokePlanError("duplicate plan row key %r" % key)
        if key not in blocks:
            raise SmokePlanError("%s names unresolved source key %r (no such block)"
                                 % (where, key))
        src = blocks[key]
        if src["status"] != "decoded":
            raise SmokePlanError("%s names block %r, which did not decode" % (where, key))
        for field in ("geo", "index", "block_id"):
            if r.get(field) != src[field]:
                raise SmokePlanError("%s.%s disagrees with block %r" % (where, field, key))
        if r.get("plan_status") != MANIFEST_PLAN_STATUS:
            raise SmokePlanError("%s is not a test-entry row (plan_status %r)"
                                 % (where, r.get("plan_status")))
        if r.get("area") is not None:
            raise SmokePlanError("%s carries an area; the manifest records none" % where)
        entry = r.get("entry")
        if not isinstance(entry, dict):
            raise SmokePlanError("%s.entry must be an object" % where)
        if entry.get("status") != MANIFEST_ENTRY_TEST:
            raise SmokePlanError("%s entry is %r (unresolved entries are refused)"
                                 % (where, entry.get("status")))
        ex, ey, ef = _check_entry_fields(where + ".entry", entry.get("x"),
                                         entry.get("y"), entry.get("facing"))
        if (ex, ey, ef) != (tx, ty, tfacing):
            raise SmokePlanError("%s entry differs from the manifest test entry" % where)
        rows[key] = r

    missing = sorted(set(decoded) - set(rows))
    if missing:
        raise SmokePlanError("decoded block(s) with no plan row: %s" % ", ".join(missing))

    summary = m.get("summary")
    if not isinstance(summary, dict):
        raise SmokePlanError("manifest.summary must be an object")
    if summary.get("blocks_total") != len(blocks) or \
            summary.get("blocks_decoded") != len(decoded) or \
            summary.get("plan_rows") != len(rows):
        raise SmokePlanError("manifest summary disagrees with its blocks and plan rows")
    _check_scope(scope, archive_geos, refused_archives, len(decoded))

    ordered = sorted(decoded.values(), key=lambda b: (b["geo"], b["index"]))
    return {
        "scope": scope,
        "archive_geos": sorted(archive_geos),
        "refused_archives": refused_archives,
        "blocks_refused": len(blocks) - len(decoded),
        "test_entry": {"x": tx, "y": ty, "facing": tfacing},
        "decoded": ordered,
    }


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------

def design_name(geo: int, index: int) -> str:
    if not (0 <= index <= MAX_TOC_INDEX):
        raise SmokePlanError("TOC index %d outside 0..%d for a design name"
                             % (index, MAX_TOC_INDEX))
    name = NAME_FMT % (geo, index)
    if not pm.DSN_NAME_RE.fullmatch(name):
        raise SmokePlanError("design name %r is not a valid DSN name" % name)
    return name


def build_plan(ctx: dict) -> tuple[dict, list[dict]]:
    """Return (pipeline plan, design table). One flat design per decoded block."""
    te = ctx["test_entry"]
    designs = []
    table = []
    names = set()
    for b in ctx["decoded"]:
        name = design_name(b["geo"], b["index"])
        if name in names:
            raise SmokePlanError("design name %r repeats" % name)
        names.add(name)
        title = "%s geo%d TOC %d" % (LABEL, b["geo"], b["index"])
        designs.append({"name": name, "geo": b["geo"], "index": b["index"],
                        "area": AREA_PLACEHOLDER, "entry": [te["x"], te["y"]],
                        "facing": te["facing"], "title": title})
        table.append({"name": name, "key": b["key"], "geo": b["geo"],
                      "index": b["index"], "block_id": b["block_id"],
                      "decoded_sha256": b["decoded_sha256"],
                      "title": title, "area": AREA_PLACEHOLDER,
                      "entry": {"x": te["x"], "y": te["y"], "facing": te["facing"]},
                      "label": LABEL, "playable": False})
    plan = {"schema": PIPELINE_PLAN_SCHEMA, "version": PIPELINE_PLAN_VERSION,
            "designs": designs}
    return plan, table


def build_smoke_manifest(ctx: dict, table: list[dict], manifest_sha256: str,
                         plan_bytes: bytes) -> dict:
    full = ctx["scope"] == SCOPE_FULL
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "label": LABEL,
        "playable": False,
        "scope": ctx["scope"],
        "scope_note": ("full retail scope: all eight GEO archives, %d decoded blocks"
                       % RETAIL_DECODED_BLOCKS) if full else (
            "PARTIAL scope: archives %s only; not the full retail set"
            % ", ".join("GEO%d" % g for g in ctx["archive_geos"])),
        "archives": ["GEO%d.DAX" % g for g in ctx["archive_geos"]],
        "archives_refused": ["GEO%d.DAX" % g for g in ctx["refused_archives"]],
        "source": {"schema": MANIFEST_SCHEMA, "schema_version": MANIFEST_SCHEMA_VERSION,
                   "sha256": manifest_sha256},
        "test_entry": dict(ctx["test_entry"], basis="por_geo_manifest --test-entry; "
                           "not recovered from the install"),
        "area": {"value": AREA_PLACEHOLDER,
                 "basis": "placeholder (dsn.demo_design convention); not recovered"},
        "plan": {"file": PLAN_FILE, "schema": PIPELINE_PLAN_SCHEMA,
                 "version": PIPELINE_PLAN_VERSION,
                 "sha256": hashlib.sha256(plan_bytes).hexdigest()},
        "designs": table,
        "summary": {
            "designs_planned": len(table),
            "blocks_refused_in_source": ctx["blocks_refused"],
            "retail_designs_expected": RETAIL_DECODED_BLOCKS if full else None,
            "designs_all_test_only": True,
            "dsn_emitted": 0,
        },
        "not_claimed": NOT_CLAIMED,
    }


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def run(manifest_path: Path, out: Path) -> dict:
    manifest_path = Path(manifest_path)
    if not manifest_path.is_file():
        raise SmokePlanError("manifest file not found")
    out = Path(out)
    try:
        validate_output_dir(manifest_path.parent, out)
    except PorSourceError as exc:
        raise SmokePlanError(str(exc))
    if out.exists() and not out.is_dir():
        raise SmokePlanError("output path exists and is not a folder")

    data, sha = load_manifest(manifest_path)
    ctx = validate_manifest(data)  # SmokePlanError on any refusal
    plan, table = build_plan(ctx)
    plan_bytes = (json.dumps(plan, indent=2, sort_keys=True) + "\n").encode("utf-8")
    smoke = build_smoke_manifest(ctx, table, sha, plan_bytes)
    smoke_bytes = (json.dumps(smoke, indent=2, sort_keys=True) + "\n").encode("utf-8")

    out.mkdir(parents=True, exist_ok=True)
    (out / PLAN_FILE).write_bytes(plan_bytes)
    (out / SMOKE_FILE).write_bytes(smoke_bytes)
    return smoke


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Turn a por_geo_manifest.json made with --test-entry into a "
                    "test-only map-smoke plan for por_pipeline.py.")
    ap.add_argument("--manifest", type=Path, required=True,
                    help="por_geo_manifest.json produced with --test-entry X,Y,FACING")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the manifest folder; under data/ in-repo)")
    args = ap.parse_args(argv)
    try:
        smoke = run(args.manifest, args.out)
    except (SmokePlanError, PorSourceError) as exc:
        print("por_geo_smoke_plan: error: %s" % exc, file=sys.stderr)
        return 2
    s = smoke["summary"]
    print("por_geo_smoke_plan: %s scope; %d test-only designs planned (playable: false, "
          "map serialization check only)" % (smoke["scope"], s["designs_planned"]))
    print("por_geo_smoke_plan: wrote %s and %s"
          % (args.out / PLAN_FILE, args.out / SMOKE_FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
