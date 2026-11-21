# Pool of Radiance ECL head prediction (T3.12)

Status: HYPOTHESIS, static. `playable: false`, `accepted: false`, `runtime_verified: false`.
Tool: `tools/por_ecl_head_predict.py` (test: `tests/test_por_ecl_head_predict.py`; 27 synthetic tests pass, 28 with the
retail check when `OPENUA_POR_INSTALL` names the POOLRAD folder). Output (git-ignored):
`data/work/por-ecl-head-predict/por_ecl_head_predict.{json,md}`. Date: 2026-11-21.

**Verdict: inconclusive, overall and per value.** The straight-line evaluator cannot decide any of the 12 plane-2 values' path.
Every one of the 96 primary runs (12 values x 8 assumption sets) stops undetermined at the IF_GE at offset `0x001C`, because
that IF branches on the flags of the first COMPARE (at `0x0016`), which reads memory word `0x4A34`, a word the model does not hold. So the head neither confirms nor contradicts the live
result (all 12 values show the plaza prompt at the first `up`). The prediction is written so that it can fail, but this
model cannot yet test it.

---

## Question and prediction

The live run (`data/work/por-text/ev-geo1-18`, cited in [`por-event-var-finder.md`](por-event-var-finder.md)) showed the same plaza
prompt at the first `up` in every one of 30 cells. Those cells held 12 plane-2 values, with counts that the tool re-reads from the events
file and matches exactly: 1 (3 cells), 3 (1), 5 (1), 11 (4), 128 (2), 130 (1), 132 (1), 134 (1), 135 (4), 136 (4), 137 (4), 138 (4).

The head of ECL1.DAX/18 compares word `0xC04F` (the candidate for the cell's plane-2 byte, [`por-ecl-var-refs.md`](por-ecl-var-refs.md))
against 132 at `0x002D` and 138 at `0x003A`, and the plaza menu is at `0x0138`. The **prediction (HP-HEAD)**: if the plane-2 byte is the word
the head compares, the head's first inline string for each value is the plaza prompt.

It is falsified by a determined path that reaches a different string for some value. It is supported by a determined path that reaches the plaza
prompt for all 12 values under some assumption set. Neither happens here.

---

## Listing: head offsets 0x0016..0x013F (spec-menus walk)

Operands are `class value`. The `0x0138` row is the plaza VERTICAL_MENU; its three item strings follow it. Notes come from the tool.

| offset | opcode | mnemonic | len | operands | notes |
| ---: | --- | --- | ---: | --- | --- |
| 0x0016 | 0x03 | COMPARE | 6 | memory-ref-3byte 0x4A34; literal 64 | literal 64 |
| 0x001C | 0x1B | IF_GE | 1 | - | flags from COMPARE 0x0016 (no 0xC04F) |
| 0x001D | 0x02 | GOSUB | 4 | memory-ref-3byte 0x9953 | target offset 0x0055; in head |
| 0x0021 | 0x09 | SAVE | 6 | literal 2; memory-ref-3byte 0x6DD2 | - |
| 0x0027 | 0x09 | SAVE | 6 | literal 16; memory-ref-3byte 0x6DD3 | - |
| 0x002D | 0x03 | COMPARE | 6 | memory-ref-3byte 0xC04F; literal 132 | **reads word 0xC04F** at operand 0 |
| 0x0033 | 0x16 | IF_EQ | 1 | - | flags from COMPARE 0x002D, which reads 0xC04F |
| 0x0034 | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x6DD2 | - |
| 0x003A | 0x03 | COMPARE | 6 | memory-ref-3byte 0xC04F; literal 138 | **reads word 0xC04F** at operand 0 |
| 0x0040 | 0x16 | IF_EQ | 1 | - | flags from COMPARE 0x003A, which reads 0xC04F |
| 0x0041 | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x6DD2 | - |
| 0x0047 | 0x03 | COMPARE | 6 | memory-ref-3byte 0x4AE7; literal 253 | literal 253 |
| 0x004D | 0x19 | IF_GT | 1 | - | flags from COMPARE 0x0047 (no 0xC04F) |
| 0x004E | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x6DD2 | - |
| 0x0054 | 0x00 | EXIT | 1 | - | - |
| 0x0055 | 0x09 | SAVE | 6 | literal 1; memory-ref-3byte 0x6DD2 | - |
| 0x005B | 0x09 | SAVE | 6 | literal 99; memory-ref-3byte 0x6DD3 | - |
| 0x0061 | 0x13 | RETURN | 1 | - | - |
| 0x0062 | 0x02 | GOSUB | 4 | memory-ref-3byte 0x9F86 | target offset 0x0688; outside head |
| 0x0066 | 0x0C | SETUP_MONSTER | 9 | memory-ref-3byte 0x4A02; literal 2; memory-ref-3byte 0x4A02 | - |
| 0x006F | 0x01 | GOTO | 4 | memory-ref-3byte 0x9DE2 | target offset 0x04E4; outside head |
| 0x0073 | 0x21 | LOAD_FILES | 7 | literal 18; literal 2; literal 255 | - |
| 0x007A | 0x37 | LOAD_PIECES | 7 | literal 1; literal 3; literal 5 | - |
| 0x0081 | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x49FB | - |
| 0x0087 | 0x03 | COMPARE | 6 | memory-ref-3byte 0x49F2; literal 18 | literal 18 |
| 0x008D | 0x16 | IF_EQ | 1 | - | flags from COMPARE 0x0087 (no 0xC04F) |
| 0x008E | 0x00 | EXIT | 1 | - | - |
| 0x008F | 0x03 | COMPARE | 6 | memory-ref-3byte 0x4AB0; literal 1 | literal 1 |
| 0x0095 | 0x17 | IF_NE | 1 | - | flags from COMPARE 0x008F (no 0xC04F) |
| 0x0096 | 0x01 | GOTO | 4 | memory-ref-3byte 0x99A5 | target offset 0x00A7; in head |
| 0x009A | 0x09 | SAVE | 6 | literal 64; memory-ref-3byte 0x4A34 | names word 0x4A34 (see below) |
| 0x00A0 | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x4A35 | - |
| 0x00A6 | 0x00 | EXIT | 1 | - | - |
| 0x00A7 | 0x03 | COMPARE | 6 | memory-ref-3byte 0x4AE7; literal 254 | literal 254 |
| 0x00AD | 0x18 | IF_LT | 1 | - | flags from COMPARE 0x00A7 (no 0xC04F) |
| 0x00AE | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x4A34 | names word 0x4A34 |
| 0x00B4 | 0x09 | SAVE | 6 | literal 255; memory-ref-3byte 0x4A35 | - |
| 0x00BA | 0x00 | EXIT | 1 | - | - |
| 0x00BB | 0x03 | COMPARE | 6 | memory-ref-3byte 0x6DD5; literal 0 | literal 0 |
| 0x00C1 | 0x16 | IF_EQ | 1 | - | flags from COMPARE 0x00BB (no 0xC04F) |
| 0x00C2 | 0x01 | GOTO | 4 | memory-ref-3byte 0x9A1A | target offset 0x011C; in head |
| 0x00C6 | 0x2D | CALL | 4 | memory-ref-3byte 0xC01E | - |
| 0x00CA | 0x09 | SAVE | 6 | literal 255; memory-ref-3byte 0x6DC9 | - |
| 0x00D0 | 0x09 | SAVE | 6 | literal 0; memory-ref-3byte 0x49FB | - |
| 0x00D6 | 0x25 | ON_GOTO | 18 | memory-ref-3byte 0xC04D; literal 4 (4 entries) | selector 0xC04D (the facing byte, not 0xC04F) |
| 0x00E8 | 0x09 | SAVE | 6 | literal 2; memory-ref-3byte 0x6E12 | - |
| 0x00EE | 0x20 | NEWECL | 3 | literal 9 | - |
| 0x00F1 | 0x00 | EXIT | 1 | - | - |
| 0x00F2 | 0x09 | SAVE | 6 | literal 8; memory-ref-3byte 0x6E12 | - |
| 0x00F8 | 0x20 | NEWECL | 3 | literal 29 | - |
| 0x00FB | 0x00 | EXIT | 1 | - | - |
| 0x00FC | 0x09 | SAVE | 6 | literal 4; memory-ref-3byte 0x6E12 | - |
| 0x0102 | 0x20 | NEWECL | 3 | literal 2 | - |
| 0x0105 | 0x00 | EXIT | 1 | - | - |
| 0x0106 | 0x09 | SAVE | 6 | literal 11; memory-ref-3byte 0x49C3 | - |
| 0x010C | 0x09 | SAVE | 6 | literal 28; memory-ref-3byte 0x49C4 | - |
| 0x0112 | 0x09 | SAVE | 6 | literal 7; memory-ref-3byte 0x6E12 | - |
| 0x0118 | 0x20 | NEWECL | 3 | literal 26 | - |
| 0x011B | 0x00 | EXIT | 1 | - | - |
| 0x011C | 0x03 | COMPARE | 6 | memory-ref-3byte 0x49C9; literal 14 | literal 14 |
| 0x0122 | 0x18 | IF_LT | 1 | - | flags from COMPARE 0x011C (no 0xC04F) |
| 0x0123 | 0x09 | SAVE | 6 | literal 11; memory-ref-3byte 0x49FD | - |
| 0x0129 | 0x1B | IF_GE | 1 | - | flags from COMPARE 0x011C (no 0xC04F) |
| 0x012A | 0x09 | SAVE | 6 | literal 8; memory-ref-3byte 0x49FD | - |
| 0x0130 | 0x03 | COMPARE | 6 | memory-ref-3byte 0x4A35; literal 0 | literal 0 |
| 0x0136 | 0x17 | IF_NE | 1 | - | flags from COMPARE 0x0130 (no 0xC04F) |
| 0x0137 | 0x00 | EXIT | 1 | - | - |
| 0x0138 | 0x15 | VERTICAL_MENU | 118 | memory-ref-3byte 0x6E79; string (48); literal 3 | count items: string 17, 21, 18 (plaza prompt is operand 1) |

Operand direction (destination or source) is not established for COMPARE, SAVE or ON_GOTO. The notes name the operands by
position only, and "left" and "right" for COMPARE are assumptions (see the assumption sets).

### What the listing shows without any evaluation

- **Word 0xC04F is compared only twice in the head**, at `0x002D` (132) and `0x003A` (138), each followed by an IF_EQ. Nothing else in the head
  names 0xC04F, except the ON_GOTO selector at `0x00D6`, which reads the neighbour 0xC04D (the facing byte).
- **The first compare reads 0x4A34, not 0xC04F.** `0x0016` COMPARE reads 0x4A34 against 64, and the IF_GE at `0x001C` branches on it. A SAVE at
  `0x009A` names the same word with the same literal 64, and another at `0x00AE` pairs literal 0 with it. Which operand of SAVE is the
  destination is not verified. So the word that gates the head's first branch is also written inside the head, at offsets the evaluator never reaches from 22.
- **The plaza menu has no decoded branch edge.** Under base `0x98FE` no GOTO, GOSUB, ON_GOTO or ON_GOSUB in the walk targets `0x0138`, and no
  header slot points to it. The slots map to offsets `0x00BB`, `0x01B9`, `0x0016` (slot 2, the entry this check starts from), `0x0062`, `0x0073`.
  The menu follows an EXIT at `0x0137`, and that EXIT follows an IF_NE at `0x0136`. The IF_NE's flags come from COMPARE `0x0130`, which reads
  word **0x4A35**, not 0xC04F. So on the linear reading, the last gate before the plaza menu does not read the plane-2 word.
- **The AND with 0x7F that reads 0xC04F is at 0x01B9**, after this listing's range (documented in
  [`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md)). It is not part of the head and is not used here.

---

## Evaluator and assumption sets

The evaluator is deliberately small. Anything outside its rules stops the path as **undetermined**, with a named reason.

- Start: block offset 22, the entry of header slot 2 (vaddr `0x9914` under base `0x98FE`). Labelled conditional start: offset 45, which
  **assumes** the path reaches the first 0xC04F compare.
- Known memory: word 0xC04F only, holding the plane-2 value. Every other memory word is unknown. Literal operands are known.
- COMPARE (opcode 0x03 only; COMPARE_AND is not modelled): flags = sign(left - right) when both operands are known, unknown otherwise.
- IF_EQ..IF_GE read the flags of the last COMPARE. Unknown flags stop the path. Known flags decide whether the next instruction runs or is skipped,
  by the polarity set.
- GOTO: followed under base `0x98FE` when the target is an instruction start before `0x0140`; otherwise a stop.
- SAVE: no effect on known words, but a SAVE that names word 0xC04F stops the path (direction unverified).
- EXIT and RETURN (subroutine end; the caller is not modelled), GOSUB (effects not modelled), any other opcode, a loop, or a walk end: a stop.
- The first instruction with an inline string operand ends the path. The string is the plaza prompt when its candidate text equals it.

Assumption sets. Each is run separately: 2 word rules x 2 polarities x 2 COMPARE orders = 8 per start.

| Set part | Values | Meaning |
| --- | --- | --- |
| word 0xC04F holds | `raw`: the plane-2 byte; `mask7`: the plane-2 byte & 0x7F | `mask7` has no head evidence: the AND with 0x7F is at 0x01B9, after the head, and no head instruction writes 0xC04F |
| IF polarity | `exec-on-true`: a true IF runs the next instruction, a false one skips it; `skip-on-true`: the inverse | the task's suggested convention is `exec-on-true`; both are run |
| COMPARE order | `mem-left`: operand 0 is the left side; `lit-left`: the reverse | only LT and GT depend on it; the head's IFs after the 0xC04F compares are IF_EQ, so the two orders give identical results |

Verdict rule (fixed in the tool before the run). Per (value, set): `consistent` if the first string is the plaza prompt, `contradicted` if it is
another string, `inconclusive` if the path stops undetermined. Per value over the primary sets: consistent only if every set is consistent, contradicted
only if every set is contradicted, otherwise inconclusive. Overall (primary start): consistent if some set has all 12 values consistent and none has a
contradicted value; contradicted if no set reaches all 12 and every set has a contradicted value; otherwise inconclusive. The conditional start is
reported separately and does not change the overall verdict.

---

## Table: 12 values x assumption sets (primary start, offset 22)

Each cell is the evaluator's result for that value under that set. "undet @0x001C" means the path stopped undetermined at the IF_GE at 0x001C,
because its flags come from the COMPARE at 0x0016, which reads word 0x4A34.

| value | raw / exec-on-true / mem-left | raw / exec-on-true / lit-left | raw / skip-on-true / mem-left | raw / skip-on-true / lit-left | mask7 / exec-on-true / mem-left | mask7 / exec-on-true / lit-left | mask7 / skip-on-true / mem-left | mask7 / skip-on-true / lit-left |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 3 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 5 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 11 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 128 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 130 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 132 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 134 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 135 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 136 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 137 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |
| 138 | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C | undet @0x001C |

All 96 cells are the same undetermined stop. No value's path past offset `0x001C` is determined, so no set can reproduce or contradict the live result.

---

## Conditional start (offset 45, ASSUMED reached)

Not part of the overall verdict. Starting at `0x002D` (the first 0xC04F compare) with the plane-2 value in the word, the evaluator
does determine the branch at each 0xC04F compare. It then stops at `0x0047` or `0x004D`, where the COMPARE reads 0x4AE7 (unknown).
Values are grouped by their path (the stop is undetermined in every group):

| set | path | values |
| --- | --- | --- |
| raw, exec-on-true (mem-left and lit-left) | 0x002D 0x0033 0x003A 0x0040 0x0047 0x004D | 1, 3, 5, 11, 128, 130, 134, 135, 136, 137 |
| raw, exec-on-true | 0x002D 0x0033 0x0034 0x003A 0x0040 0x0047 0x004D | 132 |
| raw, exec-on-true | 0x002D 0x0033 0x003A 0x0040 0x0041 0x0047 0x004D | 138 |
| raw, skip-on-true (mem-left and lit-left) | 0x002D 0x0033 0x0034 0x003A 0x0040 0x0041 0x0047 0x004D | 1, 3, 5, 11, 128, 130, 134, 135, 136, 137 |
| raw, skip-on-true, mem-left | 0x002D 0x0033 0x003A 0x0040 0x0041 0x0047 0x004D | 132 |
| raw, skip-on-true, mem-left | 0x002D 0x0033 0x0034 0x003A 0x0040 0x0047 0x004D | 138 |
| mask7 (all four sets) | one path per polarity; the 132 and 138 compares never match | all 12 |

What this adds, without going past the evaluator: under the raw word, the plane-2 value changes the head's path only at IF_EQ `0x0033` and
IF_EQ `0x0040`, and only for 132 and 138. The SAVEs they guard write 0x6DD2 (and 0 at both), a word no head compare reads. The paths then
converge, and the next decision reads 0x4AE7. So within the head, the 10 other values are indistinguishable from one another, and 132 and 138 differ
only by a SAVE to 0x6DD2.

---

## Hypothesis labels

| Label | Meaning here |
| --- | --- |
| HP-HEAD | For each live value, the head's first inline string is the plaza prompt. HYPOTHESIS; tested by the evaluator; **inconclusive**, not promoted. |
| H-REF (carried from [`por-ecl-var-refs.md`](por-ecl-var-refs.md)) | 0xC04F is a compare operand in the head. A reference, not an identification of the event variable. |
| H-PLAZA-GATE (new, listing fact) | The plaza menu's immediate predecessor compares word 0x4A35, not 0xC04F, on the linear reading. Not promoted; the path to that compare is not determined. |

---

## Limits

- The evaluator stops at the first decision that reads an unknown word, which is the COMPARE at `0x0016`. So the primary start is
  undetermined for every value and every set. A verdict of `consistent` or `contradicted` is not reachable without knowing that word.
- A stop is "undetermined", never "not plaza". Only a determined path that reaches a different string is a contradiction.
- The `mask7` set is an assumption with no head evidence (see the table above).
- Operand direction is not verified for COMPARE, SAVE or ON_GOTO. Only the COMPARE order is enumerated; SAVE is treated as "no effect on known words".
- GOTO targets resolve under base `0x98FE`, which is conditional ([`por-ecl-entry-origin-probe.md`](por-ecl-entry-origin-probe.md)).
- The live counts are read from `events.json` (30 records, counts match). The plaza text itself is the live note's claim, as summarised in the gate.
- Cell ev-geo1-18#10 (plane2=136) has record status `failed` (`undecodable-after`). Its gate exact strings still include the plaza prompt, so it is
  counted as live-plaza here, with this caveat.

## Next steps

1. Find the value of word 0x4A34 at the first `up` (a live capture of that word, if its address is established). With that value the primary start
   becomes determined, and the table can give `consistent` or `contradicted` per value. Adding it as an explicit input (`--word 0x4A34=V`) is the
   smallest change; it is not made here.
2. Establish the operand direction of SAVE (the 0x009A and 0x00AE writes to 0x4A34) and COMPARE, so the evaluator's "no effect" rule for SAVE can
   be replaced by a write model.
3. Check whether the plaza menu is reached at all: its predecessor IF_NE tests word 0x4A35, and that path is undetermined.

## Reproduce

Run from the repository root. The install is read only, and the outputs go under `data/` (git-ignored).

```sh
python tools/por_ecl_head_predict.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-head-predict \
    --events data/work/por-text/ev-geo1-18/events.json
```

Outputs: `por_ecl_head_predict.json` (schema `openua.por-ecl-head-predict` v1, `status: hypothesis`, `playable: false`, source name and SHA-256
only, no absolute paths) and `por_ecl_head_predict.md`. Two runs are byte-identical. Exit 0 on success, 2 on a named refusal.

Sources: ECL1.DAX sha256 `b1d08075869ef58ae4f08b53d2059b4ea60f0259c35fb6fda44e1c0737c3a4b9` (14564 bytes); events.json sha256
`0a4d2a83dc36da7775671a793bfee1e12489c5922956bdcf8662ad2e2d35f96f` (30 records).

## Not claimed

- No path past offset 0x001C for any value. No control flow beyond the evaluator's rules.
- No identification of the event variable: word 0xC04F holds the plane-2 value only by assumption.
- No opcode semantics; mnemonics are the decoder's GoldBox-derived labels.
- No runtime reachability, no accepted or playable text, no FRUA event mapping, no module.

## Not established

- That the plane-2 byte is the word the head compares, under either word rule.
- That the head starts at offset 22 at the first `up` (slot 2 is the entry table's, not a run).
- The COMPARE and SAVE operand directions, and the IF polarity (each enumerated, none verified).
- That the values of the unmodelled words (0x4A34, 0x4A35, 0x4AE7 and others) at the first `up`.
- That the plaza menu is reached by the head at all.

Related: [`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17), [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md) (T2.15),
[`por-ecl-menu-walk-1-18.md`](por-ecl-menu-walk-1-18.md), [`por-ecl-selector-scan.md`](por-ecl-selector-scan.md),
[`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md), [`por-ecl-decoder.md`](por-ecl-decoder.md).
