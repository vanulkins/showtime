"""Compare authored screens with local app references before device composition."""
from io import BytesIO
import math
import re
import subprocess

from PIL import Image, ImageChops, ImageStat

from media_io import sha256


def required(obj, key, where):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}: supply {key}")
    return value.strip()


def check_file(folder, name, inputs):
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Provide local file paths for UI evidence")
    path = (folder / name).resolve()
    if not path.is_file():
        raise ValueError(f"Missing UI evidence: {name}")
    if name not in inputs:
        inputs[name] = sha256(path)
    return path


def read_frame(plan, folder, scene, frame):
    if scene is not None:
        return scene.draw(scene.state(frame)).convert("RGB")
    # Sample the original video by presentation time, before the phone and rings.
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-filter_threads", "1",
           "-ss", f"{frame / 60:.9f}", "-i", str(folder / plan["video"]), "-frames:v", "1",
           "-threads", "1", "-f", "image2pipe", "-vcodec", "png", "pipe:1"]
    return Image.open(BytesIO(subprocess.check_output(cmd))).convert("RGB")


def regions(reference, actual, viewport, boxes, name):
    """Measure stable UI in point coordinates. Ignore authored areas outside the boxes."""
    if not isinstance(boxes, list) or not boxes:
        raise ValueError(f"{name}: mark unchanged UI in preserve")
    w, h = viewport
    for image in (reference, actual):
        if abs(image.width / image.height / (w / h) - 1) > .015:
            raise ValueError(f"{name}: use an aligned full-screen reference")
    # Compare at the lower resolution, never enlarge a reference for validation.
    size = min(reference.size, actual.size, key=lambda s: s[0])
    a, b = [im.resize(size, Image.Resampling.LANCZOS) for im in (reference, actual)]
    results = []
    for box in boxes:
        if (not isinstance(box, list) or len(box) != 4 or
                not all(type(v) in (float, int) and math.isfinite(v) for v in box)):
            raise ValueError(f"{name}: preserve needs [x,y,width,height] in viewport points")
        x, y, width, height = box
        if min(x, y) < 0 or min(width, height) <= 0 or x+width > w or y+height > h:
            raise ValueError(f"{name}: preserve region outside the screen")
        rect = tuple(round(v*s/d) for v, s, d in
                     zip((x, y, x+width, y+height), size*2, (w, h)*2))
        left, top, right, bottom = rect
        sample = a.crop(rect)
        if min(right-left, bottom-top) < 8 or max(ImageStat.Stat(sample).stddev) < 5:
            raise ValueError(f"{name}: preserve meaningful controls or content, not a blank patch")
        diff = ImageChops.difference(sample, b.crop(rect))
        # Catch both widespread recoloring and locally replaced text/icons.
        mean = max(ImageStat.Stat(diff).mean)
        changed = max(sum(band.histogram()[33:]) for band in diff.split()) / (sample.width * sample.height)
        if mean > 8 or changed > .05:
            raise ValueError(f"{name}: original UI changed in {box} (mean {mean:.2f}, "
                             f"{changed:.1%} changed). Check alignment, assets and layout.")
        results.append(dict(box=box, mean=round(mean, 3), changed=round(changed, 5)))
    return results


def check_ui(plan, folder, scene):
    """Enforce an explicit source choice on production plans, including prerendered screens."""
    ui = plan.get("ui")
    if not isinstance(ui, dict):
        raise ValueError("Missing ui. For an existing app collect per-screen references first. "
                         "See docs/app-ui.md before check or render.")
    mode = required(ui, "mode", "ui")
    report = dict(mode=mode, inputs={}, screens=[], visual_review="required")
    if mode in ("original", "redesign", "capture"):
        if mode == "capture" and scene is not None:
            raise ValueError("capture requires unmodified input video")
        required(ui, "origin" if mode == "capture" else "brief", "ui")
        if mode == "original" and any(k in ui for k in ("repository", "screens", "app")):
            raise ValueError("A repository-backed app needs existing UI evidence")
        return report
    if mode != "existing":
        raise ValueError("Use existing for a feature in a real app. See docs/app-ui.md")
    report["app"] = required(ui, "app", "ui")
    if "repository" in ui:
        report["repository"] = required(ui, "repository", "ui")
        revision = required(ui, "revision", "ui")
        if not re.fullmatch(r"[a-fA-F0-9]{7,64}", revision):
            raise ValueError("Pin the inspected repository revision to a commit")
        report["revision"] = revision

    elif "revision" in ui:
        raise ValueError("Supply the inspected repository with its revision")

    screens = ui.get("screens")
    if not isinstance(screens, list) or not screens:
        raise ValueError("List every existing screen and result state in ui.screens")
    checks = set()
    last = -1
    for item in screens:
        name = required(item, "name", "ui.screens")
        frame = item.get("frame")
        if type(frame) is not int or not last < frame < plan["frames"] or name in checks:
            raise ValueError(f"{name}: use unique names and ordered sample frames inside the plan")
        checks.add(name)
        last = frame
        required(item, "changes", name)
        origin = required(item, "origin", name)
        if origin not in ("screenshot", "recording", "design", "reconstruction"):
            raise ValueError(f"{name}: a concept mockup is not an existing screen reference")
        required(item, "provenance", name)
        if origin == "reconstruction" and "repository" not in ui:
            raise ValueError(f"{name}: a reconstruction needs the app repository and revision")
        if "sources" in item and "repository" not in ui:
            raise ValueError(f"{name}: include the repository and revision for code references")
        if "repository" in ui:
            sources = item.get("sources")
            if not isinstance(sources, list) or not sources:
                raise ValueError(f"{name}: inspect the implementing source, not just the repository link")
            for src in sources:
                path = check_file(folder, required(src, "file", name), report["inputs"])
                symbol = required(src, "symbol", name)
                if symbol not in path.read_text(encoding="utf-8"):
                    raise ValueError(f"{name}: cannot find {symbol} in {path.name}")
            if origin == "reconstruction":
                required(item, "measurements", name)
                assets = item.get("assets")
                if not isinstance(assets, list) or not assets:
                    raise ValueError(f"{name}: include the real UI artwork or theme resources")
                for asset in assets:
                    check_file(folder, asset, report["inputs"])
        path = check_file(folder, required(item, "reference", name), report["inputs"])
        with Image.open(path) as image:
            reference = image.convert("RGB")
        actual = read_frame(plan, folder, scene, frame)
        measured = regions(reference, actual, plan["viewport"], item.get("preserve"), name)
        report["screens"].append(dict(name=name, frame=frame, origin=origin, regions=measured))
    for event in plan["events"]:
        if event.get("screen") not in checks:
            raise ValueError(f"{event['id']}: identify the source screen in event.screen")
    return report
