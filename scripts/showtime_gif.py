#!/usr/bin/env python3
"""Export a looping GIF from a Showtime master or audit a converted GIF."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

from media_io import save_json, sha256
from render_quality import audit_delivery

STAGE = 1920
MIN_EDGE = 1536


def mobile_policy(report, source_width=None):
    """Keep the original screen detail up to the maximum available in the master."""
    poses = report.get("geometry", report)
    if isinstance(poses, dict):
        poses = [poses]
    if not isinstance(poses, list) or not poses:
        raise ValueError("Supply the stage geometry or all camera poses")
    widths = []
    for pose in poses:
        if not isinstance(pose, dict) or len(pose.get("screen", [])) != 4:
            raise ValueError("Each pose needs a screen rectangle in 1920-stage pixels")
        x, _, width, _ = pose["screen"]
        if not all(type(v) in (float, int) and math.isfinite(v) for v in (x, width)) or width <= 0:
            raise ValueError("Invalid screen geometry")
        visible = min(STAGE, x + width) - max(x, 0)
        if visible <= 0:
            raise ValueError("Screen outside the stage")
        widths.append(visible)
    narrowest = min(widths)
    if source_width is None:
        source_width = report.get("source_size", [None])[0]
    if source_width is not None and (type(source_width) is not int or source_width <= 0):
        raise ValueError("Use the original full-screen pixel width")
    detail = min(source_width or STAGE, narrowest)
    required = max(MIN_EDGE, math.ceil(STAGE * detail / narrowest))
    return dict(minimum_edge=required, narrowest_screen_px=narrowest,
                source_width_px=source_width, retained_width_px=detail)


def validate_size(size, policy):
    w, h = size
    ui = w * policy["narrowest_screen_px"] / STAGE
    if w != h or not policy["minimum_edge"] <= w <= STAGE:
        raise ValueError(f"{w}x{h} leaves {ui:.0f}px for the narrowest screen. "
                         f"Export a square GIF at {policy['minimum_edge']}–{STAGE}px "
                         "directly from the 1920 master. Never enlarge a small GIF.")
    return round(ui, 2)


def inspect_gif(path, policy, seconds):
    with Image.open(path) as gif:
        if gif.format != "GIF":
            raise ValueError("Expected a GIF file")
        ui = validate_size(gif.size, policy)
        if gif.info.get("loop") != 0:
            raise ValueError("GIF needs infinite looping")
        total = count = 0
        changed = False
        while True:
            try:
                gif.seek(count)
            except EOFError:
                break
            gif.load()
            delay = gif.info.get("duration", 0)
            if delay <= 0:
                raise ValueError("GIF frame has no positive duration")
            total += delay
            if not changed:
                sample = gif.convert("RGB")
                if count == 0:
                    first = sample
                else:
                    changed = sample != first
            count += 1
        if not changed:
            raise ValueError("GIF has no visible motion")
        if abs(total - seconds * 1000) > 20.001:
            raise ValueError(f"GIF duration {total} ms differs from master {seconds:.3f} s")
        return dict(**policy, edge=gif.width, minimum_gif_screen_px=ui, frames=count,
                    duration_ms=total, loop=0, gif_sha256=sha256(path),
                    mobile_legibility="requires visual review")


def encode(master, target, edge):
    # Two sequential passes avoid buffering a high-resolution movie for palettegen.
    palette = target.parent / "palette.png"
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-threads", "1",
           "-filter_threads", "1", "-filter_complex_threads", "1", "-i", str(master)]
    subprocess.run(cmd + ["-vf", "fps=10,scale=960:960:flags=lanczos,palettegen=reserve_transparent=1",
                          "-frames:v", "1", "-threads", "1", str(palette)], check=True)
    filters = (f"[0:v]fps=50,scale={edge}:{edge}:flags=lanczos[v];"
               "[v][1:v]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle")
    subprocess.run(cmd + ["-threads", "1", "-i", str(palette), "-filter_complex", filters,
                          "-loop", "0", "-threads", "1", str(target)], check=True)


def process(args):
    master = args.master.resolve()
    target = args.gif.resolve()
    if master.suffix.lower() != ".mp4" or target.suffix.lower() != ".gif":
        raise ValueError("Use a master.mp4 and a separate output.gif")
    geometry = args.geometry or master.with_suffix(".render.json")
    report = json.loads(geometry.read_text(encoding="utf-8"))
    source_width = None
    if args.source:
        with Image.open(args.source) as original:
            source_width = original.width
    policy = mobile_policy(report, source_width)
    exporting = args.command == "export"
    if exporting:
        if target.exists() or target.with_suffix(".gif.json").exists():
            raise ValueError("Choose a new GIF path to preserve existing files")
        edge = args.edge if args.edge is not None else STAGE
        validate_size((edge, edge), policy)
    else:
        with Image.open(target) as gif:
            validate_size(gif.size, policy)
    digest = sha256(master)
    quality = report.get("quality", {})
    if quality.get("output_sha256") not in (None, digest):
        raise ValueError("Render report belongs to a different master")
    if not (quality.get("output_sha256") == digest and quality.get("passed") is True
            and quality.get("scope") == "product_delivery"):
        quality = audit_delivery(master)
    if not quality["passed"]:
        raise ValueError(f"Master failed delivery checks: {quality['failures']}")
    seconds = quality["decoded_frame_count"] / 60
    if exporting:
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
            candidate = Path(tmp) / "candidate.gif"
            encode(master, candidate, edge)
            result = inspect_gif(candidate, policy, seconds)
            if sha256(master) != digest:
                raise ValueError("Master changed during export")
            candidate.rename(target)
    else:
        result = inspect_gif(target, policy, seconds)
    result["master_sha256"] = digest
    if exporting:
        save_json(target.with_suffix(".gif.json"), result)
    print(json.dumps(result, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("export", "check"):
        cmd = commands.add_parser(name)
        cmd.add_argument("master", type=Path)
        cmd.add_argument("gif", type=Path)
        cmd.add_argument("--geometry", type=Path, help="Defaults to the matching .render.json")
        cmd.add_argument("--source", type=Path, help="Original full-screen screenshot before resampling")
        if name == "export":
            cmd.add_argument("--edge", type=int, help="Square edge in pixels, default 1920")
    try:
        process(parser.parse_args())
    except (OSError, ValueError, TypeError, IndexError, KeyError, subprocess.SubprocessError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
