# G-ART round Q: T-Q12 bookkeeping (drafts for the orchestrator)

Status: BOOKKEEPING DRAFT, static. `playable: false`. No DOS run, no window started or stopped, no commit, no push,
nothing under `data/` read or written. `docs/por-conversion-plan.md` NOT edited (the orchestrator applies section 5).
Labels: OBSERVED = read from a file or a command output in this task; MEAS = a number copied from a named doc or
test run; ASSUME = taken without proof; HYPOTHESIS = not settled.

Plan: `docs/gfx-plan-q2.md` section 2 (T-Q12) and section 0 (hard rules). Round log: `docs/por-conversion-plan.md`
from "## PLAN Q" to the end.

## 1. Index and overview tests

Command (OBSERVED, run by this task, both env vars set):
`python -m pytest -q tests/test_por_notes_index.py tests/test_por_tools_overview.py tests/test_por_evidence_status.py tests/test_por_index_relation.py tests/test_por_area_evidence.py tests/test_por_abnormal_consumers_audit.py`

**Before** (OBSERVED, verbatim summary line): `1 failed, 97 passed, 1 skipped, 1 warning in 13.22s`
- FAILED `tests/test_por_abnormal_consumers_audit.py::test_real_inventory_is_complete_and_citations_resolve`
  (`assert real_doc["scan"]["uncurated"] == []`; left side had 3 items: `gfx_dungcom_dos_compare`,
  `gfx_dungcom_pack`, `gfx_q1_area7_diag`).
- Warning (not a failure, pre-existing): `test_unindexed_por_notes_are_reported_as_warning`: por-*.md notes not in
  `docs/por-notes-index.md`: `por-dos-orientation-fit.md`, `por-ecl-framing-fit.md`, `por-group2-walls.md`,
  `por-role-facets.md`, `por-wallset-opaque-facets.md`. Not a round-Q file; not touched.

**Edit made** (OBSERVED by this task): one curated row added to the `UNRELATED` dict in
`tools/por_abnormal_consumers_audit.py` (after the `por_route_compare` row):
`"gfx_q1_area7_diag": "reads the five named T15e area-7 DOS screenshots under frua-dos-shots/T15e; no abnormal-* names"`.

Deviation from the brief, stated plainly: the brief said the curated list is in
`tests/test_por_abnormal_consumers_audit.py`. It is not. The only curated list is `UNRELATED` (and `READERS`) in
`tools/por_abnormal_consumers_audit.py`, which is where T15.15 put its seven rows. The test file was not edited.

**After** (OBSERVED, verbatim summary line): `1 failed, 97 passed, 1 skipped, 1 warning in 16.23s`
- FAILED, same test. Left side now has 2 items: `gfx_dungcom_dos_compare`, `gfx_dungcom_pack`.

**Index and overview docs: no rows added.** `docs/por-notes-index.md` and `docs/por-tools-overview.md` were not edited:
their tests passed before and after (OBSERVED), so no `gfx_q*` row is required by them. Adding rows there would be
unrequested. A row can be added later if the user wants `gfx_q*` listed in the overview.

**Remaining failure, not fixed (out of the brief's scope).** Cause (OBSERVED): two top-level tools from the T15.16 /
T15.17 DUNGCOM round are not curated and are not `gfx_q*` files:
- `tools/gfx_dungcom_dos_compare.py`: `shots-folder` hit, line 18, a usage string (`--shot data/work/frua-dos-shots/D5/...`).
- `tools/gfx_dungcom_pack.py`: `abnormal-name` hit, line 97, a comment citing the PoR shot `ev-t228p abnormal-01-after-e3.png`.

Proposed rows for the orchestrator to add to `UNRELATED` (ASSUME: reasons are accurate as written; the scan counts
regex hits in comments too). Not applied by this task:
```
             "gfx_dungcom_dos_compare": "mentions frua-dos-shots/ only in its usage string; reads only the --shot file it is given",
             "gfx_dungcom_pack": "abnormal-* appears only in a comment citing an OBSERVED PoR shot; reads no shot",
```
Insert before the closing `}` of `UNRELATED`, after the `gfx_q1_area7_diag` row added above.

## 2. Plan-log entries T16.x (drafts; the orchestrator applies them)

Existing orchestrator entries (OBSERVED in `docs/por-conversion-plan.md`): **do not duplicate**.
- `### T-Q / Q-D4b` covers Q-D4b (`docs/gfx-q-d4b-run.md`) and mentions Q-D4 (`docs/gfx-q-d4-run.md`) only as a stop
  that was wrong.
- `### Q-D2` covers `docs/gfx-q-d2-run.md` (and the T-Q13 static line).
- `### Q-D5` covers `docs/gfx-q-d5-run.md`.
- `### Q-D1` covers Q-D1 (its doc is `docs/gfx-q-d1-run.md`; the entry does not name the file).
- `### Q-D5b` covers `docs/gfx-q-d5b-run.md`.
- PLAN Q wave-1 bullet covers T-Q1, T-Q3, T-Q8, T-Q10, T-Q11 (no `###` entry for any of them).
- Not logged anywhere (OBSERVED): Q-D3 and Q-D6 (no run doc on disk); T-Q2 and T-Q4 to T-Q7 and T-Q9 static parts (the
  plan log says "Not yet started", which is now out of date; no entry records their finish).

The drafts below cover the tasks with no `###` entry: T-Q1 to T-Q11, T-Q13, T-Q14, the Q-D1 brief tool, and Q-D4.
Test counts are copied from each doc (MEAS, from its own run); "not read" means this task did not open that part.

**T16.1 - G-ART round Q, T-Q1: area-7 wall residual, static (2026-11-28 wave 1)**
Files: `tools/gfx_q1_area7_diag.py`, `tests/test_gfx_q1_area7_diag.py` (9 passed, MEAS, its doc), `docs/gfx-q1-area7-residual.md`.
Wall colour drawn as sky (index 11) in pane rows 44-47, same rows as the area-1 floor step (MEAS, that doc section 3).
No candidate; next step is a per-call draw map (HYPOTHESIS cause 1). Window stops 0.

**T16.2 - G-ART round Q, T-Q2: area-1 step, area-6 row 16, rows 44-47 band (static)**
Files: `tools/gfx_q2_residuals.py`, `tests/test_gfx_q2_residuals.py`, `docs/gfx-q2-residuals.md`. Doc verdict (MEAS):
one rule on the pixel set for area 1 and area 7; mechanism HYPOTHESIS. Test count: the doc gives 34 passed for the
combined run with three files (its line 146); the single-file count was not read. Q-D3 / Q-D6 are gated on a candidate:
not run, no run doc on disk.

**T16.3 - G-ART round Q, T-Q3: area-2 full-size hang, static (2026-11-28)**
Files: `tools/gfx_q3_hang_compare.py`, `tests/test_gfx_q3_hang_compare.py` (14 passed, 0 skipped, MEAS), `docs/gfx-q3-area2-hang.md`.
The masters do not explain the hang (MEAS); the untested candidate was the single-area P11 design, tested by Q-D4b.

**T16.4 - G-ART round Q, T-Q4: combat sets 2-5 and orc palette source, static (2026-11-28)**
Files: `tools/gfx_q4_dungcom_set.py`, `tests/test_gfx_q4_dungcom_set.py` (12 passed, MEAS), `docs/gfx-q4-combat-sets.md`.
Predictions for Q-D2 are in its section 3 (the Q-D2 result is in the orchestrator's Q-D2 entry; not repeated here).

**T16.5 - G-ART round Q, T-Q5: party-icon CBODY, static study (2026-11-28)**
Files: `tools/gfx_q5_cbody.py`, `tests/test_gfx_q5_cbody.py` (count not read), `docs/gfx-q5-cbody.md`. Proposes a
128 -> 100 mapping only; no drop decided (decision U6, still open). No DOS probe run.

**T16.6 - G-ART round Q, T-Q6: other monsters, two-monster variant, static (2026-11-28)**
Files: `tools/gfx_q6_two_monster.py`, `tests/test_gfx_q6_two_monster.py` (18 passed, MEAS), `docs/gfx-q6-other-monsters.md`.
Test-only variant built and read back. Used by Q-D1 (see the orchestrator's Q-D1 entry).

**T16.7 - G-ART round Q, T-Q7: portrait id 25 on text 136, static (2026-11-28)**
Files: `tools/gfx_q7_portrait25.py`, `tests/test_gfx_q7_portrait25.py` (13 passed, MEAS), `docs/gfx-q7-portrait-25.md`.
Text 136 IS in the area-2 slice: event 0-based 8 on hook cell col 5, row 3 (MEAS, that doc line 32).

**T16.8 - G-ART round Q, T-Q8: static replay of the stored orc route on the walls build (2026-11-28)**
Files: `tools/gfx_q8_route_replay.py`, `tests/test_gfx_q8_route_replay.py` (19 passed, MEAS), `docs/gfx-q8-route-replay.md`.
`tools/por_slice_route.py` and `tools/gfx_p11_dos_route.py` not edited. id 0 = open (MEAS).

**T16.9 - G-ART round Q, T-Q9: root-pack dry run on a COPY (2026-11-28)**
Files: `tools/gfx_q9_root_pack.py`, `tests/test_gfx_q9_root_pack.py` (15 passed, MEAS), `docs/gfx-q9-root-pack.md`.
Builds both DUNGCOM variants, marks neither default. The U5 question was later answered by Q-D2 (orchestrator entry):
nopatch.

**T16.10 - G-ART round Q, T-Q10: G-ECL E1 verdict, static (2026-11-28)**
Files: `tools/gfx_q10_ecl_e1.py`, `tests/test_gfx_q10_ecl_e1.py` (count not read), `docs/gfx-q10-ecl-e1-verdict.md`.
Both verdicts recorded side by side: MET per print site (30), NOT MET per ECL block (3). Unit is decision U7 (open).

**T16.11 - G-ART round Q, T-Q11: data/work hygiene list, static census (2026-11-28)**
Files: `tools/gfx_q11_hygiene.py`, `tests/test_gfx_q11_hygiene.py` (10 passed, MEAS), `docs/gfx-q11-hygiene.md`.
Nothing deleted (decision U3 open). Census taken while agents wrote to `data/work`; re-run before any pruning.

**T16.12 - G-ART round Q, T-Q13: full-size areas 1 and 4, static masters and Q-D5 brief (2026-12-02)**
Files: `tools/gfx_q13_fullsize.py`, `tests/test_gfx_q13_fullsize.py`, `docs/gfx-q13-fullsize-1-4.md`. Tests: 31 passed,
0 skipped, 0 failed (MEAS, re-run by the orchestrator; the Q-D2 entry records the masters: area 1 `de53877ed4c1`,
area 4 `bd5aa1fdec9b`). Q-D5 and Q-D5b results: orchestrator entries.

**T16.13 - G-ART round Q, T-Q14: decision log (2026-11-30)**
Files: `docs/gfx-q14-decision-log.md` (no tool, no test). Records U1-U7 with the evidence and the tasks blocked. U8
(keep areas 1 and 4 cropped) is decided only in the orchestrator's Q-D5b entry; the decision log may not list it (not
checked by this task).

**T16.14 - G-ART round Q, Q-D4: area-2 single-area full-size candidate, first run (2026-11-28, INCONCLUSIVE)**
Files: `docs/gfx-q-d4-run.md`. The run stopped at UA's own copy-protection screen before the start view (15,4 W);
nothing scored. Corrected on 2026-12-02 (user): that prompt accepts any word, and the rerun is Q-D4b (orchestrator
entry). Stop count: as the doc states (not re-read here).

**T16.15 - G-ART round Q, Q-D1 brief: two-monster combat and woman text 136, static route (2026-12-02)**
Files: `tools/gfx_q1d_route.py`, `tests/test_gfx_q1d_route.py` (14 passed, 10 synthetic + 4 real-data, MEAS),
`docs/gfx-q1d-route.md`. The brief for the Q-D1 run. Note: the plan has no T-ID for this tool; the file is named here
as it is on disk.

## 3. Names checked on disk (OBSERVED, `ls` by this task)

Every plan name below matched disk except where marked:
- T-Q1 `tools/gfx_q1_area7_diag.py`, `tests/test_gfx_q1_area7_diag.py`, `docs/gfx-q1-area7-residual.md`: match.
- T-Q2 `tools/gfx_q2_residuals.py`, `tests/test_gfx_q2_residuals.py`, `docs/gfx-q2-residuals.md`: match.
- T-Q3 `tools/gfx_q3_hang_compare.py`, `tests/test_gfx_q3_hang_compare.py`, `docs/gfx-q3-area2-hang.md`: match.
- T-Q4 `tools/gfx_q4_dungcom_set.py`, `tests/test_gfx_q4_dungcom_set.py`, `docs/gfx-q4-combat-sets.md`: match.
- T-Q5 `tools/gfx_q5_cbody.py`, `tests/test_gfx_q5_cbody.py`, `docs/gfx-q5-cbody.md`: match.
- T-Q6 `tools/gfx_q6_two_monster.py`, `tests/test_gfx_q6_two_monster.py`, `docs/gfx-q6-other-monsters.md`: match.
- T-Q7 `tools/gfx_q7_portrait25.py`, `tests/test_gfx_q7_portrait25.py`, `docs/gfx-q7-portrait-25.md`: match.
- T-Q8 `tools/gfx_q8_route_replay.py`, `tests/test_gfx_q8_route_replay.py`, `docs/gfx-q8-route-replay.md`: match
  (the plan's `docs/gfx-q8-route.md` is wrong; the plan itself says so in its section 0 note).
- T-Q9 `tools/gfx_q9_root_pack.py`, `tests/test_gfx_q9_root_pack.py`, `docs/gfx-q9-root-pack.md`: match.
- T-Q10 `tools/gfx_q10_ecl_e1.py`, `tests/test_gfx_q10_ecl_e1.py`, `docs/gfx-q10-ecl-e1-verdict.md`: match.
- T-Q11 `tools/gfx_q11_hygiene.py`, `tests/test_gfx_q11_hygiene.py`, `docs/gfx-q11-hygiene.md`: match (the plan's
  `gfx_q11_workdir_census.py` is wrong).
- T-Q13 `tools/gfx_q13_fullsize.py`, `tests/test_gfx_q13_fullsize.py`, `docs/gfx-q13-fullsize-1-4.md`: match.
- T-Q14 `docs/gfx-q14-decision-log.md`: match. T-Q12 `docs/gfx-q12-bookkeeping.md`: this file.
- Q-D-run docs on disk: `docs/gfx-q-d1-run.md`, `docs/gfx-q-d2-run.md`, `docs/gfx-q-d4-run.md`, `docs/gfx-q-d4b-run.md`,
  `docs/gfx-q-d5-run.md`, `docs/gfx-q-d5b-run.md`. No `gfx-q-d3*` or `gfx-q-d6*` (not run).
- Not in the plan's table but on disk: `tools/gfx_q1d_route.py`, `tests/test_gfx_q1d_route.py`, `docs/gfx-q1d-route.md`.

## 4. The d5 header line

File: `docs/gfx-d5-dungcom.md` (OBSERVED: line 1 is the title, line 2 blank, line 3 starts `Status: **the PoR room
tiles draw in DOS FRUA ...`). Insert as a new line 2 (before the blank line), so the title stays first:

```
Superseded on the palette question by gfx-d5b/d5c (`docs/gfx-d5b-dungcom-dos.md`, `docs/gfx-d5c-combat-palette.md`); the orc palette question was then settled by Q-D2 (`docs/gfx-q-d2-run.md`, U5 nopatch).
```

Note (MEAS, from the orchestrator's entries): the `swap` variant of D5b is the shipped one, not the identity map this
doc's status line describes.

## 5. Split T15.19 heading

`docs/por-conversion-plan.md` lines 933-934 (OBSERVED with `cat -A`: a real newline sits inside a backtick path, so the
heading breaks in two):

Line 933 ends: `... (2026-11-28, Haiku/NT agent; 94 tests re-run by me = 94 passed; I viewed `data\work\frua-dos-shots\D5d`
Line 934 starts: `-v2-boot.png` (PoR title art: grey brick, ...

Exact replacement (join the two lines into one, no other change):
old: ``data\work\frua-dos-shots\D5d`` + newline + ``-v2-boot.png` (PoR title art``
new: ``data\work\frua-dos-shots\D5d-v2-boot.png` (PoR title art``

Result: the T15.19 heading and its first bullet become one line; the file name is `D5d-v2-boot.png`.

## 6. Open items this task did not touch

- Two uncurated T15.16/T15.17 tools (section 1) still fail the audit test; rows drafted there.
- U2 (`save/`, `.claude/settings.json`) and U3 (pruning) remain open (plan section 5); nothing deleted or committed.
- Q-D3 and Q-D6 have no run and no doc (OBSERVED); the plan log should say so explicitly.
