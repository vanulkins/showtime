"""Bounded ImageIO metadata / decode worker for reviewed Swift hosts."""

import json
import sys
import warnings
from io import BytesIO

from PIL import Image, ImageOps

FORMATS = {
    "PNG": "public.png",
    "JPEG": "public.jpeg",
    "GIF": "com.compuserve.gif",
    "WEBP": "org.webmproject.webp",
    "TIFF": "public.tiff",
    "BMP": "com.microsoft.bmp",
}
MAX_PIXELS = 16_777_216


def convert(data, operation, index=0, size=0, orient=False):
    if not data or len(data) > 64 * 1024 * 1024:
        raise ValueError("Invalid image data length")
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        return _convert(data, operation, index, size, orient)


def _convert(data, operation, index, size, orient):
    with Image.open(BytesIO(data), formats=list(FORMATS)) as im:
        if max(im.size) > 65535 or im.width * im.height > 100_000_000:
            raise ValueError("Dimensions exceed CPU limits")
        if operation == "info":
            count = getattr(im, "n_frames", 1)
            props = {
                "PixelWidth": im.width,
                "PixelHeight": im.height,
                "Orientation": im.getexif().get(274, 1),
            }
            if im.format == "PNG":
                png = {"InterlaceType": im.info.get("interlace", 0)}
                if "loop" in im.info:
                    png["LoopCount"] = im.info["loop"]
                if "duration" in im.info:
                    png["DelayTime"] = im.info["duration"] / 1000
                props["{PNG}"] = png
            return json.dumps(
                {"type": FORMATS[im.format], "count": count, "properties": props}
            ).encode()
        if operation != "decode" or index < 0 or index >= 4096:
            raise ValueError("Invalid decoded frame")
        if index:
            im.seek(index)
        if size > 0:
            im.draft("RGB", (size, size))
        if im.width * im.height > MAX_PIXELS:
            raise ValueError("Decoded surface exceeds CPU limits")
        if size > 0:
            im.thumbnail((size, size), Image.Resampling.LANCZOS)
        if orient:
            im = ImageOps.exif_transpose(im)
        output = BytesIO()
        im.convert("RGBA").save(output, format="PNG", compress_level=1)
        return output.getvalue()


if __name__ == "__main__":
    try:
        sys.stdout.buffer.write(
            convert(
                sys.stdin.buffer.read(64 * 1024 * 1024 + 1),
                sys.argv[1],
                int(sys.argv[2]),
                int(sys.argv[3]),
                sys.argv[4] == "1",
            )
        )
    except (
        ValueError,
        TypeError,
        SyntaxError,
        EOFError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        sys.exit(1)
