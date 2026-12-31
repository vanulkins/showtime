import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import swift_convert
import swift_storyboard
from repo_ui import Checkout


BOARD = """<document initialViewController="root"><scenes><scene><objects>
<viewController customClass="Panel" id="root" customModule="Cards">
<view key="view" id="rootview"><rect key="frame" x="0" y="0" width="160" height="100"/>
<color key="backgroundColor" white="1" alpha="1"/><subviews>
<label id="label" text="Before" userInteractionEnabled="NO"><rect key="frame" x="10" y="5" width="125" height="30"/></label>
<view id="container"><rect key="frame" x="60" y="45" width="90" height="50"/>
<subviews><button id="submit">
<rect key="frame" x="2" y="0" width="80" height="38"/>
<state key="normal" title="Confirm"/>
<connections><action selector="confirm:" destination="root" eventType="touchUpInside"/></connections>
</button></subviews></view>
</subviews></view><connections><outlet property="label" destination="label"/></connections>
</viewController></objects></scene></scenes></document>"""

SOURCE = """
import UIKit
final class Panel: UIViewController {
    @IBOutlet weak var label: UILabel!
    override func viewDidLoad() { super.viewDidLoad(); label.text = "Ready" }
    @IBAction func confirm(_ sender: UIButton) { label.text = "Done" }
}
"""


class ConversionTests(unittest.TestCase):
    def test_invalid_markup(self):
        for old, new in (
            ("confirm:", "foo();attack()"),
            ("label", "madeUpWidget"),
            ('width="160"', 'width="nan"'),
        ):
            with self.assertRaises(ValueError):
                node, _ = next(swift_storyboard.scenes(BOARD.replace(old, new)))
                swift_storyboard.Scene(node, "light")

    def test_no_guessing(self):
        row = dict(
            name="Card",
            module="Deck",
            source="Card.swift",
            kind="view",
            initial=False,
            storyboard=None,
            scene=None,
        )
        other = dict(row, module="List")
        with self.assertRaises(ValueError):
            swift_convert.select([row, other], "Card")
        self.assertEqual(swift_convert.select([row, other], "Deck.Card"), row)

    def test_xib(self):
        raw = """<document><objects><view id="main" customClass="TopBar">
        <rect key="frame" x="0" y="0" width="200" height="90"/>
        <subviews><label id="text" text="hi"><rect key="frame" x="0" y="0" width="100" height="40"/></label></subviews>
        <connections><outlet property="caption" destination="text"/></connections></view></objects></document>"""
        node, _ = next(swift_storyboard.scenes(raw))
        result = swift_storyboard.Scene(node, "light")
        self.assertIn("owner.caption = v1", result.lines)
        self.assertLess(
            result.lines.index("owner.caption = v1"),
            result.lines.index("v0.awakeFromNib()"),
        )

    @unittest.skipUnless(
        sys.platform == "linux"
        and any(
            (root / "include/pango-1.0/pango/pangocairo.h").exists()
            for root in (
                Path("/usr"),
                Path(
                    os.getenv(
                        "SHOWTIME_GRAPHICS_ROOT",
                        Path.home() / ".local/opt/showtime-graphics-v1/usr",
                    )
                ),
            )
        ),
        "Linux Swift and CPU graphics required",
    )
    def test_repository_to_interaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", str(root), *args], text=True
                ).strip()

            git("init", "-q")
            url = "https://example.org/cards.git"
            git("remote", "add", "origin", url)
            (root / "BUILD").write_text(
                'swift_library(name="Cards",srcs=["Screen.swift"])'
            )
            (root / "Screen.swift").write_text(SOURCE)
            (root / "Main.storyboard").write_text(BOARD)
            git("add", ".")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "Cards",
            )
            repo = Checkout(root, url, git("rev-parse", "HEAD"))
            (root / "Main.storyboard").write_text("wrong document")
            (root / "Screen.swift").write_text("wrong code")
            data = swift_convert.convert(
                repo,
                root / "out",
                execute=True,
                events=[["sample", "first"], ["tap", "confirm:"], ["sample", "second"]],
            )
            self.assertEqual(data["unresolved"], [])
            result = json.loads((root / "out/run/ui-sources/layout.json").read_text())
            self.assertEqual(
                result["blobs"]["Main.storyboard"],
                git("rev-parse", "HEAD:Main.storyboard"),
            )
            self.assertNotEqual(result["images"]["first"], result["images"]["second"])
            for state, text in (("first", "Ready"), ("second", "Done")):
                self.assertEqual(
                    result["frames"][state]["children"][0]["children"][0]["text"], text
                )

            (root / "Panel.xib").write_text("""<document><objects>
            <view id="top" customClass="Banner">
            <rect key="frame" x="0" y="0" width="180" height="80"/>
            <color key="backgroundColor" white="1" alpha="1"/>
            <subviews><label id="text" text="Authored"><rect key="frame" x="15" y="15" width="150" height="50"/></label></subviews>
            <connections><outlet property="caption" destination="text"/></connections></view>
            </objects></document>""")
            (root / "Main.storyboard").unlink()
            (root / "Screen.swift").write_text("""
import UIKit
class Base: UIView {}
final class Banner: Base {
    @IBOutlet weak var caption: UILabel!
    override func awakeFromNib() { super.awakeFromNib(); caption.text = "Connected" }
}
""")
            git("add", "Screen.swift", "Panel.xib", "Main.storyboard")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                "XIB",
            )
            repo = Checkout(root, url, git("rev-parse", "HEAD"))
            swift_convert.convert(repo, root / "xib", query="Banner", execute=True)
            result = json.loads((root / "xib/run/ui-sources/layout.json").read_text())
            self.assertEqual(
                result["frames"]["initial"]["children"][0]["children"][0]["text"],
                "Connected",
            )
