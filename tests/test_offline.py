import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from layers import Scene, pose
from offline import validate, encode, profile
from server_stage import backdrop
from compose_pilot import geometry


class OfflineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in ("red", "blue"):
            Image.new("RGB", (40, 87), name).save(self.root / (name+".png"))
        self.plan = dict(version=1, layout="full", device="iphone-17-pro-silver",
                         palette="pastel", frames=60, viewport=[40,87], scale=1,
                         layers=[{"image":"red.png","keys":[[0,0,0,40,87,1,0]]}],
                         events=[dict(id="open",x=15,y=35,frame=30)])

    def test_screenshot_is_pixel_exact_and_random_access(self):
        scene, _, _ = validate(self.plan, self.root)
        im = scene.draw(scene.state(57))
        self.assertEqual(im.tobytes(), next(scene.stream()))
        with Image.open(self.root/"red.png") as original:
            self.assertIsNone(ImageChops.difference(original, im).getbbox())

    def test_scroll_clip_and_character_sequence(self):
        self.plan["layers"].append({"sequence":["red.png","blue.png"],"every":2,
                                   "start":2, "end":9, "clip":[2,6,36,55],
                                   "keys":[[2,0,0,40,87,1,0,"linear"],[8,0,-12,40,87,1,0]]})
        scene, _, _ = validate(self.plan, self.root)
        for index in (3,4,8,9):
            im = scene.draw(scene.state(index))
            self.assertEqual(im.getpixel((20,30)), (0,0,255) if 4 <= index < 9 else (255,0,0))
            self.assertEqual(im.getpixel((20,1)), (255,0,0))

    def test_contact_and_hold_timing(self):
        self.plan["events"][0].update(type="long_press", hold_frames=10)
        _, _, journal = validate(self.plan, self.root)
        self.assertEqual(journal["events"][0]["time"], .5)
        self.assertEqual(journal["events"][0]["hold_seconds"], 10/60)
        self.plan["events"][0]["hold_frames"] = 20
        with self.assertRaisesRegex(ValueError, "cuts off"):
            validate(self.plan, self.root)

    def test_all_catalog_phones_and_crops(self):
        for phone in json.loads((ROOT/"assets/showtime/phones.json").read_text())["phones"]:
            self.plan["device"] = phone["id"]
            self.assertEqual(geometry(profile(self.plan))["device"][1::2],[90,1740])
        self.plan.update(layout="crop-top")
        self.plan["events"][0]["y"] = 84
        with self.assertRaisesRegex(ValueError,"hides action"):
            validate(self.plan,self.root)
        self.plan.update(layout="crop-bottom")
        validate(self.plan,self.root)

    def test_reject_invalid_animations(self):
        for key in ([0,0,0,40,87,1,0], [1,0,0,40,87,1,0,"err"],
                    [1,0,0,40,87,float("nan"),0], [60,0,0,40,87,1,0]):
            self.plan["layers"][0]["keys"] = [[0,0,0,40,87,1,0], key]
            with self.assertRaises(ValueError):
                validate(self.plan,self.root)

    def test_curve_reaches_endpoint(self):
        keys = [[1,0,0,4,4,1,0,"settle"],[41,100,0,4,4,1,0]]
        self.assertGreater(pose(keys,22)[0],100)
        self.assertEqual(pose(keys,41)[0],100)

    def test_glass_only_inside_mask_even_at_the_edge(self):
        image = Image.new("RGB",(64,64),"black")
        image.paste("white",(32,0,64,64))
        tile = Image.new("RGBA",(50,50))
        tile.paste((50,120,255,128),(34,22,39,29))
        original = image.copy()
        backdrop(image, [(-4,-10,tile)], 6, 128/255)
        self.assertEqual(ImageChops.difference(original,image).getbbox(),(30,12,35,19))

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "requires FFmpeg")
    def test_rgb_round_trip_and_video_input(self):
        self.plan["layers"].append(dict(image="blue.png",keys=[[0,0,0,40,87,0,0],[59,0,0,40,87,1,0]]))
        scene, _, _ = validate(self.plan,self.root)
        target = self.root/"screen.mp4"
        encode(scene, target)
        raw = subprocess.check_output(["ffmpeg","-v","error","-i",str(target),"-f","rawvideo","-pix_fmt","rgb24","-"])
        self.assertEqual(raw,b"".join(scene.stream()))
        self.plan.pop("layers")
        self.plan["video"] = "screen.mp4"
        self.assertIsNone(validate(self.plan,self.root)[0])
        self.plan["frames"] += 1
        with self.assertRaisesRegex(ValueError,"exceeds footage"):
            validate(self.plan,self.root)


if __name__ == "__main__":
    unittest.main()
