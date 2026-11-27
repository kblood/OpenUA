# Observed-event count, 18 vs 19 (re-count, GEO2/20)

Status: RE-COUNT of existing outputs, not a new observation. Date: 2026-11-24. `playable: false`. `tier_c: not-run`. Labels: hypothesis (the recommendation), observed-only (the events).

Tools: [`tools/por_observed_events.py`](../tools/por_observed_events.py) (its `classify()` was called in memory over the table JSON; nothing was written) and [`tools/por_observed_text_table.py`](../tools/por_observed_text_table.py). Table: [`por-observed-text-table.md`](por-observed-text-table.md). Plan entries: T2.24 (19 expected), T2.25 (the 147 and fragment question), T4.7b (18 built).

## Question

The plan's T2.24 expects 19 message events. The T4.7b build has 18, because value 147 is dropped as a conflict. T2.25 says the 147 conflict holds only if the `(WHAT DO YOU DO?)` fragment is excluded, and then 131 and 136 are affected if it is counted. Which count holds, and under which rule?

## Result

| Counting rule | Events | Dropped values (reason) |
| --- | ---: | --- |
| Fragment excluded (the rule the tool ships and the doc uses; only PRESS and `(WHAT DO YOU DO?)` are generic) | **18** | 140, 143 (no ok cell), 147 (conflict), 149 (generic only) |
| Fragment counted (literal: only PRESS is generic) | **16** | 131, 136, 147 (conflict), 140, 143 (no ok cell), 149 (generic only) |

The 19 in T2.24 is the number of values that carry **any** specific string (the table's "19 values with a specific string"). It is the count before the conflict rule is applied. Neither rule gives 19: 147 is a conflict under both, because its two different sentences sit in one cell (reload2 cell #8).

### Values, text and status

Walk counts are same-block (GEO2/20) only. Thin means fewer than 3 specific-string ok walks.

| Value | Ok cells / cells | Text (first 40 characters) | Fragment excluded | Fragment counted |
| ---: | --- | --- | --- | --- |
| 17 | 1 / 1 | YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD. | convert (thin) | convert (thin) |
| 128 | 16 / 16 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS... | convert | convert |
| 129 | 6 / 6 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | convert | convert |
| 130 | 4 / 4 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING... | convert | convert |
| 131 | 6 / 6 | `(WHAT DO YOU DO?)` (6 cells) and YOU BURST INTO AN ELEGANTLY PANELLED ROO... (6 cells) | convert | **conflict** |
| 132 | 4 / 4 | THE ROOM IS DIRTY AND HAS A STRONG AND... | convert | convert |
| 133 | 2 / 2 | YOU HAVE ENTERED A VERY UNCLEAN STABLE. | convert (thin) | convert (thin) |
| 134 | 4 / 4 | YOU INTERRUPT SOME FEEDING KOBOLDS. | convert | convert |
| 135 | 9 / 9 | YOU WANDER IN THE OLD HEMP MARKET. MONS... | convert | convert |
| 136 | 1 / 1 | `(WHAT DO YOU DO?)` (1 cell) and SEATED AT A TABLE IS A RAGGED OLD WOMAN. (1 cell) | convert (thin) | **conflict** |
| 137 | 2 / 2 | A LARGE ORC RAISES HIS HEAD AND SNARLS... | convert (thin) | convert (thin) |
| 138 | 2 / 2 | SOME HOBGOBLINS ARE ARGUING OVER A PILE... | convert (thin) | convert (thin) |
| 139 | 1 / 1 | YOU HAVE ENTERED A SMALL STORAGE ROOM. | convert (thin) | convert (thin) |
| 140 | 0 / 1 | none (its one record is abnormal-stuck) | no ok cell | no ok cell |
| 141 | 2 / 3 | GUARDS RUN TO INTERCEPT YOU. | convert (thin) | convert (thin) |
| 142 | 1 / 1 | YOU INTRUDE ON A GATHERING OF MONSTER... | convert (thin) | convert (thin) |
| 143 | 0 / 2 | none (both records abnormal-stuck) | no ok cell | no ok cell |
| 144 | 6 / 6 | THIS LARGE ROOM IS APPARENTLY EMPTY. | convert | convert |
| 146 | 17 / 72 | YOU HAVE ENTERED THE MYSTERIOUS BUILDING... | convert | convert |
| 147 | 1 / 1 | A MAN HURRIES FORWARD. 'I AM SORRY, NOBLE...' and I AM SORRY, BUT I HAVE NOTHING TO SELL... (one cell) | **conflict** | **conflict** |
| 148 | 1 / 1 | SOME MONSTERS ARE TOSSING A SACK OF GRAIN... | convert (thin) | convert (thin) |
| 149 | 13 / 13 | PRESS prompt only | generic only | generic only |

The fragment is matched as its own string only in 131 and 136, and in both it sits in the same cells as the full text (6 of 6 and 1 of 1). Nothing else changes between the rules.

Cross-check: the events tool's shipped output (`data/work/por-observed-events/area2-b20/observed-events.json`, 18 events) lists the same 18 values as the fragment-excluded column.

## Recommendation (hypothesis; the choice is the user's)

**Adopt 18 (fragment excluded).** Reason: the `(WHAT DO YOU DO?)` string is a prompt, in the same class as the PRESS prompt, not a message. It appears only in cells where the scene text is also present, so it does not identify a different event; counting it turns 131 and 136 into conflicts that the scene text alone does not have. The PRESS prompt is already excluded under the literal rule, so excluding a second prompt is the same kind of decision.

This is a hypothesis: the prompt reading is supported only by the co-occurrence (all 7 cells of 131 and 136 also carry the scene text). Nothing outside the tables tests what the engine shows.

What would change the answer: if the user decides the fragment is a message, the event count is 16 and 131 and 136 need a decision (their loss-report lines, and whether the fragment is kept as an extra event). Under neither rule does 147 convert; its two sentences are in one cell, so the conflict is not a fragment question and 147 stays out until its text is settled.

## Gap: the events tool has no switch for the counting rule

`tools/por_observed_events.py` reads the rule from each string's `generic_prompt` flag in the table JSON (`specific_strings()`). The table tool writes `generic_prompt: true` only for the `(WHAT DO YOU DO?)` string (`s == WHAT` in `por_observed_text_table.py`). PRESS is never in a value's `strings` list (it is counted separately as `generic_prompt_cells`), so it is excluded by omission. The table JSON therefore carries the fragment-excluded rule, and the events tool has no option to build the literal rule. The 16 above is a simulation: the flag of the fragment was set to false in memory, then `classify()` was called. Nothing was written, and the tools were not changed.

## Re-run status

The requested re-runs were **not** made. The retail POOLRAD install is not in this checkout: `data/work/por-geo-run/POOLRAD` does not exist, `OPENUA_POR_INSTALL` is unset, and `data/` holds only the README and `work/`. Both tools read the install (plane-2 values from `GEO2.DAX`), so neither can run. No folder was created under `data/work/por-event-count-2026-11-24/`. Tier A is therefore not re-checked here. The existing Tier A result (14 checks, pass) is the one recorded in [`por-observed-events.md`](por-observed-events.md), from an earlier run.

## Limits

- Offline only; no emulator, no DOSBox-X, no retail file read.
- Counts are from `observed-text-table.json` (the existing output) and the events tool's `classify()` on it. The RAM comparison of the gate is not re-run, as the table note says.
- Thin values are kept and flagged, as in T4.7b. Under the literal rule, thin count drops to 8 because 136 is removed.
- The reason 147 has two sentences in one cell is not established. It may be two messages shown in turn or a stale cell.
- `playable: false`. No claim is made about what the engine displays.

## Update 2026-11-24: re-run with the install

Status: RE-RUN of the existing tools against the retail install, read only. `playable: false`, `tier_c: not-run`. Labels: observed-only (the events and the counts), hypothesis (the 18 vs 16 reading, as above). Nothing was written under the install and no emulator was used. The outputs are under `data/work/por-event-count-2026-11-24/` (git-ignored); each run has its own new folder.

INSTALL is `G:/Games/Pool of Radiance/POOLRAD`. Commands, run from the repo root:

```sh
python tools/por_observed_text_table.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-event-count-2026-11-24/table-run
python tools/por_observed_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --table data/work/por-event-count-2026-11-24/table-run/observed-text-table.json --start 15,4,6 --out data/work/por-event-count-2026-11-24/events-shared
python tools/por_observed_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --table data/work/por-event-count-2026-11-24/table-run/observed-text-table.json --sharing per-cell --start 15,4,6 --out data/work/por-event-count-2026-11-24/events-per-cell
python tools/por_observed_text_table.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-event-count-2026-11-24/table-run-with-oos --with-oos
```

The fragment-counted variant (16) was computed in memory, with no tool changed and no file written: `por_observed_events.load_table()` read the table JSON from `table-run`, the `generic_prompt` flag was cleared on the two `(WHAT DO YOU DO?)` strings (values 131 and 136), and `classify()` was called on all 22 values. The script was passed on stdin to `python -I`.

The tests were run with the install variable set for that command only: `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python -m pytest tests/test_por_observed_events.py tests/test_por_observed_text_table.py tests/test_por_notes_index.py -q --no-header -p no:cacheprovider`.

### Observed numbers against the earlier figures

| Quantity | Earlier figure (source) | Observed 2026-11-24 | Same? |
| --- | --- | --- | --- |
| Shared mode: events | 18 (`por-conversion-summary.md`, `por-observed-events.md`) | 18 | yes |
| Shared mode: cells hooked | 141 of 158 nonzero (`por-observed-events.md`) | 141 of 158 | yes |
| Shared mode: Tier A | pass | pass, 16 checks listed | result yes; check count differs (below) |
| Shared mode: thin events kept | 9 (`por-observed-events.md`, thin list) | 9 (17, 133, 136, 137, 138, 139, 141, 142, 148) | yes |
| Shared mode: event values | 18 values (shipped `data/work/por-observed-events/area2-b20/`) | identical 18-value set (checked by value) | yes |
| Shared mode: not converted | 17 cells (conflict 1 value, generic-only 13 cells, no ok cell 3 cells) | 17 cells, the same reasons | yes |
| Per-cell mode: events | 100 (`por-conversion-summary.md`, `por-observed-events.md`) | 100 | yes |
| Per-cell mode: cells hooked | 100 of 141 eligible (`por-observed-events.md`) | 100 of 141 (41 cells unhooked by the 100-slot cap) | yes |
| Per-cell mode: Tier A | pass, "All 14 checks pass" | pass, 16 checks listed | result yes; check count differs (below) |
| Fragment counted | 16 (`por-event-count.md`, simulated) | 16 (conflicts 131, 136, 147; no ok cell 140, 143; generic-only 149) | yes |
| Fragment counted: thin events | 8 (`por-event-count.md`, "thin count drops to 8") | 8 (17, 133, 137, 138, 139, 141, 142, 148) | yes, derived from the table, not a tool output |
| Table: nonzero and zero cells | 158 and 98 (`por-observed-text-table.md`) | 158 and 98 | yes |
| Table: checks with `--with-oos` | 19 checks, 3 mismatches (`por-observed-text-table.md`) | 19 checks, 3 mismatches | yes |
| Table: checks without `--with-oos` | 5 mismatches (`por-observed-text-table.md`) | 19 checks, 5 mismatches | yes |

### Differences, stated plainly

1. **Tier A check count: 16, not 14.** Both modes report `tier-a: pass`, but the events JSON lists 16 checks. The earlier notes say 14. The 16 include `start-readback` and `base-start-readback`, the two start checks that `por-observed-events.md` says were added later. I did not reconstruct the older 14-check run, so this is inferred from the check names, not confirmed against the old output. The earlier notes should say 16 for the current tool.
2. **The table's mismatch count depends on `--with-oos`.** Run without it, the table tool reports 5 mismatches of 19, not the 3 that `por-observed-text-table.md` quotes. The doc does say this, so it is not a new finding. It is recorded here because the task's command omits the flag.
3. **The re-run is now possible.** The earlier section "Re-run status" said the install was absent. It is present at the path the task gives, and the tests found it without any change.

Nothing else differs. The 18 vs 16 question is unchanged: the table's own rule gives 18, and the literal rule gives 16 with 131 and 136 as conflicts. The re-run does not decide which rule is right; that stays the user's choice, as the recommendation above says.

### Tests

`126 passed in 17.48s`, with no skips, across `tests/test_por_observed_events.py`, `tests/test_por_observed_text_table.py` and `tests/test_por_notes_index.py`. The events tests look for the install at `G:/Games/Pool of Radiance` directly and read the existing table under `data/work/por-observed-text-table/`, so they run without the variable. The text-table tests read `POR_INSTALL`, not `OPENUA_POR_INSTALL`, and default to the same parent folder; the variable set for the run did not change their result.
