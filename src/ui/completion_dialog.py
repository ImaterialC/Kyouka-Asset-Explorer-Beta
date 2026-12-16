"""Download completion summary dialog with bounded animated GIF playback."""
from __future__ import annotations

import random
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from typing import Any, Callable, Mapping

DEFAULT_DONE_GIF_PATH = Path(__file__).resolve().parents[2] / "assets" / "Done1.gif"
DONE_GIF_PATHS = (DEFAULT_DONE_GIF_PATH, DEFAULT_DONE_GIF_PATH.with_name("Done2.gif"))
MAX_GIF_FRAMES = 40
MAX_GIF_SIZE = (420, 200)


def compute_gif_budget(
    screen_height: int,
    *,
    has_cdb: bool = False,
    dpi_scale: float = 1.0,
) -> tuple[int, int]:
    """Return ``(max_width, max_height)`` ceiling capped for live screen height and DPI."""
    max_w, base_max_h = MAX_GIF_SIZE
    try:
        sh = max(360, int(screen_height))
    except (TypeError, ValueError):
        sh = 1080
    try:
        scale = max(1.0, float(dpi_scale))
    except (TypeError, ValueError):
        scale = 1.0
    effective_h = max(360, int(sh / scale))
    cap_h = min(base_max_h, max(120, int(effective_h * 0.25) - (40 if has_cdb else 0)))
    return (max_w, cap_h)


def format_total_download_size(size_bytes: int | None) -> str:
    mb = max(0, int(size_bytes or 0)) / (1024 * 1024)
    return f"{mb / 1024:.2f} GB" if mb > 1000 else f"{mb:.2f} MB"


def format_elapsed_duration(elapsed_seconds: float | None) -> str:
    """Format an elapsed duration in seconds into a compact English string."""
    if elapsed_seconds is None:
        return "—"
    try:
        total = max(0.0, float(elapsed_seconds))
    except (TypeError, ValueError):
        return "—"
    if round(total, 1) < 60.0:
        return f"{total:.1f}s"
    whole = int(round(total))
    minutes, secs = divmod(whole, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}h {minutes:02d}m {secs:02d}s"
    return f"{minutes}m {secs:02d}s"


def resolve_completion_output_dir(
    output_dir: Path | str | None,
    cdb_post_summary: Mapping[str, Any] | None,
) -> Path | None:
    """Resolve the best target folder for the primary Open Kyouka Output button."""
    if isinstance(cdb_post_summary, Mapping):
        outcome = str(cdb_post_summary.get("outcome", "")).strip().casefold()
        export_dir = cdb_post_summary.get("export_dir")
        if (
            bool(cdb_post_summary.get("export_nonstory", False))
            and outcome in {"complete", "partial"}
            and export_dir
        ):
            return Path(str(export_dir))
    if output_dir is None:
        return None
    raw = str(output_dir).strip()
    if not raw:
        return None
    return Path(raw)


def build_completion_header(summary: Any) -> tuple[str, str]:
    """Return ``(header_title, tone)`` from a ``DatamineSummary``-like object."""
    if bool(getattr(summary, "cancelled", False)):
        return ("Datamine Cancelled", "cancelled")

    cdb_info = getattr(summary, "cdb_post_summary", None)
    cdb_outcome = ""
    if isinstance(cdb_info, Mapping):
        cdb_outcome = str(cdb_info.get("outcome", "")).strip().casefold()

    has_failures_or_warnings = (
        int(getattr(summary, "failed_downloads", 0) or 0) > 0
        or int(getattr(summary, "failed_converts", 0) or 0) > 0
        or int(getattr(summary, "content_scan_failures", 0) or 0) > 0
        or int(getattr(summary, "asset_inventory_failures", 0) or 0) > 0
        or cdb_outcome in {"failed", "unsupported", "partial", "skipped"}
    )
    if has_failures_or_warnings:
        return ("Datamine Complete (with warnings/failures)", "warn")
    return ("Datamine Complete", "success")


class DownloadCompleteDialog:
    """Unified run-completion popup displaying a bounded animation, counts, and CDB C1/C2 truth."""

    BG = "#F6F3FB"
    SURFACE = "#FFFFFF"
    SURFACE_ALT = "#EEE9F7"
    TEXT = "#29243A"
    MUTED = "#766D89"
    ACCENT = "#9474C8"
    ACCENT_HOVER = "#805FB8"
    BORDER = "#D8CDE9"
    SUCCESS = "#438866"
    WARN = "#A87824"
    DANGER = "#B84F67"

    def __init__(
        self,
        parent: tk.Misc,
        summary: Any,
        *,
        elapsed_seconds: float | None = None,
        output_dir: Path | str | None = None,
        on_open_output: Callable[[Path | None], None] | None = None,
        on_explore_again: Callable[[], None] | None = None,
        on_close_callback: Callable[[], None] | None = None,
        gif_path: Path | None = None,
        gif_chooser: Callable[[tuple[Path, ...]], Path] = random.choice,
        grab: bool = True,
    ) -> None:
        self.parent = parent
        self.summary = summary
        self.elapsed_seconds = elapsed_seconds
        self.output_dir = output_dir
        self._on_open_output = on_open_output
        self._on_explore_again = on_explore_again
        self._on_close_callback = on_close_callback
        if gif_path is not None:
            self._gif_candidates = (Path(gif_path),)
        else:
            first = gif_chooser(DONE_GIF_PATHS)
            self._gif_candidates = (first, *(path for path in DONE_GIF_PATHS if path != first))

        self._frames: list[Any] = []
        self._frame_durations: list[int] = []
        self._frame_index = 0
        self._anim_after_id: str | None = None
        self._anim_stopped: bool = False
        self._closed: bool = False
        self._close_callback_fired: bool = False

        self.window = tk.Toplevel(parent)
        self.window.title("Datamine Summary — Kyouka Asset Explorer")
        self.window.configure(bg=self.BG)
        self.window.resizable(False, False)
        try:
            self.window.transient(parent)
        except Exception:
            pass
        try:
            from assets import apply_window_icon

            apply_window_icon(self.window)
        except Exception:
            pass

        self._build_contents()
        self._load_gif()

        self.window.protocol("WM_DELETE_WINDOW", self.close)
        self.window.bind("<Escape>", lambda _event: self.close())
        self.window.bind("<Destroy>", self._on_destroy, add="+")

        self._position_window(parent)
        if grab:
            try:
                self.window.grab_set()
            except Exception:
                pass

    def _build_contents(self) -> None:
        body = tk.Frame(self.window, bg=self.BG, padx=20, pady=16)
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(0, weight=1)
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=2)

        cdb_info = getattr(self.summary, "cdb_post_summary", None)
        self.resolved_output_path = resolve_completion_output_dir(
            self.output_dir,
            cdb_info if isinstance(cdb_info, Mapping) else None,
        )

        # Keep the actions outside rows that shrink on short screens.
        actions = tk.Frame(body, bg=self.BG)
        actions.grid(row=5, column=0, sticky="ew", pady=(4, 0))
        for column in (0, 1):
            actions.columnconfigure(column, weight=1, uniform="action")
        self.actions_frame = actions

        self.btn_open_output = ttk.Button(
            actions,
            text="Open Kyouka Output",
            style="Primary.TButton",
            command=self._handle_open_output,
        )
        self.btn_open_output.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.btn_explore_again = ttk.Button(
            actions,
            text="Explore Again",
            command=self._handle_explore_again,
        )
        self.btn_explore_again.grid(row=0, column=1, sticky="ew", padx=(6, 0))

        # Animated GIF banner area
        self.banner_frame = tk.Frame(
            body,
            bg=self.SURFACE,
            highlightthickness=1,
            highlightbackground=self.BORDER,
        )
        self.banner_frame.grid(row=0, column=0, pady=(0, 6))

        self.image_label = tk.Label(
            self.banner_frame,
            text="Kyouka Asset Explorer",
            font=("Segoe UI", 15, "bold"),
            fg=self.ACCENT,
            bg=self.SURFACE,
            padx=12,
            pady=12,
        )
        self.image_label.grid(row=0, column=0, padx=5, pady=5)

        header_text, tone = build_completion_header(self.summary)
        header_fg = {
            "success": self.SUCCESS,
            "warn": self.WARN,
            "cancelled": self.DANGER,
        }.get(tone, self.TEXT)
        self.header_text = header_text

        self.header_label = tk.Label(
            body,
            text=header_text,
            font=("Segoe UI", 14, "bold"),
            fg=header_fg,
            bg=self.BG,
            justify="center",
        )
        self.header_label.grid(row=1, column=0, sticky="ew")

        duration_str = format_elapsed_duration(self.elapsed_seconds)
        total_targets = int(getattr(self.summary, "total_targets", 0) or 0)
        subtitle_text = (
            f"Elapsed: {duration_str}  ·  Targets processed: {total_targets:,}"
            if total_targets > 0
            else f"Elapsed: {duration_str}"
        )
        filtered = int(getattr(self.summary, "content_filtered_bundles", 0) or 0)
        if filtered:
            subtitle_text += f"  ·  Content Filtered: {filtered:,}"
        self.duration_label = tk.Label(
            body, wraplength=400,
            text=subtitle_text,
            font=("Segoe UI", 9),
            fg=self.MUTED,
            bg=self.BG,
            justify="center",
        )
        self.duration_label.grid(row=2, column=0, sticky="ew", pady=(2, 6))

        # Run counters grid
        stats_box = tk.Frame(
            body,
            bg=self.SURFACE,
            highlightthickness=1,
            highlightbackground=self.BORDER,
            padx=12,
            pady=10,
        )
        stats_box.grid(row=3, column=0, sticky="ew", pady=(0, 6))

        downloaded = int(getattr(self.summary, "downloaded", 0) or 0)
        skipped = int(getattr(self.summary, "skipped", 0) or 0)
        converted = int(getattr(self.summary, "converted", 0) or 0)
        failed_dl = int(getattr(self.summary, "failed_downloads", 0) or 0)
        failed_conv = int(getattr(self.summary, "failed_converts", 0) or 0)
        size = format_total_download_size(getattr(self.summary, "downloaded_bytes", 0))
        if getattr(self.summary, "unmeasured_downloads", 0):
            size += " (incomplete)"
        counters = [
            ("Downloaded", f"{downloaded:,}", "#6C5CE7"),
            ("Converted", f"{converted:,}", "#C42C77"),
            ("Total Size", size, "#A36200"),
            ("Skipped", f"{skipped:,}", "#64748B"),
            ("Failed DL", f"{failed_dl:,}", "#C62828" if failed_dl else self.MUTED),
            ("Failed Conv", f"{failed_conv:,}", "#B45309" if failed_conv else self.MUTED),
        ]

        self.stat_labels: dict[str, tk.Label] = {}
        cols = 3
        for c in range(cols):
            stats_box.columnconfigure(c, weight=1, uniform="stat")
        for idx, (label, val_text, val_fg) in enumerate(counters):
            r, c = divmod(idx, cols)
            cell = tk.Frame(stats_box, bg=self.SURFACE, padx=6, pady=4)
            cell.grid(row=r, column=c, sticky="nsew")
            lbl_val = tk.Label(
                cell,
                text=val_text,
                font=("Segoe UI", 13, "bold"),
                fg=val_fg,
                bg=self.SURFACE,
            )
            cell.columnconfigure(0, weight=1)
            lbl_val.grid(row=0, column=0)
            lbl_key = tk.Label(
                cell,
                text=label,
                font=("Segoe UI", 8),
                fg=self.MUTED,
                bg=self.SURFACE,
            )
            lbl_key.grid(row=1, column=0)
            self.stat_labels[label] = lbl_val

        # Optional unified CDB C1/C2 post-download section
        self.cdb_section_text = ""
        self.cdb_detail_label: tk.Label | None = None
        self.cdb_detail_text: tk.Text | None = None
        if isinstance(cdb_info, Mapping):
            cdb_lines = self._format_cdb_lines(cdb_info)
            self.cdb_section_text = "\n".join(cdb_lines)
            cdb_box = tk.Frame(
                body,
                bg=self.SURFACE_ALT,
                highlightthickness=1,
                highlightbackground=self.BORDER,
                padx=12,
                pady=8,
            )
            cdb_box.grid(row=4, column=0, sticky="nsew", pady=(0, 4))
            cdb_box.columnconfigure(0, weight=1)
            cdb_box.rowconfigure(1, weight=1)
            cdb_title = tk.Label(
                cdb_box,
                text="Master Data (CDB C1/C2)",
                font=("Segoe UI", 10, "bold"),
                fg=self.TEXT,
                bg=self.SURFACE_ALT,
                anchor="w",
            )
            cdb_title.grid(row=0, column=0, sticky="ew")
            dpi_scale = self._dpi_scale()
            chars_per_line = max(32, int(60 / dpi_scale))
            visual_source_lines = self.cdb_section_text.splitlines() or [""]
            estimated_visual_lines = sum(
                max(1, (len(line) + chars_per_line - 1) // chars_per_line)
                for line in visual_source_lines
            )
            if len(visual_source_lines) > 6 or estimated_visual_lines > 6:
                cdb_text_frame = tk.Frame(cdb_box, bg=self.SURFACE_ALT)
                # The decoder has already budgeted the banner. Let the
                # scrollable viewport absorb any remaining height constraint.
                body.rowconfigure(0, weight=0)
                body.rowconfigure(4, weight=1)
                cdb_text_frame.grid(row=1, column=0, sticky="nsew", pady=(4, 0))
                cdb_text_frame.columnconfigure(0, weight=1)
                cdb_text_frame.rowconfigure(0, weight=1)
                self.cdb_detail_text = tk.Text(
                    cdb_text_frame,
                    height=6,
                    width=46,
                    wrap="word",
                    font=("Segoe UI", 9),
                    fg=self.TEXT,
                    bg=self.SURFACE_ALT,
                    relief="flat",
                    bd=0,
                    highlightthickness=0,
                    padx=0,
                    pady=0,
                )
                cdb_scroll = ttk.Scrollbar(
                    cdb_text_frame,
                    orient="vertical",
                    command=self.cdb_detail_text.yview,
                )
                self.cdb_detail_text.configure(yscrollcommand=cdb_scroll.set)
                cdb_scroll.grid(row=0, column=1, sticky="ns")
                self.cdb_detail_text.grid(row=0, column=0, sticky="nsew")
                self.cdb_detail_text.insert("1.0", self.cdb_section_text)
                self.cdb_detail_text.configure(state="disabled")
            else:
                self.cdb_detail_label = tk.Label(
                    cdb_box,
                    text=self.cdb_section_text,
                    font=("Segoe UI", 9),
                    fg=self.TEXT,
                    bg=self.SURFACE_ALT,
                    justify="left",
                    anchor="w",
                    wraplength=460,
                )
                self.cdb_detail_label.grid(row=1, column=0, sticky="ew", pady=(4, 0))

    def _dpi_scale(self) -> float:
        try:
            return max(1.0, float(self.window.winfo_fpixels("1i")) / 96.0)
        except Exception:
            return 1.0

    @staticmethod
    def _format_cdb_lines(cdb_info: Mapping[str, Any]) -> list[str]:
        outcome = str(cdb_info.get("outcome", "unknown"))
        lines = [f"Outcome: {outcome}"]
        if cdb_info.get("first_failed_stage"):
            lines.append(f"First failed stage: {cdb_info['first_failed_stage']}")
        if "reused_identical" in cdb_info or cdb_info.get("sqlite_path"):
            reused = bool(cdb_info.get("reused_identical", False))
            reused_label = "Yes (identical SHA-256)" if reused else "No"
            lines.append(f"Reused identical SQLite: {reused_label}")
        if cdb_info.get("sqlite_path"):
            lines.append(f"SQLite path: {cdb_info['sqlite_path']}")
        if cdb_info.get("export_dir"):
            lines.append(f"Export directory: {cdb_info['export_dir']}")
        by_cat = cdb_info.get("by_category") or {}
        cat_statuses = cdb_info.get("category_statuses") or {}
        if by_cat:
            cat_parts = []
            for cat, vals in by_cat.items():
                if not isinstance(vals, Mapping):
                    continue
                status = cat_statuses.get(cat) or vals.get("status")
                suffix = f" ({status})" if status and status != "resolved" else ""
                cat_parts.append(f"{cat}={int(vals.get('exported_entries', 0)):,}{suffix}")
            total_entries = int(cdb_info.get("total_exported_entries", 0) or 0)
            if cat_parts:
                lines.append(f"Exported entries ({total_entries:,} total): " + ", ".join(cat_parts))
        elif cdb_info.get("export_nonstory"):
            total_entries = int(cdb_info.get("total_exported_entries", 0) or 0)
            lines.append(f"Exported entries: {total_entries:,}")
        raw_outcome = cdb_info.get("outcome")
        m04b_ok = raw_outcome is None or str(raw_outcome) in {"complete", "partial"}
        full_jp = cdb_info.get("full_jp_extract") or {}
        if m04b_ok and isinstance(full_jp, Mapping) and full_jp:
            label = "All JP (anchor-free)" if full_jp.get("export_scope") == "full_jp" else "Residual JP (M-04B)"
            lines.append(
                f"{label}: {int(full_jp.get('canonical_tables_exported', 0)):,} tables, "
                f"{int(full_jp.get('jp_columns_exported', 0)):,} cols, "
                f"{int(full_jp.get('jp_cells_exported', 0)):,} entries "
                f"({int(full_jp.get('unique_jp_strings_by_sha256', 0)):,} unique)"
            )
        if m04b_ok and cdb_info.get("coverage_report_path"):
            lines.append(f"Coverage report: {cdb_info['coverage_report_path']}")
        warnings = cdb_info.get("warnings") or []
        if warnings:
            warning_text = "; ".join(str(w) for w in warnings[:3])
            if len(warnings) > 3:
                warning_text += f" (+{len(warnings) - 3} more)"
            lines.append("Warnings: " + warning_text)
        if cdb_info.get("message"):
            lines.append(f"Detail: {cdb_info['message']}")
        lines.append("Raw .cdb bytes were preserved untouched.")
        return lines

    def _show_static_banner(self) -> None:
        header_text, _ = build_completion_header(self.summary)
        try:
            self.image_label.configure(
                image="",
                text=header_text,
                font=("Segoe UI", 15, "bold"),
                fg=self.ACCENT,
                bg=self.SURFACE_ALT,
                padx=18,
                pady=18,
            )
        except Exception:
            pass

    def _load_gif(self) -> None:
        """Try the chosen asset first. An explicit override is never randomized."""
        for path in self._gif_candidates:
            self._gif_path = path
            if self._try_gif(path):
                return
        self._show_static_banner()

    def _try_gif(self, path: Path) -> bool:
        try:
            if not path.is_file():
                return False
            from PIL import Image, ImageSequence, ImageTk

            try:
                screen_h = int(self.window.winfo_screenheight())
            except Exception:
                screen_h = 1080
            gif_budget = compute_gif_budget(
                screen_h,
                has_cdb=bool(self.cdb_section_text),
                dpi_scale=self._dpi_scale(),
            )
            # Reserve the measured counters, actions and CDB details before
            # decoding. A tiny display can shrink the scrollable text further.
            self.window.update_idletasks()
            fixed_height = self.window.winfo_reqheight() - self.banner_frame.winfo_reqheight()
            available = screen_h - max(80, int(72 * self._dpi_scale())) - fixed_height - 16
            minimum = 80 if self.cdb_detail_text is not None else 32
            gif_budget = (gif_budget[0], min(gif_budget[1], max(minimum, available)))
            self._gif_budget = gif_budget

            decoded_frames: list[Any] = []
            durations: list[int] = []
            with Image.open(path) as img:
                n_frames = max(1, int(getattr(img, "n_frames", 1)))
                step = max(1, (n_frames + MAX_GIF_FRAMES - 1) // MAX_GIF_FRAMES)
                for idx, raw_frame in enumerate(ImageSequence.Iterator(img)):
                    if idx % step != 0:
                        continue
                    if len(decoded_frames) >= MAX_GIF_FRAMES:
                        break
                    rgba = raw_frame.convert("RGBA")
                    bg = Image.new("RGBA", rgba.size, self.SURFACE)
                    bg.alpha_composite(rgba)
                    rgb = bg.convert("RGB")
                    rgb.thumbnail(gif_budget, Image.Resampling.LANCZOS)
                    photo = ImageTk.PhotoImage(rgb, master=self.window)
                    decoded_frames.append(photo)
                    raw_dur = int(
                        raw_frame.info.get("duration", img.info.get("duration", 120)) or 120
                    )
                    durations.append(max(40, min(3000, raw_dur * step)))

            if not decoded_frames:
                return False

            self._frames = decoded_frames
            self._frame_durations = durations
            self._frame_index = 0
            self.image_label.configure(
                image=self._frames[0],
                text="",
                bg=self.SURFACE,
                padx=6,
                pady=6,
            )
            if len(self._frames) > 1:
                self._schedule_next_frame()
            return True
        except Exception:
            self._frames.clear()
            self._frame_durations.clear()
            self._anim_after_id = None
            return False

    def _schedule_next_frame(self) -> None:
        if self._closed or self._anim_stopped or len(self._frames) <= 1:
            return
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        delay = (
            self._frame_durations[self._frame_index]
            if self._frame_index < len(self._frame_durations)
            else 160
        )
        try:
            self._anim_after_id = self.window.after(delay, self._step_animation)
        except Exception:
            self._anim_after_id = None

    def _step_animation(self) -> None:
        if self._closed or self._anim_stopped or not self._frames:
            self._anim_after_id = None
            return
        self._anim_after_id = None
        try:
            if not self.window.winfo_exists():
                self._cleanup_animation()
                return
        except Exception:
            self._cleanup_animation()
            return

        self._frame_index = (self._frame_index + 1) % len(self._frames)
        try:
            self.image_label.configure(image=self._frames[self._frame_index])
        except Exception:
            self._cleanup_animation()
            return
        self._schedule_next_frame()

    def _cleanup_animation(self) -> None:
        self._anim_stopped = True
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        try:
            self.image_label.configure(image="")
        except Exception:
            pass
        self._frames.clear()
        self._frame_durations.clear()

    def _notify_closed_once(self) -> None:
        if self._close_callback_fired:
            return
        self._close_callback_fired = True
        callback = self._on_close_callback
        if callback is not None:
            callback()

    def _on_destroy(self, event: Any = None) -> None:
        if event is not None:
            widget = getattr(event, "widget", None)
            if widget is not None and widget is not self.window:
                return
        self._closed = True
        self._cleanup_animation()
        self._notify_closed_once()

    def _position_window(self, parent: tk.Misc) -> None:
        try:
            self.window.update_idletasks()
            screen_w = max(1, int(self.window.winfo_screenwidth()))
            screen_h = max(1, int(self.window.winfo_screenheight()))
            dpi_scale = self._dpi_scale()
            margin_y = max(80, int(72 * dpi_scale))
            req_w = max(280, int(self.window.winfo_reqwidth()))
            req_h = max(360, int(self.window.winfo_reqheight()))
            width = min(req_w, max(1, screen_w - 40))
            height = min(req_h, max(1, screen_h - margin_y))
            px = int(parent.winfo_rootx()) if hasattr(parent, "winfo_rootx") else 0
            py = int(parent.winfo_rooty()) if hasattr(parent, "winfo_rooty") else 0
            pw = int(parent.winfo_width()) if hasattr(parent, "winfo_width") else 0
            ph = int(parent.winfo_height()) if hasattr(parent, "winfo_height") else 0
            if pw > 100 and ph > 100:
                x = max(0, min(screen_w - width, px + (pw - width) // 2))
                y = max(0, min(screen_h - margin_y - height, py + (ph - height) // 2))
            else:
                x = max(0, (screen_w - width) // 2)
                y = max(0, min(screen_h - margin_y - height, (screen_h - height) // 2))
            self.window.geometry(f"{width}x{height}+{x}+{y}")
        except Exception:
            pass

    def _handle_open_output(self) -> None:
        target = self.resolved_output_path
        callback = self._on_open_output
        self.close()
        if callback is not None:
            callback(target)

    def _handle_explore_again(self) -> None:
        callback = self._on_explore_again
        self.close()
        if callback is not None:
            callback()

    def close(self) -> None:
        """Cancel animation callbacks, release PhotoImage frames, and destroy window."""
        if not self._closed:
            self._closed = True
            self._cleanup_animation()
            try:
                self.window.grab_release()
            except Exception:
                pass
            try:
                if self.window.winfo_exists():
                    self.window.destroy()
            except Exception:
                pass
        self._notify_closed_once()
