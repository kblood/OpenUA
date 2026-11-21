# Pool of Radiance: text in other areas (study, read-only)

Status: STUDY. Answered from code, docs and static reads of the retail files. No live run, no DOSBox-X, no GameLink, no probe run (the event probe and survey were not run, not even with --dry-run). playable: false. Date: 2026-11-20. Sections 1 to 5 are the original study; live results from later the same day are in [Update 2026-11-20 (T3.5d)](#update-2026-11-20-t35d) at the end, which supersedes the ranking in section 3.

Question. The M3 text gate is met for one ECL block (ECL2 block 20, see [docs/por-conversion-plan.md](por-conversion-plan.md), entry "M3 text gate MET"). To test the 6-bit codec and the `spec-menus` framing beyond that block, the original game must run area N / block B and show text there. This note asks: which blocks exist, how much text each holds, whether the event probe can target another area, a ranked target list, and the risks.

Labels used below: **[code]** = read from the named file and function; **[doc]** = stated in a named doc; **[static]** = a byte or count check I made in memory on the retail files or the catalogs (no emulator); **[inference]** = my reasoning, not checked live.

## 1. Blocks per area and text yield

Sources: `data/work/por-catalog/catalog.json` (from `tools/por_dax_catalog.py`, [code]: block ids and `raw_size` = decoded length; GEO `raw_size` 1026 includes the 2-byte size field, so the GEO body is 1024) and `data/work/por-text/catalog.json` (from `tools/por_ecl_text_catalog.py`, [code]). The text catalog's `readable` count is **mechanical** under the diagnostic 6-bit zero-skip codec, which its own `not_claimed` and `unresolved` fields say is unverified. It is a prior for ranking, not a measured yield.

GEO partner = a GEO block with the same area and id (the pairing the save patch uses, see section 2).

| Area | ECL blocks (id: decoded size) | GEO blocks (id) | Pairing |
| --- | --- | --- | --- |
| 1 | 18: 6550, 24: 7656 | 18, 24, 31 | GEO1/31 has no ECL1/31 |
| 2 | 9: 6367, 15: 5548, 20: 7679 | 9, 15, 20 | all paired |
| 3 | 0: 7473, 8: 7500, 11: 2171, 14: 7332 | 0, 14 | ECL3/8 and ECL3/11 have no GEO partner |
| 4 | 2: 6170, 10: 7672, 21: 5710 | 2, 10, 21 | all paired |
| 5 | 3: 6800, 4: 6627, 5: 4943, 6: 4859, 7: 4105 | 3, 4, 5, 6, 7 | all paired |
| 6 | 1: 7673, 19: 3236, 25: 5652, 28: 7669 | 1, 25, 28 | ECL6/19 has no GEO partner |
| 7 | 17: 7603, 22: 3400, 23: 5640, 26: 6569 | 17, 22, 23, 26 | all paired |
| 8 | 13: 7313, 16: 5394, 27: 5079, 29: 5875 | 13, 16, 27, 29, 30, 32 | GEO8/30 and GEO8/32 have no ECL partner |

Totals [static]: 29 ECL blocks and 29 GEO blocks, matching the catalog's `ok_blocks`. 26 ECL blocks have a same-id GEO partner; 3 do not (ECL3/8, ECL3/11, ECL6/19). 3 GEO blocks do not (GEO1/31, GEO8/30, GEO8/32).

### Text yield per ECL block (text catalog, diagnostic)

`auto` = whether `tools/por_area_save.py` `auto_sets` resolves the WALLDEF sets without `--sets` ([static], in-memory call; see section 2).

| Area | ECL block | payloads | readable | short | non-text | GEO partner | auto sets |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | 18 | 122 | 106 | 14 | 2 | yes | yes (1,3,5) |
| 1 | 24 | 0 | 0 | 0 | 0 | yes | no (refused) |
| 2 | 9 | 87 | 65 | 5 | 17 | yes | yes (1,9,23) |
| 2 | 15 | 76 | 58 | 12 | 6 | yes | yes (1,19,23) |
| 2 | 20 | 117 | 83 | 22 | 12 | yes | yes (2,4,1); **the proven block** |
| 3 | 0 | 23 | 14 | 8 | 1 | yes | no |
| 3 | 8 | 78 | 75 | 2 | 1 | **no** | no |
| 3 | 11 | 42 | 35 | 5 | 2 | **no** | no |
| 3 | 14 | 94 | 78 | 16 | 0 | yes | no (survey used 1,3,5) |
| 4 | 2 | 66 | 56 | 10 | 0 | yes | yes (1,3,20) |
| 4 | 10 | 61 | 52 | 2 | 7 | yes | yes (21,22,20) |
| 4 | 21 | 81 | 63 | 7 | 11 | yes | yes (1,5,9) |
| 5 | 3 | 8 | 4 | 4 | 0 | yes | no |
| 5 | 4 | 61 | 44 | 5 | 12 | yes | no |
| 5 | 5 | 8 | 4 | 4 | 0 | yes | no |
| 5 | 6 | 39 | 31 | 7 | 1 | yes | yes (24,25,1) |
| 5 | 7 | 8 | 4 | 4 | 0 | yes | no |
| 6 | 1 | 107 | 95 | 12 | 0 | yes | no (survey used 2,6,6) |
| 6 | 19 | 37 | 34 | 3 | 0 | **no** | no |
| 6 | 25 | 86 | 57 | 17 | 12 | yes | no |
| 6 | 28 | 110 | 95 | 15 | 0 | yes | no |
| 7 | 17 | 13 | 7 | 0 | 6 | yes | yes (7,8,23) |
| 7 | 22 | 1 | 0 | 1 | 0 | yes | no |
| 7 | 23 | 0 | 0 | 0 | 0 | yes | no |
| 7 | 26 | 90 | 52 | 26 | 12 | yes | no |
| 8 | 13 | 81 | 67 | 14 | 0 | yes | no |
| 8 | 16 | 15 | 9 | 6 | 0 | yes | no (2 patterns, ambiguous) |
| 8 | 27 | 69 | 42 | 15 | 12 | yes | no |
| 8 | 29 | 76 | 57 | 7 | 12 | yes | no (3 patterns, ambiguous) |

Per area, readable / payloads [code, from the `areas` list]: area 1 106/122, area 2 206/280, area 3 202/237, area 4 171/208, area 5 87/124, area 6 281/340, area 7 59/104, area 8 175/241.

Reading the table:
- Only 9 of 29 blocks resolve by `auto`. The rest need `--sets`, and the docs do not say where those sets come from for each block (they were chosen per block in the M2 survey).
- ECL3/8 has the best readable fraction (75 of 78) but no GEO3/8 exists, so no cell can name it under the save rule (section 2). It is excluded from the target list for that reason, not for its text.
- Calibration [doc]: ECL2/20 has 83 readable payloads and produced 22 distinct strings that reproduced byte for byte on screen (`docs/por-conversion-plan.md`, entry "M3 text gate MET"). That is one data point; it does not turn "readable" into a yield.

## 2. Can the existing event probe target another area?

### 2.1 What selects the ECL block today

- **The save file.** The game's Load command (`l`, then the save letter) reads `SAVGAMA.DAT` from the DOSBox overlay ([code] `tools/por_area_save.py` docstring and `OVERLAY_HINT`; [doc] `docs/por-m2-first-view-analysis.md`, "Seven more areas via patched save copies").
- **Patched byte offsets** [code] `tools/por_area_save.py` (`AREA_DIGIT_OFFSETS`, `GEO_ID_OFFSETS`, `WALLDEF_WORD_OFFSETS`, `_patch_ops`, `DOCUMENTED_OFFSETS`):
  - 0 and 3621: area digit N.
  - 395 and 485: GEO block id g.
  - 1013, 1015, 1017: WALLDEF ids (the three sets).
  - 5518, 5525, 5527, 5529: operands inside the embedded ECL init (`21 00 g 00 02 00 ff 37 00 s1 00 s2 00 s3`).
  - 12801 to 12803: party x, y, facing.
- **Embedded ECL block (static).** I compared bytes of the retail `SAVGAMA.DAT` (13,137 bytes, [static]) with the decoded ECL2 block 20 (7,679 bytes, from the DAX TOC via `tools/por_ecl.py` `parse_dax` and `rle_decode`). Save bytes 5119 to 12797 equal the decoded block **except bytes 0 and 1** (save `00 00`, block `88 13`). The init pattern sits at block offset 397, which is save offset 5516. Bytes 12798 to 12800 are not part of it, and the pose starts at 12801.
- **What this means.** The save carries a full copy of the ECL block of the area it was saved in. `tools/por_area_save.py` patches only the init operands and the ids. The rest of that copy stays the ECL2/20 script for every area it writes. So for a patched area-4 save, the bytes the game executes from the save are still ECL2/20 unless the game also opens `ECL4.DAX` at load. [inference, important] The docs show that the load opens `GEO`, `WALLDEF` and `8X8D` files for the area [doc, `docs/por-runtime-observations.md` file-open log], and that log lists no `ECL` open (it reports only those three). Nothing in the docs shows an `ECL<n>.DAX` open, in any area, but nothing in the docs rules one out either. This is the single most important thing to confirm live.
- **Does the save copy change the text?** The M3 gate found ECL2/20 text verbatim in RAM, which fits either source. The area-patch survey checked views, not script text, so it cannot tell the two apart.

### 2.2 Does a patched save loaded by the Load command suffice?

[code] `tools/por_event_probe.py`, `load_saved_state()`: `ui.load_state(slot)` restores the DOSBox emulator state from the slot, then, only if the image changed (`load.changed`), presses the preamble keys from `survey.PREAMBLES[ex.SAVE_PREAMBLES[save]]`. For save `a` that is `l` (wait 1.0 s), then `a` (wait 4.0 s) ([code] `tools/por_survey.py` `PREAMBLES`; `tools/por_explore.py` `SAVE_PREAMBLES`). [inference] The game should read `SAVGAMA.DAT` from disk when `a` is pressed, so the overlay copy is what loads (not checked live). A patched copy in the overlay is therefore enough for the first load and for `--reload-each-cell`. The probe itself names no save file; the file name is whatever the game opens.

### 2.3 `--reload-each-cell` and the user's slot 1

- [code] `por_event_probe.py` `_reload()` calls `reload_fn` = `load_saved_state(deps, session, slot, save)`. `--slot` (default 1) selects the **DOSBox emulator state**, not the save. The save data is re-read from the overlay on each `a`.
- So the claim that the reload "restores the user's slot-1 state" is only half true: the emulator state is restored from slot 1 (a main-menu image), and the area comes from whichever `SAVGAM?.DAT` sits in the overlay at that moment. Swapping the overlay file mid-run would change the area of later reloads. [inference]
- Where hard-coded: the slot default in `por_event_probe.py` `build_parser()`; the keys in `por_survey.PREAMBLES` (`l` then `a` or `j`); the `--save` choice (`a` or `j`, `ex.SAVE_PREAMBLES`). The file name is not in the probe at all.

### 2.4 Cell block versus the loaded area (the missing check)

- [code] `por_event_probe.py` `parse_cells()` checks that each cell's block is a known GEO block of the install (`known_blocks`). It does **not** check that the block is the block of the loaded save. The probe is built on `por_synth_survey`'s Surveyor "with the walk switched off, no GEO area check" (comment near line 287).
- Consequence [inference]: a cell naming GEO2/20 while the save is area 4 would poke the GEO2/20 body into 0x3DA10 under area-4 WALLDEF and ECL. That is a silent mismatch. The new run must refuse it.
- [code] `tools/por_event_cells.py` plane-2 selection does not look at the save at all; it only reads the GEO bodies.

### 2.5 Party position and GEO window

- Position: [observed, doc] `docs/por-runtime-observations.md` records 0x1B4AD = x, 0x1B4AE = y, 0x1B4AF = facing, and the save bytes 12801 to 12803 read `0f 04 06` ([static] check of the retail save), which equal the RAM bytes at load (`0f 04 06`). So in area 2 the save pose and the RAM pose agree at load. [inference] The copy mechanism is not shown.
- Other areas: [doc, `docs/por-m2-first-view-analysis.md`] the synth survey ran on six patched areas (1, 3, 4, 6, 7, 8) with 0 failed read-backs of the same 0x1B4AD bytes. So the address appears the same in those areas. [inference] Not checked byte by byte for each area; the survey read-backs are the evidence.
- GEO window: 0x3DA10, 1024 bytes ([code] `tools/por_gamelink.py` `POKE_WINDOWS`; `tools/por_explore.py` `GEO_ADDRESS`). A poke happens only when the body differs from RAM. With a cell block equal to the loaded GEO block, no poke happens (the probe's step 2). The M2 docs record block 20's body verbatim at 0x3DA10 in area 2; other areas are not checked directly.
- `GameLink.poke` refuses any range outside `POKE_WINDOWS` ([code] `tools/por_gamelink.py`, `poke_problem`). The ECL copy in RAM is not in the window, so a RAM-side ECL swap would need a new window. Editing the save avoids that.

### 2.6 Overlay and retail protection

- Overlay: `data/work/dosbox-x/overlay/POOLRAD/SAVGAMA.DAT` ([code] `OVERLAY_HINT`). `tools/por_dosbox_run.py` `check_retail_protection()` requires the overlay write dir to sit under `data/work`, so the retail install is never written ([code]).
- Remove the copy afterwards to get the original save back ([code] `OVERLAY_HINT`).

### 2.7 Minimal design

**Step 0 (no code): discriminating live check.** Use the area-2 template with block 9 (`--area 2 --block 9`, `auto` sets 1,9,23). The area does not change, so only the ECL body question is tested. If the game runs the embedded copy, cells on GEO2/9 show ECL2/20 strings. If it opens `ECL2.DAX`, they show ECL2/9 strings. Log `ECL*.DAX` opens with `--dos-files-log` in the same run. This decides whether section 2.7 part B is needed.

**If the embedded copy is what runs (part B, tool changes):**
1. `tools/por_area_save.py`: a new `--ecl-body` option. It writes the decoded body of `ECL{N}/B` over save offset 5119 (bytes 0 and 1 kept from the template, length at most 7,682 so it stops before the pose at 12801; every ECL block is at most 7,679 bytes). `DOCUMENTED_OFFSETS` widens to that range; the sidecar records the body SHA-256. Tests in `tests/test_por_area_save.py`.
2. `tools/por_event_probe.py`: a `--save-block` argument (or a check against the save sidecar) that refuses any cell whose block differs from the save's GEO block. `events.json` records the save's SHA-256 and area/block. Tests in `tests/test_por_event_probe.py`.
3. `--reload-each-cell` needs no change (section 2.2).

**Per target and per cell** (one target per run; the overlay copy is replaced between runs):
1. Write the patched copy into the overlay (`por_area_save.py`, then the cells file for that block).
2. Run `por_event_probe.py --save a --cells <cells> --reload-each-cell`. Each cell: reload (slot state, `l`, `a`), then the approach pose poke (no GEO poke for the loaded block), `left` to the facing with the 1.0 s read-back, the baseline capture and 1 MiB RAM dump, `up`, the after capture and dump, recovery if the menu is abnormal.
3. Run `tools/por_text_gate.py` with `--ecl-block-map` if the resident block is not the default `ECL<n>/<id>`.
4. Remove the overlay copy.

## 3. Ranked targets

Ranked by the diagnostic readable count (section 1), excluding ECL2/20 (proven) and blocks with no GEO partner. "Cells" = the first six cells the `tools/por_event_cells.py` rule would select with no exclusions (ascending plane-2 values, round-robin, approach facing as chosen). Counts: `select()` [static, in memory; no file written, no probe run].

| Rank | Area / ECL block | readable / payloads | Sets | GEO nonzero plane-2 / eligible / distinct values | First six cells (x,y facing: plane-2) |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 / ECL1 18 (GEO1/18) | 106 / 122 | auto 1,3,5; loaded in the M2 survey | 179 / 179 / 12 | 7,6,N:1; 5,8,N:3; 13,8,N:5; 4,0,N:11; 0,0,N:128; 4,8,N:130 |
| 2 | 6 / ECL6 1 (GEO6/1) | 95 / 107 | refused by auto; survey used 2,6,6 | 79 / 79 / 14 | 7,0,N:1; 6,10,N:2; 6,6,E:3; 7,11,E:4; 2,11,N:6; 9,0,E:7 |
| 3 | 6 / ECL6 28 (GEO6/28) | 95 / 110 | refused by auto; not surveyed (need the Pieces operands) | 112 / 112 / 6 | 7,0,N:1; 14,3,N:4; 4,1,N:5; 0,0,N:128; 4,0,E:130; 5,0,N:131 |
| 4 | 3 / ECL3 14 (GEO3/14) | 78 / 94 | refused by auto; survey used 1,3,5 | 170 / 170 / 21 | 3,2,N:128; 7,3,S:129; 11,2,N:130; 11,10,E:131; 13,11,N:132; 12,13,N:133 |
| 5 | 8 / ECL8 13 (GEO8/13) | 67 / 81 | refused by auto; not surveyed | 256 / 246 / 29 | 1,0,W:128; 6,13,N:129; 6,11,N:130; 8,12,E:131; 10,9,E:132; 11,9,W:133 |
| 6 | 4 / ECL4 21 (GEO4/21) | 63 / 81 | auto 1,5,9; live area-4 load [doc] | 132 / 131 / 19 | 6,13,N:1; 7,13,N:2; 4,5,N:3; 13,10,N:4; 13,6,N:6; 2,11,E:8 |

Facing letters: N = 0, E = 2, S = 4, W = 6. Values 128 and above are as the rule returns them; the rule does not interpret them.

Excluded and why:
- ECL3/8 (75 of 78 readable): no GEO3/8, so the save rule cannot name it.
- ECL6/19, ECL3/11: no GEO partner.
- Area 2 blocks 9 and 15 (65 and 58 readable): same area as the proven block. They are the Step 0 control in section 2.7, not targets.
- ECL5/6 (31 readable, auto 24,25,1): area 5 was not run in the M2 survey, because its Pieces 24,25 refer to a two-record WALLDEF and a missing block 25.

## 4. Risks and what the orchestrator must confirm live first

Confirm live, in this order:
1. **The resident ECL script after a patched load.** Use the Step 0 control (GEO2/9 with ECL2/20 body) and `--dos-files-log`: do `ECL*.DAX` files open, and do cells on GEO2/9 show ECL2/9 or ECL2/20 strings? Until this is known, a text result from a patched area is not attributable to that area's ECL block.
2. **Position bytes are the same in each target area** (read 0x1B4AD..AF after load in the target area, not only through survey read-backs).
3. **The GEO body for a target lands at 0x3DA10** (dump after load; compare with the GEO body).
4. **Load keys in the target area.** The preamble `l` then `a` must open the save menu with no prompt, as in area 2. The area-4 M2 check used it, but the docs do not record the key timing per area.

Risks:
- **Wrong text attributed to a block.** The text gate maps cell to ECL by the default rule (`tools/por_text_gate.py`, `default_ecl`). If the resident block is ECL2/20 (section 2.1), every new area's text would be scored against the wrong ECL and the gate would report `gate-not-met` for the wrong reason. Or a match on ECL2/20 bytes would look like new text.
- **Cell and save mismatch** (section 2.4): silent, because nothing checks it.
- **Overlay file changes mid-run**: `--reload-each-cell` re-reads `SAVGAMA.DAT` at each reload (section 2.3). One run = one save copy.
- **Left-over overlay copy**: a patched save shadows the retail save until removed (section 2.6).
- **Missing sets**: 20 of 29 blocks need `--sets`, and the sets come from the block's Pieces operands. The docs do not give a per-block table; a wrong set loads the wrong wall art, which the view check would show but the text probe would not.
- **Stuck encounters and recovery**: the M3 runs needed reloads (one `abnormal-stuck` in 60). Expect the same in other areas, possibly more (monster-heavy blocks).
- **Save-embedded bytes 0 and 1** differ from the block (`00 00` against `88 13`); their meaning is unknown. A body written without them may fail to load. [inference]
- **Block size**: every block fits before the pose at 12801 (max 7,679 bytes), but the tool's `DOCUMENTED_OFFSETS` would need to widen for part B.
- **The codec and the framing are still hypotheses**: the readable counts depend on the 6-bit codec, and the `spec-menus` framing is unproven. A new area with many readable payloads may still show no on-screen match.

## 5. What this study could not determine from code

- Whether the game opens `ECL<n>.DAX` at any point during play (section 2.1): no log in the docs shows it.
- Whether the bytes 0 and 1 of the embedded block matter.
- The sets for 20 of the 29 blocks (the Pieces operands per block, which `auto_sets` does not read for them).
- Whether `0x1B4AD`, `0x3DA10` and the load keys are the same in each target area when read directly (only survey read-backs exist).
- The actual text yield: the readable counts are mechanical, and only ECL2/20 has an on-screen comparison.
- Whether a state restore (`load-state` in DOSBox-X) also restores any open DOS file handle to the save or GEO files; the code does not show it.

## Update 2026-11-20 (T3.5d)

Two live results from earlier today supersede parts of sections 2 to 4. Source: the progress log in [docs/por-conversion-plan.md](por-conversion-plan.md) (entries "T3.5a live check" and "T3.5d live result"), `data/work/por-text/gate-geo1-18-ecl1/text-gate.md` and `data/work/por-text/ev-geo1-18/events.json`.

1. **Patched save, ECL1/18 body (T3.5d).** A save patched with `por_area_save --ecl-body 1/18` (area 1, GEO1/18) and run through the event probe over 30 cells showed the plaza text. Gate mapping GEO1/18 -> ECL1/18 gave 4 exact strings. The mapping GEO1/18 -> ECL2/20 (the unpatched body) gave 0. This supports the reading in section 2.1 that the game runs the ECL body embedded in the save (hypothesis, not yet proven: the overlay copy was the file read, and the DOS open log does not show it).
2. **The text is the same in every cell (corrected 2026-11-20 after T3.6).** The same 4 strings appear after `up` in all 30 cells at the same RAM offsets, although the approach pokes put the party on 30 different cells (readback confirmed). The before screenshots show no text and the strings are absent from the before dumps, so the text is NOT on screen at load: the first `up` after a load/poke triggers it, whichever cell that is (hypothesis: an area-wide on-move or first-step event). Independent cell events for this block: about 1, and the gate (4 of 20 strings, 5 required cells) stays **not met**. The "29 distinct cells" in the gate report is not evidence of 29 separate triggers. The events file records `moved`/`reached` as null for every record, so position change was not confirmed by that field.

**Verified (live):**
- ECL2/20 (GEO2/20): 22 exact strings over 99 cells (plan entry "M3 text gate MET"). Still the only block with cell-level text evidence.
- ECL1/18 with its own body embedded in the save: 4 exact strings, identical in all 30 cells after `up` (area-wide trigger hypothesis; about 1 independent event).
- The embedded-body reading is supported for ECL1/18 (positive) and was consistent with GEO2/9 (T3.5a, where text came from ECL2/20).

**Not verified:**
- That the game opens `ECL<n>.DAX` at load or in play. The overlay copy is still the most likely source, but no open log shows it.
- Any cell-triggered text in ECL1/18. None of the 30 cells is a usable cell-trigger result (see below).
- Opcode meaning. The only opcode evidence is in `data/work/por-text/ctx-geo1-18/string-context.md`, not in this doc: under the `spec-menus` framing all 4 strings sit in operands of opcode 0x15 (VERTICAL_MENU); under `conservative` the walk stops at 0x15 and the strings are not reached. Hypothesis: these are menu-prompt operands shown on load. The study doc has no per-block opcode table, so the ranking below uses string counts and setup risk only.
- Whether the readable count is a yield. ECL1/18 had 106 readable payloads and only 4 strings were seen on screen (ECL2/20: 83 readable, 22 seen). Readable counts overstate what appears on screen, so they are a weak ranking key.

**Cell-trigger candidates in ECL1/18.** `data/work/por-text/cells-geo1-18.report.md`: 179 non-zero plane-2 cells, 30 tested, so 149 untested. All 12 plane-2 values already appear in the 30 tested cells, so value coverage adds nothing. Because the plaza text is on load, it does not cover any particular cell, so the 149 untested cells are the candidate set. The 30 tested cells cannot separate cell triggers because position was not observed. Any next run on this block needs position read-back (see section 4, item 2) before a cell-trigger claim. No specific cells are proposed here.

**Re-ranked next targets (hypothesis, for the next live run; ECL2/20 and ECL1/18 excluded).** Ranked by readable count, adjusted for setup risk (`auto` sets, GEO partner, live load documented):

| Rank | Area / ECL block | readable / payloads | GEO plane-2 non-zero / values | Why this rank |
| --- | --- | --- | --- | --- |
| 1 | 6 / ECL6 1, GEO6/1 | 95 / 107 | 79 / 14 | Highest readable count of the untested blocks with a GEO partner. Sets 2,6,6 loaded in the M2 survey. Auto sets refused, so the sets must be passed explicitly. |
| 2 | 4 / ECL4 21, GEO4/21 | 63 / 81 | 132 / 19 | Lowest setup risk: `auto` sets 1,5,9 resolve, and area 4 is a documented live load. Lower text count than rank 1 or 3, so it is ranked above them for setup, not yield. |
| 3 | 6 / ECL6 28, GEO6/28 | 95 / 110 | 112 / 6 | Same readable count as rank 1. Sets unknown (needs the Pieces operands, not yet read), so setup risk is higher. |
| 4 | 3 / ECL3 14, GEO3/14 | 78 / 94 | 170 / 21 | Survey used sets 1,3,5 in area 3. Many non-zero cells, so good for cell-trigger work later. |
| 5 | 8 / ECL8 13, GEO8/13 | 67 / 81 | 256 / 29 | Largest cell set, but sets unknown and not surveyed. Last for setup risk. |

Method change (proposal): for each target, first do one reload, one screenshot, then one `up`, with no cell walk. If the same text appears after `up` at any cell, it counts as one result and does not add cells. Walk cells only if the text differs between cells, and read the position bytes (0x1B4AD..AF) after each approach.

Excluded from the table: ECL3/8 (no GEO partner), ECL6/19 and ECL3/11 (no GEO partner), ECL1/24 (0 payloads), ECL7/23 (0 payloads). The sizes of the rankings come from the section 1 and 3 tables; no new counts were made for this update.
