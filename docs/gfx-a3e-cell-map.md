# G-ART A3e: which DOS cell reproduces each PoR survey view, and the colour plan per area

**Status: ANALYSIS, static, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** Nothing committed, nothing
under `src/` or the installs written, no DOS window opened, no PoR codeword typed. Outputs are git-ignored under
`data/work/gfx-a3e/`. Tool: [tools/gfx_a3e_cell_map.py](../tools/gfx_a3e_cell_map.py). Tests:
[tests/test_gfx_a3e_cell_map.py](../tests/test_gfx_a3e_cell_map.py) (14 synthetic, pass).
Prior: [gfx-a3c-area-sets.md](gfx-a3c-area-sets.md), [gfx-a3-dos-area4.md](gfx-a3-dos-area4.md),
[gfx-a2b-view-diff.md](gfx-a2b-view-diff.md), [gfx-a2d-row0-bearing.md](gfx-a2d-row0-bearing.md).

Labels: **MEAS** measured by a named run on named files; **ASSUME** an assumption, named where used; **UNKNOWN**
not established.

## 0. Answer in short

1. **Coordinate rule (MEAS).** A survey key `(x, y)` with facing `f` is the PoR's on-screen `x,y` and facing letter.
   The DOS display `a,b` is the module key `(a, b)`. **No transposition:** PoR `8,11 S` is DOS `8,11 S`. The earlier
   DOS runs were neither the identity nor the transposed key of the view they were compared with: area 4 DOS `11,8 S`
   against PoR `(8,11) S` (transposed key would be `11,8 E`); area 1 DOS `7,4 S` against PoR `(4,7) S` (transposed key
   would be `7,4 E`).
2. **Best-case predictions (MEAS, mean over the survey views, the model of section 2):**

   | area | identity, as built | identity, best case | oracle (best of 1024 cell/facings) | transposed |
   |---|---|---|---|---|
   | 1 (blocks 1/3/5, cyan sky) | raw **59.3%** | raw **89.7%** with a white sky (what-if); walls only 90.8% | 92.4% | 64.6% geom |
   | 4 (blocks 1/5/9, 48-row backdrop) | raw **88.1%** | 88.5% walls only | 92.1% | 58.3% geom |
   | 2 control, default blocks 1/1/1 (A2d walls) | raw 77.9% (48-row) | raw **90.2%** with the PoR winner blocks 2/4/1 | 92.6% | 60.9% / 59.2% geom |

   Identity beats transposition in 60 of 60 views (area 4), 56 of 60 (area 1) and 129 of 132 (area 2, winner blocks).
   Transposed is never the single best cell of any area-1 or area-4 view.
3. **The DOS areas 1 and 4 are not broken art.** Area 1 at `7,4 S` is reproduced by the model at **100.00%**
   (screenshot `frua-dos-shots/T14h/10-area1-begin.png`); the green is PoR's own block-3 art at that cell. Area 4 at
   `11,8 S` is reproduced at only **80.1%** (cause UNKNOWN, section 6).
4. **Green vegetation (area 1, MEAS + ASSUME).** DOS nibbles 9 and 10 at `7,4 S` select set **15** (block 3) facets 3 and 4;
   the area-1 build replaced ids 14, 15 and 16 (hash-verified), so there is no stale stock art. The green pixels are
   PoR colour 2 on that tile, and the PoR renderer draws colour 2 at the same 141 pixels (ASSUME the renderer holds at
   an uncaptured key). The bug is the comparison cell, not the art.
5. **Colours (MEAS).** Learned PoR sky: EGA 15 white in area 1, EGA 11 light cyan in areas 2, 4, 6 and 8. Floor EGA 6
   brown everywhere; the horizon is pane row 48 in all five surveys. DOS draws `BACK.TLB` picture 8 for every area: its
   sky and floor match EGA 11 and EGA 6 exactly in `gfx-a4-var/dos/BACK.TLB` (rows 0 to 47 cyan, 48 to 87 brown), so
   areas 2, 4, 6 and 8 are right. Area 1 needs a white-sky picture. The DOS wall palette is the EGA standard palette
   (identity), so the wall colour errors are placement and over-draw, not a palette remap.

## 1. Coordinate convention (MEAS)

| evidence | result |
|---|---|
| Survey state: `synth-area*/views.jsonl` `x, y, facing` are read from guest RAM bytes at `0x1B4AD` (`por_explore.POS_ADDRESS`, three bytes x, y, facing). | the same bytes the game prints |
| PoR screen `por-shots/turn1.png` shows `14,4 S 10:51`. The PoR render at survey key `(14, 4)` facing S (`gfx_a2b_view_diff.por_render`) equals the screen. | **0 of 7744 pixels differ** |
| The same render at the transposed key `(4, 14)` facing S. | 2147 pixels differ |
| DOS area-1 screenshot `10-area1-begin.png` shows `7,4` and facing S. The module at key `(7,4)` facing S (`gfx_por_region.scene_calls`, the same walk as PoR) reproduces it. | **100.00%** |
| Walk steps from `por_view_predict.XD/YD`: N = y-1, E = x+1, S = y+1, W = x-1. A transposition maps N<->W, E<->S. | `TRANS_FACING = {0:6, 6:0, 2:4, 4:2}` |
| Module `(a, b)` and survey `(x, y)` are the same key (A2b: all 1024 edges of GEO2 block 20 equal the PoR source; A3c: module `(8,11) S` = PoR `(8,11) S`). | identity keys |

So `x` is the first displayed number (`a`), `y` the second (`b`), facings 0 = N, 2 = E, 4 = S, 6 = W. The walk
directions are the PoR's own tables and the DOS screens agree with them (area 1 at S, 100%; area 2 at S and W, 99%).
**Rule:** for a PoR survey view `(x, y, f)`, the DOS run stands at display `x,y` facing `f`.

### 1.1 The transposition test (MEAS, 60 views per area)

| area | identity geom mean | transposed geom mean | identity >= transposed | transposed is the single best cell |
|---|---:|---:|---:|---:|
| 1 | 0.9079 | 0.6459 | 56 of 60 | 0 of 60 |
| 4 | 0.8854 | 0.5832 | 60 of 60 | 0 of 60 |
| 2 (winner blocks) | 0.9026 | 0.5917 | 129 of 132 | 0 of 132 (best-of-grid mean 0.9255) |

## 2. The model and the scores (MEAS of the tool; ASSUME where named)

- **DOS wall layer.** `gfx_a2b_view_diff.predict_walls` (engine fold, far caps, stored bearings, `CALL_LINE` constants
  ASSUME) on the module's edge nibbles, for every module cell and all four facings (16 x 16 x 4 = 1024 predictions per
  area, about 7 s per area).
- **Backdrop.** `BACK.TLB` picture 8 as built (ASSUME: the picture the DOS draws for zone 0, section 5).
- **PoR view.** the 88x88 EGA indices of the survey view (`views.jsonl`, MEAS).
- **Scores** (`within 30 per channel`, as `match_dos`):
  - `raw`: all 7744 pixels, DOS backdrop as built.
  - `geom`: the DOS backdrop replaced by the PoR learned background (H4, `por_render_view.learn_background`, one 8x8
    pattern per cell row). This removes the sky and floor colour and keeps the wall decision and wall colour.
  - Both are bitmask counts. The error split classes every pixel: wall_ok, colour, over (wall where PoR shows
    background), under (no wall where PoR shows a non-background index), bg_ok.
- **Best cell.** the highest geom over all 1024 predictions; ties are counted. Identity rank 1 means the identity is
  among the best. Note that a view can match two cells exactly (section 3.3), so "best" is not unique.

## 3. Area 1 and area 4 (MEAS)

### 3.1 Summary (60 views each)

| measure | area 1 (cyan sky, as built) | area 4 (48-row backdrop, as built) |
|---|---:|---:|
| identity, raw mean | 0.5931 | 0.8811 |
| identity, geom mean | 0.9079 | 0.8854 |
| transposed, raw / geom mean | 0.3920 / 0.6459 | 0.5817 / 0.5832 |
| best of 1024, geom mean (oracle) | 0.9235 | 0.9208 |
| views whose identity is among the tied best | 31 | 21 |
| views with more than one cell tied at the best | 15 | 14 |
| identity error split, pixels: wall_ok / colour / over / under / bg_ok | 161,429 / 17,584 / 19,928 / 5,277 / 260,422 | 176,051 / 15,206 / 31,390 / 6,662 / 235,331 |

Full per-view table (identity, transposed, best cell and facing, identity rank): `data/work/gfx-a3e/area-1/report.md`,
`data/work/gfx-a3e/area-4/report.md` (and `report.json`).

### 3.2 The views that matter for the next DOS run

| PoR survey view | identity (same key) | what the DOS run should stand at |
|---|---|---|
| area 4 `(8,11) S` (A3b/A3d reference) | raw 0.9385 (geom 0.9385); tied with `(7,14) N` | **display 8,11 facing S**, not 11,8 |
| area 4 `(7,4) E` | geom 1.0000 (unique) | a second check, display 7,4 facing E |
| area 1 `(4,7) S` (A3d reference) | geom 0.9835; raw 0.7355 with cyan sky, **0.9752 with white sky**; `(1,4) S` ties at 1.0 | **display 4,7 facing S**, not 7,4 |
| area 1 `(0,10) S` | geom 0.8079 (transposed 0.8607) | weak view; the walls differ |

The T14.17 compare was DOS `11,8 S` against PoR `(8,11) S`. The model says the DOS at `11,8 S` reproduces the DOS
panel (80%), and it matches the PoR `(8,11) S` only 65% of the time (probe). Neither the cell nor the facing was right.

### 3.3 Aliasing (MEAS)

The model at key `(1,4) S` matches the PoR view `(4,7) S` on all 7744 pixels (geom 1.0), so the DOS at `(1,4) S` would
draw the same picture as the PoR at `(4,7) S`. The survey cannot tell them apart, and no PoR capture exists for the other key. Area 4
`(8,11) S` ties with `(7,14) N`. Identity is the answer that the PoR view is consistent with; the ties are a limit of
the data, not a failure of the rule.

## 4. The DOS checks (MEAS of the screenshots against the model)

| DOS capture | cell, facing | model vs DOS (raw share) | notes |
|---|---|---:|---|
| `frua-dos-shots/T14h/10-area1-begin.png` (box 56,107 to 232,320) | area 1 `7,4 S` | **100.00%** | the candidate built TLB `gfx-a4-T14h/area1/8X8DC.TLB`; the other three TLBs give 90.8 to 96.4% |
| `frua-dos-shots/T14h/11-area2-v2-14-4-W.png` | area 2 `14,4 W` | 93.48% | block-1 sets (A2d); the 72-row and 48-row backdrops give the same 93.48% here (walls cover the horizon) |
| `gfx-a4-T14h/cmp/A4-811-S-por-vs-dos.png`, middle panel (3x, sampled) | area 4 `11,8 S` | **80.10%** | the panel is the DOS screenshot at 3x; no TLB or backdrop variant of the 134 found reproduces it above 82.5% |

The cmp panel is 97.4% faithful to the raw area-1 shot (sampling check), so the sampling does not explain the area-4 gap.

## 5. Colours per area (MEAS of the PoR surveys; BACK picture facts MEAS)

### 5.1 Learned PoR background (H4) and the non-background palette

| area | survey | sky (cell rows 0 to 4) | row 5 | floor (cell rows 6 to 10) | horizon (pane row) | non-background PoR colours, share |
|---|---|---|---|---|---:|---|
| 1 | GEO1_18, 60 | **white (EGA 15)** | white / lgrey | brown (EGA 6) | 48 | lgrey 80%, dgrey 5.8%, green 4.9%, black 3.5%, cyan 2.5% |
| 2 | GEO2_20, 132 | light cyan (EGA 11) | lcyan / lgrey | brown | 48 | lgrey 68.3%, white 12.0%, brown 8.7%, black 7.7%, cyan 2.7% |
| 4 | GEO4_21, 60 | light cyan | lcyan / lgrey | brown | 48 | lgrey 75%, black 9.4%, cyan 6.2%, dgrey 5.4%, lblue 2.0% |
| 6 | GEO6_1, 60 | light cyan | lcyan / lgrey | brown | 48 | brown 38%, black 32%, dgrey 19%, red 6.0%, lred 4.9% |
| 8 | GEO8_16, 60 | light cyan | lcyan / lgrey | brown | 48 | lgrey 68%, dgrey 10%, cyan 6.9%, white 4.5%, blue 3.6% |

The non-background share mixes wall pixels with the floor and sky edges that the 8x8 background pattern does not cover,
so it is a palette hint, not a wall-only palette. Areas 6 and 8 have no design module here, so only the background and
the palette were read (`--module` omitted, colours-only run: `data/work/gfx-a3e/colours-area-6`, `colours-area-8`).

### 5.2 The DOS side (MEAS of the files; ASSUME of the picture rule)

- The design headers `HDR[8..11]` (backdrop picture ids per zone) are **`[8, 1, 36, 3]` in all three designs** (areas 1,
  2 and 4): the converter copies one default, not an area-specific value.
- Every survey cell of areas 1 and 4 has cell byte 5 = 0, so zone 0 is drawn everywhere, and `HDR[8] = 8` is the picture.
  Two zone readings disagree in general (`boot.c` masks `& 3`, `geo.py` reads `>> 2 & 7`); both give 0 here, so the
  result does not depend on which is right (UNKNOWN which one the engine uses).
- `ua_backdrop_to_back` (boot.c 13535): ids 1 to 19 map to themselves, 32 to 37 map to id minus 18 (ASSUME: taken as
  written). Picture 8 is the picture of zone 0 for every area.

### 5.3 The BACK pictures (MEAS of `BACK.TLB` files)

| picture | source | column 44 colours down the picture | matches PoR? |
|---|---|---|---|
| 8 in `gfx-a4-var/dos/BACK.TLB` (sha e3b8...) | the DOS picture of areas 1 and 4 | rows 0 to 47 cyan (85,255,255) = EGA 11; rows 48 to 87 brown (170,85,0) = EGA 6 | **exact** for areas 2, 4, 6 and 8 (horizon 48); wrong sky for area 1 |
| 8 in `gfx-a2d/dos/BACK.TLB` (sha 37ef...), A2d | the area-2 state of T14e to T14h | rows 0 to 16 cyan; rows 17 to 44 dark brown / magenta (39,23,0), (63,39,0), (255,0,255) at row 37; brown from 45 | **no**: the dark band is not sky |
| 1 to 13, 32 to 37 (stock) | the stock BACK.TLB | none has white (EGA 15) sky with brown floor | no white-sky picture exists |

**Survey-wide check of the backdrop (MEAS):** area 2 identity raw mean with the e3b8 picture is **77.9%**, with the
37ef picture 63.8% (same walls). So the A2d picture costs 14 points across 132 views. The A2d "floor 72" choice rested
on one view (14,4) where the walls cover rows 48 to 71, so it could not see the difference.

### 5.4 Wall colours

- The DOS wall palette (item 0 of each set, bytes 32 to 47) is the EGA standard palette on all three candidate TLBs
  (MEAS). **There is no palette remap** in the wall data.
- Colour 13 (the PoR transparent key) does **not** occur in any of the 60 area-1 views (MEAS: indices 10, 11 and 13
  are absent), so the key rule is not the cause of any wall colour error.
- The area-1 errors split (identity, 60 views): 17,584 pixels are a real colour difference, 19,928 are walls drawn where
  PoR shows background, 5,277 are walls PoR draws and DOS does not. The largest pair is grey drawn where PoR has brown
  floor (16,040 px): that is over-draw (placement / far caps), not a colour error. "Colour 7 wrong on 2783 px" in A3d
  came from a different count; here 7 on 7 (grey where PoR shows grey) is the largest correct class (126,744 px).

## 6. Area 1 green vegetation: the set and facet (MEAS, ASSUME where named)

- **Nibbles at `7,4 S`** (`scene_calls` of the module): slot 10 at run B, slot 4 at run B, slot 9 at runs D and F. Group =
  (nibble-1)//5 and facet = (nibble-1)%5 (boot.c fold): slot 9 gives group 1 (set 15), facet 3; slot 10 gives group 1,
  facet 4.
- **Pieces that draw the green:** `near set15 f3 idx33` (run D, slot 9): 128 px of index 2; `near set15 f4 idx40` (run B,
  slot 10): 13 px. Total 141 green pixels. Far caps of group 1 (set 15 facet 0, idx depth+2) draw grey around them.
- **Which ids are installed:** the area-1 build (`gfx-a4-T14h/area1/build-r0`, blocks 1/3/5) wrote **8X8DC sets 14, 15, 16**
  (MEAS: each per-id file's glib hash equals the set in `gfx-a4-T14h/area1/8X8DC.TLB`). The stock ids differ (the build
  replaced them all three). Set 14 = block 1, set 15 = block 3, set 16 = block 5. The walls use 14 to 16 only
  (`HDR[4..6]`); the 8X8DB sets 1 to 9 are not referenced by area 1 and the build does not touch them.
- **Which TLB was installed during the area-1 run:** the candidate that reproduces the DOS screen is
  `gfx-a4-T14h/area1/8X8DC.TLB` (100.00%). The T14h root `8X8DC.TLB` (v2-r0, area 4) gives 91.2%, the A2d work copy
  (sets 14 = 15) 96.4%, the stock 90.8%. The work copy now holds the A2d TLB (sha 7a0cdab..., restored after the run).
- **The PoR render at the same key (ASSUME the H1 to H4 renderer holds at `7,4 S`, an uncaptured key):** its colour-2 pixels
  coincide with the DOS green pixels (141 of 141 DOS green pixels are index 2 in the PoR render). The model's wall pixels
  equal the render on 90.3% of the 732 DOS wall pixels at `7,4 S`.
- **Conclusion:** the green is PoR's block-3 colour-2 art at `7,4 S`. There is no stale-id or palette bug in the area-1
  build. The T14.17 "green looks like FRUA vine art" guess was wrong, and the T14.17 mismatch came from comparing a DOS
  cell with a different PoR key (the survey has no view at `7,4`).

## 7. Corrections to earlier notes (MEAS)

1. **A3b / A3c / A3d coordinates.** The DOS `11,8 S` was compared with PoR `(8,11) S`. The identity is DOS `8,11 S`
   (model 93.9%, not measured in DOS). `11,8` is neither the identity nor the transposed key (which is `11,8 E`).
2. **A3d area 1 `7,4 S`** is not a transposition of a PoR view that the survey has. The survey view for area 1 `(4,7) S`
   is the identity to use.
3. **A2d backdrop `37ef` (floor 72) is not the PoR background** (section 5.3). The e3b8 picture (horizon 48) is exact and
   scores 14 points higher on the area-2 survey. The 99% area-2 result was measured on one view where the walls cover
   the horizon.
4. **Area 2 build.** The A2d walls use block 1 for all three sets (`group_blocks` None; set 15 = set 14 byte for byte).
   The PoR winner blocks 2/4/1 (A3c) lift the area-2 survey identity from 77.9% to **90.2%** raw (built as
   `data/work/gfx-a3e/build-area2-241`, TLB `data/work/gfx-a3e/area2-241/8X8DC.TLB`, verify ok). The A2d DOS match at 14,4
   (99%) did not depend on this, so the winner blocks are not yet confirmed in DOS.

## 8. What a DOS re-run must do (the plan this analysis supports)

1. **Area 4:** stand at display **8,11 facing S** (not 11,8). Module `POR4B21` (GEO015), TLB v2-r0 (sets 14 to 16 = blocks 1/5/9),
   backdrop picture 8 of `gfx-a4-var/dos/BACK.TLB` (e3b8, horizon 48). Predicted 93.9% for that view (raw); the DOS run
   should land near it. Compare with PoR `(8,11) S` (`synth-area4-GEO4_21`). Also `7,4 E` (model 100%).
2. **Area 1:** stand at display **4,7 facing S** (not 7,4). Module `POR1B18` (GEO005), TLB `gfx-a4-T14h/area1/8X8DC.TLB`
   (blocks 1/3/5). **Backdrop: a white-sky picture is required** (section 9): predicted 97.5% with white sky, 73.6% with cyan.
   The `7,4 S` view stays unmatched (no PoR survey view; the model says it is the green-vine view).
3. **Area 2 (control):** build sets with the winner blocks `--group-blocks 2,4,1 --bearing region0 --swap 11:14` and use the
   e3b8 backdrop (horizon 48), not 37ef. Predicted survey identity 90.2% (raw) vs 77.9% now. Re-check at 14,4 S/W.
4. Use `gfx_a3e_cell_map.py` on each DOS capture (`--dos-capture "x,y,F=PATH"`) before reading any DOS percentage.

## 9. Colour plan per area (data only)

| area | sky (PoR) | floor | DOS picture now | plan |
|---|---|---|---|---|
| 1 | white, EGA 15 | brown, EGA 6 | 8 (cyan) | **new BACK picture** = a copy of picture 8 with the sky index recoloured to white; a free id (14 to 19 are absent from the stock file, `ua_backdrop_to_back` maps them to themselves, ASSUME); design `HDR[8] = 14` (zone 0). Predicted identity raw 89.7% (what-if, `--backdrop-recolour 85,255,255=255,255,255`). Build not done (`tools/gfx_dos_backdrop.py` can patch a palette; not run here). |
| 2 | cyan, EGA 11 | brown | 8 of `e3b8` (cyan 0 to 47) | keep picture 8 of `e3b8`, retire `37ef` (dark rows 17 to 44). |
| 4 | cyan | brown | 8 of `e3b8` | keep. |
| 6, 8 | cyan | brown | (no module) | keep picture 8 of `e3b8`; per-area zone pictures are not needed (all cells zone 0 in the modules read). |

Per-area zones: the cell zone bits of the three modules are all zero (MEAS); a multi-zone area would need the zone rule
resolved (UNKNOWN, section 5.2).

## 10. Open (UNKNOWN) and assumptions

- **UNKNOWN: the area-4 DOS gap.** The model reproduces the DOS panel at `11,8 S` only at 80.1%. The largest unmatched
  classes are grey (7) pixels the DOS shows where the model has backdrop (266 px) or a wall of another colour (224 px),
  with the most mismatches in cell row 6 (pane rows 48 to 55, 366 px), and black DOS pixels where the model draws a wall (97 px). Not the
  off-map rule (`wrap` and `open` give 80.1% both), not a TLB among 134 candidates (best 82.5%). Next: a DOS run at the
  correct `8,11 S` will say whether the model is short for area 4 in general.
- **UNKNOWN: which zone reading the engine uses** (`& 3` or `>> 2 & 7`); both give zone 0 here.
- **ASSUME: the PoR renderer holds at uncaptured keys** (`7,4 S`, `4,7 S` walks). It reproduces the 60 survey views
  100% in the triple search (A3c), and the PoR screen at `14,4 S` (section 1).
- **ASSUME: `CALL_LINE` placement and the far caps** (A2b engine model). Their effect is in the walls, not the
  coordinate rule.
- **UNKNOWN: whether the DOS engine's `ua_backdrop_to_back` clamp (`g_back_max`) matters** for ids above the stock picture
  count. The white-sky picture needs an id the engine accepts.
- **Not done:** the white-sky picture build; the area-2 DOS run with the winner blocks; any DOS window (forbidden here).

## 11. Files and commands

- Tool: `tools/gfx_a3e_cell_map.py` (CLI, read-only, output under a folder named `data`; exit 2 on refusal).
  Example: `python tools/gfx_a3e_cell_map.py --install "G:/Games/Pool of Radiance" --area 4 --wd-sets 1:1,2:5,3:9
  --survey data/work/por-survey/synth-area4-GEO4_21 --module data/work/gfx-a3/dos/area-4/design-geo15/POR4B21.DSN/GEO015.DAT
  --tlb data/work/gfx-a4-var/v2-r0/tlb/8X8DC.TLB --back data/work/gfx-a4-var/dos/BACK.TLB
  --dos-capture "11,8,S=data/work/gfx-a4-T14h/cmp/A4-811-S-por-vs-dos.png@270" --out data/work/gfx-a3e/area-4`
- Runs (git-ignored): `data/work/gfx-a3e/area-1`, `area-1-whitesky`, `area-4`, `area-2-back37`, `area-2-back48`,
  `area-2-241-back48`, `colours-area-6`, `colours-area-8`; builds `build-area2-241`, `area2-241/8X8DC.TLB`.
- Tests: `tests/test_gfx_a3e_cell_map.py`, 14 synthetic tests, pass (run with `OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL`
  set). Existing tools used but not changed: `gfx_a2b_view_diff.py`, `gfx_por_region.py`, `por_render_view.py`,
  `por_view_geo_correlate.py`, `geo.py`, `gfx_dos_tlb.py`, `gfx_wallset_build.py` (the area-2 build only).
- Scratch probes (not committed): session scratchpad.
