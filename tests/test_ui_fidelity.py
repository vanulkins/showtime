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
from ui_sources import register


class FidelityTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.original = Path(tmp.name) / "base.png"
        self.root = Path(tmp.name) / "run"
        self.root.mkdir()
        base = Image.new("RGB", (80, 174), "white")
        draw = ImageDraw.Draw(base)
        draw.rectangle((0, 0, 79, 14), fill="navy")
        draw.ellipse((25, 30, 55, 60), fill="blue")
        base.save(self.original)
        self.register()
        draw.rectangle((15, 120, 55, 155), fill="green")
        base.save(self.root / "proposal.png")
        (self.root / "Profile.swift").write_text("struct ProfileHeader {}")
        self.profile = dict(name="profile", origin="user", frame=0,
                            provenance="Original test profile", reference="ui-sources/profile.png", edits=[[7, 59, 22, 20]],
                            preserve=[[0, 0, 40, 35]], changes="Add a button below the header",
                            sources=[dict(file="Profile.swift", symbol="ProfileHeader")])
        self.ui = dict(mode="existing", app="Test", repository="test/repo",
                       revision="3a5b312", screens=[self.profile])
        self.plan = dict(version=1, layout="full", device="iphone-17-pro-silver",
                         palette="pastel", frames=60, viewport=[40, 87], scale=2,
                         layers=[dict(image="proposal.png", keys=[[0, 0, 0, 40, 87, 1, 0]])],
                         events=[dict(id="open", screen="profile", x=15, y=65, frame=30)], ui=self.ui)

    def register(self, *names):
        register(self.root, "Test", [dict(name=n, origin="user", file=str(self.original))
                                    for n in names or ["profile"]], "test/repo", "3a5b312")

    def check(self):
        scene = validate(self.plan, self.root)[0]
        return check_ui(self.plan, self.root, scene)

    def repository(self):
        if not shutil.which("git"):
            self.skipTest("repository registration uses git")
        shutil.rmtree(self.root / "ui-sources")
        repo = self.root.parent / "checkout"
        repo.mkdir()

        def git(*args):
            return subprocess.check_output(["git", "-C", str(repo), *args], text=True).strip()

        git("init", "-q")
        git("remote", "add", "origin", "git@example.org:test/repo.git")
        code = repo / "Profile.swift"
        code.write_text('let barHeight = 15\nlet avatar = image("avatar.png")')
        avatar = Image.new("RGBA", (31, 31))
        ImageDraw.Draw(avatar).ellipse((0, 0, 30, 30), fill="blue")
        avatar.save(repo / "avatar.png")
        git("add", "Profile.swift", "avatar.png")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
        code.write_text("let invented = true")  # Must inspect the pinned tree
        (repo / "avatar.png").unlink()
        self.ui.update(repository="https://example.org/test/repo", revision=git("rev-parse", "HEAD"))
        self.profile.update(origin="repository")
        del self.profile["sources"]
        parts = [
            dict(kind="panel", source="Profile.swift", match="let barHeight = 15", use="bar",
                 at=[0, 0], size=[80, 15], fill="navy"),
            dict(kind="asset", source="Profile.swift", match='image("avatar.png")', use="profile avatar",
                 at=[25, 30], size=[31, 31], asset="avatar.png")
        ]
        screen = dict(name="profile", origin="repository", parts=parts, background="white", size=[80, 174], scale=1)
        return dict(checkout="checkout", revision=self.ui["revision"], repository=self.ui["repository"],
                    app="Test", screens=[screen])

    def intake(self, spec):
        path = self.root.parent / "intake.json"
        path.write_text(json.dumps(spec))
        return subprocess.run([sys.executable, str(ROOT / "scripts/ui_sources.py"), str(path),
                               "--run", str(self.root)], text=True, capture_output=True)

    def test_cannot_register_scene_renderer_as_reference(self):
        from unittest.mock import patch
        import repo_ui
        import source_art
        spec = self.repository()
        spec["checkout"] = self.root.parent / "checkout"
        with patch.object(source_art, "render", side_effect=AssertionError("scene renderer called")):
            register(self.root, **spec)
        report = self.check()
        self.assertIn("unverified", report["fidelity"])
        self.ui["require_app_frames"] = True
        with self.assertRaisesRegex(ValueError, "independent local app frames"):
            self.check()
        evidence = self.root / "ui-sources/profile.json"
        data = json.loads(evidence.read_text())
        data["parts"][0]["kind"] = "profile-top"
        evidence.write_text(json.dumps(data))
        entry = dict(source_sha256=repo_ui.sha256(evidence))
        with self.assertRaisesRegex(ValueError, "unrecognized renderer"):
            repo_ui.verify(evidence.parent, "profile", entry, self.ui["revision"])

    def test_component_baseline_survives_without_checkout(self):
        spec = self.repository()
        result = self.intake(spec)
        self.assertEqual(result.returncode, 0, result.stderr)
        shutil.rmtree(self.root.parent / "checkout")
        report = self.check()
        self.assertEqual(report["reconstructed"], ["profile"])
        self.assertIn("ui-sources/profile.json", report["inputs"])
        (self.root / "ui-sources/profile.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "component evidence"):
            self.check()

    def test_repository_rejects_candidate_or_uncommitted_evidence(self):
        spec = self.repository()
        screen = spec["screens"][0]
        screen["file"] = "base.png"
        self.assertIn("never a scene still", self.intake(spec).stderr)
        del screen["file"]
        part = screen["parts"][0]
        part["file"] = "base.png"
        self.assertIn("Loose component PNGs", self.intake(spec).stderr)
        del part["file"]
        part.update(fill="white")
        self.assertIn("two visible components", self.intake(spec).stderr)
        part.update(fill="navy", match="let invented = true")
        self.assertIn("excerpt absent", self.intake(spec).stderr)
        spec.update(repository="https://example.org/other")
        self.assertIn("origin does not match", self.intake(spec).stderr)
        self.assertFalse((self.root / "ui-sources").exists())

    def test_mixed_capture_and_component_states(self):
        spec = self.repository()
        spec["screens"].append(dict(name="detail", origin="official", file="base.png"))
        self.assertIn("promotional stills", self.intake(spec).stderr)
        spec["screens"][1]["origin"] = "native"
        result = self.intake(spec)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.ui["screens"].append(dict(self.profile, name="detail", frame=43, origin="native",
                                       reference="ui-sources/detail.png",
                                       sources=[dict(file="Profile.swift", symbol="ProfileHeader")]))
        self.assertEqual(self.check()["reconstructed"], ["profile"])

    def test_rejects_replaced_ui_assets(self):
        spec = self.repository()
        bar, icon = spec["screens"][0]["parts"]
        icon["size"] = [34, 34]
        self.assertIn("Raster too small", self.intake(spec).stderr)
        icon.update(size=[31, 31], asset="twemoji.png")
        self.assertIn("actual use site", self.intake(spec).stderr)
        icon.update(asset="avatar.png")
        bar["size"] = [80, 14]
        self.assertIn("source literal", self.intake(spec).stderr)
        bar["size"] = [80, 15]
        icon.update(file="avatar.png")
        self.assertIn("Loose component PNGs", self.intake(spec).stderr)

    def test_feature_outside_protected_region_is_allowed(self):
        report = self.check()
        self.assertEqual(report["screens"][0]["regions"][0]["changed"], 0)
        self.assertEqual(set(report["inputs"]), {"ui-sources/index.json", "ui-sources/profile.png", "Profile.swift"})
        self.assertEqual(report["visual_review"], "required")

    def test_an_invented_header_or_streaks_fail(self):
        path = self.root / "proposal.png"
        for color in ("red", "yellow"):
            with Image.open(self.original) as original:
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
        self.profile["origin"] = "user"
        self.plan["events"][0]["screen"] = "chat"
        with self.assertRaisesRegex(ValueError, "open.*source screen"):
            self.check()

    def test_repo_link_alone_or_wrong_symbol_fails(self):
        self.profile["sources"] = []
        with self.assertRaisesRegex(ValueError, "implementing source"):
            self.check()
        self.profile["sources"] = [dict(file="Profile.swift", symbol="SettingsSheet")]
        with self.assertRaisesRegex(ValueError, "SettingsSheet"):
            self.check()

    def test_reconstruction_cannot_be_its_own_reference(self):
        self.profile.update(origin="reconstruction", measurements="15 px bar", assets=["theme.json"],
                            reference="proposal.png")
        with self.assertRaisesRegex(ValueError, "own baseline"):
            self.check()
        self.profile.update(origin="user")
        with self.assertRaisesRegex(ValueError, "independently registered"):
            self.check()

    def test_no_overwriting_originals_or_registering_run_outputs(self):
        with self.assertRaisesRegex(ValueError, "already exist"):
            self.register()
        shutil.rmtree(self.root / "ui-sources")
        with self.assertRaisesRegex(ValueError, "Missing UI sources"):
            self.check()
        self.original = self.root / "proposal.png"
        with self.assertRaisesRegex(ValueError, "outside the run"):
            self.register()
        self.assertFalse((self.root / "ui-sources").exists())

    def test_top_strip_cannot_hide_redrawn_content(self):
        self.profile["preserve"] = [[0, 0, 40, 12]]
        with Image.open(self.root / "proposal.png") as img:
            ImageDraw.Draw(img).rectangle((0, 24, 79, 173), fill="red")
            img.save(self.root / "proposal.png")
        with self.assertRaisesRegex(ValueError, "outside edits"):
            self.check()

    def test_edit_union_cannot_hide_whole_screen(self):
        self.profile["edits"] = [[0, 25, 40, 32], [0, 57, 40, 30]]
        with self.assertRaisesRegex(ValueError, "too little original"):
            self.check()

    def test_cannot_swap_reference_or_omit_state_or_switch_mode(self):
        shutil.rmtree(self.root / "ui-sources")
        self.register("profile", "chat")
        with self.assertRaisesRegex(ValueError, "Missing registered.*chat"):
            self.check()
        shutil.copy(self.root / "proposal.png", self.root / self.profile["reference"])
        with self.assertRaisesRegex(ValueError, "reference changed"):
            self.check()
        for mode in ("original", "redesign", "capture"):
            self.plan["ui"] = dict(mode=mode, brief="Redraw", origin="clip")
            with self.assertRaisesRegex(ValueError, "require existing"):
                self.check()

    def test_pre_action_frame_must_also_match(self):
        self.plan["layers"].append(dict(image="fake.png", start=20, keys=[[20, 0, 0, 40, 87, 1, 0]]))
        Image.new("RGB", (80, 174), "red").save(self.root / "fake.png")
        with self.assertRaisesRegex(ValueError, "frame 29"):
            self.check()

    def test_frame_cli_checks_evidence_before_preview(self):
        path = self.root / "plan.json"
        path.write_text(json.dumps(self.plan))
        shutil.rmtree(self.root / "ui-sources")
        png = self.root / "preview.png"
        result = subprocess.run([sys.executable, str(ROOT / "scripts/offline.py"), "frame",
                                 str(path), "0", str(png)], text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Missing UI sources", result.stderr)
        self.assertFalse(png.exists())

    def test_blank_outside_or_invalid_regions_fail(self):
        for boxes in ([], [[0, 0, 40, 5]], [[0, 0, 41, 50]], [[0, 0, 30, float("nan")]]):
            self.profile["preserve"] = boxes
            with self.assertRaisesRegex(ValueError, "preserve"):
                self.check()

    def test_real_state_sampled_at_its_own_frame(self):
        shutil.rmtree(self.root / "ui-sources")
        self.register("profile", "detail")
        self.ui["screens"].append(dict(self.profile, name="detail", frame=43, reference="ui-sources/detail.png"))
        self.plan["layers"].append(dict(image="detail.png", start=42, keys=[[42, 0, 0, 40, 87, 1, 0]]))
        Image.new("RGB", (80, 174), "purple").save(self.root / "detail.png")
        with self.assertRaisesRegex(ValueError, "detail.*original UI changed"):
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
        shutil.rmtree(self.root / "ui-sources")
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
        shutil.rmtree(self.root / "ui-sources")
        clip = self.root.parent / "actual.mp4"
        shutil.copy(self.root / "screen.mp4", clip)
        index = register(self.root, "Test", [dict(name="details", origin="user", file=str(clip), seconds=.4)])
        with Image.open(self.root / index["screens"]["details"]["reference"]) as frame:
            self.assertEqual(frame.tobytes(), scene.draw(scene.state(24)).tobytes())
        shutil.rmtree(self.root / "ui-sources")
        self.plan["ui"] = dict(mode="capture", origin="Test recording")
        self.assertEqual(self.check()["mode"], "capture")


if __name__ == "__main__":
    unittest.main()
