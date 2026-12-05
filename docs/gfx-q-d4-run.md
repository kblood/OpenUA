# Q-D4 run: area-2 single-area full-size candidate (POR2B20)

**Status: INCONCLUSIVE, 2026-11-28 (Saturday, 23:13 local). `playable: false`.** The run stopped at a copy-protection
codeword prompt before the start view (15,4 W). No walls were observed, nothing was scored, and no DRAWS or HANGS
result exists. Plan: `docs/gfx-plan-q.md` (Q-D4); test: `docs/gfx-q3-area2-hang.md` section 5. Action log (every
window start and stop, written before it happened): `data\work\frua-dos-shots\QD4\action-log.txt`.

## Result

- OBSERVED: boot shots `01-boot.png` (SSI), `02-after-wait.png` and `03-after-wait2.png` (Forgotten Realms, UA title),
  `04-title-check.png` (credits), then `05-wait.png` and `06-rulebook-recheck.png`: a **RULE BOOK, PAGE (4) / WHAT IS
  WORD # 5 / AFTER THE HEADING / NON-PLAYER CHARACTERS** prompt with a cursor waiting for input. All in
  `data\work\frua-dos-shots\QD4\`.
- This is a copy-protection codeword check. It is not the "type anything" prompt the brief names for TEST ENTER. No keys
  were sent. The word was not typed, looked up or guessed.
- Scorer: `tools/gfx_p11_dos_score.py` was **not run** (no start view). The survey it would use is
  `data/work/por-survey/synth-a-GEO2_20`, WALLDEF sets 2,4,1, facing W = 6 (MEAS from the scorer and gfx-a3c-area-sets).

## Setup (MEAS unless marked)

- Backup `data\work\frua-dos-backup-QD4\` (game folder incl. SAVE folders, conf, marker). `diff -r` against the work copy: identical before the run.
- Pre-run hashes (sha256, 12 chars) matched all restore points: 8X8DC 385040217082, BACK e3b8a926649d, DUNGCOM d3b1eaa74a99, CPIC 425db34ddf3e, WILDCOM 2845d29a6533, GEO010 63ef63de71fc, START.DAT e2c1edc5beb1.
- Candidate `data\work\gfx-a3h\area2\full-r0\8X8DC.TLB`, sha 29a6f3d5bb9d, 278,710 bytes, copied to `game\DISK2\8X8DC.TLB`.
- Design `data\work\gfx-p11\2\POR2B20.DSN` (GAME001.DAT, GEO005.DAT), copied to `game\POR2B20.DSN`; both cmp-equal to source.
- START.DAT written by `tools/por_frua_dos.start_dat_bytes("POR2B20.DSN")` (35 bytes). PORSLICE.DSN stayed in place, not selected.
- BACK kept as the work-copy variant e3b8a926649d. The retail `DISK2\BACK.TLB` is cb117bc28c08, so the variant is not stock.

## Window

- Before the start: no DOSBox-X process (Get-Process).
- A stale run record `data\work\dosbox-x\run\pid.json` named PID 9152 (started 00:36 today). PowerShell showed PID 9152 not running. The start check refused on it, so I renamed it to `pid.json.stale-QD4-9152` with content kept. That was not a stop.
- Started **PID 13012**, `start --visible`, no `-I`. Log: `data\work\dosbox-x\run\frua-dosbox-x-20261128-231303.log`.
- Keys sent: **none**. The window was stopped after the codeword prompt was seen.
- **Stops: 1 of 2**, PID 13012 only (`por_frua_dos.py stop`; process gone afterwards).

## Restore (MEAS, cmp)

- `DISK2\8X8DC.TLB` restored from backup: cmp equal; sha 385040217082 (cropped area-2 build).
- `START.DAT` restored from backup: cmp equal; sha e2c1edc5beb1.
- Recursive `diff -r` of the work `game` folder against the backup: identical. Conf and marker cmp equal.
- `game\POR2B20.DSN` moved (not deleted) to `data\work\frua-dos-shots\QD4\design-POR2B20-used\`.

## Deviations from the brief (disclosed)

- The brief calls `G:\Games\Unlimited Adventures` the work copy. Plan section 0 says it is read-only. The tool's work copy is `data\work\frua-dos\game`, and only that was written. G: was not touched.
- The master goes in `DISK2` (where the game reads 8X8DC), not the root.
- `prepare --replace` was not used: its plan lists deletion of the PORSLICE and SAVE files. The swap was file-level, inside the backed-up copy.

## What the result means

- Neither outcome. The draws-or-hangs test was not reached, so the ranking in `docs/gfx-q3-area2-hang.md` section 4 is unchanged: rank 1 (PORSLICE budget) and rank 4 (the master) are both still open (HYPOTHESIS).
- Next step: the candidate is still unrun. Rerun it and answer the prompt with T E S T ENTER (see the correction below).

**Correction (user, 2026-12-02):** the RULE BOOK / WORD # prompt IS the Unlimited Adventures copy-protection screen, and the GOG release accepts any word there ("UA does not need save states, the GOG version removed that part, you can type in any key"). T13.1 (2026-11-26) passed the same screen with an arbitrary word. Stopping here was wrong. The never-type rule applies only to Pool of Radiance (`START`), never to Unlimited Adventures (`CKIT`). No UA save state is needed.

Stops used: 1 of 2. Blocker: codeword prompt, needs the user. No commit or push. The four orchestrator docs were not touched.
