"""Acquire full app windows from a running UI. No per-screen drawing paths."""

import argparse
import base64
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from PIL import Image
from layers import Scene
from ui_fidelity import check_ui
from media_io import save_json, sha256
from repo_ui import git
from ui_sources import register

ROOT = Path(__file__).resolve().parent


def probe(paths):
    paths = [
        p
        for p in paths
        if not re.search(
            r"(^|/)(third[-_]?party|vendor|node_modules|Pods|fixtures|docs?)/", p, re.I
        )
    ]
    result = []
    for target, pattern in [
        (
            "ios",
            r"(\.xcodeproj/project.pbxproj|\.xcworkspace/contents.xcworkspacedata|(^|/)[^/]+-iOS/Info.plist)$",
        ),
        ("android", r"(^|/)AndroidManifest.xml$"),
        ("web", r"(^|/)(index.html|next.config.\w+|vite.config.\w+|angular.json)$"),
        ("flutter", r"(^|/)pubspec.yaml$"),
        ("desktop", r"(^|/)(CMakeLists.txt|meson.build|.*\.desktop)$"),
    ]:
        hits = [p for p in paths if re.search(pattern, p)]
        if hits:
            result.append(
                dict(
                    target=target,
                    examples=sorted(hits, key=lambda p: (p.count("/"), len(p)))[:3],
                )
            )
    return result


def local(url):
    u = urlsplit(url)
    if (
        u.scheme != "http"
        or u.hostname not in ("127.0.0.1", "localhost", "::1")
        or u.username
        or u.password
        or not u.port
    ):
        raise ValueError("Use a loopback test endpoint with an explicit port")
    return url.rstrip("/")


def validate_route(route):
    states = route["states"]
    if not isinstance(states, list) or not states:
        raise ValueError("Describe at least one reachable state")
    names = set()
    for state in states:
        name = state["name"]
        if (
            not re.fullmatch(r"[a-zA-Z0-9_-]+", name)
            or name in names
            or not state["ready"]
        ):
            raise ValueError("Choose distinct state names and visible ready selectors")
        names.add(name)
        for step in state.get("steps", []):
            if step["action"] not in ("tap", "scroll", "back", "wait"):
                raise ValueError("Only navigation actions allowed")
    viewport = route.get("viewport", [402, 874])
    scale = route.get("scale", 3)
    if (
        len(viewport) != 2
        or not all(type(v) is int and v > 0 for v in viewport)
        or type(scale) is not int
        or not 1 <= scale <= 4
        or viewport[0] * viewport[1] * scale**2 > 6000000
    ):
        raise ValueError("Invalid app dimensions, max 6 MP")
    return viewport, scale


class Static(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def list_directory(self, path):
        self.send_error(404)


def export_static(checkout, revision, root, dest):
    """Serve only ordinary committed files. No worktree changes or symlink traversal."""
    base = PurePosixPath(root)
    if base.is_absolute() or ".." in base.parts:
        raise ValueError("Choose a directory in the Git tree")
    entries = git(checkout, "ls-tree", "-rz", revision, "--", str(base)).split("\0")
    count = 0
    for entry in filter(None, entries):
        desc, name = entry.split("\t", 1)
        mode, kind, oid = desc.split()
        rel = PurePosixPath(name).relative_to(base)
        if mode not in ("100644", "100755") or kind != "blob" or ".." in rel.parts:
            raise ValueError(f"Build linked assets separately: {name}")
        path = dest / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as file:
            subprocess.run(
                ["git", "-C", str(checkout), "cat-file", "blob", oid],
                stdout=file,
                check=True,
            )
        count += 1
    if not count:
        raise ValueError("No committed web files at this revision")


def web(checkout, revision, route, folder, viewport, scale):
    engine = route.get("engine", "chromium")
    if engine not in ("chromium", "webkit"):
        raise ValueError("Use chromium or webkit")
    server = None
    try:
        if route["target"] == "static":
            root = folder / "site"
            root.mkdir()
            export_static(checkout, revision, route["root"], root)
            server = ThreadingHTTPServer(
                ("127.0.0.1", 0), partial(Static, directory=str(root))
            )
            threading.Thread(target=server.serve_forever, daemon=True).start()
            url = f"http://127.0.0.1:{server.server_port}/" + route.get(
                "entry", "index.html"
            ).lstrip("/")
        else:
            url = local(route["url"])
        request = folder / "request.json"
        save_json(
            request,
            dict(
                url=url,
                states=route["states"],
                viewport=viewport,
                scale=scale,
                engine=engine,
                isolated=server is not None,
            ),
        )
        subprocess.run(
            ["node", str(ROOT / "runtime_web.cjs"), str(request), str(folder)],
            check=True,
        )
        return json.loads((folder / "observed.json").read_text())
    finally:
        if server:
            server.shutdown()
            server.server_close()


def device(route, folder):
    """Use a running, user-authorized W3C Appium session on a test device."""
    session = route["session"]
    if not re.fullmatch("[a-zA-Z0-9_-]+", session):
        raise ValueError("Invalid session id")
    url = local(route["endpoint"]) + "/session/" + session

    def call(path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(
            url + path, data=data, headers={"Content-Type": "application/json"}
        )
        with urlopen(req, timeout=30) as resp:
            return json.load(resp)["value"]

    def foreground():
        if route["target"] == "android":
            actual = call("/appium/device/current_package")
        else:
            actual = call(
                "/execute/sync", dict(script="mobile: activeAppInfo", args=[])
            )["bundleId"]
        if actual != route["package"]:
            raise ValueError("Target app is not in the foreground")

    def locate(selector):
        if selector["using"] not in ("accessibility id", "id", "xpath"):
            raise ValueError("Use a native element selector")
        until = time.monotonic() + 12
        while True:
            matches = call("/elements", selector)
            if len(matches) == 1:
                key = matches[0]["element-6066-11e4-a52e-4f735466cecf"]
                if not re.fullmatch("[a-zA-Z0-9_-]+", key):
                    raise ValueError("Invalid element")
                if call("/element/" + key + "/displayed"):
                    return key
            if time.monotonic() > until:
                raise ValueError("Expected one visible native element")
            time.sleep(0.25)

    rows = []
    for state in route["states"]:
        for step in state.get("steps", []):
            foreground()
            action = step["action"]
            if action == "back":
                call("/back", {})
            elif action == "scroll":
                points = step["points"]
                if len(points) != 2 or any(
                    len(p) != 2 or any(type(n) is not int or n < 0 for n in p)
                    for p in points
                ):
                    raise ValueError("Use two native gesture points")

                def move(p, ms):
                    return dict(
                        type="pointerMove",
                        x=p[0],
                        y=p[1],
                        duration=ms,
                        origin="viewport",
                    )

                call(
                    "/actions",
                    dict(
                        actions=[
                            dict(
                                type="pointer",
                                id="finger",
                                parameters=dict(pointerType="touch"),
                                actions=[
                                    move(points[0], 0),
                                    dict(type="pointerDown", button=0),
                                    move(points[1], 450),
                                    dict(type="pointerUp", button=0),
                                ],
                            )
                        ]
                    ),
                )
            else:
                key = locate(step["selector"])
                if action == "tap":
                    call("/element/" + key + "/click", {})
        foreground()
        locate(state["ready"])
        png = base64.b64decode(call("/screenshot"), validate=True)
        foreground()
        (folder / (state["name"] + ".png")).write_bytes(png)
        rows.append(
            dict(name=state["name"], package=route["package"], engine=route["target"])
        )
    return rows


def acquire(checkout, route, out):
    viewport, scale = validate_route(route)
    revision = git(checkout, "rev-parse", "HEAD").strip()
    if revision != route["revision"]:
        raise ValueError("Route revision differs from checkout HEAD")
    repository = git(checkout, "remote", "get-url", "origin").strip()
    if not re.fullmatch(r"https://[\w.-]+/[\w./-]+|git@[\w.-]+:[\w./-]+", repository):
        raise ValueError(
            "Use a public HTTPS or SSH origin without embedded credentials"
        )
    if out.exists():
        raise ValueError("Use a new run directory")
    target = route["target"]
    if target not in ("static", "web", "ios", "android"):
        raise ValueError("No compatible runtime. Do not substitute platforms or redraw")
    if (
        target != "static"
        and git(checkout, "status", "--porcelain", "--untracked-files=no").strip()
    ):
        raise ValueError("Use a clean checkout for the runtime")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        folder = Path(temp).resolve()
        observed = (
            web(checkout, revision, route, folder, viewport, scale)
            if target in ("static", "web")
            else device(route, folder)
        )
        names = [s["name"] for s in route["states"]]
        if [s["name"] for s in observed] != names:
            raise ValueError("Incomplete capture")
        run = folder / "run"
        screens = []
        for row, name in zip(observed, names):
            path = folder / (name + ".png")
            with Image.open(path) as im:
                expected = tuple(v * scale for v in viewport)
                if (
                    target in ("static", "web")
                    and im.format == "PNG"
                    and im.width == expected[0]
                    and abs(im.height - expected[1]) == 1
                ):
                    # Chromium rounds CSS zoom on pages with no mobile viewport tag.
                    row["originalPixels"] = list(im.size)
                    row["edgeCorrection"] = expected[1] - im.height
                    corrected = im.crop((0, 0, *expected))
                    if im.height < expected[1]:
                        corrected.paste(
                            im.crop((0, im.height - 1, im.width, im.height)),
                            (0, im.height),
                        )
                    corrected.save(path)
                elif im.format != "PNG" or im.size != expected:
                    raise ValueError(f"{name}: use the real viewport and pixel ratio")
            screens.append(dict(name=name, file=str(path), origin="native"))
        manifest = register(run, route["app"], screens, repository, revision)
        proof = dict(
            target=target,
            revision=revision,
            repository=repository,
            observed=observed,
            binding="committed files"
            if target == "static"
            else "runtime observed, build commit unverified",
            hashes={k: v["sha256"] for k, v in manifest["screens"].items()},
        )
        save_json(run / "ui-sources/runtime.json", proof)
        manifest["runtime"] = sha256(run / "ui-sources/runtime.json")
        save_json(run / "ui-sources/index.json", manifest)
        ui = dict(
            mode="existing",
            app=route["app"],
            repository=repository,
            revision=revision,
            runtime=sha256(run / "ui-sources/runtime.json"),
            screens=[],
        )
        layers = []
        for i, name in enumerate(names):
            ref = manifest["screens"][name]["reference"]
            ui["screens"].append(
                dict(
                    name=name,
                    frame=i * 60,
                    origin="native",
                    reference=ref,
                    changes="Observed state",
                    preserve=[[0, 0, *viewport]],
                )
            )
            layers.append(
                dict(
                    image=ref,
                    start=i * 60,
                    end=(i + 1) * 60,
                    keys=[[0, 0, 0, *viewport, 1, 0]],
                )
            )
        save_json(
            run / "scene.json",
            dict(
                version=1,
                frames=len(names) * 60,
                viewport=viewport,
                scale=scale,
                layout="full",
                palette="sage",
                device="iphone-17-pro-silver",
                layers=layers,
                events=[],
                ui=ui,
            ),
        )
        plan = json.loads((run / "scene.json").read_text())
        save_json(run / "capture-check.json", check_ui(plan, run, Scene(plan, run)))
        run.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("route", nargs="?", type=Path)
    parser.add_argument("out", nargs="?", type=Path)
    args = parser.parse_args()
    if not args.route:
        paths = git(args.checkout, "ls-tree", "-rz", "--name-only", "HEAD").split("\0")
        print(
            json.dumps(
                dict(
                    revision=git(args.checkout, "rev-parse", "HEAD").strip(),
                    candidates=probe(paths),
                ),
                indent=2,
            )
        )
    elif not args.out:
        parser.error("Choose a new output directory")
    else:
        acquire(args.checkout, json.loads(args.route.read_text()), args.out.resolve())
        print(args.out / "scene.json")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"Runtime capture failed: {error}")
