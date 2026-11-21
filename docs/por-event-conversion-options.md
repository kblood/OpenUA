# Pool of Radiance event conversion options (T2.24, M5 planning)

**Status: PLANNING, observation-based. `playable: false`.** Date: 2026-11-20. This is a planning doc. It writes no tool, changes no test data, does not edit [`por-conversion-plan.md`](por-conversion-plan.md) and promotes no module. Every number is cited to a note or a data file, or is marked **computed here** (my own join of files already on disk; method in section 2). Labels: `[live]` observed in the emulator, `[static]` read from retail bytes, `[census]` a count over the GEO or ECL data, `[target]` what the FRUA format and tools can hold, `[hypothesis]` not established.

## Question

Which conversion of the Pool of Radiance event data into FRUA should come next, given what is established and what is not? The current converters emit no events. `tools/por_to_frua.py` writes an empty ENCR chunk ("No event is written"). `tools/por_text_event.py` adds one message event on a cell the tool chose itself, and its docstring says the ECL trigger was not read ([`por-frua-target-mapping.md`](por-frua-target-mapping.md), [`por-conversion-plan.md`](por-conversion-plan.md) T4.5).

## Premise correction (read first)

The brief and the plan's T2.14 entry give five plane-2 values with observed text (128, 129, 130, 137, 141; 28 cells, [`por-event-dispatch-synthesis.md`](por-event-dispatch-synthesis.md) section 1). The per-cell runs already on disk show more:

- **19 plane-2 values in GEO2/20 carry a specific observed string**, from 113 walked cells that returned `ok` (86 in the GEO2/20 reload runs, 27 in the out-of-sample run on other blocks). Table in section 3.1. (computed here)
- Each of those 19 values gave one string in all its walked cells, except value 147 (one cell matched two strings). (computed here)
- Value 149 (13 walked cells) shows only the generic prompt "PRESS <RETURN> OR BUTTON TO CONTINUE". Values 140 and 143 have no `ok` cell. (computed here)
- Value 141 has **two `ok` reload cells** with the GUARDS text. The synthesis note (section 4, item 2) and the plan rest 141 on one `abnormal-stuck` record. (computed here)

Method (computed here): for `ev-reload1`, `ev-reload2` and `ev-oos-ceiling` (`data/work/por-text/<run>/events.json`), each record's `note` field carries `plane2=N`. Records with `status == ok` were joined by run and `index` to the cells of `data/work/por-text/gate-reload12/text-gate.json` and `gate-oos-ecl2/text-gate.json` (`exact_strings`, read as written by the gate). The generic prompts "PRESS..." and "(WHAT..." were excluded from the specific count. The join is not re-run through any tool, and it inherits the gate's exact-match rule and the unverified 6-bit codec. **Action for the orchestrator:** correct the T2.14 entry in the plan. This doc does not.

## Established

Each line gives its evidence class and its source.

- **E1 `[live]` plane-2 selects the event text.** With the ECL2/20 body loaded, the GEO plane-2 byte of the entered cell selects the event text. Plane-2 to text was one-to-one across 7 GEO blocks for the five values first observed (28 cells). Sources: [`por-conversion-plan.md`](por-conversion-plan.md) T2.14; [`por-event-dispatch-synthesis.md`](por-event-dispatch-synthesis.md) section 1.
- **E2 `[live]` the wider table (section 3.1).** 19 values, 113 walked cells. Four of the values (128, 129, 130, 137) were also walked in other blocks, and those blocks gave the same string. (computed here from the runs above; the notes give the five-value subset.)
- **E3 `[live]` two-cell poke.** On cells GEO6/25 (5,2) and GEO7/22 (15,15), both plane-2 130, poking the GEO-buffer plane-2 byte at `0x3DA10 + 0x200 + 16y + x` to 129 changed the event to the 129 text in both cells. Poking linear `0x1B4B1` to 129 did not. Two cells, two conditions. Source: [`por-conversion-plan.md`](por-conversion-plan.md) T2.22b.
- **E4 `[static]` buffer identity.** The far pointer at DGROUP `0x6A5C` names `0x3DA10`, and plane 2 equals `body[0x200 + 16y + x]` in 99 of 99 cells the probe did not write. The route from that buffer to the writers is inconclusive. Source: [`por-cell-buffer-check.md`](por-cell-buffer-check.md).
- **E5 `[live, two checks]` the embedded ECL body decides which script's text appears.** A save naming GEO2/9 showed ECL2/20 text (T3.5a). A save whose embedded body is ECL1/18 showed ECL1/18 text (T3.5d). T3.5a's overlay was not proven loaded. Source: [`por-conversion-plan.md`](por-conversion-plan.md) T3.5a, T3.5d.
- **E6 `[static, census]` strings are inline operands.** Strings are 0x80 operands of PRINT and PRINTCLEAR, and of menus. The spec-menus framing is supported by menu counts (126 menus, 117 with entries equal to items at ON_GOTO adjacency) but not proven ([`por-ecl-menu-dispatch.md`](por-ecl-menu-dispatch.md); plan T5.1). The M3 gate is met for ECL2/20: 22 strings reproduced on screen, 21 whole, 2 of them generic prompts ([`por-conversion-plan.md`](por-conversion-plan.md) T3.4).
- **E7 `[target]` what FRUA can hold.** A message event is type 2, with up to five STRG text ids, written by `geo.Geo.set_message` (`tools/por_text_event.py` docstring). The cell hook is cell byte 4 = event index + 1 (`tools/dsn.py` `_hook`, `tools/geo.py` `cell_special`). ENCR has 100 slots of 20 bytes (`tools/geo.py` lines 37-38). STRG has 400 slots and 6,762 bytes (`tools/geo.py` lines 652-745, 807-810; [`por-frua-target-mapping.md`](por-frua-target-mapping.md)). A message is capped at 337 characters (`tools/por_ecl_to_frua_events.py` line 85). The default condition is "always", and the event fires on every entry ([`tools/por_text_event.py`](../tools/por_text_event.py) docstring).
- **E8 `[static]` engine side.** The Mac-derived engine source has a message/text event handler (`l4d26`, `src/engine/boot.c`, declared near line 4534) and loads ENCR and STRG (`src/engine/boot.c` near lines 1342-1345). Whether a design's message event runs in OpenUA is not checked here. That is a Tier C question.
- **E9 `[target, Tier A]` one prior message event passes.** Area 2 block 20 with one message event at cell (7,0) passes Tier A, 13 checks ([`por-conversion-plan.md`](por-conversion-plan.md) T4.5). The cell-to-string link was an observation, not a decoded trigger.

### 3.1 Observed text, area 2 block 20 (computed here)

Census counts are from [`por-plane2-census.md`](por-plane2-census.md) and `data/work/por-plane2-census/plane2-census.json`. "Walked" counts are `ok` records from the three runs. The string is a 40-character prefix.

| Value | GEO2/20 cells (census) | Walked, GEO2/20 | Walked, other blocks | String (prefix) |
| ---: | ---: | ---: | ---: | --- |
| 17 | 1 | 1 | 0 | YOU ARE JUST NORTH OF THE ENTRY TO THE O |
| 128 | 16 | 16 | 7 | YOU HAVE ENTERED THE MONSTER-CRAWLING SL |
| 129 | 6 | 6 | 6 | SEVERAL ORCS ARE ARGUING OVER SOME PAPER |
| 130 | 4 | 4 | 7 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING |
| 131 | 6 | 6 | 0 | YOU BURST INTO AN ELEGANTLY PANELLED ROO |
| 132 | 4 | 4 | 0 | THE ROOM IS DIRTY AND HAS A STRONG AND U |
| 133 | 2 | 2 | 0 | YOU HAVE ENTERED A VERY UNCLEAN STABLE. |
| 134 | 4 | 4 | 0 | YOU INTERRUPT SOME FEEDING KOBOLDS. |
| 135 | 9 | 9 | 0 | YOU WANDER IN THE OLD HEMP MARKET. |
| 136 | 1 | 1 | 0 | SEATED AT A TABLE IS A RAGGED OLD WOMAN. |
| 137 | 2 | 2 | 7 | A LARGE ORC RAISES HIS HEAD AND SNARLS, |
| 138 | 2 | 2 | 0 | SOME HOBGOBLINS ARE ARGUING OVER A PILE |
| 139 | 1 | 1 | 0 | YOU HAVE ENTERED A SMALL STORAGE ROOM. |
| 141 | 3 | 2 | 0 | GUARDS RUN TO INTERCEPT YOU. |
| 142 | 1 | 1 | 0 | YOU INTRUDE ON A GATHERING OF MONSTER LE |
| 144 | 6 | 6 | 0 | THIS LARGE ROOM IS APPARENTLY EMPTY. |
| 146 | 72 | 17 | 0 | YOU HAVE ENTERED THE MYSTERIOUS BUILDING |
| 147 | 1 | 1 | 0 | A MAN HURRIES FORWARD. 'I AM SORRY, NOBL (one more string in the same cell) |
| 148 | 1 | 1 | 0 | SOME MONSTERS ARE TOSSING A SACK OF GRAI |

Totals (computed here): 19 values, 142 of the 158 nonzero cells of GEO2/20 (census 256 cells, 98 zero). Walked: 86 in GEO2/20, 27 in other blocks. Not carrying observed text in GEO2/20: value 149 (13 cells, prompt only), 140 (1 cell), 143 (2 cells).

Area 2 (GEO2, 3 blocks, 453 nonzero cells): 298 cells hold one of the 19 values. The text is proven for block 20 for 15 of those values; the other four are also seen in other blocks (section 4). Areas 1 and 3-8 hold 4,137 nonzero cells, and no observed text for any of them (computed here from the census).

## Not established

- **N1** How an event id maps to ECL code. The dispatch by literal compare (hypothesis D) is contradicted in literal form on ECL2/20 ([`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md)). The masked form (hypothesis M) is contradicted ([`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md)). The variable and table forms are untested. The ON_GOTO selector scan is inconclusive, and the counter-loop reading leans contradicted ([`por-ecl-selector-scan.md`](por-ecl-selector-scan.md)).
- **N2** Whether the engine re-reads the byte at step time, and whether `0x1B4B1` is rewritten or unused. E3 separates "the buffer is read" from "the copy is read", but not "rewritten" from "unused" ([`por-conversion-plan.md`](por-conversion-plan.md) T2.23 is still open).
- **N3** ECL control flow. Linear walks stop early on 28 of 29 blocks ([`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md), Limits). The trigger logic (GOTO, COMPARE, IF, ON_GOTO) is all unsupported in [`por-ecl-opcode-ledger.md`](por-ecl-opcode-ledger.md).
- **N4** Whether the text depends on state beyond the cell. Ceiling colour changes after walking in (T2.7b, [`por-conversion-plan.md`](por-conversion-plan.md)). A text dependency on state is a hypothesis.
- **N5** Re-entry and facing. Every walk is a fresh reload, so repeat entry and approach facing were not tested for text.
- **N6** The mapping outside GEO2/20. Four values are seen in other blocks. Other areas are untested because the embedded body would have to be ECL2/20 for the same mapping to apply (E5 says the body decides).
- **N7** The codec and the framing. 71 of the 83 readable ECL2/20 strings are reached only under spec-menus (computed here from the catalogue's `framings` field, `data/work/por-text/catalog.json`, git-ignored). The codec is verified for this block only.
- **N8** Whether an OpenUA design runs a message event. Not run here (Tier C).
- **N9** Whether the 141 cells and the 147 double match are exact. Two reload cells are the only 141 evidence beyond the stuck record.

## Options

Each option gives what FRUA/OpenUA can load, coverage from existing outputs, risk, and the validation test. Only the message event type is used by any option. The `variable` and `var-branch` decoders exist in `tools/geo.py` (lines 533-626). They are needed only if an id becomes a variable test (the O3 path).

### O1 - observed text only

**What.** One FRUA message event per (area 2, plane-2 value) for the 19 values in section 3.1, with the observed string(s). Every event is labelled `observed-only` in its name and report. Each cell whose value has observed text gets the cell hook. Values without observed text are unconverted and listed in the loss report.

**What FRUA/OpenUA can load.** Message events, type 2, one or two STRG lines each. 19 events fit in 100 ENCR slots. The 20 distinct strings pack to 1,323 bytes (`tools/por_text_event.packed_len`, computed here), inside 400 STRG slots and 6,762 bytes. The longest is 186 characters, inside the 337 limit. No new format feature is needed. The event shape is the one `tools/por_text_event.py` already writes and checks.

**Coverage.** GEO2/20: 142 of 158 nonzero cells (90 percent) hold an observed-text value. Of those 142 cells, 86 were walked in GEO2/20 (reload runs) and 56 are inferred from their value alone. The 113 walks in total include the 27 out-of-sample walks. Area 2 overall: 298 of 453 nonzero cells by value, with text proven in block 20 for 15 values and seen elsewhere for 4. Other areas: 0 cells. Loss report: 4,137 nonzero cells in areas 1 and 3-8, plus 16 unobserved cells in block 20, plus the 146 cells not walked (55 of 72).

**Risk.** Medium. The cell-to-text pair is an observation, and the cause is unknown (N1, N2). The placed event may fail where the original's state differs (N4). Re-entry and facing are untested (N5), and the default event fires on every entry, which may not match the original. The codec is verified for this block only (N7). 63 of the 83 readable strings are not on screen, and O1 uses only the 20 that are. Value 146 has the largest tail: 72 cells, 17 walked.

**Validation.**
- Tier A (structural, checkable here): the generator's output passes `tools/por_dsn_load_smoke.py`, the GEO round trip, and a per-event read-back of type, lines and hook (the `readback_checks` pattern in `tools/por_text_event.py`).
- Tier B: not applicable, since text is not drawn in the first-person view.
- Tier C (needs OpenUA and game data on another machine): walk into one cell per value, compare the text with a DOSBox-X capture at the same cell, and repeat one entry to test re-entry.

### O2 - static-text catalogue

**What.** All 83 readable ECL2/20 strings (79 distinct), added as STRG entries with no event and no cell.

**What FRUA/OpenUA can load.** STRG holds the 79 distinct strings: 3,931 packed bytes, inside 400 slots and 6,762 bytes (computed here from `tools/por_text_event.packed_len`). In the format, text is reached only through event lines with 1-based text ids (`tools/geo.py` lines 684-685). An STRG entry with no event that names it has no path to the screen. That is a hypothesis from the format notes, not checked against the engine.

**Coverage.** 0 cells, 0 events. It is an inventory.

**Risk.** Low for the data, but the entries have no display path. 63 of the 83 strings are unverified on screen, and 71 are reached only under spec-menus. A catalogue can look more verified than it is.

**Validation.** Tier A only: a STRG round trip (each string read back byte-for-byte), and the 20 on-screen strings matched exactly inside the catalogue (true today, 20 of 20). Tier C has nothing to test until an event names an entry.

### O3 - wait for control flow

**What.** No events until the id-to-code mapping is established.

**What FRUA/OpenUA can load.** Nothing new. The M4 design stays without events, which is today's state.

**Coverage.** 0 cells.

**Risk.** No progress on the M5 gate. The open questions (N1, N2) are runtime questions, such as which instruction reads `0x3DA10` at step time, and they need a debugger run with the user told first. Static routes have been tried six times without convergence (the plan's own lesson). Waiting also sets aside a reproduced observation (E3 and section 3.1).

**Validation.** No new test. The next evidence would be a live watchpoint or a further poke run, which is not a Tier A/B/C check.

## Comparison

| | O1 observed text only | O2 static-text catalogue | O3 wait for control flow |
| --- | --- | --- | --- |
| FRUA content | 19 message events, 20 STRG strings (computed) | 79 STRG entries, no event | none |
| Cells with text | 142 of 158 nonzero cells in GEO2/20 (observed values) | 0 | 0 |
| Main risk | cell-to-text is observed, mechanism unknown | no display path; 63 strings unverified on screen | no progress |
| Validation | Tier A now; Tier C on another machine | Tier A (STRG round trip) | none new |

## Recommendation

**Choose O1, scoped to area 2 block 20** (the Tier A design, [`por-conversion-plan.md`](por-conversion-plan.md) T4.5), with the 19 values and 20 strings, labelled `observed-only`, and a loss report that lists everything else.

Why:
1. It uses only cell-to-text pairs already on disk (section 3.1), and needs no mechanism. The converter copies what the original showed.
2. The format and the writer already exist (`tools/por_text_event.py`, a Tier A pass). The new work is a generator and a report.
3. It is reversible. Each event is a separate slot and each hook is one byte.
4. O2 adds no behaviour. O3 blocks the one result the data already supports.

Gate for this step: Tier A pass with the 19 events, the loss report, and a Tier C checklist. No playable claim. `playable: false` stays.

Next three tasks (each one deliverable; new files only unless stated):
1. **T2.25 (H, read-only):** `tools/por_observed_text_table.py` with `tests/test_por_observed_text_table.py` and `docs/por-observed-text-table.md`. Reproduces section 3.1 from `data/work/por-text/ev-reload1/events.json`, `ev-reload2/events.json`, `ev-oos-ceiling/events.json`, `gate-reload12/text-gate.json` and `gate-oos-ecl2/text-gate.json`. Output: the 19-row table, the loss list, and the 147 and 141 notes.
2. **T4.7b (H, after T2.25):** `tools/por_observed_events.py` with `tests/test_por_observed_events.py`. Generator for the area 2 block 20 design: one message event per observed value, cell hooks on the GEO2/20 cells with that value, reusing `build_geo_bytes` and `readback_checks` from `tools/por_text_event.py`. Then run `tools/por_dsn_load_smoke.py` on the output.
3. **T2.27 (ORCH, live, user told first):** re-entry and facing check in DOSBox-X. Walk into one value-131 cell and one value-146 cell twice, and from two approach facings. Run `tools/por_event_probe.py` (no edits) and write `docs/por-event-reentry.md`. This answers N4 and N5 for the two values that have the most walks left to do.

## Limits

- The 19-value table is a join of existing files (section 2), not a rerun. Values with 1 to 2 same-block walks are thin: 17, 133, 136, 137, 138, 139, 141, 142, 147, 148 (corrected 2026-11-20 by the T2.25 independent re-derivation, `por-observed-text-table.md`: the first list omitted 133 and 138; 137 also has 7 other-block walks). The 113 walked cells mix 86 same-block (GEO2/20) walks and 27 cross-block walks of the out-of-sample run (ECL2/20 override); value 147 is a conflict under the rule that excludes the generic prompt and the `(WHAT DO YOU DO?)` fragment.
- The gate's exact-match rule and the 6-bit codec are unverified outside block 20.
- Census counts are cell counts, not coverage. The 128 value alone has 2,216 cells across 27 blocks (computed here).
- No cause is claimed for any cell's text. Nothing here says what the engine does with the byte.
- `playable: false` throughout.
