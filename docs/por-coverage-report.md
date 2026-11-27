# Pool of Radiance M6 coverage report (per area)

**Status: M6 COVERAGE REPORT (T12.24). `playable: false`, `tier_c: not-run`. M6 gate (a documented playable route through the whole game): NOT MET.**

Date: 2026-11-26. Plan: [por-conversion-plan.md](por-conversion-plan.md). Sibling notes: [por-coverage-matrix.md](por-coverage-matrix.md) (install inventory) and [por-opcode-coverage.md](por-opcode-coverage.md) (opcode table).

This note says what the built slice design holds for each of the 29 areas, where each number comes from, and what is not converted. It is a report. Nothing here was played, run in OpenUA, or run in DOSBox-X. No area is shown to be playable, and no event, transition or monster is verified at runtime.

Evidence labels used below: `verified-on-original` (none in this note), `reproduced-from-captures` (none), `hypothesis`, `self-check` (the tool or the slice build checks its own bytes or files), `contradicted` (none), `inconclusive`, `not-run`.

## Purpose

To give one per-area view of the M6 conversion state: which GEO area is in the design, which of its cells and event slots carry a placement, how sure each placement is, and what is still missing. The report does not decide anything. A missing input prints `no evidence`, never `0` and never `done`. In this run every input was present (see Inputs in the tool's output), so `no evidence` appears only where a join or sidecar record does not exist.

## Command used

```
python -I tools/por_coverage_report.py --out data/work/por-coverage-report
```

Run from the repo root on 2026-11-26. Every input used its default:

- slice build: `data/work/por-slice/run-corrected-sets` (design `final/PORSLICE.DSN`, manifest `module/por-game-module.json`);
- opcode and monster inputs: `data/work/por-opcode-coverage/run1`, `data/work/por-monster-area-map/run1`;
- transitions, wall-set match, plane-2 census: `data/work/por-transitions`, `data/work/por-wallset-match-sets`, `data/work/por-plane2-census`.

The tool exited 0 and printed `playable: false; M6 gate: not met`.

Slice folder note: [por-conversion-plan.md](por-conversion-plan.md) (T12.10) names `data/work/por-slice/run1/final/PORSLICE.DSN` as the M4 slice. The tool's default is `run-corrected-sets`, which is the folder this report reads. A `run1` design also exists on disk. The two were not compared byte by byte, so this note reports the `run-corrected-sets` numbers only.

Outputs (under `data/`, git-ignored, not committed):

- `data/work/por-coverage-report/por-coverage-report.json` (schema `openua.por-coverage-report` v0);
- `data/work/por-coverage-report/por-coverage-report.md` (the table below is copied from it).

## Per-area M6 table

Copied verbatim from the tool's markdown output (its Table A). Table B (ECL join, opcode and monster counts per framing) stays in the tool's markdown file and is not repeated here.

Events: status counts per category; obs = observed, hyp = hypothesis, no ev = no sidecar evidence. Hooked cells: msg/cmb/psg/oth by event type, dangling = special byte with no event slot.

| FRUA area | GEO file | block | start | plane-2 nonzero | hooked cells | events | wall-set manifest | transitions cand / emitted | design passage |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 | GEO005.DAT | 18 | - | 179 | 2 (msg 2 / cmb 0 / psg 0 / oth 0 / dangling 0) | message 2 [hyp 2] | present | 12 / no evidence | 0 |
| 6 | GEO006.DAT | 24 | - | 168 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 3 / no evidence | 0 |
| 7 | GEO007.DAT | 31 | - | 169 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | no evidence / no evidence | 0 |
| 8 | GEO008.DAT | 9 | - | 144 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 18 / no evidence | 0 |
| 9 | GEO009.DAT | 15 | - | 151 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 2 / no evidence | 0 |
| 10 | GEO010.DAT | 20 | yes | 158 | 126 (msg 118 / cmb 7 / psg 1 / oth 0 / dangling 0) | message 17 [hyp 17]; combat 2 [hyp 2]; passage 1 [hyp 1] | present | 13 / 1 | 1 |
| 11 | GEO011.DAT | 0 | - | 92 | 9 (msg 8 / cmb 0 / psg 1 / oth 0 / dangling 0) | message 4 [hyp 4]; passage 1 [hyp 1] | present | 8 / 1 | 1 |
| 12 | GEO012.DAT | 14 | - | 170 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 10 / no evidence | 0 |
| 13 | GEO013.DAT | 2 | - | 147 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 10 / no evidence | 0 |
| 14 | GEO014.DAT | 10 | - | 212 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 10 / no evidence | 0 |
| 15 | GEO015.DAT | 21 | - | 132 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 11 / no evidence | 0 |
| 16 | GEO016.DAT | 3 | - | 156 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 2 / no evidence | 0 |
| 17 | GEO017.DAT | 4 | - | 134 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 8 / no evidence | 0 |
| 18 | GEO018.DAT | 5 | - | 164 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 1 / no evidence | 0 |
| 19 | GEO019.DAT | 6 | - | 142 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 3 / no evidence | 0 |
| 20 | GEO020.DAT | 7 | - | 77 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 3 / no evidence | 0 |
| 21 | GEO021.DAT | 1 | - | 79 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 25 / no evidence | 0 |
| 22 | GEO022.DAT | 25 | - | 255 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 13 / no evidence | 0 |
| 23 | GEO023.DAT | 28 | - | 112 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 21 / no evidence | 0 |
| 24 | GEO024.DAT | 17 | - | 122 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 6 / no evidence | 0 |
| 25 | GEO025.DAT | 22 | - | 256 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 0 / no evidence | 0 |
| 26 | GEO026.DAT | 23 | - | 256 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 0 / no evidence | 0 |
| 27 | GEO027.DAT | 26 | - | 152 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | absent | 41 / no evidence | 0 |
| 28 | GEO028.DAT | 13 | - | 256 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 6 / no evidence | 0 |
| 29 | GEO029.DAT | 16 | - | 40 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 7 / no evidence | 0 |
| 30 | GEO030.DAT | 27 | - | 256 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 18 / no evidence | 0 |
| 31 | GEO031.DAT | 29 | - | 135 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | 11 / no evidence | 0 |
| 32 | GEO032.DAT | 30 | - | 183 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | no evidence / no evidence | 0 |
| 33 | GEO033.DAT | 32 | - | 93 | 0 (msg 0 / cmb 0 / psg 0 / oth 0 / dangling 0) | none | present | no evidence / no evidence | 0 |

### What the columns mean and where the evidence comes from

| Column | Meaning | Source | Label |
| --- | --- | --- | --- |
| FRUA area | module area number (one row per area, 29 rows) | `module/por-game-module.json` `areas` | self-check (manifest) |
| GEO file | design file `PORSLICE.DSN/GEO<area>.DAT` (named by area number) | the built design folder | self-check (bytes read) |
| block | block id of the area in the `GEO<g>.DAX` archive (`geo` is the archive number) | manifest `block_id` | self-check |
| start | `yes` for the start area (area 10, entry 1) | manifest `start_area` / `start_entry` | self-check |
| plane-2 nonzero | cells in the retail census block whose plane-2 byte is not 0. A count, not a hook: the meaning of plane 2 is not established | `plane2-census.json` (retail install, earlier run) | inconclusive (meaning) |
| hooked cells | design MAP cells whose special byte is not 0, by event type (msg / cmb / psg / oth), plus `dangling` (a special byte with no event slot) | the design GEO bytes | self-check (bytes); the placement itself is a hypothesis |
| events | design event slots (ENCR type not 0), each matched to a sidecar record with the same slot index. `obs` = observed, `hyp` = hypothesis, `no ev` = no sidecar record. `none` = no design slot | design ENCR table; `encounter-events.json`, `transition-events.json`, `newphlan-events.json`; module `observed_events` | hypothesis |
| wall-set manifest | `present` or `absent` for the area's file in `por-wallset-match-sets/manifests/`. Says nothing about whether the art is right | wall-set match folder | self-check (file presence only) |
| transitions cand / emitted | static candidates for the area (`por_transition_candidates.json`, unverified) / passage events the slice emitted | transition candidates; `transition-events.json` | hypothesis |
| design passage | passage events in the design for the area | design ENCR table | hypothesis |

`no evidence` in a cell means the join or sidecar for that cell does not exist (for example, no ECL script is joined for areas 7, 32 and 33). It is not a zero.

## What is NOT converted

Each claim carries its label. The tool's own "Not claimed" list is repeated in its output markdown.

- **The M6 gate is not met.** [not-run] No playable route through the game exists in the repo. `tier_c: not-run`. `playable: false` in every file the report reads.
- **No event is observed.** Every placement of a PoR event is a hypothesis. Observed event slots: 0. [hypothesis] Design event slots: 27 (area 5: 2, area 10: 20, area 11: 5), all hypothesis-labelled.
- **Hooked cells cover 3 of 29 areas.** [self-check] 137 hooked cells: area 10 has 126 (message 118, combat 7, passage 1), area 11 has 9, area 5 has 2. The other 26 areas have no design hooks.
- **Plane-2 is not converted.** [inconclusive] 4,590 non-zero plane-2 cells across all 29 areas. No cell is turned into an event or a hook by this report. For the areas that list module observed events, the report shows how many non-zero plane-2 cells are not hooked (area 5: 177, area 10: 33). For the rest, the cell-to-event mapping is not established.
- **Transitions: 2 of 262 emitted.** [hypothesis] 262 static candidates; 2 passage events emitted (both in the design: areas 10 and 11). The other 260 are not emitted and are not verified.
- **Monsters.** [hypothesis] The catalogue has 172 records: 55 mapped to a FRUA id, 117 unmapped, 0 ambiguous. Several areas list monster ids with no FRUA candidate.
- **Opcodes.** [not-run] The conservative walk completed in 0 of 26 joined blocks; the spec-menus walk completed in 0 of 26 too. Every count in Table B is `partial` and is a lower bound. `translated` means only that the converter emits FRUA message text for the instruction; it does not mean the behaviour matches the original.
- **Wall-set manifests.** [self-check] Absent for 9 of 29 areas (16, 17, 18, 19, 20, 24, 25, 26, 27); present for 20. Present means the file exists; it does not mean the wall art binds correctly.
- **ECL join.** [hypothesis] The ECL<n>.DAX block with block id b is read as the script of GEO<n> block b. No ECL script is joined for areas 7, 32 and 33 (`no evidence`).
- **Not established:** the meaning of plane 2; the wall-art binding in OpenUA; any runtime behaviour of any area; any monster stat or item.

## M6 gate

**Not met.** M6 requires a documented playable route through the whole game (the tool's docstring and the plan). This report shows per-area placements and gaps only. [not-run] No route has been played, and `playable: false` stays in every output.

## Number check

The reported values are the tool's own JSON (`summary`). The derived values come from a separate script that reads the sources directly: the module manifest, the 29 design GEO files, the plane-2 census JSON and the three sidecar JSON files. It does not import `tools/por_coverage_report.py` or `tools/geo.py`. No value was adjusted to make the two sides agree.

| Quantity | Reported (tool) | Independently derived | Match | How derived |
| --- | --- | --- | --- | --- |
| areas in the module manifest | 29 | 29 | yes | len(areas) = 29; distinct area numbers = 29 |
| GEO blocks in the slice design | 29 | 29 | yes | GEO*.DAT files in final/PORSLICE.DSN; all 12962 bytes; FORM/AMOD/HDR/MAP tags at the fixed offsets in 29 |
| non-zero plane-2 cells (all areas) | 4590 | 4590 | yes | census blocks: cells whose plane-2 value is not 0, joined by (GEO<geo>.DAX, block_id); census has 29 blocks, 7424 cells |
| hooked cells in the design (special byte != 0) | 137 | 137 | yes | MAP byte 4 != 0 over each design GEO (areas 5, 10, 11 only) |
| design event slots (ENCR type byte != 0) | 27 | 27 | yes | 100-slot ENCR table of each design GEO; per area 2 / 20 / 5 for areas 5 / 10 / 11 |
| observed event slots | 0 | 0 | yes | records labelled observed with no hypothesis marker, in module observed_events and the three sidecars: 0 |
| hypothesis event slots | 27 | 27 | yes | design slots minus observed; NOT re-joined slot by slot (the tool's slot-index join was not re-derived) |

All seven rows match. The hypothesis row is the weakest: it is the design slot total minus the observed count, and it was not re-joined slot by slot to the sidecar records. The sidecars hold 19 module records with a hypothesis marker (module `observed_events`), 2 encounter records (label `hypothesis`), 2 transition records (`mapping_label` `hypothesis`) and 4 newphlan records (`hypothesis: true`). Those record counts do not equal 27 because the module records include not-converted entries; the tool's slot-index join is what maps records to slots, and that join was not re-derived here.

## Open points

- **Index and overview.** `docs/por-tools-overview.md` has no row for `por_coverage_report` at the time of this note. `tests/test_por_tools_overview.py` still passes, because its `EXPECTED_TOOLS` list does not name `por_coverage_report`; adding a row without also adding the name to that list would break the test's row-count check. Not changed in this step.
- **Slice folder.** The report reads `run-corrected-sets` (the tool default); the plan's M4 entry names `run1`. Which one is the current design is for the orchestrator to decide.
- **Not run.** No DOSBox-X, no emulator, no OpenUA runtime. The retail install was not read in this step (the tool does not read `OPENUA_POR_INSTALL`; plane-2 counts come from the earlier census).
