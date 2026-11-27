# G-ART A2c: the two A2b fixes in the A1 builder, run in the DOS FRUA view (cell 14,4, facing S and W)

**Status: A2c measured, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** Nothing under `src/`, the retail install or
the PoR install was written. No PoR codeword was typed (the UA protection prompt got `test`, as in A2). Nothing committed.
Plan: [por-conversion-plan.md](por-conversion-plan.md) (GOAL G-ART, A2c). Prior: [gfx-a2b-view-diff.md](gfx-a2b-view-diff.md),
[gfx-a2-dos-check.md](gfx-a2-dos-check.md), [gfx-wallset-build.md](gfx-wallset-build.md).

Labels: **MEAS** measured by a run of a tool on named files. **OBSERVED** read from a screenshot or file (by eye, or by a
named pixel scan). **HYPOTHESIS** not established. **ASSUME** a constant taken from the A2b analysis.

## 0. Answer in short

1. **F1 (y-bearing) is right for call row 1 and up, and wrong by 8 rows for call row 0.** MEAS: the S door (run G, call row 1)
   has its top at pane row 47 to 49 in DOS, against 48 to 49 in PoR. The W left door (run H, call row 0) has its top at row 33 in
   DOS (F1+F2 build) against 41 in PoR: 8 rows high. HYPOTHESIS: the engine's call line is pane row 0 for call row 0, not 8.
   Stock set 5 supports it: 8 of the 10 stock bearings of runs H and I equal `h - region height` (section 2.2).
2. **F2 (swap PoR slots 11 and 14) removes the black arches on the walls.** OBSERVED (screenshots 10, 20, 11, 21): the black
   block on the W front wall and the black arches on both sides of the S view are gone in F1+F2.
3. **The model overstates the DOS match.** Predicted match to PoR: F1 92.4% (S), 95.7% (W); F1+F2 100% and 100%. Measured DOS against
   PoR: F1 85.1% and 86.4%; F1+F2 92.1% and 90.6%. The A1 baseline measured 77.2% and 73.9%.
4. **F2 is not area-2 only.** MEAS: area 8 (art sets `[5, 10, 16]`) uses nibbles 11 and 14 in modules GEO028 to GEO033 (143
   edges of nibble 14 in GEO031). Its near walls change art under the set-16 swap (section 5).
5. **Best variant, left running: F1+F2.** DOSBox-X PID **13528**, design `data/work/por-slice/run-por-art-f1f2/final/PORSLICE.DSN`.

## 1. What was built

| step | tool / command | output (git-ignored, under `data/`) |
|---|---|---|
| F1 bearing option | `tools/gfx_wallset_build.py --bearing region` | `data/work/gfx-a2c/f1/` (perid sets, manifest, build.json) |
| F1 + F2 | `... --bearing region --swap 11:14` | `data/work/gfx-a2c/f1f2/` (manifest: wall_bindings 11 to 14, 14 to 11) |
| default (A1) rebuild | `... ` (no options) | `data/work/gfx-a2c/default-check/`: `diff -rq` against `data/work/gfx-a1/build` shows **no difference** |
| DOS TLB | `tools/gfx_dos_tlb.py --base data/work/gfx-a2/backup/8X8DC.TLB.stock --set 14..16=perid/...` | `data/work/gfx-a2c/f1/8X8DC.TLB` (sha256 `8f16958b...`), `data/work/gfx-a2c/f1f2/8X8DC.TLB` (sha256 `01791660...`); both verify |
| design, F1 | `tools/por_slice_build.py --wall-manifests data/work/gfx-a2c/manifests-f1 --door1-passability 0` | `data/work/por-slice/run-por-art-f1/final/PORSLICE.DSN` (gates pass; runtime view not-run) |
| design, F1+F2 | same, `--wall-manifests data/work/gfx-a2c/manifests-f1f2` | `data/work/por-slice/run-por-art-f1f2/final/PORSLICE.DSN` (gates pass) |

The manifest folders are copies of `data/work/gfx-a2/manifests/` with `area-2.json` replaced by the variant's manifest. The F1
manifest is the A1 identity; the F1+F2 manifest swaps the two bindings (section 4).

### 1.1 The builder options (tools/gfx_wallset_build.py)

- `--bearing blit` (default, A1) or `--bearing region` (F1): the stored y-bearing is `h + 8 - region_h` (`bearing_for`). The
  pixel validation still uses the A1 blit, so every cut is still checked against the PoR frame. The corridor PNG also uses the
  A1 blit bearing, so it does not change with F1.
- `--swap A:B` (repeatable, F2): the art of PoR slots A and B is exchanged. Position `p` (group and facet) is cut from the PoR
  slot `perm[p]`, and the manifest binds PoR slot `s` to the position that holds its art. A variant `build.json` carries a
  `variant` block; the default has none.
- Default output is unchanged: the rebuild into `data/work/gfx-a2c/default-check` is byte-identical to `data/work/gfx-a1/build`.

## 2. The bearing convention (A2b section 6, checked against stock set 5)

### 2.1 Sign and convention

The A2b formula is `ybear = h + 8 - region_h`. The engine puts a piece's top at `call line - ybear`, with call line =
region top + 8 (A2b ASSUME). Region tops are `8 * row` for every run (checked for all ten depths). So the formula is the inverse of
the bottom-aligned cut. With `region_h = 8 * ROWS`, it gives `ybear = h + 8 - 8 ROWS`, and for the facet-0 pieces of depths -1 to 6
(`h = 8 ROWS - 8`) it gives 0, which is the stock value.

- MEAS (stock set 5, `data/work/por-openua-areatest-20261117a/8X8DB.ctl`, read only): facet 0 depths -1 to 6 (idx 1 to 8) have
  ybear 0, and the formula gives 0. The sign is therefore right.
- MEAS: for facets 2 to 4 the stock overlays are **not** on the region rule (for example idx 25: stock -17, formula -21). The stock
  overlays are not bottom-aligned to their region. The A1 pieces are bottom-aligned by construction, so the formula is the right
  inverse for them. Only the DOS view can say whether the engine agrees, and the S door does (section 3).
- MEAS: runs H and I (call row 0, region 88 rows) are the exception. Facet 0 idx 9 and 10 have `h = 88` and stock ybear 0; the
  formula gives 8. Section 2.2 shows the cause.

### 2.2 Call row 0 (HYPOTHESIS, with MEAS data)

Runs H and I are called at pane row 0, so their region top is 0. For the ten pieces of depths 7 and 8, the stock bearing equals
`h - 88` for 8 of the 10 (MEAS, `tests/test_gfx_a2c_variants.py::test_stock_row0_bearings_fit_a_call_line_of_zero_for_eight_of_ten`):

| stock idx | facet, depth | h | stock ybear | `h - 88` |
|---|---|---:|---:|---:|
| 9, 10 | 0, 7 and 8 | 88 | 0 | 0 (match) |
| 19, 20 | 1, 7 and 8 | 78 | 0 | -10 (**no match**) |
| 28, 29 | 2, 7 and 8 | 67 | -21 | -21 (match) |
| 37, 38 | 3, 7 and 8 | 62 and 63 | -26 and -25 | -26 and -25 (match) |
| 46, 47 | 4, 7 and 8 | 59 | -29 | -29 (match) |

HYPOTHESIS: the engine's call line for call row 0 is pane row 0 (not 8). Then the F1 value for these pieces is 8 rows too high
in the bytes, so the piece sits 8 rows high. The DOS W view shows exactly that (section 3.2). The next build would use
`ybear = h - region_h` for the ten call-row-0 pieces; that gives the stock values for eight of them. Facet 1 (idx 19, 20) would
then need a separate reason. **Not built and not run here.**

## 3. DOS measurements (OBSERVED on screenshots, MEAS on the pixel scans)

Cell 14,4. All screenshots are in `data/work/frua-dos-shots/T14d/` (PrintWindow, the window at `data/work/dosbox-x`).

### 3.1 Scores

Fixed default box `[56, 107, 234, 322]` (ASSUME, A2b default; not fitted here).

| variant | view | predicted vs PoR (model, MEAS) | **measured DOS vs PoR** (MEAS) | DOS vs model (MEAS) |
|---|---|---:|---:|---:|
| A1 (T14c shots 19, 20) | S | 81.06% (A2b) | **77.21%** | n/a |
| A1 | W | 78.37% (A2b) | **73.88%** | n/a |
| F1 (T14d 11, 10) | S | 92.43% | **85.11%** | 91.41% |
| F1 | W | 95.69% | **86.39%** | 89.18% |
| F1+F2 (T14d 21, 20) | S | 100.00% | **92.06%** | 92.06% |
| F1+F2 | W | 100.00% | **90.59%** | 90.59% |

Notes:
- The fitted box (A2b's way, fitted on the S capture) gives DOS vs model 96.38% (F1, S, in sample), 92.82% (F1, W, out of
  sample), 96.19% (F1+F2, S, in sample) and 92.87% (F1+F2, W, out of sample). The fixed box is the number to use.
- For F1+F2 the model equals PoR (100%), so DOS vs model and DOS vs PoR are the same count. That is a check, not a coincidence.
- The model is an upper bound, not a prediction of DOS: it overstates by about 7 to 9 points in both variants (section 4).

### 3.2 Remaining differences (OBSERVED in the side-by-side images; MEAS counts)

Mismatch pixels by region, DOS vs PoR (MEAS, `data/work/gfx-a2c/dos-vs-por-f1f2/dos-vs-por.json`):

| region (pane rows, cols) | F1+F2 S | F1+F2 W |
|---|---:|---:|
| floor centre (rows 56-87, cols 16-71) | 213 | 135 |
| floor right (rows 56-87, cols 72-87) | 116 | 116 |
| floor left (rows 56-87, cols 0-15) | 32 | 103 |
| ceiling right (rows 0-15, cols 72-87) | 106 | 106 |
| ceiling left (rows 0-15, cols 0-15) | 0 | 97 |
| wall centre (rows 16-55, cols 16-71) | 137 | 80 |
| wall left (rows 16-55, cols 0-15) | 0 | 81 |
| all other bands | 11 | 11 |
| **total** | **615** | **729** |

What the images show (OBSERVED, `data/work/gfx-a2c/dos-vs-por-f1f2/side-by-side-S.png`, `...-W.png`):
- **Ceiling corners** (top right in both views, top left in W): PoR has the grey wall's perspective corner; DOS shows the flat cyan
  backdrop there. HYPOTHESIS: the engine draws the backdrop picture there, and the model drew the wall piece.
- **Floor**: the floor line sits about one row high in DOS (visual), and the right-hand floor edge differs. HYPOTHESIS: the
  backdrop floor is one flat picture (A2), while PoR's floor is a perspective trapezoid.
- **Left-side door in W** (run H, call row 0): MEAS top row of the door 41 in PoR, 33 in DOS F1+F2 (pixel scan, first non-wall
  pixel in cols 1 to 2). The horizontal position was not measured. This is the 8-row offset of section 2.2.
- **S door** (run G, call row 1): MEAS top row 48 to 49 in PoR, 47 to 49 in DOS (the same scan, cols 36 to 44): within one row.
  The F1 convention holds for call row 1.
- **Black leftovers**: F1 had black blocks on the W front wall and on both S sides (far caps of set 16 facet 0, slot 11's art).
  At 14,4 F1+F2 has none of them (OBSERVED on 20 and 21). The black pixels that remain in the model are the predicted 0,0,0
  pixels, which the model matches in full (`dos_as_built`: 168 of 168 at S, 91 of 91 at W, vs PoR). At 14,5 facing N
  (`23-f1f2-at-14-5-facing-N.png`) a black arch shows on the right wall in F1+F2. The far caps there are grey, so this is near
  art. HYPOTHESIS: PoR slot 11's black arches (colour 0 art, A1 section 3), not checked against PoR (no PoR capture at 14,5).

## 4. F2: the binding (what the checker got wrong, and the fix)

The F1+F2 manifest is `wall_bindings` = identity except `11 -> 14` and `14 -> 11` (PoR slot to nibble). Set 16 facet 0 then holds slot
14's art (grey, colours 3 and 7 only; MEAS: byte values 35, 39 and 255 in idx 1 to 10), and facet 3 holds slot 11's art (black
arches, colour 0). Near walls keep their art; only the far caps change.

`tools/gfx_a2b_view_diff.py` checked the module against the **identity** binding, so it reported 243 false mismatches for the
F1+F2 module (`slot_differs` 243, `byte_differs_from_slice_rule` 243). It also walked the module with nibbles as slot labels. Fixed
(A2c): `bound_nibble`, the binding-aware `edge_rows` and `module_vs_por`, and `calls_as_por_slots`. The identity case is unchanged:
the baseline run reproduces the A2b numbers (81.06% and 78.37%) and the whole-map counts are 0 and 0. For F1+F2 the whole-map counts are
now 0 and 0, and `walk_calls_equal` is True in both views. Tests: `tests/test_gfx_a2c_binding.py` (5).

## 5. F2 is not area-2 only (OBSERVED in the module files; not in DOS)

The TLB change is set-level: set 16 facet 0 and facet 3 swap for every module that binds set 16. Modules using set 16
(MEAS, `run-por-art-f1f2`, the nibble counts over the 16 by 16 cells):

| module | art sets | nibble 11 edges | nibble 14 edges | note |
|---|---|---:|---:|---|
| GEO008 | 14, 15, 16 | 0 | 0 | area 2 manifest |
| GEO009 | 14, 15, 16 | 0 | 4 | area 2 manifest |
| GEO010 | 14, 15, 16 | 240 | 3 | area 2 (the module tested) |
| GEO028 | 5, 10, 16 | 0 | 0 | area 8 |
| GEO029 | 5, 10, 16 | 0 | 15 | area 8 |
| GEO030 | 5, 10, 16 | 0 | 0 | area 8 |
| GEO031 | 5, 10, 16 | 6 | 143 | area 8 |
| GEO032 | 5, 10, 16 | 31 | 0 | area 8 |
| GEO033 | 5, 10, 16 | 0 | 0 | area 8 |

Area 8's manifest (A1, unchanged as the brief asked) binds PoR slot 10 to nibble 11, and PoR slots it does not bind keep the identity,
so nibble 14 is PoR slot 14. Under F1+F2 those walls draw the swapped art, so **area 8's near walls change** (not only its far
caps). **Not checked in DOS.** The fix is to apply the same nibble swap (11 and 14 exchanged) to every manifest whose set-16 group
is in use (area 8 here), filling unbound slots with the identity first, then rebuild that design. HYPOTHESIS: this keeps every
PoR slot's near art and changes only the far caps. Not done here: the brief fixed the other manifests to the A1 ones.

## 6. Procedure (what was run)

1. Offline: `tools/gfx_a2b_view_diff.py --no-calibrate-box` with each module, manifest and TLB, PoR captures `turn1.png` (S) and
   `step1.png` (W). Output: `data/work/gfx-a2c/pred-base|f1|f1f2/`.
2. DOS, F1: stopped the recorded T14c process (PID **45368**, `por_frua_dos stop`, forced) after backing up SAVE to
   `data/work/frua-dos-backup-T14d` (18 files, hashes checked). `prepare --design .../run-por-art-f1/final/PORSLICE.DSN --replace`
   (plan first: 18 SAVE files kept, `START.DAT` kept in place). Copied in `8X8DC.TLB` (F1) and `BACK.TLB` (the in-use floor57
   version). Started `start --visible` (PID 29708). Keys: `space space esc`, `t e s t enter` (UA protection; the rule-book word
   was page 16, word 5), `p`, `a`, `a esc`, `b`, `up`, `right x3` (14,4 S). Then `up` (through the S door to 14,5), `right x2`
   (14,5 N), `up` (back to 14,4 N).
3. DOS, F1+F2: stopped PID **29708** (forced) after backing up SAVE to `data/work/frua-dos-backup-T14d-r2` (18 files, hashes
   checked). `prepare --replace` for the F1+F2 design, F1+F2 TLB and BACK.TLB copied in. Started PID **13528** (still running).
   Same key sequence, with the AD&D splash skipped by the first key batch; the rule-book word was page 10, word 1 (the UA prompt
   takes any word; `test`).
4. Walk messages: none. The message pane stayed empty at every step (14,4 to 14,5 and back, both builds).

## 7. Files

- Side-by-side PNGs (PoR | DOS | difference; difference red where they differ by more than 30 per channel):
  - `C:\Modding\OpenUA\data\work\gfx-a2c\dos-vs-por-f1f2\side-by-side-S.png`, `...\side-by-side-W.png` (F1+F2)
  - `C:\Modding\OpenUA\data\work\gfx-a2c\dos-vs-por-f1\side-by-side-S.png`, `...\side-by-side-W.png` (F1)
  - `C:\Modding\OpenUA\data\work\gfx-a2c\dos-vs-por-a1\side-by-side-S.png`, `...\side-by-side-W.png` (A1 baseline, T14c shots)
  - JSON: `dos-vs-por.json` in each folder.
- DOS screenshots (T14d): `01` to `25` in `C:\Modding\OpenUA\data\work\frua-dos-shots\T14d\`. The key ones: `10-f1-at-14-4-facing-W.png`,
  `11-f1-at-14-4-facing-S.png` (F1); `20-f1f2-at-14-4-facing-W.png`, `21-f1f2-at-14-4-facing-S.png` (F1+F2); `09-start-b.png` and
  `19-f1f2-start.png` (15,4 W, the street corridor); `12`, `13`, `14` (F1 door walk) and `22` to `24` (F1+F2 door walk).
- View-diff reports: `data/work/gfx-a2c/dos-f1-fixedbox|dos-f1-fitbox|dos-f1f2-fixedbox|dos-f1f2-fitbox/report.json`.
- Backups: `data/work/frua-dos-backup-T14d` (SAVE before the first stop), `data/work/frua-dos-backup-T14d-r2` (SAVE before the second),
  `data/work/gfx-a2c/backup/` (the DISK2 TLB and BACK.TLB that were in the work copy before this run).

## 8. Tests

| file | tests | what |
|---|---:|---|
| `tests/test_gfx_wallset_build.py` | 20 | A1 builder (existing, unchanged) |
| `tests/test_gfx_a2c_variants.py` | 28 | `--bearing`, `--swap`, F1 identity, stock evidence (skipped without data: none skipped) |
| `tests/test_gfx_a2b_view_diff.py` | 34 | A2b view diff (existing, unchanged) |
| `tests/test_gfx_a2c_binding.py` | 5 | binding-aware checks |
| `tests/test_gfx_a2c_dos_por.py` | 8 | DOS vs PoR measurement and PNG |
| `tests/test_gfx_dos_tlb.py` | 8 | TLB writer (existing, unchanged) |

Run: `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest <files> -q`.

## 9. Open items and blockers

1. **Call row 0 (section 2.2)**: build the `h - region_h` variant for the ten call-row-0 pieces and run the W view again. Prediction:
   the W left door top moves from 33 to 41. Facet 1 (idx 19, 20) still needs an explanation.
2. **Area 8 (section 5)**: F2 changes its near walls. Fix by the nibble swap in its manifest and a rebuild. Not DOS-checked.
3. **The model overstates DOS by 7 to 9 points** (section 3.1). The corner and floor differences (section 3.2) need a DOS-side
   explanation; the backdrop rule is the first suspect.
4. **Palette**: the walls use the EGA stand-in (A1). The DOS colours match the PoR EGA colours within tolerance in every band that is
   not a geometry difference, so this is not the main residue. HYPOTHESIS.
5. **Box**: the DOS pane box is an ASSUME. The fitted box changes the numbers by 5 to 6 points; both are reported.
6. The DOS run is one walk, one position (14,4), two facings. No other area, zone or view was checked.
