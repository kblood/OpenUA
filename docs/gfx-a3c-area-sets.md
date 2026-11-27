# G-ART A3c: which WALLDEF sets each area uses, and why area 4 does not match yet

**Status: A3c, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** Nothing committed. The DOS measurement of area 4 is NOT done (section 5). Labels: **MEAS** computed by a named run; **OBSERVED** read from a screenshot or file; **HYPOTHESIS** not established. Prior: [gfx-a3-all-areas.md](gfx-a3-all-areas.md), [gfx-a3-dos-area4.md](gfx-a3-dos-area4.md), [gfx-a2b-view-diff.md](gfx-a2b-view-diff.md), [por-wallset-match.md](por-wallset-match.md).

## 1. Winning WALLDEF blocks per area (MEAS, exhaustive triple search)

Every triple of single-record blocks in `WALLDEF{n}.DAX` was rendered with `tools/por_render_view.py` (`run()`) against the PoR-engine survey of the area's block (`data/work/por-survey/synth-*`, real PoR renders). The driver was a scratch script, not committed.

| area | survey | blocks in WALLDEF | triples at 100% (exact views) | table (por-wallset-match) | verdict |
|---:|---|---|---|---|---|
| 1 | GEO1_18 (60) | 1,3,5 | **1/3/5** only | 1/3/5 | agrees |
| 2 | GEO2_20 (132) | 1,2,4,9,19,23 | **2/4/1** only | 2/4/1 | agrees |
| 3 | GEO3_14 (60) | 1,3,5 | 1/3/1, 1/3/3, 1/3/5 (set 3 unconstrained) | 1/3/5 | agrees (set 3 not identifiable) |
| 4 | GEO4_21 (60) | 1,3,5,9,20 | **1/5/9** only | 1/3/20 | **differs** (3 to 5, 20 to 9) |
| 6 | GEO6_1 (60) | 1,2,6,9,17 | 2/6/x for all five x (set 3 unconstrained) | 2/6/6 | agrees |
| 8 | GEO8_16 (60) | 1,3,9,17,18,20,23 | **9/20/23** only | 17/18/none | **differs**; table entry not reproduced |

Runner-up triples are 2 to 8 points lower (area 4: 1/20/9 at 97.96%, 1/3/9 at 97.92%). Area 8's 17/18/none reaches no 100% triple. Sets that no survey view draws are unconstrained, so a tie in set 3 is not evidence (areas 3 and 6).

**Why area 4's table entry differs (HYPOTHESIS, from the table's own method).** `por-wallset-match` section 3 assigns sets to blocks from the `LOAD_PIECES` census of `ECL4.DAX`, using the conservative framing and the lowest block id first. That section says the ECL-to-area match is an assumption. The survey renders are real PoR code running the area, so their set ids are what the game loaded. The census-based table is therefore a prediction that the render refutes for area 4. For areas 1, 2, 3 and 6 the two agree.

## 2. Builder option (default unchanged)

- `tools/gfx_wallset_build.py --group-blocks B1,B2,B3` already takes per-set blocks (A3). Area 4 with the render winner is `--group-blocks 1,5,9`. No default changed.
- New `--size-ids I1,I2,I3` (with `--ref-dc`): each group's piece sizes come from the stock FRUA set its art id names (ids 1..9 = 8X8DB entry id; ids 10..16 = 8X8DC entry id minus 9). With no option, all groups use one reference set (DB entry 5), as before.
- Tests: `tests/test_gfx_size_ids.py` (6 passed). `tests/test_gfx_wallset_build.py` and `tests/test_gfx_a3_report.py` (30 passed), run with `OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL` set.
- **OBSERVED reference layout (MEAS):** `8X8DB.ctl` entries 1..9 are the DB sets; entry 0 is a 38-byte header. `8X8DC.ctl` entries 1..7 are DC sets 1..7 (ids 10..16). The A1 to A3 builds took every group's sizes from DB entry 5 (id 5), not from ids 14..16. With `--size-ids 14,15,16` the exact-size pieces rise from 6 to 12 of 150 claims. The DOS engine uses stored sizes, so this matters only through cropping.

## 3. Area 4: what the predictor says (MEAS, 60 views, pixels within 30 per channel)

Predictor: the engine model of `tools/gfx_a2b_view_diff.py` (stored bearings, far caps), with area-4 constants patched in a scratch driver. The module GEO015 and the survey views agree cell for cell: module (row 8, col 11) facing S equals PoR (8,11) facing S (MEAS).

**Correction to A3b:** the DOS position "11,8" is (col 11, row 8), which is PoR (8,11). The DOS facing S is the PoR facing S. The A3b assumption "source S = design E" was wrong, so its E test compared a different cell.

| variant | backdrop | 60-view share |
|---|---|---:|
| 1/5/9, blit bearing | DOS picture 8 (sky to row 16, floor from 72) | 62.1% |
| 1/5/9, region0 bearing | same | 67.9% |
| region0 + per-group stock sizes (`--size-ids 14,15,16`) | same | 68.0% (no gain) |
| 1/5/9, region0, far caps off | split at row 48 | 82.3% |
| **1/5/9, region0 (candidate)** | split at row 48 | **88.1%** |
| region0 + sizes | split at row 48 | 87.6% |
| + swap 4:11 (best of 105 pair swaps) | split at row 48 | 91.1% (not used) |

- **Backdrop (MEAS, scan of split rows).** The PoR learned background of every area survey is sky (cyan) for cell rows 0..5 and floor (brown) for rows 6..10, which splits at pane row 48 (`prv.learn_background`). Area 2 is unaffected by the split: the static prediction gives 97.5% (S) and 94.1% (W) against the turn1 and step1 captures with either split. The DOS picture 8 split (17/72) is area-2-specific. For the 1/3/20 set the predictor gives 71% against PoR with 48/48, against 40% with 17/72.
- **Validation of the predictor against DOS (MEAS).** The existing DOS S-view screenshot `08-begin-b.png` (1/3/20, blit, 17/72) is reproduced at 77.5%. The E-view `13-r0f2-11-8-E.png` is reproduced at 89.0%, but that is a different cell. With 48/48 the prediction for the S screenshot falls to 42.7%, so the DOS game would need the 48/48 backdrop for area 4 to match PoR. **Not measured in DOS** (section 5).
- **Centre door (OBSERVED in the prediction; HYPOTHESIS for DOS).** With 1/5/9 the wooden grate door draws at the centre using the identity nibbles, so no `door_bindings` are needed. With 1/3/20 the slot art is brick and no grate appears, which fits the earlier "missing door" report: the wrong block caused it, not a missing binding.
- **Far caps (MEAS).** Removing them costs about 6 points, so they stay. The residual error is wall pixels where PoR shows floor (rows 48 to 87). These are mostly the far-cap stone art of group 1 facet 0 (slot 1) and the bottom piece rows. HYPOTHESIS: piece bearings or bottom-row placement. Not isolated.

Side-by-side (PoR | predicted | DOS S shot of 1/3/20): `data/work/gfx-a4-var/cmp/S811-ref-pred-v2-dosS.png`. Viewed: PoR shows a wooden grate door and an eave pattern on cyan sky. The 1/5/9 prediction shows the grate and the eave, but also a dark beam band and a stone band where PoR has floor. The DOS shot shows brick, the 1/3/20 art.

## 4. Area-4 root causes, ranked

1. **Wrong blocks** (MEAS): 1/3/20 gives brick and no door; 1/5/9 gives the PoR door and eave. On the same views, 62% against 40% before the other fixes.
2. **Backdrop horizon** (MEAS on the predictor; HYPOTHESIS for the DOS game): DOS draws picture 8 (sky to row 16, floor from 72), while PoR's background splits at row 48. Worth about 12 points over 60 views.
3. **Bearing for call row 0** (MEAS on the predictor): region0 adds about 6 points, the A2d rule, now also on area 4.
4. **Coordinate confusion in A3b** (OBSERVED from the file set): the E test was the wrong cell; the S view is the comparable one.
5. Sizes: no gain. Far caps: they help. Swap 4:11: about 3 points more, but it needs a re-bound module, which was not built.

## 5. DOS status (OBSERVED)

- **Window 1** (area-2 v2, PID 17464) was stopped after a SAVE backup to `data\work\frua-dos-backup-T14g` (19 files). The area-4 candidate was prepared in the work copy: `game/POR4B21.DSN` (GEO015, identity binding), `8X8DC.TLB` from `data/work/gfx-a4-var/v2-r0/tlb`, `BACK.TLB` from `data/work/gfx-a4-var/dos/BACK.TLB` (48/48), and the roster from `frua-dos-backup-T14e-r6`.
- **Window 2** (area 4, PID 35756) started and reached the UA copy-protection prompt. Nothing was typed there at that point; the orchestrator's correction (which allows `test`) arrived after this stop. Stopped after a SAVE backup to `data\work\frua-dos-backup-T14g-r2` (15 files).
- **Window 3** (area-2 v2 restored, **PID 32636, running**): the protection prompt was passed with `test`, roster GENA added, BEGIN ADVENTURING at 15,4, one step up to 14,4. Screenshot `data/work/frua-dos-shots/T14g/16-area2-up.png`. `gfx_a2c_dos_por.py` against `step1.png` (W) gives **99.12% (7676/7744)**, the same as before. The box `[56,107,232,320]` is the one fitted on area 2, not refitted here.
- **Area-4 DOS measurement: NOT done.** Measuring it needs the area-2 window stopped (one stop), and then the area-4 window stopped again to restore area 2 (a second stop). The orchestrator allowed one extra stop, so the second one was not taken without confirmation.

## 6. Recommended generalisation rule for areas 1, 3, 6, 8 (HYPOTHESIS until DOS)

1. Pick blocks by the exhaustive render search over the area's survey. A unique 100% triple is the answer; ties on unconstrained sets are fine. Areas 1, 3 and 6 already agree with their table entries. Area 8 needs 9/20/23 (render) in place of 17/18/none.
2. Backdrop horizon = the survey's learned background split (rows 0..5 sky, 6..10 floor, i.e. pane row 48) for each area.
3. Bearing region0 for call row 0.
4. Sizes from the group's own stock set only if a DOS run shows a gain (no predicted gain on area 4).
5. Swaps only after the predictor and DOS agree. The far-cap group-0 facet-0 art (slot 1) is the candidate.

## 7. Files

- Builder option `--size-ids` / `--ref-dc`: `tools/gfx_wallset_build.py`. Test: `tests/test_gfx_size_ids.py`.
- Builds (git-ignored): `data/work/gfx-a4-var/{v1-blocks,v2-r0,v3-r0-sz,v4-r0-sz-f2,ref-1-3-20-r0-f2}/`, with TLBs under `*/tlb/`.
- Scratch drivers (triple search, area-4 predictor, 60-view evaluation, swap scan): session scratchpad, not committed.
- DOS screenshots: `data/work/frua-dos-shots/T14g/` (01 to 16). Comparison PNGs: `data/work/gfx-a4-var/cmp/`.
