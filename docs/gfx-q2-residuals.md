Status: STATIC, read-only for every input, playable: false. DOS runs: none. Window stops used: 0.
No commit. No edit to an existing file. Labels: OBSERVED = read from a file or a grep of source; MEAS = measured
by `tools/gfx_q2_residuals.py` on named files; ASSUME = taken without proof, named where used; HYPOTHESIS = not settled.

Tool: `tools/gfx_q2_residuals.py` (new). Test: `tests/test_gfx_q2_residuals.py` (new). Results:
`data/work/gfx-q2/t-q2/gfx_q2_residuals.json` and `.md`. Candidate BACK files: `data/work/gfx-q2/t-q2/candidate/`.
Run: `python tools/gfx_q2_residuals.py --install "G:/Games/Pool of Radiance" --out data/work/gfx-q2/t-q2`.

## 1. Inputs (ASSUME where marked)

| view (x,y facing) | PoR walk | module GEO (design) | BACK and 8X8DC | DOS screenshot | survey |
|---|---|---|---|---|---|
| area 1, 4,7 S | `GEO1.DAX/18` | `gfx-p11/1/POR1B18.DSN/GEO005.DAT` (renumbered to start area 5) | `gfx-p4/pkg/area1-level/DISK2/` | `frua-dos-shots/T15d/26-W1-4-7-S.png` | `por-survey/synth-area1-GEO1_18` (WALLDEF 1,3,5) |
| area 6, 5,9 S | `GEO6.DAX/1` | `gfx-p11/6/POR6B1.DSN/GEO006.DAT` | `gfx-p4/pkg/area6-level/DISK2/` | `frua-dos-shots/T15a/27-A6-variantA-5-9-S.png` | `synth-area6-GEO6_1` (2,6,6) |
| area 7, 7,4 S and 8,1 S | `GEO7.DAX/17` | `gfx-p11/7/POR7B17.DSN/GEO007.DAT` | `gfx-p4/pkg/area7-level/DISK2/` | `frua-dos-shots/T15e/D02`, `D05` | `synth-area7-GEO7_17` (7,8,23) |

ASSUME: these are the inputs the DOS shots were taken with (the T15d/T15e/T15a notes name these packages and designs;
the area-1 module GEO is the renumbered one). The module GEO's identity binding is MEAS (`area1..7.json` manifests,
`wall_bindings` identity). The area-1 and area-6 module choice was not re-derived from the run logs.

The T-Q1 a2b report used `GEO2.DAX/20` for the PoR side (OBSERVED: `gfx_a2b_view_diff.load_por` hard-codes it). This
task reads each area's own PoR block. The old report's area-7 walk comparison is therefore not evidence (section 6).

## 2. Per-call draw map (MEAS)

Survey-vs-DOS scanned share, reproduced from the recorded values to 0.00 on all four views (`gfx_p11_dos_score`
metric, box 56,107,232,320, TOL 30): area 1 4,7 S 98.30 (recorded 98.30), area 6 5,9 S 99.07 (99.07), area 7 7,4 S
95.82 (95.82), area 7 8,1 S 96.64 (96.64).

The PoR walk and the module walk are equal (same tuples, same order) on all four views: 10, 18, 14, 15 calls, none missing
either way.

Band = pane rows 44-47. "Uncovered" = a band pixel that no PoR walk call writes.

| view | calls touching band | of them in module | uncovered band px | survey colour under them | DOS colour under them |
|---|---:|---:|---:|---|---|
| area 1 4,7 S | 9 | 9 | 64 (16 per row, cols 0-15) | 6: 32, 7: 32 | BACK picture 8 at that pixel: 64/64 |
| area 6 5,9 S | 15 | 15 | 0 | - | - |
| area 7 7,4 S | 10 | 10 | 224 (56 per row) | 6: 112, 7: 112 | BACK: 224/224 |
| area 7 8,1 S | 8 | 8 | 192 (48 per row) | 6: 96, 7: 96 | BACK: 192/192 |

OBSERVED on the DOS screenshot's own backdrop: BACK picture 8 has sky (index 144) in rows 0-47 and floor brown
(145, 170,85,0) from row 48 in both packages (MEAS of the BACK files; area 1 sky white 255,255,255, area 7 sky cyan
85,255,255). So the uncovered band pixels show the backdrop's sky: EGA 15 (white) in area 1, EGA 11 (cyan) in area 7.

Per-call detail, the calls that matter for the band (MEAS; `calls` in the JSON): area 1 has 9 calls whose footprints
reach rows 44-47 (for example `G 6 1 2 nea8`, footprint 3136 px, 224 px in the band, 0 DOS-sky in the band); in
every case the model's own wall pixels in the band are not sky in DOS (`model_wall_vs_dos.band_wall_dos_sky` = 0 on
areas 1 and 7). So the walls the walk does draw in the band agree with DOS. The disagreement sits only on the
pixels no call covers.

## 3. Causes, ranked (labels on each)

1. **Band, rows 44-47 (areas 1 and 7). MEAS for the pixel set; HYPOTHESIS for the mechanism.**
   The 64, 224 and 192 uncovered band pixels are exactly where the survey colours 6 or 7, and DOS shows the
   backdrop sky. For area 7 7,4 S the band mismatch (224) equals the uncovered count (224); for 8,1 S the band
   mismatch is 192 (T-Q1 section 3 gave 192 of 260). The survey is a model of PoR (`gfx_p11_dos_score`), not a PoR
   capture; that PoR draws 6/7 there is HYPOTHESIS until a PoR capture of these cells is read.
   Area 1's "32 grey pixels" (T15.5, MEAS on that run) is the colour-7 half of the 64; the other 32 are brown (6).
2. **Area 6 row 16 (72 px). MEAS for the pixel count; HYPOTHESIS for the cause.**
   The model draws 72 wall pixels on row 16 and every one of them is sky in DOS (`model_wall_vs_dos.row16_wall_dos_sky`
   = 72 of 72). They come from three far-cap footprints (`E 4 1 2` far6, `G 4 1 2` far8, `G 5 1 9` far8) and from no near
   piece. The survey agrees with the model there (the survey-vs-DOS row-16 mismatch is also 72). So the residual is a
   far-cap draw that DOS does not show on this view, which PoR's model does. The same far-cap index does draw on area 7
   (`G 8 1 9` far8, 7 of 8 px drawn in DOS): not a rule that holds for all far caps. Cause not settled; no candidate.
   The earlier T14k shot of the same cell is pixel-identical in the pane to T15a/27 (`T14k/31` vs `T15a/27`, MEAS, 0
   mismatches), which agrees with T15.8 (OBSERVED there): the stock backdrop does not remove the row-16 residual.
3. **Area 7 row 16 (11 and 16 px) and the rest of area 7 (89 and 52 px).** Not addressed here. Row 16 DOS-sky counts
   are small (2 of 16, 4 of 19 model pixels). The rest sits in rows 0-23 (T-Q1).

## 4. One rule for areas 1 and 7? (MEAS on the survey models)

`band_union` runs over all 60 survey views of each area (`views.jsonl`). For each band pixel, W_k = uncovered in view k
and the survey colour is 6 or 7; C = union of W_k; a conflict is a C pixel that view k' shows as sky (or any colour not 6
or 7) where no call covers it.

| area | union px (rows 44-47) | views with a sky conflict | view-pixel pairs of a colour other than 6/7 | distinct pixels with a 6-vs-7 colour disagreement |
|---|---:|---:|---:|---:|
| 1 | 352 | 0 | 0 | 0 |
| 7 | 352 | 0 | 111 (colours 2, 8, 9 in some views) | 16 |

So on area 1 no uncovered band pixel is ever anything but 6 or 7 in any of its 60 survey views, and on area 7 it is never
sky. One fixed band patch with the colours 6 or 7 fits area 1 without conflict. Area 7 needs the 111 other-colour
view-pixel pairs and the 16 disagreeing pixels handled. The consensus colour per pixel is fitted on these same survey views, so the
fit is in-sample (ASSUME for any out-of-sample use).

**Verdict: the rule is one rule on the pixel set (MEAS, consistent on both areas). Its mechanism is HYPOTHESIS.**

## 5. Candidates and predicted scores (ASSUME: model composite; target = survey render)

Composite = `gfx_a2b_view_diff.predict_walls` (stored placement) over the BACK picture (`a2b.compose`). Calibration:
the composite against the DOS shot with the stock BACK gives 97.47 (area 1 4,7 S), 94.56 (7,4 S), 93.17 (8,1 S), so
the model composite is about 1 to 2 points below the survey-vs-DOS figure. The predicted change is taken against the
survey render, not against the DOS shot. (An earlier pass scored against the DOS shot and reported identical numbers
for both candidates; that was the wrong target, because DOS shows the unpatched sky. Corrected here.)

| view | baseline composite vs survey | A: floor from row 44 (`gfx_dos_backdrop` parameters) | B: per-pixel band from consensus (new writer) |
|---|---:|---:|---:|
| area 1 4,7 S | 97.52 | 97.93 (+0.41) | 98.35 (+0.83) |
| area 7 7,4 S | 91.06 | 92.51 (+1.45) | 93.96 (+2.90) |
| area 7 8,1 S | 90.33 | 91.57 (+1.24) | 92.81 (+2.48) |

- **A** paints rows 44-47 floor brown for the whole row. Parameter-only (`ceiling_rows` 44, `floor_row` 44). Half of
  the band is grey in the survey, so A cannot fit it.
- **B** paints brown (145) or light grey (146, RGB 170,170,170, index unused by picture 8) per pixel by consensus.
  Built by `candidate_band_back` in the new tool; `gfx_dos_backdrop.py` is unedited. Files:
  `data/work/gfx-q2/t-q2/candidate/area1-band/BACK.TLB` (sha 9a81796d... for A; B's sha in the JSON) and
  `candidate/area7-band/BACK.TLB`. Both are DERIVED from the same stock BACK that the DOS shots used.
- The gains are model predictions on the survey target, in-sample. No DOS check exists. The index 146 grey is ASSUME
  until a DOS shot shows it.

**Candidate status: B exists as a static candidate for Q-D3 (area 1) and Q-D6 (area 7). It is not DOS-tested.**
Running it is an orchestrator decision (rule 0 and section 4 of `docs/gfx-plan-q2.md`). A is not a candidate.

Risk for B: it changes rows 44-47 in every view of the area where a pixel is transparent or uncovered. The survey check
covers 60 views per area, but the area-7 "other colour" pixels (111) and the 16 disagreements are real misses.

## 6. Corrections to T-Q1 (`docs/gfx-q1-area7-residual.md`)

- Section 4's `walk_calls_equal: False` for 7,4 S and 8,1 S is not evidence. The a2b report compares the module walk
  with the area-2 PoR block (`GEO2.DAX/20`, hard-coded in `gfx_a2b_view_diff.load_por`). With each area's own PoR block
  the walks are equal on all four views (MEAS). Whether the T-Q1 run used the hard-coded block was not checked (the report
  does not record its inputs); the code makes it the only possibility (OBSERVED).
- Section 3 said "32 grey px at area 1" in T15.5; the measured count is 64 uncovered band px, half grey 7, half brown 6
  (MEAS). T-Q1's area-7 band figures are reproduced (224 and 192 uncovered = band mismatch on 7,4 S and 8,1 S).

## 7. boot.c backdrop path (OBSERVED, read only, `src/engine/boot.c`)

- 3758-3761: `render_3d_faithful` blits BACK.CTL's 88x88 image (`g_back_img`); `load_backdrop` lays the 32-entry
  palette at BACK_PAL_BASE (144..175).
- 3728-3729: `L6ea2` binds the perspective backdrop art for backdrop `id` (`back1<id>`).
- 3843-3853: the Mac lays three trapezoid regions (sky, middle, floor) through JT[116] and JT[1161]; the port draws the
  backdrop picture itself, per band.
- 12318-12332: the backdrop band is CLUT 144..175 and must not be rotated by the walk's palette work.
So the port's band is one 88x88 picture. There is no per-column floor in the engine; a per-column band can only come
from the picture (which is candidate B). This is a reading of comments and code paths, not a run (HYPOTHESIS).

## 8. Not done / blockers

- No PoR capture of the four cells was read; the PoR side is the survey model (HYPOTHESIS for the mechanism).
- No DOS run (rule 0; a Q-D4 run is active). Q-D3 and Q-D6 are not run here.
- Area 1's module GEO (`GEO005`, renumbered) and area 6's module are ASSUME (section 1).
- Area 7 other-colour pixels (111) and disagreements (16) not resolved; candidate B's out-of-sample fit not tested.
- Area 6 row 16 has no candidate: the far-cap draw difference is not explained.
- Tests: one pytest run, `tests/test_gfx_q2_residuals.py` (new, 16 tests) with the three existing files the plan lists
  (`tests/test_gfx_walls_validate.py`, `tests/test_gfx_p11_dos_score.py`, `tests/test_gfx_q1_area7_diag.py`): 34 passed,
  0 skipped. The brief said run only the own file; the plan (which wins on conflict) lists the three existing files for
  this task, so they ran in the same invocation.
