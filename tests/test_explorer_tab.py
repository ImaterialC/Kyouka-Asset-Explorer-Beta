"""Headless UI controller & gui.py wiring tests for Wave 4C Explorer tab (#146 Stage 3)."""
from __future__ import annotations

import ast
import re
import threading
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.cdn_explorer_tree as cet
import src.gui as gui_module
import src.ui.explorer_tab as explorer_tab_module
from src.alias_catalog import AliasCatalog, UnitAliasRecord
from src.config import RuntimeSettings
from src.downloader import DownloadCancelledError
from src.gui import EXPLORER_LARGE_BATCH_CONFIRM_THRESHOLD, KyoukaAssetExplorerApp
from src.preset_capabilities import PresetCapabilityKind, capability_profile_for_kind


class _FakeVar:
    def __init__(self, value=None) -> None:
        self._value = value

    def get(self):
        return self._value

    def set(self, value) -> None:
        self._value = value


class _FakeWidget:
    def __init__(self, *, mapped: bool = True) -> None:
        self.mapped = mapped
        self.state: str = "normal"
        self.configured: list[dict] = []
        self.after_callbacks: list[tuple[int, object]] = []
        self.cancelled_after_ids: list[int] = []
        self._next_after_id = 1

    def grid(self, **_kwargs) -> None:
        self.mapped = True

    def grid_remove(self) -> None:
        self.mapped = False

    def configure(self, **kwargs) -> None:
        if "state" in kwargs:
            self.state = str(kwargs["state"])
        self.configured.append(dict(kwargs))

    def after(self, delay_ms: int, callback) -> int:
        aid = self._next_after_id
        self._next_after_id += 1
        self.after_callbacks.append((aid, callback))
        return aid

    def after_cancel(self, aid: int) -> None:
        self.cancelled_after_ids.append(aid)


class _FakeTree:
    """Headless ttk.Treeview test double supporting hierarchy, open state, and call counting."""

    def __init__(self) -> None:
        self._children: dict[str, list[str]] = {"": []}
        self._parent: dict[str, str] = {}
        self._items: dict[str, dict] = {}
        self._focus: str = ""
        self.exists_calls: int = 0
        self.item_calls: int = 0

    def reset_call_counts(self) -> None:
        self.exists_calls = 0
        self.item_calls = 0

    def exists(self, iid: str) -> bool:
        self.exists_calls += 1
        return iid in self._items

    def insert(self, parent: str, _index: str, *, iid: str, text: str = "", values=(), open: bool = False) -> str:
        self._children.setdefault(parent, []).append(iid)
        self._children.setdefault(iid, [])
        self._parent[iid] = parent
        self._items[iid] = {"text": text, "values": tuple(values), "open": bool(open)}
        return iid

    def delete(self, iid: str) -> None:
        if iid not in self._items:
            return
        for child in list(self._children.get(iid, ())):
            self.delete(child)
        parent = self._parent.pop(iid, "")
        if parent in self._children and iid in self._children[parent]:
            self._children[parent].remove(iid)
        self._children.pop(iid, None)
        self._items.pop(iid, None)

    def get_children(self, item: str = "") -> tuple[str, ...]:
        return tuple(self._children.get(item, ()))

    def item(self, iid: str, option: str | None = None, **kwargs):
        self.item_calls += 1
        if option is not None:
            return self._items[iid][option]
        if kwargs:
            self._items[iid].update(kwargs)
        return dict(self._items[iid])

    def focus(self, iid: str | None = None) -> str:
        if iid is not None:
            self._focus = iid
        return self._focus


def _make_headless_explorer_widgets(
    *,
    on_load_manifests=None,
    on_send_selection=None,
    resolve_alias_catalog=None,
    page_size: int = 250,
    is_busy=None,
) -> explorer_tab_module.ExplorerTabWidgets:
    return explorer_tab_module.ExplorerTabWidgets(
        container=_FakeWidget(),
        btn_load_manifests=_FakeWidget(),
        btn_refresh_manifests=_FakeWidget(),
        truth_version_var=_FakeVar("TruthVersion: not loaded"),
        truth_version_label=_FakeWidget(),
        search_var=_FakeVar(""),
        search_entry=_FakeWidget(),
        btn_clear_search=_FakeWidget(),
        raw_path_var=_FakeVar(False),
        raw_path_check=_FakeWidget(),
        btn_expand_groups=_FakeWidget(),
        btn_collapse_all=_FakeWidget(),
        btn_clear_selection=_FakeWidget(),
        alias_banner_var=_FakeVar(""),
        alias_banner_label=_FakeWidget(mapped=False),
        tree=_FakeTree(),
        selection_summary_var=_FakeVar("Selected: 0 files (0 B)"),
        selection_summary_label=_FakeWidget(),
        btn_send_to_download=_FakeWidget(),
        on_load_manifests=on_load_manifests or Mock(),
        on_send_selection=on_send_selection or Mock(),
        resolve_alias_catalog=resolve_alias_catalog,
        page_size=page_size,
        is_busy=is_busy,
        btn_toggle_check=_FakeWidget(),
    )


class ExplorerTabHeadlessTests(unittest.TestCase):
    def test_explorer_tab_decoupling_and_gui_safety_guards(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9d]"
        )
        repo_root = Path(__file__).resolve().parents[1]
        explorer_ui_path = Path(explorer_tab_module.__file__)
        wave4c_files = (
            Path(cet.__file__),
            explorer_ui_path,
            repo_root / "src" / "ui" / "__init__.py",
            repo_root / "src" / "gui.py",
            Path(__file__),
        )
        for path in wave4c_files:
            raw = path.read_bytes()
            self.assertNotIn(b"\x00", raw)
            self.assertIsNone(
                japanese_re.search(raw.decode("utf-8")),
                msg=f"Unexpected raw JP character in {path.name}",
            )

        ui_source = explorer_ui_path.read_text(encoding="utf-8")
        tree = ast.parse(ui_source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn("gui", alias.name.split("."))
            elif isinstance(node, ast.ImportFrom):
                mod = str(node.module or "")
                self.assertNotIn("gui", mod.split("."))
            elif isinstance(node, ast.Call):
                # Enforce pure grid() layout (no .pack() calls in explorer_tab.py).
                if isinstance(node.func, ast.Attribute):
                    self.assertNotEqual(node.func.attr, "pack")
                    if node.func.attr == "Label" and isinstance(node.func.value, ast.Name) and node.func.value.id == "tk":
                        for kw in node.keywords:
                            if kw.arg == "pady":
                                self.assertNotIsInstance(kw.value, ast.Tuple)

    def test_lazy_expansion_and_bounded_load_more_pagination_and_sentinel_safety(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:05d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"tok_{idx}",
            )
            for idx in range(620)
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(page_size=250)
        widgets.set_tree(model)

        group_id = "grp:asset_bundles:storydata"
        # Before expanding, only a single placeholder child exists (never 620 leaves).
        initial_children = widgets.tree.get_children(group_id)
        self.assertEqual(initial_children, (f"{explorer_tab_module.PLACEHOLDER_PREFIX}{group_id}",))

        # Refinement #3: activating __placeholder__ is a safe no-op.
        self.assertFalse(widgets.handle_item_activate(initial_children[0]))
        self.assertEqual(model.get_selection_summary().file_count, 0)

        # Open group -> inserts first 250 leaves + 1 __more__ sentinel.
        inserted_1 = widgets.on_tree_open(group_id)
        self.assertEqual(inserted_1, 250)
        children_1 = widgets.tree.get_children(group_id)
        self.assertEqual(len(children_1), 251)
        more_1 = children_1[-1]
        self.assertEqual(more_1, f"{explorer_tab_module.LOAD_MORE_PREFIX}{group_id}:250")

        # Refinement #3: Raw CDN Path toggle skips sentinel without crashing or clobbering it.
        widgets.raw_path_var.set(True)
        widgets.toggle_raw_path()
        self.assertIn("Show next", widgets.tree.item(more_1)["text"])
        self.assertIn("a/storydata_00000.unity3d", widgets.tree.item(children_1[0])["text"])

        # Activating __more__ streams the next 250 items cleanly without duplicates.
        self.assertTrue(widgets.handle_item_activate(more_1))
        children_2 = widgets.tree.get_children(group_id)
        self.assertEqual(len(children_2), 501)
        self.assertEqual(len(set(children_2)), 501)
        more_2 = children_2[-1]
        self.assertEqual(more_2, f"{explorer_tab_module.LOAD_MORE_PREFIX}{group_id}:500")

        # Final page loads remaining 120 items and removes the sentinel.
        self.assertTrue(widgets.handle_item_activate(more_2))
        children_3 = widgets.tree.get_children(group_id)
        self.assertEqual(len(children_3), 620)
        self.assertFalse(any(explorer_tab_module.is_sentinel_iid(c) for c in children_3))

        # Expand Groups never recursively expands file leaves; Collapse All collapses roots.
        widgets.collapse_all()
        self.assertFalse(widgets.tree.item("root:asset_bundles")["open"])
        widgets.expand_groups()
        self.assertTrue(widgets.tree.item("root:asset_bundles")["open"])

    def test_alias_banner_stays_outside_treeview(self) -> None:
        units = [
            UnitAliasRecord(
                unit_id=103601,
                unit_name="Kyouka",
                unit_name_jp="\u30ad\u30e7\u30a6\u30ab",
                kana="\u304d\u3087\u3046\u304b",
            )
        ]
        catalog = AliasCatalog(units=units)
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="unit_assetmanifest",
                raw_path="a/unit_unit_103601.unity3d",
                size=4096,
                content_md5="a" * 32,
                pool_token="p1",
            ),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(resolve_alias_catalog=lambda: catalog)
        widgets.set_tree(model)

        widgets.apply_filter("kyouka")
        self.assertTrue(widgets.alias_banner_label.mapped)
        self.assertIn("103601", widgets.alias_banner_var.get())
        all_iids = widgets._iter_materialized_iids()
        self.assertTrue(all(not iid.startswith("banner") for iid in all_iids))

        widgets.clear_search()
        self.assertFalse(widgets.alias_banner_label.mapped)
        self.assertEqual(widgets.alias_banner_var.get(), "")

    def test_checkbox_interaction_updates_tri_state_markers_and_selection_bar(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_cmn_103601.acb",
                size=1024,
                pool_token="sv1",
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="b/bgm_M01.awb",
                size=2048,
                pool_token="sb1",
            ),
        ]
        sent_plans: list[cet.ExplorerHandoffPlan] = []
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(on_send_selection=sent_plans.append)
        widgets.set_tree(model)

        widgets.handle_item_activate("grp:sound:voice")
        self.assertTrue(widgets.tree.item("grp:sound:voice")["text"].startswith("[x] "))
        self.assertTrue(widgets.tree.item("root:sound")["text"].startswith("[-] "))
        self.assertIn("1 file(s)", widgets.selection_summary_var.get())
        self.assertEqual(widgets.btn_send_to_download.state, "normal")

        plan = widgets.send_selection()
        self.assertEqual(plan.action, "single_standard")
        self.assertEqual(len(sent_plans), 1)

        widgets.clear_selection()
        self.assertTrue(widgets.tree.item("root:sound")["text"].startswith("[ ] "))
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")

    def test_gui_send_selection_handoff_routes_single_multi_cdb_mixed_and_large_batch(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._active_capability_override = PresetCapabilityKind.DELTA
        app._clear_preset_selection = Mock()
        app._sync_download_capability_ui = Mock()
        app._show_download_targets_tab = Mock()
        app._apply_exact_download_target = Mock(return_value=True)
        app._queue_metadata_targets = Mock(return_value=2)
        app._append_log = Mock()
        app.stage_var = _FakeVar("")
        app._preset_entries = [
            {"id": "delta", "preset_type": "delta"},
            {"id": "masterdata_cdb", "preset_kind": "cdb", "target_family": "cdb"},
        ]
        app.preset_tree = Mock()
        app._on_preset_selected = Mock()

        std1 = cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="unit_assetmanifest",
            raw_path="a/unit_unit_103601.unity3d",
            size=1024,
            content_md5="1" * 32,
            pool_token="p1",
        )
        std2 = cet.ExplorerTarget.create(
            root_key="sound",
            manifest_name="soundmanifest",
            raw_path="v/vo_cmn_103601.acb",
            size=2048,
            pool_token="p2",
        )
        cdb1 = cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="masterdata_assetmanifest",
            raw_path="a/masterdata_master_0003.cdb",
            size=50000,
            content_md5="2" * 32,
            pool_token="pcdb",
        )

        # 1) Single standard target -> _apply_exact_download_target (clears Delta/CDB lock).
        ok_single = KyoukaAssetExplorerApp._handle_explorer_send_to_download(
            app, cet.build_explorer_handoff_plan([std1])
        )
        self.assertTrue(ok_single)
        app._apply_exact_download_target.assert_called_once_with(
            "unit_assetmanifest",
            "unit_unit_103601.unity3d",
            raw_cdn_path="a/unit_unit_103601.unity3d",
            source="CDN Explorer",
        )

        # 2) Multi standard + mixed CDB -> clears Delta/CDB lock, queues ONLY standard targets, warns on CDB.
        with patch("src.gui.messagebox.showwarning") as warn_box:
            ok_mixed = KyoukaAssetExplorerApp._handle_explorer_send_to_download(
                app, cet.build_explorer_handoff_plan([std1, std2, cdb1])
            )
        self.assertTrue(ok_mixed)
        self.assertIsNone(app._active_capability_override)
        app._clear_preset_selection.assert_called()
        app._sync_download_capability_ui.assert_called()
        app._queue_metadata_targets.assert_called_once()
        queued_matches = app._queue_metadata_targets.call_args[0][0]
        self.assertEqual(len(queued_matches), 2)
        self.assertEqual(
            [m.path for m in queued_matches],
            ["a/unit/assetbundle/unit_unit_103601.unity3d", "v/awb/vo_cmn_103601.acb"],
        )
        warn_box.assert_called_once()

        # 3) CDB-only selection -> switches to isolated CDB panel and shows info notice (never queues).
        app._queue_metadata_targets.reset_mock()
        with patch("src.gui.messagebox.showinfo") as info_box:
            ok_cdb = KyoukaAssetExplorerApp._handle_explorer_send_to_download(
                app, cet.build_explorer_handoff_plan([cdb1])
            )
        self.assertTrue(ok_cdb)
        app.preset_tree.selection_set.assert_called_with("1")
        app._on_preset_selected.assert_called_once()
        app._queue_metadata_targets.assert_not_called()
        info_box.assert_called_once()

        # 4) Large-batch (> 500) anti-blanket confirmation guard (declining aborts cleanly).
        large_targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="unit_assetmanifest",
                raw_path=f"a/unit_{idx:06d}.unity3d",
                size=100,
                content_md5="1" * 32,
                pool_token=f"lp{idx}",
            )
            for idx in range(EXPLORER_LARGE_BATCH_CONFIRM_THRESHOLD + 1)
        ]
        large_plan = cet.build_explorer_handoff_plan(large_targets)
        with patch("src.gui.messagebox.askyesno", return_value=False) as confirm_box:
            ok_declined = KyoukaAssetExplorerApp._handle_explorer_send_to_download(app, large_plan)
        self.assertFalse(ok_declined)
        confirm_box.assert_called_once()
        app._queue_metadata_targets.assert_not_called()

    def test_gui_explorer_manifest_load_uses_background_worker_and_drops_stale_tokens(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app.settings = RuntimeSettings()
        app._explorer_load_token = 0
        app._explorer_tab_widgets = _make_headless_explorer_widgets()
        app.stage_var = _FakeVar("")
        app.progress_bar = _FakeWidget()
        app.progress_pct_var = _FakeVar("")
        app._append_log = Mock()

        captured_run: dict[str, object] = {}

        def _fake_run_in_background(task_fn, *, on_done=None, on_error=None, show_log=False):
            captured_run["task_fn"] = task_fn
            captured_run["on_done"] = on_done
            captured_run["on_error"] = on_error

        app._run_in_background = _fake_run_in_background

        fake_item = SimpleNamespace(
            raw_path="a/unit_unit_103601.unity3d",
            name="unit_unit_103601.unity3d",
            size=512,
            hash="pool_tok",
            content_md5="a" * 32,
            path=Path("a/unit_unit_103601.unity3d"),
        )
        fake_manifest = SimpleNamespace(
            name="unit_assetmanifest",
            get_files=lambda _m: [fake_item],
        )
        fake_dm = SimpleNamespace(
            version=10071800,
            refresh_manifests=Mock(),
            get_manifests=Mock(return_value=[fake_manifest]),
        )
        app._get_dataminer = Mock(return_value=fake_dm)

        KyoukaAssetExplorerApp._start_load_explorer_manifests(app, force_refresh=False)
        self.assertEqual(app._explorer_load_token, 1)

        fake_dl = Mock()
        with patch.object(gui_module, "RobustDownloader", return_value=fake_dl):
            cb = SimpleNamespace(on_log=Mock(), on_stage=Mock(), on_progress=Mock())
            token, built_tree = captured_run["task_fn"](cb, threading.Event())
        fake_dl.close.assert_called_once()
        self.assertEqual(token, 1)
        self.assertEqual(built_tree.total_file_count, 1)

        # Simulate a newer load superseding token 1 -> stale result MUST be dropped.
        app._explorer_load_token = 2
        captured_run["on_done"]((token, built_tree))
        self.assertIsNone(app._explorer_tab_widgets.model)

        # Matching token applies cleanly.
        captured_run["on_done"]((2, built_tree))
        self.assertIs(app._explorer_tab_widgets.model, built_tree)

    def test_gui_alias_reload_and_settings_reset_invalidate_explorer_alias_cache(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._explorer_alias_catalog_cache = AliasCatalog()
        app._append_log = Mock()
        app.stage_var = _FakeVar("")
        app._set_metadata_alias_banner = Mock()

        with patch("src.gui.messagebox.showwarning"):
            KyoukaAssetExplorerApp._reload_aliases(app)
        self.assertIsNone(app._explorer_alias_catalog_cache)

        # When Explorer has a loaded model and active search query, invalidation re-applies filter.
        widgets = _make_headless_explorer_widgets()
        widgets.set_tree(
            cet.CdnExplorerTree.from_targets(
                [
                    cet.ExplorerTarget.create(
                        root_key="asset_bundles",
                        manifest_name="unit_assetmanifest",
                        raw_path="a/unit_unit_103601.unity3d",
                        size=1024,
                        content_md5="1" * 32,
                        pool_token="p1",
                    )
                ],
                truth_version=10071800,
            )
        )
        widgets.search_var.set("unit")
        widgets.apply_filter = Mock(wraps=widgets.apply_filter)
        app._explorer_tab_widgets = widgets
        app._explorer_alias_catalog_cache = AliasCatalog()
        KyoukaAssetExplorerApp._invalidate_explorer_alias_cache(app)
        self.assertIsNone(app._explorer_alias_catalog_cache)
        widgets.apply_filter.assert_called_once()

    def test_50k_ui_controller_toggle_and_clear_stay_bounded_to_materialized_rows(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:06d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"tok_{idx}",
            )
            for idx in range(50_000)
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(page_size=250)
        widgets.set_tree(model)

        widgets.tree.reset_call_counts()
        self.assertTrue(widgets.handle_item_activate("root:asset_bundles"))
        self.assertEqual(model.get_selection_summary().file_count, 50_000)
        self.assertLess(widgets.tree.exists_calls + widgets.tree.item_calls, 200)

        widgets.tree.reset_call_counts()
        widgets.clear_selection()
        self.assertEqual(model.get_selection_summary().file_count, 0)
        self.assertLess(widgets.tree.exists_calls + widgets.tree.item_calls, 200)

    def test_start_load_explorer_manifests_busy_token_guard_show_log_false_and_cancel_error(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._explorer_load_token = 0
        app._cancel_event = threading.Event()
        app._explorer_tab_widgets = _make_headless_explorer_widgets()
        app.settings = RuntimeSettings()
        app.stage_var = _FakeVar("")
        app.progress_bar = _FakeWidget()
        app.progress_pct_var = _FakeVar("")
        app._append_log = Mock()

        captured: dict[str, object] = {}

        def _fake_run(task_fn, *, on_done=None, on_error=None, show_log=True):
            captured["task_fn"] = task_fn
            captured["on_done"] = on_done
            captured["on_error"] = on_error
            captured["show_log"] = show_log

        app._run_in_background = _fake_run
        KyoukaAssetExplorerApp._start_load_explorer_manifests(app, force_refresh=False)
        self.assertEqual(app._explorer_load_token, 1)
        self.assertIs(captured["show_log"], False)

        # Calling again while _busy=True MUST NOT poison _explorer_load_token.
        app._busy = True
        app._run_in_background = Mock()
        with patch("src.gui.messagebox.showinfo") as info_box:
            KyoukaAssetExplorerApp._start_load_explorer_manifests(app, force_refresh=True)
        self.assertEqual(app._explorer_load_token, 1)
        app._run_in_background.assert_not_called()
        info_box.assert_called_once()

        # In-flight token 1 still installs cleanly and formats 100.00%.
        built = cet.CdnExplorerTree.from_targets([], truth_version=10071800)
        captured["on_done"]((1, built))
        self.assertIs(app._explorer_tab_widgets.model, built)
        self.assertEqual(app.progress_pct_var.get(), "100.00%")

        # DownloadCancelledError is handled cleanly without messagebox.showerror.
        with patch("src.gui.messagebox.showerror") as err_box:
            captured["on_error"](DownloadCancelledError("cancelled by user"))
        err_box.assert_not_called()
        self.assertIn("cancelled", app.stage_var.get().casefold())

        # Stale error after token advances is dropped silently.
        app._explorer_load_token = 2
        with patch("src.gui.messagebox.showerror") as err_box:
            captured["on_error"](RuntimeError("stale failure"))
        err_box.assert_not_called()

    def test_busy_lock_prevents_checkbox_re_enabling_and_resyncs_on_unlock(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_cmn_103601.acb",
                size=1024,
                pool_token="sv1",
            )
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        busy_flag = {"value": False}
        widgets = _make_headless_explorer_widgets(is_busy=lambda: busy_flag["value"])
        widgets.set_tree(model)
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")

        # Enter busy with 0 selected, toggle checkbox while busy -> buttons stay disabled.
        busy_flag["value"] = True
        widgets.set_busy(True)
        widgets.handle_item_activate("grp:sound:voice")
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")
        self.assertEqual(widgets.btn_clear_selection.state, "disabled")
        self.assertEqual(widgets.btn_toggle_check.state, "disabled")
        self.assertEqual(widgets.send_selection().action, "empty")

        # Unlock -> live selection (1 file) re-enables buttons accurately.
        busy_flag["value"] = False
        widgets.set_busy(False)
        self.assertEqual(widgets.btn_send_to_download.state, "normal")
        self.assertEqual(widgets.btn_clear_selection.state, "normal")
        self.assertEqual(widgets.btn_toggle_check.state, "normal")

        # Reverse: enter busy with 1 selected, uncheck while busy, unlock -> stays disabled!
        busy_flag["value"] = True
        widgets.set_busy(True)
        widgets.handle_item_activate("grp:sound:voice")
        busy_flag["value"] = False
        widgets.set_busy(False)
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")
        self.assertEqual(widgets.btn_clear_selection.state, "disabled")

    def test_tree_click_double_click_more_bleedthrough_and_keyboard_gestures(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:05d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"tok_{idx}",
            )
            for idx in range(5)
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(page_size=2)
        widgets.set_tree(model)

        group_id = "grp:asset_bundles:storydata"
        # Folder click and double-click never bulk-select files.
        self.assertIsNone(widgets.handle_tree_click(region="tree", iid=group_id, element="text"))
        self.assertIsNone(widgets.handle_tree_double_click(region="tree", iid=group_id, element="text"))
        self.assertEqual(model.get_selection_summary().file_count, 0)

        # Indicator / disclosure clicks never toggle.
        self.assertIsNone(widgets.handle_tree_click(region="tree", iid=group_id, element="Treeitem.indicator"))
        self.assertIsNone(widgets.handle_tree_double_click(region="tree", iid=group_id, element="disclosure"))
        self.assertEqual(model.get_selection_summary().file_count, 0)

        # Return on folder expands/collapses without bulk-selecting.
        self.assertEqual(widgets.handle_tree_key("Return", group_id), "break")
        self.assertTrue(widgets.tree.item(group_id, "open"))
        self.assertEqual(model.get_selection_summary().file_count, 0)

        children = widgets.tree.get_children(group_id)
        file0, _file1, more_iid = children[0], children[1], children[2]

        # File single-click in #0 checks once; double-click in #0 does NOT undo; triple-click breaks.
        self.assertIsNone(widgets.handle_tree_click(region="tree", iid=file0, element="text"))
        self.assertEqual(model.get_check_state(file0), "checked")
        self.assertEqual(widgets.handle_tree_double_click(region="tree", iid=file0, element="text"), "break")
        self.assertEqual(model.get_check_state(file0), "checked")
        self.assertEqual(widgets.handle_tree_triple_click(iid=file0), "break")
        self.assertEqual(model.get_check_state(file0), "checked")

        # File single-click in cell does not toggle; double-click in cell toggles once.
        self.assertIsNone(widgets.handle_tree_click(region="cell", iid=file0, element="text"))
        self.assertEqual(model.get_check_state(file0), "checked")
        self.assertEqual(widgets.handle_tree_double_click(region="cell", iid=file0, element="text"), "break")
        self.assertEqual(model.get_check_state(file0), "unchecked")

        # __more__ click loads page 2 and suppresses immediate double-click bleed-through.
        self.assertEqual(widgets.handle_tree_click(region="tree", iid=more_iid, element="text"), "break")
        file2 = widgets.tree.get_children(group_id)[2]
        self.assertEqual(widgets.handle_tree_double_click(region="cell", iid=file2, element="text"), "break")
        self.assertEqual(model.get_check_state(file2), "unchecked")

        # Space on folder intentionally toggles all descendants.
        self.assertEqual(widgets.handle_tree_key("space", group_id), "break")
        self.assertEqual(model.get_selection_summary().file_count, 5)

    def test_single_standard_unmocked_clears_delta_cdb_locks_and_cdb_fallback(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._active_capability_override = capability_profile_for_kind(PresetCapabilityKind.DELTA)
        app._set_cdn_path_filter_value = Mock()
        app.manifest_filter_var = _FakeVar("")
        app.bundle_filter_var = _FakeVar("")
        app.file_filter_var = _FakeVar("")
        app.literal_search_var = _FakeVar(True)
        app.preset_desc_var = _FakeVar("")
        app.stage_var = _FakeVar("")
        app._append_log = Mock()
        app._show_download_targets_tab = Mock()
        app._download_right_panel = object()
        app._sync_download_capability_ui = Mock()
        app._set_legacy_delta_scope_badge = Mock()
        app.preset_tree = Mock()
        app.preset_tree.selection.return_value = ("0",)
        app.btn_delete_preset = _FakeWidget()
        app._clear_preset_selection = lambda **kw: KyoukaAssetExplorerApp._clear_preset_selection(app, **kw)
        app._apply_exact_download_target = (
            lambda *a, **kw: KyoukaAssetExplorerApp._apply_exact_download_target(app, *a, **kw)
        )

        std1 = cet.ExplorerTarget.create(
            root_key="asset_bundles",
            manifest_name="unit_assetmanifest",
            raw_path="a/unit_unit_103601.unity3d",
            size=1024,
            content_md5="1" * 32,
            pool_token="p1",
        )
        ok = KyoukaAssetExplorerApp._handle_explorer_send_to_download(
            app, cet.build_explorer_handoff_plan([std1])
        )
        self.assertTrue(ok)
        self.assertIsNone(app._active_capability_override)
        app._set_legacy_delta_scope_badge.assert_called_with("all")
        app.preset_tree.selection_remove.assert_called_with("0")
        app._sync_download_capability_ui.assert_called_once()
        self.assertEqual(app.manifest_filter_var.get(), "^(?:unit_assetmanifest)$")
        self.assertEqual(app.bundle_filter_var.get(), r"^(?:unit_unit_103601\.unity3d)$")

        # _activate_cdb_panel_for_explorer falls back to CDB capability override on TclError.
        app._preset_entries = [{"id": "masterdata_cdb", "preset_kind": "cdb", "target_family": "cdb"}]
        app.preset_tree.selection_set.side_effect = tk.TclError("bad item")
        app._sync_download_capability_ui.reset_mock()
        KyoukaAssetExplorerApp._activate_cdb_panel_for_explorer(app)
        self.assertIsNotNone(app._active_capability_override)
        self.assertEqual(app._active_capability_override.kind, PresetCapabilityKind.CDB)
        app._sync_download_capability_ui.assert_called_once()

    def test_set_tree_version_selection_persistence_and_reset_tree(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_cmn_103601.acb",
                size=1024,
                pool_token="sv1",
            )
        ]
        widgets = _make_headless_explorer_widgets()
        model_v1 = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets.set_tree(model_v1)
        widgets.handle_item_activate("grp:sound:voice")
        self.assertEqual(model_v1.get_selection_summary().file_count, 1)

        # Same TruthVersion refresh preserves unchanged checked leaves.
        model_v1_refresh = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets.set_tree(model_v1_refresh)
        self.assertEqual(model_v1_refresh.get_selection_summary().file_count, 1)

        # Different TruthVersion clears selection cleanly.
        model_v2 = cet.CdnExplorerTree.from_targets(targets, truth_version=10071900)
        widgets.set_tree(model_v2)
        self.assertEqual(model_v2.get_selection_summary().file_count, 0)

        # reset_tree clears model, tree, and disables send button.
        widgets.reset_tree("Settings changed — click Load Manifests")
        self.assertIsNone(widgets.model)
        self.assertEqual(widgets.tree.get_children(""), ())
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")

    def test_real_tk_build_explorer_tab_smoke_and_destroy_cleanup(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        try:
            root.withdraw()
            sent: list[cet.ExplorerHandoffPlan] = []
            widgets = explorer_tab_module.build_explorer_tab(
                root,
                on_load_manifests=lambda _f: None,
                on_send_selection=sent.append,
                page_size=2,
            )
            targets = [
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="storydata_assetmanifest",
                    raw_path=f"a/storydata_{idx:05d}.unity3d",
                    size=100,
                    content_md5="a" * 32,
                    pool_token=f"tok_{idx}",
                )
                for idx in range(5)
            ]
            model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
            widgets.set_tree(model)
            group_id = "grp:asset_bundles:storydata"
            widgets.on_tree_open(group_id)
            children = widgets.tree.get_children(group_id)
            self.assertEqual(len(children), 3)

            # Click + double-click file in #0 checks once without undo.
            file0, more_iid = children[0], children[2]
            widgets.handle_tree_click(region="tree", iid=file0, element="text")
            widgets.handle_tree_double_click(region="tree", iid=file0, element="text")
            self.assertEqual(model.get_check_state(file0), "checked")

            # Load next page via __more__ sentinel.
            widgets.handle_tree_click(region="tree", iid=more_iid, element="text")
            self.assertEqual(len(widgets.tree.get_children(group_id)), 5)

            # Space on group toggles folder; pending search timer cancels cleanly on container destroy.
            widgets.handle_tree_key("space", group_id)
            self.assertEqual(model.get_selection_summary().file_count, 5)
            widgets.schedule_filter()
            self.assertIsNotNone(widgets._search_after_id)
            widgets.container.destroy()
            root.update_idletasks()
            self.assertIsNone(widgets._search_after_id)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_wave5a_explorer_tooltips_and_1px_contrast_border(self) -> None:
        from tkinter import ttk
        from src.gui import COLORS, KyoukaAssetExplorerApp
        from src.ui.explorer_tab import build_bordered_tree_frame

        try:
            root = tk.Tk()
            root.withdraw()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")

        try:
            app = object.__new__(KyoukaAssetExplorerApp)
            app.root = root
            app._busy = False
            app._explicit_widget_tooltips = {}
            app.notebook = ttk.Notebook(root)
            app.notebook.pack(fill="both", expand=True)

            KyoukaAssetExplorerApp._build_tab_explorer(app)
            root.update_idletasks()

            widgets = app._explorer_tab_widgets
            # 5A.6: 1px contrast border via tk.Frame (reusable for Wave 5C)
            self.assertIsInstance(widgets.tree_frame, tk.Frame)
            self.assertEqual(int(widgets.tree_frame.cget("highlightthickness")), 1)
            self.assertEqual(str(widgets.tree_frame.cget("highlightbackground")), COLORS["border"])
            self.assertEqual(int(widgets.tree_frame.cget("bd")), 0)

            reusable = build_bordered_tree_frame(root, border_color="#123456", surface_color="#FFFFFF")
            self.assertIsInstance(reusable, tk.Frame)
            self.assertEqual(int(reusable.cget("highlightthickness")), 1)
            self.assertEqual(str(reusable.cget("highlightbackground")), "#123456")

            # 5A.1: Every interactive descendant in Explorer has explicit tooltip & zero fallback phrases
            descendants: list[tk.Misc] = []
            stack = [widgets.container]
            while stack:
                w = stack.pop()
                descendants.append(w)
                try:
                    stack.extend(w.winfo_children())
                except tk.TclError:
                    pass

            banned = ("Run the '", "Select one or more rows", "Save Settings", "Enter or choose")
            interactive_types = (ttk.Button, ttk.Checkbutton, ttk.Entry, ttk.Treeview)
            interactive = [w for w in descendants if isinstance(w, interactive_types)]
            self.assertGreaterEqual(len(interactive), 11)
            for w in interactive:
                self.assertIn(w, app._explicit_widget_tooltips)
                self.assertTrue(getattr(w, "_kyouka_tooltip_attached", False))
                tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, w)
                self.assertTrue(tip.strip())
                for phrase in banned:
                    self.assertNotIn(phrase, tip)

            clear_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, widgets.btn_clear_search).casefold()
            self.assertIn("clear", clear_tip)
            self.assertIn("filter", clear_tip)

            tree_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, widgets.tree).casefold()
            self.assertIn("expand", tree_tip)
            self.assertIn("collapse", tree_tip)
            self.assertIn("space", tree_tip)
            self.assertIn("checked", tree_tip)
            self.assertIn("focused", tree_tip)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
