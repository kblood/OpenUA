# G-ART A3: the wall sets of all PoR areas (six built, two not), with a DOS blocker for the area check

**Status: A3 BUILD and report, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** Nothing under `src/`, the retail install or
the PoR install was written. No PoR codeword typed. Nothing committed. Prior: [gfx-a2d-row0-bearing.md](gfx-a2d-row0-bearing.md),
[gfx-a2c-f1-f2.md](gfx-a2c-f1-f2.md), [gfx-wallset-build.md](gfx-wallset-build.md). Plan: [por-conversion-plan.md](por-conversion-plan.md) (A3).

Labels: **MEAS** computed by a tool on named files. **OBSERVED** read from a picture or screen. **HYPOTHESIS** not established.
**ASSUME** a value taken from the docs without a check here.

## 0. Answer in short

1. **Six of eight areas have wall sets built** (1, 2, 3, 4, 6, 8). **Areas 5 and 7 cannot be built** (MEAS, the blockers are in
   `docs/por-wallset-match.md`: WALLDEF5 block 25 is absent; ECL7 has no LOAD_PIECES occurrence).
2. **Nine distinct wall sets** cover the six areas (MEAS, hash of the 47 pieces). Areas 1 and 3 carry **identical** sets (MEAS).
3. **Distinct wall arts per area** (a wall art = one (set, facet) of ten pieces, MEAS): areas 1, 2, 3, 4 have **15** (their three
   sets are all different); areas 6 and 8 have **10** (two of their three sets are the same).
4. **Sharing** (MEAS, section 2): area 2's set 3 is area 1's set 1, area 3's set 1 and area 4's set 1. Area 2's set 1 is area 6's set 1.
   Area 6's sets 2 and 3 are the same. Area 8's sets 1 and 3 are the same (set 3 is borrowed, section 3).
5. **Every DOS FRUA set id plan fits:** the nine distinct sets take ids 10..16 (seven) and 1..2 (two), so one design could hold all
   six areas with no per-area id reuse. **HYPOTHESIS:** ids 1..9 live in the DB file (not verified; the DC ids 14..16 are verified).
6. **Pieces with no PoR source** (section 3): area 8's set 3 (47 pieces, all of the unassigned slots 11..15) and every piece of
   areas 5 and 7. For the built areas every one of the 47 pieces has a PoR cut, but 135 of 141 written pieces are **cropped** (their
   PoR region is larger than the FRUA size) and 9 are lost claims (the shared index keeps its lower facet).
7. **DOS check of one other area: BLOCKED.** Area 4 was the choice (three distinct sets, one unique to it). Its single-area design
   (`por_to_frua`) builds and passes the structural checks, but DOS stops at **"DISK READ ERROR"** on the start (position 0,0) and
   did not load in either start that reached the adventure (PIDs 7428 and 22240, section 6). Not diagnosed. Area 4 has no PoR capture; the only render uses WALLDEF blocks 1/5/9, not the
   table's 1/3/20, so it is not a usable reference either.
8. **Left running:** the A2d area-2 variant (best measured, 98.99% / 99.12% on the scanned box, 94.54% / 96.07% on the A2c box),
   DOSBox-X **PID 18796**.

## 1. Inputs and build

- Blocks per area: `docs/por-wallset-match.md` section 4 (per set, WALLDEF block; record 0 of each block, `por-wallset-match` section 2b).
  The builder takes one block per set through the new `--group-blocks B1,B2,B3` option (default: one `--block` for all sets, so the
  A1 and A2 builds are unchanged; `tests/test_gfx_a3_report.py::test_group_blocks_all_one_equals_the_a1_default`, MEAS).
- Command per area: `python tools/gfx_wallset_build.py --install "G:/Games/Pool of Radiance" --area N --block B --record 0 --group-blocks B1,B2,B3 --out data/work/gfx-a3/area-N`
- Area 8: the table has set 3 = 255 (reset), so the builder got `17,18,17`: set 3 **borrows block 17** (labelled, section 3).

| area | blocks (set 1 / 2 / 3) | source (table) | built | note |
|---|---|---|---|---|
| 1 | 1 / 3 / 5 | ECL1 block 18, conservative | yes | |
| 2 | 2 / 4 / 1 | ECL2 block 20, conservative | yes | A1 used block 1 for all three sets; A3 uses the table's blocks, so set 1 and set 2 differ from A1 (HYPOTHESIS, per-set block, U1) |
| 3 | 1 / 3 / 5 | ECL3 block 14, spec-menus | yes | identical to area 1 (MEAS) |
| 4 | 1 / 3 / 20 | ECL4 block 2, conservative | yes | |
| 5 | none | WALLDEF5 block 25 absent | **no** | MEAS (`por-wallset-match`) |
| 6 | 2 / 6 / 6 | ECL6 block 1, spec-menus | yes | |
| 7 | none | no LOAD_PIECES in ECL7 | **no** | |
| 8 | 17 / 18 / (none, borrowed 17) | ECL8 block 13, conservative | yes | set 3 borrowed |

Each build writes the usual files (`perid/8x8d1014..1016.ctl`, `build.json`, `coverage.*`, `corridor-sheet.png`). Cut counts are
the same in every area (6 exact, 135 cropped, 9 lost, 0 empty, 0 placeholders): the cut geometry does not depend on the art (MEAS).

## 2. Distinct sets, sharing and the id plan (MEAS, `data/work/gfx-a3/report/report.md`)

| area | distinct sets | distinct wall arts (facet level) | unique sets | shared with | ids (set 1/2/3) |
|---:|---:|---:|---|---|---|
| 1 | 3 | 15 | none | set 1: areas 2, 3, 4; set 2: areas 3, 4; set 3: area 3 | 10 / 11 / 12 |
| 2 | 3 | 15 | set 2 | set 1: area 6; set 3: areas 1, 3, 4 | 13 / 14 / 10 |
| 3 | 3 | 15 | none | set 1: areas 1, 2, 4; set 2: areas 1, 4; set 3: area 1 | 10 / 11 / 12 |
| 4 | 3 | 15 | set 3 | set 1: areas 1, 2, 3; set 2: areas 1, 3 | 10 / 11 / 15 |
| 6 | 2 | 10 | sets 2, 3 | set 1: area 2 | 13 / 16 / 16 |
| 8 | 2 | 10 | sets 1, 2, 3 | none | 1 / 2 / 1 |

- **Nine distinct sets**: `ea4e` (block 1, areas 1, 2 set 3, 3, 4 set 1), `b952` (block 3), `5878` (block 5), `bdbe` (block 2), `6540`
  (block 4), `c0bd` (area 4 set 3, block 20), `42f8` (block 6), `dd3b` (area 8, block 17), `2269` (area 8, block 18). The hash is over the
  47 pieces (height, width, y-bearing, pixels); "same set" means identical bytes of the pieces.
- **Id plan (HYPOTHESIS)**: the first seven distinct sets take DC ids 10..16, the last two take DB ids 1 and 2. The plan is in
  `report.json` (`id_plan`) and the manifests in `data/work/gfx-a3/report/manifests/area-N.json` (`art_sets` = the plan's ids,
  `wall_bindings` = identity 1..15).
- **Facet arts**: 15 per area for 1, 2, 3, 4 (their groups differ); 10 for 6 and 8 (two groups are the same set, so their facets repeat).
- Per-set detail: the A1 statement "the three group sets carry identical art" is true for block 1 alone; the per-set blocks of the
  table give different art (MEAS: the set hashes above).

## 3. Which pieces have no PoR source

| piece group | what it is | source | count (MEAS) |
|---|---|---|---:|
| written, exact size | cut from a PoR region of the FRUA size | PoR cut, placed and read back | 6 per area |
| written, cropped | PoR region larger than the FRUA size; rows dropped from the top, columns from the right | PoR cut, partly (the dropped rows/columns have PoR art that is not drawn) | 135 per area |
| lost claim | idx 20, 29, 38 are claimed twice: facet f at depth 8 and facet f+1 at depth -1 (f = 1, 2, 3); the lower facet keeps it, so the depth -1 piece of facets 2, 3, 4 is not written | the **winner's** PoR cut is the art; the loser's own art is not written | 9 per area |
| set 3 of area 8 | slots 11..15 are unassigned in the table (set 3 = 255) | **none** (borrowed from block 17, a placeholder, HYPOTHESIS) | 47 pieces |
| areas 5 and 7 | no WALLDEF block | none | all |
| sky and floor | the 3-D view's ceiling and floor are the backdrop picture (BACK id 8), not wall pieces | PoR colours (sky 85,255,255; floor 170,85,0, OBSERVED on the capture), one picture for every area | not a wall piece |

No built area has an empty piece or a placeholder piece, apart from area 8's borrowed set 3. The `coverage.md` of each build lists
the 150 claims one by one.

## 4. Contact sheets and manifests

- `data/work/gfx-a3/report/contact-sheet.png`: the builder's corridor sheets of areas 1, 2, 3, 4, 6 and 8 (15 slots each, EGA
  stand-in palette, A1 blit placement). Viewed (OBSERVED): areas 1 and 3 are the same picture; area 2 has the wood, blue-window and
  white-stone sets; area 4 differs from 1 only in its third set; area 6 is wood and red; area 8 is red and brick.
- Per-area sheets: `data/work/gfx-a3/area-N/corridor-sheet.png`.
- Manifests: `data/work/gfx-a3/report/manifests/area-{1,2,3,4,6,8}.json` (identity wall bindings; `art_sets` from the plan).

## 5. The area check (DOS), and why it is blocked

**Plan.** Area 4 (three distinct sets, one of them unique). Build a one-area design with `tools/por_to_frua.py --area 4 --block 21
--start 11,8,4 --manifest ...` (the start is survey pose x 8, y 11, facing S, transposed to the design's column/row: MEAS from
`data/work/por-survey/render-synth-area4-GEO4_21.json`). Splice the area-4 sets into the DC file (ids 14..16). Compare the 14,8 view
against the render. Done to the point of the start.

**What was built (MEAS):** `data/work/gfx-a3/dos/area-4/design/POR4B21.DSN` (GAME001.DAT, GEO004.DAT, loss report, manifest used;
`art_sets` 14, 15, 16 applied as HDR[4..6]); TLB `data/work/gfx-a3/dos/area-4/8X8DC.TLB` (verify ok).

**What happened (OBSERVED):**
1. The window started on the design. The menu's "CURRENT GAME DESIGN" still said PORSLICE, because `START.DAT` (work copy) named it.
   The design was selected in SELECT A DESIGN (`data/work/frua-dos-shots/T14e/14-select-design.png`, `15-area4-selected.png`).
2. The party list was empty ("NO CHARACTERS TO LOAD"): the roster `.CCH` files live in the design's SAVE folder. Copied the ten
   roster files from the PORSLICE SAVE backup (hashes checked); the list then showed GENA and the others, but only after a restart.
3. BEGIN ADVENTURING showed **DISK READ ERROR** and the position stayed at 0,0 (`data/work/frua-dos-shots/T14e/23-r4-begin-b.png`,
   `25-r5-begin-b.png`). The same thing after adding the 29 GEO files of the slice design that the design did not have (MEAS:
   the slice has GEO005..GEO033, no GEO004), and after a restart.
4. The area-2 design does not show this error. The differences we know of: GAME001 differs (the single-area build's GEO list is GEO004 only; the
   slice's module carries 29 areas, MEAS in `slice-build.json`), and the slice was built with `--door1-passability 0`, the area-4 build with the default 1. **Not tested.**

**Consequence.** No DOS view of area 4 exists. Nothing in section 2 is checked in DOS beyond area 2. The comparison the brief asks for
(PoR capture, or the render) cannot be made for area 4: there is no capture, and the render's WALLDEF is 1/5/9, not the table's 1/3/20.

## 6. DOS log of this task (OBSERVED; the stops are in `docs/gfx-a2d-row0-bearing.md` section 6)

| PID | design | result |
|---|---|---|
| 13528 | area 2, F1+F2 (before this task) | stopped; SAVE backup `frua-dos-backup-T14e` (18 files) |
| 8532 | area 2, v2 | 14,4 S/W measured |
| 40424 | area 2, v2 with ceiling 16 | identical screen to 8532 |
| 18472 | area 4 (POR4B21) | roster missing; SAVE backup `-r4` |
| 7428 | area 4 | DISK READ ERROR |
| 22240 | area 4 + slice GEO files | DISK READ ERROR; SAVE backup `-r6` (POR4B21 SAVE, 10 files) |
| 2100 | area 2, v2 (START.DAT wrong) | stuck at "PLEASE INSERT SAVE DISK"; stopped without a new SAVE backup; the PORSLICE SAVE was verified identical to `-r3` |
| **18796** | **area 2, v2, running** | 14,4 W, PID 18796 |

## 7. Files

- Tools: `tools/gfx_wallset_build.py` (`--group-blocks`, `--bearing region0`), `tools/gfx_manifest_swap.py` (new),
  `tools/gfx_a3_report.py` (new), `tools/gfx_a2c_dos_por.py` (unchanged; run with `--box`).
- Tests: `tests/test_gfx_a2d_variants.py` (16), `tests/test_gfx_a3_report.py` (10). With the gfx suite, 138 passed, 0 skipped.
- Data (git-ignored): `data/work/gfx-a3/area-{1,2,3,4,6,8}/`, `data/work/gfx-a3/report/` (report.json, report.md, contact-sheet.png,
  manifests/), `data/work/gfx-a3/dos/area-4/`.

## 8. Open items

1. **Area 4 DOS blocker (section 5)**: DISK READ ERROR at the start of a one-area `por_to_frua` design. Next: find which file or
   record the engine reads at the start (a DOS-side trace, or a diff of GAME001 against the slice's), then re-run.
2. **Ids 1..9 in the DB file** (section 2): not verified. A design with ids 1 and 2 needs a check of how the DB set is written.
3. **Per-set blocks (U1)**: the table gives a block per set; the builder reads them, but the mapping is unconfirmed.
4. **Areas 5 and 7** need a WALLDEF block or an ECL source (not in the repo).
5. **Area 8 set 3** is a placeholder; its 47 pieces have no PoR source.
