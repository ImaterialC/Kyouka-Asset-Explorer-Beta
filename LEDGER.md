# Kyouka Asset Explorer — Technical Ledger

**1.0.132 — M-09.6.** LipSyncOthers dialogue discovery and text extraction:
- `Elements.LipSyncOthersData` detection via `extract_lipsyncothers_records()` in `monobehaviour_extractors.py`.
- Structured `unity_lipsyncothers` export branch in `unity_text_export.py` with sibling context (`voice_id`, `time`, `is_enable`, `face` list).
- Bond Dialogue (`lipsync_love_`) preset added to CLI with `#15` in preset catalog.
- Single atomic `<m_Name>.lipsync.json` (Schema v1) as derivative artifact alongside `.unity3d` bundles.
- Gated under `enable_convert and convert_text` via `_LIPSYNCOTHERS_PROFILES = _CONSTTEXT_PROFILES`.
- `note_output()` on clean complete conversion and `veto_cleanup()` on stripped TypeTree, invalid shape, malformed rows, truncation, or write errors.
- Content-aware BundleContentSummary filtering: TEXT_ONLY/TEXT_AND_STORY respect `parsed_script_objects=1, text_assets=0` only with valid shape and derived `.lipsync.json` present.
- Zero-JP source test hygiene enforced: all synthetic test data uses `\uXXXX` escapes.

**1.0.131 — M-09.5.** The Log tab moves to `src/ui/log_tab.py`. See [GUI](docs/ledger/DELTA_AND_GUI.md).
**1.0.130 — M-09 CDB Split 3.** The adapter anchor builder moves to `src/cdb_adapter_anchors.py`. See [Master DB](docs/ledger/MASTER_DB.md).
**1.0.129 — M-09 CDB Split 2.** Content index rebuild.
**1.0.128 — M-09 CDB Split 1.** Content index rebuild with provider fingerprints.
