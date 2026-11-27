# G-ART A3h: full-size wall pieces and the engine's depth -1 wrap (areas 1, 2, 3, 4, 6, 8)

**Status: STATIC, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** No DOS window was stopped or started for this task.
The DOSBox-X window PID 29176 is still running the area-2 rebuild at 14,4 S. Nothing under `src/`, the retail install or the
PoR install was written. Nothing committed. Plan: [por-conversion-plan.md](por-conversion-plan.md) (GOAL G-ART, A3h, not edited).
Prior: [gfx-a2b-view-diff.md](gfx-a2b-view-diff.md), [gfx-a2d-row0-bearing.md](gfx-a2d-row0-bearing.md),
[gfx-a3e-cell-map.md](gfx-a3e-cell-map.md), [gfx-a3-all-areas.md](gfx-a3-all-areas.md).

Labels: **MEAS** computed by a named tool run on named files. **OBSERVED** read from a DOS screenshot or a PoR capture.
**ASSUME** a value not checked. **HYPOTHESIS** not yet tested in DOS.

## 0. Answer in short

1. **The brief's hypothesis is half right.** Cropping does hurt (MEAS: the cropped build has 13,103 wrong pixels from the
   facet-0 G far caps, all removed by full size). But the largest remaining error is not the crop. It is a rule in the engine's
   fold that the A1 table got wrong (section 3).
2. **The engine's depth -1 wrap (MEAS against one DOS capture, OBSERVED screenshot).** A run-J call (depth -1) of facets 2..4
   draws the group's facet-0 piece **idx 1** as its near piece and draws no far cap. It never draws idx 20, 29 or 38 at depth -1.
   So the "9 lost claims" of A1/A3 are not lost: the engine never reads them. With this rule the model matches the DOS capture
   `frua-dos-shots/T14j/11-area3-4-6-S.png` (4,6 S) at **99.64%**, against **73.18%** without it. The 2,049 mismatched pixels
   at that cell were all run-J pixels where the model drew grey (EGA 7) and DOS shows floor (EGA 6). Source: `boot.c:14762-14766`.
3. **Full-size pieces (MEAS, static).** Cut every piece at the whole PoR region of its depth, with `ybear = 8` for runs A..G and J,
   `0` for H and I (`--fullsize`, section 4). Identity geom mean over the survey views, with the wrap rule:

   | area | views | cropped + region0 | **full-size + region0** |
   |---|---:|---:|---:|
   | 3 | 60 | 96.64% | **99.94%** |
   | 1 | 60 | 96.94% | **99.62%** |
   | 8 | 60 | 96.93% | **99.79%** |
   | 2 | 132 | 97.54% | **98.98%** |
   | 4 | 60 | 96.57% | **98.55%** |
   | 6 | 60 | 96.06% | **98.27%** |

   Without the wrap rule (the model as it stood): area 3 91.15% -> 93.47%; area 2 94.15% -> 95.02%; area 1 93.67% -> 95.89%;
   area 4 91.82% -> 92.56%; area 6 93.30% -> 95.05%; area 8 94.77% -> 97.25%. All MEAS.
4. **Model bug fixed as a side effect (MEAS, DOS-checked).** The original model put a row-0 call on pane line 8. The stock TLB puts
   it on line 0. With line 0 the model matches the area-2 DOS capture `T14j/23-area2-14-4-S.png` at 98.99%, the value measured
   in DOS in T14.19; with line 8 it gave 96.66%. The survey identity mean for area 2 moves 0.9026 -> 0.9415 (section 2).
5. **Gate for DOS (brief step 4): met statically, DOS not run.** Area 3 full-size predicts 99.94% (gate: >= 95%). The
   full-size area-3 build is not yet seen in DOS, and the wrap rule has one DOS-checked cell beyond the existing ones. Two window
   stops would be needed (section 7). I did not stop the live window: the brief requires a message to the orchestrator before each
   stop, and I cannot confirm that channel from here. Needs a go-ahead.

## 1. Call origins per FRUA idx (task 2; MEAS on stock set 5, read only)

Table: `data/work/gfx-a3h/call-origin.json` (47 rows; scratch script in the session scratchpad).

- **Call line (MEAS, stock, ASSUME that stock facet-0 `ybear` is the real offset).** A walk call at row r, col c has its engine call
  point at x = 8c and y = 0 for r = 0, else y = 8r + 8. Evidence: every stock facet-0 piece has ybear 0. For runs A..G the stock
  piece is the region with its first cell row dropped, so its top is 8r+8 (the region top + 8). For H and I (no row dropped) the
  top is 0. The H and I overlays of facets 2..4 (ybear -21, -26, -25, -29, -21) end at pane row **88** exactly, six of six, only
  with line 0; with line 8 they would end at 96. OBSERVED fact: `boot.c:14668-14670` swap, and the stock pattern.
- **Piece top-left** = (8c - xbear, call_y(r) - ybear). Stock top-left per idx is in the JSON (`stock_top_left_xy`).
- **Overlays.** Facets 2..4 use negative ybear (-2 to -29) to push a short overlay down. Their bottoms sit at the region bottom
  within about 4 rows (MEAS). They are perspective shapes, not region-sized.
- **Draw order (MEAS of `pp.draw_far/mid/near` and `boot.c:14762-14796`).** Per walk call: far cap first (facets 2..4 only, idx
  d+2, facet 0 of the same group), then near. The walk runs far, mid, near with one step back between passes.
- **Full-size bearing (MEAS by the builder check).** The region origin is (8c, 8r). The call point minus that origin gives
  `ybear = call_y(r) - 8r` = **8** for runs A..G and J, **0** for H and I; `xbear = 0`.

## 2. Model and calibration (MEAS)

- `gfx_a2b_view_diff.piece_origin(row0_line=...)` and `predict_walls(row0_line=...)`: default 8 (unchanged results).
  `gfx_a3e_cell_map --row0-line 0` selects the stock line. Tests: `tests/test_gfx_a2b_view_diff.py` (+3).
- Area 2 14,4 S (`T14j/23-area2-14-4-S.png`, TLB = work copy `gfx-a3e/area2-241`, module PORSLICE GEO010): line 8 -> 96.66%,
  line 0 -> **98.99%** (the DOS-measured value; runs `data/work/gfx-a3h/cal-area2-r0`, `-r8`).

## 3. The wrap rule (MEAS on one DOS capture; source read)

- Source: `jt200` (`boot.c:14752-14796`). After `sub++`, `if ((sub & 0xff) == 10) { sub = 0; if (code > 2) code = 1; }`. Facets 2..4
  have code 3..5, so at the wrap they are rerouted to the facet-0 branch: near = idx `sub + 1` = **1**, and no far cap.
  The run J call is the wrap (depth -1). Facet 0 (idx 1) and facet 1 (idx 11) keep their own pieces.
- Test: `wrap_test.py` (scratch): model with the rule vs `11-area3-4-6-S.png`: **99.64%** (without: 73.18%). The 4,8 W capture
  `12-area3-4-8-W.png` is 99.95% without the rule and is unchanged by it (no facet 2..4 run-J call there).
- Over all 60 area-3 survey views (MEAS, `collide.py` scratch), with the rule off:
  - cropped: 40,434 wrong wall pixels: run J 26,136 (the shared idx 29 and 38), run G far caps (idx 8) 13,103, the rest 1,195.
  - full-size: 30,353, every one run J (shared idx 29 and 38, plus idx 1 far cap 280). The far-cap error is gone.
  The rule removes all of the run-J error: with it, the remaining wrong pixels are not in run J.
- **The shared index claims are dead.** A1 and A3 gave idx 20, 29, 38 to the facet 1..3 depth 8 piece (lower facet wins) and
  `collisions()` lists facets 2..4 depth -1 as lost. Under the rule the engine never reads those claims. The builder's current
  choice is therefore harmless, and the "9 lost claims" are not a blocker. (Stated as HYPOTHESIS until the DOS check.)

## 4. `--fullsize` in the builder (task 3)

- `tools/gfx_wallset_build.py --fullsize` (default off): every written piece is cut at the whole PoR region of its depth (no
  crop, top cell row kept), with `--bearing region0` required (refusal otherwise). Summary `variant.cut = "fullsize"`.
  Default output is byte-identical in its logic (`test_default_cut_is_unchanged_by_the_fullsize_option`).
- Coverage (MEAS): 141 of 141 written pieces exact (cropped build: 6 exact, 135 cropped; 9 lost claims in both, not cut).
- Piece sizes now depend only on depth: A 16x8, B/C/D 32x8/8/24, E/F/G 64x16/16/56, H/I 88x16. Max piece 88x56. Engine limits:
  the 8-byte header holds h as 16-bit and w as 8 cells, so no header overflow (MEAS). Any scratch-size limit in the engine is
  **UNKNOWN** until DOS.
- Tests: `tests/test_gfx_wallset_build.py` (25 pass, +5). Output: `data/work/gfx-a3h/area{N}/{cropped-r0,full-r0}/` (TLB and build).

## 5. Predicted match per area (task 3; MEAS of `gfx_a3e_cell_map` with `--row0-line 0`)

See section 0 item 3 for the means. Cells (identity geom, PoR survey view, full-size + region0 + wrap):

| area | survey cells (geom) | cropped + wrap at the same cells |
|---|---|---|
| 3 | 3,6 S 1.000; 4,6 S 1.000; 4,8 W 1.000 | 0.9985; 0.9963; 0.9973 |
| 1 | 4,6 S 1.000; 4,7 S 1.000 (raw cyan sky 0.57 / 0.75; white-sky what-if not run) | 1.000; 1.000 |
| 8 | 4,9 S 0.9959; 5,7 N 1.000 | 0.9882; 0.9797 |
| 4 | 8,11 S 1.000; 4,9 S 1.000 | 1.000; 0.9944 |
| 6 | 5,9 S 1.000; 5,7 W 0.9773 | 0.9682; 0.824 |
| 2 | 14,4 cells not in the survey key set; DOS 14,4 S model 98.99% (region0 cropped build) | - |

Scoring is geom (background-independent) and raw (with the as-built backdrop, picture 8 of `gfx-a4-var/dos/BACK.TLB`).
Area 1 raw is low because the backdrop is cyan and PoR's sky is white (EGA 15): a known colour-plan item, not a wall error.

## 6. Limits, UNKNOWN and ASSUME

- **ASSUME: call line** (section 1), checked only through the stock data and one DOS cell per rule.
- **MEAS only on one DOS cell** for the wrap rule (4,6 S) and the stock calibration (14,4 S). 4,8 W and 14,4 S are consistent with it.
- **UNKNOWN: engine piece size limits**, and whether full-size pieces change the draw clipping at pane edges (the model clips to 88).
- **UNKNOWN: the row-0 line of runs H and I in the DOS engine** beyond the stock bottoms (A2d used the same value; now 0 is
  MEAS-consistent).
- **Not done:** no DOS run of the full-size build. The area-6 and area-8 DOS checks were not repeated.
- Tool caveat: `Pillow` is not installed here and not in the project's declared dependencies. The DOS-capture scores used a
  scratch stand-in for `PIL.Image.open` built on `tools/por_view_tiles.read_png` (in the session scratchpad, not in the repo).
  Installing Pillow, or a fallback in `gfx_a2b_view_diff.sample_dos`, would make these tools run as written.

## 7. The DOS step (not run; needs a go-ahead)

Plan if approved: (1) SAVE backup to `data\work\frua-dos-backup-T14k` (per the brief), message the orchestrator, stop PID 29176;
(2) design `data/work/gfx-T14j/dos/area-3/design-a5/POR3B14.DSN` with the full-size area-3 TLB (`data/work/gfx-a3h/area3/full-r0/8X8DC.TLB`)
in the work copy; start `por_frua_dos.py --visible` (no `-I`), keys `T E S T ENTER` at UA's own prompt; screenshots to
`data\work\frua-dos-shots\T14k\`; measure 4,6 S, 4,8 W and 3,6 S with the same box; (3) SAVE backup `-r2`, message, stop; restore the
area-2 rebuild (sha `38504021...`, design PORSLICE) and check 14,4 S >= 98.99%. Pass criteria: 4,6 S >= 98%, 4,8 W >= 99%.

## 8. Files

- Tools edited: `tools/gfx_wallset_build.py` (`--fullsize`), `tools/gfx_a2b_view_diff.py` (`row0_line`, `wrap_rule`,
  `WRAP_RUN`), `tools/gfx_a3e_cell_map.py` (`--row0-line`, `--wrap-rule`).
- Tests edited: `tests/test_gfx_wallset_build.py` (25), `tests/test_gfx_a2b_view_diff.py` (40). Also pass unchanged:
  `test_gfx_a3e_cell_map.py` (14), `test_gfx_a3_report.py` (10), `test_gfx_design_area.py` (6).
- Outputs (git-ignored): `data/work/gfx-a3h/` (builds and TLBs per area and variant, `area{N}/run-*` reports, `all-areas.done`,
  `wrap-all.done`, `call-origin.json`, `area3/panel-3-6-4-6-4-8.png`, `area3/farcap-diag.json`).
- Scratch (not in repo): session scratchpad `run_with_pilshim.py`, `collide.py`, `dos_attr.py`, `wrap_test.py`, `call_origin.py`.

## 9. DOS results (MEAS of DOS screenshots against PoR survey views or PoR captures; the scanned box 56,107,232,320 and the fixed box 56,107,234,322)

Captures: `data/work/frua-dos-shots/T14k/` (side-by-sides `cmp/t14k-*-panel.png`, match `cmp/t14k-*-match.json`). Window stops
used: 4 for the brief's plan plus one approved fifth stop (section 9.3). Final window: PID 42852, restored area-2 build.

| area / build | cell | predicted (static, geom / raw) | DOS scan box | DOS fixed box | T14j cropped DOS (scan) |
|---|---|---:|---:|---:|---:|
| 3 fullsize | 3,6 S (start) | 1.000 / 1.000 | **99.92%** | 97.47% | 87.58% |
| 3 fullsize | 4,6 S | 1.000 / 1.000 | **99.92%** | 96.42% | 84.97% |
| 3 fullsize | 4,8 W | 1.000 / 1.000 | **99.92%** | 96.11% | 82.88% |
| 8 fullsize | 4,9 S (start) | 0.996 / 0.980 | 97.59% | 93.71% | 79.82% |
| 8 fullsize | 5,7 N | 1.000 / 0.985 | 98.45% | 90.46% | 71.73% |
| 8 fullsize | 3,11 W | not in survey report | 98.97% | 88.46% | 71.86% |
| 6 fullsize | 5,9 S (start) | 1.000 / 1.000 | 99.07% | 82.49% | 91.63% |
| 6 fullsize | 5,7 W | 0.977 / 0.977 | 96.73% | 64.14% | 74.95% |
| 6 fullsize | 6,9 W | not in survey report | 98.93% | 75.97% | 82.57% |
| 2 restored (cropped, region0, swap 11:14) | 14,4 S | 98.99 (earlier) | 98.99% | 94.54% | 98.99% |
| 2 restored | 14,4 W | 99.12 (earlier) | 99.12% | 96.07% | 99.12% |
| 2 fullsize | 14,4 S/W | predicted 98.98 (survey mean) | **not measured**: window hung | - | - |

Notes. The area 3, 8 and 6 DOS checks compare the DOS pane with the PoR survey renders (`synth-area*`), like T14j. The area 2 checks
compare with the PoR captures `turn1.png` (S) and `step1.png` (W), like T14j. The restored area-2 build reproduces the T14j
numbers exactly (98.99 / 99.12 scan), so the scoring path is the same.

### 9.1 Residuals (DOS against PoR, scanned box; pixel counts from row histograms, OBSERVED)
- Area 3: 6 px per cell, one pixel each on several rows between 1 and 16 (sky edge). Nothing else.
- Area 8 4,9 S: 187 px, of which 152 on rows 43–47 (the floor edge, the horizon band across the left) and 8 on row 9.
  Visually, three small crenellation blocks sit at the top of the centre wall (panel `t14k-area8-4-9-S-panel.png`).
- Area 8 5,7 N: 120 px, 24 per row on rows 43–47. Area 8 3,11 W: 80 px, rows 41–47.
- Area 6 5,9 S: 72 px, all on row 16. Area 6 5,7 W: 253 px, 88 on row 16 and 165 on rows 12–15 (the grate tops, DOS red bumps
  where PoR has the wall top). Area 6 6,9 W: 83 px, 20 on row 16 and 8 per row on rows 43–47.
- Area 1 4,7 S (static, full-size model, white-sky what-if): 64 px, 16 per row on rows 44–47, all at the left floor
  (columns 0–15). PoR is grey (EGA 7) there and the model draws the backdrop (no wall). Cause **UNKNOWN**. It is the floor
  step that T14.19 saw in DOS, so the same residual exists in both.

### 9.2 Row-16 result (MEAS)
- Area 3, full-size: 1 px on row 16 in each of the three cells (cropped build, T14j: 73 of 78 mismatches on row 16 at area 2 14,4 S
  in T14.20). **The row-16 loss is removed in area 3.**
- Area 8 4,9 S: 8 px on row 16; 5,7 N and 3,11 W: 0.
- Area 6: **not removed.** 72 px (5,9 S), 88 px (5,7 W), 20 px (6,9 W) on row 16. HYPOTHESIS: a wall-top piece boundary of area 6's
  sets (set 6 / set 2 art), not the crop. Not analysed further.
- Area 2 full-size: not measured (no row-16 result).

### 9.3 Window log (stops and state)
- Stop 1: PID 29176 (area-2 rebuild, cropped) stopped after SAVE backup `data\work\frua-dos-backup-T14k`. Area-3 full-size
  window started as PID 26692. Measured 3 cells.
- Stop 2: PID 26692 (area 3) after SAVE `-r2`. Area 8 full-size started (PID 21340). Measured 3 cells.
- Stop 3: PID 21340 (area 8) after SAVE `-r3`. Area 6 full-size started (PID 18424). Measured 3 cells.
- Stop 4: PID 18424 (area 6) after SAVE `-r4`. Area 2 **full-size** started (PID 12688). It loaded 15,4 W but then ignored every
  key (up, right, enter, esc; the DOSBox log stopped growing). Its TLB sets are 50,244 bytes each, the same size as area 3, 6 and 8,
  which ran, so size alone does not explain it. Cause **UNKNOWN**.
- Fifth stop (approved): PID 12688 after SAVE `-r5`. Restored the previous area-2 rebuild (TLB sha 38504021, e3b8 backdrop,
  PORSLICE with its saved party). It responded at once and measured 98.99 / 99.12 at 14,4 S / W. **Left running: PID 42852.**

### 9.4 Verdict
- Area 3, 8 and 6 full-size builds are far better in DOS than the T14j cropped builds on the same cells (scanned box, +12 to +28
  points). Area 3 reaches 99.92% at all three cells. Area 8 is 97.6–99.0% and area 6 96.7–99.1%.
- Area 2 full-size is **unmeasured** (the window hung). Its survey prediction is higher (98.98 against 97.54), so it is still a
  candidate; it needs a stop of its own to measure, and the investigation of the hang comes first.
- The wrap rule (section 3) is supported by the three area-3 DOS cells (3,6 S, 4,6 S, 4,8 W), and the area-2 14,4 cells are
  unchanged by it, with no contradiction. The area-3 full-size match is the strongest evidence for both the full-size and the wrap rule together.
