from __future__ import annotations

import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src.config import RuntimeSettings
from src.dataminer import DatamineSummary, Dataminer
from src.metadata_asset_links import (
    MetadataAssetMatch,
    build_exact_regex,
    build_metadata_search_plan,
    iter_manifest_asset_matches,
)


class _File:
    def __init__(self, name: str, size: int = 128) -> None:
        self.name = name
        self.size = size
        self.path = Path(name)


class Manifest:
    name = 'unit2_assetmanifest'

    def get_files(self, query: str, *, literal: bool = False):
        self.last_query = query
        self.last_literal = literal
        return [_File('unit_chara_serif_100101.unity3d', 2048)]


class SoundManifest:
    name = 'soundmanifest'

    def get_files(self, query: str, *, literal: bool = False):
        self.last_query = query
        self.last_literal = literal
        return [_File('vo_cmn_100101.awb', 4096)]


class MovieManifest:
    name = 'movie2manifest'

    def get_files(self, query: str, *, literal: bool = False):
        return [_File('movie_100101.usm', 8192)]


class MetadataAssetLinkTests(unittest.TestCase):
    def test_homescreen_dialogue_uses_unit_id_and_voice_pattern(self) -> None:
        result = SimpleNamespace(
            table_name='unit_comments',
            values={'unit_id': 100101, 'voice_id': 1, 'id': 1001001},
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.query, '100101')
        self.assertIn('vo_cmn_100101', plan.explanation)
        self.assertIn('already stored in master.db', plan.explanation)

    def test_homescreen_dialogue_also_searches_related_prefab_id(self) -> None:
        result = SimpleNamespace(
            table_name='unit_comments',
            values={'unit_id': 905801, 'voice_id': 1},
            derived={
                'Related unit data for CDN search': {
                    'unit_id': 905801, 'prefab_id': 105801, 'prefab_id_battle': 0
                }
            },
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.search_queries, ('905801', '105801'))
        self.assertIn('105801', plan.explanation)

    def test_unit_data_search_uses_prefab_aliases(self) -> None:
        result = SimpleNamespace(
            table_name='unit_data',
            values={'unit_id': 115801, 'prefab_id': 115801, 'prefab_id_battle': 116101},
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.search_queries, ('115801', '116101'))

    def test_guildhouse_dialogue_uses_room_voice_convention(self) -> None:
        result = SimpleNamespace(
            table_name='room_unit_comments', values={'unit_id': 100101, 'voice_id': 2}
        )
        plan = build_metadata_search_plan(result)
        self.assertEqual(plan.query, '100101')
        self.assertIn('vo_room_100101', plan.explanation)

    def test_story_metadata_uses_story_id(self) -> None:
        result = SimpleNamespace(table_name='story_detail', values={'story_id': 9080155})
        self.assertEqual(build_metadata_search_plan(result).query, '9080155')

    def test_manifest_search_returns_candidate_types_and_sizes(self) -> None:
        matches = iter_manifest_asset_matches(
            [Manifest(), SoundManifest(), MovieManifest()], '100101', limit=10
        )
        self.assertEqual(
            [(m.manifest_name, m.asset_name, m.kind, m.size) for m in matches],
            [
                ('unit2_assetmanifest', 'unit_chara_serif_100101.unity3d', 'asset_bundle', 2048),
                ('soundmanifest', 'vo_cmn_100101.awb', 'sound', 4096),
                ('movie2manifest', 'movie_100101.usm', 'movie', 8192),
            ],
        )

    def test_download_api_routes_exact_targets_and_bypasses_unrelated_profile(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        calls = []

        def fake_datamine(_self, **kwargs):
            calls.append(kwargs)
            return DatamineSummary(total_targets=1, downloaded=1)

        selected = [
            MetadataAssetMatch(
                'unit2_assetmanifest', 'unit_chara_serif_100101.unity3d',
                'asset_bundle', 2048, 'a/unit_chara_serif_100101.unity3d'
            ),
            MetadataAssetMatch(
                'soundmanifest', 'vo_cmn_100101.awb',
                'sound', 4096, 'v/awb/vo_cmn_100101.awb'
            ),
        ]
        settings = RuntimeSettings(
            asset_content_profile='text_story',
            skip_unindexed_content_bundles=True,
        )
        with patch.object(Dataminer, 'datamine', new=fake_datamine):
            summary = miner.download_cdn_assets(selected, settings=settings)

        self.assertEqual(summary.downloaded, 2)
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]['manifest_filter'], '^(?:unit2_assetmanifest))
        self.assertEqual(calls[0]['assetbundle_filter'], r'^(?:unit_chara_serif_100101\.unity3d))
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^(?:soundmanifest))
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^(?:vo_cmn_100101\.awb))
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^(?:soundmanifest))
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^(?:soundmanifest))
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
)
        self.assertEqual(calls[0]['assetbundle_filter'], r'^unit_chara_serif_100101\.unity3d$')
        self.assertEqual(calls[0]['file_filter'], '')
        self.assertEqual(calls[0]['settings'].asset_content_profile, 'all')
        self.assertFalse(calls[0]['settings'].skip_unindexed_content_bundles)
        self.assertEqual(settings.asset_content_profile, 'text_story')
        self.assertTrue(settings.skip_unindexed_content_bundles)
        self.assertEqual(calls[1]['manifest_filter'], '^soundmanifest$')
        self.assertEqual(calls[1]['assetbundle_filter'], '')
        self.assertEqual(calls[1]['file_filter'], r'^vo_cmn_100101\.awb$')
        self.assertFalse(calls[0]['literal'])
        self.assertFalse(calls[1]['literal'])

    def test_download_api_rejects_empty_selection(self) -> None:
        miner = Dataminer.__new__(Dataminer)
        with self.assertRaises(ValueError):
            miner.download_cdn_assets([], settings=RuntimeSettings())

    def test_exact_regex_rejects_partial_filename(self) -> None:
        pattern = re.compile(build_exact_regex(['unit_a.unity3d', 'unit_b.unity3d']))
        self.assertIsNotNone(pattern.fullmatch('unit_a.unity3d'))
        self.assertIsNone(pattern.fullmatch('prefix_unit_a.unity3d'))

    def test_missing_identifier_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            build_metadata_search_plan(
                SimpleNamespace(table_name='unknown_table', values={'name': 'No ID'})
            )
        with self.assertRaises(ValueError):
            iter_manifest_asset_matches([Manifest()], '')


if __name__ == '__main__':
    unittest.main()
