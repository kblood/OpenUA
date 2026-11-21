# Pool of Radiance: first view-to-tile analysis (M2, step 1)

**Status: OBSERVED FROM THE RETAIL GAME, 2026-11-20. `playable: false`. Binds no wall slot yet.**
One view only: GEO2 block 20, cell `15,4`, facing W (`data/work/por-survey/run1/01-start.png`, git-ignored).
Method and route: [por-runtime-observations.md](por-runtime-observations.md). Plan: [por-conversion-plan.md](por-conversion-plan.md).

## Method

1. The window screenshot is a clean pixel-doubled EGA frame: client origin `(8,51)` in the 656x459 PNG,
   2x2 blocks, 16 EGA colours only. Undoing the 2x gives an exact 320x200 index image.
2. The first-person view is the 88x88 region at frame `(24,24)`, i.e. an 11x11 grid of 8x8 cells.
3. Each cell is packed to the 8X8D tile format (4 bits per pixel, 32 bytes) and looked up in (a) guest RAM
   and (b) every decoded block of every `*.DAX` in the install.

## Observed (this one view)

| Fact | Observation |
| --- | --- |
| The view is an 11x11 grid of 8x8 cells | 15 distinct cells across 121; diagonal-edge cells repeat in 4-cell runs along the perspective edges |
| Door cells come from tile files | cells `(2,5) (3,5) (2,6) (3,6)` equal 8X8D2/8X8D1 block 1 tiles 40, 41, 42, 50 |
| Wall-joint line cells come from tile files | cells `(4,4..6)` and `(6,4..6)` equal 8X8D1 block 203 tiles 39 and 38 |
| 8X8D2 block 1 (70 tiles) is resident in RAM as one contiguous table | tile `t` at linear `0x47E29 + 32*t` (all 70 found); WALLDEF2 block 2 (one 780-byte record) is resident at `0x3D0E8` |
| Flat grey wall, solid cyan ceiling, solid brown floor and the diagonal edge cells are NOT in any DAX file | a byte search of every decoded block of every `*.DAX` found no 8x8 cell equal to the cyan, brown, or diagonal cells (the solid cyan only appears as unrelated picture data in `FINAL5`/`PIC1`) |

## What this changes

Hypothesis (labelled, not established): in this dungeon view the engine fills the large wall/ceiling/floor
polygons itself and uses 8X8D tiles only for features (doors, joint lines). If so, "WALLDEF -> 8X8D binding"
decides doors and decorations, not the base wall colour, and M2 must compare feature cells (doors, arches,
joint lines) across cells and facings. A WALLDEF value range (1..115) larger than the 70-tile table also shows
the index is not a direct 8X8D2 block-1 index; the tile source for values above 70 is not yet located.

## Not yet known

- Whether the flat fills are procedural or a tile source this search missed (e.g. a tile set built at run time).
- The WALLDEF value -> tile index relation (values are not directly tile indices in the resident table).
- Any other cell or facing; one view cannot establish a rule.

## Tool and the four facings (added 2026-11-20)

`tools/por_view_tiles.py` (Haiku-built, 22 synthetic tests, observation-only) reproduces the method above:
`python tools/por_view_tiles.py SHOT.png --install <POOLRAD> --ram RAM.bin --out report.json`.
Run on the four facings at `15,4` of GEO2 block 20 (W, S, E, N), it reports 15 / 9 / 15 / 9 distinct cells.
Observed across all four:

- The same small set of source tiles recurs: 8X8D1 block 203 tiles 38 and 39 (the wall-joint lines, always the
  same two, mirrored left/right with facing) and tile 12 (flat grey, the ordinary wall face); 8X8D1/2/3 block 1
  tiles 13-16 for the archway/door interior shading (E view); block 1 tiles 40-42 and 50 for the plank door (W view).
- Block 1 and block 203 tiles are shared across `8X8D1..3` (block 1 is byte-identical in those archives), so a
  matching tile does not by itself say which archive the engine read it from.
- In every facing the cyan ceiling cells, the brown floor-edge cells and the 7/11 and 6/7 diagonal cells stay
  unmatched against every installed tile.

Still one area, one cell: this is a description of what the original draws, not a binding rule.

## Synthetic survey and the walk hypothesis (added 2026-11-20)

Evidence below is **observed** (original game, DOSBox-X, one install) unless labelled **hypothesis**. CoK/COAB
rules are the source of the hypothesis only; none of it is taken as PoR fact until a prediction survives.

**Method.** `tools/por_explore.py` walked 20 cells of GEO2 block 20 and recorded 81 views (explore1). To reach
other maps without playing through the game, `tools/por_synth_survey.py` (Haiku-built, 52 synthetic tests; live
use below) pokes into the **emulator's** RAM only: the decoded 1024-byte GEO body into `0x3DA10`, the cell into
`0x1B4AD..0x1B4AE` and `facing+2` into `0x1B4AF`, then presses `left` so the game turns to the wanted facing and
redraws. It reads x,y,facing back and checks them. `GameLink.poke` refuses any range outside those two windows.
Retail files and the save state are untouched; the throwaway session is stopped afterwards. The run is flagged
`emulator_ram_edited: true`, `playable: false`.

**Live check (probe).** Poking `GEO2.DAX/9`, `3,5`, facing E and pressing `left` redrew the 3D view and the status
line (`3,5 E`) for that map; the redraw is real engine output for the poked map.

**Run `synth-a`** (evidence, git-ignored: `data/work/por-survey/synth-a*`): 400 samples (3 blocks of GEO2.DAX,
132-134 random cells each, random facing, seed 20261120), 400 views, 0 failed read-backs, 0 abnormal screens,
~14 min. Views were split per block and run through `tools/por_view_predict.py` (the CoK far-to-near walk
**hypothesis**, wrap mode; the walk and its tables were written before these maps were seen):

| GEO block | views | drawn cells predicted | cell id -> observed tile function holds | ids function / inconsistent |
|---|---|---|---|---|
| GEO2.DAX/9  | 134 | 9950  | 100 % | 119 / 0 |
| GEO2.DAX/15 | 134 | 9828  | 98.45 % | 175 / 3 |
| GEO2.DAX/20 | 132 | 10317 | 98.87 % | 97 / 2 |
| explore1 (GEO2.DAX/20, played) | 81 | 6588 | 94.46 % | 52 / 7 (+16 mostly) |

"Explained" means: every cell the walk says is drawn with relocated id N shows one single 8x8 tile across all
views. It tests the slot geometry (which cell, which piece, which facing) and the relocation, not which bank
tile the id means. Maps 9 and 15 were not used to build the walk, so this is a held-out confirmation of the
geometry on two further maps (same resident WALLDEF2/8X8D2 art, so not a second art area).

**What this supports (still hypothesis, one art area):** the first-person view is drawn by walking the cells
in front of the party by distance in the CoK piece order, using the GEO plane wall ids relocated through the
three WALLDEF sets; off-map cells wrap (wrap explains marginally more than open, 2 views differ).

**H2 (id -> tile) across the three maps:** set 2 matches 91-95 % of ids, set 3 85-100 %, set 1 89-92 % (tile
index = id - symbol_set_fix of the set in the bank paired with it). Systematic exceptions repeat on all maps:
set 1 ids 103/104 (bank index 57/58) observe tiles `c4`/`c2`, ids 46/47 observe `c28`/`c27`; set 2 ids 149 and
165; set 3 ids 208-210. Set 0 (ids below 0x2E) resolves by `index == id - 1` for only 43-63 % of ids that have
a bank candidate; many set-0 ids have no tile candidate in any installed 8X8D block (flat/procedural cells).

**Open items (not explained):** (1) relocated ids 190/191 (0xBE/0xBF, set 3) show 19-21 different tiles each,
so they are not a function of the id alone on this walk (top tile 24-28 % of occurrences) - the likely cause
is a draw detail the walk omits (door state, overlay order or a second layer), which is unverified; (2) 31-124
non-uniform cells where the walk predicts background; (3) the consistent H2 exceptions above.

**Gate status.** M2 asks for >= 3 cells verified in >= 2 areas. Cells verified: very many, on three maps; areas:
all three maps use the same art sets, so the "two areas" half is **not met**. Reaching a map with different
WALLDEF/8X8D sets needs the game to load them (poking the map alone does not), e.g. a save in another area.

## Seven more areas via patched save copies (added 2026-11-20)

Evidence below is **observed** (retail game in DOSBox-X) unless labelled hypothesis.

**How another area is loaded (observed).** The game's own Load command (`l`, then the save letter) reads a
13,137-byte save that holds a RAM image of the area structs and a copy of the current map's ECL block. Editing a
COPY of `SAVGAMA.DAT` placed in the DOSBox overlay directory (`data/work/dosbox-x/overlay/POOLRAD/`, which shadows
the retail file; the retail file is never written) makes the game load another area. The patched bytes, with the
live evidence for each:

| save offset | meaning (observed effect) |
|---|---|
| 0 and 3621 | area digit; the game opens `GEO<n>.DAX`, `WALLDEF<n>.DAX`, `8X8D<n>.DAX` |
| 395 | GEO block id of the first `GEO` open (with 20 in a GEO4 area the first open failed: "Unable to load geo in Load3DMap") |
| 485 | also holds the block id (kept equal; its own effect was not isolated) |
| 1013, 1015, 1017 (u16) | the three WALLDEF block ids; ids absent from `WALLDEF<n>.DAX` stop the load with "Unable to load wallset in LoadWallSet"; 127 is refused there too |
| 5518 | operand of the ECL `Files` opcode (`21 00 <geo> 00 02 00 ff`) inside the embedded ECL block (starts at 5119); the second GEO open reads it |
| 5525, 5527, 5529 | operands of the ECL `Pieces` opcode (`37 00 s1 00 s2 00 s3`) in the same block |
| 12801, 12802, 12803 | x, y, facing |

The same `21 00 <geo> 00 02 00 ff 37 00 s1 00 s2 00 s3` init sequence is at the start of the ECL block of every
area (checked by decoding all ECL blocks), so the Pieces operands of the target map's ECL give its three
WALLDEF block ids. A RAM check shows the save's first 5,200 bytes appear verbatim in guest RAM from `0x3995F`.
Live checks: area 4 / GEO4 block 21 (sets 1,5,9) loaded and drew with area-4 art at `2,0 S`; GEO2 block 15
loaded at `3,3 E`.

**Survey.** One map per area, 60 random cells x random facing each, via `tools/por_synth_survey.py` after the
save patch (`tools/por_area_save.py` builds the patched copy; the run used a throwaway driver with the same
patches). 0 failed read-backs, 0 abnormal screens on 360 samples (six areas x 60). Area 5 could not be run: its init uses
`Pieces 24,25,1` where block 24 of `WALLDEF5.DAX` has two records (the loader spills record 2 into set 2) and
block 25 does not exist, and `tools/por_view_predict.py` refuses multi-record blocks. Prediction run per area
with the Pieces operands as the sets (CoK walk **hypothesis**, wrap mode):

| area / GEO block | sets | views | drawn cells explained | ids function / mostly / inconsistent |
|---|---|---|---|---|
| 1 / 18 | 1,3,5 | 60 | 99.62 % | 101 / 0 / 3 |
| 2 / 9, 15, 20 | 2,4,1 | 134, 134, 132 | 100 %, 98.45 %, 98.87 % | (see previous section) |
| 3 / 14 | 1,3,5 | 60 | 100 % | 74 / 0 / 0 |
| 4 / 21 | 1,5,9 | 60 | 98.21 % | 111 / 3 / 4 |
| 6 / 1 | 2,6,6 | 60 | 95.32 % | 62 / 1 / 6 |
| 7 / 17 | 7,8,23 | 60 | 95.95 % | 68 / 4 / 6 |
| 8 / 16 | 9,20,23 | 60 | 90.87 % | 61 / 2 / 10 |

**Reading (hypothesis support, not proof).** The geometry walk and relocation predict 91-100 % of drawn cells on
nine maps in seven different art areas; the walk and tables come from CoK documentation and were not tuned on these maps
(only the area-2 wall-set triple and the facing/delta measurements came from PoR observation). The lower figures
(areas 6-8) coincide with more inconsistent ids and with weaker id-to-tile agreement for set 2 (H2 matches:
area 4 set 2 14/23, area 6 21/35, area 7 17/28, area 8 3/10; set 3 mostly 8/9 to 34/41), so the id-to-tile
rule `tile = id - symbol_set_fix[set]` is the part that does not generalise. A per-set shift analysis is the next
step (`tools/por_h2_shift.py`, if present). Other open items are unchanged: ids 0xBE/0xBF, background cells the walk
calls empty but that are not uniform, and the unverified multi-record sets (area 5).

**M2 gate (>= 3 cells in >= 2 areas).** Met for the *view geometry* (many cells, seven areas, held out from the
fit). Not yet met for the WALLDEF -> 8X8D *tile binding* rule: it holds for set 1 and 3 in most areas, set 2 only
in some, and no rule is stated until the shift analysis explains the rest.

## Orphan cells and the colour-0xD key (added 2026-11-20)

`tools/por_h2_shift.py`: the modal id-to-tile shift equals the predictor's `SYMBOL_SET_FIX` (0x2E, 0x74, 0xBA) in
every set on areas 2, 4 and 8 (all banks are 70 tiles), so the weak set-2 H2 counts are not a wrong shift. They are
"orphan" ids whose single observed cell matches no tile in any archive block (area 8: 7, area 4: 9, area 2: 3 in set 2).

`tools/por_h2_orphans.py` compares each orphan cell with the predicted bank tile (index `id - shift`). On five surveys
(areas 2, 4, 8) all 50 orphans differ from their tile only at pixels whose tile colour is 0xD, and the number of differing
pixels equals the number of 0xD pixels in the tile. Reading (**hypothesis**, consistent with the data): colour 13 in a
wall tile is a transparent key and the view shows what was drawn underneath (mostly the two flat background colours
0x6 and 0xB; 11 key pixels showed other colours and were not examined). One orphan (GEO2 block 9, set 2, id 0x9F) differs in
a single pixel and is weak evidence by itself.

## Area 5: two-record WALLDEF block (added 2026-11-20)

Area 5's init is `Pieces 24,25,1`; `WALLDEF5.DAX` has no block 25 and block 24 holds two 780-byte records. The save copy used for
the survey loaded block 24 into sets 1 and 2 (the game refuses 25). `tools/por_view_predict.py --wd-spill` (off by default; CoK
section 3.2 "multi-record spill", a **hypothesis** for PoR) fills sets from records in ECL call order, later writes overwriting:

| set 2 filled by | wrap explained | H2 matches (set 1 / 2 / 3) |
|---|---|---|
| spill only: record 2 of block 24 (bank 242) | 71.3 % | 10/12, 0/3, 7/13 |
| second load of block 24: record 1 (bank 241) | **100 %** (4464/4464) | 10/12, 42/44, 7/7 |

Controls (set 2 = unrelated content) explain only 67-71 %, so the 100 % is specific to block 24 record 1 with bank 241. Reading
(**hypothesis**): a later load of block 24 as set 2 replaces the spilled record. The views cannot tell a +0x46 offset from +0 for
that set. "Explained" is consistency (one cell per predicted id), not proof of correctness.

## Residuals explained (T2.3, added 2026-11-20)

`tools/por_view_residual.py` on GEO2 blocks 15 and 20, area 1 and area 8 surveys:

- **Ids 0xBE / 0xBF ("inconsistent")**: tile 190 has only 8 non-key pixels (colour 8, column x=0), tile 191 the same at x=7. Every occurrence
  (98/98, 106/106, 88/88, 80/80) equals its own bank tile under the colour-0xD wildcard. So the variation is only what shows through the key
  (mostly 0x6, 0x7, 0xB, sometimes 0x0, 0x8, 0xF, 0x3, 0x9); the id-to-tile rule holds and the "inconsistent" verdict is a side effect of the
  transparent key (hypothesis, consistent with the data). No single feature fixes which colour shows (best purity 0.55-0.73 with `underlay`).
- **Non-uniform "background" cells** (31-180 per survey): each survey has exactly one such 8x8 pattern (rows: 3 x 0xB, 1 x 0xF, 2 x 0x7,
  2 x 0x6), always in view row 5 (the centre row). The same pattern appears on GEO2 15, GEO2 20 and area 8; area 1 has a different one.
  Reading (**hypothesis**): the background has a fixed horizon cell in the middle row that the flat-fill background model omits. It matches
  no installed tile, so it is drawn by the engine, not from a bank. A renderer needs it as part of the background model.

## Wall-binding table over all WALLDEF records (T2.4, added 2026-11-20)

`tools/por_wall_binding.py` (22 tests) builds a candidate table for every WALLDEF record of areas 1-8 at every set position
(98,280 rows; 38 blocks; output `data/work/por-survey/wallbinding/`, git-ignored). Rule level (index = id - SYMBOL_SET_FIX[set], bank = the
paired 8X8D block): 41,721 in-bank, 47,131 out-of-bank, 7,092 empty, 2,336 no-bank. Observation level (10 surveys): 5,185 consistent,
7,583 mismatch, 845 inconsistent, 84,667 unobserved. Findings:

- Every observed mismatch is an out-of-bank row: set-0 bytes 0x01-0x2A (they belong to the shared set-0 bank, `8X8D1` block 203, index
  id-1, which the table does not model) plus 0x73 and 0xB9 (raw 0x2D wrapping to index -1). No in-bank row mismatches its own bank tile.
- With the 0xD wildcard, 745 id-level comparisons: 646 exact, 99 only through 0xD, 0 failures (the wildcard is a hypothesis; 99 hits depend on it).
- `WALLDEF3` block 0 record 1 needs `8X8D3` block 2, which does not exist (`8X8D3` holds 1, 3, 5, 101-103): the "block*10+i+1" pairing fails
  there (2,336 no-bank rows).
- Observation covers only 3 of the 9-21 (block, record, set) combinations per area, so most rows are unobserved.

**M2 gate assessment.** Met provisionally: the geometry rule and the tile rule reproduce observed views on 9 maps in 7 areas (plus area 5 under the
spill hypothesis); the residual lists (out-of-bank, mismatch, inconsistent) are in `por-wall-binding.md`. Not claimed: that unobserved
(block, record, set) combinations follow the rule, the set-0 bank rule beyond `8X8D1/203` index id-1 (14-16 of ~20 candidates matched), and any
PoR rule for the 0xD key beyond the data seen.
