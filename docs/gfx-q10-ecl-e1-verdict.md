# G-ECL E1 verdict (round Q, T-Q10)

Status: static verdict on already-observed evidence. `playable: false`, `runtime_verified: false`.
No DOS run, no window, no codeword. Nothing committed, nothing edited outside the owned files.
Stops used: 0. Game text is not written in this note (it is in the JSON under `data/work/`).

Labels: **OBSERVED** = read from an observed DOS run's RAM dumps (text-gate JSON) or from a file;
**MEAS** = measured by a tool here; **ASSUME** = taken without proof; **HYPOTHESIS** = not settled.
Note: the observations are RAM before/after dumps, not screenshots. The gate itself says a changed RAM
run is not shown to be the text the game displays. No screenshot path exists for these events.

## Criterion (copied from `docs/por-conversion-plan.md`, GOAL G-ECL, E1; not changed)

> Pick 5 scripted events that appear in the DOS PoR game ... check the decoded text/branches against what
> the game prints. Exit: >=5 held-out events match.

## Verdict

**MET** under the stated unit (below). **NOT MET** under the stricter reading (one event = one ECL block).
Branches are **not** checked (the criterion names "text/branches"; no observed branch decision exists).

| Quantity | Value | Label |
|---|---:|---|
| Observed (block, operand offset) print sites with an exact decode | 30 | OBSERVED (RAM) + MEAS (walk decode) |
| ECL blocks covered | 3 | OBSERVED |
| Sites held out from the framing fit | 30 (fit note cites no observed text, checked by tool) | MEAS |
| Branches checked | 0 | - |
| Verdict, unit = print site | **MET** (30 >= 5) | |
| Verdict, unit = block | NOT MET (3 < 5) | |

### Unit of "event" (chosen here, stated)

One event = one distinct ECL print site: a (block, operand offset) inside an ECL block whose text decodes
exactly to the observed on-screen text. Repeated observations of the same site (other trigger cells, runs,
or gate files) are one event. This is the unit the E1 note already uses for its 30 observations
(`docs/ecl-por-e1-e2.md`, section 1a). The table below gives the trigger-cell and run counts as well.

The earlier E1 note (`docs/ecl-por-e1-e2.md`, "What this does not show") and T15.4 record NOT MET because the
text covers three blocks. That reading is the **block** unit, which the written criterion does not say. The
verdict here therefore differs from that note on the unit, not on the data. The earlier note is bookkeeping
and was not edited (orchestrator to decide).

## Events matched per block

| Block | Events (print sites) | Owner split | Distinct texts | Trigger cells | Runs (observed) |
|---|---:|---|---:|---:|---|
| ECL1.DAX#18 | 6 | 4 VERTICAL_MENU, 2 PRINTCLEAR | 6 | 33 | ev-geo1-18, ev-t316, ev-t318 |
| ECL2.DAX#15 | 1 | 1 HORIZONTAL_MENU | 1 | 1 | ev-geo2-9 |
| ECL2.DAX#20 | 23 | 1 HORIZONTAL_MENU, 1 PRINT, 21 PRINTCLEAR | 23 | 145 | ev-e3-a, ev-e3-b, ev-full, ev-geo2-9, ev-oos-ceiling, ev-reload1, ev-reload2, ev-t227, ev-t227b, ev-t97 |
| **Total** | **30** | 6 menu-owned, 24 PRINT/PRINTCLEAR | 30 | 179 (sum; cell ev-geo2-9#5 matched both ECL2#15 and #20, so it is counted twice) | 13 distinct runs |

Menu entries are on-screen text too, so they count. The PRINT/PRINTCLEAR-only count is 24 (matches E1's
owner split).

### Observed sources of each match (per block)

Sources are the text-gate files `data/work/por-text/gate-*/text-gate.json` (28 gates). Each event was
matched by exact decode in a before/after RAM dump pair for the named trigger cells (`ev-<run>#<cell>`).
Per-event rows (block, offset, owner, cells, runs, gates) are in the tool's markdown output.

- **ECL1.DAX#18 (6).** Menu sites 316, 368, 387, 410 (VERTICAL_MENU): run `ev-geo1-18` in gates
  `gate-geo1-18-ecl1`, `gate-t310-base-geo1-18`, `gate-t310-check`, `gate-t311-check`, `gate-t36-check`
  (also `gate-t316`, `gate-t318`). PRINTCLEAR sites 5252 and 5540: run `ev-t316` only, gate `gate-t316`.
  Cells: 31 for each menu site, 1 for each of the two PRINTCLEAR sites.
- **ECL2.DAX#15 (1).** Site 3098 (HORIZONTAL_MENU, one word). Run `ev-geo2-9`, cell 5, gate
  `gate-geo2-9-9-15`. The same cell also matched ECL2#20 in `gate-geo2-9-9-20`.
- **ECL2.DAX#20 (23).** Sites 443, 1325, 1419, 1609, 2763, 2820, 3033, 3128, 3412, 4264, 4387, 4583, 4700,
  4782, 4886, 4970, 5151, 5235, 5441, 5503, 5563, 6010 and 7620 (the last is HORIZONTAL_MENU, the others
  PRINTCLEAR, except 5563 PRINT). Runs: `ev-reload1`, `ev-reload2`, `ev-geo2-9`, `ev-oos-ceiling`, `ev-t227`,
  `ev-t227b`, `ev-t97`, `ev-e3-a`, `ev-e3-b`, `ev-full`. Gates: `gate-reload12`, `gate-reload12-strict`,
  `gate-reload1`, `gate-t310-*-reload12`, `gate-t311-reload12`, `gate-t36-*`, `gate-oos-ecl2`, `gate-geo2-9-9-20`,
  `gate-t227`, `gate-t227b`, `gate-t97`, `gate-e3-a`, `gate-e3-b`, `gate-evfull`.

Source of the observation: OBSERVED (RAM dumps). Source of the decode: MEAS (`tools/ecl_por_e1.py`, fitted
table, vbase 0x98FE). Source of the tool and counts: `tools/gfx_q10_ecl_e1.py`.

## Checks behind the verdict

1. **Exact decode.** All 30 sites decode exactly to the observed text under the fitted table, and under
   the gate's spec-menus table and upstream gen1 (`docs/ecl-por-e1-e2.md`, 1a). MEAS.
2. **Held out.** The framing fit (`docs/por-ecl-framing-fit.md`) selects the table and vbase from static
   walk consistency (halts), and the tool finds no observed-text term in it (`fit_doc_cites_observed`:
   False). So the 30 sites were not used to choose the framing. MEAS (mechanical check, not a reading).
3. **Limit of held-out.** The observed text cannot tell the three framings apart (E1 1a), and none of the 30
   sites is a 0x34 (ECL_CLOCK) site. So these events test the decoder on text. They do not test the 0x34
   count or the ON_GOTO fall-through. OBSERVED + MEAS.
4. **Cell-to-block mapping (ASSUME).** The gate maps each GEO cell to an ECL block by name
   (`GEO<n>.DAX/<id>` -> `ECL<n>.DAX/<id>`) unless overridden. The verdict does not depend on that map: each
   event counts only where its text decodes in the named block. But the mapping check contradicts one
   override: `gate-geo2-9-9-15` (GEO2/9 -> ECL2/15) matches 1 of 12 cells, while `gate-geo2-9-9-20` matches
   11 of 12 for block 20. The override to 15 is not supported by the text. OBSERVED (gate JSON), MEAS (tool).
   This is a side finding; it does not change the count.
5. **Codec (HYPOTHESIS).** The decode is the 6-bit zero-skip candidate codec (`tools/por_ecl.py`), which the
   gate labels a hypothesis. Exact full-length matches for 30 sites make a chance match unlikely. The
   probability was not computed.
6. **Short strings.** One event (3098) is a single word ("APPROACH"). It is the weakest of the 30. Removing
   it leaves 29 and the verdict stays MET.

## What would change the verdict

- Under the block unit, MET needs observed text in at least 5 ECL blocks. The static counts are PRINT in 26
  blocks and PRINTCLEAR in 29 (E1). Observed text covers 3.
- Branch checks need an observed branch decision (for example a menu choice and the next block taken).
  None exists in the current evidence. That is not a DOS run this round, and it would need a person at the
  codeword (`docs/gfx-plan-q.md`, T-Q10 note).

## Outputs and tests

- Tool: `tools/gfx_q10_ecl_e1.py` (reads `data/work/ecl-por/e1/ecl-por-e1.json` and
  `data/work/por-text/gate-*/text-gate.json`; read-only; writes `data/work/gfx-q10/`).
- Generated: `data/work/gfx-q10/gfx-q10-ecl-e1.json` (per event, with game text),
  `data/work/gfx-q10/gfx-q10-ecl-e1.md` (no game text).
- Tests: `tests/test_gfx_q10_ecl_e1.py`, **15 passed**, 0 skipped (synthetic and real-data).
  Run with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`.
- Reproduce: `python tools/gfx_q10_ecl_e1.py` (after `python tools/ecl_por_e1.py --out data/work/ecl-por/e1`).

## Not done (by design)

- No change to `tools/ecl_por_e1.py`, `tests/test_ecl_por_e1.py`, `docs/ecl-por-e1-e2.md`,
  `docs/por-conversion-plan.md` or any index/overview doc.
- No commit, push or merge.
