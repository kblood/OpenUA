# Q-D9 run: PORSLICE start area GEO010 with the cell event hooks cleared (SLICED.DSN)

**Status: DRAWS (window, SLICED.DSN, PID 12292). One window used (stop 1 of 2). `playable: false`.** The run asks whether
the hang of Q-D8 (`docs/gfx-q-d8-run.md`) needs the cell event hooks. Q-D8 ran the same area-2 full-size master
(`8X8DC.TLB`, sha12 29a6f3d5bb9d) in the single-area design SLICEC.DSN, where the start view drew and no key changed it.
Here the design is SLICED.DSN: the same GEO010 as GEO005, with every cell's event hook (MAP byte 4) cleared (126 cells).
Template: `docs/gfx-q-d8-run.md` (same harness, keys, checks, backup, restore and layout). Action log (every start, stop
and key batch, written before it was done): `data\work\frua-dos-shots\QD9\action-log.txt`.

## Result

- **Verdict: DRAWS.** The start view drew (walls, door, floor, location 15,4, facing W). `left` changed the view within
  2 s. OBSERVED, shots `15` and `16`.
- MEAS, MD5 of the frames (all of `data\work\frua-dos-shots\QD9\`):

  | Shot | File | MD5 | Note |
  | --- | --- | --- | --- |
  | 15 | `15-after-b-start-view.png` | `d157c3c34fa0e99a880267768a6b3bfc` | start view, 15,4 |
  | 16 | `16-after-left-2s.png` | `0b81d1e67397d95857f230d86c72903b` | `left`, 2 s; view turned (compass S) |
  | 17 | `17-after-up-2s.png` | `9a22aeb101c31e1e8747e1d1c848d1c6` | `up`, 2 s; still 15,4 |
  | 18 | `18-after-up-8s.png` | `00a337df81f71c19956cd550ff9f7376` | 6 s more, no key |
  | 19 | `19-after-left-2s-repeat.png` | `fd8410d3c8ff4ad6bc0982995933bf85` | `left`, 2 s (repeat) |
  | 20 | `20-after-up-2s-repeat.png` | `4abd64310f8f0b2c82b0ea754dcd9ab1` | `up`, 2 s (repeat); location 0,4 facing E, 12:01 AM |

  Every frame after the start differs from the start and from the one before it. The Q-D8 frames were all one MD5
  (`75dc770c...`), so the two runs differ at the first key.
- OBSERVED, start view `15-after-b-start-view.png`: location 15,4, time 12:00 AM, party GENA and GENB, first-person view
  with cyan sky, grey walls, a wooden door on the left wall and an orange floor. Same picture as the Q-D8 start.
- OBSERVED, `16-after-left-2s.png`: the wall art and the compass changed (needle at S), so the view turned.
- OBSERVED, `20-after-up-2s-repeat.png`: location 0,4 facing E, a different wall texture. The party moved across the
  area between shots 19 and 20. The `esc` test of step 5 was not needed (the view responded).
- OBSERVED, no DISK READ ERROR and no other on-screen message in the shots.
- Log `data\work\dosbox-x\run\frua-dosbox-x-20261205-121605.log` (62 lines) holds the same two lines as Q-D8:
  `INT 21h READ warning: DX=ba08h CX=7ffeh exceeds 64KB, truncating to 7ffeh` and
  `No translation support (to host) for code page 0`. No DISK READ ERROR line.

## Setup (MEAS unless marked)

- Pre-check (Saturday 2026-12-05, 12:15 local; the weekday window of `docs/gfx-plan-q2.md` section 0 does not apply):
  `tasklist` showed no DOSBox-X process. Hashes (sha256, 12 chars) matched: `game\DISK2\8X8DC.TLB` 385040217082,
  `game\START.DAT` e2c1edc5beb1, `game\PORSLICE.DSN\GEO010.DAT` 63ef63de71fc.
- Backup `data\work\frua-dos-backup-QD9\` (whole `data\work\frua-dos\game`, `frua-dos.conf`, `.frua-dos-workarea.json`).
  `diff -r` of the work `game` against the backup: identical before the run. `cmp` of conf and marker: equal.
- Design: `data\work\gfx-qd7\SLICED.DSN` (GAME001.DAT, GEO005.DAT, `SAVE\` with 14 files) copied whole into
  `data\work\frua-dos\game\SLICED.DSN` before DOSBox-X launched. `diff -r` against the source: identical. GEO005.DAT sha12
  96cacca1ec02 (MEAS; `data\work\gfx-qd7\SLICED.json`: cleared 126, GEO = GEO005.DAT).
- Master: `data\work\gfx-a3h\area2\full-r0\8X8DC.TLB` copied to `game\DISK2\8X8DC.TLB`; sha12 29a6f3d5bb9d (MEAS).
- START.DAT: `tools/por_frua_dos.start_dat_bytes("SLICED.DSN")`, sha12 92bc0ee8a493 (MEAS; first recorded here).
- Start checks: `start --visible --dry-run`, all PASS.
- Design shots: `data\work\frua-dos-shots\QD9\design-SLICED-used\SLICED.DSN\` (moved, not deleted, after the stop).

## Window (PID 12292)

- `por_frua_dos.py start --visible`, conf `data\work\frua-dos\frua-dos.conf`, log `frua-dosbox-x-20261205-121605.log`.
- Boot: `01` (title), `02` to `05` (UA title, then the UA title screen, RULE BOOK not yet), `06` and `07` (window
  minimized: PrintWindow returned a 28 px icon; see deviations), `08` (RULE BOOK, `PAGE (1) / WHAT IS WORD # 4`).
  Keys `t e s t enter` were sent only at that screen. `09`: main menu, `CURRENT GAME DESIGN: SLICED.DSN`, OBSERVED.
- Party path: `p` (`10`), `a` (`11`, roster GENA GENB TESTA TESTB ...), `enter` (`12`, GENA marked), `down enter` (`13`,
  GENB marked), `esc` (`14`), `b` (`15`, start view).
- Test keys: `left` (`16`, 2 s), `up` (`17`, 2 s), wait 6 s (`18`), `left` (`19`, 2 s, repeat), `up` (`20`, 2 s, repeat).
- Stop 1 of 2: PID 12292. `send_to_user` message sent first, then the action-log line, then `stop`. The harness printed
  `stopped PID 12292 (forced)` and the command reported exit code 2 with that line. `tasklist` after: no DOSBox-X process.
  `data\work\dosbox-x\run\pid.json` absent.
- No PoR (`START`) codeword was typed. No PoR keys were sent.

## Restore (MEAS, cmp and diff -r)

- `DISK2\8X8DC.TLB` copied back from the backup: `cmp` equal; sha12 385040217082.
- `START.DAT` copied back from the backup: `cmp` equal; sha12 e2c1edc5beb1.
- `game\SLICED.DSN` moved (not deleted) to `data\work\frua-dos-shots\QD9\design-SLICED-used\SLICED.DSN\` (GAME001.DAT,
  GEO005.DAT, SAVE\).
- Recursive `diff -r` of the work `game` folder against `data\work\frua-dos-backup-QD9\game`: identical. Conf and marker
  `cmp` equal. No DOSBox-X process running. No new window started.

## Score (MEAS; `tools/gfx_p11_dos_score.py`, read-only on the PoR install)

Command: `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py --survey
data/work/por-survey/synth-a-GEO2_20 --area 2 --wd-sets 2,4,1 --case "15,4,6|...15-after-b-start-view.png" --case
"15,4,4|...16-after-left-2s.png" --out data/work/frua-dos-shots/QD9/score.json` (absolute `C:/` paths; exit 0).

| Case | Screenshot | Scanned box | Fixed box |
| --- | --- | --- | --- |
| 15,4 facing W (6) | `15-after-b-start-view.png` | 99.85 | 97.31 |
| 15,4 facing S (4) | `16-after-left-2s.png` | 98.53 | 95.48 |

The start scores equal Q-D8's start (99.85 / 97.31) and Q-D4b's: the wall art reads the same. The facing-S case is a
real turn this time (the Q-D8 facing-S frame was a non-turn frame and scored 69.49 / 68.27), so it is a stronger check
here. Facing W at the start is still ASSUME (the compass needle is not read at this size). Score file:
`data\work\frua-dos-shots\QD9\score.json`.

## Deviations from the brief (disclosed)

1. **Window minimized during boot.** Shot `06` came back as a 28 px icon (the window was minimized), and `07` too. No key
   was sent in that gap. The window was restored by `ShowWindow(SW_RESTORE)` on the MainWindowHandle of PID 12292 only
   (PowerShell, log line in `action-log.txt`). Shot `08` then showed the RULE BOOK. This is a window-state change, not a
   new window or a stop.
2. **Extra screenshots** `01` to `07` (boot and wait screens), `09` (main menu after the word) and `14` (after `esc`,
   before `b`). They add evidence and change no step.
3. **Repeat keys.** The brief's `esc` step (after the 6 s wait) was not run: the view responded, so the brief's rule
   sends the extra `left` and `up` instead. Those are shots `19` and `20`.
4. **Frame numbering** differs from Q-D8's (shots `15` to `20` here for the start and test frames).
5. **Facing at the start** is ASSUME W (as in Q-D4b, Q-D7 and Q-D8). Not read from the compass.
6. **Stop exit code.** The `stop` command returned exit code 2 alongside `stopped PID 12292 (forced)`. The process was gone
   on `tasklist`, and `pid.json` was absent. Not investigated further.
7. **Frames not viewed as images.** `12`, `14`, `18` and `19` were hashed and kept but not opened for reading; their
   MD5s are in the table above.

## What the result means

- **DRAWS, so the event hooks are the cause** (HYPOTHESIS, one run): with the same full-size master, the same GEO010
  wall bytes and the same single-area design, clearing the 126 cell event hooks (MAP byte 4) turns the Q-D8 hang into a
  responsive start. The reading in the brief is the one that applies: the event that fires at or near the start cell
  (event 16 there) together with the full-size sets causes the hang; the wall bytes are not the cause.
- The result rests on one window. The Q-D8 hang had one window as well, so the pair is two runs with one difference (the
  hooks). A repeat of the Q-D8 design (SLICEC.DSN) and a repeat of this one would tighten it. Not run here (one stop used
  of two; the brief allows the second).
- The 0x7ffe read warning is in this log and in Q-D8's, so it is not evidence either way.
- Nothing under `docs/` other than this file was changed. No commit or push. No PoR keys or codeword were used.

## Labels

OBSERVED: the shots, the menu text, the view change after `left` and the move to 0,4, the log lines, the minimized window.
MEAS: the hashes, the MD5 frame comparison, the restore results and the scores. HYPOTHESIS: the event-hook reading in "What
the result means". ASSUME: facing W at the start.
