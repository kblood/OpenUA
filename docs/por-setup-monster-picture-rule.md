# SETUP_MONSTER picture rule (T9.5): a pre-registered re-test of the picture-match operand link

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-21. Tool: [`tools/por_setup_monster_picture_rule.py`](../tools/por_setup_monster_picture_rule.py). Test: `tests/test_por_setup_monster_picture_rule.py`. Output (git-ignored): `data/work/por-setup-monster-picture-rule/por_setup_monster_picture_rule.{json,md}`.

## Question and the rule (fixed before the run)

The T9.4 note ([`por-event-picture-match.md`](por-event-picture-match.md)) tested hypothesis Q with a chance baseline that the note itself called as high as the result (5.89 expected equal rows against 7 observed). T9.5 is a re-test with a rule written down first. The rule is copied here unchanged from the tool's docstring. It was written before the first run and is not changed afterwards.

> **Rule R.** For each live-observed event with a SETUP_MONSTER in its 15-instruction pre-window, the FIRST operand of the nearest preceding SETUP_MONSTER equals the PIC block id matched from the screenshots. Unit = event (plane-2 value) with a matched PIC-family block (PIC1/PIC2 identical blocks count as one; HEAD-family matches are out of scope for R). Chance baseline = for each event, the probability that a random block id drawn uniformly from the set of distinct SETUP_MONSTER first-operand values seen anywhere in the ECL2/20 walk equals the matched block (expected equal events = sum). SUPPORTED if at least 6 events are scored, at least 5/6 (>= 83 percent) are equal AND observed equals at least 3x the chance expectation. CONTRADICTED if at least 6 scored and fewer than 50 percent equal. Otherwise INCONCLUSIVE (including fewer than 6 scored events: the count is stated).

Decisions that follow from the wording, also fixed before the run:

- **Matched block.** Taken from the T9.4 JSON (`por_event_picture_match.json`, schema `openua.por-event-picture-match` v1). No image is re-matched. Each row of the JSON is checked against the T9.3 event table (plane-2 value and full text) before use.
- **Unit.** One plane-2 value. It is scored only when every matched frame of it is PIC family and all name one block id. A value whose shots name two PIC block ids is a conflict and is not a unit. HEAD-family matches are out of scope and listed.
- **Live-observed.** The picture-match row has status `ok` (shots were measured).
- **Pre-window.** The 15 instructions before the event string in the linear spec-menus walk of ECL2/20 (GEO2/20), from `tools/por_event_prelude_compare.py` (`BEFORE = 15`), using the same walk as T9.3 and T9.4.
- **First operand.** The decoder token of operand 1: a literal `#n` or a word reference `wNNNN`. A word reference is never equal to a block id.
- **Chance set.** Every distinct first-operand token of the walk's SETUP_MONSTER instructions, literal and word reference alike. K is its size. A literal-only sensitivity value is also reported; it does not change the verdict.
- **Predictions.** Listed only for events with no live shot (status not `ok`). They are predictions for a later live check, not results.

## Inputs

- The retail ECL2.DAX, read only, from the install's POOLRAD folder (`--install`, or `OPENUA_POR_INSTALL`).
- The T9.4 match JSON, read only. Its SHA-256 is recorded in the output.
- Output under `data/` (git-ignored). No timestamps and no absolute paths in the output.

## Run

Command (the install read only; output under `data/`):

    python tools/por_setup_monster_picture_rule.py --install "POOLRAD" --ecl 2 --block 20 --match-json data/work/por-event-picture-match/por_event_picture_match.json --out data/work/por-setup-monster-picture-rule

**Three runs were made, and the first two were wrong because of bugs in the tool, not in the rule.** The rule text was not changed between them. The bugs, all fixed before the run reported here:

1. The first operand was read through the T9.3 token helper, which returns `0x00:#4`, so no literal matched. This gave CONTRADICTED (0 of 7 equal). Fixed by a local operand-token function (`#n`, `wN`).
2. A plane-2 value whose picture status was `not-measured` (events 140 and 143, `status` ok in the match JSON) was classed as no-picture, so 143 lost its prediction. Fixed by reading `picture_status` as well as the row status.
3. The SETUP of a unit was attached only to PIC-class units, so unmeasured events never got their pre-window SETUP. Fixed: every unit carries its nearest SETUP; only PIC units are scored.

The run reported here is the third, with the same rule text as the pre-run section. Unit-level results:

| plane 2 | role | picture class | block (match JSON) | nearest SETUP_MONSTER first operand | distance | scored | equal |
| ---: | --- | --- | ---: | --- | ---: | --- | --- |
| 129 | dark | PIC | 4 | #4 | 2 | yes | yes |
| 137 | dark | PIC | 4 | #4 | 2 | yes | yes |
| 141 | dark | PIC | 4 | #4 | 2 | yes | yes |
| 138 | cyan (T9.1) | PIC | 6 | #6 | 2 | yes | yes |
| 142 | cyan (T9.1) | PIC | 6 | #6 | 1 | yes | yes |
| 134 | unscored (T9.1) | PIC | 0 | #0 | 3 | yes | yes |
| 148 | unscored (T9.1) | PIC | 31 | #31 | 1 | yes | yes |
| 130 | unscored | conflict (two PIC block ids) | - | #2 | 2 | no | - |
| 131, 136, 147 | white, unscored, unscored | HEAD family | - | 24 (131) / none (136, 147) | - | no (out of scope) | - |
| 128, 132, 133, 135, 139, 144, 146, 17 | white or cyan | no picture | - | - | - | no | - |
| 140 | unscored | not measured, no SETUP in window | - | none | - | no | - |
| 143 | unscored | not measured | - | #2 | 2 | no | - |

**Verdict on R: SUPPORTED.** 7 of 7 scored events are equal (100 percent, above the 5/6 bar). The chance expectation is 1.00 (7 events, each with probability 1/7 under the uniform draw over K = 7 walk first-operand values: `#0`, `#2`, `#4`, `#6`, `#24`, `#31`, `w38951`). The observed count of 7 is at least 3 times that. Under the literal-only sensitivity (K = 6, word reference left out) the expectation is 1.17; 7 is still at least 3 times that, so the verdict does not depend on the word reference.

**Read the verdict with its limits.** The seven scored events are not seven independent tests. They hold four distinct blocks: block 4 for the three dark events (129, 137, 141, one setup `(#4,#1,#4)`), block 6 for 138 and 142, and one event each for blocks 0 and 31. The chance model treats the seven rows as independent, which they are not. Block 4 alone carries three of the seven matches. The picture blocks were matched from pixels with no reference to the operand, so the link is not circular, but the number of independent agreements is four.

**Sensitivity, not the verdict.** Event 130 is excluded as a conflict, as the T9.4 note also did. Its shots show block 2 in 13 of 16 frames and block 4 in 2 (from the T9.4 note, not re-matched here), and its SETUP first operand is `#2`. Had it been scored as block 2, the result would be 8 of 8 equal with a chance expectation of about 1.14. The verdict would still be SUPPORTED. That choice was not made in the rule and is noted only.

## Predictions (not results)

Only events with no live shot are predicted. Event 143 (`YOU HAVE ALERTED THE GUARDS.`) has `SETUP_MONSTER(#2,#1,#2)` two instructions before its string. **Prediction: its picture block id is 2.** That is the same block as the goblin picture of event 130 (block 2), so it is a prediction of a repeat, not a new finding. It is not claimed. A live shot of 143 with the picture-match method would test it. Event 140 (`YOU HAVE STUMBLED INTO A TREASURE ROOM.`) has no SETUP_MONSTER in its pre-window (`COMPARE`, `IF_EQ`, `EXIT`), so the rule makes no prediction for it.

## Every SETUP_MONSTER in the ECL2/20 walk (12)

| offset | instruction | op2 | op3 = op1 | next event string within 15 instructions |
| ---: | --- | --- | --- | --- |
| 800 | SETUP_MONSTER(w38951,#2,w28288) | #2 | no | none |
| 1316 | SETUP_MONSTER(#4,#1,#4) | #1 | yes | 129 (dark, distance 2) |
| 1410 | SETUP_MONSTER(#2,#1,#2) | #1 | yes | 130 (conflict, distance 2) |
| 1579 | SETUP_MONSTER(#24,#1,#2) | #1 | no | 131 (HEAD, distance 7) |
| 3023 | SETUP_MONSTER(#0,#1,#0) | #1 | yes | 134 (block 0, distance 3) |
| 4255 | SETUP_MONSTER(#4,#1,#4) | #1 | yes | 137 (dark, distance 2) |
| 4378 | SETUP_MONSTER(#6,#1,#6) | #1 | yes | 138 (cyan, distance 2) |
| 4691 | SETUP_MONSTER(#4,#1,#4) | #1 | yes | 141 (dark, distance 2) |
| 4774 | SETUP_MONSTER(#6,#1,#6) | #1 | yes | 142 (cyan, distance 1) |
| 4877 | SETUP_MONSTER(#2,#1,#2) | #1 | yes | 143 (not measured, distance 2) |
| 5704 | SETUP_MONSTER(#6,#2,#6) | #2 | yes | none |
| 6002 | SETUP_MONSTER(#31,#0,#31) | #0 | yes | 148 (block 31, distance 1) |

The first operand is the one R tests. Two structural facts, independent of the images:

- **Operand 3 equals operand 1 in 10 of 12 SETUP_MONSTER instructions.** The exceptions are `SETUP_MONSTER(w38951,#2,w28288)` (two different word references) and `SETUP_MONSTER(#24,#1,#2)` (operand 3 is `#2`). So the statement "operand 3 equals operand 1 for every SETUP_MONSTER" is **false** on this walk, and this note does not claim it.
- **Operand 2 never equals operand 1 (0 of 12).** It is `#1` in 9 of 12. The other three are `#2` (800 and 5704) and `#0` (6002).

Event 131 (HEAD) sits 7 instructions after the `#24` SETUP. That is the only SETUP whose literal first operand (24) is a number the matched frames do not show, and it is the case T9.4 already recorded as "operand differs".

## Limits

- **Four blocks behind seven events.** Block 4 carries three of the seven matches, and those three share one SETUP. The chance model treats the rows as independent; they are not. The effective number of agreements is four.
- **The null is the walk's own operand set.** The chance draw is uniform over the seven distinct first-operand values of the walk. A null over the install's whole block-id range would be smaller, which makes this baseline the conservative one for a SUPPORTED verdict. It is still a weak null: small numbers are easy to match.
- **Live-observed is only as good as the T9.4 match.** The picture blocks are the T9.4 JSON's, matched at the assumed pane origin (24, 24) with a radius-2 fallback that found nothing relevant. Lagging shots (see the T9.4 note on 130) are not separated by this rule.
- **The pre-window is linear.** The 15 instructions before a string are the code above it in byte order, not the path into it. The walk is the spec-menus framing, which is a census-supported reading, not proven.
- **The link is between a number and a number.** A SETUP_MONSTER first operand equal to a block id is a correlation on one walk. Nothing says the game loads the picture from that operand; the rule's "not established" list keeps that open.
- **The prediction is a prediction.** Event 143 has no live shot here. Block 2 for it is a test for a later live run, not a result, and it is not claimed.
- **No emulator was run and no live state was touched.** The retail ECL2.DAX and the T9.4 JSON were read only.

`playable: false`. Nothing here establishes a rule of the game.
