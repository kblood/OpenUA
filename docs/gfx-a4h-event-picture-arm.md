# G-ART A4h: why the A4g event picture failed in DOS (the sprite arm), and where DOS reads event pictures

**Status: 2026-11-27. `playable: false`. Four DOSBox-X windows (stops 1 to 4 of 5). The work copy is restored to the
area-2 walls build; nothing is committed.**

Labels: **OBSERVED** = seen in a DOSBox-X screenshot here (path given) or read from a file here. **MEAS** = measured
from a file here. **ASSUME** = a reading, not checked. **HYPOTHESIS** = not settled by a run.

## 0. Answer in brief

1. **OBSERVED (the A4g failure is the byte-7 arm, not the file location).** The A4g converter-side picture byte was
   bound with byte 7 = 0. In `l442e` (`src/engine/boot.c:49686`) byte 7 bit 7 decides the arm. Bit 7 clear
   (byte 7 = 0) routes the picture id into the **sprite** slot (`-22313`), and the composite (`l08ce`,
   `boot.c:96720`) then loads it through `l541a("SPRIT", id)` from the root `SPRIT.TLB`. Bit 7 set (byte 7 = 128)
   routes it into the **PIC** slot (`-22312`) and loads `PIC%c1%03d.tlb`. GEOEVENT.TXT line 24 agrees: "A base value
   of 128 is used in most cases unless a sprite is selected". So **128 = picture, 0 = sprite**. The A4g note
   ("byte 7 = 0 (a pic)") and `docs/geo-format.md:191` ("bit7 = picture is a sprite") both have it backwards.
2. **OBSERVED (the failing id is absent from the sprite master).** The failing A4g bind (byte 6 = 4, byte 7 = 0) asks the
   sprite arm for **SPRIT item 4**. Stock `DISK2\SPRIT.TLB` has no item 4 (MEAS: its id table is 1, 10, 11, 13, 19, 22, ...;
   `ac.parse` of the install, read only). The control in this task changes only the id: byte 6 = 1 (SPRIT id 1, present)
   with byte 7 = 0 draws a sprite with no error (W-S1, section 3). So the error follows the missing sprite id.
   **HYPOTHESIS:** the `DISK READ ERROR` is the loader reading a missing item; the mechanism inside `l541a`/`l33ac`
   is not traced.
3. **OBSERVED (the message path is not on this walk).** GEO010 event 1 (message, text 2) has no cell hook (no cell
   `special` = 2) and no chain pointer (byte 3 = 0). The walk's "SEVERAL ORCS" text is the **combat 17 intro** (its text
   id, bytes 4..5 = 2). Combat 17 is hooked on the cells (FRUA col 0..1, row 11..13) with no chain (byte 3 = 0). PoR
   (x,y) = FRUA (col = y, row = x) (`docs/por-slice-route.md:73`), so the walk's "13,1" is FRUA cell (col 1, row 13),
   a hook cell of combat 17. The screen shows the party at "14,1" when the text appears (OBSERVED in W1, W2, WS1; the
   off-by-one against the hook is **ASSUME**, not resolved).
4. **OBSERVED: a PIC-arm picture needs no per-id file to draw a stock PICA id (W1).** Byte 6 = 4, byte 7 = 128, and no
   per-id file in the design or the root: DOS drew the picture with no error, and its pixels match stock `PICA.TLB`
   item 4 (sub 3) with that item's own palette (99.9% per-pixel agreement, section 4). So the PIC arm reads the stock
   master's item, not only per-id files. **HYPOTHESIS:** the name `PICA1004.TLB` is tried first and the master is the
   fallback (not traced).
5. **OBSERVED: a design-local per-id file works in the PIC arm (W2).** Byte 6 = 235 (in no stock master), byte 7 = 128, and
   `PORSLICE.DSN\PICF1235.TLB` (the PoR block-4 orc, DOS form) with the root clean: the PoR orc is drawn, no error. The
   root was not needed. A root copy (W3) was not run because W2 drew.
6. **Palette (OBSERVED, section 4):** the PIC arm applies the picture's **own** palette item. W1 (stock PICA item 4)
   uses the stock item's 224 colours (EGA default share 8%). W2 (per-id file) uses its own palette item (100% of pixels;
   the stock PICA palette 18%). The file palette is EGA-valued, so W2 cannot tell "own" from "EGA default" by itself.
7. **Conflict with A4g section 3 (OBSERVED, section 4):** with this reader, the PoR screen's dominant colour equals the
   EGA RGB for all 13 indices that the orc uses. A4g reported that five indices (0, 6, 8, 11, 15) differ. **HYPOTHESIS:**
   A4g's reader was misaligned. Not reconciled; needs one shared pane reader.

## 1. Static: the arm and the loaders (MEAS from the code and the install)

| fact | where | label |
|---|---|---|
| `ev[7] & 0x80` set: `ev[6]` goes to `-22312` (PIC slot); clear: `ev[6]` goes to `-22313` (sprite slot). The comment in `l442e` calls bit 7 "sprite", but the slot names say the opposite. | `boot.c:49686`-`49748` | OBSERVED in code; the comment is wrong |
| `l08ce`, sprite layer: `l541a("SPRIT", abyte)` only when the live record's in-combat flag `rec[34]` is set. PIC layer: `l541a("PIC", bbyte)` when `g_a5_27990 == 4`. | `boot.c:96720`-`96790` | OBSERVED in code |
| `l541a` name: `PIC` -> `PIC%c1%03d.tlb` (letter A..F by id band); other types -> `"%s%s"` (type, num). For SPRIT the file is `SPRIT` + a digit string. | `boot.c:96584`-`96635` | OBSERVED in code |
| `SPRIT.TLB` items: ids 1, 10, 11, 13, 19, 22, 25, 32, 36, 37, 38, 40, 42, 43, 45, 48, 51, ... (no 4) | install, `art_convert.parse` | MEAS |
| `PICA.TLB` ids: 2, 3, 4, 7, 8, 9, 16, 17, 20, 26, 27, 28, 30, 33, 34, 39, 41, 46, 47, 49, 57, 58, 67, 70, 71, 73, 75 (the id table's pointer is the master entry index; id 4 is entry 3) | install | MEAS |
| Ids in no PIC master (1..239): 1, 5, 6, 10..15, 18, 19, 21..25, 29, 31, 32, 35..38, 40, 42..45, 48, 50..56, 59..66, 68, 69, 72, 74, 76..79, 82..86, 89..91, 93, 95..97, 99, 100, 104, 107, 108, 110, 111, 114..116, 125, 127, 232..239. The band 200..226 is **not** free (PICE/PICF hold it). | install | MEAS |
| The converter writes `ev[7] = 0` for every event (`tools/geo.py` `set_combat`, `set_message`), so every converted picture is a **sprite** request. | `tools/geo.py:303`-`310`, `516`-`522` | MEAS |
| The binder `tools/gfx_event_picture.py` refuses `ev[7] != 0` "(a pic)". Its premise is the reverse of the code. | `tools/gfx_event_picture.py` `bind_bytes` | MEAS; follow-up, not changed here |

## 2. Event chain on the walk (MEAS from GEO010; sha `63ef63de`, the DOS work copy's file)

| event | type | text (bytes 4..5) | cell hook | chain (byte 3) | note |
|---:|---|---:|---|---:|---|
| 1 | message | 2 (SEVERAL ORCS) | **none** | 0 | not reachable by a walk on this map |
| 17 | combat (4 x monster 3) | 2 | FRUA (col 0..1, row 11..13) | 0 | the walk's fight; its intro is text 2 |
| 19 | passage | - | (col 4, row 15) | 0 | the start cell (PoR 15,4) |

## 3. DOS windows (OBSERVED; screenshots `data\work\frua-dos-shots\T14q\`)

Setup for each window: the work copy `data\work\frua-dos\game` (area-2 walls build), party TESTA/TESTB, keys
`space space esc`, `t e s t enter` (UA's own prompt; no PoR codeword typed), `p a down down a down a esc b`, then the
25-key A3 walk. The only changed files are `PORSLICE.DSN\GEO010.DAT` and, where stated, one per-id file in the design.
`--visible` on every start; the driver was run without `-I`.

| window | PID | GEO010 event 17 bytes (6, 7) | files added | result | shot |
|---|---:|---|---|---|---|
| (stop 1) | 39444 | restored (0, 0) | none | stopped; backup `frua-dos-backup-T14q` | - |
| **W1** | 13060 | (4, 128) | none (design and root clean) | orc intro text + **a picture drawn**; no error; status 14,1 | `w1-03-walk.png` |
| (stop 2) | 13060 | | | stopped; backup `-r2` | |
| **W2** | 26492 | (235, 128) | `PORSLICE.DSN\PICF1235.TLB` (root clean) | orc intro text + **the PoR orc drawn**; no error; status 14,1 | `w2-02-walk.png` |
| (stop 3) | 26492 | | | stopped; backup `-r3` | |
| **W-S1** (sprite control) | 28232 | (1, 0) | none | orc intro text + **a sprite drawn** in the 3-D view; no error | `ws1-01-walk.png` |
| (stop 4) | 28232 | | | stopped; backup `-r4` | |

Not run: W3 (root placement; not needed, W2 drew); W4 (the combat event is the walk's event, and W1 and W2 already show
its picture); a re-run of A4g's exact failing bytes (6, 0) in a clean window (A4g observed it in three runs, and
`v-sprite4-spr0` is byte-identical to the A4g bind, sha `dd1fe075`; it is built in `data\work\gfx-t14q\`).

**Reading.** W-S1 and A4g differ only in byte 6 (1 against 4), with byte 7 = 0 in both. The sprite id 4 is the only
one missing from SPRIT, so the contrast is OBSERVED. The mechanism (an absent item gives `DISK READ ERROR`) is
HYPOTHESIS.

## 4. Palette and picture identity (OBSERVED; reader: stdlib PNG, scratchpad, not committed)

Method: `ac.parse` + `_convert_entry` + `gfx_pic_convert.decode_picture` (with a palette placeholder) gives the 88x88
index grid of a picture item; the screenshot pane is sampled at an 88x88 grid starting at box (56,106)-(232,318); the
offset search picks the best of +-3 pixels. A match is within 30 per channel. The W1 and W2 best offsets are the same
(dx=-1, dy=+2).

| check | result |
|---|---|
| W1 pane vs stock `PICA.TLB` sub 3 (id 4), mapping `pal[idx]` with its 224 stock colours | **0.999** per-pixel agreement |
| W1 pane vs the same, mapping `EGA[idx]` | 0.084 of pixels share a colour with EGA at all (no per-pixel map) |
| W2 pane vs `PICF1235.TLB` own palette item (= EGA RGB, 16 entries) | **1.000** per-pixel agreement |
| W2 pane vs the stock PICA palette | 0.179 |
| PoR screen (`data\work\por-text\ev-oos-ceiling\shots\abnormal-01-after-e1.png`, 2x, origin (56,99)) dominant colour per index vs the file palette | the same for all 13 indices used (0 DIFF); A4g section 3 said 5 differ (not reproduced) |

So: **the PIC arm applies the picture's own palette item**, and the W1 result shows it is the stock item's palette.
The A4g claim of a non-EGA PoR palette is not reproduced by this reader. The PoR screen pane is not the EGA default
only if A4g's grid was right, which these numbers do not show.

## 5. Where the event picture must live in DOS (OBSERVED for the PIC arm)

- A **design-local** per-id file, named by the band letter (`PICF1235.TLB` for id 235, `PICA1004.TLB` for id 4), works
  with the root clean (W2). The root is not needed for a per-id PoR picture.
- With **no** per-id file, the PIC arm still draws the stock PICA item of that id (W1), so a stock id needs no file.
- The **sprite** arm (byte 7 = 0) reads root `SPRIT.TLB` by id; a PoR picture cannot be bound there. Byte 7 must be
  128 for a picture.

## 6. Files

- New: `docs/gfx-a4h-event-picture-arm.md` (this note).
- Data (git-ignored, `data\work\`): `gfx-t14q\` (the four GEO variants, `PICF1235.TLB` copy, sha list), backups
  `frua-dos-backup-T14q`, `-r2`, `-r3`, `-r4` (each `SHA256SUMS.txt`; each holds SAVE, START.DAT and PORSLICE.DSN),
  screenshots `frua-dos-shots\T14q\` (`w1-00..03`, `w2-00..02`, `ws1-00..01`, `analysis\pane-crop-x1.png`).
- Repo code: **unchanged** (no tool, no test). Scratch scripts live in the session scratchpad, not in the repo.
- Restore: `data\work\frua-dos\game\PORSLICE.DSN\GEO010.DAT` = stock sha `63ef63de`; the whole design folder equals
  backup `frua-dos-backup-T14q` file for file; `DISK2` root PIC, CPIC1, SPRI0 and BIGP0 test files: none. Root combat
  and picture masters (`CPIC`, `DUNGCOM`, `WILDCOM`, `PICA`, `SPRIT`, `COMSPR`, `BIGPIC`) equal the install by sha;
  `8X8DC` and `BACK` are the area-2 walls-build files (unchanged in this task).

## 7. Stops

Stops 1 to 4 of 5, each after a SAVE backup and a message in the thread. Stop 5 unused. The stop tool stopped only
the recorded PID each time (39444, 13060, 26492, 28232). No window is running now.

## 8. Next steps

1. Fix the wrong premise in `tools/gfx_event_picture.py` (its refusal of `ev[7] != 0`) and `docs/geo-format.md:191`
   (bit 7 meaning), with a test: byte 7 = 128 is the PIC arm, 0 the sprite arm.
2. Converter: write byte 7 = 128 for a picture (`tools/por_text_event.py`, `por_encounter_events.py`), and bind a
   per-id file by the band letter. Then re-run the A4g matrix.
3. Palette: one pane reader for both the PoR shot and the DOS shot before the A4g five-index claim is kept or dropped.
4. Not established: why the sprite arm reports `DISK READ ERROR` for a missing item (trace the `l541a` read); the exact
   status-cell convention (the hook at FRUA row 13 against the displayed 14).

Labels summary: OBSERVED: the arm bit and its effect (W1, W2, W-S1), the stock-id draw (W1), the own-palette
application (W1, W2), the id-contrast in the failure (W-S1 against A4g). MEAS: the SPRIT and PICA id tables, the chain
and hooks, the converter byte 7 = 0. HYPOTHESIS: the missing-item mechanism, the master fallback for a stock id, the
A4g five-index claim being a reader error. ASSUME: the off-by-one status cell.
