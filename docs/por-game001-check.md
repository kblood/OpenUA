# Pool of Radiance pipeline output: GAME001.DAT read-back
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: read-back check only. `playable: false`.** The tool confirms that the
settings record of each map-only design written by `tools/por_pipeline.py`
matches what OpenUA's writer produces, and that it names a start area whose
GEO file exists. It does not run OpenUA or load the design.

## Why

`por_pipeline.py` round-trips every emitted GEO through `geo.py`, and checks
the entry point. It never reads `GAME001.DAT` back. That file holds the start
area (byte 48) and the 1-based start entry (byte 49). A design whose start area
has no GEO file would pass the pipeline and fail only when the engine loads it.

## Usage

```sh
python3 tools/por_game001.py -o data/work/por-pipeline/retail
```

`-o` is the folder a `por_pipeline.py` run wrote, and must hold
`por_pipeline.json`. The tool reads only that folder and writes nothing.

| Exit | Meaning |
| --- | --- |
| 0 | every design the manifest marks `ok` passed every check |
| 1 | at least one check failed; each is printed |
| 2 | refusal: no or unreadable manifest, wrong schema, or a design name outside the DSN 8.3 rule |

Designs the pipeline did not mark `ok` are reported as skipped, not checked.

## Checks

| Check | Passes when |
| --- | --- |
| `game001_size` | the record is exactly 388 bytes (`dsn.GAME_SIZE`) |
| `game001_area` | byte 48 equals the manifest's `area` |
| `game001_entry` | byte 49 is 1 |
| `area_geo_present` | `GEO<n>.DAT` exists beside it, where `n` is the start area byte 48 names |

A record of the wrong size is a refusal, not a failed check, because the other
offsets cannot be read from it.

## Evidence level

| Claim | Level | Basis |
| --- | --- | --- |
| Offsets 0, 32, 48, 49 and size 388 | matches `tools/dsn.py` `Design.game001()` | `tests/test_por_game001.py` pins the parser against the real writer |
| The check catches a start area with no GEO, a wrong entry index, a short record and a missing record | synthetic corruption | tests |
| Retail GAME001 records | **not checked**; the tool was run on synthetic installs only | none |
| The emitted design loads or walks in OpenUA | **not verified** | not run |

## Not claimed

- Whether the start area or entry is the campaign's start. The entry is still
  the plan's test position (see `docs/por-converter.md`).
- The GAME001 settings defaults (XP, platinum) are inherited from `dsn.py`
  and are not checked against PoR.

## Tests

```sh
python -m pytest tests/test_por_game001.py
```

The suite runs `por_pipeline.run` on a synthetic install, then corrupts the
emitted record in specific ways and checks which check fails. It also covers
the refusal paths, and asserts that verification leaves the output tree
byte-identical.
