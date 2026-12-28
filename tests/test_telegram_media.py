import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import telegram_media as media
from telegram_ui import metrics

PAGE = b"""
<meta content="https://t.me/nft/Sample-7">
<radialGradient id="giftGradient"><stop stop-color="#111111"><stop stop-color="#222222">
<feFlood flood-color="#333333">
<source type="application/x-tgsticker" srcset="https://cdn4.telesco.pe/file/example.tgs">
<image id="giftPattern" xlink:href="https://cdn4.telesco.pe/file/mask">
"""


class MediaTests(unittest.TestCase):
    def test_partial_response_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            with patch.object(media, "get", side_effect=[b"partial", PAGE, b"vector", b"pattern"]) as get, \
                    patch.object(media.time, "sleep"):
                gift = media.collect("Sample-7", out)
                self.assertEqual(gift["number"], 7)
                self.assertEqual(gift, media.collect("Sample-7", out))
                self.assertEqual(get.call_count, 4)
                (out / gift["pattern"]).write_bytes(b"other")
                with self.assertRaisesRegex(ValueError, "changed cached asset"):
                    media.collect("Sample-7", out)

    def test_rejects_mismatched_metadata(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(media, "get", return_value=PAGE):
            with self.assertRaisesRegex(ValueError, "ID mismatch"):
                media.collect("Other-8", Path(directory))
        with self.assertRaises(ValueError):
            media.get("https://example.org/image")

    def test_routing_change_requires_reinspection(self):
        class Repo:
            def read(self, path):
                return "profileV2: true"

        with self.assertRaisesRegex(ValueError, "routing"):
            metrics(Repo(), 402)

    def test_documented_asset_recipe(self):
        docs = (Path(__file__).resolve().parents[1] / "docs/app-ui.md").read_text()
        example = json.loads(docs.split("## Register originals first", 1)[1].split("```json")[1].split("```")[0])
        self.assertIn("StarLarge", example["match"])
