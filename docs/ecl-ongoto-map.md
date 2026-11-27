Status: PRE-REGISTRATION (section 1 written before any run; results in section 3 are appended after the run). `playable: false`. No emulator, no commit, install read-only.

# ECL ON_GOTO map against observed texts (static, per block)

Question: for the blocks where a cell byte is masked with `0x7F` and then used as the selector of an ON_GOTO, does the static map predict the text that OpenUA observed for that plane-2 value?

Context: `docs/gfx-ecl-ongoto-test.md` (T1 to T4). Its reading is 0-based (`a[2+v]`), and the note states that 3 of 3 ECL1#18 specific texts fit 0-based and 0 of 3 fit 1-based. That is three points, so the rule below tests the reading on the full observed table instead of trusting it.

## 1. Pre-registered rule (fixed before any run)

**Units.** A comparable unit is an observed `(area, block, v)`, where `area` is the GEO area, `block` is the ECL/GEO block id, and `v` is the plane-2 value read from the retail GEO block. Only same-block records count (ECL `n#id` with GEO `n#id`).

**Sources.** The observed text per value comes from the two derived tables on disk:
- GEO2/20: `data/work/por-observed-text-table/observed-text-table.json` (from `docs/por-observed-text-table.md`).
- GEO1/18: `data/work/por-observed-text-table-a1/observed-text-table-a1.json` (from `docs/por-observed-text-table-a1.md`).

Only values with **exactly one** distinct specific string are used. Values with two or more distinct specific strings are excluded and listed.

*Clarification, written before any run:* for GEO2/20 the scored strings are the table's **doc rule** (PRESS and `(WHAT DO YOU DO?)` excluded). Under the doc rule 131 and 136 have one specific string each and are comparable; 147 has two sentences in one cell and is excluded. The table's **literal rule** (only PRESS excluded) would also exclude 131 and 136, because the WHAT prompt counts as a second string there. The literal-rule set is run as a sensitivity case and reported, but it does not decide the verdict. A value with no specific string (149, generic-only), no ok cell (140, 143), or an OWN walk with no text is excluded.

**Map and prediction.** For a unit in block `B` with ECL ON_GOTO table of `N` entries:
- selector `s = v & 0x7F`;
- **0-based (the rule under test):** the predicted entry is entry `s`, i.e. `a[2+s]`;
- prediction = the first PRINT or PRINTCLEAR string reached by a bounded forward walk from that entry's target (see the tool's walk rules, section 2).
- A unit is **comparable** only if `s < N` (in range) and the walk reaches a string. Out-of-range or string-less walks are counted and reported, not scored.

**Match.** The prediction is a match iff its text, after upper-casing and collapsing runs of whitespace, equals the observed specific string on the first 40 characters (the 40-character prefix stored in the tables). Both sides are truncated to 40 characters before comparing.

**Chance model (shuffle).** Keep the predictions fixed. Permute the observed texts across the comparable units (over the `n` comparable units, not across all values), `R = 10000` shuffles, seed `20261124`. For each shuffle count matches. The shuffle p-value is `p = (1 + #{shuffles with matches >= observed}) / (1 + R)`. The shuffle mean is reported with the verdict.

**1-based comparison (reported, not decisive).** The same count is also computed for the 1-based reading (entry `s - 1`, with `s = 0` unscored), with its own shuffle p. It is reported beside the 0-based result. It does not change the verdict.

**Chain requirement.** A block is only scored if the tool establishes the map mechanically: the ON_GOTO's selector variable is written by an `AND ... #7F` in the block (directly, as in ECL1#18 at `0x1B9`), or the ON_GOTO is reached from a counter loop whose compare reads that AND's destination (the ECL2#20 chain at `0xAA` to `0xCB`, as documented). If the tool cannot establish the chain, the block is reported as **chain not established** and its units are not scored.

**Verdict thresholds (fixed now).** Let `n` = comparable units, `m` = matches under 0-based, `m_mean` = shuffle mean, `p` = shuffle p.
- **Minimum size:** if `n < 5`, the verdict is **INCONCLUSIVE** (the exact shuffle cannot reach p <= 0.05 meaningfully with fewer units).
- **PASS:** `m >= ceil(n / 2)` AND `p <= 0.05`.
- **FAIL:** `m < m_mean` (the 0-based reading matches fewer units than a random shuffle of the same texts would).
- **INCONCLUSIVE:** everything else, including `m >= ceil(n/2)` with `p > 0.05`, and any run where the chain is not established for the blocks that carry the observed units.

The verdict is computed per the union of scored units across blocks. Per-block verdicts are reported as descriptive values only.

## 2. What the test can and cannot show

- It tests whether the static `v & 0x7F` to ON_GOTO entry map predicts the text that the live runs observed. It does not run the game and does not show the engine's behaviour.
- Observed texts come from the gate's RAM comparison and a codec hypothesis (GEO2/20 verified; GEO1/18 per the A1 note). A mismatch can be a codec, timing, or walk error, and the tool does not separate those.
- ECL2#20 selector is reached through a counter loop, so its map depends on the loop reading in `docs/gfx-ecl-ongoto-test.md` T4.
- The bounded walk treats calls and jumps as described in section 4 of the tool's output; any undecodable opcode stops the walk and is reported.

## 1a. Amendment 1 (written after run 1, before run 2)

Run 1 (superseded; its output folder was deleted after run 2) showed two mechanism faults. The verdict thresholds, the chance model, the 0-based reading, the units and the 40-character match are **unchanged**. What changes is how the tool implements the rule the section above already states.

1. **Chain: "directly preceded".** Run 1 accepted any AND-0x7F with destination equal to the selector that sat earlier in the stream. `0x6E79` is a scratch word used by 19 ON_GOTOs in ECL1#18, so 18 of them matched the one AND at `0x1B9`, which left the block with no single map. The rule text says the selector is written by the AND *directly*. Amended: the nearest preceding instruction that names the selector word (other than COMPARE or ON_GOTO) must be that AND-0x7F, and it must lie within 4 instructions of the ON_GOTO.
2. **Walk: IF-guarded EXIT.** Run 1 ended at `EXIT` in 17 of 21 ECL2#20 entries. Those EXITs are guarded by an IF (for example `COMPARE [4ACB],255 / IF_EQ / EXIT` at `0x57A`), and the gfx note reads them as a guard on the next instruction. Amended walk rule: at an IF_xx, if the guarded instruction is EXIT or RETURN, the walk skips it (takes the branch that does not leave); otherwise the guarded instruction runs. Every walk records how many IFs it passed and how many guarded exits it skipped, so a text found this way is visible as such.

The other walk rules (GOTO followed; GOSUB, CALL and ON_GOSUB not entered; nested ON_GOTO and undecodable stops) are as in the tool docstring and unchanged.

## 3. Results

Run 1 (first attempt, before the amendment) is superseded and its folder is deleted. Every result below comes from the final tool (`tools/ecl_ongoto_map.py`). Outputs are git-ignored under `data/work/ecl-ongoto-map/`: `rule-skip-exit/` (decisive), `rule-run/` and `rule-skip-all/` (sensitivity), `scan/`.

Command for the decisive run:

    python -I tools/ecl_ongoto_map.py --install "G:/Games/Pool of Radiance/POOLRAD" --ecl ECL1 --block 18 --ecl ECL2 --block 20 --out data/work/ecl-ongoto-map/rule-skip-exit --if-rule skip-exit

### 3.1 Decisive verdict (pre-registered rule, skip-exit)

**Verdict: PASS.** n = 20 comparable units, m = 16 matches (threshold ceil(20/2) = 10). Shuffle mean 0.80, shuffle p = 0.0001 (the floor of a 10000-shuffle estimate: 1 of 10001). 1-based reading (reported only): 0 of 19 matches, shuffle mean 0.49, **FAIL**. Literal-rule sensitivity (GEO2 with the WHAT prompt counted as a string): PASS, 13 of 16 matches, p = 0.0001.

The 20 units. The observed text is the 40-character table prefix. "pred" is the first PRINT or PRINTCLEAR string reached from entry `v & 0x7F`.

| unit | value | entry | pred 0-based | match |
| --- | ---: | ---: | --- | --- |
| GEO1#18 | 3 | 3 | OVER THIS DOOR IS A CRUDE SIGN SAYING, ' | yes |
| GEO1#18 | 5 | 5 | THIS IS A SMALL SHRINE. SYMBOLS OF BANE | yes |
| GEO2#20 | 17 | 17 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD. | yes |
| GEO2#20 | 128 | 0 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN. | yes |
| GEO2#20 | 129 | 1 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | yes |
| GEO2#20 | 130 | 2 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING | yes |
| GEO2#20 | 131 | 3 | 'YOU HAVE DONE WELL. GIVE ME THE POTION AND ... (WHAT DO YOU DO?) | **no** (observed: YOU BURST INTO AN ELEGANTLY PANELLED ROOM) |
| GEO2#20 | 132 | 4 | THE ROOM IS DIRTY AND HAS A STRONG AND UNPLEASANT ODOR. | yes |
| GEO2#20 | 133 | 5 | YOU FIND A LONG LEATHER BAG. WILL YOU OPEN IT? | **no** (observed: YOU HAVE ENTERED A VERY UNCLEAN STABLE.) |
| GEO2#20 | 134 | 6 | YOU INTERRUPT SOME FEEDING KOBOLDS. | yes |
| GEO2#20 | 135 | 7 | YOU WANDER IN THE OLD HEMP MARKET. MONSTERS | yes |
| GEO2#20 | 136 | 8 | SEATED AT A TABLE IS A RAGGED OLD WOMAN. | yes |
| GEO2#20 | 137 | 9 | A LARGE ORC RAISES HIS HEAD AND SNARLS, | yes |
| GEO2#20 | 138 | 10 | YOU FIND A LARGE NUMBER OF VALUABLES. | **no** (observed: SOME HOBGOBLINS ARE ARGUING OVER A PILE) |
| GEO2#20 | 139 | 11 | YOU HAVE ENTERED A SMALL STORAGE ROOM. | yes |
| GEO2#20 | 141 | 13 | GUARDS RUN TO INTERCEPT YOU. | yes |
| GEO2#20 | 142 | 14 | YOU INTRUDE ON A GATHERING OF MONSTER LEADERS. | yes |
| GEO2#20 | 144 | 16 | YOU FIND A LOOSE FLOORBOARD. PRYING IT UP | **no** (observed: THIS LARGE ROOM IS APPARENTLY EMPTY.) |
| GEO2#20 | 146 | 18 | YOU HAVE ENTERED THE MYSTERIOUS BUILDING THAT WAS ONCE THE ROPE GUILD. | yes |
| GEO2#20 | 148 | 20 | SOME MONSTERS ARE TOSSING A SACK OF GRAIN. | yes |

Mismatches, stated plainly: **4 of 20** (131, 133, 138, 144). Each of the four walks passes an IF whose guarded instruction is a GOTO, and the decisive rule runs that GOTO. The 16 matches include 128 and 130, which the earlier note also cites. Under `skip-all` (section 3.2) the same four units match. That is a reading of the mismatches, not a tested cause.

**Units not scored, and why** (from the tables, doc rule): GEO2 147 (two different sentences in one cell, a conflict); 149 (generic prompt only); 140 and 143 (no ok cell). GEO1 values 1 and 11 (OWN walk with no text); 130, 132, 134, 135, 136, 137, 138 (no OWN ok walk, so no text to compare); GEO1 128 (four distinct OWN strings, a conflict). GEO1 134's only record is the abnormal-stuck `ev-t318#3`, which the table does not use. **The earlier note's GEO1 T2 match (134 = `A ROBED ORC`) is therefore not among the scored units.**

**Disagreement with the earlier note (T2).** The decisive walk from ECL1 entry 6 (`0xAEDB`) takes the GOTO at `0x15E4` and reaches `MANY CREATURES HAVE GATHERED ...`. The note's T2 path skips that GOTO and reaches `A ROBED ORC IS SITTING HERE. WHAT DO YOU DO?`, which is the note's PASS. Under `skip-all` the walk gives the note's text exactly. So the decisive rule and the note disagree on ECL1 entry 6. The tool does not settle which branch the game takes.

**Entries that reach no text** (decisive rule): ECL1 entries 0, 9, 10 and 11 end at EXIT. Every ECL2 entry reaches a text.

### 3.2 Sensitivity to the IF branch rule (not decisive)

The bytes do not settle the branch an IF takes. Three rules were run on the same tables:

| rule | status | n | matches | shuffle p | verdict |
| --- | --- | ---: | ---: | --- | --- |
| skip-exit (decisive; amendment 1) | pre-registered | 20 | 16 | 0.0001 | PASS |
| run (every guarded instruction runs; run-1 walk) | sensitivity | 3 | 3 | 0.17 | INCONCLUSIVE (n < 5) |
| skip-all (every guarded instruction skipped) | added after run 2, **not pre-registered** | 18 | 18 | 0.0001 | PASS |

`run` gives INCONCLUSIVE because the ECL2 walks end at a guarded EXIT, so only 3 units are comparable. `skip-all` scores 18 of 18, with two units lost (128 now reaches a nested ON_GOTO; 146 reaches EXIT). `skip-all` is the rule the earlier note's paths used, and it was looked at only after its output was seen. It is reported here and does not replace the decisive rule.

**What this means for the verdict.** Two of three branch rules give PASS, and the 0-based reading is clearly preferred over 1-based (0 of 19). The PASS is not robust to the branch rule: under `run` the test cannot score enough units to decide. The map is a static, per-block claim with a heuristic walk, not a mechanism claim.

### 3.3 ECL1-8 scan (count only, no claims)

Blocks with an AND-0x7F and an ON_GOTO: **21** (all 21 blocks of ECL1-8 with that pattern were decoded; 0 refused). Of these, a chain is established (direct or loop) in **14** blocks: direct in 10, loop in 4 (a block can hold both). The other 7 have no established chain. Four further blocks have an ON_GOTO and no AND-0x7F. The per-block list is in `data/work/ecl-ongoto-map/scan/ecl_ongoto_scan.md`.

### 3.4 Decoder limits (both blocks)

- ECL1#18: decoding stops at `0x1957` (opcode `0xFF`, not in the table), 63 bytes undecoded. The 12 ON_GOTO entries are all before that point.
- ECL2#20: decoding stops at `0x1DFA` (truncated operand), 5 bytes undecoded. The 21 entries and the loop are before that point.
- The base `0x98FE` is conditional (`docs/gfx-ecl-ongoto-test.md` T1). It is used throughout and is not promoted.

### 3.5 Tests

`python -m pytest tests/test_ecl_ongoto_map.py -q --no-header -p no:cacheprovider`: 21 passed (20 synthetic, 1 real-install that checks the decisive verdict and the map sizes).

## 4. Limits

- Static only. Nothing run in the game; no emulator; install read-only; no commit.
- The walk's IF branch rule is a heuristic and changes the outcome (section 3.2).
- Observed texts are the live tables' 40-character prefixes; a match is a prefix match.
- The decisive PASS rests on 20 units: 18 from GEO2/20 and 2 from GEO1/18.
- The ECL2#20 map depends on the counter-loop reading (`0xAA` to `0xCB`).
