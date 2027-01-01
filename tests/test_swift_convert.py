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



SWIFTUI_SOURCE = """
import SwiftUI
struct CounterView: View {
    @State private var value = 0
    var body: some View {
        VStack {
            Text("\\(value)")
            Button("Increase") { value += 1 }
        }
    }
}
"""


def absolute_centers(tree, text, ox=0, oy=0, out=None):
    """Return window-space centers of every node showing text, in tree order."""
    if out is None:
        out = []
    x, y, w, h = tree["frame"]
    ax, ay = ox + x, oy + y
    if tree.get("text") == text:
        out.append((ax + w / 2, ay + h / 2))
    for child in tree.get("children", []):
        absolute_centers(child, text, ax, ay, out)
    return out


def absolute_center(tree, text):
    """Return the window-space center of the first node showing text."""
    return absolute_centers(tree, text)[0]


def visible_texts(tree, out=None):
    if out is None:
        out = []
    if "text" in tree:
        out.append(tree["text"])
    for child in tree.get("children", []):
        visible_texts(child, out)
    return out


NESTED_SWIFTUI_SOURCE = """
import SwiftUI
struct CounterRow: View {
    @State private var value = 0
    var body: some View {
        VStack {
            Text("row \\(value)")
            Button("Bump") { value += 1 }
        }
    }
}
struct DashboardView: View {
    @State private var refresh = 0
    var body: some View {
        VStack {
            Text("refresh \\(refresh)")
            Button("Reload") { refresh += 1 }
            CounterRow()
            CounterRow()
        }
    }
}
"""

TRANSITION_SWIFTUI_SOURCE = """
import SwiftUI
struct DetailView: View {
    @Binding var page: Int
    @State private var counter = 0
    var body: some View {
        VStack {
            Text("detail \\(counter)")
            Button("Count") { counter += 1 }
            Button("Back") { page = 0 }
        }
    }
}
struct HomeView: View {
    @Binding var page: Int
    @State private var note = 0
    var body: some View {
        VStack {
            Text("home \\(note)")
            Button("Open") { page = 1 }
            Button("Touch") { note += 1 }
        }
    }
}
struct FlowView: View {
    @State private var page = 0
    var body: some View {
        if page == 0 {
            HomeView(page: $page)
        } else {
            DetailView(page: $page)
        }
    }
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

class SwiftUIStateTests(unittest.TestCase):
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
    def setUp(self):
        self.previous_cache = os.environ.get("SHOWTIME_SWIFT_CACHE")

    def tearDown(self):
        if self.previous_cache is None:
            os.environ.pop("SHOWTIME_SWIFT_CACHE", None)
        else:
            os.environ["SHOWTIME_SWIFT_CACHE"] = self.previous_cache

    def repository(self, root, module, source):
        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(root), *args], text=True
            ).strip()

        git("init", "-q")
        url = "https://example.org/" + module.lower() + ".git"
        git("remote", "add", "origin", url)
        (root / "BUILD").write_text(
            'swift_library(name="' + module + '",srcs=["Screen.swift"])'
        )
        (root / "Screen.swift").write_text(source)
        git("add", ".")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            module,
        )
        return Checkout(root, url, git("rev-parse", "HEAD"))

    def convert(self, root, repo, name, query, events=None):
        os.environ["SHOWTIME_SWIFT_CACHE"] = str(root / "cache")
        out = root / name
        swift_convert.convert(repo, out, query=query, events=events, execute=True)
        return json.loads((out / "run/ui-sources/layout.json").read_text())

    def tap_events(self, tree, taps):
        events = [["sample", "start"]]
        for text, index, label in taps:
            x, y = absolute_centers(tree, text)[index]
            events += [
                ["down", x, y],
                ["wait", 3],
                ["up"],
                ["wait", 5],
                ["sample", label],
            ]
        return events

    def states(self, layout):
        return {
            name: visible_texts(tree)
            for name, tree in layout["frames"].items()
        }

    def test_state_to_interaction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = self.repository(root, "CounterApp", SWIFTUI_SOURCE)
            baseline = self.convert(root, repo, "baseline", "CounterView")
            x, y = absolute_center(baseline["frames"]["initial"], "Increase")
            events = [["sample", "start"], ["down", 12, 12], ["wait", 3], ["up"]]
            events += [["wait", 5], ["sample", "outside"]]
            for label in ("first", "second"):
                events += [
                    ["down", x, y],
                    ["wait", 3],
                    ["up"],
                    ["wait", 5],
                    ["sample", label],
                ]
            events += [["wait", 5], ["sample", "settled"]]
            layout = self.convert(
                root, repo, "taps", "CounterView", events=events
            )
            self.assertEqual(
                {
                    name: visible_texts(tree)[0]
                    for name, tree in layout["frames"].items()
                },
                {
                    "start": "0",
                    "outside": "0",
                    "first": "1",
                    "second": "2",
                    "settled": "2",
                },
            )

    def test_nested_state_identity_and_siblings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = self.repository(root, "RowApp", NESTED_SWIFTUI_SOURCE)
            baseline = self.convert(root, repo, "baseline", "DashboardView")
            tree = baseline["frames"]["initial"]
            events = self.tap_events(
                tree,
                [
                    ("Bump", 0, "first_row"),
                    ("Reload", 0, "reloaded"),
                    ("Bump", 1, "second_row"),
                ],
            )
            layout = self.convert(
                root, repo, "taps", "DashboardView", events=events
            )
            states = self.states(layout)
            self.assertEqual(
                [t for t in states["start"] if t.startswith("row ")],
                ["row 0", "row 0"],
            )
            self.assertEqual(
                [t for t in states["first_row"] if t.startswith("row ")],
                ["row 1", "row 0"],
            )
            self.assertIn("refresh 1", states["reloaded"])
            self.assertEqual(
                [t for t in states["reloaded"] if t.startswith("row ")],
                ["row 1", "row 0"],
            )
            self.assertEqual(
                [t for t in states["second_row"] if t.startswith("row ")],
                ["row 1", "row 1"],
            )

    def test_conditional_transition_and_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = self.repository(root, "FlowApp", TRANSITION_SWIFTUI_SOURCE)
            baseline = self.convert(root, repo, "baseline", "FlowView")
            home = baseline["frames"]["initial"]
            touch = absolute_center(home, "Touch")
            opening = absolute_center(home, "Open")
            opening_events = self.tap_events(
                home,
                [("Touch", 0, "home_edited"), ("Open", 0, "detail")],
            )
            detail = self.convert(
                root, repo, "detail", "FlowView", events=opening_events
            )
            detail_tree = detail["frames"]["detail"]
            events = [["sample", "start"]]
            for x, y, label in (
                (*touch, "home_edited"),
                (*opening, "detail"),
                (*absolute_center(detail_tree, "Count"), "detail_edited"),
                (*absolute_center(detail_tree, "Back"), "home_again"),
                (*opening, "detail_again"),
            ):
                events += [
                    ["down", x, y],
                    ["wait", 3],
                    ["up"],
                    ["wait", 5],
                    ["sample", label],
                ]
            layout = self.convert(
                root, repo, "taps", "FlowView", events=events
            )
            states = self.states(layout)
            self.assertIn("home 1", states["home_edited"])
            self.assertIn("detail 0", states["detail"])
            self.assertIn("detail 1", states["detail_edited"])
            self.assertIn("home 0", states["home_again"])
            self.assertIn("detail 0", states["detail_again"])
