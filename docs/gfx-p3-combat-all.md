# G-ART P3: combat pictures for every module monster, one palette plan

Status: STATIC. `playable: false`. Nothing was run in DOS, DOSBox or any window. No game folder was written:
the PoR install, the Unlimited Adventures install and the Greybox folder were read only. Labels: MEAS = read or
counted from a file here; ASSUME = a rule taken from elsewhere and not yet shown in a run; HYPOTHESIS = not tested.

## 1. What was inventoried

Source: `data/work/por-monster-area-map/run2/monster-area-map.json` (both framings, `conservative` and `spec-menus`),
areas 1, 2, 3, 4, 6, 8 (the built set, P5). Tool: `tools/gfx_p3_inventory.py` -> `data/work/gfx-p3/inventory/`.

| | rows | notes |
|---|---:|---|
| PoR monster groups (area, ECL block, PoR id) | 97 | union of both framings, one row per group |
| packable: FRUA id + one picture (CPIC<archive> block) | 38 | 21 distinct FRUA ids |
| no FRUA stock id (the name has no MONST.GLB match) | 59 | 54 distinct (name, picture) pairs |
| picture missing or ambiguous | 0 | |

Areas 5 and 7 hold 12 rows in the map. They are not built (P5: no WALLDEF source), so they are not in the
inventory rows; the count is kept as `not_built_areas_rows` in `inventory.json`.

The converted module itself converts only the two slice fights (`encounter-events.json`): FRUA id 3 ORC and id 1
KOBOLD. The other 19 packed ids are not bound to any event in the module; they are packed so that a fight using
them can show the PoR picture once it is converted.

### Mapping chain used for each packable row (ASSUME where marked)

1. PoR group: the ECL LOAD_MONSTER row in a walked block (the map's join; operand reading SUPPORTED by the map).
2. FRUA id: the name join to the stock `MONST.GLB` (ASSUME equal names).
3. PoR combat picture: `CPIC<archive>` block `<picture operand>`, where `<archive>` is the PoR MON file number of the
   row (ASSUME, the Greybox rule; the observed ORC (`CPIC2` block 4) and KOBOLD (`CPIC2` block 0) fights agree).
4. Design-local key: `PORSLICE.DSN\CPIC1<id>.TLB` (OBSERVED in DOS for id 3 in A4d/A4e; id 1 not run).

### Collisions and aliases (MEAS, pixels read from the PoR files)

A design has one id space, so one FRUA id must mean one picture. Checked by comparing the frame pixels of every
candidate picture (`resolve_inventory` in `tools/gfx_combat_pack.py`):

- **Real collisions (different pixels, same FRUA id): none.** No FRUA id has two different pictures.
- **Name collisions (one FRUA id, two PoR names): none.** No id was refused for this.
- **Aliases (same FRUA id, several archives, identical pixels): 8 ids**: 1 KOBOLD (CPIC2 0 = CPIC8 0),
  3 ORC (CPIC1 4 = CPIC2 4), 4 HOBGOBLIN (CPIC1/2/4 block 6), 6 HOBGOBLIN LDR (CPIC2/4 block 7),
  7 GNOLL (CPIC2/8 block 73), 8 OGRE (CPIC1/2 block 8), 9 TROLL (CPIC2/8 block 31), 25 SPECTRE (CPIC2/4 block 17).
  The same art is stored in several PoR archives, so one per-id file serves every area.

The picture for an alias is the observed candidate when one exists (ids 1 and 3), otherwise the first by archive.

## 2. The packed monsters (21 files, `data/work/gfx-p3/run1/`)

Each file is a TILE container with three items: bank 0, bank 1 (the same picture), palette item (byte 11 = 2).
All were read back from disk; the palette item equals the palette plan below for every PoR colour used.

| FRUA id | name | picture | file | PoR groups (areas) |
|---:|---|---|---|---:|
| 1 | KOBOLD | CPIC2 block 0 (observed) | CPIC1001.TLB | 3 |
| 3 | ORC | CPIC2 block 4 (observed) | CPIC1003.TLB | 3 |
| 4 | HOBGOBLIN | CPIC1 block 6 | CPIC1004.TLB | 3 |
| 6 | HOBGOBLIN LDR | CPIC2 block 7 | CPIC1006.TLB | 2 |
| 7 | GNOLL | CPIC2 block 73 | CPIC1007.TLB | 2 |
| 8 | OGRE | CPIC1 block 8 | CPIC1008.TLB | 2 |
| 9 | TROLL | CPIC2 block 31 | CPIC1009.TLB | 3 |
| 10 | HILL GIANT | CPIC2 block 55 | CPIC1010.TLB | 1 |
| 18 | SKELETON | CPIC4 block 34 | CPIC1018.TLB | 2 |
| 19 | ZOMBIE | CPIC4 block 35 | CPIC1019.TLB | 2 |
| 20 | GHOUL | CPIC4 block 72 | CPIC1020.TLB | 1 |
| 22 | WIGHT | CPIC4 block 20 | CPIC1022.TLB | 2 |
| 23 | WRAITH | CPIC4 block 21 | CPIC1023.TLB | 1 |
| 24 | MUMMY | CPIC4 block 114 | CPIC1024.TLB | 1 |
| 25 | SPECTRE | CPIC2 block 17 | CPIC1025.TLB | 2 |
| 30 | MINOTAUR | CPIC8 block 62 | CPIC1030.TLB | 1 |
| 35 | WYVERN | CPIC8 block 121 | CPIC1035.TLB | 1 |
| 42 | BASILISK | CPIC2 block 26 | CPIC1042.TLB | 1 |
| 56 | EFREETI | CPIC8 block 70 | CPIC1056.TLB | 1 |
| 60 | ETTIN | CPIC2 block 71 | CPIC1060.TLB | 1 |
| 62 | BUGBEAR | CPIC2 block 63 | CPIC1062.TLB | 2 |

Checks (MEAS): all 21 pass read-back; the ORC file keys 306 pixels, the same as the PoR index-0 count A4c
measured (the other files were not checked one by one); the file palette RGB equals `ppd.EGA_STANDARD_PALETTE` of the PoR colour at every
non-key pixel (`file_rgb_mismatch_pixels` = 0 in every file, `contact.json`).

## 3. Palette plan (the root DUNGCOM/WILDCOM question)

PoR colours used by the packed pictures, excluding 0 (key) and 8 (swap rule): **13 colours**
`1,2,3,4,5,6,7,9,10,11,12,14,15`. The orc alone uses 9 of them (`3,4,5,6,7,9,11,12,15`, MEAS). The brief said
"13 used by the orc"; the picture data says 9 for the orc and 13 for the whole packed set.

**Whether 9 entries are enough: no.** The A4e window holds 9. The packed set needs 13 entries. Only one candidate
entry in 144..254 is free of stock pixels (254). The palette plan (`data/work/gfx-p3/run1/damage.md`):

| PoR colour | entry | RGB written (EGA, ASSUME) |
|---:|---:|---|
| 1 | 254 | (0, 0, 170) |
| 2 | 193 | (0, 170, 0) |
| 3 | 194 | (0, 170, 170) |
| 4 | 202 | (170, 0, 0) |
| 5 | 174 | (170, 0, 170) |
| 6 | 252 | (170, 85, 0) |
| 7 | 228 | (170, 170, 170) |
| 9 | 247 | (85, 85, 255) |
| 10 | 179 | (85, 255, 85) |
| 11 | 226 | (85, 255, 255) |
| 12 | 199 | (255, 85, 85) |
| 14 | 181 | (255, 255, 85) |
| 15 | 236 | (255, 255, 255) |

Method: the 13 least-used candidates (ties: lower index), then a minimum-cost assignment of colours to those entries
on **changed** pixels (Hungarian, verified against brute force in tests). Entry 254 is free and goes to colour 1.

### Damage (exact, stock files read only)

| source | pictures | pictures reading the entries | pixels | changed pixels |
|---|---:|---:|---:|---:|
| CPIC.TLB (ptr 2..) | 254 | 83 | 644 | 644 |
| DUNGCOM.TLB, 5 subs | 130 | 0 | 0 | 0 |
| WILDCOM.TLB, 4 subs | 160 | 0 | 0 | 0 |
| **total** | | **83** | **644** | **644** |

So the plan recolours 644 stock pixels in 83 of 254 stock CPIC pictures. DUNGCOM and WILDCOM pictures read none of
the 13 entries. Every stock pixel in the chosen entries changes colour: no chosen entry already held the EGA colour
it would receive (changed = pixels in the table).

Comparison: the 9-entry window in the code (`DEFAULT_WINDOW`: 174, 179, 193, 194, 202, 228, 247, 252, 254) reads
341 stock pixels in 53 CPIC pictures. `docs/gfx-a4d-combat-art-dos.md` reports 295 px in 50 pictures for a window
with 206 in place of 179. That doc figure is not this code's window, so the two numbers do not describe the same
set. Skipping the ORC pointers (6, 7) changes nothing (341 in 53 either way).

### Palette-patch spec (plan only, nothing applied)

`data/work/gfx-p3/run1/palette-patch.json`: entry -> RGB, the PoR colour map, and the three sources it would apply to
(CPIC.TLB palette item 1; each DUNGCOM and WILDCOM sub's palette item 0). `"status": "PLAN ONLY, NOT APPLIED"`.

Open for the DOS step: the per-id palette item carries these values but A4f showed a palette inside the design is
not applied for combat (OBSERVED). A DOS module needs the root DUNGCOM overwrite with backup and restore (A4e).

## 4. Contact sheets

`data/work/gfx-p3/run1/contact/` : one `CPIC1<id>.png` per monster (PoR raw | packed file, keyed over EGA 8) and
`contact-all.png` (all 21 stacked). Rendered from the written files (read back), not from memory. Visually, shapes
and colours of raw and converted panels agree for the 21 monsters (inspected by the agent; not compared by a
second person).

## 5. What still needs a DOS run (not done here)

1. A fight with an alias-set monster (for example id 4 HOBGOBLIN, or id 9 TROLL): does the design per-id file show
   the PoR picture in the palette-plan colours? Only ORC (id 3) has been observed.
2. Whether the 13-entry root palette overwrite leaves stock walls, backdrops and monsters acceptable: the 644 stock
   pixels above are counted, not looked at.
3. Bank 1 (`a+128`) pairing and frame order: one frame per block only (A4c, MEAS); bank 1 not tested.
4. The archive rule (CPIC<archive>) for rows other than ORC and KOBOLD: the alias check supports it for 8 ids, not proven.
5. The EGA palette as the PoR palette (ASSUME; the A4h note says the PoR pane is not the EGA default for some indices).

## 6. Monsters with no CPIC key (59 rows, 54 distinct name/picture pairs)

They have a PoR picture block but no FRUA stock monster id, so there is no design-local key. Examples (area: name ->
picture): area 2 `GOBLIN GUARD` CPIC2 block 2, `GOBLIN LEADER` CPIC2 block 3, `ORC LEADER` CPIC2 block 5,
`KOBOLD LEADER` CPIC2 block 1; area 6 `GIANT SNAKE` CPIC6 60, `AHNKHEG` CPIC6 65, `THRI-KREEN` CPIC6 118,
`WILD BOAR` CPIC6 120; area 8 `LIZARDMAN` CPIC8 57, `GIANT LIZARD` CPIC8 59. Full list: `inventory.md`.
Note: many human rows (`AIDES`, `CORPORAL`, `6TH LVL FIGHTER`, `GUARD`) share picture block 11 of one archive, so
one picture stands for several PoR names. A FRUA id for each would need a design MONST record (not done).

## 7. Tests and tools

- `tools/gfx_p3_inventory.py`, `tools/gfx_p3_palette_plan.py`, `tools/gfx_p3_contact.py` (new);
  `tools/gfx_combat_pack.py` extended by an opt-in `--inventory` mode (`--stock-dir`, `--choose ID=CPICn:BLOCK`).
  Defaults unchanged: the A4f CLI still requires `--stock-cpic` for its own mode.
- `tests/test_gfx_p3_combat_all.py`: 15 tests (12 synthetic, 3 real, skipped without installs). Run with the
  two env vars: all 76 tests in `test_gfx_p3_combat_all`, `test_gfx_combat_pack`, `test_gfx_a4e_combat_palette`,
  `test_gfx_a4d_cpic_splice` pass (MEAS, one run).
- Run: `python tools/gfx_p3_inventory.py --out data/work/gfx-p3/inventory` then
  `python tools/gfx_combat_pack.py --inventory data/work/gfx-p3/inventory/inventory.json --install "<POOLRAD>" --stock-dir "<DISK2>" --out data/work/gfx-p3/run1`.
