# Pool of Radiance notes index (`docs/por-*.md`)

**Status: INDEX-ONLY. `playable: false`.** Generated 2026-11-20; re-checked 2026-11-21 (167 `docs/por-*.md` files on disk, all listed once, all links resolve); re-checked 2026-11-24 (169 on disk after `por-event-count.md` and `por-event-id-prereg.md`, listed once); 170 with `por-event-id-order-test.md` (2026-11-25); 189 with the 19 Roadmap v4 notes (2026-11-25). 190 with `por-coverage-report.md` (2026-11-26); 191 listed before `por-static-text-events.md` (2026-11-26), which makes 192. 191 with `por-locked-door-census.md` (2026-11-26). This page links the `docs/por-*.md` notes and classifies them. It records no new result, and nothing here is a conversion.

Governing document: [`por-conversion-plan.md`](por-conversion-plan.md) (milestones M1-M6, Tier A/B/C, roadmap and progress log). Read the plan first; use this page to find the note behind a question.

**How to use the tables.** Each note appears once, in the group that best fits its subject. **Status** is the note's own `Status:` line, shortened to 100 characters. **Tool** is the same-named `tools/` script when one exists, else the first `tools/` script the note names (unchecked, may be wrong) (blank if none). **State** is one of three values, assigned only from the text:

- `current`: no supersession and no static-only label applies; read the note as written, subject to its own status.
- `superseded`: the note's own text says it is withdrawn or replaced as a whole. Only one note qualifies: `por-geo-farcall-census`, whose GEO conclusion its own text withdraws. Localized corrections inside a note do not change its state, so `por-geo-run-capture-2026-11-17` (one superseded check inside an otherwise current note) is `current`.
- `historical`: the note's status line or title says it is static-only. The plan records that runtime observation of the original replaced the static probe series as the way work is chosen, so these notes are kept as evidence, not as a basis for new static probes.

Notes with no `Status:` line are marked `(no status line)`. The facts in the notes are not re-verified here.

## Runtime harness and observation (M1)

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-hatari-input-probe.md](por-hatari-input-probe.md) | tool and synthetic tests only. No runtime success is claimed. Nothing in this note shows that a... | `tools/por_hatari_input_probe.py` | current |
| [por-hatari-load-trace.md](por-hatari-load-trace.md) | (no status line) | `tools/por_hatari_load_trace.py` | current |
| [por-int3f-handler.md](por-int3f-handler.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_int3f_handler.py` reads the user-supplied... | `tools/por_int3f_handler.py` | historical |
| [por-int3f-live-dispatch.md](por-int3f-live-dispatch.md) | LIVE, START.EXE init only, no keys sent. `playable: false`. Two DOSBox-X debugger runs on a... | `tools/por_int3f_live_probe.py` | current |
| [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md) | RUNTIME CAPTURE PERFORMED, START.EXE init only. `playable: false`. A DOSBox-X debugger session... | `tools/por_int3f_runtime_capture.py` | current |
| [por-live-dump-identity.md](por-live-dump-identity.md) | offline, memory-dump identity only. `playable: false`. The tool... | `tools/por_live_dump_identity.py` | current |
| [por-runtime-capture-assessment.md](por-runtime-capture-assessment.md) | NO RUNTIME CODE TRACE CAPTURED. `playable: false`. | `tools/por_runtime_capture_plan.py` | current |
| [por-runtime-harness.md](por-runtime-harness.md) | M1 MECHANISM VERIFIED BY HAND (2026-11-19). Keyboard input by PostMessage is verified live (V8... | `tools/por_dosbox_run.py` | current |
| [por-runtime-observations.md](por-runtime-observations.md) | OBSERVED FROM THE RETAIL GAME, 2026-11-19. `playable: false`. Binds no wall tile or area yet.... | `tools/por_dosbox_ui.py` | current |
| [por-frua-dos.md](por-frua-dos.md) | untested live. `tools/por_frua_dos.py` has synthetic tests only | `tools/por_frua_dos.py` | current |
| [por-route-live.md](por-route-live.md) | OBSERVED ON ORIGINAL, one continuous run, route A up to its first fight. `playable: false`. |  | current |
| [por-heldout-live.md](por-heldout-live.md) | OBSERVED ON ORIGINAL, one run. `playable: false`. |  | current |
| [por-transition-live.md](por-transition-live.md) | OBSERVED ON ORIGINAL, one run, one gateway, both directions. `playable: false`. |  | current |
| [por-route-compare.md](por-route-compare.md) | ORIGINAL-VS-DESIGN TABLE for scripted route A (T12.20). Original side only... | `tools/por_route_compare.py` | current |

## Wall art and view rendering (M2, M4 renderer)

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-8x8d-archive-chain-probe.md](por-8x8d-archive-chain-probe.md) | `static-probe-only`. `playable: false`. `mappings: []`. `binding_established: false`. Verdict... | `tools/por_8x8d_archive_chain_probe.py` | historical |
| [por-8x8d-blocks.md](por-8x8d-blocks.md) | format check plus per-tile palette-index decode. `playable: false`. `tools/por_8x8d.py` checks... | `tools/por_8x8d.py` | current |
| [por-8x8d-dos-sites-probe.md](por-8x8d-dos-sites-probe.md) | `static-probe-only`. `playable: false`. `mappings: []`. `binding_established: false`. Verdict... | `tools/por_8x8d_dos_sites_probe.py` | historical |
| [por-8x8d-entry-call-probe.md](por-8x8d-entry-call-probe.md) | `static-probe-only`. `playable: false`. `mappings: []`. `binding_established: false`. Verdict... | `tools/por_8x8d_entry_call_probe.py` | historical |
| [por-8x8d-loader-probe.md](por-8x8d-loader-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `binding_established: false`. Answer... | `tools/por_8x8d_loader_probe.py` | historical |
| [por-ceiling-outcomes.md](por-ceiling-outcomes.md) | HYPOTHESIS. playable: false. Association only; no cause is claimed. Outcome of the top view row after walking in, against the cell's plane-2 descriptor. | `tools/por_ceiling_outcomes.py` | current |
| [por-ceiling-event-link.md](por-ceiling-event-link.md) | HYPOTHESIS. playable: false. Tests hypothesis C (ceiling colour set by the entry event) on existing walks: verdict CONTRADICTED as stated; all 23 dark shots carry interior or encounter text, 34 of 57 measurable interior or encounter shots are white or cyan. | `tools/por_ceiling_event_link.py` | current |
| [por-event-prelude-compare.md](por-event-prelude-compare.md) | HYPOTHESIS. playable: false. Static test of hypothesis P (the dark ceiling is set by opcodes the events 129, 137 and 141 share): the three dark events sit directly after `SETUP_MONSTER(#4,#1,#4)`, and no measured white or cyan event has that literal before its string. The mnemonic-level form fails; the support is one literal token found by a search of 96 features (3 dark vs 11 controls). | `tools/por_event_prelude_compare.py` | current |
| [por-setup-monster-picture-rule.md](por-setup-monster-picture-rule.md) | HYPOTHESIS. playable: false. Pre-registered re-test (T9.5, rule R) of the picture-match operand link: the first operand of the nearest SETUP_MONSTER in the 15-instruction pre-window against the matched PIC block id. Verdict SUPPORTED: 7 of 7 scored events equal, chance expectation 1.00; 4 distinct blocks behind the 7 events; one prediction (143, block 2) for a later live check. | `tools/por_setup_monster_picture_rule.py` | current |
| [por-event-picture-match.md](por-event-picture-match.md) | HYPOTHESIS. playable: false. Tests hypothesis Q (the operand of SETUP_MONSTER or PICTURE next to an event string names the picture block shown in its pane): verdict INCONCLUSIVE. The dark events 129, 137 and 141 all show PIC block 4 with operand 4, but 7 equal rows against a chance expectation of 5.89, and the HEAD-archive events 131, 136 and 147 differ. | `tools/por_event_picture_match.py` | current |
| [por-event-picture-match-failed.md](por-event-picture-match-failed.md) | HYPOTHESIS. playable: false. T9.6: the pane pictures of FAILED event records (abnormal-stuck, undecodable-after, approach-readback), matched as in T9.4 with a pre-registered stale rule. Prediction 143 -> PIC block 2 confirmed under that rule (2 cells, one run), but both shots repeat the block-2 picture of cell 130 from earlier in the run; excluding repeats, no matched picture is visible. Value 134 shows block 4 in one failed shot. | `tools/por_event_picture_match_failed.py` | current |
| [por-event-t97-check.md](por-event-t97-check.md) | HYPOTHESIS. playable: false. T9.8: live run ev-t97 checked three ways. Picture 143 -> PIC block 2 confirmed for one distinct picture (two full frames, one run). The proposed full-screen class passes one distinct frame, and every positive sits on an abnormal-stuck record. The award line is in no decoded ECL string; the gate sees STUMBLED, which is one. | `tools/por_event_t97_check.py` | current |
| [por-abnormal-shot-owner.md](por-abnormal-shot-owner.md) | HYPOTHESIS. playable: false. T9.9: which record owns each abnormal-NN shot file. NN is a per-run counter advanced only by successful chains, not the record index. In ev-t97 abnormal-01 is byte-identical to record 3's start shot (plane-2 140), not record 1's (143); the T9.8 attribution to record 1 is superseded. Seven runs checked. | `tools/por_abnormal_shot_owner.py` | current |
| [por-abnormal-consumers-audit.md](por-abnormal-consumers-audit.md) | HYPOTHESIS. playable: false. T9.11: which readers of the unnamed abnormal-NN shots attribute them, and by what rule. The picture (141, 143), ceiling and text claims read named shots only and are SAFE. The t97 check's published first-abnormal attribution is CHANGED (7 files, 143 -> 140), and the stored screen-class JSON is the pre-T910 copy is STALE (14 rows) and the regenerated file is RESOLVED (T9.12, 0 stale rows). Eleven runs; reproduced by import. | `tools/por_abnormal_consumers_audit.py` | current |
| [por-plane2-census.md](por-plane2-census.md) | HYPOTHESIS. playable: false. Counts only: which GEO blocks hold plane-2 values 129, 137 and 141, and how many cells. Candidates for an out-of-sample test; tests nothing. | `tools/por_plane2_census.py` | current |
| [por-ceiling-cells.md](por-ceiling-cells.md) | HYPOTHESIS. playable: false. Out-of-sample cells for the plane-2 129/137/141 lead: test and control cells on blocks other than GEO2.DAX/20. Nothing walked. | `tools/por_ceiling_cells.py` | current |
| [por-label-mirror-check.md](por-label-mirror-check.md) | HYPOTHESIS CHECK, Tier B. `playable: false`. Re-renders the captured views with the map mirrored, rotated and transposed; the identity matches every view. Binds no wall slot. | `tools/por_label_mirror_check.py` | current |
| [por-index-relation.md](por-index-relation.md) | HYPOTHESIS-COMPARISON-UNVERIFIED. `playable: false`. `tools/por_index_relation.py` scores... | `tools/por_index_relation.py` | current |
| [por-m2-first-view-analysis.md](por-m2-first-view-analysis.md) | OBSERVED FROM THE RETAIL GAME, 2026-11-20. `playable: false`. Binds no wall slot yet. One view... | `tools/por_view_tiles.py` | current |
| [por-mapping-gate.md](por-mapping-gate.md) | HYPOTHESIS-GATE-UNVERIFIED. `playable: false`. Binds no tile. | `tools/por_mapping_gate.py` | current |
| [por-wall-0111-bound-update-probe.md](por-wall-0111-bound-update-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `executed: not_established`. | `tools/por_wall_0111_bound_update_probe.py` | historical |
| [por-wall-0111-fill-callers-probe.md](por-wall-0111-fill-callers-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `executed: not_established`. Answer, by bytes under the... | `tools/por_wall_0111_fill_callers_probe.py` | historical |
| [por-wall-0111-module-target-probe.md](por-wall-0111-module-target-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `executed: not_established`. Answer: the two targets are... | `tools/por_wall_0111_module_target_probe.py` | historical |
| [por-wall-0111-target-probe.md](por-wall-0111-target-probe.md) | STATIC-PROBE-ONLY. `playable: false`. Answer: the callee is located uniquely at START.EXE... | `tools/por_wall_0111_target_probe.py` | historical |
| [por-wall-32392-table-census.md](por-wall-32392-table-census.md) | STATIC-CENSUS-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. | `tools/por_wall_32392_table_census.py` | historical |
| [por-wall-32392-trace-probe.md](por-wall-32392-trace-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. | `tools/por_wall_32392_trace_probe.py` | historical |
| [por-wall-callee-probe.md](por-wall-callee-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. Answer... | `tools/por_wall_callee_probe.py` | historical |
| [por-wall-candidates.md](por-wall-candidates.md) | (no status line) | `tools/por_wall_candidates.py` | current |
| [por-wall-far-target-probe.md](por-wall-far-target-probe.md) | STATIC-PROBE-ONLY. `playable: false`. Answer: conditional on a sibling-consensus delta; the... | `tools/por_wall_far_target_probe.py` | historical |
| [por-wall-group29-target-probe.md](por-wall-group29-target-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. Answer: an entry... | `tools/por_wall_group29_target_probe.py` | historical |
| [por-wall-owner-0x2eef4.md](por-wall-owner-0x2eef4.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. Answer... | `tools/por_wall_owner_probe.py` | historical |
| [por-wall-render-probe.md](por-wall-render-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. Answer... | `tools/por_wall_render_probe.py` | historical |
| [por-wall-runtime-capture-attempt.md](por-wall-runtime-capture-attempt.md) | BLOCKED AT COPY PROTECTION. No gameplay view reached. `playable: false`. Binds no wall cell. | GoldBox `tools/patch_pool_protection.py` (not in this repo) | current |
| [por-walldef-table-link-probe.md](por-walldef-table-link-probe.md) | static byte link only. This probe connects the partial group-29 WALLDEF-name path to a shared... | `tools/por_walldef_table_link_probe.py` | historical |
| [por-wallset-match.md](por-wallset-match.md) | AUTOMATIC SUGGESTION, NOT VISUALLY VERIFIED. `playable: false`. `binds_wall_slot: false`. | `tools/por_wallset_match.py` | current |

## Text and strings (M3)

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-ecl-codec-candidates.md](por-ecl-codec-candidates.md) | hypothesis-unverified. Acceptance: unverified. `playable: false`. No string is accepted as Pool... | `tools/por_ecl_codec_candidates.py` | current |
| [por-ecl-codec-static-probe.md](por-ecl-codec-static-probe.md) | static-probe-only. `playable: false`. Tool: `tools/por_ecl_codec_static.py`. Tests... | `tools/por_ecl_codec_static.py` | historical |
| [por-ecl-length-xref.md](por-ecl-length-xref.md) | static-xref-only. `playable: false`. Tool: `tools/por_ecl_length_xref.py`. Tests... | `tools/por_ecl_length_xref.py` | historical |
| [por-ecl-strings-census.md](por-ecl-strings-census.md) | census only. `playable: false`. `tools/por_ecl_strings.py` walks every retail ECL1-8 TOC block... | `tools/por_ecl_strings.py` | current |
| [por-ecl-text-diagnostic.md](por-ecl-text-diagnostic.md) | diagnostic-unaccepted. `playable: false`. Tool: `tools/por_ecl_text_diagnostic.py`. Tests... | `tools/por_ecl_text_diagnostic.py` | current |

## ECL scripts and events (M5)

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-ecl-1b-classifier-dump-probe.md](por-ecl-1b-classifier-dump-probe.md) | memory-byte call-chain cross-check only. `playable: false`; execution is not established. The... | `tools/por_ecl_1b_classifier_dump_probe.py` | current |
| [por-ecl-21-dispatch-probe.md](por-ecl-21-dispatch-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_ecl_21_dispatch_probe.py` reads the pinned... | `tools/por_ecl_21_dispatch_probe.py` | historical |
| [por-ecl-21-fixup-residue-probe.md](por-ecl-21-fixup-residue-probe.md) | STATIC-PROBE-ONLY. `playable: false`, `di_established: false`.... | `tools/por_ecl_21_fixup_residue_probe.py` | historical |
| [por-ecl-21-operand-helper-dump-probe.md](por-ecl-21-operand-helper-dump-probe.md) | memory-byte chain cross-check only. `playable: false`. This probe follows the `002B:0025` far... | `tools/por_ecl_21_operand_helper_dump_probe.py` | current |
| [por-ecl-21-stub6-dump-probe.md](por-ecl-21-stub6-dump-probe.md) | memory-byte target cross-check only. `playable: false`; execution is not established. This probe... | `tools/por_ecl_21_stub6_dump_probe.py` | current |
| [por-ecl-21-stub7-dump-probe.md](por-ecl-21-stub7-dump-probe.md) | MEMORY-BYTE-CROSS-CHECK-ONLY. `playable: false`. `tools/por_ecl_21_stub7_dump_probe.py` is a... | `tools/por_ecl_21_stub7_dump_probe.py` | current |
| [por-ecl-base-probe.md](por-ecl-base-probe.md) | static probe. `playable: false`. No base promoted. Tool: `tools/por_ecl_base_probe.py`. Tests... | `tools/por_ecl_base_probe.py` | historical |
| [por-ecl-cfg-loadpieces-census.md](por-ecl-cfg-loadpieces-census.md) | supplementary diagnostic only. `playable: false`. This census compares where the ordinary linear... | `tools/por_ecl_cfg_loadpieces_census.py` | current |
| [por-ecl-cfg-probe.md](por-ecl-cfg-probe.md) | candidate decode diagnostic only. `playable: false`. Runtime reachability is not established. | `tools/por_ecl_cfg_probe.py` | current |
| [por-ecl-decoder.md](por-ecl-decoder.md) | decode only. `playable: false`. `tools/por_ecl.py` reads one ECL block from an explicit PoR DAX... | `tools/por_ecl.py` | current |
| [por-ecl-entry-origin-probe.md](por-ecl-entry-origin-probe.md) | static probe. `playable: false`. No base or origin promoted. The decoder has a separate opt-in... | `tools/por_ecl_entry_origin_probe.py` | historical |
| [por-ecl-fixup-entry-probe.md](por-ecl-fixup-entry-probe.md) | STATIC-PROBE-ONLY. `playable: false`, `mappings: []`, no events.... | `tools/por_ecl_fixup_entry_probe.py` | historical |
| [por-ecl-fixup-probe.md](por-ecl-fixup-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_ecl_fixup_probe.py` reads the pinned retail... | `tools/por_ecl_fixup_probe.py` | historical |
| [por-ecl-handler-cursor-probe.md](por-ecl-handler-cursor-probe.md) | DIAGNOSTIC-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. The stream prefix is... | `tools/por_ecl_handler_cursor_probe.py` | current |
| [por-ecl-menu-framing-probe.md](por-ecl-menu-framing-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. | `tools/por_ecl_menu_framing_probe.py` | historical |
| [por-ecl-menu-walk-1-18.md](por-ecl-menu-walk-1-18.md) | HYPOTHESIS. `playable: false`. Menu walk under spec-menus; no control flow or menu semantics. | `tools/por_ecl_menu_walk.py` | current |
| [por-ecl-entry-table.md](por-ecl-entry-table.md) | HYPOTHESIS. `playable: false`. Ids 128..141 against the five header slots and raw offsets; linear windows only; verdict inconclusive. | `tools/por_ecl_entry_table.py` | current |
| [por-ecl-event-dispatch.md](por-ecl-event-dispatch.md) | HYPOTHESIS. `playable: false`. Hypothesis D (event id compared with literal constants 128..141): ECL2/20 has one such compare (128), none for 129/130/137/141; verdict contradicted in literal form. ECL1/18 plaza inconclusive. Linear walks only. | `tools/por_ecl_event_dispatch.py` | current |
| [por-ecl-menu-dispatch.md](por-ecl-menu-dispatch.md) | HYPOTHESIS. `playable: false`. Menu item count vs the next ON_GOTO/ON_GOSUB entry count, linear windows only; verdict contradicted (9 of 126). | `tools/por_ecl_menu_dispatch.py` | current |
| [por-ecl-menu-exceptions.md](por-ecl-menu-exceptions.md) | HYPOTHESIS. `playable: false`. The nine off-count menus of the dispatch check against the 117 equal ones; one post-hoc fight-word shape, not established. | `tools/por_ecl_menu_exceptions.py` | current |
| [por-ecl-native-framing-probe.md](por-ecl-native-framing-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. | `tools/por_ecl_native_framing_probe.py` | historical |
| [por-ecl-native-stream-probe.md](por-ecl-native-stream-probe.md) | DIAGNOSTIC-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. `complete: false`. | `tools/por_ecl_native_stream_probe.py` | current |
| [por-ecl-opcode2d-probe.md](por-ecl-opcode2d-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`. | `tools/por_ecl_opcode2d_probe.py` | historical |
| [por-ecl-stub6-key-arg-probe.md](por-ecl-stub6-key-arg-probe.md) | `playable: false`. `execution_established: false`. The archive selector and the requested id are... | `tools/por_ecl_stub6_key_arg_probe.py` | historical |
| [por-ecl-target-probe.md](por-ecl-target-probe.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_ecl_target_probe.py` reads the user-supplied... | `tools/por_ecl_target_probe.py` | historical |
| [por-loadpieces-census.md](por-loadpieces-census.md) | census only. `playable: false`. `tools/por_loadpieces_census.py` walks every TOC block of... | `tools/por_loadpieces_census.py` | current |
| [por-loadpieces-handler.md](por-loadpieces-handler.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_loadpieces_handler.py` reads the user-supplied... | `tools/por_loadpieces_handler.py` | historical |
| [por-loadpieces-trace.md](por-loadpieces-trace.md) | TRACE-ONLY. `playable: false`. `tools/por_loadpieces_trace.py` annotates each opcode `0x37` that... | `tools/por_loadpieces_trace.py` | current |
| [por-event-conversion-options.md](por-event-conversion-options.md) | PLANNING, observation-based. `playable: false`. Three options for converting observed events (O1 observed text only, O2 static-text catalogue, O3 wait). Corrects the five-value premise: 19 plane-2 values have observed text in GEO2/20. Recommends O1 for area 2 block 20. | | current |
| [por-observed-text-table.md](por-observed-text-table.md) | DERIVED TABLE, `playable: false`. Independent re-derivation of the 19-value observed-text table (section 3.1 of the event-conversion options note) from the run folders, the gate JSON and the GEO block. Reports three discrepancies with the doc. | `tools/por_observed_text_table.py` | current |
| [por-observed-text-table-a1.md](por-observed-text-table-a1.md) | DERIVED TABLE, labels hypothesis, `playable: false`. GEO1/18 observed-text table with the entry-event rule: 34 ok walks, 28 ENTRY-masked, 6 OWN; eight plane-2 values have no OWN ok walk. One discrepancy with the plan (string count: 7 vs 4). | `tools/por_observed_text_table_a1.py` | current |
| [por-observed-events-a1.md](por-observed-events-a1.md) | TIER-A GENERATOR, observed text only, labels hypothesis and observed-only, `playable: false`, Tier C not-run. Area 1 block 18 (GEO1/18) design with 2 observed-only message events (values 3 and 5), 2 cells hooked, 177 cells not converted (listed with reasons). Value 128 is the entry event: recorded, not hooked. Tier A pass. | `tools/por_observed_events_a1.py` | current |
| [por-observed-events.md](por-observed-events.md) | TIER-A GENERATOR, observed text only (option O1), `playable: false`, Tier C not-run. Area 2 block 20 design with 18 observed-only message events, 141 hooked cells, 17 cells not converted (listed with reasons). Tier A pass; the event-id to ECL mapping is not established. | `tools/por_observed_events.py` | current |
| [por-event-id-prereg.md](por-event-id-prereg.md) | PRE-REGISTRATION, records no result. `playable: false`, Tier C not-run. Rule O: static ordering test of event ids against SETUP_MONSTER offsets, 4 independent blocks; current verdict inconclusive (no held-out blocks). | `tools/por_event_id_order_test.py` (not implemented) | current |
| [por-event-id-order-test.md](por-event-id-order-test.md) | PRE-REGISTERED TEST RUN of rule O, label hypothesis, `playable: false`, Tier C not-run. Verdict INCONCLUSIVE (0 held-out blocks, 5 needed); in-sample 4 blocks all concordant, descriptive only. | `tools/por_event_id_order_test.py` | current |
| [por-event-count.md](por-event-count.md) | RE-COUNT, not a new observation. `playable: false`, Tier C not-run. 18 vs 19 observed events: 18 with the `(WHAT DO YOU DO?)` fragment excluded, 16 with it counted (131 and 136 conflict). Recommends 18 (hypothesis). Retail install absent, so no re-run; computed from the table JSON. | `tools/por_observed_events.py` | current |
| [por-observed-screen-class.md](por-observed-screen-class.md) | OBSERVATION-ONLY, `playable: false`. Classifies each event-probe screenshot (message, menu, combat, map-view) and aggregates by plane-2 value. Value 129 reaches a combat screen (one cell, abnormal episode) and value 128 a command menu (one record, recovered); no other observed value does. Pixel validation 8 of 8 on hand-read shots (4 of them are the reference shots; 4 of 4 independent). | `tools/por_observed_screen_class.py` | current |
| [por-ecl-cell-dispatch.md](por-ecl-cell-dispatch.md) | **inconclusive** (pre-registered rule). 2 of 6 scoreable primary triples hit... | `tools/por_ecl_cell_dispatch.py` | current |
| [por-ecl-cell-flow.md](por-ecl-cell-flow.md) | **supported-one-block** (block ECL2/20 only; not blind, non-discriminating)... | `tools/por_ecl_cell_flow.py` | current |
| [por-static-text-events.md](por-static-text-events.md) | **inconclusive** (zero scoreable; C5). H-T2 static: 16 selected, 0 scored. `playable: false`. | `tools/por_static_text_events.py` | current |
| [por-opcode-coverage.md](por-opcode-coverage.md) | COVERAGE TABLE (T12.9). `playable: false`, `runtime_verified: false`... | `tools/por_opcode_coverage.py` | current |
| [por-random-encounters.md](por-random-encounters.md) | static locator and manifest proposal for FRUA area 10; `playable: false`... | `tools/por_random_encounters.py` | current |
| [por-transition-candidates.md](por-transition-candidates.md) | CANDIDATE CENSUS, STATIC, PLUS THE TWO OBSERVED GATEWAY STEPS... | `tools/por_transition_candidates.py` | current |

## Maps, GEO, area binding and DSN emission

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-area-evidence.md](por-area-evidence.md) | static evidence only. `playable: false`. `mappings: []`. | `tools/por_area_evidence.py` | historical |
| [por-areatest-group19-modal.md](por-areatest-group19-modal.md) | the premature probe-only modal is diagnosed, and the no-probe AREATEST build has reached a... | `tools/dsn.py` | current |
| [por-door-caller-probe.md](por-door-caller-probe.md) | STATIC-PROBE-ONLY. `playable: false`. No door rule is proven. Tool... | `tools/por_door_caller_probe.py` | historical |
| [por-door-ds-entry-probe.md](por-door-ds-entry-probe.md) | STATIC-PROBE-ONLY. `playable: false`. The trigger is NOT established. Tool... | `tools/por_door_ds_entry_probe.py` | historical |
| [por-door-entry-route-census.md](por-door-entry-route-census.md) | STATIC-PROBE-ONLY. `playable: false`. `trigger_established: false`. No door rule is proven.... | `tools/por_door_entry_route_census.py` | historical |
| [por-door-flag2-candidate-runtime-20261118.md](por-door-flag2-candidate-runtime-20261118.md) | candidate behavior observed; PoR parity not established. The default converter remains... | `tools/por_pipeline.py` | current |
| [por-door-indirect-probe.md](por-door-indirect-probe.md) | STATIC-PROBE-ONLY. `playable: false`. The trigger is NOT established. Tool... | `tools/por_door_indirect_probe.py` | historical |
| [por-door-reader-branch-probe.md](por-door-reader-branch-probe.md) | STATIC-PROBE-ONLY. `playable: false`. No door or movement rule is proven. Tool... | `tools/por_door_reader_branch_probe.py` | historical |
| [por-dsn-load-smoke.md](por-dsn-load-smoke.md) | (no status line) | `tools/por_dsn_load_smoke.py` | current |
| [por-flag2-runtime-repeat-20261118.md](por-flag2-runtime-repeat-20261118.md) | the recorded observations re-parse exactly from the captured logs. This is a parser and... | `tools/por_flag2_runtime_repeat.py` | current |
| [por-geo-all-map-group.md](por-geo-all-map-group.md) | TEST-ONLY CONTAINER CHECK. `playable: false`. Nothing here is a conversion. | `tools/por_geo_all_map_group.py` | current |
| [por-geo-archive-selector-probe.md](por-geo-archive-selector-probe.md) | `playable: false`. The selector-to-stem-digit formula is established by a follow-up trace; the... | `tools/por_geo_archive_selector_probe.py` | historical |
| [por-geo-buffer-fill-probe.md](por-geo-buffer-fill-probe.md) | observe-only. `playable: false`. `fill_established: false`. `plane2_binding: not claimed`. | `tools/por_geo_buffer_fill_probe.py` | current |
| [por-geo-callee-identity-probe.md](por-geo-callee-identity-probe.md) | observe-only. `playable: false`. `consumer_established: false`. `mappings: []`. | `tools/por_geo_callee_identity_probe.py` | current |
| [por-geo-capture-aid.md](por-geo-capture-aid.md) | capture aid, not a capture. `playable: false`. `mappings: []`. No DOSBox-X run was made by this aid. | `tools/por_geo_capture_aid.py` | current |
| [por-geo-copy-helper-probe.md](por-geo-copy-helper-probe.md) | observe-only. `playable: false`. `executed: not_established`. `fill_established: false`. | `tools/por_geo_copy_helper_probe.py` | current |
| [por-geo-descriptor-probe.md](por-geo-descriptor-probe.md) | static evidence only. `playable: false`. `mappings: []`. `consumer_established: false`. | `tools/por_geo_descriptor_probe.py` | historical |
| [por-geo-door-semantics.md](por-geo-door-semantics.md) | CENSUS + STATIC TRACES + ONE PoR DOS RUNTIME ROUTE. No general flag-to-runtime rule is proven.... | `tools/por_geo_door_census.py` | historical |
| [por-geo-farcall-census.md](por-geo-farcall-census.md) | bounded static diagnostic. `playable: false`. No executed GEO load, block, area, or campaign... | `tools/por_geo_farcall_census.py` | superseded |
| [por-geo-farcall-dump-crosscheck.md](por-geo-farcall-dump-crosscheck.md) | capture-scoped diagnostic. `playable: false`; no GEO binding is established. The cross-check... | `tools/por_geo_farcall_dump_crosscheck.py` | current |
| [por-geo-loader-caller-frame-probe.md](por-geo-loader-caller-frame-probe.md) | stack-accounting-consistent-at-all-walked-sites. `playable: false`. `geo_output... | `tools/por_geo_loader_caller_frame_probe.py` | current |
| [por-geo-loader-open-chain-probe.md](por-geo-loader-open-chain-probe.md) | `playable: false`. The archive, the requested block and the GEO archive digit are not... | `tools/por_geo_loader_open_chain_probe.py` | historical |
| [por-geo-loader-open-probe.md](por-geo-loader-open-probe.md) | `playable: false`. Archive, requested id, and GEO block identity remain unresolved. | `tools/por_geo_loader_open_probe.py` | historical |
| [por-geo-loader-output-probe.md](por-geo-loader-output-probe.md) | archive-and-id-not-established. `playable: false`. `geo_output: not_established`.... | `tools/por_geo_loader_output_probe.py` | current |
| [por-geo-loader-target-probe.md](por-geo-loader-target-probe.md) | target identity is conditional; caller-frame accounting is consistent at six walked sites and... | `tools/por_geo_loader_target_probe.py` | current |
| [por-geo-manifest.md](por-geo-manifest.md) | enumeration and plan only. `playable: false`. No `.DSN` is written. | `tools/por_geo_manifest.py` | current |
| [por-geo-plane2-observe.md](por-geo-plane2-observe.md) | observe-only. `emitted: []`, `mappings: []`. No rule established. | `tools/por_geo_plane2_observe.py` | current |
| [por-geo-run-capture-2026-11-17.md](por-geo-run-capture-2026-11-17.md) | one boot-only run. `playable: false`. `mappings: []`. Not an area mapping. | `tools/por_geo_capture_aid.py` | current |
| [por-geo-selector-format-probe.md](por-geo-selector-format-probe.md) | `playable: false`. The formatter's behaviour is established from bytes. The formatted digit... | `tools/por_geo_selector_format_probe.py` | historical |
| [por-geo-selector-reference-probe.md](por-geo-selector-reference-probe.md) | bounded static census only. `playable: false`; archive and area mappings remain unresolved. | `tools/por_geo_selector_reference_probe.py` | historical |
| [por-geo-single-block-plan.md](por-geo-single-block-plan.md) | TEST-ONLY. `playable: false`. The area number and the entry point are invented for this fixture.... | `tools/por_geo_single_block_plan.py` | current |
| [por-geo-smoke-plan.md](por-geo-smoke-plan.md) | TEST-ONLY. `playable: false`. Nothing here is a conversion. | `tools/por_geo_smoke_plan.py` | current |
| [por-geo-stub-farcall-argpush-frame.md](por-geo-stub-farcall-argpush-frame.md) | frame-requirement-only. `playable: false`, `established: false`, `mappings: []`. Shape-frame... | `tools/por_geo_stub_farcall_argpush_frame.py` | current |
| [por-geo-stub-farcall-argpush-shape.md](por-geo-stub-farcall-argpush-shape.md) | STATIC-PROBE-ONLY. `playable: false`, `established: false`, `mappings: []`. Shape comparison only. | `tools/por_geo_stub_farcall_argpush_shape.py` | historical |
| [por-geo-stub-farcall-census.md](por-geo-stub-farcall-census.md) | STATIC-PROBE-ONLY. `playable: false`, `established: false`, `mappings: []`. | `tools/por_geo_stub_farcall_census.py` | historical |
| [por-geo-sweeptest.md](por-geo-sweeptest.md) | opt-in test harness. Nothing here is a conversion, and nothing here shows gameplay. It is... |  | current |
| [por-geo2-b20-door-runtime-parity-20261118.md](por-geo2-b20-door-runtime-parity-20261118.md) | PARTIAL RUNTIME CHECK. Two different harnesses; keep them apart. | `tools/por_map.py` | current |
| [por-locked-door-census.md](por-locked-door-census.md) | CENSUS of FRUA design edge passability. `playable: false`. `tier_c: not-run`. Nothing is run in the engine; the locked-door label is a hypothesis. | `tools/por_locked_door_census.py` | current |
| [por-offline-binding-audit.md](por-offline-binding-audit.md) | no proof path found offline. `playable: false`. `mappings: []`. No tool and no tests added. | `tools/por_map.py` | current |
| [por-plane3-field-layout-probe.md](por-plane3-field-layout-probe.md) | STATIC-PROBE-ONLY. `playable: false`. No door, passability or movement rule is proven. Tool... | `tools/por_plane3_field_layout_probe.py` | historical |
| [por-save-geo-candidate-check.md](por-save-geo-candidate-check.md) | candidate-compatibility only. `playable: false`. `runtime_established: false`.... | `tools/por_save_geo_candidate_check.py` | current |
| [por-save-geo-join-plan.md](por-save-geo-join-plan.md) | hypothesis-only adapter. `playable: false`. `runtime_binding_claimed: false`. This tool can turn... | `tools/por_save_geo_join_plan.py` | current |
| [por-save-geo-join-runtime-2026-11-18.md](por-save-geo-join-runtime-2026-11-18.md) | partial. Area-2 load, OpenUA entry coordinates, one blocked northward step and one successful... | `tools/por_save_geo_join_plan.py` | current |
| [por-save-geo-payload-probe.md](por-save-geo-payload-probe.md) | exact-byte diagnostic only. The two pinned saves contain no complete decoded GEO block and no... | `tools/por_save_geo_payload_probe.py` | current |
| [por-game-module.md](por-game-module.md) | TIER A ONLY. playable: false. tier_c: not-run. | `tools/por_game_module.py` | current |
| [por-slice-build.md](por-slice-build.md) | M4 slice assembled as one design, structural checks only. `playable: false`... | `tools/por_slice_build.py` | current |
| [por-slice-route.md](por-slice-route.md) | SCRIPTED ROUTE, structural only. `playable: false`. Not run. | `tools/por_slice_route.py` | current |

## FRUA target mapping

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-frua-target-mapping.md](por-frua-target-mapping.md) | STUDY, not a result. `playable: false`. Written 2026-11-20 as task T4.1 of... | `tools/dsn.py` | current |
| [por-frua-orientation.md](por-frua-orientation.md) | ORIENTATION CHECK, HYPOTHESIS. `playable: false`. Tier C not-run. Derives the FRUA cell, edge, facing and hook convention from the engine's step tables and checks the converter's `(col=y, row=x)` placement on synthetic bytes. Names what would settle the rest. | `tools/por_orientation_check.py` | current |
| [por-wall-art-delivery.md](por-wall-art-delivery.md) | STUDY, not a result. `playable: false`. T4.2: option A (slot mapping, no art) recommended; option B gated. Counts are static. | `tools/por_wall_art_counts.py` | current |
| [por-game001-check.md](por-game001-check.md) | read-back check only. `playable: false`. The tool confirms that the settings record of each... | `tools/por_pipeline.py` | current |
| [por-encounter-events.md](por-encounter-events.md) | ENCOUNTER EVENT GENERATOR, two encounters, Tier A structural checks only. `playable: false`. | `tools/por_encounter_events.py` | current |
| [por-frua-event-examples.md](por-frua-event-examples.md) | host-side census and recipes only, not played. | `tools/por_frua_event_census.py` | current |
| [por-monster-area-map.md](por-monster-area-map.md) | MAP-HYPOTHESIS, `playable: false`. Read only... | `tools/por_monster_area_map.py` | current |
| [por-newphlan-events.md](por-newphlan-events.md) | OBSERVED-TEXT EVENTS, area 11 (GEO3/0). Observed-only; `playable: false`... | `tools/por_newphlan_events.py` | current |
| [por-transition-events.md](por-transition-events.md) | GENERATOR AND STATIC CHECKS ONLY. `playable: false`. | `tools/por_transition_events.py` | current |

## Save states and GameLink

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-gamelink-client.md](por-gamelink-client.md) | CLIENT ONLY. playable: false. One live read-only framebuffer check performed; no gameplay input... | `tools/por_gamelink.py` | current |
| [por-gamelink-codeword-gate-2026-11-17.md](por-gamelink-codeword-gate-2026-11-17.md) | blocked before any GEO load. No input was delivered. `playable: false`. `mappings: []`. No GEO... |  | current |
| [por-gamelink-live-check-2026-11-17.md](por-gamelink-live-check-2026-11-17.md) | live read-only framebuffer check; no gameplay input or code execution captured. This checks that... | `tools/por_gamelink.py` | current |
| [por-save-loader-trace.md](por-save-loader-trace.md) | static trace. `playable: false`. `mappings: []`. No save-file offset or length is proven. | `tools/por_save_loader_trace.py` | historical |
| [por-save-record-callees.md](por-save-record-callees.md) | STATIC-PROBE-ONLY. `playable: false`. `resolved: false`. No save offset, length, or save-file... | `tools/por_save_record_callees_probe.py` | historical |
| [por-save-state-probe.md](por-save-state-probe.md) | save-byte observation only. `playable: false`. `runtime_established: false`. | `tools/por_save_state_probe.py` | current |
| [por-save-wheel-check.md](por-save-wheel-check.md) | BLOCKED. Saves do not reach a menu without the code word. `playable: false`. Binds no wall cell. |  | current |
| [por-wheel-dataflow-probe.md](por-wheel-dataflow-probe.md) | STATIC-PROBE-ONLY. `playable: false`. Retail bytes plus one RAM dump, read-only. Every result is... | `tools/por_wheel_dataflow_probe.py` | historical |
| [por-wheel-prompt-trace.md](por-wheel-prompt-trace.md) | STATIC-PROBE-ONLY. `playable: false`. Retail bytes only. No runtime evidence. The wheel's symbol... | `tools/por_wheel_prompt_probe.py` | historical |

## Everything else

| Note | Status | Tool | State |
| --- | --- | --- | --- |
| [por-boots-slot-fallback.md](por-boots-slot-fallback.md) | (no status line) |  | current |
| [por-candidate-procs.md](por-candidate-procs.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_candidate_procs.py` takes the two 0x2b far-call... | `tools/por_candidate_procs.py` | historical |
| [por-conversion-plan.md](por-conversion-plan.md) | PLAN, written 2026-11-19. `playable: false`. Nothing here is a result. Supersedes the open-ended... |  | current |
| [por-converter.md](por-converter.md) | eight analysis slices (1 to 8), plus a supplementary ECL census, a pipeline and retail static... | `tools/por_convert.py` | historical |
| [por-coverage-matrix.md](por-coverage-matrix.md) | inventory only. playable: false. | `tools/por_coverage_matrix.py` | current |
| [por-coverage-report.md](por-coverage-report.md) | M6 COVERAGE REPORT. `playable: false`. M6 gate not met. Per-area placements, labelled; records no new result. | `tools/por_coverage_report.py` | current |
| [por-farcall-resolution.md](por-farcall-resolution.md) | STATIC-PROBE-ONLY. `playable: false`. `tools/por_farcall_resolve.py` reads the user-supplied... | `tools/por_farcall_resolve.py` | historical |
| [por-overlay-group-map.md](por-overlay-group-map.md) | MEMORY-MAP-PROBE-ONLY. `playable: false`. The probe reads one RAM dump and the pinned retail... | `tools/por_overlay_group_map.py` | current |
| [por-proc-entry-anomalies.md](por-proc-entry-anomalies.md) | STATIC-PROBE-ONLY. `playable: false`. No consistent origin is proved. Five well-formed stub... | `tools/por_proc_entry_anomalies.py` | historical |
| [por-stub-tail-byte.md](por-stub-tail-byte.md) | STATIC-PROBE-ONLY. `playable: false`. The tail byte's meaning is not decided. The zero-only... | `tools/por_stub_tail_probe.py` | historical |
| [por-target-mask-probe.md](por-target-mask-probe.md) | MASKED-OPERAND-HYPOTHESIS-ONLY. `playable: false`. This is a diagnostic test of one hypothesis... | `tools/por_target_mask_probe.py` | current |
| [por-notes-index.md](por-notes-index.md) | INDEX-ONLY. `playable: false`. Lists the notes; makes no result claims. |  | current |
| [por-tools-overview.md](por-tools-overview.md) | OVERVIEW. `playable: false`. Pipeline-ordered guide to the 2026-11-20 PoR tools. |  | current |
| [por-evidence-status.md](por-evidence-status.md) | EVIDENCE STATUS (consolidation). `playable: false`. One table of the claims in the plan and notes, each with status, strength, limits and evidence; records no new result. | | current |
| [por-conversion-summary.md](por-conversion-summary.md) | SUMMARY, user-facing. `playable: false`. Pipeline, verified vs hypothesis, what is not done, the live-run harness and ranked next steps; records no new result. | | current |
| [por-ecl-opcode-ledger.md](por-ecl-opcode-ledger.md) | LEDGER (evidence ledger skeleton). `playable: false`. Per-opcode evidence; all unverified except observed string owners. | `tools/por_ecl_opcode_census.py` | current |
| [por-text-other-areas-study.md](por-text-other-areas-study.md) | STUDY. `playable: false`. How to capture text beyond ECL2/20; ranked targets and the embedded-ECL-body risk. | `tools/por_area_save.py` | current |
| [por-event-var-finder.md](por-event-var-finder.md) | HYPOTHESIS, observation-only. `playable: false`. Candidate RAM addresses that follow the plane-2 byte across event cells; one candidate (0x01B4B1) passes in three runs and may be a copy of the cell descriptor. | `tools/por_event_var_finder.py` | current |
| [por-entry-flag-finder.md](por-entry-flag-finder.md) | HYPOTHESIS, observation-only. `playable: false`. Offline search for guest RAM bytes that hold the 'entry already fired' state; 279 candidates pass all conditions, most look like text buffers, and 0x1B4B1 does not change at the entry step in these dumps. | `tools/por_entry_flag_finder.py` | current |
| [por-ecl-var-refs.md](por-ecl-var-refs.md) | HYPOTHESIS, static. `playable: false`. Linear 0x01B4B1 maps to ECL word 0xC04F under the quoted live DS 0x14A0; ECL1/18 reads 0xC04F in three compare-like instructions (two against ids 132 and 138), but the id-128 compares read 0x6DC7. A reference, not an identification. | `tools/por_ecl_var_refs.py` | current |
| [por-ecl-selector-scan.md](por-ecl-selector-scan.md) | HYPOTHESIS, static. `playable: false`. ON_GOTO selector [0x9800] in ECL2/20 (21 entries): two compare reads of 0x9800, neither with a literal 128..141; pre-registered verdict inconclusive. Post-run reading: a counter 0..20 bounded by literal 20, leaning contradicted in the stated form. Operand roles unverified; linear walks. | `tools/por_ecl_selector_scan.py` | current |
| [por-ecl-masked-dispatch.md](por-ecl-masked-dispatch.md) | HYPOTHESIS, static. `playable: false`. AND with 0x7F on word 0xC04F (ECL2/20, ECL1/18), then compares on masked literals 0..13 with their first strings: three known literals tested, none matched within 10 instructions; verdict contradicted. Linear walks, destination of the AND not established. | `tools/por_ecl_masked_dispatch.py` | current |
| [por-ecl-head-predict.md](por-ecl-head-predict.md) | HYPOTHESIS, static. `playable: false`. Straight-line evaluator of the ECL1/18 head (0x0016..0x013F) with the plane-2 value in word 0xC04F, for the 12 live values under 8 assumption sets: the first compare reads an unmodelled word 0x4A34, so every run is undetermined; verdict inconclusive. The plaza menu's predecessor compares 0x4A35, not 0xC04F. | `tools/por_ecl_head_predict.py` | current |
| [por-ecl-word-reader.md](por-ecl-word-reader.md) | HYPOTHESIS, static and read-only RAM. `playable: false`. Reads the far-pointer table words of the getter (0x4A34, 0x4A35, 0x4AE7 class 0; 0x6DD2 class 1) in the live dumps: the pointer pair is the same in every cell (0x0000:0x3996, 0x0000:0x3A16) and the values read 0. The DGROUP control for 0xC04F passes in ev-oos-ceiling (27/27) and fails in ev-geo1-18 (2/29), so that run's readings are distrusted. The head evaluator with these words still stops before any string under all 8 sets. | `tools/por_ecl_word_reader.py` | current |
| [por-ecl-getter-decode.md](por-ecl-getter-decode.md) | HYPOTHESIS, static. `playable: false`. Decodes the getter's non-DGROUP branch: words below 0xC04B are not DS offsets (H1 not supported); the head words 0x4A34, 0x4A35, 0x4AE7 and 0x6DD2 read through far-pointer cells in DS (H2 fits in shape), whose contents are not in the file. | `tools/por_ecl_getter_decode.py` | current |
| [por-extra-poke-check.md](por-extra-poke-check.md) | HYPOTHESIS, observation-only. `playable: false`. T2.23: the two `--extra-poke` live runs. The byte at 0x1B4B1 after the step reads as a rewrite from the buffer under the raw rule, but every cell in each run expects one value, so the verdict is inconclusive. | `tools/por_extra_poke_check.py` | current |
| [por-cell-buffer-check.md](por-cell-buffer-check.md) | HYPOTHESIS, observation-only. `playable: false`. E2: the far pointer at DGROUP 0x6A5C names 0x3DA10 in every cell; the primary layout (+0x200, 16y+x) matches plane 2 in 99 of 99 cells the probe did not poke, and neighbour and transposed layouts do not. Route to 0x6AB1 inconclusive: buffer content only. | `tools/por_cell_buffer_check.py` | current |
| [por-event-dispatch-synthesis.md](por-event-dispatch-synthesis.md) | SYNTHESIS, read-only. `playable: false`. Claims on the GEO cell byte to ECL route, each classed and marked against the live mapping. | | current |
| [por-frua-event-hook.md](por-frua-event-hook.md) | STUDY, read-only. `playable: false`. Checks the T4.7b hook assumptions (cell byte 4 = event index + 1, 0 = none, shared events, fire on entry, message text ids, limits) against engine and doc sources; shared-event use is unknown. | `tools/dsn.py` | current |
| [por-status-snapshot.md](por-status-snapshot.md) | TOOL NOTE, read-only status snapshot (no new result). `playable: false`. Counts the Tier A result files, the latest full-suite log, plan task lines, 'not run' notes and the POOLRAD overlay. | `tools/por_status_snapshot.py` | current |

## Other docs the plan relies on (not `por-*`)

- [`dosbox-x-savestates.md`](dosbox-x-savestates.md): PoR save-state slots that vanished under DOSBox-X; a config change, not yet verified.
- [`data-work-pruned-2026-11-19.md`](data-work-pruned-2026-11-19.md): which `data/work/` probe folders were deleted on 2026-11-19; the notes' findings stand, but re-checks need the named tool.
- [`dax-format.md`](dax-format.md): the DOS `.DAX` graphics container layout, reverse-engineered from Champions of Krynn and Death Knights of Krynn files.
- [`daa-format.md`](daa-format.md): the Amiga `.DAA` counterpart of `.DAX`: big-endian, bitplanar, with its own palette.
- [`geo-editor.md`](geo-editor.md): the in-engine GEO area-map editor (`jt243`), the operational spec for the GEO cell table the offline tools write.
