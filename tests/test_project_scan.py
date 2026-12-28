import sys
import unittest
import tempfile
from pathlib import Path
import subprocess

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from project_scan import scan


class Discovery(unittest.TestCase):
    def test_only_matching_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.check_output(
                    ["git", "-C", tmp, *args], text=True
                ).strip()

            git("init", "-q")
            for name in (
                "Views/Order.swift",
                "Examples/Order.swift",
                "Assets/Box.imageset/Contents.json",
                "Assets/Box.imageset/Box@3x.png",
                "Other.png",
                "fr.lproj/Localizable.strings",
                "Main/Router.swift",
                "Views/Styles.css",
                "package/TestOrder.swift",
            ):
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text('let orderTitle = "Заказ"; let icon = "Box"')
            git("add", ".")
            git(
                "-c",
                "user.email=test@example.org",
                "-c",
                "user.name=test",
                "commit",
                "-qm",
                "init",
            )
            (root / "Views/Order.swift").write_text('let icon = "Other"')
            d = scan(root, ["order", "заказ"], ["Views/Order.swift"])
            self.assertEqual(d["revision"], git("rev-parse", "HEAD"))
            self.assertEqual(d["inspected"][0]["hits"][0]["line"], 1)
            self.assertEqual(
                [
                    x["path"]
                    for x in d["candidates"]["implementation"]
                    if x["path"].endswith("Order.swift")
                    and not x["path"].endswith("TestOrder.swift")
                ],
                ["Views/Order.swift"],
            )
            self.assertEqual(len(d["candidates"]["assets"]), 2)
            self.assertTrue(
                all(x["source_literals"] == ["box"] for x in d["candidates"]["assets"])
            )
            self.assertNotIn("assets", scan(root, ["unrelated"])["candidates"])
            with self.assertRaises(ValueError):
                scan(root, ["x"], ["../.git/config"])

    def test_scoped_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in (
                "app/index.html",
                "app/ui/main.css",
                "app/images/logo.svg",
                "other/main.css",
                "other/font.ttf",
            ):
                path = root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text('<link href="ui/main.css"><img src="/images/logo.svg">')
            subprocess.check_call(["git", "init", "-q", tmp])
            subprocess.check_call(["git", "-C", tmp, "add", "."])
            subprocess.check_call(
                [
                    "git",
                    "-C",
                    tmp,
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.org",
                    "commit",
                    "-qm",
                    "init",
                ]
            )
            matches = scan(root, ["index"], ["app/index.html"], root="app")[
                "candidates"
            ]
            self.assertTrue(matches["styles"][0]["linked_path"])
            self.assertTrue(matches["assets"][0]["linked_path"])
            self.assertNotIn("fonts", matches)
            self.assertEqual(len(matches["styles"]), 1)
