# PoR isolated wall-slice renders (task C1)

**Status: RENDER AID, 2026-11-24. Records no piece cut and no art. `playable: false`, `binds_wall_slot: false`.**
Tool: `tools/gfx_por_region.py`. Tests: `tests/test_gfx_por_region.py` (70 pass; the real-install test runs here and
skips when the install or the captured survey is absent). Verification script and outputs: `data/work/gfx-por-region/`
(git-ignored). Plan: [gfx-port-plan.md](gfx-port-plan.md). Piece geometry: [gfx-frua-piece-geometry.md](gfx-frua-piece-geometry.md).
Renderer: [por-m2-first-view-analysis.md](por-m2-first-view-analysis.md), `tools/por_render_view.py`.

## What it does

`render_slice(install, area, walldef_block, record, set_slot, slice_no, depth_run, *, geo, x, y, facing, ...)`
returns the 88x88 frame of ONE wall slot-slice at ONE run. Values: `None` (nothing drawn), `0..15` (opaque EGA index),
`13` (the transparent key, 0xD, on a cell where this slice painted no opaque pixel).

- **Slot.** Slot = `5*(set_slot-1) + slice_no + 1`, the rule of `por_view_predict.draw_3d_8x8_titles`
  (`wallset = (slot-1)//5`, `slice = (slot-1)%5`).
- **Run.** `depth_run` 0..9 is walk piece A..J (`por_view_predict.PIECE_NAME`). Depth band: A-C far, D-F mid,
  G-I near, J far cap.
- **Scene.** The default scene is UNIFORM: every wall of every cell is the slot. The walk then calls every run with that
  slot. `geo=` takes a real or synthetic GEO map instead.
- **Isolation.** The walk and placement are unchanged. The slice keeps only the draws whose (slot, run) match, painted over
  an empty background.

CLI: `python tools/gfx_por_region.py --install DIR --area N --block B --record R --slot S --out DIR`. `S` is a GEO wall slot
1..15. Writes `run_A.png` .. `run_J.png` (x4 scale; EGA colours from `por_pic_decode.EGA_STANDARD_PALETTE`; key magenta;
undrawn grey) and `runs.json`. `DIR` must be new or empty, under a folder named `data`, and outside the install.

## What is reused, and the adapters

Reused, not copied: `por_view_predict` (`_Ctx` and the `draw_far`/`draw_mid`/`draw_near` walk, `draw_3d_8x8_titles`,
`IDX_OFFSET`, `COLUMN_BASE` (line 164), `ROW_BASE` (line 165), `ROW_COUNT`/`COL_COUNT` (lines 161-162), `relocate`,
`_read_dax_block`, `pp.load_8x8d`); `por_render_view` (`load_inputs`, `id_tiles` for H2 bank routing, `learn_background`
for H4, `KEY`, `encode_png`); `por_pic_decode` (EGA palette).

Adapters written here (the smallest that fit):

1. **Call recorder.** A subclass of `pp._Ctx` whose `piece()` records each call (piece, slot, row, col) instead of drawing it.
   `scene_calls` runs the walk on it. A recorded scene, placed through `draw_3d_8x8_titles`, reproduces `predict_ids` exactly
   (tested on 4 facings, 2 off-map modes, 5 positions).
2. **Sparse GEO.** `minimal_geo` records the cells the walk reads and returns only those. The walk reads no other cell, so the
   calls are identical (tested).
3. **Draw filter and paint.** `cell_draws(..., keep=)` places only the calls the filter keeps, one scratch grid per call.
   `paint` applies the renderer's pixel rules: an opaque pixel replaces, a key pixel keeps what is under it (H3). The one
   change: with no background, a key pixel with nothing under it is `13` (the slice's transparent key), not "background".
4. **Layer composition.** `compose` applies the layers over the learned background. Layers are ordered per cell by the last
   call that painted the cell in each layer. This ordering is required (see verification 2).

Nothing was left unadapted. Multi-record WALLDEF blocks (the census has 42 records in 38 blocks, so some blocks hold
more than one) use the spill-hypothesis bank naming
(`block*10 + record + 1`) from `plan_wallsets`, and `info.naming` says so.

## Verification (the two checks the task asked for)

Run by `data/work/gfx-por-region/verify.py`, all 820 captured views (10 surveys, the configurations of
`data/work/por-survey/render-synth-*.md`; area 5 uses spill):

| check | what is compared | pixel diffs | views not exact |
|---|---|---:|---:|
| 1 | minimal synthetic scene through `scene_frame` vs `por_render_view.render_view_detail` (the tool's own frame) | **0** | 0 / 820 |
| 1b | the tool's frame vs the captured view (`raw`), for reference | 0 | 0 / 820 |
| 2 | isolated layers composed over the learned background vs the tool's frame | **0** (0 cells differ) | 0 / 820 |

Check 1 uses the sparse map (on average 14 cells of 256 per view). Check 2 uses the same sparse map's layers.

Negative controls (`data/work/gfx-por-region/controls.py`, `controls2.py`), so that the zeros above mean something:

- Dropping one layer from the composition changes the frame in 5 of the first 40 views of GEO2 9.
- Composing the layers in plain insertion order (ignoring the per-cell order) differs from the tool on **94 of 134** views of
  GEO2 9. So the per-cell ordering rule is needed.

Tests: 70 pass in `tests/test_gfx_por_region.py` (synthetic: slot and run arithmetic, the ten run rectangles partition the
156 columns, recorder vs `predict_ids`, sparse map, paint and key rules, composition on a synthetic scene, `render_slice` vs
the uniform-scene layer, refusals, PNG palette, output rules). The real-install test repeats checks 1 and 2 on the 134 views
of `synth-a-GEO2_9`. Without the install it skips (verified).

## Limits, and what this does NOT show

- **Isolation is by filter, not by geometry.** The walk still runs on the full scene; only draws are kept. A slice therefore
  shows what the walk puts in that slot-run, not a wall in isolation from the walk's own overlaps.
- **Run rectangles are base rectangles.** `COLUMN_BASE`/`ROW_BASE` give each run's base cell and shape. The walk shifts a
  run's calls (column steps, the piece-9 cap shift), so the cells a run paints vary by call. The JSON reports the base
  rectangle, the table entries the run reads (`relocated_ids`), and the cells the uniform scene actually paints
  (`painted_bbox_cells`).
- **The CLI takes the WALLDEF block as the set it is loaded in.** `--slot S` picks set `(S-1)//5+1`. In the retail game the
  set is whatever the ECL loads; the CLI does not know that.
- **Composition is a fit to the walk's order.** The per-cell order rule reproduces the captures. It is not a claim about how
  FRUA composes pieces.
- All banks, WALLDEF routing and the walk are the renderer's hypotheses (H1-H4). This doc inherits their limits; it does not
  test them further.

Example output (not committed): `data/work/gfx-por-region/cli-a2-b2-s7/` (area 2, block 2, slot 7, set 2 slice 1, 70-tile
bank 8X8D2 block 2, all ten runs written).
