# Plane-2 census of the GEO blocks (T2.11)

Status: HYPOTHESIS, observation-only. playable: false. Counts only; no cause is claimed.
Date: 2026-11-20. Tool: `tools/por_plane2_census.py` (+9 tests in
`tests/test_por_plane2_census.py`). Output (git-ignored):
`data/work/por-plane2-census/plane2-census.{json,md}`.

## Question

`docs/por-ceiling-outcomes.md` links the "dark top row" after walking in to plane-2
values 129, 137 and 141. Those values were chosen from the same shots that show the
dark outcome, so the link is in-sample. This census asks a narrower, prior question:
in the retail GEO data, which blocks hold cells on 129, 137 and 141, and how many? Those
blocks and cells are the candidates for an out-of-sample walk. The census does not test
the lead.

## Method

- Install read only: `G:\Games\Pool of Radiance`, GEO files from its `POOLRAD` folder.
- Eight files, `GEO1.DAX` to `GEO8.DAX`, 29 blocks in total. Each block is RLE-decoded
  and split into 256 cells with `tools/por_map.py` (`decode_gen1_geo`). All 29 decoded
  (size field 1024, 1026 raw bytes each); 0 undecodable. 7,424 cells in total.
- Plane 2 is the raw per-cell byte that `por_map` keeps as an "event/backdrop byte". Its
  meaning is not established.

## Result: blocks holding 129, 137 and 141

| plane-2 value | blocks holding it | cells | cells outside `GEO2.DAX/20` |
| --- | --- | --- | --- |
| 129 | 11 | 29 | 23 (in 10 blocks) |
| 137 | 15 | 115 | 113 (in 14 blocks) |
| 141 | 12 | 15 | 12 (in 11 blocks) |

Per block (file/block id: cells):

- **129**: GEO1/24: 1, GEO1/31: 2, GEO2/20: 6, GEO3/14: 13, GEO5/6: 1, GEO5/7: 1,
  GEO6/25: 1, GEO7/22: 1, GEO7/23: 1, GEO8/13: 1, GEO8/27: 1.
- **137**: GEO1/18: 80, GEO1/31: 1, GEO2/15: 1, GEO2/20: 2, GEO3/0: 7, GEO3/14: 1,
  GEO4/21: 4, GEO5/4: 10, GEO5/7: 1, GEO6/25: 1, GEO7/22: 1, GEO7/23: 1, GEO8/13: 3,
  GEO8/27: 1, GEO8/32: 1.
- **141**: GEO2/15: 1, GEO2/20: 3, GEO3/0: 1, GEO3/14: 1, GEO4/2: 1, GEO4/21: 1,
  GEO6/25: 1, GEO7/22: 1, GEO7/23: 1, GEO8/13: 2, GEO8/27: 1, GEO8/32: 1.

Cross-check with the outcomes note: the 6 cells on 129, 2 on 137 and 3 on 141 that the
walked shots used are exactly the counts in `GEO2.DAX/20` here. The census agrees with
the cells that note reports.

## What this means for the lead

- The only block the walked shots came from is `GEO2.DAX/20`. That block holds 6 cells
  on 129, 2 on 137 and 3 on 141, all already walked. The other 23 cells on 129, 113 on 137
  and 12 on 141 are in other blocks and have not been walked. They are the untested set.
- Value 137 is dominated by one block: `GEO1.DAX/18` holds 80 of its 115 cells. Block-level
  counts are not independent samples, so a walk should spread over blocks, not over
  cells of one block.
- Each of the three values appears in several blocks, and the blocks are not
  distinguished by them: the three GEO2 blocks hold 17 to 23 distinct plane-2 values each.
  The census does not show plane 2 as a marker of one block.

## What this does NOT establish

- No rule. The census counts cells by a byte whose meaning is unknown. It says nothing
  about what a cell on 129, 137 or 141 does in the game.
- No reachability. A cell is counted whether or not the party can enter it, and whether
  its approach is passable is not checked here (`tools/por_event_cells.py` does that check).
- No test of the dark outcome. The census uses no screenshot and walks no cell.

## Next test (not run)

Pick cells on 129, 137 and 141 from blocks other than `GEO2.DAX/20`, spread over blocks,
and walk them in a fresh event run that starts from a state other than `ev-reload1`. Walk
cells on other values in the same run as controls. The outcome note's "Next test" section
gives the criteria. This census does not run it.
