"""Direct camera stage renderer for layered plans.

Screen states are rendered once at the plan's capture scale and sampled straight
into the 1920-square stage per frame. No full-size lossless RGB master is
written. Tap rings keep their planned canvas diameter and follow the
camera-mapped target point. A loop boundary check measures frame N-1 -> frame 0
against frame 0 -> frame 1.
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops

import compose_pilot as stage
import server_stage
from gesture_timing import gesture_frame_map
from media_io import save_json, sha256
from render_quality import audit_delivery, audit_tap_rings


def mesh_background(config):
    """Row-chunked mesh palette background: same formula, no full-size float buffer."""
    bg = config["background"]
    if bg.get("pattern") and bg.get("pattern_opacity", 0) > 0:
        raise ValueError("Camera mesh background expects a palette without a pattern")
    w, h = config["canvas"]["width"], config["canvas"]["height"]
    colors = np.array([[int(c[i:i+2], 16) for i in (1, 3, 5)] for c in bg["palette"]], dtype=np.float32)
    positions = [(0.8, 0.9), (0.35, 0.75), (0.2, 0.1), (0.65, 0.25)]
    result = Image.new("RGB", (w, h))
    for row in range(0, h, 64):
        stop = min(row + 64, h)
        yy, xx = np.mgrid[row:stop, 0:w].astype(np.float32)
        dx, dy = xx / w - 0.5, yy / h - 0.5
        theta = (0.35 * np.sqrt(dx * dx + dy * dy)) ** 2 * 6.4
        px = np.clip(0.5 + dx * np.cos(theta) - dy * np.sin(theta), 0, 1)
        py = np.clip(0.5 + dx * np.sin(theta) + dy * np.cos(theta), 0, 1)
        total = np.zeros((stop - row, w), dtype=np.float32)
        mixed = np.zeros((stop - row, w, 3), dtype=np.float32)
        for color, (x, y) in zip(colors, positions):
            weight = np.maximum(0, 0.92 - np.sqrt((px - x) ** 2 + (py - y) ** 2)) ** 3
            total += weight
            mixed += weight[:, :, None] * color
        mixed /= np.maximum(total[:, :, None], 1e-9)
        result.paste(Image.fromarray(np.uint8(np.clip(mixed, 0, 255))), (0, row))
    return result


def _place(image, box, canvas):
    """Resize the visible part of image placed at integer box onto canvas."""
    dx, dy, dw, dh = box
    cw, ch = canvas
    x0, y0 = max(0, dx), max(0, dy)
    x1, y1 = min(cw, dx + dw), min(ch, dy + dh)
    if x1 <= x0 or y1 <= y0:
        return None, None
    width, height = image.size
    source = (max(0.0, (x0 - dx) / dw * width), max(0.0, (y0 - dy) / dh * height),
              min(float(width), (x1 - dx) / dw * width),
              min(float(height), (y1 - dy) / dh * height))
    part = image.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS, box=source)
    return part, (x0, y0, x1, y1)


class StageRenderer:
    """Compose one 1920 stage frame for a camera pose from high-resolution layers."""

    def __init__(self, config, background, device_image, track, canvas=None, cache=True):
        self.config = config
        self.canvas = tuple(canvas or (config["canvas"]["width"], config["canvas"]["height"]))
        self.background = background.convert("RGB")
        self.device_image = device_image.convert("RGBA")
        self.track = track
        self.base_geometry = stage.geometry(config)
        self.cache = cache
        self._cache_key = None
        self._cache = None
        self._buffer = None

    def pose_key(self, frame):
        return (tuple(self.track.screen_box(frame)), tuple(self.track.device_box(frame)))

    def render(self, screen_image, frame):
        screen_box = tuple(self.track.screen_box(frame))
        device_box = tuple(self.track.device_box(frame))
        key = (screen_box, device_box)
        if self.cache and key == self._cache_key and self._cache is not None:
            return self._cache
        if self.cache:
            canvas = self.background.copy()
        else:
            if self._buffer is None:
                self._buffer = self.background.copy()
            else:
                self._buffer.paste(self.background, (0, 0))
            canvas = self._buffer
        device_part, device_area = _place(self.device_image, device_box, self.canvas)
        if device_part is not None:
            canvas.paste(device_part, (device_area[0], device_area[1]), device_part)
        if screen_image.mode != "RGB":
            screen_image = screen_image.convert("RGB")
        screen_part, screen_area = _place(screen_image, screen_box, self.canvas)
        if screen_part is not None:
            zoom = screen_box[2] / float(self.base_geometry["screen"][2])
            rx, ry = self.track.radius
            corners_full = stage.rounded_mask((screen_box[2], screen_box[3]),
                                              (max(1, round(rx * zoom)), max(1, round(ry * zoom))))
            rx0, ry0 = screen_area[0] - screen_box[0], screen_area[1] - screen_box[1]
            mask = corners_full.crop((rx0, ry0, rx0 + screen_part.width,
                                      ry0 + screen_part.height))
            del corners_full
            if device_part is not None:
                # Only the overlapping bezel alpha is needed; outside the device the mask is open.
                hole = Image.new("L", screen_part.size, 255)
                ax, ay = device_area[0], device_area[1]
                ix0, iy0 = max(screen_area[0], ax), max(screen_area[1], ay)
                ix1 = min(screen_area[2], ax + device_part.width)
                iy1 = min(screen_area[3], ay + device_part.height)
                if ix1 > ix0 and iy1 > iy0:
                    bezel = device_part.getchannel("A").crop(
                        (ix0 - ax, iy0 - ay, ix1 - ax, iy1 - ay))
                    hole.paste(ImageChops.invert(bezel),
                               (ix0 - screen_area[0], iy0 - screen_area[1]))
                    del bezel
                mask = ImageChops.multiply(mask, hole)
                del hole
            canvas.paste(screen_part, (screen_area[0], screen_area[1]), mask)
            del mask
        del device_part
        if self.cache:
            self._cache_key, self._cache = key, canvas
        return canvas


def build_event_report(plan, tap, track, tap_width):
    """Mirror compose_pilot's event report with camera-mapped canvas points."""
    fps = 60
    reports = []
    for event in plan["events"]:
        frame = event["frame"]
        kind = event.get("type", "tap")
        item = dict(id=event["id"], type=kind, time=frame / fps, x=event["x"], y=event["y"])
        if kind == "long_press":
            item.update(hold_seconds=event["hold_frames"] / fps, hold_timing="planned")
        anchor_n = tap["anchor_frame"]
        start_frame = frame - anchor_n
        frame_map, hold_frames = gesture_frame_map(item, tap["frames"], anchor_n, fps)
        event_frames = len(frame_map)
        end_frame = start_frame + event_frames - 1
        canvas_point = track.canvas_point((event["x"], event["y"]), frame)
        tint = stage.tap_tint(tap, event)
        report = {
            "id": event["id"], "gesture_type": kind, "event_time": frame / fps,
            "anchor_frame": anchor_n, "anchor_output_frame": frame,
            "anchor_quantization_seconds": 0.0,
            "tap_start": start_frame / fps, "tap_start_frame": start_frame,
            "tap_end_frame": end_frame, "source_point": [event["x"], event["y"]],
            "canvas_point": [round(canvas_point[0], 2), round(canvas_point[1], 2)],
            "tint_rgb": tint, "sequence_frames": event_frames, "hold_frames": hold_frames,
            "hold_seconds": item.get("hold_seconds"), "hold_timing": item.get("hold_timing"),
            "source_frame_map": frame_map,
        }
        report.update(visualization="sustained_contact_frame" if hold_frames else "canonical_touch_down_ring",
                      ring_width=tap_width)
        reports.append(report)
    return reports


def ring_tiles(index, events, sequence, first, width, track):
    tiles = []
    for event in events:
        offset = index - event["tap_start_frame"]
        if not 0 <= offset < event["sequence_frames"]:
            continue
        with Image.open(sequence % (first + event["source_frame_map"][offset])) as original:
            alpha = original.getchannel("A").resize((width, width), Image.Resampling.BILINEAR)
        box = alpha.getbbox()
        if box:
            tile = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), tuple(event["tint_rgb"]))
            tile.putalpha(alpha.crop(box))
            point = track.canvas_point(event["source_point"], index)
            x, y = round(point[0]), round(point[1])
            tiles.append((round(x - width / 2) + box[0], round(y - width / 2) + box[1], tile))
    return tiles


def _thumb(image):
    if isinstance(image, np.ndarray):
        return image.astype(np.float32, copy=False)
    return np.asarray(image.convert("L").resize((240, 240), Image.Resampling.BILINEAR), dtype=np.float32)


def loop_seam_report(first, second, last, options):
    """Compare the seam N-1 -> 0 with the opening motion 0 -> 1."""
    a = _thumb(first)
    b = _thumb(second) if second is not None else None
    c = _thumb(last) if last is not None else None
    start = float(np.abs(a - b).mean()) if b is not None else 0.0
    seam = float(np.abs(c - a).mean()) if c is not None else 0.0
    settings = options if isinstance(options, dict) else {}
    max_ratio = float(settings.get("max_jump_ratio", 4.0))
    failures = []
    if seam <= 1e-6 and start > 1e-6:
        failures.append("loop boundary repeats the last frame: frame N-1 equals frame 0 while frame 0 changes")
    if start > 1e-6 and seam > max_ratio * start + 0.25:
        failures.append(f"loop boundary jumps: seam delta {seam:.3f} exceeds {max_ratio}x start delta {start:.3f}")
    return {"enabled": True, "seam_delta": round(seam, 4), "start_delta": round(start, 4),
            "ratio": round(seam / max(start, 1e-6), 3), "max_jump_ratio": max_ratio,
            "passed": not failures, "failures": failures}


def render(plan_path, folder, out, config, scene, track, events_journal):
    """Render a camera plan straight to H.264 without a 5x lossless master."""
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    out = Path(out)
    if out.exists():
        raise ValueError(f"Use a new take directory. Already exists: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas = (config["canvas"]["width"], config["canvas"]["height"])
    duration = plan["frames"] / 60.0
    with tempfile.TemporaryDirectory(dir=out.parent) as temporary:
        tmp = Path(temporary)
        work = tmp / "work"
        work.mkdir()
        background = mesh_background(config)
        with Image.open(config["device"]["source"]) as device:
            device_image = device.convert("RGBA")
        renderer = StageRenderer(config, background, device_image, track, canvas, cache=False)
        tap = config["tap"]
        base_screen = stage.geometry(config)["screen"]
        sw, sh = base_screen[2:]
        if tap.get("maximum_diameter_fraction"):
            tap_width = round(sw * tap["maximum_diameter_fraction"] / (750 / 1080))
        else:
            tap_width = tap["width"]
        tap_sequence = tap.get("sequence")
        event_report = build_event_report(plan, tap, track, tap_width)
        if event_report and not tap_sequence:
            raise ValueError("Tap events require tap.sequence in the profile")
        candidate = tmp / "showtime.mp4"
        writer = ["ffmpeg", "-nostdin", "-v", "error", "-filter_threads", "1", "-threads", "1",
                  "-thread_queue_size", "1", "-f", "rawvideo", "-s", f"{canvas[0]}x{canvas[1]}",
                  "-pix_fmt", "rgb24", "-framerate", "60", "-i", "pipe:0", "-an", "-c:v", "libx264",
                  "-threads", "1", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p",
                  "-tune", "zerolatency", "-refs", "2", "-movflags", "+faststart", str(candidate)]
        previous_state = None
        screen_image = None
        state_token = 0
        last_key = None
        last_bytes = None
        thumbs = {}
        total = plan["frames"]
        with subprocess.Popen(writer, stdin=subprocess.PIPE) as encoder:
            for index in range(total):
                state = tuple(scene.state(index))
                if state != previous_state:
                    needed = {item[0] for item in state}
                    for name in list(scene.cache):
                        if name not in needed:
                            old = scene.cache.pop(name)
                            scene.bytes -= old.width * old.height * len(old.getbands())
                    screen_image = scene.draw(state)
                    previous_state = state
                    state_token += 1
                tiles = ring_tiles(index, event_report, tap_sequence, tap["start_number"], tap_width, track) if event_report else []
                key = (state_token, renderer.pose_key(index))
                if tiles:
                    image = renderer.render(screen_image, index)
                    painted = image.copy()
                    server_stage.backdrop(painted, tiles, tap.get("backdrop_sigma", 0),
                                          tap.get("native_opacity_peak", 128 / 255))
                    encoder.stdin.write(painted.tobytes())
                    if index in (0, 1, total - 1):
                        thumbs[index] = _thumb(painted)
                    del painted
                else:
                    if key != last_key or last_bytes is None:
                        image = renderer.render(screen_image, index)
                        last_bytes = image.tobytes()
                        last_key = key
                        if index in (0, 1, total - 1):
                            thumbs[index] = _thumb(image)
                    encoder.stdin.write(last_bytes)
            encoder.stdin.close()
            if encoder.wait():
                raise RuntimeError("Camera stage encoder failed")
        quality = audit_delivery(candidate)
        if quality["passed"] and event_report:
            audit_tap_rings(candidate, {
                "sequence": tap_sequence, "start_number": tap["start_number"],
                "width": tap_width, "frames": total, "events": event_report}, quality)
        if not quality["passed"]:
            from render_quality import RenderQualityError
            raise RenderQualityError(quality)
        loop = None
        if plan.get("loop"):
            loop = loop_seam_report(thumbs[0], thumbs.get(1), thumbs.get(total - 1), plan.get("loop"))
            if not loop["passed"]:
                raise ValueError("Loop seam failed: " + "; ".join(loop["failures"]))
        geometry_list = track.geometry()
        report = {
            "capture": None, "capture_sha256": None, "capture_start": 0, "duration": duration,
            "output": str((out / "showtime.mp4").resolve()),
            "geometry": geometry_list, "base_geometry": stage.geometry(config),
            "camera": {"keys": plan["camera"], "max_zoom": track.max_zoom,
                       "source_size": list(scene.size), "per_frame": "camera.json"},
            "source_size": list(scene.size), "events": event_report,
            "tap": {"sequence": tap_sequence, "start_number": tap["start_number"], "fps": tap["fps"],
                    "frames": tap["frames"], "width": tap_width, "blur": 0, "timing_stretched": False,
                    "tint_rgb": tap.get("tint_rgb", tap.get("monochrome_rgb")),
                    "overlay_space": "stage", "backdrop_sigma": tap.get("backdrop_sigma", 0),
                    "monochrome_rgb": tap.get("monochrome_rgb")},
            "layout": config.get("layout"), "engine": "camera-stage", "quality": quality,
            "loop": loop,
        }
        quality["output"] = report["output"]
        save_json(tmp / "showtime.quality.json", quality)
        save_json(tmp / "showtime.render.json", report)
        save_json(tmp / "camera.json", {"schema_version": 1, "geometry": geometry_list})
        save_json(tmp / "events.json", {"events": events_journal})
        save_json(tmp / "plan.json", plan)
        save_json(tmp / "profile.json", config)
        tmp.rename(out)
    print(out / "showtime.mp4")
    return out
