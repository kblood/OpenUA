# Ceiling outcome after walking in, against the cell's walls and descriptor (T2.8)

Status: HYPOTHESIS. playable: false. Association only; no cause is claimed.
Date: 2026-11-20. Tool: `tools/por_ceiling_outcomes.py` (+37 tests in
`tests/test_por_ceiling_outcomes.py`, 37 pass). Output (git-ignored):
`data/work/por-ceiling-outcomes/por-ceiling-outcomes.{json,md}`.

## Question

T2.7b (`docs/por-conversion-plan.md`, Wave 8) found that after the party walks into
a cell, the top row of the view is white in 69 of 83 measurable shots, cyan in 4, and
colour 8 (dark) in 10. Those 10 were said to be on plane-2 values 129 and 141. This
note asks which attributes separate the three outcomes.

## Input and method

- Input: `data/work/por-ceiling-walked/ceiling-walked.json` (schema
  `openua.por-ceiling-walked`), 103 walked records from two runs, `ev-reload1` (43)
  and `ev-reload2` (60). All 103 are on GEO block `GEO2.DAX/20`.
- Outcome class comes from the AFTER shot: `cyan-to-white`, `stays-cyan`,
  `dark-top-row` (top row flat colour 8), `other-colour`, `unmeasurable`
  (not-a-map-view, view-covered, row0-mixed, undecodable, no-shot). The BEFORE shot is
  cyan in all 103 records, so it does not separate anything.
- Walls in front: the GEO edge model of `tools/por_map.py` (N, E, S, W nibbles) for the
  target cell and the record's facing (N=0, E=2, S=4, W=6). The GEO block is read from
  the install named in each run's `events.json`, read only.
- Each attribute value is tabulated against the classes, with the dark share among
  measurable shots and a one-sided hypergeometric p-value (uncorrected).

## Result

Totals: 103 records, 83 measurable. cyan-to-white 69, stays-cyan 4, dark-top-row 10,
unmeasurable 20. No other colour appears. The distinct-cell count equals the shot
count in every class (no target was walked twice).

### 1. Plane-2 descriptor: the only attribute that separates the dark shots

Dark shots by plane-2 value (measurable shots in brackets):

| plane 2 | cells | cyan-to-white | stays-cyan | dark | unmeasurable |
|---:|---:|---:|---:|---:|---:|
| 129 | 6 | 0 | 0 | **6** | 0 |
| 137 | 2 | 0 | 0 | **2** | 0 |
| 141 | 3 | 0 | 0 | **2** | 1 |
| 128 | 16 | 16 | 0 | 0 | 0 |
| 135 | 9 | 9 | 0 | 0 | 0 |
| 146 | 17 | 17 | 0 | 0 | 0 |
| 149 | 13 | 13 | 0 | 0 | 0 |
| other 15 values | 37 | 14 | 4 | 0 | 19 |

- Measurable shots on the values 129, 137 and 141: **10 of 10 are dark**.
- Measurable shots on every other value: **0 of 73 are dark** (69 white, 4 cyan).
- Correction to the T2.7b note: 137 is dark as well as 129 and 141 (2 cells, both dark).
  The 10 dark shots are 6 on 129, 2 on 137, 2 on 141.
- These values are not a single cell: 129 is 6 distinct cells, all dark.

**Confound, important.** All 10 dark shots are in `ev-reload1`. `ev-reload2` has no
cell on 129, 137 or 141 at all, and it has no dark shot. So the run and the plane-2
value cannot be separated across runs. Within `ev-reload1` the split still holds:
10 of 10 measurable shots on 129/137/141 are dark, and 0 of 16 on other values. That
is the only contrast the data gives, and it is 16 comparison shots.

**Post hoc.** The values 129, 137, 141 were picked because they hold dark shots, so
the split is in-sample. The p-values in the tool (for 129: 1e-6) do not test anything
held out. No new cell has been walked to check the split.

Pattern noted, not interpreted: the three dark values all have bits 7 and 0 set
(0x81, 0x89, 0x8D), but 135 (0x87) and 149 (0x95) also do and are white. The bit
pattern is not a rule.

### 2. Facing: no separation

Dark share among measurable shots: N 5/39 (0.13), E 3/25 (0.12), S 1/12 (0.08),
W 1/7 (0.14). Every facing has about the same share; p-values 0.55 to 0.81.

### 3. Walls and doors in front: no separation

- Wall in front: yes, dark 8 of 57 measurable (0.14); no, dark 2 of 26 (0.08);
  p = 0.33 (yes) and 0.89 (no).
- Door flag on the front edge: yes, dark 1 of 12 (0.08); no, dark 9 of 71 (0.13).
- Two dark shots (ev-reload1 index 13 and 26) have no wall in front, so a dark top row
  does not need a wall in front. Walls in the cell (0 to 4) show no trend.

### 4. Block: constant

All 103 records are on `GEO2.DAX/20`. The attribute carries no information here.

### 5. Unmeasurable shots

20 shots are unmeasurable after the walk (16 not-a-map-view, 4 view-covered). They
are spread over plane-2 values 130, 131, 134, 136, 140, 141, 143, 147, 148 and
over both runs (17 in ev-reload1, 3 in ev-reload2). Nothing in their attributes
has been analysed further.

## What this does NOT establish

- No cause. The plane-2 byte is only associated with the dark outcome. Plane 2 is
  the per-cell descriptor that `por_map` keeps raw ("event/backdrop byte"); the data
  does not say what it does.
- The run confound (above). Whether the dark outcome follows the plane-2 value or the
  `ev-reload1` session state (order, prior events, save) is not decided. The 10 dark
  shots sit at walk indices 5 to 26 of `ev-reload1`, interleaved with the other shots.
- The plane-2 split is chosen from the dark shots and has no held-out test. No cell
  outside the set was walked as a control in a second run.
- Shots are per record; the same cell can recur across runs. In these two runs it does not.
- The wall reading uses the Gen1 compass model in `tools/por_map.py`. That model is
  marked there as not established for Pool of Radiance.
- p-values are uncorrected for the number of attributes and values tested.

## Next test (RUN 2026-11-20, see the update below)

Walk the plane-2 129, 137 and 141 cells again in a fresh event run that starts from a
different state than `ev-reload1`, and walk a few cells on other plane-2 values in the
same run. If the dark outcome follows the value in the fresh run, the plane-2 split
survives an out-of-sample check. If it follows the run, the descriptor is not the
cause.

## Update 2026-11-20 (T2.9, out-of-sample run)

The test above was run: `data/work/por-text/ev-oos-ceiling` (28 cells on 7 blocks other than GEO2.DAX/20, original save state, reload before each cell). Measurable shots: plane-2 129 6 of 6 dark top row, 137 7 of 7 dark, 128 (control) 5 cyan-to-white and 0 dark. Plane-2 141 (1 cell) was unmeasurable (view covered, abnormal-stuck), and the 130 cells (7) were unmeasurable because they opened an event screen. So the dark outcome followed the plane-2 value in a fresh run in different blocks, on 13 of 13 measurable test shots against 0 of 5 measurable controls. Limits: one usable control value (128), 141 untested, the before-row was always cyan, and no cause is claimed. Side finding: the 129 and 137 cells are the two cells whose live event text is an interior scene (orcs in a room), so the ceiling colour may be set by the event; hypothesis only. Numbers: `data/work/por-ceiling-outcomes-oos/`.
