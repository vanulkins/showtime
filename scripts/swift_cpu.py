"""Execute reviewed Swift sources with Foundation and a portable subset of view APIs."""

import argparse
import shutil
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from media_io import save_json, sha256
from repo_ui import Checkout
import source_art

BRIDGE = Path(__file__).with_name("PortableViews.swift")


def sources(repo, paths):
    chunks = [BRIDGE.read_text()]
    hashes = {}
    for path in paths:
        if not path.endswith(".swift") or path in hashes:
            raise ValueError(f"Expected a distinct Swift file: {path}")
        content = repo.read(path)
        hashes[path] = repo.blobs[path][0]
        # Never erase unresolved framework imports.
        chunks.append(
            re.sub(r"(?m)^[ \t]*import (UIKit|CoreGraphics)[ \t]*$", "", content)
        )
    return "\n".join(chunks), hashes


def execute(program, folder):
    script = folder / "main.swift"
    script.write_text(program)
    # This is real program execution. The caller must review source and use isolation.
    swift = shutil.which("swift") or str(
        Path.home() / ".local/opt/showtime-swift/bin/swift"
    )
    result = subprocess.run(
        [swift, str(script)], cwd=folder, capture_output=True, timeout=150, text=True
    )
    if result.returncode:
        raise ValueError(result.stderr[:2500] or f"Swift exited {result.returncode}")
    return json.loads((folder / "output.json").read_text())


def emit(expression):
    return (
        """
let stData = try JSONSerialization.data(withJSONObject: stJSON("""
        + expression
        + """), options: [.sortedKeys])
try stData.write(to: URL(fileURLWithPath: "output.json"))
"""
    )


def rgba(values):
    return tuple(round(min(max(0, v), 1) * 255) for v in values)


def draw(tree, scale, repo, assets, fonts, used):
    def paint(node, parent, depth):
        if depth > 64:
            raise ValueError("Too many nested views")
        if node["hidden"] or node["alpha"] <= 0:
            return
        x, y, w, h = node["frame"]
        pos = (parent[0] + x, parent[1] + y)
        left, top = [round(a * scale) for a in pos]
        width, height = (
            round((pos[0] + w) * scale) - left,
            round((pos[1] + h) * scale) - top,
        )
        if (
            width * height > 12000000
            or max(width, height) > 16384
            or min(width, height) < 0
        ):
            raise ValueError("Unsupported view dimensions")
        group = node["alpha"] < 1 or node["clip"]
        before = None
        if group:
            before = canvas.copy()
            canvas.paste((0, 0, 0, 0), (0, 0, *canvas.size))
        if min(width, height) > 0:
            size = width, height
            shape = (0, 0, width - 1, height - 1)
            radius = round(scale * node["radius"])
            surface = Image.new("RGBA", size)
            if "fill" in node:
                ImageDraw.Draw(surface).rounded_rectangle(
                    shape, radius, fill=rgba(node["fill"])
                )
            if "asset" in node:
                path = assets[node["asset"]]
                data = source_art.blob(repo, path)
                used[path] = hashlib.sha256(data).hexdigest()
                suffix = Path(path).suffix.lower()
                if suffix in (".png", ".jpg", ".jpeg", ".webp"):
                    from io import BytesIO

                    im = Image.open(BytesIO(data)).convert("RGBA")
                    if node["mode"] == "scaleAspectFill":
                        im = ImageOps.fit(im, size, method=Image.Resampling.LANCZOS)
                    elif node["mode"] == "scaleAspectFit":
                        im = ImageOps.contain(im, size, method=Image.Resampling.LANCZOS)
                    else:
                        im = im.resize(size, Image.Resampling.LANCZOS)
                elif node["mode"] == "scaleAspectFit":
                    im = source_art.decode(data, suffix, size)
                else:
                    raise ValueError("Vector images require scaleAspectFit")
                surface.alpha_composite(
                    im, ((width - im.width) // 2, (height - im.height) // 2)
                )
            if "text" in node:
                weight = node["weight"]
                if weight in fonts:
                    from io import BytesIO

                    path = fonts[weight]
                    data = source_art.blob(repo, path)
                    used[path] = hashlib.sha256(data).hexdigest()
                    font = ImageFont.truetype(
                        BytesIO(data), round(scale * node["fontSize"])
                    )
                else:
                    font = ImageFont.truetype(
                        str(source_art.FONT), round(scale * node["fontSize"])
                    )
                    font.set_variation_by_name(weight)
                    used["fallback:Inter"] = sha256(source_art.FONT)
                anchor, offset = {
                    "left": ("lm", 0),
                    "center": ("mm", width / 2),
                    "right": ("rm", width),
                }[node["alignment"]]
                ImageDraw.Draw(surface).text(
                    (offset, height / 2),
                    node["text"],
                    font=font,
                    anchor=anchor,
                    fill=rgba(node["color"]),
                )
            canvas.alpha_composite(surface, (left, top))
        for child in node["children"]:
            paint(child, pos, depth + 1)
        if min(width, height) > 0 and node["border"] > 0 and "stroke" in node:
            border = Image.new("RGBA", size)
            ImageDraw.Draw(border).rounded_rectangle(
                shape,
                radius,
                outline=rgba(node["stroke"]),
                width=max(1, round(scale * node["border"])),
            )
            canvas.alpha_composite(border, (left, top))
        if group:
            alpha = canvas.getchannel("A")
            if node["clip"]:
                mask = Image.new("L", canvas.size)
                if min(width, height) > 0:
                    ImageDraw.Draw(mask).rounded_rectangle(
                        (left, top, left + width - 1, top + height - 1),
                        radius,
                        fill=255,
                    )
                alpha = ImageChops.multiply(alpha, mask)
            canvas.putalpha(alpha.point(lambda v: round(v * min(1, node["alpha"]))))
            before.alpha_composite(canvas)
            canvas.paste(before)

    canvas = Image.new("RGBA", tuple(round(a * scale) for a in tree["frame"][2:]))
    paint(tree, (0, 0), 0)
    return canvas


def probe(repo, spec, driver, out):
    """Call real, reviewed layout functions without painting any UI."""
    source, hashes = sources(repo, spec["sources"])
    fragments = []

    def include(match):
        path = match[1]
        lines = repo.read(path).splitlines()
        start, end = int(match[2]), int(match[3])
        if not path.endswith(".swift") or not 1 <= start <= end <= len(lines):
            raise ValueError(f"Bad Swift range: {match[0]}")
        hashes[path] = repo.blobs[path][0]
        fragments.append(dict(path=path, start=start, end=end))
        return "\n".join(lines[start - 1 : end])

    body = re.sub(
        r"(?m)^ *// @source (.+?\.swift):(\d+)-(\d+)$", include, driver.read_text()
    )
    if not hashes:
        raise ValueError("Select code from the pinned checkout")
    with tempfile.TemporaryDirectory() as tmp:
        result = execute(source + "\n" + body + emit("stResult"), Path(tmp))
    if out.exists():
        raise ValueError("Use a new report")
    save_json(
        out,
        dict(
            revision=repo.revision,
            blobs=hashes,
            fragments=fragments,
            harness=sha256(driver),
            result=result,
            fidelity="Geometry probe only, review inputs and branch",
        ),
    )


def render(repo, spec, out):
    if out.exists():
        raise ValueError("Choose a fresh output directory")
    w, h = spec["viewport"]
    scale = spec.get("scale", 3)
    if (
        not all(type(v) is int and v > 0 for v in (w, h, scale))
        or w * h * scale**2 > 6000000
        or scale > 4
    ):
        raise ValueError("Use integer dimensions up to 6 MP")
    source, hashes = sources(repo, spec["sources"])
    roots = spec.get("roots")
    if roots is None:
        # Only instantiate direct subclasses found in the selected project files.
        roots = re.findall(
            r"(?m)^[ \t]*(?:(?:public|final|internal|open|private|fileprivate)\s+)*class\s+(\w+)\s*:\s*(?:UIViewController|UIView|UILabel|UIImageView)\b",
            source[len(BRIDGE.read_text()) :],
        )
    if (
        not isinstance(roots, list)
        or not roots
        or len(roots) != len(set(roots))
        or not all(re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", name) for name in roots)
    ):
        raise ValueError("Use named view classes")
    lines = ["var stFrames: [String:Any] = [:]"]
    for name in roots:
        kind = re.search(
            r"\bclass\s+"
            + name
            + r"\s*:\s*(UIViewController|UIView|UILabel|UIImageView)\b",
            source,
        )
        if not kind:
            raise ValueError(
                f"{name}: expected a direct supported view or controller subclass"
            )
        init = (
            ""
            if kind[1] == "UIViewController"
            else f"frame: CGRect(x:0,y:0,width:{w},height:{h})"
        )
        lines.append(
            f'stFrames["{name}"] = stRender({name}({init}), width:{w}, height:{h})'
        )
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp).resolve()
        trees = execute(source + "\n" + "\n".join(lines) + emit("stFrames"), folder)
        used = {}
        hashes_png = {}
        for name in roots:
            image = draw(
                trees[name],
                scale,
                repo,
                spec.get("assets", {}),
                spec.get("fonts", {}),
                used,
            )
            image.save(folder / (name + ".png"))
            hashes_png[name] = sha256(folder / (name + ".png"))
        save_json(
            folder / "layout.json",
            dict(
                revision=repo.revision,
                blobs=hashes,
                assets=used,
                frames=trees,
                images=hashes_png,
                scale=scale,
                bridge=sha256(BRIDGE),
                fidelity="Swift source with portable views, UIKit parity unverified",
            ),
        )
        (folder / "main.swift").unlink()
        (folder / "output.json").unlink()
        from runtime_ui import stage_frames

        observed = [dict(name=name, engine="swift-cpu") for name in roots]
        route = dict(app=spec["app"], target="swift-cpu", states=observed)
        stage_frames(
            folder,
            out,
            route,
            spec["repository"],
            repo.revision,
            observed,
            [w, h],
            scale,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("spec", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--execute-reviewed",
        action="store_true",
        required=True,
        help="Runs Swift code. Review first and use an isolated environment.",
    )
    parser.add_argument(
        "--probe", type=Path, help="Reviewed Swift harness defining stResult"
    )
    args = parser.parse_args()
    spec = json.loads(args.spec.read_text())
    repo = Checkout(args.checkout, spec["repository"], spec["revision"])
    if args.probe:
        probe(repo, spec, args.probe, args.out)
    else:
        render(repo, spec, args.out)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Swift CPU: {error}")
