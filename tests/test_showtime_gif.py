import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import showtime_gif as gif


class MobileGIFTests(unittest.TestCase):
    full = {"screen": [580,134,759,1652]}
    top = {"screen": [262,171,1397,3039]}

    def test_mobile_regression_with_camera(self):
        plan = dict(geometry=[self.top, self.full, self.top])
        policy = gif.mobile_policy(plan, 590)
        self.assertEqual(policy["minimum_edge"], 1536)
        with self.assertRaisesRegex(ValueError, "356px"):
            gif.validate_size((900,900), policy)
        self.assertEqual(gif.validate_size((1536,1536), policy), 607.2)

    def test_retain_detail_and_handle_missing_source(self):
        report = dict(geometry=self.full, source_size=[1206,2622])
        for plan in (report,self.full):
            policy = gif.mobile_policy(plan)
            self.assertEqual(policy["minimum_edge"], 1920)
            with self.assertRaises(ValueError):
                gif.validate_size((1536,1536),policy)
        self.assertEqual(gif.mobile_policy(self.full,700)["minimum_edge"],1771)
        self.assertEqual(gif.mobile_policy(self.top,1206)["minimum_edge"],1658)

    def test_invalid_framing(self):
        for bad in ({"geometry":[]}, {"screen":[1920,0,10,10]}, {"screen":[0,0,-1,50]}):
            with self.assertRaises(ValueError):
                gif.mobile_policy(bad)
        for size in [(1920,1080),(2048,2048)]:
            with self.assertRaises(ValueError):
                gif.validate_size(size, gif.mobile_policy(self.full))

    def test_small_output_is_rejected_before_encoding(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            master = root / "showtime.mp4"
            target = root / "tiny.gif"
            master.with_suffix(".render.json").write_text(json.dumps({"geometry": self.full}))
            with patch.object(sys, "argv", ["showtime_gif.py","export",str(master),str(target),"--edge","900"]), \
                 patch.object(gif,"encode") as encoder, patch.object(sys,"stderr"), self.assertRaises(SystemExit):
                gif.main()
            encoder.assert_not_called()
            self.assertFalse(target.exists())

    def test_gif_requires_loop_and_correct_duration(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/"test.gif"
            a = Image.new("P",(32,32),0)
            b = Image.new("P",(32,32),1)
            for image in (a,b):
                image.putpalette([0,0,0,255,255,255])
            with patch.object(gif, "validate_size", return_value=32):
                for loop in (1,0):
                    a.save(path,save_all=True,append_images=[b],duration=100,loop=loop)
                    if loop:
                        with self.assertRaisesRegex(ValueError,"loop"):
                            gif.inspect_gif(path, {}, .2)
                    else:
                        self.assertEqual(gif.inspect_gif(path, {}, .2)["frames"],2)
                        with self.assertRaisesRegex(ValueError,"duration"):
                            gif.inspect_gif(path, {}, .4)
