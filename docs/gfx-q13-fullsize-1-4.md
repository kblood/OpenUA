# G-ART round Q, T-Q13: full-size wall masters for areas 1 and 4 (static) and the Q-D5 brief

**Status: STATIC, 2026-12-02 (Wednesday, about 22:00 local). `playable: false`.** No DOS window was started or
stopped, `data\work\frua-dos` was not read or written, nothing under `src/` was written, nothing was committed.
Stops used: **0**. Plan: `docs/gfx-plan-q2.md` section 2 (T-Q13) and section 4 (Q-D5, branch on Q-D4).

Labels: **OBSERVED** read from a DOS log, screenshot or the tool's own printed output. **MEAS** computed here
from named files. **ASSUME** not checked. **HYPOTHESIS** not settled.

Inputs read: `docs/gfx-plan-q2.md` section 0 and section 2 (T-Q13), `docs/gfx-q3-area2-hang.md` (T-Q3),
`docs/gfx-q-d4b-run.md` (Q-D4b: DRAWS, scores 99.85/97.31 and 98.53/95.48, MEAS in its score section),
`docs/por-conversion-plan.md` T15.12 and T15.13, `tools/gfx_build_module.json` (shipped config, read only).

## 0. Answer in short

1. **Both full-size masters are built and validate (MEAS).** `data/work/gfx-q2/t-q13/build/walls/area1/8X8DC.TLB`
   sha12 **de53877ed4c1**, and `.../area4/8X8DC.TLB` sha12 **bd5aa1fdec9b**. Both have 0 validator problems and 7 sets.
2. **Area 1's full master is byte-identical to the area-3 full master (MEAS).** Area 1 and area 3 have the same
   `group_blocks` ([1,3,5]) in the config, so the same inputs give the same bytes. Area 3's full master ran in
   DOS (OBSERVED in the T-Q3 record: full3 RAN, single area). So area 1's full master has a run in DOS only through
   that identity (ASSUME: the same bytes behave the same in DOS; the area-1 design is a different file).
3. **Area 4's full master differs from area 3 and area 2 from byte 178,570 onward (MEAS).** The 70,901 bytes that
   differ against full3 sit in sets 15 and 16 (set 15 at 178,222, set 16 at 228,466); set 14 is the same bytes
   as full3 at the start. (The byte diff is one-off, section 3.)
4. **Q-D5 is prepared, not run.** Brief in section 5 (ready to run; gated by the plan's Q-D4 branch, which reads
   DRAWS, so the gate is open **by plan rule**; the orchestrator still decides when to start it).
5. **One flag for the DOS agent**: the cell coordinates used in the old area-1 runs (T15.13 D4: "4,7 S", "4,6 S")
   do not match the config's area-1 start `7,4` S. The brief asks the agent to confirm the start cell on screen
   before scoring (section 5.6).

## 1. The build (MEAS, OBSERVED tool output)

- The shipped config is `tools/gfx_build_module.json`, sha256 `c8b080f2...0070` (MEAS, unchanged before and after
  the run). Areas 1 and 4 are `mode: "cropped"` there (T15.12).
- The copy is `data/work/gfx-q2/t-q13/config/gfx_build_module.t-q13.json`. The only change is `mode` -> `"full"` for
  areas 1 and 4 (and a note in each). Every other area and the `walls`/`backdrop` sections are equal to the shipped
  file (MEAS: `tests/test_gfx_q13_fullsize.py`).
- Command (run through the driver, which calls `tools/gfx_build_module.py` unedited):
  `python tools/gfx_q13_fullsize.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures"`
  The walls step only, areas 1,4, into `data/work/gfx-q2/t-q13/build/`. Output: 56 files (OBSERVED).
- Build output, per area (OBSERVED, the tool's own line): `gfx_wallset_build: ... (3 sets, ids 14, 15, 16); exact 141,
  cropped 0, lost 9, placeholders 0`, then `verify: ok (untouched sets byte-identical; replaced sets decode to 48
  items)`. The "lost 9" count is printed for both areas; its meaning is not checked here (ASSUME: the same count
  as the area-2 full build, `data/work/gfx-a3h/area2/full-r0/build.log`, which prints the same line).
- Stock reference for the beyond-stock counts: `G:\Games\Unlimited Adventures\DISK2\8X8DC.TLB` (sha12 d96bb16de544,
  read only).

## 2. Validation (MEAS, `tools/gfx_walls_validate.py`)

| master | sha12 | bytes | problems | sets | output |
|---|---|---:|---:|---:|---|
| area 1 full (T-Q13) | de53877ed4c1 | 278,710 | **0** | 7 | `data/work/gfx-q2/t-q13/validate/gfx_walls_validate.json` |
| area 4 full (T-Q13) | bd5aa1fdec9b | 278,710 | **0** | 7 | same file |

Both are "0 problems", so the acceptance rule (0 problems or a list) is met with no list.

## 3. Compare table (MEAS, `tools/gfx_q3_hang_compare.py`, `--ref full3`)

Output: `data/work/gfx-q2/t-q13/compare/gfx_q3_hang_compare.md` and `.json`. The masters:

| master | sha12 | problems | sets 14 / 15 / 16 (bytes) | reads at 32766 | beyond-stock rows | piece headers vs full3 |
|---|---|---:|---|---|---:|---|
| full3 (area 3, ran in DOS, single area) | de53877ed4c1 | 0 | 50,244 x 3 | 2/2/2 | 111 | reference |
| full2 (area 2, HUNG in PORSLICE) | 29a6f3d5bb9d | 0 | 50,244 x 3 | 2/2/2 | 111 | none differ |
| cropped1 (area 1 cropped, `gfx-a3h/area1/cropped-r0`) | d18b888a4a49 | 0 | 35,220 x 3 | 2/2/2 | 6 | differ (45 per set) |
| cropped4 (area 4 cropped, `gfx-a3h/area4/cropped-r0`) | 0c3da0de5b5a | 0 | 35,220 x 3 | 2/2/2 | 6 | differ (45 per set) |
| **q13-area1-full** | **de53877ed4c1** | 0 | 50,244 x 3 | 2/2/2 | 111 | none differ |
| **q13-area4-full** | **bd5aa1fdec9b** | 0 | 50,244 x 3 | 2/2/2 | 111 | none differ |

Designs (MEAS, the same table): `p11-area1` (`data/work/gfx-p11/1/POR1B18.DSN`, GEO005, start area 5, HDR sets
[14,15,16]), `p11-area4` (`gfx-p11/4/POR4B21.DSN`, same shape), `p11-area2` (`gfx-p11/2/POR2B20.DSN`). Each of
them loads 150,732 bytes at full size (50,244 x 3) and 105,660 cropped, from any master in the table. The two P11
designs are the same GEO size (12,962 bytes) and differ in wall bytes (MEAS: sha12 660ef6dbf967 and 0b10e3c7c95d).

Reading (MEAS plus HYPOTHESIS): the static table shows **no** difference in structure between the full masters for
areas 1 and 4 and the full3 / full2 masters. So the area-2 hang is not visible in the masters' structure, as in
T-Q3. Whether the full-size areas 1 and 4 draw in DOS is a DOS question (Q-D5).

## 4. Byte diff of the masters (one-off, MEAS)

Computed in a one-off script (not a committed tool), whole-file byte compare:

| pair | bytes differing | first..last differing offset |
|---|---:|---|
| area 1 full vs full3 | 0 | identical |
| area 4 full vs full3 | 70,901 | 178,570 .. 278,709 |
| area 4 full vs full2 | 92,255 | 128,334 .. 278,438 |
| area 1 full vs full2 | 97,162 | 128,334 .. 278,709 |
| area 4 full vs area 1 full | 70,901 | 178,570 .. 278,709 |
| stock DISK2 8X8DC vs area 4 full | 92,627 (of the first 231,606 bytes compared) | - |

Set 14 starts at 127,978 and set 15 at 178,222 (T-Q3 section 1, OBSERVED offsets). So area 4 differs from
area 3 in set 15 and set 16, not set 14. Which wall bytes make the difference is not decided here (ASSUME: the
area-4 config `group_blocks` [1,5,9] against [1,3,5]).

## 5. Q-D5 brief (ready to run, NOT run)

**Gate.** Plan section 4 says Q-D5 starts only when (a) T-Q13 static is accepted and (b) the Q-D4 branch allows it.
(b) is met by the Q-D4b result: DRAWS (OBSERVED shots 21-26; MEAS scores 99.85/97.31 and 98.53/95.48 in
`docs/gfx-q-d4b-run.md`), so the hang is PORSLICE-specific (T-Q3 rank 1 or 2). (a) is for the orchestrator.
Weekday 06:00-15:00 local is forbidden for a Haiku NT run; check `date` at the start. The T-Q3 candidate is a
single-area design, so Q-D5 is also single-area (as Q-D4b was).

**Stops.** Plan budget 3: area 1 window (0 stops, first start), stop 1 before the area-4 restart, stop 2 at the
end of area 4, and a spare. Message the user before every stop; at most 5 per agent; one DOS agent at a time.

**1. Backup first.** `data\work\frua-dos-backup-QD5\` holds the game folder (incl. `HEIRS.DSN\SAVE`,
`PORSLICE.DSN\SAVE`, `TUTORIAL.DSN\SAVE`), `frua-dos.conf`, and a marker. Before the backup, `diff -r` the work
copy against `data\work\frua-dos-backup-QD4b\game` and record that the work copy is the Q-D4b restore state
(Q-D4b: identical after its restore, OBSERVED). Pre-run hashes (sha12, from Q-D4b): DISK2\8X8DC.TLB 385040217082,
BACK e3b8a926649d, DUNGCOM d3b1eaa74a99, CPIC 425db34ddf3e, WILDCOM 2845d29a6533, PORSLICE\GEO010.DAT 63ef63de71fc,
START.DAT e2c1edc5beb1.

**2. Walls (per area).** Copy the master into `game\DISK2\8X8DC.TLB` (the work copy's DISK2 folder, as in Q-D4b):
- area 1: `data/work/gfx-q2/t-q13/build/walls/area1/8X8DC.TLB` (sha12 de53877ed4c1, verify on copy);
- area 4: `data/work/gfx-q2/t-q13/build/walls/area4/8X8DC.TLB` (sha12 bd5aa1fdec9b, verify on copy).

**3. Backdrop (BACK).** Area 1 has a white sky (EGA 15): `data/work/gfx-a4-T14i/area1/BACK.TLB`, sha12 391f487e4493
(MEAS; white sky is DOS-observed per T15.12). Area 4 has a cyan sky (EGA 11): `data/work/gfx-p10/final/backdrop/area4/BACK.TLB`,
sha12 e3b8a926649d (MEAS; same bytes as the work copy's cyan BACK). Copy to `game\DISK2\BACK.TLB`.

**4. Design.** Copy the design folders (no edits):
- area 1: `data/work/gfx-p11/1/POR1B18.DSN` (GAME001.DAT, GEO005.DAT) -> `game\POR1B18.DSN\`;
- area 4: `data/work/gfx-p11/4/POR4B21.DSN` (GAME001.DAT, GEO005.DAT) -> `game\POR4B21.DSN\`.
Create the `SAVE\` folder **before** DOSBox-X is launched (HYPOTHESIS from Q-D4b: the freeze in window 1 followed
creating `SAVE\` after launch; one run each side, not proven). Do not add party files by hand.

**5. START.DAT and launch.** START.DAT = `tools/por_frua_dos.start_dat_bytes("POR1B18.DSN")` for area 1 (35 bytes,
starts `POR1B18.DSN`), or `start_dat_bytes("POR4B21.DSN")` for area 4. Record its sha12 (Q-D4b recorded 3b1b2ae11fa9
for POR2B20). Launch with `tools/por_frua_dos.py start --visible` (no `-I`). Only the recorded PID may be stopped.

**6. Keys and start cell.**
- At UA's protection screen (`RULE BOOK, PAGE (n) / WHAT IS WORD # ...`), check the screen, then type `t e s t enter`
  there only. Never touch a PoR codeword (the plan's hard rule 0).
- Main menu: check that it reads `CURRENT GAME DESIGN: POR1B18.DSN` (area 1) or `POR4B21.DSN` (area 4) and the area
  line `POR GEO1 BLOCK 18 AS AREA 5` (area 1) or `POR GEO4 BLOCK 21 AS AREA 5` (area 4) (ASSUME: the wording
  follows Q-D4b's `POR GEO2 BLOCK 20 AS AREA 5`).
- Party path (Q-D4b, OBSERVED): `p` (PLAY THE GAME), `a` (ADD CHARACTER), `enter`, `down enter` (GENA, GENB marked),
  `esc`, `b` (BEGIN ADVENTURING).
- **Expected start cell and facing** (config `design.start`, MEAS from `tools/gfx_build_module.json`):
  - area 1: **7,4 facing S (4)**, i.e. `--case "7,4,4|..."`. Facing codes N=0, E=2, S=4, W=6 (T-Q8 order, ASSUME the
    same code for the start byte).
  - area 4: **11,8 facing S (4)**, i.e. `--case "11,8,4|..."`.
  The start view shows the location in the status line. **Confirm the location and the facing on the start screen
  before scoring** (the compass is hard to read; Q-D4b could not confirm its facing and ASSUMED W).
- Flag, not resolved: the old area-1 cropped runs in T15.13 (D4) are recorded at `4,7 S` and `4,6 S` (98.30 and
  98.35, OBSERVED in their own runs). That is not the config's start `7,4` S. Either the older record uses the other
  coordinate order or it is a different cell. Do not compare the full run with those numbers unless the cell is
  confirmed (ASSUME: the same cell as the config; unresolved).

**7. Measure.** After the start shot: one `left` (turn), one `up` (step), each shot named by its key. Keys respond
within 2 s or the window is a freeze (Q-D4b rule). Then score each shot:

```
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py \
    --survey data/work/por-survey/synth-area1-GEO1_18 --area 1 --wd-sets 1,3,5 \
    --case "7,4,4|data\work\frua-dos-shots\QD5\area1\<start-shot>.png" \
    --out data/work/frua-dos-shots/QD5/area1/score.json
```

```
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python tools/gfx_p11_dos_score.py \
    --survey data/work/por-survey/synth-area4-GEO4_21 --area 4 --wd-sets 1,5,9 \
    --case "11,8,4|data\work\frua-dos-shots\QD5\area4\<start-shot>.png" \
    --out data/work/frua-dos-shots/QD5/area4/score.json
```

`--area` is the **PoR** area number (WALLDEF1 / WALLDEF4), not the FRUA start area 5; `--wd-sets` is the config's
`group_blocks` (area 1: 1,3,5; area 4: 1,5,9), as Q-D4b used 2,4,1 for area 2. The survey folders exist
(`data/work/por-survey/synth-area1-GEO1_18`, `synth-area4-GEO4_21`, each with `predict.json`, MEAS).

**Pass criterion.** "Draws" as in `docs/gfx-q3-area2-hang.md` section 5: the walls of the start view are drawn, the
keys respond, and the step responds. The score is then reported as scanned/fixed box per case. Compare with the
cropped runs only at the same cells (section 6 flag). No predicted score is set here (the plan calls the full
prediction HYPOTHESIS).

**8. Restore (every run, plan section 4).** The work copy ends on the area-2 cropped walls build, as before:
`DISK2\8X8DC.TLB` = sha12 385040217082 (cropped area-2 build), `BACK` = e3b8a926649d (the cyan BACK, which area 1
had replaced with the white one), `START.DAT` = e2c1edc5beb1. Move (do not delete) `game\POR1B18.DSN` and
`game\POR4B21.DSN` into `data\work\frua-dos-shots\QD5\`. `cmp` every changed file against the backup, then
`diff -r` the work `game` folder against `data\work\frua-dos-backup-QD5\game`. Name the PID of the window that
runs the area-2 walls build, or state that no window is running.

## 6. Deviations and flags

1. **Area-1 full master equals the area-3 full master (MEAS, section 3).** Expected from the config, not a bug. It
   means the area-1 full build is not a new master; the old `data/work/gfx-a3h/area1/full-r0` and
   `area4/full-r0` folders already exist, and their 8X8DC.TLB files are byte-identical to the new builds (MEAS:
   sha256 match). Whether those old folders were ever run in DOS is not recorded in the docs I read; T15.12 says
   the DOS-observed area-1 and area-4 builds were cropped (OBSERVED in its text).
2. **Coordinate flag (section 5.6).** Old area-1 cell records (`4,7 S`) do not match the config (`7,4 S`). Not resolved.
3. **Cropped baselines are not at the Q-D5 cells.** The config note gives 98.30/98.35/95.07 (area 1) and
   100/96.67/100 (area 4) as DOS-observed cropped scores, but the cells of the area-4 numbers are not recorded
   in the docs I read. So no full-versus-cropped comparison is claimed here.
4. **The tool's "lost 9" count** is printed for both areas, meaning not checked (section 1).
5. **No DOS run, no stops, no `G:\` writes.** Reads only on `G:\Games\Pool of Radiance\POOLRAD` (scorer and
   build inputs) and `G:\Games\Unlimited Adventures\DISK2` (stock masters).

## 7. Files and tests

- Driver (new): `tools/gfx_q13_fullsize.py`. It writes the config copy and the results under
  `data/work/gfx-q2/t-q13/` only. It calls `tools/gfx_build_module.py`, `tools/gfx_walls_validate.py`,
  `tools/gfx_q3_hang_compare.py` as functions (all unedited). Stages: `config,build,validate,compare`.
- Test (new): `tests/test_gfx_q13_fullsize.py`, **10 collected**.
- Results: `data/work/gfx-q2/t-q13/build/walls/area1/8X8DC.TLB`, `.../area4/8X8DC.TLB`, `validate/`, `compare/`,
  `config/gfx_build_module.t-q13.json`, `gfx_q13_fullsize_run.json`.
- Existing tests run in the same pytest call (unedited): `tests/test_gfx_walls_validate.py` (7 collected),
  `tests/test_gfx_q3_hang_compare.py` (14 collected).
- Test run, one pytest call, with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and
  `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`:
  `python -m pytest tests/test_gfx_q13_fullsize.py tests/test_gfx_walls_validate.py tests/test_gfx_q3_hang_compare.py -q -rs`
  -> **31 passed, 0 skipped, 0 failed** (MEAS, 18.26 s). Per file: 10 + 7 + 14 = 31.
- Not committed. Nothing deleted. No file under `docs/` or `tools/` or `tests/` other than the three owned files was
  written.
