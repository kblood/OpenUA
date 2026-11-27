# G-ART A2d: call-row-0 bearing, ceiling corners, floor row, the area-8 swap (cell 14,4, facing S and W)

**Status: A2d measured, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** Nothing under `src/`, the retail install or
the PoR install was written. No PoR codeword was typed (the UA protection prompt got `test`, as before). Nothing committed.
Plan: [por-conversion-plan.md](por-conversion-plan.md) (GOAL G-ART, A2d). Prior: [gfx-a2c-f1-f2.md](gfx-a2c-f1-f2.md).

Labels: **MEAS** measured by a run of a tool on named files. **OBSERVED** read from a screenshot or by a named pixel scan.
**HYPOTHESIS** not established. **ASSUME** a constant (the DOS pane box, unless a scan is named).

## 0. Answer in short

1. **(a) Call row 0 bearing: supported.** Set `ybear = h - region_h` for the call-row-0 pieces (runs H and I, region top 0).
   MEAS: with that rule the built stored bearings equal the stock FRUA set-5 values for **8 of the 10** pieces (idx 9, 10, 28, 29, 37, 38,
   46, 47). Idx 19 and 20 (facet 1, depths 7 and 8) do not fit (section 2.3).
2. **(b) Ceiling corners: fixed by (a).** The corner was the top rows of the two 88-row facet-0 pieces (idx 9, 10), which the F1
   bearing (8) lifted 8 rows out of place. With the new bearing (0) the corner mismatch falls from 97 to 5 pixels per corner (OBSERVED
   and MEAS, section 4).
3. **(c) Floor row: the A2c "one row high" was the DOS pane box, not the backdrop.** With the box that matches the DOS window
   (section 3), the DOS floor starts at pane row 72, as PoR does (MEAS, both views). The backdrop floor row was still moved from 71
   to 72 (the picture's first floor row now equals PoR's). Its own effect is not separated from (a): both changed in the same run.
4. **(d) The 11<->14 swap is carried into area 8's manifest** (and any manifest whose group-3 set is 16). Only area 2 and area 8
   use set 16 (MEAS, section 5). Area 8 is **not DOS-checked** (section 6).
5. **Measured match at 14,4 (same metric as A2c):**

   | variant | box | S | W |
   |---|---|---:|---:|
   | A2c F1+F2 (T14d) | A2c box `56,107,234,322` (ASSUME) | 92.06% | 90.59% |
   | **A2d v2** (region0 + floor 72) | A2c box | **94.54%** (7321/7744) | **96.07%** (7440/7744) |
   | A2c F1+F2 (T14d shots) | scanned box `56,107,232,320` | 96.44% | 93.35% |
   | **A2d v2** | scanned box `56,107,232,320` | **98.99%** (7666/7744) | **99.12%** (7676/7744) |

   **The 97% target is met only with the scanned box** (in-sample: the scan used these two captures; section 3). With the A2c box
   the target is not met: S 94.5%, W 96.1%. Both are reported; neither box was fitted on other data.
6. **Best variant, left running:** A2d v2 (region0 bearing, the swap, backdrop floor 72, ceiling 17). DOSBox-X
   **PID 18796**, work copy `data/work/frua-dos/game`, design `data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN`, at 14,4 facing W.

## 1. What was built

| step | tool / command | output (git-ignored, under `data/`) |
|---|---|---|
| region0 bearing + swap 11:14 | `tools/gfx_wallset_build.py --install "G:/Games/Pool of Radiance" --bearing region0 --swap 11:14 --out data/work/gfx-a2d/build-r0f2` | `build-r0f2/perid/8x8d1014..1016.ctl`, `build.json` (`variant.bearing = region0`) |
| manifests with the swap | `tools/gfx_manifest_swap.py --manifests data/work/gfx-a2/manifests --swap 11:14 --out data/work/gfx-a2d/manifests` | `manifests/area-1..8.json`, `manifest_swap.json` |
| DOS TLB | `tools/gfx_dos_tlb.py --base data/work/gfx-a2/backup/8X8DC.TLB.stock --set 14..16=build-r0f2/perid/...` | `data/work/gfx-a2d/dos/8X8DC.TLB` (sha256 `7a0cdabf...`, verify ok) |
| DOS backdrop | `tools/gfx_dos_backdrop.py --base data/work/gfx-a2/backup/BACK.TLB.stock --floor-row 72 --ceiling-rows 17` | `data/work/gfx-a2d/dos/BACK.TLB` (sha256 `37efeb74...`, verify ok) |
| backdrop variant (ceiling 16) | same, `--ceiling-rows 16` | `data/work/gfx-a2d/dos16/BACK.TLB` (see section 7.2; no screen change) |
| design | `tools/por_slice_build.py --install ... --frua-install "G:/Games/Unlimited Adventures" --wall-manifests data/work/gfx-a2d/manifests --door1-passability 0 --out data/work/por-slice/run-por-art-v2` | gates pass (`verdict: pass`; runtime view not-run) |
| measurement | `tools/gfx_a2c_dos_por.py ... --box ...` | `data/work/gfx-a2d/dos-vs-por-v2/` (A2c box), `dos-vs-por-v2-edgebox/`, `final-samebox/`, `final-scanbox/`, scan folders `box-scan/` |

The builder option `--bearing region0` is new. Default (`blit`) and `region` are unchanged; the A2c test that pins the mode tuple
was updated to include `region0` (`tests/test_gfx_a2c_variants.py`, one assertion).

## 2. Bearing for call row 0 (MEAS against stock set 5)

Runs H and I have region top 0 (`region_for`): their region is rows 0..87. Under the A2c hypothesis the engine's call line for
call row 0 is pane row 0, so a piece's top is `0 - ybear`. For a bottom-aligned cut of height `h` the bearing is `h - 88`.

### 2.1 The rule and the stock check

| idx | facet, depth | h | stock ybear (set 5) | F1 (A2c) `h+8-88` | **region0** `h-88` | match stock |
|---:|---|---:|---:|---:|---:|---|
| 9, 10 | 0, 7 and 8 | 88 | 0 | 8 | **0** | yes |
| 19, 20 | 1, 7 and 8 | 78 | 0 | -2 | **-10** | **no** (section 2.3) |
| 28, 29 | 2, 7 and 8 | 67 | -21 | -13 | **-21** | yes |
| 37, 38 | 3, 7 and 8 | 62, 63 | -26, -25 | -18, -17 | **-26, -25** | yes |
| 46, 47 | 4, 7 and 8 | 59 | -29 | -21 | **-29** | yes |

MEAS: the built set `build-r0f2/perid/8x8d1014.ctl` reads back `(88,16,0)` at 9 and 10, `(78,16,-10)` at 19 and 20,
`(67,16,-21)` at 28 and 29, `(62,16,-26)` and `(63,16,-25)` at 37 and 38, and `(59,16,-29)` at 46 and 47.
Test: `tests/test_gfx_a2d_variants.py` (stock-set tests, skipped without data: none skipped here).

### 2.2 Why region0 and not a per-piece fix

For call row 0 the rule is the same for every depth (bottom-aligned cut, call line 0), so one formula covers the ten pieces. It
is HYPOTHESIS: it reproduces 8 of the 10 stock values, which is a fit to stock data, not a proof. The DOS result (section 4)
is the test.

### 2.3 Facet 1, idx 19 and 20 (why they do not fit, and what was built)

- MEAS: the stock values are 0. A bearing of 0 places a 78-row piece at rows 0..77 of the region: a **top-aligned** cut.
- MEAS (PoR frames, run H, slot 2 = group 1 facet 1, `probe`): the region's rows 80..87 hold opaque pixels (8 per row; the colour
  was not checked) for facet 1 at depths 7 and 8: 96 opaque pixels in the bottom 10 rows, against 19 for facet 0 at the same depth.
  A top-aligned cut would drop that content; the bottom-aligned cut keeps it.
- So the stock 0 is not the bottom-aligned value. Either FRUA's stock art for idx 19/20 is top-aligned (and our PoR art is not),
  or the stock bearing is a different convention for overlays. **Built: `-10`** (the region0 rule, bottom-aligned cut), so the
  content is kept. **HYPOTHESIS, untested**: whether the engine draws idx 19/20 at all in the 14,4 views (no evidence either way
  in these two views). A top-aligned variant (`0`, cut rows 0..77) is the alternative if a view shows idx 19/20 wrong.

## 3. The DOS pane box (why the floor "one row" changed meaning)

The A2c box `[56,107,234,322]` is an ASSUME. Measured on the same window (`data/work/frua-dos-shots/T14e/`):

- Left edge: the sky (cyan) starts at x 56 (MEAS). Right edge: at row y 110 the cyan ends at x 231, so the pane's right edge is
  near 232 (MEAS).
- Vertical: the first brown (floor) pixel is at y 281 for pane row 72 and the last brown at y 318 for row 87; the last cyan at
  y 146 for row 16 (MEAS). These fit a vertical pitch of about 2.42 screen px per pane row and a top between 105 and 107 (the grid scan below prefers 107).
- Grid scan (`box-scan/`, MEAS): at x1=234 the best y is `107..319/320` (S 95.4%, W 97.3%); at **x1=232** the score jumps to
  **98.99% / 99.12%** for every x0 in 55..57. 88 pane px x 2 = 176 px: x1 = 56 + 176 = 232 is an exact 2x horizontal scale, which is
  why the peak is sharp. The vertical edges were scanned only at x1=234; `[56,107,232,320]` is the best combination found, not a
  joint fit.
- **Caveat (in-sample):** the scan used the two A2d captures (S and W). The same box on the A2c screenshots (a different design)
  gives 96.4 / 93.4, but those differ in content too, so that is not a clean out-of-sample test.

With the scanned box, the DOS floor starts at row 72 for the A2c F1+F2 run (T14d) and the A2d v2 run (MEAS). So at this box the
"floor one row high" of A2c does not exist: it came from the ASSUME box.

## 4. Measured mismatch by region (same scanned box, T14d F1+F2 against v2)

MEAS, `data/work/gfx-a2d/box-scan/t14d-f1f2-scanbox/` and `final-scanbox/` (pixels differing by more than 30 per channel):

| region | T14d F1+F2 S | v2 S | T14d F1+F2 W | v2 W |
|---|---:|---:|---:|---:|
| ceiling corner, right (rows 0-15, cols 72-87) | 97 | **5** | 97 | **5** |
| ceiling corner, left (rows 0-15, cols 0-15) | 0 | 0 | 97 | **5** |
| floor, centre | 0 | 0 | 0 | 0 |
| floor, left | 0 | 0 | 78 | **0** |
| floor, right | 107 | **0** | 107 | **0** |
| wall, centre (rows 16-55, cols 16-71) | 56 | 56 | 56 | 56 |
| wall, left (rows 16-55, cols 0-15) | 16 | 16 | 80 | **1** |
| wall, right | 0 | 1 | 0 | 1 |
| **total** | **276 (96.44%)** | **78 (98.99%)** | **515 (93.35%)** | **68 (99.12%)** |

What the remaining pixels are (OBSERVED on the side-by-side images, `box-scan/x-56-232/side-by-side-{S,W}.png`, viewed):
- **Centre, 56 pixels in each view, a red line across the centre at the sky/wall boundary.** Measured at cols 30, 40 and 60
  (MEAS): PoR has cyan (index 11) in rows 0..15 and grey (7) from row 16; DOS has cyan in rows 0..16 and grey from row 17. The
  back wall in the centre is one row lower in DOS. The sides match. **Unresolved** (section 7.2).
- **Left wall, 16 pixels in S**: not analysed.
- Every other region is at or near 0.

## 5. The swap in the manifests (d)

`tools/gfx_manifest_swap.py` re-maps each binding through the swap permutation, only where the nibble's group set is one that the
swap touched (set 16 here). Rule: `new[s] = perm[old[s]]`, with the identity filled for unbound slots. This keeps each PoR slot on
the art it drew before the swap (MEAS: `test_swap_preserves_the_art_each_pora_slot_draws`; involution: `test_swap_is_an_involution`).

- Area 2 (`art_sets` 14, 15, 16): the swapped manifest equals the A2c F1+F2 manifest (checked by diff: identical wall bindings).
- Area 8 (`art_sets` 5, 10, 16): `10: 11 -> 14`, unbound 11 and 14 become `14` and `11`; all other entries unchanged.
- Areas 1, 3, 4, 6 (`art_sets` 5, 7, 10, 13): **unchanged** (`changed: false`): their group 3 is set 13, not 16.
- Area 8's door nibbles (`door_bindings` 5 and 15) are not swapped. The manifest format accepts no extra keys (`por_slice_build`
  refuses a `variant` key), so the swap is recorded in `manifest_swap.json`, not in the manifests.

## 6. DOS runs (OBSERVED)

| PID | build in the work copy | what was checked |
|---|---|---|
| 13528 | F1+F2 (T14d) | stopped after SAVE backup `data/work/frua-dos-backup-T14e` (18 files, hashes verified) |
| 8532 | A2d v2 | 14,4 S and W: 94.54 / 96.07 (A2c box), 98.99 / 99.12 (scanned box). Stopped after SAVE backup `-r2` (18 files) |
| 40424 | v2 with BACK ceiling 16 | 14,4 S: **byte-identical PNG to 8532's**, so the ceiling row change did not reach the screen (section 7.2). SAVE `-r3` (18 files) |
| 18472, 7428, 22240 | area-4 design (section 8) | see section 8. SAVE `-r4`, `-r5`, `-r6` |
| 2100 | v2 restored (START.DAT fix) | stopped **without** a new SAVE backup; the PORSLICE SAVE was verified identical to `-r3` (14 files) before the stop |
| **18796** | **A2d v2, left running** | at 14,4 facing W (`data/work/frua-dos-shots/T14e/32-final-14-4-W.png`); S at `31-final-14-4-S.png` |

Measured runs for the table in section 0 are the PNGs `31-final-14-4-S.png` and `32-final-14-4-W.png` (run 18796) and `11-v3-...`/`12-v3-...`
(run 40424, same numbers as v2). The menu had to be told to use PORSLICE by editing the work copy's `START.DAT` (section 8).

## 7. Open items

1. **Centre one-row sky/wall boundary (56 px per view).** HYPOTHESIS: the centre back-wall piece (facet 0, idx 9/10 at depth 7/8,
   88 rows) is one row low at its top, or the backdrop's sky band is one row too tall in the centre only.
2. **The ceiling-16 backdrop did not change the screen.** `dos16/BACK.TLB` (row 16 not sky) gave a PNG byte-identical to the
   ceiling-17 run (both `07-at-14-4-facing-S.png` (8532) and `11-v3-at-14-4-facing-S.png` (40424)). Either the game did not reload
   BACK.TLB in that process, or row 16 is drawn by something other than the picture. Not resolved; the A2 notes say each backdrop
   change needed a window restart, and one was done. **OBSERVED, cause unknown.**
3. **Idx 19/20** (section 2.3): built as region0 (-10). Untested in DOS.
4. **Area 8 is not DOS-checked.** Its art changes under the swap (section 5); its manifest is built, not run.
5. **Box**: the 97% result depends on the scanned box (section 3). A fixed, measured pane box for this window (from a second
   calibration screenshot) would remove the fit.

## 8. Notes on the work copy (for the A3 section)

- `prepare --replace` keeps `START.DAT` in place. After a design was changed to `POR4B21.DSN` (section A3), `START.DAT` named a folder
  that `prepare` had moved, and the window stopped at "PLEASE INSERT SAVE DISK". Fixed by writing the design name into the work copy's
  `START.DAT` (35 bytes, zero-padded, `PORSLICE.DSN`). This is a work-copy file, not the install.

## 9. Tests

| file | tests | what |
|---|---:|---|
| `tests/test_gfx_a2d_variants.py` | 16 | region0 bearing, call offset, stock set-5 checks (2 real-data tests, run), manifest swap, CLI |
| `tests/test_gfx_a2c_variants.py` | 28 | existing; one assertion updated for the new mode name |
| `tests/test_gfx_wallset_build.py` | 20 | existing, unchanged |
| all gfx files (9 files) | **138 passed**, 0 skipped | run with `OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL` set |
