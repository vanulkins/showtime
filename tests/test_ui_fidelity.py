"""Existing UI is compared before the frame, background and gestures are added."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from offline import encode, render, validate
from ui_fidelity import check_ui


class FidelityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        base = Image.new("RGB", (80, 174), "white")
        draw = ImageDraw.Draw(base)
        draw.rectangle((0, 0, 79, 14), fill="navy")
        draw.ellipse((25, 30, 55, 60), fill="blue")
        base.save(self.root / "profile.png")
        draw.rectangle((15, 120, 55, 155), fill="green")
        base.save(self.root / "proposal.png")
        (self.root / "Profile.swift").write_text("struct ProfileHeader {}")
        self.profile = dict(name="profile", origin="screenshot", frame=0,
                            provenance="Original test profile", reference="profile.png",
                            preserve=[[0, 0, 40, 35]], changes="Add a button below the header",
                            sources=[dict(file="Profile.swift", symbol="ProfileHeader")])
        self.ui = dict(mode="existing", app="Test", repository="test/repo",
                       revision="3a5b312", screens=[self.profile])
        self.plan = dict(version=1, layout="full", device="iphone-17-pro-silver",
                         palette="pastel", frames=60, viewport=[40, 87], scale=2,
                         layers=[dict(image="proposal.png", keys=[[0, 0, 0, 40, 87, 1, 0]])],
                         events=[dict(id="open", screen="profile", x=15, y=65, frame=30)], ui=self.ui)

    def check(self):
        scene = validate(self.plan, self.root)[0]
        return check_ui(self.plan, self.root, scene)

    def test_feature_outside_protected_region_is_allowed(self):
        report = self.check()
        self.assertEqual(report["screens"][0]["regions"][0]["changed"], 0)
        self.assertEqual(set(report["inputs"]), {"profile.png", "Profile.swift"})
        self.assertEqual(report["visual_review"], "required")

    def test_an_invented_header_or_streaks_fail(self):
        path = self.root / "proposal.png"
        for color in ("red", "yellow"):
            with Image.open(self.root / "profile.png") as original:
                draw = ImageDraw.Draw(original)
                for y in range(5, 65, 7):
                    draw.line((0, y, 79, y), fill=color)
                original.save(path)
            with self.assertRaisesRegex(ValueError, "original UI changed"):
                self.check()

    def test_new_form_does_not_cover_missing_profile_or_chat(self):
        self.profile["origin"] = "mockup"
        with self.assertRaisesRegex(ValueError, "mockup"):
            self.check()
        self.profile["origin"] = "screenshot"
        self.plan["events"][0]["screen"] = "chat"
        with self.assertRaisesRegex(ValueError, "open.*source screen"):
            self.check()

    def test_repo_link_alone_or_wrong_symbol_fails(self):
        self.profile["sources"] = []
        with self.assertRaisesRegex(ValueError, "implementing source"):
            self.check()
        self.profile["sources"] = [dict(file="Profile.swift", symbol="GiftSheet")]
        with self.assertRaisesRegex(ValueError, "GiftSheet"):
            self.check()

    def test_reconstruction_needs_measurements_and_resources(self):
        self.profile["origin"] = "reconstruction"
        with self.assertRaisesRegex(ValueError, "measurements"):
            self.check()
        self.profile["measurements"] = "15 px navigation, centered 30 px avatar"
        with self.assertRaisesRegex(ValueError, "artwork"):
            self.check()
        self.profile["assets"] = ["theme.json"]
        with self.assertRaisesRegex(ValueError, "Missing UI evidence"):
            self.check()
        (self.root / "theme.json").write_text('{"accent":"navy"}')
        self.assertIn("theme.json", self.check()["inputs"])

    def test_blank_outside_or_invalid_regions_fail(self):
        for boxes in ([], [[0, 0, 40, 5]], [[0, 0, 41, 50]], [[0, 0, 30, float("nan")]]):
            self.profile["preserve"] = boxes
            with self.assertRaisesRegex(ValueError, "preserve"):
                self.check()

    def test_real_state_sampled_at_its_own_frame(self):
        self.ui["screens"].append(dict(self.profile, name="detail", frame=43))
        self.plan["layers"].append(dict(image="detail.png", start=42, keys=[[42, 0, 0, 40, 87, 1, 0]]))
        Image.new("RGB", (80, 174), "purple").save(self.root / "detail.png")
        with self.assertRaisesRegex(ValueError, "detail: original UI changed"):
            self.check()

    def test_unclassified_plan_stops_before_render_and_in_cli(self):
        del self.plan["ui"]
        path = self.root / "plan.json"
        path.write_text(json.dumps(self.plan))
        with self.assertRaisesRegex(ValueError, "Missing ui"):
            render(path, self.root / "take")
        self.assertFalse((self.root / "take").exists())
        run = subprocess.run([sys.executable, str(ROOT / "scripts/offline.py"), "check", str(path)],
                             capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("docs/app-ui.md", run.stderr)

    def test_original_and_redesign_need_a_brief(self):
        for mode in ("original", "redesign"):
            self.plan["ui"] = dict(mode=mode)
            with self.assertRaisesRegex(ValueError, "brief"):
                self.check()
            self.plan["ui"]["brief"] = "Design a new product"
            self.assertEqual(self.check()["mode"], mode)
        self.plan["ui"] = dict(mode="capture", origin="Recording")
        with self.assertRaisesRegex(ValueError, "unmodified"):
            self.check()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_composed_video_also_checked(self):
        scene = validate(self.plan, self.root)[0]
        encode(scene, self.root / "screen.mp4")
        self.plan.pop("layers")
        self.plan["video"] = "screen.mp4"
        self.profile["frame"] = 20
        self.assertEqual(self.check()["screens"][0]["regions"][0]["changed"], 0)
        self.profile["preserve"] = [[0, 0, 40, 87]]
        with self.assertRaisesRegex(ValueError, "original UI changed"):
            self.check()
        self.plan["ui"] = dict(mode="capture", origin="Test recording")
        self.assertEqual(self.check()["mode"], "capture")


if __name__ == "__main__":
    unittest.main()
