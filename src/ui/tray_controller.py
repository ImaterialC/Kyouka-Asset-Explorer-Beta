"""Optional lazy-imported system-tray controller and close/attention helpers.

This module must remain decoupled from ``src/gui.py`` and never touch Tkinter
widgets from tray or worker threads. Tray menu callbacks only enqueue pure
action tokens (``"tray_restore"``, ``"tray_quit"``) onto the GUI control queue.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Callable

DEFAULT_TRAY_ICON_PATH = Path(__file__).resolve().parents[2] / "assets" / "kyouka.ico"

TRAY_ACTION_RESTORE = "tray_restore"
TRAY_ACTION_QUIT = "tray_quit"

CLOSE_ACTION_EXIT = "exit"
CLOSE_ACTION_CANCEL_AND_EXIT = "cancel_and_exit"
CLOSE_ACTION_MINIMIZE_TO_TRAY = "minimize_to_tray"
CLOSE_ACTION_PROMPT_BUSY = "prompt_busy"


def resolve_close_action(
    *,
    busy: bool,
    minimize_to_tray_on_close: bool,
    force_quit: bool = False,
) -> str:
    """Pure state-machine decision for window close (X) and explicit Exit actions."""
    if force_quit:
        return CLOSE_ACTION_CANCEL_AND_EXIT if busy else CLOSE_ACTION_EXIT
    if minimize_to_tray_on_close:
        return CLOSE_ACTION_MINIMIZE_TO_TRAY
    if busy:
        return CLOSE_ACTION_PROMPT_BUSY
    return CLOSE_ACTION_EXIT


def resolve_completion_attention(
    *,
    in_tray: bool,
    is_minimized: bool,
    bring_to_front_on_finish: bool,
) -> dict[str, bool]:
    """Decide how completion notifies the user without unintended focus stealing."""
    hidden = bool(in_tray or is_minimized)
    if not hidden:
        return {
            "restore_window": False,
            "send_tray_toast": False,
            "flash_taskbar": False,
            "defer_dialog_until_restore": False,
        }
    if bring_to_front_on_finish:
        return {
            "restore_window": True,
            "send_tray_toast": False,
            "flash_taskbar": False,
            "defer_dialog_until_restore": False,
        }
    return {
        "restore_window": False,
        "send_tray_toast": bool(in_tray),
        "flash_taskbar": bool(is_minimized),
        "defer_dialog_until_restore": bool(in_tray or is_minimized),
    }


def flash_window(window: Any, *, count: int = 3) -> bool:
    """Flash the Windows taskbar button via ``FlashWindowEx`` (no-op off Windows)."""
    if os.name != "nt" or window is None:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        raw_hwnd = int(window.winfo_id())
        if not raw_hwnd:
            return False

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        get_parent = getattr(user32, "GetParent", None)
        hwnd = raw_hwnd
        if callable(get_parent):
            parent_hwnd = int(get_parent(wintypes.HWND(raw_hwnd)) or 0)
            if parent_hwnd:
                hwnd = parent_hwnd

        class FLASHWINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.UINT),
                ("hwnd", wintypes.HWND),
                ("dwFlags", wintypes.DWORD),
                ("uCount", wintypes.UINT),
                ("dwTimeout", wintypes.DWORD),
            ]

        # FLASHW_ALL (0x03) | FLASHW_TIMERNOFG (0x0C) = 0x0F
        info = FLASHWINFO(
            cbSize=ctypes.sizeof(FLASHWINFO),
            hwnd=wintypes.HWND(hwnd),
            dwFlags=0x0F,
            uCount=max(1, int(count)),
            dwTimeout=0,
        )
        flash_fn = user32.FlashWindowEx
        flash_fn.argtypes = [ctypes.POINTER(FLASHWINFO)]
        flash_fn.restype = wintypes.BOOL
        return bool(flash_fn(ctypes.byref(info)))
    except Exception:
        return False


def _load_tray_image(icon_path: Path) -> Any:
    from PIL import Image

    if icon_path.is_file():
        with Image.open(icon_path) as img:
            return img.convert("RGBA")
    return Image.new("RGBA", (64, 64), (148, 116, 200, 255))


class TrayController:
    """Thread-safe optional pystray wrapper for Minimize-to-Tray UX."""

    def __init__(
        self,
        *,
        on_enqueue_action: Callable[[str], None],
        icon_path: Path | None = None,
        app_title: str = "Kyouka Asset Explorer Beta",
        pystray_loader: Callable[[], Any] | None = None,
    ) -> None:
        self._on_enqueue_action = on_enqueue_action
        self._icon_path = Path(icon_path) if icon_path is not None else DEFAULT_TRAY_ICON_PATH
        self._app_title = str(app_title or "Kyouka Asset Explorer Beta")
        self._pystray_loader = pystray_loader
        self._lock = threading.Lock()
        self._icon: Any = None
        self._thread: threading.Thread | None = None

    @property
    def is_active(self) -> bool:
        with self._lock:
            return self._icon is not None

    def _load_pystray(self) -> Any:
        if self._pystray_loader is not None:
            return self._pystray_loader()
        import pystray  # type: ignore[import-not-found]

        return pystray

    def show(self) -> bool:
        """Start the tray icon lazily; return False if pystray or Pillow is unavailable."""
        with self._lock:
            if self._icon is not None:
                return True
            try:
                pystray_mod = self._load_pystray()
                image = _load_tray_image(self._icon_path)
                menu = pystray_mod.Menu(
                    pystray_mod.MenuItem(
                        "Restore Kyouka",
                        self._on_restore_clicked,
                        default=True,
                    ),
                    pystray_mod.MenuItem(
                        "Quit / Exit Kyouka",
                        self._on_quit_clicked,
                    ),
                )
                icon = pystray_mod.Icon(
                    "kyouka_asset_explorer",
                    image,
                    self._app_title,
                    menu,
                )
                if hasattr(icon, "run_detached"):
                    icon.run_detached()
                    self._thread = None
                else:
                    thread = threading.Thread(target=icon.run, daemon=True)
                    thread.start()
                    self._thread = thread
                self._icon = icon
                return True
            except Exception:
                self._icon = None
                self._thread = None
                return False

    def _on_restore_clicked(self, _icon: Any = None, _item: Any = None) -> None:
        """Tray callback (runs on tray thread): enqueue restore token only."""
        self._on_enqueue_action(TRAY_ACTION_RESTORE)

    def _on_quit_clicked(self, _icon: Any = None, _item: Any = None) -> None:
        """Tray callback (runs on tray thread): enqueue quit token only."""
        self._on_enqueue_action(TRAY_ACTION_QUIT)

    def notify(self, title: str, message: str) -> bool:
        """Send an OS tray toast notification when the tray icon is active."""
        with self._lock:
            icon = self._icon
        if icon is None or not hasattr(icon, "notify"):
            return False
        try:
            icon.notify(str(message), str(title))
            return True
        except Exception:
            return False

    def stop(self) -> None:
        """Stop and clear any active tray icon so no ghost icon lingers."""
        with self._lock:
            icon = self._icon
            self._icon = None
            self._thread = None
        if icon is None:
            return
        try:
            if hasattr(icon, "visible"):
                icon.visible = False
        except Exception:
            pass
        try:
            icon.stop()
        except Exception:
            pass
