# Pool of Radiance: GEO manifest -> test-only map-smoke plan
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: TEST-ONLY. `playable: false`. Nothing here is a conversion.**

Tool: `tools/por_geo_smoke_plan.py`. Tests: `tests/test_por_geo_smoke_plan.py`.
Input: a `por_geo_manifest.json` made by `tools/por_geo_manifest.py` with
`--test-entry X,Y,FACING` (see `docs/por-geo-manifest.md`).

## What it is for

`por_geo_manifest.py` enumerates every decoded GEO TOC block but cannot name an
entry point, facing or area, so its plan rows are `unresolved` (or `test-only`
when a flag supplies one position). `por_pipeline.py` can emit a map-only
`NAME.DSN` per block, but only from a hand-written plan.

This adapter turns the manifest into that plan: one flat `por_pipeline.py` design
per decoded block, all at the one test position. It lets the existing pipeline
round-trip every decoded block through `geo.Geo.parse` in one run.

## What these designs check, and what they do not

**They check map serialization and reader compatibility only:** that a decoded
GEO block can be written as a map-only `.DSN` and read back by OpenUA's own
reader.

**They do not establish:**

- a playable conversion of any area, or that the game loads or walks a block;
- the authentic area number (every design uses the placeholder area 5, the
  `dsn.demo_design` convention);
- the authentic start location, facing, transitions, wall art, events, text or
  monsters of any block;
- that the `--test-entry` position is evidence of anything. It is passed in,
  not recovered, and is labelled `test-only` everywhere it appears.

## Usage

```sh
# 1. enumerate with one explicit test position (data/ is git-ignored)
python3 tools/por_geo_manifest.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-geo-manifest/t --test-entry 13,8,east

# 2. plan the map-smoke designs
python3 tools/por_geo_smoke_plan.py \
    --manifest data/work/por-geo-manifest/t/por_geo_manifest.json \
    -o data/work/por-geo-smoke-plan/t

# 3. (separate step, not run by this tool) the pipeline consumes the plan
python3 tools/por_pipeline.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-pipeline/smoke \
    --plan data/work/por-geo-smoke-plan/t/por_pipeline_plan.json
```

Add `--geo 2 --geo 5` in step 1 for a partial manifest. The smoke plan then
records scope `partial` and lists only those archives.

| Exit | Meaning |
| --- | --- |
| 0 | plan and smoke manifest written |
| 2 | refusal (nothing written): unreadable or malformed manifest, unresolved or non-test entry, inconsistent rows or summary, output inside the manifest folder, output inside the repository but not under `data/`, output path that is a file |

## Outputs

Both files are in `-o`, sorted keys, no timestamps, no absolute paths. The same
manifest bytes give byte-identical output.

- `por_pipeline_plan.json`: schema `openua.por-pipeline-plan`, version 0, and
  nothing beyond the pipeline's own plan keys. Each design has `name`, `geo`,
  `index`, `area` (5), `entry` `[x, y]`, `facing`, and a `title` of the form
  `test-only geo<G> TOC <I>`.
- `por_geo_smoke_plan.json`: schema `openua.por-geo-smoke-plan`, version 0,
  `label: "test-only"`, `playable: false`. It records:
  - scope (`all-geo` or `partial`) and a scope note;
  - the archives used, and any refused archive;
  - the SHA-256 of the input manifest and of the plan file (no paths);
  - the test entry, with the basis "not recovered from the install";
  - the area placeholder and its basis;
  - a design table: name, source key, `geo`, `index`, `block_id`, the decoded
    SHA-256, title, area, entry, label, `playable: false`;
  - a summary: designs planned, refused source blocks, the retail expectation
    (29 for full scope, `null` for partial), `dsn_emitted: 0`;
  - the not-claimed list.

## Naming

Design names are `TG<geo>I<NNN>`, for example `TG2I002`. The name is 7
characters at most, matches `pm.DSN_NAME_RE`, and is unique by GEO number and
TOC index. A TOC index above 999 is refused.

## Validation (every refusal is named)

The input must be a manifest the producer wrote:

- schema `openua.por-geo-manifest`, version 0, status `enumeration-and-plan-only`;
- `playable` is exactly `false`;
- `install.unchanged` is `true`;
- a JSON object with no repeated object key (refused in the raw text);
- scope `all-geo` only with all eight archives ok and exactly 29 decoded blocks;
  scope `partial` never with all eight archives;
- an explicit `plan.test_entry` (x, y in 0..15, facing a DSN facing). A manifest
  with no test entry is refused as unresolved;
- every block key is well formed (`geoN-iNN-bNNN`) and matches its `geo`,
  `index` and `block_id`; no repeated key; no two blocks at the same GEO and index;
- every decoded block has a 64-hex `decoded_sha256`;
- every plan row names an existing, decoded block by key; the row's `geo`,
  `index` and `block_id` agree with that block; no repeated row key;
- every row is `plan_status: test-entry-only`, `area: null`, and entry status
  `test-only`, with the same x, y and facing as the manifest's test entry;
- every decoded block has exactly one plan row;
- the summary counts (`blocks_total`, `blocks_decoded`, `plan_rows`) agree with
  the blocks and rows.

Refused source blocks (status `refused`) are not an error. They are counted in
`blocks_refused_in_source` and get no design.

## Method

Stdlib plus the repo's own `por_map` (for `DSN_NAME_RE`, `FACINGS`,
`DEFAULT_AREA`) and `por_convert.validate_output_dir`. The adapter reads one
JSON file and writes two. It does not read the install, decode any GEO, or
run `por_pipeline.py`.

## Tests

```sh
python -m pytest tests/test_por_geo_smoke_plan.py -q
```

43 tests, all on synthetic installs. Manifests come from the real
`por_geo_manifest.py` run, so the adapter is tested against the producer's
actual output. Covered:

- a full synthetic manifest with the retail per-archive counts gives 29 designs;
- a partial manifest records partial scope;
- every design is `test-only`, uses the test entry, and has a valid, unique name;
- `por_pipeline.load_plan` accepts the plan, and it has no keys beyond the schema;
- refusals: no test entry; `playable` true or a string; wrong schema, version,
  or status; install not unchanged; non-object or non-UTF-8 JSON; a repeated
  JSON object key; unresolved row entry; a row entry that differs from the test
  entry; out-of-range or boolean coordinates; a bad facing; a wrong plan
  status or a non-null area; a row naming a missing or refused block; a
  decoded block with no row; a duplicate row or block key; the same GEO and
  index under two keys; a key that disagrees with its fields; a missing source
  hash; a summary that disagrees; full scope with other than 29 blocks; a
  partial label on all eight archives; full scope with a refused archive;
- determinism (byte-identical outputs), no absolute paths or timestamps in
  either file, the input manifest unchanged, and the input hash recorded;
- CLI and path safety: output inside the manifest folder or equal to it; output
  inside the repository but not under `data/`; output that is a file; a refused
  run writes nothing.

The retail install was not used by these tests. A separate retail smoke run was
performed on 2026-11-17 using the local GOG install and an explicit test entry
of `0,0,north`:

```sh
python tools/por_geo_manifest.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-geo-manifest/test-only-all --test-entry 0,0,north
python tools/por_geo_smoke_plan.py \
    --manifest data/work/por-geo-manifest/test-only-all/por_geo_manifest.json \
    -o data/work/por-geo-smoke-plan/test-only-all
python tools/por_pipeline.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-pipeline/geo-smoke-all \
    --plan data/work/por-geo-smoke-plan/test-only-all/por_pipeline_plan.json
```

All eight archives were accepted and all 29 GEO blocks decoded. The pipeline
emitted 29 distinct `TG...` designs with 29 `GEO*.DAT` files; every design
passed parse, entry-point, and byte-round-trip checks. The manifest records
`install.unchanged: true` and `playable: false`. This confirms the map-only
serialization/readback path for each decoded GEO block; it does not validate
OpenUA runtime loading, movement, or any authentic area mapping. Output is
under ignored `data/work/`.

## Scope and housekeeping

The smoke-plan adapter itself does not read the install, decode GEO data, or
run the pipeline; it only translates a validated manifest into a pipeline
plan. The retail run exposed and fixed a relative-output cleanup bug in
`tools/por_pipeline.py`; the regression is covered by
`test_relative_output_path_publishes_and_cleans_staging` in
`tests/test_por_pipeline.py`. All generated run data is under ignored
`data/work/`. No commit or push was made.
