# G-ART A0: one PoR wall slot, FRUA pieces assembled into views, pixel diff

**Status: STATIC PROOF, 2026-11-27. Records no port result. `playable: false`, `binds_wall_slot: false`, `tier_c: not-run`.**
Tool: `tools/gfx_a0_slot_proof.py`. Tests: `tests/test_gfx_a0_slot_proof.py` (19 pass: 16 synthetic, 3 real-install).
Outputs: `data/work/gfx-a0/` (git-ignored). Plan: [gfx-port-plan.md](gfx-port-plan.md), G-ART in
[por-conversion-plan.md](por-conversion-plan.md). Cutters: [gfx-cut-front.md](gfx-cut-front.md), [gfx-cut-side.md](gfx-cut-side.md),
assembly: [gfx-view-assemble.md](gfx-view-assemble.md).

Labels: **MEAS** measured by this run on the retail install (read only). **ASSUME** an assumption, named where used.
**UNKNOWN** not established.

## 0. Summary

- **Slot 14** (WALLDEF2.DAX block 1 record 0, set 3, slice 3, bank 8X8D2.DAX block 1, 70 tiles) was cut into FRUA
  pieces: facet-0 idx 1..10 from the ten PoR runs (front cutter) and idx 37, 38 from the H/I runs (side cutter).
- **MEAS:** assembled from those pieces, at every walk position of each run, the FRUA views equal the PoR walk
  render **pixel for pixel in all 7 views** (0 differing pixels of 88x88 each). Includes the full corridor.
- **MEAS, but this is a consistency check, not an art check:** the PoR reference is the same walk and paint rule the cut
  came from, so it proves the cut, crop and placement chain is lossless for this slot. It does not prove that FRUA draws
  these pieces, or that the colours are PoR's (see section 4).
- **MEAS:** the one-cell shift negative control gives 800 differing pixels (section 3), so the zero is not blindness.
- **MEAS:** 12 of 47 FRUA piece indices have a PoR source for this slot; **35 have none** (section 5). The gap is the
  design, not a failed cut: the cutters write facet 0 and the H/I pair only.
- **Mismatch found, not resolved:** the two cutters file a slot under different facets (front: facet 0 for every slot;
  side: facet = slice, A1). For slot 14 the H/I art is in both facet 0 (idx 9, 10) and facet 3 (idx 37, 38). Both copies
  are identical in pixels (V4 and V4b both 0). A1 needs one answer before A1 (the 15-slot library).

## 1. Method

### 1.1 Slot and set (MEAS)

- `data/work/por-survey/render-synth-a-GEO2_20.md` (the survey of GEO2.DAX block 20, area 2): set 1 = WALLDEF block 2,
  set 2 = block 4, set 3 = block 1 (bank 1). The start-street block. Slot 14 is in set 3, so the cut uses WALLDEF2.DAX
  block 1 record 0 (one record in the block, "single-record" naming, `record_sha256` `ac8a8808...`).
- **Slot choice (MEAS).** Edge references of GEO2.DAX block 20 (`por_view_geo_correlate.load_geo_block`, 1000 edges):
  slot 14 with flag 0 occurs on 240 edges, the most of any slot. Its door-flag-1 neighbours are slot 5 (17 edges, flag 1),
  slot 10 (13) and slot 13 (40, flag 1). Slot 13 is slice 2 and the side cutter refuses it. The meaning of flag 0 versus 1
  is **UNKNOWN** here; I did not check door/passability.

### 1.2 The references (MEAS, with the caveat)

- **PoR reference** = `gfx_por_region.paint(cell_draws(calls, tables, keep=runs))`: the walk's calls for the uniform
  slot-14 scene, restricted to the runs of the view, painted with the renderer's rule (H1 to H3). This is a render of
  PoR's walk, **not a capture**. No capture of a uniform slot-14 scene exists in the surveys that I found (UNKNOWN for
  the full survey list; I checked the survey summary only).
- The renderer is validated on real captures of the same block: `render-synth-a-GEO2_20.md` reports **132 of 132 views exact**,
  1,022,208 of 1,022,208 pixels, with the same set triple as this cut. Those captures are mixed scenes, so this validates
  the renderer's art and walk on this block, not slot 14 alone (**ASSUME** that carries over to a uniform slot-14 scene).

### 1.3 The FRUA pieces (MEAS of the cut, ASSUME of the facet)

- **Front (idx 1..10, facet 0):** `gfx_cut_front.cut_slot`. Set-5 sizes (P2 table), top cell row dropped for idx 1..8.
- **Side (idx 37, 38):** `gfx_cut_side.cut_slot`, which writes H and I under facet = slice 3 (A1, ASSUME).
- Each piece is placed at **every walk call of its run**, in walk order, at pane position `(8*col, 8*(row + cut_top))`
  (the cut's region origin is the walk call, `gfx_cut_front.cut_spec`). The FRUA trace does the same: one piece blitted
  at several positions (`docs/gfx-frua-piece-geometry.md`, idx 1 at six positions). Calls per run: J 6, A 8, B 3, C 3,
  D 6, E 3, F 3, G 4, H 2, I 2, all on the run's `ROW_BASE` (checked, the tool refuses otherwise).
- **Earlier bug, fixed:** the first version placed each piece once. That made the sub-views miss the other calls of the run
  (256 to 1,792 differing pixels across V2, V3, V5, V6) while the full corridor hid them behind later runs. The fix is the per-call blit above. Recorded
  because the same mistake would hide in a FRUA engine run.

### 1.4 The views (geometries)

The walk of a uniform scene calls each run at several positions, so a "view" here is the walk restricted to a run set.
A real geometry calls only some runs; these are the runs that the FRUA facets need, not a claim about one real corridor.

| view | runs (idx) | what it stands for |
|---|---|---|
| V1-corridor | all ten (1..10) | straight corridor, all walls the slot |
| V2-front-depth3 | D (5) | front wall at depth k=3, the only front-facing run at depth 1..4 (MEAS: B, C are side runs at k=1, 2; E is a side run at k=4) |
| V3-front-ladder | J, A, D, G (1, 2, 5, 8) | front-facing runs at every depth (k=-1, 0, 3, 6) |
| V4-side-HI-front-cut | H, I (9, 10) | nearest side pair, from the front cut |
| V4b-side-HI-side-cut | H, I (37, 38) | the same pair from the side cut (facet 3 under A1) |
| V5-side-BC | B, C (3, 4) | side pair, depths 1, 2 |
| V6-side-EF | E, F (6, 7) | side pair, depths 4, 5 |

## 2. Diff table (MEAS)

All counts are over the 88x88 pane. "Missing" = PoR draws, FRUA is transparent; "extra" = FRUA draws, PoR does not;
"colour" = both opaque and different index. The FRUA pieces use the EGA stand-in palette on both sides (section 4), so a
colour mismatch would be a real index mismatch.

| view | FRUA source | FRUA idx | walk calls | blits | PoR opaque px | FRUA opaque px | diff px | missing | extra | colour | in dropped rows |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| V1-corridor | front | 1..10 | 40 | 40 | 5440 | 5440 | **0** | 0 | 0 | 0 | 0 |
| V2-front-depth3 | front | 5 | 6 | 6 | 2112 | 2112 | **0** | 0 | 0 | 0 | 0 |
| V3-front-ladder | front | 1, 2, 5, 8 | 24 | 24 | 4928 | 4928 | **0** | 0 | 0 | 0 | 0 |
| V4-side-HI-front-cut | front | 9, 10 | 4 | 4 | 2304 | 2304 | **0** | 0 | 0 | 0 | 0 |
| V4b-side-HI-side-cut | side | 37, 38 | 4 | 4 | 2304 | 2304 | **0** | 0 | 0 | 0 | 0 |
| V5-side-BC | front | 3, 4 | 6 | 6 | 512 | 512 | **0** | 0 | 0 | 0 | 0 |
| V6-side-EF | front | 6, 7 | 6 | 6 | 1792 | 1792 | **0** | 0 | 0 | 0 | 0 |

Per-piece cutter self-check (`gfx_cut_front` validation, one piece per scene, MEAS): all ten pieces 0 differing pixels.
The top cell row that the cut drops is **empty** in every run of this slot (`dropped_row_drawn_in_ref` = 0 for idx 1..8),
so dropping it loses nothing here. That is a fact about this slot, not about the cut in general (the earlier census in
`gfx-cut-front.md` found the dropped row drawn in some blocks, e.g. area 1 block 5).

Side cut for H/I (`gfx_cut_side` validation, MEAS): isolated and uniform-scene comparison, 1,408 of 1,408 pixels same, for
both H (idx 37, anchor 8012,8012) and I (idx 38, anchor 8048,8012).

### 2.1 Negative control (MEAS)

Shifting every walk call by one cell to the right (8 px) gives **800** differing pixels (missing 384, extra 192, colour 224)
for the same pieces. This is run in `test_real_negative_control_one_cell_shift_is_visible` on every test run.

### 2.2 Images (MEAS)

Side-by-side PNGs, PoR | FRUA | diff, 3x scale, absolute paths:

- `C:\Modding\OpenUA\data\work\gfx-a0\V1-corridor.png`
- `C:\Modding\OpenUA\data\work\gfx-a0\V2-front-depth3.png`
- `C:\Modding\OpenUA\data\work\gfx-a0\V3-front-ladder.png`
- `C:\Modding\OpenUA\data\work\gfx-a0\V4-side-HI-front-cut.png`
- `C:\Modding\OpenUA\data\work\gfx-a0\V4b-side-HI-side-cut.png`
- `C:\Modding\OpenUA\data\work\gfx-a0\V5-side-BC.png`
- `C:\Modding\OpenUA\data\work\gfx-a0\V6-side-EF.png`

Diff colours: grey = match, black = both undrawn, yellow = colour mismatch, red = missing in FRUA, blue = extra in FRUA.
The V1 diff panel is grey and black only. The grey walls and cyan edges are the EGA stand-in colours (section 4), not PoR.

## 3. What the zero does and does not show (MEAS and ASSUME)

- Shows: for slot 14 in this block, the cut crop and the per-call placement reproduce the walk render exactly, for every
  run and for the whole corridor; the H/I pair cut under facet 0 and under facet 3 agree.
- Does not show: that FRUA's engine draws these pieces at these positions (the placement is the trace-derived model in
  `gfx-view-assemble.md`; the engine is not run); that the blit order is the engine's (ASSUME: walk order, the trace order
  was not checked call by call); that the tile-to-bank mapping for every tile is right (H2 is "partly verified" in the
  survey). The renderer's 132/132 is the only evidence for the H2 mapping, and it is on mixed scenes.

## 4. Palette (ASSUME, the largest open item for "PoR's own graphics")

- The indices are PoR's (from the WALLDEF/8X8D tiles), but the colours in the PNGs and in the FRUA pieces are the
  **EGA standard table** (`por_pic_decode.EGA_STANDARD_PALETTE`, 32+v band base). That is a stand-in, not PoR's palette.
  `gfx-palette-model.md` T2 says walls are SUPPORTED on the EGA reading, and T1 (palette order) is INCONCLUSIVE, so PoR's
  real RGB is **UNKNOWN**.
- So "matches PoR" here means **index-for-index**. The colour of a PoR wall in the module is not yet established.

## 5. Piece coverage (MEAS of the cutters, ASSUME of the facet labels)

Facet and depth labels come from the geometry doc's near rule `idx = base_f + k`, base (2, 12, 21, 30, 39), k = -1..8
(`docs/gfx-frua-piece-geometry.md` finding 3). Wrap indices 20, 29 and 38 belong to two facets. Far pieces of facets 2-4 reuse
idx 2..10 (geometry doc table, ASSUME the same art).

| facet | idx | sourced for slot 14 | PoR source | no-source idx | reason (for each idx without a source) |
|---|---|---|---|---|---|
| 0 | 1..10 | **10 of 10** | front cut, runs J, A, B, C, D, E, F, G, H, I (idx 1..8 top row dropped, empty for this slot) | none | - |
| 1 | 11..20 | 0 of 10 | none | 11..20 | facet 1 is slice 1 under A1; this slot is slice 3. The front cutter makes facet 0 only. For 19 and 20 the H/I art exists (cut as idx 37, 38) but A1 files it under facet 3 |
| 2 | 21..29 | 0 of 9 | none (far copies 2..10 are sourced by facet 0) | 21..29 | facet 2 is slice 2; the side cutter refuses slice 2. No facet-2 front piece; some set-5 sizes are not whole 8-px cells (idx 22 is 8x15) |
| 3 | 30..38 | 2 of 9 | side cut, H, I (idx 37, 38 = k=7, 8) | 30..36 | the front cutter makes no facet-3 piece; set-5 sizes include non-multiples of 8 (idx 30 is 8x6, idx 33 is 24x17), so the facet-0 crop rule does not apply |
| 4 | 39..47 | 0 of 9 | none | 39..47 | facet 4 is slice 4; this slot is slice 3. The front cutter makes facet 0 only |

**Sourced 12 of 47; no source 35 of 47.** Per-idx rows with the labels and reasons: `data/work/gfx-a0/a0_coverage_table.md`.

Sizes: all cut pieces use the **set-5** sizes of P2. Which FRUA set slot 14 would go to is **UNKNOWN**, and P2 says facet-0
sizes differ in set 6 (idx 5: 24x26; idx 8: 56x58). This proof does not test that difference.

## 6. The facet conflict (open, found here)

- Front cutter (`gfx_cut_front`): a slot's runs are facet 0 (idx 1..10), whatever the slot.
- Side cutter (`gfx_cut_side`): a slot's H/I run is facet = slice (A1). Slot 14 gives facet 3.
- Both are "cut from the same slot", so for slot 14 the H/I art is in two facets. The design in `gfx-port-plan.md` gives each
  slot its own facet (one nibble per slot). The two cutters cannot both be right. Which facet a slot's pieces belong to is
  **UNKNOWN** (claim 47 is still open, `gfx-piece-partition.md`). This must be settled before the A1 library is built.

## 7. Blockers and the smallest next step

1. **Blocker for A1 (facet rule):** decide whether a slot's pieces go to one facet (the port-plan design) or to facet = slice
   (A1). Smallest next step: one question, answered from the engine's read of the set (FRUA `boot.c` nibble/facet code),
   checked with the H/I pieces of slot 14 placed in facet 0 only and in facet 3 only.
2. **Blocker for "PoR colours":** PoR's real palette is not read (`gfx-palette-model.md` T1 INCONCLUSIVE). Smallest next step:
   a palette read from the WALLDEF/PIC data that the EGA stand-in can be checked against.
3. **Not a blocker, but needed for A1:** cut the other facets' pieces (sizes differ per facet, section 5) for the slot's facet.
4. **Not run:** the FRUA engine (no emulator, per the rules of this task). Nothing here is an engine result.

## 8. Tests and run

- `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_a0_slot_proof.py -q --no-header -p no:cacheprovider`: **19 passed** (16 synthetic: facet table, classify, diff counts, blit placement, drop, refusals, coverage, PNG; 3 real-install: the slot-14 structure and corridor-zero guard, the negative control, and the PNG outputs under `tmp_path/data`).
- Run: `python tools/gfx_a0_slot_proof.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/gfx-a0` (exit 0; refuses an --out outside a `data` folder, inside the install, or non-empty).
- Read only on the install. No emulator. No commit. No change to `docs/por-notes-index.md`, the evidence file or the plan. No PoR codeword touched.
