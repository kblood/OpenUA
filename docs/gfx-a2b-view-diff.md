# G-ART A2b: why the DOS FRUA view of PoR wall art differs from the PoR capture (cell 14,4, facing S and W)

**Status: ANALYSIS, 2026-11-27. `playable: false`, `binds_wall_slot: false`. Records no port result.** Nothing under `src/`,
the DOS work copy, the retail install or the PoR install was written or run. No DOS run, no PoR game run, no codeword.
Tool: [tools/gfx_a2b_view_diff.py](../tools/gfx_a2b_view_diff.py). Tests: [tests/test_gfx_a2b_view_diff.py](../tests/test_gfx_a2b_view_diff.py)
(34 synthetic, pass). Outputs (git-ignored): `data/work/gfx-a2b/` (`report.md`, `report.json`, `dos-*.png`,
`compare-as-built-vs-capture.png`). Plan: [por-conversion-plan.md](por-conversion-plan.md) (GOAL G-ART, A2b).
Prior: [gfx-a2-dos-check.md](gfx-a2-dos-check.md), [gfx-wallset-build.md](gfx-wallset-build.md), [gfx-a0-slot-proof.md](gfx-a0-slot-proof.md),
[gfx-frua-piece-geometry.md](gfx-frua-piece-geometry.md).

Labels: **MEAS** measured by this run on the named inputs (read only). **ASSUME** an assumption, named where used.
**UNKNOWN** not established. Everything about the DOS engine below is a prediction until a DOS screenshot after the fix is compared.

## 0. Answer in short

1. **The module map is not the cause.** MEAS: all 1024 edges of GEO2 block 20 equal the PoR source (wall slot and door flag)
   in the converted module GEO010, and every module byte equals the slice rule (`por_map.map_edge`, door-1 passability 0).
   At (14,4) the module has N = 14 solid, E = open, S = 15 door (passability 0), W = 14 solid, the same as PoR.
   **The module has no edge that is open where PoR draws a wall** for these two views.
2. **The walk is the same.** MEAS: `gfx_por_region.scene_calls` on the PoR data and on the module data gives identical
   draw calls for (14,4) facing S (13 calls) and facing W (14 calls). The same faces are drawn at the same places.
   The difference is only in what each face draws.
3. **The PoR side is exact.** MEAS: the PoR render (`por_render_view` survey tables, banks and learned background) equals
   `turn1.png` (S) and `step1.png` (W) on the whole 88x88 pane, ceiling and floor included: **0 of 7744 pixels differ** in both.
4. **Two drawing defects in the A1 wall sets explain the DOS view** (both in the art data, not the binding):
   - **(a) Vertical placement.** A1 cut every piece bottom-aligned in its PoR run region (it drops the top rows), but wrote
     the piece's y-bearing as 0 or 1. The DOS engine places a piece from the walk's call line and subtracts the stored
     y-bearing, so each piece is drawn top-anchored. Overlay pieces (facets 2 to 4, which are shorter than their region)
     therefore sit too high. The door: piece set 16 idx 45 (slot 15, run G) is drawn 14 rows higher than PoR's door.
   - **(b) Far caps.** Facets 2 to 4 of a group draw the group's facet-0 piece (idx depth+2) behind their own near piece.
     Group 2 facet 0 is slot 11's art, and slot 11 has black arches (colour 0). Where the near overlay is transparent, those
     black arches show where PoR draws grey wall.
5. **The model that reproduces the DOS screenshots** (MEAS of the prediction against the screenshot, ASSUME for the
   engine constants, section 3): stored bearings + top-anchored call line + far caps gives **94.9%** of the sampled pane
   (S; the pane box was fitted on this capture) and **91.1%** (W; out of sample) within 30 per channel. Without far caps:
   76.2% and 73.8%. The bottom-aligned reading (what A1 meant) matches DOS at 87.2% and 80.1%, so it is not what the
   DOS shows.
6. **Proposed fix, data only** (section 6): F1 writes each A1 piece's y-bearing as `h + 8 - 8*ROWS` (the bottom-aligned
   position the cut was taken from). F2 is the far-cap art: swap the wall bindings of slots 11 and 14 so each group's facet 0
   is a plain grey wall (slot 14 uses only colours 7 and 3). Predicted match to PoR: F1 alone 92.4% (S) and 95.7% (W), from
   81.1% and 78.4% now. The remaining black leak is the far-cap art only; with it removed the upper bound is about 99%
   (HYPOTHESIS, not measured).

## 1. Edges at (14,4) and its neighbours (MEAS, `report.md` section 1)

Display (a,b) = (row,col), bytes N,E,S,W (`docs/geo-format.md`, T13.10). Engine fold (`boot.c:14752-14755`): group = (n-1)//5,
facet = (n-1)%5; the group's set is `HDR[4+group]` = 14, 15, 16.

| cell | edge | byte | passability | nibble | group | facet | set | PoR slot/door | rule | bound slot |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| (14,4) | N | ee | 14 | 14 | 2 | 3 | 16 | 14/0 | solid | 14 |
| (14,4) | E | 00 | 0 | 0 | - | - | - | 0/0 | open | - |
| (14,4) | **S** | **0f** | 0 | **15** | 2 | 4 | 16 | 15/**1** | auto-door | 15 |
| (14,4) | W | ee | 14 | 14 | 2 | 3 | 16 | 14/0 | solid | 14 |
| (13,4) | E | ee | 14 | 14 | 2 | 3 | 16 | 14/0 | solid | 14 |
| (15,4) | E | 0b | 0 | 11 | 2 | 0 | 16 | 11/1 | auto-door | 11 |
| (14,5) | N | 0a | 0 | 10 | 1 | 4 | 15 | 10/1 | auto-door | 10 |
| (14,5) | W | e9 | 14 | 9 | 1 | 3 | 15 | 9/0 | solid | 9 |

The binding is identity (wall_bindings n -> n for 1..15; art_sets [14, 15, 16]). Door flags are not bound (door_bindings
absent), so a door edge takes its identity nibble.

**Shared edges (MEAS).** 74 wall pairs store different nibbles on the two sides (for example (14,4).S = 15 and (14,5).N = 10).
The PoR module and the PoR source agree on all of them. The PoR renderer reads the cell's own edge: the S door at (14,4) is
slot 15 (the door art in `turn1.png`), not slot 10. **UNKNOWN:** whether the engine ever reads the other side's copy; not
needed for these two views.

## 2. What PoR draws (MEAS)

- `turn1.png` (14,4 S) and `step1.png` (14,4 W) equal the PoR render on all 7744 pixels (section 0, item 3). The door at S
  is at pane rows 48 to 71, columns 32 to 55 (black frame, brown panel). The floor is brown across the bottom with the
  perspective edges; the ceiling is cyan.
- The walk for S (13 calls) and W (14 calls) is in `report.md` section 2. The walls that matter: the S door is run G (k = 6)
  slot 15 at columns 2 and 9 (plus an off-pane call); the W front wall is run G slot 14 at columns 2 and 9; the side walls
  are runs B, C, E, F, H, I of slots 9, 14 and 15.

## 3. What the DOS engine draws (prediction, ASSUME for the engine constants)

Engine rules used (all from source, checked against the stock TLB data):

- **Fold and set** (MEAS of source, `boot.c:14752-14766`): nibble n -> group (n-1)//5, set `HDR[4+group]`, facet (n-1)%5.
- **Piece index** (`boot.c:14785-14796`, `gfx_wallset_build.near_index`): near idx = NEAR_BASE[facet] + depth, NEAR_BASE =
  (2, 12, 21, 30, 39). Facets 2 to 4 first draw the group's facet-0 piece idx depth+2 (the far cap), then the near piece.
- **Depth** from the walk run: A..I = 0..8, J = -1 (`gfx_cut_front.FRONT_ROWS`).
- **Placement** (ASSUME, calibrated; see section 7): pane x = 8*col - xbear, pane y = 8*row + 8 - ybear. The stock TLB has
  ybear 0 for every facet 0 and facet 1 piece, and negative ybear for facets 2 to 4 (-2 to -61), which is the stock way of
  pushing an overlay down (MEAS, `dump of 8X8DC.TLB`, retail, read only).
- **Background** (ASSUME): backdrop picture 8 of BACK.TLB, the 88x88 recoloured picture, under the walls.

What A1 wrote (MEAS of `data/work/gfx-a2/8X8DC.TLB`): every piece of sets 14 to 16 has ybear 0 or 1 and xbear 0. The cut
(`gfx_wallset_build.piece_geometry`) is bottom-aligned: rect y = region top + (region rows*8 - h). So the stored bearing
does not carry the bottom alignment, and the engine's top-anchored line draws the piece high.

### 3.1 The door (MEAS, the dump of set 16 idx 45)

Set 16 idx 45 = facet 4, depth 6, 40x42, from run G of slot 15. Its door is in piece rows 18 to 41. The PoR region for run G at
call (row 1, col 2) is 64 rows (pane rows 8 to 71). Bottom-aligned, the piece sits at pane y 30 and its door at rows 48 to
71, which is where PoR's door is. Top-anchored with ybear 0 (what the DOS engine does with the stored bytes), the piece sits
at pane y 16 and the door at rows 34 to 57. **The DOS capture door is at rows 33 to 57** (`20-v3-at-14-4-facing-S.png`), so the
top-anchored reading is the one the screen shows. The 14-row gap is 22 dropped rows minus the 8-row call offset.

### 3.2 Prediction against the screenshots (MEAS of the prediction; ASSUME box)

| view | placement | far caps | DOS screenshot match | PoR capture match |
|---|---|---|---:|---:|
| S | as built (stored bearings) | yes | **94.9%** (7351/7744, box fitted in sample on this capture) | 81.1% |
| S | as built | no | 76.2% | 73.0% |
| S | fixed (bottom-aligned bearings) | yes | 87.2% | **92.4%** |
| W | as built | yes | **91.1%** (7053/7744, out of sample for the box) | 78.4% |
| W | as built | no | 73.8% | 72.2% |
| W | fixed | yes | 80.1% | **95.7%** |

Pane box for the screenshots: [55, 107, 231, 319] (ASSUME, fitted on the S capture by a coordinate search of +-6 px per side;
the W capture is not used for the fit). Match means within 30 per channel of the sampled RGB.

Images: `data/work/gfx-a2b/compare-as-built-vs-capture.png` (left: prediction; right: DOS capture; top S, bottom W). The
as-built prediction reproduces the door position and size, the brown mound below it, the black arches on both sides, and the
cyan band. The residual is the pane box and small edge differences.

## 4. Symptoms explained (MEAS of the as-built prediction, which reproduces the screen)

| symptom in the DOS screenshots | cause | evidence |
|---|---|---|
| The door is far away and small, at the end of a corridor | the door is a 40x42 overlay (set 16 idx 45) drawn 14 rows high, sitting on the backdrop floor | door rows 34 to 57 vs PoR 48 to 71 |
| Black triangles or arches on both sides at mid height | far caps: group 2 facet 0 is slot 11's art (set 16 idx 8, 9, 10), which has colour-0 arches | black pixels by last writer, S: far caps 782 (358 + 252 + 172), front door frame 168; W: far caps 830 (454 + 204 + 172), left-side door (slot 15, run H) 91 |
| Floor brown only inside the wall outline; no perspective floor | short overlays drawn top-anchored leave the lower part of the view to the backdrop; the backdrop floor is one flat picture | W front band rows 40 to 71, cols 16 to 71: 368 of 1792 px show the backdrop as built, 28 when fixed |
| Corridor where PoR shows a closed wall one cell ahead (W) | the front wall of W is run G slot 14 (facet 3, set 16 idx 36, 40x39 class) drawn top-anchored; the lower part is empty, so the backdrop shows through | same band count as above |
| Ceiling as a rectangle, not a trapezoid | the backdrop picture is flat; PoR's ceiling is the per-row background of the walker. Once the wall pieces are placed, the cyan matches PoR exactly (1288 of 1288 at S) | fixed model vs PoR, cyan column |

## 5. What the zero of A0 and A1 did and did not show

A0 and A1 placed the cut pieces with their own model (`gva.place` with a blit computed from the piece's own y), which is
self-consistent with the cut. The engine does not place a piece from its own height: its line comes from the walk call,
and the stored y-bearing is the only per-piece offset. So "0 differing pixels in the assembler" (A0, A1) did not test the
engine's placement, and the 141 cut checks passed although the stored bytes do not encode the cut's position. This is the
gap the DOS view shows. (The far caps were also not in the A0 test: its slot-14 pieces were in facet 0.)

## 6. Proposed fix, smallest data-only first

**F1, placement (certain from the mechanism; to be tested in DOS).** For each A1 piece write the y-bearing
`ybear = h + 8 - 8*ROWS(run)` (ROWS in cells: 2, 4, 4, 4, 8, 8, 8, 11, 11, 2 for runs A..J), keeping the bottom-aligned cut.
Facet 0 pieces (h = 8*ROWS - 8) get 0, which is the stock value. Negative values for short facet 2 to 4 pieces match the stock
pattern. The change is in the ybear bytes of the TLB pieces (`tools/gfx_wallset_build.py` writes them, currently from
`blit_for`). Predicted: PoR match 81.1% to 92.4% (S), 78.4% to 95.7% (W); backdrop px in the W band 368 to 28.

**F2, far-cap art (hypothesis; the remaining black leak).** Facets 2 to 4 of a group draw facet 0 of the same group behind them.
Under identity binding, group 2 facet 0 is slot 11, whose art has colour-0 arches, and every facet 2 to 4 of group 2 shows it
where the overlay is transparent. The smallest data-only change is to swap the bindings of slots 11 and 14 (wall_bindings
11 -> 14 and 14 -> 11): slot 14 (colours 7 and 3 only, per the A1 colour census) becomes group 2 facet 0, so the far caps are plain
grey; slot 11 moves to facet 3. The module nibbles of those two slots change (rebuild with `por_slice_build --wall-manifests`
using the swapped manifest). Predicted upper bound on the match with F1 + F2: about 98.9% (S) and 99.4% (W), if the far-cap
replacement is exact. **Not measured.** Effect on other areas (area 8 uses set 16) **UNKNOWN**.

Rejected or not the cause: removing the far caps (75% against PoR, worse); a different ceiling or floor (the cyan and brown
match exactly once the walls are right); a different door-flag rule (the door is slot 15 in both PoR and the module).

Residual after F1 (MEAS): 586 px wrong at S, of which 504 are predicted black (far-cap arches); 334 px wrong at W, of which
289 are black. So F2 is the next target after F1.

## 7. How to test in DOS (not run)

1. **Stop first.** A DOS window restart is needed to reload the TLB (the A2 notes: the game caches the backdrop; the TLB is read
   at load, **UNKNOWN** whether a design reload suffices). The DOSBox window PID 45368 must not be stopped in this task. Ask the
   user before any restart.
2. Build the F1 TLB (sets 14 to 16 with the new ybear) and, for F1 + F2, the swapped-binding TLB. Write it into the work copy only
   (`data/work/frua-dos/game/DISK2/8X8DC.TLB`, after the `prepare` step; the stock is backed up in `data/work/gfx-a2/backup/`).
   Keep BACK.TLB as it is.
3. Keys as in A2: start 15,4 facing W (the PORSLICE start); `up` gives 14,4 W; `right` three times gives 14,4 S. Capture the 3D
   pane with the same window geometry (box [55, 107, 231, 319], re-check it on the first capture).
4. Run `tools/gfx_a2b_view_diff.py` with `--dos-capture S=...` and `--dos-capture W=...` on the new screenshots. Pass criteria:
   F1 alone: PoR capture match at least 92% at S and 95% at W (predicted 92.4% and 95.7%); the door at S inside pane rows
   48 to 71. F1 + F2: at least 98%, and fewer than 30 black pixels in each view.
5. The screenshots of this A2b analysis are the baseline: `frua-dos-shots/T14c/19` (W) and `20` (S), as built.

## 8. Limits and UNKNOWN

- **ASSUME, engine constants:** the call line is pane y = 8*row + 8 and x = 8*col (calibrated on one door at the G call at
  column 2, with the stock ybear convention). Not read from the layout code of CODE 7; the DOS run will test it.
- **ASSUME, the walk:** the DOS engine emits the same calls as the PoR walker for these faces. The layout tables are the
  same numbers (geometry doc claim 33), but this run checks only the PoR-side walk equality of the two maps.
- **ASSUME, the box:** the DOS pane box is fitted in sample on the S capture. The W match is out of sample and still 91.1%.
- **UNKNOWN, the jt200 wrap:** the `sub == 10` reset (`boot.c:14762-14766`) is not modelled; deeper views may differ.
- **UNKNOWN, palette:** the wall colours are the EGA stand-in (A1). The PoR captures use exact EGA colours, so the index
  comparison is exact; the RGB of real PoR walls is still not read.
- **UNKNOWN, other areas and zones:** only (14,4) S and W are analysed. Area 8 uses set 16 and is affected by F1 and F2.
- **Not done:** no DOS run, no fix built, no binding change applied, no emulator. Nothing under `src/`, `data/` (committed) or
  the installs was changed.

## 9. Tests and run

- `tests/test_gfx_a2b_view_diff.py`: **34 passed** (synthetic: fold and facet rules, placement identity for the fix, far-cap
  order and last writer, edge and whole-map counts, shared-edge check, manifest and output refusals, PNG reads).
- Run (read only on the installs; output under `data/`):
  `python tools/gfx_a2b_view_diff.py --install "G:/Games/Pool of Radiance" --module data/work/por-slice/run-por-art/final/PORSLICE.DSN/GEO010.DAT --manifest data/work/gfx-a2/manifests/area-2.json --survey data/work/por-survey/synth-a-GEO2_20 --tlb data/work/gfx-a2/8X8DC.TLB --back data/work/gfx-a2/BACK.TLB --por-capture S=data/work/por-shots/turn1.png --por-capture W=data/work/por-shots/step1.png --dos-capture S=data/work/frua-dos-shots/T14c/20-v3-at-14-4-facing-S.png --dos-capture W=data/work/frua-dos-shots/T14c/19-v3-at-14-4-facing-W.png --out data/work/gfx-a2b --json data/work/gfx-a2b/report.json --print-md`
