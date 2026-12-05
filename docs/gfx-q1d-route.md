# G-ART round Q, wave 2: Q-D1 route and run brief (two-monster combat + woman text 136)

Status: STATIC ONLY. No DOS run, no window started or stopped (stops used: 0). `playable: false`. Nothing
committed. `data/work/frua-dos` was not read or written. `G:\` was not read or written by this task.

Labels: **OBSERVED** = seen on a screenshot or read from a file (path given); **MEAS** = computed by a tool here from
files; **ASSUME** = taken without proof; **HYPOTHESIS** = not settled.

Inputs: `docs/gfx-plan-q2.md` section 0 and the Q-D1 row of section 4; `docs/gfx-q6-other-monsters.md` (T-Q6);
`docs/gfx-q7-portrait-25.md` (T-Q7); `docs/gfx-q8-route-replay.md` and `tools/gfx_q8_route_replay.py` (route rules,
used unchanged); `docs/gfx-q-d2-run.md` (start view 15,4 facing W, the key sequence, the restore).

Tool: `tools/gfx_q1d_route.py` (NEW). Test: `tests/test_gfx_q1d_route.py` (NEW). Results: `data/work/gfx-q2/q-d1/`
(`q1d-result.json`, `routes_q1d.json`, `combat/`, `woman/`).

## 1. Result in brief

1. **Combat (T-Q6 hook, FRUA col 3, row 10): a route exists.** 23 keys, all `up` / `left` (no `right`, see 4.2).
   The simulated walk enters no other hooked cell, fires exactly one event (event 20, combat) on its last key, and
   crosses no secret door. MEAS (section 3).
2. **Woman (T-Q7 hook, FRUA col 5, row 3, text 136): NO walk exists from the start view.** The hook cell is not
   reachable from entry point 0 even when every hooked cell is allowed (only the walls count). MEAS (section 4).
   The only in-slice way to see text 136 is the T-Q7 test-only start on the hook (entry 0 moved there, as in D5e
   V2). That is a changed start, not a route. The portrait part stays in Q-D1 as that test-only start; the
   orchestrator may drop it (section 6). T-Q7 did NOT say text 136 is outside the slice: it is inside, but not walkable.
3. **Brief:** section 5 (windows W and M, restore, stops 2 of 3, one spare).
4. **Tests:** `tests/test_gfx_q1d_route.py`, 14 passed (10 synthetic, 4 real-data), 0 skipped, one pytest run with
   both env vars. Result in section 7.

## 2. Setup used by the tool (MEAS unless marked)

| input | path | sha256 (prefix) | role |
|---|---|---|---|
| walls design | `data/work/frua-dos-backup-D5e/PORSLICE.DSN/GEO010.DAT` | `63ef63de` | walls and start (entry 0 = row 15, col 4, facing 6 = readout 15,4 W) |
| T-Q6 combat GEO010 | `data/work/gfx-q2/t-q6/variant/PORSLICE.DSN/GEO010.DAT` | `cb0fceb2` (built copy) | event 20 at col 3, row 10 |
| T-Q6 pictures | `.../t-q6/variant/PORSLICE.DSN/CPIC1004.TLB`, `CPIC1009.TLB` | `8fdad010`, `109f6e5e` (T-Q6 doc) | HOBGOBLIN, TROLL |
| T-Q7 woman GEO010 | `data/work/gfx-q2/t-q7/variant/PORSLICE.DSN/GEO010.DAT` | `60c40b2a` | entry 0 moved to col 5, row 3; event 8 picture bytes |
| T-Q7 picture | `.../t-q7/variant/PORSLICE.DSN/PICF1234.TLB` | `ebf1a8c5` | composite portrait id 25 (D5e/T-Q7) |
| stock root DUNGCOM | `data/work/frua-dos-backup-D5e/DISK2/DUNGCOM.TLB` | `d3b1eaa7` | root used for BOTH windows (no change) |

Built folders (written by the tool into `data/work/gfx-q2/q-d1/`):
- `combat/PORSLICE.DSN/`: `GEO010.DAT` (`cb0fceb2b017a4cd...`), `CPIC1004.TLB`, `CPIC1009.TLB`, `TEST-ONLY-DO-NOT-SHIP.txt`.
- `combat/root/DUNGCOM.TLB`: a copy of the STOCK root (`d3b1eaa7`). Not installed by the brief (root stays stock).
- `woman/PORSLICE.DSN/`: `GEO010.DAT` (`60c40b2a`), `PICF1234.TLB` (`ebf1a8c5`), `TEST-ONLY-DO-NOT-SHIP.txt`.

Wall identity (MEAS, `walls_identity` in the result): both built GEOs have the same size (16 x 16) and the same four
edge bytes in every cell as the D5e walls build (0 cells differ). The wall ids present in this design are 0 (open),
14 (solid) and 15 (blocked); no id 1 (secret door) and no ids 2..13 (MEAS, count over all cells).

Byte diff (MEAS): woman GEO010 vs D5e differs at offsets 38, 39 (entry 0 row and col) and 3952, 3953 (event 8,
picture id 234 and PIC arm 128). That is the T-Q7 change, nothing else.

## 3. Combat route: R_Q1D_combat_hob_troll (MEAS, replay by the unchanged `gfx_q8_route_replay.replay`)

Keys (23): `up left up up up left left left up left left left up up up up up left up up up left up`

Readout frame as in `docs/gfx-q8-route-replay.md`: start readout (x=15, y=4) = FRUA (col 4, row 15), facing W.

| key | token | facing after | FRUA cell (col,row) after the key | edge crossed (wall byte) | hook? |
|---|---|---|---|---|---|
| 0 | up | W | (4,14) | 0x00 open | no |
| 1 | left | S | (4,14) | - | - |
| 2 | up | S | (5,14) | 0x0F open (id 0, attribute 15) | no |
| 3 | up | S | (6,14) | 0x00 | no |
| 4 | up | S | (7,14) | 0x00 | no |
| 5 | left | E | (7,14) | - | - |
| 6 | left | N | (7,14) | - | - |
| 7 | left | W | (7,14) | - | - |
| 8 | up | W | (7,13) | 0x0D open (id 0) | no |
| 9 | left | S | (7,13) | - | - |
| 10 | left | E | (7,13) | - | - |
| 11 | left | N | (7,13) | - | - |
| 12 | up | N | (6,13) | 0x00 | no |
| 13 | up | N | (5,13) | 0x00 | no |
| 14 | up | N | (4,13) | 0x0A open (id 0) | no |
| 15 | up | N | (3,13) | 0x00 | no |
| 16 | up | N | (2,13) | 0x00 | no |
| 17 | left | W | (2,13) | - | - |
| 18 | up | W | (2,12) | 0x00 | no |
| 19 | up | W | (2,11) | 0x00 | no |
| 20 | up | W | (2,10) | 0x0F open (id 0, attribute 15) | no |
| 21 | left | S | (2,10) | - | - |
| 22 | up | S | (3,10) | 0x0F open (id 0, attribute 15) | **HOOK: event 20, type 1 (combat)** |

- Checks (MEAS, `checks` in the result): status end; end at the target; the only fired event is event 20 (type 1) on
  key 22; no combat before the target; no hooked cell entered before the target.
- Events passed on the way: **none** (MEAS). The start cell (col 4, row 15) carries a hook (event 19, type 11,
  passage) and is left and never re-entered.
- Secret doors crossed: none. Sacrificial keys: none (the route has no id-1 edge).
- Turns: left only (3 lefts make a right-hand turn). The search was run with `right` disabled because no DOS run has
  seen `right` yet (the orc route uses only `left`); see section 6.
- Far-side check (diagnostic, q8 rule): 14 edges checked, 0 disagree.
- The unchanged q8 replay tool gives the same end and fire for these keys (exit 0, run in this session).

Why 0x0F edges matter: key 2 (cell (4,14), S edge, byte 0x0F) is the same edge the D5e orc route crossed in DOS
(OBSERVED, `docs/gfx-q8-route-replay.md` section 2). Keys 20 and 22 also cross 0x0F edges. Those two are only
covered by the same rule (id 0 is open whatever its attribute): ASSUME, not seen in DOS.

## 4. Woman route: none from entry 0 (MEAS), start-on-hook used instead

- Walls-only search from entry 0 (every hooked cell allowed, only walls counted, same passable rule as q8): the
  reachable set is 67 cells. FRUA (col 5, row 3) is NOT in it. The tool's `walk_reach` result:
  `reachable_ignoring_hooks: false` (MEAS). The combat hook (col 3, row 10) IS reachable on the same rule (MEAS).
- The cell's four edges (MEAS): N byte 0x08 (id 0, open) is the one open side, toward FRUA (col 4, row 3); E, S and W
  bytes are 0xE9 (id 14, solid). The neighbour across the open side is not in the 67-cell region. So the room holding the woman is not connected to
  the start region in this walls build (MEAS). Whether the real game reaches it by another route (a passage, another
  area) is **HYPOTHESIS**, not tested.
- Therefore the T-Q7 variant's test-only start is the only in-slice way to fire text 136: entry 0 = (row 3, col 5,
  facing 6), so the party begins on the hook. That is the D5e V2 method (OBSERVED for text 131 there, `docs/gfx-d5e-portrait-cause.md`).
- Woman route in `routes_q1d.json`: keys `[]`, fires at begin (event 8, type 2, text 136). The tool checks: entry 0
  equals the hook with facing 6; the hook is event 8 of type 2; no walk from the D5e entry reaches the hook.
- The fire at begin is **ASSUME** until the window shows it (D5e precedent for text 131 only).

## 5. Q-D1 brief (ready to run; NOT run)

**Gate.** (a) Q-D4 restore checked: `docs/gfx-q-d4-run.md` restore section (cmp equal, OBSERVED in that doc). (b)
Time: allowed now (Wed 2026-12-02 22:13 local, outside 06:00-15:00) or any Sat/Sun; otherwise wait. Do not change model.
(c) The orchestrator confirms the two built folders in section 2 exist and their sha prefixes match.

**Stops: 2 planned, 1 spare (max 3).** Stop W = after window W. Stop M = after window M. The restore is a file copy
and needs no extra stop. Tell the user before EVERY window stop or start.

**Step 0. Backup (before any start).**
```
New-Item -ItemType Directory -Force data\work\frua-dos-backup-Q-D1 | Out-Null
Copy-Item -Recurse -Force data\work\frua-dos\game data\work\frua-dos-backup-Q-D1\game
Copy-Item -Force data\work\frua-dos\frua-dos.conf, data\work\frua-dos\.frua-dos-workarea.json data\work\frua-dos-backup-Q-D1\
```
Verify: `diff -r data\work\frua-dos\game data\work\frua-dos-backup-Q-D1\game` is empty. Record sha256 (12 chars)
of GEO010 `63ef63de`, START.DAT `e2c1edc5`, root DISK2 `DUNGCOM.TLB` `d3b1eaa7`, `DISK2\8X8DC.TLB` `385040217082`,
`BACK.TLB` `e3b8a926649d` (the D2 restore points).

**Step 1. SAVE must hold the party before start.** `PORSLICE.DSN\SAVE` must have these 14 files, each equal
(sha256) to `data\work\frua-dos-backup-D5e\PORSLICE.DSN\SAVE`: `GENA.CCH GENB.CCH SAVGAMA.CSV SAVGAMB.CSV TESTA.CCH
TESTB.CCH VAULTA.DAT VAULTB.DAT VBASE.CCH VDEX13.CCH VDEX16.CCH VDEX18.CCH VRAW50.CCH VSTR18.CCH` (plus
`frua-dos.conf` in the same folder as the backup has it). If any file is missing or different, copy the backup's
`SAVE` over before start. Do not create a party by hand.

**Window W (woman; hook on start).**
1. Install the woman folder into the work copy's design folder (non-SAVE files only):
   `Copy-Item -Force data\work\gfx-q2\q-d1\woman\PORSLICE.DSN\* data\work\frua-dos\game\PORSLICE.DSN\`
   Check: GEO010 `60c40b2a`, PICF1234 `ebf1a8c5`, root DUNGCOM `d3b1eaa7`, START.DAT `e2c1edc5`.
2. `python tools/por_frua_dos.py start --visible` (NO `-I`). Record the PID.
3. Screen check, then keys in this order (Q-D2 sequence):
   - intro (`01`): `space esc` (skip).
   - UA prompt `RULE BOOK, PAGE (n) / WHAT IS WORD # n` (`02`): check the screen, then `t e s t enter`. Only at
     this prompt. The GOG release accepts any word. Never at the main menu (T15.19).
   - main menu `CURRENT GAME DESIGN: PORSLICE.DSN` (`03`): check, then `p`.
   - party (`04`): `a down down enter`, then `down enter esc` (TESTA, TESTB).
   - `b` (BEGIN ADVENTURING). **Expected: party on (col 5, row 3) facing W; text 136 shows at once (ASSUME).**
4. No route keys. Screenshot immediately (`W-05-begin.png`). If the text waits for a key, screenshot it; send
   `enter` only to read the portrait area after the screenshot.
5. Stop W (PID recorded; message the user first).

**Window M (two monsters; route from the start view).** Restore the design first: the work copy's
`PORSLICE.DSN` must hold no `PICF1234.TLB` (delete it from the design folder only, not from SAVE).
1. Install the combat folder (non-SAVE files):
   `Copy-Item -Force data\work\gfx-q2\q-d1\combat\PORSLICE.DSN\* data\work\frua-dos\game\PORSLICE.DSN\`
   Check: GEO010 `cb0fceb2`, `CPIC1004.TLB` `8fdad010`, `CPIC1009.TLB` `109f6e5e`, root DUNGCOM `d3b1eaa7` (stock, unchanged).
2. `python tools/por_frua_dos.py start --visible` (NO `-I`). Record the PID.
3. Same keys as W, steps 3 (intro, UA prompt, menu, party) and then `b`.
4. Route, 23 keys, pace 500 ms, hold 150 ms (Q-D2 pacing):
   `up left up up up left left left up left left left up up up up up left up up up left up`
   **Expected at the last key: the hook fires (event 20, combat). Screenshot `M-02-after-route.png`.**
5. Then `enter enter` (as in Q-D2), screenshot the combat screen `M-03-combat.png`.
   **Expected (HYPOTHESIS): text "HOBGOBLINS AND A TROLL BLOCK THE WAY." and a battle with 2 hobgoblins (24x24) and
   1 troll (24x48). The counts are test values.**
6. Stop M (message the user first).

**Restore (after stop M, no window).**
- Copy the backup's design back: `Copy-Item -Force data\work\frua-dos-backup-Q-D1\game\PORSLICE.DSN\GEO010.DAT data\work\frua-dos\game\PORSLICE.DSN\`
  and the same for START.DAT (root `game\`). Delete from the work design folder: `PICF1234.TLB`, `CPIC1004.TLB`,
  `CPIC1009.TLB`, `TEST-ONLY-DO-NOT-SHIP.txt` (not in the backup).
- `cmp` every changed file against the backup (`fc /b`): GEO010 `63ef63de`, START.DAT `e2c1edc5`, root DUNGCOM
  `d3b1eaa7`, root `DISK2\8X8DC.TLB` `385040217082`. Then `diff -r` the `game` folder against the backup:
  it must be identical, SAVE included. No `PICF1*` or `CPIC1*` left in `PORSLICE.DSN`.
- The work copy must end on the area-2 walls build (GEO010 `63ef63de`), with the window PID named in the report.
- No DOSBox-X process after the stop (`tasklist`). Only the recorded PIDs were stopped.

**Screenshots.** `data\work\frua-dos-shots\Q-D1\` (`W-*.png`, `M-*.png`, plus an `action-log.txt` written as the run
goes). Never delete a screenshot.

**Measurement.**
- Picture box for the combat: x 57..231, y 109..318 (T15c, OBSERVED there; not re-measured). Count exact-EGA pixels
  with `tools/gfx_q6_two_monster.py` `classify_pixels()` and `box_pixels()` (imported, not edited), or the
  `measure_colours.py` method of Q-D2 (`data\work\frua-dos-shots\Q-D2\`). Report, per monster, the top colour shares.
- Predicted per monster (MEAS from the P3 files, `docs/gfx-q6-other-monsters.md`): HOBGOBLIN 24x24, cyan and light
  red dominate; TROLL 24x48, green dominates. Exact colours on screen with the stock root: **HYPOTHESIS** (no PoR
  or P3 capture of this screen; the Q-D2 orc on the stock root is the only colour reference, OBSERVED).
- Woman: text 136 and the portrait (88x88) in the portrait area, judged by eye (OBSERVED on screenshot). No
  measured palette claim (no PoR capture of this screen, `docs/gfx-q7-portrait-25.md` section 5).

**Pass / fail.**
- Combat pass: the hook fires on the last key; the intro text shows; two hobgoblin-sized and one troll-sized
  sprite are drawn; no DISK READ ERROR.
- Woman pass: text 136 shows at the begin, with a portrait drawn in the portrait area.
- Fail: DISK READ ERROR; no combat or text at the hook; a stray event on the way (any text before the hook on the
  combat route); a changed root file.
- Spare stop: a negative control (remove `CPIC1009.TLB`, expect DISK READ ERROR, as T15b/T15c did) only if the
  stop budget allows; it is not planned.

**Stray keys.** Send TEST only at the UA prompt, after checking the screen (T15.19).

## 6. Open risks and decisions

- **Woman part (decision for the orchestrator):** no walk reaches the hook (MEAS). Keep it as the test-only start on the
  hook (in Q-D1 as written), or drop it and write the woman up as "not reachable in the slice". The woman is not
  "outside the slice" (T-Q7 is right on that), so the drop is a choice, not a rule.
- **Combat variant root:** the T-Q6 variant carried the P3 palette-patched root (`7bb84783`). This brief uses the
  STOCK root, following the U5 default (`nopatch`) and the Q-D2 orc on the stock root (OBSERVED: the A4e and P3
  root colours did not appear on screen there). A patched-root run is not planned. If the orchestrator wants the
  P3 colours, the root file is `data/work/gfx-T15b/palette/DUNGCOM.TLB` (sha `7bb84783`, T-Q6 doc).
- **`right` key not used:** the route uses `left` only (DOS-seen). Using `right` would save keys but is unseen (ASSUME).
- **0x0F edges:** the route crosses three id-0 edges with attribute 15 (steps 2, 20, 22). Step 2 is DOS-seen (orc route,
  OBSERVED); steps 20 and 22 are the same rule (ASSUME).
- **Two-monster event:** the monsters, counts and text are test values (HYPOTHESIS). `geo.set_combat` holds 6 groups,
  so one event with two ids is valid in the data model (OBSERVED from code, T-Q6).
- **Passage at start:** the start cell carries a passage hook (event 19, type 11). Q-D2 started there with no
  level change (OBSERVED: its start view screenshot; that no passage fired is ASSUME).
- **Stock-root colours of the monsters:** not known until window M (HYPOTHESIS).
- **Work copy state:** `frua-dos` was not read by this task. The brief's Step 0 reads it, so the orchestrator must
  confirm that no other agent is using it.

## 7. Tests and state

- `tests/test_gfx_q1d_route.py`: **14 passed** (one pytest run, both env vars set; no skips). 10 synthetic
  (straight line, left-only turns, detour around a solid wall, secret door with one sacrificial enter, forbidden cell,
  unreachable target, start not re-entered, readout coordinates, refusal outside a `data` folder); 4 real-data
  (build and route check, replay with the unchanged q8 rules, the changed bytes, woman hook not walkable).
- Stops used: 0. DOS runs: none. Windows: none. Restore: nothing to restore (no DOS file changed; the design files
  were only written under `data/work/gfx-q2/q-d1/`). Commit: none. No edit to any existing tool, test or doc.
