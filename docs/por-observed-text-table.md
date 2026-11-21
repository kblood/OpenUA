# Observed text table, independent re-derivation (T2.25)

Status: DERIVED TABLE, labels: hypothesis. `playable: false`. Date: 2026-11-20.
Tool: [`tools/por_observed_text_table.py`](../tools/por_observed_text_table.py). Test: `tests/test_por_observed_text_table.py`. Output (git-ignored): `data/work/por-observed-text-table/observed-text-table.json` and `.md`.

This note re-derives section 3.1 of [`por-event-conversion-options.md`](por-event-conversion-options.md) from the files on disk. It does not edit that note or the plan. The plane-2 value of each cell comes from the retail GEO block, not from the `plane2=N` text in the run record.

## Question

Does the 19-value table reproduce when the join is redone from the run folders, the text-gate output and the install's GEO block, and does every number the doc states agree?

## Result

- **Reproduced:** 19 plane-2 values with a specific string in GEO2/20. 86 specific-string walks in the same block. Value 149 is generic-only (13 walks). Values 140 and 143 have no ok cell. The census (158 nonzero, 98 zero, per-value counts) and the walk counts per value match the doc. Value 147 is a conflict under the doc's rule. The note's `plane2=N` agrees with the GEO byte in all 143 records read with `--with-oos` (115 without it).
- **Reproduced only with the out-of-sample run:** the 113 walks (86 + 27). The 27 come from `ev-oos-ceiling`, all in other blocks. They are not in the same-block table.
- **Three discrepancies** (listed below): the conflict set under the task's literal exclusion rule, and two disagreements on the thin list.

Command that produced the numbers (19 checks, 3 mismatches):

    python -I tools/por_observed_text_table.py --install "<install folder>" --with-oos

Without `--with-oos` the same run reports 5 mismatches: the three above plus the 113 check and the other-block per-value check, both of which need the out-of-sample run.

## Method

- **Runs and gates.** `ev-reload1` and `ev-reload2` (GEO2/20) with `gate-reload12/text-gate.json`. `ev-geo2-9` (GEO2/9) with `gate-geo2-9-9-9/text-gate.json`, the gate run with ECL2/9, the same block. `--with-oos` adds `ev-oos-ceiling` with `gate-oos-ecl2/text-gate.json`, as cross-block evidence only.
- **Gate read directly.** The tool reads the gate's JSON (`cells[].exact_strings`) rather than re-running `tools/por_text_gate.py`. This checks the join and the table arithmetic. It does not re-check the RAM comparison, which the gate did.
- **Join.** Each `ok` record is matched to its gate cell by `(run, index)`. The gate cell's block, x, y and facing must equal the record's. No join was refused.
- **Plane 2.** Read from the install's `GEO2.DAX` (POOLRAD) through `tools/por_map.py`: `parse_dax`, `select_block`, `rle_decode`, `decode_gen1_geo`, then `planes[2]` at index `y * 16 + x`. The record's `plane2=N` is compared, not used.
- **Same block only.** A gate cell feeds the table only when its ECL block is `ECL<n>.DAX/<id>` for its GEO block `GEO<n>.DAX/<id>`.
- **Strings.** The gate's `exact_strings` for each cell. Two rules, computed side by side:
  - *literal* (the task's rule): only the PRESS prompt is excluded.
  - *doc*: PRESS and `(WHAT DO YOU DO?)` are both excluded (the doc's own method).
- **Status per value.** `specific` (at least one specific string in an ok cell), `generic-only` (ok cells, PRESS only), `no-ok-cell`, `no-string` (ok cells with no gate string at all).
- **Conflict.** More than one distinct specific string across a value's ok cells. `within_cell_conflict` marks the case where the strings sit in one cell.
- **Thin.** Fewer than 3 specific-string ok cells, with at least one.

## Table: GEO2/20, same block, literal rule

| Value | GEO cells | ok cells | specific cells | string (40-char prefix, cells) | runs | facings | conflict | thin | status |
| ---: | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- |
| 17 | 1 | 1 | 1 | YOU ARE JUST NORTH OF THE ENTRY TO THE O (1) | reload1 | 4 | no | yes | specific |
| 128 | 16 | 16 | 16 | YOU HAVE ENTERED THE MONSTER-CRAWLING SL (16) | reload2 | 0, 2, 4, 6 | no | no | specific |
| 129 | 6 | 6 | 6 | SEVERAL ORCS ARE ARGUING OVER SOME PAPER (6) | reload1 | 0, 2, 4 | no | no | specific |
| 130 | 4 | 4 | 4 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING  (4) | reload1 | 0, 2, 4 | no | no | specific |
| 131 | 6 | 6 | 6 | (WHAT DO YOU DO?) (6) [WHAT prompt]; YOU BURST INTO AN ELEGANTLY PANELLED ROO (6) | reload1 | 0, 2, 4 | yes | no | specific |
| 132 | 4 | 4 | 4 | THE ROOM IS DIRTY AND HAS A STRONG AND U (4) | reload1 | 0, 2, 4 | no | no | specific |
| 133 | 2 | 2 | 2 | YOU HAVE ENTERED A VERY UNCLEAN STABLE.  (2) | reload1 | 2, 6 | no | yes | specific |
| 134 | 4 | 4 | 4 | YOU INTERRUPT SOME FEEDING KOBOLDS. (4) | reload1 | 0, 2, 4 | no | no | specific |
| 135 | 9 | 9 | 9 | YOU WANDER IN THE OLD HEMP MARKET.  MONS (9) | reload2 | 0, 2, 4 | no | no | specific |
| 136 | 1 | 1 | 1 | (WHAT DO YOU DO?) (1) [WHAT prompt]; SEATED AT A TABLE IS A RAGGED OLD WOMAN. (1) | reload2 | 4 | yes | yes | specific |
| 137 | 2 | 2 | 2 | A LARGE ORC RAISES HIS HEAD AND SNARLS,  (2) | reload1 | 2, 6 | no | yes | specific |
| 138 | 2 | 2 | 2 | SOME HOBGOBLINS ARE ARGUING OVER A PILE  (2) | reload1 | 0, 4 | no | yes | specific |
| 139 | 1 | 1 | 1 | YOU HAVE ENTERED A SMALL STORAGE ROOM. (1) | reload2 | 4 | no | yes | specific |
| 140 | 1 | 0 | 0 | none (its one record is abnormal-stuck) | - | - | no | no | no-ok-cell |
| 141 | 3 | 2 | 2 | GUARDS RUN TO INTERCEPT YOU. (2) | reload1 | 0 | no | yes | specific |
| 142 | 1 | 1 | 1 | YOU INTRUDE ON A GATHERING OF MONSTER LE (1) | reload2 | 2 | no | yes | specific |
| 143 | 2 | 0 | 0 | none (both records abnormal-stuck) | - | - | no | no | no-ok-cell |
| 144 | 6 | 6 | 6 | THIS LARGE ROOM IS APPARENTLY EMPTY. (6) | reload1 | 0, 2, 4 | no | no | specific |
| 146 | 72 | 17 | 17 | YOU HAVE ENTERED THE MYSTERIOUS BUILDING (17) | reload2 | 0, 2, 6 | no | no | specific |
| 147 | 1 | 1 | 1 | A MAN HURRIES FORWARD. 'I AM SORRY, NOBL (1); I AM SORRY, BUT I HAVE NOTHING TO SELL N (1) | reload2 | 2 | yes | yes | specific |
| 148 | 1 | 1 | 1 | SOME MONSTERS ARE TOSSING A SACK OF GRAI (1) | reload1 | 4 | no | yes | specific |
| 149 | 13 | 13 | 0 | PRESS prompt only (13) | reload2 | 0, 2, 4, 6 | no | no | generic-only |

Totals (computed here): 19 values with a specific string, 86 same-block specific walks, 13 generic-only walks (value 149), 99 ok walks in GEO2/20. Cells with a plane-2 value: 158 nonzero, 98 zero. The 19 values hold 142 cells.

The string column shows one string per value, except 131, 136 and 147. Value 131 and 136 each have a `(WHAT DO YOU DO?)` match in the same cell as the full text (see discrepancy D1). Value 147 has two different sentences in its one cell.

## Discrepancies with the doc

Each row states what the doc says, what this derivation gives, and the cause.

| # | Item | Doc | Computed | Cause and verdict |
| --- | --- | --- | --- | --- |
| D1 | Conflict values, literal rule (only PRESS excluded) | 147 only | 131, 136, 147 | `(WHAT DO YOU DO?)` is matched as its own string in cells 131 (6 cells) and 136 (1 cell), next to the full text in the same cell. The doc's rule excludes it, and then the computed set is [147], which matches. The doc's method is internally consistent. The task's literal rule is not the doc's rule. |
| D2 | Thin values | 17, 136, 139, 141, 142, 147, 148 | 17, 133, 136, 137, 138, 139, 141, 142, 147, 148 | Same under both rules. 133 and 138 have 2 same-block walks each and no other-block walk, and the doc's list omits them. The doc's own limit ("1 to 2 walks") also omits them. 137 has 2 same-block walks; the doc may count its 7 other-block walks, which the same-block rule excludes. Reading: the doc's thin list is wrong for 133 and 138 under its own stated rule. |
| D3 | Walked total "113" and the "other blocks" column | 113 walks; 86 in GEO2/20 and 27 in other blocks | 86 specific same-block walks in the three named folders; 113 only with `ev-oos-ceiling` added | The 27 are cross-block (GEO2/15, GEO3/14, GEO6/25, GEO7/22, GEO7/23, GEO8/13, GEO8/27, all under an ECL2/20 override). The doc's arithmetic holds, and the per-value other-block counts (128: 7, 129: 6, 130: 7, 137: 7) and the same-string claim reproduce. The doc mixes cross-block evidence into a table this derivation keeps same-block only. |

Matches (all as the doc states): 19 specific values; 149 generic-only with 13 walks; 140 and 143 no ok cell (their failed records are `abnormal-stuck`: reload1 #33 and #40 for 143, reload2 #5 for 140); census per value and 158/98 zero/nonzero; 147's double string under the doc's rule (reload2 cell #8); 141 with 2 ok GUARDS cells (plus the failed reload1 #27 record at the same value); the four values walked in other blocks gave the same string in every such walk (27 cross-block cells checked).

Other observations, not discrepancies:

- **GEO2/9 same block.** The `ev-geo2-9` run under its same-block gate (ECL2/9) has 11 ok cells and no exact string in any of them. The same 11 cells under the ECL2/20 override (`gate-geo2-9-9-20`) each match at least one exact string, 8 of them a specific one. That points at the ECL2/9 text not being what is shown on those cells. This is a hypothesis, not tested, and it is not part of the 19-value table.
- **Facing.** Several values were walked at more than one entry facing (128 at 0, 2, 4, 6). The same string appears at each facing. Facing was not a controlled variable, so this does not answer N5.
- **Repeats.** No cell and facing pair was walked twice in the same-block runs (99 ok walks, 99 distinct pairs). Repeat entry is untested.

## Limits

- **Exact-match rule.** A string counts only when the gate finds its whole decoded payload in changed RAM. A cell with no gate string is not evidence that the cell has no text. `no-string` cells are such cases.
- **Codec.** The 6-bit codec and framings are the gate's hypotheses, verified only for GEO2/20 (per the gate's own caveats).
- **Same block only** for the table. Cross-block walks are reported separately and only with `--with-oos`.
- **Facings** are recorded, not controlled.
- **Repeats** are not tested; none occur in these runs.
- **Scope.** Only GEO2/20 and GEO2/9 are walked in the named folders; the other-area census claims in the doc are not re-derived here.
- **Gate not re-run.** The join and table arithmetic are re-derived; the RAM comparison is not.
- No claim is made about what the engine does with the byte or the text. `playable: false`.
