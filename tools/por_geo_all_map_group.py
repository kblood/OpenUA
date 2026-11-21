#!/usr/bin/env python3
"""Pool of Radiance: TEST-ONLY all-map container plan (one grouped design).

Status: TEST-ONLY CONTAINER CHECK. ``playable: false``. Nothing here is a
conversion, a game area, or a block-to-area mapping.

What it does
  Reads the flat map-smoke plan written by ``tools/por_geo_smoke_plan.py`` (one
  ``por_pipeline.py`` design per decoded GEO TOC block, each at the single
  test position) and writes ONE grouped ``por_pipeline.py`` design that holds
  every decoded block as an area of one ``NAME.DSN`` folder. The existing
  pipeline then emits one all-map DSN folder from that plan. This tests the
  container and serialization only: can 29 GEO blocks share one folder and
  read back through OpenUA's own reader.

What is invented (every one is labelled ``test-only`` / ``invented`` in the
output)
  - The area numbers. They are sequential ids 1..29, assigned in (GEO, TOC
    index) order. They are NOT recovered from the install or the game, and no
    block-to-area mapping is claimed.
  - The start area. It is the placeholder 1 (the first invented id).
  - The design name ``TGALLMAP`` and its title.
  - The per-area entry and facing are copied unchanged from the smoke plan's
    test position. They are not authentic start points.

Refusals (exit 2, nothing written)
  - input not a ``openua.por-geo-smoke-plan`` version 0 manifest with
    ``label: test-only``, ``playable: false``, scope ``all-geo``, 29 designs,
    no refused source blocks, ``dsn_emitted: 0``;
  - the plan file it names is missing, is not the pipeline plan schema, or does
    not match the manifest's SHA-256;
  - the plan does not hold exactly 29 designs, or its rows are not a one-to-one
    match with the manifest's design table (no missing, extra or duplicate rows,
    no repeated name, no repeated GEO+index, no key that disagrees with its
    fields);
  - a row lacks an explicit field, carries an unknown field, or has a bad
    coordinate (not an integer 0..15), bad facing or bad index;
  - output inside the input folder, or inside the repository but not under
    ``data/``, or a file.

Outputs (in ``-o``; sorted keys, no timestamps, no absolute paths):
  por_pipeline_plan.json   the pipeline's plan: one grouped design, nothing else
  por_all_map_group.json   this tool's manifest: source hashes, invented area
                           table, claims

Usage
  python3 tools/por_geo_all_map_group.py \
      --smoke data/work/por-geo-smoke-plan/t/por_geo_smoke_plan.json \
      -o data/work/por-all-map-group/t
  python3 tools/por_pipeline.py --install "G:/Games/Pool of Radiance/POOLRAD" \
      -o data/work/por-pipeline/all-map --plan data/work/por-all-map-group/t/por_pipeline_plan.json

Exit codes: 0 written; 2 refusal (nothing written).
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
import por_pipeline as pp
import por_geo_smoke_plan as sp
from por_convert import PorSourceError, validate_output_dir

SCHEMA = "openua.por-all-map-group"
SCHEMA_VERSION = 0
STATUS = "test-only-all-map-container-plan"
LABEL = "test-only"

PLAN_FILE = "por_pipeline_plan.json"
MANIFEST_FILE = "por_all_map_group.json"

GROUP_NAME = "TGALLMAP"                # 8 characters, pm.DSN_NAME_RE
GROUP_TITLE = ("test-only all-map container: invented area ids 1..%d, "
               "placeholder start area; not a conversion")
AREA_FIRST = 1                         # invented, sequential
START_AREA_PLACEHOLDER = 1             # invented; the first invented area id
START_ENTRY = 1                        # GEO table index 0, 1-based (GAME001 byte 49)
ENTRY_MAX = 15
MAX_TOC_INDEX = 999

FLAT_KEYS = frozenset({"name", "geo", "index", "area", "entry", "facing", "title"})
PLAN_KEYS = frozenset({"schema", "version", "designs"})
TABLE_KEYS = frozenset({"name", "key", "geo", "index", "block_id", "decoded_sha256",
                        "title", "area", "entry", "label", "playable"})
ENTRY_KEYS = frozenset({"x", "y", "facing"})
SHA256_RE = re.compile(r"[0-9a-f]{64}")

NOT_CLAIMED = [
    "Container and serialization check only: 29 decoded blocks in one grouped design.",
    "Not a playable conversion of any area, and not evidence that the game loads or walks it.",
    "The area numbers are INVENTED sequential test-only ids 1..29, not authentic area numbers.",
    "No block-to-area mapping is claimed: the area_id column is an invented id, not a finding.",
    "The start area is an invented placeholder, not the authentic start location.",
    "Every area uses the smoke plan's single test position, not an authentic entry or facing.",
    "No transitions, wall art, events, text, monsters, items, shops or campaign logic.",
    "No runtime check: nothing here boots OpenUA or walks any area.",
]


class AllMapGroupError(Exception):
    """A named refusal. The CLI prints it and exits with 2."""


# --------------------------------------------------------------------------
# Input
# --------------------------------------------------------------------------

def _no_duplicate_keys(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise AllMapGroupError("JSON repeats object key %r" % k)
        out[k] = v
    return out


def _read_json(path: Path, label: str) -> tuple[object, str]:
    """Return (parsed JSON, sha256 of its bytes). Refuses unreadable or non-JSON input."""
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        raise AllMapGroupError("%s unreadable: %s" % (label, exc.strerror))
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_no_duplicate_keys)
    except (UnicodeDecodeError, ValueError) as exc:
        raise AllMapGroupError("%s is not UTF-8 JSON: %s" % (label, exc))
    return data, hashlib.sha256(raw).hexdigest()


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _exact_keys(where: str, obj, keys: frozenset) -> dict:
    if not isinstance(obj, dict):
        raise AllMapGroupError("%s must be an object" % where)
    missing = sorted(keys - set(obj))
    if missing:
        raise AllMapGroupError("%s is missing %s (nothing is defaulted)"
                               % (where, ", ".join(missing)))
    extra = sorted(set(obj) - keys)
    if extra:
        raise AllMapGroupError("%s has unknown key(s) %s" % (where, ", ".join(extra)))
    return obj


def _check_coords(where: str, x, y, facing) -> tuple[int, int, str]:
    if not _is_int(x) or not _is_int(y) or not (0 <= x <= ENTRY_MAX and 0 <= y <= ENTRY_MAX):
        raise AllMapGroupError("%s x and y must be integers 0..%d" % (where, ENTRY_MAX))
    if not isinstance(facing, str) or facing not in pm.FACINGS:
        raise AllMapGroupError("%s facing must be one of %s"
                               % (where, ", ".join(sorted(pm.FACINGS))))
    return x, y, facing


def validate_smoke(smoke) -> tuple[dict, str]:
    """Check the smoke manifest. Return (its design table, the plan file name)."""
    if not isinstance(smoke, dict):
        raise AllMapGroupError("smoke manifest must be a JSON object")
    if smoke.get("schema") != sp.SCHEMA:
        raise AllMapGroupError("smoke manifest schema must be %r" % sp.SCHEMA)
    if not _is_int(smoke.get("schema_version")) or smoke["schema_version"] != sp.SCHEMA_VERSION:
        raise AllMapGroupError("smoke manifest schema_version must be %d" % sp.SCHEMA_VERSION)
    if smoke.get("status") != sp.STATUS:
        raise AllMapGroupError("smoke manifest status must be %r" % sp.STATUS)
    if smoke.get("label") != sp.LABEL:
        raise AllMapGroupError("smoke manifest label must be %r" % sp.LABEL)
    if smoke.get("playable") is not False:
        raise AllMapGroupError("smoke manifest must be playable: false (refusing a playable claim)")
    if smoke.get("scope") != sp.SCOPE_FULL:
        raise AllMapGroupError("smoke manifest scope must be %r (all 29 blocks)" % sp.SCOPE_FULL)

    summary = smoke.get("summary")
    if not isinstance(summary, dict):
        raise AllMapGroupError("smoke manifest.summary must be an object")
    want = {"designs_planned": sp.RETAIL_DECODED_BLOCKS,
            "retail_designs_expected": sp.RETAIL_DECODED_BLOCKS,
            "blocks_refused_in_source": 0,
            "dsn_emitted": 0}
    for k, v in want.items():
        if not _is_int(summary.get(k)) or summary[k] != v:
            raise AllMapGroupError("smoke manifest summary.%s must be %d" % (k, v))
    if summary.get("designs_all_test_only") is not True:
        raise AllMapGroupError("smoke manifest summary.designs_all_test_only must be true")

    plan_ref = smoke.get("plan")
    if not isinstance(plan_ref, dict):
        raise AllMapGroupError("smoke manifest.plan must be an object")
    if plan_ref.get("schema") != pp.PLAN_SCHEMA or plan_ref.get("version") != pp.PLAN_VERSION:
        raise AllMapGroupError("smoke manifest.plan must name the pipeline plan schema %r v%d"
                               % (pp.PLAN_SCHEMA, pp.PLAN_VERSION))
    if plan_ref.get("file") != sp.PLAN_FILE:
        raise AllMapGroupError("smoke manifest.plan.file must be %r" % sp.PLAN_FILE)
    if not isinstance(plan_ref.get("sha256"), str) or not SHA256_RE.fullmatch(plan_ref["sha256"]):
        raise AllMapGroupError("smoke manifest.plan.sha256 must be 64 lowercase hex")

    table = smoke.get("designs")
    if not isinstance(table, list) or len(table) != sp.RETAIL_DECODED_BLOCKS:
        raise AllMapGroupError("smoke manifest.designs must list exactly %d rows"
                               % sp.RETAIL_DECODED_BLOCKS)
    keys, positions, names = set(), set(), set()
    for i, row in enumerate(table):
        where = "smoke manifest.designs[%d]" % i
        _exact_keys(where, row, TABLE_KEYS)
        key = row["key"]
        if not isinstance(key, str) or key in keys:
            raise AllMapGroupError("%s key is missing or repeated" % where)
        keys.add(key)
        geo, index, block_id = row["geo"], row["index"], row["block_id"]
        if not all(_is_int(v) for v in (geo, index, block_id)) or not (1 <= geo <= 8):
            raise AllMapGroupError("%s geo, index and block_id must be integers (geo 1..8)" % where)
        if key != sp.KEY_FMT % (geo, index, block_id):
            raise AllMapGroupError("%s key %r does not match geo %d index %d block %d"
                                   % (where, key, geo, index, block_id))
        if (geo, index) in positions:
            raise AllMapGroupError("GEO%d TOC index %d appears twice in the smoke table"
                                   % (geo, index))
        positions.add((geo, index))
        if not isinstance(row["name"], str) or row["name"] in names:
            raise AllMapGroupError("%s name is missing or repeated" % where)
        names.add(row["name"])
        if not isinstance(row["decoded_sha256"], str) or not SHA256_RE.fullmatch(row["decoded_sha256"]):
            raise AllMapGroupError("%s decoded_sha256 must be 64 lowercase hex" % where)
        if row["label"] != sp.LABEL or row["playable"] is not False:
            raise AllMapGroupError("%s must be label test-only and playable false" % where)
        _exact_keys(where + ".entry", row["entry"], ENTRY_KEYS)
        _check_coords(where + ".entry", row["entry"]["x"], row["entry"]["y"],
                      row["entry"]["facing"])
    return {"table": table}, plan_ref["sha256"]


def validate_plan(plan, table: list[dict]) -> list[dict]:
    """Check the flat pipeline plan against the smoke table. Return its designs, one per block."""
    _exact_keys("plan", plan, PLAN_KEYS)
    if plan["schema"] != pp.PLAN_SCHEMA or not _is_int(plan["version"]) \
            or plan["version"] != pp.PLAN_VERSION:
        raise AllMapGroupError("plan must be schema %r version %d" % (pp.PLAN_SCHEMA, pp.PLAN_VERSION))
    designs = plan["designs"]
    if not isinstance(designs, list) or len(designs) != sp.RETAIL_DECODED_BLOCKS:
        raise AllMapGroupError("plan.designs must hold exactly %d rows (one per decoded block)"
                               % sp.RETAIL_DECODED_BLOCKS)
    by_name = {row["name"]: row for row in table}
    seen_names, seen_pos = set(), set()
    for i, d in enumerate(designs):
        where = "plan.designs[%d]" % i
        _exact_keys(where, d, FLAT_KEYS)
        name = d["name"]
        if not isinstance(name, str) or not pm.DSN_NAME_RE.fullmatch(name):
            raise AllMapGroupError("%s.name must be 1..8 of A-Z 0-9 _" % where)
        if name in seen_names:
            raise AllMapGroupError("%s.name %r repeats" % (where, name))
        seen_names.add(name)
        geo, index = d["geo"], d["index"]
        if not _is_int(geo) or not (1 <= geo <= 8):
            raise AllMapGroupError("%s.geo must be 1..8" % where)
        if not _is_int(index) or not (0 <= index <= MAX_TOC_INDEX):
            raise AllMapGroupError("%s.index must be a TOC index 0..%d" % (where, MAX_TOC_INDEX))
        if (geo, index) in seen_pos:
            raise AllMapGroupError("%s: GEO%d index %d appears twice" % (where, geo, index))
        seen_pos.add((geo, index))
        if not _is_int(d["area"]) or not (1 <= d["area"] <= 999):
            raise AllMapGroupError("%s.area must be 1..999 (ignored; replaced by an invented id)"
                                   % where)
        entry = d["entry"]
        if not isinstance(entry, list) or len(entry) != 2:
            raise AllMapGroupError("%s.entry must be [x, y]" % where)
        x, y, facing = _check_coords(where, entry[0], entry[1], d["facing"])
        if not isinstance(d["title"], str):
            raise AllMapGroupError("%s.title must be a string" % where)

        row = by_name.get(name)
        if row is None:
            raise AllMapGroupError("%s names %r, which has no smoke-table row" % (where, name))
        if (row["geo"], row["index"]) != (geo, index):
            raise AllMapGroupError("%s GEO/index disagree with the smoke table for %r" % (where, name))
        if (row["entry"]["x"], row["entry"]["y"], row["entry"]["facing"]) != (x, y, facing):
            raise AllMapGroupError("%s entry disagrees with the smoke table for %r" % (where, name))
        if row["title"] != d["title"]:
            raise AllMapGroupError("%s title disagrees with the smoke table for %r" % (where, name))
    missing = sorted(set(by_name) - seen_names)
    if missing:
        raise AllMapGroupError("smoke table row(s) with no plan design: %s" % ", ".join(missing))
    return designs


# --------------------------------------------------------------------------
# Plan
# --------------------------------------------------------------------------

def build_group(designs: list[dict]) -> tuple[dict, list[dict]]:
    """Return (pipeline plan with one grouped design, invented area table)."""
    ordered = sorted(designs, key=lambda d: (d["geo"], d["index"]))
    areas, table = [], []
    for n, d in enumerate(ordered):
        area_id = AREA_FIRST + n
        areas.append({"geo": d["geo"], "index": d["index"], "area": area_id,
                      "entry": [d["entry"][0], d["entry"][1]], "facing": d["facing"]})
        table.append({"area": area_id, "area_id_status": "invented-test-only",
                      "source_design": d["name"], "geo": d["geo"], "index": d["index"],
                      "entry": {"x": d["entry"][0], "y": d["entry"][1], "facing": d["facing"]}})
    group = {"name": GROUP_NAME, "title": GROUP_TITLE % (AREA_FIRST + len(ordered) - 1),
             "start_area": START_AREA_PLACEHOLDER, "start_entry": START_ENTRY,
             "areas": areas}
    plan = {"schema": pp.PLAN_SCHEMA, "version": pp.PLAN_VERSION, "designs": [group]}
    return plan, table


def _dump(obj) -> bytes:
    return (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_manifest(table: list[dict], smoke_sha: str, plan_sha: str, plan_bytes: bytes) -> dict:
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "label": LABEL,
        "playable": False,
        "scope": sp.SCOPE_FULL,
        "title": "test-only all-map container (one grouped design)",
        "source": {"schema": sp.SCHEMA, "schema_version": sp.SCHEMA_VERSION,
                   "file": sp.SMOKE_FILE, "sha256": smoke_sha,
                   "plan_schema": pp.PLAN_SCHEMA, "plan_version": pp.PLAN_VERSION,
                   "plan_sha256": plan_sha},
        "output": {"plan_file": PLAN_FILE, "plan_schema": pp.PLAN_SCHEMA,
                   "plan_version": pp.PLAN_VERSION,
                   "plan_sha256": hashlib.sha256(plan_bytes).hexdigest()},
        "group": {"name": GROUP_NAME, "kind": "multi-area-map-only", "playable": False,
                  "areas_planned": len(table),
                  "start_area": {"value": START_AREA_PLACEHOLDER,
                                 "basis": "invented placeholder (first invented area id); not recovered"},
                  "start_entry": START_ENTRY},
        "area_numbering": {"status": "invented-test-only",
                           "basis": "sequential ids %d..%d in (GEO, TOC index) order; "
                                    "not recovered from the install or the game"
                                    % (AREA_FIRST, AREA_FIRST + len(table) - 1),
                           "first": AREA_FIRST, "last": AREA_FIRST + len(table) - 1},
        "areas": table,
        "summary": {"groups_planned": 1, "areas_planned": len(table),
                    "source_designs_consumed": len(table), "dsn_emitted": 0,
                    "playable_claims": 0},
        "not_claimed": NOT_CLAIMED,
    }


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def run(smoke_path: Path, out: Path) -> dict:
    smoke_path = Path(smoke_path)
    if not smoke_path.is_file():
        raise AllMapGroupError("smoke manifest file not found")
    out = Path(out)
    try:
        validate_output_dir(smoke_path.parent, out)
    except PorSourceError as exc:
        raise AllMapGroupError(str(exc))
    if out.exists() and not out.is_dir():
        raise AllMapGroupError("output path exists and is not a folder")

    smoke, smoke_sha = _read_json(smoke_path, "smoke manifest")
    ctx, plan_sha_expected = validate_smoke(smoke)
    table = ctx["table"]

    plan_path = smoke_path.parent / sp.PLAN_FILE
    if not plan_path.is_file():
        raise AllMapGroupError("plan file named by the smoke manifest is missing")
    plan, plan_sha = _read_json(plan_path, "plan file")
    if plan_sha != plan_sha_expected:
        raise AllMapGroupError("plan file SHA-256 does not match the smoke manifest")
    designs = validate_plan(plan, table)

    group_plan, area_table = build_group(designs)
    plan_bytes = _dump(group_plan)
    manifest = build_manifest(area_table, smoke_sha, plan_sha, plan_bytes)
    manifest_bytes = _dump(manifest)

    out.mkdir(parents=True, exist_ok=True)
    out_plan = out / PLAN_FILE
    out_plan.write_bytes(plan_bytes)
    try:
        rows, _sha = pp.load_plan(out_plan)   # the pipeline must accept it as written
        if len(rows) != 1 or rows[0].get("kind") != pp.GROUP_KIND \
                or len(rows[0]["areas"]) != len(area_table):
            raise AllMapGroupError("pipeline did not load one grouped design with %d areas"
                                   % len(area_table))
    except (pp.PorPipelineError, AllMapGroupError):
        out_plan.unlink(missing_ok=True)
        raise
    (out / MANIFEST_FILE).write_bytes(manifest_bytes)
    return manifest


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Turn a TEST-ONLY map-smoke plan (por_geo_smoke_plan.py) into one "
                    "grouped por_pipeline.py design holding every decoded block.")
    ap.add_argument("--smoke", type=Path, required=True,
                    help="por_geo_smoke_plan.json (its plan file must sit beside it)")
    ap.add_argument("-o", "--out", type=Path, required=True,
                    help="output folder (outside the smoke folder; under data/ in-repo)")
    args = ap.parse_args(argv)
    try:
        manifest = run(args.smoke, args.out)
    except (AllMapGroupError, PorSourceError) as exc:
        print("por_geo_all_map_group: error: %s" % exc, file=sys.stderr)
        return 2
    print("por_geo_all_map_group: %d invented test-only areas in one grouped design "
          "(playable: false, container check only)" % manifest["summary"]["areas_planned"])
    print("por_geo_all_map_group: wrote %s and %s"
          % (args.out / PLAN_FILE, args.out / MANIFEST_FILE))
    return 0


if __name__ == "__main__":
    sys.exit(main())
