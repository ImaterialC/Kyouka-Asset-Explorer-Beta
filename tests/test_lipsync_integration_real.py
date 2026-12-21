import unittest
import os
import json
import shutil
import tempfile
import sys

# Ensure src is in path
sys.path.append(os.path.abspath('.'))

from src.monobehaviour_extractors import extract_lipsyncothers_records, LipSyncOthersExtractionResult
from src.asset_bundle import AssetBundle
from src.config import Config

class RealSampleIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.mkdtemp()
        self.config = Config()
        self.config.enable_convert = True
        self.config.convert_text = True
        # Try multiple potential paths for the sample
        self.sample_paths = [
            r"d:\Kyouka-Asset-Explorer-Beta-lipsync\lipsyncothers_lipsync_love_1413.unity3d",
            "lipsyncothers_lipsync_love_1413.unity3d",
            r"d:\Kyouka-Asset-Explorer-Beta\lipsyncothers_lipsync_love_1413.unity3d"
        ]
        self.sample_path = None
        for p in self.sample_paths:
            if os.path.exists(p):
                self.sample_path = p
                break

    def tearDown(self):
        shutil.rmtree(self.tmp_dir)

    def test_extract_love_1413(self):
        if not self.sample_path:
            self.skipTest("Sample lipsyncothers_lipsync_love_1413.unity3d not found for real integration test")
        
        bundle = AssetBundle(self.sample_path)
        # We expect one Elements.LipSyncOthersData object
        results = bundle.extract_matching(
            output_dir=self.tmp_dir,
            config=self.config,
            content_profile="all"
        )
        
        # Check if we got a .lipsync.json
        # bundle.extract_matching might create subdirectories based on derivative layout
        all_files = []
        for root, dirs, files in os.walk(self.tmp_dir):
            for f in files:
                all_files.append(os.path.join(root, f))
        
        lipsync_files = [f for f in all_files if f.endswith(".lipsync.json")]
        self.assertTrue(len(lipsync_files) >= 1, f"Expected .lipsync.json, found: {all_files}")
        
        target_file = lipsync_files[0]
        with open(target_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            
        self.assertEqual(data.get("schema_version"), 1)
        self.assertIn("records", data)
        records = data["records"]
        self.assertGreater(len(records), 0)
        
        # Spot check record structure
        first = records[0]
        self.assertIn("voice_id", first)
        self.assertIn("lines", first)
        self.assertIn("time", first)
        self.assertIn("face", first)
        
        # Check if voice_id matches expected pattern
        self.assertTrue(str(first["voice_id"]).startswith("100718"), f"Unexpected voice_id: {first['voice_id']}")
        
        print(f"\n[REAL SAMPLE] Verified {len(records)} records in {os.path.basename(target_file)}")

if __name__ == '__main__':
    unittest.main()
