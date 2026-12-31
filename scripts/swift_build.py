"""Compile Swift libraries in one-CPU batches, retaining reusable module products."""

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from media_io import sha256


def cache_root():
    requested = os.environ.get("SHOWTIME_SWIFT_CACHE")
    if not requested:
        return None
    root = Path(requested).expanduser().resolve()
    root.mkdir(exist_ok=True, parents=True, mode=0o700)
    info = root.stat()
    if (
        not root.is_dir()
        or info.st_uid != os.geteuid()
        or info.st_mode & (stat.S_IWGRP | stat.S_IWOTH)
    ):
        raise ValueError(
            "Choose a private Swift cache directory owned by the build user"
        )
    return root


def signature(*data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def batch_flags(module, files, folder):
    """Use explicit object names, including for large Swift file lists."""
    if len(files) < 2:
        return []
    outputs = {}
    total = 0
    for i, source in enumerate(files):
        path = folder / source
        total += path.stat().st_size
        outputs[str(source)] = {"object": f".{module}-{i}.o"}
    batches = min(
        len(files), max(1, (len(files) + 23) // 24, (total + 699999) // 700000)
    )
    path = folder / f".{module}-outputs.json"
    path.write_text(json.dumps(outputs))
    return [
        "-enable-batch-mode",
        "-driver-batch-count",
        str(batches),
        "-output-file-map",
        path.name,
    ]


class Compiler:
    def __init__(self, flags, folder, env):
        self.flags = flags
        self.folder = folder
        self.env = env
        self.results = {}
        self.cache = cache_root()
        self.dependencies = {}
        if self.cache:
            compiler = subprocess.check_output(
                [flags[0], "-print-target-info"], env=env, text=True, timeout=30
            )
            headers = {
                f.name: sha256(f)
                for f in folder.iterdir()
                if f.suffix in (".h", ".modulemap")
            }
            self.abi = signature(
                "swift-linux-v1", compiler, flags, headers, sha256(Path(__file__))
            )

    def run(self, arguments, timeout=300):
        process = subprocess.run(
            [*self.flags, *arguments],
            cwd=self.folder,
            env=self.env,
            capture_output=True,
            timeout=timeout,
            check=False,
            text=True,
        )
        if process.returncode:
            errors = [
                line for line in process.stderr.splitlines() if ": error:" in line
            ]
            raise ValueError(
                ("\n".join(errors) or process.stderr)[:4600]
                or "Swift compilation failed"
            )

    def library(self, name, files, libs, extra=()):
        if not re.fullmatch(r"[a-zA-Z_]\w*", name):
            raise ValueError("Invalid module name")
        files = [str(path) for path in files]
        products = [f"{name}.swiftmodule", f"lib{name}.so"]
        command = [
            *extra,
            "-enable-testing",
            "-emit-module",
            "-emit-library",
            "-module-name",
            name,
            *files,
            *libs,
            "-o",
            products[1],
        ]
        flags = batch_flags(name, files, self.folder)
        start = time.monotonic()
        result = {"files": len(files), "cached": False}
        self.results[name] = result
        entry = None
        if self.cache:
            sources = [sha256(self.folder / path) for path in files]
            key = signature(self.abi, command, sources, self.dependencies)
            entry = self.cache / "modules" / key
            self.dependencies[name] = key
            result["key"] = key
            if (entry / "built.json").is_file():
                manifest = json.loads((entry / "built.json").read_text())
                if all(
                    (entry / f).is_file() and sha256(entry / f) == manifest.get(f)
                    for f in products
                ):
                    for f in products:
                        shutil.copyfile(entry / f, self.folder / f)
                    result["cached"] = True
        if not result["cached"]:
            self.run([*flags, *command], timeout=max(240, len(files) * 6))
            if entry and not entry.exists():
                entry.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=entry.parent) as tmp:
                    dest = Path(tmp)
                    for f in products:
                        shutil.copyfile(self.folder / f, dest / f)
                    (dest / "built.json").write_text(
                        json.dumps({f: sha256(dest / f) for f in products})
                    )
                    try:
                        dest.rename(entry)
                    except OSError:
                        if not entry.is_dir():
                            raise
        result["seconds"] = round(time.monotonic() - start, 3)
        for obj in self.folder.glob(f".{name}-*.o"):
            obj.unlink()
