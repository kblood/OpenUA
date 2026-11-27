# G7 tests T1-T4: ON_GOTO and the 0x7F event index (run note)

Status: **static only. `playable: false`. Not run in the game. No emulator, no DOSBox-X, no commit.**
Install read-only: `G:\Games\Pool of Radiance\POOLRAD`. Throwaway scripts: `data/work/gfx-ecl-ongoto-test/`.
Claims note under test: `docs/gfx-greybox-ecl-event-claims.md` (section 9, rows T1-T4; section 1).

## Pass / fail rules (written before any run, quoted from the claims note)

Quoted from `docs/gfx-greybox-ecl-event-claims.md`, section 9 "Pass / fail" column:

- **T1** (ON_GOTO at block offset `0x1C2`, vaddr `0x9AC0`; selector word `0x6E79`; count `a[1]` at least 7):
  "Pass: entry 6 = `0xAEDB`. Fail: the selector-6 reading of Greybox's route is wrong."
- **T2** (PRINTCLEAR operand at block offset `0x15EF`, vaddr `0xAEED`; compare with plane-2 134 text):
  "Pass: text matches (supports `134 -> case 6`). Fail: the mapping of 134 is wrong or the text came from another path. The OpenUA record is abnormal-stuck, so a pass is weak evidence."
- **T3** (every instruction with memory operand `0xC04F`):
  "Pass: every literal is `0x7F`. Any `0x3F` on this byte refutes 'PoR uses the CoK mask'."
  Scope as the task assigned it: ECL1#18 and ECL2#20 only (the claims note said 29 blocks; this run is narrower and is stated as such).
- **T4** (from each `AND(C04F,#7F) -> X`, follow forward to the next reader of `X`; in ECL2/20 check entries `128 & 0x7F = 0` and `130 & 0x7F = 2`):
  "Pass: a goblin path for 130. Fail: the ON_GOTO leg does not exist in ECL2/20."

Verdict words: PASS, FAIL, INCONCLUSIVE. INCONCLUSIVE is used when the test's own preconditions cannot be
established from the bytes (for example, the chain cannot be found, or the decoder cannot frame the operand),
and then the rule above is not applied.

Rules fixed. Results below must not change them.

## Results

Tooling: `tools/por_ecl.py` (unchanged), run with `--framing spec-menus --vbase 0x98FE --por-decode-strings`. It already supports ON_GOTO (opcode `0x25`, count-driven), so no new decoder was needed. Throwaway scripts (not committed) are in `data/work/gfx-ecl-ongoto-test/`, with decoder output in `t1s/` and `e2/`. The decoder stops early in both blocks: ECL1#18 at `0x1957` (unknown opcode `0xFF`, 41 bytes undecoded) and ECL2#20 at `0x1DFA` (truncated operand). Every ON_GOTO target below lands on a decoded instruction start.

Conventions (stated, not verified: the opcode ledger lists IF and ON_GOTO semantics as `unverified`): an ON_GOTO has `a[0]` = selector word, `a[1]` = count literal, `a[2+v]` = target for selector `v` (0-based). An `IF_xx` guards the next instruction. Vaddr = block offset + `0x98FE`.

### T1: PASS

- ON_GOTO at block offset `0x1C2` (vaddr `0x9AC0`): opcode `25`, selector bytes `01 79 6E` (word `0x6E79`), count `00 0C` (literal 12, so `a[1]` = 12 >= 7). Length 42.
- Entry 6 (`a[2+6]`) at offset `0x1DA`, bytes `01 DB AE`, word `0xAEDB`. Matches the rule.
- `0x6E79` is written only by `AND [C04F],#7F -> [6E79]` at `0x1B9` (bytes `2F 01 4F C0 00 7F 01 79 6E`), immediately before the ON_GOTO.

### T2: PASS (weak evidence, as the note warned)

- PRINTCLEAR at block offset `0x15EF` (vaddr `0xAEED`): opcode `12`, string operand `80 21` (33 bytes from `0x15F2`).
- Decoded with the PoR 6-bit codec (candidate, `accepted: false`): `A ROBED ORC IS SITTING HERE. WHAT DO YOU DO?`. Exact match.
- Path from entry 6: `0x15DD COMPARE > 0x15E3 IF_NE > 0x15E4 GOTO > 0x15E8 SETUP_MONSTER > 0x15EF PRINTCLEAR`.

### T3: PASS on the mask reading the brief specifies. The note's literal wording is NOT met.

Every instruction in the two decoded blocks with a `C04F` operand (`refs.py` over the decoder output):

| Block | Offset | Opcode | Operands (byte order) | Role |
|---|---|---|---|---|
| ECL1#18 | `0x1B9` | AND | `C04F`, literal `7F`, dest `6E79` | mask; feeds ON_GOTO `0x1C2` |
| ECL1#18 | `0x2D` | COMPARE | `C04F` vs 132 | compare, not a mask |
| ECL1#18 | `0x3A` | COMPARE | `C04F` vs 138 | compare, not a mask |
| ECL1#18 | `0x4F4` | COMPARE | `C04F` vs 127 | compare, not a mask |
| ECL1#18 | `0x18B5` | SAVE | `C04F` to `4A1A` | copy, not a mask |
| ECL2#20 | `0x6D` | AND | literal `7F`, `C04F`, dest `6E82` | mask; path ends at EXIT `0x76` |
| ECL2#20 | `0x89` | AND | literal `7F`, `C04F`, dest `6E82` | mask; feeds the loop in T4 |

- Masks on the cell byte: `0x7F` at all three AND sites (`0x1B9`, `0x6D`, `0x89`). No `0x3F` in either block, so the "refutes the CoK mask" condition does not fire.
- The two AND encodings differ in byte order (ECL1: source, literal, dest; ECL2: literal, source, dest). The literal is `7F` in both.
- Note wording: "every literal is `0x7F`" over every `C04F` instruction is not met, because the COMPAREs use 132, 138 and 127. They are not masks, and the brief limits T3 to masks. If the note's wording is binding, T3 is not met. This run does not settle which reading the note intended.
- Limit: only the decoded parts were checked. The undecoded tails (ECL1 from `0x1957`, ECL2 from `0x1DFA`) were not.

### T4: PASS on the rule's pass condition. The leg is a loop, not a direct ON_GOTO read.

- Chain for value 130 (`130 & 0x7F = 2`): `AND [C04F],#7F -> [6E82]` at `0x89` (bytes `2F 00 7F 01 4F C0 01 82 6E`). The next reader of `6E82` is `COMPARE [9800],[6E82]` at `0xAA`, not an ON_GOTO. The note anticipated a longer walk, so I followed the loop:
  - `0x92 SAVE 0 -> [6E79]`, `0x98 SAVE 0 -> [6E7A]`, `0x9E SAVE 0 -> [6E7B]`, `0xA4 SAVE 0 -> [9800]` (counter).
  - `0xAA COMPARE [9800],[6E82]`, `0xB1 IF_EQ`, `0xB2 GOTO 0x99C9` (block offset `0xCB`, the ON_GOTO).
  - Otherwise `0xB6 COMPARE [9800],20`, `0xBC IF_GT`, `0xBD EXIT` (past 20 exits), `0xBE ADD 1 -> [9800]`, `0xC7 GOTO 0x99A8` (back to `0xAA`).
  - At `0xCB`: `ON_GOTO [9800], 21 targets`. The counter equals the masked value at the exit into the table, so selector = `v & 0x7F`. Masked values 0..20 reach a target; 149 (masked 21) exits.
- Entry 2 (word `0x9E78`, offset `0x57A`): `0x57A COMPARE [4ACB],255`, `0x580 IF_EQ`, `0x581 EXIT`, `0x582 SETUP_MONSTER`, `0x589 APPROACH`, `0x58A PRINTCLEAR`. Text: `A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS.  HE SMILES AND SAYS, 'I SEE OUR OPPONENTS HAVE ARRIVED.'`
- This is a goblin path for 130. It is guarded: it runs only when `[4ACB]` is not 255. `[4ACB]` is not identified.
- Entry 0 (for 128, word `0x9AA5`, offset `0x1A7`) reaches `YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN. ...` after a PARTYSTRENGTH/COMPARE gate.
- Cross-check: `docs/por-observed-text-table.md` (GEO2/20) lists 128 as `YOU HAVE ENTERED THE MONSTER-CRAWLING SL` (16 cells) and 130 as `A HEALTHY-LOOKING GOBLIN IS INSTRUCTING` (4 cells). Both match ECL2#20 entries 0 and 2.

### ECL1#18 ON_GOTO: every selector against GEO1/18 observations

All 12 entries (selectors 0..11) land on instruction starts. First text is a linear walk from each target. Observed values are from `docs/por-observed-text-table-a1.md` (OWN = byte-equal walk).

| Sel | Target word (offset) | First text/opcode reached | GEO1 value with this selector | Observed OWN text for that value | Result |
|---|---|---|---|---|---|
| 0 | `9AEA` (`1EC`) | RANDOM, COMPAREs; first text `THEY GLARE AT YOUR PARTY, ` (PRINT, `29C`) | 128 | plaza text only (entry-confounded) | not matched |
| 1 | `A2A3` (`9A5`) | PRINTCLEAR `THE AUCTIONEER CRIES ...` (`9B6`) | 1 | none (ok walk, byte 0x01) | contradicts |
| 2 | `A8B0` (`FB2`) | PRINTCLEAR `YOU HAVE ENTERED A CROWDED TAVERN.` (`FBD`) | 130 | `YOU OPENED THE DOOR INTO A DRUNK BUCCANEER.` (failed record ev-t316#6) | contradicts (failed record) |
| 3 | `AD7B` (`147D`) | PRINTCLEAR `OVER THIS DOOR IS A CRUDE SIGN SAYING, 'THE PITT.'` (`1483`) | 3 | same string (ok OWN walk) | MATCH |
| 4 | `ADAB` (`14AD`) | PRINTCLEAR `THIS IS A HIDDEN TEMPLE OF ILMATER...` (`14B8`) | 132 | none (entry-masked only) | nothing to compare |
| 5 | `AE9B` (`159D`) | PRINTCLEAR `THIS IS A SMALL SHRINE. SYMBOLS OF BANE...` (`15A3`) | 5 | same string (ok OWN walk) | MATCH |
| 6 | `AEDB` (`15DD`) | PRINTCLEAR `A ROBED ORC IS SITTING HERE. WHAT DO YOU DO?` (`15EF`) | 134 | same string (failed record ev-t318#3, abnormal-stuck) | MATCH (failed record only) |
| 7 | `B1BB` (`18BD`) | PRINTCLEAR `AN ABANDONED SHOP. BROKEN SHELVES...` (`18C5`) | 135 | none (entry-masked only) | nothing to compare |
| 8 | `B1F3` (`18F5`) | PRINTCLEAR `A DECAYED BUILDING LEFT TO THE RATS.` (`18FD`) | 136 | none (entry-masked only) | nothing to compare |
| 9 | `B1B3` (`18B5`) | PRINTCLEAR `AN ABANDONED SHOP...` (`18C5`, same as 7) | 137 | none (entry-masked only) | nothing to compare |
| 10 | `9E1E` (`520`) | PRINTCLEAR `THE PARTY RUNS AND ESCAPES.` (`525`) | 138 | none (entry-masked only) | nothing to compare |
| 11 | `9E1E` (`520`) | PRINTCLEAR `THE PARTY RUNS AND ESCAPES.` (`525`) | 11 | none (ok OWN walk, byte 0x0B) | contradicts |

Count over 12 selectors: 3 matched (selectors 3 and 5 from ok OWN walks; selector 6 from a failed record only). 3 contradicted as read (selectors 1 and 11 show no text in an OWN walk; selector 2 gives another string in a failed record). 6 have no OWN text to compare with. "No text" can be a timing miss (A1 limit 3), so the contradictions are not final.

Indexing: the 0-based reading (`a[2+v]`) matches 3 of 3 specific texts (3, 5, 134). The 1-based reading would give 3 -> TAVERN, 5 -> HIDDEN TEMPLE, 134 -> SHRINE: 0 of 3. Three points is weak evidence for the 0-based reading that claim A5 left untested.

### Verdicts

- **T1: PASS.** Entry 6 = `0xAEDB` (bytes `DB AE` at block offset `0x1DA`).
- **T2: PASS.** Exact text match. Weak evidence: the 134 text comes from an abnormal-stuck record.
- **T3: PASS** on the mask reading the brief specifies (all three masks are `0x7F`). **NOT met** on the note's literal wording, because of the COMPARE literals 132, 138 and 127.
- **T4: PASS.** A goblin path for 130 exists (ECL2#20 entry 2, `0x57A`, guarded). The leg exists through the `0xAA`-`0xC7` loop, not as a direct ON_GOTO read.

### Does this establish a value->code mapping for any value other than 134?

Yes, statically, and per block. In ECL1#18 the bytes give value -> `v & 0x7F` -> ON_GOTO entry -> code for selectors 0..11. In ECL2#20 the bytes give the same through the loop for masked values 0..20. Values 3 and 5 (ECL1#18) and 128 and 130 (ECL2#20) also agree with OpenUA's live observed texts. Three selectors in ECL1#18 contradict as read, and six have nothing to compare. The mapping is per block: value 130 maps to TAVERN in ECL1#18 and to GOBLIN in ECL2#20. It does not establish a global value->code table, and nothing was run.

### Limits

- Static only. Nothing run in the game; no emulator or DOSBox-X; install read-only; no commits.
- Text readings are candidate codec output and linear walks. Branch gates (`[4ACB]`, the `[9800]` loop, the `0x6E79` compares) were not resolved.
- IF_xx and ON_GOTO 0-based indexing are inferred from patterns and the decoder's table, not from the ledger.
- Undecoded tails of both blocks were not checked for `C04F` or `0x7F`.
- The GEO1/18 and GEO2/20 observations are live runs with the caveats their own notes give (entry-event confounds, abnormal-stuck records, text timing).
