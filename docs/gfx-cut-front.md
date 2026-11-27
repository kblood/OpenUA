# FRUA facet-0 front-wall cutter from PoR wall slices (task C2)

**Status: PROTOTYPE, 2026-11-24. Records no port result. `playable: false`, `binds_wall_slot: false`, `tier_c: not-run`.**
Tool: `tools/gfx_cut_front.py`. Tests: `tests/test_gfx_cut_front.py`. Outputs: `data/work/gfx-cut-front/` (git-ignored).
Inputs read, not modified: `tools/gfx_por_region.py` (C1), `tools/gfx_view_assemble.py` (C0), `tools/gfx_glib_writer.py`
(G4), `tools/wall_extract.py`, `tools/por_view_predict.py`. Plan: [gfx-port-plan.md](gfx-port-plan.md). Geometry:
[gfx-frua-piece-geometry.md](gfx-frua-piece-geometry.md) (P2). Piece partition: [gfx-piece-partition.md](gfx-piece-partition.md) (P1).

Labels: **[SRC]** read from a file (file:line). **[MEAS]** measured by running a tool on the retail install or on the
P2 dump. **[ASSUME]** an assumption that is not established. **[EVID]** agreement between two independent readings.

## Step 1: the mapping table (written before any cut)

### 1.1 What the mapping has to satisfy

- FRUA facet 0, depths k = -1..8, is pieces idx 1..10 (idx = 2 + k) [P2 finding 3, SRC `boot.c:14785`].
- Sizes: P2 section 4, FRUA set 5 column (`s5`), with the depth ladder of P2 finding 4. Idx 1..8 are one PoR cell
  row shorter than the PoR run region; idx 9 and 10 equal it [P2 section 6].
- PoR run regions: `tools/por_view_predict.py` lines 157-165 (`IDX_OFFSET`, `COL_COUNT`, `ROW_COUNT`, `COLUMN_BASE`,
  `ROW_BASE`). A run is `ROW_COUNT x COL_COUNT` cells, one 8x8 tile per cell. Names: `PIECE_NAME` (line 166).
- Every run is drawn at several column offsets by the walk. Calls of one run are column-disjoint and read the same
  table entries, so **one call's footprint holds the run's whole art** (checked in section 1.3).

### 1.2 The table

Coordinates: `row, col` are cells in the 11x11 grid (view pixel = 8 x cell). `view rect` is the piece's rectangle in
the 88x88 view, `(x, y, w, h)` in pixels. The view is the pane: pane pixel = screen pixel minus 24.
`call` is the walk call (piece, row, col) whose footprint the piece is cut from, at facing 0, party (8, 8), uniform scene.

| FRUA idx | k | FRUA s5 size | PoR run | region (row, col, rows x cols) | call (row, col) | keep region rows | view rect (x,y,w,h) | evidence |
|---|---|---|---|---|---|---|---|---|
| 1 | -1 | 8x8 | J far cap | (4, 5, 2 x 1) | (4, 4) | 5 (drop 4) | (32, 40, 8, 8) | trace (P2 table row 1): six positions, view x 32,16,0,48,64,80 at y 40 = the six J calls (cols 4,2,0,6,8,10) [EVID] |
| 2 | 0 | 8x8 | A far front | (4, 5, 2 x 1) | (4, 5) | 5 (drop 4) | (40, 40, 8, 8) | trace (P2 row 2): view x 40,24,8,56,72 at y 40 = A calls (cols 5,3,1,7,9) [EVID] |
| 3 | 1 | 8x24 | B far left | (3, 4, 4 x 1) | (3, 4) | 4..6 (drop 3) | (32, 32, 8, 24) | trace (P2 row 3): (16,56) = view (-8,32), i.e. the B call at col -1, same art; y 32 = row 4 [EVID] |
| 4 | 2 | 8x24 | C far right | (3, 6, 4 x 1) | (3, 6) | 4..6 (drop 3) | (48, 32, 8, 24) | trace (P2 row 4): (72,56) = view (48,32) exact; (96,56) = view (72,32) = C call col 9 [EVID] |
| 5 | 3 | 24x24 | D mid front | (3, 4, 4 x 3) | (3, 4) | 4..6 (drop 3) | (32, 32, 24, 24) | trace (P2 row 5): (56,56) s5 = view (32,32) exact; (32,56) s8 = view (8,32), a D call at col 1 [EVID] |
| 6 | 4 | 16x56 | E mid left | (1, 2, 8 x 2) | (1, 2) | 2..8 (drop 1) | (16, 16, 16, 56) | trace (P2 row 6): (40,40) s5 = view (16,16) exact; (16,40) s8 = view (-8,16), E call col -1 [EVID] |
| 7 | 5 | 16x56 | F mid right | (1, 7, 8 x 2) | (1, 7) | 2..8 (drop 1) | (56, 16, 16, 56) | trace (P2 row 7): (80,40) s5 = view (56,16) exact; (104,40) s8 = view (80,16), F call col 10 [EVID] |
| 8 | 6 | 56x56 | G near front | (1, 2, 8 x 7) | (1, 2) | 2..8 (drop 1) | (16, 16, 56, 56) | trace (P2 row 8): (96,40) s5 = view (72,16), G call col 9; (-16,40) s5 = view (-40,16), G call col -5 [EVID] |
| 9 | 7 | 16x88 | H near left | (0, 0, 11 x 2) | (0, 0) | 0..10 (all) | (0, 0, 16, 88) | size only: P2 row 9, 16x88 in every set; not in the 25-slot trace [ASSUME: H = idx 9] |
| 10 | 8 | 16x88 | I near right | (0, 9, 11 x 2) | (0, 9) | 0..10 (all) | (72, 0, 16, 88) | size only: P2 row 10; not in the trace [ASSUME: I = idx 10, by analogy with 6/7] |

### 1.3 Why each row holds

1. **Run to idx.** Idx 1-8 are placed by the 25-slot Mac frame (P2 section 4, transcribed from
   `docs/mac-blit-trace-heirs-l5-standing.md`). The trace's own (X0, Y0) for each idx lands on a PoR call of the run named
   in the row. That is the evidence for J, A, B, C, D, E, F and G. Idx 9 and 10 have no trace position. Their run is
   assigned by size and by the H/I side pair, which the 6/7 pair suggests [ASSUME].
2. **Left and right.** B is left (calls at cols -1, 1, 4) and C is right (cols 6, 9, 11). The trace agrees: idx 3 at
   col -1 and idx 4 at cols 6 and 9. E and F likewise (E cols -1, 2; F cols 7, 10). The left/right order is
   [EVID], not a guess.
3. **Which row is cut.** For idx 1-8 the trace y-value equals the PoR region top plus one cell (8 px). So the
   FRUA piece is the **bottom** rows of the PoR region and the cut drops the **top** cell row. This is read from the
   trace positions, not from FRUA art. [EVID, 8 of 8 visible pieces]
4. **Call used.** The walk never calls J at col 5 (its calls are at 4, 2, 0, 6, 8, 10), so J's cut is taken from
   the col-4 call. Every other row uses the walk call at the base column `COLUMN_BASE`, except where the trace fixes
   a different call. The art is the same at every call of one run (section 1.1), so the choice only sets the
   position in the view, and the position is fixed by the table.

### 1.4 Flagged assumptions and what is NOT established

- **[ASSUME] idx 9 = H (near left) and idx 10 = I (near right).** Their size (16x88) is shared by H and I, and FRUA's
  9/10 pair are horizontal mirrors in sets 4, 5, 6 and 8 [P2 finding 9]. The pair could also be the other way round.
  Nothing in the repo fixes which.
- **[ASSUME] "front wall".** The task calls facet 0 the front wall. By PoR names, only idx 1, 2, 5 and 8 (J, A, D, G)
  come from front-facing runs. Idx 3, 4, 6, 7, 9 and 10 (B, C, E, F, H, I) are side runs. So facet 0 holds both the
  front and the side walls at each depth. The cutter covers all ten.
- **[ASSUME] which PoR cell row is cut is the same for all depths** (the top row). It is read from eight trace
  positions; no FRUA art was compared.
- **[ASSUME] the bearings.** The geometry tables carry h and w only. FRUA's bearings (x, y) are not in P2 for facet 0,
  and the PoR art has no FRUA bearing. Cut pieces are written with bearings 0, and the position is carried by the blit
  `(top, left)` = `(8000 + X0/2, 8000 + Y0/2)` where `(X0, Y0)` is the view rect plus 24. That is the same `jt1135` at
  scale 2 used in `gfx_view_assemble.place`. [ASSUME, see the derivation in gfx-view-assemble.md]
- **Sizes are the set-5 sizes.** P2 says set 6 differs at idx 5 (24x26) and idx 8 (56x58). The cutter uses the
  geometry of the PoR region, which is one size for all sets. A FRUA set with other sizes would need its own table.
- **Palette.** PoR EGA index `v` (0..15) becomes FRUA byte `32 + v`, the band base of P2 and
  `gfx_view_assemble.set_palette`. The palette is the EGA standard table (`por_pic_decode.EGA_STANDARD_PALETTE`), a
  stand-in, not PoR's real palette [ASSUME; see gfx-palette-model.md].
- **The 13 key.** PoR index 13 is the transparent key in every tile (`gfx_por_region` `KEY`). A real colour 13 cannot
  be made in PoR's art. The cutter maps key pixels to byte 255 only where the isolated run left nothing under them
  (section 2.3).
- **Only idx 1-10 are emitted.** The writer's set holds 47 pieces. The other FRUA indices (11-47) are not in the
  cut. A per-id file that replaces the whole set would leave them empty, and the engine's behaviour for an
  incomplete set is not known [ASSUME, flagged to the user].

## Step 2: the cut

Command (one per slot; output under `data/work/gfx-cut-front/`, which is git-ignored):

```
python tools/gfx_cut_front.py --install "G:/Games/Pool of Radiance/POOLRAD" --area A --block B --record 0 --slot S --out data/work/gfx-cut-front/NAME
```

Per slot the tool: takes the slot's set and slice from the GEO slot (`set = (S-1)//5 + 1`, `slice = (S-1)%5`), renders
the ten runs with `gfx_por_region.slice_report` (uniform scene, facing 0, party (8, 8), the walk's own calls), cuts the
ten pieces at the section 1.2 rectangles, converts the indices, and writes `spec.json`, `cut_report.json` and the
per-id file `perid/8x8d1NNN.ctl`. The per-id file is written by `gfx_glib_writer.write_per_id_dir`. The spec rebuilds
the same bytes with `gfx_glib_writer.py --spec spec.json --per-id-dir DIR` (checked: `cmp` identical).

**Index rule (the paint rule of gfx-por-region.md, applied to one run):** an opaque PoR index `v` (0..15) becomes
FRUA byte `32 + v`. A pixel that is `None` (nothing drawn) and a pixel that is the key `13` both become `255`
(transparent). A run frame holds `13` only where that run left nothing under it: `paint()` keeps what is under a
key pixel and writes the key only over an empty pixel. So `13` in an isolated run is always "nothing under it", and
it is never an opaque colour. The walk's art never has an opaque colour 13.

**Header.** Height and width are `8 x (ROW_COUNT - cut_top)` and `8 x COL_COUNT`. They equal the P2 set-5 sizes for all
ten pieces (checked by `check_geometry`, which raises otherwise). Bearings are 0. Placement is the blit
`(top, left)` in section 1.4. Palette: EGA standard, `first_col = 32`, padded to 37 by the writer.

**Validation rule.** `validate()` places the piece alone with `gfx_view_assemble.place` at its blit, then compares
the 88x88 pane with the PoR run's pixels over the walk call's **whole** footprint (including the dropped row), mapped
to FRUA bytes. Each piece is one depth, so each scene is one front-wall piece at one depth. The scene is not a
combined ladder: the ten pieces overlap at column 4 (B and D), and a combined view would hide the per-piece diffs.

Read-back: `wall_extract.piece` on the per-id file returns every piece equal to the spec (all ten, all four slots).
`tools/wall_extract.py` on the per-id file itself refuses it (not a GLIB of sets; the engine's per-id form is a single
set). Wrapped in a one-set library (`gfx_glib_writer.build_library`) the CLI lists the ten pieces correctly.

## Step 3: validation, per piece

Four real slots from three areas. The tool's report: `data/work/gfx-cut-front/<NAME>/cut_report.json`. Diff = pixels
where the pane and the PoR reference differ over the 88x88 view. "dropped drawn" = PoR pixels drawn in the dropped
top cell row. Every diff in all four slots lies in the dropped row (column `in dropped` equals `diff`).

| slot (area, block, set, slice) | idx | run | size (w x h) | opaque / transparent | diff | in dropped row | dropped row drawn in PoR | diff bbox (x0,y0,x1,y1) |
|---|---|---|---|---|---:|---:|---:|---|
| a1 b1 s1 (1, 1, set 1, slice 0) | 1 | J | 8x8 | 64 / 0 | 0 | 0 | 0 | - |
| | 2 | A | 8x8 | 64 / 0 | 0 | 0 | 0 | - |
| | 3 | B | 8x24 | 156 / 36 | 0 | 0 | 0 | - |
| | 4 | C | 8x24 | 156 / 36 | 0 | 0 | 0 | - |
| | 5 | D | 24x24 | 576 / 0 | 0 | 0 | 0 | - |
| | 6 | E | 16x56 | 610 / 286 | 0 | 0 | 0 | - |
| | 7 | F | 16x56 | 628 / 268 | 0 | 0 | 0 | - |
| | 8 | G | 56x56 | 2768 / 368 | 0 | 0 | 0 | - |
| | 9 | H | 16x88 | 1116 / 292 | 0 | 0 | 0 | - |
| | 10 | I | 16x88 | 1116 / 292 | 0 | 0 | 0 | - |
| a3 b3 s6 (3, 3, set 2, slice 0) | 1-10 | J..I | as above | 64, 64, 128, 128, 576, 640, 640, 3136, 1152, 1152 opaque | 0 for all | 0 | 0 | - |
| a6 b6 s6 (6, 6, set 2, slice 0) | 1-4 | J, A, B, C | 8x8, 8x8, 8x24, 8x24 | 60/4, 60/4, 160/32, 160/32 | 0 | 0 | 0 | - |
| | **5** | **D** | 24x24 | 576 / 0 | **24** | 24 | 24 | 32,30 - 54,31 |
| | 6, 7 | E, F | 16x56 | 688 / 208 each | 0 | 0 | 0 | - |
| | **8** | **G** | 56x56 | 3136 / 0 | **168** | 168 | 168 | 16,11 - 71,15 |
| | 9, 10 | H, I | 16x88 | 1200 / 208 each | 0 | 0 | 0 | - |
| a1 b5 s11 (1, 5, set 3, slice 0) | 1 | J | 8x8 | 64 / 0 | 26 | 26 | 26 | 32,35 - 39,39 |
| | 2 | A | 8x8 | 64 / 0 | 26 | 26 | 26 | 40,35 - 47,39 |
| | 3 | B | 8x24 | 192 / 0 | 22 | 22 | 22 | 32,26 - 39,31 |
| | 4 | C | 8x24 | 192 / 0 | 22 | 22 | 22 | 49,26 - 55,31 |
| | 5 | D | 24x24 | 539 / 37 | 22 | 22 | 22 | 33,27 - 53,31 |
| | 6 | E | 16x56 | 757 / 139 | 11 | 11 | 11 | 17,11 - 21,15 |
| | 7 | F | 16x56 | 757 / 139 | 11 | 11 | 11 | 65,11 - 69,15 |
| | 8 | G | 56x56 | 3075 / 61 | 184 | 184 | 184 | 16,8 - 71,15 |
| | 9, 10 | H, I | 16x88 | 1272 / 136 each | 0 | 0 | 0 | - |

The record at area 1 block 5 and the record at area 3 block 5 are byte-identical (SHA-256 `a95e670c...` for both;
WALLDEF1.DAX and WALLDEF3.DAX). Their cut and diff numbers are equal for the same slot (scan: slot 11 gives 184 in both).
That is a fact about the install, not a tool bug. Not established: whether the engine loads both (the survey tuples put
block 5 at set 3 in areas 1 and 3).

**Reading.** The dropped top cell row is empty in some PoR blocks (1, 3 and 6-2 scanned, below). Then the one-cell-short
cut is exact in the pixels the run draws. In other blocks (block 5, and block 6 at D and G) PoR draws art in that row,
and the cut loses it. In those cases the cut is not a faithful copy of the run, and the diff is the lost art. This is
the "one-cell-shorter rows" difference the task asked about: it is the row the cut removes, and nothing else differs.

**Census of the dropped row** (`tools/gfx_cut_front.py`, record 0, all 15 slots; area 1 blocks 1, 3, 5; area 3 blocks
1, 3, 5; area 6 blocks 2, 6; scratch script `data/work/gfx-cut-front/scratch/scan.py`):
- area 1 block 1, area 1 block 3, area 3 block 1, area 3 block 3, area 6 block 2: the dropped row is empty in every slot
  (max diff 0). Slots 1-15 all zero.
- area 1 block 5 and area 3 block 5: slots 1, 2, 6, 7, 11, 12 draw in the dropped row. Max diff 184 at slots 1, 6, 11 and
  44 at slots 2, 7, 12. Slots 3-5, 8-10, 13-15 are empty in that row (diff 0). The drawn pieces are idx 1-8.
- area 6 block 6: slots 1-4, 6-9, 11-14 draw in the dropped row at D (idx 5) and G (idx 8) only. Max diff 168 at slots
  1, 6, 11; 152 at slots 2, 7, 12; 56 at slots 3, 4, 8, 9, 13, 14. Slots 5, 10, 15 are empty (0). E, F, H and I never
  drew in that row.
- Not scanned: areas 2, 4, 5, 7, 8 (their WALLDEF blocks were not paired with slots here).

## Mappings I could not establish (not guessed)

1. **idx 9 = H and idx 10 = I, and which is left.** Size only (16x88); no trace position. The 6/7 pair (E left, F right,
   from the trace) suggests the same order. Not checked against any FRUA set.
2. **That the cut row is the top row for every depth.** It is read from the eight trace-visible facet-0 pieces (idx 1-8).
   Those positions only show where FRUA places its piece in the Mac view. They do not show FRUA's art in that row.
   The PoR rows that the cut removes do have art in some blocks (step 3), so the cut is not an art-faithful copy there.
3. **"Front wall" for facet 0.** Facet 0 holds the front runs (J, A, D, G, idx 1, 2, 5, 8) and the side runs (B, C, E, F,
   H, I, idx 3, 4, 6, 7, 9, 10). The cutter covers all ten; it is not a front-only cut.
4. **Bearings.** FRUA's bearings for facet-0 art are not in any table in P2. Cut pieces are written with bearing 0. The
   position is carried by the blit `(top, left)`. The FRUA engine's bearing convention for PoR-derived art is unknown.
5. **The palette.** The EGA standard table stands in for PoR's real colours. The real PoR wall palette is not read.
   The EGA stand-in renders as a stand-in only.
6. **Per-id wall id.** The wall id for a PoR slot (1..16) is not established. The default is 1, and `--wall-id` sets it.
7. **Incomplete set.** Only idx 1..10 (facet 0) are written. The other FRUA indices (11..47) are absent. Whether the
   engine tolerates an incomplete set in a per-id override is not known.
8. **Sizes are set 5.** P2 says set 6 differs at idx 5 (24x26) and idx 8 (56x58). The cutter uses one geometry for all sets.
9. **Area to block to set pairing.** The CLI takes the WALLDEF block as given. The blocks used (area 1 blocks 1 and 5,
   area 3 blocks 3, area 6 block 6) follow the set tuples in `docs/gfx-piece-partition.md`. Those tuples come from
   the survey, not from the engine.
10. **Identical WALLDEF records in two areas.** Area 1 and area 3 block 5 hold identical bytes (step 3). Whether that is
   a retail design or a copy error is not established.
11. **J's call.** The walk never calls J at col 5 (base column), so J's piece is cut from the col-4 call. The art is the
    same at every call (the calls of one run are column-disjoint and read the same table entries). The choice only sets
    the position, and it matches the trace.

## Results and limits

- Tests: `python -m pytest tests/test_gfx_cut_front.py -q --no-header -p no:cacheprovider` gives 13 passed (the
  real-install test runs here; it skips without the install). Synthetic tests cover the crop, conversion, header, blit,
  validation rule, read-back, and an end-to-end write on a synthetic install (`tests/test_gfx_por_region.py` helper).
- The validation shares the PoR reference with the cut: a diff that is not in the dropped row would show a mapping
  or conversion error, and none appears. But the agreement is partly by construction (the piece is cut from the same
  pixels). It tests the placement chain and the cut, not FRUA art.
- Not done: no engine change, no emulator run, no commit, no Mac comparison, and no FRUA art compared with the PoR art.
- `playable: false`. Nothing here binds a wall slot.
