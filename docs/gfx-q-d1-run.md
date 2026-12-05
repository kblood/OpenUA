# Q-D1 run: woman portrait (window W) and two-monster combat (window M), DOS

**Status: RUN, 2026-12-02 (Wednesday, 22:20-22:45 local, outside the 06:00-15:00 weekday window). Stops used: 2 of 3
(PIDs 35000 and 5596). Restore verified (cmp and `diff -r`). No DOSBox-X running. `playable: false`.**
Brief: `docs/gfx-q1d-route.md` section 5. Hard rules: `docs/gfx-plan-q2.md` section 0. Method copied from
`docs/gfx-q-d5-run.md` and `docs/gfx-q-d2-run.md`. Action log (each line written before its action):
`data\work\frua-dos-shots\Q-D1\action-log.txt`. Screenshots: `data\work\frua-dos-shots\Q-D1\` (`W-01` to `W-07`,
`M-01` to `M-12`; none deleted). Measurement script (reads PNGs only):
`data\work\frua-dos-shots\Q-D1\measure_q1d.py`.

Labels: **OBSERVED** = seen on a screenshot (path given) or in the log; **MEAS** = pixel count from a PNG with
`measure_q1d.py`; **ASSUME** = taken without proof; **HYPOTHESIS** = not settled.

## 0. Result in one table

| Window | What was checked | Screenshot | Verdict |
| --- | --- | --- | --- |
| W (woman) | Text 136 at the begin, portrait in the portrait area | `W-07-begin.png` | **Portrait DRAWS; text 136 shows at once (OBSERVED).** Colour match to the PICF1234 palette: **not measured** (see section 2). |
| M (monsters) | Route to the hook; intro text; two monster sprites drawn; colours | `M-11-route-b5.png`, `M-12-combat.png` | **Route followed (5 batches, every readout as predicted); hook fires on key 22; intro text shows; 3 sprites drawn (2 hobgoblin-shaped, 1 troll-shaped, by eye); colours do NOT match the HYPOTHESIS predictions** (see section 3). |

## 1. Setup (MEAS unless marked)

- Pre-run: no DOSBox-X process (`tasklist`); no `data\work\dosbox-x\run\pid.json`. The work copy's
  `frua-dos\game` was in the Q-D5 restore state: `diff -r` against `frua-dos-backup-Q-D1\game` (taken first, see below)
  was identical.
- **Step 0 backup:** `data\work\frua-dos-backup-Q-D1\` (`game\` incl. every `SAVE\`, `frua-dos.conf`,
  `.frua-dos-workarea.json`, `BACKUP-MARKER.txt`). `diff -r` of the work `game` and the backup: identical (OBSERVED).
  `frua-dos.conf` cmp equal.
- Pre-run hashes (sha256, 12 chars), work copy = backup: GEO010 `63ef63de71fc`, START.DAT `e2c1edc5beb1`, root
  `DISK2\DUNGCOM.TLB` `d3b1eaa74a99`, `DISK2\8X8DC.TLB` `385040217082`, `DISK2\BACK.TLB` `e3b8a926649d`, root CPIC
  `425db34ddf3e`.
- **Step 1, SAVE:** all 14 files of `PORSLICE.DSN\SAVE` cmp equal to `frua-dos-backup-D5e\PORSLICE.DSN\SAVE` before the
  first start (MEAS, `save_bad=0`). The design `SAVE\` existed before every start (rule 2).
- **Window W design:** `data\work\gfx-q2\q-d1\woman\PORSLICE.DSN\` non-SAVE files copied to the work design. Hashes after
  copy: GEO010 `60c40b2af579`, PICF1234 `ebf1a8c55565`, root DUNGCOM `d3b1eaa74a99` (stock), START.DAT `e2c1edc5beb1`
  (MEAS, match the brief).
- **Window M design:** `PICF1234.TLB` moved out of the work design to `data\work\frua-dos-shots\Q-D1\moved-for-M\`
  (moved, not deleted). `data\work\gfx-q2\q-d1\combat\PORSLICE.DSN\` non-SAVE files copied. Hashes: GEO010
  `cb0fceb2b017`, CPIC1004 `8fdad010b728`, CPIC1009 `109f6e5e3e14` (MEAS, match the brief); root DUNGCOM `d3b1eaa74a99`
  (stock, unchanged).
- Built folders: `data\work\gfx-q2\q-d1\` (sha prefixes above, checked before use).

## 2. Window W (woman, hook on start)

- DOSBox-X **PID 35000**, `start --visible` (no `-I`), log `data\work\dosbox-x\run\frua-dosbox-x-20261202-222048.log`.
- Keys, in order, each screen checked before the next key:
  1. intro `W-01-boot.png` (SSI / Micromagic logo): `space esc`.
  2. `W-02-after-space-esc.png`: UA prompt `RULE BOOK, PAGE (13)` / `WHAT IS WORD # 4`, checked on screen: `t e s t enter`.
     (UA's own prompt; not a PoR codeword.)
  3. `W-03-after-test-enter.png`: main menu `CURRENT GAME DESIGN: PORSLICE.DSN`: `p`.
  4. `W-04-party-start.png`: party screen: `a down down enter`, then `W-05-roster.png` (TESTA marked): `down enter esc`.
  5. `W-06-party-added.png`: party TESTA (AC 1, HP 37), TESTB (AC 5, HP 27): `b`.
- **`W-07-begin.png`** (OBSERVED): the portrait is drawn in the portrait frame (a woman in a purple robe with a red cape
  and red hair). The text panel reads **"SEATED AT A TABLE IS A RAGGED OLD WOMAN. SHE GREETS YOU. 'WELCOME. FOR THE PRICE
  OF A FEW COPPERS, I WILL TELL YOUR"** (text 136, OBSERVED). The readout reads **3,5** (row 3, col 5, the hook cell as
  the brief states). No route key was sent in W; the text was not advanced (no `enter`).
- Portrait colours (MEAS, `measure_q1d.py`, box x 55..212, y 105..322 of `W-07-begin.png`, 34,069 px; the box holds
  the black frame and background): `0,0,0` 48.9%; `170,0,170` 27.8%; `170,0,0` 10.4%; `255,85,85` 6.4%; `85,85,85` 3.2%;
  `170,85,0` 0.9%; `158,154,154` 0.7%. Every top colour is an exact EGA-16 entry.
- **Colour match: not measured.** The PICF1234 palette item was not decoded in this run, so the on-screen colours were
  not compared with the picture's own palette (ASSUME: the purple robe, red cape and red hair in the screenshot agree
  with the picture by eye). `docs/gfx-q7-portrait-25.md` section 5 already says there is no PoR capture of this screen.
- Stop 1: PID 35000 (see section 5).

## 3. Window M (two monsters; route from the start view)

- DOSBox-X **PID 5596**, `start --visible`, log `frua-dosbox-x-20261202-222252.log`. Intro `M-01-boot.png`, `space esc`
  (`M-02-after-space-esc.png`, UA prompt `RULE BOOK, PAGE (18)` / `WHAT IS WORD # 6`, checked), `t e s t enter`
  (`M-03-after-test-enter.png`, main menu `PORSLICE.DSN`), `p`, `a down down enter` (`M-04-roster.png`), `down enter esc`
  (`M-05-party.png`, TESTA and TESTB), `b` (`M-06-begin.png`, readout **15,4**, facing W, party TESTA and TESTB).
- **Route followed, in five batches, a screenshot after each.** Readout convention: the panel reads row,col
  (`15,4` = col 4, row 15, as the brief's section 3 states). Expected and seen after each batch:

| Batch | Keys | Expected (brief section 3) | Seen | Screenshot |
| --- | --- | --- | --- | --- |
| 1 | `up left up up up` (keys 0-4) | cell (7,14), facing S, readout 14,7 | **14,7, compass S** | `M-07-route-b1.png` |
| 2 | `left left left up` (keys 5-8) | cell (7,13), facing W, readout 13,7 | **13,7, W** | `M-08-route-b2.png` |
| 3 | `left left left up up` (keys 9-13) | cell (5,13), facing N, readout 13,5 | **13,5, N** | `M-09-route-b3.png` |
| 4 | `up up up left` (keys 14-17) | cell (2,13), facing W, readout 13,2 | **13,2, W** | `M-10-route-b4.png` |
| 5 | `up up up left up` (keys 18-22) | cell (3,10), facing S, hook at key 22 | **10,3, S, and the hook text** | `M-11-route-b5.png` |

  No stray event before key 22 (no batch screen showed any text before batch 5).
- **Hook fires on key 22** (OBSERVED, `M-11-route-b5.png`): the text panel reads **"HOBGOBLINS AND A TROLL BLOCK THE WAY."**
  with `PRESS RETURN TO CONTINUE`. This is the intro text of the combat (text shows, OBSERVED).
- Then `enter enter` (as Q-D2). **Combat screen `M-12-combat.png`** (OBSERVED): the party (a blue-armoured figure at the
  front and a portrait in the left panel), two purple-and-peach sprites (hobgoblin-shaped, by eye) side by side in the
  middle, and one tall olive-grey sprite (troll-shaped, by eye) at the bottom centre. Three monster sprites drawn. No
  DISK READ ERROR.
- Colours (MEAS, exact RGB, `measure_q1d.py`, on `M-12-combat.png`):
  - Hobgoblin, left sprite (box x 170..205, y 295..355, 2,100 px): `48,48,56` 44.1% (background), `0,0,0` 21.1%,
    **`170,109,97` 16.6%**, **`113,36,146` 8.1%**, `28,69,85` 2.2%.
  - Hobgoblin, right sprite (box x 222..262, y 295..355, 2,400 px): `48,48,56` 51.8%, `0,0,0` 18.8%,
    **`170,109,97` 14.5%**, **`113,36,146` 7.5%**, `60,138,97` 1.8%.
  - Troll (box x 210..272, y 365..475, 6,820 px): `48,48,56` 61.5%, **`146,134,117` 23.1%**, `0,0,0` 11.1%,
    `146,146,146` 1.2%, `69,117,8` 0.9%.
  - The boxes also hold background and stone, so the shares are box shares, not sprite-only shares. The colours above
    are NOT EGA-16 entries (e.g. `170,109,97`, `113,36,146`, `146,134,117`), so this screen uses the game's own palette.
- **Predicted (brief, HYPOTHESIS):** HOBGOBLIN cyan and light red dominate; TROLL green dominates. **Measured: no cyan, no
  green sprite colour.** The hobgoblins are peach and purple; the troll is grey-tan with a little olive. So the
  predicted colour set is NOT what the stock root shows for these pictures. The Q-D2 orc on the stock root was also
  tan and olive (OBSERVED, `docs/gfx-q-d2-run.md` section 1d), which fits the stock root's colour mapping. (HYPOTHESIS:
  the predicted colours came from the P3 files, not from this screen, so the mismatch is about the prediction, not
  about the draw.)
- Sprite sizes: not measured. By eye at 2x the hobgoblins are about 24x24 and the troll about 24x48 (ASSUME, not
  computed; the bounding boxes from a simple pixel test were contaminated by the party figure and the stone).
- Stop 2: PID 5596 (see section 5).

## 4. Restore (MEAS, cmp and diff -r)

- Window M design swap undone: `CPIC1004.TLB` and `CPIC1009.TLB` **moved** to `moved-for-M\` (not deleted). The woman
  `PICF1234.TLB` was also moved there earlier (section 1). `TEST-ONLY-DO-NOT-SHIP.txt` was not in either built folder
  (see Deviations).
- `GEO010.DAT` copied back from the backup: cmp equal; sha12 **63ef63de71fc** (the area-2 walls build).
- `START.DAT` cmp equal; sha12 **e2c1edc5beb1**. Root `DISK2\DUNGCOM.TLB` cmp equal; sha12 **d3b1eaa74a99**. Root
  `DISK2\8X8DC.TLB` cmp equal; sha12 **385040217082**. Root `DISK2\CPIC.TLB` cmp equal; sha12 **425db34ddf3e**.
  `frua-dos.conf` cmp equal to the backup.
- Recursive `diff -r data\work\frua-dos\game data\work\frua-dos-backup-Q-D1\game`: **identical** (OBSERVED, SAVE
  included; 14 files in `PORSLICE.DSN\SAVE`). No `PICF1*`, `CPIC1*` or `TEST-ONLY*` left in `PORSLICE.DSN`.
- No DOSBox-X process after stop 2 (`tasklist`: no match). `data\work\dosbox-x\run\pid.json` absent.
- The work copy ends on the area-2 walls build (GEO010 `63ef63de`), as the brief requires.

## 5. Stops (2 of 3 used)

1. **Stop 1: PID 35000** (window W), after `W-07-begin.png` and the MEAS. Action-log line written first. The stop
   printed `stopped PID 35000 (forced)`, exit 0. The message to the user was sent **after** the stop command, not
   before (see Deviations 1).
2. **Stop 2: PID 5596** (window M), after `M-12-combat.png`. Message to the user sent first, action-log line first.
   Printed `stopped PID 5596 (forced)`. `tasklist`: no DOSBox.
- Spare stops left: 1 of 3. Not used.

## 6. Deviations from the brief (disclosed)

1. **Stop 1 message order.** The brief says to message the user before every stop. For stop 1 the stop command ran first
   and the message followed, in the same tool batch. The action-log line was written before the stop. Corrected for
   stop 2 and for both window starts.
2. **No `TEST-ONLY-DO-NOT-SHIP.txt`.** The brief names it in the built folders and in the restore step. It is not in
   `gfx-q2\q-d1\woman\PORSLICE.DSN` or `combat\PORSLICE.DSN` (listed before use), so nothing of that name was copied or
   removed. Nothing depends on it.
3. **Extra key `space esc`** before the UA prompt (as Q-D2 and Q-D5). Not in the brief's key list; the intro needs skipping.
4. **Screenshot names** differ from the brief (`W-05-roster`, `W-07-begin`; `M-11-route-b5` for the after-route shot,
   `M-12-combat` for the combat). The brief's names were `W-05-begin` and `M-02-after-route`/`M-03-combat`. No content
   changed.
5. **Route batches.** The brief sent 23 keys with pace 500 ms and hold 150 ms; this run sent them in five batches with a
   screenshot after each (rule 4). Each batch used the same pace and hold.
6. **Moved, not deleted:** `PICF1234.TLB`, `CPIC1004.TLB`, `CPIC1009.TLB` are in `data\work\frua-dos-shots\Q-D1\moved-for-M\`.
7. **Colour and palette.** The portrait's palette was not decoded from `PICF1234.TLB`, so the portrait colour match is
   not measured (section 2). The monster colours are measured on the screen, not against an expected reference from
   this screen (none exists; the brief's values are HYPOTHESIS).
8. **Compass in W** was not read (only the position `3,5`).

## 7. What it means

- **Window W (OBSERVED, `W-07-begin.png`):** the composite portrait for the woman's event is drawn on the start of the
  walk on the hook, and text 136 shows with it. The portrait is in the portrait area. What is NOT shown: its palette
  against the picture's own palette (MEAS not done). So the woman window passes the draw check, and the colour check
  remains open.
- **Window M (OBSERVED, `M-11`, `M-12`):** the route to the hook works as the brief's cell path says (five readouts
  matched); the hook fires on key 22 with the intro text; the combat draws three monster sprites (two hobgoblin-shaped,
  one troll-shaped, by eye). The on-screen colours (peach, purple, tan-grey, olive) do NOT match the predicted cyan,
  light red and green, which were HYPOTHESIS. So this run shows the monsters draw on the stock root, and it does not
  confirm the predicted colours. The next step would be the picture palette of `CPIC1004`/`CPIC1009` decoded and
  compared with these measured colours, which is not part of this run.
- Nothing here touches the root DUNGCOM or any file under `tools/`, `tests/` or `src/`. No commit or push.
