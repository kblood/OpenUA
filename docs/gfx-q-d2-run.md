# Q-D2 run: combat room palette by set (2, 5, 1 control) and the orc with the stock root

**Status: RUN, 2026-12-02 (Wednesday, 21:59 local, outside the 06:00-15:00 weekday window). Stops used: 5 of 5.
Restore verified. No DOSBox-X running. `playable: false`.** Predictions: `docs/gfx-q4-combat-sets.md` section 3.
Brief: section 5 of that doc. Action log: `data\work\frua-dos-shots\Q-D2\action-log.txt`. Screenshots:
`data\work\frua-dos-shots\Q-D2\` (01 to 39, none deleted).

Labels: **OBSERVED** = seen on a screenshot (path given) or in a log; **MEAS** = pixel count from a PNG with
`data\work\frua-dos-shots\Q-D2\measure_colours.py` (a small script written for this run; it reads the PNG, counts exact
RGB values in a box, and counts pixels within 6 levels of an expected colour, because the predicted values are rounded
by 1-3 levels); **ASSUME** = taken without proof; **HYPOTHESIS** = not settled.

## 0. Result in one table

| Sub-test | Design (GEO010 byte 36, sha) | Room markers | Root DUNGCOM | Screenshot | Measured room colour (box share) | Predicted (section 3) | Verdict |
|---|---|---|---|---|---|---|---|
| Set 2 | 2 (`c7b63836`) | DUNG1001-1005 | stock `d3b1eaa7` | `09-A-set2-combat.png` | **0,170,0** (100%) | 0,171,0 (entry 66, green) | **MATCH** (diff 1) |
| Set 5 | 5 (`ec75f9d5`) | DUNG1001-1005 | stock | `18-B-set5-combat.png` | **195,178,162** (100%) | 195,179,163 (entry 71, tan) | **MATCH** (diff 1) |
| Set 1 control | 1 (`63ef63de`) | DUNG1001-1005 | stock | `32-D-set1mk-combat.png` | **40,85,211** (100%) | 43,87,211 (entry 65, blue) | **MATCH** (diff 3) |
| Set 1, no markers (wrong control, see section 5) | 1 (`63ef63de`) | none | stock | `25-C-control-combat.png` | 48,48,56 (75.1%), stone room | blue expected only with a marker | **Not a marker test** |
| Orc, stock root | 1 (`63ef63de`) | none; `CPIC1003.TLB` added | stock | `39-E-orc-combat.png` | see section 1d | stock / A4e / P3 columns | **Stock column matches; A4e and P3 match nothing** |

Box for the room tests: x 60..350, y 80..175 (above the sprites, 27,550 px). Box for the orc: x 24..166, y 184..302
(16,756 px, see section 1d).

## 1. Result per sub-test

### 1a. Set 2 (window A, PID 16060)

- OBSERVED, combat screen: `09-A-set2-combat.png`. A flat green battlefield with the party and four stock spearmen.
  The room tiles are not drawn (no stone), which is what a per-id marker file does.
- MEAS: the room box is 100% (0,170,0), 27,550 px. Predicted entry 66 = 0,171,0 (section 3). Diff 1 level, matches.
- Route: `R_A3_orc_fight_only`, 25 keys, pace 500 ms, hold 150 ms (`08-A-set2-after-route.png`). The combat fired after the route.

### 1b. Set 5 (window B, PID 29544)

- OBSERVED, combat screen: `18-B-set5-combat.png`. A flat tan battlefield, same sprites.
- MEAS: 100% (195,178,162). Predicted entry 71 = 195,179,163. Diff 1 level, matches.
- Start view and route: `16-B-set5-start-view.png` (15,4, facing W), `17-B-set5-after-route.png`.

### 1c. Set 1 control with the five markers (window D, PID 48444)

- OBSERVED, combat screen: `32-D-set1mk-combat.png`. A flat blue battlefield, same sprites.
- MEAS: 100% (40,85,211). Predicted entry 65 = 43,87,211. Diff 3 levels, matches.
- This is the brief's control: the set 1 header byte (1) with the same five marker files. It confirms that the marker
  sets map by header byte: the set 1 header drew entry 65 (OBSERVED, MEAS). That the file `DUNG1001.TLB` is the one
  that paints 65 is ASSUME (section 3 lists the entries in file order; not read back in this run).

### 1c-bis. Set 1 without markers (window C, PID 29948): a wrong control, recorded

- OBSERVED, combat screen: `25-C-control-combat.png`. The stock stone room (a dark grey field with stone tiles and
  a stone band across the bottom), not blue. MEAS: the box is 75.1% (48,48,56).
- Cause: my first control design was the D5e backup, which has no marker files. The brief's control has the markers
  (section 1c). So this window shows what DOS draws with no per-id file (stone room, stock art), not the marker colour.
  It is kept as an observation, not as the control result. It cost stop 3.

### 1d. Orc with the stock root (window E, PID 17736)

- Design: `variants\orc\PORSLICE.DSN` (GEO010 `63ef63de`, id 1; `CPIC1003.TLB` `80e70be8` added; no DUNG files).
  Root `DISK2\DUNGCOM.TLB` = stock `d3b1eaa7`, confirmed before the start (MEAS) and not changed.
- OBSERVED, combat screen: `39-E-orc-combat.png`. The stone room (no marker, so the stock tiles), and the four
  spearmen have been replaced by orc sprites (green-skinned, the orc art). So `CPIC1003` is in use.
- MEAS, orc box (x 24..166, y 184..302; 16,756 px). The main colour bands, measured as exact RGB, against the three
  predicted columns of section 3:

| Entry (predicted px, section 3) | Measured RGB (box px, share) | Stock `d3b1eaa7` | A4e `a06d9f86` | P3 `7b8866bd` |
|---|---|---|---|---|
| 179 (56) | 178,146,65 (1,060, 6.3%) | 179,147,67: **diff 2, match** | 170,0,0: 0 px | 85,255,85: 0 px |
| 194 (43) | 170,109,97 (832, 5.0%) | 171,111,99: **diff 2, match** | 170,85,0: 0 px | 0,170,170: 0 px |
| 252 (50) | 69,117,8 (984, 5.9%) | 71,119,11: **diff 3, match** | 255,85,85: 0 px | 170,85,0: 0 px |
| 254 (12) | 0,0,0 (1,924, 11.5%) | 0,0,0: matches | 255,255,255: 0 px | 0,0,170: 0 px |

- All nine predicted colours of section 3 were tested in the same box (within 6 levels): the **A4e and P3 columns
  match zero pixels**; the stock column matches for each entry. The box also holds stone and background pixels, so the
  small counts for the other entries (for example 193, 202, 228, 247) are not orc counts. Only 179, 194 and 252 are large
  enough to read as the orc's bands. The 1,924 black pixels in the box are not attributed to the orc (not used; the
  predicted orc count for 254 is 12 px).
- Reading (MEAS plus OBSERVED): the orc is not red (no 170,0,0 and no 255,85,85), and not the P3 bright green
  (85,255,85). The visible green is the olive entry 252 (69,117,8) and the tan entry 179 (178,146,65). So the
  orc settles against the **stock column**: the green-vs-red question is answered for the stock root (not red).

## 2. What it means for U5

- U5 (`docs/gfx-q14-decision-log.md`, section U5): default `nopatch` (stock root), "confirm with Q-D2's orc + stock
  root screen before it becomes final". **This run is that screen.** The orc is readable and has the stock colours
  (section 1d), and the patched-root colours of the A4e and P3 columns do not appear on the screen.
- Consistent with the DOS package not patching the root DUNGCOM: a patched root would show the A4e or P3 column, and
  neither does. OBSERVED for the stock root only.
- **Not tested here:** a patched root in DOS. So this run does not prove that a package with a patched root would
  fail; it shows the stock root gives a coherent orc. Whether the package patches the root is still the orchestrator's
  decision on the package (T-Q9 `area3-nopatch` is the stock-root package).
- HYPOTHESIS (not settled): the earlier R2-R4 runs (`docs/por-conversion-plan.md` T15, recorded "green") were
  described as green orcs under the A4e root, and the A4e root predicts red. This run's stock-root orc is olive/tan with a
  green cast, not red. Either the root in force then was not A4e, or the note was loose. Not resolved by this run.
- Recommended record, for the orchestrator to decide: U5 can move from "provisional" to "confirmed for nopatch on the
  stock root" on this evidence. The decision is not made here.

## 3. Setup (MEAS unless marked)

- Clock: `date` gave Wed 2026-12-02 21:59 (local), outside the 06:00-15:00 weekday window of `docs/gfx-plan-q2.md`
  section 0. No DOSBox-X process at the start (`tasklist`), no `pid.json`.
- Backup first: `data\work\frua-dos-backup-Q-D2\` (game folder incl. every `SAVE\`, `frua-dos.conf`,
  `.frua-dos-workarea.json`). `diff -r` of the work game and the backup: identical before the run.
- Pre-run hashes (sha256, 12 chars): GEO010 `63ef63de71fc`, DUNGCOM `d3b1eaa74a99` (stock), CPIC `425db34ddf3e`,
  BACK `e3b8a926649d`, 8X8DC `385040217082`, START.DAT `e2c1edc5beb1` (`PORSLICE.DSN`).
- Design swaps (each a copy of the variant's non-SAVE files; the work `SAVE\` was never copied over, which is rule 2 of
  the brief; each `SAVE\` stayed the backup's 14 files):
  - set 2: `variants\set2\PORSLICE.DSN` (GEO010 `c7b63836`, DUNG1001-1005, label). `diff -r -x SAVE` against the variant: identical.
  - set 5: `variants\set5\PORSLICE.DSN` (GEO010 `ec75f9d5`, same five markers, label). Identical to the variant.
  - control, first (window C): D5e backup design `data\work\frua-dos-backup-D5e\PORSLICE.DSN` (GEO010 `63ef63de`, no markers). The wrong control (section 1c-bis).
  - control, correct (window D): `variants\set2\PORSLICE.DSN` files with GEO010 byte 36 changed **2 to 1** in the WORK copy
    only (`cmp -l`: one byte differs, offset 36, value 2 -> 1). The result has sha `63ef63de`, which equals the D5e walls GEO010.
  - orc (window E): `variants\orc\PORSLICE.DSN` (GEO010 `63ef63de`, `CPIC1003` `80e70be8`, label). Identical to the variant (non-SAVE).
- Extra files moved (not deleted) to `data\work\frua-dos-shots\Q-D2\design-held\`: `set2` / `set5` / `control` / `orc`
  folders hold the DUNG1001-1005 and label files that a later design did not want; `restore` holds `CPIC1003.TLB` and
  the label from the orc run.
- START.DAT: unchanged (`PORSLICE.DSN`, sha `e2c1edc5beb1`, as before the run).
- Root DISK2: never changed. DUNGCOM `d3b1eaa7` (stock) for every window (MEAS before the orc window and at restore).
- No PoR (`START`) codeword touched. No key sent to PoR. `G:\` was not written. Nothing was read from `G:\` by this run.

## 4. Window

| Window | PID | Design | Start (conf, visible) | Key path | Result shot | Stop |
|---|---|---|---|---|---|---|
| A | 16060 | set 2 | `start --visible`, log `frua-dosbox-x-20261202-220059.log` | intro skip, TEST, p, a, down enter esc, b, route, enter enter | `09-A-set2-combat.png` | stop 1 |
| B | 29544 | set 5 | `start --visible`, log `frua-dosbox-x-20261202-220328.log` | same | `18-B-set5-combat.png` | stop 2 |
| C | 29948 | control, no markers (wrong) | `start --visible` | same | `25-C-control-combat.png` | stop 3 |
| D | 48444 | control, set 1 + markers | `start --visible` | same | `32-D-set1mk-combat.png` | stop 4 |
| E | 17736 | orc, stock root | `start --visible` | same | `39-E-orc-combat.png` | stop 5 |

- Each window: `01`/`10`/`19`/`26`/`33` boot (the SSI/Micromagic intro, not checked as a prompt); `space esc` (intro skip,
  as D5e did); then the **UA prompt** `RULE BOOK, PAGE (n) / WHAT IS WORD # n` (`02`, `11`, `20`, `27`, `34`), checked
  on screen before typing; `t e s t enter` (UA's own prompt, not PoR); the **main menu** `CURRENT GAME DESIGN:
  PORSLICE.DSN` (`03`, `12`, `21`, `28`, `35`), checked before `p`; `p` (PLAY THE GAME); `a down down enter`; `down enter esc`
  (party TESTA, TESTB, `06`/`15`/`22`/`29`/`36`); `b` (BEGIN ADVENTURING, start view 15,4 facing W, `07`/`16`/`23`/`30`/`37`);
  the 25-key route (`08`/`17`/`24`/`31`/`38`); `enter enter`; combat shot.
- OBSERVED: the UA rule-book word prompt varied between windows (PAGE 10 WORD 7; PAGE 7 WORD 8; PAGE 10 WORD 4;
  PAGE 7 WORD 2; PAGE 1 WORD 7). `TEST` was accepted each time (`GOG release accepts any word`, brief correction 1).
- The window's first screenshot shows the intro; no key before the intro was screenshot-checked other than the screenshot
  itself (intro skip is not a typed word).
- Route check before the run (MEAS, `tools\gfx_q8_route_replay.py`): `R_A3_orc_fight_only` on the current design replays to
  13,1 facing W, fires event 17 (type 1, combat) at key 24. Same as the D5e anchor.

## 5. Restore (MEAS, cmp and diff -r)

- Two files in `game\PORSLICE.DSN` differed from the backup at the end (`diff -rq`): `CPIC1003.TLB` and
  `TEST-ONLY-DO-NOT-SHIP.txt`. Both were **moved** to `data\work\frua-dos-shots\Q-D2\design-held\restore\`.
- Recursive `diff -r frua-dos\game frua-dos-backup-Q-D2\game`: **identical** (SAVE folders included; the game wrote nothing
  into any `SAVE\`, MEAS: 14 files in `PORSLICE.DSN\SAVE`, same as the backup).
- `frua-dos.conf` and `.frua-dos-workarea.json`: `cmp` equal to the backup.
- GEO010 `63ef63de71fc` (cmp equal to the D5e backup); root DUNGCOM `d3b1eaa74a99` (cmp equal to the backup); root CPIC
  `425db34ddf3e`; START.DAT `e2c1edc5beb1`; BACK `e3b8a926649d`; 8X8DC `385040217082`.
- No DOSBox-X process after stop 5 (`tasklist`, no match). `data\work\dosbox-x\run\pid.json` absent.

## 6. Deviations from the brief (disclosed)

1. **Wrong control, stop 3 spent on it.** The first control was the D5e backup with no marker files (window C), which gives
   the stock stone room, not the blue of section 3. The brief's control is the set 1 header with the markers. Corrected in
   window D (stop 4). Result: 5 stops used, the brief's limit. The orc window was stop 5. No stop was left.
2. **Two log lines written after their action.** The DESIGN control line and the DESIGN orc line were each first attempted
   with a relative path after a `cd`; the sync ran, then the line was written with the absolute path and is tagged
   `LATE ENTRY` in the log. The stop lines and all key lines were written before their action.
3. **Stops were forced kills.** The harness printed `stopped PID n (forced)` for each (same as D4b). Only the recorded PID
   was stopped; no other process was touched.
4. **Extra key:** `space esc` before the UA prompt (D5e sequence; the intro needs skipping). Not in the brief's key list.
5. **Party setup** used D5e's sequence (`a down down enter`, then `down enter esc`), not D4b's. Both gave TESTA and TESTB.
6. **Set 1 control built by a one-byte edit** in the work copy (byte 36, 2 to 1), not from a variant file; cmp verified (section 3).
7. **Colour tolerance.** The predicted values differ by 1-3 levels from the measured ones (rounding in section 3). The
   measure script counts a match within 6 levels, stated with each number.
8. **The orc box** includes non-orc pixels (stone, background), so the per-entry counts are box counts, not orc-only. Only
   entries 179, 194 and 252 are used for the verdict.

## 7. What the run settles and what it does not

- **Settled (OBSERVED, MEAS):** the room colour follows the header byte 36 and the marker files for sets 2, 5 and 1 (within 1-3
  levels of the section 3 prediction). The orc with the stock root shows the stock-column colours, and no A4e or P3 colour.
- **Not settled:** the R2-R4 "green orc" note (HYPOTHESIS, section 2); whether a patched root would be read in DOS (not run);
  the sets 3 and 4 (not in the brief).
