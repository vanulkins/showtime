"""Compile the optional Linux text and graphics libraries for the reviewed Swift host."""

import os
import platform
import shutil
import subprocess
from pathlib import Path

from media_io import sha256

ROOT = Path(__file__).resolve().with_name("graphics")
PREFIX = Path.home() / ".local/opt"
HEADERS = (
    ".",
    "pango-1.0",
    "glib-2.0",
    "harfbuzz",
    "cairo",
    "freetype2",
    "fribidi",
    "libpng16",
    "pixman-1",
)
SONAMES = (
    "libcairo.so.2",
    "libpango-1.0.so.0",
    "libpangocairo-1.0.so.0",
    "libpangoft2-1.0.so.0",
    "libfontconfig.so.1",
    "libgobject-2.0.so.0",
    "libglib-2.0.so.0",
    "libm.so.6",
)


def fingerprints():
    return {
        p.name: sha256(p) for p in ROOT.iterdir() if p.suffix in (".swift", ".c", ".h")
    }


def build(folder, env):
    local = PREFIX / "showtime-graphics-v1/usr"
    base = Path(
        os.environ.get("SHOWTIME_GRAPHICS_ROOT", local if local.exists() else "/usr")
    )
    inc = base / "include"
    multiarch = platform.machine() + "-linux-gnu"
    includes = [inc / d for d in HEADERS] + [
        base / "lib" / multiarch / "glib-2.0/include"
    ]
    if not (inc / "pango-1.0/pango/pangocairo.h").is_file():
        raise ValueError(
            "Install Pango, Cairo and Fontconfig development files for the Linux graphics host"
        )
    swift = Path(
        os.environ.get("SHOWTIME_SWIFT_ROOT", PREFIX / "showtime-swift/tool/usr")
    )
    cc = swift / "bin/clang"
    gcc = swift.parents[1] / "gcc/usr"
    command = [
        str(cc) if cc.is_file() else shutil.which("clang") or "cc",
        "-std=c11",
        "-O2",
        "-fPIC",
        "-shared",
        "-Wl,-z,defs",
        "-Wall",
        "-Wextra",
    ]
    if gcc.is_dir() and cc.is_file():
        command.append("--gcc-toolchain=" + str(gcc))
    command += ["-I" + str(p) for p in includes]
    command += [str(p) for p in sorted(ROOT.glob("*.c"))]
    command += ["-l:" + name for name in SONAMES]
    command += ["-o", "libSTGraphics.so"]
    result = subprocess.run(
        command,
        cwd=folder,
        env=env,
        capture_output=True,
        timeout=120,
        text=True,
        check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr[:3200])
    shutil.copyfile(ROOT / "STGraphics.h", folder / "STGraphics.h")
    with (folder / "module.modulemap").open("a") as modules:
        modules.write('module STGraphics { header "STGraphics.h" export * }\n')
    env["ST_FONTS_PATH"] = (
        str(base / "share/fonts/truetype") if base != Path("/usr") else ""
    )
    return ["-Xcc", "-I" + str(inc / "cairo"), "-D", "ST_GRAPHICS"]


def required(program, inputs):
    import re

    dependency = re.compile(
        r"(?m)^\s*(?:@_exported\s+)?import\s+(?:CoreImage|CoreText|ImageIO|UniformTypeIdentifiers|AVFoundation|QuartzCore)\b"
    )
    return bool(
        dependency.search(program)
        or any(dependency.search(body) for files in inputs.values() for body in files)
    )


def prepare_assets(repo, spec, folder, used, scale):
    """Make declared raster and PDF assets visible to UIKit initializers in the Swift process."""
    import hashlib
    import json
    import math
    import re
    from io import BytesIO

    import source_art
    from PIL import Image

    mapping = {}
    for key, path in spec.get("assets", {}).items():
        suffix = Path(path).suffix.lower()
        if suffix not in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".svg"):
            continue
        data = source_art.blob(repo, path)
        used[path] = hashlib.sha256(data).hexdigest()
        if suffix == ".pdf":
            import pypdfium2 as pdf

            with pdf.PdfDocument(data) as document:
                page = document[0]
                size = tuple(math.ceil(s * scale) for s in page.get_size())
            ratio = scale
        elif suffix == ".svg":
            from xml.etree import ElementTree

            if len(data) > 4_000_000 or b"<!DOCTYPE" in data:
                raise ValueError("Unsupported SVG document")
            root = ElementTree.fromstring(data)
            box = re.split("[, ]+", root.get("viewBox", "").strip())
            dims = (root.get("width"), root.get("height"))
            if not all(dims) and len(box) == 4:
                dims = box[2:]
            if not all(dims):
                raise ValueError(f"Missing SVG dimensions in {path}")
            size = tuple(math.ceil(float(s.removesuffix("px")) * scale) for s in dims)
            ratio = scale
        else:
            with Image.open(BytesIO(data)) as original:
                size = original.size
            match = re.search(r"@(\d+)x(?:~\w+)?$", Path(path).stem)
            ratio = int(match[1]) if match else 1
        if size[0] * size[1] > 16_777_216:
            raise ValueError(f"Asset exceeds CPU surface limit: {path}")
        target = folder / f"graphics-{len(mapping)}.png"
        source_art.decode(data, suffix, size).save(target)
        mapping[key] = {
            "path": target.name,
            "scale": spec.get("assetScales", {}).get(key, ratio),
        }
    (folder / "graphics-assets.json").write_text(json.dumps(mapping))


def unpack_raster(node, size):
    import base64
    from io import BytesIO

    from PIL import Image

    data = base64.b64decode(node["raster"], validate=True)
    with Image.open(BytesIO(data), formats=["PNG"]) as im:
        if im.width * im.height > 12_000_000 or any(
            abs(a - b) > 1 for a, b in zip(im.size, size)
        ):
            raise ValueError("Inconsistent custom drawing size")
        return im.convert("RGBA").crop((0, 0, *size))


def inverse_projection(transform, x0, y0, scale):
    """Inverse pixel mapping of a transformed z=0 layer about its anchor."""
    a, b, c, d, tx, ty, px, py, w = transform
    px /= scale
    py /= scale
    # Row-major forward 3x3 map from screen coordinates into the projected plane.
    a += x0 * px
    b += y0 * px
    c += x0 * py
    d += y0 * py
    tx = scale * tx + x0 * w - x0 * a - y0 * c
    ty = scale * ty + y0 * w - x0 * b - y0 * d
    w -= x0 * px + y0 * py
    m = (
        d * w - ty * py,
        tx * py - c * w,
        c * ty - tx * d,
        ty * px - b * w,
        a * w - tx * px,
        tx * b - a * ty,
        b * py - d * px,
        c * px - a * py,
        a * d - c * b,
    )
    if abs(m[-1]) < 1e-12 or abs(a * m[0] + c * m[3] + tx * m[6]) < 1e-12:
        return None
    return tuple(value / m[-1] for value in m[:8])
