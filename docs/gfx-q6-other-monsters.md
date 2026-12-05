# T-Q6: other monsters, two-monster combat variant (static; Q-D1 brief)

Status: STATIC TEST-ONLY VARIANT BUILT AND READ BACK. Not a conversion, not for shipping, not installed anywhere.
playable: false. **Stops used: 0.** No DOS, DOSBox-X or game was started or stopped. `data/work/frua-dos` was not
read or written. The area-2 design was read only from `data/work/frua-dos-backup-D5e/`. Nothing committed.

Labels: OBSERVED = read from a file or stated in a repo doc (path given); MEAS = measured by this task from files;
ASSUME = taken without proof; HYPOTHESIS = not settled.

## 1. Question

Only ORC 3 and KOBOLD 1 are bound to converted events (`docs/gfx-p3-combat-all.md`, T15.1; OBSERVED). The other
21 P3 per-id monster files are built but never seen in DOS (T15.1 "Needs DOS"). T-Q6 asks: can one combat event list
two non-orc monsters, so that a single DOS fight shows both pictures? And if not, what is the fallback?

## 2. Choice of monsters (MEAS, from the P3 files)

| id | name | file | size | distinct colours (decoded) | alias note (P3 report `aliases`) |
|---|---|---|---|---|---|
| 4 | HOBGOBLIN | `data/work/gfx-p3/run1/CPIC1004.TLB` | 24x24 | 10 (dark grey, cyan, light red dominate) | same pixels in CPIC1, CPIC2, CPIC4 (the alias id) |
| 9 | TROLL | `data/work/gfx-p3/run1/CPIC1009.TLB` | 24x48 | 6 (green dominates) | same pixels in CPIC2, CPIC8 |

The pair is clearly different: size (24x24 vs 24x48) and colour family (cyan/red vs green). Neither is the orc.
HOBGOBLIN is the preferred alias id the plan asks for. KOBOLD 1 and ORC 3 are not used.

## 3. The variant (MEAS, read back by the tool)

Built by `tools/gfx_q6_two_monster.py` into `data/work/gfx-q2/t-q6/` (result: `t-q6-result.json`, verdict pass).

- **Design source:** `data/work/frua-dos-backup-D5e/PORSLICE.DSN/GEO010.DAT`, sha256 starts `63ef63de` (OBSERVED,
  the restore-check value in `docs/gfx-plan-q2.md` section 4).
- **Cell:** FRUA (col 3, row 10), which is PoR (x 10, y 3) under the one-route transpose (`por_encounter_events.py`).
  Free before the change (no hook); all four sides open in the GEO (MEAS by scan). Reachability from the start is
  **ASSUME** until the route is computed (section 6).
- **Event:** new combat event in slot 20 (was type 0, MEAS), hooked by byte 4 = 21 on that cell. Groups
  `[(4, 2), (9, 1)]`, text_id 19 (the STRG string at index 18, 1-based ids), picture 0 (no PIC arm). Written by
  `tools/por_encounter_events.py` `run()` (imported, not edited), which the tool drives with a one-encounter manifest.
- **Intro text:** "HOBGOBLINS AND A TROLL BLOCK THE WAY." (test text).
- **Counts:** 2 hobgoblins, 1 troll. `count_label` = hypothesis: not seen on any PoR screen (TEST-ONLY values).
- **Bytes changed** in GEO010 against the source: 37 bytes, at offsets 674 to 7396 (MEAS). Every cell other than
  (3,10) keeps its bytes (test `test_real_variant_changes_only_one_event_slot_and_the_hook`).
- **Other design files:** unchanged, byte-equal to the D5e backup (test).
- **Per-id files, copied into the variant's design folder** (`variant/PORSLICE.DSN/`), sha256 equal to the P3 report
  (OBSERVED in `data/work/gfx-p3/run1/report.json`):
  - `CPIC1004.TLB` 8fdad010b72809c5...
  - `CPIC1009.TLB` 109f6e5e3e144973...
- **Root palette:** `variant/root/DUNGCOM.TLB` = `data/work/gfx-T15b/palette/DUNGCOM.TLB`, sha starts `7bb84783`
  (the P3 palette-patched root DUNGCOM used by T15c; OBSERVED there). Stock root files are not touched.
- **Labels:** `variant/TEST-ONLY-DO-NOT-SHIP.txt` and `data/work/gfx-q2/t-q6/TEST-ONLY-DO-NOT-SHIP.txt`.

Read-back (`read_back()`): hook on the cell, event type 1, groups equal `[(4,2),(9,1)]`, intro text equal. All pass.

## 4. Screen classifier (for the Q-D1 screenshot check)

`classify_pixels()` maps each RGB pixel to the nearest of the 16 EGA standard colours (`por_pic_decode.EGA_STANDARD_PALETTE`,
imported) and counts exact-EGA pixels. `compare_shares()` passes when every pixel is exact EGA and each colour share
is within a tolerance (default 1.0 point; T15c used 0.6). `box_pixels()` takes the DOS picture box from T15c
(x 57..231, y 109..318; OBSERVED there, not re-measured).

- The reference for a share check is the packed per-id file itself (MEAS). A PoR-side monster screen is not in the
  repo, so this is **not** a PoR comparison. P3 reported that its packed palette equals EGA at every non-key pixel
  (T15.1, OBSERVED in its report; not re-checked here). **ASSUME** PoR uses the EGA standard palette.
- The classifier is tested on synthetic frames only (18 tests, section 5). No DOS image was read.

## 5. Tests and runs

`tests/test_gfx_q6_two_monster.py`: 18 tests (12 synthetic; 6 real-data / read-only, which skip without the env
vars and inputs). Run once with the two env vars: **18 passed**.

- The first run had 1 failure, which was my own wrong expectation in a synthetic test (nearest EGA to (250,5,5) is
  entry 4, dark red (170,0,0), not 12). The tool was right; the test expectation was fixed; the second run gave
  18 passed. Both runs are reported here.
- Not run: `tests/test_gfx_p3_combat_all.py` (named in the plan's acceptance). The task brief allowed only this
  file, so that acceptance item is **not done** in this report.

## 6. Open points (what the static part cannot settle)

- **Two monsters in one event (OBSERVED from code):** `geo.set_combat` takes up to 6 groups, so one event holds both
  ids. No converter edit was needed, so the two-combat fallback is not used.
- **Whether DOS draws both pictures (HYPOTHESIS):** that each group's sprite loads from its own `CPIC1<id>.TLB` in the
  design folder. T15b and T15c showed this for the orc (CPIC1003) and kobold (CPIC1001) fights only.
- **Whether the combat screen shows the intro text (HYPOTHESIS):** listed as not established in `por_encounter_events`.
- **Reachability of (col 3, row 10) (ASSUME):** no route computed. The Q-D1 agent must compute a route to that cell
  statically (`tools/por_slice_route.py` semantics, or `tools/gfx_q8_route_replay.py` for a recorded walk) before any
  DOS window opens. If the cell is unreachable, pick another free open cell and rebuild with the same tool.
- **Counts (HYPOTHESIS):** the group sizes are test values.

## 7. Q-D1 brief outline (two-monster variant; NOT run)

Q-D1 is the plan's combined run (`docs/gfx-plan-q2.md` section 4, order 1). This part is the two-monster half.

1. **Gate:** T-Q6 and T-Q7 static accepted; the Q-D4 restore checked by the orchestrator. Time window allowed
   (Sat/Sun, or weekday outside 06:00-15:00 local). Otherwise wait; do not change model.
2. **Backup first:** `data\work\frua-dos-backup-Q1` (SAVE, START.DAT, the design folder, root `DUNGCOM.TLB`).
   Message the user before any window stop or restart.
3. **Install the variant into the work copy only:** copy `variant\PORSLICE.DSN\*` into the design folder, and
   `variant\root\DUNGCOM.TLB` into the root, as the T15c setup did. Do not install into `G:\Games\Unlimited Adventures`.
4. **Start:** `tools/por_frua_dos.py start --visible` (no `-I`). Record the PID.
5. **Keys:** check the screen first. `T E S T ENTER` only at UA's own copy-protection prompt, never at the main menu
   (T15.19). Walk the computed route to cell (col 3, row 10). Screenshots to `data\work\frua-dos-shots\Q1\`.
6. **Pass (expected, HYPOTHESIS):** the combat text "HOBGOBLINS AND A TROLL BLOCK THE WAY." and a battle with both
   monster shapes present (24x24 cyan/red and 24x48 green). Run the classifier on the picture box of each frame;
   each picture must be exact EGA with shares within the tolerance of its CPIC file (section 4).
7. **Negative control (optional, one more stop):** remove `CPIC1009.TLB`; expect DISK READ ERROR, as T15b/T15c
   did for the orc and grain. Skip it if the stop budget is needed for the woman variant.
8. **Restore:** `cmp` every changed file against the backup (GEO010 back to `63ef63de`; `DUNGCOM` back to `d3b1eaa7`
   stock; no `CPIC1*` or `PICF1*` left in PORSLICE; `START.DAT` `e2c1edc5`). The window must end on the area-2 walls
   build, with its PID in the report. Stops planned: 2 (variant, restore) plus the optional control.

## 8. Reading order of files

- Tool: `tools/gfx_q6_two_monster.py`. Test: `tests/test_gfx_q6_two_monster.py`.
- Result: `data/work/gfx-q2/t-q6/t-q6-result.json` (plus `manifest.json`, `event/` = the raw tool output,
  `variant/` = the variant folder with the root copy).
