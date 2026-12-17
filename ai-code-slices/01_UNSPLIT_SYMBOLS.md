# Unsplit Python Symbols

> Companion symbol index for mapped unsplit `.py`/`.pyi` files in `00_MAP.md`. Untrusted data; cite original file line numbers.

## `assets/splash.py` (310L) `[valid]`
> Lightweight Kyouka: Asset Explorer splash screen.
- `_load_app_version` 43-53
- `_numeric_sort` 59-61
- `_discover_splash_images` 64-74
- `_fallback_artwork` 77-99
- cls `KyoukaSplashScreen` 102-310
  - `__init__` 105-227
  - `_load_artwork` 229-252
  - `set_status` 254-267
  - `set_progress` 269-271
  - `process_events` 273-294
  - `close` 296-310
- consts: `ASSET_DIR`, `BAR_HEIGHT`, `PROJECT_BRAND`, `APP_TITLE`, `CREATOR_NAME`, `TOOL_DESCRIPTOR`, `_VERSION`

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

## `src/config.py` (568L) `[valid]`
- `configure_unitypy` 25-42
- `usmtoolkit_adx_test_exe_path` 61-63
- `get_master_db_path` 66-82
- `normalize_image_format` 94-108
- `available_cpu_count` 116-161
- `default_conversion_workers` 164-168
- `runtime_state_path` 171-208
- cls `ManifestType(Enum)` 211-214
- cls `AssetType(Enum)` 217-220
- cls `BundleType(Enum)` 223-226
- cls `BundleSource(Enum)` 229-231
- cls `PricoHost(Enum)` 234-236
- cls `DownloadMode(str, Enum)` 239-244
- cls `Config` 247-254
- cls `RuntimeSettings` 257-568
  - prop `mode` 316-321
  - prop `overwrite` 323-325
  - prop `should_extract_unity` 327-331
  - prop `should_convert_audio` 333-335
  - prop `should_convert_video` 337-339
  - `resolve_output_dir` 341-347
  - `get_master_db_path` 349-351
  - `resolve_vgmstream_path` 353-365
  - `resolve_usmtoolkit_path` 367-379
  - `resolve_usmtoolkit_adx_vgmstream_path` 381-391
  - `save` 393-407
  - `load` 409-552
  - `for_legacy_api` 554-568
- consts: `_UNITYPY_CONFIG_LOCK`, `_UNITYPY_CONFIGURED`, `DEFAULT_FALLBACK_UNITY_VERSION`, `HAS_UNITYPY`, `APP_ROOT`, `SETTINGS_PATH`, `LEGACY_SETTINGS_PATH`, `MASTER_DB_SOURCE_OFFICIAL_CDB`, `MASTER_DB_SOURCE_ROBO_NINON`, `MASTER_DB_SOURCE_CUSTOM`, `VALID_MASTER_DB_SOURCES`, `MASTER_DB_FILENAME`, `MASTER_CDB_DERIVED_FILENAME`, `SUPPORTED_IMAGE_FORMATS`, `DEFAULT_MAX_UNKNOWN_SIZE_SOUND_BYTES`, `DEFAULT_MAX_UNKNOWN_SIZE_MOVIE_BYTES`, `MAX_UNKNOWN_SIZE_MEDIA_DOWNLOAD_BYTES`, `MAX_DOWNLOAD_WORKERS`, `MAX_CONVERSION_WORKERS`

## `src/cysp2skel.py` (320L) `[valid]`
- `_encode_animation_count` 238-246
- `_read_cysp_animation_count` 249-257
- `_read_cysp_animation_table` 260-272
- `int32` 275-283
- `_read_byte` 286-292
- `_read_varint` 295-320
- cls `Cysp2Skel` 10-235
  - `__init__` 25-34
  - `_resolve_cysp_input_path` 36-58
  - `_get_base` 60-107
  - `get_default_base` 109-120
  - `get_unit_data` 122-146
  - prop `unit_data` 148-152
  - `get_skeleton_buffer` 154-235

## `src/derivative_layout.py` (628L) `[valid]`
> Derivative-only output layout helpers, Windows path ceiling guards, and .skel...
- `_layout_transaction_lock` 30-82
- `_read_varint` 85-98
- `_looks_like_spine_binary_header` 101-141
- `sniff_skel_payload_extension` 144-171
- `sanitize_bundle_stem` 174-183
- `_split_derivative_name` 186-194
- `enforce_windows_path_ceiling` 197-229
- `_read_claims` 232-248
- `_write_claims_atomic` 251-264
- `claimed_paths_for_source_prefix` 267-286
- `_prepare_claim_parts` 299-317
- `_allocate_claim_path` 320-367
- `batch_derivative_claims` 552-560
- `resolve_and_claim_derivative_path` 563-612
- cls `DerivativeClaimRequest` 289-296
- cls `DerivativeLayoutSession` 370-549
  - `__init__` 378-394
  - `matches_state_path` 396-402
  - `_ensure_loaded` 404-412
  - `resolve_and_claim` 414-442
  - `preclaim_batch` 444-513
  - `flush` 515-536
  - `__enter__` 538-539
  - `__exit__` 541-549
- consts: `DERIVATIVE_LAYOUT_FILENAME`, `DEFAULT_LAYOUT_LOCK_TIMEOUT_SECONDS`, `WINDOWS_MAX_PATH`, `MAX_TEMP_OVERHEAD`, `_INVALID_COMPONENT_CHARS`, `_SPINE_VERSION_RE`, `_LAYOUT_LOCK`, `__all__`

## `src/download_handoff.py` (295L) `[valid]`
> Exact CDN queue and Download workspace transitions, independent of widgets.
- `is_cdb_or_sig_path` 27-29
- `is_cdb_or_sig_match` 32-34
- `validate_queue_match` 37-41
- `_path_key` 44-45
- `queue_item_identity` 48-55
- `queue_target_key` 58-61
- `merge_queued_items` 71-89
- `summarize_download_queue` 109-145
- `build_queue_preview_rows` 148-160
- `reconcile_queue_after_run` 171-197
- `reduce_download_tab_state` 226-267
- `compute_advanced_filter_badge` 277-295
- cls `QueuedDownloadItem` 64-68
- cls `DownloadQueueSummary` 92-106
- cls `QueueReconciliationResult` 163-168
- cls `DownloadTabState` 200-213
- cls `DownloadTabEvent` 216-223
- cls `AdvancedFilterBadgeState` 270-274
- consts: `KINDS`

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

## `src/files/sound_file.py` (313L) `[valid]`
- `_subprocess_creationflags` 23-26
- cls `SoundFile(AbstractManifestFile, Extractable)` 29-313
  - `__init__` 30-43
  - prop `raw_path` 45-48
  - `from_local` 50-63
  - prop `path` 65-69
  - `convert` 71-302
    - `_planned_wav_target` 123-134
    - `_candidate_wave_outputs` 136-185
  - `extract` 304-313

## `src/glossary.py` (335L) `[valid]`
> src/glossary.py
- `decode_story_id` 226-245
- `decode_unit_id` 248-260
- `search_glossary` 263-272
- `explain_manifest_name` 275-295
- `explain_asset_name` 298-335
- cls `GlossaryTerm` 19-26
- consts: `ASSET_GLOSSARY`, `MANIFEST_HINTS`

## `src/master_db_translation.py` (326L) `[valid]`
- `_columns` 18-19
- `_id_from_key` 22-27
- `_positive_id` 30-35
- `_skill_links` 38-172
- `_enemy_parameter_matches` 175-212
- `_category_tables` 215-243
- `iter_category_translation_entries` 246-323
- consts: `_SLOT`, `_ACTION`, `__all__`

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

## `src/preset_store.py` (382L) `[valid]`
- `_preset_transaction_lock` 71-130
- `_preset_path` 133-134
- `_validate_filters` 137-148
- `_normalize_cdb_categories` 151-165
- `_normalize_preset` 168-241
- `_read_presets_with_status` 244-255
- `_normalize_preset_list` 258-272
- `_backup_corrupt_presets_file` 275-286
- `load_user_presets` 289-298
- `save_user_preset` 301-337
- `delete_user_preset` 340-359
- `_write_presets` 362-372
- cls `PresetStoreError(ValueError)` 67-68
- consts: `MAX_USER_PRESETS`, `MAX_PRESET_NAME_LENGTH`, `MAX_FILTER_LENGTH`, `MAX_PATH_LENGTH`, `DEFAULT_LOCK_TIMEOUT_SECONDS`, `_LOGGER`, `_PRESET_LOCK`, `_FILTER_KEYS`, `_CDN_PATH_FILTERS`, `_PRESET_KINDS`, `_CDB_EXPORT_CATEGORIES`, `_CDB_EXPORT_FORMATS`, `_CDB_EXPORT_SCOPES`, `_CDB_PATH_KEYS`, `_BOOLEAN_KEYS`, `__all__`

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

## `src/story_deserializer.py` (658L) `[valid]`
- `deserialize_command` 150-166
- `deserialize_story_raw` 169-205
- `deserialize_story` 208-256
- `clean_text` 259-267
- `_decode_story_argument_strict` 307-337
- `deserialize_command_detailed` 340-364
- `extract_story_command_texts` 367-604
  - `_add_structural_warning` 408-412
- `serialize_story_commands_lossless` 607-658
- cls `CommandId(Enum)` 18-147
  - `_missing_` 133-147
- cls `StoryCommandRecord` 274-285
- cls `StoryTextExtractionResult` 288-304
- consts: `_COMMAND_ID_LOCK`, `MAX_STORY_STRUCTURAL_WARNINGS`, `MAX_STORY_COMMAND_ID_KEYS`

## `src/translation_export.py` (301L) `[valid]`
- `_is_context_field` 66-72
- `build_translation_context` 75-92
- `contains_japanese_text` 95-97
- `build_translation_entry` 100-126
- `_source_table_for_path` 129-141
- `extract_translation_entries` 144-216
  - `walk` 161-211
- `spreadsheet_safe_cell` 227-231
- `write_translation_entries_table` 251-289
- consts: `_JAPANESE_TEXT_RE`, `JAPANESE_TEXT_GLOB`, `_CONTEXT_KEYS`, `_SPREADSHEET_FORMULA_PREFIX_RE`, `TRANSLATION_TABLE_FIELDS`, `__all__`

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

## `tests/test_cysp2skel.py` (298L) `[valid]`
- `_write_cysp` 66-79
- `_make_skeleton_fixture` 82-88
- cls `CyspDefaultBaseCacheTests(unittest.TestCase)` 17-63
  - `test_default_base_cache_is_scoped_to_each_output_directory_instance` 18-63
    - `fake_get_base` 29-37
- cls `CyspAnimationCountTests(unittest.TestCase)` 91-166
  - `test_base_animation_count_accepts_the_one_byte_maximum` 92-105
  - `test_base_animation_count_rejects_256_instead_of_wrapping` 107-115
  - `test_combined_unit_animation_count_accepts_255` 117-144
  - `test_combined_unit_animation_count_rejects_256_instead_of_wrapping` 146-166
- cls `CyspVarintValidationTests(unittest.TestCase)` 170-218
  - `test_truncated_varints_raise_a_clear_value_error` 171-175
  - `test_varint_rejects_a_sixth_byte_continuation` 177-179
  - `test_varint_rejects_values_outside_the_32_bit_range` 181-183
  - `test_cysp_count_rejects_a_negative_decoded_varint` 185-191
  - `test_truncated_animation_table_is_rejected_with_source_file` 193-205
  - `test_truncated_cysp_count_error_identifies_the_source_file` 207-218
- cls `CyspInputPathSafetyTests(unittest.TestCase)` 221-294
  - `test_master_db_prefab_path_components_are_rejected` 222-241
  - `test_master_db_motion_type_path_components_are_rejected` 243-262
  - `test_cysp_input_symlink_cannot_escape_asset_directory` 264-294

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

## `tests/test_download_handoff.py` (317L) `[valid]`
> Headless coverage for exact Download handoffs.
- cls `Manifest` 23-27
  - `get_files` 26-27
- cls `DownloadHandoffTests(unittest.TestCase)` 30-317
  - `setUp` 31-37
  - `test_identity_origin_and_version` 39-56
  - `test_guard_before_network_and_queue_operations` 58-74
  - `test_guard_after_resolution_closes_session` 76-84
  - `test_exact_resolution_rejects_changed_raw_path_or_field_two_before_download` 86-107
  - `test_digest_only_difference_survives_resolution_and_prefilter_exclusion` 109-135
  - `test_inventory_failure_retains_valid_raw_download_for_retry` 137-157
  - `test_successful_queue_conversions_release_both_selections_and_keep_raw` 159-189
    - `download` 172-175
  - `test_media_without_digest_reports_only_the_successful_exact_identity` 191-211
  - `test_ambiguous_delta_keys_cannot_resolve_a_failed_cancelled_or_excluded_sibling` 213-228
  - `test_preview_containment_and_media` 230-240
  - `test_partial_and_cancelled_runs_do_not_drop_unresolved_targets` 242-259
  - `test_reducer_highlights_parking_and_resume` 261-292
    - `send` 263-265
  - `test_wcag_badge_contrast` 294-306
    - `luminance` 297-301
  - `test_badge_priority` 308-317

## `tests/test_glossary_aliases_panel.py` (305L) `[valid]`
> Headless & real-Tk tests for Glossary 'Search Aliases' sub-tab and unified re...
- cls `GlossaryAliasesPanelTests(unittest.TestCase)` 21-301
  - `test_module_hygiene_zero_gui_unitypy_or_pil` 22-33
  - `test_builds_and_filters_all_four_sections_with_provenance` 35-102
  - `test_real_tk_lazy_load_and_unified_reload_across_glossary_explorer_metadata` 104-215
    - `_make_resolver` 122-128
    - `_tracked_refresh` 188-191
  - `test_real_tk_150_dpi_width_notices_debounce_and_dispose_cleanup` 217-301
    - `_make_resolver` 241-246

## `tests/test_manifest_integrity.py` (413L) `[valid]`
- `_md5` 33-34
- cls `_Response` 15-30
  - `__init__` 16-17
  - `__enter__` 19-20
  - `__exit__` 22-23
  - `raise_for_status` 25-26
  - `iter_content` 28-30
- cls `_ChunkedResponse` 37-55
  - `__init__` 38-40
  - `__enter__` 42-43
  - `__exit__` 45-46
  - `raise_for_status` 48-49
  - `iter_content` 51-55
- cls `DownloaderContentMd5Tests(unittest.TestCase)` 58-242
  - `_downloader` 59-65
  - `test_download_verifies_md5_before_replacing_existing_file` 67-96
  - `test_stream_stops_before_writing_bytes_beyond_manifest_size` 98-118
  - `test_same_size_cache_with_wrong_md5_is_redownloaded` 120-146
  - `test_skip_any_preserves_explicit_non_empty_cache_bypass` 148-169
  - `test_matching_size_and_md5_cache_is_skipped_without_network` 171-190
  - `test_unknown_size_without_digest_redownloads_non_empty_cache` 193-219
  - `test_skip_any_remains_explicit_bypass_for_unknown_size_media` 221-242
- cls `MalformedManifestRowTests(unittest.TestCase)` 246-323
  - `_write_rows` 247-249
  - `test_asset_manifest_skips_invalid_size_rows_and_keeps_valid_rows` 251-272
  - `test_sound_and_movie_manifests_skip_invalid_size_rows` 274-302
  - `test_asset_manifest_skips_malformed_index_rows_and_keeps_valid_rows` 305-323
- cls `ManifestContentMd5Tests(unittest.TestCase)` 326-360
  - `test_manifest_keeps_content_md5_separate_from_pool_url_token` 327-360
- cls `OriginalMediaManifestPathTests(unittest.TestCase)` 365-409
  - `test_sound_manifest_retains_cdn_path_separately_from_awb_storage_path` 366-389
  - `test_movie_manifest_retains_cdn_path_separately_from_usm_storage_path` 391-409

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

## `tests/test_quick_guide_dialog.py` (369L) `[valid]`
> Regression tests for the F1 / Help -&gt; Quick Guide dialog construction, scr...
- cls `_FakeWidget` 26-67
  - `__init__` 27-37
  - `winfo_children` 39-40
  - `bindtags` 42-46
  - `pack` 48-49
  - `grid` 51-52
  - `bind` 54-55
  - `set` 57-58
  - `configure` 60-61
  - `columnconfigure` 63-64
  - `rowconfigure` 66-67
- cls `_FakeToplevel(_FakeWidget)` 70-113
  - `__init__` 71-77
  - `bind_class` 79-80
  - `unbind_class` 82-83
  - `after_idle` 85-86
  - `title` 88-89
  - `geometry` 91-92
  - `minsize` 94-95
  - `transient` 97-98
  - `update_idletasks` 100-101
  - `winfo_width` 103-104
  - `winfo_height` 106-107
  - `destroy` 109-113
- cls `_FakeCanvas(_FakeWidget)` 116-134
  - `__init__` 117-119
  - `create_window` 121-122
  - `itemconfigure` 124-125
  - `bbox` 127-128
  - `yview` 130-131
  - `yview_scroll` 133-134
- cls `_FakeClassicLabel(_FakeWidget)` 137-145
  - `__init__` 140-145
- cls `QuickGuideDialogRegressionTests(unittest.TestCase)` 148-365
  - `test_show_help_constructs_all_sections_and_close_button_with_scalar_label_padding` 149-252
    - `make_toplevel` 157-160
    - `make_tk_label` 162-165
    - `make_ttk_button` 167-170
    - `make_ttk_frame` 172-175
  - `test_quick_guide_preset_references_match_presets_and_delta_exactly` 254-278
  - `test_show_help_constructs_real_tk_dialog_when_display_available` 280-365
- consts: `EXPECTED_SECTION_HEADINGS`

## `tests/test_startup_splash.py` (283L) `[valid]`
- cls `FakeValue` 24-32
  - `__init__` 25-26
  - `get` 28-29
  - `set` 31-32
- cls `_FakeTk` 35-37
  - `dooneevent` 36-37
- cls `_FakeToplevel` 40-68
  - `__init__` 41-44
  - `overrideredirect` 46-47
  - `attributes` 49-50
  - `winfo_screenwidth` 52-53
  - `winfo_screenheight` 55-56
  - `geometry` 58-59
  - `winfo_exists` 61-62
  - `update_idletasks` 64-65
  - `destroy` 67-68
- cls `_FakeCanvas` 71-112
  - `__init__` 72-78
  - `pack` 80-81
  - `create_image` 83-86
  - `create_rectangle` 88-93
  - `create_line` 95-99
  - `create_text` 101-106
  - `itemconfigure` 108-109
  - `coords` 111-112
- cls `StartupSplashTests(unittest.TestCase)` 115-279
  - `test_splash_waits_for_truth_version_or_timeout` 116-123
  - `test_version_detection_marks_startup_ready_after_truth_version_arrives` 125-164
    - `run_task` 138-147
  - `test_pinned_application_version_is_displayed_by_splash_caller` 166-168
  - `test_splash_layout_matches_misora_compact_branding_and_creator_credit` 170-196
  - `test_cli_arg_parser_reports_live_version_not_stale_hardcoded_string` 198-202
  - `test_launchers_avoid_stale_versions_and_eager_unitypy_import_probes` 204-210
  - `test_startup_imports_do_not_eagerly_load_unitypy` 212-226
  - `test_close_while_busy_waits_for_cancelled_worker_to_finish` 229-265
    - cls `FakeRoot` 238-249
      - `winfo_exists` 241-242
      - `after` 244-246
      - `destroy` 248-249
  - `test_close_while_busy_can_be_declined_without_cancelling` 267-279
- consts: `REPO_ROOT`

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

## `tests/test_unity_text.py` (352L) `[valid]`
- cls `UnityTextExtractionTests(unittest.TestCase)` 18-348
  - `test_extracts_nested_japanese_strings_with_stable_field_paths` 19-42
  - `test_extracts_textasset_payload_without_guessing_binary_encodings` 44-54
  - `test_json_textasset_payload_is_flattened_to_individual_field_paths` 56-71
  - `test_non_json_textasset_payload_remains_a_single_source_field` 73-78
  - `test_extraction_limits_depth_nodes_fields_and_text_length` 80-96
  - `test_reads_monoscript_class_namespace_and_assembly` 98-110
  - `test_game_specific_typetree_detection_rejects_generic_headers` 112-156
    - cls `Generator` 135-145
      - `get_nodes_up` 136-145
  - `test_missing_or_unresolvable_script_reference_is_non_fatal` 158-167
    - `fail` 161-162
  - `test_read_monobehaviour_header_safe_prefers_parse_monobehaviour_head_with_truthy_generic_nodes` 169-200
    - `legacy_read` 189-191
  - `test_parse_as_dict_uses_node_kwarg_and_fails_closed_without_silent_retry` 202-262
    - cls `DictOnlyReader` 221-232
      - `parse_as_dict` 224-232
    - cls `NoCheckReadReader` 247-252
      - `read_typetree` 250-252
  - `test_unitypy_binary_typetree_roundtrip_and_misaligned_header_rejection` 264-348
    - cls `BinaryObj` 306-317
      - `read_typetree` 309-317

## No declarations (`[no_declarations]`)
- `kyouka_asset_explorer.py` (13L)

## Budget-skipped (`[budget_skipped]`)
- `.github/scripts/build_gemini_index.py` (189L) `[budget_skipped]`
- `assets/__init__.py` (6L) `[budget_skipped]`
- `assets/icon.py` (138L) `[budget_skipped]`
- `assets/support.py` (254L) `[budget_skipped]`
- `example.py` (72L) `[budget_skipped]`
- `pae_gui.py` (72L) `[budget_skipped]`
- `priconne_asset_extractor.py` (64L) `[budget_skipped]`
- `src/__init__.py` (28L) `[budget_skipped]`
- `src/abc/__init__.py` (4L) `[budget_skipped]`
- `src/abc/abstract_file.py` (35L) `[budget_skipped]`
- `src/abc/abstract_manifest_file.py` (85L) `[budget_skipped]`
- `src/cdb_provenance.py` (117L) `[budget_skipped]`
- `src/files/__init__.py` (13L) `[budget_skipped]`
- `src/files/cdb_file.py` (55L) `[budget_skipped]`
- `src/files/file_container.py` (119L) `[budget_skipped]`
- `src/files/movie_file.py` (255L) `[budget_skipped]`
- `src/manifests/__init__.py` (11L) `[budget_skipped]`
- `src/manifests/abstract_manifest.py` (161L) `[budget_skipped]`
- `src/manifests/asset_manifest.py` (86L) `[budget_skipped]`
- `src/manifests/manifest.py` (112L) `[budget_skipped]`
- `src/manifests/movie_manifest.py` (46L) `[budget_skipped]`
- `src/manifests/sound_manifest.py` (46L) `[budget_skipped]`
- `src/mdb.py` (89L) `[budget_skipped]`
- `src/path_safety.py` (97L) `[budget_skipped]`
- `src/preset_capabilities.py` (269L) `[budget_skipped]`
- `src/preset_resolver.py` (239L) `[budget_skipped]`
- `src/process_control.py` (132L) `[budget_skipped]`
- `src/protocols.py` (27L) `[budget_skipped]`
- `src/raw_cleanup.py` (229L) `[budget_skipped]`
- `src/ui/__init__.py` (176L) `[budget_skipped]`
- `src/ui/explorer_icons.py` (207L) `[budget_skipped]`
- `src/ui/metadata_footer.py` (154L) `[budget_skipped]`
- `src/ui/tray_controller.py` (231L) `[budget_skipped]`
- `src/version_finder.py` (264L) `[budget_skipped]`
- `tests/test_awb_literal_output_names.py` (73L) `[budget_skipped]`
- `tests/test_bundle_content_index.py` (191L) `[budget_skipped]`
- `tests/test_cli_exit_codes.py` (71L) `[budget_skipped]`
- `tests/test_config_migration.py` (262L) `[budget_skipped]`
- `tests/test_conversion_parallelism.py` (106L) `[budget_skipped]`
- `tests/test_downloader.py` (219L) `[budget_skipped]`
- `tests/test_exclude_filter.py` (57L) `[budget_skipped]`
- `tests/test_gui_localization.py` (74L) `[budget_skipped]`
- `tests/test_inventory_scan_integrity.py` (183L) `[budget_skipped]`
- `tests/test_master_db_translation.py` (238L) `[budget_skipped]`
- `tests/test_media_download_limits.py` (204L) `[budget_skipped]`
- `tests/test_path_safety.py` (191L) `[budget_skipped]`
- `tests/test_process_control.py` (81L) `[budget_skipped]`
- `tests/test_runtime_state_paths.py` (104L) `[budget_skipped]`
- `tests/test_story_deserializer.py` (146L) `[budget_skipped]`
- `tests/test_support_dialog.py` (40L) `[budget_skipped]`
- `tests/test_translation_export.py` (155L) `[budget_skipped]`
- `tests/test_translation_export_formats.py` (192L) `[budget_skipped]`
- `tests/test_version_finder.py` (209L) `[budget_skipped]`
- `tests/test_worker_policy.py` (77L) `[budget_skipped]`
