Status: PRE-REGISTERED TEST RUN. Verdict INCONCLUSIVE. `playable: false`. `tier_c: not-run`. Label: hypothesis.

# Pool of Radiance event-id order test (rule O): result

Date: 2026-11-25. Pre-registration: [`por-event-id-prereg.md`](por-event-id-prereg.md) (written 2026-11-24, before any run). Tool: [`tools/por_event_id_order_test.py`](../tools/por_event_id_order_test.py). Test: `tests/test_por_event_id_order_test.py`. Output (git-ignored): `data/work/por-event-id-order/por_event_id_order.{json,md}`.

## Verdict

**INCONCLUSIVE**, by the section 4 rule: the held-out count is h = 0, and the rule needs at least 5 held-out blocks before a PASS or FAIL can be read. This is the verdict the pre-registration fixed for the current data, and the run gives it. The rule, its thresholds and the sample were not changed after seeing the numbers.

The in-sample ordering is reported below as a description. It is not an input to the verdict.

## Inputs (read only)

| input | file | SHA-256 |
| --- | --- | --- |
| R output | `por_setup_monster_picture_rule.json` (schema `openua.por-setup-monster-picture-rule` v1) | `8897f26b1a536019e87440fbddee06c4afc91dccf2be42c05b69416c77fdecea` |
| T9.4 match | `por_event_picture_match.json` (schema `openua.por-event-picture-match` v1) | `3fcfcbb48c9fcd85c2a72d3b60e68dbfc29f03ebade585590a21d5663809a21b` |
| held-out match | none (`--held-out-json` absent, so h = 0) | - |

Run: `python -I tools/por_event_id_order_test.py --setup-rule-json data/work/por-setup-monster-picture-rule/por_setup_monster_picture_rule.json --match-json data/work/por-event-picture-match/por_event_picture_match.json --out data/work/por-event-id-order`

The retail install was not read, and no emulator was started. The R output's recorded match SHA-256 was checked against the match JSON, and each R-scored unit was checked against its match rows (block and nearest SETUP offset).

## In-sample (descriptive only)

| block | pos (min SETUP offset) | id (min plane-2 value) | plane-2 values |
| ---: | ---: | ---: | --- |
| 0 | 3023 | 134 | 134 |
| 4 | 1316 | 129 | 129, 137, 141 |
| 6 | 4378 | 138 | 138, 142 |
| 31 | 6002 | 148 | 148 |

Pairs 6; concordant 6; discordant 0; c = 1.000; exact p = 1/24 = 0.0417 (computed by enumerating 4! orderings).

These are the blocks the disclosure in the pre-registration already flagged. The R table already has them in this order, so the in-sample c cannot count toward a PASS.

## Held-out

None. h = 0. No held-out match exists in the data: every PIC-family block in the match JSON is one of {0, 2, 4, 6, 31}. The HEAD-family matches (blocks 8, 25 and 5 on 131, 136 and 147) are out of scope for R and are not held-out units.

## Decision table applied

- PASS needs h >= 5, c_h >= 0.9 and p_h <= 0.05. Not met (h = 0).
- FAIL needs h >= 5 and c_h < 0.5. Not met (h = 0).
- Otherwise INCONCLUSIVE. Applies.

## What the verdict changes

Nothing. The pre-registration (section 4) says INCONCLUSIVE leaves the converter unchanged: the 18-event design in [`por-observed-events.md`](por-observed-events.md) stays as built. The conversion of plane-2 values to text, the rule R and Q verdicts, the entry-table verdict and the literal-compare verdict are all unaffected.

## Interpretations and checks the tool adds

These are choices the pre-registration left open. They are recorded here so that a later reader can see them.

1. **pos and id for a block** follow section 1 exactly: pos is the minimum R-scored SETUP offset over the block's events, and id is the minimum plane-2 value.
2. **Held-out row format.** The pre-registration did not fix the held-out JSON fields. The tool reads the T9.4 match schema. A held-out row is a unit only when it is PIC-family, its block is not in {0, 2, 4, 6, 31}, and its nearest preceding instruction is a SETUP_MONSTER within 15 instructions. That SETUP's offset is pos. Rows failing this are listed with their reason in the output, and not used. A held-out block whose nearest instruction is a PICTURE has no pos under rule O.
3. **Ties.** A pair with equal pos is counted as discordant ("discordant otherwise", literal reading). Exact p is undefined when two blocks share a pos, and a PASS then cannot be reached.
4. **Exact p** is the share of all k! orderings with at least as many concordant pairs as observed, under the uniform-id-rank null.
5. **Input checks** (not in the pre-registration, but it asked for refusal on mismatch): the R schema and version, the required unit fields, the recorded match SHA, and the unit-by-unit cross-check against the match JSON.

## Not claimed

- No event-id mapping, no lookup from plane-2 value to ECL code, no opcode semantics.
- No claim that the engine reads an id, a SETUP operand or a picture block.
- No held-out result. The test has not been run on any new picture match.
- `playable: false`, `tier_c: not-run`.

## Not established

- That value order is unrelated to authoring order (the null does not model it). Even a held-out PASS would show two orderings agreeing on new blocks, not a mechanism.
- That the nearest preceding SETUP_MONSTER is the instruction the game uses for the picture.

To reach a PASS or FAIL, a Tier C live match of at least five new held-out blocks is needed. That step needs the user's approval because it requires a DOSBox-X run with new shots.
