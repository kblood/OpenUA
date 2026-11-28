# G-ART D5b (PLAN P, follow-up to D5): the room tiles in DOS, the orc's index 8, and the 0/8 question

Labels: OBSERVED = seen on a DOSBox-X screenshot (path given) or read from a file here; MEAS = measured from a
file or PNG here; ASSUME = taken without proof; HYPOTHESIS = not settled. Every DOS statement below comes from a
shot the agent viewed (`Read`) and from the pixel counts of that shot.

Tools: `tools/gfx_orc_dark_grey.py` (new), `tools/gfx_dungcom_pack.py` (new variant `swap`, default unchanged),
`tools/gfx_dungcom_dos_compare.py` (new class map `swap`, default unchanged). Tests: `tests/test_gfx_orc_dark_grey.py`
(11, new), plus the existing `test_gfx_dungcom_pack.py` (24), `test_gfx_dungcom_dos_compare.py` (7),
`test_gfx_combat_pack.py` and `test_gfx_a4e_combat_palette.py`: **85 passed in one run**, no skips.

## 0. Result in one table

| Question | Answer | Label | Evidence |
|---|---|---|---|
| Does the corrected room build (`pack4`: planar, EGA identity, no palette write) draw in DOS? | Yes. 42 of 43 clean cells match the planar tile exactly (the 43rd is under the cursor) | OBSERVED | `data\work\frua-dos-shots\D5b\R1-04-combat.png`, `data\work\gfx-d5\compare\R1-04-ega-planar.json` |
| Does the identity room look like PoR's combat room? | Not in its battlefield colour: the field is **black** (84% of the room box). PoR's combat field is **dark grey** (59%) | OBSERVED | R1 shot vs `data\work\por-text\ev-t228p\shots\abnormal-01-after-e3.png` (section 2) |
| Does the swap room (PoR 0 -> entry 8, PoR 8 -> entry 0) look like PoR's? | Its field is dark grey (84%), black share 2.9% (PoR 11.6%). Same colour family, not the same proportions | OBSERVED (colour family), HYPOTHESIS (the mapping itself) | `D5b\R3-02-combat.png`, `compare\R3-02-swap-planar.json` (42/43 exact under its own map) |
| Orc: does writing PoR 8 as entry 8 (dark grey) instead of entry 0 (black) show in DOS? | Yes. The orc's 88-native-pixel PoR-8 set turns dark grey on screen; the orc box has 1,330 dark-grey screen pixels, the same count as the black pixels of the same orc box in the earlier T15b run | OBSERVED (the change), MEAS (counts) | `D5b\R2-02-combat.png`, `T15b\CPIC-04-combat.png` |
| Is "PoR 8 = dark grey" right? | **Not settled, and the PoR field evidence now argues against the premise.** If PoR's index 0 is dark grey, PoR's index 8 is probably black, which is what A4e already writes for the orc | HYPOTHESIS | section 3 |
| Which DungCom set does the converted module ask for? | Set 1 (the orc room, OBSERVED). For the other combats: set 1 unless the module's art byte is set; the converter writes no such byte | OBSERVED (room 1), HYPOTHESIS (others) | section 5 |

## 1. The DOS runs (4 window stops; all messages sent before each stop)

Backups: `data\work\frua-dos-backup-D5a` (SHA256SUMS.txt, 108 files), unchanged. Work copy: `data\work\frua-dos\game`.
Design for all three runs: the D5 orc design (`data\work\gfx-d5\design-A\PORSLICE.DSN`: GEO010 `7b31086b`, PICF1235.TLB),
with the per-id room files `DUNG1001..1005.TLB` from a pack. Route `R_A3_orc_fight_only` (25 keys, `--pace-ms 500
--hold-ms 150`), then ENTER, ENTER. Copy protection: `T E S T ENTER` (UA's own prompt).

| Run | Window PID | Room tiles | Root DISK2 files | Orc | Shot | Stop after |
|---|---|---|---|---|---|---|
| R1 | 32728 | `pack4` (ega, planar) | stock DUNGCOM `d3b1eaa7` | stock spearmen (no CPIC1003) | `D5b\R1-04-combat.png` | stop 2 |
| R2 | 38688 | `pack4` (ega, planar) | A4e window DUNGCOM `a06d9f86` | `CPIC1003.TLB` orc v8 | `D5b\R2-02-combat.png` | stop 3 |
| R3 | 8700 | `pack5` (swap, planar) | A4e window DUNGCOM `a06d9f86` | `CPIC1003.TLB` orc v8 | `D5b\R3-02-combat.png` | stop 4 |

Stop 1 (PID 10484, the area-2 walls window) was the first stop. Restoration (section 6) is not a stop.

## 2. Task 1: the corrected room build (`pack4`) in DOS

- R1 compare (`--map ega --written planar`): origin (23,70), 49 cells, 43 clean, **42 exact**
  (`data\work\gfx-d5\compare\R1-04-ega-planar.json`). Same result as D5 run C (42/43), which used the other payload
  and map, so the planar payload is now confirmed in DOS with the EGA identity (OBSERVED).
- Screen (`R1-04-combat.png`, viewed): stone-cobble floor band at the bottom, a grey stone wall piece top right, black
  battlefield, four stock spearmen and the party. The room tiles are PoR's stone art, but the battlefield is black.
- Colour shares in the battlefield (x 25..358, y 70..355; MEAS):

| | black | dark grey 85 | light grey 170 | white |
|---|---|---|---|---|
| PoR combat screen (`ev-t228p abnormal-01-after-e3.png`) | 11.6% | 58.9% | 20.9% | 3.0% |
| FRUA R1 identity (`pack4`) | 83.9% | 2.2% | 5.0% | 1.0% |
| FRUA R3 swap (`pack5`) | 2.9% | 84.2% | 5.0% | 1.0% |

The PoR screen uses the EGA standard colours (its colours are exactly (0,0,0), (85,85,85), (170,170,170), (255,255,255),
MEAS), so PoR's field is EGA 8 and not black. The FRUA room's field is tile item 23 = PoR tile 22, which is all
index 0 (D5 census, MEAS). So under the identity map the field is black, and the PoR screen says it should not be.
The crops are not identical (PoR's crop holds more of the stone band), so only the colour family is compared.

## 3. The 0/8 question (the premise of task 2)

The D5 identity map (0 -> 0, 8 -> 8) was an ASSUME for PoR's palette, supported only by FRUA's own entries (probe E:
entry 0 black, 8 dark grey; OBSERVED). The PoR screen contradicts it for the field: PoR's index 0 would have to be
dark grey. Two readings remain:

- (a) PoR's palette maps index 0 to dark grey and index 8 to black (a remap). Then the room swap (R3) is right, and
  the orc's PoR 8 should be **black** (entry 0), the A4e choice.
- (b) The field is not PoR tile 22 (ASSUME: the room draws other tiles). Then the identity map may stand.

R3 settles the room only in the sense that the swap matches PoR's field colour; it does not prove the swap per tile,
because the PoR screen has no tile-level comparison here (the PoR geometry differs, and no tile match of PoR's
screen was run). The orc is therefore **not** settled in favour of 8 -> entry 8: under reading (a) the A4e map (8 -> black)
is correct. The orc variant changes what the screen shows (OBSERVED), but its colour is a hypothesis, and the
evidence now leans the other way.

## 4. Task 2: the orc, PoR 8 as entry 8 (run R2, R3)

- The A4e per-id file writes PoR 8 as entry 0 (`gfx_a4e_combat_palette.window_map`: `cmap = {0: KEY, 8: 0}`). Entry 0
  is black on the combat screen (OBSERVED, probe E), so the orc's PoR-8 pixels are black (run T15b, CPIC-04).
- `tools/gfx_orc_dark_grey.py` reproduces the A4e file byte for byte (sha `80e70be8...`, MEAS) and writes the variant
  with PoR 8 -> entry 8. The variant differs from the baseline at exactly the 88 bank-0 pixels that are PoR 8
  (MEAS, of 576); PoR 0 stays the key (255); the window entries (174..254) are unchanged; entry 8 is in no palette
  item (palette items cover 32..255, MEAS), so the root needs only the A4e window DUNGCOM (`a06d9f86`).
- Shot R2: the orc now shows dark grey (the dark-grey count in the orc box is 1,330 screen pixels). The black count of
  the same box fell by 542 (9,266 -> 8,724) because the orc sprite overlays the room's black field, so the count is
  not a clean "exactly these pixels" test. The 1,330 equals the black count of the orc box in T15b CPIC-04 (MEAS),
  which fits "the same pixels changed" but does not prove it.
- Damage to stock pixels (MEAS, `stock_entry_usage`): stock CPIC pictures use **0 pixels of entry 8** (entries 0..16
  are used, entry 0 33,948 px), so the variant changes no stock monster pixel. The root CPIC is not touched.
- Verdict on task 2: the change is real on screen and is the only difference from A4e; whether dark grey is PoR's
  colour is **HYPOTHESIS**, and section 3 says the black reading is at least as likely.

## 5. Task 3: sets 2-5, unused tiles (static)

- `tools/gfx_dungcom_pack.py` already writes `DUNG1001..1005.TLB` for all five sets (`perid-tiles`, `perid-markers`,
  `probe`); `test_gfx_dungcom_pack.py` line 262 pins the five names. Nothing new was needed.
- Which set a combat asks for (code, `src/engine/boot.c`): `l3f24` (the combat art load, lines ~55800-55850): outdoor
  combat reads the library id from the ds map header (default 1) and loads `DungCom1` on an ordinary terrain cell;
  indoor combat loads `WildCom1` (the path that disagrees with the observed DUNGCOM room: HYPOTHESIS, a contradiction
  noted earlier). `l0d84` (the combat-event editor setup) always loads `DungCom1`.
- So the set is decided by the module's header id: set 1 by default. `tools/por_to_frua.py` and `tools/geo.py`
  write no DungCom id (grep, MEAS), so every converted combat asks set 1 unless the stock header byte is copied from the
  PoR side (HYPOTHESIS). Sets 2-5 are not requested by any converted encounter that this work has checked.
- Unused tiles: FRUA items 2, 3, 7, 10, 12, 13, 15..22, 25 and 26 are not drawn in the room (MEAS, probe D). Their
  PoR match is ASSUME (identity order). Item 26 is FRUA-only and stays stock.

## 6. Restoration and the running window

- Stops used: 4 of 5 (PIDs 10484, 32728, 38688, 8700). Starts: 32728, 38688, 8700 and the restored build's PID.
- Restored (`cmp` against the backup, 50 files, all equal): root `DISK2\8X8DC.TLB` 38504021, `BACK` e3b8a926,
  `DUNGCOM` d3b1eaa7, `CPIC` 425db34d, `WILDCOM` 2845d29a; `PORSLICE.DSN\GEO010.DAT` 63ef63de, the other GEO and GAME001
  files, the SAVE folder (14 files) and `START.DAT` e2c1edc5. No `DUNG1*`, `CPIC1*` or `PICF1235` in the design.
  `DISK2\PICF.TLB` is the install's stock file (cmp equal to the install).
- Window running at the end: **PID 16152**, visible, the restored area-2 walls build. Boot shot:
  `data\work\frua-dos-shots\D5b\R-final-boot.png`.

## 7. Not done / next

1. A PoR tile-level match of its own combat screen (geometry and palette): would settle reading (a) vs (b) in section 3.
2. A DOS run with the orc at PoR 8 = black *and* the swap room, to see whether the orc colours and the room colours agree
   (the most likely configuration under reading (a)). Not run: five-stop budget.
3. Sets 2-5 in DOS: not run. The room asks set 1.
4. The DungCom id byte of the module (section 5): not measured in the converted GEO files.

## 8. Files

- Shots: `data\work\frua-dos-shots\D5b\` (R1-00 .. R1-04, R2-00 .. R2-02, R3-00 .. R3-02, R-final-boot).
- Compare JSON: `data\work\gfx-d5\compare\R1-04-ega-planar.json`, `R2-02-ega-planar.json`, `R3-02-swap-planar.json`.
- Packs: `data\work\gfx-d5\pack4` (identity), `data\work\gfx-d5\pack5` (swap), `data\work\gfx-d5b\orc-v8`
  (`CPIC1003.TLB` variant, `CPIC1003-a4e-baseline.TLB`, `report.json`).
- Backup: `data\work\frua-dos-backup-D5a` (unchanged).
