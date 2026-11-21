# Observed screen class per plane-2 value (T2.29)

Status: OBSERVATION-ONLY. Pixel classes of the event-probe screenshots, grouped by the plane-2 value of the walked cell. Labels are hypotheses. `playable: false`.
Date of the runs: 2026-11-20/21. Plan entries: T2.9, T2.14, T2.25, T2.27, T2.28.

Tool: `tools/por_observed_screen_class.py` (test: `tests/test_por_observed_screen_class.py`). Output, git-ignored: `data/work/por-observed-screen-class/observed-screen-class.json` and `.md`.

**Paths (T9.12, 2026-11-21).** The stored `data/work/por-observed-screen-class/observed-screen-class.{json,md}` was the pre-T9.10 v1 output (first-abnormal owner rule). It is now overwritten with a re-run of the fixed tool, and **v1 now equals v2** (`data/work/por-observed-screen-class-v2/`, byte-identical JSON and Markdown). The pre-T910 copy is kept beside it as `data/work/por-observed-screen-class/observed-screen-class-pre-T910.{json,md}`. Use the main-folder files or the v2 folder; do not use the pre-T910 copy for any owner-dependent count. Command used: `python tools/por_observed_screen_class.py --install "<POOLRAD folder>" --out data/work/por-observed-screen-class-v2` (default runs, data and text table).

## Question

The 19 observed-text values of GEO2/20 each seem to lead to a message. The live evidence of 2026-11-20/21 says at least one does not: value 129 ends in a combat screen, value 131 seems to end at a `(WHAT DO YOU DO?)` prompt, and value 130 shows a goblin picture. This note classifies every window screenshot of the eight event-probe runs and asks which values show a combat or a menu screen.

## Answer

- **Combat:** value 129 only. The combat screens are one cell, GEO2/20 (11,0), in run `ev-t228p` (record 1) and run `ev-t228q` (records 1, 2 and 3). Twelve of them show the grey battlefield with the MOVE bar; six show a blank grey screen with no bar and no battlefield (the combat-entry state, which the grey cue alone also calls combat).
- **Menu:** value 128 only. One record, run `ev-t227b` record 4 at GEO2/20 (14,1), where the encounter command bar `COMBAT WAIT FLEE ADVANCE` is up. That record was recovered by the probe.
- **No other value** of the 19 shows a combat or a menu screen in any after-screen. Values 130 and 131 show only message and empty-pane screens. The `(WHAT DO YOU DO?)` prompt is not separated from a message by these pixel tests (see limits), so the 131 result says nothing about that prompt.
- Both flagged values come from abnormal episodes (the probe's `abnormal-stuck` or `abnormal-recovered` records). Neither flag comes from a normal walk.
- **Attribution fix (T9.10, 2026-11-21):** the unnamed `abnormal-NN*.png` files now take their owner record from `tools/por_abnormal_shot_owner.py` instead of the first abnormal record of the run. That moves seven files of `ev-reload1` from plane-2 141 to 143, so the per-value counts of 141 and 143 change. The counts of 128 and 129 do not change, and neither do the flags. Details and the before/after table are in the last section of this note.

## Method

- Input: 356 window PNGs of eight runs (`ev-reload1`, `ev-reload2`, `ev-geo2-9`, `ev-oos-ceiling`, `ev-t227`, `ev-t227b`, `ev-t228p`, `ev-t228q`). Every BEFORE, AFTER and AFTER-KEYS PNG named by `events.json` is SHA-checked through `tools/por_ceiling_walked.py`. The `abnormal-NN*.png` files that events.json does not name take their owner record from `tools/por_abnormal_shot_owner.py` (imported, not copied). An undecidable owner leaves the frame unattributed. The first version of this tool gave every such file the first abnormal record of its run; see the attribution fix below.
- Plane-2 of a cell is read from the GEO block in the install (read only). The BEFORE shot is taken at the approach cell, so its value is the approach cell's plane-2, not the target's. The note's `plane2=N` text agreed with the GEO block on every record (0 mismatches).
- Each PNG is decoded to the 320x200 EGA frame (`tools/por_view_tiles.py`, client origin 8,51). Three cues:
  - **bottom bar** (rows 192..199): the ink mask (pixels other than the bar's most common colour) is compared with four reference masks cut from known shots. A bar is named only on an exact mask match.
  - **grey share**: the share of EGA 8 (dark grey) in the right-hand panel and the message pane. It is exactly 0.0 on every non-combat screen in the data and 0.86 to 0.95 on the combat screens. `GREY_CUT = 0.5`.
  - **message ink**: the share of the message pane (rows 136..179) that is neither black nor the red border. Text panes read 0.026 and up; empty panes 0.0043 or less. `MESSAGE_INK_CUT = 0.015` sits in that gap.
- Classes, in order: **combat** (grey share >= 0.5, or the MOVE bar); **menu** (the CMD bar); **message** (the PRESS bar, or the AREA bar with text in the pane); **map-view** (the AREA bar with an empty pane); **other** (anything else).

## Per value (GEO2/20 shots)

Counts are screenshots, not cells: one cell can own a before, an after and an after-keys shot. "Flag" marks a value with an after-screen (after, after-keys, or abnormal-after) that is combat or menu. Values 0, 140, 143 and 149 have no literal string in the observed-text table. Values 17 to 148 with a string are the 19 observed-text values.

| value | string (observed-text table) | GEO2/20 shots | message | menu | combat | map-view | other | flag |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 0 | - | 2 | 0 | 0 | 0 | 2 | 0 | - |
| 17 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD. | 1 | 1 | 0 | 0 | 0 | 0 | - |
| 128 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN.  SMALL, UGLY THINGS SCURRY FROM BENEATH YOUR FEET.  IN THE DISTANCE, AN ALARM SOUNDS. | 46 | 1 | 3 | 0 | 42 | 0 | **COMBAT/MENU** |
| 129 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | 38 | 10 | 0 | 18 | 10 | 0 | **COMBAT/MENU** |
| 130 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS.  HE SMILES AND SAYS, 'I SEE OUR OPPONENTS HAVE ARRIVED.' | 8 | 4 | 0 | 0 | 4 | 0 | - |
| 131 | YOU BURST INTO AN ELEGANTLY PANELLED ROOM. A SMALL MAN SITS HUNCHED OVER A TABLE BY THE EAST WALL. HE SETS DOWN HIS PEN AND GAZES STERNLY AT YOU.  'WELL?', HE DEMANDS.  (WHAT DO YOU DO?) | 14 | 7 | 0 | 0 | 7 | 0 | - |
| 132 | THE ROOM IS DIRTY AND HAS A STRONG AND UNPLEASANT ODOR. | 8 | 4 | 0 | 0 | 4 | 0 | - |
| 133 | YOU HAVE ENTERED A VERY UNCLEAN STABLE.  THERE IS EVIDENCE THAT A LARGE AND UNTIDY ANIMAL HAD LIVED HERE. | 4 | 2 | 0 | 0 | 2 | 0 | - |
| 134 | YOU INTERRUPT SOME FEEDING KOBOLDS. | 8 | 0 | 0 | 0 | 8 | 0 | - |
| 135 | YOU WANDER IN THE OLD HEMP MARKET.  MONSTERS SCURRY AT YOUR APPROACH.  YOU OCCASSIONALLY CATCH SNATCHES OF CONVERSATIONS. | 18 | 9 | 0 | 0 | 9 | 0 | - |
| 136 | SEATED AT A TABLE IS A RAGGED OLD WOMAN. SHE GREETS YOU. 'WELCOME. FOR THE PRICE OF A FEW COPPERS, I WILL TELL YOUR FORTUNE.' (WHAT DO YOU DO?) | 1 | 1 | 0 | 0 | 0 | 0 | - |
| 137 | A LARGE ORC RAISES HIS HEAD AND SNARLS, 'HOW DARE YOU BREAK INTO OUR HOME?' | 4 | 2 | 0 | 0 | 2 | 0 | - |
| 138 | SOME HOBGOBLINS ARE ARGUING OVER A PILE OF GOLD.  'THIEVES!' THEY SCREAM WHEN THEY SEE YOU. | 4 | 2 | 0 | 0 | 2 | 0 | - |
| 139 | YOU HAVE ENTERED A SMALL STORAGE ROOM. | 1 | 1 | 0 | 0 | 0 | 0 | - |
| 140 | - | 8 | 8 | 0 | 0 | 0 | 0 | - |
| 141 | GUARDS RUN TO INTERCEPT YOU. | 7 | 3 | 0 | 0 | 4 | 0 | - |
| 142 | YOU INTRUDE ON A GATHERING OF MONSTER LEADERS. | 1 | 1 | 0 | 0 | 0 | 0 | - |
| 143 | - | 11 | 9 | 0 | 0 | 2 | 0 | - |
| 144 | THIS LARGE ROOM IS APPARENTLY EMPTY. | 12 | 6 | 0 | 0 | 6 | 0 | - |
| 146 | YOU HAVE ENTERED THE MYSTERIOUS BUILDING THAT WAS ONCE THE ROPE GUILD.  MOST WHO VENTURE INTO ITS TWISTY HALLS NEVER RETURN. | 36 | 17 | 0 | 0 | 19 | 0 | - |
| 147 | A MAN HURRIES FORWARD. 'I AM SORRY, NOBLE ONES, BUT I HAVE NOTHING TO SELL.' / I AM SORRY, BUT I HAVE NOTHING TO SELL NOW.  COME BACK SOME OTHER TIME.  | 1 | 1 | 0 | 0 | 0 | 0 | - |
| 148 | SOME MONSTERS ARE TOSSING A SACK OF GRAIN. WHEN THE SACK BREAKS THEY WAIL, 'OH, NO! WHAT CAN WE THROW NOW?' ONE LOOKS YOUR WAY. 'I KNOW,' HE SAYS. | 1 | 0 | 0 | 0 | 1 | 0 | - |
| 149 | - | 28 | 0 | 0 | 0 | 28 | 0 | - |

The same classes over all blocks (the 33 plane-2 values the runs visited, including GEO2/9, GEO2/15 and the out-of-sample blocks GEO3, GEO6, GEO7 and GEO8) are in the JSON and the generated Markdown. The flags there are the same two values, 128 and 129, and both flags come from GEO2/20 cells.

## Validation on known shots

Eight shots were read by eye (the operator looked at each image). Four of them are the reference shots the bar masks were cut from, so they test the bar fit; the other four do not.

| shot | label | classifier | reference shot |
| --- | --- | --- | --- |
| `ev-t228p/shots/abnormal-01-after-e3.png` | combat | combat | yes |
| `ev-t228q/shots/abnormal-01-after-e1.png` | combat | combat | no |
| `ev-t228q/shots/abnormal-01.png` | combat | combat | no |
| `ev-reload1/shots/abnormal-01.png` | message | message | yes |
| `ev-t227b/shots/cell004-after.png` | menu | menu | yes |
| `ev-t227b/shots/abnormal-01-after-f1.png` | message | message | no |
| `ev-reload1/shots/cell030-after.png` | message | message | no |
| `ev-reload2/shots/cell001-after.png` | map-view | map-view | yes |

- Correct: 8 of 8. Independent of the bar fit: 4 of 4.
- Confusion (rows: label, columns: class):

| label | message | menu | combat | map-view | other |
| --- | ---: | ---: | ---: | ---: | ---: |
| message | 3 | 0 | 0 | 0 | 0 |
| menu | 0 | 1 | 0 | 0 | 0 |
| combat | 0 | 0 | 3 | 0 | 0 |
| map-view | 0 | 0 | 0 | 1 | 0 |
| other | 0 | 0 | 0 | 0 | 0 |

- Cue agreement over all 356 shots: the grey cue and the MOVE bar agree on 12 battlefield shots. The grey cue alone fires on 6 blank grey screens (no bar). The MOVE bar alone fires on 0. The remaining 338 shots are neither.
- Reference bars:
- AREA: `ev-reload2/shots/cell001-after.png`, normal command bar, empty message pane.
- MOVE: `ev-t228p/shots/abnormal-01-after-e3.png`, combat: grey battlefield, MOVE bar.
- CMD: `ev-t227b/shots/cell004-after.png`, encounter command bar COMBAT WAIT FLEE ADVANCE.
- PRESS: `ev-reload1/shots/abnormal-01.png`, PRESS <ENTER>/<RETURN> TO CONTINUE.

The validation set is small. Combat has three hand-read shots, all of value 129, and menu has one shot, the reference. The numbers show that the cues separate the screens seen so far. They do not measure an error rate on other screens.

## Attribution fix 2026-11-21 (T9.10)

**The problem.** `abnormal-NN.png` and `abnormal-NN-after-LABEL.png` are named by a per-run counter NN that only a successful recovery chain advances. A failed chain writes the same names, and a later failed chain overwrites the files of an earlier one. The first version of this tool gave every unnamed abnormal file the first abnormal record of its run. That is wrong for `ev-t97` (the T9.8 candidate: the files belong to record 3, not record 1) and for `ev-t228q` (the files belong to record 3, not record 1).

**The fix.** `run_shots` now imports the owner determination of `tools/por_abnormal_shot_owner.py` (`build_chains`, `list_abnormal`, `assign_files`; the owner tool is not edited) and gives each file the owner it decides. Its rules, in short: a head file is matched to a chain's start shot by bytes, else by mtime; a key file goes to the latest chain that pressed its key and started before it. A file whose owner is undecidable (tied start times, or no chain claims its number) is **unattributed**: it keeps its class and appears in the JSON under `attribution.unattributed_files` and in the Markdown list, and it is **left out of every per-value count**. A head file of a chain that started on the BEFORE shot takes the approach cell, as the named BEFORE shot does; no head file in these eight runs starts that way, so this does not change any value here.

The JSON keeps every key of v1 (`schema_version` stays 1). The one addition is a top-level `attribution` object: counts of attributed and unattributed abnormal files, counts per run, the owner method of each file, `runs_changed`, `files_changed` (first-abnormal record against owner, with the plane-2 value under each), and `unattributed_files`. Rows have the same keys as before.

**Result on the eight runs (`data/work/por-observed-screen-class-v2/`).** 44 abnormal files; 44 attributed, 0 unattributed. Owner methods: 6 byte-identical head files, 1 head file with shared start bytes (mtime decides), 36 key files by mtime only, 1 key file with a recorded digest match.

| run | abnormal files | owner changed | what changed |
| --- | ---: | ---: | --- |
| ev-reload1 | 7 | 7 | record 27 (plane-2 141) to record 40 (plane-2 143) |
| ev-t228q | 7 | 7 | record 1 to record 3 (both plane-2 129, GEO2/20 (11,0)); the value does not change |
| ev-reload2, ev-geo2-9, ev-oos-ceiling, ev-t228p, ev-t227b | 7, 7, 7, 7, 2 | 0 | none (one chain each; the owner stays the same record) |
| ev-t227 | 0 | 0 | none (no abnormal file) |

**Per-value counts, before and after (8 runs).** The before column is the pre-T910 v1 output (`data/work/por-observed-screen-class/observed-screen-class-pre-T910.json`, now kept under that name). The rows show the four values that matter for the question; the full comparison is under Counts below.

| value | shots (before to after) | message | map-view | GEO2/20 shots | flag |
| ---: | ---: | ---: | ---: | ---: | --- |
| 141 | 22 to 15 | 18 to 11 | 4 to 4 | 14 to 7 | - to - |
| 143 | 4 to 11 | 2 to 9 | 2 to 2 | 4 to 11 | - to - |
| 129 | 44 to 44 | 16 to 16 | 10 to 10 | 38 to 38 | flagged, unchanged (combat 18 to 18) |
| 128 | 77 to 77 | 1 to 1 | 73 to 73 | 46 to 46 | flagged, unchanged (menu 3 to 3) |

- **Counts.** Compared over all 33 values, the per-value class counts of only 141 and 143 change. The flags and the validation are unchanged. Fourteen shot rows change their record index (seven `ev-reload1` rows, which also change value, and seven `ev-t228q` rows, which keep value 129). The 129 flagged-episode list changes too, as described below.
- **129 does not change in value.** The seven abnormal files of `ev-t228q` move from record 1 to record 3, and the MOVE-bar and blank-grey frames among them now belong to record 3. Records 1, 2 and 3 are all at GEO2/20 (11,0), plane-2 129, so the combat count of 129 is still 18. The flagged-episode list for 129 changes only in the record each abnormal file is listed under. The `ev-t228p` record 1 owner is still record 1, so no 129 count moves.
- **128 does not change.** Its one menu record (`ev-t227b` record 4) owns a single chain whose files are unchanged.
- **Values 141 and 143.** Seven `ev-reload1` files (`abnormal-01.png` and six `abnormal-01-after-*.png`) move from record 27 (plane-2 141) to record 40 (plane-2 143). The head file is byte-identical to record 40's start shot. The six key files are owned by record 40 on mtime order alone; they carry no per-key digest. All seven are message screens, so no flag changes.
- **The T9.8 candidate (`ev-t97`) is not in the eight default runs**, so the table above does not contain it. Run with `--runs` plus `ev-t97` into the sidecar `data/work/por-observed-screen-class-v2-with-t97/` (not the main output), its seven abnormal-01 files move from record 1 (plane-2 143) to record 3 (plane-2 140). Their head file is byte-identical to record 3's start shot, which is the T9.8 finding of `tools/por_abnormal_shot_owner.py`. The `ev-t97` key files are mtime-only, as above.

**Not claimed.** The owner of a key file is an mtime inference, not a byte match. The ev-reload1 and ev-t97 changes rest on the owner tool's rules, which were read from the probe code, not replayed in the game. The pre-T910 v1 output is kept beside the stored output as `observed-screen-class-pre-T910.{json,md}` (T9.12); the stored v1 files now equal v2. Nothing here is a game rule. `playable: false`.

## Limits

- Pixel heuristics fitted to a handful of shots. `GREY_CUT`, `MESSAGE_INK_CUT` and the four bar masks are fitted to the shots above, not game constants. The grey share is bimodal on this data (0.0 against 0.86 and up), so the cut is not close to a boundary. The message-ink gap is 0.004 to 0.026 on this data; the cut is in the middle of it.
- Shots are taken 2 s after `up` (or the key). Text may still be printing. The message pane is empty in 42 of the 46 GEO2/20 shots of value 128, including the after-keys shots after Enter. That is "no text drawn 2 s after the key", not "no message": these captures do not show the message text, and this tool cannot say why. So `map-view` is a statement about pixels, not about the game's state.
- The `(WHAT DO YOU DO?)` prompt cannot be read from pixels here, and no run shows it printed in full. The menu class is the encounter command bar only. A value shown as message may still end at that prompt.
- The combat-entry grey screen (six shots, no bar) is counted as combat by the grey cue. It is a grey screen with the combat frame, not a battlefield. Only the twelve MOVE-bar shots show the battlefield.
- The abnormal-episode shots are not named in events.json. Their owner comes from `tools/por_abnormal_shot_owner.py`, and 36 of its 37 key-file owners rest on mtime order alone (the failed chains keep no per-key digest). Only the 7 head files are confirmed by bytes (6 byte matches, and 1 where byte identity is shared and mtime decides).
- Counts are screenshots, not independent observations. The 129 combat result is one cell (11,0) repeated over several records and two runs: one episode, not several.
- The "other" class does not occur on this data.
- Labels are observations of screens. Nothing here establishes a rule of the game, a cause of the abnormal screen, or a conversion. `playable: false`.
