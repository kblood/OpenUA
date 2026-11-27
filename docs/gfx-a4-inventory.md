# G-ART A4a: graphics inventory of the converted PoR module

**Status: STATIC INVENTORY, 2026-11-27. Read only. `playable: false`, `tier_c: not-run`. Nothing was run in DOS, Hatari or DOSBox-X, and no window was stopped.**

Tool: `tools/gfx_a4_inventory.py`. Tests: `tests/test_gfx_a4_inventory.py` (17 passed, including the real-install test, which ran). Outputs (git-ignored): `data/work/gfx-a4/inventory/inventory.json` and `inventory.md`.

Labels: **MEAS** = read from a file in this run. **ASSUME** = a stated reading this run does not check. **UNKNOWN** = not established; the next step says how to settle it.

## 0. Answer in brief

1. **The converted module carries no art of its own.** `data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN` holds 30 files: `GAME001.DAT` and 29 `GEO*.DAT` (MEAS, `inventory.md` section 3). Every picture, wall, sprite and backdrop the player sees comes from the FRUA root, or from the one-off root copies that the DOS work copy has in `data/work/frua-dos/game/DISK2/`.
2. **Five classes matter most (priority order in section 2):** the 3-D backdrop (BACK), the walls still on stock art, combat monster pictures, event pictures, and portraits.
3. **The backdrop is the largest gap nobody listed.** It is on screen at every step. The DOS work copy's `BACK.TLB` is a *recoloured stock picture* (picture 8, `tools/gfx_dos_backdrop.py`, `docs/gfx-a2-dos-check.md:16`), not PoR art (MEAS from the doc; the PoR source is UNKNOWN).
4. **Design-local art in DOS is UNKNOWN.** Every DOS measurement so far replaced root files in the work copy. No run has put a `.TLB` into a design folder and watched whether DOS FRUA reads it.
5. **Items 6-10 are FRUA's or not module content:** item icons (no PoR icon source yet), title and ending, the dungeon and wilderness combat backdrops, monster stats (records, not pictures), and the font, frame, compass and buttons, which are FRUA engine art (section 4).

## 1. PoR side: what the install holds (MEAS, `POOLRAD`)

Block counts are TOC entries of each DAX file, read with the container check (contiguous chain, data section ends at EOF). Every class with a count in `docs/gfx-picture-decode-check.md` agrees with the live count. No DAX file failed the container check.

| class | DAX files | TOC blocks | agrees with note | note |
|---|---:|---:|---|---|
| 8X8D (wall tiles) | 8 | 45 | not in note | `por_8x8d.py`: 44 of 45 blocks ok (`docs/por-8x8d-blocks.md`) |
| WALLDEF (wall tile ids) | 8 | 38 | not in note | census only (`tools/por_walls.py`) |
| PIC (event pictures) | 8 | 92 | yes | 88x88 frame 0 in every block |
| CPIC (combat pictures) | 8 | 218 | yes | 24x24, 24x48, 48x24, 48x48 |
| HEAD (portraits) | 8 | 63 | yes | `HEAD3` viewed: recognisable faces |
| CHEAD (small portraits) | 1 | 56 | yes | too small to judge |
| BODY (portraits) | 8 | 46 | yes | `BODY1` viewed: three torsos |
| CBODY (body icons) | 1 | 128 | yes | plain EGA, not Gateway format |
| SPRIT (sprites) | 8 | 88 | yes | multi-frame (`anim-plain`) |
| COMSPR (combat sprites) | 1 | 26 | yes | icons: swords, arrows, bolts |
| ICON | 1 | 6 | yes | too small to judge |
| ITEM1-8 (item text) | 8 | 46 | yes | not images: 0 decode, as expected |
| BACPAC (backdrop) | 1 | 1 | yes | one block; seams unchecked |
| SQRPACI | 1 | 2 | yes | looks like noise (wrong stride) |
| TITLE | 1 | 2 | yes | legible |
| FINAL5 (ending) | 1 | 8 | yes | 5 of 8 blocks match |
| DUNGCOM / WILDCOM / RANDCOM | 1 each | 1 each | not in note | framing only |
| MON*CHA / ITM / SPC (monster records) | 22 | 319 | not in note | records, not pictures |

## 2. Inventory by class, in priority order

Priority is how often the player sees the graphic. The user's examples were event pictures, combat, portraits and item icons; the backdrop and the walls are on screen at every step, so they rank first. This ordering is my reading and the user should confirm it.

| rank | class | player sees | FRUA supplies today (MEAS root file) | PoR source (blocks) | converter and status | palette | frame limit | design-replaceable | next step | verify on which DOS screen |
|---:|---|---|---|---|---|---|---|---|---|---|
| 1 | **3-D backdrop (BACK)** | every step: sky and floor behind the walls | `DISK2/BACK.TLB`: stock picture 8, recoloured in the work copy | BACPAC (1) | none for BACK; `frame17-tileset` candidate; plausible, seams unchecked | UNKNOWN (EGA default assumed) | one 88x88 picture | ASSUME yes (OpenUA `ua_open_art`); UNKNOWN in DOS; the game caches the backdrop | Find which PoR block draws the sky and floor; compare BACPAC pixels with a PoR 3-D shot | 3-D view at a fixed cell (14,4 facing S, as in A2), against the PoR shot |
| 2 | **3-D walls, still stock** (areas 5, 7; doors; full-size gaps) | every step: wall faces | `DISK2/8X8DB.TLB`, `8X8DC.TLB` (stock); the work copy has PoR sets for areas 1,2,3,4,6,8 | 8X8D (45), WALLDEF (38) | `gfx_wall_set`, `gfx_wallset_build --fullsize`; 96-100% at 3 cells in six areas (T14.22) | `32+slot`; colour 13 transparent SUPPORTED (T2); RGB HYPOTHESIS | not a frame class | ASSUME yes (design `8X8DB.CTL`, ADR-0011); the DOS test used root files | Find the WALLDEF/8X8D tiles for areas 5 and 7; measure one of them in DOS | 3-D view at a measured cell, as in `gfx_a3e_cell_map` |
| 3 | **Combat monsters** (battlefield CPIC, monster body CBODY, COMSPR, SPRIT) | every fight | `DISK2/CPIC.TLB`, `COMSPR.TLB`, `SPRIT.TLB`; `DISK3/CBODY.TLB`; monster records `DISK2/MONST.GLB` | CPIC (218), SPRIT (88), COMSPR (26), CBODY (128) | `gfx_cpic_convert` (PC2): 218 converted, frame 0 only; COMSPR and SPRIT not converted | CPIC swap 0<->8 SUPPORTED on one picture; CLUT window UNKNOWN (32..47 vs DOS root 144..255); SPRIT and COMSPR UNKNOWN | frame 0 only for CPIC | ASSUME yes for `.CTL`; monster stats via design `MONSTnnn.DAT` | Decide the CPIC window and the opaque or keyed flag on one combat frame; convert COMSPR and frame 0 of SPRIT | DOS combat screen, against `data/work/por-text/ev-t228p/shots/abnormal-01-after-e3.png` (sprite at 56,56) |
| 4 | **Event pictures** (left pane of event screens; town events) | per event | `DISK2/PICA..PICF.TLB` (by id band); `BIGPIC.TLB`, `BIGPIX.TLB` | PIC (92) | `gfx_pic_convert` (PC1): 88x88 frame 0, all 92 blocks; identity palette 32+i SUPPORTED on 58 shots | `32+i` identity SUPPORTED; RGB HYPOTHESIS | frame 0 only; frame order INCONCLUSIVE (`gfx-pic-frame-check`) | ASSUME yes (per-id `PICA..F.CTL`); UNKNOWN in DOS | Bind one event to one PIC block (`por-event-picture-match`: INCONCLUSIVE); set that id in one converted event | the DOS event screen, against its PoR after-shot |
| 5 | **Portraits** (HEAD, CHEAD, BODY) | character sheets, party screen | no HEAD, CHEAD or BODY library in the FRUA root; `DISK3/CBODY.TLB` is the only body library | HEAD (63), CHEAD (56), BODY (46) | none; visual check only | UNKNOWN (`gfx-palette-model` 2.4) | one picture per block | UNKNOWN: FRUA's portrait library is not identified (`gfx-frua-portrait-targets`, CHEAD branch open) | Find where FRUA draws the paper doll and which file it reads; take one PoR character-sheet shot for the palette test | DOS character sheet, against a PoR character-sheet shot (none yet) |
| 6 | Item icons | inventory and shops | `DISK1/ITEM.DAT`, `ITEMS.DAT` (records); no ICON library in the root | ICON (6); ITEM1-8 are text | none | UNKNOWN | n/a | UNKNOWN | Find where FRUA draws item icons; ICON is the first candidate | DOS inventory screen (none yet) |
| 7 | Title and ending | once | `DISK1/TITLE.TLB`; no ending library in the root | TITLE (2), FINAL5 (8) | none | UNKNOWN | one picture | ASSUME yes (`ua_open_art`); UNKNOWN in DOS | Capture the PoR title (T1); decode the 3 unmatched FINAL5 blocks | DOS title screen (none yet) |
| 8 | Dungeon and wilderness combat backdrops | the combat backdrop | `DISK2/DUNGCOM.TLB`, `WILDCOM.TLB`; no RANDCOM in the root | DUNGCOM, WILDCOM, RANDCOM (1 each) | framing only | UNKNOWN | tileset | ASSUME yes; UNKNOWN in DOS | Check the tile size against the 24x24 Greybox figure | DOS dungeon combat (none yet) |
| 9 | Monster stats (records) | names, HP, attacks | `DISK2/MONST.GLB` (ORC = item 3, KOBOLD = item 1 in the slice) | MON*CHA, ITM, SPC (319) | records decoded; PoR stats not used | n/a | n/a | ASSUME yes (design `MONSTnnn.DAT`) | Decide whether PoR stats replace `MONST.GLB` in a design (a stats change, not art) | DOS fight HP and attacks against the PoR record |
| 10 | Font, frame, compass, buttons, menus | every screen | `DISK1/GAME.FON`, `ALWAYS.TLB`; `DISK3/FRAME.TLB`, `MENU.TLB`, `GEN.TLB` | PoR font is 8X8D block 201 (177 glyphs; Greybox reads it, OpenUA rejects it) | not module content | n/a | n/a | UNKNOWN (engine chrome) | None for the module; see section 4 | n/a |

**Top five and the next step for each:**

1. **3-D backdrop.** Identify the PoR block for the sky and floor, then replace `BACK.TLB` in the work copy with it. Verify on the 3-D view at 14,4 facing S.
2. **Remaining walls.** Find the tiles for areas 5 and 7, then measure one area in DOS, using the same cells as `gfx_a3e_cell_map`.
3. **Combat monsters.** Settle the CPIC window and the opaque or keyed flag on one combat frame; convert COMSPR; take frame 0 of SPRIT. Verify on a DOS combat screen.
4. **Event pictures.** Bind one event to one PIC block (the operand test in `docs/por-event-picture-match.md` is INCONCLUSIVE), then check it on that event's DOS screen.
5. **Portraits.** Find which library FRUA's paper doll reads (the CHEAD branch of `boot.c` is open), then take a PoR character-sheet shot for the palette test.

## 3. What the module shows now (MEAS)

- **Design folder:** no art file. `PORSLICE.DSN` has `GAME001.DAT` and GEO files only (`inventory.md` section 3).
- **Encounters:** 2 events (ORC x4, KOBOLD x12). The encounter JSON has no picture field. Its sibling report says "picture = 0, so no monster picture is bound to the event" (`encounters/encounter-events.md`). The monsters are FRUA `MONST.GLB` records.
- **Transitions:** 2 passages. Their sibling report says "picture (ev[6]) 0", so no picture is bound.
- **Items, portraits, titles, backdrops:** the module converter does not carry them (`docs/por-wall-art-delivery.md`, not-converted list).

## 4. What a design cannot replace (ASSUME unless marked)

These are FRUA's engine and UI art. They are not module content, so a PoR module does not replace them, by the G-ART rule:

- **Play-screen frame, compass rose** (`DISK3/FRAME.TLB`, the 3 plates and surround; the compass rose is part of the play-screen chrome, `docs/amiga-hud-wall.md`).
- **Buttons, menus, general chrome** (`DISK1/ALWAYS.TLB`, `DISK3/MENU.TLB`, `DISK3/GEN.TLB`).
- **Font** (`DISK1/GAME.FON`, 1152 bytes, MEAS). PoR's font (8X8D block 201) is a different question. It is not converted, and the module's text is FRUA's strings (`STRG.GLB`, `STRG001.DAT`).

`ua_open_art` would look at a design first for FRAME, ALWAYS and MENU (`docs/gfx-frua-target-formats.md` A8). So the OpenUA engine could take design files for them. Whether DOS FRUA does is UNKNOWN, and the user's rule says these stay FRUA's.

## 5. Palette per class (EGA16 to FRUA CLUT, `docs/gfx-palette-model.md` section 2.7)

| class | PoR index source | FRUA window | status |
|---|---|---|---|
| walls (8X8D) | IBM EGA default (assumed) | `32 + slot` | identity supported; key 13 transparent SUPPORTED; RGB HYPOTHESIS |
| event pictures (PIC) | IBM EGA default | `32 + i`, 32..255 per picture | identity supported on 58 shots; RGB HYPOTHESIS |
| combat (CPIC) | colour 0<->8 swap | window UNKNOWN; DOS root 144..255 | swap SUPPORTED on one picture; window UNKNOWN |
| portraits (HEAD, BODY) | UNKNOWN for DOS | picture path (as PIC, HYPOTHESIS) | UNKNOWN |
| sprites (SPRIT, COMSPR, ICON) | colour 0 transparent (claim) | 16..31 and 64..95 (claim) | UNKNOWN |
| title (TITLE, FINAL5) | UNKNOWN | full-range (as PIC, HYPOTHESIS) | UNKNOWN |
| backdrop (BACPAC) | UNKNOWN | 144..175 (BACK window) | UNKNOWN |

Every class is shown on the EGA default palette, not PoR's own (`docs/gfx-picture-decode-check.md`, "palette"). Visual colour verdicts are therefore not evidence.

## 6. The frame-0-only limit

- **PIC:** frame 0 only. Frame order and the XOR rule are INCONCLUSIVE (`docs/gfx-pic-frame-check.md`). `anim-plain` and `anim-xor` match all 92 blocks by size, so size cannot decide the family.
- **CPIC:** frame 0 only (`docs/gfx-cpic-convert.md`, "Frame order and the XOR question: not in scope").
- **SPRIT:** multi-frame; no frame is written.

A converted picture therefore shows one frame. An animated PoR picture would show a still.

## 7. DOS: can a design carry these files? (UNKNOWN)

- All DOS runs so far replaced **root** files in the work copy (`data/work/frua-dos/game/DISK2/`). The walls used `8X8DC.TLB`, the backdrop used `BACK.TLB` (`docs/gfx-a2-dos-check.md:61-62`).
- The DOS design folder `PORSLICE.DSN` carries no art (MEAS). Its work copy has only `GAME001.DAT`, the GEO files and an empty `SAVE\`.
- `docs/por-frua-dos.md` says the work copy is a plain copy of the install, with the design folder placed beside `HEIRS.DSN`. It does not say that DOS FRUA reads art from the design folder.
- The design-first art rule (`ua_open_art`, `l17e2`, ADR-0011) is OpenUA's engine, not the DOS `ckit` binary. DOS behaviour is UNKNOWN.

**Test to settle it (not run here, it needs DOS):** copy one changed `.TLB` (for example the work copy's `BACK.TLB`) into `PORSLICE.DSN`, remove it from the root copy, and see whether the 3-D backdrop changes. This is one DOS run.

## 8. Not done, and why

- No DOS or emulator run. The user asked for a static inventory.
- The event-to-picture link is not established (`por-event-picture-match`: INCONCLUSIVE). The inventory gives no picture ids to the events.
- PoR's own title, portrait and inventory screens are not captured. T1 (palette) cannot run on those classes.
- `ICON`, `FINAL5` (3 blocks) and `SQRPACI` are not decoded to a checked image.

## 9. Files

- `tools/gfx_a4_inventory.py` (new): read only; writes `inventory.json` and `inventory.md` under `--out`, which must sit under a folder named `data` and outside the installs.
- `tests/test_gfx_a4_inventory.py` (new): 17 tests, synthetic data plus one real-install test (passes on this machine).
- `docs/gfx-a4-inventory.md` (this note).
- `data/work/gfx-a4/inventory/inventory.json`, `inventory.md` (git-ignored output).

Run:

    OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" \
      python tools/gfx_a4_inventory.py --events data/work/por-slice/run-corrected/encounters/encounter-events.json \
      --transitions data/work/por-slice/run-corrected/transitions/transition-events.json \
      --design data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN --out data/work/gfx-a4/inventory
