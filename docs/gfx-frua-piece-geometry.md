# FRUA wall piece geometry: where each piece lands, and how PoR art would fit (TASK P2)

**Status: ANALYSIS, 2026-11-24. Records no port result. `playable: false`, `tier_c: not-run`.** Nothing under
`src/`, `tools/` or `data/` (except the output folder `data/work/gfx-frua-piece-geometry/`) was written. No emulator
was run. No commit. Plan: [gfx-port-plan.md](gfx-port-plan.md). Claims: [gfx-greybox-wall-claims.md](gfx-greybox-wall-claims.md)
(claims 36, 45, 46, 47, 48 are checked in section 7).

Labels: **[SRC]** read from OpenUA source (file:line). **[DOC]** taken from an OpenUA doc and not re-checked against
source. **[MEAS]** measured by a throwaway script in `data/work/gfx-frua-piece-geometry/`. **[ASSUME]** an assumption.

## 1. Key findings

1. **The first-person pane is the 88x88 hole at (24,24)-(112,112)** [SRC] `boot.c:15520` (`VL=24, VT=24, VR=112,
   VB=112`), clip installed at `boot.c:15707`. Claim 46 agrees.
2. **A wall piece's screen placement is closed-form** [SRC]. A piece blitted with jt200 arguments `(top, left)` lands at
   `X0 = 2*(top-8000) - xbear` and `Y0 = 2*(left-8000) - ybear`, size `w x h` from its 8-byte header. Y comes from
   `left` because `jt114` swaps its arguments (`boot.c:14659`); `l309c_tile` then takes `sx`/`sy` from `jt1135`
   (`boot.c:14083`) and subtracts the bearings (`boot.c:14098`). `jt1135` doubles (`boot.c:8825-8835`; scale 2 in play,
   [DOC] `dungeon-view-wall.md` update 2026-06-19d). One cell step is 4 units = 8 px (`l5b42`,
   `top = y + (delta<<2)`, `boot.c:14868`). The formula reproduces the Mac's own blit coordinates: piece idx 30 at
   `left` 8032 with ybear -2 gives `Y0 = 66`, the value [DOC] `dungeon-view-wall.md` (2026-06-14i) records.
3. **The 48 pieces are a facet x depth grid, not a list of named roles** [SRC]. The jt200 fold (`boot.c:14752`)
   gives group = `(w-1)/5` and facet `f = (w-1)%5` (0..4). The depth `k` is the walk's `sub` (0..8); `sub` wraps to
   k = -1 at `boot.c:14762-14766`. Near piece = `base_f + k` with `base = {2, 12, 21, 30, 39}` for f = 0..4 (the
   arithmetic at `boot.c:14785` and `14791`, `14796`). The far piece exists for facets 2..4 only and equals `2 + k`.
   So idx 1..10 are the facet-0 depth slots (near) and also the far caps for facets 2..4. idx 11..47 are the
   facets 1..4 near slots; the wrap slots are shared at 20, 29 and 38.
4. **Facet 0 (the plain wall) is a depth ladder whose WIDTHS equal PoR's cell-run widths** [MEAS] + claim 34. FRUA
   facet-0 sizes by depth: k=-1/0 8x8, k=1/2 8x24, k=3 24x24, k=4/5 16x56, k=6 56x56, k=7/8 16x88. These are the same
   in all DB sets 1-8 except small set-specific variants (k=3 and k=6 in set 6). PoR runs A-J give 8, 8, 8, 24, 16, 16,
   56, 16, 16, 8 columns: the same ladder. Heights: FRUA is **one PoR cell (8 px) shorter** at depths -1..6 and
   **equal** at depths 7-8 (16x88 is 11 cells in both).
5. **FRUA's layout table holds the same 10+10 numbers as PoR's COL_BASE / ROW_BASE** (claim 33). [SRC]
   `boot.c:11958-11975` (comment) gives the 22 words -12240..-12198 as 5,4,6,4,2,7,2,0,9,5, 4,3,3,3,1,1,1,0,0,4, 0,0.
   PoR claim 33 has COL_BASE = 5,4,6,4,2,7,2,0,9,5 and ROW_BASE = 4,3,3,3,1,1,1,0,0,4. FRUA's first ten feed `top`
   (screen X) and the rest feed `left` (screen Y) (`boot.c:14843-14851`). [ASSUME] PoR's COL is the same axis as X.
   If so, both engines place pieces on one 11x11 grid of 8-px cells from the same anchor table.
6. **Claim 48 is partly wrong.** FRUA's nearest side pieces are 16x88 (idx 9, 10, in every DB set 1-8), not only
   16x56. The 16x56 wedges (idx 6, 7) are depths 4-5. The 16x88 pair matches PoR's H/I runs exactly (16 px wide,
   11 cells tall). The facet-0 56x56 front (idx 8) is one cell short of PoR's G (56x64).
7. **Assembled view** [MEAS]. I placed the Mac blit list of the 25-slot frame (`docs/mac-blit-trace-heirs-l5-standing.md`,
   31 blits) with the formula in finding 2. The result is a symmetric stone corridor converging to a centre, with a brown
   door in the middle (section 5). It matches the [DOC] description of the Mac frame (`dungeon-view-wall.md`, 2026-06-13).
   Groups were mapped to sets as in [DOC] `mac-blit-trace-heirs-l5.md:67` (group 0 = set 5, group 1 = set 8, group 2 =
   set 1). **Every visible pixel is owned by a group-0 blit** [MEAS]. The wood group's pieces are drawn, then overwritten
   by later stone blits in trace order. This is the open "wood vs stone" question in `dungeon-view-wall.md`, item (b).
   This check does not settle it.
8. **Door piece conflict.** [DOC] `dungeon-view-wall.md` says idx 42 is the door (facet 4, depth 3). [SRC]
   `boot.c:12424-12428` says facet 2 is the door, at piece 27 (depth 6), with facet 3 a brazier and facet 4 a fireplace.
   The centre door in the trace render is set-5 idx 42 [MEAS]; it owns 195 pane pixels. The `boot.c` comment is stale or
   describes another path. Flagged, not settled.
9. **Mirror pairs are not uniform** [MEAS]. 6/7 and 9/10 are horizontal mirrors in sets 4, 5, 6 and 8. They are not
   mirrors in sets 1, 2, 3 or 7. Treat "pre-mirrored left/right pair" as true for sets 4, 5, 6 and 8 only. The check is
   `mirror_check.py`.
10. **8X8DB set 9 is degenerate** [MEAS]. Pieces 1-10 and 39-47 are 8x1 stubs, so the set has no usable art. The top-level
    item 0 of each file (38 bytes, u16 table 9,1,1,2,2,...,9,9) is not a GLIB and is not interpreted here.
11. **Piece sizes are set-specific** [MEAS]. Only facet 0 at depths -1..8 is near-constant across sets. Facets 1-4 vary:
    idx 18 is 56x56 in set 5 and 56x27 in set 8. A piece table is per set; the table below gives the maximum over sets.

## 2. Inputs and method

- Library: `data/work/por-openua-areatest-20261117a/8X8DB.ctl` and `8X8DC.ctl` (converted GLIB files; both begin with the
  `GLIB` magic, big-endian; 296,414 and 231,606 bytes). The `.TLB` beside them is HLIB (little-endian) and was not parsed.
  The original `G:\Games\Unlimited Adventures\DISK2\8X8DB.TLB` is the same length as the converted `.ctl`. It was **not**
  re-converted or byte-compared in this task.
- Tool: `tools/wall_extract.py`, imported read-only (`glib_entries`, `piece`).
- Dump: `data/work/gfx-frua-piece-geometry/dump_pieces.py` writes `dump.json`: per set and per index, h, w, y-bearing,
  x-bearing, flags, transparent count, fraction transparent, min and max index. 8X8DB sets 1-9 (48 items each) and
  8X8DC sets 1-7 are covered. Top-level entry 0 is the table in finding 10, not a set.
- Placement: `data/work/gfx-frua-piece-geometry/render_trace.py`. It applies the finding 2 formula to the blit list
  transcribed from `docs/mac-blit-trace-heirs-l5-standing.md` (25 slots, 31 blits). Palette = each set's item 0 (an 8-byte
  header, then RGB triples; byte v maps to entry v-32, `boot.c:13056-13080`). Pixels outside 24..112 are clipped. The
  magenta key (255,103,255) is transparent (`boot.c:13074-13078`).
  Not drawn: the sky, ceiling and floor fills (`boot.c:15700-15760`). The background is flat grey.
- PoR side: claim 34 runs with the claim 33 bases. Classes in pixels: A 8x16, B 8x32, C 8x32, D 24x32, E 16x64, F 16x64,
  G 56x64, H 16x88, I 16x88, J 8x16. [ASSUME] these are the PoR piece rectangles. They were not measured from PoR renders.

## 3. Placement chain (source)

| Stage | Where | What it does |
|---|---|---|
| Pane and clip | `boot.c:15520`, `15697`, `15707` | 88x88 at (24,24); clip set to the hole |
| Call | `boot.c:15476` | `jt199(8012, 8016, row, col, facing)` |
| Walk | `jt199` (lift of CODE 7 0x6234) | emits (top, left, code, sub) slots; reads the layout table |
| Layout table | `boot.c:11958-11975` | 22 words: idx 0-9 feed `top`, 10-19 feed `left`, 20-21 zero |
| Slot to pixels | `l5b42`, `boot.c:14856-14868` | `top = y + (delta<<2)`: 8-px cell steps |
| Wall code fold | `jt200`, `boot.c:14752` | group = (code-1)/5; facet = (code-1)%5 |
| Piece index | `jt200`, `boot.c:14785`, `14790-14791`, `14796` | near = `(c-1)*10+sub+1` (c = 1, 2) or `(c-1)*9+sub+2`; far = `sub+1` (c >= 3) |
| Layer | `jt200_layer`, `boot.c:14670-14696` | per group: binder at -27894+group*4, `jt468` gives the set, then `jt114` |
| Blit | `jt114`, `boot.c:14639-14659`; `l309c_tile`, `boot.c:14073-14098` | arg swap; `X0 = sx - xbear`, `Y0 = sy - ybear`; colour path for flags bit 6 |
| Set load | `cw_setglib_load`, `boot.c:12962-12988`; palette in `cw_load_slot`, `boot.c:13040-13080` | set = top-level GLIB entry; palette from item 0 |

`jt200` runs `sub++` at `boot.c:14762`. For `sub == 10` it resets `sub` to 0 and, if code > 2, sets code to 1
(`boot.c:14763-14766`). That wrap explains the idx 1, 11, 20, 29 and 38 slots in the trace.

## 4. Piece table (48 items per set: facet x depth)

Columns: FRUA size in set 5 (stone, group 0), set 8 (wood, group 1) and set 1 (stone, group 2); the maximum over DB sets
1-8; fraction transparent in sets 5 and 8; the pane rectangles observed in the 25-slot Mac frame ((X0,Y0), size, set used);
the PoR supply region (the claim 34 class that covers the maximum); the region minus the FRUA maximum (all >= 0, so no
FRUA piece is larger than its region); and the cut action. Full per-set numbers: `data/work/gfx-frua-piece-geometry/dump.json`.
Generated by `gen_table2.py`.

| idx | role (facet f = wall variant, depth k) | FRUA s5 (grp0 stone) | FRUA s8 (grp1 wood) | FRUA s1 (grp2 stone) | max over DB s1-8 | transp. frac s5 / s8 | trace-observed rect in pane (X0,Y0) size | PoR supply region (class) | region minus FRUA max | action |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | f0 k=-1 (near) | 8x8 | 8x8 | 8x8 | 8x8 | 0.00 / 0.00 | 56,64 8x8 (s8); 40,64 8x8 (s8); 24,64 8x8 (s8); 72,64 8x8 (s8); 88,64 8x8 (s8); 104,64 8x8 (s1) | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 2 | f0 k=0 (near); f2-4 k=0 (far) | 8x8 | 8x8 | 8x8 | 8x8 | 0.00 / 0.00 | 64,64 8x8 (s8); 48,64 8x8 (s8); 32,64 8x8 (s8); 80,64 8x8 (s8); 96,64 8x8 (s1) | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 3 | f0 k=1 (near); f2-4 k=1 (far) | 8x24 | 8x24 | 8x24 | 8x24 | 0.29 / 0.29 | 16,56 8x24 (s8) | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 4 | f0 k=2 (near); f2-4 k=2 (far) | 8x24 | 8x24 | 8x24 | 8x24 | 0.29 / 0.29 | 72,56 8x24 (s8); 96,56 8x24 (s8); 112,56 8x24 (s1) | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 5 | f0 k=3 (near); f2-4 k=3 (far) | 24x24 | 24x24 | 24x24 | 24x26 | 0.00 / 0.00 | 32,56 24x24 (s8); 56,56 24x24 (s5) | 24x32 24x32 | +0, +6 | crop 6 row(s), cuts a cell |
| 6 | f0 k=4 (near); f2-4 k=4 (far) | 16x56 | 16x56 | 16x56 | 16x56 | 0.27 / 0.27 | 16,40 16x56 (s8); 40,40 16x56 (s5) | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 7 | f0 k=5 (near); f2-4 k=5 (far) | 16x56 | 16x56 | 16x56 | 16x56 | 0.27 / 0.27 | 104,40 16x56 (s8); 80,40 16x56 (s5) | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 8 | f0 k=6 (near); f2-4 k=6 (far) | 56x56 | 56x56 | 56x56 | 56x58 | 0.00 / 0.00 | -16,40 56x56 (s5); 96,40 56x56 (s5) | 56x64 56x64 | +0, +6 | crop 6 row(s), cuts a cell |
| 9 | f0 k=7 (near); f2-4 k=7 (far) | 16x88 | 16x88 | 16x88 | 16x88 | 0.17 / 0.17 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 10 | f0 k=8 (near); f2-4 k=8 (far) | 16x88 | 16x88 | 16x88 | 16x88 | 0.17 / 0.17 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 11 | f1 k=-1 (near) | 8x8 | 8x4 | 8x8 | 8x8 | 0.62 / 0.00 | not in 25-slot frame | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 12 | f1 k=0 (near) | 8x8 | 8x4 | 8x8 | 8x8 | 0.62 / 0.00 | not in 25-slot frame | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 13 | f1 k=1 (near) | 8x24 | 8x11 | 8x24 | 8x24 | 0.55 / 0.32 | 56,56 8x24 (s5) | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 14 | f1 k=2 (near) | 8x24 | 8x11 | 8x24 | 8x24 | 0.55 / 0.32 | not in 25-slot frame | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 15 | f1 k=3 (near) | 24x24 | 24x12 | 24x24 | 24x26 | 0.68 / 0.08 | 104,56 24x24 (s5) | 24x32 24x32 | +0, +6 | crop 6 row(s), cuts a cell |
| 16 | f1 k=4 (near) | 16x56 | 16x27 | 16x56 | 16x56 | 0.55 / 0.28 | not in 25-slot frame | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 17 | f1 k=5 (near) | 16x56 | 16x27 | 16x56 | 16x56 | 0.55 / 0.28 | not in 25-slot frame | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 18 | f1 k=6 (near) | 56x56 | 56x27 | 56x56 | 56x58 | 0.66 / 0.00 | not in 25-slot frame | 56x64 56x64 | +0, +6 | crop 6 row(s), cuts a cell |
| 19 | f1 k=7 (near) | 16x78 | 16x43 | 16x88 | 16x88 | 0.51 / 0.17 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 20 | f1 k=8 (near); f2 k=-1 (near) | 16x78 | 16x43 | 16x88 | 16x88 | 0.51 / 0.17 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 21 | f2 k=0 (near) | 8x8 | 8x6 | 8x6 | 8x8 | 0.44 / 0.25 | not in 25-slot frame | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 22 | f2 k=1 (near) | 8x15 | 8x14 | 8x14 | 8x17 | 0.58 / 0.50 | not in 25-slot frame | 8x32 8x32 | +0, +15 | crop 15 row(s), cuts a cell |
| 23 | f2 k=2 (near) | 8x15 | 8x14 | 8x14 | 8x17 | 0.58 / 0.50 | not in 25-slot frame | 8x32 8x32 | +0, +15 | crop 15 row(s), cuts a cell |
| 24 | f2 k=3 (near) | 24x19 | 24x17 | 24x17 | 24x19 | 0.32 / 0.29 | not in 25-slot frame | 24x32 24x32 | +0, +13 | crop 13 row(s), cuts a cell |
| 25 | f2 k=4 (near) | 16x35 | 16x35 | 16x35 | 16x43 | 0.52 / 0.52 | not in 25-slot frame | 16x64 16x64 | +0, +21 | crop 21 row(s), cuts a cell |
| 26 | f2 k=5 (near) | 16x35 | 16x35 | 16x35 | 16x45 | 0.52 / 0.52 | not in 25-slot frame | 16x64 16x64 | +0, +19 | crop 19 row(s), cuts a cell |
| 27 | f2 k=6 (near) | 56x43 | 40x40 | 56x40 | 56x48 | 0.33 / 0.03 | not in 25-slot frame | 56x64 56x64 | +0, +16 | crop 16 row(s) |
| 28 | f2 k=7 (near) | 16x67 | 16x62 | 16x63 | 16x67 | 0.28 / 0.34 | not in 25-slot frame | 16x88 16x88 | +0, +21 | crop 21 row(s), cuts a cell |
| 29 | f2 k=8 (near); f3 k=-1 (near) | 16x67 | 16x62 | 16x62 | 16x67 | 0.28 / 0.34 | not in 25-slot frame | 16x88 16x88 | +0, +21 | crop 21 row(s), cuts a cell |
| 30 | f3 k=0 (near) | 8x6 | 8x6 | 8x4 | 8x8 | 0.38 / 0.38 | 64,66 8x6 (s8); 32,66 8x6 (s8) | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 31 | f3 k=1 (near) | 8x12 | 8x13 | 8x11 | 8x24 | 0.52 / 0.51 | 16,65 8x13 (s8) | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 32 | f3 k=2 (near) | 8x12 | 8x13 | 8x11 | 8x24 | 0.52 / 0.51 | 72,65 8x13 (s8) | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 33 | f3 k=3 (near) | 24x17 | 16x17 | 24x14 | 24x24 | 0.48 / 0.41 | 32,64 16x17 (s8) | 24x32 24x32 | +0, +8 | crop 8 row(s) |
| 34 | f3 k=4 (near) | 16x36 | 16x34 | 16x31 | 16x56 | 0.39 / 0.50 | not in 25-slot frame | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 35 | f3 k=5 (near) | 16x36 | 16x34 | 16x31 | 16x56 | 0.40 / 0.50 | not in 25-slot frame | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 36 | f3 k=6 (near) | 40x39 | 40x42 | 32x32 | 56x56 | 0.11 / 0.19 | not in 25-slot frame | 56x64 56x64 | +0, +8 | crop 8 row(s) |
| 37 | f3 k=7 (near) | 16x62 | 16x58 | 16x53 | 16x88 | 0.21 / 0.24 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 38 | f3 k=8 (near); f4 k=-1 (near) | 16x63 | 16x58 | 16x52 | 16x88 | 0.22 / 0.24 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 39 | f4 k=0 (near) | 8x8 | 8x8 | 8x6 | 8x8 | 0.53 / 0.61 | not in 25-slot frame | 8x16 8x16 | +0, +8 | crop 8 row(s) |
| 40 | f4 k=1 (near) | 8x13 | 8x24 | 8x13 | 8x24 | 0.51 / 0.76 | not in 25-slot frame | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 41 | f4 k=2 (near) | 8x14 | 8x24 | 8x13 | 8x24 | 0.55 / 0.76 | not in 25-slot frame | 8x32 8x32 | +0, +8 | crop 8 row(s) |
| 42 | f4 k=3 (near) | 24x17 | 24x24 | 24x17 | 24x24 | 0.45 / 0.52 | 56,63 24x17 (s5) | 24x32 24x32 | +0, +8 | crop 8 row(s) |
| 43 | f4 k=4 (near) | 16x35 | 16x56 | 16x33 | 16x56 | 0.55 / 0.73 | not in 25-slot frame | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 44 | f4 k=5 (near) | 16x35 | 16x56 | 16x33 | 16x56 | 0.55 / 0.73 | not in 25-slot frame | 16x64 16x64 | +0, +8 | crop 8 row(s) |
| 45 | f4 k=6 (near) | 40x42 | 56x56 | 40x42 | 56x56 | 0.26 / 0.66 | not in 25-slot frame | 56x64 56x64 | +0, +8 | crop 8 row(s) |
| 46 | f4 k=7 (near) | 16x59 | 16x88 | 16x60 | 16x88 | 0.31 / 0.68 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |
| 47 | f4 k=8 (near) | 16x59 | 16x88 | 16x60 | 16x88 | 0.31 / 0.68 | not in 25-slot frame | 16x88 16x88 | +0, +0 | exact: cut whole region |

## 5. The assembled view

Files (x4, nearest-neighbour, 352x352):
- `data/work/gfx-frua-piece-geometry/trace_pane_x4.png`: the 31 blits, groups mapped to sets 5 / 8 / 1.
- `data/work/gfx-frua-piece-geometry/one_set5_pane_x4.png`: all groups mapped to set 5. It is **byte-identical** to the file
  above (`cmp`), because every visible pixel is owned by a group-0 blit (finding 7).

What I see (read from the PNG): a symmetric corridor. Stone side walls with brick courses converge from both edges toward
a centre. The far end is a stone band. A brown door with a dark frame sits centred over the lower middle of the band. The
areas outside the corridor show the flat grey background, since the sky and floor fills are not drawn. No overlapping or
displaced pieces are visible. This agrees with the [DOC] description of the Mac frame (symmetric stone corridor, centred
door). It does not prove the piece list, because the Mac screenshot itself is absent from this checkout
(`data/mac_3d_start_e.png` does not exist here).

## 6. PoR comparison: cut by crop, scale, or no counterpart

**Ladder match (facet 0, the plain wall).** FRUA depth k against PoR runs (claim 34; the widths match exactly):

| FRUA depth k | FRUA idx (near; far) | FRUA size | PoR run | PoR size | Height difference | Action |
|---|---|---|---|---|---|---|
| -1, 0 | 1, 2 | 8x8 | A / J | 8x16 | FRUA -8 | crop 8 rows (one cell) |
| 1, 2 | 3, 4 | 8x24 | B / C | 8x32 | FRUA -8 | crop 8 rows |
| 3 | 5 | 24x24 | D | 24x32 | FRUA -8 (set 6: 24x26) | crop 8 rows |
| 4, 5 | 6, 7 | 16x56 | E / F | 16x64 | FRUA -8 | crop 8 rows |
| 6 | 8 | 56x56 | G | 56x64 | FRUA -8 (set 6: 56x58) | crop 8 rows |
| 7, 8 | 9, 10 | 16x88 | H / I | 16x88 | none | exact: the whole region |

**Facets 1-4 (overlays and variants).** Their sizes are set-specific (finding 11). Under the maximum-over-sets rule every
one fits inside a PoR region of the same width class, so **no piece needs upscaling**. Most need a crop. About half have
a height that is not a multiple of 8 (e.g. 35, 43, 63), so the crop cuts through a PoR cell row. That is a sub-cell crop,
not a scale.

**Summary by action** (47 indices, maximum-over-sets rule; per-piece values are in the section 4 table):
- **Exact (the whole PoR region):** idx 9, 10, 19, 20, 37, 38, 46, 47 (16x88 maxima; the 16x88 classes H/I). Facet-0
  depths -1..6 need one 8-px row removed from the region. Facet-2 pieces at depths 7-8 (idx 28, 29) top out at 16x67
  over sets 1-8 (16x88 only in set 9, which is degenerate), so they are cut by 21 rows.
- **Crop, cutting a PoR cell row:** most facet 1-4 pieces whose height is not a multiple of 8.
- **Scaling:** none required with the claim 34 class table. This depends on those class sizes being right [ASSUME]. If
  PoR's real runs are shorter than claim 34 says, scaling would appear.
- **No PoR counterpart established:** the facet overlays (windows, braziers, fireplace; facets 1, 3 and 4 at the deeper
  slots). PoR's door tiles 40-42 and 50 (`docs/por-m2-first-view-analysis.md`) are the nearest candidate for the door;
  that is an [ASSUME]. The sky and floor fills and the flat cyan and brown cells are not DAX tiles (same doc, "NOT in any
  DAX file"). FRUA's shell fills (`boot.c:15700-15760`) therefore have no PoR tile source; both engines draw them.

## 7. Claims checked (gfx-greybox-wall-claims.md)

- **Claim 36** (PoR piece rectangles 8x16, 8x32, 24x32, 16x64, 56x64, 16x88): consistent with the claim 34 arithmetic.
  FRUA's widths match the same classes (section 6).
- **Claim 45** (48 pieces, 8-byte header, no single role table): partly answered. The role is the facet x depth grid in
  finding 3. The 8x8 (idx 1), 16x56 wedges (6, 7), 56x56 wall (8) and door (42) match the doc. The door's facet conflicts
  with `boot.c:12424-12428` (finding 8).
- **Claim 46** (FRUA view is an 88x88 hole): AGREES (finding 1).
- **Claim 47** (group = (w-1)/5, facet = (w-1)%5): AGREES with the fold at `boot.c:14752`. Whether FRUA facet i matches PoR
  slice i (claim 47's test P-3) is not settled by this task.
- **Claim 48** (PoR near side 16x88 vs FRUA near wedge 16x56 and near wall 56x56): CORRECTED (finding 6). FRUA has both
  16x88 (nearest depths) and 16x56 (depths 4-5). The "near" pieces in claim 48 are at different depths.

## 8. Assumptions and open items

- [ASSUME] the PoR claim 34 runs are the PoR piece rectangles. No PoR render was measured for this task.
- [ASSUME] FRUA's facet-0 ladder and PoR runs A-J correspond by size (identity is not shown).
- [ASSUME] PoR's COL/ROW bases are the same axis as FRUA's `top`/`left` deltas (finding 5).
- [ASSUME] the 25-slot blit list in `docs/mac-blit-trace-heirs-l5-standing.md` is a faithful Mac frame. That doc says the
  frame is not the standing start; its geometry is used here only as a placement test.
- Open: the wood-vs-stone question (finding 7). The trace-order render hides every group-1 piece. Either the draw order or
  the group-to-set mapping differs from the Mac.
- Open: the door piece (finding 8).
- Open: the converted `8X8DB.ctl` against the original `.TLB` (byte comparison not run; the `.TLB` is HLIB).
- Open: whether PoR's COL/ROW bases are X/Y as in FRUA (finding 5); and the 8012/8016 base at `boot.c:15476` (the placement
  formula does not depend on the base, because it uses absolute `top` and `left`).
