# Pool of Radiance tools: overview and pipeline

Status: OVERVIEW (no new evidence; describes existing tools). playable: false.
Date: 2026-11-20 (tool rows re-checked against `tools/` on 2026-11-21: 183 files, rows 1-183; row 180 added for T9.8, row 181 for T9.9, row 182 for T9.11, row 183 for T4.16).

This note maps the Pool of Radiance (PoR) conversion tools in `tools/por_*.py`
in the order a user with the retail install would run them. It is a guide, not
a result. For the verified results and the open gates see the plan,
[por-conversion-plan.md](por-conversion-plan.md); for every PoR note and its
status line see [por-notes-index.md](por-notes-index.md).

Command lines are taken from each tool's `--help` (all 38 tools in section 2
answered `--help` with exit 0 when re-checked on 2026-11-20). Section 2b lists the
other 144 `tools/por_*.py` files, one row each, summarised from the module
docstring; their command lines were not checked. Evidence labels are copied from each tool's own module
docstring or `Status:` line. Output folders are git-ignored under `data/`.
Replace `INSTALL` with the retail PoR folder (read only) and `OUT` with a folder
under `data/work/...`.

## 1. Run order

### 1a. Static pipeline: files to a Tier-A design (no emulator)

1. **Catalogue the install** (`por_dax_catalog`, `por_ecl_text_catalog`). Read
   only. Lists every DAX file and block, and every inline string payload.
2. **Generate one area** (`por_to_frua`). Writes one design folder
   (`GAME001.DAT` plus `GEO<NNN>.DAT`), a loss report and the manifest used.
   It runs the loader-equivalent checks.
3. **Add one text event** (`por_text_event`). Copies the design and adds one
   message event. It needs `--gate-json`, which comes from `por_text_gate`
   over an event-probe run (step 1b). Without that file the step cannot run.
4. **Pack for a machine with OpenUA** (`por_handoff_pack`). Copies one design
   into a self-contained folder with a checklist and a known-loss report.
   `tier_c` is always `not-run`.

### 1b. Observation tools (need the DOSBox-X harness)

These drive or observe a running emulator. They need a save state the user
made themselves. The code word is never automated; the saved state removes the
need for it. The retail install is read only.

- `por_m1_capture` (start the visible DOSBox-X and capture), with its
  plumbing `por_dosbox_run`, `por_dosbox_ui` and `por_gamelink`.
- `por_event_probe` (per-cell event runs; feeds `por_text_gate` and
  `por_event_cells`).
- `por_survey`, `por_synth_survey`, `por_explore` (first-person view surveys
  and the explorer). `por_area_save` makes a patched copy of a save for other
  areas.

### 1c. Offline analysis on observation output

These read the surveys and dumps and do not start anything: `por_render_view`,
`por_view_mismatch_report`, `por_ceiling_probe`, `por_background_source`,
`por_background_model`, `por_wall_binding`, `por_ram_text_diff`,
`por_text_gate`, `por_event_cells`, `por_ecl_opcode_census`, and the layout
checks and decoders (`por_monster_*`, `por_item_*`, `por_pic_decode`).
`por_work_prune` keeps the `data/work` folders small (dry run unless `--apply`).

## 2. Tool table

Columns: command line (from `--help`), inputs, outputs, evidence status (from
the tool's docstring), and the test file. Every test file path below exists
under `tests/`.

| # | Tool | Command line (from `--help`) | Inputs | Outputs (git-ignored) | Evidence status | Test |
|---|------|------------------------------|--------|-----------------------|-----------------|------|
| 1 | `tools/por_dax_catalog.py` | `--install INSTALL [--out OUT] [--file FILE] [--list]` | install folder or POOLRAD subfolder | catalogue under `--out` (`--list` writes nothing) | CATALOGUE-ONLY; playable: false; kinds are name-based guesses | `tests/test_por_dax_catalog.py` |
| 2 | `tools/por_ecl_text_catalog.py` | `--install INSTALL [--out OUT] [--list-readable --area A --block B]` | ECL<n>.DAX | string catalogue under `--out` | CATALOGUE-ONLY; playable: false, accepted: false | `tests/test_por_ecl_text_catalog.py` |
| 3 | `tools/por_to_frua.py` | `--install INSTALL --area AREA --block BLOCK --out OUT [--start X,Y,F] [--manifest FILE.json]` | install, one GEO block | design folder (GAME001.DAT, GEO<NNN>.DAT), loss report, manifest | TIER-A GENERATOR, ONE AREA; playable: false | `tests/test_por_to_frua.py` |
| 4 | `tools/por_text_event.py` | `--design DIR --gate-json FILE --install DIR --cell X,Y --out DIR [--allow-truncate] [--allow-existing]` | Tier-A design, gate JSON, install | copy of the design with one message event | TIER-A TEXT-EVENT ADDER; playable: false | `tests/test_por_text_event.py` |
| 5 | `tools/por_handoff_pack.py` | `--design DESIGN --out OUT [--views VIEWS] [--route ROUTE] [--observed-events DIR ...]` | one design folder from `por_to_frua` | handoff pack, e.g. `data/work/por-handoff/area2-b20` | HANDOFF-PACK BUILDER (one design); playable: false, tier_c: not-run | `tests/test_por_handoff_pack.py` |
| 6 | `tools/por_ecl_opcode_census.py` | `--install INSTALL [--out OUT] [--opcode OPCODE] [--area {1..8}]` | ECL blocks | census under `--out` | CENSUS-ONLY; playable: false, runtime_verified: false | `tests/test_por_ecl_opcode_census.py` |
| 7 | `tools/por_monster_layout_check.py` | `--install INSTALL --out OUT [--layout LAYOUT]` | MON*CHA blocks | layout check report | HYPOTHESIS-CHECK; every field a candidate | `tests/test_por_monster_layout_check.py` |
| 8 | `tools/por_monster_decode.py` | `--install INSTALL --out OUT [--layout LAYOUT] [--text-catalog TEXT_CATALOG]` | MON*CHA blocks, optional string catalogue | monster catalogue | HYPOTHESIS-LAYOUT DECODER; every field a candidate | `tests/test_por_monster_decode.py` |
| 9 | `tools/por_item_layout_check.py` | `--install INSTALL --out OUT [--layout LAYOUT]` | ITEM*.DAX, MON*ITM.DAX | layout check report | HYPOTHESIS-CHECK; every field a candidate | `tests/test_por_item_layout_check.py` |
| 10 | `tools/por_item_decode.py` | `--install INSTALL --out OUT [--layout LAYOUT]` | ITEM1..8.DAX | item catalogue | HYPOTHESIS-LAYOUT DECODER; only the type anchors have any evidence | `tests/test_por_item_decode.py` |
| 11 | `tools/por_pic_decode.py` | `--install INSTALL --out OUT --file FILE [--block BLOCK] [--layout LAYOUT]` | one DAX picture file | decoded images and contact sheets (e.g. `data/work/por-pics/`) | HYPOTHESIS DECODER (images); playable: false | `tests/test_por_pic_decode.py` |
| 12 | `tools/por_event_probe.py` | `--out OUT --save a\|j --install INSTALL --cells FILE.json [--slot SLOT] [--reload-each-cell] [--extra-poke ADDR:VAL]... [--save-file SAVE [--allow-other-blocks]] [--dry-run] [--probe]` | user-made save state, cells JSON | event-run folder (e.g. `data/work/por-text/ev-reload1`) | PROBE; the tests are synthetic and the live runs were made by the orchestrator, outside them (`--reload-each-cell` live-tested 2026-11-20/21, about 10 runs, no reload failures; `--extra-poke` live-tested 2026-11-20 on 2 cells x 2 conditions, read back, effect seen, allow-list 0x1B4B1 and the GEO buffer only; not validated for any other use); `--extra-poke` writes one byte before `up` in every cell, after the baseline dump, only at 0x1B4B1 or in the GEO buffer 0x3DA10..0x3DE0F, at most 4, each read back); `--save-file` refuses cells off the sidecar's block, because the saved copy's embedded script body is that block's (hypothesis: supported by one live check, not proven); harness | `tests/test_por_event_probe.py` |
| 13 | `tools/por_event_cells.py` | `--install INSTALL --block BLOCK [--exclude EXCLUDE] --out OUT` | GEO block | cells JSON for the next probe batch | PLANNING TOOL, observation only; playable: false | `tests/test_por_event_cells.py` |
| 14 | `tools/por_text_gate.py` | `--install INSTALL --run RUN --out OUT [--min-overlap N]` | event-probe run folder | gate report (distinct strings matched) | OBSERVATION-ONLY GATE EVALUATOR; playable: false, accepted: false | `tests/test_por_text_gate.py` |
| 15 | `tools/por_ram_text_diff.py` | `--before BEFORE --after AFTER --install INSTALL --area AREA --block BLOCK` | two 1 MiB RAM dumps | text diff report | OBSERVATION-ONLY; playable: false, accepted: false | `tests/test_por_ram_text_diff.py` |
| 16 | `tools/por_render_view.py` | `--install INSTALL [--area AREA] --wd-set1 N --wd-set2 N [...]` | GEO, WALLDEF, 8X8D, background | rendered first-person view | HYPOTHESIS RENDERER, observation-only; playable: false | `tests/test_por_render_view.py` |
| 17 | `tools/por_view_mismatch_report.py` | `--install INSTALL --explore EXPLORE --area AREA --wd-sets WD_SETS --out OUT` | one survey folder | per-view mismatch classification | OBSERVATION-ONLY; playable: false | `tests/test_por_view_mismatch_report.py` |
| 18 | `tools/por_ceiling_probe.py` | `--install INSTALL --surveys SURVEYS --out OUT` | survey folders | ceiling-colour report | OBSERVATION-ONLY; playable: false | `tests/test_por_ceiling_probe.py` |
| 19 | `tools/por_background_source.py` | `--install INSTALL --out OUT [--survey SURVEY] [--ram RAM] [--vga VGA]` | captured RAM and static files | background source search report | OBSERVATION-ONLY; binds no wall slot; playable: false | `tests/test_por_background_source.py` |
| 20 | `tools/por_background_model.py` | `--install INSTALL --surveys SURVEYS --out OUT` | survey folders | background model check report | OBSERVATION-ONLY HYPOTHESIS CHECK; playable: false | `tests/test_por_background_model.py` |
| 21 | `tools/por_wall_binding.py` | `--install INSTALL --out-dir OUT_DIR [--survey DIR:AREA:S1,S2,S3[:spill]] [--dry-run]` | WALLDEF and 8X8D data, survey folders | candidate binding table | CANDIDATE TABLE, observation-linked; hypothesis: true; binds_wall_slot: false | `tests/test_por_wall_binding.py` |
| 22 | `tools/por_work_prune.py` | `--root ROOT --keep N [--protect NAME] [--protect-cited] [--cited-docs DIR] [--apply]` | a `data/work` folder | removes old entries only with `--apply`; index of what was removed | no Status line in the docstring; dry run is the default | `tests/test_por_work_prune.py` |
| 23 | `tools/por_survey.py` | `--out OUT --script SCRIPT [--slot SLOT] [--no-start] [--pid PID] [--dos-files-log PATH] [--dry-run]` | user-made save state, script JSON | survey folder (e.g. `data/work/por-survey/`) | SURVEY DRIVER, UNTESTED LIVE; playable: false | `tests/test_por_survey.py` |
| 24 | `tools/por_synth_survey.py` | `--out OUT --save SAVE --install INSTALL --samples SAMPLES [--slot SLOT]` | save state, samples | synthetic survey folder (e.g. `data/work/por-survey/synth-a*`) | SURVEY, UNTESTED LIVE; emulator RAM edited | `tests/test_por_synth_survey.py` |
| 25 | `tools/por_explore.py` | `--out OUT --save SAVE --install INSTALL [--slot SLOT] [--max-views MAX_VIEWS]` | save state | explorer views and log | EXPLORER, UNTESTED LIVE; observation-only | `tests/test_por_explore.py` |
| 26 | `tools/por_area_save.py` | `--install INSTALL --out OUT --area AREA --block BLOCK [--sets SETS] [--pos POS] [--ecl-body AREA/BLOCK]` | retail save file (read only) | one patched COPY of the save, never inside the install | OBSERVED-LIVE for area 2 to area 4 only; playable: false; `--ecl-body` replaces the save's embedded ECL body (5119..12797) and is a hypothesis: the game runs that body, supported by one live check, not proven; the init operands (5518..5529) are written only if the body has the init shape at region offset 397, else left as the body holds them (WARNING, `init_patched: false`) | `tests/test_por_area_save.py` |
| 27 | `tools/por_m1_capture.py` | `--out OUT [--slot SLOT] [--state-file STATE_FILE] [--dry-run]` | user-made save state | window screenshot and RAM capture | M1 CAPTURE SCRIPT, UNTESTED LIVE; playable: false | `tests/test_por_m1_capture.py` |
| 28 | `tools/por_gamelink.py` | `{status,press,screenshot,peek,poke,dump-memory} ...` | running DOSBox-X (GameLink) | status, PNG, memory dumps | CLIENT ONLY; never launches DOSBox-X; `poke` only inside POKE_WINDOWS: the party position 0x1B4AD..0x1B4AF, the GEO buffer 0x3DA10..0x3DE0F and the event byte 0x1B4B1 | `tests/test_por_gamelink.py` |
| 29 | `tools/por_dosbox_run.py` | `{plan,start,stop} ...` | retail install (read only), DOSBox-X | DOSBox-X process control | LAUNCHER; live mechanism verified by hand (2026-11-19), this script untested live | `tests/test_por_dosbox_run.py` |
| 30 | `tools/por_dosbox_ui.py` | `--pid PID {menu,command,select-slot,load-state,window-shot,key} ...` | running DOSBox-X window | menu, key and screenshot actions | UI DRIVER, UNTESTED LIVE; playable: false | `tests/test_por_dosbox_ui.py` |
| 31 | `tools/por_ceiling_walked.py` | `--runs RUN [RUN ...] --out OUTDIR` | event-probe run folders (each holds events.json and shots/) | ceiling colour before and after walking in (`ceiling-walked.json` and `.md`) | OBSERVATION-ONLY; binds no wall slot; playable: false | `tests/test_por_ceiling_walked.py` |
| 32 | `tools/por_ceiling_outcomes.py` | `[--report JSON] [--runs-root DIR] [--out OUTDIR]` | ceiling-walked report JSON, event-run folders (events.json gives the install) | outcome-by-attribute report (`data/work/por-ceiling-outcomes/`) | HYPOTHESIS, association only; playable: false | `tests/test_por_ceiling_outcomes.py` |
| 33 | `tools/por_plane2_census.py` | `--install INSTALL [--out OUT]` | retail install (read only; GEO<n>.DAX in POOLRAD) | plane-2 census of every GEO block: cells by value, highlights 129/137/141 (`data/work/por-plane2-census/`) | HYPOTHESIS, observation-only; playable: false | `tests/test_por_plane2_census.py` |
| 34 | `tools/por_ceiling_cells.py` | `--census JSON --install INSTALL [--out OUT]` | plane-2 census JSON (`por-plane2-census`) and the retail install (read only, decoded for edges) | out-of-sample cells file for the plane-2 129/137/141 lead: test and control cells on blocks other than GEO2.DAX/20, plus a report (`data/work/por-ceiling-cells/`) | HYPOTHESIS, out-of-sample test set; playable: false | `tests/test_por_ceiling_cells.py` |
| 35 | `tools/por_wall_art_counts.py` | `--install INSTALL [--json FILE]` | retail install (read only; GEO, WALLDEF, 8X8D and ECL archives in POOLRAD) | per-area counts of GEO wall slots, WALLDEF blocks and records and ids, 8X8D tiles, and LOAD_PIECES literal triples; stdout summary, optional JSON outside the install (`data/work/por-wall-art-counts/`) | OBSERVED-STATIC counts; the LOAD_PIECES-to-area link is HYPOTHESIS; binds no wall slot; playable: false | `tests/test_por_wall_art_counts.py` |
| 36 | `tools/por_ecl_menu_walk.py` | `--install INSTALL --ecl N --block ID [--index I] [--expect TEXT ...] -o OUT` (or `--dax FILE`) | retail install (read only; ECL<n>.DAX in POOLRAD) or one explicit ECL DAX | per-block walk from byte 22 under the spec-menus and conservative framings: instructions, menu item counts and candidate item strings, stop reason and distance (`data/work/por-ecl-menu-walk/`, `por_ecl_menu_walk.json` and `.md`) | HYPOTHESIS; playable: false; no control flow or menu semantics | `tests/test_por_ecl_menu_walk.py` |
| 37 | `tools/por_ecl_menu_dispatch.py` | `--install INSTALL [--ecl N ...] -o OUT` | retail install (read only; ECL<n>.DAX in POOLRAD, all eight by default) | per-menu check of hypothesis H: the next 8 linear-walk instructions after each 0x15/0x2B menu, whether an ON_GOTO/ON_GOSUB is there, and its entry count against the item count (`data/work/por-ecl-menu-dispatch/`, `por_ecl_menu_dispatch.json` and `.md`) | HYPOTHESIS; playable: false; linear adjacency only, no control flow or dispatch claim | `tests/test_por_ecl_menu_dispatch.py` |
| 38 | `tools/por_ecl_menu_exceptions.py` | `--install INSTALL [--ecl N ...] -o OUT` | retail install (read only; ECL<n>.DAX in POOLRAD, all eight by default) | the nine menus whose in-window ON_GOTO/ON_GOSUB entry count differs from the item count, against the 117 equal ones: item strings, the instructions between, and per-feature shares (`data/work/por-ecl-menu-exceptions/`, `por_ecl_menu_exceptions.json` and `.md`) | HYPOTHESIS; playable: false; descriptive split of nine, linear windows and candidate strings only | `tests/test_por_ecl_menu_exceptions.py` |

Notes on the table:

- Rows 1-182 cover every `tools/por_*.py` file (182 files; rows 1-38 in section 2,
  rows 39-182 in section 2b). Each row names a test file under `tests/`. The
  planned `por_string_context` tool was built (plan, wave 7) and is row 133.
- `por_dosbox_run` takes `plan`, `start` or `stop`; `por_dosbox_ui` takes the
  DOSBox-X `--pid` first. Check each `--help` before running.

### 2b. Remaining tools (module docstring summary)

These 144 files are in `tools/` with a test file, but are not in the run order
above. Each row is a summary of the module docstring's first sentences; the
label is the docstring's own `Status:` wording where it has one. Command lines
were not checked for these rows. "No label" means the docstring gives no status
line in its first lines; the tool still reads only the pinned or user-supplied
input named in its docstring.

| # | Tool | Purpose (module docstring, shortened) | Label (from docstring) | Test |
|---|------|----------------------------------------|------------------------|------|
| 39 | `tools/por_8x8d.py` | Format check and per-tile palette-index decode of the 8X8D wall-art banks (slice 5); writes only ignored output | no label; read-only on the install | `tests/test_por_8x8d.py` |
| 40 | `tools/por_8x8d_archive_chain_probe.py` | Bounded static trace of the 8X8D DAX read path in the pinned START.EXE / GAME.OVR: does any decoded routine open the archive | STATIC-PROBE-ONLY; binding_established: false | `tests/test_por_8x8d_archive_chain_probe.py` |
| 41 | `tools/por_8x8d_dos_sites_probe.py` | START.EXE DOS open/read sites (the single INT 21h AH=3Dh site), non-prologue entry walk and caller census | STATIC-PROBE-ONLY; binding_established: false | `tests/test_por_8x8d_dos_sites_probe.py` |
| 42 | `tools/por_8x8d_entry_call_probe.py` | Static caller census over the edges the earlier 8X8D probes did not count (START 0x7245, 0x42DE) | STATIC-PROBE-ONLY; mappings: [] | `tests/test_por_8x8d_entry_call_probe.py` |
| 43 | `tools/por_8x8d_loader_probe.py` | Static caller and argument probe for the START.EXE 0x7180 chain | STATIC-PROBE-ONLY; binding_established: false | `tests/test_por_8x8d_loader_probe.py` |
| 44 | `tools/por_area_evidence.py` | Targeted evidence probe for the GEO map-load path: can a GEO TOC block be tied to an area number | STATIC-EVIDENCE-ONLY; playable: false | `tests/test_por_area_evidence.py` |
| 45 | `tools/por_candidate_procs.py` | Stack and flow probe for the GAME.OVR far-call candidate procedures (companion to por_farcall_resolve) | STATIC-PROBE-ONLY; playable: false | `tests/test_por_candidate_procs.py` |
| 46 | `tools/por_convert.py` | Slice 1 of the PoR to FRUA converter: read-only source inventory and a normalized-IR skeleton; produces no design | SOURCE INVENTORY + IR SKELETON ONLY; playable: false | `tests/test_por_convert.py` |
| 47 | `tools/por_coverage_matrix.py` | Per-file coverage matrix of a retail install: what is known, what the repo says, which tool covers it | INVENTORY ONLY; playable: false | `tests/test_por_coverage_matrix.py` |
| 48 | `tools/por_door_caller_probe.py` | Static callers of the plane-3 door-field routines (writer 0x167D4, clearer 0x166CB, reader 0x2EC47) | observe-only | `tests/test_por_door_caller_probe.py` |
| 49 | `tools/por_door_ds_entry_probe.py` | Static trace of the INT 3Fh dispatcher's far call through DS:[0x43F0]: does any path establish AX and DS | observe-only and diagnostic | `tests/test_por_door_ds_entry_probe.py` |
| 50 | `tools/por_door_entry_route_census.py` | Every decoded transfer into the plane-3 door routines or stub 1 | STATIC-PROBE-ONLY; playable: false; trigger_established: false | `tests/test_por_door_entry_route_census.py` |
| 51 | `tools/por_door_indirect_probe.py` | Static census of indirect calls that could enter stub 1 (START.EXE 0x089C) | observe-only and diagnostic | `tests/test_por_door_indirect_probe.py` |
| 52 | `tools/por_door_reader_branch_probe.py` | The branch arms after each call to the plane-3 reader (GAME.OVR 0x2EC47) | observe-only (static) | `tests/test_por_door_reader_branch_probe.py` |
| 53 | `tools/por_dsn_load_smoke.py` | Host-side run of the OpenUA engine loader's checks on one generated design folder; reads only | no label | `tests/test_por_dsn_load_smoke.py` |
| 54 | `tools/por_ecl.py` | ECL decoder (slice 3): reads one ECL block from an explicit ECL<n>.DAX, validates the container, walks the instruction stream | DECODE ONLY | `tests/test_por_ecl.py` |
| 55 | `tools/por_ecl_1b_classifier_dump_probe.py` | Cross-check of the 0x1B handler's 002B:008E far call against pinned RAM dumps | memory-byte evidence only; execution not claimed | `tests/test_por_ecl_1b_classifier_dump_probe.py` |
| 56 | `tools/por_ecl_21_dispatch_probe.py` | ECL opcode 0x21 dispatch: does the 0x21 arm reach its handler from the stream loop at GAME.OVR 0x3EB7 | STATIC, DIAGNOSTIC ONLY | `tests/test_por_ecl_21_dispatch_probe.py` |
| 57 | `tools/por_ecl_21_fixup_residue_probe.py` | The nine far calls of the 0x21 handler left over by the dispatch probe (fixup-record residue) | STATIC, DIAGNOSTIC ONLY | `tests/test_por_ecl_21_fixup_residue_probe.py` |
| 58 | `tools/por_ecl_21_operand_helper_dump_probe.py` | Traces the 0x21 handler's 002B:0025 call through pinned RAM dumps | MEMORY-BYTE-CROSS-CHECK-ONLY | `tests/test_por_ecl_21_operand_helper_dump_probe.py` |
| 59 | `tools/por_ecl_21_stub6_dump_probe.py` | Checks the 0x21 handler's 03D5:003E targets against START stub 6 in RAM dumps | memory-byte evidence only; no far call claimed | `tests/test_por_ecl_21_stub6_dump_probe.py` |
| 60 | `tools/por_ecl_21_stub7_dump_probe.py` | The 0x21 handler far call at GAME.OVR 0x1A27 against START stub 7, in RAM dumps | MEMORY-BYTE-CROSS-CHECK-ONLY; playable: false | `tests/test_por_ecl_21_stub7_dump_probe.py` |
| 61 | `tools/por_ecl_base_probe.py` | Which buffer origin the ECL VM's vaddr arithmetic implies; pins the bytes and promotes no vbase | STATIC-PROBE-ONLY; no base promoted | `tests/test_por_ecl_base_probe.py` |
| 62 | `tools/por_ecl_cfg_loadpieces_census.py` | Compares linear and candidate-CFG ECL LOAD_PIECES (0x37) locations; supplementary to the CFG diagnostic | supplementary; never a runtime load claim | `tests/test_por_ecl_cfg_loadpieces_census.py` |
| 63 | `tools/por_ecl_cfg_probe.py` | Candidate ECL control-flow walk beyond the decoder's first unsupported byte; never a conversion | diagnostic only | `tests/test_por_ecl_cfg_probe.py` |
| 64 | `tools/por_ecl_codec_candidates.py` | Opt-in candidate decoder for 0x80 inline-string payloads: reproduces two documented readings of the 6-bit codec | no label; candidate readings | `tests/test_por_ecl_codec_candidates.py` |
| 65 | `tools/por_ecl_codec_static.py` | Static and executed evidence from retail bytes for the code that turns a 0x80 operand into characters | STATIC-PROBE-ONLY; playable: false | `tests/test_por_ecl_codec_static.py` |
| 66 | `tools/por_ecl_entry_origin_probe.py` | What the pinned retail bytes establish about the ECL stream origin (block offset 22) | STATIC, DIAGNOSTIC; no events | `tests/test_por_ecl_entry_origin_probe.py` |
| 67 | `tools/por_ecl_fixup_entry_probe.py` | Caller and entry path into the overlay fixup routine, and ES at its delta store | STATIC-PROBE-ONLY; no events | `tests/test_por_ecl_fixup_entry_probe.py` |
| 68 | `tools/por_ecl_fixup_probe.py` | Which code applies a delta to GAME.OVR's fixup words (ECL far call at 0x0E63B) | STATIC-PROBE-ONLY; playable: false | `tests/test_por_ecl_fixup_probe.py` |
| 69 | `tools/por_ecl_handler_cursor_probe.py` | For a few ECL opcodes, whether the dispatcher-called handler consumes or adjusts the stream cursor | DIAGNOSTIC-ONLY; events_emitted: 0 | `tests/test_por_ecl_handler_cursor_probe.py` |
| 70 | `tools/por_ecl_length_xref.py` | Static cross-reference search for the 0x80 length column in retail bytes | STATIC-XREF-ONLY; playable: false | `tests/test_por_ecl_length_xref.py` |
| 71 | `tools/por_ecl_menu_framing_probe.py` | Byte-level facts on the 0x15 and 0x2B menu-operand framing (classifier arm, and related) | STATIC-PROBE-ONLY; mappings: [] | `tests/test_por_ecl_menu_framing_probe.py` |
| 72 | `tools/por_ecl_native_framing_probe.py` | ECL operand framing derived from GAME.OVR / START.EXE bytes: the classifier for every opcode | STATIC-PROBE-ONLY; playable: false | `tests/test_por_ecl_native_framing_probe.py` |
| 73 | `tools/por_ecl_native_stream_probe.py` | ECL stream walk under the PoR-native operand framing, from block offset 22 (one block) | DIAGNOSTIC-ONLY; complete: false | `tests/test_por_ecl_native_stream_probe.py` |
| 74 | `tools/por_ecl_opcode2d_probe.py` | Control and dataflow probe of the 0x2D handler (GAME.OVR 0x3A15) | STATIC-PROBE-ONLY; mappings: [] | `tests/test_por_ecl_opcode2d_probe.py` |
| 75 | `tools/por_ecl_strings.py` | Inline-string operand census (0x80) across ECL blocks; no charset, no text, no event mapping | CENSUS-ONLY | `tests/test_por_ecl_strings.py` |
| 76 | `tools/por_ecl_stub6_key_arg_probe.py` | Stub-6 far calls in the shared 0x19BA handler to the WALLDEF wrapper (0x2F6FF): the archive selector and requested id | static byte probe plus memory-byte presence; execution not established | `tests/test_por_ecl_stub6_key_arg_probe.py` |
| 77 | `tools/por_ecl_target_probe.py` | ECL far-target probe: GAME.OVR:0x0E63B to 0x0AF8:0x023F | STATIC-PROBE-ONLY; playable: false | `tests/test_por_ecl_target_probe.py` |
| 78 | `tools/por_ecl_text_diagnostic.py` | Diagnostic 6-bit decode of the 0x80 payload census; every output marked accepted: false | DIAGNOSTIC-UNACCEPTED | `tests/test_por_ecl_text_diagnostic.py` |
| 79 | `tools/por_ecl_to_frua_events.py` | Subset translation report: which ECL instructions (PRINT / PRINTCLEAR with an inline string) map to FRUA events, and block coverage | SUBSET TRANSLATION REPORT; runtime_verified: false | `tests/test_por_ecl_to_frua_events.py` |
| 80 | `tools/por_farcall_resolve.py` | VROOMM stub probe: do the far-call operands in the 0x37 handler land on the Borland VROOMM stubs | STATIC-PROBE-ONLY; playable: false | `tests/test_por_farcall_resolve.py` |
| 81 | `tools/por_flag2_runtime_repeat.py` | Re-parses the two captured DBG.LOG files of the flag-2 door candidate runs and checks the recorded values | parser check (diagnostic) | `tests/test_por_flag2_runtime_repeat.py` |
| 82 | `tools/por_game001.py` | Read-back of each emitted GAME001.DAT: does the settings record point at an area with a GEO file | READ-BACK CHECK ONLY; playable: false | `tests/test_por_game001.py` |
| 83 | `tools/por_geo_all_map_group.py` | Test-only all-map container plan (one grouped design) | TEST-ONLY CONTAINER CHECK; playable: false | `tests/test_por_geo_all_map_group.py` |
| 84 | `tools/por_geo_archive_selector_probe.py` | Bounded static trace of the GEO archive selector DS:[0x5376] and its save slot | static, bounded trace (no label) | `tests/test_por_geo_archive_selector_probe.py` |
| 85 | `tools/por_geo_buffer_fill_probe.py` | What fills the 1 KiB buffer at DGROUP 0x6A5C (PoR GAME.OVR) | observe-only static probe | `tests/test_por_geo_buffer_fill_probe.py` |
| 86 | `tools/por_geo_callee_identity_probe.py` | Identity and bounded-consumer probe for the far call 03D5:0034 | read-only (no label) | `tests/test_por_geo_callee_identity_probe.py` |
| 87 | `tools/por_geo_capture_aid.py` | Checklist, DOSBox-X command template and observation checker for binding a GEO load to a DAX TOC block; never launches DOSBox-X | CAPTURE-AID-ONLY; playable: false | `tests/test_por_geo_capture_aid.py` |
| 88 | `tools/por_geo_copy_helper_probe.py` | Which code is the far helper 0x0AF8:0x1685, and what ABI its bytes show | observe-only | `tests/test_por_geo_copy_helper_probe.py` |
| 89 | `tools/por_geo_descriptor_probe.py` | Whether PoR's own code establishes how a GEO cell's plane-2 byte is consumed | STATIC-EVIDENCE-ONLY; playable: false | `tests/test_por_geo_descriptor_probe.py` |
| 90 | `tools/por_geo_door_census.py` | Census of the retail GEO door flags (plane 3, 2 bits per edge) across Gen1 GEO blocks; does not decide what a flag does | CENSUS-ONLY | `tests/test_por_geo_door_census.py` |
| 91 | `tools/por_geo_farcall_census.py` | PoR-wide census of far calls that could reach START stub 6 (the WALLDEF wrapper); the GEO naming is historical | STATIC, DIAGNOSTIC | `tests/test_por_geo_farcall_census.py` |
| 92 | `tools/por_geo_farcall_dump_crosscheck.py` | Cross-check of the conditional far-call candidates toward stub 6 against RAM dumps | capture-scoped diagnostic (no label) | `tests/test_por_geo_farcall_dump_crosscheck.py` |
| 93 | `tools/por_geo_loader_caller_frame_probe.py` | Caller stack frames at the ten static loader call sites (companion to the loader target probe) | observe-only supplemental | `tests/test_por_geo_loader_caller_frame_probe.py` |
| 94 | `tools/por_geo_loader_open_chain_probe.py` | Static census of the DAX open and filename chain (GEO open path), re-derived from the bytes | static, observe-only; playable: false | `tests/test_por_geo_loader_open_chain_probe.py` |
| 95 | `tools/por_geo_loader_open_probe.py` | Static, observe-only trace of START's GEO-loader open path (routine 0x8624): the strongest file-byte contract; the archive name stays unresolved | static, observe-only; playable: false | `tests/test_por_geo_loader_open_probe.py` |
| 96 | `tools/por_geo_loader_output_probe.py` | What the GEO loader body writes to its output far pointer, and what fixes that pointer | observe-only | `tests/test_por_geo_loader_output_probe.py` |
| 97 | `tools/por_geo_loader_target_probe.py` | What the GEO loader call 0x0802:0x0716 reaches, and whether its contract fits | observe-only | `tests/test_por_geo_loader_target_probe.py` |
| 98 | `tools/por_geo_manifest.py` | Enumerates every GEO TOC block into a manifest and plan; writes no .DSN folder and no GEO*.DAT | ENUMERATION AND PLAN ONLY; playable: false | `tests/test_por_geo_manifest.py` |
| 99 | `tools/por_geo_plane2_observe.py` | Descriptive census and unresolved hypotheses for the per-cell plane-2 descriptor byte; emits nothing | OBSERVE-ONLY; emitted: [] | `tests/test_por_geo_plane2_observe.py` |
| 100 | `tools/por_geo_selector_format_probe.py` | GEO selector to filename chain: formatter bytes, fill arguments and dataflow; reads only GAME.OVR, START.EXE and an install listing | static and observe-only; never executes code | `tests/test_por_geo_selector_format_probe.py` |
| 101 | `tools/por_geo_selector_reference_probe.py` | Bounded decoded-reference census for the PoR GEO filename selector globals (DGROUP 0x49D6, 0x49D8, 0x5376) | bounded static census; archive and area mappings unresolved | `tests/test_por_geo_selector_reference_probe.py` |
| 102 | `tools/por_geo_single_block_plan.py` | One decoded GEO block from a test-only smoke plan to a one-design pipeline plan; area and entry are invented for the fixture | TEST-ONLY; playable: false | `tests/test_por_geo_single_block_plan.py` |
| 103 | `tools/por_geo_smoke_plan.py` | GEO manifest to a test-only map-smoke plan for por_pipeline.py; every design is labelled test-only | TEST-ONLY; playable: false | `tests/test_por_geo_smoke_plan.py` |
| 104 | `tools/por_geo_stub_farcall_argpush_frame.py` | Static caller-frame check of the nine argument-push-shape sites (follow-up to the shape tool) | observe-only (shape comparison) | `tests/test_por_geo_stub_farcall_argpush_frame.py` |
| 105 | `tools/por_geo_stub_farcall_argpush_shape.py` | Argument-push shape of the strong residue-compatible far calls toward START stub 6 | STATIC, DIAGNOSTIC; no events, no mappings | `tests/test_por_geo_stub_farcall_argpush_shape.py` |
| 106 | `tools/por_geo_stub_farcall_census.py` | PoR-wide census of far calls toward START stub 6; the GEO naming in the file and identifiers is historical | STATIC, DIAGNOSTIC | `tests/test_por_geo_stub_farcall_census.py` |
| 107 | `tools/por_h2_orphans.py` | Tests one hypothesis about the orphan ids left over by por_h2_shift | HYPOTHESIS, observation-only; binds no wall slot; playable: false | `tests/test_por_h2_orphans.py` |
| 108 | `tools/por_h2_shift.py` | Tests one hypothesis about the H2 routing shift of tools/por_view_predict.py | HYPOTHESIS, observation-only; binds no wall slot; playable: false | `tests/test_por_h2_shift.py` |
| 109 | `tools/por_hatari_input_probe.py` | Hatari key-input plan generator and validator for headless OpenUA runs: turns a JSON list of key presses into control-channel lines and a schedule | no Status label in the docstring head (not checked further) | `tests/test_por_hatari_input_probe.py` |
| 110 | `tools/por_hatari_load_trace.py` | Hatari GEMDOS trace checker: did OpenUA open and read DSN GEO files; compares each GEO open with a supplied DSN folder | read-only evidence checker | `tests/test_por_hatari_load_trace.py` |
| 111 | `tools/por_index_relation.py` | Scores several plausible readings of a WALLDEF byte as an 8X8D item index; does not settle any reading | HYPOTHESIS-COMPARISON-UNVERIFIED; playable: false | `tests/test_por_index_relation.py` |
| 112 | `tools/por_int3f_handler.py` | Locates the START.EXE INT 3Fh handler by static byte probe (VROOMM stubs enter the resident through INT 3Fh) | STATIC-PROBE-ONLY; playable: false | `tests/test_por_int3f_handler.py` |
| 113 | `tools/por_int3f_live_probe.py` | Verifies live INT 3Fh dispatch observations, read from debugger snapshot text files, against the pinned START.EXE; does not launch DOSBox-X | playable: false; no DOSBox-X launch | `tests/test_por_int3f_live_probe.py` |
| 114 | `tools/por_int3f_runtime_capture.py` | Verifies a DOSBox-X runtime capture of the INT 3Fh vector, read from debugger snapshot files, against the pinned START.EXE | playable: false; does not launch DOSBox-X | `tests/test_por_int3f_runtime_capture.py` |
| 115 | `tools/por_live_dump_identity.py` | Offline identity check of a pinned START.EXE entry window against one raw RAM dump; no emulator is contacted | playable: false; memory-dump identity only | `tests/test_por_live_dump_identity.py` |
| 116 | `tools/por_loadpieces_census.py` | Batch census of LOAD_PIECES (ECL opcode 0x37) operands; binds no WALLDEF block to a wall slot | CENSUS-ONLY; playable: false | `tests/test_por_loadpieces_census.py` |
| 117 | `tools/por_loadpieces_handler.py` | GAME.OVR 0x37 handler, dispatch and operand-parser probe (retail bytes only) | STATIC-PROBE-ONLY; playable: false | `tests/test_por_loadpieces_handler.py` |
| 118 | `tools/por_loadpieces_trace.py` | LOAD_PIECES (0x37) operand trace; binds no WALLDEF block and emits no module | TRACE-ONLY; playable: false | `tests/test_por_loadpieces_trace.py` |
| 119 | `tools/por_map.py` | One Gen1 GEO block, read from an explicit DAX file, to a normalized map and optionally a map-only design | MAP-ONLY; playable: false | `tests/test_por_map.py` |
| 120 | `tools/por_mapping_gate.py` | WALLDEF to 8X8D mapping gate: applies fixed hard gates to each reading in the slice-7 manifest; reopens no install | HYPOTHESIS-GATE-UNVERIFIED; playable: false | `tests/test_por_mapping_gate.py` |
| 121 | `tools/por_monster_pic_link.py` | Tests whether a monster record carries a picture id that selects a block in the same-numbered PIC, CPIC or SPRIT archive | HYPOTHESIS CHECK; playable: false | `tests/test_por_monster_pic_link.py` |
| 122 | `tools/por_overlay_group_map.py` | One VROOMM overlay group in a RAM dump, read-only memory map | MEMORY-MAP-PROBE-ONLY; playable: false | `tests/test_por_overlay_group_map.py` |
| 123 | `tools/por_pipeline.py` | One repeatable run over a user-supplied install to a map-only design; runs no game and verifies no art | MAP-ONLY PIPELINE; playable: false | `tests/test_por_pipeline.py` |
| 124 | `tools/por_plane3_field_layout_probe.py` | Bit layout of the plane-3 direction field (writer 0x167D4, clearer 0x166CB, reader 0x2EC47), read from the bytes | no Status label in the docstring head; read-only static | `tests/test_por_plane3_field_layout_probe.py` |
| 125 | `tools/por_proc_entry_anomalies.py` | Proc-entry anomalies in the VROOMM stub groups; no consistent origin is proved | STATIC-PROBE-ONLY; playable: false | `tests/test_por_proc_entry_anomalies.py` |
| 126 | `tools/por_runtime_capture_plan.py` | Runtime-capture readiness and CS:IP breakpoint plan; does not launch DOSBox-X or capture a hit | RUNTIME-PLAN-ONLY; playable: false | `tests/test_por_runtime_capture_plan.py` |
| 127 | `tools/por_save_geo_candidate_check.py` | Save-position vs GEO cell signature compatibility check for the two pinned saves | CANDIDATE-COMPATIBILITY-ONLY; playable: false; runtime_established: false | `tests/test_por_save_geo_candidate_check.py` |
| 128 | `tools/por_save_geo_join_plan.py` | One-area pipeline plan from a candidate save/GEO join: one named save and one named coordinate ordering | HYPOTHESIS-ONLY ADAPTER; runtime_binding_claimed: false | `tests/test_por_save_geo_join_plan.py` |
| 129 | `tools/por_save_geo_payload_probe.py` | Scans pinned saves for exact decoded GEO payloads; exact matches are compatibility evidence only | read-only diagnostic; no label | `tests/test_por_save_geo_payload_probe.py` |
| 130 | `tools/por_save_loader_trace.py` | The savgam owner at GAME.OVR:0x1F42C: static decode of the save-loader routine and what its instructions prove | static, read-only | `tests/test_por_save_loader_trace.py` |
| 131 | `tools/por_save_record_callees_probe.py` | Resolves the far targets of the save record routine GAME.OVR:0x1F42C (three far calls left open by por-save-loader-trace) | static, read-only | `tests/test_por_save_record_callees_probe.py` |
| 132 | `tools/por_save_state_probe.py` | Read-only saved-state byte probe (SAVGAMA.DAT / SAVGAMJ.DAT): reports the candidate byte fields | SAVE-BYTE-OBSERVATION-ONLY; playable: false | `tests/test_por_save_state_probe.py` |
| 133 | `tools/por_string_context.py` | For each observed on-screen string in a text gate JSON, which ECL opcode owns it (ownership table only) | OBSERVATION-ONLY EVIDENCE TABLE; accepted: false | `tests/test_por_string_context.py` |
| 134 | `tools/por_stub_tail_probe.py` | The fifth byte of each VROOMM stub slot | STATIC-PROBE-ONLY; playable: false | `tests/test_por_stub_tail_probe.py` |
| 135 | `tools/por_target_mask_probe.py` | Whether exact-absent far-call target windows match a pinned file once far-call segment words are masked | MASKED-OPERAND-HYPOTHESIS-ONLY | `tests/test_por_target_mask_probe.py` |
| 136 | `tools/por_view_geo_correlate.py` | Correlates captured first-person views with GEO geometry at each view's cell and facing | observation-only; binds no wall slot | `tests/test_por_view_geo_correlate.py` |
| 137 | `tools/por_view_predict.py` | Hypothesis H1 test of the first-person walk (the older GoldBox renderer model) | HYPOTHESIS TEST, observation-only | `tests/test_por_view_predict.py` |
| 138 | `tools/por_view_residual.py` | Explains two residuals of the H1 test in por_view_predict | HYPOTHESIS RESIDUAL ANALYSIS | `tests/test_por_view_residual.py` |
| 139 | `tools/por_view_tiles.py` | DOSBox-X window screenshot to 320x200 index frame, 11x11 cells, and 8X8D tile hits (M2 first-view analysis) | observation-only; binds no wall slot | `tests/test_por_view_tiles.py` |
| 140 | `tools/por_wall_0111_bound_update_probe.py` | Bound-update probe: far module routine 0x0AF8:0x0432, called from 0x03D3 | read-only (no label); executed: not established | `tests/test_por_wall_0111_bound_update_probe.py` |
| 141 | `tools/por_wall_0111_fill_callers_probe.py` | Body and argument layout of the zero-fill 0x0AF8:0x16A8, and the two START callers of the module targets | read-only (no label); executed: not established | `tests/test_por_wall_0111_fill_callers_probe.py` |
| 142 | `tools/por_wall_0111_module_target_probe.py` | Identity, caller ABI and bounded body of the far module targets 0x0AF8:0x023F and 0x0254 | read-only (no label); executed: not established | `tests/test_por_wall_0111_module_target_probe.py` |
| 143 | `tools/por_wall_0111_target_probe.py` | Identity of the far target 0x0464:0x0111 called from GAME.OVR 0x32270, and its body | STATIC-PROBE-ONLY; playable: false | `tests/test_por_wall_0111_target_probe.py` |
| 144 | `tools/por_wall_32392_table_census.py` | Bounded census of decoded accesses to the DS regions used by GAME.OVR 0x32392 | STATIC-CENSUS-ONLY; events_emitted: 0 | `tests/test_por_wall_32392_table_census.py` |
| 145 | `tools/por_wall_32392_trace_probe.py` | Static trace of the GAME.OVR routine at 0x32392 (conditional placement) | STATIC-PROBE-ONLY; mappings: [] | `tests/test_por_wall_32392_trace_probe.py` |
| 146 | `tools/por_wall_callee_probe.py` | Bounded call-edge probe from the GAME.OVR routine at 0x2EEF4 | STATIC-PROBE-ONLY; events_emitted: 0 | `tests/test_por_wall_callee_probe.py` |
| 147 | `tools/por_wall_candidates.py` | WALLDEF tile-index candidate previews: applies one documented CoK rule to PoR data and draws the result | HYPOTHESIS-UNVERIFIED; binds no wall slot | `tests/test_por_wall_candidates.py` |
| 148 | `tools/por_wall_far_target_probe.py` | Resolves the owner closure's far pointers through the overlay fixup and group evidence | STATIC-PROBE-ONLY; playable: false | `tests/test_por_wall_far_target_probe.py` |
| 149 | `tools/por_wall_group29_target_probe.py` | WALLDEF layout candidate, GAME.OVR group 29, target 0x05FD: is there a discoverable entry or call edge | STATIC-PROBE-ONLY; playable: false | `tests/test_por_wall_group29_target_probe.py` |
| 150 | `tools/por_wall_owner_probe.py` | Bounded decode of the GAME.OVR routine at 0x2EEF4 (the layout-unique predecessor of the WALLDEF literal) | STATIC-PROBE-ONLY; mappings: [] | `tests/test_por_wall_owner_probe.py` |
| 151 | `tools/por_wall_render_probe.py` | Static probe for the WALLDEF to 8X8D render path: do the DOS bytes establish the path | STATIC-PROBE-ONLY; mappings: [] | `tests/test_por_wall_render_probe.py` |
| 152 | `tools/por_walldef_table_link_probe.py` | The WALLDEF loader-to-table-to-renderer byte path, static only; reports unresolved runtime edges | no label; emits no mapping or art | `tests/test_por_walldef_table_link_probe.py` |
| 153 | `tools/por_walls.py` | Dungeon wall census (slice 4): GEO wall slots x WALLDEF blocks x 8X8D inventory, with per-slot binding status | CENSUS-ONLY; binds no wall slot | `tests/test_por_walls.py` |
| 154 | `tools/por_wheel_dataflow_probe.py` | Static dataflow of the wheel routine (GAME.OVR 0x0AA9, stride-0x15 records) | STATIC-PROBE-ONLY; playable: false | `tests/test_por_wheel_dataflow_probe.py` |
| 155 | `tools/por_wheel_prompt_probe.py` | Static byte probe of the translation-wheel prompt (GAME.OVR 0xAA9 region) | STATIC-PROBE-ONLY; playable: false | `tests/test_por_wheel_prompt_probe.py` |
| 156 | `tools/por_ecl_entry_table.py` | ECL entry table probe (T2.13): for ids 128..141, the offset each hypothesis rule (header slot, raw offset, vaddr) would start, with linear 12-instruction windows, a target-string check and mnemonic-level opcode flags (`data/work/por-ecl-entry-table/`) | HYPOTHESIS; playable: false; linear walks, no control flow | `tests/test_por_ecl_entry_table.py` |
| 157 | `tools/por_ecl_event_dispatch.py` | ECL event-dispatch check (T2.15, hypothesis D): every compare-like instruction (COMPARE, IF_*, ON_GOTO/ON_GOSUB, GETTABLE, GOTO/GOSUB) in the spec-menus linear walk; flags literal operands 128..141 with walk position, entry slot, next instructions and the first string after (`data/work/por-ecl-event-dispatch/`) | HYPOTHESIS; playable: false; linear walks, no control flow | `tests/test_por_ecl_event_dispatch.py` |
| 158 | `tools/por_event_var_finder.py` | Event-variable finder (T2.16): RAM addresses in the event-probe dumps whose byte or word follows the cell's plane-2 byte (eq, v & 0x7F, v - 128) with a per-v 90 % rule, a shuffled-label chance control and cross-run agreement; one candidate (0x01B4B1) passes in three runs, and it may be a copy of the cell descriptor (`data/work/por-event-var-finder/`) | HYPOTHESIS; playable: false; observation-only, no emulator | `tests/test_por_event_var_finder.py` |
| 159 | `tools/por_ecl_var_refs.py` | ECL variable-reference check (T2.17): maps linear 0x01B4B1 to the ECL word 0xC04F through the documented live DS 0x14A0 and the ECL getter table (0xC04B..0xC04F = DGROUP 0x6AAD..0x6AB1), then lists the ECL2/20 and ECL1/18 spec-menus walk operands that name the primary word or its neighbours, with the next 4 instructions and the first string after (`data/work/por-ecl-var-refs/`) | HYPOTHESIS; playable: false; verdict found as a reference only (three compare-like reads of 0xC04F in ECL1/18); linear walks, one quoted base | `tests/test_por_ecl_var_refs.py` |
| 160 | `tools/por_ecl_masked_dispatch.py` | Masked-id dispatch check (T2.18, hypothesis M): every AND reading word 0xC04F with literal 0x7F in the spec-menus linear walks of ECL2/20 and ECL1/18; for each masked literal 0..13 the first compare in the next 40 instructions and the first string after it, tested against the five live strings for 128+L (`data/work/por-ecl-masked-dispatch/`) | HYPOTHESIS; playable: false; verdict contradicted (three known literals tested, none matched within 10 instructions); linear walks, no control flow | `tests/test_por_ecl_masked_dispatch.py` |
| 161 | `tools/por_cell_buffer_check.py` | Cell-buffer check (T2.20, experiment E2): reads the far pointer at DGROUP 0x6A5C (linear 0x1B45C, live DS 0x14A0) in each event-probe dump and tests 24 layouts (plane offsets, yx/xy order, near/far, neighbours) against each cell's plane-2 byte, with a shuffled-label control; verdicts for the buffer and for the route (`data/work/por-cell-buffer-check/`) | HYPOTHESIS; playable: false; buffer confirmed on the 99 cells the probe did not poke; route inconclusive (writer link untested) | `tests/test_por_cell_buffer_check.py` |
| 162 | `tools/por_ecl_selector_scan.py` | ECL selector scan (T2.21, experiment E1, hypothesis S): every ON_GOTO / ON_GOSUB and GETTABLE in the spec-menus linear walks of ECL2/20 and ECL1/18 with selector, entries and count, the 6 preceding instructions and the 0xC04F / 128..141 / 0..13 flags, and every instruction with an address operand 0x9800 (direction unverified) (`data/work/por-ecl-selector-scan/`) | HYPOTHESIS; playable: false; pre-registered verdict inconclusive (ECL2/20 has one 0x9800 selector and two compare reads, neither with a key literal); linear walks, operand roles unverified | `tests/test_por_ecl_selector_scan.py` |
| 163 | `tools/por_extra_poke_check.py` | Extra-poke check (T2.23): for each cell and each `--extra-poke` record, the baseline byte (before the poke), the poked value and the after-`up` byte, classed unchanged / restored / other; and the 0x1B4B1 plane-2 test per run, with a distinct-value guard (`data/work/por-extra-poke-check/`) | HYPOTHESIS; playable: false; observation-only, no emulator | inconclusive for both live runs (two cells per run share one plane-2 or poke value, so a constant write and a buffer copy cannot be told apart); the raw rule reads both as a rewrite from the buffer | `tests/test_por_extra_poke_check.py` |
| 164 | `tools/por_observed_text_table.py` | `--install INSTALL [--data DATA] [--out OUT] [--with-oos]` | retail install (read only, GEO2 in POOLRAD); `data/work/por-text` event runs and text-gate JSON | independent re-derivation of the observed-text table (doc section 3.1): JSON and Markdown under `--out` (`data/work/por-observed-text-table/`); DERIVED-TABLE, labels hypothesis; playable: false | `tests/test_por_observed_text_table.py` |
| 165 | `tools/por_observed_events.py` | `--install INSTALL [--table FILE] [--sharing shared\|per-cell] [--start X,Y,F [--allow-hooked-start]] [--screen-class JSON] [--pictures JSON] --out OUT` | retail install (read only, POOLRAD); observed-text table JSON (`data/work/por-observed-text-table/`); optional observed-screen-class JSON (`data/work/por-observed-screen-class/`, labels only); optional event-picture-match JSON (`data/work/por-event-picture-match/`, hint only) | Tier-A design for area 2 block 20 (`base/` from `por_to_frua`, `POR2B20.DSN/` with observed-only message events: one per convertible value by default (`shared`), or one per hooked cell capped at 100 ENCR slots (`per-cell`); optional `--start` binds the start cell through `por_to_frua`, refused if an event hooks it unless `--allow-hooked-start`; `--screen-class` and `--pictures` add labels and hints only), sidecar JSON and loss report under `--out` (`data/work/por-observed-events/`); OBSERVED-TEXT EVENT GENERATOR, labels hypothesis, observed-only; playable: false, tier_c: not-run | `tests/test_por_observed_events.py` |
| 166 | `tools/por_orientation_check.py` | `python -I tools/por_orientation_check.py [--src REPO_ROOT] [--json]` | this checkout (reads `src/` and `tools/` only; no retail data) | stdout text or JSON; writes no files | ORIENTATION CHECK, HYPOTHESIS; checks the T4.8 PoR -> FRUA placement transform against the documented FRUA convention (`docs/por-frua-orientation.md`); playable: false, tier_c: not-run | `tests/test_por_orientation_check.py` |
| 167 | `tools/por_label_mirror_check.py` | `--install INSTALL --render-report R.json [R.json ...] [--survey-root DIR] [--out DIR]` | retail install (read only, POOLRAD); render reports and survey folders under `data/work/por-survey/` | JSON and Markdown under `--out` (`data/work/por-label-mirror/`): captured views re-rendered with the map and pose under identity, mirror, rotation and transpose, scored against the captures per survey; HYPOTHESIS, Tier B (visual); playable: false | `tests/test_por_label_mirror_check.py` |
| 168 | `tools/por_observed_screen_class.py` | `--install INSTALL [--data DATA] [--out OUT] [--text-table FILE] [--runs RUN ...]` | retail install (read only, POOLRAD); `data/work/por-text` event-probe runs; observed-text table JSON (`data/work/por-observed-text-table/`) | JSON and Markdown under `--out` (`data/work/por-observed-screen-class/`): screen class (message, menu, combat, map-view, other) of every window screenshot, aggregated per plane-2 value; unnamed `abnormal-NN*.png` files take the owner record of `tools/por_abnormal_shot_owner.py` (T9.10), undecidable ones are unattributed and left out of the counts; HYPOTHESIS, observation-only; playable: false | `tests/test_por_observed_screen_class.py` |
| 169 | `tools/por_status_snapshot.py` | `python tools/por_status_snapshot.py --out DIR` (DIR under `data/`; writes `por-status-snapshot.md` and `.json` only) | read only: `data/work/por-*` folders (Tier A result files), `data/work/full-suite-*.txt`, `docs/por-conversion-plan.md`, `docs/por-*.md` and `docs/por-evidence-status.md`, the process list, `data/work/dosbox-x/overlay/POOLRAD` | Markdown and JSON under `--out` (e.g. `data/work/por-status-snapshot/`): counts and file facts only; STATUS SNAPSHOT (records no result); playable: false | `tests/test_por_status_snapshot.py` |
| 170 | `tools/por_ecl_head_predict.py` | `--install INSTALL [--ecl 1] [--block 18] [--events EVENTS] -o OUT` (or `--dax FILE`) | retail install (read only; ECL1.DAX in POOLRAD) and optionally the live `events.json` (value counts only) | JSON and Markdown under `-o` (`data/work/por-ecl-head-predict/`): the ECL1/18 head listing (0x0016..0x013F), the 12 live plane-2 values under 8 assumption sets per start, and the verdict (`docs/por-ecl-head-predict.md`) | HYPOTHESIS; playable: false; verdict inconclusive (the first compare reads an unmodelled word, so no value's path past 0x001C is determined); straight-line evaluator, no control flow | `tests/test_por_ecl_head_predict.py` |
| 171 | `tools/por_ecl_getter_decode.py` | `--install INSTALL --out OUT` (OUT under `data/`) | retail install (read only; GAME.OVR in POOLRAD), file offsets; the getter 0x82DF and its two callees 0x7BCE and 0x7C8F | JSON and Markdown under `--out` (`data/work/por-ecl-getter-decode/`): the self-check of the documented getter facts, the class table, the table fits, the head-word target expressions and the H1/H2 verdict (`docs/por-ecl-getter-decode.md`) | STATIC; playable: false; H1 not supported, H2 fits the decoded code in shape; 16-bit decoder for the forms present (an unknown opcode is a refusal); path evaluator with runtime far-pointer cells left symbolic | `tests/test_por_ecl_getter_decode.py` |
| 172 | `tools/por_ecl_word_reader.py` | `--install INSTALL [--run RUN ...] [--word WORD ...] [--ds 0x14A0] [--out OUT]` (OUT under `data/`) | retail install (read only; GAME.OVR and the GEO blocks in POOLRAD) and event-probe run folders with RAM dumps (`events.json`, `ram/`; default ev-geo1-18 and ev-oos-ceiling) | JSON and Markdown under `--out` (`data/work/por-ecl-word-reader/`): the access each word takes from the getter decoder, the far-pointer cells and targets per dump, the value at the target before and after the first up, the DGROUP control for 0xC04F, constancy across cells, and the head inputs for `tools/por_ecl_head_predict.py --word` (`docs/por-ecl-word-reader.md`) | HYPOTHESIS; playable: false; reads only, class 0 and 1 table words and the DGROUP control; a failed control is reported, not hidden (ev-geo1-18 fails) | `tests/test_por_ecl_word_reader.py` |
| 173 | `tools/por_observed_text_table_a1.py` | `--install INSTALL [--data DATA] [--out OUT]` (OUT under `data/`) | retail install (read only; GEO1 block 18 in POOLRAD, plane 2); `data/work/por-text` event runs (ev-geo1-18, ev-t316, ev-t318), their text-gate JSON and the per-step RAM dump byte at 0x1B4B1 | JSON and Markdown under `--out` (`data/work/por-observed-text-table-a1/`): GEO1/18 OWN texts per plane-2 value, ENTRY-masked walks counted separately, plan checks (T3.5d, T3.16) and the one string-count discrepancy (`docs/por-observed-text-table-a1.md`) | DERIVED TABLE, labels hypothesis; ENTRY/OWN rule for the first step after area entry (6 cells in the no-reload run); playable: false | `tests/test_por_observed_text_table_a1.py` |
| 174 | `tools/por_entry_flag_finder.py` | `[--root ROOT] [--reload-run RUN] [--noreload-run RUN ...] [--out OUT] [--shuffles N] [--seed S] [--ok-only]` (OUT under `data/`) | existing event-probe dumps only (`data/work/por-text`); no emulator; run folders are not written | HYPOTHESIS, observation-only; playable: false. Entry-flag finder (T3.20): bytes that change at the first (entry) step of the no-reload runs, stay set, and are reset in the reload-each-cell run; 279 pass all conditions, mostly text buffers; 0x1B4B1 already reads 0x80 before the entry step | `tests/test_por_entry_flag_finder.py` |
| 175 | `tools/por_ceiling_event_link.py` | `[--walked JSON ...] [--gate JSON ...] [--screen JSON] [--out OUTDIR]` (OUT must have an ancestor named `data`) | ceiling-walked reports (`data/work/por-ceiling-walked`, `-oos`), text-gate outputs (`data/work/por-text/gate-reload12`, `gate-oos-ecl2`), observed-screen-class output (read only; the defaults are these) | JSON and Markdown under `--out` (`data/work/por-ceiling-event-link/`): ceiling colour against the screen kind and the event text of each walked record; hypothesis C tested (`docs/por-ceiling-event-link.md`) | HYPOTHESIS, association only; playable: false. Verdict CONTRADICTED as stated: all 23 dark shots carry interior or encounter text, but 34 of 57 measurable interior or encounter shots are white or cyan (all in-sample) | `tests/test_por_ceiling_event_link.py` |
| 176 | `tools/por_event_prelude_compare.py` | `--install INSTALL [--ecl N] [--block N] [--index N] --out OUT` (or `--dax PATH`; OUT under `data/`) | retail install (read only; ECL2.DAX in POOLRAD, block 20), walked with `tools/por_ecl_menu_walk.py` (spec-menus framing) | JSON and Markdown under `--out` (`data/work/por-event-prelude-compare/`): the instructions before and after each event string in the linear walk, and which features the three dark events (129, 137, 141) share that the white and cyan events do not; hypothesis P tested (`docs/por-event-prelude-compare.md`) | HYPOTHESIS, static association only; playable: false. Verdict SUPPORTED in one narrow form: `SETUP_MONSTER(#4,#1,#4)` directly before each dark string, not shared by any measured white or cyan event; one literal token from a search of 96 features, 3 dark vs 11 controls; the mnemonic-level form fails | `tests/test_por_event_prelude_compare.py` |
| 177 | `tools/por_event_picture_match.py` | `--install INSTALL [--runs-root DIR] [--run NAME ...] --out OUT` (or `OPENUA_POR_INSTALL`; OUT under `data/`) | retail install (read only; PIC, CPIC, HEAD, SPRIT, BODY archives), event-probe run folders in `data/work/por-text`, ECL2/20 walked with `tools/por_event_prelude_compare.py` | JSON and Markdown under `--out` (`data/work/por-event-picture-match/`): the picture shown in each event screen's pane matched against the install's art blocks, and the nearest `SETUP_MONSTER`/`PICTURE` operand compared with the block id; hypothesis Q tested (`docs/por-event-picture-match.md`) | HYPOTHESIS, static association only; playable: false. Verdict INCONCLUSIVE: 7 of 11 scored events have the operand equal to a matched block id, 4 differ, chance expectation 5.89; the three dark events 129, 137, 141 all match PIC block 4 with operand 4 | `tests/test_por_event_picture_match.py` |
| 178 | `tools/por_setup_monster_picture_rule.py` | `--install INSTALL [--ecl N] [--block N] [--index N] --match-json PATH --out OUT` (or `--dax PATH`, or `OPENUA_POR_INSTALL`; OUT under `data/`) | retail install (read only; ECL2.DAX in POOLRAD, block 20), walked as in `tools/por_event_prelude_compare.py`; the T9.4 match JSON (`data/work/por-event-picture-match/`), read only, no image re-matched | JSON and Markdown under `--out` (`data/work/por-setup-monster-picture-rule/`): rule R (pre-registered) on the matched PIC blocks: the first operand of the nearest SETUP_MONSTER in the 15-instruction pre-window against the matched block id, with a chance baseline; predictions for events with no live shot; the SETUP_MONSTER census (`docs/por-setup-monster-picture-rule.md`) | HYPOTHESIS, static association only; playable: false. Verdict SUPPORTED on rule R: 7 of 7 scored events equal, chance expectation 1.00 over 7 walk operand values, 4 distinct blocks behind the 7 events; predicted block 2 for 143 (no live shot) | `tests/test_por_setup_monster_picture_rule.py` |
| 179 | `tools/por_event_picture_match_failed.py` | `--install INSTALL [--runs-root DIR] [--run NAME ...] --out OUT` (or `OPENUA_POR_INSTALL`; OUT under `data/`) | retail install (read only; GEO plane 2 via `tools/por_map.py`, art archives via `tools/por_event_picture_match.py`), event-probe run folders in `data/work/por-text`, ECL2/20 walked with `tools/por_event_prelude_compare.py` | JSON and Markdown under `--out` (`data/work/por-event-picture-match-failed/`): the pane picture of FAILED event records (abnormal-stuck, undecodable-after, approach-readback), matched as in T9.4, with the pre-registered stale rule and a repeat report; the prediction for 143 (PIC block 2) checked and the other failed values compared with the nearest `SETUP_MONSTER` (`docs/por-event-picture-match-failed.md`) | HYPOTHESIS; playable: false. Prediction 143 -> block 2: CONFIRMED under the pre-registered rule (2 cells, one run), but both shots repeat the block-2 picture cell 130 showed earlier in the run; excluding repeats, no matched picture visible. 134 shows block 4 in a failed shot (differs from operand 0) | `tests/test_por_event_picture_match_failed.py` |
| 180 | `tools/por_event_t97_check.py` | `--install INSTALL [--runs-root DIR] [--run NAME] [--gate FILE] --out OUT` (or `OPENUA_POR_INSTALL`; OUT under `data/`) | retail install (read only; PIC and HEAD archives, ECL2/20 and the other ECL archives walked), event-probe run folders in `data/work/por-text` (`ev-t97` with its RAM dumps, `gate-t97/text-gate.json`) | JSON and Markdown under `--out` (`data/work/por-event-t97-check/`): the T9.5 picture check for 143 by pane crop, the proposed `fullscreen-text` class with a scan of the other run folders, and the award-text check (`docs/por-event-t97-check.md`) | HYPOTHESIS; playable: false. Picture 143 -> block 2 CONFIRMED for one distinct picture (two full frames, one run); the proposed full-screen class passes one distinct frame, and every positive is on an abnormal-stuck record; the award line is in no decoded ECL string (the gate sees STUMBLED, a decoded string) | `tests/test_por_event_t97_check.py` |
| 181 | `tools/por_abnormal_shot_owner.py` | `[--runs-root DIR] [--run NAME ...] --out OUT` (OUT under `data/`; default `data/work/por-text` for the runs root) | event-probe run folders in `data/work/por-text` (`events.json` and `shots/`), read only; the screen classifier imported from `tools/por_observed_screen_class.py` | JSON and Markdown under `--out` (`data/work/por-abnormal-shot-owner/`): the owner record of each `shots/abnormal-NN*.png` file (byte identity with a record's start shot, then mtime order), the frames of each recovery chain with a digest and a classifier reading (`docs/por-abnormal-shot-owner.md`) | HYPOTHESIS; playable: false. ev-t97 abnormal-01 belongs to record 3 (plane-2 140), not record 1 (143): the files are byte-identical to record 3's start shot; the names are a per-run counter that failed chains do not advance | `tests/test_por_abnormal_shot_owner.py` |
| 182 | `tools/por_abnormal_consumers_audit.py` | `[--runs-root DIR] [--run NAME ...] [--install INSTALL] [--stored-screen JSON] --out OUT` (OUT under `data/`; default `data/work/por-text` for the runs root; install from `--install` or `OPENUA_POR_INSTALL`) | event-probe run folders in `data/work/por-text` (`events.json`, `shots/`), the retail install (read only; GEO plane 2), the stored screen-class JSON; the owner, classifier and named-shot helpers are imported from the tools that own them; read only | JSON and Markdown under `--out` (`data/work/por-abnormal-consumers-audit-v2/` since T9.13; T9.11 run in `data/work/por-abnormal-consumers-audit/`): for each reader of the unnamed `abnormal-NN*.png` files, its attribution rule with cited lines; the owner-rule and first-abnormal-rule owner of each abnormal file; the named-shot check of the picture, ceiling and text claims (`docs/por-abnormal-consumers-audit.md`) | HYPOTHESIS; playable: false. The picture (141, 143), ceiling and text claims are SAFE (named shots only). The t97 check's published first-abnormal attribution is CHANGED (7 files, 143 -> 140); its wording is corrected to the owner rule (T9.12). The regenerated stored screen-class JSON is RESOLVED (0 stale rows); its pre-T910 copy is STALE (14 rows) | `tests/test_por_abnormal_consumers_audit.py` |
| 183 | `tools/por_observed_events_a1.py` | `--install INSTALL [--table FILE] [--start X,Y,F [--allow-hooked-start]] --out OUT` (OUT under `data/`; table default `data/work/por-observed-text-table-a1/`) | retail install (read only, POOLRAD; GEO1 block 18 and ECL1 block 18); GEO1/18 observed-text table JSON from `tools/por_observed_text_table_a1.py` | Tier-A design for area 1 block 18 (`base/` from `por_to_frua`, `POR1B18.DSN/` with observed-only message events: one per value with one specific OWN string and an OK OWN walk; the entry event, value 128, is recorded and not hooked), sidecar JSON and loss report under `--out` (`data/work/por-observed-events-a1/area1-b18/`); reuses the area-2 tool's write, census and verify functions by import; OBSERVED-TEXT EVENT GENERATOR, labels hypothesis, observed-only; playable: false, tier_c: not-run | `tests/test_por_observed_events_a1.py` |

## 3. Data flow

```
retail install (read only)
   |
   +-- por_dax_catalog / por_ecl_text_catalog ----> data/work/.../catalogue
   |        |
   |        +-- por_ecl_opcode_census, por_monster_*, por_item_*, por_pic_decode
   |
   +-- por_to_frua --area --block ----------------> design folder (+ loss report)
   |                                                     |
   |   user-made save state                              |
   |        |                                            |
   |   DOSBox-X harness (m1_capture, dosbox_run/ui,      |
   |   gamelink) -> por_event_probe / por_survey /       |
   |   por_synth_survey / por_explore                    |
   |        |                                            |
   |        +-> RAM dumps, screenshots, survey folders   |
   |                |                                    |
   |                +-> por_ram_text_diff -> por_text_gate -> gate JSON
   |                |                                    |
   |                +-> por_render_view, por_view_mismatch_report,
   |                    por_background_*, por_ceiling_probe, por_wall_binding
   |                                                     |
   +-----------------------------------------------------+
                                                         |
                    por_text_event (+ gate JSON) --> design with one message event
                                                         |
                    por_handoff_pack ----------------> handoff pack (tier_c: not-run)
```

`por_work_prune` acts only on the `data/work` folders it is pointed at.

## 4. What is verified and what is not

This section is a short summary. The claim-by-claim status (label, strength,
limits, evidence) is in [por-evidence-status.md](por-evidence-status.md); the
plan's progress log is [por-conversion-plan.md](por-conversion-plan.md). Current
to the plan's last 2026-11-21 entries (T9.12 and the T6.8 consolidation); the 2026-11-20 results are in the evidence
doc.

- Geometry and renderer: the host renderer reproduces 820 of 820 captured views.
  The plan calls that a fit to the data, not an independent prediction
  (`reproduced-from-captures`).
- Text: the M3 gate is met for ECL2/20 (22 strings over 99 cells, one block). At
  T3.2b it was NOT met ("have 14 of 20"). ECL1/18 has 4 strings, below the gate.
- Event text: the plane-2 byte of a GEO cell selects the text of the loaded ECL
  body (`verified-on-original`, 28 cells in one run, plus the joined runs). The
  mechanism is not established: the static dispatch checks are `contradicted` or
  `inconclusive`, and the leading engine-side candidate is a `hypothesis`.
- Ceiling colour: the dark top row on plane-2 129, 137 and 141 is a
  `hypothesis` (in-sample lead, one out-of-sample run); its cause is not
  established.
- Converter output: `por_to_frua` passes its structural checks for area 2 block
  20 (`self-check`). Walls are unverified candidate bindings; no art, monsters or
  items are emitted.
- Wall art delivery: open. The T4.2 study (`docs/por-wall-art-delivery.md`)
  recommends option A (slot mapping, no art) for T4.3; B is a gated pilot.
- Tier C (runtime in OpenUA/FRUA): `not-run`. Nothing here loads or plays a design
  in OpenUA. `playable: false` for every tool and every row.

## 5. Rules

- Nothing under `data/` is committed. Every output folder above is git-ignored.
- The retail install is never written. Save-file patches are made on a COPY,
  outside the install (`por_area_save`).
- The code word is never automated. Observation tools start from a save state
  the user made.
- Public tests use synthetic fixtures; they never start DOSBox-X or read the
  retail files.
- Every tool reports `playable: false`. Tier A is a structural check, Tier B a
  visual one, Tier C a runtime one (not run); see the plan's definition of a
  working module.
