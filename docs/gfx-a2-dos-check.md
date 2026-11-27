# G-ART A2: DOS FRUA check of the PoR wall sets, and PoR sky and floor

**Status: A2 partial, 2026-11-27. `playable: false`.** Scope: the area-2 slice (PORSLICE.DSN) run in the
ORIGINAL DOS "Unlimited Adventures" in our isolated work copy. Nothing under the retail install or the PoR
install was written or run. No PoR codeword was typed (UA protection answered with `test`).
Plan: [por-conversion-plan.md](por-conversion-plan.md) (GOAL G-ART, milestone A2). Prior: [gfx-wallset-build.md](gfx-wallset-build.md).

Labels: **OBSERVED (file)** = read from a file or a screenshot; **OBSERVED (screen)** = seen in a DOSBox-X
screenshot (PNG path given); **HYPOTHESIS** = not established.

## 1. What was built

| step | tool | output (git-ignored, under `data/`) |
|---|---|---|
| DOS wall master, sets 14-16 replaced | `tools/gfx_dos_tlb.py` | `data/work/gfx-a2/8X8DC.TLB` (233,638 bytes; stock 231,606) |
| DOS backdrop, id 8 sky and floor recoloured | `tools/gfx_dos_backdrop.py` | `data/work/gfx-a2/BACK.TLB` (= `BACK-floor57.TLB`, in use); `BACK-floor71.TLB` (first pass) |
| area-2 manifest from A1 | (copy) | `data/work/gfx-a2/manifests/` (round-2 manifests, `area-2.json` = A1 `manifest.json`) |
| slice | `tools/por_slice_build.py --wall-manifests data/work/gfx-a2/manifests --door1-passability 0` | `data/work/por-slice/run-por-art/final/PORSLICE.DSN/` (30 files; console `run-por-art-console.txt`, verdict pass) |

`--frua-install` was `G:/Games/Unlimited Adventures` (read only). Stock comparison was `data/work/gfx-a2/backup/`.

### 1.1 DOS wall master (`gfx_dos_tlb.py`)

OBSERVED (file): `DISK2/8X8DC.TLB` is an HLIB master (magic 1, tag HLIB) with a set-id table at ptr[0]:
ids 10..16 at pointer-# 1..7 (`(10,1) ... (16,7)`). Each set is an HLIB TILE leaf with a 37-entry palette
(first colour 32) and 47 pieces, drawing method 21 (0x15), size 24-38 KB.

OBSERVED (file): `art_convert.convert` round-trips the stock file DOS -> GLIB -> DOS **byte-identical**
(231,606 bytes), so the writer is lossless for the untouched entries.

The writer replaces the entry of each named id, rebuilds the pointer list and EOF, copies the id table and
every other set byte for byte, and verifies by read-back: untouched sets identical; each replaced set
decodes to 48 items with the same geometry and pixels as its GLIB source (`wall_extract.piece`). Sets 10-13
are unchanged; sets 14, 15, 16 are the A1 per-id sets 1014/1015/1016 (groups 1-3). Palette: first colour 32,
37 entries (same as the stock palette shape).

### 1.2 Area-2 binding

OBSERVED (file): the A1 manifest is `wall_bindings` identity 1..15 plus `art_sets` [14, 15, 16], no
`door_bindings`. The round-2 area-2 manifest was `art_sets` [5, 13, 16] with `door_bindings`. The brief asked for
A1's manifest for area 2; that is what was used. Consequence (HYPOTHESIS): door edges now take the identity
nibble (door flag 1 with nibble n shows PoR slot n) instead of the round-2 door choice.

OBSERVED (file, parsed with `tools/geo.py`): `GEO008.DAT` and `GEO010.DAT` in `run-por-art` have art sets
`[14, 15, 16]` in HDR[4..6]; `GEO005.DAT` (area 1 round-2 manifest) has `[5, 10, 13]`; the HDR tail
(`1, 8, 1, 36, 3, 1, 1`) is unchanged.

Side effect (OBSERVED file, not walked): area 8's manifest uses set 16, so any area-8 wall nibble that
resolves to set 16 now draws A1 art.

## 2. DOS run

Work area: `data/work/frua-dos/` (game copy). Design: `game/PORSLICE.DSN` (= run-por-art). The main menu showed
`CURRENT GAME DESIGN: PORSLICE.DSN`. Keys (all sent with `por_frua_dos keys`): space, space, esc (credits to
the rule book), `t e s t enter` (protection, arbitrary word), `p` (play), `a` (add), `esc`, `a`, `a`
(add GENA), `esc`, `esc`, `b` (begin adventuring). Start: 15,4 facing W. `up` moved to 14,4 facing W.
`right` = clockwise turn (W -> N -> E -> S -> W, read from the compass glyph).

Work-copy swap order (OBSERVED, sha256 checked): `prepare --replace` rebuilt `game\` from the install, so
the spliced `8X8DC.TLB` was copied in **after** the prepare (the stock file is backed up to
`data/work/gfx-a2/backup/8X8DC.TLB.stock`). `BACK.TLB` was swapped the same way (stock backed up to
`data/work/gfx-a2/backup/BACK.TLB.stock`). The game caches the loaded backdrop, so each backdrop change needed a
window restart (see section 4).

SAVE: 18 files (HEIRS 2, PORSLICE 14, TUTORIAL 2). Backups before each stop, hashes equal: `data/work/frua-dos-backup-T14c`
(before the first stop), `-r2` (second stop), `-r3` (third stop).

## 3. Ceiling and floor: what draws them

OBSERVED (screen, `data/work/frua-dos-shots/T14c/12-*.png`, `13-*.png`, `14-*.png`, stock backdrop):
the sky and floor at 14,4 are a gold beam ceiling over a grey stone floor.

OBSERVED (file): the 19 stock backdrop pictures in `DISK2/BACK.TLB` (ids 1..13 and 32..37; each 88x88; palette
window 144..175) rendered as a sheet: `data/work/gfx-a2/compare/back-tlb-stock-sheet.png`. The gold-beam over
grey-brick picture is **id 8**.

HYPOTHESIS, from source/doc (`docs/dungeon-view-wall.md`, `load_backdrop` boot.c:13322, `L6ea2`): the view's
sky/floor come from the backdrop picture chosen by zone (`ds[8+zone]`), loaded as `back1<id>`; the night nudge moves
only ids >= 32. Night is not the cause here (the clock reads 12:01 AM and id 8 < 32).

OBSERVED (screen, after the change, section 4): changing the palette entries 144/145 and the top and bottom rows
of picture 8 changed the sky and floor at 14,4 facing W and S. So picture 8 is the picture drawn there. (Which
other areas or zones draw id 8: not checked.)

The ceiling and floor are not wall pieces: `gfx-frua-piece-geometry.md:74` lists the sky, ceiling and floor
fills as not drawn by its piece renderer (`boot.c:15700-15760`), and the A1 wall sets carry no ceiling or floor.

### 3.1 PoR colours (OBSERVED file, real pixels)

Read from `data/work/por-shots/turn1.png` (14,4 S, PoR's own screen) with PIL:

| region | RGB | EGA index (standard) |
|---|---|---|
| ceiling | (85, 255, 255) | 11 light cyan |
| floor | (170, 85, 0) | 6 brown |
| walls | (170, 170, 170) | 7 light grey |
| wall edge lines | (0, 170, 170) | 3 cyan |

So the PoR ceiling is light cyan, not cyan; the earlier "EGA stand-in" caveat for the wall colours is consistent
with these being the real on-screen colours.

### 3.2 The change (`gfx_dos_backdrop.py`)

Picture 8 keeps its geometry. Palette entry 144 (sky) = (85,255,255), 145 (floor) = (170,85,0). Pixel rows 0..16
are 144; rows 57..87 are 145 (v3, in use); rows 17..56 keep the stock pixels. Other 18 pictures byte-identical
(verified by read-back).

Row bounds are a HYPOTHESIS. Scale: the DOS pane is about 215 px tall for 88 rows (about 2.44 px per row). The
cyan band's bottom edge at pane y~147 (17 rows) is where the far wall meets the ceiling, both in PoR and in DOS.
The floor start is the far-wall base in DOS (pane y~247, row ~57). A first pass with the floor at row 71
(`BACK-floor71.TLB`, screenshots 16-17) left a grey brick strip between the far wall base and the brown.

## 4. Screens

All PNGs are under `C:\Modding\OpenUA\data\work\frua-dos-shots\T14c\` unless said otherwise.

| file | what | label |
|---|---|---|
| `12-at-14-4-facing-S.png` | mislabelled: this is facing **E** (compass E) | OBSERVED (screen) |
| `13-after-right3.png` | 14,4 facing **S**, stock backdrop 8, A1 walls | OBSERVED (screen) |
| `14-at-14-4-facing-W.png` | 14,4 facing **W**, stock backdrop 8, A1 walls | OBSERVED (screen) |
| `16-r2-at-14-4-facing-W.png` | 14,4 W, backdrop floor row 71 | OBSERVED (screen) |
| `17-r2-at-14-4-facing-S.png` | 14,4 S, backdrop floor row 71 | OBSERVED (screen) |
| `19-v3-at-14-4-facing-W.png` | 14,4 W, backdrop floor row 57 (in use) | OBSERVED (screen) |
| `20-v3-at-14-4-facing-S.png` | 14,4 S, backdrop floor row 57 (in use) | OBSERVED (screen) |

Comparisons (PIL crops of the 3-D pane; PoR pane y 97-277, DOS pane y 107-322, x 56-234):

- `data/work/gfx-a2/compare/side-by-side-14-4-v3.png`: top row PoR `turn1.png` (S) | DOS `20` (S);
  bottom row PoR `step1.png` (W) | DOS `19` (W).
- `data/work/gfx-a2/compare/corridor-and-door-dos-v3.png`: DOS corridor (`19`, W) | DOS door edge (`20`, S, 2x crop).
- `data/work/gfx-a2/compare/side-by-side-14-4.png` (the v1 pair, stock backdrop) and `corridor-and-door-dos.png`.

What the screens show, compared with PoR (OBSERVED, screen; not claimed as parity):

- Walls: flat light grey with thin cyan edge lines, as in PoR (the A1 art is on screen; the round-2 stone and brick
  is gone at 14,4). Colour match by eye.
- Ceiling: cyan band across the opening, in the position of the PoR band. But in DOS it is a rectangle
  between the near side walls, not PoR's full-width trapezoid.
- Floor: brown under the far door and in the middle; PoR's floor is a full perspective trapezoid across the
  whole pane. DOS shows brown only inside the wall outline.
- Black areas: solid black triangles at both sides at mid-height in both S and W (`19`, `20`). PoR has grey
  walls there. Not explained (HYPOTHESIS: side pieces with no PoR source drawn as transparent; not checked).
- Door: a wooden door at the far end of the S view, as in PoR's `turn1.png`.

## 5. Not checked (blockers and gaps)

1. Facets 2-4 far-cap behaviour: no slot in facets 2-4 was looked at. Not observed.
2. Door passability through the door: not walked through. Door-edge observation is the still image only.
3. Other areas: only area 2 at 14,4 was viewed. Area 8 uses set 16 (A1 art now) and any zone with backdrop id 8 changed
   too. Not viewed.
4. Real PoR palette RGB for walls: the capture gives it (section 3.1); the TLB palette still uses the EGA stand-in
   (`EGA_STANDARD_PALETTE`) for the wall sets. Not changed.
5. Engine change: none. The DOS binary is unchanged; the two levers are data (`8X8DC.TLB`, `BACK.TLB`) in the
   work copy only. Nothing under `src/` changed.
6. Retail: nothing written. The retail DISK2 is only read by the tests.

## 6. Tests

`tests/test_gfx_dos_tlb.py` (8) and `tests/test_gfx_dos_backdrop.py` (9): 17 passed, 0 skipped, one run,
`OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`. Real-data tests
read the retail DISK2 files read-only; output tests write under `tmp_path` only.
