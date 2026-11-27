# Pool of Radiance game module: all 29 GEO blocks in one design (T12.1)

Status: TIER A ONLY. playable: false. tier_c: not-run. Tier A is the loader-equivalent host
check on the written bytes (tools/por_dsn_load_smoke.py). Nothing here loads the design in
OpenUA, runs the 68k engine, or shows that any area looks or plays like the original.

## What it is

`tools/por_game_module.py` writes ONE FRUA design folder, `PORGAME.DSN/`, holding all 29
blocks of GEO1.DAX..GEO8.DAX as FRUA areas. It is the multi-area counterpart of the one-area
Tier A generator `tools/por_to_frua.py`, and it reuses that module's helpers rather than
copying them:

- `por_to_frua.read_source_block` (decode one TOC block through `por_map`)
- `por_to_frua.check_start_cell`, `build_area` (through `por_map.build_openua_geo`)
- `por_to_frua.edge_rule_counts`, `slot_counts`, `wall_line`, `walldef_summary`, `ecl_summary`
- `por_to_frua.check_outdir`, `parse_start`, `Refusal`, `sha256_hex`
- `por_dsn_load_smoke.validate_folder` (folder-level loader checks, run once)
- `por_game001.parse_game001`, `dsn.Design`, `geo.Geo`

`por_to_frua.verify_folder` is not called. It is written for one GEO file and requires the
folder to hold exactly GAME001 plus that one file. The per-area read-back here uses the same
check ids (`geo-round-trip`, `geo-matches-built`, `start-readback`) and the same rules.

## Usage

```sh
python tools/por_game_module.py --install "G:\Games\Pool of Radiance" --out data\work\por-game-module\run1
python tools/por_game_module.py --install DIR --out data\...\NEW --start 15,4,6   # default 15,4,6
```

- `--install` is the Pool of Radiance folder or its `POOLRAD` subfolder. Read only.
- `--out` must be a new or empty folder, must lie inside a folder named `data`, and must not
  lie inside the install. Anything else is refused before any write.
- `--start X,Y,F` sets the start cell for the start area (FRUA area 10). Default `15,4,6`
  (column 15, row 4, facing W). X and Y are 0..15; F is 0, 2, 4 or 6.
- `--observed-events` (off by default) adds the observed-text message events of GEO2/20 (area 10)
  and GEO1/18 (area 5). See the next section.
- `--wall-manifests DIR` (off by default) applies the per-area wall manifests of
  `tools/por_wallset_match.py` to the walls. Automatic suggestions, not visually verified.
  See the wall-manifest section.

```sh
python tools/por_game_module.py --install "G:\Games\Pool of Radiance" --out data\work\por-game-module\run-events --observed-events
python tools/por_game_module.py --install "G:\Games\Pool of Radiance" --out data\work\por-game-module\run-walls --observed-events --wall-manifests data\work\por-wallset-match\manifests
```

Exit codes: 0 tier-a pass, 1 tier-a fail (everything is written and the failing checks are
named), 2 refusal (nothing written).

## Observed-text events (`--observed-events`)

Adds the message events that `tools/por_observed_events.py` (GEO2/20, area 10: 18 events) and
`tools/por_observed_events_a1.py` (GEO1/18, area 5: 2 events) build for their one-area designs.
Both tools' decide/convert steps, their event and STRG writers (through `por_text_event`) and
their GEO checks are called by import; the only change to those tools is that the steps were
lifted into functions (`decide_values`, `convert_values`, `geo_event_checks`). Their outputs and
tests are unchanged.

- **Tables.** The default table JSONs of each tool, read only:
  `data/work/por-observed-text-table/observed-text-table.json` (GEO2/20) and
  `data/work/por-observed-text-table-a1/observed-text-table-a1.json` (GEO1/18). They regenerate
  from `data/work/por-text` with `python tools/por_observed_text_table.py --install <POOLRAD> --with-oos`
  (GEO2/20; `--with-oos` is needed, a run without it gives different bytes) and
  `python tools/por_observed_text_table_a1.py --install <POOLRAD>` (GEO1/18). Both regenerate
  byte-identical on this machine. A missing table is `ObservedInputMissing`, a named refusal;
  nothing is written.
- **Start.** The start cell (area 10) is refused when an event hooks it (the event tool's
  `--allow-hooked-start` policy is not offered here).
- **Labels.** Every event is `observed-only` (the value-to-string pair is an observation from live
  probes) and `hypothesis` (the event id to ECL mapping and the cell placement are not
  established). Nothing was loaded or run by OpenUA.
- **Loss report.** Per area 5 and 10: events added, nonzero plane-2 cells hooked and not hooked,
  every not-hooked value with its reason (generic-only, no ok walk, conflict, entry event,
  observed only in a failed record, entry-masked only, no text observed, size). The entry event
  (value 128, area 5) is listed, never hooked. The cell accounting must close (hooked + not hooked
  = nonzero); the module refuses otherwise.
- **Checks.** `obs-*`: the event tool's GEO checks against the module's no-event base (`obs-base-round-trip`
  replaces the event tool's base-tier-a), `obs-strg-refs-exist` (every event's text id names an
  existing STRG slot holding that event's text), `obs-hooks-read-back`, `obs-cell-accounting`,
  `obs-entry-cells-unhooked` (area 5).
- **Output.** Without the option, the output is byte-identical to a run without it (the design, the
  report and the sidecar; checked). With it, the sidecar gains `observed_events` and a status line
  says so.

Real run (this machine, 2026-11-25): area 10 18 events, 141 of 158 nonzero cells hooked, 17 not
hooked; area 5 2 events, 2 of 179 hooked, 177 not hooked; tier-a pass (27 `obs-*` checks, all pass).

## Area-entry values (slice option, T12.21)

`generate(..., area_entry_values=...)` (the slice passes `(128,)`; the command line does not expose it, and the default is empty) lists observed values of GEO2/20 (area 10) that get **no per-cell hook**. For those values the event tool's own `convert_values` is given a decision of `area-entry-text`, so it writes no event and no hook for them. Their cells are listed in the observed record's not-hooked list with the reason `area-entry-text`, the detail `observed on re-entry; area-entry reading is a hypothesis; a one-time or flag-gated per-cell message is not excluded. No per-cell hook is written for this value.`, and the list of PoR cells (`cells_por`).

- **Why.** The walk on the original (docs/por-route-live.md) stepped on six arrivals on four value-128 cells and saw nothing. The slums text appeared on re-entering the area through the gateway. So value 128 is read as the area-entry text, observed on re-entry; the reading is a hypothesis, and a one-time or flag-gated per-cell message is not excluded.
- **Event slots.** Value 128's event is not written, so the other events move up one slot (17 events on area 10, not 18). The slice's text for the west return (the slums text) is written by the slice as a passage arrival text (see docs/por-slice-build.md).
- **Check.** `obs-area-entry-unhooked` (written bytes): none of the listed cells carries a hook byte. It is present only when a value is listed; without the option it is not in the output.
- **Default unchanged.** Without the option the output is byte-identical to the earlier `--observed-events` run (32 files, sha256 compared on 2026-11-25, T12.21): 18 events on area 10, 141 hooked cells, 17 not hooked, as before.
- **Real install with the option:** 17 events, 125 cells hooked, 33 not hooked (16 of them area-entry); `obs-area-entry-unhooked` passes.
- **Tests:** `tests/test_por_game_module.py` gained 6 tests (5 synthetic: the default is empty, the marking and annotation, the check passing and failing on a hooked cell; 1 real-install test with the option and one default run, which run only with `OPENUA_POR_INSTALL` and the tables). Without the retail variables the file gives 39 passed, 6 skipped; with them 45 passed.

## Wall manifests (`--wall-manifests`, T12.7b)

`--wall-manifests DIR` reads `DIR/area-N.json` for PoR area N (N = GEO number 1..8) in the format
`tools/por_to_frua.py --manifest` accepts, and applies each GEO's manifest to the walls of every block
of that GEO. The manifests are the automatic suggestions of `tools/por_wallset_match.py` (T12.7a,
`docs/por-wallset-match.md`). **Label: automatic suggestion, not visually verified.** Nothing here
was loaded in OpenUA, DOSBox-X or Hatari.

- **Keys.** `wall_bindings` is required. The optional `art_sets` key (T12.17) is read as well: `[A, B, C]`
  sets HDR[4..6] of that GEO (see the art-sets bullet below). A `start` key is refused, even with a valid
  value, and so is a manifest without `wall_bindings`. The binding checks are `por_to_frua.load_manifest`'s own, and the
  binding is applied by `por_to_frua.build_area` (through `por_map.build_openua_geo`). Nothing is
  re-implemented here.
- **Refusals (nothing written).** DIR is missing or not a folder; DIR holds no `area-N.json`; a file is
  named `area-9.json` or `area-01.json` (N must be a GEO number, in the canonical name); a manifest is
  not JSON, not an object, or has a slot outside 1..15 or a nibble outside 1..15.
- **No manifest for a GEO.** It keeps the identity mapping (each PoR slot keeps its number) and is
  listed as such. In the run below the manifests cover GEO 1, 2, 3, 4, 6 and 8. GEO 5 and GEO 7 have
  none (areas 16..20 and 24..27): identity.
- **Hypothesis.** Each manifest was derived from one block per area. Applying it to every block of its
  GEO is a hypothesis. So is the set-to-block assignment behind the manifests (`docs/por-wallset-match.md`
  U1, U2). The report says so for every area.
- **Many-to-one.** Several PoR slots can map to one nibble (`docs/por-wallset-match.md` U6). GEO 8's
  manifest maps slots 1, 2, 4, 5 and 6 all to nibble 8, for example.
- **Checks, per area, on the written GEO.** Each is compared with the same block decoded with no
  manifest, in memory (the run without manifests, built with the same `--observed-events` setting).
  - `walls-mapped`: every wall side (256 cells x N, E, S, W) has the low nibble that the manifest maps
    its source slot to (the slot itself without a manifest; 0 for an open side), and the high nibble
    (the door attribute) of the no-manifest run.
  - `walls-other-bytes`: HDR, ENCR, STRG and the cell bytes 4..5 (special and zone/flags) are equal to
    the run without manifests.
  - `walls-art-sets`: HDR[4..13] is `dsn.ART_BLOCK`, and each nibble's group names the set it refers to
    (group 0 = set 5, group 1 = set 8, group 2 = set 1). With an `art_sets` key, HDR[4..6] must equal
    that key and HDR[7..13] must be `dsn.ART_BLOCK[3:]`; each nibble's group names the key's set. The
    check lists the nibbles each area uses.
- **Art sets (`art_sets`, T12.17, optional).** `"art_sets": [A, B, C]` in a GEO's manifest writes HDR[4..6]
  of every block of that GEO: group 0 = A, group 1 = B, group 2 = C (the FRUA wall-set ids the engine
  loads into Wall1..3). Each id is 1..16 and the three must be distinct (`por_to_frua.check_art_sets`).
  A manifest without the key keeps HDR[4..6] = 5, 8, 1, byte for byte. Only the wall header bytes 4..6
  change: `walls-other-bytes` skips them when the GEO has `art_sets`, and `walls-art-sets` checks them.
  The sidecar and report show `art_sets` only for GEOs whose manifest has the key. The choice is an
  automatic suggestion from `tools/por_wallset_match.py --choose-art-sets` (docs/por-wallset-match.md
  section 2b), not visually verified; playable stays false.
- **Report.** `loss-report.md` gets a `Wall manifests` section: the label, the folder, and per GEO the
  manifest path, its sha256, slots mapped, blocks, status and bindings. Each block line names its GEO's
  manifest and how many of its bound slots the block uses. The sidecar gains `wall_manifests` with the
  same data per GEO and per area. Paths are repo-relative, or `(outside the repository)/<file>`.
- **Combines with `--observed-events`.** The observed-text events are written into the mapped GEO bytes
  (the event tools convert the block as built, so they carry the manifest's walls). Their checks are
  unchanged, and `walls-other-bytes` confirms that the events did not alter any wall.

### T12.17 verification (2026-11-25)

- Default module (no wall option) and `--wall-manifests` with the existing `data/work/por-wallset-match/manifests`:
  byte-identical to the outputs from before the `art_sets` change (every file in each folder). The
  `por_to_frua` default and old-manifest outputs for areas 1, 2, 3, 4, 6, 8 are byte-identical too.
- `--wall-manifests data/work/por-wallset-match-sets/manifests` (chosen sets): tier-a pass; all 29
  `walls-art-sets` pass; the written HDR[4..6] of each GEO equals its manifest's `art_sets`.
- `tools/por_slice_build.py --wall-manifests data/work/por-wallset-match-sets/manifests` into
  `data/work/por-slice/run-sets`: verdict pass, every gate pass (`gate wall art` included), in a run made
  before `tools/por_slice_build.py` was edited again. The file now fails at import (`NameError: START_AREA`
  at line 108, used before line 119 assigns it), so the slice build and its tests cannot run until that
  file is fixed. This change did not touch it.
- Tests, owned files (`tests/test_por_wallset_match.py tests/test_por_to_frua*.py
  tests/test_por_game_module*.py`): without the retail variables, 182 passed, 11 skipped; with
  `OPENUA_POR_INSTALL` and `OPENUA_FRUA_DOS` set, 193 passed. Before the change, the same files plus
  `tests/test_por_slice_build.py` gave 173 passed, 10 skipped; with that file's 22 passed and 1 skipped,
  the total is 204 passed, 12 skipped, and with the retail variables 216 passed (the slice file passed
  in that earlier run).

### Real run (this machine, 2026-11-25)

Command (the manifests are git-ignored under `data/work/por-wallset-match/manifests/`):

```sh
python tools/por_game_module.py --install "G:\Games\Pool of Radiance\POOLRAD" --out data\work\por-game-module\run-walls --observed-events --wall-manifests data\work\por-wallset-match\manifests
```

Result: exit 0, `tier-a: pass`, 29 of 29 areas pass, `playable: false`, `tier_c: not-run`. Nothing
was loaded or viewed in any engine.

- Checks: 296 in all, all `pass` or `not-claimed` (the non-start areas claim no entry point). Of these,
  87 are `walls-*` (29 areas x 3, all pass) and 27 are `obs-*` (all pass).
- Manifests read: GEO 1 (area-1.json, 15 slots), GEO 2 (area-2.json, 15), GEO 3 (area-3.json, 15), GEO 4
  (area-4.json, 15), GEO 6 (area-6.json, 15), GEO 8 (area-8.json, 10). GEO 5 and 7: identity.
- Wall sides that carry a nibble other than their source slot: 8,303 of 29 x 1,024 = 29,696 sides.
  The 20 blocks in GEOs 1, 2, 3, 4, 6 and 8 each change 238 to 550 sides. The 9 blocks of GEOs 5 and 7
  change none.
- Repeat run into `run-walls-repeat`: byte-identical (32 files).
- Default (no wall option): byte-identical to the output from before this change (32 files), and the
  `--observed-events`-only output too (32 files). Both compared by sha256.

## Outputs (deterministic: no timestamps, no absolute paths)

- `OUT/PORGAME.DSN/GAME001.DAT` and `GEO005.DAT`..`GEO033.DAT`: the design folder (29 GEOs).
- `OUT/loss-report.md`: area number map, engine-restriction check, per-area conversion and loss,
  design-level and per-area checks, files with sha256.
- `OUT/por-game-module.json`: sidecar with the area map, per-area status and checks, design
  checks, files, `playable: false`, `tier_c: not-run`. With `--wall-manifests` it gains `wall_manifests`.

Two runs with the same install and `--start` are byte-identical (checked, see the tests).

## Area numbering (deterministic)

The numbering is fixed in code (`MODULE_TABLE` in the tool), not read from TOC order, so a
reorder of the install cannot change a number. The install is also checked: each GEO's TOC must
list exactly the block ids the table was built from, or the run is refused.

**FRUA area = 5 + position in `MODULE_TABLE`**, where the table is sorted by (PoR GEO number,
TOC block id).

| FRUA area | PoR source | block id |
|---:|---|---:|
| 5, 6, 7 | GEO1 | 18, 24, 31 |
| 8, 9, **10**, | GEO2 | 9, 15, **20 (start)** |
| 11, 12 | GEO3 | 0, 14 |
| 13, 14, 15 | GEO4 | 2, 10, 21 |
| 16..20 | GEO5 | 3, 4, 5, 6, 7 |
| 21, 22, 23 | GEO6 | 1, 25, 28 |
| 24..27 | GEO7 | 17, 22, 23, 26 |
| 28..33 | GEO8 | 13, 16, 27, 29, 30, 32 |

The file for area N is `GEO<NNN>.DAT` (three digits). The start area is GEO2 block 20 = FRUA
area **10**.

### Why the start is area 10, not 2

The brief said "area 2 block 20 keeps a stable number and is the start area". The number 2 in
"area 2" is the PoR GEO number. Used literally as the FRUA area number, it would start the party
in the engine's **overland** mode. boot.c `jt948` (per
`docs/por-save-geo-join-runtime-2026-11-18.md`) takes levels below 5 through the overland
command path and levels 5 and up through the dungeon path. So every area here is numbered 5 or
up, and none of 1..4 is used. The start is area 10, its stable FRUA number. If the owner wants
a different stable number, change `MODULE_TABLE` and the tests together.

## Engine restrictions checked

- Count: 29 of the design cap of 40 areas (dsn/por_to_frua allow 1..999; the engine addresses
  0..255 through `jt127`'s `(unsigned char) num`, `por_dsn_load_smoke.ENGINE_MAX_AREA`). All
  areas are within 0..255.
- Overland vs dungeon: areas 1..4 are overland. None is used. The start area 10 is in the
  dungeon range (5 and up). The dungeon-mode threshold is cited from the boot.c comment and
  the mapping doc (Q12); it is not established by a test here.
- The engine loader reads one GEO per area number. The design holds no transitions, so no area
  refers to another.

## What is converted and what is lost (per area)

**Converted**: the 16x16 wall geometry (4 edges per cell, through `por_map`'s edge rules). Door
flags follow `por_map`'s default rules: flag 1 maps to an auto-door, and flags 2 and 3 both map
to passability 15 (locked). Flag 3 is unresolved. Also converted: the start cell on area 10 only.

**Not converted (LOST, stated per area in the loss report)**

- **Wall art**: not emitted (option A, as `por_to_frua`). Every PoR wall slot is an unverified
  binding. HDR[4..13] is `dsn.ART_BLOCK`, so walls show FRUA stone and wood. With
  `--wall-manifests`, the slots are mapped to those nibbles by the manifests (automatic suggestions,
  not visually verified).
- **Events**: no ECL event is written (ENCR is empty). The ECL archive is per GEO, so its counts
  are shared by all blocks of that GEO. Which ECL block belongs to which map is not established.
  With `--observed-events`, areas 5 and 10 get the observed-text events above and nothing else.
- **Strings**: none written (STRG is empty), except the observed-text strings with `--observed-events`.
  The text codec is unaccepted.
- **Monsters and encounters**: no monster decoder in the repo.
- **Transitions**: none. No Passage event is written, so no PoR transfer is mapped.
- **Items, treasure, shops, music**: not converted.
- **Plane-2 descriptor**: not mapped; its non-zero cells are counted as LOST per area.
- **Party and economy**: GAME001 holds `dsn.Design` writer defaults (XP 15000, platinum 100,
  equipment 2), not PoR values.
- **Overrides**: none by default; only `--start`. With `--wall-manifests`, the `wall_bindings` of each
  GEO's manifest (see that section), and no start override.

## Checks

Design level (run once on the folder): the `por_dsn_load_smoke` checks (folder name, GAME001
present, bytes 48-49, start area nonzero, GEO files present, start GEO present, addressable,
exact size, container parse), `game001-readback` (start area 10, entry 1, title), and
`files-exact` (GAME001 plus exactly 29 GEO files).

Per area (read back from the written bytes): `geo-round-trip` (Geo.parse then build reproduces
the file), `geo-matches-built` (file equals the in-memory build), and `start-readback` (PASS on
the start area, `not-claimed` on the others, since they claim no entry point). With
`--wall-manifests`: `walls-mapped`, `walls-other-bytes` and `walls-art-sets` for each area (see the
wall-manifest section).

## Limits (open)

- Tier A only. Nothing here runs the engine or shows a loaded area. Tier C is not run.
- The start cell (15,4) and the placement (source x -> row, source y -> column) are the
  converter's one-route transpose fit, not independently validated.
- Start-area mode (dungeon, 5 and up) rests on a boot.c comment and the mapping doc; Q12 in
  `docs/por-frua-target-mapping.md` stays open.
- Art, events, strings and monsters are all lost (see above). Walls use FRUA's root art.
- Observed-text events (with the option) rest on the event tools' observations: one or two ok walks
  for some values (flagged thin), and the cell hook is placement by plane-2 value alone.
- Wall manifests (with the option): automatic suggestions, not visually verified. The set-to-block
  assignment is a hypothesis, and applying one manifest to every block of its GEO is one too.
- The retail test (`tests/test_por_game_module.py`) runs only when `OPENUA_POR_INSTALL` names the
  install. Without it, the suite runs on synthetic installs only.

## Tests

`tests/test_por_game_module.py`: numbering invariants, synthetic generation (29 areas, start at
10, entry readback, per-area checks, sidecar and report flags), refusals (out inside install,
out outside `data`, out not empty, TOC drift, start out of grid or enclosed, bad facing, CLI
exit 2), tamper detection (GAME001 and a truncated GEO), determinism, and the install being
unwritten. The retail test runs when `OPENUA_POR_INSTALL` is set.

Observed-text events: off by default (no keys, no text); a missing table, a table of another
schema and a table whose census disagrees with the install are each refused by name. With the
retail install and the two tables present: the counts above, tier-a pass, labels and path-free
outputs, every written hook reading back to its string, and a start on a hooked cell refused.
These run only when `OPENUA_POR_INSTALL` is set and the tables are on disk.

Wall manifests: `tests/test_por_game_module_walls.py` (39 tests: 37 synthetic, 2 real-data; T12.17 added
10 for `art_sets`: the header written to every block of its GEO, the header-only change against the same
bindings without it, five refusals by file name, the report and sidecar fields, a header that disagrees
with its manifest failing `walls-art-sets`, and byte-identical reruns). The
synthetic ones cover the refusals (each writes nothing), the mapping against an independent
no-manifest run (every block of the GEO, zone/flag bytes unchanged), identity for a GEO with no
manifest, the HDR art bytes, the report and sidecar fields (path, sha256, slots, label), path-free
outputs, two byte-identical runs, the CLI (exit 2 on refusal), and tamper detection (a wrong nibble,
a changed zone/flag byte and a changed HDR art byte each fail the matching check). The two real-data
tests run only when `OPENUA_POR_INSTALL` is set and `data/work/por-wallset-match/manifests` exists.

Run (both ways, as required):

- without `OPENUA_POR_INSTALL`: `207 passed, 7 skipped` (`python -m pytest tests/test_por_game_module*.py
  tests/test_por_observed_events*.py -q -p no:cacheprovider`);
- with `OPENUA_POR_INSTALL=G:/Games/Pool of Radiance`: `214 passed`.
