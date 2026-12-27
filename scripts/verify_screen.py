#!/usr/bin/env python3
"""Compare a lossless master with every planned RGB frame, without storing a frame sequence."""
import argparse
import json
from pathlib import Path
import subprocess

from media_io import save_json, sha256
from offline import validate


def verify(plan_path, master):
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    scene, _, _ = validate(plan, plan_path.parent)
    if scene is None:
        raise ValueError("RGB comparison requires a layered plan")
    cmd = ["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-threads", "1",
           "-filter_threads", "1", "-i", str(master), "-map", "0:v:0", "-vsync", "0",
           "-pix_fmt", "rgb24", "-threads", "1", "-f", "rawvideo", "-"]
    changes = 0
    first = previous = None
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as decoder:
        for i, expected in enumerate(scene.stream()):
            actual = decoder.stdout.read(len(expected))
            if actual != expected:
                raise ValueError(f"Screen RGB differs at frame {i}")
            if first is None:
                first = expected
            elif previous != expected:
                changes += 1
            previous = expected
        if decoder.stdout.read(1):
            raise ValueError("Master contains extra frames")
        if decoder.wait():
            raise ValueError("Could not decode the complete master")
    return dict(rgb_frames_identical=scene.count, screen_size=scene.size,
                changed_frames=changes, identical_loop_endpoints=first == previous,
                screen_sha256=sha256(master), plan_sha256=sha256(plan_path),
                scope="Planned RGB vs decoded screen before framing. Native fidelity unverified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("master", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    if args.report and (args.report.exists() or args.report.suffix != ".json"):
        parser.error("Choose a new JSON report file")
    result = verify(args.plan, args.master)
    if args.report:
        save_json(args.report, result)
    print(json.dumps(result, indent=2))
