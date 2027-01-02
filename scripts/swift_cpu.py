"""Execute reviewed Swift sources with Foundation and a portable subset of view APIs."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import source_art
import swift_bundle
from media_io import save_json, sha256
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from repo_ui import Checkout

BRIDGE = Path(__file__).with_name("PortableViews.swift")


NODES = BRIDGE.with_name("PortableNodes.swift")
SUPPORT = {
    "AudioToolbox": BRIDGE.parent / "objc/AudioToolbox.swift",
    "CoreHaptics": BRIDGE.parent / "objc/CoreHaptics.swift",
    "CoreMedia": BRIDGE.parent / "objc/CoreMedia.swift",
    "CoreGraphics": BRIDGE.parent / "objc/Geometry.swift",
    "ObjectiveC": BRIDGE.parent / "objc/ObjectiveC.swift",
}


def base_source():
    return "\n".join(f.read_text() for f in [*SUPPORT.values(), BRIDGE, NODES])


def sources(repo, paths, modules=False):
    chunks = [] if modules else [base_source()]
    hashes = {}
    for path in paths:
        if not path.endswith(".swift") or path in hashes:
            raise ValueError(f"Expected a distinct Swift file: {path}")
        content = repo.read(path)
        hashes[path] = repo.blobs[path][0]
        if modules:
            continue
        # Never erase unresolved framework imports.
        chunks.append(
            re.sub(
                r"(?m)^[ \t]*import (UIKit|CoreGraphics|AsyncDisplayKit)[ \t]*$",
                "",
                content,
            )
        )
    return "\n".join(chunks), hashes


def lower_controls(program):
    """Translate reviewed control and display-link selectors to Swift closures."""
    if sys.platform == "linux":
        program = re.sub(
            r"(?m)^([ \t]*)import UIKit\.UIGestureRecognizerSubclass[ \t]*$",
            r"\1import UIKit",
            program,
        )
        program = re.sub(
            r"(?m)^([ \t]*)import Darwin[ \t]*$", r"\1import Glibc", program
        )
        program = re.sub(r"(?m)^([ \t]*)@objc\s+(?=override\b)", r"\1", program)
        program = re.sub(
            r"\.enumerateSubstrings\(in:\s*(\w+),\s*options:\s*\.byWords\)",
            r".stEnumerateWords(in: \1)",
            program,
        )
        for cf, native in {
            "CFAttributedString": "NSAttributedString",
            "CFArray": "NSArray",
            "CFDictionary": "NSDictionary",
            "CFData": "Data",
            "CFString": "String",
        }.items():
            program = re.sub(r"\bas\s+" + cf + r"\b", "as " + native, program)
        program = re.sub(r"\[CFString\s*:", "[String:", program)
    program = re.sub(
        r"\bCADisplayLink\(target:\s*self,\s*selector:\s*#selector\(self\.(\w+)\)\)",
        r"CADisplayLink(handler: self.\1)",
        program,
    )
    program = re.sub(
        r"(?m)^(\s*)@objc[ \t]+((?:private |public |fileprivate |internal )?(?:dynamic )?func \w+\((?:(?:_ )?\w+:\s*CADisplayLink)?\)\s*\{)",
        r"\1\2",
        program,
    )
    return re.sub(
        r"(?m)^([ \t]*[\w.]+)\.addTarget\(self,\s*action:\s*#selector\(self\.(\w+)\),\s*for:\s*(\.\w+)\)[ \t]*$",
        r"\1.addAction(UIAction { [weak self] _ in self?.\2() }, for: \3)",
        program,
    )


def compile_modules(swift, folder, env, inputs, lower, graphics=False, static_libraries=()):
    """Build compatibility libraries and link unmerged project files on Linux."""
    if sys.platform != "linux":
        raise ValueError("The module linker requires Linux")
    header = BRIDGE.parent / "objc/Accelerate/Accelerate.h"
    (folder / "Accelerate.h").write_bytes(header.read_bytes())
    with (folder / "module.modulemap").open("a") as modules:
        modules.write('module Accelerate { header "Accelerate.h" export * }\n')
    flags = [swift, "--driver-mode=swiftc", "-j", "1", "-I", ".", "-L", "."]
    framework_files = {name: [path] for name, path in SUPPORT.items()}
    if graphics:
        import graphics_cpu

        flags.extend(graphics_cpu.build(folder, env))
        for name in graphics_cpu.SONAMES:
            flags.extend(["-Xlinker", "-l:" + name])
        env["ST_IMAGE_IO"] = str(BRIDGE.with_name("swift_images.py").resolve())
        framework_files["CoreGraphics"].append(graphics_cpu.ROOT / "Canvas.swift")
        for name in ("CoreText", "UniformTypeIdentifiers", "ImageIO", "CoreImage"):
            framework_files[name] = [graphics_cpu.ROOT / (name + ".swift")]
    framework_files["UIKit"] = [BRIDGE, BRIDGE.parent / "swift/Actions.swift"]
    if graphics:
        framework_files["UIKit"].extend(
            graphics_cpu.ROOT / (part + ".swift")
            for part in (
                "GraphicsUI",
                "AutoLayout",
                "Transforms",
                "Motion",
                "Layers",
                "Properties",
                "Touch",
                "Controllers",
                "Scrolling",
                "Environment",
                "Values",
                "Interactions",
                "ViewAnimations",
                "TextLayout",
                "Foreign",
                "Material",
            )
        )
        framework_files["SwiftUI"] = [graphics_cpu.ROOT / "SwiftUI.swift"]
        framework_files["QuartzCore"] = [graphics_cpu.ROOT / "QuartzCore.swift"]
        if (folder / "Objects.swift").exists():
            flags.extend(["-D", "ST_OBJC"])
        framework_files["AVFoundation"] = [graphics_cpu.ROOT / "AVFoundation.swift"]
    framework_files["AsyncDisplayKit"] = [NODES]
    if graphics:
        framework_files["AsyncDisplayKit"].append(
            BRIDGE.parent / "swift/Controls.swift"
        )
    if inputs.keys() & framework_files.keys():
        raise ValueError("Project libraries cannot replace compatibility frameworks")
    gcc = Path.home() / ".local/opt/showtime-swift/gcc/usr"
    if gcc.is_dir():
        flags.extend(["-Xclang-linker", "--gcc-toolchain=" + str(gcc)])

    from swift_build import Compiler

    compiler = Compiler(flags, folder, env)
    libs = ["-lSTNative"] if (folder / "libSTNative.so").exists() else []
    if graphics:
        libs.append("-lSTGraphics")
    custom_image_node = any(
        re.search(
            r"(?m)^[ \t]*(?:(?:public|final|internal|open|private|fileprivate)\s+)*"
            r"class\s+ASImageNode\b",
            body,
        )
        for sources in inputs.values()
        for body in sources
    )
    for module, paths in framework_files.items():
        files = [str(path.resolve()) for path in paths]
        if module == "UIKit" and (folder / "Objects.swift").exists():
            files.append("Objects.swift")
        extra_flags = ["-D", "ST_SEPARATE_MODULES"]
        if module == "AsyncDisplayKit" and custom_image_node:
            extra_flags.extend(["-D", "ST_NO_ASIMAGENODE"])
        compiler.library(module, files, libs, extra_flags)
        libs.append("-l" + module)
    for module, files in inputs.items():
        paths = []
        for index, content in enumerate(files):
            path = folder / f"{module}_{index}.swift"
            body = lower_controls(content) if lower else content
            path.write_text(
                "@testable import UIKit\n@testable import AsyncDisplayKit\n" + body
            )
            paths.append(path.name)
        if module == "AppHost":
            command = ["-module-name", module, *paths, "main.swift", *libs,
                       *[library["path"] for library in static_libraries],
                       "-o", "run-host"]
            try:
                compiler.run(command)
            except ValueError as error:
                import swift_sources
                if not swift_sources.retry_host(swift, folder, env, [*paths, "main.swift"], str(error)):
                    raise
                compiler.run(command)
        else:
            compiler.library(module, paths, libs)
            libs.append("-l" + module)
    save_json(folder / "swift-build.json", compiler.results)
    env["LD_LIBRARY_PATH"] = str(folder) + (
        ":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else ""
    )
    return [str(folder / "run-host")]


def execute(
    program,
    folder,
    scale=3,
    fonts=None,
    module_inputs=None,
    lower=False,
    native=None,
    viewport=None,
    graphics=False,
    appearance="light",
    static_libraries=(),
):
    if not (folder / "metrics.json").exists():
        save_json(
            folder / "metrics.json",
            [scale, str(source_art.FONT.resolve()), fonts or {}],
        )
    env = dict(
        os.environ,
        ST_APPEARANCE=appearance,
        ST_PYTHON=sys.executable,
        ST_METRICS=str(BRIDGE.with_name("swift_metrics.py").resolve()),
    )
    if native:
        import objc_cpu

        repo, spec, hashes = native
        env.update(
            ST_WIDTH=str(spec["viewport"][0]),
            ST_HEIGHT=str(spec["viewport"][1]),
            ST_SCALE=str(scale),
        )
        extra = objc_cpu.build(
            repo,
            spec["objectiveC"],
            folder,
            hashes,
            env,
            consumers=[
                program,
                *[s for items in module_inputs.values() for s in items],
            ],
            static_libraries=static_libraries,
        )
        if extra.keys() & module_inputs.keys():
            raise ValueError("Choose distinct Swift and Objective-C module names")
        module_inputs = {**extra, **module_inputs}
    if viewport:
        env.update(
            ST_WIDTH=str(viewport[0]), ST_HEIGHT=str(viewport[1]), ST_SCALE=str(scale)
        )
    script = folder / "main.swift"
    if module_inputs is not None:
        program = "@testable import UIKit\n@testable import AsyncDisplayKit\n" + program
    script.write_text(program)
    # This is real program execution. The caller must review source and use isolation.
    swift = shutil.which("swift") or str(
        Path.home() / ".local/opt/showtime-swift/bin/swift"
    )
    if module_inputs is not None and lower:
        import swift_sources

        module_inputs, program, edits = swift_sources.prepare(
            swift, folder, env, module_inputs, program
        )
        save_json(folder / "swift-edits.json", edits)
        script.write_text(program)
        lower = False
    command = (
        [swift, str(script)]
        if module_inputs is None
        else compile_modules(
            swift, folder, env, module_inputs, lower, graphics, static_libraries
        )
    )
    command = swift_bundle.mount(folder, command)
    result = subprocess.run(
        command,
        cwd=folder,
        env=env,
        capture_output=True,
        timeout=150,
        check=False,
        text=True,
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
    def paint(node, parent, depth, canvas, backdrops=(), resolved=frozenset()):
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
        group = (
            node["alpha"] < 1
            or node["clip"]
            or any(k in node for k in ("transform", "mask", "shadow", "projection"))
        )
        before = None
        if group:
            before = canvas.copy()
            canvas.paste((0, 0, 0, 0), (0, 0, *canvas.size))
        if before is not None:
            backdrops += (before,)
        if min(width, height) > 0:
            size = width, height
            shape = (0, 0, width - 1, height - 1)
            radius = round(scale * node["radius"])
            surface = Image.new("RGBA", size)
            if ("glass" in node or "glassSpacing" in node) and id(node) not in resolved:
                import swift_material

                cluster = swift_material.cluster(node, scale, size)
                if cluster:
                    effect, shapes, ids = cluster
                    resolved = resolved | ids
                    surface = swift_material.glass(
                        (*backdrops, canvas),
                        (left, top, width, height),
                        scale,
                        effect,
                        shapes,
                        node["glassSpacing"] * scale,
                    )
                elif "glass" in node:
                    shapes = [
                        ((0, 0, width, height), swift_material.radii(node, scale))
                    ]
                    surface = swift_material.glass(
                        (*backdrops, canvas),
                        (left, top, width, height),
                        scale,
                        node["glass"],
                        shapes,
                    )
            if "material" in node:
                from PIL import ImageEnhance

                blur, saturation, grey, strength = node["material"]
                pad = round(scale * blur * 2)
                box = (left - pad, top - pad, left + width + pad, top + height + pad)
                merged = Image.new("RGBA", (width + 2 * pad, height + 2 * pad))
                for backing in (*backdrops, canvas):
                    merged.alpha_composite(backing.crop(box))
                # Premultiplication prevents black fringes at transparent edges.
                layer = (
                    merged.convert("RGBa")
                    .filter(ImageFilter.GaussianBlur(blur * scale))
                    .convert("RGBA")
                )
                surface = layer.crop((pad, pad, pad + width, pad + height))
                surface = ImageEnhance.Color(surface).enhance(saturation)
                surface.alpha_composite(
                    Image.new("RGBA", size, rgba([grey, grey, grey, strength]))
                )
                if radius:
                    corners = Image.new("L", size)
                    ImageDraw.Draw(corners).rounded_rectangle(shape, radius, fill=255)
                    surface.putalpha(
                        ImageChops.multiply(surface.getchannel("A"), corners)
                    )
                del merged, layer
            if "fill" in node:
                ImageDraw.Draw(surface).rounded_rectangle(
                    shape, radius, fill=rgba(node["fill"])
                )
            if "raster" in node:
                import graphics_cpu

                surface.alpha_composite(graphics_cpu.unpack_raster(node, size))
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
                    elif node["mode"] == "center":
                        natural = node.get("imageSize")
                        if natural:
                            target = (
                                max(1, round(natural[0] * scale)),
                                max(1, round(natural[1] * scale)),
                            )
                            if target != im.size:
                                im = im.resize(target, Image.Resampling.LANCZOS)
                        centered = Image.new("RGBA", size, (0, 0, 0, 0))
                        dx = (width - im.width) // 2
                        dy = (height - im.height) // 2
                        sx0, sy0 = max(0, -dx), max(0, -dy)
                        sx1 = min(im.width, width - dx)
                        sy1 = min(im.height, height - dy)
                        if sx1 > sx0 and sy1 > sy0:
                            centered.alpha_composite(
                                im.crop((sx0, sy0, sx1, sy1)),
                                (max(0, dx), max(0, dy)),
                            )
                        im = centered
                    else:
                        im = im.resize(size, Image.Resampling.LANCZOS)
                elif suffix == ".pdf" and node["mode"] in (
                    "scaleToFill",
                    "scaleAspectFill",
                ):
                    im = source_art.decode(data, suffix, size, pdf_mode=node["mode"])
                elif node["mode"] == "scaleAspectFit":
                    im = source_art.decode(data, suffix, size)
                else:
                    raise ValueError("Vector images require scaleAspectFit")
                if "tint" in node:
                    color = rgba(node["tint"])
                    tinted = Image.new("RGBA", im.size, color)
                    tinted.putalpha(
                        ImageChops.multiply(im.getchannel("A"), tinted.getchannel("A"))
                    )
                    im = tinted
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
                x, y, w, h = 0, 0, width, height
                if "textRect" in node:
                    x, y, w, h = (round(scale * v) for v in node["textRect"])
                anchor, offset = {
                    "left": ("lm", 0),
                    "natural": ("lm", 0),
                    "center": ("mm", w / 2),
                    "right": ("rm", w),
                }[node["alignment"]]
                if w * h > 12000000 or max(w, h) > 16384:
                    raise ValueError("Oversized text rectangle")
                if w > 0 and h > 0:
                    layer = Image.new("RGBA", (w, h))
                    draw_text = ImageDraw.Draw(layer)
                    value = node["text"]
                    if "selection" in node:
                        # UIKit's NSRange counts UTF-16 code units, not Python characters.
                        loc, length = node["selection"]
                        raw = value.encode("utf-16-le")
                        origin = offset - (font.getlength(value) * offset / w)
                        color = rgba(node.get("cursorColor", [0, 0.478, 1, 1]))
                        start = origin + font.getlength(
                            raw[: 2 * loc].decode("utf-16-le")
                        )
                        line = min(h, round(node["fontSize"] * scale * 1.2))
                        top_edge = (h - line) // 2
                        if length:
                            end = origin + font.getlength(
                                raw[: 2 * (loc + length)].decode("utf-16-le")
                            )
                            color = (*color[:3], 48)
                        else:
                            thickness = max(1, round(2 * scale))
                            start = min(start, w - thickness)
                            end = start + thickness
                        draw_text.rectangle(
                            (start, top_edge, max(start, end - 1), top_edge + line - 1),
                            fill=color,
                        )
                    draw_text.text(
                        (offset, h / 2),
                        value,
                        font=font,
                        anchor=anchor,
                        fill=rgba(node["color"]),
                    )
                    surface.alpha_composite(layer, (x, y))
            if "corners" in node and "glass" not in node and not node["clip"]:
                import swift_material

                rounded = swift_material.mask(size, swift_material.radii(node, scale))
                surface.putalpha(ImageChops.multiply(surface.getchannel("A"), rounded))
            canvas.alpha_composite(surface, (left, top))
        ox, oy = node.get("origin", (0, 0))
        for child in node["children"]:
            paint(
                child,
                (pos[0] - ox, pos[1] - oy),
                depth + 1,
                canvas,
                backdrops,
                resolved,
            )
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
                if min(width, height) > 0 and "corners" in node:
                    import swift_material

                    mask.paste(
                        swift_material.mask(size, swift_material.radii(node, scale)),
                        (left, top),
                    )
                elif min(width, height) > 0:
                    ImageDraw.Draw(mask).rounded_rectangle(
                        (left, top, left + width - 1, top + height - 1),
                        radius,
                        fill=255,
                    )
                alpha = ImageChops.multiply(alpha, mask)
            if "mask" in node:
                image_mask = Image.new("RGBA", canvas.size)
                paint(node["mask"], (pos[0] - ox, pos[1] - oy), depth + 1, image_mask)
                alpha = ImageChops.multiply(alpha, image_mask.getchannel("A"))
            if "shadow" in node and not node["clip"]:
                dx, dy, blur, opacity, *color = node["shadow"]
                shadow = Image.new("RGBA", canvas.size, rgba(color))
                source = alpha.filter(
                    ImageFilter.GaussianBlur(radius=max(0, blur * scale))
                )
                shadow.putalpha(
                    source.point(lambda v: round(v * min(1, opacity * color[3])))
                )
                canvas.putalpha(alpha)
                combined = Image.new("RGBA", canvas.size)
                combined.alpha_composite(shadow, (round(dx * scale), round(dy * scale)))
                combined.alpha_composite(canvas)
                canvas.paste(combined)
                alpha = canvas.getchannel("A")
            canvas.putalpha(alpha.point(lambda v: round(v * min(1, node["alpha"]))))
            if "projection" in node:
                import graphics_cpu

                anchor_x, anchor_y = node.get("anchor", (0.5, 0.5))
                projection = graphics_cpu.inverse_projection(
                    node["projection"],
                    left + anchor_x * width,
                    top + anchor_y * height,
                    scale,
                )
                if projection is None:
                    canvas.paste(before)
                    return
                canvas.paste(
                    canvas.transform(
                        canvas.size,
                        Image.Transform.PERSPECTIVE,
                        projection,
                        Image.Resampling.BICUBIC,
                    )
                )
            elif "transform" in node:
                a, b, c, d, tx, ty = node["transform"]
                det = a * d - b * c
                if abs(det) < 1e-12:
                    canvas.paste(before)
                    return
                anchor_x, anchor_y = node.get("anchor", (0.5, 0.5))
                x0 = left + width * anchor_x
                y0 = top + height * anchor_y
                px = x0 + scale * tx
                py = y0 + scale * ty
                matrix = (
                    d / det,
                    -c / det,
                    x0 - (d * px - c * py) / det,
                    -b / det,
                    a / det,
                    y0 - (-b * px + a * py) / det,
                )
                canvas.paste(
                    canvas.transform(
                        canvas.size,
                        Image.Transform.AFFINE,
                        matrix,
                        Image.Resampling.BICUBIC,
                    )
                )
            before.alpha_composite(canvas)
            canvas.paste(before)

    canvas = Image.new("RGBA", tuple(round(a * scale) for a in tree["frame"][2:]))
    paint(tree, (0, 0), 0, canvas)
    return canvas


def declarations(content):
    """Use the Swift parser to find top-level types. Ignore nested types."""
    swift = shutil.which("swift") or str(
        Path.home() / ".local/opt/showtime-swift/bin/swift"
    )
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "Types.swift").write_text(content)
        result = subprocess.run(
            [swift, "--driver-mode=swiftc", "-dump-parse", "Types.swift"],
            cwd=folder,
            capture_output=True,
            timeout=90,
            check=False,
            text=True,
        )
    if result.returncode:
        raise ValueError(result.stderr[:1600])
    found = {}
    pattern = r'(?m)^  \((?:class|struct|enum|protocol)_decl [^\n]*?range=\[Types.swift:(\d+):\d+ - line:(\d+):\d+\] "([^"]+)"'
    for start, end, name in re.findall(pattern, result.stdout + result.stderr):
        found.setdefault(name, []).append((int(start), int(end)))
    return found


def harness(repo, spec, driver, modules=False):
    source, hashes = sources(repo, spec["sources"], modules)
    fragments = []
    cache = {}

    def include(match):
        path = match[1]
        content = repo.read(path)
        lines = content.splitlines()
        if match[4]:
            if path not in cache:
                cache[path] = declarations(content)
            candidates = cache[path].get(match[4], [])
            if len(candidates) != 1:
                raise ValueError(f"Expected a single top-level type for {match[0]}")
            start, end = candidates[0]
            if start > 1 and lines[start - 2].strip().startswith("@"):
                raise ValueError(
                    "Include preceding attributes explicitly using a line range"
                )
        else:
            start, end = int(match[2]), int(match[3])
        if not path.endswith(".swift") or not 1 <= start <= end <= len(lines):
            raise ValueError(f"Bad Swift range: {match[0]}")
        hashes[path] = repo.blobs[path][0]
        fragments.append(
            {"path": path, "start": start, "end": end, "declaration": match[4]}
        )
        return "\n".join(lines[start - 1 : end])

    body = re.sub(
        r"(?m)^ *// @source (.+?\.swift):(?:(\d+)-(\d+)|([A-Za-z_]\w*))$",
        include,
        driver.read_text(),
    )
    if not hashes and not (
        modules
        and (
            spec.get("libraries")
            or spec.get("objectiveC")
            or spec.get("staticLibraries")
        )
    ):
        raise ValueError("Select code from the pinned checkout")
    return source + "\n" + body, hashes, fragments


def probe(repo, spec, driver, out):
    program, hashes, fragments = harness(repo, spec, driver)
    with tempfile.TemporaryDirectory() as tmp:
        result = execute(program + emit("stResult"), Path(tmp))
    if out.exists():
        raise ValueError("Use a new report")
    save_json(
        out,
        {
            "revision": repo.revision,
            "blobs": hashes,
            "fragments": fragments,
            "harness": sha256(driver),
            "result": result,
            "fidelity": "Geometry probe only, review inputs and branch",
        },
    )


def render(repo, spec, out, host=None, modules=False):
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
    metadata = {}
    if (
        spec.get("libraries")
        or spec.get("objectiveC")
        or spec.get("graphics")
        or spec.get("staticLibraries")
    ) and not (modules and host):
        raise ValueError("Project libraries require --host and --modules")
    if host:
        source, hashes, fragments = harness(repo, spec, host, modules)
        metadata = {"harness": sha256(host), "fragments": fragments}
        if "entryScreen" in spec:
            entry = spec["entryScreen"]
            metadata["entryScreen"] = entry
            if entry.get("storyboard"):
                path = entry["storyboard"]
                repo.read(path)
                if repo.blobs[path][0] != entry["storyboardBlob"]:
                    raise ValueError("Interface Builder document changed since conversion")
                hashes[path] = repo.blobs[path][0]
        lines = []
    else:
        source, hashes = sources(repo, spec["sources"])
        roots = spec.get("roots")
        if roots is None:
            # Only instantiate direct subclasses found in the selected project files.
            roots = re.findall(
                r"(?m)^[ \t]*(?:(?:public|final|internal|open|private|fileprivate)\s+)*class\s+(\w+)\s*:\s*(?:UIViewController|UIView|UILabel|UIImageView|UIScrollView|ASDisplayNode|ASImageNode|ASScrollNode)\b",
                source[len(base_source()) :],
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
                + r"\s*:\s*(UIViewController|UIView|UILabel|UIImageView|UIScrollView|ASDisplayNode|ASImageNode|ASScrollNode)\b",
                source,
            )
            if not kind:
                raise ValueError(
                    f"{name}: expected a direct supported view or controller subclass"
                )
            init = (
                ""
                if kind[1] == "UIViewController" or kind[1].startswith("AS")
                else f"frame: CGRect(x:0,y:0,width:{w},height:{h})"
            )
            lines.append(
                f'stFrames["{name}"] = stRender({name}({init}), width:{w}, height:{h})'
            )
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp).resolve()
        used = {}
        fonts = {}
        for idx, (weight, path) in enumerate(spec.get("fonts", {}).items()):
            data = source_art.blob(repo, path)
            dest = folder / f"font-{idx}.ttf"
            dest.write_bytes(data)
            fonts[weight] = str(dest)
            used[path] = hashlib.sha256(data).hexdigest()
        program = source + "\n" + "\n".join(lines)
        if host and spec.get("lowerControls", False):
            if not modules:
                program = lower_controls(program)
            metadata["lowerControls"] = True
        if host:
            inputs = None
            if modules:
                libraries = spec.get("libraries", {})
                inputs = {}
                import swift_focus

                slices = spec.get("slices", {})
                if slices:
                    metadata["selection"] = spec.get("selection", {})
                    metadata["slices"] = slices
                for module, files in libraries.items():
                    if not re.fullmatch(r"[A-Za-z_]\w*", module) or module in (
                        "UIKit",
                        "AsyncDisplayKit",
                        "AppHost",
                        "Swift",
                        "Foundation",
                    ):
                        raise ValueError(f"Invalid project module {module}")
                    if not isinstance(files, list) or not files:
                        raise ValueError(f"Expected sources for {module}")
                    _, ids = sources(repo, files, modules=True)
                    hashes.update(ids)
                    inputs[module] = [
                        swift_focus.apply(path, repo.read(path), slices.get(path))
                        for path in files
                    ]
                metadata["libraries"] = libraries
                if spec.get("resources"):
                    swift_bundle.stage(repo, spec["resources"], folder, used)
                    metadata["resources"] = spec["resources"]
                co_located = []
                host_file = spec.get("hostFile")
                if host_file:
                    owners = [
                        name for name, paths in libraries.items() if host_file in paths
                    ]
                    if len(owners) != 1:
                        raise ValueError(
                            "Select exactly one host file already in the build"
                        )
                    module = owners[0]
                    co_located = inputs.pop(module)
                    code = co_located.pop(libraries[module].index(host_file))
                    # Preserve Swift file-private and module-private access without
                    # rewriting declarations to public or replacing dependencies.
                    program = code + "\n" + program
                    metadata["hostFile"] = host_file
                inputs["AppHost"] = co_located + [
                    repo.read(path) for path in spec["sources"]
                ]
            graphics = False
            if modules:
                import graphics_cpu

                graphics = spec.get("graphics", False) or graphics_cpu.required(
                    program, inputs
                )
                if graphics:
                    graphics_cpu.prepare_assets(repo, spec, folder, used, scale)
                    metadata["graphics"] = graphics_cpu.fingerprints()
                    metadata["imageWorker"] = sha256(
                        BRIDGE.with_name("swift_images.py")
                    )
                    used["fallback:Inter"] = sha256(source_art.FONT)
            static_libraries = []
            if spec.get("staticLibraries"):
                import objc_cpu

                static_libraries = objc_cpu.prepare_static_libraries(
                    repo, spec, folder, hashes
                )
            samples = execute(
                program + emit("stSamples"),
                folder,
                scale,
                fonts,
                inputs,
                spec.get("lowerControls", False),
                viewport=(w, h),
                native=(repo, spec, hashes) if spec.get("objectiveC") else None,
                graphics=graphics,
                appearance=spec.get("appearance", "light"),
                static_libraries=static_libraries,
            )
            if spec.get("objectiveC"):
                import objc_cpu

                metadata.update(
                    objectiveC=spec["objectiveC"], nativeBridge=objc_cpu.fingerprints()
                )
                report = folder / "objc-exports.json"
                if report.is_file():
                    metadata["nativeExports"] = json.loads(report.read_text())
            if (folder / "swift-build.json").is_file():
                metadata["build"] = json.loads(
                    (folder / "swift-build.json").read_text()
                )
            metadata["separateModules"] = modules
            if (folder / "observations.json").is_file():
                metadata["observations"] = json.loads(
                    (folder / "observations.json").read_text()
                )
            trees = {}
            for sample in samples:
                name = sample["name"]
                if not re.fullmatch(r"[a-zA-Z0-9_-]+", name) or name in trees:
                    raise ValueError("Provide unique sample names")
                trees[name] = sample["tree"]
            roots = list(trees)
            if not roots:
                raise ValueError("Call stSample in the host")
        else:
            trees = execute(
                program + emit("stFrames"), folder, scale, fonts, viewport=(w, h)
            )
        if modules:
            metadata["swiftSupport"] = {
                p.name: sha256(p) for p in (BRIDGE.parent / "swift").glob("*.swift")
            }
            if (folder / "swift-edits.json").exists():
                metadata["sourceEdits"] = json.loads(
                    (folder / "swift-edits.json").read_text()
                )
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
                nodes=sha256(NODES),
                support={name: sha256(f) for name, f in SUPPORT.items()},
                metrics=sha256(BRIDGE.with_name("swift_metrics.py")),
                **metadata,
                fidelity="Swift source with portable views, UIKit parity unverified",
            ),
        )
        (folder / "main.swift").unlink()
        (folder / "output.json").unlink()
        from runtime_ui import stage_frames

        observed = [{"name": name, "engine": "swift-cpu"} for name in roots]
        route = {"app": spec["app"], "target": "swift-cpu", "states": observed}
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
    parser.add_argument(
        "--host", type=Path, help="Reviewed Swift component host calling stSample"
    )
    parser.add_argument(
        "--modules",
        action="store_true",
        help="Linux: link separate Swift sources and compatibility modules with --host",
    )
    parser.add_argument(
        "--cache", type=Path, help="Private directory for reusable Swift build products"
    )
    parser.add_argument(
        "--mount",
        help="Mount controller:Type, view:Type or node:Type from the entry module",
    )
    parser.add_argument("--events", type=Path, help="JSON gesture timeline for --mount")
    args = parser.parse_args()
    if args.cache:
        os.environ["SHOWTIME_SWIFT_CACHE"] = str(args.cache.expanduser().resolve())
    if args.events and not args.mount:
        parser.error("--events requires --mount")
    if args.mount and (args.host or args.probe):
        parser.error("Choose --mount, --host or --probe")
    if args.modules and not (args.host or args.mount):
        parser.error("--modules requires --host")
    if args.host and args.probe:
        parser.error("Choose either --host or --probe")
    spec = json.loads(args.spec.read_text())
    repo = Checkout(args.checkout, spec["repository"], spec["revision"])
    if args.mount:
        import swift_mount

        events = json.loads(args.events.read_text()) if args.events else None
        program = swift_mount.host(spec, args.mount, events)
        with tempfile.TemporaryDirectory() as tmp:
            host = Path(tmp) / "Mount.swift"
            host.write_text(program)
            render(repo, spec, args.out, host, True)
        (args.out / "ui-sources" / "Mount.swift").write_text(program)
    elif args.probe:
        probe(repo, spec, args.probe, args.out)
    else:
        render(repo, spec, args.out, args.host, args.modules)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        sys.exit(f"Swift CPU: {error}")