# G-ART T-Q1: area-7 wall residual (static diagnosis)

Status: STATIC, read-only, playable: false. No DOS run, no window start or stop, nothing written under the install
or `data\work\frua-dos`. Window stops used: 0. Tests: `tests/test_gfx_q1_area7_diag.py`, 9 passed (real-data test
included: it ran, not skipped). Labels: OBSERVED = seen on a screenshot or read from a file; MEAS = measured by the
tool below on existing files; ASSUME = taken without proof; HYPOTHESIS = not settled.

Tool: `tools/gfx_q1_area7_diag.py` (new). Outputs: `data\work\gfx-q1\gfx_q1_area7_diag.json` and
`data\work\gfx-q1\gfx_q1_area7_diag.md`. Run:

    python tools/gfx_q1_area7_diag.py --install "G:/Games/Pool of Radiance" \
        --survey data/work/por-survey/synth-area7-GEO7_17 --wd-sets 7,8,23 \
        --a2b-diag-dir data/work/gfx-T15e/diag-area7 --out data/work/gfx-q1

The survey render (`tools/por_render_view.py`, via `tools/gfx_p11_dos_score.py`, unchanged metric: 88x88 pane,
TOL 30 per channel) is a MODEL of the PoR view, not a PoR capture. Every score below is survey against DOS.

## 1. Per-cell table, all five area-7 cells

Screenshots are the T15e set in `data\work\frua-dos-shots\T15e\`. Facing N=0, S=4 (as `gfx_p11_dos_score.py`).

| cell | design | survey vs DOS, scanned (spill off) | same, spill on | recorded T15e scanned / fixed | mismatch px (scanned) | source of the numbers |
|---|---|---:|---:|---|---:|---|
| 7,4 S | real area-7 | 95.82 | 95.82 | 95.82 / 89.50 | 324 | OBSERVED: `D02-area7-7-4-S.png`; MEAS: tool, reproduces T15e |
| 6,9 S | real area-7 | 98.22 | 98.22 | 98.22 / 76.38 | 138 | OBSERVED: `D03-area7-6-9-S.png`; MEAS |
| 10,4 N | real area-7 | 97.42 | 97.42 | 97.42 / 91.63 | 200 | OBSERVED: `D04-area7-10-4-N.png`; MEAS |
| 8,1 S | real area-7 | 96.64 | 96.64 | 96.64 / 79.96 | 260 | OBSERVED: `D05-area7-8-1-S.png`; MEAS |
| 14,4 N | TEST-ONLY entry (not the real design) | 97.68 | 97.68 | 97.68 / 79.40 | 180 | OBSERVED: `E01-test7-entry-14-4-N.png`; MEAS |

- The recorded values (`docs/gfx-p11-area-designs.md`, T15e rows) are reproduced to 0.01 on all five cells (MEAS).
- Four cells are under 98 % (7,4 S, 10,4 N, 8,1 S, 14,4 N); 6,9 S is 98.22 %. The 14,4 N cell used a TEST-ONLY
  entry design, so it is not evidence about the real design alone.
- The a2b model figures in `docs/gfx-p11-area-designs.md` (86.6 % for 7,4 S) come from
  `data\work\gfx-T15e\diag-area7\report.json`. **That run's two views both read the same capture**
  (`dos-capture-7-4-S.png`, sha 057be499...). MEAS: it is a 264x264 copy of the 7,4 S pane at the fixed box
  (7744 of 7744 px equal to `D02`), so the 7,4 S figure (86.6 % as built, 91.6 % fixed-bottom) is valid. The 8,1 S
  figures in that report (64.7 % / 66.2 %) are **invalid**: they score the 7,4 S capture against the 8,1 S view.
  No a2b figure exists for 8,1 S, 10,4 N, 14,4 N or 6,9 S.

## 2. Tests of the explanations the earlier notes gave (MEAS)

| explanation | test | result | verdict |
|---|---|---|---|
| pane position (the fixed box is lower than the scanned box) | scanned box shifted -3..+3 px in x and y | best shift is (0,0) on all five cells; (-1,0) ties it exactly, (+1,0) is lower (7,4 S: 76.58 against 95.82); a 1 px shift in y costs 1 to 16 points (7,4 S: 88.25 at dy -1, 94.71 at dy +1; 6,9 S: 82.12 at dy -1) | **refuted** as the main cause |
| WALLDEF spill | score with spill off and on | identical on all five cells; the render search (`data\work\gfx-p5\search-area7`) ranks 7,8,23 first with spill off and on (100 %) | **no effect** |
| grey classes wrong colour (earlier HYPOTHESIS, `docs/gfx-p11-area-designs.md`) | survey EGA index against DOS nearest EGA | survey grey 8 (dark) is only 3 to 10 px per cell. The mismatch is wall colour 6, 7 or 15 drawn as 11 (light cyan sky). See section 3 | **replaced** |

## 3. What the mismatch is (MEAS)

- Survey wall colours (6 brown, 7 light grey, 15 white) drawn in DOS as 11 (light cyan, the sky backdrop):
  285 of 324 (7,4 S), 90 of 138 (6,9 S), 200 of 200 (10,4 N), 241 of 260 (8,1 S), 161 of 180 (14,4 N) mismatch
  pixels. Off-palette DOS pixels (distance over 7.7 per channel from every EGA colour): 0 on all five cells in the scanned box.
- The mismatch is in a band. Pane rows 44-47 (the lower half of the wall band, row 5 of 11 in the 8 px grid) hold
  224 of 324 (7,4 S), 64 of 138 (6,9 S), 160 of 200 (10,4 N), 192 of 260 (8,1 S) and 128 of 180 (14,4 N)
  mismatch pixels. Across those rows, a whole 8 px run of columns is sky in DOS and wall in the survey, e.g.
  7,4 S row 44: survey `7 7 7 ... 7` (light grey), DOS `11 11 ... 11`; row 46: survey `6 6 ... 6` (brown), DOS `11`.
  The rest sit in rows 0-23 at the left edge and in rows 16-23 at the right (a few pixels each).
- Columns affected (pixels, from the 8 px grid): 7,4 S 16-71; 10,4 N 8-47; 8,1 S 0-39 and 48-55; 14,4 N 16-47; 6,9 S 40-55. The cells are
  listed in the JSON under `classes.mismatch_band_grid_8px`.
- The same rows 44-47 are the rows where the area-1 floor step sits (T-Q2 brief: 32 grey pixels at area-1 4,7 S,
  rows 44-47, covered by no piece in any walk call; `docs/gfx-plan-q.md`). Whether this is one rule is not tested here.

## 4. Other facts from the existing a2b report (MEAS on `data\work\gfx-T15e\diag-area7\report.json`)

- `walk_calls_equal`: False for both 7,4 S and 8,1 S. The module walk and the PoR walk draw different calls for
  these views.
- Whole map: 718 of 1024 module edge bytes differ from the slice rule (`whole_map`); 153 shared-edge mismatches.
- The a2b model (`as_built`) and DOS agree on most sky and brown pixels (7,4 S: 3253 of 3458 sky, 2919 of 3206
  brown), so the model does not predict the rows 44-47 loss either. Not measured per row (the model frame is
  not stored in the report).

## 5. Ranked causes (all HYPOTHESIS)

1. **DOS draws no wall pieces in pane rows 44-47 over the central columns; the backdrop shows.** The strongest
   spatial signal in the data (sections 3). Test that would settle it: list the walk calls whose piece covers
   pane rows 44-47 in the PoR walk for each cell, and check which of them DOS draws (a per-call DOS draw map, not yet
   built). Shares the band with the area-1 floor step (T-Q2).
2. **The engine's walk call list differs from PoR for these views** (section 4, `walk_calls_equal` False). A missing
   or misplaced call would leave one row of cells undrawn. This is the mechanism that would produce cause 1.
   Test: the per-call comparison above.
3. **Module edge bytes differ from the slice rule** (718 of 1024 edges). Different bytes change which pieces the
   engine picks for a cell. Weaker than 1-2 because the survey itself is reproduced 100 % by the 7,8,23 render.
4. Grey-class colour error (the earlier HYPOTHESIS). Rejected as main cause: section 3 shows few grey pixels.
5. Pane offset: refuted (section 2). 6. WALLDEF spill / record rule: no effect on area 7 (section 2).

## 6. Candidate fix

**No candidate.** Reason: no rule tested changes the survey-vs-DOS score statically (spill, offset). The band in
rows 44-47 has no identified piece or walk call that a build change could target, and a module rebuild could
only be scored in DOS (not run here). The next step is the per-call DOS draw map in cause 1, which is a
static analysis of existing files, and it should be done before any DOS run of a candidate.

## 7. Not done / blockers

- No DOS run (per the round plan, T-Q1 is static). The row 44-47 cause is not confirmed on a second cell with a
  different design.
- The `gfx_a2b_view_diff.py` report's 8,1 S view needs a rerun with its own capture (not done; it would
  need `gfx_a2b_view_diff.py` to read `D05`). The tool does not edit it.
- No commit, push or bookkeeping edit (`docs/por-conversion-plan.md` and index docs untouched).
