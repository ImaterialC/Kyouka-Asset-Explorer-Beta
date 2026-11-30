"""Contract tests for the Kyouka creator-support dialog."""
from __future__ import annotations

import unittest

from assets.support import SUPPORT_CAPTION_EN, SUPPORT_GIF_PATH, SUPPORT_LINKS


class SupportDialogContractTests(unittest.TestCase):
    def test_funding_links_match_the_project_funding_configuration(self) -> None:
        self.assertEqual(
            dict(SUPPORT_LINKS),
            {
                "Ko-fi": "https://ko-fi.com/imaterial",
                "Patreon": "https://patreon.com/imaterial",
                "PayPal": "https://paypal.me/CorneliaCrimson",
            },
        )

    def test_optional_support_animation_is_present_in_the_repository(self) -> None:
        self.assertEqual(SUPPORT_GIF_PATH.name, "Service.gif")
        self.assertTrue(SUPPORT_GIF_PATH.is_file())

    def test_support_caption_identifies_the_kyouka_project_in_english(self) -> None:
        self.assertIn("Kyouka Asset Explorer Beta", SUPPORT_CAPTION_EN)
        self.assertIn("open-source project", SUPPORT_CAPTION_EN)
        self.assertNotIn("Terima kasih", SUPPORT_CAPTION_EN)


if __name__ == "__main__":
    unittest.main()
