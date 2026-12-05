# G-ART round Q: T-Q11 data/work hygiene list

Status: STATIC census, read-only. Nothing under `data/work` was deleted, moved or written, and nothing
at the repo root was touched. playable: false. Snapshot taken 2026-11-28 about 14:40-14:50 local, while other
round-Q agents were still writing into `data/work` (see section 9).

Labels: MEAS = measured by the scan; OBSERVED = read from a file or a code line named here; HYPOTHESIS = inferred
from names or references and not checked further.

Tool: `tools/gfx_q11_hygiene.py` (read-only; run as `python tools/gfx_q11_hygiene.py --markdown`, about 2.5 s).
Test: `tests/test_gfx_q11_hygiene.py`, 10 passed, 0 skipped, one pytest run. Plan: `docs/gfx-plan-q.md` T-Q11.

## 1. Method

- **Size**: sum of file sizes under each top-level entry (apparent size, not cluster-rounded), in MiB (1024 x 1024),
  with file count and newest file mtime (MEAS).
- **Keep** if a doc names the folder: `docs/por-conversion-plan.md` or `docs/gfx-*.md`. A folder counts as named when
  it appears as `work/NAME` or as a hyphenated bare name of 6+ characters, or inside the plan's range form
  `frua-dos-backup-X` .. `-rN` (which cites X and X-r2 .. X-rN). `docs/gfx-plan-q.md` and this doc are not counted.
  Also keep: unique evidence (DOS shots, saves, the live work copy, DOSBox-X states), hash manifests (they follow
  their backup), and the un-cited base backup of a stage.
- **Regenerable**: not named by a doc, and a line under `tools/`, `tests/` or the Makefile names the folder and
  looks like an output (`--out`, `out=`, `write`). That line is the writer candidate. Build output and `full-suite-*`
  logs are regenerable by `make` and `make test`.
- **Prune-candidate**: an un-cited `-rN` restore point, a `tmp*` leftover, a folder named by code only as a reader or
  in a docstring, or a folder that no doc and no code names (orphan).

The writer candidates are a heuristic. I checked three by reading the line (OBSERVED): `tools/por_ecl_opcode_census.py:46`
(`--out data/work/por-ecl-opcodes`), `tools/por_ceiling_probe.py:60` (`--out data/work/por-ceiling`) and
`tools/gfx_q3_hang_compare.py:26` (`--out data/work/gfx-q3`). The rest are HYPOTHESIS until someone runs them.

## 2. Totals and the brief's figures (MEAS)

data/work top level: 324 entries, 1,219.67 MiB apparent size.

| Class | Entries | MiB |
|---|---:|---:|
| keep | 230 | 1,090.76 |
| regenerable | 22 | 84.91 |
| prune-candidate | 72 | 44.00 |

The brief's figures against this scan (the brief used MB, this table uses MiB, and some folders have grown since):

| Folder | Brief | Measured |
|---|---|---|
| `frua-dos-backup-*` (95 entries) | 55 MB | 47.47 MiB (91 folders and 4 files) |
| `por-text` | 426 MB | 424.92 MiB |
| `dosbox-x` | 145 MB | 144.75 MiB |
| `openua-build` | 84 MB | 77.19 MiB |
| `por-route-live` | 81 MB | 81.15 MiB |
| `gfx-a4-var` | 78 MB | 68.96 MiB |

**What the prune column frees, honestly:** the 72 prune-candidates total 44.00 MiB, but most of that is weak
evidence (orphans and reader-only names, section 6). The un-cited restore points and `tmp*` folders are about 1.4 MiB.
The large single items are `openua-build` (77 MiB, regenerable, but cited by the plan, so it is listed as regenerable
by override), `dosbox-x/dosbox-x.pdb` (88.7 MiB, debug symbols of the DOSBox-X binary, not evidence), and the cited
variant folder `gfx-a4-var` (69 MiB, kept by the citation rule). Each of these is a user decision (section 8).

## 3. The four `data/work/tmp*` folders (MEAS, HYPOTHESIS)

| Folder | MiB | Files | Newest |
|---|---:|---:|---|
| `tmpiv4fp601` | 0.05 | 18 | 2026-11-21 02:11 |
| `tmprnqo2z8f` | 0.04 | 18 | 2026-11-21 02:11 |
| `tmpscuh6m3s` | 0.04 | 18 | 2026-11-21 02:13 |
| `tmppbucc_m6` | 0.04 | 18 | 2026-11-21 02:13 |

Each holds `table.json` (OBSERVED: schema `openua.por-observed-text-table`, the output of
`tools/por_observed_text_table.py`), plus `data/out/...` and an `install/` folder. Class: prune-candidate.

Who wrote them: not found. `tempfile.mkdtemp` appears in only two places (OBSERVED by grep):
`tests/test_makefile_rfork.py` (prefix `makefile-rfork-`) and `tools/por_pipeline.py` (prefix `.por-pipeline-staging-`).
Neither uses the default `tmp` prefix, and neither writes into `data/work` with that name. No code in the repo sets
TMPDIR or TEMP. HYPOTHESIS: a run whose temp root pointed into `data/work` on 2026-11-21. Not cited by any doc.

## 4. The repo-root `save/` folder (OBSERVED, HYPOTHESIS)

It is outside `data/work`, untracked, and not git-ignored (`git status`: `?? save/`).

| File | Bytes | mtime (local) |
|---|---:|---|
| `save/1.sav` | 264,422 | 2026-11-19 18:12 |
| `save/2.sav` | 264,402 | 2026-11-19 18:13 |
| `save/3.sav` | 272,484 | 2026-11-19 18:14 |

- **Format** (OBSERVED): each file is a DOSBox-X save state. Its header keys include `DOSBox-X_Version`,
  `Program_Name`, `Memory_Size`, `Machine_Type` and `Time_Stamp`.
- **Writer**: DOSBox-X itself, saving a slot from its main menu, run by a person on 2026-11-19. This follows
  `docs/dosbox-x-savestates.md` ("Result of the first test" and "The first three states are not lost"). That doc names
  the repository root as the working directory of the launch as the likely cause and marks it "not verified". So the
  working-directory cause is HYPOTHESIS.
- **No repo tool writes here** (OBSERVED by grep). `tools/por_m1_capture.py` `save_dir()` returns
  `data/work/dosbox-x/work/save`, and its state backups go there too. Nothing writes to `<repo>/save/`.
- **Not checked here**: the doc says the remarks are `PoR`/`PoR2`/`PoR3` and the program is `START`. A plain ASCII scan
  of the three files found neither string, so that claim is unconfirmed by this task (the state format may encode it).
- **Contents**: game memory (the doc says so). Do not commit. Decision for the user (plan section 5, item 2): keep
  untracked, add to `.gitignore`, or move under `data/`. Nothing was done to it here.

## 5. Backups: `frua-dos-backup-*` (95 entries: 91 folders and 4 files) (MEAS, OBSERVED)

| Class | Entries | MiB |
|---|---:|---:|
| keep | 82 | 46.27 |
| prune-candidate | 13 | 1.20 |

- **Keep, cited by name**: every stage base the plan or a `gfx-*` doc names (`T14`, `T14b` .. `T14q`, `T15a`, `T15b`,
  `T15c`, `T15d`, `T15e`, `D5a`, `D5c`, `D5d`, `D5e`) and every restore point in the plan's range entries, for example
  `frua-dos-backup-T15a` .. `-r6` (T15a and T15a-r2 .. T15a-r6), `T15b` .. `-r6`, `T15d` .. `-r10`, `T15e` .. `-r6`. The
  brief's list is all kept.
- **Keep, un-cited stage base (1)**: `frua-dos-backup-T14h`. Not named by any doc. It may be the final verified backup
  of stage T14h or only the pre-stage copy; names do not settle this. USER to confirm. Its hash manifest
  `frua-dos-backup-T14h.sha256` follows it (keep).
- **Hash manifests (5)**: `frua-dos-backup-D5e.sha256`, `frua-dos-backup-T14f-live-hashes.txt`,
  `frua-dos-backup-T14h.sha256`, `frua-dos-backup-T14i.sha256` and `frua-dos-restored-D5e.sha256`. Keep with their backup.
- **Prune-candidates (13 restore points, 1.20 MiB, none named by any doc)**: `T14c-r2`, `T14c-r3`, `T14e-r2` .. `-r5`,
  `T14h-r2` .. `-r4`, `T14o-r2`, `T14o-r3`, `T15c-r2` and `T15c-r3`. The brief named T15c as a stage to keep; I kept the
  base `frua-dos-backup-T15c` (cited at plan line 895), but `-r2` and `-r3` are named in no log entry, so they are
  prune-candidates. The user should confirm.

## 6. Regenerable (22) and the named regenerator (MEAS, HYPOTHESIS)

- `openua-build` (77.19 MiB): build output of the out-of-tree WSL build, `make NOEMBED=1` (plan T12.29, line 498).
  Listed as regenerable by override. The plan cites it as a run record, not as evidence. It holds `build.log` (3.3 MB)
  and 3,152 files.
- `full-suite-*.txt` (four small logs, 0.01 MiB each, and `full-suite-20261125c.txt` at 0.14 MiB): regenerable by
  `make test` (CLAUDE.md).
- The writer-candidate folders, each with its first output line (HYPOTHESIS, the two spot-checked ones are OBSERVED):

| Folder | MiB | Writer candidate |
|---|---:|---|
| `por-ecl-opcodes` | 2.03 | `tools/por_ecl_opcode_census.py:46` (OBSERVED) |
| `por-ecl-translation` | 1.33 | `tools/por_ecl_to_frua_events.py:41` |
| `por-ecl-menu-walk` | 1.20 | `tools/por_ecl_menu_walk.py:23` |
| `por-catalog` | 0.92 | `tools/por_dax_catalog.py:46` |
| `por-ceiling` | 0.59 | `tools/por_ceiling_probe.py:60` (OBSERVED) |
| `por-coverage` | 0.52 | `tools/por_coverage_matrix.py:35` |
| `por-items` | 0.24 | `tools/por_item_decode.py:38` |
| `por-monsters` | 0.23 | `tools/por_monster_decode.py:39` |
| `por-ceiling-walked` | 0.16 | `tools/por_ceiling_walked.py:41` |
| `por-background-model` | 0.08 | `tools/por_background_model.py:31` |
| `por-ram-text-diff` | 0.07 | `tools/por_ram_text_diff.py:45` |
| `por-ecl-context` | 0.05 | `tools/por_string_context.py:50` |
| `por-background` | 0.05 | `tools/por_background_source.py:38` |
| `por-to-frua` | 0.04 | `tools/por_wallset_match.py:1251` (weak: not checked) |
| `por-text-event` | 0.03 | `tools/por_text_event.py:55` |
| `por-event-id-order` | 0.01 | `tools/por_event_id_order_test.py:40` (a tool whose name ends in `_test`) |

Regenerable is not the same as safe to delete: a rerun needs its inputs (often the install under `G:\Games`, or DOS
runs, which cannot be redone without the agents). Those inputs are not checked here.

## 7. Keep: the large folders (MEAS, OBSERVED)

- `por-text` (424.92 MiB, cited at plan line 250 and 25 more): gate JSON and text tables from DOS runs. Not regenerable
  without the runs.
- `dosbox-x` (144.75 MiB): the DOSBox-X run folder (`docs/dosbox-x-savestates.md`). Inside: `dosbox-x.pdb` 88.71 MiB
  (debug symbols of the DOSBox-X binary, not evidence), `dosbox-x.exe` 24.30 MiB, `SarasaGothicFixed.ttf` 15.90 MiB,
  `run/` 2.43 MiB, `languages/` 1.60 MiB, `states/` 0.51 MiB, `work/` 0.25 MiB (the slot-1 state). The `.pdb`, `.exe`
  and font are third-party files, restorable only by downloading DOSBox-X again (no repo tool). Shown as one folder;
  the user may choose to remove the `.pdb`.
- `por-route-live` (81.15 MiB, plan line 477), `por-heldout-live` (52.77, plan 494), `por-slice` (49.52, plan 467),
  `por-transition-live` (28.49, plan 452): live runs or route evidence.
- `gfx-a4-var` (68.96 MiB, plan 695 and 11 more) and `gfx-a3-variants` (0.81 MiB): folders named "variants" in the
  brief. They are cited, so kept by the citation rule. Pruning them is a user decision.
- `frua-dos-shots` (20.25 MiB): DOS screenshots. Unique evidence. Never delete (round Q rule).
- `frua-dos` (5.74 MiB): the live FRUA DOS work copy; ends each DOS agent on the area-2 walls build.
- `frua-dos-saves`, `frua-dos-state`, `frua-dos-saves-backup-T1315`: game state kept aside by the DOS tool; keep.

## 8. Decisions for the user (not decided here; plan section 5, items 2 and 3)

1. **Biggest regenerable item**: `openua-build` (77 MiB). Delete and rebuild with `make NOEMBED=1` in WSL, or keep?
2. **Biggest non-evidence item**: `dosbox-x/dosbox-x.pdb` (88.7 MiB). Remove, or keep with the DOSBox-X binary?
3. **Variant folders**: `gfx-a4-var` (69 MiB) and `gfx-a3-variants`. Both cited. Keep or prune?
4. **The 13 restore points and 4 `tmp*` folders**: the safe prunes (no citation, no evidence; about 1.4 MiB).
5. **Weak prune-candidates**: `por-openua-areatest-20261117b` (12.3 MiB, named only by a test reader) and the orphans
   (`por-regress` 8.85 MiB, three build logs of 3.1 MiB each, others). Check each before any deletion; some may be
   written by a tool this scan did not match.
6. **`save/`** (repo root, three DOSBox-X states): keep untracked, add to `.gitignore`, or move under `data/`.
7. **`frua-dos-backup-T14h`**: confirm whether it is the final verified backup of T14h.

## 9. Snapshot caveat and what happened during the work

- **Moving target.** Between two runs during this task, other round-Q agents added `data/work/gfx-q1`, `gfx-q3` and
  `gfx-q10`, and cited docs appeared that changed `gfx-q1` and `gfx-q10` from regenerable to keep (MEAS, a diff of the
  two outputs). Run the tool again immediately before any pruning.
- **The tool file changed under me.** `tools/gfx_q11_hygiene.py` was modified on disk during the session by something
  other than these edits (the harness reported this on three edits). I re-read it and re-ran the scan after each change.
  The final file passes the tests. Separately, my own first patch wrote backspace bytes into the writer regex (a
  non-raw string `\b`); I repaired that line and confirmed the file has no control bytes.
- **Not done**: no deletion, no move, no git commit or push, no edit to `docs/por-conversion-plan.md` or the bookkeeping
  indexes, no DOS run, no install touched.

## 10. Test and run record

- `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`
  `python -m pytest tests/test_gfx_q11_hygiene.py -q`: 10 passed in 2.37 s (one run). Stops used: 0.
- The real-tree test is read-only (listing and mtimes of `data/work` checked before and after).

## 11. OBSERVED vs HYPOTHESIS

OBSERVED: the 95 backup entries (91 folders, 4 files); the sizes in sections 2, 5, 7; the `save/` header keys and sizes
(section 4); the `tmp*` folders' `table.json` schema; the three spot-checked writer lines; `openua-build` cited at plan
line 498; `dosbox-x` subfolder sizes; the absence of any repo writer for `<repo>/save/` and of any `tmp`-prefixed
`mkdtemp` under `data/work` (grep).

HYPOTHESIS: the class of each folder (a proposal, from names and references); each writer candidate other than the
three read; the working-directory cause of `save/`; the cause of the `tmp*` folders; the stage-final status of
`frua-dos-backup-T14h`; that the `openua-build` override is right to call build output regenerable.

## Appendix A. Per-folder table (generated by `tools/gfx_q11_hygiene.py --markdown`)

Columns: folder, kind, MiB (apparent), files, newest mtime, class, basis (first citation or writer), first writer line.
Snapshot as in section 9. Sorted by class, then size.

| Folder | Kind | MiB | Files | Newest | Class | Basis | First code reference (writer candidate) |
|---|---|---:|---:|---|---|---|---|
| `por-text` | dir | 424.92 | 1001 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:250 (+25 more) | tools/por_ecl_text_catalog.py:58 |
| `dosbox-x` | dir | 144.75 | 349 | 2026-11-28 | keep | DOSBox-X run folder: work/save slot states and states/ backups (docs/dosbox-x-savestates.md) | tools/por_area_save.py:133 |
| `por-route-live` | dir | 81.15 | 162 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:477 | tools/por_encounter_events.py:175 |
| `gfx-a4-var` | dir | 68.96 | 3113 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:695 (+11 more) | tools/gfx_a3e_cell_map.py:35 |
| `por-heldout-live` | dir | 52.77 | 107 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:494 | - |
| `por-slice` | dir | 49.52 | 2978 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:467 (+28 more) | tools/gfx_event_picture.py:27 |
| `por-transition-live` | dir | 28.49 | 61 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:452 (+1 more) | tools/por_newphlan_events.py:37 |
| `frua-dos-shots` | dir | 20.25 | 811 | 2026-11-28 | keep | DOS screenshots of the agents' runs (evidence; not regenerable) | tools/por_abnormal_consumers_audit.py:250 |
| `por-survey` | dir | 16.21 | 162 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:157 (+31 more) | tools/gfx_q1_area7_diag.py:23 |
| `gfx-p10` | dir | 13.68 | 431 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:900 (+5 more) | tools/gfx_build_module.py:28 |
| `gfx-p11-build` | dir | 13.44 | 471 | 2026-11-27 | keep | cited: docs/gfx-p11-area-designs.md:50 | - |
| `gfx-a3h` | dir | 12.49 | 453 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:733 (+22 more) | tools/gfx_walls_validate.py:28 |
| `por-openua-areatest-20261117a` | dir | 12.30 | 121 | 2026-11-17 | keep | cited: docs/gfx-a2c-f1-f2.md:58 (+9 more) | tools/gfx_cpic_convert.py:46 |
| `gfx-p4` | dir | 9.64 | 106 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:871 (+14 more) | tools/gfx_p4_idplan.py:16 |
| `por-game-module` | dir | 7.89 | 423 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:442 (+2 more) | tools/por_game_module.py:97 |
| `frua-dos` | dir | 5.74 | 195 | 2026-11-28 | keep | the live FRUA DOS work copy (ends every DOS agent on the area-2 walls build; keep) | tools/gfx_q3_hang_compare.py:26 |
| `frua-dos-backup-D5d` | dir | 5.42 | 167 | 2026-11-28 | keep | cited: docs/por-conversion-plan.md:934 (+1 more) | - |
| `frua-dos-backup-T14p-r3` | dir | 5.40 | 159 | 2026-11-27 | keep | cited: docs/gfx-a4g-event-pictures.md:124 | - |
| `frua-dos-backup-T14p-r2` | dir | 5.39 | 156 | 2026-11-27 | keep | cited: docs/gfx-a4g-event-pictures.md:124 | - |
| `frua-dos-backup-T14p` | dir | 5.39 | 158 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:787 (+3 more) | - |
| `frua-dos-backup-D5e` | dir | 5.38 | 164 | 2026-11-28 | keep | cited: docs/por-conversion-plan.md:938 (+8 more) | tests/test_gfx_portrait_check.py:25 |
| `gfx-p5` | dir | 5.28 | 138 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:858 (+23 more) | tools/gfx_walls_census.py:24 |
| `por-shots` | dir | 4.22 | 17 | 2026-11-19 | keep | cited: docs/por-conversion-plan.md:642 (+6 more) | tools/gfx_a2b_view_diff.py:38 |
| `gfx-T15b` | dir | 3.92 | 346 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:885 (+10 more) | tools/gfx_portrait_check.py:19 |
| `gfx-d5` | dir | 3.85 | 274 | 2026-11-28 | keep | cited: docs/por-conversion-plan.md:923 (+14 more) | tools/gfx_dungcom_dos_compare.py:19 |
| `por-ecl-cell-flow` | dir | 3.76 | 4 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:488 | tests/test_por_ecl_cell_flow.py:417 |
| `gfx-a3` | dir | 3.45 | 211 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:684 (+16 more) | tools/gfx_a3e_cell_map.py:34 |
| `gfx-piece-partition` | dir | 2.44 | 46 | 2026-11-24 | keep | cited: docs/gfx-a0-slot-proof.md:163 (+9 more) | - |
| `gfx-palette-tests` | dir | 2.38 | 10 | 2026-11-24 | keep | cited: docs/gfx-palette-model.md:41 (+20 more) | - |
| `gfx-pic-check` | dir | 2.38 | 68 | 2026-11-24 | keep | cited: docs/gfx-picture-decode-check.md:7 | - |
| `gfx-a2c` | dir | 2.32 | 156 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:665 (+19 more) | tools/gfx_a2c_dos_por.py:14 |
| `por-wallset-opaque` | dir | 2.06 | 33 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:533 (+1 more) | - |
| `por-wallset-match-sets` | dir | 2.06 | 33 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:474 (+2 more) | tools/por_wallset_match.py:101 |
| `por-wallset-match` | dir | 2.03 | 33 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:454 (+9 more) | tools/por_wallset_match.py:87 |
| `gfx-a3e` | dir | 1.73 | 44 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:711 (+8 more) | tools/gfx_a3e_cell_map.py:37 |
| `gfx-T15d` | dir | 1.61 | 91 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:903 (+2 more) | tests/test_gfx_p11_dos_score.py:2 |
| `gfx-a4-T14h` | dir | 1.57 | 67 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:711 (+7 more) | tools/gfx_a3e_cell_map.py:36 |
| `frua-dos-backup-D5a` | dir | 1.51 | 108 | 2026-11-28 | keep | cited: docs/por-conversion-plan.md:921 (+8 more) | - |
| `por-opcode-coverage` | dir | 1.47 | 4 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:456 | tools/por_opcode_coverage.py:36 |
| `gfx-a4d` | dir | 1.38 | 25 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:763 (+10 more) | tests/test_gfx_a4e_combat_palette.py:268 |
| `por-handoff` | dir | 1.36 | 92 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:242 (+7 more) | tools/por_status_snapshot.py:25 |
| `gfx-ecl-ongoto-test` | dir | 1.27 | 12 | 2026-11-24 | keep | cited: docs/gfx-ecl-ongoto-test.md:4 (+2 more) | tools/ecl_ongoto_map.py:61 |
| `frua-dos-backup-T15e` | dir | 1.26 | 94 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:910 (+1 more) | - |
| `gfx-T14j` | dir | 1.25 | 64 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:721 (+2 more) | tests/test_gfx_p11_area_designs.py:146 |
| `por-observed-events` | dir | 1.22 | 80 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:329 (+4 more) | tools/por_observed_events.py:92 |
| `por-locked-doors` | dir | 1.20 | 75 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:503 (+1 more) | tools/por_game_module.py:1221 |
| `gfx-a2` | dir | 1.20 | 21 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:650 (+20 more) | tools/gfx_dos_backdrop.py:22 |
| `gfx-a2d` | dir | 1.19 | 167 | 2026-11-27 | keep | cited: docs/gfx-a2d-row0-bearing.md:41 (+8 more) | tools/gfx_a3e_cell_map.py:78 |
| `gfx-a4-T14i` | dir | 1.19 | 54 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:713 (+2 more) | tools/gfx_p4_idplan.py:153 |
| `gfx-T15c` | dir | 1.16 | 111 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:894 (+2 more) | tools/gfx_portrait_check.py:21 |
| `por-m1-20261119-run2` | dir | 1.07 | 4 | 2026-11-19 | keep | cited: docs/gfx-palette-tests.md:41 (+1 more) | tools/por_background_source.py:101 |
| `por-m1-20261119` | dir | 1.07 | 4 | 2026-11-19 | keep | cited: docs/por-conversion-plan.md:148 (+2 more) | tools/por_background_source.py:100 |
| `por-coverage-report` | dir | 0.95 | 4 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:492 (+2 more) | tools/por_coverage_report.py:60 |
| `por-static-text-events` | dir | 0.91 | 37 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:512 | tools/por_static_text_events.py:85 |
| `frua-dos-backup-D5c` | dir | 0.83 | 49 | 2026-11-28 | keep | cited: docs/gfx-d5c-combat-palette.md:75 (+2 more) | - |
| `frua-dos-backup-T15d` | dir | 0.83 | 48 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:903 | - |
| `frua-dos-backup-T15a-r6` | dir | 0.82 | 55 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `gfx-a3-variants` | dir | 0.81 | 54 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:686 (+1 more) | - |
| `frua-dos-backup-T15a-r2` | dir | 0.81 | 51 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15a-r3` | dir | 0.81 | 51 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15a-r5` | dir | 0.81 | 51 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15a` | dir | 0.79 | 47 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:875 | - |
| `por-transition-events` | dir | 0.76 | 64 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:458 (+1 more) | tools/por_coverage_report.py:114 |
| `frua-dos-backup-T15a-r4` | dir | 0.76 | 51 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `gfx-T14l` | dir | 0.73 | 5 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:753 (+3 more) | - |
| `gfx-a4e` | dir | 0.67 | 21 | 2026-11-27 | keep | cited: docs/gfx-a4e-combat-palette-dos.md:74 (+9 more) | tools/gfx_orc_dark_grey.py:9 |
| `por-newphlan-events` | dir | 0.66 | 32 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:472 | tools/por_coverage_report.py:115 |
| `ecl-por` | dir | 0.63 | 38 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:854 (+2 more) | tools/ecl_por_e1.py:33 |
| `gfx-d5d` | dir | 0.62 | 58 | 2026-11-28 | keep | cited: docs/gfx-d5d-title-portrait-dos.md:32 (+4 more) | tools/gfx_portrait_compose.py:24 |
| `por-plane2-census` | dir | 0.58 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:285 | tools/por_plane2_census.py:28 |
| `frua-dos-backup-T15d-r8` | dir | 0.57 | 22 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `gfx-cut-front` | dir | 0.53 | 26 | 2026-11-24 | keep | cited: docs/gfx-a0-slot-proof.md:6 (+8 more) | tools/gfx_a2b_view_diff.py:112 |
| `gfx-p2` | dir | 0.52 | 40 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:866 (+12 more) | tools/gfx_p2_event_pictures.py:27 |
| `por-monster-area-map` | dir | 0.50 | 4 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:462 (+1 more) | tools/por_monster_area_map.py:68 |
| `frua-dos-backup-T15b-r6` | dir | 0.47 | 49 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15d-r3` | dir | 0.45 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15e-r2` | dir | 0.45 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15e-r3` | dir | 0.45 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15e-r4` | dir | 0.45 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15e-r5` | dir | 0.45 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15e-r6` | dir | 0.45 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `gfx-T15a` | dir | 0.41 | 18 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:879 | - |
| `gfx-d5e` | dir | 0.41 | 49 | 2026-11-28 | keep | cited: docs/gfx-d5e-portrait-cause.md:69 (+2 more) | tools/gfx_portrait_check.py:30 |
| `frua-dos-backup-T15c` | dir | 0.41 | 49 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:895 | - |
| `por-observed-screen-class` | dir | 0.40 | 4 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:352 (+2 more) | tools/gfx_cpic_convert.py:411 |
| `ua-party-samples` | dir | 0.40 | 23 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:511 (+5 more) | tests/test_ua_make_party.py:4 |
| `ua-party-v3` | dir | 0.40 | 36 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:526 (+1 more) | - |
| `frua-dos-backup-T14q-r3` | dir | 0.39 | 47 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15b-r5` | dir | 0.39 | 48 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15b-r2` | dir | 0.39 | 46 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15b-r3` | dir | 0.39 | 46 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14q` | dir | 0.39 | 46 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:799 (+3 more) | - |
| `frua-dos-backup-T14q-r2` | dir | 0.39 | 46 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14q-r4` | dir | 0.39 | 46 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15b` | dir | 0.38 | 45 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:885 | - |
| `frua-dos-backup-T15b-r4` | dir | 0.38 | 45 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `gfx-palette-disasm` | dir | 0.38 | 20 | 2026-11-24 | keep | cited: docs/gfx-palette-disasm.md:3 (+6 more) | - |
| `gfx-a1` | dir | 0.38 | 27 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:642 (+14 more) | tools/gfx_a3_report.py:14 |
| `por-orientation-fit` | dir | 0.38 | 21 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:528 (+1 more) | tools/por_dos_orientation_fit.py:70 |
| `frua-dos-backup-T15d-r2` | dir | 0.35 | 48 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15d-r9` | dir | 0.34 | 46 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `por-ecl-selector-scan` | dir | 0.31 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:321 | tools/por_ecl_selector_scan.py:414 |
| `por-event-t97-check-v2` | dir | 0.31 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:391 | - |
| `por-event-t97-check` | dir | 0.31 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:383 (+1 more) | tools/por_event_t97_check.py:58 |
| `gfx-q3` | dir | 0.30 | 2 | 2026-11-28 | keep | cited: docs/gfx-q3-area2-hang.md:32 (+2 more) | tools/gfx_q3_hang_compare.py:26 |
| `por-slice-route` | dir | 0.30 | 39 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:476 (+9 more) | tools/por_route_compare.py:42 |
| `gfx-p3` | dir | 0.28 | 50 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:834 (+10 more) | tools/gfx_dungcom_pack.py:21 |
| `gfx-cut-side` | dir | 0.28 | 19 | 2026-11-24 | keep | cited: docs/gfx-a0-slot-proof.md:6 (+9 more) | tools/gfx_cut_side.py:4 |
| `por-ecl-word-reader` | dir | 0.27 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:363 (+1 more) | tools/por_ecl_word_reader.py:39 |
| `por-monster-pic-link` | dir | 0.24 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:377 | tools/por_monster_pic_link.py:37 |
| `por-ecl-menu-dispatch` | dir | 0.24 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:302 | tools/por_ecl_menu_dispatch.py:40 |
| `por-explore1-mismatch` | dir | 0.24 | 19 | 2026-11-20 | keep | cited: docs/gfx-palette-tests.md:40 (+1 more) | - |
| `por-observed-screen-class-v2-with-t97` | dir | 0.23 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:387 | - |
| `por-abnormal-consumers-audit-v2` | dir | 0.23 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:395 | - |
| `por-abnormal-consumers-audit` | dir | 0.23 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:390 | tools/por_abnormal_consumers_audit.py:45 |
| `gfx-frua-piece-geometry` | dir | 0.23 | 12 | 2026-11-24 | keep | cited: docs/gfx-a0-slot-proof.md:56 (+17 more) | tools/gfx_a0_slot_proof.py:64 |
| `por-event-picture-match` | dir | 0.22 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:377 (+13 more) | tools/por_event_picture_match.py:48 |
| `por-observed-screen-class-v2` | dir | 0.22 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:387 (+2 more) | tools/gfx_cpic_convert.py:95 |
| `por-pics` | dir | 0.22 | 17 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:260 | tests/test_por_pic_decode.py:136 |
| `ecl-ongoto-map` | dir | 0.20 | 8 | 2026-11-24 | keep | cited: docs/gfx-port-plan.md:61 (+1 more) | tools/ecl_ongoto_map.py:40 |
| `por-entry-flag-finder` | dir | 0.18 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:372 | tools/por_entry_flag_finder.py:47 |
| `gfx-p11` | dir | 0.18 | 41 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:912 (+8 more) | tools/gfx_p11_area_designs.py:32 |
| `por-observed-text-table` | dir | 0.17 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:328 (+1 more) | tools/por_observed_text_table.py:35 |
| `gfx-T15e` | dir | 0.17 | 44 | 2026-11-27 | keep | cited: docs/gfx-p11-area-designs.md:78 (+3 more) | tools/gfx_p11_dos_score.py:16 |
| `frua-dos-saves` | dir | 0.16 | 94 | 2026-11-27 | keep | SAVE folders kept aside by prepare --replace (tools/por_frua_dos.py saves_dir_for; game state) | tests/test_por_frua_dos.py:697 |
| `por-ecl-event-dispatch` | dir | 0.16 | 4 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:315 (+4 more) | tools/por_ecl_event_dispatch.py:41 |
| `por-ecl-cell-dispatch` | dir | 0.15 | 2 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:481 | tools/por_ecl_cell_dispatch.py:88 |
| `por-ceiling-event-link` | dir | 0.15 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:375 | tools/por_ceiling_event_link.py:59 |
| `por-ecl-entry-table` | dir | 0.14 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:313 (+7 more) | tools/por_ecl_entry_table.py:32 |
| `por-route-compare` | dir | 0.14 | 4 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:483 | tools/por_route_compare.py:66 |
| `gfx-cpic-convert` | dir | 0.14 | 220 | 2026-11-24 | keep | cited: docs/gfx-a4-inventory.md:101 (+21 more) | tools/gfx_a4c_contact.py:42 |
| `por-group2-walls` | dir | 0.13 | 8 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:531 | tools/por_wallset_match.py:273 |
| `por-ecl-head-predict` | dir | 0.13 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:362 (+1 more) | tools/por_ecl_head_predict.py:54 |
| `por-event-picture-match-failed` | dir | 0.13 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:380 (+1 more) | tools/por_event_picture_match_failed.py:48 |
| `por-abnormal-shot-owner` | dir | 0.11 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:386 (+2 more) | tools/por_abnormal_shot_owner.py:40 |
| `por-random-encounters` | dir | 0.11 | 3 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:491 | tools/por_random_encounters.py:1002 |
| `por-event-prelude-compare` | dir | 0.11 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:376 | tools/por_event_prelude_compare.py:49 |
| `por-ecl-menu-exceptions` | dir | 0.11 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:267 | tools/por_ecl_menu_exceptions.py:29 |
| `gfx-tile-census` | dir | 0.10 | 7 | 2026-11-24 | keep | cited: docs/gfx-port-plan.md:54 (+1 more) | - |
| `por-encounter-events` | dir | 0.09 | 14 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:449 (+1 more) | tools/gfx_p2_event_pictures.py:69 |
| `por-ecl-masked-dispatch` | dir | 0.09 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:318 | tools/por_ecl_masked_dispatch.py:46 |
| `por-ecl-getter-decode` | dir | 0.09 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:364 (+4 more) | tools/por_ecl_getter_decode.py:43 |
| `frua-dos-state` | dir | 0.08 | 4 | 2026-11-25 | keep | DOSBox-X state folder of the FRUA work area (user-made save states; tools/por_frua_dos.py state_dir_for) | tests/test_por_frua_dos.py:552 |
| `por-ecl-context-reload12` | dir | 0.08 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:311 (+2 more) | tests/test_por_ecl_opcode_ledger.py:131 |
| `gfx-pic-frame-check` | dir | 0.08 | 13 | 2026-11-24 | keep | cited: docs/gfx-a4-inventory.md:51 (+11 more) | tools/gfx_a4_inventory.py:180 |
| `ecl-static-events` | dir | 0.07 | 4 | 2026-11-24 | keep | cited: docs/gfx-port-plan.md:62 | tools/ecl_static_events.py:36 |
| `gfx-a4g` | dir | 0.07 | 17 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:784 (+9 more) | tools/gfx_pic_dos.py:24 |
| `gfx-a4` | dir | 0.07 | 2 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:745 (+3 more) | tools/gfx_a4_inventory.py:24 |
| `por-ceiling-outcomes` | dir | 0.07 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:282 (+2 more) | tools/por_abnormal_consumers_audit.py:165 |
| `gfx-a2b` | dir | 0.06 | 9 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:663 (+3 more) | tools/gfx_a2b_view_diff.py:41 |
| `gfx-por-region` | dir | 0.06 | 15 | 2026-11-24 | keep | cited: docs/gfx-cut-front.md:100 (+8 more) | tools/gfx_por_region.py:65 |
| `por-observed-text-table-a1` | dir | 0.06 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:368 (+4 more) | tools/por_observed_text_table_a1.py:38 |
| `por-cell-buffer-check` | dir | 0.06 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:320 (+3 more) | tools/por_cell_buffer_check.py:62 |
| `por-observed-events-a1` | dir | 0.06 | 8 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:401 | tools/por_observed_events_a1.py:71 |
| `gfx-t14q` | dir | 0.06 | 5 | 2026-11-27 | keep | cited: docs/gfx-a4h-event-picture-arm.md:85 (+2 more) | tests/test_gfx_p2_event_pictures.py:147 |
| `frua-dos-backup-T14b` | dir | 0.05 | 20 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:618 | - |
| `frua-dos-backup-T14` | dir | 0.05 | 21 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:608 | - |
| `gfx-a0` | dir | 0.05 | 10 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:635 (+11 more) | tools/gfx_a0_slot_proof.py:23 |
| `frua-dos-backup-T14f` | dir | 0.05 | 20 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:686 (+1 more) | - |
| `frua-dos-backup-T14g` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a3c-area-sets.md:62 | - |
| `frua-dos-backup-T14h` | dir | 0.05 | 19 | 2026-11-27 | keep | stage base backup, not cited: may be the stage's final backup (USER to confirm) | - |
| `frua-dos-backup-T14i` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:719 | - |
| `frua-dos-backup-T14i-r4` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14j-r2` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14j-r3` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14j-r4` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14k` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:740 (+2 more) | - |
| `frua-dos-backup-T14k-r2` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14k-r3` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14k-r4` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14k-r5` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14l` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:753 (+1 more) | - |
| `frua-dos-backup-T14l-r2` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4b-dos-resolver.md:112 | - |
| `frua-dos-backup-T14m` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:767 (+2 more) | - |
| `frua-dos-backup-T14m-r2` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4d-combat-art-dos.md:52 | - |
| `frua-dos-backup-T14m-r3` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4d-combat-art-dos.md:53 | - |
| `frua-dos-backup-T14m-r4` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4d-combat-art-dos.md:54 | - |
| `frua-dos-backup-T14n` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:773 (+1 more) | - |
| `frua-dos-backup-T14n-r2` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4e-combat-palette-dos.md:166 | - |
| `frua-dos-backup-T14n-r3` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4e-combat-palette-dos.md:167 | - |
| `frua-dos-backup-T14n-r4` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/gfx-a4e-combat-palette-dos.md:168 | - |
| `frua-dos-backup-T14o` | dir | 0.05 | 19 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:779 | - |
| `frua-dos-backup-T14c` | dir | 0.05 | 18 | 2026-11-27 | keep | cited: docs/gfx-a2-dos-check.md:65 | - |
| `frua-dos-backup-T14d` | dir | 0.05 | 18 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:672 (+2 more) | - |
| `frua-dos-backup-T14d-r2` | dir | 0.05 | 18 | 2026-11-27 | keep | cited: docs/gfx-a2c-f1-f2.md:183 (+1 more) | - |
| `frua-dos-backup-T14e` | dir | 0.05 | 18 | 2026-11-27 | keep | cited: docs/gfx-a2d-row0-bearing.md:145 (+1 more) | - |
| `frua-dos-backup-T14j` | dir | 0.05 | 18 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:727 | - |
| `gfx-q10` | dir | 0.05 | 2 | 2026-11-28 | keep | cited: docs/gfx-q10-ecl-e1-verdict.md:110 (+2 more) | tools/gfx_q10_ecl_e1.py:55 |
| `por-ecl-var-refs` | dir | 0.04 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:317 (+10 more) | tools/por_ecl_var_refs.py:60 |
| `frua-dos-backup-T15d-r10` | dir | 0.04 | 17 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15d-r4` | dir | 0.04 | 17 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15d-r5` | dir | 0.04 | 17 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15d-r6` | dir | 0.04 | 17 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T15d-r7` | dir | 0.04 | 17 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `por-status-snapshot` | dir | 0.04 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:356 (+1 more) | tools/por_status_snapshot.py:11 |
| `por-ceiling-outcomes-oos` | dir | 0.03 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:287 | - |
| `por-event-var-finder` | dir | 0.03 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:316 | tools/por_event_var_finder.py:46 |
| `frua-dos-backup-T14g-r2` | dir | 0.03 | 15 | 2026-11-27 | keep | cited: docs/gfx-a3c-area-sets.md:63 | - |
| `frua-dos-backup-T14i-r2` | dir | 0.03 | 15 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14i-r3` | dir | 0.03 | 15 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-saves-backup-T1315` | dir | 0.03 | 14 | 2026-11-26 | keep | SAVE backup kept at T13.15 (game state) | - |
| `por-setup-monster-picture-rule` | dir | 0.02 | 2 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:378 (+6 more) | tools/por_setup_monster_picture_rule.py:49 |
| `gfx-q1` | dir | 0.02 | 2 | 2026-11-28 | keep | cited: docs/gfx-q1-area7-residual.md:8 (+2 more) | tools/gfx_q1_area7_diag.py:23 |
| `gfx-a8` | dir | 0.02 | 1 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:839 (+3 more) | tools/gfx_a8_strings.py:27 |
| `por-ceiling-cells` | dir | 0.02 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:286 | tools/por_ceiling_cells.py:46 |
| `frua-dos-backup-D5e.sha256` | file | 0.01 | 1 | 2026-11-28 | keep | hash manifest of frua-dos-backup-D5e (companion; follows its backup, now keep) | - |
| `frua-dos-restored-D5e.sha256` | file | 0.01 | 1 | 2026-11-28 | keep | hash manifest written when D5e was restored (cmp evidence) | - |
| `full-suite-20261125e.txt` | file | 0.01 | 1 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:497 | - |
| `por-extra-poke-check` | dir | 0.01 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:325 | tools/por_extra_poke_check.py:53 |
| `full-suite-20261121c.txt` | file | 0.01 | 1 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:394 | - |
| `full-suite-20261125a.txt` | file | 0.01 | 1 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:405 | - |
| `gfx-view-assemble` | dir | 0.01 | 3 | 2026-11-24 | keep | cited: docs/gfx-a0-slot-proof.md:7 (+4 more) | tools/gfx_view_assemble.py:270 |
| `full-suite-20261125b.txt` | file | 0.01 | 1 | 2026-11-25 | keep | cited: docs/por-conversion-plan.md:406 | - |
| `gfx-a4c` | dir | 0.01 | 5 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:759 (+7 more) | tools/gfx_a4c_contact.py:22 |
| `full-suite-20261121d.txt` | file | 0.01 | 1 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:400 | - |
| `full-suite-20261121e.txt` | file | 0.01 | 1 | 2026-11-21 | keep | cited: docs/por-conversion-plan.md:402 | - |
| `ua-party-v2` | dir | 0.01 | 5 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:523 (+2 more) | - |
| `gfx-combat-pack` | dir | 0.01 | 3 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md:778 | tools/gfx_combat_pack.py:46 |
| `gfx-d5b` | dir | 0.00 | 3 | 2026-11-28 | keep | cited: docs/gfx-d5b-dungcom-dos.md:127 | tools/gfx_orc_dark_grey.py:24 |
| `gfx-pic-convert` | dir | 0.00 | 1 | 2026-11-24 | keep | cited: docs/gfx-cpic-convert.md:149 (+10 more) | tools/gfx_pic_convert.py:41 |
| `frua-dos-backup-T14f-r2` | dir | 0.00 | 11 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14f-r3` | dir | 0.00 | 11 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `frua-dos-backup-T14e-r6` | dir | 0.00 | 10 | 2026-11-27 | keep | cited: docs/gfx-a3c-area-sets.md:62 | - |
| `frua-dos-backup-T14f-r4` | dir | 0.00 | 10 | 2026-11-27 | keep | cited: docs/por-conversion-plan.md (range `frua-dos-backup-X .. -rN`) | - |
| `ua-party-kit` | dir | 0.00 | 4 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:516 | - |
| `ua-party` | dir | 0.00 | 4 | 2026-11-26 | keep | cited: docs/por-conversion-plan.md:516 (+2 more) | tools/ua_make_party.py:4 |
| `frua-dos-backup-T14i.sha256` | file | 0.00 | 1 | 2026-11-27 | keep | hash manifest of frua-dos-backup-T14i (companion; follows its backup, now keep) | - |
| `frua-dos-backup-T14f-live-hashes.txt` | file | 0.00 | 1 | 2026-11-27 | keep | hash manifest of frua-dos-backup-T14f (companion; follows its backup, now keep) | - |
| `frua-dos-backup-T14h.sha256` | file | 0.00 | 1 | 2026-11-27 | keep | hash manifest of frua-dos-backup-T14h (companion; follows its backup, now keep) | - |
| `por-handoff-golden` | dir | 0.00 | 2 | 2026-11-20 | keep | cited: docs/por-conversion-plan.md:343 | - |
| `openua-build` | dir | 77.19 | 3152 | 2026-11-25 | regenerable | build output: `make NOEMBED=1` out-of-tree in WSL (docs/por-conversion-plan.md T12.29, cited at line 498) | - |
| `por-ecl-opcodes` | dir | 2.03 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_ecl_opcode_census.py:46 | tools/por_ecl_opcode_census.py:46 |
| `por-ecl-translation` | dir | 1.33 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_ecl_to_frua_events.py:41 (+1 more) | tools/por_ecl_to_frua_events.py:41 |
| `por-ecl-menu-walk` | dir | 1.20 | 6 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_ecl_menu_walk.py:23 | tools/por_ecl_menu_walk.py:23 |
| `por-catalog` | dir | 0.92 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_dax_catalog.py:46 (+3 more) | tools/por_dax_catalog.py:46 |
| `por-ceiling` | dir | 0.59 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_ceiling_probe.py:60 | tools/por_ceiling_probe.py:60 |
| `por-coverage` | dir | 0.52 | 2 | 2026-11-19 | regenerable | writer candidate (output line): tools/por_coverage_matrix.py:35 | tools/por_coverage_matrix.py:35 |
| `por-items` | dir | 0.24 | 4 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_item_decode.py:38 (+2 more) | tools/por_item_decode.py:38 |
| `por-monsters` | dir | 0.23 | 4 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_monster_decode.py:39 (+1 more) | tools/por_monster_decode.py:39 |
| `por-ceiling-walked` | dir | 0.16 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_ceiling_walked.py:41 | tools/por_ceiling_walked.py:41 |
| `full-suite-20261125c.txt` | file | 0.14 | 1 | 2026-11-25 | regenerable | full pytest log; regenerate with `make test` (CLAUDE.md) | - |
| `por-background-model` | dir | 0.08 | 6 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_background_model.py:31 (+1 more) | tools/por_background_model.py:31 |
| `por-ram-text-diff` | dir | 0.07 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_ram_text_diff.py:45 (+2 more) | tools/por_ram_text_diff.py:45 |
| `por-ecl-context` | dir | 0.05 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_string_context.py:50 | tools/por_string_context.py:50 |
| `por-background` | dir | 0.05 | 2 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_background_source.py:38 | tools/por_background_source.py:38 |
| `por-to-frua` | dir | 0.04 | 8 | 2026-11-25 | regenerable | writer candidate (output line): tools/por_wallset_match.py:1251 | tools/por_wallset_match.py:1251 |
| `por-text-event` | dir | 0.03 | 4 | 2026-11-20 | regenerable | writer candidate (output line): tools/por_text_event.py:55 | tools/por_text_event.py:55 |
| `por-event-id-order` | dir | 0.01 | 2 | 2026-11-25 | regenerable | writer candidate (output line): tools/por_event_id_order_test.py:40 (+1 more) | tools/por_event_id_order_test.py:40 |
| `full-suite-20261120b.txt` | file | 0.01 | 1 | 2026-11-20 | regenerable | full pytest log; regenerate with `make test` (CLAUDE.md) | - |
| `full-suite-20261125d.txt` | file | 0.01 | 1 | 2026-11-25 | regenerable | full pytest log; regenerate with `make test` (CLAUDE.md) | - |
| `full-suite-20261121b.txt` | file | 0.01 | 1 | 2026-11-21 | regenerable | full pytest log; regenerate with `make test` (CLAUDE.md) | - |
| `full-suite-20261121.txt` | file | 0.01 | 1 | 2026-11-21 | regenerable | full pytest log; regenerate with `make test` (CLAUDE.md) | - |
| `por-openua-areatest-20261117b` | dir | 12.30 | 126 | 2026-11-17 | prune-candidate | named by tests/test_areatest_modal_census.py:187 but no output line writes it (reader or docstring only; weak) | tests/test_areatest_modal_census.py:187 |
| `por-regress` | dir | 8.85 | 466 | 2026-11-25 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-openua-party-runtime-diag9-build.log` | file | 3.13 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-default-build-20261117.log` | file | 3.12 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-openua-party-runtime-diag10-build.log` | file | 3.11 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-wallset-roles` | dir | 2.09 | 33 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-wallset-roles2` | dir | 2.09 | 33 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-wallset-opaque-fixedmode` | dir | 2.03 | 33 | 2026-11-26 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `pins` | dir | 1.22 | 189 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-transitions-global` | dir | 0.82 | 2 | 2026-11-25 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-transitions` | dir | 0.52 | 2 | 2026-11-25 | prune-candidate | named by tools/por_coverage_report.py:186 but no output line writes it (reader or docstring only; weak) | tools/por_coverage_report.py:186 |
| `por-event-count-2026-11-24` | dir | 0.50 | 20 | 2026-11-24 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `frua-dos-backup-T15c-r2` | dir | 0.44 | 56 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T15c-r3` | dir | 0.43 | 55 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `por-frua-census` | dir | 0.40 | 11 | 2026-11-25 | prune-candidate | named by tools/por_frua_event_census.py:30 but no output line writes it (reader or docstring only; weak) | tools/por_frua_event_census.py:30 |
| `por-entry-flag-finder-okonly` | dir | 0.27 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-observed-screen-class-t912-scratch` | dir | 0.22 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-group2-walls-opaque` | dir | 0.21 | 7 | 2026-11-26 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-ecl-head-predict-word-after` | dir | 0.21 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-ecl-head-predict-word-before` | dir | 0.21 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `gfx-p11-rerun` | dir | 0.18 | 41 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `scratch` | dir | 0.16 | 36 | 2026-11-26 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-loadpieces-census` | dir | 0.14 | 2 | 2026-11-25 | prune-candidate | named by tools/gfx_walls_census.py:26 but no output line writes it (reader or docstring only; weak) | tools/gfx_walls_census.py:26 |
| `por-ecl-head-predict-baseline` | dir | 0.13 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-ecl-head-predict-check` | dir | 0.13 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-wallset-roles-curation` | dir | 0.10 | 5 | 2026-11-27 | prune-candidate | named by tools/por_wallset_roles.py:6 but no output line writes it (reader or docstring only; weak) | tools/por_wallset_roles.py:6 |
| `por-locked-doors-note` | dir | 0.09 | 2 | 2026-11-26 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `t35b` | dir | 0.07 | 10 | 2026-11-20 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-geo-selector-format-probe` | dir | 0.07 | 2 | 2026-11-25 | prune-candidate | named by tools/por_geo_selector_format_probe.py:50 but no output line writes it (reader or docstring only; weak) | tools/por_geo_selector_format_probe.py:50 |
| `tmpiv4fp601` | dir | 0.05 | 18 | 2026-11-21 | prune-candidate | tmp* leftover: no code in tools/ or tests/ writes a tmp-prefixed folder under data/work (HYPOTHESIS) | - |
| `frua-dos-backup-T14o-r2` | dir | 0.05 | 19 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14o-r3` | dir | 0.05 | 19 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14c-r2` | dir | 0.05 | 18 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14c-r3` | dir | 0.05 | 18 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14e-r2` | dir | 0.05 | 18 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14e-r3` | dir | 0.05 | 18 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `tmprnqo2z8f` | dir | 0.04 | 18 | 2026-11-21 | prune-candidate | tmp* leftover: no code in tools/ or tests/ writes a tmp-prefixed folder under data/work (HYPOTHESIS) | - |
| `tmpscuh6m3s` | dir | 0.04 | 18 | 2026-11-21 | prune-candidate | tmp* leftover: no code in tools/ or tests/ writes a tmp-prefixed folder under data/work (HYPOTHESIS) | - |
| `por-label-mirror` | dir | 0.04 | 2 | 2026-11-20 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `tmppbucc_m6` | dir | 0.04 | 18 | 2026-11-21 | prune-candidate | tmp* leftover: no code in tools/ or tests/ writes a tmp-prefixed folder under data/work (HYPOTHESIS) | - |
| `por-ceiling-walked-oos` | dir | 0.04 | 2 | 2026-11-20 | prune-candidate | named by tools/por_ceiling_event_link.py:53 but no output line writes it (reader or docstring only; weak) | tools/por_ceiling_event_link.py:53 |
| `por-status-snapshot2` | dir | 0.03 | 2 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `frua-dos-backup-T14e-r4` | dir | 0.03 | 14 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `scratch-r1.json` | file | 0.03 | 1 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-wall-art-counts` | dir | 0.02 | 1 | 2026-11-20 | prune-candidate | named by tools/por_wall_art_counts.py:58 but no output line writes it (reader or docstring only; weak) | tools/por_wall_art_counts.py:58 |
| `por-ecl-getter-decode.stdout.txt` | file | 0.02 | 1 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `gfx-p11-build.log` | file | 0.01 | 1 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-save-state-probe` | dir | 0.01 | 2 | 2026-11-28 | prune-candidate | named by tools/por_coverage_matrix.py:151 but no output line writes it (reader or docstring only; weak) | tools/por_coverage_matrix.py:151 |
| `por-map-gallery-plan-v2.json` | file | 0.01 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-map-gallery-plan.json` | file | 0.01 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `gfx-T14j-doors` | dir | 0.01 | 2 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-all-map-bundle-plan-20261117.json` | file | 0.01 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-all-map-bundle-candidate-facing-plan-20261117.json` | file | 0.01 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-geosweep-only.patch` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `frua-dos-backup-T14h-r2` | dir | 0.00 | 11 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14h-r3` | dir | 0.00 | 11 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14h-r4` | dir | 0.00 | 11 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `frua-dos-backup-T14e-r5` | dir | 0.00 | 10 | 2026-11-27 | prune-candidate | restore point (-rN), not cited by any doc | - |
| `stage_geosweep_only.py` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-hatari-input-probe-extract.py` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `gfx-p11-run.txt` | file | 0.00 | 1 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-geo-run-pins-before.txt` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `stage-door-diag.patch` | file | 0.00 | 1 | 2026-11-18 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `stage-door-call.patch` | file | 0.00 | 1 | 2026-11-18 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `scratch-r1.txt` | file | 0.00 | 1 | 2026-11-27 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-event-picture-match-failed-run2.log` | file | 0.00 | 1 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-event-picture-match-failed-run3.log` | file | 0.00 | 1 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-save-candidate-plan-20261117.json` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-hatari-input-probe-demo-spec.json` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `t96-tests.log` | file | 0.00 | 1 | 2026-11-21 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `por-hatari-input-probe-bad-spec.json` | file | 0.00 | 1 | 2026-11-17 | prune-candidate | orphan: no doc and no tool or test names it (weakest evidence; check first) | - |
| `gfx-p11-test` | dir | 0.00 | 0 | - | prune-candidate | named by tests/test_gfx_p11_area_designs.py:31 but no output line writes it (reader or docstring only; weak) | tests/test_gfx_p11_area_designs.py:31 |

keep: 230 entries, 1090.76 MiB
regenerable: 22 entries, 84.91 MiB
prune-candidate: 72 entries, 44.00 MiB
frua-dos-backup-*: 95 entries (91 folders, 4 files), 47.47 MiB
data/work top level: 324 entries, 1219.67 MiB apparent size
