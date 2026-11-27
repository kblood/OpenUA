Status: PRE-REGISTRATION. Records no result. `playable: false`. `tier_c: not-run`.

# Pool of Radiance event-id test: static rule O (pre-registration)

Date: 2026-11-24. Written before any run. No tool was run for this note, no data was read, and no emulator was started. Tool: [`tools/por_event_id_order_test.py`](../tools/por_event_id_order_test.py) (implemented; section 5; result in [`por-event-id-order-test.md`](por-event-id-order-test.md)). Every number below is either copied from a cited note or marked **computed here** (arithmetic on the rule, not on data).

Question, from [`por-conversion-summary.md`](por-conversion-summary.md) section 3 ("the event id to ECL code mapping is unknown") and section 5 item 4 ("one pre-registered event-id test: a static rule on the picture match"). The converter assigns event ids in value order, 0 to 17 ([`por-observed-events.md`](por-observed-events.md), "Not established"). Rule O asks whether that value order is a usable proxy for the order of the ECL code that shows each event. It tests an ordering, not a lookup: no id is assumed to be used by the engine.

## Disclosure, read first

The author of this note read the rule R table in [`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md) before writing rule O. In that table the four distinct blocks already fall in the same order by ECL offset and by lowest plane-2 value. This is not a run, and it is not a result. It does mean the existing in-sample ordering is not blind, so this note does not let it count toward a PASS (section 4). That is why the PASS path needs units that are not in the existing data.

## 1. The rule (fixed here)

**Rule O.** Let `B` be the set of distinct picture block ids scored by rule R (the T9.5 rule, [`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md), section "Unit-level results"). For each block `b` in `B`:

- `pos(b)` = the minimum, over the R-scored events `e` whose matched block is `b`, of the walk offset of the nearest preceding SETUP_MONSTER of `e` (the `offset` column of the R note's table "Every SETUP_MONSTER in the ECL2/20 walk", read from the R JSON output).
- `id(b)` = the minimum plane-2 value among those events.

A pair of blocks `(b, b')` is **concordant** if `pos` and `id` order them the same way, and **discordant** otherwise. `c` = concordant pairs / all pairs. Rule O says the id order follows the ECL order: `c` is high.

Mechanical checks: every input is a field of an existing JSON (the R output and the T9.4 match JSON) or of the new held-out match (section 5). No re-matching of images, no walk of the install, no judgement.

**Unit = picture block id** (the R rule's family plus number; `PIC1` and `PIC2` identical blocks count as one, as in R). Events are not the unit. This is the answer to the independence problem in [`por-evidence-status.md`](por-evidence-status.md) Discrepancy 33: the chance model in section 3 counts blocks.

## 2. The sample

**Scored events (inherited from R, not changed here).** Seven events: 129, 137, 141 (block 4); 138, 142 (block 6); 134 (block 0); 148 (block 31) ([`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md), table "Unit-level results"). That is **4 distinct blocks**. These four are the in-sample units.

**Excluded, with the source:**

| Value(s) | Reason | Source |
| --- | --- | --- |
| 130 | conflict: two PIC block ids (block 2 in 13 shots, block 4 in 2) | R note table; [`por-observed-events.md`](por-observed-events.md) "Observed picture" (event 3) |
| 131, 136, 147 | HEAD family; R is PIC-only | R note table; [`por-observed-events.md`](por-observed-events.md) (131 = HEAD 8, 136 = HEAD 25) |
| 17, 128, 132, 133, 135, 139, 144, 146 | no picture in the match JSON | R note table; [`por-observed-events.md`](por-observed-events.md) (`observed_picture: null`) |
| 140, 143 | picture not measured in the T9.4 JSON | R note table; [`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md) "Predictions" |
| 147 | string conflict, not converted | [`por-observed-events.md`](por-observed-events.md) "Loss report" |
| 149 | generic prompt only, no specific string | [`por-observed-text-table.md`](por-observed-text-table.md) (via [`por-event-conversion-options.md`](por-event-conversion-options.md) section 3.1) |

**Value 143 is not a unit.** Its block-2 picture is a prediction (R note) and a visual check in `ev-t97` ([`por-evidence-status.md`](por-evidence-status.md) row 64). The T9.4 match JSON does not score it, and rule O uses only that JSON. If a match for 143 is later written to the JSON under the same method, it becomes a unit; until then it is not, and the note does not count the visual check.

**Thin units (kept, flagged).** Value 148 (block 31) has one shot; 142 (block 6) has one shot ([`por-observed-events.md`](por-observed-events.md), "Observed picture"). Value 134 (block 0) comes from an abnormal record ([`por-evidence-status.md`](por-evidence-status.md) row 47; row 66 on the abnormal-file owner fix). These stay in, as R keeps them, so the two rules are comparable. The in-sample set therefore has no held-out content.

**Held-out units.** A block is **held-out** if its id is not in `{0, 2, 4, 6, 31}`, that is, not one of the blocks already named in the R note or the 130 and 143 entries. A held-out unit needs a new live picture match under the T9.4 method, on a block the notes have not used. **None exists in the current data**, so the held-out count `h` is 0 now.

**Counts.** In-sample: 7 events, **4 independent units** (blocks). Held-out: `h = 0`. Total scored blocks `n = 4`.

## 3. Chance model

The R note's chance model draws one block per event uniformly from the walk's seven first-operand values, and treats the seven events as independent ([`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md), "Unit-level results"; [`por-evidence-status.md`](por-evidence-status.md) Discrepancy 33). That model is not used here, because the events share blocks.

**Null H0 for rule O:** the id order of the blocks is a uniform random permutation relative to their ECL order. Under H0 every ordering of the `h` (or `n`) blocks is equally likely. The exact p-value is the share of orderings with a concordance at least as high as the observed one, found by enumerating all `k!` orderings (`k` = number of blocks in the test). **computed here:**

- **n = 4 (the in-sample set, all blocks).** There are 4! = 24 orderings. Only 1 ordering is perfectly concordant (6 of 6 pairs). So p = 1/24 = 0.042 for a perfect ordering. Expected concordant pairs under H0 = 3 of 6.
- **h = 5 (the threshold size, section 4).** There are 5! = 120 orderings. Perfect concordance: 1/120 = 0.0083. At least 9 of 10 pairs concordant: 1 perfect ordering plus the 4 orderings with one adjacent swap, so 5/120 = 0.042. Expected concordant pairs = 5 of 10.
- **What the event-level model would have said (computed here, for contrast).** Treating the seven events as independent draws would give a perfect ordering a chance of 1/7! = 1/5040 = 0.0002. That is about 210 times smaller than the block-level 1/24, and it overstates the evidence, because the events are not independent. This is the same error as Discrepancy 33, applied to ordering.

**Why exact enumeration, not a normal approximation.** With 4 or 5 blocks the number of orderings is small, so the exact p is cheap and avoids an approximation that would be wrong at this size.

**Assumption (not traced to a note):** the scripts are authored in order, so ids and ECL offsets may correlate for reasons unrelated to any id-to-code mapping. Rule O's null does not model that. A PASS would therefore be weak evidence even held-out, and it is not a mechanism. This is the main reason a PASS cannot be a mechanism.

## 4. Thresholds (fixed now)

Let `h` = number of held-out blocks in the test, `c_h` = concordance over the held-out blocks, `p_h` = exact permutation p over those `h` blocks (section 3). The in-sample `c` and `p` over the `n` blocks are reported as descriptive values only. **They are not an input to any verdict.**

- **PASS:** `h >= 5` AND `c_h >= 0.9` AND `p_h <= 0.05`. The held-out ordering must be at least 9 of 10 pairs concordant for h = 5 (p = 0.042), and a perfect one gives 0.0083. This is set so that the verdict cannot rest on the in-sample four.
- **FAIL:** `h >= 5` AND `c_h < 0.5` (concordant pairs fewer than discordant pairs on the held-out blocks).
- **INCONCLUSIVE:** everything else. This includes `h < 5` (which is the **current** state, `h = 0`), and `0.5 <= c_h < 0.9`, and `p_h > 0.05`.

**Verdict on the current data, fixed now: INCONCLUSIVE**, whatever the in-sample `c` is. The in-sample ordering is reported and is not a PASS. A PASS requires a new live match of at least five held-out blocks. That is a Tier C step the user would need to approve, because it needs a DOSBox-X run with new shots.

**What each verdict would change in the converter.**

- **PASS** (held-out, n >= 5): supports the hypothesis that value order follows ECL order. It would allow, as an option and not a requirement, writing the ENCR slots in ECL order. It would **not** change any byte of the current 18-event design, the text, the cell hooks, the loss report, `observed_picture`, `playable`, or `tier_c`. It does not show that the engine uses an id.
- **FAIL** (held-out, n >= 5): value order is not a proxy for ECL order. The converter keeps value order, which is its current behaviour, and no claim is made about it.
- **INCONCLUSIVE** (including the current data): no change to the converter. The 18-event design stays as built in [`por-observed-events.md`](por-observed-events.md).

**What no verdict changes.** None of the three verdicts changes: the conversion of plane-2 values to text (E1, [`por-event-conversion-options.md`](por-event-conversion-options.md)); the rule R or Q verdicts; the entry-table verdict ([`por-ecl-entry-table.md`](por-ecl-entry-table.md)); or the literal-compare verdict ([`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md)).

**A PASS remains a hypothesis until a Tier C run.** Even a held-out PASS shows only that two orderings agree on new blocks. It does not show that the engine reads the id, that the ECL code is the path the cell takes, or that a converted event fires in OpenUA (N1, N8 in [`por-observed-events.md`](por-observed-events.md)).

## 5. The tool (implemented: [`tools/por_event_id_order_test.py`](../tools/por_event_id_order_test.py))

**Name:** `tools/por_event_id_order_test.py`. **Test file:** `tests/test_por_event_id_order_test.py` (synthetic data only, as the R test does).

**Inputs** (read only):

- `--setup-rule-json`: the R output `por_setup_monster_picture_rule.json` (per unit: plane-2 value, matched block, nearest SETUP offset). Field names are **an assumption**; the tool must check them and refuse on a mismatch.
- `--match-json`: the T9.4 match `por_event_picture_match.json`, used only to confirm the unit list (SHA-256 recorded).
- `--held-out-json` (optional): a new picture-match JSON for held-out blocks, written under the T9.4 method. Absent means `h = 0`.

**Outputs** (under `data/`, git-ignored, no timestamps or absolute paths): `por_event_id_order.json` and `por_event_id_order.md`, holding the units with `pos` and `id`, the in-sample and held-out `c`, `p`, `h`, the verdict under section 4, and the excluded list with its reasons.

**Checks in the tool:** `h` counts only blocks not in `{0, 2, 4, 6, 31}`; the verdict is INCONCLUSIVE when `h < 5`; the exact `p` by enumeration; the R JSON's SHA-256 is recorded; refusal on a schema or field mismatch.

## Doubts and places I was unsure

1. **Block 4 and "one setup".** The R note says block 4 carries three matches from "one setup `(#4,#1,#4)`". Its own table lists three SETUP_MONSTER instructions at offsets 1316, 4255 and 4691, all `(#4,#1,#4)`, and [`por-evidence-status.md`](por-evidence-status.md) row 60 gives three separate sites. I read the table, not the walk, so I used the table's three offsets and took the minimum (1316) for `pos`. This is the R note's wording against its own table, and it is not resolved here.
2. **Disclosure above.** The four in-sample blocks fall in one order when read from the R table. A PASS cannot rest on them; the rule is written so it cannot.
3. **Block-level `pos` is a choice.** Taking the minimum offset and the minimum value per block discards the other events of block 4 (129, 137, 141). An event-level version would be more informative but is not independent, so it is not the verdict. It is not in the plan.
4. **The held-out definition** depends on the blocks named in this note. A later note that adds another named block would change the held-out set. The rule text fixes the set now.
5. **Value 134's record.** Its block-0 picture comes from a record that also shows a conversation prompt (row 47, an abnormal record). I did not check whether its shots are clean.
6. **The R JSON field names** are not checked in any file I read. The tool must confirm them before use.
7. **Event ids as the converter assigns them** are value order by construction ([`por-observed-events.md`](por-observed-events.md)). If another id scheme were later used, rule O would have to be restated and written up again.

## Not claimed

- No event-id mapping, no lookup from plane-2 value to ECL code, no opcode semantics.
- No claim that the engine reads an id, a SETUP operand, or a picture block from the archive.
- No result: this is a pre-registration. The current verdict is INCONCLUSIVE by the rule in section 4.
- `playable: false`, `tier_c: not-run`.

## Sources

[`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md) (rule R, units, SETUP table); [`por-event-picture-match.md`](por-event-picture-match.md) (T9.4 match, rule Q); [`por-observed-events.md`](por-observed-events.md) (event ids in value order, picture flags, loss report, N1); [`por-event-conversion-options.md`](por-event-conversion-options.md) (plane-2 to text, section 3.1); [`por-observed-text-table.md`](por-observed-text-table.md); [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md); [`por-ecl-entry-table.md`](por-ecl-entry-table.md); [`por-evidence-status.md`](por-evidence-status.md) (rows 47, 60, 62, 64, 66; Discrepancy 33); [`por-conversion-summary.md`](por-conversion-summary.md) (sections 3 and 5).
