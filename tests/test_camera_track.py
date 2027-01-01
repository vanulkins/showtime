import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from camera_track import CameraTrack
from camera_stage import StageRenderer, loop_seam_report, mesh_background
from offline import validate, profile
import compose_pilot as stage


BASE = {"screen": [60, 20, 80, 160], "device": [50, 10, 100, 180], "radius": [7, 7]}


class CameraTrackTests(unittest.TestCase):
    def test_validation_rejects_bad_keys_and_upscaling(self):
        viewport, frames, scale = [40, 80], 20, 3
        good = [{"frame": 0, "focus": [20, 40], "zoom": 1.0}]
        CameraTrack(good, frames, viewport, BASE, scale)
        bad = [
            [],
            [{"frame": 20, "focus": [20, 40], "zoom": 1.0}],
            [{"frame": 0, "focus": [41, 40], "zoom": 1.0}],
            [{"frame": 0, "focus": [20, -1], "zoom": 1.0}],
            [{"frame": 0, "focus": [20, 40], "zoom": 0.9}],
            [{"frame": 0, "focus": [20, 40], "zoom": 1.0, "curve": "bounce"}],
            [{"frame": 0, "focus": [20, 40], "zoom": 1.0},
             {"frame": 0, "focus": [20, 50], "zoom": 1.0}],
        ]
        for keys in bad:
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                CameraTrack(keys, frames, viewport, BASE, scale)
        with self.assertRaisesRegex(ValueError, "exceeds capture scale"):
            CameraTrack([{"frame": 0, "focus": [20, 40], "zoom": 1.6}],
                        frames, viewport, BASE, scale)

    def test_geometry_focus_and_log_zoom_interpolation(self):
        keys = [{"frame": 0, "focus": [20, 40], "zoom": 1.0, "curve": "linear"},
                {"frame": 10, "focus": [20, 60], "zoom": 1.5}]
        track = CameraTrack(keys, 20, [40, 80], BASE, 3)
        self.assertEqual(track.pose(0), (20.0, 40.0, 1.0))
        fx, fy, zoom = track.pose(5)
        self.assertAlmostEqual(fx, 20.0)
        self.assertAlmostEqual(fy, 50.0)
        self.assertAlmostEqual(zoom, math.sqrt(1.5), places=6)
        self.assertEqual(track.pose(19), (20.0, 60.0, 1.5))
        geometry = track.geometry()
        self.assertEqual(len(geometry), 20)
        self.assertEqual(geometry[0]["screen"], [60, 20, 80, 160])
        self.assertEqual(geometry[10]["screen"], [40, -80, 120, 240])
        self.assertEqual(track.canvas_point((20, 40), 0), (100.0, 100.0))

    def test_visible_targets_follow_the_camera(self):
        keys = [{"frame": 0, "focus": [20, 40], "zoom": 1.0, "curve": "linear"},
                {"frame": 10, "focus": [20, 60], "zoom": 1.5}]
        track = CameraTrack(keys, 20, [40, 80], BASE, 3)
        track.validate_targets([{"id": "visible", "frame": 10, "x": 20, "y": 70}], canvas=(200, 200))
        with self.assertRaisesRegex(ValueError, "hides action hidden"):
            track.validate_targets([{"id": "hidden", "frame": 10, "x": 20, "y": 20}], canvas=(200, 200))


class CameraStageTests(unittest.TestCase):
    def test_stage_frame_uses_high_resolution_screen_and_camera_pose(self):
        canvas = (200, 200)
        background = Image.new("RGB", canvas, (20, 20, 20))
        device = Image.new("RGBA", (100, 180), (0, 0, 0, 0))
        ImageDraw.Draw(device).rounded_rectangle((0, 0, 99, 179), 10, fill=(255, 255, 255, 255))
        ImageDraw.Draw(device).rounded_rectangle((10, 10, 89, 169), 6, fill=(0, 0, 0, 0))
        screen = Image.new("RGB", (80, 160), (0, 200, 0))
        ImageDraw.Draw(screen).rectangle((0, 0, 79, 39), fill=(0, 0, 255))
        config = {"canvas": {"width": 200, "height": 200}, "layout": "full",
                  "device": {"source": "unused", "source_size": [100, 180], "width": 100,
                             "left": 50, "top": 10, "screen_insets": [10, 10, 10, 10],
                             "screen_radius_fraction": [0.1, 0.1]}}
        keys = [{"frame": 0, "focus": [20, 40], "zoom": 1.0, "curve": "linear"},
                {"frame": 10, "focus": [20, 60], "zoom": 1.5}]
        track = CameraTrack(keys, 20, [40, 80], BASE, 3)
        # Use the synthetic geometry directly: attach it so StageRenderer rasterizes BASE.
        renderer = StageRenderer(config, background, device, track, canvas)
        renderer.base_geometry = {"screen": BASE["screen"], "device": BASE["device"],
                                  "radius": BASE["radius"]}
        frame = renderer.render(screen, 0)
        self.assertEqual(frame.size, canvas)
        self.assertEqual(frame.getpixel((100, 100)), (0, 200, 0))
        self.assertEqual(frame.getpixel((2, 2)), (20, 20, 20))
        zoomed = renderer.render(screen, 10)
        # Viewport point (20, 70) is in the green area and maps to canvas (100, 130).
        self.assertEqual(zoomed.getpixel((100, 130)), (0, 200, 0))
        self.assertEqual(zoomed.getpixel((5, 5)), (20, 20, 20))
        # The device bezel stays opaque at the left edge of the zoomed screen.
        self.assertEqual(zoomed.getpixel((32, 50)), (255, 255, 255))

    def test_streaming_renderer_reuses_buffer_without_changing_frame(self):
        canvas = (200, 200)
        background = Image.new("RGB", canvas, (20, 20, 20))
        device = Image.new("RGBA", (100, 180), (0, 0, 0, 0))
        ImageDraw.Draw(device).rounded_rectangle((0, 0, 99, 179), 10, fill=(255, 255, 255, 255))
        ImageDraw.Draw(device).rounded_rectangle((10, 10, 89, 169), 6, fill=(0, 0, 0, 0))
        screen = Image.new("RGB", (80, 160), (0, 200, 0))
        ImageDraw.Draw(screen).rectangle((0, 0, 79, 39), fill=(0, 0, 255))
        config = {"canvas": {"width": 200, "height": 200}, "layout": "full",
                  "device": {"source": "unused", "source_size": [100, 180], "width": 100,
                             "left": 50, "top": 10, "screen_insets": [10, 10, 10, 10],
                             "screen_radius_fraction": [0.1, 0.1]}}
        keys = [{"frame": 0, "focus": [20, 40], "zoom": 1.0, "curve": "linear"},
                {"frame": 10, "focus": [20, 60], "zoom": 1.5}]
        track = CameraTrack(keys, 20, [40, 80], BASE, 3)
        cached = StageRenderer(config, background, device, track, canvas)
        cached.base_geometry = {"screen": BASE["screen"], "device": BASE["device"],
                                "radius": BASE["radius"]}
        streamed = StageRenderer(config, background, device, track, canvas, cache=False)
        streamed.base_geometry = {"screen": BASE["screen"], "device": BASE["device"],
                                  "radius": BASE["radius"]}
        for frame in (0, 10, 0):
            a = cached.render(screen, frame).tobytes()
            image = streamed.render(screen, frame)
            self.assertEqual(a, image.tobytes())
            self.assertIs(image, streamed._buffer)

    def test_loop_seam_reports_duplicate_and_jump(self):
        def image(value):
            return Image.fromarray(np.full((240, 240), value, dtype=np.uint8)).convert("RGB")
        passed = loop_seam_report(image(0), image(1), image(1), True)
        self.assertTrue(passed["passed"])
        duplicate = loop_seam_report(image(0), image(1), image(0), True)
        self.assertFalse(duplicate["passed"])
        self.assertIn("repeats", duplicate["failures"][0])
        jump = loop_seam_report(image(0), image(1), image(50), True)
        self.assertFalse(jump["passed"])
        self.assertIn("jumps", jump["failures"][0])
        # Renderer stores thumbnails as arrays; accept both forms.
        arrays = [np.full((8, 8), value, dtype=np.float32) for value in (0, 1, 1)]
        self.assertTrue(loop_seam_report(*arrays, True)["passed"])


class CameraBackgroundTests(unittest.TestCase):
    def test_chunked_background_matches_compositor_palette(self):
        config = json.loads(stage.DEFAULT_CONFIG.read_text())
        config["canvas"] = {"width": 64, "height": 48}
        with tempfile.TemporaryDirectory() as directory:
            expected = stage.mesh_background(config, Path(directory)).convert("RGB")
            actual = mesh_background(config)
        difference = ImageChops.difference(expected, actual)
        self.assertIsNone(difference.getbbox())


class CameraPlanValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        Image.new("RGB", (402, 874), (240, 240, 240)).save(self.root / "screen.png")
        self.plan = {
            "version": 1, "layout": "full", "device": "iphone-17-pro-silver",
            "palette": "pastel", "frames": 80, "viewport": [402, 874], "scale": 3,
            "layers": [{"image": "screen.png", "keys": [[0, 0, 0, 402, 874, 1, 0]]}],
            "camera": [
                {"frame": 0, "focus": [201, 437], "zoom": 1.0},
                {"frame": 20, "focus": [201, 500], "zoom": 1.4},
                {"frame": 79, "focus": [201, 500], "zoom": 1.4},
            ],
            "events": [{"id": "open", "frame": 50, "x": 201, "y": 520}],
        }

    def test_neutral_camera_plan_validates_and_checks_visible_target(self):
        scene, config, journal = validate(self.plan, self.root)
        self.assertEqual(scene.size, (1206, 2622))
        self.assertEqual(journal["events"][0]["time"], 50 / 60)
        self.plan["events"][0]["y"] = 20
        with self.assertRaisesRegex(ValueError, "hides action open"):
            validate(self.plan, self.root)
        self.plan["events"][0]["y"] = 520
        self.plan["camera"][2]["zoom"] = 1.7
        with self.assertRaisesRegex(ValueError, "exceeds capture scale"):
            validate(self.plan, self.root)

    def test_camera_needs_layers_not_video(self):
        self.plan.pop("layers")
        self.plan["video"] = "screen.png"
        with self.assertRaisesRegex(ValueError, "layered screens"):
            validate(self.plan, self.root)


if __name__ == "__main__":
    unittest.main()