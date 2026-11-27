# P11: one design per area with the module's art sets, and the DOS check of areas 5 and 7 (T15e)

Labels: OBSERVED = seen or measured here (file or screenshot named); MEAS = a tool's output; HYPOTHESIS = not settled.

## Why

The area-5 and area-7 DOS test designs (T15d) carried the stock art-set header `HDR[4..6] = [5, 8, 1]`, the
converter's default, so DOS drew the stock wall sets there and the P5 `8X8DC` sets were never used. (T15d, MEAS.)
P11 makes every area's design from its build config, and a validator refuses any design whose header is not
`[14, 15, 16]`.

## Files

- `tools/gfx_p11_area_designs.py`: manifest from the config (identity wall bindings with the `swap` pairs,
  `art_sets` 14, 15, 16), one design per area through `tools/por_to_frua.py --manifest` (`--dax-area` = module
  area, `--frua-area` = max(area, 5), `--start` from the config), the static validator, the TEST-ONLY entry
  option (`--test-area`, `--test-entry X,Y,F`; writes `TEST-ONLY-DO-NOT-SHIP.txt` beside the design), and
  `finish_picture_variant` (the pictures step's area-2 design: renumbered, art sets, swap, start).
- `tools/gfx_build_module.py`: new step `designs` (after `pictures`; `package` does not depend on it), the
  picture variant moved to `design-pic/<area>/`, `designs-validation.json`; the build refuses on a bad header.
  `tools/gfx_build_module.json`: per-area `design` (block and start).
- `tools/gfx_p11_dos_score.py`: the D3 scorer (survey render vs DOS pane; scanned box 56,107,232,320, fixed box
  56,107,234,322; 30 per channel). Reproduces the recorded T15d numbers exactly (MEAS, `tests/test_gfx_p11_dos_score.py`).
- `tools/gfx_p11_dos_route.py`: route planner in the DOS readout frame (see below).
- `tools/por_frua_dos.py`: `prepare` writes `game\START.DAT` for the design it places, in the `dsn.set_current`
  record, and owns it (`start_dat_bytes`). Before, START.DAT was written by hand. OBSERVED: the T15e prepares
  wrote `POR5B4.DSN`, `POR7B17.DSN`, `PORSLICE.DSN` with no hand edit.
- Tests: `tests/test_gfx_p11_area_designs.py` (17), `tests/test_gfx_p11_dos_score.py` (3),
  `tests/test_gfx_p11_dos_route.py` (6), `tests/test_gfx_build_module.py` (23, two step expectations updated),
  `tests/test_por_frua_dos.py` (63, two START.DAT tests added). 106 pass together (MEAS).

## Design table (OBSERVED: `data/work/gfx-p11/validation.json`, `data/work/gfx-p11/<area>/`)

| area | design | GEO | HDR[4..6] | start (x,y,f) | wall edges checked | nibble mismatches | map bytes differ |
|---|---|---|---|---|---:|---:|---:|
| 1 | POR1B18.DSN | GEO005 | 14, 15, 16 | 7,4,S | 426 | 0 | 0 |
| 2 | POR2B20.DSN | GEO005 | 14, 15, 16 | 15,4,W | 522 | 0 | 0 |
| 3 | POR3B14.DSN | GEO005 | 14, 15, 16 | 3,6,S | 426 | 0 | 0 |
| 4 | POR4B21.DSN | GEO005 | 14, 15, 16 | 11,8,S | 434 | 0 | 0 |
| 5 | POR5B4.DSN | GEO005 | 14, 15, 16 | 8,8,S | 444 | 0 | 0 |
| 6 | POR6B1.DSN | GEO006 | 14, 15, 16 | 5,9,S | 338 | 0 | 0 |
| 7 | POR7B17.DSN | GEO007 | 14, 15, 16 | 8,8,S | 377 | 0 | 0 |
| 8 | POR8B16.DSN | GEO008 | 14, 15, 16 | 4,9,S | 488 | 0 | 0 |

- Area 3's GEO005 is byte-identical to the T14j DOS-measured reference (`data/work/gfx-T14j/dos/area-3/design-a5/POR3B14.DSN/GEO005.DAT`).
  GAME001 differs only in the 31-byte title string (MEAS).
- The validator checks: header art sets, the walls equal the converter's build of the PoR block with the manifest
  (whole map; walls only for the picture variant), each wall edge's low nibble against the PoR slot through the
  manifest, the start area byte, and the entry record. Rerun gives identical bytes (MEAS).
- The area-2 picture variant (`data/work/gfx-p11-build/design-pic/2/POR2B20.DSN`) had stock sets `[5, 8, 1]`, no
  swap and an unbound start before this change; it now passes the wall-only check (MEAS). Its events are not
  DOS-checked (HYPOTHESIS: unchanged by P11).

## DOS check of areas 5 and 7 (D3b, T15e; OBSERVED)

Scores are percent of the 88x88 pane within 30 per channel against the PoR survey render of the same key
(`data/work/por-survey/synth-area5-GEO5_4` with sets 24/24/1 and spill; `synth-area7-GEO7_17` with sets 7/8/23).
The survey render is a model of the PoR view, not a PoR capture.

| cell (x,y,f) | how reached | T15d scanned / fixed | T15e scanned / fixed | screenshot |
|---|---|---|---|---|
| area 5, 0,5 W | walked from 8,8 S | 44.94 / 43.84 | **98.86 / 94.68** | `data\work\frua-dos-shots\T15e\A05-S5real-0-5-W.png` |
| area 5, 4,10 S (control) | walked from 0,5 W | 30.13 / 29.34 | 39.53 / 36.39 | `...\T15e\A07-S5real-4-10-S-retry.png` |
| area 5, 2,0 W | TEST-ONLY entry | 72.40 / 71.37 | **99.92 / 97.42** | `...\T15e\B01-test5a-entry-2-0-W.png` |
| area 5, 9,0 W | walked from 2,0 W | 50.09 / 50.23 | **99.92 / 97.51** | `...\T15e\B04-test5a-9-0-W-retry.png` |
| area 5, 14,2 W | TEST-ONLY entry | 41.08 / 40.70 | **98.99 / 94.54** | `...\T15e\C01-test5b-entry-14-2-W.png` |
| area 5, 14,3 E | walked from 14,2 W | 61.79 / 60.82 | **99.92 / 97.70** | `...\T15e\C02-test5b-14-3-E.png` |
| area 7, 7,4 S | walked from 8,8 S | 80.49 / 79.03 | 95.82 / 89.50 | `...\T15e\D02-area7-7-4-S.png` |
| area 7, 6,9 S | walked | 62.50 / 60.82 | 98.22 / 76.38 | `...\T15e\D03-area7-6-9-S.png` |
| area 7, 10,4 N | walked | 84.32 / 82.33 | 97.42 / 91.63 | `...\T15e\D04-area7-10-4-N.png` |
| area 7, 8,1 S | walked | 57.81 / 57.52 | 96.64 / 79.96 | `...\T15e\D05-area7-8-1-S.png` |
| area 7, 14,4 N | TEST-ONLY entry | 47.47 / 46.81 | 97.68 / 79.40 | `...\T15e\E01-test7-entry-14-4-N.png` |

- The 98% bar (on the scanned box, as the earlier T14 figures) is met for area 5 except the control (the control is expected low: the engine model predicts 0.40
  for 4,10 S, T15 P5; DOS gives 0.395; HYPOTHESIS that this is the model's known gap, not a new fault).
- Area 7: four of five cells are below 98% scanned (95.8 to 97.7). The fixed box is lower than the scanned box on
  every cell, so the pane position is not exact (MEAS: the same offset appeared in T15d).
- Diagnosis (one cell only): `tools/gfx_a2b_view_diff.py` on 7,4 S (`data/work/gfx-T15e/diag-area7/report.json`):
  the engine model (`as_built`) matches the DOS pane at 86.6% (fixed-bottom 91.6%), with its mismatch in the
  grey wall classes 170,170,170 and 85,85,85 (HYPOTHESIS: the model's grey pieces are wrong for this view, or
  the PoR survey and the model differ there). The second view in that run used the same capture letter and is
  not valid. Cells 8,1 S, 10,4 N, 14,4 N and 6,9 S were not diagnosed.
- Area 5 looks: DOS draws the flat grey walls at 2,0 W, 9,0 W and 14,2 W, and the wood door at 14,2 W, with the
  survey's cyan sky (OBSERVED on the screenshots).

## Stops and backups (6 of 6 used, each preceded by a backup and a message)

1. PID 21716 (area-2 restore window) -> `data\work\frua-dos-backup-T15e`
2. PID 21576 (area 5 real design) -> `-r2`
3. PID 34176 (area 5 TEST 2,0 W design) -> `-r3`
4. PID 11252 (area 5 TEST 14,2 W design) -> `-r4`
5. PID 13244 (area 7 real design) -> `-r5`
6. PID 45828 (area 7 TEST 14,4 N design) -> `-r6`
Final restore: PORSLICE from `data/work/gfx-T15d/porslice-final`, area-2 8X8DC (38504021) and BACK (e3b8) from the
first backup. Hashes OBSERVED after restore: 8X8DC 38504021, BACK e3b8, DUNGCOM d3b1eaa7, GEO010 63ef63de,
START.DAT e2c1edc5. Window left RUNNING: **PID 24804** (dosbox-x.exe, checked with tasklist).

## Route planning: the PoR planner did not match DOS

`tools/por_slice_route.py` planned routes on its own frame. Its route for 0,5 W from the start ended at **3,4 N**
in DOS (OBSERVED, `A02`; the same-route replan `A03` also stayed at 3,4 N). The DOS-frame planner (`tools/gfx_p11_dos_route.py`) walked every leg above; its frame
was checked by probe moves (OBSERVED: left+up from 3,4 N gave 2,4 W; N wall e3 blocked a forward move).
Two DOS facts it does not model: a secret door announces "A SECRET DOOR!" and swallows the next key (OBSERVED
at 9,1 W, `B02`); and a long key burst can leave the readout one cell short (re-plan from the readout).

## Open

- Area-7 cells under 98% (above), and the one-cell diagnosis.
- The picture variant's events and PIC bindings in DOS (not run).
- Full-size areas 1 and 4 (the build keeps cropped; unmeasured as full).
- The control 4,10 S is a model-gap check, not a pass.
