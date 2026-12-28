import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
import subprocess
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import feature_scene
import runtime_ui


class FeatureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        repo = self.root / "app"
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(
                ["git", "-C", str(repo), *args], text=True
            ).strip()

        git("init", "-q")
        git("remote", "add", "origin", "https://example.org/app")

        def capture(_, revision, route, folder, size, scale):
            img = Image.new("RGB", size, "white")
            draw = ImageDraw.Draw(img)
            draw.rectangle((50, 80, 330, 450), fill="navy")
            if route["states"][0]["name"] == "edited":
                draw.rectangle((20, 20, 45, 45), fill="black")
            img.save(folder / (route["states"][0]["name"] + ".png"))
            return route["states"]

        for name in ["original", "edited"]:
            (repo / "index.html").write_text(name)
            git("add", "index.html")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.org",
                "commit",
                "-qm",
                name,
            )
            with patch.object(runtime_ui, "web", capture):
                runtime_ui.acquire(
                    repo,
                    dict(
                        target="static",
                        app="Test",
                        root=".",
                        scale=1,
                        revision=git("rev-parse", "HEAD"),
                        states=[dict(name=name, ready="main")],
                    ),
                    self.root / name,
                )
        self.story = dict(
            states=[
                dict(
                    name="edited", base="original", frames=72, change=[[20, 20, 26, 26]]
                )
            ]
        )
        self.out = self.root / "take"

    def build(self):
        feature_scene.build(
            self.root / "app",
            self.root / "original",
            self.root / "edited",
            self.story,
            self.out,
        )

    def test_actual_pixels(self):
        self.build()
        plan = json.loads((self.out / "scene.json").read_text())
        self.assertEqual(plan["frames"], 72)
        self.assertEqual(len(plan["layers"]), 1)
        ref = plan["layers"][0]["image"]
        self.assertEqual(
            (self.out / ref).read_bytes(), (self.root / "edited" / ref).read_bytes()
        )
        self.assertTrue((self.out / "before/ui-sources/original.png").is_file())

    def test_drift(self):
        self.story["states"][0]["change"] = []
        with self.assertRaisesRegex(ValueError, "outside requested"):
            self.build()
        self.assertFalse(self.out.exists())

    def test_missing_original(self):
        self.story["states"] = [dict(name="edited", new=True, frames=80)]
        with self.assertRaisesRegex(ValueError, "Cover every"):
            self.build()

    def test_reject_full_mask(self):
        self.story["states"][0]["change"] = [[0, 0, 402, 874]]
        with self.assertRaisesRegex(ValueError, "original screen"):
            self.build()

    def test_existing_checkout_rejects_relabelled_video(self):
        import showtime_run
        from ui_fidelity import check_ui

        run = showtime_run.init_run(self.out, self.root / "app")
        self.assertEqual(run["intent"], "existing")
        for legacy in (False, True):
            if legacy:
                run.pop("intent")
                run.pop("base_revision")
                (self.out / "run.json").write_text(json.dumps(run))
            for mode in ("original", "redesign", "capture", "existing"):
                plan = dict(video="ui.mp4", ui=dict(mode=mode, brief="Demo", origin="local"))
                with self.assertRaisesRegex(ValueError, "rendered app frames"):
                    check_ui(plan, self.out, None)

    def test_explicit_redesign(self):
        import showtime_run
        from ui_fidelity import check_ui

        showtime_run.init_run(self.out, self.root / "app", purpose="redesign")
        plan = dict(video="ui.mp4", ui=dict(mode="redesign", brief="New visual system"))
        self.assertEqual(check_ui(plan, self.out, None)["mode"], "redesign")
