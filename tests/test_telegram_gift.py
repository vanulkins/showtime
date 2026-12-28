import sys
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from telegram_media import details, identity
from ui_fidelity import verify_stock_actions
from telegram_gift import menu_layout


class GiftTest(unittest.TestCase):
    def test_owner_not_stored_and_properties_bound_to_number(self):
        data = '<meta property="og:title" content="Test Gift #7"><th>Owner</th><td>Private</td>'
        for key in ["Model", "Backdrop", "Symbol"]:
            data += f"<th>{key}</th><td>Sample <mark>1.5%</mark></td>"
        data += "<th>Quantity</th><td>1&amp;nbsp;234/2 000 issued</td>".replace("&amp;", "&")
        info = details(data, "TestGift-7")
        self.assertNotIn("Private", str(info))
        self.assertEqual(info["quantity"], [1234, 2000])
        self.assertIsNone(details(data, "TestGift-8"))
        gift = dict(
            details=info,
            url="sample",
            number=7,
            inner="",
            outer="",
            patternColor="",
            model_sha256="a",
            pattern_sha256="b",
        )
        before = identity(gift)
        info["Model"][0] = "different"
        self.assertNotEqual(before, identity(gift))

    def test_cannot_move_existing_icons_under_edit_mask(self):
        original = Image.new("RGB", (660, 378), "white")
        ImageDraw.Draw(original).ellipse((75, 35, 131, 91), fill="black")
        verify_stock_actions(original, original.copy(), "test")
        with self.assertRaisesRegex(ValueError, "leading icons"):
            verify_stock_actions(original, original.transpose(Image.Transpose.FLIP_LEFT_RIGHT), "test")

    def test_legacy_menu_rejected(self):
        class Legacy:
            def read(self, path):
                return "workaroundUseLegacyImplementation: Bool = true"

        with self.assertRaisesRegex(ValueError, "workaroundUseLegacyImplementation"):
            menu_layout(Legacy())
