# Event t97 live check (T9.8): picture 143, the full-screen award, and the award text

> **Supersession (T9.12, 2026-11-21).** Result 2's attribution of the `abnormal-01-*` key-try shots to record 1 (plane-2 143) is **superseded**. Those files belong to **record 3** (cell (0,0), plane-2 **140**), by the owner rule of [`por_abnormal_shot_owner`](por-abnormal-shot-owner.md) (T9.9): the head file and all six key files are byte-identical to `shots/cell003-after.png`. The record-1 wording in Result 2 below, and in the Result 2 bullet that says the files are "attributed by name to the first abnormal record", is the old rule. The tool's comment, column label and prose now state the owner rule (output: `data/work/por-event-t97-check-v2/`). The numbers do not change: the pictures, the frame and the text verdicts are the same, and the owner of the seven files moves from 143 to 140. See [`por-abnormal-consumers-audit.md`](por-abnormal-consumers-audit.md) (C5).

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-21. Tool: [`tools/por_event_t97_check.py`](../tools/por_event_t97_check.py). Test: `tests/test_por_event_t97_check.py` (19 tests: 18 synthetic, one real-data test that reads the install and `data/work/por-text/ev-t97` read only and skips when either is absent). Output (git-ignored): `data/work/por-event-t97-check/por_event_t97_check.{json,md}` (the T9.12 re-run with the owner-rule wording is `data/work/por-event-t97-check-v2/`).

## Question

The live run `ev-t97` (three cells of GEO2.DAX/20, with a reload before each cell, on the original save) tests three things:

1. **Picture.** The T9.5 prediction: event 143 (`YOU HAVE ALERTED THE GUARDS.`, plane-2 143) shows PIC block 2 in its pane.
2. **Screen class.** Cell 3 (plane-2 140) shows a full-screen text award screen with no party panel, no map and no picture. Does the existing classifier name it, and does a proposed `fullscreen-text` class hold on the other full-screen shots in the run folders?
3. **Text.** The gate sees `YOU HAVE STUMBLED INTO A TREASURE ROOM.` in cell 3 but not the award line `THE PARTY HAS FOUND TREASURE! EACH CHARACTER RECEIVES 1173 EXPERIENCE POINTS.`. Why?

## Result 1: picture (prediction confirmed for one picture)

Verdict **confirmed**. Two AFTER shots of plane-2 143 match PIC block 2 at the pane origin (24,24) and no other block. Both matches are 88x88 frame 0, agreement 1.0, identity 1.0, 13 colours. Block 2 is held by two archives (PIC1 toc 3, PIC2 toc 4), so one match names two archive entries of one block.

| record | status | file | plane-2 | origin matches | matched block |
| --- | --- | --- | ---: | ---: | ---: |
| 1 | failed (abnormal-stuck) | `shots/cell001-after.png` | 143 | 2 | 2 |
| 2 | ok | `shots/cell002-after.png` | 143 | 2 | 2 |
| 3 | failed (abnormal-stuck) | `shots/cell003-after.png` | 140 | 0 | - |

The BEFORE shots of 143 match nothing at the origin (0). Cell 3 has plane-2 140, which has no prediction.

**One distinct picture, two full frames.** The two AFTER files show the same picture: the 88x88 pane crop under the match is pixel-identical in both (picture digest `a22361feb58b6fc4`). The full 320x200 frames are not identical; they differ in 1,075 pixels outside the picture. So the two files are one identity, not two independent checks. The pane origin and the block agree, so this supports the T9.5 prediction for one picture in one run. It does not show which archive the game loads.

## Result 2: screen class (the award screen is a message to the classifier; the proposed class passes one frame)

- **Existing classifier.** Cell 3 AFTER is classed `message` (reason `press-prompt`, bar PRESS, message ink 0.0). The PRESS prompt bar on the bottom row is the only cue. I viewed `shots/cell003-after.png`: a full-screen award text inside a red rope border, with the PRESS prompt at the bottom. The screen matches the description.
- **Proposed `fullscreen-text` class on cell 3.** Red top rope 266 pixels in its best row (rows 1-6); divider rows 129-134 peak at 8 red pixels (below 40); interior black share 0.948 (at least 0.80); interior text ink 0.052 (at least 0.01); no picture at the origin. It passes. Cell 1 AFTER (picture and party panel) fails on `party-panel-divider` (259 red pixels in the divider rows).
- **Scan.** 383 unique full frames in 14 run folders (identical frames counted once): reason counts `fullscreen-text` 1, `not-black-ground` 3, `party-panel-divider` 379. There are no false positives outside the labelled set.
- **The passing files are one distinct frame.** The test passes one distinct frame, which occurs in 24 files across three run folders (`ev-t97`, `ev-reload2`, `ev-geo2-9`). Those 24 files are one frame, not 24 validations. Most are the `abnormal-01-*` key-try shots, which `run_shots` attributes to their owner record (the owner rule, not the first abnormal record; see the supersession note at the top).
- **Every positive is on a stuck record.** The three named shots of the frame are `ev-t97` cell 3 (failed, abnormal-stuck), `ev-reload2` cell 5 (failed, abnormal-stuck) and `ev-geo2-9` cell 12 (failed, abnormal-stuck). No positive is on a clean (ok) record. So the test has not been separated from a stuck screen by this data. The class may be a stuck-screen detector.
- **Validation is in-sample.** The four labelled shots (the award frame in three run folders, one party-screen negative) are the shots the thresholds were fitted to, so the 4/4 correct is not a test. The out-of-sample evidence is the 379 party-panel negatives and the 3 not-black negatives.
- **Observation, owner now known (superseding the record-1 reading).** The `abnormal-01-*` key-try shots are the same full frame as cell 3's AFTER shot, and by the owner rule they are record 3's own chain (plane-2 140, failed), not record 1's (plane-2 143). Their bytes are identical to `cell003-after.png`: the head file and all six key-try files (`abnormal-01-after-{f1,e1,f2,e2,f3,e3}.png`). So the award frame was already on the screen when record 3's chain started, and the key tries left it unchanged. This is a byte observation. Whether the award is the game's own event screen, and what sets it, is still not established.

## Result 3: text (why the gate sees STUMBLED and not the award line)

Walked with `tools/por_ecl_menu_walk.py` (spec-menus framing) on ECL2/20; the 29 blocks of all ECL archives were walked for the award fragments.

- **STUMBLED is a decoded ECL string.** `YOU HAVE STUMBLED INTO A TREASURE ROOM.` is the operand of the `PRINTCLEAR` at instruction 416 (offset 4623). The RAM holds it exactly once (case-sensitive 1, offset 113353). The gate's exact match for cell 3 has overlap 39. Cell 3 is failed, so the gate does not count it.
- **The award line 1 is not an ECL string.** `THE PARTY HAS FOUND TREASURE!` is in no decoded candidate string of ECL2/20 (106 candidates) or of any of the 29 ECL blocks walked. The gate matches changed RAM only against decoded strings of the mapped block, so it has no candidate to match. In RAM the line is mixed case (`The party has found Treasure!`, at offset 137716): case-insensitive 1, case-sensitive 0.
- **The number split.** The digits `1173` are not part of any walked string. In RAM `RECEIVES 1173` (case-insensitive 2) is a span on its own, and `EXPERIENCE POINTS.` (case-insensitive 2) is elsewhere. The full award line with the number occurs 0 times, so it is never one contiguous span. The screen wraps the line after `RECEIVES 1173`, so the on-screen split follows the RAM split.
- **Where the number comes from is not established.** The nearest TREASURE opcode is instruction 418 with operands `0x02:w1000, 0x00:#92, #50, #4, #2, #41`. None of these prints as 1173, and the walk does not decode the word operand. The RAM template around the award reads `The party has found Treasure!<15>The duelist receives <18>Each character receives <12>experience points.`. Hypothesis: `<12>` marks where the number is substituted. Not established.
- **Walk coverage.** The ECL2/20 walk stops at a truncated operand at offset 7674 of 7679 (5 bytes unread). The "no award string" claim covers the walked bytes.

## Defects from the previous agent

- **(a) The `STUMBLED` lookup.** The stated defect did not reproduce. With the code as it was, the JSON already read `stumbled_in_ram_case_sensitive = 1`, because the search dict is keyed by the same sentence. Two real problems were there, and both are fixed: the RAM count is now read by its own key through a helper that refuses on a missing key (a missing key is never read as 0), and the second loop of the RAM table was labelled "first offsets (ci)" while listing case-sensitive offsets. Regression tests read `stumbled_in_ram_case_sensitive == 1` through `text_verdict`.
- **(b) Distinct files, not validations.** Fixed. The picture verdict and the screen-class validation now state the distinct count, with the files named. While fixing it I found my first version was wrong too: it counted full frames, and the two picture files are two full frames with one picture. The verdict now counts distinct pictures (pane crops) and full frames separately, and the note says so.

## Limits

- One run (`ev-t97`), three cells. Cells 1 and 3 are failed (abnormal-stuck); cell 2 is ok. The picture for 143 comes from one ok record and one stuck record, and they show one picture.
- The full-screen class has one distinct frame, and every positive sits on a stuck record. Treat `fullscreen-text` as a shape test on one frame, not a validated class.
- The picture rule is the T9.4 rule at the origin only; the radius-2 search is reported, not used.
- The award text's source and the number's computation are not established. The walk does not interpret the TREASURE opcode (0x27).
- A picture match is an identity in one screenshot, not a load path of the game. `playable: false`.

## Not verified

- I did not look at `shots/cell001-after.png` or `cell002-after.png` by eye. The picture result rests on the matcher and the digest, not on a visual check.
- I did not run the emulator, and I did not re-run the live capture. The run is read as recorded.
- The real-data test takes about 67 s (the all-archive walk and the picture matching dominate).
- Whether the full-screen award is the game's own event screen, or a screen reached by the key presses on a stuck record, is not established.

## Reproduce

```
python tools/por_event_t97_check.py --install <POOLRAD folder> --out data/work/por-event-t97-check
OPENUA_POR_INSTALL=<POOLRAD folder> python -m pytest tests/test_por_event_t97_check.py -q
```

The install is read only. The output is under `data/` (git-ignored) and holds copyrighted game text, so keep it local.
