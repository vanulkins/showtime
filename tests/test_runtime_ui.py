import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import runtime_ui as runtime


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.repo = self.root / "app"
        self.repo.mkdir()

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(self.repo), *args], text=True
            ).strip()

        git("init", "-q")
        git("remote", "add", "origin", "https://example.org/app")
        (self.repo / "index.html").write_text("original")
        git("add", "index.html")
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "commit",
            "-qm",
            "test",
        )
        self.route = dict(
            app="App",
            target="static",
            root=".",
            revision=git("rev-parse", "HEAD"),
            states=[dict(name="home", ready="h1")],
            viewport=[402, 874],
            scale=1,
        )
        self.out = self.root / "out"

    def test_from_git(self):
        (self.repo / "index.html").write_text("dirty")
        self.out.mkdir()
        runtime.export_static(self.repo, self.route["revision"], ".", self.out)
        self.assertEqual((self.out / "index.html").read_text(), "original")
        self.route["revision"] = "0" * 40
        with self.assertRaisesRegex(ValueError, "revision"):
            runtime.acquire(self.repo, self.route, self.root / "other")

    def test_capture(self):
        def fake(repo, rev, route, folder, size, scale):
            image = Image.new("RGB", size, "white")
            ImageDraw.Draw(image).ellipse((20, 30, 300, 430), fill="navy")
            image.save(folder / "home.png")
            return [dict(name="home")]

        with patch.object(runtime, "web", fake):
            runtime.acquire(self.repo, self.route, self.out)
        proof = json.loads((self.out / "capture-check.json").read_text())
        self.assertEqual(proof["runtime"]["frames_checked"], 60)

        plan = json.loads((self.out / "scene.json").read_text())
        Image.new("RGB", (20, 20), "red").save(self.out / "patch.png")
        plan["layers"].append(
            dict(
                image="patch.png", start=16, end=17, keys=[[16, 120, 350, 20, 20, 1, 0]]
            )
        )
        with self.assertRaisesRegex(ValueError, "frame 16"):
            runtime.check_ui(plan, self.out, runtime.Scene(plan, self.out))
        (self.out / "ui-sources/runtime.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "runtime evidence"):
            runtime.check_ui(plan, self.out, runtime.Scene(plan, self.out))

    def test_gate(self):
        with self.assertRaisesRegex(ValueError, "repository"):
            runtime.check_ui(
                {"ui": dict(mode="redesign", brief="x", repository="repo")},
                self.root,
                None,
            )
        self.assertEqual(
            [
                x["target"]
                for x in runtime.probe(
                    ["ThirdParty/CMakeLists.txt", "app/AndroidManifest.xml"]
                )
            ],
            ["android"],
        )

    def test_project_runner(self):
        test = self.repo / "test.py"
        test.write_text("""import os
from PIL import Image,ImageDraw
im=Image.new("RGB",(402,874),"white")
ImageDraw.Draw(im).ellipse((20,30,300,430),fill="navy")
im.save(os.path.join(os.environ["SHOWTIME_FRAMES"],"home.png"))
""")
        cmd = ["git", "-C", str(self.repo)]
        subprocess.check_call(cmd + ["add", "test.py"])
        subprocess.check_call(
            cmd
            + [
                "-c",
                "user.name=test",
                "-c",
                "user.email=t@example.org",
                "commit",
                "-qm",
                "test",
            ]
        )
        self.route.update(
            target="snapshots",
            test="test.py",
            revision=runtime.git(self.repo, "rev-parse", "HEAD").strip(),
        )
        test.write_text("raise Exception('dirty')")
        with self.assertRaisesRegex(ValueError, "explicitly"):
            runtime.acquire(self.repo, self.route, self.out)
        runtime.acquire(self.repo, self.route, self.out, [sys.executable, "test.py"])
        self.assertTrue((self.out / "ui-sources/home.png").is_file())
