# G-ART A1: one complete FRUA wall-set library from one PoR WALLDEF record

**Status: A1 BUILD, hypothesis, 2026-11-27. `playable: false`, `binds_wall_slot: false`.** Nothing under `src/`,
`compat/`, `platform/`, the DOS work area or the PoR install was written or run. No emulator, no codeword, no commit.
Plan: [por-conversion-plan.md](por-conversion-plan.md) (GOAL G-ART, milestone A1). Prior tasks: [gfx-a0-slot-proof.md](gfx-a0-slot-proof.md),
[gfx-cut-front.md](gfx-cut-front.md), [gfx-cut-side.md](gfx-cut-side.md), [gfx-frua-piece-geometry.md](gfx-frua-piece-geometry.md).

Labels: **[SRC]** read from source (file:line). **[MEAS]** measured by running a tool on the retail data or the FRUA
reference in this task. **[ASSUME]** not established; flagged where it is used.

Tool: `tools/gfx_wallset_build.py`. Tests: `tests/test_gfx_wallset_build.py` (20 synthetic tests, all pass).
Output (git-ignored, under `data/`): `data/work/gfx-a1/build/`. Read-only on the PoR install and on the FRUA reference
(`data/work/por-openua-areatest-20261117a/8X8DB.ctl`).

Run: `python tools/gfx_wallset_build.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/gfx-a1/build`
(`--out` must be a new or empty folder with `data` in its path, and not inside the install).

## 1. What was built

One WALLDEF record: `WALLDEF2.DAX` block 1, record 0, bank `8X8D2.DAX` block 1 (`bank_block 1`, single record). This is the
same bank A0 used for GEO2 block 20 (set 3). [MEAS] Each PoR slot `n` (1..15) is bound by identity: nibble `n`, group
`(n-1)//5 + 1`, facet `(n-1) % 5` (the PoR slice). The three FRUA sets are the groups:

| group | slots | FRUA set id (per-id file) | items |
|---|---|---|---|
| 1 | 1-5 | 14 (`perid/8x8d1014.ctl`) | 48 = palette + 47 pieces |
| 2 | 6-10 | 15 (`perid/8x8d1015.ctl`) | 48 |
| 3 | 11-15 | 16 (`perid/8x8d1016.ctl`) | 48 |

Sets 14-16 are DC sets 5-7 (ids 10..16 are DC sets N-9, `boot.c:13591-13598`, see [gfx-frua-target-formats.md](gfx-frua-target-formats.md)).
The per-id name is the 8.3 spelling the writer emits (`8x8d1014.ctl`); the long name `8x8dc1014.ctl` is the one the engine
tries first (`boot.c:86175-86177`). [ASSUME] the per-id form is read from source and not run on DOS (that is A2).

Each slot cuts ten pieces, one per depth `d = -1..8`, from the ten PoR runs `A..J` (`gfx_por_region.slice_report`,
uniform scene, facing 0, the walk's own call per run; run index = `d mod 10`, so `d=-1` is run J, `d=0` is A, ... `d=8` is I).
Pieces are cut from the run region to the FRUA size of the reference set 5 (the set A0 used): rows are dropped from the top
(bottom-aligned, the same choice as the facet-0 cutter), columns from the right. Odd heights use y-bearing 1 so the top row
lands on the right pixel (51 of the 141 written pieces). Every written cut is checked by placing it with
`gfx_view_assemble.place` and comparing the pixels: **0 differing pixels and 0 extra pixels in all 141 written cuts**
(`cut_report.json`, `validation`). The 9 lost claims are not cut, so they have no validation row.

## 2. Facet findings (question 1)

### 2.1 Index ranges [SRC + MEAS]

The jt200 fold (`boot.c:14752-14796`, re-derived in `near_index`):

- facet 0: near idx `2 + d` = 1..10. No far face.
- facet 1: near idx `12 + d` = 11..20. No far face.
- facet 2: near idx `21 + d` = 20..29, **plus a far cap at idx `d + 2`** (1..10, the facet-0 pieces of the same set).
- facet 3: near idx `30 + d` = 29..38, plus the same far caps.
- facet 4: near idx `39 + d` = 38..47, plus the same far caps.

So the hypothesis "each facet is a complete wall type with its own idx range" is **half right**:

- Facets 0 and 1 own disjoint ranges (1-10 and 11-20) and are complete ladders.
- Facets 2-4 each **share one piece with the facet before** (idx 20 = facet 1 d=8 and facet 2 d=-1; idx 29 = facet 2 d=8
  and facet 3 d=-1; idx 38 = facet 3 d=8 and facet 4 d=-1). Those three indices are the "wrap slots" of the geometry doc.
- Facets 2-4 are **not complete walls**: they draw facet 0's pieces (1-10) behind their own near pieces. Whatever a
  facet 2-4 near piece leaves transparent shows the group's facet-0 wall.

Consequence for the binding: a PoR slot in facet 2-4 can be written with its own art, but its far face is the group's
slot 1 (facet 0) art. A2 must look at this; the A0 proof placed slot 14's art at facet-0 indices, where the far role and the
near role are the same piece, so A0 did not test it.

### 2.2 Piece sizes per facet and depth [MEAS, set 5, w x h]

From `data/work/por-openua-areatest-20261117a/8X8DB.ctl`, set 5 (the reference used here):

| d | facet 0 (1-10) | facet 1 (11-20) | facet 2 (20-29) | facet 3 (29-38) | facet 4 (38-47) |
|---|---|---|---|---|---|
| -1 | 8x8 (1) | 8x8 (11) | 16x78 (20, shared) | 16x67 (29, shared) | 16x63 (38, shared) |
| 0 | 8x8 (2) | 8x8 (12) | 8x8 (21) | 8x6 (30) | 8x8 (39) |
| 1 | 8x24 (3) | 8x24 (13) | 8x15 (22) | 8x12 (31) | 8x13 (40) |
| 2 | 8x24 (4) | 8x24 (14) | 8x15 (23) | 8x12 (32) | 8x14 (41) |
| 3 | 24x24 (5) | 24x24 (15) | 24x19 (24) | 24x17 (33) | 24x17 (42) |
| 4 | 16x56 (6) | 16x56 (16) | 16x35 (25) | 16x36 (34) | 16x35 (43) |
| 5 | 16x56 (7) | 16x56 (17) | 16x35 (26) | 16x36 (35) | 16x35 (44) |
| 6 | 56x56 (8) | 56x56 (18) | 56x43 (27) | 40x39 (36) | 40x42 (45) |
| 7 | 16x88 (9) | 16x78 (19) | 16x67 (28) | 16x62 (37) | 16x59 (46) |
| 8 | 16x88 (10) | 16x78 (20) | 16x67 (29, shared) | 16x63 (38, shared) | 16x59 (47) |

Answer to "do facets 1-4 have the same sizes per depth as facet 0?": **facet 1 yes for d = -1..6** and differs only at
d = 7, 8 (16x78 instead of 16x88). **Facets 2-4 differ at most depths**: they are shorter overlays (for example 8x15, 16x35,
24x19 at non-cell heights), and at d=6 facets 3 and 4 are 40 wide, not 56. Other sets differ too (set 8 facet 4 has 8x24
at d=1,2; set 1 has 16x88 at idx 20). The per-set table is in `data/work/por-openua-areatest-20261117a/8X8DB.ctl`.

### 2.3 Identity binding and the shared indices

With identity binding each group has 50 claims (5 facets x 10 depths) for 47 indices: three indices have two claimants.
Rule used: the **lower facet keeps the index**, so the I-side piece (d = 8) wins and the d = -1 claim of facets 2-4 is
lost:

| idx | winner | loser (not written) |
|---|---|---|
| 20 | facet 1 d=8 (slot 2/7/12, run I) | facet 2 d=-1 (slot 3/8/13, run J) |
| 29 | facet 2 d=8 (slot 3/8/13, run I) | facet 3 d=-1 (slot 4/9/14, run J) |
| 38 | facet 3 d=8 (slot 4/9/14, run I) | facet 4 d=-1 (slot 5/10/15, run J) |

[ASSUME] This rule is a choice, not a fact. The walk may never draw the d=-1 piece of facets 2-4 (it is the nearest,
8x8 sliver); if it does draw it, the group set cannot hold both pieces. Not settled.

### 2.4 Verdict on facets [HYPOTHESIS, partly supported]

- Supported: facets have their own index ranges (with 3 shared indices); facet 1 is a complete wall ladder like facet 0.
- Not supported: "any PoR slot can fill any facet". Facets 2-4 need a facet-0 far face and have overlay-shaped near
  pieces, so a complete PoR wall in facet 2-4 is cropped to the overlay outline and drawn over the group's facet-0 wall.
- Claim 47 (facet = slice): the identity binding uses facet = slice. That is the choice the brief asked for, and the
  pieces it writes are the same pixels A0 found for slot 14; only the index moves (slot 14 is facet 3, idx 30-38).

## 3. Palette findings (question 2)

- **The PoR runs use only a few EGA colours.** [MEAS] Opaque colour counts per slot (`colours.json`): slots 4, 9, 14 (slice
  3) use **only colours 7 (light grey) and 3 (cyan)**: 4743 grey, 81 cyan. Slots 1, 6, 11 use 0 black, 3 cyan, 6 brown, 7 grey,
  8 dark grey (arches and a door). Slot 2 uses 7 colours including 1 blue, 9 light blue, 11 light cyan and 15 white (the
  blue fixture). Slot 5 uses 0, 3, 6, 7, 8 (doors).
- **The flat grey with cyan edges on slots 4/9/14 is what PoR's runs contain, not a cutter artefact.** The run frames have
  no other colour there, and the cut keeps them all. Detail in this bank is shape (arches, doors, windows), not texture.
  There is no brick texture in these runs. [MEAS]
- **Colour 13 is never opaque** in the cut art. It is the key PoR uses for "nothing under it" (`gfx_por_region.KEY`), and
  the cutter maps it to 255 (transparent). [SRC + MEAS]
- **Palette to write** (item 0 of each set): first colour **32**, count **37** (`gfx_glib_writer` pads 16 EGA entries to 37),
  RGB = the EGA standard table `por_pic_decode.EGA_STANDARD_PALETTE`. PoR index `v` -> FRUA byte `32 + v`
  (`boot.c:13056-13080`, the cutters' rule). [ASSUME] EGA standard RGB is a stand-in: `gfx-palette-disasm.md` found no
  palette programming in the DOS code, so the stand-in is the default EGA table, not measured PoR RGB.

## 4. Coverage (question 3; `coverage.md`, `coverage.json`, `build.json`)

| item | count |
|---|---|
| PoR slots | 15 (3 groups x 5 facets) |
| own near claims (15 x 10 depths) | 150 |
| written, exact FRUA size (the H/I side at d = 7, 8 of facet 0) | 6 |
| written, cropped to FRUA size | 135 |
| lost to a shared index (facet 2-4 d = -1, 3 per group) | 9 |
| placeholders (no PoR source) | **0** |
| empty pieces (no opaque pixel) | 0 |
| per set: pieces read back by `wall_extract.piece` | 47 of 47, 0 mismatches |
| per set: palette item 0 equal to the writer's canonical encoding | yes |
| far-cap slots (facets 2-4, draw facet 0 of their group at idx 1-10) | 9 |

Every one of the 47 indices has a PoR source in every group set (the owner in the table above); no index needs a
placeholder under identity binding. The 9 lost claims are shown by the code `L` in `coverage.md`; their indices show the
winner's art.

Caveat on "real": 135 of 141 written pieces are cropped to set 5's sizes. That is the one-cell-shorter ladder the geometry
doc found (finding 4), so the PoR art is cut, not scaled, but the cut removes PoR rows the FRUA piece does not have.

### 4.1 Group sets are identical in art [MEAS]

Slots n, n+5 and n+10 render **identically** (SHA-256 of the 10 run frames agree: slots 1, 6, 11 = `4b1e04b086f1`;
2, 7, 12 = `1a833e9465c4`; 3, 8, 13 = `80d8022392dd`; 4, 9, 14 = `3791a3a50e21`; 5, 10, 15 = `f6b1ef14c294`). This record has
**five distinct wall arts**, and the three group sets carry the same art. The 3-group split is therefore only a
label split for this bank; it adds no art variety. [ASSUME] Relocated ids differ per set (`relocate`), but the drawn art does not.

## 5. Outputs

| file | what |
|---|---|
| `C:\Modding\OpenUA\data\work\gfx-a1\build\perid\8x8d1014.ctl`, `8x8d1015.ctl`, `8x8d1016.ctl` | the three sets, per-id form (ids 14, 15, 16) |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\lib-14-16.glib` | the three sets as one GLIB-of-GLIBs (check aid, not a DOS file) |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\manifest.json` | `por_to_frua --manifest`: `wall_bindings` identity 1..15, `art_sets` [14, 15, 16], no `door_bindings`. Loads cleanly (`load_manifest`). |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\corridor-sheet.png` | 15 per-slot corridors (5 per row: slots 1-5 / 6-10 / 11-15), EGA palette, x2 |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\corridor\slot-NN.png` | one corridor per slot |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\por-runs-sheet.png` | the PoR run frames, one row per slot, runs A..J across |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\coverage.md` / `.json` | 47 x 15 coverage table and totals |
| `C:\Modding\OpenUA\data\work\gfx-a1\build\cut_report.json`, `colours.json`, `build.json` | per-piece geometry and validation, colour histograms, summary |

Corridor method [ASSUME]: the documented 25-slot Mac frame (`gfx_view_assemble.trace25_blits`, 31 blits) with every near
blit moved to the slot's facet at the same depth (`near_index(facet, depth)`), far caps left as the group's facet-0 pieces,
and every blit drawn from the group's one set. The trace's wrap blits at idx 20/29/38 are read as d = -1 by
`near_facet_depth` (the geometry doc lists both readings); the remap uses that reading.

Validation: `python -I tools/wall_extract.py data/work/gfx-a1/build/lib-14-16.glib` lists the three sets (48 items each);
`--png` was not run because Pillow is not installed in this environment (`wall_extract` needs PIL for the montage).

## 6. Assumptions and open items (for A2)

1. Facet rule: identity binding (facet = slice) and the lower-facet-wins rule for the three shared indices are choices.
2. Far caps: facets 2-4 draw group facet-0 art behind them. A2 must compare a facet-2-4 slot with the PoR walk, where the
   far face is slot 1's art, not the slot's own.
3. Crop rule (rows from top, columns from right, odd-height bearing) is a choice that matches the facet-0 evidence only.
4. Sizes come from reference set 5. Sets 8 and 1 differ at facets 1-4 (see the geometry doc table); using them changes which
   pixels the cut keeps.
5. Palette RGB is the EGA stand-in; the colours in play are 0, 1, 3, 6, 7, 8, 9, 11, 15.
6. The per-id file form and the set-id mapping (14-16 = groups 1-3) are read from source, not run on DOS.
7. A0 used the same bank and slot 14 with facet-0 indices. Its pixel match stands for the art; its index placement and
   far-cap behaviour are superseded by this task's binding and are not tested here.

## 7. Tests

`tests/test_gfx_wallset_build.py`: 20 tests, all pass (synthetic frames; `build()` run with `slice_report` monkeypatched and a
synthetic reference library). Covered: facet ranges and the three shared indices, slot/group/facet round trip, depth to run,
blit parity for odd and even rows, bottom-aligned crop and refusal, placement equal to the frame, lost claims not cut,
group set read back (48 items, palette), coverage codes and totals, out-path refusals, manifest content, the end-to-end
output files.
