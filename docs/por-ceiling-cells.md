# Out-of-sample cells for the plane-2 dark-top-row lead (T2.12)

Status: HYPOTHESIS, out-of-sample test set. playable: false. Nothing has been walked, and no cause is claimed.
Date: 2026-11-20. Tool: `tools/por_ceiling_cells.py` (+23 tests in `tests/test_por_ceiling_cells.py`).
Output (git-ignored): `data/work/por-ceiling-cells/cells-oos.json` and `cells-oos-report.json`.

## Question

`docs/por-ceiling-outcomes.md` links the dark top row after walking in to plane-2 values 129, 137 and 141.
Those shots came from `GEO2.DAX/20` only, and the values were picked from them. This note sets up the
out-of-sample test that note asks for: cells on other blocks, each block with test cells (129/137/141) and
control cells (other non-zero plane-2 values), so the contrast is within each block. It does not walk them.

## Inputs

- `data/work/por-plane2-census/plane2-census.json` (from `tools/por_plane2_census.py`), read as given.
- The retail install, read only. Its GEO blocks are decoded with `tools/por_event_cells.py` to read each
  cell's edges, and the census is checked cell by cell against the install. Every one of the 29 blocks agreed.

## Selection (deterministic, no randomness)

1. `GEO2.DAX/20` is never used.
2. Test: plane-2 129, 137 or 141. Control: the same block, a non-zero value other than those three.
3. Open approach: some facing (N, E, S, W, in that order) whose approach cell is on the map (the probe's
   `Cell.approach`) and whose crossed edge has wall slot 0 and door code 0. This is stricter than the
   passable rule in `por_event_cells` (see caveats).
4. Eligible block: at least one open test cell and one open control cell. Blocks with more distinct open test
   values come first; the tie-break spreads over GEO files. The first 7 are used.
5. Per block: up to 2 test and 2 control cells, round-robin over values in ascending order, row-major within a
   value.

The probe's `parse_cells` validates the file (imported, not run against DOSBox-X). The probe's `Cell.approach`
and `por_event_cells` helpers are imported, not copied.

## Result

- 28 cells on 7 blocks, all with an open approach: 14 test, 14 control. Every block has both classes.
- Blocks: `GEO6.DAX/25`, `GEO7.DAX/22`, `GEO8.DAX/13`, `GEO3.DAX/14`, `GEO7.DAX/23`, `GEO8.DAX/27`,
  `GEO2.DAX/15`. Of the 28 non-`GEO2.DAX/20` blocks, 17 are eligible.
- Test cells by value: 129 x6, 137 x7, 141 x1. Control cells by value: 128 x7, 130 x7.
- Report counts per block (census cells, open and closed approaches, selected) are in
  `cells-oos-report.json`.

## Caveats

- **Thin test set.** Only one cell is on 141, and six are on 129. A null result on this set is weak evidence.
- **Narrow controls.** The first two control values in each block are almost always 128 and 130, so the
  controls do not cover the range of other values.
- **Not independent.** `GEO2.DAX/15` shares a file with the excluded block. Cells in one file may share
  structure.
- **Open means slot 0 and door 0.** Stricter than `por_event_cells`' passable rule (which accepts slot 0 with
  any door code, and door 1). Cells whose only way in is a door are left out.
- **The census counts GEO cells, not what the party can reach.** Reachability beyond the single step into the
  cell is not checked, and the Gen1 compass model of `tools/por_map.py` is not established for Pool of Radiance.
- Plane 2 has no established meaning. The notes name a dark top row as the outcome, but no walk has checked it.

## Next (not run)

Run `tools/por_event_probe.py --cells data/work/por-ceiling-cells/cells-oos.json` in a fresh event run, as the
outcome note's "Next test" describes. Compare the dark outcome on test and control cells within each block. Do
not run it from this note.
