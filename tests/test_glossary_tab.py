"""Focused tests for the decoupled Glossary tab and app cross-tab wiring."""
from __future__ import annotations

import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace
from unittest.mock import Mock

from src.alias_catalog import AliasCatalog
from src.gui import KyoukaAssetExplorerApp
from src.intent_resolver import IntentResolver
from src.ui.glossary_tab import EMPTY_DECODER_MESSAGE, GlossaryTab


def _make_stub_resolver(marker: str = "alpha_alias", packaged_path: Path | None = None) -> IntentResolver:
    if packaged_path is None:
        with tempfile.TemporaryDirectory() as temp_dir:
            packaged_path = Path(temp_dir) / "aliases.json"
            packaged_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "characters": {"Hero": [marker]},
                        "variants": {},
                        "features": {},
                        "events": {},
                    }
                ),
                encoding="utf-8",
            )
            catalog = AliasCatalog(
                packaged_path=packaged_path,
                user_path=Path(temp_dir) / "user-aliases.json",
                units=[],
            )
    else:
        catalog = AliasCatalog(packaged_path=packaged_path, units=[])
    return IntentResolver(alias_catalog=catalog, sqlite_path=None)


class GlossaryTabTests(unittest.TestCase):
    def setUp(self) -> None:
        try:
            self.root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(f"Tk display unavailable: {exc}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.notebook = ttk.Notebook(self.root)

    def _build_standalone(self, resolver_fn=None) -> GlossaryTab:
        return GlossaryTab(
            self.notebook,
            resolve_intent_resolver=resolver_fn or Mock(side_effect=_make_stub_resolver),
            on_edit_user_aliases=Mock(),
            on_open_alias_folder=Mock(),
            on_reload_aliases=Mock(),
        )

    def test_standalone_decoder_codenames_and_lazy_aliases(self) -> None:
        resolve_mock = Mock(return_value=_make_stub_resolver("lazy_token"))
        tab = self._build_standalone(resolver_fn=resolve_mock)

        # Does not auto-register itself onto the parent notebook.
        self.assertEqual(self.notebook.tabs(), ())

        # Decoder runs on init and updates for asset paths, Story ID, Unit ID, and empty input.
        initial_text = tab.decode_output.get("1.0", "end")
        self.assertIn("storydata", initial_text.casefold())

        tab.decode_input_var.set("5001001")
        tab.run_decoder()
        self.assertIn("5001001", tab.decode_output.get("1.0", "end"))

        tab.decode_input_var.set("100111")
        tab.run_decoder()
        self.assertIn("100111", tab.decode_output.get("1.0", "end"))

        tab.decode_input_var.set("   ")
        tab.run_decoder()
        self.assertIn(EMPTY_DECODER_MESSAGE, tab.decode_output.get("1.0", "end"))

        # Developer Codenames is populated on init and filters reactively via search_var.
        all_rows = tab.tree.get_children()
        self.assertGreater(len(all_rows), 5)
        tab.search_var.set("storydata")
        filtered_rows = tab.tree.get_children()
        self.assertGreater(len(filtered_rows), 0)
        self.assertLess(len(filtered_rows), len(all_rows))
        tab.search_var.set("")
        self.assertEqual(len(tab.tree.get_children()), len(all_rows))

        # Search Aliases stays strictly lazy until its sub-tab is opened.
        self.assertFalse(tab.aliases_widgets.is_populated)
        resolve_mock.assert_not_called()

        # Refresh before first open is a no-op.
        tab.refresh_aliases_if_populated()
        resolve_mock.assert_not_called()

        # Selecting the Search Aliases sub-tab triggers lazy population once.
        tab.subnotebook.select(tab.aliases_widgets.container)
        tab.subnotebook.event_generate("<<NotebookTabChanged>>")
        self.root.update_idletasks()
        self.assertTrue(tab.aliases_widgets.is_populated)
        resolve_mock.assert_called_once()
        self.assertTrue(
            any("lazy_token" in row.aliases for row in tab.aliases_widgets._all_rows)
        )

        # Once populated, refresh updates rows cleanly.
        resolve_mock.return_value = _make_stub_resolver("refreshed_token")
        tab.refresh_aliases_if_populated()
        self.assertEqual(resolve_mock.call_count, 2)
        self.assertTrue(
            any("refreshed_token" in row.aliases for row in tab.aliases_widgets._all_rows)
        )

        tab.dispose()

    def test_app_open_search_aliases_and_reload_refresh_integration(self) -> None:
        resolve_mock = Mock(return_value=_make_stub_resolver("initial_alias"))
        app = object.__new__(KyoukaAssetExplorerApp)
        app.root = self.root
        app.notebook = self.notebook
        app._glossary_tab_ui = None
        app._glossary_aliases_widgets = None
        app._get_intent_resolver = resolve_mock
        app._edit_user_aliases = Mock()
        app._open_alias_folder = Mock()
        app._reload_aliases = Mock()
        app._bind_tooltip_provider = None

        app._build_tab_glossary()
        other_tab = ttk.Frame(self.notebook)
        self.notebook.add(other_tab, text="Other")
        self.notebook.select(other_tab)

        self.assertIs(app._glossary_aliases_widgets, app._glossary_tab_ui.aliases_widgets)
        self.assertFalse(app._glossary_aliases_widgets.is_populated)

        # Refresh before first open does not trigger resolver I/O.
        app._refresh_glossary_aliases_panel()
        resolve_mock.assert_not_called()

        # Explorer G-06 jump selects Glossary -> Search Aliases and populates lazily.
        app._open_glossary_search_aliases()
        self.assertEqual(self.notebook.select(), str(app._glossary_tab_ui.frame))
        self.assertEqual(
            app._glossary_tab_ui.subnotebook.select(),
            str(app._glossary_aliases_widgets.container),
        )
        self.assertTrue(app._glossary_aliases_widgets.is_populated)
        resolve_mock.assert_called_once()

        # Subsequent cache invalidation refreshes the already-populated panel.
        resolve_mock.return_value = _make_stub_resolver("updated_alias")
        app._explorer_alias_catalog_cache = object()
        app._intent_resolver_cache = object()
        app._explorer_tab_widgets = SimpleNamespace(model=None)
        app._set_metadata_alias_banner = Mock()
        app._invalidate_explorer_alias_cache()
        self.assertEqual(resolve_mock.call_count, 2)
        self.assertTrue(
            any(
                "updated_alias" in row.aliases
                for row in app._glossary_aliases_widgets._all_rows
            )
        )


if __name__ == "__main__":
    unittest.main()
