# Q-D5b run: cropped walls for PoR areas 1 and 4 at the Q-D5 cells, DOS

**Status: DRAWS for area 1 and area 4 (both), 2026-12-02 (Wednesday, 22:27 local onwards, outside the 06:00-15:00
weekday window). `playable: false`.** Mirror of `docs/gfx-q-d5-run.md`: same design folders, same party, same keys,
same cells and views, same scorer arguments. The only change is the wall master: the **cropped** masters
`data\work\gfx-a3h\area1\cropped-r0\8X8DC.TLB` (sha12 d18b888a4a49) and `...\area4\cropped-r0\8X8DC.TLB`
(sha12 0c3da0de5b5a), both verified on copy. Action log (written before every action):
`data\work\frua-dos-shots\Q-D5b\action-log.txt`. Screenshots: `data\work\frua-dos-shots\Q-D5b\` (`01` to `20`).

Labels: **OBSERVED** seen on a screenshot (path given) or read from a log. **MEAS** computed from named files.
**ASSUME** not checked. **HYPOTHESIS** not settled.

## 1. Result

- **Area 1 (`POR1B18.DSN`, cropped): DRAWS.** Keys respond. Start view `08-start-view.png` reads `7,4` and compass `S`;
  turned `09` reads `7,4` and `E`; stepped `10` reads `8,4` and `E` (all OBSERVED on screen).
- **Area 4 (`POR4B21.DSN`, cropped): DRAWS.** Start `16-start-view-area4.png` reads `11,8` and `S`; turned `17` reads
  `11,8` and `E`; `right` then `up` gave `20-after-up-S-2s-area4.png` reading `11,9` and `S` (OBSERVED).
- **No hang** in either window; each key batch got a response within about 2 s (OBSERVED, shots `09`, `10`, `17`, `19`, `20`).

## 2. Side-by-side: full (Q-D5) vs cropped (Q-D5b)

Scanned and fixed shares from `tools/gfx_p11_dos_score.py` (MEAS; the scorer reads files only). Difference = full minus
cropped, in percentage points (positive means full-size scores higher). Survey renders are the scorer's reference
(`label_model: survey render`), not a PoR capture.

| Area | View (x,y,facing) | Full: shot (scanned / fixed) | Cropped: shot (scanned / fixed) | Diff scanned / fixed | Identical screenshot? |
| --- | --- | --- | --- | --- | --- |
| 1 | 7,4 S, start | Q-D5 `08` (97.09 / 94.83) | Q-D5b `08` (96.19 / 93.93) | +0.90 / +0.90 | no |
| 1 | 7,4 E, after `left` | Q-D5 `09` (96.28 / 93.40) | Q-D5b `09` (96.18 / 93.32) | +0.10 / +0.08 | no |
| 1 | 8,4 E, after `up` | Q-D5 `10` (96.69 / 93.30) | Q-D5b `10` (96.69 / 93.30) | 0.00 / 0.00 | **yes** (sha256 e9a31a2d7374 both) |
| 4 | 11,8 S, start | Q-D5 `16` (96.89 / 93.79) | Q-D5b `16` (96.62 / 93.38) | +0.27 / +0.41 | no |
| 4 | 11,8 E, after `left` | Q-D5 `17` (99.07 / 93.54) | Q-D5b `17` (99.07 / 93.54) | 0.00 / 0.00 | **yes** (sha256 43f318781a00 both) |
| 4 | 11,9 S, after `right`, `up` | Q-D5 `20` (96.97 / 93.71) | Q-D5b `20` (96.62 / 93.25) | +0.35 / +0.46 | no |

Where the screenshots differ, the pixels differ only in small areas (MEAS, scored inside the view box 56,107 to 232,320):

| View | differing pixels (of 37,488) | where (box-relative bbox) |
| --- | ---: | --- |
| A1 start 7,4 S | 344 | 16,78 to 80,104 (the grey wall block in the view centre-left) |
| A1 turn 7,4 E | 40 | 160,80 to 176,88 (a small wall piece at the right edge) |
| A1 step 8,4 E | 0 | none |
| A4 start 11,8 S | 244 | 0,4 to 172,76 (the far wall faces and the top of the view) |
| A4 turn 11,8 E | 0 | none |
| A4 step 11,9 S | 212 | 0,4 to 18,25 (the upper-left corner) |

## 3. Recommendation (a recommendation, not a decision)

- **Area 1: ship full size.** Full is equal or higher on all three views, by 0.00 to 0.90 scanned points; the largest
  gap is the start view the player sees first (+0.90 / +0.90). This is a recommendation based on the scorer only.
- **Area 4: ship full size.** Full is equal or higher on all three views (0.00 to +0.35 scanned; +0.27 to +0.46 fixed on
  the two views that differ). Same caveat.
- **Why not stronger:** the gaps are under one point, every view is one screenshot per build, and the scorer measures
  match to a synthetic survey render, not to the PoR game (HYPOTHESIS: a higher share means closer to PoR; not checked by
  eye against PoR). The two views that match exactly show the two builds are the same where the walls do not differ.
- **Cost, against shipping full (MEAS, `docs/gfx-q13-fullsize-1-4.md` section 3):** a full-size design loads 150,732
  bytes of walls against 105,660 cropped. Both draw in DOS. If memory on the target machines is tight, that 45 KB is the
  trade (ASSUME: it matters on the Falcon and TT; not measured here).

## 4. Setup (MEAS unless marked)

- Pre-run: no DOSBox-X process; `data\work\dosbox-x\run\pid.json` absent (only `pid.json.stale-QD4-9152`). Work `game`
  vs `data\work\frua-dos-backup-Q-D5\game`: **identical** (`diff -rq`, OBSERVED). Conf cmp equal to the Q-D5 backup.
- Backup taken before any change: `data\work\frua-dos-backup-Q-D5b\` (game folder, `frua-dos.conf`,
  `.frua-dos-workarea.json`, `BACKUP-MARKER.txt`). `diff -r` against the live game folder: identical (OBSERVED).
- **Area 1:** `DISK2\8X8DC.TLB` <- `gfx-a3h\area1\cropped-r0` (sha12 d18b888a4a49, verified on copy); `DISK2\BACK.TLB` <-
  `gfx-a4-T14i\area1\BACK.TLB` (391f487e4493); `POR1B18.DSN` <- `gfx-p11\1` (GAME001.DAT 388 bytes, GEO005.DAT 12,962 bytes,
  sha12 660ef6dbf967); `SAVE\` created before launch with GENA, GENB, TESTA, TESTB `.CCH` from `PORSLICE.DSN\SAVE`;
  `START.DAT` = `start_dat_bytes("POR1B18.DSN")`, sha12 da72240c36fd.
- **Area 4:** `DISK2\8X8DC.TLB` <- `gfx-a3h\area4\cropped-r0` (sha12 0c3da0de5b5a); `DISK2\BACK.TLB` <- `gfx-p10\final\backdrop\area4`
  (e3b8a926649d); `POR4B21.DSN` <- `gfx-p11\4` (GEO005.DAT sha12 0b10e3c7c95d); same four `.CCH` in `SAVE\`, created
  before launch; `START.DAT` = `start_dat_bytes("POR4B21.DSN")`, sha12 1f666accd51b.
- Launch: `tools/por_frua_dos.py start --visible --dry-run` (all checks PASS, no process), then `start --visible`, no `-I`.
  Window A (area 1): PID **22872**, log `data\work\dosbox-x\run\frua-dosbox-x-20261202-222817.log`. Window B (area 4): PID
  **25368**, log `frua-dosbox-x-20261202-223004.log`.

## 5. Keys and screens (OBSERVED, each checked on the screen before the next key)

Window A (PID 22872): `space esc` (`01`, `02`: UA prompt `RULE BOOK, PAGE (5)`), `t e s t enter` at that prompt only
(`03`: main menu `CURRENT GAME DESIGN: POR1B18.DSN`, `POR GEO1 BLOCK 18 AS AREA 5`), `p` (`04`), `a` (`05`), `enter down enter`
(`06`), `esc` (`07`), `b` (`08`: 7,4 S), `left` (`09`: 7,4 E), `up` (`10`: 8,4 E).

Window B (PID 25368): `space esc` (`11`, `12`: UA prompt `RULE BOOK, PAGE (18)`), `t e s t enter` at that prompt only (`13`:
main menu `POR4B21.DSN`, `POR GEO4 BLOCK 21 AS AREA 5`), `p a` (`14`), `enter down enter` (`15`), `esc b` (`16`: 11,8 S),
`left` (`17`: 11,8 E), `right` (`19`: 11,8 S), `up` (`20`: 11,9 S).

- The blocked step at 11,8 E that Q-D5 took as shot `18` was not repeated here (see deviations).
- No key reached a PoR codeword; none was sent to PoR.

## 6. Scorer commands (run once for the start and once for the turned and stepped views; reads files only)

```
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py \
  --survey data/work/por-survey/synth-area1-GEO1_18 --area 1 --wd-sets 1,3,5 \
  --case "7,4,4|...\Q-D5b\08-start-view.png" --out ...\Q-D5b\area1-score-start.json
... --case "7,4,2|...\09-after-turn-left-2s.png" --case "8,4,2|...\10-after-step-up-2s.png" --out ...\Q-D5b\area1-score.json
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py \
  --survey data/work/por-survey/synth-area4-GEO4_21 --area 4 --wd-sets 1,5,9 \
  --case "11,8,4|...\16-start-view-area4.png" --out ...\Q-D5b\area4-score-start.json
... --case "11,8,2|...\17-after-turn-left-2s-area4.png" --case "11,9,4|...\20-after-up-S-2s-area4.png" --out ...\Q-D5b\area4-score.json
```

Score files: `data\work\frua-dos-shots\Q-D5b\area1-score-start.json`, `area1-score.json`, `area4-score-start.json`, `area4-score.json`.

## 7. Stops (2 of 3 used)

1. **Stop 1: PID 22872** (window A, area 1), after the area-1 scores. `send_to_user` first; action-log line first. Printed
   `stopped PID 22872 (forced)`, exit 0.
2. **Stop 2: PID 25368** (window B, area 4), after the area-4 scores. `send_to_user` first; action-log line first. Printed
   `stopped PID 25368 (forced)`, exit 0. `tasklist`: no DOSBox; `pid.json` absent.
- One spare stop left. No further window run.

## 8. Restore (MEAS, cmp and diff -r)

- Both test designs **moved** (not deleted) to `data\work\frua-dos-shots\Q-D5b\design-POR1B18-used\POR1B18.DSN\` and
  `design-POR4B21-used\POR4B21.DSN\` (GAME001.DAT, GEO005.DAT, `SAVE\` with the four party files).
- `DISK2\8X8DC.TLB` restored from the backup: cmp equal; sha12 **385040217082**. `DISK2\BACK.TLB`: cmp equal; sha12
  **e3b8a926649d**. `START.DAT`: cmp equal; sha12 **e2c1edc5beb1**.
- DUNGCOM (`DISK2\DUNGCOM.TLB`) sha12 d3b1eaa74a99 and `PORSLICE.DSN\GEO010.DAT` sha12 63ef63de71fc: unchanged (no run wrote them).
- Recursive `diff -r data\work\frua-dos\game data\work\frua-dos-backup-Q-D5b\game`: **identical** (OBSERVED, after the moves
  and restores). `diff -rq` against `frua-dos-backup-Q-D5\game`: identical.
- No DOSBox-X process running after stop 2 (`tasklist`, zero matches).

## 9. Deviations from the brief (disclosed)

1. **Blocked step not repeated.** Q-D5 used a blocked `up` at 11,8 E and then `right` and `up` to tell a wall from a
   freeze. Q-D5b already had that answer from Q-D5 (shot 18 is the same pixels as 17), so it went straight `left`,
   `right`, `up` to 11,9 S. The same cells and views are scored.
2. **Wrong text in the stop-1 message.** The `send_to_user` line before stop 1 said "Area 2 window next". The next window
   was area 4 (the stop-2 message is correct). No area-2 window was run; the action log records the actual sequence.
3. **Path form.** `--case` paths were passed with forward slashes; the score JSON stores them with backslashes. The scores
   are the same kind of file as Q-D5's.
4. **Stop exit code.** Both `stop` calls exited 0 this time (Q-D5's exited 2). The printed text was the same.
5. **Party files and design folders** copied exactly as Q-D5 (four `.CCH`, two design files per folder).

## 10. What it means

- **OBSERVED:** both cropped builds draw at the Q-D5 cells in a single-area design, and the keys respond.
- **MEAS:** on every view the full-size build scores equal or higher than the cropped one (table, section 2). The two
  views that tie are pixel-identical in both builds.
- **Recommendation:** ship **full size** for area 1 and area 4 (section 3). It is a recommendation: the margins are under
  one point, each view is one screenshot, and the score is a proxy against a synthetic survey render.
- No commit, no push, no deletion. No file under `tools/`, `tests/`, `src/` or any other doc was changed. The only new
  doc is this one; the work lives under `data\work\`.
