"""Frame-indexed screen renderer. Coordinates are window points, times are 60 Hz ticks."""
import math
import json
from bisect import bisect_right
from collections import OrderedDict
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

from media_io import sha256


def finite(number):
    return type(number) in (float, int) and math.isfinite(number)


def ease(t, curve):
    if curve == "linear":
        return t
    if curve == "step":
        return 0
    if curve == "smooth":
        return t*t*(3-2*t)
    if curve == "decelerate":
        return 1 - (1-t)**3
    if curve == "settle":
        # Normalized damped step response. Small overshoot, zero initial velocity.
        def step(u):
            return 1 - math.exp(-8*u)*(math.cos(6*u) + 8/6*math.sin(6*u))
        return step(t) / step(1)
    raise ValueError(f"Unknown curve {curve}")


def pose(keys, frame):
    right = bisect_right([k[0] for k in keys], frame)
    if right == 0:
        return keys[0][1:7]
    left = keys[right-1]
    if right == len(keys):
        return left[1:7]
    end = keys[right]
    t = ease((frame-left[0])/(end[0]-left[0]), left[7] if len(left) == 8 else "smooth")
    return [a + (b-a)*t for a, b in zip(left[1:7], end[1:7])]


def rect(box, scale):
    x, y, w, h = box
    return tuple(round(v*scale) for v in (x, y, x+w, y+h))


def valid_box(box):
    return len(box) == 4 and all(map(finite, box)) and min(box[2:]) > 0


class Scene:
    def __init__(self, plan, folder):
        self.scale = plan.get("scale", 3)
        if type(self.scale) is not int or not 1 <= self.scale <= 6:
            raise ValueError("scale must be an integer from 1 to 6")
        self.size = tuple(v*self.scale for v in plan["viewport"])
        if math.prod(self.size) > 16000000:
            raise ValueError("Screen exceeds 16 MP. Use the actual portrait viewport and pixel ratio")
        self.count = plan["frames"]
        self.background = plan.get("background", "#ffffff")
        self.layers = plan["layers"]
        self.assets = {}
        self.cache = OrderedDict()
        self.bytes = 0
        self.folder = Path(folder)
        if not self.layers:
            raise ValueError("Provide at least one layer")
        for layer in self.layers:
            images = layer.get("sequence", [layer.get("image")])
            if not images or ("image" in layer and "sequence" in layer):
                raise ValueError("Choose one image or a sequence of images")
            for name in images:
                if not isinstance(name, str) or not name:
                    raise ValueError("Missing image path")
                if name not in self.assets:
                    path = self.folder / name
                    with Image.open(path) as src:
                        if src.format != "PNG" or src.width*src.height > 12000000:
                            raise ValueError(f"Use a PNG up to 12 MP per layer: {name}")
                        src.verify()
                    self.assets[name] = sha256(path)
            if "motion" in layer:
                proof = layer["motion"]
                manifest = json.loads((self.folder/proof).read_text())
                self.assets[proof] = sha256(self.folder/proof)
                if (len(images) < 2 or len(set(manifest["frame_sha256"])) < 2
                        or [self.assets[name] for name in images] != manifest["frame_sha256"]
                        or layer.get("every", 1) != manifest["every"]
                        or layer.get("asset_id") != manifest["identity"]):
                    raise ValueError("Animated layer differs from its source asset, frame sequence or cadence")
            start, end = layer.get("start", 0), layer.get("end", self.count)
            every = layer.get("every", 1)
            if (not all(type(n) is int for n in (start, end, every))
                    or not 0 <= start < end <= self.count or every < 1
                    or start+(len(images)-1)*every >= end):
                raise ValueError("Invalid layer interval or truncated sequence")
            if "clip" in layer and not valid_box(layer["clip"]):
                raise ValueError("Invalid layer clip")
            prev = -1
            if not layer["keys"]:
                raise ValueError("Empty keyframes")
            for key in layer["keys"]:
                if (len(key) not in (7, 8) or type(key[0]) is not int
                        or not prev < key[0] < self.count or not valid_box(key[1:5])
                        or not all(map(finite, key[5:7])) or not 0 <= key[5] <= 1 or key[6] < 0):
                    raise ValueError(f"Invalid or out-of-order key {key}")
                if len(key) == 8:
                    ease(0, key[7])
                prev = key[0]

    def source(self, name):
        if name in self.cache:
            self.cache.move_to_end(name)
            return self.cache[name]
        with Image.open(self.folder / name) as src:
            if "A" in src.getbands() or "transparency" in src.info:
                im = src.convert("RGBA")
            else:
                im = src.convert("RGB")
        self.bytes += im.width*im.height*len(im.getbands())
        while self.bytes > 96*1024**2 and self.cache:
            _, old = self.cache.popitem(last=False)
            self.bytes -= old.width*old.height*len(old.getbands())
        self.cache[name] = im
        return im

    def state(self, frame):
        if not 0 <= frame < self.count:
            raise ValueError("Frame outside timeline")
        for layer in self.layers:
            start = layer.get("start", 0)
            if not start <= frame < layer.get("end", self.count):
                continue
            sequence = layer.get("sequence", [layer.get("image")])
            name = sequence[min(len(sequence)-1, (frame-start)//layer.get("every", 1))]
            x, y, w, h, a, r = pose(layer["keys"], frame)
            box = rect((x, y, w, h), self.scale)
            clip = rect(layer["clip"], self.scale) if "clip" in layer else (0, 0, *self.size)
            if a > 0:
                yield name, box, clip, min(255, round(a*255)), max(0, round(r*self.scale))

    def draw(self, state):
        result = Image.new("RGB", self.size, self.background)
        for name, (x, y, right, bottom), clip, alpha, radius in state:
            w, h = right-x, bottom-y
            if min(w, h) <= 0 or w*h > 16000000:
                raise ValueError(f"Invalid raster size for {name}: {w}x{h}")
            l, t = max(x, clip[0], 0), max(y, clip[1], 0)
            u, v = min(right, clip[2], result.width), min(bottom, clip[3], result.height)
            if u <= l or v <= t:
                continue
            im = self.source(name)
            if im.size != (w, h):
                im = im.resize((w, h), Image.Resampling.LANCZOS)
            mask = im.getchannel("A") if im.mode == "RGBA" else None
            if radius:
                corners = Image.new("L", (w, h))
                ImageDraw.Draw(corners).rounded_rectangle((0, 0, w-1, h-1), radius, 255)
                mask = ImageChops.multiply(mask, corners) if mask is not None else corners
            if alpha != 255:
                mask = mask.point(lambda p: round(p*alpha/255)) if mask is not None else Image.new("L", (w, h), alpha)
            if (l, t, u, v) != (x, y, right, bottom):
                region = (l-x, t-y, u-x, v-y)
                im = im.crop(region)
                if mask is not None:
                    mask = mask.crop(region)
            result.paste(im, (l, t), mask)
        return result

    def stream(self):
        previous = None
        for frame in range(self.count):
            state = tuple(self.state(frame))
            if state != previous:
                raw = self.draw(state).tobytes()
                previous = state
            yield raw
