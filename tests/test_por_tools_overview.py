"""Checks for docs/por-tools-overview.md (synthetic: reads only repo files)."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "por-tools-overview.md"

# Tools that exist today and must each have a row (the list from the task).
EXPECTED_TOOLS = [
	"por_dax_catalog", "por_ecl_text_catalog", "por_to_frua",
	"por_text_event", "por_handoff_pack", "por_ecl_opcode_census",
	"por_monster_layout_check", "por_monster_decode", "por_item_layout_check",
	"por_item_decode", "por_pic_decode", "por_event_probe",
	"por_event_cells", "por_text_gate", "por_ram_text_diff",
	"por_render_view", "por_view_mismatch_report", "por_ceiling_probe",
	"por_background_source", "por_background_model", "por_wall_binding",
	"por_work_prune", "por_survey", "por_synth_survey",
	"por_explore", "por_area_save", "por_m1_capture",
	"por_gamelink", "por_dosbox_run", "por_dosbox_ui",
	"por_ceiling_walked", "por_ceiling_outcomes", "por_plane2_census",
	"por_ceiling_cells", "por_wall_art_counts", "por_ecl_menu_walk",
	"por_ecl_menu_dispatch", "por_ecl_menu_exceptions", "por_ecl_entry_table", "por_ecl_event_dispatch", "por_event_var_finder", "por_ecl_var_refs", "por_ecl_masked_dispatch", "por_cell_buffer_check", "por_ecl_selector_scan", "por_ecl_head_predict", "por_ecl_getter_decode", "por_ecl_word_reader", "por_extra_poke_check", "por_8x8d",
	"por_8x8d_archive_chain_probe", "por_8x8d_dos_sites_probe", "por_8x8d_entry_call_probe",
	"por_8x8d_loader_probe", "por_area_evidence", "por_candidate_procs",
	"por_convert", "por_coverage_matrix", "por_door_caller_probe",
	"por_door_ds_entry_probe", "por_door_entry_route_census", "por_door_indirect_probe",
	"por_door_reader_branch_probe", "por_dsn_load_smoke", "por_ecl",
	"por_ecl_1b_classifier_dump_probe", "por_ecl_21_dispatch_probe", "por_ecl_21_fixup_residue_probe",
	"por_ecl_21_operand_helper_dump_probe", "por_ecl_21_stub6_dump_probe", "por_ecl_21_stub7_dump_probe",
	"por_ecl_base_probe", "por_ecl_cfg_loadpieces_census", "por_ecl_cfg_probe",
	"por_ecl_codec_candidates", "por_ecl_codec_static", "por_ecl_entry_origin_probe",
	"por_ecl_fixup_entry_probe", "por_ecl_fixup_probe", "por_ecl_handler_cursor_probe",
	"por_ecl_length_xref", "por_ecl_menu_framing_probe", "por_ecl_native_framing_probe",
	"por_ecl_native_stream_probe", "por_ecl_opcode2d_probe", "por_ecl_strings",
	"por_ecl_stub6_key_arg_probe", "por_ecl_target_probe", "por_ecl_text_diagnostic",
	"por_ecl_to_frua_events", "por_farcall_resolve", "por_flag2_runtime_repeat",
	"por_game001", "por_geo_all_map_group", "por_geo_archive_selector_probe",
	"por_geo_buffer_fill_probe", "por_geo_callee_identity_probe", "por_geo_capture_aid",
	"por_geo_copy_helper_probe", "por_geo_descriptor_probe", "por_geo_door_census",
	"por_geo_farcall_census", "por_geo_farcall_dump_crosscheck", "por_geo_loader_caller_frame_probe",
	"por_geo_loader_open_chain_probe", "por_geo_loader_open_probe", "por_geo_loader_output_probe",
	"por_geo_loader_target_probe", "por_geo_manifest", "por_geo_plane2_observe",
	"por_geo_selector_format_probe", "por_geo_selector_reference_probe", "por_geo_single_block_plan",
	"por_geo_smoke_plan", "por_geo_stub_farcall_argpush_frame", "por_geo_stub_farcall_argpush_shape",
	"por_geo_stub_farcall_census", "por_h2_orphans", "por_h2_shift",
	"por_hatari_input_probe", "por_hatari_load_trace", "por_index_relation",
	"por_int3f_handler", "por_int3f_live_probe", "por_int3f_runtime_capture",
	"por_live_dump_identity", "por_loadpieces_census", "por_loadpieces_handler",
	"por_loadpieces_trace", "por_map", "por_mapping_gate",
	"por_monster_pic_link", "por_overlay_group_map", "por_pipeline",
	"por_plane3_field_layout_probe", "por_proc_entry_anomalies", "por_runtime_capture_plan",
	"por_save_geo_candidate_check", "por_save_geo_join_plan", "por_save_geo_payload_probe",
	"por_save_loader_trace", "por_save_record_callees_probe", "por_save_state_probe",
	"por_string_context", "por_stub_tail_probe", "por_target_mask_probe",
	"por_view_geo_correlate", "por_view_predict", "por_view_residual",
	"por_view_tiles", "por_wall_0111_bound_update_probe", "por_wall_0111_fill_callers_probe",
	"por_wall_0111_module_target_probe", "por_wall_0111_target_probe", "por_wall_32392_table_census",
	"por_wall_32392_trace_probe", "por_wall_callee_probe", "por_wall_candidates",
	"por_wall_far_target_probe", "por_wall_group29_target_probe", "por_wall_owner_probe",
	"por_wall_render_probe", "por_walldef_table_link_probe", "por_walls",
	"por_wheel_dataflow_probe", "por_wheel_prompt_probe", "por_observed_text_table",
	"por_observed_text_table_a1",
	"por_entry_flag_finder",
	"por_observed_events", "por_observed_events_a1", "por_event_id_order_test", "por_orientation_check", "por_label_mirror_check",
	"por_observed_screen_class", "por_status_snapshot", "por_ceiling_event_link",
	"por_event_prelude_compare", "por_event_picture_match",
	"por_setup_monster_picture_rule", "por_event_picture_match_failed",
	"por_event_t97_check", "por_abnormal_shot_owner",
	"por_abnormal_consumers_audit",
	"por_ecl_cell_dispatch", "por_ecl_cell_flow", "por_encounter_events", "por_frua_dos", "por_frua_event_census", "por_game_module", "por_monster_area_map", "por_newphlan_events", "por_opcode_coverage", "por_random_encounters", "por_route_compare", "por_slice_build", "por_slice_route", "por_transition_candidates", "por_transition_events", "por_wallset_match",
	"por_coverage_report", "por_locked_door_census", "por_static_text_events",
]


def _text() -> str:
	return DOC.read_text(encoding="utf-8")


def _table_rows() -> list[str]:
	return [l for l in _text().split("\n") if re.match(r"^\| \d+ \|", l)]


def test_doc_exists_with_status_line():
	assert DOC.is_file(), "docs/por-tools-overview.md is missing"
	text = _text()
	assert re.search(r"^Status: OVERVIEW\b.*playable: false", text, re.M), \
		"doc needs a 'Status: OVERVIEW ... playable: false' line"
	assert "2026-11-20" in text


def test_every_mentioned_tool_path_exists():
	mentioned = set(re.findall(r"tools/(por_[a-z0-9_]+)\.py", _text()))
	assert mentioned, "doc mentions no tools"
	missing = sorted(t for t in mentioned if not (ROOT / "tools" / f"{t}.py").is_file())
	assert not missing, f"doc names tools that do not exist: {missing}"


def test_every_existing_tool_in_list_has_a_row():
	text = _text()
	existing = [t for t in EXPECTED_TOOLS if (ROOT / "tools" / f"{t}.py").is_file()]
	no_row = [t for t in existing if f"tools/{t}.py" not in "\n".join(_table_rows())]
	assert not no_row, f"tools without a table row: {no_row}"
	assert len(_table_rows()) == len(existing) == len(set(existing)), \
		"table row count does not match the number of existing tools"


def test_every_mentioned_test_file_exists():
	mentioned = set(re.findall(r"tests/(test_por_[a-z0-9_]+\.py)", _text()))
	assert mentioned, "doc mentions no test files"
	missing = sorted(t for t in mentioned if not (ROOT / "tests" / t).is_file())
	assert not missing, f"doc names test files that do not exist: {missing}"


def test_each_row_names_its_test_file():
	for row in _table_rows():
		m = re.search(r"tools/(por_[a-z0-9_]+)\.py", row)
		assert m, f"row without a tool path: {row[:80]}"
		test = f"tests/test_{m.group(1)}.py"
		assert f"`{test}`" in row, f"row for {m.group(1)} lacks its test file {test}"


def test_no_overclaiming_phrases():
	text = _text()
	for phrase in ("fully verified", "playable: true", "works in OpenUA"):
		assert phrase not in text, f"doc must not contain '{phrase}'"


def test_caveats_and_gates_kept_verbatim():
	text = _text()
	# The text gate is not met and the plan says so; the doc must keep that.
	assert "have 14 of 20" in text
	assert "NOT met" in text
	assert "Tier C" in text and "not-run" in text
	assert "wall art delivery" in text.lower() and "open" in text.lower()
	assert "candidate" in text.lower()


def test_rules_and_links_present():
	text = _text()
	assert "por-notes-index.md" in text
	assert "por-conversion-plan.md" in text
	for rule in ("data/", "never", "synthetic"):
		assert rule in text, f"rules section lacks '{rule}'"
	assert (ROOT / "docs" / "por-notes-index.md").is_file()
	assert (ROOT / "docs" / "por-conversion-plan.md").is_file()
