# Q-D5 run: full-size walls for PoR areas 1 and 4 (single-area designs), DOS

**Status: DRAWS for area 1 and area 4 (both), 2026-12-02 (Wednesday, 22:13-22:16 local, outside the 06:00-15:00
weekday window). `playable: false`.** Brief: `docs/gfx-q13-fullsize-1-4.md` section 5. Hard rules: `docs/gfx-plan-q2.md`
section 0. Method copied from `docs/gfx-q-d4b-run.md` and `docs/gfx-q-d2-run.md`. Action log (every start, stop and key
batch, written before it was done): `data\work\frua-dos-shots\Q-D5\action-log.txt`.

## Result

- **Area 1 (PoR area 1, design `POR1B18.DSN`): DRAWS.** Keys respond, the start view and the turned and stepped views
  draw, and the scorer matches the area-1 survey at 93-97 per cent. Scores in the table below.
- **Area 4 (PoR area 4, design `POR4B21.DSN`): DRAWS.** Same checks, scores 93-99 per cent. One blocked step (a wall
  ahead) was seen and disambiguated by a turn and a step that moved (OBSERVED, shots 17-20).
- **Caveat on area 1 (OBSERVED by eye):** the area-1 start frame (`08-start-view.png`) shows sky, floor and a grass sprite at
  the left, with no wall face clearly in view. "Walls drawn" at 7,4 S rests on the score (97.09 scanned) and on the
  turned and stepped frames (`09`, `10`), where a grey block shows in the middle of the view. Area 4 start (`16`) shows
  wall faces on both sides, which is an unambiguous draw.
- **No hang** in either window. Each key batch got a response within about 2 s.
- **Start cells confirmed on screen (OBSERVED):** area 1 reads `7,4` with the compass on `S` (`08-start-view.png`); area 4
  reads `11,8` with the compass on `S` (`16-start-view-area4.png`). The brief's note on the older area-1 cell (4,7 S,
  T15.13) does not apply: the config start 7,4 S is what the game shows.

## Scores (MEAS; `tools/gfx_p11_dos_score.py`, run by me after each start and turn, reads only files)

Scanned share is the score the scorer reports first; fixed share is the second figure it prints. `--wd-sets` is the
config's `group_blocks`.

| Area | Case (x,y,facing) | Screenshot | Scanned | Fixed | Note |
| --- | --- | --- | --- | --- | --- |
| 1 | 7,4 S (4), start | `08-start-view.png` | 97.09 | 94.83 | survey `synth-area1-GEO1_18`, `--wd-sets 1,3,5` |
| 1 | 7,4 E (2), after `left` | `09-after-turn-left-2s.png` | 96.28 | 93.40 | turned view (brief) |
| 1 | 8,4 E (2), after `up` | `10-after-step-up-2s.png` | 96.69 | 93.30 | step moved 7,4 to 8,4 |
| 4 | 11,8 S (4), start | `16-start-view-area4.png` | 96.89 | 93.79 | survey `synth-area4-GEO4_21`, `--wd-sets 1,5,9` |
| 4 | 11,8 E (2), after `left` | `17-after-turn-left-2s-area4.png` | 99.07 | 93.54 | turned view (brief) |
| 4 | 11,8 E (2), after blocked `up` | `18-after-step-up-2s-area4.png` | 99.07 | 93.54 | identical pixels to shot 17 (blocked step) |
| 4 | 11,9 S (4), after `right`, `up` | `20-after-up-S-2s-area4.png` | 96.97 | 93.71 | step moved 11,8 to 11,9 |

Score files: `data\work\frua-dos-shots\Q-D5\area1-score-start.json`, `area1-score.json`, `area4-score-start.json`,
`area4-score.json`.

Comparison (MEAS): the area-2 full-size run in Q-D4b scored 99.85 / 97.31 (facing W) and 98.53 / 95.48 (facing S). The
areas 1 and 4 numbers sit in the same band on the scanned figure, and a little below on the fixed figure (93-95). No
same-cell cropped score exists in this run, so no cropped-vs-full comparison is made here (see What it means).

## Setup (MEAS unless marked)

- Pre-run: no DOSBox-X process (`tasklist`); `data\work\dosbox-x\run\pid.json` absent (only the old
  `pid.json.stale-QD4-9152`). `diff -rq` of `data\work\frua-dos\game` against `data\work\frua-dos-backup-QD4b\game`:
  **identical** (OBSERVED), so the work copy was in the Q-D4b restore state. Some GEO files show a 22:08 mtime from an
  earlier copy; their content is identical (GEO010 `63ef63de71fc`, cmp equal).
- Backup `data\work\frua-dos-backup-Q-D5\` (game folder incl. `HEIRS.DSN\SAVE`, `PORSLICE.DSN\SAVE`, `TUTORIAL.DSN\SAVE`;
  `frua-dos.conf` and `.frua-dos-workarea.json` cmp equal; `BACKUP-MARKER.txt`). Taken before any change; `diff -r`
  against the live game folder: identical.
- Pre-run hashes (sha12): 8X8DC `385040217082`, BACK `e3b8a926649d`, START.DAT `e2c1edc5beb1`, DUNGCOM `d3b1eaa74a99`,
  WILDCOM `2845d29a6533`, CPIC `425db34ddf3e`, GEO010 `63ef63de71fc`.
- **Area 1 walls:** `data\work\gfx-q2\t-q13\build\walls\area1\8X8DC.TLB` copied to `game\DISK2\8X8DC.TLB`; sha12
  `de53877ed4c1` (verified on the source and the copy). Walls master and the backdrop are the brief's paths.
- **Area 1 backdrop:** `data\work\gfx-a4-T14i\area1\BACK.TLB` copied to `game\DISK2\BACK.TLB`; sha12 `391f487e4493`
  (white sky, EGA 15).
- **Area 1 design:** `data\work\gfx-p11\1\POR1B18.DSN` (GAME001.DAT, GEO005.DAT, sha12 of GEO005 `660ef6dbf967`) copied
  to `game\POR1B18.DSN\`, with `SAVE\` created **before** launch (rule 2). Party files: GENA.CCH, GENB.CCH, TESTA.CCH,
  TESTB.CCH copied from `game\PORSLICE.DSN\SAVE\` (see Deviations 1).
- **Area 1 START.DAT:** `tools/por_frua_dos.start_dat_bytes("POR1B18.DSN")`, 35 bytes, sha12 `da72240c36fd`.
- **Area 4 walls:** `data\work\gfx-q2\t-q13\build\walls\area4\8X8DC.TLB` to `game\DISK2\8X8DC.TLB`; sha12 `bd5aa1fdec9b`.
- **Area 4 backdrop:** `data\work\gfx-p10\final\backdrop\area4\BACK.TLB` to `game\DISK2\BACK.TLB`; sha12 `e3b8a926649d`
  (cyan sky, EGA 11; same bytes as the work copy's BACK).
- **Area 4 design:** `data\work\gfx-p11\4\POR4B21.DSN` (GEO005.DAT sha12 `0b10e3c7c95d`, the same as the moved copy)
  copied to `game\POR4B21.DSN\`, `SAVE\` created before launch with the same four party files.
- **Area 4 START.DAT:** `start_dat_bytes("POR4B21.DSN")`, sha12 `1f666accd51b` (checked by recomputing the bytes).
- Area 1 design GEO005 `660ef6dbf967` and START.DAT `da72240c36fd` (checked the same way).

## Window

- **Window A (area 1):** PID **17516**, `start --visible` (dry-run first, no process), no `-I`. Log
  `data\work\dosbox-x\run\frua-dosbox-x-20261202-221341.log`. Intro (`01-boot.png`), `space esc` (`02-after-space-esc.png`,
  UA prompt `RULE BOOK, PAGE (9)` checked on screen), then `t e s t enter` at that prompt only (`03-after-test-enter.png`,
  main menu `CURRENT GAME DESIGN: POR1B18.DSN`, `POR GEO1 BLOCK 18 AS AREA 5`). Path `p` (`04`), `a` (`05-add.png`: roster
  GENA, GENB, TESTA, TESTB), `enter down enter` (`06-added.png`, GENA and GENB marked), `esc` (`07`), `b` (`08-start-view.png`).
  Turn `left` (`09`), step `up` (`10`).
- **Window B (area 4):** PID **17756**, `start --visible`, no `-I`. Log `frua-dosbox-x-20261202-221603.log`. Intro
  (`11-boot-B.png`), `space esc` (`12`, UA prompt `RULE BOOK, PAGE (7)` checked on screen), `t e s t enter` (`13`, main menu
  `CURRENT GAME DESIGN: POR4B21.DSN`, `POR GEO4 BLOCK 21 AS AREA 5`). `p a` (`14-add-B.png`), `enter down enter`
  (`15-added-B.png`), `esc b` (`16-start-view-area4.png`, panel `11,8`, compass S). Keys after the start: `left` (`17`),
  `up` blocked (`18`), `right` (`19`, facing S), `up` (`20`, moved to 11,9).
- No freeze in either window. Window B did not hit the party-screen freeze of Q-D4b window 1: the design `SAVE\` existed
  before launch in both windows. Two windows, no freeze; this fits the Q-D4b hypothesis but does not prove it.
- Keys: `space esc` and the protection answer were sent only at the UA prompt. No key reached a PoR codeword (none was
  sent to PoR at all).

## Stops (2 of 4 used)

1. **Stop 1: PID 17516** (window A, area 1), after the area-1 scores. `send_to_user` sent first; action-log line first.
   `por_frua_dos.py stop` printed `stopped PID 17516 (forced)`. Exit code 2 (see Deviations 4). `tasklist`: no DOSBox.
2. **Stop 2: PID 17756** (window B, area 4), after the area-4 scores. `send_to_user` first; action-log line first. Printed
   `stopped PID 17756 (forced)`, exit 2. `tasklist`: no DOSBox; `pid.json` absent.
- Spare stops left: 2 of 4. No further window run.

## Restore (MEAS, cmp and diff -r)

- Both test designs **moved** (not deleted) to `data\work\frua-dos-shots\Q-D5\design-POR1B18-used\POR1B18.DSN\` and
  `design-POR4B21-used\POR4B21.DSN\`. Each holds GAME001.DAT, GEO005.DAT and `SAVE\` with the four party files (sizes
  398/398/452/452, same as copied; the game did not rewrite them, ASSUME from equal sizes and the copy-time mtimes).
- `DISK2\8X8DC.TLB` restored from the backup: cmp equal; sha12 **385040217082**. `DISK2\BACK.TLB` restored: cmp equal;
  sha12 **e3b8a926649d**. `START.DAT` restored: cmp equal; sha12 **e2c1edc5beb1**.
- DUNGCOM, WILDCOM, CPIC, GEO010: cmp equal to the backup (no change in the run).
- Recursive `diff -r data\work\frua-dos\game data\work\frua-dos-backup-Q-D5\game`: **identical** (OBSERVED, after the moves
  and restores). Also `diff -rq` against `frua-dos-backup-QD4b\game`: identical.
- `frua-dos.conf` and `.frua-dos-workarea.json`: cmp equal to the backup.
- No DOSBox-X process running after stop 2 (`tasklist`, no match). `data\work\dosbox-x\run\pid.json` absent.

## Deviations from the brief (disclosed)

1. **Party files.** The brief says copy "party files" from `PORSLICE.DSN\SAVE`. I copied the four files Q-D4b used
   (GENA.CCH, GENB.CCH, TESTA.CCH, TESTB.CCH), not the whole folder (14 files). The roster then showed the same four
   names as Q-D4b (`05-add.png`, `14-add-B.png`).
2. **Extra keys.** `space esc` before the UA prompt (as Q-D2 and Q-D4b did). In area 4 the brief's one turn and one step
   were followed by a blocked step at 11,8 E (shot 18) and then `right` and `up` (shots 19, 20) to show the block was a
   wall, not a freeze. Both are in the action log.
3. **Start facing read on screen.** The compass shows S in both start views (`08`, `16`). Q-D4b could not read it and
   ASSUMED W; here it is OBSERVED at this image size (the S letter is legible on the dial).
4. **Stop exit code.** Both `stop` calls printed `stopped PID n (forced)` and exited 2. The PID was the recorded one, and
   no other process was touched (`tasklist`). Logged as seen.
5. **Work copy state at start.** The brief asks for the work copy to be the Q-D4b restore state before the backup. It was
   (`diff -rq`, identical), but some GEO files had a 22:08 mtime. Several DOSBox-X logs from 22:00 to 22:09 today
   (`frua-dosbox-x-20261202-220059.log` to `220901.log`) are not from this run; I did not find which agent wrote them.
   No such process was running when I started.
6. **Design hashes at restore.** The moved design folders were checked by `cmp` of GEO005 against the source (equal) and
   by size of the SAVE files; they were not hashed after the run.
7. **Scorer output file.** `area4-score.json` was written by the 3-case run; the single-case run for shot 16 is in
   `area4-score-start.json`.

## What it means

- **Area 1 and area 4 draw at full size in a single-area design** (OBSERVED, shots 08-20; MEAS scores 93-99 per cent). With
  area 2 (Q-D4b, DRAWS), all three single-area full-size runs draw. The full-size walls do not stop the game drawing
  in any of the three areas tested.
- **Should areas 1 and 4 ship full size instead of cropped? Not decided by this run.** The run shows the full-size build
  draws and matches the survey (scanned 96-99). It does not compare against the cropped build at the same cells, so
  it says nothing about whether full size is better. The only cropped runs on record for area 1 are at 4,7 S (T15.13,
  98.30; not the config's 7,4 S), and none for area 4 at 11,8 S was found in this run. To decide, run the cropped
  builds at 7,4 S (area 1) and 11,8 S (area 4) with the same keys and score both. Two stops remain for that.
- The fixed-box figures (93-95) sit a little below the scanned ones in every case. The scorer's fixed-box method is a
  different crop, so this is a method gap, not a visual fault (HYPOTHESIS, not checked on the images).
- Nothing here touches the ranking in `docs/gfx-q3-area2-hang.md`. No commit or push. No file under `docs/` other than this
  one was changed. No file under `tools/`, `tests/` or `src/` was changed.

