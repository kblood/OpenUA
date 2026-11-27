# PoR side-wall cutter: piece mapping and prototype (task C3)

**Status: PROTOTYPE, 2026-11-24. Records no port result. `playable: false`, `binds_wall_slot: false`, `tier_c: not-run`.**
Tool: `tools/gfx_cut_side.py`. Tests: `tests/test_gfx_cut_side.py`. Output: `data/work/gfx-cut-side/` (git-ignored).
Plan: [gfx-port-plan.md](gfx-port-plan.md). Piece table: [gfx-frua-piece-geometry.md](gfx-frua-piece-geometry.md).
Renderer and paint rule: [gfx-por-region.md](gfx-por-region.md). Placement: [gfx-view-assemble.md](gfx-view-assemble.md).
Writer: `tools/gfx_glib_writer.py`. Reader: `tools/wall_extract.py`.

Labels: **[SRC]** read from source (file:line). **[DOC]** from an OpenUA doc, not re-checked. **[MEAS]** measured
on the retail install or the FRUA library in this task. **[ASSUME]** an assumption, flagged where it is used.

## 1. Step 1: mapping (written before any cut)

### 1.1 The eight pieces

The task list is the eight FRUA pieces that the piece-geometry table (section 4) marks "exact: cut whole region". Each is
16 px wide and 88 px tall (11 cells), the same size as PoR's H and I runs. Facet 2 is not in the list: its near side pieces
are 16x67 at most (idx 28, 29), so they have no exact PoR region [DOC geometry section 4].

| idx | FRUA facet, depth (geometry doc label) | PoR slice (ASSUMED, see 1.3) | PoR run | PoR rect in the 88x88 view (x, y, w, h) | FRUA size, sets 1-8 | Source | Status |
|---:|---|---:|---|---|---|---|---|
| 9 | f0, k=7 | 0 | H "near left" | (0, 0, 16, 88) | 16x88 in all sets 1-8 [MEAS] | geometry doc finding 6, 8 | side assignment ASSUMED |
| 10 | f0, k=8 | 0 | I "near right" | (72, 0, 16, 88) | 16x88 in all sets 1-8 [MEAS] | geometry doc finding 6, 8 | side assignment ASSUMED |
| 19 | f1, k=7 | 1 | H | (0, 0, 16, 88) | 16x88 in sets 1,2,6,7,9; 16x24 (set 3), 16x19 (4), 16x78 (5), 16x43 (8) [MEAS] | geometry doc section 4 | slice and side ASSUMED |
| 20 | f1, k=8 (also the f2 k=-1 wrap) | 1 | I | (72, 0, 16, 88) | as idx 19 [MEAS] | geometry doc section 4 | slice and side ASSUMED |
| 37 | f3, k=7 | 3 | H | (0, 0, 16, 88) | 16x88 in sets 4, 9; 16x52-68 elsewhere in 1-8 [MEAS] | geometry doc section 4 | slice and side ASSUMED |
| 38 | f3, k=8 (also the f4 k=-1 wrap) | 3 | I | (72, 0, 16, 88) | as idx 37 [MEAS] | geometry doc section 4 | slice and side ASSUMED |
| 46 | f4, k=7 | 4 | H | (0, 0, 16, 88) | 16x88 in sets 3, 8; set 9 is an 8x1 stub [MEAS] | geometry doc section 4 | slice and side ASSUMED |
| 47 | f4, k=8 | 4 | I | (72, 0, 16, 88) | as idx 46 [MEAS] | geometry doc section 4 | slice and side ASSUMED |

The rectangles come from the renderer's own run table, which is the same source the PoR region tool uses:
`tools/por_view_predict.py:161-165` (COL_COUNT, ROW_COUNT, COLUMN_BASE, ROW_BASE). H has COLUMN_BASE 0, ROW_BASE 0,
2 columns, 11 rows; I has COLUMN_BASE 9, 2 columns, 11 rows [SRC]. Pixel rect = cell * 8, so H = x 0..16 and I = x 72..88.
Claim 33 (COL_BASE and ROW_BASE values) and claim 34 (run classes; H/I = 16x88) in
[gfx-greybox-wall-claims.md](gfx-greybox-wall-claims.md) support the table; they were not re-checked here [DOC].

The 8 rows are a size match, not a proof. Nothing in the repo establishes which PoR run a FRUA piece is. The only identity
used is "same size, same side" (see 1.3).

### 1.2 Left and right, and the mirror relation (task question)

The pair is 9/10 for facet 0 and 19/20, 37/38, 46/47 for the other facets. The geometry doc (finding 9) says 6/7 and 9/10
are horizontal mirrors in sets 4, 5, 6 and 8 only. I re-checked this on the FRUA library
(`data/work/por-openua-areatest-20261117a/8X8DB.ctl`, `data/work/gfx-cut-side/scratch/mirror_frua.py`) [MEAS]:

| pair | sets where the pair is an exact mirror (a[r][c] == b[r][w-1-c]) | note |
|---|---|---|
| 6/7 | 4, 5, 6, 8, 9 | set 9 is the degenerate 8x1 stub set; mirror there is trivial |
| 9/10 | 4, 5, 6, 8, 9 | as above |
| 19/20 | 1, 4, 5, 6, 8 | NOT in the geometry doc; set 9 is not a mirror |
| 37/38 | 4 | None = the two sizes differ (sets 1, 5, 6) |
| 46/47 | 2, 8, 9 | None = sizes differ (set 6); set 9 is the 8x1 stub |

What this implies for the cutter:

- **Cut both sides from PoR, do not mirror, unless PoR's own pair is an exact mirror.** The PoR source has an H run and an I
  run, so each FRUA side piece can be cut from its own PoR run. Mirroring one run to make the other is only exact if
  PoR I == flip(PoR H) on the same scene. That is a measurement and it is in Step 2 (section 3).
- FRUA's own left/right mirror relation is set-specific (above). It is therefore not a fact the cutter can rely on, and
  it is not used to make pieces.
- The FRUA mirror pattern does not tell which of 9/10 is the left wall. Index order (9 = left, 10 = right) is the
  ASSUMPTION used here. Both idx have depth labels k=7 and k=8 in the geometry doc, which conflicts with them being
  one depth band's left and right sides. The depth reading of 9 and 10 is therefore NOT trusted. [ASSUME, flagged]

### 1.3 Assumptions (all flagged in the output)

- **A1 facet = slice.** FRUA facet f is taken to be PoR slice f (slice = (slot-1) % 5, `gfx_por_region.slot_of`).
  Claim 47 (test P-3) is INCONCLUSIVE in [gfx-piece-partition.md](gfx-piece-partition.md) item 3b: the slice's
  meaning is not established. Slot arithmetic itself is CONFIRMED as a fit (item 3a). So A1 is the only basis for
  the facet column.
- **A2 side.** idx 9 / 19 / 37 / 46 = H (left); idx 10 / 20 / 38 / 47 = I (right). Index order only.
- **A3 PoR picture is the walk's uniform scene.** `gfx_por_region.render_slice` renders a run on the uniform scene
  (every wall is the slot). The H and I pieces are not claimed to be the pictures a real GEO map produces.
- **A4 palette.** PoR index i (0..15) -> FRUA CLUT 32+i, with item 0 holding the EGA standard colours (first_col 32).
  The EGA table is the renderer's stand-in (`por_pic_decode.EGA_STANDARD_PALETTE`), not a measured PoR palette.
  [gfx-palette-model.md] describes the same stand-in; PoR's real RGB is not measured here.
- **A5 placement anchor.** A side piece at pane (x, y) is blitted with jt114 arguments (top, left) such that
  `jt1135(top) = 24 + x` and `jt1135(left) = 24 + y`. jt1135 doubles (scale 2): top = 8000 + (24 + x) / 2. For x = 0,
  top = 8012 (the same constant the engine uses for its first-person pane, `boot.c:15476`, `jt199(8012, 8016, ...)`).
  For x = 72, top = 8048. left = 8012 for y = 0. The offset 24 is the pane hole (`boot.c:15520`), and screen = pane + 24.
  The walk's real anchor for these idx is NOT known (none of them is in the 25-slot frame), so A5 is a placement
  convention, not a claim about the engine's walk.
- **A6 header bearings are 0.** The geometry dump gives yb = xb = 0 for every 88-high piece in the table (for example
  idx 9, 10 in all sets 1-8) [MEAS]. A cut piece is 88 high, so bearing 0 is the table's value for this size; placement is
  carried by the anchor in A5.
- **A7 partial sets.** `gfx_glib_writer.build_set` writes items in list order, so idx N is the Nth item. A cut set for one
  facet therefore holds the cut pieces at their idx and EMPTY placeholders (height 0, width 8) at all other idx. A
  placeholder draws nothing, but a set with them is NOT a complete FRUA set. It must not be installed as a per-id
  override. [ASSUME the engine tolerates a height-0 item, untested.]
- **A8 output id.** The per-id file name needs a wall id 1..16 (`gfx_glib_writer.per_id_names`). No repo document maps a
  PoR slot to a FRUA wall id, so the output uses a fixed placeholder id, and the file name claims nothing.

### 1.4 What could not be established (do not guess)

1. Which PoR run (H or I) is the FRUA left wall, and whether PoR's left and right are the same as FRUA's (A2).
2. Whether PoR slice f and FRUA facet f are the same wall (A1). Claim 47 is open.
3. The real PoR palette (A4).
4. Whether the H and I runs paint only inside their base rectangles on the walk's real scenes (section 3 measures the
   uniform scene; the walk shifts runs, `docs/gfx-por-region.md` "Limits").
5. The engine's real blit anchors for these idx (A5), and whether a height-0 placeholder item is safe (A7).
6. Facet 2 has no exact side piece in the table, so no slot's facet-2 side wall is cut.

## 2. Step 2: the cutter (method)

`tools/gfx_cut_side.py`, for one PoR wall slot `(area, block, record, slot)`:

1. `gfx_por_region.render_slice` renders run H (index 7) and run I (index 8) in isolation, on the uniform scene.
2. `crop` cuts each run to its rectangle (H = x 0..16, I = x 72..88, y 0..88). The paint rule is the one in
   `gfx_por_region.paint` (gfx-por-region.md): an opaque index `i` becomes byte `32 + i` (A4); a pixel that is `None`
   (nothing drawn) or `13` (the key, which in an isolated layer means nothing opaque under it) becomes `255`.
   Key pixels that sit over opaque pixels of the same run never reach the cut, because `paint` already kept the opaque
   value. Over the composed view, a key pixel keeps whatever another run drew under it. The cutter does not model that.
3. Header: `height 88, width 16, y_bearing 0, x_bearing 0` (A6). Placement is the blit anchor (A5):
   `(top, left) = (8012, 8012)` for H and `(8048, 8012)` for I.
4. `build_spec` writes the 47-item set (idx 1..47). The cut pieces are at their idx; all others are empty placeholders
   (A7). Palette: the 16 EGA colours at `first_col 32`, padded by the writer to 37 entries.
5. `gfx_glib_writer.main(["--spec", ..., "--per-id-dir", OUT/per_id])` writes the file (`8x8d1001.ctl`, the A8 placeholder
   id). `read_back` then reads each piece with `wall_extract.piece` and compares it with the cut bytes.
6. `validate`: the cut pieces are placed with `gfx_view_assemble.assemble_view`, then compared in RGB with (a) the
   isolated run they came from, and (b) the uniform-scene frame over the same rectangle. Both sides are mapped to RGB
   through the EGA table, so the comparison does not depend on the index mapping.

CLI: `python tools/gfx_cut_side.py --install DIR --area N --block B --record R --slot S --out DIR`. OUT must be a new or
empty folder under a folder named `data`, outside the install. Slice 2 (slot 3, 8, 13) is refused before anything is
written, because it has no exact side piece (1.1). Output per slot: `spec.json`, `per_id/8x8d1001.ctl`, `cut.json`.

## 3. Step 3: validation and results

### 3.1 Real slots (retail install, read only)

Blocks are the set-to-block map of the PoR surveys (`data/work/por-survey/render-synth-*.md`). Every row below is
a `cut.json` in `data/work/gfx-cut-side/`. `read back` = `wall_extract` read of the written file matched the cut.

| slot | area, block | set, slice (A1 facet) | idx (run) | read back | isolated vs cut (px diff) | uniform scene vs cut (px diff) | scene opaque outside side rects |
|---|---|---|---|---|---|---|---:|
| 1 | 1, 1 | 1, 0 | 9 (H), 10 (I) | ok | 0, 0 | 0, 0 | 2768 |
| 2 | 6, 2 | 1, 1 | 19 (H), 20 (I) | ok | 0, 0 | 0, 0 | 3136 |
| 4 | 7, 7 | 1, 3 | 37 (H), 38 (I) | ok | 0, 0 | **199, 210** (all "PoR opaque, piece transparent") | 2666 |
| 5 | 8, 9 | 1, 4 | 46 (H), 47 (I) | ok | 0, 0 | 0, 0 | 3136 |
| 1 | 3, 1 | 1, 0 | 9, 10 | ok | 0, 0 | 0, 0 | (rendered identically to area 1, see 3.3) |

Slot 3 (slice 2): refused, nothing written (test `test_slice_two_write_refused_before_anything_is_written`).

The isolated comparison is 0 for all ten pieces. It tests crop, index mapping, header and placement together, and all
of them are exact. The scene comparison is the real test: it shows where the run is not the whole wall.

### 3.2 What differs: other runs paint inside the side rectangle

Slot 4 (area 7, slice 3) is the only real slot with a scene difference. Both pieces differ from the uniform scene only
by pixels that the scene draws opaque and the piece leaves transparent. There are no colour differences. The owner
of each differing cell was found by matching each run's 8x8 cell to the scene cell:

| side | cells (row, col) | owner run in the uniform scene |
|---|---|---|
| H (idx 37) | (6,0), (7,0), (8,0) | G (near front), with D also matching (6,0) |
| H (idx 37) | (5,0); (3,0); (3,1) | no single run; a mix of runs (paint composition) |
| I (idx 38) | (6,10), (7,10), (8,10) | G, with D also matching (6,10) |
| I (idx 38) | (1,10); (2,9); (3,9); (3,10); (5,10) | no single run |

So the walk shifts run G into column 0 (or column 10 for I) for this slot. The side piece as an isolated H or I run is
then not the whole side wall. A faithful side wall would need the runs composed (H over G over D), and the cutter
does not do that. This is the main limit of the approach.

Across the six areas I could reach (areas 1, 3, 4, 6, 7, 8; 15 slots each, 90 slot combinations; scratch script
`data/work/gfx-cut-side/scratch/survey_sides.py`), the H/I rectangles have scene overpaint in **40 of 90** combinations.
Area 7 has it in 11, areas 1, 3, 4 in 6 each, area 8 in 9, area 6 in 2. In the rest the isolated run is the whole side
wall in the uniform scene. Cutting a side per run is therefore exact only for those slots, and the cutter writes the
cut anyway. **Each cut.json's `validation` block must be read before a piece is used.**

### 3.3 Mirror, measured (task question, section 1.2)

H == flip(I) on the uniform scene, counted per pixel over the 16 columns (`survey_sides.py`):

- Exact mirror (0 differing pixels) in **9 of 90** combinations: areas 1, 3 and 4 slots 1 and 4 (slices 0 and 3), area 7
  slots 10 and 11, area 8 slot 11.
- Otherwise the counts are 1 to 1,140 differing pixels (1 at area 1 slot 3). Area 6 has none under 354.

Decision: **cut both sides from their own PoR runs; do not mirror.** Mirroring one side is exact in only the 9
combinations above. FRUA's own pair mirror (1.2) is set-specific, so it is not used either.

Area 1 and area 3 (block 1) give pixel-identical frames for all 15 slots and all 10 runs (checked: 0 differing pixels in
150 frame pairs). Their WALLDEF record bytes are the same (`record_sha256` equal), and the bank files differ only in
name (`8X8D1.DAX`, `8X8D3.DAX`), so the two areas draw the same walls. This is an observation of the retail data, not a
renderer bug (the areas 6, 7 and 8 renders do differ from area 1).

### 3.4 Tests

`python -m pytest tests/test_gfx_cut_side.py -q --no-header -p no:cacheprovider`: **16 passed, 0 skipped** (the real-install
test runs here, because the install is present). Synthetic tests: exact crop, index mapping and transparency, header and
encoded bytes, anchors through `jt1135`, the 47-item spec and writer round trip, the assembled pane positions, and the
refusals (out not under `data`, out not empty, slice 2).

### 3.5 Placement check, what it shows and does not

- Piece to pane: `gfx_view_assemble.place` with the documented anchors puts the cut pixels at the same pane positions as the
  PoR run (isolated diff 0 for all 8 pieces tested). That closes the crop and bearing arithmetic under convention A5.
- It does not show that the engine's walk uses these anchors (A5), that facet = slice (A1), or that idx 9 is the left
  wall (A2). Those are the open items below.

## 4. Not established (do not guess)

1. **A1 facet = slice.** Used to choose the slice for each idx. Claim 47 / test P-3 is open (`gfx-piece-partition.md` 3b).
2. **A2 side.** 9 = H (left) and 10 = I (right) by index order. The depth labels k=7 and k=8 in the geometry doc are in conflict
   with a left/right pair and are not used.
3. **Overpaint (3.2).** The cut of one run is not the wall for 40 of 90 slot combinations in the six areas. The
   composed wall, and which runs the engine composes, is not established.
4. **The palette (A4).** PoR's real RGB is not measured; the EGA table is the renderer's stand-in.
5. **The engine's anchors (A5) and whether a height-0 placeholder item is safe (A7).** Neither is tested in the engine.
   **Do not install a cut set as a per-id override.** It has 39 empty placeholder items.
6. **The output wall id (A8).** `8x8d1001.ctl` is a file-name placeholder. No document maps a PoR slot to a FRUA wall id.
7. **Facet 2** (idx 21..29 range) has no exact side piece in the table, so no slot's facet-2 side wall is cut.

## 5. Outputs

`data/work/gfx-cut-side/` (git-ignored): `a1-b1-r0-s1/`, `a3-b1-r0-s1/`, `a6-b2-r0-s2/`, `a7-b7-r0-s4/`, `a8-b9-r0-s5/`
(each with `spec.json`, `per_id/8x8d1001.ctl`, `cut.json`), and `scratch/` (probe and survey scripts: `mirror_frua.py`,
`probe.py`, `overpaint.py`, `survey_sides.py`). The slice-2 refusal wrote nothing (3.1). No retail file is written, no
emulator is run, and nothing is committed.
