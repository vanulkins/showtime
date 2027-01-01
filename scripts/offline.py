#!/usr/bin/env python3
"""Check or render a portable Showtime plan. No display, simulator or network."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import compose_pilot as stage
from gesture_timing import gesture_frame_map
from camera_track import CameraTrack
from layers import Scene, finite
from ui_fidelity import check_ui
from media_io import save_json, sha256

ROOT = Path(__file__).resolve().parents[1]


def pick(path, catalog, name):
    choices = json.loads(path.read_text())[catalog]
    for item in choices:
        if item["id"] == name:
            return item.copy()
    raise ValueError(f"{name} must be one of {[e['id'] for e in choices]}")


def profile(plan):
    config = stage.load_config(stage.DEFAULT_CONFIG)
    art = ROOT / "assets/showtime"
    phone = pick(art/"phones.json", "phones", plan["device"])
    phone["source"] = str(art/phone["source"])
    if sha256(phone["source"]) != phone["sha256"]:
        raise ValueError("Phone checksum mismatch")
    config["device"].update(phone)
    config["background"].update(pick(art/"gradients.json", "gradients", plan["palette"]))
    if plan["layout"] not in stage.PRODUCT_LAYOUTS:
        raise ValueError(f"Choose one of {stage.PRODUCT_LAYOUTS}")
    config["layout_scale"] = plan.get("layout_scale", 1)
    return stage.use_layout(config, plan["layout"])


def validate(plan, folder):
    if plan["version"] != 1 or ("layers" in plan) == ("video" in plan):
        raise ValueError("A v1 plan needs either layers or video")
    viewport = plan["viewport"]
    if len(viewport) != 2 or not all(type(v) is int and v > 0 for v in viewport):
        raise ValueError("Use viewport [width, height] in integer points")
    n = plan["frames"]
    if type(n) is not int or n < 1:
        raise ValueError("frames must be a positive integer")
    config = profile(plan)
    screen = stage.geometry(config)["screen"]
    if abs((viewport[0]/viewport[1])/(screen[2]/screen[3])-1) > 0.015:
        raise ValueError("Viewport aspect ratio does not match phone")
    camera = None
    if "camera" in plan:
        if "layers" not in plan:
            raise ValueError("Camera track needs layered screens")
        camera = CameraTrack(plan["camera"], n, viewport, stage.geometry(config),
                             plan.get("scale", 3))
    if "video" in plan:
        source = folder / plan["video"]
        if not source.is_file():
            raise ValueError(f"Missing video: {source}")
        metadata = stage.probe(source)
        video = next(s for s in metadata["streams"] if s["codec_type"] == "video")
        w, h = video["width"], video["height"]
        if (any(d.get("rotation") for d in video.get("side_data_list", []))
                or abs((w/h)/(viewport[0]/viewport[1])-1) > .01):
            raise ValueError("Use an upright, full-window video matching the viewport")
        duration = float(video.get("duration") or metadata["format"]["duration"])
        if n > duration * 60 + .5:
            raise ValueError("Requested timeline exceeds footage")
        if video.get("color_transfer") in ("smpte2084", "arib-std-b67"):
            raise ValueError("Supply a color-managed SDR export of HDR footage")
        scene = None
    else:
        scene = Scene(plan, folder)
        w, h = scene.size
    events, ids = [], set()
    if not isinstance(plan["events"], list):
        raise ValueError("events must be a list")
    for event in plan["events"]:
        kind = event.get("type", "tap")
        name, frame = event["id"], event["frame"]
        if (kind not in ("tap", "long_press") or type(frame) is not int
                or not isinstance(name, str) or not name or name in ids
                or not all(finite(event[k]) for k in ("x", "y"))):
            raise ValueError(f"Invalid event {name}")
        ids.add(name)
        tap = dict(id=name, type=kind, time=frame/60, x=event["x"], y=event["y"])
        if "tint_rgb" in event:
            tap["tint_rgb"] = event["tint_rgb"]
            stage.tap_tint(config["tap"], tap)
        if kind == "long_press":
            if type(event["hold_frames"]) is not int:
                raise ValueError("Use integer hold_frames")
            tap.update(hold_seconds=event["hold_frames"]/60, hold_timing="observed" if not scene else "planned")
        indices, _ = gesture_frame_map(tap, 41, 25)
        if frame < 25 or frame-25+len(indices) > n:
            raise ValueError(f"Timeline cuts off the ring for {name}")
        events.append(tap)
    if camera is not None:
        camera.validate_targets(plan["events"])
    else:
        scale = max(screen[2]/w, screen[3]/h)
        scaled = (math.ceil(w*scale), math.ceil(h*scale))
        offset = tuple((scaled[i]-screen[i+2])//2 for i in range(2))
        stage.validate_visible_targets(events, viewport, scaled, offset, screen, (1920, 1920))
    return scene, config, {"events": events, "coordinate_space": dict(zip(("width","height"), viewport))}


def encode(scene, target):
    """Stream native-size RGB exactly once. Avoid a PNG spool and lossy intermediate."""
    w, h = scene.size
    command = ["ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-thread_queue_size", "1", "-s", f"{w}x{h}", "-framerate", "60", "-i", "pipe:0", "-an", "-c:v",
               "libx264rgb", "-preset", "ultrafast", "-crf", "0", "-threads", "1",
               "-movflags", "+faststart", str(target)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for frame in scene.stream():
            encoder.stdin.write(frame)
        encoder.stdin.close()
        if encoder.wait() != 0:
            raise RuntimeError("Lossless RGB encoding failed. Check FFmpeg libx264rgb and disk space")


def render(path, out):
    plan_hash = sha256(path)
    plan = json.loads(path.read_text(encoding="utf-8"))
    scene, config, journal = validate(plan, path.parent)
    inputs = scene.assets if scene else {plan["video"]: sha256(path.parent/plan["video"])}
    fidelity = check_ui(plan, path.parent, scene)
    if out.exists():
        raise ValueError(f"Use a new take directory. Already exists: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    if "camera" in plan:
        from camera_stage import render as render_camera
        track = CameraTrack(plan["camera"], plan["frames"], plan["viewport"],
                            stage.geometry(config), plan.get("scale", 3))
        render_camera(path, path.parent, out, config, scene, track, journal["events"])
        if sha256(path) != plan_hash or any(sha256(path.parent/k) != v
                for group in (inputs, fidelity["inputs"]) for k, v in group.items()):
            raise ValueError("Source changed during rendering")
        return
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        tmp = Path(tmp)
        save_json(tmp/"profile.json", config)
        save_json(tmp/"events.json", journal)
        save_json(tmp/"plan.json", plan)
        save_json(tmp/"ui-check.json", fidelity)
        source = tmp/"screen.mp4" if scene else path.parent/plan["video"]
        if scene:
            encode(scene, source)
        if sha256(path) != plan_hash or any(sha256(path.parent/k) != v
                for group in (inputs, fidelity["inputs"]) for k, v in group.items()):
            raise ValueError("Source changed during rendering")
        save_json(tmp/"source.json", dict(mode="layers" if scene else "video",
                  plan=str(path), plan_sha256=plan_hash, inputs=inputs,
                  visual_review="unverified", screen_sha256=sha256(source)))
        # Retain this complete take for reuse even if the stage fails.
        tmp.rename(out)
    if scene:
        source = out/"screen.mp4"
    # Release the image cache and allocator before starting the final stage.
    command = [sys.executable, str(ROOT/"scripts/compose_pilot.py"),
                    "--config", str(out/"profile.json"), "--work-dir", str(out/"stage"),
                    "render", "--server", "--capture", str(source), "--duration",
                    str(plan["frames"]/60), "--events", str(out/"events.json"),
                    "--output", str(out/"showtime.mp4"), "--crf", "15"]
    if os.name == "posix":
        os.execv(sys.executable, command)
    else:
        subprocess.run(command, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("check", "frame", "render"):
        cmd = sub.add_parser(action)
        cmd.add_argument("plan", type=Path)
        if action == "frame":
            cmd.add_argument("index", type=int)
            cmd.add_argument("png", type=Path)
        if action == "render":
            cmd.add_argument("directory", type=Path)
    args = parser.parse_args()
    path = args.plan.resolve()
    if args.action == "render":
        for tool in ("ffmpeg", "ffprobe"):
            if not shutil.which(tool):
                parser.error(f"Install {tool} first")
        render(path, args.directory.resolve())
        return
    plan = json.loads(path.read_text(encoding="utf-8"))
    scene, config, journal = validate(plan, path.parent)
    fidelity = check_ui(plan, path.parent, scene)
    if args.action == "frame":
        if scene is None:
            parser.error("Use ffmpeg to inspect original video timestamps")
        with args.png.open("xb") as f:
            scene.draw(scene.state(args.index)).save(f, "PNG")
    else:
        print(json.dumps(dict(ui=fidelity, mode="layers" if scene else "video", frames=plan["frames"],
                              geometry=stage.geometry(config), **journal), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"showtime offline: {error}")