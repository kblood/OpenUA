# G-ART D5 (PLAN P, DOS test steps D5-2 and D5-3): the combat-room tiles (DUNGCOM) from Pool of Radiance
> Superseded on the palette question by gfx-d5b/d5c (`docs/gfx-d5b-dungcom-dos.md`, `docs/gfx-d5c-combat-palette.md`); the orc palette question was then settled by Q-D2 (`docs/gfx-q-d2-run.md`, U5 nopatch).

Status: **the PoR room tiles draw in DOS FRUA with PoR colours (OBSERVED, run C). A tile-by-tile match of 42 of 43
clean cells (OBSERVED, screen analysis). The corrected build (planar payload, EGA identity map, no root palette) is
built and tested statically but NOT run in DOS: the five window stops allowed for this task were used (section 8).**

Labels: OBSERVED = seen on a DOS screenshot (path given); MEAS = measured from a file or a PNG here; ASSUME = taken
without proof; HYPOTHESIS = not settled.

Tools: `tools/gfx_dungcom_pack.py` (builds the PoR tiles in FRUA form, the root palette, the markers and the probes),
`tools/gfx_dungcom_dos_compare.py` (tile-by-tile check of a DOSBox-X shot). Tests: `tests/test_gfx_dungcom_pack.py`
(24), `tests/test_gfx_dungcom_dos_compare.py` (7). Existing tests run with it: `tests/test_gfx_combat_pack.py` and
`tests/test_gfx_a4e_combat_palette.py` (43 passed together).

## 0. Result in one table

| Question | Answer | Label | Evidence |
|---|---|---|---|
| Is a per-id DUNGCOM file in the DESIGN folder read? | Yes, `DUNG1001.TLB` (8.3 name) | OBSERVED | run A, `frua-dos-shots/D5/A-12-combat.png` |
| Which set does the orc room ask for? | Set 1 (`DungCom1`) | OBSERVED | run A: 93.1% of the battlefield is entry 65 = the set-1 marker |
| Which palette does the room use? | The per-id file's own palette item (item 0); the root DUNGCOM palette is not used for the room | OBSERVED | runs B and C (sections 6.2, 6.3) |
| What is the tile payload layout? | 8 bpp, one index per byte, planar by 4: `byte[(x%4)*144 + y*6 + x//4]` | OBSERVED | run C band cell: 576 of 576 pixels match; 42/42 cells |
| Which FRUA item is which PoR tile? | item j = PoR tile j-1 for the items the room uses (4, 5, 6, 8, 9, 11, 14, 23) | OBSERVED | run C, 42 exact cells (section 6.3) |
| What colour does each index show? | 0 black, 7 (170,170,170), 8 (85,85,85), 15 white: the EGA standard | OBSERVED | run E (section 6.5) |
| Is the root DUNGCOM palette patch needed for tiles? | No (EGA identity). It is needed only by the orc (CPIC) | OBSERVED for the room; HYPOTHESIS for the orc (section 7) | runs B, C, E |
| Stock room pixels recoloured by the root patch | 0 (all five subs) | MEAS | `gfx-d5/pack4/report.json`, root_patch.changes |

## 1. The two sets (MEAS)

**PoR `DUNGCOM.DAX`**: one block (id 1), 7217 bytes = 17-byte header (height 24, width/8 3, item count 25) + 25 tiles
of 288 bytes. The tiles are 24x24, 4-bit chunky, high nibble first (the `frame17-tileset` candidate of
`tools/por_pic_decode.py`). Index census of all 25 tiles: 0 = 5403 px, 7 = 5712, 8 = 2669, 15 = 616; nothing else.
Tile 22 is all index 0.

**FRUA `DISK2\DUNGCOM.TLB`**: an HLIB master of five nested TILE sub-libraries (`DungCom1..5`), each with 27 items:
item 0 is a palette item (first entry 32, count 224, so entries 32..255), and items 1..26 are **26 tiles**. (The
earlier note "27 items = 25 tiles + 2 extra" in `docs/gfx-a8-other-classes.md` counted the palette; the real
difference is 26 FRUA tiles against 25 PoR tiles.) A tile item is an 8-byte header (height 24, 0, 0, width/4 = 6,
method 0x10) and 576 payload bytes. The sub-library round trip is byte-identical for all five subs (MEAS,
`test_real_stock_subs_round_trip_byte_identically`). Stock tile pixels of sub 1 use indices 0..61 (MEAS); no tile pixel of any sub uses 255 (MEAS).
Entries 32..63 and 255 differ between the five subs' palettes; entries 64..254 are equal in all five (MEAS).

## 2. D5-2: which set is read, and from where (OBSERVED, run A)

Run A design: the W1 orc design (`GEO010` 7b31086b, `PICF1235.TLB`, the orc picture of the A3 route) plus five
per-id markers `DUNG1001..DUNG1005.TLB` (tile items all one entry: set k = entry 65, 66, 68, 69, 71; those entries
are identical in all subs and unused by stock tiles). Root DUNGCOM stock. Route `R_A3_orc_fight_only` (25 keys, from
`data/work/gfx-T15b/keys/routes.json`) gave the orc picture and "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS." at 14,1
(`A-11-after-route.png`), then the combat (`A-12-combat.png`).

The battlefield (box 25,70 .. 360,470) is 93.1% one colour, (40,85,211). Entry 65 is (43,87,211) in the stock palette;
the VGA DAC keeps 6 bits, and (43,87,211) passes through 6 bits to (40,85,211) exactly (MEAS). So the room drew
`DUNG1001.TLB` (set 1, the set `DungCom1` is the default), and the other four markers were not requested.

Consequences: (a) the 8.3 per-id name `DUNG1nnn.TLB` works in DOS; (b) DOS reads a DungCom per-id file from the design
folder, as it does CPIC and PIC; (c) the orc room asks for set 1 (sets 2..5 not tested). `DUNGCOM1nnn.TLB` was not run:
an 11-character name cannot exist on a DOS FAT volume, so it was not a useful test.

## 3. The tile payload layout (OBSERVED, run C)

Run C (section 6.3) used per-id tile files written row-major: pixel (x,y) = payload[y*24 + x]. The screen did not show
the tile as written. Its bottom band cell (0,5) shows item 6 (the probe showed item 6 fills row 5 with one colour).
Its class counts match tile 5 exactly (black 227, grey 314, white 35), so the cell is a **permutation** of tile 5's
pixels (MEAS). A search over linear orders `(A*x + B*y) mod 576` found no match. The planar order
`byte[(x%4)*144 + y*6 + x//4]` (four planes of 24 rows x 6 bytes, `w4` = width/4 = 6) reproduces all 576 pixels of that
cell (MEAS, `tools/gfx_dungcom_pack.frua_payload`). With that read order, all 42 clean cells of run C match their PoR
tile exactly at the origin (23,70) (MEAS, section 6.3). The one unclean cell is at the cursor.

So each byte is one 8-bit index, but the bytes are ordered by plane. Two earlier readings were wrong: the row-major
ASSUME in the first version of `tools/gfx_dungcom_pack.py` (its file `pack2` is the run C file), and the "coherent
texture" check of the stock tiles, which only looked like texture because the scrambled order is still noise-like.

## 4. The palette the room uses (OBSERVED, runs B, C, E)

- Run B (per-id file with the stock palette item 0; root DUNGCOM = the P3 window patch + entry 255): the room
  showed the stock values of the per-id palette, not the patched root: entry 255 cyan (127,255,255), entry 228
  dark blue (39,15,127), entry 236 slate (31,71,87), with 70% cyan and 15% dark blue of the battlefield
  (`D5/B-03-combat.png`). The root patch had no visible effect on the room.
- Run C (per-id file with the P3 window written into its own palette item 0; root DUNGCOM stock): the room was
  black, light grey and white only (`D5/C-03-combat.png`). So **a per-id DUNGCOM design file commits its own item 0
  palette in DOS**. This differs from CPIC, where A4f found the design palette item ignored: the room library's
  item 0 is the palette the loader commits, and a CPIC leaf's item 0 is a picture bank.
- HYPOTHESIS: the same holds for every DungCom set (only set 1 was tested).

## 5. What the screen shows for each index (OBSERVED, run E, `D5/E-03-index-probe-combat.png`)

Probe E: per-id files where the room's items are solid one index each (items 23 -> 0, 6 -> 7, 11 -> 8, 5 -> 15, 4 -> 228,
14 -> 236, 8 -> 255, 9 -> 254), with the P3 window in the per-id palette item 0. Measured on the screen (exact RGB):

| Index | Shown as | Note |
|---|---|---|
| 0 | (0,0,0) black | the field (every cell of item 23) |
| 7 | (170,170,170) light grey | 100% of row 5 |
| 8 | (85,85,85) dark grey | 100% of row 6 |
| 15 | (255,255,255) white | 100% of cell (2,1) |
| 228 | (170,170,170) light grey | P3 window, written grey |
| 236 | (255,255,255) white | P3 window, written white |
| 254 | (0,0,170) | P3 window, written blue |
| 255 | (0,0,0) black | entry 255 written black by the patch |

So entries 0, 7, 8 and 15 are the EGA standard colours already in the combat screen palette (entries 0..31 are not in
any DUNGCOM palette item). The P3 map (PoR 0 -> entry 255, PoR 8 -> entry 0) is therefore **not** needed for tiles:
entry 0 is black, so PoR 8 (the dark grey stone) was shown black in run C. That is the difference seen in run C:
the room has no dark-grey pixel at all (`class_pixels_in_box`: 8 = 0).

## 6. The DOS runs (5 window stops; all messages sent before each stop)

Backups: `data\work\frua-dos-backup-D5a` (SAVE folders, `START.DAT`, the design folder, root `8X8DC`, `BACK`, `DUNGCOM`,
`CPIC`, `WILDCOM`; SHA-256 list in `SHA256SUMS.txt`). A stale run record (PID 24804, not running) was cleared with
`por_frua_dos.py stop` (no window was stopped). `prepare --replace` was not used (it would have restored the stock walls
from the install and deleted the cropped area-2 `8X8DC`); the design was placed by hand from a backed-up copy.

Key sequence (all runs): Space, Esc, `T E S T ENTER` (UA's own copy-protection prompt, not a PoR codeword), `P`
(Play the game), `A` + `DOWN DOWN ENTER`, `DOWN ENTER ESC` (adds TESTA and TESTB), `B` (begin adventuring; at 15,4),
the 25-key A3 route with `--pace-ms 500 --hold-ms 150`, `ENTER` (the orc picture at 14,1), `ENTER` (the combat).
Screenshots are in `data\work\frua-dos-shots\D5\`.

### 6.1 Run A (stop 1, PID 31936): the set id (D5-2)
Section 2. Stopped after the screenshot.

### 6.2 Run B (stop 2, PID 3920): the per-id palette is not the root palette
Per-id files = the P3-map tiles with the stock palette item 0; root DUNGCOM = the P3 window + 255 patch
(`data\work\gfx-d5\pack\palette\DUNGCOM.TLB`, sha 7b8866bd). Result section 4 (run B). Stopped.

### 6.3 Run C (stop 3, PID 1860): PoR colours, tile by tile
Per-id files = `data\work\gfx-d5\pack2\perid-tiles\DUNG1001..1005.TLB` (P3 map 0 -> 255, 8 -> 0; the P3 window in
palette item 0; the payload written **row-major**, which is why its screen is the planar reading of that payload).
Root DUNGCOM stock (`d3b1eaa7`). Shot `D5\C-03-combat.png`. Measured classes in the box: black 106,168 px, light grey
20,712, white 2,960, dark grey 0.

Tile by tile (`tools/gfx_dungcom_dos_compare.py --map p3 --written rowmajor`, JSON
`data\work\gfx-d5\compare\C-03-p3-rowmajor.json`): origin (23,70) on screen, 49 cells, 43 with no monster, cursor or text
pixel; **42 of 43 match a PoR tile exactly** (the 43rd is cell (0,0), under the mouse cursor, 94% match). The item of
each cell comes from the run D probe (section 6.4): the match is with item j = PoR tile j-1 for items 4, 5, 6, 8, 9,
11, 14 and 23 (42 cells, all exact under the planar read). The field is item 23 (= PoR tile 22, all black); row 5 is
item 6 (PoR tile 5), row 6 is item 11 (PoR tile 10).

The stone and dark grey of the room (PoR index 8) are black on this screen, as section 5 explains.

### 6.4 Run D (stop 4, PID 10872): which FRUA item each cell draws
Per-id files with each item solid one entry (`probe_sub`: item j = entry 63+j, palette item 0 gives each its own colour).
Every cell is one solid colour, so each cell draws one whole item. Map (`D-03-probe-cells.json`; `*` = a monster,
cursor or text overlaps the cell's sample):

```
row  col 0   1   2   3   4   5   6
 0   23*  5   4   14  23  23  23
 1   23  23   5   8   23  23  23
 2   23* 23* 23   9   23  23  23
 3   23  23* 23* 24* 23  23* 23
 4   23  23  23  23  23  23  23
 5    6   6   6   6   6   6   6
 6   11  11  11  11  11  11  11
```

Items 2, 3, 7, 10, 12, 13, 15..22, 25 and 26 are not drawn in this room (not tested). Item 26 (the FRUA-only tile,
stock in pack2 and pack4) is unseen; its use is unknown.

### 6.5 Run E (stop 5, PID 15048): what each index shows
Section 5. Per-id files with items 23, 6, 11, 5, 4, 14, 8, 9 solid at 0, 7, 8, 15, 228, 236, 255, 254.

After run E the base design was restored (`GEO010` 63ef63de, no per-id files, 30 flat files compared byte-for-byte with
the backup) and the root files were checked (below). A restore mistake happened once (a path error after a `rm`); it
was repaired from the backup and checked by `cmp`. The SAVE folder (14 files) is unchanged.

Final window: **PID 10484**, visible, the restored area-2 build (root `8X8DC` 38504021, `BACK` e3b8a926, `DUNGCOM` d3b1eaa7
(stock), `CPIC` 425db34d, `WILDCOM` 2845d29a; design `GEO010` 63ef63de; `START.DAT` e2c1edc5). Boot shot
`D5\F-00-final-boot.png`.

## 7. The static deliverable and its choices

- **Tile map (default `ega`)**: PoR index -> the same EGA entry (0 -> 0, 7 -> 7, 8 -> 8, 15 -> 15). OBSERVED for the
  screen colours (section 5); ASSUME that the PoR tile colours are the EGA standard (the same ASSUME as every other class).
- **Variant `p3`** (run C, reproducible): 0 -> 255 (black, written by the root or per-id palette), 8 -> 0, 7 -> 228,
  15 -> 236. Kept so run C can be regenerated; not the default.
- **Payload**: planar by 4 (section 3), `frua_payload()`; the inverse `frua_pixels()`.
- **Palette**: `ega` writes no palette (the room palette stays the stock item 0 of each per-id file, which does not touch
  entries 0..31 or the PoR colours). `p3` writes the P3 window into the per-id item 0.
- **Root `palette/DUNGCOM.TLB`**: the P3 window plus entry 255 black. Not needed for the room. It is still the palette the
  ORC (CPIC, A4e) reads from the root. MEAS: no stock room pixel (DungCom tiles, all five subs) uses the 14 entries, so
  the root patch recolours no room tile; it recolours 644 CPIC pixels in 83 pictures (`gfx-p3/run1/damage.json`).
- **Markers** (D5-2): `perid-markers/` (entries 65, 66, 68, 69, 71).

## 8. What is NOT done, and the next step

1. **A DOS run of the corrected build** (`data\work\gfx-d5\pack4\perid-tiles\DUNG1001..1005.TLB`, EGA identity, planar,
   root DUNGCOM stock). Expected, not observed: the room shows PoR black, light grey, dark grey (85) and white, tile by
   tile matching with `--map ega --written planar`. This needs a sixth window stop, which the five-stop limit forbids.
   To run it: `por_frua_dos.py stop` (the final window), copy the `pack4` tiles into `game\PORSLICE.DSN` (set 1 is
   enough), `start --visible`, the key sequence above, then `gfx_dungcom_dos_compare.py --map ega --written planar`.
2. Sets 2..5 are not requested by this room; their per-id read and PoR tiles are untested.
3. `DUNGCOM1nnn.TLB` (11 characters) cannot be a DOS name, so it was not run.
4. The orc (CPIC) probably has the same EGA question: PoR 8 (12% of the orc's pixels) is drawn black by the P3 swap rule
   0/8 -> 255/0 (HYPOTHESIS; not tested). `tools/gfx_p3_palette_plan.py` and A4e are NOT changed here.
5. PoR's own palette was not measured (ASSUME EGA).
6. Items 2, 3, 7, 10, 12, 13, 15..22, 25, 26 are not drawn in this room: their PoR match is ASSUME (identity order).
7. Earlier notes that this doc corrects: `docs/gfx-a8-other-classes.md` says DUNGCOM has "27 items, 25 PoR tiles, 2
   extra unexplained" (it is 26 tiles and a palette); the root-only palette claim (A4e) holds for CPIC but not for the
   DUNGCOM per-id file (section 4). No other doc was edited.

## 9. Files

- Tools: `tools/gfx_dungcom_pack.py` (build: `--variant ega|p3`; run `--out` under `data/`), `tools/gfx_dungcom_dos_compare.py`
  (`--map ega|p3`, `--written planar|rowmajor`).
- Tests: `tests/test_gfx_dungcom_pack.py` (24, real-data tests skip without the env), `tests/test_gfx_dungcom_dos_compare.py` (7).
- Outputs (git-ignored): `data\work\gfx-d5\pack` (first build, P3 map, stock palette in per-id files; run A markers),
  `pack2` (run C files), `pack3` (probe), `pack4` (EGA identity, planar: the corrected build, not run),
  `probe-E`, `design-A..E`, `compare\C-03-p3-rowmajor.json`, `compare\D-03-probe-cells.json`.
- Screenshots: `data\work\frua-dos-shots\D5\` (A-00 .. A-12, B-01..B-03, C-02..C-03, D-03, E-03, F-00).
- Backup: `data\work\frua-dos-backup-D5a\` (SHA256SUMS.txt lists 108 files).
