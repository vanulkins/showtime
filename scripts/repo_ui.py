"""Compose a pre-feature baseline from component renders tied to a Git commit.

The agent ports layout and draws each component. Never execute repository code
or a user-supplied renderer during registration or validation.
"""
import json
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageChops

from media_io import save_json, sha256


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, encoding="utf-8")


class Checkout:
    def __init__(self, path, repository, revision):
        if not path or not repository or not revision:
            raise ValueError("repository screens need checkout, repository and revision")
        self.root = Path(path).resolve()
        self.revision = git(self.root, "rev-parse", "--verify", revision + "^{commit}").strip()
        if not self.revision.startswith(revision.lower()):
            raise ValueError("Use the inspected Git commit hash")
        # Public HTTPS and SSH forms of the same Git remote are equivalent.
        if repository.startswith("https://"):
            url = git(self.root, "remote", "get-url", "origin").strip()
            remote = re.sub(r"^git@([^:]+):", r"https://\1/", url)
            if remote.rstrip("/").removesuffix(".git") != repository.rstrip("/").removesuffix(".git"):
                raise ValueError("checkout origin does not match the repository URL")
        self.blobs = {}

    def evidence(self, part):
        for key in ("source", "match", "use"):
            if not isinstance(part.get(key), str) or not part[key].strip():
                raise ValueError(f"Each component needs {key} (docs/app-ui.md)")
        path = part["source"]
        if path not in self.blobs:
            spec = f"{self.revision}:{path}"
            oid = git(self.root, "rev-parse", "--verify", spec).strip()
            self.blobs[path] = oid, git(self.root, "cat-file", "blob", oid)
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
    size = screen.get("size")
    if (not isinstance(size, list) or len(size) != 2 or
            not all(type(v) is int and 0 < v <= 8192 for v in size)):
        raise ValueError(f"{name}: size must be [width,height] in rendered pixels")
    canvas = Image.new("RGB", tuple(size), screen["background"])
    records = []
    owner = Image.new("I", canvas.size)
    for part in parts:
        record = checkout.evidence(part)
        src = Path(part["file"]).resolve()
        if folder in src.parents or not src.is_file():
            raise ValueError(f"{name}: keep pre-feature components outside the run")
        x, y = part["at"]
        with Image.open(src) as raw:
            if (type(x) is not int or type(y) is not int or min(x, y) < 0
                    or x + raw.width > size[0] or y + raw.height > size[1]
                    or raw.size == canvas.size):
                raise ValueError(f"{name}: use individual in-bounds components at pixel coordinates")
            layer = raw.convert("RGBA")
            rect = (x, y, x + layer.width, y + layer.height)
            before = canvas.crop(rect)
            canvas.paste(layer, (x, y), layer)
            diff = ImageChops.difference(before, canvas.crop(rect))
            r, g, b = diff.split()
            visible = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(lambda v: 255 if v > 4 else 0)
            owner.paste(len(records) + 1, rect, visible)
        records.append(dict(record, at=[x, y], size=list(layer.size), sha256=sha256(src)))
    contributors = owner.getcolors(len(records) + 1)
    if sum(count >= 64 for count, index in contributors if index) < 2:
        raise ValueError(f"{name}: need two visible components after compositing")
    canvas.save(dest)
    evidence = dest.with_suffix(".json")
    save_json(evidence, dict(revision=checkout.revision, size=size, background=screen["background"],
                             parts=records, baseline_sha256=sha256(dest)))
    return dict(origin="repository", source_sha256=sha256(evidence))


def verify(folder, name, entry, revision):
    path = folder / (name + ".json")
    if not path.is_file() or sha256(path) != entry["source_sha256"]:
        raise ValueError(f"{name}: missing or changed component evidence")
    record = json.loads(path.read_text(encoding="utf-8"))
    if (not revision or not record["revision"].startswith(revision.lower())
            or record["baseline_sha256"] != entry["sha256"] or len(record["parts"]) < 2):
        raise ValueError(f"{name}: inconsistent repository baseline")
    return path
