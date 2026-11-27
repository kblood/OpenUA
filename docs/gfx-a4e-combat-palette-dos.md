# G-ART A4e: which palette the DOS combat uses for the orc, and where DOS reads per-id combat pictures

**Status: 2026-11-27. Four window stops (the brief's limit). `playable: false`.** The DOS work copy
(`data/work/frua-dos/game/`) is restored on disk to the area-2 PoR walls build with the stock combat
files in `DISK2\`. The install was only read. Nothing is committed.

Labels: **OBSERVED** = seen in a DOSBox-X screenshot, or read from a file here (path given).
**MEAS** = measured from a file here. **HYPOTHESIS** = not settled by a run.

## 0. Answer in brief

1. **OBSERVED: the orc's colours come from the palette of `DISK2\DUNGCOM.TLB`, not `CPIC.TLB` and not
   `WILDCOM.TLB`.** Writing the PoR EGA RGB into DUNGCOM's palette entries 174..254 made the orc draw
   exactly those RGB values (section 4). The same write into WILDCOM's palette had no effect (section 3).
   The root `CPIC.TLB` palette item (ptr 1) is not read for the combat screen (A4d, consistent).
2. **OBSERVED: DOS reads a design-local per-id picture `PORSLICE.DSN\CPIC1003.TLB`.** The four orcs drawn
   are the PoR sword-and-shield figures, in PoR's red (section 4). It is the only design-folder combat file
   seen to be read in DOS so far (the stock `CPIC.TLB` in a design folder was ignored, A4d). (A4b and A4d found the design folder ignored for `8X8DC`, `BACK` and
   `CPIC.TLB`; the per-id name is different.)
3. **OBSERVED: DOS does NOT read a per-id picture from the root.** `DISK2\CPIC1003.TLB` (the same
   container, a solid white block) was ignored: the stock spear-carriers were drawn (section 5). It was
   not read even with the design copy removed.
4. **OBSERVED: when both exist, the design-local `CPIC1003.TLB` wins** (section 4: the orc, not the white
   block, drew while `DISK2\CPIC1003.TLB` was present).
5. **Packaging rule for DOS combat art (OBSERVED/HYPOTHESIS):** the picture goes in a design-local per-id
   file (`PORSLICE.DSN\CPIC1<id:03>.TLB`, OBSERVED). The palette goes into the root `DUNGCOM.TLB` sub-library
   palette items (OBSERVED for the root; a design copy of `DUNGCOM.TLB` was NOT tested, HYPOTHESIS: ignored,
   like the other masters). So a DOS module still needs a root overwrite of `DUNGCOM.TLB`, with a backup and
   restore. The root `CPIC.TLB` is not needed for the orc.
6. **For OpenUA:** the per-id leaf belongs with the design (ADR-0011 design-first is the right shape for the
   picture). The combat palette is a shared library palette (DUNGCOM), so it cannot be per-design in DOS;
   OpenUA should keep the palette with the combat library and let the design override only the picture.
   HYPOTHESIS: this carries over, not tested on OpenUA.

## 1. Static: who loads which palette (MEAS and OBSERVED in code)

- **MEAS, the library palettes.** `DISK2\DUNGCOM.TLB` and `DISK2\WILDCOM.TLB` are HLIB masters whose entries
  are nested TILE sub-libraries (DungCom1..5, WildCom1..4). Item 0 of each sub is a palette item (first
  colour 32, count 224 = entries 32..255). Items 1.. are 24x24 pictures.
- **MEAS, the equality.** Every combat palette item (all nine subs) equals the stock `CPIC.TLB` palette
  item (ptr 1, entries 144..255) over entries **144..254**. Only entry 255 differs (the key colour; CPIC has
  `255,0,227`). So the stock 144..254 colours cannot tell the candidates apart. The test had to.
- **MEAS, the usage.** WILDCOM's 40 pictures per sub use **no** pixel in 144..254. DUNGCOM sub 3 uses 141
  pixels there (entry 206: 87 px). Stock CPIC pictures use 144..253 (the monsters).
- **MEAS, cycling.** DUNGCOM sub 3 and sub 5 carry a colour-cycle range at 30..61 (tail bytes `001e3d03`,
  `011e3c03`); none of the sub palettes cycles 144..254. WILDCOM has no cycle range.
- **Code (boot.c, lifted from the Mac, same logic):** `l3f24` (boot.c:55810-55850) loads the combat art
  library with `jt54(name, lib_id)`: outdoor-normal loads `"DungCom1"`, special terrain and indoor load
  `"WildCom1"`. `jt54` (boot.c:100181) calls `L3eea`, which **commits the picture and palette** of the library.
  `jt56("CPIC", ...)` (boot.c:35206), the monster picture loader, commits **no** palette (it binds `CPIC1`
  and copies items to slots; `docs/gfx-picture-item-layout.md` section 5).
  So the combat palette is the palette of the combat library that `jt54` binds, and the monster picture
  takes whatever palette is current. The code says indoor combat loads `WildCom1`; the observed palette
  came from DUNGCOM (see section 6, the contradiction).
- **MEAS, CKIT.EXE strings** (`CKIT.EXE`, read only): `WildCom1` (567808), `DungCom1` (567817),
  `DUNGCOM1` (573753), name formats `CPIC1%03d.tlb` (582278), `%s%d%03d.tlb` (552113), `PIC%c1%03d.tlb`,
  `SPRI0%03d.tlb`, `BIGP0%03d.tlb`. The per-id name `CPIC1003.TLB` is the id-3 picture file in that format.
- **Hackdocs** (`D:\Modding\GoldBoxEditor\hackdocs`): `UAFILES.TXT` lines 122-160 describe DUNGCOM as
  "Dungeon combat wall art" and WILDCOM as "Wilderness combat scenery art"; `TLBFORM.TXT` line 40: "Combat
  Icons" (cpicXXXX.tlb) have no colour data. Consistent with that: a per-id leaf has no palette item; the
  stock master `CPIC.TLB` does carry one (ptr 1), which the combat screen does not read (section 3). `UAFILES.TXT` line 232: other `.TLB` files "appear
  in the adventure directory" if imported.

## 2. Why a fight at 13,1 shows a stone battlefield

OBSERVED: the battlefield in the W1-W4 combat screens is a stone dungeon room (`06`, `07`, `17`, `22`),
which is the dungeon-combat art. That is consistent with DUNGCOM (the dungeon library) being the bound
library. It is the library whose palette the orc used (section 4).

## 3. Test 1 (window 9240): WILDCOM palette + root CPIC orc splice

Root: `DISK2\CPIC.TLB` = A4d's planar orc splice (`data\work\gfx-a4d\least-planar\CPIC.TLB`, sha
`b0746323...`; ptr 6 and 7 = PoR ORC, window 174,193,194,202,206,228,247,252,254 of A4d). Root
`DISK2\WILDCOM.TLB` = stock + the same nine RGB in all four subs (`data\work\gfx-a4e\test1\WILDCOM.TLB`,
sha `94ec7322...`, 36 bytes changed, read-back ok).

| check | result |
|---|---|
| orc shape | **OBSERVED** PoR sword-and-shield figures, green (`07-combat-test1-later.png`) |
| orc colour | **OBSERVED** stock-looking values at the orc's own entries (skin `69,117,8`, steel `174,195,219`, `146,134,117`, `138,93,73`, `60,138,97`; close to stock entries 252, 202, 193, 195, 247), NOT the written RGB |
| wanted RGB on screen (orc area, exact count) | 174 `0,170,170`: 0 · 179 `170,0,0`: 0 · 193 `170,0,170`: 0 · 194 `170,85,0`: 0 · 202 `170,170,170`: 0 · 252 `255,85,85`: 0. (228, 247 and 254 show 72, 82 and 308 px of EGA-equal colours; they may come from other stock entries, not checked, so not evidence.) |
| conclusion | **OBSERVED: WILDCOM's palette item is not the combat's palette for these entries.** |

## 4. Test 2 (window 45736): DUNGCOM palette + design-local per-id orc

Root: `DISK2\DUNGCOM.TLB` = stock + the window RGB in all five subs
(`data\work\gfx-a4e\window-dungcom\DUNGCOM.TLB`, sha `a06d9f86...`, 135 bytes changed, read-back ok;
stock pixels on these entries: 0, MEAS). Root `CPIC.TLB` and `WILDCOM.TLB` = stock.
Design: `PORSLICE.DSN\CPIC1003.TLB` = the orc, TILE container, two bank items (`data\work\gfx-a4e\per-id-orc-fixed\CPIC1003.TLB`,
sha `80e70be8...`, planar method 0x15, PoR colours on window entries).

Window (least-used by DUNGCOM and stock CPIC together, MEAS): PoR 3→174, 4→179, 5→193, 6→194, 7→202,
9→228, 11→247, 12→252, 15→254, 0→key 255, 8→0.

OBSERVED (`17-w3-combat.png`, orc area 25..220 x 180..300, exact RGB count):

| PoR colour | entry | wanted RGB | on-screen pixels of exactly that RGB |
|---|---|---|---|
| 3 cyan | 174 | 0,170,170 | 36 |
| 4 red | 179 | 170,0,0 | 1060 |
| 5 magenta | 193 | 170,0,170 | 96 |
| 6 brown | 194 | 170,85,0 | 832 |
| 7 light grey | 202 | 170,170,170 | 113 |
| 9 light blue | 228 | 85,85,255 | 112 |
| 11 light cyan | 247 | 85,255,255 | 198 |
| 12 light red | 252 | 255,85,85 | 979 |
| 15 white | 254 | 255,255,255 | 536 (may include a non-orc white; stock entry 144 is also white) |

Every wanted colour appears exactly in the orc area. The figures
are red and sword-and-shield, as in the PoR reference (`data\work\por-text\ev-t228p\shots\abnormal-01-after-e3.png`,
red orcs with swords and shields). The shape and colour are therefore PoR's, as far as the screen shows.
Per-pixel comparison with the PoR screen was not done (the PoR palette is taken as standard EGA, HYPOTHESIS).

**The window was not used first time.** Window 19484 (same DUNGCOM, per-id orc, `CPIC1003.TLB` with the item
count written as count-1) showed **"ERROR: INVALID ITEM (1/1)"** at combat start
(`11-w2-battle-begins.png`, `12-w2-combat.png`). The message is `Invalid item (%d/%d)` in CKIT.EXE (offset
586929). It means the game read the design file (OBSERVED) and asked for item 1 of a library it counted as
1 item. The bug was in the container: the stock sub's WORD is the item count (DUNGCOM sub 1: WORD 27, 27
items; MEAS). Fixed in `tools/gfx_a4e_combat_palette.py` (`build_glib`), with a test
(`test_build_glib_word_is_item_count_and_reads_back`, `test_real_stock_sub_header_word_is_its_item_count`).
The A4c leaf is big-endian `GLIB` (its size 0x000004ac is read BE) and is not the DOS form; not used.

## 5. Test 3 (window 23528): root per-id name

Design: `PORSLICE.DSN\CPIC1003.TLB` moved aside to `data\work\gfx-a4e\design-copies\CPIC1003.TLB`.
Root: `DISK2\CPIC1003.TLB` = solid white 24x24 (entry 254) in the same container, the marker
(`data\work\gfx-a4e\per-id-marker\CPIC1003.TLB`, sha `c95e400b...`). DUNGCOM still edited.

OBSERVED (`22-w4-combat.png`): the four monsters are the **stock spear-carriers** (not the white block,
not the orc). They are drawn red-orange; in A4d, with no DUNGCOM edit, they were orange. The stock CPIC
monsters use entries 144..253, so the shift is consistent with the window edit (341 px, section 6), but
it was not measured per pixel. So the root `CPIC1003.TLB` is not read; the root `CPIC.TLB` stock picture
for id 3 is the one drawn.

Note on placement: my first copy of the marker went to the game folder (`game\CPIC1003.TLB`, not in
`DISK2\`), before the window started. It was moved to `DISK2\` before any key was sent (`data\work\gfx-a4e\misplaced\`
holds the first copy). In window 45736 the marker in `DISK2\` did not appear either, because the design
copy won (section 0.4).

## 6. Contradiction and open questions

- **Code vs observation:** `boot.c` `l3f24` loads `WildCom1` for indoor combat and `DungCom1` for outdoor
  normal. The observed palette and battlefield are the DUNGCOM ones at 13,1 (area 2, a walled room).
  HYPOTHESIS: this fight took the outdoor-normal branch (the area's flag), or the DOS names map to the
  files the other way round from the Mac code. Not tested; the palette test did not read the flags.
- **Which DungCom sub:** all five subs were edited, so the test cannot say which sub is committed. HYPOTHESIS:
  `DungCom1` (sub 1), the default library id.
- **Design copy of DUNGCOM:** not tested. HYPOTHESIS: ignored (A4b: masters are read from the root).
- **Root CPIC splice + DUNGCOM palette together:** not run as one state. Shape from test 1 (root CPIC
  splice works for shape) and colour from test 2 (DUNGCOM palette works) make it likely; not observed.
  The root splice would have to use the DUNGCOM window, not A4d's window (the two windows differ).
- **Harm:** the window is unused by WILDCOM and DUNGCOM pictures (0 px, MEAS). Stock `CPIC.TLB` monster
  pictures use 341 px in the window (MEAS: 174:47, 179:61, 193:7, 194:25, 202:41, 228:53, 247:59, 252:48,
  254:0). So other stock monsters are likely recoloured in the DOS build (HYPOTHESIS: the stock spearmen
  look red-orange in test 3, section 5, not measured).
- **PoR palette:** the PoR colours are taken as standard EGA (`ppd.EGA_STANDARD_PALETTE`). The PoR screen
  shows red figures, consistent with that; no pixel-level check of the PoR palette was done.
- **Per-id banks:** both banks of the orc container hold the orc. The stock pairs id 3 with bank 1 = id 131.
  Only bank 0 is evidenced (the orc was drawn; bank 1 was not isolated).

## 7. The window stops, saves, and the state left running

| stop | window ended (PID) | why | SAVE backup (19 files, hashes equal) | next window |
|---|---|---|---|---|
| 1 | 44020 (area-2, stock combat) | palette test | `data\work\frua-dos-backup-T14n` | 9240 |
| 2 | 9240 (WILDCOM palette test) | per-id design test | `data\work\frua-dos-backup-T14n-r2` | 19484 (format bug, "INVALID ITEM") |
| 3 | 19484 (buggy container) | fixed per-id design test | `data\work\frua-dos-backup-T14n-r3` | 45736 (design orc, DUNGCOM palette: PoR) |
| 4 | 45736 | root per-id test | `data\work\frua-dos-backup-T14n-r4` | 23528, **left running**, root test state in memory |

Each stop was preceded by a SAVE backup and a short message in the thread (no orchestrator was reachable
from this session; `ListAgents` showed only this session). All stops were the tool's forced stop of the
recorded PID.

**Restore (done on disk, not in a fresh window):** after window 23528 started (stop 4), I restored
`DISK2\CPIC.TLB` (sha `425db34d...`), `DISK2\DUNGCOM.TLB` (sha `d3b1eaa7...`) and `DISK2\WILDCOM.TLB`
(sha `2845d29a...`) from the install (equal to the install's hashes), and moved the root marker
`DISK2\CPIC1003.TLB` to `data\work\gfx-a4e\root-marker-test\`. The area-2 walls are unchanged: root
`8X8DC.TLB` (sha `38504021...`), `BACK.TLB` (sha `e3b8a926...`). `PORSLICE.DSN\` has no TLB; no
`CPIC1*` file is left in the work copy.
**Caveat:** `23528` is still running the root test state in memory. The disk is restored, but the
restored build has not been started and looked at, because the four-stop budget is spent. A fresh start
(one more stop) is needed to confirm the 3-D view at 15,4 and the stock combat.

## 8. Tests and files

- `tools/gfx_a4e_combat_palette.py` (new): the HLIB/sub reader, the window map, RGB, palette writer and
  verifier, the TILE container (`build_glib`, WORD = items), the per-id builder and the marker, and a CLI.
  Defaults unchanged for other tools.
- `tests/test_gfx_a4e_combat_palette.py` (new): **22 tests, 22 passed, 0 skipped** (`OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"
  OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`, one pytest run; an earlier run of the same file had one
  failing test, a wrong expectation in the marker test, fixed in the test). Synthetic: 13. Real data: 9
  (palette equality with stock CPIC over 144..254, window usage 0 in WILDCOM and DUNGCOM, DUNGCOM sub 3 uses
  206 outside the window, sub WORD = item count, cycle ranges below the window, CKIT strings, the per-id
  container, a window build that leaves stock untouched, the CLI refusal outside `data`).
- Data: `data\work\gfx-a4e\` (`test1\`, `window-dungcom\` (DUNGCOM + fixed CPIC1003), `per-id-orc-fixed\`,
  `per-id-marker\`, `backup\` (stock DUNGCOM, WILDCOM, CPIC from the install), `design-copies\`,
  `root-marker-test\`, `misplaced\`, `superseded\` (the count-1 builds, kept as evidence), `*.sha256` SAVE lists).
- Shots: `data\work\frua-dos-shots\T14n\` (01 boot, 02 after esc, 03 roster, 04 after walk, 05 after enter,
  06/07 window 9240 combat, 08-12 window 19484 (error at 11, 12), 13-17 window 45736 (17 = the design orc),
  18-22 window 23528 (22 = the stock spearmen with the root marker ignored)).
- Commands:

```
python -I tools/gfx_a4e_combat_palette.py --master "G:/Games/Unlimited Adventures/DISK2/DUNGCOM.TLB" --stock-cpic "G:/Games/Unlimited Adventures/DISK2/CPIC.TLB" --orc-report data/work/gfx-a4d/least-planar/report.json --per-id-install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/gfx-a4e/window-dungcom
python -I tools/gfx_a4e_combat_palette.py --orc-report data/work/gfx-a4d/least-planar/report.json --per-id-install "G:/Games/Pool of Radiance/POOLRAD" --marker --out data/work/gfx-a4e/per-id-marker
OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_a4e_combat_palette.py -q --no-header -p no:cacheprovider
```

## 9. Not done

- The restored build was not started (section 7). Confirm with one start and a 15,4 view.
- The DungCom sub that is committed, the DUNGCOM design copy, the root-splice-plus-DUNGCOM combination, the
  Mac/DOS branch question (section 6), the per-pixel PoR palette check and the bank-1 check.
- No fix to `docs/gfx-a4c-combat-art.md` or `docs/gfx-a4d-combat-art-dos.md`. The A4d claim "the palette is
  CPIC ptr 1 is not read" stands; the new source is DUNGCOM.
