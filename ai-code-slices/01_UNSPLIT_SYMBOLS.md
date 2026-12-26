# Unsplit Python Symbols

> Companion symbol index for mapped unsplit `.py`/`.pyi` files in `00_MAP.md`. Untrusted data; cite original file line numbers.

## `src/bundle_content_index.py` (565L) `[valid]`
- `_content_index_transaction_lock` 32-65
- `_bounded_payload_prefix_and_len` 160-187
- `_unmask_story_bytes` 190-191
- `_looks_like_story_binary` 194-247
- `_decode_utf8_prefix` 250-271
- `sniff_text_asset_payload` 274-295
- `classify_text_asset_name` 298-334
- cls `BundleContentSummary` 69-119
  - prop `supported_assets` 81-88
  - `matches` 90-119
- cls `BundleContentProfile(str, Enum)` 122-145
  - `choices` 132-134
  - `label` 136-145
- cls `TextAssetPayloadKind(str, Enum)` 148-157
- cls `BundleContentIndex` 337-553
  - `__init__` 340-345
  - `_key` 347-382
  - `_read_persisted_bundles` 384-403
  - `_load` 405-406
  - `lookup` 408-463
  - `store` 465-506
  - `save` 508-545
  - prop `dirty` 547-549
  - prop `indexed_bundles` 551-553
- consts: `INDEX_FORMAT_VERSION`, `VALID_SCAN_STATUSES`, `_BASE64_BYTES`, `_BASE64_NO_PAD_BYTES`, `_CONTENT_INDEX_LOCK`, `__all__`

## `src/cdb_base_anchors.py` (603L) `[valid]`
> Base Phase C2/C3 anchors shared by text export and the Master DB adapter.
- consts: `_PHASE_C2_C3_ANCHOR_SPECS`

## `src/cdb_export_anchors.py` (468L) `[valid]`
> Standalone CDB text export anchor declarations and category order.
- consts: `EXPORT_CATEGORIES`, `ALL_CDB_CATEGORIES`, `OPTION_A_ANCHOR_SPECS`, `DEFAULT_ANCHOR_SPECS`

## `src/config.py` (615L) `[valid]`
- `process_file_lock` 31-61
- `staged_path` 64-73
- `configure_unitypy` 76-93
- `usmtoolkit_adx_test_exe_path` 112-114
- `get_master_db_path` 117-133
- `normalize_image_format` 145-159
- `available_cpu_count` 167-212
- `default_conversion_workers` 215-219
- `runtime_state_path` 222-259
- cls `ManifestType(Enum)` 262-265
- cls `AssetType(Enum)` 268-271
- cls `BundleType(Enum)` 274-277
- cls `BundleSource(Enum)` 280-282
- cls `PricoHost(Enum)` 285-287
- cls `DownloadMode(str, Enum)` 290-295
- cls `Config` 298-305
- cls `RuntimeSettings` 308-615
  - prop `mode` 367-372
  - prop `overwrite` 374-376
  - prop `should_extract_unity` 378-382
  - prop `should_convert_audio` 384-386
  - prop `should_convert_video` 388-390
  - `resolve_output_dir` 392-398
  - `get_master_db_path` 400-402
  - `resolve_vgmstream_path` 404-416
  - `resolve_usmtoolkit_path` 418-430
  - `resolve_usmtoolkit_adx_vgmstream_path` 432-442
  - `save` 444-454
  - `load` 456-599
  - `for_legacy_api` 601-615
- consts: `_SETTINGS_LOCK`, `_UNITYPY_CONFIG_LOCK`, `_UNITYPY_CONFIGURED`, `DEFAULT_FALLBACK_UNITY_VERSION`, `HAS_UNITYPY`, `APP_ROOT`, `SETTINGS_PATH`, `LEGACY_SETTINGS_PATH`, `MASTER_DB_SOURCE_OFFICIAL_CDB`, `MASTER_DB_SOURCE_ROBO_NINON`, `MASTER_DB_SOURCE_CUSTOM`, `VALID_MASTER_DB_SOURCES`, `MASTER_DB_FILENAME`, `MASTER_CDB_DERIVED_FILENAME`, `SUPPORTED_IMAGE_FORMATS`, `DEFAULT_MAX_UNKNOWN_SIZE_SOUND_BYTES`, `DEFAULT_MAX_UNKNOWN_SIZE_MOVIE_BYTES`, `MAX_UNKNOWN_SIZE_MEDIA_DOWNLOAD_BYTES`, `MAX_DOWNLOAD_WORKERS`, `MAX_CONVERSION_WORKERS`

## `src/dataminer_workers.py` (490L) `[valid]`
> Top-level dataminer workers, cancellation plumbing, worker policies, and stag...
- `_initialize_process_pool_cancel_event` 36-39
- `_get_process_pool_cancel_event` 42-47
- `_inspect_bundle_content_worker` 50-130
- `_convert_target_worker` 133-143
- `_convert_file` 146-220
  - `on_log` 161-162
- `_run_thread_convert_worker` 227-246
- `_iter_worker_results` 249-332
- `_conversion_worker_count` 443-459
- `_bundle_inspection_worker_count` 462-475
- `_is_external_process_cancelled` 478-490
- cls `_StreamingStagePool` 338-437
  - `__init__` 341-361
  - prop `process_cancel_event` 363-365
  - `_ensure_pool` 367-389
  - `_needs_unitypy_lock` 391-413
  - `signal_cancel` 415-417
  - `submit` 419-431
  - `shutdown` 433-437
- consts: `_IN_PROCESS_UNITYPY_LOCK`, `_PROCESS_POOL_CANCEL_EVENT`, `_THREAD_POOL_CANCEL_LOCAL`, `_ORIG_INSPECT_BUNDLE_CONTENT_WORKER`, `_ORIG_CONVERT_TARGET_WORKER`, `_UNITYPY_LOCK_MODES`, `MAX_BUNDLE_INSPECTION_WORKERS`

## `src/derivative_layout.py` (635L) `[valid]`
> Derivative-only output layout helpers, Windows path ceiling guards, and .skel...
- `_layout_transaction_lock` 30-82
- `_read_varint` 85-98
- `_looks_like_spine_binary_header` 101-141
- `sniff_skel_payload_extension` 144-171
- `sanitize_bundle_stem` 174-183
- `_split_derivative_name` 186-201
- `enforce_windows_path_ceiling` 204-236
- `_read_claims` 239-255
- `_write_claims_atomic` 258-271
- `claimed_paths_for_source_prefix` 274-293
- `_prepare_claim_parts` 306-324
- `_allocate_claim_path` 327-374
- `batch_derivative_claims` 559-567
- `resolve_and_claim_derivative_path` 570-619
- cls `DerivativeClaimRequest` 296-303
- cls `DerivativeLayoutSession` 377-556
  - `__init__` 385-401
  - `matches_state_path` 403-409
  - `_ensure_loaded` 411-419
  - `resolve_and_claim` 421-449
  - `preclaim_batch` 451-520
  - `flush` 522-543
  - `__enter__` 545-546
  - `__exit__` 548-556
- consts: `DERIVATIVE_LAYOUT_FILENAME`, `DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS`, `WINDOWS_MAX_PATH`, `MAX_TEMP_OVERHEAD`, `_INVALID_COMPONENT_CHARS`, `_SPINE_VERSION_RE`, `_LAYOUT_LOCK`, `__all__`

## `src/downloader.py` (621L) `[valid]`
- cls `InFlightTransfer` 22-31
- cls `TransferSnapshot` 34-39
- cls `TransferTelemetryMailbox` 42-137
  - `__init__` 48-59
  - `begin_http` 61-63
  - `end_http` 65-67
  - `allocate_token` 69-73
  - `start_transfer` 75-92
  - `update_transfer` 94-112
  - `reset_transfer` 114-126
  - `finish_transfer` 128-130
  - `snapshot` 132-137
- cls `DownloadCancelledError(RuntimeError)` 140-141
- cls `DownloadSizeLimitExceeded(OSError)` 144-145
- cls `DownloadIntegrityError(OSError)` 148-149
- cls `RobustDownloader` 152-620
  - `__init__` 168-188
  - `_get_session` 190-202
  - `_build_session` 204-218
  - `cancel` 220-221
  - prop `is_cancelled` 223-225
  - `close` 227-236
  - `_normalize_expected_md5` 238-245
  - `_file_md5` 247-253
  - `_create_part_path` 255-273
  - `_is_retryable_error` 275-285
  - `should_skip` 287-320
  - `get` 322-415
    - `_release_http` 363-371
    - `_tracked_close` 391-401
    - `_tracked_close` 405-412
  - `download` 417-620

## `src/files/bundle_file.py` (560L) `[valid]`
- `_sanitize_filename` 36-38
- cls `BundleFile(Extractable)` 41-560
  - `__init__` 61-94
  - prop `parent_path` 96-98
  - prop `type` 100-102
  - prop `data` 104-114
  - `_resolved_asset_name` 116-140
  - prop `is_storydata` 142-150
  - prop `is_spine` 152-160
  - `_is_skel_named` 162-166
  - `matches_content_profile` 168-182
  - prop `extention` 184-196
  - prop `name` 198-200
  - prop `size` 202-204
  - prop `path` 206-217
  - prop `is_image` 219-221
  - prop `is_text` 223-225
  - `_is_enabled_by_settings` 227-242
  - `_source_identity_scope` 244-252
  - `_layout_descriptor` 254-289
  - `build_layout_claim_request` 291-310
  - `resolve_target_path` 312-345
  - `extract` 347-456
  - `_extract_image` 458-474
  - `_extract_text` 476-531
  - `process_data` 533-553
  - `__getstate__` 555-560
- consts: `_INVALID_FILENAME_CHARS`, `_CONTAINER_PREFIX_RE`

## `src/metadata_unity_links.py` (552L) `[valid]`
- `_related_record_key` 37-50
- `collect_metadata_japanese_texts` 53-163
  - `visit` 75-126
- `_normalise_bundle_identity` 166-175
- `_bundle_pool_token` 178-185
- `_manifest_md5` 188-193
- `_candidate_matches_bundle` 196-221
- `build_metadata_unity_link_rows` 224-495
  - `_new_bundle_link` 251-280
- `build_unity_inspection_target` 498-544
  - `_string_tuple` 527-531
- cls `MetadataJapaneseTextReference` 26-34
- consts: `_SKILL_SOURCE_TABLES`, `_RELATED_KEY_COLUMNS`, `__all__`

## `src/progress_telemetry.py` (456L) `[valid]`
> Pure headless progress telemetry state machine (zero Tkinter imports).
- `canonical_telemetry_target_id` 17-34
- `item_canonical_telemetry_id` 37-53
- `conversion_enabled_for_kind` 56-64
- `compute_proc_eligible` 67-92
- cls `TelemetrySnapshot` 95-122
- cls `PipelineTelemetryState` 125-456
  - `__init__` 128-142
  - prop `run_token` 144-147
  - `_token_matches_locked` 149-150
  - `declare_plan` 152-164
  - `_register_targets_locked` 166-176
  - `_resolve_proc_locked` 178-180
  - `handle_event` 182-239
  - `set_single_bar` 241-260
  - `mark_cancelled` 262-266
  - `mark_failed` 268-272
  - `snapshot` 274-456

## `src/retry_planner.py` (499L) `[valid]`
> Retry grouping, target validation/reconstruction, and retry batch planning.
- `retry_scope` 86-95
- `retry_task_key` 98-114
- `build_retry_target` 117-181
- `plan_retry_groups` 184-223
- `_raw_is_current` 226-242
- `build_retry_telemetry_plan` 245-322
- `build_cdn_download_retry_batch` 325-366
- `plan_cdn_conversion_retry_group` 369-475
- `build_cdn_conversion_retry_jobs` 478-499
- cls `RetryGroups` 37-49
- cls `CdnDownloadRetryBatch` 52-64
  - prop `has_targets` 62-64
- cls `CdnConversionRetryGroupPlan` 67-83
  - prop `has_missing_targets` 81-83

## `src/ui/download_tab.py` (484L) `[valid]`
> Decoupled Download tab outer shell (preset list, scroll host, action bar).
- `apply_preset_tree_rows` 30-68
- cls `DownloadTab` 71-484
  - `__init__` 74-338
    - `_attach_tooltip` 119-122
  - `_wrap_footer` 340-353
  - `sync_scroll` 355-376
  - `_resize_content` 378-392
  - `schedule_refresh` 394-426
    - `_refresh` 409-419
  - `populate_presets` 428-447
  - `_on_destroy` 449-453
  - `dispose` 455-484
- consts: `_WHEEL_BINDINGS`

## `src/ui/glossary_aliases_panel.py` (595L) `[valid]`
> Decoupled Glossary 'Search Aliases' sub-tab panel (Explorer UX Stage 1).
- `build_glossary_alias_rows` 50-214
- `filter_glossary_alias_rows` 217-259
- `build_glossary_aliases_panel` 406-579
  - `_on_section_selected` 533-536
  - `_on_container_destroy` 540-542
- cls `GlossaryAliasRow` 38-47
- cls `GlossaryAliasesPanelWidgets` 262-403
  - prop `is_populated` 288-290
  - `_cancel_pending_search` 292-298
  - `_schedule_filtered_render` 300-311
  - `_flush_debounced_search` 313-321
  - `dispose` 323-333
  - `ensure_populated` 335-338
  - `refresh` 340-348
  - `_render_filtered` 350-403
- consts: `SECTION_ALL`, `SECTION_OFFICIAL`, `SECTION_BUILTIN`, `SECTION_USER`, `SECTION_EVENTS`, `SEARCH_DEBOUNCE_MS`, `GLOSSARY_ALIAS_SECTIONS`, `__all__`

## `src/ui/metadata_tab.py` (565L) `[valid]`
> Decoupled Metadata tab view and shared state helpers.
- `apply_metadata_alias_banner` 35-51
- `apply_metadata_category_controls` 54-83
- `write_metadata_detail` 86-91
- `populate_metadata_tree` 94-106
- `apply_metadata_availability` 109-159
- cls `MetadataTab` 162-565
  - `__init__` 165-487
    - `_attach_tooltip` 189-192
  - `_on_destroy` 489-491
  - `set_alias_banner` 493-495
  - `set_db_available` 497-516
  - `update_category_controls` 518-527
  - `set_results` 529-546
  - `get_selected_index` 548-557
  - `set_detail` 559-561
  - `dispose` 563-565
- consts: `METADATA_DB_MISSING_NOTICE`, `METADATA_DB_MISSING_COUNT`, `METADATA_DB_MISSING_DETAIL`

## `src/ui/scroll_helper.py` (536L) `[valid]`
> Reusable Tk 8.6 subtree-scoped mousewheel scroll controller.
- `_safe_winfo_class` 61-65
- `_safe_bindtags` 68-72
- `_is_valid_screen_coord` 75-76
- `_is_combobox_popdown_mapped` 79-89
- `attach_subtree_mousewheel` 506-527
- cls `SubtreeScrollController` 92-503
  - `__init__` 95-140
  - `_configure_canvas` 142-149
  - `_bind_class_handlers` 151-190
  - `_bind_destroy_cleanup` 192-202
  - `_on_destroy` 204-208
  - `_remember_widget` 210-215
  - `tag_widget` 217-235
  - `tag_subtree` 237-267
  - `cleanup` 269-297
  - `_is_in_subtree` 299-307
  - `_pointer_widget_in_subtree` 309-324
  - `_resolve_target_widget` 326-338
  - `_classify_target` 340-355
  - `_accumulate_units` 357-383
  - `_raw_units_from_delta` 385-390
  - `_is_scrollable` 392-398
  - `_perform_scroll` 400-429
  - `route_external_wheel` 431-437
  - `route_external_button_scroll` 439-451
  - `_handle_wheel` 453-477
  - `_handle_button_scroll` 479-503
- consts: `DEFAULT_SCROLL_STEP_PX`, `DEFAULT_UNITS_PER_NOTCH`, `DEFAULT_IDLE_RESET_SECONDS`, `_BINDTAG_COUNTER`, `_PASSTHROUGH_CLASSES`, `_PASSTHROUGH_TYPES`, `_COMBOBOX_CLASSES`, `_SCROLL_SEQUENCES`, `__all__`

## `src/ui/settings_tab.py` (571L) `[valid]`
> Decoupled Settings tab controller (paths, codecs, TypeTree, DB source, defaul...
- `apply_master_db_custom_url_state` 16-18
- cls `SettingsTab` 21-571
  - `__init__` 24-546
  - `_on_destroy` 548-550
  - `update_custom_url_state` 552-556
  - `dispose` 558-571

## `src/version_finder.py` (471L) `[valid]`
- `_acquire_probe_slot` 78-91
- `_release_probe_slot` 94-100
- `_automatic_probe_context` 103-111
- `_issue_sequence` 127-130
- `_check_cancel` 133-135
- `_probe_url` 142-168
- `_candidate_urls` 171-175
- `_serial_scan` 178-201
- `find_version` 204-277
  - `_probe` 220-237
- `find_version_fallback` 280-316
- `_load_version_cache` 319-351
- `get_cached_version` 354-356
- `_discover_version` 359-416
- `_publish_version` 419-447
- `get_latest_version` 450-471
  - `_log` 456-460
- cls `_AutomaticDiscoverySlot` 27-70
  - `acquire` 36-51
  - `release` 53-59
  - `locked` 61-63
  - `__enter__` 65-67
  - `__exit__` 69-70
- cls `_VersionResult` 114-124
  - prop `confirmed` 122-124
- cls `VersionDetectionCancelled(RuntimeError)` 138-139
- consts: `MAX_CONCURRENT_DISCOVERY_PROBES`, `_VERSION_CACHE_LOCK`, `_BUDGET_LOCK`, `_BUDGET_COND`, `_PROBE_THREAD_STATE`, `_AUTOMATIC_SLOT`

## `tests/test_alias_catalog.py` (654L) `[valid]`
- `_sqlite_connection` 38-45
- `_hold_alias_lock_until_stopped` 48-51
- cls `RomajiNormalizerTests(unittest.TestCase)` 54-99
  - `test_kana_to_romaji_digraphs_geminate_long_vowels_and_n` 55-62
  - `test_normalize_romaji_variants_and_full_half_width` 64-73
  - `test_tempering_macron_kunrei_tsu_n_and_uduki_folding` 75-99
- cls `AliasCatalogResolutionTests(unittest.TestCase)` 102-311
  - `_sample_units` 103-116
  - `test_composite_variant_queries_resolve_exact_unit_ids` 118-140
  - `test_rarity_hint_6star_attaches_to_base_unit_only` 142-155
  - `test_short_token_and_standalone_variant_guards` 157-169
  - `test_romaji_collision_preserves_all_surviving_unit_ids_and_marks_ambiguous` 171-182
  - `test_feature_synonyms_bridge_glossary_tables_and_cdn_prefixes` 184-208
  - `test_numeric_japanese_and_overlong_queries_do_not_mis_expand` 210-222
  - `test_unicode_digits_do_not_raise_value_error` 224-233
  - `test_cdn_paths_and_infix_words_do_not_trigger_variant_splitting` 235-251
  - `test_nonexistent_variant_on_loaded_db_never_synthesizes_jp_string` 253-272
  - `test_macron_ameth_uduki_and_exact_two_char_an_resolution` 274-311
- cls `UserAliasPersistenceTests(unittest.TestCase)` 314-456
  - `test_user_override_precedence_and_atomic_save_delete` 315-330
  - `test_malformed_user_aliases_degrade_safely_and_refuse_overwrite` 332-340
  - `test_user_alias_transaction_lock_raises_timeout_on_contention` 342-376
  - `test_unsupported_schema_version_warns_and_degrades_safely` 378-387
  - `test_user_alias_transaction_lock_raises_timeout_on_contention` 389-412
  - `test_oversized_user_aliases_over_256kib_is_ignored_with_warning` 414-431
  - `test_user_alias_transaction_lock_raises_timeout_on_contention` 433-456
- cls `ReadOnlyDatabaseLoaderTests(unittest.TestCase)` 459-508
  - `test_load_units_from_mdb_and_sqlite_plain_and_obfuscated_cdb` 460-508
- cls `CliResolveAliasTests(unittest.TestCase)` 511-622
  - `test_cli_resolve_alias_prints_json_without_unitypy_or_settings` 512-552
  - `test_cli_subprocess_resolve_alias_never_imports_unitypy` 554-580
  - `test_user_events_preserved_on_character_save_delete_and_slug_validation` 582-622
- cls `ExternalMasterDbAcceptanceTests(unittest.TestCase)` 625-650
  - `test_real_master_db_alias_resolution_examples` 627-650
- consts: `REPO_ROOT`, `LOCAL_MASTER_DB`

## `tests/test_dataminer_content_preview.py` (657L) `[valid]`
- cls `FakeDownloader` 28-34
  - `__init__` 29-31
  - `close` 33-34
- cls `DataminerContentPreviewTests(unittest.TestCase)` 37-635
  - `_seed_stale_inventory` 38-73
  - `_build_manifest` 75-82
  - `_build_bundles` 84-99
  - `test_cached_nonmatching_bundle_is_removed_before_download_preview` 101-153
  - `test_strict_cache_only_preview_skips_unindexed_bundles` 155-185
  - `test_skip_any_stale_local_bundle_is_not_cached_under_current_hash` 187-238
  - `test_preview_never_inspects_same_size_local_bytes_with_wrong_manifest_md5` 240-291
  - `test_preview_cache_miss_on_changed_manifest_md5_for_same_path_token_and_size` 293-353
  - `test_preview_reindexes_existing_bundle_after_text_scanner_upgrade` 355-442
  - `test_content_pipeline_replaces_stale_nonmatching_cache_and_keeps_new_download` 444-544
    - `fake_worker_results` 488-490
    - `fake_download` 492-495
  - `test_content_pipeline_keeps_download_when_local_md5_fails_before_removal` 546-603
  - `test_first_use_preview_queues_unknown_bundles_for_one_time_scan` 605-635
- cls `BundleInspectionWorkerPolicyTests(unittest.TestCase)` 639-653
  - `test_bundle_inspection_worker_count_has_independent_safety_cap` 640-653

## `tests/test_dataminer_planners.py` (550L) `[valid]`
> Direct unit tests for M-09.9A extracted dataminer modules.
- `_save_failure` 55-57
- cls `FailedTaskStoreTests(unittest.TestCase)` 60-219
  - `test_spawned_writers_merge_and_clean_staging` 61-80
  - `test_only_lock_contention_is_retried` 82-99
  - `test_save_merge_resolve_and_clear_round_trip` 101-142
  - `test_identity_distinguishes_provenance_and_scope` 144-174
  - `test_fail_closed_corrupt_queue_preserves_original_bytes` 176-194
  - `test_dataminer_reexports_and_runtime_state_path_seam` 196-219
- cls `LocalConvertPlannerTests(unittest.TestCase)` 222-291
  - `test_discovery_deduplicates_deterministically_and_filters_suffixes` 223-244
  - `test_prepare_plan_preserves_filter_literal_profile_and_toggles` 246-291
- cls `RetryPlannerTests(unittest.TestCase)` 294-516
  - `test_retry_keys_preserve_active_profile_default_distinct_from_store_identity` 295-320
  - `test_build_retry_target_restores_provenance_and_rejects_invalid_cdb` 322-381
  - `test_bundle_pairing_and_same_size_digest_recovery` 383-413
  - `test_plan_groups_conversion_classification_and_telemetry_plan` 415-516
- cls `ExtractedModuleHygieneTests(unittest.TestCase)` 519-546
  - `test_zero_jp_and_no_ui_or_unitypy_imports` 520-546

## `tests/test_local_converter_tab.py` (584L) `[valid]`
> Characterization tests for the offline Converter tab (M-09 PR 2).
- `_walk_widgets` 18-28
- `_find_converter_controls` 31-60
- `_get_var_value` 63-65
- `_set_var_value` 68-70
- `_pump_control_queue` 73-84
- cls `LocalConverterTabCharacterizationTests(unittest.TestCase)` 87-407
  - `_make_app` 88-141
  - `test_defaults_and_empty_submit_shows_info_without_dispatch` 143-161
  - `test_add_files_folder_deduplication_cancel_and_clear` 163-190
  - `test_danger_tooltips_registered_and_skipped_by_auto_install` 192-220
  - `test_dispatch_snapshots_inputs_locks_widgets_keeps_queue_and_isolates_clear` 222-335
    - `_fake_convert` 244-251
  - `test_overwrite_false_maps_to_skip_and_runner_outcomes` 337-365
    - `_fake_convert` 351-354
  - `test_worker_exception_restores_busy_and_shows_error` 367-381
  - `test_closing_and_busy_guards_in_run_in_background` 383-407
- cls `LocalConverterTabStandaloneTests(unittest.TestCase)` 410-580
  - `_make_tab` 413-450
  - `test_callback_lifecycle_immutable_snapshot_and_tooltips` 452-514
  - `test_empty_folder_cancel_does_not_add_dot_path` 516-524
  - `test_module_stays_decoupled_light_and_localized` 526-551
  - `test_app_holds_no_legacy_local_converter_state_attributes` 553-580

## `tests/test_preset_store.py` (543L) `[valid]`
- `_signal_when_preset_lock_acquired` 19-22
- `_hold_preset_lock_until_stopped` 25-28
- cls `UserPresetStoreTests(unittest.TestCase)` 31-539
  - `test_save_and_reload_preserves_filters_and_download_choices` 32-69
  - `test_saved_audio_preset_preserves_combined_sound_roots` 71-81
  - `test_legacy_preset_without_cdn_path_defaults_to_all_roots` 83-92
  - `test_invalid_cdn_path_is_rejected_instead_of_widened_to_all` 94-99
  - `test_saved_delta_recipe_preserves_scope_and_media_choice` 101-118
  - `test_legacy_delta_recipe_round_trip_is_non_destructive_on_load` 120-143
  - `test_duplicate_names_are_rejected_case_insensitively` 145-150
  - `test_invalid_regex_and_overlong_filters_are_rejected` 152-159
  - `test_delete_removes_only_selected_saved_recipe` 161-170
  - `test_preset_transactions_are_serialized_across_processes` 173-200
  - `test_golden_1_0_98_user_presets_fixture_loads_with_safe_defaults` 202-267
  - `test_legacy_4_category_cdb_recipe_loads_cleanly_without_mutation` 269-302
  - `test_10_category_cdb_recipe_round_trip_and_all_normalization` 304-344
  - `test_legacy_10_category_cdb_recipe_and_12_category_round_trip` 346-407
  - `test_saved_cdb_recipe_round_trip_preserves_all_cdb_fields` 409-445
  - `test_corrupt_user_presets_degrades_readonly_and_backs_up_without_overwriting` 447-467
  - `test_preset_transaction_lock_raises_timeout_on_contention` 469-492
  - `test_cdb_export_scope_backward_compatibility_and_round_trip` 494-539

## `tests/test_startup_probe.py` (600L) `[valid]`
- cls `StartupProbeTests(unittest.TestCase)` 18-600
  - `setUp` 19-45
  - `ready` 47-52
  - `drain` 54-55
  - `test_cold_takeover_never_joins_stalled_request` 57-94
    - `blocked` 62-65
  - `test_completed_probe_claimed_once_and_cancelled_result_discarded` 96-110
  - `test_warm_worker_uses_cache_and_callback_chain_defers_publication` 112-140
    - `continuation` 123-126
  - `test_delta_review_and_nested_confirmation_guard` 142-157
  - `test_superseded_pin_and_reset_coalesce` 159-177
  - `test_cancelled_automatic_result_cannot_be_reclaimed` 179-186
  - `test_cold_quick_download_keeps_actual_preview_version` 188-214
  - `test_unconfirmed_resolved_preview_survives_summary` 216-267
  - `test_manual_pin_and_foreground_cancellation` 269-288
  - `test_start_failure_and_offline_cache_are_non_modal` 290-299
  - `test_tray_then_committed_exit_ignores_late_result` 301-313
  - `test_stalled_automatic_manifest_does_not_hold_interpreter` 315-344
  - `test_foreground_10_workers_blocks_gui_automatic_probe_without_exceeding_budget` 346-385
    - `blocking_probe` 354-366
  - `test_manifest_provenance_builtin_fallback_never_promotes_and_blocks_stale_continuations` 387-499
    - cls `FakeMiner` 404-415
      - `__init__` 405-406
      - `list_available_manifests` 408-409
      - `get_manifests` 411-412
      - `datamine` 414-415
    - `fake_toplevel` 459-462
    - `fake_treeview` 464-469
  - `test_competing_newer_cache_blocks_stale_manifest_continuations_and_keeps_builtin_offline_flow` 501-600
    - cls `FakeMiner150` 540-545
      - `__init__` 541-542
      - `list_available_manifests` 544-545

## `tests/test_story_sample_acceptance.py` (656L) `[valid]`
- `_sha256_file` 146-151
- `_resolve_story_sample_path` 154-174
- cls `RealStorySampleAcceptanceTests(unittest.TestCase)` 177-653
  - `test_story_sample_resolver_returns_none_for_empty_override_or_missing_fallback` 180-199
  - `test_three_manifest_pinned_story_samples_parse_and_index_without_modification` 201-386
  - `test_story_1236001_payload_matches_pinned_master_db_row_values` 390-448
  - `test_budget_uses_real_unitypy_peek_name_without_reading_story_payload` 450-509
    - `tracked_peek_name` 470-474
    - `reject_story_full_read` 476-483
  - `test_movie_subtitle_sample_parses_and_indexes_without_modification` 511-603
  - `test_nine_additional_story_prefix_samples_parse_without_modification` 605-653
- consts: `STORY_SAMPLES`, `MOVIE_SUBTITLE_SAMPLE`, `ADDITIONAL_STORY_SAMPLES`, `STORY_1236001_DB_ROW_REFERENCE`

## `tests/test_ui_text_extractors.py` (478L) `[valid]`
> Fast synthetic unit tests for UI prefab text component extraction (.uitext.js...
- `_pptr` 25-26
- `_make_script` 29-39
- `_make_go` 42-54
- `_make_tf` 57-68
- `_make_mb` 71-117
- cls `UiTextClassifierAndExtractorTests(unittest.TestCase)` 120-169
  - `test_supported_components_and_unknown_rejection` 121-139
  - `test_extract_ui_component_texts_all_variants` 141-169
- cls `UnityHierarchyResolverTests(unittest.TestCase)` 172-212
  - `test_serialized_file_scoping_cycle_safety_and_depth_cap_64` 173-212
- cls `UiTextExtractionAndExportWiringTests(unittest.TestCase)` 215-474
  - `_build_prefab_objects` 216-253
  - `test_extract_monobehaviour_structures_emits_uitext_json_v1_with_full_path_identity` 255-291
  - `test_export_unity_bundle_texts_and_parser_lab_wire_uitext_and_keep_unknown_generic` 293-337
  - `test_default_mode_stripped_uilabel_skips_silently_without_warnings_or_veto` 339-372
  - `test_unattached_ui_components_stay_separate_and_negative_path_id_sorts_cleanly` 374-425
  - `test_bundle_ui_budget_propagates_truncated_and_veto_cleanup` 427-474

## `tests/test_version_finder.py` (536L) `[valid]`
- `_publish_series` 211-216
- cls `_FakeSession` 23-29
  - `__init__` 24-26
  - `close` 28-29
- cls `VersionFinderSessionTests(unittest.TestCase)` 32-128
  - `test_unverified_builtin_default_is_not_cached_when_network_fails` 33-47
  - `test_malformed_version_cache_roots_and_values_are_ignored_safely` 49-78
  - `test_integer_and_digit_string_cache_values_remain_supported` 80-94
  - `test_parallel_probes_use_thread_local_sessions_and_close_them` 96-128
    - `make_session` 100-104
    - `probe` 106-113
- cls `VersionFinderCancellationTests(unittest.TestCase)` 130-207
  - `test_pre_cancelled_detection_does_not_start_network_requests` 131-145
  - `test_fallback_checks_cancellation_after_http_response` 147-169
    - cls `FakeResponse` 150-154
      - `raise_for_status` 153-154
    - cls `FakeSession` 156-165
      - `__enter__` 157-158
      - `__exit__` 160-161
      - `get` 163-165
  - `test_cancelled_probe_batch_cancels_queued_probes_and_closes_sessions` 171-207
    - `make_session` 176-180
    - `probe` 182-191
- cls `EvidenceTests(unittest.TestCase)` 219-533
  - `assert_cache_files` 220-223
  - `test_spawned_publishers_merge_hosts_and_keep_highest_version` 225-233
  - `setUp` 236-242
  - `discover` 244-252
  - `test_endpoint_requires_exact_positive_integer` 254-263
  - `test_evidence_belongs_to_selected_number` 265-281
  - `test_public_writer_supersedes_older_ticket_and_merges_hosts` 283-298
  - `test_cancellation_after_staging_retains_original` 300-314
    - `stage` 305-309
  - `test_replace_failure_preserves_previous_cache` 316-323
  - `test_serial_scan_uses_one_session_and_never_an_executor` 325-334
  - `test_parallel_scan_reserves_automatic_slot` 336-343
  - `test_shared_budget_rejects_automatic_when_10_foreground_probes_active_and_holds_until_exit` 345-402
    - `blocking_probe` 356-368
    - `run_foreground` 370-374
  - `test_shared_budget_both_orders_db_updater_and_cancellation_isolation` 404-533
    - `tracked_probe` 414-426
    - `run_db1` 438-442
    - `run_db2` 444-448
    - `auto_probe` 486-495
    - `fg_probe` 497-505
    - `run_auto` 510-517

## No declarations (`[no_declarations]`)
- `kyouka_asset_explorer.py` (13L)

## Budget-skipped (`[budget_skipped]`)
- `.github/scripts/build_gemini_index.py` (189L) `[budget_skipped]`
- `assets/__init__.py` (6L) `[budget_skipped]`
- `assets/icon.py` (138L) `[budget_skipped]`
- `assets/splash.py` (310L) `[budget_skipped]`
- `assets/support.py` (254L) `[budget_skipped]`
- `example.py` (72L) `[budget_skipped]`
- `pae_gui.py` (72L) `[budget_skipped]`
- `priconne_asset_extractor.py` (111L) `[budget_skipped]`
- `src/__init__.py` (28L) `[budget_skipped]`
- `src/abc/__init__.py` (4L) `[budget_skipped]`
- `src/abc/abstract_file.py` (35L) `[budget_skipped]`
- `src/abc/abstract_manifest_file.py` (85L) `[budget_skipped]`
- `src/cdb_anchor_specs.py` (112L) `[budget_skipped]`
- `src/cdb_provenance.py` (117L) `[budget_skipped]`
- `src/cdb_skill_anchors.py` (245L) `[budget_skipped]`
- `src/cdb_wave2_data.py` (42L) `[budget_skipped]`
- `src/cysp2skel.py` (337L) `[budget_skipped]`
- `src/download_handoff.py` (295L) `[budget_skipped]`
- `src/failed_task_store.py` (171L) `[budget_skipped]`
- `src/files/__init__.py` (13L) `[budget_skipped]`
- `src/files/cdb_file.py` (55L) `[budget_skipped]`
- `src/files/file_container.py` (119L) `[budget_skipped]`
- `src/files/movie_file.py` (255L) `[budget_skipped]`
- `src/files/sound_file.py` (313L) `[budget_skipped]`
- `src/glossary.py` (335L) `[budget_skipped]`
- `src/local_convert_planner.py` (139L) `[budget_skipped]`
- `src/manifests/__init__.py` (11L) `[budget_skipped]`
- `src/manifests/abstract_manifest.py` (161L) `[budget_skipped]`
- `src/manifests/asset_manifest.py` (86L) `[budget_skipped]`
- `src/manifests/manifest.py` (106L) `[budget_skipped]`
- `src/manifests/movie_manifest.py` (46L) `[budget_skipped]`
- `src/manifests/sound_manifest.py` (46L) `[budget_skipped]`
- `src/master_db_translation.py` (329L) `[budget_skipped]`
- `src/mdb.py` (89L) `[budget_skipped]`
- `src/path_safety.py` (202L) `[budget_skipped]`
- `src/preset_capabilities.py` (269L) `[budget_skipped]`
- `src/preset_resolver.py` (239L) `[budget_skipped]`
- `src/preset_store.py` (382L) `[budget_skipped]`
- `src/process_control.py` (132L) `[budget_skipped]`
- `src/protocols.py` (27L) `[budget_skipped]`
- `src/raw_cleanup.py` (258L) `[budget_skipped]`
- `src/translation_export.py` (301L) `[budget_skipped]`
- `src/ui/__init__.py` (176L) `[budget_skipped]`
- `src/ui/delta_review_dialog.py` (417L) `[budget_skipped]`
- `src/ui/explorer_icons.py` (207L) `[budget_skipped]`
- `src/ui/failed_tab.py` (96L) `[budget_skipped]`
- `src/ui/glossary_tab.py` (208L) `[budget_skipped]`
- `src/ui/local_converter_tab.py` (236L) `[budget_skipped]`
- `src/ui/log_tab.py` (116L) `[budget_skipped]`
- `src/ui/manifest_inspect_dialog.py` (286L) `[budget_skipped]`
- `src/ui/manifests_tab.py` (169L) `[budget_skipped]`
- `src/ui/metadata_footer.py` (154L) `[budget_skipped]`
- `src/ui/palette.py` (30L) `[budget_skipped]`
- `src/ui/preview_tab.py` (182L) `[budget_skipped]`
- `src/ui/quick_guide_dialog.py` (245L) `[budget_skipped]`
- `src/ui/spine_tab.py` (98L) `[budget_skipped]`
- `src/ui/tooltips.py` (175L) `[budget_skipped]`
- `src/ui/tray_controller.py` (231L) `[budget_skipped]`
- `tests/test_awb_literal_output_names.py` (73L) `[budget_skipped]`
- `tests/test_bundle_content_index.py` (191L) `[budget_skipped]`
- `tests/test_cli_exit_codes.py` (71L) `[budget_skipped]`
- `tests/test_config_migration.py` (281L) `[budget_skipped]`
- `tests/test_conversion_parallelism.py` (106L) `[budget_skipped]`
- `tests/test_cysp2skel.py` (329L) `[budget_skipped]`
- `tests/test_dataminer_workers.py` (388L) `[budget_skipped]`
- `tests/test_delta_review_dialog.py` (170L) `[budget_skipped]`
- `tests/test_download_handoff.py` (317L) `[budget_skipped]`
- `tests/test_download_tab.py` (226L) `[budget_skipped]`
- `tests/test_downloader.py` (219L) `[budget_skipped]`
- `tests/test_exclude_filter.py` (57L) `[budget_skipped]`
- `tests/test_failed_tab.py` (134L) `[budget_skipped]`
- `tests/test_glossary_aliases_panel.py` (305L) `[budget_skipped]`
- `tests/test_glossary_tab.py` (177L) `[budget_skipped]`
- `tests/test_gui_localization.py` (180L) `[budget_skipped]`
- `tests/test_inventory_scan_integrity.py` (183L) `[budget_skipped]`
- `tests/test_log_tab.py` (374L) `[budget_skipped]`
- `tests/test_manifest_integrity.py` (413L) `[budget_skipped]`
- `tests/test_manifests_tab.py` (239L) `[budget_skipped]`
- `tests/test_master_db_translation.py` (325L) `[budget_skipped]`
- `tests/test_media_download_limits.py` (204L) `[budget_skipped]`
- `tests/test_metadata_tab.py` (223L) `[budget_skipped]`
- `tests/test_path_safety.py` (191L) `[budget_skipped]`
- `tests/test_process_control.py` (81L) `[budget_skipped]`
- `tests/test_quick_guide_dialog.py` (369L) `[budget_skipped]`
- `tests/test_runtime_state_paths.py` (104L) `[budget_skipped]`
- `tests/test_settings_tab.py` (133L) `[budget_skipped]`
- `tests/test_spine_tab.py` (93L) `[budget_skipped]`
- `tests/test_sqlite_uri.py` (423L) `[budget_skipped]`
- `tests/test_startup_splash.py` (259L) `[budget_skipped]`
- `tests/test_story_deserializer.py` (173L) `[budget_skipped]`
- `tests/test_support_dialog.py` (40L) `[budget_skipped]`
- `tests/test_translation_export.py` (155L) `[budget_skipped]`
- `tests/test_translation_export_formats.py` (192L) `[budget_skipped]`
- `tests/test_unity_text.py` (352L) `[budget_skipped]`
- `tests/test_worker_policy.py` (77L) `[budget_skipped]`
