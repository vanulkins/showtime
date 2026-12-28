"""Profile v2 geometry comparisons against Telegram-iOS 4334a025, no Apple SDK needed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from telegram_profile import BUTTONS, MODEL, STRINGS, action, check_contact, constants, geometry

METRICS = dict(avatarSize=120, avatarCenterOffset=50, nameCenterOffset=135, statusCenterOffset=165,
               buttonsBelowStatus=27, buttonSize=54, buttonGapThree=42, buttonGapFour=30, buttonGapFive=21,
               buttonLabelGap=6, buttonLabelHeight=13, cardBelowButtonsTop=99, cardHorizontalInset=16,
               contentBottomSpacing=24)


class Source(dict):
    def read(self, path):
        return self[path]


class ProfileTests(unittest.TestCase):
    def test_native_swift_output(self):
        # profileHeaderLayout(.init(width:402, rowCenterY:86, sideInsetLeft:0, sideInsetRight:0,
        # nameLineCount:1, hasLevel:false, buttonCount:count, cardRowHeights:[64,64,64]))
        for count, xs in [(3, [78, 174, 270]), (4, [48, 132, 216, 300]), (5, [24, 99, 174, 249, 324])]:
            self.assertEqual(geometry(METRICS, count, 192), dict(
                avatar=[141, 76, 120], nameY=221, statusY=251, buttons=[[x, 278, 54] for x in xs],
                labelY=344.5, card=[16, 377, 370, 192], bottom=593))

    def test_changed_source_moves_the_buttons(self):
        override = constants("public static let buttonSize: CGFloat = 56.0")
        layout = geometry(dict(METRICS, **override), 5, 192, width=320)
        self.assertEqual(layout["buttons"][-1], [248, 278, 56])
        self.assertEqual(layout["labelY"], 346.5)

    def test_unmuted_uses_bell_and_mute_label(self):
        repo = Source({BUTTONS: 'animationName = isMuted ? "anim_profilemute" : "anim_profileunmute"\n'
                       'return isMuted ? strings.PeerInfo_ButtonUnmute : strings.PeerInfo_ButtonMute',
                       STRINGS: '"PeerInfo.ButtonMute" = "Mute";'})
        path, title = action(repo, "mute")
        self.assertTrue(path.endswith("/anim_profileunmute.json"))
        self.assertEqual(title, "mute")

    def test_changed_contact_order_requires_review(self):
        repo = Source({MODEL+"ProfileContent.swift": "!s.isMyProfile && !s.isContact && !s.isBot\n" +
                       "".join(f"infoRows.append(.{key}(" for key in ["birthday", "username", "bio"])})
        with self.assertRaisesRegex(ValueError, "contact card"):
            check_contact(repo)
