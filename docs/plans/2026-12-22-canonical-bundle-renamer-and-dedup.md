# Feature Proposal / Wishlist — Canonical Plugin-Ready Bundle Naming, Retroactive Renamer & Anti-Double-Download Reuse

**Date:** 2026-12-22  
**Status:** Proposed / Wishlist (durable planning document in the main Kyouka repository; not yet scheduled ahead of active M-09 milestones)  
**Baseline reference:** `main` @ `4081ece72e758370e8eae8b380acaa377563bdbb` (`v1.0.133`, PR #188 merged)  
**Downstream compatibility context:** `PrincessRedirector` (`ImaterialC/XUAT-for-Priconne`) & `ImaterialC/PriconneRe-TL`

---

## 1. Problem Statement & Clarification of `prefix_extracted_filenames`

1. **Scope confusion on `prefix_extracted_filenames`:**
   - In `src/derivative_layout.py` (Wave 1 `1.0.102`), `prefix_extracted_filenames` applies **only to extracted derivative files** (`.png`, `.json`, `.txt`, `.lipsync.json`, `.atlas.json`, `.skel`), prepending `<bundle_stem>__` to inner extracted filenames to avoid collisions in flattened output.
   - It does **not** rename raw `.unity3d` AssetBundles.
2. **Plugin-canonical raw bundle naming (`PrincessRedirector`):**
   - `Cute.AssetManager.BuildAssetLocalCachePath*` requests canonical CDN manifest basenames such as `storydata_<id>.unity3d` and `lipsyncothers_lipsync_<family>_<id>.unity3d`.
   - Current Kyouka downloads already preserve canonical CDN basenames (`a/storydata/assetbundle/storydata_0000011.unity3d`, `a/lipsyncothers/assetbundle/lipsyncothers_lipsync_love_1413.unity3d`).
   - However, older local archives or previously extracted/moved files may still hold stripped legacy basenames (e.g., `0000011.unity3d`, `lipsync_love_1413.unity3d`, `love_1413.unity3d`) or live in reorganized directories.
   - When a local bundle uses a stripped legacy name or resides in another directory, Kyouka's normal `Skip` check only inspects the default canonical category path and **re-downloads the same bundle**, wasting bandwidth and duplicating disk storage.

---

## 2. Requested Kyouka Capabilities

### A. Main Menu Utility — Retroactive Canonical Bundle Renamer (with Revert Support)
- Expose an opt-in tool from Kyouka's top menu bar (e.g., `Tools` / `Options` -> **`Normalize Existing Bundle Names (Plugin-Ready)...`**).
- Scans a user-selected directory (defaulting to configured `output_dir`) for raw `.unity3d` bundles with stripped legacy names — starting with `storydata` and `lipsyncothers2` families and optionally manifest-verified for all `a/` AssetBundle families:
  - `storydata`: `<rest>.unity3d` -> `storydata_<rest>.unity3d` (idempotent; skips already-prefixed `storydata_*`).
  - `lipsyncothers`: `lipsync_<rest>.unity3d` -> `lipsyncothers_lipsync_<rest>.unity3d`, and `<family>_<id>.unity3d` -> `lipsyncothers_lipsync_<family>_<id>.unity3d` (idempotent; skips already-prefixed `lipsyncothers_*`).
- **Safety & reversibility contract:**
  - Always runs a bounded **Dry-Run Preview** first (listing `old -> new`, already-canonical skips, and collisions) and requires explicit user confirmation before renaming.
  - Never overwrites an existing destination file (reports collision and skips).
  - Writes a structured **Undo / Revert journal** per rename run so users can cleanly roll back any batch (`NEW -> OLD`) without touching files that were already canonical.
  - Never modifies file bytes (raw SHA-256 unchanged) and updates/reconciles Kyouka's local inventory/content-index paths cleanly.

### B. Canonical Raw Naming Guarantee & Anti-Double-Download Local Reuse
- Treat the exact CDN manifest basename (`storydata_*.unity3d`, `lipsyncothers_lipsync_*.unity3d`, etc.) as the single canonical raw bundle filename across downloads, previews, Explorer handoffs, and Delta Update.
- Prevent duplicate downloads when an identical raw bundle already exists locally under either:
  1. a legacy stripped filename inside the category folder, or
  2. a different/reorganized directory under `output_dir` (or an optional configured local archive root).
- **Cryptographic integrity rule (no false cache hits):**
  - Never trust filename matching alone when reusing or adopting a file from another path/name.
  - Skip/reuse (or offer to adopt/move to the canonical path) **only** when **both** exact declared byte size **and** manifest field-2 `content_md5` match the live manifest target.
  - Preserve raw bytes read-only and never silently move or delete files outside `output_dir` without explicit user confirmation.

### C. Clearer UI Wording for `prefix_extracted_filenames`
- Clarify the label and tooltip of `prefix_extracted_filenames` in `src/ui/download_right_panel.py` so users immediately distinguish **inner extracted derivative prefixing** (`<bundle>__<inner_file>`) from **raw `.unity3d` canonical CDN naming**.
