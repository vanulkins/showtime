"""Compare authored screens with local app references before device composition."""
from io import BytesIO
import json
import math
import re
import subprocess

from PIL import Image, ImageChops, ImageDraw, ImageStat

import repo_ui
from ui_sources import INDEX, ORIGINS, registered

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


def rectangle(box, viewport, size, name):
    if (not isinstance(box, list) or len(box) != 4 or
            not all(type(v) in (float, int) and math.isfinite(v) for v in box)):
        raise ValueError(f"{name}: expected [x,y,width,height] in viewport points")
    x, y, width, height = box
    if min(x, y) < 0 or min(width, height) <= 0 or x+width > viewport[0] or y+height > viewport[1]:
        raise ValueError(f"{name}: region outside the screen")
    return tuple(round(v*s/d) for v, s, d in
                 zip((x, y, x+width, y+height), size*2, tuple(viewport)*2))


def regions(reference, actual, viewport, boxes, name, edits):
    """Measure stable UI in point coordinates. Inspect the whole frame outside declared edits as well."""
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
        rect = rectangle(box, viewport, size, name+" preserve")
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
    if not isinstance(edits, list):
        raise ValueError(f"{name}: edits must be a list of changed rectangles")
    mask = Image.new("L", size, 255)
    for edit in edits:
        x, y, right, bottom = rectangle(edit, viewport, size, name+" edits")
        if x >= right or y >= bottom:
            raise ValueError(f"{name}: empty edit")
        ImageDraw.Draw(mask).rectangle((x, y, right-1, bottom-1), fill=0)
    coverage = mask.histogram()[255] / (size[0] * size[1])
    if coverage < .4 or max(ImageStat.Stat(a, mask).stddev) < 5:
        raise ValueError(f"{name}: too little original UI remains. Use a closer genuine screen state.")
    diff = ImageChops.difference(a, b)
    # A small changed label may vanish in a full-screen mean. Check local tiles too.
    side = max(24, size[0] // 6)
    for y in range(0, size[1], side):
        for x in range(0, size[0], side):
            tile = (x, y, min(x+side, size[0]), min(y+side, size[1]))
            visible = mask.crop(tile)
            area = visible.histogram()[255]
            if area < 64:
                continue
            changed = max(sum(band.histogram(visible)[33:]) for band in diff.crop(tile).split())
            if changed > .08 * area or max(ImageStat.Stat(diff.crop(tile), visible).mean) > 8:
                raise ValueError(f"{name}: original UI changed outside edits near pixel {x},{y}")
    return results, round(coverage, 4)


def verify_stock_actions(original, actual, name):
    """Existing icons and titles stay in place even if an edit mask covers the menu."""
    diff = ImageChops.difference(original, actual)
    step = max(8, original.width//10)
    for x in range(0, original.width, step):
        for y in range(0, original.height, step):
            box = (x, y, min(original.width, x+step), min(original.height, y+step))
            if max(ImageStat.Stat(diff.crop(box)).mean) > 8:
                raise ValueError(f"{name}: stock Telegram menu changed. Keep existing labels and leading icons")


def runtime_proof(ui, folder, registry, report, scene):
    path = folder / INDEX / "runtime.json"
    if not (path.exists() or "runtime" in registry or "runtime" in ui):
        return False
    if scene is None or not path.is_file() or sha256(path) != registry.get("runtime") or ui.get("runtime") != registry["runtime"]:
        raise ValueError("Missing or changed runtime evidence. Keep the original layered run")
    data = json.loads(path.read_text())
    portable = data["target"] == "swift-cpu"
    if portable:
        layout = folder / INDEX / "layout.json"
        if not layout.is_file() or sha256(layout) != data.get("layout"):
            raise ValueError("Missing or changed Swift layout")
        report["inputs"][f"{INDEX}/layout.json"] = data["layout"]
    hashes = {k:v["sha256"] for k,v in registry["screens"].items()}
    if (data["hashes"] != hashes or data["revision"] != ui.get("revision") or
            data["repository"] != ui.get("repository") or
            [r["name"] for r in data["observed"]] != [s["name"] for s in ui["screens"]] or
            any(e["origin"] != ("portable" if portable else "native") for e in registry["screens"].values()) or ui["screens"][0]["frame"] != 0):
        raise ValueError("The route or app differs from the runtime captures")
    report["inputs"][f"{INDEX}/runtime.json"] = registry["runtime"]
    report["runtime"] = dict(target=data["target"], binding=data["binding"], frames_checked=0)
    return True


def verify_interval(scene, reference, plan, item, stop):
    """Check every distinct layer pose against the captured app, including in-between ticks."""
    if scene.size != reference.size:
        raise ValueError("Use the original captured pixel dimensions")
    mask = Image.new("L", reference.size, 255)
    for box in item.get("edits", []):
        mask.paste(0, rectangle(box, plan["viewport"], reference.size, item["name"]))
    for box in item["preserve"]:
        mask.paste(255, rectangle(box, plan["viewport"], reference.size, item["name"]))
    previous = None
    for frame in range(item["frame"], stop):
        state = tuple(scene.state(frame))
        if state != previous:
            diff = ImageChops.difference(scene.draw(state), reference)
            diff.paste((0,0,0),(0,0,*reference.size),ImageChops.invert(mask))
            if diff.getbbox():
                raise ValueError(f"{item['name']} frame {frame}: pixels changed outside the feature")
            previous = state


def check_ui(plan, folder, scene):
    """Enforce an explicit source choice on production plans, including prerendered screens."""
    ui = plan.get("ui")
    if not isinstance(ui, dict):
        raise ValueError("Missing ui. For an existing app collect per-screen references first. "
                         "See docs/app-ui.md before check or render.")
    mode = required(ui, "mode", "ui")
    if mode != "existing" and (folder / INDEX).exists():
        raise ValueError("Registered app screens require existing mode, including in custom MP4 plans")
    report = dict(mode=mode, inputs={}, screens=[], visual_review="required")
    if ui.get("require_app_frames") and mode != "existing":
        raise ValueError("App frames require existing mode")
    if mode in ("original", "redesign", "capture"):
        if mode == "capture" and scene is not None:
            raise ValueError("capture requires unmodified input video")
        required(ui, "origin" if mode == "capture" else "brief", "ui")
        if "repository" in ui or "revision" in ui or (mode == "original" and any(k in ui for k in ("screens", "app"))):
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
    registry = registered(folder)
    report["inputs"][f"{INDEX}/index.json"] = sha256(folder / INDEX / "index.json")
    for key in ("app", "repository", "revision"):
        if registry.get(key) != ui.get(key):
            raise ValueError(f"UI source index mismatch: {key}")
    runtime = runtime_proof(ui, folder, registry, report, scene)
    portable = any(e["origin"]=="portable" for e in registry["screens"].values())
    if portable and not runtime:
        raise ValueError("Portable views require the Swift layout and run evidence")
    if ui.get("require_app_frames") and (not runtime or portable):
        raise ValueError("No independent local app frames. A source approximation cannot satisfy this request")
    if "repository" in ui:
        report["fidelity"] = ("compared to local renderer output, verify platform and state"
                              if runtime else "no independent app render, exact match unverified")
    if portable:
        report["fidelity"] = "Swift layout with portable rendering, exact UIKit match unverified"
    checks = set()
    last = -1
    for index, item in enumerate(screens):
        name = required(item, "name", "ui.screens")
        frame = item.get("frame")
        if type(frame) is not int or not last < frame < plan["frames"] or name in checks:
            raise ValueError(f"{name}: use unique names and ordered sample frames inside the plan")
        checks.add(name)
        last = frame
        required(item, "changes", name)
        origin = required(item, "origin", name)
        if origin not in ORIGINS:
            raise ValueError(f"{name}: use registered user, official, native or repository sources. "
                             "A reconstruction or concept mockup cannot serve as its own baseline")
        entry = registry["screens"].get(name)
        if not entry or entry["origin"] != origin or item.get("reference") != entry["reference"]:
            raise ValueError(f"{name}: use its independently registered reference")
        if "sources" in item and "repository" not in ui:
            raise ValueError(f"{name}: include the repository and revision for code references")
        if origin == "official" and "repository" in ui:
            raise ValueError(f"{name}: replace promotional stills with the pinned implementation")
        locked = []
        if origin == "repository":
            evidence = repo_ui.verify(folder / INDEX, name, entry, ui.get("revision"))
            report["inputs"][f"{INDEX}/{evidence.name}"] = entry["source_sha256"]
            report.setdefault("reconstructed", []).append(name)
            report["fidelity"] = "source reconstruction only, exact match unverified"
            locked = [part["stockActions"] for part in json.loads(evidence.read_text())["parts"]
                      if part["kind"] == "telegram-gift-menu"]
        if not runtime and "repository" in ui and (origin != "repository" or "sources" in item):
            sources = item.get("sources")
            if not isinstance(sources, list) or not sources:
                raise ValueError(f"{name}: inspect the implementing source, not just the repository link")
            for src in sources:
                path = check_file(folder, required(src, "file", name), report["inputs"])
                symbol = required(src, "symbol", name)
                if symbol not in path.read_text(encoding="utf-8"):
                    raise ValueError(f"{name}: cannot find {symbol} in {path.name}")
        path = check_file(folder, required(item, "reference", name), report["inputs"])
        if report["inputs"][item["reference"]] != entry["sha256"]:
            raise ValueError(f"{name}: registered UI reference changed")
        with Image.open(path) as image:
            reference = image.convert("RGB")
        # A genuine opening still must not authorize an invented screen at the tap.
        samples = {frame}
        samples.update(max(0, e["frame"]-1) for e in plan["events"] if e.get("screen") == name)
        for sample in sorted(samples):
            actual = read_frame(plan, folder, scene, sample)
            measured, coverage = regions(reference, actual, plan["viewport"], item.get("preserve"),
                                         f"{name} frame {sample}", item.get("edits", []))
            for box in locked:
                area = rectangle(box, plan["viewport"], reference.size, name)
                roi = reference.crop(area)
                other = actual.resize(reference.size, Image.Resampling.LANCZOS).crop(area)
                verify_stock_actions(roi, other, name)
            report["screens"].append(dict(name=name, frame=sample, origin=origin, regions=measured,
                                          compared_fraction=coverage))
        if runtime:
            stop = screens[index+1]["frame"] if index+1<len(screens) else plan["frames"]
            verify_interval(scene, reference, plan, item, stop)
            report["runtime"]["frames_checked"] += stop-frame
            if any(not frame <= e["frame"] < stop for e in plan["events"] if e.get("screen")==name):
                raise ValueError(f"{name}: tap outside the captured state")
    missing = set(registry["screens"]) - checks
    if missing:
        raise ValueError(f"Missing registered state(s): {sorted(missing)}")
    for event in plan["events"]:
        if event.get("screen") not in checks:
            raise ValueError(f"{event['id']}: identify the source screen in event.screen")
    return report
