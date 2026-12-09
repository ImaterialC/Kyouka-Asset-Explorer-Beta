"""Headless & real-Tk tests for Glossary 'Search Aliases' sub-tab and unified reload."""
from __future__ import annotations

import ast
import json
import sqlite3
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from src.alias_catalog import AliasCatalog
from src.intent_resolver import IntentResolver
from src.metadata_catalog import MetadataCatalog
from src.ui import glossary_aliases_panel as gap


class GlossaryAliasesPanelTests(unittest.TestCase):
    def test_module_hygiene_zero_gui_unitypy_or_pil(self) -> None:
        source_path = Path("src/ui/glossary_aliases_panel.py")
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        forbidden = {"UnityPy", "PIL", "gui"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn(alias.name.split(".", 1)[0], forbidden)
            elif isinstance(node, ast.ImportFrom):
                mod = str(node.module or "")
                self.assertNotIn(mod.split(".", 1)[0], forbidden)
                self.assertNotIn("gui", mod.split("."))

    def test_builds_and_filters_all_four_sections_with_provenance(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "master.db"
            conn = sqlite3.connect(db_path)
            try:
                conn.execute(
                    "CREATE TABLE shiori_event_list (event_id INTEGER PRIMARY KEY, original_event_id INTEGER)"
                )
                conn.execute("INSERT INTO shiori_event_list VALUES (20001, 10001)")
                conn.commit()
            finally:
                conn.close()

            user_path = Path(tmp) / "user_aliases.json"
            user_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "characters": {"TestHero": ["mycustomhero"]},
                        "variants": {},
                        "features": {},
                        "events": {
                            "my_user_ev": {
                                "aliases": ["myuserev"],
                                "cdn_slugs": ["abd"],
                                "notes": "custom",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            catalog = AliasCatalog(user_path=user_path, units=[])
            resolver = IntentResolver(
                alias_catalog=catalog,
                sqlite_path=db_path,
                event_aliases_path=None,
            )
            rows, _notices = gap.build_glossary_alias_rows(resolver)
            sections_present = {r.section for r in rows}
            self.assertEqual(
                sections_present,
                {
                    gap.SECTION_OFFICIAL,
                    gap.SECTION_BUILTIN,
                    gap.SECTION_USER,
                    gap.SECTION_EVENTS,
                },
            )
            official_rows = gap.filter_glossary_alias_rows(rows, section=gap.SECTION_OFFICIAL)
            self.assertTrue(all("Read-only" in r.evidence for r in official_rows))

            user_rows = gap.filter_glossary_alias_rows(rows, keyword="mycustomhero", section=gap.SECTION_USER)
            self.assertEqual(len(user_rows), 1)
            self.assertEqual(user_rows[0].source, "user_aliases")

            ev_rows = gap.filter_glossary_alias_rows(rows, keyword="20001", section=gap.SECTION_EVENTS)
            self.assertEqual(len(ev_rows), 1)
            self.assertEqual(ev_rows[0].evidence, "Candidate")
            self.assertEqual(ev_rows[0].source, "master.db")

            # User events are deduplicated in All Sections (appear once, not twice)
            all_my_ev = gap.filter_glossary_alias_rows(rows, keyword="my_user_ev", section=gap.SECTION_ALL)
            self.assertEqual(len(all_my_ev), 1)
            user_my_ev = gap.filter_glossary_alias_rows(rows, keyword="my_user_ev", section=gap.SECTION_USER)
            ev_my_ev = gap.filter_glossary_alias_rows(rows, keyword="my_user_ev", section=gap.SECTION_EVENTS)
            self.assertEqual(len(user_my_ev), 1)
            self.assertEqual(len(ev_my_ev), 1)

    def test_real_tk_lazy_load_and_unified_reload_across_glossary_explorer_metadata(self) -> None:
        from src.gui import KyoukaAssetExplorerApp

        try:
            root = tk.Tk()
            root.geometry("980x680+9000+9000")
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")

        try:
            with tempfile.TemporaryDirectory() as tmp:
                user_path = Path(tmp) / "user_aliases.json"
                user_path.write_text(
                    json.dumps({"schema_version": 1, "characters": {}, "variants": {}, "features": {}}),
                    encoding="utf-8",
                )
                resolver_calls = 0

                def _make_resolver() -> IntentResolver:
                    nonlocal resolver_calls
                    resolver_calls += 1
                    return IntentResolver(
                        alias_catalog=AliasCatalog(user_path=user_path, units=[]),
                        event_aliases_path=None,
                    )

                edit_mock = MagicMock()
                folder_mock = MagicMock()
                reload_mock = MagicMock()
                panel = gap.build_glossary_aliases_panel(
                    root,
                    resolve_intent_resolver=_make_resolver,
                    on_edit_user_aliases=edit_mock,
                    on_open_alias_folder=folder_mock,
                    on_reload_aliases=reload_mock,
                )
                panel.container.pack(fill="both", expand=True)

                # Lazy population: zero resolver calls at construction time!
                self.assertFalse(panel.is_populated)
                self.assertEqual(resolver_calls, 0)

                panel.ensure_populated()
                self.assertTrue(panel.is_populated)
                self.assertEqual(resolver_calls, 1)
                self.assertGreater(len(panel.tree.get_children("")), 10)

                # Buttons reuse injected Options commands
                panel.btn_edit_aliases.invoke()
                panel.btn_open_folder.invoke()
                panel.btn_reload_aliases.invoke()
                edit_mock.assert_called_once()
                folder_mock.assert_called_once()
                reload_mock.assert_called_once()

                # Unified _reload_aliases refreshes Glossary, Explorer, and Metadata together
                user_path.write_text(
                    json.dumps(
                        {
                            "schema_version": 1,
                            "characters": {"ReloadHero": ["reloaded_alias_token"]},
                            "variants": {},
                            "features": {},
                        }
                    ),
                    encoding="utf-8",
                )
                explorer_apply_mock = MagicMock()
                app = SimpleNamespace(
                    root=root,
                    _explorer_alias_catalog_cache=object(),
                    _intent_resolver_cache=object(),
                    _explorer_tab_widgets=SimpleNamespace(
                        model=object(),
                        has_active_filter=lambda: True,
                        apply_filter=explorer_apply_mock,
                    ),
                    _glossary_aliases_widgets=panel,
                    stage_var=tk.StringVar(value=""),
                    _append_log=MagicMock(),
                    _set_metadata_alias_banner=MagicMock(),
                )
                refresh_calls = 0

                def _tracked_refresh() -> None:
                    nonlocal refresh_calls
                    refresh_calls += 1
                    KyoukaAssetExplorerApp._refresh_glossary_aliases_panel(app)

                app._refresh_glossary_aliases_panel = _tracked_refresh
                app._invalidate_explorer_alias_cache = lambda: KyoukaAssetExplorerApp._invalidate_explorer_alias_cache(app)

                with (
                    patch("src.alias_catalog.runtime_state_path", return_value=user_path),
                    patch.object(MetadataCatalog, "clear_japanese_text_cache") as clear_meta,
                ):
                    KyoukaAssetExplorerApp._reload_aliases(app)

                clear_meta.assert_called_once()
                self.assertEqual(refresh_calls, 1)
                self.assertIsNone(app._explorer_alias_catalog_cache)
                self.assertIsNone(app._intent_resolver_cache)
                explorer_apply_mock.assert_called_once_with(origin="refresh")
                # Glossary panel refreshed with the new user alias
                self.assertTrue(
                    any("reloaded_alias_token" in r.aliases for r in panel._all_rows)
                )
        finally:
            try:
                root.destroy()
            except tk.TclError:
                pass

    def test_real_tk_150_dpi_width_notices_debounce_and_dispose_cleanup(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        orig_scaling = float(root.tk.call("tk", "scaling"))
        try:
            root.geometry("980x680+9000+9000")
            root.tk.call("tk", "scaling", 2.0)
            with tempfile.TemporaryDirectory() as tmp:
                db_path = Path(tmp) / "trunc.db"
                conn = sqlite3.connect(db_path)
                try:
                    conn.execute(
                        "CREATE TABLE hatsune_schedule (event_id INTEGER PRIMARY KEY, original_event_id INTEGER, series_event_id INTEGER)"
                    )
                    conn.executemany(
                        "INSERT INTO hatsune_schedule VALUES (?, ?, 0)",
                        [(10001 + i, 10001 + i) for i in range(510)],
                    )
                    conn.commit()
                finally:
                    conn.close()

                def _make_resolver() -> IntentResolver:
                    return IntentResolver(
                        alias_catalog=AliasCatalog(units=[]),
                        sqlite_path=db_path,
                        event_aliases_path=None,
                    )

                tooltips: dict[Any, Any] = {}
                panel = gap.build_glossary_aliases_panel(
                    root,
                    resolve_intent_resolver=_make_resolver,
                    on_edit_user_aliases=lambda: None,
                    on_open_alias_folder=lambda: None,
                    on_reload_aliases=lambda: None,
                    bind_tooltip=lambda w, fn: tooltips.__setitem__(w, fn),
                )
                cols = ("section", "key", "aliases", "source", "evidence", "notes")
                w_sum = sum(int(panel.tree.column(c, "width")) for c in cols)
                mw_sum = sum(int(panel.tree.column(c, "minwidth")) for c in cols)
                self.assertLessEqual(w_sum, 600)
                self.assertLessEqual(mw_sum, 560)

                panel.container.pack(fill="both", expand=True)
                panel.ensure_populated()
                root.update()
                root.update_idletasks()

                # 150% DPI width budget
                self.assertLessEqual(panel.container.winfo_reqwidth(), 940)

                # ALL notices joined (missing tables + events_truncated) & exposed in status tooltip
                status_text = panel.status_var.get()
                self.assertIn("story_detail", status_text)
                self.assertIn("truncated", status_text.casefold())
                self.assertIn(panel.status_label, tooltips)
                self.assertIn("truncated", tooltips[panel.status_label](None).casefold())

                # 120ms debounced search schedules timer and dispose() cleans trace & timer
                self.assertIsNotNone(panel._search_trace_id)
                panel.search_var.set("hatsune")
                self.assertIsNotNone(panel._search_after_id)
                panel._flush_debounced_search()
                self.assertIsNone(panel._search_after_id)
                self.assertGreater(len(panel.tree.get_children("")), 0)

                panel.search_var.set("shiori")
                self.assertIsNotNone(panel._search_after_id)
                panel.container.destroy()
                root.update()
                self.assertIsNone(panel._search_after_id)
                self.assertIsNone(panel._search_trace_id)
                self.assertEqual(panel.search_var.trace_info(), [])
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
