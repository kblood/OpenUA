# Q-D7 run: full-size area-2 master in the 23-GEO PORSLICE variant (SLICEA)

**Status: HANGS (window A, SLICEA.DSN, PID 51464). Window B SKIPPED (rule: only if A draws). Score A run; score B not
run. `playable: false`.** The run tests the full-size area-2 master (`8X8DC.TLB`, sha12 29a6f3d5bb9d) in a PORSLICE
variant with GEO028..033 removed. Brief: T15.8 and the Q-D4b template (`docs/gfx-q-d4b-run.md`). Action log (every start,
stop and key batch, written before it was done): `data\work\frua-dos-shots\QD7\action-log.txt`.

## Result

- **Verdict A: HANGS.** The start view drew (walls, door, floor, location 15,4), then no key changed anything: `left`
  (2 s), `up` (2 s, then 8 s total), and `esc` (2 s). OBSERVED, shots `10` to `14`.
- **Verdict B: SKIPPED.** The brief runs window B only if A draws.
- OBSERVED, start view: `10-after-b-start-view.png`. Location 15,4, time 12:00 AM, party GENA and GENB. Walls and door drawn
  as in Q-D4b.
- OBSERVED, `11-after-left-2s.png`, `12-after-up-2s.png`, `13-after-up-8s.png`, `14-after-esc-2s.png`: all identical to
  `10`. No turn, no step, no message. This is the HANGS case in section 5 of `docs/gfx-q3-area2-hang.md`.
- OBSERVED, no DISK READ ERROR and no other on-screen message at any point.
- Log `data\work\dosbox-x\run\frua-dosbox-x-20261205-115634.log` holds one `INT 21h READ warning: ... CX=7ffeh exceeds 64KB,
  truncating to 7ffeh` line (OBSERVED). `docs/gfx-q-d4b-run.md` already records that line in logs of runs that did not
  freeze, so it is not a hang signature (MEAS, the earlier run docs).

## Setup (MEAS unless marked)

- Pre-check: `tasklist` showed no DOSBox-X process. Hashes (sha256, 12 chars) matched: `game\DISK2\8X8DC.TLB` 385040217082,
  `game\START.DAT` e2c1edc5beb1, `game\PORSLICE.DSN\GEO010.DAT` 63ef63de71fc.
- Backup `data\work\frua-dos-backup-QD7\` (whole `game\` folder, `frua-dos.conf`, `.frua-dos-workarea.json`). `diff -r` of the
  work `game` against the backup: identical before the run.
- Variant A: `data\work\gfx-qd7\SLICEA.DSN` (23 GEO files GEO005..027, `GAME001.DAT`, `SAVE\` with GENA, GENB, TESTA,
  TESTB and the stock party files) copied whole into `game\SLICEA.DSN` before DOSBox-X launched. The 25 entries match
  `variants.json` (geo_count 23).
- Master: `data\work\gfx-a3h\area2\full-r0\8X8DC.TLB` copied to `game\DISK2\8X8DC.TLB`; sha12 29a6f3d5bb9d (MEAS).
- START.DAT: `tools/por_frua_dos.start_dat_bytes("SLICEA.DSN")`, 35 bytes, sha12 8e1fb765b89b.
- Design shots: `data\work\frua-dos-shots\QD7\design-SLICEA-used\SLICEA.DSN\` (moved, not deleted, after the stop).

## Window A

- PID 51464, `start --visible`, no `-I`. Conf `data\work\frua-dos\frua-dos.conf`, log `frua-dosbox-x-20261205-115634.log`.
- Boot: `01` (title), `02` and `03` (waiting for the RULE BOOK screen, `RULE BOOK, PAGE (12) / WHAT IS WORD # 1`). Keys
  `t e s t enter` sent only at that screen (`04`, main menu: `CURRENT GAME DESIGN: SLICEA.DSN`, OBSERVED).
- Party path: `p` (`05`), `a` (`06`, roster GENA GENB TESTA TESTB ...), `enter` (`07`, GENA marked), `down enter` (`08`,
  GENB marked), `esc` (`09`), `b` (`10`, start view).
- Test keys: `left` (`11`, 2 s), `up` (`12`, 2 s), wait 6 s (`13`), `esc` (`14`, 2 s). No change in any shot.
- Stop 1 of 3: PID 51464. `send_to_user` message sent first, then the action-log line, then `stop`. The harness
  printed `stopped PID 51464 (forced)`. `tasklist` after: no DOSBox-X process.
- No PoR (`START`) codeword was typed. No PoR keys were sent.

## Restore (MEAS, cmp and diff -r)

- `DISK2\8X8DC.TLB` copied back from the backup: `cmp` equal; sha12 385040217082.
- `START.DAT` copied back from the backup: `cmp` equal; sha12 e2c1edc5beb1.
- `game\SLICEA.DSN` moved (not deleted) to `data\work\frua-dos-shots\QD7\design-SLICEA-used\SLICEA.DSN\` (25 entries).
- `diff -r data\work\frua-dos\game data\work\frua-dos-backup-QD7\game`: identical. Conf and marker `cmp` equal.
- No DOSBox-X process running. `data\work\dosbox-x\run\pid.json` absent. No new window started.

## Score (MEAS; `tools/gfx_p11_dos_score.py`, read-only on the PoR install)

Command: `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py --survey
data/work/por-survey/synth-a-GEO2_20 --area 2 --wd-sets 2,4,1 --case "15,4,6|...10-after-b-start-view.png" --case
"15,4,4|...11-after-left-2s.png" --out data/work/frua-dos-shots/QD7/score-A.json` (absolute `C:/` paths for the shots;
exit 0).

| Case | Screenshot | Scanned box | Fixed box |
| --- | --- | --- | --- |
| 15,4 facing W (6) | `10-after-b-start-view.png` | 99.85 | 97.31 |
| 15,4 facing S (4) | `11-after-left-2s.png` | 69.49 | 68.27 |

Score B: not run (window B skipped). The facing-S case is not a turned view: the screenshot is identical to the start shot
(the view never turned). W scores high and S low on the same frame, which fits the view facing W. Facing W at the start is
still ASSUME (the compass needle is not read at this size). Q-D4b's facing-S shot did turn and scored 98.53; this one does
not, so it is a weaker comparison.

## Deviations from the brief (disclosed)

1. **Extra screenshots** `01` to `03` (boot and title screens while waiting for the RULE BOOK screen), `04` (after the
   protection word, to confirm the main menu), and `09` (after `esc`, before `b`). They do not change any step; they only
   add evidence.
2. **Facing at the start** is ASSUME W (as in Q-D4b). Not read from the compass.
3. **Forced stop.** The harness reported `stopped PID 51464 (forced)`. No other process was touched.
4. **Score sample.** The brief's second scoring case (after-left shot) is a non-turn frame, so it is a weaker check than
   Q-D4b's turned frame (see Score).
5. **Shot order.** Score ran after the restore, as the brief's step order says (step 8 before step 9). Restore and move
   were done in one command, so the restore `cmp`/`diff` were checked before the score ran.

## What the result means

- **A hangs** (HYPOTHESIS, one run): the GEO028..033 set-16 rebinding (rank 3 in `docs/gfx-q3-area2-hang.md` section 4) is
  NOT the cause. Removing those six GEOs did not cure the start-view hang, so the hang needs something else in the slice:
  either rank 1 (resident size of the remaining 23 GEOs) or rank 2 (the content of GEO008..010, the sets 14, 15, 16 files).
- Window B was not run, so this run does not separate rank 1 from rank 2. The B run (29 GEOs with GEO028..033 rebound to
  stock set 13) would test whether the set-16 rebinding matters with a full GEO count, but it is only useful if A draws. A
  hung A is the stronger result here.
- The result rests on one window (A) with no repeat. The Q-D4b party-screen freeze did not recur: the SAVE folder was in
  place before launch, and the roster drew (`06`).
- Nothing in `docs/` other than this file was changed. No commit or push. No PoR keys or codeword were used.

## Labels

OBSERVED: the shots, the menu text, the hang (no key response for 8 s). MEAS: the hashes, the restore results, the scores.
HYPOTHESIS: the rank reading in "What the result means". ASSUME: facing W at the start.
