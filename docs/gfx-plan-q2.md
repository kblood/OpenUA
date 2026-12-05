Status: PLAN (no new evidence). playable: false.

# G-ART / G-ECL round Q, wave 2: plan (2026-11-28)

Planning document only. It records no new observation; every state claim is copied from an existing doc and
carries a label. Labels: OBSERVED = seen on a screenshot (path) or read from a file; MEAS = measured from files;
ASSUME = taken without proof; HYPOTHESIS = not settled.

Sources read: `docs/gfx-plan-q.md` (baseline), `docs/gfx-q1-area7-residual.md`, `docs/gfx-q3-area2-hang.md`,
`docs/gfx-q8-route-replay.md`, `docs/gfx-q10-ecl-e1-verdict.md`, `docs/gfx-q11-hygiene.md`, and the GOAL G-ECL,
GOAL G-ART, PLAN P and T15.15 headings of `docs/por-conversion-plan.md`. Every existing tool, test, design and doc
named below was checked with `ls` on 2026-11-28 (OBSERVED), except files marked NEW.

Where a file disagrees with the baseline plan (found while planning, OBSERVED by `ls`):
- T-Q11 wrote `tools/gfx_q11_hygiene.py` / `tests/test_gfx_q11_hygiene.py`, not the planned
  `gfx_q11_workdir_census.py`. T-Q8 wrote `docs/gfx-q8-route-replay.md`, not `docs/gfx-q8-route.md`. T-Q12 uses the
  names on disk.
- `tests/test_gfx_build_dungcom.py` exists; `tools/gfx_build_dungcom.py` does not. No task assumes that tool.
- The baseline lets T-Q9 extend `tools/gfx_pack_dos.py` and `tools/gfx_build_module.*`. This wave's brief allows
  NEW files only, so T-Q9 is re-scoped to a NEW wrapper (section 2). Existing tools stay unedited this wave.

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
  (it LOOKS like a codeword check: 'RULE BOOK, PAGE (n) / WHAT IS WORD # n ...'; the GOG release accepts any word;
  user 2026-12-02) is answered with the keys T E S T ENTER, only at that prompt (twice before, a stray TEST at the main menu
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

Wave-2 additions (they narrow, never relax, the rules above):
- Owned files are NEW files only: `tools/gfx_*.py`, `tests/test_gfx_*.py`, `docs/gfx-*.md`. Generated results go under
  `data/work/gfx-q2/<task>/` (e.g. `data/work/gfx-q2/t-q4/`), never committed. No existing tool, test or config
  is edited in wave 2 (this includes `tools/gfx_p11_dos_route.py`, see decision O1).
- While a DOS run is active, no static agent reads or writes `data/work/frua-dos` and no agent runs a test that does
  (e.g. `tests/test_por_group2_wall_census.py`). Static agents read the area-2 walls design from the backup
  `data/work/frua-dos-backup-D5e/PORSLICE.DSN` (the copy T-Q8 used, MEAS sha 63ef63de for GEO010), never the live copy.

## 1. Scope

**Closes in wave 2** (baseline exit criteria, `docs/gfx-plan-q.md` section 1):
- (a) finishes: area-1 floor step and area-6 row 16 get a static diagnosis (T-Q2), which also takes over T-Q1's
  open next step (the rows 44-47 band, below); the area-2 hang is settled or narrowed by Q-D4 + T-Q13.
- (b) combat sets 2-5 and the orc palette source (T-Q4, Q-D2). (c) a second monster picture and the id-25 portrait
  (T-Q6, T-Q7, Q-D1). (d) CBODY read rule and 128 -> 100 proposal (T-Q5). (f) root-pack dry run on a COPY (T-Q9).
  (h) bookkeeping (T-Q12). (i) work copy ends on the area-2 walls build after every DOS run.
- Already closed in wave 1 (recorded, not reopened): (e) the stored orc route replays statically to 13,1 / event 17
  (`docs/gfx-q8-route-replay.md`, MEAS); (g) E1 verdict written, MET per print site / NOT MET per block
  (`docs/gfx-q10-ecl-e1-verdict.md`, MEAS; the unit is decision U7); hygiene list (`docs/gfx-q11-hygiene.md`).

**Out of scope** (no agent does these): any commit, push or merge; any change to a real install
(`G:\Games\Unlimited Adventures` or another; T-Q9 works on a copy only); anything touching a PoR copy-protection
codeword; committing anything under `data/`; deleting or moving any `data/work` folder, `save/` or
`.claude/settings.json`; editing `tools/por_slice_route.py`, `tools/gfx_p11_dos_route.py` or any `por_*` file; the
CBODY DOS probe (recipe only); the PORSLICE "GEO028..033 removed" slice test and the per-set bisection (both only
proposed, section 4); G-ECL E2-E5; any decision listed in section 5.

**Facts from wave 1 that change wave 2** (all copied):
- T-Q1: the area-7 mismatch is wall colour drawn as sky (index 11) in pane rows 44-47, the same rows as the area-1
  floor step (MEAS, `docs/gfx-q1-area7-residual.md` section 3). Pane offset refuted, WALLDEF spill no effect (MEAS).
  No candidate; next step is a per-call draw map of the walk calls that cover rows 44-47 (HYPOTHESIS cause 1).
  The a2b 8,1 S figures in `data/work/gfx-T15e/diag-area7/report.json` are invalid (MEAS).
- T-Q3: the masters do not explain the hang; the untested candidate is the single-area P11 design
  `data/work/gfx-p11/2/POR2B20.DSN` with `data/work/gfx-a3h/area2/full-r0/8X8DC.TLB` (MEAS, section 5 there). That
  is Q-D4, running now; its result (`docs/gfx-q-d4-run.md`) is NOT assumed here.
- T-Q8: `R_A3_orc_fight_only` replays with `tools/gfx_q8_route_replay.py` (id 0 = open, order N,E,S,W,
  left = facing-2) (MEAS); `tools/gfx_p11_dos_route.py` refuses the same 0x0F edge (MEAS). D5e reached 13,1 in DOS
  with that route (OBSERVED, `data\work\frua-dos-shots\D5e\V1-06-after-route.png`).

## 2. Tasks

Common to every task: owner is one Haiku agent (Claude NT, `claude-haiku-5-5`) unless marked orchestrator; acceptance
always includes "the task's new test file passes in ONE pytest run with the two env vars, the listed existing tests
still pass unchanged, the doc labels every claim, stops used stated". Static tasks use 0 stops.

| ID | Owned NEW files | Results dir | Depends on | Blocks |
|---|---|---|---|---|
| T-Q4 | `tools/gfx_q4_dungcom_set.py`, `tests/test_gfx_q4_dungcom_set.py`, `docs/gfx-q4-combat-sets.md` | `data/work/gfx-q2/t-q4/` | - (T-Q8 done) | Q-D2, T-Q9 |
| T-Q5 | `tools/gfx_q5_cbody.py`, `tests/test_gfx_q5_cbody.py`, `docs/gfx-q5-cbody.md` | `data/work/gfx-q2/t-q5/` | - | decision U6 |
| T-Q6 | `tools/gfx_q6_two_monster.py`, `tests/test_gfx_q6_two_monster.py`, `docs/gfx-q6-other-monsters.md` | `data/work/gfx-q2/t-q6/` | - | Q-D1 |
| T-Q7 | `tools/gfx_q7_portrait25.py`, `tests/test_gfx_q7_portrait25.py`, `docs/gfx-q7-portrait-25.md` | `data/work/gfx-q2/t-q7/` | - | Q-D1 |
| T-Q2 | `tools/gfx_q2_residuals.py`, `tests/test_gfx_q2_residuals.py`, `docs/gfx-q2-residuals.md` | `data/work/gfx-q2/t-q2/` | T-Q1 (done) | Q-D3, Q-D6, T-Q13 |
| T-Q9 | `tools/gfx_q9_root_pack.py`, `tests/test_gfx_q9_root_pack.py`, `docs/gfx-q9-root-pack.md` | `data/work/gfx-q2/t-q9/` (copy under `copy/`) | T-Q4 static | decision U4, U5 |
| T-Q13 | `tools/gfx_q13_fullsize.py`, `tests/test_gfx_q13_fullsize.py`, `docs/gfx-q13-fullsize-1-4.md` | `data/work/gfx-q2/t-q13/` | T-Q2, T-Q3 (done), Q-D4 result | Q-D5 |
| T-Q12 | orchestrator edits; Haiku drafts NEW `docs/gfx-q12-bookkeeping.md` | - | all others | - |
| T-Q14 | Haiku drafts NEW `docs/gfx-q14-decision-log.md`; orchestrator asks the user | - | all others | - |

**T-Q4 Combat sets 2-5 and orc palette source (static, then Q-D2).** Inputs: the set id comes from the map header
via boot.c `l3f24` (HYPOTHESIS, baseline); converted GEOs write no set id (MEAS, baseline); `tools/gfx_dungcom_pack.py`
writes per-set markers (`perid-markers`, OBSERVED baseline); orc `CPIC1003.TLB` and the A4e baseline `80e70be8`
(baseline). Work: find the header byte `l3f24` reads (read-only `src/engine/boot.c`); write three TEST-ONLY variants
of the area-2 design copied from the D5e backup: set 2, set 5 (each with all five marker sets and
`TEST-ONLY-DO-NOT-SHIP.txt`), and orc `CPIC1003.TLB` with the STOCK root DUNGCOM. Read the palette item inside
`CPIC1003.TLB` and diff it with `80e70be8`; predict the orc colours with and without the root patch. Output: doc with
the header offset and its boot.c citation, the three variant paths, the predicted screens, a ready Q-D2 brief (start
cell and route: combat hook start as D5e did, `R_A3_orc_fight_only` via `gfx_q8_route_replay.py` as fallback).
Acceptance: variants read back (header byte = 2 / 5, files present, orc file hash recorded); tests also
`tests/test_gfx_dungcom_pack.py`, `tests/test_gfx_combat_pack.py`, `tests/test_gfx_a4e_combat_palette.py`.
If the header byte is not found: only the orc-palette variant is prepared and the doc says so (baseline risk).

**T-Q5 Party icons CBODY (static only).** Inputs: root `CBODY.TLB` 100 items vs PoR `CBODY.DAX` 128 (24x24, 4bpp)
(MEAS, `docs/gfx-a8-other-classes.md`); plain `CBODY` name read at boot.c:86090, no per-id probe (MEAS), so root-only
predicted (HYPOTHESIS). Work: confirm the read path (plain open vs binder; folder), decode both libraries, derive what
a FRUA item index means from FRUA's own use, propose a 128 -> 100 mapping listing every dropped PoR entry, contact
sheet in the results dir, a DOS probe recipe (marker CBODY in design folder, then in root) NOT run. Output:
`docs/gfx-q5-cbody.md`. Acceptance: boot.c line citations; mapping table covers 128 PoR entries (mapped or dropped)
and 100 FRUA slots; tests also `tests/test_gfx_a8_strings.py`. No drop is decided (decision U6).

**T-Q6 Other monsters (static, then Q-D1).** Inputs: 21 CPIC files built by P3, only ORC 3 and KOBOLD 1 bound
(T15.1, MEAS); alias ids HOBGOBLIN 4 and TROLL 9 unchecked (baseline). Work: pick two P3 monsters other than the orc
with clearly different pictures (one alias id preferred); write a TEST-ONLY copy of the area-2 design (from the D5e
backup) with one combat event listing both ids, their `CPIC1<id>.TLB` files, and the P3 root palette patch as in
T15.10; prepare the screen classifier (from `tools/gfx_dungcom_dos_compare.py` or the T15c colour check, imported,
not edited); fallback: two separate combats if one event cannot hold two ids without a converter edit. Acceptance:
variant read-back (event record lists both ids; files present with hashes); classifier test on a synthetic frame;
tests also `tests/test_gfx_p3_combat_all.py`.

**T-Q7 Portrait id 25 / text 136 (static, then Q-D1).** Inputs: id 25 = HEAD2 25 over BODY1 25, pairing by eye (D5d,
ASSUME); `bind_bytes` takes a 0-based ENCR index (D5e, MEAS). Work: find the 0-based event index and hook cell of
text 136 in the area-2 design (D5e three-way method, written in the doc); build `PICF1234.TLB` and the variant with
`tools/gfx_portrait_check.py --variant ... --composite-id 25 --entry <hook>` (tools used unchanged); the new tool
only wraps the read-back check. The baseline gave T-Q7 a doc only; a small NEW tool+test is added so the read-back
is tested. Acceptance: read-back matches (event index, hook cell, composite id); tests also
`tests/test_gfx_portrait_check.py`, `tests/test_gfx_portrait_compose.py`. If text 136 has no event in the slice: the
doc says so and Q-D1 drops the woman variant.

**T-Q2 Area-1 floor step, area-6 row 16, and the rows 44-47 band (static; DOS only with a candidate).** Inputs: 32
grey px at area-1 4,7 S rows 44-47 cols 0-15 covered by no piece in any walk call (T15.5, MEAS); stock BACK does
not remove the area-6 row-16 residual (T15.8, OBSERVED) while the model predicts 1.000 at 5,9 S (baseline); T-Q1
band (above) and `data/work/gfx-q1/gfx_q1_area7_diag.json` (MEAS). Work: (1) the per-call draw map T-Q1 asked for:
for area-1 4,7 S, area-7 7,4 S / 8,1 S and area-6 5,9 S, list each PoR walk call whose piece covers pane rows 44-47
(and row 16), and mark which of them the engine model draws (`tools/gfx_a2b_view_diff.py`, read-only, each view
with its OWN capture; this also gives the missing valid 8,1 S figure); (2) read the backdrop / floor / horizon path
in `src/engine/boot.c` read-only; (3) compare stock HEIRS shots already in `data\work\frua-dos-shots\` for the same
geometry; (4) if one rule explains areas 1 and 7, build one candidate (master or BACK variant via
`tools/gfx_dos_backdrop.py` parameters, tool unchanged) and predict scores. Output: ranked causes for each residual,
whether the area-1 step and the area-7 band are one rule (MEAS or HYPOTHESIS), candidate paths or "no candidate".
Acceptance: per-call table for all four views; tests also `tests/test_gfx_walls_validate.py`,
`tests/test_gfx_p11_dos_score.py`, `tests/test_gfx_q1_area7_diag.py`. No blind DOS run: Q-D3/Q-D6 are skipped
without a candidate.

**T-Q9 Root-pack dry run on a COPY (static, after T-Q4 static).** Inputs: `gfx_pack_dos.py` takes a stock DISK2 only
(`--stock`); the title is root DISK1 (D5d, OBSERVED); P4 round-trips on a DISK2 copy (MEAS). Work: NEW
`tools/gfx_q9_root_pack.py` imports `gfx_pack_dos.py` / `gfx_build_module.py` (unedited) and builds one per-area
package carrying DISK2 `8X8DC.TLB`, the BACK variant, DUNGCOM and DISK1 `TITLE.TLB`, with per-disk stock-sha256
refusal and two-disk install/restore scripts. Because decision U5 is open, it builds BOTH DUNGCOM variants (root
palette patch as shipped now; no patch) and marks neither as the default. Dry run under
`data/work/gfx-q2/t-q9/copy/` only: install, refused second install, restore, area 3 -> area 8 switch; every file back
to stock sha256 on DISK1 and DISK2. The tool refuses any target outside `data/work/gfx-q2/`. Acceptance: test
asserts the round trip and the refusal of a `G:\` target; tests also `tests/test_gfx_p4_pack.py`,
`tests/test_gfx_build_module.py`, `tests/test_gfx_p4_idplan.py`, `tests/test_gfx_title_convert.py`,
`tests/test_gfx_build_dungcom.py`. The stock copy is taken from `G:\Games\Unlimited Adventures` read-only.

**T-Q13 Full-size areas 1 and 4 (static, then Q-D5).** Inputs: areas 1 and 4 ship cropped (T15.12); full predicted
higher, unmeasured (HYPOTHESIS); T-Q3 table (MEAS). Work: build full-size masters for areas 1 and 4 with
`tools/gfx_build_module.py --steps walls` from a config COPY into the results dir (shipped config untouched);
validate with `tools/gfx_walls_validate.py`; run `tools/gfx_q3_hang_compare.py` on them against `full3`; branch on
Q-D4 (section 4). Acceptance: both masters validate with 0 problems or the doc lists the problems; compare table
written; tests also `tests/test_gfx_walls_validate.py`, `tests/test_gfx_q3_hang_compare.py`.

**T-Q12 Doc bookkeeping (last; orchestrator edits).** A Haiku agent drafts `docs/gfx-q12-bookkeeping.md`: plan-log
entries T16.x for every round-Q task with the names on disk, the d5 header line ('superseded on the palette question
by gfx-d5b/d5c'), the fix for the split T15.19 heading, and the result of one run of `tests/test_por_notes_index.py`,
`tests/test_por_tools_overview.py`, `tests/test_por_evidence_status.py`, `tests/test_por_index_relation.py`,
`tests/test_por_area_evidence.py`, `tests/test_por_abnormal_consumers_audit.py` (the last because T15.15 had to curate
new gfx tools there, OBSERVED). The orchestrator applies the edits to the four orchestrator docs, keeps the
uncommitted path repairs in `docs/por-conversion-plan.md`, then runs the full suite once. No commit.

**T-Q14 Decision log (last).** A Haiku agent drafts `docs/gfx-q14-decision-log.md`: section 5 below, each item with
the wave-2 evidence that bears on it and the tasks it blocks. The orchestrator puts it to the user. No agent decides.

## 3. Parallel static wave

Today is Saturday 2026-11-28 and tomorrow Sunday (MEAS, `date`): Haiku is allowed all day. Monday 2026-11-30
06:00-15:00 is forbidden; nothing starts or continues there, and nothing moves to another model.

| Slot | Runs together (max 4 Haiku) | Why disjoint |
|---|---|---|
| S1 (now, during Q-D4) | T-Q4, T-Q6, T-Q7, T-Q2 | own NEW files and own results dirs; area-2 design read from the D5e backup, not `data/work/frua-dos`; `gfx_a2b_view_diff.py`, `gfx_walls_validate.py`, `gfx_p11_dos_score.py`, `gfx_portrait_*` used read-only |
| S2 (first free slot) | T-Q5 | reads boot.c and the installs read-only |
| S3 (after T-Q4) | T-Q9 | only task writing a package; works under `data/work/gfx-q2/t-q9/copy/` |
| S4 (after T-Q2 and the Q-D4 result) | T-Q13 static | own results dir |
| S5 (after all, no DOS active) | T-Q12 draft, T-Q14 draft | docs only; T-Q12's test run reads index docs only |

Rules: no agent reads or writes `data/work/frua-dos` while Q-D4 or any later DOS run is active; a DOS agent never
runs at the same time as T-Q12's tests or the full suite. A static agent counts against the 4-agent cap; the DOS
agent is a fifth only if the orchestrator keeps the static count at 3 or fewer while it runs (ASSUME: the cap in the
brief counts static agents; when unsure, run 3 static + 1 DOS).

## 4. DOS schedule

One DOS agent at a time, Haiku only, allowed windows only (Sat/Sun any time; weekdays outside 06:00-15:00). Each
run: backup to `data\work\frua-dos-backup-Q<n>` (SAVE, START.DAT, design folder, every root file it changes);
message the user before EVERY window stop or restart; screenshots in `data\work\frua-dos-shots\Q<n>\`; max 5 stops;
start `tools/por_frua_dos.py start --visible` without `-I`; keys T E S T ENTER only at UA's own prompt after the
screen is checked; the next run starts only after the orchestrator has checked the previous restore.

| Order | Run | Tasks | Stops | Gate (must hold before start) |
|---|---|---|---|---|
| 0 | Q-D4 area-2 single-area full-size | T-Q3 | 2 (running now) | - |
| 1 | Q-D1 portrait + two monsters | T-Q7, T-Q6 | 3: woman variant, two-monster variant, restore | T-Q6 and T-Q7 static accepted; Q-D4 restore checked |
| 2 | Q-D2 combat sets and orc palette | T-Q4 | 4: set 2, set 5, orc + stock root, restore | T-Q4 static accepted (header byte found; else 2: orc + stock root, restore) |
| 3 | Q-D3 residuals | T-Q2 | 3: area 1 (`POR1B18`), area 6 (`POR6B1`), restore | T-Q2 names a candidate; else SKIPPED |
| 3b | Q-D6 area-7 candidate | T-Q1 via T-Q2 | 2: area 7 (`POR7B17`), restore | T-Q2's candidate covers area 7; may merge into Q-D3 (4 stops) |
| 4 | Q-D5 full-size areas 1 and 4 | T-Q13 | 3: area 1 (`POR1B18`), area 4 (`POR4B21`), restore | T-Q13 static accepted AND the Q-D4 branch below allows it |

**Branch on Q-D4** (`docs/gfx-q-d4-run.md`, not read here; the outcome is set by its own pass criterion in
`docs/gfx-q3-area2-hang.md` section 5):
- **DRAWS.** The hang is PORSLICE-specific (T-Q3 rank 1 or 2). Q-D5 may run on the single-area P11 designs, which
  have the same shape as the runs that worked (MEAS, T-Q3 section 2). A slice test with GEO028..033 removed (T-Q3
  rank 3) is written down as a proposal in `docs/gfx-q13-fullsize-1-4.md`; not run in wave 2.
- **HANGS.** The area-2 master (or its single-area design) is the cause (T-Q3 rank 4). Q-D5 waits. T-Q13 adds a
  static diff of the area-1/4 full masters against the area-2 full master, set by set. A per-set bisection run
  (set 14 only, 15 only, 16 only, restore = 4 stops) is proposed as Q-D4b for the orchestrator to approve; it is not
  part of wave 2 unless approved, and it runs before Q-D5.
- **INCONCLUSIVE** (setup fault, DISK READ ERROR, lost window, failed restore, or no responsive step). Nothing
  downstream of Q-D4 starts. The orchestrator first confirms the restore. If the cause was the setup, Q-D4 is
  re-briefed once with the fix; otherwise Q-D5 stays blocked and T-Q13 ends after its static part.

**Restore check, every run** (all must hold, written in the agent's doc; copied from the baseline section 3): `cmp`
of every changed file against the run's backup; hashes as recorded in T15.13/D5b: `DISK2\8X8DC.TLB` 38504021,
`BACK` e3b8, `DUNGCOM` d3b1eaa7, `CPIC` 425db34d, `WILDCOM` 2845d29a, `PORSLICE.DSN\GEO010.DAT` 63ef63de,
`START.DAT` e2c1edc5; `DISK1\TITLE.TLB` cmp-equal to the install's stock file; no `DUNG1*`, `CPIC1*`, `PICF1*` left
in PORSLICE; the window running the area-2 walls build with its PID named in the report. A run that cannot restore
stops there and reports; no further DOS run starts until the orchestrator has checked it.

Stop budget per run is at most 4 planned, leaving at least one spare under the cap of 5 (MEAS, table). A run that
would need a 6th stop ends and reports the rest as not done (baseline, D5 precedent).

## 5. Decisions the user still owns

Copied from `docs/gfx-plan-q.md` section 5 (items 1-6); U7 and O1 are new from wave 1. No agent decides any of them.
The safe default applies until the user answers: nothing deleted, nothing committed, `save/` untouched, nothing
installed into a real install.

| # | Decision (copied) | Blocks in wave 2 | Safe default meanwhile |
|---|---|---|---|
| U1 | G-ECL E5: integrate with upstream (branch/subtree, rebase/merge, or a patch set) versus keep the conversion to FRUA as the main path. | none (out of scope) | no E5 work |
| U2 | Untracked `save/` (1.sav-3.sav) and `.claude/settings.json`: commit, add to `.gitignore`, or leave untracked. | any future commit; T-Q12 only records it | leave untracked, untouched |
| U3 | Pruning: whether to delete the `frua-dos-backup-*` folders, the `data/work/tmp*` leftovers and the large regenerable build folders, and which ones (T-Q11 lists; agents never delete). | nothing in wave 2 (T-Q11 sub-items 1-7, incl. `frua-dos-backup-T14h`, fold in here) | delete nothing; new `-Q<n>` backups are kept |
| U4 | Whether any title or packaging change (root `TITLE.TLB`, 8X8DC/BACK/DUNGCOM packs) goes into a real install (`G:\Games\Unlimited Adventures` or another). Agents never install; the user runs the install script. | any use of the T-Q9 package beyond the copy | T-Q9 dry run on a copy only |
| U5 | (From T-Q4/T-Q9) whether the DOS package patches the root DUNGCOM palette at all, if the orc's colours prove to come from its own file (affects stock pictures, 644 px counted in P3, MEAS). | T-Q9's default variant; needs Q-D2's orc-with-stock-root result first | T-Q9 builds both, marks neither default; shipped `gfx_build_module.json` unchanged |
| U6 | (From T-Q5) whether to drop PoR CBODY entries to fit FRUA's 100, and which. | any CBODY build or probe after T-Q5 | T-Q5 proposes only |
| U7 | NEW (from T-Q10): which unit counts as an E1 "event": print site (MET, 30) or ECL block (NOT MET, 3) (MEAS, `docs/gfx-q10-ecl-e1-verdict.md`). | the E1 status wording in T-Q12's plan log | record both verdicts side by side |
| O1 | NEW (from T-Q8, orchestrator not user): fix `gfx_p11_dos_route.passable` to the id-0 rule with tests, or keep it and use `gfx_q8_route_replay.py` on the walls build. | none (wave 2 edits no existing tool; DOS runs start on the hook or replay with the T-Q8 tool) | keep it unedited |

## 6. Risks and test budget

Test budget:
- One pytest run at a time per agent, only the task's own file plus the listed existing files, with
  `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`.
- Full suite once per wave, by the orchestrator in T-Q12, with no DOS run and no other agent active: last record
  11m45s, 7876 passed, 480 skipped, 45 errors (OBSERVED, T15.15). The 45 errors are environment-only
  (FileNotFoundError, no C compiler on this machine: `test_artconv_c`, `test_installer`, `test_instdisk`,
  `test_uaconv`, `test_xmi2slb_c`; OBSERVED T15.15) and are not a regression signal. Any other error or failure is.
- Real-data tests that read the DOS work copy (`tests/test_por_group2_wall_census.py`) can fail or skip while the
  work copy holds a test build (OBSERVED, T15.15); they are not run during a DOS run.

Risks (each with what it blocks):
- Model window: a weekday 06:00-15:00 start blocks every Haiku task until 15:00; no substitution (rule 0).
- Q-D4 result unknown (HYPOTHESIS until read): blocks Q-D5 and T-Q13's branch; INCONCLUSIVE may cost one re-run.
- T-Q4: header byte not found in boot.c -> Q-D2 shrinks to the orc-palette check (2 stops); sets 2-5 stay open.
- T-Q4/U5: the orc palette source is settled only by Q-D2 (DOS), not by the static diff; T-Q9's default waits.
- T-Q6: no event can hold two ids without a converter edit -> two combats; if that needs a converter edit too, the
  run is blocked (no existing tool is edited this wave).
- T-Q7: text 136 may be outside the slice -> Q-D1 drops the portrait part; the doc says so.
- T-Q2: no candidate -> Q-D3 and Q-D6 are skipped; areas 1, 6, 7 stay diagnosed, not fixed. The area-1 step and
  the area-7 band sharing rows 44-47 is a coincidence until the per-call map shows one rule (HYPOTHESIS).
- T-Q9: a two-disk restore error leaves the copy changed; the copy is under `data/work/gfx-q2/t-q9/copy/` only and
  `G:\` targets are refused by the tool and its test.
- T-Q12: new `gfx_q*` tools are not yet curated in `tests/test_por_abnormal_consumers_audit.py` or the overview /
  index docs (OBSERVED: no `gfx_q` in them); those tests may fail until T-Q12 adds rows (T15.15 precedent).
- Moving target: T-Q11's census was taken while agents wrote into `data/work` (OBSERVED there); re-run
  `tools/gfx_q11_hygiene.py` before any pruning the user approves.
- Stray keys: TEST outside UA's prompt opens the module editor (T15.19); agents check the screen and never save in
  the editor (verify GEO010 hash in the restore check).
