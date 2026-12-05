# Q-D8 run: PORSLICE start area GEO010 in the single-area design (SLICEC.DSN)

**Status: HANGS (window C, SLICEC.DSN, PID 25796). One window used (stop 1 of 2). `playable: false`.** The run asks
whether the area-2 full-size master (`8X8DC.TLB`, sha12 29a6f3d5bb9d) hangs in a single-area design once the only GEO
is the PORSLICE start area GEO010 (sha12 63ef63de71fc). Template and brief: `docs/gfx-q-d7-run.md` (same harness, keys,
checks, restore and layout) and `docs/gfx-q-d4b-run.md` (the POR2B20 design that draws with the same master). Action log
(every start, stop and key batch, written before it was done): `data\work\frua-dos-shots\QD8\action-log.txt`.

## Result

- **Verdict: HANGS.** The start view drew (walls, door, floor, location 15,4). No key changed anything: `left` (2 s),
  `up` (2 s, then 8 s total) and `esc` (2 s). OBSERVED, shots `11` to `15`.
- MEAS, MD5 of the frames: `11-after-b-start-view.png`, `12-after-left-2s.png`, `13-after-up-2s.png`,
  `14-after-up-8s.png` and `15-after-esc-2s.png` are all `75dc770c72315e157726b19c89b196a3`. The frames did not change
  at any point after the start view.
- OBSERVED, start view `11-after-b-start-view.png`: location 15,4, time 12:00 AM, party GENA and GENB, first-person view
  with cyan sky, grey walls, a wooden door on the left wall and an orange floor. Same picture as Q-D4b's start.
- OBSERVED, no DISK READ ERROR and no other on-screen message at any point.
- Log `data\work\dosbox-x\run\frua-dosbox-x-20261205-120605.log` (60 lines) holds one `INT 21h READ warning: DX=ba08h
  CX=7ffeh exceeds 64KB, truncating to 7ffeh` line and one `No translation support (to host) for code page 0` line.
  The 0x7ffe read line is also in logs of runs that did not freeze (MEAS, `docs/gfx-q-d7-run.md`), so it is not a
  hang signature.

## Setup (MEAS unless marked)

- Pre-check (Saturday 2026-12-05, 12:05 local; the weekday window of `docs/gfx-plan-q2.md` section 0 does not apply):
  `tasklist` showed no DOSBox-X process. Hashes (sha256, 12 chars) matched: `game\DISK2\8X8DC.TLB` 385040217082,
  `game\START.DAT` e2c1edc5beb1, `game\PORSLICE.DSN\GEO010.DAT` 63ef63de71fc.
- Backup `data\work\frua-dos-backup-QD8\` (whole `game\` folder, `frua-dos.conf`, `.frua-dos-workarea.json`).
  `diff -r` of the work `game` against the backup: identical before the run. `cmp` of conf and marker: equal.
- Design: `data\work\gfx-qd7\SLICEC.DSN` (GAME001.DAT, GEO005.DAT = GEO010 bytes, `SAVE\` with 14 files) copied whole
  into `game\SLICEC.DSN` before DOSBox-X launched. `diff -r` against the source: identical. GEO005.DAT sha12 63ef63de71fc
  (MEAS, `data\work\gfx-qd7\SLICEC.json`: replaces the POR2B20 GEO005, sha12 9442954777b0).
- Master: `data\work\gfx-a3h\area2\full-r0\8X8DC.TLB` copied to `game\DISK2\8X8DC.TLB`; sha12 29a6f3d5bb9d (MEAS).
- START.DAT: `tools/por_frua_dos.start_dat_bytes("SLICEC.DSN")`, sha12 86e108f6c29b (MEAS; first recorded here).
- Design shots: `data\work\frua-dos-shots\QD8\design-SLICEC-used\SLICEC.DSN\` (moved, not deleted, after the stop).

## Window C

- PID 25796, `por_frua_dos.py start --visible`, conf `data\work\frua-dos\frua-dos.conf`, log `frua-dosbox-x-20261205-120605.log`.
- Boot: `01` (title), `02` and `03` (UA title, not yet the rule book), `04` (RULE BOOK, `PAGE (17) / WHAT IS WORD # 7`).
  Keys `t e s t enter` were sent only at that screen. `05`: main menu, `CURRENT GAME DESIGN: SLICEC.DSN`, OBSERVED.
- Party path: `p` (`06`), `a` (`07`, roster GENA GENB TESTA TESTB ...), `enter` (`08`, GENA marked), `down enter` (`09`,
  GENB marked), `esc` (`10`), `b` (`11`, start view).
- Test keys: `left` (`12`, 2 s), `up` (`13`, 2 s), wait 6 s (`14`), `esc` (`15`, 2 s). No change in any shot.
- Stop 1 of 2: PID 25796. `send_to_user` message sent first, then the action-log line, then `stop`. The harness printed
  `stopped PID 25796 (forced)`. `tasklist` after: no DOSBox-X process. `data\work\dosbox-x\run\pid.json` absent.
- No PoR (`START`) codeword was typed. No PoR keys were sent.

## Restore (MEAS, cmp and diff -r)

- `DISK2\8X8DC.TLB` copied back from the backup: `cmp` equal; sha12 385040217082.
- `START.DAT` copied back from the backup: `cmp` equal; sha12 e2c1edc5beb1.
- `game\SLICEC.DSN` moved (not deleted) to `data\work\frua-dos-shots\QD8\design-SLICEC-used\SLICEC.DSN\` (3 entries:
  GAME001.DAT, GEO005.DAT, SAVE\).
- Recursive `diff -r` of the work `game` folder against `data\work\frua-dos-backup-QD8\game`: identical. Conf and marker
  `cmp` equal. No DOSBox-X process running. No new window started.

## Score (MEAS; `tools/gfx_p11_dos_score.py`, read-only on the PoR install)

Command: `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py --survey
data/work/por-survey/synth-a-GEO2_20 --area 2 --wd-sets 2,4,1 --case "15,4,6|...11-after-b-start-view.png" --case
"15,4,4|...12-after-left-2s.png" --out data/work/frua-dos-shots/QD8/score.json` (absolute `C:/` paths for the shots; exit 0).

| Case | Screenshot | Scanned box | Fixed box |
| --- | --- | --- | --- |
| 15,4 facing W (6) | `11-after-b-start-view.png` | 99.85 | 97.31 |
| 15,4 facing S (4) | `12-after-left-2s.png` | 69.49 | 68.27 |

The start scores match Q-D4b's start (99.85 / 97.31) and Q-D7's start (99.85 / 97.31): the wall art reads the same.
The facing-S case is not a turned view (identical to the start frame), so it is a weak comparison, as in Q-D7. Facing W at
the start is still ASSUME (the compass needle is not read at this size). Score file: `data\work\frua-dos-shots\QD8\score.json`.

## Deviations from the brief (disclosed)

1. **Extra screenshots** `01` to `04` (title and wait screens before the RULE BOOK screen), `05` (after the protection
   word, to confirm the main menu), and `10` (after `esc`, before `b`). They add evidence and change no step.
2. **Frame numbering** differs from Q-D7's by one (the extra boot shot), so the shots are `11` to `15` for the start and
   test frames. The brief's names (start view, after-left, after-up, after-up-8s, after-esc) are the same frames.
3. **Facing at the start** is ASSUME W (as in Q-D4b and Q-D7). Not read from the compass.
4. **Score sample.** The second scoring case (after-left) is a non-turn frame, so it is a weaker check than Q-D4b's
   turned frame.
5. **Forced stop.** The harness reported `stopped PID 25796 (forced)`. No other process was touched.
6. **Restore order.** The design was moved before the master and START.DAT were restored (the brief's step 6 then 7 order).
   `cmp` and `diff -r` were checked after the restore, before the score ran.

## What the result means

- **HANGS, so rank 2** (HYPOTHESIS, one run): with the full area-2 master and a single GEO, the GEO010 content (its wall
  bytes and events) is enough to hang the start view's input. The multi-area design is not needed for the hang. The
  design is the POR2B20 single-area design (same GAME001.DAT and the same master, which draws in Q-D4b) with only GEO005
  swapped for GEO010. So the difference is the GEO010 bytes, not the number of GEOs or the resident size of the slice.
- This also means "removing six GEOs" (Q-D7) did not fix a hang that GEO010 alone reproduces. Q-D7's rank 1 (resident size
  of the remaining GEOs) is therefore unlikely to be the whole story (HYPOTHESIS).
- The result rests on one window. A repeat with the stock GEO005 in the same SLICEC design (should draw) and a second
  GEO010 window would tighten it. Not run here (the brief allows two stops, one used).
- The 0x7ffe read warning is in this log and was in the draws of Q-D4b, so it is not evidence either way.
- Nothing under `docs/` other than this file was changed. No commit or push. No PoR keys or codeword were used.

## Labels

OBSERVED: the shots, the menu text, the hang (no key response for about 8 s), the moved design and the log lines.
MEAS: the hashes, the MD5 frame comparison, the restore results and the scores. HYPOTHESIS: the rank 2 reading and the
resident-size remark in "What the result means". ASSUME: facing W at the start.
