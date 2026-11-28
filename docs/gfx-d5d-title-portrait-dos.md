# G-ART D5-4 / D5-5: PoR title and PoR portrait in DOS FRUA (2026-11-28)

**Status: D5-4 (title) OBSERVED in DOS. D5-5 (portrait) NOT SHOWN after four DOS variants; cause open.**
`playable: false`. Work copy only (`data\work\frua-dos\game`); no commit, no install touched.

Labels: **OBSERVED** = seen in a DOSBox-X screenshot (path given) or read from a file here; **MEAS** = measured
from a file; **ASSUME** = a reading not checked; **HYPOTHESIS** = not settled.

## 1. Results in brief

1. **Title (D5-4), OBSERVED.** Replacing set 1 of the stock `DISK1\TITLE.TLB` with PoR's title (`TITLE.DAX` block 2,
   'POOL OF RADIANCE', 320x200) changes the boot screen: the PoR art is the background, the stock AD&D logo is drawn
   over it, and the credits roll over the art. With the stock file restored the boot shows the stock red AD&D splash
   with no PoR art (`data\work\frua-dos-shots\D5d\R-final-boot.png`). So DOS reads boot title art from
   `DISK1\TITLE.TLB`, set 1 (ASSUME that set 1 is the one drawn first; the replacement is what shows).
   Shots: `D5d\01-boot.png`, `02-boot-later.png`, `03-boot-settled.png` (version 1, wrong palette),
   `12-v2-boot.png` (version 2, correct colours), `13`-`14` (after space/esc and the protection word).
2. **Portrait (D5-5), NOT SHOWN.** The PoR head+body composite (88x88, one per-id `PICF<id>.TLB`) was bound to the
   combat record and the message record in four variants (table in section 4). In each the event text appeared with
   no picture and 'A BATTLE BEGINS' with no picture. The same binding with the known-good orc file (`PICF1235`, D1)
   drew the orc. Cause not found (section 5). So the portrait is **not** observed on screen.
3. **Palette (task 3).** Pictures and the title use the identity EGA mapping (PoR index i -> EGA RGB i). No 0<->8 swap
   is applied to either. Evidence and limits in section 6.

## 2. Static work (new tools, tests)

| file | what | tests |
|---|---|---|
| `tools/gfx_portrait_compose.py` | PoR HEAD<n> block k (88x40) over BODY<m> block k (88x48) -> 88x88 frame -> DOS per-id `PICF<L>1<id>.TLB` (via `gfx_pic_dos.build_dos_pic`), read back by `gfx_pic_dos.verify`; `pairing_report` lists every HEAD and BODY set holding the id | `tests/test_gfx_portrait_compose.py` (9) |
| `tools/gfx_title_convert.py` | PoR `TITLE.DAX` block 2 -> whole DOS `TITLE.TLB`, set 1 replaced, other six items byte-identical; the stock master rebuilds byte for byte before any change | `tests/test_gfx_title_convert.py` (10) |

Outputs (git-ignored): `data\work\gfx-d5d\portrait\id8\PICF1233.TLB` (sha256 e02933bd...), `portrait\id25\PICF1234.TLB`,
`data\work\gfx-d5d\title\TITLE.TLB` (181,660 bytes, sha256 548f943d...; the first build was 180,940 bytes with the
wrong palette layout), `design\PORSLICE.DSN\` (bound copy of the work copy's design), `design-v2\GEO010.DAT`
(record 18 -> 233), `design-v3\` (record 18 -> 235 with the composite as `PICF1235.TLB`), `design-v4\` (records 2 and 18
-> 235). Each `meta.json` / `bind.json` records the hashes.

### 2.1 Pairing of HEAD and BODY (MEAS + ASSUME)

Rule used: **same block id** (HEAD<hs> block k over BODY<bs> block k). Evidence:

- Id 8: HEAD2 and HEAD3 are pixel-identical (sha256 f6601a9a...); BODY3, BODY4, BODY5 and BODY7 are pixel-identical
  (sha256 34869116...). The composite is a blond man over a teal tunic with a pen, which matches PoR text 131 ('A SMALL
  MAN ... HE SETS DOWN HIS PEN'). Contact sheet of the ten head/body pairs: a scratch PNG outside the repo (viewed by
  me; not kept). Head and body align as one figure.
- Id 25: HEAD2 25 over BODY1 25 (the only BODY set with id 25) is the cloaked woman of text 136.
- Other sets were not checked against text. HYPOTHESIS for them.

### 2.2 Title format (MEAS)

Stock `DISK1\TITLE.TLB`: HLIB master, 7 items (WORD 7, magic byte 1, tag `HLIB`). Item 0 is a 26-byte screen-order
table (`6, 1,1, 2,2, 3,3, 4,4, 5,5, 6,6`). Items 1..6 are HLIB sub-libraries of tag `TILE`. Set 1's item 0 is a
776-byte palette with flags 0 (8-byte header, then 256 RGB entries from index 0); sets 2..6 use flags 1 with an explicit
window at 32 (count 224). Set 1's picture is 320x200, width byte 80 (4-pixel units), method 0x12. Sets 2..6 double as
the Training Hall portraits (`docs/gfx-frua-portrait-targets.md`), so only set 1 is replaced.

## 3. DOS runs (one window at a time; five stops in total, all recorded)

| stop | window stopped | why |
|---|---|---|
| 1 | PID 38596 (area-2 walls build, from T15.18) | needed the window closed to deploy |
| 2 | PID 2184 (version 1: wrong title palette, record 2 bound) | redeploy version 2 (title palette, record 18) |
| 3 | PID 40052 (version 2) | redeploy version 3 (record 18 -> 235 with the composite) |
| 4 | PID 44084 (version 3) | redeploy version 4 (records 2 and 18 -> 235) |
| 5 | PID 45604 (version 4) | restore the walls build |

Backup before stop 1: `data\work\frua-dos-backup-D5d\game\` (whole work-copy game tree, 164 files) with
`backup-sha256.txt`; verified equal to the copy (`game-sha256-before.txt`). Restore: the backup tree was copied back
over `data\work\frua-dos\game`; `restored-sha256.txt` equals `backup-sha256.txt` file for file. Restore hashes
checked by `cmp`: `DISK2\8X8DC.TLB` 38504021, `BACK.TLB` e3b8a926, `DUNGCOM.TLB` d3b1eaa7, `CPIC.TLB` 425db34d,
`PORSLICE.DSN\GEO010.DAT` 63ef63de, `START.DAT` e2c1edc5, `DISK1\TITLE.TLB` back to stock (ae0aff92). No per-id PIC file
is left in `PORSLICE.DSN`.

**Window now running: PID 13484** (restored area-2 walls build; boot shot `R-final-boot.png`).

Key sequence used (all runs): `space esc` (boot splash), `t e s t enter` (UA's own protection prompt, 'RULE BOOK,
PAGE (16) WHAT IS WORD # 5'; not a PoR codeword), `p`, `a down down enter`, `down enter esc`, `b` (at 15,4), the 25-key
A3 route (`data\work\gfx-T15b\keys\routes.json`, key R_A3_orc_fight_only, `--pace-ms 500 --hold-ms 150`), then `enter`.
Mistake in the first run: `t e s t enter` was sent at the main menu (after `space esc` had passed the protection
screen); `e` opened the module editor. Nothing was saved (Esc, no save prompt; GEO010 hash checked afterwards).

## 4. Portrait: the four DOS variants

Common setup: the work copy's `PORSLICE.DSN` with GEO010 from the walls build (63ef63de), bytes written by
`gfx_event_picture.bind_bytes` (only byte 6 and 7 of one record change), the file `PICF<L>1<id>.TLB` in the design folder.

| variant | GEO010 records | file in PORSLICE.DSN | result |
|---|---|---|---|
| 1 (`D5d\10`, `11`) | 2 -> 233 (message; byte 7 = 128) | `PICF1233.TLB` | text 'SEVERAL ORCS' at 13,1, no picture; after RETURN, combat with stock monsters, no picture |
| 2 (`D5d\17`, `18`) | 18 -> 233 (combat) | `PICF1233.TLB` | text at 13,1, no picture; 'A BATTLE BEGINS' with no picture |
| 3 (`D5d\21`, `22`) | 18 -> 235 | `PICF1235.TLB` = composite | same: no picture |
| 4 (`D5d\23`, `24`) | 2 -> 235 and 18 -> 235 (the D1 binding set) | `PICF1235.TLB` = composite | same: no picture |

Control (D1, earlier session, `data\work\frua-dos-shots\T15b\W1b-02-A3-orc.png`): the same route and binding set with the
known-good orc file (`PICF1235` from `data\work\gfx-p2\run1\`) showed the orc picture in the left pane with the text.
The negative control of T15.10 (remove `PICF1235`) gave DISK READ ERROR, so the per-id rule holds for 235.

Notes on variants:
- The text stage is at 13,1 in this session but at 14,1 in D1 (same keys). The event that prints 'SEVERAL ORCS' is the
  combat intro. Its picture is the byte 6 of the combat record (type 1, index 18) (HYPOTHESIS from D1 vs variants 1-4).
- The composite file has the same header and palette item as the orc file (MEAS, `HLIB`, 2 items, palette 56 bytes,
  picture 88 rows, method 0x12). Its packed picture is 4,432 bytes against 5,788 for the orc (different content).
  It reads back exactly through `gfx_pic_dos.verify` (the module's own inverse).

## 5. Open: why the composite does not draw

Ruled in or out by evidence:
- *Not the file name or band:* id 235 and id 233 use the same band letter (F) and the same header; variant 3 used 235
  and still failed, so the id is not the cause.
- *Not the event record:* variant 4 bound both records that D1 bound; variant 4 failed as well.
- *Not the palette item:* the palette item bytes are the same as the orc file's (EGA, start 32, count 16).
- *Probably the picture data:* the only difference left is the packed picture content (4,432 vs 5,788 bytes). The
  module's own DOS inverse reads it back exactly, but the engine's codec is not confirmed to equal the module's. The
  first DOS-payload decode check (`ac.rle_decode`) did not compare like with like (the DOS row layout differs from the
  Mac stream; both decode the first rows to 40 and 32), so it is **not** evidence either way (HYPOTHESIS).
- *Open:* the route position difference (13,1 here, 14,1 in D1). It did not change the result in the variants, but
  it means the walk is not identical to D1 (HYPOTHESIS: a key or a cell differs in the walls build).

Next step (not run; the five-stop limit was reached): a DOS window with `PICF1235` = the orc file copied from D1 and the
composite under another name, to separate the composite from the route; or re-pack the composite with a second encoder
and compare the engine's result (the picture arm is OBSERVED, A4h W2).

## 6. Palette report (task 3)

- **Event pictures (orc, seven events, T15.10/T15.11, read from those reports, not re-measured here):** identity. EGA index
  i -> CLUT 32+i, EGA RGB. Reported OBSERVED: every sampled colour of the orc picture is an exact EGA colour (98.9% of
  pixels); the seven events' colour shares are within 0.3-0.6 points of the EGA render. No 0<->8 swap for pictures was measured.
- **Title (this run):** identity. PoR index i -> EGA RGB i at CLUT i (set 1 keeps its own layout, flags 0,
  256 entries from 0, so the picture uses indices 0..15 with no +32 offset). OBSERVED by eye in `12-v2-boot.png`: yellow
  'POOL OF RADIANCE', magenta 'FORGOTTEN REALMS', blue sea, brick wall, as in the PoR block 2 render
  (a scratch PNG outside the repo, viewed by me). Not measured pixel by pixel; the AD&D overlay covers part of the screen.
  Version 1 wrote the window-32 palette into set 1: the boot showed stock orange (OBSERVED, `03-boot-settled.png`),
  so the layout matters (see `title_palette_item` docstring).
- **Portrait:** identity by ASSUME (same EGA rule as the verified event pictures). No portrait was drawn, so no
  colour evidence.
- **0<->8 swap:** not needed for the title or the pictures on the evidence above. T15.17 found the swap needed for
  the combat room tiles and the orc colours (HYPOTHESIS: PoR's index 0 is dark grey in the combat palette). That is
  about the combat palette, not these pictures. Unknown for the portrait.

## 7. Blockers and what was not done

- D5-5 portrait not shown (section 5). Stop budget used up, so no further variant ran.
- The palette of the boot title is OBSERVED by eye only; no pixel comparison.
- Set 1 is the replaced screen; sets 2..6 (Training Hall portraits) are untouched and were not checked in DOS.
- No commit, no push. The new files are `tools/gfx_portrait_compose.py`, `tools/gfx_title_convert.py`,
  `tests/test_gfx_portrait_compose.py`, `tests/test_gfx_title_convert.py`, `docs/gfx-d5d-title-portrait-dos.md`.

## 8. Commands

    python tools/gfx_portrait_compose.py --install "G:/Games/Pool of Radiance/POOLRAD" --id 8 --pic-id 233 --out data/work/gfx-d5d/portrait/id8
    python tools/gfx_title_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --stock-title "G:/Games/Unlimited Adventures/DISK1/TITLE.TLB" --out data/work/gfx-d5d/title
    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_portrait_compose.py tests/test_gfx_title_convert.py -q
