Status: PLAN (no new evidence). playable: false.

# G-ART / G-ECL round Q: plan (2026-11-28)

Planning document only. It records no new observation; every state claim below is copied from an existing
doc or log entry and carries that source's label. Labels: OBSERVED = seen on a screenshot (path) or read from a
file; MEAS = measured from files; ASSUME = taken without proof; HYPOTHESIS = not settled.

Sources read: `docs/por-conversion-plan.md` (GOAL G-ECL, GOAL G-ART, PLAN P incl. its common rules, T15.14-T15.20),
`docs/gfx-port-plan.md` (Status 2026-11-28, Still open), `docs/gfx-d5-dungcom.md`, `docs/gfx-d5b-dungcom-dos.md`,
`docs/gfx-d5c-combat-palette.md`, `docs/gfx-d5d-title-portrait-dos.md`, `docs/gfx-d5e-portrait-cause.md`,
`docs/gfx-p11-area-designs.md`, `docs/gfx-p4-packaging.md`, `docs/por-frua-dos.md`. Every tool, test and doc
named below was checked to exist on 2026-11-28 (ls), except the new files a task is to create (marked NEW).

Where a file disagrees with a note (found while planning):
- `docs/gfx-d5-dungcom.md` still states the EGA identity map for the room tiles; T15.17/T15.18 and
  `docs/gfx-d5b-dungcom-dos.md` / `docs/gfx-d5c-combat-palette.md` supersede it (the `swap` variant is shipped by
  `tools/gfx_build_module.json`). Handled by T-Q12.
- `docs/por-conversion-plan.md` has an uncommitted working-tree edit (git diff, OBSERVED) that repairs the
  `data\work\...` paths in the T15.16-T15.20 headings; the T15.19 heading is split across two lines in both the
  committed and the edited text. Handled by T-Q12 (orchestrator only).
- Earlier DOS agents used 6 and 10 window stops (T15.8, T15.13, T15.14). This round caps every agent at 5.

## 0. Hard rules (copied; every agent brief must include this section verbatim)

- All DOS runs and live tests are done by Haiku subagents, never by the main session. Claude NT
  (providerInstanceId `claude_personal`, model `claude-haiku-5-5`) is NOT allowed on weekdays 06:00-15:00 local
  time; the regular Claude subscription must NOT be used as a substitute. Saturday and Sunday are allowed. If a
  task falls in the forbidden window it waits; it is not moved to another model.
- DOS: `tools/por_frua_dos.py` is run WITHOUT `-I`, ALWAYS `start --visible`. Only the recorded DOSBox PID may be
  stopped. Back up SAVE, START.DAT and the design folder first (`data\work\frua-dos-backup-<tag>`). Message the
  user before every window stop or restart. At most 5 stops per agent. One DOS agent at a time. Screenshots go
  under `data\work\frua-dos-shots\<tag>\` and are never deleted. Every DOS agent ends with the area-2 walls build
  restored and cmp-verified against its backup.
- Never touch, guess or automate a PoR copy-protection codeword. The Unlimited Adventures 'type anything' prompt
  is answered with the keys T E S T ENTER, only at that prompt (twice before, a stray TEST at the main menu
  opened the module editor: T15.19; check the screen before typing).
- No Hatari/EmuTOS, never suggested. Greybox `C:\Modding\GoldBox` and hackdocs `D:\Modding\GoldBoxEditor\hackdocs`
  are read-only references. `G:\Games\Pool of Radiance\POOLRAD` and `G:\Games\Unlimited Adventures` are read-only.
- Nothing under `data/` is committed. No commit, push or merge is part of any task unless the user asks.
- Label every claim OBSERVED / MEAS / ASSUME / HYPOTHESIS. A screen claim needs a screenshot path.
- New files only `tools/gfx_*.py`, `tests/test_gfx_*.py`, `docs/gfx-*.md` (the `por_*` names are enforced by
  the overview/index tests). An existing tool may be edited only with covering tests and unchanged defaults.
- Agents do not edit `docs/por-conversion-plan.md`, `docs/por-notes-index.md`, `docs/por-tools-overview.md`,
  `docs/por-evidence-status.md` (orchestrator bookkeeping, PLAN P common rules).
- Tests: one pytest run at a time per agent, with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and
  `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`. No shell command that can wait on stdin.
- Final message of every agent: results, absolute paths, test counts, stops used, PIDs, blockers, OBSERVED vs
  HYPOTHESIS.

## 1. Goal and exit criteria for round Q

Goal: close the open G-ART items that are cheap to settle and leave every remaining one either fixed, measured
or written down as blocked with its cause, without touching any real install. Round Q is done when: (a) the
area-7 residual, the area-1 floor step, the area-6 row-16 residual and the area-2 full-size hang each have a
static diagnosis document with a ranked cause and, where a candidate exists, one DOS measurement of it (score
from `tools/gfx_p11_dos_score.py` with a screenshot path); (b) combat sets 2-5 and the orc palette source are each
OBSERVED in one DOS run or recorded as blocked; (c) a second monster picture and the id-25 portrait are each
OBSERVED drawn (or not drawn, with cause) in DOS; (d) CBODY has a static read rule (design or root) and a
128 -> 100 mapping proposal; (e) a route method replays a stored route on the walls build without manual edits,
or the replacement recorder is in place; (f) one root-pack build covering 8X8DC, BACK, DUNGCOM and TITLE
round-trips install/restore on a COPY to stock sha256; (g) E1 has a written verdict against its exit criterion;
(h) the hygiene list and the bookkeeping are done; (i) the work copy ends on the area-2 walls build, cmp-verified.

## 2. Task table

| ID | Title | One-line goal | Class | Depends on | Exit criterion (observable) |
|---|---|---|---|---|---|
| T-Q1 | Area-7 residual | Diagnose the four area-7 cells under 98% and build a fix candidate | static | - | `docs/gfx-q1-area7-residual.md` with a per-cell model-vs-DOS table for all 5 cells and a candidate build or a stated no-candidate |
| T-Q2 | Area-1 floor step, area-6 row 16 | Explain both residuals, then measure the candidate once in DOS | static, then DOS | - | static doc with ranked causes; DOS scores for 4,7 S (area 1) and 5,9 S (area 6) with screenshot paths |
| T-Q3 | Area-2 full-size hang | Find why full-size area 2 hangs in PORSLICE while 3, 6, 8 run | static (DOS if candidate) | - | diff table of the full-size builds and the slice design; if a candidate exists, one DOS result (draws / hangs) with screenshot |
| T-Q4 | Combat sets 2-5, orc palette source | Show which DUNGCOM set a header id selects and where the orc's colours come from | static, then DOS | T-Q8 (soft) | screenshots of a set-2 and a set-5 marker room and of the orc with the stock root DUNGCOM |
| T-Q5 | Party icons CBODY | Settle statically where FRUA reads CBODY and propose the 128 -> 100 mapping | static | - | doc with boot.c citations, a mapping table and a DOS probe recipe (not run) |
| T-Q6 | Other monsters in DOS | One combat with two different PoR monster pictures | static, then DOS | T-Q8 (soft) | screenshot of one fight showing two PoR CPIC pictures, colours classified |
| T-Q7 | Portrait id 25 / text 136 | Draw the cloaked-woman portrait on its event | static, then DOS | - | screenshot of the id-25 composite with text 136, or the cause it did not draw |
| T-Q8 | Route tool for the walls build | Make a stored route replay on the walls build, or replace the planner with a DOS recorder | static | - | the stored orc route replays statically to 13,1 / event 17, or a recorder tool with tests |
| T-Q9 | Root-pack assembly | One DOS root pack per area with 8X8DC, BACK, DUNGCOM, TITLE; dry run on a copy | static (copy only) | T-Q4 (for DUNGCOM) | install, refused re-install, restore and area switch return the copy to stock sha256 (DISK1 and DISK2) |
| T-Q10 | G-ECL E1 check | Verdict on E1's exit criterion from already observed text | static | - | `docs/gfx-q10-ecl-e1-verdict.md` with an events-matched count per block and MET / NOT MET |
| T-Q11 | Repo hygiene list | List regenerable data/work folders and backups to keep; no deletion | repo hygiene | - | doc with a size table and keep / regenerable / prune-candidate per folder; nothing deleted |
| T-Q12 | Doc bookkeeping | Supersede the d5 header, plan log entries, index rows through the tests | repo hygiene | all others | overview/index/evidence tests pass; d5 header points to d5b/d5c |
| T-Q13 | Full-size areas 1 and 4 | Measure full-size builds of areas 1 and 4 against the cropped ones | DOS | T-Q2 | DOS scores at 4,7 S / 4,6 S (area 1) and 8,11 S (area 4) for full vs cropped, screenshots |
| T-Q14 | Decision log | Collect the user decisions of section 5 in one place for the user | decision | - | section 5 answered by the user, or still open (never decided by an agent) |

### Task details (owned files, tests, brief)

**T-Q1 Area-7 residual (static).** Owned: NEW `tools/gfx_q1_area7_diag.py`, `tests/test_gfx_q1_area7_diag.py`,
`docs/gfx-q1-area7-residual.md`; outputs `data/work/gfx-q1/`. Tests: the new file, `tests/test_gfx_p11_dos_score.py`,
`tests/test_gfx_walls_render_search.py`. Input facts: T15.14 (OBSERVED) 7,4 S 95.82, 6,9 S 98.22, 10,4 N 97.42,
8,1 S 96.64, 14,4 N 97.68 scanned; one-cell model diagnosis 86.6% with the mismatch in the grey classes
(HYPOTHESIS); the second view of that run is invalid. Brief: Run `tools/gfx_a2b_view_diff.py` read-only on all
five T15e screenshots (`data\work\frua-dos-shots\T15e\D02..D05`, `E01`) against the area-7 build
(`data/work/gfx-p5/area7-fullsize/`), one capture per view. Classify each mismatching pixel as survey-vs-model,
model-vs-DOS or pane offset (the fixed box is lower than the scanned box on every cell, MEAS). Check whether the
grey mismatch is the record/spill rule that fixed area 5 (`--group-records`). If one rule raises the model on all
four cells, build a candidate master under `data/work/gfx-q1/candidate/` and predict the scores; do not run DOS.

**T-Q2 Area-1 floor step and area-6 row 16 (static, then one DOS run).** Owned: NEW `tools/gfx_q2_residuals.py`,
`tests/test_gfx_q2_residuals.py`, `docs/gfx-q2-residuals.md`. Tests: new file, `tests/test_gfx_walls_validate.py`,
`tests/test_gfx_p11_dos_score.py`. Input facts: the 32 grey pixels at area-1 4,7 S rows 44-47 cols 0-15 are
covered by no piece in any walk call (T15.5, MEAS); the stock BACK does not remove the area-6 row-16 residual
(T15.8, OBSERVED) and the static model predicts 1.000 at 5,9 S. Brief: Read the backdrop and floor drawing path
in `src/engine/boot.c` (read-only) to find what draws rows 44-47 and row 16 outside the wall pieces (backdrop band
edge, floor fill, horizon line). Compare stock FRUA views of the same geometry (stock HEIRS shots already in
`data\work\frua-dos-shots\`) to see whether the step exists in stock art too. Produce a candidate (BACK variant or
horizon parameter of `tools/gfx_dos_backdrop.py`) if one exists. DOS part (stops: 3): P11 designs `POR1B18` and
`POR6B1` with the candidate, then restore.

**T-Q3 Area-2 full-size hang (static; DOS only with a candidate).** Owned: NEW `tools/gfx_q3_hang_compare.py`,
`tests/test_gfx_q3_hang_compare.py`, `docs/gfx-q3-area2-hang.md`. Tests: new file, `tests/test_gfx_walls_validate.py`.
Input facts: the no-swap full-size build hangs in PORSLICE after an INT 21h read of 0x7ffe bytes (T15.8,
OBSERVED); POR2B20 failed with every TLB because its start area was overland (HYPOTHESIS then, fixed by P11's
renumbering to GEO005); `gfx_walls_validate.py` finds 0 problems (T15.5, MEAS). Brief: Tabulate, for the
full-size masters that ran (areas 3, 6, 8) and area 2, the file size, per-set and per-piece byte sizes, the
largest single read the loader would issue, and the summed size of all sets one PORSLICE area loads; compare with
the 0x7ffe read in the T15.8 DOSBox log. Rank the hypotheses (single read over 32 K; pool exhaustion in the
multi-area slice). The single-area DOS test never done is the natural candidate: full-size area-2 master in the
P11 `POR2B20.DSN` (start area 5). DOS (stops: 2) only if the static work does not already explain the hang.

**T-Q4 Combat sets 2-5 and the orc palette source (static, then one DOS run).** Owned: NEW
`tools/gfx_q4_dungcom_set.py`, `tests/test_gfx_q4_dungcom_set.py`, `docs/gfx-q4-combat-sets.md`. Tests: new file,
`tests/test_gfx_dungcom_pack.py`, `tests/test_gfx_combat_pack.py`, `tests/test_gfx_a4e_combat_palette.py`. Input
facts: the set id comes from the map header (boot.c `l3f24`, HYPOTHESIS), converted GEOs write none (MEAS),
`gfx_dungcom_pack.py` already writes per-set markers (`perid-markers`). Brief: Find the header byte that `l3f24`
reads and write a TEST-ONLY variant of the area-2 design that sets it to 2 and one that sets it to 5, each with
the marker files for all five sets (label `TEST-ONLY-DO-NOT-SHIP.txt`). Add a third variant: orc `CPIC1003.TLB`
with the STOCK root DUNGCOM (no A4e patch), to separate the orc's own palette from the root patch (D5c item 1).
Read the palette item inside `CPIC1003.TLB` statically and compare it with the A4e baseline `80e70be8`. DOS
(stops: 4): set 2, set 5, orc-with-stock-root, restore; start each on the combat hook (as D5e did) unless T-Q8 is done.

**T-Q5 Party icons CBODY (static).** Owned: NEW `tools/gfx_q5_cbody.py`, `tests/test_gfx_q5_cbody.py`,
`docs/gfx-q5-cbody.md`. Tests: new file, `tests/test_gfx_a8_strings.py`. Input facts: `CBODY.TLB` is a root whole
TILE library of 100 items, PoR `CBODY.DAX` has 128 (24x24, 4bpp) (MEAS, `docs/gfx-a8-other-classes.md`); the read
is a plain `CBODY` name with no per-id probe at boot.c:86090 (MEAS), so root-only is predicted (HYPOTHESIS). Brief:
Confirm the read path in `src/engine/boot.c` (plain name vs a per-id binder call; which folder the open uses).
Decode both libraries, describe what FRUA item index means (class/race/gender/pose?) from FRUA's own usage, and
propose a 128 -> 100 mapping with the dropped PoR entries listed. Write a contact sheet to `data/work/gfx-q5/`.
Write a DOS probe recipe (a marker CBODY in the design folder, expected ignored, then in the root) for a later
round; do not run it.

**T-Q6 Other monsters in DOS (static, then one DOS run).** Owned: NEW `tools/gfx_q6_two_monster.py`,
`tests/test_gfx_q6_two_monster.py`, `docs/gfx-q6-other-monsters.md`. Tests: new file,
`tests/test_gfx_p3_combat_all.py`. Input facts: 21 CPIC files built by P3, only ORC 3 and KOBOLD 1 bound in the
module (T15.1, MEAS); alias ids HOBGOBLIN 4 and TROLL 9 unchecked. Brief: Pick two P3 monsters other than the orc
whose pictures differ clearly (one alias id preferred, e.g. hobgoblin 4). Write a TEST-ONLY copy of the area-2
design where one combat event lists both monster ids, with their `CPIC1<id>.TLB` files in the design and the P3
root palette patch as in T15.10. Prepare the screen classifier from `tools/gfx_dungcom_dos_compare.py` or the
T15c colour check. DOS (shared run with T-Q7, see section 3): start on the combat hook, screenshot the field,
classify every monster pixel to EGA.

**T-Q7 Portrait id 25 / text 136 (static, then one DOS run).** Owned: NEW `docs/gfx-q7-portrait-25.md`; uses
`tools/gfx_portrait_check.py` and `tools/gfx_portrait_compose.py` unchanged (no edit planned). Tests:
`tests/test_gfx_portrait_check.py`, `tests/test_gfx_portrait_compose.py`. Input facts: id 25 = HEAD2 25 over
BODY1 25, pairing by eye (D5d, ASSUME); `bind_bytes` takes a 0-based ENCR index (D5e, MEAS). Brief: Find the
0-based event index and hook cell of text 136 in the area-2 design statically (same method D5e used for 131;
write the three-way check in the doc). Build the composite as `PICF1234.TLB` and the variant with
`gfx_portrait_check.py --variant ... --composite-id 25 --entry <hook>`. Verify read-back. DOS: one start on the
hook, screenshot after the text appears; palette by eye only unless a PoR capture of that screen exists.

**T-Q8 Route tool for the walls build (static).** Owned: NEW `tools/gfx_q8_route_replay.py`,
`tests/test_gfx_q8_route_replay.py`, `docs/gfx-q8-route.md`; `tools/gfx_p11_dos_route.py` may be extended with
tests and unchanged defaults; `tools/por_slice_route.py` is NOT edited (por_* name, other owners). Tests: new file,
`tests/test_gfx_p11_dos_route.py`, `tests/test_por_slice_route.py` (must stay green, unchanged). Input facts:
`por_slice_route.py` refuses the stored `R_A3_orc_fight_only` route (`data/work/gfx-T15b/keys/routes.json`) at
key 2 on the walls build (D5e, MEAS); its route for 0,5 W ended at 3,4 N in DOS (T15.14, OBSERVED); the DOS-frame
planner walked every leg in T15e. Brief: Replay the stored route through both models and find the first
disagreement (frame, turn sense, wall byte order W,S,E,N from T15.8, or the 11 hand-opened edges of T15c). If
`gfx_p11_dos_route.py` replays it, make it the route tool for this build and add a replay test; else write a
replay/record helper that stores keys plus the expected readout per step and re-plans from the readout, including
the two DOS facts (secret door swallows the next key; three-key bursts with 2 s pauses). Static only.

**T-Q9 Root-pack assembly for DOS (static, copy only).** Owned: `tools/gfx_pack_dos.py` (extend: DISK1 `TITLE.TLB`
set 1, DUNGCOM decided by T-Q4), `tools/gfx_build_module.py`/`.json` (package step), `tests/test_gfx_p4_pack.py`,
`tests/test_gfx_build_module.py`; NEW `docs/gfx-q9-root-pack.md`. Tests: those two plus
`tests/test_gfx_p4_idplan.py`, `tests/test_gfx_title_convert.py`, `tests/test_gfx_build_dungcom.py`. Input facts:
`gfx_pack_dos.py` takes a stock DISK2 only (`--stock`), the title is root DISK1 (D5d, OBSERVED); install/restore
round-trips were done on a DISK2 copy (P4, MEAS). Brief: Extend the pack spec so one per-area package carries
DISK2 `8X8DC.TLB`, the BACK variant, the DUNGCOM decision (no root patch if T-Q4 shows the orc colours come from
its own file) and DISK1 `TITLE.TLB`, with stock-hash refusal per disk. Make `install.ps1`/`restore.ps1` handle two
disk folders. Dry run on a COPY under `data/work/gfx-q9/copy/` only: install, refused second install, restore,
area 3 -> area 8 switch; every file back to stock sha256. Never `-Target` a `G:\` path.

**T-Q10 G-ECL E1 verdict (static).** Owned: `tools/ecl_por_e1.py` (extend only, tests, defaults unchanged),
`tests/test_ecl_por_e1.py`; NEW `docs/gfx-q10-ecl-e1-verdict.md` (gfx- name per the round's file rule). Input
facts: 30 observed strings in 3 blocks (ECL1#18, ECL2#15, ECL2#20) all decode (T15.4, MEAS); E1 needs >= 5
events; ON_GOTO fall-through and 0x34 semantics unverified. Brief: Count distinct EVENTS (not strings) matched
per block, using only already observed original-game text (`data/work/por-ecl-context-reload12`, the por-text gate
runs, `docs/por-ecl-menu-walk-1-18.md`). Search those sources for any observed text from blocks beyond the three.
Report MET or NOT MET; if NOT MET, state that more evidence needs a person playing PoR (the codeword is typed by
a person, never by a tool) and list the five cheapest events to observe. Do not plan E3/E5.

**T-Q11 Repo hygiene list (static, no deletion).** Owned: NEW `tools/gfx_q11_workdir_census.py` (read-only),
`tests/test_gfx_q11_workdir_census.py`, `docs/gfx-q11-hygiene.md`. Brief: Measure size and newest file date of
every `data/work` folder (95 `frua-dos-backup-*` folders, 55 MB; por-text 426 MB, dosbox-x 145 MB, openua-build
84 MB, por-route-live 81 MB, gfx-a4-var 78 MB; four `data/work/tmp*`, as stated in the round brief; re-measure).
For each, say which tool regenerates it (and the command) or that it holds unique evidence (DOS runs, shots).
Mark which backups are cited in a log entry and must stay (T15a-r6, T15b, T15c, T15d, T15e, D5a, D5c, D5d, D5e).
List untracked `save/` and `.claude/settings.json` for the user decision. Delete nothing.

**T-Q12 Doc bookkeeping (orchestrator, after the others).** Owned: `docs/gfx-d5-dungcom.md` (status header only:
'superseded on the palette question by gfx-d5b/d5c'), `docs/gfx-port-plan.md` (status section), and the four
orchestrator docs. Tests: `tests/test_por_notes_index.py`, `tests/test_por_tools_overview.py`,
`tests/test_por_evidence_status.py`, `tests/test_por_index_relation.py`, `tests/test_por_area_evidence.py`. Brief:
Add plan log entries T16.x for each round-Q task; add index/overview rows only where the tests demand them; fix
the split T15.19 heading; keep the existing uncommitted path repairs. No commit unless the user asks.

**T-Q13 Full-size areas 1 and 4 (DOS).** Owned: NEW `docs/gfx-q13-fullsize-1-4.md`. Uses
`tools/gfx_build_module.py --steps walls` into `data/work/gfx-q13/` with mode full (config copy, not the shipped
config). Input facts: areas 1 and 4 ship cropped (T15.12); full is predicted higher but unmeasured (HYPOTHESIS).
Brief: Build full-size masters for areas 1 and 4, validate with `tools/gfx_walls_validate.py`, run in DOS with the
P11 designs (`POR1B18`, `POR4B21`), score with `tools/gfx_p11_dos_score.py` at the cells measured before. Stops 3.
Only after T-Q3: if T-Q3 finds a size limit, check the area-1/4 full masters against it first.

**T-Q14 Decision log.** Owned: none (the orchestrator puts section 5 to the user). No agent decides any item.

## 3. DOS schedule

One DOS agent at a time, Haiku only, in the allowed windows (Sat/Sun any time; weekdays outside 06:00-15:00).
Each run: backup to `data\work\frua-dos-backup-Q<n>` (SAVE, START.DAT, design folder, plus every root file the run
changes), message the user before every stop/restart, screenshots in `data\work\frua-dos-shots\Q<n>\`.

| Order | Run | Tasks | Stops (cap 5) | Gate |
|---|---|---|---|---|
| 1 | Q-D1 portrait + two monsters | T-Q7, T-Q6 | 3: woman variant, two-monster variant, restore | T-Q6/T-Q7 static parts done |
| 2 | Q-D2 combat sets and orc palette | T-Q4 | 4: set 2, set 5, orc + stock root, restore | T-Q4 static done |
| 3 | Q-D3 residuals | T-Q2 | 3: area 1, area 6, restore | T-Q2 candidate exists (else skip) |
| 4 | Q-D4 area-2 single-area full-size | T-Q3 | 2: POR2B20 full, restore | only if T-Q3 static leaves the cause open |
| 5 | Q-D5 full-size areas 1 and 4 | T-Q13 | 3: area 1, area 4, restore | after Q-D4 (or T-Q3 closed) |
| 6 | Q-D6 area-7 candidate | T-Q1 | 2: area 7 candidate, restore | only if T-Q1 built a candidate |

Restore check at the end of every run (all must hold, written in the agent's doc): `cmp` of every changed file
against the run's backup; hashes as recorded in T15.13/D5b: `DISK2\8X8DC.TLB` 38504021, `BACK` e3b8, `DUNGCOM`
d3b1eaa7, `CPIC` 425db34d, `WILDCOM` 2845d29a, `PORSLICE.DSN\GEO010.DAT` 63ef63de, `START.DAT` e2c1edc5;
`DISK1\TITLE.TLB` cmp-equal to the install's stock file; no `DUNG1*`, `CPIC1*`, `PICF1*` left in PORSLICE; the
window running the area-2 walls build with its PID named in the report. A run that cannot restore stops there and
reports; the next run does not start until the orchestrator has checked the restore.

## 4. Parallelism

- Can run at the same time (static, disjoint owned files): T-Q1, T-Q3 (static part), T-Q5, T-Q8, T-Q10, T-Q11,
  and the static parts of T-Q2, T-Q4, T-Q6, T-Q7. `tools/gfx_a2b_view_diff.py`, `gfx_walls_validate.py` and
  `gfx_p11_dos_score.py` are read-only for everyone this round, so T-Q1/T-Q2/T-Q3 do not collide.
- Sequential: all DOS runs (section 3 order). T-Q9 after T-Q4 (DUNGCOM decision) and alone on
  `tools/gfx_pack_dos.py` and `tools/gfx_build_module.*`. T-Q13 after T-Q3. T-Q12 last.
- No static agent runs real-data tests that read `data/work/frua-dos` (e.g. `tests/test_por_group2_wall_census.py`)
  while a DOS run is active: the DOS agent swaps files in that work copy.
- Model gate: at most one Haiku/NT agent per DOS run; static Haiku agents may run in parallel inside the
  allowed windows only.

## 5. Decisions the USER must make (not decided here)

1. G-ECL E5: integrate with upstream (branch/subtree, rebase/merge, or a patch set) versus keep the conversion to
   FRUA as the main path.
2. Untracked `save/` (1.sav-3.sav) and `.claude/settings.json`: commit, add to `.gitignore`, or leave untracked.
3. Pruning: whether to delete the `frua-dos-backup-*` folders, the `data/work/tmp*` leftovers and the large
   regenerable build folders, and which ones (T-Q11 lists; agents never delete).
4. Whether any title or packaging change (root `TITLE.TLB`, 8X8DC/BACK/DUNGCOM packs) goes into a real install
   (`G:\Games\Unlimited Adventures` or another). Agents never install; the user runs the install script.
5. (From T-Q4/T-Q9) whether the DOS package patches the root DUNGCOM palette at all, if the orc's colours prove to
   come from its own file (affects stock pictures, 644 px counted in P3, MEAS).
6. (From T-Q5) whether to drop PoR CBODY entries to fit FRUA's 100, and which.

## 6. Risks and what blocks a task

- Model window: a weekday 06:00-15:00 start blocks every Haiku task until 15:00; no substitution.
- Stop budget: any run that needs a 6th stop ends at 5 and reports the rest as not done (D5 precedent).
- T-Q2/T-Q1/T-Q3 DOS runs are blocked if the static task finds no candidate (no blind DOS run).
- T-Q4 is blocked if the DungCom header byte cannot be located in boot.c; then only the orc-palette variant runs.
- T-Q6 is blocked if no TEST-ONLY event can hold two monster ids without a converter change outside owned files;
  fallback: two separate combats in one run.
- T-Q7 is blocked if text 136 has no event in the area-2 design (it may be outside the slice); then the doc says so.
- T-Q8: if the stored route came from the T15c design with 11 opened edges, it cannot replay on the walls build by
  design; the recorder path is then the answer, not a fix.
- T-Q9: a two-disk restore error could leave the copy changed; the dry run is on a copy under `data/work` only and
  refuses `G:\` targets.
- T-Q10 cannot reach E1 without new PoR observations, which need a person at the codeword (never a tool).
- Stray keys: a TEST typed outside the UA prompt opens the module editor (T15.19); agents check the screen first and
  never save in the editor (verify GEO010 hash).
- Real-data tests that read the DOS work copy can fail while a run is active (stale expectations, T15.3/T15.15).
- 45 test errors from the missing C compiler on this machine are pre-existing and not a regression signal.
