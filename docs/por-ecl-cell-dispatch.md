# Pool of Radiance ECL cell-dispatch check (T12.19, hypothesis H-T)

Status: **inconclusive** (pre-registered rule). 2 of 6 scoreable primary triples hit (33.3 %), which is above the 30 % contradiction line and below the 90 % support line; the rule's other conditions for support also fail. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-25. Tool: `tools/por_ecl_cell_dispatch.py`. Tests: `tests/test_por_ecl_cell_dispatch.py`: 33 passed and 4 skipped without `OPENUA_POR_INSTALL`; 37 passed with it set. Output (git-ignored): `data/work/por-ecl-cell-dispatch/por_ecl_cell_dispatch.{json,md}`.

---

## Question

[`por-event-conversion-options.md`](por-event-conversion-options.md) (item N1) says the table form of dispatch is untested: an event id may pick an ECL handler by indexing a jump table. The earlier static checks tested literal compares ([`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md), hypothesis D, contradicted in literal form), the masked compare ([`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md), hypothesis M, contradicted), and the ON_GOTO selector scan ([`por-ecl-selector-scan.md`](por-ecl-selector-scan.md), inconclusive). [`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17) names word `0xC04F` as the GEO plane-2 candidate, and ECL1/18 at `0x01B9` ANDs it with `0x7F`.

H-T asks: for a cell with GEO plane-2 byte `b`, does ECL table entry `b & 0x7F` lead to the string observed for `b`?

## Pre-registration (read first)

The rule and every setting below were written into the tool's docstring **before the first run on the install**. The primary verdict was not changed after seeing results. Post-hoc material is labelled as such in its own section.

The observed triples were known before the rule was written (T2.14 and the observed-text tables from T12.14 and earlier). **This is therefore not a blind test.** The rule was chosen against those observations, so a hit is weaker evidence than a blind hit would be.

The rule, verbatim (from the tool docstring):

> H-T: In an ECL block, find every AND reading word 0xC04F with literal 0x7F; let V be its destination variable. The "cell dispatch" is an ON_GOTO or ON_GOSUB whose selector operand is V, reachable from that AND by fall-through/branches without V being overwritten. For a cell whose GEO plane-2 byte is b, the handler is table entry index (b & 0x7F), 0-based. Prediction: walking control flow from that handler entry (follow GOTO, GOSUB/RETURN, both arms of IF_* conditionals, all ON_GOTO/ON_GOSUB entries, menus fall through; stop a path at EXIT or at RETURN with empty call stack; bound the walk by a visited-set and an instruction cap), the observed on-screen string for value b is among the PRINT/PRINTCLEAR inline strings reached. Also record whether it is the FIRST string reached on the straight fall-through path.

Settings fixed with the rule:

1. **Decoder.** `tools/por_ecl.py` `walk_block`, spec-menus framing, linear walk from the header end. Its instruction starts are the only valid nodes. Targets are not re-decoded.
2. **Jump-target base 0x98FE** (CONDITIONAL, [`por-ecl-decoder.md`](por-ecl-decoder.md), not promoted): offset = `(vaddr - 0x98FE) mod 65536`. A target that is not a linear instruction start is refused and reported unresolved. A path that reaches one is frontier.
3. **IF_* semantics (hypothesis).** The decoder labels IF_* with no operands. [`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md) reads an IF_* as followed by a GOTO. The two arms are therefore the next instruction (taken when the condition holds) and the one after it (taken when it fails). Neither arm is verified here.
4. **V is the AND's operand 2 (destination).** The brief's reading "`AND [0xC04F], 0x7F -> variable`". The decoder labels no operand roles, so this is a hypothesis. It is consistent with ECL1/18: the AND's operand 2 is `[0x6E79]`, and the ON_GOTO at `0x01C2` selects on `[0x6E79]`. Operands 0 and 1 must be {address word `0xC04F`, literal `0x7F`} in either order.
5. **Overwrite.** A node after the AND whose opcode is not read-only and which has V as an address-like operand (codes 0x01, 0x03, 0x81, any position) overwrites V and is not expanded. Read-only: EXIT, GOTO, GOSUB, RETURN, PRINT, PRINTCLEAR, COMPARE, COMPARE_AND, IF_*, ON_GOTO, ON_GOSUB. The rule is conservative because roles are unknown.
6. **Primary dispatch.** The qualifying ON node with the smallest `(ON offset - AND offset)` among those with ON offset greater than the AND offset. Every qualifying dispatch is also scored and reported.
7. **Handler walk.** State = (instruction index, call stack). GOSUB pushes its return index. RETURN pops; RETURN with an empty stack ends the path. Bounds: a visited-set of states, a cap of 4000 states, call-stack depth 8.
8. **Strings.** Operand 0 of PRINT (0x11) and PRINTCLEAR (0x12) with code 0x80, decoded with the PoR 6-bit codec (`por_ecl.por_6bit_values`, `por_char`). Menu items are **not** counted in the primary rule.
9. **Straight path.** From the entry, follow only the next instruction. Stop at GOTO, GOSUB, ON_GOTO, ON_GOSUB, RETURN, EXIT or NEWECL. IF_* is passed through (the true arm; part of hypothesis 3).
10. **Index.** `k = b & 0x7F`. If k is at or beyond the table's count, the rule predicts no handler, and the result is a **miss**. If the entry at k is unresolved, the triple is **unscoreable**.
11. **Match.** Exact equality after collapsing whitespace.
12. **Triples.** Distinct (ECL block, value, text) from three existing sources (below). Generic prompts are excluded and listed. Value 135 is a partial observation and is reported in its own group, outside the verdict.
13. **Controls** (same scoreable triples): index k+1; index k-1; a cyclic shift `k -> (k + N//2) mod N`. An out-of-range or unresolved control is a miss.
14. **Specificity** of each hit: the number of the table's other entries whose reached strings contain the same text.

**Verdict (pre-registered):**

- `supported`: hits >= 90 % of the scoreable primary triples, with >= 5 distinct values over >= 2 blocks, and every control <= 30 %.
- `contradicted`: hits <= 30 % on >= 5 scoreable primary triples.
- `inconclusive`: otherwise, including zero scoreable triples.

---

## Method

**Observed triples.** Read from existing files, not retyped:

| source (read as written) | block | triples |
|---|---|---|
| `data/work/por-observed-text-table/observed-text-table.json` (GEO2.DAX/20) | ECL2/20 | 20 specific strings across 19 values; generic prompts excluded; values 140, 143 (no ok cell) and 149 (generic only) excluded |
| `data/work/por-observed-text-table-a1/observed-text-table-a1.json` (GEO1.DAX/18) | ECL1/18 | 6 strings across values 3, 5, 128; values 1, 11 (no text) and 130 to 138 (entry-masked only) excluded |
| `data/work/por-newphlan-events/run1/newphlan-events.json` (GEO3/0) | ECL3/0 for 25, 26, 135; ECL3/8 for 155, 156 | 25, 26, 155, 156 (full); 135 (two partial pieces, its own group) |

Block pairing. The two tables are assigned by their own gate (GEO2/20 to ECL2/20, GEO1/18 to ECL1/18). For GEO3/0 the block of each recorded piece is used (`block_id` 0 gives ECL3/0, 8 gives ECL3/8). The notation `ECLn/id` means ECL file n, block id `id`. A triple is scoreable only if its text occurs in its block: in the block's linear walk for the two tables, or as the piece decode at the recorded offset for GEO3/0. The check passed for every triple. No row was refused as `string-not-in-block`. The equal ids (GEO2/20 with ECL2/20, GEO1/18 with ECL1/18) rest on the gate and on that text check, not on the numbers alone.

**Install.** ECL1.DAX to ECL8.DAX, read only, hashed before and after. All 29 blocks decode (`ECL2.DAX` SHA-256 `6ad6dc5a...`, the same file the decoder doc records). No decode failures.

## Results

### Blocks

| block | linear instructions | linear stop | AND matching the pattern | qualifying AND | qualifying dispatch |
|---|---:|---|---:|---:|---:|
| ECL1/18 | 629 | unknown opcode at `0x1957` | 1 | 1 | 1 (ON_GOTO at `0x01C2`, 12 entries) |
| ECL2/20 | 762 | truncated operand at `0x1DFA` | 2 | 2 | 0 |
| ECL3/0 | 206 | unknown opcode at `0x074C` | 2 | 2 | 0 |
| ECL3/8 | 589 | unknown opcode at `0x1CEF` | 2 | 2 | 0 |

Across all 29 blocks, 18 contain an AND matching the pattern (word `0xC04F` with literal `0x7F`), and 10 contain a qualifying dispatch. The other blocks with a dispatch (ECL3/14, ECL4/2, ECL5/7, ECL6/1, ECL6/25, ECL6/28, ECL7/26, ECL8/13, ECL8/27) carry no observed text.

In ECL1/18 the AND at `0x01B9` writes V = `[0x6E79]`. The ON_GOTO at `0x01C2` is the next instruction and selects on that word. Its 12 entries all resolve to instruction starts.

In ECL2/20, ECL3/0 and ECL3/8 the AND's destination is `[0x6E82]`. **No ON_GOTO or ON_GOSUB in those blocks selects on `0x6E82`** (ECL2/20 selects on `0x9800` to `0x9802`, `0x980A`, `0x6E7F`, `0x6E81`; ECL3/0 on `0x6E79`, `0x9800`, `0x9801`, `0x4AC4`; ECL3/8 on `0x6E79`, `0x4A03`). So the "no-qualifying-on" reason is a missing selector. It is not caused by the overwrite cut (no AND's `overwritten_at` list is non-empty in those blocks).

### Triples and scores (primary group, 30 rows)

| ids | value | block | status | index | entry | hit | straight path first = observed |
|---|---:|---|---|---:|---|---|---|
| T003 | 3 | ECL1/18 | scoreable | 3 | `0x147D` | **yes** | yes |
| T004 | 5 | ECL1/18 | scoreable | 5 | `0x159D` | **yes** | yes |
| T005 to T008 (four strings) | 128 | ECL1/18 | scoreable | 0 | `0x01EC` | no (x4) | no (path stops at a GOTO first) |
| T009 to T028 (20 rows) | 17 to 148 | ECL2/20 | unscoreable: no-qualifying-on | | | | |
| T029, T030 | 25, 26 | ECL3/0 | unscoreable: no-qualifying-on | | | | |
| T031, T032 | 155, 156 | ECL3/8 | unscoreable: no-qualifying-on | | | | |

Totals: 6 scoreable primary triples, 2 hits (33.3 %), 3 distinct values, 1 block. Unscoreable primary triples: 24 (all `no-qualifying-on`). The partial group (135, two rows) is also unscoreable (`no-qualifying-on`, block ECL3/0): 0 of 0 scoreable.

The four 128 triples are four strings of **one** VERTICAL_MENU, not four independent observations. Values 3 and 5 are one string each. So the 6 scoreable triples describe 3 distinct observations. The distinct-value tally is 2 hits of 3.

Excluded rows, by reason (14 rows): generic prompt, 2 rows (ECL2/20 values 131 and 136, the rule of the source table); status `entry-masked-only`, 7 rows (ECL1/18 values 130, 132, 134, 135, 136, 137, 138); status `no-ok-cell`, 2 rows (ECL2/20 values 140, 143); status `generic-only`, 1 row (ECL2/20 value 149); status `own-no-text`, 2 rows (ECL1/18 values 1, 11). Full list in the JSON (`excluded`) and markdown.

### Controls and specificity

| control (same 6 scoreable triples) | hits |
|---|---:|
| index k+1 | 0 of 6 |
| index k-1 | 0 of 6 |
| cyclic shift | 0 of 6 |

The two hits have specificity 0: no other entry of the same table reaches their text. Both hits also have the first PRINT on the straight path equal to the observed text.

### Verdict

**Inconclusive.** The primary hit fraction is 2/6 = 33.3 %. That is above the 30 % line for "contradicted", and the "supported" conditions fail (3 distinct values, 1 block, 33 % hits). The controls are all 0 of 6, so the two hits are not explained by a neighbouring entry. The result is near the contradiction line, and its misses are one menu.

### Partial and variants

- **Partial (135):** 0 of 0 scoreable (ECL3/0 has no qualifying dispatch).
- **Menu-inclusive (post-hoc, not the rule):** still 2 of 6. The 128 handler (entry 0) does not reach the menu at all (see the post-hoc section).

## Post-hoc, descriptive (not the rule; never changes a verdict)

These checks answer "which block actually dispatches these strings" without assuming a block, as the brief asked. They walk every ON_GOTO/ON_GOSUB in every block, whatever its selector, and every block header entry slot, and they include menu prompts and choices. The same walk is used, so the output shows reachability, not dispatch.

1. **ECL1/18 value 128.** The four strings are the prompt and three choices of one VERTICAL_MENU at block offset `0x0138`. Table entry 0 (`0x01EC`) does not reach it. No ON entry in any block reaches it. **Header entry slot 0** (`0x00BB`) does reach it. So in this block the 128 text sits on the block's entry path, not behind the ON_GOTO table. This is consistent with the masking concern noted in the A1 table, where the entry text cannot be separated from the cell's own text. The rule did not use header slots, so this is a miss by design, and the post-hoc reading does not rescue the rule.
2. **ECL1/18 values 3 and 5.** Each is reached by one ON_GOTO (`0x01C2`) at table index 3 and 5 respectively. Header slot 1 starts at offset `0x01B9`, which is the AND itself, so the rule's dispatch lies on the block's slot-1 path. This is a post-hoc reading of the slot, not part of the rule.
3. **ECL3/8 values 155 and 156.** Each is reached by **one ON_GOSUB at `0x012B`** (selector word `0x4A03`, not V = `0x6E82`) at table index 1 (155) and 2 (156). Under the rule, `b & 0x7F` would be 27 and 28, outside a 9-entry table. The index pattern (b minus 154) is a lead from two hits in one dispatch, not a mapping. It is **not** established.
4. **ECL3/0 values 25 and 26 (and partial 135).** Their text lies at block offsets `0x11DB`, `0x12D8` and `0x07D3`, `0x1119`, which are past ECL3/0's linear stop at `0x074C`. The decoder cannot walk there, so **no block that this decoder reaches dispatches them**. "Which block dispatches 25 and 26" is not answerable with the current decoder. (The newphlan doc records the same stop.)
5. **ECL2/20 (20 primary triples).** Each of its observed texts is reached by about 40 ON-table entries (41 for most, 40 for some), and by header slots 1 and 3. Reach is saturated, so it says nothing about specificity. This follows from the walk, which takes every arm and every table entry, not from a dispatch.

## Limits

- **IF_* semantics and operand roles are hypotheses.** A different reading of IF_* or of AND's destination would change the walks. Neither was varied (no sensitivity run in the pre-registered rule).
- **The base 0x98FE is conditional.** Targets that fail the instruction-start check are refused, so some real paths may be cut (none were cut on the handler walks used here; every ON entry of ECL1/18 resolved).
- **Walks over-approximate.** Both arms of every conditional and every table entry are followed. A reached string is not a string the game shows for that cell.
- **Menu items and prompts** are outside the primary rule. A post-hoc variant including them does not change the result.
- **Blocks past a decode stop** are not walked (ECL3/0, ECL2/20 end inside a truncated operand, ECL1/18 stops at `0xFF`). Dispatch beyond the stop is unknown.
- **Few independent triples.** Six scoreable triples are three observations, one of them a single menu. No threshold of the rule can be met with this set.

## Not established

- That the AND's destination is operand 2, and that the overwrite and read-only sets are correct.
- That IF_* arms are i+1 and i+2.
- That the base 0x98FE is the runtime jump base.
- That any cell reaches the ECL1/18 dispatch, or any ECL2/20 or ECL3 dispatch at all (ECL2/20 and ECL3 have no selector on their AND destination under this rule).
- That a cross-block variable links ECL1/18's `[0x6E79]` to ECL3's selectors on `[0x6E79]` (a lead only; not tested).
- That the ECL3/8 `0x012B` ON_GOSUB is a cell dispatch, or that its index is `b` minus 154.
- The GEO-to-ECL block pairing beyond the text presence check.
- FRUA events, a module, runtime reachability, or playability.

## Not done

- **`table.json` is not emitted.** It is emitted only when the verdict is "supported" or "partly useful". The verdict is inconclusive, and the rule's own labels do not include "partly useful". The only scoreable block (ECL1/18) covers 3 observations, and the rule misses the one that is not a PRINT string.
- No other Gold Box title is used as evidence. The GoldBox corpus was not read.
- No shared file was edited.

## Reproduce

```sh
python tools/por_ecl_cell_dispatch.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-cell-dispatch
python -m pytest tests/test_por_ecl_cell_dispatch.py -q -p no:cacheprovider
```

Output folders are refused inside the install and, inside the repository, must be under `data/`. Both output files hold retail text and stay git-ignored. The install is read only; its ECL files are hashed before and after the run.

## Files

- `tools/por_ecl_cell_dispatch.py` (new)
- `tests/test_por_ecl_cell_dispatch.py` (new)
- `docs/por-ecl-cell-dispatch.md` (new)
- `data/work/por-ecl-cell-dispatch/por_ecl_cell_dispatch.{json,md}` (git-ignored output)

## Found and not fixed

- A bug in the tool (an out-of-range table index raised `IndexError` in the scorer) was found by the new tests and fixed before the final run. No recorded number changed, because the only out-of-range values sit in unscoreable blocks.
- `tools/por_newphlan_events.py` and `tools/por_text_gate.default_ecl` still map GEO3/0 to ECL3/0 for all values (the newphlan doc records this). Not touched.
