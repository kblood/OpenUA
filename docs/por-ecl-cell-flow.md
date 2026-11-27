Status: **supported-one-block** (block ECL2/20 only, by the pre-registered rule; not blind, and not evidence for the index mapping: a constant predictor scores the same, see Post-hoc). `playable: false`, `accepted: false`, `runtime_verified: false`.

# Pool of Radiance ECL cell flow: plane-2 byte to handler (T12.22, hypothesis H-F)

Tool: `tools/por_ecl_cell_flow.py` (new). Tests: `tests/test_por_ecl_cell_flow.py` (new). Output (git-ignored): `data/work/por-ecl-cell-flow/predictions.json` and `predictions.sha256` (Stage A), `score.json` and `score.md` (Stage B).

---

## Question

[`por-ecl-cell-dispatch.md`](por-ecl-cell-dispatch.md) (T12.19, H-T) tested one rule for how a cell's plane-2 byte `b` reaches its handler: table entry `b & 0x7F`. It was inconclusive (2 of 6 scoreable triples hit), and its selector was chosen by hand. H-F asks the same question in two steps:

1. **Static trace.** From the AND that reads plane-2 word `0xC04F`, which ON_GOTO/ON_GOSUB selects the handler, and what function maps the byte to the table index?
2. **Predict and score.** From that function, predict the handler text for each plane-2 value, then score the predictions against strings observed on the original game.

## Stage A rule (pre-registered; written before Stage B ran)

The rule is in the tool docstring, verbatim. Summary:

- **A1 Decode.** Recursive traversal from the five header entry vectors (`vaddr - 0x98FE` mod 65536; the header is 22 bytes) and all branch targets. Spec-menus framing. IF_* has both arms.
- **A2 Qualifying AND.** Operands 0 and 1 are {address word `0xC04F`, literal `0x7F`}. The destination is operand 2.
- **A3 Simulation.** Breadth-first walk from each qualifying AND, for each plane-2 byte `b`. `b` is seeded into `[0xC04F]` as tainted. Taint is data **or control**: a branch on a tainted compare taints every later write on its path. A tainted ON_GOTO/ON_GOSUB selector is a dispatch event. The IF rule takes arm `i+1` when the condition holds and `i+2` otherwise.
- **A4 Outcome.** Any unresolved event gives UNRESOLVED (strict). One distinct dispatch gives DISPATCH. Several give AMBIGUOUS. Out-of-range or exit gives NO-HANDLER.
- **A5 Function.** Over `V = 0..127`, the outcome gives an explicit function value to index. Form: identity, constant offset, or other. Mask invariance is checked on the paired GEO values with `b >= 128`.
- **A6 Predictions.** Per table entry: the PRINT strings reached (every arm, every ON entry, stack model) and the straight fall-through first string. Pairing (hypothesis): `ECL<n>/<id>` with `GEO<n>/<id>`.
- **A7 Variants.** A is the main reading (destination = operand 2, IF taken arm `i+1`). B writes the AND's result in place to `[0xC04F]`. C swaps the IF arms. Only A decides the verdict.

## Stage B rule (pre-registered)

- **B1** Observed triples come from `tools/por_ecl_cell_dispatch.build_triples`, on the same sources and exclusion list. Value 135 (GEO3/0) is a partial observation and sits outside the verdict.
- **B2** Scoreable: the block is predicted DISPATCH or NO-HANDLER for the value. AMBIGUOUS or UNRESOLVED is unscoreable.
- **B3** Hit: the observed text is among the strings reached from the predicted entry. NO-HANDLER is a scored miss. `k = b & 0x7F`.
- **B4** First string matches the straight fall-through first string. Specificity is the number of other entries of the same table that reach the text.
- **B5** Controls on the same triples: index `k+1`, `k-1`, cyclic shift `k -> (k + N//2) mod N`, with `N` the table count.
- **B6 Verdict** (primary variant A):
  - `supported`: hits >= 90 % of scoreable, >= 5 distinct values over >= 2 blocks, and every control <= 30 %.
  - `supported-one-block`: in one block, hits >= 90 %, >= 10 distinct values, and every control <= 30 %.
  - `contradicted`: hits <= 30 % on >= 5 scoreable triples.
  - `inconclusive`: otherwise, including zero scoreable.
- **B7** Held-out: each paired GEO value predicted DISPATCH with reached strings, and with no specific observed triple for that block and value. Listed with cells.
- **B8** Variants B and C are scored and reported. They do not change the verdict.

## Honesty about blindness

The observed triples existed before this rule was written. They are in earlier notes, which the author has read (see [`por-ecl-cell-dispatch.md`](por-ecl-cell-dispatch.md)). **This test is therefore not blind.** The Stage A rule was chosen from ECL instruction structure, not from scores.

Stage A went through four iterations, all before any Stage B run and all on ECL structure only. No score existed, and no observed text was consulted. The iterations are recorded in the docstring. (1) Data-only taint missed the ECL2/20 counter search, because the counter is incremented on the path and so depends on V through control; fixed by control taint. (2) An over-approximating walk through untainted unknown ONs ran too long (state explosion) and was reverted, so the rule stays strict. (3) The derivation trace became the longest dispatch path, so a loop shows. (4) Values are computed for V = 0..127 and the paired GEO values only, with a state cap of 5000. The predictions file that was scored is the output of the final code, and it reproduces byte for byte.

---

## Stage A result: the derived selection, per block

Stage A ran once on the install (ECL and GEO only). `predictions.json` SHA-256 **`fffabf5f6234c8c3e46257c2aa3431fdf28e9e2a54baee3b4824f3e4a6fca597`** (sidecar `predictions.sha256`). Two runs are byte-identical, and a third run on the final code reproduces the scored file. Offsets are block offsets (base `0x98FE`, conditional).

Decode: 29 ECL blocks. Recursive traversal found no overlapping instructions in any block. Decode problems: ECL7/17 has one decode error, and ECL3/11 has one target problem. The other blocks have none.

### Blocks with a dispatch (variant A, the main reading)

| block | qualifying AND (dest) | ON selector and count | selection function, V = b & 0x7F | pattern | status |
|---|---|---|---|---|---|
| ECL1/18 | `0x01B9` (`[0x6E79]`) | ON_GOTO `[0x6E79]` at `0x01C2`, 12 | `index = V` for V 0..11; V >= 12 out of range | direct | resolved |
| ECL2/20 | `0x0089` (`[0x6E82]`); `0x006D` (`[0x6E82]`, exits at once) | ON_GOTO `[0x9800]` at `0x00CB`, 21 | `index = V` for V 0..20; V = 21 out of range; V >= 22 exit | bounded search: `SAVE 0 -> [0x9800]` at `0x00A4`; `COMPARE [0x9800],[0x6E82]` at `0x00AA`, `IF_EQ` to GOTO `0x00CB`; `COMPARE [0x9800],20` at `0x00B6`, `IF_GT` to EXIT; `ADD 1` at `0x00BE` | resolved |
| ECL3/14 | `0x008A` (`[0x6E7F]`) | ON_GOTO `[0x6E7F]` at `0x0093`, 21 | `index = V` for V 0..20 | direct | resolved |
| ECL4/2 | `0x00AB` (`[0x6E82]`) | ON_GOTO `[0x6E82]` at `0x00B8`, 25 | `index = V` for V 0..24 | direct | resolved |
| ECL4/10 | `0x0064`, `0x00AC` (`[0x6E82]`) | ON_GOTO `[0x9800]` at `0x00E4`, 30 | `index = V` for V 0..29 | bounded search: SAVE 0 at `0x00BD`; bound 29 at `0x00CF`; ADD 1 at `0x00D7` | resolved |
| ECL4/21 | `0x009A`, `0x00AB` (`[0x6E82]`) | ON_GOTO `[0x9800]` at `0x00E8`, 20 | `index = V` for V 0..19 | bounded search: SAVE 0 at `0x00C1`; bound 19 at `0x00D3`; ADD 1 at `0x00DB` | resolved |
| ECL6/25 | `0x0C19` (`[0x6E82]`) | ON_GOTO `[0x6E82]` at `0x0C22`, 15 | `index = V` for V 0..14 | direct | resolved |
| ECL6/28 | `0x00A4` (`[0x6E7F]`) | ON_GOTO `[0x6E7F]` at `0x00AD`, 6 | `index = V` for V 0..5 | direct | resolved |
| ECL7/26 | `0x0C94` (`[0x6E82]`) | ON_GOTO `[0x6E82]` at `0x0C9D`, 11 | `index = V` for V 0..10 | direct | resolved |
| ECL8/13 | `0x005D` (`[0x6E79]`) | ON_GOTO `[0x6E79]` at `0x0066`, 29 | `index = V` for V 0..28 | direct | resolved |
| ECL8/27 | `0x09FE` (`[0x6E82]`) | ON_GOTO `[0x6E82]` at `0x0A07`, 18 | `index = V` for V 0..17 | direct | resolved |

Every resolved block has mask invariance (`f(b) = f(b & 0x7F)`, checked on the paired GEO values with b >= 128), and the form is the identity. Values beyond the table are no-handler (out of range, or an EXIT from the bound).

### Blocks not resolved under the strict rule

| block | reason |
|---|---|
| ECL1/24 | partial. The AND at `0x00BA` reaches two dispatch tables for V = 3 (ON at `0x00D4` and at `0x0ADC`), so the outcome is ambiguous. |
| ECL6/1 | partial. The AND at `0x00D0` reaches two dispatch outcomes for some V. |
| ECL3/11, ECL7/17 | partial. An ON with an unknown, V-independent selector is reached. |
| ECL3/0 | unresolved. The AND at `0x0067` reaches an untainted, unknown ON at `0x00DA` (`[0x6E79]`). The other AND (`0x00F9`) does dispatch V = 3 to a table at `0x024E`, but the union over both ANDs is unresolved by the rule. |
| ECL3/8, ECL5/7, ECL8/16, ECL8/29 | unresolved (unknown selector; ECL8/29 also hits the state cap). |

Pairing (hypothesis): `ECL<n>/<id>` with `GEO<n>/<id>`. **GEO3/8 does not exist**, so ECL3/8 has no paired plane-2 values. Its two observed values (155, 156) are reported as `value-not-predicted`.

---

## Stage B result (pre-registered verdict)

Observed triples: `tools/por_ecl_cell_dispatch.build_triples` on the same three sources and exclusion list. Their SHA-256 values are in `score.json`. There are 32 triples in all:

- 26 primary scoreable;
- 2 primary unscoreable (ECL3/0 values 25 and 26: unresolved);
- 2 primary `value-not-predicted` (ECL3/8 values 155 and 156);
- 2 partial (value 135 in ECL3/0: unresolved; outside the verdict).

14 rows are excluded for the same reasons as the cell-dispatch check.

| block | scoreable | hits | distinct values | index+1 hits | index-1 hits | cyclic-shift hits | first string matches |
|---|---:|---:|---:|---:|---:|---:|---:|
| ECL1/18 | 6 | 2 | 3 | 0 | 0 | 0 | 2 |
| ECL2/20 | 20 | 20 | 19 | 4 (20 %) | 6 (30 %) | 6 (30 %) | 1 |
| **all** | **26** | **22 (84.6 %)** | **21, over 2 blocks** | 4 (15.4 %) | 6 (23.1 %) | 6 (23.1 %) | 3 |

**Verdict (variant A, pre-registered thresholds): `supported-one-block`**, block ECL2/20.

- Not `supported`: 84.6 % is below 90 % overall.
- `supported-one-block` holds for ECL2/20: 20 of 20 hits (100 %), 19 distinct values, and every control at or below 30 %. Index-1 and cyclic shift sit exactly at 30 %, which the rule allows.

### Other variants (reported, not the verdict)

- **B, destination written in place:** 0 scoreable, `inconclusive`. Every block's ON reads a word that the in-place write never sets.
- **C, IF arms swapped:** 21 of 26 hits, `supported-one-block` (ECL2/20). Under C all 147 dispatching values of ECL2/20 predict the same entry (`0x01A7`, entry 0); the other 2 are no-handler. So C is one constant handler, and the data cannot reject it.

---

## Post-hoc (descriptive; never changes the verdict)

**The ECL2/20 hits do not discriminate the mapping.** Five of its 21 entries (indices 0, 3, 8, 18, 19) reach the same 64-string region. That region contains the single string of every small entry and every observed ECL2/20 text.

| check (ECL2/20, 20 scoreable triples) | hits |
|---|---:|
| predicted mapping A (`index = V`) | 20 / 20 |
| constant predictor: always entry 0 | 20 / 20 |
| constant predictor: always entry 3, 8, 18 or 19 | 20 / 20 each |

So the block verdict is reproduced by a predictor that ignores the cell value. The per-reach breakdown (primary variant, all blocks):

| reach of the predicted entry | scoreable | hits | note |
|---|---:|---:|---|
| small (1 to 4 strings) | 16 | 16 | 14 ECL2/20, 2 ECL1/18 |
| middle (5 to 31) | 4 | 0 | ECL1/18, the 128 menu |
| saturated (32+) | 6 | 6 | ECL2/20, entries 0, 3, 8, 18, 19; shared region |

Variant C gets 19 of its 21 hits through the saturated entry. Variant A gets 6 of its 22 hits that way.

**Implication.** Under the rule as written, reach counts as a hit whether or not the entry is specific. The specificity column (4 to 5 other entries reaching each observed text) shows the rule cannot separate entries here. A later rule would need to exclude saturated entries, or require the mapping to beat the best constant predictor. That idea is **not applied** and carries no verdict.

**Held-out predictions.** 170 values in the paired GEO blocks are predicted DISPATCH with reached strings, and have no specific observed text in any source:

- by block: ECL4/10 (26), ECL8/13 (26), ECL4/2 (25), ECL3/14 (20), ECL4/21 (17), ECL8/27 (17), ECL6/25 (14), ECL7/26 (10), ECL1/18 (7), ECL6/28 (5), ECL2/20 (3);
- by reach: 116 have reach 1 to 4, 46 have reach 5 to 31, and 8 have reach 32 or more (a shared region, so not checkable as a specific prediction).

Each row in `score.json` (`held_out`) lists block, value, GEO cells, index, entry, and every predicted text. The md shows the first text. These are the values to check live later.

---

## Limits

- **Not blind.** The observed triples were known before the rule (see Honesty above).
- **The walk over-approximates.** A reached string is not a string the game shows for that cell. Saturation (above) makes that concrete.
- **Operand roles and IF arms are hypotheses.** Variants B and C test the two that matter most. The other operators (SAVE, ADD, COMPARE, the IF family) follow the usual reading and are not varied.
- **The index base (0-based) and out-of-range fall-through are not established.** Out-of-range is scored as a miss; the controls cover off-by-one readings.
- **The pairing `ECL n/id` with `GEO n/id` is a hypothesis.** ECL3/8 has no GEO3/8. The newphlan triples for values 155 and 156 sit in ECL3/8, and the text check passes, but the pairing is unconfirmed.
- **The variable `[0xC04F]` is the plane-2 byte** only by the earlier var-refs chain ([`por-ecl-var-refs.md`](por-ecl-var-refs.md), T2.17), not by a runtime observation here.
- **Static only.** No emulator, no game run, no FRUA event, module or playability. `playable: false`.

## Not established

- That the AND's destination is operand 2 (variant A) rather than in place (variant B).
- That the IF taken arm is `i+1` when the condition holds (variant C tests the reverse).
- That `ON_GOTO` is 0-based, and that the out-of-range case does not dispatch.
- That the GEO-to-ECL block pairing holds beyond the text presence check.
- That any cell reaches a dispatch at run time, or which AND is the cell entry (ECL3/0 has two).
- That the mapping, rather than a constant entry, is what the game shows. The post-hoc baseline shows the observed ECL2/20 texts do not separate them.

## Not done

- No shared file was edited (`docs/por-conversion-plan.md`, `tools/README.md`, `docs/por-tools-overview.md`, `docs/por-notes-index.md`, `docs/por-evidence-status.md`, and the four `por_game_module`, `por_encounter_events`, `por_slice_build`, `por_slice_route` tools).
- No other Gold Box title is used as evidence.
- No commit or push.

## Tests

`python -m pytest tests/test_por_ecl_cell_flow.py -q -p no:cacheprovider`

- Without `OPENUA_POR_INSTALL`: **24 passed, 4 skipped**.
- With `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`: **28 passed**.

Synthetic blocks cover: direct selector (identity and the 0x7F mask), copied selector, bounded counter search, the IF-arm swap, overwritten variable, unknown tainted selector, no AND, the in-place variant, ambiguous dispatch, decode refusal, the walk over GOSUB and RETURN, the Stage B threshold boundaries, a non-primary row kept outside the verdict, stage separation (predict has no observed parameter, and `--observed-dir` on predict is refused), refusal of a changed predictions file or of a missing recorded hash, and output refused inside the install or beside foreign files. Real-install tests: two predict runs are byte-identical, the install is unchanged, output inside the install is refused, the known structure holds (ECL1/18 identity, ECL2/20 bounded search), and the sidecar hash matches the file.

## Reproduce

```sh
python tools/por_ecl_cell_flow.py predict --install "PATH/TO/POOLRAD" -o data/work/por-ecl-cell-flow
python tools/por_ecl_cell_flow.py score --install "PATH/TO/POOLRAD" --observed-dir data/work \
    --predictions data/work/por-ecl-cell-flow/predictions.json -o data/work/por-ecl-cell-flow
python -m pytest tests/test_por_ecl_cell_flow.py -q -p no:cacheprovider
```

## Files

- `tools/por_ecl_cell_flow.py` (new). Imports `por_ecl`, `por_map` and `por_ecl_cell_dispatch`, read only.
- `tests/test_por_ecl_cell_flow.py` (new).
- `docs/por-ecl-cell-flow.md` (new, this file).
- `data/work/por-ecl-cell-flow/predictions.json` and `predictions.sha256` (Stage A, git-ignored).
- `data/work/por-ecl-cell-flow/score.json` and `score.md` (Stage B, git-ignored).

## Found and not fixed

- Stage A went through four iterations on ECL structure, before any Stage B run. The first draft used data-only taint and missed the counter search. The iterations are in the docstring.
- The reach saturation of ECL2/20 entries 0, 3, 8, 18 and 19 makes the block's verdict non-discriminating. A fix would be a new pre-registration, not a change to this verdict.
- ECL3 blocks are unresolved under the strict union rule. A per-AND reading would resolve ECL3/0's `0x00F9` path, but that is a different rule and is not applied here.
- `tools/por_newphlan_events.py` and `tools/por_text_gate.default_ecl` map GEO3/0 to ECL3/0 for all values (noted in the cell-dispatch doc). Not touched.
