"""Compose a pre-feature baseline from component renders tied to a Git commit.

The compositor renders source components. Never execute repository code
or a user-supplied renderer during registration or validation.
"""
import json
from pathlib import Path
from hashlib import sha1, sha256 as digest
import re
import subprocess

from PIL import Image, ImageChops

import source_art
from media_io import save_json, sha256


ART_KINDS = ("asset", "telegram-actions", "telegram-grid", "telegram-v2-header")


def check_kinds(name, parts):
    supported = {"panel", "asset", "label", "value", "telegram-actions", "telegram-grid",
                 "telegram-v2-header", "telegram-gift-sheet", "telegram-gift-menu"}
    for part in parts:
        if part.get("kind") not in supported:
            raise ValueError(f"{name}: unrecognized renderer {part.get('kind')!r}. "
                             "A custom scene cannot register itself as the original app")


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, encoding="utf-8")


class Checkout:
    def __init__(self, path, repository, revision):
        if not path or not repository or not re.fullmatch(r"[a-fA-F0-9]{7,64}", revision or ""):
            raise ValueError("repository screens need checkout, repository and revision")
        self.root = Path(path).resolve()
        self.blobs = {}
        self.snapshot = None
        if not (self.root / ".git").exists() and repository.startswith("https://"):
            pin = json.loads(Path(__file__).with_name("telegram_snapshot.json").read_text())
            if (repository.rstrip("/").removesuffix(".git").lower() != pin["repository"].lower()
                    or not pin["revision"].startswith(revision.lower())):
                raise ValueError("No matching archive manifest. Use an actual Git checkout at the requested revision")
            self.snapshot = pin["files"]
            self.revision = pin["revision"]
            return
        self.revision = git(self.root, "rev-parse", "--verify", revision + "^{commit}").strip()
        if not self.revision.startswith(revision.lower()):
            raise ValueError("Use the inspected Git commit hash")
        # Public HTTPS and SSH forms of the same Git remote are equivalent.
        if repository.startswith("https://"):
            url = git(self.root, "remote", "get-url", "origin").strip()
            remote = re.sub(r"^git@([^:]+):", r"https://\1/", url)
            if remote.rstrip("/").removesuffix(".git").lower() != repository.rstrip("/").removesuffix(".git").lower():
                raise ValueError("checkout origin does not match the repository URL")

    def archive_bytes(self, path):
        target = (self.root / path).resolve()
        if path not in self.snapshot or self.root not in target.parents or not target.is_file():
            raise ValueError(f"{path}: missing verified archive source. Use the extracted root or a Git checkout")
        content = target.read_bytes()
        oid = sha1(f"blob {len(content)}\0".encode()+content).hexdigest()
        if oid != self.snapshot[path]:
            raise ValueError(f"{path}: archive content differs from Telegram {self.revision}")
        return content

    def read(self, path):
        if self.snapshot is not None and path not in self.blobs:
            content = self.archive_bytes(path)
            self.blobs[path] = self.snapshot[path], content.decode("utf-8")
        if path not in self.blobs:
            spec = f"{self.revision}:{path}"
            oid = git(self.root, "rev-parse", "--verify", spec).strip()
            self.blobs[path] = oid, git(self.root, "cat-file", "blob", oid)
        return self.blobs[path][1]

    def evidence(self, part):
        for key in ("source", "match", "use"):
            if not isinstance(part.get(key), str) or not part[key].strip():
                raise ValueError(f"Each component needs {key} (docs/app-ui.md)")
        path = part["source"]
        self.read(path)
        oid, text = self.blobs[path]
        pos = text.find(part["match"])
        if pos < 0:
            raise ValueError(f"{path}: component excerpt absent at {self.revision}")
        return dict(source=path, blob=oid, line=text.count("\n", 0, pos) + 1,
                    match=part["match"], use=part["use"])


def compose(checkout, screen, dest, folder):
    name = screen["name"]
    parts = screen.get("parts")
    if "file" in screen or "seconds" in screen or not isinstance(parts, list) or len(parts) < 2:
        raise ValueError(f"{name}: assemble at least two source-backed components, never a scene still")
    check_kinds(name, parts)
    size = screen.get("size")
    if (not isinstance(size, list) or len(size) != 2 or
            not all(type(v) is int and 0 < v <= 8192 for v in size)):
        raise ValueError(f"{name}: size must be [width,height] in rendered pixels")
    canvas = Image.new("RGB", tuple(size), screen["background"])
    records = []
    owner = Image.new("I", canvas.size)
    scale = screen.get("scale", 3)
    if type(scale) is not int or scale not in (1, 2, 3, 4):
        raise ValueError(f"{name}: use an integer device scale")
    if not any(p.get("kind") in ART_KINDS for p in parts):
        raise ValueError(f"{name}: render original assets from Git. Loose component PNGs cannot establish app UI")
    for part in parts:
        if part.get("kind") == "telegram-gift-menu":
            if not records or records[-1]["kind"] != "telegram-gift-sheet":
                raise ValueError("Open the gift before the context menu")
        if part.get("kind") == "telegram-gift-sheet":
            grid = next((p for p in parts[:len(records)] if p["kind"] == "telegram-grid"), None)
            if not grid or part["gifts"][0] not in grid["gifts"]:
                raise ValueError("The sheet must use the exact grid collectible")
            canvas = Image.blend(canvas, Image.new("RGB", canvas.size), .35)
        record = checkout.evidence(part)
        x, y = part["at"]
        layer = source_art.render(checkout, part, scale)
        if part["kind"] == "telegram-grid" and type(y) is int and 0 <= y < size[1] < y + layer.height:
            layer = layer.crop((0, 0, layer.width, size[1] - y))
        if (type(x) is not int or type(y) is not int or min(x, y) < 0
                or x + layer.width > size[0] or y + layer.height > size[1]
                or layer.size == canvas.size):
            raise ValueError(f"{name}: use individual in-bounds components at pixel coordinates")
        rect = (x, y, x + layer.width, y + layer.height)
        before = canvas.crop(rect)
        canvas.paste(layer, (x, y), layer)
        diff = ImageChops.difference(before, canvas.crop(rect))
        r, g, b = diff.split()
        visible = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(lambda v: 255 if v > 4 else 0)
        owner.paste(len(records) + 1, rect, visible)
        if part["kind"] == "telegram-gift-menu":
            from telegram_gift import menu_layout
            menu = menu_layout(checkout)
            record["stockActions"] = [x/scale+12, y/scale+menu["padding"], menu["width"]-24, 3*menu["row"]]
        if part["kind"] == "telegram-gift-sheet":
            record["collectible"] = part["gifts"][0]["identity"]
        records.append(dict(record, kind=part["kind"], at=[x, y], size=list(layer.size),
                            sha256=digest(layer.tobytes()).hexdigest()))
    contributors = owner.getcolors(len(records) + 1)
    visible_ids = {index for count, index in contributors if index and count >= 64}
    if len(visible_ids) < 2 or not any(records[i-1]["kind"] in ART_KINDS
                                       for i in visible_ids):
        raise ValueError(f"{name}: need two visible components after compositing")
    canvas.save(dest)
    evidence = dest.with_suffix(".json")
    save_json(evidence, dict(format=2, scale=scale, revision=checkout.revision, size=size, background=screen["background"],
                             parts=records, baseline_sha256=sha256(dest)))
    return dict(origin="repository", source_sha256=sha256(evidence))


def verify(folder, name, entry, revision):
    path = folder / (name + ".json")
    if not path.is_file() or sha256(path) != entry["source_sha256"]:
        raise ValueError(f"{name}: missing or changed component evidence")
    record = json.loads(path.read_text(encoding="utf-8"))
    check_kinds(name, record.get("parts", []))
    if record.get("format") != 2:
        raise ValueError(f"{name}: rebuild legacy PNG parts from pinned sources (docs/app-ui.md)")
    if (not revision or not record["revision"].startswith(revision.lower())
            or record["baseline_sha256"] != entry["sha256"] or len(record["parts"]) < 2):
        raise ValueError(f"{name}: inconsistent repository baseline")
    return path
