# FRUA first-person view assembler (TASK C0)

**Status: VALIDATOR TOOL, 2026-11-24. Records no port result. `playable: false`, `tier_c: not-run`.**
Tool: `tools/gfx_view_assemble.py`. Tests: `tests/test_gfx_view_assemble.py` (24 pass; the real-data test
runs because `data/work/por-openua-areatest-20261117a/8X8DB.ctl` is present). Plan: [gfx-port-plan.md](gfx-port-plan.md).
Geometry: [gfx-frua-piece-geometry.md](gfx-frua-piece-geometry.md). No emulator, no commit, no engine source edited.

## What it does

- `Piece` (height, y/x bearing, width, flags, pixel bytes), `Piece.from_bytes` / `to_bytes`. Same byte layout as
  `wall_extract.piece` and `gfx_glib_writer.encode_piece`.
- `load_set(ctl, n)`: set `n` is the 1-based top-level GLIB entry (entry 0 is the table, not a set, as the geometry
  doc says). `set_palette(ctl, n)`: item 0 as a 256-entry table.
- `place(pane, piece, top, left)`: one blit, clipped to the pane hole.
- `corridor_blits()`: the documented 25-slot frame, 31 blits (see the gap list below).
- `assemble_view(pieces, walls, blits)`: composes the 88x88 pane. `walls` is a set of (facet, depth) pairs; `None`
  keeps every blit.
- `to_png(pane, palette, scale)`: stdlib only (zlib + struct). `palette` is `None`/`'gray'` (v*4 ramp, as
  `wall_extract --gray`), `'ega'` (standard IBM 16-colour table), or a sequence of RGB triples by piece byte.
  Undrawn pixels are dark grey (48,48,48), which is not a FRUA colour.
- CLI: `python3 tools/gfx_view_assemble.py --ctl FILE --set N --out DIR [--palette set|gray|ega] [--scale 4] [--front-depth 6]`.
  Writes `corridor_setN.png` and `front_setN_dD.png`.

## Placement chain (re-checked against src/engine/boot.c, 2026-11-24)

| Stage | Line | Quoted / what it does |
|---|---|---|
| Pane hole | `boot.c:15520` | `const short VL = 24, VT = 24, VR = 112, VB = 112;` |
| Clip | `boot.c:12517-12522` (`cw_view_clip`), blit test `boot.c:14130` (FRUA_TILEPX path) and `boot.c:14160ff` (default) | `dx < clip_l || dx >= clip_r` skips: [24,112) on both axes |
| jt1135 | `boot.c:8827-8835` | `v > 6000 ? (v-8000)*scale : v`; `scale = (g_a5_2347 == 0) ? 3 : 2` (`boot.c:8829`) |
| Arg swap | `boot.c:14659` | `l309c_tile(page, left, top, handle, idx);`: jt114's `left` arrives as the first (`top`) parameter |
| Origin | `boot.c:14083` | `jt1135(top, left, &sy, &sx);` (parameter names inside `l309c_tile`) |
| Origin | `boot.c:14098` | `x0 = (short)(sx - xbear), y0 = (short)(sy - ybear);` |
| Transparency | `boot.c:14094-14122` | byte 255 skipped (`if (v == 255) continue;` in the FRUA_TILEPX path; the default path folds it into a LUT) |

Net: for a blit with jt114 arguments `(top, left)`, `X0 = jt1135(top) - xbear` and `Y0 = jt1135(left) - ybear`,
pixel (r, c) at `(X0+c, Y0+r)`, later blits overwrite earlier ones. `piece_origin` implements this and the test
`test_origin_matches_geometry_doc_idx30_example` reproduces the geometry doc's `Y0 = 66` (idx 30, left 8032, ybear -2).

Layout words `boot.c:11958-11975`: the comment there lists the 22 words -12240..-12198 as
5,4,6,4,2,7,2,0,9,5, 4,3,3,3,1,1,1,0,0,4, 0,0 (it says they are loaded from DATA, not hard-coded). Those are the
deltas that `jt199`/`l5b42` turn into the `top`/`left` of each slot. The tool does not re-derive slots from them;
it takes the recorded blit tuples (below).

## Blit list: where it comes from

The only full blit list in the repo is `docs/mac-blit-trace-heirs-l5-standing.md`: 25 slots, 31 blits, transcribed
into `_TRACE25`. Per the source table: a JT114 tuple is (top, left); a JT999 tuple is written (left, top) and stored
here as (top, left). The blit `left` is the slot `left` + 4, which matches `jt200`'s step at `boot.c:14777-14780`.
Group = the number of 5s removed from the raw code (`boot.c:14752-14755`), which reproduces the doc's histogram
{0:7, 1:15, 2:3} by slot.

Facet and depth per blit: near blits use `idx -> (facet, depth)` with base `(2,12,21,30,39)` (geometry doc
finding 3). Far blits use depth = idx - 2 and facet = folded code - 1.

## Gaps and places I could not follow the docs or source exactly

1. **No empty-corridor blit list exists in the docs.** The 25-slot frame is explicitly NOT the standing start
   (`mac-blit-trace-heirs-l5-standing.md`, header). The doc says the port emits 16 slots at (10,8,E), and no doc
   transcribes that list. So `corridor_blits()` returns the 25-slot frame, not an empty corridor with a front wall at
   depth d. I did not invent one. The "front wall at depth d" CLI render is the subset of the 31 blits with
   depth == d.
2. **Facets are not front/left/right.** The geometry doc calls facet 0 "the plain wall" and facets 1-4 overlays or
   variants. It never maps a facet to a side. `walls` is therefore keyed by (facet, depth), not by side.
3. **Wrap slots.** Indices 20, 29 and 38 are listed under two facets in the geometry doc. The tool resolves them to
   the higher facet with k = -1. Blits with sub-wrap (for example trace slot 1, raw code 9, sub 9) carry facet 0 and
   idx 1 from the wrap at `boot.c:14763-14766`; the tool follows the idx, not the raw code, for near blits.
4. **jt1135 scale.** The geometry doc says scale 2 "in play". Source (`boot.c:8829`) makes it depend on
   `g_a5_2347`. The tool defaults to 2 and takes it as a parameter; I did not check the runtime value of `g_a5_2347`.
5. **Palette disagreement.** `wall_extract.py`'s docstring says the piece bytes are direct indices into a shared
   dungeon palette (stone at ~41..60). `boot.c:14100-14123` (`off = v - 32`, rebase into the set's band) and the
   geometry doc say the bytes are 32-based into the set's own item-0 table. The tool's `set_palette` follows the
   geometry doc. The set 5 render looks like stone and a brown door under that mapping, but there is no Mac
   screenshot in this checkout (`data/mac_3d_start_e.png` is absent) to confirm it.
6. **Dead offset.** `g_cwf_ox = 20, g_cwf_oy = 44` (`boot.c:15531`) are set but never read in the source (grep). The
   tool does not apply them. The comment at `boot.c:15518-15519` says they slide the view into the hole, so the
   engine's placement may differ from this model if they are ever read.
7. **Group-to-set mapping.** The corridor render draws every group from the one set requested (the geometry doc's
   `one_set5` method, which it found byte-identical to the mixed mapping). The doc's own mapping is group 0 = set 5,
   group 1 = set 8, group 2 = set 1; `assemble_view` accepts a dict {group: pieces} for that.
8. **EGA table.** The 16-colour table in `tools/gfx_view_assemble.py` is the standard IBM EGA default. It comes
   from memory, not from a repo document.
9. **Set numbering.** `--set N` is the 1-based top-level entry, the numbering the geometry doc uses. The
   `wall_extract.py` CLI prints entry indices starting at 0 (the table), so its "set 5" is the same entry.

## Real-data check (set 5, 8X8DB.ctl)

- Set 5 idx 42 is 24x17 with ybear -7, which matches the geometry table. Item 0 has first_col 32 and 37 colours.
- `corridor_set5.png` (x4): a symmetric stone corridor, converging toward a centre band, with a brown door
  centred low in the band. Undrawn corners are the grey background (the doc says the sky and floor fills are
  not drawn, so this is expected). This matches the geometry doc's section 5 description.
- `front_set5_d6.png` (depth 6): only the two 56x56 far-end side pieces (idx 8, slots 23-24). The 25-slot frame
  has no front-facing piece at depth 6 or deeper, so the centre band in the corridor render is not a depth-6 piece.
- `front_set5_d0.png` (depth 0): five 8x8 near tiles. Little to see.

## Not done

- No engine change, no Mac comparison (the screenshot is absent), no emulator run, no commit.
- Facet-to-side mapping, the empty-corridor list and the runtime value of `g_a5_2347` are open (gaps 1, 2, 4).
