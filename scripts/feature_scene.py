"""Build the actual production timeline from two runs of a project."""

import argparse
import json
from pathlib import Path
import tempfile
import shutil


from PIL import Image, ImageChops

from media_io import save_json
from offline import validate, render
from repo_ui import git, Checkout
from ui_fidelity import check_ui, rectangle


def read_run(folder):
    plan = json.loads((folder / "scene.json").read_text())
    ui = plan["ui"]
    ui["require_app_frames"] = True
    scene, _, _ = validate(plan, folder)
    check_ui(plan, folder, scene)
    runtime = json.loads((folder / "ui-sources/runtime.json").read_text())
    if runtime["target"] not in ("web", "static", "snapshots"):
        raise ValueError("Use the actual app renderer")
    return plan, runtime


def build(repo, before, after, story, out):
    old, a = read_run(before)
    new, b = read_run(after)
    if (
        any(old[k] != new[k] for k in ("scale", "viewport"))
        or old["ui"]["app"] != new["ui"]["app"]
        or any(a[k] != b[k] for k in ("target", "repository"))
    ):
        raise ValueError("Use the same app, renderer and viewport")
    if git(repo, "remote", "get-url", "origin").strip() != a["repository"]:
        raise ValueError("Different repository")
    base, feature = [
        Checkout(repo, r["repository"], r["revision"]).revision for r in (a, b)
    ]
    if git(repo, "merge-base", base, feature).strip() != base:
        raise ValueError("Base must be an ancestor of the feature")
    paths = git(
        repo, "diff", "--no-ext-diff", "--name-only", base, feature
    ).splitlines()
    if not paths:
        raise ValueError("Implement the change in the project first")
    states = story["states"]
    screens = new["ui"]["screens"]
    if [s["name"] for s in states] != [s["name"] for s in screens]:
        raise ValueError("Follow the captured route in order")
    anchors = {s["name"]: s for s in old["ui"]["screens"]}
    matched = set()
    offset = 0
    new["layers"] = []
    new["events"] = []
    for key in ("device", "palette", "layout", "layout_scale"):
        if key in story:
            new[key] = story[key]
    for s, screen, obs in zip(states, screens, b["observed"]):
        name = screen["name"]
        anchor = s.get("base", name)
        frames = s["frames"]
        if type(frames) != int or frames < 1:
            raise ValueError("Use positive frame counts")
        if anchor in anchors:
            original = anchors[anchor]
            prev = next(row for row in a["observed"] if row["name"] == anchor)
            if any(prev.get(k) != obs.get(k) for k in ("engine", "version")):
                raise ValueError("Renderer changed between runs")
            with (
                Image.open(before / original["reference"]) as x,
                Image.open(after / screen["reference"]) as y,
            ):
                diff = ImageChops.difference(x.convert("RGB"), y.convert("RGB"))
                area = 0
                for box in s.get("change", []):
                    rect = rectangle(box, new["viewport"], diff.size, name)
                    area += (rect[2] - rect[0]) * (rect[3] - rect[1])
                    if area > 0.6 * diff.width * diff.height:
                        raise ValueError("Keep the original screen visible")
                    diff.paste((0, 0, 0), rect)
                if diff.getbbox():
                    raise ValueError(
                        f"{name}: app changed outside requested feature at {diff.getbbox()}"
                    )
            matched.add(anchor)
        elif "base" in s or not s.get("new"):
            raise ValueError(f"{name}: identify baseline or mark a new feature state")
        screen["frame"] = offset
        screen["changes"] = s.get("description", "Captured project state")
        new["layers"].append(
            dict(
                image=screen["reference"],
                start=offset,
                end=offset + frames,
                keys=[[0, 0, 0, *new["viewport"], 1, 0]],
            )
        )
        for event in s.get("events", []):
            if type(event["frame"]) != int or not 0 <= event["frame"] < frames:
                raise ValueError("Tap outside state")
            new["events"].append(
                dict(event, screen=name, frame=event["frame"] + offset)
            )
        offset += frames
    if matched != set(anchors):
        raise ValueError("Cover every original state")
    new["frames"] = offset
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        run = Path(tmp) / "run"
        for folder, dest, plan in ((before, run / "before", old), (after, run, new)):
            (dest / "ui-sources").mkdir(parents=True)
            for path in ["ui-sources/index.json", "ui-sources/runtime.json"] + [
                s["reference"] for s in plan["ui"]["screens"]
            ]:
                source = folder / path
                if source.resolve() != folder.resolve() / "ui-sources" / source.name:
                    raise ValueError("Use local capture files")
                shutil.copyfile(source, dest / path)
            save_json(dest / "scene.json", plan)
        save_json(
            run / "feature.json",
            dict(base=base, feature=feature, files=paths, story=story),
        )
        scene, _, _ = validate(new, run)
        save_json(run / "capture-check.json", check_ui(new, run, scene))
        if out.exists():
            raise ValueError("Choose a fresh output directory")
        run.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("checkout", "before", "after", "story", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--render", type=Path)
    args = parser.parse_args()
    build(
        args.checkout,
        args.before,
        args.after,
        json.loads(args.story.read_text()),
        args.out,
    )
    if args.render:
        render(args.out / "scene.json", args.render)


if __name__ == "__main__":
    main()
