# G-ART A4g: PoR event pictures in DOS FRUA (static map, DOS form, one binding test)

**Status: 2026-11-27. `playable: false`. Result: NOT SHOWN. Binding one PoR picture to one converted event made DOS FRUA
fail at the fight cell (`DISK READ ERROR`, then `INSERT DISK 2 AND PRESS A KEY`). The unbound control shows the text
and no picture. The file location and the palette are not established.**

Labels: **OBSERVED** = seen in a DOSBox-X screenshot here (path given) or read from a file here. **MEAS** = measured
from a file here (bytes). **ASSUME** = the mapping is a reading, not a run. **HYPOTHESIS** = not settled.

## 0. Answer in brief

1. **FRUA event picture field (MEAS, `tools/geo.py:292`, GEOEVENT.TXT):** byte 6 of the 20-byte event record (`ev[6]`,
   "07 Picture#"). `0` = none, `< 240` = a pic id (PIC/sprite path), `>= 240` = a bigpic (`bigpi%c%d`). Byte 7 is the
   art type (`08 If art is a pic, bigpic, or no art (+128)`); every converted event has byte 7 = 0 (a pic).
   Events start at offset 3786, 20 bytes each (GEOEVENT.TXT); the event 17 byte is at 3786 + 17x20 + 6 = 4132 (MEAS).
2. **Library (MEAS, CKIT.EXE format strings; UAART.TXT):** `PIC%c1%03d.tlb` (letter from the id band: A < 76, B < 138,
   C < 164, D < 193, E < 227, F otherwise, the same rule as `l541a`). Stock UA pictures are in the root masters
   `DISK2\PICA.TLB` .. `PICF.TLB`; the master's id table (item 0: WORD count, then id/pointer pairs) holds FRUA's stock ids,
   e.g. `PICA` has ids 2, 3, 4, 7, 8, ... (MEAS). So **FRUA id 4 already exists as a UA stock picture in the root**
   (a collision risk for any PoR id 4, not tested).
3. **What the converter writes now: 0.** `tools/por_encounter_events.py:462` calls `set_combat(..., picture=0)`; the message
   writer `tools/por_text_event.py:385` uses `set_message` with the default `picture=0`. Checked: all 20 events of
   `GEO010.DAT` have byte 6 = 0 (MEAS).
4. **PoR picture for the orc event:** value 129 ("SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.") shows PIC1/PIC2 block 4 in
   12 of 12 matched shots (OBSERVED in PoR, `data/work/por-event-picture-match/por_event_picture_match.md`, row 129).
5. **DOS result (OBSERVED, section 4):** with byte 6 = 4 on the orc combat event, DOS fails at the fight cell in every
   run; no picture is drawn. With byte 6 = 0 and no per-id file anywhere (the restored build), the same walk shows the
   intro text with no error. Every bound run had a per-id file in place, so the test does not separate "the binding" from
   "a per-id file we did not guess". The error did not change with `PICA1004.TLB` in the design or the root, with a
   stock-shaped control, or with `CPIC1004.TLB` (design, then root) and `SPRI0004.TLB` (root). **The file location is not
   established, and the mechanism is unknown.** HYPOTHESIS: the bound byte is what fails (a bound run with no per-id file
   was not made, and could not be made after stop 3).

## 1. The static map: which PoR events show a picture

Sources: the converted slice `data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN` (the DOS work copy's design;
GEO010 sha `63ef63de...`), the text of each message event (MEAS, `tools/geo.py` `strg_read`), the PoR picture-match
table (`por_event_picture_match.md`, 22 rows, text joined by the route note in `docs/por-slice-route.md`).

The PoR value is the plane-2 value of the PoR cell. The text join is ASSUME where a row says so.

| GEO010 event | type | text id | text (first words) | PoR value | PoR picture (matcher) | label | byte 6 now |
|---|---|---:|---|---:|---|---|---:|
| 0 | message | 1 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD | not in the matcher | none known | unmapped | 0 |
| 1 | message (no hook; the orc combat's intro) | 2 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS | 129 | PIC1/PIC2 block 4 (12 shots, 1 picture) | OBSERVED (PoR) | 0 |
| 2 | message (goblin) | 3 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING | 130 | conflict: block 2 (13 shots), block 4 (2 shots) | ASSUME block 2 | 0 |
| 3 | message | 4 | YOU BURST INTO AN ELEGANTLY PANELLED ROOM | 131 | HEAD2 block 8 (portrait archive, not PIC) | not a PIC | 0 |
| 4 | message | 5 | THE ROOM IS DIRTY AND HAS A STRONG ODOR | 132 | none | no picture | 0 |
| 5 | message | 6 | A VERY UNCLEAN STABLE | 133 | none | no picture | 0 |
| 6 | message (kobolds; intro of combat 18) | 7 | YOU INTERRUPT SOME FEEDING KOBOLDS | 134 | PIC2/PIC7/PIC8 block 0 (4 shots, operand 0) | ASSUME PIC2 block 0 | 0 |
| 7 | message | 8 | YOU WANDER IN THE OLD HEMP MARKET | not in the matcher | none known | unmapped | 0 |
| 8 | message | 9 | SEATED AT A TABLE IS A RAGGED OLD WOMAN | 136 | HEAD2 block 25 (portrait) | not a PIC | 0 |
| 9 | message | 10 | A LARGE ORC RAISES HIS HEAD AND SNARLS | 137 | PIC1/PIC2 block 4 (9 shots) | OBSERVED (PoR) | 0 |
| 10 | message | 11 | SOME HOBGOBLINS ARE ARGUING OVER A PILE OF GOLD | 138 | PIC1/PIC2 block 6 (2 shots) | OBSERVED (PoR) | 0 |
| 11 | message | 12 | YOU HAVE ENTERED A SMALL STORAGE ROOM | not in the matcher | none known | unmapped | 0 |
| 12 | message | 13 | GUARDS RUN TO INTERCEPT YOU | 141 | PIC1/PIC2 block 4 (2 shots; one viewed, `data/work/por-text/ev-oos-ceiling/shots/abnormal-01-after-e1.png`) | OBSERVED (PoR) | 0 |
| 13 | message | 14 | YOU INTRUDE ON A GATHERING OF MONSTER LEADERS | 142 | PIC1/PIC2 block 6 (1 shot) | OBSERVED (PoR, 1 shot) | 0 |
| 14 | message | 15 | THIS LARGE ROOM IS APPARENTLY EMPTY | not in the matcher | none known | unmapped | 0 |
| 15 | message | 16 | YOU HAVE ENTERED THE MYSTERIOUS BUILDING | not in the matcher | none known | unmapped | 0 |
| 16 | message | 17 | SOME MONSTERS ARE TOSSING A SACK OF GRAIN | 148 | PIC2/PIC5 block 31 (1 shot) | OBSERVED (PoR, 1 shot) | 0 |
| combat 17 (ORC, 4 x monster 3) | combat (intro text 2) | 2 | (intro = event 1's text) | 129 | PIC1/PIC2 block 4 | ASSUME (the combat intro is the PoR 129 event) | 0 |
| combat 18 (KOBOLD) | combat (intro text 7) | 7 | (intro = event 6's text) | 134 | PIC2/PIC7/PIC8 block 0 | ASSUME | 0 |
| passage 19 | passage (arrival texts 4, 18, 11) | - | gateway and slums arrival | 128 (slums) | none | no picture | 0 |

Area 11 (GEO011, passage 0 and messages 1..4) was not walked and is not mapped.

**Reading of the table.** Five PoR pictures are reachable in the slice's text events with a PIC block: 129 (orc, block 4),
134 (kobold, block 0), 137 (orc, block 4), 138 (hobgoblin, block 6), 141 (guards, block 4), 142 (block 6), 148 (block 31),
and the goblin 130 (block 2, a conflict). Four are HEAD (portrait) archives and are not PIC (131, 136, 147, 128 has none).
**The first message event on the walk from 15,4 is value 132 (no picture); the first picture-bearing text is the orc
(129, the combat 17 intro, on the 25-key route A3).** Route B1 reaches the kobold (134) after 132 and 133, which show no
picture (`docs/por-slice-route.md`, route B1 table, rows 30, 35, 38, 51).

**Caveats.** PIC block numbers are the matcher's, not a file-level binding (the event-to-block link is INCONCLUSIVE in
`docs/por-event-picture-match.md`). PIC1 and PIC2 both hold block 4 (duplicate archives); the converter uses PIC1.
The PoR screen does not use the EGA default colours for every index (section 3).

## 2. The DOS per-id form (MEAS from the stock install; the converter)

`tools/gfx_pic_dos.py` (new) writes `PICA1004.TLB` in the DOS form, not the Mac-form `pica1004.ctl` of
`tools/gfx_pic_convert.py`. Stock form, read from `DISK2\PICA.TLB` sub 0 (read only):

| item | stock bytes (MEAS) | what the new file writes |
|---|---|---|
| container | `HLIB`, LE size, WORD = item count (2), `00 00`, `TILE`, pointers | the same (`tools/gfx_a4e_combat_palette.py` `build_glib`) |
| 0 palette | `01 00 | 20 00 | e0 00 | 00 | 18` (window 32, count 224, flags 0x18) + RGB | `01 00 | 20 00 | 10 00 | 00 | 18` (window 32, count 16) + EGA RGB |
| 1 picture | `58 00 | 00 00 | 00 00 | 16 | 12` (88 rows, w/4 = 22, method 0x12) + payload | the same header; payload from `art_convert._convert_entry` (Mac `0xC2` -> DOS `0x12`) |

Round trip: the DOS picture item transcodes back to the Mac item byte for byte (test
`test_dos_picture_item_header_is_stock_88x88_method_18`), and `verify()` reads it back to the source frame 0 and the EGA
palette. The output for block 4: `data/work/gfx-a4g/pica1004/PICA1004.TLB`, 5,872 bytes, sha `2f5d79df...`.

## 3. The PoR picture against the EGA rule (OBSERVED in a PoR screen; not a DOS result)

`data/work/gfx-a4g/pics/`: `por-pic1-b4-f0-ega.png` (PIC1 block 4, frame 0, rendered with `ppd.EGA_STANDARD_PALETTE`,
88 x 88), `por-shot-pane-88.png` (the picture pane of the PoR screen `data/work/por-text/ev-oos-ceiling/shots/abnormal-01-after-e1.png`,
a 2x capture, origin (56,99)), and `por-pic1-b4-ega-vs-screen-x3.png` (side by side).

- The shape, pose, sword and shield match (OBSERVED by eye).
- Under the EGA RGB rule, 6,081 of 7,744 pixels equal the picture index. All 7,744 sampled colours are EGA colours.
  The 1,663 mismatches are on five indices (0, 6, 8, 11, 15) and are not a single permutation (index 0 appears as 8, 6, 11 and 0),
  so the PoR screen's colours for those indices differ from the EGA default. **The EGA default is therefore not the PoR
  palette for every index (OBSERVED, this check).** The matcher's "0 mismatching pixels" (`docs/gfx-pic-frame-check.md`)
  used its own pane reader, and this check does not reproduce it; the two are not reconciled here.

## 4. DOS run (OBSERVED; screenshots `data\work\frua-dos-shots\T14p\`)

Every window started from the area-2 walls build with stock root combat files (root `8X8DC` sha `38504021`, `BACK`
`e3b8a926`, `CPIC` `425db34d`, `DUNGCOM` `d3b1eaa7`, `WILDCOM` `2845d29a`), the party TESTA/TESTB, the keys
`space space esc`, `t e s t enter` (UA's own prompt), `p a down down a down a esc b`, then the 25-key A3 walk
(`up left up up up left left left up left left left up up up up up left left left up left up left up`), from 15,4 facing W.
No PoR codeword was typed.

| window | PID | state | keys / steps | result | shots |
|---|---:|---|---|---|---|
| (before) | 28020 | T14o state (per-id test files `CPIC1001/1003` in the design) | - | stopped (stop 1) | backup `frua-dos-backup-T14p` (156 files) |
| W1 | 14236 | GEO010 event 17 byte 6 = 4; design `PORSLICE.DSN\PICA1004.TLB` (DOS form); root without test files | walk to 14,1 | **14,1 `DISK READ ERROR`**; after `enter`: **`INSERT DISK 2 AND PRESS A KEY`**; `enter` again: `DISK READ ERROR` | `01`..`06` |
| W1 control | 14236 | the design file swapped for stock `PICA.TLB` sub 0 bytes (same name) | `enter` | `DISK READ ERROR` again | `07` |
| W2 | 5016 | root `DISK2\PICA1004.TLB` (our DOS file), design copy moved out; GEO bound | walk | 14,1 `DISK READ ERROR` (`w2-04`) | `w2-01`..`w2-04` |
| W2 names | 5016 | design `CPIC1004.TLB` (stock CPIC master item 8 = id 4, 584 bytes); then root `DISK2\CPIC1004.TLB` (the same stock item) and `DISK2\SPRI0004.TLB` (our DOS file) | `enter`, `enter` | `INSERT DISK 2` then `DISK READ ERROR`, unchanged | `w2-05`..`w2-08` |
| **W3 (restore, running)** | **39444** | **GEO010 back to sha `63ef63de` (event 17 byte 6 = 0); no per-id test file in the design or root** | walk | **13,1: `SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.` / `PRESS RETURN TO CONTINUE`; no error; left pane is the 3-D view (no picture)** | `r3-01`..`r3-03` |

Stops (3 of 3 allowed): 28020 (stop 1, after backup `frua-dos-backup-T14p`), 14236 (stop 2, after
`frua-dos-backup-T14p-r2`), 5016 (stop 3, after `frua-dos-backup-T14p-r3`). Each stop was preceded by a SAVE backup
(whole work copy, `SHA256SUMS.txt`) and a message to the thread. The stop tool stopped only the recorded PID each time.
The current window (39444) is the restore and is left running. Nothing was started after stop 3 except the restore.

**What the run shows.**

- OBSERVED: with byte 6 = 4 (the orc combat) DOS fails at the fight cell in all three bound runs (W1, W2, and the
  names test in W2). The unbound walk (W3) reaches the text with no error. The two conditions also differ in the per-id
  files (bound runs had one; W3 had none), so the bound byte is the likely cause, not proven.
- OBSERVED: the failure did not clear with the file in the design folder (`PICA1004`, the stock-shaped control,
  `CPIC1004`), in the root (`PICA1004`, `CPIC1004`, `SPRI0004`), or after pressing a key. So the error is not caused by
  the file in any of these places, and the file location is **not established**.
- OBSERVED: the palette is **not observed**: no picture was drawn in any bound run, so nothing shows whether the palette item
  in the file is applied (A4f found it is not applied for combat pictures; for event pictures this is not tested).
- HYPOTHESIS: the combat event's picture byte is read by a combat-intro path that uses a different art rule or name
  (for example a monster art id or a bigpic/art-type check); the message event 1 or 2 with a picture may behave
  differently. Not tested: a message event with a picture (none is on the walk; the goblin event 2, block 2, is not
  reached).
- HYPOTHESIS: the stock PIC master's id 4 (a UA stock picture in the root) is involved in the lookup. Not tested.

## 5. Files

New (repo): `tools/gfx_pic_dos.py` (DOS-form writer, CLI), `tools/gfx_event_picture.py` (binder: writes one byte of
one event into a copy of a design; refuses overwrite, wrong type, bigpic ids, a non-round-trip GEO),
`tests/test_gfx_a4g_event_pic.py` (24 tests), `docs/gfx-a4g-event-pictures.md` (this note).
No existing tool or test was edited; the defaults of every existing tool are unchanged.

Data (git-ignored, under `data\work\`): `gfx-a4g\pica1004\` (DOS file, meta), `por-slice\run-por-pic\final\PORSLICE.DSN\`
(bound GEO010 + `PICA1004.TLB` + `bind.json`), `gfx-a4g\pics\` (renders), `gfx-a4g\control-stock-sub0\` (the stock
controls), `gfx-a4g\moved-per-id\` (the T14o `CPIC1001/1003` test files), `gfx-a4g\design-copies\`, `gfx-a4g\restore-moved\`,
`gfx-a4g\restore-now.sha256`, backups `frua-dos-backup-T14p`, `-r2`, `-r3` (each with `SHA256SUMS.txt`).

Commands:

    python tools/gfx_pic_dos.py --install "G:/Games/Pool of Radiance/POOLRAD" --pic-file PIC1 --block 4 --out data/work/gfx-a4g/pica1004
    python tools/gfx_event_picture.py --design data/work/por-slice/run-por-art-v2/final/PORSLICE.DSN --geo GEO010.DAT \
        --event 17 --picture 4 --add data/work/gfx-a4g/pica1004/PICA1004.TLB --out data/work/por-slice/run-por-pic/final/PORSLICE.DSN
    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" \
        python -m pytest tests/test_gfx_a4g_event_pic.py -q --no-header -p no:cacheprovider

Tests: **24 passed, 0 skipped** (one run). Twelve name-band cases, the DOS palette and picture headers, the stock-form
check against `DISK2\PICA.TLB`, the real-install round trip (block 4), the binder on the real design (one byte changed,
refusals), and the copy/out-folder guard.

## 6. Not done and what would settle it

- A message event with a picture, reached on a walk (goblin event 2, or the large orc event 9 at hooks (3,2)/(3,3), both
  not on the walks in `docs/por-slice-route.md`). If the message path draws a picture where the combat path fails, the
  combat intro is the problem.
- A bound run with **no** per-id file anywhere (design or root). That single run would separate the bound byte from a missing
  per-id file. Not possible here: the restore is the last window (stop 3 used), and GEO010 is read at area entry, so the file
  cannot be rebound in the running window. The next step is a fresh window with byte 6 = 4 and no per-id file (one stop).
  Also untested: a missing `BIGP0004.TLB` or a design `SPRI0004.TLB` (the names we did not try).
- A DOS trace of the file opens during the failed read (not available: DOSBox-X logs no file operations here).
- The palette test (needs a drawn picture).
- The PoR colour table for indices 0, 6, 8, 11 and 15 (the screen differs from the EGA default; see section 3).
