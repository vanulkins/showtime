"""Decode the original asset from a pinned Git blob, without running app code."""
from io import BytesIO
import gzip
import json
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageColor, ImageDraw, ImageFont, ImageOps

FONT = Path(__file__).resolve().parents[1] / "assets/inter/Inter.ttf"


def blob(repo, path):
    return subprocess.check_output(["git", "-C", str(repo.root), "cat-file", "blob",
                                    repo.revision + ":" + path])


def dimensions(dims):
    if (not isinstance(dims, (list, tuple)) or len(dims) != 2 or
            not all(type(v) is int and 0 < v <= 8192 for v in dims)):
        raise ValueError("Expected positive pixel dimensions [width,height]")
    return tuple(dims)


def validate_svg(data):
    """Accept self-contained SVG including a plain DOCTYPE, never entities or linked content."""
    if len(data) > 4_000_000:
        raise ValueError("Unsupported SVG document")
    svg = data.decode()
    if re.search(r'(?:href\s*=\s*["\'](?!#)|url\(\s*[^#]|<!ENTITY|<image\b)', svg, re.I):
        raise ValueError("Use self-contained vector assets")
    return svg


def decode(data, suffix, size, frame=0, tint=None, *, pdf_mode="scaleAspectFit"):
    width, height = dimensions(size)
    if suffix == ".pdf":
        import pypdfium2 as pdf
        with pdf.PdfDocument(data) as doc:
            page = doc[0]
            fit = min if pdf_mode == "scaleAspectFit" else max
            ratio = fit(width / page.get_width(), height / page.get_height())
            if ratio ** 2 * page.get_width() * page.get_height() > 32000000:
                raise ValueError("Oversized PDF render")

            bitmap = page.render(scale=ratio, fill_color=(0, 0, 0, 0))
            im = bitmap.to_pil().convert("RGBA").copy()
            if pdf_mode == "scaleToFill":
                im = im.resize(size, Image.Resampling.LANCZOS)
            elif pdf_mode == "scaleAspectFill":
                im = ImageOps.fit(im, size, method=Image.Resampling.LANCZOS)
    elif suffix == ".svg":
        from resvg_py import svg_to_bytes
        svg = validate_svg(data)
        im = Image.open(BytesIO(svg_to_bytes(svg_string=svg, width=width, height=height))).convert("RGBA")
    elif suffix in (".tgs", ".json"):
        from rlottie_python import LottieAnimation
        if suffix == ".tgs":
            with gzip.GzipFile(fileobj=BytesIO(data)) as f:
                data = f.read(16 * 1024 * 1024 + 1)
            if len(data) > 16 * 1024 * 1024:
                raise ValueError("Oversized Lottie animation")
        obj = json.loads(data)
        if not obj.get("layers") or any(a.get("p") or a.get("u") for a in obj.get("assets", [])):
            raise ValueError("Use self-contained vector Lottie animations")
        animation = LottieAnimation.from_data(data.decode())
        count = animation.lottie_animation_get_totalframe()
        if frame == "last":
            frame = count - 1
        if type(frame) is not int or not 0 <= frame < count:
            raise ValueError(f"Choose a frame within the animation ({count} frames)")
        im = animation.render_pillow_frame(frame, width=width, height=height).convert("RGBA")
    elif suffix in (".png", ".jpg", ".jpeg", ".webp"):
        im = Image.open(BytesIO(data)).convert("RGBA")
        if min(im.width / width, im.height / height) < .999:
            raise ValueError("Raster too small. Select a larger original or vector from the checkout.")
    else:
        raise ValueError("Unsupported source asset format")
    im.thumbnail(size, Image.Resampling.LANCZOS)
    if tint:
        mask = im.getchannel("A")
        im = Image.new("RGBA", im.size, tint)
        im.putalpha(mask)
    out = Image.new("RGBA", size)
    out.alpha_composite(im, ((width-im.width)//2, (height-im.height)//2))
    return out


def text_layer(text, px, color, weight):
    font = ImageFont.truetype(str(FONT), px)
    font.set_variation_by_name(weight)
    left, top, right, bottom = font.getbbox(text)
    im = Image.new("RGBA", (right-left, bottom-top))
    ImageDraw.Draw(im).text((-left, -top), text, font=font, fill=color)
    return im


def render(repo, part, scale):
    """Use fields that the compositor can actually check against the cited source."""
    kind = part.get("kind")
    if "file" in part or not kind:
        raise ValueError("Loose component PNGs are not source UI. Use pinned assets or source primitives.")
    if kind == "asset":
        path = part["asset"]
        names = {Path(path).name, Path(path).stem}
        if Path(path).parent.name.endswith(".imageset"):
            names.add(Path(path).parent.name.removesuffix(".imageset"))
        if not any(re.search(r"(?<![\w.-])" + re.escape(k) + r"(?![\w.-])", part["match"])
                   for k in names if k):
            raise ValueError(f"{path}: bind the asset name at its actual use site")
        return decode(blob(repo, path), Path(path).suffix.lower(), part["size"],
                      part.get("frame", 0), part.get("tint"))
    if kind == "panel":
        w, h = dimensions(part["size"])
        radius = part.get("radius", 0)
        literals = [float(n) for n in re.findall(r'(?<![\w.])\d+(?:\.\d+)?(?![\w.])', part["match"])]
        if not any(v in literals for v in (w/scale, h/scale, radius) if v > 0):
            raise ValueError("Bind panel width, height or nonzero radius in points to a source literal")
        layer = Image.new("RGBA", (w, h))
        ImageDraw.Draw(layer).rounded_rectangle((0, 0, w-1, h-1), radius*scale,
                                                fill=ImageColor.getrgb(part["fill"]))
        return layer
    if kind in ("label", "value"):
        text = part["text"]
        if kind == "label" and text not in part["match"]:
            raise ValueError("Bind existing labels to the literal localized string")
        if not text.strip() or "\n" in text or not 0 < part["pt"] <= 256:
            raise ValueError("Use a single line of text with a positive font size")
        return text_layer(text, round(part["pt"] * scale), part["color"], part.get("weight", "Regular"))
    raise ValueError(f"Unknown source component {kind}. See docs/app-ui.md.")
