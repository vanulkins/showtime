"""Place checked-out resources in the Foundation and GNUstep bundle layouts."""

from pathlib import PurePosixPath, Path
import hashlib
import shutil
import subprocess
import os

import source_art


def relative(raw):
    path = PurePosixPath(raw)
    if (
        not raw
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != raw
        or raw == "."
        or "\\" in raw
        or "\0" in raw
    ):
        raise ValueError(f"Expected a relative resource path: {raw!r}")
    return path


def parse(values, tree):
    result = {}
    for pair in values:
        name, sep, src = pair.partition("=")
        if not sep:
            src = name
            name = PurePosixPath(src).name
        relative(name)
        relative(src)
        if src not in tree.blobs:
            raise ValueError(f"Missing resource {src} at the selected revision")
        if name in result and result[name] != src:
            raise ValueError(f"Multiple bundle sources for {name}")
        result[name] = src
    return result


def compile_strings(path):
    # Source .strings files use the OpenStep shorthand. Foundation expects
    # a compiled dictionary, including when a caller opens it as a plist.
    swift = Path(
        os.environ.get(
            "SHOWTIME_SWIFT_ROOT", Path.home() / ".local/opt/showtime-swift/tool/usr"
        )
    )
    binary = swift / "bin" / "plutil"
    if not binary.is_file():
        fallback = shutil.which("plutil")
        if not fallback:
            raise ValueError(
                "Install the Swift toolchain's plutil to compile .strings resources"
            )
        binary = Path(fallback)
    result = subprocess.run(
        [binary, "-convert", "xml1", "-o", "-", path.resolve()],
        capture_output=True,
        timeout=60,
    )
    if result.returncode or not result.stdout.lstrip().startswith(b"<?xml"):
        raise ValueError(
            f"{path.name}: could not convert a strings table to a plist: {result.stderr[:190]!r}"
        )
    path.write_bytes(result.stdout)


def stage(repo, resources, folder, used):
    if not resources:
        return
    # Use an application directory so GNUstep Foundation can find mainBundle.
    base = folder / "run-host.app" / "Resources"
    for dest, src in resources.items():
        path = base / relative(dest)
        relative(src)
        data = source_art.blob(repo, src)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as writer:
            writer.write(data)
        used[src] = hashlib.sha256(data).hexdigest()
        if path.suffix == ".strings":
            compile_strings(path)
            used["bundle:" + dest] = hashlib.sha256(path.read_bytes()).hexdigest()


def mount(folder, command):
    bundle = folder / "run-host.app"
    base = bundle / "Resources"
    if not base.is_dir():
        return command
    original = folder / "run-host"
    if original.resolve() != Path(command[0]).resolve():
        raise ValueError("Bundle requires a module host")
    exe = bundle / "run-host"
    original.rename(exe)
    for entry in base.iterdir():
        where = bundle / entry.name
        if (
            where.exists()
            or where.is_symlink()
            or entry.suffix in (".so", ".dylib", ".dll")
        ):
            raise ValueError(f"Resource conflicts with executable bundle: {entry.name}")
        where.symlink_to(entry, target_is_directory=entry.is_dir())
    return [str(exe), *command[1:]]
