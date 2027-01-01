"""Discover and compile a repository screen without writing a scene-specific Swift host."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.etree.ElementTree import ParseError

import swift_cpu
import swift_focus
import swift_mount
import swift_plan
import swift_storyboard
from repo_ui import Checkout, git


def discover(tree, graph, scope=None):
    """Follow class inheritance within the target. Avoid guessing across modules."""
    boards = {}
    for path, text in tree.read(
        [
            p
            for p in tree.blobs
            if p.endswith((".storyboard", ".xib"))
            and ("/Base.lproj/" in "/" + p or ".lproj/" not in p)
        ]
    ):
        for controller, initial in swift_storyboard.scenes(text):
            boards.setdefault(controller.get("customClass"), []).append(
                (path, controller, initial)
            )
    paths = sorted(
        p
        for p in graph.owners
        if p.endswith(".swift") and (not scope or p.startswith(scope))
    )
    classes = {}
    with tempfile.TemporaryDirectory() as work:
        for path, info in swift_focus.Reader(tree, Path(work)).files(paths):
            bases = dict(info["baseTypes"])
            for component in info.get("declarativeViews", []):
                if "SwiftUI" in info["modules"]:
                    bases[component] = "SwiftUI.View"
            for name, base in bases.items():
                for owner in graph.owners[path]:
                    classes.setdefault((owner, name), []).append(
                        (path, base if base=="SwiftUI.View" else base.split(".")[-1], name in info["connectedTypes"])
                    )
    results = []
    kinds = {
        "SwiftUI.View": "swiftui",
        "UIViewController": "controller",
        "UIView": "view",
        "ASDisplayNode": "node",
        "ASImageNode": "node",
        "ASScrollNode": "node",
        "UIScrollView": "view",
        "UIButton": "view",
        "UILabel": "view",
        "UIControl": "view",
        "UIImageView": "view",
    }
    for (owner, name), definitions in sorted(classes.items()):
        module = graph.targets[owner].module
        for path, base, wired in definitions:
            seen = set()
            while base not in kinds and base not in seen:
                seen.add(base)
                ancestors = classes.get((owner, base), [])
                if len(ancestors) != 1:
                    break
                base = ancestors[0][1]
            if base not in kinds:
                continue
            matches = [
                (p, c, i)
                for p, c, i in boards.get(name, [])
                if c.get("customModule", module) == module
                or c.get("customModuleProvider") == "target"
            ]
            if not matches and boards.get(name):
                # Never turn a controller with a mismatched scene into a blank view.
                wired = True
            for board, controller, initial in matches or [(None, None, False)]:
                results.append(
                    dict(
                        module=module,
                        target=owner,
                        name=name,
                        kind=kinds[base],
                        source=path,
                        storyboard=board,
                        scene=controller.get("id") if board else None,
                        initial=initial,
                        requiresOutlets=wired,
                    )
                )
    return results


def select(candidates, query=None):
    if query:
        matches = [
            r
            for r in candidates
            if query
            in (
                r["storyboard"],
                r["name"],
                r["module"] + "." + r["name"],
                r["source"],
                r["scene"],
            )
        ]
    else:
        matches = [r for r in candidates if r["initial"]]
        if not matches:
            matches = [r for r in candidates if r["kind"] == "controller"] or candidates
    if len(matches) != 1:
        raise ValueError(
            f"{len(matches)} matching roots. Choose a unique --screen from screens.json"
        )
    return matches[0]


def convert(
    repo,
    out,
    *,
    query=None,
    scope=None,
    build="auto",
    scale=3,
    style="light",
    viewport=None,
    insets=None,
    events=None,
    list_only=False,
    execute=False,
):
    tree = swift_plan.Tree(repo)
    screens = discover(tree, swift_plan.Graph(tree, build), scope)
    out.mkdir(parents=True, exist_ok=False)
    (out / "screens.json").write_text(json.dumps(screens, indent=2))
    if list_only:
        return screens
    root = select(screens, query)
    scene = None
    if root["storyboard"]:
        path = root["storyboard"]
        controller = next(
            c
            for c, _ in swift_storyboard.scenes(repo.read(path))
            if c.get("id") == root["scene"]
        )
        scene = swift_storyboard.Scene(controller, style, insets)
        if viewport and tuple(viewport) != scene.viewport and not scene.rule_count:
            raise ValueError("This storyboard backend requires its saved viewport")
        viewport = viewport or scene.viewport
        root = dict(
            root,
            storyboardBlob=tree.blobs[path],
            actions=scene.actions,
            constraints=scene.rule_count,
            safeArea=scene.insets,
            notes=sorted(scene.notes),
        )
    elif root["requiresOutlets"]:
        raise ValueError(
            "Controller has unresolved outlets. Find its original storyboard or nib"
        )
    spec = swift_plan.plan(
        repo,
        [root["target"]],
        viewport or (393, 852),
        scale,
        style,
        sorted(scene.assets) if scene else [],
        build,
        "all",
        focus=[root["name"]],
        host_file=root["source"],
    )
    spec["entryScreen"] = root
    host = swift_mount.host(
        spec, root["kind"] + ":" + root["name"], events, scene=scene
    )
    driver = out / "Mount.swift"
    driver.write_text(host)
    (out / "spec.json").write_text(json.dumps(spec, indent=2))
    if execute:
        swift_cpu.render(repo, spec, out / "run", driver, True)
    return dict(
        root=root,
        revision=repo.revision,
        unresolved=spec["resolution"]["unresolved"],
        output=str(out),
        executed=execute,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--screen")
    parser.add_argument(
        "--scope", help="Limit Swift indexing to this repository path prefix"
    )
    parser.add_argument("--revision")
    parser.add_argument("--cache", type=Path)
    parser.add_argument(
        "--build", choices=("auto", "swiftpm", "bazel", "xcode"), default="auto"
    )
    parser.add_argument("--appearance", choices=("light", "dark"), default="light")
    parser.add_argument("--safe-area", type=float, nargs=4, metavar=("TOP","LEFT","BOTTOM","RIGHT"))
    parser.add_argument("--viewport", type=int, nargs=2)
    parser.add_argument("--scale", type=int, choices=(1, 2, 3, 4), default=3)
    parser.add_argument("--events", type=Path)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--execute-reviewed", action="store_true")
    args = parser.parse_args()
    if args.cache:
        os.environ["SHOWTIME_SWIFT_CACHE"] = str(args.cache.expanduser().resolve())
    repo = Checkout(
        args.checkout,
        swift_plan.safe_origin(args.checkout),
        args.revision or git(args.checkout, "rev-parse", "HEAD").strip(),
    )
    print(
        json.dumps(
            convert(
                repo,
                args.out,
                query=args.screen,
                scope=args.scope,
                build=args.build,
                scale=args.scale,
                style=args.appearance,
                viewport=args.viewport,
                insets=args.safe_area,
                events=json.loads(args.events.read_text()) if args.events else None,
                list_only=args.list,
                execute=args.execute_reviewed,
            ),
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        OSError,
        ParseError,
        subprocess.SubprocessError,
    ) as error:
        sys.exit(f"Swift conversion: {error}")
