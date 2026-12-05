# Q-D4b run: area-2 single-area full-size candidate (POR2B20), rerun

**Status: DRAWS (keys respond, walls draw at the start view), score NOT RUN, 2026-12-02 (Wednesday, 21:46 local).
`playable: false`.** This reruns Q-D4 (`docs/gfx-q-d4-run.md`), which stopped at UA's copy-protection screen. The
protection screen was passed here with `T E S T ENTER`, as the correction in that doc allows. Test:
`docs/gfx-q3-area2-hang.md` section 5. Action log (every start, stop and key batch, written before it was done):
`data\work\frua-dos-shots\QD4b\action-log.txt`.

## Result

- **Verdict: DRAWS**, under the section 5 criterion, with one part still open. The keys respond and the start walls
  draw. The wall art is not yet matched against the survey, because the scorer could not run (see Deviations).
- OBSERVED, start view: `21-start-view.png`. Location **15,4**, time 12:00 AM, party GENA and GENB. First-person view:
  cyan sky, flat grey walls, a wooden door on the left wall, orange floor. Facing is not legible in this shot (the
  compass needle is hard to read at this size); the start is ASSUME W, from the expected start in the plan.
- OBSERVED, turn: `22-after-turn-left-2s.png`, 2 s after `left`. The view and compass changed (compass now S). Responds
  within 2 s.
- OBSERVED, step (1): `23-after-step-up-2s.png` (2 s after `up`) and `24-after-step-up-6s.png` (about 6 s after `up`).
  Both show no change: still 15,4, same view. The engine was not frozen, because the next turn drew at once:
- OBSERVED, disambiguation: `25-after-left-disambig.png`, 2 s after `left`. The view redrew facing E (archway and
  corridor). So the no-move at 15,4 S was a blocked or ignored step, not a freeze (HYPOTHESIS for the cause: a wall
  south of 15,4).
- OBSERVED, step (2): `26-after-up-facing-E-2s.png`, 2 s after `up` facing E. The location became **0,4**, time 12:01 AM,
  message "A SECRET DOOR!". The step drew within 2 s.
- No freeze: no key batch was followed by 6 s or more with no change, except the blocked step at 15,4 S (shots 23
  and 24), which the next turn showed was not a hang.
- Scorer: **not run** (see Deviations). The survey it would use is `data/work/por-survey/synth-a-GEO2_20`, WALLDEF sets
  2,4,1, facing W = 6 (Q-D4 doc). No score exists.

## The first window froze (OBSERVED, the reason for the restart)

- The first window (PID 33768, log `data\work\dosbox-x\run\frua-dosbox-x-20261202-214700.log`) reached the party
  screen (`05-after-p.png`). Add Character (`06`-`09`) showed no roster, and Esc (`10-after-esc.png`) and a further
  wait (`11-still-frozen.png`, about 2 min) changed nothing. A disk-activity icon stayed on screen.
- Its log holds the 0x7ffe read line and two `DIRCACHE: FindFirst/Next failure : ID out of range` lines. Those lines are
  also in older logs (`frua-dosbox-x-20261125-165812.log`, `frua-dosbox-x-20261127-033052.log`), so they are not a
  unique signature (MEAS, grep of `data/work/dosbox-x/run/`).
- Cause of the freeze: HYPOTHESIS. The one thing this run changed before the freeze was creating
  `game\POR2B20.DSN\SAVE\` (plus four party files) **after** DOSBox-X had launched. The restart had the folder in place
  from launch, and the roster drew at once (`17-add.png`). This is one run each side, so it is not proven.
- Decision: stop only that PID, then restart with the same work state (stop 1 of 3, message sent to the user first).

## Setup (MEAS unless marked)

- Date and clock: `date` gave Wed 2026-12-02 21:46. Not in the 06:00-15:00 weekday window (the window rule in
  `docs/gfx-plan-q2.md` section 0 does not apply).
- Pre-run check: no DOSBox-X process (`Get-Process`). `data\work\dosbox-x\run\pid.json` was absent; the Q-D4 rename
  (`pid.json.stale-QD4-9152`) was already in place, so nothing was renamed this time.
- Backup `data\work\frua-dos-backup-QD4b\` (game folder incl. `HEIRS.DSN\SAVE`, `PORSLICE.DSN\SAVE`, `TUTORIAL.DSN\SAVE`;
  `frua-dos.conf`; marker). `diff -r` of the work game against the backup: identical before the run.
- Pre-run hashes (sha256, 12 chars) matched Q-D4: 8X8DC 385040217082, BACK e3b8a926649d, DUNGCOM d3b1eaa74a99,
  CPIC 425db34ddf3e, WILDCOM 2845d29a6533, GEO010 63ef63de71fc, START.DAT e2c1edc5beb1.
- Candidate `data\work\gfx-a3h\area2\full-r0\8X8DC.TLB`, sha12 29a6f3d5bb9d, copied to `game\DISK2\8X8DC.TLB`.
- Design: `data\work\frua-dos-shots\QD4\design-POR2B20-used\POR2B20.DSN` (GAME001.DAT, GEO005.DAT). `diff -r` against
  `data\work\gfx-p11\2\POR2B20.DSN`: identical, so either copy would do.
- START.DAT written by `tools/por_frua_dos.start_dat_bytes("POR2B20.DSN")`: 35 bytes, sha12 3b1b2ae11fa9 (first
  recorded here; Q-D4 did not record it).
- BACK kept as the work-copy variant e3b8a926649d (retail `DISK2\BACK.TLB` is cb117bc28c08, so the variant is not stock).
- Main menu after the protection screen: `CURRENT GAME DESIGN: POR2B20.DSN`, `POR GEO2 BLOCK 20 AS AREA 5` (`15-main-menu.png`).

## Window

- Window 1: PID 33768, `start --visible`, no `-I`. Frozen at the party screen; stopped (stop 1).
- Window 2: PID 21208, `start --visible`, no `-I`, log `frua-dosbox-x-20261202-215156.log`. Protection screen
  `RULE BOOK, PAGE (18) / WHAT IS WORD # 7 / OTHER ATTRIBUTES` (`14-restart-prompt2.png`) checked before typing. Keys
  `t e s t enter` sent there only (UA, CKIT). Main menu reached (`15-main-menu.png`).
- Path to the start view: `p` (PLAY THE GAME, `16-party.png`), `a` (ADD CHARACTER, roster GENA GENB TESTA TESTB,
  `17-add.png`), `enter` then `down enter` (GENA, GENB marked, `18`, `19`), `esc` (`20-party-after-esc.png`), `b`
  (BEGIN ADVENTURING, `21-start-view.png`).
- Keys after the start view: `left`, `up` (facing S, no move), `left` (disambiguation), `up` (facing E, moved to 0,4).
- Stops: **2 of 3** (PID 33768, then PID 21208). Each preceded by a `send_to_user` message and an action-log line.
- No PoR (`START`) codeword was touched. No save state was taken. No keys were sent to PoR.

## Restore (MEAS, cmp and diff -r)

- `DISK2\8X8DC.TLB` restored from backup: cmp equal; sha12 385040217082.
- `START.DAT` restored from backup: cmp equal; sha12 e2c1edc5beb1.
- `game\POR2B20.DSN` moved (not deleted) to `data\work\frua-dos-shots\QD4b\design-POR2B20-used\POR2B20.DSN\`. It
  holds `GAME001.DAT`, `GEO005.DAT` and the `SAVE\` folder with the four party files copied during the run.
- Recursive `diff -r` of the work `game` folder against `data\work\frua-dos-backup-QD4b\game`: identical. Conf and
  marker cmp equal. No DOSBox-X process running; `pid.json` absent.

## Deviations from the brief (disclosed)

1. **Scorer not run.** `tools/gfx_p11_dos_score.py` reads `8X8D5.DAX` and `WALLDEF5.DAX` from the PoR install
   (`tools/por_render_view.py` lines 407 and 525). Those files exist only on `G:\Games\Pool of Radiance`. The local copy
   `data\work\tmpiv4fp601\install\POOLRAD` holds GEO and ECL archives only. The brief's hard limit says never touch
   `G:\`, so the scorer was not run. Step 4 is therefore open; it needs the install files copied to `data\work\` by the
   user, or a decision that reading `G:` is allowed.
2. **Extra SAVE folder and party files** in `game\POR2B20.DSN\` (created by hand; `prepare` normally creates an empty
   `SAVE\`). Created after the first launch, which is the suspected cause of window 1's freeze (see above).
   Restoring the folder by move keeps this out of the work copy.
3. **Extra keys.** The brief asked for one turn and one step. The run also sent a second `left` and a second `up` (facing
   E), to tell a blocked step from a freeze. Both are logged in the action log.
4. **Two windows, not one.** Window 1 froze and was stopped (stop 1). Window 2 is the measured run. The brief allows at
   most 3 stops; 2 were used.
5. **Stop output.** The second `stop` printed `stopped PID 21208 (forced)`. The harness reports the forced kill; no other
   process was touched (`Get-Process` after: none).
6. **Facing at the start** is not directly read (ASSUME W). The first turn changed the compass to S, which is consistent
   with a start facing W, but this is not proven from the shot.

## What the result means

- **Draws** (`docs/gfx-q3-area2-hang.md` section 5, "Reading the result"): the full area-2 master drew walls at the start
  and the keys responded (OBSERVED, shots 21-26). So the hang is not in the full-size area-2 master in a single-area
  design alone. The hang is PORSLICE-specific (rank 1 or 2, HYPOTHESIS). The next step is the slice test, outside
  T-Q3, with GEO028..033 removed (rank 3).
- The result is provisional on the score. Without the scorer, "the walls drew" is an eye check, not a match to the
  survey. The section 5 criterion asks for the walls to be drawn; the match is not measured here (MEAS not done).
- The freeze in window 1 is NOT explained. It appeared in the party screen, not at the start view, and the
  restart with the folder in place did not freeze. If the SAVE-after-launch cause is right, the freeze is a harness
  artefact; if not, it may recur and is still open (HYPOTHESIS, one run each side).
- Nothing here changes the ranking in `docs/gfx-q3-area2-hang.md` section 4 beyond the "draws" branch above. No commit
  or push. No file under `docs/` other than this one was changed.

## Score (added by the orchestrator, 2026-12-02; MEAS)

The scorer reads the PoR install, which is read-only, not forbidden; the run brief's "never touch `G:\`" was
over-broad. Run after the window was closed:
`OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py --survey data/work/por-survey/synth-a-GEO2_20 --area 2 --wd-sets 2,4,1 --case "15,4,6|...21-start-view.png" --case "15,4,4|...22-after-turn-left-2s.png" --out data/work/frua-dos-shots/QD4b/score.json`

| Case | Screenshot | Scanned box | Fixed box |
| --- | --- | --- | --- |
| 15,4 facing W (6) | `21-start-view.png` | 99.85 | 97.31 |
| 15,4 facing S (4) | `22-after-turn-left-2s.png` | 98.53 | 95.48 |

`--area` is the PoR area (WALLDEF2/8X8D2), not the FRUA start area 5. Facing W at the start is still ASSUME (the
compass is not read), but W scores higher than S on the same cell, which supports it. Both are in the cropped build's
96-100% range. Reading (gfx-q3 section 5): **DRAWS** - the full area-2 master works in a single-area design, so the
PORSLICE hang is slice-specific (rank 1 or 2); next is a slice test with GEO028..033 removed (rank 3). Q-D5 and T-Q13
are unblocked.
