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
        text, points, weight = json.loads(line)
        font = face(round(points * scale), weight)
        width = math.ceil(font.getlength(text)) / scale
        print(json.dumps([width, sum(font.getmetrics()) / scale]), flush=True)


if __name__ == "__main__":
    main()
