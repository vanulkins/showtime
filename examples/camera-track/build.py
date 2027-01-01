#!/usr/bin/env python3
"""Neutral camera-track example on the bundled Showtime assets.

Creates a small synthetic layered plan (no product UI, no private fixtures) that
pans and zooms the composed phone, taps one target and returns to the opening
pose. Run offline.py check/render on the generated scene.json.
"""
import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
VIEWPORT = [402, 874]
SCALE = 4
FRAMES = 120
LOW = ([201, 700], 1.5)
FULL = ([201, 437], 1.0)


def interpolate_pose(left, right, t):
    focus = [left[0][0] + (right[0][0] - left[0][0]) * t,
             left[0][1] + (right[0][1] - left[0][1]) * t]
    zoom = math.exp(math.log(left[1]) + (math.log(right[1]) - math.log(left[1])) * t)
    return focus, zoom


def state_image(path, pressed):
    width, height = VIEWPORT[0] * SCALE, VIEWPORT[1] * SCALE
    image = Image.new("RGB", (width, height), (244, 246, 250))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((30*SCALE, 50*SCALE, width-30*SCALE, 250*SCALE), 24*SCALE, fill=(226, 234, 246))
    draw.rounded_rectangle((30*SCALE, 290*SCALE, width-30*SCALE, 560*SCALE), 24*SCALE, fill=(236, 240, 232))
    draw.rounded_rectangle((30*SCALE, 600*SCALE, width-30*SCALE, 840*SCALE), 24*SCALE, fill=(250, 240, 224))
    colour = (0, 110, 230) if pressed else (70, 140, 255)
    draw.rounded_rectangle((60*SCALE, 735*SCALE, width-60*SCALE, 815*SCALE), 40*SCALE, fill=colour)
    for index in range(3):
        draw.rectangle((50*SCALE, (80 + index*24)*SCALE, (300 - index*40)*SCALE, (90 + index*24)*SCALE),
                       fill=(120 + index*30, 130 + index*30, 150 + index*30))
    image.save(path)


def build(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    state_image(out / "before.png", False)
    state_image(out / "after.png", True)
    # Periodic camera: linear out to the lower action, hold, linear back so frame N-1
    # is one return step before frame 0 (no duplicate or jumping seam frame).
    last_focus, last_zoom = interpolate_pose(LOW, FULL, 29.0 / 30.0)
    plan = {
        "version": 1, "viewport": VIEWPORT, "scale": SCALE, "frames": FRAMES,
        "layout": "full", "device": "iphone-17-pro-silver", "palette": "sage",
        "layers": [
            {"image": "before.png", "start": 0, "end": 55, "keys": [[0, 0, 0, 402, 874, 1, 0]]},
            {"image": "after.png", "start": 55, "end": FRAMES, "keys": [[0, 0, 0, 402, 874, 1, 0]]},
        ],
        "camera": [
            {"frame": 0, "focus": FULL[0], "zoom": FULL[1], "curve": "linear"},
            {"frame": 20, "focus": LOW[0], "zoom": LOW[1], "curve": "linear"},
            {"frame": 90, "focus": LOW[0], "zoom": LOW[1], "curve": "linear"},
            {"frame": 119, "focus": last_focus, "zoom": last_zoom},
        ],
        "loop": {"max_jump_ratio": 4.0},
        "events": [{"id": "button", "frame": 50, "x": 201, "y": 775}],
        "ui": {"mode": "original",
               "brief": "Neutral synthetic control used only to exercise the camera track on bundled assets."},
    }
    (out / "scene.json").write_text(json.dumps(plan, indent=2) + "\n")
    print(out / "scene.json")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: build.py OUTPUT_DIR")
    build(sys.argv[1])
