# G6 palette tests T1 and T2 on existing captures

**Status: TEST RESULTS, 2026-11-24. `playable: false`.** Runs tests T1 and T2 of
[gfx-palette-model.md](gfx-palette-model.md) section 4 on captures that already exist under
`data/work/`. Nothing was captured, launched or written to the install. No tool, other doc or
commit was touched. Outputs are git-ignored under `data/work/gfx-palette-tests/`.

## Verdicts

| Test | Verdict | Reason |
|---|---|---|
| T1 off-palette colours and picture identity, per screen family | **INCONCLUSIVE** | SUPPORTED for the four families that have captures (map view, message, combat, menu): 0 off-palette pixels in the 320x200 client area of all 356 classified shots. Title, character sheet and dark dungeon have no captures, so the test cannot pass or fail for them. |
| T2 colour 13 transparent vs opaque | **SUPPORTED** | Colour 13 appears in 0 of 627,264 pixels of the 81 captured views. Treating it as opaque drops the exact views from 64/81 to 0/81. Limits: one survey (explore1, GEO2 block 20, area 2), and the transparent baseline was fitted on these same captures. |

## Commands

Run from `C:\Modding\OpenUA`. The throwaway scripts were run with `python -I`. The tools were run
with plain `python`, because `-I` drops the script folder from `sys.path`, and `por_render_view.py`
and `por_h2_orphans.py` import sibling modules from `tools/`.

```
python -I data/work/gfx-palette-tests/t1_offpalette.py          # T1: all 356 classified shots, per family
python -I data/work/gfx-palette-tests/t1_client_other.py        # T1: client-area check, unlabelled folders
python tools/por_render_view.py data/work/por-survey/explore1 --install "G:/Games/Pool of Radiance/POOLRAD" --area 2 --wd-set1 2 --wd-set2 4 --wd-set3 1 --out-json data/work/gfx-palette-tests/t2/render_explore1_key13.json --out-md data/work/gfx-palette-tests/t2/render_explore1_key13.md
python tools/por_h2_orphans.py data/work/por-survey/explore1 --install "G:/Games/Pool of Radiance/POOLRAD" --area 2 --wd-set1 2 --wd-set2 4 --wd-set3 1 --out-json data/work/gfx-palette-tests/t2/h2_explore1.json --out-md data/work/gfx-palette-tests/t2/h2_explore1.md
python -I data/work/gfx-palette-tests/t2_key13.py              # T2: opaque run (KEY patched in-process) and colour-13 count
```

The WALLDEF sets 2, 4, 1 for area 2 are the assumption used for explore1 in
[por-conversion-plan.md](por-conversion-plan.md) (T2.6). They are not checked here.

## Folders used

- **Event-probe captures (T1, classified):** `data/work/por-text/ev-*/shots/` (13 run folders).
  The 356 window PNGs are listed in `data/work/por-observed-screen-class-v2/observed-screen-class.json`
  with their class label (`tools/por_observed_screen_class.py`). The picture-identity column comes
  from `data/work/por-event-picture-match/por_event_picture_match.json` (`tools/por_event_picture_match.py`).
- **Unlabelled capture folders (T1, client check only):** `data/work/por-shots`, `por-survey/explore1/shots`,
  `por-survey/ev-full2/shots`, `por-survey/run1`, `por-survey/ev-probe/shots`, `por-survey/ev-full/shots`,
  `por-survey/aprobe14`, `por-survey/synth-a/shots`, `por-explore1-mismatch/png`,
  `por-m1-20261119`, `por-m1-20261119-run2`.
- **First-person views (T2):** `data/work/por-survey/explore1/` (`views.jsonl`, 81 views, GEO2.DAX/20).
  The other folders under `por-survey/` that hold `views.jsonl` are synthetic (poked RAM, flagged
  `"synthetic"` in each record). They are not captures. They were counted and are excluded from the total.

## T1: palette, per screen family

Method: each PNG is decoded with `tools/por_view_tiles.read_png`. The 320x200 client frame is taken at
origin (8, 51) with `to_ega_frame`, which raises on any colour that is not one of the 16 IBM EGA
values, and on any 2x2 block that is not uniform. A pass means every client pixel is an IBM colour
and the frame is pixel-doubled.

| Family (class tool label) | Shots | Client frame failures (off-palette or not doubled) | Window PNG: off-palette pixels (whole image) | Picture identity (picture matcher) |
|---|---:|---:|---:|---|
| map-view | 203 | 0 | 1,321,124 px, 277 distinct colours | 5 of 51 scored match |
| message (3D view + text pane) | 132 | 0 | 859,056 px, 277 distinct colours | 49 of 93 scored match |
| combat (grey panes, MOVE bar) | 18 | 0 | 117,144 px, 277 distinct colours | not scored (no matcher rows) |
| menu (COMBAT/WAIT/FLEE bar) | 3 | 0 | 19,524 px, 277 distinct colours | not scored (no matcher rows) |
| title | 0 | - | - | no captures |
| character sheet | 0 | - | - | no captures |
| dark dungeon | 0 | - | - | no captures (see limits) |

- **Client area: every captured pixel is an IBM EGA colour in all 356 classified shots.** That is the
  test result. The whole-window figures are not game colours. They come from the window chrome (the
  grey and pastel colours of the window frame). The top off-palette colours are the same in every
  family, for example `43,43,43` (358,092 px in map-view), `242,242,242`, `240,240,240`, `42,42,42`,
  `255,255,208`, `185,231,255`. That repetition is why they are read as chrome.
- **Picture identity, whole set:** 58 of 191 picture-matcher rows match (`por_event_picture_match.json`,
  `shot_rows`). 144 of the 191 rows join to a class label by run and file, and 54 of those 144 match.
  The other 47 rows have no class label in the class tool's list, so they are not split by family.
  The per-family rates are therefore 5/51 for map-view and 49/93 for message. They are not a
  per-family population.
- **Unlabelled folders (no family label, client check only):** `por-shots` 9 of 13 client-clean (the 4
  others are 640x400 `hl-*` shots and `after-f9.png`, which is not pixel-doubled from the DOSBox-X
  origin); `explore1/shots` 32 of 32; `ev-full2/shots` 10 of 10; `run1` 5 of 5; `ev-probe/shots` 2 of 2;
  `ev-full/shots` 2 of 2; `aprobe14` 2 of 2; `synth-a/shots` 1 of 1; `por-m1-20261119` 1 of 1;
  `por-m1-20261119-run2` 1 of 1; `por-explore1-mismatch/png` 0 of 17 (544x176 crops, not full frames).
  Full output: `data/work/gfx-palette-tests/t1/t1_unlabelled_client.json`.

## T2: colour 13 transparent vs opaque

Colour 13 is `(255, 85, 255)`, index 13 in `tools/por_view_tiles.EGA_RGB_TO_INDEX`.

**Count of colour 13 in captured views:** 0 of 627,264 pixels (81 views x 88 x 88) in explore1.
The synthetic surveys also have 0, which is not evidence either way.

**Renderer, `tools/por_render_view.py` on explore1.** The tool has no switch for the key. Its
`KEY = 0xD` is a module constant (line 94) that its draw loop reads at run time. The opaque run therefore
sets `por_render_view.KEY = -1` inside a throwaway script (`t2_key13.py`), so no tile pixel is treated as
a key. The tool file is not modified.

| Mode | Exact views | Cells ok / total | Pixels ok / total | Pixel % |
|---|---:|---:|---:|---:|
| colour 13 transparent (as shipped, H3) | 64 / 81 | 9,226 / 9,801 | 592,905 / 627,264 | 94.52 |
| colour 13 opaque | 0 / 81 | 7,821 / 9,801 | 519,577 / 627,264 | 82.83 |

Both runs use `background = learned` (the default). Outputs: `data/work/gfx-palette-tests/t2/`
(`t2_results.json`, `render_explore1_key13.{json,md}`).

**Orphan cells, `tools/por_h2_orphans.py` on explore1.** The tool has no opaque switch, but its key table
reports, for each key k, how many orphans differ from their bank tile only at pixels whose tile colour is k.
For k = 13: 3 of 3 orphans are explained, with 33 differing pixels in total, all with tile colour 13 and
observed colour 11 (a flat background colour). The no-key count is `zero_differing_pixels: 0`: none of the
3 orphans is identical to its bank tile. Under opaque colour 13, those 3 orphans fail. Source:
`data/work/gfx-palette-tests/t2/h2_explore1.json`, mode `open`, pooled.

## Limits

- **Families with no captures:** title, character sheet, dark dungeon. The class tool has no label for
  them. The `combat` label is defined by grey panes (grey share >= 0.50), which may include some
  dark-area screens; that was not checked. Portrait (HEAD/BODY) screens and the FINAL/TITLE pictures are
  also not in any captured family.
- **T1 cannot separate a permutation.** The client check shows that every pixel is one of the 16 IBM
  colours. It cannot show that the game uses the IBM table. A game that reprogrammed the attribute
  registers to a different permutation of the same 16 colours would pass. A game that set non-IBM
  RGB values would fail, which is the case the test catches.
- **The emulator palette is a second source.** The captures are DOSBox-X windows. The IBM values on screen
  may be the emulator's default EGA palette, not the game's choice. T1 does not separate the two.
- **T1 identity rates are not per family.** 47 of 191 matcher rows have no family label. The matcher's
  shot set and the class tool's shot set differ.
- **T2 baseline is a fit.** The 64/81 transparent result uses the same captures on which the H3 key was
  chosen (`tools/por_render_view.py` docstring; `docs/por-m2-first-view-analysis.md`). The opaque result
  is a separate render of the same captures, not a held-out test.
- **T2 covers one survey.** explore1 is one GEO block (GEO2.DAX/20), area 2, with the WALLDEF sets
  assumed in the plan. Other areas and blocks were not run for colour 13.
- **Nothing was run in an emulator.** Nothing was captured. `playable: false`.
