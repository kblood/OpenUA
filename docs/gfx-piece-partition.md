# PoR wall-piece partition, anchors and slot arithmetic: ablation checks (task P1)

**Status: TEST RESULTS, 2026-11-24. Hypothesis-test-observation-only. `playable: false`. Binds no wall slot and no art.**
Claims: [gfx-greybox-wall-claims.md](gfx-greybox-wall-claims.md) claims 9, 31, 33, 34, 35, 47 and section K items P-1 to P-3.
Plan: [gfx-port-plan.md](gfx-port-plan.md). Raw outputs: `data/work/gfx-piece-partition/` (git-ignored).

## What was tested, and the limit that applies to every verdict

Every result below is a **fit to the same captures** the walk was shaped on: the ten 820-view surveys under
`data/work/por-survey/` (GEO2 blocks 9, 15, 20; areas 1, 3, 4, 5, 6, 7, 8, one block each). The 820 is the count
`docs/gfx-greybox-wall-claims.md` and `docs/por-conversion-plan.md` cite. `explore1` (81 views) is not in it and is not used.
None of the verdicts is an independent prediction. A CONFIRMED here means "the data prefers this value over the
tested alternatives on the captures the rule was fitted to"; it does not show the CoK table is what PoR runs.

Two measures are reported:
- **exact views**: the renderer (`tools/por_render_view.py`, hypotheses H1 to H4) reproduces the whole 88x88 view
  pixel for pixel. Out of 820. The renderer learns a per-survey background (H4), so this is also a fit.
- **explained cells**: the predictor (`tools/por_view_predict.py`, wrap mode) finds one observed 8x8 cell per predicted
  relocated id. Share of predicted drawn cells. Less strict than exact views.

Baseline (the tools' own default, reproduced exactly): **820 / 820 exact views; 54,394 / 55,256 explained cells = 98.44 %**.
The per-survey explained figures equal the logged `predict.md` values (e.g. GEO2 block 9: 9,950 / 9,950; area 5 with set 2 = block 24:
4,464 / 4,464).

Area 5 uses set 1 = block 24, set 2 = block 24 (a call that overwrites the spilled record 2 with record 1, bank 241), set 3 = block 1,
with `--wd-spill`. That is the configuration the logged renderer (60/60) and `m2` use. The `predict.md` file for area 5 instead
leaves set 2 empty (spill only); on that configuration the same survey explains 71.3 % (3,134 / 4,394), so the choice matters.

## Item 1: piece-9 start, 154 vs 1 (claim 35, P-2)

Tool: `tools/por_view_predict.py ... --piece9-start 154|1` (the flag exists; no change was made). Renderer: no flag, so
the start was set in a throwaway (`data/work/gfx-piece-partition/p1_checks.py`) that replaces the draw copy; the baseline reproduces the tool.

| survey (sets) | exact views, start 154 | exact views, start 1 | explained cells, 154 | explained cells, 1 |
|---|---:|---:|---:|---:|
| GEO2 9 (2,4,1) | 134 / 134 | 115 / 134 | 9,950 / 9,950 | 9,874 / 9,950 |
| GEO2 15 (2,4,1) | 134 / 134 | 116 / 134 | 9,676 / 9,828 | 9,607 / 9,828 |
| GEO2 20 (2,4,1) | 132 / 132 | 108 / 132 | 10,200 / 10,317 | 10,125 / 10,317 |
| area 1 GEO1 18 (1,3,5) | 60 / 60 | 50 / 60 | 3,650 / 3,664 | 3,638 / 3,664 |
| area 3 GEO3 14 (1,3,5) | 60 / 60 | 51 / 60 | 4,410 / 4,410 | 4,366 / 4,410 |
| area 4 GEO4 21 (1,5,9) | 60 / 60 | 41 / 60 | 3,960 / 4,032 | 3,894 / 4,032 |
| area 5 GEO5 4 (24,24,1, spill) | 60 / 60 | 49 / 60 | 4,464 / 4,464 | 4,432 / 4,464 |
| area 6 GEO6 1 (2,6,6) | 60 / 60 | 39 / 60 | 3,363 / 3,528 | 3,327 / 3,528 |
| area 7 GEO7 17 (7,8,23) | 60 / 60 | 22 / 60 | 2,272 / 2,368 | 2,197 / 2,297 |
| area 8 GEO8 16 (9,20,23) | 60 / 60 | 35 / 60 | 2,449 / 2,695 | 2,452 / 2,722 |
| **all 820** | **820 / 820** | **626 / 820** | **54,394 / 55,256 = 98.44 %** | **53,912 / 55,212 = 97.65 %** |

**Verdict: CONFIRMED (fit only).** Start 154 wins on every survey: all ten surveys are 100 % exact at 154, and none is 100 %
at 1 (194 fewer exact views in total). The explained-cell share moves by only 0.8 points, so the exact-view count is the decisive
measure. Limit: the 154 default is the table value the tool was written with, and these captures are the ones it was fitted to.

## Item 2: piece partition and anchors, one run start shifted by +-1 (claims 33, 34, P-1)

Fit ablation: the tool reads its run starts from `IDX_OFFSET` (module global, read at call time). The throwaway
replaces `IDX_OFFSET[k]` by `IDX_OFFSET[k] +- 1` for one start k (k = 1..9; start 0 is the first column and was not moved).
Each change leaves the piece sizes unchanged, so the runs stop tiling 0..155 by one column. Baseline is 820 exact, 98.44 %.

| shifted start (piece) | exact views, -1 | exact views, +1 | explained, -1 | explained, +1 |
|---|---:|---:|---:|---:|
| 1 (B) | 498 | 494 | 97.21 % | 97.25 % |
| 2 (C) | 483 | 478 | 97.07 % | 97.14 % |
| 3 (D) | 404 | 398 | 90.32 % | 90.31 % |
| 4 (E) | 359 | 299 | 93.31 % | 93.23 % |
| 5 (F) | 424 | 430 | 93.86 % | 93.82 % |
| 6 (G) | 350 | 367 | 79.49 % | 79.15 % |
| 7 (H) | 476 | 476 | 90.83 % | 90.84 % |
| 8 (I) | 476 | 476 | 90.96 % | 91.03 % |
| 9 (J, start 154) | 617 | 624 | 97.56 % | 97.66 % |

Every one of the 18 shifts lowers the exact-view count (from 820 to between 299 and 624; largest loss 521 at start 4 +1).
The J +1 row has 2,316 table reads past the end of the 780-entry table (slice 4, column 156) that the throwaway treats as 0,
so part of that row's loss is that artifact; the other 17 rows have no such reads.

**Verdict on the fit: CONFIRMED (fit only).** The exact fit depends on every run start, so the boundaries are not
free parameters in the tool.

**Verdict on the retail data: INCONCLUSIVE.** Static test over every WALLDEF record of areas 1-8: 38 rowed blocks, 42 records,
210 (record, slice) rows, 0 flagged blocks.
- Non-zero columns: **156 of 156** columns are non-zero in at least one row, and no column is non-zero in fewer than 83 % of rows.
  The non-zero pattern cannot show a partition by itself (the table is dense).
- Run-start test: the change rate (non-zero state differs between column c-1 and c) is 0.066 at the nine run starts against 0.030 over
  all positions (about twice the rate). But only 4 of the 9 starts are among the 9 strongest change positions (ranks: 110 is 4th, 132 is
  1st, 154 is 9th, 2 is 37th, 6 is 14th), against 0.52 expected by chance. The starts line up with change points only weakly.
- All-zero runs: A has 10 of 210 rows entirely zero, J has 2 of 210, the other runs none.
- The 10 runs tile 0..155 contiguously (sizes 2, 4, 4, 12, 16, 16, 56, 22, 22, 2 = 156): **CONFIRMED** as arithmetic.

So: the boundaries are load-bearing for the fit (CONFIRMED), but the retail WALLDEF bytes do not clearly show them (INCONCLUSIVE).

## Item 3: slot arithmetic and tile families per slice (claims 9, 47, P-3)

**Ablation (arithmetic).** The tool maps slot s (1..15) to wallset (s-1)//5 and slice (s-1)%5. Two alternatives, same runs:

| slot map | exact views | explained cells |
|---|---:|---:|
| as implemented, wallset (s-1)//5, slice (s-1)%5 | 820 / 820 | 98.44 % |
| swapped roles, wallset (s-1)%3, slice (s-1)//3 | 11 / 820 | 70.64 % |
| same wallset, slice (s-1)%5 + 1 (mod 5) | 5 / 820 | 77.29 % |

**Verdict: CONFIRMED (fit only, two alternatives).** Only two alternatives were tried; a reversed order or other permutations are
untested. The arithmetic is the one the fit was built on.

**Families per slice.** Walk draws over the 820 views (in-bounds, non-zero draws; 207,223 in all; a cell drawn twice counts twice).
A family is named by the bank index alone (the tile index in whichever set's bank the draw resolves to), using the four families
`docs/por-m2-first-view-analysis.md` names: plain 12; archway 13-16; joint 38, 39; door 40, 41, 42, 50. The index is the only key
used, so a name can refer to a different picture in a different bank; the table is an index count, not a picture check.

| slice (s-1)%5 | draws | share of all | set 0 | plain 12 | archway 13-16 | joint 38-39 | door 40-42-50 | other index |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 14,235 | 6.9 % | 31.2 % | 2.8 % | 5.8 % | 2.9 % | 1.6 % (233) | 86.9 % |
| 1 | 27,323 | 13.2 % | 36.5 % | 7.9 % | 4.7 % | 3.8 % | 0.7 % (193) | 83.0 % |
| 2 | 22,388 | 10.8 % | 41.0 % | 2.6 % | 6.3 % | 9.2 % | 2.7 % (606) | 79.3 % |
| 3 | 117,563 | 56.7 % | 79.7 % | 20.4 % | 2.0 % | 9.5 % | 0.1 % (122) | 68.0 % |
| 4 | 25,714 | 12.4 % | 74.0 % | 12.7 % | 2.0 % | 9.5 % | 2.8 % (723) | 73.0 % |

What the table supports, and what it does not:
- Slice 3 carries 56.7 % of all walk draws and 93,655 of its draws are set-0 bank tiles (mostly index 0, 8, 12, 6, 38, 39).
  Slices 3 and 4 are dominated by set 0 (about 75 to 80 %); slices 0 to 2 are 31 to 41 %.
- Door tiles (40-42, 50) are relatively common in slices 2 and 4 (2.7 % and 2.8 %) and rare in 1 and 3 (0.7 % and 0.1 %).
- Plain 12 is most common in slice 3 (20.4 %) and archway shading in slices 0 to 2 (4.7 to 6.3 %).
- The table does not show what a slice *means* (a door, a window, a plain face). The index-only naming and the walk-draw count
  (not visible pixels) do not settle that. Claim 47's meaning question stays **INCONCLUSIVE**.

## Verdicts (one line per item)

| item | claim | verdict | limit |
|---|---|---|---|
| 1. piece-9 start 154 vs 1 | 35 (P-2) | **CONFIRMED** (fit) | 820 exact at 154, 626 at 1; same captures as the fit; 154 is the tool default |
| 2a. partition and anchors, fit | 33, 34 (P-1) | **CONFIRMED** (fit) | all 18 single +-1 start shifts lower the fit (exact 299 to 624 of 820); J+1 has an out-of-table artifact |
| 2b. partition, retail WALLDEF | 33, 34 (P-1) | **INCONCLUSIVE** | runs tile 0..155 (CONFIRMED as arithmetic); every column non-zero; run starts only weakly coincide with change points (4 of 9 in the top 9; chance 0.52) |
| 3a. slot arithmetic | 9, 47 (P-3) | **CONFIRMED** (fit) | two alternatives only (11/820 and 5/820 exact); untested permutations remain |
| 3b. slice meaning (family per slice) | 47 (P-3) | **INCONCLUSIVE** | the per-slice counts are given; index-only names; no picture check |

## Not done

- No tool was changed. The throwaway scripts (`p1_checks.py`, `p1_families.py`) live under `data/work/gfx-piece-partition/`
  and import the tools unmodified. Their outputs are `p1_results.json`, `p1_families.json`, and `p9/` (one predictor report per survey and start).
- No test of claims 36, 44, 48, 49 (piece rectangles per piece, two-set mode, FRUA piece shapes, distinct tiles per slice).
  Those are P-4 and P-5 and need the FRUA `8X8DB.CTL` or a per-tile count that was not part of this task.
- No retail file was written. The install was read only. No emulator. No commit.
- A "fit" check cannot tell CoK geometry from a PoR-specific one that happens to agree on these 820 views.
