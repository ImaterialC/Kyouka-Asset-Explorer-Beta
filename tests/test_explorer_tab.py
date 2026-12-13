"""Headless UI controller & gui.py wiring tests for Wave 4C Explorer tab (#146 Stage 3)."""
from __future__ import annotations

import ast
import random
import re
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import src.cdn_explorer_tree as cet
import src.gui as gui_module
import src.ui.explorer_icons as explorer_icons_module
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
    """Headless ttk.Treeview test double supporting 2-pane APIs, images, and call counting."""

    def __init__(self) -> None:
        self._children: dict[str, list[str]] = {"": []}
        self._parent: dict[str, str] = {}
        self._items: dict[str, dict] = {}
        self._focus: str = ""
        self._selection: tuple[str, ...] = ()
        self._headings: dict[str, dict] = {}
        self._config: dict[str, object] = {}
        self.yview_calls: list[float] = []
        self.focus_set_calls: int = 0
        self.exists_calls: int = 0
        self.item_calls: int = 0
        self.insert_calls: int = 0
        self.delete_calls: int = 0
        self.max_top_level_children: int = 0

    def reset_call_counts(self) -> None:
        self.exists_calls = 0
        self.item_calls = 0
        self.insert_calls = 0
        self.delete_calls = 0

    def exists(self, iid: str) -> bool:
        self.exists_calls += 1
        return iid in self._items

    def insert(
        self,
        parent: str,
        _index: str,
        *,
        iid: str,
        text: str = "",
        image: object = "",
        values=(),
        open: bool = False,
        tags=(),
    ) -> str:
        self.insert_calls += 1
        self._children.setdefault(parent, []).append(iid)
        self._children.setdefault(iid, [])
        self._parent[iid] = parent
        self._items[iid] = {
            "text": text,
            "image": image,
            "values": tuple(values),
            "open": bool(open),
            "tags": tuple(tags),
        }
        top_count = len(self._children.get("", ()))
        if top_count > self.max_top_level_children:
            self.max_top_level_children = top_count
        return iid

    def delete(self, *iids: str) -> None:
        for iid in iids:
            if iid not in self._items:
                continue
            self.delete_calls += 1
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

    def focus_set(self) -> None:
        self.focus_set_calls += 1

    def selection_set(self, *items: str) -> None:
        if len(items) == 1 and isinstance(items[0], (tuple, list)):
            self._selection = tuple(items[0])
        else:
            self._selection = tuple(items)

    def selection(self) -> tuple[str, ...]:
        return self._selection

    def see(self, _iid: str) -> None:
        return None

    def heading(self, col: str, **kwargs):
        entry = self._headings.setdefault(col, {})
        entry.update(kwargs)
        return dict(entry)

    def column(self, _col: str, **_kwargs):
        return {}

    def configure(self, **kwargs) -> None:
        self._config.update(kwargs)

    def cget(self, option: str):
        return self._config.get(option)

    def yview_moveto(self, fraction: float) -> None:
        self.yview_calls.append(float(fraction))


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
        folder_tree=_FakeTree(),
        btn_back=_FakeWidget(),
        btn_up=_FakeWidget(),
        breadcrumb_var=_FakeVar(""),
        breadcrumb_buttons=tuple(_FakeWidget(mapped=False) for _ in range(4)),
        breadcrumb_separators=tuple(_FakeWidget(mapped=False) for _ in range(4)),
        breadcrumb_search_label=_FakeWidget(mapped=False),
        right_header_var=_FakeVar(""),
        right_header_label=_FakeWidget(),
        pager_frame=_FakeWidget(mapped=False),
        btn_first_page=_FakeWidget(),
        btn_prev_page=_FakeWidget(),
        btn_next_page=_FakeWidget(),
        btn_last_page=_FakeWidget(),
        page_status_var=_FakeVar("Page 1 / 1 (0 of 0)"),
        page_status_label=_FakeWidget(),
    )


class ExplorerTabHeadlessTests(unittest.TestCase):
    def test_explorer_tab_decoupling_and_gui_safety_guards(self) -> None:
        japanese_re = re.compile(
            r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uff66-\uff9d]"
        )
        repo_root = Path(__file__).resolve().parents[1]
        explorer_ui_path = Path(explorer_tab_module.__file__)
        explorer_icons_path = Path(explorer_icons_module.__file__)
        wave5c_files = (
            Path(cet.__file__),
            explorer_icons_path,
            explorer_ui_path,
            repo_root / "src" / "ui" / "__init__.py",
            repo_root / "src" / "gui.py",
            Path(__file__),
        )
        for path in wave5c_files:
            raw = path.read_bytes()
            self.assertNotIn(b"\x00", raw)
            self.assertIsNone(
                japanese_re.search(raw.decode("utf-8")),
                msg=f"Unexpected raw JP character in {path.name}",
            )

        for ui_path in (explorer_ui_path, explorer_icons_path):
            ui_source = ui_path.read_text(encoding="utf-8")
            tree = ast.parse(ui_source)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        parts = alias.name.split(".")
                        self.assertNotIn("gui", parts)
                        self.assertNotIn("PIL", parts)
                elif isinstance(node, ast.ImportFrom):
                    parts = str(node.module or "").split(".")
                    self.assertNotIn("gui", parts)
                    self.assertNotIn("PIL", parts)
                elif isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Attribute):
                        self.assertNotIn(node.func.attr, ("pack", "place"))
                        if (
                            node.func.attr == "Label"
                            and isinstance(node.func.value, ast.Name)
                            and node.func.value.id == "tk"
                        ):
                            for kw in node.keywords:
                                if kw.arg == "pady":
                                    self.assertNotIsInstance(kw.value, ast.Tuple)

    def test_left_folders_only_and_right_fixed_window_pagination(self) -> None:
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

        # Zero sentinel iids in either pane.
        all_iids = widgets._iter_materialized_iids()
        self.assertFalse(any(explorer_tab_module.is_sentinel_iid(i) for i in all_iids))

        # Left pane contains only folders under root:all.
        self.assertEqual(widgets.folder_tree.get_children(""), (cet.ROOT_ALL_ID,))
        for fid in widgets._materialized_folder_iids:
            self.assertTrue(model.is_folder(fid))

        # Navigate into storydata (620 files) -> bounded 250 / 250 / 120 pages.
        group_id = "grp:asset_bundles:storydata"
        self.assertTrue(widgets.navigate_to(group_id))
        self.assertTrue(widgets.pager_frame.mapped)
        self.assertEqual(len(widgets.tree.get_children("")), 250)
        self.assertEqual(widgets.page_status_var.get(), "Page 1 / 3 (1-250 of 620)")
        self.assertEqual(widgets.btn_prev_page.state, "disabled")
        self.assertEqual(widgets.btn_next_page.state, "normal")

        self.assertTrue(widgets.go_next_page())
        self.assertEqual(len(widgets.tree.get_children("")), 250)
        self.assertEqual(widgets.page_status_var.get(), "Page 2 / 3 (251-500 of 620)")

        self.assertTrue(widgets.go_last_page())
        self.assertEqual(len(widgets.tree.get_children("")), 120)
        self.assertEqual(widgets.page_status_var.get(), "Page 3 / 3 (501-620 of 620)")
        self.assertEqual(widgets.btn_next_page.state, "disabled")
        self.assertEqual(widgets.btn_last_page.state, "disabled")

        self.assertTrue(widgets.go_prev_page())
        self.assertEqual(widgets.page_status_var.get(), "Page 2 / 3 (251-500 of 620)")
        self.assertTrue(widgets.go_first_page())
        self.assertEqual(widgets.page_status_var.get(), "Page 1 / 3 (1-250 of 620)")
        self.assertLessEqual(widgets.tree.max_top_level_children, 250)

        # Empty root hides pager strip cleanly.
        self.assertTrue(widgets.navigate_to("root:movie"))
        self.assertFalse(widgets.pager_frame.mapped)
        self.assertEqual(len(widgets.tree.get_children("")), 0)

        # Collapse All keeps root:all open; Expand Groups expands roots.
        widgets.collapse_all()
        self.assertTrue(widgets.folder_tree.item(cet.ROOT_ALL_ID)["open"])
        self.assertFalse(widgets.folder_tree.item("root:asset_bundles")["open"])
        widgets.expand_groups()
        self.assertTrue(widgets.folder_tree.item("root:asset_bundles")["open"])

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
        self.assertEqual(widgets.folder_tree.item("grp:sound:voice")["values"][0], "[x]")
        self.assertEqual(widgets.folder_tree.item("root:sound")["values"][0], "[-]")
        self.assertEqual(widgets.folder_tree.item(cet.ROOT_ALL_ID)["values"][0], "[-]")
        self.assertIn("1 file(s)", widgets.selection_summary_var.get())
        self.assertEqual(widgets.btn_send_to_download.state, "normal")

        plan = widgets.send_selection()
        self.assertEqual(plan.action, "single_standard")
        self.assertEqual(len(sent_plans), 1)

        widgets.clear_selection()
        self.assertEqual(widgets.folder_tree.item("root:sound")["values"][0], "[ ]")
        self.assertEqual(widgets.folder_tree.item(cet.ROOT_ALL_ID)["values"][0], "[ ]")
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")

    def test_gui_send_selection_handoff_routes_single_multi_cdb_mixed_and_large_batch(self) -> None:
        app = object.__new__(KyoukaAssetExplorerApp)
        app._busy = False
        app._active_capability_override = PresetCapabilityKind.DELTA
        app._clear_preset_selection = Mock()
        app._render_download_workspace = Mock()
        app._show_download_targets_tab = Mock()
        app._apply_exact_download_target = Mock(return_value=True)
        app._queue_metadata_targets = Mock(return_value=2)
        app._explorer_tab_widgets = Mock()
        app._explorer_tab_widgets.model.truth_version = 10071800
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

        # 1) Single standard target also uses the exact queue.
        ok_single = KyoukaAssetExplorerApp._handle_explorer_send_to_download(
            app, cet.build_explorer_handoff_plan([std1])
        )
        self.assertTrue(ok_single)
        app._apply_exact_download_target.assert_not_called()
        app._queue_metadata_targets.assert_called_once()
        self.assertEqual(app._queue_metadata_targets.call_args.kwargs["origin"], "explorer")
        self.assertEqual(app._queue_metadata_targets.call_args.kwargs["source_truth_version"], 10071800)
        self.assertEqual(app._queue_metadata_targets.call_args.args[0][0].raw_path, std1.raw_path)
        app._queue_metadata_targets.reset_mock()

        # 2) Multi standard + mixed CDB -> clears Delta/CDB lock, queues ONLY standard targets, warns on CDB.
        with patch("src.gui.messagebox.showwarning") as warn_box:
            ok_mixed = KyoukaAssetExplorerApp._handle_explorer_send_to_download(
                app, cet.build_explorer_handoff_plan([std1, std2, cdb1])
            )
        self.assertTrue(ok_mixed)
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

    def test_50k_right_pane_click_stress_is_bounded(self) -> None:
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
        self.assertEqual(len(widgets.tree.get_children("")), 250)

        rng = random.Random(0x5C50000)
        t0 = time.monotonic()
        with patch.object(
            model, "get_selected_targets", side_effect=AssertionError("must not sort targets")
        ), patch.object(
            model, "get_selection_summary", side_effect=AssertionError("must not build summary")
        ), patch.object(
            model, "_active_descendant_leaves", side_effect=AssertionError("must not scan leaves")
        ):
            for step in range(2_000):
                if step % 100 == 0 and step > 0:
                    widgets.go_next_page()
                page_rows = widgets.tree.get_children("")
                self.assertLessEqual(len(page_rows), 250)
                iid = rng.choice(page_rows)
                widgets.tree.reset_call_counts()
                widgets.folder_tree.reset_call_counts()
                widgets.handle_tree_click(region="tree", iid=iid, element="text")
                total_tk_calls = (
                    widgets.tree.item_calls
                    + widgets.tree.insert_calls
                    + widgets.tree.delete_calls
                    + widgets.folder_tree.item_calls
                )
                self.assertLessEqual(total_tk_calls, 8)
                self.assertEqual(widgets.tree.insert_calls, 0)
                self.assertEqual(widgets.tree.delete_calls, 0)
        elapsed = time.monotonic() - t0
        self.assertLess(elapsed, 3.0, msg=f"50k click stress took {elapsed:.2f}s")
        self.assertLessEqual(widgets.tree.max_top_level_children, 250)

        # Stats match brute-force summary exactly.
        stats = model.get_selection_stats()
        summary = model.get_selection_summary()
        self.assertEqual(stats.selected_count, summary.file_count)
        self.assertEqual(stats.selected_bytes, summary.total_bytes)

        # Bulk folder toggle & clear_selection stay bounded to materialized rows.
        widgets.tree.reset_call_counts()
        widgets.folder_tree.reset_call_counts()
        self.assertTrue(widgets.handle_item_activate("root:asset_bundles"))
        self.assertEqual(model.get_selection_stats().selected_count, 50_000)
        self.assertLess(widgets.tree.item_calls + widgets.folder_tree.item_calls, 300)

        widgets.tree.reset_call_counts()
        widgets.folder_tree.reset_call_counts()
        widgets.clear_selection()
        self.assertEqual(model.get_selection_stats().selected_count, 0)
        self.assertLess(widgets.tree.item_calls + widgets.folder_tree.item_calls, 300)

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

    def test_tree_click_double_click_and_keyboard_gestures(self) -> None:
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
        # Folder click in #0 or #2 navigates only, never bulk-selects.
        self.assertIsNone(
            widgets.handle_folder_click(region="tree", column="#0", iid=group_id, element="text")
        )
        self.assertEqual(widgets.current_folder_id, group_id)
        self.assertEqual(model.get_selection_stats().selected_count, 0)

        # Disclosure indicator click never toggles selection.
        self.assertIsNone(
            widgets.handle_folder_click(
                region="tree", column="#0", iid=group_id, element="Treeitem.indicator"
            )
        )
        self.assertEqual(model.get_selection_stats().selected_count, 0)

        children = widgets.tree.get_children("")
        self.assertEqual(len(children), 2)
        file0 = children[0]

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

        # Next page via pager strip loads items 3-4 cleanly without toggling.
        self.assertTrue(widgets.go_next_page())
        page2_children = widgets.tree.get_children("")
        self.assertEqual(len(page2_children), 2)
        self.assertEqual(model.get_check_state(page2_children[0]), "unchecked")

        # Clicking #1 (Sel) in folder_tree explicitly toggles all descendants without navigating.
        self.assertEqual(
            widgets.handle_folder_click(region="cell", column="#1", iid=group_id, element="text"),
            "break",
        )
        self.assertEqual(model.get_selection_stats().selected_count, 5)

        # Space on folder_tree toggles again -> 0 selected.
        self.assertEqual(widgets.handle_folder_key("space", group_id), "break")
        self.assertEqual(model.get_selection_stats().selected_count, 0)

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
        app._render_download_workspace = Mock()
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
        app._render_download_workspace.assert_called_once()
        self.assertEqual(app.manifest_filter_var.get(), "")
        self.assertEqual(app.bundle_filter_var.get(), "")
        self.assertEqual(app._queue_summary().source_badge, "From Explorer")
        self.assertTrue(app._queue_active())

        # _activate_cdb_panel_for_explorer falls back to CDB capability override on TclError.
        app._preset_entries = [{"id": "masterdata_cdb", "preset_kind": "cdb", "target_family": "cdb"}]
        app.preset_tree.selection_set.side_effect = tk.TclError("bad item")
        app._render_download_workspace.reset_mock()
        KyoukaAssetExplorerApp._activate_cdb_panel_for_explorer(app)
        self.assertIsNotNone(app._active_capability_override)
        self.assertEqual(app._active_capability_override.kind, PresetCapabilityKind.CDB)
        app._render_download_workspace.assert_called_once()

    def test_browse_explorer_focus_is_deferred_and_respects_tab_changes(self):
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = Mock()
        app.notebook = Mock()
        app.explorer_tab = "explorer"
        app.notebook.select.return_value = "explorer"
        widgets = app._explorer_tab_widgets = Mock(model=None)
        app._open_explorer_tab()
        widgets.btn_load_manifests.focus_set.assert_not_called()
        app.root.after_idle.call_args.args[0]()
        widgets.btn_load_manifests.focus_set.assert_called_once()
        widgets.btn_load_manifests.invoke.assert_not_called()
        widgets.model = object()
        app._open_explorer_tab()
        app.root.after_idle.call_args.args[0]()
        widgets.search_entry.focus_set.assert_called_once()
        app.notebook.select.return_value = "other"
        app.root.after_idle.call_args.args[0]()
        widgets.search_entry.focus_set.assert_called_once()

    def test_set_tree_version_selection_persistence_and_reset_tree(self) -> None:
        targets_full = [
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_cmn_103601.acb",
                size=1024,
                pool_token="sv1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/comic_001.unity3d",
                size=2048,
                content_md5="a" * 32,
                pool_token="c1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/wac_001.unity3d",
                size=2048,
                content_md5="b" * 32,
                pool_token="w1",
            ),
        ]
        widgets = _make_headless_explorer_widgets()
        model_v1 = cet.CdnExplorerTree.from_targets(targets_full, truth_version=10071800)
        widgets.set_tree(model_v1)
        gen_v1 = widgets.model_generation
        widgets.handle_item_activate("grp:sound:voice")
        widgets.navigate_to("grp:sound:voice")
        widgets.navigate_to("sub:asset_bundles:other:comic")
        self.assertEqual(model_v1.get_selection_stats().selected_count, 1)

        # Same TruthVersion refresh where comic subgroup disappeared falls back to grp:other,
        # filters back_stack, and preserves valid checked leaf IDs.
        targets_no_comic = [targets_full[0], targets_full[2]]
        model_v1_refresh = cet.CdnExplorerTree.from_targets(targets_no_comic, truth_version=10071800)
        widgets.schedule_filter()
        self.assertIsNotNone(widgets._search_after_id)
        widgets.set_tree(model_v1_refresh)
        self.assertIsNone(widgets._search_after_id)
        self.assertEqual(widgets.model_generation, gen_v1)
        self.assertEqual(model_v1_refresh.get_selection_stats().selected_count, 1)
        self.assertEqual(widgets.current_folder_id, "grp:asset_bundles:other")
        self.assertEqual(list(widgets.back_stack), [cet.ROOT_ALL_ID, "grp:sound:voice"])

        # Different TruthVersion increments model_generation, clears selection & history.
        model_v2 = cet.CdnExplorerTree.from_targets(targets_full, truth_version=10071900)
        widgets.set_tree(model_v2)
        self.assertEqual(widgets.model_generation, gen_v1 + 1)
        self.assertEqual(model_v2.get_selection_stats().selected_count, 0)
        self.assertEqual(widgets.current_folder_id, cet.ROOT_ALL_ID)
        self.assertEqual(list(widgets.back_stack), [])

        # reset_tree increments generation, cancels debounce, clears both panes, disables send.
        widgets.schedule_filter()
        self.assertIsNotNone(widgets._search_after_id)
        widgets.reset_tree("Settings changed — click Load Manifests")
        self.assertIsNone(widgets._search_after_id)
        self.assertEqual(widgets.model_generation, gen_v1 + 2)
        self.assertIsNone(widgets.model)
        self.assertEqual(widgets.tree.get_children(""), ())
        self.assertEqual(widgets.folder_tree.get_children(""), ())
        self.assertEqual(widgets.btn_send_to_download.state, "disabled")

    # ------------------------------------------------------------------
    # Wave 5C (1.0.112) Navigation, Global Search, Icons & Geometry Tests
    # ------------------------------------------------------------------
    def test_navigation_back_up_breadcrumb_state_machine(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/comic_001.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token="c1",
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_1.acb",
                size=200,
                pool_token="s1",
            ),
            cet.ExplorerTarget.create(
                root_key="movie",
                manifest_name="movie2manifest",
                raw_path="m/mv_1.usm",
                size=300,
                pool_token="m1",
            ),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets()
        widgets.set_tree(model)
        widgets.handle_item_activate("grp:sound:voice")
        self.assertEqual(widgets.btn_back.state, "disabled")
        self.assertEqual(widgets.btn_up.state, "disabled")

        # Programmatic select echo does not push history.
        self.assertFalse(widgets.on_folder_select(cet.ROOT_ALL_ID))
        self.assertEqual(len(widgets.back_stack), 0)

        # Same-folder navigate is a no-op.
        self.assertFalse(widgets.navigate_to(cet.ROOT_ALL_ID))

        # Back stack caps at 50 after 60 navigations and dedupes consecutive entries.
        cycle = ["root:asset_bundles", "root:sound", "root:movie"]
        for idx in range(60):
            widgets.navigate_to(cycle[idx % len(cycle)])
        self.assertEqual(len(widgets.back_stack), explorer_tab_module.BACK_STACK_LIMIT)
        self.assertEqual(widgets.btn_back.state, "normal")

        # Up walks sub -> grp -> root -> root:all -> disabled.
        widgets.navigate_to("sub:asset_bundles:other:comic")
        self.assertEqual(
            [fid for fid, _ in widgets.breadcrumb_segments()],
            [cet.ROOT_ALL_ID, "root:asset_bundles", "grp:asset_bundles:other", "sub:asset_bundles:other:comic"],
        )
        self.assertTrue(widgets.go_up())
        self.assertEqual(widgets.current_folder_id, "grp:asset_bundles:other")
        self.assertTrue(widgets.go_up())
        self.assertEqual(widgets.current_folder_id, "root:asset_bundles")
        self.assertTrue(widgets.go_up())
        self.assertEqual(widgets.current_folder_id, cet.ROOT_ALL_ID)
        self.assertEqual(widgets.btn_up.state, "disabled")
        self.assertFalse(widgets.go_up())

        # Back skips invalid IDs cleanly.
        widgets.back_stack.append("grp:invalid:missing")
        self.assertTrue(widgets.go_back())
        self.assertEqual(widgets.current_folder_id, "root:asset_bundles")

        # Navigation never modifies selection.
        self.assertEqual(model.get_selection_stats().selected_count, 1)

    def test_global_search_cross_root_and_folder_narrowing_transitions(self) -> None:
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
                size=100,
                content_md5="a" * 32,
                pool_token="u1",
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_cmn_103601.acb",
                size=200,
                pool_token="v1",
            ),
            cet.ExplorerTarget.create(
                root_key="movie",
                manifest_name="movie2manifest",
                raw_path="m/movie_999.usm",
                size=300,
                pool_token="m1",
            ),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(resolve_alias_catalog=lambda: catalog)
        widgets.set_tree(model)

        # Path 1: Untouched search -> Clear Filter returns to pre-search folder.
        widgets.navigate_to("grp:movie:other_movie")
        widgets.apply_filter("kyouka")
        self.assertEqual(widgets.resolve_item_scope()[2], "global")
        self.assertIn("CDN Search (2): 'kyouka'", widgets.right_header_var.get())
        self.assertEqual(widgets.breadcrumb_var.get(), "CDN > Search Results")
        self.assertEqual(widgets.btn_up.state, "disabled")
        self.assertIn("folder", widgets.tree.cget("displaycolumns"))
        self.assertEqual(len(widgets.tree.get_children("")), 2)
        self.assertNotIn("grp:movie:other_movie", widgets._materialized_folder_iids)
        self.assertTrue(widgets.alias_banner_label.mapped)
        self.assertTrue(all(not i.startswith("banner") for i in widgets._iter_materialized_iids()))

        widgets.clear_search()
        self.assertEqual(widgets.current_folder_id, "grp:movie:other_movie")
        self.assertEqual(widgets.resolve_item_scope()[2], "folder")
        self.assertEqual(len(widgets.tree.get_children("")), 1)

        # Path 2: Global search -> click Left folder to narrow -> click root:all -> Clear Filter stays
        # on navigated folder, and Back returns to pre-search folder then earlier history!
        widgets.apply_filter("kyouka")
        widgets.handle_folder_click(
            region="tree", column="#0", iid="grp:sound:voice", element="text"
        )
        self.assertEqual(widgets.resolve_item_scope()[2], "narrowed")
        self.assertEqual(widgets.current_folder_id, "grp:sound:voice")
        self.assertEqual(len(widgets.tree.get_children("")), 1)
        self.assertIn("Search Results", widgets.breadcrumb_var.get())
        self.assertEqual(widgets.btn_up.state, "normal")

        # Clicking CDN breadcrumb widens back to global search.
        self.assertTrue(widgets._on_breadcrumb_slot_click(0))
        self.assertEqual(widgets.resolve_item_scope()[2], "global")
        self.assertEqual(len(widgets.tree.get_children("")), 2)

        # Narrow again to grp:sound:voice, then Clear Filter stays on grp:sound:voice unfiltered
        # and pushes pre-search grp:movie:other_movie onto unfiltered back_stack.
        widgets.handle_folder_click(
            region="tree", column="#0", iid="grp:sound:voice", element="text"
        )
        widgets.clear_search()
        self.assertEqual(widgets.current_folder_id, "grp:sound:voice")
        self.assertTrue(widgets.go_back())
        self.assertEqual(widgets.current_folder_id, "grp:movie:other_movie")
        self.assertTrue(widgets.go_back())
        self.assertEqual(widgets.current_folder_id, cet.ROOT_ALL_ID)

        # Clicking already-active root:all in global mode is a pure no-op preserving Clear Filter.
        widgets.navigate_to("grp:movie:other_movie")
        widgets.apply_filter("kyouka")
        self.assertEqual(widgets.folder_tree.selection(), (cet.ROOT_ALL_ID,))
        self.assertIsNone(
            widgets.handle_folder_click(
                region="tree", column="#0", iid=cet.ROOT_ALL_ID, element="text"
            )
        )
        self.assertFalse(widgets._navigated_during_filter)
        self.assertEqual(widgets.btn_back.state, "disabled")
        widgets.clear_search()
        self.assertEqual(widgets.current_folder_id, "grp:movie:other_movie")

        # Zero-match search still renders root:all at 0/N without crashing.
        widgets.apply_filter("no_such_match_xyz")
        self.assertIn(cet.ROOT_ALL_ID, widgets._materialized_folder_iids)
        self.assertEqual(widgets.folder_tree.item(cet.ROOT_ALL_ID)["values"][1], "0/3")
        self.assertEqual(len(widgets.tree.get_children("")), 0)

    def test_filtered_navigation_matrix_traces_and_set_tree_hygiene(self) -> None:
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
                size=100,
                content_md5="a" * 32,
                pool_token="u1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/comic_001.unity3d",
                size=110,
                content_md5="b" * 32,
                pool_token="c1",
            ),
            cet.ExplorerTarget.create(
                root_key="sound",
                manifest_name="soundmanifest",
                raw_path="v/vo_cmn_103601.acb",
                size=200,
                pool_token="v1",
            ),
            cet.ExplorerTarget.create(
                root_key="movie",
                manifest_name="movie2manifest",
                raw_path="m/movie_999.usm",
                size=300,
                pool_token="m1",
            ),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(
            resolve_alias_catalog=lambda: catalog, page_size=1
        )
        widgets.set_tree(model)

        # Trace A: unfiltered grp:asset_bundles:unit -> apply_filter("kyouka") -> narrow to grp:sound:voice
        # -> < Back returns to global "CDN > Search Results" (NOT sideways to grp:asset_bundles:unit).
        widgets.navigate_to("grp:asset_bundles:unit")
        widgets.apply_filter("kyouka")
        self.assertEqual(widgets.btn_back.state, "disabled")
        self.assertTrue(widgets.navigate_to("grp:sound:voice"))
        self.assertEqual(list(widgets._filter_back_stack), [cet.ROOT_ALL_ID])
        self.assertEqual(widgets.btn_back.state, "normal")
        self.assertTrue(widgets.go_back())
        self.assertEqual(widgets.resolve_item_scope()[2], "global")
        self.assertEqual(widgets.breadcrumb_var.get(), "CDN > Search Results")
        self.assertEqual(widgets.btn_back.state, "disabled")

        # Trace B: unfiltered grp:sound:voice -> apply_filter("kyouka") -> click grp:sound:voice
        # -> btn_back MUST be enabled and return to "CDN > Search Results".
        widgets.clear_search()
        widgets.navigate_to("grp:sound:voice")
        widgets.apply_filter("kyouka")
        self.assertEqual(widgets.btn_back.state, "disabled")
        self.assertIsNone(
            widgets.handle_folder_click(
                region="tree", column="#0", iid="grp:sound:voice", element="text"
            )
        )
        self.assertEqual(widgets.resolve_item_scope()[2], "narrowed")
        self.assertEqual(widgets.btn_back.state, "normal")
        self.assertTrue(widgets.go_back())
        self.assertEqual(widgets.resolve_item_scope()[2], "global")
        self.assertEqual(widgets.breadcrumb_var.get(), "CDN > Search Results")

        # go_up() while filtered walks grp:sound:voice -> root:sound -> ROOT_ALL_ID via _filter_back_stack.
        self.assertTrue(widgets.navigate_to("grp:sound:voice"))
        self.assertTrue(widgets.go_up())
        self.assertEqual(widgets.resolve_item_scope()[0], "root:sound")
        self.assertTrue(widgets.go_up())
        self.assertEqual(widgets.resolve_item_scope()[0], cet.ROOT_ALL_ID)
        self.assertFalse(widgets.go_up())

        # Query edit while already filtered clears _filter_back_stack & resets narrowed scope.
        self.assertTrue(widgets.navigate_to("grp:sound:voice"))
        self.assertTrue(widgets._filter_back_stack)
        widgets.apply_filter("103601")
        self.assertEqual(list(widgets._filter_back_stack), [])
        self.assertEqual(widgets._search_scope_folder_id, cet.ROOT_ALL_ID)
        self.assertFalse(widgets._navigated_during_filter)
        self.assertEqual(widgets.page_offset, 0)

        # Trace C: mixed valid + 0-match unfiltered history stays intact via dedicated _filter_back_stack.
        widgets.clear_search()
        widgets.back_stack.clear()
        widgets.navigate_to("grp:asset_bundles:unit")
        widgets.navigate_to("sub:asset_bundles:other:comic")
        widgets.navigate_to("grp:sound:voice")
        unfiltered_hist_before = list(widgets.back_stack)
        widgets.apply_filter("movie_999")
        self.assertEqual(widgets.btn_back.state, "disabled")
        self.assertFalse(widgets.go_back())
        # Zero-match non-root folders are not navigable while filtered.
        self.assertFalse(widgets.navigate_to("grp:asset_bundles:unit"))
        self.assertFalse(widgets.navigate_to("sub:asset_bundles:other:comic"))
        self.assertEqual(list(widgets.back_stack), unfiltered_hist_before)
        # Clear Filter restores pre-filter folder and full unfiltered back_stack.
        widgets.clear_search()
        self.assertEqual(widgets.current_folder_id, "grp:sound:voice")
        self.assertEqual(list(widgets.back_stack), unfiltered_hist_before)

        # set_tree(same_tv=True): 0-match fallback normalizes scope to ROOT_ALL_ID & resets page_offset.
        widgets.apply_filter("103601")
        widgets.navigate_to("grp:sound:voice")
        self.assertEqual(widgets._search_scope_folder_id, "grp:sound:voice")
        widgets.page_offset = 1
        # Remove voice 103601 in same-TV refresh -> grp:sound:voice disappears/0-match.
        model_no_voice = cet.CdnExplorerTree.from_targets([targets[0], targets[1]], truth_version=10071800)
        widgets.set_tree(model_no_voice)
        self.assertEqual(widgets._search_scope_folder_id, cet.ROOT_ALL_ID)
        self.assertEqual(widgets.resolve_item_scope()[0], cet.ROOT_ALL_ID)
        self.assertEqual(widgets.page_offset, 0)

        # set_tree(same_tv=False): clears stale filter_result even with active query in search_var.
        widgets.navigate_to("grp:asset_bundles:unit")
        model_v2 = cet.CdnExplorerTree.from_targets(targets, truth_version=10071900)
        widgets.set_tree(model_v2)
        self.assertIsNotNone(widgets.filter_result)
        self.assertEqual(widgets._search_scope_folder_id, cet.ROOT_ALL_ID)
        self.assertFalse(widgets._navigated_during_filter)
        self.assertEqual(list(widgets._filter_back_stack), [])

    def test_primary_column_first_click_flip_raw_toggle_and_breadcrumbs(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/comic_001.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token="c1",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/comic_002.unity3d",
                size=200,
                content_md5="b" * 32,
                pool_token="c2",
            ),
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path="a/comic_003.unity3d",
                size=300,
                content_md5="c" * 32,
                pool_token="c3",
            ),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(page_size=2)
        widgets.set_tree(model)

        # First click on #0 in default friendly mode flips immediately instead of visual no-op.
        self.assertEqual(widgets.sort_key, "path")
        self.assertFalse(widgets.sort_desc)
        widgets.sort_by_column("#0")
        self.assertEqual(widgets.sort_key, "name")
        self.assertTrue(widgets.sort_desc)
        self.assertEqual(widgets.tree.heading("#0")["text"], "Name / Path v")
        self.assertEqual(
            [widgets.tree.item(iid)["text"] for iid in widgets.tree.get_children("")],
            ["[ ] comic_003.unity3d", "[ ] comic_002.unity3d"],
        )

        # Second click flips back ascending.
        widgets.sort_by_column("#0")
        self.assertEqual(widgets.sort_key, "name")
        self.assertFalse(widgets.sort_desc)
        self.assertEqual(widgets.tree.heading("#0")["text"], "Name / Path ^")

        # Raw toggle remaps "name" -> "path" and resets page_offset to 0 on resort.
        widgets.go_next_page()
        self.assertEqual(widgets.page_offset, 2)
        widgets.raw_path_var.set(True)
        widgets.toggle_raw_path()
        self.assertEqual(widgets.sort_key, "path")
        self.assertEqual(widgets.page_offset, 0)

        # Switching from another column to #0 starts ascending.
        widgets.sort_by_column("size")
        self.assertEqual(widgets.sort_key, "size")
        widgets.sort_by_column("#0")
        self.assertEqual(widgets.sort_key, "path")
        self.assertFalse(widgets.sort_desc)

        # truncate_breadcrumb_label edge cases 0..18.
        sample_lbl = "Story & Bond CG Illustrations (still)"
        self.assertEqual(explorer_tab_module.truncate_breadcrumb_label(sample_lbl, 0), "")
        self.assertEqual(explorer_tab_module.truncate_breadcrumb_label(sample_lbl, 1), "S")
        self.assertEqual(explorer_tab_module.truncate_breadcrumb_label(sample_lbl, 2), "St")
        self.assertEqual(explorer_tab_module.truncate_breadcrumb_label(sample_lbl, 3), "Sto")
        for n in range(4, 19):
            trunc = explorer_tab_module.truncate_breadcrumb_label(sample_lbl, n)
            self.assertLessEqual(len(trunc), n)
            self.assertTrue(trunc.endswith("..."))
        self.assertEqual(explorer_tab_module.truncate_breadcrumb_label("CDN", 15), "CDN")

        # Breadcrumb button shows truncated label while tooltip & breadcrumb_var keep full labels.
        widgets.raw_path_var.set(False)
        widgets.toggle_raw_path()
        widgets.navigate_to("sub:asset_bundles:other:comic")
        self.assertIn("Four-Panel Comics (comic)", widgets.breadcrumb_var.get())
        self.assertIn("Four-Panel Comics (comic)", widgets._breadcrumb_slot_tooltip(3))
        self.assertLessEqual(
            len(widgets.breadcrumb_buttons[3].configured[-1]["text"]),
            explorer_tab_module.BREADCRUMB_MAX_LABEL_CHARS,
        )

        # Headless #1 click moves focus & calls focus_set() without changing selection(); double-click breaks.
        widgets.folder_tree.reset_call_counts()
        sel_before = widgets.folder_tree.selection()
        self.assertEqual(
            widgets.handle_folder_click(
                region="cell", column="#1", iid="grp:asset_bundles:other", element="text"
            ),
            "break",
        )
        self.assertEqual(widgets.folder_tree.focus(), "grp:asset_bundles:other")
        self.assertGreaterEqual(widgets.folder_tree.focus_set_calls, 1)
        self.assertEqual(widgets.folder_tree.selection(), sel_before)
        self.assertEqual(
            widgets.handle_folder_double_click(
                region="cell", column="#1", iid="grp:asset_bundles:other", element="text"
            ),
            "break",
        )
        self.assertIsNone(
            widgets.handle_folder_double_click(
                region="tree", column="#0", iid="grp:asset_bundles:other", element="text"
            )
        )

    def test_zero_auto_download_on_navigation_paging_sort_filter_reload(self) -> None:
        on_load = Mock()
        on_send = Mock()
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:04d}.unity3d",
                size=100 + idx,
                content_md5="a" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(300)
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(
            on_load_manifests=on_load,
            on_send_selection=on_send,
            page_size=100,
        )
        widgets.set_tree(model)
        widgets.navigate_to("grp:asset_bundles:storydata")
        widgets.go_next_page()
        widgets.sort_by_column("size")
        widgets.apply_filter("001")
        widgets.clear_search()
        widgets.set_tree(cet.CdnExplorerTree.from_targets(targets, truth_version=10071800))
        on_load.assert_not_called()
        on_send.assert_not_called()

    def test_checkbox_toggle_updates_in_place_without_reinsert(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:04d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(10)
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets()
        widgets.set_tree(model)
        before_iids = widgets.tree.get_children("")
        widgets.tree.reset_call_counts()
        widgets.folder_tree.reset_call_counts()

        widgets.handle_tree_click(region="tree", iid=before_iids[0], element="text")
        self.assertEqual(widgets.tree.insert_calls, 0)
        self.assertEqual(widgets.tree.delete_calls, 0)
        self.assertEqual(widgets.tree.item_calls, 1)
        self.assertLessEqual(widgets.folder_tree.item_calls, 4)
        self.assertEqual(widgets.tree.get_children(""), before_iids)
        self.assertTrue(widgets.tree.item(before_iids[0])["text"].startswith("[x] "))

    def test_raw_path_toggle_in_place_preserves_history_page_selection(self) -> None:
        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="storydata_assetmanifest",
                raw_path=f"a/storydata_{idx:04d}.unity3d",
                size=100,
                content_md5="a" * 32,
                pool_token=f"p{idx}",
            )
            for idx in range(30)
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(page_size=10)
        widgets.set_tree(model)
        widgets.navigate_to("grp:asset_bundles:storydata")
        widgets.go_next_page()
        first_row = widgets.tree.get_children("")[0]
        widgets.handle_item_activate(first_row)

        hist_before = list(widgets.back_stack)
        offset_before = widgets.page_offset
        widgets.tree.reset_call_counts()

        widgets.raw_path_var.set(True)
        widgets.toggle_raw_path()
        self.assertEqual(list(widgets.back_stack), hist_before)
        self.assertEqual(widgets.page_offset, offset_before)
        self.assertEqual(model.get_selection_stats().selected_count, 1)
        self.assertEqual(widgets.tree.insert_calls, 0)
        self.assertIn("a/storydata_", widgets.tree.item(first_row)["text"])
        self.assertIn("a/storydata_*", widgets.breadcrumb_var.get())

    def test_pure_geometry_helpers_and_icon_specs_wcag_contrast(self) -> None:
        # Dynamic banner wraplength NEVER exceeds container width.
        self.assertEqual(explorer_tab_module.compute_banner_wraplength(200), 164)
        self.assertEqual(explorer_tab_module.compute_banner_wraplength(356), 320)
        self.assertEqual(explorer_tab_module.compute_banner_wraplength(1000), 964)
        self.assertEqual(explorer_tab_module.compute_banner_wraplength(10), 1)

        # Sash degrades proportionally on narrow widths and clamps cleanly on wide widths.
        self.assertEqual(explorer_tab_module.compute_initial_sash(500, 216, 320, 6), 140)
        self.assertEqual(explorer_tab_module.compute_initial_sash(770, 216, 320, 6), 216)
        self.assertEqual(explorer_tab_module.compute_initial_sash(960, 216, 320, 6), 269)
        self.assertEqual(explorer_tab_module.compute_initial_sash(1200, 216, 320, 6), 336)

        # Startup DPI icon sizing & rowheight.
        self.assertEqual(explorer_icons_module.compute_icon_px(96.0 / 72.0), 16)
        self.assertEqual(explorer_icons_module.compute_icon_px(120.0 / 72.0), 20)
        self.assertEqual(explorer_icons_module.compute_icon_px(144.0 / 72.0), 24)
        self.assertEqual(explorer_icons_module.compute_explorer_rowheight(15, 24), 30)
        self.assertEqual(explorer_icons_module.compute_explorer_rowheight(28, 16), 34)

        # Pure 6-icon specs: bounds, non-empty strokes at 16/20/24, distinctness, WCAG >= 3.0:1.
        def _rel_lum(hex_color: str) -> float:
            rgb = [int(hex_color[i : i + 2], 16) / 255.0 for i in (1, 3, 5)]
            lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
            return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

        def _contrast(c1: str, c2: str) -> float:
            l1, l2 = _rel_lum(c1), _rel_lum(c2)
            hi, lo = max(l1, l2), min(l1, l2)
            return (hi + 0.05) / (lo + 0.05)

        self.assertEqual(len(explorer_icons_module.EXPLORER_ICON_KEYS), 6)
        self.assertEqual(
            len(set(explorer_icons_module.ICON_SPECS.values())),
            len(explorer_icons_module.EXPLORER_ICON_KEYS),
        )
        for key in explorer_icons_module.EXPLORER_ICON_KEYS:
            border = explorer_icons_module.ICON_BORDER_COLORS[key]
            self.assertGreaterEqual(_contrast(border, "#FFFFFF"), 3.0, msg=f"{key} vs white")
            self.assertGreaterEqual(_contrast(border, "#9474C8"), 3.0, msg=f"{key} vs accent")
            for rect in explorer_icons_module.ICON_SPECS[key]:
                self.assertNotEqual(rect[4].upper(), "#9474C8")
                for px in (16, 20, 24):
                    x0, y0, x1, y1 = explorer_icons_module.scale_rect(rect, px)
                    self.assertGreaterEqual(x0, 0)
                    self.assertGreaterEqual(y0, 0)
                    self.assertLessEqual(x1, px)
                    self.assertLessEqual(y1, px)
                    self.assertGreater(x1, x0)
                    self.assertGreater(y1, y0)
            # Pixel-level outer-perimeter silhouette check: every opaque outer-edge pixel
            # (adjacent to transparent or out-of-bounds 4-neighbor) must equal dark-ink border.
            for px in (16, 20, 24):
                grid = explorer_icons_module.rasterize_icon_grid(key, px)
                opaque = [c for row in grid for c in row if c is not None]
                self.assertIn(border, opaque)
                for y in range(px):
                    for x in range(px):
                        color = grid[y][x]
                        if color is None:
                            continue
                        is_outer = any(
                            nx < 0 or ny < 0 or nx >= px or ny >= px or grid[ny][nx] is None
                            for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))
                        )
                        if is_outer:
                            self.assertEqual(
                                color,
                                border,
                                msg=f"{key}@{px} pixel ({x},{y}) expected border {border}, got {color}",
                            )

    def test_real_tk_two_pane_icons_dpi_smoke(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        try:
            root.geometry("980x680+9000+9000")
            from tkinter import ttk

            sent: list[cet.ExplorerHandoffPlan] = []
            widgets = explorer_tab_module.build_explorer_tab(
                root,
                on_load_manifests=lambda _f: None,
                on_send_selection=sent.append,
                page_size=250,
            )
            widgets.container.pack(fill="both", expand=True)
            # Unmapped place_initial_sash() without width_override returns None and does not lock.
            self.assertIsNone(widgets.place_initial_sash())
            self.assertFalse(widgets._sash_placed)

            # 2-pane tk.PanedWindow with explicit minsizes & post-map sash placement.
            self.assertIsInstance(widgets.paned, tk.PanedWindow)
            self.assertEqual(len(widgets.paned.panes()), 2)
            self.assertEqual(
                int(widgets.paned.panecget(widgets.folder_tree_frame, "minsize")),
                widgets.left_min_px,
            )
            # Narrow width_override places proportionally without locking _sash_placed.
            narrow_x = widgets.place_initial_sash(width_override=260)
            self.assertIsNotNone(narrow_x)
            self.assertFalse(widgets._sash_placed)

            sash_x = widgets.place_initial_sash(width_override=1000)
            self.assertIsNotNone(sash_x)
            self.assertTrue(widgets._sash_placed)
            self.assertGreaterEqual(sash_x, widgets.left_min_px)
            self.assertLessEqual(sash_x, 1000 - widgets.right_min_px - widgets.sash_width_px)

            # Right Treeview uses show="tree headings" so #0 renders icons + checkboxes.
            show_val = str(widgets.tree.cget("show"))
            self.assertIn("tree", show_val)
            self.assertIn("headings", show_val)

            # 6 programmatic PhotoImage icons sized to icon_px + DPI rowheight.
            self.assertEqual(set(widgets._icon_images.keys()), set(explorer_icons_module.EXPLORER_ICON_KEYS))
            for img in widgets._icon_images.values():
                self.assertEqual(img.width(), widgets.icon_px)
                self.assertEqual(img.height(), widgets.icon_px)
            style = ttk.Style(widgets.container)
            rh = int(style.lookup("Explorer.Treeview", "rowheight"))
            self.assertGreaterEqual(rh, widgets.icon_px + 6)

            # 600 targets with pipe-bearing target_id stay bounded to <= 250 Right rows.
            targets = [
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="storydata_assetmanifest",
                    raw_path=f"a/storydata_{idx:05d}.unity3d",
                    size=100,
                    content_md5="a" * 32,
                    pool_token=f"tok_{idx}",
                )
                for idx in range(600)
            ]
            model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
            widgets.set_tree(model)
            root.update()
            children = widgets.tree.get_children("")
            self.assertEqual(len(children), 250)
            self.assertIn("|", children[0])
            row_img = widgets.tree.item(children[0], "image")
            self.assertTrue(bool(row_img))

            # search_entry has no BackSpace/Space/Return override from Explorer panes.
            self.assertEqual(str(widgets.search_entry.bind("<BackSpace>") or ""), "")
            self.assertEqual(str(widgets.search_entry.bind("<space>") or ""), "")
            self.assertEqual(str(widgets.search_entry.bind("<Return>") or ""), "")

            # Real-Tk identify_column / identify_element calls succeed cleanly on both panes.
            self.assertIsInstance(str(widgets.folder_tree.identify_column(10)), str)
            self.assertIsInstance(str(widgets.folder_tree.identify_element(10, 10)), str)
            self.assertIsInstance(str(widgets.tree.identify_column(10)), str)
            self.assertIsInstance(str(widgets.tree.identify_element(10, 10)), str)

            # Real-Tk #1 (Sel) click moves focus from search_entry -> folder_tree without navigating,
            # lets Space & Toggle Check act on clicked folder, and blocks double/triple-click expand.
            try:
                root.focus_force()
            except tk.TclError:
                pass
            widgets.search_entry.focus_set()
            root.update()
            grp_id = "grp:asset_bundles:storydata"
            widgets.folder_tree.item(grp_id, open=False)
            root.update()
            bbox = widgets.folder_tree.bbox(grp_id, "check")
            self.assertTrue(bool(bbox))
            cx = bbox[0] + max(1, bbox[2] // 2)
            cy = bbox[1] + max(1, bbox[3] // 2)
            widgets.folder_tree.event_generate("<Button-1>", x=cx, y=cy)
            root.update()
            self.assertEqual(widgets.folder_tree.focus(), grp_id)
            self.assertIs(widgets.container.focus_lastfor(), widgets.folder_tree)
            self.assertEqual(widgets.current_folder_id, cet.ROOT_ALL_ID)
            self.assertEqual(model.get_selection_stats().selected_count, 600)

            # Space toggles clicked folder back to 0 without typing into search_entry.
            widgets.folder_tree.event_generate("<space>")
            root.update()
            self.assertEqual(model.get_selection_stats().selected_count, 0)
            self.assertEqual(widgets.search_var.get(), "")

            # Rapid double/triple click on #1 never flips folder open state.
            for _ in range(4):
                widgets.folder_tree.event_generate("<Button-1>", x=cx, y=cy)
                widgets.folder_tree.event_generate("<ButtonRelease-1>", x=cx, y=cy)
            root.update()
            self.assertFalse(bool(widgets.folder_tree.item(grp_id, "open")))
            widgets.clear_selection()

            # Toggle Check button follows _last_focus_pane (folders vs items).
            widgets._last_focus_pane = "folders"
            widgets.folder_tree.focus(grp_id)
            self.assertTrue(widgets.toggle_focused_check())
            self.assertEqual(model.get_selection_stats().selected_count, 600)
            widgets._last_focus_pane = "items"
            widgets.tree.focus(children[0])
            self.assertTrue(widgets.toggle_focused_check())
            self.assertEqual(model.get_selection_stats().selected_count, 599)

            # Multi-highlight <<TreeviewSelect>> flush does not push history or navigate.
            hist_before = list(widgets.back_stack)
            widgets.apply_filter("storydata_000")
            widgets._highlight_left_folder("root:asset_bundles")
            widgets._highlight_left_folder(cet.ROOT_ALL_ID)
            root.update()
            self.assertEqual(list(widgets.back_stack), hist_before)
            self.assertFalse(widgets._navigated_during_filter)
            self.assertEqual(widgets._search_scope_folder_id, cet.ROOT_ALL_ID)

            # Pending search timer, search_var write trace & PhotoImages clear idempotently on destroy.
            self.assertTrue(bool(widgets.search_var.trace_info()))
            widgets.schedule_filter()
            self.assertIsNotNone(widgets._search_after_id)
            widgets.container.destroy()
            root.update()
            widgets.dispose()  # Idempotent second call.
            self.assertIsNone(widgets._search_after_id)
            self.assertEqual(widgets._icon_images, {})
            self.assertEqual(widgets.search_var.trace_info(), [])
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_real_tk_narrow_980x680_and_150_dpi_geometry(self) -> None:
        from tkinter import ttk

        targets = [
            cet.ExplorerTarget.create(
                root_key="asset_bundles",
                manifest_name="misc_assetmanifest",
                raw_path=f"a/comic_{idx:04d}.unity3d",
                size=100 + idx,
                content_md5="a" * 32,
                pool_token=f"t{idx}",
            )
            for idx in range(600)
        ]

        for scaling_override in (None, 2.0):
            try:
                root = tk.Tk()
            except tk.TclError as exc:
                self.skipTest(f"Tk display unavailable: {exc}")
            orig_scaling = float(root.tk.call("tk", "scaling"))
            try:
                root.geometry("980x680+9000+9000")
                if scaling_override is not None:
                    root.tk.call("tk", "scaling", scaling_override)
                widgets = explorer_tab_module.build_explorer_tab(
                    root,
                    on_load_manifests=lambda _f: None,
                    on_send_selection=lambda _p: None,
                    page_size=250,
                )
                widgets.container.pack(fill="both", expand=True)
                model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
                widgets.set_tree(model)
                widgets.apply_filter("comic")
                root.update_idletasks()
                address_bar = widgets.btn_back.master
                self.assertLessEqual(widgets.container.winfo_reqwidth(), 940)
                self.assertLessEqual(address_bar.winfo_reqwidth(), 940)
                self.assertLessEqual(
                    widgets.folder_tree_frame.winfo_reqwidth(),
                    widgets.left_min_px,
                )
                self.assertLessEqual(
                    widgets.pager_frame.winfo_reqwidth(),
                    widgets.right_min_px,
                )

                # Deep 4-level path + Search Results still stays within 940px / 980px window.
                widgets.navigate_to("sub:asset_bundles:other:comic")
                root.update_idletasks()
                self.assertLessEqual(widgets.container.winfo_reqwidth(), 940)
                self.assertLessEqual(address_bar.winfo_reqwidth(), 940)
                root.update()
                self.assertLessEqual(widgets.container.winfo_width(), 980)
                self.assertGreaterEqual(widgets.paned.winfo_height(), 120)
                self.assertLessEqual(address_bar.winfo_reqwidth(), 940)
                self.assertLessEqual(
                    widgets.folder_tree_frame.winfo_reqwidth(),
                    widgets.left_min_px,
                )
                self.assertLessEqual(
                    widgets.pager_frame.winfo_reqwidth(),
                    widgets.right_min_px,
                )

                # Scoped ExplorerBreadcrumb.Toolbutton background matches Card.TFrame or surface.
                style = ttk.Style(widgets.container)
                expected_bg = (
                    str(style.lookup("Card.TFrame", "background") or "").strip()
                    or explorer_tab_module.DEFAULT_EXPLORER_SURFACE_COLOR
                )
                self.assertEqual(
                    str(style.lookup("ExplorerBreadcrumb.Toolbutton", "background") or ""),
                    expected_bg,
                )
            finally:
                try:
                    root.tk.call("tk", "scaling", orig_scaling)
                except tk.TclError:
                    pass
                try:
                    root.destroy()
                except tk.TclError:
                    pass

    def test_wave5a_5c_explorer_tooltips_and_1px_contrast_borders(self) -> None:
        from tkinter import ttk
        from src.gui import COLORS, KyoukaAssetExplorerApp
        from src.ui.explorer_tab import build_bordered_tree_frame

        try:
            root = tk.Tk()
            root.geometry("980x680+9000+9000")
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
            # Both Left and Right panes use 1px contrast border via tk.Frame.
            for frame in (widgets.folder_tree_frame, widgets.tree_frame):
                self.assertIsInstance(frame, tk.Frame)
                self.assertEqual(int(frame.cget("highlightthickness")), 1)
                self.assertEqual(str(frame.cget("highlightbackground")), COLORS["border"])
                self.assertEqual(int(frame.cget("bd")), 0)

            reusable = build_bordered_tree_frame(root, border_color="#123456", surface_color="#FFFFFF")
            self.assertIsInstance(reusable, tk.Frame)
            self.assertEqual(int(reusable.cget("highlightthickness")), 1)
            self.assertEqual(str(reusable.cget("highlightbackground")), "#123456")

            # Load sample model and navigate to activate breadcrumb slots, then audit ALL tooltips.
            sample = [
                cet.ExplorerTarget.create(
                    root_key="asset_bundles",
                    manifest_name="misc_assetmanifest",
                    raw_path="a/comic_001.unity3d",
                    size=100,
                    content_md5="a" * 32,
                    pool_token="c1",
                )
            ]
            widgets.set_tree(cet.CdnExplorerTree.from_targets(sample, truth_version=10071800))
            widgets.navigate_to("sub:asset_bundles:other:comic")
            widgets.place_initial_sash(width_override=960)
            root.update()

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
            # Includes toolbar, Back/Up, 4 breadcrumb slots, 2 Treeviews, 4 pager buttons, bottom bar.
            self.assertGreaterEqual(len(interactive), 22)
            for w in interactive:
                self.assertIn(w, app._explicit_widget_tooltips)
                self.assertTrue(getattr(w, "_kyouka_tooltip_attached", False))
                # Passing event=None via _tooltip_widget_text must never crash.
                tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, w)
                self.assertTrue(tip.strip())
                for phrase in banned:
                    self.assertNotIn(phrase, tip)

            # Truncated labels also expose full-text tooltips.
            for lbl_widget in (
                widgets.truth_version_label,
                widgets.right_header_label,
                widgets.page_status_label,
                widgets.selection_summary_label,
            ):
                self.assertIn(lbl_widget, app._explicit_widget_tooltips)
                self.assertTrue(KyoukaAssetExplorerApp._tooltip_widget_text(app, lbl_widget).strip())

            folder_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, widgets.folder_tree).casefold()
            self.assertIn("expand", folder_tip)
            self.assertIn("collapse", folder_tip)
            self.assertIn("sel", folder_tip)
            self.assertIn("space", folder_tip)

            tree_tip = KyoukaAssetExplorerApp._tooltip_widget_text(app, widgets.tree).casefold()
            self.assertIn("space", tree_tip)
            self.assertIn("checked", tree_tip)
            self.assertIn("focused", tree_tip)
            self.assertIn("sort", tree_tip)

            # Heading-region tooltips with synthetic non-None events across all columns.
            left_provider = app._explicit_widget_tooltips[widgets.folder_tree]
            left_cols: dict[str, str] = {}
            for x in range(4, max(20, widgets.folder_tree.winfo_width()), 8):
                if widgets.folder_tree.identify_region(x, 8) == "heading":
                    col = str(widgets.folder_tree.identify_column(x) or "")
                    if col and col not in left_cols:
                        left_cols[col] = left_provider(SimpleNamespace(x=x, y=8))
            self.assertEqual(set(left_cols.keys()), {"#0", "#1", "#2"})
            for tip_text in left_cols.values():
                self.assertTrue(tip_text.strip())

            # Show all 5 Right columns (global mode) and probe heading-region tooltips.
            widgets.apply_filter("comic")
            right_provider = app._explicit_widget_tooltips[widgets.tree]
            right_cols: dict[str, str] = {}
            for scroll_pos in (0.0, 1.0):
                widgets.tree.xview_moveto(scroll_pos)
                root.update()
                for x in range(4, max(20, widgets.tree.winfo_width()), 8):
                    if widgets.tree.identify_region(x, 8) == "heading":
                        col = str(widgets.tree.identify_column(x) or "")
                        if col and col not in right_cols:
                            right_cols[col] = right_provider(SimpleNamespace(x=x, y=8))
            self.assertEqual(set(right_cols.keys()), {"#0", "#1", "#2", "#3", "#4"})
            for tip_text in right_cols.values():
                self.assertTrue(tip_text.strip())

            # Stage 1: Verify explicit English tooltips on all pooled chip buttons & banner links.
            for fkey, chip_btn in widgets.what_chip_buttons.items():
                self.assertIn(chip_btn, app._explicit_widget_tooltips, msg=f"Missing tooltip for chip {fkey}")
                self.assertTrue(app._explicit_widget_tooltips[chip_btn](None).strip())
            self.assertIn(widgets.variant_all_button, app._explicit_widget_tooltips)
            for v_btn in widgets.variant_chip_buttons:
                self.assertIn(v_btn, app._explicit_widget_tooltips)
                self.assertTrue(app._explicit_widget_tooltips[v_btn](None).strip())
            if widgets.btn_alias_inspector is not None:
                self.assertIn(widgets.btn_alias_inspector, app._explicit_widget_tooltips)
            if widgets.btn_edit_aliases is not None:
                self.assertIn(widgets.btn_edit_aliases, app._explicit_widget_tooltips)
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_stage1_chip_layout_helper_and_state_machine_sync(self) -> None:
        from src.intent_resolver import IntentResolver

        # Pure chip wrapping helper
        layout = explorer_tab_module.compute_chip_grid_layout(
            [100, 100, 100, 100], max_width=210, gap_px=4
        )
        self.assertEqual(layout, ((0, 0), (0, 1), (1, 0), (1, 1)))

        units = [
            UnitAliasRecord(unit_id=103601, unit_name="Kyouka", unit_name_jp="\u30ad\u30e7\u30a6\u30ab", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=109701, unit_name="Kyouka (Halloween)", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30cf\u30ed\u30a6\u30a3\u30f3\uff09", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=122701, unit_name="Kyouka (Summer)", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", kana="\u304d\u3087\u3046\u304b"),
        ]
        resolver = IntentResolver(alias_catalog=AliasCatalog(units=units), event_aliases_path=None)
        targets = [
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103611.unity3d", size=100, content_md5="a" * 32, pool_token="u1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_122711.unity3d", size=100, content_md5="b" * 32, pool_token="u2"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=200, pool_token="mv1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_122701.usm", size=200, pool_token="mv2"),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(resolve_alias_catalog=lambda: resolver.alias_catalog)
        widgets.resolve_intent_resolver = lambda: resolver
        widgets.set_tree(model)

        # Typing "kyouka ub" syncs active_facet -> ub_video without mutating search_var
        widgets.apply_filter("kyouka ub")
        self.assertEqual(widgets.active_facet, "ub_video")
        self.assertEqual(widgets.search_var.get(), "kyouka ub")
        self.assertEqual(widgets.filter_result.matched_leaf_count, 2)
        self.assertTrue(widgets.has_active_filter())

        # Clicking explicit All chip overrides typed "ub" (no deadlock — Tempering Lock 3!)
        widgets.select_facet("all")
        self.assertEqual(widgets.active_facet, "all")
        self.assertEqual(widgets._explicit_facet, "all")
        self.assertEqual(widgets.filter_result.matched_leaf_count, 4)

        # Narrowing folder then toggling variant preserves narrowed folder if non-empty
        widgets.handle_folder_click(region="tree", column="#0", iid="grp:movie:cutin", element="text")
        self.assertEqual(widgets.resolve_item_scope()[0], "grp:movie:cutin")
        widgets.toggle_variant(122701)
        self.assertEqual(widgets.resolve_item_scope()[0], "grp:movie:cutin")
        self.assertEqual(widgets.filter_result.matched_leaf_count, 2)

        # Query change "kyouka" -> "s.kyouka" -> "kyouka" resets/syncs variants cleanly
        widgets.apply_filter("s.kyouka")
        self.assertEqual(widgets.filter_result.intent_resolution.active_variant_ids, (122701,))
        widgets.apply_filter("kyouka")
        self.assertEqual(widgets.filter_result.intent_resolution.active_variant_ids, (103601, 109701, 122701))

        # Chip-only filter formats right header without empty '' quotes
        widgets.clear_search()
        self.assertFalse(widgets.has_active_filter())
        widgets.select_facet("ub_video")
        self.assertTrue(widgets.has_active_filter())
        self.assertNotIn("''", widgets.right_header_var.get())
        self.assertIn("UB / Char", widgets.right_header_var.get())

        # reset_tree resets chips/variants
        widgets.reset_tree()
        self.assertEqual(widgets.active_facet, "all")
        self.assertIsNone(widgets._explicit_facet)
        self.assertIsNone(widgets.selected_variant_ids)

    def test_stage1_real_tk_chips_variants_banner_980x680_and_150_dpi(self) -> None:
        from src.intent_resolver import IntentResolver

        units = [
            UnitAliasRecord(unit_id=103601, unit_name="Kyouka", unit_name_jp="\u30ad\u30e7\u30a6\u30ab", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=109701, unit_name="Kyouka (Halloween)", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30cf\u30ed\u30a6\u30a3\u30f3\uff09", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=122701, unit_name="Kyouka (Summer)", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", kana="\u304d\u3087\u3046\u304b"),
        ]
        resolver = IntentResolver(alias_catalog=AliasCatalog(units=units), event_aliases_path=None)
        targets = [
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103611.unity3d", size=100, content_md5="a" * 32, pool_token="u1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=200, pool_token="mv1"),
        ]
        inspector_called = []
        edit_called = []
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        orig_scaling = float(root.tk.call("tk", "scaling"))
        try:
            root.geometry("980x680+9000+9000")
            root.tk.call("tk", "scaling", 2.0)
            widgets = explorer_tab_module.build_explorer_tab(
                root,
                on_load_manifests=lambda _f: None,
                on_send_selection=lambda _p: None,
                resolve_intent_resolver=lambda: resolver,
                on_open_alias_inspector=lambda: inspector_called.append(True),
                on_edit_user_aliases=lambda: edit_called.append(True),
            )
            widgets.container.pack(fill="both", expand=True)
            model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
            widgets.set_tree(model)
            widgets.apply_filter("kyouka ub")
            root.update()

            # Tempering Lock 6: both reqwidth <= 940 AND paned height >= 120 at 980x680 @ 150% DPI
            self.assertLessEqual(widgets.container.winfo_reqwidth(), 940)
            self.assertGreaterEqual(widgets.paned.winfo_height(), 120)
            self.assertTrue(bool(widgets.variant_chip_container.winfo_manager()))
            self.assertTrue(bool(widgets.alias_banner_frame.winfo_manager()))

            # G-12: set_busy(True) disables chips & banner links
            widgets.set_busy(True)
            for btn in widgets.what_chip_buttons.values():
                self.assertEqual(str(btn.cget("state")), "disabled")
            self.assertEqual(str(widgets.variant_all_button.cget("state")), "disabled")
            widgets.set_busy(False)

            widgets.btn_alias_inspector.invoke()
            widgets.btn_edit_aliases.invoke()
            self.assertEqual(inspector_called, [True])
            self.assertEqual(edit_called, [True])
        finally:
            try:
                root.tk.call("tk", "scaling", orig_scaling)
            except tk.TclError:
                pass
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_polish_what_chip_lock_variant_tristate_sync_and_hatsune_event_clear(self) -> None:
        from src.intent_resolver import IntentResolver

        units = [
            UnitAliasRecord(unit_id=103601, unit_name="\u30ad\u30e7\u30a6\u30ab", unit_name_jp="\u30ad\u30e7\u30a6\u30ab", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=109701, unit_name="\u30ad\u30e7\u30a6\u30ab\uff08\u30cf\u30ed\u30a6\u30a3\u30f3\uff09", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30cf\u30ed\u30a6\u30a3\u30f3\uff09", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=120601, unit_name="\u30ad\u30e7\u30a6\u30ab\uff08\u30b9\u30d7\u30ea\u30f3\u30b0\uff09", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b9\u30d7\u30ea\u30f3\u30b0\uff09", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=122701, unit_name="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", unit_name_jp="\u30ad\u30e7\u30a6\u30ab\uff08\u30b5\u30de\u30fc\uff09", kana="\u304d\u3087\u3046\u304b"),
            UnitAliasRecord(unit_id=101001, unit_name="\u30cf\u30c4\u30cd", unit_name_jp="\u30cf\u30c4\u30cd", kana="\u306f\u3064\u306d"),
            UnitAliasRecord(unit_id=113001, unit_name="\u30cf\u30c4\u30cd\uff08\u30b5\u30de\u30fc\uff09", unit_name_jp="\u30cf\u30c4\u30cd\uff08\u30b5\u30de\u30fc\uff09", kana="\u306f\u3064\u306d"),
        ]
        # Add 15 variants of Pecorine to verify total_variant_count normalization (> MAX_VARIANT_CHIPS)
        units.extend(
            UnitAliasRecord(
                unit_id=100101 + idx * 100,
                unit_name=f"Pecorine (Costume{idx})",
                unit_name_jp=f"\u30da\u30b3\u30ea\u30fc\u30cc\uff08V{idx}\uff09",
                kana="\u307a\u3053\u308a\u30fc\u306c",
            )
            for idx in range(15)
        )
        resolver = IntentResolver(alias_catalog=AliasCatalog(units=units), event_aliases_path=None)
        targets = [
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_103611.unity3d", size=100, content_md5="a" * 32, pool_token="u1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_109711.unity3d", size=100, content_md5="b" * 32, pool_token="u2"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_122711.unity3d", size=100, content_md5="c" * 32, pool_token="u3"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_103601.usm", size=200, pool_token="mv1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_122701.usm", size=200, pool_token="mv2"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_101001.usm", size=200, pool_token="mv3"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="event2_assetmanifest", raw_path="a/event_hatsuneeffect.unity3d", size=150, content_md5="d" * 32, pool_token="ev1"),
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="event2_assetmanifest", raw_path="a/event_abd.unity3d", size=150, content_md5="e" * 32, pool_token="ev2"),
        ]
        model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
        widgets = _make_headless_explorer_widgets(resolve_alias_catalog=lambda: resolver.alias_catalog)
        widgets.resolve_intent_resolver = lambda: resolver
        widgets.set_tree(model)

        # 1. Locked non-"all" What chip (CG / Still) preserved when typing "kyouka"
        widgets.select_facet("cg_still")
        self.assertEqual(widgets.active_facet, "cg_still")
        widgets.apply_filter("kyouka")
        self.assertEqual(widgets._explicit_facet, "cg_still")
        self.assertEqual(widgets.active_facet, "cg_still")
        # Typing a query WITH a What trigger ("kyouka ub") clears the lock cleanly
        widgets.apply_filter("kyouka ub")
        self.assertIsNone(widgets._explicit_facet)
        self.assertEqual(widgets.active_facet, "ub_video")

        # 2. s.kyouka -> All (4) expands cleanly to all 4 variants via _variant_override_all
        widgets.clear_search()
        widgets.apply_filter("s.kyouka")
        self.assertEqual(widgets.filter_result.intent_resolution.total_variant_count, 4)
        self.assertEqual(widgets.filter_result.intent_resolution.active_variant_ids, (122701,))
        # Toggling Halloween (109701) from s.kyouka seeds from {122701} -> {109701, 122701}
        widgets.toggle_variant(109701)
        self.assertEqual(widgets.selected_variant_ids, frozenset({109701, 122701}))
        # Clicking All (4) expands to all 4 variants
        widgets.select_all_variants()
        self.assertTrue(widgets._variant_override_all)
        self.assertIsNone(widgets.selected_variant_ids)
        self.assertEqual(
            widgets.filter_result.intent_resolution.active_variant_ids,
            (103601, 109701, 120601, 122701),
        )

        # 3. Same-character query edit (kyouka -> toggle 122701 -> kyouka ub) stays synchronized
        widgets.clear_search()
        widgets.apply_filter("kyouka")
        widgets.toggle_variant(122701)
        self.assertEqual(widgets.selected_variant_ids, frozenset({122701}))
        widgets.apply_filter("kyouka ub")
        self.assertEqual(widgets.selected_variant_ids, frozenset({122701}))
        self.assertEqual(widgets.filter_result.selected_variant_ids, frozenset({122701}))
        self.assertEqual(widgets.filter_result.intent_resolution.active_variant_ids, (122701,))
        self.assertEqual(widgets.filter_result.matched_leaf_count, 1)
        # origin="refresh" also stays synchronized
        widgets.apply_filter(origin="refresh")
        self.assertEqual(widgets.selected_variant_ids, frozenset({122701}))

        # 4. 15 variants: toggling all 10 displayed chips does NOT collapse to All (15)
        widgets.clear_search()
        widgets.apply_filter("pecorine")
        displayed_10 = [v.unit_id for v in widgets._displayed_variants]
        self.assertEqual(len(displayed_10), explorer_tab_module.MAX_VARIANT_CHIPS)
        for uid in displayed_10:
            widgets.toggle_variant(uid)
        self.assertEqual(widgets.selected_variant_ids, frozenset(displayed_10))

        # 5. hatsune + active Variant chip -> clicking Event chip clears selected_variant_ids -> Rule 2
        widgets.clear_search()
        widgets.apply_filter("hatsune")
        widgets.toggle_variant(101001)
        self.assertEqual(widgets.selected_variant_ids, frozenset({101001}))
        ev_res = widgets.select_facet("event")
        self.assertIsNone(widgets.selected_variant_ids)
        self.assertEqual(ev_res.active_facet, "event")
        ev_paths = {model.get_node(l).target.raw_path for l in ev_res.visible_leaf_ids}
        self.assertEqual(ev_paths, {"a/event_hatsuneeffect.unity3d"})

    def test_polish_real_tk_15_variants_overflow_150_dpi_and_active_chip_style(self) -> None:
        from src.intent_resolver import IntentResolver

        units = [
            UnitAliasRecord(
                unit_id=100101 + idx * 100,
                unit_name=f"Pecorine (Costume{idx:02d})",
                unit_name_jp=f"\u30da\u30b3\u30ea\u30fc\u30cc\uff08V{idx}\uff09",
                kana="\u307a\u3053\u308a\u30fc\u306c",
            )
            for idx in range(15)
        ]
        resolver = IntentResolver(alias_catalog=AliasCatalog(units=units), event_aliases_path=None)
        targets = [
            cet.ExplorerTarget.create(root_key="asset_bundles", manifest_name="unit2_assetmanifest", raw_path="a/unit_icon_unit_100111.unity3d", size=100, content_md5="a" * 32, pool_token="u1"),
            cet.ExplorerTarget.create(root_key="movie", manifest_name="movie2manifest", raw_path="m/cutin_100101.usm", size=200, pool_token="mv1"),
        ]
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        orig_scaling = float(root.tk.call("tk", "scaling"))
        try:
            root.geometry("980x680+9000+9000")
            root.tk.call("tk", "scaling", 2.0)
            widgets = explorer_tab_module.build_explorer_tab(
                root,
                on_load_manifests=lambda _f: None,
                on_send_selection=lambda _p: None,
                resolve_intent_resolver=lambda: resolver,
            )
            widgets.container.pack(fill="both", expand=True)
            model = cet.CdnExplorerTree.from_targets(targets, truth_version=10071800)
            widgets.set_tree(model)
            widgets.apply_filter("pecorine")
            root.update()
            root.update_idletasks()

            self.assertEqual(widgets.variant_overflow_var.get(), "+5 more")
            self.assertLessEqual(widgets.container.winfo_reqwidth(), 940)
            self.assertGreaterEqual(widgets.paned.winfo_height(), 120)

            # ExplorerChipActive.TButton uses bold font and accent highlight
            from tkinter import ttk

            style = ttk.Style(widgets.container)
            active_font = str(style.lookup("ExplorerChipActive.TButton", "font") or "").casefold()
            active_bg = str(style.lookup("ExplorerChipActive.TButton", "background") or "").strip()
            self.assertIn("bold", active_font)
            self.assertTrue(bool(active_bg))

            # dispose() cleanly cancels any pending chip reflow timer
            widgets._schedule_chip_reflow()
            self.assertIsNotNone(widgets._chip_reflow_after_id)
            widgets.dispose()
            self.assertIsNone(widgets._chip_reflow_after_id)
        finally:
            try:
                root.tk.call("tk", "scaling", orig_scaling)
            except tk.TclError:
                pass
            try:
                root.destroy()
            except tk.TclError:
                pass


if __name__ == "__main__":
    unittest.main()
