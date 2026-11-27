# G-ART P5: wall gaps (areas 5 and 7, the area-2 full-size hang, the area-1 and area-6 residuals)

**Status: STATIC, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** No DOS window was started, stopped or touched.
Nothing committed. Nothing under the PoR install, the Unlimited Adventures install or the work copy was written.
Plan: [por-conversion-plan.md](por-conversion-plan.md) PLAN P, workstream P5 (not edited).
Prior: [gfx-a3c-area-sets.md](gfx-a3c-area-sets.md), [gfx-a3h-fullsize.md](gfx-a3h-fullsize.md), [gfx-a3-all-areas.md](gfx-a3-all-areas.md),
[por-ecl-framing-fit.md](por-ecl-framing-fit.md), [por-wallset-match.md](por-wallset-match.md).

Labels: **MEAS** computed by a named run on named files. **OBSERVED** read from a DOS screenshot or a PoR survey. **ASSUME** a value
taken from the docs without a check here. **HYPOTHESIS** not established.

## 0. Answer in short

1. **(a) Areas 5 and 7 now have a source.** The earlier "WALLDEF5 block 25 absent / no LOAD_PIECES in ECL7" verdicts came from a
   misframed walk. Under the fitted framing (MEAS), ECL5 and ECL7 both carry LOAD_PIECES, and each area's sets are the unique
   exhaustive render winners against its survey (60/60 views, 100% pixels; next best 42/60 for area 5 and 46/60 for area 7):
   - **Area 5:** ECL5#4 = triple **24 / 25 / 1**. Set 2 names block 25, which is absent. The render winner is **sets 24 / 24 / 1 with the
     WALLDEF spill on** (block 24 has two records; record 1 fills set 2). HYPOTHESIS: the engine's two-set branch skips set 2, so the
     spill from block 24 is what sets 2 holds. Built and validated (section 2.1). Predicted match with the engine model: **79.9%**
     mean over 60 views, 28 of 60 views at 99% or more (section 3). The low views are real: see section 3.2.
   - **Area 7:** ECL7#17 = **7 / 8 / 23** (also ECL7#26). All three blocks are in WALLDEF7. Render winner unique (60/60; next
     7/8/none 46/60). Built and validated. Predicted match **96.9%** mean, 27 of 60 views at 99% or more.
2. **The survey-to-ECL rule (MEAS, 8 of 8 areas).** The ECL block whose number equals the survey's GEO block number carries the
   area's LOAD_PIECES triple: area 1 (GEO1_18 -> ECL1#18), 2 (GEO2_20 -> ECL2#20), 3 (GEO3_14 -> ECL3#14), 4 (GEO4_21 -> ECL4#21),
   5 (GEO5_4 -> ECL5#4), 6 (GEO6_1 -> ECL6#1), 7 (GEO7_17 -> ECL7#17), 8 (GEO8_16 -> ECL8#16). For areas 1, 2, 4, 8 the
   triple is the unique render winner; for areas 3 and 6 it is one of the tied winners (set 3 is unconstrained by the survey). **This corrects the wall-set table** (`por-wallset-match` section 4): area 4 should be ECL4#21
   (1/5/9), not #2, and area 8 should be ECL8#16 (9/20/23), not #13 (17/18/none). HYPOTHESIS for the rule in general; 8 of 8 agree.
3. **(b) The area-2 full-size hang: cause not found; the layout is clean.** The validator (new, `tools/gfx_walls_validate.py`) finds
   no structural problem in any of the twelve full-size or cropped masters under `data/work/gfx-a3h` or the `gfx-a2c` masters, or in the
   stock DISK2/8X8DC.TLB. Item by item, the area-2 full-size sets have **identical piece headers** (height, bearings, width, method)
   to the area-3 full-size sets that ran; palettes are equal; only the art pixels differ. The one build difference that is specific to
   area 2 is the **swap 11:14** (set 16, facets 0 and 3 exchanged, pixels only). The same swap ran in the cropped area-2 build
   (98.99% DOS). Candidate data-only fix: **a no-swap full-size build** (`data/work/gfx-p5/area2-fullsize-fixed/`), **unverified**.
   It costs **0.26 model points** (98.72% against 98.98% identity mean, 132 views). A DOS test is needed to tell "swap" apart from
   "PORSLICE with full-size sets" (section 4.2).
4. **(c) Residuals (MEAS on the model, OBSERVED on DOS):**
   - **Area-1 floor step (4,7 S):** the 32 grey (EGA 7) pixels at rows 44-47, columns 0-15 are **not covered by any piece** of the
     FRUA walk at that cell (10 calls, 3 sets, 47 pieces each, stored placement). The walk has no run-H call there, and the PoR
     geometry gives the same walk. The step is drawn by something the FRUA walk model does not represent. **Not a data-only fix.**
   - **Area-6 row 16 (5,9 S / 5,7 W / 6,9 W):** the static model predicts 1.000 at 5,9 S, so the 72 row-16 pixels are not a wall
     piece error in the model. The residual is a one-row, full-width signature, which points at the backdrop picture's band edge
     (HYPOTHESIS). **Not established; a DOS test is listed (section 5).**

## 1. The LOAD_PIECES census under the fitted framing (a)

Tool: `tools/gfx_walls_census.py` (thin wrapper). It walks every block of ECL1..ECL8 with `por_ecl_framing_fit.walk`, the fitted table
(upstream GEN1 with ECL_CLOCK = 1 operand) and vbase 0x98FE, and reads each reachable LOAD_PIECES (0x37) operand. Output:
`data/work/gfx-p5/census/gfx_walls_census.{json,md}`.

- **MEAS:** all 29 blocks walk clean (0 halts, 0 overlap, 0 bad targets). The old framings stopped early (conservative 29 of 29,
  spec-menus 28 of 29). ECL5 has 3 occurrences (blocks 3, 4, 6), ECL7 has 4 (blocks 17, 22, 23, 26).
- **MEAS, the triple per area (set 1 / 2 / 3 = operands 1 / 2 / 3, HYPOTHESIS as in the old census):**

| area | table block (old) | new occurrences (ECL block -> triple) | WALLDEF{n} blocks | render winner (A3c, this P5) | table entry |
|---:|---|---|---|---|---|
| 1 | 18 | 18, 24 -> 1/3/5 | 1, 3, 5 | 1/3/5 | agrees |
| 2 | 20 | 9 -> 1/9/23; 15 -> 1/19/23; 20 -> 2/4/1 | 1, 2, 4, 9, 19, 23 | 2/4/1 | agrees (block 20) |
| 3 | 14 | 14 -> 1/3/5 (0, 8, 11 -> 127 x3, refused) | 0, 1, 3, 5 | 1/3/5 (set 3 unconstrained) | agrees |
| 4 | 2 | **21 -> 1/5/9**; 2 -> 1/3/20; 10 -> 21/22/20 | 1, 3, 5, 9, 20, 21 | **1/5/9 unique** | **table wrong (block 2)** |
| 5 | none | **3, 4, 6 -> 24/25/1** | **1, 24** (25 absent) | **24/24/1 spill, unique** | was none |
| 6 | 1 | 1 -> 2/6/6; 28 -> 1/2/9; 25 -> 17/17/17 | 1, 2, 6, 9, 17 | 2/6/x | agrees |
| 7 | none | **17, 26 -> 7/8/23**; 22, 23 -> 1/3/255 | 1, 3, 7, 8, 23 | **7/8/23 unique** | was none |
| 8 | 13 | **16 -> 9/20/23** (and 9/17/23); 13 -> 17/18/255; 27, 29 -> others | 1, 3, 9, 17, 18, 20, 23 | **9/20/23 unique** | **table wrong (block 13)** |

- **Old census (for the record):** "WALLDEF5 block 25 absent, every ECL5 occurrence" is still true of the block-25 operand, but the
  render shows block 25 is never needed. "No LOAD_PIECES in ECL7" is **false**: four occurrences, one of them 7/8/23.

## 2. Build of the sets for areas 5 and 7 (a)

### 2.1 Render search (exhaustive, `tools/gfx_walls_render_search.py`, por_render_view.run, observation-only)

Output: `data/work/gfx-p5/search-area5/`, `data/work/gfx-p5/search-area7/`.

- **Area 5** (blocks 1, 24; 54 assignments over spill off and on; 28 refused: 19 with spill off, where block 24 is two records and the
  loader takes one, and 9 with spill on, where record 1 would fall past set 3):
  best **24 / 24 / 1, spill on: 60/60 views, 100% pixels**. Next: 1/24/1 (42/60, 93.36%), none/24/1 (42/60). Unique.
- **Area 7** (blocks 1, 3, 7, 8, 23 plus none; 432 assignments): best **7 / 8 / 23: 60/60, 100%**. Next: 7/8/none (46/60, 98.32%),
  7/8/8 (46/60). Unique (the two ties are spill on and off, same triple).

The renders are the survey's own views (`data/work/por-survey/synth-area5-GEO5_4`, `synth-area7-GEO7_17`). The render tool is
PoR-engine observation, not a FRUA result.

### 2.2 Builds (the A3h recipe: `--bearing region0 --fullsize`, no swap)

| build | command (block, record, group blocks, group records) | exact / cropped / lost | validator |
|---|---|---|---|
| `data/work/gfx-p5/area5-fullsize/` | `--area 5 --block 24 --record 0 --group-blocks 24,24,1 --group-records 0,1,0` | 141 / 0 / 9 | master TLB `8X8DC.TLB` verify ok, 0 problems |
| `data/work/gfx-p5/area7-fullsize/` | `--area 7 --block 7 --record 0 --group-blocks 7,8,23` | 141 / 0 / 9 | verify ok, 0 problems |

`--group-records` (new, default off, `tools/gfx_wallset_build.py`) lets each set read its own WALLDEF record. The DOS master TLBs are
`<build>/8X8DC.TLB` (made with `tools/gfx_dos_tlb.py` from `G:/Games/Unlimited Adventures/DISK2/8X8DC.TLB`, read only).

### 2.3 Predicted match per survey view (engine model, `tools/gfx_a3e_cell_map.py`, row-0 line 0, wrap rule, region-0 bearing)

The module for each is a one-area design converted from the PoR block (`tools/por_to_frua.py --area N --block B`): area 5
`data/work/gfx-p5/dos/area-5/POR5B4.DSN/GEO005.DAT`, area 7 `data/work/gfx-p5/dos/area-7/POR7B17.DSN/GEO007.DAT`. The PoR table
argument was passed as a single-record placeholder (`1:1,2:1,3:1` for area 5) because the cell-map loader refuses the two-record
block 24. It is not used when there is no DOS capture to check. Outputs: `data/work/gfx-p5/a3e-area5/`, `a3e-area7/`.

## 3. Predictions and their limits (MEAS)

| area | views | identity geom mean | identity raw mean | identity >= 0.99 | best-of-1024 geom mean (oracle) |
|---:|---:|---:|---:|---:|---:|
| 5 | 60 | **0.7987** | 0.7899 | 28 / 60 | 0.9054 |
| 7 | 60 | **0.9690** | 0.9458 | 27 / 60 | 0.9769 |

### 3.1 Area 7
Identity at 99% or more on 27 of 60 views. Only 4 views are below 0.90. The views at identity 1.00 include 7,4 S; 6,9 S; 12,14 N;
14,4 N; 13,6 N; 10,4 N; 8,1 S; 14,13 E; 15,7 S; 7,8 W; 10,2 S; 8,12 E (the DOS cells to measure first, section 5).

### 3.2 Area 5
Identity is 0.80 on average: 28 views at 99% or more, and 29 below 0.90. The low views are real, not a scoring artefact. Three things
in the module are documented as lossy in `data/work/gfx-p5/dos/area-5/loss-report.md`: plane-2 descriptors on 134 cells are **lost**;
the locked-door flag is encoded as passability 15 and the door-3 one is unresolved ("unproven"); and the survey's own explore is
marked `explore_status: anomaly`. HYPOTHESIS: the converted module, not the wall tables, is the limit here. Not isolated.
The best-of-grid oracle is 0.905, so a different cell explains many of the low views (the module is off in a way that a
different cell can hide). The area-5 DOS check must therefore use identity cells only where the model says 1.00.

## 4. Area 2 full-size: why it hung (b)

### 4.1 The validator and the structural evidence (MEAS)

Tool: `tools/gfx_walls_validate.py` (new). It checks the HLIB master (header, size, pointer count and EOF, tag, magic, ordering), the
id table, and every set (48 items, colour table, piece headers, method, span). The even-byte pad (0 or 1) is allowed, which the stock
file needs. Output: `data/work/gfx-p5/validate-stock/` and `data/work/gfx-p5/validate-builds/` (every master under `gfx-a3h` and
`gfx-a2c`, with per-set piece statistics and the beyond-stock list).

- **Stock DISK2/8X8DC.TLB: 0 problems** (7 sets, max piece 88 x 56). **Every full-size and cropped master under `gfx-a3h`: 0 problems.**
- **Per-set statistics are identical across all full-size builds** (areas 1, 2, 3, 4, 6, 8): each set 50,244 bytes, 47 pieces method 21,
  max 88 x 56, vofs range [0, 8], 111 "beyond stock" rows (all the same). So the "beyond stock" list does not separate area 2 from the
  areas that ran.
- **Item by item, area 2 full vs area 3 full (`data/work/gfx-p5/scratch/diff_a2_a3.py`):** for each of sets 14, 15, 16: 48 items,
  the same item lengths, **the same 8-byte piece header in every item** (height, vofs, hofs, width/4, method), equal palettes,
  and different pixel bytes in 47 items (the art). So the layout, sizes, bearings, limits and palette cannot be the cause.
- **The only area-2-specific build difference is the swap 11:14** (`build.json` variant `swaps: [[11, 14]]`; set 16, facets 0 and 3
  exchanged, pixels only). Also the walldef block (2, bank 1) differs, but the bank is not in the TLB.

### 4.2 The DOS record (OBSERVED, from the T14k screenshots, read only)

- `data/work/frua-dos-shots/T14k/40-a2-14-4-W.png`: the area-2 full-size window loaded and **drew 15,4 W**.
- `46-a2-esc-up.png`: the same frame after up, right, enter and esc. Nothing changed. The DOSBox log stopped growing (as recorded
  in `gfx-a3h-fullsize.md` section 9.3; the log itself was not re-read here).
- The cropped area-2 build with the same swap rendered 14,4 W in the same PORSLICE design (`T14g/16-area2-up.png`, 99.12%).

### 4.3 Ranked causes (HYPOTHESIS; none established)

1. **The engine's resource use with full-size sets in the slice design** (the best fit with the code): each set is now 50 K, against
   the 24-38 K sub-GLIBs the loader was written for (`src/engine/boot.c:12937-13010`, "three groups now cost ~100K"); the FAR-pool
   comment says that pool exhaustion surfaces as a DISK READ ERROR or a prompt, not a clean failure. Area 4 (a single-area design)
   gave a DISK READ ERROR too, which is the same family. The single-area full-size builds for areas 3, 6 and 8 ran; area 2 is the
   only full-size build run in PORSLICE. **Not tested.**
2. **The swap 11:14 with full-size sets** (weak: no layout effect, and the same swap ran cropped).
3. A content effect of the pixels (not measurable statically).

### 4.4 Candidate data-only fix (unverified)

`data/work/gfx-p5/area2-fullsize-fixed/` (`--area 2 --block 2 --record 0 --group-blocks 2,4,1 --bearing region0 --fullsize`, no swap;
validator 0 problems; TLB `8X8DC.TLB`). Model: 98.72% identity mean (115 of 132 at 99%+), against 98.98% with the swap.
**Pitfall found and recorded:** the swap build was first scored with an identity-bound module and gave 90.25%, which is a binding
mismatch, not a model result. Bind the module with the build's manifest (`tools/por_to_frua.py --manifest <build>/build/manifest.json`);
then the swap variant gives 98.98%. The module for the swap variant is `data/work/gfx-p5/dos/area-2-swap/POR2B20.DSN/GEO002.DAT`.

## 5. What needs DOS (one agent at a time; a message before each stop; SAVE backup first)

Nothing here was run. Ordered so that each run answers one question.

1. **Area 2, the hang (the decisive pair).**
   - D2a: **no-swap full-size in PORSLICE** (`area2-fullsize-fixed/8X8DC.TLB`), start 15,4 W, then 14,4 S and 14,4 W. Predicted 98.7%
     (identity mean; the cell-level number is in `a3e-area2-full-noswap/`).
     If it runs at about 98-99%: the swap (or its pixels) is the cause, and the no-swap build is the fix (cost 0.26 points).
     If it hangs at 15,4 W: the swap is not the cause (go to D2b).
   - D2b (only if D2a hangs): **swap full-size in a single-area design** `POR2B20.DSN` (`data/work/gfx-p5/dos/area-2-swap/`, with the
     swap TLB `data/work/gfx-a3h/area2/full-r0/8X8DC.TLB`). If it runs: the slice design (pool or resources) is the cause. If it hangs: the
     pixels or the engine path, next step a per-id split.
2. **Area 5** (design `POR5B4`, TLB `area5-fullsize/8X8DC.TLB`, the spill build): identity cells where the model says 1.00 (geom):
   2,0 W; 0,5 W; 14,3 E; 9,0 W; 14,2 W. Pass if >= 98%. Then one low cell as a control: 4,10 S (model 0.40).
3. **Area 7** (design `POR7B17`, TLB `area7-fullsize/8X8DC.TLB`): 7,4 S; 6,9 S; 14,4 N; 10,4 N; 8,1 S (predicted >= 0.99). Pass >= 98%.
4. **Area 6 row 16** (the backdrop test): area 6 full-size, cell 5,9 S, with the backdrop picture variant (48/48 `BACK.TLB`) against the
   stock one. HYPOTHESIS: the 72 row-16 pixels disappear with the variant. Gain if they do: +0.93 points at 5,9 S (+88 px = 1.14 at 5,7 W;
   +20 px = 0.26 at 6,9 W).
5. **Area 1 floor step** (4,7 S, rows 44-47, columns 0-15, 32 grey pixels): confirm on DOS only. No data fix is proposed.

## 6. Residual analysis (c), detail

- **Area-1 floor step (MEAS, `data/work/gfx-p5/scratch/a1_step.py`, `a1_explain.py`, scratch, not committed).** Module
  `data/work/gfx-p5/dos/area-1/POR1B18.DSN/GEO001.DAT`, TLB `gfx-a3h/area1/full-r0`. The walk at 4,7 S (10 calls: runs A, B, C, E, F, G, J)
  has no run-H call, and the walk from the PoR geometry (`GEO1.DAX` block 18) gives the same calls. The run rectangles that reach
  columns 0-1 at rows 40-47 are run H only. The 32 grey pixels are covered by no opaque piece pixel of any call in any set (stored
  placement). Cause: not established. The walk model misses a PoR draw at this cell.
- **Area-6 row 16 (MEAS).** Static model at 5,9 S: 1.000 (geom and raw). At 5,7 W: 0.977 (geom). The row-16 pixels of DOS are one row
  wide and span 72 to 88 columns. A single wall piece can make a one-row band, so this is not ruled out as a wall error, but the
  static model draws the same walls at 5,9 S with no error. HYPOTHESIS: the backdrop band edge at row 16 (the DOS picture, not the
  wall tables). Not established.

## 7. Files

- Tools (new): `tools/gfx_walls_census.py`, `tools/gfx_walls_validate.py`, `tools/gfx_walls_render_search.py`.
- Tools (extended, defaults unchanged): `tools/gfx_wallset_build.py` (`--group-records`, `group_records=None` default).
- Tests (new, 19 pass): `tests/test_gfx_walls_validate.py` (7), `tests/test_gfx_walls_census.py` (6, one needs the install),
  `tests/test_gfx_walls_render_search.py` (4, two need the install and the saved surveys), `tests/test_gfx_walls_group_records.py` (2).
  Existing, unchanged and passing: `tests/test_gfx_wallset_build.py` and `tests/test_gfx_size_ids.py` (31), `tests/test_gfx_a3_report.py`
  (10). Run with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD"`.
- Data (git-ignored): `data/work/gfx-p5/census/`, `search-area5/`, `search-area7/`, `area5-fullsize/`, `area7-fullsize/`,
  `area2-fullsize-fixed/`, `validate-stock/`, `validate-builds/`, `a3e-area5/`, `a3e-area7/`, `a3e-area2-full-swap-manifest/`,
  `a3e-area2-full-noswap/`, `dos/area-{1,2,5,7}*/` (modules), `scratch/` (diff and residual scripts).

## 8. Open items

1. The area-5 low views (section 3.2): the module's lost plane-2 cells and door encoding are the first suspects. Not isolated.
2. The swap value (0.26) is worth keeping only if D2a shows the swap is not the cause.
3. The ECL-to-area rule (section 0.2) is 8 of 8 on the survey blocks, but the game's own choice of ECL block on entry is not observed.
4. The render search uses one survey per area. A second survey of the same area would test the 24/24/1 and 7/8/23 winners.
