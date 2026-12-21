"""Capability-driven right-hand panel stack for the Download workspace."""
from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Callable, Mapping, Sequence

from ..cdn_explorer_tree import format_bytes
from ..download_handoff import AdvancedFilterBadgeState, DownloadQueueSummary
from ..preset_capabilities import (
    ALL_CONVERSION_FIELDS,
    CDB_ASSETBUNDLE_FILTER,
    CDB_CDN_PATH_FILTER,
    CDB_MANIFEST_FILTER,
    CapabilityProfile,
)

CDB_EXPORT_CATEGORY_LABELS: tuple[tuple[str, str], ...] = (
    ("homescreen", "Homescreen"),
    ("guildhouse", "Guildhouse"),
    ("skill", "Skill"),
    ("monster", "Monster"),
    ("item", "Item"),
    ("equipment", "Equipment"),
    ("ex_equipment", "EX Equip"),
    ("furniture", "Furniture"),
    ("caravan", "Caravan"),
    ("profile_ui", "Profile / UI"),
    ("talent_knight", "Talent / Knight"),
    ("abyss_deep", "Abyss / Deep"),
)
CDB_EXPORT_SCOPE_CHOICES: tuple[tuple[str, str], ...] = (
    ("tier1", "Tier 1 Curated (12 Categories)"),
    ("tier1_plus_residual", "Tier 1 + Unmapped JP (Full Coverage)"),
    ("full_jp", "All JP Text Only (Anchor-Free)"),
)
_CDB_EXPORT_SCOPE_LABEL_TO_CODE: dict[str, str] = {
    label.casefold(): code for code, label in CDB_EXPORT_SCOPE_CHOICES
}
_CDB_EXPORT_SCOPE_CODE_TO_LABEL: dict[str, str] = {
    code: label for code, label in CDB_EXPORT_SCOPE_CHOICES
}


def cdb_export_scope_code(raw_value: Any) -> str:
    """Resolve a CDB export scope display label or code to its canonical code."""
    text = str(raw_value or "tier1").strip().casefold()
    if text in _CDB_EXPORT_SCOPE_CODE_TO_LABEL:
        return text
    return _CDB_EXPORT_SCOPE_LABEL_TO_CODE.get(text, "tier1")


def cdb_export_scope_label(raw_value: Any) -> str:
    """Resolve a CDB export scope code or display label to its UI display label."""
    return _CDB_EXPORT_SCOPE_CODE_TO_LABEL[cdb_export_scope_code(raw_value)]
_CDB_CATEGORY_TOOLTIPS: dict[str, str] = {
    "homescreen": "Include Homescreen unit comments (unit_comments) in the non-Story CDB export.",
    "guildhouse": "Include Guildhouse / Room unit comments (room_unit_comments) in the non-Story CDB export.",
    "skill": "Include Skill names, descriptions, and skill action text (skill_data, skill_action) in the non-Story CDB export.",
    "monster": "Include Monster / Enemy names, descriptions, and comment overrides (unit_enemy_data, enemy_comment_override) in the non-Story CDB export.",
    "item": "Include Item names and descriptions (item_data) in the non-Story CDB export.",
    "equipment": "Include Equipment and Unique Equipment names and descriptions (equipment_data, unique_equipment_data) in the non-Story CDB export.",
    "ex_equipment": (
        "Include EX Equipment names, descriptions, and categories (ex_equipment_data, ex_equipment_category). "
        "These tables are version-gated and safely reported as optional_missing when absent in older 0003.cdb databases."
    ),
    "furniture": "Include Guildhouse furniture / room item names, descriptions, and level details (room_item, room_item_detail) in the non-Story CDB export.",
    "caravan": (
        "Include Caravan dishes, buddies, buffs, treasures, navigator comments, event effects, and rival bonuses "
        "(caravan_dish, caravan_buddy, caravan_buff_disp, caravan_treasure, caravan_navi_comment, caravan_event_effect, caravan_rival_bonus). "
        "These tables are version-gated and safely reported as optional_missing when absent in older 0003.cdb databases."
    ),
    "profile_ui": "Include Profile / UI text (unit profiles, emblems, tips, quests, quest areas, and daily missions: unit_profile, emblem_data, tips, quest_data, quest_area_data, daily_mission_data) in the non-Story CDB export.",
    "talent_knight": (
        "Include Princess Knight / Talent & Role Mastery text "
        "(talent, talent_quest_data, talent_quest_battle_effect, talent_quest_enemy_parameter, knight_mission_data, unit_role_type, unit_role_mastery_slot_data). "
        "These tables are version-gated and safely reported as optional_missing when absent in older 0003.cdb databases."
    ),
    "abyss_deep": (
        "Include Abyss / Deep Quest & Shinen text "
        "(abyss_schedule, abyss_quest_data, abyss_battle_effect, abyss_enemy_parameter, tdf_battle_effect). "
        "These tables are version-gated and safely reported as optional_missing when absent in older 0003.cdb databases."
    ),
}

_QUICK_CONV_TOOLTIPS: dict[str, str] = {
    "convert_images": (
        "Convert Texture2D and Sprite assets inside downloaded .unity3d bundles into "
        ".png / .webp images when Enable conversion after download is active."
    ),
    "convert_storydata": (
        "Parse downloaded storydata TextAsset bytes into readable structured .json files "
        "while preserving the canonical raw .unity3d bundle."
    ),
    "convert_text": (
        "Extract plain TextAsset entries and structured text MonoBehaviours (.consttext.json, "
        ".lipsync.json, .uitext.json) from downloaded .unity3d bundles while keeping the raw "
        ".unity3d bundle untouched."
    ),
    "convert_spine": (
        "Extract Spine CYSP / atlas / skeleton assets (.cysp / .skel) from downloaded "
        ".unity3d bundles."
    ),
    "convert_audio": (
        "Decode downloaded .awb / CRI audio files into .wav using vgmstream-cli when configured."
    ),
    "convert_video": (
        "Convert downloaded .usm video files into .mp4 using UsmToolkit / ffmpeg when configured."
    ),
}

_EXISTING_FILE_MODE_CHOICES: tuple[str, ...] = (
    "skip — Skip when file size matches (recommended)",
    "skip_any — Skip all files that already exist",
    "redownload — Force download again and overwrite",
)


BADGE_COLORS = {
    "muted": ("#59506B", "#EEE9F7"),
    "info": ("#39334F", "#E5DDF4"),
    "accent": ("#29243A", "#E6EFFA"),
    "custom": ("#39334F", "#F4ECDC"),
    "danger": ("#A33F58", "#FDEEEF"),
}


def _paint_badge(label: tk.Label, text: str, tone: str) -> None:
    foreground, background = BADGE_COLORS[tone]
    label.configure(text=text, fg=foreground, bg=background)


@dataclass
class DownloadRightPanelWidgets:
    """References to the stacked Delta, CDB, and Standard right-hand panels."""

    host: ttk.Frame
    delta_panel: ttk.Frame
    cdb_panel: ttk.Frame
    standard_panel: ttk.Frame

    queue_card: ttk.Frame
    queue_source_badge_label: tk.Label
    queue_headline_label: ttk.Label
    queue_detail_label: ttk.Label
    queue_version_warn_label: tk.Label
    btn_queue_return: ttk.Button
    btn_queue_clear: ttk.Button
    queue_parked_bar: ttk.Frame
    queue_parked_label: ttk.Label
    btn_queue_resume: ttk.Button
    btn_queue_parked_clear: ttk.Button
    target_summary_box: ttk.LabelFrame
    target_summary_title_label: ttk.Label
    target_summary_desc_label: ttk.Label
    selected_preset_notice_frame: ttk.Frame
    selected_preset_notice_label: ttk.Label
    btn_apply_selected_preset: ttk.Button
    advanced_toggle_bar: ttk.Frame
    btn_advanced_toggle: ttk.Button
    advanced_badge_label: tk.Label
    advanced_drawer_frame: ttk.Frame
    filter_scope_label: ttk.Label

    # Delta panel controls
    delta_baseline_status_var: tk.StringVar
    delta_scope_var: tk.StringVar
    delta_legacy_scope_var: tk.StringVar
    delta_legacy_scope_label: ttk.Label
    delta_include_media_var: tk.BooleanVar
    delta_include_media_check: ttk.Checkbutton
    btn_run_delta: ttk.Button

    # CDB panel controls
    cdb_mode_combo: ttk.Combobox
    cdb_decode_sqlite_var: tk.BooleanVar
    cdb_decode_sqlite_check: ttk.Checkbutton
    cdb_output_sqlite_var: tk.StringVar
    cdb_output_sqlite_entry: ttk.Entry
    cdb_output_sqlite_browse_btn: ttk.Button
    cdb_output_sqlite_hint_var: tk.StringVar
    cdb_output_sqlite_hint_label: ttk.Label
    cdb_export_nonstory_var: tk.BooleanVar
    cdb_export_nonstory_check: ttk.Checkbutton
    cdb_category_vars: dict[str, tk.BooleanVar]
    cdb_category_checks: dict[str, ttk.Checkbutton]
    cdb_export_format_var: tk.StringVar
    cdb_export_format_combo: ttk.Combobox
    cdb_export_dir_var: tk.StringVar
    cdb_export_dir_entry: ttk.Entry
    cdb_export_dir_browse_btn: ttk.Button
    cdb_export_dir_hint_var: tk.StringVar
    cdb_export_dir_hint_label: ttk.Label
    cdb_skip_signature_var: tk.BooleanVar
    cdb_skip_signature_check: ttk.Checkbutton
    cdb_overwrite_var: tk.BooleanVar
    cdb_overwrite_check: ttk.Checkbutton
    cdb_cert_path_var: tk.StringVar
    cdb_cert_entry: ttk.Entry
    cdb_cert_browse_btn: ttk.Button
    cdb_tally_path_var: tk.StringVar
    cdb_tally_entry: ttk.Entry
    cdb_tally_browse_btn: ttk.Button
    cdb_local_input_var: tk.StringVar
    cdb_local_input_entry: ttk.Entry
    cdb_local_input_browse_btn: ttk.Button
    btn_cdb_local_run: ttk.Button

    # Standard panel controls
    filter_box: ttk.LabelFrame
    except_box: ttk.LabelFrame
    content_box: ttk.LabelFrame
    run_box: ttk.LabelFrame
    regex_check: ttk.Checkbutton
    filter_status_label: tk.Label
    cdn_path_display_var: tk.StringVar
    cdn_path_combo: ttk.Combobox
    manifest_filter_var: tk.StringVar
    bundle_filter_var: tk.StringVar
    file_filter_var: tk.StringVar
    except_filter_var: tk.StringVar
    literal_search_var: tk.BooleanVar
    filter_scope_var: tk.StringVar
    manifest_filter_label: ttk.Label
    manifest_filter_entry: ttk.Entry
    bundle_filter_label: ttk.Label
    bundle_filter_entry: ttk.Entry
    file_filter_label: ttk.Label
    file_filter_entry: ttk.Entry
    except_filter_entry: ttk.Entry
    asset_content_profile_var: tk.StringVar
    asset_content_profile_options: dict[str, str]
    asset_content_profile_combo: ttk.Combobox
    skip_unindexed_content_var: tk.BooleanVar
    skip_unindexed_content_check: ttk.Checkbutton
    quick_mode_var: tk.StringVar
    quick_mode_combo: ttk.Combobox
    quick_enable_conv_var: tk.BooleanVar
    quick_enable_conv_check: ttk.Checkbutton
    quick_delete_raw_var: tk.BooleanVar
    quick_delete_raw_check: ttk.Checkbutton
    sub_conv: ttk.Frame
    quick_conv_img: tk.BooleanVar
    quick_conv_story: tk.BooleanVar
    quick_conv_text: tk.BooleanVar
    quick_conv_spine: tk.BooleanVar
    quick_conv_audio: tk.BooleanVar
    quick_conv_video: tk.BooleanVar
    quick_conv_checks: list[ttk.Checkbutton]
    quick_conv_checks_by_field: dict[str, ttk.Checkbutton]
    quick_flatten_output_var: tk.BooleanVar
    quick_flatten_output_check: ttk.Checkbutton
    quick_flatten_warn_label: tk.Label
    quick_prefix_filenames_var: tk.BooleanVar
    quick_prefix_filenames_check: ttk.Checkbutton
    _cdb_default_output_dir: str = "."
    cdb_category_toggle_buttons: tuple[ttk.Button, ...] = ()
    cdb_export_scope_var: tk.StringVar | None = None
    cdb_export_scope_combo: ttk.Combobox | None = None
    cdb_info_banner: ttk.Label | None = None
    delta_info_label: ttk.Label | None = None
    delta_baseline_status_label: ttk.Label | None = None
    delta_options_hint_label: ttk.Label | None = None
    _last_wrap_width: int | None = None

    def set_advanced_expanded(self, expanded: bool) -> None:
        self.btn_advanced_toggle.configure(text=("▾" if expanded else "▸") + " Advanced Filters")
        if expanded:
            self.advanced_drawer_frame.grid()
        else:
            self.advanced_drawer_frame.grid_remove()

    def update_advanced_badge(self, badge: AdvancedFilterBadgeState) -> None:
        tone = "custom" if badge.tone == "accent" else badge.tone
        _paint_badge(self.advanced_badge_label, badge.badge_text, tone)

    def update_queue_strip(self, summary: DownloadQueueSummary, *, mode: str) -> None:
        title = f"Download Queue ({summary.count:,}) · {format_bytes(summary.total_bytes)}"
        if mode != "queue":
            self.queue_card.grid_remove()
            if summary.count:
                self.queue_parked_label.configure(text=f"Paused: {title} ({summary.source_badge})")
                self.btn_queue_resume.configure(text=f"Use Queue ({summary.count:,})")
                self.queue_parked_bar.grid()
            else:
                self.queue_parked_bar.grid_remove()
            return
        self.queue_parked_bar.grid_remove()
        self.queue_card.grid()
        _paint_badge(self.queue_source_badge_label, summary.source_badge,
                     "accent" if summary.explorer_count else "info")
        self.queue_headline_label.configure(text=title)
        labels = {"asset_bundle": "Bundles", "sound": "Audio", "movie": "Video"}
        detail = " · ".join(f"{labels[kind]} {count:,}"
                            for kind, count in summary.by_kind.items() if count)
        if summary.by_kind["asset_bundle"]:
            detail += " · All bundle content"
        samples = ", ".join(name[:90] for name in summary.sample_names)
        self.queue_detail_label.configure(text=f"{detail}\n{samples}")
        if summary.truth_version_mismatch:
            _paint_badge(self.queue_version_warn_label, summary.truth_version_notice, "danger")
            self.queue_version_warn_label.grid()
        else:
            self.queue_version_warn_label.grid_remove()
        self.btn_queue_return.configure(
            text="Return to Explorer" if summary.explorer_count else "Return to Metadata"
        )

    def _wrap_action_rows(self, width: int) -> None:
        # Button text can change while the canvas width stays fixed. Reserve
        # requested widths, including padding, before assigning the label space.
        rows = (
            (self.queue_parked_label, (self.btn_queue_resume, self.btn_queue_parked_clear), 28),
            (self.selected_preset_notice_label, (self.btn_apply_selected_preset,), 32),
            (self.advanced_badge_label, (self.btn_advanced_toggle,), 24),
        )
        for label, buttons, inset in rows:
            room = width - inset - sum(button.winfo_reqwidth() + 8 for button in buttons)
            stacked = room < 90
            toggle = label is self.advanced_badge_label
            length = max(1, width - inset if stacked else room)
            layout = (length, stacked)
            if getattr(label, "_wrap_layout", None) == layout:
                continue
            label._wrap_layout = layout
            label.configure(wraplength=length)
            label.grid(row=int(stacked and toggle), column=0 if stacked else int(toggle),
                       columnspan=len(buttons) + 1 if stacked else 1, sticky="w")
            for i, button in enumerate(buttons):
                button.grid(row=int(stacked and not toggle),
                            column=i if stacked or toggle else i + 1,
                            sticky="w", padx=(0, 6))
        headline = max(1, width - self.queue_source_badge_label.winfo_reqwidth() - 36)
        if int(self.queue_headline_label.cget("wraplength")) != headline:
            self.queue_headline_label.configure(wraplength=headline)

    def update_wraplengths(self, available_width: int) -> None:
        """Adjust wrapped label wraplengths dynamically to match panel width."""
        try:
            width = int(available_width)
        except (TypeError, ValueError):
            return
        if width <= 0:
            return
        self._wrap_action_rows(width)
        prev = getattr(self, "_last_wrap_width", None)
        if prev is not None and abs(width - prev) < 4:
            return
        self._last_wrap_width = width

        targets = (
            ("queue_detail_label", 32),
            ("queue_version_warn_label", 44),
            ("target_summary_title_label", 32),
            ("target_summary_desc_label", 32),
            ("filter_scope_label", 36),
            ("filter_status_label", 140),
            ("delta_info_label", 28),
            ("delta_baseline_status_label", 28),
            ("delta_legacy_scope_label", 28),
            ("delta_options_hint_label", 28),
            ("cdb_info_banner", 16),
            ("cdb_output_sqlite_hint_label", 44),
            ("cdb_export_dir_hint_label", 44),
            ("quick_flatten_warn_label", 44),
        )
        for attr, inset in targets:
            widget = getattr(self, attr, None)
            if widget is None:
                continue
            try:
                widget.configure(wraplength=max(220, width - inset))
            except (tk.TclError, AttributeError):
                continue

    def update_cdb_default_path_hints(self, output_dir: Path | str) -> None:
        """Refresh muted default path hints for Output SQLite and Export Directory."""
        out_path = Path(output_dir)
        self._cdb_default_output_dir = str(out_path)
        local_raw = ""
        if hasattr(self, "cdb_local_input_var"):
            local_raw = str(self.cdb_local_input_var.get() or "").strip()
        if local_raw:
            default_sqlite = Path(local_raw).expanduser().with_suffix(".sqlite")
        else:
            default_sqlite = out_path / "a" / "masterdata_master_0003.sqlite"
        default_export = out_path / "cdb_nonstory_export"
        if hasattr(self, "cdb_output_sqlite_hint_var"):
            self.cdb_output_sqlite_hint_var.set(f"Default when blank: {default_sqlite}")
        if hasattr(self, "cdb_export_dir_hint_var"):
            self.cdb_export_dir_hint_var.set(
                f"Default when blank: {default_export} "
                "(auto-uses run_YYYYMMDD_HHMMSS only when target export/provenance files exist with Overwrite off; "
                "explicit custom folder with Overwrite off fails safely instead)"
            )

    def sync_cdb_option_states(self) -> None:
        """Keep CDB path/option widget states consistent with toggle selections."""
        decode_on = bool(self.cdb_decode_sqlite_var.get())
        export_on = bool(self.cdb_export_nonstory_var.get())
        skip_sig = bool(self.cdb_skip_signature_var.get())
        scope_var = getattr(self, "cdb_export_scope_var", None)
        scope_code = (
            cdb_export_scope_code(scope_var.get())
            if scope_var is not None
            else "tier1"
        )
        cats_enabled = export_on and scope_code != "full_jp"
        try:
            self.cdb_output_sqlite_entry.configure(
                state="normal" if decode_on else "disabled"
            )
            self.cdb_output_sqlite_browse_btn.configure(
                state="normal" if decode_on else "disabled"
            )
            scope_combo = getattr(self, "cdb_export_scope_combo", None)
            if scope_combo is not None:
                scope_combo.configure(state="readonly" if export_on else "disabled")
            for check in self.cdb_category_checks.values():
                check.configure(state="normal" if cats_enabled else "disabled")
            for btn in getattr(self, "cdb_category_toggle_buttons", ()):
                btn.configure(state="normal" if cats_enabled else "disabled")
            self.cdb_export_format_combo.configure(
                state="readonly" if export_on else "disabled"
            )
            self.cdb_export_dir_entry.configure(
                state="normal" if export_on else "disabled"
            )
            self.cdb_export_dir_browse_btn.configure(
                state="normal" if export_on else "disabled"
            )
            sig_state = "disabled" if skip_sig else "normal"
            self.cdb_cert_entry.configure(state=sig_state)
            self.cdb_cert_browse_btn.configure(state=sig_state)
            self.cdb_tally_entry.configure(state=sig_state)
            self.cdb_tally_browse_btn.configure(state=sig_state)
        except (tk.TclError, AttributeError):
            pass

    def apply_capability(self, profile: CapabilityProfile, *, queue_mode_active: bool = False) -> None:
        """Switch stacked panel and toggle child controls according to ``profile``."""
        mode = profile.panel_mode
        if hasattr(self, "quick_delete_raw_check"):
            if mode == "standard" and not queue_mode_active and profile.allowed_conversion_fields:
                self.quick_delete_raw_check.grid()
            else:
                self.quick_delete_raw_var.set(False)
                self.quick_delete_raw_check.grid_remove()
        if mode == "cdb":
            self.delta_panel.grid_remove()
            self.standard_panel.grid_remove()
            if hasattr(self, "content_box"):
                self.content_box.grid_remove()
            if hasattr(self, "run_box"):
                self.run_box.grid_remove()
            self.cdb_panel.grid()
            self.sync_cdb_option_states()
            return

        self.cdb_panel.grid_remove()
        if mode == "delta":
            self.standard_panel.grid_remove()
            self.delta_panel.grid()
        else:
            self.delta_panel.grid_remove()
            self.standard_panel.grid()
            if queue_mode_active:
                self.target_summary_box.grid_remove()
                self.advanced_toggle_bar.grid_remove()
                self.advanced_drawer_frame.grid_remove()
            else:
                self.target_summary_box.grid()
                self.advanced_toggle_bar.grid()
            if profile.show_assetbundle_filter:
                self.bundle_filter_label.grid()
                self.bundle_filter_entry.grid()
            else:
                self.bundle_filter_label.grid_remove()
                self.bundle_filter_entry.grid_remove()

            if profile.show_file_filter:
                self.file_filter_label.grid()
                self.file_filter_entry.grid()
            else:
                self.file_filter_label.grid_remove()
                self.file_filter_entry.grid_remove()

            if profile.show_exclude_filter:
                self.except_box.grid()
            else:
                self.except_box.grid_remove()

        if hasattr(self, "content_box"):
            if profile.show_bundle_content_filter and not queue_mode_active:
                self.content_box.grid()
            else:
                self.content_box.grid_remove()

        if hasattr(self, "run_box"):
            self.run_box.grid()

        for layout_attr in (
            "quick_flatten_output_check",
            "quick_flatten_warn_label",
            "quick_prefix_filenames_check",
        ):
            layout_widget = getattr(self, layout_attr, None)
            if layout_widget is None:
                continue
            if mode == "delta":
                layout_widget.grid_remove()
            else:
                layout_widget.grid()

        allowed = set(profile.allowed_conversion_fields)
        if allowed:
            self.quick_enable_conv_check.grid()
            self.sub_conv.grid()
            visible_idx = 0
            for field_name in ALL_CONVERSION_FIELDS:
                checkbox = self.quick_conv_checks_by_field.get(field_name)
                if checkbox is None:
                    continue
                if field_name in allowed:
                    checkbox.grid(
                        row=visible_idx // 3,
                        column=visible_idx % 3,
                        sticky="w",
                        padx=(0, 10),
                        pady=2,
                    )
                    visible_idx += 1
                else:
                    checkbox.grid_remove()
        else:
            self.quick_enable_conv_check.grid_remove()
            self.sub_conv.grid_remove()


def _browse_open_file(var: tk.StringVar, title: str, filetypes: list[tuple[str, str]]) -> None:
    selected = filedialog.askopenfilename(title=title, filetypes=filetypes)
    if selected:
        var.set(selected)


def _browse_save_sqlite(var: tk.StringVar) -> None:
    selected = filedialog.asksaveasfilename(
        title="Decoded SQLite Output Path (Read-Only Extraction)",
        defaultextension=".sqlite",
        filetypes=[("SQLite database", "*.sqlite *.db"), ("All files", "*.*")],
        initialfile="masterdata_master_0003.sqlite",
    )
    if selected:
        var.set(selected)


def _browse_directory(var: tk.StringVar, title: str) -> None:
    selected = filedialog.askdirectory(title=title)
    if selected:
        var.set(selected)


def build_download_right_panel(
    parent: ttk.Frame,
    *,
    colors: Mapping[str, str],
    cdn_path_choices: Sequence[tuple[str, str]],
    bundle_content_options: Mapping[str, str],
    initial_filter_scope: str,
    initial_mode: str,
    on_manual_filter_edit: Callable[[], None],
    on_validate_filters: Callable[[], None],
    on_content_profile_changed: Callable[[], None],
    on_quick_mode_changed: Callable[[], None],
    on_quick_conv_toggled: Callable[[], None],
    on_push_quick_settings: Callable[[], None],
    on_run_delta: Callable[[], None],
    on_run_cdb_local: Callable[[], None],
    bind_tooltip: Callable[[tk.Widget, Callable[[Any], str]], None],
    on_apply_selected_preset: Callable[[], None] | None = None,
    on_toggle_advanced: Callable[[], None] | None = None,
    on_except_filter_edit: Callable[[], None] | None = None,
    on_queue_resume: Callable[[], None] | None = None,
    on_queue_clear: Callable[[], None] | None = None,
    on_queue_return: Callable[[], None] | None = None,
    on_flatten_toggled: Callable[[], None] | None = None,
) -> DownloadRightPanelWidgets:
    """Build the stacked Delta, CDB, and Standard Download right-hand panels."""
    parent.columnconfigure(0, weight=1)
    parent.rowconfigure(0, weight=0)

    cdn_path_value_to_label = {value: label for label, value in cdn_path_choices}
    cdn_path_labels = tuple(label for label, _value in cdn_path_choices)

    # ------------------------------------------------------------------
    # Shared variables synced across panels where applicable
    # ------------------------------------------------------------------
    quick_mode_var = tk.StringVar(value=initial_mode)
    delta_scope_var = tk.StringVar(value="all")
    delta_legacy_scope_var = tk.StringVar(value="")
    delta_include_media_var = tk.BooleanVar(value=False)
    delta_baseline_status_var = tk.StringVar(
        value="Baseline status: run Delta Update to inspect saved manifest and Master DB snapshots."
    )

    manifest_filter_var = tk.StringVar(value=r"^storydata2_assetmanifest$")
    bundle_filter_var = tk.StringVar(value=r"^storydata_\d+\.unity3d$")
    file_filter_var = tk.StringVar(value="")
    except_filter_var = tk.StringVar(value="")
    literal_search_var = tk.BooleanVar(value=False)
    filter_scope_var = tk.StringVar(value=initial_filter_scope)
    cdn_path_display_var = tk.StringVar(value=cdn_path_value_to_label.get("a/", cdn_path_labels[0]))

    # ------------------------------------------------------------------
    # 1. Dedicated Delta Update Panel
    # ------------------------------------------------------------------
    delta_panel = ttk.Frame(parent)
    delta_panel.grid(row=0, column=0, sticky="nsew")
    delta_panel.columnconfigure(0, weight=1)

    delta_info_box = ttk.LabelFrame(
        delta_panel, text="Delta Update — Live CDN & Master DB Comparison", padding=(10, 8)
    )
    delta_info_box.grid(row=0, column=0, sticky="ew")
    delta_info_box.columnconfigure(0, weight=1)
    delta_info_label = ttk.Label(
        delta_info_box,
        text=(
            "Compare the active TruthVersion CDN manifests and validated Master DB against your saved "
            "baselines. Additions and hash/size changes are queued for review before any download starts."
        ),
        style="Muted.TLabel",
        wraplength=520,
        justify="left",
    )
    delta_info_label.grid(row=0, column=0, sticky="ew", pady=(0, 6))
    delta_baseline_status_label = ttk.Label(
        delta_info_box,
        textvariable=delta_baseline_status_var,
        style="Section.TLabel",
        wraplength=520,
        justify="left",
    )
    delta_baseline_status_label.grid(row=1, column=0, sticky="ew")

    delta_options = ttk.LabelFrame(delta_panel, text="Delta Options & Action", padding=(10, 8))
    delta_options.grid(row=1, column=0, sticky="ew", pady=(8, 0))
    delta_options.columnconfigure(0, weight=1)
    delta_legacy_scope_label = ttk.Label(
        delta_options,
        textvariable=delta_legacy_scope_var,
        style="Muted.TLabel",
        wraplength=520,
        justify="left",
    )
    delta_legacy_scope_label.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 4))
    delta_legacy_scope_label.grid_remove()

    delta_include_media_check = ttk.Checkbutton(
        delta_options,
        text="Include A/V (.awb / .usm)",
        variable=delta_include_media_var,
    )
    delta_include_media_check.grid(row=1, column=0, sticky="w", pady=2)
    btn_run_delta = ttk.Button(
        delta_options,
        text="Run Delta Update",
        style="Primary.TButton",
        command=on_run_delta,
    )
    btn_run_delta.grid(row=1, column=1, sticky="e", pady=2)

    delta_options_hint_label = ttk.Label(
        delta_options,
        text=(
            "Configure Include A/V, Filter by Bundle Content, and Download Options below. "
            "Delta does not use manual filename filters."
        ),
        style="Muted.TLabel",
        wraplength=520,
        justify="left",
    )
    delta_options_hint_label.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))

    bind_tooltip(
        delta_include_media_check,
        lambda _event: (
            "Also include new or changed audio (.awb) and video (.usm) manifest files in this Delta run. "
            "When Enable conversion after download is active below, Audio (.wav) and Video (.mp4) conversion "
            "options apply to these files; otherwise they are kept as raw files."
        ),
    )
    bind_tooltip(
        btn_run_delta,
        lambda _event: (
            "Run the live Delta comparison, not a static filename preset. It checks the selected Master DB "
            "source and current CDN snapshot against saved baselines, applies your Bundle Content, Include A/V, "
            "and Download Options below, exports changed Japanese DB rows, then presents the target breakdown "
            "for review and confirmation."
        ),
    )

    # ------------------------------------------------------------------
    # 2. Dedicated CDB Panel (Stage A + Phase C1/C2 Read-Only)
    # ------------------------------------------------------------------
    cdb_panel = ttk.Frame(parent)
    cdb_panel.grid(row=0, column=0, sticky="nsew")
    cdb_panel.columnconfigure(0, weight=1)

    cdb_info_banner = ttk.Label(
        cdb_panel,
        text=(
            "Stage A targets are locked to official Master Data CDB/signature manifest files. "
            "0004.cdb and detached .sig remain raw/unsupported; zero UnityPy or CDB repacking."
        ),
        style="Muted.TLabel",
        wraplength=520,
        justify="left",
    )
    cdb_info_banner.grid(row=0, column=0, sticky="ew", padx=2, pady=(0, 6))
    bind_tooltip(
        cdb_info_banner,
        lambda _e: (
            f"Locked Stage A filters — CDN Root: {CDB_CDN_PATH_FILTER} (Unity AssetBundles) | "
            f"Manifest Filter: {CDB_MANIFEST_FILTER} | "
            f"Target Pattern: {CDB_ASSETBUNDLE_FILTER}. "
            "0004.cdb and detached .sig remain raw/unsupported; zero UnityPy or CDB repacking."
        ),
    )

    cdb_dl_box = ttk.LabelFrame(cdb_panel, text="Stage A Raw Download Mode", padding=(8, 6))
    cdb_dl_box.grid(row=1, column=0, sticky="ew", pady=(0, 0))
    cdb_dl_box.columnconfigure(1, weight=1)
    ttk.Label(cdb_dl_box, text="Existing File Mode:", style="Card.TLabel").grid(
        row=0, column=0, sticky="w", padx=(0, 8)
    )
    cdb_mode_combo = ttk.Combobox(
        cdb_dl_box,
        textvariable=quick_mode_var,
        state="readonly",
        values=list(_EXISTING_FILE_MODE_CHOICES),
    )
    cdb_mode_combo.grid(row=0, column=1, sticky="ew")
    cdb_mode_combo.bind("<<ComboboxSelected>>", lambda _e: on_quick_mode_changed())
    bind_tooltip(
        cdb_mode_combo,
        lambda _e: (
            "⚠️ Stage A Existing File Mode for raw CDB/.sig downloads: Skip reuses an existing file when size "
            "and MD5 match. Skip Any still verifies size and MD5 here. Redownload forces a fresh download "
            "and atomic replacement."
        ),
    )

    cdb_c12_box = ttk.LabelFrame(
        cdb_panel,
        text="Phase C1 / C2 / C3 — Read-Only 0003.cdb Inspect & Non-Story Export",
        padding=(8, 6),
    )
    cdb_c12_box.grid(row=2, column=0, sticky="ew", pady=(6, 0))
    cdb_c12_box.columnconfigure(1, weight=1)

    cdb_decode_sqlite_var = tk.BooleanVar(value=False)
    cdb_output_sqlite_var = tk.StringVar(value="")
    cdb_output_sqlite_hint_var = tk.StringVar(
        value="Default when blank: ./a/masterdata_master_0003.sqlite"
    )
    cdb_export_nonstory_var = tk.BooleanVar(value=False)
    cdb_category_vars: dict[str, tk.BooleanVar] = {
        cat: tk.BooleanVar(value=True) for cat, _label in CDB_EXPORT_CATEGORY_LABELS
    }
    cdb_export_format_var = tk.StringVar(value="csv")
    cdb_export_scope_var = tk.StringVar(value=cdb_export_scope_label("tier1"))
    cdb_export_dir_var = tk.StringVar(value="")
    cdb_export_dir_hint_var = tk.StringVar(
        value=(
            "Default when blank: ./cdb_nonstory_export "
            "(auto-uses run_YYYYMMDD_HHMMSS only when target export/provenance files exist with Overwrite off; "
            "explicit custom folder with Overwrite off fails safely instead)"
        )
    )
    cdb_skip_signature_var = tk.BooleanVar(value=False)
    cdb_overwrite_var = tk.BooleanVar(value=False)
    cdb_cert_path_var = tk.StringVar(value="")
    cdb_tally_path_var = tk.StringVar(value="")
    cdb_local_input_var = tk.StringVar(value="")

    cdb_decode_sqlite_check = ttk.Checkbutton(
        cdb_c12_box,
        text="Decode 0003.cdb -> SQLite (read-only)",
        variable=cdb_decode_sqlite_var,
    )
    cdb_decode_sqlite_check.grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 3))

    ttk.Label(cdb_c12_box, text="Output SQLite (--cdb-output):", style="Card.TLabel").grid(
        row=1, column=0, sticky="w", padx=(16, 6), pady=2
    )
    cdb_output_sqlite_entry = ttk.Entry(cdb_c12_box, textvariable=cdb_output_sqlite_var)
    cdb_output_sqlite_entry.grid(row=1, column=1, sticky="ew", pady=2)
    cdb_output_sqlite_browse_btn = ttk.Button(
        cdb_c12_box,
        text="Browse...",
        command=lambda: _browse_save_sqlite(cdb_output_sqlite_var),
    )
    cdb_output_sqlite_browse_btn.grid(row=1, column=2, padx=(6, 0), pady=2)

    cdb_output_sqlite_hint_label = ttk.Label(
        cdb_c12_box,
        textvariable=cdb_output_sqlite_hint_var,
        style="Muted.TLabel",
        wraplength=460,
        justify="left",
    )
    cdb_output_sqlite_hint_label.grid(
        row=2, column=0, columnspan=3, sticky="ew", padx=(16, 0), pady=(0, 2)
    )

    cdb_export_nonstory_check = ttk.Checkbutton(
        cdb_c12_box,
        text="Export Non-Story Text (12 CDB Categories)",
        variable=cdb_export_nonstory_var,
    )
    cdb_export_nonstory_check.grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 3))

    cdb_cat_row = ttk.Frame(cdb_c12_box, style="Card.TFrame")
    cdb_cat_row.grid(row=4, column=0, columnspan=3, sticky="ew", padx=(16, 0), pady=2)

    def _set_cdb_categories(mode: str) -> None:
        select_all = mode == "all"
        for var in cdb_category_vars.values():
            var.set(select_all)

    cdb_cat_toggle_bar = ttk.Frame(cdb_cat_row, style="Card.TFrame")
    cdb_cat_toggle_bar.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 3))
    btn_cdb_cat_all = ttk.Button(
        cdb_cat_toggle_bar,
        text="Select All",
        width=10,
        command=lambda: _set_cdb_categories("all"),
    )
    btn_cdb_cat_all.grid(row=0, column=0, padx=(0, 4))
    btn_cdb_cat_none = ttk.Button(
        cdb_cat_toggle_bar,
        text="None",
        width=7,
        command=lambda: _set_cdb_categories("none"),
    )
    btn_cdb_cat_none.grid(row=0, column=1)
    cdb_category_toggle_buttons = (btn_cdb_cat_all, btn_cdb_cat_none)

    cdb_category_checks: dict[str, ttk.Checkbutton] = {}
    for col_idx in range(4):
        cdb_cat_row.columnconfigure(col_idx, weight=1)
    for idx, (cat_key, cat_label) in enumerate(CDB_EXPORT_CATEGORY_LABELS):
        grid_row = 1 + (idx // 4)
        grid_col = idx % 4
        chk = ttk.Checkbutton(
            cdb_cat_row,
            text=cat_label,
            variable=cdb_category_vars[cat_key],
        )
        chk.grid(row=grid_row, column=grid_col, sticky="w", padx=(0, 8), pady=1)
        cdb_category_checks[cat_key] = chk
        bind_tooltip(
            chk,
            lambda _e, tip=_CDB_CATEGORY_TOOLTIPS[cat_key]: tip,
        )

    ttk.Label(cdb_c12_box, text="Export Format:", style="Card.TLabel").grid(
        row=5, column=0, sticky="w", padx=(16, 6), pady=2
    )
    cdb_format_scope_row = ttk.Frame(cdb_c12_box, style="Card.TFrame")
    cdb_format_scope_row.grid(row=5, column=1, columnspan=2, sticky="ew", pady=2)
    cdb_format_scope_row.columnconfigure(2, weight=1)
    cdb_export_format_combo = ttk.Combobox(
        cdb_format_scope_row,
        textvariable=cdb_export_format_var,
        state="readonly",
        values=("csv", "tsv", "json", "all"),
        width=8,
    )
    cdb_export_format_combo.grid(row=0, column=0, sticky="w")
    ttk.Label(cdb_format_scope_row, text="Scope:", style="Card.TLabel").grid(
        row=0, column=1, sticky="w", padx=(10, 4)
    )
    cdb_export_scope_combo = ttk.Combobox(
        cdb_format_scope_row,
        textvariable=cdb_export_scope_var,
        state="readonly",
        values=tuple(label for _code, label in CDB_EXPORT_SCOPE_CHOICES),
        width=28,
    )
    cdb_export_scope_combo.grid(row=0, column=2, sticky="ew")

    ttk.Label(cdb_c12_box, text="Export Directory:", style="Card.TLabel").grid(
        row=6, column=0, sticky="w", padx=(16, 6), pady=2
    )
    cdb_export_dir_entry = ttk.Entry(cdb_c12_box, textvariable=cdb_export_dir_var)
    cdb_export_dir_entry.grid(row=6, column=1, sticky="ew", pady=2)
    cdb_export_dir_browse_btn = ttk.Button(
        cdb_c12_box,
        text="Browse...",
        command=lambda: _browse_directory(
            cdb_export_dir_var, "Select Export Directory for Non-Story CDB Text"
        ),
    )
    cdb_export_dir_browse_btn.grid(row=6, column=2, padx=(6, 0), pady=2)

    cdb_export_dir_hint_label = ttk.Label(
        cdb_c12_box,
        textvariable=cdb_export_dir_hint_var,
        style="Muted.TLabel",
        wraplength=460,
        justify="left",
    )
    cdb_export_dir_hint_label.grid(
        row=7, column=0, columnspan=3, sticky="ew", padx=(16, 0), pady=(0, 2)
    )

    cdb_skip_signature_check = ttk.Checkbutton(
        cdb_c12_box,
        text="Skip RSA signature verification (partial outcome)",
        variable=cdb_skip_signature_var,
    )
    cdb_skip_signature_check.grid(row=8, column=0, columnspan=3, sticky="w", pady=(6, 2))

    ttk.Label(cdb_c12_box, text="472-byte Cert:", style="Card.TLabel").grid(
        row=9, column=0, sticky="w", padx=(16, 6), pady=2
    )
    cdb_cert_entry = ttk.Entry(cdb_c12_box, textvariable=cdb_cert_path_var)
    cdb_cert_entry.grid(row=9, column=1, sticky="ew", pady=2)
    cdb_cert_browse_btn = ttk.Button(
        cdb_c12_box,
        text="Browse...",
        command=lambda: _browse_open_file(
            cdb_cert_path_var,
            "Select 472-byte Coneshell V3 Certificate",
            [("Certificate / Binary", "*.bin *.cert *.der *.*"), ("All files", "*.*")],
        ),
    )
    cdb_cert_browse_btn.grid(row=9, column=2, padx=(6, 0), pady=2)

    ttk.Label(cdb_c12_box, text="524-byte Tally:", style="Card.TLabel").grid(
        row=10, column=0, sticky="w", padx=(16, 6), pady=2
    )
    cdb_tally_entry = ttk.Entry(cdb_c12_box, textvariable=cdb_tally_path_var)
    cdb_tally_entry.grid(row=10, column=1, sticky="ew", pady=2)
    cdb_tally_browse_btn = ttk.Button(
        cdb_c12_box,
        text="Browse...",
        command=lambda: _browse_open_file(
            cdb_tally_path_var,
            "Select 524-byte Coneshell V3 Tally",
            [("Tally / Binary", "*.bin *.tally *.*"), ("All files", "*.*")],
        ),
    )
    cdb_tally_browse_btn.grid(row=10, column=2, padx=(6, 0), pady=2)

    ttk.Label(cdb_c12_box, text="Local 0003.cdb:", style="Card.TLabel").grid(
        row=11, column=0, sticky="w", padx=(0, 6), pady=(6, 2)
    )
    cdb_local_input_entry = ttk.Entry(cdb_c12_box, textvariable=cdb_local_input_var)
    cdb_local_input_entry.grid(row=11, column=1, sticky="ew", pady=(6, 2))
    cdb_local_input_browse_btn = ttk.Button(
        cdb_c12_box,
        text="Browse...",
        command=lambda: _browse_open_file(
            cdb_local_input_var,
            "Select Local masterdata_master_0003.cdb",
            [("Coneshell V3 CDB", "*.cdb"), ("All files", "*.*")],
        ),
    )
    cdb_local_input_browse_btn.grid(row=11, column=2, padx=(6, 0), pady=(6, 2))

    cdb_overwrite_check = ttk.Checkbutton(
        cdb_c12_box,
        text="Allow overwriting existing SQLite / export files",
        variable=cdb_overwrite_var,
    )
    cdb_overwrite_check.grid(row=12, column=0, columnspan=3, sticky="w", pady=(6, 2))

    btn_cdb_local_run = ttk.Button(
        cdb_c12_box,
        text="Decode / Export 0003.cdb Now",
        style="Primary.TButton",
        command=on_run_cdb_local,
    )
    btn_cdb_local_run.grid(row=13, column=0, columnspan=3, sticky="w", pady=(8, 0))

    bind_tooltip(
        cdb_overwrite_check,
        lambda _e: (
            "⚠️ Disabled by default to prevent overwriting an existing decoded SQLite database, "
            "non-Story export files, or provenance JSON."
        ),
    )

    bind_tooltip(
        cdb_decode_sqlite_check,
        lambda _e: (
            "Read-only decode of Coneshell V3 masterdata_master_0003.cdb into a validated SQLite "
            "file via src/coneshell_v3.py. Raw .cdb bytes are never modified."
        ),
    )
    bind_tooltip(
        cdb_export_nonstory_check,
        lambda _e: (
            "Extract non-Story text from decoded 0003.cdb using cryptographic anchor fingerprinting "
            "(Homescreen, Guildhouse, Skill, Monster, Item, Equipment, EX Equipment, "
            "Furniture, Caravan, Profile / UI, Talent / Knight, Abyss / Deep) "
            "into formula-hardened CSV/TSV/JSON."
        ),
    )
    bind_tooltip(
        cdb_skip_signature_check,
        lambda _e: (
            "⚠️ Explicitly bypass RSA-2048 publisher signature verification when no 472-byte cert or "
            "524-byte tally is provided. Produces a 'partial' outcome."
        ),
    )
    bind_tooltip(
        btn_cdb_local_run,
        lambda _e: (
            "Run read-only C1/C2/C3/M-04A inspection, decode, and non-Story export across all 12 "
            "categories on an already-downloaded masterdata_master_0003.cdb in a background thread "
            "without blocking the GUI."
        ),
    )
    bind_tooltip(
        cdb_output_sqlite_entry,
        lambda _e: (
            "Optional path for the read-only decoded 0003.cdb SQLite database (--cdb-output). "
            "Leave blank to use the default path shown below. Raw .cdb bytes are never altered."
        ),
    )
    bind_tooltip(
        cdb_output_sqlite_browse_btn,
        lambda _e: (
            "Choose where to save the read-only decoded 0003.cdb SQLite file (--cdb-output). "
            "Leave the field blank to use the default path."
        ),
    )
    bind_tooltip(
        btn_cdb_cat_all,
        lambda _e: "Select all 12 non-Story CDB export-category checkboxes.",
    )
    bind_tooltip(
        btn_cdb_cat_none,
        lambda _e: (
            "Clear all export-category checkboxes without changing the CDB source, "
            "Stage A download filters, or backend capability."
        ),
    )
    bind_tooltip(
        cdb_export_format_combo,
        lambda _e: (
            "Output format for Phase C2/C3 non-Story CDB export: csv, tsv, json, or all "
            "(writes all three formats). Exported scalars are formula-hardened."
        ),
    )
    bind_tooltip(
        cdb_export_scope_combo,
        lambda _e: (
            "Choose CDB text extraction scope: Tier 1 Curated (12 named categories), "
            "Tier 1 + Unmapped JP (adds unmapped_jp + cdb_jp_coverage.json for 100% JP coverage), "
            "or All JP Text Only (anchor-free all_jp + cdb_jp_coverage.json without Tier 1 categories)."
        ),
    )
    bind_tooltip(
        cdb_export_dir_entry,
        lambda _e: (
            "Optional custom Export Directory for non-Story CDB text. Leave blank to use Settings Output Folder "
            "(<output_dir>/cdb_nonstory_export): when Overwrite is unchecked, a fresh run_YYYYMMDD_HHMMSS "
            "subfolder is created automatically only when a requested category output file or "
            "cdb_text_export_provenance.json already exists (unrelated files do not trigger it). "
            "An explicit custom folder with Overwrite unchecked fails safely rather than overwriting existing "
            "export files (no auto run_* subfolder)."
        ),
    )
    bind_tooltip(
        cdb_export_dir_browse_btn,
        lambda _e: (
            "Pick a custom Export Directory for non-Story CDB text. With Overwrite unchecked, an explicit "
            "custom folder fails safely instead of overwriting existing export files (no auto run_* subfolder); "
            "leave the field blank to use Settings Output Folder (<output_dir>/cdb_nonstory_export) with "
            "automatic run_YYYYMMDD_HHMMSS collision handling."
        ),
    )
    bind_tooltip(
        cdb_cert_entry,
        lambda _e: (
            "Optional path to a 472-byte Coneshell V3 RSA-2048 certificate file used when signature "
            "verification is enabled (supply either a 472-byte certificate or a 524-byte tally, not both)."
        ),
    )
    bind_tooltip(
        cdb_cert_browse_btn,
        lambda _e: (
            "Pick a 472-byte Coneshell V3 RSA-2048 certificate file (.bin/.cert/.der) for 0003.cdb "
            "signature verification (use either a 472-byte certificate or a 524-byte tally, not both)."
        ),
    )
    bind_tooltip(
        cdb_tally_entry,
        lambda _e: (
            "Optional path to a 524-byte Coneshell V3 tally file (embeds the certificate) used as an "
            "alternative to the 472-byte certificate when signature verification is enabled — do not "
            "supply both."
        ),
    )
    bind_tooltip(
        cdb_tally_browse_btn,
        lambda _e: (
            "Pick a 524-byte Coneshell V3 tally file (.bin/.tally) for 0003.cdb signature verification. "
            "The tally embeds the certificate as an alternative to the 472-byte certificate — do not "
            "supply both."
        ),
    )
    bind_tooltip(
        cdb_local_input_entry,
        lambda _e: (
            "Optional path to a local masterdata_master_0003.cdb file for offline Decode / Export "
            "without downloading. Leave blank to use the Stage A 0003.cdb under your Output Folder."
        ),
    )
    bind_tooltip(
        cdb_local_input_browse_btn,
        lambda _e: (
            "Pick a local masterdata_master_0003.cdb file to decode or export offline without "
            "downloading from the CDN."
        ),
    )

    # ------------------------------------------------------------------
    # 3. Standard Panel (ASSET_BUNDLE, SOUND, MOVIE, CUSTOM)
    # ------------------------------------------------------------------
    standard_panel = ttk.Frame(parent)
    standard_panel.grid(row=0, column=0, sticky="nsew")
    standard_panel.columnconfigure(0, weight=1)

    def _badge(parent: ttk.Frame) -> tk.Label:
        return tk.Label(parent, padx=5, pady=2, justify="left", wraplength=180)

    queue_card = ttk.Frame(standard_panel, padding=6)
    queue_card.grid(row=0, column=0, sticky="ew")
    queue_card.columnconfigure(1, weight=1)
    queue_source_badge_label = _badge(queue_card)
    queue_source_badge_label.grid(row=0, column=0, sticky="w", padx=(0, 6))
    queue_headline_label = ttk.Label(queue_card, style="Section.TLabel", wraplength=200)
    queue_headline_label.grid(row=0, column=1, sticky="w")
    queue_detail_label = ttk.Label(queue_card, wraplength=300)
    queue_detail_label.grid(row=1, column=0, columnspan=2, sticky="w", pady=5)
    queue_version_warn_label = _badge(queue_card)
    queue_version_warn_label.grid(row=2, column=0, columnspan=2, sticky="w")
    queue_version_warn_label.grid_remove()
    actions = ttk.Frame(queue_card)
    actions.grid(row=3, column=0, columnspan=2, sticky="w", pady=4)
    btn_queue_return = ttk.Button(actions, text="Return to Explorer", command=on_queue_return)
    btn_queue_return.grid(row=0, column=0, padx=(0, 6))
    btn_queue_clear = ttk.Button(actions, text="Clear Queue", command=on_queue_clear)
    btn_queue_clear.grid(row=0, column=1)
    queue_card.grid_remove()

    queue_parked_bar = ttk.Frame(standard_panel, padding=4)
    queue_parked_bar.grid(row=0, column=0, sticky="ew")
    queue_parked_bar.columnconfigure(0, weight=1)
    queue_parked_label = ttk.Label(queue_parked_bar, wraplength=140)
    btn_queue_resume = ttk.Button(queue_parked_bar, text="Use Queue", command=on_queue_resume)
    btn_queue_parked_clear = ttk.Button(queue_parked_bar, text="Clear", command=on_queue_clear)
    queue_parked_bar.grid_remove()

    target_summary_box = ttk.LabelFrame(standard_panel, text="Active Target", padding=6)
    target_summary_box.grid(row=1, column=0, sticky="ew")
    target_summary_box.columnconfigure(0, weight=1)
    target_summary_title_label = ttk.Label(target_summary_box, style="Section.TLabel")
    target_summary_title_label.grid(row=0, column=0, sticky="w")
    target_summary_desc_label = ttk.Label(target_summary_box, style="Muted.TLabel")
    target_summary_desc_label.grid(row=1, column=0, sticky="w")
    selected_preset_notice_frame = ttk.Frame(target_summary_box)
    selected_preset_notice_frame.grid(row=2, column=0, sticky="ew", pady=(4, 0))
    selected_preset_notice_frame.columnconfigure(0, weight=1)
    selected_preset_notice_label = ttk.Label(selected_preset_notice_frame, wraplength=180)
    btn_apply_selected_preset = ttk.Button(
        selected_preset_notice_frame, text="Apply Preset", command=on_apply_selected_preset
    )
    selected_preset_notice_frame.grid_remove()

    advanced_toggle_bar = ttk.Frame(standard_panel)
    advanced_toggle_bar.grid(row=2, column=0, sticky="ew", pady=5)
    advanced_toggle_bar.columnconfigure(1, weight=1)
    btn_advanced_toggle = ttk.Button(
        advanced_toggle_bar, text="▸ Advanced Filters", command=on_toggle_advanced
    )
    advanced_badge_label = _badge(advanced_toggle_bar)
    if on_toggle_advanced:
        advanced_badge_label.bind("<Button-1>", lambda _event: on_toggle_advanced())
    advanced_drawer_frame = ttk.Frame(standard_panel)
    advanced_drawer_frame.grid(row=3, column=0, sticky="ew")
    advanced_drawer_frame.columnconfigure(0, weight=1)
    advanced_drawer_frame.grid_remove()

    bind_tooltip(btn_queue_return, lambda _: "Go back to the source tab to add more exact targets.")
    bind_tooltip(btn_queue_clear, lambda _: "⚠️ Remove queued targets without deleting downloaded files.")
    bind_tooltip(btn_queue_resume, lambda _: "Use the paused exact targets and retain your filters.")
    bind_tooltip(btn_queue_parked_clear, lambda _: "⚠️ Discard the paused queue and keep active filters.")
    bind_tooltip(btn_apply_selected_preset, lambda _: "Apply this selection to filters without downloading.")
    bind_tooltip(btn_advanced_toggle, lambda _: "Show or hide path, name and exclusion filters.")
    bind_tooltip(advanced_badge_label, lambda _: "Inspect the applied filters and any validation errors.")

    filter_box = ttk.LabelFrame(advanced_drawer_frame, text="Target Filters", padding=(6, 5))
    filter_box.grid(row=0, column=0, sticky="ew")
    filter_box.columnconfigure(1, weight=1)

    filter_header = ttk.Frame(filter_box, style="Card.TFrame")
    filter_header.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 1))
    filter_header.columnconfigure(1, weight=1)
    regex_check = ttk.Checkbutton(
        filter_header,
        text="RegEx",
        variable=literal_search_var,
        onvalue=False,
        offvalue=True,
        command=on_manual_filter_edit,
    )
    regex_check.grid(row=0, column=0, sticky="w")
    filter_status_label = tk.Label(
        filter_header,
        text="Valid filter",
        bg=colors["surface"],
        fg=colors["success"],
        font=("Segoe UI", 9, "bold"),
    )
    filter_status_label.grid(row=0, column=1, sticky="e")
    bind_tooltip(
        regex_check,
        lambda _event: (
            "Checked by default: Manifest Filter, AssetBundle Filter, and File Filter use regular expressions "
            "(for example ^story, voice_.*, or a|b). Uncheck RegEx to treat those three fields as literal text. "
            "Except is always a comma-separated, case-insensitive filename exclusion; it is not regex."
        ),
    )

    cdn_path_combo = ttk.Combobox(
        filter_box,
        textvariable=cdn_path_display_var,
        state="readonly",
        values=cdn_path_labels,
    )
    cdn_path_combo.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(1, 3))
    cdn_path_combo.bind("<<ComboboxSelected>>", lambda _event: on_manual_filter_edit())
    bind_tooltip(
        cdn_path_combo,
        lambda _event: (
            "Restrict targets by their original CDN root folder: a/ Unity bundles, v/ character voices, "
            "b/ background music, s/ sound effects, and m/ videos. The final * option includes every root. "
            "This filter is applied before download and is separate from the manifest/filename filters."
        ),
    )

    filter_help = {
        "Manifest Filter": (
            "Filters CDN manifest names before entries are searched, for example assetmanifest, "
            "soundmanifest, or movie2manifest. It does not filter filenames inside a manifest."
        ),
        "AssetBundle Filter": (
            "For AssetBundle manifests, matches .unity3d bundle filenames before download. "
            "It is not a content-type filter: a .unity3d file is a container and may hold mixed objects."
        ),
        "File Filter": (
            "Matches downloadable .awb/.usm filenames before download. For Unity AssetBundles, "
            "it matches indexed/inspected Unity object names after the bundle is local; it cannot "
            "select a specific object without downloading its containing bundle."
        ),
    }
    manifest_filter_label = ttk.Label(filter_box, text="Manifest Filter", style="Section.TLabel")
    manifest_filter_label.grid(row=2, column=0, sticky="w", pady=2, padx=(0, 8))
    manifest_filter_entry = ttk.Entry(filter_box, textvariable=manifest_filter_var)
    manifest_filter_entry.grid(row=2, column=1, sticky="ew", pady=2)

    bundle_filter_label = ttk.Label(filter_box, text="AssetBundle Filter", style="Section.TLabel")
    bundle_filter_label.grid(row=3, column=0, sticky="w", pady=2, padx=(0, 8))
    bundle_filter_entry = ttk.Entry(filter_box, textvariable=bundle_filter_var)
    bundle_filter_entry.grid(row=3, column=1, sticky="ew", pady=2)

    file_filter_label = ttk.Label(filter_box, text="File Filter", style="Section.TLabel")
    file_filter_label.grid(row=4, column=0, sticky="w", pady=2, padx=(0, 8))
    file_filter_entry = ttk.Entry(filter_box, textvariable=file_filter_var)
    file_filter_entry.grid(row=4, column=1, sticky="ew", pady=2)

    for lbl_text, lbl_widget, entry_widget, var in (
        ("Manifest Filter", manifest_filter_label, manifest_filter_entry, manifest_filter_var),
        ("AssetBundle Filter", bundle_filter_label, bundle_filter_entry, bundle_filter_var),
        ("File Filter", file_filter_label, file_filter_entry, file_filter_var),
    ):
        bind_tooltip(lbl_widget, lambda _event, value=filter_help[lbl_text]: value)
        bind_tooltip(entry_widget, lambda _event, value=filter_help[lbl_text]: value)
        var.trace_add("write", lambda *_: on_manual_filter_edit())

    filter_scope_label = ttk.Label(filter_box, textvariable=filter_scope_var, style="Muted.TLabel")
    filter_scope_label.grid(row=5, column=0, columnspan=2, sticky="w")
    except_box = ttk.LabelFrame(advanced_drawer_frame, text="Exclude Download Targets", padding=(6, 4))
    except_box.grid(row=1, column=0, sticky="ew", pady=(4, 0))
    except_box.columnconfigure(1, weight=1)
    ttk.Label(except_box, text="Skip names containing:", style="Card.TLabel").grid(
        row=0, column=0, sticky="w", padx=(0, 8)
    )
    except_filter_entry = ttk.Entry(except_box, textvariable=except_filter_var)
    except_filter_entry.grid(row=0, column=1, sticky="ew")
    bind_tooltip(
        except_filter_entry,
        lambda _event: (
            "Exclude downloadable targets whose filename contains any of these comma-separated keywords. "
            "Matching is case-insensitive. This is a filename exclusion, not a content/object-type filter."
        ),
    )
    except_filter_var.trace_add("write", lambda *_: (on_except_filter_edit or on_validate_filters)())

    content_box = ttk.LabelFrame(parent, text="Filter by Bundle Content", padding=(6, 4))
    content_box.grid(row=1, column=0, sticky="ew", pady=(6, 0))
    content_box.columnconfigure(1, weight=1)
    asset_content_profile_var = tk.StringVar()
    asset_content_profile_options = dict(bundle_content_options)
    ttk.Label(content_box, text="Include bundles containing:", style="Card.TLabel").grid(
        row=0, column=0, sticky="w", padx=(0, 8), pady=4
    )
    asset_content_profile_combo = ttk.Combobox(
        content_box,
        textvariable=asset_content_profile_var,
        state="readonly",
        values=list(asset_content_profile_options),
        width=24,
    )
    asset_content_profile_combo.grid(row=0, column=1, sticky="ew", padx=(0, 8), pady=4)
    bind_tooltip(
        asset_content_profile_combo,
        lambda _event: (
            "This is a post-download content-selection step, not a filename filter. A .unity3d file is a "
            "container, so the bundle must be downloaded before its objects can be inspected. When conversion "
            "is enabled, only supported matching objects are extracted. An unindexed bundle may need one initial "
            "download and scan before the local content index can recognise it."
        ),
    )
    asset_content_profile_combo.bind(
        "<<ComboboxSelected>>", lambda _e: on_content_profile_changed()
    )

    skip_unindexed_content_var = tk.BooleanVar(value=False)
    skip_unindexed_content_check = ttk.Checkbutton(
        content_box,
        text="Strict cache-only: skip bundles not indexed yet (may miss new content)",
        variable=skip_unindexed_content_var,
        command=on_content_profile_changed,
    )
    skip_unindexed_content_check.grid(row=1, column=0, columnspan=2, sticky="w", pady=(4, 0))
    bind_tooltip(
        skip_unindexed_content_check,
        lambda _event: (
            "Only consider bundles already present in the local content index. This can skip unindexed "
            "bundles before download, but may miss genuinely new targets until you perform a normal scan. "
            "Without this strict option, content filtering inspects a bundle after it has been downloaded."
        ),
    )

    run_box = ttk.LabelFrame(parent, text="Download Options", padding=(6, 5))
    run_box.grid(row=2, column=0, sticky="ew", pady=(6, 0))
    run_box.columnconfigure(1, weight=1)
    ttk.Label(run_box, text="Existing File Mode:", style="Card.TLabel").grid(
        row=0, column=0, sticky="w", padx=(0, 8)
    )
    quick_mode_combo = ttk.Combobox(
        run_box,
        textvariable=quick_mode_var,
        state="readonly",
        values=list(_EXISTING_FILE_MODE_CHOICES),
    )
    quick_mode_combo.grid(row=0, column=1, sticky="ew")
    quick_mode_combo.bind("<<ComboboxSelected>>", lambda _e: on_quick_mode_changed())
    bind_tooltip(
        quick_mode_combo,
        lambda _event: (
            "⚠️ Skip reuses an existing file only when the expected size (and AssetBundle content MD5) "
            "matches. Skip Any reuses any non-empty existing file without verifying its contents. "
            "Redownload fetches again and atomically replaces the destination only after the new file passes checks."
        ),
    )

    quick_enable_conv_var = tk.BooleanVar(value=False)
    quick_enable_conv_check = ttk.Checkbutton(
        run_box,
        text="Enable conversion after download (disable to keep raw files only)",
        variable=quick_enable_conv_var,
        command=on_quick_conv_toggled,
    )
    quick_enable_conv_check.grid(row=1, column=0, columnspan=2, sticky="w", pady=(5, 3))
    bind_tooltip(
        quick_enable_conv_check,
        lambda _event: (
            "Run the enabled extractors/converters after a raw file downloads. Turn this off to keep "
            "the original verified files only. Conversion failures are tracked separately and do not "
            "discard a valid raw download."
        ),
    )

    sub_conv = ttk.Frame(run_box, style="Card.TFrame")
    sub_conv.grid(row=2, column=0, columnspan=2, sticky="ew", padx=(18, 0))
    for col in range(3):
        sub_conv.columnconfigure(col, weight=1)

    quick_conv_img = tk.BooleanVar(value=True)
    quick_conv_story = tk.BooleanVar(value=True)
    quick_conv_text = tk.BooleanVar(value=True)
    quick_conv_spine = tk.BooleanVar(value=False)
    quick_conv_audio = tk.BooleanVar(value=False)
    quick_conv_video = tk.BooleanVar(value=False)

    field_var_labels = (
        ("convert_images", "Images (.png/.webp)", quick_conv_img),
        ("convert_storydata", "Storydata (.json)", quick_conv_story),
        ("convert_text", "TextAssets (.txt)", quick_conv_text),
        ("convert_spine", "Spine (.cysp/.skel)", quick_conv_spine),
        ("convert_audio", "Audio (.wav)", quick_conv_audio),
        ("convert_video", "Video (.mp4)", quick_conv_video),
    )
    quick_conv_checks: list[ttk.Checkbutton] = []
    quick_conv_checks_by_field: dict[str, ttk.Checkbutton] = {}
    for index, (field_name, label, var) in enumerate(field_var_labels):
        cb = ttk.Checkbutton(
            sub_conv,
            text=label,
            variable=var,
            command=on_push_quick_settings,
        )
        cb.grid(row=index // 3, column=index % 3, sticky="w", padx=(0, 10), pady=2)
        quick_conv_checks.append(cb)
        quick_conv_checks_by_field[field_name] = cb
        bind_tooltip(cb, lambda _event, text=_QUICK_CONV_TOOLTIPS[field_name]: text)

    quick_flatten_output_var = tk.BooleanVar(value=False)
    quick_prefix_filenames_var = tk.BooleanVar(value=False)

    def _handle_flatten_click() -> None:
        if on_flatten_toggled is not None:
            on_flatten_toggled()
        else:
            if quick_flatten_output_var.get() and not quick_prefix_filenames_var.get():
                quick_prefix_filenames_var.set(True)
            on_push_quick_settings()

    quick_flatten_output_check = ttk.Checkbutton(
        run_box,
        text="Flatten extracted output folders",
        variable=quick_flatten_output_var,
        command=_handle_flatten_click,
    )
    quick_flatten_output_check.grid(
        row=3, column=0, columnspan=2, sticky="w", pady=(6, 1)
    )
    quick_flatten_warn_label = tk.Label(
        run_box,
        text=(
            "Warning: Alters the canonical Unity/CDN derivative folder tree "
            "(raw .unity3d/.awb/.usm files remain canonical)."
        ),
        bg=colors.get("surface", "#FFFFFF"),
        fg=colors.get("gold", "#9A6700"),
        font=("Segoe UI", 8),
        wraplength=480,
        justify="left",
        anchor="w",
        pady=1,
    )
    quick_flatten_warn_label.grid(
        row=4, column=0, columnspan=2, sticky="ew", padx=(18, 0), pady=(0, 2)
    )
    quick_prefix_filenames_check = ttk.Checkbutton(
        run_box,
        text="Prefix extracted filenames with bundle/folder name",
        variable=quick_prefix_filenames_var,
        command=on_push_quick_settings,
    )
    quick_prefix_filenames_check.grid(
        row=5, column=0, columnspan=2, sticky="w", pady=(2, 0)
    )
    quick_delete_raw_var = tk.BooleanVar(value=False)
    quick_delete_raw_check = ttk.Checkbutton(
        run_box, text="Delete raw file after conversion",
        variable=quick_delete_raw_var, state="disabled",
    )
    quick_delete_raw_check.grid(row=6, column=0, columnspan=2, sticky="w", pady=(4, 0))
    bind_tooltip(
        quick_delete_raw_check,
        lambda _: (
            "⚠️ Permanently removes newly downloaded originals after verified conversion "
            "on this standard run only. Keep this off to retain source files. "
            "Download Queue always keeps originals."
        ),
    )
    bind_tooltip(
        quick_flatten_output_check,
        lambda _event: (
            "Write converted/extracted derivatives (.png, .webp, .wav, .mp4, .json, .txt, .skel) "
            "directly into the root output folder instead of nested container subdirectories. "
            "Raw CDN files (.unity3d, .awb, .usm, .cdb, .sig), Skip checks, Delta, and Inventory "
            "stay canonical."
        ),
    )
    bind_tooltip(
        quick_prefix_filenames_check,
        lambda _event: (
            "Prepend <bundle_stem>__ to extracted derivative filenames to avoid collisions when "
            "flattening or organizing outputs. Uncheck if you prefer bare filenames with hash "
            "disambiguation only on collision."
        ),
    )

    widgets = DownloadRightPanelWidgets(
        host=parent,
        delta_panel=delta_panel,
        cdb_panel=cdb_panel,
        standard_panel=standard_panel,
        queue_card=queue_card,
        queue_source_badge_label=queue_source_badge_label,
        queue_headline_label=queue_headline_label,
        queue_detail_label=queue_detail_label,
        queue_version_warn_label=queue_version_warn_label,
        btn_queue_return=btn_queue_return,
        btn_queue_clear=btn_queue_clear,
        queue_parked_bar=queue_parked_bar,
        queue_parked_label=queue_parked_label,
        btn_queue_resume=btn_queue_resume,
        btn_queue_parked_clear=btn_queue_parked_clear,
        target_summary_box=target_summary_box,
        target_summary_title_label=target_summary_title_label,
        target_summary_desc_label=target_summary_desc_label,
        selected_preset_notice_frame=selected_preset_notice_frame,
        selected_preset_notice_label=selected_preset_notice_label,
        btn_apply_selected_preset=btn_apply_selected_preset,
        advanced_toggle_bar=advanced_toggle_bar,
        btn_advanced_toggle=btn_advanced_toggle,
        advanced_badge_label=advanced_badge_label,
        advanced_drawer_frame=advanced_drawer_frame,
        filter_scope_label=filter_scope_label,
        delta_baseline_status_var=delta_baseline_status_var,
        delta_scope_var=delta_scope_var,
        delta_legacy_scope_var=delta_legacy_scope_var,
        delta_legacy_scope_label=delta_legacy_scope_label,
        delta_include_media_var=delta_include_media_var,
        delta_include_media_check=delta_include_media_check,
        btn_run_delta=btn_run_delta,
        cdb_mode_combo=cdb_mode_combo,
        cdb_decode_sqlite_var=cdb_decode_sqlite_var,
        cdb_decode_sqlite_check=cdb_decode_sqlite_check,
        cdb_output_sqlite_var=cdb_output_sqlite_var,
        cdb_output_sqlite_entry=cdb_output_sqlite_entry,
        cdb_output_sqlite_browse_btn=cdb_output_sqlite_browse_btn,
        cdb_output_sqlite_hint_var=cdb_output_sqlite_hint_var,
        cdb_output_sqlite_hint_label=cdb_output_sqlite_hint_label,
        cdb_export_nonstory_var=cdb_export_nonstory_var,
        cdb_export_nonstory_check=cdb_export_nonstory_check,
        cdb_category_vars=cdb_category_vars,
        cdb_category_checks=cdb_category_checks,
        cdb_export_format_var=cdb_export_format_var,
        cdb_export_format_combo=cdb_export_format_combo,
        cdb_export_dir_var=cdb_export_dir_var,
        cdb_export_dir_entry=cdb_export_dir_entry,
        cdb_export_dir_browse_btn=cdb_export_dir_browse_btn,
        cdb_export_dir_hint_var=cdb_export_dir_hint_var,
        cdb_export_dir_hint_label=cdb_export_dir_hint_label,
        cdb_skip_signature_var=cdb_skip_signature_var,
        cdb_skip_signature_check=cdb_skip_signature_check,
        cdb_overwrite_var=cdb_overwrite_var,
        cdb_overwrite_check=cdb_overwrite_check,
        cdb_cert_path_var=cdb_cert_path_var,
        cdb_cert_entry=cdb_cert_entry,
        cdb_cert_browse_btn=cdb_cert_browse_btn,
        cdb_tally_path_var=cdb_tally_path_var,
        cdb_tally_entry=cdb_tally_entry,
        cdb_tally_browse_btn=cdb_tally_browse_btn,
        cdb_local_input_var=cdb_local_input_var,
        cdb_local_input_entry=cdb_local_input_entry,
        cdb_local_input_browse_btn=cdb_local_input_browse_btn,
        btn_cdb_local_run=btn_cdb_local_run,
        filter_box=filter_box,
        except_box=except_box,
        content_box=content_box,
        run_box=run_box,
        regex_check=regex_check,
        filter_status_label=filter_status_label,
        cdn_path_display_var=cdn_path_display_var,
        cdn_path_combo=cdn_path_combo,
        manifest_filter_var=manifest_filter_var,
        bundle_filter_var=bundle_filter_var,
        file_filter_var=file_filter_var,
        except_filter_var=except_filter_var,
        literal_search_var=literal_search_var,
        filter_scope_var=filter_scope_var,
        manifest_filter_label=manifest_filter_label,
        manifest_filter_entry=manifest_filter_entry,
        bundle_filter_label=bundle_filter_label,
        bundle_filter_entry=bundle_filter_entry,
        file_filter_label=file_filter_label,
        file_filter_entry=file_filter_entry,
        except_filter_entry=except_filter_entry,
        asset_content_profile_var=asset_content_profile_var,
        asset_content_profile_options=asset_content_profile_options,
        asset_content_profile_combo=asset_content_profile_combo,
        skip_unindexed_content_var=skip_unindexed_content_var,
        skip_unindexed_content_check=skip_unindexed_content_check,
        quick_mode_var=quick_mode_var,
        quick_mode_combo=quick_mode_combo,
        quick_enable_conv_var=quick_enable_conv_var,
        quick_enable_conv_check=quick_enable_conv_check,
        quick_delete_raw_var=quick_delete_raw_var,
        quick_delete_raw_check=quick_delete_raw_check,
        sub_conv=sub_conv,
        quick_conv_img=quick_conv_img,
        quick_conv_story=quick_conv_story,
        quick_conv_text=quick_conv_text,
        quick_conv_spine=quick_conv_spine,
        quick_conv_audio=quick_conv_audio,
        quick_conv_video=quick_conv_video,
        quick_conv_checks=quick_conv_checks,
        quick_conv_checks_by_field=quick_conv_checks_by_field,
        quick_flatten_output_var=quick_flatten_output_var,
        quick_flatten_output_check=quick_flatten_output_check,
        quick_flatten_warn_label=quick_flatten_warn_label,
        quick_prefix_filenames_var=quick_prefix_filenames_var,
        quick_prefix_filenames_check=quick_prefix_filenames_check,
        cdb_category_toggle_buttons=cdb_category_toggle_buttons,
        cdb_export_scope_var=cdb_export_scope_var,
        cdb_export_scope_combo=cdb_export_scope_combo,
        cdb_info_banner=cdb_info_banner,
        delta_info_label=delta_info_label,
        delta_baseline_status_label=delta_baseline_status_label,
        delta_options_hint_label=delta_options_hint_label,
    )

    cdb_decode_sqlite_check.configure(command=widgets.sync_cdb_option_states)
    cdb_export_nonstory_check.configure(command=widgets.sync_cdb_option_states)
    cdb_skip_signature_check.configure(command=widgets.sync_cdb_option_states)
    cdb_export_scope_combo.bind(
        "<<ComboboxSelected>>",
        lambda _event: widgets.sync_cdb_option_states(),
    )
    cdb_export_scope_var.trace_add(
        "write",
        lambda *_args: widgets.sync_cdb_option_states(),
    )
    cdb_local_input_var.trace_add(
        "write",
        lambda *_args: widgets.update_cdb_default_path_hints(widgets._cdb_default_output_dir),
    )
    widgets.sync_cdb_option_states()
    widgets._wrap_action_rows(480)

    return widgets
