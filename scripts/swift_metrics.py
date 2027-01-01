"""Line-delimited text metrics for portable single-line Swift labels."""

from functools import lru_cache
import json
import math
import sys
from pathlib import Path
from PIL import ImageFont


def main():
    scale, fallback, fonts = json.loads(Path("metrics.json").read_text())

    @lru_cache(maxsize=32)
    def face(size, weight):
        font = ImageFont.truetype(fonts.get(weight, fallback), size)
        if weight not in fonts:
            font.set_variation_by_name(weight)
        return font

    for line in sys.stdin:
        request = json.loads(line)
        if isinstance(request, dict):
            from swift_layout import solve
            print(json.dumps(solve(tuple(map(tuple,request["views"])),tuple(map(tuple,request["rules"])))),flush=True)
            continue
        text, points, weight = request
        font = face(round(points * scale), weight)
        width = math.ceil(font.getlength(text)) / scale
        print(json.dumps([width, sum(font.getmetrics()) / scale]), flush=True)


if __name__ == "__main__":
    main()
